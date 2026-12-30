#!/usr/bin/env python3
"""The forest's church and its fence in the smoother look of tools/make_store_soft.py, into art/forest-soft/: the same as make_church() in
tools/make_forest.py, its colours going evenly from one to the next and with no dark line. The game shows them with ?look=soft.

Usage: python3 tools/make_church_soft.py [workers]
"""
import multiprocessing
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_forest as F  # noqa: E402

STRIP = 11  # the world's pixels drawn at a time, as all at once takes too much memory


def pick_tone(tones, level):
    table = np.array(tones, float)
    level = np.clip(level - 0.5, 0, len(table) - 1.001)
    i = level.astype(int)
    return table[i] + (table[i + 1] - table[i]) * (level - i)[:, None]


def strip(spec):
    way, top, high = spec
    parts = F.fence_parts(1) if way else F.church_parts()
    try:
        return F.render_parts(parts, F.CHURCH_SIZE[0], high, (F.CHURCH_ANCHOR[0], F.CHURCH_ANCHOR[1] - top))
    except ValueError:  # nothing there
        return np.zeros((high * F.DETAIL, F.CHURCH_SIZE[0] * F.DETAIL, 4), np.uint8)


def main():
    F.DETAIL, F.LINED, F.pick_tone = 8, False, pick_tone
    out = F.ROOT / "art/forest-soft"
    out.mkdir(exist_ok=True)
    tall = F.CHURCH_SIZE[1]
    specs = [(way, top, min(STRIP, tall - top)) for way in (0, 1) for top in range(0, tall, STRIP)]
    with ProcessPoolExecutor(max_workers=int(sys.argv[1]) if sys.argv[1:] else 6) as pool:
        made = list(pool.map(strip, specs))
    for way, name in enumerate(("church", "church-fence")):
        whole = np.concatenate([picture for spec, picture in zip(specs, made) if spec[0] == way]).astype(float)
        h, w = whole.shape[0] // 2, whole.shape[1] // 2
        solid = whole[..., 3:] / 255
        colours = np.concatenate([whole[..., :3] * solid, solid], axis=2).reshape(h, 2, w, 2, 4).mean(axis=(1, 3))
        colours[..., :3] /= np.maximum(colours[..., 3:], 1e-6)
        colours[..., 3] *= 255
        Image.fromarray(np.clip(np.round(colours), 0, 255).astype(np.uint8), "RGBA").save(out / f"{name}.webp", quality=90, method=6)


if __name__ == "__main__":
    multiprocessing.set_start_method("fork")  # so that the workers have what's changed in make_forest
    main()
