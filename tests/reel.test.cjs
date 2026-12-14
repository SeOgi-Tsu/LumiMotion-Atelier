/* Node-only test. Supports a chosen private scene via the same test override as voice.test. */
'use strict';
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { gunzipSync } = require('node:zlib');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const ctx = vm.createContext({ atob });
const ui = join(__dirname, '..', 'ui');
for (const file of ['stage.js', 'reel.js', 'signup.js']) {
  vm.runInContext(readFileSync(join(ui, file), 'utf8'), ctx, { filename: file });
}
const scene = JSON.parse(
  gunzipSync(readFileSync(process.env.LUMIMOTION_TEST_SCENE || join(ui, '../example/v1/preview.json.gz'))),
);
const { Reel, StudioSignup } = ctx;
const step = (clip, face = '', speed = 1) => ({ clip, face, speed });
test('a compiled reel is one linear, bounded motion, with a neutral seam and true curve counts', () => {
  const steps = Reel.defaults(scene),
    schedule = Reel.plan(scene, steps);
  const { motion, marks } = Reel.compile(scene, steps);
  const m = motion.Meta;
  assert.equal(m.Fps, 60);
  assert.equal(m.Duration, schedule.duration);
  assert.equal(marks.length, steps.length);
  assert.equal(Reel.active(marks, 0), 0);
  assert.equal(Reel.active(marks, m.Duration), steps.length - 1);
  assert.equal(m.CurveCount, motion.Curves.length);
  assert.equal(m.TotalSegmentCount, m.CurveCount * schedule.n);
  assert.equal(m.TotalPointCount, m.CurveCount * (schedule.n + 1));
  for (const c of motion.Curves) {
    const p = scene.parameters.find((v) => v.id === c.Id);
    assert.ok(p);
    const points = c.Segments;
    assert.equal(points.at(-2), m.Duration);
    assert.equal(points.length, 2 + schedule.n * 3);
    assert.ok(Math.abs(points[1] - p.initial) < 0.00002);
    assert.ok(Math.abs(points.at(-1) - p.initial) < 0.00002);
    for (let i = 0; i < points.length; i += 3) {
      if (i) {
        assert.equal(points[i - 1], 0);
        assert.ok(points[i] > points[i - 3]);
      }
      assert.ok(points[i + 1] >= p.keys[0] - 0.00002 && points[i + 1] <= p.keys.at(-1) + 0.00002);
    }
  }
});
test('expression and speed are per segment and the model stays unchanged', () => {
  const key = Object.keys(scene.expressions)[0],
    clip = Object.keys(scene.motions)[0];
  const before = JSON.stringify(scene.motions[clip]);
  const src = Reel.plan(scene, [step(clip)]);
  const { motion } = Reel.compile(scene, [step(clip, key, 1.25)]);
  assert.ok(motion.Meta.Duration < src.duration);
  for (const x of scene.expressions[key].Parameters) {
    const c = motion.Curves.find((v) => v.Id === x.Id);
    const p = scene.parameters.find((v) => v.id === x.Id);
    if (p)
      assert.ok(
        Math.abs(
          ctx.atTime(c, motion.Meta.Duration * 0.5) - Math.max(p.keys[0], Math.min(p.keys.at(-1), x.Value)),
        ) < 0.0001,
      );
  }
  assert.equal(JSON.stringify(scene.motions[clip]), before);
});
test('invalid preset, prototype names, out-of-range duration or speed cannot form a reel', () => {
  for (const rows of [
    [],
    [step('__proto__')],
    [step('Idle', 'constructor')],
    [step('Idle', '', 4)],
    Array(9).fill(step('Wink')),
    Array(8).fill(step('Idle', '', 0.8)),
  ]) {
    assert.throws(() => Reel.compile(scene, rows));
  }
});
test('hand poses always select a discrete key and the blend never overshoots', () => {
  const make = (x) => ({
    Meta: { Duration: 1 },
    Curves: [
      { Id: 'ParamHandR', Segments: [0, x, 0, 1, x] },
      { Id: 'ParamAngleX', Segments: [0, x * 10, 0, 1, x * 10] },
    ],
  });
  const source = {
    parameters: [
      { id: 'ParamHandR', initial: 0, keys: [0, 1, 2] },
      { id: 'ParamAngleX', initial: 0, keys: [-30, 0, 30] },
    ],
    motions: { A: make(1), B: make(2) },
  };
  const output = Reel.compile(source, [step('A'), step('B')]);
  for (const [k, c] of output.motion.Curves.entries()) {
    const array = c.Segments.filter((v, i) => i % 3 === 1);
    if (k === 0) assert.ok(array.every((n) => [0, 1, 2].includes(n)));
    else assert.ok(array.every((n) => n >= 0 && n <= 20));
  }
});
test('registration belongs to a single provider, never to local or Google routes', () => {
  const state = { registration: { rh: { url: 'rh' }, zzai: { url: 'zzai' } } },
    job = { status: 'ready' };
  for (const e of ['local', 'gemini', 'flow', 'example', 'authored']) {
    assert.equal(StudioSignup.plan(state, e), null);
    assert.equal(StudioSignup.needed(state, e, job), false);
  }
  for (const e of ['rh', 'workbench', 'zzai']) {
    assert.ok(StudioSignup.needed(state, e, job));
    assert.equal(StudioSignup.choice(state, e, job), null);
    assert.equal(StudioSignup.plan(state, e).url, e === 'workbench' ? 'rh' : e);
    assert.equal(StudioSignup.needed(state, e, { status: 'paused' }), false);
  }
});
