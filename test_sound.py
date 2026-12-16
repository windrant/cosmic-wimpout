import unittest

import sound


class SoundTests(unittest.TestCase):
    def test_every_sound_is_audible_and_short(self):
        for name, (_, loudness) in sound.RECIPES.items():
            with self.subTest(name):
                samples = sound.render(name)
                self.assertAlmostEqual(max(map(abs, samples)) / 32767, loudness, places=2)
                self.assertLess(len(samples) / sound.RATE, 2.5)
                self.assertLess(abs(samples[-1]) / 32767, 0.05)  # no click at the end


if __name__ == "__main__":
    unittest.main()
