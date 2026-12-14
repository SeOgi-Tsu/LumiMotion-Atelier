/* Pure numerical camera rig. Browser and worker retain no image or landmark history. */
'use strict';
((out) => {
  const cut = (n, a = -1, b = 1) => Math.min(b, Math.max(a, n));
  const one = (n) => cut(n, 0, 1);
  const deg = 180 / Math.PI;
  const ease = (n, a, b) => {
    const t = one((n - a) / (b - a));
    return t * t * (3 - 2 * t);
  };
  const follow = (a, b, dt, tau) => a + (b - a) * -Math.expm1(-dt / tau);
  const median = (values) => values.slice().sort((a, b) => a - b)[Math.floor(values.length / 2)];
  const relative = (p, a, b) =>
    ((p.x - a.x) * (b.x - a.x) + (p.y - a.y) * (b.y - a.y)) /
    Math.max(1e-8, (b.x - a.x) ** 2 + (b.y - a.y) ** 2);
  // Face Landmarker uses a column-major transform. x/y/z here are camera
  // coordinates. Mirroring and the character's eye naming happen in map().
  function read(result) {
    const pts = result.faceLandmarks?.[0],
      mat = result.facialTransformationMatrixes?.[0]?.data;
    if (!pts || pts.length < 468 || !mat || mat.length !== 16) return null;
    const v = Object.create(null);
    for (const c of result.faceBlendshapes?.[0]?.categories ?? []) v[c.categoryName] = one(c.score);
    const avg = (a, b) => (v[a] + v[b]) * 0.5;
    const dist = (a, b) => Math.hypot(pts[b].x - pts[a].x, pts[b].y - pts[a].y);
    if (dist(33, 263) < 0.045) return null;
    const gaze =
      pts.length > 477
        ? (relative(pts[468], pts[33], pts[133]) + relative(pts[473], pts[362], pts[263])) * 0.5 - 0.5
        : 0;
    const s = {
      x: deg * Math.atan2(mat[8], mat[10]),
      y: deg * Math.atan2(mat[9], Math.hypot(mat[8], mat[10])),
      z: deg * Math.atan2(mat[1], mat[0]),
      left: v.eyeBlinkLeft,
      right: v.eyeBlinkRight,
      irisX: gaze,
      irisY: avg('eyeLookUpLeft', 'eyeLookUpRight') - avg('eyeLookDownLeft', 'eyeLookDownRight'),
      jaw: v.jawOpen,
      gap: dist(13, 14) / Math.max(0.02, dist(61, 291)),
      smile: avg('mouthSmileLeft', 'mouthSmileRight') - 0.82 * avg('mouthFrownLeft', 'mouthFrownRight'),
      pucker: Math.max(v.mouthPucker, 0.88 * v.mouthFunnel),
      stretch: avg('mouthStretchLeft', 'mouthStretchRight'),
      browL: 0.58 * v.browInnerUp + 0.75 * v.browOuterUpLeft - v.browDownLeft,
      browR: 0.58 * v.browInnerUp + 0.75 * v.browOuterUpRight - v.browDownRight,
      lipX: v.mouthRight - v.mouthLeft,
    };
    return Object.values(s).every(Number.isFinite) ? s : null;
  }
  class Neutral {
    constructor() {
      this.start();
    }
    start() {
      this.samples = [];
      this.center = null;
      this.note = '平视镜头，睁眼放松，轻轻合嘴';
    }
    feed(p) {
      if (this.center) return true;
      if (
        !p ||
        Math.max(p.left, p.right) > 0.54 ||
        Math.abs(p.left - p.right) > 0.26 ||
        p.jaw > 0.23 ||
        p.gap > 0.13 ||
        Math.abs(p.x) > 23 ||
        Math.abs(p.z) > 20 ||
        Math.abs(p.y) > 28
      ) {
        this.samples = [];
        this.note = !p ? '请面向镜头' : '正视镜头，双眼睁开，嘴巴合上';
        return false;
      }
      const b = this.samples[0];
      if (b && ['x', 'y', 'z'].some((k) => Math.abs(b[k] - p[k]) > 4.5)) this.samples = [];
      this.samples.push(p);
      this.note = '保持自然  ' + this.samples.length + ' / 12';
      if (this.samples.length >= 12) {
        const a = this.samples;
        this.center = Object.fromEntries(Object.keys(p).map((k) => [k, median(a.map((e) => e[k]))]));
        this.samples = [];
        return true;
      }
      return false;
    }
  }
  const dead = (x, d) => Math.sign(x) * Math.max(0, Math.abs(x) - d);
  function map(p, b, { mirror = true, turn = 1, open = 1 } = {}) {
    const s = mirror ? -1 : 1;
    const d = (k) => p[k] - b[k];
    const eyelid = (k) => 1 - ease((p[k] - b[k]) / Math.max(0.23, 1 - b[k]), 0.045, 0.74);
    const smile = cut(dead(d('smile'), 0.025) * 1.7);
    const jaw = one(Math.max((d('jaw') - 0.029) * 2.35, (d('gap') - 0.023) * 2.75) * open);
    const round = one((d('pucker') - 0.035) * 1.58);
    const width = cut(d('stretch') * 1.8 + smile * 0.38 - round * 0.63);
    const x = s * dead(d('x'), 0.35),
      y = dead(d('y'), 0.4),
      z = -s * dead(d('z'), 0.25);
    return {
      ParamAngleX: cut(x * turn * 1.33, -30, 30),
      ParamAngleY: cut(y * turn * 1.43, -26, 26),
      ParamAngleZ: cut(z * turn * 1.06, -26, 26),
      ParamEyeLOpen: eyelid(mirror ? 'right' : 'left'),
      ParamEyeROpen: eyelid(mirror ? 'left' : 'right'),
      ParamEyeLSmile: one(smile) * 0.63,
      ParamEyeRSmile: one(smile) * 0.63,
      ParamEyeBallX: cut(s * dead(d('irisX'), 0.018) * 5.5),
      ParamEyeBallY: cut(dead(d('irisY'), 0.035) * 1.6),
      ParamBrowLY: cut(d(mirror ? 'browR' : 'browL') * 1.54),
      ParamBrowRY: cut(d(mirror ? 'browL' : 'browR') * 1.54),
      ParamMouthOpenY: jaw,
      ParamMouthForm: smile,
      ParamMouthWidth: width,
      ParamMouthX: cut(-s * d('lipX') * 1.8),
      ParamMouthPucker: round,
      ParamCheek: one(smile) * 0.33,
      ParamVoiceA: jaw * (1 - round),
      ParamVoiceI: one(width) * (1 - jaw) * 0.85,
      ParamVoiceU: round * (1 - jaw),
      ParamVoiceE: one(width) * jaw,
      ParamVoiceO: round * jaw,
      ParamTongue: jaw * 0.18,
    };
  }
  const idle = {
    ParamAngleX: 0,
    ParamAngleY: 0,
    ParamAngleZ: 0,
    ParamEyeLOpen: 1,
    ParamEyeROpen: 1,
    ParamEyeBallX: 0,
    ParamEyeBallY: 0,
    ParamMouthForm: 0,
    ParamMouthOpenY: 0,
    ParamBrowLY: 0,
    ParamBrowRY: 0,
  };
  class Dynamics {
    constructor() {
      this.axes = { ...idle };
      this.body = [0, 0, 0];
      this.hair = 0;
      this.tail = 0;
      this.lag = 0;
      this.loose = 0;
    }
    step(target, dt, soft = 1, air = 1, breath = 1, t = 0) {
      dt = cut(dt, 0.001, 0.096);
      const a = this.axes;
      for (const k of Object.keys(target)) if (!(k in a)) a[k] = idle[k] ?? 0;
      for (const k of Object.keys(a)) {
        const v = target[k] ?? idle[k] ?? 0;
        const tau = /Eye[RL]Open/.test(k)
          ? v < a[k]
            ? 0.018
            : 0.032
          : /Voice|Mouth|Tongue/.test(k)
            ? 0.031
            : /EyeBall/.test(k)
              ? 0.045
              : 0.068;
        const next = follow(a[k], v, dt, tau * soft);
        a[k] = Math.abs(next - v) < 0.0012 ? v : next;
      }
      const X = a.ParamAngleX,
        Y = a.ParamAngleY,
        Z = a.ParamAngleZ;
      const want = [X * 0.24, Y * 0.21, Z * 0.25 - X * 0.043];
      this.body = this.body.map((v, k) => follow(v, want[k], dt, 0.185 * soft));
      const tilt = (0.48 * X - Z) / 34;
      this.lag = follow(this.lag, tilt, dt, 0.13);
      this.hair = follow(this.hair, this.lag, dt, 0.103);
      this.tail = follow(this.tail, this.hair, dt, 0.167);
      this.loose = follow(this.loose, this.tail, dt, 0.245);
      const quiet = Math.sin((t * Math.PI) / 2.31),
        small = Math.sin(t * 1.92);
      const wave = (value) => cut(air * value);
      const side = wave((this.hair - tilt) * 1.14 - Z * 0.012 + small * 0.057);
      const tip = wave((this.tail - tilt) * 1.35 - Z * 0.014 + Math.sin(t * 1.92 - 0.75) * 0.076);
      const end = wave((this.loose - tilt) * 1.29 - Z * 0.015 + Math.sin(t * 1.92 - 1.51) * 0.088);
      const pulse = one(0.46 + breath * (quiet * 0.36 + Math.sin(2.83 * t - 0.4) * 0.045));
      return {
        ...a,
        ParamBodyAngleX: this.body[0],
        ParamBodyAngleY: this.body[1],
        ParamBodyAngleZ: this.body[2],
        ParamBreath: pulse,
        ParamShoulder: cut((pulse - 0.43) * 0.27),
        ParamWeightShift: this.body[0] * 0.058,
        ParamHairFront: wave((this.lag - tilt) * 0.84 - Z * 0.006),
        ParamHairSide: side,
        ParamHairSideTip: tip,
        ParamHairLooseL: tip * 0.93,
        ParamHairLooseR: tip * 0.91,
        ParamHairBack: side * 0.88,
        ParamHairBackTip: end,
        ParamVeil: end * 0.65,
        ParamPinSwing: tip * 0.72,
        ParamPendant: tip * 0.51,
        ParamRibbon: side * 0.63,
        ParamRibbonTip: tip * 0.77,
        ParamButterfly: side * 0.49,
        ParamWing: wave(quiet * 0.12 + side * 0.22),
        ParamCollar: side * 0.28,
        ParamChiffon: tip * 0.66,
        ParamHem: end * 0.55,
        ParamTassel: end * 0.68,
        ParamSleeve: side * 0.32,
      };
    }
  }
  function pointer(x, y) {
    return {
      ...idle,
      ParamEyeBallX: x * 0.79,
      ParamEyeBallY: y * 0.73,
      ParamAngleX: x * 24,
      ParamAngleY: y * 18,
      ParamAngleZ: x * 3.9,
      ParamMouthForm: 0.22,
    };
  }
  function constrain(values, parameters) {
    for (const a of parameters)
      if (a.id in values) {
        let v = values[a.id];
        values[a.id] = Number.isFinite(v) ? cut(v, a.keys[0], a.keys.at(-1)) : a.initial;
      }
    return values;
  }
  Object.assign(out, { LumiFace: { read, Neutral, map, idle, Dynamics, pointer, constrain, ease, cut } });
})(globalThis);
