"""A young explorer with an articulated walk cycle and an animated face."""
import math

from render.mats import Scene


def oval(scene, material, center, radii, segments=14):
    scene.part(material).sphere(center, 1, segments, max(7, segments // 2), squash=radii)


class Character:
    def __init__(self, game):
        self.game = game
        self.root = None
        self.parts = {}
        self.phase = 0.0
        self.elapsed = 0.0
        self.speed_blend = 0.0
        self.facing = 0.0

    def _attach(self, scene, parent, position=(0, 0, 0)):
        node = scene.build(parent, self.game.shader, self.game.tex, ao=False)
        node.setPos(*position)
        self.parts[scene.name] = node
        return node

    def build(self, parent=None):
        self.destroy()
        self.root = (parent or self.game.root).attachNewNode("young-explorer")
        self.facing = 0.0
        self.speed_blend = 0.0
        self.root.setH(180)
        shadow = Scene("contact")
        shadow.part("shadow").quad((-.53, -.41, .055), (.53, -.41, .055),
                                   (.53, .41, .055), (-.53, .41, .055),
                                   (0, 0, 1), ((0, 0), (1, 0), (1, 1), (0, 1)))
        self._attach(shadow, self.root)
        torso = Scene("body")
        oval(torso, "denim", (0, 0, .655), (.235, .158, .145))
        oval(torso, "jacket", (0, 0, .886), (.235, .17, .302), 22)
        torso.part("jacket").cylinder((0, 0, .77), .208, .155, 20, r_top=.193)
        torso.part("trim").cylinder((0, 0, .71), .211, .036)
        torso.part("skin").cylinder((0, 0, 1.166), .106, .17)
        for side in (-1, 1):
            oval(torso, "strap", (side * .153, -.107, .934), (.038, .044, .184))
            torso.part("gold").bevel_box((side * .153, -.15, .905), (.06, .025, .053), .008)
        # A folded neckerchief with a sun clasp, and a canvas day pack.
        torso.part("scarf").torus((0, 0, 1.104), .164, .056, 26, 9)
        oval(torso, "scarf", (0, -.164, 1.033), (.083, .045, .105))
        oval(torso, "gold_glow", (0, -.208, 1.057), (.037, .016, .037))
        torso.part("strap").bevel_box((0, .195, .889), (.417, .219, .435), .07)
        torso.part("canvas").bevel_box((0, .296, .846), (.347, .106, .235), .033)
        torso.part("scarf").bevel_box((0, .297, 1.003), (.398, .109, .132), .036)
        torso.part("gold").torus((0, .357, .874), .073, .014, 20, 7, axis="y")
        oval(torso, "cyan_soft", (0, .357, .874), (.055, .012, .055))
        body = self._attach(torso, self.root)
        self._build_head(body)
        for side in (-1, 1):
            self._build_limbs(body, side)
        return self.root

    def _build_head(self, body):
        face = Scene("head")
        oval(face, "skin", (0, 0, 0), (.341, .314, .343), 32)
        oval(face, "nose", (0, -.316, -.083), (.036, .037, .03))
        for side in (-1, 1):
            oval(face, "skin", (side * .331, .002, -.043), (.068, .061, .091))
            oval(face, "nose", (side * .353, -.046, -.043), (.034, .017, .055))
            oval(face, "hair", (side * .124, -.287, .071), (.069, .017, .015))
            for i in range(3):
                x = .159 + i * .021
                z = -.115 + (i % 2) * .016
                y = -.314 * math.sqrt(1 - (x / .341) ** 2 - (z / .343) ** 2)
                oval(face, "freckle", (side * x, y, z), (.007, .006, .007), 8)
        for i in range(-6, 7):
            x = i * .012
            z = -.17 + .024 * (i / 6) ** 2
            y = -.314 * math.sqrt(1 - (x / .341) ** 2 - (z / .343) ** 2)
            oval(face, "smile", (x, y - .003, z), (.01, .008, .01), 8)
        # The hairline dips behind the ears and rises above the eyebrows.
        oval(face, "hair", (0, .063, .153), (.364, .334, .278), 22)
        for i in range(15):
            angle = math.tau * i / 15
            x, y = .296 * math.sin(angle), -.274 * math.cos(angle)
            z = .141 + .112 * math.cos(angle) + .023 * math.sin(3 * angle)
            radius = .103 + .018 * math.sin(5 * angle)
            oval(face, "curls" if i % 3 == 0 else "hair", (x, y, z),
                 (radius, radius, radius * 1.14))
        for i in range(8):
            angle = math.tau * i / 8
            oval(face, "curls" if i % 2 else "hair",
                 (.174 * math.sin(angle), .024 + .173 * math.cos(angle), .341 + .025 * math.sin(3 * angle)),
                 (.14, .14, .117))
        oval(face, "hair", (0, 0, .39), (.139, .154, .104))
        head = self._attach(face, body, (0, 0, 1.465))
        eyes = Scene("eyes")
        for side in (-1, 1):
            x = side * .12
            oval(eyes, "cream", (x, -.288, 0), (.065, .028, .078), 20)
            oval(eyes, "iris", (x, -.312, 0), (.047, .014, .062), 18)
            oval(eyes, "hair", (x, -.323, .003), (.029, .009, .045))
            oval(eyes, "white", (x - .014, -.332, .027), (.013, .005, .015))
        self._attach(eyes, head, (0, 0, -.032))

    def _build_limbs(self, body, side):
        suffix = "_l" if side < 0 else "_r"
        arm = Scene("arm" + suffix)
        oval(arm, "jacket", (0, 0, -.067), (.10, .108, .137))
        arm.part("trim").cylinder((0, 0, -.155), .088, .032)
        oval(arm, "skin", (0, 0, -.21), (.071, .073, .123))
        shoulder = self._attach(arm, body, (side * .245, 0, 1.006))
        shoulder.setR(-side * 8)
        hand = Scene("hand" + suffix)
        oval(hand, "skin", (0, 0, -.092), (.066, .067, .137))
        oval(hand, "skin", (0, -.011, -.212), (.083, .087, .095))
        oval(hand, "skin", (-side * .044, -.068, -.18), (.038, .043, .052))
        if side == 1:
            hand.part("strap").cylinder((0, 0, -.129), .075, .052)
            oval(hand, "cyan_soft", (.073, 0, -.129), (.014, .039, .033))
        self._attach(hand, shoulder, (0, 0, -.254))
        leg = Scene("leg" + suffix)
        oval(leg, "denim", (0, 0, -.1), (.119, .131, .171))
        leg.part("denim").cylinder((0, 0, -.185), .115, .121)
        leg.part("lapis").cylinder((0, 0, -.241), .12, .042)
        thigh = self._attach(leg, body, (side * .126, 0, .639))
        shin = Scene("shin" + suffix)
        oval(shin, "skin", (0, 0, -.071), (.085, .089, .157))
        shin.part("cream").cylinder((0, 0, -.184), .085, .106)
        shin.part("scarf").bevel_box((0, -.049, -.267), (.212, .322, .145), .05)
        shin.part("cream").bevel_box((0, -.055, -.329), (.223, .335, .055), .022)
        for y in (-.084, -.127):
            shin.part("cream").bevel_box((0, y, -.195), (.121, .023, .018), .006)
        self._attach(shin, thigh, (0, 0, -.283))

    def destroy(self):
        if self.root is not None:
            self.root.removeNode()
        self.root = None
        self.parts = {}

    def update(self, dt, moving, running, facing):
        if self.root is None:
            return
        self.elapsed += dt
        self.speed_blend += (float(moving) - self.speed_blend) * min(1, dt * 10)
        stride = self.speed_blend
        self.phase += dt * (12 if running else 8.4) * stride
        swing = math.sin(self.phase) * stride
        for side, suffix in ((1, "_l"), (-1, "_r")):
            self.parts["leg" + suffix].setP(side * swing * (38 if running else 27))
            lift = max(0, side * math.cos(self.phase)) * stride
            self.parts["shin" + suffix].setP(lift * (46 if running else 29))
            self.parts["arm" + suffix].setP(-side * swing * (43 if running else 27))
            self.parts["hand" + suffix].setP(-12 - stride * (43 if running else 16))
        bob = abs(math.sin(self.phase)) * .048 * stride
        self.parts["body"].setZ(bob + .008 * (1 - stride) * math.sin(self.elapsed * 3))
        self.parts["body"].setH(swing * 6)
        self.parts["head"].setH(5 * math.sin(self.elapsed * 1.3) - swing * 4)
        self.parts["head"].setP(-3 + 2 * math.sin(self.elapsed * 2.4))
        blink = abs(self.elapsed % 3.7 - 2.8)
        self.parts["eyes"].setSz(max(.05, min(1, blink / .083)))
        delta = (facing - self.facing + 180) % 360 - 180
        self.facing += delta * min(1, dt * 12)
        self.root.setH(180 - self.facing)
