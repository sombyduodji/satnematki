"use strict";
// The store's people as real 3D models, drawn anew by the GPU in every frame, as the forest's animals are (src/gl/animals3d.js, which this
// builds on): the customers, the workers, the cashiers and the butcher; and in the classroom the teacher and the classmates.
//
// The models are art/animals/person_<name>.model, made by tools/make_people_meshes.py from the same shapes as the sheets, with the same three
// tones of light, the same angle and the same dark lines. The legs take the same real steps as in the sheets (stepping() in
// tools/make_mahtte.py), but at any moment and facing any way. What's in the hand is drawn into the same picture, from one file for them all
// (person_things.model), and so turns with whoever has it.
//
// The sheets are still what's used while the models load, where they can't be drawn, and with ?3d=0 on the address.
(function () {
  if (!window.SatneModels) return;
  const { Animals3d, mul, move, opened } = window.SatneModels;
  const PEOPLE = new Set(["grandpa", "grandma", "bald", "bearded", "tall", "midwoman", "midman", "youngman", "youngwoman", "teen", "girl", "boy", "stocker", "porter_woman", "cashier_man", "porter_young",
    "store_cashier", "store_cashier_man", "cashier", "butcher",
    "teacher", "teacher_blue", "teacher_red", "classmate_gakti", "classmate_gakti_two", "classmate_wool", "classmate_anorak", "classmate_parka", "classmate_fleece"]);
  const THINGS = "things";
  const carries = (name) => !/^(teacher|classmate)/.test(name); // the others never have any of those things
  const BONES = 14, THIGH = 2, SHIN = 4, SHOE = 6, ARM = 8, HAND = 10, STICK = 12, SKIRT = 13; // as in tools/make_people_meshes.py
  const STAND = 1, BLINKING = 2, KNIFE = 4;
  const ROW_YAWS = [-36, 36, 130, 230]; // facing +y, +x, -y and -x on the map, in degrees
  const CAMERA_UP = (17 * Math.PI) / 180, UP = Math.sin(CAMERA_UP), ALONG = Math.cos(CAMERA_UP);
  const MISSED_MS = 60000; // how long until a model that didn't come is asked for again
  const REACH_MS = 190, TILT_MS = 240, BLINK = { everyMs: 3900, ms: 130 }, BREATH = { ms: 3400, high: 0.12 };
  const HAND_UP = { upMs: 260, downMs: 300, waveMs: 520 }, KICK = { ms: 780, far: 1.3, easeMs: 200 }, HEAD_AT_DESK = 0.4; // how far a head turns, in radians: HEAD_TURNS in the tool
  const REACHES = { 3: [7, -3], 4: [6, 3] }; // the sheets' two pictures of an arm held out: how far, and how far below the shoulder

  const MODEL_VS = `#version 300 es
  precision highp float; precision highp int;
  layout(location=0) in vec3 aAt; layout(location=1) in uvec2 aPart; layout(location=2) in vec3 aNormal;
  layout(location=3) in vec3 aDark; layout(location=4) in vec3 aMiddle; layout(location=5) in vec3 aLight;
  uniform mat4 uBones[${BONES}]; uniform vec2 uYaw; uniform uint uShows; uniform vec4 uRoom; // left, up, across and down, in the world's pixels
  out vec3 vNormal; out vec3 vDark; out vec3 vMiddle; out vec3 vLight; out float vNear;
  void main() {
    mat4 bone = uBones[aPart.x];
    vec3 q = (bone * vec4(aAt / 256.0, 1.0)).xyz, n = mat3(bone) * aNormal;
    vec3 p = vec3(q.x * uYaw.y + q.y * uYaw.x, q.y * uYaw.y - q.x * uYaw.x, q.z);
    vNormal = vec3(n.x * uYaw.y + n.y * uYaw.x, n.y * uYaw.y - n.x * uYaw.x, n.z);
    vDark = aDark; vMiddle = aMiddle; vLight = aLight;
    vNear = p.y * ${ALONG.toFixed(6)} + p.z * ${UP.toFixed(6)};
    vec2 at = vec2(p.x, p.y * ${UP.toFixed(6)} - p.z * ${ALONG.toFixed(6)});
    at = (at + uRoom.xy) / uRoom.zw * 2.0 - 1.0;
    gl_Position = (aPart.y & uShows) == 0u ? vec4(2.0, 2.0, 2.0, 1.0) : vec4(at, -vNear / 60.0, 1.0);
  }`;
  // How near a pixel is goes along with its colour, for the lines where one part stands well in front of another: 80 steps of it, and how
  // much darker the dark tone is than the one it has.
  const MODEL_FS = `#version 300 es
  precision highp float;
  in vec3 vNormal; in vec3 vDark; in vec3 vMiddle; in vec3 vLight; in float vNear;
  out vec4 oColour;
  void main() {
    float lit = dot(normalize(vNormal), normalize(vec3(-0.5, 0.62, 0.6))); // LIGHT in tools/make_mahtte.py
    float tone = lit > 0.62 ? 2.0 : lit > 0.06 ? 1.0 : 0.0;
    oColour = vec4(tone > 1.5 ? vLight : tone > 0.5 ? vMiddle : vDark, (floor(clamp((vNear + 13.0) / 33.0, 0.0, 1.0) * 79.0) * 3.0 + tone + 10.0) / 255.0);
  }`;
  // ?look=soft: light that goes smoothly from one side to the other, and see-through edges instead of the dark lines.
  const SOFT_FS = `#version 300 es
  precision highp float;
  in vec3 vNormal; in vec3 vDark; in vec3 vMiddle; in vec3 vLight; in float vNear;
  out vec4 oColour;
  void main() {
    vec3 n = normalize(vNormal);
    float lit = dot(n, normalize(vec3(-0.5, 0.62, 0.6)));
    vec3 c = mix(mix(vDark, vMiddle, smoothstep(-0.55, 0.3, lit)), vLight, smoothstep(0.25, 1.0, lit) * 0.85);
    oColour = vec4(c * (0.93 + 0.07 * n.z), (floor(clamp((vNear + 13.0) / 33.0, 0.0, 1.0) * 79.0) * 3.0 + 10.0) / 255.0);
  }`;
  const LINES_VS = `#version 300 es
  void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }`;
  const LINES_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform highp sampler2D uColour; uniform ivec2 uFirst, uLast;
  out vec4 oColour;
  int told(ivec2 c) { return c == clamp(c, uFirst, uLast) ? int(texelFetch(uColour, c, 0).a * 255.0 + 0.5) - 10 : -1; }
  void main() {
    ivec2 c = ivec2(gl_FragCoord.xy);
    vec4 mine = texelFetch(uColour, c, 0);
    int here = int(mine.a * 255.0 + 0.5) - 10;
    if (here >= 0) {
      int nearest = max(max(told(c + ivec2(1, 0)), told(c - ivec2(1, 0))), max(told(c + ivec2(0, 1)), told(c - ivec2(0, 1))));
      int tone = here % 3;
      oColour = vec4(nearest / 3 - here / 3 > 2 ? mine.rgb * (tone == 2 ? 0.6 : tone == 1 ? 0.7 : 1.0) : mine.rgb, 1.0);
      return;
    }
    oColour = vec4(0.0);
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
      if (abs(x) + abs(y) <= 2 && told(c + ivec2(x, y)) >= 0) oColour = vec4(27.0, 20.0, 32.0, 255.0) / 255.0;
    }
  }`;

  // Darker just behind what stands in front of it, as a soft shadow, and at the edge as much there as there is of the figure round it.
  const SOFT_EDGE_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform highp sampler2D uColour; uniform ivec2 uFirst, uLast;
  out vec4 oColour;
  float near(vec4 v) { return floor((v.a * 255.0 - 9.5) / 3.0); }
  vec4 at(ivec2 c) { return c == clamp(c, uFirst, uLast) ? texelFetch(uColour, c, 0) : vec4(0.0); }
  void main() {
    ivec2 c = ivec2(gl_FragCoord.xy);
    vec4 mine = at(c), sum = vec4(0.0);
    float shade = 0.0;
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
      vec4 v = at(c + ivec2(x, y));
      if (v.a == 0.0) continue;
      float w = abs(x) + abs(y) == 0 ? 4.0 : abs(x) + abs(y) == 1 ? 2.0 : abs(x) == 1 && abs(y) == 1 ? 1.0 : 0.0;
      sum += vec4(v.rgb, 1.0) * w;
      if (mine.a > 0.0) shade += clamp((near(v) - near(mine) - 2.0) / 5.0, 0.0, 1.0);
    }
    float much = sum.a / 16.0;
    if (mine.a == 0.0) { oColour = sum.a > 0.0 ? vec4(sum.rgb / sum.a, 1.0) * smoothstep(0.1, 0.9, much) : vec4(0.0); return; }
    oColour = vec4(mix(sum.rgb / sum.a, mine.rgb, 0.9) * (1.0 - 0.32 * min(shade / 9.0, 1.0)), 1.0) * smoothstep(0.1, 0.75, much);
  }`;

  // ------------------------------------------------------------------ where the bones go
  const yawAt = (turned) => {
    const row = Math.floor(turned) % 4, from = ROW_YAWS[row], to = ROW_YAWS[(row + 1) % 4];
    return ((from + ((to - from + 360) % 360) * (turned % 1)) * Math.PI) / 180;
  };
  const lerp = (a, b, k) => a + (b - a) * k;
  // Takes a limb from between two points to between two others: along it it's stretched, and round it only turned.
  // cap: how far its round end goes past b, when that is to stay as long as it is.
  function limb(a, b, a2, b2, cap = 0) {
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], v = [b2[0] - a2[0], b2[1] - a2[1], b2[2] - a2[2]];
    const long = Math.hypot(...u), now = Math.hypot(...v), [ux, uy, uz] = u.map((i) => i / long), [vx, vy, vz] = v.map((i) => i / now);
    const cx = uy * vz - uz * vy, cy = uz * vx - ux * vz, cz = ux * vy - uy * vx, c = ux * vx + uy * vy + uz * vz, k = 1 / (1 + c), more = (now + cap) / (long + cap) - 1;
    // The turn from u to v by columns, and then what's along v made as long as the limb is now.
    const turn = [cx * cx * k + c, cx * cy * k + cz, cx * cz * k - cy, cx * cy * k - cz, cy * cy * k + c, cy * cz * k + cx, cx * cz * k + cy, cy * cz * k - cx, cz * cz * k + c];
    const m = new Float32Array(16);
    for (let i = 0; i < 3; i++) {
      const on = (turn[i * 3] * vx + turn[i * 3 + 1] * vy + turn[i * 3 + 2] * vz) * more;
      m[i * 4] = turn[i * 3] + vx * on; m[i * 4 + 1] = turn[i * 3 + 1] + vy * on; m[i * 4 + 2] = turn[i * 3 + 2] + vz * on;
    }
    for (let i = 0; i < 3; i++) m[12 + i] = a2[i] - (m[i] * a[0] + m[4 + i] * a[1] + m[8 + i] * a[2]);
    m[15] = 1;
    return m;
  }
  const by = (from, to) => move(to[0] - from[0], to[1] - from[1], to[2] - from[2]);
  function turned(at, yaw, nod) { // the head, on its neck
    const c = Math.cos(yaw), s = Math.sin(yaw), d = Math.cos(nod), e = Math.sin(nod);
    return mul(mul(move(...at), mul(new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]), new Float32Array([1, 0, 0, 0, 0, d, e, 0, 0, -e, d, 0, 0, 0, 0, 1]))), move(-at[0], -at[1], -at[2]));
  }

  // Both feet and how far the body is raised, from stepping() and bob() in tools/make_mahtte.py. way: the row it's walking along, or any way on the map as [x, y], yaw: how it
  // faces, much: from 0, standing, to 1.
  function feetAt(t, way, yaw, perTile, much) {
    const [dx, dy] = way.length ? way : [[0, 1], [1, 0], [0, -1], [-1, 0]][way];
    const right = (dx - dy) * 16, near = ((dx + dy) * 8) / UP, c = Math.cos(yaw), s = Math.sin(yaw), reach = 0.5 / perTile;
    const aside = (right * c - near * s) * reach, along = (right * s + near * c) * reach;
    return [t, t + 0.5].map((one) => {
      const at = one - Math.floor(one);
      let k, rise, knee = 0.8;
      if (at < 0.5) { k = 1 - 4 * at; rise = Math.max(0, at - 0.42) * 9; }
      else {
        const swung = (at - 0.5) * 2;
        k = -Math.cos(Math.PI * swung);
        rise = 0.7 * (1 - swung) + 1.7 * Math.sin(Math.PI * swung);
        knee = 0.8 + 2 * Math.sin(Math.PI * Math.min(1, swung * 1.15));
      }
      return [aside * k * much, along * k * much, rise * much, lerp(0.8, knee, much)];
    });
  }

  const scaled = (s, x, y, z, high = s) => new Float32Array([s, 0, 0, 0, 0, s, 0, 0, 0, 0, high, 0, x, y, z, 1]); // made s times as large, and put at x, y, z

  function bonesFor({ bones: { belt, torso, w, neck }, perTile, skirt, stick }, one, yaw, now) {
    const { much, along, way, out, down, held, look, nod } = one, feet = feetAt(along, way, yaw, perTile, much);
    const up = (-(1 + Math.cos(4 * Math.PI * along)) * 0.6 * much) / ALONG, breath = BREATH.high * Math.sin((now / BREATH.ms) * 2 * Math.PI) * (1 - much);
    const all = new Float32Array(BONES * 16), put = (bone, m) => all.set(m, bone * 16);
    const raised = move(0, 0, up + breath);
    put(0, raised);
    put(1, mul(raised, turned(neck, look, nod)));
    feet.forEach(([aside, on, rise, knee], i) => {
      const x = (i ? 2.2 : -2.2) * w, high = belt - 1;
      const hip = [x, 0, high], bend = [x, 0.8, (high + 2.1) / 2], ankle = [x, 0, 2.1];
      let hip2 = [x, 0, high + up], bend2 = [x + aside * 0.5, on * 0.5 + knee, (high + up + rise + 2.1) / 2];
      const ankle2 = [x + aside, on, rise + 2.1];
      if (skirt) { // only what shows under it, or the thigh comes through at the waist
        const under = [x + aside * 0.5, on * 0.5 + knee * 0.5, Math.max((belt + up) * 0.42, 2) - 0.8];
        hip2 = hip2.map((v, j) => lerp(v, under[j], much));
        bend2 = bend2.map((v, j) => lerp(v, (under[j] + ankle2[j]) / 2 + (j === 1 ? knee * 0.3 : 0), much));
      }
      put(THIGH + i, limb(hip, bend, hip2, bend2));
      put(SHIN + i, limb(bend, ankle, bend2, ankle2));
      put(SHOE + i, by(ankle, ankle2));
    });
    const shoulder = belt + torso - 1.6, low = shoulder - (7.2 * torso) / 8.6, lift = up + breath;
    for (let i = 0; i < 2; i++) {
      const side = i ? 1 : -1, at = [side * 5.2 * w, 0, shoulder], hand = [side * 6.4 * w, 0, low], swing = i ? 0 : (-feet[0][1] / 2.6); // the right one is still, for what it carries
      const hanging = [hand[0], swing * 1.35, low + Math.abs(swing) * 0.25 + lift], reaching = [-3, out, shoulder - down + lift];
      const at2 = [at[0], 0, shoulder + lift], hand2 = i ? hanging : hanging.map((v, j) => lerp(v, reaching[j], held));
      put(ARM + i, limb(at, hand, at2, hand2));
      put(HAND + i, by(hand, hand2));
      if (i) one.hand = hand2;
      else if (stick) { // on the floor, or hanging from a hand that's held out
        const tip = [hand[0] - 0.4, hand[1] + 2.4, 0.3], long = hand[2] - 0.3;
        put(STICK, limb(hand, tip, hand2, [hand2[0] - 0.4, hand2[1] + lerp(2.4, 0.5, held), lerp(0.3, hand2[2] - long, held)]));
      }
    }
    const open = 1 + Math.max(...feet.map(([, on]) => Math.abs(on))) * 0.053; // a step opens a skirt
    put(SKIRT, mul(raised, new Float32Array([open, 0, 0, 0, 0, open, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])));
    one.waist = belt + up + breath;
    return all;
  }

  // Someone on a chair, as with seated in model() in tools/make_mahtte.py: the legs swing from the knees, and a hand goes up out to the side,
  // where it isn't lost behind the head.
  function seatedBones({ bones: { neck } }, { kick, raised, wave, look, nod }, now) {
    const all = new Float32Array(BONES * 16), put = (bone, m) => all.set(m, bone * 16);
    const belt = 9.2, shoulder = belt + 7, breath = BREATH.high * Math.sin((now / BREATH.ms) * 2 * Math.PI);
    put(0, move(0, 0, breath));
    put(1, mul(move(0, 0, breath), turned(neck, look, nod)));
    for (let i = 0; i < 2; i++) {
      const side = i ? 1 : -1, x = side * 2.2, knee = [x, 6.4, belt - 1.2], ankle = [x, 7, 3.4], to = [x, 7 - side * kick * 1.1, 3.4 + kick * kick * 0.12];
      put(THIGH + i, move(0, 0, 0));
      put(SHIN + i, limb(knee, ankle, knee, to));
      put(SHOE + i, by(ankle, to));
      const at = [side * 5.2, 0, shoulder], hand = [side * 4.4, 3.4, belt + 0.6], k = i ? 0 : raised;
      // Up in a curve that passes well out to the side.
      const top = [-9.2 + wave * 0.35, 0.4, shoulder + 11.5 + wave * 0.2], out = [-13, 0.6, shoulder - 0.5];
      const to2 = hand.map((v, j) => v * (1 - k) ** 2 + out[j] * 2 * k * (1 - k) + top[j] * k * k + (j === 2 ? breath * (1 - k) : 0));
      put(ARM + i, limb(at, hand, [at[0], 0, shoulder + breath], to2, 1.2));
      put(HAND + i, by(hand, to2));
    }
    put(STICK, move(0, 0, 0));
    put(SKIRT, move(0, 0, 0));
    return all;
  }

  class People3d extends Animals3d {
    perTile(name) { return this.meshes.get(name)?.perTile; }
    has(name) { return (PEOPLE.has(name) || name === THINGS) && this.state !== "failed"; }
    coming = new Map();
    missedAt = new Map();
    missed(name) { return performance.now() - (this.missedAt.get(name) ?? -Infinity) < MISSED_MS; }
    // Whether someone is a 3D model here, on its way or not: then the pictures aren't needed.
    comes(name) { return this.has(name) && !this.missed(name) && !(carries(name) && this.missed(THINGS)); }
    get sun() { return null; } // indoors, the light lays a shadow from their picture, as it does from a sheet's
    get direct() { return false; } // their edges are made smooth by SOFT_EDGE_FS, which needs how near each pixel is
    get sources() { return window.SATNE_SOFT ? [[MODEL_VS, SOFT_FS], [LINES_VS, SOFT_EDGE_FS]] : [[MODEL_VS, MODEL_FS], [LINES_VS, LINES_FS]]; }
    fileOf(name) { return `art/animals/person_${name}.model`; }

    // A person can be drawn when what they all carry has come too. Asked for again while it's on its way, it's the same one, and one that didn't
    // come isn't asked for again at once.
    ready(name) { return super.ready(name) && (!carries(name) || !!this.meshes.get(THINGS)); }
    load(name) {
      if (!this.has(name)) return Promise.resolve(false);
      const ask = (one) => {
        if (!this.coming.has(one) && !this.missed(one)) this.coming.set(one, super.load(one).finally(() => {
          if (this.meshes.get(one)) return;
          this.coming.delete(one);
          this.missedAt.set(one, performance.now());
        }));
        return this.coming.get(one);
      };
      return Promise.all([ask(name), carries(name) && ask(THINGS)]).then(() => this.ready(name));
    }

    take(file) {
      const gl = this.gl, { mesh, points, triangles, more: which } = opened(file, 20, 5);
      const colours = mesh.colours.map((tones) => Uint8Array.from(tones)); // each a dark, a middle and a light tone
      for (let i = 0; i < mesh.points; i++) points.set(colours[which[i]], i * 20 + 11);
      mesh.array = gl.createVertexArray();
      gl.bindVertexArray(mesh.array);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
      gl.vertexAttribPointer(0, 3, gl.SHORT, false, 20, 0);
      gl.vertexAttribIPointer(1, 2, gl.UNSIGNED_BYTE, 20, 6);
      gl.vertexAttribPointer(2, 3, gl.BYTE, true, 20, 8);
      for (let i = 0; i < 3; i++) gl.vertexAttribPointer(3 + i, 3, gl.UNSIGNED_BYTE, true, 20, 11 + i * 3);
      for (let i = 0; i < 6; i++) gl.enableVertexAttribArray(i);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, triangles, gl.STATIC_DRAW);
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      return mesh;
    }

    // Each: { key, name, turned: the way it faces, in quarters of a turn, along: how far through two steps, or null when it stands, way: the row
    // it walks along, reach: 3 or 4 with an arm held out, carrying: what's in its hand: how many of its goods are in the basket, or another thing's
    // name; and basket and goods: the basket's colour and everything that may be in it }. reach can also be how far out the hand is and how far
    // below the shoulder, as [7, -3]. For one on a chair: { key, name, handUp, swings: the legs, toward: where the head turns, as turned }.
    posed({ key, name, turned: facing, along, way, reach, carrying, basket, goods, handUp, swings, toward: lookTo }, now, dt) {
      const mesh = this.meshes.get(name);
      if (mesh.seat) return this.sitting(key, name, mesh, handUp, swings, lookTo, now, dt);
      let one = this.shown.get(key);
      if (!one || one.mesh !== mesh || one.clock < this.clock - 30) {
        this.shown.set(key, one = { mesh, much: along === null ? 0 : 1, along: 0.25, way: 0, held: reach ? 1 : 0, out: 7, down: -3, look: 0, nod: 0, turned: facing });
        one.picture = this.picture(() => one.cell, () => one.bottom);
      }
      const toward = (value, to, ms) => value + Math.sign(to - value) * Math.min(Math.abs(to - value), dt / ms);
      if (along !== null) { one.along = along; one.way = way; }
      // Steps start and end with the feet together, so only a stop in the middle of one needs to be gone into softly.
      one.much = along !== null ? 1 : toward(one.much, 0, 140);
      one.held = toward(one.held, reach ? 1 : 0, REACH_MS);
      if (reach) {
        const [out, down] = reach.length ? reach : REACHES[reach] ?? REACHES[3], k = one.held < 0.1 ? 1 : Math.min(1, dt / 90);
        one.out = lerp(one.out, out, k);
        one.down = lerp(one.down, down, k);
      }
      const spun = ((facing - one.turned + 6) % 4) - 2; // the head goes first into a turn, and looks at what the hand is at
      one.look = lerp(one.look, dt && spun ? Math.sign(spun) * 0.38 : reach ? 0.16 : 0, Math.min(1, dt / TILT_MS * 2));
      one.nod = lerp(one.nod, reach === 4 ? -0.2 : reach ? -0.05 : 0, Math.min(1, dt / TILT_MS));
      one.turned = facing;
      one.yaw = yawAt((facing + 4) % 4);
      one.bones = bonesFor(mesh, one, one.yaw, now);
      one.face = (now + name.length * 611) % BLINK.everyMs < BLINK.ms ? "blinking" : "face";
      one.shows = (one.face === "face" ? STAND : BLINKING) | (one.held > 0.3 ? KNIFE : 0);
      one.low = mesh.low;
      one.things = this.inHand(mesh, one, carrying, basket, goods);
      return one;
    }

    sitting(key, name, mesh, handUp, swings, lookTo, now, dt) {
      let one = this.shown.get(key);
      if (!one || one.mesh !== mesh || one.clock < this.clock - 30) {
        this.shown.set(key, one = { mesh, up: 0, legs: 0, look: 0, nod: 0, things: [], held: 0, low: mesh.low, yaw: yawAt(2), swung: 0 });
        one.picture = this.picture(() => one.cell, () => one.bottom);
      }
      one.up = Math.max(0, Math.min(1, one.up + (handUp ? dt / HAND_UP.upMs : -dt / HAND_UP.downMs)));
      one.legs = Math.max(0, Math.min(1, one.legs + (swings ? dt : -dt) / KICK.easeMs));
      one.swung = one.legs ? one.swung + dt : 0; // from hanging still
      one.raised = one.up * one.up * (3 - 2 * one.up);
      one.wave = Math.sin((now / HAND_UP.waveMs) * 2 * Math.PI) * one.raised;
      one.kick = Math.sin((one.swung / KICK.ms) * 2 * Math.PI) * KICK.far * one.legs;
      const spun = lookTo === undefined ? 0 : ((lookTo - 2 + 6) % 4) - 2, look = Math.max(-HEAD_AT_DESK, Math.min(HEAD_AT_DESK, (spun * Math.PI) / 4));
      one.look += (look - one.look) * Math.min(1, dt / 320);
      one.nod += ((handUp ? 0.1 : 0) - one.nod) * Math.min(1, dt / TILT_MS);
      one.bones = seatedBones(mesh, one, now);
      one.face = (now + name.length * 611 + name.charCodeAt(10) * 97) % BLINK.everyMs < BLINK.ms ? "blinking" : "face";
      one.shows = one.face === "face" ? STAND : BLINKING;
      return one;
    }

    room({ mesh }) { const [side, up, down] = mesh.room; return [Math.ceil(side), Math.ceil(up), Math.ceil(side) * 2, Math.ceil(up + down)]; }

    pose({ mesh, bones, yaw, shows }) {
      const gl = this.gl, at = this.at;
      gl.uniformMatrix4fv(at["uBones[0]"], false, bones);
      gl.uniform2f(at.uYaw, Math.sin(yaw), Math.cos(yaw));
      gl.uniform1ui(at.uShows, shows);
      gl.bindVertexArray(mesh.array);
    }

    // What's in the hand, as [the thing, where it goes and, for a bag, where its handles go]. As carried_shapes() in tools/make_mahtte.py.
    inHand({ size }, { hand: [x, , z], waist }, carrying, basket, goods = []) {
      if (typeof carrying === "number") {
        if (!basket) return [];
        const at = [x + 1.6 * size, 0.5, z - 1.3], n = Math.min(carrying, goods.length);
        return [[`basket${basket}`, scaled(size, x, 0, z)], ...goods.slice(0, n).map((good, i) => [good, scaled(size, at[0] + (i - (n - 1) / 2) * 1.6 * size, at[1] + (i % 2 ? 0.7 : -0.7) * size, at[2] - 1.2 * size)])];
      }
      if (carrying === "stack" || carrying === "one") return [[carrying, scaled(1, 0, 0, waist)]];
      if (!carrying?.startsWith?.("bag")) return [];
      const top = Math.max(z - 1.8, 8.45 * size + 0.6); // a child's comes no lower than the floor
      return [[carrying, scaled(size, x, 0, top + 1.8 * size), scaled(size, x, 0, z, (z - top) / 1.8)]];
    }

    draw(one) {
      const gl = this.gl, sorted = ([all, many, light, few]) => this.triangles(this.small ? [light * 2, few] : [all * 2, many]);
      sorted(one.mesh.ranges.body);
      sorted(one.mesh.ranges[one.face]);
      const things = one.things.length && this.meshes.get(THINGS);
      if (!things) return;
      gl.bindVertexArray(things.array);
      gl.uniform1ui(this.at.uShows, STAND);
      for (const [name, where, handles = where] of one.things) {
        if (!things.ranges[name]) continue;
        this.two.set(where);
        this.two.set(handles, 16);
        gl.uniformMatrix4fv(this.at["uBones[0]"], false, this.two);
        sorted(things.ranges[name]);
      }
    }
    two = new Float32Array(32);
  }

  window.makePeople3d = (ctx) => (ctx.gpu && typeof DecompressionStream === "function" && new URLSearchParams(location.search).get("3d") !== "0" ? new People3d(ctx) : null);
})();
