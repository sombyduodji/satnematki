#!/usr/bin/env python3
"""The forest's ground in a smoother look, into art/forest-soft/: the same land, paths, river and shadows as tools/make_forest.py, in even
colours, with grass, flowers and stones drawn with smooth edges. The game shows it with ?look=soft on the address.

Usage: python3 tools/make_forest_soft.py [workers]                       the ground
       python3 tools/make_forest_soft.py preview OUT.png TILE_X TILE_Y   one view's worth, without its trees
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_forest as F  # noqa: E402
from make_forest import colour, fbm, ramp  # noqa: E402

OUT = F.ROOT / "art/forest-soft"
SAVED, FINE, PLANTS = 4, 8, 16  # picture pixels to one of the world's: as saved, the land while it's made, and the plants
F.DETAIL, F.SAMPLES = FINE, 1.5

GRASS = [colour(c) for c in ("#3f8a45", "#4c9a4a", "#5caa50", "#70ba58", "#86c966")]
FLOOR = [colour(c) for c in ("#2a5b3b", "#336a41", "#407a47", "#528b4e")]
MOSS = [colour(c) for c in ("#5f8c58", "#86a96f")]
DIRT = [colour(c) for c in ("#94744d", "#ab8a5c", "#c0a06f", "#d2b586")]
BANK = [colour(c) for c in ("#54392a", "#6d4d35", "#8a6845")]
WATER = [colour(c) for c in ("#17508a", "#2168a8", "#3485c4", "#5fb2de")]
WOOD = [colour(c) for c in ("#5c3a20", "#8a5f38", "#a87843", "#c59960")]
BLADES = ["#2f6f3a", "#4d9a4c", "#7cc062", "#aadb80"]
PETALS = [("#fbf8ec", "#f2c14e"), ("#f8dc6a", "#e09a3a"), ("#cfaaea", "#f6e08a"), ("#f3a6bd", "#f8e29a")]
SHADE = colour("#12303a")


def step(low, high, v):
    v = np.clip((v - low) / (high - low), 0, 1)
    return (v * v * (3 - 2 * v))[..., None]


def mixed(a, b, k):
    return a * (1 - k) + b * k


def shade_ground(x, y):
    e = 0.03
    h, shore, paths = F.height_at(x, y)
    hx = F.height_at(x + e, y)[0] - F.height_at(x - e, y)[0]
    hy = F.height_at(x, y + e)[0] - F.height_at(x, y - e)[0]
    n = np.stack([-hx / (2 * e * 11), -hy / (2 * e * 11), np.ones_like(x)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    lit = np.clip(n @ F.SUN, 0, 1)

    fine, broad, middle = fbm(x * 11, y * 11, 2), fbm(x * 0.9 + 9, y * 0.9, 3), fbm(x * 3.2 + 20, y * 3.2, 2)
    strands = fbm((x + y) * 5, (x - y) * 17, 2)
    under_trees = np.clip(F._trees(x, y) * 1.5 + (broad - 0.5) * 0.5, 0, 1)
    grass = ramp(GRASS, broad * 0.55 + middle * 0.28 + (strands - 0.5) * 0.22 + (fine - 0.5) * 0.1 + 0.04)
    floor = ramp(FLOOR, broad * 0.5 + middle * 0.3 + (fine - 0.5) * 0.2 + 0.05)
    floor = mixed(floor, ramp(MOSS, fine), step(0.56, 0.72, fbm(x * 3 + 40, y * 3, 2)) * 0.6)
    floor = mixed(floor, colour("#7d7048"), step(0.6, 0.8, fbm(x * 20 + 3, y * 8, 2)) * 0.35)
    out = mixed(grass, floor, step(0.05, 0.95, under_trees))

    dirt = ramp(DIRT, fbm(x * 4, y * 4, 3) * 0.7 + (fine - 0.5) * 0.25 + 0.1)
    dirt = mixed(dirt, colour("#dcc49a"), step(0.68, 0.82, fbm(x * 30, y * 30, 2)) * 0.45)  # small pebbles
    along = paths + (middle - 0.5) * 0.22
    out = mixed(out, out * 0.8, step(0.06, 0.24, along) * (1 - step(0.24, 0.5, along)))  # the grass's edge, a little darker
    out = mixed(out, dirt, step(0.18, 0.42, along))

    bank = ramp(BANK, middle * 0.5 + fine * 0.4)
    bank = mixed(bank, ramp([colour("#85847f"), colour("#bdbcb4")], fine), step(0.62, 0.72, fbm(x * 11 + 7, y * 11, 2)) * 0.8)
    out = mixed(out, bank, step(0.12, 0.5, shore))
    return out * (0.7 + lit[..., None] * 0.5), h, shore


def shade_water(x, y):
    wet = F._water(x, y)
    depth = np.clip((wet - 0.45) * 1.9, 0, 1)
    streak = fbm(x * 2, y * 7, 2)
    out = ramp(WATER, (1 - depth) * 0.75 + (streak - 0.5) * 0.22 + 0.12)
    foam = step(0.84, 1.0, 1 - depth) * 0.22  # paler where it meets the bank
    return mixed(out, colour("#cfeaf2"), foam), np.full_like(x, -F.WATER_DROP + 0.5)


def shade_bridge(x, y, across):
    along = y * 7
    plank = along.astype(int)
    seam = np.minimum(along - plank, 1 - (along - plank))
    wood = ramp(WOOD, 0.45 + (plank % 3) * 0.12 + (fbm(x * 12, y * 3, 2) - 0.5) * 0.3)
    wood = wood * (0.55 + 0.45 * step(0.0, 0.14, seam))
    beam = (across < 0.2) | (across > 0.8)
    beam_wood = ramp(WOOD, 0.4 + (fbm(x * 5, y * 14, 2) - 0.5) * 0.25) * np.where(across < 0.5, 1.08, 0.76)[..., None]
    return np.where(beam[..., None], beam_wood, wood), np.where(beam, 1.5, 0.45), (across > 0.1) & (across < 0.9)


F.shade_ground, F.shade_water, F.shade_bridge = shade_ground, shade_water, shade_bridge


# ------------------------------------------------------------ what grows on it, from the same chances for whichever piece it's in
def tufts(left, top, w, h, seed=11):
    """Where every plant and stone near this part of the world is, far ones first: its kind, its place and its own chances."""
    found = []
    for ty in range(F.HEIGHT):
        for tx in range(F.WIDTH):
            if F.MAP[ty][tx] not in "gtA":
                continue
            cx, cy = F.to_screen(tx + 0.5, ty + 0.5)
            if cx < left - 30 or cx > left + w + 30 or cy < top - 20 or cy > top + h + 24:
                continue
            rng = np.random.default_rng(tx * 1009 + ty * 31 + seed)
            for _ in range(rng.integers(6, 14)):
                u, v, kind, own = rng.random(4)
                gx, gy = tx + u, ty + v
                height, shore, paths = F.height_at(np.array([gx]), np.array([gy]))
                if shore[0] > 0.05 or paths[0] > 0.1:
                    continue
                sx, sy = F.to_screen(gx, gy, height[0])
                found.append((sy, sx, kind, int(own * 1e9)))
    return sorted(found)


def blade(draw, x, y, tall, lean, wide, dark):
    """A blade of grass that narrows and bends, paler towards its tip."""
    steps, tones = 5, [colour(c) for c in BLADES]
    def at(t):
        return x + lean * t * t, y - tall * t, wide * (1 - t) ** 0.7 / 2
    for i in range(steps):
        (x0, y0, w0), (x1, y1, w1) = at(i / steps), at((i + 1) / steps)
        tone = ramp(tones, np.array([(i + 0.5) / steps * (0.95 - dark)]))[0]
        draw.polygon([(x0 - w0, y0), (x0 + w0, y0), (x1 + w1, y1), (x1 - w1, y1)], fill=(*tone.astype(int), 255))


def stone(layer, x, y, wide, high, tint):
    """A smooth lump in the light, set a little into the grass."""
    x0, y0, x1, y1 = int(x - wide) - 1, int(y - high) - 1, int(x + wide) + 2, int(y + high) + 2
    px, py = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    u, v = (px - x) / wide, (py - y) / high
    r = u * u + v * v
    up = np.sqrt(np.clip(1 - r, 0, 1))
    light = np.clip(-u * 0.45 - v * 0.45 + up * 0.7, 0, 1)
    tone = ramp([colour("#55605f"), colour("#858c89"), colour("#b3b7b0"), colour("#d3d4ca")], light * 0.92 + tint)
    mossy = step(0.35, 0.95, v + 0.2 * u) * 0.35
    tone = mixed(tone, colour("#4c8a48"), mossy)
    cell = Image.fromarray(np.dstack([tone, np.full(r.shape, 255)]).clip(0, 255).astype(np.uint8), "RGBA")
    layer.paste(cell, (x0, y0), Image.fromarray(((r < 1) * 255).astype(np.uint8)))


def flower(draw, x, y, size, petals, middle, turn):
    for i in range(5):
        a = turn + i * np.pi * 2 / 5
        px, py, r = x + np.cos(a) * size * 0.62, y + np.sin(a) * size * 0.5, size * 0.5
        tone = colour(petals) * (1.0 if np.sin(a) < 0.3 else 0.88)
        draw.ellipse([px - r, py - r * 0.85, px + r, py + r * 0.85], fill=(*tone.astype(int), 255))
    r = size * 0.36
    draw.ellipse([x - r, y - r * 0.85, x + r, y + r * 0.85], fill=(*colour(middle).astype(int), 255))


def plants(left, top, w, h):
    """The plants and stones on a see-through layer, and what they darken under them, both at the saved size."""
    size = (int(w * PLANTS), int(h * PLANTS))
    layer, under = Image.new("RGBA", size), Image.new("L", size)
    draw, dark = ImageDraw.Draw(layer), ImageDraw.Draw(under)
    for sy, sx, kind, own in tufts(left, top, w, h):
        rng = np.random.default_rng(own)
        x, y, k = (sx - left) * PLANTS, (sy - top) * PLANTS, PLANTS
        if kind < 0.74:
            dark.ellipse([x - 1.7 * k, y - 0.6 * k, x + 1.9 * k, y + 0.7 * k], fill=70)
            for _ in range(rng.integers(4, 8)):
                away = rng.uniform(-1.3, 1.3)
                blade(draw, x + away * k, y + rng.uniform(-0.3, 0.3) * k, rng.uniform(2, 4.4) * k, (away * 0.8 + rng.uniform(-0.6, 0.6)) * k, rng.uniform(0.45, 0.7) * k, rng.uniform(0, 0.3))
        elif kind < 0.86:
            tall, lean = rng.uniform(2.2, 3.6) * k, rng.uniform(-0.6, 0.6) * k
            petals, middle = PETALS[rng.integers(0, len(PETALS))]
            dark.ellipse([x - 0.9 * k, y - 0.4 * k, x + 1.2 * k, y + 0.5 * k], fill=60)
            blade(draw, x, y, tall, lean, 0.45 * k, 0.4)
            blade(draw, x, y, tall * 0.5, lean + 0.9 * k, 0.6 * k, 0.3)
            flower(draw, x + lean, y - tall, rng.uniform(0.95, 1.3) * k, petals, middle, rng.uniform(0, 6))
        elif kind < 0.885:
            wide, high = rng.uniform(1.7, 3.3) * k, rng.uniform(1.1, 2) * k
            dark.ellipse([x - wide * 0.9, y - high * 0.5, x + wide * 1.45, y + high * 0.95], fill=150)
            stone(layer, x, y - high * 0.45, wide, high, rng.uniform(-0.06, 0.06))
            for _ in range(5):  # grass at its foot
                blade(draw, x + rng.uniform(-0.9, 0.9) * wide, y + high * 0.5, rng.uniform(1, 2) * k, rng.uniform(-0.5, 0.5) * k, 0.5 * k, 0.25)
    small = PLANTS // SAVED
    cover = np.array(layer.convert("RGBa").reduce(small), float) / 255  # the colours by how much they cover, so that the edges stay clean
    under = np.array(under.filter(ImageFilter.GaussianBlur(PLANTS * 0.35)).reduce(small), float)[..., None] / 255
    return cover, under


def without_holes(land, nearest, left, top):
    """Fills what no point of the land fell on: a steep bank's gaps from what's beside them, and under a bridge the water in its shade."""
    empty = nearest < -1e8
    sx, sy = np.meshgrid(np.arange(land.shape[1]) / FINE + left, np.arange(land.shape[0]) / FINE + top)
    a, b = (sx - F.OX) / F.HW, (sy - F.TOP_PAD) / F.HH
    x, y = (a + b) / 2, (b - a) / 2
    empty &= (x > 0.4) & (y > 0.4) & (x < F.WIDTH - 0.4) & (y < F.HEIGHT - 0.4)  # beyond the map it's meant to be
    for _ in range(7):
        if not empty.any():
            return land
        total, count = np.zeros_like(land), np.zeros(empty.shape)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            there = np.roll(~empty & (nearest > -1e8), (dy, dx), (0, 1))
            total += np.roll(land, (dy, dx), (0, 1)) * there[..., None]
            count += there
        now = empty & (count > 0)
        land[now] = total[now] / count[now][..., None]
        nearest = np.where(now, 0, nearest)
        empty &= ~now
    land[empty] = shade_water(x[empty], y[empty])[0] * 0.45 + SHADE * 0.2
    return land


def picture_of_ground(left, top, w, h):
    # A little more all round, so that what's blurred goes on evenly from one piece to the next.
    room = 2
    land, nearest = F.render_ground(left - room, top - room, w + 2 * room, h + 2 * room)
    land = without_holes(land, nearest, left - room, top - room)
    shade = F.shadow_layer(left - room, top - room, land.shape[1], land.shape[0])
    shade = np.array(Image.fromarray((shade * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(FINE * 0.45)), float)[..., None] / 255
    land = land * (1 - shade * 0.4) + SHADE * shade * 0.4
    fine = Image.fromarray(np.clip(land, 0, 255).astype(np.uint8)).reduce(FINE // SAVED)
    cover, under = plants(left - room, top - room, w + 2 * room, h + 2 * room)
    out = np.array(fine, float)
    out = out * (1 - under * 0.5) + SHADE * under * 0.5
    # Whatever stands in the trees' shade is darker too.
    in_shade = np.array(Image.fromarray((shade[..., 0] * 255).astype(np.uint8)).reduce(FINE // SAVED), float)[..., None] / 255
    out = out * (1 - cover[..., 3:]) + cover[..., :3] * 255 * (1 - in_shade * 0.36)
    edge = room * SAVED
    return np.clip(out[edge:-edge, edge:-edge], 0, 255).astype(np.uint8)


def make_chunk(spec):
    column, row = spec
    size = F.CHUNK / SAVED
    Image.fromarray(picture_of_ground(column * size, row * size, size, size)).save(OUT / f"ground-{column}-{row}.webp", quality=84, method=6)


def main():
    if sys.argv[1:2] == ["preview"]:
        cx, cy = F.to_screen(float(sys.argv[3]), float(sys.argv[4]))
        Image.fromarray(picture_of_ground(cx - 140, cy - 80, 280, 160)).save(sys.argv[2])
        return
    OUT.mkdir(parents=True, exist_ok=True)
    size = F.CHUNK / SAVED
    specs = [(c, r) for r in range(int(np.ceil(F.WORLD_H / size))) for c in range(int(np.ceil(F.WORLD_W / size)))]
    with ProcessPoolExecutor(max_workers=int(sys.argv[1]) if sys.argv[1:] else 6) as pool:
        for _ in pool.map(make_chunk, specs):
            pass
    print(len(specs), "pieces of ground written")


if __name__ == "__main__":
    main()
