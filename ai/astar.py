"""A* search with the heuristic from ai/heuristics.py (README 10.7).

Tie-breaking prefers the state with the smaller h, which makes the search look
purposeful when its progress is displayed. The open set is a heap on
(f, h, insertion order), so equal-f states are expanded closest-to-goal first.
"""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Dict, List, Tuple

from puzzle.state import Action, PuzzleState

from .heuristics import HEURISTIC_NAME, heuristic
from .metrics import SearchResult

ALGORITHM = "A*"


def search(problem, max_nodes: int = 400000) -> SearchResult:
    started = time.perf_counter()
    start = problem.initial_state()
    layout = problem.layout
    h0 = heuristic(start, layout)
    if problem.is_goal(start):
        return SearchResult(algorithm=ALGORITHM, found=True, actions=[], cost=0, nodes_explored=0,
                            states_generated=1, elapsed_ms=(time.perf_counter() - started) * 1000.0,
                            message="The room is already solved.", heuristic=HEURISTIC_NAME,
                            optimality="Optimal when the heuristic is admissible and consistent")

    counter = itertools.count()
    open_heap = [(h0, h0, next(counter), 0, start)]
    best_g: Dict[tuple, int] = {start.key(): 0}
    parents: Dict[tuple, Tuple[tuple, Action]] = {}
    nodes = 0
    generated = 1
    peak = 1
    truncated = False

    while open_heap:
        _f, _h, _tie, g, state = heapq.heappop(open_heap)
        key = state.key()
        if g != best_g[key]:
            continue
        if problem.is_goal(state):
            actions = _reconstruct(parents, start.key(), key)
            return SearchResult(algorithm=ALGORITHM, found=True, actions=actions, cost=g,
                                nodes_explored=nodes, states_generated=generated, peak_open=peak,
                                elapsed_ms=(time.perf_counter() - started) * 1000.0,
                                heuristic=HEURISTIC_NAME,
                                optimality="Optimal when the heuristic is admissible and consistent")
        if nodes >= max_nodes:
            truncated = True
            break
        nodes += 1
        for action, nxt in problem.successors(state):
            nkey = nxt.key()
            generated += 1
            ng = g + action.cost
            if nkey not in best_g or ng < best_g[nkey]:
                best_g[nkey] = ng
                parents[nkey] = (key, action)
                nh = heuristic(nxt, layout)
                heapq.heappush(open_heap, (ng + nh, nh, next(counter), ng, nxt))
        peak = max(peak, len(open_heap))

    message = ("Search stopped at the node limit (%d); no solution was proved either way." % max_nodes
               if truncated else "The space was exhausted without reaching the goal.")
    return SearchResult(algorithm=ALGORITHM, found=False, nodes_explored=nodes,
                        states_generated=generated, peak_open=peak, heuristic=HEURISTIC_NAME,
                        elapsed_ms=(time.perf_counter() - started) * 1000.0, message=message)


def _reconstruct(parents: Dict[tuple, Tuple[tuple, Action]], start_key: tuple, goal_key: tuple) -> List[Action]:
    actions: List[Action] = []
    key = goal_key
    while key != start_key:
        parent_key, action = parents[key]
        actions.append(action)
        key = parent_key
    actions.reverse()
    return actions
