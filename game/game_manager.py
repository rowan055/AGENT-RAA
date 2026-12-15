"""GameManager: the application lifecycle and the screen flow (README 12.1).

It owns the engine loop, which screen is active, the current hall or room, the
player and camera, the puzzle manager for the room being played, and the A.I.R.I.S.
agent. Everything it displays comes from those systems; nothing here invents a
result.
"""
from __future__ import annotations

import json

import math
import os
import sys
import time
from typing import Dict, List, Optional

from direct.task import Task
from panda3d.core import Filename, OrthographicLens, Point2, Point3, Vec3, Vec4

from agent import voice
from agent.local_guide import LocalGuide, snapshot, choices
from agent.narration import Narrator, NAMES, instructions
from agent.airis_agent import AIRISAgent, ExecutionController
from audio.audio_manager import AudioManager
from ai.search_manager import SearchManager
from game.room_config import load_all, load_eras
from game import savegame
from game.rewards import RewardEngine
from game.room_manager import RoomManager
from ontology.play import OntologyView
from player.camera_controller import CameraController
from player.player_controller import InputState, PlayerController
from puzzle.puzzle_manager import ActionResult, PuzzleManager
from puzzle.state import ActivateSymbol, DIR_NAMES, DIR_VECTORS, MoveObject, RotateMirror
from render.character import Character
from render.level_geometry import RoomVisual, TILE, cell_centre, theme_for
from ui.screens import (
    ChambersScreen, EraCompleteScreen, VeilScreen, EraSelectScreen, FinalScreen, MainMenuScreen,
    PauseScreen,
                        RoomCompleteScreen, SettingsScreen, SplashScreen, StoryScreen)
from ui.ui_manager import UIManager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Settings:
    """Player settings, kept on disk so a change survives a restart."""

    DEFAULTS = {
        "master_volume": 80.0,
        "music_volume": 60.0,
        "sfx_volume": 80.0,
        "mouse_sensitivity": 1.0,
        "camera_sensitivity": 1.0,
        "camera_zoom": 1.0,
    }

    def __init__(self, path: Optional[str] = None):
        self.values = dict(self.DEFAULTS)
        self.path = path or self.default_path()
        self.load()

    @staticmethod
    def default_path() -> str:
        base = os.environ.get("AGENTRAA_SAVE_DIR")
        if not base:
            base = os.path.join(os.path.expanduser("~"), ".agentraa")
        return os.path.join(base, "settings.json")

    def get(self, key: str, default: float = 0.0) -> float:
        return float(self.values.get(key, default))

    def set(self, key: str, value: float) -> None:
        self.values[key] = float(value)

    def load(self) -> None:
        """Read the saved settings. A missing or corrupt file keeps the defaults."""
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for key in self.DEFAULTS:
            if key in data:
                try:
                    self.values[key] = float(data[key])
                except (TypeError, ValueError):
                    pass

    def save(self) -> str:
        """Write the settings out, creating the folder on first use."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(self.values, fh, indent=2, sort_keys=True)
        except OSError:
            pass
        return self.path


OBSIDIAN_BG = (0.043, 0.055, 0.078)


class GameManager:
    PLAY_MODES = ("hall", "room")

    def __init__(self, base, headless: bool = False):
        self.base = base
        self.headless = headless
        self.save_path = savegame.default_path()
        # a broken content file must say so in plain words instead of dying in a
        # traceback before the window ever draws
        try:
            self.configs = load_all()
            self.eras_data = load_eras()
        except (OSError, ValueError, KeyError) as exc:
            raise SystemExit("AGENT-RAA could not load its content files: %s" % exc)
        self.room_manager = RoomManager(self.configs, self.eras_data)
        self.search = SearchManager()
        self.airis = AIRISAgent(self.search)
        # The ontology supplies content facts (theme, difficulty, mirror and symbol
        # counts, inferred complexity). If the reasoner cannot run, the game still
        # plays and every place that used it falls back to the room configs.
        self.ontology = None
        self.ontology_error = ""
        try:
            from ontology.ontology_manager import OntologyManager
            self.ontology = OntologyManager()
            self.airis.ontology = self.ontology
        except Exception as exc:
            self.ontology_error = str(exc)
        # the voice and the reward engine: wording and bookkeeping, no game rules
        self.ontology_view = OntologyView(self.ontology)
        self.rewards = RewardEngine()
        self._explore_notes = 0
        self.settings = Settings()
        self.audio = AudioManager(base, self.settings)
        self.audio.apply_settings()
        self._step_timer = 0.0
        self.ui = UIManager(base, self)
        self.narrator = Narrator(base, self.audio, self.ui.hud)
        self.local_guide = LocalGuide()
        self.plan_key = None
        self.camera = CameraController()
        self.overhead = False
        self.prefer_top = False
        self.high_view = True
        self.high_distance = 20.5
        self.guided = True
        self.last_drag = None
        self.selected_platform = None
        self.character = Character(base)
        self.player: Optional[PlayerController] = None
        self.visual: Optional[RoomVisual] = None
        self.manager: Optional[PuzzleManager] = None
        self.exec_controller: Optional[ExecutionController] = None
        self.keys = InputState()
        self.mode = "boot"
        self.keys_down = set()
        self.mouse_enabled = not headless
        self.room_search_result = None
        self.search_history: List[object] = []
        self._solved_timer = None
        self._pending_screen = None
        self._fade = 0.0
        self._last_time = time.time()
        self.fade_panel = None
        self._build_fade()
        self.bind_input()
        self.base.taskMgr.add(self.update, "agentraa-update")
        self.show_splash()

    # ------------------------------------------------------------------ engine plumbing
    def _build_fade(self) -> None:
        from direct.gui.OnscreenImage import OnscreenImage
        from panda3d.core import Texture, PNMImage
        img = PNMImage(4, 4)
        img.fill(0.02, 0.02, 0.03)
        tex = Texture("fade")
        tex.load(img)
        self.fade_panel = OnscreenImage(image=tex, parent=self.base.pixel2d,
                                        pos=(self.base.win.getXSize() / 2.0, self.base.win.getYSize() / 2.0, 0),
                                        scale=(self.base.win.getXSize() / 2.0, self.base.win.getYSize() / 2.0, 1))
        self.fade_panel.setTransparency(True)
        self.fade_panel.hide()

    def bind_input(self) -> None:
        b = self.base
        for key in ("w", "s", "a", "d", "shift"):
            b.accept(key, self._key_down, [key])
            b.accept(key + "-up", self._key_up, [key])
        b.accept("e", self.interact)
        b.accept("f", self.toggle_airis)
        b.accept("h", self.show_hint)
        b.accept("v", self.hear_plan)
        b.accept("q", self.ask_owl)
        b.accept("space", self.cat_step)
        b.accept("g", self.toggle_guidance)
        b.accept("escape", self.on_escape)
        b.accept("enter", self._ui_key, ["enter"])
        b.accept("arrow_up", self._ui_key, ["arrow_up"])
        b.accept("arrow_down", self._ui_key, ["arrow_down"])
        b.accept("arrow_left", self._ui_key, ["arrow_left"])
        b.accept("arrow_right", self._ui_key, ["arrow_right"])
        b.accept("page_up", self._ui_key, ["page_up"])
        b.accept("page_down", self._ui_key, ["page_down"])
        b.accept("tab", self._ui_key, ["tab"])
        b.accept("c", self.toggle_high)
        b.accept("wheel_up", self.on_zoom, [-1.0])
        b.accept("wheel_down", self.on_zoom, [1.0])
        b.accept("mouse1", self.on_click)
        b.accept("f12", self.save_screenshot)

    def _key_down(self, key: str) -> None:
        self.keys_down.add(key)
        if key == "shift":
            self.keys.run = True
        elif key in ("w", "a", "s", "d"):
            self._sync_keys()

    def _key_up(self, key: str) -> None:
        self.keys_down.discard(key)
        if key == "shift":
            self.keys.run = False
        elif key in ("w", "a", "s", "d"):
            self._sync_keys()

    def _sync_keys(self) -> None:
        self.keys.forward = "w" in self.keys_down
        self.keys.backward = "s" in self.keys_down
        self.keys.left = "a" in self.keys_down
        self.keys.right = "d" in self.keys_down
        self.keys.run = "shift" in self.keys_down

    def _ui_key(self, name: str) -> None:
        if name == "tab" and self.ui.airis.open and not self.ui.modal_open():
            self.close_airis()
        if self.ui.modal_open() or self.ui.airis.open or self.ui.results.visible:
            self.ui.key(name)
            return
        if self.mode not in self.PLAY_MODES:
            return
        if name == "tab":
            self.prefer_top = not self.overhead
            self.set_overhead(self.prefer_top)
        elif self.overhead and self.selected_platform is not None:
            arrows = ("arrow_up", "arrow_right", "arrow_down", "arrow_left")
            if name in arrows:
                move = MoveObject(object_id=self.selected_platform, direction=arrows.index(name))
                if self.apply_action(move):
                    self.visual.highlight(self.manager.state.object_cells()[self.selected_platform])
        elif name == "enter" and self.mode == "hall":
            room = self.room_manager.next_uncompleted(self.room_manager.current_era)
            if room:
                self.enter_room(room)
            else:
                self.show_era_complete(self.room_manager.current_era)

    def on_zoom(self, direction: float) -> None:
        if self.ui.airis.open:
            self.ui.airis.scroll_steps(int(direction))
        elif self.mode in self.PLAY_MODES and not self.ui.modal_open() and not self.overhead:
            if self.high_view:
                self.high_distance = max(9, min(30, self.high_distance + direction * 1.3))
            else:
                self.camera.zoom(direction * self.settings.get("camera_zoom", 1.0))

    def on_click(self) -> None:
        if self.ui.modal_open() or self.ui.airis.open or self.ui.results.visible:
            x, y = self._ui_pixels(*self._pointer_pixels())
            if self.ui.airis.open and not self.ui.modal_open() and self.ui.hud.angle_button.contains(x, y):
                self.toggle_high()
                return
            if self.ui.airis.open and not self.ui.modal_open() and self.ui.hud.view_button.contains(x, y):
                self._ui_key("tab")
                return
            self.ui.click(x, y)
            return
        if self.mode not in self.PLAY_MODES:
            return
        raw = self._pointer_pixels()
        px, py = self._ui_pixels(*raw)
        hud = self.ui.hud
        if hud.angle_button.contains(px, py):
            self.toggle_high()
            return
        if hud.view_button.contains(px, py):
            self._ui_key("tab")
            return
        if self.mode == "room" and hud.ask_button.contains(px, py):
            self.ask_owl()
        elif self.mode == "room" and hud.read_plan.contains(px, py):
            self.hear_plan()
        elif hud.cat_step.contains(px, py):
            self.cat_step()
        elif hud.airis_plate.x <= px <= hud.airis_plate.x + hud.airis_plate.w and (
                hud.airis_plate.y <= py <= hud.airis_plate.y + hud.airis_plate.h):
            self.toggle_airis()
        elif self.visual.cat_hit(*raw):
            if self.overhead:
                self.cat_step()
            else:
                self.show_hint()
        elif self.overhead:
            self.click_overhead(*raw)
        elif self.high_view:
            self.click_high(*raw)
        else:
            self.interact()

    def _ui_pixels(self, x, y):
        win = self.base.win
        return (x * self.ui.ui.screen_w / max(1, win.getXSize()),
                y * self.ui.ui.screen_h / max(1, win.getYSize()))

    def toggle_high(self):
        if self.mode not in self.PLAY_MODES or self.ui.modal_open() or self.ui.results.visible:
            return
        if self.airis_open():
            self.close_airis()
        if self.overhead:
            self.prefer_top = False
            self.high_view = True
            self.set_overhead(False)
        else:
            self.high_view = not self.high_view
            self.camera.snap()
            self.apply_camera_now()

    def _high_camera(self, dt):
        # Keep the boy in the lower centre and leave room ahead of him.
        cam = self.camera
        fwd, _ = cam.basis()
        d = self.high_distance
        lead = d * .10
        look = (self.player.x + fwd[0]*lead, self.player.y + fwd[1]*lead, self.player.z + .72)
        eye = (look[0] - fwd[0]*d*.53, look[1] - fwd[1]*d*.53, look[2]+d*.848)
        t = min(1, dt*12)
        if cam._pos is None or dt == 0:
            cam._pos, cam._look = eye, look
        else:
            cam._pos = tuple(a+(b-a)*t for a,b in zip(cam._pos,eye))
            cam._look = tuple(a+(b-a)*t for a,b in zip(cam._look,look))
        self.apply_camera(cam._pos, cam._look)

    def _fit_overhead(self):
        win = self.base.win
        self.map_size = max(1, win.getXSize()), max(1, win.getYSize())
        aspect = self.map_size[0] / self.map_size[1]
        cfg = self.player.config
        height = max(cfg.height * TILE / .72, cfg.width * TILE / (.50 * aspect))
        lens = OrthographicLens()
        lens.setFilmSize(height * aspect, height)
        lens.setNearFar(.1, 100)
        self.base.cam.node().setLens(lens)
        self.base.cam.setPos(0, 0, 25)
        self.base.cam.setHpr(0, -90, 0)

    def set_overhead(self, enabled: bool) -> None:
        self.overhead = enabled
        self.selected_platform = None
        self.ui.clear_notifications()
        self.ui.hud.set_prompt("")
        self.ui.hud.set_controls(self.mode, enabled)
        self.ui.hud.set_airis_state("Guiding" if self.guided else "Idle")
        self.visual.set_overhead(enabled)
        self.last_drag = None
        if not enabled:
            self.base.cam.node().setLens(self.base.camLens)
            self.character.root.show()
            self.apply_camera_now()
        else:
            self._fit_overhead()
            self.ui.hud.angle_button.set_label("High 3D view   [C]")
            self.character.root.show()
        self.visual.animate(0, self.player, self.camera, enabled)
        if self.guided and not self.narrator.queue:
            self.guide_next()

    def click_overhead(self, px: float, py: float) -> None:
        width, height = self.base.cam.node().getLens().getFilmSize()
        cell = self.visual.to_cell((px / self.base.win.getXSize() - .5) * width,
                                   (.5 - py / self.base.win.getYSize()) * height)
        self.click_cell(cell)

    def click_high(self, px, py):
        # Project each interactive object at its actual floor level.
        cam, win = self.base.cam, self.base.win
        lens = cam.node().getLens()
        items = ([(door.cell, 3.2) for door in self.player.config.doors] if self.mode == "hall"
                 else [(item["cell"], {"mirror": 2.4, "exit": 3.2}.get(item["kind"], .3))
                       for item in self.manager.interactables() if item["kind"] != "light"])
        hits = []
        for cell, height in items:
            x, y = self.player.cell_centre(cell)
            for dz in (0, height/2, height):
                pt = cam.getRelativePoint(self.base.render, Point3(x,y,self.player.floor_z(cell)+dz))
                uv, edge = Point2(), Point2()
                if not lens.project(pt, uv) or not lens.project(pt + Point3(.94,0,0),edge):
                    continue
                distance = math.hypot(px-(1+uv.x)*win.getXSize()/2, py-(1-uv.y)*win.getYSize()/2)
                if distance <= max(15, abs(edge.x-uv.x)*win.getXSize()/2):
                    hits.append((distance,cell))
        if hits:
            self.click_cell(min(hits)[1])

    def click_cell(self, cell):
        if self.mode == "hall":
            for door in self.player.config.doors:
                if door.cell == cell:
                    self.enter_room(door.room_id)
                    return
            return
        self.selected_platform = None
        for item in self.manager.interactables():
            if item["cell"] != cell:
                continue
            if item["kind"] == "mirror":
                self.apply_action(RotateMirror(mirror_id=item["id"]))
            elif item["kind"] == "symbol":
                self.apply_action(ActivateSymbol(symbol_id=item["id"]))
            elif item["kind"] == "object":
                self.selected_platform = item["id"]
                self.visual.highlight(cell)
                self.ui.hud.set_airis_line("Platform selected. Use the arrow keys to slide it.")
            elif item["kind"] == "exit" and self.manager.solved:
                self.complete_room()
            elif item["kind"] == "exit":
                self.show_hint()
            return

    def _pointer_pixels(self):
        if not self.base.mouseWatcherNode.hasMouse():
            return (0.0, 0.0)
        mx = self.base.mouseWatcherNode.getMouseX()
        my = self.base.mouseWatcherNode.getMouseY()
        w, h = self.base.win.getXSize(), self.base.win.getYSize()
        return ((mx + 1.0) * 0.5 * w, (1.0 - my) * 0.5 * h)

    def save_screenshot(self) -> None:
        directory = os.path.join(os.path.dirname(self.save_path), "screenshots")
        try:
            os.makedirs(directory, exist_ok=True)
            path = os.path.join(directory, "agentraa_%s.png" % time.time_ns())
            if self.base.win.saveScreenshot(Filename.fromOsSpecific(path)):
                self.ui.notify("Screenshot saved to %s" % path)
                return
        except OSError:
            pass
        self.ui.notify("Could not save the screenshot.", "state_amber")

    # ------------------------------------------------------------------ screens
    def show_splash(self) -> None:
        self.mode = "splash"
        self.ui.show_hud(False)
        self.ui.set_screen(SplashScreen(self.ui, self, on_done=self.show_menu))

    def hide_overlays(self) -> None:
        """Close the in-room overlays so they cannot bleed into a screen change."""
        self.exec_controller = None
        try:
            self.ui.results.close()
        except Exception:
            pass
        try:
            self.ui.airis.set_visible(False)
        except Exception:
            pass

    # ------------------------------------------------------------------ journey save
    def has_save(self) -> bool:
        return savegame.has_save(getattr(self, "save_path", None))

    def record_journey(self, room_id: Optional[str] = None) -> None:
        """Write the journey after a room entry or a completed room."""
        try:
            savegame.save(self.room_manager.progress, self.room_manager.current_era, room_id,
                          getattr(self, "save_path", None))
        except OSError as exc:
            self.ui.notify("Could not save this journey: %s" % exc, "state_amber")

    def continue_journey(self) -> None:
        """Pick up the saved journey, or explain why there is nothing to pick up."""
        data = savegame.load(getattr(self, "save_path", None))
        if data is None:
            self.ui.notify("No saved journey to continue", "state_amber")
            return
        savegame.apply_to_progress(data, self.room_manager.progress)
        era = int(data.get("era", 1))
        room_id = data.get("room")
        if room_id and room_id in self.configs:
            self.room_manager.enter_era(self.configs[room_id].era)
            self.enter_room(room_id)
        else:
            self.enter_era(era)
        self.ui.notify("Journey restored", "state_green")

    def show_menu(self) -> None:
        self.mode = "menu"
        self.teardown_world()
        self.base.set_bg(OBSIDIAN_BG)
        self.ui.show_hud(False)
        self.audio.stop_channel("music")
        self.audio.play("menu_ambience")
        self.ui.set_screen(MainMenuScreen(self.ui, self, on_start=self.show_story,
                                          on_continue=self.continue_journey,
                                          on_chambers=self.show_chambers,
                                          on_settings=self.show_settings,
                                          on_exit=self.quit_game))

    def show_story(self) -> None:
        self.hide_overlays()
        self.mode = "story"
        self.base.set_bg(OBSIDIAN_BG)
        self.ui.set_screen(StoryScreen(self.ui, self, on_done=self.show_era_select))

    def show_era_select(self) -> None:
        self.hide_overlays()
        self.mode = "eraselect"
        self.base.set_bg(OBSIDIAN_BG)
        self.teardown_world()
        self.ui.show_hud(False)
        self.ui.set_screen(EraSelectScreen(self.ui, self, on_enter=self.enter_era,
                                           on_back=self.show_menu))

    def on_setting_changed(self, key: str, value: float) -> None:
        """A settings slider moved: push it into whatever it actually drives."""
        self.settings.set(key, value)
        if key in ("master_volume", "music_volume", "sfx_volume"):
            self.audio.apply_settings(self.settings)
        self.settings.save()

    def audio_status(self) -> str:
        return self.audio.status_line()

    def show_chambers(self) -> None:
        """Every chamber, one click away, so any room can be entered on its own."""
        self.hide_overlays()
        self.mode = "chambers"
        self.base.set_bg(OBSIDIAN_BG)
        self.teardown_world()
        self.ui.show_hud(False)
        self.audio.stop_channel("music")
        self.audio.play("menu_ambience")
        self.ui.set_screen(ChambersScreen(self.ui, self, on_room=self.open_room,
                                          on_back=self.show_menu))

    def open_room(self, room_id: str) -> None:
        """Walk straight into a chamber, whichever era it belongs to."""
        if room_id not in self.configs:
            return
        self.enter_room(room_id)

    def show_settings(self) -> None:
        previous = self.mode
        self.ui.push(SettingsScreen(self.ui, self, on_back=self._close_settings, settings=self.settings))

    def _close_settings(self) -> None:
        self.ui.pop()
        self.camera.mouse_sensitivity = self.settings.get("mouse_sensitivity", 1.0)
        self.camera.camera_sensitivity = self.settings.get("camera_sensitivity", 1.0)

    def on_escape(self) -> None:
        if self.ui.results.visible:
            self.ui.results.close()
            return
        if self.ui.airis.open:
            self.close_airis()
            return
        if self.ui.modal_open():
            self.ui.key("escape")
            return
        if self.overhead:
            self.prefer_top = False
            self.set_overhead(False)
            return
        if self.mode in self.PLAY_MODES:
            self.open_pause()

    def open_pause(self) -> None:
        in_room = self.mode == "room"
        location = self._location_text()
        self.ui.push(PauseScreen(self.ui, self, on_resume=self.close_pause,
                                 on_restart=self.restart_room, on_settings=self.show_settings,
                                 on_menu=self.show_era_select, on_exit=self.quit_game,
                                 in_room=in_room, location=location))
        self.keys = InputState()

    def close_pause(self) -> None:
        self.ui.pop()

    def quit_game(self) -> None:
        self.base.userExit()

    def _location_text(self) -> str:
        era = self.room_manager.current_era
        if self.mode == "room" and self.manager is not None:
            return "%s, %s" % (self.room_manager.era_name(era), self.manager.layout.name)
        return "%s, %s" % (self.room_manager.era_name(era), self.configs[self.room_manager.hall_config(era).room_id].name)

    # ------------------------------------------------------------------ world
    def teardown_world(self) -> None:
        self.local_guide.cancel()
        self.narrator.stop()
        self.plan_key = None
        if self.overhead:
            self.set_overhead(False)
            self.local_guide.cancel()
            self.narrator.stop()
        self.exec_controller = None
        if self.visual is not None:
            self.visual.destroy()
            self.visual = None
        self.character.destroy()
        self.player = None
        self.manager = None
        self.base.plights = []

    LIGHT_BUDGET = 6

    def _apply_lighting(self, config) -> None:
        th = theme_for(config.theme)
        self.base.set_bg(th.fog)
        self.base.set_env(sky=th.sky, ground=th.ground, ambient=th.ambient,
                          sunDir=(0.35, 0.6, -0.8), sunColor=th.sun,
                          fog=th.fog, fogNear=th.fog_near, fogFar=th.fog_far)
        self.base.plights = []
        self._light_candidates = []
        lx, ly = cell_centre(config, config.light_cell)
        # the puzzle's own light source and the room fill are always drawn
        self.add_light((lx, ly, 2.0), th.beam_colour, 14.0, 1.2, priority=100.0)
        self.add_light((0.0, 0.0, 8.0), th.ceiling_light, 26.0, 0.55, priority=90.0)
        if config.kind == "hall":
            self.add_light((0.0, 0.0, 6.0), th.ceiling_light, 30.0, 0.8, priority=85.0)
            for door in config.doors:
                wx, wy = cell_centre(config, door.cell)
                self.add_light((wx, wy, 2.4), (1.0, 0.78, 0.45), 8.0, 0.55, priority=40.0)

    def add_light(self, pos, color, radius, intensity: float = 1.0, priority: float = 0.0) -> None:
        """Register a light candidate. Only the budget's worth of the best get drawn.

        The shader carries six point lights, so anything past the sixth used to be
        dropped in registration order - the last torches dressed a room and lit
        nothing. Candidates are ranked instead: the light source of the puzzle and
        the room fill first, then whatever is strongest and nearest the middle.
        """
        self._light_candidates.append((priority, Vec3(*pos), Vec3(*color) * intensity, float(radius)))

    def add_dressing_lights(self) -> None:
        """Offer the dressing's torches, niches and braziers to the light budget."""
        if self.visual is None:
            return
        for entry in self.visual.lights:
            pos, colour, intensity = entry
            reach = 3.0 + float(intensity)
            distance = math.hypot(pos[0], pos[1])
            self.add_light(pos, colour, reach, 1.0, priority=20.0 + float(intensity) - 0.25 * distance)

    def _commit_lights(self) -> None:
        candidates = getattr(self, "_light_candidates", [])
        candidates.sort(key=lambda c: -c[0])
        self.base.plights = [(pos, colour, radius) for _, pos, colour, radius in candidates[:self.LIGHT_BUDGET]]
        dropped = len(candidates) - len(self.base.plights)
        if dropped > 0:
            # a little ambient back so the spaces the dropped lights would have
            # reached do not fall to black
            lift = min(0.06, 0.012 * dropped)
            self.base.set_env(ambient=min(1.0, float(self.base.env.get("ambient", 0.4)) + lift))

    def enter_era(self, era_id: int) -> None:
        if not self.room_manager.era_unlocked(era_id):
            self.ui.notify("That era is still locked", "state_amber")
            return
        self.room_manager.enter_era(era_id)
        self.load_hall()

    def load_hall(self) -> None:
        era = self.room_manager.current_era
        cfg = self.room_manager.hall_config(era)
        self.teardown_world()
        self.mode = "hall"
        self.ui.set_screen(None)
        self.ui.clear_notifications()
        self.ui.purge_stray_overlays()
        self.ui.show_hud(True)
        self.audio.stop("menu_ambience")
        self.audio.play("temple_ambience")
        self._apply_lighting(cfg)
        self.visual = RoomVisual(self.base, cfg)
        self.visual.build()
        self.add_dressing_lights()
        self._commit_lights()
        for room_id, state in self.room_manager.door_states(era).items():
            self.visual.set_hall_door_state(room_id, state)
        self.player = PlayerController(cfg, cfg.spawn, facing=0.0)
        # the hall is the widest space in the game: stand back far enough that the
        # colonnade, the five doors and the character all fit in one shot
        hall_extent = max(cfg.width, cfg.height) * 2.0
        self.camera.set_base_distance(min(17.0, max(10.0, hall_extent * 0.62)))
        self.camera.look_from(self._entry_yaw(cfg), pitch=42.0)
        self.camera.set_base_distance(self._hall_distance(cfg))
        self.base.camLens.setFov(72)
        self.camera.snap()
        self._settle_entry_camera()
        self.character.build()
        self.character.root.setPos(self.player.x, self.player.y, self.player.z)
        self.camera.snap()
        self.apply_camera_now()
        self.ui.airis.set_era(era)
        self.ui.hud.set_room(era, self.room_manager.era_name(era), cfg.name)
        self.ui.hud.set_controls("hall", False)
        self.ui.hud.set_progress(self.room_manager.progress.count(era), 5)
        self.ui.hud.set_status({"objective": cfg.objective, "symbols_active": 0,
                                "symbols_required": 0, "path_connected": True,
                                "status_text": "Main Hall"})
        self.ui.hud.set_prompt("")
        # the hall gets the same counters and the same live ontology panel as a room
        self.ui.hud.set_shards(self.rewards.total, self.rewards.streak)
        self.ui.hud.set_ontology(self.ontology_view.room_lines(cfg.room_id),
                                 "%s  -  %s" % (self.ontology_view.consistency_line(),
                                                self.ontology_view.counts_line()))
        self.ui.hud.set_airis_line(voice.room_quip(cfg.room_id))
        if self.prefer_top:
            self.set_overhead(True)
        if self.guided:
            self.guide_next()

    def enter_room(self, room_id: str) -> None:
        cfg = self.configs[room_id]
        if cfg.era != self.room_manager.current_era:
            self.room_manager.enter_era(cfg.era)
        self.room_manager.enter_room(room_id)
        self.teardown_world()
        self.mode = "room"
        self.ui.set_screen(None)
        self.ui.clear_notifications()
        self.ui.purge_stray_overlays()
        self.ui.show_hud(True)
        self.audio.stop("menu_ambience")
        self.audio.play("temple_ambience")
        self._apply_lighting(cfg)
        self.visual = RoomVisual(self.base, cfg)
        self.visual.build()
        self.add_dressing_lights()
        self._commit_lights()
        self.manager = PuzzleManager(cfg.to_layout())
        self.visual.update(self.manager)
        self.player = PlayerController(cfg, cfg.spawn)
        # Per-room camera anchor: an explicit framing from the room's own YAML when
        # one is written, otherwise derived from the room bounds and the spawn
        # facing. The camera sits above the wall tops so it looks down into the
        # room instead of through a wall, and far enough back that the whole floor
        # layout, the light source and the exit are inside the frame.
        self.camera.set_base_distance(max(10, self._anchor_distance(cfg)))
        targets = [spec.cell for spec in (*cfg.mirrors, *cfg.symbols)]
        dx = sum(x - cfg.spawn[0] for x, y in targets)
        dy = sum(y - cfg.spawn[1] for x, y in targets)
        yaw = math.degrees(math.atan2(dx, dy)) if dx or dy else self._anchor_yaw(cfg)
        self.camera.look_from(yaw, pitch=max(33, self._anchor_pitch(cfg)))
        self.player.facing = yaw
        self.base.camLens.setFov(71.0)
        self.camera.snap()
        self.character.build()
        self.character.root.setPos(self.player.x, self.player.y, self.player.z)
        self.camera.snap()
        self.apply_camera_now()
        self.room_search_result = None
        self._solved_timer = None
        self.ui.hud.set_room(cfg.era, self.room_manager.era_name(cfg.era), cfg.name)
        self.ui.hud.set_controls("room", False)
        self.ui.hud.set_progress(self.room_manager.progress.count(cfg.era), 5)
        self.ui.airis.set_era(cfg.era)
        self.rewards.reset_room()
        self.refresh_hud()
        self.announce_room(cfg)
        if self.prefer_top:
            self.set_overhead(True)
        if self.guided:
            self.hear_plan()
        self.record_journey(room_id)

    def announce_room(self, cfg) -> None:
        """A.I.R.I.S. opens the room in its own voice, with the ontology on screen."""
        # the room's own line sits on the play surface; the era greeting is the toast,
        # and the ontology facts are already on screen in the panel
        self.ui.hud.set_airis_line(voice.room_quip(cfg.room_id))
        self.audio.play("airis_feedback")

    def apply_camera_now(self) -> None:
        """Place the camera for the first rendered frame.

        The orbit is resolved inside update_play, which only runs once the frame
        loop starts, so without this the first frame (and every headless capture)
        drew from the default camera inside the geometry.
        """
        if self.player is None:
            return
        self.visual.static_root.setShaderInput("u_cutaway", .91 if self.high_view else 0.)
        self.ui.hud.angle_button.set_label("Close view   [C]" if self.high_view else "High 3D view   [C]")
        if self.high_view:
            self._high_camera(0)
            self.character.update(0, False, False, self.player.facing)
            self.visual.animate(0, self.player, self.camera, False)
            return
        target = self.player.camera_target()
        distance, pitch = self.camera.resolve(target, self.is_camera_blocked)
        pos = self.camera.position_for(target, distance, pitch)
        self.camera._pos = pos
        self.camera._look = self.camera.look_target(target, distance)
        self.character.facing = self.player.facing
        self.character.update(0, False, False, self.player.facing)
        self.apply_camera(self.camera._pos, self.camera._look)
        self.visual.animate(0, self.player, self.camera, False)

    def _hall_distance(self, cfg) -> float:
        """The largest camera distance whose eye stays over the hall's own floor.

        The generic collision test ignores cells once the eye is above the old wall
        height (3.55), which put the hall camera outside the building, looking at the
        back of its wall. A hall camera may be over the hall floor at any height, and
        may leave the footprint only if it is high enough to be looking down into the
        hall over its walls.
        """
        if self.player is None:
            return 8.0
        target = self.player.camera_target()
        pitch = self.camera.pitch
        for distance in (17.0, 15.0, 13.0, 11.0, 9.5, 8.0, 7.0, 6.0, 5.5):
            ok = True
            for i in range(1, 9):
                pos = self.camera.position_for(target, distance * i / 8.0, pitch)
                cell = self.player.to_cell(pos[0], pos[1])
                inside = cfg.is_floor(cell) and pos[2] <= 15.0
                above_walls = pos[2] >= 12.5
                if not (inside or above_walls):
                    ok = False
                    break
            if ok:
                return distance
        return 5.5

    def _settle_entry_camera(self) -> None:
        """Choose the orbit angle that frames the room from the spawn point."""
        if self.player is None:
            return
        prefer = self._entry_yaw(self.player.config)
        yaw = self.camera.choose_entry_yaw(self.player.camera_target(), self.is_camera_blocked,
                                           prefer=prefer, pitch=self.camera.pitch)
        self.camera.look_from(yaw, pitch=self.camera.pitch)
        self.camera.snap()

    def _entry_yaw(self, cfg) -> float:
        """Face the middle of the space from the spawn point, so the room is in frame."""
        sx, sy = self.player.cell_centre(cfg.spawn)
        if abs(sx) < 0.001 and abs(sy) < 0.001:
            return 0.0
        return math.degrees(math.atan2(-sx, -sy)) % 360.0

    # ------------------------------------------------------------------ camera anchor
    def _camera_anchor(self, cfg) -> dict:
        extra = getattr(cfg, "extra", None) or {}
        anchor = extra.get("camera")
        return anchor if isinstance(anchor, dict) else {}

    def _anchor_yaw(self, cfg) -> float:
        """Orbit angle for the entry shot: the way the player faces on arrival."""
        anchor = self._camera_anchor(cfg)
        if "yaw" in anchor:
            return float(anchor["yaw"]) % 360.0
        facing = str(getattr(cfg, "spawn_facing", "north") or "north").lower()
        yaw = {"north": 0.0, "east": 90.0, "south": 180.0, "west": 270.0}.get(facing)
        if yaw is None:
            yaw = self._entry_yaw(cfg)
        return yaw % 360.0

    def _anchor_pitch(self, cfg) -> float:
        anchor = self._camera_anchor(cfg)
        return float(anchor.get("pitch", 28.0))

    def _anchor_distance(self, cfg) -> float:
        anchor = self._camera_anchor(cfg)
        if "distance" in anchor:
            return float(anchor["distance"])
        extent = max(cfg.width, cfg.height) * 2.0
        return min(18.0, max(10.0, extent * 0.58))

    def exit_room(self) -> None:
        self.room_manager.leave_room()
        self.load_hall()

    def restart_room(self) -> None:
        if self.mode != "room" or self.manager is None:
            return
        self.exec_controller = None
        self.local_guide.cancel()
        self.narrator.stop()
        self.manager.reset()
        self.visual.highlight(None)
        self.selected_platform = None
        self.visual.update(self.manager)
        if self.player is not None:
            cfg = self.configs[self.manager.layout.room_id]
            self.player.x, self.player.y = self.player.cell_centre(cfg.spawn)
            self.player.snap_z()
            self.character.root.setPos(self.player.x, self.player.y, self.player.z)
        self.room_search_result = None
        self._solved_timer = None
        self.ui.pop() if self.ui.modal_open() else None
        self.refresh_hud()
        if self.guided:
            self.hear_plan()
        self.ui.notify("Room restarted")

    # ------------------------------------------------------------------ frame
    def update(self, task):
        now = time.time()
        dt = min(0.06, max(0.0001, now - self._last_time))
        self._last_time = now
        self.ui.tick(dt)
        if not self.ui.modal_open():
            self.update_owl()
            self.narrator.tick(dt)
        if self.mode in self.PLAY_MODES and self.player is not None:
            self.update_play(dt)
        self.update_fade(dt)
        if (self.exec_controller is not None and self.exec_controller.running
                and self.ui.airis.open and not self.ui.modal_open()):
            stepped = self.exec_controller.tick(dt)
            if stepped is not None:
                self.on_airis_execution_step()
        return Task.cont

    def update_play(self, dt: float) -> None:
        if self.ui.modal_open():
            return
        if self.overhead and self.map_size != (self.base.win.getXSize(), self.base.win.getYSize()):
            self._fit_overhead()
        frozen = self.ui.airis.open or self.ui.results.visible
        if not frozen:
            forward, right = ((0, 1), (1, 0)) if self.overhead else self.camera.basis()
            blockers = []
            if self.manager is not None:
                blockers = [cell for _, cell in self.manager.state.object_cells().items()]
                blockers += [spec.cell for spec in self.manager.layout.mirrors]
                blockers += [spec.cell for spec in self.manager.layout.symbols]
            self.player.update(dt, self.keys, forward, right, blockers)
            self.player.settle_height(dt)
            self.reward_exploration()
            self.character.root.setPos(self.player.x, self.player.y, self.player.z)
            self._step_timer -= dt
            if self._step_timer <= 0.0 and getattr(self.player, "moving", False):
                self.audio.play("player_step")
                self._step_timer = 0.42
        self.visual.animate(dt, self.player, self.camera, self.overhead)
        self.character.update(dt, self.player.moving and not frozen, self.player.running, self.player.facing)
        if self.overhead:
            self.check_solved(dt)
            return
        if self.mouse_enabled and not frozen:
            self.update_mouse_look()
        target = self.player.camera_target()
        if self.high_view:
            self._high_camera(dt)
        else:
            self.camera.update(dt, target, self.apply_camera, self.is_camera_blocked)
        if not frozen:
            self.update_prompt()
        self.check_solved(dt)

    def update_mouse_look(self) -> None:
        from panda3d.core import MouseButton
        node = self.base.mouseWatcherNode
        if not node.hasMouse() or not node.isButtonDown(MouseButton.three()):
            self.last_drag = None
            return
        x, y = self._pointer_pixels()
        if self.last_drag is not None:
            self.camera.rotate(x - self.last_drag[0], y - self.last_drag[1])
        self.last_drag = (x, y)

    def apply_camera(self, pos, look) -> None:
        self.base.cam.setPos(*pos)
        self.base.cam.lookAt(*look)

    def is_camera_blocked(self, x: float, y: float) -> bool:
        if self.player is None:
            return False
        cell = self.player.to_cell(x, y)
        cfg = self.player.config
        if not cfg.is_floor(cell):
            return True
        if cell in cfg.obstacles:
            return True
        return False

    def update_prompt(self) -> None:
        target = self.current_target()
        if target is None:
            self.ui.hud.set_prompt("")
            return
        self.ui.hud.set_prompt(self.prompt_action(target), str(target.get("name", "")))

    def current_target(self):
        if self.player is None:
            return None
        if self.mode == "room" and self.manager is not None:
            items = self.manager.interactables()
        elif self.mode == "hall":
            cfg = self.room_manager.hall_config(self.room_manager.current_era)
            items = []
            for door in cfg.doors:
                room = self.configs[door.room_id]
                state = self.room_manager.progress.door_state(cfg.era, door.room_id)
                items.append({"kind": "door", "id": door.room_id, "cell": door.cell,
                              "name": room.name, "detail": state})
        else:
            items = []
        return self.player.find_target(items)

    def prompt_action(self, target) -> str:
        kind = target.get("kind")
        if kind == "mirror":
            return "[E] Rotate Mirror"
        if kind == "object":
            return "[E] Push Platform"
        if kind == "symbol":
            return "[E] Activate Symbol" if target.get("detail") != "Active" else "Symbol Active"
        if kind == "light":
            return "[E] Inspect Light Source"
        if kind == "exit":
            return "[E] Interact with Exit Door"
        if kind == "door":
            state = target.get("detail")
            return "[E] Replay Room" if state == "complete" else "[E] Enter Room"
        return "[E] Interact"

    # ------------------------------------------------------------------ interaction
    def interact(self) -> None:
        if self.ui.modal_open() or self.ui.results.visible or self.ui.airis.open:
            return
        target = self.current_target()
        if target is None:
            self.ui.notify(voice.no_target_line(self.rewards.actions), "text_sandstone")
            return
        kind = target.get("kind")
        if kind == "door":
            self.enter_room(target["id"])
            return
        if self.manager is None:
            return
        if kind == "mirror":
            self.apply_action(RotateMirror(mirror_id=target["id"]))
        elif kind == "object":
            direction = self.push_direction(target["cell"])
            self.apply_action(MoveObject(object_id=target["id"], direction=direction))
        elif kind == "symbol":
            self.apply_action(ActivateSymbol(symbol_id=target["id"]))
        elif kind == "light":
            from puzzle.state import DIR_NAMES
            self.ui.notify("The light source is fixed, pointing %s." % DIR_NAMES[self.manager.layout.light_dir])
        elif kind == "exit":
            if self.manager.solved:
                self.complete_room()
            else:
                status = self.manager.status()
                self.ui.notify(voice.blocked_exit_line(int(status["symbols_remaining"]),
                                                       self.rewards.actions), "state_amber")

    def push_direction(self, cell) -> int:
        px, py = self.player.x, self.player.y
        wx, wy = cell_centre(self.player.config, cell)
        dx, dy = wx - px, wy - py
        if abs(dx) >= abs(dy):
            return 1 if dx > 0 else 3
        return 0 if dy > 0 else 2

    @staticmethod
    def _action_event(action) -> str:
        name = type(action).__name__
        if name == "RotateMirror":
            return "mirror_rotation"
        if name == "ActivateSymbol":
            return "symbol_activation"
        return "object_interaction"

    def apply_action(self, action) -> bool:
        return self._apply_room_action(action).ok

    def _apply_room_action(self, action) -> ActionResult:
        if self.manager is None:
            return ActionResult(ok=False, reason="There is no active room")
        symbols_before = self.manager.symbols.active_count(self.manager.state)
        result = self.manager.apply(action)
        if not result.ok:
            # a refused move still pays, and the line carries the puzzle's own reason
            reward = self.rewards.on_invalid()
            self.ui.hud.set_shards(reward.total, reward.streak)
            self.ui.hud.flash_gain(reward.shards)
            # one refusal, one place: the amber line at the interaction region
            self.ui.notify(voice.invalid_line(result.reason, self.rewards.actions), "state_amber")
            return result
        deviated = self.plan_key is not None and self.plan.result.actions and action != self.plan.result.actions[0]
        self.local_guide.cancel()
        self.narrator.stop()
        symbols_after = self.manager.symbols.active_count(self.manager.state)
        self.visual.highlight(None)
        reward = self.rewards.on_action(result.changed, symbols_before, symbols_after)
        self.ui.hud.set_shards(reward.total, reward.streak)
        self.ui.hud.flash_gain(reward.shards)
        if reward.kind == "symbol":
            line = "%s +%d light." % (voice.symbol_line(self.rewards.actions), reward.shards)
        else:
            line = voice.gain_line(reward.shards, self.rewards.actions)
        self.ui.hud.set_airis_line(line)
        self.visual.update(self.manager)
        self.audio.play(self._action_event(action))
        self.refresh_hud()
        if self.guided:
            self.guide_next(full=bool(deviated) and self.exec_controller is None)
        if self.airis_open() and self.exec_controller is None and self.airis.last_report is not None:
            if self.manager.state.key() != self.airis.last_report_key:
                self.ui.airis.set_status_text("State changed: ask again for a current plan")
        if not self.manager.solved:
            self._solved_timer = None
        return result

    def reward_exploration(self) -> None:
        """Walking somewhere new pays a shard, so even a wandering turn gains something."""
        if self.player is None:
            return
        reward = self.rewards.on_explore(self.player.to_cell(self.player.x, self.player.y))
        if not reward.paid:
            return
        self.ui.hud.set_shards(reward.total, reward.streak)
        self._explore_notes += 1
        if not self.guided and self._explore_notes % 6 == 1:
            line = voice.explore_line(self._explore_notes)
            self.ui.hud.set_airis_line("%s +%d light." % (line, reward.shards))

    def toggle_guidance(self):
        if self.mode not in self.PLAY_MODES or self.ui.modal_open() or self.airis_open():
            return
        self.guided = not self.guided
        self.ui.hud.set_airis_state("Guiding" if self.guided else "Idle")
        if self.guided:
            self.guide_next()
        else:
            self.visual.highlight(None)
            self.local_guide.cancel()
            self.narrator.stop()
            self.ui.hud.set_airis_line("Guide off. Press G to bring back my tips.")

    def cat_step(self):
        if self.ui.modal_open() or self.ui.results.visible or self.mode not in self.PLAY_MODES:
            return
        if self.mode == "hall":
            self._ui_key("enter")
            return
        if self.airis_open():
            self.close_airis()
        if self.manager.solved:
            return
        self.selected_platform = None
        report = self.current_plan()
        if not report.result.actions:
            self.ui.hud.set_airis_line(report.hint())
            return
        self.guided = True
        self.ui.hud.set_airis_state("Guiding")
        self.apply_action(report.result.actions[0])
        self.audio.play("airis_feedback", force=True)

    def current_plan(self):
        key = (self.manager, self.manager.state.key())
        if key != self.plan_key:
            self.plan, self.comparison, self.reason = self.airis.recommend(self.manager)
            self.plan_key = key
            self.ui.hud.set_ranking(self.comparison, self.plan.algorithm)
            if self.room_search_result is None:
                self.room_search_result = self.plan.result
        return self.plan

    def ask_owl(self, automatic=False):
        if self.mode != "room" or self.ui.modal_open() or self.ui.results.visible or self.manager.solved:
            return
        if self.exec_controller and self.exec_controller.running:
            return
        if self.ontology is None:
            self.ui.notify("Ontology unavailable", "state_amber")
            return
        plan = self.current_plan()
        facts = snapshot(self.ontology, self.manager.layout, plan)
        self.owl_fallback = choices(facts).get("symbols", "plain")
        self.owl_automatic = automatic
        if not automatic:
            self.narrator.stop()
            self.ui.hud.set_airis_line("Qwen  |  Reading this room's ontology...")
        self.local_guide.ask(facts)

    def update_owl(self):
        reply = self.local_guide.poll()
        if reply is None:
            return
        if not reply:
            reply = (self.owl_fallback,)
            self.ui.hud.ask_button.set_label("OWL facts   [Q]")
        else:
            self.ui.hud.ask_button.set_label("Qwen + OWL   [Q]")
        if self.owl_automatic:
            if self.narrator.queue:
                self.narrator.queue.insert(1, reply[0])
            else:
                self.narrator.queue.extend(reply)
        else:
            moves = list(instructions(self.current_plan().result.actions))
            self.narrator.say(*reply, *moves[:1])

    def hear_plan(self):
        if self.mode != "room" or self.ui.modal_open() or self.ui.results.visible:
            return
        if self.exec_controller and self.exec_controller.running:
            return
        self.guide_next(full=True)

    def guide_next(self, full=False):
        self.local_guide.cancel()
        if not self.airis_open():
            self.ui.hud.set_airis_state("Guiding" if self.guided else "Hint")
        if self.mode == "hall":
            era = self.room_manager.current_era
            room = self.room_manager.next_uncompleted(era)
            if not room:
                self.visual.highlight(None)
                self.narrator.say("last")
                return
            door = next(d for d in self.player.config.doors if d.room_id == room)
            self.visual.highlight(door.cell)
            self.narrator.say("hall")
            return
        if self.manager.solved:
            self.visual.highlight(None)
            self.narrator.say("done")
            return
        report = self.current_plan()
        if not report.result.actions:
            self.visual.highlight(None)
            self.ui.hud.set_airis_line(report.hint())
            return
        action = report.result.actions[0]
        if isinstance(action, RotateMirror):
            cell = self.manager.layout.mirror_spec(action.mirror_id).cell
        elif isinstance(action, ActivateSymbol):
            cell = self.manager.layout.symbol_spec(action.symbol_id).cell
        else:
            cell = self.manager.state.object_cells()[action.object_id]
        self.visual.highlight(cell)
        cues = list(instructions(report.result.actions))
        if full:
            self.narrator.say(NAMES[report.algorithm], self.reason, *cues)
            if not self.headless:
                self.ask_owl(automatic=True)
        elif not (self.exec_controller and self.exec_controller.running):
            self.narrator.say(cues[0])

    def show_hint(self) -> None:
        if self.ui.modal_open() or self.ui.results.visible or self.mode not in self.PLAY_MODES:
            return
        self.guide_next()
        self.audio.play("airis_feedback")
        if self.mode == "room":
            report = self.current_plan()
            if self.ui.airis.open:
                self.ui.airis.set_solution_text(report.hint())
            elif not self.overhead and not self.manager.solved:
                self.set_overhead(True)

    def refresh_hud(self) -> None:
        if self.manager is None or not self.ui.hud.visible:
            return
        if not self.manager.solved:
            self.current_plan()
        self.ui.hud.set_status(self.manager.status())
        era = self.manager.layout.era
        self.ui.hud.set_progress(self.room_manager.progress.count(era), 5)
        self.ui.hud.set_shards(self.rewards.total, self.rewards.streak)
        room_id = self.manager.layout.room_id
        footer = "%s  -  %s" % (self.ontology_view.consistency_line(),
                                self.ontology_view.counts_line())
        lines = list(self.ontology_view.room_lines(room_id))
        if len(lines) >= 4:
            lines[3] = "Default: " + lines[3]
        self.ui.hud.set_ontology(lines, footer)

    # ------------------------------------------------------------------ solving
    def check_solved(self, dt: float) -> None:
        if self.mode != "room" or self.manager is None:
            return
        if not self.manager.solved:
            return
        if self._solved_timer is None:
            self._solved_timer = 0.0
            return
        self._solved_timer += dt
        if self._solved_timer > 1.0:
            self.complete_room()

    def complete_room(self) -> None:
        if self.manager is None or not self.manager.solved:
            return
        room_id = self.manager.layout.room_id
        era = self.manager.layout.era
        self.room_manager.complete_room(room_id)
        self._solved_timer = None
        if self.room_search_result is not None:
            self.search_history.append(self.room_search_result)
        solve_reward = self.rewards.on_solve()
        self.ui.hud.set_shards(solve_reward.total, solve_reward.streak)
        info = {
            "era_name": self.room_manager.era_name(era),
            "room_name": self.manager.layout.name,
            "shards": solve_reward.total,
            "best_streak": self.rewards.best_streak,
            "feedback": "%s All %d symbols active and one shadow path reaches the door."
                        % (voice.solved_line(room_id), self.manager.layout.required_symbols),
            "completed": self.room_manager.progress.count(era),
            "result": self.room_search_result,
        }
        self.hide_overlays()
        self.record_journey(room_id)
        self.audio.play("puzzle_success")
        self.ui.show_hud(False)
        self.ui.set_screen(RoomCompleteScreen(self.ui, self, info,
                                              on_continue=self.after_room_complete,
                                              on_hall=self.exit_room))
        if self.room_manager.era_complete(era):
            self._pending_era_complete = era
        else:
            self._pending_era_complete = None

    def after_room_complete(self) -> None:
        era = getattr(self, "_pending_era_complete", None)
        self._pending_era_complete = None
        if era is not None:
            self.show_era_complete(era)
        else:
            self.exit_room()

    def show_era_complete(self, era: int) -> None:
        self.audio.play("era_completion")
        self.hide_overlays()
        self.ui.show_hud(False)
        self.ui.purge_stray_overlays()
        eras_done = self.room_manager.progress.eras_complete(self.eras_data["eras"])
        next_era = era + 1 if era < 3 else None
        next_line = ""
        if next_era is not None:
            nxt = self.room_manager.era(next_era)
            next_line = "Next: %s, Main Hall %s. Unlocked." % (nxt["name"], self.configs[nxt["hall"]].name)
        info = {"era_name": self.room_manager.era_name(era),
                "rooms_done": self.room_manager.progress.total(),
                "eras_done": eras_done,
                "next_line": next_line}
        self.ui.set_screen(EraCompleteScreen(self.ui, self, info,
                                             on_continue=(lambda: self._advance_era(era)),
                                             on_select=self.show_era_select))

    def _advance_era(self, era: int) -> None:
        if era < 3:
            self.show_veil(era + 1)
        else:
            self.show_final()

    def show_veil(self, era: int) -> None:
        """The era transition: the veil thins before the next hall opens."""
        self.hide_overlays()
        self.mode = "veil"
        self.ui.show_hud(False)
        self.base.set_bg(OBSIDIAN_BG)
        self.teardown_world()
        name = self.room_manager.era(era)["name"]
        self.ui.set_screen(VeilScreen(self.ui, self, era, name,
                                      on_done=(lambda: self.enter_era(era))))

    def show_final(self) -> None:
        self.hide_overlays()
        self.ui.show_hud(False)
        self.ui.purge_stray_overlays()
        searches = len(self.search_history)
        nodes = sum(r.nodes_explored for r in self.search_history)
        cost = sum(r.cost or 0 for r in self.search_history)
        era_lines = []
        for era in self.eras_data["eras"]:
            era_lines.append("%s  -  %d of 5 rooms, %s" % (era["name"],
                                                           self.room_manager.progress.count(era["id"]),
                                                           era["algorithm"]))
        info = {"rooms_done": self.room_manager.progress.total(),
                "eras_done": self.room_manager.progress.eras_complete(self.eras_data["eras"]),
                "searches": searches, "nodes": nodes, "cost": cost, "era_lines": era_lines,
                "light": self.rewards.total, "best_streak": self.rewards.best_streak}
        self.mode = "final"
        self.ui.show_hud(False)
        self.ui.set_screen(FinalScreen(self.ui, self, info, on_menu=self.show_menu))

    # ------------------------------------------------------------------ AIRIS
    def airis_open(self) -> bool:
        return self.ui.airis.open

    def toggle_airis(self) -> None:
        if self.ui.modal_open() or self.ui.results.visible:
            return
        if self.mode == "hall":
            self.show_hint()
            if not self.overhead:
                self.set_overhead(True)
            return
        if self.mode != "room" or self.manager is None:
            return
        if self.ui.airis.open:
            self.close_airis()
            return
        self.open_airis()

    def open_airis(self) -> None:
        self.last_drag = None
        self.audio.play("airis_feedback")
        self.ui.clear_notifications()
        self.ui.hud.set_prompt("")
        self.ui.show_airis(True)
        self.ui.hud.set_airis_state("Analysing")
        self.base.draw(1)
        report = self._show_current_airis_report()
        self.ui.airis.set_solution_text(report.hint())
        self.ui.airis.set_selected(0)
        self.ui.hud.set_airis_state("Reporting")

    def close_airis(self) -> None:
        self.exec_controller = None
        self.ui.show_airis(False)
        self.ui.hud.set_airis_state("Guiding" if self.guided else "Idle")

    def _show_current_airis_report(self):
        report = self.current_plan()
        summary = report.state_summary
        extra = self.ontology_line(self.manager.layout.room_id)
        if extra:
            summary = "%s\n%s" % (summary, extra)
        self.ui.airis.show_report(report, report.objective, summary)
        self.ui.airis.set_steps([])
        return report

    def airis_option(self, index: int) -> None:
        if self.manager is None:
            return
        controller = self.exec_controller
        if controller is not None and not controller.finished:
            if index == 3 and not controller.running:
                self.airis_execute_next()
                return
            if index == 4 and controller.running:
                self.airis_execute_stop()
                return
        self.exec_controller = None
        report = self._show_current_airis_report()
        if index == 0 or not report.result.actions:
            self.ui.airis.set_solution_text(report.hint())
        elif index == 1:
            self.ui.airis.set_solution_text(report.next_move())
        elif index == 2:
            self.hear_plan()
            self.ui.airis.set_steps(self.airis.step_lines(report))
            self.ui.airis.set_solution_text("Full solution: %d actions." % len(report.steps))
        elif index == 3:
            self.exec_controller = ExecutionController(self.manager, report, apply_action=self._apply_room_action)
            self.ui.airis.set_solution_text("Select Step by Step again for each move.")
            self.airis_execute_next()
        elif index == 4:
            self.exec_controller = ExecutionController(self.manager, report, apply_action=self._apply_room_action)
            self.exec_controller.start()
            self.ui.airis.set_steps(self.airis.step_lines(report), current=0)
            self.ui.airis.set_solution_text("Select Automatic Execution again to stop.")

    def airis_execute_next(self) -> None:
        if self.exec_controller is None or self.manager is None:
            return
        self.exec_controller.step()
        self.on_airis_execution_step()

    def airis_execute_stop(self) -> None:
        if self.exec_controller is not None:
            self.exec_controller = None
            self.ui.airis.set_status_text("Execution stopped")

    def on_airis_execution_step(self) -> None:
        controller = self.exec_controller
        if controller is None:
            return
        self.ui.airis.set_steps(self.airis.step_lines(controller.report), current=controller.index)
        if controller.errors:
            self.ui.airis.set_status_text("Execution stopped: %s" % controller.errors[-1])
        elif controller.finished:
            self.ui.airis.set_status_text("Execution finished")

    # ------------------------------------------------------------------ results
    def show_results(self, result, comparison: str = "") -> None:
        self.ui.results.show(result, comparison)

    def close_results(self) -> None:
        pass

    # ------------------------------------------------------------------ transitions
    def fade_to(self, callback, duration: float = 0.35) -> None:
        self._fade = duration
        self.fade_panel.show()
        self.fade_panel.setColorScale(1, 1, 1, 1)
        callback()
        self._fade_target = 0.0

    def update_fade(self, dt: float) -> None:
        if self._fade > 0:
            self._fade -= dt
            alpha = max(0.0, min(1.0, self._fade / 0.35))
            self.fade_panel.setColorScale(1, 1, 1, alpha)
            if self._fade <= 0:
                self.fade_panel.hide()

    # ------------------------------------------------------------------ data for screens
    def eras(self) -> List[dict]:
        out = []
        for era in self.eras_data["eras"]:
            hall = self.configs[era["hall"]]
            difficulty = era["difficulty_label"]
            if self.ontology is not None:
                # the ontology is the declared source for difficulty
                difficulty = self.ontology.difficulty(era["hall"]).capitalize() or difficulty
            out.append({"id": era["id"], "name": era["name"], "hall_name": hall.name,
                        "algorithm": era["algorithm"], "difficulty_label": difficulty,
                        "description": era["description"].replace("\n", " ")})
        return out

    def ontology_line(self, room_id: str) -> str:
        if self.ontology is None:
            return ""
        try:
            return self.ontology.describe(room_id)
        except Exception:
            return ""

    def room_ids(self, era_id: int) -> List[str]:
        """The chambers of one era, in the order the era lists them."""
        return self.room_manager.room_ids(era_id)

    def room_config(self, room_id: str):
        return self.configs[room_id]

    def room_complete(self, era_id: int, room_id: str) -> bool:
        return self.room_manager.progress.is_complete(era_id, room_id)

    def era_unlocked(self, era_id: int) -> bool:
        return self.room_manager.era_unlocked(era_id)

    def era_complete_count(self, era_id: int) -> int:
        return self.room_manager.progress.count(era_id)

    def era_name(self, era_id: int) -> str:
        return self.room_manager.era_name(era_id)
