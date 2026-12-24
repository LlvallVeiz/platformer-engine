"""Game engine: ties level, player physics, entities and rules together.

One `step()` = one fixed tick (DT = 1/60 s). The engine is fully
deterministic: no randomness, no wall-clock reads. Recording the input
sequence and replaying it through a fresh engine therefore reproduces
the exact same final state, which `state_hash()` fingerprints.

Rules implemented:
  * coins: collected once on overlap
  * spikes / enemy side-hit: 1 damage + knockback + brief invulnerability
  * enemy stomp (falling onto its head): enemy dies, player bounces
  * goal tile: win
  * health reaches 0, or falling out of the world: lose a life and
    respawn at spawn with full health; 0 lives left = game over.
    Collected coins and defeated enemies stay collected/defeated.
"""

from __future__ import annotations

import hashlib
import math
from typing import Iterable, Optional

from .camera import Camera
from .entities import ENEMY_H, ENEMY_W, Enemy, MovingPlatform
from .level import Level
from .physics import DT, InputState, NEUTRAL, PLAYER_H, PLAYER_W, Player, step_player

MAX_HEALTH = 3
START_LIVES = 3
INVULNERABLE_TICKS = 60       # 1.0 s of mercy invulnerability after a hit
STOMP_BOUNCE_VELOCITY = 8.0   # upward speed after stomping, tiles/s
KNOCKBACK_X = 4.0             # tiles/s away from the hazard
KNOCKBACK_Y = 7.0             # upward pop on damage, tiles/s
FALL_MARGIN = 2.0             # tiles below the level before death

# Input-string encoding, one character per tick:
#   '.' idle   'L' left   'R' right   'J' jump
#   'Q' left+jump        'E' right+jump
_INPUT_CHARS = {
    ".": InputState(),
    "-": InputState(),
    "L": InputState(left=True),
    "R": InputState(right=True),
    "J": InputState(jump=True),
    "Q": InputState(left=True, jump=True),
    "E": InputState(right=True, jump=True),
}
_CHAR_FOR_INPUT = {v: k for k, v in _INPUT_CHARS.items() if k != "-"}


def parse_input_string(text: str) -> list[InputState]:
    """Decode an input string (see encoding above). Whitespace ignored."""
    inputs = []
    for ch in text:
        if ch.isspace():
            continue
        key = ch.upper()
        if key not in _INPUT_CHARS:
            raise ValueError(
                f"invalid input character {ch!r}; use one of . L R J Q E"
            )
        inputs.append(_INPUT_CHARS[key])
    return inputs


def format_input_string(inputs: Iterable[InputState]) -> str:
    return "".join(_CHAR_FOR_INPUT[inp] for inp in inputs)


def _aabb_overlap(ax: float, ay: float, aw: float, ah: float,
                  bx: float, by: float, bw: float, bh: float) -> bool:
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by


class Engine:
    def __init__(self, level: Level,
                 platforms: Optional[list[MovingPlatform]] = None,
                 health: int = MAX_HEALTH, lives: int = START_LIVES):
        self.level = level
        self.platforms = platforms if platforms is not None else []
        sx, sy = level.spawn_position(PLAYER_W, PLAYER_H)
        self.player = Player(x=sx, y=sy)
        self.enemies = [
            Enemy(x=tx + (1.0 - ENEMY_W) / 2.0, y=ty + 1.0 - ENEMY_H)
            for tx, ty in level.enemy_spawns
        ]
        self.coins_remaining: set[tuple[int, int]] = set(level.coins)
        self.coins_collected = 0
        self.max_health = health
        self.health = health
        self.lives = lives
        self.tick = 0
        self.won = False
        self.game_over = False
        self.invulnerable_ticks = 0
        self.recorded_inputs: list[InputState] = []
        self.camera = Camera()
        self.camera.follow(*self.player.center, level.width, level.height)

    # ------------------------------------------------------------------
    # core step
    # ------------------------------------------------------------------
    def step(self, inp: InputState = NEUTRAL) -> list[str]:
        """Advance one tick. Returns event names that happened this tick
        (e.g. 'coin', 'stomp', 'damage', 'respawn', 'win', 'game_over')."""
        events: list[str] = []
        if self.won or self.game_over:
            return events
        self.recorded_inputs.append(inp)
        self.tick += 1
        player = self.player

        # 1. Moving platforms advance; carry a player standing on one.
        for i, plat in enumerate(self.platforms):
            dx, dy = plat.update(self.tick, DT)
            if player.grounded and player.ground_platform == i:
                player.x += dx
                player.y += dy

        prev_bottom = player.bottom
        prev_vy = player.vy

        # 2. Player physics (input, gravity, tile collision).
        step_player(player, self.level, self.platforms, inp, DT)

        # 3. Enemies patrol.
        for enemy in self.enemies:
            enemy.update(self.level, DT)

        # 4. Interactions.
        self._collect_coins(events)
        self._check_spikes(events)
        self._check_enemies(events, prev_bottom, prev_vy)
        self._check_goal(events)

        # 5. Falling out of the world.
        if not self.won and player.y > self.level.height + FALL_MARGIN:
            self._die(events)

        if self.invulnerable_ticks > 0:
            self.invulnerable_ticks -= 1
        self.camera.follow(*player.center, self.level.width, self.level.height)
        return events

    def run(self, inputs: Iterable[InputState]) -> list[str]:
        """Step through an input sequence; returns all events in order."""
        all_events: list[str] = []
        for inp in inputs:
            all_events.extend(self.step(inp))
        return all_events

    # ------------------------------------------------------------------
    # interactions
    # ------------------------------------------------------------------
    def _collect_coins(self, events: list[str]) -> None:
        p = self.player
        for tx, ty in sorted(self.coins_remaining):
            if _aabb_overlap(p.x, p.y, p.w, p.h, tx + 0.25, ty + 0.25, 0.5, 0.5):
                self.coins_remaining.discard((tx, ty))
                self.coins_collected += 1
                events.append("coin")

    def _check_spikes(self, events: list[str]) -> None:
        p = self.player
        for tx, ty in self.level.spikes:
            # Spike hitbox is the lower half of the tile (the pointy part
            # you actually touch when walking into it).
            if _aabb_overlap(p.x, p.y, p.w, p.h, tx + 0.1, ty + 0.5, 0.8, 0.5):
                self._damage(events, hazard_center_x=tx + 0.5)
                return

    def _check_enemies(self, events: list[str],
                       prev_bottom: float, prev_vy: float) -> None:
        p = self.player
        for enemy in self.enemies:
            if not enemy.alive:
                continue
            if not _aabb_overlap(p.x, p.y, p.w, p.h,
                                 enemy.x, enemy.y, enemy.w, enemy.h):
                continue
            # Stomp: player was falling and their feet were at/above the
            # enemy's head before this tick's move.
            if prev_vy > 0.0 and prev_bottom <= enemy.top + 0.35:
                enemy.alive = False
                p.vy = -STOMP_BOUNCE_VELOCITY
                p.grounded = False
                events.append("stomp")
            else:
                self._damage(events, hazard_center_x=enemy.center[0])

    def _check_goal(self, events: list[str]) -> None:
        p = self.player
        gx, gy = self.level.goal
        if _aabb_overlap(p.x, p.y, p.w, p.h, gx, gy, 1.0, 1.0):
            self.won = True
            events.append("win")

    def _damage(self, events: list[str], hazard_center_x: float) -> None:
        if self.invulnerable_ticks > 0 or self.won or self.game_over:
            return
        self.health -= 1
        events.append("damage")
        if self.health <= 0:
            self._die(events)
            return
        self.invulnerable_ticks = INVULNERABLE_TICKS
        p = self.player
        away = -1.0 if p.center[0] < hazard_center_x else 1.0
        p.vx = away * KNOCKBACK_X
        p.vy = -KNOCKBACK_Y
        p.grounded = False
        p.ground_platform = None

    def _die(self, events: list[str]) -> None:
        self.lives -= 1
        events.append("death")
        if self.lives <= 0:
            self.game_over = True
            events.append("game_over")
            return
        sx, sy = self.level.spawn_position(PLAYER_W, PLAYER_H)
        p = self.player
        p.x, p.y = sx, sy
        p.vx = p.vy = 0.0
        p.grounded = False
        p.ground_platform = None
        p.coyote_ticks = p.buffer_ticks = 0
        self.health = self.max_health
        self.invulnerable_ticks = INVULNERABLE_TICKS
        events.append("respawn")

    # ------------------------------------------------------------------
    # state / replay
    # ------------------------------------------------------------------
    def state_dict(self) -> dict:
        p = self.player
        return {
            "tick": self.tick,
            "player_x": round(p.x, 6),
            "player_y": round(p.y, 6),
            "player_vx": round(p.vx, 6),
            "player_vy": round(p.vy, 6),
            "coins_collected": self.coins_collected,
            "coins_remaining": sorted(self.coins_remaining),
            "health": self.health,
            "lives": self.lives,
            "won": self.won,
            "game_over": self.game_over,
            "enemies": [
                [round(e.x, 6), round(e.y, 6), e.direction, e.alive]
                for e in self.enemies
            ],
        }

    def state_hash(self) -> str:
        """SHA-256 fingerprint of the quantized state. Two runs with the
        same level + inputs must produce the same hash."""
        p = self.player
        parts = [
            str(self.tick),
            str(round(p.x * 1000)),
            str(round(p.y * 1000)),
            str(round(p.vx * 1000)),
            str(round(p.vy * 1000)),
            str(self.coins_collected),
            str(self.health),
            str(self.lives),
            str(int(self.won)),
            str(int(self.game_over)),
        ]
        for e in self.enemies:
            parts.append(f"{round(e.x * 1000)},{e.direction},{int(e.alive)}")
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

    def render_ascii(self) -> str:
        """Render the current frame as ASCII: level tiles with coins that
        remain, live enemies ('E'), moving platforms ('-') and the player
        ('P') overlaid."""
        grid = [list(row) for row in self.level.rows]
        for ty in range(self.level.height):
            for tx in range(self.level.width):
                if grid[ty][tx] == "o" and (tx, ty) not in self.coins_remaining:
                    grid[ty][tx] = "."
                elif grid[ty][tx] in ("S", "E"):
                    grid[ty][tx] = "."
        for plat in self.platforms:
            ty = math.floor(plat.top)
            for tx in range(math.floor(plat.left), math.floor(plat.left + plat.w)):
                if 0 <= tx < self.level.width and 0 <= ty < self.level.height:
                    grid[ty][tx] = "-"
        for enemy in self.enemies:
            if enemy.alive:
                tx, ty = math.floor(enemy.center[0]), math.floor(enemy.center[1])
                if 0 <= tx < self.level.width and 0 <= ty < self.level.height:
                    grid[ty][tx] = "E"
        p = self.player
        tx, ty = math.floor(p.center[0]), math.floor(p.center[1])
        if 0 <= tx < self.level.width and 0 <= ty < self.level.height:
            grid[ty][tx] = "P"
        return "\n".join("".join(row) for row in grid)


def replay(level: Level, inputs: Iterable[InputState],
           platforms: Optional[list[MovingPlatform]] = None) -> Engine:
    """Run `inputs` through a fresh engine and return it (check
    `engine.state_hash()` against the original run to verify a replay).
    Note: pass fresh MovingPlatform objects — they carry mutable state."""
    engine = Engine(level, platforms=platforms)
    engine.run(inputs)
    return engine
