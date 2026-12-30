#!/usr/bin/env python3
"""A trial of the grocery store in a smoother look, into art/store-soft/: the same shop as tools/make_store.py, its goods in soft light instead of
flat bands and dark lines. The game shows it with ?look=soft on the address.

Usage: python3 tools/make_store_soft.py goods [name ...]   the goods' own pictures
       python3 tools/make_store_soft.py small [name ...]   the tills, baskets, trolleys, doors and other small things
       python3 tools/make_store_soft.py shop [workers]     the shop with the goods in it
"""
import os
import tempfile
import json
import multiprocessing
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_animals as A  # noqa: E402
import make_store as S  # noqa: E402
from make_animals import colour, ell, flat, rounded, smooth_union, tint, tube  # noqa: E402

OUT = A.ROOT / "art/store-soft"
FINE = 8  # the pictures' pixels to one of the world's while making them: twice what they're saved at
SMOOTH = 2  # and rays to each of those, each way
WORK = Path(os.environ.get("SATNE_WORK") or Path(tempfile.gettempdir()) / "satne-store-soft")  # the goods at that size, kept between the two steps


def ramp(a, b, k):
    k = np.clip(k, 0, 1)[:, None]
    return colour(a) * (1 - k) + colour(b) * k


def moved(field, size=1.0, turn=0.0, at=(0, 0, 0)):
    """A field or a paint of a model made larger, turned round z by degrees and moved."""
    c, s, at = np.cos(np.radians(turn)), np.sin(np.radians(turn)), np.array(at, float)
    def placed(p):
        q = (p - at) / size
        return np.stack([q[:, 0] * c + q[:, 1] * s, q[:, 1] * c - q[:, 0] * s, q[:, 2]], axis=1)
    return lambda p: field(placed(p)), size


def put(parts, size=1.0, turn=0.0, at=(0, 0, 0)):
    out = []
    for field, paint, *gloss in parts:
        f, k = moved(field, size, turn, at)
        out.append((lambda p, f=f, k=k: f(p) * k, moved(paint, size, turn, at)[0], *gloss))
    return out


# ------------------------------------------------------------- the goods with better models: (field, paint, how shiny)
def leaf(at, long=2.4, up=0.0):
    x0, y0, z0 = at
    field = lambda p: np.maximum(ell((x0 + long * 0.9, y0, z0 + up), (long, long * 0.5, 1.2))(p), np.abs(p[:, 2] - z0 - up + 0.1 * (p[:, 0] - x0 - long * 0.9) ** 2) - 0.2) * 0.7
    return field, lambda p: ramp("#3f8a2e", "#8fce5a", 1 - np.abs(p[:, 1] - y0) * 5), 0.3


def round_fruit(low, high, wide=6.4, dent=1.9, tall=1.0, ribs=0, stalk=True, leafy=False, blush="", gloss=0.8):
    """Like an apple: a ring of flesh round a dimple."""
    thick, z0 = wide - dent, (wide - dent) * tall
    def field(p):
        r, a = np.hypot(p[:, 0], p[:, 1]), np.arctan2(p[:, 1], p[:, 0])
        return (np.sqrt((r - dent) ** 2 + ((p[:, 2] - z0) / tall) ** 2) - thick + (ribs and 0.22 * np.abs(np.sin(a * ribs / 2)) ** 0.6 * np.clip((p[:, 2] - z0) / thick + 0.4, 0, 1))) * 0.75 * min(tall, 1)
    def paint(p):
        a, k = np.arctan2(p[:, 1], p[:, 0]), (p[:, 2] / (2 * z0))
        out = ramp(low, high, k)
        if blush:
            streak = 0.5 + 0.5 * np.sin(a * 23 + np.sin(a * 7) * 2)
            m = np.clip((k - 0.62) * 3, 0, 1) * (0.45 + 0.55 * streak) * np.clip(0.55 + 0.5 * np.sin(a + 2.4), 0, 1)
            out = out * (1 - m[:, None]) + colour(blush) * m[:, None]
        return out
    top = 2 * z0
    parts = [(field, paint, gloss)]
    if stalk:
        parts.append((tube((0, 0, top - 3), (0.9, -0.5, top + 1.8), 0.4, 0.5), flat("#6b4526"), 0.1))
    if leafy:
        parts.append(leaf((0.8, -0.4, top + 1), 2.7, 0.3))
    return parts


def apple():
    return round_fruit("#b3141f", "#d9252c", leafy=True, blush="#f4bd45")


def tomato():
    star = [(tube((0, 0, 9.1), (3 * np.cos(a), 3 * np.sin(a), 9.5), 0.5, 0.15), flat("#3f8a35"), 0.2) for a in np.arange(5) * 2 * np.pi / 5 + 0.3]
    return round_fruit("#cf2418", "#ee4630", 6.2, 1.2, 0.93, ribs=5, stalk=False, gloss=1) + star + [(tube((0, 0, 8), (0.3, -0.2, 10.8), 0.45, 0.4), flat("#4c9a3c"), 0.2)]


def orange():
    skin = ell((0, 0, 6.2), (6.3, 6.3, 6.1))
    field = lambda p: skin(p) + (A.noise3(p, 2.2, 4) - 0.5) * 0.16
    return [(field, lambda p: ramp("#ee7a12", "#ff9e2a", p[:, 2] / 12), 0.55), (ell((0, 0, 12.2), (0.8, 0.8, 0.35)), flat("#5f8a35"), 0.1), leaf((0.4, 0, 12.1), 2.3, 0.3)]


def pear():
    body = smooth_union([ell((0, 0, 5.2), (5.6, 5.6, 5.2)), ell((0.4, 0, 11), (2.9, 2.9, 3.6))], 3.2)
    def paint(p):
        out = ramp("#9fb52f", "#d3d850", p[:, 2] / 13)
        m = np.clip(0.5 * np.sin(np.arctan2(p[:, 1], p[:, 0]) + 0.6), 0, 1)[:, None] * 0.55
        return out * (1 - m) + colour("#e08a3c") * m
    return [(body, paint, 0.55), (tube((0.5, 0, 13.5), (1.6, -0.6, 17), 0.38, 0.5), flat("#6b4526"), 0.1), leaf((1, -0.3, 15), 2.2, 0.2)]


def lemon():
    body = smooth_union([ell((0, 0, 4.6), (6.4, 4.7, 4.6)), tube((-7.6, 0, 4.6), (7.6, 0, 4.6), 0.9, 0.9)], 1.8)
    return [(lambda p: body(p) + (A.noise3(p, 2.4, 2) - 0.5) * 0.12, lambda p: ramp("#eec21c", "#ffe24a", p[:, 2] / 9), 0.6)]


def carrot():
    a, b = np.array([6.6, 0, 3.0]), np.array([-8.2, 0, 0.9])
    way = (b - a) / np.linalg.norm(b - a)
    ring = lambda p: np.clip(np.sin((p @ way) * 2.5 + np.sin(np.arctan2(p[:, 1], p[:, 2] - 2) * 2)) - 0.6, 0, 1)
    body = tube(a, b, 2.9, 0.35)
    parts = [(lambda p: (body(p) + 0.16 * ring(p)) * 0.85, lambda p: ramp("#f0701c", "#c9540f", ring(p) * 1.6), 0.45)]
    for y, z in ((-3, 3.2), (-1.4, 6.0), (0.4, 7.4), (2.2, 5.4), (3.2, 3.0)):
        tufts = [ell((8.2 + i * 1.05, y * (0.25 + 0.2 * i) + side * 0.6, 3.2 + (z - 3.2) * (0.25 + 0.2 * i)), (0.95, 0.75, 0.6)) for i in range(4) for side in (-1, 1)]
        stem = tube((7.8, 0, 3.2), (12.4, y, z), 0.45, 0.22)
        parts.append((lambda p, tufts=tufts, stem=stem: np.minimum.reduce([stem(p), *(t(p) for t in tufts)]), lambda p: ramp("#2f7d32", "#86c95a", (p[:, 2] - 1) / 6), 0.15))
    return put(parts, 1, 180)


def milk():
    def art(p):
        u, z = np.where(np.abs(p[:, 1]) > np.abs(p[:, 0]), p[:, 0], p[:, 1]), p[:, 2]
        wave = 4.4 + 0.55 * np.sin(u * 1.5)
        out = np.tile(colour("#fbfaf5"), (len(p), 1))
        out[z < wave + 0.45] = colour("#8fc0f5")
        out[z < wave] = colour("#2f6fd0")
        drop = np.where(z > 7.4, np.abs(u) + np.maximum(z - 7.4, 0) * 0.62, np.hypot(u, z - 7.4))
        out[(drop < 1.15) & (z < 9.4)] = colour("#2f6fd0")
        return out
    roof = lambda p: np.maximum(rounded((-2.9, -2.9, 9.5), (2.9, 2.9, 13), 0.1)(p), (np.abs(p[:, 1]) + (p[:, 2] - 10.6) * 1.05 - 2.9) * 0.69)
    def lid(p):
        q = p - np.array([0, 1.8, 11.8])
        along = q @ np.array([0, 0.69, 0.72])
        return np.maximum(np.linalg.norm(q - along[:, None] * np.array([0, 0.69, 0.72]), axis=1) - 0.95, np.abs(along) - 0.6)
    return put([(rounded((-2.9, -2.9, 0), (2.9, 2.9, 10.6), 0.3), art, 0.35), (roof, flat("#f3f1ea"), 0.3), (rounded((-2.9, -0.26, 12.6), (2.9, 0.26, 14.2), 0.12), flat("#2f6fd0"), 0.3), (lid, flat("#e23b32"), 0.6)], 1.1)


def bread():
    cuts = (-3, -0.9, 1.2, 3.3)
    away = lambda p, x: np.hypot(p[:, 0] - x - p[:, 1] * 0.45, p[:, 2] - (5.75 - 0.075 * x * x - 0.1 * p[:, 1] ** 2))
    loaf = smooth_union([ell((0, 0, 2.5), (6.2, 3.2, 3.1)), rounded((-4.6, -2.5, 0.2), (4.6, 2.5, 3), 1.2)], 1.2)
    def field(p):
        d = np.maximum(loaf(p), -p[:, 2])
        for x in cuts:
            d = np.maximum(d, 0.55 - away(p, x))
        return d * 0.7
    def paint(p):
        pale = np.max([np.clip((1.05 - away(p, x)) * 2.4, 0, 1) for x in cuts], axis=0)[:, None]
        return ramp("#d8924a", "#a55f28", p[:, 2] / 5) * (1 - pale) + colour("#f6dba6") * pale
    return put([(field, paint, 0.2)], 1.45, 90)


def banana():
    parts = []
    for i, y in enumerate((-2.6, 0, 2.6)):
        at = [np.array((9 * np.sin(a), y * (1 - 0.35 * abs(np.sin(a))), 10.4 - 8 * np.cos(a))) for a in np.linspace(-1.15, 1.15, 8)]
        r = [0.8, 1.7, 2.05, 2.15, 2.15, 2.05, 1.6, 0.6]
        field = smooth_union([tube(at[k], at[k + 1], r[k], r[k + 1]) for k in range(7)], 0.4)
        def paint(p):
            end = np.clip((np.abs(p[:, 0]) - 7.2) / 1.2, 0, 1)
            return ramp("#f0c028", "#ffdf52", (p[:, 2] - 1) / 5) * (1 - end[:, None] * 0.55) + colour("#7a7a2a") * end[:, None] * 0.55
        parts += [(field, paint, 0.35), (ell(at[-1] + (0.2, 0, 0.4), (0.6, 0.6, 0.6)), flat("#4a3a22"), 0.1)]
    return parts + [(tube((-8.3, -1.6, 7.6), (-8.9, 1.6, 8.6), 1.2, 1.1), flat("#8a7a30"), 0.1)]


def disc(at, r, low, high, soft=0.3):
    """A round, upright tin."""
    x, y = at
    def field(p):
        q = np.stack([np.hypot(p[:, 0] - x, p[:, 1] - y) - r + soft, np.abs(p[:, 2] - (low + high) / 2) - (high - low) / 2 + soft], axis=1)
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(axis=1), 0) - soft
    return field


def dish(wide=8.2):
    r = lambda p: np.hypot(p[:, 0], p[:, 1])
    field = lambda p: np.maximum(ell((0, 0, 0.9), (wide, wide, 0.95))(p), 1.1 - np.hypot(np.maximum(r(p) - wide * 0.66, 0) * 0.5, p[:, 2] - 2.0)) * 0.8
    return field, lambda p: np.where((np.abs(r(p) - wide * 0.86) < 0.28)[:, None], colour("#7fa3cf"), colour("#fdfcf8")), 0.6


def cabbage():
    middle = np.array([0, 0, 6.4])
    def veined(low, high, way):
        side = np.cross(way, (0, 0, 1.0)); side /= np.linalg.norm(side)
        up = np.cross(side, way)
        def paint(p):
            q = p - middle
            a, b = q @ side, q @ up + 5
            rib = np.clip(1 - np.abs(a) / 0.42, 0, 1)
            twig = np.clip(1 - np.abs(((np.abs(a) * 0.9 - b * 1.0 + 40) % 2.6) - 1.3) / 0.3, 0, 1) * 0.6
            m = np.maximum(rib, twig)[:, None]
            return ramp(low, high, np.linalg.norm(q, axis=1) / 3 - 1.7 + p[:, 2] * 0.03) * (1 - m) + colour("#e9f3c4") * m
        return paint
    def shell(way, reach, r, off):
        c = middle + way * off
        def field(p):
            q = p - c
            far = np.linalg.norm(q, axis=1)
            a = np.arctan2(q @ np.cross(way, (0.3, 0.2, 1.0)), q @ np.array((0.3, 0.2, 1.0)))
            return np.maximum(np.abs(far - r) - 0.22, (reach + 0.05 * np.sin(a * 9)) * far - q @ way) * 0.7
        return field
    parts = [(ell(middle, (6.1, 6.1, 5.9)), veined("#a9d46c", "#d5ea9c", np.array((0.58, 0.58, 0.58))), 0.25)]
    for x, y, z, reach, r, off, low, high in ((0.9, 0.1, 0.25, 0.55, 6.9, 0.2, "#6fb04a", "#a4d06a"), (0.0, 0.95, 0.2, 0.55, 6.9, 0.2, "#76b64e", "#acd672"), (-0.6, -0.4, 0.75, 0.5, 6.5, 0, "#86c258", "#bfe082"),
                                              (0.75, 0.75, -0.35, 0.6, 7.6, 0.2, "#559a3c", "#8cc258"), (0.7, -0.75, -0.1, 0.6, 7.6, 0.3, "#5aa040", "#90c65c"), (-0.75, 0.7, -0.1, 0.6, 7.6, 0.3, "#5aa040", "#90c65c")):
        way = np.array((x, y, z)); way = way / np.linalg.norm(way)
        parts.append((shell(way, reach, r, off), veined(low, high, way), 0.2))
    return parts


def coffee():
    cup = lambda p: np.maximum(disc((0, 0), 4.9, 1.2, 10.4, 0.7)(p), 4.3 - np.hypot(p[:, 0], p[:, 1]) - np.maximum(9.2 - p[:, 2], 0) * 9)
    way = np.array((1, -1, 0)) / np.sqrt(2)
    def handle(p):
        q = p - way * 5 - np.array((0, 0, 5.9))
        a, off = q @ way, q @ np.array((1, 1, 0)) / np.sqrt(2)
        return np.hypot(np.hypot(a, q[:, 2]) - 2.5, off) - 0.72
    def china(p):
        out = np.tile(colour("#fbf9f3"), (len(p), 1))
        out[np.abs(p[:, 2] - 4.2) < 0.9] = colour("#2f6fd0")
        out[np.abs(p[:, 2] - 4.2) < 0.32] = colour("#f2c14e")
        return out
    def brew(p):
        r = np.hypot(p[:, 0], p[:, 1])
        return ramp("#4a2a14", "#b07a45", (r - 3.1) * 0.9 + 0.35 * np.sin(np.arctan2(p[:, 1], p[:, 0]) * 3 + r * 2) - 0.1)
    return [dish(7.6), (cup, china, 0.7), (handle, flat("#fbf9f3"), 0.7), (disc((0, 0), 4.4, 8.6, 9.3, 0.1), brew, 0.5)]


def jam():
    def glass(p):
        a, z = np.arctan2(p[:, 1], p[:, 0]) - np.pi / 4, p[:, 2]
        out = ramp("#8f0f22", "#d3223a", z / 9)
        seeds = A.noise3(p, 2.6, 5) > 0.7
        out[seeds] = colour("#e8566a")
        label = (np.abs(a) < 1.0) & (np.abs(z - 4.9) < 2.7)
        out[label] = colour("#fdf6e2")
        out[label & ((np.abs(np.abs(a) - 0.92) < 0.04) | (np.abs(np.abs(z - 4.9) - 2.4) < 0.14))] = colour("#cf9a3a")
        u, w = a * 4.7, z - 4.7
        berry = (np.hypot(u / (1.45 - np.clip(-w, 0, 2) * 0.42), w / 1.6) < 1) & label
        out[berry] = colour("#dd2438")
        out[label & (np.abs(u) < 1.2) & (np.abs(w - 1.55) < 0.42)] = colour("#3f9a3c")
        return out
    def cloth(p):
        out = np.tile(colour("#fbf6ea"), (len(p), 1))
        one, two = ((p[:, 0] + 40) % 1.9) < 0.95, ((p[:, 1] + 40) % 1.9) < 0.95
        out[one ^ two] = colour("#ee9a9a")
        out[one & two] = colour("#d62f36")
        return out
    lid = lambda p: np.minimum(disc((0, 0), 4.5, 9.9, 11.9, 0.5)(p), disc((0, 0), 5.0 + 0.22 * np.sin(np.arctan2(p[:, 1], p[:, 0]) * 14), 9.3, 10.2, 0.2)(p)) * 0.85
    return [(disc((0, 0), 4.8, 0, 10, 1.1), glass, 1), (lid, cloth, 0.1), (disc((0, 0), 4.72, 10.2, 10.6, 0.1), flat("#cf9a3a"), 0.4)]


def cucumber():
    a = lambda p: np.arctan2(p[:, 1], p[:, 2] - 3)
    whole = tube((-9.6, 0, 3), (4.4, 0, 3), 2.5, 2.9)
    body = lambda p: np.maximum(whole(p) + 0.12 * np.cos(a(p) * 9) + (A.noise3(p, 1.7, 3) - 0.5) * 0.3, p[:, 0] - 4.2) * 0.85
    def flesh(p, y, z, r):
        d, t = np.hypot(p[:, 1] - y, p[:, 2] - z) / r, np.arctan2(p[:, 1] - y, p[:, 2] - z)
        out = ramp("#e8f3b8", "#cfe694", (d - 0.3) * 1.6)
        out[d > 0.9] = colour("#3c8a34")
        out[(np.abs(d - 0.45) < 0.13) & (np.abs(((t * 9 / np.pi + 40) % 2) - 1) < 0.42)] = colour("#f8f7d8")
        return out
    def skin(p):
        k = 0.5 + 0.5 * np.cos(a(p) * 9 + 0.6)
        out = ramp("#1f6b2c", "#58a840", k * 0.75 + (p[:, 0] + 9) * 0.012)
        cut = p[:, 0] > 4.05
        out[cut] = flesh(p[cut], 0, 3, 2.8)
        return out
    parts = [(body, skin, 0.5)]
    for x, z, lean in ((6.9, 2.9, 0.35), (9.4, 2.6, 0.75)):
        way = np.array((np.cos(lean), 0, np.sin(lean)))
        field = lambda p, x=x, z=z, way=way: np.maximum(np.linalg.norm((p - (x, 0, z)) - ((p - (x, 0, z)) @ way)[:, None] * way, axis=1) - 2.8, np.abs((p - (x, 0, z)) @ way) - 0.42)
        def paint(p, x=x, z=z, way=way):
            q = p - (x, 0, z)
            up = np.cross(way, (0, 1.0, 0))
            return flesh(np.stack([q[:, 0], q[:, 1], -(q @ up)], axis=1), 0, 0, 2.8)
        parts.append((field, paint, 0.35))
    return parts


def strawberry():
    def one():
        body = smooth_union([ell((0, 0, 7.6), (4.9, 4.9, 3.5)), ell((0, 0, 4.4), (3.3, 3.3, 3.4)), ell((0, 0, 1.7), (1.5, 1.5, 1.5))], 2)
        turn = np.pi * (3 - np.sqrt(5))
        def seeds(p):
            z = np.clip(p[:, 2], 0.3, 10.8)
            row = np.round(z / 1.35)
            a = np.arctan2(p[:, 1], p[:, 0]) + row * turn
            r = np.hypot(p[:, 0], p[:, 1])
            count = np.maximum(np.round(r * 2 * np.pi / 1.9), 3)
            step = 2 * np.pi / count
            off = ((a + 20 * np.pi) % step - step / 2) * r
            return np.hypot(off / 0.2, (z - row * 1.35) / 0.32)
        def paint(p):
            out = ramp("#c4101f", "#ee3038", p[:, 2] / 9 + 0.1)
            d = seeds(p)
            out[d < 1.7] *= 0.82
            out[d < 1] = colour("#ffd76a")
            return out
        parts = [(body, paint, 0.7)]
        for i in range(7):
            a = i * 2 * np.pi / 7 + 0.3
            way = np.array((np.cos(a), np.sin(a), 0))
            def field(p, way=way):
                q = p - np.array((0, 0, 10.7)) - way * 2.1
                along, off = q @ way, q @ np.array((-way[1], way[0], 0))
                return np.maximum(np.hypot(along / 2.5, off / 1.05) - 1, (np.abs(q[:, 2] + 0.12 * (along + 1.2) ** 2 - 0.2) - 0.22)) * 0.7
            parts.append((field, lambda p: ramp("#2f8a34", "#7cc552", np.hypot(p[:, 0], p[:, 1]) / 4.5), 0.2))
        parts.append((tube((0, 0, 10.6), (0.8, -0.6, 13), 0.5, 0.45), flat("#5aa03c"), 0.1))
        return parts
    return put(one(), 1, 0, (-1.4, -1.4, 0)) + put(one(), 0.66, 50, (7.2, 0.6, 0))


def steak():
    a = lambda p: np.arctan2(p[:, 1], p[:, 0])
    out_to = lambda p: 6.3 * (1 + 0.1 * np.sin(2 * a(p) + 0.5) + 0.07 * np.cos(3 * a(p) + 1))
    slab = lambda p: (np.linalg.norm(np.maximum(np.stack([np.hypot(p[:, 0], p[:, 1]) - out_to(p) + 0.7, np.abs(p[:, 2] - 2.4) - 0.5], axis=1), 0), axis=1) - 0.7) * 0.8
    def paint(p):
        d = np.hypot(p[:, 0], p[:, 1]) / out_to(p)
        out = ramp("#b3262b", "#d9484a", A.noise3(p, 0.7, 2))
        streak = np.clip((A.noise3(p, np.array([0.55, 1.9, 1]), 3) - 0.6) * 9, 0, 1)[:, None] * 0.75
        out = out * (1 - streak) + colour("#f6cfc4") * streak
        fat = (d > 0.86 + 0.03 * np.sin(a(p) * 11)) & (np.sin(a(p) - 2.6) > -0.35)  # along one side only
        out[fat] = colour("#fbeed6")
        return out
    sprig = [(tube((-3, 3.2, 3.4), (2.6, 4.6, 3.6), 0.18, 0.15), flat("#4f8a3a"), 0)] + [(ell((-2.4 + i * 1.1, 3.4 + i * 0.27 + s * 0.6, 3.6), (0.75, 0.42, 0.25)), flat("#5fa644"), 0.1) for i in range(5) for s in (-1, 1)]
    return [dish(), (slab, paint, 0.45)] + sprig


def reindeermeat():
    """Thin dark shavings in a heap, as for a pan."""
    rng = np.random.default_rng(4)
    parts = [dish()]
    for i in range(15):
        a, r = i * 2.4, 4.6 * np.sqrt((i + 0.5) / 15) * (1 if i < 11 else 0.5)
        turn, bend = rng.uniform(0, 180), rng.uniform(0.05, 0.13)
        thin = lambda p, bend=bend: np.maximum(np.hypot(p[:, 0] / 2.7, p[:, 1] / 1.35) - 1, np.abs(p[:, 2] - bend * p[:, 0] ** 2) - 0.36) * 0.75
        def paint(p, i=i):
            return ramp("#6b1c1e", "#a5383a", A.noise3(p, 0.9, i) + 0.12 * np.sin(p[:, 0] * 3))
        parts += put([(thin, paint, 0.4)], 1, turn, (r * np.cos(a), r * np.sin(a), 1.7 + (i >= 6) * 0.8 + (i >= 11) * 1.0))
    return parts


def guolli():
    body = smooth_union([ell((0.5, 0, 4.2), (7.4, 2.5, 3.5)), ell((5, 0, 4), (3.6, 1.9, 2.4)), tube((-5, 0, 4.2), (-8.4, 0, 4.3), 1.9, 0.9)], 1.2)
    def paint(p):
        x, z = p[:, 0], p[:, 2]
        out = ramp("#eef4f6", "#4d7896", (z - 2.6 + 0.25 * np.sin(x)) / 3.6)
        scale = np.abs(np.hypot(((x + (np.floor(z / 0.9) % 2) * 0.55 + 40) % 1.1) - 0.55, (z % 0.9) - 0.2) - 0.5) < 0.1
        out[scale & (x < 3.6)] *= 0.86
        spots = (A.noise3(p, 1.5, 3) > 0.7) & (z > 4.8) & (x < 3.4)
        out[spots] = colour("#33536a")
        gill = np.abs(np.hypot(x - 6.6, z - 4) - 2.9) < 0.18
        out[gill & (x < 5)] = colour("#4a6a80")
        out[(np.abs(z - 3.1) < 0.12) & (x > 6.9)] = colour("#3d5a6e")
        return out
    fin = lambda corners, y=0.35: (lambda p: np.maximum(np.max([((p[:, 0] - a[0]) * (b[1] - a[1]) - (p[:, 2] - a[1]) * (b[0] - a[0])) / np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(corners, corners[1:] + corners[:1])], axis=0), np.abs(p[:, 1]) - y) * 0.9)
    ribs = lambda p: ramp("#4d7896", "#86aac0", 0.5 + 0.5 * np.sin(p[:, 0] * 2 + p[:, 2] * 3))
    fins = [[(-8, 5.2), (-8, 3.4), (-12, 0.2), (-10.7, 4.3), (-12, 8.6)], [(-3, 7), (2.6, 7), (1.2, 9.2), (-1.8, 9.4)]]
    parts = [(body, paint, 0.8)]
    for corners in fins[1:]:
        parts.append((fin(corners[::-1]), ribs, 0.3))
    top, low = [(-7.6, 4.6), (-7.9, 3.6), (-10.6, 4.1), (-12, 8.4)], [(-7.6, 4.7), (-7.9, 3.8), (-12, 0.2), (-10.6, 4.4)]
    parts += [(tube((-7.6, 0, 4.5), (-11.4, 0, 7.4), 0.9, 0.5), ribs, 0.3), (tube((-7.6, 0, 4), (-11.4, 0, 1.1), 0.9, 0.5), ribs, 0.3)]
    parts += [(ell((1.6, 2.6, 2.9), (1.6, 0.35, 0.8)), ribs, 0.3), (ell((6.4, 1.6, 4.9), (0.85, 0.5, 0.85)), flat("#fdf8e6"), 0.5), (ell((6.6, 2.0, 4.95), (0.48, 0.25, 0.48)), flat("#1c1c26"), 1)]
    return parts


# --------------------------------------------------------------------- the small things: tills, baskets, trolleys
def register(p_turn=False):
    """A till as in a shop today: a tilted screen on a foot, keys, a slip of paper coming out, and a card reader."""
    dark, pale = "#30363f", "#f1efe8"
    def keys(p):
        out = np.tile(colour("#3b424c"), (len(p), 1))
        a, b = (p[:, 0] + 40.2) % 1.25, (p[:, 1] + 40.2) % 1.1
        key = (a < 0.92) & (b < 0.8) & (p[:, 2] > 3)
        out[key] = colour("#e9ebee")
        out[key & (p[:, 0] > 2)] = colour("#3fae6a")
        out[key & (p[:, 0] < -2.2)] = colour("#e0574a")
        return out
    way = np.array((0, 0.94, 0.34))
    up = np.array((0, -0.34, 0.94))
    def plate(at, wide, high, thick):
        def field(p):
            q = p - np.array(at)
            q = np.abs(np.stack([q[:, 0], q @ up, q @ way], axis=1)) - (wide - 0.35, high - 0.35, thick - 0.25)
            return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(axis=1), 0) - 0.3
        return field
    def screen(p):
        q = p - np.array((0, -0.9, 9))
        x, z = q[:, 0], q @ up
        out = np.tile(colour(dark), (len(p), 1))
        on = (np.abs(x) < 3.3) & (np.abs(z) < 2.1) & (q @ way > 0.2)
        out[on] = colour("#dff1fb")
        out[on & (z > 1.1)] = colour("#2f6fd0")
        out[on & (np.abs(((z + 9.9) % 0.8) - 0.4) < 0.14) & (z < 0.9) & (z > -1.1) & (x < 1.2) & (x > -2.8)] = colour("#7d97ad")
        out[on & (np.abs(x - 2.2) < 0.7) & (np.abs(z + 0.5) < 1)] = colour("#3fae6a")
        return out
    def slip(p):
        out = np.tile(colour("#ffffff"), (len(p), 1))
        out[np.abs(((p[:, 2] + 9) % 0.8) - 0.4) < 0.12] = colour("#b9c0c6")
        return out
    def reader(p):
        out = np.tile(colour(dark), (len(p), 1))
        top = p[:, 2] > 1.5
        out[top & (np.abs(p[:, 0] - 6.6) < 1.2) & (p[:, 1] < -0.2) & (p[:, 1] > -1.8)] = colour("#a9e6c4")
        dots = top & (p[:, 1] > 0.1) & (np.hypot(((p[:, 0] - 6.6 + 40.5) % 1) - 0.5, ((p[:, 1] + 40) % 0.8) - 0.4) < 0.28) & (np.abs(p[:, 0] - 6.6) < 1.5)
        out[dots] = colour("#e9ebee")
        return out
    return [(rounded((-4.2, -3, 0), (4.2, 3, 2.8), 0.7), flat(pale), 0.3), (rounded((-3.6, 0, 2.6), (3.6, 2.7, 3.25), 0.2), keys, 0.2),
            (tube((0, -1.7, 2.6), (0, -1.5, 7), 0.75, 0.6), flat("#8b949d"), 0.6), (plate((0, -0.9, 9), 3.8, 2.6, 0.45), screen, 0.7),
            (rounded((2.2, -2.7, 2.6), (3.9, -2.45, 6.2), 0.08), slip, 0), (rounded((4.9, -2.3, 0), (8.3, 2.3, 1.7), 0.5), reader, 0.4)]


def belt(length_to=8):
    def paint(p):
        out = ramp("#23262d", "#3a3f49", np.abs(((p[:, 0] + 40) % 2) - 1))
        out[np.abs(p[:, 1]) > 4.3] = colour("#cfd6dc")
        return out
    return [(rounded((-8, -5, -0.2), (length_to, 5, 0.6), 0.12), paint, 0.35)]


def trolley(boxes):
    steel, rail = flat("#aeb7c0"), flat("#2f6fc2")
    parts = [(lambda p, x=x, y=y: np.maximum(np.hypot(p[:, 0] - x, p[:, 2] - 1.1) - 1.1, np.abs(p[:, 1] - y) - 0.45), lambda p, x=x: ramp("#c9d0d6", "#26282f", (np.hypot(p[:, 0] - x, p[:, 2] - 1.1) - 0.45) * 9), 0.3) for x in (-5, 5) for y in (-3.6, 3.6)]
    parts.append((rounded((-6.7, -4.6, 2), (6.7, 4.6, 3.1), 0.45), lambda p: np.where((np.abs(p[:, 2] - 2.55) < 0.32)[:, None], colour("#2f6fc2"), colour("#c5ccd3")), 0.5))
    def carton(low, high, tone, mark):
        middle = (np.array(low) + high) / 2
        def paint(p):
            out = colour(tone) * (0.94 + 0.12 * A.noise3(p, 0.6, 5)[:, None])
            q = p - middle
            out[np.abs(q[:, 1]) < 0.62] = colour("#ecd9ae")
            side = np.abs(q[:, 0]) > (high[0] - low[0]) / 2 - 0.12
            card = np.where(side, np.abs(q[:, 1] - 1.9) < 1.1, np.abs(q[:, 0] - 0.9) < 1.1) & (np.abs(q[:, 2] - 0.2) < 0.85) & (p[:, 2] < high[2] - 0.3)
            out[card] = colour("#fbf9f2")
            out[card & (np.abs(q[:, 2] - 0.4) < 0.25)] = colour(mark)
            return out
        return rounded(low, high, 0.35), paint, 0.05
    parts += [carton((-5.7, -3.9, 3.1), (0, 3.9, 8.6), "#cfa673", "#d1433a"), carton((0.4, -3.3, 3.1), (5.6, 3.3, 7.2), "#dcb888", "#2f6fc2"), carton((-3.6, -3, 8.6), (3, 3, 11.7), "#c49a66", "#3a9a48")][:boxes]
    bar = np.array(((6.4, -4.2, 3), (7.6, -4.2, 13), (7.6, 4.2, 13), (6.4, 4.2, 3)), float)
    parts += [(smooth_union([tube(bar[i], bar[i + 1], 0.42, 0.42) for i in range(3)], 0.5), rail, 0.6), (tube((7.6, -2.6, 13), (7.6, 2.6, 13), 0.62, 0.62), flat("#26282f"), 0.2), (tube((7.0, -4.2, 8), (7.0, 4.2, 8), 0.3, 0.3), rail, 0.5)]
    return parts


def pot(wide, high):
    """A clay pot with a rim and dark earth in it."""
    clay = lambda p: ramp("#b4562e", "#e08a55", p[:, 2] / high)
    body = tube((0, 0, 1), (0, 0, high - 1), wide * 0.68, wide * 0.92)
    return [(lambda p: np.maximum(body(p), np.maximum(-p[:, 2], p[:, 2] - high)), clay, 0.15), (disc((0, 0), wide * 1.1, high - 1.5, high, 0.35), clay, 0.15), (disc((0, 0), wide * 0.9, high - 0.6, high + 0.2, 0.1), flat("#4a3020"), 0)]


def blade(root, way, long, wide, droop, low, high):
    """A leaf that bows over: a thin sheet along a curve, with a pale rib."""
    way = np.array((np.cos(way), np.sin(way), 0)); side = np.array((-way[1], way[0], 0))
    def place(p):
        q = p - np.array(root)
        return q @ way, q @ side, q[:, 2]
    def field(p):
        a, b, z = place(p)
        t = np.clip(a / long, 0, 1)
        half = wide * np.sin(np.pi * np.clip(t * 0.94 + 0.05, 0, 1)) ** 0.8
        bow = 4 * droop[0] * t - droop[1] * t * t + 0.12 * np.abs(b)
        return np.maximum(np.hypot(np.maximum(np.abs(b) - half, 0), np.maximum(np.maximum(-a, a - long), 0)), np.abs(z - bow) - 0.2) * 0.45
    def paint(p):
        a, b, _ = place(p)
        rib = np.clip(1 - np.minimum(np.abs(b), np.abs(((np.abs(b) - a + 40) % 2.4) - 1.2) + 0.12) / 0.24, 0, 1)[:, None] * 0.6
        return ramp(low, high, a / long) * (1 - rib) + colour("#d3ecab") * rib
    return field, paint, 0.35


def lesson_plant():
    """A big leafy plant in a pot."""
    parts = pot(5, 8.5)
    for i in range(13):
        ring = i // 5
        parts.append(blade((0, 0, 8 + ring * 3.2), i * 2.4 + 0.4, (12, 10.5, 8)[ring], (2.5, 2.3, 1.9)[ring], ((1.9, 6), (2.4, 5), (2.8, 3.5))[ring], ("#2c7236", "#38843e", "#4a9a48")[ring], ("#57a650", "#74bd5c", "#97d470")[ring]))
    return parts + [(tube((0, 0, 8), (0, 0, 15.5), 0.7, 0.5), flat("#5a8a3e"), 0.1)]


def flower():
    """A pink flower in a pot."""
    head = np.array((0.4, 0.4, 14.5))
    way = np.array((1, 1, 1.3)) / np.linalg.norm((1, 1, 1.3))
    across = np.cross(way, (0, 0, 1.0)); across /= np.linalg.norm(across)
    up = np.cross(across, way)
    parts = pot(3.6, 6.5) + [(tube((0, 0, 6), head - way * 0.6, 0.45, 0.4), flat("#4f9a3e"), 0.1)]
    parts += [blade((0, 0, 6.6), a, 5.4, 1.4, (1.3, 3), "#3a8a3c", "#7cc558") for a in (0.2, 2.2, 4.4, 5.6)]
    for i in range(7):
        a = i * 2 * np.pi / 7
        out = across * np.cos(a) + up * np.sin(a)
        aside = np.cross(way, out)
        def field(p, out=out, aside=aside):
            q = p - head - out * 2.3
            return (np.linalg.norm(np.stack([(q @ out) / 2.0, (q @ aside) / 1.25, (q @ way - 0.1 * (q @ out)) / 0.42], axis=1), axis=1) - 1) * 0.42
        parts.append((field, lambda p: ramp("#d63d7e", "#ff9cc4", (np.linalg.norm(p - head, axis=1) - 0.8) / 3.4), 0.25))
    return parts + [(ell(head + way * 0.35, (1.35, 1.35, 1.35)), lambda p: ramp("#e89a1c", "#ffd84a", A.noise3(p, 4, 2)), 0.1)]


def upright(parts):
    """The same, turned to go along y instead of x."""
    swap = lambda p: p[:, [1, 0, 2]]
    return [(lambda p, f=f: f(swap(p)), lambda p, c=c: c(swap(p)), g) for f, c, g in parts]


def things():
    """Every small thing the store uses, with how shiny it is."""
    made = {name: (lambda name=name: [(f, c, 0.3) for f, c in A.SHOP_THINGS[name]()]) for name in A.SHOP_THINGS if not name.startswith(("store_door", "staff_door"))}
    made |= {name: (lambda name=name: [(f, c, 0.5) for f, c in A.SHOP_THINGS[name]()]) for name in ("store_door", "staff_door")}
    made |= {"till_register": register, "till_belt": belt, "till_belt_end": lambda: belt(-1), "till_register_up": lambda: upright(register()), "till_belt_up": lambda: upright(belt()), "till_belt_end_up": lambda: upright(belt(-1))}
    made |= {"lesson_plant": lesson_plant, "flower": flower}
    made |= {f"stock_trolley-{n}": (lambda n=n: trolley(n)) for n in range(4)}
    return made


BETTER = {make.__name__: make for make in (apple, tomato, orange, pear, lemon, carrot, milk, bread, banana, cabbage, coffee, jam, cucumber, strawberry, steak, reindeermeat, guolli)}
SHINY = {"juice": 0.5, "jam": 0.9, "soda": 0.8, "grapes": 0.8, "strawberry": 0.6, "chocolate": 0.4, "candy": 0.8, "coffee": 0.4, "cloudberry": 0.6, "lingonberry": 0.9, "egg": 0.25, "onion": 0.5, "cucumber": 0.4, "guolli": 0.6}


# ------------------------------------------------------------------ in soft light
def turned(parts, a):
    """As render() in tools/make_animals.py turns a model."""
    fx, fy = np.sin(a), np.cos(a)
    back = lambda p: np.stack([p[:, 0] * fy - p[:, 1] * fx, p[:, 1] * fy + p[:, 0] * fx, p[:, 2]], axis=1)
    return [(lambda p, f=f: f(back(p)), lambda p, c=c: c(back(p)), g) for f, c, g in parts]


def soft_thing(spec):
    name, way, ways = spec
    if name == "meat_grinder":
        return soft_picture(name, [(f, c, 0.5) for f, c in A.meat_grinder(way)])
    parts = things()[name]()
    return soft_picture(name, turned(parts, way / ways * 2 * np.pi) if ways > 1 else parts)


def soft_picture(name, parts=None):
    """The whole cell a model is drawn in, FINE pixels to one of the world's, see-through round it."""
    parts = parts or (BETTER[name]() if name in BETTER else [(field, paint, SHINY.get(name, 0.15)) for field, paint in A.FOOD_MODELS[name](0)])
    boxes = A.boxes_of([part[:2] for part in parts])
    scale = FINE * SMOOTH
    low, high = np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)
    corners = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
    u0, u1 = np.floor((corners[:, 0] - corners[:, 1]).min()), np.ceil((corners[:, 0] - corners[:, 1]).max())
    slope = (corners[:, 0] + corners[:, 1]) / 2 - corners[:, 2]
    v0, v1 = np.floor(slope.min()), np.ceil(slope.max())
    u0, u1, v0, v1 = max(u0, -A.ANCHOR[0]), min(u1, A.CELL_W - A.ANCHOR[0]), max(v0, -A.ANCHOR[1]), min(v1, A.CELL_H - A.ANCHOR[1])
    w, h = int((u1 - u0) * scale), int((v1 - v0) * scale)
    uu, vv = np.meshgrid((np.arange(w) + 0.5) / scale + u0, (np.arange(h) + 0.5) / scale + v0)
    base = np.stack([vv.ravel() + uu.ravel() / 2, vv.ravel() - uu.ravel() / 2, np.zeros(uu.size)], axis=1)
    def fields(p):
        # Outside the box a part fits in, how far off that is will do: it's never more than the way to the part itself.
        out = np.empty((len(parts), len(p)))
        for i, ((field, *_), (least, most)) in enumerate(zip(parts, boxes)):
            out[i] = np.linalg.norm(np.maximum(np.maximum(least - p, p - most), 0), axis=1)
            near = out[i] < 0.5
            if near.any():
                out[i, near] = field(p[near])
        return out
    def nearest(p):  # exactly, asking only the parts that may be nearer than those asked before
        d = np.full(len(p), np.inf)
        for (field, *_), (least, most) in zip(parts, boxes):
            near = np.linalg.norm(np.maximum(np.maximum(least - p, p - most), 0), axis=1) < d
            if near.any():
                d[near] = np.minimum(d[near], field(p[near]))
        return d
    t, hit, live = np.full(len(base), 50.0), np.zeros(len(base), bool), np.arange(len(base))
    for _ in range(90):
        if not len(live):
            break
        d = fields(base[live] + t[live, None]).min(axis=0)
        there = d < 0.015
        hit[live[there]] = True
        t[live] -= np.maximum(d, 0.015) / np.sqrt(3) * 0.85
        live = live[~there & (t[live] > -12)]
    at = np.nonzero(hit)[0]
    p = base[at] + t[at, None]
    e = 0.07
    n = np.stack([nearest(p + np.eye(3)[i] * e) - nearest(p - np.eye(3)[i] * e) for i in range(3)], axis=1)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    which = fields(p).argmin(axis=0)
    rgb, gloss = np.zeros((len(p), 3)), np.zeros(len(p))
    for i, (_, paint, shiny) in enumerate(parts):
        mine = which == i
        if mine.any():
            rgb[mine], gloss[mine] = paint(p[mine]), shiny
    open_ = np.ones(len(p))  # to the sky: darker where things meet
    for reach, much in ((0.6, 0.4), (1.6, 0.3), (3.5, 0.2)):
        open_ -= much * np.clip(1 - nearest(p + n * reach) / reach, 0, 1)
    light = A.LIGHT / np.linalg.norm(A.LIGHT)
    lit, out_of = np.clip((n @ light + 0.3) / 1.3, 0, 1), np.ones(len(p))
    far = np.full(len(p), 0.5)
    for _ in range(14):
        d = nearest(p + n * 0.12 + light * far[:, None])
        out_of = np.minimum(out_of, np.clip(6 * d / far, 0, 1))
        far += np.clip(d, 0.3, 2)
    lit = lit * (0.5 + 0.5 * out_of)
    way = np.ones(3) / np.sqrt(3)
    half = (light + way) / np.linalg.norm(light + way)
    c = (np.clip(rgb, 0, 255) / 255) ** 2.2
    c = c * np.clip(open_, 0.35, 1)[:, None] * (lit[:, None] * np.array((1.2, 1.14, 1.04)) + (0.32 + 0.14 * n[:, 2:]) * np.array((0.9, 0.96, 1.08)))
    c += (gloss * out_of * (np.clip(n @ half, 0, 1) ** 45 * 0.5 + np.clip(n @ half, 0, 1) ** 9 * 0.05))[:, None]
    c += (np.clip(1 - n @ way, 0, 1) ** 3 * 0.05)[:, None]
    image = np.zeros((h * w, 4))
    image[at, :3], image[at, 3] = np.clip(c, 0, 1), 1
    image = image.reshape(h // SMOOTH, SMOOTH, w // SMOOTH, SMOOTH, 4).mean(axis=(1, 3))
    solid = np.maximum(image[..., 3:], 1e-6)
    image = np.concatenate([(np.clip(image[..., :3] / solid, 0, 1)) ** (1 / 2.2), image[..., 3:]], axis=2)
    whole = np.zeros((A.CELL_H * FINE, A.CELL_W * FINE, 4), np.uint8)
    left, top = int((u0 + A.ANCHOR[0]) * FINE), int((v0 + A.ANCHOR[1]) * FINE)
    whole[top:top + image.shape[0], left:left + image.shape[1]] = np.round(image * 255)
    return name, whole


def goods(names):
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    listed = OUT / "goods.js"
    sizes = json.loads(listed.read_text()[listed.read_text().index("{"):listed.read_text().rindex("}") + 1]) if listed.exists() else {}
    with ProcessPoolExecutor(max_workers=4) as pool:
        for name, whole in pool.map(soft_picture, names or [sprite for sprite in S.STOCK]):
            ys, xs = np.nonzero(whole[..., 3].any(axis=1))[0], np.nonzero(whole[..., 3].any(axis=0))[0]
            step = FINE // 4 * 4  # whole pixels of the world
            x0, y0, x1, y1 = xs[0] // step * step, ys[0] // step * step, (xs[-1] // step + 1) * step, (ys[-1] // step + 1) * step
            picture = Image.fromarray(whole[y0:y1, x0:x1], "RGBA")
            picture.save(WORK / f"{name}.png")
            (OUT / "big").mkdir(exist_ok=True)
            picture.save(OUT / f"big/{name}.webp", quality=90, method=6)  # for the word cards
            half = picture.resize((picture.width // 2, picture.height // 2), Image.BOX)
            half.save(OUT / f"{name}.webp", quality=92, method=6)
            sizes[name] = {"frames": [0], "rows": 1, "x": int(x0 // 2), "y": int(y0 // 2), "w": half.width, "h": half.height}
    listed.write_text("// Generated by tools/make_store_soft.py: the goods' pictures in the smoother look, as in art/animals/animals.js.\nwindow.MAHTTE_SOFT_GOODS = " + json.dumps(sizes, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(len(sizes), "goods listed")


def small(names):
    """The small things' sheets, one picture each and 48 for a trolley, listed with the goods."""
    listed = OUT / "goods.js"
    head, text = listed.read_text(encoding="utf-8").split("window.MAHTTE_SOFT_GOODS = ")
    sizes = json.loads(text.strip().rstrip(";"))
    count = lambda name: 48 if name in A.TURNING else 4 if name == "meat_grinder" else 1
    specs = [(name, way, count(name)) for name in names or [*things(), "meat_grinder"] for way in range(count(name))]
    made = {}
    with ProcessPoolExecutor(max_workers=6) as pool:
        for (name, _, _), (_, whole) in zip(specs, pool.map(soft_thing, specs, chunksize=2)):
            picture = Image.fromarray(whole, "RGBA")
            made.setdefault(name, []).append(np.array(picture.resize((picture.width // 2, picture.height // 2), Image.BOX)))
    for name, pictures in made.items():
        shown = np.max([picture[..., 3] for picture in pictures], axis=0)
        ys, xs = np.nonzero(shown.any(axis=1))[0], np.nonzero(shown.any(axis=0))[0]
        x0, y0, x1, y1 = xs[0] // 4 * 4, ys[0] // 4 * 4, (xs[-1] // 4 + 1) * 4, (ys[-1] // 4 + 1) * 4
        rows = 4 if len(pictures) == 48 else 1
        across = len(pictures) // rows
        cut = [picture[y0:y1, x0:x1] for picture in pictures]
        Image.fromarray(np.concatenate([np.concatenate(cut[r * across:(r + 1) * across], axis=1) for r in range(rows)]), "RGBA").save(OUT / f"{name}.webp", quality=90, method=6)
        sizes[name] = {"frames": list(range(100, 100 + across)) if rows > 1 else list(range(across)), "rows": rows, "x": int(x0), "y": int(y0), "w": int(x1 - x0), "h": int(y1 - y0)}
    listed.write_text(head + "window.MAHTTE_SOFT_GOODS = " + json.dumps(sizes, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(len(made), "small things listed")


# ------------------------------------------------------------------ the shop round them
def noise(p, scale):
    return S.value_noise(p[:, 0] * scale, p[:, 1] * scale)


def floor_paint(p):
    """Large pale tiles, polished, with thin joints."""
    x, y = p[:, 0], p[:, 1]
    tone = S.value_noise(np.floor(x / 32) * 3.1, np.floor(y / 32) * 5.7)
    out = np.tile(colour("#ebe4d3"), (len(p), 1)) * (0.955 + tone * 0.05 + noise(p, 0.05) * 0.05 + noise(p, 0.9) * 0.012)[:, None]
    joint = np.minimum(np.abs(((x + 16) % 32) - 16), np.abs(((y + 16) % 32) - 16))
    return out * (1 - 0.13 * np.clip(1.2 - joint / 0.3, 0, 1))[:, None]


def grain(p, low, high):
    return ramp(low, high, 0.55 * S.value_noise(p[:, 0] * 0.12 + p[:, 1] * 0.12, p[:, 2] * 2.4) + 0.45 * S.value_noise(p[:, 0] * 0.5 + p[:, 1] * 0.5, p[:, 2] * 5))


def crate_paint(p):
    """Smooth pale slats with dark gaps, and a white price card."""
    slat = (p[:, 2] + 40) % 2.5
    out = grain(p, "#b07c45", "#deb27a") * (0.42 + 0.58 * np.clip(np.minimum(slat, 2.5 - slat) * 5, 0, 1))[:, None]
    post = np.abs(((p[:, 0] + 308) % 16) - 8) > 7.2
    out[post] = grain(p, "#9a6937", "#c4935a")[post]
    out[p[:, 2] > S.CRATE_H - 0.15] = colour("#8a5f34")
    front = (p[:, 1] % S.TILE) > 14.6
    x, z = ((p[:, 0] + 300) % 32) - 16, p[:, 2] - 4.6
    card = front & (np.abs(x) < 3) & (np.abs(z) < 1.7)
    out[card] = colour("#fffdf6")
    out[card & (z > 0.8)] = colour("#d8392f")
    out[card & (np.abs(z + 0.4) < 0.35) & (np.abs(x) < 1.8)] = colour("#38424e")
    return out


def counter_paint(p):
    """A pale top on a wooden front, with a green band."""
    out = grain(p, "#b98850", "#dcb27c")
    seam = np.abs(((p[:, 0] + p[:, 1] + 300) % 8) - 4) > 3.86
    out[seam] *= 0.8
    out[p[:, 2] > S.COUNTER_H - 1.3] = colour("#eef0ee")
    out[(p[:, 2] > 7.4) & (p[:, 2] < 8.8)] = colour("#2f8a5c")
    out[p[:, 2] < 1.2] = colour("#4a525a")
    return out


def barrier_paint(p):
    out = np.tile(colour("#c5ccd3"), (len(p), 1))
    out[p[:, 2] > S.BARRIER_H - 1] = colour("#2f8a5c")
    return out


def shelf_paint(p):
    z = p[:, 2]
    out = np.tile(colour("#eeece4"), (len(p), 1))
    strip = (np.abs(np.abs(((p[:, 1] + 300) % S.TILE) - S.TILE / 2) - 6) < 0.6) & (z < S.SHELF_H - 0.6)
    out[strip] = colour("#ffffff")
    out[strip & (((p[:, 0] + 300) % 5.33) < 1.7)] = colour("#ffd34d")
    out[z > S.SHELF_H - 1.2] = colour("#2f8a5c")
    out[z < 1.2] = colour("#5e6668")
    return out


def packets_paint(p):
    """What stands behind the goods, quieter, so that the goods in front are what's seen."""
    return S_PACKETS(p) * 0.5 + colour("#a79c8c") * 0.32


S_PACKETS = S.shelf_goods_paint


def signboard(spec):
    """An empty board as sign_picture() in tools/make_store.py has it: painted wood with a pale line, or cloth with a hem, drawn large and made smaller."""
    k, n = 3, FINE
    wide, high, posts = S.board_length(spec) * k, round(spec["high"] * n) * k, round(spec["posts"] * n) * k
    board = Image.new("RGBA", (wide, high + posts), (0, 0, 0, 0))
    d = S.ImageDraw.Draw(board)
    u = n * k  # one of the world's pixels
    down = lambda top, low: Image.fromarray(np.broadcast_to(np.round(colour(top) + (colour(low) - colour(top)) * np.linspace(0, 1, high)[:, None])[:, None], (high, wide, 3)).astype(np.uint8), "RGB")
    if spec.get("banner"):
        board.paste(down("#fffaf0", "#efe4cb"), (0, 0))
        d.rectangle((0, 0, wide, u * 0.9), fill="#2f8a5c")
        d.rectangle((0, high - u * 0.9, wide, high), fill="#d8392f")
        d.rectangle((0, high - u * 1.25, wide, high - u * 1.1), fill="#f2c14e")
    else:
        for x in ((u * 0.8, wide - u * 0.8) if spec.get("wide") else (wide * 0.2, wide * 0.8)):
            d.rectangle((x - u * 0.42, high - u, x + u * 0.42, high + posts), fill="#7d8790")
            d.rectangle((x - u * 0.42, high - u, x - u * 0.1, high + posts), fill="#c5ccd3")
        shape = Image.new("L", (wide, high), 0)
        S.ImageDraw.Draw(shape).rounded_rectangle((0, 0, wide - 1, high - 1), u * 1.7, fill=255)
        board.paste(down("#37a06c", "#1f7049"), (0, 0), shape)
        d.rounded_rectangle((u * 0.1, u * 0.1, wide - u * 0.1, high - u * 0.1), u * 1.6, outline="#17573a", width=round(u * 0.3))
        d.rounded_rectangle((u * 0.55, u * 0.55, wide - u * 0.55, high - u * 0.55), u * 1.2, outline="#fff3cf", width=round(u * 0.32))
    total = high + posts + wide // 2
    slant = (1, 0, 0, 0.5, 1, -wide / 2) if spec.get("across") else (1, 0, 0, -0.5, 1, 0)
    out = board.transform((wide, total), Image.AFFINE, slant, Image.BICUBIC)
    return out.resize((wide // k, total // k), Image.LANCZOS), wide / k / n


def shop(workers):
    """tools/make_store.py run at FINE, with light that goes smoothly from one side of a thing to the other, and then made half the size."""
    big = WORK / "shop"
    big.mkdir(parents=True, exist_ok=True)
    S.DETAIL, S.CHUNK, S.SHEET_GAP, S.OUT, S.EDGE_DARK = FINE, S.CHUNK * FINE // 4, FINE * 2, big, 0.86
    S.shades = lambda facing: np.interp(facing, (-0.6, 0, 0.5, 1), (0.72, 0.85, 1.0, 1.12))
    text = (OUT / "goods.js").read_text(encoding="utf-8")
    sizes = json.loads(text[text.index("{"):text.rindex("}") + 1])
    S.food_picture = lambda sprite: (Image.open(WORK / f"{sprite}.png").convert("RGBA"), {key: sizes[sprite][key] * 2 for key in "xywh"})
    def shadow(cell, x, y, reach):
        shade = Image.new("RGBA", cell.size, (10, 16, 26, 0))
        yy, xx = np.mgrid[:cell.height, :cell.width]
        a = np.clip(1.25 - np.hypot((xx - x) / reach, (yy - y) / (reach * 0.4)), 0, 1) ** 1.3 * 135
        shade.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
        cell.alpha_composite(shade)
    S.foot_shadow = shadow
    S.floor_paint = floor_paint
    new = {S.crate_paint: crate_paint, S.counter_paint: counter_paint, S.barrier_paint: barrier_paint, S.shelf_body_paint: shelf_paint, S.shelf_goods_paint: packets_paint}
    S.PARTS = [(field, new.get(paint, paint), *rest) for field, paint, *rest in S.PARTS]
    S.sign_picture = signboard
    sys.argv[1:] = [str(workers)]
    S.main()
    for file in big.glob("*.webp"):
        picture = Image.open(file)
        half = picture.resize((picture.width // 2, picture.height // 2), Image.BOX)
        half.save(OUT / file.name, **(dict(quality=90, alpha_quality=100, method=6) if file.stem == "fixtures" else dict(quality=86, method=6)))
    text = (big / "fixtures.js").read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if line.startswith("window.MAHTTE_STORE ="))
    places = {key: [v // 2 for v in place] for key, place in json.loads(line[line.index("{"):line.rindex("}") + 1]).items()}
    (OUT / "fixtures.js").write_text("// Generated by tools/make_store_soft.py: as art/store/fixtures.js, for this look's sheet.\nwindow.MAHTTE_STORE_SOFT = " + json.dumps(places, separators=(",", ":")) + ";\n", encoding="utf-8")


if __name__ == "__main__":
    multiprocessing.set_start_method("fork")  # so that the workers have what's changed in make_store

    what, *rest = sys.argv[1:] or ["goods"]
    if what == "shop":
        shop(int(rest[0]) if rest else 6)
    else:
        (goods if what == "goods" else small)(rest)
