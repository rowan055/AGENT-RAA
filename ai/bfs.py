"""Breadth-first search over the shared puzzle state (README 10.6).

Complete whenever the branching factor is finite, and returns a minimum-cost
solution because every action costs 1. Space is the binding constraint, which is
why it is the primary algorithm only for the smallest era.
"""
from __future__ import annotations

import time
from collections import deque
from typing import Dict, List, Tuple

from puzzle.state import Action, PuzzleState

from .metrics import SearchResult

ALGORITHM = "BFS"


def search(problem, max_nodes: int = 400000) -> SearchResult:
    started = time.perf_counter()
    start = problem.initial_state()
    if problem.is_goal(start):
        return SearchResult(algorithm=ALGORITHM, found=True, actions=[], cost=0,
                            nodes_explored=0, states_generated=1,
                            elapsed_ms=(time.perf_counter() - started) * 1000.0,
                            message="The room is already solved.",
                            optimality="Minimum-cost by unit action costs")

    frontier = deque([start])
    parents: Dict[tuple, Tuple[tuple, Action]] = {}
    visited = {start.key()}
    nodes = 0
    generated = 1
    peak = 1
    truncated = False

    while frontier:
        if nodes >= max_nodes:
            truncated = True
            break
        state = frontier.popleft()
        nodes += 1
        for action, nxt in problem.successors(state):
            key = nxt.key()
            generated += 1
            if key in visited:
                continue
            visited.add(key)
            parents[key] = (state.key(), action)
            if problem.is_goal(nxt):
                actions = _reconstruct(parents, start.key(), key)
                return SearchResult(
                    algorithm=ALGORITHM, found=True, actions=actions, cost=len(actions),
                    nodes_explored=nodes, states_generated=generated, peak_open=peak,
                    elapsed_ms=(time.perf_counter() - started) * 1000.0,
                    optimality="Minimum-cost by unit action costs")
            frontier.append(nxt)
            peak = max(peak, len(frontier))

    message = ("Search stopped at the node limit (%d); no solution was proved either way." % max_nodes
               if truncated else "The space was exhausted without reaching the goal.")
    return SearchResult(algorithm=ALGORITHM, found=False, nodes_explored=nodes,
                        states_generated=generated, peak_open=peak,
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
