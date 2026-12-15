"""PuzzleManager: the single authority on a room's puzzle state (README 12.3).

Everything that changes a puzzle goes through :meth:`PuzzleManager.apply`, whether
the player pressed E or A.I.R.I.S. executed a step. The manager validates the
action, applies it, recomputes light and shadow, and answers the goal test. It
publishes state for the HUD and hands immutable states to the search layer; it
never imports the interface or the engine.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

from .light_controller import propagate_light
from .mirror_controller import face_label, rotate
from .shadow_system import path_to_exit, shadow_cells, shadow_summary
from .state import (Action, ActivateSymbol, Cell, DIRECTIONS, DIR_VECTORS, DIR_NAMES, EAST,
                    MoveObject, NORTH, PuzzleState, RoomLayout, RotateMirror, SOUTH, WEST,
                    sort_cells)
from .symbol_manager import SymbolManager, SymbolStatus


@dataclass
class ActionResult:
    ok: bool
    action: Optional[Action] = None
    reason: str = ""
    changed: bool = False


class PuzzleManager:
    def __init__(self, layout: RoomLayout):
        self.layout = layout
        self.symbols = SymbolManager(layout)
        self.state: PuzzleState = layout.initial_state()
        self.lit: FrozenSet[Cell] = frozenset()
        self.segments: List[Tuple[int, int, int, int]] = []
        self.solved = False
        self.action_log: List[Action] = []
        # Light and shadow depend only on (mirrors, objects). Symbol activations do
        # not touch them, so caching by that pair removes most of the repeated
        # simulation during a search without changing any result.
        self._field_cache: Dict[tuple, Tuple[FrozenSet[Cell], Tuple[Cell, ...]]] = {}
        self.reset()

    # ------------------------------------------------------------------ lifecycle
    def reset(self) -> PuzzleState:
        self.state = self.layout.initial_state()
        self.solved = self.is_goal(self.state)
        self.action_log = []
        self._recompute(self.state)
        return self.state

    def _recompute(self, state: PuzzleState) -> None:
        lit, segments = propagate_light(self.layout, state.mirrors, state.objects)
        shadow = shadow_cells(self.layout, lit, state.mirrors, state.objects)
        self.lit = lit
        self.segments = segments
        self.state = PuzzleState(mirrors=state.mirrors, objects=state.objects,
                                 symbols=state.symbols, light=state.light, shadow=shadow)

    # ------------------------------------------------------------------ protocol
    def initial_state(self) -> PuzzleState:
        """Start a search from the live puzzle state."""
        return self.state

    # ------------------------------------------------------------------ rules
    def occupied_cells(self, state: PuzzleState, ignore_object: str = "") -> FrozenSet[Cell]:
        occupied = set(self.layout.walls) | set(self.layout.obstacles)
        occupied.add(self.layout.light_cell)
        occupied.add(self.layout.exit_cell)
        occupied.add(self.layout.shadow_origin)
        for spec in self.layout.mirrors:
            occupied.add(spec.cell)
        for spec in self.layout.symbols:
            occupied.add(spec.cell)
        for oid, x, y in state.objects:
            if oid != ignore_object:
                occupied.add((x, y))
        return frozenset(occupied)

    def validate(self, action: Action, state: Optional[PuzzleState] = None) -> Tuple[bool, str]:
        st = state or self.state
        if isinstance(action, RotateMirror):
            if action.mirror_id not in self.layout.mirror_ids():
                return False, "There is no mirror called %s in this room" % (action.mirror_id,)
            spec = self.layout.mirror_spec(action.mirror_id)
            if not spec.rotatable:
                return False, "This mirror is fixed to the wall"
            return True, ""
        if isinstance(action, MoveObject):
            if action.object_id not in self.layout.object_ids():
                return False, "There is no movable object called %s in this room" % (action.object_id,)
            spec = self.layout.object_spec(action.object_id)
            if not spec.movable:
                return False, "This object cannot be moved"
            if action.direction not in DIR_VECTORS:
                return False, "Unknown direction"
            if spec.track == "x" and action.direction not in (DIRECTIONS[1], DIRECTIONS[3]):
                return False, "This platform only slides east and west"
            if spec.track == "y" and action.direction not in (DIRECTIONS[0], DIRECTIONS[2]):
                return False, "This platform only slides north and south"
            cells = st.object_cells()
            x, y = cells[action.object_id]
            dx, dy = DIR_VECTORS[action.direction]
            target = (x + dx, y + dy)
            if not self.layout.in_bounds(target) or self.layout.is_wall(target):
                return False, "The stone blocks the way"
            if target in self.occupied_cells(st, ignore_object=action.object_id):
                return False, "There is something in the way"
            return True, ""
        if isinstance(action, ActivateSymbol):
            ok, reason = self.symbols.can_activate(st, action.symbol_id, self.lit_for(st))
            return ok, reason
        return False, "Unknown action"

    def lit_for(self, state: PuzzleState) -> FrozenSet[Cell]:
        if state.key() == self.state.key():
            return self.lit
        lit, _ = self._fields(state.mirrors, state.objects)
        return lit

    # ------------------------------------------------------------------ actions
    def successors(self, state: PuzzleState) -> List[Tuple[Action, PuzzleState]]:
        """Every valid successor of ``state``, in a deterministic order."""
        lit, _ = self._fields(state.mirrors, state.objects)
        out: List[Tuple[Action, PuzzleState]] = []

        for mid, face in state.mirrors:
            spec = self.layout.mirror_spec(mid)
            if not spec.rotatable:
                continue
            new_face = rotate(face, 1)
            nxt = self._build(state, mirrors=state.with_mirror(mid, new_face).mirrors)
            out.append((RotateMirror(mirror_id=mid, steps=1), nxt))

        occupied = self.occupied_cells(state)
        cells = state.object_cells()
        for oid, x, y in state.objects:
            spec = self.layout.object_spec(oid)
            if not spec.movable:
                continue
            for direction, (dx, dy) in DIR_VECTORS.items():
                if spec.track == "x" and direction not in (EAST, WEST):
                    continue
                if spec.track == "y" and direction not in (NORTH, SOUTH):
                    continue
                target = (x + dx, y + dy)
                if not self.layout.in_bounds(target) or self.layout.is_wall(target):
                    continue
                if target in occupied:
                    continue
                nxt = self._build(state, objects=state.with_object(oid, target).objects)
                out.append((MoveObject(object_id=oid, direction=direction), nxt))

        for spec in self.layout.symbols:
            ok, _ = self.symbols.can_activate(state, spec.id, lit)
            if ok:
                nxt = self._build(state, symbols=state.with_symbol(spec.id, True).symbols)
                out.append((ActivateSymbol(symbol_id=spec.id), nxt))
        return out

    def _fields(self, mirrors, objects):
        key = (mirrors, objects)
        cached = self._field_cache.get(key)
        if cached is None:
            lit, _ = propagate_light(self.layout, mirrors, objects)
            shadow = shadow_cells(self.layout, lit, mirrors, objects)
            if len(self._field_cache) > 200000:
                self._field_cache.clear()
            self._field_cache[key] = (lit, shadow)
            return lit, shadow
        return cached

    def _build(self, state: PuzzleState, mirrors=None, objects=None, symbols=None) -> PuzzleState:
        m = state.mirrors if mirrors is None else mirrors
        o = state.objects if objects is None else objects
        s = state.symbols if symbols is None else symbols
        _lit, shadow = self._fields(m, o)
        return PuzzleState(mirrors=m, objects=o, symbols=s, light=state.light, shadow=shadow)

    def apply(self, action: Action) -> ActionResult:
        ok, reason = self.validate(action)
        if not ok:
            return ActionResult(ok=False, action=action, reason=reason)
        if isinstance(action, RotateMirror):
            face = dict(self.state.mirrors)[action.mirror_id]
            new_state = self._build(self.state,
                                    mirrors=self.state.with_mirror(action.mirror_id,
                                                                   rotate(face, action.steps)).mirrors)
        elif isinstance(action, MoveObject):
            cells = self.state.object_cells()
            x, y = cells[action.object_id]
            dx, dy = DIR_VECTORS[action.direction]
            new_state = self._build(self.state,
                                    objects=self.state.with_object(action.object_id,
                                                                   (x + dx, y + dy)).objects)
        else:
            new_state = self._build(self.state,
                                    symbols=self.state.with_symbol(action.symbol_id, True).symbols)
        before = self.state.key()
        self._recompute(new_state)
        self.action_log.append(action)
        was_solved = self.solved
        self.solved = self.is_goal(self.state)
        return ActionResult(ok=True, action=action, changed=self.state.key() != before,
                            reason="Solved" if (self.solved and not was_solved) else "")

    # ------------------------------------------------------------------ goal test
    def is_goal(self, state: Optional[PuzzleState] = None) -> bool:
        st = state or self.state
        if not self.symbols.all_active(st):
            return False
        connected, _route = path_to_exit(self.layout, frozenset(st.shadow))
        return connected

    def shadow_info(self, state: Optional[PuzzleState] = None) -> Dict[str, object]:
        st = state or self.state
        return shadow_summary(self.layout, frozenset(st.shadow))

    # ------------------------------------------------------------------ reporting
    def status(self) -> Dict[str, object]:
        info = self.shadow_info()
        remaining = self.symbols.remaining(self.state)
        if self.solved:
            status_text = "Solved"
        elif remaining == 0:
            status_text = "Path incomplete"
        else:
            status_text = "In progress"
        return {
            "room_id": self.layout.room_id,
            "room_name": self.layout.name,
            "era": self.layout.era,
            "objective": self.layout.objective,
            "symbols_active": self.symbols.active_count(self.state),
            "symbols_required": self.layout.required_symbols,
            "symbols_remaining": remaining,
            "path_connected": info["connected"],
            "path_cells": info["cells"],
            "status_text": status_text,
            "solved": self.solved,
            "action_count": len(self.action_log),
        }

    def symbol_statuses(self) -> List[SymbolStatus]:
        return self.symbols.status(self.state, self.lit)

    def interactables(self) -> List[Dict[str, object]]:
        """Everything the player can stand next to and press E on."""
        items: List[Dict[str, object]] = []
        faces = dict(self.state.mirrors)
        for spec in self.layout.mirrors:
            items.append({"kind": "mirror", "id": spec.id, "cell": spec.cell,
                          "name": "Mirror %s" % (spec.id,),
                          "detail": "Face %s" % (face_label(faces[spec.id]),)})
        for oid, x, y in self.state.objects:
            spec = self.layout.object_spec(oid)
            items.append({"kind": "object", "id": oid, "cell": (x, y),
                          "name": "Movable platform %s" % (oid,),
                          "detail": "Can be pushed" if spec.movable else "Fixed"})
        statuses = {s.symbol_id: s for s in self.symbol_statuses()}
        for spec in self.layout.symbols:
            st = statuses[spec.id]
            items.append({"kind": "symbol", "id": spec.id, "cell": spec.cell,
                          "name": "Symbol %s" % (spec.id,),
                          "detail": "Active" if st.active else (st.reason() or "Ready")})
        items.append({"kind": "light", "id": "light", "cell": self.layout.light_cell,
                      "name": "Light source", "detail": "Fixed emitter"})
        items.append({"kind": "exit", "id": "exit", "cell": self.layout.exit_cell,
                      "name": "Exit door", "detail": "Sealed" if not self.solved else "Open"})
        return items
