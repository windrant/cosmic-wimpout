import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

import guide
from main import COMPUTER_NAMES, MAX_PLAYERS, App


class RenameTests(unittest.TestCase):
    def setUp(self):
        self.app = App(["Alice", "Bob"])
        self.app.num_players, self.app.num_computers = 3, 1
        self.app.draw()

    def key(self, key):
        self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=key))
        self.app.draw()

    def type(self, text):
        for letter in text:
            # A real key press sends both events
            self.key(ord(letter.lower()))
            self.app.handle(pygame.event.Event(pygame.TEXTINPUT, text=letter))

    def click(self, pos):
        self.app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
        self.app.draw()

    def clear(self):
        for _ in range(20):
            self.key(pygame.K_BACKSPACE)

    def test_rename_on_setup_screen(self):
        self.click((980, 255))
        self.clear()
        self.type("Mo B")  # M and Space are shortcuts, but not while typing
        self.assertIsNone(self.app.game)
        self.assertFalse(self.app.sounds.muted)
        self.key(pygame.K_RETURN)
        self.key(pygame.K_SPACE)
        names = [p.name for p in self.app.game.players]
        self.assertEqual(names[:2], ["Mo B", "Bob"])
        self.assertIn(names[2], COMPUTER_NAMES)

    def test_clicking_start_saves_the_name(self):
        self.click((980, 255))
        self.type("X")
        self.click((560, 666))
        self.assertEqual(self.app.game.players[0].name, "AliceX")

    def test_rename_during_game_is_kept_for_the_next(self):
        self.app.start()
        self.app.draw()
        game = self.app.game
        game.players.reverse()  # a seeding turn can change the order
        self.app.draw()
        self.click((100, 66 + 90 + 40))  # second card, still Bob
        self.clear()
        self.type("Bea")
        self.key(pygame.K_RETURN)
        self.assertEqual([p.name for p in game.players][1:], ["Bea", "Alice"])
        self.assertEqual(game.roll_count, 0)
        self.app.new_game()
        self.app.start()
        self.assertEqual(self.app.game.players[1].name, "Bea")

    def test_escape_and_empty_names_change_nothing(self):
        for finish in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.click((980, 255))
            self.clear()
            if finish == pygame.K_ESCAPE:
                self.type("Zed")
            self.key(finish)
            self.assertEqual(self.app.names[0], "Alice")

    def test_computers_cannot_be_renamed_and_wait_while_typing(self):
        self.app.start()
        self.app.draw()
        self.click((100, 66 + 180 + 40))
        self.assertIsNone(self.app.editing)
        self.app.game.current = 2
        self.click((100, 66 + 40))
        self.app.computer_moves_at = 0
        self.app.update()
        self.assertEqual(self.app.game.roll_count, 0)
        self.key(pygame.K_RETURN)
        self.app.computer_moves_at = 0
        self.app.update()
        self.assertEqual(self.app.game.roll_count, 1)

    def test_long_names_are_trimmed_to_fit(self):
        self.assertEqual(self.app.fit_name("i" * 50), "i" * 13)
        self.assertLess(len(self.app.fit_name("W" * 13)), 13)


class SliderTests(unittest.TestCase):
    PLAYERS_Y, COMPUTERS_Y = 214, 254
    LEFT, RIGHT = 572, 770  # ends of the tracks

    def setUp(self):
        self.app = App()
        self.app.draw()

    def mouse(self, kind, pos, held=True):
        details = {"buttons": (held, 0, 0)} if kind == pygame.MOUSEMOTION else {"button": 1}
        self.app.handle(pygame.event.Event(kind, pos=pos, **details))

    def counts(self):
        return self.app.num_players, self.app.num_computers

    def test_click_and_drag(self):
        self.mouse(pygame.MOUSEBUTTONDOWN, (self.RIGHT, self.PLAYERS_Y))
        self.assertEqual(self.counts(), (7, 1))
        self.mouse(pygame.MOUSEMOTION, (self.LEFT + 80, 600))  # may wander off the track
        self.assertEqual(self.counts(), (4, 1))
        self.mouse(pygame.MOUSEMOTION, (-50, self.PLAYERS_Y))
        self.assertEqual(self.counts(), (2, 1))
        self.mouse(pygame.MOUSEBUTTONUP, (-50, self.PLAYERS_Y))
        self.mouse(pygame.MOUSEMOTION, (self.RIGHT, self.PLAYERS_Y))
        self.assertEqual(self.counts(), (2, 1))

    def test_computers_never_outnumber_players(self):
        self.mouse(pygame.MOUSEBUTTONDOWN, (self.RIGHT, self.PLAYERS_Y))
        self.mouse(pygame.MOUSEBUTTONUP, (self.RIGHT, self.PLAYERS_Y))
        self.mouse(pygame.MOUSEBUTTONDOWN, (self.RIGHT, self.COMPUTERS_Y))
        self.mouse(pygame.MOUSEBUTTONUP, (self.RIGHT, self.COMPUTERS_Y))
        self.assertEqual(self.counts(), (7, 7))
        self.mouse(pygame.MOUSEBUTTONDOWN, (self.LEFT, self.PLAYERS_Y))
        self.assertEqual(self.counts(), (2, 2))

    def test_drag_stops_if_released_outside_or_game_starts(self):
        self.mouse(pygame.MOUSEBUTTONDOWN, (self.LEFT, self.PLAYERS_Y))
        self.mouse(pygame.MOUSEMOTION, (self.RIGHT, self.PLAYERS_Y), held=False)
        self.assertEqual(self.counts(), (2, 1))
        self.mouse(pygame.MOUSEBUTTONDOWN, (self.LEFT, self.PLAYERS_Y))
        self.app.start()
        self.mouse(pygame.MOUSEMOTION, (self.RIGHT, self.PLAYERS_Y))
        self.app.new_game()
        self.mouse(pygame.MOUSEMOTION, (self.RIGHT, self.PLAYERS_Y))
        self.assertEqual(self.counts(), (2, 1))


class CreditsTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.draw()

    def key(self, key):
        self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=key))
        self.app.draw()

    def click(self, pos):
        self.app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
        self.app.draw()

    def test_opens_fits_and_closes(self):
        self.click((350, 670))
        self.assertTrue(self.app.showing_credits)
        self.assertGreaterEqual(self.app.draw_credits(), 0)
        self.key(pygame.K_SPACE)  # can't start a game behind the page
        self.assertIsNone(self.app.game)
        self.key(pygame.K_ESCAPE)
        self.assertFalse(self.app.showing_credits)

    def test_links_open_without_the_punctuation_around_them(self):
        self.key(pygame.K_c)
        links = [rect for rect, key, _ in self.app.buttons if key is None]
        with mock.patch("main.webbrowser.open") as browser:
            for rect in links:
                self.click(rect.center)
        self.assertEqual([call.args[0] for call in browser.call_args_list], [
            "https://cosmicwimpout.com",
            "https://boardgamegeek.com/filepage/247762/cosmic-wimpout-rules"])
        self.assertTrue(self.app.showing_credits)


class HelpTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.draw()

    def key(self, key):
        self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=key))
        self.app.draw()

    def test_every_page_fits(self):
        rules = self.app.rules
        rules.freight_trains, rules.sun_freight_trains = False, True
        for page in range(len(guide.PAGES)):
            self.app.help_page = page
            self.assertGreaterEqual(self.app.draw_help(), 0, guide.PAGES[page][0])

    def test_turning_pages_stops_at_the_ends(self):
        self.key(pygame.K_h)
        self.key(pygame.K_LEFT)
        self.assertEqual(self.app.help_page, 0)
        for _ in range(20):
            self.key(pygame.K_RIGHT)
        self.assertEqual(self.app.help_page, len(guide.PAGES) - 1)
        self.key(pygame.K_SPACE)  # can't start a game behind the page
        self.assertIsNone(self.app.game)
        self.key(pygame.K_ESCAPE)
        self.assertIsNone(self.app.help_page)

    def test_game_waits_while_help_is_open(self):
        self.app.start()
        self.app.draw()
        game = self.app.game
        game.current = 1  # a computer
        self.app.draw()
        self.key(pygame.K_h)
        self.app.computer_moves_at = 0
        self.app.update()
        self.assertEqual(game.roll_count, 0)
        self.key(pygame.K_ESCAPE)
        self.app.computer_moves_at = 0
        self.app.update()
        self.assertEqual(game.roll_count, 1)


class QuitTests(unittest.TestCase):
    def setUp(self):
        self.app = App(["Alice"])
        self.app.start()
        self.app.draw()
        self.game = self.app.game

    def key(self, key):
        self.app.handle(pygame.event.Event(pygame.KEYDOWN, key=key))
        self.app.draw()

    def test_yes_returns_to_the_menu(self):
        self.key(pygame.K_q)
        self.assertIs(self.app.game, self.game)  # only asks at first
        self.key(pygame.K_y)
        self.assertIsNone(self.app.game)
        self.key(pygame.K_SPACE)  # and a new game can be started
        self.assertIsNotNone(self.app.game)
        self.assertFalse(self.app.confirming_quit)

    def test_no_carries_on(self):
        for answer in (pygame.K_n, pygame.K_ESCAPE):
            self.key(pygame.K_q)
            self.key(pygame.K_SPACE)  # can't roll behind the question
            self.assertEqual(self.game.roll_count, 0)
            self.key(answer)
            self.assertIs(self.app.game, self.game)
            self.assertFalse(self.app.confirming_quit)
        self.key(pygame.K_SPACE)
        self.assertEqual(self.game.roll_count, 1)

    def test_can_quit_while_the_dice_tumble(self):
        self.key(pygame.K_SPACE)
        self.assertTrue(self.app.rolling)
        self.key(pygame.K_q)
        self.key(pygame.K_y)
        self.app.update()
        self.assertIsNone(self.app.game)

    def test_computers_wait_for_the_answer(self):
        self.game.current = 1
        self.app.draw()
        self.key(pygame.K_q)
        self.app.computer_moves_at = 0
        self.app.update()
        self.assertEqual(self.game.roll_count, 0)


class ComputerNameTests(unittest.TestCase):
    def test_names_are_random_and_never_repeated(self):
        app = App(["alex", "Maya"])  # names on the computers' list, whatever the case
        seen = set()
        for humans in (0, 1, 2):
            app.num_players, app.num_computers = MAX_PLAYERS, MAX_PLAYERS - humans
            for _ in range(50):
                app.start()
                names = [p.name.casefold() for p in app.game.players]
                self.assertEqual(len(set(names)), MAX_PLAYERS)
                computers = {p.name for p in app.game.players if p.computer}
                self.assertLessEqual(computers, set(COMPUTER_NAMES))
                seen |= computers
        self.assertEqual(seen, set(COMPUTER_NAMES))


class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "new folder" / "settings.json"

    def change_everything(self):
        app = App(settings_path=self.path)
        app.names[0], app.names[1] = "Zoë", "Bea"
        app.num_players, app.num_computers, app.style = 5, 2, "reckless"
        app.rules.target, app.rules.opening_minimum = 500, 0
        for rule in ("last_lick", "freight_trains", "sun_freight_trains", "keep_what_you_want",
                     "keep_rolling", "seeding_turn"):
            setattr(app.rules, rule, not getattr(app.rules, rule))
        app.draw()
        app.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m))  # mutes and saves
        return app.current_settings()

    def test_everything_is_remembered(self):
        saved = self.change_everything()
        self.assertTrue(saved["muted"])
        self.assertEqual(App(settings_path=self.path).current_settings(), saved)

    def test_renaming_is_saved_straight_away(self):
        app = App(settings_path=self.path)
        app.start_editing(0)
        app.edit_text = "Max"
        app.finish_editing()
        self.assertEqual(App(settings_path=self.path).names[0], "Max")

    def test_command_line_names_win(self):
        self.change_everything()
        app = App(["Ann"], self.path)
        self.assertEqual(app.names[:2], ["Ann", "Bea"])
        self.assertEqual((app.num_players, app.num_computers), (5, 2))
        app = App(["A", "B", "C", "D"], self.path)
        self.assertEqual((app.num_players, app.num_computers), (5, 1))

    def test_bad_files_are_ignored(self):
        defaults = App().current_settings()
        self.path.parent.mkdir()
        bad = {"names": [5, "", None], "players": 99, "computers": "x", "style": [],
               "muted": "yes", "rules": {"target": 7, "last_lick": 0, "nonsense": 1}}
        for text in ("", "{oops", "[]", json.dumps(bad), '{"names": 3, "rules": 4}'):
            self.path.write_text(text)
            self.assertEqual(App(settings_path=self.path).current_settings(), defaults)

    def test_nothing_is_written_without_a_path(self):
        app = App()
        app.save_settings()
        self.assertIsNone(app.saved)


if __name__ == "__main__":
    unittest.main()
