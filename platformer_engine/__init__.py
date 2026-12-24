"""platformer_engine — a deterministic 2D platformer physics engine.

Pure Python standard library. Fixed 60 Hz timestep, AABB tile collision,
coyote time, jump buffering, one-way and moving platforms, patrolling
enemies, and hash-verified input replays.
"""

from .camera import Camera
from .engine import Engine, format_input_string, parse_input_string, replay
from .entities import Enemy, MovingPlatform
from .level import DEFAULT_LEVEL, Level, LevelError, load_level, parse_level
from .physics import DT, InputState, NEUTRAL, Player

__all__ = [
    "Camera",
    "DT",
    "DEFAULT_LEVEL",
    "Enemy",
    "Engine",
    "InputState",
    "Level",
    "LevelError",
    "MovingPlatform",
    "NEUTRAL",
    "Player",
    "format_input_string",
    "load_level",
    "parse_level",
    "replay",
    "parse_input_string",
]

__version__ = "1.0.0"
