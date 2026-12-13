/* Sound stays inside the page. This estimates energy and colour, not words or phonemes. */
'use strict';
(() => {
  const fps = 60;
  const ease = (x, a, b) => {
    let v = clamp((x - a) / (b - a));
    return v * v * (3 - 2 * v);
  };
  const bump = (v, c, w) => Math.exp(-(((v - c) / w) ** 2));
  const blend = (a, b, t) => a + (b - a) * t;
  const voiceNames = [
    'MouthOpenY',
    'MouthForm',
    'MouthPucker',
    'VoiceA',
    'VoiceI',
    'VoiceU',
    'VoiceE',
    'VoiceO',
  ];
  function analyse(buffer) {
    if (!Number.isFinite(buffer.duration) || buffer.duration < 0.08 || buffer.duration > 300.01)
      throw Error('请选择时长不超过 5 分钟的单段人声。');
    const data = Array.from({ length: Math.min(2, buffer.numberOfChannels) }, (_, ch) =>
      buffer.getChannelData(ch),
    );
    const n = Math.ceil(buffer.duration * fps) + 1;
    const rate = buffer.sampleRate;
    // Cascaded low-pass filters give smooth, coarse estimates of formant
    // energy. Use the first two channels, never write the decoded audio.
    const stride = Math.max(1, Math.floor(rate / 12000)),
      sr = rate / stride;
    const cf = [125, 480, 1080, 2600, 4600].map((f) => 1 - Math.exp((-2 * Math.PI * f) / sr));
    const frames = new Float32Array(5 * n);
    const energy = new Float32Array(n);
    let a = 0,
      b = 0,
      c = 0,
      d = 0,
      e = 0;
    for (let i = 0; i < buffer.length; i += stride) {
      let v = 0;
      for (let j = i; j < Math.min(buffer.length, i + stride); j++) {
        v += data.length > 1 ? data[0][j] * 0.55 + data[1][j] * 0.45 : data[0][j];
      }
      v /= stride;
      a += (v - a) * cf[0];
      b += (v - b) * cf[1];
      c += (v - c) * cf[2];
      d += (v - d) * cf[3];
      e += (v - e) * cf[4];
      const k = Math.floor((i * fps) / rate);
      frames[k * 5] += (b - a) ** 2;
      frames[k * 5 + 1] += (c - b) ** 2;
      frames[k * 5 + 2] += (d - c) ** 2;
      frames[k * 5 + 3] += (e - d) ** 2 + (v - e) ** 2;
      frames[k * 5 + 4] += (v - a) ** 2;
    }
    for (let i = 0; i < n; i++) energy[i] = Math.sqrt((frames[i * 5 + 4] * fps) / sr);
    const ordered = energy.slice().sort();
    const peak = Math.max(0.0006, ordered[Math.floor(0.942 * (n - 1))], 0.37 * ordered[n - 1]);
    const floor = Math.max(
      0.0004,
      Math.min(peak * 0.154, ordered[Math.floor(0.126 * (n - 1))] * 1.61 + peak * 0.048),
    );
    const rows = [];
    let jaw = 0,
      dark = 0,
      thin = 0,
      loud = 0;
    const near = (i, index) =>
      (frames[Math.max(0, i - 1) * 5 + index] +
        frames[i * 5 + index] * 2 +
        frames[Math.min(n - 1, i + 1) * 5 + index]) *
      0.25;
    for (let i = 0; i < n; i++) {
      const raw = Math.sqrt((near(i, 4) * fps) / sr);
      const u = clamp((raw - floor) / (peak - floor));
      const pool = near(i, 0) + near(i, 1) + near(i, 2) + 0.0000001;
      const low = near(i, 0) / pool,
        middle = near(i, 1) / pool,
        bright = near(i, 2) / pool;
      const noise = near(i, 3) / (pool + near(i, 3));
      const sound = Math.pow(u, 0.63) * (1 - 0.67 * ease(noise, 0.28, 0.69));
      const delta = clamp((energy[Math.min(n - 1, i + 1)] - floor) / (peak - floor));
      const target = (0.9 * sound + 0.1 * delta) * (0.78 + 0.21 * ease(middle, 0.14, 0.44));
      jaw = blend(jaw, target, target > jaw ? 0.57 : 0.39);
      dark = blend(dark, ease(low, 0.41, 0.78) * (1 - ease(bright, 0.24, 0.5)), 0.255);
      thin = blend(thin, ease(bright, 0.078, 0.34), 0.27);
      loud = blend(loud, sound, 0.12);
      const open = clamp(jaw * 0.94) * ease(jaw, 0.008, 0.07);
      const round = clamp(dark * 0.95 + 0.35 * (1 - thin)) * Math.sqrt(open);
      const wide = thin * Math.sqrt(open);
      rows.push([
        open,
        0.18 + 0.18 * wide - 0.32 * round,
        0.49 * round,
        open * (1 - thin * 0.53),
        wide * (1 - open),
        round * (1 - open),
        wide * open,
        round * open,
        loud,
      ]);
    }
    return { duration: buffer.duration, rows, energy, peak };
  }
  function sample(track, t) {
    const u = clamp(t * fps, 0, track.rows.length - 1);
    const k = Math.floor(u),
      v = track.rows[k],
      w = track.rows[Math.min(k + 1, track.rows.length - 1)];
    return v.map((x, i) => blend(x, w[i], u - k));
  }
  // The same gestures feed the player and the exported motion. Use time
  // rather than rendered frame count for fast and slow graphics devices.
  function perform(scene, track, t, amount = 1, gesture = true, script = true) {
    const set = scene.motions,
      loop = set.Idle;
    const a = pose(loop, t % loop.Meta.Duration);
    const v = sample(track, t);
    const end = ease(track.duration - t, 0, 0.071);
    const load = v[8] * end;
    for (let i = 0; i < voiceNames.length; i++) {
      const name = voiceNames[i];
      a['Param' + name] = v[i] * (name === 'MouthOpenY' ? amount : 1) * end;
    }
    a.ParamMouthOpenY = clamp(a.ParamMouthOpenY);
    a.ParamMouthWidth = (v[4] * 0.263 - v[7] * 0.182 + v[6] * 0.156) * end;
    a.ParamTongue = clamp(v[4] * 0.62 - v[5] * 0.22, -1, 1) * end;
    if (!gesture) return a;
    const pulse = bump(t, 1.33, 0.53) + 0.56 * bump(t, 6.88, 0.92);
    a.ParamMouthForm = clamp(a.ParamMouthForm + 0.29 * pulse, -1, 1);
    a.ParamAngleY += load * 2.3 + 1.27 * Math.sin(3.24 * t + 0.24) * load;
    a.ParamAngleZ += 1.85 * load * Math.cos(1.75 * t);
    a.ParamBrowRY = (a.ParamBrowRY || 0) + 0.18 * load + 0.16 * pulse;
    a.ParamBrowLY = (a.ParamBrowLY || 0) + 0.17 * load + 0.19 * pulse;
    a.ParamShoulder = (a.ParamShoulder || 0) + load * 0.135;
    const wave = set.Wave || set.Wrist;
    if (wave && t < wave.Meta.Duration + 0.09) {
      const m = Math.max(0, t - 0.09);
      for (const c of wave.Curves) {
        if (/^Param(Arm[LR]|Hand[LR]|Wrist|Digit|Fan|Relax)/.test(c.Id)) {
          a[c.Id] = blend(
            a[c.Id] || 0,
            atTime(c, m),
            ease(m, 0, 0.42) * ease(wave.Meta.Duration - m, 0, 0.4),
          );
        }
      }
      a.ParamAngleZ += 2.8 * bump(t, 1.63, 0.64);
    }
    if (script) {
      const lean = bump(t, 4.58, 0.89);
      a.ParamAngleX -= lean * 4.6;
      a.ParamAngleZ += lean * 6.3;
      a.ParamEyeBallX = blend(a.ParamEyeBallX, -0.035, lean);
      a.ParamEyeBallY += 0.081 * lean;
      a.ParamBodyAngleY -= 1.58 * lean;
      a.ParamCheek = 0.27 * lean + 0.023;
      const accent = bump(t, 8.97, 0.224);
      a.ParamEyeROpen *= clamp(1.22 - 1.52 * accent);
      a.ParamEyeRSmile = accent;
      a.ParamMouthForm += 0.22 * accent;
      a.ParamAngleZ -= 3.28 * bump(t, 9, 0.39);
      a.ParamEarR = (a.ParamEarR || 0) + accent * 0.51;
      a.ParamEarL = (a.ParamEarL || 0) - accent * 0.22;
      a.ParamTailTip = (a.ParamTailTip || 0) + 0.22 * lean;
    }
    return a;
  }
  function motion(scene, track, amount, gesture, script) {
    const axes = scene.parameters.filter((p) =>
      [...voiceNames, 'MouthWidth', 'Tongue'].includes(p.id.slice(5)),
    );
    const duration = Math.max(0.001, Math.round(track.duration * 1000000) / 1000000);
    const n = Math.max(1, Math.ceil(duration * fps));
    const curves = axes.map((p) => ({ Target: 'Parameter', Id: p.id, Segments: [] }));
    const snap = (x) => Math.round(x * 1e6) / 1e6;
    let count = 0;
    for (let i = 0; i <= n; i++) {
      const t = i === n ? duration : snap(i / fps);
      if (i !== n && t >= duration) continue;
      const values = perform(scene, track, t, amount, gesture, script);
      for (const [j, p] of axes.entries()) {
        const a = curves[j].Segments;
        if (i) {
          a.push(0);
          count++;
        }
        a.push(t, snap(clamp(i === n ? p.initial : (values[p.id] ?? p.initial), p.keys[0], p.keys.at(-1))));
      }
    }
    return {
      Version: 3,
      Meta: {
        Duration: duration,
        Fps: fps,
        Loop: false,
        AreBeziersRestricted: true,
        CurveCount: curves.length,
        TotalSegmentCount: count,
        TotalPointCount: count + curves.length,
        UserDataCount: 0,
        TotalUserDataSize: 0,
        FadeInTime: 0.035,
        FadeOutTime: 0.065,
      },
      Curves: curves,
      UserData: [],
    };
  }
  globalThis.VoiceStage = { analyse, perform, motion, sample, ease };
})();
