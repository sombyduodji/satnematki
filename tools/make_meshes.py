#!/usr/bin/env python3
"""Make the forest's animals of tools/make_animals.py into 3D models with moving parts, art/animals/<name>.mesh, that src/gl/animals3d.js
draws live.

The shapes and their paint are the same as in the sheets: each part's surface is found (surface nets) and painted point by point. How a leg, a
tail or a wing bends is found by moving it in the model: every point follows the nearest of the shapes (tubes and ellipsoids) that its part is
made of. The numbers that the poses need (POSES and PACES there) go into the file with it, so that they're only written down once.

The file, packed with deflate: how long the text is (4 bytes), the text (JSON, filled up to 4 bytes), then the points of 20 bytes each and the
triangles. A point: x, y, z in 1/256 (int16), its part and when it shows (bytes); its normal and its first weight (int8, 1 is 127); its colour
and an empty byte; two more weights and two empty bytes. A leg's weights: how far it goes along with the foot forward, how far forward as the
foot is lifted, and how far up with it. A tail's: how much of the swing. An open wing's: how much of the elbow's, the wrist's and the tip's
height. An owl's: how much of its head's turn.

Usage: python3 tools/make_meshes.py [name ...]
"""
import json
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_animals as A  # noqa: E402

POINTS = 11000  # about how many points a model gets
BODY, HEAD, TAIL, LEG, WING, FLAP, OWL = 0, 1, 2, 3, 7, 8, 9  # the parts; the legs are 3 to 6, in the order of paces()
STAND, BLINK, ASLEEP, HOP, AIR = 1, 2, 4, 8, 16  # when a point shows, any of these together
ALWAYS = 31

# How each is made in its own measure, before it's sized.
RAW = {name: getattr(A, name) for name in ("rieban", "boazu", "goddi", "ealga", "guovza", "savza", "gussa", "spiidni", "gahttu", "sahpan", "madjit", "njoammil", "oarri", "cuoppu",
                                           "rievssat", "goahppil", "garanas", "garja", "njukca", "cuonja", "goaskin", "jievjaskuolfi", "beahceloddi", "beaiveloddi")}
RAW.update({f"beana-{breed}": A.canine_maker(b) for breed, b in A.DOGS.items()})
RAW.update({name: A.canine_maker(b) for name, (_, b) in A.WILD.items()})
RAW.update({name: (lambda frame, m=m: A.mustelid(frame, m)) for name, m in A.MUSTELIDS.items()})
RAW.update({name: (lambda frame, k=k: A.rodent(frame, k)) for name, k in A.RODENTS.items()})
HOPS = {"njoammil": "hare", "oarri": "squirrel", "cuoppu": "frog"}
BIRDS = {"rievssat", "goahppil", "garanas", "garja", "njukca", "cuonja", "goaskin", "jievjaskuolfi", "beahceloddi"}
SPREAD = 39  # a wingbeat's picture that only exists here: the wings straight out


# ------------------------------------------------------------------ what the models are made of
# The shapes remember where they are, and what makes a bird's wings, legs and head marks them.
def remembering(make, ends):
    def made(*args):
        field = make(*args)
        inner = (lambda p, f=field: f(p))
        inner.shape = ends(*args)
        return inner
    return made


A.tube = remembering(A.tube, lambda a, b, r0, r1: (np.array(a, float), np.array(b, float), r0, r1))
A.ell = remembering(A.ell, lambda at, radii: (np.array(at, float), np.array(at, float), min(radii), min(radii)))
A.AIR = (*A.AIR, SPREAD)
A.WING_BEAT[SPREAD] = (0, 0, 0)
WINGS = {}


def marking(name, mark):
    make = getattr(A, name)
    def made(*args, **kw):
        parts = make(*args, **kw)
        if name == "bird_wings":
            WINGS.update(x=args[1], z=args[3], span=args[4])
        out = []
        for field, paint in parts:
            new = lambda p, f=field: f(p)
            for key in ("eye", "spot"):
                if hasattr(field, key):
                    setattr(new, key, getattr(field, key))
            new.mark = mark
            out.append((new, paint))
        return out
    setattr(A, name, made)


marking("bird_wings", "wing")
marking("bird_legs", "leg")
marking("shifted", "head")


def shapes_of(field, seen=None):
    """The tubes and ellipsoids that a field is made of, in the order they're in."""
    seen = set() if seen is None else seen
    if isinstance(field, (list, tuple)):
        return [shape for one in field for shape in shapes_of(one, seen)]
    if not callable(field) or id(field) in seen or not hasattr(field, "__code__"):
        return []
    seen.add(id(field))
    if hasattr(field, "shape"):
        return [field.shape]
    inside = [*(cell.cell_contents for cell in field.__closure__ or ()), *(field.__defaults__ or ())]
    return [shape for one in inside if callable(one) or isinstance(one, (list, tuple)) for shape in shapes_of(one, seen)]


def carried(points, before, after):
    """How each point of a part moves as its shapes go from one place to another: with the nearest of them, softly between two."""
    away, moves = [], []
    for (a, b, r0, r1), (a2, b2, *_) in zip(before, after):
        u = b - a
        along = np.clip(((points - a) @ u) / max(float(u @ u), 1e-9), 0, 1)
        away.append(np.linalg.norm(points - a - np.outer(along, u), axis=1) - (r0 + (r1 - r0) * along))
        moves.append((a2 - a) + np.outer(along, (b2 - b) - (a2 - a)))
    away = np.array(away)
    weight = np.exp(-(away - away.min(axis=0)) / 0.22)
    return np.einsum("kn,knj->nj", weight / weight.sum(axis=0), np.array(moves))


def surface(field, low, high, step):
    """The points and triangles of where a field is nought: a point in each cell that the surface goes through."""
    step = np.ones(3) * step
    n = np.ceil((high - low) / step).astype(int) + 1
    axes = [low[i] + np.arange(n[i]) * step[i] for i in range(3)]
    d = np.empty(n)
    flat = np.stack(np.meshgrid(axes[1], axes[2], indexing="ij"), -1).reshape(-1, 2)
    for i, x in enumerate(axes[0]):
        d[i] = field(np.column_stack([np.full(len(flat), x), flat])).reshape(n[1], n[2])
    total, crossed = np.zeros((*(n - 1), 3)), np.zeros(n - 1)
    at = lambda o: d[o[0]:n[0] - 1 + o[0], o[1]:n[1] - 1 + o[1], o[2]:n[2] - 1 + o[2]]
    for corner in np.ndindex(2, 2, 2):
        for k in range(3):
            if corner[k]:
                continue
            other = list(corner)
            other[k] = 1
            a, b = at(corner), at(other)
            cuts = (a < 0) != (b < 0)
            along = np.where(cuts, a / np.where(a == b, 1, a - b), 0)
            for j in range(3):
                total[..., j] += np.where(cuts, along if j == k else corner[j], 0)
            crossed += cuts
    used = crossed > 0
    index = np.full(n - 1, -1)
    index[used] = np.arange(used.sum())
    points = (np.argwhere(used) + total[used] / crossed[used][:, None]) * step + low
    quads = []
    for k in range(3):
        u, v = (k + 1) % 3, (k + 2) % 3
        one, two = [slice(None)] * 3, [slice(None)] * 3
        one[k], two[k] = slice(None, -1), slice(1, None)
        cell = np.argwhere((d[tuple(one)] < 0) != (d[tuple(two)] < 0))
        cell = cell[(cell[:, u] > 0) & (cell[:, v] > 0) & (cell[:, u] < n[u] - 1) & (cell[:, v] < n[v] - 1)]
        def beside(du, dv):
            c = cell.copy()
            c[:, u] -= du
            c[:, v] -= dv
            return index[tuple(c.T)]
        quad = np.stack([beside(1, 1), beside(0, 1), beside(0, 0), beside(1, 0)], 1)
        outside = d[tuple(cell.T)] >= 0
        quad[outside] = quad[outside][:, ::-1]
        quads.append(quad)
    quads = np.concatenate(quads)
    return points, np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])


def normals(field, p, e=0.05):
    n = np.stack([field(p + np.eye(3)[i] * e) - field(p - np.eye(3)[i] * e) for i in range(3)], axis=1)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)



def with_feet(make, feet, frame=0):
    A.FRAME["feet"] = feet
    made = make(frame)
    A.FRAME["feet"] = None
    return made


def legs_of(name, make, model):
    """For each part of a leg: which leg, and what its shapes are with that foot forward and with it lifted."""
    found = {}
    if name in HOPS:
        hop = lambda at: make(A.HOP_FROM + at)
        if name == "oarri":
            return {}
        # Longest at a quarter of a hop, for the hare, and the frog's legs furthest back at two fifths. Only the hind ones of a frog.
        whole = [(field, paint) for field, paint in hop(1)]
        for i, (field, _) in enumerate(model[:4 if name == "njoammil" else 6]):
            before, after = shapes_of(field), shapes_of(whole[i][0])
            moved = max(np.abs(b[1] - a[1]).max() for a, b in zip(before, after))
            if moved > 0.01:
                leg = (i % 2 == 0) * 2 + i // 2 if name == "njoammil" else 2 + i // 3
                found[i] = (leg, before, after, after)
        return found
    count = 2 if name in BIRDS else 4
    if "walk" not in A.PACES.get(name, {}):
        return {}
    for leg in range(count):
        at = lambda foot: with_feet(make, [foot if i == leg else (0, 0) for i in range(4)])
        forward, up = at((1, 0)), at((0, 1))
        for i, (field, _) in enumerate(model):
            before, after, lifted = shapes_of(field), shapes_of(forward[i][0]), shapes_of(up[i][0])
            if i < A.LEG_PARTS.get(name, 8) and before and max(np.abs(b[1] - a[1]).max() for a, b in zip(before, after)) > 0.01:
                found[i] = (leg, before, after, lifted)
    return found


def raw_asleep(make):
    """The model as it is for its sleep, before its parts are moved."""
    A.FRAME["feet"] = None
    return make(12)


def pieces_of(name, make):
    """All there is to draw of it: field, paint, part, when it shows, and what gives its weights."""
    pose, bird = A.POSES.get(name), name in BIRDS
    A.FRAME["feet"] = None
    model = make(40 if name == "beaiveloddi" else 0)
    legs = legs_of(name, make, model)
    if bird:
        spread = make(SPREAD)
        only_standing = 0 if name == "rievssat" else len(model) - len([1 for f, _ in spread if getattr(f, "mark", "") != "wing"]) - len([1 for f, _ in model if getattr(f, "mark", "") == "wing"])
    swished = None if name in HOPS and name != "oarri" else [shapes_of(f) for f, _ in make(5 if name.startswith("beana") else 8)] if pose else None
    curled = raw_asleep(make) if pose and name not in HOPS else None
    pieces = []
    for i, (field, paint) in enumerate(model):
        at, mark = A.centre_of(field), getattr(field, "mark", "")
        eye = getattr(field, "eye", None)
        shows = ALWAYS & ~BLINK & ~ASLEEP if eye or getattr(field, "spot", False) else ALWAYS
        part, weights = BODY, None
        if i in legs:
            part, weights = LEG + legs[i][0], legs[i][1:]
        if bird:
            if mark == "wing":
                shows &= ~AIR
            elif i < only_standing:
                shows &= ~AIR
            if "skuolfi" in name and mark != "wing" and i >= only_standing:
                part = OWL
            elif mark == "head":
                part = HEAD
        elif pose and i not in legs:
            part = HEAD if A.is_head(pose, at) else TAIL if at[1] < pose["tail_y"] and at[2] > pose["root"][2] * 0.4 else BODY
            if swished and part == TAIL:
                weights = (shapes_of(field), swished[i])
            if curled and any(not np.allclose(a[1], b[1]) for a, b in zip(shapes_of(field), shapes_of(curled[i][0]))):  # another shape asleep
                pieces.append((*curled[i], part, ASLEEP, None))
                shows &= ~ASLEEP
            if name == "oarri":
                if part == TAIL or (at[1] <= -1.2 and at[2] >= 5):
                    shows &= ~ASLEEP
                if shapes_of(field) and np.allclose(shapes_of(field)[0][0], (0, 4.4, 7.7)):
                    shows &= ~HOP  # the nut
        elif name == "beaiveloddi" and i == 0:
            part = FLAP
        pieces.append((field, paint, part, shows, weights))
        if eye and pose:
            x, y, z, r = eye
            pieces.append((A.ell((x, y, z), (r * 1.05, r * 1.05, r * 0.2)), A.flat("#1a1410"), part, BLINK | ASLEEP, None))
        elif eye:
            x, y, z, r = eye
            pieces.append((A.ell((x, y, z), (r, r, r * 1.02)), A.flat("#3a2f28"), part, BLINK | ASLEEP, None))
    if bird:
        pieces += [(field, paint, WING, AIR, None) for field, paint in spread if getattr(field, "mark", "") == "wing"]
    if name == "oarri":
        pieces.append((A.fur(A.ell((0, -0.4, 6.8), (3.1, 3.4, 4.3)), 0.8, 1.4, 5), A.shaded_fur("#d9783a", 0.4), BODY, ASLEEP, None))
    return model, legs, pieces


def flat_wings(field, paint):
    """The butterfly's wings laid flat: from where a point is then to where it is in the picture they're taken from."""
    tilt = np.radians(14)
    def folded(q):
        side = np.where(q[:, 0] >= 0, 1.0, -1.0)
        x, z = np.abs(q[:, 0]), q[:, 2] - 0.6
        return np.stack([side * np.maximum(x * np.cos(tilt) - z * np.sin(tilt), 0), q[:, 1], x * np.sin(tilt) + z * np.cos(tilt) + 0.6], axis=1)
    return lambda q: field(folded(q)), lambda q: paint(folded(q))


def make(name, fine=None):
    raw = RAW[name]
    pose = A.POSES.get(name)
    WINGS.clear()
    model, legs, pieces = pieces_of(name, raw)
    pieces = [(*flat_wings(field, paint), part, shows, weights) if part == FLAP else (field, paint, part, shows, weights) for field, paint, part, shows, weights in pieces]
    boxes = A.boxes_of([(field, paint) for field, paint, *_ in pieces])
    if fine is None:  # how close the points have to be for as many as there should be
        rough = sum(len(surface(field, low, high, 0.7)[0]) for (field, *_), (low, high) in zip(pieces, boxes))
        fine = float(np.clip(0.7 * np.sqrt(rough / POINTS), 0.2, 0.55))
    made, triangles, count, swing = [], [], 0, 0
    for (field, paint, part, shows, weights), (low, high) in zip(pieces, boxes):
        thick = min((max(r0, r1) for *_, r0, r1 in shapes_of(field)), default=0.42)
        step = np.array((0.24, 0.24, 0.05)) if part == FLAP else min(fine, max(0.09, thick * 0.55))
        points, faces = surface(field, low, high, step)
        if not len(points):
            continue
        # What's deep inside another shape that moves with it never shows.
        others = [f(points) for f, _, p, s, w in pieces if p == part and s & shows == shows and f is not field and w is None and weights is None]
        if others:
            faces = faces[(np.min(others, axis=0) > -0.5)[faces].any(axis=1)]
        kept = np.unique(faces)
        again = np.full(len(points), -1)
        again[kept] = np.arange(len(kept))
        points, faces = points[kept], again[faces]
        v = np.zeros(len(points), dtype=[("at", "<i2", 3), ("part", "u1"), ("shows", "u1"), ("normal", "i1", 3), ("one", "i1"), ("colour", "u1", 3), ("none", "u1"), ("two", "i1"), ("three", "i1"), ("empty", "u1", 2)])
        v["at"], v["part"], v["shows"] = np.round(points * 256), part, shows
        v["normal"] = np.round(normals(field, points, 0.02 if part == FLAP else 0.05) * 127)
        v["colour"] = np.clip(np.round(paint(points)), 0, 255)
        w = np.zeros((len(points), 3))
        if part in range(LEG, LEG + 4):
            before, after, lifted = weights
            go, up = carried(points, before, after), carried(points, before, lifted)
            if name in HOPS:  # as much of its foot's way back, and of the way up, as each point goes
                w[:, 0], w[:, 2] = go[:, 1] / HOP_REACH[name][0 if part < LEG + 2 else 1], go[:, 2] / 0.6
            else:
                w[:, 0], w[:, 1], w[:, 2] = go[:, 1], up[:, 1], up[:, 2]
        elif part == TAIL and weights:
            side = carried(points, *weights)[:, 0]
            if np.abs(side).max() > 0.01:
                w[:, 0] = side / np.abs(side).max()
                swing = max(swing, float(np.abs(side).max()))
        elif part == WING:
            x, away = np.abs(points[:, 0]), wing_places()
            w = np.stack([np.interp(x, away, one) for one in ((0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))], axis=1)
        elif part == OWL:
            w[:, 0] = np.clip((points[:, 2] - 10.2) / 2.6, 0, 1)
            w[:, 0] = w[:, 0] ** 2 * (3 - 2 * w[:, 0])
        assert np.abs(w).max() < 1.03, (name, part, np.abs(w).max(axis=0))
        v["one"], v["two"], v["three"] = np.round(np.clip(w, -1, 1) * 127).T
        made.append(v)
        triangles.append(faces + count)
        count += len(points)
    v, faces = np.concatenate(made), np.concatenate(triangles)
    assert v.dtype.itemsize == 20 and count < 65536
    size = A.SCALES.get(name, 1)
    about = {"kind": "bird" if name in BIRDS else HOPS.get(name, "butterfly" if name == "beaiveloddi" else "walker"), "points": count, "corners": faces.size, "scale": size, "swing": round(swing, 3), "high": A.POSES["boazu"]["root"][2]}
    # The room it takes: to the sides, up and down from where it stands, whichever way it faces.
    at = v["at"] / 256 * size
    def room(p):
        flat = np.hypot(p[:, 0], p[:, 1])
        return [round(float(x), 1) for x in ((flat * np.sqrt(2)).max(), (p[:, 2] + flat * np.sqrt(0.5)).max(), (flat * np.sqrt(0.5) - p[:, 2]).max(), p[:, 2].max())]
    about["room"] = room(at[(v["shows"] & STAND) > 0])
    low = at[(at[:, 2] < 1.4 * size) & ((v["shows"] & STAND) > 0)]
    about["feet"] = [[round(float(x), 2), round(float(y), 2)] for x, y in ((low[:, 0].min(), low[:, 1].min()), (low[:, 0].max(), low[:, 1].min()), (low[:, 0].min(), low[:, 1].max()), (low[:, 0].max(), low[:, 1].max()))] if len(low) else [[0, 0]]
    if name in BIRDS:
        about["wings"] = {"away": [round(float(x), 3) for x in wing_places()], "span": WINGS["span"]}
        out = at[(v["shows"] & AIR) > 0]
        tip = np.where((v["part"] == WING)[(v["shows"] & AIR) > 0], np.interp(np.abs(out[:, 0]) / size, wing_places(), (0, 0.5, 0.75, 1)), 0)
        rooms = [room(out + np.outer(tip * WINGS["span"] * size * rise, (0, 0, 1))) for rise in (0.75, -0.62)]
        about["airroom"] = [max(pair) for pair in zip(*rooms)]
        about["peck"] = PECKS[name]
    if name in A.PACES:
        about["walk"] = A.PACES[name]["walk"]
        if "run" in A.PACES[name]:
            about["run"], about["steps"] = A.PACES[name]["run"], A.soft_lengths(name)
    if pose:
        about.update({k: pose[k] for k in ("neck", "root", "turn", "head_down", "tail_turn", "graze", "drop")})
    text = json.dumps(about, separators=(",", ":"), default=float).encode()
    text += b" " * (-len(text) % 4)
    file = zlib.compress(np.uint32(len(text)).astype("<u4").tobytes() + text + v.tobytes() + faces.astype("<u2").tobytes(), 9)
    (A.OUT / f"{name}.mesh").write_bytes(file)
    return f"{name}: {count} points, {len(faces) // 1} triangles, {fine:.2f} apart, {round(len(file) / 1024)} KB, legs {len(legs)}, swing {swing:.2f}, room {about['room']} {about.get('airroom', '')}"


# How far a hare's fore and hind feet go in a hop, forward, and the frog's hind ones: what 1 is in src/gl/animals3d.js.
HOP_REACH = {"njoammil": (1.7, -4.35), "cuoppu": (1, -6.4)}
# How far forward and down a bird's head goes for a peck, from head_at() in its model.
PECKS = {"rievssat": (0.8, 4), "goahppil": (2, 8), "garanas": (1.5, 7.4), "garja": (1.5, 7.4), "njukca": (2, 6), "cuonja": (2, 9), "goaskin": (1.5, 8), "jievjaskuolfi": (0, 0), "beahceloddi": (3, 11)}


def wing_places():
    """How far out a wing's shoulder, elbow, wrist and tip are."""
    x, span = WINGS["x"], WINGS["span"]
    return x * 0.7, x + span * 0.48, x + span * 0.72, x + span * 1.02


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=4) as pool:
        for line in pool.map(make, sys.argv[1:] or RAW):
            print(line, flush=True)
