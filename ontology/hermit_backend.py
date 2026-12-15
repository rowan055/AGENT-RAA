"""HermitOntologyManager: the ontology with owlready2 and the HermiT reasoner.

This is the full path: OWL 2 classification by HermiT, which needs owlready2 and a Java
runtime. Where those are missing (a Windows laptop with neither), OntologyManager falls
back to ontology/rule_engine.py, which reads the same file and applies the same axiom.

The rest of the game depends on this class, never on owlready2 directly, so the
ontology technology stays replaceable and the queries stay testable (README 11.5).

The ontology supplies knowledge *about* a puzzle: which era a room belongs to, which
algorithm its puzzle uses, how many mirrors and symbols it has, whether it is
inferred to be complex. It never supplies a solution; the search layer does that.
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "ontology", "agent_raa.owl")


class OntologyError(RuntimeError):
    pass


class HermitOntologyManager:
    def __init__(self, path: Optional[str] = None, reason: bool = True):
        self.path = path or DEFAULT_PATH
        self.onto = None
        self.reasoned = False
        self.loaded_ms = 0.0
        self.reasoned_ms = 0.0
        self._load(reason=reason)

    # ------------------------------------------------------------------ loading
    def _load(self, reason: bool = True) -> None:
        import time
        from owlready2 import World

        if not os.path.exists(self.path):
            raise OntologyError("ontology file not found: %s (run tools/build_ontology.py)" % self.path)
        started = time.perf_counter()
        # Keep inferred triples and edits local to this game or test session.
        world = World()
        with open(self.path, "rb") as source:
            self.onto = world.get_ontology("http://agent-raa.local/ontology.owl").load(fileobj=source)
        self.loaded_ms = (time.perf_counter() - started) * 1000.0
        if reason:
            self.run_reasoner()

    def run_reasoner(self) -> None:
        """Classify the ontology with HermiT and keep the inferred model."""
        import time
        from owlready2 import sync_reasoner_hermit

        started = time.perf_counter()
        try:
            with self.onto:
                sync_reasoner_hermit([self.onto], infer_property_values=True, debug=0)
        except Exception as exc:                     # reasoner or Java unavailable
            raise OntologyError("the OWL reasoner could not run: %s" % (exc,)) from exc
        self.reasoned_ms = (time.perf_counter() - started) * 1000.0
        self.reasoned = True

    # ------------------------------------------------------------------ helpers
    def _individual(self, name: str):
        obj = self.onto[name]
        if obj is None:
            raise KeyError(name)
        return obj

    def _room(self, room_id: str):
        return self._individual(room_id)

    def _puzzle(self, room_id: str):
        return self._individual("%s_puzzle" % room_id)

    @staticmethod
    def _first(values, default=None):
        for value in values:
            return value
        return default

    # ------------------------------------------------------------------ queries
    def room_ids(self) -> List[str]:
        return sorted(r.name for r in self.onto.PuzzleRoom.instances())

    def hall_ids(self) -> List[str]:
        return sorted(r.name for r in self.onto.MainHall.instances())

    ERA_DIFFICULTY = {1: "beginner", 2: "intermediate", 3: "advanced"}

    def era_rooms(self, era_id: int) -> List[str]:
        """Rooms reachable from that era's Main Hall, in the order the hall lists them."""
        wanted = self.ERA_DIFFICULTY.get(era_id)
        for hall in self.onto.MainHall.instances():
            if self._first(hall.hasDifficulty, "") == wanted:
                return [room.name for room in hall.leadsTo]
        return []

    def _difficulty(self, room_id: str) -> str:
        return self._first(self._room(room_id).hasDifficulty, "")

    def difficulty(self, room_id: str) -> str:
        return self._difficulty(room_id)

    def room_theme(self, room_id: str) -> str:
        return self._first(self._room(room_id).hasRoomTheme, "")

    def algorithm_for(self, room_id: str) -> str:
        algorithm = self._first(self._puzzle(room_id).usesAlgorithm, None)
        if algorithm is None:
            return ""
        return {"alg_BFS": "BFS", "alg_AStar": "A*", "alg_DFS": "DFS", "alg_Greedy": "Greedy"}.get(algorithm.name, algorithm.name)

    def mirror_count(self, room_id: str) -> int:
        return int(self._first(self._puzzle(room_id).hasMirrorCount, 0))

    def symbol_count(self, room_id: str) -> int:
        return int(self._first(self._puzzle(room_id).hasSymbolCount, 0))

    def estimated_state_space(self, room_id: str) -> int:
        return int(self._first(self._puzzle(room_id).hasEstimatedStateSpace, 0))

    def is_complex(self, room_id: str) -> bool:
        """True when the reasoner classified the puzzle as ComplexPuzzle."""
        puzzle = self._puzzle(room_id)
        return any(cls.name == "ComplexPuzzle" for cls in puzzle.is_a)

    def classes_of(self, room_id: str) -> List[str]:
        return sorted(cls.name for cls in self._room(room_id).is_a if hasattr(cls, "name"))

    def objects_in(self, room_id: str) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for obj in self._room(room_id).containsObject:
            kind = next((cls.name for cls in obj.is_a if hasattr(cls, "name")), "GameObject")
            counts[kind] = counts.get(kind, 0) + 1
        return counts

    def describe(self, room_id: str) -> str:
        """One factual line for A.I.R.I.S. to frame a puzzle with ontology facts."""
        try:
            return ("%d mirrors, %d symbols, %s difficulty, solved with %s%s."
                    % (self.mirror_count(room_id), self.symbol_count(room_id),
                       self.difficulty(room_id), self.algorithm_for(room_id),
                       ", classified complex" if self.is_complex(room_id) else ""))
        except KeyError:
            return ""

    def leads_to(self, room_id: str) -> List[str]:
        """The rooms a Main Hall leads to, in the order the hall lists them."""
        return [room.name for room in self._room(room_id).leadsTo]

    def reasoner_line(self) -> str:
        return "HermiT"

    # ------------------------------------------------------------------ consistency
    def consistency(self) -> Tuple[bool, List[str]]:
        """Ask the reasoner whether the loaded ontology is consistent.

        HermiT raises on an inconsistent ontology, so a clean run is the check; the
        message list carries anything the run reported.
        """
        from owlready2 import sync_reasoner_hermit

        problems: List[str] = []
        try:
            with self.onto:
                sync_reasoner_hermit([self.onto], debug=0)
        except Exception as exc:
            return False, [str(exc)]
        inconsistent = list(self.onto.inconsistent_classes())
        for cls in inconsistent:
            problems.append("inconsistent class: %s" % (cls.name,))
        return (not problems), problems

    def check_contradiction(self, room_id: str) -> Tuple[bool, List[str]]:
        """Type a room as both PuzzleRoom and MainHall and confirm the reasoner objects.

        This is the validation use of the ontology from README 11.4: a content error
        is reported when the ontology is loaded, not when the game crashes.
        """
        from owlready2 import OwlReadyInconsistentOntologyError, sync_reasoner_hermit

        room = self._room(room_id)
        room.is_a.append(self.onto.MainHall)
        try:
            with self.onto:
                sync_reasoner_hermit([self.onto], debug=0)
            return True, ["the reasoner accepted a contradictory typing"]
        except OwlReadyInconsistentOntologyError as exc:
            return False, [str(exc) or "PuzzleRoom and MainHall are disjoint"]
        finally:
            room.is_a.remove(self.onto.MainHall)
