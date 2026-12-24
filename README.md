# platformer-engine

A 2D platformer physics engine written from scratch in pure Python
(standard library only — no pygame, no dependencies). It simulates a
tile-based platformer at a **fixed 60 Hz timestep** with deterministic,
hash-verified input replays: the same level plus the same input sequence
always produces the exact same final state.

## Quick start

Requires Python 3.10+. From the repository root:

```bash
python3 -m platformer_engine demo
```

```
demo: scripted run on bundled level
ticks=325 pos=(34.200, 6.100) coins=4 health=3 lives=3 won=True game_over=False
hash=39e554c7de74515ae21bb9731760ab5718b86ec84d6cf8ebd15d09738ba11064
events: coins=4 stomps=1 damage=0 deaths=0
```

Run the test suite (50 tests):

```bash
python3 -m unittest discover -s tests -v
```

## CLI

| Command | What it does |
|---|---|
| `python3 -m platformer_engine demo` | Scripted inputs on the bundled level; prints outcome (ticks, position, coins, health, lives, win, state hash, event counts). |
| `python3 -m platformer_engine simulate --inputs RRRJ... [--level FILE]` | Run an input string and print the final state + hash. |
| `python3 -m platformer_engine render [--inputs ...] [--tick N] [--level FILE]` | Print the ASCII frame after N ticks (inputs padded with idle). |
| `python3 -m platformer_engine replay --inputs ... [--expected HASH] [--level FILE]` | Run the inputs twice, verify both hashes match (and match `--expected` if given). Exit 0 = verified, 1 = mismatch. |

**Input encoding** — one character per tick (1/60 s), whitespace ignored:

| Char | Meaning |
|---|---|
| `.` | idle |
| `L` / `R` | hold left / right |
| `J` | hold jump |
| `Q` | left + jump |
| `E` | right + jump |

Holding jump matters: releasing it early cuts the jump short (variable
jump height), so a full jump is e.g. `EEEEEEEEEEEEEEEEEE` (18 ticks)
followed by `R...`, not a single `E`.

## Levels

Levels are ASCII tilemaps (see `examples/level1.txt`, the bundled level):

```
........................................
..........o.o.o.........o.o.............
.........=======.......=====............
..S..........E..............^......G....
########################################
```

| Char | Tile |
|---|---|
| `#` | solid block |
| `=` | one-way platform (jump up through it, land on top) |
| `^` | spikes (damage) |
| `o` | coin |
| `S` | player spawn (exactly one) |
| `G` | goal (exactly one) |
| `E` | patrolling enemy spawn |
| `.` or space | empty |

Malformed levels raise `LevelError`: empty input, ragged rows, unknown
characters, missing/duplicate spawn, missing/duplicate goal.

Moving platforms are defined programmatically (they need motion
parameters an ASCII map can't express):

```python
from platformer_engine import Engine, MovingPlatform, parse_level

platforms = [MovingPlatform(x=24.0, y=5.0, w=3.0, axis="x",
                            distance=4.0, speed=1.0)]
engine = Engine(parse_level(open("examples/level1.txt").read()),
                platforms=platforms)
```

## Units and physics constants

Everything is in **tile units**: 1 tile = 1.0 unit, x right, **y down**
(screen coordinates, so gravity is positive and jump velocity negative).
Velocities are tiles/second, accelerations tiles/second². The player is
0.8 × 0.9 tiles; enemies are 0.8 × 0.8.

| Constant | Value | Meaning |
|---|---|---|
| `DT` | 1/60 s | fixed timestep — never variable frame time |
| `GRAVITY` | 30 tiles/s² | downward acceleration |
| `TERMINAL_VELOCITY` | 18 tiles/s | max fall speed |
| `MOVE_ACCEL` / `AIR_ACCEL` | 60 / 40 tiles/s² | run / air-control acceleration |
| `GROUND_FRICTION` / `AIR_DRAG` | 50 / 4 tiles/s² | deceleration with no input |
| `MAX_RUN_SPEED` | 6 tiles/s | top run speed |
| `JUMP_VELOCITY` | 13 tiles/s | initial upward speed (≈2.8-tile jump apex) |
| `JUMP_CUT_MULTIPLIER` | 0.5 | `vy` multiplier when jump is released early |
| `COYOTE_TICKS` | 6 (~0.10 s) | jump grace after leaving a ledge |
| `BUFFER_TICKS` | 6 (~0.10 s) | how long a jump press is remembered |
| `STOMP_BOUNCE_VELOCITY` | 8 tiles/s | bounce after stomping an enemy |
| `INVULNERABLE_TICKS` | 60 (1.0 s) | mercy invulnerability after damage |

All constants live in `platformer_engine/physics.py` (game-rule constants
such as health/lives in `platformer_engine/engine.py`).

## What's implemented

- **Player physics** — gravity, run acceleration/friction, max run
  speed, variable-height jump (jump cut), coyote time, jump buffering,
  terminal velocity, ground detection.
- **Collision** — axis-separated AABB vs. tiles (resolve X, then Y),
  which avoids corner-snagging and makes ground/ceiling detection
  unambiguous. One-way platforms only catch the player when falling with
  feet at/above the platform top, so you can jump up through them.
- **Moving platforms** — kinematic ping-pong along one axis; position is
  a pure triangle-wave function of the tick number (no integration
  drift). A player standing on one is carried by its per-tick delta.
- **Enemies** — patrol at constant speed, turn at walls and ledge edges.
  Stomping (falling onto the head) kills the enemy and bounces the
  player; a side hit damages the player with knockback.
- **Game rules** — coins collected once, spike damage, goal = win,
  3 health / 3 lives, death (health 0 or falling out of the world)
  respawns at spawn with full health, 0 lives = game over. Collected
  coins and defeated enemies stay collected/defeated after respawn.
- **Deterministic replay** — every tick's input is recorded
  (`engine.recorded_inputs`, encodable via `format_input_string`).
  `engine.state_hash()` is a SHA-256 over the quantized state (tick,
  position/velocity, coins, health, lives, win/game-over, enemy states);
  replaying the inputs through a fresh engine reproduces it exactly.
  There is no randomness anywhere in the simulation.
- **Camera** — pure-math module: follows a target with a centred
  deadzone, clamped to level bounds (levels smaller than the view pin
  the camera to 0 on that axis).

## Architecture

```
platformer_engine/
  level.py     ASCII tilemap parsing + validation (Level, parse_level)
  physics.py   constants, InputState, Player, axis-separated AABB step
  entities.py  MovingPlatform (triangle-wave), Enemy (patrol AI)
  engine.py    Engine: tick order, interactions, damage/respawn,
               recording, state hash, ASCII rendering, replay()
  camera.py    deadzone follow + level-bounds clamp (pure math)
  cli.py       demo / simulate / render / replay subcommands
  __main__.py  python3 -m platformer_engine entry point
examples/
  level1.txt   bundled demo level
tests/
  test_physics.py            gravity, collision, coyote/buffer, one-way,
                             moving platforms
  test_engine.py             enemies, coins, spikes, goal, respawn, replay
  test_level_camera_cli.py   parsing errors, camera math, CLI smoke tests
```

One `Engine.step()` is one tick, in this order: moving platforms advance
and carry the player → player physics (input, gravity, X collision, Y
collision) → enemies patrol → interactions (coins, spikes, enemies,
goal) → fall-out-of-world check → camera update. It returns the list of
event names that happened that tick (`"coin"`, `"stomp"`, `"damage"`,
`"death"`, `"respawn"`, `"win"`, `"game_over"`).

Programmatic use:

```python
from platformer_engine import Engine, parse_input_string, parse_level, DEFAULT_LEVEL

engine = Engine(parse_level(DEFAULT_LEVEL))
events = engine.run(parse_input_string("E" * 18 + "R" * 42))
print(engine.state_dict())
print(engine.state_hash())
print(engine.render_ascii())
```

## Limitations

- No rendering beyond ASCII frames, no sound, no gamepad/keyboard input
  loop — this is the simulation core a renderer would sit on top of.
- Enemies don't fall or jump; they patrol the row they spawn on and
  turn at walls/edges. One enemy type only.
- Moving platforms are solid from all sides (not one-way) and follow a
  fixed ping-pong path; no switches, crumbling, or rotating platforms.
- Slopes, ladders, swimming, wall-jumps and dashing are not implemented.
- Collision is discrete per tick (no swept/continuous collision); at
  60 Hz and the speeds above, tunnelling through 1-tile geometry cannot
  occur, but much higher custom velocities could tunnel.
- The state hash quantizes positions to 1/1000 tile; it verifies replay
  equality, not cryptographic integrity.
