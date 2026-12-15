"""Build Egyptian Arabic directions from the actual solver actions."""
from collections import deque
from pathlib import Path
from itertools import groupby
import wave

from panda3d.core import Filename
from puzzle.state import RotateMirror, ActivateSymbol

ROOT = Path(__file__).resolve().parents[1] / "assets" / "arabic"
NAMES = {"BFS": "bfs", "A*": "astar", "Greedy": "greedy", "DFS": "dfs"}


def instructions(actions):
    for move, group in groupby(actions):
        n = len(list(group))
        if isinstance(move, RotateMirror):
            while n:
                steps = min(3, n)
                yield "mirror_%s_%s" % (move.mirror_id[1:], steps)
                n -= steps
        elif isinstance(move, ActivateSymbol):
            yield "symbol_" + move.symbol_id[1:]
        else:
            for _ in range(n):
                yield "slide_%s" % move.direction


class Narrator:
    def __init__(self, base, audio, hud):
        self.base, self.audio, self.hud = base, audio, hud
        self.queue = deque()
        self.sound = None
        self.pending = 0

    def stop(self):
        self.queue.clear()
        if self.sound is not None:
            self.sound.stop()
        self.sound = None
        self.pending = 0

    def say(self, *keys):
        self.stop()
        self.queue.extend(keys)
        self.tick(0)

    def tick(self, dt):
        self.pending -= dt
        if not self.queue or self.pending > 0:
            return
        if self.sound is not None and self.sound.status() == self.sound.PLAYING:
            return
        key = self.queue.popleft()
        path = ROOT / (key + ".wav")
        if not path.exists():
            return
        self.hud.set_caption(ROOT / (key + ".png"))
        if self.audio.state.mixer:
            self.sound = self.base.loader.loadSfx(Filename.fromOsSpecific(str(path)).getFullpath())
            if self.sound:
                self.sound.setVolume(0.79 * self.audio.master * self.audio.volumes["sfx"])
                self.sound.play()
        with wave.open(str(path)) as clip:
            self.pending = clip.getnframes() / clip.getframerate() + .12
