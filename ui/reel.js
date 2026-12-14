/* Arrange motions of the current rig. Expressions are optional overrides.
   Bake at a fixed time step so the motion file and its preview agree. */
'use strict';
((api) => {
  const fps = 60;
  const own = (obj, k) => Object.prototype.hasOwnProperty.call(obj, k);
  const smooth = (x) => {
    const u = Math.max(0, Math.min(x, 1));
    return u * u * u * (10 - 15 * u + 6 * u * u);
  };
  const snap = (v) => Math.round(v * 100000) / 100000;
  function defaults(scene) {
    const list = ['Turn', 'Wink', 'Nod', 'Speak'].filter((k) => scene.motions[k]);
    if (!list.length) list.push(...Object.keys(scene.motions).slice(0, 2));
    return list.map((clip) => ({ clip, face: '', speed: 1 }));
  }
  function plan(scene, rows) {
    if (!Array.isArray(rows) || rows.length < 1 || rows.length > 8) throw Error('请选择 1 到 8 段动作。');
    let n = 0,
      last = 0;
    const cuts = [];
    for (const row of rows) {
      if (
        !row ||
        !own(scene.motions, row.clip) ||
        !row.clip ||
        (row.face && !own(scene.expressions || {}, row.face)) ||
        ![0.8, 1, 1.25].includes(row.speed)
      )
        throw Error('请使用这个模型已有的动作、表情和速度。');
      const clip = scene.motions[row.clip];
      const count = Math.round((clip.Meta.Duration * fps) / row.speed);
      if (!Number.isFinite(count) || count < 2) throw Error('动作时长无效。');
      const overlap = Math.min(13, Math.floor(0.2 * Math.min(last, count)));
      const start = n - overlap;
      n = start + count;
      if (n > 60 * fps) throw Error('组合最多 60 秒，请缩短动作或移除一段。');
      cuts.push({
        key: row.clip,
        start,
        end: n,
        overlap,
        count,
        clip,
        expression: row.face ? scene.expressions[row.face] : null,
      });
      last = count;
    }
    return { cuts, n, duration: snap(n / fps) };
  }
  function compile(scene, rows) {
    const { cuts, n, duration } = plan(scene, rows);
    const ids = new Set(
      cuts.flatMap((c) => [...c.clip.Curves, ...(c.expression?.Parameters || [])].map((a) => a.Id)),
    );
    const axes = scene.parameters.filter((p) => ids.has(p.id));
    if (!axes.length) throw Error('当前动作没有可播放的参数。');
    const curves = axes.map((p) => ({ Target: 'Parameter', Id: p.id, Segments: [] }));
    const motions = cuts.map((c) => {
      const tracks = new Map(c.clip.Curves.map((a) => [a.Id, a]));
      const expr = new Map((c.expression?.Parameters || []).map((a) => [a.Id, a.Value]));
      return { ...c, tracks, expr };
    });
    function key(c, p, f) {
      if (c.expr.has(p.id)) return c.expr.get(p.id);
      const track = c.tracks.get(p.id);
      if (!track) return p.initial;
      return atTime(track, c.clip.Meta.Duration * Math.min(1, Math.max(0, (f - c.start) / c.count)));
    }
    let index = 0;
    for (let f = 0; f <= n; f++) {
      if (index + 1 < motions.length && f >= motions[index + 1].start) index++;
      const b = motions[index],
        a = motions[index - 1];
      const blend = b.overlap ? smooth((f - b.start) / b.overlap) : 1;
      const fade = smooth(Math.min(f, n - f) / Math.min(10, Math.max(1, n * 0.22)));
      for (let k = 0; k < axes.length; k++) {
        const p = axes[k],
          q = key(b, p, f);
        const l = blend < 1 ? key(a, p, f) : q;
        let v = l + (q - l) * blend;
        v = p.initial + (v - p.initial) * fade;
        if (/^ParamHand[LR]$/.test(p.id)) {
          const goal = fade < 0.5 ? p.initial : blend < 0.5 ? l : q;
          v = p.keys.reduce((a, b) => (Math.abs(b - goal) < Math.abs(a - goal) ? b : a));
        }
        if (!Number.isFinite(v)) throw Error('动作中出现无效参数，已停止组合。');
        const out = curves[k].Segments;
        if (f) out.push(0);
        out.push(snap(f / fps), snap(Math.max(p.keys[0], Math.min(p.keys.at(-1), v))));
      }
    }
    const meta = {
      Duration: duration,
      Fps: fps,
      Loop: false,
      AreBeziersRestricted: true,
      CurveCount: curves.length,
      TotalSegmentCount: n * curves.length,
      TotalPointCount: (n + 1) * curves.length,
      UserDataCount: 0,
      UserDataSize: 0,
      FadeInTime: 0.15,
      FadeOutTime: 0.2,
    };
    return {
      motion: { Version: 3, Meta: meta, Curves: curves, UserData: [] },
      marks: cuts.map((c) => ({ key: c.key, time: (c.start + c.overlap * 0.5) / fps })),
    };
  }
  function active(marks, time) {
    let current = 0;
    for (let i = 1; i < marks.length; i++) if (time >= marks[i].time) current = i;
    return current;
  }
  Object.assign(api, { Reel: { compile, plan, defaults, active } });
})(globalThis);
