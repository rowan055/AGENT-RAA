"""Orbit camera behind the player (README 6.2).

The camera owns only geometry and distance: it orbits a target point above the
character, clamps its pitch, zooms between a near and a far limit, smooths its
motion, and keeps itself out of the architecture. When the straight-behind position
is blocked it climbs: it tries steeper pitch angles first (so the view rises over a
wall or a pillar instead of jamming into it) and only then shortens its distance.
A small shoulder offset keeps the character off the exact centre line, so the room
in front of the player stays readable.
"""
from __future__ import annotations

import math
from typing import Callable, Optional, Tuple

TILE = 2.0
SHOULDER = 0.55


def _clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


class CameraController:
    MIN_PITCH = -10.0
    MAX_PITCH = 72.0
    MIN_DISTANCE = 5.0
    MAX_DISTANCE = 18.0
    MIN_HEIGHT = 0.6
    BLOCK_HEIGHT = 13.0

    def __init__(self, target_height: float = 1.55, distance: float = 8.4,
                 mouse_sensitivity: float = 1.0, camera_sensitivity: float = 1.0):
        self.yaw = 0.0
        self.pitch = 20.0
        self.distance = distance
        self.base_distance = distance
        self.target_height = target_height
        self.mouse_sensitivity = mouse_sensitivity
        self.camera_sensitivity = camera_sensitivity
        self._pos = None
        self._look = None

    # ------------------------------------------------------------------ input
    def rotate(self, dx: float, dy: float) -> None:
        self.yaw = (self.yaw - dx * 0.22 * self.mouse_sensitivity * self.camera_sensitivity) % 360.0
        self.pitch = _clamp(self.pitch + dy * 0.18 * self.mouse_sensitivity * self.camera_sensitivity,
                            self.MIN_PITCH, self.MAX_PITCH)

    def zoom(self, wheel_steps: float) -> None:
        self.distance = _clamp(self.distance + wheel_steps * 0.9 * self.camera_sensitivity,
                               self.MIN_DISTANCE, self.MAX_DISTANCE)

    def set_base_distance(self, value: float) -> None:
        self.base_distance = _clamp(value, self.MIN_DISTANCE, self.MAX_DISTANCE)
        self.distance = self.base_distance

    def look_from(self, yaw: float, pitch: float = 20.0) -> None:
        """Point the camera so it looks along ``yaw`` from behind the player."""
        self.yaw = yaw % 360.0
        self.pitch = _clamp(pitch, self.MIN_PITCH, self.MAX_PITCH)

    # ------------------------------------------------------------------ maths
    def basis(self) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        rad = math.radians(self.yaw)
        return (math.sin(rad), math.cos(rad)), (math.cos(rad), -math.sin(rad))

    def _offset_target(self, target, shoulder: float = SHOULDER):
        right = self.basis()[1]
        return (target[0] + right[0] * shoulder, target[1] + right[1] * shoulder, target[2])

    def position_for(self, target, distance: float, pitch: float):
        t = self._offset_target(target)
        rad_y = math.radians(self.yaw)
        rad_p = math.radians(pitch)
        horizontal = math.cos(rad_p) * distance
        return (t[0] - math.sin(rad_y) * horizontal,
                t[1] - math.cos(rad_y) * horizontal,
                t[2] + math.sin(rad_p) * distance)

    def look_target(self, target, distance):
        x, y, z = self._offset_target(target)
        forward, _ = self.basis()
        lead = distance * .155
        return x + forward[0] * lead, y + forward[1] * lead, z + .31

    def _clear(self, target, distance: float, pitch: float,
               is_blocked: Callable[[float, float], bool], yaw: Optional[float] = None) -> bool:
        saved = self.yaw
        if yaw is not None:
            self.yaw = yaw % 360.0
        try:
            steps = max(8, int(distance / (TILE * 0.2)))
            for i in range(1, steps + 1):
                pos = self.position_for(target, distance * i / float(steps), pitch)
                if pos[2] < self.MIN_HEIGHT:
                    return False
                # above the wall tops the camera looks down into the room, so a
                # wall cell under it is not an obstruction
                if pos[2] < self.BLOCK_HEIGHT and is_blocked(pos[0], pos[1]):
                    return False
            return True
        finally:
            self.yaw = saved

    def choose_entry_yaw(self, target, is_blocked, prefer: Optional[float] = None,
                         pitch: float = 20.0) -> float:
        """Pick the orbit angle that gives a clear, room-facing view on entry."""
        base = (prefer if prefer is not None else self.yaw) % 360.0
        offsets = [0]
        for step in range(15, 181, 15):
            offsets.extend([step, -step])
        distances = [self.base_distance, self.base_distance * 0.85, self.base_distance * 0.7]
        for distance in distances:
            for offset in offsets:
                yaw = (base + offset) % 360.0
                for extra_pitch in (0.0, 8.0, 16.0):
                    if self._clear(target, distance, min(self.MAX_PITCH, pitch + extra_pitch),
                                   is_blocked, yaw=yaw):
                        return yaw
        return base

    def resolve(self, target, is_blocked: Callable[[float, float], bool]):
        """Pick (distance, pitch) that keeps the camera out of the geometry.

        Steeper angles are tried first: rising over a wall keeps the room in frame,
        where pulling closer would only bury the camera in the masonry.
        """
        pitches = [self.pitch]
        p = self.pitch
        while p < min(self.MAX_PITCH, self.pitch + 36.0):
            p = min(self.MAX_PITCH, p + 9.0)
            pitches.append(p)
        distances = [self.distance, self.distance * 0.8, self.distance * 0.62]
        for pitch in pitches:
            for distance in distances:
                if distance < self.MIN_DISTANCE * 0.55:
                    continue
                if self._clear(target, distance, pitch, is_blocked):
                    return distance, pitch
        # Nothing clean: sit as high as allowed, at the shortest safe distance.
        return max(self.MIN_DISTANCE * 0.55, self.distance * 0.5), self.MAX_PITCH

    # ------------------------------------------------------------------ frame
    def fit_distance(self, room_extent: float) -> None:
        """Keep the orbit inside the room: small rooms get a closer camera."""
        self.set_base_distance(min(7.6, max(self.MIN_DISTANCE, room_extent * 0.40)))

    def update(self, dt: float, target: Tuple[float, float, float],
               apply: Callable[[Tuple[float, float, float], Tuple[float, float, float]], None],
               is_blocked: Optional[Callable[[float, float], bool]] = None) -> None:
        if is_blocked is not None:
            distance, pitch = self.resolve(target, is_blocked)
        else:
            distance, pitch = self.distance, self.pitch
        desired = self.position_for(target, distance, pitch)
        look = self.look_target(target, distance)
        if self._pos is None:
            self._pos = desired
            self._look = look
        else:
            smooth = min(1.0, dt * 9.0)
            self._pos = tuple(p + (d - p) * smooth for p, d in zip(self._pos, desired))
            self._look = tuple(l + (d - l) * min(1.0, dt * 12.0) for l, d in zip(self._look, look))
        apply(self._pos, self._look)

    def snap(self) -> None:
        self._pos = None
        self._look = None
