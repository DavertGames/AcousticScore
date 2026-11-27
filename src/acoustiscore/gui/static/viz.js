/* AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
 * Pure helpers for the analyzer view (axis maths, palettes, formatting).
 * No DOM access here, so they are unit-tested with node (tests_js/). */
(function (root) {
  'use strict';
  const FMIN = 20;
  const FMAX = 20000;
  const LOG_SPAN = Math.log(FMAX / FMIN);

  const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
  const lerp = (a, b, t) => a + (b - a) * t;

  function freqToX(f, width) {
    return (Math.log(Math.max(f, FMIN) / FMIN) / LOG_SPAN) * width;
  }
  function xToFreq(x, width) {
    return FMIN * Math.exp(clamp(x / width, 0, 1) * LOG_SPAN);
  }
  function dbToY(db, height, top, bottom) {
    return ((top - db) / (top - bottom)) * height;
  }
  function yToDb(y, height, top, bottom) {
    return top - (y / height) * (top - bottom);
  }

  function formatHz(f) {
    if (f >= 1000) {
      const k = f / 1000;
      const s = Math.abs(k - Math.round(k)) < 0.005 ? String(Math.round(k)) : k.toFixed(1).replace(/\.0$/, '');
      return s + 'k';
    }
    return String(Math.round(f));
  }

  function niceDbTicks(top, bottom) {
    const span = top - bottom;
    const step = span > 100 ? 20 : span > 50 ? 10 : 5;
    const ticks = [];
    for (let v = Math.ceil(bottom / step) * step; v <= top + 1e-9; v += step) ticks.push(v);
    return ticks;
  }

  const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  function noteName(f) {
    const n = 12 * Math.log2(f / 440) + 69;
    const r = Math.round(n);
    const cents = Math.round((n - r) * 100);
    const name = NOTE_NAMES[((r % 12) + 12) % 12] + (Math.floor(r / 12) - 1);
    return name + ' ' + (cents >= 0 ? '+' : '') + cents + 'c';
  }

  function gradientColor(stops, t) {
    const x = clamp(t, 0, 1);
    for (let i = 1; i < stops.length; i++) {
      if (x <= stops[i][0]) {
        const [t0, c0] = stops[i - 1];
        const [t1, c1] = stops[i];
        const k = t1 === t0 ? 0 : (x - t0) / (t1 - t0);
        return [lerp(c0[0], c1[0], k), lerp(c0[1], c1[1], k), lerp(c0[2], c1[2], k)].map(Math.round);
      }
    }
    return stops[stops.length - 1][1].slice();
  }

  const HEAT_STOPS = [
    [0.0, [6, 8, 22]], [0.2, [40, 20, 110]], [0.4, [110, 30, 150]],
    [0.6, [210, 60, 110]], [0.8, [250, 160, 50]], [1.0, [255, 245, 170]],
  ];
  const BAR_STOPS = [
    [0.0, [34, 211, 238]], [0.45, [52, 211, 153]], [0.75, [251, 191, 36]], [1.0, [244, 63, 94]],
  ];
  const heatColor = (t) => gradientColor(HEAT_STOPS, t);
  const levelColor = (t) => gradientColor(BAR_STOPS, t);
  function buildHeatLut(n) {
    const size = n || 256;
    const lut = new Array(size);
    for (let i = 0; i < size; i++) lut[i] = heatColor(i / (size - 1));
    return lut;
  }

  /** Edges (Hz) for drawing bars: geometric mid-points; ends mirror their neighbour. */
  function bandEdges(centres) {
    const n = centres.length;
    if (n === 0) return [];
    if (n === 1) return [centres[0] / 1.12, centres[0] * 1.12];
    const edges = [centres[0] / Math.sqrt(centres[1] / centres[0])];
    for (let i = 1; i < n; i++) edges.push(Math.sqrt(centres[i - 1] * centres[i]));
    edges.push(centres[n - 1] * Math.sqrt(centres[n - 1] / centres[n - 2]));
    return edges;
  }

  function nearestIndex(centres, f) {
    let lo = 0;
    let hi = centres.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (centres[mid] <= f) lo = mid; else hi = mid;
    }
    return Math.abs(Math.log(f / centres[lo])) <= Math.abs(Math.log(f / centres[hi])) ? lo : hi;
  }

  /** Level at frequency f by interpolation in log-frequency (flat outside the axis). */
  function levelAt(centres, levels, f) {
    if (f <= centres[0]) return levels[0];
    const last = centres.length - 1;
    if (f >= centres[last]) return levels[last];
    const j = nearestIndex(centres, f);
    const i = centres[j] <= f ? j : j - 1;
    const k = (Math.log(f) - Math.log(centres[i])) / (Math.log(centres[i + 1]) - Math.log(centres[i]));
    return lerp(levels[i], levels[i + 1], k);
  }

  const meterFraction = (db, floor) => clamp((db - (floor || -60)) / -(floor || -60), 0, 1);
  const peakTick = (prev, db, dt, decayDbPerS) => Math.max(db, prev - (decayDbPerS || 20) * dt);

  function parseNumberList(text) {
    const parts = String(text).split(/[\s,;]+/).filter((s) => s.length);
    const values = parts.map(Number);
    if (!values.length || values.some((v) => !Number.isFinite(v))) throw new Error('Enter numbers separated by commas');
    return values;
  }

  const api = {
    FMIN, FMAX, clamp, lerp, freqToX, xToFreq, dbToY, yToDb, formatHz, niceDbTicks, noteName,
    heatColor, levelColor, buildHeatLut, bandEdges, nearestIndex, levelAt, meterFraction, peakTick,
    parseNumberList,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Viz = api;
})(typeof window !== 'undefined' ? window : globalThis);
