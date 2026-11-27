// AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
// Unit tests for the pure helpers in src/acoustiscore/gui/static/viz.js (run with: node tests/js/test_viz.js)
'use strict';
const assert = require('assert');
const path = require('path');
const V = require(path.join(__dirname, '..', '..', 'src', 'acoustiscore', 'gui', 'static', 'viz.js'));

let passed = 0;
function test(name, fn) { fn(); passed += 1; console.log('ok  ' + name); }
const near = (a, b, tol) => assert.ok(Math.abs(a - b) <= (tol || 1e-9), `${a} vs ${b}`);

test('freq axis is logarithmic and invertible', () => {
  near(V.freqToX(20, 1000), 0); near(V.freqToX(20000, 1000), 1000);
  near(V.freqToX(632.4555, 1000), 500, 0.01);          // geometric mean of 20 and 20k
  [20, 31.5, 100, 1000, 12500, 20000].forEach((f) => near(V.xToFreq(V.freqToX(f, 800), 800), f, f * 1e-9));
  near(V.xToFreq(-50, 800), 20); near(V.xToFreq(5000, 800), 20000);   // clamped
});
test('db axis maps top to 0 and bottom to height', () => {
  near(V.dbToY(0, 300, 0, -100), 0); near(V.dbToY(-100, 300, 0, -100), 300); near(V.dbToY(-50, 300, 0, -100), 150);
  near(V.yToDb(V.dbToY(-37, 300, 0, -100), 300, 0, -100), -37);
});
test('formatHz', () => {
  assert.strictEqual(V.formatHz(20), '20'); assert.strictEqual(V.formatHz(999.6), '1000');
  assert.strictEqual(V.formatHz(1000), '1k'); assert.strictEqual(V.formatHz(12500), '12.5k'); assert.strictEqual(V.formatHz(20000), '20k');
});
test('niceDbTicks picks 5/10/20 dB steps', () => {
  assert.deepStrictEqual(V.niceDbTicks(0, -100), [-100, -90, -80, -70, -60, -50, -40, -30, -20, -10, 0]);
  assert.deepStrictEqual(V.niceDbTicks(0, -40), [-40, -35, -30, -25, -20, -15, -10, -5, 0]);
  assert.deepStrictEqual(V.niceDbTicks(10, -140), [-140, -120, -100, -80, -60, -40, -20, 0]);
});
test('noteName', () => {
  assert.strictEqual(V.noteName(440), 'A4 +0c'); assert.strictEqual(V.noteName(261.6256), 'C4 +0c');
  assert.strictEqual(V.noteName(1000), 'B5 +21c'); assert.strictEqual(V.noteName(27.5), 'A0 +0c');
});
test('palettes are valid and monotonic in brightness for heat', () => {
  [0, 0.3, 0.7, 1, -1, 2].forEach((t) => { V.heatColor(t).concat(V.levelColor(t)).forEach((c) => assert.ok(c >= 0 && c <= 255)); });
  const lum = (c) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  for (let t = 0.05; t <= 1; t += 0.05) assert.ok(lum(V.heatColor(t)) >= lum(V.heatColor(t - 0.05)) - 1);
  assert.deepStrictEqual(V.levelColor(0), [34, 211, 238]); assert.deepStrictEqual(V.levelColor(1), [244, 63, 94]);
  const lut = V.buildHeatLut(256); assert.strictEqual(lut.length, 256); assert.deepStrictEqual(lut[0], V.heatColor(0));
});
test('bandEdges brackets every centre', () => {
  const centres = [100, 125, 160, 200, 250];
  const e = V.bandEdges(centres);
  assert.strictEqual(e.length, centres.length + 1);
  centres.forEach((c, i) => assert.ok(e[i] < c && c < e[i + 1]));
  for (let i = 1; i < e.length; i++) assert.ok(e[i] > e[i - 1]);
});
test('nearestIndex and levelAt', () => {
  const c = [100, 200, 400, 800]; const l = [0, -6, -12, -18];
  assert.strictEqual(V.nearestIndex(c, 90), 0); assert.strictEqual(V.nearestIndex(c, 270), 1);
  assert.strictEqual(V.nearestIndex(c, 300), 2); assert.strictEqual(V.nearestIndex(c, 5000), 3);
  near(V.levelAt(c, l, 200), -6); near(V.levelAt(c, l, Math.sqrt(200 * 400)), -9); near(V.levelAt(c, l, 10), 0); near(V.levelAt(c, l, 9999), -18);
});
test('meter helpers', () => {
  near(V.meterFraction(0), 1); near(V.meterFraction(-60), 0); near(V.meterFraction(-30), 0.5); near(V.meterFraction(-200), 0); near(V.meterFraction(10), 1);
  near(V.peakTick(-10, -30, 0.5, 20), -20); near(V.peakTick(-10, -5, 0.5, 20), -5);
});
test('parseNumberList', () => {
  assert.deepStrictEqual(V.parseNumberList('-30, -20 -10;0'), [-30, -20, -10, 0]);
  assert.throws(() => V.parseNumberList('a, 3')); assert.throws(() => V.parseNumberList('  '));
});
console.log(passed + ' viz tests passed');
