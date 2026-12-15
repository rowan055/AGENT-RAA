"""RoomManager: room lifecycle and progression (README 12.1).

It knows the map of each era, which rooms are complete, and how to move the player
between a Main Hall and a puzzle room. It does not know the puzzle rules; the
PuzzleManager owns those.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple


@dataclass
class Progress:
    completed: Dict[str, Set[str]] = field(default_factory=dict)   # era id -> room ids
    visits: Dict[str, int] = field(default_factory=dict)

    def mark_complete(self, era: int, room_id: str) -> None:
        self.completed.setdefault(era, set()).add(room_id)

    def is_complete(self, era: int, room_id: str) -> bool:
        return room_id in self.completed.get(era, set())

    def count(self, era: int) -> int:
        return len(self.completed.get(era, set()))

    def total(self) -> int:
        return sum(len(v) for v in self.completed.values())

    def eras_complete(self, eras: Sequence[dict]) -> int:
        return sum(1 for era in eras if self.count(era["id"]) >= len(era["rooms"]))

    def door_state(self, era: int, room_id: str) -> str:
        if self.is_complete(era, room_id):
            return "complete"
        if self.visits.get(room_id, 0) > 0:
            return "in_progress"
        return "untouched"


class RoomManager:
    def __init__(self, configs: Dict[str, object], eras_data: dict):
        self.configs = configs
        self.eras = eras_data["eras"]
        self.progress = Progress()
        self.current_era: int = 1
        self.current_room_id: Optional[str] = None
        self.in_hall: bool = True

    # ------------------------------------------------------------------ eras
    def era(self, era_id: int) -> dict:
        for era in self.eras:
            if era["id"] == era_id:
                return era
        raise KeyError(era_id)

    def era_name(self, era_id: int) -> str:
        try:
            return self.era(era_id)["name"]
        except KeyError:
            return ""

    def hall_config(self, era_id: int):
        return self.configs[self.era(era_id)["hall"]]

    def room_ids(self, era_id: int) -> List[str]:
        return list(self.era(era_id)["rooms"])

    def room_config(self, room_id: str):
        return self.configs[room_id]

    def era_unlocked(self, era_id: int) -> bool:
        if era_id <= 1:
            return True
        return self.progress.count(era_id - 1) >= len(self.room_ids(era_id - 1))

    def era_complete(self, era_id: int) -> bool:
        return self.progress.count(era_id) >= len(self.room_ids(era_id))

    def next_uncompleted(self, era_id: int) -> Optional[str]:
        for room_id in self.room_ids(era_id):
            if not self.progress.is_complete(era_id, room_id):
                return room_id
        return None

    def first_unlocked_era(self) -> int:
        for era in self.eras:
            if self.era_unlocked(era["id"]) and not self.era_complete(era["id"]):
                return era["id"]
        return self.eras[-1]["id"]

    # ------------------------------------------------------------------ transitions
    def enter_room(self, room_id: str) -> None:
        self.current_room_id = room_id
        self.in_hall = False
        self.progress.visits[room_id] = self.progress.visits.get(room_id, 0) + 1

    def leave_room(self) -> None:
        self.current_room_id = None
        self.in_hall = True

    def enter_era(self, era_id: int) -> None:
        self.current_era = era_id
        self.in_hall = True
        self.current_room_id = None

    def complete_room(self, room_id: str) -> None:
        cfg = self.configs[room_id]
        self.progress.mark_complete(cfg.era, room_id)

    def door_states(self, era_id: int) -> Dict[str, str]:
        return {room_id: self.progress.door_state(era_id, room_id) for room_id in self.room_ids(era_id)}
