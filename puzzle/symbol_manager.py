"""Symbol states and the rules that decide whether a symbol can be activated.

Two rules, both data-driven per room:

1. A symbol can only be activated while the beam is on it. This is what ties the
   light to the symbols, so a room cannot be solved by pressing every glyph in
   turn without touching the mirrors.
2. A symbol may require another symbol to be active first. That is the gating
   rule used by the most advanced rooms in The Pharaoh Protocol.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Tuple

from .state import PuzzleState, RoomLayout


@dataclass(frozen=True)
class SymbolStatus:
    symbol_id: str
    active: bool
    lit: bool
    requires: str
    blocked_by: Optional[str]

    @property
    def activatable(self) -> bool:
        return (not self.active) and self.lit and self.blocked_by is None

    def reason(self) -> str:
        if self.active:
            return "Active"
        if self.blocked_by is not None:
            return "Requires symbol %s first" % (self.blocked_by,)
        if not self.lit:
            return "The light does not reach this symbol"
        return ""


class SymbolManager:
    """Reads symbol state out of an immutable PuzzleState; holds no state itself."""

    def __init__(self, layout: RoomLayout):
        self.layout = layout

    def status(self, state: PuzzleState, lit: FrozenSet[Tuple[int, int]]) -> List[SymbolStatus]:
        active = state.active_symbols()
        out = []
        for spec in self.layout.symbols:
            blocked_by = None
            if spec.requires and spec.requires not in active:
                blocked_by = spec.requires
            out.append(SymbolStatus(
                symbol_id=spec.id,
                active=spec.id in active,
                lit=spec.cell in lit,
                requires=spec.requires,
                blocked_by=blocked_by,
            ))
        return out

    def active_count(self, state: PuzzleState) -> int:
        return len(state.active_symbols())

    def remaining(self, state: PuzzleState) -> int:
        return max(0, self.layout.required_symbols - self.active_count(state))

    def all_active(self, state: PuzzleState) -> bool:
        return self.remaining(state) == 0

    def can_activate(self, state: PuzzleState, symbol_id: str,
                     lit: FrozenSet[Tuple[int, int]]) -> Tuple[bool, str]:
        if symbol_id not in self.layout.symbol_ids():
            return False, "There is no symbol called %s in this room" % (symbol_id,)
        active = state.active_symbols()
        if symbol_id in active:
            return False, "This symbol is already active"
        spec = self.layout.symbol_spec(symbol_id)
        if spec.requires and spec.requires not in active:
            return False, "Symbol %s must be activated first" % (spec.requires,)
        if spec.cell not in lit:
            return False, "The light does not reach this symbol"
        return True, ""

    def description(self, state: PuzzleState) -> str:
        return "%d of %d symbols active" % (self.active_count(state), self.layout.required_symbols)
