"""ASCII tilemap level loading and validation.

Coordinate system (used everywhere in the package):
  * 1 tile = 1.0 world unit. Positions are floats in tile units.
  * x grows to the right, y grows *downward* (screen coordinates), so
    gravity is a positive acceleration and a jump velocity is negative.
  * Tile (tx, ty) occupies the half-open square [tx, tx+1) x [ty, ty+1).

Legend:
  '#' solid block          '=' one-way platform (land from above only)
  '^' spikes               'o' coin
  'S' player spawn         'G' goal
  'E' patrolling enemy     '.' or ' ' empty space
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

VALID_CHARS = set("#=^oSGE. ")

# Bundled demo level. examples/level1.txt holds the same map as a file.
DEFAULT_LEVEL = """\
........................................
........................................
........................................
........................................
..........o.o.o.........o.o.............
.........=======.......=====............
..S..........E..............^......G....
########################################
"""


class LevelError(ValueError):
    """Raised when an ASCII level is malformed."""


@dataclass
class Level:
    """A parsed tilemap. Tile coordinates are (tx, ty) integer pairs."""

    rows: list[str]
    width: int
    height: int
    solid: set[tuple[int, int]] = field(default_factory=set)
    one_way: set[tuple[int, int]] = field(default_factory=set)
    spikes: set[tuple[int, int]] = field(default_factory=set)
    coins: set[tuple[int, int]] = field(default_factory=set)
    spawn: tuple[int, int] = (0, 0)
    goal: tuple[int, int] = (0, 0)
    enemy_spawns: list[tuple[int, int]] = field(default_factory=list)

    def is_solid(self, tx: int, ty: int) -> bool:
        return (tx, ty) in self.solid

    def is_one_way(self, tx: int, ty: int) -> bool:
        return (tx, ty) in self.one_way

    def is_standable(self, tx: int, ty: int) -> bool:
        """True if an entity can stand on top of this tile."""
        return (tx, ty) in self.solid or (tx, ty) in self.one_way

    def spawn_position(self, w: float, h: float) -> tuple[float, float]:
        """Top-left pixel position so an entity of size w x h sits in the
        spawn tile, feet flush with the tile's bottom edge."""
        tx, ty = self.spawn
        return (tx + (1.0 - w) / 2.0, ty + 1.0 - h)


def parse_level(text: str) -> Level:
    """Parse and validate an ASCII level. Raises LevelError on problems:
    empty input, ragged rows, unknown characters, missing/duplicate spawn,
    or a missing goal."""
    rows = [line.rstrip("\n").rstrip("\r") for line in text.splitlines()]
    # Drop leading/trailing blank lines so files may end with a newline.
    while rows and rows[0] == "":
        rows.pop(0)
    while rows and rows[-1] == "":
        rows.pop()
    if not rows or all(row == "" for row in rows):
        raise LevelError("level is empty")

    width = len(rows[0])
    if width == 0:
        raise LevelError("level has zero width")
    for i, row in enumerate(rows):
        if len(row) != width:
            raise LevelError(
                f"ragged level: row 0 has {width} columns but row {i} has {len(row)}"
            )

    level = Level(rows=list(rows), width=width, height=len(rows))
    spawns: list[tuple[int, int]] = []
    goals: list[tuple[int, int]] = []

    for ty, row in enumerate(rows):
        for tx, ch in enumerate(row):
            if ch not in VALID_CHARS:
                raise LevelError(f"unknown tile character {ch!r} at ({tx}, {ty})")
            if ch == "#":
                level.solid.add((tx, ty))
            elif ch == "=":
                level.one_way.add((tx, ty))
            elif ch == "^":
                level.spikes.add((tx, ty))
            elif ch == "o":
                level.coins.add((tx, ty))
            elif ch == "S":
                spawns.append((tx, ty))
            elif ch == "G":
                goals.append((tx, ty))
            elif ch == "E":
                level.enemy_spawns.append((tx, ty))

    if not spawns:
        raise LevelError("level has no player spawn 'S'")
    if len(spawns) > 1:
        raise LevelError(f"level has {len(spawns)} player spawns 'S', expected exactly 1")
    if not goals:
        raise LevelError("level has no goal 'G'")
    if len(goals) > 1:
        raise LevelError(f"level has {len(goals)} goals 'G', expected exactly 1")

    level.spawn = spawns[0]
    level.goal = goals[0]
    return level


def load_level(path: str | Path) -> Level:
    """Load a level from a text file."""
    return parse_level(Path(path).read_text(encoding="utf-8"))
