"""Moving platforms (kinematic) and patrolling enemies.

Moving platforms are defined programmatically (not in the ASCII map):
each ping-pongs along one axis. Their position is a pure function of the
tick number — a triangle wave — so replays stay deterministic and there
is no accumulated floating-point drift from integrating velocity.

Enemies patrol horizontally at constant speed and turn around at walls
and (optionally) at ledge edges. They do not fall; they are placed on
the ground row marked 'E' in the level.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .level import Level

ENEMY_W = 0.8
ENEMY_H = 0.8
ENEMY_SPEED = 1.5  # tiles/s


@dataclass
class MovingPlatform:
    """A kinematic platform ping-ponging from (x, y) along `axis`
    ('x' or 'y') by `distance` tiles at `speed` tiles/s, then back."""

    x: float
    y: float
    w: float = 3.0
    h: float = 0.5
    axis: str = "x"
    distance: float = 4.0
    speed: float = 1.0
    # Current position (updated by `update`); starts at the origin.
    cur_x: float = 0.0
    cur_y: float = 0.0

    def __post_init__(self) -> None:
        if self.axis not in ("x", "y"):
            raise ValueError(f"platform axis must be 'x' or 'y', got {self.axis!r}")
        if self.distance < 0 or self.speed <= 0:
            raise ValueError("platform distance must be >= 0 and speed > 0")
        self.cur_x = self.x
        self.cur_y = self.y

    # `x`/`y` are the origin; `left`/`top` expose the current position.
    @property
    def left(self) -> float:
        return self.cur_x

    @property
    def top(self) -> float:
        return self.cur_y

    def position_at(self, tick: int, dt: float) -> tuple[float, float]:
        """Deterministic position at a tick: triangle wave over time."""
        if self.distance == 0:
            return (self.x, self.y)
        travelled = (tick * dt * self.speed) % (2.0 * self.distance)
        offset = travelled if travelled <= self.distance else 2.0 * self.distance - travelled
        if self.axis == "x":
            return (self.x + offset, self.y)
        return (self.x, self.y + offset)

    def update(self, tick: int, dt: float) -> tuple[float, float]:
        """Move to the position for `tick`; return the (dx, dy) delta so
        the engine can carry a player standing on top."""
        new_x, new_y = self.position_at(tick, dt)
        dx, dy = new_x - self.cur_x, new_y - self.cur_y
        self.cur_x, self.cur_y = new_x, new_y
        return (dx, dy)


@dataclass
class Enemy:
    x: float
    y: float
    w: float = ENEMY_W
    h: float = ENEMY_H
    speed: float = ENEMY_SPEED
    direction: int = 1  # +1 right, -1 left
    alive: bool = True
    turn_at_edges: bool = True

    @property
    def left(self) -> float:
        return self.x

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def top(self) -> float:
        return self.y

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.w / 2.0, self.y + self.h / 2.0)

    def update(self, level: "Level", dt: float) -> None:
        """Patrol one tick: turn at walls and ledge edges, else advance."""
        if not self.alive:
            return
        step = self.direction * self.speed * dt
        ahead_x = self.right + step if self.direction > 0 else self.left + step
        ahead_tx = math.floor(ahead_x)
        body_ty = math.floor(self.y + self.h / 2.0)
        below_ty = math.floor(self.bottom + 0.1)

        wall_ahead = level.is_solid(ahead_tx, body_ty)
        edge_ahead = self.turn_at_edges and not level.is_standable(ahead_tx, below_ty)
        if wall_ahead or edge_ahead:
            self.direction *= -1
            return
        self.x += step
