"""Player physics tests: gravity, collision, coyote/buffer, one-way and
moving platforms."""

import unittest

from platformer_engine import Engine, InputState, MovingPlatform, parse_level
from platformer_engine.physics import MAX_RUN_SPEED, TERMINAL_VELOCITY

RIGHT = InputState(right=True)
LEFT = InputState(left=True)
JUMP = InputState(jump=True)
IDLE = InputState()


def make(*rows):
    """Pad rows to equal width and parse."""
    width = max(len(r) for r in rows)
    return parse_level("\n".join(r.ljust(width, ".") for r in rows))


FLAT = lambda: make(  # noqa: E731 - tiny level factory
    "..........",
    ".S......G.",
    "##########",
)


def settled(engine, ticks=5):
    for _ in range(ticks):
        engine.step(IDLE)
    return engine


class TestGravityAndGround(unittest.TestCase):
    def test_gravity_accelerates_fall(self):
        level = make(".S......G.", *[".........."] * 12, "##########")
        e = Engine(level)
        y0 = e.player.y
        for _ in range(10):
            e.step(IDLE)
        self.assertGreater(e.player.y, y0)
        self.assertAlmostEqual(e.player.vy, 30.0 * 10 / 60.0, places=6)

    def test_terminal_velocity_caps_fall(self):
        level = make(".S......G.", *[".........."] * 40, "##########")
        e = Engine(level)
        for _ in range(120):
            e.step(IDLE)
        self.assertEqual(e.player.vy, TERMINAL_VELOCITY)

    def test_landing_on_ground(self):
        e = settled(Engine(FLAT()))
        self.assertTrue(e.player.grounded)
        self.assertEqual(e.player.vy, 0.0)
        self.assertAlmostEqual(e.player.bottom, 2.0)  # ground tile row 2

    def test_run_accelerates_to_max_speed(self):
        e = settled(Engine(make("....................", ".S...............G.",
                                "####################")))
        for _ in range(60):
            e.step(RIGHT)
        self.assertAlmostEqual(e.player.vx, MAX_RUN_SPEED)

    def test_ground_friction_stops_player(self):
        e = settled(Engine(make("....................", ".S...............G.",
                                "####################")))
        for _ in range(30):
            e.step(RIGHT)
        x_moving = e.player.x
        for _ in range(60):
            e.step(IDLE)
        self.assertEqual(e.player.vx, 0.0)
        self.assertGreater(e.player.x, x_moving)  # slid, then stopped


class TestTileCollision(unittest.TestCase):
    def test_wall_collision_stops_player(self):
        e = settled(Engine(make("...#......", ".S.#....G.", "##########")))
        for _ in range(120):
            e.step(RIGHT)
        self.assertAlmostEqual(e.player.right, 3.0)  # wall tile column 3
        self.assertEqual(e.player.vx, 0.0)

    def test_ceiling_bonk(self):
        e = settled(Engine(make("##########", ".S......G.", "##########")))
        min_y = e.player.y
        for _ in range(60):
            e.step(JUMP)
            min_y = min(min_y, e.player.y)
        self.assertAlmostEqual(min_y, 1.0)  # head flush with ceiling bottom
        self.assertTrue(e.player.grounded)  # and fell back down

    def test_jump_leaves_ground_and_lands(self):
        e = settled(Engine(FLAT()))
        e.step(JUMP)
        self.assertLess(e.player.vy, 0.0)
        self.assertFalse(e.player.grounded)
        for _ in range(90):
            e.step(JUMP)
        self.assertTrue(e.player.grounded)
        self.assertAlmostEqual(e.player.bottom, 2.0)


class TestJumpFeel(unittest.TestCase):
    def _run_off_ledge(self):
        e = settled(Engine(make("............", ".S........G.", "#####.......")))
        while e.player.grounded:
            e.step(RIGHT)
        return e  # first airborne tick has just happened

    def test_coyote_jump_works_within_window(self):
        e = self._run_off_ledge()
        for _ in range(3):  # ~0.05 s after leaving the ledge
            e.step(IDLE)
        e.step(JUMP)
        self.assertLess(e.player.vy, 0.0)

    def test_coyote_jump_fails_after_window(self):
        e = self._run_off_ledge()
        for _ in range(12):  # 0.2 s — coyote window (0.1 s) expired
            e.step(IDLE)
        e.step(JUMP)
        self.assertGreater(e.player.vy, 0.0)  # still falling

    def test_jump_buffer_fires_on_landing(self):
        level = make(".S......G.", *[".........."] * 8, "##########")
        e = Engine(level)
        # Fall until just above the ground, then press jump early.
        while e.player.bottom < 8.65:
            e.step(IDLE)
        self.assertFalse(e.player.grounded)
        jumped = False
        for _ in range(12):
            e.step(JUMP)  # press (buffered) then hold
            if e.player.vy < 0.0:
                jumped = True
                break
        self.assertTrue(jumped, "buffered jump never fired after landing")

    def test_variable_jump_height(self):
        def apex(hold_ticks):
            e = settled(Engine(FLAT()))
            min_y = e.player.y
            for i in range(90):
                e.step(JUMP if i < hold_ticks else IDLE)
                min_y = min(min_y, e.player.y)
            return min_y

        held = apex(60)     # full-height jump
        tapped = apex(2)    # released early -> jump cut
        self.assertLess(held, tapped - 0.5)


class TestOneWayPlatforms(unittest.TestCase):
    LEVEL = staticmethod(lambda: make(
        "..........",
        ".........G",
        "...===....",
        "....S.....",
        "##########",
    ))

    def test_jump_up_through_then_land_on_top(self):
        e = settled(Engine(self.LEVEL()))
        min_bottom = e.player.bottom
        for _ in range(120):
            e.step(JUMP)
            min_bottom = min(min_bottom, e.player.bottom)
        self.assertLess(min_bottom, 2.0)            # passed through from below
        self.assertTrue(e.player.grounded)
        self.assertAlmostEqual(e.player.bottom, 2.0)  # landed on platform top

    def test_fall_onto_one_way_from_above(self):
        e = Engine(self.LEVEL())
        e.player.y = 0.0  # above the platform, aligned with it
        for _ in range(60):
            e.step(IDLE)
        self.assertTrue(e.player.grounded)
        self.assertAlmostEqual(e.player.bottom, 2.0)


class TestMovingPlatforms(unittest.TestCase):
    def test_horizontal_platform_carries_player(self):
        plat = MovingPlatform(x=2.0, y=4.0, w=3.0, axis="x",
                              distance=4.0, speed=1.0)
        e = Engine(make("................", ".S............G.",
                        *["................"] * 5, "################"),
                   platforms=[plat])
        e.player.x, e.player.y = 2.5, 4.0 - e.player.h
        e.step(IDLE)  # settle onto the platform
        self.assertTrue(e.player.grounded)
        self.assertEqual(e.player.ground_platform, 0)
        x0 = e.player.x
        for _ in range(60):  # 1 second, platform moves 1 tile
            e.step(IDLE)
        self.assertGreater(e.player.x - x0, 0.8)
        self.assertTrue(e.player.grounded)

    def test_platform_position_is_deterministic_triangle_wave(self):
        plat = MovingPlatform(x=0.0, y=0.0, axis="x", distance=2.0, speed=1.0)
        self.assertEqual(plat.position_at(0, 1 / 60), (0.0, 0.0))
        self.assertAlmostEqual(plat.position_at(120, 1 / 60)[0], 2.0)  # far end
        self.assertAlmostEqual(plat.position_at(240, 1 / 60)[0], 0.0)  # back

    def test_invalid_platform_axis_rejected(self):
        with self.assertRaises(ValueError):
            MovingPlatform(x=0.0, y=0.0, axis="z")


if __name__ == "__main__":
    unittest.main()
