"""Authoring tool: find a mirror layout that makes a room solvable, then write it.

    python3 tools/design_room.py era1_sunken_entrance [--k 2] [--write]

The room's YAML is authored with its map, height map, light, symbols, shadow
origin, exit and spawn but no mirrors. This tool tries every placement of `k`
mirrors on the free floor cells and every orientation of them, keeps the ones
that light every symbol while leaving an unlit path from the shadow origin to
the exit, and prints the cheapest few. With --write it puts the best placement
into the YAML as the room's starting configuration (all mirrors at face 0, so the
room is not already solved) and leaves the rest to the solver.

Nothing here is a solution: it only proves the room has one.
"""
from __future__ import annotations

import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import yaml                                                              # noqa: E402

from game.room_config import ConfigError, load_file, parse_config         # noqa: E402
from puzzle.light_controller import propagate_light                       # noqa: E402
from puzzle.puzzle_manager import PuzzleManager                           # noqa: E402
from puzzle.shadow_system import path_to_exit, shadow_cells               # noqa: E402
from puzzle.state import MIRROR_FACES, MirrorSpec, RoomLayout             # noqa: E402
from ai.search_manager import SearchManager                               # noqa: E402

YAML_DIR = os.path.join(ROOT, "configs", "rooms")


def layout_with(cfg, mirrors):
    return RoomLayout(
        room_id=cfg.room_id, name=cfg.name, era=cfg.era, width=cfg.width, height=cfg.height,
        walls=cfg.walls, obstacles=cfg.obstacles, mirrors=tuple(mirrors), objects=cfg.objects,
        symbols=cfg.symbols, light_cell=cfg.light_cell, light_dir=cfg.light_dir,
        shadow_origin=cfg.shadow_origin, exit_cell=cfg.exit_cell,
        required_symbols=cfg.required_symbols, algorithm=cfg.algorithm, theme=cfg.theme,
        objective=cfg.objective, hint_text=cfg.description, heights=dict(cfg.heights))


def free_cells(cfg):
    blocked = set(cfg.walls) | set(cfg.obstacles)
    blocked.add(cfg.exit_cell)
    blocked.add(cfg.shadow_origin)
    blocked.add(cfg.spawn)
    for s in cfg.symbols:
        blocked.add(s.cell)
    for o in cfg.objects:
        blocked.add(o.cell)
    for m in cfg.mirrors:
        blocked.add(m.cell)
    return [c for c in cfg.floor_cells() if c not in blocked]


def solves(layout, faces):
    mirrors = tuple(sorted((m.id, faces.get(m.id, m.orientation)) for m in layout.mirrors))
    objects = tuple(sorted((o.id, o.cell[0], o.cell[1]) for o in layout.objects))
    lit, _segments = propagate_light(layout, mirrors, objects)
    if any(s.cell not in lit for s in layout.symbols):
        return False
    shadow = shadow_cells(layout, lit, mirrors, objects)
    connected, _route = path_to_exit(layout, frozenset(shadow))
    return connected


def candidates(cfg, k):
    cells = free_cells(cfg)
    for combo in itertools.combinations(cells, k):
        mirrors = [MirrorSpec(id="M%d" % (i + 1), cell=c, orientation=0) for i, c in enumerate(combo)]
        layout = layout_with(cfg, mirrors)
        ids = [m.id for m in mirrors]
        for faces_tuple in itertools.product(MIRROR_FACES, repeat=k):
            faces = dict(zip(ids, faces_tuple))
            if solves(layout, faces):
                yield combo, faces_tuple, layout


def verify(cfg, combo, algorithm):
    mirrors = [MirrorSpec(id="M%d" % (i + 1), cell=c, orientation=0) for i, c in enumerate(combo)]
    layout = layout_with(cfg, mirrors)
    manager = PuzzleManager(layout)
    result = SearchManager().solve(manager, algorithm)
    return result


def main(argv):
    wanted = [a for a in argv if not a.startswith("-")]
    if not wanted:
        print(__doc__)
        return 2
    k = 2
    for i, a in enumerate(argv):
        if a == "--k":
            k = int(argv[i + 1])
    write = "--write" in argv
    room_id = wanted[0]
    path = os.path.join(YAML_DIR, room_id + ".yaml")
    cfg = load_file(path)
    print("%s  %dx%d  symbols=%d required=%d  light=%s %s"
          % (cfg.name, cfg.width, cfg.height, len(cfg.symbols), cfg.required_symbols,
             cfg.light_cell, cfg.light_dir))
    free = free_cells(cfg)
    print("  free cells: %d, trying %d placements of %d mirrors"
          % (len(free), len(list(itertools.combinations(free, k))), k))
    found = []
    for combo, faces, layout in candidates(cfg, k):
        start = {m.id: m.orientation for m in layout.mirrors}
        if faces == tuple(start[m.id] for m in layout.mirrors):
            continue          # already solved at entry: no puzzle to play
        found.append((combo, faces))
        if len(found) >= 6:
            break
    if not found:
        print("  NO SOLVABLE PLACEMENT of %d mirrors" % k)
        return 1
    for combo, faces in found:
        result = verify(cfg, combo, cfg.algorithm)
        print("  %-28s goal faces=%s  solve=%s cost=%s"
              % (str(combo), faces, result.found, getattr(result, "cost", None)))
    combo, faces = found[0]
    if not write:
        print("  (not written; pass --write)")
        return 0
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    data["mirrors"] = [{"id": "M%d" % (i + 1), "cell": [c[0], c[1]], "orientation": 0}
                       for i, c in enumerate(combo)]
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True, width=100)
    print("  wrote %d mirrors to %s" % (len(combo), path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
