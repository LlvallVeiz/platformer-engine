"""Level parsing, camera math, and CLI smoke tests."""

import contextlib
import io
import unittest
from pathlib import Path

from platformer_engine import Camera, LevelError, load_level, parse_level
from platformer_engine.cli import main

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestLevelParsing(unittest.TestCase):
    def test_valid_level_fields(self):
        level = parse_level("....\n.SoG\n#=^#\n")
        self.assertEqual((level.width, level.height), (4, 3))
        self.assertEqual(level.spawn, (1, 1))
        self.assertEqual(level.goal, (3, 1))
        self.assertIn((2, 1), level.coins)
        self.assertIn((0, 2), level.solid)
        self.assertIn((1, 2), level.one_way)
        self.assertIn((2, 2), level.spikes)

    def test_bundled_example_level_loads(self):
        level = load_level(REPO_ROOT / "examples" / "level1.txt")
        self.assertEqual(level.width, 40)
        self.assertEqual(len(level.enemy_spawns), 1)
        self.assertEqual(len(level.coins), 5)

    def test_empty_level_rejected(self):
        with self.assertRaises(LevelError):
            parse_level("")

    def test_ragged_rows_rejected(self):
        with self.assertRaises(LevelError):
            parse_level(".S.G\n###\n")

    def test_unknown_character_rejected(self):
        with self.assertRaises(LevelError):
            parse_level(".S?G\n####\n")

    def test_missing_spawn_rejected(self):
        with self.assertRaises(LevelError):
            parse_level("...G\n####\n")

    def test_duplicate_spawn_rejected(self):
        with self.assertRaises(LevelError):
            parse_level(".SSG\n####\n")

    def test_missing_goal_rejected(self):
        with self.assertRaises(LevelError):
            parse_level(".S..\n####\n")


class TestCamera(unittest.TestCase):
    def test_deadzone_keeps_camera_still(self):
        cam = Camera(view_w=16, view_h=9, deadzone_w=4, deadzone_h=3, x=10, y=5)
        # Deadzone spans x 16..20, y 8..11 in world coords.
        cam.follow(18.0, 9.5, level_w=100, level_h=50)
        self.assertEqual((cam.x, cam.y), (10, 5))

    def test_camera_follows_past_deadzone(self):
        cam = Camera(view_w=16, view_h=9, deadzone_w=4, deadzone_h=3, x=10, y=5)
        cam.follow(22.0, 9.5, level_w=100, level_h=50)  # 2 past right edge
        self.assertEqual(cam.x, 12)
        cam.follow(15.0, 9.5, level_w=100, level_h=50)  # 3 past left edge
        self.assertEqual(cam.x, 9)

    def test_camera_clamps_to_level_bounds(self):
        cam = Camera(view_w=16, view_h=9)
        cam.follow(0.0, 0.0, level_w=40, level_h=20)
        self.assertEqual((cam.x, cam.y), (0.0, 0.0))
        cam.follow(40.0, 20.0, level_w=40, level_h=20)
        self.assertEqual((cam.x, cam.y), (24.0, 11.0))  # level - view

    def test_camera_pins_when_level_smaller_than_view(self):
        cam = Camera(view_w=16, view_h=9, x=3, y=3)
        cam.follow(5.0, 5.0, level_w=10, level_h=6)
        self.assertEqual((cam.x, cam.y), (0.0, 0.0))


def run_cli(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(argv)
    return code, out.getvalue()


class TestCli(unittest.TestCase):
    def test_demo_runs_and_wins(self):
        code, out = run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("won=True", out)
        self.assertIn("hash=", out)

    def test_simulate_prints_state(self):
        code, out = run_cli(["simulate", "--inputs", "R" * 60])
        self.assertEqual(code, 0)
        self.assertIn("ticks=60", out)
        self.assertIn("hash=", out)

    def test_render_shows_player(self):
        code, out = run_cli(["render", "--tick", "30", "--inputs", "R" * 30])
        self.assertEqual(code, 0)
        self.assertIn("P", out)
        self.assertIn("ticks=30", out)

    def test_replay_verifies(self):
        code, out = run_cli(["replay", "--inputs", "E" * 18 + "R" * 42])
        self.assertEqual(code, 0)
        self.assertIn("replay verified", out)

    def test_replay_wrong_expected_hash_fails(self):
        code, out = run_cli(["replay", "--inputs", "R" * 10,
                             "--expected", "0" * 64])
        self.assertEqual(code, 1)
        self.assertIn("MISMATCH", out)


if __name__ == "__main__":
    unittest.main()
