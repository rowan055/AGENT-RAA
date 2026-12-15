"""Builds the 3D appearance of a Main Hall or a puzzle room from its RoomConfig.

This is the visual half of the architecture (README 12.1, RoomVisualManager). It
knows nothing about whether a puzzle is solved: it is told the current puzzle state
and draws it. Static architecture is built once; everything that changes during
play (beam, shadow, symbol states, mirror faces, door seam) is rebuilt or rotated
on request, so a mirror turn costs a few milliseconds and not a scene rebuild.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from panda3d.core import CardMaker, NodePath, Point2, Point3, TextNode, TransparencyAttrib, Vec4

from puzzle.state import (Cell, DIR_VECTORS, EAST, FACE_BACKSLASH, FACE_EDGE_H, FACE_EDGE_V,
                          FACE_SLASH, NORTH, RoomLayout, SOUTH, STEP_HEIGHT, WEST)
from render import airis, emblems, mats, props
from render.mesh import rotz
from render.mats import Scene

UNMERGED = False   # diagnostic only: build one GeomNode per triangle

TILE = 2.0
WALL_HEIGHT = 11.0
BEAM_Z = 0.10
SHADOW_Z = 0.03

# Which way the mirror's reflecting plane points, in degrees of yaw, per face.
FACE_YAW = {FACE_SLASH: 45.0, FACE_BACKSLASH: 135.0, FACE_EDGE_H: 0.0, FACE_EDGE_V: 90.0}


@dataclass(frozen=True)
class Theme:
    floor: str
    floor_alt: str
    wall: str
    wall_trim: str
    pillar: str
    pillar_trim: str
    ceiling_light: Tuple[float, float, float]
    sun: Tuple[float, float, float]
    ambient: float
    sky: Tuple[float, float, float]
    ground: Tuple[float, float, float]
    fog: Tuple[float, float, float]
    fog_near: float
    fog_far: float
    beam_colour: Tuple[float, float, float]
    era_marker: str
    frieze: str = "paint"
    accent: str = "gold"
    cornice: str = ""        # the proud lip under the ceiling; wall_trim if empty
    relief: str = "dark"     # the groove that frames each carved wall panel
    dado: str = ""           # skirting along the wall base; pillar_trim if empty
    relief_face: str = ""    # the raised face of a carved wall panel; wall if empty
    relief_frame: str = ""   # the inlaid border round that face; accent if empty


THEMES: Dict[str, Theme] = {
    "sandstone": Theme(
        floor="sandfloor", floor_alt="stonetile", wall="sandstone", wall_trim="sandstone_dark",
        pillar="sandstone_dark", pillar_trim="sand_carve", ceiling_light=(1.0, 0.86, 0.62),
        sun=(1.0, 0.93, 0.80), ambient=0.42, sky=(0.42, 0.40, 0.36), ground=(0.22, 0.17, 0.12),
        fog=(0.10, 0.09, 0.07), fog_near=22.0, fog_far=62.0, beam_colour=(1.0, 0.82, 0.45),
        era_marker="ankh", frieze="paint", accent="gold",
        relief_face="sand_relief", relief_frame="sandstone_dark"),
    "marble": Theme(
        floor="marblefloor", floor_alt="stonetile", wall="marble", wall_trim="bronze",
        pillar="marble", pillar_trim="greekkey", ceiling_light=(0.72, 0.84, 1.0),
        sun=(0.86, 0.89, 0.94), ambient=0.34, sky=(0.40, 0.48, 0.62), ground=(0.20, 0.22, 0.26),
        fog=(0.08, 0.10, 0.14), fog_near=24.0, fog_far=70.0, beam_colour=(0.80, 0.92, 1.0),
        era_marker="star8", frieze="paint", accent="bronze",
        relief_face="marble_relief", relief_frame="bronze"),
    "basalt": Theme(
        floor="basalt", floor_alt="basalt", wall="basalt_wall", wall_trim="gold",
        pillar="basalt_dark", pillar_trim="glowhiero", ceiling_light=(0.55, 0.85, 1.0),
        sun=(0.55, 0.70, 0.95), ambient=0.52, sky=(0.30, 0.36, 0.48), ground=(0.11, 0.13, 0.19),
        fog=(0.03, 0.04, 0.06), fog_near=14.0, fog_far=46.0, beam_colour=(0.55, 0.90, 1.0),
        era_marker="triangle", frieze="basalt_dark", accent="gold_glow",
        cornice="basalt_dark", relief="dark", dado="basalt_dark", relief_face="basalt_relief", relief_frame="gold"),
}


def theme_for(name: str) -> Theme:
    return THEMES.get(name, THEMES["sandstone"])


# --------------------------------------------------------------------------- geometry helpers
def cell_centre(layout, cell: Cell) -> Tuple[float, float]:
    x = (cell[0] - (layout.width - 1) / 2.0) * TILE
    y = (cell[1] - (layout.height - 1) / 2.0) * TILE
    return x, y


def cell_to_world(layout, cell: Cell, z: float = 0.0) -> Tuple[float, float, float]:
    x, y = cell_centre(layout, cell)
    return x, y, z


def world_to_cell(layout, x: float, y: float) -> Cell:
    cx = int(round(x / TILE + (layout.width - 1) / 2.0))
    cy = int(round(y / TILE + (layout.height - 1) / 2.0))
    return cx, cy


class RoomVisual:
    """Owns the nodes for one hall or room."""

    def __init__(self, game, config):
        self.game = game
        self.config = config
        self.layout = config.to_layout() if config.kind == "room" else None
        self.theme = theme_for(config.theme)
        self.root: Optional[NodePath] = None
        self.static_root: Optional[NodePath] = None
        self.dynamic_root: Optional[NodePath] = None
        self.mirror_nodes: Dict[str, NodePath] = {}
        self.symbol_nodes: Dict[str, NodePath] = {}
        self.object_nodes: Dict[str, NodePath] = {}
        self.door_node: Optional[NodePath] = None
        self.beam_node: Optional[NodePath] = None
        self.shadow_node: Optional[NodePath] = None
        self.hall_door_nodes: Dict[str, NodePath] = {}
        self.elapsed = 0.0
        self.hint_cell = None
        self._built = False

    # ------------------------------------------------------------------ layout maths
    def centre(self, cell: Cell, z: float = 0.0):
        return cell_to_world(self.config, cell, z)

    def to_cell(self, x: float, y: float) -> Cell:
        return world_to_cell(self.config, x, y)

    def level_z(self, cell: Cell) -> float:
        """World z of the floor on this cell: the room's height map times the step."""
        return self.config.level(cell) * STEP_HEIGHT

    # ------------------------------------------------------------------ build
    def build(self) -> NodePath:
        if self._built:
            return self.root
        cfg = self.config
        self.root = self.game.root.attachNewNode("room_%s" % cfg.room_id)
        self.static_root = self.root.attachNewNode("static")
        self.dynamic_root = self.root.attachNewNode("dynamic")
        self._build_static()
        if cfg.kind == "room":
            self._build_interactives()
        else:
            self._build_hall_doors()
        companion = {1: airis.egypt, 2: airis.greek, 3: airis.final}[cfg.era]
        self.cat = companion(self.game, (0, 0, 0), s=0.75, parent=self.dynamic_root)
        ring = Scene("guide")
        ring.part("cyan").torus((0, 0, .07), .81, .045, 36, 6)
        for index in range(4):
            angle = index * math.pi / 2
            ring.part("gold_glow").sphere((.81 * math.cos(angle), .81 * math.sin(angle), .07),
                                           .085, 8, 6)
        self.guide = ring.build(self.dynamic_root, self.game.shader, self.game.tex, ao=False)
        self.guide.hide()
        self.map_labels = self.dynamic_root.attachNewNode("map-labels")
        self.map_labels.hide()
        marker = Scene("player-marker")
        marker.part("cyan").torus((0, 0, .1), .61, .065, 36, 8)
        for x, y in [(0, .87), (-.105, .755), (.105, .755)]:
            marker.part("gold_glow").sphere((x, y, .1), .11, 10, 6)
        self.marker = marker.build(self.map_labels, self.game.shader, self.game.tex, ao=False)
        self.map_floor = None
        for spec in (*cfg.mirrors, *cfg.symbols):
            self._map_label(spec.cell, spec.id)
        for index, door in enumerate(cfg.doors, 1):
            self._map_label(door.cell, "Door %d" % index)
        if self.layout:
            self._map_label(cfg.exit_cell, "EXIT")
        self.platform_labels = {spec.id: self._map_label(spec.cell, spec.id) for spec in cfg.objects}
        self._built = True
        return self.root

    def _map_label(self, cell, title):
        label = TextNode(title)
        label.setText(title)
        label.setAlign(TextNode.ACenter)
        label.setTextColor(1, .91, .68, 1)
        label.setCardColor(.025, .044, .08, .95)
        label.setCardAsMargin(.19, .19, .09, .09)
        label.setCardDecal(True)
        node = self.map_labels.attachNewNode(label)
        node.setP(-90)
        node.setScale(.55)
        node.setPos(*cell_centre(self.config, cell), 14)
        node.setY(node.getY() - (.16 if self.config.kind == "hall" else .83))
        return node

    def set_overhead(self, enabled):
        if not enabled:
            self.map_labels.hide()
            self.static_root.show()
            return
        if self.map_floor is None:
            board = Scene("play_board")
            for cell in self.config.floor_cells():
                x, y = cell_centre(self.config, cell)
                z = self.level_z(cell)
                material = "lapis" if cell in self.config.obstacles else self.theme.floor
                board.part(material).bevel_box((x, y, z - .1), (1.96, 1.96, .2), .045)
            for door in self.config.doors:
                x, y = cell_centre(self.config, door.cell)
                board.part("gold_glow").torus((x, y, 1), .87, .05, 32, 6)
            self.map_floor = board.build(self.map_labels, self.game.shader, self.game.tex, ao=False)
        self.static_root.hide()
        self.map_labels.show()

    def highlight(self, cell):
        self.hint_cell = cell
        if cell is None:
            self.guide.hide()
            return
        x, y = cell_centre(self.config, cell)
        self.guide.setPos(x, y, self.level_z(cell) + .16)
        self.guide.show()

    def cat_hit(self, px, py):
        lens = self.game.cam.node().getLens()
        width, height = self.game.win.getXSize(), self.game.win.getYSize()
        centre = Point2()
        edge = Point2()
        point = self.game.cam.getRelativePoint(self.cat, Point3(0, 0, .69))
        if not lens.project(point, centre):
            return False
        if not lens.project(point + Point3(.72 * self.cat.getScale().x, 0, 0), edge):
            return False
        radius = max(28, abs(edge.x - centre.x) * width / 2)
        x, y = (centre.x + 1) * width / 2, (1 - centre.y) * height / 2
        return math.hypot(px - x, py - y) <= radius

    def animate(self, dt, player, camera, overhead):
        self.elapsed += dt
        t = self.elapsed
        if self.hint_cell is not None:
            self.guide.setH(48 * t)
            self.guide.setScale(1 + .07 * math.sin(4 * t))
        if overhead:
            self.marker.setPos(player.x, player.y, player.z + .1)
            self.marker.setH(-player.facing)
            width, height = self.game.cam.node().getLens().getFilmSize()
            self.cat.setScale(.143 * height)
            self.cat.setPos(-.346 * width, -.064 * height + .007 * height * math.sin(2.6 * t), 4)
            self.cat.setHpr(0, -80, 4 * math.sin(t * 2))
            return
        self.cat.setScale(.75)
        forward, right = camera.basis()
        x = player.x + 1.44 * right[0] + .35 * forward[0]
        y = player.y + 1.44 * right[1] + .35 * forward[1]
        if not self.config.is_floor(self.to_cell(x, y)):
            x, y = player.x - right[0], player.y - right[1]
        z = player.z + 1.13
        if self.hint_cell is not None:
            gx, gy = cell_centre(self.config, self.hint_cell)
            dx, dy = gx - player.x, gy - player.y
            distance = math.hypot(dx, dy)
            if distance > 1.5:
                reach = min(distance - .85, 2.1) / distance
                tx, ty = player.x + dx * reach, player.y + dy * reach
                if self.config.is_floor(self.to_cell(tx, ty)):
                    x, y = tx, ty
                    z = max(player.z, self.level_z(self.to_cell(x, y))) + 1.32
        self.cat.setPos(x, y, z + .10 * math.sin(t * 2.6))
        self.cat.setHpr(-camera.yaw - 12 + 8 * math.sin(t * 1.6), -12, 4 * math.sin(2 * t))

    def destroy(self) -> None:
        if self.root is not None:
            self.root.removeNode()
        self.root = None
        self.static_root = None
        self.dynamic_root = None
        self.mirror_nodes = {}
        self.symbol_nodes = {}
        self.object_nodes = {}
        self.hall_door_nodes = {}
        self.door_node = None
        self.beam_node = None
        self.shadow_node = None
        self._built = False

    # ------------------------------------------------------------------ static architecture
    def _build_static(self) -> None:
        cfg, th = self.config, self.theme
        sc = Scene("arch")
        half = TILE * 0.5
        # floor: one quad per cell, alternating materials for a tiled read
        for (x, y) in cfg.floor_cells():
            wx, wy = cell_centre(cfg, (x, y))
            z = self.level_z((x, y))
            mat = th.floor if (x + y) % 2 == 0 else th.floor_alt
            sc.part(mat).quad((wx - half, wy - half, z), (wx + half, wy - half, z),
                              (wx + half, wy + half, z), (wx - half, wy + half, z),
                              (0, 0, 1), ((0, 0), (1, 0), (1, 1), (0, 1)))
        self._build_steps(sc)
        # walls: merge runs along x to keep the vertex count sane
        for y in range(cfg.height):
            run_start = None
            for x in range(cfg.width + 1):
                solid = (x, y) in cfg.walls and x < cfg.width
                if solid and run_start is None:
                    run_start = x
                elif not solid and run_start is not None:
                    x0, x1 = run_start, x - 1
                    wx0 = (x0 - (cfg.width - 1) / 2.0) * TILE - half
                    wx1 = (x1 - (cfg.width - 1) / 2.0) * TILE + half
                    wy = (y - (cfg.height - 1) / 2.0) * TILE
                    # the run stands on the highest floor it borders, so a raised
                    # terrace never leaves a gap under its own wall
                    base = 0.0
                    for rx in range(x0, x1 + 1):
                        for (vx, vy) in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                            nb = (rx + vx, y + vy)
                            if cfg.is_floor(nb):
                                base = max(base, self.level_z(nb))
                    sc.part(th.wall).box_geo(((wx0 + wx1) / 2.0, wy, base + WALL_HEIGHT / 2.0),
                                             (wx1 - wx0, TILE, WALL_HEIGHT))
                    sc.box_occluder(((wx0 + wx1) / 2.0, wy, base + WALL_HEIGHT / 2.0),
                                    (wx1 - wx0, TILE, WALL_HEIGHT))
                    # a painted band along the top of every wall run: stone for the
                    # band itself, with a thin accent fillet above it, so the wall top
                    # reads as masonry from the room and never as a lit slab from above
                    sc.part(th.wall).box_geo(((wx0 + wx1) / 2.0, wy, base + WALL_HEIGHT - 0.35),
                                             (wx1 - wx0, TILE * 0.98, 0.30))
                    sc.part(th.wall_trim).box_geo(((wx0 + wx1) / 2.0, wy, base + WALL_HEIGHT - 0.17),
                                                  (wx1 - wx0, TILE * 0.99, 0.05))
                    # coping over the top: the camera looks down into the room, so the
                    # wall tops are in frame and must read as stone, not as a lit slab
                    sc.part(th.wall).box_geo(((wx0 + wx1) / 2.0, wy, base + WALL_HEIGHT + 0.04),
                                             (wx1 - wx0, TILE * 1.02, 0.08))
                    run_start = None
        # pillars and statues
        for cell in cfg.obstacles:
            wx, wy = cell_centre(cfg, cell)
            self._column(sc, wx, wy, th, z0=self.level_z(cell))
            sc.box_occluder((wx, wy, self.level_z(cell) + WALL_HEIGHT * 0.45),
                            (TILE * 0.8, TILE * 0.8, WALL_HEIGHT * 0.9))
        self._dress(sc)
        self._setpiece(sc)
        # the exit door of a puzzle room is part of the architecture
        if cfg.kind == "room":
            self._build_exit_frame(sc)
        # a raised dais under the light source so the emitter reads as installed
        wx, wy = cell_centre(cfg, cfg.light_cell)
        zl = self.level_z(cfg.light_cell)
        sc.part(th.pillar_trim).box_geo((wx, wy, zl + 1.05), (TILE * 0.5, TILE * 0.5, 0.24))
        self._static_scene = sc
        self.static_root = sc.build(self.root, self.game.shader, self.game.tex,
                                    ao=True, ao_kw=dict(cell=0.28, radius=1.0, strength=0.55),
                                    split=UNMERGED)

    def _column(self, sc: Scene, wx: float, wy: float, th: Theme, z0: float = 0.0) -> None:
        """A dressed column: plinth, shaft with carved panels, painted band, capital."""
        shaft_h = WALL_HEIGHT * 0.74
        base = 0.42 + z0
        # plinth and torus
        sc.part(th.pillar).frustum((wx, wy, base * 0.5), (TILE * 0.92, TILE * 0.92, 0),
                                   (TILE * 0.80, TILE * 0.80, 0), base, uvscale=0.5)
        sc.part(th.accent).box_geo((wx, wy, base + 0.03), (TILE * 0.80, TILE * 0.80, 0.06))
        # shaft
        sc.part(th.pillar).bevel_box((wx, wy, base + shaft_h * 0.5),
                                     (TILE * 0.62, TILE * 0.62, shaft_h), 0.03, uvscale=0.5)
        # carved panels on all four faces
        half = TILE * 0.315
        panel_w = TILE * 0.40
        for (dx, dy, nx, ny) in ((0, -half, 0, -1), (0, half, 0, 1), (-half, 0, -1, 0), (half, 0, 1, 0)):
            px, py = wx + dx, wy + dy
            sc.part(th.pillar_trim).quad(
                (px - (panel_w / 2 if ny else 0), py - (panel_w / 2 if nx else 0), base + 0.22),
                (px + (panel_w / 2 if ny else 0), py + (panel_w / 2 if nx else 0), base + 0.22),
                (px + (panel_w / 2 if ny else 0), py + (panel_w / 2 if nx else 0), base + shaft_h - 0.26),
                (px - (panel_w / 2 if ny else 0), py - (panel_w / 2 if nx else 0), base + shaft_h - 0.26),
                (nx, ny, 0), ((0, 0), (1, 0), (1, 1), (0, 1)))
        # painted band under the capital
        sc.part(th.frieze).box_geo((wx, wy, base + shaft_h - 0.12),
                                   (TILE * 0.66, TILE * 0.66, 0.22), uvscale=1.0)
        # flared cavetto capital and abacus
        sc.part(th.pillar).frustum((wx, wy, base + shaft_h + 0.20), (TILE * 0.64, TILE * 0.64, 0),
                                   (TILE * 0.86, TILE * 0.86, 0), 0.30, uvscale=0.5)
        sc.part(th.accent).box_geo((wx, wy, base + shaft_h + 0.37), (TILE * 0.90, TILE * 0.90, 0.05))
        sc.part(th.pillar).box_geo((wx, wy, base + shaft_h + 0.44), (TILE * 0.84, TILE * 0.84, 0.10))

    @property
    def lights(self):
        """Lights the dressing asked for: torches, niches and braziers."""
        scene = getattr(self, "_static_scene", None)
        return list(getattr(scene, "lights", [])) if scene is not None else []

    def _build_steps(self, sc: Scene) -> None:
        """Stairs wherever the height map changes level between two floor cells.

        The puzzle grid stays flat: this is architecture the player and the camera
        walk up and down. One level of change becomes three shallow treads; a
        straight riser is only used where the change is deeper than a step.
        """
        cfg, th = self.config, self.theme
        if not cfg.heights:
            return
        half = TILE * 0.5
        for cell in cfg.floor_cells():
            lv = cfg.level(cell)
            if not lv:
                continue
            wx, wy = cell_centre(cfg, cell)
            z = lv * STEP_HEIGHT
            for (vx, vy) in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                nb = (cell[0] + vx, cell[1] + vy)
                if not cfg.is_floor(nb):
                    continue
                diff = lv - cfg.level(nb)
                if diff <= 0:
                    continue
                n = 3
                depth = half / float(n)
                for i in range(n):
                    # tread i sits against the riser and steps down into the lower cell
                    d = half - (i + 0.5) * depth
                    hz = z - (i + 0.5) * (STEP_HEIGHT / n)
                    cx = wx + vx * d
                    cy = wy + vy * d
                    sc.part(th.wall_trim).box_geo(
                        (cx, cy, hz),
                        (TILE if vy else depth * 1.02, depth * 1.02 if vy else TILE,
                         STEP_HEIGHT / n))
                # riser face under the last tread
                sc.part(th.wall).box_geo((wx + vx * (half - 0.02), wy + vy * (half - 0.02),
                                          z - STEP_HEIGHT / 2.0),
                                         (TILE if vy else 0.06, 0.06 if vy else TILE,
                                          STEP_HEIGHT))

    def _dress(self, sc: Scene) -> None:
        """Named architecture for the room: dado, cornice, glyph band, niches, fire.

        Every wall face that looks into the room gets a tiled skirting and a proud
        cornice, so a room reads as built rather than as a box with a floor. Each
        face is measured from the floor it looks onto, so a raised terrace keeps its
        dressing at the terrace's own height.
        """
        cfg, th = self.config, self.theme
        half = TILE * 0.5
        marker = {"sandstone": emblems.ankh, "marble": emblems.star8,
                  "basalt": emblems.triangle}.get(cfg.theme)
        face_index = 0
        for (x, y) in cfg.walls:
            wx, wy = cell_centre(cfg, (x, y))
            for (vx, vy) in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                nb = (x + vx, y + vy)
                if not cfg.is_floor(nb):
                    continue
                zb = self.level_z(nb)
                top = zb + WALL_HEIGHT
                fx, fy = wx + vx * half, wy + vy * half
                along_x = vy != 0
                # tiled dado along the base of the wall, with a thin inlay on its top edge
                sc.part(th.dado or th.pillar_trim).box_geo(
                    (fx + vx * 0.04, fy + vy * 0.04, zb + 0.30),
                    (TILE if along_x else 0.10, 0.10 if along_x else TILE, 0.60))
                sc.part(th.pillar_trim).box_geo(
                    (fx + vx * 0.055, fy + vy * 0.055, zb + 0.605),
                    (TILE if along_x else 0.06, 0.06 if along_x else TILE, 0.05))
                # cornice: a proud lip under the ceiling
                sc.part(th.cornice or th.wall_trim).box_geo(
                    (fx + vx * 0.06, fy + vy * 0.06, top - 0.26),
                    (TILE if along_x else 0.16, 0.16 if along_x else TILE, 0.24))
                # a narrow gold edge on the cornice so the dark stone still reads built
                sc.part(th.accent).box_geo(
                    (fx + vx * 0.10, fy + vy * 0.10, top - 0.15),
                    (TILE if along_x else 0.04, 0.04 if along_x else TILE, 0.03))
                # a thin painted fillet between dado and glyph band
                sc.part(th.wall_trim).box_geo(
                    (fx + vx * 0.03, fy + vy * 0.03, zb + 0.72),
                    (TILE if along_x else 0.06, 0.06 if along_x else TILE, 0.08))
                # carved relief, built to read from the game camera: alternate bays.
                # One face carries a full-height shallow pilaster in a stone a shade
                # below the wall, the next carries a sunken field behind it, so the run
                # reads as cut masonry rather than as a grid of plaques. The accent is
                # a hairline cap that only catches grazing light.
                if face_index % 2 == 0:
                    sc.part(th.wall).box_geo(
                        (fx + vx * 0.055, fy + vy * 0.055, zb + 2.00),
                        (TILE * 0.24 if along_x else 0.11,
                         0.11 if along_x else TILE * 0.24, 2.50))
                    sc.part(th.accent).box_geo(
                        (fx + vx * 0.06, fy + vy * 0.06, zb + 3.20),
                        (TILE * 0.30 if along_x else 0.115,
                         0.115 if along_x else TILE * 0.30, 0.045))
                else:
                    sc.part(th.relief_face or th.wall).box_geo(
                        (fx + vx * 0.012, fy + vy * 0.012, zb + 1.95),
                        (TILE * 0.78 if along_x else 0.025,
                         0.025 if along_x else TILE * 0.78, 1.70))
                    sc.part(th.accent).box_geo(
                        (fx + vx * 0.015, fy + vy * 0.015, zb + 2.82),
                        (TILE * 0.78 if along_x else 0.03,
                         0.03 if along_x else TILE * 0.78, 0.022))
                # painted frieze under the cornice, banded by two accent rules
                sc.part(th.frieze).box_geo(
                    (fx + vx * 0.05, fy + vy * 0.05, top - 1.02),
                    (TILE if along_x else 0.09, 0.09 if along_x else TILE, 0.50), uvscale=1.0)
                for band_z in (top - 0.75, top - 1.29):
                    sc.part(th.accent).box_geo(
                        (fx + vx * 0.06, fy + vy * 0.06, band_z),
                        (TILE if along_x else 0.10, 0.10 if along_x else TILE, 0.05))
                face_index += 1
                # a wall torch every fourth face, throwing a pool of light
                if face_index % 4 == 1:
                    props.torch(sc, fx + vx * 0.10, fy + vy * 0.10, zb + 2.05, sgn=1.0,
                                col=th.ceiling_light, light=4.5)
                # glyph band: an era emblem set into every other face
                if marker is not None and face_index % 2 == 0:
                    if vy == -1:
                        marker(sc, fx + vx * 0.02, fy + vy * 0.02, zb + 1.75, 0.62, 0.62)
                    elif vy == 1:
                        sc.part("emb_" + self._marker_name()).quad(
                            (fx - 0.31, fy, zb + 1.44), (fx + 0.31, fy, zb + 1.44),
                            (fx + 0.31, fy, zb + 2.06), (fx - 0.31, fy, zb + 2.06),
                            (0, 1, 0), ((0, 1), (1, 1), (1, 0), (0, 0)))
                # niches: a recess with a lamp, every fifth face
                if face_index % 5 == 0:
                    sc.part("dark").box_geo((fx + vx * 0.02, fy + vy * 0.02, zb + 2.35),
                                            (0.80 if along_x else 0.12, 0.12 if along_x else 0.80, 1.10))
                    sc.part(th.wall_trim).box_geo((fx + vx * 0.05, fy + vy * 0.05, zb + 2.35),
                                                  (0.94 if along_x else 0.10, 0.10 if along_x else 0.94, 1.24))
                    props.lantern(sc, fx + vx * 0.34, fy + vy * 0.34, zb + 1.90, s=0.85,
                                  col=th.ceiling_light)
                    sc.lights.append(((fx + vx * 0.6, fy + vy * 0.6, zb + 2.2), th.ceiling_light, 4.5))
        # braziers in the corners of the room, on floor cells clear of the puzzle
        corners = [(0, 0), (cfg.width - 1, 0), (0, cfg.height - 1), (cfg.width - 1, cfg.height - 1)]
        placed = 0
        for cell in corners:
            if placed >= 2 or not cfg.is_floor(cell):
                continue
            wx, wy = cell_centre(cfg, cell)
            zb = self.level_z(cell)
            props.brazier(sc, wx, wy, zb, s=0.9, h=0.95)
            props.shadow_decal(sc, wx, wy, 0.42, 0.42, z=zb + 0.02)
            sc.lights.append(((wx, wy, zb + 1.7), (1.0, 0.52, 0.18), 5.5))
            placed += 1

    def _setpiece(self, sc: Scene) -> None:
        """The one thing a room is named for, built from its own YAML entry.

        Each room names a set piece in its `setpiece:` key; props.SETPIECES holds the
        builders. A room whose piece is not written yet simply has none, so a room
        can be authored and tested before its dressing exists.
        """
        extra = getattr(self.config, "extra", None) or {}
        kind = str(extra.get("setpiece") or "")
        if not kind:
            return
        builder = props.SETPIECES.get(kind)
        if builder is None:
            return
        builder(sc, self.config, self.theme, self)

    def _marker_name(self) -> str:
        return {"sandstone": "ankh", "marble": "star8", "basalt": "triangle"}.get(self.config.theme, "ankh")

    def _build_exit_frame(self, sc: Scene) -> None:
        cfg, th = self.config, self.theme
        wx, wy = cell_centre(cfg, cfg.exit_cell)
        z0 = self.level_z(cfg.exit_cell)
        # a gate set into the nearest wall side
        dx, dy = 0, 1
        for direction, (vx, vy) in DIR_VECTORS.items():
            nb = (cfg.exit_cell[0] + vx, cfg.exit_cell[1] + vy)
            if nb in cfg.walls or not cfg.is_floor(nb):
                dx, dy = vx, vy
                break
        yaw = math.degrees(math.atan2(dy, dx)) - 90.0
        sc.part(th.wall_trim).box_geo((wx + dx * 0.35, wy + dy * 0.35, z0 + 1.7),
                                      (TILE * 1.02, 0.30, 3.0), rot=math.radians(yaw))
        sc.part("gold").box_geo((wx + dx * 0.30, wy + dy * 0.30, z0 + 1.55),
                                (TILE * 0.72, 0.16, 2.5), rot=math.radians(yaw))
        # jambs, lintel and a flight of steps so the gate reads as a doorway
        for side in (-1, 1):
            off = side * TILE * 0.52
            jx = wx + dx * 0.30 + (off if dy else 0.0)
            jy = wy + dy * 0.30 + (off if dx else 0.0)
            sc.part(th.pillar_trim).box_geo((jx, jy, z0 + 1.65), (0.24, 0.34, 3.3), rot=math.radians(yaw))
        sc.part(th.pillar_trim).box_geo((wx + dx * 0.30, wy + dy * 0.30, z0 + 3.34),
                                        (TILE * 1.24, 0.34, 0.28), rot=math.radians(yaw))
        for i in range(3):
            inset = 0.30 + i * 0.22
            sc.part(th.pillar_trim).box_geo((wx + dx * inset, wy + dy * inset, z0 + 0.07),
                                            (TILE * (0.90 - i * 0.14), 0.22, 0.14),
                                            rot=math.radians(yaw))

    # ------------------------------------------------------------------ interactives
    def _build_interactives(self) -> None:
        cfg = self.config
        for spec in cfg.mirrors:
            node = self._build_mirror(spec.cell)
            self.mirror_nodes[spec.id] = node
        for spec in cfg.objects:
            self.object_nodes[spec.id] = self._build_platform(spec.cell)
        for spec in cfg.symbols:
            self.symbol_nodes[spec.id] = self._build_symbol(spec.cell)
        self.door_node = self._build_door_seam(cfg.exit_cell)
        self._build_light_source(cfg.light_cell, cfg.light_dir)

    def _build_mirror(self, cell: Cell) -> NodePath:
        sc = Scene("mirror")
        th = self.theme
        fw, fh = TILE * 0.62, 2.1
        sc.part("bronze").box_geo((0, 0, 0.10), (fw * 0.9, 0.44, 0.20))
        sc.part("bronze").box_geo((0, 0, 0.26), (fw * 0.45, 0.30, 0.22))
        for z in (.405, .36 + fh - .045):
            sc.part("gold").bevel_box((0, 0, z), (fw, .18, .09), .02)
        for side in (-1, 1):
            sc.part("gold").bevel_box((side * (fw / 2 - .045), 0, .36 + fh / 2),
                                      (.09, .16, fh), .02)
        sc.part("cyan").box_geo((0, 0, .36 + fh + .02), (fw, .14, .04))
        sc.part("mirror").box_geo((0, 0.005, 0.36 + fh / 2), (fw * 0.86, 0.06, fh * 0.9))
        for side in (-1, 1):
            sc.part("mirror_glow").box_geo((0, side * .058, .36 + fh / 2), (fw * .73, .026, fh * .82))
        node = sc.build(self.dynamic_root, self.game.shader, self.game.tex, ao=False)
        wx, wy = cell_centre(self.config, cell)
        node.setPos(wx, wy, self.level_z(cell))
        return node

    def _build_platform(self, cell: Cell) -> NodePath:
        sc = Scene("platform")
        sc.part("bronze").box_geo((0, 0, 0.16), (TILE * 0.7, TILE * 0.7, 0.32))
        sc.part("stone_grey").box_geo((0, 0, 0.34), (TILE * 0.6, TILE * 0.6, 0.10))
        sc.part("crystal_cyan").box_geo((0, 0, 0.40), (TILE * 0.22, TILE * 0.22, 0.06))
        node = sc.build(self.dynamic_root, self.game.shader, self.game.tex, ao=False)
        wx, wy = cell_centre(self.config, cell)
        node.setPos(wx, wy, self.level_z(cell))
        return node

    def _build_symbol(self, cell: Cell) -> NodePath:
        sc = Scene("symbol")
        sc.part("stone_grey").box_geo((0, 0, 0.08), (TILE * 0.66, TILE * 0.66, 0.16))
        sc.part("gold").torus((0, 0, .19), .57, .044, 30, 6)
        sc.part("emb_" + self._marker_name()).quad((-TILE * 0.3, -TILE * 0.3, 0.17), (TILE * 0.3, -TILE * 0.3, 0.17),
                                 (TILE * 0.3, TILE * 0.3, 0.17), (-TILE * 0.3, TILE * 0.3, 0.17),
                                 (0, 0, 1), ((0, 0), (1, 0), (1, 1), (0, 1)))
        node = sc.build(self.dynamic_root, self.game.shader, self.game.tex, ao=False)
        wx, wy = cell_centre(self.config, cell)
        node.setPos(wx, wy, self.level_z(cell))
        node.setPythonTag("glyph", node)
        return node

    def _build_door_seam(self, cell: Cell) -> NodePath:
        cfg = self.config
        dx, dy = 0, 1
        for direction, (vx, vy) in DIR_VECTORS.items():
            nb = (cell[0] + vx, cell[1] + vy)
            if nb in cfg.walls or not cfg.is_floor(nb):
                dx, dy = vx, vy
                break
        cm = CardMaker("seam")
        cm.setFrame(-TILE * 0.34, TILE * 0.34, 0.0, 2.4)
        node = self.dynamic_root.attachNewNode(cm.generate())
        node.setShader(self.game.shader)
        node.setShaderInput("u_color", Vec4(1, 1, 1, 0.9))
        node.setShaderInput("u_emissive", Vec4(0.35, 0.55, 0.6, 1.0))
        node.setShaderInput("u_spec", Vec4(0.0, 8.0, 0.0, 0.0))
        node.setTransparency(TransparencyAttrib.MAlpha)
        wx, wy = cell_centre(cfg, cell)
        node.setPos(wx + dx * TILE * 0.46, wy + dy * TILE * 0.46, self.level_z(cell))
        node.setHpr(math.degrees(math.atan2(-dx, dy)), 0, 0)
        return node

    def _build_light_source(self, cell: Cell, direction: int) -> None:
        sc = Scene("light")
        wx, wy = cell_centre(self.config, cell)
        sc.part("gold").sphere((0, 0, 1.9), 0.34, 18, 12)
        sc.part("gold_glow").sphere((0, 0, 1.9), 0.5, 16, 10, squash=(1, 1, 1))
        node = sc.build(self.dynamic_root, self.game.shader, self.game.tex, ao=False)
        node.setPos(wx, wy, self.level_z(cell))
        self.light_node = node

    def _build_hall_doors(self) -> None:
        cfg, th = self.config, self.theme
        for door in cfg.doors:
            sc = Scene("halldoor")
            sc.part(th.wall_trim).box_geo((0, 0, 1.9), (TILE * 1.1, 0.34, 3.4))
            sc.part("gold").box_geo((0, 0.1, 1.75), (TILE * 0.8, 0.14, 2.9))
            sc.part("mirror").box_geo((0, 0.16, 1.6), (TILE * 0.62, 0.06, 2.5))
            node = sc.build(self.dynamic_root, self.game.shader, self.game.tex, ao=False)
            wx, wy = cell_centre(cfg, door.cell)
            node.setPos(wx, wy + TILE * 0.42, 0.0)
            self.hall_door_nodes[door.room_id] = node

    # ------------------------------------------------------------------ live updates
    def update(self, manager) -> None:
        """Redraw everything that the puzzle state controls."""
        if not self._built or self.layout is None:
            return
        state = manager.state
        faces = dict(state.mirrors)
        for spec in self.config.mirrors:
            node = self.mirror_nodes.get(spec.id)
            if node is not None:
                node.setHpr(FACE_YAW[faces[spec.id]], 0, 0)
        for oid, cell in state.object_cells().items():
            node = self.object_nodes.get(oid)
            if node is not None:
                wx, wy = cell_centre(self.config, cell)
                node.setPos(wx, wy, self.level_z(cell))
                self.platform_labels[oid].setPos(wx, wy - .83, 14)
        active = state.active_symbols()
        for spec in self.config.symbols:
            node = self.symbol_nodes.get(spec.id)
            if node is None:
                continue
            lit = spec.cell in manager.lit
            if spec.id in active:
                colour = Vec4(0.35, 0.95, 0.55, 1.0)
            elif lit:
                colour = Vec4(0.95, 0.80, 0.35, 1.0)
            else:
                colour = Vec4(0.45, 0.42, 0.38, 1.0)
            node.setColorScale(colour)
            glow = Vec4(colour.x, colour.y, colour.z, .85 if lit or spec.id in active else .12)
            node.setShaderInput("u_emissive", glow, 10)
        self._draw_beam(manager.segments)
        self._draw_shadow(state.shadow)
        if self.door_node is not None:
            solved = manager.solved
            connected = manager.shadow_info()["connected"]
            if solved:
                emis = Vec4(0.45, 0.95, 0.6, 1.0)
            elif connected:
                emis = Vec4(0.5, 0.8, 0.9, 1.0)
            else:
                emis = Vec4(0.35, 0.45, 0.55, 1.0)
            self.door_node.setShaderInput("u_emissive", emis, 10)

    def _draw_beam(self, segments) -> None:
        if self.beam_node is not None:
            self.beam_node.removeNode()
            self.beam_node = None
        root = self.dynamic_root.attachNewNode("beam")
        self.beam_node = root
        th = self.theme
        cm = CardMaker("beamquad")
        for (x0, y0, x1, y1) in segments:
            wx0, wy0 = cell_centre(self.config, (x0, y0))
            wx1, wy1 = cell_centre(self.config, (x1, y1))
            length = math.hypot(wx1 - wx0, wy1 - wy0)
            if length == 0:
                continue
            angle = math.degrees(math.atan2(wy1 - wy0, wx1 - wx0))
            cx, cy = (wx0 + wx1) / 2.0, (wy0 + wy1) / 2.0
            z0 = max(self.level_z((x0, y0)), self.level_z((x1, y1)))
            for width, alpha in ((.81, .10), (.43, .23), (.14, .98)):
                cm.setFrame(-length / 2.0, length / 2.0, -width / 2.0, width / 2.0)
                quad = root.attachNewNode(cm.generate())
                quad.setPos(cx, cy, z0 + BEAM_Z)
                quad.setHpr(angle, 90, 0)
                quad.setTwoSided(True)
                quad.setDepthWrite(False)
                quad.setShader(self.game.shader)
                quad.setShaderInput("u_color", Vec4(th.beam_colour[0], th.beam_colour[1],
                                                    th.beam_colour[2], alpha))
                quad.setShaderInput("u_emissive", Vec4(th.beam_colour[0] * 1.4,
                                                       th.beam_colour[1] * 1.4,
                                                       th.beam_colour[2] * 1.4, 1.0))
                quad.setShaderInput("u_spec", Vec4(0.0, 8.0, 0.0, 0.0))
                quad.setTransparency(TransparencyAttrib.MAlpha)
                quad.setLightOff()

    def _draw_shadow(self, shadow_cells) -> None:
        if self.shadow_node is not None:
            self.shadow_node.removeNode()
            self.shadow_node = None
        root = self.dynamic_root.attachNewNode("shadow")
        self.shadow_node = root
        cm = CardMaker("shadowquad")
        half = TILE * 0.5
        cm.setFrame(-half, half, -half, half)
        for cell in shadow_cells:
            wx, wy = cell_centre(self.config, cell)
            quad = root.attachNewNode(cm.generate())
            quad.setPos(wx, wy, self.level_z(cell) + SHADOW_Z)
            quad.setHpr(0, 90, 0)
            quad.setShader(self.game.shader)
            quad.setShaderInput("u_color", Vec4(0.035, 0.08, 0.18, 0.22))
            quad.setShaderInput("u_emissive", Vec4(0, 0, 0, 0))
            quad.setShaderInput("u_spec", Vec4(0.0, 1.0, 0.0, 0.0))
            quad.setTransparency(TransparencyAttrib.MAlpha)
            quad.setLightOff()

    def set_hall_door_state(self, room_id: str, state: str) -> None:
        node = self.hall_door_nodes.get(room_id)
        if node is None:
            return
        colours = {"untouched": Vec4(0.55, 0.48, 0.40, 1.0),
                   "in_progress": Vec4(0.25, 0.85, 0.80, 1.0),
                   "complete": Vec4(0.95, 0.80, 0.35, 1.0)}
        node.setColorScale(colours.get(state, colours["untouched"]))
