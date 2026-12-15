"""Tests for the OWL ontology, the reasoner and the named queries (README 11).

Run:  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game.room_config import load_all                      # noqa: E402
from ontology import queries                                # noqa: E402
from ontology.ontology_manager import OntologyManager       # noqa: E402


class OntologyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = load_all()
        cls.om = OntologyManager()

    # ------------------------------------------------------------------ structure
    def test_all_rooms_and_halls_are_individuals(self):
        rooms = self.om.room_ids()
        halls = self.om.hall_ids()
        expected_rooms = sorted(k for k, v in self.configs.items() if v.kind == "room")
        expected_halls = sorted(k for k, v in self.configs.items() if v.kind == "hall")
        self.assertEqual(rooms, expected_rooms)
        self.assertEqual(halls, expected_halls)
        self.assertEqual(len(rooms), 15)
        self.assertEqual(len(halls), 3)

    def test_reasoner_runs(self):
        self.assertTrue(self.om.reasoned)
        self.assertGreater(self.om.loaded_ms, 0.0)
        self.assertGreaterEqual(self.om.reasoned_ms, 0.0)

    def test_each_hall_leads_to_its_five_rooms(self):
        for era_id in (1, 2, 3):
            rooms = self.om.era_rooms(era_id)
            self.assertEqual(len(rooms), 5, "era %d should lead to five rooms" % era_id)
            for room_id in rooms:
                self.assertEqual(self.configs[room_id].era, era_id)

    # ------------------------------------------------------------------ inference
    def test_complex_puzzle_is_inferred_not_asserted(self):
        """The axiom decides: the ontology states >=4 mirrors and >=3 symbols on the
        puzzle, and the rooms that meet both thresholds are the A* ones."""
        for room_id, cfg in sorted(self.configs.items()):
            if cfg.kind != "room":
                continue
            expected = (len(cfg.mirrors) >= 4 and len(cfg.symbols) >= 3
                        and cfg.algorithm == "A*")
            self.assertEqual(self.om.is_complex(room_id), expected,
                             "%s complex inference wrong" % room_id)
        self.assertTrue(any(self.om.is_complex(r) for r in self.om.room_ids()))
        self.assertFalse(self.om.is_complex("era1_sunken_entrance"))

    def test_every_puzzle_is_both_light_and_shadow(self):
        if self.om.backend != "hermit":
            self.skipTest("needs the owlready2 model; the rule engine is covered in "
                          "tests/test_rule_backend.py")
        for room_id in self.om.room_ids():
            puzzle = self.om.onto["%s_puzzle" % room_id]
            classes = {c.name for c in puzzle.is_a}
            self.assertIn("LightPuzzle", classes)
            self.assertIn("ShadowPathPuzzle", classes)

    def test_disjointness_catches_a_contradiction(self):
        """A room typed as both PuzzleRoom and MainHall must be rejected."""
        consistent, problems = self.om.check_contradiction("era1_sunken_entrance")
        self.assertFalse(consistent, "the reasoner should reject a contradictory typing")
        self.assertTrue(problems)
        # and the ontology is clean again afterwards
        ok, problems = self.om.consistency()
        self.assertTrue(ok, problems)

    # ------------------------------------------------------------------ data
    def test_counts_match_the_room_configs(self):
        for room_id, cfg in self.configs.items():
            if cfg.kind != "room":
                continue
            self.assertEqual(self.om.mirror_count(room_id), len(cfg.mirrors), room_id)
            self.assertEqual(self.om.symbol_count(room_id), len(cfg.symbols), room_id)
            self.assertEqual(self.om.room_theme(room_id), cfg.theme, room_id)
            self.assertEqual(self.om.algorithm_for(room_id), cfg.algorithm, room_id)

    def test_estimated_state_space_is_declared_not_measured(self):
        for room_id in self.om.room_ids():
            value = self.om.estimated_state_space(room_id)
            self.assertGreater(value, 0)
            self.assertLess(value, 10 ** 9)

    def test_objects_are_attached_to_their_rooms(self):
        counts = self.om.objects_in("era1_sunken_entrance")
        self.assertEqual(counts.get("Mirror"), 2)
        self.assertEqual(counts.get("Symbol"), 2)
        self.assertEqual(counts.get("LightSource"), 1)
        self.assertEqual(counts.get("ExitDoor"), 1)

    def test_describe_line_uses_only_ontology_facts(self):
        line = self.om.describe("era2_celestial_map")
        self.assertIn("mirrors", line)
        self.assertIn("A*", line)
        self.assertIn("complex", line)

    # ------------------------------------------------------------------ sparql
    def test_named_queries_return_rows(self):
        if self.om.backend != "hermit":
            self.skipTest("SPARQL queries need owlready2, which this backend does not use")
        rows = queries.run(self.om.onto, "rooms_of_hall")
        self.assertEqual(sorted(room.name for room, in rows), self.om.room_ids())
        rows = queries.run(self.om.onto, "rooms_using_algorithm")
        algorithms = {"alg_AStar": "A*", "alg_BFS": "BFS", "alg_DFS": "DFS"}
        self.assertEqual(sorted((room.name, algorithms[algo.name]) for room, algo in rows),
                         [(room, self.configs[room].algorithm) for room in self.om.room_ids()])
        rows = queries.run(self.om.onto, "complex_puzzles")
        self.assertEqual(sorted(puzzle.name for puzzle, in rows),
                         [room + "_puzzle" for room in self.om.room_ids() if self.om.is_complex(room)])
        rows = queries.run(self.om.onto, "symbols_per_room")
        self.assertEqual(sorted((room.name, count) for room, count in rows),
                         [(room, len(self.configs[room].symbols)) for room in self.om.room_ids()])
        with self.assertRaises(KeyError):
            queries.run(self.om.onto, "no_such_query")


if __name__ == "__main__":
    unittest.main()
