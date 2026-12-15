"""The audio registry: it must be complete, silent when it has no files, and safe."""
import unittest
import wave
from pathlib import Path

from audio.audio_manager import AudioManager, load_registry
from game.game_manager import Settings

EVENTS = ("menu_ambience", "temple_ambience", "player_step", "object_interaction",
          "mirror_rotation", "symbol_activation", "puzzle_success", "airis_feedback",
          "era_completion")


class AudioRegistryTest(unittest.TestCase):
    def test_every_event_the_game_raises_is_registered(self):
        registry = load_registry()
        for event in EVENTS:
            self.assertIn(event, registry, event)

    def test_missing_registry_is_not_a_crash(self):
        self.assertEqual(load_registry("/nonexistent/audio.yaml"), {})

    def test_no_mixer_means_silent(self):
        manager = AudioManager(None, Settings())
        self.assertEqual(manager.state.registry, len(EVENTS))
        self.assertEqual(manager.state.loaded, 0)
        self.assertTrue(manager.state.silent)
        self.assertFalse(manager.play("mirror_rotation"))
        self.assertIn("no mixer", manager.status_line())

    def test_every_registered_audio_asset_is_a_readable_wave(self):
        root = Path(__file__).resolve().parents[1]
        for spec in load_registry().values():
            with self.subTest(event=spec.event), wave.open(str(root / spec.path), "rb") as clip:
                self.assertGreater(clip.getnframes(), 0)

    def test_volumes_clamp_and_reach_the_gain(self):
        settings = Settings()
        manager = AudioManager(None, settings)
        manager.set_volume("sfx", 5.0)
        self.assertEqual(manager.volumes["sfx"], 1.0)
        manager.set_master(-3.0)
        self.assertEqual(manager.master, 0.0)
        self.assertEqual(manager.gain_for("mirror_rotation"), 0.0)
        manager.set_master(1.0)
        manager.set_volume("sfx", 1.0)
        self.assertAlmostEqual(manager.gain_for("mirror_rotation"), 0.55, places=3)

    def test_settings_sliders_drive_the_channels(self):
        settings = Settings()
        settings.set("master_volume", 50)
        settings.set("music_volume", 20)
        settings.set("sfx_volume", 100)
        manager = AudioManager(None, settings)
        manager.apply_settings()
        self.assertAlmostEqual(manager.master, 0.5)
        self.assertAlmostEqual(manager.volumes["music"], 0.2)
        self.assertAlmostEqual(manager.volumes["sfx"], 1.0)
        self.assertAlmostEqual(manager.gain_for("temple_ambience"), 0.7 * 0.5 * 0.2, places=3)

    def test_unknown_event_is_refused(self):
        manager = AudioManager(None, Settings())
        self.assertFalse(manager.play("no_such_event"))
        self.assertEqual(manager.gain_for("no_such_event"), 0.0)


if __name__ == "__main__":
    unittest.main()
