"""Tests for the tone, the reward engine and the ontology panel (15 Dec 2026).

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

from agent import voice                                    # noqa: E402
from game.rewards import RewardEngine                      # noqa: E402
from game.room_config import load_all                      # noqa: E402
from ontology.ontology_manager import OntologyManager      # noqa: E402
from ontology.play import OntologyView                     # noqa: E402


class VoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = load_all()

    def test_every_room_has_its_own_line(self):
        quips = [voice.room_quip(room_id) for room_id in sorted(self.configs)]
        self.assertEqual(len(quips), len(self.configs))
        self.assertEqual(len(set(quips)), len(quips), "two rooms share a line")
        for quip in quips:
            self.assertGreater(len(quip), 20)
            self.assertNotIn("TODO", quip)

    def test_greeting_is_era_line_plus_room_line(self):
        line = voice.greeting(2, "era2_hexagonal_chamber", "seed")
        self.assertIn(voice.room_quip("era2_hexagonal_chamber"), line)
        self.assertTrue(any(line.startswith(g) for g in voice.GREETINGS[2]))

    def test_pick_is_deterministic_and_varies(self):
        a = voice.pick(voice.GAIN_LINES, "same")
        self.assertEqual(a, voice.pick(voice.GAIN_LINES, "same"))
        seen = {voice.pick(voice.GAIN_LINES, i) for i in range(12)}
        self.assertGreater(len(seen), 1)

    def test_refusal_keeps_the_real_reason(self):
        line = voice.invalid_line("There is something in the way", 3)
        self.assertIn("There is something in the way", line)

    def test_hint_line_carries_the_step(self):
        line = voice.hint_line("Rotate mirror M1 at (4, 5)", 12, 1)
        self.assertIn("Rotate mirror M1 at (4, 5)", line)
        self.assertEqual(voice.hint_line("", 0, 1),
                         "Nothing to do: the room is already solved.")


class RewardTests(unittest.TestCase):
    def test_a_valid_action_always_pays(self):
        engine = RewardEngine()
        reward = engine.on_action(changed=True, symbols_before=0, symbols_after=0)
        self.assertGreater(reward.shards, 0)
        self.assertEqual(reward.total, reward.shards)

    def test_a_refused_action_still_pays_and_resets_the_streak(self):
        engine = RewardEngine()
        engine.on_action(True, 0, 0)
        engine.on_action(True, 0, 0)
        self.assertGreaterEqual(engine.streak, 2)
        reward = engine.on_invalid()
        self.assertGreater(reward.shards, 0)
        self.assertEqual(engine.streak, 0)
        self.assertEqual(reward.kind, "consolation")

    def test_waking_a_symbol_pays_more_than_a_plain_move(self):
        engine = RewardEngine()
        plain = engine.on_action(True, 0, 0)
        engine2 = RewardEngine()
        symbol = engine2.on_action(True, 0, 1)
        self.assertGreater(symbol.shards, plain.shards)

    def test_exploring_the_same_cell_pays_once(self):
        engine = RewardEngine()
        first = engine.on_explore((3, 4))
        second = engine.on_explore((3, 4))
        third = engine.on_explore((3, 5))
        self.assertGreater(first.shards, 0)
        self.assertEqual(second.shards, 0)
        self.assertGreater(third.shards, 0)

    def test_solving_pays_the_most(self):
        engine = RewardEngine()
        action = engine.on_action(True, 0, 0).shards
        self.assertGreater(engine.on_solve().shards, action)


class OntologyPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = load_all()
        cls.om = OntologyManager()
        cls.view = OntologyView(cls.om)

    def test_lines_are_read_from_the_model_not_written_by_hand(self):
        for room_id in ("era1_sunken_entrance", "era2_celestial_map", "era3_mechanical_sanctum"):
            cfg = self.configs[room_id]
            text = " ".join(self.view.room_lines(room_id))
            self.assertIn("%d mirrors" % len(cfg.mirrors), text)
            self.assertIn("%d symbols" % len(cfg.symbols), text)
            self.assertIn(cfg.algorithm, text)

    def test_inferred_classification_matches_the_reasoner(self):
        for room_id, cfg in sorted(self.configs.items()):
            if cfg.kind != "room":
                continue
            lines = " ".join(self.view.room_lines(room_id))
            if self.om.is_complex(room_id):
                self.assertIn("inferred: ComplexPuzzle", lines, room_id)
            else:
                self.assertIn("inferred: plain puzzle", lines, room_id)

    def test_halls_do_not_claim_a_puzzle_classification(self):
        lines = " ".join(self.view.room_lines("era1_awakening_hall"))
        self.assertIn("era hub, not a puzzle", lines)
        self.assertNotIn("ComplexPuzzle", lines)
        self.assertIn("5 rooms", lines)

    def test_consistency_line_is_a_real_reasoner_result(self):
        self.assertIn("consistent", self.view.consistency_line())
        ok, problems = self.om.consistency()
        self.assertTrue(ok, problems)

    def test_counts_come_from_the_rooms_in_the_model(self):
        line = self.view.counts_line()
        self.assertIn("%d rooms" % len(self.om.room_ids()), line)
        self.assertIn("complex", line)

    def test_view_without_an_ontology_says_so(self):
        view = OntologyView(None)
        self.assertEqual(view.room_lines("era1_sunken_entrance")[0], "ontology: not loaded")
        self.assertEqual(view.consistency_line(), "reasoner: offline")


if __name__ == "__main__":
    unittest.main()


class SolutionIntegrityTests(unittest.TestCase):
    """The search cache must never hand one room's solution to another.

    Two rooms can share a mirror, object and symbol layout, so the cache key includes
    the room. Without it, the agent returned the previous room's actions and the room
    could not be solved from them (found 15 December 2026).
    """

    @classmethod
    def setUpClass(cls):
        from agent.airis_agent import AIRISAgent
        from ai.search_manager import SearchManager
        from puzzle.puzzle_manager import PuzzleManager
        cls.configs = load_all()
        cls.shared = SearchManager()
        cls.agent = AIRISAgent(cls.shared)
        cls.PuzzleManager = PuzzleManager

    def test_every_room_is_solved_by_the_actions_the_agent_returns(self):
        for room_id, cfg in sorted(self.configs.items()):
            if cfg.kind != "room":
                continue
            manager = self.PuzzleManager(cfg.to_layout())
            report = self.agent.analyse(manager, cfg.era)
            self.assertTrue(report.found, room_id)
            for action in report.result.actions:
                applied = manager.apply(action)
                self.assertTrue(applied.ok, "%s refused %s: %s" % (room_id, action, applied.reason))
            self.assertTrue(manager.solved, "%s not solved by its own solution" % room_id)

    def test_the_cache_key_carries_the_room(self):
        from puzzle.puzzle_manager import PuzzleManager
        cfg_a = self.configs["era1_rotating_obelisks"]
        cfg_b = self.configs["era1_sun_clock_chamber"]
        a = PuzzleManager(cfg_a.to_layout())
        b = PuzzleManager(cfg_b.to_layout())
        self.agent.analyse(a, cfg_a.era)
        report_b = self.agent.analyse(b, cfg_b.era)
        self.assertEqual(report_b.result.found, True)
        for action in report_b.result.actions:
            self.assertTrue(b.apply(action).ok)
        self.assertTrue(b.solved)
