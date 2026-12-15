"""The built-in rule engine must answer exactly what HermiT answers (15 Dec 2026).

Her laptop has Python 3.14, no Java and no compiler, and owlready2 is published as
source only. The game therefore has to show the full ontology panel - including the
inferred ComplexPuzzle classification - without owlready2 or HermiT, and the panel has
to say which engine produced it.

Run:  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game.room_config import load_all                        # noqa: E402
from ontology.ontology_manager import OntologyManager         # noqa: E402
from ontology.play import OntologyView                        # noqa: E402
from ontology.rule_engine import RuleOntologyManager          # noqa: E402


class RuleEngineAgreementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = load_all()
        cls.rules = OntologyManager(backend="rules")
        cls.hermit = None
        try:
            cls.hermit = OntologyManager(backend="hermit")
        except Exception:
            cls.hermit = None

    def test_the_rule_engine_is_the_one_in_use(self):
        self.assertEqual(self.rules.backend, "rules")
        self.assertIn("built-in", self.rules.backend_line())

    def test_counts_and_classification_agree_with_hermit(self):
        if self.hermit is None or self.hermit.backend != "hermit":
            self.skipTest("no HermiT on this machine")
        for room_id in sorted(self.hermit.room_ids()):
            self.assertEqual(self.rules.is_complex(room_id), self.hermit.is_complex(room_id), room_id)
            self.assertEqual(self.rules.mirror_count(room_id), self.hermit.mirror_count(room_id), room_id)
            self.assertEqual(self.rules.symbol_count(room_id), self.hermit.symbol_count(room_id), room_id)
            self.assertEqual(self.rules.difficulty(room_id), self.hermit.difficulty(room_id), room_id)
            self.assertEqual(self.rules.room_theme(room_id), self.hermit.room_theme(room_id), room_id)
            self.assertEqual(self.rules.algorithm_for(room_id), self.hermit.algorithm_for(room_id), room_id)
            self.assertEqual(self.rules.estimated_state_space(room_id),
                             self.hermit.estimated_state_space(room_id), room_id)
            self.assertEqual(self.rules.describe(room_id), self.hermit.describe(room_id), room_id)
            self.assertEqual(self.rules.objects_in(room_id), self.hermit.objects_in(room_id), room_id)
        for era in (1, 2, 3):
            self.assertEqual(self.rules.era_rooms(era), self.hermit.era_rooms(era))
        self.assertEqual(self.rules.room_ids(), self.hermit.room_ids())
        self.assertEqual(self.rules.hall_ids(), self.hermit.hall_ids())

    def test_the_rule_engine_reproduces_the_room_configs(self):
        for room_id, cfg in sorted(self.configs.items()):
            if cfg.kind != "room":
                continue
            self.assertEqual(self.rules.mirror_count(room_id), len(cfg.mirrors), room_id)
            self.assertEqual(self.rules.symbol_count(room_id), len(cfg.symbols), room_id)
            self.assertEqual(self.rules.algorithm_for(room_id), cfg.algorithm, room_id)

    def test_classification_is_read_from_the_ontology_file(self):
        """Raise the ontology's own threshold and the classification must follow."""
        source = os.path.join(ROOT, "ontology", "agent_raa.owl")
        with tempfile.TemporaryDirectory() as tmp:
            copy = os.path.join(tmp, "strict.owl")
            shutil.copy(source, copy)
            with open(copy, "r", encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn(">4</xsd:minInclusive>", text)
            with open(copy, "w", encoding="utf-8") as fh:
                fh.write(text.replace(">4</xsd:minInclusive>", ">9</xsd:minInclusive>"))
            strict = RuleOntologyManager(copy)
            self.assertFalse(any(strict.is_complex(room) for room in strict.room_ids()),
                             "no room has nine mirrors, so nothing should be complex")

    def test_disjointness_axiom_is_enforced(self):
        consistent, problems = self.rules.consistency()
        self.assertTrue(consistent, problems)
        consistent, problems = self.rules.check_contradiction("era1_sunken_entrance")
        self.assertFalse(consistent)
        self.assertTrue(problems)
        consistent, problems = self.rules.consistency()
        self.assertTrue(consistent, problems)


class FallbackTests(unittest.TestCase):
    def test_missing_owlready2_falls_back_to_the_rule_engine(self):
        saved = sys.modules.get("ontology.hermit_backend", "missing")
        sys.modules["ontology.hermit_backend"] = None      # makes the import fail
        try:
            manager = OntologyManager(backend="hermit")
        finally:
            if saved == "missing":
                sys.modules.pop("ontology.hermit_backend", None)
            else:
                sys.modules["ontology.hermit_backend"] = saved
        self.assertEqual(manager.backend, "rules")
        self.assertTrue(manager.hermit_error)
        self.assertTrue(manager.is_complex("era2_celestial_map"))
        self.assertFalse(manager.is_complex("era1_sunken_entrance"))
        self.assertEqual(manager.classes_of("era2_celestial_map"), ["PuzzleRoom"])

    def test_panel_shows_the_engine_and_the_inferred_classification(self):
        manager = OntologyManager(backend="rules")
        view = OntologyView(manager)
        lines = " ".join(view.room_lines("era2_celestial_map"))
        self.assertIn("inferred: ComplexPuzzle", lines)
        footer = view.consistency_line()
        self.assertIn("built-in", footer)
        self.assertIn("consistent", footer)
        self.assertNotIn("HermiT", footer)


if __name__ == "__main__":
    unittest.main()
