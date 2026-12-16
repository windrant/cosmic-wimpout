"""Cosmic Wimpout, pygame front end.

Usage: python main.py [names of human players...]
"""

import math
import random
import re
import sys
import webbrowser
from dataclasses import asdict

import pygame

import ai
import art
import credits
import guide
import settings
import sound
from engine import (BLACK_DIE, BLACK_FACES, MAX_PLAYERS, MIN_PLAYERS, NUM_DICE, WHITE_FACES,
                    Face, Game, Phase, Rules)

WIDTH, HEIGHT = 1120, 720
SIDEBAR = 270
CENTER = (SIDEBAR + WIDTH) // 2  # middle of the play area
TEXT, DIM, GOLD = (240, 238, 250), (158, 154, 188), art.GOLD
GOOD, BAD = (110, 225, 160), (255, 105, 115)
BUTTON, BUTTON_HOVER, BUTTON_OFF = (92, 70, 190), (120, 96, 225), (48, 44, 76)
HOUSE, HOUSE_HOVER, HOUSE_TEXT = (178, 84, 24), (208, 106, 40), (255, 165, 90)
LINK = (140, 190, 255)
GLASS = (12, 10, 30, 165)  # see-through panels

DIE_SIZE, KEPT_SIZE, DIE_SPACING = 116, 92, 146
TABLE_Y, TRAY_Y = 206, 362  # centres of the loose dice and the dice set aside

TARGETS = (300, 500, 1000)
STYLES = ("mixed", *ai.PERSONALITIES)
# Needs at least MAX_PLAYERS names, so there are always enough to go round
COMPUTER_NAMES = ("Alex", "Jordan", "Mateo", "Sofia", "Maya", "Andre", "Nia", "Cameron")
COMPUTER_DELAY = 1200  # milliseconds between computer moves, after any roll lands
ROLL_TIME = 750  # milliseconds the dice tumble for
BANNER_TIME = 1500
NAME_LENGTH, NAME_WIDTH = 13, 135  # longest name, in letters and in pixels
COMPUTER_VOLUME = 0.6  # the computer's turns are quieter than yours


class DieSprite:
    """Where one die is drawn. Glides towards wherever the rules say it belongs."""

    def __init__(self, index):
        self.index = index
        self.x = CENTER + (index - (NUM_DICE - 1) / 2) * DIE_SPACING
        self.settle()

    def settle(self):
        self.y, self.size = TABLE_Y, DIE_SIZE
        self.tilt = random.uniform(-7, 7)
        self.spin = 0

    def update(self, dt, kept):
        ease = min(1, dt * 11)
        self.y += ((TRAY_Y if kept else TABLE_Y) - self.y) * ease
        self.size += ((KEPT_SIZE if kept else DIE_SIZE) - self.size) * ease

    def start_roll(self):
        self.tilt = random.uniform(-7, 7)
        self.spin = random.choice((-1, 1)) * random.uniform(360, 620)

    def draw(self, screen, face, progress, shake=0):
        """`progress` runs from 0 to 1 while this die tumbles, then stays at 1."""
        left = 1 - progress
        hop = abs(math.cos(progress * math.pi * 2.5)) * 70 * left
        black = self.index == BLACK_DIE
        if left:
            faces = BLACK_FACES if black else WHITE_FACES
            face = faces[(int(progress * 11) * 5 + self.index * 2) % len(faces)]
        shade = art.shadow(int(self.size * 1.35))
        screen.blit(shade, shade.get_rect(center=(self.x, self.y + self.size * 0.5)))
        image = art.die_image(face, black, DIE_SIZE)
        image = pygame.transform.rotozoom(image, self.tilt + self.spin * left ** 2,
                                          self.size / DIE_SIZE)
        if face is None:
            image.set_alpha(110)
        screen.blit(image, image.get_rect(center=(self.x + shake, self.y - hop)))


class App:
    def __init__(self, names=(), settings_path=None):
        """Settings are only remembered if `settings_path` is given."""
        sound.prepare()
        pygame.init()
        pygame.display.set_caption("Cosmic Wimpout")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED | pygame.RESIZABLE)
        pygame.display.set_icon(art.die_image(Face.SUN, True, 64))
        self.canvas = self.screen  # where text and panels are being drawn
        self.hud = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.clock = pygame.time.Clock()
        self.fonts = {}
        self.sky = art.Sky(WIDTH, HEIGHT)
        self.sparks = art.Sparks()
        self.sounds = sound.SoundBox()

        # One name per seat; computers take the last seats
        names = [n for n in (self.fit_name(n) for n in names) if n][:MAX_PLAYERS]
        self.names = names + [f"Player {i + 1}" for i in range(len(names), MAX_PLAYERS)]
        self.num_players = max(MIN_PLAYERS, len(names))
        self.num_computers = self.num_players - max(1, len(names))
        self.editing = None  # seat number whose name is being typed
        self.edit_text = ""
        self.style = "mixed"  # computer personality
        self.rules = Rules()
        self.settings_path = settings_path
        self.saved = None  # settings as they were last written
        if settings_path:
            self.load_settings(given_names=len(names))
        self.seats = {}  # seat number of each human in the game
        self.game = None  # None means the setup screen is showing
        self.buttons = []  # (rect, key, action), rebuilt every frame
        self.sliders = []  # (area, track, low, high, change), also rebuilt
        self.dragging = None  # the slider being dragged
        self.help_page = None  # page number while How to Play is open
        self.showing_credits = False
        self.reset_effects()

    def reset_effects(self):
        self.sprites = [DieSprite(i) for i in range(NUM_DICE)]
        self.shown_scores = {}  # scores count up to their real value
        self.roll_started = None
        self.banner = None  # (text, color, start time)
        self.next_firework = 0
        self.computer_moves_at = 0
        self.confirming_quit = False  # asking "Are you sure?"

    # Remembering settings

    def current_settings(self):
        return {
            "names": list(self.names), "players": self.num_players,
            "computers": self.num_computers, "style": self.style,
            "muted": self.sounds.muted, "rules": asdict(self.rules),
        }

    def load_settings(self, given_names):
        """Restore saved settings, skipping any that make no sense.

        Names given on the command line win over saved ones.
        """
        data = settings.load(self.settings_path)

        def whole(key, low, high):
            value = data.get(key)
            return value if type(value) is int and low <= value <= high else None

        names = data.get("names")
        for seat, name in enumerate(names[:MAX_PLAYERS] if isinstance(names, list) else []):
            name = self.fit_name(name).strip() if isinstance(name, str) else ""
            if name and seat >= given_names:
                self.names[seat] = name

        players = whole("players", MIN_PLAYERS, MAX_PLAYERS)
        computers = whole("computers", 0, MAX_PLAYERS)
        if players is not None and computers is not None:
            # Everyone named on the command line needs a human seat
            self.num_players = max(players, given_names)
            self.num_computers = min(computers, self.num_players - given_names)

        if data.get("style") in STYLES:
            self.style = data["style"]
        self.sounds.muted = data.get("muted") is True

        rules = data.get("rules")
        allowed = {"target": TARGETS, "opening_minimum": (0, 35)}
        for key, default in asdict(self.rules).items():
            value = rules.get(key) if isinstance(rules, dict) else None
            if type(value) is type(default) and value in allowed.get(key, (True, False)):
                setattr(self.rules, key, value)

    def save_settings(self):
        current = self.current_settings()
        if self.settings_path and current != self.saved:
            settings.save(self.settings_path, current)
            self.saved = current

    # Drawing helpers

    def font(self, size):
        if size not in self.fonts:
            self.fonts[size] = pygame.font.Font(None, size)
        return self.fonts[size]

    def text(self, text, pos, size=26, color=TEXT, anchor="topleft"):
        image = self.font(size).render(text, True, color)
        self.canvas.blit(image, image.get_rect(**{anchor: pos}))

    def play(self, name):
        """Play a sound, more quietly when a computer is playing."""
        self.sounds.play(name, COMPUTER_VOLUME if self.computer_turn else 1)

    def panel(self, rect, color=GLASS, outline=None):
        rect = pygame.Rect(rect)
        surface = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(surface, color, surface.get_rect(), border_radius=14)
        if outline:
            pygame.draw.rect(surface, outline, surface.get_rect(), 2, border_radius=14)
        self.canvas.blit(surface, rect)

    def button(self, label, rect, action, key=None, enabled=True, colors=(BUTTON, BUTTON_HOVER)):
        rect, size = pygame.Rect(rect), 26
        while self.font(size).size(label)[0] > rect.width - 12:
            size -= 1
        hover = rect.collidepoint(pygame.mouse.get_pos())
        color = colors[hover] if enabled else BUTTON_OFF
        pygame.draw.rect(self.screen, [c // 2 for c in color], rect.move(0, 4), border_radius=12)
        pygame.draw.rect(self.screen, color, rect, border_radius=12)
        self.text(label, rect.center, size, TEXT if enabled else DIM, anchor="center")
        if enabled:
            self.buttons.append((rect, key, action))

    def slider(self, value, low, high, rect, change):
        """A slider for whole numbers. `change` is called with each new value."""
        area = pygame.Rect(rect)
        track = pygame.Rect(area.x + 12, area.centery - 3, area.width - 52, 6)
        spacing = track.width / (high - low)
        knob = (track.x + round((value - low) * spacing), track.centery)
        active = self.dragging[1] == track if self.dragging else \
            area.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(self.screen, (60, 55, 95), track, border_radius=3)
        pygame.draw.rect(self.screen, BUTTON_HOVER, (*track.topleft, knob[0] - track.x, 6),
                         border_radius=3)
        for step in range(high - low + 1):
            color = BUTTON_HOVER if low + step <= value else (92, 86, 135)
            pygame.draw.circle(self.screen, color, (track.x + round(step * spacing), knob[1]), 5)
        pygame.draw.circle(self.screen, TEXT, knob, 12 if active else 10)
        pygame.draw.circle(self.screen, BUTTON, knob, 7 if active else 6)
        self.text(str(value), (area.right - 8, area.centery), 30, anchor="midright")
        self.sliders.append((area, track, low, high, change))

    def drag(self, event):
        """Handle an event for the sliders. True if it was used up."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.dragging = next((s for s in self.sliders if s[0].collidepoint(event.pos)), None)
        elif event.type == pygame.MOUSEBUTTONUP or (
                event.type == pygame.MOUSEMOTION and not event.buttons[0]):
            self.dragging = None
        if not self.dragging or event.type not in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
            return False
        _, track, low, high, change = self.dragging
        step = round((event.pos[0] - track.x) / track.width * (high - low))
        before = self.num_players, self.num_computers
        change(max(low, min(high, low + step)))
        if (self.num_players, self.num_computers) != before:
            self.sounds.play("click")
            self.save_settings()
        return True

    # Typing names

    def fit_name(self, name):
        """Trim a name to what fits on a score card."""
        name = "".join(c for c in name if c.isprintable()).lstrip()[:NAME_LENGTH]
        while self.font(28).size(name)[0] > NAME_WIDTH:
            name = name[:-1]
        return name

    def start_editing(self, seat):
        self.editing, self.edit_text = seat, self.names[seat]
        pygame.key.start_text_input()
        pygame.key.set_repeat(400, 40)  # so Backspace can be held down

    def finish_editing(self, save=True):
        seat, name = self.editing, self.edit_text.strip()
        self.editing = None
        pygame.key.stop_text_input()
        pygame.key.set_repeat()
        if save and name:  # an empty name keeps the old one
            self.names[seat] = name
            for player, player_seat in self.seats.items():
                if self.game and player_seat == seat:
                    self.game.rename(player, name)
            self.save_settings()
        self.wait_for_computer()

    def edit(self, event):
        """Handle an event while a name is being typed. True if it was used up."""
        if event.type == pygame.TEXTINPUT:
            self.edit_text = self.fit_name(self.edit_text + event.text)
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB):
                self.finish_editing()
            elif event.key == pygame.K_ESCAPE:
                self.finish_editing(save=False)
            elif event.key == pygame.K_BACKSPACE:
                self.edit_text = self.edit_text[:-1]
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self.finish_editing()
            return False  # the click may also be on a button
        return True

    def edit_label(self):
        cursor = "|" if pygame.time.get_ticks() // 450 % 2 else " "
        return self.edit_text + cursor

    def draw_names(self):
        """The list of players on the setup screen."""
        self.panel((856, 188, 248, 446))
        self.text("PLAYER NAMES", (980, 212), 26, GOLD, "center")
        humans = self.num_players - self.num_computers
        for seat in range(self.num_players):
            rect = pygame.Rect(872, 236 + seat * 48, 216, 38)
            if seat >= humans:
                self.text(f"Computer {seat - humans + 1}", rect.center, 26, DIM, "center")
            elif seat == self.editing:
                self.panel(rect, (12, 10, 30, 255), GOLD)
                self.text(self.edit_label(), (rect.x + 14, rect.centery), 28, anchor="midleft")
            else:
                self.button(self.names[seat], rect, lambda seat=seat: self.start_editing(seat))
        if humans:
            hint = "Enter saves, Esc cancels" if self.editing is not None else "Click to rename"
            self.text(hint, (980, 608), 22, DIM, "center")

    # Setup screen

    def draw_setup(self):
        rules = self.rules
        self.text("COSMIC WIMPOUT", (WIDTH // 2, 62), 84, GOLD, "center")
        faces = [(f, False) for f in WHITE_FACES] + [(Face.SUN, True)]
        for i, (face, black) in enumerate(faces):
            bob = 5 * math.sin(pygame.time.get_ticks() / 600 + i * 0.8)
            image = art.die_image(face, black, 58)
            self.screen.blit(image, image.get_rect(center=(WIDTH // 2 + (i - 3) * 78, 142 + bob)))

        def set_players(number):
            self.num_players = number
            self.num_computers = min(self.num_computers, number)

        def set_computers(number):
            self.num_computers = number

        def cycle_style():
            self.style = STYLES[(STYLES.index(self.style) + 1) % len(STYLES)]

        def cycle_target():
            rules.target = TARGETS[(TARGETS.index(rules.target) + 1) % len(TARGETS)]

        def opening():
            if rules.seeding_turn:
                return "Seeding turn"
            return f"{rules.opening_minimum} points" if rules.opening_minimum else "No minimum"

        def cycle_opening():
            if rules.seeding_turn:
                rules.seeding_turn, rules.opening_minimum = False, 35
            elif rules.opening_minimum:
                rules.opening_minimum = 0
            else:
                rules.seeding_turn = True

        def toggle(name):
            return lambda: setattr(rules, name, not getattr(rules, name))

        def on_off(value):
            return "On" if value else "Off"

        rows = [
            ("Computer personality", self.style.title(), cycle_style),
            ("Points to win", rules.target, cycle_target),
            ("Ending", "Last Lick" if rules.last_lick else "End Game", toggle("last_lick")),
        ]
        # Section 7 of the rulebook, plus the Sampler. The last item says if a house rule is in use.
        house_rows = [
            ("To get on the board", opening(), cycle_opening,
             rules.seeding_turn or not rules.opening_minimum),
            ("Freight Trains", on_off(rules.freight_trains), toggle("freight_trains"),
             not rules.freight_trains),
            ("Sun completes Freight Trains", on_off(rules.sun_freight_trains),
             toggle("sun_freight_trains"), rules.sun_freight_trains),
            ("Keep only the dice you want", on_off(rules.keep_what_you_want),
             toggle("keep_what_you_want"), rules.keep_what_you_want),
            ("No tied scores (keep rolling)", on_off(rules.keep_rolling), toggle("keep_rolling"),
             rules.keep_rolling),
            ("Cosmic Sampler", on_off(rules.sampler), toggle("sampler"),
             rules.sampler),
        ]
        self.panel((280, 188, 560, 218))
        self.text("Players", (300, 214), anchor="midleft")
        self.slider(self.num_players, MIN_PLAYERS, MAX_PLAYERS, (560, 198, 250, 32), set_players)
        self.text("Computer players", (300, 254), anchor="midleft")
        self.slider(self.num_computers, 0, self.num_players, (560, 238, 250, 32), set_computers)
        for i, (label, value, action) in enumerate(rows):
            y = 278 + i * 40
            self.text(label, (300, y + 16), anchor="midleft")
            self.button(str(value), (650, y, 160, 31), action)

        self.panel((280, 412, 560, 222), outline=HOUSE)
        self.text("COMMON HOUSE RULES", (300, 429), 22, HOUSE_TEXT, "midleft")
        for i, (label, value, action, house) in enumerate(house_rows):
            y = 443 + i * 31
            self.text(label, (300, y + 14), anchor="midleft")
            tag, color = ("house rule", HOUSE_TEXT) if house else ("default", DIM)
            self.text(tag, (640, y + 14), 20, color, "midright")
            self.button(value, (650, y, 160, 27), action,
                        colors=(HOUSE, HOUSE_HOVER) if house else (BUTTON, BUTTON_HOVER))
        self.draw_names()
        self.button("Credits (C)", (280, 648, 144, 52), self.open_credits, pygame.K_c)
        self.button("How to play (H)", (856, 648, 248, 52), self.open_help, pygame.K_h)
        self.button("Start (Space)", (WIDTH // 2 - 120, 648, 240, 52), self.start, pygame.K_SPACE)

    def start(self):
        humans = self.num_players - self.num_computers
        names = self.names[:humans]
        taken = {name.casefold() for name in names}
        free = [name for name in COMPUTER_NAMES if name.casefold() not in taken]
        names += random.sample(free, self.num_computers)
        self.game = Game(names, self.rules)
        self.seats = {player: i for i, player in enumerate(self.game.players[:humans])}
        styles = [self.style]
        if self.style == "mixed":
            styles = random.sample(list(ai.PERSONALITIES), len(ai.PERSONALITIES))
        for i, player in enumerate(self.game.players[humans:]):
            player.computer = styles[i % len(styles)]
        self.dragging = None
        self.reset_effects()
        self.wait_for_computer()

    def new_game(self):
        self.game = None
        self.confirming_quit = False

    def ask_to_quit(self):
        self.confirming_quit = True

    def keep_playing(self):
        self.confirming_quit = False
        self.wait_for_computer()

    # How to play

    def open_help(self):
        self.help_page = 0

    def close_help(self):
        self.help_page = None
        self.wait_for_computer()

    def turn_page(self, step):
        self.help_page += step

    def paragraph(self, text, x, y, width, size=24, color=TEXT):
        """Draw text wrapped to `width`. Returns where the next line would go."""
        line = ""
        for word in text.split():
            longer = f"{line} {word}".strip()
            if self.font(size).size(longer)[0] > width:
                self.text(line, (x, y), size, color)
                y, longer = y + size, word
            line = longer
        self.text(line, (x, y), size, color)
        return y + size

    def dice_row(self, row, x, y, size):
        for i, face in enumerate(row.dice):
            black = row.all_black or (row.black and i == len(row.dice) - 1)
            self.screen.blit(art.die_image(face, black, size), (x + i * (size + 5), y))
        x += len(row.dice) * (size + 5) + 12
        self.text(row.text, (x, y + size // 2), 26, anchor="midleft")
        return y + size

    def draw_help(self):
        """Draw the open page. Returns the space left above the buttons."""
        self.buttons, self.sliders = [], []  # nothing behind the page can be used
        self.panel((0, 0, WIDTH, HEIGHT), (5, 4, 16, 170))
        box = pygame.Rect(130, 30, WIDTH - 260, HEIGHT - 60)
        self.panel(box, (26, 21, 54, 255), GOLD)
        title, blocks = guide.PAGES[self.help_page]
        self.text("HOW TO PLAY", (box.centerx, box.y + 28), 24, DIM, "center")
        self.text(title, (box.centerx, box.y + 62), 46, GOLD, "center")
        x, y, width = box.x + 40, box.y + 100, box.width - 80
        for block in blocks:
            if isinstance(block, guide.Dice):
                y = self.dice_row(block, x, y, 46) + 12
            elif isinstance(block, guide.Columns):
                y += 6
                for heading, rows, left in (("FLASHES", block.left, x),
                                            ("FREIGHT TRAINS", block.right, x + 330)):
                    self.text(heading, (left, y), 26, GOLD)
                    for i, row in enumerate(rows):
                        self.dice_row(row, left, y + 30 + i * 50, 42)
                y += 30 + len(block.left) * 50
            elif isinstance(block, guide.Item):
                self.text(block.heading, (x, y), 28, GOLD)
                if block.in_use and block.in_use(self.rules):
                    tag = x + self.font(28).size(block.heading)[0] + 14
                    self.text("on now", (tag, y + 3), 22, HOUSE_TEXT)
                y = self.paragraph(block.text, x, y + 24, width) + 12
            else:
                y = self.paragraph(block, x, y, width) + 12

        top, last = box.bottom - 62, len(guide.PAGES) - 1
        self.button("Back (Left)", (x, top, 170, 44), lambda: self.turn_page(-1), pygame.K_LEFT,
                    self.help_page > 0)
        self.button("Next (Right)", (x + 182, top, 170, 44), lambda: self.turn_page(1),
                    pygame.K_RIGHT, self.help_page < last)
        self.text(f"{self.help_page + 1} of {last + 1}", (x + 400, top + 22), 24, DIM, "center")
        self.button("Close (Esc)", (box.right - 210, top, 170, 44), self.close_help,
                    pygame.K_ESCAPE)
        return top - y

    # Credits

    def open_credits(self):
        self.showing_credits = True

    def close_credits(self):
        self.showing_credits = False

    def linked_paragraph(self, text, x, y, width, size):
        """Like paragraph(), but web addresses can be clicked."""
        font, left = self.font(size), x
        space = font.size(" ")[0]
        for word in text.split():
            if x > left and x + font.size(word)[0] > left + width:
                x, y = left, y + size + 4
            # Punctuation around an address isn't part of the link
            for part in re.split(r"(https?://[^\s()]*[^\s().,!])", word):
                rect = pygame.Rect((x, y), font.size(part))
                color = TEXT
                if part.startswith("http"):
                    color = GOLD if rect.collidepoint(pygame.mouse.get_pos()) else LINK
                    pygame.draw.line(self.canvas, color, rect.bottomleft, rect.bottomright)
                    self.buttons.append((rect, None, lambda url=part: webbrowser.open(url)))
                self.text(part, (x, y), size, color)
                x = rect.right
            x += space
        return y + size + 4

    def draw_credits(self):
        """Draw the credits. Returns the space left above the button."""
        self.buttons, self.sliders = [], []  # nothing behind the page can be used
        self.panel((0, 0, WIDTH, HEIGHT), (5, 4, 16, 170))
        box = pygame.Rect(130, 110, WIDTH - 260, HEIGHT - 220)
        self.panel(box, (26, 21, 54, 255), GOLD)
        self.text("Credits", (box.centerx, box.y + 48), 46, GOLD, "center")
        y, top = box.y + 96, box.bottom - 62
        for paragraph in credits.PARAGRAPHS:
            y = self.linked_paragraph(paragraph, box.x + 40, y, box.width - 80, 26) + 18
        self.button("Close (Esc)", (box.centerx - 85, top, 170, 44), self.close_credits,
                    pygame.K_ESCAPE)
        return top - y

    def draw_quit_question(self):
        self.buttons = []  # nothing behind the question can be pressed
        self.panel((0, 0, WIDTH, HEIGHT), (5, 4, 16, 170))
        box = pygame.Rect(0, 0, 500, 210)
        box.center = WIDTH // 2, HEIGHT // 2
        self.panel(box, (30, 24, 62, 255), GOLD)
        self.text("Are you sure?", (box.centerx, box.y + 48), 44, GOLD, "center")
        self.text("This game will be lost.", (box.centerx, box.y + 90), 26, anchor="center")
        self.button("Yes, quit (Y)", (box.x + 30, box.y + 126, 210, 54), self.new_game,
                    pygame.K_y)
        self.button("Keep playing (N)", (box.right - 240, box.y + 126, 210, 54),
                    self.keep_playing, pygame.K_n)

    # Making moves

    @property
    def computer_turn(self):
        game = self.game
        return bool(game and game.player.computer) and game.phase is not Phase.GAME_OVER

    @property
    def rolling(self):
        return self.roll_started is not None

    def wait_for_computer(self):
        self.computer_moves_at = pygame.time.get_ticks() + COMPUTER_DELAY

    def act(self, action):
        """Run a game action, then start whatever animation it calls for."""
        game = self.game
        rolls, turns, play = game.roll_count, game.turn_count, game.last_play
        player, score = game.player, game.player.score
        action()
        self.wait_for_computer()
        if game.roll_count != rolls:
            self.roll_started = pygame.time.get_ticks()
            self.banner = None
            self.play("roll")
            for i in game.last_rolled:
                self.sprites[i].start_roll()
        elif game.last_play and game.last_play is not play:
            self.show_result()
        elif game.phase is Phase.GAME_OVER:
            self.banner = (f"{game.winner.name.upper()} WINS!", GOLD, pygame.time.get_ticks())
            self.play("win")
        elif game.turn_count != turns:
            self.banner = None
            if player.score > score:
                self.sounds.play("bank", COMPUTER_VOLUME if player.computer else 1)
            for sprite in self.sprites:
                sprite.settle()

    def show_result(self):
        """Announce the last roll, once the dice have landed."""
        game, play = self.game, self.game.last_play
        if game.phase is Phase.GAME_OVER:
            text, color, effect = "FREIGHT TRAIN OF STARS!", GOLD, "win"
        elif game.phase is Phase.TURN_OVER and not play:
            effect = "supernova" if game.player.out else "wimpout"
            text, color = f"{effect.upper()}!", BAD
        elif game.reroll:
            text, color, effect = "Matched the flash!", TEXT, "reroll"
        elif play:
            effect = ("flash" if play.flash else
                      "freight" if play.label.startswith(("Freight", "Sampler")) else "score")
            big = effect != "score"
            text = f"{play.label}! +{play.points}" if big else f"+{play.points}"
            color = GOLD if big else GOOD
            for position in play.used:
                sprite = self.sprites[game.last_rolled[position]]
                self.sparks.burst((sprite.x, sprite.y), color, 22 if big else 8)
        elif game.phase is Phase.CHOOSE:
            self.play("choose")
            return
        else:  # only in a seeding turn, where there are no wimpouts
            text, color, effect = "Nothing scored!", TEXT, "reroll"
        self.play(effect)
        self.banner = (text, color, pygame.time.get_ticks())

    def update(self, dt=0.0):
        now, game = pygame.time.get_ticks(), self.game
        self.sparks.update(dt)
        if not game:
            return
        if self.rolling and now - self.roll_started >= ROLL_TIME:
            self.roll_started = None
            self.wait_for_computer()
            self.show_result()
        for sprite, die in zip(self.sprites, game.dice):
            sprite.update(dt, die.scored and not self.rolling_die(sprite.index))
        if self.rolling:
            return
        for player in game.players:
            shown = self.shown_scores.get(player, 0)
            step = max(1, (player.score - shown) * dt * 6)
            self.shown_scores[player] = min(player.score, shown + step)
        if game.phase is Phase.GAME_OVER and now >= self.next_firework:
            self.next_firework = now + 450
            spot = (random.randint(SIDEBAR + 60, WIDTH - 60), random.randint(60, 420))
            self.sparks.burst(spot, random.choice((GOLD, GOOD, TEXT, (170, 130, 255))), 36, 330)
        paused = (self.editing is not None or self.confirming_quit
                  or self.help_page is not None)
        if self.computer_turn and not paused and now >= self.computer_moves_at:
            self.act(lambda: ai.take_action(game))

    def rolling_die(self, index):
        return self.rolling and index in self.game.last_rolled

    # Game screen

    def draw_game(self):
        # The engine knows the result as soon as the dice are thrown. Keep
        # showing the old scores and log until they land.
        if not self.rolling:
            self.hud.fill((0, 0, 0, 0))
            self.canvas = self.hud
            self.draw_scores()
            self.draw_header()
            self.draw_log()
            self.canvas = self.screen
        self.screen.blit(self.hud, (0, 0))
        self.draw_dice()
        self.draw_banner()
        if self.rolling:
            self.text("Rolling...", (CENTER, 458), 28, DIM, "center")
        else:
            self.draw_status()
            self.draw_actions()

    def draw_scores(self):
        game = self.game
        self.panel((12, 12, SIDEBAR - 24, HEIGHT - 24))
        self.text(f"FIRST TO {game.rules.target}", (SIDEBAR // 2, 40), 26, GOLD, "center")
        for i, player in enumerate(game.players):
            card = pygame.Rect(22, 66 + i * 90, SIDEBAR - 44, 82)
            current = i == game.current and game.phase is not Phase.GAME_OVER
            won = player is game.winner
            if current or won:
                self.panel(card, (92, 70, 190, 130), GOLD if won else (150, 125, 245))
            color = DIM if player.out else TEXT
            seat = self.seats.get(player)  # None for computers
            editing = seat is not None and seat == self.editing
            hover = seat is not None and card.collidepoint(pygame.mouse.get_pos())
            if editing:
                self.panel((card.x + 5, card.y + 6, NAME_WIDTH + 20, 30), (12, 10, 30, 255), GOLD)
            elif seat is not None:
                self.buttons.append((card, None, lambda seat=seat: self.start_editing(seat)))
            name = self.edit_label() if editing else player.name
            self.text(name, (card.x + 12, card.y + 12), 28, color)
            score = int(self.shown_scores.get(player, 0))
            self.text(str(score), (card.right - 12, card.y + 9), 34, color, "topright")
            note = ("winner" if won else "out" if player.out else
                    "leader" if player is game.leader else
                    "" if player.on_board else "not on the board")
            if editing:
                note = "Enter saves, Esc cancels"
            elif hover:
                note = "click to rename"
            kind = player.computer.title() if player.computer else "Human (allegedly)"
            self.text(kind, (card.x + 12, card.y + 37), 20, DIM)
            self.text(note, (card.x + 12, card.y + 51), 20, DIM)
            bar = pygame.Rect(card.x + 12, card.bottom - 13, card.width - 24, 7)
            pygame.draw.rect(self.canvas, (60, 55, 95), bar, border_radius=4)
            filled = int(bar.width * min(1, score / game.rules.target))
            if filled >= 4:
                fill = DIM if player.out else GOLD
                pygame.draw.rect(self.canvas, fill, (*bar.topleft, filled, 7), border_radius=4)

    def draw_header(self):
        game = self.game
        over = game.phase is Phase.GAME_OVER
        turn = "seeding turn" if game.seeding else "turn"
        self.text("Game over" if over else f"{game.player.name}'s {turn}", (SIDEBAR + 30, 34), 44)
        self.text(str(game.turn_points), (WIDTH - 30, 18), 76, GOLD, "topright")
        self.text("points this turn", (WIDTH - 30, 76), 22, DIM, "topright")
        self.panel((SIDEBAR + 20, TRAY_Y - 64, WIDTH - SIDEBAR - 40, 128))
        if not any(die.scored for die in game.dice):
            self.text("SET ASIDE", (CENTER, TRAY_Y), 30, (82, 76, 122), "center")

    def draw_dice(self):
        now = pygame.time.get_ticks()
        shake = 0
        if self.banner and self.game.phase is Phase.TURN_OVER and not self.game.last_play:
            age = (now - self.banner[2]) / 1000
            shake = 12 * math.sin(age * 55) * max(0, 1 - age * 2)
        for sprite, die in zip(self.sprites, self.game.dice):
            progress = 1
            if self.rolling_die(sprite.index):
                progress = min(1, (now - self.roll_started) / max(1, ROLL_TIME))
            sprite.draw(self.screen, die.face, progress, shake)

    def draw_banner(self):
        if not self.banner:
            return
        text, color, start = self.banner
        age = pygame.time.get_ticks() - start
        if self.game.phase in (Phase.TURN_OVER, Phase.GAME_OVER):
            age = min(age, 200)  # stays up until the player moves on
        if age < BANNER_TIME:
            size = 36 + int(20 * min(1, age / 150))
            self.text(text, (CENTER + 2, 119), size, (10, 8, 24), "center")
            self.text(text, (CENTER, 116), size, color, "center")

    def draw_status(self):
        game = self.game
        if game.phase is Phase.GAME_OVER:
            message, color = f"{game.winner.name} wins the game!", GOLD
        elif game.phase is Phase.TURN_OVER and game.last_play:
            message, color = f"{game.player.name} starts with {game.player.score} points", GOOD
        elif game.phase is Phase.TURN_OVER:
            message = f"{game.player.name} is out of the game" if game.player.out else \
                f"{game.player.name} scores nothing this turn"
            color = BAD
        elif self.computer_turn:
            message, color = f"{game.player.name} is playing...", DIM
        elif game.phase is Phase.CHOOSE:
            message, color = "The Flaming Sun is wild. Choose how to use it:", GOLD
            if game.rules.keep_what_you_want:
                message = "Choose what to keep. The rest can be rolled again:"
        else:
            message = game.must_roll_reason or "Roll again or bank your points"
            color = TEXT
        self.text(message, (CENTER, 458), 28, color, "center")

    def draw_actions(self):
        game, y = self.game, 486
        if game.phase is Phase.GAME_OVER:
            self.button("New game (N)", (CENTER - 110, y, 220, 54), self.new_game, pygame.K_n)
        elif self.computer_turn:
            pass  # no buttons while the computer plays
        elif game.phase is Phase.TURN_OVER:
            self.button("Continue (N)", (CENTER - 110, y, 220, 54),
                        lambda: self.act(game.next_turn), pygame.K_n)
        elif game.phase is Phase.CHOOSE:
            plays = game.plays
            columns = min(len(plays), 3 if len(plays) <= 9 else 4)
            width = 276 if columns <= 3 else 206
            step, height = (62, 54) if len(plays) <= 3 else (39, 33)
            left = CENTER - columns * width // 2 + 4
            for i, play in enumerate(plays):
                label = f"{i + 1}: {play.label} (+{play.points})"
                rect = (left + i % columns * width, y - 4 + i // columns * step, width - 8, height)
                self.button(label, rect, lambda i=i: self.act(lambda: game.choose(i)),
                            pygame.K_1 + i if i < 9 else None)
        else:
            count = len(game.dice_to_roll)
            noun = "die" if count == 1 else "dice"
            self.button(f"Roll {count} {noun} (Space)", (CENTER - 240, y, 230, 54),
                        lambda: self.act(game.roll), pygame.K_SPACE)
            label = f"Bank {game.turn_points} (B)" if game.can_bank else "Bank (B)"
            self.button(label, (CENTER + 10, y, 230, 54),
                        lambda: self.act(game.bank), pygame.K_b, game.can_bank)

    def draw_log(self):
        self.panel((SIDEBAR + 20, 604, WIDTH - SIDEBAR - 40, 104))
        lines = self.game.log[-4:]
        for i, line in enumerate(lines):
            color = TEXT if i == len(lines) - 1 else DIM
            self.text(line, (SIDEBAR + 38, 613 + i * 22), 22, color)

    # Main loop

    def draw(self):
        self.buttons = []
        self.sliders = []
        self.sky.draw(self.screen, pygame.time.get_ticks() / 1000)
        if self.game:
            self.draw_game()
        else:
            self.draw_setup()
        state = "off" if self.sounds.muted else "on"
        left = 780 if self.game else WIDTH - 180
        self.button(f"Sound {state} (M)", (left, 18, 160, 32), self.sounds.toggle_mute,
                    pygame.K_m)
        # Once the game is over, the New game button goes to the menu instead
        if self.game and (self.rolling or self.game.phase is not Phase.GAME_OVER):
            self.button("Quit (Q)", (left, 58, 77, 32), self.ask_to_quit, pygame.K_q)
            self.button("Help (H)", (left + 83, 58, 77, 32), self.open_help, pygame.K_h)
        self.sparks.draw(self.screen)
        if self.confirming_quit:
            self.draw_quit_question()
        if self.help_page is not None:
            self.draw_help()
        if self.showing_credits:
            self.draw_credits()
        pygame.display.flip()

    def handle(self, event):
        if self.editing is not None and self.edit(event):
            return
        if not self.game and self.drag(event):
            self.draw()  # a new number of players moves things around
            return
        if (self.confirming_quit and event.type == pygame.KEYDOWN
                and event.key == pygame.K_ESCAPE):
            self.keep_playing()
            return
        for rect, key, action in self.buttons:
            clicked = (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                       and rect.collidepoint(event.pos))
            pressed = event.type == pygame.KEYDOWN and key is not None and event.key == key
            if clicked or pressed:
                if not self.game:
                    self.sounds.play("click")
                action()
                self.save_settings()
                self.draw()  # refresh the buttons before the next event
                return

    def run(self):
        self.draw()
        while True:
            dt = min(0.05, self.clock.tick(60) / 1000)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    if self.editing is not None:
                        self.finish_editing()
                    self.save_settings()
                    pygame.quit()
                    return
                self.handle(event)
            self.update(dt)
            self.draw()


if __name__ == "__main__":
    App(sys.argv[1:], settings.default_path()).run()
