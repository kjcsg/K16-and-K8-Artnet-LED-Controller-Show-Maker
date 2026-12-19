'use strict';
// 3D view of the design: WebGL points for the LEDs, a 2D canvas on top for handles and labels. No external libraries.
const V3 = {
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  mul: (a, k) => [a[0] * k, a[1] * k, a[2] * k], dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  len: (a) => Math.hypot(a[0], a[1], a[2]),
};
// Same rotation order as layout.py: z first, then x, then y
function rotMatrix(deg) {
  const [x, y, z] = (deg || [0, 0, 0]).map((d) => (+d || 0) * Math.PI / 180);
  const cx = Math.cos(x), sx = Math.sin(x), cy = Math.cos(y), sy = Math.sin(y), cz = Math.cos(z), sz = Math.sin(z);
  return [[cy * cz + sy * sx * sz, -cy * sz + sy * sx * cz, sy * cx], [cx * sz, cx * cz, -sx], [-sy * cz + cy * sx * sz, sy * sz + cy * sx * cz, cy * cx]];
}
const rotVec = (R, v) => [V3.dot(R[0], v), V3.dot(R[1], v), V3.dot(R[2], v)];
const unrotVec = (R, v) => [0, 1, 2].map((i) => R[0][i] * v[0] + R[1][i] * v[1] + R[2][i] * v[2]);

const VIEW = {
  cam: { yaw: 0.5, pitch: 0.18, roll: 0, dist: 6, target: [0, 1.5, 0] }, fov: 0.75, flat: false, tool: 'orbit', spin: false,
  n: 0, pos: new Float32Array(0), px: [], shape: [], col: new Float32Array(0), bounds: null, gl: null, dirty: true, grid: true,
  onPick: null, onDrag: null, overlay: null,
};
(function () {
  const cv = $('#cv'), ov = $('#ov'), octx = ov.getContext('2d');
  const gl = cv.getContext('webgl', { antialias: true, alpha: false, preserveDrawingBuffer: true });
  const C = VIEW.cam;
  let prog, lineProg, bufPos, bufCol, bufLine, lineCount = 0, W = 1, H = 1, dpr = 1, M = null;

  function shader(vs, fs) {
    const p = gl.createProgram();
    for (const [t, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    return p;
  }
  if (gl) {
    prog = shader(`attribute vec3 pos; attribute vec3 col; uniform mat4 m; uniform float size, lo, hi; uniform mediump float glow; varying vec3 c;
      void main() { gl_Position = m * vec4(pos, 1.0); c = col; float b = max(c.r, max(c.g, c.b));
        gl_PointSize = clamp(size / gl_Position.w, lo, hi) * (glow > 0.5 ? (b > 0.0 ? 5.0 : 0.0) : 1.0); }`,
    `precision mediump float; varying vec3 c; uniform float glow;
      void main() { float d = length(gl_PointCoord - 0.5) * 2.0; if (d > 1.0) discard;
        if (glow > 0.5) { float a = (1.0 - d); gl_FragColor = vec4(c * a * a * 0.42, 1.0); }
        else { vec3 k = max(c, vec3(0.13, 0.145, 0.165)); gl_FragColor = vec4(mix(k, min(k * 1.5, vec3(1.0)), 1.0 - d), 1.0); } }`);
    lineProg = shader('attribute vec3 pos; uniform mat4 m; void main() { gl_Position = m * vec4(pos, 1.0); }',
      'precision mediump float; uniform vec4 c; void main() { gl_FragColor = c; }');
    bufPos = gl.createBuffer(); bufCol = gl.createBuffer(); bufLine = gl.createBuffer();
    const g = [];
    for (let i = -10; i <= 10; i++) g.push(i, 0, -10, i, 0, 10, -10, 0, i, 10, 0, i);
    lineCount = g.length / 3;
    gl.bindBuffer(gl.ARRAY_BUFFER, bufLine); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(g), gl.STATIC_DRAW);
  }

  // ---- camera. Axes: right, up, back (towards the eye)
  function axes() {
    const cy = Math.cos(C.yaw), sy = Math.sin(C.yaw), cp = Math.cos(C.pitch), sp = Math.sin(C.pitch);
    const back = [sy * cp, sp, cy * cp], r0 = [cy, 0, -sy], u0 = [-sy * sp, cp, -cy * sp];
    const cr = Math.cos(C.roll), sr = Math.sin(C.roll);
    return { back, right: V3.add(V3.mul(r0, cr), V3.mul(u0, sr)), up: V3.add(V3.mul(u0, cr), V3.mul(r0, -sr)) };
  }
  function matrix() {
    const { right: r, up: u, back: b } = axes(), eye = V3.add(C.target, V3.mul(b, C.dist));
    const f = 1 / Math.tan(VIEW.fov / 2), asp = W / H, near = Math.max(0.01, C.dist / 100), far = C.dist * 4 + 400;
    const row = (a, k) => [a[0] * k, a[1] * k, a[2] * k, -V3.dot(a, eye) * k];
    const x = row(r, f / asp), y = row(u, f), z = row(b, 1);             // z: view-space depth (negative in front)
    let zc, w;
    if (VIEW.flat) { zc = z.map((v) => -v * 2 / (2 * far)); zc[3] -= 0; w = [0, 0, 0, C.dist]; zc = zc.map((v) => v * C.dist); }
    else { const A = -(far + near) / (far - near), B = -2 * far * near / (far - near); zc = z.map((v) => v * A); zc[3] += B; w = z.map((v) => -v); }
    M = [x, y, zc, w];
    return M;
  }
  VIEW.axes = axes;
  VIEW.project = (p) => {                                  // -> [css x, css y, depth] or null when behind the eye
    const q = M || matrix(), d = (m) => m[0] * p[0] + m[1] * p[1] + m[2] * p[2] + m[3], w = d(q[3]);
    if (w <= 0.001) return null;
    return [(d(q[0]) / w + 1) / 2 * W / dpr, (1 - d(q[1]) / w) / 2 * H / dpr, w];
  };
  VIEW.perPixel = (depth) => 2 * Math.tan(VIEW.fov / 2) * (VIEW.flat ? C.dist : depth) / (H / dpr);       // metres per css pixel
  VIEW.ray = (x, y) => {                                   // css pixel -> { from, dir }
    const a = axes(), t = Math.tan(VIEW.fov / 2), nx = (x / (W / dpr) * 2 - 1) * t * W / H, ny = (1 - y / (H / dpr) * 2) * t;
    const eye = V3.add(C.target, V3.mul(a.back, C.dist));
    const side = V3.add(V3.mul(a.right, nx), V3.mul(a.up, ny));
    if (VIEW.flat) return { from: V3.add(eye, V3.mul(side, C.dist)), dir: V3.mul(a.back, -1) };
    return { from: eye, dir: V3.sub(side, a.back) };
  };
  VIEW.facing = () => { const b = axes().back.map(Math.abs); return b.indexOf(Math.max(...b)); };    // world axis the camera looks along
  VIEW.onPlane = (x, y, axis, at) => {                     // where the mouse meets the plane "axis = at"
    const r = VIEW.ray(x, y);
    if (Math.abs(r.dir[axis]) < 1e-6) return null;
    const k = (at - r.from[axis]) / r.dir[axis];
    return k > 0 || VIEW.flat ? V3.add(r.from, V3.mul(r.dir, k)) : null;
  };

  // ---- data
  VIEW.setLeds = (pos, px, shape) => {
    VIEW.pos = new Float32Array(pos); VIEW.px = px; VIEW.shape = shape; VIEW.n = px.length; VIEW.col = new Float32Array(VIEW.n * 3);
    const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    for (let i = 0; i < pos.length; i++) { const a = i % 3; if (pos[i] < lo[a]) lo[a] = pos[i]; if (pos[i] > hi[a]) hi[a] = pos[i]; }
    VIEW.bounds = VIEW.n ? { lo, hi } : null;
    if (gl) { gl.bindBuffer(gl.ARRAY_BUFFER, bufPos); gl.bufferData(gl.ARRAY_BUFFER, VIEW.pos, gl.STATIC_DRAW); }
    VIEW.dirty = true;
  };
  VIEW.setFrame = (frame) => {                             // frame: RGBW bytes per pixel, or null for all off
    const c = VIEW.col, px = VIEW.px;
    if (!frame) c.fill(0);
    else for (let i = 0, j = 0; i < VIEW.n; i++, j += 3) {
      const o = px[i] * 4, w = frame[o + 3];
      c[j] = (frame[o] + w) / 255; c[j + 1] = (frame[o + 1] + w * 0.92) / 255; c[j + 2] = (frame[o + 2] + w * 0.8) / 255;
    }
    VIEW.dirty = true;
  };
  VIEW.setShapeColors = (fn) => {                          // fn(shape index) -> [r, g, b] 0-1
    const k = new Map(), c = VIEW.col;
    for (let i = 0; i < VIEW.n; i++) { const s = VIEW.shape[i]; if (!k.has(s)) k.set(s, fn(s)); const v = k.get(s); c[i * 3] = v[0]; c[i * 3 + 1] = v[1]; c[i * 3 + 2] = v[2]; }
    VIEW.dirty = true;
  };

  // ---- drawing
  VIEW.draw = () => {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    const r = cv.getBoundingClientRect(), w = Math.max(50, Math.round(r.width * dpr)), h = Math.max(50, Math.round(r.height * dpr));
    if (cv.width !== w || cv.height !== h) { cv.width = ov.width = w; cv.height = ov.height = h; VIEW.dirty = true; }
    if (!VIEW.dirty) return;
    VIEW.dirty = false; W = w; H = h;
    const m = matrix();
    if (gl) {
      const mat = new Float32Array(16);
      for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) mat[j * 4 + i] = m[i][j];
      gl.viewport(0, 0, W, H); gl.clearColor(0.016, 0.02, 0.03, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.disable(gl.DEPTH_TEST); gl.enable(gl.BLEND);
      if (VIEW.grid) {
        gl.useProgram(lineProg); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.uniformMatrix4fv(gl.getUniformLocation(lineProg, 'm'), false, mat); gl.uniform4f(gl.getUniformLocation(lineProg, 'c'), 0.35, 0.45, 0.6, 0.16);
        const a = gl.getAttribLocation(lineProg, 'pos'); gl.bindBuffer(gl.ARRAY_BUFFER, bufLine); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 3, gl.FLOAT, false, 0, 0);
        gl.drawArrays(gl.LINES, 0, lineCount);
      }
      if (VIEW.n) {
        gl.useProgram(prog);
        const u = (k) => gl.getUniformLocation(prog, k), ap = gl.getAttribLocation(prog, 'pos'), ac = gl.getAttribLocation(prog, 'col');
        gl.uniformMatrix4fv(u('m'), false, mat);
        gl.uniform1f(u('size'), 0.02 * H / (2 * Math.tan(VIEW.fov / 2)) * 2); gl.uniform1f(u('lo'), 2.2 * dpr); gl.uniform1f(u('hi'), 14 * dpr);
        gl.bindBuffer(gl.ARRAY_BUFFER, bufPos); gl.enableVertexAttribArray(ap); gl.vertexAttribPointer(ap, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, bufCol); gl.bufferData(gl.ARRAY_BUFFER, VIEW.col, gl.DYNAMIC_DRAW); gl.enableVertexAttribArray(ac); gl.vertexAttribPointer(ac, 3, gl.FLOAT, false, 0, 0);
        gl.blendFunc(gl.ONE, gl.ONE); gl.uniform1f(u('glow'), 1); gl.drawArrays(gl.POINTS, 0, VIEW.n);
        gl.enable(gl.DEPTH_TEST); gl.blendFunc(gl.ONE, gl.ZERO); gl.uniform1f(u('glow'), 0); gl.drawArrays(gl.POINTS, 0, VIEW.n);
      }
    }
    octx.setTransform(dpr, 0, 0, dpr, 0, 0); octx.clearRect(0, 0, W / dpr, H / dpr);
    if (!gl) {                                             // browsers without WebGL: plain dots
      octx.fillStyle = '#000'; octx.fillRect(0, 0, W / dpr, H / dpr);
      for (let i = 0; i < VIEW.n; i++) {
        const p = VIEW.project([VIEW.pos[i * 3], VIEW.pos[i * 3 + 1], VIEW.pos[i * 3 + 2]]); if (!p) continue;
        octx.fillStyle = `rgb(${[0, 1, 2].map((k) => Math.min(255, Math.max(33, VIEW.col[i * 3 + k] * 255))).join()})`; octx.fillRect(p[0] - 1, p[1] - 1, 2.5, 2.5);
      }
    }
    if (VIEW.overlay) VIEW.overlay(octx, W / dpr, H / dpr);
  };

  // ---- moving the camera
  const touch = () => { VIEW.dirty = true; };
  VIEW.orbit = (dx, dy) => { const s = Math.cos(C.pitch) < 0 ? -1 : 1; C.yaw -= dx * 0.008 * s; C.pitch += dy * 0.008; touch(); };
  VIEW.pan = (dx, dy) => { const a = axes(), k = VIEW.perPixel(C.dist); C.target = V3.add(C.target, V3.add(V3.mul(a.right, -dx * k), V3.mul(a.up, dy * k))); touch(); };
  VIEW.zoom = (f, x, y) => {                               // f < 1 zooms in, towards the mouse when x, y are given
    const d = Math.min(400, Math.max(0.05, C.dist * f)), real = d / C.dist;
    if (x !== undefined) { const k = VIEW.perPixel(C.dist) * (1 - real), a = axes(); C.target = V3.add(C.target, V3.add(V3.mul(a.right, (x - W / dpr / 2) * k), V3.mul(a.up, (H / dpr / 2 - y) * k))); }
    C.dist = d; touch();
  };
  VIEW.roll = (a) => { C.roll += a; touch(); };
  VIEW.move = (right, up, ahead) => { const a = axes(), k = C.dist * 0.05; C.target = V3.add(C.target, V3.add(V3.add(V3.mul(a.right, right * k), V3.mul(a.up, up * k)), V3.mul(a.back, -ahead * k))); touch(); };
  VIEW.fit = (bounds) => {
    const b = bounds || VIEW.bounds;
    if (!b) { C.target = [0, 1, 0]; C.dist = 6; touch(); return; }
    C.target = b.lo.map((v, i) => (v + b.hi[i]) / 2);
    const a = axes(), r = cv.getBoundingClientRect(), asp = Math.max(0.3, r.width / Math.max(r.height, 1)), t = Math.tan(VIEW.fov / 2);
    let d = 0.3;
    for (let i = 0; i < 8; i++) {
      const p = V3.sub([0, 1, 2].map((k) => (i >> k & 1 ? b.hi : b.lo)[k]), C.target), z = VIEW.flat ? 0 : V3.dot(p, a.back);
      d = Math.max(d, z + Math.abs(V3.dot(p, a.right)) / (t * asp), z + Math.abs(V3.dot(p, a.up)) / t);
    }
    C.dist = d * 1.12; touch();
  };
  VIEW.look = (name) => {
    const v = { front: [0, 0], back: [Math.PI, 0], left: [-Math.PI / 2, 0], right: [Math.PI / 2, 0], top: [0, Math.PI / 2 - 1e-4], '3d': [0.5, 0.18] }[name];
    if (v) { [C.yaw, C.pitch] = v; C.roll = 0; VIEW.fit(); }
  };

  // ---- mouse, touch and keys
  const pts = new Map();
  let act = null, moved = 0, two = null;
  const at = (e) => { const r = ov.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  ov.addEventListener('contextmenu', (e) => e.preventDefault());
  ov.addEventListener('pointerdown', (e) => {
    ov.focus({ preventScroll: true }); ov.setPointerCapture(e.pointerId);
    pts.set(e.pointerId, at(e)); moved = 0;
    if (pts.size === 2) { if (act === 'edit' && VIEW.onDrag) VIEW.onDrag('end'); act = 'two'; two = null; return; }
    const [x, y] = at(e);
    if (e.button === 1 || e.button === 2 || e.shiftKey) act = 'pan';
    else if (e.altKey) act = 'roll';
    else if (VIEW.onDrag && VIEW.onDrag('start', x, y, e)) act = 'edit';
    else act = VIEW.tool;
    e.preventDefault();
  });
  ov.addEventListener('pointermove', (e) => {
    const p = at(e), o = pts.get(e.pointerId);
    if (!o) { if (VIEW.onDrag) VIEW.onDrag('hover', p[0], p[1], e); return; }
    const dx = p[0] - o[0], dy = p[1] - o[1];
    moved += Math.abs(dx) + Math.abs(dy);
    pts.set(e.pointerId, p);
    if (act === 'two' && pts.size >= 2) {
      const [a, b] = [...pts.values()], s = { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: Math.hypot(a[0] - b[0], a[1] - b[1]), r: Math.atan2(b[1] - a[1], b[0] - a[0]) };
      if (two) { VIEW.pan(s.x - two.x, s.y - two.y); VIEW.zoom(two.d / Math.max(s.d, 1), s.x, s.y); let t = s.r - two.r; if (Math.abs(t) > 3) t = 0; VIEW.roll(t); }
      two = s;
    } else if (moved > 3) {
      if (act === 'orbit') VIEW.orbit(dx, dy); else if (act === 'pan') VIEW.pan(dx, dy); else if (act === 'zoom') VIEW.zoom(Math.exp(dy * 0.008));
      else if (act === 'roll') VIEW.roll(-dx * 0.008); else if (act === 'edit') VIEW.onDrag('move', p[0], p[1], e);
    }
  });
  const up = (e) => {
    if (!pts.delete(e.pointerId)) return;
    const p = at(e);
    if (act === 'edit') VIEW.onDrag('end', p[0], p[1], e);
    else if (moved <= 3 && e.type === 'pointerup' && e.button === 0 && act !== 'two' && VIEW.onPick) VIEW.onPick(p[0], p[1], e);
    if (!pts.size) act = null;
  };
  ov.addEventListener('pointerup', up); ov.addEventListener('pointercancel', up);
  ov.addEventListener('wheel', (e) => { e.preventDefault(); const [x, y] = at(e); VIEW.zoom(Math.exp(Math.max(-60, Math.min(60, e.deltaY * (e.deltaMode ? 20 : 1))) * 0.003), x, y); }, { passive: false });
  ov.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey) return;
    const k = e.key.toLowerCase(), s = e.shiftKey;
    const map = { arrowleft: () => (s ? VIEW.pan(40, 0) : VIEW.orbit(20, 0)), arrowright: () => (s ? VIEW.pan(-40, 0) : VIEW.orbit(-20, 0)),
      arrowup: () => (s ? VIEW.pan(0, 40) : VIEW.orbit(0, 20)), arrowdown: () => (s ? VIEW.pan(0, -40) : VIEW.orbit(0, -20)),
      '+': () => VIEW.zoom(0.88), '=': () => VIEW.zoom(0.88), '-': () => VIEW.zoom(1.14), q: () => VIEW.roll(-0.08), e: () => VIEW.roll(0.08),
      w: () => VIEW.move(0, 0, 1), s: () => VIEW.move(0, 0, -1), a: () => VIEW.move(-1, 0, 0), d: () => VIEW.move(1, 0, 0), f: () => VIEW.fit(),
      1: () => VIEW.look('front'), 2: () => VIEW.look('right'), 3: () => VIEW.look('top'), 4: () => VIEW.look('3d') };
    if (map[k]) { e.preventDefault(); map[k](); }
  });
  VIEW.pick = (x, y) => {                                  // shape index under the mouse, or -1
    let best = 14 * 14, hit = -1;
    for (let i = 0; i < VIEW.n; i++) {
      const p = VIEW.project([VIEW.pos[i * 3], VIEW.pos[i * 3 + 1], VIEW.pos[i * 3 + 2]]); if (!p) continue;
      const d = (p[0] - x) ** 2 + (p[1] - y) ** 2;
      if (d < best) { best = d; hit = i; }
    }
    VIEW.hitLed = hit;
    return hit < 0 ? -1 : VIEW.shape[hit];
  };
})();
