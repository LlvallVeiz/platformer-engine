"""Command-line interface.

  python3 -m platformer_engine demo
      Scripted inputs on the bundled level; prints the outcome.
  python3 -m platformer_engine simulate --inputs RRRJ... [--level FILE]
      Run an input string (one char per tick: . L R J Q=left+jump
      E=right+jump) and print the final state + hash.
  python3 -m platformer_engine render [--inputs ...] [--tick N]
      Print the ASCII frame after N ticks (inputs padded with idle).
  python3 -m platformer_engine replay --inputs ... [--expected HASH]
      Run the inputs twice and verify both hashes match (and match
      --expected if given). Exit code 0 = verified, 1 = mismatch.
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional

from .engine import Engine, parse_input_string, replay
from .entities import MovingPlatform
from .level import DEFAULT_LEVEL, Level, load_level, parse_level
from .physics import InputState


def demo_platforms() -> list[MovingPlatform]:
    """Fresh moving platforms for the bundled demo level (a lift over the
    right-hand stretch). Fresh objects each call: platforms are stateful."""
    return [MovingPlatform(x=24.0, y=5.0, w=3.0, axis="x", distance=4.0, speed=1.0)]


def demo_inputs(ticks: int = 720) -> list[InputState]:
    """Scripted demo: run right, jump periodically (press, then release
    so the next press registers as a fresh jump)."""
    inputs: list[InputState] = []
    while len(inputs) < ticks:
        # Hold jump for 18 ticks (a 1-tick press would be jump-cut to a
        # hop), then run 30 ticks to land before the next jump.
        inputs.extend([InputState(right=True, jump=True)] * 18)
        inputs.extend([InputState(right=True)] * 30)
    return inputs[:ticks]


def _load(args) -> Level:
    if getattr(args, "level", None):
        return load_level(args.level)
    return parse_level(DEFAULT_LEVEL)


def _platforms_for(args) -> list[MovingPlatform]:
    # The bundled level gets its demo platform; custom levels are plain.
    return demo_platforms() if not getattr(args, "level", None) else []


def _summary(engine: Engine) -> str:
    p = engine.player
    return (
        f"ticks={engine.tick} pos=({p.x:.3f}, {p.y:.3f}) "
        f"coins={engine.coins_collected} health={engine.health} "
        f"lives={engine.lives} won={engine.won} game_over={engine.game_over}\n"
        f"hash={engine.state_hash()}"
    )


def cmd_demo(args) -> int:
    engine = Engine(parse_level(DEFAULT_LEVEL), platforms=demo_platforms())
    events = engine.run(demo_inputs())
    print("demo: scripted run on bundled level")
    print(_summary(engine))
    print(f"events: coins={events.count('coin')} stomps={events.count('stomp')} "
          f"damage={events.count('damage')} deaths={events.count('death')}")
    return 0


def cmd_simulate(args) -> int:
    engine = Engine(_load(args), platforms=_platforms_for(args))
    engine.run(parse_input_string(args.inputs))
    print(_summary(engine))
    return 0


def cmd_render(args) -> int:
    inputs = parse_input_string(args.inputs or "")
    if args.tick is not None:
        inputs = (inputs + [InputState()] * args.tick)[: args.tick]
    engine = Engine(_load(args), platforms=_platforms_for(args))
    engine.run(inputs)
    print(engine.render_ascii())
    print(_summary(engine))
    return 0


def cmd_replay(args) -> int:
    inputs = parse_input_string(args.inputs)
    first = replay(_load(args), inputs, platforms=_platforms_for(args))
    second = replay(_load(args), inputs, platforms=_platforms_for(args))
    h1, h2 = first.state_hash(), second.state_hash()
    print(f"run1 hash={h1}")
    print(f"run2 hash={h2}")
    ok = h1 == h2
    if args.expected:
        print(f"expected hash={args.expected}")
        ok = ok and h1 == args.expected
    print("replay verified: hashes match" if ok else "REPLAY MISMATCH")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="platformer_engine",
        description="Deterministic 2D platformer physics engine (stdlib only).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="scripted run on the bundled level")

    for name, help_text in [
        ("simulate", "run an input string and print the final state"),
        ("render", "print the ASCII frame at a tick"),
        ("replay", "verify replay determinism by hash"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--level", help="path to an ASCII level file "
                                       "(default: bundled level)")
        if name == "render":
            p.add_argument("--inputs", default="",
                           help="input string, one char per tick (. L R J Q E)")
            p.add_argument("--tick", type=int, default=None,
                           help="render after this many ticks (idle-padded)")
        else:
            p.add_argument("--inputs", required=True,
                           help="input string, one char per tick (. L R J Q E)")
        if name == "replay":
            p.add_argument("--expected", default=None,
                           help="expected final state hash to verify against")
    return parser


_COMMANDS = {
    "demo": cmd_demo,
    "simulate": cmd_simulate,
    "render": cmd_render,
    "replay": cmd_replay,
}


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return _COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
