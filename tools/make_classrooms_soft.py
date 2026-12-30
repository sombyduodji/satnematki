#!/usr/bin/env python3
"""The two classrooms in the smoother look of tools/make_store_soft.py, into art/classroom-soft/ and art/lesson-soft/: the same rooms as
tools/make_classrooms.py. The game shows them with ?look=soft on the address.

Usage: python3 tools/make_classrooms_soft.py [workers]
"""
import json
import multiprocessing
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_classrooms as C  # noqa: E402
import make_store as S  # noqa: E402
from make_animals import rounded, tube  # noqa: E402
from make_forest import colour, value_noise  # noqa: E402
from make_store_soft import FINE, ramp  # noqa: E402

TILE = C.TILE


def birch(p, along, across, low="#dcb47a", high="#f3d9aa"):
    return ramp(low, high, 0.6 * value_noise(along * 0.09, across * 1.1) + 0.4 * value_noise(along * 0.3, across * 3.2))


def tones(names, level):
    """As make_store's, the colours going evenly from one to the next."""
    table = np.array([colour(name) for name in names], float)
    level = np.clip(level, 0, len(table) - 1.0)
    i = np.minimum(level.astype(int), len(table) - 2)
    return table[i] + (table[i + 1] - table[i]) * (level - i)[:, None]


def floor_paint(room, p):
    x, y = p[:, 0], p[:, 1]
    if room.floor == "lino":
        square = 32
        odd = (np.floor(x / square) + np.floor(y / square)) % 2
        out = np.where(odd[:, None] > 0.5, colour("#bfc8b8"), colour("#cbc6b2")) * (0.965 + value_noise(x * 0.05, y * 0.05) * 0.05)[:, None]
        joint = np.minimum(np.abs(((x + square / 2) % square) - square / 2), np.abs(((y + square / 2) % square) - square / 2))
        out *= (1 - 0.08 * np.clip(1.2 - joint / 0.3, 0, 1))[:, None]
        away = np.minimum.reduce([x - room.x0, y - room.y0, room.x1 - x, room.y1 - y])
        border = np.clip((5 - away) * 2, 0, 1)[:, None]
        return out * (1 - border) + colour("#8fb0a4") * border
    board, wide = np.floor(y / 8), 8
    along = x + board * 23
    tone = value_noise(board * 3.3, np.floor(along / 60) * 2.7)
    out = ramp("#c08a50", "#dfb079", 0.45 * tone + 0.35 * value_noise(x * 0.06 + board * 7, y * 1.1) + 0.2 * value_noise(x * 0.2, y * 3))
    joint = np.minimum(np.minimum(y % wide, wide - y % wide), np.minimum(along % 60, 60 - along % 60))
    return out * (1 - 0.3 * np.clip(1.2 - joint / 0.25, 0, 1))[:, None]


def desk_body(room, p):
    """A rounded birch top, a shelf under it, and round steel legs."""
    top = C.DESK_TOP
    q = np.stack([p[:, 0] % TILE, p[:, 1] % TILE, p[:, 2]], axis=1)
    # Near a tile's edge the next desk may be nearer: each tile is only drawn by itself, so no more than its own is asked.
    d = [rounded((0.8, 0.8, top - 1.5), (15.2, 15.2, top), 0.6)(q), rounded((2, 2, top - 5.4), (14, 11.4, top - 4.6), 0.3)(q)]
    if room.name == "lesson":
        d += [rounded((3.6, 4.6, top - 0.2), (12.4, 11.6, top + 0.4), 0.12)(q), tube((4, 12.9, top + 0.28), (11, 12.9, top + 0.28), 0.3, 0.3)(q)]
    d += [tube((a, b, 0.5), (a, b, top - 1.4), 0.62, 0.62)(q) for a in (2, 14) for b in (2, 14)]
    return np.minimum.reduce(d)


def desk_paint(room, p):
    top, x, y, z = C.DESK_TOP, p[:, 0] % TILE, p[:, 1] % TILE, p[:, 2]
    out = np.tile(colour("#5b86b8"), (len(p), 1))
    out[z < 1] = colour("#3a4148")
    under = (z > top - 5.6) & (z < top - 4.4) & (np.abs(x - 8) < 6.05) & (y < 11.5) & ((x > 2.7) | (y > 2.7))
    out[under] = colour("#c79a62")
    wood = z > top - 1.6
    out[wood] = birch(p, p[:, 1], p[:, 0])[wood]
    side = wood & (z < top - 0.35)
    out[side] = (birch(p, p[:, 1] + p[:, 0], z * 3) * 0.9)[side]
    if room.name == "lesson":
        paper = (z > top + 0.05) & (y < 12.2)
        out[paper] = colour("#fffdf4")
        out[paper & (((y + 40) % 1.2) < 0.2) & (np.abs(x - 8) < 4)] = colour("#9fc0e0")
        out[paper & (np.abs(x - 8) < 0.22)] = colour("#c9c0aa")
        out[paper & (np.abs(x - 4.3) < 0.1)] = colour("#e0574a")
        pencil = (z > top + 0.05) & (y >= 12.2)
        out[pencil] = colour("#f2b92e")
        out[pencil & (x < 4.7)] = colour("#e8cfa0")
        out[pencil & (x < 4.1)] = colour("#3a3a44")
        out[pencil & (x > 10.6)] = colour("#ee8f9a")
    return out


def chair_seat(room, p):
    a = C.S - 0.75
    legs = [tube((x, y, 0.4), (x * 0.94, y * 0.94, 5.6), 0.5, 0.5)(p) for x in (-a, a) for y in (-a, a)]
    return np.minimum.reduce(legs + [rounded((-C.S, -C.S, 5.5), (C.S, C.S, 6.8), 0.6)(p)])


def chair_back(room, p):
    a, y = C.S - 0.95, C.S - 0.45
    return np.minimum.reduce([rounded((-C.S, C.S - 1.0, 11), (C.S, C.S, 18), 0.48)(p)] + [tube((x, y, 3.2), (x, y, 12), 0.42, 0.42)(p) for x in (-a, a)])


def chair_paint(room, p):
    x, y, z = p.T
    out = np.tile(colour("#5b86b8"), (len(p), 1))
    wood = (z > 11) | ((z > 5.5) & (z < 7) & (y < C.S - 0.9)) | ((z > 5.7) & (z < 6.7) & (np.abs(x) < 3))
    out[wood] = np.where((z > 11)[:, None], birch(p, x, z), birch(p, y, x))[wood]
    return out


def backdrop(room, p):
    """What's seen through the windows, only as long as they are and no higher than needed: else it shows past the wall's end or over its top."""
    return C.box(p, (19, room.windows[0][0] * TILE - 14, 0), (21, room.windows[-1][1] * TILE + 2, min(C.WIN_HIGH + 0.5, room.wall_h - 8)))


_make_chunk = C.make_chunk


def in_quarters(spec):
    """A piece of floor, in four parts: at this detail all of it at once takes too much memory."""
    name, column, row = spec
    whole, C.CHUNK = C.CHUNK, C.CHUNK // 2
    try:
        parts = [[_make_chunk((name, column * 2 + i, row * 2 + j))[1] for i in (0, 1)] for j in (0, 1)]
    finally:
        C.CHUNK = whole
    return (column, row), np.concatenate([np.concatenate(line, axis=1) for line in parts])


def main():
    workers = int(sys.argv[1]) if sys.argv[1:] else 4
    C.DETAIL = S.DETAIL = FINE
    C.CHUNK, C.SHEET_GAP, C.EDGE_DARK = C.CHUNK * FINE // 4, FINE * 2, 0.86
    C.shades = lambda facing: np.interp(facing, (-0.6, 0, 0.5, 1), (0.74, 0.86, 0.99, 1.1))
    C.make_chunk = in_quarters
    C.CLASSROOM.sunny = (1.13, 1.07, 0.93), 4  # its pale floor would go white, as the game's own light comes on top
    for new in (tones, backdrop, floor_paint, desk_body, desk_paint, chair_seat, chair_back, chair_paint):
        setattr(C, new.__name__, new)
    with tempfile.TemporaryDirectory() as folder:
        big, made = Path(folder), {}
        for room in C.ROOMS.values():
            room.out = big / f"{room.name}-soft"
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for room in C.ROOMS.values():
                made[room.name] = {key: [v // 2 for v in place] for key, place in C.make_room(pool, room).items()}
            for part, picture in pool.map(C.render_chair, ("seat", "back")):
                Image.fromarray(picture, "RGBA").save(big / f"classroom-soft/chair-{part}.png")
        for file in big.glob("*/*"):
            picture = Image.open(file)
            picture = picture.resize((picture.width // 2, picture.height // 2), Image.BOX)
            out = C.ROOT / "art" / file.parent.name / file.name
            out.parent.mkdir(exist_ok=True)
            picture.save(out, **(dict(optimize=True) if file.suffix == ".png" else dict(quality=90, alpha_quality=100, method=6) if file.stem == "fixtures" else dict(quality=86, method=6)))
    (C.ROOT / "art/classroom-soft/fixtures.js").write_text("// Generated by tools/make_classrooms_soft.py: as art/classroom/fixtures.js, for this look's sheets.\nwindow.MAHTTE_CLASSROOMS_SOFT = " + json.dumps(made, separators=(",", ":")) + ";\n", encoding="utf-8")


if __name__ == "__main__":
    multiprocessing.set_start_method("fork")  # so that the workers have what's changed in make_classrooms
    main()
