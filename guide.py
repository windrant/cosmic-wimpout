"""The How to Play pages.

A page is a title and a list of blocks. A block is one of:
    "text"                          a paragraph
    Dice(dice, text)                a row of dice with a caption
    Item(heading, text, in_use)     a headed paragraph; `in_use` says whether
                                    a house rule is switched on
    Columns(left, right)            two lists of Dice rows, side by side
"""

from dataclasses import dataclass
from typing import Callable

from engine import BLACK_FACES, WHITE_FACES, Face

W, T, L, F, S, X, SUN = (Face.SWIRL, Face.TRIANGLE, Face.LIGHTNING, Face.FIVE,
                         Face.STAR, Face.TEN, Face.SUN)


@dataclass
class Dice:
    dice: list  # faces; the last one is black if `black`
    text: str
    black: bool = False
    all_black: bool = False


@dataclass
class Item:
    heading: str
    text: str
    in_use: Callable | None = None


@dataclass
class Columns:
    left: list
    right: list


PAGES = [
    ("The basics", [
        "Be the first to reach the winning score by rolling five dice, four white and one black. "
        "They show a Swirl, Triangle, Lightning, 5, Stars or 10. The black die has a Flaming Sun "
        "instead of a Triangle.",
        Dice(list(WHITE_FACES), "White dice"),
        Dice(list(BLACK_FACES), "The black die", all_black=True),
        Item("Roll", "Roll all five dice on your turn. Any that score are set aside."),
        Item("Bank or roll again", "Bank your points to end your turn, or roll the dice that are "
             "left to try for more. Banked points are always safe."),
        Item("Wimpout!", "If a roll scores nothing, your turn is over and you lose every point "
             "you made this turn."),
        Item("Getting on the board", "The first time you bank, you need at least 35 points from "
             "that turn."),
    ]),
    ("What scores", [
        Dice([F, X], "Each 5 is worth 5 points, and each 10 is worth 10"),
        "The other symbols only score in sets: three of a kind is a Flash, and five of a kind in "
        "one roll is a Freight Train.",
        Columns(
            [Dice([W] * 3, "20"), Dice([T] * 3, "30"), Dice([L] * 3, "40"),
             Dice([F] * 3, "50"), Dice([S] * 3, "60"), Dice([X] * 3, "100")],
            [Dice([W] * 5, "200", True), Dice([T] * 4 + [SUN], "300 (house rule)", True),
             Dice([L] * 5, "400", True), Dice([F] * 5, "500", True),
             Dice([S] * 5, "You win!", True), Dice([X] * 5, "You're out!", True)]),
    ]),
    ("Flashes and the Flaming Sun", [
        Dice([S, S, S], "Three of a kind is a Flash, and it has to be cleared"),
        Item("Clearing a Flash", "Before you can bank, roll the dice that didn't score and score "
             "something with them. If you wimp out, you lose the Flash as well."),
        Item("Matching the Flash", "If any of those dice match the Flash, roll them all again. "
             "A fourth matching die never scores, even a 5 or a 10."),
        Dice([S, S, T, W, SUN], "A pair and the Sun always make a Flash", True),
        Dice([T, W, L, S, SUN], "Without a pair, the Sun can be a 5 or a 10", True),
        Item("Leaving the Sun", "If another die scored, you can choose not to use the Sun and "
             "roll it again instead."),
    ]),
    ("Forced rolls and winning", [
        Dice([S, S, S, F, X], "All five dice scored? You have to roll again!", True),
        Item("You may not want to, but you have to", "When all five dice have scored, you can't "
             "bank. Roll all five again, with every point from this turn at risk."),
        Item("Last Lick", "When someone banks enough to reach the winning score, each other "
             "player gets a turn to beat them. Fail and you're out. Succeed and everyone still "
             "in, including the old leader, has to beat you. The last player left wins."),
        Item("End Game", "A quicker finish you can pick instead of Last Lick. Everyone else gets "
             "one last turn, then the highest score wins."),
        Item("Sudden endings", "Five Stars in one roll wins the game on the spot. Five 10s is a "
             "Supernova, and knocks you out of the game."),
    ]),
    ("House rules", [
        "Switch these on from the main menu. Any that are on now are marked.",
        Item("No minimum", "You don't need 35 points to get on the board.",
             lambda rules: not rules.seeding_turn and not rules.opening_minimum),
        Item("Seeding turn", "Everyone rolls for a starting score, with one more try for the dice "
             "that don't score. A Flash on the first roll counts straight away. Then the lowest "
             "score goes first.", lambda rules: rules.seeding_turn),
        Item("No Freight Trains", "Five of a kind only counts as a Flash.",
             lambda rules: not rules.freight_trains),
        Item("Sun completes Freight Trains", "Four of a kind and the Sun make a Freight Train.",
             lambda rules: rules.sun_freight_trains),
    ]),
    ("More house rules", [
        Item("Keep only the dice you want", "Choose which 5s and 10s to set aside, as long as you "
             "keep at least one scoring die. Flashes must still be kept.",
             lambda rules: rules.keep_what_you_want),
        Item("No tied scores", "You can't bank if it would tie you with another player.",
             lambda rules: rules.keep_rolling),
        Item("Cosmic Sampler", "Five dice that are all different score 25 points, like a large "
             "straight in Yahtzee. All five have scored, so you have to roll again. From the "
             "electronic version for the Palm.", lambda rules: rules.sampler),
    ]),
]
