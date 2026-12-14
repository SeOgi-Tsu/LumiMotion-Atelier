/* One camera, actual registered meshes. The eyes, lids, lips and their
   stencils stay together on the face, including during the split. */
'use strict';
(() => {
  const blend = (a, b, t) => a + (b - a) * t;
  function ease(t, a, b) {
    const z = clamp((t - a) / (b - a));
    return z * z * z * (10 + z * (-15 + 6 * z));
  }
  const glow = (t, center, width) => Math.exp(-(((t - center) / width) ** 2));
  function stage(ctx, w, h, t = 0) {
    const bg = ctx.createRadialGradient(w * 0.44, h * 0.65, 0, w * 0.44, h * 0.65, w * 0.674);
    bg.addColorStop(0, '#344779');
    bg.addColorStop(0.56, '#1d2650');
    bg.addColorStop(1, '#090f23');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);
    ctx.save();
    ctx.translate(w * 0.5, h * 0.5);
    ctx.scale(w / 1920, h / 1080);
    for (let j = 0; j < 3; j++) {
      ctx.beginPath();
      ctx.ellipse(0, 0, 811 + j * 31, 349 + j * 59, -0.28 + j * 0.38 - 0.039 * t, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(161,187,249,.24)';
      ctx.lineWidth = 0.86;
      ctx.stroke();
    }
    // Repeatable positions allow the seek bar and file export to match.
    let seed = 131;
    const random = () => (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
    for (let i = 0; i < 362; i++) {
      let x = 1932 * (random() - 0.5),
        y = 1120 * (random() - 0.5);
      const phase = random() * Math.PI * 2;
      const size = 0.84 + random() * 1.03;
      x += Math.sin(phase + t * 0.417) * 10;
      y += 7 * Math.cos(t * 0.521 + phase);
      const a = 0.248 + 0.547 * (0.5 + 0.5 * Math.sin(phase + t * 1.69));
      ctx.fillStyle = 'rgba(202,218,255,' + a + ')';
      ctx.fillRect(x, y, size, size);
      if (i % 17 === 0) {
        const pulse = (0.5 + 0.5 * Math.sin(0.84 * t + phase)) ** 6;
        const r = size * (1.67 + pulse * 4.87);
        ctx.fillStyle = 'rgba(248,229,210,' + a * 0.89 + ')';
        ctx.beginPath();
        ctx.moveTo(x - r, y);
        ctx.quadraticCurveTo(x, y, x, y - 1.52 * r);
        ctx.quadraticCurveTo(x, y, x + r, y);
        ctx.quadraticCurveTo(x, y, x, y + 1.52 * r);
        ctx.quadraticCurveTo(x, y, x - r, y);
        ctx.fill();
      }
    }
    ctx.restore();
  }
  function scatter(p, m) {
    const k = p.id.replace(/^_/, '');
    const side = p.side === 'R' || /_R(?:_|$)/.test(k) ? -1 : 1;
    const role = p.role;
    if (role === 'back' || k === 'back_hair') return [-0.568, 0.044, -0.086, 27, -6.4, 0.786, 0.142];
    if (k.startsWith('hair_loose_'))
      return [0.548 * side, -0.002, -0.091, -21 * side, -7 * side, 0.874, 0.043];
    if (role === 'veil' || k.startsWith('cape_'))
      return [
        side < 0 ? -0.238 : 0.412,
        0.033,
        -0.064,
        -29 * side,
        -8 * side,
        side < 0 ? 0.658 : 0.808,
        0.067,
      ];
    if (k.startsWith('jacket_'))
      return [side < 0 ? -0.244 : 0.35, -0.13, 0.023, -22 * side, 5 * side, 0.97, 0.16];
    if (role === 'charm' || k.startsWith('pendant_')) {
      if (p.bounds[1] < m.shoulder + 0.091 * m.distance) return [-0.289, 0.251, 0.228, 14, -8, 1.78, 0.097];
      return [0.386, 0.393, 0.229, 18, -2, 2.07, 0.023];
    }
    if (role === 'bow' || k === 'bow_loops') return [0.37, 0.024, 0.157, -17, -2, 1.18, 0.089];
    if (role === 'ribbon' || k.startsWith('bow_tail'))
      return [0.368 + 0.031 * side, 0.116, 0.163, -18, 5 - 4 * side, 1.025, 0.04];
    if (role === 'lock' || k.startsWith('hair_side_'))
      return [0.174 * side, 0.065, 0.04, -18 * side, -7 * side, 1.067, 0.123];
    if (k.endsWith('ring')) return [0.246, 0.006, 0.213, -19, -6, 1.69, 0.092];
    if (role === 'pin' || role === 'hairpin')
      return side < 0
        ? [-0.214, 0.008, 0.196, 17, -11, 2.02, 0.023]
        : [0.477, 0.018, 0.256, -23, 10, 1.61, 0];
    if (role === 'ear') return [0.195 * side, 0.044, 0.064, -8 * side, 5 * side, 1.097, 0.12];
    if (role === 'tail') return [0.208 * side, 0.019, -0.029, -9 * side, 6 * side, 0.89, 0.157];
    // Local drafts have a continuous base. Keep the scene intact for them.
    return [0, 0.033, 0.006, 8, 0, 1, 0.207];
  }
  function compose(scene, w, h, t) {
    const m = scene.landmarks;
    const d = m.distance,
      top = m.head_top,
      center = scene.width * 0.5;
    const join = ease(t, 3.84, 5.33),
      corner = ease(t, 6.48, 7.94);
    const fan = ease(t, 1.3, 2.81) * (1 - ease(t, 3.32, 4.56));
    const full = Math.min(
      (h / (scene.height - top)) * (0.961 + 0.019 * ease(t, 0, 1.5) - 0.058 * fan),
      (w * (h > w ? 0.94 - 0.225 * fan : 0.74)) / scene.width,
    );
    const close = Math.min(h / (d * 4.87), w / (d * 4.7), (0.935 * h) / (m.jaw - top));
    const landing = Math.min((h * 0.314) / (5.18 * d), (w * 0.209) / scene.width);
    const scale = blend(blend(full, close * (1 + 0.034 * ease(t, 5, 6.84)), join), landing, corner);
    const x =
      w * blend(0.5 + 0.0097 * Math.sin((t - 4.64) * 2.71) * join, 0.871, corner) +
      w * 0.029 * Math.sin(corner * Math.PI);
    const y = Math.max(
      h - scene.height * scale - 1,
      blend(
        blend(h - scene.height * full + 1, h * 0.071 - top * close, join),
        h * 0.693 - top * landing,
        corner,
      ) -
        0.115 * h * Math.sin(corner * Math.PI),
    );
    const shift = x - center * scale;
    const offsets = scene.layers.map((p) => scatter(p, m));
    // A smaller horizontal stage is required for very wide half portraits.
    const unit = Math.min(scene.height - top, (w * 0.584) / full);
    // Portrait shots use the headroom above the figure as another row.
    // The hero, seams and facial masks stay assembled throughout.
    function portraitSlot(layer) {
      const key = layer.id.replace(/^_/, '');
      const sign = layer.side === 'R' || /_R(?:_|$)/.test(key) ? -1 : 1;
      const role = layer.role;
      if (role === 'back' || key === 'back_hair') return [0.197, 0.187, 0.306, 0.3];
      if (key.startsWith('hair_loose_')) return [0.865, 0.43, 0.16, 0.279];
      if (key.startsWith('jacket_')) return [0.5 + sign * 0.37, 0.56, 0.176, 0.176];
      if (role === 'veil' || key.startsWith('cape_')) return [0.5 + sign * 0.365, 0.69, 0.19, 0.282];
      if (role === 'charm' || key.startsWith('pendant_'))
        return layer.bounds[1] < m.shoulder + 0.091 * d
          ? [0.35, 0.335, 0.07, 0.089]
          : [0.658, 0.335, 0.101, 0.095];
      if (role === 'bow' || key === 'bow_loops') return [0.52, 0.115, 0.245, 0.108];
      if (role === 'ribbon' || key.startsWith('bow_tail')) return [0.52 + sign * 0.041, 0.197, 0.106, 0.136];
      if (role === 'lock' || key.startsWith('hair_side_')) return [0.5 + sign * 0.31, 0.416, 0.16, 0.155];
      if (key.endsWith('ring')) return [0.656, 0.21, 0.146, 0.12];
      if (role === 'pin' || role === 'hairpin')
        return sign < 0 ? [0.418, 0.24, 0.135, 0.09] : [0.834, 0.171, 0.215, 0.203];
      if (role === 'ear') return [0.5 + sign * 0.2, 0.32, 0.13, 0.121];
      if (role === 'tail') return [0.851, 0.811, 0.18, 0.243];
      return null;
    }
    function project(parts) {
      if ((!fan && t < 1.23) || t > 4.65) return;
      const line = 0.482 * scene.height,
        tilt = 0.055 * Math.sin((t - 2.75) * 1.2) * fan;
      for (let i = 0; i < parts.length; i++) {
        const p = parts[i],
          [dx, dy, depth, yaw, roll, gain, delay] = offsets[i];
        const a =
          ease(t, 1.27 + delay, 2.72 + delay) * (1 - ease(t, 3.31 + delay * 0.91, 4.4 + delay * 0.76));
        if (a < 0.00001) continue;
        const [left, up, wide, tall] = scene.layers[i].bounds;
        const cx = dx ? left + wide * 0.5 : center,
          cy = dx ? up + tall * 0.5 : line;
        const drift = t - 2.92,
          view = 1.51 * unit,
          Z = depth * unit * a;
        const zoom =
          1 + (Math.min(gain, dx ? Math.min((1.17 * unit) / wide, (1.37 * unit) / tall) : 1) - 1) * a;
        let targetX = dx * (1 + 0.034 * glow(t, 2.76 + delay, 0.29)) + depth * 0.167 * drift,
          targetY = dy + 0.013 * Math.sin(3 * delay + drift * 1.86 + depth * 11);
        const tx = (cx - center + targetX * unit * a) * (1 - Z / view);
        const ty = (cy - line + targetY * unit * a) * (1 - Z / view);
        const angle = ((yaw + drift * 8.4) * a * Math.PI) / 180,
          spin = ((roll + 1.48 * drift) * a * Math.PI) / 180;
        const ca = Math.cos(angle),
          sa = Math.sin(angle),
          cr = Math.cos(spin),
          sr = Math.sin(spin);
        for (let j = 0; j < p.xy.length; j += 2) {
          const vx = (p.xy[j] - cx) * zoom,
            vy = (p.xy[j + 1] - cy) * zoom;
          const dist = view / Math.max(view * 0.41, view - Z - vx * sa + vy * tilt);
          p.xy[j] = center + (tx + vx * ca * cr - vy * sr) * dist;
          p.xy[j + 1] = line + (ty + vx * ca * sr + vy * cr) * dist;
        }
        if (h > w && dx) {
          const slot = portraitSlot(scene.layers[i]);
          if (!slot) continue;
          let l = Infinity,
            r = -Infinity,
            u = Infinity,
            b = -Infinity;
          for (let j = 0; j < p.xy.length; j += 2) {
            l = Math.min(l, p.xy[j]);
            r = Math.max(r, p.xy[j]);
            u = Math.min(u, p.xy[j + 1]);
            b = Math.max(b, p.xy[j + 1]);
          }
          const mx = (l + r) / 2,
            my = (u + b) / 2,
            fit = Math.min(
              1.67,
              (slot[2] * w) / (scale * Math.max(1, r - l)),
              (slot[3] * h) / (scale * Math.max(1, b - u)),
            );
          const vx = (slot[0] * w - shift) / scale,
            vy = ((slot[1] + 0.006 * Math.sin(3 * delay + 2 * drift)) * h - y) / scale;
          for (let j = 0; j < p.xy.length; j += 2) {
            p.xy[j] = blend(p.xy[j], vx + (p.xy[j] - mx) * fit, a);
            p.xy[j + 1] = blend(p.xy[j + 1], vy + (p.xy[j + 1] - my) * fit, a);
          }
        }
      }
    }
    const cue = scene.opening;
    const values = cue
      ? pose(cue, Math.min(8, t))
      : {
          ParamEyeROpen: 1 - fan,
          ParamEyeLOpen: 1 - fan,
          ParamAngleX: 15 * (ease(t, 3.66, 4.731) - 2 * ease(t, 4.73, 5.725) + ease(t, 5.725, 6.896)),
          ParamMouthForm: 0.58 * ease(t, 4.26, 5.168) * (1 - corner),
        };
    return { view: { x: shift, y, scale }, values, project, opacity: ease(t, 0.77, 1.24) };
  }
  function score(context) {
    const rate = context.sampleRate,
      buffer = context.createBuffer(1, rate * 8, rate);
    const pcm = buffer.getChannelData(0);
    function note(t, hz, level, fall) {
      const start = Math.round(rate * t),
        length = Math.min(pcm.length - start, Math.round(rate * fall * 6.5));
      const w = 2 * Math.PI * hz;
      for (let i = 0; i < length; i++) {
        const u = i / rate;
        const onset = (1 - Math.exp(-u * 187)) * Math.exp(-u / fall);
        pcm[start + i] +=
          level *
          onset *
          (Math.sin(w * u) +
            0.226 * Math.sin(w * 2.01 * u) * Math.exp(-u * 1.89) +
            0.124 * Math.sin(w * 3.997 * u) * Math.exp(-u * 3.5)) *
          Math.min(1, (length - i) / (rate * 0.11));
      }
    }
    for (const a of [
      [0.14, 293.665, 0.111, 0.98],
      [0.312, 440, 0.084, 0.91],
      [0.537, 659.25, 0.091, 0.891],
      [1.301, 880, 0.078, 0.653],
      [1.638, 1174.66, 0.06, 0.69],
      [1.926, 1318.51, 0.038, 0.67],
      [2.458, 659.25, 0.074, 0.77],
      [2.945, 739.99, 0.058, 0.678],
      [3.433, 587.33, 0.065, 0.83],
      [3.717, 440, 0.054, 0.84],
      [4.182, 220, 0.11, 1.12],
      [4.313, 329.628, 0.106, 1.01],
      [4.44, 493.88, 0.123, 0.921],
      [4.532, 987.77, 0.077, 0.781],
      [5.896, 1318.51, 0.073, 0.64],
      [6.056, 1479.98, 0.046, 0.59],
      [6.717, 739.99, 0.072, 0.51],
      [6.983, 659.25, 0.077, 0.47],
      [7.332, 440, 0.093, 0.445],
      [7.544, 880, 0.064, 0.302],
    ])
      note(...a);
    return buffer;
  }
  globalThis.AtelierOpening = { compose, stage, score };
})();
