"""Reusable set dressing: pedestals, mirrors, crystals, braziers, lanterns, plants, banners."""
import math

from puzzle.state import STEP_HEIGHT
from .mesh import Part, vadd, vsub, vnorm, vcross, rotz
from .mats import Scene


def shadow_decal(sc, x, y, rx, ry=None, z=0.015, rot=0.0):
    ry = rx if ry is None else ry
    p = sc.part('shadow')
    import math as _m
    c, s_ = _m.cos(rot), _m.sin(rot)
    def R(dx, dy):
        return (x + dx * c - dy * s_, y + dx * s_ + dy * c, z)
    p.quad(R(-rx, -ry), R(rx, -ry), R(rx, ry), R(-rx, ry), (0, 0, 1),
           ((0, 0), (1, 0), (1, 1), (0, 1)))


def pedestal(sc, x, y, z=0.0, h=0.95, w=0.62, mat='sandstone', cap='sandstone_dark', rot=0.0):
    p = sc.part(mat)
    p.bevel_box((x, y, z + h * 0.5), (w, w, h), 0.03, rot)
    c = sc.part(cap)
    c.bevel_box((x, y, z + h + 0.045), (w * 1.18, w * 1.18, 0.09), 0.02, rot)
    c.bevel_box((x, y, z + 0.045), (w * 1.18, w * 1.18, 0.09), 0.02, rot)
    sc.box_occluder((x, y, z + h / 2), (w, w, h))
    shadow_decal(sc, x, y, w * 0.95, w * 0.95, z=0.02, rot=rot)


def mirror(sc, x, y, z=0.0, h=1.55, w=0.72, rot=0.0, tilt=0.0, glow='crystal_cyan'):
    """Standing mirror: plinth, stone frame, glowing glass panel."""
    f = sc.part('bronze')
    f.bevel_box((x, y, z + 0.06), (w * 0.95, 0.40, 0.12), 0.02, rot)
    f.bevel_box((x, y, z + 0.20), (w * 0.45, 0.26, 0.20), 0.02, rot)
    zb = z + 0.30
    fw, fh = w, h
    # frame: bottom, top, left, right (in the XZ plane, thickness along Y)
    fr = 0.08
    for (dx, dz, sw, sh) in ((0, 0.0, fw, fr), (0, fh - fr, fw, fr),
                             (-(fw / 2 - fr / 2), fr, fr, fh - 2 * fr),
                             ((fw / 2 - fr / 2), fr, fr, fh - 2 * fr)):
        px = x + dx * math.cos(rot)
        py = y + dx * math.sin(rot)
        f.bevel_box((px, py, zb + dz + sh / 2), (sw, 0.14, sh), 0.015, rot)
    # glass
    g = sc.part('mirror')
    gx, gy = x, y
    hw = (fw / 2 - fr - 0.005)
    a = rotz((hw, 0, 0), rot); b = rotz((-hw, 0, 0), rot)
    g.quad((gx + a[0], gy + a[1], zb + fr), (gx + b[0], gy + b[1], zb + fr),
           (gx + b[0], gy + b[1], zb + fh - fr), (gx + a[0], gy + a[1], zb + fh - fr),
           (math.sin(rot), -math.cos(rot), 0), ((0, 0), (1, 0), (1, 1), (0, 1)))
    # glow rim behind the glass
    gl = sc.part(glow)
    gl.box_geo((x, y + 0.10, zb + fh / 2), (fw * 0.62, 0.03, fh * 0.66), rot=rot)
    sc.box_occluder((x, y, z + h / 2), (w, 0.3, h))
    shadow_decal(sc, x, y, w * 0.9, 0.45, z=0.02, rot=rot)


def crystal(sc, x, y, z, s=0.34, mat='crystal_gold'):
    p = sc.part(mat)
    r = s * 0.55
    apex = (x, y, z + s); bot = (x, y, z - s * 0.75)
    ring = [(x + r * math.cos(math.pi * 2 * i / 8), y + r * math.sin(math.pi * 2 * i / 8), z) for i in range(8)]
    for i in range(8):
        j = (i + 1) % 8
        mid = ((ring[i][0] + ring[j][0]) / 2 - x, (ring[i][1] + ring[j][1]) / 2 - y, 0.15)
        n = vnorm((mid[0], mid[1], 0.55))
        p.tri(ring[i], ring[j], apex, n, ((0, 0), (1, 0), (0.5, 1)))
        n2 = vnorm((mid[0], mid[1], -0.45))
        p.tri(ring[j], ring[i], bot, n2, ((1, 0), (0, 0), (0.5, 1)))
    return


def brazier(sc, x, y, z=0.0, s=1.0, light=None, warm=(1.0, 0.5, 0.16), h=0.95):
    st = sc.part('stone_grey')
    st.bevel_box((x, y, z + h * 0.5), (0.34 * s, 0.34 * s, h), 0.03)
    st.bevel_box((x, y, z + h + 0.03), (0.5 * s, 0.5 * s, 0.08), 0.02)
    bowl = sc.part('bronze')
    bowl.lathe([(0.06 * s, 0), (0.18 * s, 0.05 * s), (0.27 * s, 0.16 * s), (0.29 * s, 0.24 * s)],
               (x, y, z + h + 0.07), seg=16)
    f = sc.part('fire')
    for i in range(5):
        a = math.pi * 2 * i / 5
        fx, fy = x + 0.09 * s * math.cos(a), y + 0.09 * s * math.sin(a)
        hh = (0.26 + 0.13 * ((i * 7) % 3)) * s
        f.cone((fx, fy, z + h + 0.14), 0.10 * s, hh, 8)
    f.cone((x, y, z + h + 0.14), 0.13 * s, 0.42 * s, 10)
    if light:
        sc.lights.append(((x, y, z + h + 0.35), warm, light))


def lantern(sc, x, y, z, s=1.0, light=None, col=(1.0, 0.72, 0.36)):
    br = sc.part('bronze')
    br.cylinder((x, y, z + 0.02), 0.02, 0.5 * s, 8)
    br.lathe([(0.10 * s, 0), (0.13 * s, 0.05 * s), (0.11 * s, 0.34 * s), (0.03 * s, 0.42 * s)],
             (x, y, z - 0.25 * s), seg=8)
    gl = sc.part('crystal_gold')
    gl.lathe([(0.07 * s, 0), (0.095 * s, 0.08 * s), (0.07 * s, 0.16 * s)], (x, y, z - 0.20 * s), seg=8, cap_top=True, cap_bottom=True)
    if light:
        sc.lights.append(((x, y, z - 0.15 * s), col, light))


def torch(sc, x, y, z, sgn=1.0, col=(1.0, 0.62, 0.26), light=5.0, s=1.0):
    """A bracket torch on a wall face, with the pool of light it throws."""
    br = sc.part('bronze')
    br.box_geo((x, y, z), (0.09 * s, 0.30 * s * sgn, 0.09 * s))
    br.box_geo((x, y + 0.15 * s * sgn, z + 0.05 * s), (0.22 * s, 0.20 * s, 0.09 * s))
    br.lathe([(0.09 * s, 0), (0.13 * s, 0.05 * s), (0.12 * s, 0.18 * s), (0.04 * s, 0.24 * s)],
             (x, y + 0.15 * s * sgn, z + 0.10 * s), seg=10, cap_bottom=True)
    f = sc.part('fire')
    f.cone((x, y + 0.15 * s * sgn, z + 0.34 * s), 0.10 * s, 0.30 * s, 8)
    if light:
        sc.lights.append(((x, y + 0.32 * s * sgn, z + 0.34 * s), col, light))


def plant(sc, x, y, z=0.0, s=1.0):
    pot = sc.part('terracotta')
    pot.lathe([(0.16 * s, 0), (0.20 * s, 0.05 * s), (0.22 * s, 0.30 * s), (0.20 * s, 0.34 * s)], (x, y, z), seg=14, cap_bottom=True)
    tr = sc.part('wood')
    tr.cylinder((x, y, z + 0.34 * s + 0.22 * s), 0.045 * s, 0.44 * s, 8)
    lf = sc.part('leaf')
    for i in range(7):
        a = math.pi * 2 * i / 7
        r = 0.22 * s
        cx, cy = x + r * math.cos(a), y + r * math.sin(a)
        cz = z + 0.62 * s + 0.10 * s * (i % 3)
        p0 = (x, y, cz - 0.10 * s)
        p1 = (cx + 0.10 * s * math.cos(a + 1.4), cy + 0.10 * s * math.sin(a + 1.4), cz + 0.12 * s)
        p2 = (cx, cy, cz)
        lf.tri(p0, p1, p2, vnorm((math.cos(a), math.sin(a), 0.6)), ((0, 0), (1, 0), (0.5, 1)))
    lf.sphere((x, y, z + 0.95 * s), 0.20 * s, 10, 7, squash=(1, 1, 0.7))


def banner(sc, x, y, z, w=0.9, h=2.2, rot=0.0):
    p = sc.part('banner')
    p.quad((x - w / 2, y, z), (x + w / 2, y, z), (x + w / 2, y, z + h), (x - w / 2, y, z + h),
           (0, -1, 0), ((0, 0), (1, 0), (1, 1), (0, 1)))
    r = sc.part('gold')
    r.cylinder((x, y, z + h + 0.06), 0.035, w + 0.16, 8, rot=math.pi / 2)


# --------------------------------------------------------------------------- set pieces
# One builder per room identity: (scene, config, theme, visual) -> None. A room names
# its piece in its YAML; a name with no builder here simply draws nothing yet.
SETPIECES = {}


def setpiece(*names):
    def register(fn):
        for name in names:
            SETPIECES[name] = fn
        return fn
    return register


@setpiece("descent")
def descent(sc, cfg, th, visual):
    """Stone cheeks down both sides of the raised entry, and a pair of lamps at the head.

    The stair itself is drawn by the height map; this gives the descent its mouth, so
    the room reads as a passage cut down into the chamber rather than a step in a box.
    """
    raised = [(x, y) for y in range(cfg.height) for x in range(cfg.width)
              if cfg.level((x, y)) > 0]
    for (x, y) in raised:
        wx, wy, _z = visual.centre((x, y), 0.0)
        z = cfg.level((x, y)) * STEP_HEIGHT
        for vx in (-1, 1):
            if (x + vx, y) in cfg.walls:
                sc.part(th.pillar_trim).box_geo((wx + vx * 0.86, wy, z + 0.82),
                                                (0.24, 2.0, 1.64))
                sc.part(th.accent).box_geo((wx + vx * 0.80, wy, z + 1.68),
                                           (0.32, 2.02, 0.08))
                sc.part(th.pillar_trim).box_geo((wx + vx * 0.86, wy, z + 0.08),
                                                (0.34, 2.04, 0.16))
    if raised:
        head = min(raised, key=lambda c: c[1])
        wx, wy, _z = visual.centre(head, 0.0)
        z = cfg.level(head) * STEP_HEIGHT
        sc.part(th.pillar).box_geo((wx, wy + 0.9, z + 2.6), (3.0, 0.5, 0.55))
        sc.part(th.accent).box_geo((wx, wy + 0.9, z + 2.28), (2.6, 0.54, 0.07))
        for side in (-1, 1):
            brazier(sc, wx + side * 1.1, wy + 0.4, z, s=0.8, light=5.0, h=0.8)


@setpiece("obelisk_ring")
def obelisk_ring(sc, cfg, th, visual):
    """Four obelisks standing round the raised dais, each with a gilded pyramidion."""
    cx, cy = (cfg.width - 1) / 2.0, (cfg.height - 1) / 2.0
    for (dx, dy) in ((-2, -2), (2, -2), (-2, 2), (2, 2)):
        cell = (int(round(cx + dx)), int(round(cy + dy)))
        if not cfg.is_floor(cell) or cell in cfg.obstacles:
            continue
        wx, wy, _z = visual.centre(cell, 0.0)
        z = cfg.level(cell) * STEP_HEIGHT
        sc.part(th.pillar).frustum((wx, wy, z + 0.18), (1.60, 1.60, 0), (1.30, 1.30, 0), 0.36)
        sc.part(th.accent).box_geo((wx, wy, z + 0.40), (1.36, 1.36, 0.08))
        sc.part(th.pillar).frustum((wx, wy, z + 2.85), (1.10, 1.10, 0), (0.58, 0.58, 0), 4.90,
                                   uvscale=0.5)
        sc.part(th.accent).box_geo((wx, wy, z + 5.35), (0.70, 0.70, 0.10))
        sc.part("gold_glow").frustum((wx, wy, z + 5.85), (0.58, 0.58, 0), (0.02, 0.02, 0), 0.90)
        sc.box_occluder((wx, wy, z + 2.9), (1.1, 1.1, 5.8))


def edge_cells(cfg):
    """Floor cells that touch the room's boundary, with the way the wall lies.

    Wall-mounted pieces have to stand on floor, not on the wall cell itself, so this
    returns each boundary floor cell once per wall it touches, with the outward
    direction. Pieces offset against that direction sit flat on the wall.
    """
    out = []
    for y in range(cfg.height):
        for x in range(cfg.width):
            cell = (x, y)
            if not cfg.is_floor(cell):
                continue
            for (dx, dy) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (x + dx, y + dy)
                if cfg.is_floor(nb):
                    continue
                out.append((cell, dx, dy))
    return out


def _cell_step(visual):
    """World distance between two neighbouring cells, so props scale with the grid."""
    a = visual.centre((0, 0), 0.0)
    b = visual.centre((1, 0), 0.0)
    return math.dist((a[0], a[1]), (b[0], b[1]))


def _mid(cfg):
    return (cfg.width // 2, cfg.height // 2)


def _ring(cfg, radius):
    """Floor cells roughly on a circle round the room's middle."""
    cx, cy = (cfg.width - 1) / 2.0, (cfg.height - 1) / 2.0
    out = []
    for i in range(12):
        a = math.pi * 2 * i / 12
        cell = (int(round(cx + math.cos(a) * radius)), int(round(cy + math.sin(a) * radius)))
        if cfg.is_floor(cell) and cell not in out:
            out.append(cell)
    return out


@setpiece("sun_dial")
def sun_dial(sc, cfg, th, visual):
    """A dial laid into the floor: hour marks round the middle and a gnomon casting the line."""
    step = _cell_step(visual)
    marks = sc.part(th.accent)
    for cell in _ring(cfg, 2.4):
        wx, wy, z = visual.centre(cell, 0.0)
        marks.box_geo((wx, wy, z + 0.03), (step * 0.55, step * 0.16, 0.05))
    cx, cy, cz = visual.centre(_mid(cfg), 0.0)
    sc.part('bronze').box_geo((cx, cy, cz + 0.04), (step * 5.4, step * 5.4, 0.06))
    sc.part('stone_grey').frustum((cx, cy, cz + 0.10), (0.9, 0.9, 0), (0.42, 0.42, 0), 0.55)
    sc.part('bronze').frustum((cx, cy, cz + 0.65), (0.30, 0.30, 0), (0.05, 0.05, 0), 3.4)
    sc.part('gold_glow').frustum((cx, cy, cz + 4.05), (0.16, 0.16, 0), (0.02, 0.02, 0), 0.35)
    sc.box_occluder((cx, cy, cz + 1.6), (0.5, 0.5, 3.2))
    for cell in _ring(cfg, 3.6):
        wx, wy, z = visual.centre(cell, 0.0)
        sc.part(th.pillar_trim).box_geo((wx, wy, z + 0.45), (0.26, 0.26, 0.9))


@setpiece("colossi")
def colossi(sc, cfg, th, visual):
    """Rows of seated colossi down both side walls, flanking the way to the door."""
    step = _cell_step(visual)
    seen = set()
    for (cell, dx, dy) in edge_cells(cfg):
        if dx == 0 or cell in seen or (cell[1] % 2) == 0:
            continue
        seen.add(cell)
        if True:
            x, y = cell
            wx, wy, z = visual.centre(cell, 0.0)
            inward = -1.0 if dx > 0 else 1.0
            px = wx - dx * step * 0.42
            wy = wy
            sc.part('stone_grey').bevel_box((px, wy, z + 0.45), (1.5, 1.7, 0.9), 0.06)
            sc.part(th.pillar).frustum((px, wy, z + 0.9), (1.35, 1.55, 0), (1.05, 1.25, 0), 2.6)
            sc.part(th.pillar).box_geo((px, wy, z + 3.75), (0.95, 0.95, 1.1))
            sc.part(th.accent).box_geo((px, wy, z + 4.42), (1.05, 1.05, 0.16))
            for side in (-1, 1):
                sc.part('gold_glow').box_geo((px + inward * 0.42, wy + side * 0.26, z + 3.95),
                                             (0.06, 0.18, 0.1))
            sc.box_occluder((px, wy, z + 2.2), (1.3, 1.6, 4.4))
    for y in range(1, cfg.height - 1):
        for x in (1, cfg.width - 2):
            cell = (x, y)
            if cfg.is_floor(cell):
                wx, wy, z = visual.centre(cell, 0.0)
                sc.part(th.accent).box_geo((wx, wy, z + 0.03), (step * 0.5, step * 0.18, 0.05))


@setpiece("vault")
def vault(sc, cfg, th, visual):
    """Ribs springing from both walls, so the chamber reads as a vaulted vault."""
    step = _cell_step(visual)
    span = (cfg.width - 1) * step
    for y in range(1, cfg.height - 1, 3):
        wy = visual.centre((0, y), 0.0)[1]
        z = cfg.level((0, y)) * STEP_HEIGHT
        for x in (0, cfg.width - 1):
            wx, _wy, lz = visual.centre((x, y), 0.0)
            inward = 1.0 if x == 0 else -1.0
            sc.part(th.pillar).frustum((wx + inward * step * 0.4, wy, lz),
                                       (0.7, 0.7, 0), (0.5, 0.5, 0), 6.4)
        sc.part(th.pillar_trim).box_geo((0.0, wy, z + 6.5), (span + step, 0.55, 0.5))
        sc.part(th.accent).box_geo((0.0, wy, z + 6.2), (span + step, 0.62, 0.12))
        sc.part('gold_glow').box_geo((0.0, wy, z + 6.75), (span * 0.8, 0.1, 0.06))


@setpiece("hex_plan")
def hex_plan(sc, cfg, th, visual):
    """The room's hexagonal plan written on the floor, with a pillar at the middle."""
    step = _cell_step(visual)
    cx, cy, cz = visual.centre(_mid(cfg), 0.0)
    for i in range(6):
        a = math.pi / 3 * i + math.pi / 6
        nx, ny = math.cos(a), math.sin(a)
        mx, my = cx + nx * step * 2.0, cy + ny * step * 2.0
        sc.part(th.accent).box_geo((mx, my, cz + 0.04), (step * 2.1, 0.28, 0.06), rot=a)
        for j in (-1, 0, 1):
            px = cx + nx * step * 2.0 + math.cos(a + math.pi / 2) * j * step * 0.7
            py = cy + ny * step * 2.0 + math.sin(a + math.pi / 2) * j * step * 0.7
            sc.part('bronze').box_geo((px, py, cz + 0.02), (0.22, 0.22, 0.04))
    sc.part('bronze').frustum((cx, cy, cz + 0.06), (step * 1.5, step * 1.5, 0), (step * 1.5, step * 1.5, 0), 0.12)
    sc.part(th.pillar).frustum((cx, cy, cz + 0.18), (1.5, 1.5, 0), (1.05, 1.05, 0), 3.2)
    sc.part(th.accent).box_geo((cx, cy, cz + 3.5), (1.4, 1.4, 0.2))
    sc.part('gold_glow').frustum((cx, cy, cz + 3.6), (1.2, 1.2, 0), (0.02, 0.02, 0), 1.2)
    sc.box_occluder((cx, cy, cz + 1.8), (1.4, 1.4, 3.6))


@setpiece("void")
def void(sc, cfg, th, visual):
    """Low parapets along the platforms, so the drop round them reads as a void."""
    for y in range(cfg.height):
        for x in range(cfg.width):
            cell = (x, y)
            if not cfg.is_floor(cell):
                continue
            wx, wy, z = visual.centre(cell, 0.0)
            for (dx, dy) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (x + dx, y + dy)
                if cfg.is_floor(nb) and cfg.level(nb) >= cfg.level(cell):
                    continue
                sc.part(th.pillar_trim).box_geo((wx + dx * 0.92, wy + dy * 0.92, z + 0.22),
                                                (1.9 if dy else 0.18, 0.18 if dy else 1.9, 0.44))
                sc.part('gold_glow').box_geo((wx + dx * 0.92, wy + dy * 0.92, z + 0.47),
                                             (1.9 if dy else 0.2, 0.2 if dy else 1.9, 0.05))


@setpiece("mirror_gallery")
def mirror_gallery(sc, cfg, th, visual):
    """Mirrors set into both long walls, facing each other down the corridor."""
    seen = set()
    for (cell, dx, dy) in edge_cells(cfg):
        if dx == 0 or cell in seen or (cell[1] % 2) == 0:
            continue
        seen.add(cell)
        wx, wy, z = visual.centre(cell, 0.0)
        mirror(sc, wx - dx * 0.55, wy, z, h=2.4, w=1.35,
               rot=math.pi / 2 if dx < 0 else -math.pi / 2)


@setpiece("garden")
def garden(sc, cfg, th, visual):
    """Planted terraces and hanging growth, so the tiers read as a garden."""
    for y in range(1, cfg.height - 1):
        for x in range(1, cfg.width - 1):
            cell = (x, y)
            if not cfg.is_floor(cell) or cell in cfg.obstacles:
                continue
            wx, wy, z = visual.centre(cell, 0.0)
            edge = False
            for (dx, dy) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (x + dx, y + dy)
                if cfg.is_floor(nb) and cfg.level(nb) < cfg.level(cell):
                    edge = True
            if not edge:
                continue
            sc.part('stone_grey').bevel_box((wx, wy, z + 0.18), (1.7, 1.7, 0.36), 0.04)
            plant(sc, wx, wy, z + 0.34, s=0.85)
            if (x + y) % 3 == 0:
                sc.part('plant_leaf' if False else th.accent).box_geo(
                    (wx, wy, z + 3.2), (0.1, 0.1, 5.6))
                for k in range(4):
                    sc.part(th.accent).box_geo((wx + 0.18, wy, z + 5.6 - k * 0.7),
                                               (0.35, 0.06, 0.1))


@setpiece("star_map")
def star_map(sc, cfg, th, visual):
    """The sky laid on the floor: stars, and the ring that reads them."""
    cx, cy, cz = visual.centre(_mid(cfg), 0.0)
    for cell in _ring(cfg, 2.2):
        wx, wy, z = visual.centre(cell, 0.0)
        sc.part(th.accent).box_geo((wx, wy, z + 0.03), (0.5, 0.5, 0.05), rot=0.78)
    for cell in _ring(cfg, 3.4):
        wx, wy, z = visual.centre(cell, 0.0)
        sc.part(th.accent).box_geo((wx, wy, z + 0.03), (0.24, 0.24, 0.05), rot=0.78)
    k = 0
    for y in range(1, cfg.height - 1):
        for x in range(1, cfg.width - 1):
            cell = (x, y)
            if not cfg.is_floor(cell):
                continue
            k += 1
            if (k * 5) % 3:
                continue
            wx, wy, z = visual.centre(cell, 0.0)
            sc.part('gold_glow').box_geo((wx, wy, z + 0.04),
                                         (0.30 + 0.10 * (k % 3), 0.30, 0.05), rot=k * 0.7)
            sc.part('gold_glow').box_geo((wx, wy, z + 0.05),
                                         (0.9 + 0.2 * (k % 2), 0.06, 0.04), rot=k * 0.7)
    sc.part('bronze').frustum((cx, cy, cz + 0.05), (2.0, 2.0, 0), (2.0, 2.0, 0), 0.1)
    for i in range(8):
        a = math.pi / 4 * i
        sc.part('gold_glow').box_geo((cx + math.cos(a) * 1.6, cy + math.sin(a) * 1.6, cz + 0.05),
                                     (3.2, 0.09, 0.05), rot=a)
    sc.part('bronze').frustum((cx, cy, cz + 0.05), (1.1, 1.1, 0), (1.1, 1.1, 0), 0.12)


@setpiece("colossal_faces")
def colossal_faces(sc, cfg, th, visual):
    """Rows of carved heads along every wall, brow, eyes, nose and mouth cut into them.

    Kept at head height rather than wall height: from the game camera, which stands
    only a few paces back inside a room this size, a head reads as a face and a
    wall-sized block reads as a wall.
    """
    for (cell, dx, dy) in edge_cells(cfg):
        along = cell[1] if dx else cell[0]
        if along % 2 != 1:
            continue
        wx, wy, z = visual.centre(cell, 0.0)
        rot = math.pi / 2 if dx else 0.0
        px = wx - dx * 0.75
        py = wy - dy * 0.75
        # skull, then the brow, the eyes, the nose and the mouth
        sc.part(th.pillar).bevel_box((px, py, z + 1.30), (1.55, 0.85, 2.10), 0.10, rot=rot)
        sc.part(th.pillar_trim).box_geo((px - dx * 0.34, py - dy * 0.34, z + 1.86),
                                        (1.35, 0.28, 0.30), rot=rot)
        for side in (-1, 1):
            ex = px - dx * 0.42 + (-dy * side * 0.38)
            ey = py - dy * 0.42 + (dx * side * 0.38)
            sc.part(th.wall_trim).box_geo((ex, ey, z + 1.56), (0.34, 0.22, 0.26), rot=rot)
            sc.part('gold_glow').box_geo((ex, ey, z + 1.52), (0.16, 0.16, 0.12), rot=rot)
        sc.part(th.pillar_trim).box_geo((px - dx * 0.44, py - dy * 0.44, z + 1.24),
                                        (0.26, 0.34, 0.46), rot=rot)
        sc.part(th.wall_trim).box_geo((px - dx * 0.40, py - dy * 0.40, z + 0.86),
                                      (0.72, 0.22, 0.16), rot=rot)
        sc.part(th.accent).box_geo((px - dx * 0.40, py - dy * 0.40, z + 2.44),
                                   (1.65, 0.5, 0.12), rot=rot)
        sc.box_occluder((px, py, z + 1.3), (1.55, 0.85, 2.1))


@setpiece("machinery")
def machinery(sc, cfg, th, visual):
    """Gears and drive shafts, so the room reads as a working machine."""
    step = _cell_step(visual)
    seen = set()
    for (cell, dx, dy) in edge_cells(cfg):
        if dx == 0 or cell in seen or (cell[1] % 3) != 1:
            continue
        seen.add(cell)
        if True:
            wx, wy, z = visual.centre(cell, 0.0)
            inward = 1.0 if dx > 0 else -1.0
            px = wx + inward * 0.7
            sc.part('bronze').frustum((px, wy, z + 2.2), (2.0, 2.0, 0), (2.0, 2.0, 0), 0.55,
                                      uvscale=0.6)
            for i in range(10):
                a = math.pi * 2 * i / 10
                sc.part('bronze').box_geo((px + math.cos(a) * 2.15, wy, z + 2.2 + math.sin(a) * 2.15),
                                          (0.42, 0.5, 0.42), rot=0.0)
            sc.part(th.pillar_trim).box_geo((px, wy, z + 2.2), (0.4, 0.9, 0.4))
            sc.part(th.accent).box_geo((px - inward * 0.5, wy, z + 0.6), (1.6, 0.5, 0.25))
            sc.box_occluder((px, wy, z + 2.2), (2.0, 0.8, 4.4))
    cx, cy, cz = visual.centre(_mid(cfg), 0.0)
    sc.part('stone_grey').frustum((cx, cy, cz), (1.6, 1.6, 0), (1.2, 1.2, 0), 0.4)
    sc.part('bronze').frustum((cx, cy, cz + 0.4), (0.9, 0.9, 0), (0.9, 0.9, 0), 5.0)
    for i in range(8):
        a = math.pi * 2 * i / 8
        sc.part('gold_glow').box_geo((cx + math.cos(a) * 0.95, cy + math.sin(a) * 0.95, cz + 3.2),
                                     (0.18, 0.18, 0.3))


@setpiece("flame_pit")
def flame_pit(sc, cfg, th, visual):
    """The pit at the middle of the chamber, ringed in bronze and lit."""
    step = _cell_step(visual)
    cx, cy, cz = visual.centre(_mid(cfg), 0.0)
    sc.part('stone_grey').frustum((cx, cy, cz), (step * 2.6, step * 2.6, 0), (step * 2.2, step * 2.2, 0), 0.35)
    sc.part('bronze').frustum((cx, cy, cz + 0.35), (step * 2.25, step * 2.25, 0), (step * 2.05, step * 2.05, 0), 0.22)
    sc.part('gold_glow').frustum((cx, cy, cz + 0.57), (step * 1.5, step * 1.5, 0), (step * 1.1, step * 1.1, 0), 0.12)
    for i in range(4):
        a = math.pi / 2 * i + math.pi / 4
        brazier(sc, cx + math.cos(a) * step * 1.9, cy + math.sin(a) * step * 1.9, cz, s=1.1, light=6.0)
    for cell in _ring(cfg, 3.2):
        wx, wy, z = visual.centre(cell, 0.0)
        sc.part(th.accent).box_geo((wx, wy, z + 0.04), (0.7, 0.3, 0.06))


@setpiece("sarcophagus")
def sarcophagus(sc, cfg, th, visual):
    """The burial itself: a sealed stone box at the middle and a shut inner door."""
    step = _cell_step(visual)
    cx, cy, cz = visual.centre(_mid(cfg), 0.0)
    sc.part('stone_grey').bevel_box((cx, cy, cz + 0.28), (step * 1.9, step * 3.4, 0.56), 0.06)
    sc.part('sandstone').bevel_box((cx, cy, cz + 0.78), (step * 1.6, step * 3.0, 0.44), 0.08)
    sc.part(th.accent).bevel_box((cx, cy, cz + 1.04), (step * 1.68, step * 3.1, 0.1), 0.04)
    sc.part('gold_glow').box_geo((cx, cy, cz + 1.12), (0.35, step * 1.4, 0.05))
    for side in (-1, 1):
        sc.part(th.pillar_trim).frustum((cx + side * step * 1.2, cy, cz),
                                        (0.6, 0.6, 0), (0.4, 0.4, 0), 2.2)
    sc.box_occluder((cx, cy, cz + 0.7), (step * 1.9, step * 3.4, 1.4))
    # the sealed room behind the exit: a stone door set in the far wall
    ex, ey, ez = visual.centre(cfg.exit_cell, 0.0)
    sc.part(th.wall_trim).box_geo((ex, ey, ez + 2.2), (step * 1.4, 0.35, 4.4))
    sc.part('gold_glow').box_geo((ex, ey, ez + 2.2), (0.12, 0.4, 3.2))
