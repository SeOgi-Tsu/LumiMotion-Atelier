/* Optional extra tests with Node 20+. No network or recorded voice required. */
'use strict';
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { gunzipSync } = require('node:zlib');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const root = join(__dirname, '..');
const ctx = vm.createContext({});
for (const script of ['stage.js', 'voice.js']) {
  vm.runInContext(readFileSync(join(root, 'ui', script), 'utf8'), ctx, { filename: script });
}
const voice = ctx.VoiceStage;
const scene = JSON.parse(gunzipSync(readFileSync(join(root, 'example/v1/preview.json.gz'))));
function make(amp, rate = 24000, length = 2.114) {
  const x = Float32Array.from({ length: Math.round(rate * length) }, (_, i) => amp(i / rate));
  return voice.analyse({
    duration: x.length / rate,
    length: x.length,
    sampleRate: rate,
    numberOfChannels: 1,
    getChannelData: () => x,
  });
}
const tone = make((t) => (t > 0.35 && t < 1.28 ? 0.3 * Math.sin(1256 * t) + 0.16 * Math.sin(2470 * t) : 0));

test('a silent track never opens the jaw', () => {
  const s = make(() => 0);
  assert.ok(s.rows.every((v) => v[0] === 0));
  assert.throws(() => make(() => 0, 24000, 0.05));
});
test('opening follows a signal, then closes during a pause', () => {
  for (const time of [0.12, 0.21, 1.75, 2.05]) assert.equal(voice.sample(tone, time)[0], 0);
  assert.ok(voice.sample(tone, 0.67)[0] > 0.35);
  assert.ok(tone.rows.every((row) => row.every(Number.isFinite)));
  assert.ok(tone.rows.every((row) => row[0] >= 0 && row[0] <= 1));
});
test('motion3 duration and segment counts remain exact on fractional seconds', () => {
  const motion = voice.motion(scene, tone, 1, true, false);
  const m = motion.Meta;
  assert.equal(m.Fps, 60);
  assert.equal(m.CurveCount, 8);
  let segments = 0;
  for (const c of motion.Curves) {
    const p = scene.parameters.find((p) => p.id === c.Id);
    assert.ok(p);
    const s = c.Segments;
    assert.equal(s.length % 3, 2);
    assert.equal(s.at(-2), m.Duration);
    for (let i = 0; i < s.length; i += 3) {
      if (i) {
        assert.equal(s[i - 1], 0);
        assert.ok(s[i] > s[i - 3]);
        segments++;
      }
      assert.ok(s[i + 1] >= p.keys[0] && s[i + 1] <= p.keys.at(-1));
    }
    assert.equal(s.at(-1), p.initial);
  }
  assert.equal(segments, m.TotalSegmentCount);
  assert.equal(segments + m.CurveCount, m.TotalPointCount);
});
test('the example has independent ears, tail and all five visible fingertips', () => {
  const ids = new Set(scene.parameters.map((p) => p.id));
  for (const name of [
    'EarR',
    'EarL',
    'TailSway',
    'TailTip',
    'WristR',
    'FanR',
    'DigitR1',
    'DigitR2',
    'DigitR3',
    'DigitR4',
    'DigitR5',
  ])
    assert.ok(ids.has('Param' + name), name);
  for (let k = 0; k < 120; k++) {
    const pose = voice.perform(scene, tone, k / 60, 1.5, true, true);
    assert.ok(Object.values(pose).every(Number.isFinite));
  }
});
