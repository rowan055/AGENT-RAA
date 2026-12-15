"""PlayerController: input to movement, and the current interaction target.

It does not know what a puzzle is. It knows that some objects are interactive, and
that pressing interact should act on the nearest one in front of the character
(README 6.4). Movement is camera-relative, the character turns to face its
movement, and collision is resolved against the room's grid so a pillar or a wall
is never walked through.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from puzzle.state import STEP_HEIGHT

TILE = 2.0
WALK_SPEED = 3.4
RUN_SPEED = 6.2
BODY_RADIUS = 0.55
INTERACT_RANGE = 3.25
INTERACT_CONE_DEGREES = 85.0


@dataclass
class InputState:
    forward: bool = False
    backward: bool = False
    left: bool = False
    right: bool = False
    run: bool = False

    def any_move(self) -> bool:
        return self.forward or self.backward or self.left or self.right


class PlayerController:
    def __init__(self, config, spawn_cell: Optional[Tuple[int, int]] = None, facing: float = 0.0):
        self.config = config
        self.x, self.y = self.cell_centre(spawn_cell or config.spawn)
        self.z = self.floor_z(self.to_cell(self.x, self.y))
        self.facing = facing
        self.moving = False
        self.running = False
        self.blocked = False

    # ------------------------------------------------------------------ geometry
    def cell_centre(self, cell: Tuple[int, int]) -> Tuple[float, float]:
        return ((cell[0] - (self.config.width - 1) / 2.0) * TILE,
                (cell[1] - (self.config.height - 1) / 2.0) * TILE)

    def to_cell(self, x: float, y: float) -> Tuple[int, int]:
        return (int(round(x / TILE + (self.config.width - 1) / 2.0)),
                int(round(y / TILE + (self.config.height - 1) / 2.0)))

    @property
    def cell(self) -> Tuple[int, int]:
        return self.to_cell(self.x, self.y)

    # ------------------------------------------------------------------ height
    def level_at(self, cell: Tuple[int, int]) -> int:
        heights = getattr(self.config, "heights", None) or {}
        return heights.get(cell, 0)

    def floor_z(self, cell: Tuple[int, int]) -> float:
        return self.level_at(cell) * STEP_HEIGHT

    def snap_z(self) -> None:
        """Put the character on the floor of the cell it stands on (after a jump)."""
        self.z = self.floor_z(self.cell)

    def is_blocked(self, x: float, y: float) -> bool:
        """True when a body of BODY_RADIUS at (x, y) overlaps solid geometry."""
        for ox, oy in ((0, 0), (BODY_RADIUS, 0), (-BODY_RADIUS, 0),
                       (0, BODY_RADIUS), (0, -BODY_RADIUS)):
            cell = self.to_cell(x + ox, y + oy)
            if not self.config.is_floor(cell):
                return True
            if cell in self.config.obstacles:
                return True
        return False

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, keys: InputState,
               forward: Tuple[float, float], right: Tuple[float, float],
               extra_blockers: Sequence[Tuple[int, int]] = ()) -> None:
        dx = dy = 0.0
        if keys.forward:
            dx += forward[0]
            dy += forward[1]
        if keys.backward:
            dx -= forward[0]
            dy -= forward[1]
        if keys.right:
            dx += right[0]
            dy += right[1]
        if keys.left:
            dx -= right[0]
            dy -= right[1]
        self.blocked = False
        self.moving = (dx != 0.0 or dy != 0.0)
        self.running = bool(keys.run and self.moving)
        if not self.moving:
            self.blocked = False
            return
        length = math.hypot(dx, dy)
        dx, dy = dx / length, dy / length
        speed = RUN_SPEED if self.running else WALK_SPEED
        step = speed * dt
        blocked_cells = set(extra_blockers)
        new_x = self.x + dx * step
        new_y = self.y + dy * step
        # move each axis separately so a wall stops sliding rather than walking
        if not self.is_blocked(new_x, self.y) and self.to_cell(new_x, self.y) not in blocked_cells:
            self.x = new_x
        else:
            self.blocked = True
        if not self.is_blocked(self.x, new_y) and self.to_cell(self.x, new_y) not in blocked_cells:
            self.y = new_y
        else:
            self.blocked = True
        self.facing = math.degrees(math.atan2(dx, dy))

    def settle_height(self, dt: float) -> None:
        """Walk the character up or down a stair: the height eases, it never snaps."""
        want = self.floor_z(self.cell)
        if abs(want - self.z) < 0.005:
            self.z = want
            return
        self.z += (want - self.z) * min(1.0, dt * 9.0)

    # ------------------------------------------------------------------ interaction
    def find_target(self, interactables: List[Dict[str, object]],
                    blockers: Sequence[Tuple[int, int]] = ()) -> Optional[Dict[str, object]]:
        """Nearest interactive object within range and inside the facing cone."""
        facing_rad = math.radians(self.facing)
        fx, fy = math.sin(facing_rad), math.cos(facing_rad)
        best = None
        best_score = None
        for item in interactables:
            cell = item.get("cell")
            if cell is None:
                continue
            wx, wy = self.cell_centre(cell)
            dx, dy = wx - self.x, wy - self.y
            dist = math.hypot(dx, dy)
            if dist > INTERACT_RANGE:
                continue
            if dist > 0.001:
                cosang = (dx * fx + dy * fy) / dist
                if dist > 2.1 and cosang < math.cos(math.radians(INTERACT_CONE_DEGREES)):
                    continue
            else:
                cosang = 1.0
            score = dist - cosang * 0.5
            if best_score is None or score < best_score:
                best_score = score
                best = item
        return best

    def position(self) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z)

    def camera_target(self, height: float = 1.45) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z + height)
