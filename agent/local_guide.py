"""Offline, constrained room commentary. The model never changes the puzzle."""
from pathlib import Path
import json
import sys
import subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1] / 'local_ai'


def snapshot(ontology, layout, plan):
    room = layout.room_id
    facts = {"mirrors": ontology.mirror_count(room), "symbols": ontology.symbol_count(room),
             "complex": ontology.is_complex(room), "difficulty": ontology.difficulty(room),
             "default": ontology.algorithm_for(room), "solver": plan.algorithm,
             "next": plan.result.actions[0].label() if plan.result.actions else "done"}
    return facts


def choices(facts):
    result = {}
    if facts["complex"]:
        result["complex"] = "complex"
    if facts["symbols"] in (2, 3, 4):
        result["symbols"] = "goal%d" % facts["symbols"]
    if facts["mirrors"] in (1, 2, 3, 4):
        result["mirrors"] = "glass%d" % facts["mirrors"]
    if facts["default"] in ("BFS", "A*"):
        result["default"] = "default_bfs" if facts["default"] == "BFS" else "default_astar"
    return result or {"glow":"plain"}


class LocalGuide:
    def __init__(self):
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="owl-guide")
        self.model = None
        self.future = None
        self.error = ""

    def ask(self, facts):
        self.cancel()
        self.future = self.worker.submit(self.isolated, facts)

    @staticmethod
    def isolated(facts):
        # Keep the game's native graphics DLLs separate from the inference backend.
        proc = subprocess.run([sys.executable, "-s", str(Path(__file__).resolve())],
                              input=json.dumps(facts), text=True, encoding="utf-8",
                              capture_output=True, timeout=25, check=True,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        key = json.loads(proc.stdout)[0]
        if key not in choices(facts).values():
            raise ValueError("Unknown guide cue")
        return (key,)

    def cancel(self):
        if self.future:
            self.future.cancel()
        self.future = None

    def poll(self):
        if self.future is None or not self.future.done():
            return None
        future, self.future = self.future, None
        try:
            result = future.result()
            self.error = ""
            return result
        except Exception as exc:
            self.error = str(exc)
            return ()

    def infer(self, facts):
        if not (ROOT / "qwen.gguf").is_file():
            raise FileNotFoundError("Qwen model missing")
        if str(ROOT / "runtime") not in sys.path:
            sys.path.append(str(ROOT / "runtime"))
        from llama_cpp import Llama, LlamaGrammar
        if self.model is None:
            self.model = Llama(model_path=str(ROOT / "qwen.gguf"), n_ctx=768,
                               n_threads=3, n_batch=128, n_gpu_layers=0, verbose=False)
        allowed = choices(facts)
        prompt = ("The following guide names the object affected by each action. "
                  "Available objects: mirrors and symbols.\nCurrent room data: "
                  + json.dumps(facts) + "\n"
                  "Action: Rotate mirror M2 clockwise. Object: mirrors\n"
                  "Action: Activate symbol S1. Object: symbols\n"
                  "Action: Rotate mirror M4 clockwise. Object: mirrors\n"
                  "Action: Activate symbol S3. Object: symbols\n"
                  "Action: " + facts["next"] + ". Object:")
        topics = [k for k in allowed if k in ("mirrors", "symbols")] or list(allowed)
        grammar = LlamaGrammar.from_string("root ::= " + " | ".join(json.dumps(" "+k) for k in topics),
                                           verbose=False)
        answer = self.model(prompt, grammar=grammar, max_tokens=8, temperature=0)
        topic = answer["choices"][0]["text"].strip()
        return (allowed[topic],)

if __name__ == "__main__":
    print(json.dumps(LocalGuide().infer(json.load(sys.stdin))))
