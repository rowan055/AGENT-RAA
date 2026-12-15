"""SearchManager: the single entry point to the search layer (README 12.4).

It selects the algorithm, runs it against a supplied problem, and returns a result
object. It never talks to the interface and never reads the game world; the caller
supplies something that looks like a problem (initial_state, successors, is_goal).
"""
from __future__ import annotations

from dataclasses import replace
from typing import Dict, Iterable, List, Optional

from puzzle.puzzle_manager import PuzzleManager

from . import astar, bfs, dfs, greedy
from .metrics import SearchResult, compare_sentence

ALGORITHMS = {"BFS": bfs, "A*": astar, "DFS": dfs, "Greedy": greedy}
ERA_ALGORITHM = {1: "BFS", 2: "A*", 3: "A*"}


class SearchManager:
    def __init__(self, default_limit: int = 400000):
        self.default_limit = default_limit
        self.history: List[SearchResult] = []
        # Results are immutable for a given (algorithm, state) pair, so a repeated
        # question - a hint after a full solution, a step-by-step run, the same room
        # entered twice - costs a dictionary lookup instead of a fresh search.
        self._cache: Dict[tuple, SearchResult] = {}
        self.cache_hits = 0

    # ------------------------------------------------------------------ selection
    @staticmethod
    def algorithm_for_era(era: int) -> str:
        return ERA_ALGORITHM.get(int(era), "BFS")

    # ------------------------------------------------------------------ running
    def solve(self, problem, algorithm: str = "BFS", max_nodes: Optional[int] = None) -> SearchResult:
        module = ALGORITHMS.get(algorithm)
        if module is None:
            raise ValueError("unknown algorithm %r (expected one of %s)"
                             % (algorithm, ", ".join(sorted(ALGORITHMS))))
        limit = self.default_limit if max_nodes is None else max_nodes
        if limit < 0:
            raise ValueError("max_nodes must be non-negative")
        key = None
        if type(problem) is PuzzleManager:
            layout = problem.layout
            key = (algorithm, limit, layout.room_id, layout.width, layout.height,
                   layout.walls, layout.obstacles, layout.mirrors, layout.objects,
                   layout.symbols, layout.shadow_origin, layout.exit_cell,
                   layout.required_symbols, tuple(sorted(layout.heights.items())),
                   problem.initial_state().canonical())
        if key is not None and key in self._cache:
            self.cache_hits += 1
            cached = self._cache[key]
            return replace(cached, actions=cached.actions.copy())
        result = module.search(problem, max_nodes=limit)
        if key is not None:
            self._cache[key] = replace(result, actions=result.actions.copy())
        self.history.append(result)
        return result

    def compare(self, problem, algorithms: Iterable[str] = ("BFS", "A*")) -> Dict[str, SearchResult]:
        return {name: self.solve(problem, name) for name in algorithms}

    def comparison_sentence(self, results: Dict[str, SearchResult]) -> str:
        ordered = [results[k] for k in ("BFS", "A*") if k in results]
        if len(ordered) != 2:
            keys = list(results)
            if len(keys) < 2:
                return ""
            ordered = [results[keys[0]], results[keys[1]]]
        return compare_sentence(ordered[0], ordered[1])
