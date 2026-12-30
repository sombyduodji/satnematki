#!/usr/bin/env python3
"""Make the forest's trees as light 3D models for the GPU: art/forest/tree-<kind>-<n>.mesh, drawn by src/gl/trees3d.js.

They're the same shapes as the pictures', from tools/make_forest.py. The leaves are a mesh of the crown's own surface, and the trunk and the
branches are thin tubes, so that the finest of them aren't lost. The bark, the needles and the fine roughness are painted by the GPU.

A file, compressed with zlib: the length of a header, the header as JSON, points of 12 bytes and triangles of three 16-bit numbers.
A point: where it is as 3 × int16 in 256ths, its part (0 bark, 1 leaves), how much it stirs in the wind, its normal as 3 × int8, and when it stirs.

    python3 -B tools/make_tree_meshes.py            # all of them
    python3 -B tools/make_tree_meshes.py P-2 B-1    # only these
"""
import json
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_forest as F  # noqa: E402
from make_meshes import surface  # noqa: E402

POINTS = {"P": 5200, "S": 4200, "B": 5200, "J": 1800, "R": 2600}  # about how many a crown may take
SIDES = 5


def tubes_of(field, height):
    """The trunk and branches: (from, to, radius), as the field's own capsules."""
    found, capsule = [], F.capsule
    def noting(p, a, b, r):
        found.append((np.array(a, float), np.array(b, float), r))
        return capsule(p, a, b, r)
    F.capsule = noting
    try:
        field(np.zeros((1, 3)))
    finally:
        F.capsule = capsule
    return found


def tube(a, b, r, sides):
    along = (b - a) / np.linalg.norm(b - a)
    side = np.cross(along, (1, 0, 0) if abs(along[0]) < 0.8 else (0, 1, 0))
    side /= np.linalg.norm(side)
    other = np.cross(along, side)
    turn = np.arange(sides) * 2 * np.pi / sides
    ring = np.cos(turn)[:, None] * side + np.sin(turn)[:, None] * other
    points = np.concatenate([a + ring * r, b + ring * r, [b + along * r]])
    normals = np.concatenate([ring, ring, [along]])
    i, j = np.arange(sides), (np.arange(sides) + 1) % sides
    return points, normals, np.concatenate([np.stack([i, j, j + sides], 1), np.stack([i, j + sides, i + sides], 1), np.stack([i + sides, j + sides, np.full(sides, 2 * sides)], 1)])


def model_of(kind, which):
    """A tree's points, normals, parts and triangles, in its own units with its foot at nought."""
    make, sizes = F.TREES[kind]
    w, h, seed = sizes[which]
    height = h - 4 - w / 4
    field, _ = make(height, seed)
    reach = height * 0.32 + 3
    leaves = lambda p: np.where(p[:, 2] < 0.4, np.maximum(field(p)[1], 0.4 - p[:, 2]), field(p)[1])
    low, high = np.array([-reach, -reach, -1.0]), np.array([reach, reach, height * 1.12 + 3])
    step = 1.5
    for _ in range(4):
        points, triangles = surface(leaves, low, high, step)
        if 0.85 < len(points) / POINTS[kind] < 1.08:
            break
        step *= (len(points) / POINTS[kind]) ** 0.5
    e = 0.45  # the finer roughness is the GPU's
    normals = np.stack([leaves(points + np.eye(3)[i] * e) - leaves(points - np.eye(3)[i] * e) for i in range(3)], axis=1)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-6)
    parts = [(points, normals, triangles, 1)]
    for n, (a, b, r) in enumerate(tubes_of(field, height)):
        parts.append((*tube(a, b, max(r, 0.36), 9 if n == 0 else SIDES), 0))
    at, everything, normal, part = 0, [], [], []
    for p, n, t, which_part in parts:
        everything.append(t + at)
        at += len(p)
        normal.append(n)
        part.append(np.full(len(p), which_part))
    return np.concatenate([p for p, *_ in parts]), np.concatenate(normal), np.concatenate(part), np.concatenate(everything), height


def make(name):
    kind, which = name.split("-")
    points, normals, part, triangles, height = model_of(kind, int(which))
    assert len(points) < 65536
    out = np.zeros(len(points), dtype=[("at", "<i2", 3), ("part", "u1"), ("stirs", "u1"), ("normal", "i1", 3), ("phase", "i1")])
    out["at"] = np.round(points * 256)
    out["part"] = part
    away = np.hypot(points[:, 0], points[:, 1])
    out["stirs"] = np.clip(away / (height * 0.2) * np.clip(points[:, 2] / height * 1.4, 0, 1) * 255, 0, 255)
    out["normal"] = np.round(normals * 127)
    # What's near each other stirs together.
    out["phase"] = np.round(127 * np.sin(points[:, 0] * 0.21 + points[:, 2] * 0.13) * np.cos(points[:, 1] * 0.19 - points[:, 2] * 0.07))
    low, high = points.min(0), points.max(0)
    about = {"kind": "SPBJR".index(kind), "points": len(points), "corners": int(triangles.size), "height": round(height, 2),
             "reach": round(float(away.max()), 2), "top": round(float(high[2]), 2)}
    head = json.dumps(about, separators=(",", ":")).encode()
    head += b" " * (-(len(head) + 4) % 4)
    data = zlib.compress(np.uint32(len(head)).tobytes() + head + out.tobytes() + triangles.astype("<u2").tobytes(), 9)
    (F.OUT / f"tree-{name}.mesh").write_bytes(data)
    return f"{name}: {len(points)} points, {len(triangles)} triangles, {len(data) // 1024} KB, reach {about['reach']}, top {about['top']}"


if __name__ == "__main__":
    names = sys.argv[1:] or [f"{kind}-{i}" for kind, (_, sizes) in F.TREES.items() for i in range(len(sizes))]
    with ProcessPoolExecutor(4) as pool:
        for line in pool.map(make, names):
            print(line)
