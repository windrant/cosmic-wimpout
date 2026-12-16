"""Sound effects, all generated in code. Silent if there is no audio device."""

import math
import random
from array import array

import pygame

RATE = 22050  # samples per second


def prepare():
    """Ask for the format these sounds use. Call before pygame.init()."""
    pygame.mixer.pre_init(RATE, -16, 1, 512, allowedchanges=0)


# --- Building blocks: every sound is a list of samples, roughly -1 to 1 -------


def silence(seconds):
    return [0.0] * int(RATE * seconds)


def mix(track, sound, at=0.0, volume=1.0):
    """Add `sound` to `track`, starting `at` seconds in."""
    start = int(RATE * at)
    track.extend([0.0] * (start + len(sound) - len(track)))
    for i, sample in enumerate(sound):
        track[start + i] += sample * volume


def bell(frequency, seconds):
    """A struck note that rings and fades."""
    a, b = math.tau * frequency / RATE, math.tau * frequency * 2.76 / RATE
    return [math.exp(-4.5 * i / RATE / seconds)
            * (math.sin(a * i) + 0.35 * math.exp(-9 * i / RATE) * math.sin(b * i))
            for i in range(int(RATE * seconds))]


def brass(start, end, seconds, wobble=0.0):
    """A buzzy horn sliding from one pitch to another."""
    samples, phase, count = [], 0.0, int(RATE * seconds)
    for i in range(count):
        t = i / count
        pitch = start + (end - start) * t
        pitch *= 1 + wobble * math.sin(math.tau * 6 * i / RATE)
        phase += math.tau * pitch / RATE
        level = min(1, i / (RATE * 0.03), (count - i) / (RATE * 0.06))
        samples.append(level * sum(math.sin(phase * n) / n for n in range(1, 7)))
    return samples


def noise(seconds, softness, rng):
    """A fading hiss. `softness` from 0 (bright) to nearly 1 (a deep rumble)."""
    samples, value, count = [], 0.0, int(RATE * seconds)
    for i in range(count):
        value = value * softness + rng.uniform(-1, 1) * (1 - softness)
        samples.append(value * (1 - i / count) ** 2)
    peak = max(map(abs, samples))
    return [s / peak for s in samples]


# --- The sounds -------------------------------------------------------------


def _roll():
    """Dice clattering, slowing down as they settle."""
    rng, track, at = random.Random(3), silence(0.75), 0.0
    while at < 0.7:
        knock = noise(0.03, 0.35, rng)
        mix(knock, bell(rng.uniform(700, 1500), 0.03), volume=0.7)
        mix(track, knock, at, rng.uniform(0.5, 1) * (1 - at * 0.6))
        at += rng.uniform(0.02, 0.05) + at * 0.09
    return track


def _tune(notes, step, length):
    track = []
    for i, frequency in enumerate(notes):
        mix(track, bell(frequency, length), i * step)
    return track


def _freight():
    """A train whistle: two long chords."""
    track = []
    for at, seconds in ((0, 0.3), (0.4, 0.8)):
        for frequency in (311, 370, 466):
            mix(track, brass(frequency, frequency * 0.98, seconds), at)
    return track


def _wimpout():
    """Sad trombone."""
    track = []
    for at, start, end, seconds in ((0, 233, 231, 0.24), (0.27, 220, 218, 0.24)):
        mix(track, brass(start, end, seconds), at)
    mix(track, brass(208, 185, 0.65, wobble=0.025), 0.54)
    return track


def _supernova():
    rng = random.Random(5)
    track = noise(1.6, 0.97, rng)
    mix(track, noise(0.5, 0.5, rng), volume=0.5)
    mix(track, brass(160, 35, 1.2), volume=0.3)
    return track


def _win():
    track = []
    for at, frequency, seconds in ((0, 392, 0.14), (0.16, 392, 0.14), (0.32, 392, 0.14),
                                   (0.48, 523, 0.36), (0.88, 466, 0.16), (1.06, 523, 0.8)):
        mix(track, brass(frequency, frequency, seconds), at)
        mix(track, brass(frequency * 1.26, frequency * 1.26, seconds), at, 0.6)
    mix(track, _tune((1047, 1319, 1568, 2093), 0.09, 0.8), 1.1, 0.7)
    return track


# name: (recipe, loudness from 0 to 1)
RECIPES = {
    "click": (lambda: bell(900, 0.06), 0.25),
    "roll": (_roll, 0.5),
    "score": (lambda: _tune((880, 1175), 0.07, 0.3), 0.35),
    "flash": (lambda: _tune((784, 988, 1175, 1568), 0.07, 0.7), 0.45),
    "freight": (_freight, 0.45),
    "reroll": (lambda: _tune((587, 494), 0.12, 0.25), 0.35),
    "choose": (lambda: _tune((1319, 1661, 1976), 0.05, 0.5), 0.3),
    "bank": (lambda: _tune((1568, 2093, 2637), 0.06, 0.35), 0.35),
    "wimpout": (_wimpout, 0.45),
    "supernova": (_supernova, 0.7),
    "win": (_win, 0.5),
}


def render(name):
    """Build one sound as 16-bit samples."""
    recipe, loudness = RECIPES[name]
    samples = recipe()
    scale = 32767 * loudness / max(map(abs, samples))
    return array("h", [int(s * scale) for s in samples])


class SoundBox:
    def __init__(self):
        self.muted = False
        self.sounds = {}
        if pygame.mixer.get_init():
            self.sounds = {name: pygame.mixer.Sound(buffer=render(name)) for name in RECIPES}

    def play(self, name, volume=1.0):
        if self.sounds and not self.muted:
            self.sounds[name].set_volume(volume)
            self.sounds[name].play()

    def toggle_mute(self):
        self.muted = not self.muted
        if self.muted and self.sounds:
            pygame.mixer.stop()
