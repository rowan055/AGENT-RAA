"""Persisting a journey: which rooms are finished and where the player stopped.

A save is a small JSON document so a half-finished journey survives a restart.
Every read is defensive: a corrupt or older file is reported as "no journey"
rather than crashing the game (README 13, error handling).
"""
from __future__ import annotations

import json
import os
import time
from typing import Dict, Optional, Set

SAVE_VERSION = 1


def default_path() -> str:
    base = os.environ.get("AGENTRAA_SAVE_DIR")
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".agentraa")
    return os.path.join(base, "journey.json")


def _serialise(progress, era: int, room_id: Optional[str]) -> dict:
    completed: Dict[str, list] = {}
    for era_id, rooms in getattr(progress, "completed", {}).items():
        completed[str(era_id)] = sorted(rooms)
    return {
        "version": SAVE_VERSION,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "era": int(era),
        "room": room_id,
        "visits": dict(getattr(progress, "visits", {})),
        "completed": completed,
    }


def save(progress, era: int, room_id: Optional[str] = None, path: Optional[str] = None) -> str:
    """Write the journey to disk and return the path it went to."""
    target = path or default_path()
    directory = os.path.dirname(target)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(_serialise(progress, era, room_id), handle, indent=2)
    os.replace(tmp, target)
    return target


def load(path: Optional[str] = None) -> Optional[dict]:
    """Read a journey. Returns None when there is none, or it cannot be trusted."""
    target = path or default_path()
    try:
        with open(target, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != SAVE_VERSION:
        return None
    era = data.get("era")
    if not isinstance(era, int) or era < 1 or era > 3:
        return None
    completed = data.get("completed") or {}
    if not isinstance(completed, dict):
        return None
    return data


def has_save(path: Optional[str] = None) -> bool:
    return load(path) is not None


def apply_to_progress(data: dict, progress) -> None:
    """Copy a loaded journey onto a Progress object."""
    completed: Dict[int, Set[str]] = {}
    for era_id, rooms in (data.get("completed") or {}).items():
        try:
            key = int(era_id)
        except (TypeError, ValueError):
            continue
        if isinstance(rooms, list):
            completed[key] = {str(r) for r in rooms}
    progress.completed = completed
    visits = data.get("visits")
    if isinstance(visits, dict):
        progress.visits = {str(k): int(v) for k, v in visits.items() if isinstance(v, int)}
