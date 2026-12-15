"""Measures each space in the game: scene geometry, frame time and solver time.

Geometry counts come from a real walk of the room's static root (every descendant
node, every Geom, every primitive). Frame time is split into the game's own update
and the draw, and each is the median of a fixed number of real frames with the
camera held still.

`--unmerged` rebuilds one space with one GeomNode per triangle, as a control for
what the per-material batching is worth. The offscreen test renderer is a software
rasteriser, so absolute times are not what a GPU gives; they are a consistent
baseline for comparing the same space before and after a change.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from panda3d.core import GeomTriangles

from render import mats
mats.init_materials()
from render import level_geometry
from render.viewer import Game
from game.game_manager import GameManager
from ai.search_manager import SearchManager

FRAMES = 24
TRI = GeomTriangles.getClassType()


def walk(np_, acc):
    node = np_.node()
    acc["nodes"] += 1
    if node.is_geom_node():
        acc["geomnodes"] += 1
        for i in range(node.get_num_geoms()):
            geom = node.get_geom(i)
            acc["geoms"] += 1
            acc["verts"] += geom.get_vertex_data().get_num_rows()
            for j in range(geom.get_num_primitives()):
                prim = geom.get_primitive(j)
                n = prim.get_num_primitives()
                acc["tris"] += n if prim.is_of_type(TRI) else max(0, n - 2)
    for child in np_.get_children():
        walk(child, acc)


def _median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2]


def measure(game, manager) -> dict:
    acc = {"nodes": 0, "geomnodes": 0, "geoms": 0, "verts": 0, "tris": 0}
    visual = getattr(manager, "visual", None)
    root = getattr(visual, "static_root", None)
    if root is not None and not root.is_empty():
        walk(root, acc)
    for _ in range(4):
        game.draw(1)
    logic, draw, frame = [], [], []
    for _ in range(FRAMES):
        t0 = time.perf_counter()
        manager.update(None)
        t1 = time.perf_counter()
        game.draw(1)
        t2 = time.perf_counter()
        logic.append((t1 - t0) * 1000.0)
        draw.append((t2 - t1) * 1000.0)
        frame.append((t2 - t0) * 1000.0)
    acc["logic"] = _median(logic)
    acc["draw"] = _median(draw)
    acc["ms"] = _median(frame)
    acc["lights"] = len(getattr(manager.base, "plights", []) or [])
    acc["dropped"] = len(getattr(manager, "_light_candidates", []) or []) - acc["lights"]
    return acc


def main() -> int:
    unmerged = "--unmerged" in sys.argv
    only = None
    for a in sys.argv[1:]:
        if a.startswith("--only="):
            only = a.split("=", 1)[1]
    game = Game(960, 540, post=False)
    manager = GameManager(game, headless=True)
    try:
        gsg = game.win.get_gsg()
        renderer = "%s / %s" % (gsg.get_driver_renderer(), gsg.get_driver_vendor())
    except Exception:
        renderer = "unknown"
    rows = []
    for era in (1, 2, 3):
        manager.enter_era(era)
        hall = manager.room_manager.hall_config(era)
        if only is None:
            rows.append(("hall", hall.name, measure(game, manager), 0.0, 0.0, 0.0))
        for room_id in manager.room_manager.room_ids(era):
            cfg = manager.configs[room_id]
            if only is not None and cfg.name != only:
                continue
            t0 = time.perf_counter()
            manager.enter_room(room_id)
            enter = (time.perf_counter() - t0) * 1000.0
            if unmerged:
                level_geometry.UNMERGED = True
                manager.enter_room(room_id)
                level_geometry.UNMERGED = False
            stats = measure(game, manager)
            sm = SearchManager()
            sm.solve(manager.manager, cfg.algorithm)
            t0 = time.perf_counter()
            sm.solve(manager.manager, cfg.algorithm)
            warm = (time.perf_counter() - t0) * 1000.0
            sm2 = SearchManager()
            sm2._cache.clear()
            t0 = time.perf_counter()
            sm2.solve(manager.manager, cfg.algorithm)
            cold = (time.perf_counter() - t0) * 1000.0
            rows.append(("room", cfg.name, stats, cold, warm, enter))
    print("| kind | space | nodes | geom nodes | tris | verts | lights (dropped) | enter ms | logic ms | draw ms | frame ms | solve cold ms | solve warm ms |")
    print("|" + "---|" * 13)
    for kind, name, s, cold, warm, enter in rows:
        print("| %s | %s | %d | %d | %d | %d | %d (%d) | %.0f | %.2f | %.1f | %.1f | %.1f | %.2f |" % (
            kind, name, s["nodes"], s["geomnodes"], s["tris"], s["verts"],
            s["lights"], s["dropped"], enter, s["logic"], s["draw"], s["ms"], cold, warm))
    print()
    print("renderer: %s" % renderer)
    print("mean frame ms %.1f | mean logic ms %.2f | mean draw ms %.1f | mean tris %d | mean geom nodes %d" % (
        sum(r[2]["ms"] for r in rows) / len(rows),
        sum(r[2]["logic"] for r in rows) / len(rows),
        sum(r[2]["draw"] for r in rows) / len(rows),
        sum(r[2]["tris"] for r in rows) // len(rows),
        sum(r[2]["geomnodes"] for r in rows) // len(rows)))
    game.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
