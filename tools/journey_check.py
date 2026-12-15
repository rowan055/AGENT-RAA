"""Plays the whole journey headlessly and reports what actually happened.

Start menu -> three eras -> fifteen rooms solved through the player's own action
interface -> era completion -> the ending, plus a save/continue round trip. This
is the integration check: if a screen, a door, an unlock or the save file breaks,
this says so with the step it broke on.
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from render import mats
mats.init_materials()
from render.viewer import Game
from ai.search_manager import SearchManager
from game.game_manager import GameManager
from panda3d.core import Point2, Point3
from puzzle.state import ActivateSymbol, MoveObject, RotateMirror
from render.level_geometry import cell_centre


def click_cell(manager, cell):
    game = manager.base
    x, y = cell_centre(manager.player.config, cell)
    world = Point3(x, y, manager.player.config.floor_z(cell))
    screen = Point2()
    if not game.cam.node().getLens().project(game.cam.getRelativePoint(game.render, world), screen):
        raise AssertionError("Cell outside overhead view: %s" % (cell,))
    manager.click_overhead((1 + screen.x) * game.win.getXSize() / 2,
                           (1 - screen.y) * game.win.getYSize() / 2)


def play_from_above(manager, actions):
    assert manager.overhead, "The camera should stay overhead after entering a door"
    assert not manager.character.root.isHidden()
    manager._ui_key("tab")
    assert not manager.overhead
    manager._ui_key("tab")
    puzzle = manager.manager
    for action in actions:
        if isinstance(action, RotateMirror):
            click_cell(manager, puzzle.layout.mirror_spec(action.mirror_id).cell)
        elif isinstance(action, ActivateSymbol):
            click_cell(manager, puzzle.layout.symbol_spec(action.symbol_id).cell)
        elif isinstance(action, MoveObject):
            click_cell(manager, puzzle.state.object_cells()[action.object_id])
            manager._ui_key(("arrow_up", "arrow_right", "arrow_down", "arrow_left")[action.direction])
    manager._ui_key("tab")
    return puzzle.action_log == actions and not manager.overhead


class Report:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, name, ok, detail=""):
        if ok:
            self.passed += 1
            print("PASS  %s%s" % (name, ("  (%s)" % detail) if detail else ""))
        else:
            self.failed += 1
            print("FAIL  %s%s" % (name, ("  (%s)" % detail) if detail else ""))


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="agentraa_journey_") as folder:
        return check_journey(os.path.join(folder, "journey.json"))


def check_journey(save_path) -> int:
    res = Report()
    game = Game(960, 540, post=False)
    manager = GameManager(game, headless=True)
    manager.save_path = save_path

    manager.show_menu()
    res.check("main menu opens", manager.ui.screen is not None)
    manager.show_story()
    manager.show_era_select()
    res.check("era select opens", manager.ui.screen is not None)
    res.check("era 1 is open at the start", manager.room_manager.era_unlocked(1))
    res.check("era 2 is shut at the start", not manager.room_manager.era_unlocked(2))

    for era in (1, 2, 3):
        manager.enter_era(era)
        res.check("era %d hall loads" % era, manager.mode == "hall" and manager.visual is not None)
        for room_id in manager.room_manager.room_ids(era):
            cfg = manager.configs[room_id]
            manager._ui_key("tab")
            door = next(d for d in manager.player.config.doors if d.room_id == room_id)
            click_cell(manager, door.cell)
            res.check("room loads: %s" % cfg.name, manager.manager is not None)
            result = SearchManager().solve(manager.manager, cfg.algorithm)
            res.check("%s solves with %s" % (cfg.name, cfg.algorithm), result.found,
                      "%s actions, %d states" % (result.cost, result.nodes_explored))
            if not result.found:
                continue
            res.check("%s accepts the plan through map clicks" % cfg.name,
                      play_from_above(manager, result.actions))
            res.check("%s door opens on the solution" % cfg.name, manager.manager.solved)
            manager.complete_room()
            res.check("%s records completion" % cfg.name,
                      manager.room_manager.progress.is_complete(era, room_id))
            res.check("%s writes the journey to disk" % cfg.name, manager.has_save())
            manager.exit_room()
        manager.show_era_complete(era)
        res.check("era %d completion screen" % era, manager.ui.screen is not None)
        if era < 3:
            manager.enter_era(era + 1)
            res.check("era %d unlocked after era %d" % (era + 1, era),
                      manager.room_manager.era_unlocked(era + 1))

    manager.show_final()
    res.check("ending screen opens", manager.ui.screen is not None)
    res.check("ending hides the in-room hud", not manager.ui.hud.visible)
    res.check("all fifteen rooms complete", manager.room_manager.progress.total() == 15,
              str(manager.room_manager.progress.total()))

    # continue from the save: wipe the live progress, then restore it from disk
    res.check("a saved journey is offered", manager.has_save())
    manager.room_manager.progress.completed = {}
    manager.room_manager.progress.visits = {}
    manager.show_menu()
    manager.continue_journey()
    res.check("continue restores the journey", manager.room_manager.progress.total() == 15,
              str(manager.room_manager.progress.total()))
    res.check("continue lands in the world", manager.mode in manager.PLAY_MODES, manager.mode)

    game.destroy()
    print("\n%d checks passed, %d failed" % (res.passed, res.failed))
    return 0 if res.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
