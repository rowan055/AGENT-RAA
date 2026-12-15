"""Authoring diagnostic: which symbols can the light ever reach, and which
configurations leave the shadow path connected.

    python3 tools/diag_room.py era2_hexagonal_chamber

It enumerates mirror orientations and movable-object positions (no symbol
activation), then reports, per symbol, how many configurations light it, and how
many configurations keep the shadow path connected. That tells a room's author
whether a room is solvable at all before any search is run.
"""
from __future__ import annotations

import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game.room_config import load_all                                    # noqa: E402
from puzzle.light_controller import propagate_light                       # noqa: E402
from puzzle.shadow_system import path_to_exit, shadow_cells               # noqa: E402
from puzzle.state import DIR_VECTORS, MIRROR_FACES, RoomLayout            # noqa: E402


def free_object_positions(layout: RoomLayout, oid: str) -> list:
    spec = layout.object_spec(oid)
    blocked = set(layout.walls) | set(layout.obstacles)
    blocked.add(layout.light_cell)
    blocked.add(layout.exit_cell)
    blocked.add(layout.shadow_origin)
    for m in layout.mirrors:
        blocked.add(m.cell)
    for s in layout.symbols:
        blocked.add(s.cell)
    for o in layout.objects:
        blocked.add(o.cell)
    out = []
    for cell in layout.floor_cells():
        if cell in blocked:
            continue
        out.append(cell)
    return out


def diagnose(layout: RoomLayout, cap: int = 400000) -> dict:
    mirror_ids = [m.id for m in layout.mirrors if m.rotatable]
    combos = list(itertools.product(MIRROR_FACES, repeat=len(mirror_ids))) if mirror_ids else [()]
    object_ids = [o.id for o in layout.objects if o.movable]
    positions = [free_object_positions(layout, oid) for oid in object_ids]
    object_combos = list(itertools.product(*positions)) if positions else [()]
    lit_counts = {s.id: 0 for s in layout.symbols}
    connected = 0
    total = 0
    for mcombo in combos:
        mirrors = tuple(sorted((m.id, m.orientation) for m in layout.mirrors))
        faces = dict(zip(mirror_ids, mcombo))
        mirrors = tuple(sorted((mid, faces.get(mid, f)) for mid, f in mirrors))
        for ocombo in object_combos:
            objects = tuple(sorted((oid, c[0], c[1]) for oid, c in zip(object_ids, ocombo))) \
                if object_ids else tuple(sorted((o.id, o.cell[0], o.cell[1]) for o in layout.objects))
            total += 1
            if total > cap:
                break
            lit, _ = propagate_light(layout, mirrors, objects)
            for s in layout.symbols:
                if s.cell in lit:
                    lit_counts[s.id] += 1
            shadow = shadow_cells(layout, lit, mirrors, objects)
            ok, _route = path_to_exit(layout, frozenset(shadow))
            if ok:
                connected += 1
    return {"configurations": total, "lit_counts": lit_counts, "connected": connected,
            "symbols": [s.id for s in layout.symbols]}


def main(argv):
    configs = load_all()
    wanted = [a for a in argv if not a.startswith("-")]
    for room_id in sorted(configs):
        cfg = configs[room_id]
        if cfg.kind != "room" or (wanted and room_id not in wanted):
            continue
        info = diagnose(cfg.to_layout())
        print("%-32s configs=%-6d connected=%-6d %s"
              % (room_id, info["configurations"], info["connected"],
                 " ".join("%s=%d" % (k, v) for k, v in info["lit_counts"].items())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
