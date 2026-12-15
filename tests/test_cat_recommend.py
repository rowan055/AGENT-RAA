import unittest
import wave
from game.room_config import load_all
from agent.airis_agent import AIRISAgent
from puzzle.puzzle_manager import PuzzleManager
from agent.narration import instructions, ROOT, NAMES
from ontology.ontology_manager import OntologyManager


class CatTests(unittest.TestCase):
    def test_rank_replay_and_replan(self):
        agent = AIRISAgent(ontology=OntologyManager(backend="rules"))
        rooms = [cfg for cfg in load_all().values() if cfg.symbols]
        self.assertEqual(len(rooms), 15)
        for cfg in rooms:
            puzzle = PuzzleManager(cfg.to_layout())
            plan, results, reason = agent.recommend(puzzle)
            self.assertEqual(set(results), {"A*", "BFS", "DFS", "Greedy"})
            for result in results.values():
                replay = PuzzleManager(puzzle.layout)
                self.assertTrue(result.found)
                for action in result.actions:
                    self.assertTrue(replay.apply(action).ok)
                self.assertTrue(replay.solved)
                for key in [NAMES[result.algorithm], reason, *instructions(result.actions)]:
                    self.assertTrue((ROOT / (key+".png")).is_file())
                    with wave.open(str(ROOT / (key+".wav"))) as clip:
                        self.assertGreater(clip.getnframes(), 100)
            self.assertEqual(plan.result.cost, results["BFS"].cost)
            other = next(a for a, _ in puzzle.successors(puzzle.state) if a != plan.result.actions[0])
            self.assertTrue(puzzle.apply(other).ok)
            for _ in range(20):
                if puzzle.solved:
                    break
                new, scores, _ = agent.recommend(puzzle)
                self.assertEqual(new.result.cost, scores["BFS"].cost)
                self.assertTrue(puzzle.apply(new.result.actions[0]).ok)
            self.assertTrue(puzzle.solved)
