"""Heuristics for A* (README 10.7).

The heuristic is deliberately conservative, because the README forbids claiming an
optimality property that has not been argued and checked:

    h(n) = (required symbols still inactive)
         + (1 if the shadow path is disconnected, or a required inactive symbol is
            unlit, else 0)

Both terms are lower bounds in action units:

* every inactive required symbol needs at least one activation action of its own;
* if the state is not connected, or an inactive symbol is not lit, then at least
  one action that is *not* an activation is needed (a rotation or a push), because
  no activation changes the light or the shadow.

So the sum never exceeds the true remaining cost: the heuristic is admissible.
An activation reduces the number of remaining activations and lit inactive
symbols together. A rotation or push can change only the second term. Hence h
decreases by at most one per action.
"""
from __future__ import annotations

from typing import FrozenSet, Optional

from puzzle.state import Cell, PuzzleState, RoomLayout


def inactive_symbols(state: PuzzleState, layout: RoomLayout) -> int:
    return max(0, layout.required_symbols - len(state.active_symbols()))


def shadow_connected(state: PuzzleState, layout: RoomLayout) -> bool:
    from puzzle.shadow_system import path_to_exit
    connected, _route = path_to_exit(layout, frozenset(state.shadow))
    return connected


def heuristic(state: PuzzleState, layout: RoomLayout, lit: Optional[FrozenSet[Cell]] = None) -> int:
    remaining = inactive_symbols(state, layout)
    if not shadow_connected(state, layout):
        return remaining + 1
    if remaining == 0:
        return 0
    if lit is None:
        from puzzle.light_controller import propagate_light
        lit, _ = propagate_light(layout, state.mirrors, state.objects)
    active = state.active_symbols()
    lit_inactive = sum(spec.id not in active and spec.cell in lit for spec in layout.symbols)
    return remaining + int(lit_inactive < remaining)


HEURISTIC_NAME = "symbols_remaining_plus_path_gap"
