"""Artwork, all drawn in code: dice faces, the starry background and sparks."""

import math
import random
from functools import lru_cache

import pygame

from engine import Face

GOLD = (255, 200, 80)
SCALE = 4  # shapes are drawn this many times too big, then smoothed down


def star_points(cx, cy, outer, inner, points=5, turn=-90):
    result = []
    for i in range(points * 2):
        radius = inner if i % 2 else outer
        angle = math.radians(turn + i * 180 / points)
        result.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return result


# --- Dice -------------------------------------------------------------------
# Each symbol is drawn on a square surface of side n.


def _swirl(surface, n, ink, _paper):
    for half_turn in (0, 180):
        outer, inner = [], []
        for i in range(41):
            t = i / 40
            angle = math.radians(half_turn + 100 + t * 190)
            radius = n * (0.30 - 0.06 * t)
            width = n * 0.075 * math.sin(math.pi * t) ** 0.8
            for edge, r in ((outer, radius + width), (inner, radius - width)):
                edge.append((n / 2 + r * math.cos(angle), n / 2 + r * math.sin(angle)))
        pygame.draw.polygon(surface, ink, outer + inner[::-1])


def _triangle(surface, n, ink, _paper):
    half, height = n * 0.155, n * 0.27
    for cx, top in ((0.5, 0.2), (0.33, 0.52), (0.67, 0.52)):
        x, y = cx * n, top * n
        pygame.draw.polygon(surface, ink, [(x, y), (x + half, y + height), (x - half, y + height)])


def _lightning(surface, n, ink, _paper):
    bolt = [(0, 0), (0.6, -0.26), (0.52, -0.05), (1, 0), (0.4, 0.26), (0.48, 0.05)]
    length = n * 0.36
    for degrees in (45, 135, 225, 315):
        c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        points = []
        for u, v in bolt:
            along, across = n * 0.08 + u * length, v * length
            points.append((n / 2 + along * c - across * s, n / 2 + along * s + across * c))
        pygame.draw.polygon(surface, ink, points)


def _stars(surface, n, ink, _paper):
    for x in (0.34, 0.66):
        for y in (0.23, 0.5, 0.77):
            pygame.draw.polygon(surface, ink, star_points(x * n, y * n, n * 0.125, n * 0.052))


def _number(text):
    def draw(surface, n, ink, paper):
        image = pygame.font.Font(None, int(n * 0.98)).render(text, True, ink)
        box = image.get_bounding_rect()
        surface.blit(image, image.get_rect().move(n / 2 - box.centerx, n / 2 - box.centery))
        # A little star, like the ones on the real dice
        x, y = (0.2, 0.2) if text == "5" else (0.14, 0.16)
        pygame.draw.polygon(surface, ink, star_points(x * n, y * n, n * 0.07, n * 0.03))
    return draw


def _sun(surface, n, _ink, paper):
    centre = n / 2
    pygame.draw.polygon(surface, GOLD, star_points(centre, centre, n * 0.43, n * 0.26, 16))
    pygame.draw.circle(surface, paper, (centre, centre), n * 0.235)
    pygame.draw.circle(surface, GOLD, (centre, centre), n * 0.2)
    pygame.draw.polygon(surface, paper, star_points(centre, centre, n * 0.13, n * 0.052))


SYMBOLS = {
    Face.SWIRL: _swirl, Face.TRIANGLE: _triangle, Face.LIGHTNING: _lightning,
    Face.FIVE: _number("5"), Face.STAR: _stars, Face.TEN: _number("10"), Face.SUN: _sun,
}


@lru_cache(maxsize=None)
def die_image(face, black, size):
    """A finished die. `face` may be None for a blank one."""
    n = size * SCALE
    if black:
        edge, paper, ink = (72, 70, 92), (22, 21, 32), (240, 240, 248)
    else:
        edge, paper, ink = (178, 174, 190), (247, 245, 238), (26, 24, 38)
    image = pygame.Surface((n, n), pygame.SRCALPHA)
    pygame.draw.rect(image, edge, (0, 0, n, n), border_radius=int(n * 0.2))
    margin = int(n * 0.035)
    top = pygame.Rect(margin, int(margin * 0.6), n - 2 * margin, n - int(margin * 2.8))
    pygame.draw.rect(image, paper, top, border_radius=int(n * 0.18))
    if face:
        side = int(n * 0.86)
        symbol = pygame.Surface((side, side), pygame.SRCALPHA)
        SYMBOLS[face](symbol, side, ink, paper)
        image.blit(symbol, symbol.get_rect(center=top.center))
    return pygame.transform.smoothscale(image, (size, size))


@lru_cache(maxsize=None)
def glow(radius, color):
    """A soft round light, to be added to whatever is behind it."""
    small = pygame.Surface((64, 64))
    for r in range(32, 0, -1):
        strength = (1 - r / 32) ** 2
        pygame.draw.circle(small, [int(c * strength) for c in color], (32, 32), r)
    return pygame.transform.smoothscale(small, (radius * 2, radius * 2))


@lru_cache(maxsize=None)
def shadow(size):
    small = pygame.Surface((64, 64), pygame.SRCALPHA)
    for r in range(32, 0, -1):
        pygame.draw.circle(small, (0, 0, 0, int(150 * (1 - r / 32))), (32, 32), r)
    return pygame.transform.smoothscale(small, (size, size // 3))


# --- Background -------------------------------------------------------------


class Sky:
    def __init__(self, width, height):
        rng = random.Random(42)  # the same sky every time
        self.base = pygame.Surface((width, height))
        for y in range(height):
            t = y / height
            pygame.draw.line(self.base, (int(14 + 16 * t), int(11 + 6 * t), int(34 + 24 * t)),
                             (0, y), (width, y))
        for _ in range(9):
            color = rng.choice(((52, 20, 74), (16, 34, 84), (62, 20, 52), (12, 48, 66)))
            radius = rng.randint(180, 380)
            spot = (rng.randint(0, width) - radius, rng.randint(0, height) - radius)
            self.base.blit(glow(radius, color), spot, special_flags=pygame.BLEND_RGB_ADD)
        for _ in range(260):
            shade = rng.randint(60, 150)
            self.base.set_at((rng.randrange(width), rng.randrange(height)), (shade, shade, shade))
        self.twinklers = [(rng.randrange(width), rng.randrange(height), rng.uniform(0.6, 2.2),
                           rng.uniform(0, 6.3), rng.choice((1, 1, 2))) for _ in range(70)]

    def draw(self, surface, seconds):
        surface.blit(self.base, (0, 0))
        for x, y, speed, phase, size in self.twinklers:
            shade = int(150 + 100 * math.sin(seconds * speed + phase))
            pygame.draw.circle(surface, (shade, shade, min(255, shade + 20)), (x, y), size)


class Sparks:
    """Little stars that fly out and fade."""

    def __init__(self):
        self.items = []

    def burst(self, pos, color, count=14, speed=260):
        for _ in range(count):
            angle, v = random.uniform(0, math.tau), random.uniform(0.3, 1) * speed
            life = random.uniform(0.5, 1.1)
            self.items.append([*pos, v * math.cos(angle), v * math.sin(angle), life, life, color])

    def update(self, dt):
        for item in self.items:
            item[0] += item[2] * dt
            item[1] += item[3] * dt
            item[3] += 220 * dt  # gravity
            item[4] -= dt
        self.items = [item for item in self.items if item[4] > 0]

    def draw(self, surface):
        for x, y, _, _, life, full, color in self.items:
            size = 2 + 7 * life / full
            pygame.draw.polygon(surface, color, star_points(x, y, size, size * 0.42, turn=life * 300))
