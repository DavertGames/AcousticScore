// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
// Smoke test: runs app.js against a fake DOM/canvas/fetch/EventSource, feeds it a state, an axis, frames
// and a finished measurement, and checks that nothing throws and the expected DOM/canvas updates happen.
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const STATIC = path.join(__dirname, '..', '..', 'src', 'acoustiscore', 'gui', 'static');

// ---- fake canvas context: records calls, swallows everything ----------------------------------
function makeCtx() {
  const calls = {};
  const ctx = new Proxy({}, {
    get(t, p) {
      if (p === '_calls') return calls;
      if (p === 'createLinearGradient') return () => ({ addColorStop() {} });
      if (p === 'createImageData') return (w, h) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4) });
      return (...a) => { calls[p] = (calls[p] || 0) + 1; };
    },
    set() { return true; },
  });
  return ctx;
}

// ---- fake elements -------------------------------------------------------------------------------
const elements = {};
function makeEl(id) {
  const listeners = {};
  const classes = new Set();
  const el = {
    id, value: '', textContent: '', innerHTML: '', hidden: false, checked: false, disabled: false, files: null,
    style: {}, dataset: {}, children: [], options: [], clientWidth: 900, clientHeight: 400, width: 0, height: 0,
    scrollTop: 0, scrollHeight: 0, className: '', _ctx: makeCtx(), _listeners: listeners,
    classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c),
      toggle: (c, on) => { if (on === undefined ? !classes.has(c) : on) classes.add(c); else classes.delete(c); } },
    addEventListener(type, fn) { listeners[type] = fn; },
    appendChild(c) { el.children.push(c); if (el.tagName === 'SELECT' || el.tagName === 'OPTGROUP') { /* options collected below */ } return c; },
    querySelectorAll() { return el._buttons || []; },
    getContext() { return el._ctx; }, getBoundingClientRect() { return { left: 0, top: 0 }; },
    showModal() { el.open = true; }, close() { el.open = false; }, setAttribute() {},
    get parentElement() { return makeEl(id + '_parent'); },
    get selectedOptions() { return [{ text: 'Demo device' }]; },
    tagName: id.startsWith('input') || id.startsWith('m') ? 'SELECT' : 'DIV',
  };
  if (id.startsWith('seg')) {
    const values = { segMode: ['fine', '1/12', '1/6', '1/3'], segStyle: ['line', 'bars'], segAvg: ['fast', 'slow', 'inf'],
      segWeight: ['Z', 'A', 'C'], segSource: ['simulation', 'hardware'] }[id] || [];
    el._buttons = values.map((v) => { const b = makeEl(id + '_' + v); b.dataset.v = v; return b; });
  }
  return el;
}
const getEl = (id) => (elements[id] = elements[id] || makeEl(id));

const html = fs.readFileSync(path.join(STATIC, 'index.html'), 'utf8');
const usedIds = [...fs.readFileSync(path.join(STATIC, 'app.js'), 'utf8').matchAll(/\$\('([A-Za-z0-9_]+)'\)/g)].map((m) => m[1]);
usedIds.forEach((id) => assert.ok(html.includes(`id="${id}"`), `app.js uses #${id} but index.html has no such id`));

let rafCb = null; const intervals = []; const requests = []; let es = null;
const storage = {};
const STATE = {
  app: 'AcoustiScore', version: '0.2.0', credit: 'Made by David García (DavertBlaze) · Medellín, Colombia · 2026',
  inputs: [{ id: 'hw:1', name: 'USB Interface', kind: 'hardware', channels: 2, default_fs: 48000, hostapi: 'CoreAudio', is_default: true },
    { id: 'sim:bookshelf', name: 'Simulated microphone: bookshelf speaker (demo)', kind: 'simulated', channels: 1, default_fs: 48000 }],
  outputs: [{ id: 'hw:2', name: 'USB Interface out', kind: 'hardware', channels: 2, default_fs: 48000, is_default: true }],
  audio_error: null, running: false, input: {}, modes: ['fine', '1/12', '1/6', '1/3'], fft_sizes: [2048, 4096, 8192],
  settings: { mode: '1/3', fft_size: 8192, averaging: 'fast', weighting: 'Z', peak_hold: true },
  axis: { version: 1, mode: '1/3', centres: [], resolved_from_hz: 101, fft_size: 8192, fs: 48000 },
};
const centres = []; for (let k = -17; k <= 13; k++) centres.push(1000 * Math.pow(2, k / 3));
STATE.axis.centres = centres;
const RESULT = {
  total: 59.3, uncertainty: 0.8, grade: 'Poor', coverage: 1, confidence: 0.79,
  categories: [{ name: 'flatness', label: 'Frequency response flatness', score: 49, weight: 0.25, confidence: 0.9, available: true, reason: '', provenance: 'placeholder' },
    { name: 'directivity', label: 'Directivity', score: null, weight: 0, confidence: 0, available: false, reason: 'Needs >= 3 angles', provenance: 'placeholder' }],
  findings: [{ title: 'Broad peak near 375 Hz', severity: 'high', gain: 4.1, kind: 'computed (EQ re-scored)', observation: 'o', cause: 'c', fix: 'f' },
    { title: 'Distortion', severity: 'medium', gain: 2.3, kind: 'assumed: x', observation: 'o', cause: 'c', fix: 'f' }],
  combined_eq_gain: 15, quality: { f_min_hz: 292, gate_ms: 3.4, snr_db: 48, cal_applied: true, spl_calibrated: true, nearfield_used: true },
  olive: 'Preference estimate: N/A', notes: ['n'], report_url: '/runs/run_20260101_000000/report.html', pdf_url: null, folder: '/tmp/x',
};
let statusCalls = 0;
global.window = global;
global.document = {
  querySelector: () => ({ content: 'test-token' }), getElementById: getEl, querySelectorAll: () => [],
  createElement: (tag) => { const e = makeEl('created_' + tag); e.tagName = tag.toUpperCase(); return e; },
  createTextNode: (t) => ({ text: t }),
};
global.localStorage = { getItem: (k) => storage[k] || null, setItem: (k, v) => { storage[k] = v; } };
global.requestAnimationFrame = (cb) => { rafCb = cb; return 1; };
global.setInterval = (cb) => { intervals.push(cb); return intervals.length; }; global.clearInterval = () => {};
global.devicePixelRatio = 2; global.addEventListener = () => {};
global.EventSource = class { constructor(url) { es = this; this.url = url; this.listeners = {}; } addEventListener(t, f) { this.listeners[t] = f; } };
global.FileReader = class { readAsText() { this.result = '20 0\n1000 0\n'; this.onload(); } };
global.fetch = async (url, opts) => {
  requests.push({ url, opts });
  const ok = (data) => ({ ok: true, json: async () => data });
  if (url === '/api/state') return ok(STATE);
  if (url === '/api/input') return ok({ ...STATE, running: true, input: { name: 'USB Interface', fs: 48000 } });
  if (url === '/api/input/stop' || url === '/api/settings') return ok({ ...STATE, running: false });
  if (url === '/api/measure/start' || url === '/api/open') return ok({ ok: true });
  if (url === '/api/measure/status') { statusCalls += 1; return ok(statusCalls === 1 ? { state: 'waiting', log: ['a'], waiting: 'Move the mic', result: null } : { state: 'done', log: ['a', 'b'], result: RESULT }); }
  return { ok: false, statusText: 'nope', json: async () => ({ error: 'unexpected ' + url }) };
};

global.Viz = require(path.join(STATIC, 'viz.js'));  // in a browser viz.js sets window.Viz itself
require(path.join(STATIC, 'app.js'));

const tick = () => new Promise((r) => setTimeout(r, 15));
(async () => {
  await tick();
  assert.ok(es && es.url.includes('token=test-token'), 'SSE connects with the token');
  assert.ok(requests.some((r) => r.url === '/api/state'), 'state is loaded at start');
  assert.strictEqual(getEl('footVersion').textContent, 'AcoustiScore v0.2.0');

  // start the analyzer
  await getEl('btnStart')._listeners.click(); await tick();
  const startReq = requests.find((r) => r.url === '/api/input');
  assert.ok(startReq && startReq.opts.headers['X-Token'] === 'test-token', 'POST carries the token');
  assert.deepStrictEqual(JSON.parse(startReq.opts.body).device, 'hw:1');
  assert.ok(/LIVE/.test(getEl('statusText').textContent));

  // axis + frames
  es.listeners.axis({ data: JSON.stringify(STATE.axis) });
  const bands = centres.map((c, i) => -30 - 2 * Math.abs(i - 15));
  for (let i = 0; i < 3; i++) {
    es.onmessage({ data: JSON.stringify({ t: 100 + i * 0.033, bands, peaks: bands.map((b) => b + 3), peak_dbfs: -12.5, rms_dbfs: -24.1, clip: i === 2, spl_a: 71.2 }) });
    rafCb();
  }
  const sc = getEl('spectrum')._ctx._calls;
  assert.ok(sc.fillRect > 30, 'bars are drawn (' + sc.fillRect + ' fillRects)');
  assert.ok(getEl('spectrogram')._ctx._calls.putImageData >= 3, 'spectrogram rows are added');
  assert.strictEqual(getEl('numPeak').textContent, '-12.5'); assert.strictEqual(getEl('numSpl').textContent, '71.2');
  assert.ok(getEl('clipLed').classList.contains('on'), 'clip LED lights');
  assert.ok(parseFloat(getEl('fillPeak').style.height) > 70, 'peak meter height');

  // line style + hover readout + freeze
  getEl('segStyle')._buttons[0]._listeners.click(); rafCb();
  assert.ok(getEl('spectrum')._ctx._calls.stroke > 5, 'line style strokes');
  getEl('spectrum')._listeners.mousemove({ clientX: 400, clientY: 100 }); rafCb();
  assert.ok(/Hz ·/.test(getEl('readout').textContent), 'hover readout: ' + getEl('readout').textContent);
  getEl('btnFreeze')._listeners.click(); assert.strictEqual(getEl('btnFreeze').textContent, 'Resume');

  // settings
  getEl('segMode')._buttons[2]._listeners.click(); await tick();
  assert.ok(requests.some((r) => r.url === '/api/settings' && JSON.parse(r.opts.body).mode === '1/6'), 'mode change is sent');

  // measurement flow: waiting dialog, then result
  Object.assign(getEl('mLevels'), { value: '-30, -20, -10' }); Object.assign(getEl('mAngles'), { value: '0, 30, 60' });
  Object.assign(getEl('mDur'), { value: '4' }); Object.assign(getEl('simProfile'), { value: 'bookshelf' }); getEl('mNear').checked = true;
  getEl('btnMeasure')._listeners.click(); await tick();
  assert.ok(requests.some((r) => r.url === '/api/measure/start'), 'measurement starts');
  await intervals[0](); assert.strictEqual(getEl('dlgWait').open, true, 'confirm dialog opens');
  await getEl('dlgOk')._listeners.click(); await intervals[0](); await tick();
  assert.strictEqual(getEl('scoreNum').textContent, '59'); assert.strictEqual(getEl('scoreGrade').textContent, 'Poor');
  assert.ok(getEl('gaugeArc').style.strokeDasharray.startsWith('193.'), 'gauge arc ' + getEl('gaugeArc').style.strokeDasharray);
  assert.strictEqual(getEl('reportFrame').src, RESULT.report_url);
  assert.strictEqual(getEl('btnOpenPdf').hidden, true);
  console.log('app smoke test passed (' + requests.length + ' requests, ' + sc.fillRect + ' fillRects)');
})().catch((e) => { console.error(e); process.exit(1); });
