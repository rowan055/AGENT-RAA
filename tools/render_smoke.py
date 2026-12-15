"""Render one hall or room offscreen and save a PNG.

    python3 tools/render_smoke.py era1_awakening_hall [--out shot.png]
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from render import mats                                            # noqa: E402
mats.init_materials()

from game.room_config import load_all                              # noqa: E402
from puzzle.puzzle_manager import PuzzleManager                    # noqa: E402
from render.character import Character                             # noqa: E402
from render.level_geometry import RoomVisual, cell_centre, theme_for  # noqa: E402
from render.viewer import Game                                     # noqa: E402


def main(argv):
    room_id = argv[0] if argv and not argv[0].startswith("-") else "era1_awakening_hall"
    out = "smoke_%s.png" % room_id
    for i, a in enumerate(argv):
        if a == "--out":
            out = argv[i + 1]
    configs = load_all()
    cfg = configs[room_id]
    game = Game(1280, 720, fov=58, post=False, windowed=False)
    th = theme_for(cfg.theme)
    game.set_bg(th.fog)
    game.set_env(sky=th.sky, ground=th.ground, ambient=th.ambient, sunDir=(0.35, 0.6, -0.8),
                 sunColor=th.sun, fog=th.fog, fogNear=th.fog_near, fogFar=th.fog_far)
    visual = RoomVisual(game, cfg)
    visual.build()
    if cfg.kind == "room":
        manager = PuzzleManager(cfg.to_layout())
        visual.update(manager)
    ch = Character(game)
    ch.build()
    sx, sy = cell_centre(cfg, cfg.spawn)
    ch.root.setPos(sx, sy, 0.0)
    ch.root.setH(0)
    game.add_light((sx, sy, 2.4), (1.0, 0.8, 0.45), 9.0, 1.0)
    game.camLens.setFov(58)
    import math
    cam_y = -cfg.height * 2.0 * 0.62
    cam_z = cfg.width * 2.0 * 0.62
    game.cam.setPos(0.0, cam_y, cam_z)
    game.cam.lookAt(0.0, 1.0, 0.4)
    game.capture(out, n=4)
    print("saved", out, os.path.getsize(out), "bytes")
    game.destroy()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
