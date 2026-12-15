"""Walk every screen and capture it, so the interface can be checked frame by frame.

    python3 tools/ui_tour.py

Writes ui_tour/*.png in the project and prints one line per screen with the widgets it
built, so a missing or empty screen is visible in the log and in the images.
"""
from __future__ import annotations

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from render import mats                                            # noqa: E402
mats.init_materials()

from game.game_manager import GameManager                          # noqa: E402
from render.viewer import Game                                     # noqa: E402

OUT = os.path.join(ROOT, "ui_tour")


def shot(game, name, res):
    path = os.path.join(OUT, name + ".png")
    game.draw(2)
    game.capture(path, n=2)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    res.append((name, size))
    print("%-22s %8d bytes" % (name, size))


def main(argv):
    with tempfile.TemporaryDirectory(prefix="agentraa_tour_") as folder:
        return tour(os.path.join(folder, "journey.json"))


def tour(save_path):
    os.makedirs(OUT, exist_ok=True)
    game = Game(1600, 900, post=False)
    gm = GameManager(game, headless=True)
    gm.save_path = save_path
    res = []

    shot(game, "01_splash", res)
    gm.show_menu()
    shot(game, "02_main_menu", res)
    gm.show_settings()
    shot(game, "03_settings", res)
    gm._close_settings()
    gm.show_story()
    shot(game, "04_story", res)
    gm.show_era_select()
    shot(game, "05_era_select", res)

    # unlock the later eras so their cards render in their unlocked state too
    for room_id in gm.room_manager.room_ids(1):
        gm.room_manager.progress.mark_complete(1, room_id)
    gm.show_era_select()
    shot(game, "06_era_select_unlocked", res)

    gm.enter_era(1)
    shot(game, "07_main_hall", res)
    gm.enter_room("era1_sunken_entrance")
    shot(game, "08_room_hud", res)
    gm.ui.hud.set_prompt("[E] Rotate Mirror", "Mirror M1")
    shot(game, "09_interaction_prompt", res)
    gm.open_airis()
    gm.airis_option(2)
    shot(game, "10_airis_full_solution", res)
    gm.show_results(gm.room_search_result, "A* expanded fewer states than BFS on this puzzle.")
    shot(game, "11_results", res)
    gm.ui.results.close()
    gm.close_airis()
    gm.open_pause()
    shot(game, "12_pause", res)
    gm.close_pause()
    gm.room_manager.progress.completed = {}
    for action in gm.search.solve(gm.manager, "BFS").actions:
        gm.apply_action(action)
    gm.complete_room()
    shot(game, "13_room_complete", res)
    for room_id in gm.room_manager.room_ids(1):
        gm.room_manager.progress.mark_complete(1, room_id)
    gm.show_era_complete(1)
    shot(game, "14_era_complete", res)
    gm.room_manager.progress.completed = {}
    for era in gm.eras_data["eras"]:
        for room_id in gm.room_manager.room_ids(era["id"]):
            gm.room_manager.progress.mark_complete(era["id"], room_id)
    gm.show_final()
    shot(game, "15_final", res)

    blank = [name for name, size in res if size < 20000]
    print("\n%d screens captured, %d suspiciously small: %s" % (len(res), len(blank), ", ".join(blank) or "none"))
    game.destroy()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
