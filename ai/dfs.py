"""Depth-first search: the optional experimental comparison algorithm (README 10.9).

Neither complete in a cyclic space nor optimal, which is exactly why it is useful
in the comparison table. A depth limit keeps it bounded.
"""
from __future__ import annotations

import time
from typing import Dict, List, Tuple

from puzzle.state import Action, PuzzleState

from .metrics import SearchResult

ALGORITHM = "DFS"


def search(problem, max_depth: int = 60, max_nodes: int = 400000) -> SearchResult:
    started = time.perf_counter()
    start = problem.initial_state()
    if problem.is_goal(start):
        return SearchResult(algorithm=ALGORITHM, found=True, actions=[], cost=0, nodes_explored=0,
                            states_generated=1, elapsed_ms=(time.perf_counter() - started) * 1000.0,
                            message="The room is already solved.",
                            optimality="Not claimed: DFS returns the first solution it reaches")

    stack = [(start, [], 0)]
    shallowest = {}
    nodes = 0
    generated = 1
    peak = 1
    truncated = False
    depth_limited = False
    while stack:
        state, path, depth = stack.pop()
        key = state.key()
        if key in shallowest and shallowest[key] <= depth:
            continue
        shallowest[key] = depth
        if problem.is_goal(state):
            return SearchResult(algorithm=ALGORITHM, found=True, actions=path,
                                cost=sum(action.cost for action in path), nodes_explored=nodes,
                                states_generated=generated, peak_open=peak,
                                elapsed_ms=(time.perf_counter() - started) * 1000.0,
                                optimality="Not claimed: DFS returns the first solution it reaches")
        if depth >= max_depth:
            depth_limited = True
            continue
        if nodes >= max_nodes:
            truncated = True
            break
        nodes += 1
        for action, nxt in reversed(problem.successors(state)):
            generated += 1
            stack.append((nxt, path + [action], depth + 1))
        peak = max(peak, len(stack))
    if truncated:
        message = "Search stopped at the node limit (%d)." % max_nodes
    elif depth_limited:
        message = "Search reached its depth limit (%d)." % max_depth
    else:
        message = "The space was exhausted without reaching the goal."
    return SearchResult(algorithm=ALGORITHM, found=False, nodes_explored=nodes,
                        states_generated=generated, peak_open=peak,
                        elapsed_ms=(time.perf_counter() - started) * 1000.0,
                        message=message)
