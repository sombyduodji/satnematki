"use strict";
// Máhtte and Biret drawn live by the GPU, instead of from the ready-made sheets in art/mahtte/sprites/ (docs/live-characters-plan.md).
//
// The character is the same 3D model as in tools/make_mahtte.py: some thirty to sixty rounded shapes, looked at pixel by pixel and lit in
// three flat bands. Here the shapes go to one shader as numbers, so a new pose or hairstyle needs no new shader. Each pose is drawn once,
// when it's first needed or a little ahead, into a small picture kept on the GPU, and the game draws from that as from a sheet.
//
// The model, the poses and the painting must match tools/make_mahtte.py, which still makes the sheets: they're what's used where the GPU
// can't draw, and with ?live=0 on the address. When one is changed, change the other; tools/check_live.py compares every pose.
(function () {
  const FW = 24, FH = 40, DETAIL = 4, W = FW * DETAIL, H = FH * DETAIL, GROUND = 39;
  const UP = (17 * Math.PI) / 180, SU = Math.sin(UP), CU = Math.cos(UP);
  const YAW = { down: 0, se: 36, right: 68, ne: 130, up: 180 };
  const MATERIALS = {
    blue: "17316a 2450a6 3a78d6", red: "7d1a24 bb2a2d e44c3b", yel: "b57a14 ecb92e ffe27a", skin: "d08a62 e6a378 f9cda6", leather: "2d2227 4c3a36 6d5548",
    fur: "6b4629 a5784a d3ad7c", white: "b9ae98 ece3cf fbf6e8", silk: "c9c4b4 f4f0e4 ffffff", silver: "8d95a3 d8dde6 eef1f5", stocking: "101f47 17316a 2450a6",
    pupil: "1d1420 1d1420 1d1420", sclera: "fbf6e8 fbf6e8 fbf6e8", blush: "ee9078 ee9078 ee9078", mouth: "a2483e a2483e a2483e", hair: "fe00a1 fe00a2 fe00a3",
    strand: "fe00a1 fe00a1 fe00a2", iris: "00fea1 00fea2 00fea3", shawl: "8e2348 c23a5e e8637f", flower: "c9962e f2d15c ffe68a", fringe: "b5722a e8a84e ffd27a",
  };
  const NAMES = Object.keys(MATERIALS), M = Object.fromEntries(NAMES.map((name, i) => [name, i]));

  // ------------------------------------------------------------------ the poses: all_rows() in tools/make_mahtte.py
  const WALK_SIDE = [[[0, 3], [0, -3], 2, 0], [[0, 2], [1, -2], 2, 1], [[0, 1], [2, -1], 1, 1], [[0, 0], [1, 0], 0, 0], [[0, -3], [0, 3], -2, 0], [[1, -2], [0, 2], -2, 1], [[2, -1], [0, 1], -1, 1], [[1, 0], [0, 0], 0, 0]];
  const WALK_FRONT = [[[0, 0], [2, 0], 2, 0], [[0, 0], [2, 0], 2, 1], [[0, 0], [1, 0], 1, 1], [[0, 0], [0, 0], 0, 0], [[2, 0], [0, 0], -2, 0], [[2, 0], [0, 0], -2, 1], [[1, 0], [0, 0], -1, 1], [[0, 0], [0, 0], 0, 0]];
  const WALK_DIAGONAL = [[[0, 2], [0, -2], 2, 0], [[0, 1], [1, -1], 2, 1], [[0, 0], [2, 0], 1, 1], [[0, -1], [1, 1], 0, 0], [[0, -2], [0, 2], -2, 0], [[1, -1], [0, 1], -2, 1], [[2, 0], [0, 0], -1, 1], [[1, 1], [0, -1], 0, 0]];
  const stepsOf = (facing) => (facing === "right" ? WALK_SIDE : facing === "se" || facing === "ne" ? WALK_DIAGONAL : WALK_FRONT);
  const F = (facing, pose = {}) => ({ facing, ...pose });
  const walk = (facing, sway = 0) => stepsOf(facing).map(([left, right, swing, up]) => F(facing, { left, right, swing, up, sway }));
  const idle = (facing, sway = 0, cloth = {}) => [0, 0, 0, 1, 1, 1, 0, 0].map((up, i) => F(facing, { up, blink: i === 7, sway, ...cloth }));
  function allRows() {
    const D = (pose) => F("down", pose), R = (pose) => F("right", pose);
    const five = ["down", "up", "right", "se", "ne"], three = ["down", "up", "right"];
    const rows = [...three.map((f) => idle(f)), ...three.map((f) => walk(f))];
    rows.push([D({ squat: 1, flare: 1 }), D({ hop: 2, armsUp: true, lift: -1 }), D({ hop: 4, armsUp: true, lift: -1 }), D({ hop: 5, armsUp: true, blink: true, flare: 1 }), D({ hop: 3, armsUp: true, lift: 1, flare: 2 }), D({ hop: 1, armsUp: true, lift: 1, flare: 2 })]);
    rows.push([D({ squat: 2, flare: 1 }), D({ hop: 3, lift: -1 }), D({ hop: 6, lift: -1 }), D({ hop: 7, flare: 1 }), D({ hop: 4, lift: 1, flare: 2 }), D({ squat: 1, flare: 2 })]);
    rows.push([D({ squat: 1 }), D({ squat: 2, flare: 1 }), D({ squat: 3, flare: 2 }), D({ squat: 3, flare: 2 }), D({ squat: 3, flare: 2, blink: true }), D({ squat: 3, flare: 2 })]);
    const sat = { squat: 5.5, sitting: true };
    rows.push([D({ swing: 2, armsUp: true, sway: 1 }), D({ squat: 2, armsUp: true, lift: 1, flare: 2 }), D({ ...sat, flare: 3, blink: true }), D({ ...sat, flare: 3, blink: true }), D({ ...sat, flare: 2 }), D({ squat: 2, flare: 1 })]);
    for (const pose of [idle, walk]) for (const f of three) for (const sway of [-2, -1, 1, 2]) rows.push(pose(f, sway));
    for (const f of ["down", "up"]) rows.push(idle(f, 0, { flare: 1, lift: 1 }));
    for (const pose of [idle, walk]) for (const f of ["se", "ne"]) for (const sway of [-2, -1, 0, 1, 2]) rows.push(pose(f, sway));
    for (const f of five) rows.push([F(f, { left: [2, 0], right: [1, 0], lift: -1 }), F(f, { left: [3, 0], right: [3, 0], flare: 1 }), F(f, { left: [1, 0], right: [2, 0], lift: 1, flare: 2 })]);
    const bent = { squat: 2, bend: 2, flare: 1 };
    rows.push([D({ squat: 3, bend: 1, flare: 2 }), D(bent), D({ pat: -1, sway: 1, ...bent }), D({ pat: -2, sway: 2, ...bent }), D({ pat: 1, sway: -1, ...bent }), D({ pat: 2, sway: -2, ...bent }), D({ sway: 2, flare: 1 }), D({ sway: -2, flare: 1 })]);
    const side = [[[0, 4], [3, -4], 3, 0], [[1, 2], [4, -2], 3, 1], [[3, 0], [3, 0], 1, 2], [[4, -2], [1, 2], -1, 1], [[3, -4], [0, 4], -3, 0], [[4, -2], [1, 2], -3, 1], [[3, 0], [3, 0], -1, 2], [[1, 2], [4, -2], 1, 1]];
    const front = [[[0, 0], [4, 0], 3, 0], [[1, 0], [4, 0], 3, 1], [[3, 0], [3, 0], 1, 2], [[4, 0], [1, 0], -1, 1], [[4, 0], [0, 0], -3, 0], [[4, 0], [1, 0], -3, 1], [[3, 0], [3, 0], -1, 2], [[1, 0], [4, 0], 1, 1]];
    const diagonal = [[[0, 2], [3, -2], 3, 0], [[1, 1], [4, -1], 3, 1], [[3, 0], [3, 0], 1, 2], [[4, -1], [1, 1], -1, 1], [[3, -2], [0, 2], -3, 0], [[4, -1], [1, 1], -3, 1], [[3, 0], [3, 0], -1, 2], [[1, 1], [4, -1], 1, 1]];
    for (const [f, steps] of [["down", front], ["up", front], ["right", side], ["se", diagonal], ["ne", diagonal]])
      for (const sway of [-3, -2, -1, 0, 1, 2, 3]) rows.push(steps.map(([left, right, swing, up]) => F(f, { left, right, swing, up, sway, flare: 1, lift: -1 })));
    rows.push([R({ squat: 2, flare: 1, lift: -1, sway: -3 }), ...[1, 2, 3, 4].map((stage) => R({ flat: stage < 4 ? stage % 2 : 0, blink: stage === 4 })), R({ squat: 4, flare: 2, sway: -1 })]);
    rows.push([R({ squat: 3, flare: 1 }), ...[0, 1, 2, 1, 0, -1].map((chair) => R({ chair }))]);
    for (const strokes of [[1, 2, 3, 2, 1, 2], [-6, -5, -4, -5, -6, -5]]) rows.push(strokes.map((reach) => R({ reach })));
    rows.push([[-8, 2, 1, 0, 0], [-10, 1, 1, 0, 0], [-9, 3, 0, 0, 0], [-4, 7, 0, 1, 1], [2, 8, 0, 2, 2], [3, 7, 0, 2, 1]].map(([reach, reachX, up, squat, flare]) => R({ reach, reachX, up, squat, flare })));
    rows.push([3, 5, 8, 9, 7, 4].map((reachX) => R({ reach: 3, reachX, squat: 2, flare: 1 })));
    rows.push([[-6, -2, 0, 0], [-9, 0, 1, 0], [-10, 3, 1, 1], [-7, 8, 0, 1], [-3, 9, 0, 1], [1, 7, 0, 0]].map(([reach, reachX, up, flare]) => R({ reach, reachX, up, flare })));
    rows.push([1, 2, 3].map((handUp) => F("ne", { seated: true, handUp })));
    rows.push([0, 1, 1, 0, 0, -1, -1].map((kick) => F("ne", { seated: true, kick })));
    for (const f of five) rows.push(stepsOf(f).map(([l, r, s, u]) => F(f, { left: [Math.min(l[0], 1), Math.round(l[1] * 6) / 10], right: [Math.min(r[0], 1), Math.round(r[1] * 6) / 10], swing: s * 0.5, squat: 3 - u * 0.5, flare: 2 })));
    rows.push([[3, 4, 1], [4, 5, 1], [2, 6, 0], [1, 8, 0], [2, 9, 0], [3, 6, 0]].map(([reach, reachX, bend]) => R({ reach, reachX, bend })));
    return rows;
  }
  const ROWS = allRows();
  // The same pose wherever it comes in the rows. What's zero says nothing.
  const keyOf = (spec) => Object.keys(spec).sort().filter((k) => spec[k] !== 0 && spec[k] !== false || k === "flat" || k === "chair").map((k) => `${k}:${spec[k]}`).join(";");
  const KEYS = ROWS.map((row) => row.map(keyOf));
  // ------------------------------------------------------------------ between the poses
  // The sheets have five facings, eight steps and whole sways. Drawn live, a turn, a step and the cloth can also be somewhere between two of
  // them. What falls on one of the sheets' own poses is that pose, with the same key, so it's drawn only once and looks the same.
  const FACINGS = ["down", "se", "right", "ne", "up"];
  const RUN_FROM = 62, RUN_ORDER = ["down", "up", "right", "se", "ne"], CROUCH_FROM = 106, JUMP_FROM = 56; // as in src/game.js
  const GAITS = {
    stand: idle, walk, run: (facing) => ROWS[RUN_FROM + RUN_ORDER.indexOf(facing) * 7 + 3],
    crouch: (facing) => ROWS[CROUCH_FROM + RUN_ORDER.indexOf(facing)], jump: (facing) => ROWS[JUMP_FROM + RUN_ORDER.indexOf(facing)],
  };
  const GAIT_POSES = Object.fromEntries(Object.entries(GAITS).map(([gait, of]) => [gait, FACINGS.map((facing) => of(facing))]));
  // How finely, by how long the GPU takes for a pose: degrees between two poses of a turn, poses to a step, and how much the cloth moves at
  // a time. Finer than it can keep up with looks worse, as the nearest pose has to stand in more often.
  const FINE = [
    { ms: 5, turn: 12.5, steps: 3, sway: 0.25, puff: 0.5 },
    { ms: Infinity, turn: 17, steps: 2, sway: 0.5, puff: 0.5 },
  ];
  const FINE_ENOUGH = 0.8; // how far apart two poses can be before it shows much
  const round2 = (v) => Math.round(v * 100) / 100 || 0;
  const mix = (a, b, t) => round2(a + (b - a) * t);

  // The pose of a gait: turned this many degrees from facing the viewer (0–180), at this step (2.5 is halfway from the third to the fourth),
  // with the cloth blown sideways by sway, and out and up by puff.
  function softSpec(gait, turned, step, sway, puff, fine = FINE[0]) {
    const poses = GAIT_POSES[gait];
    let k = 0;
    while (k < 3 && turned > YAW[FACINGS[k + 1]]) k++;
    const from = YAW[FACINGS[k]], span = YAW[FACINGS[k + 1]] - from;
    const parts = Math.round(span / fine.turn), part = Math.round(Math.max(0, Math.min(1, (turned - from) / span)) * parts);
    const t = part / parts, near = poses[k + (part === parts ? 1 : 0)], far = poses[k + (part ? 1 : 0)], many = near.length;
    const at = Math.floor(step * fine.steps + 1e-6) / fine.steps, i = Math.floor(at + 1e-6), u = Math.max(0, at - i);
    const next = gait === "jump" ? Math.min(i + 1, many - 1) : (i + 1) % many;
    const [a, b, c, d] = [near[i % many], far[i % many], near[next], far[next]];
    const value = (of) => mix(of(a) + (of(b) - of(a)) * t, of(c) + (of(d) - of(c)) * t, u);
    const spec = { facing: a.facing };
    if (part && part < parts) {
      spec.yaw = round2(from + span * t);
      spec.along = mix(k ? 1 : 0, k < 3 ? 1 : 0, t);
    }
    for (const name of ["up", "swing", "squat", "hop", "flare", "lift"]) spec[name] = value((pose) => pose[name] ?? 0);
    for (const name of ["left", "right"]) if (a[name]) spec[name] = [0, 1].map((n) => value((pose) => pose[name][n]));
    if (a.blink) spec.blink = true;
    const out = Math.round(puff / fine.puff) * fine.puff;
    spec.sway = round2(Math.round(sway / fine.sway) * fine.sway);
    spec.flare = round2(spec.flare + out);
    if (gait === "stand") spec.lift = round2(spec.lift + out);
    return spec;
  }

  // The same for sitting at a desk: the legs swinging, and a hand on its way up (0 to 1) or waving there (-1 to 1).
  function seatSpec(kick, raised, wave) {
    const spec = { facing: "ne", seated: true, kick: round2(Math.round(kick * 4) / 4) };
    if (raised > 0.05) Object.assign(spec, { raised: round2(Math.round(raised * 8) / 8), wave: raised > 0.95 ? round2(Math.round(wave * 2) / 2) : 0 });
    return spec;
  }

  // How differently two poses look, roughly: to show the nearest one there is while the right one is on its way.
  const yawOf = (spec) => spec.yaw ?? YAW[spec.facing];
  const WEIGHTS = Object.entries({ up: 0.5, swing: 0.3, squat: 1, hop: 1, flare: 0.5, lift: 0.5, sway: 0.5, reach: 3, bend: 3, pat: 3, sitting: 50, seated: 50, armsUp: 50, blink: 2, kick: 0.6, raised: 10, wave: 0.3, handUp: 5 });
  const placeOf = (spec) => new Float32Array([
    yawOf(spec) / 10, ...WEIGHTS.map(([name, weight]) => (spec[name] ?? 0) * weight), ...["left", "right"].flatMap((name) => (spec[name] ?? [0, 0]).map((v) => v * 0.4)),
    ...["chair", "flat"].map((name) => ((spec[name] ?? -2) + 2) * 50),
  ]);
  function apart(a, b, most = Infinity) {
    let far = 0;
    for (let i = 0; i < a.length && far < most; i++) far += Math.abs(a[i] - b[i]);
    return far;
  }

  const STILL = ROWS.map((row) => row.map((spec) => keyOf({ ...spec, sway: 0 }))); // the same pose with the cloth hanging straight

  // ------------------------------------------------------------------ the model: model() in tools/make_mahtte.py
  const BALL = 0, TUBE = 1, FACE_HOLE = 2, SHAWL = 3, CLOSE_HOLE = 4, BOWL = 5;
  const PAINT = { plain: 0, torso: 1, skirt: 2, belt: 3, sleeve: 4, shawl: 5, brooch: 6, band: 7, face: 8, hair: 9, collar: 10, swept: 11, crop: 12 };
  // Where the curls are round the head: how far round, how high and how big. As the script's random numbers gave them.
  const CURLS = [[4.46151, 0.6831, 1.86073], [2.22895, -0.56101, 1.76836], [2.75643, -0.5753, 1.53413], [5.29646, 0.42641, 1.66416], [2.87027, 0.95741, 2.12837], [4.63019, -0.00253, 1.84512], [3.90976, -0.54968, 1.88892], [2.16724, 0.80142, 1.54495], [3.92048, 0.78565, 1.65912], [4.85043, 0.78912, 1.51296], [4.04223, -0.64802, 1.85235], [2.87767, -0.31463, 1.72746], [4.46673, -0.12785, 1.60433], [4.0036, 0.0901, 2.05926], [2.01272, -0.12236, 2.05992], [3.18039, 0.18554, 1.66534], [1.06251, 0.88982, 1.56008], [4.63319, -0.043, 2.16572], [2.71753, 0.89513, 1.88931], [2.03258, 0.57335, 1.97207], [3.94208, 0.11531, 1.65532], [3.75604, -0.4733, 1.98456], [3.73216, -0.02875, 2.05897], [1.83431, -0.00574, 2.05855], [2.63604, 0.52688, 1.92876], [5.0463, 0.98627, 2.00657], [4.47803, -0.39777, 1.99902], [4.64478, 0.01202, 1.88728], [3.0618, 0.93156, 1.72209], [2.72896, -0.64848, 1.79413]];
  const HANGING = ["mid", "long", "braids", "ponytail", "lowtail", "bob", "curls"];

  function modelOf(spec, who) {
    let { facing, up = 0, left = [0, 0], right = [0, 0], swing = 0, blink = false, hop = 0, sway = 0, armsUp = false, flare = 0, lift = 0, squat = 0, sitting = false, pat = 0, bend = 0, along = facing !== "down" && facing !== "up" ? 1 : 0,
      reach = 0, reachX = 6, seated = false, kick = 0, handUp = 0, raised = 0, wave = 0, chair = null, flat = null } = spec;
    const lying = flat !== null; // the slide on the tummy: flat on the floor, the head held up to see where it's going
    if (lying) { squat = 3; flare = flat; lift = 2 + flat; }
    const yaw = (yawOf(spec) * Math.PI) / 180, worldX = [Math.cos(yaw), Math.sin(yaw)];
    const girl = who.gender === "girl", length = who.length, onChair = chair !== null;
    const belt = seated || onChair ? 9.2 : 9.4 + up + hop - squat;
    const collar = belt + 8.6, cy = 0.3, cz = collar + 4.1;
    const shapes = [];
    let head = 0;
    const ball = (at, radii, paint, value = 0, type = BALL) => shapes.push({ type, paint, value, head, a: at, b: radii, r0: 0, r1: 0, wide: 1, floor: -99 });
    const tube = (a, b, r0, r1, paint, value = 0, wide = 1, floor = -99) => shapes.push({ type: TUBE, paint, value, head, a, b, r0, r1, wide, floor });
    const P = PAINT;

    const cloth = girl ? M.stocking : M.leather;
    const leg = (hip, knee, ankle, footZ, footY) => {
      const x = hip[0];
      tube(hip, knee, 1.95, 1.65, P.plain, cloth);
      tube(knee, ankle, 1.65, 1.55, P.band, cloth);
      ball([x, footY + 0.75, footZ + 1.05], [1.75, 2.55, 1.15], P.plain, M.fur);
      tube([x, footY + 2.3, footZ + 1.1], [x, footY + 3.5, footZ + 2.1], 0.8, 0.3, P.plain, M.fur);
    };
    if (seated || onChair) {
      for (const [x, shift] of [[-2.2, seated ? kick : -chair], [2.2, seated ? -kick : chair]]) leg([x, 0, belt - 1], [x, 6.4, belt - 1.2], [x, 7 + shift * 1.1, 3.4], 1.2, 7 + shift * 1.1);
    } else if (sitting) {
      for (const x of [-2.6, 2.6]) leg([x, 0, belt - 1], [x, 4.5, 2.4], [x, 7.5, 2.1], 0, 7.5);
    } else {
      for (const [x, [rise, shift]] of [[-2.2, left], [2.2, right]]) {
        const forward = rise * 1.1 + (shift * 1.25 - rise * 1.1) * along, footZ = hop + rise;
        leg([x, 0, belt - 1], [x, forward * 0.6 + 0.8, (belt - 1 + footZ + 2.1) / 2], [x, forward, footZ + 2.1], footZ, forward);
      }
    }

    tube([0, 0, belt], [0, 0, collar - 0.9], 3.9, 3.35, P.torso, 0, 1.42);
    ball([0, 0, collar - 1], [5.3, 3.6, 2.2], P.torso);
    if (girl) {
      tube([0, 0, collar], [0, 0, collar + 1.2], 1.9, 1.8, P.plain, M.skin);
      tube([0, 0, collar - 0.4], [0, 0, collar + 0.1], 3.05, 2.9, P.collar, 0, 1.2);
    } else tube([0, 0, collar - 0.5], [0, 0, collar + 1.5], 2.95, 2.75, P.collar);
    tube([0, 0, belt - 0.05], [0, 0, belt + 0.05], 3.95, 3.95, P.belt, 0, 1.42);

    if (seated || onChair) {
      const hem = belt - (girl ? 6.8 : 3.6), lap = girl ? 7.6 : 5.3;
      tube([0, 0, belt - 0.2], [0, 0, belt - 2.4], 3.95, 4.6, P.plain, M.blue, 1.35);
      tube([0, 0.5, belt - 0.7], [0, lap, belt - 1.1], 3.7, 3.2, P.plain, M.blue, 1.4);
      tube([0, -1.2, belt - 0.5], [0, -1.5, hem], 3.7, 4, P.skirt, hem, 1.3, hem);
      if (girl) tube([0, lap - 0.2, belt - 1.4], [0, lap + 0.2, 3], 3, 3, P.skirt, 3, 1.4, 3);
      else tube([0, lap, belt - 1.2], [0, lap + 0.3, belt - 1.8], 2.9, 2.9, P.plain, M.red, 1.4);
    } else {
      const hem = Math.max(0.25, belt - ((girl ? 7.2 : 4.6) - lift));
      tube([0, 0, belt - 0.2], [worldX[0] * sway * 0.8, worldX[1] * sway * 0.8, hem], 3.95, 4.5 + flare * 0.8 + (girl ? 0.6 : 0), P.skirt, hem, 1.28, hem);
    }

    if (girl) {
      shapes.push({ type: SHAWL, paint: P.shawl, value: 0, head, a: [0, 0, collar - 1.7], b: [0, 0, collar - 9], r0: 6.5, r1: 6.5, wide: 1, floor: -99 });
      ball([0, 3.75, collar - 5.3], [1.25, 0.42, 1.25], P.brooch);
      ball([0, 3.8, collar - 7], [0.5, 0.22, 0.5], P.plain, M.silver);
    } else {
      ball([0, 3.05, collar - 1.9], [1.45, 0.75, 1.9], P.plain, M.silk);
      ball([0, 2.75, collar - 0.2], [1.9, 0.9, 0.85], P.plain, M.silk);
    }

    const shoulder = collar - 1.6;
    for (const [side, swung] of [[-1, swing], [1, -swing]]) {
      let hand;
      if (lying) hand = [side * 3.2, 1.8, shoulder + 7];
      else if (armsUp) hand = [side * 6.2, 0.6, cz + 5.5];
      else if (handUp && side === -1) hand = [-9.2, 0.4, shoulder + (handUp === 1 ? 2 : 10.5 + handUp * 0.4)];
      else if (seated) {
        hand = [side * 4.4, 3.4, belt + 0.6];
        if (raised && side === -1) { // on its way up, in a curve out to the side, and waving there: as seatedBones() in people3d.js
          const out = [-13, 0.6, shoulder - 0.5], top = [-9.2 + wave * 0.35, 0.4, shoulder + 11.5 + wave * 0.2];
          hand = hand.map((v, j) => v * (1 - raised) ** 2 + out[j] * 2 * raised * (1 - raised) + top[j] * raised * raised);
        }
      }
      else if (onChair) hand = [side * 4, 4.6, belt + 0.2];
      else if (pat && pat < 0 === side < 0) hand = [side * (4.8 - Math.abs(pat) * 1.5), 3.6, belt - Math.abs(pat) * 1.1];
      else if (reach && side === -1) hand = [-3, reachX + 1, shoulder - reach];
      else hand = [side * 6.4, swung * 1.35, shoulder - 7.2 + Math.abs(swung) * 0.25];
      tube([side * 5.2, 0, shoulder], hand, 1.45, 1.2, P.sleeve);
      ball(hand, [1.25, 1.25, 1.25], P.plain, M.skin);
    }

    head = 1;
    ball([0, cy, cz], [5.5, 5.1, 5], P.face);
    ball([0, cy + 5.05, cz - 1.6], [0.5, 0.38, 0.42], P.plain, M.skin);
    hair(ball, tube, length, cy, cz, sway, worldX, HANGING.includes(length) ? lift : 0);
    return { shapes, belt, collar, centre: [0, cy, cz], blink, girl, leather: who.outfit === "ohcejohka", seated, ...spacesOf(yaw, collar, (bend * 12 - (lying ? 68 : 0)) * (Math.PI / 180), lying) };
  }

  function hair(ball, tube, length, cy, cz, sway, worldX, lift) {
    const P = PAINT, way = Math.max(-1, Math.min(1, sway)); // a small sway only starts to show the tuft
    const bend = (reach) => [worldX[0] * sway * 0.55 * reach * reach, worldX[1] * sway * 0.55 * reach * reach];
    const lined = (at, radii, type = BALL, from = cy) => ball(at, radii, P.hair, from, type);
    if (length === "crop") ball([0, cy, cz], [5.64, 5.24, 5.14], P.crop, 0, CLOSE_HOLE);
    else if (length === "fringe") lined([0, cy, cz], [6.25, 5.85, 5.5], BOWL);
    else if (length === "swept") {
      ball([0, cy, cz], [5.92, 5.52, 5.42], P.swept, 0, FACE_HOLE);
      ball([0, cy + 1.2, cz + 3.6], [4.4, 3.6, 2.2], P.swept);
    } else lined([0, cy, cz], [5.92, 5.52, 5.42], FACE_HOLE);
    if (length === "parting") {
      for (const [x, z, wide] of [[-2.6, 3.4, 2], [-0.2, 3, 2.3], [2.3, 2.6, 2.2], [4, 1.5, 1.3]]) ball([x, cy + 3.7 - Math.abs(x) * 0.26, cz + z], [wide, 1.15, 1.25], P.plain, M.hair);
      tube([-3.7, cy + 3.2, cz + 3.1], [-3.3, cy - 2.5, cz + 4.5], 0.2, 0.15, P.plain, M.strand);
    } else if (!["crop", "fringe", "swept"].includes(length)) {
      for (const [x, drop] of [[-3.5, 1.6], [-1.3, 1], [1.2, 1.3], [3.4, 1.7]]) ball([x, cy + 3.9 - Math.abs(x) * 0.28, cz + 2.9 - drop * 0.55], [1.7, 1.1, drop], P.plain, M.hair);
    }
    if (length === "tousled") {
      for (const [x, y, rise] of [[-3.6, -0.4, 2.3], [-1.2, 1, 2.8], [1.4, -0.6, 3], [3.6, 0.6, 2.3]]) tube([x * 0.8, cy + y, cz + 4], [x * 1.1 + way * 0.6, cy + y, cz + 4.8 + rise], 1.4, 0.25, P.plain, M.hair);
    } else if (["short", "parting", "swept", "fringe"].includes(length) && sway) tube([3 * way, cy - 2.5, cz + 0.5], [4.8 * way, cy - 3, cz - 1.8], 1.2, 0.4, P.plain, M.hair);
    if (length === "bun") lined([0, cy - 3.2, cz + 4], [2.5, 2.5, 2.3], BALL, cy - 3.2);
    if (length === "ponytail") {
      const tie = [0, cy - 4.9, cz + 2], m = bend(0.45), e = bend(1);
      const middle = [m[0] * 1.4, tie[1] - 1.6 + m[1] * 1.4, tie[2] - 3.4];
      ball(tie, [1.25, 1.1, 1.1], P.plain, M.red);
      tube(tie, middle, 1.2, 1.75, P.hair, cy);
      tube(middle, [e[0] * 1.6, tie[1] - 1.4 + e[1] * 1.6, tie[2] - 9.6 + lift], 1.75, 0.45, P.hair, cy);
    }
    if (length === "lowtail") {
      const tie = [0, cy - 4.5, cz - 2.4], e = bend(1);
      ball(tie, [1.05, 0.95, 0.9], P.plain, M.leather);
      tube(tie, [e[0] * 1.3, tie[1] - 0.9 + e[1] * 1.3, tie[2] - 6.4 + lift], 1.15, 0.55, P.hair, cy);
    }
    if (length === "bob") {
      const e = bend(1), s = bend(0.8);
      tube([0, cy - 1.4, cz], [e[0], cy - 2.2 + e[1], cz - 4.2 + lift * 0.4], 5.5, 5, P.hair, cy, 1.1);
      for (const side of [-1, 1]) lined([side * 5.4 + s[0], cy + 0.8 + s[1], cz - 3.2 + lift * 0.4], [1.6, 2.2, 2.6]);
    }
    if (length === "curls") {
      for (const [angle, high, size] of CURLS) {
        const r = Math.sqrt(Math.max(0.05, 1 - high * high)), b = bend(Math.max(0, -high));
        lined([Math.sin(angle) * r * 6 + b[0] * 0.6, cy + Math.cos(angle) * r * 5.6 + b[1] * 0.6, cz + high * 5.8], [size, size, size]);
      }
    }
    if (length === "mid" || length === "long") {
      const drop = length === "mid" ? 8 : 13, e = bend(1);
      tube([0, cy - 1.7, cz - 0.5], [e[0], cy - 3.4 + e[1], cz - drop + lift * 0.8], 4.9, 2.7, P.hair, cy, 1.08);
      for (const side of [-1, 1]) tube([side * 5, cy + 0.3, cz - 0.8], [side * 5 + e[0], cy + 0.2 + e[1], cz - drop * 0.82 + lift * 0.8], 1.5, 0.75, P.plain, M.hair);
    }
    if (length === "braids") {
      for (const side of [-1, 1]) {
        let at;
        for (let i = 0; i < 9; i++) {
          const t = i / 8, b = bend(t);
          at = [side * 5.35 + b[0], cy - 1.2 + 0.6 * t + b[1], cz - 1.8 - 11.5 * t + lift * t];
          ball(at, [1.5 - 0.3 * t, 1.5 - 0.3 * t, 1.05], P.plain, i === 8 ? M.red : M.hair);
        }
        ball([at[0], at[1], at[2] - 1.4], [0.8, 0.8, 0.9], P.plain, M.hair);
      }
    }
  }

  // From the world into the body's own space and the head's, and back, for finding what each shape covers on the picture.
  function spacesOf(yaw, collar, pitch, lying) {
    const c = Math.cos(yaw), s = Math.sin(yaw);
    const tip = (p, angle, about) => {
      const ca = Math.cos(angle), sa = Math.sin(angle), y = p[1] - about[1], z = p[2] - about[2];
      return [p[0], ca * y - sa * z + about[1], sa * y + ca * z + about[2]];
    };
    const lie = (84 * Math.PI) / 180, about = [0, 0, 3.6], neck = [0, 0, collar];
    const body = (p) => {
      const q = [p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2]];
      return lying ? tip([q[0], q[1] + 6.5, q[2]], lie, about) : q;
    };
    const back = (q, head) => {
      if (head) q = tip(q, -pitch, neck);
      if (lying) { q = tip(q, -lie, about); q = [q[0], q[1] - 6.5, q[2]]; }
      return [q[0] * c + q[1] * s, -q[0] * s + q[1] * c, q[2]];
    };
    const matrix = (f) => { // columns, and what's added
      const o = f([0, 0, 0]), columns = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].flatMap((axis) => f(axis).map((v, i) => v - o[i]));
      return { m: new Float32Array(columns), o };
    };
    return { body: matrix(body), head: matrix((p) => tip(body(p), pitch, neck)), back };
  }

  // ------------------------------------------------------------------ the shaders
  const MOST = 32; // shapes one tile looks at; one with more is cut in four
  const VS = `#version 300 es
  void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }`;
  const MODEL_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform vec4 uA[${MOST}], uB[${MOST}], uC[${MOST}]; uniform ivec4 uT[${MOST}]; uniform int uCount;
  uniform mat3 uBody, uHead; uniform vec3 uBodyAt, uHeadAt, uCentre;
  uniform vec2 uRange; uniform float uBelt, uCollar; uniform bool uBlink, uGirl, uLeather, uSeated;
  uniform highp sampler2D uPalette;
  layout(location=0) out vec4 oColour; layout(location=1) out vec4 oPart;
  const int ${NAMES.map((name, i) => `m_${name} = ${i}`).join(", ")};
  float shawlEdge(vec3 p) { float x = abs(p.x); return p.y >= 0.0 ? uCollar - 6.6 + x * 0.5 : uCollar - 8.6 + x * 0.78; }
  float ball(vec3 q, vec3 r) { float k0 = length(q / r), k1 = length(q / (r * r)); return k1 > 1e-6 ? k0 * (k0 - 1.0) / k1 : -min(r.x, min(r.y, r.z)); }
  float tube(vec3 p, vec3 a, vec3 b, float r0, float r1, float wide) {
    vec3 s = vec3(1.0 / wide, 1.0, 1.0), q = (p - a) * s, u = (b - a) * s;
    float h = clamp(dot(q, u) / max(dot(u, u), 1e-9), 0.0, 1.0);
    return length(q - u * h) - mix(r0, r1, h);
  }
  float away(int i, vec3 p) {
    int t = uT[i].x; vec4 a = uA[i], b = uB[i]; float d;
    if (t == ${TUBE}) d = max(tube(p, a.xyz, b.xyz, a.w, b.w, uC[i].x), uC[i].y - p.z);
    else if (t == ${SHAWL}) {
      d = min(ball(p - vec3(0, 0, uCollar - 1.7), vec3(6.3, 4.45, 3.5)), tube(p, vec3(0, 0, uCollar - 1.0), vec3(0, 0, uCollar - 9.0), 3.95, 4.3, 1.5));
      float opening = p.y > 0.0 ? 0.1 + max(p.z - (uCollar - 5.4), 0.0) * 0.44 - abs(p.x) : -99.0;
      d = max(max(d, 2.55 - length(p.xy)), max(shawlEdge(p) - p.z, opening));
    } else {
      d = ball(p - a.xyz, b.xyz);
      if (t == ${FACE_HOLE}) d = max(d, 4.6 - length((p - uCentre - vec3(0, 4.1, -1.9)) / vec3(1.32, 1.0, 1.02)));
      else if (t == ${CLOSE_HOLE}) d = max(d, 4.75 - length((p - uCentre - vec3(0, 4.1, -1.5)) / vec3(1.3, 1.0, 1.02)));
      else if (t == ${BOWL}) { float y = p.y - uCentre.y; d = max(d, uCentre.z - 2.2 + max(y - 2.2, 0.0) * 1.8 + (y > 2.2 ? 2.2 : 0.0) - p.z); }
    }
    if (uSeated && abs(p.x) < 4.8 && abs(p.y) < 4.8) d = max(d, 6.8 - p.z); // the chair's seat, which the gákti lies on
    return d;
  }
  float nearest(vec3 p) {
    vec3 b = uBody * p + uBodyAt, h = uHead * p + uHeadAt; float d = 1e3;
    for (int i = 0; i < uCount; i++) d = min(d, away(i, uT[i].z == 1 ? h : b));
    return d;
  }
  float grain(vec3 p) { return fract(sin(dot(p, vec3(12.9898, 78.233, 37.719))) * 43758.5453); }
  bool within(float x, float z, float rx, float rz) { x /= rx; z /= rz; return x * x + z * z < 1.0; }
  int face(vec3 p) {
    vec3 q = p - uCentre; int m = m_skin;
    if (q.y <= 0.6) return m;
    for (int k = 0; k < 2; k++) {
      float side = k == 0 ? -1.0 : 1.0, ex = q.x - side * 2.35, ez = q.z + 0.35;
      if (uBlink) { if (abs(ex) < 1.35 && abs(ez + 0.3) < 0.28) m = m_pupil; continue; }
      if (within(ex, ez, 1.42, 1.75)) {
        m = m_sclera;
        if (within(ex, ez + 0.12, 1.22, 1.62)) m = m_iris;
        if (within(ex, ez + 0.12, 0.58, 0.8)) m = m_pupil;
        if (within(ex + 0.4, ez - 0.5, 0.36, 0.42)) m = m_sclera;
        if (ez > ${window.SATNE_SOFT ? "1.32 - ex * ex * 0.28" : "1.05"}) m = m_pupil;
      }
      if (within(q.x - side * 3.55, q.z + 2.1, 0.85, 0.45)) m = m_blush;
    }
    if (${window.SATNE_SOFT ? "abs(q.x) < 1.3 && abs(q.z + 3.2 - q.x * q.x * 0.36) < 0.24" : "abs(q.x) < 0.95 && abs(q.z + 2.95 + q.x * q.x * 0.1) < 0.2"}) m = m_mouth;
    return m;
  }
  int paint(int i, vec3 p) {
    int kind = uT[i].y, m = m_blue; float value = uC[i].z, x = p.x, y = p.y, z = p.z, round_ = atan(x, y);
    if (kind == ${PAINT.plain}) return int(value + 0.5);
    if (kind == ${PAINT.face}) return face(p);
    if (kind == ${PAINT.hair}) return abs(mod(atan(x, y - value) + 7.0, 0.55) - 0.27) < 0.045 ? m_strand : m_hair;
    if (kind == ${PAINT.swept}) return abs(mod(x + 40.0, 1.5) - 0.75) < 0.16 ? m_strand : m_hair;
    if (kind == ${PAINT.crop}) return grain(p * 3.2) > 0.42 ? m_hair : m_strand;
    if (kind == ${PAINT.torso}) {
      if (y > 0.2 && abs(x) < 3.5) {
        bool chest = z > uBelt + 4.6 && z < uCollar + 0.5;
        if (chest) m = m_red;
        if (z > uBelt + 3.85 && z <= uBelt + 4.6) m = m_yel;
        if (z > uBelt + 3.0 && z <= uBelt + 3.85) m = m_red;
        float slit = abs(x) - (z - (uBelt + 4.8)) * 0.42;
        if (chest && slit < 0.4) m = slit > -0.15 ? m_blue : uGirl ? m_red : m_silk;
      }
      if (y < -0.2) {
        if (z > uCollar - 3.1 && z < uCollar - 2.2) m = m_red;
        if (z > uCollar - 3.9 && z <= uCollar - 3.1) m = m_yel;
        if (abs(abs(x) - 2.5) < 0.42 && z <= uCollar - 3.9) m = m_red;
      }
      return m;
    }
    if (kind == ${PAINT.skirt}) {
      if (uGirl) return z < value + 0.55 ? m_blue : z < value + 2.9 ? m_red : z < value + 3.45 ? m_yel : m_blue;
      return z < value + 0.5 || (z > value + 0.95 && z < value + 1.4) ? m_red : m_blue;
    }
    if (kind == ${PAINT.belt}) {
      z -= uBelt;
      bool stud = abs(mod(round_ + 7.0, 0.62) - 0.31) < 0.14 && abs(z) < 0.32;
      if (uLeather) return stud ? m_silver : m_leather;
      return z > 0.42 ? m_red : z < -0.42 ? m_blue : stud ? m_red : m_white;
    }
    if (kind == ${PAINT.sleeve}) { vec3 u = uB[i].xyz - uA[i].xyz; return dot(p - uA[i].xyz, u) / max(dot(u, u), 1e-9) > 0.82 ? m_red : m_blue; }
    if (kind == ${PAINT.shawl}) {
      float ca = (mod(round_ + 7.0, 0.72) - 0.36) * 4.6, cz = mod(z + 40.0, 2.6) - 1.3, r = ca * ca + cz * cz, above = z - shawlEdge(p);
      if (above < 1.2) return abs(fract(x * 2.2 + y * 1.1 + 40.0) - 0.5) < 0.2 ? m_shawl : m_fringe;
      return above < 1.65 ? m_shawl : r < 0.08 ? m_sclera : r < 0.42 ? m_flower : m_shawl;
    }
    if (kind == ${PAINT.brooch}) return length(vec2(x, z - (uCollar - 5.3))) < 0.55 ? m_red : m_silver;
    if (kind == ${PAINT.band}) { z -= uB[i].z; return z < 0.1 ? m_blue : z <= 0.5 ? m_white : z < 0.85 ? m_red : int(value + 0.5); }
    if (uGirl) return y > 0.0 ? m_red : m_blue; // the neck
    if (y > 0.0 && abs(x) < 0.42) return m_blue;
    z -= uCollar;
    return z > -0.25 && z < 0.2 ? m_yel : m_red;
  }
  void main() {
    // Row 0 of the picture is its top, as on a sheet.
    vec2 s = vec2(gl_FragCoord.x / ${DETAIL}.0 - ${FW / 2}.0, ${GROUND}.0 - gl_FragCoord.y / ${DETAIL}.0);
    vec3 from = vec3(s.x, ${(-SU).toFixed(8)} * s.y, ${CU.toFixed(8)} * s.y), way = vec3(0.0, ${CU.toFixed(8)}, ${SU.toFixed(8)});
    float t = uRange.x; bool hit = false;
    for (int k = 0; k < 60; k++) {
      float d = nearest(from + way * t);
      if (d < 0.02) { hit = true; break; }
      t -= d * 0.9;
      if (t < uRange.y) break;
    }
    if (!hit) { oColour = vec4(0.0); oPart = vec4(0.0); return; }
    vec3 p = from + way * t, b = uBody * p + uBodyAt, h = uHead * p + uHeadAt;
    float best = 1e3; int part = 0;
    for (int i = 0; i < uCount; i++) { float d = away(i, uT[i].z == 1 ? h : b); if (d < best) { best = d; part = i; } }
    int m = paint(part, uT[part].z == 1 ? h : b);
    vec2 e = vec2(1.0, -1.0) * 0.035;
    vec3 n = normalize(e.xyy * nearest(p + e.xyy) + e.yyx * nearest(p + e.yyx) + e.yxy * nearest(p + e.yxy) + e.xxx * nearest(p + e.xxx));
    float lit = dot(n, vec3(-0.5, 0.62, 0.6)) / ${Math.hypot(0.5, 0.62, 0.6).toFixed(8)};
    ${window.SATNE_SOFT ? `vec3 dark = texelFetch(uPalette, ivec2(0, m), 0).rgb, middle = texelFetch(uPalette, ivec2(1, m), 0).rgb, light = texelFetch(uPalette, ivec2(2, m), 0).rgb;
    float open = 1.0 - 0.45 * clamp(1.0 - nearest(p + n * 0.9) / 0.9, 0.0, 1.0) - 0.25 * clamp(1.0 - nearest(p + n * 2.0) / 2.0, 0.0, 1.0);
    oColour = vec4(mix(mix(dark, middle, smoothstep(-0.55, 0.3, lit)), light, smoothstep(0.25, 1.0, lit) * 0.85) * mix(1.0, open, 0.7), 1.0);`
    : "oColour = vec4(texelFetch(uPalette, ivec2(lit > 0.62 ? 2 : lit > 0.06 ? 1 : 0, m), 0).rgb, 1.0);"}
    float depth = floor(clamp((t + 32.0) / 64.0, 0.0, 1.0) * 65535.0);
    oPart = vec4(floor(depth / 256.0) / 255.0, mod(depth, 256.0) / 255.0, float(m) / 255.0, 1.0);
  }`;
  // Then the lines where one part stands well in front of another, in that part's dark, and the dark line round the whole figure.
  const LINES_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform highp sampler2D uColour, uPart, uPalette; uniform ivec2 uAt; out vec4 oColour;
  const ivec2 LAST = ivec2(${W - 1}, ${H - 1});
  float depth(vec4 v) { return (v.r * 65280.0 + v.g * 255.0) / 65535.0 * 64.0; }
  void main() {
    ivec2 c = ivec2(gl_FragCoord.xy) - uAt; vec4 here = texelFetch(uPart, c, 0);
    if (here.a > 0.5) {
      int m = int(here.b * 255.0 + 0.5); bool behind = false;
      for (int k = 0; k < 4; k++) {
        ivec2 to = c + (k == 0 ? ivec2(1, 0) : k == 1 ? ivec2(-1, 0) : k == 2 ? ivec2(0, 1) : ivec2(0, -1));
        vec4 next = texelFetch(uPart, clamp(to, ivec2(0), LAST), 0);
        if (next.a > 0.5 && depth(next) - depth(here) > 0.9) behind = true;
      }
      oColour = behind && m != ${M.iris} ? vec4(texelFetch(uPalette, ivec2(0, m), 0).rgb, 1.0) : texelFetch(uColour, c, 0);
      return;
    }
    oColour = vec4(0.0);
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
      ivec2 to = c + ivec2(x, y);
      if (abs(x) + abs(y) <= 2 && to == clamp(to, ivec2(0), LAST) && texelFetch(uPart, to, 0).a > 0.5) oColour = vec4(27.0, 20.0, 32.0, 255.0) / 255.0;
    }
  }`;

  // ?look=soft: no lines, and see-through at the edge as much as there is of the figure round it.
  const SOFT_EDGE_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform highp sampler2D uColour, uPart, uPalette; uniform ivec2 uAt; out vec4 oColour;
  vec4 at(ivec2 c) { return c == clamp(c, ivec2(0), ivec2(${W - 1}, ${H - 1})) ? texelFetch(uColour, c, 0) : vec4(0.0); }
  void main() {
    ivec2 c = ivec2(gl_FragCoord.xy) - uAt; vec4 mine = at(c), sum = mine * 4.0;
    for (int k = 0; k < 4; k++) {
      ivec2 side = k == 0 ? ivec2(1, 0) : k == 1 ? ivec2(-1, 0) : k == 2 ? ivec2(0, 1) : ivec2(0, -1), corner = ivec2(k < 2 ? 1 : -1, k % 2 == 0 ? 1 : -1);
      sum += at(c + side) * 2.0 + at(c + corner);
    }
    float much = sum.a / 16.0;
    if (sum.a == 0.0) oColour = vec4(0.0);
    else if (mine.a < 0.5) oColour = vec4(sum.rgb / sum.a, 1.0) * smoothstep(0.1, 0.9, much);
    else oColour = vec4(mix(sum.rgb / sum.a, mine.rgb, 0.9), 1.0) * smoothstep(0.1, 0.75, much);
  }`;

  // ------------------------------------------------------------------ drawing and keeping the poses
  const ACROSS = 16, DOWN = 24; // poses kept at once: 384 of them, 23 MB
  // How much of a pose is drawn between two of the game's frames: about ms of the GPU's time, by how long the first few took. While a
  // round loads it's more, as a late frame isn't seen then.
  const SHARE = { ms: 5, loadingMs: 50, least: 0.2, most: 2, tries: 3 };
  const LOOK_WAIT_MS = 500; // the longest a new look waits for the one before it to be seen, as while a colour slider is moved
  const TILE = { big: 8, small: 4, crowded: 16 }; // the quickest on the four test phones, or near it (2026-12-26)
  const STRAINED = 0.1; // of the frames late lately: then only the poses that can't be done without are drawn
  const AHEAD = 3; // frames of an animation drawn before they're needed
  const PICTURES_MOST = 24;

  class LiveCharacter {
    constructor(gl) {
      this.gl = gl;
      this.state = "compiling";
      this.look = this.nextLook = null;
      this.soft = this.softKeys = null; // the pose between the sheets' that this frame shows, and all it asked for
      this.poses = new Map(); // key → where it's kept
      this.free = Array.from({ length: ACROSS * DOWN }, (_, i) => i);
      this.wanted = new Map(); // key → its pose, the soonest needed first
      this.later = [];
      this.job = null;
      this.shown = null; // what was last drawn of the character: stands in for a moment when a pose isn't ready
      this.pictures = new Map(); // for the menus, which draw on 2D canvases
      this.poseMs = null;
      this.pumpedAt = 0;
      this.pace = 16;
      this.late = 0;
      this.pictureAt = -99;
      this.clock = 0;
      this.stats = { drawn: 0, missed: 0, other: 0, asked: 0 };
      this.programs = [MODEL_FS, window.SATNE_SOFT ? SOFT_EDGE_FS : LINES_FS].map((source) => this.program(source));
      // Asking now whether they compiled would stop the page until they have, about a second on a OnePlus Nord N10.
      this.fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
      gl.flush();
    }

    program(source) {
      const gl = this.gl, program = gl.createProgram();
      for (const [type, text] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, source]]) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, text);
        gl.compileShader(shader);
        gl.attachShader(program, shader);
      }
      gl.linkProgram(program);
      return program;
    }

    // Once the programs are there: where their numbers go, and the pictures to draw in.
    start() {
      const gl = this.gl;
      for (const program of this.programs) {
        if (gl.getProgramParameter(program, gl.LINK_STATUS)) continue;
        this.state = "failed";
        console.error("Sátnemátki: the characters can't be drawn live here, so their sheets are used:", gl.getProgramInfoLog(program), gl.getAttachedShaders(program).map((s) => gl.getShaderInfoLog(s)).join(""));
        return;
      }
      [this.at, this.lineAt] = this.programs.map((program) => new Proxy({}, { get: (known, name) => (name in known ? known[name] : (known[name] = gl.getUniformLocation(program, name))) }));
      this.colour = this.picture2d(W, H);
      this.part = this.picture2d(W, H);
      this.palette = this.picture2d(3, NAMES.length);
      this.drawing = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.drawing);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.colour, 0);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, this.part, 0);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
      // An array of one page, as the game's own shader reads its pictures from arrays.
      const page = gl.createTexture();
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, page);
      gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.RGBA8, W * ACROSS, H * DOWN, 1);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, k, v);
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, null);
      this.page = { texture: page, w: W * ACROSS, h: H * DOWN };
      this.keeping = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.keeping);
      gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, page, 0, 0);
      const whole = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.activeTexture(gl.TEXTURE0);
      this.corners = gl.createVertexArray();
      this.state = whole ? "ready" : "failed";
      if (this.state === "ready" && this.look) this.paintPalette();
    }

    picture2d(w, h) {
      const gl = this.gl, texture = gl.createTexture();
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, w, h);
      for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST);
      gl.activeTexture(gl.TEXTURE0);
      return texture;
    }

    // Who's drawn: gender, outfit, length, and the three tones of the hair and of the eyes, as numbers. A look is first seen before the
    // next one is taken, or nothing would change until a colour slider is let go.
    setLook(gender, outfit, length, hair, eyes) {
      const key = [gender, outfit, length, ...hair, ...eyes].join();
      this.nextLook = this.look?.key === key ? null : { key, gender, outfit, length, hair, eyes };
      if (!this.look || this.seen || performance.now() - this.lookAt > LOOK_WAIT_MS) this.takeLook();
    }

    takeLook() {
      if (!this.nextLook) return;
      this.look = this.nextLook;
      this.nextLook = null;
      this.lookAt = performance.now();
      this.seen = false;
      // Everything kept is of someone else now, but what's on the screen stays until the new one is there.
      for (const at of this.poses.values()) if (at !== this.shown) this.free.push(at.slot);
      this.poses.clear();
      this.wanted.clear();
      this.later = [];
      this.job = null;
      if (this.pictures.size) this.oldPictures = this.pictures;
      this.pictures = new Map();
      if (this.state === "ready") this.paintPalette();
    }

    paintPalette() {
      const gl = this.gl, bytes = new Uint8Array(NAMES.length * 12);
      const tones = Object.fromEntries(NAMES.map((name) => [name, MATERIALS[name].split(" ").map((c) => parseInt(c, 16))]));
      tones.hair = this.look.hair;
      tones.strand = [this.look.hair[0], this.look.hair[0], this.look.hair[1]];
      tones.iris = this.look.eyes;
      NAMES.forEach((name, i) => tones[name].forEach((c, k) => bytes.set([c >> 16, (c >> 8) & 255, c & 255, 255], (i * 3 + k) * 4)));
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D, this.palette);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 3, NAMES.length, gl.RGBA, gl.UNSIGNED_BYTE, bytes);
      gl.activeTexture(gl.TEXTURE0);
    }

    // Whether poses can be asked for. The first one comes a few frames after that.
    get complete() { return this.state === "ready"; }

    // Puts a pose first among those to be drawn.
    want(key, spec) {
      this.wanted.delete(key);
      if (!this.poses.has(key) && this.job?.key !== key) this.wanted = new Map([[key, spec], ...this.wanted]);
    }

    // The nearest pose of the same movement that's there: the right way round at least.
    nearest(row, column) {
      const most = ROWS[row].length;
      for (let i = 1; i < most; i++) {
        const to = (column + most - i) % most, at = this.poses.get(KEYS[row][to]) ?? this.poses.get(STILL[row][to]);
        if (at) return at;
      }
      return null;
    }

    // The pose at a row and column of the sheets, for the game's own drawing.
    entry(row, column) {
      if (this.state !== "ready") return null;
      const key = KEYS[row]?.[column];
      if (key === undefined) return null;
      this.stats.asked++;
      // What's likely next, so that it's there in time. The walk and the run go round.
      if (this.lastRow !== row) {
        this.lastRow = row;
        for (const old of [...this.wanted.keys()]) this.wanted.delete(old); // what was coming next isn't any more
      }
      // With the cloth hanging straight first: that does for every sway until the sway itself is there, which may be over by then.
      const next = (keys) => {
        for (let i = AHEAD; i >= 0; i--) {
          const to = (column + i) % ROWS[row].length;
          this.want(keys[row][to], keys === STILL ? { ...ROWS[row][to], sway: 0 } : ROWS[row][to]);
        }
      };
      next(KEYS);
      next(STILL);
      let at = this.poses.get(key);
      if (!at) {
        this.stats.missed++;
        at = this.poses.get(STILL[row][column]);
        if (!at) {
          this.stats.other++;
          (this.stats.rows ??= {})[row] = (this.stats.rows[row] ?? 0) + 1;
          at = this.nearest(row, column) ?? this.shown;
        }
      }
      if (!at) return null;
      if (this.poses.has(key) && this.clock - this.pictureAt > 5) this.seen = true; // in a menu it's the menu's picture that's looked at
      at.used = this.clock;
      return (this.shown = at);
    }

    // For the next frame: a pose somewhere between the sheets', and the ones after it, the soonest first (each as softSpec's). Called before
    // pump, which draws the first in time for this frame where the GPU is quick.
    softly(specs) {
      if (this.state !== "ready" || this.poseMs === null) return false;
      const wanted = new Map();
      for (const spec of this.poseMs <= SHARE.ms ? specs : [...specs.slice(1), specs[0]]) wanted.set(keyOf(spec), spec);
      // Before anything else that's asked for, such as the menu's picture; the last frame's own that weren't drawn have had their time.
      for (const key of this.softKeys ?? []) this.wanted.delete(key);
      this.softKeys = [...wanted.keys()];
      let missing = [...wanted].filter(([key]) => !this.poses.has(key) && this.job?.key !== key);
      // Those that something much like them can stand in for can wait.
      if (missing.length > 1 && this.poseMs > SHARE.ms) {
        const near = new Map(missing.map(([key, spec]) => [key, this.nearestTo(spec)[1] < FINE_ENOUGH]));
        missing = [...missing.filter(([key]) => !near.get(key)), ...missing.filter(([key]) => near.get(key))];
      }
      this.wanted = new Map([...missing, ...this.wanted]);
      this.lastRow = null;
      this.soft = specs[0];
      return this.poses.size > 0;
    }

    get fine() { return FINE.find(({ ms }) => (this.poseMs ?? 0) <= ms); }

    nearestTo(spec) {
      const place = placeOf(spec);
      let best = null, least = Infinity;
      for (const at of this.poses.values()) {
        const far = apart(at.place, place, least);
        if (far < least) { least = far; best = at; }
      }
      return [best, least];
    }

    softEntry() {
      if (this.state !== "ready" || !this.soft) return null;
      const right = this.poses.get(keyOf(this.soft)), at = right ?? this.nearestTo(this.soft)[0] ?? this.shown;
      this.stats.soft = (this.stats.soft ?? 0) + 1;
      if (!right) this.stats.softMissed = (this.stats.softMissed ?? 0) + 1;
      if (!at) return null;
      if (right && this.clock - this.pictureAt > 5) this.seen = true;
      at.used = this.clock;
      return (this.shown = at);
    }

    // Poses to draw when there's nothing more pressing: rows of the sheets, or lists of poses.
    prepare(rows) {
      this.takeLook();
      this.late = 0;
      this.poseMs = null; // timed again: a phone's GPU may have been dozing in the menu
      this.later = rows.flatMap((row) => (Array.isArray(row) ? row : ROWS[row]).map((spec) => [keyOf(spec), spec]));
    }

    // The same as a picture for a 2D canvas, or null until it's there. now: at once, waiting for the GPU.
    picture(row, column, now = false) {
      if (now) this.takeLook();
      this.pictureAt = this.clock;
      const key = KEYS[row][column];
      const had = this.pictures.get(key);
      if (had) return had;
      if (this.state !== "ready") return null;
      let at = this.poses.get(key);
      if (!at && now) {
        this.job = this.jobFor(key, ROWS[row][column]);
        this.work(Infinity);
        this.tidy();
        at = this.poses.get(key);
      }
      if (!at) {
        this.want(key, ROWS[row][column]);
        return this.oldPictures?.get(key) ?? this.lastPicture ?? null;
      }
      if (now) return this.keepPicture(key, this.read(at, null));
      if (!this.reading) {
        // Without waiting: the GPU copies it, and it's fetched some frames later.
        const gl = this.gl, buffer = gl.createBuffer();
        gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer);
        gl.bufferData(gl.PIXEL_PACK_BUFFER, W * H * 4, gl.STREAM_READ);
        this.read(at, 0);
        gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
        this.reading = { key, buffer, look: this.look, fence: gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0) };
        gl.flush();
      }
      return this.oldPictures?.get(key) ?? this.lastPicture ?? null;
    }

    read(at, into) {
      const gl = this.gl, bytes = into === null ? new Uint8Array(W * H * 4) : into;
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.keeping);
      gl.readPixels(at.ax, at.ay, W, H, gl.RGBA, gl.UNSIGNED_BYTE, bytes);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      return bytes;
    }

    keepPicture(key, bytes) {
      const canvas = Object.assign(document.createElement("canvas"), { width: W, height: H });
      canvas.getContext("2d", { willReadFrequently: true }).putImageData(new ImageData(new Uint8ClampedArray(bytes.buffer), W, H), 0, 0);
      if (this.pictures.size >= PICTURES_MOST) this.pictures.delete(this.pictures.keys().next().value);
      this.pictures.set(key, canvas);
      this.seen = true;
      return (this.lastPicture = canvas);
    }

    signalled(fence) { return this.gl.getSyncParameter(fence, this.gl.SYNC_STATUS) === this.gl.SIGNALED; }

    // Called once a frame, before the game draws: a slice of whatever poses are needed. loading: while a round is being set up.
    pump(loading = false) {
      const gl = this.gl;
      this.clock++;
      if (this.state === "failed") return;
      if (this.fence) {
        if (!this.signalled(this.fence)) return;
        gl.deleteSync(this.fence);
        this.fence = null;
        this.start();
        return;
      }
      if (!this.look) return;
      if (this.poseMs === null) {
        this.tryOut();
        return;
      }
      if (this.reading && this.signalled(this.reading.fence)) {
        const { key, buffer, look, fence } = this.reading, bytes = new Uint8Array(W * H * 4);
        gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer);
        gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, bytes);
        gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
        gl.deleteBuffer(buffer);
        gl.deleteSync(fence);
        this.reading = null;
        if (look === this.look) this.keepPicture(key, bytes);
      }
      // When the game's last frame came late, this turn is left to the game, but never two in a row.
      const now = performance.now(), gap = now - this.pumpedAt;
      this.pumpedAt = now;
      this.pace = Math.min(gap || 16, this.pace * 1.01); // the time between frames when all is well
      if (!loading) this.late = this.late * 0.98 + (gap > this.pace * 1.5 ? 0.02 : 0);
      this.rested = !loading && !this.rested && gap > this.pace * 1.5;
      if (this.rested) return;
      if (this.work(Math.min(SHARE.most, Math.max(SHARE.least, (loading ? SHARE.loadingMs : SHARE.ms) / this.poseMs)))) {
        this.tidy();
        gl.flush();
      }
    }

    // How long a pose takes here: a few are drawn, and waited for, once the shader has compiled and as a round loads.
    tryOut() {
      const gl = this.gl, job = this.jobFor(KEYS[0][0], ROWS[0][0]), pixel = new Uint8Array(4);
      const wait = () => { gl.bindFramebuffer(gl.FRAMEBUFFER, this.keeping); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel); };
      this.tiles(job, 0, job.tiles.length); // the first is slower
      this.keep(job);
      wait();
      let best = Infinity; // the quickest, as the rest of the game may be starting at the same time
      for (let i = 0; i < SHARE.tries; i++) {
        const from = performance.now();
        this.tiles(job, 0, job.tiles.length);
        this.keep(job);
        wait();
        best = Math.min(best, performance.now() - from);
      }
      this.poseMs = Math.max(0.5, best);
      this.tidy();
    }

    nextJob() {
      const strained = this.late > STRAINED;
      for (const [key, spec] of this.wanted) {
        if (strained && spec.sway && this.poses.has(keyOf({ ...spec, sway: 0 }))) continue;
        if (strained && spec === this.soft && this.nearestTo(spec)[1] < 2) continue;
        this.wanted.delete(key);
        if (!this.poses.has(key)) return this.jobFor(key, spec);
      }
      while (!strained && this.later.length) {
        const [key, spec] = this.later.shift();
        if (!this.poses.has(key)) return this.jobFor(key, spec);
      }
      return null;
    }

    // A pose cut into tiles, each with only the shapes that can be seen in it.
    jobFor(key, spec) {
      const model = modelOf(spec, this.look), PAD = 0.2;
      const boxes = model.shapes.map((shape) => {
        const long = shape.type === TUBE || shape.type === SHAWL, reach = (long ? Math.max(shape.r0, shape.r1) * shape.wide : Math.max(...shape.b)) + PAD;
        const ends = (long ? [shape.a, shape.b] : [shape.a]).map((p) => model.back(p, shape.head)).map(([x, y, z]) => [x, -SU * y + CU * z, CU * y + SU * z]);
        const least = (k) => Math.min(...ends.map((p) => p[k])) - reach, most = (k) => Math.max(...ends.map((p) => p[k])) + reach;
        return [least(0) + FW / 2, GROUND - most(1), most(0) + FW / 2, GROUND - least(1), least(2), most(2)];
      });
      const tiles = [];
      const cut = (x, y, size) => {
        const seen = [];
        let near = -99, far = 99;
        boxes.forEach((box, i) => {
          if (box[0] >= x + size || box[2] <= x || box[1] >= y + size || box[3] <= y) return;
          seen.push(i);
          near = Math.max(near, box[5]);
          far = Math.min(far, box[4]);
        });
        if (!seen.length) return;
        if (seen.length > (size > TILE.small ? TILE.crowded : MOST) && size > 1) {
          const half = size / 2;
          for (const [dx, dy] of [[0, 0], [half, 0], [0, half], [half, half]]) cut(x + dx, y + dy, half);
          return;
        }
        tiles.push({ x, y, size, seen: seen.slice(0, MOST), near, far, cost: size * size * (seen.length + 2) });
      };
      for (let y = 0; y < FH; y += TILE.big) for (let x = 0; x < FW; x += TILE.big) cut(x, y, TILE.big);
      return { key, spec, model, tiles, next: 0, cost: tiles.reduce((sum, tile) => sum + tile.cost, 0) };
    }

    // Draws about this many poses' worth. True if it drew anything.
    work(share) {
      let drew = false;
      while (share > 0) {
        this.job ??= this.nextJob();
        if (!this.job) break;
        const job = this.job;
        drew = true;
        const from = job.next;
        let cost = 0;
        while (job.next < job.tiles.length && cost < share * job.cost) cost += job.tiles[job.next++].cost;
        this.tiles(job, from, job.next);
        share -= Math.max(cost / Math.max(job.cost, 1), 0.05);
        if (job.next >= job.tiles.length) {
          this.keep(job);
          this.job = null;
        }
      }
      return drew;
    }

    tiles(job, from, to) {
      const gl = this.gl, at = this.at, { model } = job;
      gl.bindVertexArray(this.corners);
      gl.disable(gl.BLEND);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.drawing);
      gl.viewport(0, 0, W, H);
      if (from === 0) {
        gl.disable(gl.SCISSOR_TEST);
        gl.clearBufferfv(gl.COLOR, 0, [0, 0, 0, 0]);
        gl.clearBufferfv(gl.COLOR, 1, [0, 0, 0, 0]);
      }
      gl.useProgram(this.programs[0]);
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D, this.palette);
      gl.uniform1i(at.uPalette, 3);
      gl.uniformMatrix3fv(at.uBody, false, model.body.m);
      gl.uniformMatrix3fv(at.uHead, false, model.head.m);
      gl.uniform3fv(at.uBodyAt, model.body.o);
      gl.uniform3fv(at.uHeadAt, model.head.o);
      gl.uniform3fv(at.uCentre, model.centre);
      gl.uniform1f(at.uBelt, model.belt);
      gl.uniform1f(at.uCollar, model.collar);
      gl.uniform1i(at.uBlink, model.blink ? 1 : 0);
      gl.uniform1i(at.uGirl, model.girl ? 1 : 0);
      gl.uniform1i(at.uLeather, model.leather ? 1 : 0);
      gl.uniform1i(at.uSeated, model.seated ? 1 : 0);
      gl.enable(gl.SCISSOR_TEST);
      this.numbers ??= [new Float32Array(MOST * 4), new Float32Array(MOST * 4), new Float32Array(MOST * 4), new Int32Array(MOST * 4)];
      const [A, B, C, T] = this.numbers;
      for (let i = from; i < to; i++) {
        const tile = job.tiles[i], n = tile.seen.length * 4;
        tile.seen.forEach((which, k) => {
          const shape = model.shapes[which], o = k * 4;
          A[o] = shape.a[0]; A[o + 1] = shape.a[1]; A[o + 2] = shape.a[2]; A[o + 3] = shape.r0;
          B[o] = shape.b[0]; B[o + 1] = shape.b[1]; B[o + 2] = shape.b[2]; B[o + 3] = shape.r1;
          C[o] = shape.wide; C[o + 1] = shape.floor; C[o + 2] = shape.value;
          T[o] = shape.type; T[o + 1] = shape.paint; T[o + 2] = shape.head;
        });
        gl.uniform4fv(at.uA, A, 0, n);
        gl.uniform4fv(at.uB, B, 0, n);
        gl.uniform4fv(at.uC, C, 0, n);
        gl.uniform4iv(at.uT, T, 0, n);
        gl.uniform1i(at.uCount, tile.seen.length);
        gl.uniform2f(at.uRange, tile.near, tile.far);
        gl.scissor(tile.x * DETAIL, tile.y * DETAIL, tile.size * DETAIL, tile.size * DETAIL);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
      gl.disable(gl.SCISSOR_TEST);
    }

    // The lines, into the page of poses that are kept. The one unused for longest makes room.
    keep(job) {
      const gl = this.gl;
      if (!this.free.length) {
        let oldest = null;
        for (const [key, at] of this.poses) if (at !== this.shown && (!oldest || at.used < oldest[1].used)) oldest = [key, at];
        this.poses.delete(oldest[0]);
        this.free.push(oldest[1].slot);
      }
      const slot = this.poses.get(job.key)?.slot ?? this.free.pop(), x = (slot % ACROSS) * W, y = Math.floor(slot / ACROSS) * H;
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.keeping);
      gl.viewport(x, y, W, H);
      gl.enable(gl.SCISSOR_TEST); // or a phone's GPU fetches and stores the whole page
      gl.scissor(x, y, W, H);
      gl.useProgram(this.programs[1]);
      [this.colour, this.part, this.palette].forEach((texture, i) => {
        gl.activeTexture(gl.TEXTURE3 + i);
        gl.bindTexture(gl.TEXTURE_2D, texture);
      });
      gl.uniform1i(this.lineAt.uColour, 3);
      gl.uniform1i(this.lineAt.uPart, 4);
      gl.uniform1i(this.lineAt.uPalette, 5);
      gl.uniform2i(this.lineAt.uAt, x, y);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.disable(gl.SCISSOR_TEST);
      this.stats.drawn++;
      const at = { tex: this.page, layer: 0, ax: x, ay: y, slot, spec: job.spec, place: placeOf(job.spec), used: this.clock };
      this.poses.set(job.key, at);
      // The first of a new look takes over from the old one at once.
      const shown = this.shown;
      if (shown?.slot === slot) this.shown = at; // the same pose drawn again, as by tryOut
      else if (!shown || ![...this.poses.values()].includes(shown)) {
        if (shown) this.free.push(shown.slot);
        this.shown = at;
      }
    }

    // As the game's own drawing expects things.
    tidy() {
      const gl = this.gl;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.bindVertexArray(null);
      gl.useProgram(null);
      gl.activeTexture(gl.TEXTURE0);
    }
  }

  // What the game asks for in place of a sheet: as wide and high as one, so that the game finds its frames in the same places. The GPU's
  // drawing (entryFor in src/gl/gl2d.js) takes the pose from it. Null where the characters can't be drawn live.
  const ROWS_ACROSS = 2, ROW_WIDTH = 8; // as SHEET_ROWS_ACROSS and SHEET_ROW_WIDTH in src/game.js
  window.makeLiveSheet = function makeLiveSheet(ctx) {
    if (!ctx.gpu || new URLSearchParams(location.search).get("live") === "0") return null;
    try {
      const live = new LiveCharacter(ctx.gl), width = W * ROW_WIDTH * ROWS_ACROSS, height = H * Math.ceil(ROWS.length / ROWS_ACROSS);
      return {
        live, width, height, softSpec, seatSpec,
        // The same for the pose given to softly, wherever on a sheet it's asked for.
        soft: {
          live, width, height,
          get complete() { return live.complete; },
          entry(sx, sy) {
            const at = live.softEntry();
            return at && { tex: at.tex, layer: at.layer, ax: at.ax, ay: at.ay, sx, sy, w: W, h: H };
          },
        },
        get complete() { return live.complete; },
        entry(sx, sy) {
          const across = Math.round(sx / W);
          const at = live.entry(Math.round(sy / H) * ROWS_ACROSS + Math.floor(across / ROW_WIDTH), across % ROW_WIDTH);
          return at && { tex: at.tex, layer: at.layer, ax: at.ax, ay: at.ay, sx, sy, w: W, h: H };
        },
      };
    } catch (error) {
      console.error("Sátnemátki: the characters can't be drawn live here, so their sheets are used:", error);
      return null;
    }
  };
  window.SatneLive = { LiveCharacter, ROWS, KEYS, softSpec, keyOf, apart: (a, b) => apart(placeOf(a), placeOf(b)), FINE };
})();
