/* AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
 * Interface logic: device selection, real-time spectrum, spectrogram, meters,
 * measurement form and results. Talks to the local Python engine over HTTP/SSE. */
(function () {
  'use strict';
  const V = window.Viz;
  const $ = (id) => document.getElementById(id);
  const tokenMeta = document.querySelector('meta[name="acoustiscore-token"]');
  const TOKEN = tokenMeta ? tokenMeta.content : '';

  const S = {
    inputs: [], outputs: [], axis: null, frame: null, newFrame: false, dirty: true,
    running: false, style: 'bars', top: 0, bottom: -100, freeze: false, peakHold: true,
    hover: null, peakTick: -90, lastFrameT: 0, source: 'simulation', calText: null,
    poll: null, lastLogLen: 0, waitingShown: false, heat: V.buildHeatLut(256), result: null,
    sgSize: { w: 0, h: 0 },
  };
  const PAD = { l: 48, r: 12, t: 10, b: 26 };

  // ---------------------------------------------------------------- helpers
  async function api(path, body) {
    const opts = body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Token': TOKEN },
      body: JSON.stringify(body),
    };
    const res = await fetch(path, opts);
    let data = {};
    try { data = await res.json(); } catch (e) { /* empty body */ }
    if (!res.ok) throw new Error(data.error || res.statusText || 'request failed');
    return data;
  }
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function setStatus(kind, text) {
    const s = $('status');
    s.className = 'status' + (kind ? ' ' + kind : '');
    $('statusText').textContent = text;
  }
  function bindSeg(id, onChange) {
    const box = $(id);
    box.querySelectorAll('button').forEach((b) => {
      b.addEventListener('click', () => {
        box.querySelectorAll('button').forEach((x) => x.classList.remove('on'));
        b.classList.add('on');
        onChange(b.dataset.v);
      });
    });
  }
  function setSeg(id, value) {
    $(id).querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.v === value));
  }
  function saveUi() {
    try {
      localStorage.setItem('acoustiscore.ui', JSON.stringify({
        device: $('inputDevice').value, style: S.style, top: S.top, bottom: S.bottom,
      }));
    } catch (e) { /* storage may be unavailable */ }
  }
  function loadUi() {
    try { return JSON.parse(localStorage.getItem('acoustiscore.ui') || '{}'); } catch (e) { return {}; }
  }

  // ---------------------------------------------------------------- devices
  function fillDeviceSelect(select, devices, preferred) {
    select.innerHTML = '';
    const groups = { simulated: el('optgroup'), hardware: el('optgroup') };
    groups.simulated.label = 'Demo (simulated)';
    groups.hardware.label = 'Audio devices';
    devices.forEach((d) => {
      const o = el('option', '', d.name + (d.kind === 'hardware' ? ' (' + d.channels + ' ch)' : '') + (d.is_default ? ' *' : ''));
      o.value = d.id;
      (groups[d.kind] || groups.hardware).appendChild(o);
    });
    if (groups.hardware.children.length) select.appendChild(groups.hardware);
    if (groups.simulated.children.length) select.appendChild(groups.simulated);
    const ids = devices.map((d) => d.id);
    const def = devices.find((d) => d.kind === 'hardware' && d.is_default);
    select.value = ids.includes(preferred) ? preferred : (def ? def.id : (ids.includes('sim:bookshelf') ? 'sim:bookshelf' : ids[0]));
  }
  function deviceById(id) { return S.inputs.find((d) => d.id === id) || null; }
  function fillChannelsAndRates() {
    const dev = deviceById($('inputDevice').value);
    const chSel = $('inputChannel');
    const rSel = $('sampleRate');
    chSel.innerHTML = '';
    const nch = dev ? dev.channels : 1;
    for (let i = 1; i <= nch; i++) { const o = el('option', '', 'Channel ' + i); o.value = String(i); chSel.appendChild(o); }
    rSel.innerHTML = '';
    const rates = [44100, 48000, 88200, 96000];
    const def = dev ? Math.round(dev.default_fs) : 48000;
    if (!rates.includes(def)) rates.push(def);
    rates.sort((a, b) => a - b).forEach((r) => { const o = el('option', '', (r / 1000) + ' kHz'); o.value = String(r); rSel.appendChild(o); });
    rSel.value = String(rates.includes(def) ? def : 48000);
    rSel.disabled = !!(dev && dev.kind === 'simulated') && false;
  }
  function applyState(st) {
    S.inputs = st.inputs; S.outputs = st.outputs; S.running = st.running;
    $('aboutVersion').textContent = 'v' + st.version;
    $('footVersion').textContent = 'AcoustiScore v' + st.version;
    const notice = $('audioNotice');
    notice.hidden = !st.audio_error;
    notice.textContent = st.audio_error ? st.audio_error + ' You can still use the simulated microphones.' : '';
    if (st.axis && st.axis.centres) { S.axis = st.axis; }
    const sel = st.settings || {};
    if (sel.mode) setSeg('segMode', sel.mode);
    if (sel.averaging) setSeg('segAvg', sel.averaging);
    if (sel.weighting) setSeg('segWeight', sel.weighting);
    S.peakHold = sel.peak_hold !== false;
    $('btnPeak').textContent = 'Peak hold: ' + (S.peakHold ? 'on' : 'off');
    if (sel.fft_size) $('fftSize').value = String(sel.fft_size);
    refreshRunning();
  }
  function refreshRunning() {
    const b = $('btnStart');
    b.textContent = S.running ? 'Stop analyzer' : 'Start analyzer';
    b.classList.toggle('stop', S.running);
    if (!S.running) setStatus('', 'Idle');
  }
  async function loadState() {
    const st = await api('/api/state');
    const ui = loadUi();
    applyState(st);
    fillDeviceSelect($('inputDevice'), S.inputs, st.input && st.input.device ? st.input.device : ui.device);
    fillChannelsAndRates();
    fillDeviceSelect($('mInput'), S.inputs.filter((d) => d.kind === 'hardware'), '');
    fillDeviceSelect($('mOutput'), S.outputs, '');
    const fs = $('fftSize');
    if (!fs.options.length) {
      st.fft_sizes.forEach((n) => { const o = el('option', '', n + ' pts'); o.value = String(n); fs.appendChild(o); });
      fs.value = String(st.settings.fft_size);
    }
    if (ui.style) { S.style = ui.style; setSeg('segStyle', ui.style); }
    if (typeof ui.top === 'number') { S.top = ui.top; $('rangeTop').value = String(ui.top); }
    if (typeof ui.bottom === 'number') { S.bottom = ui.bottom; $('rangeBottom').value = String(ui.bottom); }
    S.dirty = true;
  }

  // ---------------------------------------------------------------- analyzer control
  async function toggleAnalyzer() {
    try {
      if (S.running) {
        applyState(await api('/api/input/stop', {}));
      } else {
        setStatus('', 'Starting...');
        const st = await api('/api/input', {
          device: $('inputDevice').value, channel: Number($('inputChannel').value || 1),
          fs: Number($('sampleRate').value || 48000),
        });
        applyState(st);
        const name = st.input && st.input.name ? st.input.name : $('inputDevice').selectedOptions[0].text;
        setStatus('live', 'LIVE · ' + name + ' · ' + (st.input.fs / 1000) + ' kHz');
        saveUi();
      }
    } catch (err) {
      setStatus('error', err.message);
      S.running = false;
      refreshRunning();
      setStatus('error', err.message);
    }
  }
  async function pushSettings(partial) {
    try { applyState(await api('/api/settings', partial)); S.dirty = true; } catch (err) { setStatus('error', err.message); }
  }

  // ---------------------------------------------------------------- canvases
  function fitCanvas(canvas, useDpr) {
    const dpr = useDpr ? Math.max(window.devicePixelRatio || 1, 1) : 1;
    const w = Math.max(canvas.clientWidth, 10);
    const h = Math.max(canvas.clientHeight, 10);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  function drawGrid(ctx, w, h, plot) {
    const { l, t, pw, ph } = plot;
    ctx.save();
    ctx.font = '11px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
    ctx.textBaseline = 'middle';
    V.niceDbTicks(S.top, S.bottom).forEach((db) => {
      const y = t + V.dbToY(db, ph, S.top, S.bottom);
      ctx.strokeStyle = db === 0 ? 'rgba(244,63,94,.35)' : 'rgba(120,150,255,.12)';
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(l, Math.round(y) + 0.5); ctx.lineTo(l + pw, Math.round(y) + 0.5); ctx.stroke();
      ctx.fillStyle = '#6f7ca2'; ctx.textAlign = 'right';
      ctx.fillText(String(db), l - 8, y);
    });
    const minor = [30, 40, 60, 70, 80, 90, 300, 400, 600, 700, 800, 900, 3000, 4000, 6000, 7000, 8000, 9000];
    const major = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000];
    minor.forEach((f) => {
      const x = l + V.freqToX(f, pw);
      ctx.strokeStyle = 'rgba(120,150,255,.06)';
      ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, t); ctx.lineTo(Math.round(x) + 0.5, t + ph); ctx.stroke();
    });
    ctx.textBaseline = 'top'; ctx.textAlign = 'center';
    major.forEach((f) => {
      const x = l + V.freqToX(f, pw);
      ctx.strokeStyle = f === 100 || f === 1000 || f === 10000 ? 'rgba(120,150,255,.26)' : 'rgba(120,150,255,.14)';
      ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, t); ctx.lineTo(Math.round(x) + 0.5, t + ph); ctx.stroke();
      ctx.fillStyle = '#8b97b8';
      ctx.fillText(V.formatHz(f), Math.min(Math.max(x, l + 8), l + pw - 8), t + ph + 6);
    });
    ctx.fillStyle = '#5d6a8c'; ctx.textAlign = 'right';
    ctx.fillText('Hz', w - 2, t + ph + 6);
    ctx.restore();
  }

  function drawSpectrum() {
    const canvas = $('spectrum');
    const { ctx, w, h } = fitCanvas(canvas, true);
    ctx.clearRect(0, 0, w, h);
    const plot = { l: PAD.l, t: PAD.t, pw: w - PAD.l - PAD.r, ph: h - PAD.t - PAD.b };
    if (plot.pw < 20 || plot.ph < 20) return;
    const bg = ctx.createLinearGradient(0, plot.t, 0, plot.t + plot.ph);
    bg.addColorStop(0, 'rgba(14,22,44,.55)'); bg.addColorStop(1, 'rgba(6,10,22,.75)');
    ctx.fillStyle = bg; ctx.fillRect(plot.l, plot.t, plot.pw, plot.ph);
    drawGrid(ctx, w, h, plot);
    const axis = S.axis; const fr = S.frame;
    if (axis && axis.resolved_from_hz > 25) {
      const x = plot.l + V.freqToX(axis.resolved_from_hz, plot.pw);
      ctx.fillStyle = 'rgba(251,191,36,.06)'; ctx.fillRect(plot.l, plot.t, x - plot.l, plot.ph);
      ctx.strokeStyle = 'rgba(251,191,36,.45)'; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x, plot.t); ctx.lineTo(x, plot.t + plot.ph); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = 'rgba(251,191,36,.8)'; ctx.font = '10.5px ui-monospace, Menlo, Consolas, monospace'; ctx.textAlign = 'left';
      ctx.fillText('low resolution: raise FFT size', plot.l + 6, plot.t + 12);
    }
    if (!axis || !fr || fr.bands.length !== axis.centres.length) {
      ctx.fillStyle = '#6f7ca2'; ctx.font = '14px system-ui, sans-serif'; ctx.textAlign = 'center';
      ctx.fillText(S.running ? 'Waiting for audio...' : 'Press "Start analyzer" to see the live spectrum', plot.l + plot.pw / 2, plot.t + plot.ph / 2);
      return;
    }
    const centres = axis.centres; const edges = V.bandEdges(centres);
    const yOf = (db) => plot.t + V.clamp(V.dbToY(db, plot.ph, S.top, S.bottom), 0, plot.ph);
    const xOf = (f) => plot.l + V.freqToX(f, plot.pw);
    ctx.save();
    ctx.beginPath(); ctx.rect(plot.l, plot.t, plot.pw, plot.ph); ctx.clip();
    if (S.style === 'bars') {
      for (let i = 0; i < centres.length; i++) {
        const x0 = xOf(edges[i]); const x1 = xOf(edges[i + 1]);
        const bw = Math.max(x1 - x0 - (x1 - x0 > 5 ? 2 : 0.5), 1);
        const y = yOf(fr.bands[i]);
        const t = V.clamp((fr.bands[i] - S.bottom) / (S.top - S.bottom), 0, 1);
        const c = V.levelColor(t);
        const g = ctx.createLinearGradient(0, y, 0, plot.t + plot.ph);
        g.addColorStop(0, 'rgba(' + c.join(',') + ',.95)'); g.addColorStop(1, 'rgba(' + c.join(',') + ',.12)');
        ctx.fillStyle = g; ctx.fillRect(x0 + (x1 - x0 - bw) / 2, y, bw, plot.t + plot.ph - y);
        ctx.fillStyle = 'rgba(255,255,255,.85)'; ctx.fillRect(x0 + (x1 - x0 - bw) / 2, y, bw, 1.5);
      }
    } else {
      ctx.beginPath();
      for (let i = 0; i < centres.length; i++) {
        const x = xOf(centres[i]); const y = yOf(fr.bands[i]);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      const last = xOf(centres[centres.length - 1]); const first = xOf(centres[0]);
      ctx.lineTo(last, plot.t + plot.ph); ctx.lineTo(first, plot.t + plot.ph); ctx.closePath();
      const fill = ctx.createLinearGradient(0, plot.t, 0, plot.t + plot.ph);
      fill.addColorStop(0, 'rgba(34,211,238,.42)'); fill.addColorStop(1, 'rgba(79,140,255,.02)');
      ctx.fillStyle = fill; ctx.fill();
      ctx.beginPath();
      for (let i = 0; i < centres.length; i++) {
        const x = xOf(centres[i]); const y = yOf(fr.bands[i]);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.shadowColor = 'rgba(34,211,238,.9)'; ctx.shadowBlur = 12;
      ctx.strokeStyle = '#5eead4'; ctx.lineWidth = 2; ctx.lineJoin = 'round'; ctx.stroke();
      ctx.shadowBlur = 0;
    }
    if (S.peakHold && fr.peaks) {
      ctx.strokeStyle = 'rgba(251,191,36,.9)'; ctx.fillStyle = 'rgba(251,191,36,.9)'; ctx.lineWidth = 1.4;
      if (S.style === 'bars') {
        for (let i = 0; i < centres.length; i++) {
          const x0 = xOf(edges[i]); const x1 = xOf(edges[i + 1]);
          ctx.fillRect(x0 + 1, yOf(fr.peaks[i]) - 1, Math.max(x1 - x0 - 2, 1), 2);
        }
      } else {
        ctx.beginPath();
        for (let i = 0; i < centres.length; i++) {
          const x = xOf(centres[i]); const y = yOf(fr.peaks[i]);
          if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
    }
    ctx.restore();
    if (S.hover && S.hover.x >= plot.l && S.hover.x <= plot.l + plot.pw) {
      const f = V.xToFreq(S.hover.x - plot.l, plot.pw);
      const i = V.nearestIndex(centres, f);
      ctx.strokeStyle = 'rgba(255,255,255,.55)'; ctx.setLineDash([3, 3]); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(S.hover.x, plot.t); ctx.lineTo(S.hover.x, plot.t + plot.ph); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(xOf(centres[i]), yOf(fr.bands[i]), 4, 0, Math.PI * 2); ctx.fill();
      $('readout').textContent = V.formatHz(centres[i]) + ' Hz · ' + V.noteName(centres[i]) + ' · ' +
        fr.bands[i].toFixed(1) + ' dB' + (fr.peaks ? ' · peak ' + fr.peaks[i].toFixed(1) + ' dB' : '');
    }
  }

  function drawSpectrogramRow() {
    const canvas = $('spectrogram');
    const w = Math.max(canvas.clientWidth, 10); const h = Math.max(canvas.clientHeight, 10);
    const ctx = canvas.getContext('2d');
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w; canvas.height = h; ctx.fillStyle = '#060816'; ctx.fillRect(0, 0, w, h);
    }
    const fr = S.frame; const axis = S.axis;
    if (!fr || !axis || fr.bands.length !== axis.centres.length) return;
    const pw = w - PAD.l - PAD.r; const step = 2;
    if (pw < 20) return;
    ctx.drawImage(canvas, 0, 0, w, h - step, 0, step, w, h - step);
    const img = ctx.createImageData(pw, step);
    const span = S.top - S.bottom;
    for (let x = 0; x < pw; x++) {
      const level = V.levelAt(axis.centres, fr.bands, V.xToFreq(x + 0.5, pw));
      const c = S.heat[Math.round(V.clamp((level - S.bottom) / span, 0, 1) * 255)];
      for (let r = 0; r < step; r++) {
        const o = (r * pw + x) * 4;
        img.data[o] = c[0]; img.data[o + 1] = c[1]; img.data[o + 2] = c[2]; img.data[o + 3] = 255;
      }
    }
    ctx.putImageData(img, PAD.l, 0);
  }

  function updateMeters() {
    const fr = S.frame;
    if (!fr) return;
    const dt = Math.max(Math.min((fr.t - S.lastFrameT) || 0.033, 0.2), 0.001);
    S.lastFrameT = fr.t;
    $('fillPeak').style.height = (V.meterFraction(fr.peak_dbfs) * 100).toFixed(1) + '%';
    $('fillRms').style.height = (V.meterFraction(fr.rms_dbfs) * 100).toFixed(1) + '%';
    S.peakTick = V.peakTick(S.peakTick, fr.peak_dbfs, dt, 18);
    $('tickPeak').style.bottom = 'calc(' + (V.meterFraction(S.peakTick) * 100).toFixed(1) + '% - 1px)';
    $('numPeak').textContent = fr.peak_dbfs <= -90 ? '-inf' : fr.peak_dbfs.toFixed(1);
    $('numRms').textContent = fr.rms_dbfs <= -90 ? '-inf' : fr.rms_dbfs.toFixed(1);
    $('numSpl').textContent = fr.spl_a === null || fr.spl_a === undefined ? '--' : fr.spl_a.toFixed(1);
    $('clipLed').classList.toggle('on', !!fr.clip);
  }

  function loop() {
    if (S.newFrame && !S.freeze) {
      S.newFrame = false; S.dirty = true;
      drawSpectrogramRow(); updateMeters();
    }
    if (S.dirty) { S.dirty = false; drawSpectrum(); }
    window.requestAnimationFrame(loop);
  }

  function connectStream() {
    const es = new EventSource('/api/stream?token=' + encodeURIComponent(TOKEN));
    es.addEventListener('axis', (e) => { S.axis = JSON.parse(e.data); S.dirty = true; });
    es.onmessage = (e) => { S.frame = JSON.parse(e.data); S.newFrame = true; };
    es.onerror = () => { if (S.running) setStatus('error', 'Connection lost, retrying...'); };
  }

  // ---------------------------------------------------------------- measurement
  function showSource(v) {
    S.source = v;
    $('boxSim').hidden = v !== 'simulation';
    $('boxHw').hidden = v !== 'hardware';
    updateMeasureEnabled();
  }
  function updateMeasureEnabled() {
    const busy = !!S.poll;
    $('btnMeasure').disabled = busy || (S.source === 'hardware' && !$('ack').checked);
    $('btnCancel').disabled = !busy;
  }
  function gatherParams() {
    const p = {
      source: S.source, levels: V.parseNumberList($('mLevels').value), angles: V.parseNumberList($('mAngles').value),
      duration: Number($('mDur').value), nearfield: $('mNear').checked,
      spl_offset_db: $('mSpl').value === '' ? null : Number($('mSpl').value), mic_cal_text: S.calText,
    };
    if (S.source === 'simulation') {
      p.profile = $('simProfile').value;
    } else {
      p.input_device = $('mInput').value; p.output_device = $('mOutput').value;
      p.mic_channel = Number($('mMicCh').value); p.loopback_channel = Number($('mLoopCh').value);
      p.output_channel = Number($('mOutCh').value); p.ack_safety = $('ack').checked;
    }
    return p;
  }
  function logMessage(lines) {
    const log = $('log');
    log.textContent = lines.join('\n');
    log.scrollTop = log.scrollHeight;
  }
  async function startMeasure() {
    let params;
    try { params = gatherParams(); } catch (err) { logMessage(['Error: ' + err.message]); return; }
    try {
      $('results').hidden = true; $('reportCard').hidden = true;
      await api('/api/measure/start', params);
      S.running = false; refreshRunning();
      $('progress').hidden = false; logMessage(['Starting...']);
      S.poll = window.setInterval(pollMeasure, 500);
      updateMeasureEnabled();
      setStatus('live', 'Measuring...');
    } catch (err) { logMessage(['Error: ' + err.message]); }
  }
  async function pollMeasure() {
    let st;
    try { st = await api('/api/measure/status'); } catch (err) { return; }
    logMessage(st.log.length ? st.log : ['Working...']);
    if (st.state === 'waiting' && !S.waitingShown) {
      S.waitingShown = true; $('dlgMsg').textContent = st.waiting;
      if ($('dlgWait').showModal) $('dlgWait').showModal();
    }
    if (st.state === 'done' || st.state === 'error') {
      window.clearInterval(S.poll); S.poll = null; $('progress').hidden = true;
      updateMeasureEnabled(); setStatus('', 'Idle');
      if (st.state === 'error') { logMessage(st.log.concat(['ERROR: ' + st.error])); setStatus('error', st.error); }
      else renderResult(st.result);
    }
  }
  function catColor(score) {
    return score >= 85 ? 'linear-gradient(90deg,#34d399,#22d3ee)' : score >= 60 ? 'linear-gradient(90deg,#fbbf24,#f59e0b)' : 'linear-gradient(90deg,#f43f5e,#ec4899)';
  }
  function renderResult(r) {
    S.result = r;
    $('results').hidden = false;
    $('scoreNum').textContent = r.total.toFixed(0);
    $('scoreGrade').textContent = r.grade;
    $('scoreUnc').textContent = '+/- ' + r.uncertainty.toFixed(1) + ' points (measurement uncertainty)';
    $('gaugeArc').style.strokeDasharray = (2 * Math.PI * 52 * r.total / 100).toFixed(1) + ' 999';
    const chips = $('scoreChips'); chips.innerHTML = '';
    [['coverage ' + Math.round(r.coverage * 100) + '%'], ['confidence ' + Math.round(r.confidence * 100) + '%'],
      ['f_min ' + r.quality.f_min_hz + ' Hz'], ['gate ' + r.quality.gate_ms + ' ms'], ['SNR ' + r.quality.snr_db + ' dB'],
      [r.quality.cal_applied ? 'mic calibrated' : 'NO mic calibration']].forEach((c) => chips.appendChild(el('span', 'chip', c[0])));
    const cats = $('cats'); cats.innerHTML = '';
    r.categories.forEach((c) => {
      const row = el('div', 'cat');
      const name = el('div', '', c.label);
      name.appendChild(el('small', '', c.available ? 'weight ' + Math.round(c.weight * 100) + '% · thresholds: ' + c.provenance : c.reason));
      const bar = el('div', 'bar'); const fill = el('i');
      fill.style.width = (c.available ? c.score : 0) + '%'; fill.style.background = c.available ? catColor(c.score) : 'transparent';
      bar.appendChild(fill);
      row.appendChild(name); row.appendChild(bar); row.appendChild(el('div', 'sc', c.available ? c.score.toFixed(0) : 'n/a'));
      cats.appendChild(row);
    });
    const fl = $('findings'); fl.innerHTML = '';
    if (!r.findings.length) fl.appendChild(el('p', 'hint', 'No category scores low enough to need a fix.'));
    r.findings.forEach((f) => {
      const box = el('div', 'finding ' + f.severity);
      const top = el('div', 't'); top.appendChild(el('span', '', f.title));
      const assumed = f.kind.indexOf('assumed') === 0;
      top.appendChild(el('span', 'g' + (assumed ? ' assumed' : ''), '+' + f.gain.toFixed(1) + ' pts · ' + (assumed ? 'assumed' : 'computed')));
      box.appendChild(top);
      [['Observed', f.observation], ['Likely cause', f.cause], ['Fix', f.fix]].forEach((pair) => {
        const p = el('p'); p.appendChild(el('b', '', pair[0] + ': ')); p.appendChild(document.createTextNode(pair[1])); box.appendChild(p);
      });
      fl.appendChild(box);
    });
    $('resNotes').textContent = (r.combined_eq_gain > 0 ? 'Applying all suggested EQ together: about +' + r.combined_eq_gain + ' points (re-scored). ' : '') +
      r.olive + ' ' + r.notes.join(' ');
    $('resFolder').textContent = 'Saved in: ' + r.folder;
    $('btnOpenPdf').hidden = !r.pdf_url;
    $('reportCard').hidden = false;
    $('reportFrame').src = r.report_url;
  }

  // ---------------------------------------------------------------- wiring
  function wire() {
    document.querySelectorAll('.tab-btn').forEach((b) => b.addEventListener('click', () => {
      document.querySelectorAll('.tab-btn').forEach((x) => x.classList.toggle('active', x === b));
      document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('active', t.id === 'tab-' + b.dataset.tab));
      S.dirty = true;
    }));
    $('inputDevice').addEventListener('change', () => { fillChannelsAndRates(); saveUi(); });
    $('btnStart').addEventListener('click', toggleAnalyzer);
    $('btnRefresh').addEventListener('click', () => loadState().catch((e) => setStatus('error', e.message)));
    bindSeg('segMode', (v) => pushSettings({ mode: v }));
    bindSeg('segAvg', (v) => pushSettings({ averaging: v }));
    bindSeg('segWeight', (v) => pushSettings({ weighting: v }));
    bindSeg('segStyle', (v) => { S.style = v; S.dirty = true; saveUi(); });
    $('fftSize').addEventListener('change', (e) => pushSettings({ fft_size: Number(e.target.value) }));
    $('tilt').addEventListener('change', (e) => pushSettings({ tilt_db_per_oct: Number(e.target.value) }));
    $('splOffset').addEventListener('change', (e) => pushSettings({ spl_offset_db: e.target.value === '' ? null : Number(e.target.value) }));
    const range = () => {
      S.top = Number($('rangeTop').value); S.bottom = Number($('rangeBottom').value);
      if (S.bottom > S.top - 20) { S.bottom = S.top - 20; $('rangeBottom').value = String(S.bottom); }
      S.dirty = true; saveUi();
    };
    $('rangeTop').addEventListener('input', range); $('rangeBottom').addEventListener('input', range);
    $('btnPeak').addEventListener('click', () => { S.peakHold = !S.peakHold; $('btnPeak').textContent = 'Peak hold: ' + (S.peakHold ? 'on' : 'off'); pushSettings({ peak_hold: S.peakHold }); });
    $('btnResetPeaks').addEventListener('click', () => pushSettings({ reset_peaks: true }));
    $('btnFreeze').addEventListener('click', toggleFreeze);
    const sp = $('spectrum');
    sp.addEventListener('mousemove', (e) => { const r = sp.getBoundingClientRect(); S.hover = { x: e.clientX - r.left, y: e.clientY - r.top }; S.dirty = true; });
    sp.addEventListener('mouseleave', () => { S.hover = null; $('readout').textContent = 'Move the cursor over the spectrum'; S.dirty = true; });
    window.addEventListener('resize', () => { S.dirty = true; });
    if (window.ResizeObserver) new ResizeObserver(() => { S.dirty = true; }).observe($('spectrum').parentElement);
    window.addEventListener('keydown', (e) => {
      const tag = (e.target && e.target.tagName) || '';
      if (['INPUT', 'SELECT', 'TEXTAREA'].includes(tag)) return;
      if (e.code === 'Space') { e.preventDefault(); toggleAnalyzer(); }
      else if (e.key === 'p' || e.key === 'P') pushSettings({ reset_peaks: true });
      else if (e.key === 'f' || e.key === 'F') toggleFreeze();
    });
    // measurement tab
    bindSeg('segSource', showSource);
    $('ack').addEventListener('change', updateMeasureEnabled);
    $('btnMeasure').addEventListener('click', startMeasure);
    $('btnCancel').addEventListener('click', () => api('/api/measure/cancel', {}).catch(() => {}));
    $('calFile').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) { S.calText = null; return; }
      const rd = new FileReader();
      rd.onload = () => { S.calText = String(rd.result); logMessage(['Loaded calibration file: ' + f.name]); };
      rd.readAsText(f);
    });
    $('dlgOk').addEventListener('click', () => { S.waitingShown = false; $('dlgWait').close(); api('/api/measure/continue', {}).catch(() => {}); });
    $('dlgCancel').addEventListener('click', () => { S.waitingShown = false; $('dlgWait').close(); api('/api/measure/cancel', {}).catch(() => {}); });
    $('btnOpenReport').addEventListener('click', () => S.result && api('/api/open', { url: S.result.report_url }).catch((e) => logMessage([e.message])));
    $('btnOpenPdf').addEventListener('click', () => S.result && S.result.pdf_url && api('/api/open', { url: S.result.pdf_url }).catch((e) => logMessage([e.message])));
  }
  function toggleFreeze() {
    S.freeze = !S.freeze;
    $('btnFreeze').textContent = S.freeze ? 'Resume' : 'Freeze';
  }

  async function init() {
    wire();
    showSource('simulation');
    try { await loadState(); } catch (err) { setStatus('error', 'Engine not reachable: ' + err.message); }
    connectStream();
    window.requestAnimationFrame(loop);
  }
  init();
})();
