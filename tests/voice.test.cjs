/* Optional extra tests with Node 20+. No network or recorded voice required. */
'use strict';
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { gunzipSync } = require('node:zlib');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const root = join(__dirname, '..');
const ctx = vm.createContext({ atob });
for (const script of ['stage.js', 'voice.js', 'rig.js', 'opening.js']) {
  vm.runInContext(readFileSync(join(root, 'ui', script), 'utf8'), ctx, { filename: script });
}
const voice = ctx.VoiceStage;
const own = process.env.LUMIMOTION_TEST_SCENE;
const scene = JSON.parse(gunzipSync(readFileSync(own || join(root, 'example/v1/preview.json.gz'))));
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
  assert.equal(
    m.CurveCount,
    8 + scene.parameters.filter((p) => ['ParamMouthWidth', 'ParamTongue'].includes(p.id)).length,
  );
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
test('the example has independent ears, tail and all five visible fingertips', { skip: !!own }, () => {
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
});
test('mouth, gaze and arm tracks remain finite on this rig', () => {
  for (let k = 0; k < 120; k++) {
    const pose = voice.perform(scene, tone, k / 60, 1.5, true, true);
    assert.ok(Object.values(pose).every(Number.isFinite));
  }
});
test('the opening uses the actual layer stack and rejoins without changing its resting geometry', () => {
  const player = new ctx.LumiStage(scene);
  const source = player.eval({}).map((m) => m.xy.slice());
  let moved = false;
  for (const t of [0, 1.7, 2.91, 3.12, 4.36, 5.98, 7.55, 8]) {
    const cue = ctx.AtelierOpening.compose(scene, 1920, 1080, t);
    assert.ok(cue.view.scale > 0 && Object.values(cue.view).every(Number.isFinite));
    const objects = player.eval(cue.values);
    assert.equal(objects.length, scene.layers.length);
    cue.project(objects);
    for (let k = 0; k < objects.length; k++) {
      const a = objects[k].xy;
      assert.ok(a.every(Number.isFinite));
      if (t === 2.91 && Math.abs(source[k][0] - a[0]) > scene.width * 0.1) moved = true;
      if (t === 0 || t === 8) assert.ok(a.every((v, n) => Math.abs(v - source[k][n]) < 0.01));
    }
  }
  if (scene.layers.some((p) => ['back', 'back_hair'].includes(p.role))) assert.ok(moved);
});
test('the opening chime is exactly eight seconds and has headroom', () => {
  let sound;
  const buf = ctx.AtelierOpening.score({
    sampleRate: 24000,
    createBuffer: (n, s) => {
      sound = new Float32Array(s);
      return { getChannelData: () => sound };
    },
  });
  assert.equal(buf.getChannelData().length, 192000);
  const peak = sound.reduce((m, x) => Math.max(m, Math.abs(x)), 0);
  assert.ok(peak > 0.01 && peak < 0.99);
});
test('a vertical opening keeps the scattered hair and garments in the portrait frame', () => {
  const scene = JSON.parse(gunzipSync(readFileSync(own || join(root, 'example/v1/preview.json.gz'))));
  const player = new ctx.LumiStage(scene);
  for (const at of [2.98, 3.16, 3.3]) {
    const cue = ctx.AtelierOpening.compose(scene, 720, 1280, at),
      mesh = player.eval(cue.values);
    cue.project(mesh);
    for (const [i, m] of mesh.entries()) {
      const layer = scene.layers[i];
      if (!['back', 'veil', 'pin', 'bow', 'lock', 'charm'].includes(layer.role)) continue;
      for (let k = 0; k < m.xy.length; k += 2) {
        const x = m.xy[k] * cue.view.scale + cue.view.x,
          y = m.xy[k + 1] * cue.view.scale + cue.view.y;
        assert.ok(x >= 0 && x <= 720 && y >= 0 && y <= 1280, layer.id + ' outside stage at ' + at);
      }
    }
  }
});
