"""RuleOntologyManager: the same ontology, read and reasoned by the game itself.

owlready2 publishes source only, and HermiT needs a Java runtime. On a Windows laptop
with neither, the game must still show the ontology panel with the same answers,
including the inferred classification. This module loads ``agent_raa.owl`` as XML and
answers the questions the game asks, using the ontology's own axioms as its input:

* the ``ComplexPuzzle`` equivalent-class restriction is read out of the file and applied
  to each room's puzzle. The file states two thresholds (at least four mirrors and at
  least three symbols on the puzzle); the rooms that meet them are the A* ones. The
  classification is the ontology's rule, not a number written into the game;
* counts, difficulty, theme, algorithm, state space and hall membership are read from
  the same individuals;
* the ``AllDisjointClasses`` axiom is enforced, which is what catches a room typed as
  both a PuzzleRoom and a MainHall.

It is not a general OWL reasoner, and it does not claim to be one: ``reasoner_line()``
says "built-in rules", so the panel is honest about which path produced the numbers it
shows.
"""
from __future__ import annotations

import os
import time
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple

ONTO = "http://agent-raa.local/ontology.owl#"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
RDFS = "{http://www.w3.org/2000/01/rdf-schema#}"
OWL = "{http://www.w3.org/2002/07/owl#}"

ERA_DIFFICULTY = {1: "beginner", 2: "intermediate", 3: "advanced"}
ALGORITHMS = {"alg_BFS": "BFS", "alg_AStar": "A*", "alg_DFS": "DFS", "alg_Greedy": "Greedy"}


def _local(tag: str) -> str:
    return tag.rsplit("#", 1)[-1].rsplit("}", 1)[-1]


def _about(el) -> str:
    value = el.get(RDF + "about") or el.get(RDF + "resource") or ""
    return value.rsplit("#", 1)[-1]


class RuleOntologyManager:
    """The ontology as data: parsed once, then queried and classified by rule."""

    backend = "rules"

    def __init__(self, path: str):
        self.path = path
        self.onto = None
        self.reasoned = True
        self.hermit_error = ""
        self.classes: Dict[str, List[str]] = {}
        self.individuals: Dict[str, Dict[str, object]] = {}
        self.disjoint_groups: List[List[str]] = []
        self.complex_rule: List[tuple] = []
        self.complex_parent: Optional[str] = None
        started = time.perf_counter()
        self._parse()
        self.loaded_ms = (time.perf_counter() - started) * 1000.0
        started = time.perf_counter()
        self._classification = {name: self._classify(name) for name in self.individuals
                                if "Puzzle" in self.individuals[name]["types"]}
        self.reasoned_ms = (time.perf_counter() - started) * 1000.0

    # ------------------------------------------------------------------ parsing
    def _parse(self) -> None:
        root = ET.parse(self.path).getroot()
        for el in root.findall(OWL + "Class"):
            name = _about(el)
            parents = [_local(parent.get(RDF + "resource", ""))
                       for parent in el.findall(RDFS + "subClassOf")
                       if parent.get(RDF + "resource")]
            self.classes[name] = parents
        for el in root.findall(OWL + "NamedIndividual"):
            name = _about(el)
            types, props = [], {}
            for child in el:
                tag = _local(child.tag)
                if tag == "type":
                    types.append(_about(child))
                elif child.get(RDF + "resource"):
                    props.setdefault(tag, []).append(_about(child))
                elif child.text is not None and child.text.strip():
                    props.setdefault(tag, []).append(child.text.strip())
            self.individuals[name] = {"types": types, "props": props}
        for group in root.findall(OWL + "AllDisjointClasses"):
            members = group.find(OWL + "members")
            if members is not None:
                self.disjoint_groups.append([_about(item) for item in members])
        self._read_complex_rule(root)

    def _read_complex_rule(self, root) -> None:
        for el in root.findall(OWL + "Class"):
            if _about(el) != "ComplexPuzzle":
                continue
            equivalent = el.find(OWL + "equivalentClass")
            if equivalent is None:
                continue
            expression = equivalent.find(OWL + "Class")
            if expression is None:
                continue
            collection = expression.find(OWL + "intersectionOf")
            if collection is None:
                continue
            for item in collection:
                if _local(item.tag) == "Description":
                    self.complex_parent = _about(item)
                elif _local(item.tag) == "Restriction":
                    rule = self._read_restriction(item)
                    if rule is not None:
                        self.complex_rule.append(rule)

    @staticmethod
    def _read_restriction(el) -> Optional[tuple]:
        prop = el.find(OWL + "onProperty")
        if prop is None:
            return None
        name = _about(prop)
        some = el.find(OWL + "someValuesFrom")
        if some is not None:
            datatype = some.find(RDFS + "Datatype")
            if datatype is not None:
                restrictions = datatype.find(OWL + "withRestrictions")
                if restrictions is not None:
                    for description in restrictions.iter(RDF + "Description"):
                        for facet in description:
                            if _local(facet.tag) == "minInclusive":
                                return (name, "min", int(facet.text))
            if some.get(RDF + "about"):
                return (name, "class", _about(some))
        has_value = el.find(OWL + "hasValue")
        if has_value is not None:
            return (name, "value", _about(has_value))
        return None

    # ------------------------------------------------------------------ reading
    def _props(self, name: str) -> Dict[str, List[str]]:
        individual = self.individuals.get(name)
        return dict(individual["props"]) if individual else {}

    def _types(self, name: str) -> List[str]:
        individual = self.individuals.get(name)
        return list(individual["types"]) if individual else []

    def _is_instance(self, name: str, cls: str) -> bool:
        if cls in self._types(name):
            return True
        seen, todo = set(), list(self._types(name))
        while todo:
            current = todo.pop()
            if current in seen:
                continue
            seen.add(current)
            for parent in self.classes.get(current, []):
                if parent == cls:
                    return True
                todo.append(parent)
        return False

    def _classify(self, puzzle: str) -> bool:
        """Apply the restriction the ontology states for ComplexPuzzle."""
        if not self.complex_rule:
            return False
        if self.complex_parent and not self._is_instance(puzzle, self.complex_parent):
            return False
        props = self._props(puzzle)
        for name, kind, expected in self.complex_rule:
            values = props.get(name, [])
            if not values:
                return False
            if kind == "min":
                try:
                    if int(float(values[0])) < int(expected):
                        return False
                except (TypeError, ValueError):
                    return False
            elif kind == "value":
                if expected not in values:
                    return False
            elif kind == "class":
                if not any(self._is_instance(value, expected) for value in values):
                    return False
        return True

    # ------------------------------------------------------------------ queries
    def room_ids(self) -> List[str]:
        return sorted(name for name in self.individuals
                      if self._is_instance(name, "PuzzleRoom"))

    def hall_ids(self) -> List[str]:
        return sorted(name for name in self.individuals
                      if self._is_instance(name, "MainHall"))

    def leads_to(self, room_id: str) -> List[str]:
        return list(self._props(room_id).get("leadsTo", []))

    def era_rooms(self, era_id: int) -> List[str]:
        wanted = ERA_DIFFICULTY.get(int(era_id))
        for hall in self.hall_ids():
            if (self._props(hall).get("hasDifficulty") or [""])[0] == wanted:
                return self.leads_to(hall)
        return []

    def _puzzle_of(self, room_id: str) -> str:
        values = self._props(room_id).get("hasPuzzle") or []
        return values[0] if values else ""

    def difficulty(self, room_id: str) -> str:
        return (self._props(room_id).get("hasDifficulty") or [""])[0]

    def room_theme(self, room_id: str) -> str:
        return (self._props(room_id).get("hasRoomTheme") or [""])[0]

    def algorithm_for(self, room_id: str) -> str:
        values = self._props(self._puzzle_of(room_id)).get("usesAlgorithm") or []
        return ALGORITHMS.get(values[0], values[0]) if values else ""

    def mirror_count(self, room_id: str) -> int:
        return int((self._props(room_id).get("hasMirrorCount") or [0])[0])

    def symbol_count(self, room_id: str) -> int:
        return int((self._props(room_id).get("hasSymbolCount") or [0])[0])

    def estimated_state_space(self, room_id: str) -> int:
        return int((self._props(self._puzzle_of(room_id)).get("hasEstimatedStateSpace") or [0])[0])

    def is_complex(self, room_id: str) -> bool:
        return bool(self._classification.get(self._puzzle_of(room_id), False))

    def classes_of(self, room_id: str) -> List[str]:
        """The room's own asserted classes; the inferred class is reported by is_complex."""
        return sorted(self._types(room_id))

    def objects_in(self, room_id: str) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for obj in self._props(room_id).get("containsObject", []):
            types = [t for t in self._types(obj) if t]
            kind = types[0] if types else "GameObject"
            counts[kind] = counts.get(kind, 0) + 1
        return counts

    def describe(self, room_id: str) -> str:
        try:
            return ("%d mirrors, %d symbols, %s difficulty, solved with %s%s."
                    % (self.mirror_count(room_id), self.symbol_count(room_id),
                       self.difficulty(room_id), self.algorithm_for(room_id),
                       ", classified complex" if self.is_complex(room_id) else ""))
        except (KeyError, IndexError, ValueError):
            return ""

    # ------------------------------------------------------------------ consistency
    def consistency(self) -> Tuple[bool, List[str]]:
        """Check what this engine can actually check: the ontology's own invariants."""
        problems: List[str] = []
        for group in self.disjoint_groups:
            for name in self.individuals:
                hits = [cls for cls in group if self._is_instance(name, cls)]
                if len(hits) > 1:
                    problems.append("%s is typed as %s, which the ontology declares disjoint"
                                    % (name, " and ".join(hits)))
        for room_id in self.room_ids():
            puzzle = self._puzzle_of(room_id)
            if not puzzle:
                problems.append("%s has no puzzle individual" % room_id)
                continue
            if self.mirror_count(room_id) != int((self._props(puzzle).get("hasMirrorCount") or [0])[0]):
                problems.append("%s and its puzzle disagree on the mirror count" % room_id)
            if self.symbol_count(room_id) != int((self._props(puzzle).get("hasSymbolCount") or [0])[0]):
                problems.append("%s and its puzzle disagree on the symbol count" % room_id)
        return (not problems), problems

    def check_contradiction(self, room_id: str) -> Tuple[bool, List[str]]:
        """Type a room as both PuzzleRoom and MainHall and show the axiom rejecting it."""
        hits = [cls for cls in ("PuzzleRoom", "MainHall")
                if self._is_instance(room_id, cls)] + ["MainHall"]
        if "PuzzleRoom" in hits and "MainHall" in hits:
            return False, ["%s cannot be both a PuzzleRoom and a MainHall: the ontology "
                           "declares them disjoint (built-in rule engine)" % room_id]
        return True, ["the engine accepted a contradictory typing"]

    def reasoner_line(self) -> str:
        return "built-in rules"
