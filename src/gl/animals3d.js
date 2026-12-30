"use strict";
// The forest's animals as real 3D models, drawn anew by the GPU in every frame. The fox was the first, on 2026-12-29.
//
// The models are art/animals/<name>.model, made by tools/make_meshes.py from the same shapes as the sheets, and they're lit in the same flat
// bands with the same dark line round them. Legs, head, tail and wings move by themselves, so an animal can face any way and be anywhere
// between two poses. Each is drawn into a small picture of its own before the world is, and the game then draws that as it would one from a
// sheet: what's in front of it covers it, and the light falls on it, as before. Its shadow in the sun is its own shape too, laid on the ground.
//
// The sheets are still what's used in the menus and on the cards, while the models load, where they can't be drawn, and with ?3d=0 on the address.
(function () {
  const MESHES = new Set(["rieban", "boazu", "goddi", "ealga", "guovza", "savza", "gussa", "spiidni", "gahttu", "sahpan", "madjit", "njoammil", "oarri", "cuoppu", "rievssat", "goahppil", "garanas", "garja", "njukca", "cuonja",
    "goaskin", "jievjaskuolfi", "beahceloddi", "beaiveloddi", "gumpe", "geatki", "albbas", "neahti", "buoidda", "ceavrris", "buovnnjat", "goddesahpan",
    ...["lapinkoira", "lapinporokoira", "pystykorva", "pohjanpystykorva", "hirvikoira", "karhukoira", "husky", "labradori"].map((breed) => `beana-${breed}`)]);
  const DETAIL = 4, SHADE_DETAIL = 2; // as the sheets; a shadow needs less
  const LARGEST = 512; // the most pixels across or down that one takes
  const PAGE_W = 1024, PAGE_ROWS = [512, 1024, 2048, 4096]; // where a frame's animals are side by side: as many rows as they've needed
  const BLEND_MS = 170, SLEEP_BLEND_MS = 620, WAKE_BLEND_MS = 240, QUICK_BLEND_MS = 90; // from one way of moving to another
  const TURN_MS = 300, UNFOLD_MS = 130, HEAD_MS = 420; // a quarter of a turn, for one that the game doesn't turn itself; wings; a head going down
  const SWISH = { everyMs: 5780, ms: 1360, beats: 2 }, BLINK = { everyMs: 4300, ms: 130 }, BREATH = { ms: 2900, high: 0.09 };
  const STAND = 1, BLINKING = 2, ASLEEP = 4, HOPPING = 8, IN_AIR = 16; // when a point of a model shows, as in tools/make_meshes.py

  const MODEL_VS = `#version 300 es
  precision highp float; precision highp int;
  layout(location=0) in vec3 aAt; layout(location=1) in uvec2 aPart; layout(location=2) in vec4 aNormal; layout(location=3) in vec4 aColour; layout(location=4) in vec2 aMore;
  uniform mat4 uParts[3]; uniform mat4 uWhole; uniform vec2 uFeet[4]; uniform vec3 uTurn; // the way it faces, as sine and cosine; and its size
  uniform float uSwing, uFold, uTwist, uSpread; uniform vec3 uWing; uniform vec4 uAway; uniform uint uShows;
  uniform vec2 uSun; uniform bool uShadow; uniform vec4 uRoom; // left, up, across and down, in the world's pixels
  out vec3 vNormal; out vec3 vColour; out float vUp;
  void main() {
    vec4 p = vec4(aAt / 256.0, 1.0);
    vec3 n = aNormal.xyz, weights = vec3(aNormal.w, aMore);
    float side = p.x < 0.0 ? -1.0 : 1.0;
    if (aPart.x >= 3u && aPart.x <= 6u) {
      vec2 foot = uFeet[aPart.x - 3u];
      p.yz += vec2(weights.x * foot.x + weights.y * foot.y, weights.z * foot.y);
    } else if (aPart.x == 7u) { // an open wing: its elbow, wrist and tip up or down, and what's between them along with them
      p.z += dot(weights, uWing);
      float slope = weights.z > 0.0 ? (uWing.z - uWing.y) / (uAway.w - uAway.z) : weights.y > 0.0 ? (uWing.y - uWing.x) / (uAway.z - uAway.y) : uWing.x / (uAway.y - uAway.x);
      n.x -= slope * side * n.z;
      p.x = side * (uAway.x + (abs(p.x) - uAway.x) * uSpread);
      p = uParts[0] * p;
    } else if (aPart.x == 8u) { // a butterfly's
      float c = cos(uFold), s = sin(uFold), x = abs(p.x), z = p.z - 0.6;
      p.x = side * (x * c - z * s);
      p.z = x * s + z * c + 0.6;
      n = vec3(side * (n.x * side * c - n.z * s), n.y, n.x * side * s + n.z * c);
      p = uParts[0] * p;
    } else if (aPart.x == 9u) { // an owl's head turns on its shoulders
      float a = uTwist * weights.x, c = cos(a), s = sin(a);
      p.xy = vec2(p.x * c + p.y * s, p.y * c - p.x * s);
      n.xy = vec2(n.x * c + n.y * s, n.y * c - n.x * s);
      p = uParts[0] * p;
    } else {
      if (aPart.x == 2u) p.x += weights.x * uSwing;
      p = uParts[aPart.x] * p;
      n = mat3(uParts[aPart.x]) * n;
    }
    p = uWhole * p;
    n = mat3(uWhole) * n;
    p.xyz *= uTurn.z;
    vUp = p.z;
    p.xy = vec2(p.x * uTurn.y + p.y * uTurn.x, p.y * uTurn.y - p.x * uTurn.x);
    vNormal = vec3(n.x * uTurn.y + n.y * uTurn.x, n.y * uTurn.y - n.x * uTurn.x, n.z);
    vColour = aColour.rgb;
    // The world's angle: x - y across, half of x + y down, less how high it is. In a shadow the height goes the way the light throws it.
    vec2 at = vec2(p.x - p.y, (p.x + p.y) * 0.5) + (uShadow ? uSun * max(p.z, 0.0) : vec2(0.0, -p.z));
    at = (at + uRoom.xy) / uRoom.zw * 2.0 - 1.0;
    gl_Position = (aPart.y & uShows) == 0u ? vec4(2.0, 2.0, 2.0, 1.0) : vec4(at, -(p.x + p.y + p.z) / 300.0, 1.0);
  }`;
  const MODEL_FS = `#version 300 es
  precision highp float;
  in vec3 vNormal; in vec3 vColour; in float vUp;
  uniform bool uShadow, uFloor;
  out vec4 oColour;
  void main() {
    if (uFloor && vUp < 0.0) discard; // lying down, its legs are under it
    if (uShadow) { oColour = vec4(0.0, 0.0, 0.0, 1.0); return; }
    float lit = dot(normalize(vNormal), normalize(vec3(-0.35, 0.45, 0.82))); // LIGHT and BANDS in tools/make_animals.py
    oColour = vec4(min(vColour * (lit > 0.82 ? 1.14 : lit > 0.45 ? 1.0 : lit > 0.05 ? 0.84 : 0.68), 1.0), 1.0);
  }`;
  // ?look=soft: light that goes smoothly round the body, with a paler rim against the sky, and no line.
  const SOFT_FS = `#version 300 es
  precision highp float;
  in vec3 vNormal; in vec3 vColour; in float vUp;
  uniform bool uShadow, uFloor;
  out vec4 oColour;
  void main() {
    if (uFloor && vUp < 0.0) discard;
    if (uShadow) { oColour = vec4(0.0, 0.0, 0.0, 1.0); return; }
    vec3 n = normalize(vNormal);
    float lit = dot(n, normalize(vec3(-0.35, 0.45, 0.82)));
    float sun = smoothstep(-0.35, 1.0, lit), rim = pow(1.0 - max(dot(n, normalize(vec3(1.0))), 0.0), 3.0);
    vec3 c = vColour * mix(vec3(0.6, 0.62, 0.72), vec3(1.2, 1.17, 1.1), sun) * (0.94 + 0.06 * n.z);
    oColour = vec4(min(c + rim * 0.07, 1.0), 1.0);
  }`;
  const SOFT_EDGE_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform highp sampler2D uColour;
  out vec4 oColour;
  void main() { oColour = texelFetch(uColour, ivec2(gl_FragCoord.xy), 0); }`; // its edges are see-through already: see Samples
  const LINES_VS = `#version 300 es
  void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }`;
  const LINES_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform highp sampler2D uColour; uniform ivec2 uFirst, uLast;
  out vec4 oColour;
  void main() {
    ivec2 c = ivec2(gl_FragCoord.xy);
    oColour = texelFetch(uColour, c, 0);
    if (oColour.a > 0.5) return;
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
      ivec2 to = c + ivec2(x, y);
      if (abs(x) + abs(y) <= 2 && to == clamp(to, uFirst, uLast) && texelFetch(uColour, to, 0).a > 0.5) oColour = vec4(20.0, 16.0, 18.0, 255.0) / 255.0;
    }
  }`;

  // ------------------------------------------------------------------ the poses, as in tools/make_animals.py, for any moment between them
  // A pose is numbers, so that one can go over into another: each foot forward and up (8), then these.
  const LIFT = 8, TILT = 9, NOD = 10, HEAD_YAW = 11, HEAD_DROP = 12, TAIL_UP = 13, TAIL_YAW = 14, SWING = 15, DROP = 16,
    HEAD_ON = 17, LEAN = 18, ELBOW = 19, WRIST = 20, TIP = 21, FOLD = 22, TWIST = 23, NUMBERS = 24;
  const wrap = (t) => t - Math.floor(t);
  const ease = (t) => t * t * (3 - 2 * t);

  function footIn(pace, along, i) { // paces()
    let t = wrap(along - pace.order[i]);
    if (t < pace.down) return [pace.reach * (1 - (2 * t) / pace.down), 0];
    t = (t - pace.down) / (1 - pace.down);
    return [-pace.reach * Math.cos(Math.PI * t), pace.high * Math.sin(Math.PI * t) ** 0.8];
  }
  function swung(t, begin, end, start, land, high) {
    t = Math.min(1, Math.max(0, (t - begin) / (end - begin)));
    return [start + ((land - start) * (1 - Math.cos(Math.PI * t))) / 2, high * Math.sin(Math.PI * t)];
  }
  function setFeet(p, feet) { feet.forEach(([on, up], i) => { p[i * 2] = on; p[i * 2 + 1] = up; }); }

  // A wingbeat, from WING_BEAT in tools/make_animals.py: how far the tip is above the shoulder, how much of that the elbow has, and how much
  // it's bent up. Down straight, and up bent.
  const BEAT = [[0.72, 0.62, 0], [0.5, 0.52, 0], [0.12, 0.42, 0], [-0.3, 0.43, 0], [-0.58, 0.45, 0], [-0.42, 0.25, 0.07], [-0.12, 0.05, 0.14], [0.38, 0.4, 0.08]].map(([tip, part, bent]) => {
    const elbow = tip * part + bent;
    return [elbow, elbow + (tip - elbow) * 0.46, tip];
  });

  // What the game says it's doing: { way: "stand" | "walk" | "run" | "sleep" | "hop" | "air" | "flutter", and how far through it is }.
  function poseFor(about, doing, now) {
    const p = new Float32Array(NUMBERS), { walk, run, kind } = about;
    const much = about.root ? Math.min(1, about.root[2] / about.high) : 0;
    const all = kind === "bird" ? [0, 1] : [0, 1, 2, 3];
    const behind = () => { p[SWING] = about.swing * 0.5 * Math.max(-1, Math.min(1, (p[6] - p[4]) / 3)); };
    p[TWIST] = doing.twist ?? 0;
    if (doing.way === "sleep") {
      p[DROP] = about.drop; p[HEAD_YAW] = about.turn; p[HEAD_DROP] = about.head_down; p[TAIL_YAW] = about.tail_turn;
      p[LIFT] = BREATH.high * Math.sin((now / BREATH.ms) * Math.PI);
      return p;
    }
    if (doing.way === "flutter") {
      const open = 0.5 - 0.5 * Math.cos((now / 348) * 2 * Math.PI);
      p[FOLD] = ((14 + 66 * open) * Math.PI) / 180;
      p[LIFT] = 0.7 * open;
      return p;
    }
    if (doing.way === "air") {
      const at = wrap(now / (doing.big ? 424 : 248)) * 8, one = BEAT[Math.floor(at)], next = BEAT[(Math.floor(at) + 1) % 8];
      for (let i = 0; i < 3; i++) p[ELBOW + i] = (one[i] + (next[i] - one[i]) * (at % 1)) * about.wings.span;
      p[LIFT] = -0.035 * p[TIP]; // the body goes up as the wings go down
      return p;
    }
    if (doing.way === "hop") { // njoammil(), oarri(), cuoppu() and hopping()
      const nose = -Math.cos(Math.PI * doing.along);
      if (kind === "squirrel") {
        p[TILT] = 50 + nose * 12; p[NOD] = -46; p[TAIL_UP] = -46 + nose * 14;
      } else if (kind === "hare") {
        const stretch = Math.sin(2 * Math.PI * doing.along), up = 0.6 * Math.abs(stretch), back = (stretch > 0 ? 2.9 : 1.6) * stretch;
        setFeet(p, [[1.7 * stretch, 0], [1.7 * stretch, 0], [-1.5 * back, up], [-1.5 * back, up]]);
        p[LEAN] = nose * 9;
      } else if (kind === "frog") {
        const back = -6.4 * Math.max(0, Math.sin(Math.PI * Math.min(1, doing.along * 1.25)));
        setFeet(p, [[0, 0], [0, 0], [back, 0], [back, 0]]);
        p[LEAN] = nose * 13;
      }
      return p;
    }
    if (doing.way === "run" && run) {
      const turn = 2 * Math.PI * doing.along;
      setFeet(p, all.map((i) => footIn(run, doing.along, i)));
      if (run.order[0] === run.order[3]) { // a trot: level, bouncing with each pair of legs
        p[LIFT] = much * (0.4 + 0.45 * Math.cos(2 * turn - 2 * Math.PI * 0.86));
        p[NOD] = 1.5 * Math.sin(2 * turn);
        return p;
      }
      p[LIFT] = much * (0.5 + 0.8 * Math.cos(turn - 2 * Math.PI * 0.94));
      p[TILT] = 4.2 * Math.sin(turn - 2 * Math.PI * 0.2);
      p[NOD] = -5.5 * Math.sin(turn - 2 * Math.PI * 0.2) + 5;
      p[TAIL_UP] = 38;
      return p;
    }
    if (doing.way === "walk" && kind === "bird") {
      setFeet(p, all.map((i) => footIn(walk, doing.along, i)));
      p[HEAD_ON] = 0.7 * Math.sin(4 * Math.PI * doing.along); // held back and then thrust forward, twice in a round
      return p;
    }
    if (doing.way === "walk") {
      const whole = all.map((i) => footIn(walk, doing.at, i)), [first, last] = about.steps;
      if (doing.starts !== undefined) { // soft_feet(): the first step
        const t = doing.starts, gone = -first * t;
        setFeet(p, [swung(t, 0.1, 1, 0, whole[0][0], walk.high * 0.5), [gone, whole[1][1] * Math.max(0, t * 3 - 2)], [gone, 0], swung(t, 0, 1, 0, whole[3][0], walk.high)]);
        p[LIFT] = 0.16 * much * Math.cos(4 * Math.PI * doing.at) * t;
      } else if (doing.stops !== undefined) { // and the last ones
        const t = doing.stops, high = walk.high * 0.8, left = (at) => last * (1 - at);
        const steps = (foot, begin, end) => (t >= end ? [left(t), 0] : t <= begin ? [whole[foot][0] - last * t, 0] : swung(t, begin, end, whole[foot][0] - last * begin, left(end), high));
        setFeet(p, [steps(0, 0.5, 0.95), t < 0.4 ? swung(t, 0, 0.4, whole[1][0], left(0.4), high) : [left(t), 0], steps(2, 0.2, 0.7), [left(t), 0]]);
        p[LIFT] = 0.16 * much * Math.cos(4 * Math.PI * doing.at) * (1 - t);
      } else {
        const turn = 2 * Math.PI * doing.along;
        setFeet(p, all.map((i) => footIn(walk, doing.along, i)));
        p[LIFT] = 0.16 * much * Math.cos(2 * turn);
        p[NOD] = 2.6 * Math.sin(2 * turn);
      }
      behind();
      return p;
    }
    p[LIFT] = BREATH.high * Math.sin((now / BREATH.ms) * 2 * Math.PI);
    if (doing.turning && walk) { // two feet at a time are lifted and put down in their new places
      const t = wrap(doing.spun * 1.5) * 2, high = walk.high * 0.6 * Math.sin(Math.PI * (t % 1));
      for (const foot of kind === "bird" ? [Math.floor(t)] : t < 1 ? [0, 3] : [1, 2]) p[foot * 2 + 1] = high;
    }
    if (kind === "bird") {
      if (doing.pecks) { [p[HEAD_ON], p[HEAD_DROP]] = about.peck; }
      return p;
    }
    if (about.graze) p[NOD] = about.graze * ease(doing.down ?? 0) + (doing.down === 1 ? 2.2 * Math.sin(now / 190) * Math.max(0, Math.sin(now / 900)) : 0);
    const t = (now + 1700) % SWISH.everyMs / SWISH.ms;
    if (doing.wags) p[SWING] = about.swing * Math.sin((now / 180) * 2 * Math.PI); // so glad to see you
    else if (t < 1) p[SWING] = about.swing * Math.sin(t * SWISH.beats * 2 * Math.PI) * Math.sin(t * Math.PI) ** 0.5;
    return p;
  }

  // ------------------------------------------------------------------ where the parts go: matrices by columns, as the GPU takes them
  const mul = (a, b) => { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
  const move = (x, y, z) => new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]);
  // The same for where an animal's parts go, in matrices used again and again: a pose takes some twenty, at once done with, and the pool has more.
  const pool = Array.from({ length: 64 }, () => new Float32Array(16));
  let taken = 0;
  const kept = () => pool[taken = (taken + 1) % pool.length];
  const times = (a, b) => {
    const o = kept().fill(0);
    for (let c = 0; c < 16; c += 4) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c + r] += a[k * 4 + r] * b[c + k]; // as mul(), rounded alike
    return o;
  };
  const moved = (x, y, z) => { const o = kept().fill(0); o[0] = o[5] = o[10] = o[15] = 1; o[12] = x; o[13] = y; o[14] = z; return o; };
  // Turned round a point: nodded, up and down; yawed, to the sides.
  const about = (at, turn) => times(times(moved(at[0], at[1], at[2]), turn), moved(-at[0], -at[1], -at[2]));
  const nodded = (at, degrees) => { const a = (degrees * Math.PI) / 180, o = moved(0, 0, 0); o[5] = o[10] = Math.cos(a); o[6] = Math.sin(a); o[9] = -o[6]; return about(at, o); };
  const yawed = (at, degrees) => { const a = (degrees * Math.PI) / 180, o = moved(0, 0, 0); o[0] = o[5] = Math.cos(a); o[1] = Math.sin(a); o[4] = -o[1]; return about(at, o); };
  const NOWHERE = [0, 0, 0], SQUIRREL_MIDDLE = [0, -0.8, 2.6], HOP_MIDDLE = [0, 0, 4], middle = [0, 0, 0];
  function partsFor(mesh, p) {
    const { neck = NOWHERE, root = NOWHERE } = mesh, squirrel = mesh.kind === "squirrel", up = moved(0, 0, p[LIFT]);
    middle[2] = root[2];
    const body = times(up, nodded(squirrel ? SQUIRREL_MIDDLE : middle, -p[TILT]));
    const head = times(times(times(body, moved(0, p[HEAD_ON], -p[HEAD_DROP])), nodded(neck, -p[NOD])), yawed(neck, p[HEAD_YAW]));
    const tail = times(times(squirrel ? up : body, nodded(root, -p[TAIL_UP])), yawed(root, p[TAIL_YAW])); // a squirrel's streams out behind by itself
    return [body, head, tail];
  }
  const wholeFor = (p) => (p[LEAN] ? times(moved(0, 0, -p[DROP]), nodded(HOP_MIDDLE, -p[LEAN])) : moved(0, 0, -p[DROP]));

  // The room one takes in the world's pixels, left, up, across and down of where it stands, with some to spare for its poses; and its shadow's.
  function roomFor(mesh, air) {
    const [side, up, down] = air ? mesh.airroom : mesh.room, wide = Math.ceil(side * (air ? 1.05 : 1.15)) + 3, over = Math.ceil(up + side * (air ? 0.05 : 0.25)) + 3;
    return [wide, over, wide * 2, over + Math.ceil(down + side * (air ? 0.05 : 0.2)) + 3];
  }
  function shadeRoomFor(mesh, air, [across, down]) {
    const [side, , , top] = air ? mesh.airroom : mesh.room, wide = side * 1.15 + 3, high = top * 1.1 + 2;
    const left = Math.ceil(wide - Math.min(0, across * high)), over = Math.ceil(wide / 2 + 2 - Math.min(0, down * high));
    return [left, over, left + Math.ceil(wide + Math.max(0, across * high)), over + Math.ceil(wide / 2 + 2 + Math.max(0, down * high))];
  }

  // A model's file, unpacked: see tools/model_file.py. The points as the GPU takes them, so many bytes each: where it is, and then its other
  // columns in turn; and any columns after those as they are.
  function opened(file, bytes, columns) {
    const long = new DataView(file).getUint32(0, true), mesh = JSON.parse(new TextDecoder().decode(new Uint8Array(file, 4, long)));
    const from = new Uint8Array(file, 4 + long), n = mesh.points, t = mesh.corners / 3, end = from.length - t * 6;
    const points = new Uint8Array(n * bytes), at = new Int16Array(points.buffer), triangles = new Uint16Array(t * 3), wide = bytes / 2;
    for (let axis = 0, start = 0; axis < 3; axis++, start += n * 2) {
      for (let i = 0, v = 0, to = axis; i < n; i++, to += wide) at[to] = v = v + from[start + i] + from[start + n + i] * 256;
    }
    for (let j = 0; j < columns; j++) for (let i = 0, start = (6 + j) * n, to = 6 + j; i < n; i++, to += bytes) points[to] = from[start + i];
    for (let i = 0, v = 0; i < t; i++) {
      const k = end + i;
      triangles[i * 3] = v = (v + from[k] + from[k + t] * 256) & 65535;
      triangles[i * 3 + 1] = v + from[k + t * 2] + from[k + t * 3] * 256;
      triangles[i * 3 + 2] = v + from[k + t * 4] + from[k + t * 5] * 256;
    }
    return { mesh, points, triangles, more: from.subarray((6 + columns) * n, end) };
  }

  // A model's triangles with the points near each other taken as one: enough for a shadow, and for the animal itself on a small screen.
  // turnedAlike: only those that face the same way, so that an ear keeps both its sides.
  function coarser({ points: count }, points, triangles, step, turnedAlike) {
    const at = new Int16Array(points.buffer), way = new Int8Array(points.buffer);
    const first = new Map(), as = new Uint16Array(count), cell = (value) => Math.floor(value / 256 / step) + 256;
    for (let i = 0, p = 0; i < count; i++, p += 20) {
      const shade = (points[p + 12] + points[p + 13] + points[p + 14]) >> 7; // light and dark apart: the glint in an eye
      const ways = turnedAlike ? (way[p + 8] > 0) + 2 * (way[p + 9] > 0) + 4 * (way[p + 10] > 0) + 8 * shade : 0;
      // One number of all that has to be alike, which still fits a double exactly: 30 bits, and 22.
      const key = ((cell(at[i * 10]) * 1024 + cell(at[i * 10 + 1])) * 1024 + cell(at[i * 10 + 2])) * 4194304 + (points[p + 6] * 256 + points[p + 7]) * 64 + ways;
      const known = first.get(key);
      if (known === undefined) first.set(key, i);
      as[i] = known ?? i;
    }
    const kept = [];
    for (let i = 0; i < triangles.length; i += 3) {
      const a = as[triangles[i]], b = as[triangles[i + 1]], c = as[triangles[i + 2]];
      if (a !== b && b !== c && a !== c) kept.push(a, b, c);
    }
    return kept;
  }

  // ?look=soft: the models are drawn with several samples to a pixel, so that their edges are smooth, and then brought together in a plain
  // picture. room() gives what to draw into, and gather() brings the first w by h pixels together. to: a texture, or an array, whose first
  // layer it is.
  const SAMPLES = window.SATNE_SOFT ? 4 : 0;
  class Samples {
    constructor(gl) { Object.assign(this, { gl, into: gl.createFramebuffer(), from: null, colour: null }); }
    room(from, to, w, h, array = false, samples = SAMPLES) {
      const gl = this.gl;
      this.away();
      this.from = from;
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.into);
      if (array) gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, to, 0, 0);
      else gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, to, 0);
      gl.bindFramebuffer(gl.FRAMEBUFFER, from);
      [this.colour, this.depth] = [[gl.RGBA8, gl.COLOR_ATTACHMENT0], [gl.DEPTH_COMPONENT16, gl.DEPTH_ATTACHMENT]].map(([kind, at]) => {
        const buffer = gl.createRenderbuffer();
        gl.bindRenderbuffer(gl.RENDERBUFFER, buffer);
        gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, kind, w, h);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, at, gl.RENDERBUFFER, buffer);
        return buffer;
      });
      gl.bindRenderbuffer(gl.RENDERBUFFER, null);
    }
    gather(w, h) {
      const gl = this.gl;
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, this.from);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, this.into);
      gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.invalidateFramebuffer(gl.READ_FRAMEBUFFER, [gl.COLOR_ATTACHMENT0]);
    }
    away() {
      if (!this.colour) return;
      this.gl.deleteRenderbuffer(this.colour);
      this.gl.deleteRenderbuffer(this.depth);
      this.colour = this.depth = null;
    }
  }

  class Animals3d {
    constructor(ctx) {
      this.ctx = ctx;
      this.gl = ctx.gl;
      this.meshes = new Map(); // name → its model, or null while it's on its way
      this.shown = new WeakMap(); // the game's object → how it was last drawn
      this.clock = 0;
      this.state = "off"; // until the first model is asked for
      this.stats = { drawn: 0, page: 0 };
    }

    has(name) { return MESHES.has(name) && this.state !== "failed"; }
    get sources() { return window.SATNE_SOFT ? [[MODEL_VS, SOFT_FS], [LINES_VS, SOFT_EDGE_FS]] : [[MODEL_VS, MODEL_FS], [LINES_VS, LINES_FS]]; }
    get direct() { return SAMPLES > 0; } // see gathered()
    fileOf(name) { return `art/animals/${name}.model`; }
    ready(name) { return this.state === "ready" && !!this.meshes.get(name); }

    // Asks for a model. Resolves when it can be drawn, or it's known that it can't.
    async load(name) {
      if (!this.has(name)) return false;
      if (this.state === "off") this.compile();
      if (!this.meshes.get(name)) {
        this.meshes.set(name, null);
        try {
          const answer = await fetch(this.fileOf(name));
          if (!answer.ok) throw new Error(`${answer.status}`);
          this.meshes.set(name, this.take(await new Response(answer.body.pipeThrough(new DecompressionStream("deflate"))).arrayBuffer()));
        } catch (error) {
          this.meshes.delete(name); // asked for again in the next round
          console.warn(`Sátnemátki: the 3D model of ${name} didn't load, so its pictures are used:`, error);
          return false;
        }
      }
      while (this.state === "compiling") {
        await new Promise((resolve) => setTimeout(resolve, 20));
        this.check();
      }
      return this.ready(name);
    }

    compile() {
      const gl = this.gl;
      this.state = "compiling";
      this.programs = this.sources.map((sources) => {
        const program = gl.createProgram();
        sources.forEach((text, i) => {
          const shader = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER);
          gl.shaderSource(shader, text);
          gl.compileShader(shader);
          gl.attachShader(program, shader);
        });
        gl.linkProgram(program);
        return program;
      });
      this.fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); // asking at once would stop the page until they've compiled
      gl.flush();
    }

    check() {
      const gl = this.gl;
      if (this.state !== "compiling" || (!gl.isContextLost() && gl.getSyncParameter(this.fence, gl.SYNC_STATUS) !== gl.SIGNALED)) return;
      gl.deleteSync(this.fence);
      if (!this.programs.every((program) => gl.getProgramParameter(program, gl.LINK_STATUS))) {
        this.state = "failed";
        console.error("Sátnemátki: the 3D models can't be drawn here, so their pictures are used:", this.programs.map((program) => gl.getProgramInfoLog(program)).join(""));
        return;
      }
      [this.at, this.lineAt] = this.programs.map((program) => new Proxy({}, { get: (known, name) => (name in known ? known[name] : (known[name] = gl.getUniformLocation(program, name))) }));
      [this.drawing, this.keeping] = [gl.createFramebuffer(), gl.createFramebuffer()];
      this.corners = gl.createVertexArray();
      this.state = this.makePage(PAGE_ROWS[0]) ? "ready" : "failed";
      this.tidy();
    }

    // An array of one page, as the game's own shader reads its pictures from arrays; and as large a one where the animals are drawn first,
    // before the dark line round them.
    makePage(rows) {
      const gl = this.gl, page = gl.createTexture();
      if (this.page) {
        gl.deleteTexture(this.page.texture);
        gl.deleteTexture(this.colour);
        if (this.depth) gl.deleteRenderbuffer(this.depth);
      }
      gl.activeTexture(gl.TEXTURE3);
      if (!this.direct) {
        this.colour = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, this.colour);
        gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, PAGE_W, rows);
        for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST);
        gl.bindTexture(gl.TEXTURE_2D, null);
        this.depth = gl.createRenderbuffer();
        gl.bindRenderbuffer(gl.RENDERBUFFER, this.depth);
        gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT16, PAGE_W, rows);
        gl.bindRenderbuffer(gl.RENDERBUFFER, null);
        gl.bindFramebuffer(gl.FRAMEBUFFER, this.drawing);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.colour, 0);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, this.depth);
        if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) return false;
      }
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, page);
      gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.RGBA8, PAGE_W, rows, 1);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, k, v);
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, null);
      this.page = { texture: page, w: PAGE_W, h: rows };
      this.stats.page = rows;
      this.sampled = 0; // see gathered()
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.keeping);
      gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, page, 0, 0);
      return gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    }

    take(file) {
      const gl = this.gl, { mesh, points, triangles: all } = opened(file, 20, 14);
      mesh.array = gl.createVertexArray();
      gl.bindVertexArray(mesh.array);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
      gl.vertexAttribPointer(0, 3, gl.SHORT, false, 20, 0);
      gl.vertexAttribIPointer(1, 2, gl.UNSIGNED_BYTE, 20, 6);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      // All its triangles, then a lighter set for small screens, and one for the shadow. Where each starts, and how many corners it has.
      const light = coarser(mesh, points, all, 0.5 / mesh.scale, true), shade = coarser(mesh, points, all, 1 / mesh.scale, false);
      mesh.sets = { all: [0, all.length], light: [all.length * 2, light.length], shade: [(all.length + light.length) * 2, shade.length] };
      const every = new Uint16Array(all.length + light.length + shade.length);
      every.set(all);
      every.set(light, all.length);
      every.set(shade, all.length + light.length);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, every, gl.STATIC_DRAW);
      gl.vertexAttribPointer(2, 4, gl.BYTE, true, 20, 8);
      gl.vertexAttribPointer(3, 4, gl.UNSIGNED_BYTE, true, 20, 12);
      gl.vertexAttribPointer(4, 2, gl.BYTE, true, 20, 16);
      for (let i = 0; i < 5; i++) gl.enableVertexAttribArray(i);
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      return mesh;
    }

    // All of a frame's animals, just before the world is drawn. Each: { key: the game's object, name, turned: the way it faces, in quarters of a
    // turn, as the rows of the sheets, doing: as for poseFor(), eases: whether it's turned that way little by little, and lift: how high it is }.
    // detail: the canvas's pixels to one of the world's.
    frame(animals, now, detail = 4) {
      this.clock++;
      this.small = detail <= 2;
      if (this.state !== "ready") return;
      const sun = this.sun, dt = Math.min(100, Math.max(0, now - (this.drawnAt ?? now)));
      this.drawnAt = now;
      const ones = animals.filter(({ name }) => this.meshes.get(name)).map((animal) => this.posed(animal, now, dt));
      // Side by side on the page, the tall ones first.
      const cells = ones.flatMap((one) => {
        const mesh = one.mesh, make = (room, detail) => ({ room, detail, w: Math.min(LARGEST, Math.ceil(room[2] * detail)), h: Math.min(LARGEST, Math.ceil(room[3] * detail)) });
        one.cell = make(this.room(one), DETAIL);
        one.shadeCell = sun && make(shadeRoomFor(mesh, one.open, sun), SHADE_DETAIL);
        return one.shadeCell ? [one.cell, one.shadeCell] : [one.cell];
      }).sort((a, b) => b.h - a.h);
      let x = 0, y = 0, shelf = 0;
      for (const cell of cells) {
        if (x + cell.w > PAGE_W) { x = 0; y += shelf; shelf = 0; }
        Object.assign(cell, { x, y });
        x += cell.w;
        shelf = Math.max(shelf, cell.h);
      }
      const rows = PAGE_ROWS.find((r) => r >= y + shelf) ?? PAGE_ROWS.at(-1);
      if (rows > this.page.h && !this.makePage(rows)) { this.state = "failed"; this.tidy(); return; }
      const drawn = ones.filter(({ cell }) => cell.y + cell.h <= this.page.h); // the rest from their sheets, then
      for (const one of drawn) {
        if (one.shadeCell && one.shadeCell.y + one.shadeCell.h > this.page.h) one.shadeCell = null;
        one.clock = this.clock;
        this.stats.drawn++;
      }
      if (drawn.length) this.paint(drawn, sun);
      if (ones.length) this.tidy();
    }

    posed({ key, name, turned, doing, eases, lift = 0 }, now, dt) {
      const mesh = this.meshes.get(name);
      let one = this.shown.get(key);
      if (!one || one.mesh !== mesh || one.clock < this.clock - 30) {
        this.shown.set(key, one = { mesh, way: doing.way, turned, spun: 0, from: null, lift, down: doing.down ?? 0, spread: doing.way === "air" ? 1 : 0 });
        one.picture = this.picture(() => one.cell, () => one.bottom);
        one.shade = this.picture(() => one.shadeCell);
      }
      const apart = ((turned - one.turned + 6) % 4) - 2;
      const facing = eases ? (Math.abs(apart) <= dt / TURN_MS ? turned : (one.turned + Math.sign(apart) * dt / TURN_MS + 4) % 4) : turned;
      const step = Math.abs(((facing - one.turned + 6) % 4) - 2), turning = step > 0;
      one.spun = turning ? one.spun + step : 0;
      one.turned = facing;
      if (eases) { // the game says at once that a head is down
        const down = doing.down ?? 0;
        one.down += Math.sign(down - one.down) * Math.min(Math.abs(down - one.down), dt / HEAD_MS);
      } else one.down = doing.down ?? 0;
      one.twist = (one.twist ?? 0) + ((doing.twist ?? 0) - (one.twist ?? 0)) * Math.min(1, dt / 180);
      one.lift += (lift - one.lift) * Math.min(1, dt / 45);
      if (Math.abs(lift - one.lift) < 0.05) one.lift = lift;
      one.spread = Math.max(0, Math.min(1, one.spread + (doing.way === "air" ? dt : -dt) / UNFOLD_MS));
      one.open = !!mesh.wings && one.spread > 0;
      const way = doing.pecks ? "peck" : doing.way;
      if (way !== one.way || turning !== one.turning) { // whatever it was doing goes over into this
        one.blendMs = way === "sleep" ? SLEEP_BLEND_MS : one.way === "sleep" ? WAKE_BLEND_MS : way === "hop" || way === "air" || way === "peck" || one.way === "peck" ? QUICK_BLEND_MS : BLEND_MS;
        if (one.pose && (way !== one.way || way === "stand")) { one.from = one.pose; one.since = now; }
        one.way = way;
        one.turning = turning;
      }
      const pose = poseFor(mesh, { ...doing, down: one.down, twist: one.twist, turning, spun: one.spun }, now), t = one.from ? (now - one.since) / one.blendMs : 1;
      if (t < 1) for (let i = 0, k = ease(Math.max(0, t)); i < NUMBERS; i++) pose[i] = one.from[i] + (pose[i] - one.from[i]) * k;
      else one.from = null;
      one.pose = pose;
      const blinks = one.way !== "air" && one.way !== "hop" && (now + 900 + name.length * 611) % BLINK.everyMs < BLINK.ms;
      one.shows = mesh.drop > 0 && pose[DROP] > mesh.drop * 0.6 || one.way === "sleep" && !one.from ? ASLEEP : one.open ? IN_AIR : one.way === "hop" ? HOPPING : blinks ? BLINKING : STAND;
      // Its picture ends at its lowest foot, as the light is that of where a picture's lower edge is.
      const angle = (facing * Math.PI) / 2, sine = Math.sin(angle), cosine = Math.cos(angle);
      one.low = one.open || one.way === "hop" ? 99 : Math.max(pose[DROP] > 1 ? 9 : 0, ...mesh.feet.map(([x, y]) => (x * (cosine - sine) + y * (cosine + sine)) / 2 + 2 + Math.max(0, ...[0, 2, 4, 6].map((i) => pose[i] * (cosine + sine) / 2)) * mesh.scale));
      return one;
    }

    // ?look=soft: with no line to draw round them, the animals and their shadows go straight onto the page, in one go. Only as many rows as are
    // needed have the several samples, as a phone's GPU works through them all, used or not (a Nothing Phone (2a): 60 frames a second, not 90).
    gathered(ones, sun) {
      const gl = this.gl, at = this.at;
      const rows = Math.max(...ones.flatMap(({ cell, shadeCell }) => [cell, shadeCell].map((c) => (c ? c.y + c.h : 0))));
      const samples = this.small ? 0 : SAMPLES; // on a small screen they're shown at half their size, which makes the edges smooth already
      if (rows > this.sampled || samples !== this.samples.each) {
        this.samples ??= new Samples(gl);
        this.samples.each = samples;
        this.samples.room(this.drawing, this.page.texture, PAGE_W, this.sampled = Math.min(this.page.h, Math.ceil(rows / 64) * 64), true, samples);
      }
      gl.disable(gl.BLEND);
      gl.disable(gl.SCISSOR_TEST);
      gl.clearColor(0, 0, 0, 0);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.drawing);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.programs[0]);
      if (sun) gl.uniform2f(at.uSun, sun[0], sun[1]);
      for (const one of ones) {
        const { cell, shadeCell, mesh } = one;
        one.bottom = Math.min(cell.h, Math.ceil((cell.room[1] + one.low) * DETAIL));
        this.pose(one);
        gl.uniform1i(at.uShadow, 0);
        gl.viewport(cell.x, cell.y, cell.w, cell.h);
        gl.uniform4fv(at.uRoom, cell.room);
        this.draw(one);
        if (!sun || !shadeCell) continue;
        this.pose(one);
        gl.uniform1i(at.uShadow, 1);
        gl.viewport(shadeCell.x, shadeCell.y, shadeCell.w, shadeCell.h);
        gl.uniform4fv(at.uRoom, shadeCell.room);
        this.triangles(mesh.sets.shade);
      }
      gl.disable(gl.DEPTH_TEST);
      gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.DEPTH_ATTACHMENT]);
      this.samples.gather(PAGE_W, rows);
    }

    // Everything in two goes, as a phone's GPU works through a picture at a time and going back and forth between two for each animal took
    // most of a frame (a Motorola moto g73: 34 frames a second with nine of them, 2026-12-29).
    paint(ones, sun) {
      if (this.direct) return this.gathered(ones, sun);
      const gl = this.gl, at = this.at;
      gl.disable(gl.BLEND);
      gl.disable(gl.SCISSOR_TEST);
      gl.clearColor(0, 0, 0, 0);
      // First the animals.
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.drawing);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.programs[0]);
      gl.uniform1i(at.uShadow, 0);
      for (const one of ones) {
        const { cell } = one;
        one.bottom = Math.min(cell.h, Math.ceil((cell.room[1] + one.low) * DETAIL));
        this.pose(one);
        gl.viewport(cell.x, cell.y, cell.w, cell.h);
        gl.uniform4fv(at.uRoom, cell.room);
        this.draw(one);
      }
      gl.disable(gl.DEPTH_TEST);
      gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.DEPTH_ATTACHMENT]);
      // Then onto the page: their shadows, and each of them with the dark line round it.
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.keeping);
      gl.clear(gl.COLOR_BUFFER_BIT);
      if (sun) {
        gl.uniform1i(at.uShadow, 1);
        gl.uniform2f(at.uSun, sun[0], sun[1]);
        for (const one of ones) {
          const { mesh, shadeCell } = one;
          if (!shadeCell) continue;
          this.pose(one);
          gl.viewport(shadeCell.x, shadeCell.y, shadeCell.w, shadeCell.h);
          gl.uniform4fv(at.uRoom, shadeCell.room);
          this.triangles(mesh.sets.shade);
        }
      }
      gl.useProgram(this.programs[1]);
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D, this.colour);
      gl.uniform1i(this.lineAt.uColour, 3);
      gl.bindVertexArray(this.corners);
      for (const { cell } of ones) {
        gl.viewport(cell.x, cell.y, cell.w, cell.h);
        gl.uniform2i(this.lineAt.uFirst, cell.x, cell.y);
        gl.uniform2i(this.lineAt.uLast, cell.x + cell.w - 1, cell.y + cell.h - 1);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
      gl.bindTexture(gl.TEXTURE_2D, null); // it's drawn into again next
    }

    parts = new Float32Array(48);
    // Makes one's model and the way it's standing the ones that are drawn next.
    pose({ mesh, pose, turned, spread, shows }) {
      const gl = this.gl, at = this.at, angle = (turned * Math.PI) / 2, parts = this.parts, [body, head, tail] = partsFor(mesh, pose);
      parts.set(body);
      parts.set(head, 16);
      parts.set(tail, 32);
      gl.uniformMatrix4fv(at["uParts[0]"], false, parts);
      gl.uniformMatrix4fv(at.uWhole, false, wholeFor(pose));
      gl.uniform2fv(at["uFeet[0]"], pose.subarray(0, 8));
      gl.uniform3f(at.uTurn, Math.sin(angle), Math.cos(angle), mesh.scale);
      gl.uniform1f(at.uSwing, pose[SWING]);
      gl.uniform1f(at.uFold, pose[FOLD]);
      gl.uniform1f(at.uTwist, pose[TWIST]);
      if (mesh.wings) {
        gl.uniform1f(at.uSpread, 0.35 + 0.65 * ease(spread));
        gl.uniform3f(at.uWing, pose[ELBOW], pose[WRIST], pose[TIP]);
        gl.uniform4fv(at.uAway, mesh.wings.away);
      }
      gl.uniform1ui(at.uShows, shows);
      gl.uniform1i(at.uFloor, pose[DROP] > 0.05);
      gl.bindVertexArray(mesh.array);
    }

    get sun() { return this.ctx.light?.shadowStep ?? null; }
    room(one) { return roomFor(one.mesh, one.open); }
    draw({ mesh }) { this.triangles(this.small ? mesh.sets.light : mesh.sets.all); }
    triangles([from, count]) { this.gl.drawElements(this.gl.TRIANGLES, count, this.gl.UNSIGNED_SHORT, from); }

    // As the game draws pictures: entryFor() in src/gl/gl2d.js asks this one for its place, which is another in each frame.
    picture(cellOf, bottomOf = () => cellOf().h) {
      const page = () => this.page;
      return {
        live: true,
        get width() { return cellOf().w; }, get height() { return cellOf().h; }, get detail() { return cellOf().detail; },
        get offsetX() { return 60 - cellOf().room[0]; }, get offsetY() { return 60 - cellOf().room[1]; }, // 60, 60 is MODEL_ANCHOR in src/world.js
        entry() { const { x, y, w } = cellOf(); return { tex: page(), layer: 0, ax: x, ay: y, sx: 0, sy: 0, w, h: bottomOf() }; },
      };
    }

    // What was drawn of an animal in this frame, or null.
    of(key) {
      const one = this.shown.get(key);
      return one && one.clock === this.clock ? one : null;
    }

    // The same as a 2D canvas, for what the game measures. It waits for the GPU, so not in every frame.
    canvas(key) {
      const one = this.of(key);
      if (!one) return null;
      const gl = this.gl, { x, y, w, h, room } = one.cell, bytes = new Uint8ClampedArray(w * h * 4);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.keeping);
      gl.readPixels(x, y, w, h, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(bytes.buffer));
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      const canvas = Object.assign(document.createElement("canvas"), { width: w, height: h, detail: DETAIL, offsetX: 60 - room[0], offsetY: 60 - room[1] });
      canvas.getContext("2d", { willReadFrequently: true }).putImageData(new ImageData(bytes, w, h), 0, 0);
      return canvas;
    }

    tidy() {
      const gl = this.gl;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.bindVertexArray(null);
      gl.useProgram(null);
      gl.activeTexture(gl.TEXTURE0);
    }
  }

  window.SatneModels = { Animals3d, Samples, SAMPLES, mul, move, opened }; // for src/gl/people3d.js and src/gl/trees3d.js
  // Null where the GPU doesn't draw the game, or when it's turned off.
  window.makeAnimals3d = (ctx) => (ctx.gpu && typeof DecompressionStream === "function" && new URLSearchParams(location.search).get("3d") !== "0" ? new Animals3d(ctx) : null);
})();
