"""Build ontology/agent_raa.owl from the room configs (README section 11).

The ontology is the declarative description of the game's content: which eras, halls
and rooms exist, what each room contains, which puzzle it holds, which algorithm that
puzzle uses, and how hard it is. It is generated from configs/ so it can never drift
from the rooms the game actually loads, and it is written as a standard OWL 2 DL
document that Protégé opens directly.

    python3 tools/build_ontology.py

The interesting axiom is ComplexPuzzle: a puzzle is *inferred* to be complex when it
has at least four mirrors, at least three symbols and A* assigned. Nothing asserts
that class membership; the reasoner derives it, and removing one fact removes the
inference.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from owlready2 import (AllDisjoint, ConstrainedDatatype, DataProperty, ObjectProperty,
                       Thing, get_ontology, sync_reasoner_hermit)

from game.room_config import load_all, load_eras

IRI = "http://agent-raa.local/ontology.owl"
OUT = os.path.join(ROOT, "ontology", "agent_raa.owl")

COMPLEX_MIRRORS = 4
COMPLEX_SYMBOLS = 3


def estimated_state_space(cfg) -> int:
    """Declared estimate, not a measurement: orientations x platform slots x symbols."""
    mirrors = len(cfg.mirrors)
    rotatable = sum(1 for m in cfg.mirrors if m.rotatable)
    free_slots = max(1, len([c for c in cfg.floor_cells()
                             if c not in cfg.obstacles
                             and c not in {m.cell for m in cfg.mirrors}
                             and c not in {s.cell for s in cfg.symbols}]))
    movable = sum(1 for o in cfg.objects if o.movable)
    return int((4 ** rotatable) * (free_slots ** movable) * (2 ** len(cfg.symbols)))


def build() -> str:
    configs = load_all()
    eras = load_eras()["eras"]
    onto = get_ontology(IRI)

    with onto:
        # ---------------------------------------------------------- classes
        class Game(Thing):
            pass

        class Level(Thing):
            pass

        class Beginner(Level):
            pass

        class Intermediate(Level):
            pass

        class Advanced(Level):
            pass

        class Room(Thing):
            pass

        class PuzzleRoom(Room):
            pass

        class MainHall(Room):
            pass

        class SecretRoom(Room):
            pass

        class Puzzle(Thing):
            pass

        class LightPuzzle(Puzzle):
            pass

        class ShadowPathPuzzle(Puzzle):
            pass

        class ComplexPuzzle(Puzzle):
            pass

        class GameObject(Thing):
            pass

        class Mirror(GameObject):
            pass

        class LightSource(GameObject):
            pass

        class Pillar(GameObject):
            pass

        class Symbol(GameObject):
            pass

        class ExitDoor(GameObject):
            pass

        class SearchAlgorithm(Thing):
            pass

        class BFS(SearchAlgorithm):
            pass

        class AStar(SearchAlgorithm):
            pass

        class Greedy(SearchAlgorithm):
            pass

        class DFS(SearchAlgorithm):
            pass

        class Agent(Thing):
            pass

        class AIRIS(Agent):
            pass

        # ---------------------------------------------------------- properties
        class hasRoom(ObjectProperty):
            domain = [Game, Room]
            range = [Room]

        class containsObject(ObjectProperty):
            domain = [Room]
            range = [GameObject]

        class hasPuzzle(ObjectProperty):
            domain = [Room]
            range = [Puzzle]

        class usesAlgorithm(ObjectProperty):
            domain = [Puzzle]
            range = [SearchAlgorithm]

        class hasSymbol(ObjectProperty):
            domain = [Puzzle]
            range = [Symbol]

        class assistedBy(ObjectProperty):
            domain = [Game, Puzzle]
            range = [Agent]

        class leadsTo(ObjectProperty):
            domain = [Room]
            range = [Room]

        class hasExit(ObjectProperty):
            domain = [Room]
            range = [ExitDoor]

        class hasDifficulty(DataProperty):
            domain = [Level, Room]
            range = [str]

        class hasMirrorCount(DataProperty):
            domain = [Puzzle, Room]
            range = [int]

        class hasSymbolCount(DataProperty):
            domain = [Puzzle, Room]
            range = [int]

        class hasEstimatedStateSpace(DataProperty):
            domain = [Puzzle]
            range = [int]

        class hasRoomTheme(DataProperty):
            domain = [Room]
            range = [str]

        class isUnlocked(DataProperty):
            domain = [Room, Level]
            range = [bool]

        # ---------------------------------------------------------- axioms
        # A room is one or the other, never both: a constraint a reasoner can check.
        AllDisjoint([PuzzleRoom, MainHall, SecretRoom])
        # ComplexPuzzle is defined, not asserted (README 11.4).
        ComplexPuzzle.equivalent_to.append(
            Puzzle
            & hasMirrorCount.some(ConstrainedDatatype(int, min_inclusive=COMPLEX_MIRRORS))
            & hasSymbolCount.some(ConstrainedDatatype(int, min_inclusive=COMPLEX_SYMBOLS))
            & usesAlgorithm.some(AStar)
        )

        # ---------------------------------------------------------- individuals
        game = Game("AgentRAA")
        airis = AIRIS("AIRIS_agent")
        bfs_i = BFS("alg_BFS")
        astar_i = AStar("alg_AStar")
        dfs_i = DFS("alg_DFS")
        Greedy("alg_Greedy")
        game.assistedBy.append(airis)

        level_class = {1: Beginner, 2: Intermediate, 3: Advanced}
        for era in eras:
            era_level = level_class[era["id"]]("Era%d_Level" % era["id"])
            era_level.hasDifficulty = [era["difficulty_label"]]
            era_level.isUnlocked = [era["id"] == 1]

        for hall_id, cfg in sorted(configs.items()):
            if cfg.kind != "hall":
                continue
            hall = MainHall(hall_id)
            hall.hasRoomTheme = [cfg.theme]
            hall.hasDifficulty = ["beginner" if cfg.era == 1 else "intermediate" if cfg.era == 2 else "advanced"]
            hall.isUnlocked = [cfg.era == 1]
            game.hasRoom.append(hall)
            for door in cfg.doors:
                room_cfg = configs[door.room_id]
                room = PuzzleRoom(room_cfg.room_id)
                room.hasRoomTheme = [room_cfg.theme]
                room.hasDifficulty = ["beginner" if room_cfg.era == 1 else
                                      "intermediate" if room_cfg.era == 2 else "advanced"]
                room.isUnlocked = [room_cfg.era == 1]
                room.hasMirrorCount = [len(room_cfg.mirrors)]
                room.hasSymbolCount = [len(room_cfg.symbols)]
                hall.hasRoom.append(room)
                hall.leadsTo.append(room)

                puzzle = Puzzle("%s_puzzle" % room_cfg.room_id)
                puzzle.is_a.append(LightPuzzle)
                puzzle.is_a.append(ShadowPathPuzzle)
                puzzle.hasMirrorCount = [len(room_cfg.mirrors)]
                puzzle.hasSymbolCount = [len(room_cfg.symbols)]
                puzzle.hasEstimatedStateSpace = [estimated_state_space(room_cfg)]
                puzzle.usesAlgorithm.append(bfs_i if room_cfg.algorithm == "BFS" else astar_i)
                puzzle.assistedBy.append(airis)
                room.hasPuzzle.append(puzzle)

                door_obj = ExitDoor("%s_exit" % room_cfg.room_id)
                room.containsObject.append(door_obj)
                room.hasExit.append(door_obj)
                room.containsObject.append(LightSource("%s_light" % room_cfg.room_id))
                for spec in room_cfg.mirrors:
                    room.containsObject.append(Mirror("%s_%s" % (room_cfg.room_id, spec.id)))
                for cell in sorted(room_cfg.obstacles):
                    room.containsObject.append(Pillar("%s_pillar_%d_%d" % (room_cfg.room_id, cell[0], cell[1])))
                for spec in room_cfg.symbols:
                    symbol = Symbol("%s_%s" % (room_cfg.room_id, spec.id))
                    room.containsObject.append(symbol)
                    puzzle.hasSymbol.append(symbol)

    onto.save(file=OUT, format="rdfxml")
    return OUT


def main(argv):
    path = build()
    size = os.path.getsize(path)
    print("wrote %s (%d bytes)" % (path, size))
    # Load it back and let HermiT classify it, so a broken ontology fails here.
    onto = get_ontology("file://%s" % path).load()
    with onto:
        sync_reasoner_hermit([onto], infer_property_values=True, debug=0)
    complex_rooms = sorted(i.name for i in onto.ComplexPuzzle.instances())
    print("inferred ComplexPuzzle individuals: %d" % len(complex_rooms))
    for name in complex_rooms:
        print("   ", name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
