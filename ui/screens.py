"""Every full screen in the game (INTERFACE.md section 5), except the in-game ones.

Each screen builds its own widgets, reports keyboard focus for arrow-key navigation,
and forwards choices to the game manager through callbacks. Screens render state and
nothing else.
"""
from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional, Sequence

from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode

from . import theme
from .widgets import Button, Image, Label, Panel, PipRow, Slider, Table, Widget, UIKit

ROMAN = {1: "I", 2: "II", 3: "III"}


class Screen:
    def __init__(self, ui: UIKit, ctx):
        self.ui = ui
        self.ctx = ctx
        self.widgets: List[Widget] = []
        self.focusables: List[Button] = []
        self.focus = 0

    # ------------------------------------------------------------------ lifecycle
    def build(self) -> None:
        pass

    def destroy(self) -> None:
        for w in self.widgets:
            w.destroy()
        self.widgets = []
        self.focusables = []

    def tick(self, dt: float) -> None:
        pass

    # ------------------------------------------------------------------ input
    def add_button(self, btn: Button, focusable: bool = True) -> Button:
        self.widgets.append(btn)
        if focusable and btn.enabled:
            self.focusables.append(btn)
        return btn

    def refresh_focus(self) -> None:
        for i, btn in enumerate(self.focusables):
            btn.set_selected(i == self.focus)

    def move_focus(self, delta: int) -> None:
        if not self.focusables:
            return
        self.focus = (self.focus + delta) % len(self.focusables)
        self.refresh_focus()

    def activate(self) -> None:
        if self.focusables:
            self.focusables[self.focus].release()

    def key(self, name: str) -> bool:
        if name in ("arrow_down", "down"):
            self.move_focus(1)
            return True
        if name in ("arrow_up", "up"):
            self.move_focus(-1)
            return True
        if name in ("enter", "return"):
            self.activate()
            return True
        return False

    def click(self, px: float, py: float) -> bool:
        for i, btn in enumerate(self.focusables):
            if btn.contains(px, py):
                self.focus = i
                self.refresh_focus()
                btn.release()
                return True
        return False

    def hover(self, px: float, py: float) -> None:
        for btn in self.focusables:
            btn.hover(btn.contains(px, py))

    # ------------------------------------------------------------------ helpers
    def full_scrim(self, alpha: int = 210) -> Panel:
        ui = self.ui
        p = Panel(ui, 0, 0, ui.screen_w, ui.screen_h, "scrim", alpha=alpha)
        self.widgets.insert(0, p)
        return p

    def title(self, text: str, y: float = 96, size: Optional[int] = None, colour: str = "accent_gold") -> Label:
        lab = Label(self.ui, text, self.ui.screen_w / 2.0, y, size or theme.TYPE_SCALE["display_l"],
                    colour, align="center", font="display")
        self.widgets.append(lab)
        return lab

    def subtitle(self, text: str, y: float) -> Label:
        lab = Label(self.ui, text, self.ui.screen_w / 2.0, y, theme.TYPE_SCALE["body_m"],
                    "text_sandstone", align="center")
        self.widgets.append(lab)
        return lab

    def key_hints(self, text: str) -> Label:
        lab = Label(self.ui, text, self.ui.screen_w / 2.0, self.ui.screen_h - 40,
                    theme.TYPE_SCALE["micro"], "text_sandstone", align="center")
        self.widgets.append(lab)
        return lab


# --------------------------------------------------------------------------- splash
class SplashScreen(Screen):
    def __init__(self, ui, ctx, on_done: Callable[[], None]):
        Screen.__init__(self, ui, ctx)
        self.on_done = on_done
        self.hold = 1.8
        self.elapsed = 0.0

    def build(self) -> None:
        ui = self.ui
        self.full_scrim(255)
        self.widgets.append(Image(ui, theme.icon_image("ankh", 96, "accent_gold"),
                                  ui.screen_w / 2.0 - 48, 250, 96, 96))
        self.widgets.append(Label(ui, "AGENT-RAA", ui.screen_w / 2.0, 380, theme.TYPE_SCALE["display_xl"],
                                  "accent_gold", align="center", font="display"))
        self.widgets.append(Label(ui, "SHADOWS OF AI", ui.screen_w / 2.0, 450, theme.TYPE_SCALE["heading_s"],
                                  "text_ivory", align="center"))
        self.widgets.append(Label(ui, "Explore the Shadows. Unlock the Intelligence.",
                                  ui.screen_w / 2.0, 500, theme.TYPE_SCALE["body_s"],
                                  "text_sandstone", align="center"))
        self.widgets.append(Panel(ui, ui.screen_w / 2.0 - 120, 620, 240, 6, "sunken"))
        self.bar = Image(ui, theme.panel_image(8, 6, "raised", accent="accent_gold"),
                         ui.screen_w / 2.0 - 120, 620, 8, 6)
        self.loading = Label(ui, "Preparing the temple", ui.screen_w / 2.0, 644,
                             theme.TYPE_SCALE["micro"], "text_sandstone", align="center")
        self.widgets.extend([self.bar, self.loading])

    def tick(self, dt: float) -> None:
        self.elapsed += dt
        ratio = min(1.0, self.elapsed / max(0.001, self.hold))
        self.bar.node.setScale(max(4.0, 120 * ratio), 3, 1)
        if ratio >= 1.0:
            self.on_done()

    def key(self, name: str) -> bool:
        return True


# --------------------------------------------------------------------------- main menu
class MainMenuScreen(Screen):
    def __init__(self, ui, ctx, on_start, on_continue, on_settings, on_exit, on_chambers=None):
        Screen.__init__(self, ui, ctx)
        self.on_start = on_start
        self.on_continue = on_continue
        self.on_settings = on_settings
        self.on_exit = on_exit
        self.on_chambers = on_chambers
        self.confirming_exit = False

    def build(self) -> None:
        from render.airis import egypt
        from render.character import Character
        from render.mats import Scene

        game = self.ctx.base
        game.camLens.setFov(55)
        game.look((0, -7.6, 2.75), (0, 0, 1.35))
        game.set_env(sky=(.77, .81, .91), ground=(.49, .43, .39), ambient=1.0,
                     sunDir=(.35, .6, -.8), sunColor=(1, .93, .80), fogNear=22, fogFar=62)
        game.add_light((-1.2, -3.5, 3.6), (1, .9, .8), 9, 1.2)
        game.add_light((2.6, -1.1, 3.5), (1, .65, .26), 6, 1.7)
        game.add_light((.35, -.4, 1.5), (.09, .75, 1), 4, 1.2)
        self.stage = game.root.attachNewNode("menu_stage")
        self.stage.setX(1.34)
        stone = Scene("sun_dial")
        for z, radius, material in ((-.03, 1.62, "lapis"), (.17, 1.55, "gold"),
                                     (.28, 1.46, "basalt"), (.37, 1.27, "gold")):
            stone.part(material).cylinder((0, 0, z), radius, .14, 48)
        stone.part("cyan_soft").torus((0, 0, .45), 1.18, .018, 64, 6)
        stone.build(self.stage, game.shader, game.tex, ao=False)
        dial = Scene("halo")
        for radius, material in ((1.41, "gold"), (1.48, "gold_glow"), (1.75, "gold")):
            dial.part(material).torus((0, 0, 0), radius, .013, 96, 6, axis="y")
        for i in range(48):
            angle = i * math.pi / 24
            radius = 1.63
            dial.part("cyan_soft" if i % 4 == 0 else "gold").sphere(
                (radius * math.cos(angle), 0, radius * math.sin(angle)),
                .047 if i % 4 == 0 else .019, 8, 6)
        self.halo = dial.build(self.stage, game.shader, game.tex, ao=False)
        self.halo.setPos(0, .95, 1.55)
        self.explorer = Character(game)
        hero = self.explorer.build(self.stage)
        hero.setPos(-.35, 0, .46)
        hero.setScale(1.16)
        self.explorer.facing = 185
        self.explorer.update(0, False, False, 185)
        self.cat = egypt(game, (.61, -.12, .46), (-24, 0, 0), .93, parent=self.stage)
        self.elapsed = 0
        ui = self.ui
        self.widgets.append(Image(ui, theme.icon_image("ankh", 72, "accent_gold"), 96, 120, 72, 72))
        self.widgets.append(Label(ui, "AGENT-RAA", 96, 220, theme.TYPE_SCALE["display_l"],
                                  "accent_gold", font="display"))
        self.widgets.append(Label(ui, "SHADOWS OF AI", 96, 268, theme.TYPE_SCALE["heading_s"], "text_ivory"))
        self.widgets.append(Label(ui, "Fifteen puzzles. One temple. A very opinionated cat.", 96, 304,
                                  theme.TYPE_SCALE["body_s"], "text_sandstone"))
        x, y = 96, 420
        self.start_btn = self.add_button(Button(ui, "Start Game", x, y, 320, 44,
                                                on_activate=self.on_start, kind="primary"))
        saved = False
        try:
            saved = bool(self.ctx.has_save())
        except Exception:
            saved = False
        self.continue_btn = self.add_button(
            Button(ui, "Continue", x, y + 68, 320, 44, on_activate=self.on_continue,
                   enabled=saved, reason="" if saved else "No saved journey yet"),
            focusable=saved)
        if self.on_chambers is not None:
            self.chambers_btn = self.add_button(
                Button(ui, "The Chambers", x, y + 136, 320, 44, on_activate=self.on_chambers))
        self.settings_btn = self.add_button(Button(ui, "Settings", x, y + 204, 320, 44,
                                                   on_activate=self.on_settings))
        self.exit_btn = self.add_button(Button(ui, "Exit", x, y + 260, 320, 44,
                                               on_activate=self._ask_exit, kind="destructive"))
        self.confirm_label = Label(ui, "", x, y + 324, theme.TYPE_SCALE["body_s"], "state_amber")
        self.widgets.append(self.confirm_label)
        self.key_hints("Up / Down  Navigate      ENTER  Select")
    def tick(self, dt):
        self.elapsed += dt
        self.explorer.update(dt, False, False, 185)
        self.halo.setR(self.elapsed * 7)
        self.cat.setH(-19 + 9 * math.sin(self.elapsed * .9))
        self.cat.setZ(.46 + .018 * math.sin(self.elapsed * 2))

    def destroy(self):
        self.stage.removeNode()
        super().destroy()
        self.refresh_focus()

    def _ask_exit(self) -> None:
        self.confirming_exit = True
        self.confirm_label.set_text("Leave the temple?  ENTER again to leave, ESC to stay.")

    def key(self, name: str) -> bool:
        if self.confirming_exit:
            if name in ("enter", "return"):
                self.on_exit()
                return True
            if name == "escape":
                self.confirming_exit = False
                self.confirm_label.set_text("")
                return True
            return True
        if name == "escape":
            return True
        return Screen.key(self, name)


# --------------------------------------------------------------------------- chambers
class ChambersScreen(Screen):
    """Every chamber in the temple, each one open to enter directly."""

    hides_hud = True

    def __init__(self, ui, ctx, on_room: Callable[[str], None], on_back: Callable[[], None]):
        Screen.__init__(self, ui, ctx)
        self.on_room = on_room
        self.on_back = on_back
        self.room_buttons: List[Button] = []

    def build(self) -> None:
        ui = self.ui
        self.title("The Chambers", 84)
        self.subtitle("Every chamber of the temple. Step into any one of them.", 126)
        eras = self.ctx.eras()
        col_w, gap = 460, 28
        total = len(eras) * col_w + (len(eras) - 1) * gap
        x0 = (ui.screen_w - total) / 2.0
        top = 190
        for i, era in enumerate(eras):
            x = x0 + i * (col_w + gap)
            done = self.ctx.era_complete_count(era["id"])
            self.widgets.append(Panel(ui, x, top, col_w, 452, "raised",
                                      accent="accent_gold" if done >= 5 else "border_bronze",
                                      corner_marks=True))
            self.widgets.append(Label(ui, "ERA %s" % ROMAN.get(era["id"], era["id"]), x + 22,
                                      top + 20, theme.TYPE_SCALE["label"], "accent_gold"))
            self.widgets.append(Label(ui, era["name"], x + 22, top + 42,
                                      theme.TYPE_SCALE["heading_m"], "text_ivory",
                                      font="display", wrap=col_w - 44, fit=True))
            self.widgets.append(Label(ui, era["hall_name"], x + 22, top + 76,
                                      theme.TYPE_SCALE["body_s"], "text_sandstone",
                                      wrap=col_w - 44, lines=1))
            self.widgets.append(PipRow(ui, x + 22, top + 104, 5, done, done if 0 < done < 5 else -1))
            for j, room_id in enumerate(self.ctx.room_ids(era["id"])):
                cfg = self.ctx.room_config(room_id)
                finished = self.ctx.room_complete(era["id"], room_id)
                btn = Button(ui, cfg.name, x + 22, top + 140 + j * 60, col_w - 44, 46,
                             on_activate=(lambda rid=room_id: self.on_room(rid)))
                self.room_buttons.append(self.add_button(btn))
                if finished:
                    self.widgets.append(Label(ui, "Complete", x + col_w - 116,
                                              top + 154 + j * 60,
                                              theme.TYPE_SCALE["micro"], "state_green"))
        self.add_button(Button(ui, "Back", ui.screen_w / 2.0 - 84, top + 480, 168, 44,
                               on_activate=self.on_back, kind="primary"))
        self.key_hints("Up / Down  Navigate      ENTER  Enter chamber      ESC  Back")
        self.refresh_focus()

    def key(self, name: str) -> bool:
        if name == "escape":
            self.on_back()
            return True
        return Screen.key(self, name)


# --------------------------------------------------------------------------- story
class StoryScreen(Screen):
    BEATS = (
        ("The temple answers to light.", "Three halls, three eras, and a door at the end of every shadow."),
        ("A mirror turns, a shadow moves.", "Redirect the light, shape the shadow, and walk the path it leaves."),
        ("A.I.R.I.S. reads the room.", "The companion searches the puzzle and offers the next action when you ask."),
    )

    def __init__(self, ui, ctx, on_done: Callable[[], None]):
        Screen.__init__(self, ui, ctx)
        self.on_done = on_done
        self.index = 0
        self.timer = 0.0

    def build(self) -> None:
        ui = self.ui
        self.scrim = Panel(ui, 0, ui.screen_h - 380, ui.screen_w, 300, "scrim", alpha=190)
        self.widgets.append(self.scrim)
        self.headline = Label(ui, "", 96, ui.screen_h - 260, theme.TYPE_SCALE["heading_m"],
                              "text_ivory", font="display")
        self.line = Label(ui, "", 96, ui.screen_h - 210, theme.TYPE_SCALE["body_m"],
                          "text_sandstone", wrap=ui.screen_w - 192)
        self.widgets.extend([self.headline, self.line])
        self.progress = Image(ui, theme.panel_image(8, 4, "raised", accent="accent_gold"), 96, 120, 8, 4)
        self.widgets.append(self.progress)
        self.widgets.append(Label(ui, "ESC  Skip", ui.screen_w - 96, ui.screen_h - 40,
                                  theme.TYPE_SCALE["micro"], "text_sandstone", align="right"))
        self.widgets.append(Label(ui, "ENTER or click  Next beat", ui.screen_w - 96, ui.screen_h - 62,
                                  theme.TYPE_SCALE["micro"], "text_sandstone", align="right"))
        self._apply()

    def _apply(self) -> None:
        headline, line = self.BEATS[min(self.index, len(self.BEATS) - 1)]
        self.headline.set_text(headline)
        self.line.set_text(line)
        ratio = (self.index + 1) / float(len(self.BEATS))
        self.progress.node.setScale(max(4.0, 480 * ratio), 2, 1)

    def tick(self, dt: float) -> None:
        self.timer += dt

    def key(self, name: str) -> bool:
        if name == "escape":
            self.on_done()
            return True
        if name in ("enter", "return", "space"):
            self.advance()
            return True
        return False

    def click(self, px: float, py: float) -> bool:
        self.advance()
        return True

    def advance(self) -> None:
        self.index += 1
        if self.index >= len(self.BEATS):
            self.on_done()
        else:
            self._apply()


# --------------------------------------------------------------------------- era selection
class EraSelectScreen(Screen):
    def __init__(self, ui, ctx, on_enter: Callable[[int], None], on_back: Callable[[], None]):
        Screen.__init__(self, ui, ctx)
        self.on_enter = on_enter
        self.on_back = on_back
        self.cards: List[Button] = []
        self.locked: List[bool] = []

    def build(self) -> None:
        ui = self.ui
        self.title("Choose Your Era", 96)
        self.subtitle("Three halls, five rooms each. Finish an era to open the next.", 140)
        eras = self.ctx.eras()
        card_w, card_h, gap = 380, 520, 24
        total = len(eras) * card_w + (len(eras) - 1) * gap
        x0 = (ui.screen_w - total) / 2.0
        top = 220
        thumb_h = 150
        for i, era in enumerate(eras):
            x = x0 + i * (card_w + gap)
            y = top
            unlocked = self.ctx.era_unlocked(era["id"])
            self.locked.append(not unlocked)
            done = self.ctx.era_complete_count(era["id"])
            accent = "accent_gold" if done >= 5 else ("accent_teal_dim" if unlocked else "border_bronze")
            self.widgets.append(Panel(ui, x, y, card_w, card_h, "raised", accent=accent, corner_marks=True))
            thumb = theme.era_thumb(era["id"], int(card_w) - 2, int(thumb_h) - 2)
            if thumb is not None:
                self.widgets.append(Image(ui, thumb, x + 1, y + 1, card_w - 2, thumb_h - 2))
            self.widgets.append(Panel(ui, x + 1, y + 1, card_w - 2, thumb_h, "sunken",
                                      accent="border_bronze", alpha=64))
            self.widgets.append(Label(ui, "ERA %s" % ROMAN.get(era["id"], era["id"]), x + 24,
                                      y + thumb_h + 22, theme.TYPE_SCALE["label"], "accent_gold"))
            self.widgets.append(Label(ui, era["name"], x + 24, y + thumb_h + 42,
                                      theme.TYPE_SCALE["heading_m"], "text_ivory", font="display",
                                      wrap=card_w - 48, fit=True))
            self.widgets.append(Label(ui, "Main Hall: %s" % era["hall_name"], x + 24,
                                      y + thumb_h + 74, theme.TYPE_SCALE["body_s"], "text_sandstone",
                                      wrap=card_w - 48, lines=1))
            self.widgets.append(Label(ui, era["description"], x + 24, y + thumb_h + 98,
                                      theme.TYPE_SCALE["body_s"], "text_sandstone",
                                      wrap=card_w - 48, lines=3))
            self.widgets.append(Label(ui, "Difficulty: %s" % era["difficulty_label"], x + 24,
                                      y + card_h - 190, theme.TYPE_SCALE["body_s"], "text_sandstone"))
            self.widgets.append(Label(ui, "Algorithm: %s" % era["algorithm"], x + 24,
                                      y + card_h - 166, theme.TYPE_SCALE["body_s"], "text_sandstone"))
            self.widgets.append(PipRow(ui, x + 24, y + card_h - 136, 5, done, done if 0 < done < 5 else -1))
            self.widgets.append(Label(ui, "%d of 5 rooms" % done, x + 24, y + card_h - 114,
                                      theme.TYPE_SCALE["micro"], "text_sandstone"))
            if done >= 5:
                status, colour, hint = "Era complete", "state_green", ""
            elif unlocked:
                status, colour, hint = "Available", "state_green", ""
            else:
                status, colour = "Locked", "state_amber"
                hint = "Finish the era before it to unlock"
            self.widgets.append(Label(ui, status, x + 24, y + card_h - 104,
                                      theme.TYPE_SCALE["body_s"], colour, wrap=card_w - 48, lines=1))
            if hint:
                self.widgets.append(Label(ui, hint, x + 24, y + card_h - 80,
                                          theme.TYPE_SCALE["micro"], "text_sandstone",
                                          wrap=card_w - 48, lines=1))
            btn = Button(ui, "Enter Era" if unlocked else "Locked", x + 24, y + card_h - 60,
                         card_w - 48, 44, on_activate=(lambda e=era["id"]: self.on_enter(e)),
                         kind="primary" if unlocked else "secondary", enabled=unlocked)
            btn.set_visible(False)
            self.cards.append(btn)
        self.back = self.add_button(Button(ui, "Back", 96, top + card_h + 28, 200, 44,
                                           on_activate=self.on_back), focusable=False)
        self.card_buttons = [Button(ui, "Open", x0 + i * (card_w + gap) + 24, top + card_h - 60,
                                    card_w - 48, 44, on_activate=(lambda e=era["id"]: self.on_enter(e)),
                                    kind="primary" if self.ctx.era_unlocked(era["id"]) else "secondary",
                                    enabled=self.ctx.era_unlocked(era["id"]))
                            for i, era in enumerate(eras)]
        for b in self.card_buttons:
            self.add_button(b)
        self.key_hints("Left / Right  Choose an era      ENTER  Enter      ESC  Back")
        self.refresh_focus()

    def key(self, name: str) -> bool:
        if name == "escape":
            self.on_back()
            return True
        if name in ("arrow_left", "left"):
            self.move_focus(-1)
            return True
        if name in ("arrow_right", "right"):
            self.move_focus(1)
            return True
        return Screen.key(self, name)


# --------------------------------------------------------------------------- pause
class PauseScreen(Screen):
    def __init__(self, ui, ctx, on_resume, on_restart, on_settings, on_menu, on_exit,
                 in_room: bool, location: str):
        Screen.__init__(self, ui, ctx)
        self.on_resume = on_resume
        self.on_restart = on_restart
        self.on_settings = on_settings
        self.on_menu = on_menu
        self.on_exit = on_exit
        self.in_room = in_room
        self.location = location

    def build(self) -> None:
        ui = self.ui
        self.full_scrim(180)
        panel_w, panel_h = 520, 470
        x, y = (ui.screen_w - panel_w) / 2.0, (ui.screen_h - panel_h) / 2.0
        self.widgets.append(Panel(ui, x, y, panel_w, panel_h, "raised", accent="border_bronze",
                                  corner_marks=True, alpha=255))
        self.widgets.append(Label(ui, "Paused", x + 24, y + 28, theme.TYPE_SCALE["heading_s"],
                                  "text_ivory", font="display"))
        self.widgets.append(Label(ui, self.location, x + 24, y + 58, theme.TYPE_SCALE["body_s"],
                                  "text_sandstone"))
        by = y + 100
        self.add_button(Button(ui, "Resume", x + 24, by, panel_w - 48, 44,
                               on_activate=self.on_resume, kind="primary"))
        self.add_button(Button(ui, "Restart Room", x + 24, by + 56, panel_w - 48, 44,
                               on_activate=self.on_restart, enabled=self.in_room,
                               reason="" if self.in_room else "Not in a puzzle room"))
        self.add_button(Button(ui, "Settings", x + 24, by + 112, panel_w - 48, 44,
                               on_activate=self.on_settings))
        self.add_button(Button(ui, "Main Menu", x + 24, by + 168, panel_w - 48, 44,
                               on_activate=self.on_menu))
        self.add_button(Button(ui, "Exit Game", x + 24, by + 224, panel_w - 48, 44,
                               on_activate=self.on_exit, kind="destructive"))
        self.widgets.append(Label(ui, "ESC  Resume", x + 24, y + panel_h - 24,
                                  theme.TYPE_SCALE["micro"], "text_sandstone"))
        self.refresh_focus()

    def key(self, name: str) -> bool:
        if name == "escape":
            self.on_resume()
            return True
        return Screen.key(self, name)


# --------------------------------------------------------------------------- settings
class SettingsScreen(Screen):
    hides_hud = True

    def __init__(self, ui, ctx, on_back: Callable[[], None], settings):
        Screen.__init__(self, ui, ctx)
        self.on_back = on_back
        self.settings = settings
        self.sliders: List[Slider] = []

    def build(self) -> None:
        ui = self.ui
        self.full_scrim(190)
        panel_w, panel_h = 720, 604
        x, y = (ui.screen_w - panel_w) / 2.0, (ui.screen_h - panel_h) / 2.0
        self.widgets.append(Panel(ui, x, y, panel_w, panel_h, "raised", accent="border_bronze",
                                  corner_marks=True, alpha=255))
        self.widgets.append(Label(ui, "Settings", x + 24, y + 28, theme.TYPE_SCALE["heading_s"],
                                  "text_ivory", font="display"))
        rows = [
            ("Master Volume", "master_volume", 0, 100, 1, "%.0f", "%"),
            ("Music Volume", "music_volume", 0, 100, 1, "%.0f", "%"),
            ("Sound Effects Volume", "sfx_volume", 0, 100, 1, "%.0f", "%"),
            ("Mouse Sensitivity", "mouse_sensitivity", 0.2, 3.0, 0.1, "%.1f", "x"),
            ("Camera Sensitivity", "camera_sensitivity", 0.2, 3.0, 0.1, "%.1f", "x"),
            ("Camera Zoom", "camera_zoom", 0.5, 1.6, 0.05, "%.2f", "x"),
        ]
        for i, (label, key, lo, hi, step, fmt, suffix) in enumerate(rows):
            s = Slider(ui, label, x + 24, y + 92 + i * 62, panel_w - 48,
                       float(self.settings.get(key, lo)), lo, hi, step,
                       on_change=(lambda value, k=key: self._changed(k, value)), fmt=fmt, suffix=suffix)
            self.sliders.append(s)
            self.widgets.append(s)
        status = ""
        try:
            status = self.ctx.audio_status()
        except Exception:
            status = "Audio: unavailable"
        self.widgets.append(Label(ui, status, x + 24, y + panel_h - 148,
                                  theme.TYPE_SCALE["body_s"], "accent_teal"))
        self.widgets.append(Label(ui, "Every change applies immediately.", x + 24,
                                  y + panel_h - 116, theme.TYPE_SCALE["micro"], "text_sandstone"))
        self.widgets.append(Label(
            ui, "WASD  Move    Right drag  Look    E  Use    F  Assist    H  Hint map    "
                "Space  Cat move    G  Guide    TAB  Map    ESC  Pause",
            x + 24, y + panel_h - 92, theme.TYPE_SCALE["micro"], "text_sandstone",
            wrap=panel_w - 48, lines=2))
        self.add_button(Button(ui, "Back", x + panel_w - 192, y + panel_h - 64, 168, 44,
                               on_activate=self.on_back, kind="primary"))

    def _changed(self, key: str, value: float) -> None:
        """A slider moved: store it and let the game push it where it belongs."""
        self.settings.set(key, value)
        handler = getattr(self.ctx, "on_setting_changed", None)
        if handler is not None:
            handler(key, value)
        self.refresh_focus()

    def key(self, name: str) -> bool:
        if name == "escape":
            self.on_back()
            return True
        if name in ("arrow_left", "left", "arrow_right", "right") and self.sliders:
            self.sliders[0].nudge(-1 if "left" in name else 1)
            return True
        return Screen.key(self, name)


# --------------------------------------------------------------------------- room complete
class RoomCompleteScreen(Screen):
    hides_hud = True

    def __init__(self, ui, ctx, info: dict, on_continue, on_hall):
        Screen.__init__(self, ui, ctx)
        self.info = info
        self.on_continue = on_continue
        self.on_hall = on_hall

    def build(self) -> None:
        ui = self.ui
        self.full_scrim(200)
        w, h = 760, 470
        x, y = (ui.screen_w - w) / 2.0, (ui.screen_h - h) / 2.0
        self.widgets.append(Panel(ui, x, y, w, h, "raised", accent="accent_gold", corner_marks=True))
        self.widgets.append(Label(ui, "Room Complete", x + 24, y + 28, theme.TYPE_SCALE["display_l"],
                                  "accent_gold", font="display"))
        self.widgets.append(Label(ui, "%s, %s" % (self.info["era_name"], self.info["room_name"]),
                                  x + 24, y + 92, theme.TYPE_SCALE["body_s"], "text_sandstone"))
        self.widgets.append(Label(ui, self.info["feedback"], x + 24, y + 122,
                                  theme.TYPE_SCALE["body_m"], "text_ivory", wrap=w - 48, lines=3))
        rows = []
        if self.info.get("result") is not None:
            result = self.info["result"]
            rows = [("Solution Cost", str(result.cost)),
                    ("Nodes Explored", str(result.nodes_explored)),
                    ("Algorithm", result.algorithm)]
        if self.info.get("shards") is not None:
            rows.append(("Light Gathered", "{:,}".format(int(self.info["shards"]))))
            rows.append(("Best Streak", str(self.info.get("best_streak", 0))))
        if rows:
            self.table = Table(ui, rows, x + 24, y + 176, 320, 30)
            self.widgets.append(self.table)
        self.widgets.append(Label(ui, "%d of 5 rooms in this era" % self.info["completed"],
                                  x + 24, y + h - 96, theme.TYPE_SCALE["body_s"], "state_green"))
        self.add_button(Button(ui, "Continue", x + 24, y + h - 74, 220, 44,
                               on_activate=self.on_continue, kind="primary", enabled=True))
        self.add_button(Button(ui, "Return to Main Hall", x + 264, y + h - 76, 260, 44,
                               on_activate=self.on_hall))
        self.refresh_focus()

    def key(self, name: str) -> bool:
        if name == "escape":
            self.on_hall()
            return True
        return Screen.key(self, name)


# --------------------------------------------------------------------------- era complete
class EraCompleteScreen(Screen):
    hides_hud = True

    def __init__(self, ui, ctx, info: dict, on_continue, on_select):
        Screen.__init__(self, ui, ctx)
        self.info = info
        self.on_continue = on_continue
        self.on_select = on_select

    def build(self) -> None:
        ui = self.ui
        self.full_scrim(200)
        w, h = 760, 396
        x, y = (ui.screen_w - w) / 2.0, (ui.screen_h - h) / 2.0
        self.widgets.append(Panel(ui, x, y, w, h, "raised", accent="accent_gold", corner_marks=True))
        self.widgets.append(Label(ui, "Era Complete", x + 24, y + 28, theme.TYPE_SCALE["display_l"],
                                  "accent_gold", font="display"))
        self.widgets.append(Label(ui, self.info["era_name"], x + 24, y + 92,
                                  theme.TYPE_SCALE["heading_s"], "text_ivory", font="display"))
        self.widgets.append(Label(ui, "5 of 5 rooms complete", x + 24, y + 128,
                                  theme.TYPE_SCALE["body_s"], "state_green"))
        pips = PipRow(ui, x + 24, y + 154, 5, 5, -1)
        self.widgets.append(pips)
        self.widgets.append(Label(ui, "Rooms completed: %d of 15" % self.info["rooms_done"],
                                  x + 24, y + 190, theme.TYPE_SCALE["metric"], "text_ivory", font="mono"))
        self.widgets.append(Label(ui, "Eras completed: %d of 3" % self.info["eras_done"],
                                  x + 24, y + 216, theme.TYPE_SCALE["metric"], "text_ivory", font="mono"))
        next_line = self.info.get("next_line", "")
        if next_line:
            self.widgets.append(Label(ui, next_line, x + 24, y + 258, theme.TYPE_SCALE["body_s"],
                                      "accent_teal", wrap=w - 48, lines=2))
        self.add_button(Button(ui, "Continue", x + 24, y + h - 62, 220, 44,
                               on_activate=self.on_continue, kind="primary", enabled=True))
        self.add_button(Button(ui, "Return to Era Selection", x + 264, y + h - 64, 280, 44,
                               on_activate=self.on_select))
        self.refresh_focus()


# --------------------------------------------------------------------------- veil
class VeilScreen(Screen):
    """The transition between eras: the veil thins, and the next era opens."""

    hides_hud = True

    def __init__(self, ui, ctx, era: int, era_name: str, on_done: Callable[[], None]):
        Screen.__init__(self, ui, ctx)
        self.era = era
        self.era_name = era_name
        self.on_done = on_done
        self.hold = 2.6
        self.elapsed = 0.0
        self._done = False

    def build(self) -> None:
        ui = self.ui
        self.full_scrim(252)
        cx = ui.screen_w / 2.0
        mid = ui.screen_h / 2.0
        self.widgets.append(Label(ui, "ERA %s" % ROMAN.get(self.era, self.era), cx, mid - 108,
                                  theme.TYPE_SCALE["label"], "accent_gold", align="center"))
        self.widgets.append(Label(ui, "The veil thins", cx, mid - 74, theme.TYPE_SCALE["display_l"],
                                  "text_ivory", align="center", font="display"))
        for dy in (-14, 34):
            self.widgets.append(Image(ui, theme.panel_image(420, 2, "raised", accent="accent_gold"),
                                      cx - 210, mid + dy, 420, 2))
        self.widgets.append(Label(ui, self.era_name, cx, mid + 52, theme.TYPE_SCALE["heading_s"],
                                  "accent_gold", align="center", font="display"))
        self.widgets.append(Label(ui, "The next hall is open. The symbols will not be the same.",
                                  cx, mid + 116, theme.TYPE_SCALE["body_s"], "text_sandstone",
                                  align="center"))
        self.add_button(Button(ui, "Continue", cx - 110, mid + 176, 220, 44,
                               on_activate=self.finish, kind="primary"))
        self.refresh_focus()

    def finish(self) -> None:
        if self._done:
            return
        self._done = True
        self.on_done()

    def tick(self, dt: float) -> None:
        self.elapsed += dt
        if self.elapsed >= self.hold:
            self.finish()

    def key(self, name: str) -> bool:
        if name in ("enter", "return", "escape", "space"):
            self.finish()
            return True
        return True


# --------------------------------------------------------------------------- final
class FinalScreen(Screen):
    hides_hud = True

    def __init__(self, ui, ctx, info: dict, on_menu: Callable[[], None]):
        Screen.__init__(self, ui, ctx)
        self.info = info
        self.on_menu = on_menu

    def build(self) -> None:
        ui = self.ui
        # a solid backing: the ending is a composition, so nothing from the room
        # behind it may show through the title, the numbers or the button
        self.widgets.append(Panel(ui, 0, 0, ui.screen_w, ui.screen_h, "solid"))
        left = ui.screen_w / 2.0 - 460.0
        column = 620
        self.widgets.append(Label(ui, "The Temple Is Open", left, 168,
                                  theme.TYPE_SCALE["display_xl"], "accent_gold", font="display"))
        self.widgets.append(Label(ui, "AGENT-RAA: Shadows of AI  -  Explore the Shadows. Unlock the Intelligence.",
                                  left, 236, theme.TYPE_SCALE["body_s"], "text_sandstone"))
        self.widgets.append(Image(ui, theme.panel_image(column, 2, "raised", accent="accent_gold"),
                                  left, 268, column, 2))
        rows = [("Rooms completed", "%d of 15" % self.info["rooms_done"]),
                ("Eras completed", "%d of 3" % self.info["eras_done"])]
        if self.info.get("light") is not None:
            rows.append(("Light gathered", "{:,}".format(int(self.info["light"]))))
            rows.append(("Best streak", str(self.info.get("best_streak", 0))))
        if self.info.get("searches"):
            rows.append(("Searches run", str(self.info["searches"])))
            rows.append(("Total nodes explored", str(self.info["nodes"])))
            rows.append(("Total solution cost", str(self.info["cost"])))
        self.table = Table(ui, rows, left, 300, column, 34)
        self.widgets.append(self.table)
        # the table grows with the ending's numbers, so the rule, the era lines and the
        # button are placed from where the table actually ends
        rows_end = 300 + len(rows) * 34 + 10
        self.widgets.append(Image(ui, theme.panel_image(column, 2, "raised", accent="accent_gold"),
                                  left, rows_end, column, 2))
        era_lines = self.info.get("era_lines", [])
        era_top = rows_end + 26
        for i, line in enumerate(era_lines):
            self.widgets.append(Label(ui, line, left, era_top + i * 28,
                                      theme.TYPE_SCALE["body_s"], "text_sandstone"))
        self.add_button(Button(ui, "Return to Main Menu", left,
                               era_top + len(era_lines) * 28 + 52, 300, 44,
                               on_activate=self.on_menu, kind="primary", enabled=True))
        self.refresh_focus()
