import random
import unittest

import ai
from engine import Die, Face, Game, Phase, Rules


def position(points, scored, score=100, **rules):
    """A game mid-turn, with the dice numbered in `scored` set aside."""
    game = Game(["Computer", "Other"], Rules(**rules))
    game.player.score, game.player.on_board = score, True
    game.turn_points = points
    game.dice = [Die(Face.FIVE if i in scored else Face.SWIRL, i in scored) for i in range(5)]
    game._rolled = [0, 1, 2, 3, 4]
    return game


class DecisionTests(unittest.TestCase):
    def test_odds_for_one_die(self):
        self.assertAlmostEqual(ai._survival((1, False), None, (True, False)), 2 / 6)
        self.assertAlmostEqual(ai._survival((0, True), None, (True, False)), 3 / 6)
        # Clearing 10s: a 10 is rolled again, leaving one good face in five
        self.assertAlmostEqual(ai._survival((1, False), Face.TEN, (True, False)), 1 / 5)

    def test_banks_big_turn_with_one_die_left(self):
        self.assertTrue(ai.should_bank(position(60, {0, 1, 2, 4})))

    def test_rolls_small_turn_with_four_dice_left(self):
        self.assertFalse(ai.should_bank(position(5, {0})))

    def test_keeps_rolling_when_behind_in_the_final_round(self):
        for last_lick in (True, False):
            game = position(60, {0, 1, 2, 4}, last_lick=last_lick)
            game.leader = game.players[1]
            game.leader.score = 300
            self.assertFalse(ai.should_bank(game))

    def test_picks_the_better_flash(self):
        game = position(0, set())
        faces = [Face.FIVE, Face.FIVE, Face.STAR, Face.STAR, Face.SUN]
        game.roller = lambda i: faces[i]
        game._rolled = []
        game.roll()
        self.assertIs(game.phase, Phase.CHOOSE)
        self.assertIs(game.plays[ai.best_play(game)].flash, Face.STAR)


class PersonalityTests(unittest.TestCase):
    def banking_point(self, style, scored):
        """Fewest points at which this personality stops rolling."""
        for points in range(5, 1000, 5):
            game = position(points, scored)
            game.player.computer = style
            if ai.should_bank(game):
                return points
        return 1000

    def test_cautious_banks_before_balanced_before_reckless(self):
        for scored in ({0, 1}, {0, 1, 2}, {0, 1, 2, 3}):
            points = [self.banking_point(s, scored) for s in ("cautious", "balanced", "reckless")]
            self.assertEqual(points, sorted(points))
            self.assertLess(points[0], points[2])

    def test_everyone_banks_on_reaching_the_target(self):
        for style in ai.PERSONALITIES:
            game = position(60, {0, 1}, score=240)
            game.player.computer = style
            self.assertTrue(ai.should_bank(game))

    def test_everyone_chases_the_leader_in_the_final_round(self):
        for style in ai.PERSONALITIES:
            game = position(60, {0, 1, 2, 4}, last_lick=False)
            game.player.computer = style
            game.leader = game.players[1]
            game.leader.score = 300
            self.assertFalse(ai.should_bank(game))


class FullGameTests(unittest.TestCase):
    def test_computer_beats_a_simple_player(self):
        """Every rule set finishes, and the AI beats 'bank at 35' head to head."""
        state = random.getstate()
        random.seed(7)
        self.addCleanup(random.setstate, state)
        wins = 0
        for n in range(400):
            rules = Rules(last_lick=bool(n & 2), freight_trains=bool(n & 4),
                          sun_freight_trains=bool(n & 8), opening_minimum=35 * bool(n & 16),
                          keep_what_you_want=bool(n & 32), keep_rolling=bool(n & 64),
                          seeding_turn=bool(n & 128), sampler=bool(n & 256))
            game = Game(["A", "B"], rules)
            computer = game.players[n & 1]  # alternate who goes first
            for _ in range(20000):
                if game.phase is Phase.GAME_OVER:
                    break
                if game.player is computer:
                    ai.take_action(game)
                elif game.phase is Phase.CHOOSE:
                    game.choose(0)
                elif game.phase is Phase.TURN_OVER:
                    game.next_turn()
                elif game.can_bank and (game.turn_points >= 35 or game.leader):
                    game.bank()
                else:
                    game.roll()
            self.assertIs(game.phase, Phase.GAME_OVER)
            wins += game.winner is computer
        print(f"\nAI won {wins} of 400")
        self.assertGreater(wins, 200)


if __name__ == "__main__":
    unittest.main()
