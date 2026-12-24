"""Player AABB physics: fixed-timestep, axis-separated tile collision.

Units: positions in tiles, velocities in tiles/second, accelerations in
tiles/second^2, time in seconds. The simulation always advances by the
fixed DT (1/60 s) — never by a variable frame time — which is what makes
replays bit-for-bit deterministic.

Collision approach: integrate and resolve one axis at a time (X first,
then Y). This is the classic platformer scheme: it avoids corner-snagging
and makes ground/ceiling detection unambiguous from the Y pass alone.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:  # avoid a circular import at runtime
    from .entities import MovingPlatform
    from .level import Level

DT = 1.0 / 60.0            # fixed timestep (s)
GRAVITY = 30.0             # tiles/s^2, downward (+y)
TERMINAL_VELOCITY = 18.0   # max fall speed, tiles/s
MOVE_ACCEL = 60.0          # run acceleration, tiles/s^2
AIR_ACCEL = 40.0           # air-control acceleration, tiles/s^2
GROUND_FRICTION = 50.0     # deceleration when no input on ground, tiles/s^2
AIR_DRAG = 4.0             # deceleration when no input in air, tiles/s^2
MAX_RUN_SPEED = 6.0        # tiles/s
JUMP_VELOCITY = 13.0       # initial upward speed (applied as -13), tiles/s
JUMP_CUT_MULTIPLIER = 0.5  # vy *= this when jump is released early
COYOTE_TICKS = 6           # ~0.10 s grace to jump after leaving a ledge
BUFFER_TICKS = 6           # ~0.10 s a jump press is remembered before landing
PLAYER_W = 0.8             # tiles
PLAYER_H = 0.9             # tiles

_EPS = 1e-9


@dataclass(frozen=True)
class InputState:
    """One tick of player input. Jump *presses* are derived from the
    rising edge of `jump` inside the physics step."""

    left: bool = False
    right: bool = False
    jump: bool = False


NEUTRAL = InputState()


@dataclass
class Player:
    x: float
    y: float
    w: float = PLAYER_W
    h: float = PLAYER_H
    vx: float = 0.0
    vy: float = 0.0
    grounded: bool = False
    coyote_ticks: int = 0
    buffer_ticks: int = 0
    prev_jump: bool = False
    facing: int = 1  # +1 right, -1 left
    # Index into the engine's moving-platform list while standing on one.
    ground_platform: Optional[int] = None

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


def _overlapping_tiles(x: float, y: float, w: float, h: float):
    """Yield tile coords overlapped by an AABB. The epsilon shrink means
    an AABB resting exactly flush against a tile does not count as
    overlapping it (feet on a floor, side against a wall)."""
    tx0 = math.floor(x + _EPS)
    tx1 = math.floor(x + w - _EPS)
    ty0 = math.floor(y + _EPS)
    ty1 = math.floor(y + h - _EPS)
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            yield tx, ty


def _solid_rects(player: Player, level: "Level",
                 platforms: list["MovingPlatform"]):
    """Yield (left, top, right, bottom, platform_index_or_None) for every
    solid tile / moving platform the player currently overlaps."""
    for tx, ty in _overlapping_tiles(player.x, player.y, player.w, player.h):
        if level.is_solid(tx, ty):
            yield (float(tx), float(ty), tx + 1.0, ty + 1.0, None)
    for i, plat in enumerate(platforms):
        if (player.x < plat.left + plat.w and player.right > plat.left
                and player.y < plat.top + plat.h and player.bottom > plat.top):
            yield (plat.left, plat.top, plat.left + plat.w, plat.top + plat.h, i)


def _approach(value: float, target: float, step: float) -> float:
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


def step_player(player: Player, level: "Level",
                platforms: list["MovingPlatform"], inp: InputState,
                dt: float = DT) -> None:
    """Advance the player by one fixed tick."""
    jump_pressed = inp.jump and not player.prev_jump
    jump_released = player.prev_jump and not inp.jump
    player.prev_jump = inp.jump

    # --- jump buffering: remember a press for BUFFER_TICKS ---
    if jump_pressed:
        player.buffer_ticks = BUFFER_TICKS
    elif player.buffer_ticks > 0:
        player.buffer_ticks -= 1

    # --- jumping (grounded, or inside the coyote window) ---
    if player.buffer_ticks > 0 and (player.grounded or player.coyote_ticks > 0):
        player.vy = -JUMP_VELOCITY
        player.grounded = False
        player.ground_platform = None
        player.coyote_ticks = 0
        player.buffer_ticks = 0
    elif jump_released and player.vy < 0.0:
        # Variable jump height: releasing early cuts the rise short.
        player.vy *= JUMP_CUT_MULTIPLIER

    # --- horizontal acceleration / friction ---
    direction = (1 if inp.right else 0) - (1 if inp.left else 0)
    if direction != 0:
        player.facing = direction
        accel = MOVE_ACCEL if player.grounded else AIR_ACCEL
        player.vx = _approach(player.vx, direction * MAX_RUN_SPEED, accel * dt)
    else:
        decel = GROUND_FRICTION if player.grounded else AIR_DRAG
        player.vx = _approach(player.vx, 0.0, decel * dt)

    # --- gravity with terminal velocity ---
    player.vy = min(player.vy + GRAVITY * dt, TERMINAL_VELOCITY)

    # --- move X, then resolve X collisions ---
    player.x += player.vx * dt
    if player.vx > 0.0:
        for left, _t, _r, _b, _i in _solid_rects(player, level, platforms):
            player.x = min(player.x, left - player.w)
            player.vx = 0.0
    elif player.vx < 0.0:
        for _l, _t, right, _b, _i in _solid_rects(player, level, platforms):
            player.x = max(player.x, right)
            player.vx = 0.0

    # --- move Y, then resolve Y collisions ---
    prev_bottom = player.bottom
    player.y += player.vy * dt
    was_grounded = player.grounded
    player.grounded = False
    player.ground_platform = None

    if player.vy >= 0.0:
        # Falling (or resting): land on the highest surface we overlap.
        landing_top: Optional[float] = None
        landing_platform: Optional[int] = None
        for _l, top, _r, _b, idx in _solid_rects(player, level, platforms):
            if landing_top is None or top < landing_top:
                landing_top, landing_platform = top, idx
        # One-way platforms: only catch the player if their feet were at
        # or above the platform top before this tick's move — that is
        # what lets the player jump up *through* them from below.
        for tx, ty in _overlapping_tiles(player.x, player.y, player.w, player.h):
            if level.is_one_way(tx, ty) and prev_bottom <= ty + 1e-6:
                if landing_top is None or ty < landing_top:
                    landing_top, landing_platform = float(ty), None
        if landing_top is not None:
            player.y = landing_top - player.h
            player.vy = 0.0
            player.grounded = True
            player.ground_platform = landing_platform
    else:
        # Rising: bonk on the lowest ceiling we overlap. One-way
        # platforms never block upward movement.
        ceiling_bottom: Optional[float] = None
        for _l, _t, _r, bottom, _i in _solid_rects(player, level, platforms):
            if ceiling_bottom is None or bottom > ceiling_bottom:
                ceiling_bottom = bottom
        if ceiling_bottom is not None:
            player.y = ceiling_bottom
            player.vy = 0.0

    # --- coyote timer: refreshed on ground, counts down in the air ---
    if player.grounded:
        player.coyote_ticks = COYOTE_TICKS
    elif was_grounded or player.coyote_ticks > 0:
        # The tick we walk off a ledge also consumes one coyote tick, so
        # the usable window is COYOTE_TICKS ticks after leaving ground.
        if player.coyote_ticks > 0:
            player.coyote_ticks -= 1
