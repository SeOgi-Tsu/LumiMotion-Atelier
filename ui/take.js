/* A motion file can be edited without keeping the source video or landmarks. */
'use strict';
((api) => {
  const fps = 30;
  class MotionTape {
    constructor(scene) {
      const accepted =
        /^Param(Angle|BodyAngle|Eye|Mouth|Voice|Brow|Cheek|Breath|Shoulder|WeightShift|Iris|Tongue|Arm|Hand|Wrist|Digit|Fan|Relax|BodyBow|BodySlide)/;
      this.axes = scene.parameters.filter((p) => accepted.test(p.id));
      this.samples = [];
    }
    add(t, values) {
      const last = this.samples.at(-1);
      if (t > 61 || t < 0 || !Number.isFinite(t) || (last && last.t >= t)) return;
      const point = {
        t,
        row: this.axes.map((p) =>
          Number.isFinite(values[p.id])
            ? Math.min(p.keys.at(-1), Math.max(p.keys[0], values[p.id]))
            : p.initial,
        ),
      };
      if (last && t - last.t < 1 / 100 && this.samples.length > 1)
        this.samples[this.samples.length - 1] = point;
      else this.samples.push(point);
    }
    build(length) {
      if (!this.samples.length || !Number.isFinite(length) || length <= 0) throw Error('未采到有效动作。');
      const snap = (x) => Math.round(x * 1e5) / 1e5;
      const duration = snap(Math.max(0.001, Math.min(length, 61)));
      const curves = this.axes.map((p) => ({ Target: 'Parameter', Id: p.id, Segments: [] }));
      const n = Math.ceil(duration * fps);
      let j = 0,
        points = 0;
      for (let i = 0; i <= n; i++) {
        const t = i === n ? duration : snap(i / fps);
        if (t >= duration && i < n) continue;
        while (j + 1 < this.samples.length && this.samples[j + 1].t < t) j++;
        const a = this.samples[j],
          b = this.samples[j + 1] ?? a;
        const r = a === b ? 0 : Math.max(0, Math.min(1, (t - a.t) / (b.t - a.t)));
        for (let k = 0; k < curves.length; k++) {
          const dest = curves[k].Segments;
          if (points) dest.push(0);
          dest.push(t, snap(a.row[k] + (b.row[k] - a.row[k]) * r));
        }
        points++;
      }
      return {
        Version: 3,
        Meta: {
          Duration: duration,
          Fps: fps,
          Loop: false,
          AreBeziersRestricted: true,
          CurveCount: curves.length,
          TotalSegmentCount: (points - 1) * curves.length,
          TotalPointCount: points * curves.length,
          UserDataCount: 0,
          UserDataSize: 0,
          FadeInTime: 0.12,
          FadeOutTime: 0.2,
        },
        Curves: curves,
        UserData: [],
      };
    }
  }
  // Resample the actual performance, including its spring response. Monotone
  // cubic segments preserve closures and do not introduce extra mouth opens.
  class Replay {
    constructor(scene, width, height, overlay, opening) {
      this.axes = scene.parameters;
      this.frames = [];
      this.width = width;
      this.height = height;
      this.overlay = overlay;
      this.opening = opening;
    }
    add(t, values, view, theme) {
      const prev = this.frames.at(-1);
      if (!Number.isFinite(t) || t < 0 || t > 61 || (prev && t <= prev.t)) return;
      const row = Float32Array.from(this.axes, (p) =>
        Number.isFinite(values[p.id]) ? values[p.id] : p.initial,
      );
      const f = { t, row, view: { ...view }, theme };
      if (prev && t - prev.t < 0.006 && this.frames.length > 1) this.frames[this.frames.length - 1] = f;
      else this.frames.push(f);
    }
    at(t) {
      const rows = this.frames;
      if (!rows.length) throw Error('未记录到有效画面。');
      let l = 0,
        r = rows.length - 1;
      while (l < r) {
        const j = (l + r + 1) >> 1;
        if (rows[j].t <= t) l = j;
        else r = j - 1;
      }
      const a = rows[l],
        b = rows[l + 1] || a,
        prev = rows[l - 1],
        next = rows[l + 2];
      const dt = b.t - a.t,
        u = dt > 0 ? Math.max(0, Math.min(1, (t - a.t) / dt)) : 0;
      const values = {},
        view = {};
      const tangent = (m, n) => (m * n > 0 ? (2 * m * n) / (m + n) : 0);
      for (let k = 0; k < this.axes.length; k++) {
        const x = a.row[k],
          y = b.row[k],
          p = this.axes[k];
        if (!dt || x === y || /^ParamHand[LR]$/.test(p.id)) {
          values[p.id] = u < 0.5 ? x : y;
          continue;
        }
        const sec = (y - x) / dt;
        const v0 = prev ? tangent((x - prev.row[k]) / (a.t - prev.t), sec) : sec;
        const v1 = next ? tangent(sec, (next.row[k] - y) / (next.t - b.t)) : sec;
        const z = x + (y - x) * u * u * (3 - 2 * u) + dt * u * (1 - u) * (v0 * (1 - u) - v1 * u);
        values[p.id] = Math.min(Math.max(x, y), Math.max(Math.min(x, y), z));
      }
      for (const k of ['x', 'y', 'scale']) view[k] = a.view[k] + (b.view[k] - a.view[k]) * u;
      return { values, view, theme: a.theme };
    }
  }
  const steps = [
    [0, '看镜头，放松'],
    [1.55, '向左、向右，再回正'],
    [4.25, '慢眨一下，再抬眉'],
    [6.08, '说一句「晚上好，我是…」'],
    [9.04, '安静一拍，轻轻合嘴'],
    [10.32, '歪头，笑一下'],
  ];
  function guide(time) {
    let label = '';
    for (const [at, text] of steps) if (time >= at) label = text;
    return time >= 0 && time < 12 ? label : '';
  }
  function format() {
    if (typeof MediaRecorder === 'undefined' || !globalThis.HTMLCanvasElement?.prototype.captureStream)
      return '';
    return (
      ['video/webm;codecs=vp8,opus', 'video/webm', 'video/mp4'].find((s) =>
        MediaRecorder.isTypeSupported(s),
      ) || ''
    );
  }
  Object.assign(api, { LumiTake: { MotionTape, Replay, guide, format } });
})(globalThis);
