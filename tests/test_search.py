"""Tests for the puzzle model, the shadow system and the search layer.

These are the parts of the game where correctness is provable without rendering
(README 16.2), so they are tested directly rather than through the game.
"""
from __future__ import annotations

import os
import sys
import unittest
from collections import deque
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent.airis_agent import AIRISAgent                          # noqa: E402
from ai import dfs                                                # noqa: E402
from ai.heuristics import heuristic                               # noqa: E402
from ai.search_manager import SearchManager                       # noqa: E402
from game.room_config import load_all                             # noqa: E402
from puzzle.light_controller import propagate_light               # noqa: E402
from puzzle.mirror_controller import reflect, rotate              # noqa: E402
from puzzle.puzzle_manager import PuzzleManager                   # noqa: E402
from puzzle.shadow_system import path_to_exit, shadow_cells       # noqa: E402
from puzzle.state import (ActivateSymbol, EAST, FACE_BACKSLASH, FACE_EDGE_H, FACE_EDGE_V,
                          FACE_SLASH, MoveObject, NORTH, PuzzleState, RotateMirror, SOUTH, WEST)


class MirrorTests(unittest.TestCase):
    def test_reflection_table(self):
        self.assertEqual(reflect(NORTH, FACE_SLASH), EAST)
        self.assertEqual(reflect(EAST, FACE_SLASH), NORTH)
        self.assertEqual(reflect(SOUTH, FACE_SLASH), WEST)
        self.assertEqual(reflect(WEST, FACE_SLASH), SOUTH)
        self.assertEqual(reflect(NORTH, FACE_BACKSLASH), WEST)
        self.assertEqual(reflect(SOUTH, FACE_BACKSLASH), EAST)
        # edge-on faces let one axis through and stop the other
        self.assertIsNone(reflect(NORTH, FACE_EDGE_H))
        self.assertEqual(reflect(EAST, FACE_EDGE_H), EAST)
        self.assertIsNone(reflect(EAST, FACE_EDGE_V))
        self.assertEqual(reflect(NORTH, FACE_EDGE_V), NORTH)

    def test_rotation_cycles_through_four_faces(self):
        face = FACE_SLASH
        seen = [face]
        for _ in range(3):
            face = rotate(face, 1)
            seen.append(face)
        self.assertEqual(len(set(seen)), 4)
        self.assertEqual(rotate(face, 1), FACE_SLASH)


class StateTests(unittest.TestCase):
    def test_state_is_hashable_and_canonical(self):
        cfg = load_all()["era1_sunken_entrance"]
        state = cfg.to_layout().initial_state()
        again = cfg.to_layout().initial_state()
        self.assertEqual(state, again)
        self.assertEqual(hash(state), hash(again))
        self.assertIsInstance(hash(state), int)
        # field order inside the tuples is canonical, not insertion order
        mirrors = tuple(sorted(state.mirrors))
        self.assertEqual(state.mirrors, mirrors)

    def test_state_equality_ignores_shadow_but_key_is_stable(self):
        cfg = load_all()["era1_sunken_entrance"]
        layout = cfg.to_layout()
        state = layout.initial_state()
        same_key = PuzzleState(mirrors=state.mirrors, objects=state.objects, symbols=state.symbols,
                               light=state.light, shadow=())
        self.assertEqual(state.key(), same_key.key())
        self.assertEqual(state, same_key)


class ShadowTests(unittest.TestCase):
    def test_shadow_excludes_lit_cells_and_solids(self):
        cfg = load_all()["era1_sunken_entrance"]
        layout = cfg.to_layout()
        manager = PuzzleManager(layout)
        shadow = frozenset(manager.state.shadow)
        for cell in manager.lit:
            self.assertNotIn(cell, shadow)
        for cell in layout.obstacles:
            self.assertNotIn(cell, shadow)

    def test_mirror_rotation_changes_the_shadow_the_player_walks(self):
        """Turning a mirror moves the beam, and the beam is what carves the shadow.

        The room is entered with the shadow path either open or cut; whichever it
        is, some mirror in the room has to change it, and the route the player
        would follow has to agree with the connected flag.
        """
        cfg = load_all()["era1_sunken_entrance"]
        layout = cfg.to_layout()
        manager = PuzzleManager(layout)
        before = frozenset(manager.state.shadow)
        changed = False
        for spec in layout.mirrors:
            turned = PuzzleManager(layout)
            turned.apply(RotateMirror(mirror_id=spec.id))
            connected, route = path_to_exit(layout, frozenset(turned.state.shadow))
            self.assertEqual(connected, bool(route))
            if frozenset(turned.state.shadow) != before:
                changed = True
        self.assertTrue(changed, "no mirror changes the shadow")

    def test_goal_requires_symbols_and_path(self):
        """Both halves of the goal test must hold: deactivating a symbol breaks it."""
        cfg = load_all()["era1_rotating_obelisks"]
        manager = PuzzleManager(cfg.to_layout())
        self.assertFalse(manager.is_goal())
        result = SearchManager().solve(manager, "BFS")
        self.assertTrue(result.found)
        for action in result.actions:
            manager.apply(action)
        self.assertTrue(manager.is_goal(), "the solved state must satisfy the goal test")
        solved = manager.state
        first_symbol = manager.layout.symbols[0].id
        without = solved.with_symbol(first_symbol, False)
        self.assertFalse(manager.is_goal(without), "one dark symbol must break the goal")
        self.assertTrue(manager.is_goal(solved))


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.configs = load_all()

    def test_every_room_is_solvable_and_the_solution_replays(self):
        for room_id, cfg in sorted(self.configs.items()):
            if cfg.kind != "room":
                continue
            manager = PuzzleManager(cfg.to_layout())
            result = SearchManager().solve(manager, cfg.algorithm)
            self.assertTrue(result.found, room_id)
            replay = PuzzleManager(cfg.to_layout())
            for action in result.actions:
                outcome = replay.apply(action)
                self.assertTrue(outcome.ok, "%s: %s" % (room_id, outcome.reason))
            self.assertTrue(replay.solved, room_id)
            self.assertEqual(result.cost, len(result.actions))

    def test_astar_matches_bfs_cost_in_every_room(self):
        """With unit costs and an admissible heuristic, the costs must agree."""
        for room_id, cfg in sorted(self.configs.items()):
            if cfg.kind != "room":
                continue
            manager = PuzzleManager(cfg.to_layout())
            bfs = SearchManager().solve(manager, "BFS", max_nodes=60000)
            astar = SearchManager().solve(manager, "A*", max_nodes=60000)
            self.assertTrue(bfs.found and astar.found, room_id)
            self.assertEqual(bfs.cost, astar.cost, room_id)

    def test_zero_node_limit_expands_nothing(self):
        manager = PuzzleManager(self.configs["era1_sunken_entrance"].to_layout())
        for algorithm in ("BFS", "A*", "DFS"):
            with self.subTest(algorithm=algorithm):
                result = SearchManager().solve(manager, algorithm, max_nodes=0)
                self.assertFalse(result.found)
                self.assertEqual(result.nodes_explored, 0)
                self.assertIn("node limit", result.message)

    def test_cached_actions_are_protected_from_caller_mutation(self):
        manager = PuzzleManager(self.configs["era1_sunken_entrance"].to_layout())
        search = SearchManager()
        result = search.solve(manager)
        original_actions = result.actions.copy()
        result.actions.clear()
        self.assertEqual(search.solve(manager).actions, original_actions)
        self.assertEqual(search.cache_hits, 1)

    def test_depth_limited_dfs_revisits_a_state_reached_by_a_shorter_path(self):
        @dataclass(frozen=True)
        class Node:
            name: str

            def key(self):
                return self.name

        class BranchingProblem:
            edges = {"start": ("long", "short"), "long": ("detour",),
                     "detour": ("shared",), "short": ("shared",), "shared": ("goal",)}

            def initial_state(self):
                return Node("start")

            def successors(self, state):
                return [(RotateMirror(mirror_id=name), Node(name))
                        for name in self.edges.get(state.name, ())]

            def is_goal(self, state):
                return state.name == "goal"

        result = dfs.search(BranchingProblem(), max_depth=3)
        self.assertTrue(result.found)
        self.assertEqual([action.mirror_id for action in result.actions], ["short", "shared", "goal"])

    def test_heuristic_is_admissible_and_consistent_on_era_one(self):
        """Check h <= true remaining cost, and h(n) <= 1 + h(n'), by measurement."""
        for room_id in ("era1_sunken_entrance", "era1_rotating_obelisks",
                        "era1_sun_clock_chamber",
                        "era1_guardian_statues", "era1_first_light_vault"):
            cfg = self.configs[room_id]
            manager = PuzzleManager(cfg.to_layout())
            layout = manager.layout
            start = manager.initial_state()
            # exact distance-to-goal for every reachable state, by backward BFS is
            # expensive, so forward BFS collects states and we solve each one.
            seen = {start.key(): start}
            queue = deque([start])
            while queue:
                state = queue.popleft()
                for _action, nxt in manager.successors(state):
                    if nxt.key() not in seen:
                        seen[nxt.key()] = nxt
                        queue.append(nxt)
            sample = list(seen.values())[:60]
            for state in sample:
                lit, _ = propagate_light(layout, state.mirrors, state.objects)
                h = heuristic(state, layout, lit)
                if manager.is_goal(state):
                    self.assertEqual(h, 0, "%s: goal must have h = 0" % room_id)
                    continue
                sub = _SubProblem(manager, state)
                truth = SearchManager().solve(sub, "BFS", max_nodes=40000)
                if truth.found:
                    self.assertLessEqual(h, truth.cost, "%s: h=%d > true cost %d" % (room_id, h, truth.cost))
                for _action, nxt in manager.successors(state):
                    nlit, _ = propagate_light(layout, nxt.mirrors, nxt.objects)
                    self.assertLessEqual(h, 1 + heuristic(nxt, layout, nlit),
                                         "%s: inconsistent heuristic" % room_id)

    def test_bfs_returns_shortest_solution_on_a_known_room(self):
        cfg = self.configs["era1_rotating_obelisks"]
        manager = PuzzleManager(cfg.to_layout())
        result = SearchManager().solve(manager, "BFS")
        self.assertTrue(result.found)
        # no shorter solution exists: exhaustive depth check
        shortest = _shortest_solution_length(manager)
        self.assertEqual(result.cost, shortest)

    def test_dfs_runs_and_reports_no_optimality_claim(self):
        for room_id, cfg in sorted(self.configs.items()):
            if cfg.kind != "room":
                continue
            with self.subTest(room=room_id):
                manager = PuzzleManager(cfg.to_layout())
                result = SearchManager().solve(manager, "DFS")
                self.assertTrue(result.found)
                self.assertEqual(result.algorithm, "DFS")
                self.assertIn("Not claimed", result.optimality)
                for action in result.actions:
                    self.assertTrue(manager.apply(action).ok)
                self.assertTrue(manager.solved)

    def test_metrics_are_populated(self):
        cfg = self.configs["era1_sunken_entrance"]
        manager = PuzzleManager(cfg.to_layout())
        result = SearchManager().solve(manager, "BFS")
        self.assertGreater(result.nodes_explored, 0)
        self.assertGreaterEqual(result.elapsed_ms, 0.0)
        rows = dict(result.metric_rows())
        self.assertEqual(set(rows), {"Solution Found", "Solution Cost", "Nodes Explored",
                                     "Execution Time", "Algorithm Used"})


class AgentTests(unittest.TestCase):
    def test_hint_replans_after_manual_progress_in_every_room(self):
        agent = AIRISAgent()
        for room_id, cfg in sorted(load_all().items()):
            if cfg.kind != "room":
                continue
            with self.subTest(room=room_id):
                manager = PuzzleManager(cfg.to_layout())
                initial = agent.cached_or_analyse(manager)
                self.assertTrue(manager.apply(initial.result.actions[0]).ok)
                report = agent.cached_or_analyse(manager)
                self.assertTrue(report.found)
                self.assertEqual(report.result.cost, initial.result.cost - 1)
                for action, label in zip(report.result.actions, report.steps, strict=True):
                    if isinstance(action, MoveObject):
                        self.assertIn(str(manager.state.object_cells()[action.object_id]), label)
                    self.assertTrue(manager.apply(action).ok)
                self.assertTrue(manager.solved)
                self.assertEqual(agent.cached_or_analyse(manager).result.cost, 0)

    def test_hint_explains_a_search_limit(self):
        cfg = load_all()["era1_sunken_entrance"]
        report = AIRISAgent(SearchManager(default_limit=0)).analyse(PuzzleManager(cfg.to_layout()))
        self.assertIn("node limit", report.hint())

    def test_hint_is_the_first_action_of_its_own_solution(self):
        cfg = load_all()["era2_hexagonal_chamber"]
        manager = PuzzleManager(cfg.to_layout())
        agent = AIRISAgent()
        report = agent.analyse(manager, era=2)
        self.assertTrue(report.found)
        self.assertEqual(report.algorithm, "A*")
        self.assertEqual(report.hint(), report.steps[0])
        self.assertEqual(len(report.steps), report.result.cost)

    def test_agent_never_invents_a_hint_when_no_solution_exists(self):
        cfg = load_all()["era1_sunken_entrance"]
        manager = PuzzleManager(cfg.to_layout())
        agent = AIRISAgent()
        report = agent.analyse(manager, era=1)
        # force the no-solution path by asking for a state that cannot reach the goal
        report.result.found = False
        report.result.actions = []
        self.assertIn("No solution", report.hint())

    def test_cached_report_is_reused_for_the_same_state_and_dropped_when_it_changes(self):
        cfg = load_all()["era1_sunken_entrance"]
        manager = PuzzleManager(cfg.to_layout())
        agent = AIRISAgent()
        first = agent.cached_or_analyse(manager, era=1)
        second = agent.cached_or_analyse(manager, era=1)
        self.assertIs(first, second)
        manager.apply(RotateMirror(mirror_id="M1"))
        third = agent.cached_or_analyse(manager, era=1)
        self.assertIsNot(first, third)


# --------------------------------------------------------------------------- helpers
class _SubProblem:
    """Search problem that starts from an arbitrary state of an existing manager."""

    def __init__(self, manager: PuzzleManager, state):
        self.manager = manager
        self.layout = manager.layout
        self._start = state

    def initial_state(self):
        return self._start

    def successors(self, state):
        return self.manager.successors(state)

    def is_goal(self, state):
        return self.manager.is_goal(state)


def _shortest_solution_length(manager: PuzzleManager) -> int:
    """Exhaustive breadth-first depth, independent of the search module under test."""
    start = manager.initial_state()
    frontier = deque([(start, 0)])
    seen = {start.key()}
    while frontier:
        state, depth = frontier.popleft()
        if manager.is_goal(state):
            return depth
        for _action, nxt in manager.successors(state):
            if nxt.key() in seen:
                continue
            seen.add(nxt.key())
            frontier.append((nxt, depth + 1))
    raise AssertionError("no solution")


if __name__ == "__main__":
    unittest.main()
