"""The files of the 3D models, *.model: written here by the three tools that make them, and read by opened() in src/gl/animals3d.js.

Packed with deflate: how long the text is (4 bytes), the text (JSON, filled up to 4 bytes), then the points a column at a time and the
triangles, as what's alike packs best side by side (the forest's animals took twice as much a point at a time). Of the points first x, y and z
in 1/256, each as what's added to the point before: all the low bytes and then all the high ones. Then a column for each byte of the rest,
which every kind of model has its own of. Of the triangles, all their first corners, as what's added to the triangle before, and then the
second ones and the third ones, as what's added to the first.
"""
import json
import zlib

import numpy as np


def halves(values):
    values = values.astype("<u2")
    return (values & 255).astype("u1").tobytes() + (values >> 8).astype("u1").tobytes()


def packed(about, at, rest, corners):
    """about: what the text says; it gets how many points and corners there are. at: x, y and z in 1/256. rest: the other columns, of a byte each."""
    text = json.dumps({**about, "points": len(at), "corners": int(corners.size)}, separators=(",", ":"), default=float).encode()
    text += b" " * (-len(text) % 4)
    at, (a, b, c) = np.asarray(at).astype(int), np.asarray(corners).astype(int).reshape(-1, 3).T
    columns = [halves(np.diff(one, prepend=0)) for one in at.T] + [np.ascontiguousarray(one).tobytes() for one in rest] + [halves(np.diff(a, prepend=0)), halves(b - a), halves(c - a)]
    return zlib.compress(np.uint32(len(text)).astype("<u4").tobytes() + text + b"".join(columns), 9)


def unpacked(file):
    """Back to what the text says, x, y and z, the other columns as bytes, and the triangles."""
    data = zlib.decompress(file)
    long = int(np.frombuffer(data, "<u4", 1)[0])
    about, body = json.loads(data[4:4 + long]), np.frombuffer(data, "u1", offset=4 + long).astype(int)
    n, t = about["points"], about["corners"] // 3
    whole = lambda one, count: one[:count] + one[count:] * 256
    at = np.stack([np.cumsum(whole(body[i * 2 * n:(i + 1) * 2 * n], n)) for i in range(3)], 1).astype("<u2").view("<i2")
    end = len(body) - t * 6
    a, b, c = (whole(body[end + i * 2 * t:end + (i + 1) * 2 * t], t) for i in range(3))
    a = np.cumsum(a)
    return about, at, body[6 * n:end].reshape(-1, n).astype("u1"), np.stack([a, a + b, a + c], 1).astype("<u2")
