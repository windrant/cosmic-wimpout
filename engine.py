"""Cosmic Wimpout rules engine. No pygame in here, so it can be tested alone.

Section numbers in comments refer to the v1.0.1 rulebook.
"""

import random
from collections import Counter
from dataclasses import dataclass
from enum import Enum, auto


class Face(Enum):
    """Die faces. The value is the face value used for scoring."""

    SWIRL = 2
    TRIANGLE = 3
    LIGHTNING = 4
    FIVE = 5
    STAR = 6
    TEN = 10
    SUN = 0  # wild, black die only

    @property
    def label(self):
        return {Face.FIVE: "5", Face.TEN: "10"}.get(self, self.name.title())

    @property
    def plural(self):
        if self in (Face.FIVE, Face.TEN):
            return self.label + "s"
        return self.label if self is Face.LIGHTNING else self.label + "s"


WHITE_FACES = (Face.SWIRL, Face.TRIANGLE, Face.LIGHTNING, Face.FIVE, Face.STAR, Face.TEN)
BLACK_FACES = tuple(Face.SUN if f is Face.TRIANGLE else f for f in WHITE_FACES)
NUM_DICE = 5
BLACK_DIE = 4  # index of the black die
SAMPLER_POINTS = 25
MIN_PLAYERS, MAX_PLAYERS = 2, 7


@dataclass
class Rules:
    target: int = 300
    opening_minimum: int = 35  # 4.1; 0 gives house rule 7.3
    last_lick: bool = True  # 4.3; False plays End Game (4.4)
    freight_trains: bool = True  # False gives house rule 7.4
    sun_freight_trains: bool = False  # house rule 7.2
    keep_what_you_want: bool = False  # house rule 7.1
    keep_rolling: bool = False  # house rule 7.5: no two players on the same score
    seeding_turn: bool = False  # house rule 7.6, replaces the opening minimum
    sampler: bool = False  # not in the rulebook; from the Palm version of the game


# --- Evaluating one roll ----------------------------------------------------


class Result(Enum):
    SCORE = auto()
    WIMPOUT = auto()
    REROLL = auto()  # matched the flash being cleared (3.4.2)
    INSTANT_WIN = auto()
    SUPERNOVA = auto()


@dataclass(frozen=True)
class Play:
    """One way to score a roll. `used` holds positions within the roll."""

    label: str
    points: int
    used: frozenset
    flash: Face | None = None


def _singles(roll, exclude=None):
    """Positions of scoring 5s and 10s, ignoring the face `exclude`."""
    return [i for i, f in enumerate(roll) if f in (Face.FIVE, Face.TEN) and f is not exclude]


def _choices(roll, singles, rules):
    """Which of the scoring 5s and 10s may be set aside: normally all of them.

    With Keep What You Want it's any of them. Between equal dice the white ones
    are kept first, as the black die is the better one to roll again.
    """
    if not rules.keep_what_you_want:
        return [singles]
    tens = [i for i in singles if roll[i] is Face.TEN]
    fives = [i for i in singles if roll[i] is Face.FIVE]
    return [tens[:a] + fives[:b]
            for a in range(len(tens), -1, -1) for b in range(len(fives), -1, -1)]


def _singles_play(roll, kept, sun_as, rules):
    points = sum(roll[i].value for i in kept) + (sun_as.value if sun_as else 0)
    if rules.keep_what_you_want:
        names = [roll[i].label for i in kept]
        names += [f"Sun as {sun_as.label}"] if sun_as else []
        label = f"Keep {', '.join(names)}"
    elif sun_as:
        label = f"Use the Sun as a {sun_as.label}"
    else:
        label = "Don't use the Sun" if Face.SUN in roll else f"Score {points}"
    used = kept + ([roll.index(Face.SUN)] if sun_as else [])
    return Play(label, points, frozenset(used))


def _flash_play(roll, face, kept, rules):
    """A flash, along with the other 5s and 10s in `kept`."""
    # A Sun always joins the flash (3.4.3). Extra matching dice never score (3.4.1).
    suns = [i for i, f in enumerate(roll) if f is Face.SUN]
    matching = [i for i, f in enumerate(roll) if f is face]
    flash = (suns + matching)[:3]
    points = face.value * 10 + sum(roll[i].value for i in kept)
    label = f"Flash of {face.plural}"
    if rules.keep_what_you_want and kept:
        label += f" + {', '.join(roll[i].label for i in kept)}"
    return Play(label, points, frozenset(flash + kept), face)


def evaluate(roll, clearing=None, rules=None):
    """Work out what a roll is worth.

    `clearing` is the face of a flash waiting to be cleared, if any. Returns
    (Result, plays). More than one play means the player has a choice.
    """
    rules = rules or Rules()
    has_sun = Face.SUN in roll
    counts = Counter(f for f in roll if f is not Face.SUN)

    # Freight trains (3.5)
    if rules.freight_trains and len(roll) == NUM_DICE and len(counts) == 1:
        if not has_sun or rules.sun_freight_trains:
            (face,) = counts
            if face is Face.STAR:
                return Result.INSTANT_WIN, []
            if face is Face.TEN:
                return Result.SUPERNOVA, []
            label = f"Freight Train of {face.plural}"
            return Result.SCORE, [Play(label, face.value * 100, frozenset(range(NUM_DICE)))]

    if clearing in counts:
        return Result.REROLL, []

    # All five dice different. The Sun counts as a symbol of its own.
    if rules.sampler and len(set(roll)) == NUM_DICE:
        return Result.SCORE, [Play("Sampler", SAMPLER_POINTS, frozenset(range(NUM_DICE)))]

    flash_faces = [f for f, n in counts.items() if n + has_sun >= 3]
    if flash_faces:
        plays = [_flash_play(roll, face, kept, rules) for face in flash_faces
                 for kept in _choices(roll, _singles(roll, exclude=face), rules)]
    else:
        # Calling the Sun the same face as the flash wouldn't clear it.
        sun_uses = [f for f in (Face.TEN, Face.FIVE) if has_sun and f is not clearing]
        plays = [_singles_play(roll, kept, sun_as, rules) for sun_as in (*sun_uses, None)
                 for kept in _choices(roll, _singles(roll), rules) if kept or sun_as]
    if not plays:
        return Result.WIMPOUT, []
    return Result.SCORE, sorted(plays, key=lambda p: -p.points)


# --- Game state -------------------------------------------------------------


class Phase(Enum):
    ROLL = auto()  # waiting for roll(), or bank() if allowed
    CHOOSE = auto()  # waiting for choose()
    TURN_OVER = auto()  # wimpout, supernova or seeded; waiting for next_turn()
    GAME_OVER = auto()


@dataclass(eq=False)
class Player:
    name: str
    score: int = 0
    on_board: bool = False
    out: bool = False
    computer: str | None = None  # personality from ai.py; None for a human


@dataclass
class Die:
    face: Face | None = None
    scored: bool = False


def random_roller(die_index):
    return random.choice(BLACK_FACES if die_index == BLACK_DIE else WHITE_FACES)


class Game:
    def __init__(self, names, rules=None, roller=random_roller):
        if not MIN_PLAYERS <= len(names) <= MAX_PLAYERS:
            raise ValueError(f"Need {MIN_PLAYERS}-{MAX_PLAYERS} players")
        self.players = [Player(n) for n in names]
        self.rules = rules or Rules()
        self.roller = roller
        self.log = []
        self.leader = None  # player to beat once the target is reached
        self.final_turns = []  # End Game: players still owed a last turn
        self.winner = None
        self.current = 0
        self.roll_count = 0
        self.turn_count = 0
        self.seeding = self.rules.seeding_turn  # still in the seeding round
        self._start_turn()

    @property
    def player(self):
        return self.players[self.current]

    @property
    def active_players(self):
        return [p for p in self.players if not p.out]

    def _start_turn(self):
        self.turn_count += 1
        self.seed_rolls = 0
        self.dice = [Die() for _ in range(NUM_DICE)]
        self.turn_points = 0
        self.clearing = None  # face of the flash waiting to be cleared
        self.reroll = False  # last roll matched the flash
        self.plays = []
        self.last_play = None  # how the last roll was scored
        self._rolled = []  # dice indexes in the last roll
        self.phase = Phase.ROLL

    # What the player may do

    @property
    def must_roll_reason(self):
        """Why the player can't bank right now, or None if they can."""
        player = self.player
        if self.seeding:
            if self.seed_rolls:
                return "Seeding turn: roll the dice that didn't score once more"
            return "Nothing scored, try again" if self._rolled else "Roll for your starting score"
        if not self._rolled:
            return "Roll to start your turn"
        if self.reroll:
            return f"You matched the flash of {self.clearing.plural}: roll again"
        if self.clearing:
            return f"You must clear the flash of {self.clearing.plural}"
        if all(d.scored for d in self.dice):
            return "You may not want to, but you have to: all five dice scored"
        if not player.on_board and self.turn_points < self.rules.opening_minimum:
            return f"You need {self.rules.opening_minimum} points to get on the board"
        if self.leader and self.rules.last_lick:
            if player.score + self.turn_points <= self.leader.score:
                return f"Last Lick: you must beat {self.leader.name}'s {self.leader.score}"
        twin = self.player_with_score(player.score + self.turn_points)
        if self.rules.keep_rolling and twin:
            return f"That would tie with {twin.name}: keep rolling"
        return None

    def player_with_score(self, score):
        """Another player still in the game who has exactly this score."""
        return next((p for p in self.active_players
                     if p is not self.player and p.on_board and p.score == score), None)

    @property
    def can_roll(self):
        return self.phase is Phase.ROLL

    @property
    def can_bank(self):
        return self.phase is Phase.ROLL and self.must_roll_reason is None

    @property
    def last_rolled(self):
        """Indexes of the dice in the last roll."""
        return list(self._rolled)

    @property
    def dice_to_roll(self):
        loose = [i for i, d in enumerate(self.dice) if not d.scored]
        return loose or list(range(NUM_DICE))

    # Actions

    def roll(self):
        self._require(self.can_roll, "roll")
        self._rolled = self.dice_to_roll
        self.roll_count += 1
        self.last_play = None
        for i in self._rolled:
            self.dice[i] = Die(self.roller(i))
        self.reroll = False
        faces = [self.dice[i].face for i in self._rolled]
        self._say(f"{self.player.name} rolled {', '.join(f.label for f in faces)}")

        result, plays = evaluate(faces, self.clearing, self.rules)
        if self.seeding and result in (Result.SCORE, Result.WIMPOUT):
            self._seed(faces, plays)
        elif result is Result.SCORE:
            self.plays = plays
            if len(plays) == 1:
                self._apply(plays[0])
            else:
                self.phase = Phase.CHOOSE
        elif result is Result.REROLL:
            self.reroll = True
            self._say(f"Matched the flash of {self.clearing.plural}, reroll")
        elif result is Result.WIMPOUT:
            self._say(f"WIMPOUT! {self.player.name} loses {self.turn_points} points")
            self.turn_points = 0
            self.phase = Phase.TURN_OVER
        elif result is Result.SUPERNOVA:
            self._say(f"SUPERNOVA! {self.player.name} is out of the game")
            self.turn_points = 0
            self.player.out = True
            self.phase = Phase.TURN_OVER
        elif result is Result.INSTANT_WIN:
            self._say("Freight Train of Stars!")
            self._win(self.player)

    def choose(self, index):
        self._require(self.phase is Phase.CHOOSE, "choose")
        self._apply(self.plays[index])

    def bank(self):
        self._require(self.can_bank, "bank")
        player = self.player
        player.score += self.turn_points
        player.on_board = True
        self._say(f"{player.name} banks {self.turn_points}, total {player.score}")
        self.next_turn(_banked=True)

    def rename(self, player, name):
        if name != player.name:
            self._say(f"{player.name} is now called {name}")
            player.name = name

    def next_turn(self, _banked=False):
        """End the turn. The UI calls this when the phase is TURN_OVER."""
        self._require(_banked or self.phase is Phase.TURN_OVER, "end the turn")
        if self.seeding:
            self._next_seed()
            return
        self._update_endgame()
        if self.phase is Phase.GAME_OVER:
            return
        while True:
            self.current = (self.current + 1) % len(self.players)
            if not self.player.out and self.player is not self.leader:
                break
        self._start_turn()

    # Internals

    @staticmethod
    def _require(ok, action):
        if not ok:
            raise ValueError(f"Can't {action} right now")

    def _say(self, text):
        self.log.append(text)

    def _seed(self, faces, plays):
        """Score a roll of the seeding turn (7.6). The best use is made of a Sun."""
        self.seed_rolls += 1
        if plays:
            play = plays[0]  # the highest scoring
            if play.flash and self.seed_rolls == 1:
                play = _flash_play(faces, play.flash, [], self.rules)  # only the flash counts
            self._apply(play)
            self.clearing = None  # seeding flashes needn't be cleared
            big = play.flash or len(play.used) == NUM_DICE
            if self.seed_rolls == 1 and not big:
                return
        elif self.seed_rolls == 1:
            self._say("Nothing scored, roll again")
            return
        if not self.turn_points:
            self._say("Nothing scored, try again")
            self.seed_rolls = 0
            return
        player, score = self.player, self.turn_points
        while self.player_with_score(score):
            score += 5  # taken, so move up to the next free spot
        player.score, player.on_board = score, True
        self._say(f"{player.name} starts with {score}")
        self.phase = Phase.TURN_OVER

    def _next_seed(self):
        """Move on to the next player to seed, or start the game proper."""
        active = self.active_players
        if len(active) == 1:
            self._win(active[0])
            return
        waiting = [p for p in active if not p.on_board]
        if waiting:
            self.current = self.players.index(waiting[0])
        else:
            self.seeding = False
            self.players.sort(key=lambda p: (p.out, p.score))
            self.current = 0
            self._say(f"Seeding is over, {self.player.name} has the lowest score and starts")
            highest = self.active_players[-1]
            if highest.score >= self.rules.target:
                self._reach_target(highest)
        self._start_turn()

    def _reach_target(self, player):
        self.leader = player
        self.final_turns = [p for p in self.active_players if p is not player]
        self._say(f"{player.name} reached {self.rules.target}! Everyone else must beat it")

    def _apply(self, play):
        for position in play.used:
            self.dice[self._rolled[position]].scored = True
        self.turn_points += play.points
        self.clearing = play.flash  # any score clears the previous flash
        self.plays = []
        self.last_play = play
        self.phase = Phase.ROLL
        self._say(f"{play.label}: +{play.points}, {self.turn_points} this turn")

    def _update_endgame(self):
        player = self.player
        if self.leader is None:
            if player.score >= self.rules.target and not player.out:
                self._reach_target(player)
        else:
            if player in self.final_turns:
                self.final_turns.remove(player)
            if not player.out:
                if player.score > self.leader.score:
                    self.leader = player
                    self._say(f"{player.name} takes the lead")
                elif self.rules.last_lick:
                    player.out = True
                    self._say(f"{player.name} is eliminated")
            if not self.rules.last_lick and not self.final_turns:
                self._win(self.leader)
                return
        if len(self.active_players) == 1:
            self._win(self.active_players[0])

    def _win(self, player):
        self.winner = player
        self.phase = Phase.GAME_OVER
        self._say(f"{player.name} WINS!")
