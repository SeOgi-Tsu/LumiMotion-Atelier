/* Interpolator for our own rig keyforms. Does not read .moc3 or require an SDK. */
(function (lib) {
  'use strict';
  function unpack(x, t = Float32Array) {
    const s = atob(x),
      b = new Uint8Array(s.length);
    for (let j = 0; j < b.length; j++) b[j] = s.charCodeAt(j);
    return new t(b.buffer);
  }
  const limit = (x, a, b) => Math.max(a, Math.min(b, x));
  class LumiStage {
    constructor(scene) {
      this.scene = scene;
      this.index = {};
      this.params = scene.parameters;
      for (const v of this.params) this.index[v.id] = v;
      for (const e of [...scene.warps, ...scene.meshes]) {
        e.frames = e.frames.map((b) => unpack(b));
        e.xy = new Float32Array(e.frames[0].length);
        if (e.uv) {
          e.uv = unpack(e.uv);
          e.tri = unpack(e.tri, Uint16Array);
        }
        e.axes = e.ax.map((id) => this.index[id]);
      }
      this.parts = scene.meshes;
      this.warps = scene.warps;
      this.eval({});
    }
    eval(parameters) {
      for (const a of this.params) {
        let v = parameters[a.id] ?? a.initial,
          ks = a.keys;
        let i = 0;
        for (; i < ks.length - 2 && v > ks[i + 1]; i++) {}
        const t = limit((v - ks[i]) / (ks[i + 1] - ks[i]), 0, 1);
        a.low = t === 1 ? i + 1 : i;
        a.ratio = t === 1 ? 0 : t;
      }
      for (const q of this.warps) this.apply(q);
      for (const q of this.parts) this.apply(q);
      return this.parts;
    }
    apply(q) {
      let idx = 0,
        stride = 1,
        mask = [],
        weights = [];
      for (const p of q.axes) {
        idx += stride * p.low;
        if (p.ratio > 0) {
          mask.push(stride);
          weights.push(p.ratio);
        }
        stride *= p.keys.length;
      }
      const out = q.xy;
      if (!mask.length) {
        out.set(q.frames[idx]);
        q.op = q.alpha?.[idx] ?? 1;
      } else {
        const N = 1 << mask.length;
        let op = 0;
        out.fill(0);
        for (let k = 0; k < N; k++) {
          let i = idx,
            f = 1;
          for (let j = 0; j < mask.length; j++) {
            if ((k >> j) & 1) {
              i += mask[j];
              f *= weights[j];
            } else f *= 1 - weights[j];
          }
          const src = q.frames[i];
          op += (q.alpha?.[i] ?? 1) * f;
          for (let n = 0; n < out.length; n++) out[n] += f * src[n];
        }
        q.op = op;
      }
      if (q.pa < 0) {
        const { width: w, height: h } = this.scene,
          scale = 0.5 * Math.max(w, h);
        for (let i = 0; i < out.length; i += 2) {
          out[i] = out[i] * scale + w * 0.5;
          out[i + 1] = out[i + 1] * scale + h * 0.5;
        }
        return;
      }
      const pa = this.warps[q.pa],
        f = pa.xy,
        nx = pa.nx,
        ny = pa.ny,
        row = (nx + 1) * 2;
      for (let i = 0; i < out.length; i += 2) {
        const u = out[i] * nx,
          v = out[i + 1] * ny;
        const l = limit(u | 0, 0, nx - 1),
          t = limit(v | 0, 0, ny - 1);
        const a = l * 2 + t * row,
          b = a + row,
          fx = u - l,
          fy = v - t;
        const bb = Math.max(0, fx + fy - 1),
          aa = 1 - fx - fy + bb,
          ab = fx - bb,
          ba = fy - bb;
        out[i] = aa * f[a] + ab * f[a + 2] + ba * f[b] + bb * f[b + 2];
        out[i + 1] = aa * f[a + 1] + ab * f[a + 3] + ba * f[b + 1] + bb * f[b + 3];
      }
    }
  }
  lib.LumiStage = LumiStage;
})(globalThis);
