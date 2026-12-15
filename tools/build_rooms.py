"""Authors the fifteen puzzle rooms: maps, height maps, set pieces and cameras.

    python3 tools/build_rooms.py            # design + verify + write every room
    python3 tools/build_rooms.py era2_*     # only the rooms whose id matches

Each room is written as plain YAML: the map and height map are hand-drawn here,
the light, symbols, shadow origin, exit and spawn are placed by hand, and the
mirror layout is found by tools/design_room.py's search, then verified by the
real solver. A room that cannot be solved is reported and left unwritten.
"""
from __future__ import annotations

import itertools
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import yaml                                                              # noqa: E402

from game.room_config import parse_config                                # noqa: E402
from puzzle.puzzle_manager import PuzzleManager                           # noqa: E402
from puzzle.state import MIRROR_FACES, MirrorSpec, RoomLayout             # noqa: E402
from ai.search_manager import SearchManager                               # noqa: E402
from puzzle.light_controller import propagate_light                       # noqa: E402
from puzzle.shadow_system import path_to_exit, shadow_cells               # noqa: E402

YAML_DIR = os.path.join(ROOT, "configs", "rooms")


# --------------------------------------------------------------------------- shapes
def box(w, h, obstacles=()):
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            edge = x in (0, w - 1) or y in (0, h - 1)
            row.append("#" if edge else ".")
        rows.append(row)
    for (x, y) in obstacles:
        rows[y][x] = "x"
    return ["".join(r) for r in rows]


def cut_corners(w, h, cuts):
    """A box with its corners stepped in: each entry is (x0, x1, y0, y1) filled."""
    rows = [list(r) for r in box(w, h)]
    for (x0, x1, y0, y1) in cuts:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if 0 <= y < h and 0 <= x < w:
                    rows[y][x] = "#"
    return ["".join(r) for r in rows]


def carve(rows, cells, ch="."):
    rows = [list(r) for r in rows]
    for (x, y) in cells:
        rows[y][x] = ch
    return ["".join(r) for r in rows]


def put(rows, cells, ch="x"):
    rows = [list(r) for r in rows]
    for (x, y) in cells:
        rows[y][x] = ch
    return ["".join(r) for r in rows]


def octagon(w, h, cut=1):
    rows = [list(r) for r in box(w, h)]
    for y in range(h):
        for x in range(w):
            if (x + y < cut + 1) or ((w - 1 - x) + y < cut + 1) \
               or (x + (h - 1 - y) < cut + 1) or ((w - 1 - x) + (h - 1 - y) < cut + 1):
                rows[y][x] = "#"
    return ["".join(r) for r in rows]


def ellipse(w, h):
    rows = [list(r) for r in box(w, h)]
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    rx, ry = cx - 0.2, cy - 0.2
    for y in range(h):
        for x in range(w):
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 1.0:
                rows[y][x] = "#"
    return ["".join(r) for r in rows]


def hexagon(w, h):
    """A true hexagonal plan inside a one-cell masonry border.

    The shoulders step in by two cells a row until the room is at its full width,
    so the six walls are all visible from inside and none of them is the map edge.
    """
    rows = []
    span = (w - 2) // 2
    ramp = max(1, (h - 3) // 2)
    for y in range(h):
        if y in (0, h - 1):
            rows.append("#" * w)
            continue
        dist = min(y - 1, h - 2 - y)
        inset = max(0, span - 1 - (dist * (span - 1)) // ramp)
        row = []
        for x in range(w):
            row.append("#" if (x < 1 + inset or x > w - 2 - inset) else ".")
        rows.append("".join(row))
    return rows


def height_rows(w, h, rule):
    """Digit rows from a rule function (x, y) -> level."""
    out = []
    for y in range(h):
        out.append("".join(str(max(0, min(9, int(rule(x, y))))) for x in range(w)))
    return out


def clean_height(rows, hrows):
    """Zero the height map wherever the map is masonry, so steps only lift floors."""
    out = []
    for y, row in enumerate(hrows):
        out.append("".join("0" if rows[y][x] == "#" else ch for x, ch in enumerate(row)))
    return out


def flat(w, h, level=0):
    return ["".join(str(level) for _ in range(w)) for _ in range(h)]


def camera_for(w, h, pitch=None):
    """A framing that keeps the camera inside the room it is looking at."""
    yaw = 90.0 if w >= h else 0.0
    pitch = pitch if pitch is not None else (28.0 if max(w, h) <= 11 else 30.0)
    span = min(w, h) * 2.0 / 2.0
    distance = round(max(6.0, min(span * 0.95, math.hypot(w, h) * 0.75)), 1)
    return {"yaw": yaw, "pitch": pitch, "distance": distance}


# --------------------------------------------------------------------------- designs
def designs():
    out = []

    # ---------------------------------------------------------------- Era I
    # A descent: a raised entry corridor at the north, stairs down into the chamber.
    w, h = 9, 11
    rows = [
        "#########",
        "###...###",
        "###...###",
        "###...###",
        "#.......#",
        "#.......#",
        "#.......#",
        "#.......#",
        "#.......#",
        "#.......#",
        "#########",
    ]
    ledge = height_rows(w, h, lambda x, y: 1 if y <= 2 and 3 <= x <= 5 else 0)
    out.append(dict(
        id="era1_sunken_entrance", name="The Sunken Entrance", era=1, theme="sandstone",
        algorithm="BFS", map=rows, height=ledge,
        objective="Light both scarabs, then let one unbroken shadow path reach the door.",
        description=("A stair leads down out of the entrance passage into the first chamber. "
                     "The light is what blocks the shadow: a beam that lights a scarab can also "
                     "cut the path to the door."),
        light=([0, 6], "east"),
        symbols=[(2, 4), (6, 8)], required=2,
        shadow_origin=(4, 5), exit=(7, 9), spawn=(4, 1), facing="south",
        setpiece="descent", camera=camera_for(w, h, 30.0),
    ))

    # A ring of obelisks on a stepped platform, the dais raised one level.
    w, h = 11, 11
    rows = octagon(w, h, 1)
    rows = put(rows, [(3, 3), (7, 3), (3, 7), (7, 7)])
    dais = height_rows(w, h, lambda x, y: 1 if max(abs(x - 5), abs(y - 5)) <= 1 else 0)
    out.append(dict(
        id="era1_rotating_obelisks", name="The Rotating Obelisks", era=1, theme="sandstone",
        algorithm="BFS", map=rows, height=dais,
        objective="Wake both scarabs, then let one unbroken shadow path reach the door.",
        description=("Four obelisks stand around a raised dais. The dais is a step up, so the "
                     "beam runs at two heights and the shadow has to find its way round them."),
        light=([0, 5], "east"),
        symbols=[(2, 2), (8, 8)], required=2,
        shadow_origin=(5, 5), exit=(8, 2), spawn=(5, 1), facing="south",
        setpiece="obelisk_ring", camera=camera_for(w, h, 32.0),
    ))

    # The sun clock: a round chamber with a raised dial in the middle.
    w, h = 11, 11
    rows = ellipse(w, h)
    dial = height_rows(w, h, lambda x, y: 1 if (x - 5) ** 2 + (y - 5) ** 2 <= 6.5 else 0)
    out.append(dict(
        id="era1_sun_clock_chamber", name="The Sun Clock Chamber", era=1, theme="sandstone",
        algorithm="BFS", map=rows, height=dial,
        objective="Light both scarabs, then let one unbroken shadow path reach the door.",
        description=("A round room with the sun dial raised in the middle. The gnomon throws the "
                     "only straight line in the room; everything else is shadow."),
        light=([0, 5], "east"),
        symbols=[(2, 3), (8, 7)], required=2,
        shadow_origin=(2, 7), exit=(8, 3), spawn=(5, 9), facing="north",
        setpiece="sun_dial", camera=camera_for(w, h, 34.0),
    ))

    # A processional way: two rows of colossi, raised side aisles.
    w, h = 15, 9
    rows = box(w, h)
    rows = put(rows, [(3, 2), (3, 6), (7, 2), (7, 6), (11, 2), (11, 6)])
    aisles = height_rows(w, h, lambda x, y: 1 if y in (1, 7) else 0)
    out.append(dict(
        id="era1_guardian_statues", name="The Guardian Statues", era=1, theme="sandstone",
        algorithm="BFS", map=rows, height=aisles,
        objective="Light both scarabs, then let one unbroken shadow path reach the door.",
        description=("Six colossi face each other across a processional way, with the side aisles "
                     "a step above the centre. The beam crosses the aisle and comes down again."),
        light=([0, 4], "east"),
        symbols=[(2, 2), (13, 6)], required=2,
        shadow_origin=(13, 2), exit=(1, 6), spawn=(13, 4), facing="west",
        setpiece="colossi", camera=camera_for(w, h, 30.0),
    ))

    # The vault: the far end climbs two steps to the exit.
    w, h = 11, 11
    rows = box(w, h)
    rows = cut_corners(w, h, [(1, 1, 1, 1), (9, 9, 1, 1), (1, 1, 9, 9), (9, 9, 9, 9)])
    steps = height_rows(w, h, lambda x, y: 2 if y <= 2 else (1 if y <= 4 else 0))
    out.append(dict(
        id="era1_first_light_vault", name="The First Light Vault", era=1, theme="sandstone",
        algorithm="BFS", map=rows, height=steps,
        objective="Light both scarabs, then let one unbroken shadow path reach the door.",
        description=("The vault climbs away from you in two broad steps to the door at the top. "
                     "The light sits at the low end, so the beam has to climb with the floor."),
        light=([0, 5], "east"),
        symbols=[(2, 9), (8, 3)], required=2,
        shadow_origin=(5, 8), exit=(5, 1), spawn=(5, 9), facing="north",
        setpiece="vault", camera=camera_for(w, h, 30.0),
    ))

    # ---------------------------------------------------------------- Era II
    # A true hexagonal plan.
    w, h = 13, 11
    rows = hexagon(w, h)
    out.append(dict(
        id="era2_hexagonal_chamber", name="The Hexagonal Chamber", era=2, theme="marble",
        algorithm="A*", map=rows, height=flat(w, h, 0),
        objective="Light all three scarabs, then let one unbroken shadow path reach the door.",
        description=("Six walls, six corners, and no square angle to bounce the beam off. The "
                     "hexagon is the first room where the light has to be aimed, not just turned."),
        light=([0, 5], "east"),
        symbols=[(2, 1), (10, 5), (6, 9)], required=3,
        shadow_origin=(5, 9), exit=(6, 1), spawn=(6, 9), facing="north",
        setpiece="hex_plan", camera=camera_for(w, h, 32.0), mirrors=2,
    ))

    # Walkable platforms over a void: the void is masonry, the islands are floor.
    w, h = 13, 11
    rows = [
        "#############",
        "#...........#",
        "#...........#",
        "#...........#",
        "####.###.####",
        "####.###.####",
        "####.###.####",
        "#...........#",
        "#...........#",
        "#...........#",
        "#############",
    ]
    islands = height_rows(w, h, lambda x, y: 1 if y in (1, 2, 3, 7, 8, 9) else 0)
    out.append(dict(
        id="era2_floating_platforms", name="The Floating Platforms", era=2, theme="marble",
        algorithm="A*", map=rows, height=islands,
        objective="Light all three scarabs, then let one unbroken shadow path reach the door.",
        description=("Two long platforms face each other across a drop, joined by stepping stones. "
                     "The beam crosses the void; the shadow has to find the stones."),
        light=([0, 2], "east"),
        symbols=[(2, 1), (10, 1), (6, 9)], required=3,
        shadow_origin=(2, 9), exit=(10, 9), spawn=(6, 9), facing="north",
        setpiece="void", camera=camera_for(w, h, 34.0),
    ))

    # A long corridor of facing mirrors.
    w, h = 17, 7
    rows = box(w, h)
    rows = put(rows, [(4, 2), (4, 4), (8, 2), (8, 4), (12, 2), (12, 4)])
    out.append(dict(
        id="era2_infinite_mirrors_hall", name="The Infinite Mirrors Hall", era=2, theme="marble",
        algorithm="A*", map=rows, height=flat(w, h, 0),
        objective="Light all three scarabs, then let one unbroken shadow path reach the door.",
        description=("A long gallery with mirror piers down both sides. The beam runs the length "
                     "of it, and every pier it passes is another chance to send it wrong."),
        light=([0, 3], "east"),
        symbols=[(3, 1), (15, 5), (9, 1)], required=3,
        shadow_origin=(1, 5), exit=(15, 1), spawn=(1, 1), facing="east",
        setpiece="mirror_gallery", camera=camera_for(w, h, 30.0),
    ))

    # Tiered terraces with hanging growth.
    w, h = 13, 11
    rows = box(w, h)
    rows = put(rows, [(2, 3), (10, 7)])
    tiers = height_rows(w, h, lambda x, y: 0 if 3 <= y <= 7 else (1 if y in (2, 8) else 2))
    out.append(dict(
        id="era2_suspended_garden", name="The Suspended Garden", era=2, theme="marble",
        algorithm="A*", map=rows, height=tiers,
        objective="Light all three scarabs, then let one unbroken shadow path reach the door.",
        description=("Three terraces step down into a planted hollow. The light sits on the top "
                     "terrace and the shadow has to walk the steps to reach the door."),
        light=([0, 1], "east"),
        symbols=[(2, 1), (10, 9), (6, 5)], required=3,
        shadow_origin=(1, 9), exit=(11, 1), spawn=(6, 9), facing="north",
        setpiece="garden", camera=camera_for(w, h, 34.0),
    ))

    # A stepped amphitheatre floor under a star field.
    w, h = 13, 13
    rows = box(w, h)
    rows = cut_corners(w, h, [(1, 2, 1, 2), (10, 11, 1, 2), (1, 2, 10, 11), (10, 11, 10, 11)])
    rings = height_rows(w, h, lambda x, y: 2 if max(abs(x - 6), abs(y - 6)) >= 4
                        else (1 if max(abs(x - 6), abs(y - 6)) >= 2 else 0))
    out.append(dict(
        id="era2_celestial_map", name="The Celestial Map", era=2, theme="marble",
        algorithm="A*", map=rows, height=rings,
        objective="Light all three scarabs, then let one unbroken shadow path reach the door.",
        description=("The floor is a map of the sky cut into three rings, the middle sunk. The "
                     "beam steps down the rings; the shadow climbs back up them."),
        light=([0, 6], "east"),
        symbols=[(2, 6), (10, 6), (6, 2)], required=3,
        shadow_origin=(6, 10), exit=(6, 1), spawn=(6, 10), facing="north",
        setpiece="star_map", camera=camera_for(w, h, 36.0), mirrors=4, tries=200000,
    ))

    # ---------------------------------------------------------------- Era III
    # A processional axis under colossal faces.
    w, h = 13, 11
    rows = box(w, h)
    rows = put(rows, [(3, 2), (3, 8), (9, 2), (9, 8)])
    rows = cut_corners(w, h, [(1, 1, 1, 1), (11, 11, 1, 1), (1, 1, 9, 9), (11, 11, 9, 9)])
    out.append(dict(
        id="era3_hall_of_colossal_faces", name="The Hall of Colossal Faces", era=3, theme="basalt",
        algorithm="A*", map=rows, height=flat(w, h, 0),
        objective="Wake all three seals, then let one unbroken shadow path reach the door.",
        description=("Faces a hundred cubits high watch the processional axis. The seals answer "
                     "the light, and the light has to be walked past every one of them."),
        light=([0, 5], "east"),
        symbols=[(2, 5), (10, 5), (6, 1)], required=3,
        shadow_origin=(6, 9), exit=(6, 1), spawn=(6, 9), facing="north",
        setpiece="colossal_faces", camera=camera_for(w, h, 32.0), mirrors=4, tries=200000,
    ))

    # Gears, shafts and a machine floor that steps.
    w, h = 13, 11
    rows = box(w, h)
    rows = put(rows, [(4, 3), (8, 7), (4, 7), (8, 3)])
    machine = height_rows(w, h, lambda x, y: 1 if (x + y) % 4 in (1, 2) else 0)
    out.append(dict(
        id="era3_mechanical_sanctum", name="The Mechanical Sanctum", era=3, theme="basalt",
        algorithm="A*", map=rows, height=machine,
        objective="Wake all three seals, then let one unbroken shadow path reach the door.",
        description=("The floor of the sanctum is a machine: plates at two heights, shafts "
                     "between them, and gear wheels turning in the walls."),
        light=([0, 5], "east"),
        symbols=[(2, 2), (10, 8), (6, 5)], required=3,
        shadow_origin=(2, 8), exit=(10, 2), spawn=(6, 9), facing="north",
        setpiece="machinery", camera=camera_for(w, h, 34.0), mirrors=4, tries=200000,
    ))

    # A sunken fire pit at the centre of the room.
    w, h = 13, 13
    rows = box(w, h)
    rows = cut_corners(w, h, [(1, 2, 1, 2), (10, 11, 1, 2), (1, 2, 10, 11), (10, 11, 10, 11)])
    rows = put(rows, [(5, 6), (7, 6), (6, 5), (6, 7), (5, 5), (7, 7), (5, 7), (7, 5)])
    pit = height_rows(w, h, lambda x, y: 0 if max(abs(x - 6), abs(y - 6)) <= 2 else 1)
    out.append(dict(
        id="era3_eternal_flame_chamber", name="The Eternal Flame Chamber", era=3, theme="basalt",
        algorithm="A*", map=rows, height=pit,
        objective="Wake all three seals, then let one unbroken shadow path reach the door.",
        description=("The floor steps down to a fire that has burned since the first dynasty. "
                     "Everything else in the room stands one step above it."),
        light=([0, 6], "east"),
        symbols=[(2, 6), (10, 6), (6, 1)], required=3,
        shadow_origin=(6, 11), exit=(6, 1), spawn=(6, 11), facing="north",
        setpiece="flame_pit", camera=camera_for(w, h, 36.0), mirrors=4, tries=200000,
    ))

    # A burial chamber with a sealed inner room behind the door.
    w, h = 13, 11
    rows = box(w, h)
    rows = put(rows, [(x, 3) for x in (2, 3, 4, 5, 7, 8, 9, 10)])
    rows = put(rows, [(2, 4), (10, 4)])
    rows = put(rows, [(2, 1), (10, 1)])
    rows = carve(rows, [(6, 3)])
    rows = put(rows, [(4, 6), (8, 6)])
    out.append(dict(
        id="era3_pharaohs_secret", name="The Pharaoh's Secret", era=3, theme="basalt",
        algorithm="A*", map=rows, height=flat(w, h, 0),
        objective="Wake all three seals, then let one unbroken shadow path reach the door.",
        description=("The burial chamber is sealed behind a wall of its own, with one doorway. "
                     "The last shadow path has to go through it."),
        light=([0, 9], "east"),
        symbols=[(2, 9), (10, 9), (8, 1)], required=3,
        shadow_origin=(2, 5), exit=(6, 1), spawn=(6, 9), facing="north",
        setpiece="sarcophagus", camera=camera_for(w, h, 32.0), mirrors=4, tries=200000,
    ))

    return out


# --------------------------------------------------------------------------- search
def reachable(cfg, start=None):
    """Floor cells the player can actually walk to from the spawn."""
    start = start or cfg.spawn
    seen = {start}
    queue = [start]
    while queue:
        x, y = queue.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nb = (x + dx, y + dy)
            if nb in seen or not cfg.is_floor(nb) or nb in cfg.obstacles:
                continue
            if abs(cfg.level(nb) - cfg.level((x, y))) > 1:
                continue
            seen.add(nb)
            queue.append(nb)
    return seen


def free_cells(cfg, walkable):
    blocked = set(cfg.walls) | set(cfg.obstacles)
    blocked.update({cfg.exit_cell, cfg.shadow_origin, cfg.spawn})
    return [c for c in sorted(walkable) if c not in blocked]


def layout_with(cfg, mirrors, symbols=None):
    return RoomLayout(
        room_id=cfg.room_id, name=cfg.name, era=cfg.era, width=cfg.width, height=cfg.height,
        walls=cfg.walls, obstacles=cfg.obstacles, mirrors=tuple(mirrors), objects=cfg.objects,
        symbols=tuple(symbols if symbols is not None else cfg.symbols),
        light_cell=cfg.light_cell, light_dir=cfg.light_dir,
        shadow_origin=cfg.shadow_origin, exit_cell=cfg.exit_cell,
        required_symbols=cfg.required_symbols, algorithm=cfg.algorithm, theme=cfg.theme,
        objective=cfg.objective, hint_text=cfg.description, heights=dict(cfg.heights))


def beam_and_shadow(layout, faces):
    mirrors = tuple(sorted((m.id, faces.get(m.id, m.orientation)) for m in layout.mirrors))
    objects = tuple(sorted((o.id, o.cell[0], o.cell[1]) for o in layout.objects))
    lit, segments = propagate_light(layout, mirrors, objects)
    shadow = shadow_cells(layout, lit, mirrors, objects)
    connected, _route = path_to_exit(layout, frozenset(shadow))
    return lit, segments, shadow, connected


def spread_cells(layout, cells, count):
    """Pick `count` lit cells that sit far apart, so the beam has to travel."""
    if len(cells) < count:
        return None
    cx = sum(c[0] for c in cells) / float(len(cells))
    cy = sum(c[1] for c in cells) / float(len(cells))
    chosen = [max(cells, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cy) ** 2)]
    while len(chosen) < count:
        rest = [c for c in cells if c not in chosen]
        if not rest:
            return None
        chosen.append(max(rest, key=lambda c: min((c[0] - o[0]) ** 2 + (c[1] - o[1]) ** 2
                                                  for o in chosen)))
    return chosen


def combo_stream(cells, k, budget, seed=20260416):
    """Every placement when they fit in the budget, a seeded sample when they do not.

    Sorted enumeration always starts in the same corner of the room, which with
    three mirrors burns the whole budget against the wall the light comes out of.
    """
    total = math.comb(len(cells), k)
    if total <= budget:
        return itertools.combinations(cells, k)
    rng = random.Random(seed)
    seen = set()
    def gen():
        for _ in range(budget * 2):
            combo = tuple(sorted(rng.sample(cells, k)))
            if combo in seen:
                continue
            seen.add(combo)
            yield combo
            if len(seen) >= budget:
                return
    return gen()


def mirrors_matter(layout, ids, start_faces, strict=True):
    """Every mirror must be in the beam's way as the room is entered.

    A mirror the entry beam never touches is inert: the player turns it and nothing
    happens. The first mirror always has to matter; the rest are required to as well
    when a room can be designed that way.
    """
    base_lit, _s, _sh, _c = beam_and_shadow(layout, dict(zip(ids, start_faces)))
    for i, mid in enumerate(ids):
        faces = dict(zip(ids, start_faces))
        faces[mid] = (start_faces[i] + 1) % 4
        lit, _s, _sh, _c = beam_and_shadow(layout, faces)
        if lit == base_lit and (strict or i == 0):
            return False
    return True


def find_puzzle(cfg, k, n_symbols, tries=60000, keep=6, strict=True):
    """Mirror placement, goal orientation and seal cells that make a real puzzle.

    A candidate is kept only when the beam reaches every seal, the shadow still
    runs from the origin to the door, everything is walkable from the spawn, and
    the goal needs at least one mirror turned. Candidates are scored by how far
    apart the mirrors and seals sit, so the puzzle spans the room instead of
    bunching against the wall the light comes out of.
    """
    walkable = reachable(cfg)
    if cfg.exit_cell not in walkable or cfg.shadow_origin not in walkable:
        return []
    cells = free_cells(cfg, walkable)
    light_x, light_y = cfg.light_cell
    start_faces = tuple(0 for _ in range(k))
    scored = []
    tested = 0
    for combo in combo_stream(cells, k, tries):
        mirrors = [MirrorSpec(id="M%d" % (i + 1), cell=c, orientation=0) for i, c in enumerate(combo)]
        ids = [m.id for m in mirrors]
        layout = layout_with(cfg, mirrors, symbols=[])
        for faces_tuple in itertools.product(MIRROR_FACES, repeat=k):
            tested += 1
            if tested > tries:
                break
            if faces_tuple == start_faces:
                continue                     # the entry orientation is not the answer
            faces = dict(zip(ids, faces_tuple))
            lit, segments, shadow, connected = beam_and_shadow(layout, faces)
            if not connected or len(lit) < n_symbols + 3:
                continue
            options = [c for c in sorted(lit)
                       if c in walkable and c not in combo
                       and c != cfg.spawn and c != cfg.exit_cell]
            picks = spread_cells(layout, options, n_symbols)
            if not picks:
                continue
            lit0, _s0, shadow0, connected0 = beam_and_shadow(layout, dict(zip(ids, start_faces)))
            if connected0 and all(c in lit0 for c in picks):
                continue                     # no mirror has to turn: not a puzzle
            if not mirrors_matter(layout, ids, start_faces, strict):
                continue
            points = list(combo) + list(picks)
            spread = min((points[i][0] - points[j][0]) ** 2 + (points[i][1] - points[j][1]) ** 2
                         for i in range(len(points)) for j in range(i + 1, len(points)))
            far_from_light = min((c[0] - light_x) ** 2 + (c[1] - light_y) ** 2 for c in combo)
            scored.append((spread + far_from_light * 0.5, combo, faces_tuple, tuple(sorted(picks))))
        if tested > tries:
            break
    scored.sort(key=lambda item: -item[0])
    return [(combo, faces, seals) for _score, combo, faces, seals in scored[:keep]]


def spec_to_dict(spec, mirrors, symbols):
    sym = []
    for i, cell in enumerate(symbols):
        item = {"id": "S%d" % (i + 1), "cell": [cell[0], cell[1]]}
        if spec["era"] == 3 and i:
            item["requires"] = "S%d" % i
        sym.append(item)
    data = {
        "id": spec["id"], "name": spec["name"], "era": spec["era"], "kind": "room",
        "theme": spec["theme"], "algorithm": spec["algorithm"],
        "description": spec["description"], "objective": spec["objective"],
        "map": "\n".join(spec["map"]),
        "height": "\n".join(spec["height"]),
        "light": {"cell": list(spec["light"][0]), "direction": spec["light"][1]},
        "mirrors": [{"id": "M%d" % (i + 1), "cell": [c[0], c[1]], "orientation": 0}
                    for i, c in enumerate(mirrors)],
        "symbols": sym,
        "shadow_origin": list(spec["shadow_origin"]),
        "exit": list(spec["exit"]),
        "spawn": list(spec["spawn"]),
        "spawn_facing": spec["facing"],
        "required_symbols": len(symbols),
        "camera": spec["camera"],
        "setpiece": spec["setpiece"],
    }
    return data


def dump_yaml(data, path):
    """Write the YAML by hand so the map and height map stay readable block scalars."""
    lines = []
    lines.append("id: %s" % data["id"])
    lines.append("name: %s" % data["name"])
    lines.append("era: %d" % data["era"])
    lines.append("kind: room")
    lines.append("theme: %s" % data["theme"])
    lines.append("algorithm: %s" % data["algorithm"])
    lines.append("setpiece: %s" % data["setpiece"])
    desc = " ".join(data["description"].split())
    lines.append("description: >-")
    for chunk in wrap(desc, 88):
        lines.append("  " + chunk)
    obj = " ".join(data["objective"].split())
    lines.append("objective: >-")
    for chunk in wrap(obj, 88):
        lines.append("  " + chunk)
    lines.append("map: |")
    for row in data["map"].split("\n"):
        lines.append("  " + row)
    lines.append("height: |")
    for row in data["height"].split("\n"):
        lines.append("  " + row)
    lines.append("light:")
    lines.append("  cell: [%d, %d]" % tuple(data["light"]["cell"]))
    lines.append("  direction: %s" % data["light"]["direction"])
    lines.append("mirrors:")
    for m in data["mirrors"]:
        lines.append("  - {id: %s, cell: [%d, %d], orientation: %d}"
                     % (m["id"], m["cell"][0], m["cell"][1], m["orientation"]))
    lines.append("symbols:")
    for s in data["symbols"]:
        lines.append("  - {id: %s, cell: [%d, %d]}" % (s["id"], s["cell"][0], s["cell"][1]))
    lines.append("shadow_origin: [%d, %d]" % tuple(data["shadow_origin"]))
    lines.append("exit: [%d, %d]" % tuple(data["exit"]))
    lines.append("spawn: [%d, %d]" % tuple(data["spawn"]))
    lines.append("spawn_facing: %s" % data["spawn_facing"])
    lines.append("required_symbols: %d" % data["required_symbols"])
    lines.append("camera:")
    for key in ("yaw", "pitch", "distance"):
        lines.append("  %s: %.1f" % (key, float(data["camera"][key])))
    lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def wrap(text, width):
    words, out, line = text.split(), [], ""
    for word in words:
        if line and len(line) + 1 + len(word) > width:
            out.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        out.append(line)
    return out


def main(argv):
    wanted = [a for a in argv if not a.startswith("-")]
    failures = []
    for spec in designs():
        if wanted and not any(spec["id"].startswith(w) for w in wanted):
            continue
        w = len(spec["map"][0])
        h = len(spec["map"])
        bad = [i for i, row in enumerate(spec["map"]) if len(row) != w]
        if bad:
            print("%-30s BAD ROWS %s" % (spec["id"], bad))
            failures.append(spec["id"])
            continue
        spec["height"] = clean_height(spec["map"], spec["height"])
        if len(spec["height"]) != h or any(len(r) != w for r in spec["height"]):
            print("%-30s BAD HEIGHT MAP" % (spec["id"],))
            failures.append(spec["id"])
            continue
        probes = []
        for yy in range(1, h - 1):
            for xx in range(1, w - 1):
                cell = (xx, yy)
                if spec["map"][yy][xx] == "." and cell not in (
                        tuple(spec["spawn"]), tuple(spec["exit"]), tuple(spec["shadow_origin"])):
                    probes.append(cell)
            if len(probes) >= 2:
                break
        probe, probe2 = probes[0], probes[1]
        raw = spec_to_dict(spec, [probe], [probe2])
        raw["symbols"] = [{"id": "S1", "cell": [probe2[0], probe2[1]]}]
        raw["required_symbols"] = 1
        try:
            cfg = parse_config(raw, source_path=spec["id"])
        except Exception as exc:
            print("%-30s CONFIG ERROR: %s" % (spec["id"], exc))
            failures.append(spec["id"])
            continue
        cfg.mirrors = ()
        cfg.symbols = ()
        k = int(spec.get("mirrors", 2 if spec["era"] == 1 else 3))
        tries = int(spec.get("tries", 60000))
        options = find_puzzle(cfg, k, spec["required"], tries=tries)
        if not options:
            options = find_puzzle(cfg, k, spec["required"], tries=tries * 3, strict=False)
        if not options:
            print("%-30s %dx%d no solvable puzzle with %d mirrors" % (spec["id"], w, h, k))
            failures.append(spec["id"])
            continue
        chosen = None
        for combo, faces, symbols in options:
            data = spec_to_dict(spec, combo, symbols)
            try:
                check = parse_config(data, source_path=spec["id"])
            except Exception as exc:
                continue
            if check.spawn in symbols or check.exit_cell in symbols:
                continue
            manager = PuzzleManager(check.to_layout())
            if manager.is_goal():
                continue                       # already solved on arrival
            result = SearchManager().solve(manager, check.algorithm)
            if not result.found or result.cost <= len(symbols):
                continue
            if chosen is None or result.cost > chosen[4].cost:
                chosen = (data, combo, symbols, faces, result)
        if chosen is None:
            print("%-30s %dx%d candidates found but none solved" % (spec["id"], w, h))
            failures.append(spec["id"])
            continue
        data, combo, symbols, faces, result = chosen
        dump_yaml(data, os.path.join(YAML_DIR, spec["id"] + ".yaml"))
        print("%-30s %dx%d mirrors=%s seals=%s goal=%s -> %s solves in %d actions (%d states)"
              % (spec["id"], w, h, list(combo), list(symbols), faces,
                 check.algorithm, result.cost, result.nodes_explored))
    if failures:
        print("\nFAILED: %s" % ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
