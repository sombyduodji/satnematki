#!/usr/bin/env python3
"""Make animals ahead in 3D, into art/animals/, so that they're sharp from the start and the game needn't draw them while it runs.

Each is built of soft shapes that melt into one another, with fur or feathers in its surface and painted markings, and lit in flat
bands as the game's other models are. A sheet has a row for each of the four ways of facing and a column for each pose, at the same
frame numbers as MODELS in src/models.js, as src/game.js asks for them, and for mammals a gallop, sleep and head down too (10 to 13).

Usage: python3 tools/make_animals.py [name ...]
"""
import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_forest import blob, capsule, colour, noise3, value_noise  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "art/animals"
DETAIL = 4
CELL_W, CELL_H = 120, 90  # as the game's other model pictures, in the world's pixels
ANCHOR = (60, 60)
FACINGS = ((0, 1), (1, 0), (0, -1), (-1, 0))  # as MODEL_FACINGS in src/world.js
LIGHT = np.array([-0.35, 0.45, 0.82]) / np.linalg.norm([-0.35, 0.45, 0.82])  # as MODEL_LIGHT there
BANDS = ((0.82, 1.14), (0.45, 1.0), (0.05, 0.84), (-9, 0.68))


def smooth_union(fields, k):
    """Shapes that melt into one another where they meet, for a body with no seams."""
    def field(p):
        d = fields[0](p)
        for other in fields[1:]:
            e = other(p)
            h = np.clip(0.5 + 0.5 * (e - d) / k, 0, 1)
            d = e * (1 - h) + d * h - k * h * (1 - h)
        return d
    return field


def tube(a, b, r0, r1):
    """A rounded cone from a to b."""
    a, b = np.array(a, float), np.array(b, float)
    u = b - a
    uu = max(float(u @ u), 1e-9)
    def field(p):
        along = np.clip(((p - a) @ u) / uu, 0, 1)
        return np.linalg.norm(p - a - np.outer(along, u), axis=1) - (r0 + (r1 - r0) * along)
    return field


def ell(at, radii):
    return lambda p: blob(p, at, radii)


def fur(field, amount, scale, seed):
    """Rough with hair: the surface breaks up a little, more with the coarser coats."""
    return lambda p: field(p) - (noise3(p, scale, seed) - 0.5) * amount - (noise3(p, scale * 2.7, seed + 4) - 0.5) * amount * 0.5


def mix(a, b, amount):
    return a * (1 - amount[..., None]) + b * amount[..., None]


def flat(text):
    c = colour(text)
    return lambda p: np.tile(c, (len(p), 1))


def strands(p, along_y=True):
    """Hairs lying back along the body: lighter and darker streaks."""
    return value_noise(p[:, 0] * 2.6 + p[:, 2] * 2.2, p[:, 1] * 0.75 + 11)


def eyes(x, y, z, r, iris="#1d1210"):
    """A dark, lively eye on each side with a bright spot, and with a ring of colour if its iris isn't dark."""
    parts = []
    for s in (-1, 1):
        eye = ell((s * x, y, z), (r * 0.98, r * 1.18, r * 1.1))
        eye.eye = (s * x, y, z, r * 1.1)  # asleep, it closes
        middle = np.array((s * (x + r * 0.62), y + r * 0.72, z + r * 0.3))
        parts.append((eye, lambda p, c=middle: np.where((np.linalg.norm(p - c, axis=1) < r * 0.72)[..., None], colour("#1d1210"), colour(iris))))
        spot = ell((s * (x + r * 0.36), y + r * 0.66, z + r * 0.7), (r * 0.34, r * 0.34, r * 0.34))
        spot.spot = True
        parts.append((spot, flat("#fffaf0")))
    return parts


def hair(p, text, streak=0.14, flecks=0.28):
    """A coat of one colour: soft streaks and a few dark hairs, that lie on the model and so stay put as it moves."""
    out = np.tile(colour(text), (len(p), 1)) * (1 - streak / 2 + strands(p)[..., None] * streak)
    dark = value_noise(p[:, 0] * 2.9 + p[:, 2] * 2.4 + 40, p[:, 1] * 1.15 + 7) > 0.86
    return np.where(dark[..., None], out * (1 - flecks), out)


def grow(parts, about, size):
    """Parts of an animal, usually its head, made larger or smaller about a point."""
    about = np.array(about, float)
    to = lambda p: about + (p - about) / size
    made = []
    for field, paint in parts:
        new = lambda p, f=field: f(to(p)) * size
        if hasattr(field, "eye"):
            x, y, z, r = field.eye
            new.eye = (*(about + (np.array((x, y, z)) - about) * size), r * size)
        if hasattr(field, "spot"):
            new.spot = True
        made.append((new, lambda p, c=paint: c(to(p))))
    return made


def ear(s, at, high, wide, back, front, inside, deep=None, turn=16, lean=0.2, tip=None, round_top=False, thick=0.3, tilt=0.08):
    """An ear, cupped forwards and turned a little outwards: pointed, or round. Its back and, above tip, its front are in the back's colour."""
    at = np.array((s * at[0], at[1], at[2]), float)
    a = np.radians(-turn * s)
    tip = high * 0.66 if tip is None else tip
    def local(p):
        q = p - at
        x, y = q[:, 0] * np.cos(a) + q[:, 1] * np.sin(a), -q[:, 0] * np.sin(a) + q[:, 1] * np.cos(a)
        x = x - q[:, 2] * lean * s
        return x, y + 0.16 * x * x + q[:, 2] * tilt, q[:, 2]
    def half(z):
        along = np.clip(z / high, 0, 1)
        return wide * (np.sqrt(np.clip(1 - along ** 2, 0, 1)) if round_top else (1 - along) ** 0.75)
    def field(p):
        x, y, z = local(p)
        return np.maximum.reduce([np.abs(x) - half(z), np.abs(y) - thick, z - high, -z - 0.8]) * 0.75
    def paint(p):
        x, y, z = local(p)
        rim = min(0.36, wide * 0.24)
        within = (y > 0.12) & (np.abs(x) < half(z) - rim) & (z < high - rim * 2)
        out = np.where((z > tip)[..., None], colour(back), colour(front))
        out = np.where((y < -0.12)[..., None], colour(back), out)
        pale = mix(np.tile(colour(deep or inside), (len(p), 1)), np.tile(colour(inside), (len(p), 1)), np.clip(1 - z / (high * 0.58), 0, 1))
        return np.where(within[..., None], pale, out)
    return field, paint


def limbs(fore, hind, top, thigh, shin, paint, foot, sole, hoof=False, bend=1.0):
    """Four legs that step in turn, with a shoulder, and a thigh, knee and hock behind. fore and hind are where they stand, x and y; foot is
    the size of a paw or a cloven hoof, as x, y and z."""
    parts = []
    for i, (x, y) in enumerate(((fore[0], fore[1]), (-fore[0], fore[1]), (hind[0], -hind[1]), (-hind[0], -hind[1]))):
        swing, rise = step_of(i)
        at = y + swing
        ankle = foot[2] * 1.5 + rise
        if y > 0:
            knee = (x, y + swing * 0.5 + rise * 0.6, top * 0.52 + rise * 0.5)
            leg = smooth_union([tube((x, y - 0.1, top), knee, thigh * 0.72, shin * 1.22), tube(knee, (x, at, ankle), shin * 1.15, shin * 0.95)], shin * 0.8)
        else:
            knee = (x, y + top * 0.11 * bend + swing * 0.4, top * 0.73 + rise * 0.3)
            hock = (x, y - top * 0.12 * bend + swing * 0.85, top * 0.43 + rise * 0.8)
            leg = smooth_union([tube((x, y, top), knee, thigh, thigh * 0.66), tube(knee, hock, thigh * 0.62, shin * 1.1), tube(hock, (x, at - foot[1] * 0.1, ankle), shin * 1.05, shin * 0.95)], shin * 0.9)
        parts.append((leg, paint))
        w, l, h = foot
        if hoof:
            parts.append((smooth_union([ell((x + c * w * 0.46, at + l * 0.22, h * 0.95 + rise), (w * 0.58, l, h)) for c in (-1, 1)], 0.1), flat(sole)))
        else:
            parts.append((smooth_union([ell((x, at + l * 0.36, h * 1.02 + rise), (w, l, h))] + [ell((x + c * w * 0.46, at + l * 1.05, h * 0.82 + rise), (w * 0.48, l * 0.44, h * 0.72)) for c in (-1, 1)], w * 0.22), flat(sole)))
    return parts


FRAME = {"feet": None}  # where the feet are in what's being drawn just now, from paces(), so that all the legs needn't be told


def step_of(index):
    """How far forward of its place a foot is, and how high."""
    return FRAME["feet"][index] if FRAME["feet"] else (0, 0)


# A walk and a run with every step of them drawn, for animals in PACES: frames from WALK_FROM and RUN_FROM. A foot on the ground goes back
# exactly as fast as the animal goes forward, so it doesn't slide as long as the game shows the pictures by how far the animal has gone.
WALK_FROM, RUN_FROM = 50, 70
# frames: how many pictures; reach: how far a foot goes before and behind where it stands; down: how much of the time it's on the ground;
# high: how high it's lifted; order: when each foot comes down, the fore ones first, the animal's one side before its other.
WALK_ORDER = (0.25, 0.75, 0.0, 0.5)  # a hind foot, the fore one on its side, then the other side's
RUNS = {
    "gallop": dict(down=0.3, order=(0.46, 0.58, 0.0, 0.12)),  # both hind feet, both fore ones, and a moment in the air
    "bound": dict(down=0.28, order=(0.5, 0.55, 0.0, 0.05)),  # the long low ones: the hind feet nearly together, and the fore ones too
    "trot": dict(down=0.36, order=(0.0, 0.5, 0.5, 0.0)),  # a moose's and a beaver's way: a fore foot with the other side's hind one
}


def steps_for(step, top, size, run="gallop"):
    """A walk and a run for an animal whose feet go step before and behind where they stand, on legs as high as top. A bigger one gets more
    pictures, so that each moves it about as far."""
    walk = dict(reach=1.24 * step, down=0.64, high=0.17 * top, order=WALK_ORDER)
    fast = dict(reach=2.19 * step, high=0.31 * top, **RUNS[run])
    walk["frames"] = int(np.clip(2 * round(pace_length(walk) * size / 1.4), 6, 12))
    fast["frames"] = 6 if pace_length(fast) * size > 14 else 4
    return {"walk": walk, "run": fast}


def bird_steps(step, high):
    return {"walk": dict(frames=6, reach=step, down=0.6, high=0.24 * high, order=(0.0, 0.5))}


PACES = {}  # filled in below, once their sizes are known


def pace_of(name, frame):
    """The pace a frame belongs to and how far along its round it is, 0 to 1."""
    for kind, first in (("run", RUN_FROM), ("walk", WALK_FROM)):
        pace = PACES.get(name, {}).get(kind)
        if pace and first <= frame < first + pace["frames"]:
            return kind, pace, (frame - first) / pace["frames"]
    return None


def paces(name, frame):
    """Where each foot is: how far forward of its place, and how high."""
    found = pace_of(name, frame)
    if not found:
        return None
    _, pace, along = found
    feet = []
    for lands in pace["order"]:
        t = (along - lands) % 1
        if t < pace["down"]:
            feet.append((pace["reach"] * (1 - 2 * t / pace["down"]), 0.0))
        else:
            t = (t - pace["down"]) / (1 - pace["down"])
            feet.append((-pace["reach"] * np.cos(np.pi * t), pace["high"] * np.sin(np.pi * t) ** 0.8))
    return feet


def pace_length(pace):
    """How far the animal goes in one round of a pace."""
    return 2 * pace["reach"] / pace["down"]


# A hop has HOP_FRAMES pictures from HOP_FROM. The game lifts them off the ground.
HOP_FROM, HOP_FRAMES = 80, 6


def hop_of(frame):
    """How far through a hop a picture is, 0 to 1, or None."""
    return (frame - HOP_FROM + 0.5) / HOP_FRAMES if HOP_FROM <= frame < HOP_FROM + HOP_FRAMES else None


# The poses in between, for the animals in SOFT, so that they don't jump from one to the next. Turning: a quarter of the way to the next row's
# side each. The head on its way down. The first step, from standing to the walk's picture at SOFT_AT, and the last ones, from there to standing.
SOFT = set()  # every four-legged animal that walks: filled in below, with PACES
TURN_FROM, HEAD_FROM, START_FROM, STOP_FROM = 14, 17, 20, 24
TURN_FRAMES, HEAD_FRAMES, START_FRAMES, STOP_FRAMES = 3, 2, 2, 3
SOFT_FRAMES = tuple(first + i for first, count in ((TURN_FROM, TURN_FRAMES), (HEAD_FROM, HEAD_FRAMES), (START_FROM, START_FRAMES), (STOP_FROM, STOP_FRAMES)) for i in range(count))
SOFT_AT = 0.5  # how far round the walk: the second hind foot has just come down in front


def soft_lengths(name):
    """How far the animal goes in its first step and in its last ones."""
    walk = PACES[name]["walk"]
    return -paces(name, WALK_FROM + round(SOFT_AT * walk["frames"]))[2][0], walk["reach"]


def swung(t, begin, end, start, land, high):
    """A foot that's lifted at begin, from start, and put down at end, at land."""
    t = np.clip((t - begin) / (end - begin), 0, 1)
    return start + (land - start) * (1 - np.cos(np.pi * t)) / 2, high * np.sin(np.pi * t)


def soft_feet(name, frame):
    """Where the feet are in a turn, a first step or the last ones, as in paces()."""
    if TURN_FROM <= frame < TURN_FROM + TURN_FRAMES:  # two feet at a time are lifted and put down in their new places
        high = PACES[name]["walk"]["high"] * 0.6
        return {0: [(0, high), (0, 0), (0, 0), (0, high)], 1: [(0, 0)] * 4, 2: [(0, 0), (0, high), (0, high), (0, 0)]}[frame - TURN_FROM]
    walk = PACES[name]["walk"]
    high = walk["high"]
    whole = paces(name, WALK_FROM + round(SOFT_AT * walk["frames"]))
    first, last = soft_lengths(name)
    if START_FROM <= frame < START_FROM + START_FRAMES:
        t = (frame - START_FROM + 1) / (START_FRAMES + 1)
        gone = -first * t  # a foot that stays on the ground
        return [swung(t, 0.1, 1, 0, whole[0][0], high * 0.5), (gone, whole[1][1] * max(0, t * 3 - 2)), (gone, 0), swung(t, 0, 1, 0, whole[3][0], high)]
    if STOP_FROM <= frame < STOP_FROM + STOP_FRAMES:
        t = (frame - STOP_FROM + 1) / (STOP_FRAMES + 1)
        left = lambda at: last * (1 - at)  # where a foot that's put down then is, to end up in its place
        def steps(foot, begin, end):
            if t >= end:
                return left(t), 0
            if t <= begin:
                return whole[foot][0] - last * t, 0
            return swung(t, begin, end, whole[foot][0] - last * begin, left(end), high * 0.8)
        # One fore foot is in the air already; then the hind foot behind, and the other fore foot last.
        over = swung(t, 0, 0.4, whole[1][0], left(0.4), high * 0.8) if t < 0.4 else (left(t), 0)
        return [steps(0, 0.5, 0.95), over, steps(2, 0.2, 0.7), (left(t), 0)]
    return None


def tail_swing(frame, size):
    """How far a tail is to the side: from side to side in a walk, and in a swish while standing (8 and 9, or a dog's 5 and 6)."""
    if FRAME["feet"] and frame < RUN_FROM:  # behind the hind feet: where one is, less where the other is
        return size * 0.5 * np.clip((FRAME["feet"][-1][0] - FRAME["feet"][-2][0]) / 3, -1, 1)
    return size * {8: 1, 9: -1, 5: 1, 6: -1}.get(frame, 0)


def shaded_fur(text, amount=0.3):
    c = colour(text)
    return lambda p: np.tile(c, (len(p), 1)) * (1 - amount / 2 + strands(p)[..., None] * amount)


def walkers(places, top, knee_z, r_top, r_low, foot, upper, lower, hoof=None):
    """Four legs that step in turn. foot is the shape of its end, as x, y and z sizes."""
    parts = []
    for i, (x, y) in enumerate(((places[0], places[1]), (-places[0], places[1]), (places[0], -places[1]), (-places[0], -places[1]))):
        swing, rise = step_of(i)
        at = y + swing
        knee = (x, y + swing * 0.5 + rise * 0.6, knee_z + rise * 0.5)
        parts.append((smooth_union([tube((x, y, top), knee, r_top, r_low * 1.15), tube(knee, (x, at, foot[2] + 0.2 + rise), r_low * 1.1, r_low)], r_low), lambda p, a=upper, b=lower, k=knee_z: mix(np.tile(colour(b), (len(p), 1)), np.tile(colour(a), (len(p), 1)), np.clip((p[:, 2] - k + 0.8) / 1.6, 0, 1))))
        parts.append((ell((x, at + foot[1] * 0.3, foot[2] + rise), foot), flat(hoof or lower)))
    return parts


def shifted(parts, forward, down):
    """What's in a head and neck, moved for a peck."""
    if not forward and not down:
        return parts
    off = np.array([0, forward, -down], float)
    return [(lambda p, f=field: f(p - off), lambda p, c=paint: c(p - off)) for field, paint in parts]


def speckled(tones, scale=1.0):
    """Feathers: a pattern of light and dark, tile by tile round the bird."""
    tones = [colour(c) for c in tones]
    def paint(p):
        n = value_noise(p[:, 0] * 2.1 * scale + p[:, 2] * 1.4 * scale, p[:, 1] * 2.1 * scale + p[:, 2] * 0.9 * scale)
        rows = (np.floor(p[:, 2] * 1.6 * scale) % 2)
        return np.array(tones)[np.clip((n * len(tones) * 1.15 + rows * 0.25 - 0.2).astype(int), 0, len(tones) - 1)]
    return paint


def feathered(paint, rows=1.7):
    """Rows of feathers over a wing: each a little darker at its edge."""
    def painted(p):
        wave = (p[:, 1] + 40 + np.abs(((p[:, 2] + 40) % 1.5) - 0.75) * 0.8) % rows
        return paint(p) * np.where(wave < 0.3, 0.74, 1.0)[..., None]
    return painted


AIR = (3, 4, *range(30, 38))
# Through a wingbeat, 30 to 37, how far the tip is above or below the shoulder, how much of that the elbow has, and how much it's bent up:
# the wing goes down straight and comes up bent, with its tip trailing.
WING_BEAT = {3: (0.65, 0.45), 4: (-0.5, 0.45), 30: (0.72, 0.62), 31: (0.5, 0.52), 32: (0.12, 0.42), 33: (-0.3, 0.43),
             34: (-0.58, 0.45), 35: (-0.42, 0.25, 0.07), 36: (-0.12, 0.05, 0.14), 37: (0.38, 0.4, 0.08)}


def bird_legs(x, high, tone):
    parts = []
    for i, s in enumerate((-1, 1)):
        at, up = step_of(i)
        parts.append((tube((s * x, 0.1, high), (s * x, 0.5 + at, 0.6 + up), 0.42, 0.3), flat(tone)))
        toes = [tube((s * x, 0.5 + at, 0.42 + up), (s * x + c, 2.5 - abs(c) * 0.35 + at, 0.28 + up * 0.7), 0.36, 0.22) for c in (-1.05, 0, 1.05)] + [tube((s * x, 0.5 + at, 0.42 + up), (s * x, -0.8 + at, 0.28 + up), 0.32, 0.2)]
        parts.append((smooth_union(toes, 0.15), flat(tone)))
    return parts


def head_at(frame, forward, down):
    """Where a bird's head is: down for a peck, or bobbing twice in a round of steps, held back and then thrust forward."""
    if frame == 5:
        return forward, down
    if FRAME["feet"]:
        return 0.7 * np.sin(4 * np.pi * (frame - WALK_FROM) / 6), 0
    return 0, 0


def bird_wings(frame, x, y, z, span, paint, folded):
    """Folded along the sides, their long feathers crossing over the tail, or out and beating: 3 is up and 4 is down, with the end feathers
    spread like fingers."""
    parts = []
    for s in (-1, 1):
        if frame in AIR:
            rise, part, bent = (*WING_BEAT[frame], 0)[:3]
            tip_z = z + span * rise
            elbow = (s * (x + span * 0.48), y + span * 0.03, z + (tip_z - z) * part + span * bent)
            wrist = (s * (x + span * 0.72), y, elbow[2] + (tip_z - elbow[2]) * 0.46)
            slab = smooth_union([tube((s * x * 0.7, y, z), elbow, span * 0.2, span * 0.19), tube(elbow, wrist, span * 0.19, span * 0.14)], span * 0.08)
            fingers = [tube(wrist, (s * (x + span * (1.02 - 0.05 * k)), y + span * (0.12 - 0.125 * k), tip_z - span * 0.02 * k), span * 0.075, span * 0.028) for k in range(4)]
            def wing(p, w=slab, f=fingers, yw=y, h=span * 0.17, ex=elbow[0], ez=elbow[2]):
                along = np.clip(np.abs(p[:, 0]) / abs(ex), 0, 1.6)  # a thin plate that follows the arm, as wide from front to back as the arm is long
                middle = np.where(along < 1, z + (ez - z) * along, ez + (wrist[2] - ez) * (along - 1) * 2)
                plate = np.maximum.reduce([w(p), np.abs(p[:, 1] - yw) - h, np.abs(p[:, 2] - middle) - span * 0.075])
                return np.minimum(plate, np.minimum.reduce([g(p) for g in f]))
            parts.append((wing, feathered(paint, 1.9)))
        else:
            wide, long, high = folded
            parts.append((smooth_union([ell((s * x * 0.98, y + long * 0.12, z - 0.2), (wide * 1.05, long * 0.68, high)), ell((s * x * 0.86, y - long * 0.55, z - high * 0.3), (wide, long * 0.72, high * 0.62)),
                                        ell((s * x * 0.55, y - long * 1.12, z - high * 0.42), (wide * 0.75, long * 0.5, high * 0.26))], 0.35), feathered(paint)))
    return parts


# ---------------------------------------------------------------- reindeer
REINDEER = dict(leg_low="#3f3226", patch="#7d6a55", ring="#e8decb", hoof="#231b14", coat="#c8b596", back="#8c765c", belly="#efe6d4", rump="#f0ead9", neck="#e4d9c3", tail_low="#f6f1e4", tail_top="#6e5a44", mane="#f0e8d6", head="#6b5742", face="#3b2e22", nose="#d8d0c0", velvet="#4f3a27")


def boazu(frame, c=None):
    """A reindeer, with the look the game's first had, after a photograph by the user: a pale coat with darker markings, a dark head and
    legs, a pale neck with a hanging mane and a white rump. Big round hooves, and antlers with several tines and a brow tine."""
    c = c or REINDEER
    parts = []
    def leg_paint(p):
        return mix(np.tile(colour(c["leg_low"]), (len(p), 1)), np.tile(colour(c["patch"]), (len(p), 1)), np.clip((p[:, 2] - 6.5) / 5, 0, 1)) * (0.94 + strands(p)[..., None] * 0.12)
    parts += limbs((2.5, 5.9), (2.6, 6.1), 13.4, 2.7, 0.66, leg_paint, (1.25, 1.55, 0.8), c["hoof"], hoof=True, bend=0.95)
    for i, (x, y) in enumerate(((2.5, 5.9), (-2.5, 5.9), (2.6, -6.1), (-2.6, -6.1))):  # the pale ring over the hoof
        swing, rise = step_of(i)
        parts.append((ell((x, y + swing, 1.95 + rise), (0.98, 1.05, 0.62)), flat(c["ring"])))

    body = fur(smooth_union([ell((0, -1, 14.9), (3.9, 8, 4.1)), ell((0, 5, 15.1), (3.7, 4, 4.7)), ell((0, -6.4, 15.3), (3.8, 3.7, 4.2)), tube((0, 6.8, 16), (0, 12, 18.5), 3, 2.1)], 1.9), 0.5, 1, 3)
    def coat(p):
        streak = strands(p)
        out = np.tile(colour(c["coat"]), (len(p), 1))
        back = np.clip((p[:, 2] - 16.5) / 3, 0, 1)
        out = mix(out, np.tile(colour(c["back"]), (len(p), 1)), back * 0.75)  # darker along the back and flanks
        patches = (noise3(p, np.array([0.3, 0.16, 0.3]), 8) > 0.6)[..., None]
        out = np.where(patches, colour(c["patch"]), out)
        belly = np.clip((11.5 - p[:, 2]) / 2.5, 0, 1)
        out = mix(out, np.tile(colour(c["belly"]), (len(p), 1)), belly)
        rump = np.clip((-7.2 - p[:, 1]) / 2, 0, 1)
        out = mix(out, np.tile(colour(c["rump"]), (len(p), 1)), rump)
        neck = np.clip((p[:, 1] - 5.6) / 3, 0, 1)
        out = mix(out, np.tile(colour(c["neck"]), (len(p), 1)), neck * 0.9)
        return out * (0.86 + streak[..., None] * 0.3)
    parts.append((body, coat))
    # The tail: short but plain to see, standing out from the white rump, dark above and white beneath.
    swing = tail_swing(frame, 1.7)
    tail = fur(smooth_union([tube((0, -9, 17.2), (swing * 0.6, -11.6, 16.8), 1.15, 1.2), tube((swing * 0.6, -11.6, 16.8), (swing, -12.9, 15.6), 1.2, 0.55)], 0.5), 0.35, 1.8, 6)
    parts.append((tail, lambda p: mix(np.tile(colour(c["tail_low"]), (len(p), 1)), np.tile(colour(c["tail_top"]), (len(p), 1)), np.clip((p[:, 2] - 16.7) / 0.5, 0, 1)) * (0.9 + strands(p)[..., None] * 0.2)))
    # The mane hanging under the neck.
    parts.append((fur(smooth_union([ell((0, 9, 12.6), (2.2, 3, 2.8)), ell((0, 7.4, 10.6), (1.4, 1.7, 2))], 1), 0.8, 1.6, 5), lambda p: np.tile(colour(c["mane"]), (len(p), 1)) * (0.88 + strands(p)[..., None] * 0.26)))

    head_from = len(parts)
    def head_paint(p):
        out = np.tile(colour(c["head"]), (len(p), 1))
        out = mix(out, np.tile(colour(c["coat"]), (len(p), 1)), np.clip((13.2 - p[:, 1]) / 1.4, 0, 1))
        out = mix(out, np.tile(colour(c["face"]), (len(p), 1)), np.clip((p[:, 1] - 15) / 1.5, 0, 1))
        ring = np.linalg.norm(np.stack([np.abs(p[:, 0]) - 1.75, p[:, 1] - 14.3, p[:, 2] - 18.3], axis=1), axis=1) < 1.35
        out = np.where(ring[..., None], mix(out, np.tile(colour(c["coat"]), (len(p), 1)), np.full(len(p), 0.55)), out)  # a little paler round the eye
        return out * (0.94 + strands(p)[..., None] * 0.12)
    parts.append((smooth_union([ell((0, 13.4, 17.9), (2.05, 2.7, 2.15)), tube((0, 14.6, 17.4), (0, 18, 16.1), 1.75, 1.3)], 0.9), head_paint))
    parts.append((smooth_union([ell((0, 18.7, 16.1), (1.35, 0.95, 1.05)), ell((0, 18.2, 15.4), (1.15, 1.1, 0.7))], 0.4), flat(c["nose"])))  # the pale, furred nose
    parts += [(ell((s * 0.55, 19.5, 16.35), (0.32, 0.22, 0.26)), flat(c["face"])) for s in (-1, 1)]
    parts += eyes(1.62, 14.4, 18.35, 0.7)
    for s in (-1, 1):  # ears out to the sides, cupped forwards
        parts.append((smooth_union([tube((s * 1.7, 12, 19), (s * 3, 11.6, 19.7), 0.6, 0.95), tube((s * 3, 11.6, 19.7), (s * 4.5, 11.1, 19.9), 0.95, 0.15)], 0.3),
                      lambda p: np.where(((p[:, 1] > 11.9) & (np.abs(p[:, 0]) > 2.4))[..., None], colour(c["neck"]), colour(c["patch"]))))
    # Antlers, in velvet: sweeping back and up and then forwards, each with tines and a brow tine reaching over the face.
    velvet = lambda p: np.tile(colour(c["velvet"]), (len(p), 1)) * (0.9 + value_noise(p[:, 0] * 2, p[:, 2] * 2)[..., None] * 0.35)
    def antler(p):
        bits = []
        for s in (-1, 1):
            beam = [((1.1, 12.4, 19.4), 0.429), ((2.6, 10.6, 22.4), 0.385), ((4.6, 9.4, 25.4), 0.352), ((6.2, 9.8, 28.6), 0.308), ((6.6, 11.4, 31.6), 0.264), ((5.6, 13.4, 34.4), 0.132)]
            bits += [tube((s * a[0], a[1], a[2]), (s * b[0], b[1], b[2]), ra, rb) for (a, ra), (b, rb) in zip(beam, beam[1:])]
            bits += [tube((s * 1.3, 12.6, 20), (s * 1.7, 15.6, 21.2), 0.286, 0.275), tube((s * 1.7, 15.6, 21.2), (s * 1.5, 18, 22.6), 0.275, 0.11), tube((s * 1.7, 15.6, 21.2), (s * 3.1, 17, 23.2), 0.22, 0.099),
                     tube((s * 4.4, 9.4, 25.2), (s * 7.2, 7.2, 27.6), 0.253, 0.11), tube((s * 6.3, 10, 28.9), (s * 9, 10.6, 31.8), 0.253, 0.11), tube((s * 6.5, 11.6, 31.8), (s * 7.6, 13.4, 34.6), 0.231, 0.11), tube((s * 6.4, 12, 32.4), (s * 3.6, 12.4, 35), 0.22, 0.099)]
        return np.minimum.reduce([f(p) for f in bits])
    parts.append((antler, velvet))
    return parts[:head_from] + grow(parts[head_from:], (0, 12, 18), 1.06)


# A wild forest reindeer (goddi): the same animal, darker and browner all over, the neck a little paler, the white only on the rump
# and over the hooves. From general knowledge of the Finnish forest reindeer; unchecked.
WILD_REINDEER = dict(REINDEER, leg_low="#2a2019", patch="#4c3b2c", coat="#6a5440", back="#4a3a2b", belly="#cfc3ae", rump="#e8dfcd",
                     neck="#a39279", tail_low="#efe8d8", tail_top="#45372a", mane="#b8aa92", head="#45372a", face="#2a2019", nose="#8e8170",
                     velvet="#3b2b1e")


def goddi(frame):
    return boazu(frame, WILD_REINDEER)


# -------------------------------------------------------------------- fox
def fox_ear(s):
    return ear(s, (1.55, 6.6, 11.1), 3.8, 1.68, FOX_BLACK, "#dc7029", "#f3e4cd", deep="#c99a78", tip=2.5)


FOX_RED, FOX_DARK, FOX_WHITE, FOX_BLACK = "#dc6d27", "#b04f1c", "#fbf4e6", "#241c1e"


def fox_coat(p, base=FOX_RED):
    return hair(p, base)


def rieban(frame):
    """A red fox: orange-red, white under the chin, on the chest and belly and at the tail's tip, with black stockings and black backs to
    the ears. Slim legs under full thighs and shoulders, a ruff at the cheeks and broad ears."""
    parts = []
    def leg_paint(p):
        edge = 3.5 + (noise3(p, 1.7, 2) - 0.5) * 1.1
        return mix(np.tile(colour(FOX_BLACK), (len(p), 1)), fox_coat(p), np.clip((p[:, 2] - edge) / 0.7, 0, 1))
    for i, (x, y) in enumerate(((1.45, 4.0), (-1.45, 4.0), (1.5, -4.0), (-1.5, -4.0))):
        swing, rise = step_of(i)
        foot = y + swing
        if y > 0:
            knee = (x, y + swing * 0.5 + rise * 0.6, 3.3 + rise * 0.5)
            leg = smooth_union([tube((x, y - 0.1, 6.4), knee, 1.05, 0.6), tube(knee, (x, foot, 0.8 + rise), 0.56, 0.46)], 0.4)
        else:  # the hind leg bends: forward to the knee, back to the hock and then straight down
            knee, hock = (x, y + 0.7 + swing * 0.4, 4.5 + rise * 0.3), (x, y - 0.75 + swing * 0.85, 2.7 + rise * 0.8)
            leg = smooth_union([tube((x, y, 6.2), knee, 1.5, 1.0), tube(knee, hock, 0.95, 0.52), tube(hock, (x, foot - 0.1, 0.8 + rise), 0.5, 0.46)], 0.45)
        parts.append((leg, leg_paint))
        parts.append((smooth_union([ell((x, foot + 0.35, 0.52 + rise), (0.68, 0.95, 0.5)), ell((x - 0.3, foot + 1.0, 0.42 + rise), (0.33, 0.42, 0.36)), ell((x + 0.3, foot + 1.0, 0.42 + rise), (0.33, 0.42, 0.36))], 0.15), flat("#1c1618")))

    body = fur(smooth_union([ell((0, -0.4, 6.9), (2.1, 5.2, 2.15)), ell((0, 3.7, 7.1), (2.15, 2.5, 2.7)), ell((0, -4, 7), (2.35, 2.5, 2.5)),
                             tube((0, 4.6, 8), (0, 6.6, 9.4), 2.0, 1.75)], 1.2), 0.22, 1.4, 5)
    def coat(p):
        out = fox_coat(p)
        out = mix(out, fox_coat(p, FOX_DARK), np.clip((p[:, 2] - 8.3) / 1.2, 0, 1) * 0.5)
        ragged = (noise3(p, 1.6, 6) - 0.5) * 0.9
        belly = np.clip((5.35 + ragged - p[:, 2]) / 0.35, 0, 1)
        bib = np.clip((p[:, 1] - 5.0 - np.abs(p[:, 0]) * 0.7 + (8.2 - p[:, 2]) * 0.25 + ragged) / 0.35, 0, 1) * (p[:, 2] < 8.7)
        return mix(out, np.tile(colour(FOX_WHITE), (len(p), 1)) * (0.94 + strands(p)[..., None] * 0.1), np.maximum(belly, bib))
    parts.append((body, coat))

    # The bushy tail: narrow at the root, fullest past the middle, and a white pointed tip with a ragged edge.
    swing = tail_swing(frame, 3.4)
    tail = fur(smooth_union([tube((0, -5.6, 7.2), (swing * 0.3, -8.6, 6.0), 0.8, 1.45), tube((swing * 0.3, -8.6, 6.0), (swing * 0.7, -12, 5.4), 1.45, 2.05),
                             tube((swing * 0.7, -12, 5.4), (swing, -16.4, 6.0), 2.0, 0.25)], 0.9), 0.42, 1.5, 7)
    def tail_paint(p):
        out = mix(fox_coat(p), fox_coat(p, FOX_DARK), np.clip((-9.5 - p[:, 1]) / 3, 0, 1) * 0.35)
        tip = np.clip((-13.1 - p[:, 1] + (noise3(p, 1.3, 3) - 0.5) * 2.6) / 0.25, 0, 1)
        return mix(out, np.tile(colour(FOX_WHITE), (len(p), 1)) * (0.93 + strands(p)[..., None] * 0.12), tip)
    parts.append((tail, tail_paint))

    head_from = len(parts)
    # The head, with a ruff at each cheek that ends in tufts, and a slim muzzle.
    ruff = []
    for s in (-1, 1):
        ruff += [tube((s * 1.5, 7.4, 9.5), (s * 3.15, 6.0, 8.9), 1.05, 0.12), tube((s * 1.4, 7.4, 9.0), (s * 2.6, 6.2, 7.8), 0.9, 0.12), tube((s * 1.6, 7.2, 10), (s * 3.0, 5.9, 10.1), 0.9, 0.12)]
    head = smooth_union([ell((0, 7.3, 10.1), (2.25, 2.2, 1.95)), tube((0, 8.7, 9.55), (0, 11.6, 8.95), 1.2, 0.55)] + ruff, 0.45)
    def head_paint(p):
        out = fox_coat(p, "#e2762c")
        side = np.abs(p[:, 0])
        # White along the lip and over the cheek, red down the bridge of the nose, and a dark streak from the eye to the muzzle.
        cheek = np.clip((9.1 - p[:, 2] + np.clip(p[:, 1] - 8.2, 0, 3) * 0.2 + np.clip(side - 1.4, 0, 1) * 0.35) / 0.25, 0, 1)
        streak = (p[:, 1] > 9.3) & (p[:, 1] < 10.9) & (np.abs(p[:, 2] - 9.75 + (p[:, 1] - 9.3) * 0.28) < 0.17) & (side > 0.5)
        out = np.where(streak[..., None], colour("#8a3f1b"), out)
        return mix(out, np.tile(colour(FOX_WHITE), (len(p), 1)) * (0.96 + strands(p)[..., None] * 0.06), cheek)
    parts.append((head, head_paint))
    parts.append((ell((0, 12.1, 9.15), (0.5, 0.42, 0.44)), flat("#141216")))
    for s in (-1, 1):
        eye = ell((s * 1.02, 8.85, 10.25), (0.5, 0.62, 0.56))
        eye.eye = (s * 1.02, 8.85, 10.25, 0.62)
        parts.append((eye, flat("#1d1210")))
        spot = ell((s * 1.2, 9.2, 10.62), (0.19, 0.19, 0.19))
        spot.spot = True
        parts.append((spot, flat("#fffaf0")))
    parts += [fox_ear(s) for s in (-1, 1)]
    return parts[:head_from] + grow(parts[head_from:], (0, 6.2, 9.2), 1.12)


# ------------------------------------------------------------------- bear
def guovza(frame):
    """A brown bear: heavy, high at the shoulders, its head low and broad with small round ears and a paler muzzle, its coat shaggy and
    darker on the legs."""
    parts = []
    dark = lambda p: np.tile(colour("#46301d"), (len(p), 1)) * (0.88 + strands(p)[..., None] * 0.24)
    for i, (x, y) in enumerate(((3.1, 6), (-3.1, 6), (3.3, -5.8), (-3.3, -5.8))):
        swing, rise = step_of(i)
        foot = y + swing
        knee = (x, y + swing * 0.5 + (0.7 if y < 0 else 0) + rise * 0.6, 5.6 + rise * 0.5)
        shaggy = fur(smooth_union([tube((x, y, 11), knee, 3 if y < 0 else 2.5, 2.05), tube(knee, (x, foot - 0.1, 1.9 + rise), 2, 1.5)], 0.9), 0.35, 1.3, 9)
        parts.append((shaggy, lambda p: mix(dark(p), np.tile(colour("#6b4526"), (len(p), 1)) * (0.88 + strands(p)[..., None] * 0.24), np.clip((p[:, 2] - 6.5) / 2.5, 0, 1))))
        parts.append((ell((x, foot + 0.7, 1.1 + rise), (1.75, 2.3, 1.1)), dark))
        for claw in (-1, -0.33, 0.33, 1):
            parts.append((tube((x + claw * 1.05, foot + 2.5, 0.9 + rise), (x + claw * 1.1, foot + 3.5, 0.35 + rise), 0.26, 0.1), flat("#d8ccb2")))
    body = fur(smooth_union([ell((0, -1.2, 11.2), (5.3, 9, 5.7)), ell((0, 4.6, 13), (4.9, 4.3, 5.6)), ell((0, -6.4, 11.2), (5.2, 4.4, 5.5)), tube((0, 6, 12.8), (0, 9.8, 12.2), 4.2, 3.4)], 2.4), 0.7, 0.9, 11)
    def coat(p):
        out = np.tile(colour("#6b4526"), (len(p), 1))
        out = mix(out, np.tile(colour("#8c6236"), (len(p), 1)), np.clip((p[:, 2] - 13) / 4, 0, 1) * 0.8)  # sun-bleached along the back
        out = mix(out, np.tile(colour("#4a2e19"), (len(p), 1)), np.clip((8 - p[:, 2]) / 3, 0, 1))
        return out * (0.8 + strands(p)[..., None] * 0.2 + noise3(p, 0.9, 2)[..., None] * 0.2)
    parts.append((body, coat))
    parts.append((ell((tail_swing(frame, 0.7), -11, 12.8), (1.1, 1, 1)), flat("#5a3a20")))
    head_from = len(parts)
    def head_paint(p):
        out = np.tile(colour("#734b2a"), (len(p), 1))
        out = mix(out, np.tile(colour("#b08a5c"), (len(p), 1)), np.clip((p[:, 1] - 13.4) / 0.9, 0, 1))
        return out * (0.9 + strands(p)[..., None] * 0.2)
    parts.append((fur(smooth_union([ell((0, 10.9, 12.2), (3.5, 3.1, 3.1)), tube((0, 12.8, 11.5), (0, 16, 10.9), 2, 1.45), ell((2, 10.6, 11), (1.7, 2, 1.8)), ell((-2, 10.6, 11), (1.7, 2, 1.8))], 0.9), 0.25, 1.3, 13), head_paint))
    parts.append((ell((0, 17.3, 11.6), (1.05, 0.7, 0.8)), flat("#17120f")))
    parts += eyes(1.62, 13.1, 13.2, 0.7)
    parts += [ear(s, (2.35, 10.2, 14.3), 1.9, 1.45, "#4a2e19", "#5a3a20", "#8a6844", round_top=True, thick=0.42, tip=9) for s in (-1, 1)]
    return parts[:head_from] + grow(parts[head_from:], (0, 9, 12), 1.06)


# --------------------------------------------------------------- ptarmigan
def rievssat(frame):
    """A willow ptarmigan in summer: mottled red-brown above with white wings and belly, feathered white feet, and a red comb over the eye.
    Frame 0 stands, 3 and 4 beat the wings, and 5 pecks."""
    parts = []
    for s in (-1, 1):
        parts.append((fur(tube((s * 1, 0.2, 2.8), (s * 1.1, 0.5, 0.8), 0.72, 0.56), 0.15, 2, 3), flat("#f6f2e6")))
        parts.append((smooth_union([ell((s * 1.1, 1.1, 0.45), (0.6, 1.1, 0.42))] + [ell((s * 1.1 + c, 1.9, 0.38), (0.28, 0.5, 0.32)) for c in (-0.4, 0.4)], 0.2), flat("#efe9da")))
    def feathers(p):
        scale = value_noise(p[:, 0] * 2.4, p[:, 1] * 2.4 + p[:, 2] * 1.3)
        out = np.tile(colour("#94532a"), (len(p), 1))
        out = np.where((scale > 0.66)[..., None], colour("#5a331b"), out)
        out = np.where((scale < 0.28)[..., None], colour("#c4803f"), out)
        return mix(out, np.tile(colour("#f8f4e8"), (len(p), 1)), np.clip((3.9 - p[:, 2]) / 0.5, 0, 1))
    parts.append((smooth_union([ell((0, -0.6, 4.7), (2.7, 3.8, 2.7)), ell((0, 1.8, 5.2), (2.35, 2.3, 2.4))], 1.2), feathers))
    parts.append((smooth_union([tube((0, -3.6, 5), (s * 0.8, -6.6, 5.7), 0.9, 0.45) for s in (-1, 1)], 0.4), flat("#2a2020")))  # the dark tail
    white = lambda p: np.tile(colour("#f8f4e8"), (len(p), 1))
    parts += bird_wings(frame, 2.5, -0.4, 5.1, 7.4, white, (0.62, 2.7, 1.5))
    plain = lambda p: np.where((value_noise(p[:, 0] * 2.6, p[:, 2] * 2.6 + p[:, 1]) > 0.7)[..., None], colour("#6b3d20"), colour("#a55f30"))
    head = [(smooth_union([ell((0, 3.7, 8.2), (1.5, 1.65, 1.45)), tube((0, 2, 6), (0, 3.4, 8), 1.7, 1.25)], 0.7), plain),
            (smooth_union([tube((0, 5, 8.1), (0, 5.9, 7.8), 0.46, 0.34), tube((0, 5.9, 7.8), (0, 6.2, 7.3), 0.3, 0.12)], 0.1), flat("#1c1a1a")), *eyes(0.98, 4.55, 8.5, 0.42),
            *[(ell((s * 0.92, 4.2, 9.3), (0.3, 0.68, 0.28)), flat("#dc3420")) for s in (-1, 1)]]  # the comb
    return parts + shifted(head, *head_at(frame, 0.8, 4))


# ------------------------------------------------- the other forest animals
# Their colours are those the game's earlier models had in src/models.js. Their likeness is from general knowledge, unchecked.
def beana(frame):
    """A dog, tan with a paler chest and muzzle and dark hanging ears. Its tail stands up and wags."""
    return canine(frame, PLAIN_DOG)


def njoammil(frame):
    """A mountain hare, grey-white: long hind feet, a white scut, and long ears with dark tips."""
    hop = hop_of(frame)
    stretch = 0 if hop is None else np.sin(2 * np.pi * hop)  # long as it takes off, and gathered under itself as it lands
    reach, back = 1.7 * stretch, 2.9 * stretch if stretch > 0 else 1.6 * stretch
    up = 0.6 * abs(stretch)
    parts = []
    grey = lambda p: hair(p, "#cdc8ba", 0.16, 0.14)
    for s in (-1, 1):
        parts.append((smooth_union([ell((s * 2.2, -3, 3.5 + up), (1.35, 2.7, 2.7)), tube((s * 2.4, -4.4 - back * 0.5, 1.6 + up * 0.5), (s * 2.3, -1.2 - back * 1.5, 0.75), 0.75, 0.7), ell((s * 2.3, 0.1 - back * 1.5, 0.62), (0.78, 1.5, 0.6))], 0.7),
                      lambda p: mix(tone("#f2eee4")(p), grey(p), np.clip((p[:, 2] - 1.2) / 0.8, 0, 1))))
        parts.append((smooth_union([tube((s * 1.2, 3, 5), (s * 1.15, 3.8 + reach, 1), 0.85, 0.5), ell((s * 1.15, 4.3 + reach, 0.55), (0.6, 0.95, 0.5))], 0.4), lambda p: mix(tone("#f2eee4")(p), grey(p), np.clip((p[:, 2] - 1.4) / 0.8, 0, 1))))
    parts.append((fur(smooth_union([ell((0, -2, 5.9), (2.7, 4, 3.5)), ell((0, 2, 6.4), (2.2, 3, 2.7)), tube((0, 3, 7), (0, 4.4, 8.6), 1.9, 1.6)], 1.4), 0.3, 1.4, 3), lambda p: mix(grey(p), np.tile(colour("#f8f5ec"), (len(p), 1)), np.clip((4.9 - p[:, 2] + np.clip(p[:, 1] - 3, 0, 3) * 0.6) / 0.8, 0, 1))))
    parts.append((fur(ell((0, -6.1, 6.2), (1.35, 1.25, 1.5)), 0.3, 1.8, 7), flat("#fdfaf2")))
    parts.append((smooth_union([ell((0, 5, 9.8), (1.9, 2.3, 1.95)), ell((0, 6.9, 9.2), (1.15, 1.15, 1)), ell((1.1, 5.5, 9), (1, 1.3, 1)), ell((-1.1, 5.5, 9), (1, 1.3, 1))], 0.6), lambda p: mix(hair(p, "#d2ccbd", 0.12, 0.1), tone("#f8f5ec")(p), np.clip((9 - p[:, 2] + np.clip(p[:, 1] - 6.4, 0, 2) * 0.5) / 0.4, 0, 1))))
    parts.append((ell((0, 7.95, 9.5), (0.42, 0.3, 0.32)), flat("#d98a94")))
    parts += eyes(1.42, 6, 10.3, 0.66)
    parts += [ear(s, (0.8, 4.3, 11), 7, 1.05, "#22222c", "#d2ccbd", "#efc4c8", turn=10, lean=0.1, tip=5.8, round_top=True, tilt=0.22) for s in (-1, 1)]
    return parts


def oarri(frame):
    """A red squirrel: rusty red, a white front, tufted ears, and a great bushy tail standing clear of the back in an S."""
    rise, hop = 0, hop_of(frame)
    parts = []
    for s in (-1, 1):
        parts.append((smooth_union([ell((s * 1.75, -0.6, 2.4), (1.15, 2.1, 2.1)), ell((s * 1.6, 1.6, 0.6), (0.75, 1.7, 0.55))], 0.6), lambda p: mix(tone("#7a3a1c")(p), hair(p, "#b0552a"), np.clip((p[:, 2] - 1) / 0.6, 0, 1))))
        parts.append((smooth_union([tube((s * 1.35, 1.8, 8 + rise), (s * 1.3, 3.4, 6.7 + rise), 0.62, 0.46), tube((s * 1.3, 3.4, 6.7 + rise), (s * 0.5, 4.2, 7.3 + rise), 0.44, 0.36)], 0.2), shaded_fur("#8a4320", 0.16)))
    def coat(p):
        return mix(hair(p, "#b0552a"), np.tile(colour("#faf3e4"), (len(p), 1)), np.clip((p[:, 1] - 1.2 - np.abs(p[:, 0]) * 0.55) / 0.35, 0, 1))
    parts.append((fur(smooth_union([ell((0, -0.6, 3.8), (2.2, 2.7, 3.2)), ell((0, 0.9, 7.2 + rise), (1.75, 1.8, 2.9))], 1.2), 0.18, 1.8, 3), coat))
    if hop is None:
        parts.append((ell((0, 4.4, 7.7), (0.72, 0.6, 0.8)), flat("#8a5a2e")))  # a cone or a nut between the paws
    parts.append((smooth_union([ell((0, 1.9, 11.4 + rise), (1.95, 2.1, 1.85)), tube((0, 3.4, 11 + rise), (0, 4.5, 10.7 + rise), 0.95, 0.62), ell((1, 2.9, 10.7 + rise), (0.9, 1.1, 0.85)), ell((-1, 2.9, 10.7 + rise), (0.9, 1.1, 0.85))], 0.5),
                  lambda p: mix(hair(p, "#bd6030"), tone("#faf3e4")(p), np.clip((10.6 + rise - p[:, 2] + np.clip(p[:, 1] - 3, 0, 2) * 0.2) / 0.3, 0, 1))))
    parts.append((ell((0, 5.1, 10.95 + rise), (0.36, 0.28, 0.3)), flat("#22222c")))
    parts += eyes(1.32, 3, 11.8 + rise, 0.64)
    for s in (-1, 1):
        parts.append(ear(s, (1.15, 1.4, 12.7 + rise), 2, 0.85, "#7a3a1c", "#a04e26", "#e8c0a0", thick=0.24))
        parts.append((tube((s * 1.5, 1.3, 14.2 + rise), (s * 1.8, 0.9, 16.4 + rise), 0.42, 0.1), flat("#6e3218")))
    swing = tail_swing(frame, 2)
    tail = fur(smooth_union([tube((0, -2.6, 1.6), (swing * 0.3, -5.6, 3.2), 0.8, 2), tube((swing * 0.3, -5.6, 3.2), (swing * 0.8, -6.4, 9.5), 2.1, 2.5), tube((swing * 0.8, -6.4, 9.5), (swing, -7, 13.4), 2.5, 1.7), tube((swing, -7, 13.4), (swing, -9.4, 14.6), 1.7, 0.4)], 1), 0.55, 1.4, 5)
    parts.append((tail, lambda p: mix(hair(p, "#c86a32", 0.3), tone("#e39a5c")(p), np.clip((np.abs(p[:, 0] - swing * 0.7) - 1.3) / 1.2, 0, 1) * 0.7)))
    return parts


def cuoppu(frame):
    """A frog: bright above with dark spots, pale below, and big bulging eyes."""
    hop = hop_of(frame)
    back = 0 if hop is None else 3.2 * max(0.0, np.sin(np.pi * min(1.0, hop * 1.25)))  # the hind legs push off, trail and are drawn in again
    skin = lambda p: np.where((value_noise(p[:, 0] * 1.1, p[:, 1] * 1.1) > 0.68)[..., None], colour("#23632c"), mix(np.tile(colour("#44a64e"), (len(p), 1)), np.tile(colour("#dcecb4"), (len(p), 1)), np.clip((2.7 - p[:, 2]) / 0.7, 0, 1)))
    parts = []
    for s in (-1, 1):
        parts.append((smooth_union([ell((s * 4.6, -2 - back, 2.1), (2, 3.6, 1.7)), ell((s * 5.5, 1 - back * 2, 0.6), (1.5, 2.6, 0.55))], 0.7), skin))
        parts.append((tube((s * 3, 3.5, 2.5), (s * 4, 5.6, 0.7), 0.8, 0.65), skin))
        parts.append((ell((s * 4.2, 6.2, 0.45), (1.2, 1, 0.4)), skin))
    parts.append((smooth_union([ell((0, -0.5, 3.6), (4.6, 5, 3.1)), ell((0, 3.5, 4.5), (3.5, 3, 2.5))], 1.4), skin))
    for s in (-1, 1):
        parts.append((ell((s * 2.1, 3.3, 7), (1.5, 1.5, 1.35)), flat("#62b85f")))
        parts.append((ell((s * 2.3, 4.1, 7.25), (0.92, 0.86, 0.85)), flat("#e6c64a")))
        parts.append((ell((s * 2.42, 4.62, 7.35), (0.5, 0.42, 0.34)), flat("#141216")))
    parts.append((tube((-2.2, 6.1, 3.7), (2.2, 6.1, 3.7), 0.12, 0.12), flat("#23632c")))
    return parts


def sahpan(frame):
    """A mouse, grey with a paler belly: big round pink ears and a long thin pink tail."""
    parts = walkers((1.1, 2), 1.5, 0.8, 0.5, 0.36, (0.5, 0.7, 0.3), "#7a7a84", "#d9a0a8")
    parts.append((fur(smooth_union([ell((0, -0.5, 2.9), (2.4, 4.2, 2.6)), tube((0, 2.5, 3.5), (0, 6.3, 2.6), 2, 0.75)], 1.2), 0.25, 2.2, 3), lambda p: mix(np.tile(colour("#92929b"), (len(p), 1)), np.tile(colour("#d8d6d2"), (len(p), 1)), np.clip((1.9 - p[:, 2]) / 0.7, 0, 1)) * (0.86 + strands(p)[..., None] * 0.3)))
    parts.append((ell((0, 7, 2.6), (0.5, 0.38, 0.42)), flat("#d9798a")))
    parts += eyes(1.15, 4.4, 3.75, 0.56)
    for s in (-1, 1):
        parts.append(ear(s, (1.35, 2.9, 4.5), 2.7, 1.55, "#8d8a92", "#a9a0a4", "#ecb4bb", round_top=True, thick=0.24, tip=9))
    swing = tail_swing(frame, 2.4)
    parts.append((smooth_union([tube((0, -4.5, 2.2), (swing * 0.6 + 1, -8, 1.2), 0.42, 0.3), tube((swing * 0.6 + 1, -8, 1.2), (swing - 0.5, -11, 1.8), 0.3, 0.2)], 0.2), flat("#d9a0a8")))
    return parts


def gahttu(frame):
    """A grey tabby cat, with dark stripes, green eyes, white paws and chest, and a long tail held up."""
    def tabby(p):
        stripe = np.abs(((p[:, 1] + 0.5 * value_noise(p[:, 0] * 0.8, p[:, 2] * 0.8) + 40) % 2.5) - 1.25) < 0.4
        out = np.where((stripe & (p[:, 2] > 5.6))[..., None], colour("#56555f"), colour("#96959c"))
        out = mix(out, np.tile(colour("#f1ede4"), (len(p), 1)), np.clip((5.3 - p[:, 2] + np.clip(p[:, 1] - 4, 0, 3) * 0.9) / 0.5, 0, 1))
        return out * (0.93 + strands(p)[..., None] * 0.14)
    def leg_paint(p):
        ring = np.abs(((p[:, 2] + 40) % 1.6) - 0.8) < 0.24
        out = np.where((ring & (p[:, 2] > 2))[..., None], colour("#6a6972"), colour("#96959c"))
        return np.where((p[:, 2] < 1.5)[..., None], colour("#f1ede4"), out)
    parts = limbs((1.25, 3.5), (1.4, 3.4), 5.6, 1.4, 0.48, leg_paint, (0.62, 0.8, 0.44), "#f1ede4")
    parts.append((fur(smooth_union([ell((0, 0, 6.6), (1.95, 5.2, 2.05)), ell((0, 3.4, 6.9), (1.95, 2.2, 2.35)), ell((0, -3.4, 6.7), (2.05, 2.3, 2.25)), tube((0, 4, 7.8), (0, 5.6, 9.2), 1.7, 1.5)], 1.2), 0.2, 1.6, 3), tabby))
    swing = tail_swing(frame, 2.8)
    if frame == 12:
        tail = smooth_union([tube((0, -5, 6.4), (1.5, -8.6, 5), 0.62, 0.66), tube((1.5, -8.6, 5), (4.5, -10.6, 4.6), 0.66, 0.45)], 0.5)
    else:
        tail = smooth_union([tube((0, -5, 7.6), (swing * 0.2, -7.6, 9.2), 0.62, 0.66), tube((swing * 0.2, -7.6, 9.2), (swing * 0.6, -8.6, 13), 0.66, 0.64), tube((swing * 0.6, -8.6, 13), (swing, -7.2, 16.4), 0.64, 0.4)], 0.5)
    parts.append((tail, lambda p: np.where(((np.abs(((p[:, 2] + 40) % 2) - 1) < 0.36) | (p[:, 2] > 15.4))[..., None], colour("#4f4f59"), colour("#96959c"))))
    head_from = len(parts)
    def face(p):
        side = np.abs(p[:, 0])
        out = np.where(((np.abs(((side + 40) % 1.1) - 0.1) < 0.2) & (p[:, 2] > 11) & (p[:, 1] > 5.6))[..., None], colour("#56555f"), colour("#96959c"))  # the lines up the forehead
        out = np.where(((side > 1.9) & (np.abs(((p[:, 2] + 40) % 1.1) - 0.55) < 0.17))[..., None], colour("#5f5e68"), out)  # and over the cheeks
        return mix(out, np.tile(colour("#f6f2ea"), (len(p), 1)), np.clip((9.75 - p[:, 2] - np.clip(side - 1.2, 0, 2) * 0.8) / 0.3, 0, 1) * (p[:, 1] > 6.6))
    parts.append((smooth_union([ell((0, 6.2, 10.1), (2.35, 2.05, 2)), ell((-0.5, 7.9, 9.25), (0.8, 0.8, 0.68)), ell((0.5, 7.9, 9.25), (0.8, 0.8, 0.68)), ell((0, 6.4, 9.3), (2.45, 1.6, 1.3))], 0.4), face))
    parts.append((ell((0, 8.65, 9.72), (0.36, 0.26, 0.27)), flat("#d98a94")))
    parts += eyes(1.15, 7.65, 10.5, 0.62, "#58b04e")
    parts += [ear(s, (1.45, 6, 11.5), 2.7, 1.25, "#6e6e78", "#7d7c86", "#ecbcc2", turn=14) for s in (-1, 1)]
    return parts[:head_from] + grow(parts[head_from:], (0, 5.4, 9), 1.1)


def savza(frame):
    """A sheep: curly white wool, and a dark face and legs."""
    parts = limbs((1.9, 3.5), (2, 3.5), 5.4, 1.2, 0.56, shaded_fur("#3a3a48", 0.16), (0.7, 0.92, 0.5), "#24242f", hoof=True, bend=0.8)
    bumps = [(2.6, 3, 9.8), (-2.6, 3, 9.8), (2.6, -3, 9.8), (-2.6, -3, 9.8), (0, 0, 11.2), (3.6, 0, 7.6), (-3.6, 0, 7.6), (0, 4.4, 9.6), (0, -4.8, 9.6), (3, 3.6, 6.8), (-3, 3.6, 6.8), (3, -3.8, 6.8), (-3, -3.8, 6.8)]
    wool = fur(smooth_union([ell((0, 0, 7.8), (4, 6, 4))] + [ell(at, (2, 2, 1.9)) for at in bumps], 0.55), 0.8, 1.2, 3)
    parts.append((wool, lambda p: mix(np.tile(colour("#d9d3c4"), (len(p), 1)), np.tile(colour("#f8f5ec"), (len(p), 1)), np.clip((p[:, 2] - 4.5) / 3, 0, 1)) * (0.9 + noise3(p, 1.8, 5)[..., None] * 0.2)))
    parts.append((fur(ell((tail_swing(frame, 1.1), -6.9, 8.2), (1.1, 1.1, 1.6)), 0.4, 1.6, 4), flat("#f6f3e8")))
    head_from = len(parts)
    parts.append((smooth_union([ell((0, 6.8, 9.6), (1.75, 2.1, 1.95)), tube((0, 7.8, 9), (0, 9.8, 7.9), 1.4, 1.02)], 0.7), shaded_fur("#3e3e4c", 0.14)))
    parts += [(ell((s * 0.42, 10.7, 8.15), (0.22, 0.16, 0.2)), flat("#1c1c26")) for s in (-1, 1)]
    parts.append((fur(smooth_union([ell((0, 5.8, 11.6), (1.6, 1.5, 1.1)), ell((0.9, 6.6, 11.3), (0.9, 0.9, 0.8)), ell((-0.9, 6.6, 11.3), (0.9, 0.9, 0.8))], 0.4), 0.5, 1.6, 7), flat("#fbf8ee")))
    parts += eyes(1.35, 8, 10.05, 0.58, "#d0a83c")
    parts += [(smooth_union([tube((s * 1.5, 6.4, 10.5), (s * 2.8, 6.2, 10.3), 0.42, 0.78), tube((s * 2.8, 6.2, 10.3), (s * 4, 6, 9.6), 0.78, 0.15)], 0.3),
               lambda p: np.where(((p[:, 1] > 6.6) & (np.abs(p[:, 0]) > 2.1))[..., None], colour("#8a7378"), colour("#3a3a48"))) for s in (-1, 1)]
    return parts[:head_from] + grow(parts[head_from:], (0, 5.6, 9), 1.12)


def gussa(frame):
    """A cow: white with brown patches, a pink muzzle and udder, short horns and a long tail with a dark tuft."""
    def hide(p):
        patch = np.sin(p[:, 0] * 0.6 + p[:, 1] * 0.5) + np.sin(p[:, 1] * 0.7 - p[:, 2] * 0.6) + (noise3(p, 0.5, 3) - 0.5) * 1.1 > 0.6
        return np.where(patch[..., None], colour("#6b4632"), colour("#f1ede3")) * (0.95 + strands(p)[..., None] * 0.1)
    def leg_paint(p):
        return np.where((p[:, 2] > 7.2)[..., None], hide(p), colour("#e9e4d8"))
    parts = limbs((2.7, 6.2), (2.8, 6.3), 9.6, 2.6, 0.86, leg_paint, (1.12, 1.4, 0.8), "#3a2f26", hoof=True, bend=0.9)
    parts.append((smooth_union([ell((0, -3.6, 6.9), (2, 2.3, 1.6))] + [tube((s * 0.9, y, 6), (s * 1, y, 4.7), 0.42, 0.3) for s in (-1, 1) for y in (-2.9, -4.5)], 0.4), flat("#eda7a7")))
    parts.append((smooth_union([ell((0, -0.5, 11.4), (4.3, 8.6, 4.5)), ell((0, 5.6, 11.5), (3.8, 3.8, 4.7)), ell((0, -6.4, 12), (4.1, 3.4, 4.1)), tube((0, 7, 12.6), (0, 10, 14.4), 2.9, 2.2)], 1.6), hide))
    swing = tail_swing(frame, 3.2)
    parts.append((tube((0, -9.2, 14.4), (swing, -10.5, 6.6), 0.46, 0.32), flat("#6b4632")))
    parts.append((fur(ell((swing * 1.03, -10.6, 5.4), (0.9, 0.9, 1.8)), 0.4, 2, 3), flat("#3f2a1f")))
    head_from = len(parts)
    def face(p):
        side = np.abs(p[:, 0])
        out = np.where(((p[:, 1] < 13.2) & (side > 0.95))[..., None], colour("#6b4632"), colour("#f4f0e6"))  # a white blaze between brown cheeks
        return mix(out, np.tile(colour("#eeb0ae"), (len(p), 1)), np.clip((p[:, 1] - 14) / 0.4, 0, 1))
    parts.append((smooth_union([ell((0, 10.6, 14.6), (2.35, 2.6, 2.5)), tube((0, 11.8, 14), (0, 15, 12.5), 2, 1.55), ell((0, 15.2, 12.4), (1.85, 1.2, 1.35))], 0.8), face))
    parts += [(ell((s * 0.85, 16.25, 12.75), (0.38, 0.26, 0.34)), flat("#5a2f34")) for s in (-1, 1)]
    parts += eyes(1.8, 12.1, 15.3, 0.7)
    for s in (-1, 1):
        parts.append((smooth_union([tube((s * 2, 9.6, 15.9), (s * 3.4, 9.4, 15.8), 0.6, 0.98), tube((s * 3.4, 9.4, 15.8), (s * 5, 9.2, 15.2), 0.98, 0.2)], 0.3),
                      lambda p: np.where(((p[:, 1] > 9.8) & (np.abs(p[:, 0]) > 2.7))[..., None], colour("#e6aaa6"), colour("#6b4632"))))
        parts.append((smooth_union([tube((s * 1.3, 9.6, 16.8), (s * 2.7, 9.6, 17.9), 0.52, 0.42), tube((s * 2.7, 9.6, 17.9), (s * 3, 10.1, 19.5), 0.42, 0.12)], 0.3),
                      lambda p: mix(tone("#e2d3ae")(p), tone("#5a4a38")(p), np.clip((p[:, 2] - 18.7) / 0.5, 0, 1))))
    return parts[:head_from] + grow(parts[head_from:], (0, 9.5, 14), 1.08)


def spiidni(frame):
    """A pig: pink, with a broad snout, flopping ears and a curly tail."""
    skin = lambda p: mix(tone("#e39a9c")(p), tone("#f2b3b0")(p), np.clip((p[:, 2] - 4) / 4, 0, 1)) * (0.97 + value_noise(p[:, 0] * 1.5, p[:, 1] * 1.5)[..., None] * 0.06)
    parts = limbs((1.75, 3.7), (1.85, 3.7), 5, 1.6, 0.66, skin, (0.78, 0.9, 0.5), "#7a5050", hoof=True, bend=0.8)
    parts.append((smooth_union([ell((0, -0.4, 6.9), (3.5, 6.2, 3.45)), ell((0, 4, 7.1), (3, 3, 3.2)), ell((0, -4, 7.1), (3.3, 3, 3.3))], 1.6), skin))
    swing = tail_swing(frame, 1.2)
    curl = [(0, -6.6, 8.6), (1.1, -7.6, 9), (1.2, -8.2, 10.1), (0, -8.3, 10.7), (-0.8, -8, 9.9), (0.1, -8.6, 9.3)]
    parts.append((smooth_union([tube((a[0] + swing * k / 5, a[1], a[2]), (b[0] + swing * (k + 1) / 5, b[1], b[2]), 0.36, 0.33) for k, (a, b) in enumerate(zip(curl, curl[1:]))], 0.12), flat("#d98a8e")))
    head_from = len(parts)
    parts.append((smooth_union([ell((0, 6.9, 7.9), (2.55, 2.5, 2.45)), tube((0, 8.6, 7.4), (0, 10.4, 7), 1.6, 1.3), ell((1.4, 7.4, 6.8), (1.2, 1.4, 1.3)), ell((-1.4, 7.4, 6.8), (1.2, 1.4, 1.3))], 0.7), skin))
    parts.append((ell((0, 11.6, 7.1), (1.5, 0.5, 1.25)), flat("#e0868f")))
    parts += [(ell((s * 0.55, 12.03, 7.15), (0.3, 0.2, 0.42)), flat("#8e4a55")) for s in (-1, 1)]
    parts += eyes(1.35, 8.75, 8.75, 0.55)
    # Ears that stand and then fold forwards over the brow.
    parts += [(smooth_union([tube((s * 1.6, 6.4, 9.7), (s * 2.5, 6.8, 11.2), 0.85, 0.85), tube((s * 2.5, 6.8, 11.2), (s * 2.9, 8.9, 10.5), 0.85, 0.15)], 0.3), lambda p: np.where((p[:, 1] > 7.2)[..., None], colour("#e0909a"), colour("#eaa3a3"))) for s in (-1, 1)]
    return parts[:head_from] + grow(parts[head_from:], (0, 5.5, 7.4), 1.06)


def goahppil(frame):
    """A capercaillie hen: mottled brown, a rusty breast, and a barred rounded tail."""
    feathers = speckled(["#5a4530", "#7a5c3e", "#9c7650", "#b78f62"])
    parts = [] if frame in AIR else bird_legs(1.4, 4, "#8a7660")
    def coat(p):
        rust = np.tile(colour("#cd8240"), (len(p), 1)) * np.where((((p[:, 2] * 1.1 + np.abs(p[:, 0]) * 0.4) % 1.3) < 0.26)[..., None], 0.78, 1)
        return mix(feathers(p), rust, np.clip((p[:, 1] - 3 - np.abs(p[:, 0]) * 0.3) / 0.7, 0, 1))
    parts.append((smooth_union([ell((0, -0.9, 8.2), (4.1, 6.6, 4.4)), ell((0, 3.2, 8.9), (3.5, 3.2, 3.8))], 1.6), coat))
    parts.append((smooth_union([tube((0, -6, 8.6), (c, -11.2 + abs(c) * 0.35, 7.6), 1, 0.75) for c in (-2, -0.7, 0.7, 2)], 0.4), lambda p: np.where((np.abs(((p[:, 1] + 40) % 1.5) - 0.75) < 0.26)[..., None], colour("#3a2c1e"), colour("#8d6b46"))))
    parts += bird_wings(frame, 3.9, -1.2, 9.2, 12, speckled(["#5a4530", "#7a5c3e", "#94724c"]), (0.8, 4.8, 2.6))
    head = [(smooth_union([tube((0, 4.2, 11), (0, 6, 14.8), 2.1, 1.35), ell((0, 6.5, 15.7), (1.65, 2, 1.6))], 0.8), lambda p: mix(tone("#cd8240")(p), speckled(["#7a5c3e", "#9c7650", "#b78f62"])(p), np.clip((p[:, 2] - 13) / 1.2, 0, 1))),
            (smooth_union([tube((0, 8, 15.7), (0, 9.2, 15.4), 0.62, 0.42), tube((0, 9.2, 15.4), (0, 9.6, 14.7), 0.36, 0.14)], 0.15), flat("#d9c9a4")), *eyes(1.15, 7.4, 16.2, 0.5),
            *[(ell((s * 1.1, 7, 17), (0.34, 0.7, 0.26)), flat("#d13a30")) for s in (-1, 1)]]
    return parts + shifted(head, *head_at(frame, 2, 8))


def corvid(frame, body, wing, size_of_beak, beard):
    """A raven or a crow: sleek, with a strong beak, a rounded head on a short neck and long folded wings."""
    parts = [] if frame in AIR else bird_legs(1.3, 4.2, "#1c1c24")
    parts.append((smooth_union([ell((0, -0.8, 8), (3, 6, 3.4)), ell((0, 3, 8.8), (2.7, 3, 3.2)), tube((0, 3.6, 9.4), (0, 5.8, 11.6), 2.4, 2)], 1.4), body))
    parts.append((smooth_union([tube((0, -5.4, 8.2), (c, -12.4 + abs(c) * 0.9, 7.2), 1, 0.55) for c in (-1.3, 0, 1.3)], 0.4), wing))
    parts += bird_wings(frame, 2.95, -1.4, 9, 13, wing, (0.72, 5, 2.4))
    b = size_of_beak
    head = [(smooth_union([ell((0, 6.4, 12.6), (2, 2.4, 2)), tube((0, 5.4, 11.6), (0, 6.4, 12.4), 2, 1.9)] + ([tube((0, 6.2, 11), (0, 7.2, 9.6), 1.3, 0.4)] if beard else []), 0.6), wing),
            (smooth_union([tube((0, 8, 12.8), (0, 8.4 + 2.6 * b, 12.6), 0.95 * b, 0.62 * b), tube((0, 8.4 + 2.6 * b, 12.6), (0, 8.7 + 3.6 * b, 11.7), 0.56 * b, 0.12)], 0.3), flat("#17171e")), *eyes(1.4, 7.6, 13.2, 0.52, "#5a4a3c")]
    return parts + shifted(head, *head_at(frame, 1.5, 7.4))


def garanas(frame):
    """A raven: all black with a blue sheen, a heavy beak and a wedge of a tail."""
    sheen = lambda p: np.tile(colour("#2b2b37"), (len(p), 1)) * (0.88 + value_noise(p[:, 0] * 1.8 + p[:, 2], p[:, 1] * 1.8)[..., None] * 0.24) + np.array([2, 6, 20]) * np.clip((p[:, 2] - 8.6) / 2.4, 0, 1)[..., None]
    return corvid(frame, sheen, sheen, 1.12, True)


def njukca(frame):
    """A whooper swan: white and long-necked, its beak yellow with a black tip, and dark feet."""
    white = lambda p: mix(tone("#dedcd8")(p), tone("#fbf9f2")(p), np.clip((p[:, 2] - 4) / 3, 0, 1))
    parts = [] if frame in AIR else bird_legs(1.7, 4, "#2b2b3a")
    parts.append((smooth_union([ell((0, -1.8, 7.6), (4.3, 7.4, 4.1)), ell((0, 3, 7.8), (3.6, 3.4, 3.7)), tube((0, -8, 8.6), (0, -11.4, 9.8), 1.8, 0.5)], 1.6), white))
    parts += bird_wings(frame, 4.1, -2.6, 9, 13, white, (0.85, 5.8, 2.9))
    head = [(smooth_union([tube((0, 4.4, 9.2), (0, 6.8, 12.6), 2.3, 1.4), tube((0, 6.8, 12.6), (0, 6.2, 17), 1.35, 1.12), tube((0, 6.2, 17), (0, 6.3, 21), 1.1, 1.1), ell((0, 7.1, 22), (1.45, 2.1, 1.4))], 0.9), white),
            (tube((0, 8.7, 21.9), (0, 10.8, 21.2), 0.92, 0.62), flat("#f2c14e")), (smooth_union([tube((0, 10.7, 21.3), (0, 12.2, 20.8), 0.62, 0.42)], 0.1), flat("#1e1e24")), *eyes(1.05, 8.2, 22.4, 0.46)]
    return parts + shifted(head, *head_at(frame, 2, 6))


def goaskin(frame):
    """A golden eagle: big and dark brown with a golden nape, feathered legs, a heavy brow, and a hooked beak, yellow at the root and dark
    at the tip."""
    brown = speckled(["#4a301d", "#5c3f27", "#6b4a2c", "#7a5735"])
    parts = []
    if frame not in AIR:
        for s in (-1, 1):
            parts.append((fur(tube((s * 1.9, 0.2, 7), (s * 1.9, 0.6, 2), 2.1, 0.95), 0.25, 2, 3), lambda p: brown(p) * 0.92))
            toes = [tube((s * 1.9, 0.7, 0.8), (s * 1.9 + c, 3 - abs(c) * 0.3, 0.55), 0.62, 0.44) for c in (-1.1, 0, 1.1)] + [tube((s * 1.9, 0.7, 0.8), (s * 1.9, -1, 0.5), 0.55, 0.36)]
            parts.append((smooth_union(toes, 0.2), flat("#ecc03e")))
            parts += [(tube((s * 1.9 + c, 3.2 - abs(c) * 0.3, 0.6), (s * 1.9 + c, 4.1 - abs(c) * 0.3, 0.1), 0.28, 0.08), flat("#1e1a18")) for c in (-1.1, 0, 1.1)]
    parts.append((smooth_union([ell((0, 1.6, 12.6), (3.9, 3.9, 4.8)), ell((0, -2, 10), (3.6, 5, 4.1)), tube((0, 2.4, 14.6), (0, 4, 17.6), 3, 2.1)], 1.8), brown))
    parts.append((smooth_union([tube((0, -5.5, 8.6), (c, -11.6 + abs(c) * 0.4, 5), 1.2, 0.85) for c in (-1.8, -0.6, 0.6, 1.8)], 0.4), lambda p: np.where((p[:, 1] < -10)[..., None], colour("#2f1f12"), colour("#6f5537"))))
    parts += bird_wings(frame, 3.9, -0.8, 12.4, 18, speckled(["#3a2616", "#4f341f", "#664628"]), (0.95, 5.6, 4))
    gold = lambda p: mix(np.tile(colour("#c8954c"), (len(p), 1)), brown(p), np.clip((p[:, 1] - 5.6) / 1.4, 0, 1) * 0.6) * np.where((((p[:, 2] * 1.3 + np.abs(p[:, 0])) % 1.2) < 0.3)[..., None], 0.84, 1)
    head = [(smooth_union([ell((0, 4.9, 19.2), (2.1, 2.6, 2)), tube((0, 3, 16.4), (0, 4.4, 18.6), 2.5, 2)], 0.8), gold),
            (tube((0, 7, 19.2), (0, 8, 19.2), 1, 0.92), flat("#ecc03e")),
            (smooth_union([tube((0, 8, 19.2), (0, 9.2, 18.8), 0.9, 0.66), tube((0, 9.2, 18.8), (0, 9.7, 17.3), 0.62, 0.14)], 0.25), flat("#33302f")),
            *eyes(1.35, 6.4, 19.8, 0.58, "#d8922e"),
            *[(tube((s * 0.9, 7.1, 20.55), (s * 1.75, 5.2, 20.75), 0.34, 0.42), flat("#7a5735")) for s in (-1, 1)]]
    return parts + shifted(head, *head_at(frame, 1.5, 8))


def owl(frame, body, face, wing, foot, tufts=None, disc=None):
    """An owl: egg-shaped, its big round head running into the body, its eyes forward in a face like a plate."""
    parts = []
    if frame not in AIR:
        for s in (-1, 1):
            parts.append((smooth_union([ell((s * 1.6, 1.3, 0.9), (1.3, 1.5, 0.9))] + [tube((s * 1.6 + c, 2, 0.6), (s * 1.6 + c, 3.2, 0.45), 0.5, 0.36) for c in (-0.7, 0, 0.7)], 0.25), flat(foot)))
    parts.append((smooth_union([ell((0, -0.2, 7.6), (4.5, 4.1, 6.4)), ell((0, 0.2, 15), (4.4, 3.9, 3.7))], 1.6), lambda p: np.where((p[:, 2] > 12.4)[..., None], face(p), body(p))))
    parts.append((smooth_union([tube((0, -3, 4.4), (c, -5.8, 1.9), 1.2, 0.8) for c in (-1, 1)], 0.4), wing))
    parts += bird_wings(frame, 4.3, -0.6, 8.4, 11.5, wing, (0.85, 3.5, 4.4))
    for s in (-1, 1):
        if disc:
            parts.append((ell((s * 1.75, 3.05, 15.1), (2, 1.05, 2.2)), lambda p, c=np.array((s * 1.75, 15.1)): np.where((np.hypot(p[:, 0] - c[0], p[:, 2] - c[1]) > 1.7)[..., None], colour(disc[1]), colour(disc[0]))))
        at = np.array((s * 1.72, 4 if disc else 3.5, 15.4))
        parts.append((ell(at, (1.12, 0.55, 1.12)), lambda p, c=at: np.where((np.hypot(p[:, 0] - c[0], p[:, 2] - c[2]) < 0.62)[..., None], colour("#17141a"), np.where((np.hypot(p[:, 0] - c[0], p[:, 2] - c[2]) > 1)[..., None], colour("#2a221c"), colour("#f4c23a")))))
        parts.append((ell(at + np.array((0.3, 0.5, 0.36)), (0.24, 0.2, 0.24)), flat("#fffaf0")))
        if tufts:
            parts.append(ear(s, (2.6, 0.4, 17.4), 3.2, 1.1, tufts, tufts, tufts, lean=0.3, thick=0.4))
    parts.append((smooth_union([tube((0, 4, 14.7), (0, 4.7, 13.9), 0.55, 0.42), tube((0, 4.7, 13.9), (0, 4.6, 13), 0.4, 0.12)], 0.15), flat("#2f2f3a" if not tufts else "#caa04a")))
    return parts


def jievjaskuolfi(frame):
    """A snowy owl: egg-shaped, the head running into the body, white with fine dark bars, no ear tufts and yellow eyes."""
    def barred(p):
        bar = (np.abs(((p[:, 2] + 40) % 2) - 1) < 0.24) & (np.sin(p[:, 0] * 2.1 + p[:, 2] + np.floor(p[:, 2] / 2) * 1.7) > 0.1)
        return np.where(bar[..., None], colour("#77767f"), colour("#faf7ee"))
    return owl(frame, barred, tone("#fdfaf2"), barred, "#f3efe4")


def skuolfi(frame):
    """An owl, brown and streaked, with a pale face, tufts like ears and yellow eyes."""
    back = speckled(["#6b5338", "#7d6244", "#8f7250"])
    def front(p):
        streak = np.abs(((p[:, 0] + np.floor(p[:, 2] / 1.6) * 0.7 + 40) % 1.4) - 0.7) < 0.2
        return np.where((p[:, 1] < 1.2)[..., None], back(p), np.where(streak[..., None], colour("#7d6244"), colour("#ddc9a2")))
    return owl(frame, front, back, back, "#c9a56a", tufts="#5c462e", disc=("#e6d6b4", "#6b5338"))


def loddi(frame):
    """A small bird, blue above and rusty red on the breast: any little bird, not one kind."""
    blue = lambda p: np.tile(colour("#5389bb"), (len(p), 1)) * (0.94 + value_noise(p[:, 0] * 2 + p[:, 2], p[:, 1] * 2)[..., None] * 0.12)
    dark = lambda p: np.tile(colour("#3a658c"), (len(p), 1))
    parts = [] if frame in AIR else bird_legs(1, 3.4, "#7a5a3c")
    def coat(p):
        out = mix(blue(p), tone("#f4e8d6")(p), np.clip((4.4 - p[:, 2]) / 0.5, 0, 1))
        return np.where(((p[:, 1] > 1.2 + np.abs(p[:, 0]) * 0.35) & (p[:, 2] > 4.2))[..., None], colour("#e0683a"), out)
    parts.append((smooth_union([ell((0, -0.4, 6), (2.6, 3.9, 2.8)), ell((0, 1.6, 6.4), (2.4, 2.3, 2.6))], 1), coat))
    parts.append((smooth_union([tube((0, -3.4, 6.4), (c, -8, 7.4), 0.7, 0.45) for c in (-0.6, 0.6)], 0.3), dark))
    parts += bird_wings(frame, 2.4, -0.5, 6.6, 6.4, dark, (0.6, 2.7, 1.7))
    head = [(ell((0, 2.9, 9.4), (2.15, 2.2, 2.1)), lambda p: np.where(((p[:, 2] < 9 + (p[:, 1] - 3) * 0.1) & (p[:, 1] > 1.6))[..., None], colour("#e0683a"), blue(p))),
            (tube((0, 4.8, 9.3), (0, 6.5, 8.9), 0.56, 0.12), flat("#4a3a2c")), *eyes(1.42, 4.05, 9.85, 0.6)]
    return parts + shifted(head, *head_at(frame, 1.4, 3.6))


def vuonccis(frame):
    """A hen, white with a cream back, a red comb and wattles, and her tail held up."""
    white = lambda p: mix(tone("#e6dfcf")(p), tone("#fbf8ee")(p), np.clip((p[:, 2] - 4.5) / 2.5, 0, 1))
    parts = [] if frame in AIR else bird_legs(1.3, 3.8, "#e0a03a")
    parts.append((smooth_union([ell((0, -0.4, 6.8), (3.3, 4.5, 3.3)), ell((0, 2.4, 7.4), (2.8, 2.6, 3)), tube((0, 2.8, 8.4), (0, 4, 10.8), 2.2, 1.6)], 1.2), white))
    parts.append((smooth_union([tube((0, -3.4, 8), (c, -7.4 + abs(c) * 0.5, 12.2 - abs(c) * 0.5), 1.5, 0.7) for c in (-1.2, 0, 1.2)], 0.5), feathered(tone("#eee7d6"))))
    parts += bird_wings(frame, 3.1, -0.4, 7.4, 8, tone("#e9e1ce"), (0.7, 3, 2.1))
    head = [(smooth_union([ell((0, 4.4, 12.2), (1.6, 1.8, 1.65)), tube((0, 3.6, 10), (0, 4.2, 12), 1.75, 1.5)], 0.6), white),
            *[(ell((0, y, z), (0.36, 0.72, 0.95)), flat("#dc3a2e")) for y, z in ((3.2, 14.1), (4.3, 14.4), (5.3, 13.9))],
            *[(ell((s * 0.5, 5.9, 10.5), (0.36, 0.42, 0.85)), flat("#dc3a2e")) for s in (-1, 1)],
            (tube((0, 5.8, 12), (0, 7.5, 11.5), 0.62, 0.14), flat("#eeb444")), *eyes(1.15, 5.2, 12.6, 0.5)]
    return parts + shifted(head, *head_at(frame, 1.8, 5.2))


def beahceloddi(frame):
    """A capercaillie cock in display, after a photograph the user gave: dark, with a great fan of a tail raised behind him, a shining green
    breast, a white spot at the shoulder, a brown wing, a red brow, a pale beak and a shaggy beard."""
    parts = [] if frame in AIR else bird_legs(1.8, 5, "#6b5338")
    for angle in (-68, -50, -33, -17, 0, 17, 33, 50, 68):
        a = np.radians(angle)
        parts.append((tube((0, -5, 10), (np.sin(a) * 11, -9 + abs(np.sin(a)) * 2, 10 + np.cos(a) * 12), 0.9, 1.5), lambda p: np.where((np.hypot(p[:, 0], p[:, 2] - 10) > 9.5)[..., None], colour("#4d4d5c"), np.where((np.abs(((np.hypot(p[:, 0], p[:, 2] - 10) + 9) % 2.2) - 1.1) < 0.2)[..., None], colour("#5e5e68"), colour("#2b2b36")))))
    def body(p):
        out = np.where((p[:, 2] < 5.5)[..., None], colour("#23232c"), colour("#2f2f3a")) * (0.85 + value_noise(p[:, 0] * 2, p[:, 1] * 2)[..., None] * 0.35)
        breast = (p[:, 1] > 2.5) & (p[:, 2] > 8) & (p[:, 2] < 12.5)
        out[breast] = (np.tile(colour("#2f8a6a"), (len(p), 1)) * (0.75 + value_noise(p[:, 0] * 3, p[:, 2] * 3)[..., None] * 0.6))[breast]
        return out
    parts.append((fur(ell((0, 0, 9), (5, 6.5, 5.2)), 0.25, 2, 3), body))
    parts += bird_wings(frame, 4.5, -1.5, 10, 14, speckled(["#553a22", "#7a5433", "#94693f"]), (1, 4, 3.2))
    parts += [(ell((s * 5, 2, 11.4), (0.62, 0.9, 0.9)), flat("#f4f1e8")) for s in (-1, 1)]
    down = head_at(frame, 3, 11)
    head = [(smooth_union([tube((0, 3, 12), (0, 4.5, 19), 2.4, 1.7), ell((0, 5, 20.5), (2.1, 2.7, 2))], 0.8), lambda p: np.tile(colour("#33333f"), (len(p), 1)) * (0.85 + value_noise(p[:, 0] * 2.5, p[:, 2] * 2.5)[..., None] * 0.35)),
            *[(ell((s * 1.4, 5.9, 22), (0.6, 1.1, 0.5)), flat("#dc3a2e")) for s in (-1, 1)],
            (smooth_union([tube((0, 7.2, 20.8), (0, 8.8, 21), 0.9, 0.66), tube((0, 8.8, 21), (0, 9.7, 20.2), 0.6, 0.16)], 0.3), flat("#ece5cf")),
            (fur(tube((0, 5.6, 19), (0, 6, 16.5), 1.1, 0.4), 0.5, 2.4, 5), flat("#20202a")),
            *eyes(1.5, 6.6, 20.9, 0.5)]
    return parts + shifted(head, *down)


def beaiveloddi(frame):
    """A butterfly, orange and yellow with dark edges, its wings folding upwards from a thin body: frame 0 lies lowest and 2 is raised."""
    tilt = np.radians((14, 34, 60, 80, 60, 34)[frame - 40])  # opening and closing, the body rising and falling a little against them
    bob = (0, 0.2, 0.5, 0.7, 0.5, 0.2)[frame - 40]
    def wing_space(p, s):
        x = p[:, 0] * s
        return np.stack([x * np.cos(tilt) + (p[:, 2] - 0.6 - bob) * np.sin(tilt), p[:, 1], -x * np.sin(tilt) + (p[:, 2] - 0.6 - bob) * np.cos(tilt)], axis=1)
    def wing_field(p):
        ds = []
        for s in (-1, 1):
            q = wing_space(p, s)
            fore = ((q[:, 0] - 3.3) / 3.5) ** 2 + ((q[:, 1] - 1.5) / 2.9) ** 2 - 1
            hind = ((q[:, 0] - 2.4) / 2.6) ** 2 + ((q[:, 1] + 2) / 2.4) ** 2 - 1
            ds.append(np.maximum(np.minimum(fore, hind) * 1.4, np.abs(q[:, 2]) - 0.08))
        return np.minimum(*ds)
    def wing_paint(p):
        s = np.where(p[:, 0] >= 0, 1, -1)
        out = np.zeros((len(p), 3))
        for side in (-1, 1):
            chosen = s == side
            if not chosen.any():
                continue
            q = wing_space(p[chosen], side)
            fore = ((q[:, 0] - 3.3) / 3.5) ** 2 + ((q[:, 1] - 1.5) / 2.9) ** 2
            hind = ((q[:, 0] - 2.4) / 2.6) ** 2 + ((q[:, 1] + 2) / 2.4) ** 2
            ring = np.minimum(fore, hind)
            c = np.tile(colour("#ee8f2e"), (len(q), 1))
            c[q[:, 1] > 1.2] = colour("#f2c14e")
            c[ring > 0.68] = colour("#3a2214")
            spots = np.abs(((np.arctan2(q[:, 1] - 0.2, q[:, 0] - 2) + 7) % 0.5) - 0.25) < 0.09
            c[(ring > 0.76) & (ring < 0.92) & spots] = colour("#ffe680")
            c[((q[:, 0] - 3.6) ** 2 + (q[:, 1] - 1.6) ** 2) < 0.5] = colour("#2a1a10")
            out[chosen] = c
        return out
    return [(wing_field, wing_paint),
            (tube((0, -2.5, 0.6 + bob), (0, 2.5, 0.6 + bob), 0.35, 0.3), flat("#2b2b3a")),
            (ell((0, 2.8, 0.7 + bob), (0.5, 0.5, 0.5)), flat("#2b2b3a")),
            *[(tube((s * 0.2, 3, 0.9 + bob), (s * 1.3, 5.2, 1.6 + bob), 0.08, 0.08), flat("#2b2b3a")) for s in (-1, 1)]]


# ------------------------------------------------------------- dogs and their kin
def tone(text):
    return lambda p: np.tile(colour(text), (len(p), 1))


def canine(frame, b):
    """A dog-like body, with what differs between breeds in b: leg is how high the body stands; wide and deep are the body's size; ears are
    prick, flop, round or tuft; tail is curl, plume, otter, bob or brush; coat and face colour a point; shag is how rough the fur is."""
    leg, wide, deep = b.get("leg", 5.8), b.get("wide", 1), b.get("deep", 1)
    z = leg - 5.8  # everything above the legs moves up or down with them
    down = np.array([0, 0, z])
    coat = lambda p: b["coat"](p - down) * (0.92 + strands(p)[..., None] * 0.16)
    def leg_paint(p):
        low = mix(tone(b["leg_low"])(p), tone(b["leg_top"])(p), np.clip((p[:, 2] - leg * 0.42) / 0.9, 0, 1))
        return mix(low, coat(p), np.clip((p[:, 2] - leg * 0.78) / 0.7, 0, 1))
    sole = b.get("foot") or b["leg_low"]
    parts = limbs((1.55 * wide, 4.1), (1.6 * wide, 4.0), leg + 0.5, 1.6 * wide, 0.56 * wide, leg_paint, (0.76 * wide, 1.02, 0.52), sole)
    shag = b.get("shag", 0.4) * 0.75
    body = fur(smooth_union([ell((0, 3.5, 7.4 + z), (2.4 * wide, 2.9, 2.95 * deep)), ell((0, -0.6, 7.4 + z), (2.15 * wide, 4.9, 2.3 * deep)), ell((0, -4, 7.3 + z), (2.3 * wide, 2.5, 2.5 * deep)),
                             tube((0, 4.8, 8.4 + z), (0, 7, 10.2 + z), 2.15 * wide, 1.8 * wide)], 1.3), shag, 1.4, 3)
    parts.append((body, coat))
    swing = tail_swing(frame, 3.2)
    tail_paint = lambda p: b.get("tail_coat", b["coat"])(p - down) * (0.9 + strands(p)[..., None] * 0.2)
    kind = b["tail"]
    at = lambda x, y, h: (x, y, h + z)
    if kind == "curl":  # up and over the back
        tail = fur(smooth_union([tube(at(0, -5.7, 8.6), at(swing * 0.3, -8, 11), 0.8, 1.35), tube(at(swing * 0.3, -8, 11), at(swing * 0.6, -6.6, 13.1), 1.35, 1.3), tube(at(swing * 0.6, -6.6, 13.1), at(swing, -3.8, 11.6), 1.3, 0.35)], 0.6), shag + 0.15, 1.8, 5)
    elif kind == "plume":  # low and bushy, ending in a point
        tail = fur(smooth_union([tube(at(0, -5.8, 7.9), at(swing * 0.4, -8.6, 6.2), 0.75, 1.4), tube(at(swing * 0.4, -8.6, 6.2), at(swing, -12.2, 4.9), 1.45, 0.25)], 0.6), shag + 0.2, 1.7, 5)
    elif kind == "otter":  # thick at the root, carried level, with little hair
        tail = tube(at(0, -5.8, 8.3), at(swing, -12, 8.8), 0.92, 0.34)
    elif kind == "bob":  # short, with a black end
        tail = tube(at(0, -5.8, 8.3), at(swing * 0.4, -8.2, 7.9), 0.72, 0.62)
    else:  # brush, short and bushy
        tail = fur(smooth_union([tube(at(0, -5.6, 7.6), at(swing * 0.4, -8, 6.8), 0.95, 1.5), tube(at(swing * 0.4, -8, 6.8), at(swing * 0.7, -10.4, 6), 1.5, 0.35)], 0.6), shag + 0.2, 1.7, 5)
    parts.append((tail, tail_paint))
    head_from = len(parts)
    muzzle, long = b.get("muzzle", 1), b.get("long", 1)
    end = 9.4 + 2.6 * long
    cheeks = [tube((s * 1.4 * wide, 7.4, 9.6 + z), (s * 2.75 * wide, 6.1, 9.1 + z), 1.15, 0.3) for s in (-1, 1)] if shag > 0.2 else []
    head = smooth_union([ell((0, 7.6, 10.5 + z), (2.3 * wide, 2.35, 2.1)), tube((0, 9, 9.75 + z), (0, end, 9.35 + z), 1.28 * muzzle, 0.82 * muzzle)] + cheeks, 0.6)
    parts.append((head, lambda p: b["face"](p - down) * (0.94 + strands(p)[..., None] * 0.12)))
    if b.get("ruff"):  # a long ruff of hair framing a lynx's face, ending in points
        parts += [(fur(smooth_union([tube((s * 1.9, 7.5, 10 + z), (s * 3.3, 6.8, 7.7 + z), 1.2, 0.25), tube((s * 1.8, 7.5, 9.6 + z), (s * 2.3, 7.3, 7.1 + z), 1, 0.2)], 0.5), 0.3, 2, 7),
                   lambda p: np.where(((p[:, 2] > 8.3 + z) & (p[:, 2] < 8.9 + z))[..., None], colour("#4a3a2c"), colour(b["ruff"]))) for s in (-1, 1)]
    parts.append((ell((0, end + 0.62 * muzzle, 9.72 + z), (0.62 * muzzle, 0.46, 0.5 * muzzle)), flat(b.get("nose", "#17141a"))))
    parts += eyes(1.12 * wide, 9.15, 10.75 + z, 0.6, b.get("iris", "#1d1210"))
    tint_of, inner = b.get("ear", "#3b2c20"), b.get("ear_in", "#d9b9a0")
    for s in (-1, 1):
        if b["ears"] == "prick":
            parts.append(ear(s, (1.45 * wide, 7, 11.7 + z), 3.2, 1.35, tint_of, tint_of, inner))
        elif b["ears"] == "flop":  # folded down beside the cheek
            parts.append((smooth_union([ell((s * 2.05 * wide, 7.1, 11.7 + z), (0.7, 1.15, 0.8)), ell((s * 2.55 * wide, 7.4, 10.1 + z), (0.5, 1.25, 1.8))], 0.5), shaded_fur(tint_of, 0.16)))
        elif b["ears"] == "round":
            parts.append(ear(s, (1.75 * wide, 6.8, 11.6 + z), 1.5, 1.15, tint_of, tint_of, b.get("ear_in", "#8a7560"), round_top=True))
        else:  # tuft: pointed, with a black tuft standing on the tip
            parts.append(ear(s, (1.5, 7, 11.7 + z), 3, 1.4, tint_of, tint_of, "#efe4d2"))
            parts.append((tube((s * 2.05, 6.8, 14.2 + z), (s * 2.4, 6.6, 16.6 + z), 0.26, 0.07), flat("#141216")))
    return parts[:head_from] + grow(parts[head_from:], (0, 6.4, 9.6 + z), 1.12)


def blend(base, other, amount_of):
    return lambda p: mix(tone(base)(p), tone(other)(p), np.clip(amount_of(p), 0, 1))


belly = lambda p: (6 - p[:, 2] + (p[:, 1] - 3) * 0.4)
saddle = lambda p: (p[:, 2] - 8.4) / 1.2
muzzle_of = lambda p: (p[:, 1] - 9.4) / 0.8
brows = lambda p: (0.5 - np.hypot((np.abs(p[:, 0]) - 1.3) / 1.1, (p[:, 2] - 11.6) / 0.7)) * 3
PLAIN_DOG = dict(ears="flop", tail="otter", shag=0.22, leg_top="#a87c4e", leg_low="#c9a676", ear="#6e4e30", coat=lambda p: mix(blend("#b88a5a", "#e6cda6", belly)(p), tone("#94693f")(p), np.clip(saddle(p), 0, 1) * 0.6),
                 tail_coat=tone("#94693f"), face=blend("#b88a5a", "#e6cda6", lambda p: (p[:, 1] - 9.2) / 0.7))
# After the breeds' descriptions: see CREDITS.md. Each has its own size in BREEDS.
DOGS = {
    # Thick and long-haired, here in black with tan marks and pale glasses round the eyes, as many are; any colour is allowed.
    "lapinkoira": dict(ears="prick", tail="curl", shag=0.85, leg_top="#2a2522", leg_low="#c79a63", ear="#201c1a",
                       coat=blend("#2a2522", "#d6ad78", belly), face=lambda p: mix(tone("#2a2522")(p), tone("#d6ad78")(p), np.clip(np.maximum(muzzle_of(p), brows(p)), 0, 1))),
    # Shorter-coated, here black with tan marks and a tail carried lower.
    "lapinporokoira": dict(ears="prick", tail="plume", shag=0.3, leg_top="#1e1c1c", leg_low="#b4814e", ear="#141212", tail_coat=tone("#1e1c1c"),
                           coat=blend("#1e1c1c", "#b4814e", belly), face=lambda p: mix(tone("#1e1c1c")(p), tone("#b4814e")(p), np.clip(np.maximum(muzzle_of(p), brows(p)), 0, 1))),
    # Red-gold, fox-like, with a narrow muzzle.
    "pystykorva": dict(ears="prick", tail="curl", shag=0.45, muzzle=0.78, leg_top="#c8742a", leg_low="#dc9a55", ear="#a85c1e",
                       coat=blend("#c8742a", "#e8b479", belly), face=blend("#c8742a", "#e8b479", muzzle_of)),
    # White with yellow or red patches, and a wedge of a head.
    "pohjanpystykorva": dict(ears="prick", tail="curl", shag=0.25, muzzle=0.8, leg_top="#f2eee2", leg_low="#f2eee2", ear="#b8662a",
                             coat=lambda p: np.where((noise3(p, 0.32, 21) > 0.56)[..., None], colour("#c47a35"), colour("#f4f0e4")),
                             face=lambda p: np.where(((np.abs(p[:, 0]) > 0.75) & (p[:, 1] < 10))[..., None], colour("#b8662a"), colour("#f6f2e8"))),
    # Silver grey with black-tipped guard hairs, dark on the muzzle and ears, and a tail rolled tight.
    "hirvikoira": dict(ears="prick", tail="curl", shag=0.55, leg_top="#a9abab", leg_low="#c4c6c4", ear="#1f2022",
                       coat=lambda p: mix(blend("#8d8f90", "#c9cac8", belly)(p), tone("#3e4042")(p), np.clip(saddle(p), 0, 1) * 0.8) * (0.8 + noise3(p, 2.6, 4)[..., None] * 0.4),
                       face=blend("#8d8f90", "#1f2022", muzzle_of)),
    # Black, with white on the chest, belly, legs, blaze and tail tip.
    "karhukoira": dict(ears="prick", tail="curl", shag=0.4, leg_top="#1b1a1c", leg_low="#f2efe6", ear="#101012",
                       coat=blend("#1b1a1c", "#f2efe6", belly), tail_coat=lambda p: mix(tone("#1b1a1c")(p), tone("#f2efe6")(p), np.clip((-4.6 - p[:, 1]) * 0 + (p[:, 1] + 5) * 0.8, 0, 1)),
                       face=lambda p: mix(tone("#1b1a1c")(p), tone("#f2efe6")(p), np.clip(np.maximum(muzzle_of(p) * 0.8, (0.55 - np.abs(p[:, 0])) * 3), 0, 1))),
    # Grey above and white below, with a white mask and blue eyes.
    "husky": dict(ears="prick", tail="plume", shag=0.55, iris="#5a9fd8", leg_top="#d8d8d4", leg_low="#f4f2ec", ear="#3c4044",
                  coat=blend("#5f6468", "#f4f2ec", lambda p: (7.3 - p[:, 2] + (p[:, 1] - 3) * 0.5)), tail_coat=blend("#5f6468", "#f4f2ec", lambda p: (5.4 - p[:, 2]) * 1.5),
                  face=lambda p: mix(tone("#f4f2ec")(p), tone("#4c5054")(p), np.clip((p[:, 2] - 11.4) * 1.6 - np.maximum(0, 0.7 - np.abs(p[:, 0])) * 0, 0, 1))),
    # Yellow and short-coated, broad-headed, with dropped ears and a thick level tail.
    "labradori": dict(ears="flop", tail="otter", shag=0.12, muzzle=1.18, leg_top="#d9b36c", leg_low="#d9b36c", ear="#b88d4c", nose="#2e2420",
                      coat=blend("#d9b36c", "#ecd4a0", belly), face=blend("#d9b36c", "#ecd4a0", muzzle_of)),
}
BREEDS = {"lapinkoira": 1, "lapinporokoira": 1.02, "pystykorva": 0.88, "pohjanpystykorva": 0.84, "hirvikoira": 1.02, "karhukoira": 1.08, "husky": 1.06, "labradori": 1.12}
WILD = {
    # Grey with a paler face and legs, long-legged, and its bushy tail hanging.
    "gumpe": (1.34, dict(ears="prick", tail="plume", leg=6.6, shag=0.6, iris="#b88a2a", leg_top="#a59c8c", leg_low="#c4bcae", ear="#55504a",
                         coat=lambda p: mix(blend("#847c70", "#d8d2c4", belly)(p), tone("#3f3b37")(p), np.clip(saddle(p), 0, 1) * 0.75) * (0.8 + noise3(p, 2.6, 4)[..., None] * 0.4),
                         face=lambda p: mix(tone("#7c7468")(p), tone("#ddd7ca")(p), np.clip(np.maximum(muzzle_of(p) * 0.7, (p[:, 1] - 8) * 0.5 * (p[:, 2] < 10)), 0, 1)))),
    # Long and low with short strong legs, big paws, a broad round head, dark with a pale stripe from the shoulder along the side and across the rump.
    "geatki": (1.12, dict(ears="round", tail="brush", leg=4, wide=1.22, deep=1.05, long=0.62, shag=0.8, leg_top="#2a1e18", leg_low="#1e1612", ear="#2a1e18",
                          coat=lambda p: mix(tone("#33241b")(p), tone("#b89a6c")(p), np.clip(1 - np.abs(p[:, 2] - 8.1 - p[:, 1] * 0.02) / 0.8, 0, 1) * (p[:, 1] < 3.5)),
                          face=lambda p: mix(tone("#33241b")(p), tone("#8f8474")(p), np.clip((1 - np.abs(p[:, 2] - 11)) * 0.8 * (p[:, 1] > 7.6), 0, 1)))),
    # Long-legged and sturdy, reddish brown with black spots, white beneath, with black ear tufts, a ruff round the face and a short tail with a black end.
    "albbas": (1.22, dict(ears="tuft", tail="bob", leg=6.8, long=0.32, shag=0.3, iris="#c99a32", muzzle=1.12, nose="#a0605a", leg_top="#b5895a", leg_low="#c8a070", ear="#8c6a44", ruff="#d8d2c4", foot="#c8a070",
                          coat=lambda p: np.where((value_noise(p[:, 0] * 0.9 + p[:, 2] * 0.8, p[:, 1] * 0.9) > 0.68)[..., None], colour("#2a2018"), blend("#b5895a", "#f2ece0", lambda q: (6.6 - q[:, 2]) * 1.3)(p)),
                          tail_coat=lambda p: np.where((p[:, 1] < -7.3)[..., None], colour("#141216"), colour("#b5895a")),
                          face=blend("#b5895a", "#f2ece0", lambda p: (p[:, 1] - 9.2) * 1.2))),
}


def canine_maker(b):
    return lambda frame: canine(frame, b)



# ------------------------------------------------------- more forest animals
# Added 2026-11-12. Each is built from the nearest animal already here: the moose from the reindeer, the marten, stoat and otter
# from the wolverine's long low build, the vole and lemming from the mouse, the hooded crow from the raven and the goose from the
# swan. Their looks are from general knowledge of the Nordic species; unchecked.
def palm(at, radii, tilt, side):
    """A moose's antler palm: a flat plate, tilted up towards its outer edge."""
    a = np.radians(tilt) * side
    c, s_ = np.cos(a), np.sin(a)
    at = np.array(at, float)
    def field(p):
        q = p - at
        q = np.stack([q[:, 0] * c + q[:, 2] * s_, q[:, 1], -q[:, 0] * s_ + q[:, 2] * c], axis=1)
        return blob(q, (0, 0, 0), radii)
    return field


def ealga(frame):
    """A moose bull: a dark brown body high on long legs that are pale below the knee, a hump over the shoulders, a long heavy head
    with an overhanging muzzle, a bell of skin under the throat, long ears, and broad palmed antlers."""
    parts = []
    def leg_paint(p):
        return mix(np.tile(colour("#c4b9a5"), (len(p), 1)), np.tile(colour("#3a2a1d"), (len(p), 1)), np.clip((p[:, 2] - 8.8) / 2, 0, 1)) * (0.94 + strands(p)[..., None] * 0.12)
    parts += limbs((2.5, 6), (2.6, 5.9), 15.6, 2.7, 0.72, leg_paint, (0.98, 1.4, 0.8), "#1c1511", hoof=True, bend=0.6)
    body = fur(smooth_union([ell((0, -1.4, 16.4), (4.3, 8.4, 4.4)), ell((0, 4.8, 18.2), (4.1, 4.2, 5.4)), ell((0, -7.2, 16.4), (3.8, 3.3, 4.1)),
                             tube((0, 6.6, 19), (0, 10.4, 19.6), 3.2, 2.5)], 2), 0.45, 1, 3)
    def coat(p):
        out = np.tile(colour("#3f2d1f"), (len(p), 1))
        out = mix(out, np.tile(colour("#5a4430"), (len(p), 1)), np.clip((p[:, 2] - 19) / 4, 0, 1) * 0.7)  # greyer brown over the hump and back
        out = mix(out, np.tile(colour("#2a1e15"), (len(p), 1)), np.clip((13.5 - p[:, 2]) / 2, 0, 1))
        return out * (0.84 + strands(p)[..., None] * 0.32)
    parts.append((body, coat))
    swing = tail_swing(frame, 0.8)
    parts.append((fur(tube((0, -10.4, 18), (swing, -11.4, 16.6), 0.9, 0.6), 0.3, 1.8, 6), shaded_fur("#33251a")))
    parts.append((fur(smooth_union([tube((0, 12.2, 16.8), (0, 12.6, 13.2), 0.95, 0.5), ell((0, 12.6, 13), (0.6, 0.7, 0.8))], 0.5), 0.5, 1.8, 5), shaded_fur("#2f2218")))  # the bell
    def head_paint(p):
        out = np.tile(colour("#3a2a1d"), (len(p), 1))
        out = mix(out, np.tile(colour("#5b4936"), (len(p), 1)), np.clip((p[:, 1] - 15.5) / 2, 0, 1))  # the greyer muzzle
        return out * (0.88 + strands(p)[..., None] * 0.24)
    parts.append((smooth_union([ell((0, 12.4, 19.8), (2.3, 2.7, 2.4)), tube((0, 13.6, 19.3), (0, 17.6, 17.4), 2, 1.8), ell((0, 18.2, 17.1), (2, 2.1, 2.1))], 1), head_paint))
    parts += [(ell((s * 0.9, 19.9, 17.2), (0.5, 0.35, 0.65)), flat("#1a1310")) for s in (-1, 1)]  # nostrils
    parts += eyes(1.72, 13.8, 20.5, 0.66)
    for s in (-1, 1):
        parts.append((smooth_union([tube((s * 1.6, 11.4, 21.3), (s * 3, 10.9, 22), 0.6, 0.9), tube((s * 3, 10.9, 22), (s * 4.7, 10.4, 22.3), 0.9, 0.15)], 0.3),
                      lambda p: np.where(((p[:, 1] > 11.2) & (np.abs(p[:, 0]) > 2.3))[..., None], colour("#8a7458"), colour("#3a2a1d"))))
    bone = lambda p: np.tile(colour("#c7ae84"), (len(p), 1)) * (0.82 + value_noise(p[:, 0] * 1.6, p[:, 1] * 1.6 + p[:, 2])[..., None] * 0.3)
    def antlers(p):
        bits = []
        for s in (-1, 1):
            bits += [tube((s * 1.4, 11.9, 21.8), (s * 4.4, 11.5, 23.4), 0.62, 0.5), palm((s * 7.4, 11.2, 24.6), (3.8, 2.6, 0.5), 22, s),
                     tube((s * 4.6, 12.2, 23.4), (s * 5.6, 15, 24.6), 0.42, 0.18)]  # a brow point
            for k in range(5):  # points along the palm's outer edge
                base = (s * (5.6 + k * 1.15), 9.2 + k * 0.5, 25.2 + k * 0.45)
                bits.append(tube(base, (s * (6.2 + k * 1.35), 8.6 + k * 0.6, 27.6 + k * 0.4), 0.42, 0.14))
        return np.minimum.reduce([f(p) for f in bits])
    parts.append((antlers, bone))
    return parts


def mustelid(frame, m):
    """A long, low body on short legs, with a small head, little round ears and a tail of its own kind: a marten's, a stoat's or an
    otter's, from what's in m."""
    L, r, leg = m["long"], m["thick"], m["leg"]
    z = leg + r  # the body's middle
    legs_paint = lambda p: mix(tone(m["feet"])(p), mix(tone(m["legs"])(p), hair(p, m["coat"]), np.clip((p[:, 2] - z * 0.72) / (r * 0.3), 0, 1)), np.clip((p[:, 2] - leg * 0.35) / (r * 0.2), 0, 1))
    parts = limbs((r * 0.62, L * 0.7), (r * 0.68, L * 0.72), z - r * 0.15, r * 0.74, r * 0.27, legs_paint, (r * 0.36, r * 0.5, r * 0.22), m["feet"], bend=1.2)
    body = fur(smooth_union([ell((0, -0.3, z), (r, L, r * 0.92)), ell((0, -L * 0.62, z + r * 0.12), (r * 1.06, r * 1.3, r)),
                             tube((0, L * 0.55, z + r * 0.1), (0, L + r * 0.75, z + r * 0.55), r * 0.86, r * 0.72)], r * 0.6), m["shag"] * 0.6, 1.6, 3)
    def coat(p):
        out = hair(p, m["coat"])
        out = mix(out, np.tile(colour(m["back"]), (len(p), 1)), np.clip((p[:, 2] - z - r * 0.4) / (r * 0.5), 0, 1) * 0.6)
        if m.get("under"):  # a sharp line between the back and a pale belly
            out = np.where((p[:, 2] < z - r * 0.3 + np.clip(p[:, 1] - L * 0.4, 0, 9) * 0.5)[..., None], colour(m["under"]), out)
        if m.get("bib"):  # a yellow patch on the throat
            bib = (p[:, 1] > L * 0.45) & (p[:, 2] < z + r * 0.35 + (p[:, 1] - L * 0.45) * 0.35) & (np.abs(p[:, 0]) < r * 0.8)
            out = np.where(bib[..., None], colour(m["bib"]), out)
        return out * (0.86 + strands(p)[..., None] * 0.28)
    parts.append((body, coat))
    hy, hz = L + r * 1.55, z + r * 0.9
    head = smooth_union([ell((0, hy, hz), (r * 0.98, r * 1.05, r * 0.82 * m.get("flat", 1))),
                         tube((0, hy + r * 0.4, hz - r * 0.12), (0, hy + r * 0.4 + m["snout"], hz - r * 0.3), r * 0.55 * m.get("broad", 1), r * 0.36 * m.get("broad", 1))], r * 0.4)
    def head_paint(p):
        out = np.tile(colour(m["coat"]), (len(p), 1))
        if m.get("face"):  # a paler chin and lips
            out = mix(out, np.tile(colour(m["face"]), (len(p), 1)), np.clip((hz - r * 0.35 - p[:, 2]) / (r * 0.25), 0, 1))
        return out * (0.9 + strands(p)[..., None] * 0.2)
    parts.append((head, head_paint))
    tip = hy + r * 0.4 + m["snout"]
    parts.append((ell((0, tip + r * 0.28, hz - r * 0.25), (r * 0.3 * m.get("broad", 1), r * 0.2, r * 0.24)), flat("#141012")))
    parts += eyes(r * 0.5, hy + r * 0.62, hz + r * 0.32, r * 0.3)
    small = 0.62 if m.get("flat") else 1
    parts += [ear(s, (r * 0.62, hy - r * 0.25, hz + r * 0.5 * m.get("flat", 1)), r * 0.72 * small, r * 0.5 * small, m.get("ear_rim") or m["ear"], m["ear"], m.get("ear_rim") or m["ear"], round_top=True, thick=r * 0.12, tip=r * 0.5) for s in (-1, 1)]
    swing = tail_swing(frame, m["tail_long"] * 0.4)
    root, end = (0, -L - r * 0.2, z + r * 0.1), (swing, -L - r * 0.2 - m["tail_long"], z + m["tail_rise"])
    mid = ((root[0] + end[0]) / 2, (root[1] + end[1]) / 2, (root[2] + end[2]) / 2 + m["tail_long"] * 0.08)
    kind = m["tail"]
    if kind == "bushy":  # a marten's: long and full
        tail = fur(smooth_union([tube(root, mid, r * 0.5, r * 0.75), tube(mid, end, r * 0.75, r * 0.38)], r * 0.3), m["shag"] + 0.25, 1.5, 7)
        parts.append((tail, shaded_fur(m["tail_coat"])))
    elif kind == "tip":  # a stoat's: thin, with a black end
        tail = fur(tube(root, end, r * 0.36, r * 0.42), 0.18, 2, 7)
        length = m["tail_long"]
        parts.append((tail, lambda p: np.where((p[:, 1] < root[1] - length * 0.58)[..., None], colour("#16110e"), colour(m["coat"])) * (0.9 + strands(p)[..., None] * 0.2)))
    else:  # an otter's: thick at the root and tapering, carried low
        tail = smooth_union([tube(root, mid, r * 0.78, r * 0.5), tube(mid, end, r * 0.5, r * 0.16)], r * 0.3)
        parts.append((tail, shaded_fur(m["tail_coat"], 0.2)))
    if m.get("whiskers"):
        for s in (-1, 1):
            for k in (-1, 0, 1):
                parts.append((tube((s * r * 0.35, tip - r * 0.1, hz - r * 0.3), (s * r * 1.35, tip - r * 0.2, hz - r * 0.3 + k * r * 0.22), 0.07, 0.04), flat("#e8e2d4")))
    return parts


MUSTELIDS = {
    # A pine marten: dark chocolate brown, darker on the legs, with a yellow-orange throat bib, pale-rimmed ears and a long full tail.
    "neahti": dict(long=5.4, thick=1.9, leg=2.7, shag=0.4, coat="#5c3a22", back="#4a2e1a", legs="#33200f", feet="#2a1a0d", bib="#e8a943",
                   ear="#4a2e1a", ear_rim="#dcc49a", snout=1.5, tail="bushy", tail_long=7.6, tail_rise=-1.2, tail_coat="#3f2715"),
    # A stoat in its summer coat: warm brown above and creamy white below, the line between them sharp, and a black tip to the tail.
    "buoidda": dict(long=4.6, thick=1.35, leg=1.8, shag=0.2, coat="#8d5a2c", back="#7a4b23", legs="#8d5a2c", feet="#efe5cf", under="#f5eedc",
                    face="#f5eedc", ear="#7a4b23", ear_rim="#efe5cf", snout=1.0, tail="tip", tail_long=4.6, tail_rise=0.6),
    # An otter: long, sleek and dark brown, paler grey-brown on the throat and lips, a broad flat head with tiny ears and whiskers,
    # short legs and a thick tail that tapers to a point.
    "ceavrris": dict(long=6.6, thick=2.3, leg=2, shag=0.15, coat="#4b3424", back="#3e2a1c", legs="#3a281b", feet="#2e2016", face="#a3907a",
                     ear="#3e2a1c", snout=1.1, broad=1.35, flat=0.82, whiskers=True, tail="otter", tail_long=8.5, tail_rise=-1.8, tail_coat="#45301f"),
}


def madjit(frame):
    """A beaver: a round heavy brown body on short legs, a blunt head with small ears and orange front teeth, big dark hind feet,
    and a flat scaly paddle of a tail."""
    parts = walkers((2.2, 2.7), 2.6, 1.2, 0.85, 0.62, (0.85, 1.25, 0.42), "#4f3420", "#2f2a26")
    body = fur(smooth_union([ell((0, -0.8, 4.6), (3.4, 5.2, 3.7)), ell((0, 3.1, 4.4), (2.6, 2.5, 2.7))], 1.5), 0.32, 1.6, 3)
    def coat(p):
        out = np.tile(colour("#6e4729"), (len(p), 1))
        out = mix(out, np.tile(colour("#55361e"), (len(p), 1)), np.clip((p[:, 2] - 6.5) / 1.6, 0, 1) * 0.7)
        out = mix(out, np.tile(colour("#8a6240"), (len(p), 1)), np.clip((2.4 - p[:, 2]) / 1.2, 0, 1) * 0.6)
        return out * (0.85 + strands(p)[..., None] * 0.3)
    parts.append((body, coat))
    parts.append((smooth_union([ell((0, 5.6, 5.4), (2.15, 2, 1.95)), ell((0, 7.2, 4.9), (1.45, 1.35, 1.25))], 0.8),
                  lambda p: mix(np.tile(colour("#6e4729"), (len(p), 1)), np.tile(colour("#87603d"), (len(p), 1)), np.clip((p[:, 1] - 6.4) / 1, 0, 1)) * (0.9 + strands(p)[..., None] * 0.2)))
    parts.append((ell((0, 8.45, 5.15), (0.62, 0.36, 0.42)), flat("#1c1614")))
    parts.append((rounded((-0.5, 8.05, 3.55), (0.5, 8.35, 4.35), 0.12), flat("#e0832a")))  # the orange front teeth
    parts += eyes(1.3, 6.6, 6.1, 0.5)
    parts += [ear(s, (1.5, 5.1, 6.6), 0.95, 0.7, "#4f3420", "#5c3d26", "#2f2016", round_top=True, thick=0.2, tip=5) for s in (-1, 1)]
    for s in (-1, 1):  # the big webbed hind feet
        swing, rise = step_of(2 if s > 0 else 3)
        parts.append((ell((s * 2.4, -1.4 + swing, 0.35 + rise), (1.15, 1.9, 0.36)), flat("#2b2622")))
    swing = tail_swing(frame, 1.3)
    def scales(p):
        cross = (np.abs(((p[:, 0] + p[:, 1]) * 1.6 + 40) % 1 - 0.5) < 0.1) | (np.abs(((p[:, 0] - p[:, 1]) * 1.6 + 40) % 1 - 0.5) < 0.1)
        return np.where(cross[..., None], colour("#4a4440"), colour("#2d2927"))
    parts.append((smooth_union([tube((0, -5.2, 3), (swing * 0.3, -6.6, 1.3), 1.2, 0.9), palm((swing * 0.6, -9, 0.95), (2.1, 3.1, 0.45), 0, 1)], 0.6), scales))
    return parts


def rodent(frame, k):
    """A vole or a lemming, after the mouse: round, with a blunt face, small ears in the fur and a short tail."""
    parts = walkers((1.15, 1.9), 1.4, 0.7, 0.52, 0.36, (0.52, 0.66, 0.3), k["legs"], k["feet"])
    body = fur(smooth_union([ell((0, -0.3, 3 * k["size"]), (2.6 * k["size"], 3.8 * k["size"], 2.7 * k["size"])),
                             ell((0, 3.2, 3.2 * k["size"]), (2 * k["size"], 2.1, 2 * k["size"])),
                             ell((0, 4.9, 2.85 * k["size"]), (1.05, 0.95, 0.9))], 1.1), 0.32, 2.2, 3)
    parts.append((body, k["coat"]))
    parts.append((ell((0, 5.75, 2.95 * k["size"]), (0.42, 0.28, 0.32)), flat(k["nose"])))
    parts += eyes(1.15, 4.35, 3.85 * k["size"], 0.52)
    parts += [ear(s, (1.3, 2.9, 4.5 * k["size"]), 1.15, 0.95, k["ear"], k["ear"], k.get("ear_in", "#c79a8c"), round_top=True, thick=0.2, tip=5) for s in (-1, 1)]
    swing = tail_swing(frame, 1.2)
    parts.append((tube((0, -3.6, 2.3), (swing, -3.6 - k["tail"], 1.5), 0.4, 0.28), flat(k["tail_tone"])))
    return parts


def vole_coat(p):
    """A bank vole's: chestnut along the back, grey-brown on the flanks, pale grey beneath."""
    out = np.tile(colour("#7c6f63"), (len(p), 1))
    out = mix(out, np.tile(colour("#94603a"), (len(p), 1)), np.clip((p[:, 2] - 3.6) / 1.2, 0, 1))
    out = mix(out, np.tile(colour("#cdc4b6"), (len(p), 1)), np.clip((1.9 - p[:, 2]) / 0.6, 0, 1))
    return out * (0.86 + strands(p)[..., None] * 0.3)


def lemming_coat(p):
    """A Norway lemming's: black head and shoulders with a dark stripe down the middle of the back, the rest tawny yellow-brown, a
    buff band from the eye back over the cheek, and a pale belly."""
    out = np.tile(colour("#c4883f"), (len(p), 1))
    edge = 2.3 - np.clip(p[:, 2] - 3, 0, 3) * 0.35 + (value_noise(p[:, 0] * 1.4 + 7, p[:, 2] * 1.4) - 0.5) * 0.8  # reaching back a little over the shoulders
    black = (p[:, 1] > edge) & (p[:, 2] > 1.9)
    stripe = (np.abs(p[:, 0]) < 0.6 - np.clip(-p[:, 1], 0, 4) * 0.1) & (p[:, 2] > 4.6)
    out = np.where((black | stripe)[..., None], colour("#1d1714"), out)
    cheek = np.hypot((np.abs(p[:, 0]) - 1.7) / 0.6, (p[:, 2] - 3.6 + (p[:, 1] - 3.2) * 0.25) / 0.42) < 1  # from below the eye back towards the ear
    out = np.where((cheek & (p[:, 1] > 1.8) & (p[:, 1] < 4.4))[..., None], colour("#d9a95e"), out)
    out = mix(out, np.tile(colour("#e6d6b2"), (len(p), 1)), np.clip((1.9 - p[:, 2]) / 0.6, 0, 1))
    return out * (0.88 + strands(p)[..., None] * 0.26)


RODENTS = {
    "buovnnjat": dict(size=1, coat=vole_coat, legs="#6a5c50", feet="#b9a99a", nose="#5a3d38", ear="#7a6050", tail=3.2, tail_tone="#6a5c50"),
    "goddesahpan": dict(size=1.1, coat=lemming_coat, legs="#2a211b", feet="#b49c78", nose="#2a1d18", ear="#2a211b", tail=1.4, tail_tone="#b07a38"),
}


def garja(frame):
    """A hooded crow: ash grey on the body, with black head, throat, wings and tail, a black beak, and smaller than the raven."""
    black = lambda p: np.tile(colour("#24242d"), (len(p), 1)) * (0.88 + value_noise(p[:, 0] * 1.8 + p[:, 2], p[:, 1] * 1.8)[..., None] * 0.24)
    def grey_and_black(p):
        out = np.tile(colour("#adadb3"), (len(p), 1)) * (0.94 + value_noise(p[:, 0] * 2 + p[:, 2], p[:, 1] * 2)[..., None] * 0.12)
        bib = (p[:, 1] > 4.3 + (8.4 - p[:, 2]) * 0.55 + np.abs(p[:, 0]) * 0.4)  # the black throat and upper breast
        return np.where(bib[..., None], colour("#24242d"), out)
    return corvid(frame, grey_and_black, black, 0.86, False)


def cuonja(frame):
    """A taiga bean goose, the goose of the north's forests and bogs: grey-brown, the back's feathers edged pale in bars, a darker
    head and neck, white under the tail, orange legs, and a black beak with an orange band near its tip."""
    def barred(p):
        n = value_noise(p[:, 0] * 1.2, p[:, 2] * 1.2)
        edge = np.abs(((p[:, 1] + n * 0.7 + 40) % 1.7) - 0.85) < 0.2
        out = np.where(edge[..., None], colour("#b9aa90"), colour("#6f604f"))
        out = mix(out, np.tile(colour("#c9bca4"), (len(p), 1)), np.clip((6.2 - p[:, 2]) / 1.4, 0, 1))  # paler beneath
        return np.where(((p[:, 1] < -5.6) & (p[:, 2] < 7.6))[..., None], colour("#f2eee4"), out)
    dark = lambda p: np.tile(colour("#4f4235"), (len(p), 1)) * (0.88 + value_noise(p[:, 0] * 2, p[:, 2] * 2)[..., None] * 0.22)
    parts = [] if frame in AIR else bird_legs(1.8, 4, "#e5862c")
    parts.append((fur(smooth_union([ell((0, -1.4, 7.6), (4.4, 7.2, 4.3)), tube((0, -8, 8.4), (0, -10.4, 9), 1.8, 0.7)], 1.4), 0.18, 2, 3), barred))
    parts += bird_wings(frame, 4, -2, 9.4, 12, barred, (0.9, 5.6, 2.8))
    down = head_at(frame, 2, 9)
    head = [(smooth_union([tube((0, 4.2, 9.6), (0, 5.6, 13.6), 1.9, 1.3), tube((0, 5.6, 13.6), (0, 5.9, 16.4), 1.3, 1.15), ell((0, 6.7, 17.1), (1.6, 2.2, 1.5))], 0.8), dark),
            (tube((0, 8.4, 16.9), (0, 10.7, 16.1), 0.78, 0.42), lambda p: np.where(((p[:, 1] > 9.3) & (p[:, 1] < 10.2))[..., None], colour("#e98a2c"), colour("#1b1a1c"))),
            *eyes(1.12, 7.7, 17.5, 0.46)]
    return parts + shifted(head, *down)


# ---------------------------------------------------------------------- foods
# Each at the size and in the colours the game's earlier models had in src/models.js, with more shape and surface. Seen from one side only.
def rounded(low, high, r):
    low, high = np.array(low, float), np.array(high, float)
    def field(p):
        q = np.abs(p - (low + high) / 2) - (high - low) / 2 + r
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(axis=1), 0) - r
    return field


def tint(text, amount=0.2, scale=1.0, seed=0):
    """A colour that varies a little over its surface."""
    return lambda p: np.tile(colour(text), (len(p), 1)) * (1 - amount / 2 + noise3(p, scale, seed)[..., None] * amount)


def fruit(colour_text, radii, z, dimple=None, stalk=None, leaf=None, seed=1, specks=None):
    at = (0, 0, z)
    parts = []
    def paint(p):
        out = tint(colour_text, 0.2, 0.5, seed)(p)
        # A shine towards the light.
        shine = ((p[:, 0] + radii[0] * 0.35) / (radii[0] * 0.28)) ** 2 + ((p[:, 2] - z - radii[2] * 0.45) / (radii[2] * 0.26)) ** 2 < 1
        out[shine] = np.minimum(out[shine] * 1.3 + 22, 255)
        if specks:
            out[noise3(p, 2.6, seed + 3) > 0.62] = colour(specks)
        return out
    parts.append((ell(at, radii), paint))
    if dimple:
        parts.append((ell((0, 0, z + radii[2] * 0.93), (radii[0] * 0.28, radii[1] * 0.28, 0.45)), flat(dimple)))
    if stalk:
        parts.append((tube((0, 0, z + radii[2] * 0.85), (0.8, -0.6, z + radii[2] + 2.8), 0.55, 0.4), flat("#5c3a1e")))
    if leaf:
        parts.append((ell((3.2, -1.4, z + radii[2] + 1.6), (3, 1.3, 0.55)), lambda q: np.where((np.abs(q[:, 1] + 1.4) < 0.16)[..., None], colour("#2f6f32"), colour(leaf))))
    return parts


def plate(on, wide=8.2):
    """On a white plate, with a slight rim, as on the meat counter."""
    rim = lambda p: np.where((np.hypot(p[:, 0], p[:, 1]) > wide - 1)[..., None], colour("#dfe4e6"), colour("#f6f4ee"))
    return [(ell((0, 0, 0.5), (wide, wide, 0.55)), rim)] + on


def f_apple(frame):
    return fruit("#d6443a", (6.5, 6.5, 6), 6, "#8e1f22", True, "#3e8e41", specks=None)


def f_banana(frame):
    parts = []
    for y, tone in ((-2.2, "#e0b53a"), (0, "#f2c94a"), (2.2, "#f7d24e")):
        arc = smooth_union([tube((-8, y, 7.4), (-4, y, 3.2), 0.9, 2), tube((-4, y, 3.2), (4, y, 3.2), 2, 2), tube((4, y, 3.2), (8, y, 7.4), 2, 0.9)], 0.9)
        parts.append((arc, lambda p, c=tone: np.where((np.abs(((np.arctan2(p[:, 2] - 3.2, p[:, 1]) + 7) % 1.57) - 0.78) < 0.08)[..., None], colour("#b58c2a"), colour(c))))
        parts.append((ell((8.3, y, 7.8), (0.7, 0.6, 0.7)), flat("#3f3020")))
    parts.append((tube((-8.5, -2.4, 7.6), (-8.5, 2.4, 7.6), 1.1, 1.1), flat("#7a6a2c")))
    return parts


def f_bread(frame):
    crust = smooth_union([rounded((-5, -8, 0), (5, 8, 6), 1.4), tube((0, -6.5, 5.6), (0, 6.5, 5.6), 5, 5)], 1)
    def paint(p):
        out = tint("#c98a48", 0.26, 0.9, 2)(p)
        out[p[:, 2] < 3] = tint("#a86c32", 0.2, 0.9, 3)(p)[p[:, 2] < 3]
        out[(p[:, 2] > 8) & (np.abs(((p[:, 1] + 12) % 4) - 2) < 0.42)] = colour("#7e4e22")
        out[(p[:, 2] > 9.4) & (noise3(p, 3, 8) > 0.6)] = colour("#f0dcb0")
        end = p[:, 1] > 8.4
        out[end] = tint("#f0dcb0", 0.2, 2.4, 5)(p)[end]
        return out
    return [(crust, paint)]


def f_milk(frame):
    carton = lambda p: np.minimum(rounded((-3, -3, 0), (3, 3, 11), 0.25)(p), np.maximum(rounded((-3, -3, 10.5), (3, 3, 15), 0.2)(p), (np.abs(p[:, 0]) * 1.05 + p[:, 2] - 15)))
    def paint(p):
        out = np.tile(colour("#2f6fc2"), (len(p), 1))
        out[p[:, 2] > 11] = colour("#f4f1e8")
        out[p[:, 2] > 13.8] = colour("#dcdcd4")
        band = (p[:, 2] > 3.5) & (p[:, 2] < 7.5)
        out[band] = colour("#f4f1e8")
        drop = ((p[:, 0] / 1.2) ** 2 + ((p[:, 2] - 5.5) / 1.5) ** 2) < 1
        out[band & drop & (p[:, 1] > 2.9)] = colour("#2f6fc2")
        return out
    return [(carton, paint)]


def f_cheese(frame):
    base = rounded((-7, -6.5, 0), (7, 6.5, 8), 0.5)
    holes = [((-2, 3.4 + 2, 4), 1.7), ((1.5, 3.6, 2.5), 1.2), ((-3.5, 5.6, 6.2), 1), ((-4.5, 0, 8), 1.6), ((0.5, 0.5, 8), 1.1), ((2.4, 3, 8), 0.8)]
    def field(p):
        d = np.maximum.reduce([base(p), p @ np.array([0.55, 0.83, 0]) - 2.6 - 3, p @ np.array([0.55, -0.83, 0]) - 2.6 - 3])
        for at, r in holes:
            d = np.maximum(d, r - np.linalg.norm(p - np.array(at, float), axis=1))
        return d
    return [(field, tint("#f2c94e", 0.14, 0.6, 3))]


def f_egg(frame):
    parts = [(rounded((-11, -7, 0), (11, 7, 4), 0.7), lambda p: np.where(((np.abs(((p[:, 0] + 33) % 7.33) - 3.67) < 0.5) & (p[:, 2] < 3.3))[..., None], colour("#8f7d64"), colour("#a8957a"))),
             (rounded((-11.5, -8.5, 3), (11.5, -7, 11), 0.5), lambda p: np.where(((np.abs(p[:, 0]) < 7) & (np.abs(p[:, 2] - 7) < 2.2))[..., None], colour("#3e74c9"), colour("#b9a88a")))]
    for x in (-7.3, 0, 7.3):
        for y in (-3.2, 3.2):
            parts.append((ell((x, y, 5.8), (2.9, 2.9, 3.4)), tint("#f6eedd", 0.1, 1, x)))
    return parts


def pot_and_soil(low, wide, high):
    """A terracotta pot with a rim, with earth in it."""
    def paint(p):
        out = tint("#b86a42", 0.14, 0.8, 4)(p)
        out[p[:, 2] > low + high * 0.78] = tint("#c97a50", 0.12, 0.8, 5)(p)[p[:, 2] > low + high * 0.78]
        return out
    return [(tube((0, 0, low), (0, 0, low + high), wide * 0.74, wide), paint), (ell((0, 0, low + high + 0.1), (wide * 0.86, wide * 0.86, 0.6)), tint("#3e2a1a", 0.3, 2, 6))]


def f_lesson_plant(frame):
    """A big leafy plant in a pot, its leaves overlapping in several greens."""
    parts = pot_and_soil(0.5, 5.2, 8) + [(tube((0, 0, 8), (0.4, 0, 15), 0.5, 0.4), flat("#55703a"))]
    leaves = []
    for i in range(34):
        turn = i * 2.4
        rise = i / 33
        reach = 7.4 * np.sqrt(np.sin(rise * np.pi * 0.86) + 0.1)
        x, y, z = np.cos(turn) * reach, np.sin(turn) * reach, 12 + rise * 14
        along, up = turn, 0.55 - rise * 1.1
        leaves.append((x, y, z, along, up, i))
    def leaf(l):
        x, y, z, along, up, i = l
        ca, sa = np.cos(along), np.sin(along)
        def field(p):
            q = p - np.array((x, y, z))
            a, b = q[:, 0] * ca + q[:, 1] * sa, -q[:, 0] * sa + q[:, 1] * ca
            c = q[:, 2] - a * up
            return (np.sqrt((a / 3.9) ** 2 + (b / 2.1) ** 2 + (c / 0.65) ** 2) - 1) * 0.65
        return field
    tones = ("#3f8a48", "#57a556", "#2f7a3e", "#6ab564")
    for l in leaves:
        tone = tones[l[5] % 4]
        parts.append((leaf(l), lambda p, c=tone: tint(c, 0.18, 0.9, 3)(p)))
    return parts


def f_flower(frame):
    """A pink flower in a small pot."""
    parts = pot_and_soil(0.5, 3.8, 5.6) + [(tube((0, 0, 6), (0.5, 0, 14), 0.42, 0.34), flat("#3e8e41")), (ell((3, 0.5, 10), (3, 1.3, 0.6)), tint("#3e8e41", 0.16, 1, 1)), (ell((-2.5, 0, 12), (2.6, 1.2, 0.6)), tint("#4fa653", 0.16, 1, 2))]
    for i in range(6):
        angle = i * 1.047
        parts.append((ell((0.5 + np.cos(angle) * 2.3, 0, 15.5 + np.sin(angle) * 2.3), (1.7, 0.7, 1.7)), lambda p, s=i: np.where((noise3(p, 2.2, s) > 0.6)[..., None], colour("#f07aa2"), colour("#e8588a"))))
    parts.append((ell((0.5, 0.5, 15.5), (1.1, 0.7, 1.1)), flat("#f2c14e")))
    return parts


def f_crispbread(frame):
    """Näkkileipä: a packet of thin round-cornered rye slices, standing, with the top ones showing their pitted crust."""
    def slice_paint(p):
        out = tint("#b98a54", 0.22, 1.2, 3)(p)
        pits = (np.abs(((p[:, 0] + 40) % 1.5) - 0.75) < 0.26) & (np.abs(((p[:, 2] + 40) % 1.5) - 0.75) < 0.26)
        out[pits] = out[pits] * 0.68
        return out
    def pack_paint(p):
        out = tint("#e8d9b0", 0.08, 0.6, 2)(p)
        out[(p[:, 2] > 3.2) & (p[:, 2] < 6.4)] = colour("#7a4a22")
        return out
    parts = [(rounded((-6, -1.4, 0), (6, 1.4, 9), 0.5), pack_paint)]
    parts += [(rounded((-5.4, y, 7), (5.4, y + 0.55, 14 - abs(y) * 0.5), 0.2), slice_paint) for y in (-1.1, -0.2, 0.7)]
    return parts


def f_ryebread(frame):
    """Ruisleipä: a dark round loaf, flat and with a hole in the middle, floury on top."""
    loaf = smooth_union([ell((0, 0, 3.2), (7.4, 7.4, 3.2))], 0.5)
    hole = lambda p: 1.8 - np.hypot(p[:, 0], p[:, 1])
    def paint(p):
        out = tint("#4a2f1c", 0.2, 1.1, 5)(p)
        top = p[:, 2] > 4.6
        out[top] = (tint("#5e3c24", 0.16, 1.2, 6)(p) * 0.8 + colour("#cdbb9c") * 0.2)[top]
        flour = (noise3(p, 2.2, 7) > 0.64) & top
        out[flour] = colour("#c9b89a")
        return out
    return [(lambda p: np.maximum(loaf(p), hole(p)), paint)]


def f_toast(frame):
    """Paahtoleipä: a sliced square white loaf in its clear bag, the slices showing along it, with a pale crust."""
    body = rounded((-3.8, -7.4, 0.2), (3.8, 7.4, 9), 1.6)
    top = ell((0, 0, 8.6), (4.1, 7.4, 2.1))
    def paint(p):
        out = tint("#efe2c0", 0.06, 0.9, 2)(p)
        crust = (p[:, 2] > 9) | (np.abs(p[:, 0]) > 3.5) | (p[:, 2] < 0.8)
        out[crust] = tint("#c98f4a", 0.14, 1.1, 3)(p)[crust]
        out[(np.abs(((p[:, 1] + 40) % 1.8) - 0.9) < 0.1) & ~crust] = colour("#d4c29a")
        # The bag's label across it, and its tie at the end.
        out[(np.abs(p[:, 1]) < 2.2) & (p[:, 2] > 2.4) & (p[:, 2] < 6.8)] = colour("#2f6fc2")
        return out
    return [(smooth_union([body, top], 0.8), paint), (rounded((-1.4, 7.2, 3.6), (1.4, 8.4, 6.4), 0.3), flat("#d8c9a8"))]


def f_potato(frame):
    body = fur(smooth_union([ell((1, 0, 3.8), (6.4, 5, 3.8)), ell((-2.5, 1, 4.4), (4, 3.5, 3.2))], 1.4), 0.5, 0.6, 3)
    return [(body, lambda p: np.where((noise3(p, 1.5, 9) > 0.68)[..., None], colour("#6e5230"), tint("#b08b55", 0.2, 1.8, 2)(p)))]


def f_carrot(frame):
    def paint(p):
        out = tint("#ee8a2e", 0.14, 0.8, 2)(p)
        out[np.abs(((p[:, 0] + 40) % 2.6) - 1.3) < 0.12] = colour("#c96a22")
        return out
    parts = [(tube((-5, 0, 3.4), (8, 0, 1.2), 3.3, 0.4), paint)]
    for y, z in ((-2.5, 5.5), (0.5, 4), (3, 3), (-1, 6.4)):
        parts.append((tube((-7, 0, 3.4), (-11.5, y, z), 0.8, 0.35), flat("#3e8e41" if y < 0 else "#4fa653")))
    return parts


def f_butter(frame):
    def paint(p):
        out = np.tile(colour("#d8dbe0"), (len(p), 1))
        out[(p[:, 0] > 1.5)] = colour("#f8e48a")
        band = (p[:, 0] <= 1.5) & (np.abs(p[:, 0] + 2) < 2.4)
        out[band] = colour("#2f6fc2")
        return out
    return [(rounded((-6, -3.5, 0), (6, 3.5, 5.3), 0.5), paint)]


def f_sausage(frame):
    links = smooth_union([tube((-8, -2, 2.8), (-3.5, 1, 2.8), 2.7, 2.8), tube((-3.5, 1, 2.8), (3.5, 1, 2.8), 2.8, 2.8), tube((3.5, 1, 2.8), (8, -2, 2.8), 2.8, 2.7)], 1)
    return [(links, lambda p: np.where((noise3(p, 1.9, 4) > 0.64)[..., None], colour("#8e3a2a"), tint("#b5533f", 0.2, 0.7, 1)(p))),
            (tube((-9.8, -3.2, 2.8), (-11, -4, 2.8), 0.45, 0.6), flat("#efe6d4")), (tube((9.8, -3.2, 2.8), (11, -4, 2.8), 0.45, 0.6), flat("#efe6d4"))]


def berry(at, r, tone):
    return (ell(at, (r, r, r)), lambda p: np.where((noise3(p, 3.4, at[0]) > 0.66)[..., None], colour("#6e1420"), tint(tone, 0.2, 1, at[1])(p)))


def f_berries(frame):
    parts = [berry((x, y, z), 3.2, c) for x, y, z, c in ((-3.5, 0.5, 3.2, "#b0263a"), (3, -1.5, 3.2, "#c92f42"), (0, 3.5, 3.2, "#d13a48"), (-0.5, -3.5, 3.2, "#b0263a"), (0, 0, 8, "#d8434f"))]
    return parts + [(tube((0, 0, 11), (0.5, 0, 13), 0.4, 0.4), flat("#5c3a1e")), (ell((2.8, -0.8, 12.6), (2.8, 1.2, 0.6)), flat("#3e8e41"))]


def f_icecream(frame):
    waffle = lambda p: np.where((np.abs(((p[:, 0] + p[:, 1] + p[:, 2] * 2 + 40) % 3) - 1.5) < 0.42)[..., None] | (np.abs(((p[:, 0] - p[:, 1] + p[:, 2] * 2 + 40) % 3) - 1.5) < 0.42)[..., None], colour("#b98040"), colour("#e4b474"))
    return [(tube((0, 0, 1), (0, 0, 10), 0.7, 3.8), waffle), (fur(ell((0, 0, 12.5), (4.7, 4.7, 4.1)), 0.35, 0.8, 3), flat("#f3b8c4")), (fur(ell((0.5, 0.5, 16.2), (2.6, 2.6, 2.2)), 0.25, 0.9, 5), flat("#fbe3e8"))]


def f_guolli(frame):
    def scales(p):
        out = np.tile(colour("#8fa9ba"), (len(p), 1))
        out[np.abs(((p[:, 0] * 1.4 + np.sin(p[:, 2] * 1.6) + 40) % 1.6) - 0.8) < 0.16] = colour("#6f8ca0")
        out[p[:, 2] > 5.8] = colour("#5f7f96")
        out[p[:, 2] < 2.6] = colour("#e3ebee")
        return out
    return [(ell((0, 0, 4), (8, 2.8, 3.8)), scales), (tube((-7, 0, 4), (-11.5, 0, 7.5), 1.1, 0.9), flat("#5f7f96")), (tube((-7, 0, 4), (-11.5, 0, 0.8), 1.1, 0.9), flat("#5f7f96")),
            (tube((-2, 0, 7.4), (2, 0, 7.4), 0.5, 0.9), flat("#5f7f96")), (ell((5.3, 2.2, 5), (1, 0.7, 1)), flat("#fbf6e8")), (ell((5.6, 2.7, 5), (0.5, 0.35, 0.5)), flat("#22222c"))]


def f_coffee(frame):
    cup = lambda p: np.maximum(rounded((-4.6, -4.6, 0), (4.6, 4.6, 8.5), 2)(p), 3.9 - np.hypot(p[:, 0], p[:, 1]) - np.maximum(8 - p[:, 2], 0) * 9)
    handle = smooth_union([tube((4.6, 0, 6.5), (7.4, 0, 5.2), 0.8, 0.8), tube((7.4, 0, 5.2), (4.6, 0, 2.6), 0.8, 0.8)], 0.3)
    return [(cup, lambda p: np.where((np.abs(p[:, 2] - 4) < 0.6)[..., None], colour("#3e74c9"), colour("#f4f1e8"))), (handle, flat("#f4f1e8")), (ell((0, 0, 7.8), (3.9, 3.9, 0.5)), flat("#3e2614")),
            (tube((-1, 0, 10), (-1.6, 0, 13), 0.3, 0.14), flat("#d8dde0")), (tube((1.4, 0, 10), (2, 0, 13.5), 0.3, 0.14), flat("#d8dde0"))]


def f_tea(frame):
    """A box of tea bags, warm yellow, lighter in the middle, with a red banner across it and a green tea leaf in a corner."""
    def paint(p):
        glow = np.clip(1 - np.hypot(p[:, 0] * 0.7, (p[:, 2] - 5.5) * 0.9) / 6, 0, 1)
        out = colour("#f0a417") * (1 - glow[..., None]) + colour("#ffd84a") * glow[..., None]
        side = np.abs(p[:, 1]) > 2.2
        # A straight red banner with a pale name on it that can't be read at this size.
        banner = side & (np.abs(p[:, 2] - 6.2) < 1.2) & (np.abs(p[:, 0]) < 3.4)
        out[banner] = colour("#c8202e")
        out[banner & (np.abs(p[:, 2] - 6.2) < 0.4) & (np.abs(p[:, 0]) < 2.3)] = colour("#fbf3e4")
        along = (p[:, 0] - 2.6) * 0.8 + (p[:, 2] - 1.9) * 0.6
        across = -(p[:, 0] - 2.6) * 0.6 + (p[:, 2] - 1.9) * 0.8
        leaf = side & (np.abs(across) < 0.8 * np.clip(1 - np.abs(along) / 1.9, 0, 1))
        out[leaf] = colour("#3e8e41")
        out[side & (np.abs(p[:, 2] - 3.2) < 0.35) & (np.abs(p[:, 0] + 0.8) < 2.4)] = colour("#7a3a10")
        return out
    return [(rounded((-4.8, -2.6, 0), (4.8, 2.6, 9), 0.45), paint)]


def calyx(z, r, tone="#3e8e41"):
    a = np.linspace(0, 6.28, 6)[:-1]
    return [(tube((0, 0, z), (np.cos(x) * r, np.sin(x) * r, z - 0.2), 0.62, 0.22), flat(tone)) for x in a] + [(tube((0, 0, z), (0.5, 0, z + 1.8), 0.5, 0.4), flat(tone))]


def f_tomato(frame):
    return fruit("#d6382e", (6.5, 6.5, 5.4), 5.4) + calyx(10.6, 3)


def f_cucumber(frame):
    return [(tube((-10, 0, 3), (10, 0, 3), 2.8, 2.6), lambda p: np.where((((p[:, 0] + 40) % 4 < 1) | (noise3(p, 1.8, 3) > 0.66))[..., None], colour("#5aa652"), colour("#3e8a3e"))), (ell((-10.4, 0, 3), (1.4, 1.6, 1.6)), flat("#2f6f32"))]


def f_onion(frame):
    layers = lambda p: np.where((np.abs(((np.arctan2(p[:, 0], p[:, 1]) + 7) % 0.7) - 0.35) < 0.07)[..., None], colour("#a8702a"), tint("#c98d3a", 0.14, 0.7, 1)(p))
    return [(smooth_union([ell((0, 0, 5.2), (6, 6, 5.2)), tube((0, 0, 9.5), (0.3, 0, 13.5), 1.3, 0.3)], 0.9), layers), (ell((0, 0, 0.8), (1.6, 1.6, 0.7)), flat("#8a6a48"))]


def f_cabbage(frame):
    def leaves(p):
        out = tint("#8fc26a", 0.2, 0.6, 2)(p)
        out[np.abs(np.sin(np.arctan2(p[:, 0], p[:, 1]) * 5 + p[:, 2] * 0.9)) < 0.12] = colour("#d8ecb4")
        return out
    parts = [(fur(ell((0, 0, 6.6), (7.2, 7.2, 6.4)), 0.6, 0.5, 2), leaves)]
    for x, y, z in ((-5, 3, 4), (5, -3, 5), (3, 5, 8)):
        parts.append((fur(ell((x, y, z), (3.6, 3.6, 2.6)), 0.4, 0.7, x), tint("#6fa84f", 0.2, 0.8, 4)))
    return parts


def f_orange(frame):
    return fruit("#ee8a2e", (6.2, 6.2, 6), 6, "#3e6a2e", specks="#d9761f")


def f_pear(frame):
    return [(smooth_union([ell((0, 0, 4.8), (5.4, 5.4, 4.8)), tube((0, 0, 7), (0, 0, 12), 4, 2.2)], 1.6), lambda p: np.where((noise3(p, 2.8, 4) > 0.66)[..., None], colour("#8e9440"), mix(tint("#c2c94e", 0.14, 0.7, 2)(p), np.tile(colour("#d9a24e"), (len(p), 1)), np.clip((p[:, 1] + p[:, 0] - 2) / 5, 0, 0.6)))),
            (tube((0, 0, 13.4), (0.8, -0.3, 15.8), 0.5, 0.4), flat("#5c3a1e"))]


def f_lemon(frame):
    return [(smooth_union([ell((0, 0, 4.6), (7, 4.6, 4.4)), ell((7.2, 0, 4.6), (1.3, 1.4, 1.3)), ell((-7.2, 0, 4.6), (1.3, 1.4, 1.3))], 0.9), lambda p: np.where((noise3(p, 3, 2) > 0.67)[..., None], colour("#d6b42a"), tint("#f2d23a", 0.1, 0.8, 1)(p)))]


def f_strawberry(frame):
    """A few loose strawberries in a heap, big enough to know in a crate: red, with pale seeds and a green top each."""
    seeds = lambda p: np.where(((np.round(p[:, 0] * 2.4) + 2 * np.round(p[:, 1] * 2.4) + 3 * np.round(p[:, 2] * 2.4)) % 6 == 0)[..., None], colour("#f0d48a"), colour("#d9283a"))
    parts = []
    for x, y, z in ((-3.4, -1.6, 2.8), (3.2, -1.8, 2.8), (0, 2.6, 2.8), (-0.2, -0.4, 6.4)):
        # Wider at the top than at the tip, as a strawberry is.
        parts.append((smooth_union([ell((x, y, z), (2.7, 2.7, 1.9)), ell((x, y, z - 2.3), (1.6, 1.6, 1.4)), ell((x, y, z - 3.6), (0.7, 0.7, 0.7))], 1), seeds))
        parts.append((ell((x, y, z + 2), (1.3, 1.3, 0.45)), flat("#3e8e41")))
    return parts


def f_grapes(frame):
    parts = []
    for i, (x, y, z) in enumerate(((0, 0, 3), (-2.3, 0.5, 5.4), (2.3, -0.5, 5.4), (0, 2.3, 5.6), (0, -2.3, 5.4), (-4, 1, 8), (4, -1, 8), (-1.5, 2.8, 8.2), (1.5, -2.8, 8.2), (-2, -1.5, 10.6), (2, 1.5, 10.6), (0, 0, 11.4))):
        parts.append((ell((x, y, z), (2, 2, 2.1)), lambda p, X=x, Z=z: np.where((((p[:, 0] - X + 0.7) / 0.6) ** 2 + ((p[:, 2] - Z - 0.9) / 0.6) ** 2 < 1)[..., None], colour("#b58ad8"), colour("#6e3f9a" if i % 2 else "#7e4aaa"))))
    return parts + [(tube((0, 0, 12.6), (0.6, -0.4, 15), 0.5, 0.4), flat("#5c3a1e")), (ell((3, -1, 14), (3, 1.4, 0.7)), flat("#3e8e41"))]


def f_juice(frame):
    def paint(p):
        out = np.tile(colour("#f2a23a"), (len(p), 1))
        out[p[:, 2] > 10] = colour("#dfeef2")
        fruit_on = ((p[:, 0] + 0.6) ** 2 + (p[:, 2] - 5.6) ** 2) < 5
        out[fruit_on] = colour("#ee7a1e")
        out[fruit_on & (np.abs(np.sin(np.arctan2(p[:, 0] + 0.6, p[:, 2] - 5.6) * 4)) < 0.14)] = colour("#fbe0a8")
        return out
    return [(rounded((-3.8, -3.8, 0), (3.8, 3.8, 12), 1.1), paint), (tube((1.4, 0, 9), (3.4, 0.4, 16.5), 0.45, 0.45), lambda p: np.where((((p[:, 2] + 40) % 1.6) < 0.8)[..., None], colour("#d13a30"), colour("#f6f2e6")))]


def f_reindeermeat(frame):
    pieces = [(fur(ell((x, y, 2), (2, 1.5, 1)), 0.2, 2, x), lambda p: np.where((noise3(p, 2.6, 4) > 0.64)[..., None], colour("#5e2018"), colour("#8a3226"))) for x, y in ((-2.8, -1.8), (0.4, -2.2), (3, -1.2), (-2.2, 1.8), (1, 1.8), (3.4, 1.8))]
    return plate(pieces)


def f_smokedmeat(frame):
    """Savuliha: dark smoked slices with a paler middle, overlapping on the plate."""
    def slice_paint(x, y):
        def paint(p):
            d = np.hypot((p[:, 0] - x) / 2.8, (p[:, 1] - y) / 2.1)
            out = tint("#7a3a24", 0.2, 1.8, 4)(p)
            out[d > 0.72] = colour("#2c1a12")
            return out
        return paint
    return plate([(ell((x, y, 1.5 + i * 0.28), (2.9, 2.2, 0.75)), slice_paint(x, y)) for i, (x, y) in enumerate(((-3, -1.6), (-0.8, -0.6), (1.4, -1.4), (3.2, 0.6), (0.6, 1.8), (-2.4, 1.6)))])


def f_steak(frame):
    def paint(p):
        d = np.hypot(p[:, 0] / 6.2, p[:, 1] / 5.2)
        out = np.where((d > 0.74)[..., None], colour("#f6e8c8"), tint("#a02e26", 0.2, 1, 2)(p))
        out[(d <= 0.74) & (noise3(p, np.array([2.6, 0.9, 1]), 3) > 0.64)] = colour("#d8887a")
        return out
    return plate([(ell((0, 0, 2.3), (6.2, 5.2, 1.6)), paint)])


def f_mince(frame):
    return plate([(fur(ell((0, 0, 3), (5.2, 4.8, 2.8)), 0.8, 1.6, 2), lambda p: np.where((noise3(p, 3, 6) > 0.5)[..., None], colour("#d98a7e"), colour("#b5544a")))], 6.8)


def f_pork(frame):
    def paint(p):
        return np.where((np.hypot((p[:, 0] + 1) / 5, p[:, 1] / 4) > 0.8)[..., None], colour("#f6eedd"), tint("#e27f7a", 0.14, 1, 3)(p))
    return plate([(ell((-1, 0, 2.2), (5, 4, 1.3)), paint), (tube((3.4, -0.4, 2.4), (6.6, -0.8, 2.4), 0.9, 0.8), flat("#f4f1e8")), (ell((6.8, -0.8, 2.4), (1.2, 1.2, 1)), flat("#f4f1e8"))])


def f_chocolate(frame):
    def paint(p):
        out = np.tile(colour("#5a3a22"), (len(p), 1))
        lines = (np.abs(((p[:, 0] + 14) % 3.5) - 1.75) < 0.25) | (np.abs(((p[:, 1] + 8) % 2.67) - 1.33) < 0.22)
        out[lines] = colour("#3f2616")
        foil = p[:, 0] < 0
        out[foil] = colour("#2f5fa8")
        out[foil & (np.abs(p[:, 0] + 3.5) < 0.6)] = colour("#f2c14e")
        return out
    return [(rounded((-7, -4, 0), (7, 4, 2), 0.28), paint)]


def f_candy(frame):
    parts = []
    for x, y, z, c in ((-3.2, 2, 2.2, "#d8588a"), (3.4, 1.4, 2.2, "#f2c14e"), (0, -3, 2.2, "#3e8a4e"), (0.2, 0.8, 6, "#d13a30")):
        parts.append((ell((x, y, z), (2.6, 2.2, 2.2)), lambda p, X=x, C=c: np.where((np.abs(((p[:, 0] - X + p[:, 2] * 0.8 + 40) % 1.6) - 0.8) < 0.22)[..., None], colour("#f4f1e8"), colour(C))))
        for s in (-1, 1):
            parts.append((tube((x + s * 2.4, y, z), (x + s * 4.2, y, z), 0.5, 1.2), flat("#f4f1e8")))
    return parts


def f_cookie(frame):
    parts = []
    for i in range(3):
        y = -3 + i * 3
        parts.append((tube((0, y, 2.4), (0, y + 0.5, 3), 5, 5), lambda p: np.where((noise3(p, 1.9, 7) > 0.65)[..., None], colour("#3e2614"), tint("#c98d4a", 0.2, 1.3, 3)(p))))
    return parts


def f_cake(frame):
    def paint(p):
        out = tint("#f6eedd", 0.06, 0.8, 1)(p)
        out[(p[:, 2] > 3.2) & (p[:, 2] < 4.2)] = colour("#d8588a")
        return out
    parts = [(rounded((-6.5, -6.5, 0), (6.5, 6.5, 0.6), 0.2), flat("#e6dfc8")), (rounded((-5, -5, 0.6), (5, 5, 7), 1.8), paint)]
    for x, y in ((-2.4, -2.4), (2.4, -2.4), (-2.4, 2.4), (2.4, 2.4)):
        parts.append((ell((x, y, 7.6), (1.2, 1.2, 1.1)), flat("#d9283a")))
    return parts


def f_soda(frame):
    def glass(p):
        out = np.tile(colour("#3e2214"), (len(p), 1))
        band = (p[:, 2] > 3.4) & (p[:, 2] < 7.4)
        out[band] = colour("#d13a30")
        out[band & (np.abs(np.sin(p[:, 0] * 1.2 + p[:, 2] * 1.3)) < 0.14)] = colour("#f4f1e8")
        out[(p[:, 2] < 12) & (p[:, 0] < -1.8)] = colour("#6e4228")
        return out
    body = smooth_union([tube((0, 0, 1.6), (0, 0, 9), 3, 3), tube((0, 0, 9), (0, 0, 14), 3, 1.1)], 0.9)
    return [(body, glass), (tube((0, 0, 14), (0, 0, 15.2), 1.2, 1.2), flat("#d13a30"))]


def f_pizza(frame):
    parts = [(ell((0, 0, 1.3), (9, 9, 1.3)), tint("#d9a862", 0.2, 1, 2)), (ell((0, 0, 2.1), (7.6, 7.6, 0.9)), lambda p: np.where((noise3(p, 1.4, 3) > 0.52)[..., None], colour("#f2d27a"), colour("#d9472e")))]
    parts += [(ell((x, y, 2.9), (1.5, 1.5, 0.42)), flat("#8e1f1a")) for x, y in ((-3, -2), (3, -3), (0, 3), (4, 2.5), (-4.5, 2))]
    parts += [(ell((x, y, 2.9), (0.8, 0.5, 0.3)), flat("#3e8e41")) for x, y in ((1.6, -0.6), (-1.6, 3.6), (-1.4, -4.6), (4.4, -0.8))]
    return parts


def f_mushroom(frame):
    def cap(p):
        out = tint("#e6dcc4", 0.14, 0.8, 2)(p)
        out[p[:, 2] < 6.2] = colour("#b39a78")
        gills = (p[:, 2] < 6.2) & (np.abs(((np.arctan2(p[:, 0], p[:, 1]) + 7) % 0.4) - 0.2) < 0.06)
        out[gills] = colour("#8a7458")
        return out
    return [(tube((0, 0, 0.5), (0, 0, 6), 2.2, 2.6), tint("#efe6d4", 0.1, 1, 1)), (ell((0, 0, 7), (6.5, 6.5, 4)), cap)]


def f_lingonberry(frame):
    parts = [(ell((x, y, z), (2.4, 2.4, 2.3)), tint("#c92f42", 0.14, 1, x)) for x, y, z in ((-3, 2, 2.4), (3, 2, 2.4), (0, -2.6, 2.4), (-3, -2.4, 2.4), (3, -2.2, 2.4), (0, 2.6, 2.4), (-1.4, 0, 5.8), (1.8, 0.5, 5.8), (0, 0, 9))]
    return parts + [(ell((1.5, -1.5, 11), (2.8, 1.2, 0.5)), flat("#2f6f32")), (ell((-2, 1.5, 10.4), (2.4, 1, 0.5)), flat("#3e8e41"))]


def f_cloudberry(frame):
    a = np.linspace(0, 6.28, 6)[:-1]
    parts = [(tube((0, 0, 0.8), (np.cos(x) * 7.5, np.sin(x) * 7.5, 0.5), 1.1, 0.5), flat("#3e8e41")) for x in a]
    parts += [(ell((x, y, z), (r, r, r)), lambda p: np.where((noise3(p, 2.6, 5) > 0.62)[..., None], colour("#f6c67a"), colour("#e89a2e"))) for x, y, z, r in ((0, 0, 4.6, 3.6), (-3.4, 1.4, 5.4, 2.5), (3.4, 1.4, 5.4, 2.5), (-2, -3, 5.4, 2.5), (2.2, -3, 5.4, 2.5), (0, 3.4, 5.8, 2.5), (-1.8, 0.8, 8.4, 2.2), (1.8, 0.2, 8.6, 2.2))]
    return parts


def f_jam(frame):
    def paint(p):
        out = np.tile(colour("#b0263a"), (len(p), 1))
        band = (p[:, 2] > 3) & (p[:, 2] < 7)
        out[band] = colour("#f4f1e8")
        out[band & (((p[:, 0] / 1.3) ** 2 + ((p[:, 2] - 5) / 1.2) ** 2) < 1)] = colour("#d9283a")
        return out
    return [(rounded((-4.2, -4.2, 0), (4.2, 4.2, 10), 1.5), paint), (rounded((-3.8, -3.8, 10), (3.8, 3.8, 12), 0.35), lambda p: np.where((np.abs(((np.arctan2(p[:, 0], p[:, 1]) + 7) % 0.5) - 0.25) < 0.06)[..., None], colour("#c9962e"), colour("#f2c14e")))]


def f_bun(frame):
    def paint(p):
        out = tint("#d9a862", 0.18, 0.7, 2)(p)
        swirl = (p[:, 2] > 4.4) & (((np.arctan2(p[:, 1], p[:, 0]) + np.hypot(p[:, 0], p[:, 1]) * 1.5 + 12.56) % 3.14) < 0.9)
        out[swirl] = colour("#a86c32")
        out[(p[:, 2] > 6) & (noise3(p, 3.6, 7) > 0.62)] = colour("#fbf6e8")
        return out
    return [(ell((0, 0, 3.8), (7.4, 7.4, 3.8)), paint)]


def f_pancake(frame):
    parts = [(ell((0.4 * (i % 2), -0.3 * (i % 2), 0.9 + i * 1.4), (8 - i * 0.5, 8 - i * 0.5, 0.95)), tint("#e8c47a" if i % 2 == 0 else "#ddb368", 0.2, 1.1, i)) for i in range(3)]
    return parts + [(ell((0, 0, 4.9), (2.6, 2.6, 0.7)), flat("#d9283a"))]


FOOD_MODELS = {name[2:]: make for name, make in list(globals().items()) if name.startswith("f_")}


# ---------------------------------------------------------------- the shops' things
# Each at the size and place of its model in src/models.js. Those with several kinds are named with the kind after a dash: see modelImage in
# src/world.js. Only ever seen from one side.
def hollowed(outer, inner):
    return lambda p: np.maximum(outer(p), -inner(p))


def shop_basket(low, tone, rim_at, wide=4.2, deep=3):
    """A plastic basket with slots round its sides and a pale rim."""
    x0, x1, y0, y1 = -wide, wide, -deep, deep
    outer = rounded((x0, y0, low), (x1, y1, rim_at), 0.5)
    inner = rounded((x0 + 0.5, y0 + 0.5, low + 0.6), (x1 - 0.5, y1 - 0.5, rim_at + 2), 0.4)
    def paint(p):
        out = tint(tone, 0.12, 0.8, 4)(p)
        out[p[:, 2] > rim_at - 0.8] = colour("#f4f1e8")
        slot = (np.abs(((p[:, 0] + p[:, 1] + 40) % 1.5) - 0.75) < 0.26) & (p[:, 2] > low + 0.7) & (p[:, 2] < rim_at - 1.1)
        out[slot] = out[slot] * 0.5
        return out
    return [(hollowed(outer, inner), paint)]


def basket_stack(count):
    tones = ["#c84a3a", "#3e74c9", "#3e8a4e", "#d18f2e", "#c84a3a"][:count]
    parts = []
    for i, tone in enumerate(tones):
        parts += shop_basket(i * 1.4, tone, i * 1.4 + 3.6)
    top = (count - 1) * 1.4 + 3.6
    for s in (-1, 1):
        parts.append((tube((s * 3.2, 0, top), (0, 0, top + 3.4), 0.25, 0.25), flat("#2c2c36")))
    return parts


def player_basket():
    return shop_basket(0, "#c84a3a", 4) + [(tube((s * 2.4, 0, 4), (0, 0, 7), 0.25, 0.25), flat("#2c2c36")) for s in (-1, 1)]


SAMI = ("#d13a30", "#3e8a4e", "#f2c14e", "#2f5fa8")


def bag_tone(pattern, across, up):
    out = np.zeros((len(across), 3))
    table = np.array([colour(c) for c in SAMI])
    if pattern == "flag":
        centre = across + 0.3
        pick = np.select([centre < -0.7, centre < 0, centre < 0.7], [0, 1, 2], 3)
        out = table[pick].astype(float)
        ring = np.abs(np.hypot(centre, up) - 2.1) < 0.45
        out[ring] = table[np.where(centre < 0, 3, 0)][ring]
    elif pattern == "upright":
        out = table[np.clip(np.floor((across + 3.6) / 1.8).astype(int), 0, 3)].astype(float)
    else:
        out = table[np.clip(np.floor((3.25 - up) / 1.625).astype(int), 0, 3)].astype(float)
    return out


def till_bag(which):
    """A tote or a carrier bag in the Sámi flag's colours, as in src/models.js, with what's in it showing."""
    pattern = ("flag", "upright", "level")[which // 2]
    tote = which % 2 == 0
    k, z = 1.3, 9
    def paint(p):
        out = bag_tone(pattern, p[:, 0] / k, (p[:, 2] - z) / k + 3.25)
        return out * (0.92 + noise3(p, 1.4, 3)[..., None] * 0.14)
    if tote:
        return [(ell((0.2, 0, z), (3.4, 1.1, 1.4)), tint("#c9925a", 0.2, 1, 2)),
                (rounded((-3.6 * k, -1.3 * k, z - 6.5 * k), (3.6 * k, 1.3 * k, z), 0.4), paint)] + \
               [(tube((s * 2 * k, 0, z), (0, 0, z + 3 * k), 0.35, 0.3), flat("#f0e8d6")) for s in (-1, 1)]
    body = smooth_union([ell((0, 0, z - 3.6 * k), (3.7 * k, 1.9 * k, 3.5 * k))], 0.5)
    return [(ell((0, 0, z - 0.6), (1.7, 1.5, 1.4)), tint("#4f9a3e", 0.26, 1.6, 2)), (body, paint)] + \
           [(tube((s * 2.6 * k, 0, z - 1.8 * k), (s * 0.5, 0, z + 2.6 * k), 0.55, 0.3), lambda p, c=SAMI[0]: bag_tone(pattern, p[:, 0] / k, (z - 1.8 * k - z) / k + 3.25 + 0 * p[:, 2])) for s in (-1, 1)]


def till_belt(length_to=8):
    """Black rubber, finely ribbed, running between two steel rails."""
    def paint(p):
        out = tint("#26262c", 0.14, 1.2, 1)(p)
        out[((p[:, 0] + 40) % 1.3) < 0.2] = colour("#16161a")
        out[np.abs(p[:, 1]) > 4.4] = colour("#a4adb5")
        return out
    return [(rounded((-8, -5, -0.2), (length_to, 5, 0.55), 0.08), paint)]


def till_register():
    """A till: a body with its keys, two screens on a stalk, and a card reader with a scanner window."""
    def body_paint(p):
        out = tint("#d6d3ca", 0.08, 0.7, 2)(p)
        return out
    def top_paint(p):
        out = np.tile(colour("#3e3e48"), (len(p), 1))
        key = (((p[:, 0] + 40) % 1) < 0.72) & (((p[:, 1] + 40) % 1) < 0.72) & (p[:, 2] > 3.5)
        out[key] = colour("#b8bcc4")
        out[key & ((p[:, 0] > 2) & (p[:, 1] > 0.6))] = colour("#d13a30")
        return out
    def screen(tone):
        def paint(p):
            out = np.tile(colour("#2c2c34"), (len(p), 1))
            on = (np.abs(p[:, 0]) < 2.5) & (p[:, 2] > 7.7) & (p[:, 2] < 10.3)
            out[on] = colour(tone)
            lines = on & (((p[:, 2] + 40) % 0.8) < 0.14)
            out[lines] = out[lines] * 0.76
            return out
        return paint
    def reader(p):
        out = np.tile(colour("#55555f"), (len(p), 1))
        out[np.hypot(p[:, 0] - 6.6, p[:, 1]) < 1.1] = colour("#d13a30")
        return out
    return [(rounded((-4, -3, 0), (4, 3, 3), 0.5), body_paint), (rounded((-3, -2.2, 3), (3, 2.2, 3.6), 0.2), top_paint),
            (tube((0, -1.8, 3.5), (0, -1.8, 7), 0.6, 0.5), flat("#8e8e96")),
            (rounded((-3, -2.3, 7), (3, -1.2, 11), 0.3), screen("#7fd6a0")), (rounded((-3, -0.8, 7), (3, 0.4, 11), 0.3), screen("#bfe6f2")),
            (rounded((4.6, -2.4, 0), (8.6, 2.4, 1.3), 0.3), reader)]


def store_mat():
    def paint(p):
        out = tint("#4a5560", 0.14, 1.4, 1)(p)
        out[((p[:, 0] + 40) % 1.6) < 0.5] = colour("#3a444e")
        out[(np.abs(p[:, 0]) > 11.6) | (np.abs(p[:, 1]) > 5.8)] = colour("#2f3840")
        return out
    return [(rounded((-13, -7, 0), (13, 7, 0.5), 0.2), paint)]


def store_door():
    """Two sliding glass doors in a steel frame, with the green sign over them."""
    steel = lambda p: tint("#5a6670", 0.08, 0.5, 1)(p)
    parts = [(rounded((s * 17 - 1.2, -1.2, 0), (s * 17 + 1.2, 1.2, 32), 0.3), steel) for s in (-1, 1)]
    parts.append((rounded((-18.2, -1.2, 32), (18.2, 1.2, 35), 0.4), steel))
    parts.append((rounded((-4, 1.3, 32.6), (4, 1.8, 34.6), 0.2), tint("#3e9a5e", 0.08, 0.5, 2)))
    for s in (-1, 1):
        def pane(p, s=s):
            x, z = p[:, 0], p[:, 2]
            out = np.tile(colour("#bfe0ec"), (len(p), 1)) * (0.96 + 0.08 * (z / 32))[..., None]
            streak = np.exp(-((((x - s * 12) - (z - 16) * 0.3) / 0.9) ** 2)) * 0.5 + np.exp(-((((x - s * 12 + 2.2) - (z - 16) * 0.3) / 0.35) ** 2)) * 0.4
            out = out * (1 - streak[..., None]) + np.array(colour("#f0f8fb")) * streak[..., None]
            out[(np.abs(x - s * 12) > 3.2) | (z < 1.5) | (z > 30.5)] = colour("#7c8a94")
            out[(np.abs(x - s * 9) < 0.3) & (z > 10) & (z < 20)] = colour("#d8dcde")
            return out
        parts.append((rounded((s * 12 - 3.8, -0.5, 0.5), (s * 12 + 3.8, 0.5, 31.5), 0.1), pane))
    return parts


def staff_door():
    def wood(p):
        out = tint("#8e6a4a", 0.14, 0.5, 3)(p)
        grain = np.abs(((p[:, 1] + 40) % 3.2) - 1.6) < 0.14
        out[grain] = out[grain] * 0.84
        return out
    def notice(p):
        out = np.tile(colour("#f4f1e8"), (len(p), 1))
        out[np.hypot(p[:, 1], p[:, 2] - 22) < 2.2] = colour("#d13a30")
        return out
    return [(rounded((-0.6, -11, 0), (0.6, 11, 30), 0.2), flat("#5a6670")), (rounded((-0.9, -9.5, 0.5), (0.9, 9.5, 28.5), 0.2), wood),
            (rounded((0.8, -4, 19), (1.2, 4, 25), 0.1), notice), (ell((1.2, -6.5, 13), (0.6, 0.9, 0.9)), flat("#e6c15a"))]


def cardboard(low, high, tone):
    def paint(p):
        out = tint(tone, 0.14, 0.5, 5)(p)
        out[np.abs(p[:, 1] - (low[1] + high[1]) / 2) < 0.45] = colour("#e0cda8")
        return out
    return (rounded(low, high, 0.25), paint)


def stock_trolley(boxes):
    steel = flat("#8e8e96")
    parts = [(ell((x, y, 1), (0.9, 0.9, 0.9)), flat("#2c2c36")) for x in (-5, 5) for y in (-3.5, 3.5)]
    parts.append((rounded((-6.5, -4.5, 2), (6.5, 4.5, 3.2), 0.2), steel))
    if boxes > 0:
        parts.append(cardboard((-5.5, -3.8, 3.2), (0, 3.8, 8.5), "#b9956a"))
    if boxes > 1:
        parts.append(cardboard((0.5, -3.2, 3.2), (5.5, 3.2, 7), "#c9a57a"))
    if boxes > 2:
        parts.append(cardboard((-3.5, -3, 8.5), (3, 3, 11.5), "#a8835a"))
    rail = flat("#5a6670")
    parts += [(tube((6.5, -4.5, 3.2), (7.5, -4.5, 13), 0.35, 0.35), rail), (tube((6.5, 4.5, 3.2), (7.5, 4.5, 13), 0.35, 0.35), rail), (tube((7.5, -4.5, 13), (7.5, 4.5, 13), 0.35, 0.35), rail)]
    return parts


def meat_board():
    def board(p):
        out = tint("#b98249", 0.18, 0.5, 6)(p)
        grain = np.abs(((p[:, 1] + 40) % 1.8) - 0.9) < 0.1
        out[grain] = out[grain] * 0.84
        return out
    def joint(p):
        out = tint("#a83a32", 0.16, 1.2, 4)(p)
        out[np.abs(((p[:, 0] + 30) % 3.4) - 1.7) < 0.3] = colour("#f0d8cc")
        marble = noise3(p, 1.8, 7) > 0.66
        out[marble] = out[marble] * 0.86 + colour("#f0d8cc") * 0.14
        return out
    return [(rounded((-7, -5.5, 0), (7, 5.5, 1.2), 0.2), board), (ell((-0.5, 0, 4.6), (5.6, 4, 3.6)), joint),
            (rounded((3, -3, 1.2), (3.8, 3, 4.6), 0.1), tint("#b84a40", 0.12, 1, 2)), (rounded((4.6, -3, 1.2), (5.4, 3, 3.6), 0.1), tint("#b84a40", 0.12, 1, 3))]


def meat_grinder(frame):
    cx, cz = ((0, 3.4), (3.4, 0), (0, -3.4), (-3.4, 0))[frame % 4]
    steel = lambda c: (lambda p: tint(c, 0.06, 0.6, 2)(p))
    mince = lambda p: np.where((noise3(p, 2.4, 3) > 0.52)[..., None], colour("#d07a6e"), colour("#b5544a"))
    return [(rounded((-7, -5.5, 0), (7, 5.5, 1), 0.3), steel("#c9ccd2")), (tube((-2.5, 0, 1), (-2.5, 0, 6.5), 2, 2.4), steel("#8e96a0")),
            (tube((-5, 0, 7.5), (2.4, 0, 7.5), 2.4, 2.1), steel("#a8b0ba")), (tube((-2.5, 0, 9), (-2.5, 0, 12.5), 2, 3.4), steel("#c9ccd2")),
            (ell((-2.5, 0, 12.4), (2.6, 2.6, 0.6)), mince), (tube((-5.5, 0, 7.5), (-6.5, 0, 7.5), 0.5, 0.5), flat("#6a7078")),
            (tube((-6.5, 0, 7.5), (-6.5, cx, 7.5 + cz), 0.4, 0.4), flat("#6a7078")), (ell((-6.5, cx, 7.5 + cz), (0.8, 0.8, 0.8)), flat("#2c2c36")),
            (rounded((3, -3, 1), (7, 3, 2), 0.3), flat("#f4f1e8")), (ell((5, 0, 2.8), (1.9, 2.4, 1.3)), mince)] + \
           [(tube((3.4, -0.8 + i * 1.6, 7), (4.4, -0.8 + i * 1.6, 3.6), 0.3, 0.3), mince) for i in (0, 1)]


# Food small enough for a basket or the till's belt.
GOODS = {
    "apple": lambda: [(ell((0, 0, 1.7), (1.25, 1.25, 1.2)), tint("#d13a30", 0.16, 1, 1))],
    "orange": lambda: [(ell((0, 0, 1.65), (1.16, 1.16, 1.16)), tint("#e8902e", 0.14, 3, 2))],
    "milk": lambda: [(rounded((-1.1, -1.1, 0.5), (1.1, 1.1, 4.5), 0.2), lambda p: np.where((p[:, 2] < 2.3)[..., None], colour("#3e74c9"), colour("#f4f1e8")))],
    "bread": lambda: [(tube((-1.65, 0, 1.4), (1.65, 0.5, 1.8), 1.1, 1), tint("#c9925a", 0.22, 1.2, 3))],
    "cheese": lambda: [(rounded((-1.3, -1, 0.5), (1.3, 1, 2.2), 0.2), tint("#f2c14e", 0.12, 1.2, 4))],
    "greens": lambda: [(ell((0, 0, 1.4), (1.45, 1.45, 1.1)), tint("#4f9a3e", 0.3, 2.2, 5))],
    "parcel": lambda: [(rounded((-1.45, -1.1, 0.5), (1.45, 1.1, 2.5), 0.2), lambda p: np.where((np.abs(p[:, 0]) < 0.2)[..., None], colour("#e0cda8"), colour("#b98a56")))],
    "mitten": lambda: [(ell((0, 0, 1.6), (1.3, 1, 1.55)), tint("#2f5fa8", 0.2, 2.4, 6))],
    "rope": lambda: [(tube((-1.2, 0, 1.4), (1.2, 0, 1.4), 1.2, 1.2), lambda p: np.where((((p[:, 0] + p[:, 2] + 40) % 0.8) < 0.26)[..., None], colour("#bda87a"), colour("#d8c79a")))],
}
# Ten backpacks for the classmates, with a picture on the front: Sámi ones in the flag's colours and in a gákti's bands, and some with the kinds of things
# films and shows for children are about. All drawn here, with no real film's characters in them.
PACK_W, PACK_H = 128, 176


def _pack_picture(which):
    picture = Image.new("RGB", (PACK_W, PACK_H), "#333333")
    d = ImageDraw.Draw(picture)
    w, h = PACK_W, PACK_H
    star = lambda x, y, r, c: d.polygon([(x + (r if i % 2 == 0 else r * 0.4) * np.cos(i * np.pi / 5 - np.pi / 2), y + (r if i % 2 == 0 else r * 0.4) * np.sin(i * np.pi / 5 - np.pi / 2)) for i in range(10)], fill=c)
    if which == 0:  # the Sámi flag
        for x0, x1, c in ((0, 0.44, "#dc241f"), (0.44, 0.54, "#007229"), (0.54, 0.64, "#ffce00"), (0.64, 1, "#0035ad")):
            d.rectangle((x0 * w, 0, x1 * w, h), fill=c)
        cx, cy, r = 0.5 * w, 0.42 * h, 34
        d.arc((cx - r, cy - r, cx + r, cy + r), 90, 270, fill="#0035ad", width=11)
        d.arc((cx - r, cy - r, cx + r, cy + r), -90, 90, fill="#dc241f", width=11)
    elif which == 1:  # a gákti's blue with its bands
        d.rectangle((0, 0, w, h), fill="#2450a6")
        for y, c, t in ((0.16, "#bb2a2d", 16), (0.25, "#ecb92e", 7), (0.72, "#ecb92e", 7), (0.76, "#bb2a2d", 18), (0.88, "#fbf6e8", 6)):
            d.rectangle((0, y * h, w, y * h + t), fill=c)
        for x in range(8, w, 26):
            d.polygon([(x, 0.34 * h), (x + 11, 0.44 * h), (x, 0.54 * h), (x - 11, 0.44 * h)], fill="#ecb92e" if (x // 26) % 2 else "#bb2a2d")
    elif which == 2:  # the flag's stripes, going down
        for i, c in enumerate(("#dc241f", "#007229", "#ffce00", "#0035ad")):
            d.rectangle((i * w / 4, 0, (i + 1) * w / 4, h), fill=c)
    elif which == 3:  # a reindeer under the midnight sun
        d.rectangle((0, 0, w, h), fill="#f0a64a")
        d.ellipse((30, 22, 98, 90), fill="#ffe27a")
        d.rectangle((0, 130, w, h), fill="#3a5a4a")
        ink = "#2a1c18"
        d.ellipse((30, 92, 92, 124), fill=ink)
        for x in (38, 48, 74, 84):
            d.rectangle((x, 118, x + 6, 148), fill=ink)
        d.polygon([(84, 100), (92, 62), (106, 62), (100, 106)], fill=ink)
        d.ellipse((90, 52, 116, 72), fill=ink)
        for dx, top in ((0, 20), (10, 28), (-8, 30)):
            d.line((98, 56, 98 + dx, top), fill=ink, width=4)
        d.line((98, 38, 112, 30), fill=ink, width=3)
    elif which == 4:  # the northern lights
        d.rectangle((0, 0, w, h), fill="#0c1a3a")
        for i, c in enumerate(("#39d98a", "#5ae8b0", "#8a6ae0")):
            points = [(x, 46 + i * 26 + 16 * np.sin(x * 0.07 + i)) for x in range(0, w + 8, 8)]
            d.line(points, fill=c, width=16 - i * 3)
        for x, y in ((18, 16), (64, 22), (110, 12), (92, 40), (30, 34)):
            star(x, y, 4, "#fbf6e8")
        d.polygon([(0, h), (0, 138), (40, 118), (84, 142), (128, 126), (128, h)], fill="#17263f")
    elif which == 5:  # space: a rocket
        d.rectangle((0, 0, w, h), fill="#141433")
        for x, y in ((16, 20), (106, 30), (24, 112), (112, 124), (60, 14), (98, 150)):
            star(x, y, 5, "#ffe27a")
        d.ellipse((-20, 132, 44, 196), fill="#c9722e")
        d.polygon([(64, 18), (88, 64), (88, 118), (40, 118), (40, 64)], fill="#eceff2")
        d.polygon([(64, 18), (82, 54), (46, 54)], fill="#d13a30")
        d.polygon([(40, 92), (22, 130), (40, 118)], fill="#d13a30")
        d.polygon([(88, 92), (106, 130), (88, 118)], fill="#d13a30")
        d.ellipse((52, 66, 76, 90), fill="#4fb4e8", outline="#30506a", width=4)
        d.polygon([(48, 118), (80, 118), (64, 156)], fill="#f2a12e")
    elif which == 6:  # a friendly dinosaur
        d.rectangle((0, 0, w, h), fill="#9fd8e8")
        d.rectangle((0, 136, w, h), fill="#7cb84e")
        ink = "#3f9a4a"
        d.ellipse((26, 78, 100, 128), fill=ink)
        d.polygon([(84, 92), (94, 42), (112, 42), (106, 104)], fill=ink)
        d.ellipse((88, 28, 122, 54), fill=ink)
        d.polygon([(30, 100), (2, 126), (36, 120)], fill=ink)
        for x in (40, 54, 72, 86):
            d.rectangle((x, 120, x + 9, 146), fill=ink)
        for x, y in ((40, 76), (56, 72), (72, 74), (88, 70), (96, 56)):
            d.polygon([(x - 7, y + 6), (x, y - 8), (x + 7, y + 6)], fill="#f2c14e")
        d.ellipse((106, 34, 113, 41), fill="#1d1420")
    elif which == 7:  # a robot
        d.rectangle((0, 0, w, h), fill="#2f8a8e")
        d.rectangle((34, 44, 94, 90), fill="#d8dde6", outline="#30404a", width=4)
        d.ellipse((44, 54, 58, 68), fill="#ffce00", outline="#30404a", width=3)
        d.ellipse((70, 54, 84, 68), fill="#ffce00", outline="#30404a", width=3)
        d.rectangle((48, 76, 80, 82), fill="#30404a")
        d.line((64, 44, 64, 24), fill="#30404a", width=4)
        d.ellipse((58, 14, 70, 26), fill="#d13a30")
        d.rectangle((26, 96, 102, 150), fill="#b8bfc9", outline="#30404a", width=4)
        d.rectangle((44, 108, 84, 134), fill="#30404a")
        for i, c in enumerate(("#d13a30", "#ffce00", "#39d98a")):
            d.ellipse((50 + i * 11, 116, 58 + i * 11, 124), fill=c)
    elif which == 8:  # a rainbow and stars
        d.rectangle((0, 0, w, h), fill="#fbd7e8")
        for i, c in enumerate(("#e4483b", "#f2a12e", "#f7d84a", "#4fb45a", "#4f80c8", "#8a5ac0")):
            r = 62 - i * 9
            d.arc((64 - r, 92 - r, 64 + r, 92 + r), 180, 360, fill=c, width=9)
        star(26, 126, 13, "#e85a9a")
        star(66, 134, 16, "#ffffff")
        star(104, 122, 12, "#8a5ac0")
    else:  # a racing car
        d.rectangle((0, 0, w, h), fill="#20242c")
        d.rectangle((52, 0, 76, h), fill="#3a404a")
        for y in range(4, h, 28):
            d.rectangle((62, y, 66, y + 14), fill="#f7d84a")
        d.rounded_rectangle((26, 60, 102, 96), 10, fill="#d13a30")
        d.polygon([(42, 60), (52, 40), (80, 40), (88, 60)], fill="#bfe6f2", outline="#20242c")
        d.ellipse((34, 86, 56, 108), fill="#101014", outline="#c8ced3", width=4)
        d.ellipse((74, 86, 96, 108), fill="#101014", outline="#c8ced3", width=4)
        d.ellipse((54, 64, 76, 84), fill="#fbf6e8")
        d.text((65, 74), "7", fill="#20242c", font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16), anchor="mm")
    return np.array(picture)


PACK_TONES = (("#a81f1a", "#20307a"), ("#1c3f86", "#a82428"), ("#20307a", "#d8a81e"), ("#7a4a22", "#3a5a4a"), ("#0c1a3a", "#39a878"), ("#1c1c44", "#b0352a"), ("#3f7a4a", "#d8a830"), ("#20686c", "#30404a"), ("#c85a8e", "#6a4aa0"), ("#262a32", "#c02f28"))


def backpack(which):
    """A school backpack standing on the floor: a soft body, a padded front pocket with its picture, a side pocket with a bottle, a handle, straps and zips."""
    main, trim = PACK_TONES[which]
    art = _pack_picture(which)
    body = smooth_union([rounded((-4.8, -2.6, 0.2), (4.8, 2.6, 11), 1.6), ell((0, 0, 11.4), (4.5, 2.5, 2.2))], 0.8)
    def body_paint(p):
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        out = tint(main, 0.1, 0.9, which)(p)
        # The picture goes on the front of the body above the pocket as well as on the pocket, and the zip goes over the top.
        front = (y > 1.2) & (np.abs(x) < 4.1) & (z > 0.8) & (z < 12.2)
        u = np.clip(((x + 4.1) / 8.2 * PACK_W).astype(int), 0, PACK_W - 1)
        v = np.clip(((12.2 - z) / 11.4 * PACK_H).astype(int), 0, PACK_H - 1)
        out[front] = art[v[front], u[front]]
        zip_line = (np.abs(np.hypot(x / 4.4, (z - 7.6) / 5.2) - 1) < 0.05) & (y > 0.2)
        out[zip_line] = colour(trim)
        seam = (np.abs(y) < 0.18) & (z > 6)
        out[seam] = colour(trim)
        return out * (0.95 + noise3(p, 3, 7)[..., None] * 0.08)
    def pocket_paint(p):
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        out = np.full((len(p), 3), 0.0)
        u = np.clip(((x + 4.1) / 8.2 * PACK_W).astype(int), 0, PACK_W - 1)
        v = np.clip(((12.2 - z) / 11.4 * PACK_H).astype(int), 0, PACK_H - 1)
        out[:] = art[v, u]
        out[(np.abs(z - 5.9) < 0.22) | (np.abs(np.abs(x) - 3.25) < 0.14)] = colour(trim)
        return out
    parts = [(body, body_paint), (rounded((-3.5, 2, 0.9), (3.5, 3.5, 6.2), 0.8), pocket_paint), (rounded((-4.9, -2, 0.1), (4.9, 2, 1), 0.3), flat(trim))]
    # A side pocket with a bottle in it.
    parts += [(rounded((4.4, -1.5, 0.6), (5.7, 1.5, 4.2), 0.4), tint(trim, 0.1, 1, 2)), (tube((5.1, 0, 3.6), (5.1, 0, 7), 0.75, 0.65), flat("#bfe0ec")), (tube((5.1, 0, 7), (5.1, 0, 7.8), 0.45, 0.45), flat("#d13a30"))]
    # The handle at the top, and the straps down the back.
    parts.append((tube((-1.8, -0.8, 13.2), (0, -0.8, 14.8), 0.32, 0.32), flat(trim)))
    parts.append((tube((1.8, -0.8, 13.2), (0, -0.8, 14.8), 0.32, 0.32), flat(trim)))
    parts += [(tube((s * 2.4, -2.8, 11.4), (s * 2.8, -3.4, 1.4), 0.6, 0.55), flat(trim)) for s in (-1, 1)]
    parts += [(rounded((s * 1.1 - 0.5, 3.3, 5.4), (s * 1.1 + 0.5, 3.8, 6.3), 0.1), flat("#c8ced3")) for s in (-1, 1)]
    return parts


SHOP_THINGS = {"till_register": till_register, "till_belt": till_belt, "till_belt_end": lambda: till_belt(-1), "store_mat": store_mat, "store_door": store_door, "staff_door": staff_door, "player_basket": player_basket, "meat_board": meat_board}
SHOP_THINGS.update({f"basket_stack-{n}": (lambda n=n: basket_stack(n)) for n in range(1, 6)})
SHOP_THINGS.update({f"till_bag-{n}": (lambda n=n: till_bag(n)) for n in range(6)})
SHOP_THINGS.update({f"stock_trolley-{n}": (lambda n=n: stock_trolley(n)) for n in range(4)})
SHOP_THINGS.update({f"good_{name}": make for name, make in GOODS.items()})


def along_y(make):
    """The same thing, turned to go along y instead of x, for a checkout that runs the other way."""
    swap = lambda p: p[:, [1, 0, 2]]
    return lambda: [((lambda p, f=field: f(swap(p))), (lambda p, c=paint: c(swap(p)))) for field, paint in make()]


SHOP_THINGS.update({"till_belt_up": along_y(till_belt), "till_belt_end_up": along_y(lambda: till_belt(-1)), "till_register_up": along_y(till_register)})
SHOP_THINGS.update({f"backpack-{n}": (lambda n=n: backpack(n)) for n in range(10)})


# --------------------------------------------------------------------- people
# Everyone in a shop or a classroom, from PERSON_LOOKS in src/models.js. Frames: 0 stands, 3 reaches, 4 pays by card, 5 to 8 sit (6 with a hand up,
# 7 and 8 swinging their legs), and 20 to 23 walk. What's carried is drawn over this by the game.
# ------------------------------------------------------- how mammals rest and run
# Their bodies are the same models, with the parts moved. A fox, cat or dog sleeps curled, its nose by its tail; a reindeer, cow or sheep lies
# with its legs under it and its head turned back along its side; a bear lies low with its head on the ground. drop lowers the body to the
# ground, neck is where the head turns, and turn is how far round. See CREDITS.md.
POSES = {
    "boazu": dict(drop=9, head_y=9.6, neck=(0, 8, 17), turn=118, head_down=2.5, tail_y=-8.9, root=(0, -9.5, 16.6), tail_turn=0, graze=62),
    "rieban": dict(drop=3.7, head_y=5.6, neck=(0, 4.5, 8), turn=150, head_down=2.3, tail_y=-6.5, root=(0, -5.5, 6.2), tail_turn=-150, graze=58),
    "guovza": dict(drop=4.3, head_y=8.5, neck=(0, 7, 13), turn=0, head_down=4.5, tail_y=-11, root=(0, -11, 12), tail_turn=0, graze=50),
    "beana": dict(drop=3.6, head_y=5.8, neck=(0, 5, 9), turn=150, head_down=2.6, tail_y=-6, root=(0, -6, 7.6), tail_turn=-120, graze=55),
    "gahttu": dict(drop=3.6, head_y=4.4, neck=(0, 4, 8.6), turn=150, head_down=2.4, tail_y=-5.6, root=(0, -5.4, 6.8), tail_turn=-120, graze=52),
    "njoammil": dict(drop=1.5, head_y=3.6, neck=(0, 3.4, 8), turn=0, head_down=1.6, tail_y=-5.4, root=(0, -5.6, 6), tail_turn=0, graze=48),
    "oarri": dict(drop=0, head_y=99, neck=(0, 1.4, 10), turn=0, head_down=0, tail_y=-3, root=(0, -3, 2), tail_turn=0, graze=0, head_z=9.4),
    "sahpan": dict(drop=1, head_y=3.4, neck=(0, 2.5, 3.4), turn=130, head_down=0.7, tail_y=-4.6, root=(0, -4.5, 2.2), tail_turn=-90, graze=38),
    "savza": dict(drop=2.8, head_y=4.3, neck=(0, 4.2, 8.8), turn=118, head_down=2.3, tail_y=-6, root=(0, -6, 8.4), tail_turn=0, graze=60),
    "gussa": dict(drop=5.7, head_y=7, neck=(0, 6.5, 14), turn=118, head_down=3.4, tail_y=-8.9, root=(0, -9, 13.8), tail_turn=-55, graze=64),
    "spiidni": dict(drop=2.4, head_y=4.4, neck=(0, 4, 7.2), turn=0, head_down=2.4, tail_y=-6.2, root=(0, -6.5, 8), tail_turn=0, graze=50),
}


def centre_of(field):
    """Roughly the middle of a part, however small: found coarsely, then looked at closely."""
    grid = np.mgrid[-24:26:2, -24:26:2, 0:42:2].reshape(3, -1).T.astype(float)
    near = grid[np.argmin(field(grid))]
    for step in (1, 0.5, 0.25):  # a part may be smaller than the grid's steps
        close = np.mgrid[-2:3, -2:3, -2:3].reshape(3, -1).T * step + near
        near = close[np.argmin(field(close))]
    fine = np.mgrid[-4:4.1:0.5, -4:4.1:0.5, -4:4.1:0.5].reshape(3, -1).T + near
    inside = fine[field(fine) < 0]
    return inside.mean(axis=0) if len(inside) else near


def turned_z(p, about, degrees):
    a = np.radians(degrees)
    c, s = np.cos(a), np.sin(a)
    q = p - about
    return np.stack([q[:, 0] * c - q[:, 1] * s, q[:, 0] * s + q[:, 1] * c, q[:, 2]], axis=1) + about


def turned_x(p, about, degrees):
    a = np.radians(degrees)
    c, s = np.cos(a), np.sin(a)
    q = p - about
    return np.stack([q[:, 0], q[:, 1] * c - q[:, 2] * s, q[:, 1] * s + q[:, 2] * c], axis=1) + about


def moved(field, paint, to_model, floor=False):
    """A part moved by a function from where a point is now to where it was on the standing model."""
    new_field = (lambda p: np.maximum(field(to_model(p)), -p[:, 2])) if floor else (lambda p: field(to_model(p)))
    return new_field, (lambda p: paint(to_model(p)))


def is_head(pose, at):
    return at[1] > pose["head_y"] or at[2] > pose.get("head_z", 99)


def asleep(name, make):
    pose = POSES[name]
    neck, root = np.array(pose["neck"], float), np.array(pose["root"], float)
    lift = np.array([0, 0, pose["drop"]], float)
    head_lift = np.array([0, 0, pose["drop"] + pose["head_down"]], float)
    parts = []
    closing = []
    for field, paint in make(12):  # standing, but for a tail that has to lie down
        if getattr(field, "spot", False):
            continue
        at = centre_of(field)
        if is_head(pose, at):
            to_model = lambda p: turned_z(p + head_lift, neck, -pose["turn"])
        elif at[1] < pose["tail_y"] and at[2] > pose["root"][2] * 0.4:
            to_model = lambda p: turned_z(p + lift, root, -pose["tail_turn"])
        else:
            to_model = lambda p: p + lift
        if hasattr(field, "eye"):
            x, y, z, r = field.eye
            lid = ell((x, y, z), (r * 1.05, r * 1.05, r * 0.2))
            closing.append(moved(lid, flat("#1a1410"), to_model))
            continue
        parts.append(moved(field, paint, to_model, floor=True))
    if name == "oarri":  # curled up, with the great tail over it like a blanket
        parts.append((fur(ell((0, -0.4, 6.8), (3.1, 3.4, 4.3)), 0.8, 1.4, 5), shaded_fur("#d9783a", 0.4)))
        parts = [part for part in parts if centre_of(part[0])[1] > -1.2 or centre_of(part[0])[2] < 5] + parts[-1:]
    return parts + closing


def grazing(name, make, much=1):
    """The head down to eat or to sniff at the ground, or much of the way there."""
    pose = POSES[name]
    neck = np.array(pose["neck"], float)
    parts = []
    for field, paint in make(0):
        if is_head(pose, centre_of(field)) and pose["graze"]:
            parts.append(moved(field, paint, lambda p: turned_x(p, neck, pose["graze"] * much)))
        else:
            parts.append((field, paint))
    return parts


POSES.update({f"beana-{breed}": POSES["beana"] for breed in DOGS})
POSES["gumpe"] = POSES["beana"]
POSES["geatki"] = dict(POSES["beana"], drop=1.8)
POSES["albbas"] = dict(POSES["beana"], drop=4.6, tail_turn=0)
POSES["goddi"] = POSES["boazu"]
POSES["ealga"] = dict(drop=10.4, head_y=10.6, neck=(0, 9.6, 19.2), turn=118, head_down=3, tail_y=-9.8, root=(0, -10.2, 17.6), tail_turn=0, graze=58)
POSES["madjit"] = dict(drop=1.4, head_y=4.6, neck=(0, 4.2, 5), turn=0, head_down=1.4, tail_y=-5.4, root=(0, -5.2, 2.8), tail_turn=0, graze=30)
for _name, _m in MUSTELIDS.items():
    _L, _r, _leg = _m["long"], _m["thick"], _m["leg"]
    POSES[_name] = dict(drop=_leg - 0.1, head_y=_L + _r * 0.5, neck=(0, _L + _r * 0.4, _leg + _r * 1.4), turn=150, head_down=_r * 0.8,
                        tail_y=-_L - _r * 0.4, root=(0, -_L, _leg + _r), tail_turn=-150, graze=50)
for _name, _k in RODENTS.items():
    POSES[_name] = dict(POSES["sahpan"], head_y=2.4, neck=(0, 2, 3.2), tail_y=-3.7, root=(0, -3.6, 2.2), graze=34)


LEG_PARTS = {"boazu": 12, "goddi": 12, "guovza": 24}  # how many of a model's first parts are its legs, each with its foot in place already; 8 for others


def pacing(name, make, frame):
    """The body, head and tail in a walk or a run with every step drawn."""
    kind, pace, along = pace_of(name, frame)
    pose = POSES[name]
    neck, root, middle = np.array(pose["neck"], float), np.array(pose["root"], float), np.array((0, 0, pose["root"][2]), float)
    turn = 2 * np.pi * along
    much = min(1, root[2] / POSES["boazu"]["root"][2])  # a small one's body rises and falls less
    if kind == "walk":  # up and down with each pair of steps, the head nodding against it
        lift, tilt, nod, tail = 0.16 * much * np.cos(2 * turn), 0, 2.6 * np.sin(2 * turn), 0
    elif pace["order"][0] == pace["order"][3]:  # a trot: level, bouncing with each pair of legs
        lift, tilt, nod, tail = much * (0.4 + 0.45 * np.cos(2 * turn - 2 * np.pi * 0.86)), 0, 1.5 * np.sin(2 * turn), 0
    else:  # up in the air once the fore feet have pushed off, then down on the hind ones; the neck evens it out
        lift, tilt, nod, tail = much * (0.5 + 0.8 * np.cos(turn - 2 * np.pi * 0.94)), 4.2 * np.sin(turn - 2 * np.pi * 0.2), -5.5 * np.sin(turn - 2 * np.pi * 0.2) + 5, 38
    up = np.array([0, 0, lift], float)
    body = lambda p: turned_x(p - up, middle, tilt)
    parts = []
    for i, (field, paint) in enumerate(make(frame)):
        centre = centre_of(field)
        if i < LEG_PARTS.get(name, 8):
            parts.append((field, paint))
        elif is_head(pose, centre):
            parts.append(moved(field, paint, lambda p: turned_x(body(p), neck, nod)))
        elif tail and centre[1] < pose["tail_y"] and centre[2] > root[2] * 0.4:
            parts.append(moved(field, paint, lambda p: turned_x(body(p), root, tail)))
        else:
            parts.append(moved(field, paint, body))
    return parts


def leaning(field, paint, about, degrees):
    return moved(field, paint, lambda p: turned_x(p, np.array(about, float), degrees))


def hopping(name, make):
    """A hop: nose up as it leaves the ground, and down as it lands."""
    def made(frame):
        hop = hop_of(frame)
        if hop is None:
            return make(frame)
        nose = -np.cos(np.pi * hop)
        if name != "oarri":
            return [leaning(field, paint, (0, 0, 4), nose * (9 if name == "njoammil" else 13)) for field, paint in make(frame)]
        # A squirrel sits up to eat, but hops along on all fours: its back comes down level, its head stays up and its tail streams out behind.
        parts, pose = [], POSES[name]
        for field, paint in make(frame):
            centre = centre_of(field)
            if is_head(pose, centre):
                field, paint = leaning(field, paint, pose["neck"], -46)
            if centre[1] < pose["tail_y"]:
                parts.append(leaning(field, paint, pose["root"], -46 + nose * 14))
            else:
                parts.append(leaning(field, paint, (0, -0.8, 2.6), 50 + nose * 12))
        return parts
    return made


def stepping(name, make):
    """A bird that walks."""
    def made(frame):
        FRAME["feet"] = paces(name, frame)
        return make(frame)
    return made


def mammal(name, make):
    def made(frame):
        FRAME["feet"] = paces(name, frame) or (soft_feet(name, frame) if name in SOFT else None)
        if pace_of(name, frame):
            return pacing(name, make, frame)
        if frame == 12:
            return asleep(name, make)
        if frame == 13:
            return grazing(name, make)
        if HEAD_FROM <= frame < HEAD_FROM + HEAD_FRAMES:
            return grazing(name, make, (frame - HEAD_FROM + 1) / (HEAD_FRAMES + 1))
        return make(frame)
    return made


def larger(make, size):
    """The same model at another size, for one that would be too small to read in the world."""
    def made(frame):
        return [(lambda p, f=field: f(p / size) * size, lambda p, c=paint: c(p / size)) for field, paint in make(frame)]
    return made


# How large each is drawn. Real sizes are pressed together, so that a mouse can still be seen and a moose fits the screen, but whatever is
# larger in life is larger here: a cow is longer than a reindeer, a raven larger than a crow, a stoat smaller than a marten.
SIZES = {
    "boazu": 1.04, "goddi": 1.1, "ealga": 1.3, "gussa": 1.32, "guovza": 1.16, "savza": 1.28, "spiidni": 1.3, "gahttu": 0.98, "njoammil": 0.98, "oarri": 0.84, "cuoppu": 0.68, "sahpan": 0.72,
    "neahti": 0.95, "buoidda": 0.92, "ceavrris": 1.02, "madjit": 1.1, "buovnnjat": 0.86, "goddesahpan": 0.96,
    "goaskin": 1.04, "njukca": 1.16, "cuonja": 0.96, "beahceloddi": 1, "goahppil": 0.86, "garanas": 0.84, "garja": 0.78, "rievssat": 1.12, "jievjaskuolfi": 0.92, "skuolfi": 0.8, "vuonccis": 0.95, "loddi": 0.68,
    "beaiveloddi": 0.85,
}
WALKS = (0, 8, 9, 12, 13)  # standing, a tail swished each way, asleep and head down; the steps of its walk and run are added below
FLIES = (0, 5, *range(30, 38))  # standing, pecking, and a wingbeat
HOPS = tuple(range(HOP_FROM, HOP_FROM + HOP_FRAMES))
ANIMALS = {
    "boazu": (mammal("boazu", boazu), WALKS), "rieban": (mammal("rieban", rieban), WALKS), "guovza": (mammal("guovza", guovza), (0, 12, 13)), "rievssat": (rievssat, FLIES),
    "beana": (mammal("beana", beana), (0, 5, 6, 12, 13)), "njoammil": (hopping("njoammil", mammal("njoammil", njoammil)), (0, 12, 13, *HOPS)), "oarri": (hopping("oarri", mammal("oarri", oarri)), (0, 8, 9, 12, *HOPS)), "cuoppu": (hopping("cuoppu", cuoppu), (0, *HOPS)),
    "sahpan": (mammal("sahpan", sahpan), WALKS), "gahttu": (mammal("gahttu", gahttu), WALKS), "savza": (mammal("savza", savza), WALKS), "gussa": (mammal("gussa", gussa), WALKS), "spiidni": (mammal("spiidni", spiidni), WALKS),
    "goahppil": (goahppil, FLIES), "garanas": (garanas, FLIES), "njukca": (njukca, FLIES), "goaskin": (goaskin, FLIES),
    "jievjaskuolfi": (jievjaskuolfi, FLIES), "beahceloddi": (beahceloddi, FLIES), "beaiveloddi": (beaiveloddi, (40, 41, 42, 43, 44, 45)),
}
DOG_FRAMES = (0, 5, 6, 12, 13)
for breed, b in DOGS.items():
    ANIMALS[f"beana-{breed}"] = (larger(mammal(f"beana-{breed}", canine_maker(b)), BREEDS[breed]), DOG_FRAMES)
for name, (size, b) in WILD.items():
    ANIMALS[name] = (larger(mammal(name, canine_maker(b)), size), WALKS)
ANIMALS["goddi"] = (mammal("goddi", goddi), WALKS)
ANIMALS["ealga"] = (mammal("ealga", ealga), WALKS)
ANIMALS["madjit"] = (mammal("madjit", madjit), WALKS)
for name, m in MUSTELIDS.items():
    ANIMALS[name] = (mammal(name, lambda frame, m=m: mustelid(frame, m)), WALKS)
for name, k in RODENTS.items():
    ANIMALS[name] = (mammal(name, lambda frame, k=k: rodent(frame, k)), WALKS)
ANIMALS["garja"] = (garja, FLIES)
ANIMALS["cuonja"] = (cuonja, FLIES)
ANIMALS.update({"loddi": (loddi, FLIES), "skuolfi": (skuolfi, FLIES), "vuonccis": (vuonccis, (0, 5))})
# How each steps: how far its feet go and how high its legs are, in its model's own measure, and how it runs.
STEPS = {
    "goddi": (2.1, 13.4), "ealga": (2.6, 15.6, "trot"), "gussa": (2, 9.6), "guovza": (1.9, 11), "savza": (1.3, 5.4), "spiidni": (1.2, 5),
    "rieban": (1.5, 6.4), "gahttu": (1.4, 5.6), "gumpe": (1.75, 7.1), "geatki": (1.35, 4.5), "albbas": (1.75, 7.3), "madjit": (0.9, 2.6, "trot"),
    "neahti": (1.2, 4.3, "bound"), "buoidda": (1.0, 2.95, "bound"), "ceavrris": (1.4, 4, "bound"), "sahpan": (0.9, 1.5), "buovnnjat": (0.8, 1.4), "goddesahpan": (0.8, 1.4),
    "beana": (1.6, 6.3), **{f"beana-{breed}": (1.6, 6.3) for breed in DOGS},
}
SCALES = {**{f"beana-{breed}": size for breed, size in BREEDS.items()}, **{name: size for name, (size, _) in WILD.items()}, **SIZES}
PACES.update({name: steps_for(step[0], step[1], SCALES.get(name, 1), *step[2:]) for name, step in STEPS.items()})
PACES["boazu"] = {"walk": dict(frames=12, reach=2.6, down=0.64, high=2.3, order=WALK_ORDER), "run": dict(frames=6, reach=4.6, high=4.2, **RUNS["gallop"])}
PACES.update({"goahppil": bird_steps(1.5, 4), "beahceloddi": bird_steps(1.7, 5), "njukca": bird_steps(1.4, 4), "cuonja": bird_steps(1.4, 4), "vuonccis": bird_steps(1.3, 3.8)})
for name, kinds in PACES.items():
    make, frames = ANIMALS[name]
    if "run" not in kinds:
        make = stepping(name, make)
    ANIMALS[name] = (make, (*frames, *(first + i for kind, first in (("walk", WALK_FROM), ("run", RUN_FROM)) if kind in kinds for i in range(kinds[kind]["frames"]))))
SOFT.update(name for name, kinds in PACES.items() if "run" in kinds)
for name in SOFT:
    ANIMALS[name] = (ANIMALS[name][0], (*ANIMALS[name][1], *SOFT_FRAMES))
for name, size in SIZES.items():
    ANIMALS[name] = (larger(ANIMALS[name][0], size), ANIMALS[name][1])
for name, make in FOOD_MODELS.items():
    ANIMALS[name] = (make, (0,))
for name, make in SHOP_THINGS.items():
    ANIMALS[name] = ((lambda frame, make=make: make()), (0,))
ANIMALS["meat_grinder"] = (meat_grinder, (0, 1, 2, 3))
# The worker's trolley turns with them: 48 ways round, 12 to each row. Numbered from 100, as the smaller numbers mean a tail's swish or a step.
TURNING = {f"stock_trolley-{n}" for n in range(4)}
for name in TURNING:
    ANIMALS[name] = (ANIMALS[name][0], tuple(range(100, 112)))
# Only ever seen from one side.
ONE_SIDED = (set(FOOD_MODELS) | set(SHOP_THINGS) | {"meat_grinder"}) - TURNING


# -------------------------------------------------------------- the pictures
REACH = np.mgrid[-36:38:2, -36:38:2, -6:54:2].reshape(3, -1).T.astype(float)


def boxes_of(parts):
    """Roughly the box that each part of a model fits in, so that a picture's pixels only need to ask the parts that may be there."""
    boxes = []
    for field, _ in parts:
        near = REACH[field(REACH) < 2]
        boxes.append((near.min(axis=0) - 1.5, near.max(axis=0) + 1.5) if len(near) else (np.array([-60, -60, -20.0]), np.array([60, 60, 80.0])))
    return boxes


def render(parts, facing, boxes=None):
    """One picture, looking along the world's angle, the model turned to face this way."""
    fx, fy = facing
    w, h = CELL_W * DETAIL, CELL_H * DETAIL
    u = (np.arange(w) + 0.5) / DETAIL - ANCHOR[0]
    v = (np.arange(h) + 0.5) / DETAIL - ANCHOR[1]
    uu, vv = np.meshgrid(u, v)
    base = np.stack([vv.ravel() + uu.ravel() / 2, vv.ravel() - uu.ravel() / 2, np.zeros(uu.size)], axis=1)
    def built(p):
        return np.stack([p[:, 0] * fy - p[:, 1] * fx, p[:, 1] * fy + p[:, 0] * fx, p[:, 2]], axis=1)
    # Which pixels each part may be seen at: its box's corners turned as the model is, and laid on the picture.
    maybe = []
    for low, high in boxes or boxes_of(parts):
        corners = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
        x, y = corners[:, 0] * fy + corners[:, 1] * fx, corners[:, 1] * fy - corners[:, 0] * fx
        cu, cv = x - y, (x + y) / 2 - corners[:, 2]
        maybe.append(((uu > cu.min()) & (uu < cu.max()) & (vv > cv.min()) & (vv < cv.max())).ravel())
    def distances(p, pixels):
        q = built(p)
        for (field, _), seen in zip(parts, maybe):
            here = seen[pixels]
            if here.any():
                yield here, field(q[here])
            else:
                yield here, None
    def nearest(p, pixels):
        d = np.full(len(p), 1e3)
        for here, found in distances(p, pixels):
            if found is not None:
                d[here] = np.minimum(d[here], found)
        return d
    t = np.full(len(base), 62.0)
    hit = np.zeros(len(base), bool)
    root3 = np.sqrt(3)
    live = np.nonzero(np.any(maybe, axis=0))[0]
    for _ in range(90):
        if not len(live):
            break
        d = nearest(base[live] + t[live, None], live)
        arrived = d < 0.02
        hit[live[arrived]] = True
        t[live] -= np.maximum(d, 0.02) / root3 * 0.85
        live = live[~arrived & (t[live] > -62)]
    out = np.zeros((h, w, 4), np.uint8)
    at = np.nonzero(hit)[0]
    if not len(at):
        return out
    p = base[at] + t[at, None]
    e = 0.05
    normal = np.stack([nearest(p + np.eye(3)[i] * e, at) - nearest(p - np.eye(3)[i] * e, at) for i in range(3)], axis=1)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-6)
    lit = normal @ LIGHT
    q = built(p)
    which, least = np.zeros(len(p), int), np.full(len(p), np.inf)
    for i, (here, found) in enumerate(distances(p, at)):
        if found is not None:
            closer = np.zeros(len(p), bool)
            closer[here] = found < least[here]
            least[closer] = found[closer[here]]
            which[closer] = i
    rgb = np.zeros((len(p), 3))
    for i, (_, paint) in enumerate(parts):
        chosen = which == i
        if chosen.any():
            rgb[chosen] = paint(q[chosen])
    shade = np.select([lit > BANDS[0][0], lit > BANDS[1][0], lit > BANDS[2][0]], [BANDS[0][1], BANDS[1][1], BANDS[2][1]], BANDS[3][1])
    ys, xs = at // w, at % w
    out[ys, xs, :3] = np.clip(rgb * shade[..., None], 0, 255)
    out[ys, xs, 3] = 255
    solid = out[:, :, 3] > 0
    grown = solid.copy()
    for _ in range(2):
        g = grown.copy()
        g[1:] |= grown[:-1]; g[:-1] |= grown[1:]; g[:, 1:] |= grown[:, :-1]; g[:, :-1] |= grown[:, 1:]
        grown = g
    out[grown & ~solid] = (20, 16, 18, 255)
    return out


def make_pictures(spec):
    """One pose, from each side it's seen from: the model is only built once."""
    name, rows, column = spec
    make, frames = ANIMALS[name]
    FRAME["feet"] = None  # as the animal before left them
    parts = make(frames[column])
    boxes = boxes_of(parts)
    pictures = []
    for row in range(rows):
        facing = FACINGS[row]
        if name in TURNING:  # a quarter of the way round to a row
            a = (row + column / len(frames)) * np.pi / 2
            facing = (np.sin(a), np.cos(a))
        elif name in SOFT and TURN_FROM <= frames[column] < TURN_FROM + TURN_FRAMES:
            a = (row + (frames[column] - TURN_FROM + 1) / (TURN_FRAMES + 1)) * np.pi / 2
            facing = (np.sin(a), np.cos(a))
        pictures.append(render(parts, facing, boxes))
    return name, column, pictures


def packed(whole, x0, y0):
    """Many poses in one sheet, each cut to what shows of it, in shelves with the tallest first: side by side at one size, a third or more
    of a sheet was empty, and it all takes memory in the game. Also six numbers for each, row by row: where it is in the sheet, its size, and
    where it belongs from x0 and y0. In the whole picture they're cut at every fourth pixel, so that they're still at whole ones when smaller."""
    cut = []
    for picture in whole:
        ys, xs = np.nonzero(picture[:, :, 3].any(axis=1))[0], np.nonzero(picture[:, :, 3].any(axis=0))[0]
        left, top = int(xs[0]) // 4 * 4, int(ys[0]) // 4 * 4
        cut.append((left, top, (int(xs[-1]) + 4 - left) // 4 * 4, (int(ys[-1]) + 4 - top) // 4 * 4))
    wide = max(max(c[2] for c in cut), int(np.sqrt(sum(c[2] * c[3] for c in cut)) * 1.15) // 4 * 4)
    at, x, y, high = {}, 0, 0, 0
    for i in sorted(range(len(cut)), key=lambda i: (-cut[i][3], i)):
        _, _, w, h = cut[i]
        if x + w > wide:
            x, y, high = 0, y + high, 0
        at[i] = (x, y)
        x, high = x + w, max(high, h)
    sheet, cells = np.zeros((y + high, wide, 4), np.uint8), []
    for i, (left, top, w, h) in enumerate(cut):
        piece = whole[i][top:top + h, left:left + w]
        sheet[at[i][1]:at[i][1] + piece.shape[0], at[i][0]:at[i][0] + piece.shape[1]] = piece
        cells += [*at[i], w, h, left - x0, top - y0]
    return sheet, cells


def make_cards():
    """art/animals/cards.png and cards.js: the picture on each forest animal's word card, in one small file, cut from the sheets. Where the
    animals are 3D models, that one picture was all that their whole sheets were loaded for. The breeds of dog have one each."""
    text = (OUT / "animals.js").read_text(encoding="utf-8")
    info = json.loads(text[text.index("{"):text.rindex("}") + 1])
    pieces = {}
    for name in sorted(mesh.stem for mesh in OUT.glob("*.model") if not mesh.stem.startswith("person_")):
        one = info[name]
        column = one["frames"].index(42) if 42 in one["frames"] else 0  # the butterfly's wings half raised
        x, y, w, h = one["cells"][column * 6:column * 6 + 4] if "cells" in one else (column * one["w"], 0, one["w"], one["h"])
        pieces[name] = Image.open(OUT / f"{name}.png").convert("RGBA").crop((x, y, x + w, y + h))
    gap, wide = 4, 1024  # between them, so that none shows at another's edge when made smaller
    at, x, y, high = {}, 0, 0, 0
    for name in sorted(pieces, key=lambda name: (-pieces[name].height, name)):
        w, h = pieces[name].size
        if x + w > wide:
            x, y, high = 0, y + high + gap, 0
        at[name] = [x, y, w, h]
        x, high = x + w + gap, max(high, h)
    sheet = Image.new("RGBA", (wide, y + high))
    for name, (x, y, _, _) in at.items():
        sheet.paste(pieces[name], (x, y))
    sheet.save(OUT / "cards.png", optimize=True)
    (OUT / "cards.js").write_text("// Generated by tools/make_animals.py: where each animal's card picture is in cards.png, x, y, width and height.\nwindow.MAHTTE_ANIMAL_CARDS = " + json.dumps(dict(sorted(at.items())), separators=(",", ":")) + ";\n", encoding="utf-8")
    print(len(at), "card pictures written")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["cards"]:  # only the word cards' pictures, from the sheets there are
        return make_cards()
    # Given names, only those are made, and the rest of animals.js stays as it is.
    names = sys.argv[1:] or list(ANIMALS)
    rows_of = lambda name: 1 if name in ONE_SIDED else 4
    specs = [(name, rows_of(name), column) for name in names for column in range(len(ANIMALS[name][1]))]
    pictures = {}
    with ProcessPoolExecutor(max_workers=6) as pool:
        for name, column, made in pool.map(make_pictures, specs):
            for row, picture in enumerate(made):
                pictures[name, row, column] = picture
    # Each sheet holds only the part of the picture that its animal ever fills, as a whole one would take a lot of memory.
    sizes = {}
    for name in names:
        frames = ANIMALS[name][1]
        rows = rows_of(name)
        solid = np.any([pictures[name, r, c][:, :, 3] > 0 for r in range(rows) for c in range(len(frames))], axis=0)
        ys, xs = np.nonzero(solid.any(axis=1))[0], np.nonzero(solid.any(axis=0))[0]
        x0, x1, y0, y1 = int(xs[0]), int(xs[-1]) + 1, int(ys[0]), int(ys[-1]) + 1
        w, h = x1 - x0, y1 - y0
        sizes[name] = {"frames": list(frames), "rows": rows, "x": x0, "y": y0, "w": w, "h": h}
        if rows > 1 and len(frames) > 1 and name not in TURNING:
            sheet, sizes[name]["cells"] = packed([pictures[name, r, c] for r in range(rows) for c in range(len(frames))], x0, y0)
        else:
            sheet = np.zeros((h * rows, w * len(frames), 4), np.uint8)
            for r in range(rows):
                for c in range(len(frames)):
                    sheet[r * h:(r + 1) * h, c * w:(c + 1) * w] = pictures[name, r, c][y0:y1, x0:x1]
        Image.fromarray(sheet, "RGBA").save(OUT / f"{name}.png", optimize=True)
        for kind, first in (("walk", WALK_FROM), ("run", RUN_FROM)):  # its first picture, how many, and how far the animal goes in them all
            if kind in PACES.get(name, {}):
                pace = PACES[name][kind]
                sizes[name][kind] = [first, pace["frames"], round(pace_length(pace) * SCALES.get(name, 1), 2)]
        if name in SOFT:  # the first picture of each, how many, and how far it goes in them
            first, last = (round(length * SCALES.get(name, 1), 2) for length in soft_lengths(name))
            sizes[name]["soft"] = {"turn": [TURN_FROM, TURN_FRAMES], "head": [HEAD_FROM, HEAD_FRAMES], "start": [START_FROM, START_FRAMES, first], "stop": [STOP_FROM, STOP_FRAMES, last], "at": SOFT_AT}
        if HOP_FROM in frames:
            sizes[name]["hop"] = [HOP_FROM, HOP_FRAMES]
    # People are made by tools/make_mahtte.py, into the same list.
    _old = (OUT / "animals.js").read_text(encoding="utf-8")
    sizes = {**json.loads(_old[_old.index("{"):_old.rindex("}") + 1]), **sizes}
    (OUT / "animals.js").write_text("// Generated by tools/make_animals.py: what each animal's sheet holds.\nwindow.MAHTTE_ANIMALS = " + json.dumps(sizes, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(len(pictures), "pictures written")
    make_cards()


if __name__ == "__main__":
    main()
