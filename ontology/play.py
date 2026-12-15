"""OntologyView: the ontology as the player sees it (README 11, user direction).

The panel in the corner of the HUD is not decoration. Every line it shows is read out
of the loaded OWL model at the moment it is shown: the classes the room carries, the
classification the reasoner produced (a puzzle is ComplexPuzzle only if the axiom in
the ontology makes it so), the counts and the algorithm the room is assigned. Nothing
here is written by hand per room, so if the ontology changes, the panel changes.
"""
from __future__ import annotations

from typing import Dict, List, Optional

BORING = {"Thing", "NamedIndividual", "PuzzleRoom", "MainHall", "Room", "GameObject",
          "Level", "Puzzle"}


class OntologyView:
    def __init__(self, manager=None):
        self.om = manager
        self._cache: Dict[str, List[str]] = {}
        self._consistent: Optional[bool] = None
        self._rooms: Optional[set] = None

    # ------------------------------------------------------------------ helpers
    @property
    def available(self) -> bool:
        return self.om is not None

    def _room_ids(self) -> set:
        """Which individuals are puzzle rooms, asked of the model once."""
        if self._rooms is None:
            try:
                self._rooms = set(self.om.room_ids())
            except Exception:
                self._rooms = set()
        return self._rooms

    def _classes(self, room_id: str) -> List[str]:
        try:
            names = [c for c in self.om.classes_of(room_id) if c not in BORING]
        except Exception:
            return []
        return names

    # ------------------------------------------------------------------ lines
    def room_lines(self, room_id: str) -> List[str]:
        """Four short lines for the HUD, or an explanation when the ontology is off."""
        if not self.available:
            return ["ontology: not loaded", "reasoner: offline", "", ""]
        cached = self._cache.get(room_id)
        if cached is not None:
            return list(cached)
        try:
            classes = self._classes(room_id)
            is_puzzle_room = room_id in self._room_ids()
            if not is_puzzle_room:
                leads = self.om.leads_to(room_id)
                lines = ["type: MainHall",
                         "inferred: era hub, not a puzzle",
                         "%d rooms behind its doors" % len(leads),
                         "no search needed here: this is the map"]
                self._cache[room_id] = lines
                return list(lines)
            complex_room = self.om.is_complex(room_id)
            difficulty = self.om.difficulty(room_id) or "unrated"
            mirrors = self.om.mirror_count(room_id)
            symbols = self.om.symbol_count(room_id)
            space = self.om.estimated_state_space(room_id)
            algorithm = self.om.algorithm_for(room_id) or "none"
            lines = [
                ("type: %s" % ", ".join(classes[:2])) if classes else "type: PuzzleRoom",
                "inferred: %s" % ("ComplexPuzzle" if complex_room else "plain puzzle"),
                "%d mirrors, %d symbols, %s" % (mirrors, symbols, difficulty),
                "%s, ~%s states" % (algorithm, "{:,}".format(space)),
            ]
        except Exception as exc:                       # never let the panel break play
            lines = ["ontology: read failed", str(exc)[:48], "", ""]
        self._cache[room_id] = lines
        return list(lines)

    def consistency_line(self) -> str:
        """Which engine is answering, and what its own consistency check returned.

        The engine is named every time: on a machine with no Java the built-in rules
        answer, and the panel has to say so rather than look identical to HermiT.
        """
        if not self.available:
            return "reasoner: offline"
        if self._consistent is None:
            try:
                ok, _problems = self.om.consistency()
                self._consistent = bool(ok)
            except Exception:
                self._consistent = False
        engine = self.om.backend_line()
        return "reasoner: %s, %s" % (engine, "consistent" if self._consistent else "reported a problem")

    def counts_line(self) -> str:
        """Rooms the reasoner classifies as complex, straight from the model."""
        if not self.available:
            return ""
        try:
            rooms = self.om.room_ids()
            complex_rooms = [r for r in rooms if self.om.is_complex(r)]
        except Exception:
            return ""
        return "%d rooms, %d complex" % (len(rooms), len(complex_rooms))

    def facts_for_speech(self, room_id: str) -> str:
        """One spoken line of ontology facts for A.I.R.I.S. to frame a puzzle with."""
        if not self.available:
            return ""
        try:
            return self.om.describe(room_id)
        except Exception:
            return ""
