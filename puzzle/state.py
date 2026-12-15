"""Immutable puzzle state, actions and the static room layout.

The search layer (ai/) consumes only what lives in this module. Nothing here
imports Panda3D or the interface, which is what lets the search be unit-tested
without a running game (README section 12.11).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------- directions
NORTH, EAST, SOUTH, WEST = 0, 1, 2, 3
DIRECTIONS = (NORTH, EAST, SOUTH, WEST)
DIR_VECTORS = {NORTH: (0, 1), EAST: (1, 0), SOUTH: (0, -1), WEST: (-1, 0)}
DIR_NAMES = {NORTH: "north", EAST: "east", SOUTH: "south", WEST: "west"}
DIR_FROM_NAME = {v: k for k, v in DIR_NAMES.items()}

# --------------------------------------------------------------------------- mirror orientations
# Four rotation states, 45 degree steps of the reflecting plane. The two diagonal
# states turn the beam by 90 degrees; the two edge-on states let one axis pass and
# block the other, which is what makes a fourth rotation state worth having.
FACE_SLASH = 0        # "/"  : north<->east, south<->west
FACE_BACKSLASH = 1    # "\"  : north<->west, south<->east
FACE_EDGE_H = 2       # plane along the east-west axis: blocks north/south beams
FACE_EDGE_V = 3       # plane along the north-south axis: blocks east/west beams
MIRROR_FACES = (FACE_SLASH, FACE_BACKSLASH, FACE_EDGE_H, FACE_EDGE_V)
MIRROR_FACE_NAMES = {
    FACE_SLASH: "slash",
    FACE_BACKSLASH: "backslash",
    FACE_EDGE_H: "edge-east-west",
    FACE_EDGE_V: "edge-north-south",
}
MIRROR_FACE_LABELS = {
    FACE_SLASH: "/",
    FACE_BACKSLASH: "\\",
    FACE_EDGE_H: "-",
    FACE_EDGE_V: "|",
}

Cell = Tuple[int, int]

# How far one floor level stands above the one below it. A room's `height` map
# gives each floor cell a level; the puzzle graph stays two-dimensional, so the
# solver never sees the steps, only the walkable cells.
STEP_HEIGHT = 0.85


# --------------------------------------------------------------------------- actions
@dataclass(frozen=True)
class Action:
    """Base class for the three action types of the game (README 10.4)."""

    cost: int = 1

    @property
    def kind(self) -> str:
        raise NotImplementedError

    def label(self) -> str:
        raise NotImplementedError


@dataclass(frozen=True)
class RotateMirror(Action):
    mirror_id: str = ""
    steps: int = 1

    @property
    def kind(self) -> str:
        return "rotate_mirror"

    def label(self) -> str:
        direction = "clockwise" if self.steps > 0 else "counter-clockwise"
        return "Rotate mirror %s %s" % (self.mirror_id, direction)


@dataclass(frozen=True)
class MoveObject(Action):
    object_id: str = ""
    direction: int = NORTH

    @property
    def kind(self) -> str:
        return "move_object"

    def label(self) -> str:
        return "Move %s %s" % (self.object_id, DIR_NAMES[self.direction])


@dataclass(frozen=True)
class ActivateSymbol(Action):
    symbol_id: str = ""

    @property
    def kind(self) -> str:
        return "activate_symbol"

    def label(self) -> str:
        return "Activate symbol %s" % (self.symbol_id,)


# --------------------------------------------------------------------------- static layout
@dataclass(frozen=True)
class MirrorSpec:
    id: str
    cell: Cell
    orientation: int
    rotatable: bool = True


@dataclass(frozen=True)
class ObjectSpec:
    id: str
    cell: Cell
    movable: bool = True
    track: str = ""          # "", "x" or "y": a platform may slide only along its track


@dataclass(frozen=True)
class SymbolSpec:
    id: str
    cell: Cell
    requires: str = ""       # another symbol that must be active first (era 3 gating)


@dataclass(frozen=True)
class RoomLayout:
    """Everything that does not change while a room is being solved."""

    room_id: str
    name: str
    era: int
    width: int
    height: int
    walls: FrozenSet[Cell]
    obstacles: FrozenSet[Cell]
    mirrors: Tuple[MirrorSpec, ...]
    objects: Tuple[ObjectSpec, ...]
    symbols: Tuple[SymbolSpec, ...]
    light_cell: Cell
    light_dir: int
    shadow_origin: Cell
    exit_cell: Cell
    required_symbols: int
    algorithm: str = "BFS"
    theme: str = "sandstone"
    objective: str = ""
    hint_text: str = ""
    origin_note: str = ""
    heights: Dict[Cell, int] = field(default_factory=dict)

    # ------------------------------------------------------------------ helpers
    def level(self, cell: Cell) -> int:
        """Floor level of a cell: 0 unless the room's height map raises it."""
        return self.heights.get(cell, 0)

    def floor_z(self, cell: Cell) -> float:
        return self.level(cell) * STEP_HEIGHT

    def in_bounds(self, cell: Cell) -> bool:
        x, y = cell
        return 0 <= x < self.width and 0 <= y < self.height

    def is_wall(self, cell: Cell) -> bool:
        return cell in self.walls

    def is_floor(self, cell: Cell) -> bool:
        return self.in_bounds(cell) and cell not in self.walls

    def floor_cells(self) -> Iterable[Cell]:
        for x in range(self.width):
            for y in range(self.height):
                c = (x, y)
                if c not in self.walls:
                    yield c

    def mirror_ids(self) -> Tuple[str, ...]:
        return tuple(m.id for m in self.mirrors)

    def object_ids(self) -> Tuple[str, ...]:
        return tuple(o.id for o in self.objects)

    def symbol_ids(self) -> Tuple[str, ...]:
        return tuple(s.id for s in self.symbols)

    def mirror_spec(self, mirror_id: str) -> MirrorSpec:
        for m in self.mirrors:
            if m.id == mirror_id:
                return m
        raise KeyError(mirror_id)

    def object_spec(self, object_id: str) -> ObjectSpec:
        for o in self.objects:
            if o.id == object_id:
                return o
        raise KeyError(object_id)

    def symbol_spec(self, symbol_id: str) -> SymbolSpec:
        for s in self.symbols:
            if s.id == symbol_id:
                return s
        raise KeyError(symbol_id)

    def static_blockers(self) -> FrozenSet[Cell]:
        """Cells that are solid regardless of puzzle state."""
        return frozenset(self.walls) | frozenset(self.obstacles)

    def initial_state(self) -> "PuzzleState":
        from .light_controller import propagate_light
        from .shadow_system import shadow_cells

        mirrors = tuple(sorted((m.id, m.orientation) for m in self.mirrors))
        objects = tuple(sorted((o.id, o.cell[0], o.cell[1]) for o in self.objects))
        symbols = tuple(sorted((s.id, False) for s in self.symbols))
        light = (self.light_cell[0], self.light_cell[1], self.light_dir)
        lit, _segments = propagate_light(self, mirrors, objects)
        shadow = shadow_cells(self, lit, mirrors, objects)
        return PuzzleState(mirrors=mirrors, objects=objects, symbols=symbols,
                           light=light, shadow=shadow)


# --------------------------------------------------------------------------- dynamic state
@dataclass(frozen=True)
class PuzzleState:
    """Complete, immutable configuration of a room at one moment (README 10.1).

    ``shadow`` is carried in the state because the goal test reads it. It is a
    deterministic function of the other four fields, so equality and hashing use
    :meth:`key`, which is the canonical projection onto the fields that drive the
    simulation. See docs/decisions.md, "State key".
    """

    mirrors: Tuple[Tuple[str, int], ...]
    objects: Tuple[Tuple[str, int, int], ...]
    symbols: Tuple[Tuple[str, bool], ...]
    light: Tuple[int, int, int]
    shadow: Tuple[Cell, ...]

    # ------------------------------------------------------------------ accessors
    def mirror_orientations(self) -> Dict[str, int]:
        return {mid: face for mid, face in self.mirrors}

    def mirror_cells(self, layout: RoomLayout) -> Dict[str, Cell]:
        return {m.id: m.cell for m in layout.mirrors}

    def object_cells(self) -> Dict[str, Cell]:
        return {oid: (x, y) for oid, x, y in self.objects}

    def active_symbols(self) -> FrozenSet[str]:
        return frozenset(sid for sid, active in self.symbols if active)

    def symbol_map(self) -> Dict[str, bool]:
        return dict(self.symbols)

    def shadow_set(self) -> FrozenSet[Cell]:
        return frozenset(self.shadow)

    # ------------------------------------------------------------------ identity
    def key(self) -> Tuple:
        return (self.mirrors, self.objects, self.symbols)

    def canonical(self) -> Tuple:
        return (self.mirrors, self.objects, self.symbols, self.light)

    def __hash__(self) -> int:
        return hash(self.key())

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PuzzleState):
            return NotImplemented
        return self.key() == other.key()

    # ------------------------------------------------------------------ builders
    def with_mirror(self, mirror_id: str, face: int) -> "PuzzleState":
        mirrors = tuple(sorted((mid, face if mid == mirror_id else f) for mid, f in self.mirrors))
        return replace(self, mirrors=mirrors)

    def with_object(self, object_id: str, cell: Cell) -> "PuzzleState":
        objects = tuple(sorted((oid, cell[0], cell[1]) if oid == object_id else (oid, x, y)
                               for oid, x, y in self.objects))
        return replace(self, objects=objects)

    def with_symbol(self, symbol_id: str, active: bool) -> "PuzzleState":
        symbols = tuple(sorted((sid, active if sid == symbol_id else a) for sid, a in self.symbols))
        return replace(self, symbols=symbols)

    def describe(self, layout: RoomLayout) -> str:
        """One readable line about the configuration, used by the A.I.R.I.S. panel."""
        parts = []
        for spec in layout.mirrors:
            face = dict(self.mirrors)[spec.id]
            parts.append("%s %s" % (spec.id, MIRROR_FACE_LABELS[face]))
        active = self.active_symbols()
        return "Mirrors: %s | Symbols active: %d of %d" % (
            ", ".join(parts) if parts else "none",
            len(active),
            layout.required_symbols,
        )


def sort_cells(cells: Iterable[Cell]) -> Tuple[Cell, ...]:
    return tuple(sorted(cells))
