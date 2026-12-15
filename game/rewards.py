"""RewardEngine: every turn pays (user direction, 15 December 2026).

The player should never make a move that returns nothing. A valid puzzle action pays
light shards, a symbol waking pays a bonus, walking somewhere new pays a small amount,
and even a refused action pays a single shard so a dead end still moves the counter.
The engine is pure bookkeeping: it reads what the puzzle already decided (was the
action accepted, did the state change, did a symbol wake) and returns a Reward.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Set

SHARD_ACTION = 5
SHARD_REPEAT = 2
SHARD_SYMBOL = 6
SHARD_EXPLORE = 1
SHARD_CONSOLATION = 1
SHARD_SOLVE = 25
STREAK_BONUS_EVERY = 3


@dataclass
class Reward:
    shards: int = 0
    total: int = 0
    streak: int = 0
    best_streak: int = 0
    kind: str = "none"

    @property
    def paid(self) -> bool:
        return self.shards > 0


class RewardEngine:
    def __init__(self) -> None:
        self.total = 0
        self.streak = 0
        self.best_streak = 0
        self.actions = 0
        self.seen_cells: Set[tuple] = set()

    # ------------------------------------------------------------------ internals
    def _pay(self, amount: int, kind: str) -> Reward:
        amount = max(0, int(amount))
        self.total += amount
        return Reward(shards=amount, total=self.total, streak=self.streak,
                      best_streak=self.best_streak, kind=kind)

    # ------------------------------------------------------------------ events
    def on_action(self, changed: bool, symbols_before: int, symbols_after: int) -> Reward:
        self.actions += 1
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        amount = SHARD_ACTION if changed else SHARD_REPEAT
        if symbols_after > symbols_before:
            amount += SHARD_SYMBOL
        if self.streak % STREAK_BONUS_EVERY == 0:
            amount += self.streak
        kind = "symbol" if symbols_after > symbols_before else "action"
        return self._pay(amount, kind)

    def on_invalid(self) -> Reward:
        """A refused move still pays, and the streak goes back to one."""
        self.streak = 0
        return self._pay(SHARD_CONSOLATION, "consolation")

    def on_explore(self, cell) -> Reward:
        if cell in self.seen_cells:
            return Reward(total=self.total, streak=self.streak, best_streak=self.best_streak)
        self.seen_cells.add(cell)
        return self._pay(SHARD_EXPLORE, "explore")

    def on_solve(self) -> Reward:
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        return self._pay(SHARD_SOLVE, "solve")

    def reset_room(self) -> None:
        """A new room keeps the banked light and the streak; only the map memory clears."""
        self.seen_cells = set()
