"""Engine rules tests: enemies, coins, spikes, goal, respawn, replay."""

import unittest

from platformer_engine import (
    DEFAULT_LEVEL,
    Engine,
    InputState,
    format_input_string,
    parse_input_string,
    parse_level,
    replay,
)
from platformer_engine.cli import demo_platforms

RIGHT = InputState(right=True)
IDLE = InputState()


def make(*rows):
    width = max(len(r) for r in rows)
    return parse_level("\n".join(r.ljust(width, ".") for r in rows))


def settled(engine, ticks=5):
    for _ in range(ticks):
        engine.step(IDLE)
    return engine


ENEMY_LEVEL = lambda: make(  # noqa: E731
    "..............",
    ".S...E......G.",
    "##############",
)


class TestEnemies(unittest.TestCase):
    def test_enemy_patrols_and_turns_at_wall(self):
        e = Engine(make("#............#", "#S...E.....G.#", "##############"))
        e.invulnerable_ticks = 100000  # keep the player out of the way
        directions = set()
        for _ in range(900):
            e.step(IDLE)
            directions.add(e.enemies[0].direction)
            self.assertGreaterEqual(e.enemies[0].x, 0.9)
            self.assertLessEqual(e.enemies[0].right, 13.1)
        self.assertEqual(directions, {1, -1})  # turned around

    def test_enemy_turns_at_ledge_edge(self):
        e = Engine(make("..............", ".S....E.....G.", "####.#####...."))
        directions = set()
        for _ in range(400):
            e.step(IDLE)
            directions.add(e.enemies[0].direction)
            # Ground segment under the enemy is columns 5..9.
            self.assertGreaterEqual(e.enemies[0].x, 4.9)
            self.assertLessEqual(e.enemies[0].right, 10.1)
        self.assertEqual(directions, {1, -1})

    def test_stomp_kills_enemy_and_bounces(self):
        e = settled(Engine(ENEMY_LEVEL()))
        enemy = e.enemies[0]
        e.player.x = enemy.x
        e.player.y = enemy.top - 1.2
        e.player.vy = 5.0
        events = []
        for _ in range(30):
            events += e.step(IDLE)
            if "stomp" in events:
                break
        self.assertIn("stomp", events)
        self.assertFalse(enemy.alive)
        self.assertLess(e.player.vy, 0.0)  # bounce
        self.assertEqual(e.health, 3)      # no damage taken

    def test_side_hit_damages_player(self):
        e = settled(Engine(ENEMY_LEVEL()))
        enemy = e.enemies[0]
        e.player.x = enemy.x - 0.7  # overlapping the enemy's side
        e.player.y = 2.0 - e.player.h
        events = e.step(IDLE)
        self.assertIn("damage", events)
        self.assertEqual(e.health, 2)
        self.assertTrue(enemy.alive)
        self.assertLess(e.player.vx, 0.0)  # knocked back away


class TestPickupsAndHazards(unittest.TestCase):
    def test_coin_collected_exactly_once(self):
        e = settled(Engine(make("..........", ".So.....G.", "##########")))
        for _ in range(30):
            e.step(RIGHT)
        self.assertEqual(e.coins_collected, 1)
        for _ in range(60):  # loiter where the coin was
            e.step(IDLE)
        self.assertEqual(e.coins_collected, 1)

    def test_spike_damages_player(self):
        e = settled(Engine(make("..........", ".S.^....G.", "##########")))
        events = []
        for _ in range(120):
            events += e.step(RIGHT)
            if "damage" in events:
                break
        self.assertIn("damage", events)
        self.assertEqual(e.health, 2)

    def test_invulnerability_prevents_double_damage(self):
        e = settled(Engine(make("..........", ".S.^....G.", "##########")))
        e.player.x = 3.1  # standing on the spike tile
        e.step(IDLE)
        self.assertEqual(e.health, 2)
        e.player.x = 3.1  # knockback moved us; step back on immediately
        e.player.y = 2.0 - e.player.h
        e.step(IDLE)
        self.assertEqual(e.health, 2)  # still invulnerable


class TestGoalDeathRespawn(unittest.TestCase):
    def test_reaching_goal_wins(self):
        e = settled(Engine(make("..........", ".S......G.", "##########")))
        events = []
        for _ in range(300):
            events += e.step(RIGHT)
            if e.won:
                break
        self.assertTrue(e.won)
        self.assertIn("win", events)

    def test_fall_out_of_world_respawns(self):
        e = settled(Engine(make("............", ".S........G.", "#####.......")))
        events = []
        for _ in range(600):
            events += e.step(RIGHT)
            if "respawn" in events:
                break
        self.assertIn("death", events)
        self.assertIn("respawn", events)
        self.assertEqual(e.lives, 2)
        self.assertEqual(e.health, 3)
        self.assertAlmostEqual(e.player.x, 1.1, places=6)  # back at spawn

    def test_health_depletion_respawns_with_full_health(self):
        e = settled(Engine(make("..........", ".S.^....G.", "##########")))
        e.health = 1
        e.player.x = 3.1
        events = e.step(IDLE)
        self.assertIn("respawn", events)
        self.assertEqual(e.lives, 2)
        self.assertEqual(e.health, 3)

    def test_last_life_lost_is_game_over(self):
        e = settled(Engine(make("..........", ".S.^....G.", "##########")))
        e.health = 1
        e.lives = 1
        e.player.x = 3.1
        events = e.step(IDLE)
        self.assertTrue(e.game_over)
        self.assertIn("game_over", events)


class TestReplayDeterminism(unittest.TestCase):
    INPUTS = "E" * 18 + "R" * 30 + "E" * 18 + "R" * 60 + "." * 30 + "L" * 20

    def test_replay_hash_matches_original(self):
        inputs = parse_input_string(self.INPUTS)
        original = Engine(parse_level(DEFAULT_LEVEL), platforms=demo_platforms())
        original.run(inputs)
        again = replay(parse_level(DEFAULT_LEVEL), inputs,
                       platforms=demo_platforms())
        self.assertEqual(original.state_hash(), again.state_hash())
        self.assertEqual(original.state_dict(), again.state_dict())

    def test_recorded_inputs_roundtrip(self):
        inputs = parse_input_string(self.INPUTS)
        e = Engine(parse_level(DEFAULT_LEVEL), platforms=demo_platforms())
        e.run(inputs)
        self.assertEqual(format_input_string(e.recorded_inputs), self.INPUTS)
        rerun = replay(parse_level(DEFAULT_LEVEL),
                       parse_input_string(format_input_string(e.recorded_inputs)),
                       platforms=demo_platforms())
        self.assertEqual(e.state_hash(), rerun.state_hash())

    def test_different_inputs_give_different_hash(self):
        a = replay(parse_level(DEFAULT_LEVEL), parse_input_string("R" * 60),
                   platforms=demo_platforms())
        b = replay(parse_level(DEFAULT_LEVEL), parse_input_string("L" * 60),
                   platforms=demo_platforms())
        self.assertNotEqual(a.state_hash(), b.state_hash())

    def test_input_string_encoding(self):
        inputs = parse_input_string(".LRJQ E")
        self.assertEqual(inputs[0], InputState())
        self.assertEqual(inputs[1], InputState(left=True))
        self.assertEqual(inputs[2], InputState(right=True))
        self.assertEqual(inputs[3], InputState(jump=True))
        self.assertEqual(inputs[4], InputState(left=True, jump=True))
        self.assertEqual(inputs[5], InputState(right=True, jump=True))

    def test_invalid_input_character_rejected(self):
        with self.assertRaises(ValueError):
            parse_input_string("RRX")


if __name__ == "__main__":
    unittest.main()
