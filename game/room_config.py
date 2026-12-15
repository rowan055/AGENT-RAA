"""RoomConfig: the data record that ties a room's identity, theme and puzzle together.

README 12.10 asks for three things to stay separate: room identity, visual theme,
and puzzle configuration. This module is where they meet, and it is the only place
that reads room YAML. Content changes are data changes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

import yaml

from puzzle.state import (Cell, DIR_FROM_NAME, MirrorSpec, ObjectSpec, RoomLayout,
                          STEP_HEIGHT, SymbolSpec)

CONFIG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "configs")
WALL, FLOOR, OBSTACLE = "#", ".", "x"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class DoorSpec:
    room_id: str
    cell: Cell
    facing: str = "south"


@dataclass
class RoomConfig:
    room_id: str
    name: str
    era: int
    kind: str                      # "room" or "hall"
    theme: str
    algorithm: str
    objective: str
    map_rows: Tuple[str, ...]
    width: int
    height: int
    walls: FrozenSet[Cell]
    obstacles: FrozenSet[Cell]
    mirrors: Tuple[MirrorSpec, ...]
    objects: Tuple[ObjectSpec, ...]
    symbols: Tuple[SymbolSpec, ...]
    light_cell: Cell
    light_dir: int
    shadow_origin: Cell
    exit_cell: Cell
    required_symbols: int
    spawn: Cell
    spawn_facing: str = "north"
    doors: Tuple[DoorSpec, ...] = ()
    description: str = ""
    source_path: str = ""
    extra: Dict[str, object] = field(default_factory=dict)
    heights: Dict[Cell, int] = field(default_factory=dict)

    def level(self, cell: Cell) -> int:
        """Floor level of a cell: 0 unless the room's height map raises it."""
        return self.heights.get(cell, 0)

    def floor_z(self, cell: Cell) -> float:
        return self.level(cell) * STEP_HEIGHT

    # ------------------------------------------------------------------ layout
    def to_layout(self) -> RoomLayout:
        if self.kind != "room":
            raise ConfigError("%s is a %s, not a puzzle room" % (self.room_id, self.kind))
        return RoomLayout(
            room_id=self.room_id, name=self.name, era=self.era,
            width=self.width, height=self.height,
            walls=self.walls, obstacles=self.obstacles,
            mirrors=self.mirrors, objects=self.objects, symbols=self.symbols,
            light_cell=self.light_cell, light_dir=self.light_dir,
            shadow_origin=self.shadow_origin, exit_cell=self.exit_cell,
            required_symbols=self.required_symbols, algorithm=self.algorithm,
            theme=self.theme, objective=self.objective,
            hint_text=self.description,
            heights=dict(self.heights),
        )

    def floor_cells(self) -> List[Cell]:
        return [(x, y) for x in range(self.width) for y in range(self.height)
                if (x, y) not in self.walls]

    def is_floor(self, cell: Cell) -> bool:
        x, y = cell
        return 0 <= x < self.width and 0 <= y < self.height and cell not in self.walls


# --------------------------------------------------------------------------- parsing
def _cell(value, what: str) -> Cell:
    if isinstance(value, str):
        raise ConfigError("%s must be [x, y], got a string" % (what,))
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ConfigError("%s must be [x, y], got %r" % (what, value))
    return (int(value[0]), int(value[1]))


def parse_config(data: dict, source_path: str = "") -> RoomConfig:
    try:
        room_id = str(data["id"])
        name = str(data["name"])
    except KeyError as exc:
        raise ConfigError("%s: missing required key %s" % (source_path, exc)) from exc
    era = int(data.get("era", 1))
    kind = str(data.get("kind", "room"))
    theme = str(data.get("theme", "sandstone"))
    algorithm = str(data.get("algorithm", "BFS"))
    objective = str(data.get("objective", ""))
    description = str(data.get("description", ""))

    raw_map = data.get("map")
    if not raw_map:
        raise ConfigError("%s: a map is required" % (source_path,))
    if isinstance(raw_map, str):
        rows = tuple(line.rstrip() for line in raw_map.strip("\n").splitlines())
    else:
        rows = tuple(str(r) for r in raw_map)
    height = len(rows)
    width = max(len(r) for r in rows)
    rows = tuple(r.ljust(width, WALL) for r in rows)

    walls, obstacles = set(), set()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            cell = (x, y)
            if ch == WALL:
                walls.add(cell)
            elif ch == OBSTACLE:
                obstacles.add(cell)
            elif ch != FLOOR:
                raise ConfigError("%s: unknown map character %r at %r" % (source_path, ch, cell))

    def floor_or_fail(cell: Cell, what: str, allow_wall: bool = False) -> Cell:
        if not (0 <= cell[0] < width and 0 <= cell[1] < height):
            raise ConfigError("%s: %s at %r is outside the %dx%d map" % (source_path, what, cell, width, height))
        if cell in walls and not allow_wall:
            raise ConfigError("%s: %s at %r is inside a wall" % (source_path, what, cell))
        return cell

    # the height map: one digit per cell, 0 or . for the base level. Steps are
    # architecture, not puzzle state, so the solver still sees a flat grid.
    heights: Dict[Cell, int] = {}
    raw_height = data.get("height")
    if raw_height:
        if isinstance(raw_height, str):
            hrows = [line.rstrip() for line in raw_height.strip("\n").splitlines()]
        else:
            hrows = [str(r) for r in raw_height]
        if len(hrows) != height:
            raise ConfigError("%s: the height map has %d rows, the map has %d"
                              % (source_path, len(hrows), height))
        for hy, hrow in enumerate(hrows):
            hrow = hrow.ljust(width, "0")
            for hx, ch in enumerate(hrow):
                if ch in ". 0":
                    continue
                if ch not in "123456789":
                    raise ConfigError("%s: unknown height character %r at %r"
                                      % (source_path, ch, (hx, hy)))
                cell = (hx, hy)
                if cell in walls:
                    raise ConfigError("%s: the height map raises a wall cell at %r"
                                      % (source_path, cell))
                heights[cell] = int(ch)

    mirrors = []
    for i, item in enumerate(data.get("mirrors", []) or []):
        cell = floor_or_fail(_cell(item["cell"], "mirror"), "mirror")
        face = int(item.get("orientation", 0))
        if face not in (0, 1, 2, 3):
            raise ConfigError("%s: mirror %s has orientation %r, expected 0-3" % (source_path, item.get("id"), face))
        mirrors.append(MirrorSpec(id=str(item.get("id", "M%d" % (i + 1))), cell=cell,
                                  orientation=face, rotatable=bool(item.get("rotatable", True))))
    objects = []
    for i, item in enumerate(data.get("objects", []) or []):
        cell = floor_or_fail(_cell(item["cell"], "object"), "object")
        track = str(item.get("track", "") or "").lower()
        if track not in ("", "x", "y"):
            raise ConfigError("%s: object %s has track %r, expected x, y or nothing"
                              % (source_path, item.get("id"), track))
        objects.append(ObjectSpec(id=str(item.get("id", "O%d" % (i + 1))), cell=cell,
                                  movable=bool(item.get("movable", True)), track=track))
    symbols = []
    for i, item in enumerate(data.get("symbols", []) or []):
        cell = floor_or_fail(_cell(item["cell"], "symbol"), "symbol")
        symbols.append(SymbolSpec(id=str(item.get("id", "S%d" % (i + 1))), cell=cell,
                                  requires=str(item.get("requires", "") or "")))

    light = data.get("light")
    if not light:
        raise ConfigError("%s: a light source is required" % (source_path,))
    # The emitter is set into the masonry, so its own cell is normally a wall cell.
    light_cell = floor_or_fail(_cell(light["cell"], "light"), "light", allow_wall=True)
    light_dir = DIR_FROM_NAME[str(light.get("direction", "east")).lower()]

    shadow_origin = floor_or_fail(_cell(data.get("shadow_origin", [1, 1]), "shadow origin"), "shadow origin")
    exit_cell = floor_or_fail(_cell(data.get("exit", [width - 2, height - 2]), "exit"), "exit")
    spawn = floor_or_fail(_cell(data.get("spawn", [width // 2, 1]), "spawn"), "spawn")

    required = int(data.get("required_symbols", len(symbols)))
    if required > len(symbols):
        raise ConfigError("%s: required_symbols is %d but only %d symbols exist" % (source_path, required, len(symbols)))

    doors = []
    for item in data.get("doors", []) or []:
        cell = floor_or_fail(_cell(item["cell"], "door"), "door")
        doors.append(DoorSpec(room_id=str(item["room"]), cell=cell,
                              facing=str(item.get("facing", "south"))))

    cfg = RoomConfig(
        room_id=room_id, name=name, era=era, kind=kind, theme=theme, algorithm=algorithm,
        objective=objective, map_rows=rows, width=width, height=height,
        walls=frozenset(walls), obstacles=frozenset(obstacles),
        mirrors=tuple(mirrors), objects=tuple(objects), symbols=tuple(symbols),
        light_cell=light_cell, light_dir=light_dir, shadow_origin=shadow_origin,
        exit_cell=exit_cell, required_symbols=required, spawn=spawn,
        spawn_facing=str(data.get("spawn_facing", "north")),
        doors=tuple(doors), description=description, source_path=source_path,
        heights=heights,
        extra={k: v for k, v in data.items() if k not in {
            "id", "name", "era", "kind", "theme", "algorithm", "objective", "description",
            "map", "mirrors", "objects", "symbols", "light", "shadow_origin", "exit",
            "spawn", "spawn_facing", "required_symbols", "doors", "height"}},
    )
    validate_config(cfg)
    return cfg


def validate_config(cfg: RoomConfig) -> None:
    """Structural checks that must hold before a room can be loaded."""
    occupied: Dict[Cell, str] = {}
    def claim(cell: Cell, who: str) -> None:
        if cell in occupied:
            raise ConfigError("%s: %s and %s both occupy %r" % (cfg.source_path, occupied[cell], who, cell))
        occupied[cell] = who

    if cfg.light_cell not in cfg.walls:
        claim(cfg.light_cell, "light")
    claim(cfg.exit_cell, "exit")
    claim(cfg.shadow_origin, "shadow origin")
    for spec in cfg.mirrors:
        claim(spec.cell, "mirror %s" % spec.id)
    for spec in cfg.objects:
        claim(spec.cell, "object %s" % spec.id)
    for spec in cfg.symbols:
        claim(spec.cell, "symbol %s" % spec.id)
    for door in cfg.doors:
        claim(door.cell, "door to %s" % door.room_id)

    # The spawn may sit on the shadow origin (a dark alcove is a fair place to
    # arrive), but never on something the player would be standing inside.
    for kind, cells in (("mirror", [m.cell for m in cfg.mirrors]),
                        ("object", [o.cell for o in cfg.objects]),
                        ("symbol", [s.cell for s in cfg.symbols])):
        if cfg.spawn in cells:
            raise ConfigError("%s: the player spawn is on a %s" % (cfg.source_path, kind))
    if cfg.spawn in (cfg.light_cell, cfg.exit_cell):
        raise ConfigError("%s: the player spawn is on the light or the exit" % (cfg.source_path,))
    for door in cfg.doors:
        if cfg.spawn == door.cell:
            raise ConfigError("%s: the player spawn is on a door" % (cfg.source_path,))

    for spec in cfg.symbols:
        if spec.requires and spec.requires not in [s.id for s in cfg.symbols]:
            raise ConfigError("%s: symbol %s requires unknown symbol %s"
                              % (cfg.source_path, spec.id, spec.requires))
        if spec.requires == spec.id:
            raise ConfigError("%s: symbol %s requires itself" % (cfg.source_path, spec.id))

    if cfg.kind == "room":
        if not cfg.symbols:
            raise ConfigError("%s: a puzzle room needs at least one symbol" % (cfg.source_path,))
        if not cfg.mirrors:
            raise ConfigError("%s: a puzzle room needs at least one mirror" % (cfg.source_path,))
        if cfg.algorithm not in ("BFS", "A*", "DFS"):
            raise ConfigError("%s: unknown algorithm %r" % (cfg.source_path, cfg.algorithm))
        if cfg.obstacles is None:
            raise ConfigError("%s: obstacles must be a set" % (cfg.source_path,))
    if cfg.kind == "hall" and len(cfg.doors) != 5:
        raise ConfigError("%s: a Main Hall must have exactly five doors, found %d"
                          % (cfg.source_path, len(cfg.doors)))

    # Steps are walkable; a cliff is not. Every neighbouring pair of floor cells
    # may differ by at most one level, so the player can always climb the stair.
    for cell in cfg.floor_cells():
        for dx, dy in ((1, 0), (0, 1)):
            nb = (cell[0] + dx, cell[1] + dy)
            if not (0 <= nb[0] < cfg.width and 0 <= nb[1] < cfg.height) or nb in cfg.walls:
                continue
            if abs(cfg.level(cell) - cfg.level(nb)) > 1:
                raise ConfigError("%s: the step from %r to %r drops more than one level"
                                  % (cfg.source_path, cell, nb))


def load_file(path: str) -> RoomConfig:
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return parse_config(data, source_path=path)


def room_files() -> List[str]:
    folder = os.path.join(CONFIG_DIR, "rooms")
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".yaml"))


def load_all() -> Dict[str, RoomConfig]:
    out: Dict[str, RoomConfig] = {}
    for path in room_files():
        cfg = load_file(path)
        if cfg.room_id in out:
            raise ConfigError("duplicate room id %s" % (cfg.room_id,))
        out[cfg.room_id] = cfg
    return out


def load_eras() -> dict:
    with open(os.path.join(CONFIG_DIR, "eras.yaml"), "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
