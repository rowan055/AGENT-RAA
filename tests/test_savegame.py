"""The saved journey: it must round-trip, and it must never crash the game."""
import os
import tempfile
import unittest

from game import savegame
from game.room_manager import Progress


class SaveJourneyTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="agentraa_save_")
        self.path = os.path.join(self.dir, "journey.json")

    def test_round_trip(self):
        progress = Progress()
        progress.mark_complete(1, "era1_sunken_entrance")
        progress.mark_complete(1, "era1_guardian_statues")
        progress.visits["era2_hexagonal_chamber"] = 2
        savegame.save(progress, 2, "era2_hexagonal_chamber", self.path)

        data = savegame.load(self.path)
        self.assertIsNotNone(data)
        self.assertEqual(data["era"], 2)
        self.assertEqual(data["room"], "era2_hexagonal_chamber")

        restored = Progress()
        savegame.apply_to_progress(data, restored)
        self.assertTrue(restored.is_complete(1, "era1_sunken_entrance"))
        self.assertTrue(restored.is_complete(1, "era1_guardian_statues"))
        self.assertEqual(restored.count(1), 2)
        self.assertEqual(restored.visits["era2_hexagonal_chamber"], 2)

    def test_missing_file_is_no_journey(self):
        self.assertIsNone(savegame.load(self.path))
        self.assertFalse(savegame.has_save(self.path))

    def test_corrupt_file_is_no_journey(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        self.assertIsNone(savegame.load(self.path))

    def test_unknown_version_is_rejected(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write('{"version": 99, "era": 1, "completed": {}}')
        self.assertIsNone(savegame.load(self.path))

    def test_impossible_era_is_rejected(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write('{"version": 1, "era": 7, "completed": {}}')
        self.assertIsNone(savegame.load(self.path))


if __name__ == "__main__":
    unittest.main()
