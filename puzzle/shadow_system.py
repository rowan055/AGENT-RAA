"""Shadow region and shadow-path connectivity.

A cell is in shadow when the beam does not reach it and it is not solid. The
shadow path is the connected component of shadow cells that contains the room's
shadow origin; the path "reaches the door" when the exit cell is in that same
component. The goal condition is that plus the symbol requirement, and it is
checked by PuzzleManager rather than here.
"""
from __future__ import annotations

from collections import deque
from typing import Dict, FrozenSet, Iterable, List, Sequence, Set, Tuple

from .state import Cell, DIR_VECTORS, RoomLayout


def shadow_cells(layout: RoomLayout, lit: FrozenSet[Cell], mirrors: Sequence[Tuple[str, int]],
                 objects: Sequence[Tuple[str, int, int]]) -> Tuple[Cell, ...]:
    """Canonical (sorted) tuple of every shadow cell in the room."""
    solid = set(layout.obstacles) | set(layout.walls)
    for oid, x, y in objects:
        solid.add((x, y))
    for spec in layout.mirrors:
        solid.add(spec.cell)
    out = []
    for cell in layout.floor_cells():
        if cell in solid:
            continue
        if cell in lit:
            continue
        out.append(cell)
    out.sort()
    return tuple(out)


def _neighbours(cell: Cell) -> Iterable[Cell]:
    x, y = cell
    for dx, dy in DIR_VECTORS.values():
        yield (x + dx, y + dy)


def component(shadow: FrozenSet[Cell], start: Cell) -> FrozenSet[Cell]:
    """Flood fill the shadow region from ``start`` (4-connected)."""
    if start not in shadow:
        return frozenset()
    seen: Set[Cell] = {start}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        for nb in _neighbours(cell):
            if nb in shadow and nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return frozenset(seen)


def path_to_exit(layout: RoomLayout, shadow: FrozenSet[Cell]) -> Tuple[bool, List[Cell]]:
    """Does one connected shadow path run from the origin to the exit door?

    Returns (connected, the cells of that path). The path is a breadth-first
    shortest route inside the shadow region, which is also what the 3D layer
    highlights when the path completes.
    """
    origin = layout.shadow_origin
    exit_cell = layout.exit_cell
    if origin not in shadow:
        return False, []
    if exit_cell not in shadow:
        return False, []
    previous: Dict[Cell, Cell] = {origin: origin}
    queue = deque([origin])
    while queue:
        cell = queue.popleft()
        if cell == exit_cell:
            route = [cell]
            while route[-1] != origin:
                route.append(previous[route[-1]])
            route.reverse()
            return True, route
        for nb in _neighbours(cell):
            if nb in shadow and nb not in previous:
                previous[nb] = cell
                queue.append(nb)
    return False, []


def shadow_summary(layout: RoomLayout, shadow: FrozenSet[Cell]) -> Dict[str, object]:
    connected, route = path_to_exit(layout, shadow)
    region = component(shadow, layout.shadow_origin)
    return {
        "connected": connected,
        "route": route,
        "cells": len(shadow),
        "origin_region": len(region),
        "origin_in_shadow": layout.shadow_origin in shadow,
        "exit_in_shadow": layout.exit_cell in shadow,
    }
