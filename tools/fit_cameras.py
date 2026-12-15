"""Fits each room's entry camera so the eye never leaves the room.

    python3 tools/fit_cameras.py            # fit and write every room's camera block
    python3 tools/fit_cameras.py --dry      # report only

The rule the camera has to obey: the eye sits inside the room's own floor, at least
one cell in from any wall, pitched 25-30 degrees, and close enough that the far
wall's inner face is inside the frame. A camera that can stand outside the room
shows the outside of the wall and the void behind it, which is what the first pass
of frames did.

The eye is computed exactly the way the game computes it (CameraController), and the
far wall is found by walking the grid from the eye along the view direction, so the
fit is the same geometry the game will use at runtime.
"""
from __future__ import annotations

import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game.room_config import load_all                                    # noqa: E402
from render.level_geometry import TILE, WALL_HEIGHT, world_to_cell        # noqa: E402

FOV = 60.0
ASPECT = 16.0 / 9.0
SHOULDER = 0.55
TARGET_HEIGHT = 1.45
PITCHES = (26.0, 28.0, 30.0)
YAWS = (0.0, 90.0, 180.0, 270.0)


def eye_for(cfg, distance, pitch, yaw):
    """Where CameraController puts the eye for a player standing on the spawn cell."""
    cx = (cfg.spawn[0] - (cfg.width - 1) / 2.0) * TILE
    cy = (cfg.spawn[1] - (cfg.height - 1) / 2.0) * TILE
    cz = cfg.level(cfg.spawn) * 0.85 + TARGET_HEIGHT
    rad_y, rad_p = math.radians(yaw), math.radians(pitch)
    right = (math.cos(rad_y), -math.sin(rad_y))
    tx, ty = cx + right[0] * SHOULDER, cy + right[1] * SHOULDER
    horizontal = math.cos(rad_p) * distance
    return (tx - math.sin(rad_y) * horizontal,
            ty - math.cos(rad_y) * horizontal,
            cz + math.sin(rad_p) * distance), (tx, ty, cz + 0.25)


def inside_with_margin(cfg, x, y):
    cell = cell_of(cfg, x, y)
    if not on_grid(cfg, cell):
        return False, 0
    if not cfg.is_floor(cell) or cell in cfg.obstacles:
        return False, 0
    # one cell of margin from the room's walls: every neighbour of the eye's cell is
    # inside the room. Interior fixtures are allowed to be near the eye; they are not
    # walls, and the fit's clear-aisle check already rejects views blocked by them.
    # keep a cell and a half of clearance: the diagonal neighbours count too, so the
    # eye never ends up pressed against a wall with a wall-mounted piece filling the frame
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            nb = (cell[0] + dx, cell[1] + dy)
            if not cfg.is_floor(nb):
                return True, 0
    return True, 1


def cell_of(cfg, x, y):
    """The grid cell a world position falls in, unclamped, so leaving the room shows."""
    return (int(round(x / TILE + (cfg.width - 1) / 2.0)),
            int(round(y / TILE + (cfg.height - 1) / 2.0)))


def on_grid(cfg, cell):
    return 0 <= cell[0] < cfg.width and 0 <= cell[1] < cfg.height


def blocked_cell(cfg, cell):
    return (not cfg.is_floor(cell)) or cell in cfg.obstacles


def far_wall_point(cfg, eye, view):
    """Where the view meets the room's own boundary wall, top and foot."""
    length = math.hypot(view[0], view[1])
    if length < 1e-6:
        return None
    dx, dy = view[0] / length, view[1] / length
    x, y = eye[0], eye[1]
    steps = int(max(cfg.width, cfg.height) * TILE * 3 / 0.2) + 8
    for _ in range(steps):
        x += dx * 0.2
        y += dy * 0.2
        cell = cell_of(cfg, x, y)
        if not on_grid(cfg, cell):
            floor_z = cfg.level(world_to_cell(cfg, eye[0], eye[1])) * 0.85
            return ((x, y, floor_z + WALL_HEIGHT), (x, y, floor_z + 0.05))
    return None


def clear_depth(cfg, eye, view):
    """How many cells of open floor the view runs over before something blocks it.

    An aisle one cell wide is enough to see down; the check uses three parallel rays
    so a view that only clips a corner of an obstacle does not count as open.
    """
    length = math.hypot(view[0], view[1])
    if length < 1e-6:
        return 0.0
    dx, dy = view[0] / length, view[1] / length
    px, py = -dy, dx
    for step in range(1, 60):
        for off in (0.0, 0.55, -0.55):
            x = eye[0] + dx * step * TILE * 0.5 + px * off * TILE
            y = eye[1] + dy * step * TILE * 0.5 + py * off * TILE
            cell = cell_of(cfg, x, y)
            if not on_grid(cfg, cell):
                return step * 0.5
            if blocked_cell(cfg, cell):
                return step * 0.5
    return 30.0


def in_frame(eye, look, points, hfov=FOV, aspect=ASPECT):
    view = [look[i] - eye[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in view))
    if n < 1e-6:
        return False
    view = [v / n for v in view]
    up_world = (0.0, 0.0, 1.0)
    right = [view[1] * up_world[2] - view[2] * up_world[1],
             view[2] * up_world[0] - view[0] * up_world[2],
             view[0] * up_world[1] - view[1] * up_world[0]]
    rn = math.sqrt(sum(v * v for v in right))
    if rn < 1e-6:
        return False
    right = [v / rn for v in right]
    up = [right[1] * view[2] - right[2] * view[1],
          right[2] * view[0] - right[0] * view[2],
          right[0] * view[1] - right[1] * view[0]]
    half_h = math.radians(hfov / 2.0)
    half_v = math.atan(math.tan(half_h) / aspect)
    for p in points:
        v = [p[i] - eye[i] for i in range(3)]
        depth = sum(v[i] * view[i] for i in range(3))
        if depth <= 0.4:
            return False
        h = math.atan2(sum(v[i] * right[i] for i in range(3)), depth)
        w = math.atan2(sum(v[i] * up[i] for i in range(3)), depth)
        if abs(h) > half_h * 0.94 or abs(w) > half_v * 0.94:
            return False
    return True


def room_centre_point(cfg):
    """The middle of the room's floor, at chest height: what a frame has to show."""
    x = (cfg.width - 1) / 2.0 * TILE
    y = (cfg.height - 1) / 2.0 * TILE
    cell = (cfg.width // 2, cfg.height // 2)
    return (x, y, cfg.level(cell) * 0.85 + 1.6)


def spawn_candidates(cfg):
    """Floor cells a player could stand on to see the room: not on anything solid."""
    blocked = set(cfg.obstacles) | {cfg.exit_cell, cfg.shadow_origin}
    blocked |= {m.cell for m in cfg.mirrors} | {s.cell for s in cfg.symbols}
    out = []
    for y in range(1, cfg.height - 1):
        for x in range(1, cfg.width - 1):
            cell = (x, y)
            if cell in blocked or not cfg.is_floor(cell):
                continue
            out.append(cell)
    return out


def frame_offset(eye, look, point):
    """How far off the middle of the frame a point sits, in radians, or None if behind."""
    view = [look[i] - eye[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in view))
    if n < 1e-6:
        return None
    view = [v / n for v in view]
    right = [view[1], -view[0], 0.0]
    rn = math.sqrt(right[0] ** 2 + right[1] ** 2)
    if rn < 1e-6:
        return None
    right = [right[0] / rn, right[1] / rn, 0.0]
    up = [right[1] * view[2] - right[2] * view[1],
          right[2] * view[0] - right[0] * view[2],
          right[0] * view[1] - right[1] * view[0]]
    v = [point[i] - eye[i] for i in range(3)]
    depth = sum(v[i] * view[i] for i in range(3))
    if depth <= 0.5:
        return None
    h = math.atan2(sum(v[i] * right[i] for i in range(3)), depth)
    w = math.atan2(sum(v[i] * up[i] for i in range(3)), depth)
    return math.hypot(h, w)


def fit(cfg):
    """The view that puts the room's own middle, where its set piece stands, in shot.

    A camera that backs off into a corner shows an empty stretch of floor; the room
    reads as itself only when the thing it is named for is in the frame. So a fit
    that keeps the middle of the room in the middle of the frame beats a wider fit
    that does not, and only then is the wider one preferred.
    """
    centre = room_centre_point(cfg)
    # beside the four cardinal directions, try looking straight at the middle of the
    # room from wherever the player stands: that is the line the room's own set piece
    # sits on, and a view down it puts the piece in the middle of the frame
    sx = (cfg.spawn[0] - (cfg.width - 1) / 2.0) * TILE
    sy = (cfg.spawn[1] - (cfg.height - 1) / 2.0) * TILE
    aim = math.degrees(math.atan2(centre[0] - sx, centre[1] - sy))
    best = None
    for yaw in YAWS:
        got = (fit_yaw(cfg, yaw) or fit_yaw(cfg, yaw, want_centre=False)
               or fit_yaw(cfg, yaw, want_centre=False, min_clear=3.0))
        if got is None:
            continue
        yaw_g, pitch, distance, eye, depth, clear = got
        look = eye_for(cfg, distance, pitch, yaw_g)[1]
        offset = frame_offset(eye, look, centre)
        centred = offset is not None and offset < math.radians(12.0)
        score = (1 if centred else 0, round(min(distance, 12.0), 2),
                 -round(offset, 3) if offset is not None else -9.9)
        if best is None or score > best[0]:
            best = (score, got)
    return None if best is None else best[1]


def fit_yaw(cfg, yaw, want_centre=True, min_clear=5.0):
    """The widest distance along this yaw whose eye is inside, under the wall tops,
    looks down an open aisle to the room's own far wall, and keeps the middle of the
    room in shot."""
    best = None
    centre = room_centre_point(cfg)
    floor_z = cfg.level(cfg.spawn) * 0.85
    for pitch in PITCHES:
        room_above = max(0.35, WALL_HEIGHT - 0.35 - TARGET_HEIGHT)
        d_max = min(26.0, room_above / math.sin(math.radians(pitch)))
        d = d_max
        while d >= 2.0:
            eye, look = eye_for(cfg, d, pitch, yaw)
            ok, margin = inside_with_margin(cfg, eye[0], eye[1])
            if not ok:
                d -= 0.25
                continue
            view = [look[i] - eye[i] for i in range(3)]
            depth = clear_depth(cfg, eye, view)
            wall = far_wall_point(cfg, eye, view)
            framed = bool(wall) and in_frame(eye, look, [wall[1]])
            if want_centre:
                framed = framed and in_frame(eye, look, [centre])
            if (margin and framed and depth >= min_clear
                    and (eye[2] - floor_z) <= room_above + 0.01):
                best = (yaw, pitch, d, eye, math.dist(eye, wall[0]), depth)
                break
            d -= 0.25
    return best


def write_camera(path, yaw, pitch, distance, spawn=None):
    text = open(path, encoding="utf-8").read()
    if spawn is not None:
        text = re.sub(r"spawn: \[\d+, \d+\]", "spawn: [%d, %d]" % spawn, text)
    block = "camera:\n  yaw: %.1f\n  pitch: %.1f\n  distance: %.1f\n" % (yaw, pitch, distance)
    if "camera:" in text:
        text = re.sub(r"camera:\n(?:  .*\n)+", block, text)
    else:
        text = text.rstrip("\n") + "\n" + block
    open(path, "w", encoding="utf-8").write(text)


def best_view(cfg):
    """The spawn and camera that put the most room in front of the player.

    The player has to stand where the camera can back off inside the room and still
    look down its length, so the spawn is part of the fit rather than an input.
    """
    original = cfg.spawn
    best = None
    for cell in spawn_candidates(cfg):
        cfg.spawn = cell
        got = fit(cfg)
        if got is None:
            continue
        yaw, pitch, distance, eye, depth, clear = got
        score = (round(depth, 2), round(clear, 2))
        if best is None or score > best[0]:
            best = (score, cell, yaw, pitch, distance, eye)
    cfg.spawn = original
    return best


def main(argv):
    dry = "--dry" in argv
    configs = load_all()
    for room_id in sorted(configs):
        cfg = configs[room_id]
        if cfg.kind != "room":
            continue
        got = best_view(cfg)
        if got is None:
            print("%-30s NO FIT" % room_id)
            continue
        _score, spawn, yaw, pitch, distance, eye = got
        cell = world_to_cell(cfg, eye[0], eye[1])
        print("%-30s spawn=%s yaw=%5.1f pitch=%4.1f dist=%5.2f eye_cell=%s"
              % (room_id, spawn, yaw, pitch, distance, cell))
        if not dry:
            write_camera(cfg.source_path, yaw, pitch, distance, spawn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
