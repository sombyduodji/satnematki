#!/usr/bin/env python3
"""Make the stores' people, the teachers and the classmates of tools/make_mahtte.py into 3D models with moving parts, art/animals/person_<name>.mesh, that src/gl/people3d.js
draws live, and what they carry into art/animals/person_things.mesh, once for them all.

The shapes, their paint and their three tones of light are the same as in the sheets. Every part belongs to one bone and moves with it: the
thighs, shins, shoes, arms and hands, the head, a stick, a skirt, and the body with the rest. The eyes and mouth are a patch of finer points over
the face.

The file is packed with deflate: how long the text is, the text (JSON), then the points a column at a time, as that packs best: x, y and z in
1/256 as what's added to the point before (two bytes, the low ones first), the bone, when it shows, the normal (int8) and which of the text's
colours it has, each a dark, a middle and a light tone. Last the triangles' corners, each as what's added to the one before.

Usage: python3 tools/make_people_meshes.py [name ...]
"""
import json
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_mahtte as P  # noqa: E402
from make_meshes import surface  # noqa: E402

TEACHERS = ("teacher", "teacher_blue", "teacher_red")
TEACHER_STEPS = 1.6  # to a tile: she walks fast
PEOPLE = (*P.STROLLERS, "store_cashier", "store_cashier_man", "cashier", "butcher", *TEACHERS, *P.CLASSMATES)
BODY, HEAD, THIGH, SHIN, SHOE, ARM, HAND, STICK, SKIRT = 0, 1, 2, 4, 6, 8, 10, 12, 13  # the bones; from the thighs to the hands, the left one and then the right one
HANDLE = 1  # in what's carried: a bag's handles
STAND, BLINK, KNIFE, FACE = 1, 2, 4, 128  # when a point shows, the knife or a pen with the arm held out; and one of the face's, which a lighter model keeps
FACE_STEP = 0.16
SHAWL_STEP = 0.2  # the fringe's strands
HAT_STEP = 0.28  # its knitted ribs
SEAT_STEP = 0.2  # what hangs past a chair's seat is cut thin by it
YAW_AT_DESK, HEAD_TURNS = P.ROW_YAWS[2], 24  # the classmates sit facing the board, and turn their heads no more than this: HEAD_AT_DESK in people3d.js
PAINTED_STEP = 0.32  # clothes with straps, stripes or a badge
HAIR_STEP = 0.45  # its fine dark lines need points close together


# ------------------------------------------------------------------ the shapes, remembering their boxes and their bones
def boxed(make, box):
    def made(*args, **kw):
        shape = make(*args, **kw)
        shape.low, shape.high, shape.thin = box(*args, **kw)
        return shape
    return made


def tube_box(a, b, r0, r1, *_, wide=1.0, **__):
    a, b, r = np.array(a, float), np.array(b, float), max(r0, r1) * np.array((max(wide, 1), 1, 1))
    return np.minimum(a, b) - r, np.maximum(a, b) + r, max(min(r0, r1), 0.2)


make_tube = boxed(P.tube, tube_box)


def tube(a, b, r0, r1, paint, *args, **kw):
    shape = make_tube(a, b, r0, r1, paint, *args, **kw)
    shape.ends, shape.skirt = (a, b), getattr(paint, "__name__", "") == "lower"  # lower() in model() paints a skirt's cloth
    return shape


P.tube = tube
P.ball = boxed(P.ball, lambda at, radii, *_, **__: (np.array(at, float) - radii, np.array(at, float) + radii, min(radii)))
P.block = boxed(P.block, lambda low, high, *_, **__: (np.array(low, float), np.array(high, float), 0.7))


def shawl(collar, make=P.shawl):
    silk, *silver = make(collar)
    silk.low, silk.high, silk.thin, silk.fine = np.array((-7.0, -7.0, collar - 9.5)), np.array((7.0, 7.0, collar + 2)), 1, SHAWL_STEP
    return [silk, *silver]


P.shawl = shawl


def hat(centre, make=P.hat):
    shapes = make(centre)
    shapes[0].fine = HAT_STEP
    return shapes


P.hat = hat


def with_bones(name, bones):
    make = getattr(P, name)
    def made(*args, **kw):
        shapes = make(*args, **kw)
        right = args[0][0] > 0
        for shape, bone in zip(shapes, bones):
            shape.bone = bone + right
        return shapes
    setattr(P, name, made)


with_bones("leg_from", (THIGH, SHIN, SHOE))
with_bones("arm", (ARM, HAND))


def on_seat(shape, cut=P.on_seat):
    new = cut(shape)
    new.__dict__.update({key: value for key, value in shape.__dict__.items() if key != "distance"})
    if shape.group == "body" and not hasattr(shape, "bone") and min((end[2] for end in getattr(shape, "ends", ())), default=99) < P.SEAT_TOP:
        new.fine = SEAT_STEP
    return new


P.on_seat = on_seat


def shapes_of(name, blink=False):
    if name in P.CLASSMATES:
        P.dress_classmate(name)
        shapes, _, neck, _ = P.model(YAW_AT_DESK, seated=True, blink=blink)
    else:
        P.dress_person(name, P.person_looks()[name])
        shapes, _, neck, _ = P.model(P.ROW_YAWS[0], blink=blink)
    if P.look.get("stick"):  # it comes right after the left arm
        shapes[1 + max(i for i, shape in enumerate(shapes) if getattr(shape, "bone", None) == HAND)].bone = STICK
    for shape in shapes:
        shape.bone = HEAD if shape.group == "head" else SKIRT if getattr(shape, "skirt", False) else getattr(shape, "bone", BODY)
    return shapes, neck


def knife_of():
    """The butcher's, where it is with the arm hanging: in the hand, and held out in front of it."""
    hand = (-6.4 * P.look["w"], 0, P.look["belt"] + P.look["torso"] - 1.6 - 7.2 * P.look["torso"] / 8.6)
    knife = P.tube(hand, (hand[0], hand[1] + 3.6, hand[2]), 0.28, 0.14, "silver")
    knife.bone = HAND
    return knife


def pen_of():
    """The teacher's, for the board, where it is with the arm hanging."""
    x, y, z = -6.4 * P.look["w"], 0, P.look["belt"] + P.look["torso"] - 1.6 - 7.2 * P.look["torso"] / 8.6
    pen = P.tube((x + 0.2, y - 0.2, z - 1.2), (x + 0.4, y + 2.8, z + 1.6), 0.5, 0.42, "pupil")
    pen.bone = HAND
    return pen


# ------------------------------------------------------------------ the points
def points_of(shape, points, normal, shows):
    """The points as they go into the file. A grown-up's head is made at a child's size, and is smaller."""
    v = np.zeros(len(points), dtype=[("at", "<i2", 3), ("bone", "u1"), ("shows", "u1"), ("normal", "i1", 3), ("tones", "u1", (3, 3))])
    v["tones"] = P.COLOURS[shape.paint(points)]
    if shape.group == "head":
        points = P.HEAD_AT["centre"] + (points - P.HEAD_AT["centre"]) * P.HEAD_AT["size"]
    v["at"], v["bone"], v["shows"], v["normal"] = np.round(points * 256), shape.bone, shows, np.round(normal * 127)
    return v


def normals(shape, p, e=0.05):
    n = np.stack([shape.distance(p + np.eye(3)[i] * e) - shape.distance(p - np.eye(3)[i] * e) for i in range(3)], axis=1)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)


def mesh_of(shape, others, fine=None, shows=STAND | BLINK):
    head = shape.group == "head"
    fine = fine or getattr(shape, "fine", None) or float(np.clip(shape.thin * 0.45, 0.32, HAIR_STEP if head else 0.75))
    points, faces = surface(shape.distance, shape.low - 0.8, shape.high + 0.8, fine)
    if not head and fine > PAINTED_STEP and len(points) and len(np.unique(shape.paint(points))) > 1:
        points, faces = surface(shape.distance, shape.low - 0.8, shape.high + 0.8, PAINTED_STEP)
    if not len(points):
        return None
    # What's deep inside another shape that moves with it never shows.
    inside = [other.distance(points) for other in others if other is not shape and other.bone == shape.bone and other.group == shape.group]
    if inside:
        faces = faces[(np.min(inside, axis=0) > -0.4)[faces].any(axis=1)]
    kept = np.unique(faces)
    again = np.full(len(points), -1)
    again[kept] = np.arange(len(kept))
    points = points[kept]
    return points_of(shape, points, normals(shape, points), shows), again[faces]


def face_patch(head, shows):
    """The front of the head in fine points, just outside it: the eyes, cheeks and mouth are painted, and need them."""
    cx, cy, cz = P.HEAD_AT["centre"]
    xs, zs = np.arange(-4.6, 4.61, FACE_STEP), np.arange(-3.7, 2.3, FACE_STEP)
    x, z = (a.ravel() for a in np.meshgrid(xs, zs))
    out = 1 - (x / P.HEAD_RX) ** 2 - (z / P.HEAD_RZ) ** 2
    y = P.HEAD_RY * np.sqrt(np.maximum(out, 0))
    points = np.stack([cx + x, cy + y, cz + z], axis=1)
    normal = np.stack([x / P.HEAD_RX ** 2, y / P.HEAD_RY ** 2, z / P.HEAD_RZ ** 2], axis=1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    n = len(xs)
    corner = np.array([row * n + i for row in range(len(zs) - 1) for i in range(n - 1)])
    faces = np.concatenate([np.stack([corner, corner + 1, corner + n + 1], 1), np.stack([corner, corner + n + 1, corner + n], 1)])
    v = points_of(head, points, normal, shows | FACE)
    v["at"] = v["at"] + np.round(normal * 0.05 * 256).astype(int)
    return v, faces[(out > 0.04)[faces].all(axis=1)]


def seen_only(mesh):
    """Without what's never seen of one who always sits facing the board: the far side of all that doesn't move, and of the head as far as it
    turns. An arm and the shins turn more than that."""
    if mesh is None:
        return None
    v, faces = mesh
    n, up = v["normal"] / 127, np.radians(17)
    ways = [YAW_AT_DESK + turn for turn in (-HEAD_TURNS, 0, HEAD_TURNS)]
    each = [(n[:, 1] * np.cos(way) - n[:, 0] * np.sin(way)) * np.cos(up) + n[:, 2] * np.sin(up) for way in np.radians(ways)]
    near = np.where(v["bone"] == HEAD, np.max(each, axis=0), each[1]) > -0.15
    near |= ~np.isin(v["bone"], (BODY, HEAD, THIGH, THIGH + 1))
    faces = faces[near[faces].any(axis=1)]
    kept = np.unique(faces)
    if not len(kept):
        return None
    again = np.full(len(v), -1)
    again[kept] = np.arange(len(kept))
    return v[kept], again[faces]


def lighter(v, faces):
    """The triangles with the points near each other taken as one, if they belong to the same bone and face the same way: enough for a phone's
    screen. The face keeps all of its."""
    cell = np.floor(v["at"] / 256 / 0.6).astype(int) + 512
    way = (v["normal"] > 0) @ np.array((1, 2, 4)) + 8 * (v["tones"][:, 1].astype(int) @ np.array((1, 3, 7)) // 97)
    key = ((cell[:, 0] * 1024 + cell[:, 1]) * 1024 + cell[:, 2]) * 512 * 256 + way * 256 + v["bone"]
    own = (v["shows"] & FACE) > 0
    key[own] = -1 - np.nonzero(own)[0]
    _, first, which = np.unique(key, return_index=True, return_inverse=True)
    faces = first[which][faces]
    return faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]


class Model:
    """The points and triangles of one file, in parts that can be drawn on their own."""
    def __init__(self):
        self.points, self.all, self.light, self.ranges, self.count = [], [], [], {}, 0

    def add(self, meshes, part):
        meshes = [one for one in meshes if one is not None]
        begins = np.cumsum([0] + [len(points) for points, _ in meshes])
        points, faces = np.concatenate([points for points, _ in meshes]), np.concatenate([faces + begin for (_, faces), begin in zip(meshes, begins)])
        few = lighter(points, faces)
        self.ranges[part] = [sum(t.size for t in self.all), faces.size, sum(t.size for t in self.light), few.size]
        self.points.append(points)
        self.all.append(faces + self.count)
        self.light.append(few + self.count)
        self.count += len(points)

    def save(self, name, about):
        v, corners = np.concatenate(self.points), np.concatenate(self.all + self.light).ravel()
        assert self.count < 65536, self.count
        for one in self.ranges.values():  # the lighter ones come after all the others
            one[2] += sum(t.size for t in self.all)
        colours, which = np.unique(v["tones"].reshape(-1, 9), axis=0, return_inverse=True)
        assert len(colours) <= 256, len(colours)
        about = {**about, "points": self.count, "corners": int(corners.size), "ranges": self.ranges, "colours": colours.tolist()}
        text = json.dumps(about, separators=(",", ":"), default=float).encode()
        def added(values):  # the low bytes and then the high ones
            more = np.diff(values.astype(int), prepend=0).astype("<u2")
            return (more & 255).astype("u1").tobytes() + (more >> 8).astype("u1").tobytes()
        columns = [added(v["at"][:, i]) for i in range(3)] + [v["bone"].tobytes(), v["shows"].tobytes()] + [v["normal"][:, i].tobytes() for i in range(3)] + [which.astype("u1").tobytes(), added(corners)]
        file = zlib.compress(np.uint32(len(text)).astype("<u4").tobytes() + text + b"".join(columns), 9)
        (P.ROOT / f"art/animals/person_{name}.mesh").write_bytes(file)
        full, light = (sum(t.size for t in one) // 3 for one in (self.all, self.light))
        return f"{name}: {self.count} points, {full} triangles ({light} light), {round(len(file) / 1024)} KB"


def make(name):
    model = Model()
    shapes, neck = shapes_of(name)
    head = next(shape for shape in shapes if shape.group == "head")  # the first one is the head itself
    meshes = [mesh_of(shape, shapes) for shape in shapes]
    if P.look.get("knife"):
        meshes.append(mesh_of(knife_of(), [], shows=KNIFE))
    if name in TEACHERS:
        meshes.append(mesh_of(pen_of(), [], shows=KNIFE))
    seated = name in P.CLASSMATES
    look, k = dict(P.look), 0.6 if seated else P.person_looks()[name]["k"]
    faces = [face_patch(head, STAND), face_patch(next(shape for shape in shapes_of(name, blink=True)[0] if shape.group == "head"), BLINK)]
    if seated:
        meshes, faces = [seen_only(mesh) for mesh in meshes], [seen_only(mesh) for mesh in faces]
    model.add(meshes, "body")
    model.add(faces[:1], "face")
    model.add(faces[1:], "blinking")
    P.look["k"] = k
    at = np.concatenate(model.points)["at"] / 256
    size = float(np.clip(k + 0.05, 0.7, 1))  # as in carried_shapes()
    # The room it takes, however it faces and whatever it does or carries: to the sides, up and down; and where its sheet's pictures end.
    if seated:  # with a hand up, and the picture as the sheets' are: 40 high with the floor 39 down
        return model.save(name, {"seat": True, "bones": {"neck": [float(x) for x in neck]}, "room": [13, 38, 6], "low": 1})
    far = max(float(np.hypot(at[:, 0], at[:, 1]).max()), 6.4 * look["w"] + 7.2 * size, 11.5)
    text = (P.ROOT / "art/animals/animals.js").read_text(encoding="utf-8")
    sheet = json.loads(text[text.index("{"):text.rindex("}") + 1])[f"person_{name}"]
    return model.save(name, {
        "bones": {"belt": look["belt"], "torso": look["torso"], "w": look["w"], "neck": [float(x) for x in neck]}, "size": size, "perTile": TEACHER_STEPS if name in TEACHERS else P.steps_per_tile(), "skirt": bool(look.get("skirt") or look.get("long")), "stick": bool(look.get("stick")),
        "room": [round(far, 1), round(float(at[:, 2].max()) + far * 0.3 + 1, 1), round(far * 0.3 + 2, 1)], "low": (sheet["y"] + sheet["h"]) / P.DETAIL - P.FOOT[1]})


def make_things():
    """What's carried, for a grown-up's hand at 0, 0, 0: people3d.js puts it in the hand and makes it a child's size."""
    model, looks, hand = Model(), P.person_looks(), np.array((0, 0, 30.0))
    def add(shapes, part, down, fine=None):
        meshes = []
        for shape in shapes:
            shape.bone = HANDLE if part.startswith("bag") and hasattr(shape, "ends") else BODY
        for shape in shapes:
            points, faces = mesh_of(shape, shapes, fine or float(np.clip(shape.thin * 0.6, 0.26, 0.45)))
            points["at"][:, 2] -= round(down * 256)
            meshes.append((points, faces))
        model.add(meshes, part)
    dressed = "stocker"
    P.dress_person(dressed, looks[dressed])
    for colour in sorted({look["basket"] for look in looks.values() if look.get("basket")}):
        P.dress_person(dressed, {**looks[dressed], "basket": colour}, ("basket", (), 1))
        add(P.carried_shapes(hand), f"basket{colour}", hand[2], 0.3)
    for good, shape in P.GOOD_SHAPES.items():
        add(shape(np.array((0, 0, hand[2])), 1.0), good, hand[2])
    for kind in ("stack", "one", *[f"bag{i}" for i in range(6)]):
        P.look["carry"] = (kind, (), 1)
        add(P.carried_shapes(hand), kind, hand[2] if kind.startswith("bag") else P.look["belt"], 0.3 if kind == "one" else None)
    return model.save("things", {})


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=6) as pool:
        for line in [pool.submit(make_things), *[pool.submit(make, name) for name in sys.argv[1:] or PEOPLE]]:
            print(line.result(), flush=True)
