"""Search result and metrics model (README 10.10).

The five required metrics live here and nowhere else. The interface reads them
from this object, so a number shown to the player always came from a real run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from puzzle.state import Action


@dataclass
class SearchResult:
    algorithm: str
    found: bool
    actions: List[Action] = field(default_factory=list)
    cost: Optional[int] = None
    nodes_explored: int = 0
    states_generated: int = 0
    peak_open: int = 0
    elapsed_ms: float = 0.0
    message: str = ""
    heuristic: str = ""
    optimality: str = ""

    # ------------------------------------------------------------------ views
    @property
    def solution_found(self) -> str:
        return "yes" if self.found else "no"

    def metric_rows(self) -> List[tuple]:
        """The five metrics as (label, value) pairs for the results table."""
        return [
            ("Solution Found", self.solution_found),
            ("Solution Cost", "-" if self.cost is None else str(self.cost)),
            ("Nodes Explored", str(self.nodes_explored)),
            ("Execution Time", "%.1f ms" % (self.elapsed_ms,)),
            ("Algorithm Used", self.algorithm),
        ]

    def summary_line(self) -> str:
        if not self.found:
            return "%s explored %d states and found no solution from this configuration." % (
                self.algorithm, self.nodes_explored)
        return "%s explored %d states: %d actions from here (%.1f ms)." % (
            self.algorithm, self.nodes_explored, self.cost, self.elapsed_ms)


def compare_sentence(a: SearchResult, b: SearchResult) -> str:
    """One factual comparison sentence, generated from measured numbers only."""
    if not a.found or not b.found:
        if a.found != b.found:
            winner = a if a.found else b
            return "%s found a solution and the other algorithm did not." % (winner.algorithm,)
        return "Neither algorithm found a solution from this state."
    if a.cost == b.cost:
        if a.nodes_explored < b.nodes_explored:
            return "%s and %s found the same solution cost; %s expanded fewer states (%d vs %d)." % (
                a.algorithm, b.algorithm, a.algorithm, a.nodes_explored, b.nodes_explored)
        if b.nodes_explored < a.nodes_explored:
            return "%s and %s found the same solution cost; %s expanded fewer states (%d vs %d)." % (
                a.algorithm, b.algorithm, b.algorithm, b.nodes_explored, a.nodes_explored)
        return "%s and %s found the same solution cost and expanded the same number of states." % (
            a.algorithm, b.algorithm)
    cheaper = a if a.cost < b.cost else b
    return "%s returned a shorter solution (%d actions) than %s (%d actions)." % (
        cheaper.algorithm, cheaper.cost, b.algorithm if cheaper is a else a.algorithm,
        b.cost if cheaper is a else a.cost)
