'use strict';
// Tree Show Maker front end. No external libraries.
const $ = (s, el = document) => el.querySelector(s);
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null) e.setAttribute(k, v);
  }
  for (const k of kids) e.append(k);
  return e;
};
const enc = encodeURIComponent;
async function api(method, url, body) {
  const r = await fetch(url, { method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) throw new Error((await r.text()) || r.statusText);
  return r.json();
}

let CAT = {}, CAT_LIST = [], DEF_TREE = {}, DEVS = {};
const devOf = (t) => DEVS[t.device] || DEVS.k16;
const maxPixels = (lights, order) => Math.floor(lights * 3 / order.length);
function perms(s) { return s.length < 2 ? [s] : [...s].flatMap((ch, i) => perms(s.slice(0, i) + s.slice(i + 1)).map((r) => ch + r)); }
let showName = null, show = null, selProg = 0, selClip = 0;
let saveTimer = null;

// ------------------------------------------------------------------ helpers
const clone = (o) => JSON.parse(JSON.stringify(o));
const progDur = (p) => (p.clips || []).reduce((a, c) => a + (+c.duration || 0), 0);
const fmtDur = (s) => { s = Math.round(s); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
const hex2 = (n) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, '0');
const toHex = (c) => '#' + hex2(c[0]) + hex2(c[1]) + hex2(c[2]);
const fromHex = (h, w) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16), w];
const swatchCss = (c) => `rgb(${Math.min(255, c[0] + c[3])},${Math.min(255, c[1] + c[3] * 0.92)},${Math.min(255, c[2] + c[3] * 0.8)})`;
const speedFor = (fps) => Math.round(100 - 200 / fps);
function defaults(effect) { const o = {}; for (const p of CAT[effect].params) o[p.name] = clone(p.default); return o; }
function newClip(effect = 'twinkle') { return { effect, duration: 20, fade: 0, seed: Math.floor(Math.random() * 1e6), params: defaults(effect) }; }

// ------------------------------------------------------------------ shows
async function refreshShows(pick) {
  const list = await api('GET', '/api/shows');
  const sel = $('#showSel');
  sel.innerHTML = '';
  for (const s of list) sel.append(el('option', { value: s.name }, s.name));
  const name = list.some((s) => s.name === pick) ? pick : (list[0] && list[0].name);
  if (name) await openShow(name);
}
async function openShow(name) {
  show = await api('GET', '/api/shows/' + enc(name));
  show.tree = Object.assign({}, DEF_TREE, show.tree || {});
  show.programs = show.programs || [];
  showName = name; localStorage.lastShow = name;
  $('#showSel').value = name;
  selProg = 0; selClip = 0;
  renderAll(); invalidatePreview();
}
async function flushSave() {          // write any pending edit now (before renaming)
  if (!saveTimer) return;
  clearTimeout(saveTimer); saveTimer = null;
  await api('PUT', '/api/shows/' + enc(showName), show); $('#saveState').textContent = 'saved';
}
function scheduleSave() {
  $('#saveState').textContent = 'saving…';
  clearTimeout(saveTimer);
  saveTimer = setTimeout(async () => {
    saveTimer = null;
    try { await api('PUT', '/api/shows/' + enc(showName), show); $('#saveState').textContent = 'saved'; }
    catch (e) { $('#saveState').textContent = 'save failed: ' + e.message; }
  }, 700);
}
function changed(preview = true) { scheduleSave(); renderPrograms(); if (preview) invalidatePreview(); }

// ------------------------------------------------------------------ programs pane
function renderPrograms() {
  const ol = $('#programs');
  ol.innerHTML = '';
  show.programs.forEach((p, i) => {
    ol.append(el('li', { class: i === selProg ? 'sel' : '', onclick: () => { selProg = i; selClip = 0; renderAll(); invalidatePreview(); } },
      el('span', { class: 'num' }, String(i + 1)), el('span', { class: 'pname' }, p.name || 'Untitled'), el('span', { class: 'dur' }, fmtDur(progDur(p)))));
  });
}
function progAction(fn) { fn(); renderAll(); changed(); }
function bindProgramButtons() {
  $('#addProg').onclick = () => progAction(() => { show.programs.splice(selProg + 1, 0, { name: 'New program', clips: [newClip()] }); selProg++; selClip = 0; });
  $('#dupProg').onclick = () => progAction(() => { if (!show.programs[selProg]) return; const p = clone(show.programs[selProg]); p.name += ' copy'; show.programs.splice(selProg + 1, 0, p); selProg++; });
  $('#upProg').onclick = () => progAction(() => { if (selProg > 0) { const a = show.programs; [a[selProg - 1], a[selProg]] = [a[selProg], a[selProg - 1]]; selProg--; } });
  $('#downProg').onclick = () => progAction(() => { const a = show.programs; if (selProg < a.length - 1) { [a[selProg + 1], a[selProg]] = [a[selProg], a[selProg + 1]]; selProg++; } });
  $('#delProg').onclick = () => { const p = show.programs[selProg]; if (p && confirm(`Delete program "${p.name}"?`)) progAction(() => { show.programs.splice(selProg, 1); selProg = Math.max(0, selProg - 1); selClip = 0; }); };
}

// ------------------------------------------------------------------ editor pane
function renderEditor() {
  const p = show.programs[selProg];
  const pane = $('#editPane');
  pane.style.visibility = p ? 'visible' : 'hidden';
  if (!p) return;
  $('#progName').value = p.name || '';
  const box = $('#clips');
  box.innerHTML = '';
  p.clips.forEach((c, i) => box.append(clipCard(p, c, i)));
}
function clipCard(p, c, i) {
  const card = el('div', { class: 'clip' + (i === selClip ? ' sel' : '') });
  const effSel = el('select', { onclick: (e) => e.stopPropagation(), onchange: (e) => {
    c.effect = e.target.value; c.params = defaults(c.effect); selClip = i;
    if (c.effect === 'tester') { c.params.last = show.tree.ports; c.duration = testerPass(c); c.fade = 0; } renderEditor(); changed(); } });
  const isRec = c.effect === 'recording';
  for (const e of CAT_LIST) if (isRec ? e.name === 'recording' : !e.hidden) effSel.append(el('option', { value: e.name }, e.label));
  effSel.value = c.effect;
  if (isRec) effSel.disabled = true;
  const num = (key, label, min, max, step) => el('label', { onclick: (e) => e.stopPropagation() }, label,
    el('input', { type: 'number', min, max, step, value: c[key], onchange: (e) => { c[key] = Math.max(min, Math.min(max, +e.target.value || 0)); e.target.value = c[key];
      if (key === 'duration' && c.effect === 'recording') { recFix(c, Math.round(c.duration * show.tree.fps)); renderEditor(); } changed(); } }));
  const btn = (txt, title, fn) => el('button', { class: 'tiny', type: 'button', title, onclick: (e) => { e.stopPropagation(); fn(); renderEditor(); changed(); } }, txt);
  const head = el('div', { class: 'cliphead', onclick: () => { selClip = selClip === i ? -1 : i; renderEditor(); } },
    el('span', { class: 'cnum' }, String(i + 1)), effSel,
    num('duration', 'secs', 0.5, 3600, 0.5), num('fade', 'fade-in', 0, 30, 0.5),
    btn('▲', 'Move up', () => { if (i > 0) { [p.clips[i - 1], p.clips[i]] = [p.clips[i], p.clips[i - 1]]; selClip = i - 1; } }),
    btn('▼', 'Move down', () => { if (i < p.clips.length - 1) { [p.clips[i + 1], p.clips[i]] = [p.clips[i], p.clips[i + 1]]; selClip = i + 1; } }),
    btn('⧉', 'Duplicate', () => { p.clips.splice(i + 1, 0, clone(c)); selClip = i + 1; }),
    btn('✕', 'Delete clip', () => { if (p.clips.length > 1 || confirm('Delete the last clip?')) { p.clips.splice(i, 1); selClip = Math.min(selClip, p.clips.length - 1); } }));
  card.append(head);
  if (i === selClip) card.append(clipBody(c));
  return card;
}
function recFix(c, frames) {          // keep a recording's start/frames inside the file and its duration in step
  const q = c.params, total = q.total || 1;
  q.start = Math.max(0, Math.min(total - 1, Math.round(+q.start || 0)));
  q.frames = Math.max(1, Math.min(total - q.start, Math.round(frames ?? q.frames) || 1));
  c.duration = +(q.frames / show.tree.fps).toFixed(3);
}
function recordingBody(c) {
  const q = c.params, fps = show.tree.fps;
  const body = el('div', { class: 'clipbody' }, el('div', { class: 'desc' }, CAT.recording.desc),
    el('div', { class: 'recinfo' }, `From ${q.file || 'an imported file'}, program ${q.program}: ${q.total} frames `
      + `(${fmtTime(q.total / fps)} at ${fps} fps), ${q.lights} lights per port mode.`));
  const num = (name, label, max) => {
    const n = el('input', { type: 'number', min: name === 'frames' ? 1 : 0, max, step: 1, value: q[name] });
    n.onchange = () => { q[name] = +n.value || 0; recFix(c, name === 'frames' ? q.frames : undefined); renderEditor(); changed(); };
    return el('div', { class: 'param' }, el('div', { class: 'plabel' }, label), n);
  };
  body.append(num('start', 'First frame (0 = start of the recording)', q.total - 1),
    num('frames', `Frames to play (now ${fmtTime(q.frames / fps)}; a longer clip repeats them)`, q.total));
  return body;
}
function clipBody(c) {
  const def = CAT[c.effect];
  c.params = Object.assign(defaults(c.effect), c.params || {});
  if (c.effect === 'recording') return recordingBody(c);
  const body = el('div', { class: 'clipbody' }, el('div', { class: 'desc' }, def.desc || ''));
  for (const prm of def.params) body.append(paramWidget(c, prm));
  if (c.effect === 'tester') {
    body.append(el('button', { type: 'button', class: 'tiny', onclick: () => { c.duration = testerPass(c); renderEditor(); changed(); } }, 'Set clip length to test every port once'));
    return body;
  }
  body.append(el('button', { type: 'button', class: 'tiny', title: 'Change the random pattern (twinkles, meteors, snow...)',
    onclick: () => { c.seed = Math.floor(Math.random() * 1e6); changed(); } }, '🎲 New random pattern'));
  return body;
}
const testerPass = (c) => {                // seconds to test every port in the range once
  const q = c.params, lim = (x) => Math.max(1, Math.min(show.tree.ports, Math.round(x)));
  return (Math.abs(lim(q.last) - lim(q.first)) + 1) * q.seconds;
};
function paramWidget(c, prm) {
  const wrap = el('div', { class: 'param' }, el('div', { class: 'plabel' }, prm.label));
  const set = (v) => { c.params[prm.name] = v; changed(); };
  const v = c.params[prm.name];
  if (prm.type === 'number') {
    const n = el('input', { type: 'number', min: prm.min, max: prm.max, step: prm.step, value: v });
    const r = el('input', { type: 'range', min: prm.min, max: prm.max, step: prm.step, value: v });
    r.oninput = () => { n.value = r.value; set(+r.value); };
    n.onchange = () => { const x = Math.max(prm.min, Math.min(prm.max, +n.value || 0)); n.value = x; r.value = x; set(x); };
    wrap.append(el('div', { class: 'numrow' }, r, n));
  } else if (prm.type === 'select') {
    const s = el('select', { onchange: (e) => set(e.target.value) });
    for (const o of prm.options) s.append(el('option', { value: o }, o));
    s.value = v; wrap.append(s);
  } else if (prm.type === 'bool') {
    wrap.firstChild.remove();
    wrap.append(el('label', { class: 'row' }, el('input', { type: 'checkbox', ...(v ? { checked: '' } : {}), onchange: (e) => { set(e.target.checked); } }), prm.label));
  } else if (prm.type === 'color') {
    wrap.append(colorRow(v, (nv) => set(nv)));
  } else if (prm.type === 'colors') {
    const list = v.map((x) => x.slice());
    const redraw = () => {
      wrap.querySelectorAll('.colorrow, .addc').forEach((x) => x.remove());
      list.forEach((col, j) => {
        const row = colorRow(col, (nv) => { list[j] = nv; set(list.map((x) => x.slice())); });
        if (list.length > 1) row.append(el('button', { type: 'button', class: 'tiny', title: 'Remove colour', onclick: () => { list.splice(j, 1); set(list.map((x) => x.slice())); redraw(); } }, '✕'));
        wrap.append(row);
      });
      if (list.length < 8) wrap.append(el('button', { type: 'button', class: 'tiny addc', onclick: () => { list.push([255, 255, 255, 0]); set(list.map((x) => x.slice())); redraw(); } }, '+ colour'));
    };
    redraw();
  }
  return wrap;
}
function colorRow(col, onChange) {
  const cur = col.slice();
  const sw = el('span', { class: 'swatch' }); sw.style.background = swatchCss(cur);
  const ci = el('input', { type: 'color', value: toHex(cur), title: 'Red/green/blue' });
  const wv = el('span', { class: 'wlab' }, `white ${cur[3]}`);
  const wr = el('input', { type: 'range', min: 0, max: 255, value: cur[3], title: 'True-white LED' });
  const upd = () => { sw.style.background = swatchCss(cur); wv.textContent = `white ${cur[3]}`; onChange(cur.slice()); };
  ci.oninput = () => { const n = fromHex(ci.value, cur[3]); cur[0] = n[0]; cur[1] = n[1]; cur[2] = n[2]; upd(); };
  wr.oninput = () => { cur[3] = +wr.value; upd(); };
  return el('div', { class: 'colorrow' }, sw, ci, wv, wr);
}

// ------------------------------------------------------------------ preview
const CH = 200;                                   // frames per fetched chunk
const PV = { chunks: new Map(), loading: new Set(), total: 0, ver: 0, pos: 0, playing: true, last: 0, rot: 0, timer: null, frame: null, err: '' };
function invalidatePreview() {
  PV.ver++; PV.chunks.clear(); PV.loading.clear(); PV.err = '';
  const p = show && show.programs[selProg];
  PV.total = p ? Math.max(1, Math.round(progDur(p) * show.tree.fps)) : 0;
  if (PV.pos >= PV.total) PV.pos = 0;
  $('#scrub').max = Math.max(0, PV.total - 1);
  clearTimeout(PV.timer);
  PV.timer = setTimeout(ensureChunks, 150);
}
async function loadChunk(ci) {
  const p = show.programs[selProg];
  if (!p || PV.chunks.has(ci) || PV.loading.has(ci) || ci * CH >= PV.total) return;
  const ver = PV.ver;
  PV.loading.add(ci);
  try {
    const r = await fetch('/api/render', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tree: show.tree, program: p, start: ci * CH, count: Math.min(CH, PV.total - ci * CH) }) });
    const buf = r.ok ? new Uint8Array(await r.arrayBuffer()) : null;
    if (ver !== PV.ver) return;                    // edited while this chunk was in flight: drop it
    if (!r.ok) { PV.err = await r.text(); return; }
    PV.chunks.set(ci, buf);
    PV.err = '';
  } catch (e) { if (ver === PV.ver) PV.err = String(e); }
  finally { if (ver === PV.ver) PV.loading.delete(ci); }
}
function ensureChunks() {
  if (!show || !PV.total) return;
  const ci = Math.floor(PV.pos / CH), last = Math.ceil(PV.total / CH) - 1;
  loadChunk(ci);
  loadChunk(ci < last ? ci + 1 : 0);
  for (const k of PV.chunks.keys()) if (k !== ci && k !== ci + 1 && k !== 0 && k !== ci - 1) PV.chunks.delete(k);
}
function frameAt(f) {
  const ch = PV.chunks.get(Math.floor(f / CH));
  if (!ch) return null;
  const sz = show.tree.ports * show.tree.pixels * 4, off = (f % CH) * sz;
  return off + sz <= ch.length ? ch.subarray(off, off + sz) : null;
}

// geometry + drawing
const cv = $('#cv'), ctx = cv.getContext('2d');
const glowCv = document.createElement('canvas'), gctx = glowCv.getContext('2d');
const HAS_FILTER = 'filter' in CanvasRenderingContext2D.prototype;
function fitCanvas() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2), r = cv.getBoundingClientRect();
  const w = Math.max(50, Math.round(r.width * dpr)), h = Math.max(50, Math.round(r.height * dpr));
  if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; glowCv.width = w; glowCv.height = h; }
}
function draw(frame) {
  fitCanvas();
  const W = cv.width, H = cv.height, C = show.tree.ports, N = show.tree.pixels, S = C * (show.tree.mirror || 2);
  ctx.globalCompositeOperation = 'source-over';
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
  if (!frame) return;
  if ($('#viewSel').value === 'flat') {
    const cw = W / S, rh = H / N;
    for (let s = 0; s < S; s++) {
      const port = s % C;
      for (let i = 0; i < N; i++) {
        const o = (port * N + i) * 4, w = frame[o + 3];
        ctx.fillStyle = `rgb(${Math.min(255, frame[o] + w)},${Math.min(255, frame[o + 1] + w * 0.92)},${Math.min(255, frame[o + 2] + w * 0.8)})`;
        ctx.fillRect(s * cw + 1, H - (i + 1) * rh, cw - 2, rh + 0.3);
      }
    }
    return;
  }
  const img = gctx.createImageData(W, H), d = img.data;
  const R0 = 0.42, R1 = 0.035, tilt = 0.2, ct = Math.cos(tilt), st = Math.sin(tilt), D = 2.7, F = 2.55 * Math.min(H, W * 1.15);
  const dot = Math.max(1, Math.round(Math.min(W, H) / 330));
  for (let s = 0; s < S; s++) {
    const port = s % C, th = Math.PI * 2 * s / S + PV.rot;
    const cs = Math.cos(th), sn = Math.sin(th);
    for (let i = 0; i < N; i++) {
      const o = (port * N + i) * 4;
      const r0 = frame[o], g0 = frame[o + 1], b0 = frame[o + 2], w0 = frame[o + 3];
      if (r0 + g0 + b0 + w0 === 0) continue;
      const hh = i / (N - 1), rad = R0 * (1 - hh) + R1 * hh;
      const x = rad * cs, z = rad * sn, y = hh - 0.5;
      const y2 = y * ct - z * st, z2 = y * st + z * ct;
      const k = F / (D - z2), px = Math.round(W / 2 + x * k), py = Math.round(H * 0.5 - y2 * k);
      const dim = 0.45 + 0.55 * ((z + R0) / (2 * R0));
      const rr = (r0 + w0) * dim, gg = (g0 + w0 * 0.92) * dim, bb = (b0 + w0 * 0.8) * dim;
      for (let dy = -dot; dy <= dot; dy++) {
        const yy = py + dy; if (yy < 0 || yy >= H) continue;
        for (let dx = -dot; dx <= dot; dx++) {
          const xx = px + dx; if (xx < 0 || xx >= W) continue;
          const q = (yy * W + xx) * 4;
          d[q] = Math.min(255, d[q] + rr); d[q + 1] = Math.min(255, d[q + 1] + gg); d[q + 2] = Math.min(255, d[q + 2] + bb); d[q + 3] = 255;
        }
      }
    }
  }
  gctx.putImageData(img, 0, 0);
  ctx.globalCompositeOperation = 'lighter';
  if (HAS_FILTER) { ctx.filter = `blur(${dot * 4}px)`; ctx.globalAlpha = 0.9; ctx.drawImage(glowCv, 0, 0); ctx.filter = 'none'; ctx.globalAlpha = 1; }
  ctx.drawImage(glowCv, 0, 0);
}
function tick(now) {
  const dt = PV.last ? Math.min(0.1, (now - PV.last) / 1000) : 0;
  PV.last = now;
  if (show && PV.total) {
    if (PV.playing) {
      const nxt = PV.pos + dt * show.tree.fps;
      const nf = Math.floor(nxt) % PV.total;
      if (frameAt(nf)) PV.pos = nxt % PV.total;      // wait at chunk edges instead of skipping
      PV.rot += dt * 0.15;
    }
    const f = Math.floor(PV.pos);
    const fr = frameAt(f);
    if (fr) PV.frame = fr;
    draw(PV.frame);
    ensureChunksThrottled();
    $('#scrub').value = f;
    $('#clock').textContent = `${fmtTime(f / show.tree.fps)} / ${fmtTime(PV.total / show.tree.fps)}`;
    $('#pvStatus').textContent = PV.err ? 'Preview error: ' + PV.err.slice(0, 120) : (fr ? '' : 'rendering…');
  }
  requestAnimationFrame(tick);
}
let lastEnsure = 0;
function ensureChunksThrottled() { const t = performance.now(); if (t - lastEnsure > 250) { lastEnsure = t; ensureChunks(); } }
const fmtTime = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;

// ------------------------------------------------------------------ settings + export dialogs
function openSettings() {
  const t = show.tree;
  $('#setDevice').value = t.device; $('#setLights').value = String(t.lights); $('#setMirror').value = String(t.mirror);
  $('#setFps').value = String(t.fps); $('#setBri').value = t.brightness; $('#briVal').textContent = t.brightness + '%';
  $('#setOrder').value = t.order; $('#setPix').value = t.pixels; $('#setPorts').value = t.ports; $('#setGamma').value = t.gamma;
  updSpeedHint();
  $('#settingsDlg').showModal();
}
function updSpeedHint() {
  const fps = +$('#setFps').value, d = DEVS[$('#setDevice').value], lights = +$('#setLights').value;
  $('#deviceHint').textContent = d.note;
  $('#setPorts').max = d.ports;
  if (+$('#setPorts').value > d.ports) $('#setPorts').value = d.ports;
  const mp = maxPixels(lights, $('#setOrder').value);
  $('#setPix').max = mp; $('#pixMax').textContent = `(up to ${mp})`;
  $('#speedHint').textContent = `Set the controller's speed to ${speedFor(fps)} to play at ${fps} frames per second. This was measured on a K16 (about 5 ms per frame for each speed step)${d.tested ? '' : ', so your controller may differ'}.`
    + (lights === 1024 && fps > 25 ? ' In 1024 mode the K16 tops out at about 26 frames per second, so pick 25 or less.' : '');
}
function saveSettings() {
  const t = show.tree;
  t.fps = +$('#setFps').value; t.brightness = +$('#setBri').value; t.order = $('#setOrder').value;
  t.device = $('#setDevice').value; t.lights = +$('#setLights').value; t.mirror = +$('#setMirror').value;
  t.pixels = Math.max(1, Math.min(maxPixels(t.lights, t.order), Math.round(+$('#setPix').value) || 155)); t.ports = Math.max(1, Math.min(devOf(t).ports, Math.round(+$('#setPorts').value) || 12));
  t.gamma = Math.max(1, Math.min(3, +$('#setGamma').value || 2.2));
  for (const p of show.programs) for (const c of p.clips || []) if (c.effect === 'recording') recFix(c);
  changed(); renderEditor(); updNote();
}
function updNote() {
  const t = show.tree;
  $('#pvNote').textContent = `${devOf(t).short} · ${t.ports} ports × ${t.mirror} string${t.mirror > 1 ? 's' : ''} × ${t.pixels} seeds · ${t.fps} fps (speed ${speedFor(t.fps)}) · brightness ${t.brightness}% · ${t.order}`;
}
function exportBytes() {
  const t = show.tree, g = devOf(t).groups, per = t.lights * 3 * 8 * g;   // one block per 8 ports
  let n = 0, frames = 0;
  for (const p of show.programs) { const f = Math.round(progDur(p) * t.fps); if (f > 0) { n++; frames += f; } }
  return { n, frames, bytes: frames * per + n * g * (512 + 20480) + 1024 };
}
function openExport() {
  const e = exportBytes();
  $('#expSummary').textContent = `${e.n} programs, ${fmtDur(e.frames / show.tree.fps)} of animation in total, about ${(e.bytes / 1048576).toFixed(0)} MB on the card. Controller: ${devOf(show.tree).label}.`
    + (devOf(show.tree).tested ? '' : ' ' + devOf(show.tree).note);
  $('#expName').value = (showName || 'TREE_SHOW').replace(/[^A-Za-z0-9_-]+/g, '_').toUpperCase().slice(0, 40);
  $('#expProgress').classList.add('hidden'); $('#expResult').innerHTML = ''; $('#expGo').disabled = false;
  $('#exportDlg').showModal();
}
async function runExport() {
  $('#expGo').disabled = true;
  const bar = $('#expProgress'); bar.classList.remove('hidden'); bar.firstElementChild.style.width = '0%';
  $('#expResult').textContent = 'Exporting…';
  try {
    const { job } = await api('POST', '/api/export', { show, name: showName, filename: $('#expName').value });
    for (;;) {
      await new Promise((r) => setTimeout(r, 600));
      const s = await api('GET', '/api/export/' + job);
      bar.firstElementChild.style.width = Math.round(s.progress * 100) + '%';
      if (s.state === 'error') throw new Error(s.error);
      if (s.state === 'done') {
        const fps = show.tree.fps, zip = s.file.endsWith('.zip');
        $('#expResult').innerHTML = '';
        $('#expResult').append(el('p', {}, el('a', { href: '/api/download/' + enc(s.file), download: s.file }, `⬇ Download ${s.file}`), ` (${(s.size / 1048576).toFixed(1)} MB, ${s.programs} programs)`),
          el('ol', {}, el('li', {}, 'Power the controller off and take out the SD card.'),
            el('li', {}, 'Format the card (FAT32). The controller needs the file stored in one piece.'),
            el('li', {}, zip ? `Unzip ${s.file} and copy the .led files inside it onto the card, in order, with nothing else on it.` : `Copy ${s.file} onto the card, by itself.`),
            el('li', {}, `Put the card back, power on, and set the speed to ${speedFor(fps)} (${fps} fps).`)));
        break;
      }
      $('#expResult').textContent = `Exporting… ${Math.round(s.progress * 100)}%`;
    }
  } catch (e) { $('#expResult').textContent = 'Export failed: ' + e.message; }
  $('#expGo').disabled = false;
}

// ------------------------------------------------------------------ import
let IMP = null;
function uploadLed(file, onProgress) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open('POST', '/api/import?filename=' + enc(file.name));
    x.setRequestHeader('Content-Type', 'application/octet-stream');
    x.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    x.onload = () => { if (x.status === 200) resolve(JSON.parse(x.responseText)); else reject(new Error(x.responseText || x.statusText)); };
    x.onerror = () => reject(new Error('upload failed'));
    x.send(file);
  });
}
const treeText = (t) => `${t.fps} fps (speed ${speedFor(t.fps)}), brightness ${t.brightness}%, ${t.order}, `
  + `${devOf(t).label}, ${t.ports} ports × ${t.pixels} seeds, ${t.lights} lights per port mode, gamma ${t.gamma}`;
function table(head, rows) {
  return el('table', {}, el('tr', {}, ...head.map((h) => el('th', {}, h))), ...rows.map((r) => el('tr', {}, ...r.map((v) => el('td', {}, String(v))))));
}
function recordingPrograms(r) {
  const fps = show.tree.fps, base = r.file.replace(/\.led$/i, '');
  return r.programs.map((p) => {
    const c = { effect: 'recording', duration: 1, fade: 0, seed: 1,
      params: { source: r.source, program: p.program, start: 0, frames: p.frames, total: p.frames, lights: p.lights, file: r.file } };
    recFix(c);
    return { name: `${base} #${p.program}`, clips: [c] };
  });
}
function showImport(r) {
  IMP = r;
  const info = $('#impInfo'); info.innerHTML = '';
  if (r.kind === 'show') {
    const s = r.show, t = Object.assign({}, DEF_TREE, s.tree || {});
    info.append(el('p', {}, `${r.file} was exported from this app as the show “${r.name}” on ${new Date(r.exported * 1000).toLocaleString()}. All of its settings were saved with it.`),
      el('p', { class: 'muted small' }, 'Tree settings: ' + treeText(t)),
      table(['#', 'Program', 'Clips', 'Length'], (s.programs || []).map((p, i) => [i + 1, p.name || 'Untitled',
        (p.clips || []).map((c) => (CAT[c.effect] || { label: c.effect }).label).join(', '), fmtDur(progDur(p))])));
    if (JSON.stringify(t) !== JSON.stringify(show.tree)) info.append(el('p', { class: 'muted small' },
      'Adding to the current show keeps the current show’s tree settings, so its programs may look different there.'));
  } else {
    const fps = show.tree.fps;
    info.append(el('p', {}, r.tag
      ? `${r.file} was exported from this app as “${r.tag.name}”, but its saved settings are no longer on the server. `
      : `${r.file} has no show settings in it (it wasn't exported by this app, or was exported before import was added). `),
      el('p', {}, 'Its programs come in as recorded frames: you can preview, trim, reorder and mix them with your own clips, but not edit the effects inside them.'),
      table(['Program', 'Frames', 'Lights mode', `Length at ${fps} fps`], r.programs.map((p) => [p.program, p.frames, p.lights, fmtTime(p.frames / fps)])));
    if (r.ports === 8) info.append(el('p', { class: 'muted small' }, 'This file only has data for ports 1-8.'));
  }
  $('#impName').value = r.suggested;
  for (const id of ['#impChoice', '#impAdd', '#impNew']) $(id).classList.remove('hidden');
}
async function importFile(file) {
  if (!file) return;
  IMP = null;
  const bar = $('#impProgress'); bar.classList.remove('hidden'); bar.firstElementChild.style.width = '0%';
  for (const id of ['#impChoice', '#impAdd', '#impNew']) $(id).classList.add('hidden');
  $('#impInfo').textContent = `Uploading ${file.name}…`;
  $('#importDlg').showModal();
  try {
    const r = await uploadLed(file, (f) => { bar.firstElementChild.style.width = Math.round(f * 100) + '%'; if (f >= 1) $('#impInfo').textContent = 'Reading the file…'; });
    bar.classList.add('hidden');
    showImport(r);
  } catch (e) { bar.classList.add('hidden'); $('#impInfo').textContent = 'Import failed: ' + e.message; }
}
async function importAs(asNew) {
  const r = IMP; if (!r) return;
  const progs = r.kind === 'show' ? clone(r.show.programs || []) : recordingPrograms(r);
  if (asNew) {
    const name = ($('#impName').value || '').replace(/[^A-Za-z0-9 _-]/g, '').trim() || r.suggested;
    const tree = r.kind === 'show' ? Object.assign({}, DEF_TREE, r.show.tree || {}) : clone(show.tree);
    if ((await api('GET', '/api/shows')).some((s) => s.name === name) && !confirm(`A show called "${name}" already exists. Replace it?`)) return;
    await api('PUT', '/api/shows/' + enc(name), { tree, programs: progs });
    $('#importDlg').close();
    await refreshShows(name);
  } else {
    show.programs.push(...progs);
    selProg = show.programs.length - progs.length; selClip = 0;
    $('#importDlg').close();
    renderAll(); changed();
  }
}

// ------------------------------------------------------------------ wiring
function renderAll() { renderPrograms(); renderEditor(); updNote(); }
async function init() {
  const e = await api('GET', '/api/effects');
  CAT_LIST = e.effects; CAT = Object.fromEntries(e.effects.map((x) => [x.name, x])); DEF_TREE = e.tree;
  DEVS = Object.fromEntries(e.devices.map((d) => [d.id, d]));
  for (const d of e.devices) $('#setDevice').append(el('option', { value: d.id }, d.label));
  for (const [label, s] of [['RGBW (4 colours, e.g. SK6812 RGBW)', 'RGBW'], ['RGB (3 colours, e.g. WS2811, WS2812)', 'RGB']]) $('#setOrder').append(el('optgroup', { label }, ...perms(s).map((o) => el('option', { value: o }, o))));
  bindProgramButtons();
  $('#progName').oninput = (ev) => { const p = show.programs[selProg]; if (p) { p.name = ev.target.value; changed(false); } };
  $('#addClip').onclick = () => { const p = show.programs[selProg]; if (!p) return; p.clips.push(newClip()); selClip = p.clips.length - 1; renderEditor(); changed(); };
  $('#showSel').onchange = (ev) => openShow(ev.target.value);
  $('#newShow').onclick = async () => {
    const name = (prompt('Name for the new show:') || '').replace(/[^A-Za-z0-9 _-]/g, '').trim();
    if (!name) return;
    await api('PUT', '/api/shows/' + enc(name), { tree: clone(show ? show.tree : DEF_TREE), programs: [{ name: 'Program 1', clips: [newClip()] }] });
    await refreshShows(name);
  };
  $('#renShow').onclick = async () => {
    if (!showName) return;
    const to = (prompt('New name for this show:', showName) || '').replace(/[^A-Za-z0-9 _-]/g, '').trim().slice(0, 60);
    if (!to || to === showName) return;
    try {
      await flushSave();
      await api('POST', '/api/shows/' + enc(showName) + '/rename', { to });
      showName = to; localStorage.lastShow = to;
      const keep = [selProg, selClip];
      await refreshShows(to);
      [selProg, selClip] = keep; renderAll();
    } catch (e) { alert('Rename failed: ' + e.message); }
  };
  $('#delShow').onclick = async () => {
    if (!showName || !confirm(`Delete the whole show "${showName}"? This can't be undone.`)) return;
    await api('DELETE', '/api/shows/' + enc(showName));
    const left = await api('GET', '/api/shows');
    if (!left.length) await api('PUT', '/api/shows/' + enc('My tree show'), { tree: clone(DEF_TREE), programs: [{ name: 'Program 1', clips: [newClip()] }] });
    await refreshShows();
  };
  $('#playBtn').onclick = () => { PV.playing = !PV.playing; $('#playBtn').textContent = PV.playing ? '⏸' : '▶'; };
  $('#scrub').oninput = (ev) => { PV.pos = +ev.target.value; PV.frame = frameAt(Math.floor(PV.pos)); ensureChunks(); };   // never hold a frame from the old spot
  $('#viewSel').onchange = () => draw(PV.frame);
  $('#settingsBtn').onclick = openSettings;
  $('#importBtn').onclick = () => { $('#importFile').value = ''; $('#importFile').click(); };
  $('#importFile').onchange = (ev) => importFile(ev.target.files[0]);
  $('#impAdd').onclick = () => importAs(false);
  $('#impNew').onclick = () => importAs(true);
  for (const id of ['#setFps', '#setDevice', '#setLights', '#setOrder']) $(id).onchange = updSpeedHint;
  $('#setBri').oninput = () => { $('#briVal').textContent = $('#setBri').value + '%'; };
  $('#setSave').onclick = saveSettings;
  $('#exportBtn').onclick = openExport;
  $('#expGo').onclick = runExport;
  window.addEventListener('resize', () => draw(PV.frame));
  // Enter in a dialog's text field runs its main action instead of the first (Cancel/Close) button
  for (const [dlg, btn] of [['#exportDlg', '#expGo'], ['#settingsDlg', '#setSave'], ['#importDlg', '#impNew']]) {
    $(dlg).addEventListener('keydown', (ev) => {
      if (ev.key !== 'Enter' || ev.target.tagName !== 'INPUT') return;
      ev.preventDefault();
      const b = $(btn);
      if (!b.disabled && !b.classList.contains('hidden')) b.click();
    });
  }
  await refreshShows(localStorage.lastShow);
  requestAnimationFrame(tick);
}
init().catch((e) => { document.body.prepend(el('pre', { style: 'color:#f88;padding:10px' }, 'Failed to start: ' + e.message)); });
