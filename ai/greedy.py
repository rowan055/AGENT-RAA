"""Greedy best-first graph search. Rank only by estimated distance."""
import heapq
from itertools import count
from time import perf_counter
from .astar import _reconstruct
from .heuristics import heuristic, HEURISTIC_NAME
from .metrics import SearchResult

ALGORITHM = "Greedy"


def search(problem, max_nodes=400000):
    started = perf_counter()
    start = problem.initial_state()
    serial = count()
    queue = [(heuristic(start, problem.layout), next(serial), start)]
    seen = {start.key()}
    parents = {}
    peak = generated = 1
    explored = 0
    path = None
    message = "No reachable goal."
    while queue:
        _, _, state = heapq.heappop(queue)
        if problem.is_goal(state):
            path = _reconstruct(parents, start.key(), state.key())
            message = ""
            break
        if explored >= max_nodes:
            message = "Stopped at node limit."
            break
        explored += 1
        for move, child in problem.successors(state):
            generated += 1
            key = child.key()
            if key in seen:
                continue
            seen.add(key)
            parents[key] = state.key(), move
            heapq.heappush(queue, (heuristic(child, problem.layout), next(serial), child))
        peak = max(peak, len(queue))
    return SearchResult(algorithm=ALGORITHM, found=path is not None, actions=path or [],
                        cost=sum(a.cost for a in path or []), nodes_explored=explored,
                        states_generated=generated, peak_open=peak, message=message,
                        elapsed_ms=(perf_counter()-started)*1000, heuristic=HEURISTIC_NAME,
                        optimality="No guarantee: ignores cost so far")
