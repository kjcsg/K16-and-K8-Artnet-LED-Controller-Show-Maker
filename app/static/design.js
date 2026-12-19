'use strict';
// The Design tab (shapes, LEDs, wiring) and the Build plan tab.
let LAY = { pixels: 0, leds: 0, ports: 0, plan: null, warnings: [], port: [] };
let selShape = -1, selPoint = -1, tool3 = 'move', draft = null, hover = null, drag = null;
const UNITS = { ft: [0.3048, 2], in: [0.0254, 1], m: [1, 3], cm: [0.01, 1] };
const unit = () => (UNITS[show.layout.unit] ? show.layout.unit : 'ft');
const toUnit = (m) => +(m / UNITS[unit()][0]).toFixed(UNITS[unit()][1]);
const fromUnit = (v) => v * UNITS[unit()][0];
const fmtLen = (m) => `${toUnit(m)} ${unit()}`;
const num2 = (v, d = 1) => Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
const curShape = () => show && show.layout.shapes[selShape];
const ledOf = (s) => (show.layout.leds || []).find((x) => x.id === s.led) || LEDS.find((x) => x.id === s.led) || LEDS[0];
const HUES = [[0.35, 0.75, 1], [1, 0.7, 0.25], [0.45, 0.95, 0.5], [1, 0.5, 0.75], [0.75, 0.6, 1], [0.4, 0.95, 0.9], [1, 0.9, 0.4], [1, 0.5, 0.4]];
const designColors = () => mode === 'design' && !$('#showAnim').checked;

// ------------------------------------------------------------------ positions, wiring and plan from the server
let layTimer = null, layVer = 0;
function compileLayout(now) {
  clearTimeout(layTimer);
  const ver = ++layVer;
  const run = async () => {
    try {
      const r = await api('POST', '/api/layout', { tree: show.tree, layout: show.layout });
      if (ver !== layVer) return;
      const resized = r.pixels !== LAY.pixels;
      LAY = Object.assign(r, { leds: r.px.length });
      VIEW.setLeds(r.pos, r.px, r.shape);
      $('#layErr').textContent = '';
      if (resized) invalidatePreview();
      PV.shown = -1; PV.frame = null;
      wiresChanged();
      if (now) VIEW.fit();
    } catch (e) { if (ver === layVer) { let m = e.message; try { m = JSON.parse(m).detail; } catch (_) { /* plain text */ } $('#layErr').textContent = m; } }
    if (STU) studioSync(); shapeReadout(); updNote(); if (mode === 'plan') renderPlan();
  };
  if (now) return run();
  layTimer = setTimeout(run, 60);
  return null;
}
// the wiring is drawn over the lights, so the lights go dim while it shows
const wireView = () => designColors() && !!LAY.plan && ($('#showPorts').checked || $('#showTaps').checked || !!join);
function paintShapes() { const dim = wireView() ? 0.12 : 1; VIEW.setShapeColors((i) => { const c = HUES[i % HUES.length]; return c.map((v) => v * dim * (i === selShape ? 1 : 0.4)); }); }
function wiresChanged() { over = null; if (designColors()) paintShapes(); $('#wireKey').classList.toggle('hidden', !(mode === 'design' && ($('#showPorts').checked || $('#showTaps').checked || join))); VIEW.dirty = true; }

// ------------------------------------------------------------------ shape list
const newId = () => 's' + Math.random().toString(36).slice(2, 9);
function makeShape(type, over = {}) {
  const d = SHAPES[type], params = Object.fromEntries(d.params.map((q) => [q.name, q.default])), s = curShape();
  return Object.assign({ id: newId(), name: d.label.replace(/ [(/].*/, ''), type, params, pos: [0, 1.5, 0], rot: [0, 0, 0], led: s ? s.led : 'bullet-12v-100', order: null,
    fit: 'spacing', count: 50, perPort: d.multi ? 0 : 1, share: 'one after another', zigzag: type === 'matrix', chain: false, port: 0, reverse: false }, over);
}
function addShape(type) {
  if (type === 'path') { startDraft(); return; }
  const s = makeShape(type), b = VIEW.bounds, p = s.params, h = p.height || p.drop || p.diameter || p.outer || 0;
  const w = p.width || p.bottom || p.diameter || p.outer || p.length || 1;
  s.pos = [b ? +(b.hi[0] + w / 2 + 0.4).toFixed(2) : 0, +Math.max(type === 'arch' ? 0 : h / 2, type === 'line' ? 2 : 0).toFixed(3), 0];
  show.layout.shapes.push(s); selShape = show.layout.shapes.length - 1; selPoint = -1;
  renderShapes(); renderShape(); changed(); compileLayout(true);
}
function pickShape(i) { selShape = i; selPoint = -1; renderShapes(); renderShape(); if (designColors()) paintShapes(); VIEW.dirty = true; }
function renderShapes() {
  const ol = $('#shapes'); ol.innerHTML = ''; $('#unitSel').value = unit();
  show.layout.shapes.forEach((s, i) => {
    const dot = el('span', { class: 'sdot' }); dot.style.background = `rgb(${HUES[i % HUES.length].map((v) => v * 255).join()})`;
    ol.append(el('li', { class: i === selShape ? 'sel' : '', onclick: () => pickShape(i) }, dot, el('span', { class: 'pname' }, s.name), el('span', { class: 'dur', id: 'sc' + i }, '')));
  });
  if (!show.layout.shapes.length) ol.append(el('li', { class: 'muted' }, 'No shapes yet. Add one below.'));
  shapeReadout();
}
function shapeReadout() {
  if (!LAY.plan) return;
  LAY.plan.items.forEach((it, i) => { const e = $('#sc' + i); if (e) e.textContent = `${it.leds}`; });
  const t = $('#designTotals'), pl = LAY.plan;
  t.innerHTML = '';
  t.append(el('div', {}, el('b', {}, num2(pl.leds, 0)), ' LEDs'), el('div', {}, el('b', {}, num2(pl.watts, 0)), ' W at full white'),
    el('div', {}, el('b', {}, String(pl.ports)), ` port${pl.ports === 1 ? '' : 's'} (${pl.controller.count} × ${pl.controller.label})`));
  $('#layWarn').innerHTML = ''; for (const w of LAY.warnings) $('#layWarn').append(el('p', { class: 'warn' }, w));
  const it = pl.items[selShape], box = $('#shapeStats');
  if (box && it && show.layout.shapes[selShape] && show.layout.shapes[selShape].id === it.id) {
    const segs = pl.wiring.filter((w) => w.shape_id === it.id);
    const ports = [...new Set(segs.map((w) => (pl.controller.count > 1 ? `${w.controller}.${w.port}` : w.port)))];
    box.innerHTML = '';
    const row = (a, b) => box.append(el('div', {}, el('span', { class: 'muted' }, a), el('span', {}, b)));
    row('LEDs', it.strings > 1 ? `${it.leds} (${it.strings} strings, up to ${it.per_string} each)` : String(it.leds));
    row('Length of lights', fmtLen(it.length)); row('LED spacing', `${num2(it.spacing * 1000)} mm (${num2(it.spacing / 0.0254, 2)} in)`);
    row('Power', `${num2(it.watts)} W, ${num2(it.amps)} A at ${it.volts} V`); row('Port' + (ports.length > 1 ? 's' : ''), ports.length > 10 ? `${ports[0]} to ${ports[ports.length - 1]}` : ports.join(', '));
  }
}

// ------------------------------------------------------------------ shape properties
function field(label, input, hint) { return el('label', { class: 'field' }, el('span', {}, label), input, ...(hint ? [el('small', { class: 'muted' }, hint)] : [])); }
function numIn(value, set, o = {}) {
  return el('input', { type: 'number', step: o.step || 'any', min: o.min, max: o.max, value, onchange: (e) => {
    let v = +e.target.value; if (!Number.isFinite(v)) v = value; if (o.min !== undefined) v = Math.max(o.min, v); if (o.max !== undefined) v = Math.min(o.max, v); e.target.value = v; set(v); } });
}
function selIn(value, options, set) {
  const s = el('select', { onchange: (e) => set(e.target.value) });
  for (const [v, t] of options) s.append(el('option', { value: v }, t));
  s.value = value; return s;
}
const check = (label, on, set) => el('label', { class: 'row' }, el('input', { type: 'checkbox', ...(on ? { checked: '' } : {}), onchange: (e) => set(e.target.checked) }), label);
function perms(s) { return s.length < 2 ? [s] : [...s].flatMap((ch, i) => perms(s.slice(0, i) + s.slice(i + 1)).map((r) => ch + r)); }

function renderShape() {
  const box = $('#shapeBox'), s = curShape(); box.innerHTML = '';
  if (!s) { box.append(el('p', { class: 'muted' }, 'Add a shape, or click one to change it.')); return; }
  const def = SHAPES[s.type], upd = () => layoutChanged(), redo = () => { layoutChanged(); renderShape(); };
  const sec = (title, ...kids) => box.append(el('h3', {}, title), ...kids);
  box.append(field('Name', el('input', { type: 'text', maxlength: 40, value: s.name, oninput: (e) => { s.name = e.target.value || def.label; $('#shapes li.sel .pname').textContent = s.name; layoutChanged(); } })),
    el('div', { class: 'stats', id: 'shapeStats' }));

  // size
  const grid = el('div', { class: 'grid2' });
  for (const q of def.params) {
    const v = s.params[q.name] ?? q.default, set = (x) => { s.params[q.name] = x; upd(); };
    if (q.kind === 'length') grid.append(field(`${q.label} (${unit()})`, numIn(toUnit(v), (x) => set(Math.max(q.min, Math.min(q.max, fromUnit(x)))), { min: 0 })));
    else if (q.kind === 'number') grid.append(field(q.label, numIn(v, set, { min: q.min, max: q.max, step: q.step })));
    else grid.append(field(q.label, selIn(v, q.options.map((o) => [o, o]), set)));
  }
  sec('Size', grid);
  if (s.type === 'path') {
    box.append(el('p', { class: 'muted small' }, 'Drag the white points in the view to change the path. Click a small + to add a point. Select a point and press Delete to remove it.'));
    const rows = el('div', { class: 'ptable' });
    (s.points || []).forEach((p, i) => rows.append(el('div', { class: i === selPoint ? 'sel' : '' }, el('span', { class: 'muted' }, String(i + 1)),
      ...[0, 1, 2].map((k) => numIn(toUnit(p[k]), (x) => { p[k] = fromUnit(x); selPoint = i; upd(); })),
      el('button', { type: 'button', class: 'tiny', title: 'Remove point', onclick: () => { if (s.points.length > 2) { s.points.splice(i, 1); selPoint = -1; redo(); } } }, '✕'))));
    box.append(el('details', {}, el('summary', {}, `Point positions: right, up, towards you (${unit()})`), rows));
  }

  // LEDs
  const led = ledOf(s), own = (show.layout.leds || []).some((x) => x.id === led.id);
  const ls = el('select', { onchange: (e) => { s.led = e.target.value; s.order = null; redo(); } });
  const groups = {};
  for (const x of [...(show.layout.leds || []), ...LEDS]) {
    const g = (show.layout.leds || []).includes(x) ? 'Your LEDs' : x.group;
    if (!groups[g]) { groups[g] = el('optgroup', { label: g }); ls.append(groups[g]); }
    groups[g].append(el('option', { value: x.id }, x.label));
  }
  ls.value = led.id;
  sec('LEDs', field('LED type', ls));
  if (own) {
    const f = (label, k, o) => field(label, k === 'label' || k === 'chip' ? el('input', { type: 'text', value: led[k] || '', onchange: (e) => { led[k] = e.target.value; redo(); } }) : numIn(led[k], (v) => { led[k] = v; redo(); }, o));
    const n = f('Name', 'label'); box.append(n, el('div', { class: 'grid2' }, f('Chip', 'chip'), field('Colours', selIn(led.order.length === 4 ? 'RGBW' : 'RGB', [['RGB', 'RGB'], ['RGBW', 'RGBW']], (v) => { led.order = v; s.order = null; redo(); })),
      f('Voltage (V)', 'volts', { min: 1, max: 60 }), f('Power per pixel, full white (W)', 'watts', { min: 0.001, max: 100 }), f('Spacing between pixels (mm)', 'spacing', { min: 1, max: 10000 }),
      f('LED chips per pixel', 'leds', { min: 1, max: 100, step: 1 }), f('Pixels per power feed', 'inject', { min: 1, max: 5000, step: 1 }), f('Pixels per string (0 if sold by the reel)', 'count', { min: 0, step: 1 }), f('Metres per reel (0 if sold as strings)', 'reel', { min: 0 })),
      el('button', { type: 'button', class: 'tiny', onclick: () => { if (show.layout.shapes.some((x) => x !== s && x.led === led.id)) { alert('Another shape uses this LED type.'); return; } show.layout.leds = show.layout.leds.filter((x) => x !== led); s.led = LEDS[0].id; redo(); } }, 'Delete this LED type'));
  } else {
    box.append(el('p', { class: 'muted small' }, `${led.chip}, ${led.volts} V, ${led.order.length === 4 ? 'RGBW' : 'RGB'}, ${num2(led.spacing)} mm apart, about ${led.watts} W per pixel at full white, power every ${led.inject} pixels. Typical values: check your seller's numbers.`),
      el('button', { type: 'button', class: 'tiny', onclick: () => { const c = Object.assign(clone(led), { id: 'c' + newId(), label: led.label + ' (edited)', spacing: +led.spacing.toFixed(2) }); (show.layout.leds = show.layout.leds || []).push(c); s.led = c.id; redo(); } }, 'Change these values'));
  }
  box.append(el('div', { class: 'grid2' },
    field(def.multi ? 'LEDs per string' : 'Number of LEDs', selIn(s.fit, [['spacing', 'Fit to the length'], ['count', 'Set the number']], (v) => { if (v === 'count' && LAY.plan && LAY.plan.items[selShape]) s.count = LAY.plan.items[selShape].per_string; s.fit = v; redo(); })),
    ...(s.fit === 'count' ? [field(def.multi ? 'On each string' : 'LEDs', numIn(s.count, (v) => { s.count = Math.round(v); upd(); }, { min: 1, max: 20000, step: 1 }))] : []),
    field('Colour order', selIn(s.order || '', [['', `Usual (${led.order})`], ...perms(led.order.length === 4 ? 'RGBW' : 'RGB').map((o) => [o, o])], (v) => { s.order = v || null; upd(); }))));

  // position
  const vec = (k, i, label, isLen) => field(label, numIn(isLen ? toUnit(s[k][i]) : +s[k][i].toFixed(1), (v) => { s[k][i] = isLen ? fromUnit(v) : v; upd(); }));
  sec('Position', el('div', { class: 'grid3' }, vec('pos', 0, `Right (${unit()})`, true), vec('pos', 1, `Up (${unit()})`, true), vec('pos', 2, `Forward (${unit()})`, true),
    vec('rot', 0, 'Tip (°)'), vec('rot', 1, 'Turn (°)'), vec('rot', 2, 'Tilt (°)')));

  // wiring
  const w = [el('div', { class: 'grid2' }, field('First port', numIn(s.port || 0, (v) => { s.port = Math.round(v); if (v) s.chain = false; redo(); }, { min: 0, max: 256, step: 1 }), '0 = choose for me'),
    ...(def.multi ? [field('Strings per port', numIn(s.perPort, (v) => { s.perPort = Math.round(v); redo(); }, { min: 0, max: 512, step: 1 }), '0 = as many as fit')] : []))];
  if (def.multi) {
    const how = s.perPort === 1 ? 'own' : s.share === 'same data' ? 'split' : s.zigzag ? 'flip' : 'back';
    const pick = (v) => {
      s.share = v === 'split' ? 'same data' : 'one after another'; s.zigzag = v === 'flip'; if (v === 'own') s.perPort = 1; else if (s.perPort === 1 || (v === 'split' && s.perPort < 2)) s.perPort = v === 'split' ? 2 : 0; $('#showPorts').checked = true; redo(); };
    w.push(el('div', { class: 'joinhead' }, 'How strings are joined'), el('div', { class: 'joincards', role: 'group', 'aria-label': 'How strings are joined' }, ...JOIN_KINDS.map(([v, title, text]) => {
      const b = el('button', { type: 'button', class: 'joincard' + (v === how ? ' on' : ''), 'data-how': v, 'aria-pressed': String(v === how), onclick: () => pick(v) }); b.innerHTML = joinPic(v);
      b.append(el('b', {}, title), el('span', {}, text)); return b; })));
  }
  w.push(field('Pixels between power taps', numIn(s.tap || 0, (v) => { s.tap = Math.round(v); $('#showTaps').checked = true; redo(); }, { min: 0, max: 5000, step: 1 }), `0 = usual for these LEDs (${led.inject})`));
  w.push(field('Power taps go', selIn(s.tapAt || '', [['', 'At the same end as the port (easiest to reach)'], ['data', 'Where data enters each string']], (v) => { if (v) s.tapAt = v; else delete s.tapAt; $('#showTaps').checked = true; upd(); })));
  w.push(el('button', { type: 'button', class: 'tiny', onclick: () => setJoin(true) }, 'Join strings by hand in the 3D view'));
  if (selShape > 0 && !s.port) w.push(check('Continue from the shape above on the same port', s.chain, (v) => { s.chain = v; upd(); }));
  w.push(check('Data enters at the other end', s.reverse, (v) => { s.reverse = v; upd(); }));
  sec('Wiring', ...w);
  box.append(el('div', { class: 'row wrap end' },
    el('button', { type: 'button', onclick: () => { const c = clone(s); c.id = newId(); c.name = s.name.replace(/ \d+$/, '') + ' ' + (show.layout.shapes.length + 1); c.pos[0] += 0.5; show.layout.shapes.splice(selShape + 1, 0, c); pickShape(selShape + 1); layoutChanged(); } }, 'Duplicate'),
    el('button', { type: 'button', title: 'Earlier in the wiring order', onclick: () => moveShape(-1) }, '▲'), el('button', { type: 'button', title: 'Later in the wiring order', onclick: () => moveShape(1) }, '▼'),
    el('button', { type: 'button', class: 'danger', onclick: delShape }, 'Delete')));
  shapeReadout();
}
function moveShape(d) { const a = show.layout.shapes, j = selShape + d; if (j < 0 || j >= a.length) return; [a[j], a[selShape]] = [a[selShape], a[j]]; pickShape(j); layoutChanged(); }
function delShape() {
  const s = curShape(); if (!s) return;
  show.layout.shapes.splice(selShape, 1);
  if (show.layout.joins) show.layout.joins = show.layout.joins.filter((j) => ![j.to, j.from].some((x) => x.startsWith(s.id + ':')));
  const bare = [];                                         // clips that lit only this shape
  for (const p of show.programs) for (const c of p.clips || []) if (c.targets) { c.targets = c.targets.filter((x) => x !== s.id); if (!c.targets.length) bare.push([p, c]); }
  for (const [p, c] of bare) if (p.clips.length > 1 && c.over) p.clips.splice(p.clips.indexOf(c), 1); else delete c.targets;
  pickShape(Math.min(selShape, show.layout.shapes.length - 1)); renderEditor(); layoutChanged();
}

// ------------------------------------------------------------------ handles in the 3D view
const AX = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], AXC = ['#ff6b6b', '#6be38a', '#6ba8ff'];
const snap = (v) => { if (!$('#snapBox').checked) return v; const g = { ft: 0.0762, in: 0.0254, m: 0.05, cm: 0.05 }[unit()]; return Math.round(v / g) * g; };
const toWorld = (s, p) => V3.add(rotVec(rotMatrix(s.rot), p), s.pos);
const dirOf = (x, y, k) => { const l = Math.hypot(x, y); return { dx: x / l, dy: y / l, per: k / l }; };
function handles() {                                        // things that can be grabbed, in css pixels
  const s = curShape(); if (mode !== 'design' || !s || draft || join) return [];
  const out = [];
  if (s.type === 'path' && s.points) {
    const n = s.points.length, closed = s.params.closed === 'joined', w = s.points.map((p) => toWorld(s, p));
    w.forEach((p, i) => { const q = VIEW.project(p); if (q) out.push({ kind: 'point', i, x: q[0], y: q[1], world: p }); });
    for (let i = 0; i < (closed ? n : n - 1); i++) { const p = V3.mul(V3.add(w[i], w[(i + 1) % n]), 0.5), q = VIEW.project(p); if (q) out.push({ kind: 'mid', i, x: q[0], y: q[1], world: p }); }
  }
  const o = VIEW.project(s.pos); if (!o) return out;
  const k = VIEW.perPixel(o[2]) * 70;
  AX.forEach((a, i) => { const q = VIEW.project(V3.add(s.pos, V3.mul(a, k))); if (q && Math.hypot(q[0] - o[0], q[1] - o[1]) > 12) out.push({ kind: 'axis', i, x: q[0], y: q[1], ox: o[0], oy: o[1], ...dirOf(q[0] - o[0], q[1] - o[1], k) }); });
  return out;
}
function grab(x, y) { let best = null, bd = 13; for (const h of handles()) { const d = Math.hypot(h.x - x, h.y - y) - (h.kind === 'point' ? 3 : 0); if (d < bd) { bd = d; best = h; } } return best; }
function viewOverlay(c) {
  if (mode !== 'design' || !show) return;
  c.font = '12px system-ui, sans-serif'; c.textAlign = 'center';
  if (draft) {
    const pts = draft.map(VIEW.project).filter(Boolean); if (hover) pts.push([hover.x, hover.y]);
    c.strokeStyle = '#ffd166'; c.lineWidth = 2; c.beginPath(); pts.forEach((p, i) => (i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1]))); c.stroke();
    let len = 0; draft.forEach((p, i) => { if (i) len += V3.len(V3.sub(p, draft[i - 1])); const q = VIEW.project(p); if (q) { c.fillStyle = '#fff'; c.beginPath(); c.arc(q[0], q[1], 4, 0, 7); c.fill(); } });
    if (hover && hover.world && draft.length) { const d = V3.len(V3.sub(hover.world, draft[draft.length - 1])); c.fillStyle = '#ffd166'; c.fillText(`${fmtLen(d)} (total ${fmtLen(len + d)})`, hover.x, hover.y - 12); }
    return;
  }
  if (LAY.plan && ($('#showPorts').checked || $('#showTaps').checked || join)) drawWires(c, $('#showPorts').checked || !!join, $('#showTaps').checked);
  if (join) { drawEnds(c); return; }
  const s = curShape(); if (!s) { drawTip(c); return; }
  for (const h of handles()) {
    if (h.kind === 'axis') {
      c.strokeStyle = c.fillStyle = AXC[h.i]; c.lineWidth = 2.5; c.beginPath(); c.moveTo(h.ox, h.oy); c.lineTo(h.x, h.y); c.stroke();
      c.beginPath(); if (tool3 === 'move') c.arc(h.x, h.y, 6, 0, 7); else c.rect(h.x - 6, h.y - 6, 12, 12); c.fill();
    } else if (h.kind === 'point') { c.fillStyle = h.i === selPoint ? '#ffd166' : '#fff'; c.strokeStyle = '#000'; c.lineWidth = 1; c.beginPath(); c.arc(h.x, h.y, 6, 0, 7); c.fill(); c.stroke(); }
    else { c.fillStyle = 'rgba(255,255,255,.75)'; c.fillText('+', h.x, h.y + 4); }
  }
  drawTip(c);
}
function viewDrag(phase, x, y, e) {
  if (mode !== 'design' || !show) return false;
  if (join) { if (phase === 'hover') { const h = endAt(x, y), was = join.over; join.over = h; $('#ov').style.cursor = h ? 'pointer' : 'default'; if (was !== h) VIEW.dirty = true; join.mouse = [x, y]; if (join.from) VIEW.dirty = true; } return false; }
  if (phase === 'hover') {
    if (draft) { hover = { x, y, world: draftPoint(x, y) }; VIEW.dirty = true; }
    const was = over; over = !draft && wireView() ? stringAt(x, y) : null; if (over || was) VIEW.dirty = true;
    $('#ov').style.cursor = draft ? 'crosshair' : grab(x, y) ? 'grab' : 'default';
    return false;
  }
  const s = curShape();
  if (phase === 'start') {
    if (draft) return false;
    const h = grab(x, y);
    if (h) {
      if (h.kind === 'mid') { s.points.splice(h.i + 1, 0, unrotVec(rotMatrix(s.rot), V3.sub(h.world, s.pos))); selPoint = h.i + 1; drag = { kind: 'point', i: h.i + 1, world: h.world }; renderShape(); } else drag = Object.assign({}, h);
      if (drag.kind === 'point') { selPoint = drag.i; drag.axis = VIEW.facing(); }
    } else if (s && VIEW.tool === 'orbit' && VIEW.pick(x, y) === selShape && !e.pointerType.includes('touch')) {
      const i = VIEW.hitLed * 3; drag = { kind: 'body', axis: VIEW.facing(), depth: VIEW.pos[i + VIEW.facing()] };
      drag.from = VIEW.onPlane(x, y, drag.axis, drag.depth);
    } else return false;
    drag.x = x; drag.y = y; drag.pos = s.pos.slice(); drag.rot = s.rot.slice(); drag.moved = false;
    return true;
  }
  if (!drag || !s) return false;
  if (phase === 'move') {
    drag.moved = true;
    if (drag.kind === 'axis') {
      const ux = x - drag.x, uy = y - drag.y, along = ux * drag.dx + uy * drag.dy;
      if (tool3 === 'move') s.pos[drag.i] = +snap(drag.pos[drag.i] + along * drag.per).toFixed(4);
      else { let a = drag.rot[drag.i] + (ux - uy) * 0.6; if ($('#snapBox').checked) a = Math.round(a / 5) * 5; s.rot[drag.i] = ((a + 540) % 360) - 180; }
    } else if (drag.kind === 'body') {
      const p = VIEW.onPlane(x, y, drag.axis, drag.depth);
      if (p && drag.from) for (let i = 0; i < 3; i++) if (i !== drag.axis) s.pos[i] = +snap(drag.pos[i] + p[i] - drag.from[i]).toFixed(4);
    } else if (drag.kind === 'point') {
      const p = VIEW.onPlane(x, y, drag.axis, drag.world[drag.axis]);
      if (p) { for (let i = 0; i < 3; i++) if (i !== drag.axis) p[i] = snap(p[i]); s.points[drag.i] = unrotVec(rotMatrix(s.rot), V3.sub(p, s.pos)).map((v) => +v.toFixed(4)); }
    }
    layoutChanged(); VIEW.dirty = true;
    return true;
  }
  const was = drag; drag = null;
  if (was.moved || was.kind === 'point') renderShape();
  return true;
}

// ------------------------------------------------------------------ data wires and power taps in the 3D view, and joining strings by hand
let join = null;                                            // { from: an end, over, mouse } while joining
const endKey = (w) => `${show.layout.shapes[w.shape].id}:${w.str}`;
function arrow(c, p, q, color, size = 6) {
  const g = Math.atan2(q[1] - p[1], q[0] - p[0]); c.fillStyle = color; c.beginPath(); c.moveTo(q[0] + size * Math.cos(g), q[1] + size * Math.sin(g));
  for (const d of [2.5, -2.5]) c.lineTo(q[0] + size * Math.cos(g + d), q[1] + size * Math.sin(g + d)); c.closePath(); c.fill();
}
let over = null;                                            // { w: string under the pointer, x, y }
const portCol = (p, a = 1) => `rgba(${HUES[(p - 1) % HUES.length].map((v) => Math.round(v * 255)).join()},${a})`;
function stringAt(x, y) {
  let best = null, bd = 9;
  for (const w of LAY.wires.strings.slice(0, 1500)) {
    const pts = w.path.map(VIEW.project);
    for (let i = 0; i < Math.max(1, pts.length - 1); i++) {
      const p = pts[i], q = pts[i + 1] || p; if (!p || !q) continue; const dx = q[0] - p[0], dy = q[1] - p[1], L = dx * dx + dy * dy;
      const t = L ? Math.max(0, Math.min(1, ((x - p[0]) * dx + (y - p[1]) * dy) / L)) : 0, d = Math.hypot(p[0] + t * dx - x, p[1] + t * dy - y);
      if (d < bd - (best && p[2] > best.z ? 3 : 0)) { bd = d; best = { w, x, y, z: p[2] }; }
    }
  }
  return best;
}
// which way is "off the end" of a string on screen, so marks sit beyond it and not on top of it
function outward(w, side) {
  const P = w.path, q = VIEW.project(side === 'a' ? P[0] : P[P.length - 1]), r = VIEW.project(side === 'a' ? P[Math.min(3, P.length - 1)] : P[Math.max(0, P.length - 4)]); if (!q || !r) return null;
  const d = Math.hypot(q[0] - r[0], q[1] - r[1]); return { x: q[0], y: q[1], u: d > 3 ? [(q[0] - r[0]) / d, (q[1] - r[1]) / d] : [0, 1] };
}
function drawWires(c, data, power) {
  const W = LAY.wires; if (!W) return;
  const list = W.strings.slice(0, 1500).map((w) => ({ w, pts: w.path.map(VIEW.project) })).filter((o) => o.pts.every(Boolean)).map((o) => Object.assign(o, { z: o.pts.reduce((t, p) => t + p[2], 0) / o.pts.length }));
  const zs = list.map((o) => o.z), z0 = Math.min(...zs), z1 = Math.max(...zs), port = over && over.w.port;
  const see = (p, z) => (port ? (p === port ? 1 : 0.13) : z === undefined || z1 - z0 < 0.2 ? 0.95 : 0.95 - 0.6 * (z - z0) / (z1 - z0));      // far strings are fainter
  list.sort((a, b) => b.z - a.z); c.lineCap = 'round'; c.lineJoin = 'round';
  for (const { w, pts, z } of list) {
    c.strokeStyle = portCol(w.port, see(w.port, z)); c.lineWidth = w.port === port ? 4 : 2.5; c.beginPath(); pts.forEach((p, i) => (i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1]))); c.stroke();
    if (data) { const p = VIEW.project(w.mid[0]), q = VIEW.project(w.mid[1]); if (p && q && Math.hypot(q[0] - p[0], q[1] - p[1]) > 0.05) arrow(c, p, q, `rgba(255,255,255,${see(w.port, z)})`, 9); }
  }
  if (data) for (const l of W.links.slice(0, 1500)) {
    const p = VIEW.project(l.a), q = VIEW.project(l.b); if (!p || !q) continue; const al = see(l.port), dx = q[0] - p[0], dy = q[1] - p[1], d = Math.hypot(dx, dy) || 1;
    if (l.kind === 'split') { c.strokeStyle = `rgba(200,160,255,${port ? al : 0.45})`; c.lineWidth = 1.5; c.setLineDash([3, 5]); } else { c.strokeStyle = `rgba(255,209,102,${al})`; c.lineWidth = W.links.length > 24 ? 2 : 3.5; }
    c.beginPath(); c.moveTo(p[0], p[1]); c.lineTo(q[0], q[1]); c.stroke(); c.setLineDash([]);
    if (l.power) { const g = W.links.length > 24 ? 2 : 4, ox = -dy / d * g, oy = dx / d * g; c.strokeStyle = `rgba(255,80,70,${al})`; c.lineWidth = W.links.length > 24 ? 1.5 : 2.5; c.beginPath(); c.moveTo(p[0] + ox, p[1] + oy); c.lineTo(q[0] + ox, q[1] + oy); c.stroke(); }
    if (d > 22 && l.kind !== 'split') arrow(c, p, [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], `rgba(255,209,102,${al})`, 7);
  }
  c.font = 'bold 12px system-ui, sans-serif';
  const taken = new Set();
  if (data) {
    for (const { w, z } of list) if (w.label) {
      const o = outward(w, 'a'); if (!o) continue; const x = o.x + o.u[0] * 15, y = o.y + o.u[1] * 15; taken.add(w.shape + ':' + w.str); c.globalAlpha = Math.max(see(w.port, z), port ? 0 : 0.7);
      c.fillStyle = '#0d1117'; c.strokeStyle = portCol(w.port); c.lineWidth = 2; c.beginPath(); c.arc(x, y, 10, 0, 7); c.fill(); c.stroke(); c.fillStyle = '#fff'; c.fillText(String(w.port), x, y + 4); c.globalAlpha = 1;
    }
    const seen = new Set(list.map((o) => o.w.port));            // ports that start part way along a string
    for (let i = 0; i < VIEW.n && seen.size < 400; i++) { const pt = LAY.port[i]; if (seen.has(pt)) continue; seen.add(pt); const q = VIEW.project([VIEW.pos[i * 3], VIEW.pos[i * 3 + 1], VIEW.pos[i * 3 + 2]]); if (!q) continue;
      c.fillStyle = '#0d1117'; c.strokeStyle = portCol(pt); c.lineWidth = 2; c.beginPath(); c.arc(q[0], q[1] + 15, 10, 0, 7); c.fill(); c.stroke(); c.fillStyle = '#fff'; c.fillText(String(pt), q[0], q[1] + 19); }
  }
  if (power) drawTaps(c, list, taken, see);
  c.font = '12px system-ui, sans-serif';
}
function drawTaps(c, list, taken, see) {
  const T = LAY.plan.taps, by = new Map(list.map((o) => [o.w.shape + ':' + o.w.str, o])), few = T.length <= 60, near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]) < 0.002;
  for (const t of T.slice(0, 1500)) {
    const key = t.shape_index + ':' + (t.string - 1), o = by.get(key), q = VIEW.project(t.at); if (!q || !o) continue;
    const side = near(t.at, o.w.a) ? 'a' : near(t.at, o.w.b) ? 'b' : '', e = side && outward(o.w, side), far = side === 'a' && taken.has(key) ? 37 : 14;
    const x = e ? e.x + e.u[0] * far : q[0] + 14, y = e ? e.y + e.u[1] * far : q[1], al = see(o.w.port, o.z); c.globalAlpha = over ? al : Math.max(al, 0.7);
    c.fillStyle = '#e2342d'; c.strokeStyle = '#fff'; c.lineWidth = 1.5; c.beginPath(); c.arc(x, y, 9, 0, 7); c.fill(); c.stroke();
    c.fillStyle = '#fff'; c.beginPath(); for (const [a, b] of [[1.5, -6], [-3.8, 1], [-0.4, 1], [-1.5, 6], [3.8, -1], [0.4, -1]]) c.lineTo(x + a, y + b); c.closePath(); c.fill();
    if (few) { const ty = e && e.u[1] < -0.3 ? y - 14 : y + 22; c.lineWidth = 3; c.strokeStyle = '#05070a'; c.strokeText(`${num2(t.amps)} A`, x, ty); c.fillStyle = '#ffc9c5'; c.fillText(`${num2(t.amps)} A`, x, ty); }
    c.globalAlpha = 1;
  }
}
function tipLines(w) {
  const S = LAY.wires.strings, name = (x) => `${show.layout.shapes[x.shape].name} string ${x.str + 1}`, i = S.indexOf(w), chain = (x) => x.port === w.port, out = [`${name(w)}: port ${w.port}`];
  const up = w.b[1] - w.a[1], len = Math.hypot(...w.a.map((v, k) => w.b[k] - v)); if (len && Math.abs(up) > 0.5 * len) out.push(up > 0 ? 'Data runs up: in at the bottom, out at the top' : 'Data runs down: in at the top, out at the bottom');
  if (w.fed) out.push(`Data comes from the end of string ${S[i - 1].str + 1}`); if (S[i + 1] && S[i + 1].fed && !w.same) out.push(`Data goes on to string ${S[i + 1].str + 1}`);
  if (w.same) { const same = S.filter((x) => x.same && chain(x) && x.shape === w.shape && x !== w).map((x) => x.str + 1); if (same.length) out.push(`Same port and picture as string ${same.join(', ')}`); }
  const T = LAY.plan.taps.filter((t) => t.shape_index === w.shape && t.string === w.str + 1);
  if (T.length) out.push(`Power: ${T.map((t) => `${num2(t.amps)} A straight from the supply, at pixel ${t.pixel}`).join(', ')}`); else out.push('Power: passed on through the string before it');
  return out;
}
function drawTip(c) {
  if (!over || join) return;
  const L = tipLines(over.w); c.font = '13px system-ui, sans-serif'; const wd = Math.max(...L.map((t) => c.measureText(t).width)) + 20, hg = L.length * 18 + 12, B = $('#ov').getBoundingClientRect();
  const x = Math.max(4, Math.min(over.x + 16, B.width - wd - 4)), y = Math.max(4, Math.min(over.y + 16, B.height - hg - 4));
  c.fillStyle = 'rgba(16,22,30,.96)'; c.strokeStyle = portCol(over.w.port); c.lineWidth = 1.5; c.beginPath(); c.rect(x, y, wd, hg); c.fill(); c.stroke(); c.textAlign = 'left';
  L.forEach((t, i) => { c.fillStyle = i ? '#d5dbe3' : '#fff'; c.fillText(t, x + 10, y + 20 + i * 18); }); c.textAlign = 'center';
}

// one small picture for each way of joining strings
const JOIN_KINDS = [['own', 'One string per port', 'Every string has its own data wire and its own picture. Uses the most ports.'],
  ['flip', 'Up one, down the next', 'A short link joins neighbours at the far end, and every second string is flipped. Each has its own picture.'],
  ['back', 'End to start', 'All strings face the same way, so a data wire runs back to the start of the next. Each has its own picture.'],
  ['split', 'Split from one port', 'One port feeds two or more strings at once. They all show the same picture.']];
function joinPic(kind) {
  const X = [24, 58, 92, 126], col = { own: [0, 1, 2, 3], flip: [0, 0, 1, 1], back: [0, 0, 1, 1], split: [0, 1, 0, 1] }[kind], rgb = (i) => `rgb(${HUES[i].map((v) => Math.round(v * 255)).join()})`; let o = '';
  const tri = (x, y, up, f = '#fff') => `<path d="M${x - 5} ${y + (up ? 4 : -4)}h10l-5 ${up ? -9 : 9}z" fill="${f}"/>`;
  X.forEach((x, i) => {
    const down = kind === 'flip' && i % 2, c = rgb(col[i]); o += `<path d="M${x} 16V70" stroke="${c}" stroke-width="3" stroke-dasharray="0.1 6" stroke-linecap="round"/>` + tri(x, 43, !down);
    if (kind === 'own' || kind === 'split' || i % 2 === 0) o += `<circle cx="${x}" cy="83" r="8" fill="#0d1117" stroke="${c}" stroke-width="2"/><text x="${x}" y="87" text-anchor="middle" font-size="11" font-weight="bold" fill="#fff">${col[i] + 1}</text>`;
  });
  const J = 'stroke="#ffd166" stroke-width="3" fill="none"';
  if (kind === 'flip') for (const i of [0, 2]) o += `<path d="M${X[i]} 14V7H${X[i + 1]}V14" ${J}/>`;
  if (kind === 'back') for (const i of [0, 2]) o += `<path d="M${X[i]} 14V7H${X[i] + 17}V76H${X[i + 1]}V71" ${J}/>` + tri(X[i] + 17, 43, false, '#ffd166');
  if (kind === 'split') for (const i of [0, 1]) o += `<path d="M${X[i] + 5} ${90}q29 ${i ? 14 : 8} 58 0" stroke="#c8a0ff" stroke-width="1.5" stroke-dasharray="3 3" fill="none"/>`;
  return `<svg viewBox="0 0 150 100" aria-hidden="true">${o}</svg>`;
}
function ends() {                                           // both ends of every string, in css pixels
  const out = []; if (!LAY.wires) return out;
  for (const w of LAY.wires.strings) for (const side of ['a', 'b']) { const q = VIEW.project(w[side]); if (q) out.push({ w, side, x: q[0], y: q[1], z: q[2], id: endKey(w) + side }); }
  return out;
}
function endAt(x, y) { let best = null, bd = 15; for (const h of ends()) { const d = Math.hypot(h.x - x, h.y - y) + h.z * 0.3; if (Math.hypot(h.x - x, h.y - y) < 14 && (!best || d < bd)) { bd = d; best = h; } } return best; }
function drawEnds(c) {
  for (const h of ends()) {
    const on = join.over && join.over.id === h.id, from = join.from && join.from.id === h.id;
    c.beginPath(); c.arc(h.x, h.y, on || from ? 8 : 5, 0, 7); c.lineWidth = 2; c.strokeStyle = h.side === 'a' ? '#6be38a' : '#ffd166'; c.fillStyle = from ? '#ffd166' : 'rgba(10,14,20,.85)'; c.fill(); c.stroke();
    if (from && join.mouse) { c.setLineDash([5, 4]); c.beginPath(); c.moveTo(h.x, h.y); c.lineTo(join.mouse[0], join.mouse[1]); c.stroke(); c.setLineDash([]); }
  }
}
function joinMsg(note) { $('#joinMsg').textContent = note || (join.from ? 'Now click the end of the string it connects to. Data goes in at the end you click, so pick its far end to flip it.' : 'Yellow is where data leaves a string and green is where it enters. Click a yellow end, then an end of another string. Click a green end to cut or flip that string.'); VIEW.dirty = true; }
function setJoin(on) { if (on && draft) endDraft(false); join = on ? { from: null } : null; $('#joinBar').classList.toggle('hidden', !on); $('#joinBtn').classList.toggle('on', on); if (on) { $('#showPorts').checked = true; $('#ov').focus(); joinMsg(); } wiresChanged(); }
function addJoin(to, from, rev) { const L = show.layout; L.joins = (L.joins || []).filter((j) => j.to !== to); L.joins.push({ to, from, rev }); layoutChanged(); }
function clickEnd(h) {
  const w = h.w, key = endKey(w);
  if (w.same) { joinMsg('These strings are split from one wire, so they can\'t be joined by hand. Pick another choice under "How strings are joined" first.'); return; }
  if (!join.from) {
    if (h.side === 'b') { join.from = h; joinMsg(); return; }
    if (w.fed) { addJoin(key, '', w.rev); joinMsg('Cut. That string now has its own port. Click a yellow end to join it again.'); } else { addJoin(key, '', !w.rev); joinMsg('Flipped. Data now enters that string at its other end.'); }
    return;
  }
  const from = endKey(join.from.w);
  if (from === key) { join.from = null; joinMsg(); return; }
  for (let at = from, n = 0, L = LAY.wires.strings; at && n < 5000; n++) {               // would it go round in a circle?
    const i = L.findIndex((x) => endKey(x) === at); if (i < 0 || !L[i].fed) break; at = endKey(L[i - 1]); if (at === key) { join.from = null; joinMsg('That string already feeds the first one, so joining them would make a loop.'); return; }
  }
  addJoin(key, from, h.side === 'a' ? w.rev : !w.rev); join.from = null; joinMsg('Joined. Click another yellow end to carry on.');
}

// drawing a custom path: click points on the flat plane facing you
function draftPoint(x, y) {
  const ax = VIEW.facing(), at = draft.length ? draft[0][ax] : ax === 1 ? 0 : VIEW.cam.target[ax] && VIEW.bounds ? (VIEW.bounds.lo[ax] + VIEW.bounds.hi[ax]) / 2 : 0;
  const p = VIEW.onPlane(x, y, ax, at);
  return p && p.map((v, i) => (i === ax ? at : snap(v)));
}
function startDraft() { if (join) setJoin(false); draft = []; hover = null; if (Math.abs(VIEW.cam.pitch) > 0.05 || Math.abs(Math.sin(2 * VIEW.cam.yaw)) > 0.05) VIEW.look('front'); VIEW.flat = true; viewButtons(); $('#draftBar').classList.remove('hidden'); $('#ov').focus(); VIEW.dirty = true; }
function endDraft(keep) {
  const pts = draft; draft = null; hover = null; $('#draftBar').classList.add('hidden'); VIEW.dirty = true;
  if (!keep || !pts || pts.length < 2) return;
  const c = [0, 1, 2].map((i) => +((Math.min(...pts.map((p) => p[i])) + Math.max(...pts.map((p) => p[i]))) / 2).toFixed(4));
  show.layout.shapes.push(makeShape('path', { pos: c, points: pts.map((p) => V3.sub(p, c).map((v) => +v.toFixed(4))), params: { closed: $('#draftClosed').checked ? 'joined' : 'open' } }));
  pickShape(show.layout.shapes.length - 1); layoutChanged();
}
function viewPick(x, y) {
  if (mode !== 'design') return;
  if (draft) { const p = draftPoint(x, y), l = draft[draft.length - 1]; if (p && !(l && V3.len(V3.sub(p, l)) < 1e-3)) draft.push(p); VIEW.dirty = true; return; }
  if (join) { const h = endAt(x, y); if (h) clickEnd(h); else { join.from = null; joinMsg(); } return; }
  const i = VIEW.pick(x, y); if (i >= 0 && i !== selShape) pickShape(i);
}
function viewButtons() {
  document.querySelectorAll('[data-tool]').forEach((b) => b.classList.toggle('on', b.dataset.tool === VIEW.tool));
  document.querySelectorAll('[data-g]').forEach((b) => b.classList.toggle('on', b.dataset.g === tool3));
  $('#flatBtn').textContent = VIEW.flat ? 'Flat' : 'Perspective'; $('#flatBtn').title = VIEW.flat ? 'Flat is on: everything is drawn at one scale, like a blueprint. Good for lining things up. Click for Perspective, which shows depth like your eye does.' : 'Perspective is on: closer lights look bigger, like your eye sees them. Click for Flat, which draws everything at one scale, like a blueprint.'; $('#spinBtn').classList.toggle('on', VIEW.spin); VIEW.dirty = true;
}

// ------------------------------------------------------------------ starting points for new shows
function template(kind) {
  const L = { unit: show ? show.layout.unit : 'ft', leds: [], shapes: [] }, keep = selShape; selShape = -1;
  const add = (type, name, led, pos, params, over = {}) => { const s = makeShape(type, { name, led, pos, ...over }); Object.assign(s.params, params); L.shapes.push(s); return s; };
  const ft = 0.3048, clip = (effect, duration, params, over) => Object.assign(newClip(effect), { duration }, over, { params: Object.assign(defaults(effect), params) });
  const R = [255, 0, 0, 0], G = [0, 255, 0, 0], W = [255, 255, 255, 0], WARM = [255, 140, 40, 0];
  let programs = null;
  if (kind === 'tree' || kind === 'yard') {
    const t = add('tree', 'Tree', 'bullet-12v-100', [0, 4 * ft, 0], { strings: 16, height: 8 * ft, bottom: 5 * ft, top: 0.4 * ft });
    const star = add('star', 'Star', 'ws2815-60', [0, 8.8 * ft, 0], { diameter: 1.6 * ft });
    programs = [{ name: 'Candy cane tree', clips: [clip('spiral', 20, { colors: [R, W], count: 1, turns: 1.5, speed: 0.12 }), clip('twinkle', 20, { colors: [W, WARM], background: WARM, speed: 1 }, { over: true, targets: [star.id] })] },
      { name: 'Snowfall', clips: [clip('snow', 30, { background: [0, 0, 60, 0], color: W, count: 5 }), clip('pulse', 30, { colors: [W], low: 0.3 }, { over: true, targets: [star.id] })] }];
    if (kind === 'yard') {
      for (const [n, x] of [['Cane left', -6], ['Cane right', 6]]) add('cane', n, 'ws2815-60', [x * ft, 2 * ft, 0], { height: 4 * ft, width: 1.4 * ft }, { rot: [0, x > 0 ? 180 : 0, 0] });
      for (const [n, x] of [['Arch left', -11], ['Arch right', 11]]) add('arch', n, 'bullet-12v-75', [x * ft, 0, 0], { width: 6 * ft, height: 3 * ft });
      const ids = L.shapes.slice(2).map((s) => s.id);
      programs[0].clips.push(clip('chase', 20, { colors: [R, W], spacing: 8, length: 4, speed: 8 }, { over: true, targets: ids }));
      programs[1].clips.push(clip('sparkle', 30, { background: [0, 0, 70, 0], color: W, rate: 0.4 }, { over: true, targets: ids }));
    }
    void t;
  } else if (kind === 'house') {
    const roof = add('path', 'Roofline', 'bullet-12v-75', [0, 10 * ft, 0], { closed: 'open' }, { points: [[-15, -1.5, 0], [-9, 3.5, 0], [-3, -1.5, 0], [15, -1.5, 0]].map((p) => p.map((v) => v * ft)) });
    const ice = add('curtain', 'Icicles', 'bullet-12v-75', [6 * ft, 7.6 * ft, 0], { width: 17 * ft, strings: 30, drop: 1.6 * ft, pattern: 'icicles' });
    const wins = [['Window 1', -9], ['Window 2', 1.5], ['Window 3', 11.5]].map(([n, x]) => add('rect', n, 'ws2815-30', [x * ft, 4.6 * ft, 0], { width: 3 * ft, height: 3.6 * ft }));
    const door = add('arch', 'Door', 'ws2815-30', [6.5 * ft, 0, 0], { width: 3.6 * ft, height: 7 * ft });
    const wreath = add('circle', 'Wreath', 'ws2815-60', [-9 * ft, 9.6 * ft, 0.1], { diameter: 1.8 * ft });
    programs = [{ name: 'Classic', clips: [clip('chase', 30, { colors: [R, W], spacing: 10, length: 5, speed: 8 }, { targets: [roof.id] }), clip('snow', 30, { background: [0, 0, 45, 0], color: W, count: 3 }, { over: true, targets: [ice.id] }),
      clip('twinkle', 30, { colors: [WARM, W], background: [90, 45, 8, 0], density: 0.4 }, { over: true, targets: [...wins, door].map((s) => s.id) }), clip('spin', 30, { colors: [R, G], count: 4, speed: 0.1, blend: 'hard' }, { over: true, targets: [wreath.id] })] }];
  }
  selShape = keep;
  return { layout: L, ...(programs ? { programs } : {}) };
}

// ------------------------------------------------------------------ build plan
function renderPlan() {
  const box = $('#planBody'), p = LAY.plan, L = show.layout; box.innerHTML = '';
  if (!p || !p.leds) { box.append(el('p', {}, 'Add shapes in the Design tab first.')); return; }
  const o = L.plan = L.plan || {}, upd = () => { scheduleSave(); compileLayout(); };
  const card = (big, small) => el('div', { class: 'card' }, el('b', {}, big), el('span', {}, small));
  const sup = p.supplies, tbl = (head, rows) => el('div', { class: 'scroll' }, table(head, rows));
  box.append(el('div', { class: 'cards' }, card(num2(p.leds, 0), p.leds === p.pixels ? 'LED pixels' : `LED pixels (${num2(p.pixels, 0)} controlled separately)`),
    card(`${p.controller.count} × ${p.controller.label}`, `${p.ports} ports used, ${p.controller.spare} spare`), card(`${num2(p.watts, 0)} W`, `brightest case, all LEDs white at ${num2(p.level)}%`),
    card(sup.map((s) => `${s.count} × ${s.size} W`).join(' + '), 'power supplies')));
  for (const w of LAY.warnings) box.append(el('p', { class: 'warn' }, w));
  box.append(el('h3', {}, 'Planning choices'), el('div', { class: 'grid4' },
    field('Brightest you will run them (%)', numIn(o.level ?? 100, (v) => { o.level = v; upd(); }, { min: 1, max: 100 }), 'The show brightness setting can limit this too'),
    field('Spare power supply capacity (%)', numIn(o.reserve ?? 20, (v) => { o.reserve = v; upd(); }, { min: 0, max: 60 })),
    field(`Power supply to lights (${unit()})`, numIn(toUnit(o.feed ?? 3), (v) => { o.feed = Math.max(0.1, fromUnit(v)); upd(); }, { min: 0 }), 'Length of each feed wire'),
    ...sup.map((s) => field(`${s.volts} V supply size`, selIn(String((o.supply || {})[s.volts] || ''), [['', 'Choose for me'], ...s.sizes.map((x) => [String(x), `${x} W`])], (v) => { (o.supply = o.supply || {})[s.volts] = +v || null; upd(); })))));
  box.append(el('h3', {}, 'Lights'), tbl(['Shape', 'LED type', 'Strings', 'LEDs', `Length (${unit()})`, 'Spacing (mm)', 'Volts', 'Watts', 'Amps'],
    p.items.map((i) => [i.name, i.led, i.strings, i.leds, toUnit(i.length), num2(i.spacing * 1000), i.volts, num2(i.watts), num2(i.amps)])));
  box.append(el('div', { class: 'caution' }, el('b', {}, 'Before you buy or wire anything: '), 'These numbers are estimates for planning. LED power varies by seller, so measure a string before you buy supplies. Join the ground (negative) of every supply to the controller ground, but never join the positive outputs of two supplies. Fuse every feed, use outdoor-rated parts outside, and have mains wiring done by someone qualified.'));
  box.append(el('h3', {}, 'What to buy'), tbl(['Item', 'Needed', 'Buy'], [...p.shop.map((s) => [s.label, `${num2(s.leds, 0)} pixels`, s.buy || `${num2(s.leds, 0)} pixels`]),
    ...sup.map((s) => [`${s.volts} V power supply`, `${num2(s.watts, 0)} W, ${num2(s.amps)} A`, `${s.count} × ${s.size} W (${num2(s.load, 0)}% loaded)`]),
    [`${p.controller.label} controller`, `${p.ports} ports`, `${p.controller.count}`]]),
    el('p', { class: 'muted small' }, 'Pack counts add up the pixels. Joining part-used strings means cutting and soldering, so buy a spare. Controllers for this design: ' + p.controllers.map((c) => `${c.count} × ${c.label} (${c.ports} ports)`).join(' or ') + '.'));
  box.append(el('h3', {}, 'Power wiring'), tbl(['Shape', 'Power feeds', 'Amps per feed', 'Wire', 'Voltage drop', 'Fuse'],
    p.items.map((i) => [i.name, i.feeds, num2(i.feed_amps), i.wire_ok ? `${i.awg} AWG` : 'Move the supply closer or add feeds', `${num2(i.drop)}%`, `${i.fuse} A`])),
    el('p', { class: 'muted small' }, `Mains draw at the brightest: about ${num2(p.mains.v120)} A at 120 V, or ${num2(p.mains.v230)} A at 230 V.`));
  box.append(el('details', { class: 'taps' }, el('summary', {}, `Where to connect power: ${p.taps.length} taps`), tbl(['Shape', 'String', 'At pixel', 'Feeds', 'Volts', 'Amps'], p.taps.map((t) => [t.shape, t.string, t.pixel, `${t.px} pixels`, t.volts, num2(t.amps)])),
    el('p', { class: 'muted small' }, 'Tick Power taps in the Design tab to see them in the 3D view. Pixel 1 is the same end of every string. Each tap is a wire straight from the supply. Where a string has its own tap, join only data and ground to the string before it, and leave the positive (+) wire unconnected at that join.')));
  box.append(el('h3', {}, 'Data wiring'), tbl(['Controller', 'Port', 'Shape', 'Strings', 'LEDs along the run', 'Pixels', 'Colour order', 'Note'],
    p.wiring.map((w) => [w.controller, w.port, w.shape, runText(w), `${w.first} to ${w.last}`, w.pixels, w.order,
      [w.after ? 'follows the run above on this port' : '', w.copies > 1 ? `split to ${w.copies} strings` : ''].filter(Boolean).join(', ')])),
    el('p', { class: 'muted small' }, `Busiest port: ${num2(p.port.bytes, 0)} of ${num2(p.port.size * 3, 0)} data bytes. A K16 plays at most about ${p.port.fps} frames per second at this port size.`
      + (p.port.smaller ? ' This design also fits 512 lights per port, which plays faster. Change it in Controller settings.' : '')));
}
// strings in the order data passes through them
const runText = (w) => (w.strings.length > 6 && !w.flipped.length && w.strings.every((v, i) => !i || v === w.strings[i - 1] + 1) ? `${w.strings[0]} to ${w.strings[w.strings.length - 1]}` : w.strings.map((v) => v + (w.flipped.includes(v) ? ' (flipped)' : '')).join(', then '));
function planCsv() {
  const p = LAY.plan, q = (v) => `"${String(v).replace(/"/g, '""').replace(/^([=+\-@])/, "'$1")}"`, rows = [['Lights'], ['Shape', 'LED type', 'Strings', 'LEDs', 'Length m', 'Spacing mm', 'Volts', 'Watts', 'Amps', 'Power feeds', 'Amps per feed', 'Wire AWG', 'Fuse A'],
    ...p.items.map((i) => [i.name, i.led, i.strings, i.leds, i.length.toFixed(2), (i.spacing * 1000).toFixed(1), i.volts, i.watts.toFixed(1), i.amps.toFixed(1), i.feeds, i.feed_amps.toFixed(1), i.wire_ok ? i.awg : 'too long', i.fuse]), [],
    ['Buy'], ...p.shop.map((s) => [s.label, s.leds + ' pixels', s.buy]), ...p.supplies.map((s) => [`${s.volts} V power supply`, `${s.size} W`, s.count]), [p.controller.label, p.ports + ' ports', p.controller.count], [],
    ['Power taps'], ['Shape', 'String', 'At pixel', 'Feeds pixels', 'Volts', 'Amps'], ...p.taps.map((t) => [t.shape, t.string, t.pixel, t.px, t.volts, t.amps.toFixed(1)]), [],
    ['Data wiring'], ['Controller', 'Port', 'Shape', 'Strings', 'First LED', 'Last LED', 'Pixels', 'Colour order'], ...p.wiring.map((w) => [w.controller, w.port, w.shape, runText(w), w.first, w.last, w.pixels, w.order])];
  const a = el('a', { href: URL.createObjectURL(new Blob(['\ufeff' + rows.map((r) => r.map(q).join(',')).join('\r\n')], { type: 'text/csv' })), download: `${showName} plan.csv` }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

// ------------------------------------------------------------------ tabs and buttons
function setMode(m) {
  if (draft) endDraft(false);
  if (join) setJoin(false);
  if (m !== 'animate') closeStudio();
  mode = ['design', 'animate', 'plan'].includes(m) ? m : 'design'; localStorage.lastMode = mode;
  document.body.dataset.mode = mode; wiresChanged();
  document.querySelectorAll('[data-mode-btn]').forEach((b) => b.classList.toggle('on', b.dataset.modeBtn === mode));
  PV.shown = -1; PV.frame = null; VIEW.dirty = true;
  if (mode === 'plan') renderPlan(); else { if (designColors()) paintShapes(); if (mode === 'design') { renderShapes(); renderShape(); } else renderEditor(); }
}
function initDesign() {
  document.querySelectorAll('[data-mode-btn]').forEach((b) => { b.onclick = () => setMode(b.dataset.modeBtn); });
  const add = $('#addShape'); for (const d of Object.values(SHAPES)) add.append(el('option', { value: d.type }, d.label));
  add.onchange = () => { const t = add.value; add.value = ''; if (t) addShape(t); };
  $('#unitSel').onchange = (e) => { show.layout.unit = e.target.value; scheduleSave(); renderShape(); };
  document.querySelectorAll('[data-tool]').forEach((b) => { b.onclick = () => { VIEW.tool = b.dataset.tool; viewButtons(); }; });
  document.querySelectorAll('[data-g]').forEach((b) => { b.onclick = () => { tool3 = b.dataset.g; viewButtons(); }; });
  document.querySelectorAll('[data-look]').forEach((b) => { b.onclick = () => VIEW.look(b.dataset.look); });
  $('#fitBtn').onclick = () => VIEW.fit(); $('#flatBtn').onclick = () => { VIEW.flat = !VIEW.flat; viewButtons(); }; $('#spinBtn').onclick = () => { VIEW.spin = !VIEW.spin; viewButtons(); };
  $('#helpBtn').onclick = () => $('#viewHelp').classList.toggle('hidden');
  $('#showAnim').onchange = () => { PV.shown = -1; PV.frame = null; wiresChanged(); }; $('#showPorts').onchange = $('#showTaps').onchange = wiresChanged;
  $('#ov').addEventListener('pointerleave', () => { if (over) { over = null; VIEW.dirty = true; } });
  $('#joinBtn').onclick = () => setJoin(!join); $('#joinDone').onclick = () => setJoin(false); $('#joinReset').onclick = () => { delete show.layout.joins; join.from = null; layoutChanged(); joinMsg('All joins made by hand are gone.'); };
  $('#draftDone').onclick = () => endDraft(true); $('#draftCancel').onclick = () => endDraft(false); $('#draftUndo').onclick = () => { draft.pop(); VIEW.dirty = true; };
  $('#planCsv').onclick = planCsv; $('#planPrint').onclick = () => window.print();
  $('#ov').addEventListener('dblclick', () => { if (draft) endDraft(true); });
  window.addEventListener('keydown', (e) => {
    if (mode !== 'design' || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) || document.querySelector('dialog[open]')) return;
    if (join && e.key === 'Escape') { if (join.from) { join.from = null; joinMsg(); } else setJoin(false); return; }
    if (draft) { if (e.key === 'Enter') endDraft(true); else if (e.key === 'Escape') endDraft(false); else if (e.key === 'Backspace') { draft.pop(); VIEW.dirty = true; } else return; e.preventDefault(); return; }
    if (e.key === 'Delete' || e.key === 'Backspace') {
      const s = curShape(); if (!s) return; e.preventDefault();
      if (s.type === 'path' && selPoint >= 0) { if (s.points.length > 2) { s.points.splice(selPoint, 1); selPoint = -1; renderShape(); layoutChanged(); } } else if (confirm(`Delete "${s.name}"?`)) delShape();
    }
  });
  VIEW.onPick = viewPick; VIEW.onDrag = (...a) => (STU && mode === 'animate' ? stuDrag(...a) : viewDrag(...a)); VIEW.overlay = (c) => { viewOverlay(c); stuOverlay(c); }; viewButtons();
}
