"""Plays the game's sound events from a config-driven registry.

The registry lists every event the game can raise and the file that should play
for it. Nothing here invents audio: if a file is absent, or the mixer cannot be
opened at all, the event becomes a silent no-op that reports why.
"""
from __future__ import annotations

import os
from panda3d.core import Filename
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(ROOT, "configs", "audio.yaml")

MUSIC, SFX = "music", "sfx"


@dataclass(frozen=True)
class SoundSpec:
    event: str
    path: str
    channel: str = SFX
    loop: bool = False
    gain: float = 1.0


@dataclass
class AudioState:
    """What the manager can and cannot do, for the settings screen and reports."""
    registry: int = 0
    loaded: int = 0
    missing: List[str] = field(default_factory=list)
    mixer: bool = False
    reason: str = "not initialised"

    @property
    def silent(self) -> bool:
        return self.loaded == 0


def load_registry(path: str = REGISTRY) -> Dict[str, SoundSpec]:
    """Read the sound registry. A missing or broken registry means no sounds."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
    except (OSError, yaml.YAMLError):
        return {}
    events = data.get("events") or {}
    registry: Dict[str, SoundSpec] = {}
    for event, entry in events.items():
        if not isinstance(entry, dict) or not entry.get("file"):
            continue
        registry[str(event)] = SoundSpec(
            event=str(event),
            path=str(entry["file"]),
            channel=str(entry.get("channel", SFX)),
            loop=bool(entry.get("loop", False)),
            gain=float(entry.get("gain", 1.0)),
        )
    return registry


class AudioManager:
    """Owns the sound registry, the loaded sounds and the three volume channels."""

    def __init__(self, base=None, settings=None, registry_path: str = REGISTRY):
        self.base = base
        self.settings = settings
        self.registry: Dict[str, SoundSpec] = load_registry(registry_path)
        self.state = AudioState(registry=len(self.registry))
        self.sounds: Dict[str, object] = {}
        self.playing: Dict[str, object] = {}
        self.volumes = {MUSIC: 0.6, SFX: 0.8}
        self.master = 0.8
        self._load()

    # ------------------------------------------------------------------ setup
    def _load(self) -> None:
        if not self.registry:
            self.state.reason = "no sound registry"
            return
        loader = getattr(self.base, "loader", None) if self.base is not None else None
        if loader is None:
            self.state.reason = "no mixer available"
            self.state.missing = sorted(self.registry)
            return
        managers = getattr(self.base, "sfxManagerList", ())
        if not any(manager.isValid() for manager in managers):
            self.state.reason = "no mixer available"
            return
        self.state.mixer = True
        for event, spec in self.registry.items():
            path = spec.path if os.path.isabs(spec.path) else os.path.join(ROOT, spec.path)
            if not os.path.exists(path):
                self.state.missing.append(event)
                continue
            try:
                sound = loader.loadSfx(Filename.fromOsSpecific(path).getFullpath())
            except Exception:
                self.state.missing.append(event)
                continue
            if sound is None:
                self.state.missing.append(event)
                continue
            self.sounds[event] = sound
        self.state.loaded = len(self.sounds)
        if self.state.loaded == 0:
            self.state.reason = "no audio files present: silent by design"
        elif self.state.missing:
            self.state.reason = "%d of %d events have no file" % (
                len(self.state.missing), self.state.registry)
        else:
            self.state.reason = "ready"

    # ------------------------------------------------------------------ volumes
    def apply_settings(self, settings=None) -> None:
        """Push the three Settings sliders into the mixer."""
        settings = settings or self.settings
        if settings is None:
            return
        self.master = max(0.0, min(1.0, float(settings.get("master_volume", 80)) / 100.0))
        self.volumes[MUSIC] = max(0.0, min(1.0, float(settings.get("music_volume", 60)) / 100.0))
        self.volumes[SFX] = max(0.0, min(1.0, float(settings.get("sfx_volume", 80)) / 100.0))
        self._reapply_volumes()

    def set_volume(self, channel: str, value: float) -> None:
        if channel not in self.volumes:
            return
        self.volumes[channel] = max(0.0, min(1.0, float(value)))
        self._reapply_volumes()

    def set_master(self, value: float) -> None:
        self.master = max(0.0, min(1.0, float(value)))
        self._reapply_volumes()

    def gain_for(self, event: str) -> float:
        spec = self.registry.get(event)
        if spec is None:
            return 0.0
        return max(0.0, min(1.0, spec.gain * self.master * self.volumes.get(spec.channel, 1.0)))

    def _reapply_volumes(self) -> None:
        for event, sound in self.playing.items():
            try:
                sound.setVolume(self.gain_for(event))
            except Exception:
                pass

    # ------------------------------------------------------------------ playback
    def play(self, event: str, force: bool = False) -> bool:
        """Play an event. Returns True only when a real sound was started."""
        spec = self.registry.get(event)
        sound = self.sounds.get(event)
        if spec is None or sound is None:
            return False
        if not force and event in self.playing and self.playing[event] is sound and sound.status() == sound.PLAYING:
            return True
        try:
            sound.setLoop(spec.loop)
            sound.setVolume(self.gain_for(event))
            sound.play()
        except Exception:
            return False
        self.playing[event] = sound
        return True

    def stop(self, event: str) -> None:
        sound = self.playing.pop(event, None)
        if sound is None:
            return
        try:
            sound.stop()
        except Exception:
            pass

    def stop_channel(self, channel: str) -> None:
        for event in [e for e in self.playing if self.registry.get(e) and self.registry[e].channel == channel]:
            self.stop(event)

    # ------------------------------------------------------------------ reporting
    def status_line(self) -> str:
        if self.state.silent:
            return "Audio: %s" % self.state.reason
        return "Audio: %d of %d events loaded" % (self.state.loaded, self.state.registry)

    def describe(self) -> dict:
        return {
            "registry": self.state.registry,
            "loaded": self.state.loaded,
            "missing": list(self.state.missing),
            "mixer": self.state.mixer,
            "reason": self.state.reason,
            "master": self.master,
            "music": self.volumes[MUSIC],
            "sfx": self.volumes[SFX],
        }
