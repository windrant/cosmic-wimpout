import random
import unittest

from engine import Face, Game, Phase, Result, Rules, evaluate

W, T, L, F, S, X, SUN = (Face.SWIRL, Face.TRIANGLE, Face.LIGHTNING, Face.FIVE,
                         Face.STAR, Face.TEN, Face.SUN)


def make_game(*rolls, rules=None, players=2):
    """Game whose dice follow `rolls`, each listed in die order (black last)."""
    faces = iter([f for roll in rolls for f in roll])
    names = [f"P{i}" for i in range(players)]
    return Game(names, rules, roller=lambda i: next(faces))


class EvaluateTests(unittest.TestCase):
    def points(self, roll, **kw):
        result, plays = evaluate(roll, **kw)
        self.assertIs(result, Result.SCORE)
        return [p.points for p in plays]

    def test_singles(self):
        self.assertEqual(self.points([F, F, X, X, S]), [30])

    def test_flash_values(self):
        for face, value in ((W, 20), (T, 30), (L, 40), (F, 50), (S, 60), (X, 100)):
            others = [f for f in (W, T, L) if f is not face][:2]
            self.assertEqual(self.points([face] * 3 + others), [value])

    def test_wimpout(self):
        self.assertIs(evaluate([T, W, T, S, L])[0], Result.WIMPOUT)

    def test_fourth_match_does_not_score(self):
        _, (play,) = evaluate([X, X, X, X, F])
        self.assertEqual((play.points, len(play.used)), (105, 4))

    def test_sun_choices(self):
        self.assertEqual(self.points([W, T, L, S, SUN]), [10, 5])
        self.assertEqual(self.points([F, T, L, S, SUN]), [15, 10, 5])

    def test_sun_with_two_pairs(self):  # rulebook example 4
        self.assertEqual(self.points([F, F, S, S, SUN]), [70, 50])

    def test_sun_cannot_match_flash_being_cleared(self):
        self.assertEqual(self.points([W, SUN], clearing=X), [5])

    def test_keep_what_you_want(self):
        rules = Rules(keep_what_you_want=True)
        self.assertEqual(self.points([F, X, W, T, S], rules=rules), [15, 10, 5])
        self.assertEqual(self.points([S, S, S, F, W], rules=rules), [65, 60])
        self.assertEqual(self.points([F, W, W, T, S], rules=rules), [5])
        # 5 and 10 each kept or not, Sun as 10, 5 or unused, but not nothing at all
        self.assertEqual(len(self.points([F, X, W, T, SUN], rules=rules)), 11)

    def test_match_while_clearing(self):
        self.assertIs(evaluate([F, S], clearing=S)[0], Result.REROLL)

    def test_freight_trains(self):
        self.assertEqual(self.points([L] * 5), [400])
        self.assertIs(evaluate([S] * 5)[0], Result.INSTANT_WIN)
        self.assertIs(evaluate([X] * 5)[0], Result.SUPERNOVA)
        self.assertEqual(self.points([L] * 5, rules=Rules(freight_trains=False)), [40])

    def test_sun_freight_train_is_optional(self):
        self.assertEqual(self.points([T] * 4 + [SUN]), [30])
        self.assertEqual(self.points([T] * 4 + [SUN], rules=Rules(sun_freight_trains=True)), [300])


    def test_sampler(self):
        rules = Rules(sampler=True)
        self.assertEqual(self.points([W, T, L, F, X], rules=rules), [25])
        self.assertEqual(self.points([W, F, L, S, SUN], rules=rules), [25])
        self.assertEqual(self.points([W, T, L, F, X]), [15])  # off by default
        self.assertEqual(self.points([W, W, L, F, X], rules=rules), [15])
        self.assertEqual(self.points([W, F], rules=rules), [5])  # needs all five dice
        self.assertIs(evaluate([W, T, L, F, X], clearing=W, rules=rules)[0], Result.REROLL)


class TurnTests(unittest.TestCase):
    def test_example_1(self):
        g = make_game([L, L, L, F, L], [L], [X], [W, W, T, T, S])
        g.roll()
        self.assertEqual((g.turn_points, g.clearing), (45, L))
        g.roll()
        self.assertTrue(g.reroll)
        g.roll()
        self.assertEqual((g.turn_points, g.clearing), (55, None))
        self.assertFalse(g.can_bank)  # all five scored
        self.assertEqual(len(g.dice_to_roll), 5)
        g.roll()
        self.assertEqual((g.phase, g.turn_points), (Phase.TURN_OVER, 0))

    def test_example_2(self):
        g = make_game([S, S, T, W, SUN], [F, X])
        g.roll()
        self.assertEqual((g.turn_points, g.clearing), (60, S))
        g.roll()
        self.assertEqual(g.turn_points, 75)
        self.assertFalse(g.can_bank)

    def test_five_scoring_dice_with_flash_rerolls_all_until_no_match(self):
        g = make_game([S, S, S, F, X], [S, F, X, W, L], [F, W, T, L, W])
        g.roll()
        self.assertEqual(len(g.dice_to_roll), 5)
        g.roll()
        self.assertEqual((g.reroll, g.turn_points, len(g.dice_to_roll)), (True, 75, 5))
        g.roll()
        self.assertEqual(g.turn_points, 80)
        self.assertTrue(g.can_bank)

    def test_opening_minimum_only_applies_once(self):
        g = make_game([X, X, W, T, L], [F, F, W], [W, T, W, T, L], [F, W, T, L, S])
        g.roll()
        self.assertFalse(g.can_bank)  # 20
        with self.assertRaises(ValueError):
            g.bank()
        # 30 is still short
        g.roll()
        self.assertFalse(g.can_bank)
        g.players[0].on_board = True
        self.assertTrue(g.can_bank)
        g.bank()
        self.assertEqual((g.players[0].score, g.current), (30, 1))
        g.roll()
        g.next_turn()
        g.roll()
        self.assertTrue(g.can_bank)  # 5 is enough now

    def test_instant_win_and_supernova(self):
        g = make_game([S] * 5)
        g.roll()
        self.assertIs(g.winner, g.players[0])
        g = make_game([X] * 5)
        g.roll()
        g.next_turn()
        self.assertIs(g.winner, g.players[1])


class EndingTests(unittest.TestCase):
    ten = [X, W, T, L, S]
    bust = [W, W, T, T, L]

    def setup_game(self, *rolls, scores, last_lick=True):
        g = make_game(*rolls, rules=Rules(last_lick=last_lick), players=len(scores))
        for p, s in zip(g.players, scores):
            p.score, p.on_board = s, True
        return g

    def test_last_lick_goes_back_to_old_leader(self):
        g = self.setup_game(self.ten, self.bust, [X, X, W, T, L], self.bust,
                            scores=[290, 100, 290])
        g.roll(); g.bank()  # P0 reaches 300
        g.roll(); g.next_turn()  # P1 fails
        self.assertTrue(g.players[1].out)
        g.roll(); g.bank()  # P2 310
        self.assertIs(g.leader, g.players[2])
        self.assertEqual(g.current, 0)
        g.roll(); g.next_turn()
        self.assertIs(g.winner, g.players[2])

    def test_last_lick_tie_cannot_bank(self):
        g = self.setup_game(self.ten, self.ten, scores=[290, 290])
        g.roll(); g.bank()
        g.roll()
        self.assertFalse(g.can_bank)

    def test_end_game_gives_one_turn_each(self):
        g = self.setup_game(self.ten, [X, X, W, T, L], self.ten,
                            scores=[290, 290, 0], last_lick=False)
        for _ in range(3):
            g.roll(); g.bank()
        self.assertIs(g.winner, g.players[1])


class HouseRuleTests(unittest.TestCase):
    def test_keeping_one_die_leaves_four_to_roll(self):
        g = make_game([F, X, W, T, S], rules=Rules(keep_what_you_want=True))
        g.roll()
        g.choose([p.label for p in g.plays].index("Keep 10"))
        self.assertEqual((g.turn_points, g.dice_to_roll), (10, [0, 2, 3, 4]))

    def test_sampler_forces_a_roll_of_all_five(self):
        g = make_game([W, T, L, F, X], rules=Rules(sampler=True, opening_minimum=0))
        g.roll()
        self.assertEqual((g.turn_points, g.can_bank, len(g.dice_to_roll)), (25, False, 5))

    def test_cannot_bank_a_tie(self):
        g = make_game([F, X, W, T, S], [X, W, T], rules=Rules(keep_rolling=True))
        for p, score in zip(g.players, (100, 115)):
            p.score, p.on_board = score, True
        g.roll()
        self.assertIn("tie", g.must_roll_reason)
        g.roll()
        self.assertTrue(g.can_bank)

    def seed(self, *rolls, **kw):
        return make_game(*rolls, rules=Rules(seeding_turn=True, **kw))

    def test_seeding_flash_counts_alone_and_ends_the_turn(self):
        g = self.seed([S, S, S, X, W])
        g.roll()
        self.assertEqual((g.phase, g.players[0].score), (Phase.TURN_OVER, 60))

    def test_seeding_rerolls_once_without_wimping_out(self):
        g = self.seed([X, W, T, L, S], [W, T, L, S])
        g.roll()
        self.assertEqual((g.phase, g.can_bank, len(g.dice_to_roll)), (Phase.ROLL, False, 4))
        g.roll()
        self.assertEqual((g.phase, g.players[0].score), (Phase.TURN_OVER, 10))

    def test_seeding_starts_over_if_nothing_scores(self):
        nothing = [W, W, T, L, S]
        g = self.seed(nothing, nothing, nothing, [F, W, T, L, S])
        g.roll(); g.roll()
        self.assertEqual((g.phase, g.seed_rolls), (Phase.ROLL, 0))
        g.roll(); g.roll()
        self.assertEqual(g.players[0].score, 5)

    def test_seeding_ties_move_up_and_lowest_starts(self):
        g = self.seed([S, S, S, W, T], [S, S, S, W, T])
        first = g.player
        g.roll(); g.next_turn(); g.roll()
        self.assertEqual([p.score for p in g.players], [60, 65])
        g.next_turn()
        self.assertFalse(g.seeding)
        self.assertIs(g.player, first)

    def test_seeding_order_is_lowest_first(self):
        g = self.seed([S, S, S, W, T], [W, W, W, T, L])
        g.roll(); g.next_turn(); g.roll(); g.next_turn()
        self.assertEqual([p.name for p in g.players], ["P1", "P0"])
        self.assertEqual(g.player.name, "P1")

    def test_seeding_past_the_target_starts_the_final_round(self):
        g = self.seed([L] * 5, [W, W, W, T, L])
        g.roll(); g.next_turn(); g.roll(); g.next_turn()
        self.assertEqual((g.leader.name, g.player.name), ("P0", "P1"))


class SimulationTests(unittest.TestCase):
    def test_random_games_finish(self):
        rng = random.Random(1)
        state = random.getstate()
        random.seed(1)
        self.addCleanup(random.setstate, state)
        for _ in range(1000):
            rules = Rules(last_lick=rng.random() < .5, freight_trains=rng.random() < .8,
                          sun_freight_trains=rng.random() < .5,
                          keep_what_you_want=rng.random() < .5,
                          keep_rolling=rng.random() < .5, seeding_turn=rng.random() < .5,
                          opening_minimum=rng.choice((0, 35)), sampler=rng.random() < .5)
            g = Game([str(i) for i in range(rng.randint(2, 7))], rules)
            for _ in range(50000):
                if g.phase is Phase.GAME_OVER:
                    break
                if g.phase is Phase.CHOOSE:
                    g.choose(rng.randrange(len(g.plays)))
                elif g.phase is Phase.TURN_OVER:
                    g.next_turn()
                elif g.can_bank and rng.random() < .6:
                    g.bank()
                    if rules.keep_rolling:
                        scores = [p.score for p in g.active_players if p.on_board]
                        self.assertEqual(len(scores), len(set(scores)))
                else:
                    g.roll()
            self.assertIs(g.phase, Phase.GAME_OVER)
            self.assertFalse(g.winner.out)


if __name__ == "__main__":
    unittest.main()
