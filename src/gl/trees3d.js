"use strict";
// The forest's trees as real 3D models, drawn by the GPU.
//
// The models are art/forest/tree-<kind>-<n>.model, made by tools/make_tree_meshes.py from the same shapes as the pictures, and the bark, the
// needles and the leaves are painted on them here in the pictures' own colours and light. Each tree stands turned one of four ways, so that
// one isn't a copy of the next, and its branches stir in the wind. Hundreds of trees would be too much to draw in every frame, so those
// turned alike share a picture, and a few of the pictures are drawn anew in each frame: every one several times a second, which is enough
// for needles. The whole tree's slow lean is still the game's, in every frame.
//
// The pictures in art/forest are still what's used while the models load, where they can't be drawn, and with ?3d=0 on the address.
(function () {
  const TURNS = 4, EACH_FRAME = 4; // ways to stand; and pictures drawn anew in a frame, besides those seen for the first time
  const EDGE = 1.5; // room round a tree for its outline and the wind, in the world's pixels
  const LAYER_ACROSS = 4; // tall trees side by side on a layer
  const LIGHT = [-0.35, 0.45, 0.82];
  // The colours of tools/make_forest.py: bark, a second bark, and the leaves; and how rough the leaves are: how much and how fine, twice.
  const KINDS = [
    { bark: ["#2c1f18", "#46332a", "#5e4739"], leaves: ["#0c2e22", "#123f2c", "#1b5235", "#2a6a42", "#4a8a55"], paint: [3.1, 1.5, 2.8], rough: [1.8, 0.6, 0.9, 1.8] },
    { bark: ["#332620", "#5a463a", "#7d6653"], high: ["#8a4a26", "#c07a3e", "#e4a35f"], leaves: ["#102f26", "#1a4432", "#2a5d40", "#42785a", "#6c9c72"], paint: [3.1, 1.5, 3], rough: [0.9, 1.3, 0.6, 3.4] },
    { bark: ["#a39f90", "#d6d2c4", "#f4f1e6"], high: ["#2d2a2a", "#2d2a2a", "#2d2a2a"], leaves: ["#2f6a26", "#4f8f2c", "#6fae36", "#90c842", "#bce066"], paint: [3.1, 1.6, 3.2], rough: [1, 1.4, 0.7, 3.6] },
    { bark: ["#4a3626", "#4a3626", "#4a3626"], leaves: ["#17392f", "#2a5a48", "#44785e", "#6f9c7c", "#6f9c7c"], paint: [2.6, 1.5, 3], rough: [1.7, 0.8, 0.9, 2.3] },
    { bark: ["#4d4640", "#75695d", "#958879"], leaves: ["#2e5a2c", "#467c34", "#6a9c42", "#94be58", "#94be58"], paint: [2.8, 1.6, 2.6], rough: [3, 0.7, 1.5, 2] },
  ];

  const TREE_VS = `#version 300 es
  precision highp float; precision highp int;
  layout(location=0) in vec3 aAt; layout(location=1) in uint aPart; layout(location=2) in float aStirs; layout(location=3) in vec4 aNormal;
  uniform vec2 uTurn; uniform vec4 uRoom; uniform float uNow;
  out vec3 vAt; out vec3 vNormal; flat out uint vPart;
  void main() {
    vAt = aAt / 256.0;
    vPart = aPart;
    vNormal = aNormal.xyz;
    vec3 p = vec3(vAt.x * uTurn.y + vAt.y * uTurn.x, vAt.y * uTurn.y - vAt.x * uTurn.x, vAt.z);
    float when = aNormal.w * 4.0, gust = 0.65 + 0.35 * sin(uNow * 0.37);
    p.xy += aStirs * gust * (vec2(0.55, -0.4) * sin(uNow * 1.9 + when) + vec2(0.2, 0.25) * sin(uNow * 3.3 + when * 1.7));
    p.z += aStirs * gust * 0.5 * sin(uNow * 2.3 + when * 1.3);
    vec2 at = (vec2(p.x - p.y, (p.x + p.y) * 0.5 - p.z) + uRoom.xy) / uRoom.zw * 2.0 - 1.0;
    gl_Position = vec4(at, -(p.x + p.y + p.z) / 300.0, 1.0);
  }`;
  const TREE_FS = `#version 300 es
  precision highp float; precision highp int; precision mediump sampler3D;
  in vec3 vAt; in vec3 vNormal; flat in uint vPart;
  uniform vec2 uTurn; uniform sampler3D uNoise; uniform vec3 uBark[3], uHigh[3], uLeaves[5], uPaint; uniform vec4 uRough; uniform float uHeight; uniform int uKind;
  out vec4 oColour;
  float noise(vec3 p) { return (texture(uNoise, p / 32.0).r - 0.5) * 0.75 + 0.5; }
  float rough(vec3 p) { return noise(p * uRough.y) * uRough.x + noise(p * uRough.w + 11.0) * uRough.z; }
  float litBy(vec3 n) {
    n = normalize(n);
    return clamp(dot(vec3(n.x * uTurn.y + n.y * uTurn.x, n.y * uTurn.y - n.x * uTurn.x, n.z), normalize(vec3(${LIGHT.map((v) => v.toFixed(2))}))) * 0.5 + 0.5, 0.0, 0.999);
  }
  void main() {
    vec3 p = vAt, colour;
    if (vPart == 0u) {
      float lit = litBy(vNormal);
      if (uKind == 0) colour = uBark[clamp(int(lit * 1.6 + noise(p * vec3(1.6, 1.6, 0.5)) * 1.2), 0, 2)];
      else if (uKind == 1) {
        float bark = noise(p * vec3(2.0, 2.0, 0.5));
        colour = mix(uBark[clamp(int(lit * 1.7 + bark), 0, 2)], uHigh[clamp(int(lit * 2.0 + bark * 0.8), 0, 2)], clamp(p.z / (uHeight * 0.5) - 0.3, 0.0, 1.0));
      } else {
        colour = uBark[clamp(int(lit * 2.6), 0, 2)];
        if (uKind == 2 && noise(p * vec3(1.1, 1.1, 2.3)) > 0.6 - clamp(1.0 - p.z / (uHeight * 0.34), 0.0, 1.0) * 0.14) colour = uHigh[0];
      }
    } else {
      const float E = 0.14;
      float here = rough(p);
      vec3 slope = vec3(rough(p + vec3(E, 0, 0)), rough(p + vec3(0, E, 0)), rough(p + vec3(0, 0, E))) - here;
      float lit = litBy(normalize(vNormal) - slope / E * 0.8);
      colour = uLeaves[clamp(int(lit * uPaint.x + (noise(p * uPaint.z + 5.0) - 0.5) * uPaint.y), 0, 4)];
      if (uKind == 4 && noise(p * 1.25 + 21.0) > 0.7) colour = vec3(224.0, 86.0, 42.0) / 255.0; // berries
    }
    oColour = vec4(colour, 1.0);
  }`;
  // ?look=soft: the same colours, but going evenly from one to the next, the needles and leaves finer, and no line round them.
  const SOFT_FS = `#version 300 es
  precision highp float; precision highp int; precision mediump sampler3D;
  in vec3 vAt; in vec3 vNormal; flat in uint vPart;
  uniform vec2 uTurn; uniform sampler3D uNoise; uniform vec3 uBark[3], uHigh[3], uLeaves[5], uPaint; uniform vec4 uRough; uniform float uHeight; uniform int uKind;
  out vec4 oColour;
  float noise(vec3 p) { return (texture(uNoise, p / 32.0).r - 0.5) * 0.75 + 0.5; }
  float rough(vec3 p) { return noise(p * uRough.y) * uRough.x + noise(p * uRough.w + 11.0) * uRough.z; }
  vec3 turned(vec3 n) { return vec3(n.x * uTurn.y + n.y * uTurn.x, n.y * uTurn.y - n.x * uTurn.x, n.z); }
  float litBy(vec3 n) { return clamp(dot(turned(normalize(n)), normalize(vec3(${LIGHT.map((v) => v.toFixed(2))}))) * 0.5 + 0.5, 0.0, 0.999); }
  vec3 of3(vec3 c[3], float v) { v = clamp(v - 0.5, 0.0, 1.999); int i = int(v); return mix(c[i], c[i + 1], smoothstep(0.0, 1.0, v - float(i))); }
  vec3 of5(vec3 c[5], float v) { v = clamp(v - 0.5, 0.0, 3.999); int i = int(v); return mix(c[i], c[i + 1], smoothstep(0.0, 1.0, v - float(i))); }
  void main() {
    vec3 p = vAt, colour;
    if (vPart == 0u) {
      float lit = litBy(vNormal), bark = noise(p * vec3(2.0, 2.0, 0.5));
      float high = clamp(p.z / (uHeight * 0.5) - 0.3, 0.0, 1.0);
      if (uKind == 0) colour = of3(uBark, lit * 1.8 + bark * 1.1);
      else if (uKind == 1) colour = mix(of3(uBark, lit * 1.9 + bark), of3(uHigh, lit * 2.2 + bark * 0.8), smoothstep(0.0, 1.0, high));
      else {
        colour = of3(uBark, lit * 2.9);
        float mark = noise(p * vec3(0.8, 0.8, 1.9)) + clamp(1.0 - p.z / (uHeight * 0.34), 0.0, 1.0) * 0.14, wide = max(0.05, fwidth(mark) * 0.9);
        float marks = smoothstep(0.6 - wide, 0.6 + wide, mark);
        if (uKind == 2) colour = mix(colour, uHigh[0], marks * 0.8);
      }
      colour *= 0.72 + 0.4 * lit;
    } else {
      const float E = 0.14;
      float here = rough(p);
      vec3 slope = vec3(rough(p + vec3(E, 0, 0)), rough(p + vec3(0, E, 0)), rough(p + vec3(0, 0, E))) - here;
      float lit = litBy(normalize(vNormal) - slope / E * 0.85), whole = litBy(vNormal);
      colour = of5(uLeaves, mix(lit, whole, 0.3) * uPaint.x + 0.25 + (noise(p * uPaint.z + 5.0) - 0.5) * uPaint.y * 0.7);
      colour *= mix(vec3(0.7, 0.78, 0.86), vec3(1.06, 1.04, 0.98), smoothstep(0.25, 0.95, whole));
      if (uKind == 4) colour = mix(colour, vec3(0.9, 0.27, 0.16) * (0.65 + 0.5 * lit), smoothstep(0.66, 0.72, noise(p * 1.25 + 21.0)));
    }
    oColour = vec4(min(colour, 1.0), 1.0);
  }`;
  const SOFT_EDGE_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform highp sampler2D uColour; uniform ivec2 uBy, uFirst, uLast;
  out vec4 oColour;
  void main() {
    ivec2 c = ivec2(gl_FragCoord.xy) - uBy;
    oColour = c == clamp(c, uFirst, uLast) ? texelFetch(uColour, c, 0) : vec4(0.0); // its edges are see-through already: see Samples in src/gl/animals3d.js
  }`;
  const LINE_VS = `#version 300 es
  void main() { gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0); }`;
  const LINE_FS = `#version 300 es
  precision highp float; precision highp int;
  uniform highp sampler2D uColour; uniform ivec2 uBy, uFirst, uLast; uniform float uWide; // half of one of the world's pixels
  out vec4 oColour;
  void main() {
    ivec2 c = ivec2(gl_FragCoord.xy) - uBy;
    oColour = texelFetch(uColour, c, 0);
    if (oColour.a > 0.5) return;
    int most = int(ceil(uWide));
    float covered = 0.0; // the outermost pixel only partly, where the line isn't a whole number of them
    for (int y = -most; y <= most; y++) for (int x = -most; x <= most; x++) {
      ivec2 to = c + ivec2(x, y);
      float along = float(abs(x) + abs(y));
      if (along < uWide + 1.0 && to == clamp(to, uFirst, uLast) && texelFetch(uColour, to, 0).a > 0.5) covered = max(covered, min(1.0, uWide + 1.0 - along));
    }
    oColour = vec4(vec3(14.0, 26.0, 26.0) / 255.0 * covered, covered);
  }`;

  const tones = (list) => new Float32Array(list.flatMap((text) => [1, 3, 5].map((i) => parseInt(text.slice(i, i + 2), 16) / 255)));

  class Trees3d {
    constructor(ctx) {
      Object.assign(this, { ctx, gl: ctx.gl, meshes: new Map(), variants: new Map(), clock: 0, state: "off", detail: 0, stats: { drawn: 0, variants: 0, layers: 0 } });
    }

    // Asks for every kind that a map has. Resolves when they can be drawn, or it's known that they can't.
    async load(names) {
      if (this.state === "failed") return false;
      if (this.state === "off") this.compile();
      try {
        await Promise.all(names.filter((name) => !this.meshes.has(name)).map(async (name) => {
          const answer = await fetch(`art/forest/tree-${name}.model`);
          if (!answer.ok) throw new Error(`${answer.status}`);
          this.meshes.set(name, this.take(await new Response(answer.body.pipeThrough(new DecompressionStream("deflate"))).arrayBuffer()));
        }));
        while (this.state === "compiling") {
          await new Promise((resolve) => setTimeout(resolve, 20));
          this.check();
        }
      } catch (error) {
        console.warn("Sátnemátki: the 3D trees didn't load, so their pictures are used:", error); // those missing are asked for again in the next round
      }
      return this.state === "ready";
    }

    compile() {
      const gl = this.gl;
      this.state = "compiling";
      this.programs = [[TREE_VS, window.SATNE_SOFT ? SOFT_FS : TREE_FS], [LINE_VS, window.SATNE_SOFT ? SOFT_EDGE_FS : LINE_FS]].map((sources) => {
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
      this.fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
      gl.flush();
    }

    check() {
      const gl = this.gl;
      if (this.state !== "compiling" || (!gl.isContextLost() && gl.getSyncParameter(this.fence, gl.SYNC_STATUS) !== gl.SIGNALED)) return;
      gl.deleteSync(this.fence);
      if (!this.programs.every((program) => gl.getProgramParameter(program, gl.LINK_STATUS))) {
        this.state = "failed";
        console.error("Sátnemátki: the 3D trees can't be drawn here, so their pictures are used:", this.programs.map((program) => gl.getProgramInfoLog(program)).join(""));
        return;
      }
      [this.at, this.lineAt] = this.programs.map((program) => new Proxy({}, { get: (known, name) => (name in known ? known[name] : (known[name] = gl.getUniformLocation(program, name))) }));
      // The roughness of bark and leaves: chance values, smoothed between by the GPU.
      let seed = 7;
      const chances = Uint8Array.from({ length: 32 ** 3 }, () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) >>> 24));
      gl.activeTexture(gl.TEXTURE3);
      this.noise = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_3D, this.noise);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage3D(gl.TEXTURE_3D, 0, gl.R8, 32, 32, 32, 0, gl.RED, gl.UNSIGNED_BYTE, chances);
      for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_3D, k, gl.LINEAR);
      gl.bindTexture(gl.TEXTURE_3D, null);
      [this.drawing, this.keeping] = [gl.createFramebuffer(), gl.createFramebuffer()];
      this.corners = gl.createVertexArray();
      this.state = "ready";
      this.tidy();
    }

    take(file) {
      const gl = this.gl, { mesh, points, triangles } = window.SatneModels.opened(file, 12, 6);
      mesh.array = gl.createVertexArray();
      gl.bindVertexArray(mesh.array);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
      gl.vertexAttribPointer(0, 3, gl.SHORT, false, 12, 0);
      gl.vertexAttribIPointer(1, 1, gl.UNSIGNED_BYTE, 12, 6);
      gl.vertexAttribPointer(2, 1, gl.UNSIGNED_BYTE, true, 12, 7);
      gl.vertexAttribPointer(3, 4, gl.BYTE, true, 12, 8);
      for (let i = 0; i < 4; i++) gl.enableVertexAttribArray(i);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, triangles, gl.STATIC_DRAW);
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      // Its room on the screen, whichever way it's turned: left and up of its foot, across and down, in the world's pixels.
      const half = Math.ceil(mesh.reach * Math.SQRT2 + EDGE), up = Math.ceil(mesh.top + EDGE + mesh.reach * 0.3), down = Math.ceil(Math.min(6, mesh.reach * 0.72) + EDGE);
      mesh.room = [half, up, half * 2, up + down];
      return mesh;
    }

    // Room for so many pictures, all of one size: that of the largest tree.
    makeRoom(count) {
      const gl = this.gl, rooms = [...this.meshes.values()].map((mesh) => mesh.room);
      this.cellW = Math.ceil(Math.max(...rooms.map((r) => r[2])) * this.detail);
      this.cellH = Math.ceil(Math.max(...rooms.map((r) => r[3])) * this.detail);
      const w = this.cellW * LAYER_ACROSS, h = this.cellH, layers = Math.ceil(count / LAYER_ACROSS);
      if (this.page) gl.deleteTexture(this.page.texture);
      for (const old of [this.colour, this.depth]) if (old) (old === this.depth ? gl.deleteRenderbuffer(old) : gl.deleteTexture(old));
      gl.activeTexture(gl.TEXTURE3);
      const page = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, page);
      gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.RGBA8, w, h, layers);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, k, v);
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, null);
      this.page = { texture: page, w, h };
      this.colour = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, this.colour);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, w, h);
      for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST);
      gl.bindTexture(gl.TEXTURE_2D, null);
      const { Samples, SAMPLES } = window.SatneModels;
      if (SAMPLES) (this.samples ??= new Samples(gl)).room(this.drawing, this.colour, w, h);
      else {
        this.depth = gl.createRenderbuffer();
        gl.bindRenderbuffer(gl.RENDERBUFFER, this.depth);
        gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT16, w, h);
        gl.bindRenderbuffer(gl.RENDERBUFFER, null);
        gl.bindFramebuffer(gl.FRAMEBUFFER, this.drawing);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.colour, 0);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, this.depth);
      }
      const whole = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
      this.places = layers * LAYER_ACROSS;
      this.stats.layers = layers;
      this.free = Array.from({ length: this.places }, (_, i) => this.places - 1 - i);
      for (const variant of this.variants.values()) variant.place = -1;
      return whole;
    }

    // The trees in sight, just before the world is drawn: each { name, turned: 0 to 3 }. detail: the canvas's pixels to one of the world's.
    // still: no wind, so a tree is drawn only once.
    frame(trees, now, detail, still = false) {
      if (this.state !== "ready") return;
      this.clock++;
      const seen = new Set();
      for (const { name, turned } of trees) {
        const mesh = this.meshes.get(name);
        if (!mesh) continue;
        const key = `${name}/${turned}`;
        if (!this.variants.has(key)) {
          const variant = { mesh, turned, place: -1, drawn: 0 }, page = () => this.page;
          const size = (i) => Math.ceil(mesh.room[i] * this.detail), cell = () => variant.place % LAYER_ACROSS * this.cellW;
          variant.room = mesh.room;
          variant.picture = { live: true, get width() { return size(2); }, get height() { return size(3); }, entry: () => ({ tex: page(), layer: Math.floor(variant.place / LAYER_ACROSS), ax: cell(), ay: 0, sx: 0, sy: 0, w: size(2), h: size(3) }) };
          this.variants.set(key, variant);
        }
        const variant = this.variants.get(key);
        variant.seen = this.clock;
        seen.add(variant);
      }
      if (!seen.size) return;
      const waiting = [...seen].filter((v) => v.place < 0).length;
      const idle = [...this.variants.values()].filter((v) => v.place >= 0 && v.seen !== this.clock);
      if (detail !== this.detail || !this.page || waiting > this.free.length + idle.length) {
        this.detail = detail;
        if (!this.makeRoom(Math.max(16, Math.ceil(seen.size * 1.3)))) { this.state = "failed"; this.tidy(); return; }
        idle.length = 0;
      }
      idle.sort((a, b) => a.seen - b.seen);
      const fresh = [];
      for (const variant of seen) {
        if (variant.place >= 0) continue;
        if (!this.free.length) { const gone = idle.shift(); this.free.push(gone.place); gone.place = -1; }
        variant.place = this.free.pop();
        fresh.push(variant);
      }
      const stale = [...seen].filter((v) => !fresh.includes(v) && !(still && v.still)).sort((a, b) => a.drawn - b.drawn).slice(0, Math.max(0, EACH_FRAME - fresh.length));
      const all = [...fresh, ...stale];
      for (let i = 0; i < all.length; i += LAYER_ACROSS) this.paint(all.slice(i, i + LAYER_ACROSS), now, still);
      this.stats.drawn += all.length;
      this.stats.variants = seen.size;
      this.tidy();
    }

    // Up to four at once, side by side, and then each with the dark line round it into its own place.
    paint(ones, now, still) {
      const gl = this.gl, { at, lineAt, cellW, cellH, detail } = this;
      gl.disable(gl.BLEND);
      gl.disable(gl.SCISSOR_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.drawing);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.programs[0]);
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_3D, this.noise);
      gl.uniform1i(at.uNoise, 3);
      ones.forEach((one, i) => {
        const { mesh } = one, kind = KINDS[mesh.kind], angle = one.turned * Math.PI / 2, w = Math.ceil(mesh.room[2] * detail), h = Math.ceil(mesh.room[3] * detail);
        gl.viewport(i * cellW, 0, w, h);
        gl.uniform2f(at.uTurn, Math.sin(angle), Math.cos(angle));
        gl.uniform4f(at.uRoom, mesh.room[0], mesh.room[1], w / detail, h / detail);
        gl.uniform1f(at.uNow, (still ? 0 : now / 1000) + one.turned * 1.7 + mesh.height);
        gl.uniform1f(at.uHeight, mesh.height);
        gl.uniform1i(at.uKind, mesh.kind);
        kind.sent ??= [tones(kind.bark), tones(kind.high ?? kind.bark), tones(kind.leaves)];
        gl.uniform3fv(at["uBark[0]"], kind.sent[0]);
        gl.uniform3fv(at["uHigh[0]"], kind.sent[1]);
        gl.uniform3fv(at["uLeaves[0]"], kind.sent[2]);
        gl.uniform3fv(at.uPaint, kind.paint);
        gl.uniform4fv(at.uRough, kind.rough);
        gl.bindVertexArray(mesh.array);
        gl.drawElements(gl.TRIANGLES, mesh.corners, gl.UNSIGNED_SHORT, 0);
      });
      gl.bindTexture(gl.TEXTURE_3D, null);
      gl.disable(gl.DEPTH_TEST);
      gl.invalidateFramebuffer(gl.FRAMEBUFFER, [gl.DEPTH_ATTACHMENT]);
      this.samples?.gather(ones.length * cellW, cellH);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.keeping);
      gl.useProgram(this.programs[1]);
      gl.bindTexture(gl.TEXTURE_2D, this.colour);
      gl.uniform1i(lineAt.uColour, 3);
      gl.uniform1f(lineAt.uWide, Math.max(1, detail / 2));
      gl.bindVertexArray(this.corners);
      ones.forEach((one, i) => {
        gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, this.page.texture, 0, Math.floor(one.place / LAYER_ACROSS));
        gl.viewport(one.place % LAYER_ACROSS * cellW, 0, cellW, cellH);
        gl.uniform2i(lineAt.uBy, (one.place % LAYER_ACROSS - i) * cellW, 0);
        gl.uniform2i(lineAt.uFirst, i * cellW, 0);
        gl.uniform2i(lineAt.uLast, (i + 1) * cellW - 1, cellH - 1);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        one.drawn = now;
        one.still = still;
      });
      gl.bindTexture(gl.TEXTURE_2D, null);
    }

    // Away from the forest: gives the memory of its pictures back.
    rest() {
      if (!this.page) return;
      const gl = this.gl;
      gl.deleteTexture(this.page.texture);
      gl.deleteTexture(this.colour);
      if (this.depth) gl.deleteRenderbuffer(this.depth);
      this.samples?.away();
      this.page = this.colour = this.depth = null;
      this.variants.clear();
    }

    // A tree as it is now, or null: its picture, and its room round its foot.
    of(name, turned) {
      const one = this.state === "ready" && this.variants.get(`${name}/${turned}`);
      return one && one.place >= 0 && one.seen === this.clock ? one : null;
    }

    tidy() {
      const gl = this.gl;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.bindVertexArray(null);
      gl.useProgram(null);
      gl.activeTexture(gl.TEXTURE0);
    }
  }

  window.makeTrees3d = (ctx) => (ctx.gpu && typeof DecompressionStream === "function" && new URLSearchParams(location.search).get("3d") !== "0" ? new Trees3d(ctx) : null);
})();
