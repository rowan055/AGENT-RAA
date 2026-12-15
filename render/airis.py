"""A.I.R.I.S. - the pharaoh-cat companion. One skeleton, four era identities."""
import math
from .mats import Scene
from .mesh import vnorm

TAU = math.pi * 2


class Cat:
    """Builds in local space (faces -Y, origin on the floor), then places the node."""
    def __init__(self, pos=(0, 0, 0), hpr=(0, 0, 0), s=1.0, name='airis'):
        self.sc = Scene(name)
        self.pos = pos; self.hpr = hpr; self.s = s

    def add(self, game, parent=None):
        node = self.sc.build(parent or game.root, game.shader, game.tex, ao_kw=dict(cell=0.12, radius=0.55, strength=0.7))
        node.setPos(*self.pos); node.setHpr(*self.hpr); node.setScale(self.s)
        return node

    # helpers ------------------------------------------------------------
    def box(self, mat, c, size, b=0.03, rot=0.0):
        self.sc.part(mat).bevel_box(c, size, b, rot)

    def sph(self, mat, c, r, seg=14, rings=8, squash=(1, 1, 1)):
        self.sc.part(mat).sphere(c, r, seg, rings, squash=squash)

    def cyl(self, mat, c, r, h, seg=12, rot=0.0):
        self.sc.part(mat).cylinder(c, r, h, seg, rot)

    def tor(self, mat, c, R, r, seg=20, sides=8, axis='z'):
        self.sc.part(mat).torus(c, R, r, seg, sides, axis=axis)

    def quad(self, mat, pts, n):
        self.sc.part(mat).quad(*pts, n, ((0, 0), (1, 0), (1, 1), (0, 1)))

    # body ---------------------------------------------------------------
    def body(self, main='gold', dark='lapis', light='sandstone', eye=(0.4, 0.9, 1.0), pose='sit'):
        rise = 0.32 if pose == 'float' else 0.0
        B, D, L = main, dark, light
        # haunches and chest: tapered blocks, wider at the base
        self.sc.part(B).frustum((0, 0.10, 0.26 + rise), (0.50, 0.58, 0), (0.44, 0.52, 0), 0.52) if False else None
        self.box(B, (0, 0.10, 0.27 + rise), (0.48, 0.56, 0.54), 0.10)
        self.box(B, (0, -0.12, 0.46 + rise), (0.40, 0.34, 0.50), 0.09)
        self.box(L, (0, -0.255, 0.44 + rise), (0.24, 0.10, 0.34), 0.05)   # chest plate
        self.box(B, (0, -0.09, 0.705 + rise), (0.26, 0.25, 0.14), 0.05)   # neck
        hz = 0.87 + rise
        # head: rounded box, slightly deeper than wide
        self.box(B, (0, -0.10, hz), (0.42, 0.36, 0.32), 0.08)
        self.box(B, (0, -0.245, hz - 0.075), (0.22, 0.13, 0.15), 0.04)    # muzzle
        self.box(D, (0, -0.315, hz - 0.055), (0.06, 0.04, 0.05), 0.012)   # nose
        # brow ridge + eyes
        for sx in (-1, 1):
            self.box(B, (sx * 0.105, -0.235, hz + 0.085), (0.16, 0.10, 0.05), 0.02)
            self.sph('gold_glow', (sx * 0.108, -0.285, hz + 0.015), 0.040, 12, 8, squash=(1.0, 0.40, 0.85))
            self.box('dark', (sx * 0.108, -0.297, hz + 0.015), (0.016, 0.012, 0.055), 0.004)
        # ears: tall triangular prisms, tilted outward
        for sx in (-1, 1):
            self.sc.part(B).extrude([(-0.085, 0), (0.085, 0), (0.0, 0.22)], -0.035, 0.035, plane='xz',
                                    offset=(sx * 0.15, -0.06, hz + 0.15))
            self.sc.part(D).extrude([(-0.045, 0.02), (0.045, 0.02), (0.0, 0.14)], -0.014, 0.014, plane='xz',
                                    offset=(sx * 0.15, -0.095, hz + 0.15))
        if pose != 'float':
            for sx in (-1, 1):
                self.box(B, (sx * 0.14, -0.185, 0.22), (0.135, 0.155, 0.44), 0.04)
                self.box(L, (sx * 0.14, -0.225, 0.055), (0.165, 0.23, 0.11), 0.03)
                self.box(B, (sx * 0.195, 0.235, 0.065), (0.17, 0.25, 0.12), 0.03)
        else:
            for sx in (-1, 1):
                self.box(B, (sx * 0.15, -0.16, 0.34 + rise * 0.5), (0.14, 0.17, 0.22), 0.06)
        self.tail(B, D, rise)
        # collar: wide flat ring
        self.sc.part(D).torus((0, -0.10, 0.745 + rise), 0.175, 0.05, 22, 8)
        return rise, hz

    def tail(self, B, D, rise, energy=False):
        n = 9
        pts = []
        for i in range(n):
            t = i / (n - 1.0)
            x = 0.02 + 0.20 * math.sin(t * 2.0)
            y = 0.34 + 0.16 * t
            z = 0.12 + (0.74 + rise) * t - 0.04 * t * t
            pts.append((x, y, z))
            r = 0.075 - 0.042 * t
            if energy:
                self.sph('cyan', (x, y, z), r * 0.75, 8, 6)
            else:
                self.box(B, (x, y, z), (r * 2, r * 2, r * 2.1), 0.02)
        return pts


def egypt(game, pos, hpr=(0, 0, 0), s=1.0, pose='sit', parent=None):
    c = Cat(pos, hpr, s, 'airis_egypt')
    rise, hz = c.body('gold', 'lapis', 'sandstone', pose=pose)
    # nemes: cap over the head, lappets down the sides of the neck
    c.box('lapis', (0, -0.065, hz + 0.115), (0.43, 0.385, 0.10), 0.035)
    c.box('gold', (0, -0.065, hz + 0.168), (0.437, 0.39, 0.035), 0.015)
    for sx in (-1, 1):
        c.box('lapis', (sx * 0.215, 0.015, hz - 0.13), (0.075, 0.30, 0.36), 0.03)
        for k in range(3):
            c.box('gold', (sx * 0.216, -0.07 + k * 0.085, hz - 0.13), (0.08, 0.03, 0.36), 0.008)
    # uraeus cobra on the brow
    c.box('gold', (0, -0.245, hz + 0.135), (0.05, 0.05, 0.11), 0.015)
    c.sph('gold', (0, -0.255, hz + 0.20), 0.035, 8, 6)
    # pectoral + ankh pendant
    c.box('gold', (0, -0.285, 0.60), (0.26, 0.04, 0.16), 0.02)
    c.box('lapis', (0, -0.30, 0.60), (0.16, 0.02, 0.09), 0.01)
    c.box('gold', (0, -0.305, 0.47), (0.07, 0.03, 0.11), 0.01)
    c.tor('gold', (0, -0.31, 0.525), 0.032, 0.011, 12, 6, axis='y')
    # gold leg bands + tail rings
    for sx in (-1, 1):
        c.tor('gold', (sx * 0.145, -0.20, 0.30), 0.085, 0.02, 12, 6)
    return c.add(game, parent)


def greek(game, pos, hpr=(0, 0, 0), s=1.0, pose='stand', parent=None):
    c = Cat(pos, hpr, s, 'airis_greek')
    rise, hz = c.body('marble', 'bronze', 'cream', pose=pose)
    # laurel wreath
    for i in range(16):
        a = TAU * i / 16
        px = 0.215 * math.cos(a); py = -0.12 + 0.20 * math.sin(a)
        pz = hz + 0.135 + 0.02 * math.sin(a * 3)
        c.sph('leaf_dark', (px, py, pz), 0.032, 6, 5, squash=(1.7, 0.8, 1.0))
    c.tor('bronze', (0, -0.12, hz + 0.135), 0.215, 0.012, 20, 6)
    # toga drape
    c.quad('cream', [(-0.05, -0.30, 0.62), (0.26, -0.12, 0.66), (0.30, 0.10, 0.24), (-0.02, -0.22, 0.20)],
           vnorm((0.55, -0.8, 0.1)))
    # bronze collar band with key motif
    c.tor('bronze', (0, -0.09, 0.70), 0.19, 0.03, 22, 8)
    # scroll at the paw
    c.cyl('cream', (0.30, -0.30, 0.10), 0.055, 0.30, 10, rot=math.pi / 2)
    c.cyl('bronze', (0.30, -0.30, 0.10), 0.038, 0.32, 8, rot=math.pi / 2)
    return c.add(game, parent)


def islamic(game, pos, hpr=(0, 0, 0), s=1.0, pose='sit', parent=None):
    c = Cat(pos, hpr, s, 'airis_islamic')
    rise, hz = c.body('cream', 'turquoise', 'cream', pose=pose)
    # brass astrolabe behind the head
    for (R, r) in ((0.32, 0.022), (0.24, 0.012), (0.17, 0.010)):
        c.tor('gold', (0, -0.02, hz + 0.06), R, r, 26, 8, axis='y')
    c.tor('gold', (0, -0.02, hz + 0.06), 0.32, 0.016, 26, 8, axis='z')
    for i in range(8):
        a = TAU * i / 8
        c.sph('gold', (0.32 * math.cos(a), -0.02, hz + 0.06 + 0.32 * math.sin(a)), 0.018, 6, 5)
    # turquoise tile bands
    c.tor('turquoise', (0, -0.09, 0.70), 0.19, 0.032, 22, 8)
    for sx in (-1, 1):
        c.tor('turquoise', (sx * 0.145, -0.20, 0.32), 0.085, 0.018, 12, 6)
    # eight-point star pendant
    c.box('gold', (0, -0.30, 0.56), (0.13, 0.03, 0.13), 0.008, rot=math.pi / 4)
    c.box('gold', (0, -0.302, 0.56), (0.10, 0.03, 0.10), 0.008)
    # crescent on the brow
    c.tor('gold', (0, -0.245, hz + 0.145), 0.055, 0.014, 16, 6, axis='y')
    # lantern at the tail tip
    c.cyl('gold', (0.16, 0.46, 0.80), 0.02, 0.14, 6)
    c.sph('gold_glow', (0.16, 0.46, 0.70), 0.055, 8, 6)
    return c.add(game, parent)


def final(game, pos, hpr=(0, 0, 0), s=1.0, pose='float', parent=None):
    c = Cat(pos, hpr, s, 'airis_final')
    rise, hz = c.body('basalt', 'gold', 'basalt_dark', pose=pose)
    # dark-gold nemes
    c.box('gold', (0, -0.10, hz + 0.13), (0.47, 0.41, 0.11), 0.04)
    for sx in (-1, 1):
        c.box('gold', (sx * 0.22, -0.09, hz - 0.15), (0.10, 0.35, 0.42), 0.035)
    # glowing inscription strips
    for sx in (-1, 1):
        c.box('cyan', (sx * 0.145, -0.335, 0.42 + rise), (0.035, 0.02, 0.26), 0.006)
        c.box('cyan', (sx * 0.145, -0.335, 0.42 + rise), (0.09, 0.018, 0.02), 0.004)
    c.box('cyan', (0, -0.335, 0.60 + rise), (0.20, 0.02, 0.025), 0.004)
    # pauldrons
    for sx in (-1, 1):
        c.sph('gold', (sx * 0.245, -0.10, 0.60 + rise), 0.11, 10, 6, squash=(1, 1.1, 0.55))
    # glowing core
    c.sph('cyan', (0, -0.30, 0.44 + rise), 0.055, 10, 7)
    # energy tail glow
    for i in range(3):
        c.sph('cyan', (0.10 + 0.05 * i, 0.44, 0.55 + 0.16 * i), 0.05 - 0.01 * i, 8, 6)
    return c.add(game, parent)
