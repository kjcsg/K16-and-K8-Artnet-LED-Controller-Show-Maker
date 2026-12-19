'use strict';
// The clip designer: motion builder (assisted), paint by hand (fully manual), and imported pictures.
// It works on the 3D view: pieces and pictures have handles there, and painting is done straight on the lights.
let STU = null;                                   // { prog, i, clip, area, px, piece, frame, ... } while a clip is open
const STUDIO_NAMES = { motion: ['Motion builder', 'assisted'], paint: ['Paint by hand', 'fully manual'], picture: ['Picture, GIF or video', 'import and place'] };
const PIECES = { ball: 'Ball', ring: 'Ring', band: 'Band', stripes: 'Stripes', box: 'Bar', sparkle: 'Sparkles', fill: 'Background colour' };
const BRUSH = { color: [255, 0, 0, 0], size: 14, unit: 'light', mode: 'paint', front: true };
const isStudio = (c) => !!c && !!CAT[c.effect] && !!CAT[c.effect].studio;

function sceneOf(p, i) { let a = i; while (a > 0 && p.clips[a].over) a--; let b = a + 1; while (b < p.clips.length && p.clips[b].over) b++; return [a, b]; }
// What the preview and the live output play: the whole program, or just the part being designed
function previewProgram() {
  const p = show && show.programs[selProg];
  if (!p || !STU) return p;
  const [a, b] = sceneOf(p, STU.i), dur = p.clips[a].duration;
  if (STU.alone) return { name: p.name, clips: [{ ...STU.clip, over: false, duration: dur, fade: 0 }] };
  return { name: p.name, clips: p.clips.slice(a, b).map((c, k) => (k ? c : { ...c, fade: 0, over: false })) };
}
const stuDur = () => { const p = show.programs[STU.prog]; return +p.clips[sceneOf(p, STU.i)[0]].duration || 1; };
const stuTime = () => Math.floor(PV.pos) / show.tree.fps;
const stuPaints = () => !!STU && STU.clip.effect === 'paint' && !PV.playing;      // the painted frame is shown as it is, without the server
function setPlaying(on) { PV.playing = on; $('#playBtn').textContent = on ? '⏸' : '▶'; PV.shown = -1; if (on && STU && STU.clip.effect === 'paint') PV.frame = null; liveUpdate(); }
function seek(t) { PV.pos = Math.max(0, Math.min(PV.total - 1, Math.round(t * show.tree.fps))); PV.frame = null; PV.shown = -1; ensureChunks(); liveUpdate(); }

async function openStudio(i) {
  const clip = show.programs[selProg].clips[i];
  clip.params = Object.assign(defaults(clip.effect), clip.params || {});
  STU = { prog: selProg, i, clip, area: null, px: null, piece: 0, frame: 0, alone: false };
  document.body.dataset.studio = clip.effect;
  VIEW.tool = clip.effect === 'paint' ? 'paint' : 'orbit'; VIEW.spin = false;
  PV.pos = 0; setPlaying(false); viewButtons(); renderEditor(); invalidatePreview();
  await stuArea(); stuLook();
  if (clip.effect === 'picture' && !clip.params.media) listMedia();
}
function closeStudio() {
  if (!STU) return;
  const i = STU.i; STU = null; delete document.body.dataset.studio;
  VIEW.tool = 'orbit'; viewButtons(); selClip = i; PV.pos = 0; setPlaying(true); renderEditor(); invalidatePreview(); liveUpdate();
}
function studioSync() {                            // after undo, switching shows or programs, or changing the layout
  if (!STU) return;
  const p = show.programs[STU.prog], c = p && p.clips[STU.i];
  if (STU.prog !== selProg || !c || c.effect !== STU.clip.effect || mode !== 'animate') { closeStudio(); return; }
  if (c !== STU.clip) { STU.clip = c; c.params = Object.assign(defaults(c.effect), c.params || {}); }
  if (STU.frame >= (c.params.frames || []).length) STU.frame = 0;
  stuArea();
}
async function stuArea() {
  const s = STU; if (!s) return;
  try { const r = await api('POST', '/api/area', { tree: show.tree, layout: show.layout, clip: { effect: s.clip.effect, targets: s.clip.targets, part: s.clip.part, params: { view: s.clip.params.view, each: s.clip.params.each } } });
    if (STU !== s) return; s.area = r.area; s.px = new Set(r.px); } catch (_) { return; }
  if (stuPaints()) showPaint();
  VIEW.dirty = true;
}
function stuLook() { const v = STU.clip.params.view; VIEW.look({ side: 'right', top: 'top' }[v] || 'front'); if (v === 'around') { VIEW.cam.pitch = 0.12; VIEW.dirty = true; } }
function stuChanged() { changed(); drawBar(); VIEW.dirty = true; }
// One frame straight from the server while something is being dragged
let peeking = false, peekAgain = false;
async function peek() {
  if (peeking) { peekAgain = true; return; }
  peeking = true;
  try { const r = await fetch('/api/render', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ tree: show.tree, layout: show.layout, program: previewProgram(), start: Math.floor(PV.pos), count: 1 }) });
    if (r.ok && STU) VIEW.setFrame(new Uint8Array(await r.arrayBuffer())); } catch (_) { /* the next one will do */ }
  peeking = false;
  if (peekAgain) { peekAgain = false; peek(); }
}

// ------------------------------------------------------------------ the flat area in the 3D view. fx, fy are fractions of it
function toArea3(fx, fy) {
  const a = STU.area, m = a.mid, x = (fx - 0.5) * a.w, y = (fy - 0.5) * a.h;
  if (a.view === 'side') return [m[0], m[1] + y, m[2] - x];
  if (a.view === 'top') return [m[0] + x, m[1], m[2] - y];
  if (a.view === 'around') { const g = (fx - 0.5) * 2 * Math.PI; return [m[0] + a.radius * Math.sin(g), m[1] + y, m[2] + a.radius * Math.cos(g)]; }
  return [m[0] + x, m[1] + y, m[2]];
}
function fromScreen(x, y) {
  const a = STU.area, m = a.mid; let p;
  if (a.view === 'around') {
    const r = VIEW.ray(x, y), ox = r.from[0] - m[0], oz = r.from[2] - m[2], dx = r.dir[0], dz = r.dir[2];
    const A = dx * dx + dz * dz, B = ox * dx + oz * dz, D = B * B - A * (ox * ox + oz * oz - a.radius * a.radius);
    const k = (-B - Math.sqrt(Math.max(D, 0))) / Math.max(A, 1e-9); p = V3.add(r.from, V3.mul(r.dir, k));
    return [Math.atan2(p[0] - m[0], p[2] - m[2]) / (2 * Math.PI) + 0.5, (p[1] - m[1]) / a.h + 0.5];
  }
  const ax = { side: 0, top: 1 }[a.view] ?? 2; p = VIEW.onPlane(x, y, ax, m[ax]); if (!p) return null;
  return [(a.view === 'side' ? m[2] - p[2] : p[0] - m[0]) / a.w + 0.5, (a.view === 'top' ? m[2] - p[2] : p[1] - m[1]) / a.h + 0.5];
}

// ------------------------------------------------------------------ motion builder: keys in time
const num0 = (v, d) => (Number.isFinite(+v) && v !== null && v !== '' ? +v : d);
const keyFill = (k) => ({ t: num0(k.t, 0), x: num0(k.x, 0.5), y: num0(k.y, 0.5), size: num0(k.size, 0.2), turn: num0(k.turn, 0), bright: num0(k.bright, 1), color: k.color || [255, 255, 255, 0] });
function localTime(q, t) {
  const L = q.keys[q.keys.length - 1].t;
  if (L <= 0) return 0;
  if (q.loop === 'repeat') return t % L;
  if (q.loop === 'bounce') { const u = t % (2 * L); return u > L ? 2 * L - u : u; }
  return t;
}
function pieceAt(q, t) {                           // same sums as studio.py
  const K = q.keys.map(keyFill).sort((a, b) => a.t - b.t), L = K[K.length - 1].t, u = Math.min(localTime({ keys: K, loop: q.loop }, t), L);
  let j = 0; while (j < K.length - 1 && K[j + 1].t <= u) j++;
  const a = K[j], b = K[Math.min(j + 1, K.length - 1)], gap = b.t - a.t; let f = gap > 0 ? Math.max(0, Math.min(1, (u - a.t) / gap)) : 0;
  if (q.ease === 'jump') f = 0; else if ((q.ease || 'smooth') === 'smooth') f = f * f * (3 - 2 * f);
  const o = {}; for (const n of ['x', 'y', 'size', 'turn', 'bright']) o[n] = a[n] * (1 - f) + b[n] * f;
  o.color = a.color.map((v, i) => Math.round(v * (1 - f) + b.color[i] * f)); return o;
}
// The key at the current time. Changing a piece between two keys makes a new key there.
function keyHere(q, make) {
  const t = +localTime(q, stuTime()).toFixed(2);
  if (q.keys.length === 1 && !STU.newKey) return q.keys[0];                         // a piece with one key stays put
  let k = q.keys.find((x) => Math.abs(x.t - t) < 0.06);
  if (!k && make) { k = Object.assign({ t }, pieceAt(q, stuTime())); q.keys.push(k); q.keys.sort((a, b) => a.t - b.t); drawBar(); }
  return k;
}
const curPiece = () => STU && STU.clip.effect === 'motion' && STU.clip.params.pieces[STU.piece];
function newPiece(type) {
  const n = STU.clip.params.pieces.length, color = [[255, 0, 0, 0], [0, 255, 0, 0], [255, 255, 255, 0], [0, 80, 255, 0], [255, 140, 0, 0]][n % 5], a = STU.area || { w: 1, h: 1 }, D = Math.max(a.w, a.h);
  const k = (t, o) => Object.assign({ t, x: 0.5, y: 0.5, size: 0.15, turn: 0, bright: 1, color: color.slice() }, o);
  const q = { type, name: PIECES[type], loop: 'repeat', ease: 'steady', soft: 0.3, trail: 0, thick: 0.08, gap: 0.3, length: 0.4, rate: 2, density: 0.4, keys: [] };
  if (type === 'ball') { q.keys = [k(0, { x: 0.1 }), k(2, { x: 0.9 })]; q.loop = 'bounce'; q.ease = 'smooth'; }
  else if (type === 'ring') q.keys = [k(0, { size: 0.02 }), k(2, { size: 0.7, bright: 0 })];
  else if (type === 'band') q.keys = [k(0, { y: -0.1 }), k(2, { y: 1.1 })];
  else if (type === 'stripes') q.keys = [k(0, { y: 0.5 }), k(2, { y: 0.5 + 0.3 * D / a.h })];
  else if (type === 'box') q.keys = [k(0, { size: 0.08 }), k(4, { size: 0.08, turn: 360 })];
  else if (type === 'sparkle') q.keys = [k(0, { size: 0.7, color: [255, 255, 255, 0] })];
  else q.keys = [k(0, { color: [0, 0, 90, 0] })];
  return q;
}
function outline(o, q) {                           // pieces and pictures as lines in area fractions
  const a = STU.area, D = Math.max(a.w, a.h), g = (o.turn || 0) * Math.PI / 180, c = Math.cos(g), s = Math.sin(g);
  const at = (u, v) => [o.x + (u * c - v * s) / a.w, o.y + (u * s + v * c) / a.h], S = (o.size || 0) * D, out = { lines: [], handles: [] };
  const line = (...p) => { const r = []; for (let i = 0; i < p.length - 1; i++) for (let j = 0; j < 12; j++) r.push(at(p[i][0] + (p[i + 1][0] - p[i][0]) * j / 12, p[i][1] + (p[i + 1][1] - p[i][1]) * j / 12)); r.push(at(...p[p.length - 1])); out.lines.push(r); };
  const hand = (kind, u, v) => out.handles.push({ kind, at: at(u, v) });
  if (!q) { const w = o.w * a.w / 2, h = w * o.ratio; line([-w, -h], [w, -h], [w, h], [-w, h], [-w, -h]); line([0, h], [0, h + 0.1 * D]); hand('move', 0, 0); for (const [x, y] of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) hand('w', w * x, h * y); hand('turn', 0, h + 0.1 * D); out.hit = (u, v) => Math.abs(u) < w && Math.abs(v) < h; }
  else if (q.type === 'fill') out.hit = () => false;
  else if (q.type === 'ball' || q.type === 'ring' || q.type === 'sparkle') { const r = []; for (let i = 0; i <= 48; i++) r.push([o.x + S * Math.cos(i * Math.PI / 24) / a.w, o.y + S * Math.sin(i * Math.PI / 24) / a.h]); out.lines.push(r); hand('move', 0, 0); hand('size', S, 0); out.hit = (u, v) => Math.hypot(u, v) < S; }
  else {
    const L = q.type === 'box' ? (q.length || 0.4) * D / 2 : 0.75 * D; hand('move', 0, 0);
    if (q.type === 'box') line([-L, -S / 2], [L, -S / 2], [L, S / 2], [-L, S / 2], [-L, -S / 2]); else { line([-L, -S / 2], [L, -S / 2]); line([-L, S / 2], [L, S / 2]); }
    hand('size', 0, S / 2); hand('turn', q.type === 'box' ? L + 0.1 * D : 0.4 * D, 0); if (q.type === 'box') hand('length', L, 0);
    out.hit = (u, v) => Math.abs(v) < Math.max(S / 2, 0.02 * D) && Math.abs(u) < L;
  }
  return out;
}
function stuThing() {                              // the piece or picture with handles: [its place, the piece]
  if (!STU || !STU.area) return null;
  if (STU.clip.effect === 'motion') { const q = curPiece(); return q ? [pieceAt(q, stuTime()), q] : null; }
  if (STU.clip.effect === 'picture' && STU.clip.params.media && STU.media) {
    const p = STU.clip.params, t = stuTime(); return [{ x: p.x + p.vx * t, y: p.y + p.vy * t, w: p.w, turn: p.turn, ratio: STU.media.h / STU.media.w * p.stretch }, null];
  }
  return null;
}
const HAND = { move: '#fff', size: '#ffd166', w: '#ffd166', length: '#ffd166', turn: '#6ba8ff' };
function stuOverlay(c) {
  if (!STU || mode !== 'animate') return;
  const path = (r) => { c.beginPath(); let up = true; for (const f of r) { const q = VIEW.project(toArea3(...f)); if (!q) { up = true; continue; } if (up) c.moveTo(q[0], q[1]); else c.lineTo(q[0], q[1]); up = false; } c.stroke(); };
  if (STU.clip.effect === 'paint') {
    if (STU.mouse && VIEW.tool === 'paint' && !PV.playing) { c.strokeStyle = '#fff'; c.lineWidth = 1; c.beginPath(); c.arc(STU.mouse[0], STU.mouse[1], BRUSH.unit === 'light' ? BRUSH.size : 6, 0, 7); c.stroke(); }
    return;
  }
  if (!STU.area) return;
  c.strokeStyle = 'rgba(120,160,210,.35)'; c.lineWidth = 1; c.setLineDash([4, 4]); const e = []; for (const [p, q] of [[[0, 0], [1, 0]], [[1, 0], [1, 1]], [[1, 1], [0, 1]], [[0, 1], [0, 0]]]) for (let i = 0; i < 16; i++) e.push([p[0] + (q[0] - p[0]) * i / 16, p[1] + (q[1] - p[1]) * i / 16]); e.push([0, 0]); path(e);
  const th = stuThing(); if (!th) { c.setLineDash([]); return; }
  const [o, q] = th;
  if (q && q.keys.length > 1 && q.type !== 'fill') {                      // where it goes
    c.strokeStyle = 'rgba(255,255,255,.4)'; const r = [], L = q.keys[q.keys.length - 1].t; for (let i = 0; i <= 60; i++) { const s = pieceAt({ ...q, loop: 'once' }, L * i / 60); r.push([s.x, s.y]); } path(r); c.setLineDash([]);
    for (const k of q.keys) { const s = VIEW.project(toArea3(k.x, k.y)); if (s) { c.fillStyle = 'rgba(255,255,255,.6)'; c.fillRect(s[0] - 2.5, s[1] - 2.5, 5, 5); } }
  }
  c.setLineDash([]); const g = outline(o, q); c.strokeStyle = 'rgba(255,255,255,.85)'; c.lineWidth = 1.5; g.lines.forEach(path);
  for (const h of g.handles) { const s = VIEW.project(toArea3(...h.at)); if (!s) continue; c.fillStyle = HAND[h.kind]; c.strokeStyle = '#000'; c.lineWidth = 1; c.beginPath(); c.arc(s[0], s[1], 6, 0, 7); c.fill(); c.stroke(); }
}
function stuGrab(x, y) {
  const th = stuThing(); if (!th) return null;
  const g = outline(...th); let best = null, bd = 14;
  for (const h of g.handles) { const s = VIEW.project(toArea3(...h.at)); if (!s) continue; const d = Math.hypot(s[0] - x, s[1] - y) - (h.kind === 'move' ? 0 : 2); if (d < bd) { bd = d; best = h.kind; } }
  if (best) return best;
  const f = fromScreen(x, y); if (!f) return null;
  const [u, v] = areaLocal(f, th[0]); return g.hit(u, v) ? 'move' : null;
}
function areaLocal(f, o) {
  const a = STU.area; let dx = f[0] - o.x; if (a.view === 'around') dx = ((dx + 0.5) % 1 + 1) % 1 - 0.5;
  const x = dx * a.w, y = (f[1] - o.y) * a.h, g = (o.turn || 0) * Math.PI / 180; return [x * Math.cos(g) + y * Math.sin(g), -x * Math.sin(g) + y * Math.cos(g), x, y];
}
let sdrag = null;
function stuDrag(phase, x, y) {
  if (STU.clip.effect === 'paint') return paintDrag(phase, x, y);
  if (phase === 'hover') { $('#ov').style.cursor = STU.area && stuGrab(x, y) ? 'grab' : 'default'; return false; }
  if (phase === 'start') {
    if (!STU.area || VIEW.tool !== 'orbit') return false;
    const kind = stuGrab(x, y); if (!kind) return false;
    if (PV.playing) setPlaying(false);
    const f = fromScreen(x, y), o = stuThing()[0]; if (!f) return false;
    sdrag = { kind, f, o, ang: Math.atan2(areaLocal(f, o)[3], areaLocal(f, o)[2]), moved: false }; return true;
  }
  if (!sdrag) return false;
  if (phase === 'move') {
    const f = fromScreen(x, y); if (!f) return true;
    const q = curPiece(), p = STU.clip.params, a = STU.area, D = Math.max(a.w, a.h), [u, v, ax, ay] = areaLocal(f, sdrag.o), r3 = (n) => +n.toFixed(4);
    const to = q ? keyHere(q, true) : p, o = sdrag.o; sdrag.moved = true;
    if (sdrag.kind === 'move') {
      let dx = f[0] - sdrag.f[0]; if (a.view === 'around') dx = ((dx + 0.5) % 1 + 1) % 1 - 0.5;
      to.x = r3(o.x + dx - (q ? 0 : p.vx * stuTime())); to.y = r3(o.y + f[1] - sdrag.f[1] - (q ? 0 : p.vy * stuTime()));
    } else if (sdrag.kind === 'size') to.size = r3(Math.max(0.005, (['ball', 'ring', 'sparkle'].includes(q.type) ? Math.hypot(u, v) : Math.abs(v) * 2) / D));
    else if (sdrag.kind === 'length') q.length = r3(Math.max(0.02, Math.abs(u) * 2 / D));
    else if (sdrag.kind === 'w') p.w = r3(Math.max(0.02, Math.abs(u) * 2 / a.w));
    else if (sdrag.kind === 'turn') { let d = (Math.atan2(ay, ax) - sdrag.ang) * 180 / Math.PI; d = ((d + 540) % 360) - 180; to.turn = Math.round(o.turn + d); }
    peek(); VIEW.dirty = true; return true;
  }
  const was = sdrag; sdrag = null; if (was.moved) { stuChanged(); renderStudio(); } return true;
}

// ------------------------------------------------------------------ paint by hand. Colours are kept for each string of each shape
let FLAT = null;                                   // which shape, string and place each pixel is
function flatInfo() {
  if (FLAT && FLAT.lay === LAY) return FLAT;
  const n = LAY.pixels, f = { lay: LAY, n, shape: new Int32Array(n).fill(-1), str: new Int32Array(n), idx: new Int32Array(n), rows: {}, cache: new WeakMap() };
  LAY.px.forEach((p, i) => { if (f.shape[p] < 0) { f.shape[p] = LAY.shape[i]; f.str[p] = LAY.str[i]; f.idx[p] = LAY.idx[i]; } });
  for (let p = 0; p < n; p++) { const R = (f.rows[f.shape[p]] = f.rows[f.shape[p]] || []), r = (R[f.str[p]] = R[f.str[p]] || []); r[f.idx[p]] = p; }
  FLAT = f; return f;
}
function unpackFrame(fr) {
  const f = flatInfo(); let d = f.cache.get(fr); if (d) return d;
  d = { col: new Uint8Array(f.n * 4), on: new Uint8Array(f.n) };
  show.layout.shapes.forEach((s, si) => { const rows = (fr.px || {})[s.id], R = f.rows[si]; if (!rows || !R) return;
    R.forEach((r, k) => { let i = 0; if (rows[k]) for (const run of rows[k].split(',')) { const [n, c] = run.split(':'), j = i + +n; if (c) { const v = [0, 2, 4, 6].map((x) => parseInt(c.slice(x, x + 2), 16)); for (; i < j; i++) if (r[i] !== undefined) { d.col.set(v, r[i] * 4); d.on[r[i]] = 1; } } i = j; } }); });
  f.cache.set(fr, d); return d;
}
function packFrame(fr) {
  const f = flatInfo(), d = f.cache.get(fr), h = (v) => v.toString(16).padStart(2, '0'); if (!d) return;
  fr.px = fr.px || {};
  show.layout.shapes.forEach((s, si) => { const R = f.rows[si]; if (!R) return; let any = false;
    const rows = Array.from(R, (r) => { const out = []; let last = null, n = 0; for (let i = 0; i < (r || []).length; i++) { const p = r[i], c = p === undefined || !d.on[p] ? '' : h(d.col[p * 4]) + h(d.col[p * 4 + 1]) + h(d.col[p * 4 + 2]) + h(d.col[p * 4 + 3]); if (c === last) n++; else { if (n) out.push(n + ':' + last); last = c; n = 1; } } if (n && last) out.push(n + ':' + last); if (out.length) any = true; return out.join(','); });
    if (any) fr.px[s.id] = rows; else delete fr.px[s.id]; });
}
const curFrame = () => STU.clip.params.frames[STU.frame];
function showPaint() { const d = unpackFrame(curFrame()); if (d.col.length === LAY.pixels * 4) VIEW.setFrame(d.col); }
function goFrame(i) { const F = STU.clip.params.frames; STU.frame = Math.max(0, Math.min(F.length - 1, i)); let t = 0; for (let k = 0; k < STU.frame; k++) t += F[k].s; if (PV.playing) setPlaying(false); if (t < stuDur()) seek(t + 0.001); showPaint(); drawBar(); }
function paintAt(x, y) {
  const f = flatInfo(), d = unpackFrame(curFrame()), R2 = BRUSH.size ** 2, hit = new Set(), back = VIEW.axes().back; let near = -1, nd = 18 * 18, mid = null;
  if (BRUSH.front) { mid = STU.mids; if (!mid || mid.lay !== LAY) { mid = { lay: LAY, s: {} }; for (let i = 0; i < VIEW.n; i++) { const s = mid.s[VIEW.shape[i]] = mid.s[VIEW.shape[i]] || [0, 0, 0, 0]; for (let k = 0; k < 3; k++) s[k] += VIEW.pos[i * 3 + k]; s[3]++; } STU.mids = mid; } }
  for (let i = 0; i < VIEW.n; i++) {
    if (STU.px && !STU.px.has(VIEW.px[i])) continue;
    const w = [VIEW.pos[i * 3], VIEW.pos[i * 3 + 1], VIEW.pos[i * 3 + 2]];
    if (mid) { const s = mid.s[VIEW.shape[i]]; if (V3.dot(w, back) < V3.dot(s, back) / s[3] - 0.02) continue; }          // on the far side of its shape
    const q = VIEW.project(w); if (!q) continue; const dd = (q[0] - x) ** 2 + (q[1] - y) ** 2;
    if (BRUSH.unit === 'light' && BRUSH.mode !== 'pick') { if (dd <= R2) hit.add(VIEW.px[i]); } else if (dd < nd) { nd = dd; near = VIEW.px[i]; }
  }
  if (near >= 0) {
    if (BRUSH.mode === 'pick') { BRUSH.color = [...d.col.slice(near * 4, near * 4 + 4)]; BRUSH.mode = 'paint'; renderStudio(); return; }
    for (let p = 0; p < f.n; p++) if (f.shape[p] === f.shape[near] && (BRUSH.unit === 'shape' || f.str[p] === f.str[near]) && (!STU.px || STU.px.has(p))) hit.add(p);
  }
  for (const p of hit) { d.on[p] = BRUSH.mode === 'erase' ? 0 : 1; d.col.set(BRUSH.mode === 'erase' ? [0, 0, 0, 0] : BRUSH.color, p * 4); }
  if (hit.size) { sdrag.moved = true; showPaint(); }
}
function paintDrag(phase, x, y) {
  if (phase === 'hover') { STU.mouse = [x, y]; $('#ov').style.cursor = VIEW.tool === 'paint' ? 'crosshair' : 'default'; VIEW.dirty = true; return false; }
  if (phase === 'start') { if (VIEW.tool !== 'paint') return false; if (PV.playing) { goFrame(STU.frame); } sdrag = { last: [x, y] }; paintAt(x, y); return true; }
  if (!sdrag) return false;
  if (phase === 'move') { STU.mouse = [x, y]; const [a, b] = sdrag.last, n = Math.ceil(Math.hypot(x - a, y - b) / Math.max(4, BRUSH.size * 0.6)); for (let i = 1; i <= n; i++) paintAt(a + (x - a) * i / n, b + (y - b) * i / n); sdrag.last = [x, y]; return true; }
  const was = sdrag; sdrag = null; if (was.moved) { packFrame(curFrame()); stuChanged(); } return true;
}
function paintAll(fn) {                            // fn(pixel, frame data) on every chosen light
  const d = unpackFrame(curFrame()), f = flatInfo(); for (let p = 0; p < f.n; p++) if (!STU.px || STU.px.has(p)) fn(p, d, f);
  packFrame(curFrame()); showPaint(); stuChanged();
}
function shiftFrame(by) {                          // move the painting along every string
  const d = unpackFrame(curFrame()), f = flatInfo(), col = d.col.slice(), on = d.on.slice();
  for (const R of Object.values(f.rows)) for (const r of R) if (r) { const row = r.filter((p) => p !== undefined && (!STU.px || STU.px.has(p))), n = row.length; row.forEach((p, i) => { const q = row[((i - by) % n + n) % n]; d.col.set(col.subarray(q * 4, q * 4 + 4), p * 4); d.on[p] = on[q]; }); }
  packFrame(curFrame()); showPaint(); stuChanged();
}
function addFrame(copy) {
  const F = STU.clip.params.frames, c = curFrame(); F.splice(STU.frame + 1, 0, { s: c.s, px: copy ? clone(c.px || {}) : {} }); goFrame(STU.frame + 1); stuChanged(); renderStudio();
}

// ------------------------------------------------------------------ timeline under the view
function drawBar() {
  const bar = $('#studioBar'); bar.innerHTML = ''; if (!STU) return;
  const p = STU.clip.params;
  if (STU.clip.effect === 'motion') {
    const D = stuDur();
    p.pieces.forEach((q, i) => {
      const track = el('div', { class: 'track', title: 'Click to add a key here', onclick: (e) => { if (e.target !== track) return; const r = track.getBoundingClientRect(), t = +((e.clientX - r.left) / r.width * D).toFixed(2); q.keys.push(Object.assign({}, pieceAt(q, t), { t })); q.keys.sort((a, b) => a.t - b.t); STU.piece = i; seek(t); stuChanged(); renderStudio(); } });
      const L = q.keys[q.keys.length - 1].t, span = el('div', { class: 'span' }); span.style.width = `${Math.min(100, L / D * 100)}%`; track.append(span);
      q.keys.forEach((k) => {
        const d = el('span', { class: 'kf', title: `${k.t} s. Drag to change the time` }); d.style.left = `${Math.min(100, k.t / D * 100)}%`; d.style.background = swatchCss(k.color || [255, 255, 255, 0]);
        d.onpointerdown = (e) => { e.stopPropagation(); d.setPointerCapture(e.pointerId); STU.piece = i; let moved = false; const r = track.getBoundingClientRect();
          d.onpointermove = (m) => { moved = true; k.t = +Math.max(0, Math.min(D, (m.clientX - r.left) / r.width * D)).toFixed(2); d.style.left = `${k.t / D * 100}%`; };
          d.onpointerup = () => { d.onpointermove = null; q.keys.sort((a, b) => a.t - b.t); if (PV.playing) setPlaying(false); seek(k.t); if (moved) stuChanged(); renderStudio(); }; };
        track.append(d);
      });
      track.append(el('i', { class: 'head' }));
      bar.append(el('div', { class: 'trow' + (i === STU.piece ? ' sel' : '') }, el('button', { type: 'button', class: 'tname', onclick: () => { STU.piece = i; renderStudio(); VIEW.dirty = true; } }, q.name || PIECES[q.type]), track));
    });
    if (p.pieces.length) bar.append(el('div', { class: 'muted small' }, `The line is 0 to ${num2(D)} seconds. Each dot is a key: how the piece looks at that moment.`));
  } else if (STU.clip.effect === 'paint') {
    const row = el('div', { class: 'film' }); let t = 0;
    p.frames.forEach((f, i) => { row.append(el('button', { type: 'button', class: i === STU.frame ? 'on' : '', title: `Starts at ${num2(t, 2)} s`, onclick: () => goFrame(i) }, String(i + 1))); t += f.s; });
    row.append(el('button', { type: 'button', title: 'Add a copy of this frame', onclick: () => addFrame(true) }, '+'));
    bar.append(row, el('div', { class: 'muted small' }, `${p.frames.length} frame${p.frames.length === 1 ? '' : 's'}, ${num2(t, 2)} seconds, then they repeat.`));
  }
}
function stuTick() {                               // playhead and film strip follow the preview
  if (!STU) return;
  const x = `${Math.min(100, PV.pos / Math.max(PV.total, 1) * 100)}%`; document.querySelectorAll('#studioBar .head').forEach((h) => { h.style.left = x; });
  if (STU.clip.effect === 'paint' && PV.playing) {
    const F = STU.clip.params.frames, L = F.reduce((a, f) => a + f.s, 0); let t = (PV.pos / show.tree.fps) % L, i = 0; while (i < F.length - 1 && t >= F[i].s) t -= F[i++].s;
    if (i !== STU.frame) { STU.frame = i; document.querySelectorAll('#studioBar .film button').forEach((b, k) => b.classList.toggle('on', k === i)); }
  }
  if (STU.clip.effect !== 'paint' && PV.playing) VIEW.dirty = true;
}

// ------------------------------------------------------------------ panel on the right
const wid = (obj, prm, after) => { const c = { params: obj }, w = paramWidget(c, prm); if (after) w.addEventListener('input', after); return w; };
const sl = (obj, name, label, min, max, step) => wid(obj, { name, label, type: 'number', min, max, step });
const pct = (obj, name, label, min, max) => wid(new Proxy({}, { get: (_, k) => Math.round(obj[k] * 100), set: (_, k, v) => { obj[k] = v / 100; return true; } }), { name, label: label + ' (%)', type: 'number', min, max, step: 1 });
function renderStudio() {
  if (!STU) return;
  const box = $('#clips'), c = STU.clip, p = c.params, [name, how] = STUDIO_NAMES[c.effect]; box.innerHTML = '';
  const redo = () => { stuChanged(); renderStudio(); };
  box.append(el('div', { class: 'stuhead' }, el('div', {}, el('b', {}, name), el('span', { class: 'badge' }, how)), el('button', { type: 'button', class: 'primary', onclick: closeStudio }, 'Done')), el('p', { class: 'muted small' }, CAT[c.effect].desc));
  if (c.effect === 'motion') motionPanel(box, p, redo); else if (c.effect === 'paint') paintPanel(box, p, redo); else picturePanel(box, p, redo);
  const prog = show.programs[STU.prog], base = prog.clips[sceneOf(prog, STU.i)[0]];
  const place = el('details', { ...(STU.open ? { open: '' } : {}), ontoggle: (e) => { STU && (STU.open = e.target.open); } }, el('summary', {}, 'Which lights, and how long'),
    ...clipTargets(c, STU.i, () => { stuChanged(); stuArea(); renderStudio(); }), field('Length in seconds', numIn(base.duration, (v) => { base.duration = v; redo(); }, { min: 0.5, max: 3600 })));
  box.append(place);
  if (sceneOf(prog, STU.i)[1] - sceneOf(prog, STU.i)[0] > 1) box.append(check('Hide the other layers while I work', STU.alone, (v) => { STU.alone = v; invalidatePreview(); }));
  box.append(el('div', { class: 'row wrap' }, el('button', { type: 'button', onclick: () => saveClip(c) }, 'Save to My clips')));
  drawBar();
}
function viewPicker(p) {
  return el('div', { class: 'grid2' }, field('Seen from', selIn(p.view || 'front', [['front', 'The front'], ['side', 'The side'], ['top', 'Above'], ['around', 'Wrapped around it']], (v) => { p.view = v; stuChanged(); stuArea().then(stuLook); })),
    show.layout.shapes.length > 1 ? field('Place it', selIn(p.each ? 'each' : 'all', [['all', 'Once, over all chosen lights'], ['each', 'On each shape separately']], (v) => { p.each = v === 'each'; stuChanged(); stuArea(); })) : el('span'));
}
function motionPanel(box, p, redo) {
  const add = el('select', { class: 'addpiece', onchange: (e) => { p.pieces.push(newPiece(e.target.value)); STU.piece = p.pieces.length - 1; if (PV.playing === false) setPlaying(true); redo(); } }, el('option', { value: '' }, '+ Add a piece…'), ...Object.entries(PIECES).map(([v, t]) => el('option', { value: v }, t)));
  box.append(viewPicker(p), add);
  if (!p.pieces.length) box.append(el('p', { class: 'hint' }, 'Add a piece to start. It comes with a simple motion. Drag it in the view to change where it is at that moment.'));
  const list = el('ol', { class: 'list' });
  p.pieces.forEach((q, i) => { const b = (t, title, fn) => el('button', { type: 'button', class: 'tiny', title, onclick: (e) => { e.stopPropagation(); fn(); redo(); } }, t);
    list.append(el('li', { class: i === STU.piece ? 'sel' : '', onclick: () => { STU.piece = i; renderStudio(); VIEW.dirty = true; } }, el('span', { class: 'pname' }, q.name || PIECES[q.type]),
      b(q.hidden ? 'Show' : 'Hide', 'Show or hide this piece', () => { q.hidden = !q.hidden; }), b('▲', 'Behind', () => { if (i) { [p.pieces[i - 1], p.pieces[i]] = [q, p.pieces[i - 1]]; STU.piece = i - 1; } }), b('⧉', 'Duplicate', () => { p.pieces.splice(i + 1, 0, clone(q)); STU.piece = i + 1; }), b('✕', 'Delete', () => { p.pieces.splice(i, 1); STU.piece = Math.max(0, Math.min(i, p.pieces.length - 1)); }))); });
  box.append(list);
  const q = curPiece(); if (!q) return;
  // what is set here belongs to the current moment
  const now = new Proxy({}, { get: (_, k) => { const s = pieceAt(q, stuTime()); return k === 'color' ? s.color : +s[k].toFixed(3); }, set: (_, k, v) => { if (PV.playing) setPlaying(false); keyHere(q, true)[k] = v; return true; } });
  const round = ['ball', 'ring', 'sparkle'].includes(q.type), fill = q.type === 'fill';
  box.append(el('h3', {}, 'At this moment'), el('p', { class: 'muted small' }, q.keys.length > 1 ? 'Move the time slider, then change the piece. The app fills in the motion between the dots on the timeline.' : 'This piece stays put. Add another key to make it move.'), colorLine(now), pct(now, 'bright', 'Brightness', 0, 100));
  if (!fill) { box.append(pct(now, 'size', round ? 'Size' : 'Thickness', 1, 150), pct(now, 'x', 'Left to right', -50, 150), pct(now, 'y', 'Bottom to top', -50, 150)); if (!round) box.append(sl(now, 'turn', 'Angle (degrees)', -720, 720, 1)); }
  const k = keyHere(q, false);
  box.append(el('div', { class: 'row wrap' }, el('button', { type: 'button', onclick: () => { if (q.keys.length === 1) { const t = stuTime() > 0.06 ? stuTime() : Math.min(2, stuDur()); q.keys.push(Object.assign(clone(keyFill(q.keys[0])), { t: +t.toFixed(2) })); seek(t); } else { STU.newKey = true; keyHere(q, true); STU.newKey = false; } redo(); } }, 'Add a key here'),
    ...(k && q.keys.length > 1 ? [el('button', { type: 'button', class: 'danger', onclick: () => { q.keys.splice(q.keys.indexOf(k), 1); redo(); } }, 'Delete this key')] : [])));
  box.append(el('h3', {}, 'All the time'), field('Name', el('input', { type: 'text', maxlength: 40, value: q.name || '', onchange: (e) => { q.name = e.target.value; redo(); } })),
    el('div', { class: 'grid2' }, field('After the last key', selIn(q.loop || 'once', [['repeat', 'Start again'], ['bounce', 'Go back and forth'], ['once', 'Stay there']], (v) => { q.loop = v; redo(); })),
      field('Motion', selIn(q.ease || 'smooth', [['smooth', 'Smooth start and stop'], ['steady', 'Steady speed'], ['jump', 'Jump from key to key']], (v) => { q.ease = v; redo(); })),
      field('Over other pieces', selIn(q.blend || 'cover', [['cover', 'Cover them'], ['add', 'Add its light']], (v) => { q.blend = v; redo(); }))));
  if (!fill) box.append(pct(q, 'soft', 'Soft edge', 0, 100), sl(q, 'trail', 'Trail (seconds)', 0, 3, 0.05));
  if (q.type === 'ring') box.append(pct(q, 'thick', 'Ring thickness', 1, 50));
  if (q.type === 'stripes') box.append(pct(q, 'gap', 'Distance between stripes', 3, 150));
  if (q.type === 'box') box.append(pct(q, 'length', 'Length', 2, 200));
  if (q.type === 'sparkle') box.append(sl(q, 'rate', 'Sparkles per second, each light', 0.1, 10, 0.1), pct(q, 'density', 'How many lights', 1, 100));
}
function colorLine(o, label = 'Colour') { return el('div', { class: 'param' }, el('div', { class: 'plabel' }, label), colorRow(o.color, (v) => { o.color = v; if (o !== BRUSH) stuChanged(); })); }
function paintPanel(box, p, redo) {
  const f = curFrame(), tog = (label, on, fn) => el('button', { type: 'button', class: 'chip' + (on ? ' on' : ''), onclick: () => { fn(); VIEW.tool = 'paint'; viewButtons(); renderStudio(); } }, label);
  const QUICK = [[255, 0, 0, 0], [255, 110, 0, 0], [255, 200, 0, 0], [0, 255, 0, 0], [0, 200, 255, 0], [0, 0, 255, 0], [170, 0, 255, 0], [255, 0, 120, 0], [255, 255, 255, 0], [0, 0, 0, 255], [0, 0, 0, 0]];
  box.append(el('p', { class: 'hint' }, 'Drag over the lights to colour them. To look around, drag with the right button, use the wheel, or pick Rotate above the view.'),
    el('div', { class: 'param' }, el('div', { class: 'plabel' }, 'Tool'), el('div', { class: 'chips' }, tog('Brush', BRUSH.mode === 'paint', () => { BRUSH.mode = 'paint'; }), tog('Eraser', BRUSH.mode === 'erase', () => { BRUSH.mode = 'erase'; }), tog('Pick a colour', BRUSH.mode === 'pick', () => { BRUSH.mode = 'pick'; }))),
    el('div', { class: 'param' }, el('div', { class: 'plabel' }, 'Colours at once'), el('div', { class: 'chips' }, ...[['light', 'Lights under the brush'], ['string', 'Whole string'], ['shape', 'Whole shape']].map(([v, t]) => tog(t, BRUSH.unit === v, () => { BRUSH.unit = v; })))),
    colorLine(BRUSH), el('div', { class: 'chips quick' }, ...QUICK.map((c) => { const b = el('button', { type: 'button', class: 'swatch', title: c[3] ? 'White LED' : c.some((v) => v) ? 'Use this colour' : 'Black (off)', onclick: () => { BRUSH.color = c.slice(); BRUSH.mode = 'paint'; VIEW.tool = 'paint'; viewButtons(); renderStudio(); } }); b.style.background = swatchCss(c); return b; })));
  const r = el('input', { type: 'range', min: 4, max: 80, value: BRUSH.size, oninput: (e) => { BRUSH.size = +e.target.value; } }); box.append(el('div', { class: 'param' }, el('div', { class: 'plabel' }, 'Brush size'), r));
  box.append(check('Only colour the side facing me', BRUSH.front, (v) => { BRUSH.front = v; }),
    el('div', { class: 'row wrap' }, el('button', { type: 'button', onclick: () => paintAll((q, d) => { d.on[q] = 1; d.col.set(BRUSH.color, q * 4); }) }, 'Fill'), el('button', { type: 'button', onclick: () => paintAll((q, d) => { d.on[q] = 0; d.col.fill(0, q * 4, q * 4 + 4); }) }, 'Clear'),
      el('button', { type: 'button', title: 'Move the painting one light back along every string', onclick: () => shiftFrame(-1) }, 'Shift ◀'), el('button', { type: 'button', title: 'Move the painting one light on along every string', onclick: () => shiftFrame(1) }, 'Shift ▶')));
  const move = (d) => { const F = p.frames, j = STU.frame + d; if (j < 0 || j >= F.length) return; [F[j], F[STU.frame]] = [F[STU.frame], F[j]]; goFrame(j); redo(); };
  box.append(el('h3', {}, `Frame ${STU.frame + 1} of ${p.frames.length}`), el('div', { class: 'grid2' }, field('Shown for (seconds)', numIn(f.s, (v) => { f.s = v; redo(); }, { min: 0.02, max: 3600 })), field('Change to the next frame', selIn(p.change || 'jump', [['jump', 'At once'], ['fade', 'Fade']], (v) => { p.change = v; redo(); }))),
    el('div', { class: 'row wrap' }, el('button', { type: 'button', onclick: () => addFrame(true) }, 'Copy frame'), el('button', { type: 'button', onclick: () => addFrame(false) }, 'New empty frame'), el('button', { type: 'button', onclick: () => move(-1) }, '◀ Earlier'), el('button', { type: 'button', onclick: () => move(1) }, 'Later ▶'),
      el('button', { type: 'button', onclick: () => { p.frames.forEach((x) => { x.s = f.s; }); redo(); } }, 'Use this time for all'), ...(p.frames.length > 1 ? [el('button', { type: 'button', class: 'danger', onclick: () => { p.frames.splice(STU.frame, 1); goFrame(STU.frame); redo(); } }, 'Delete frame')] : [])));
  if (!PV.playing) showPaint();
}
async function listMedia() { const s = STU; try { const m = await api('GET', '/api/media'); if (STU === s && s) { s.list = m; s.media = m.find((x) => x.id === s.clip.params.media) || null; renderStudio(); VIEW.dirty = true; } } catch (_) { /* shown as empty */ } }
async function uploadMedia(file) {
  const s = STU; s.note = `Reading ${file.name}…`; renderStudio();
  try { const r = await fetch('/api/media?filename=' + enc(file.name), { method: 'POST', body: file }); if (!r.ok) throw new Error(await r.text()); const m = await r.json(); if (STU !== s) return;
    s.note = m.cut ? 'Only the first 2 minutes were kept.' : ''; useMedia(m); await listMedia(); } catch (e) { s.note = errText(e); if (STU === s) renderStudio(); }
}
function useMedia(m) {                             // start with the whole picture inside the area
  const a = STU.area || { w: 1, h: 1 }, p = STU.clip.params; STU.media = m; Object.assign(p, { media: m.id, x: 0.5, y: 0.5, turn: 0, stretch: 1, vx: 0, vy: 0 }); p.w = +Math.min(1, a.h * m.w / m.h / a.w).toFixed(4);
  if (m.frames > 1) setPlaying(true); stuChanged(); renderStudio();
}
function picturePanel(box, p, redo) {
  if (!STU.list) { STU.list = []; listMedia(); }
  const file = el('input', { type: 'file', accept: 'image/*,video/*,.gif', class: 'hidden', onchange: (e) => e.target.files[0] && uploadMedia(e.target.files[0]) });
  box.append(file, el('div', { class: 'row wrap' }, el('button', { type: 'button', class: 'primary', onclick: () => file.click() }, 'Choose a file…')));
  if (STU.note) box.append(el('p', { class: 'warn' }, STU.note));
  if (STU.list.length) box.append(field('Or one you imported before', selIn(p.media || '', [['', 'Pick one'], ...STU.list.map((m) => [m.id, m.name])], (v) => { const m = STU.list.find((x) => x.id === v); if (m) useMedia(m); })));
  if (!p.media) { box.append(el('p', { class: 'hint' }, 'Pictures, GIFs and videos work. Bold shapes and strong colours look best, because the display has far fewer lights than a screen has dots.')); return; }
  const m = STU.media; if (m) box.append(el('div', { class: 'thumb' }, el('img', { src: `/api/media/${m.id}/thumb`, alt: '' }), el('span', { class: 'muted small' }, m.frames > 1 ? `${m.name}, ${num2(m.seconds)} seconds` : m.name)));
  box.append(viewPicker(p), el('h3', {}, 'Place and turn'), el('p', { class: 'muted small' }, 'Drag the picture in the view to move it, a yellow corner to size it, and the blue dot to turn it.'),
    pct(p, 'w', 'Width', 2, 300), pct(p, 'x', 'Left to right', -50, 150), pct(p, 'y', 'Bottom to top', -50, 150), sl(p, 'turn', 'Angle (degrees)', -180, 180, 1), pct(p, 'stretch', 'Stretch height', 10, 400),
    check('Mirror left and right', p.flip, (v) => { p.flip = v; redo(); }), check('Repeat the picture to fill everything', p.tile, (v) => { p.tile = v; redo(); }), check('Dark parts are see-through', p.black, (v) => { p.black = v; redo(); }),
    el('h3', {}, 'Movement'), pct(p, 'vx', 'Drift right per second', -200, 200), pct(p, 'vy', 'Drift up per second', -200, 200));
  if (m && m.frames > 1) box.append(sl(p, 'speed', 'Playing speed', 0, 5, 0.05), field('At the end', selIn(p.play, [['repeat', 'Start again'], ['bounce', 'Go back and forth'], ['once', 'Stay on the last frame']], (v) => { p.play = v; redo(); })));
}

// ------------------------------------------------------------------ My clips: saved on the server, for any show
let MYCLIPS = [];
async function loadClips() { try { MYCLIPS = await api('GET', '/api/clips'); } catch (_) { MYCLIPS = []; } }
async function saveClip(c) {
  const name = (prompt('Save this clip as:', (curPiece() && curPiece().name) || CAT[c.effect].label.replace(/ \(.*/, '')) || '').replace(/[^A-Za-z0-9 _-]/g, '').trim().slice(0, 60); if (!name) return;
  if (MYCLIPS.some((x) => x.name === name) && !confirm(`Replace the saved clip "${name}"?`)) return;
  const k = clone(c); delete k.over; delete k.blend; if (c.effect !== 'paint') delete k.targets;
  try { await api('PUT', '/api/clips/' + enc(name), k); await loadClips(); if (!STU) renderEditor(); $('#saveState').textContent = `clip "${name}" saved`; } catch (e) { alert('Could not save the clip: ' + errText(e)); }
}
function clipFromSaved(name, old) {
  const s = MYCLIPS.find((x) => x.name === name); if (!s) return null;
  const c = Object.assign(clone(s.clip), { name }); if (old) for (const k of ['over', 'blend', 'duration', 'fade', 'targets']) if (old[k] !== undefined) c[k] = old[k];
  const ids = show.layout.shapes.map((x) => x.id); if (c.targets) { c.targets = c.targets.filter((x) => ids.includes(x)); if (!c.targets.length) delete c.targets; } return c;
}
function showClips() {
  const box = $('#clipsList'); box.innerHTML = '';
  for (const s of MYCLIPS) box.append(el('div', { class: 'row crow' }, el('span', {}, s.name, el('span', { class: 'muted small' }, ' ' + (CAT[s.clip.effect] || { label: '' }).label)), el('span', { class: 'actions' },
    el('button', { type: 'button', onclick: () => { const p = show.programs[selProg]; if (!p) return; closeStudio(); p.clips.push(clipFromSaved(s.name)); selClip = p.clips.length - 1; $('#clipsDlg').close(); renderEditor(); changed(); } }, 'Add'),
    el('button', { type: 'button', class: 'danger', onclick: async () => { if (!confirm(`Delete the saved clip "${s.name}"? Shows that already use it keep their copy.`)) return; await api('DELETE', '/api/clips/' + enc(s.name)); await loadClips(); showClips(); renderEditor(); } }, 'Delete'))));
  if (!MYCLIPS.length) box.append(el('p', { class: 'muted' }, 'Nothing saved yet. Open a clip and choose "Save to My clips" to use it in any show.'));
}
