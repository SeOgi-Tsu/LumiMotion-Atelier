/* Numeric tracking and replay checks. No MediaPipe download or device is needed. */
'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
require('../ui/face-map.js');
require('../ui/take.js');
const { read, map, Neutral, idle, Dynamics, constrain } = globalThis.LumiFace;
const { MotionTape, Replay, guide } = globalThis.LumiTake;

function face() {
  const pts = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5 }));
  for (const [i, x] of [
    [33, 0.25],
    [133, 0.4],
    [362, 0.6],
    [263, 0.75],
    [468, 0.325],
    [473, 0.675],
    [61, 0.4],
    [291, 0.6],
  ])
    pts[i].x = x;
  const names =
    'eyeBlinkLeft eyeBlinkRight eyeLookUpLeft eyeLookUpRight eyeLookDownLeft eyeLookDownRight jawOpen mouthSmileLeft mouthSmileRight mouthFrownLeft mouthFrownRight mouthPucker mouthFunnel mouthStretchLeft mouthStretchRight browInnerUp browOuterUpLeft browOuterUpRight browDownLeft browDownRight mouthRight mouthLeft'.split(
      ' ',
    );
  return {
    faceLandmarks: [pts],
    faceBlendshapes: [{ categories: names.map((categoryName) => ({ categoryName, score: 0.01 })) }],
    facialTransformationMatrixes: [{ data: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1] }],
  };
}
const center = read(face());
const config = {
  parameters: [
    { id: 'ParamAngleX', initial: 0, keys: [-30, 0, 30] },
    { id: 'ParamMouthOpenY', initial: 0, keys: [0, 0.5, 1] },
    { id: 'ParamEyeLOpen', initial: 1, keys: [0, 1] },
    { id: 'ParamHandR', initial: 0, keys: [0, 1, 2] },
    { id: 'ParamHairFront', initial: 0, keys: [-1, 1] },
  ],
};
test('frame extraction rejects missing, partial or distant faces', () => {
  assert.equal(read({}), null);
  assert.ok(center && Object.values(center).every(Number.isFinite));
  const sample = face();
  sample.faceLandmarks[0][263].x = 0.27;
  assert.equal(read(sample), null);
  const incomplete = face();
  incomplete.faceBlendshapes[0].categories.pop();
  assert.equal(read(incomplete), null);
  const pose = face();
  pose.facialTransformationMatrixes[0].data[8] = 0.5;
  pose.facialTransformationMatrixes[0].data[10] = Math.sqrt(0.75);
  assert.ok(Math.abs(read(pose).x - 30) < 0.001);
});
test('calibration waits for twelve steady open-eye closed-mouth detections', () => {
  const n = new Neutral();
  for (const problem of [null, { left: 0.9 }, { gap: 0.22 }, { jaw: 0.4 }, { z: 30 }]) {
    for (let i = 0; i < 10; i++) assert.equal(n.feed(center), false);
    assert.equal(n.feed(problem ? { ...center, ...problem } : null), false);
    assert.equal(n.samples.length, 0);
  }
  n.feed({ ...center, x: -10 });
  for (let i = 0; i < 11; i++) assert.equal(n.feed({ ...center, x: i === 5 ? 1 : 0 }), false);
  assert.equal(n.feed(center), true);
  assert.equal(n.center.x, 0);
  n.start();
  assert.equal(n.center, null);
});
test('mirroring switches horizontal movement, roll, gaze and wink, not pitch or jaw', () => {
  const sample = { ...center, x: 25, y: 12, z: 6, irisX: 0.12, left: 0.9, jaw: 0.38, gap: 0.12, browL: 0.45 };
  const a = map(sample, center),
    b = map(sample, center, { mirror: false });
  for (const k of ['ParamAngleX', 'ParamAngleZ', 'ParamEyeBallX']) assert.equal(a[k], -b[k]);
  assert.equal(a.ParamAngleY, b.ParamAngleY);
  assert.equal(a.ParamEyeROpen, 0);
  assert.equal(b.ParamEyeLOpen, 0);
  assert.equal(a.ParamEyeLOpen, 1);
  assert.equal(a.ParamBrowRY, b.ParamBrowLY);
  assert.equal(a.ParamMouthOpenY, b.ParamMouthOpenY);
  assert.ok(a.ParamMouthOpenY > 0.65);
  assert.equal(map({ ...center, jaw: 0.026, gap: 0.01 }, center).ParamMouthOpenY, 0);
  assert.ok(Math.abs(map({ ...center, x: 0.21 }, center).ParamAngleX) < 1e-8);
});
test('blinks respond before body, hair trails then all return to rest on loss', () => {
  const drive = new Dynamics();
  const p = map({ ...center, x: -18, z: 3, right: 0.98, jaw: 0.55 }, center);
  const first = drive.step(p, 1 / 30, 1, 1, 0, 0);
  assert.ok(first.ParamEyeLOpen < 0.18);
  assert.ok(first.ParamBodyAngleX > 0 && first.ParamBodyAngleX < first.ParamAngleX * 0.14);
  assert.ok(Math.abs(first.ParamHairSide) > 0.03);
  let state;
  for (let i = 0; i < 180; i++) state = drive.step(idle, 1 / 60, 1, 1, 0, i / 60);
  assert.equal(state.ParamMouthOpenY, 0);
  assert.equal(state.ParamEyeLOpen, 1);
  assert.equal(state.ParamAngleX, 0);
  assert.ok(Math.abs(state.ParamBodyAngleX) < 0.01);
  assert.ok(Math.abs(state.ParamHairFront) < 0.002);
  const bounded = constrain({ ParamAngleX: 60, ParamMouthOpenY: -1, ParamEyeLOpen: NaN }, config.parameters);
  assert.deepEqual(bounded, { ParamAngleX: 30, ParamMouthOpenY: 0, ParamEyeLOpen: 1 });
});
test('replay retains the irregular keyframes and never overshoots or reopens a closed mouth', () => {
  const replay = new Replay(config, 720, 1280, true, false);
  assert.throws(() => replay.at(0));
  const pts = [
    [0, -8, 0],
    [0.24, -19, 0.8],
    [0.28, 3, 0.2],
    [0.32, 17, 0],
    [0.97, 18, 0],
    [1.03, 14, 0.86],
  ];
  for (const [t, x, y] of pts)
    replay.add(
      t,
      { ParamAngleX: x, ParamMouthOpenY: y, ParamHandR: t > 0.3 ? 2 : 0 },
      { x, y: 0, scale: 1 },
      'night',
    );
  for (let i = 1; i < pts.length; i++) {
    const [ta, xa, ya] = pts[i - 1],
      [tb, xb, yb] = pts[i];
    for (let k = 0; k <= 60; k++) {
      const t = ta + ((tb - ta) * k) / 60;
      const { values: p, view } = replay.at(t);
      assert.ok(p.ParamAngleX >= Math.min(xa, xb) - 1e-6 && p.ParamAngleX <= Math.max(xa, xb) + 1e-6);
      assert.ok(p.ParamMouthOpenY >= Math.min(ya, yb) - 1e-6 && p.ParamMouthOpenY <= Math.max(ya, yb) + 1e-6);
      assert.ok([0, 2].includes(p.ParamHandR));
      assert.ok(Number.isFinite(view.x));
    }
  }
  assert.equal(replay.at(0.56).values.ParamMouthOpenY, 0);
  assert.equal(replay.at(8).values.ParamAngleX, 14);
});
test('the portable motion track is model parameters only, duration is exact and tails survive', () => {
  const tape = new MotionTape(config);
  assert.throws(() => tape.build(1));
  for (const t of [0, 0.001, 0.002, 0.56, 1.42, 2.1, 2.4, NaN])
    tape.add(t, { ParamAngleX: t * 22, ParamHairFront: 0.2, microphone: 'no', landmarks: [1, 2] });
  const data = tape.build(2.40167);
  assert.equal(data.Meta.Duration, 2.40167);
  assert.doesNotMatch(JSON.stringify(data), /landmark|microphone|HairFront|stream|blob/);
  let points = 0;
  for (const curve of data.Curves) {
    const s = curve.Segments;
    assert.equal(s[0], 0);
    assert.equal(s.at(-2), data.Meta.Duration);
    for (let i = 0; i < s.length; i += 3) {
      points++;
      if (i) assert.ok(s[i] > s[i - 3]);
      assert.ok(Number.isFinite(s[i + 1]));
    }
  }
  assert.equal(points, data.Meta.TotalPointCount);
  assert.equal(points - data.Curves.length, data.Meta.TotalSegmentCount);
  assert.equal(data.Curves[0].Segments.at(-1), 30);
});
test('guided takes include speech, a mouth-closed beat and an exact stop', () => {
  assert.equal(guide(-0.01), '');
  assert.match(guide(6.08), /说一句/);
  assert.match(guide(9.1), /合嘴/);
  assert.match(guide(11.99), /歪头/);
  assert.equal(guide(12), '');
});
