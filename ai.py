"""Computer player. Looks one roll ahead using exact dice odds.

The value of a position is the points the computer expects to end up with.
Rolls it would be forced to make after that are approximated by the chance of
surviving the next one.
"""

from collections import Counter
from functools import lru_cache
from itertools import product

from engine import BLACK_DIE, BLACK_FACES, NUM_DICE, WHITE_FACES, Phase, Result, Rules, evaluate

# How much a banked point is worth next to a point still at risk. Above 1 banks
# early, below 1 keeps rolling against the odds.
PERSONALITIES = {"cautious": 1.35, "balanced": 1.0, "reckless": 0.75}

INSTANT_WIN_POINTS = 1000  # stand-in for the value of winning outright
ALL_DICE = (NUM_DICE - 1, True)  # loose dice are (number of white, has black)


def _loose_after(roll_size, has_black, used):
    """Dice left to roll once the positions in `used` are set aside."""
    left = [i for i in range(roll_size) if i not in used]
    if not left:
        return ALL_DICE
    black = has_black and roll_size - 1 in left  # the black die is always last
    return len(left) - black, black


@lru_cache(maxsize=None)
def _outcomes(loose, clearing, freight_trains, sun_freight_trains, keep_what_you_want=False,
              sampler=False):
    """Every result of rolling `loose`, as {options: probability}.

    Each option is (points, loose dice after, flash, all five scored); no
    options means a wimpout. Rolls that match the flash are repeated, so they
    drop out of the odds.
    """
    rules = Rules(freight_trains=freight_trains, sun_freight_trains=sun_freight_trains,
                  keep_what_you_want=keep_what_you_want, sampler=sampler)
    whites, black = loose
    counts = Counter()
    for roll in product(*[WHITE_FACES] * whites, *[BLACK_FACES] * black):
        result, plays = evaluate(roll, clearing, rules)
        if result is Result.REROLL:
            continue
        if result is Result.INSTANT_WIN:
            options = ((INSTANT_WIN_POINTS, loose, None, False),)
        else:
            options = tuple(
                (p.points, _loose_after(len(roll), black, p.used), p.flash,
                 len(p.used) == len(roll))
                for p in plays
            )
        counts[options] += 1
    total = sum(counts.values())
    return {options: n / total for options, n in counts.items()}


def _survival(loose, clearing, variant):
    return 1 - _outcomes(loose, clearing, *variant).get((), 0)


def _roll_value(points, loose, clearing, needed, variant):
    """Expected points from rolling now, with `points` already at risk."""

    def option_value(option):
        gain, after, flash, all_scored = option
        total = points + gain
        if flash or all_scored or total < needed:  # can't bank yet
            return total * _survival(after, flash, variant)
        return total

    return sum(chance * max(map(option_value, options))
               for options, chance in _outcomes(loose, clearing, *variant).items() if options)


def _points_needed(game):
    """Fewest turn points worth banking."""
    needed = 0 if game.player.on_board else game.rules.opening_minimum
    if game.leader:  # last chance: anything short of the lead loses
        needed = max(needed, game.leader.score - game.player.score + 1)
    return needed


def _variant(game):
    """The rules that change the odds."""
    rules = game.rules
    return (rules.freight_trains, rules.sun_freight_trains, rules.keep_what_you_want,
            rules.sampler)


def _loose(game):
    dice = game.dice_to_roll
    black = BLACK_DIE in dice
    return len(dice) - black, black


def _bank_value(game, points):
    return points * PERSONALITIES[game.player.computer or "balanced"]


def should_bank(game):
    if not game.can_bank or game.turn_points < _points_needed(game):
        return False
    if game.player.score + game.turn_points >= game.rules.target:
        return True
    rolling = _roll_value(game.turn_points, _loose(game), None, 0, _variant(game))
    return _bank_value(game, game.turn_points) >= rolling


def best_play(game):
    """Index of the best way to score the roll."""
    needed, variant = _points_needed(game), _variant(game)
    dice = game.dice_to_roll  # in Phase.CHOOSE these are the dice just rolled

    def value(index):
        play = game.plays[index]
        total = game.turn_points + play.points
        after = _loose_after(len(dice), BLACK_DIE in dice, play.used)
        rolling = _roll_value(total, after, play.flash, needed, variant)
        tied = game.rules.keep_rolling and game.player_with_score(game.player.score + total)
        if play.flash or len(play.used) == len(dice) or total < needed or tied:
            return rolling
        return max(_bank_value(game, total), rolling)

    return max(range(len(game.plays)), key=value)


def take_action(game):
    """Make one move for the current player."""
    if game.phase is Phase.CHOOSE:
        game.choose(best_play(game))
    elif game.phase is Phase.TURN_OVER:
        game.next_turn()
    elif should_bank(game):
        game.bank()
    else:
        game.roll()
