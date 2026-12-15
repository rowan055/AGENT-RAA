"""Beam propagation: from the light source, through mirrors, around obstacles.

The result is the set of lit cells plus a list of beam segments. The segments are
what the 3D layer draws; the cells are what the shadow system and the search use.
Both come from one simulation, so what the player sees and what the algorithms
read can never disagree.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .mirror_controller import reflect
from .state import Cell, DIR_VECTORS, RoomLayout


class BeamSegment(Tuple[int, int, int, int]):
    """(x0, y0, x1, y1) in cell coordinates, inclusive."""


def _mirror_cells(mirrors: Sequence[Tuple[str, int]], layout: RoomLayout) -> Dict[Cell, int]:
    by_id = {mid: face for mid, face in mirrors}
    out: Dict[Cell, int] = {}
    for spec in layout.mirrors:
        out[spec.cell] = by_id.get(spec.id, spec.orientation)
    return out


def _object_cells(objects: Sequence[Tuple[str, int, int]]) -> Dict[Cell, str]:
    return {(x, y): oid for oid, x, y in objects}


def propagate_light(layout: RoomLayout, mirrors: Sequence[Tuple[str, int]],
                    objects: Sequence[Tuple[str, int, int]]) -> Tuple[frozenset, List[Tuple[int, int, int, int]]]:
    """Simulate the beam. Returns (lit cells, beam segments in cell coordinates)."""
    mirror_at = _mirror_cells(mirrors, layout)
    object_at = _object_cells(objects)
    walls = layout.walls
    obstacles = layout.obstacles

    x, y, direction = layout.light_cell[0], layout.light_cell[1], layout.light_dir
    lit = {(x, y)}
    segments: List[Tuple[int, int, int, int]] = []

    seg_start = (x, y)
    max_steps = 4 * layout.width * layout.height + 8
    for _ in range(max_steps):
        dx, dy = DIR_VECTORS[direction]
        nx, ny = x + dx, y + dy
        nxt = (nx, ny)
        if not layout.in_bounds(nxt) or nxt in walls:
            segments.append((seg_start[0], seg_start[1], x, y))
            break
        if nxt in obstacles or nxt in object_at:
            # Solid: the beam stops here. The obstacle itself is not lit and is not
            # part of the shadow path, so the shadow routes around it.
            segments.append((seg_start[0], seg_start[1], x, y))
            break
        lit.add(nxt)
        if nxt in mirror_at:
            outgoing = reflect(direction, mirror_at[nxt])
            segments.append((seg_start[0], seg_start[1], nx, ny))
            if outgoing is None:
                break
            direction = outgoing
            seg_start = (nx, ny)
        x, y = nx, ny
    else:
        segments.append((seg_start[0], seg_start[1], x, y))

    return frozenset(lit), segments


def light_direction_name(layout: RoomLayout) -> str:
    from .state import DIR_NAMES
    return DIR_NAMES[layout.light_dir]


def is_cell_lit(lit: frozenset, cell: Cell) -> bool:
    return cell in lit
