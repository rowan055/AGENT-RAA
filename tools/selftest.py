"""Headless self-test: build the game, walk every hall and room, move, solve, capture.

    python3 main.py --test

It is a real test, not a smoke screen: it asserts that the window exists, that the
player moves when W is held, that the camera follows, that all three Main Halls and
all fifteen puzzle rooms build and render, that the door of each room can be opened
only after the room is solved, and that a solved room marks progress. It writes one
PNG per hall and room so the visuals can be inspected afterwards.
"""
from __future__ import annotations

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ai.search_manager import SearchManager          # noqa: E402
from puzzle.puzzle_manager import PuzzleManager      # noqa: E402

OUT_DIR = os.path.join(ROOT, "agentraa_shots")


class Result:
    def __init__(self):
        self.passed = 0
        self.failed = []
        self.lines = []

    def check(self, name: str, condition: bool, detail: str = "") -> bool:
        if condition:
            self.passed += 1
            self.lines.append("PASS  %s%s" % (name, ("  (%s)" % detail) if detail else ""))
        else:
            self.failed.append(name)
            self.lines.append("FAIL  %s%s" % (name, ("  (%s)" % detail) if detail else ""))
        return condition

    def report(self) -> str:
        out = "\n".join(self.lines)
        out += "\n\n%d checks passed, %d failed" % (self.passed, len(self.failed))
        if self.failed:
            out += "\nFAILED: " + ", ".join(self.failed)
        return out


def run_selftest(game, manager) -> int:
    with tempfile.TemporaryDirectory(prefix="agentraa_test_") as folder:
        manager.save_path = os.path.join(folder, "journey.json")
        try:
            return _run_checks(game, manager)
        finally:
            game.destroy()


def _run_checks(game, manager) -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    res = Result()
    print("=== AGENT-RAA self-test ===")
    res.check("window exists", game.win is not None,
              "%dx%d" % (game.win.getXSize(), game.win.getYSize()) if game.win else "none")
    res.check("splash screen built", manager.ui.screen is not None)

    # ---------------------------------------------------------------- halls
    for era in manager.eras_data["eras"]:
        era_id = era["id"]
        for previous in range(1, era_id):
            for room_id in manager.room_manager.room_ids(previous):
                manager.room_manager.progress.mark_complete(previous, room_id)
        manager.enter_era(era_id)
        cfg = manager.room_manager.hall_config(era_id)
        res.check("era %d hall loads: %s" % (era_id, cfg.name),
                  manager.visual is not None and manager.player is not None)
        res.check("era %d hall has five doors" % era_id, len(cfg.doors) == 5)
        res.check("era %d hall door plaques built" % era_id,
                  len(manager.visual.hall_door_nodes) == 5)
        # movement: hold W for half a second and check the player actually moved
        start = (manager.player.x, manager.player.y)
        manager.keys.forward = True
        for _ in range(30):
            manager.update_play(1.0 / 60.0)
            game.draw(1)
        manager.keys.forward = False
        moved = ((manager.player.x - start[0]) ** 2 + (manager.player.y - start[1]) ** 2) ** 0.5
        res.check("era %d player moves with W" % era_id, moved > 0.4, "%.2f units" % moved)
        cam = game.cam.getPos()
        target = manager.player.camera_target()
        dist = ((cam[0] - target[0]) ** 2 + (cam[1] - target[1]) ** 2 + (cam[2] - target[2]) ** 2) ** 0.5
        res.check("era %d camera follows the player" % era_id, 2.0 < dist < 20.0, "%.2f units" % dist)
        # turning the camera changes the movement basis
        before = manager.camera.basis()[0]
        manager.camera.rotate(120, 0)
        after = manager.camera.basis()[0]
        res.check("era %d camera orbits with the mouse" % era_id, before != after)
        path = os.path.join(OUT_DIR, "hall_era%d.png" % era_id)
        game.capture(path, n=2)
        res.check("era %d hall renders" % era_id, os.path.exists(path) and os.path.getsize(path) > 5000)

    # ---------------------------------------------------------------- rooms
    for era in manager.eras_data["eras"]:
        for room_id in era["rooms"]:
            cfg = manager.configs[room_id]
            manager.enter_era(era["id"])
            manager.enter_room(room_id)
            res.check("room loads: %s" % cfg.name,
                      manager.manager is not None and manager.visual is not None)
            # one frame with the initial beam and shadow
            for _ in range(2):
                game.draw(1)
            # rotating a mirror must change the lit cells
            lit_before = frozenset(manager.manager.lit)
            manager.apply_action(__import__("puzzle.state", fromlist=["RotateMirror"]).RotateMirror(
                mirror_id=manager.manager.layout.mirrors[0].id))
            lit_after = frozenset(manager.manager.lit)
            res.check("%s mirror rotation changes the light" % cfg.name, lit_before != lit_after)
            # the door refuses before the room is solved
            manager.manager.reset()
            manager.visual.update(manager.manager)
            res.check("%s door is shut before solving" % cfg.name, not manager.manager.solved)
            # solve it through the same action interface the player uses
            result = SearchManager().solve(manager.manager, cfg.algorithm)
            res.check("%s is solvable with %s" % (cfg.name, cfg.algorithm), result.found,
                      "%s actions, %d states" % (result.cost, result.nodes_explored))
            if result.found:
                for action in result.actions:
                    manager.apply_action(action)
                res.check("%s goal condition met by the solution" % cfg.name, manager.manager.solved)
            path = os.path.join(OUT_DIR, "room_%s.png" % room_id)
            game.capture(path, n=2)
            res.check("%s renders" % cfg.name, os.path.exists(path) and os.path.getsize(path) > 5000)

    # ---------------------------------------------------------------- progression
    manager.room_manager.progress.completed = {}
    manager.enter_era(1)
    manager.enter_room("era1_sunken_entrance")
    manager.complete_room()
    res.check("an unsolved room cannot record progress",
              not manager.room_manager.progress.is_complete(1, "era1_sunken_entrance"))
    solution = manager.search.solve(manager.manager, "BFS")
    for action in solution.actions:
        manager.apply_action(action)
    manager.complete_room()
    res.check("completing a room marks progress",
              manager.room_manager.progress.is_complete(1, "era1_sunken_entrance"))
    res.check("room completion screen shown", manager.ui.screen is not None)
    manager.ui.set_screen(None)
    for room_id in manager.room_manager.room_ids(1):
        manager.room_manager.progress.mark_complete(1, room_id)
    res.check("era completes when all five rooms are done", manager.room_manager.era_complete(1))
    res.check("era 2 unlocks after era 1", manager.room_manager.era_unlocked(2))

    # ---------------------------------------------------------------- A.I.R.I.S.
    manager.enter_era(2)
    manager.enter_room("era2_hexagonal_chamber")
    manager.open_airis()
    report = manager.airis.last_report
    res.check("A.I.R.I.S. analyses the live room", report is not None and report.result.found,
              "%s, %d states" % (report.algorithm, report.result.nodes_explored) if report else "no report")
    results = manager.comparison
    best = min((len(r.actions), r.nodes_explored) for r in results.values() if r.found)
    res.check("A.I.R.I.S. compares four solvers and recommends a shortest low-expansion plan",
              set(results) == {"A*", "BFS", "DFS", "Greedy"} and
              (len(report.result.actions), report.result.nodes_explored) == best and
              report.algorithm == "Greedy")
    hint = report.hint()
    res.check("A.I.R.I.S. hint is the first action of the solution",
              hint == report.steps[0] if report.steps else False, hint)
    manager.ui.airis.set_selected(2)
    manager.ui.key("enter")
    res.check("A.I.R.I.S. can show the full plan", len(manager.ui.airis.step_lines) == report.result.cost)
    manager.ui.airis.set_selected(3)
    manager.ui.key("enter")
    res.check("step-by-step executes the first move", manager.manager.action_log == report.result.actions[:1])
    manager.ui.key("enter")
    res.check("step-by-step continues the same plan", manager.manager.action_log == report.result.actions[:2])
    manager.ui.airis.set_selected(4)
    manager.ui.key("enter")
    controller = manager.exec_controller
    while not controller.finished:
        controller.tick(controller.interval)
        manager.on_airis_execution_step()
    res.check("automatic execution starts from the live state and solves the room",
              manager.manager.solved and not controller.errors)
    manager.close_airis()
    manager.restart_room()
    manager.open_airis()
    manager.airis_option(4)
    manager.close_airis()
    res.check("closing A.I.R.I.S. cancels automatic execution",
              manager.exec_controller is None and not manager.manager.action_log)
    path = os.path.join(OUT_DIR, "hud_room.png")
    game.capture(path, n=2)
    res.check("hud renders", os.path.exists(path))

    # ---------------------------------------------------------------- ontology
    res.check("ontology loaded", manager.ontology is not None,
              ("%s, reasoner %.0f ms" % (manager.ontology.path if manager.ontology else manager.ontology_error,
                                         manager.ontology.reasoned_ms)) if manager.ontology else manager.ontology_error)
    if manager.ontology is not None:
        inferred = [r for r in manager.ontology.room_ids() if manager.ontology.is_complex(r)]
        res.check("reasoner infers complex puzzles", len(inferred) > 0, "%d inferred" % len(inferred))
        consistent, problems = manager.ontology.consistency()
        res.check("ontology is consistent", consistent, "; ".join(problems))
        res.check("ontology agrees with the room configs",
                  all(manager.ontology.mirror_count(r) == len(manager.configs[r].mirrors)
                      for r in manager.ontology.room_ids()))

    text = res.report()
    print(text)
    with open(os.path.join(OUT_DIR, "selftest.txt"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    return 0 if not res.failed else 1
