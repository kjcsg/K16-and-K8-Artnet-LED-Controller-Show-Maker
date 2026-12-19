'use strict';
// Live output over Art-Net. The server does the sending; this page starts, stops and follows it.
let liveOn = false, liveTimer = null, livePoll = null, liveProgram = null;      // liveProgram: a test program, or null for the open one
const PER_PORT = [1, 2, 3, 4, 6], H_CODE = { 1: 'H170', 2: 'H340', 3: 'H510', 4: 'H680', 6: 'HA20' };
const errText = (e) => { try { return JSON.parse(e.message).detail || e.message; } catch (_) { return e.message; } };
function livePerPort() { const L = show.live || {}, need = LAY.plan ? LAY.plan.port.bytes : 0; return +L.perPort || PER_PORT.find((n) => n * (+L.channels || 510) >= need) || 6; }
async function liveSend(open) {
  const program = liveProgram || previewProgram();
  if (!program) return;
  try {
    await api('POST', '/api/live', { show: { tree: show.tree, layout: show.layout, live: show.live }, program, pos: liveProgram ? 0 : PV.pos / show.tree.fps, freeze: !PV.playing && !liveProgram });
    if (!liveOn) { liveOn = true; clearInterval(livePoll); livePoll = setInterval(liveStatus, 1000); }
    $('#liveErr').textContent = '';
  } catch (e) { $('#liveErr').textContent = errText(e); if (!open && liveOn) liveStop(); }
  liveButtons(); liveStatus();
}
function liveUpdate() { if (!liveOn) return; clearTimeout(liveTimer); liveTimer = setTimeout(() => { if (liveOn) liveSend(); }, 200); }      // follow edits, pauses and jumps
async function liveStop() { liveOn = false; liveProgram = null; clearInterval(livePoll); clearTimeout(liveTimer); liveButtons(); try { await api('DELETE', '/api/live'); } catch (_) { /* already gone */ } $('#liveInfo').textContent = liveText(); }
async function liveStatus() {
  if (!liveOn) return;
  let s; try { s = await api('GET', '/api/live'); } catch (_) { return; }
  if (!liveOn) return;
  if (!s.running) { liveOn = false; liveProgram = null; clearInterval(livePoll); $('#liveErr').textContent = s.error || 'The live output stopped.'; liveButtons(); $('#liveInfo').textContent = liveText(); return; }
  if (!liveProgram && PV.playing && PV.total === s.total) { const d = Math.abs(s.frame - PV.pos); if (Math.min(d, s.total - d) > show.tree.fps * 0.4) PV.pos = s.frame; }
  $('#liveInfo').textContent = `Sending ${liveProgram ? 'the string test' : `"${(show.programs[selProg] || {}).name}"`} to ${s.ips.join(', ')}: ${s.universes} universes from ${s.first}, ${num2(s.rate)} frames per second, ${num2(s.sent, 0)} packets so far.`
    + (s.late > 2 ? ' The server is falling behind, so lower the frames per second.' : '') + ' Art-Net has no reply, so watch the lights to see that it arrives.';
}
const liveText = () => { const L = show.live || {}, n = livePerPort(); return `This design uses ${LAY.ports * n} universes: ${n} per port, ${+L.channels || 510} channels each, numbered from ${+L.first || 0}.`; };
function liveButtons() { $('#liveBtn').classList.toggle('live', liveOn); $('#liveBtn').textContent = liveOn ? '● Live' : 'Live test'; $('#liveStop').disabled = !liveOn; $('#liveGo').textContent = liveOn && !liveProgram ? 'Restart' : 'Start'; }
function liveForm() {
  const L = show.live = show.live || {}, n = LAY.plan ? LAY.plan.controller.count : 1, box = $('#liveIps'); box.innerHTML = '';
  L.ips = L.ips || [];
  for (let i = 0; i < n; i++) box.append(field(n > 1 ? `Controller ${i + 1} IP address` : 'Controller IP address', el('input', { type: 'text', placeholder: i ? 'same as the one above if cascaded' : 'for example 192.168.1.192', value: L.ips[i] || '', onchange: (e) => { L.ips[i] = e.target.value.trim(); for (let k = 0; k < i; k++) L.ips[k] = L.ips[k] || ''; scheduleSave(); liveUpdate(); } })));
  $('#livePer').value = String(L.perPort || 0); $('#liveFirst').value = L.first || 0; $('#liveCh').value = String(L.channels || 510); $('#liveRate').value = L.rate || 30;
  $('#liveRestart').checked = !!L.restart; $('#liveSync').checked = !!L.sync; $('#liveKeep').checked = !!L.keep;
  liveHelp();
}
function liveHelp() {
  const L = show.live, n = livePerPort();
  $('#liveSet').textContent = `On a K16 or K8, hold SET while powering on until it shows H. Set ${H_CODE[n]} (${n * 170} points per port). Press MODE to reach C, the last part of its IP address, and d, which should be d${L.channels || 510}. Leave F at F256, the most universes it will listen to. Press SET to save. Only the first of several cascaded controllers needs this.`;
  if (!liveOn) $('#liveInfo').textContent = liveText();
}
function initLive() {
  const bind = (id, key, get) => { $(id).onchange = (e) => { show.live[key] = get(e.target); scheduleSave(); liveHelp(); liveUpdate(); }; };
  bind('#livePer', 'perPort', (t) => +t.value); bind('#liveFirst', 'first', (t) => Math.max(0, Math.min(32767, Math.round(+t.value) || 0))); bind('#liveCh', 'channels', (t) => +t.value);
  bind('#liveRate', 'rate', (t) => Math.max(1, Math.min(60, +t.value || 30))); bind('#liveRestart', 'restart', (t) => t.checked); bind('#liveSync', 'sync', (t) => t.checked); bind('#liveKeep', 'keep', (t) => t.checked);
  $('#liveBtn').onclick = () => { liveForm(); $('#liveErr').textContent = ''; $('#liveDlg').showModal(); };
  $('#liveGo').onclick = () => { if (document.activeElement) document.activeElement.blur(); liveProgram = null; liveSend(true); };
  $('#liveTest').onclick = () => { liveProgram = { name: 'String test', clips: [{ effect: 'tester', duration: 3 * Math.max(LAY.ports, 1), fade: 0, seed: 1, params: { pattern: 'red, green, blue, white', seconds: 3, first: 1, last: Math.max(LAY.ports, 1) } }] }; liveSend(true); };
  $('#liveStop').onclick = liveStop;
  api('GET', '/api/live').then((s) => { if (s.running) { liveOn = true; livePoll = setInterval(liveStatus, 1000); liveButtons(); } }).catch(() => {});
  liveButtons();
}

init().catch((e) => { document.body.prepend(el('pre', { style: 'color:#f88;padding:10px' }, 'Failed to start: ' + e.message)); });
