"""AGENT-RAA: Shadows of AI - application entry point.

    python3 main.py                 windowed game
    python3 main.py --windowed      same, explicit
    python3 main.py --test          build every hall and room offscreen, then exit

The entry point does nothing but start the engine and hand control to GameManager
(README 13.1).
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from render import mats  # noqa: E402


def main(argv):
    headless = "--test" in argv or "--headless" in argv
    windowed = not headless
    mats.init_materials()
    from render.viewer import Game
    from game.game_manager import GameManager

    game = Game(1600, 900, fov=58, post=False, windowed=windowed)
    manager = GameManager(game, headless=headless)
    if "--owl" in argv and not (manager.ontology and manager.ontology.using_reasoner):
        error = manager.ontology.hermit_error if manager.ontology else manager.ontology_error
        print("HermiT failed to start:", error)
        game.destroy()
        return 1
    if headless:
        from tools.selftest import run_selftest
        return run_selftest(game, manager)
    game.run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
