"""Design and verification helper: print each room, solve it, replay the solution.

Usage:
    python3 tools/check_rooms.py            # every room
    python3 tools/check_rooms.py era1_sunken_entrance
    python3 tools/check_rooms.py --map        # also print the ASCII snapshots

This is the tool used while authoring the fifteen rooms. It reports only measured
numbers: solution cost, nodes explored and elapsed time from real runs.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ai.search_manager import SearchManager                      # noqa: E402
from game.room_config import load_all                            # noqa: E402
from puzzle.puzzle_manager import PuzzleManager                  # noqa: E402
from puzzle.state import MIRROR_FACE_LABELS                      # noqa: E402


def ascii_room(manager: PuzzleManager) -> str:
    layout = manager.layout
    state = manager.state
    mirrors = {spec.cell: dict(state.mirrors)[spec.id] for spec in layout.mirrors}
    symbols = {spec.cell: spec.id for spec in layout.symbols}
    objects = {cell: oid for oid, cell in state.object_cells().items()}
    active = state.active_symbols()
    shadow = set(state.shadow)
    rows = []
    for y in range(layout.height - 1, -1, -1):
        line = []
        for x in range(layout.width):
            cell = (x, y)
            if cell in layout.walls:
                ch = "#"
            elif cell == layout.light_cell:
                ch = "L"
            elif cell == layout.exit_cell:
                ch = "D"
            elif cell == layout.shadow_origin:
                ch = "S"
            elif cell in mirrors:
                ch = MIRROR_FACE_LABELS[mirrors[cell]]
            elif cell in symbols:
                ch = symbols[cell][-1] if symbols[cell] in active else symbols[cell][-1].lower()
            elif cell in objects:
                ch = "o"
            elif cell in layout.obstacles:
                ch = "x"
            elif cell in manager.lit:
                ch = "*"
            elif cell in shadow:
                ch = "."
            else:
                ch = " "
            line.append(ch)
        rows.append("".join(line))
    header = "    " + "".join(str(x % 10) for x in range(layout.width))
    return header + "\n" + "\n".join("%3d %s" % (y, r) for y, r in zip(range(layout.height - 1, -1, -1), rows))


def check(config, verbose: bool) -> bool:
    layout = config.to_layout()
    manager = PuzzleManager(layout)
    ok = True
    print("=" * 78)
    print("%s  [era %d, %s]" % (config.name, config.era, config.algorithm))
    print("  objective: %s" % (config.objective,))
    if verbose:
        print(ascii_room(manager))
    status = manager.status()
    print("  initial: symbols %d/%d, path connected %s, solved %s"
          % (status["symbols_active"], status["symbols_required"],
             status["path_connected"], status["solved"]))
    if status["solved"]:
        print("  !! room is already solved in its initial state")
        ok = False

    sm = SearchManager()
    caps = {config.algorithm: 60000, "BFS" if config.algorithm != "BFS" else "A*": 25000}
    for algorithm in (config.algorithm, "BFS" if config.algorithm != "BFS" else "A*"):
        result = sm.solve(manager, algorithm, max_nodes=caps[algorithm])
        print("  %-3s found=%-5s cost=%-4s nodes=%-7d time=%7.1f ms  %s"
              % (result.algorithm, result.found, result.cost, result.nodes_explored,
                 result.elapsed_ms, result.message))
        if not result.found:
            ok = False
            continue
        replay = PuzzleManager(layout)
        for i, action in enumerate(result.actions, 1):
            res = replay.apply(action)
            if not res.ok:
                print("    !! replay failed at step %d: %s -> %s" % (i, action.label(), res.reason))
                ok = False
                break
        if not replay.solved:
            print("    !! replay did not reach the goal")
            ok = False
        else:
            print("    replay ok: %s" % " -> ".join(a.label() for a in result.actions))
    if verbose:
        print("  solved snapshot:")
        print(ascii_room(manager))
    return ok


def main(argv):
    verbose = "--map" in argv
    wanted = [a for a in argv if not a.startswith("-")]
    configs = load_all()
    failures = 0
    for room_id in sorted(configs):
        cfg = configs[room_id]
        if cfg.kind != "room":
            continue
        if wanted and room_id not in wanted:
            continue
        if not check(cfg, verbose):
            failures += 1
    print("=" * 78)
    print("%d room(s) failed" % failures if failures else "all rooms solve and replay cleanly")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
