"""A.I.R.I.S.: the agent that turns a real search into help (README section 9).

It reads the authoritative puzzle state, builds the immutable search state, asks the
Search Manager for a solution using a selected algorithm or the live four-way comparison, and presents that one
result as a hint, a next move, a full solution, step-by-step execution or automatic
execution. It never implements a search itself and never invents a hint: every line
it shows comes from a SearchResult.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from ai.metrics import SearchResult
from ai.search_manager import SearchManager
from puzzle.puzzle_manager import ActionResult, PuzzleManager
from puzzle.state import (ActivateSymbol, DIR_NAMES, MoveObject, PuzzleState, RotateMirror)


@dataclass
class AssistanceReport:
    result: SearchResult
    algorithm: str
    state_summary: str
    objective: str
    steps: List[str] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return self.result.found

    def hint(self) -> str:
        if not self.result.found:
            return self.result.message or "No solution found. Try restarting the room."
        if not self.result.actions:
            return "The room is already solved."
        return self.steps[0] if self.steps else self.result.actions[0].label()

    def next_move(self) -> str:
        if not self.result.found or not self.result.actions:
            return self.hint()
        return "Next: %s" % self.steps[0]


class AIRISAgent:
    def __init__(self, search_manager: Optional[SearchManager] = None, ontology=None):
        self.search = search_manager or SearchManager()
        self.ontology = ontology
        self.last_report: Optional[AssistanceReport] = None
        self.last_report_manager: Optional[PuzzleManager] = None
        self.last_report_key: Optional[tuple] = None

    # ------------------------------------------------------------------ reading the room
    @staticmethod
    def state_summary(manager: PuzzleManager) -> str:
        state = manager.state
        faces = []
        for spec in manager.layout.mirrors:
            face = dict(state.mirrors)[spec.id]
            from puzzle.state import MIRROR_FACE_LABELS
            faces.append("%s %s" % (spec.id, MIRROR_FACE_LABELS[face]))
        objects = ", ".join("%s at %s" % (oid, cell) for oid, cell in sorted(state.object_cells().items()))
        active = state.active_symbols()
        return "Mirrors: %s. Platforms: %s. Symbols active: %d of %d." % (
            ", ".join(faces) if faces else "none",
            objects if objects else "none",
            len(active), manager.layout.required_symbols)

    # ------------------------------------------------------------------ analysis
    def recommend(self, manager):
        """Compare actual plans at the same state. Only use the OWL default on a tie."""
        results = self.search.compare(manager, ("BFS", "A*", "DFS", "Greedy"))
        preferred = manager.layout.algorithm
        if self.ontology:
            preferred = self.ontology.algorithm_for(manager.layout.room_id) or preferred
        valid = [r for r in results.values() if r.found]
        winner = min(valid, key=lambda r: (len(r.actions), r.nodes_explored,
                                           r.algorithm != preferred), default=None)
        reason = "retry"
        if winner:
            shortest = [r for r in valid if len(r.actions) == len(winner.actions)]
            tied = [r for r in shortest if r.nodes_explored == winner.nodes_explored]
            reason = "tie" if len(tied) > 1 else "few" if len(shortest) > 1 else "short"
        algo = winner.algorithm if winner else manager.layout.algorithm
        return self.analyse(manager, algorithm=algo), results, reason

    def analyse(self, manager: PuzzleManager, era: Optional[int] = None,
                algorithm: Optional[str] = None) -> AssistanceReport:
        algo = algorithm or (SearchManager.algorithm_for_era(era) if era is not None
                             else manager.layout.algorithm)
        result = self.search.solve(manager, algo)
        steps = []
        state = manager.state
        for action in result.actions:
            steps.append(self.describe_action(manager, action, state))
            state = next(nxt for move, nxt in manager.successors(state) if move == action)
        report = AssistanceReport(result=result, algorithm=algo,
                                  state_summary=self.state_summary(manager),
                                  objective=manager.layout.objective, steps=steps)
        self.last_report = report
        self.last_report_manager = manager
        self.last_report_key = manager.state.key()
        return report

    def cached_or_analyse(self, manager: PuzzleManager, era: Optional[int] = None) -> AssistanceReport:
        algorithm = SearchManager.algorithm_for_era(era) if era is not None else manager.layout.algorithm
        if (self.last_report is not None and self.last_report_manager is manager
                and self.last_report_key == manager.state.key() and self.last_report.algorithm == algorithm):
            return self.last_report
        return self.analyse(manager, era)

    # ------------------------------------------------------------------ presentation
    @staticmethod
    def describe_action(manager: PuzzleManager, action, state: Optional[PuzzleState] = None) -> str:
        if isinstance(action, RotateMirror):
            spec = manager.layout.mirror_spec(action.mirror_id)
            return "Rotate mirror %s at %s" % (action.mirror_id, spec.cell)
        if isinstance(action, MoveObject):
            cell = (state or manager.state).object_cells()[action.object_id]
            return "Move platform %s %s (from %s)" % (action.object_id,
                                                      DIR_NAMES[action.direction], cell)
        if isinstance(action, ActivateSymbol):
            spec = manager.layout.symbol_spec(action.symbol_id)
            return "Activate symbol %s at %s" % (action.symbol_id, spec.cell)
        return action.label()

    def step_lines(self, report: AssistanceReport) -> List[str]:
        return ["%d. %s" % (i + 1, line) for i, line in enumerate(report.steps)]

    # ------------------------------------------------------------------ execution
    def execute_step(self, manager: PuzzleManager, report: AssistanceReport, index: int) -> ActionResult:
        if not report.result.found or not 0 <= index < len(report.result.actions):
            return ActionResult(ok=False, reason="There is no step to execute")
        action = report.result.actions[index]
        return manager.apply(action)


class ExecutionController:
    """Applies a solution one action at a time, or on a timer, always through
    PuzzleManager.apply so the puzzle validates every step."""

    def __init__(self, manager: PuzzleManager, report: AssistanceReport, interval: float = 0.55,
                 apply_action=None):
        self.manager = manager
        self.report = report
        self.apply_action = manager.apply if apply_action is None else apply_action
        self.index = 0
        self.interval = interval
        self.timer = 0.0
        self.running = False
        self.finished = False
        self.errors: List[str] = []

    def step(self) -> bool:
        if self.finished or self.index >= len(self.report.result.actions):
            self.finished = True
            return False
        result = self.apply_action(self.report.result.actions[self.index])
        if not result.ok:
            self.errors.append(result.reason)
            self.finished = True
            self.stop()
            return False
        self.index += 1
        if self.index >= len(self.report.result.actions):
            self.finished = True
            self.stop()
        return True

    def start(self) -> None:
        self.running = True
        self.timer = 0.0

    def stop(self) -> None:
        self.running = False

    def tick(self, dt: float) -> Optional[bool]:
        if not self.running or self.finished:
            return None
        self.timer += dt
        if self.timer >= self.interval:
            self.timer = 0.0
            return self.step()
        return None
