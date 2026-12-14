'use strict';
const $ = (id) => document.getElementById(id);
const all = (s, r = document) => [...r.querySelectorAll(s)];
const escapeText = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[x],
  );
const icons = {
  avExpand: 'M8 4H4v4m12-4h4v4M4 16v4h4m12-4v4h-4',
  avSnapshot: 'M3 7h4l2-3h6l2 3h4v13H3ZM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  down: 'M6 9l6 6 6-6',
  up: 'M6 15l6-6 6 6',
  fold: 'M7 9l5-5 5 5M7 15l5 5 5-5',
  checkcircle: 'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9M8 12l3 3 5-6',
  circle: 'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9',
  help: 'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9M9.3 9a2.7 2.7 0 1 1 4.5 2c-1.3 1.1-1.8 1.3-1.8 2.5M12 16.7v.1',
  upload: 'M12 15V3m-5 5 5-5 5 5M4 14v6h16v-6',
  box: 'M4 10v10h16V10M12 15V3m-5 5 5-5 5 5',
  downfile: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6',
  cursor: 'M4 3l16 7-7 2-3 8L4 3Zm9 10 6 7',
  mesh: 'M4 5l9-2 8 7-4 10-12-2-1-13Zm0 0 8 8 1-10m-8 15 7-5 9-3m-9 3 5 7',
  target: 'M18.5 12a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0ZM12 2v5m0 10v5M2 12h5m10 0h5M12 12h.15',
  hand: 'M8 12V5.5a1.5 1.5 0 0 1 3 0V11 3.5a1.5 1.5 0 0 1 3 0V11 5a1.5 1.5 0 0 1 3 0v7-4a1.5 1.5 0 0 1 3 0v7a6 6 0 0 1-6 6h-2c-2.4 0-3.7-1.2-5-3l-4-5.7c-1.1-1.5.6-3.1 2.1-2L8 13',
  compare: 'M4 5h6v14H4zM14 5h6v14h-6zM12 3v18',
  grid: 'M4 4h16v16H4zM12 4v16M4 12h16',
  focus: 'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',
  plus: 'M5 12h14M12 5v14',
  minus: 'M5 12h14',
  fit: 'M8 3v5H3m18 0h-5V3M3 16h5v5m8 0v-5h5M9 12h6',
  next: 'M6 5l10 7-10 7zM19 5v14',
  prev: 'M18 5 8 12l10 7zM5 5v14',
  play: 'M6 3.8 20 12 6 20.2Z',
  pause: 'M6.5 5h3v14h-3ZM14.5 5h3v14h-3Z',
  wave: 'M3 12h2l3-7 4 14 3-12 3 5h3',
  loop: 'M18 3l3 3-3 3M3 11v-1a4 4 0 0 1 4-4h14M6 21l-3-3 3-3m15-2v1a4 4 0 0 1-4 4H3',
  x: 'M5 5l14 14M19 5 5 19',
  stack: 'M2 8l10-5 10 5-10 5L2 8Zm1 4.5 9 4.5 9-4.5M3 17l9 4.5 9-4.5',
  folder: 'M3 6a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1ZM3 10h18',
  eye: 'M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  hidden: 'M3 3l18 18M3 12s2-4 4-4m4-2c5 0 8 2 11 6l-3 4m-4 2c-6 1-10-2-13-6M9 10a3 3 0 0 0 5 5',
  reset: 'M4 10a8 8 0 1 1 2 8M4 4v6h6',
  redo: 'M20 10A8 8 0 1 0 18 18m2-14v6h-6',
  check: 'M5 12l5 5 9-11',
  alert: 'M12 4 2 20h20L12 4Zm0 6v4m0 3v.1',
  mic: 'M8 6a4 4 0 0 1 8 0v6a4 4 0 0 1-8 0V6Zm-3 5v1a7 7 0 0 0 14 0v-1m-7 8v3',
  camera: 'M4 6h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Zm11 4 6-3v10l-6-3',
  doc: 'M5 3h9l5 5v13H5zM14 3v5h5M8 12h8m-8 4h6',
  image: 'M3 4h18v16H3zM3 17l5-5 4 4 4-5 5 6M9 8h.3',
  back: 'M20 12H4m0 0 6 6m-6-6 6-6',
  clock: 'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9M12 7v5l3 2',
  off: 'M7 5a9 9 0 1 0 10 0M12 2v10',
};
function ic(key) {
  const solid = key === 'play' || key === 'pause';
  return (
    '<svg viewBox="0 0 24 24" aria-hidden="true" fill="' +
    (solid ? 'currentColor' : 'none') +
    '" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round"><path d="' +
    icons[key] +
    '"/></svg>'
  );
}
all('i[data-icon]').forEach((el) => {
  el.innerHTML = ic(el.dataset.icon);
});
const session = document.querySelector('meta[name=session]').content;
const clipNames = {
  Reel: '动作组合',
  Idle: '自然呼吸',
  Breeze: '微风',
  Nod: '点头',
  Turn: '回眸',
  Wink: '眨眼',
  Speak: '说话',
  Wave: '挥手',
  Wrist: '转腕',
  Look: '侧看',
  Breathe: '深呼吸',
  Glance: '回望',
  Show: '摊手介绍',
  Point: '指向',
  Heart: '手放心口',
  Bow: '鞠躬',
  One: '手势一',
  Two: '手势二',
  Three: '手势三',
  Like: '点赞',
};
const faces = {
  '': '自然',
  Smile: '微笑',
  Blush: '害羞',
  Curious: '好奇',
  Pout: '嘟嘴',
  Focus: '专注',
  Surprise: '惊讶',
  Winking: '单眨',
  Smirk: '俏皮',
  Warm: '温柔',
  Wow: '惊喜',
  Think: '若有所思',
  Shy: '脸红',
  Sleep: '困倦',
};
const markNames = { left: '画面左眼', right: '画面右眼', mouth: '嘴心', jaw: '下巴' };
const engines = {
  rh: 'RunningHub',
  workbench: 'RH 本机工作台',
  zzai: 'ZZAI',
  gemini: 'Google Gemini 官方 API',
  flow: 'Google Flow · 导回图层',
  local: '本地草稿',
  example: '运行示例',
  authored: '专属绑定',
};
const states = { ready: '待制作', done: '已完成', paused: '已暂停', uncertain: '待核对', failed: '需处理' };
const terminal = (j) => !j || !!states[j.status];
const sample = () => job?.id === 'example';
const edited = () => !!job?.generation;
const localRecovery = () => job?.status !== 'done' && ['rebuild', 'salvage'].includes(job?.operation);
const direct = (e) => ['rh', 'zzai', 'gemini'].includes(e);
const sid = (id) => '/api/job/' + id;
const base = (j) => sid(j.id) + '/v' + j.generation;

let state,
  job,
  scene,
  painter,
  token = 0,
  activeTab = 'act',
  mode = 'half',
  tool = 'live',
  original = false,
  clip = 'Idle',
  face = '',
  pinned = {},
  playing = false,
  loop = true,
  speed = 1,
  elapsed = 0,
  previous = 0,
  hold = null,
  selection = null,
  closed = new Set(),
  zoom = 1,
  offset = [0, 0],
  dirty = true,
  lastTick = 0,
  activePoint = null,
  manual = {},
  tune = {},
  engine,
  tier,
  resolution,
  lastValues = {},
  positions = [],
  sliders = [],
  pads = [],
  mobile = matchMedia('(max-width:730px)'),
  cycle,
  tid,
  noticeTid,
  isSending = false,
  sourceObject = '',
  lastError = false;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
let draftTitle = '',
  thumbCache = new Map();
let recipe = [],
  assembled = null;
const current = () => (clip === 'Reel' ? assembled?.motion : scene?.motions[clip]);
const duration = () => current()?.Meta.Duration || 1;
const layerText = (f) =>
  f.name
    .replaceAll('画面', '')
    .replace('与高光', '')
    .replace('与睫线', '')
    .replace(' · 补全内层', '')
    .replace(' · 素面与补绘', '');
const btn = (id, label, icon = '', kind = 'sub', extra = '') =>
  '<button type="button" class="' +
  kind +
  '" id="' +
  id +
  '" ' +
  extra +
  '>' +
  (icon ? ic(icon) : '') +
  label +
  '</button>';
const heading = (name, action = '') =>
  '<div class="row"><h3>' + name + '</h3><div class="space"></div>' + action + '</div>';
const option = (id, options, v, aria) =>
  '<label class="select"><select id="' +
  id +
  '" aria-label="' +
  aria +
  '">' +
  Object.entries(options)
    .map(
      ([k, name]) =>
        '<option value="' + k + '" ' + (k === v ? 'selected' : '') + '>' + escapeText(name) + '</option>',
    )
    .join('') +
  '</select>' +
  ic('down') +
  '</label>';
const percent = (v) => Math.round(v * 100) + '%';
const on = (id, fn, event = 'click') => {
  if ($(id)) $(id).addEventListener(event, fn);
};
const show = (id, val) => {
  $(id).hidden = !val;
};
const render = () => {
  dirty = true;
};
function toast(message, delay = 3900) {
  if ($('sheet').open && $('sheet-note')) {
    $('sheet-note').textContent = message;
    return;
  }
  clearTimeout(tid);
  $('toast').textContent = message;
  show('toast', true);
  tid = setTimeout(() => show('toast', false), delay);
}
function tip(message = '', delay = 0) {
  clearTimeout(noticeTid);
  $('notice').textContent = message;
  show('notice', !!message);
  if (delay) noticeTid = setTimeout(() => tip(), delay);
}
function working(s = '') {
  show('loading', !!s);
  $('loadText').textContent = s;
}
async function request(path, body, type = 'json', extra = {}) {
  let headers = { 'X-Lumi-Session': session, ...extra };
  const args = { method: body === undefined ? 'GET' : 'POST', cache: 'no-store', headers };
  if (body instanceof Blob) args.body = body;
  else if (body !== undefined) {
    args.body = JSON.stringify(body);
    headers['Content-Type'] = 'application/json';
  }
  let response;
  try {
    response = await fetch(path, args);
  } catch {
    throw Error('本机工作室连接中断，请检查启动窗口后刷新。');
  }
  if (!response.ok) {
    const e = await response.json().catch(() => ({}));
    throw Error(e.error || '请求失败 ' + response.status);
  }
  return response[type]();
}
const blob = (path) => request(path, undefined, 'blob');
async function texture(url) {
  const img = new Image(),
    ref = URL.createObjectURL(await blob(url));
  try {
    img.src = ref;
    await img.decode();
    return img;
  } finally {
    URL.revokeObjectURL(ref);
  }
}
async function previewImage(el, path) {
  try {
    const r = URL.createObjectURL(await blob(path));
    if (!el.isConnected) {
      URL.revokeObjectURL(r);
      return;
    }
    el.src = r;
    await el.decode().catch(() => {});
    URL.revokeObjectURL(r);
  } catch {
    el.hidden = true;
  }
}
function fmt(t) {
  const frames = Math.round(t * 60);
  return String(Math.floor(frames / 60)).padStart(2, '0') + ':' + String(frames % 60).padStart(2, '0');
}
function toggle(id, value) {
  $(id).classList.toggle('on', value);
  $(id).setAttribute('aria-pressed', String(value));
}
function chooseMobile(v) {
  document.body.dataset.mobile = v;
  all('[data-mobile]').forEach((b) => b.classList.toggle('on', b.dataset.mobile === v));
  resize();
}

/* Viewport and playback. */
function resize() {
  if ($('audition').open) return;
  const box = $('stage').getBoundingClientRect();
  const ratio = Math.min(2, devicePixelRatio || 1, 2500 / Math.max(1, box.width, box.height));
  for (const cv of [$('draw'), $('guide')]) {
    const w = Math.max(1, Math.round(box.width * ratio)),
      h = Math.max(1, Math.round(box.height * ratio));
    if (cv.width !== w || cv.height !== h) {
      cv.width = w;
      cv.height = h;
    }
  }
  drawCurve();
  render();
}
function view() {
  const w = $('stage').clientWidth,
    h = $('stage').clientHeight;
  if (!job || !w || !h) return { scale: 1, x: 0, y: 0, ratio: 1 };
  const v = fit(scene || job, w, h, mode);
  return {
    scale: v.scale * zoom,
    x: (v.x - w / 2) * zoom + w / 2 + offset[0],
    y: (v.y - h / 2) * zoom + h / 2 + offset[1],
    ratio: $('draw').width / w,
  };
}
function moveZoom(z, x = $('stage').clientWidth / 2, y = $('stage').clientHeight / 2) {
  const v = view(),
    last = zoom;
  zoom = clamp(z, 0.26, 6);
  const n = view(),
    r = zoom / last;
  offset[0] += x - (x - v.x) * r - n.x;
  offset[1] += y - (y - v.y) * r - n.y;
  render();
}
function setFit(f) {
  mode = f;
  zoom = 1;
  offset = [0, 0];
  all('[data-fit]').forEach((b) => {
    b.classList.toggle('on', b.dataset.fit === mode);
  });
  render();
}
function markPoints() {
  const m = job.landmarks || {},
    w = job.width,
    h = job.height;
  return Object.keys(markNames).map((k) => {
    const pt =
      manual[k] ||
      (k === 'jaw'
        ? [m.center || w * 0.5, m.jaw || h * 0.33]
        : [
            m[k]?.x || w * { left: 0.428, right: 0.572, mouth: 0.5 }[k],
            m[k]?.y || h * (k === 'mouth' ? 0.275 : 0.204),
          ]);
    return { k, x: pt[0], y: pt[1] };
  });
}
function guides(v) {
  const el = $('guide'),
    ctx = el.getContext('2d');
  ctx.resetTransform();
  ctx.clearRect(0, 0, el.width, el.height);
  if (tool === 'mesh' && painter && !original) {
    ctx.setTransform(v.scale * v.ratio, 0, 0, v.scale * v.ratio, v.x * v.ratio, v.y * v.ratio);
    for (const m of painter.rig.parts) {
      if (painter.hidden.has(m.id) || (selection && selection !== m.id) || (m.op < 0.02 && !selection))
        continue;
      const tri = m.tri,
        xy = m.xy;
      ctx.beginPath();
      for (let i = 0; i < tri.length; i += 3) {
        const a = tri[i] * 2,
          b = tri[i + 1] * 2,
          c = tri[i + 2] * 2;
        ctx.moveTo(xy[a], xy[a + 1]);
        ctx.lineTo(xy[b], xy[b + 1]);
        ctx.lineTo(xy[c], xy[c + 1]);
        ctx.closePath();
      }
      ctx.lineJoin = 'round';
      ctx.strokeStyle = selection ? '#fb647ddd' : '#dc3d6280';
      ctx.lineWidth = (selection ? 1 : 0.55) / v.scale;
      ctx.stroke();
      if (selection) {
        ctx.fillStyle = '#fff';
        for (let i = 0; i < xy.length; i += 2) {
          const r = 1.8 / v.scale;
          ctx.fillRect(xy[i] - r, xy[i + 1] - r, 2 * r, 2 * r);
        }
      }
    }
  }
  positions = [];
  if (tool !== 'marks' || !job) return;
  ctx.setTransform(v.ratio, 0, 0, v.ratio, 0, 0);
  ctx.font = '12px Microsoft YaHei UI, sans-serif';
  ctx.textBaseline = 'middle';
  for (const p of markPoints()) {
    const x = p.x * v.scale + v.x,
      y = p.y * v.scale + v.y,
      c = p.k === activePoint ? '#9c1838' : '#ca304e';
    positions.push({ ...p, x, y });
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, 2 * Math.PI);
    ctx.strokeStyle = 'white';
    ctx.lineWidth = 4;
    ctx.stroke();
    ctx.strokeStyle = c;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = c;
    ctx.fillRect(x - 1, y - 1, 2, 2);
    const name = markNames[p.k],
      w = ctx.measureText(name).width + 12;
    const left = p.k === 'left' ? x - w - 11 : x + 11;
    ctx.fillStyle = '#2b222fdc';
    ctx.beginPath();
    ctx.roundRect(left, y - 10, w, 21, 4);
    ctx.fill();
    ctx.fillStyle = '#fff';
    ctx.fillText(name, left + 6, y + 1);
  }
}
function showOriginal(val) {
  original = val && !!scene;
  toggle('compare', original);
  show('source', !scene || original || tool === 'marks');
  show('draw', scene && !original && tool !== 'marks');
  render();
}
function selectTool(t) {
  if (t === 'mesh' && !scene) return;
  if (t === 'marks' && job?.authored) {
    toast('专属工程的五官已绑定。到制作页可调直播手感。');
    return;
  }
  tool = t;
  activePoint = null;
  $('stage').dataset.tool = t;
  all('[data-tool]').forEach((b) => b.classList.toggle('on', b.dataset.tool === tool));
  if (t === 'mesh')
    tip(selection ? '显示选择部件的网格，按 Esc 查看全部' : '点击左侧部件，可单独查看网格', 2500);
  else if (t === 'marks' && job) {
    tip(
      sample()
        ? '示例定位只读。导入自己的立绘后可以拖动标记。'
        : terminal(job)
          ? '拖动标记到瞳孔中心、嘴心和下巴尖'
          : '任务执行中，定位只读。',
      4200,
    );
    if (!sample() && terminal(job) && activeTab !== 'adjust') switchTab('adjust');
    setFit('face');
  } else tip();
  showOriginal(false);
  render();
}
function play(enabled) {
  if (enabled && !loop && elapsed >= duration()) elapsed = 0;
  playing = enabled && !!painter;
  $('play').innerHTML = ic(playing ? 'pause' : 'play');
  $('play').setAttribute('aria-label', playing ? '暂停' : '播放');
  previous = 0;
  render();
}
let crossfade = null;
function soften(ms) {
  if (!scene || reduced || !Object.keys(lastValues).length) return;
  crossfade = { from: { ...lastValues }, start: performance.now(), ms };
  render();
}
function previewPose(now) {
  const to = tunePreview(pose(current(), elapsed, scene.expressions[face], pinned));
  if (!crossfade) return to;
  const u = clamp((now - crossfade.start) / crossfade.ms),
    f = u * u * (3 - 2 * u);
  if (u >= 1) {
    crossfade = null;
    return to;
  }
  for (const p of scene.parameters) {
    const id = p.id;
    if (id in pinned) continue;
    const a = crossfade.from[id] ?? p.initial,
      b = to[id] ?? p.initial;
    to[id] = a + (b - a) * f;
  }
  return to;
}
function changeClip(name) {
  soften(240);
  clip = name;
  elapsed = 0;
  $('clip').value = clip;
  if (
    (name === 'Reel'
      ? recipe.some((r) =>
          ['Wrist', 'Wave', 'Like', 'Point', 'Show', 'One', 'Two', 'Three', 'Heart'].includes(r.clip),
        )
      : current().Curves.some((c) => /^Param(Arm|Wrist|Hand)/.test(c.Id))) &&
    mode !== 'all' &&
    name !== 'Idle' &&
    name !== 'Breeze'
  )
    setFit('all');
  $('duration').textContent = fmt(duration());
  $('graph').setAttribute('aria-valuemax', duration());
  drawCurve();
  render();
}
function flip(step) {
  const names = Object.keys(scene.motions);
  if (assembled) names.push('Reel');
  changeClip(names[(names.indexOf(clip) + step + names.length) % names.length]);
  play(true);
}
function drawCurve() {
  const c = $('curve'),
    w = c.clientWidth,
    h = c.clientHeight;
  if (!w || !h || !scene) return;
  const k = Math.min(devicePixelRatio || 1, 2);
  c.width = w * k;
  c.height = h * k;
  const ctx = c.getContext('2d');
  ctx.scale(k, k);
  const seconds = duration(),
    b = h - 17,
    top = 5;
  const names = {
    Reel: 'AngleX',
    Idle: 'Breath',
    Breeze: 'Wind',
    Nod: 'AngleY',
    Turn: 'AngleX',
    Wink: 'EyeROpen',
    Speak: 'MouthOpenY',
    Wave: 'WristR',
    Wrist: 'WristR',
  };
  const curve = current().Curves.find((s) => s.Id === 'Param' + names[clip]) || current().Curves[0];
  const label = scene.parameters.find((x) => x.id === curve.Id)?.name;
  $('graph').title = label + ' · 拖动定位 · 秒 / 帧（60 fps）';
  const values = curve.Segments.filter((_, i) => i % 3 === 1);
  const lo = Math.min(...values),
    hi = Math.max(...values);
  const graph = (time) =>
    b - 1 - (b - top - 2) * (0.08 + (0.84 * (atTime(curve, time) - lo)) / (hi - lo || 1));
  const step = [0.25, 0.5, 1, 2, 4, 8].find((d) => seconds / d < w / 48) || 1;
  ctx.font = '10.5px Segoe UI, sans-serif';
  ctx.textBaseline = 'bottom';
  ctx.fillStyle = '#8a8691';
  ctx.lineWidth = 1;
  ctx.strokeStyle = '#eae8ed';
  for (let i = 0; (i * step) / 5 <= seconds + 0.001; i++) {
    const t = (i * step) / 5,
      x = (t / seconds) * w;
    const major = i % 5 === 0;
    ctx.beginPath();
    ctx.moveTo(Math.round(x) + 0.5, b);
    ctx.lineTo(Math.round(x) + 0.5, major ? top : b - 3);
    ctx.stroke();
    if (!major) continue;
    ctx.textAlign = i === 0 ? 'left' : x > w - 20 ? 'right' : 'center';
    ctx.fillText(+t.toFixed(2) + 's', x, h);
  }
  ctx.beginPath();
  ctx.moveTo(0, b + 0.5);
  ctx.lineTo(w, b + 0.5);
  ctx.stroke();
  ctx.beginPath();
  for (let x = 0; x <= w; x += 1) ctx.lineTo(x, graph((x / w) * seconds));
  ctx.strokeStyle = '#d5536b';
  ctx.lineWidth = 1.45;
  ctx.stroke();
  ctx.lineTo(w, b);
  ctx.lineTo(0, b);
  ctx.closePath();
  const gradient = ctx.createLinearGradient(0, top, 0, b);
  gradient.addColorStop(0, '#ed8fa141');
  gradient.addColorStop(1, '#ed8fa10e');
  ctx.fillStyle = gradient;
  ctx.fill();
}
function frame(now) {
  requestAnimationFrame(frame);
  if ($('audition').open || !job || !$('stage').clientWidth) return;
  if (playing) {
    if (previous)
      elapsed +=
        Math.min(0.16, (now - previous) / 1000) *
        speed *
        (current()?.Meta.Loop && !sample() ? tuneRatio('pace') : 1);
    previous = now;
    if (elapsed >= duration()) {
      if (loop) elapsed %= duration();
      else {
        elapsed = duration();
        play(false);
      }
    }
  }
  if (!dirty && !playing && !crossfade) return;
  dirty = false;
  const v = view();
  const pv = percent(v.scale);
  if ($('percent').textContent !== pv) $('percent').textContent = pv;
  if (!$('source').hidden) {
    const img = $('source');
    img.style.width = job.width * v.scale + 'px';
    img.style.height = job.height * v.scale + 'px';
    img.style.transform = 'translate(' + v.x + 'px,' + v.y + 'px)';
  }
  if (scene) {
    lastValues = previewPose(now);
    if (!$('draw').hidden)
      painter.draw(lastValues, { scale: v.scale * v.ratio, x: v.x * v.ratio, y: v.y * v.ratio });
    $('needle').style.left = (elapsed / duration()) * 100 + '%';
    if (now - lastTick > 50 || !playing) {
      lastTick = now;
      $('elapsed').textContent = fmt(elapsed);
      $('graph').setAttribute('aria-valuenow', elapsed.toFixed(3));
      syncSliders();
      showReelStatus();
    }
  }
  guides(v);
}
function eventPt(e, el = $('stage')) {
  const r = el.getBoundingClientRect();
  return [e.clientX - r.left, e.clientY - r.top];
}
function scrub(e) {
  crossfade = null;
  elapsed = clamp(eventPt(e, $('graph'))[0] / $('graph').clientWidth) * duration();
  render();
}
function setPoint(pt, x, y) {
  if (!pt || sample() || !terminal(job)) return;
  const v = view();
  manual[pt] = [
    Math.round(clamp((x - v.x) / v.scale, 0, job.width - 1)),
    Math.round(clamp((y - v.y) / v.scale, 0, job.height - 1)),
  ];
  if ($('markInfo')) $('markInfo').textContent = '已微调 ' + Object.keys(manual).length + ' 个位置';
  render();
}
on(
  'stage',
  (e) => {
    if (e.target.closest('button,.float,#splash,#loading') || !job || e.button > 1) return;
    const [x, y] = eventPt(e);
    if (tool === 'marks' && e.button === 0 && !sample() && terminal(job)) {
      const nearest = positions.find((p) => Math.hypot(p.x - x, p.y - y) < 18);
      if (nearest || activePoint) {
        hold = { action: 'mark', pt: nearest?.k || activePoint };
        activePoint = hold.pt;
        setPoint(activePoint, x, y);
      }
    }
    if (!hold) {
      hold = { action: 'pan', x, y, was: [...offset] };
      $('stage').classList.add('moving');
    }
    $('stage').setPointerCapture(e.pointerId);
  },
  'pointerdown',
);
on(
  'stage',
  (e) => {
    if (!hold) return;
    const [x, y] = eventPt(e);
    if (hold.action === 'mark') setPoint(hold.pt, x, y);
    else if (hold.action === 'pan') {
      offset = [hold.was[0] + x - hold.x, hold.was[1] + y - hold.y];
      render();
    }
  },
  'pointermove',
);
function release() {
  if (hold?.action === 'scrub') play(hold.was);
  if (hold?.action === 'mark') activePoint = null;
  hold = null;
  $('stage').classList.remove('moving');
}
addEventListener('pointerup', release);
addEventListener('pointercancel', release);
$('stage').addEventListener(
  'wheel',
  (e) => {
    e.preventDefault();
    if (job) moveZoom(zoom * Math.exp(-0.001 * e.deltaY), ...eventPt(e));
  },
  { passive: false },
);
on(
  'graph',
  (e) => {
    if (!scene) return;
    $('graph').setPointerCapture(e.pointerId);
    hold = { action: 'scrub', was: playing };
    play(false);
    scrub(e);
  },
  'pointerdown',
);
on(
  'graph',
  (e) => {
    if (hold?.action === 'scrub') scrub(e);
  },
  'pointermove',
);
on(
  'graph',
  (e) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
    e.preventDefault();
    play(false);
    elapsed = clamp(elapsed + (e.key === 'ArrowLeft' ? -1 : 1) / 60, 0, duration());
    render();
  },
  'keydown',
);

/* Actual pieces, texture miniatures and local selection. */
const groups = [
  [
    '头发与配饰',
    [
      'ear',
      'pin',
      'fringe',
      'lock',
      'back',
      'back_hair',
      'front_hair',
      'hair_crown',
      'hairpin',
      'side_hair_l',
      'side_hair_r',
      'shade',
    ],
  ],
  [
    '眼睛与眉毛',
    [
      'eye',
      'iris',
      'lash',
      'lower',
      'shine',
      'happy',
      'lid',
      'brow',
      'eyebrows',
      'eye_closed',
      'eye_highlight_inner_l',
      'eye_highlight_inner_r',
      'eye_iris_l',
      'eye_iris_r',
      'eye_lash_l',
      'eye_lash_r',
      'eye_sclera_l',
      'eye_sclera_r',
    ],
  ],
  [
    '脸部与口型',
    [
      'face',
      'blush',
      'lip',
      'mouth',
      'nose',
      'teeth',
      'tongue',
      'head_base',
      'ear_l',
      'ear_r',
      'mouth_cavity',
      'mouth_teeth',
      'mouth_tongue',
    ],
  ],
  [
    '身体与衣装',
    [
      'body',
      'sleeve',
      'tail',
      'paper',
      'bow',
      'charm',
      'veil',
      'skirt',
      'ribbon',
      'accessory',
      'skirt_front',
      'neck',
    ],
  ],
  ['手臂与手型', ['arm', 'arm_l', 'arm_r', 'hand', 'finger']],
];
function layerPanel() {
  if (!scene) return;
  const query = $('filter').value.trim().toLowerCase();
  show('find', true);
  show('collapse', true);
  $('leftTitle').textContent = '部件';
  $('count').textContent = scene.meshes.length;
  const list = $('layers'),
    scroll = list.scrollTop;
  list.replaceChildren();
  let total = 0;
  const rest = scene.layers
    .filter((m) => !groups.some(([, roles]) => roles.includes(m.role)))
    .map((m) => m.role);
  for (const [label, roles] of [...groups, ['其他', rest]]) {
    const pieces = scene.layers.filter(
      (m) => roles.includes(m.role) && (m.name + ' ' + m.id + ' ' + label).toLowerCase().includes(query),
    );
    pieces.sort((a, b) => roles.indexOf(a.role) - roles.indexOf(b.role) || a.id.localeCompare(b.id));
    if (!pieces.length) continue;
    total += pieces.length;
    const g = document.createElement('button'),
      fold = closed.has(label) && !query;
    g.className = 'group';
    g.setAttribute('aria-expanded', !fold);
    g.innerHTML =
      ic('down') +
      ic('folder') +
      label +
      '<span class="space"></span><span class="num">' +
      pieces.length +
      '</span>';
    g.onclick = () => {
      if (query) $('filter').value = '';
      if (fold) closed.delete(label);
      else closed.add(label);
      layerPanel();
    };
    list.append(g);
    if (fold) continue;
    for (const p of pieces) {
      const row = document.createElement('div'),
        hidden = painter.hidden.has(p.id);
      row.className = 'layer' + (selection === p.id ? ' chosen' : '') + (hidden ? ' dim' : '');
      const pick = document.createElement('button');
      pick.className = 'pick';
      pick.title =
        p.name +
        ' · ' +
        p.id +
        ' · ' +
        ({
          repaired: '遮挡补绘',
          procedural: '程序绘制',
          original: '来自原画',
          completion: '表情补画',
          retouched: '本机修正',
        }[p.paint] || '部件');
      if (!thumbCache.has(p.id))
        thumbCache.set(p.id, painter.thumb(scene.meshes.findIndex((m) => m.id === p.id)));
      pick.append(thumbCache.get(p.id));
      const text = document.createElement('span');
      text.textContent = (p.paint === 'retouched' ? '✎  ' : '') + layerText(p);
      text.className = 'trunc';
      pick.append(text);
      pick.onclick = () => {
        selection = selection === p.id ? null : p.id;
        if (selection && tool !== 'mesh') selectTool('mesh');
        else if (!selection) selectTool('live');
        layerPanel();
        render();
      };
      const tog = document.createElement('button');
      tog.className = 'square toggle';
      tog.title = (hidden ? '显示' : '隐藏') + p.name;
      tog.setAttribute('aria-label', tog.title);
      tog.innerHTML = ic(hidden ? 'hidden' : 'eye');
      tog.onclick = () => {
        if (hidden) painter.hidden.delete(p.id);
        else painter.hidden.add(p.id);
        if (original || tool === 'marks') selectTool('live');
        layerPanel();
        render();
      };
      row.append(pick, tog);
      list.append(row);
    }
  }
  if (!total) list.innerHTML = '<div class="panelsection note">没有匹配的部件。</div>';
  list.scrollTop = scroll;
  const n = scene.layers.length,
    hidden = painter.hidden.size;
  $('leftFoot').innerHTML =
    (selection && !sample() && !job.authored
      ? btn('partEdit', '修整单层', 'upload', 'layer-edit')
      : ic('stack') + '<span>' + (n - hidden) + ' / ' + n + ' 可见</span>') + btn('reveal', '全部显示');
  on('partEdit', () => editLayer(selection));
  on('reveal', () => {
    painter.hidden.clear();
    selection = null;
    layerPanel();
    render();
  });
}
on('filter', layerPanel, 'input');
on('collapse', () => {
  if (!scene) return;
  closed = closed.size >= groups.length ? new Set() : new Set(groups.map(([l]) => l));
  $('filter').value = '';
  layerPanel();
});
/* Inspectors. The temporary preview overrides are separate from baked rig strength. */
function syncSliders() {
  if (!scene) return;
  for (const { id, input, out, row } of sliders) {
    const v = clamp(lastValues[id] ?? painter.rig.index[id].initial, +input.min, +input.max);
    if (document.activeElement !== input || !row.matches(':active')) input.value = v;
    const s = (Math.abs(v) < 0.005 ? 0 : v).toFixed(2);
    if (out.textContent !== s) out.textContent = s;
    row.classList.toggle('pinned', id in pinned);
    paintTrack(input);
  }
  for (const pad of pads) {
    const [x, y] = pad.ids.map((id) => (lastValues[id] || 0) / painter.rig.index[id].keys.at(-1));
    pad.dot.style.left = clamp(0.5 + x * 0.47) * 100 + '%';
    pad.dot.style.top = clamp(0.5 - y * 0.47) * 100 + '%';
    pad.el.classList.toggle(
      'active',
      pad.ids.some((id) => id in pinned),
    );
    pad.el.setAttribute('aria-valuetext', x.toFixed(2) + ' / ' + y.toFixed(2));
  }
}
function paintTrack(input) {
  const lo = Number(input.min),
    hi = Number(input.max);
  const p = clamp((Number(input.value) - lo) / (hi - lo)) * 100,
    c = clamp(-lo / (hi - lo)) * 100;
  input.style.setProperty('--lo', Math.min(c, p) + '%');
  input.style.setProperty('--hi', Math.max(c, p) + '%');
}
function addPanel(title, action = '') {
  const block = document.createElement('section');
  block.className = 'block';
  if (title) block.innerHTML = heading(title, action);
  $('inspector').append(block);
  return block;
}
function sliderList(block, items, custom = false, wide = false) {
  const list = document.createElement('div');
  list.className = 'sliders';
  for (const part of items) {
    const item = typeof part === 'string' ? { key: part } : part;
    const key = custom ? item.key : 'Param' + item.key,
      p = custom ? null : painter.rig.index[key];
    if (!p && !custom) continue;
    const low = custom ? item.min : p.keys[0],
      high = custom ? item.max : p.keys.at(-1),
      label = item.title || p.name;
    const row = document.createElement('label');
    row.className = 'slider' + (wide ? ' name-wide' : '');
    row.title = label + ' · 双击重置';
    row.innerHTML =
      '<span class="trunc">' +
      escapeText(label) +
      '</span><input aria-label="' +
      escapeText(label) +
      '" type="range" min="' +
      low +
      '" max="' +
      high +
      '" step="0.01"><output></output>';
    const input = row.querySelector('input'),
      out = row.querySelector('output');
    const syncLocal = () => {
      input.value = tune[key];
      out.textContent = percent(tune[key]);
      paintTrack(input);
    };
    if (custom) {
      input.dataset.tune = key;
      syncLocal();
    } else if (/^ParamHand[LR]$/.test(key)) {
      input.step = '1';
      sliders.push({ id: key, input, out, row });
    } else sliders.push({ id: key, input, out, row });
    input.oninput = () => {
      if (custom) {
        tune[key] = Number(input.value);
        syncLocal();
        if (scene) {
          render();
          if (tool === 'marks' || original) selectTool('live');
        }
      } else {
        pinned[key] = Number(input.value);
        if (tool === 'marks' || original) selectTool('live');
        syncSlidersFromOverride();
      }
    };
    row.ondblclick = (e) => {
      e.preventDefault();
      if (custom) {
        tune[key] = 1;
        syncLocal();
        render();
      } else {
        delete pinned[key];
        render();
      }
    };
    list.append(row);
  }
  block.append(list);
}
function syncSlidersFromOverride() {
  lastValues = previewPose(performance.now());
  syncSliders();
  render();
}
function padRow(section) {
  const box = document.createElement('div');
  box.className = 'pads';
  for (const [label, k] of [
    ['头部方向', 'Angle'],
    ['眼球视线', 'EyeBall'],
  ]) {
    const col = document.createElement('div');
    col.innerHTML =
      '<h4>' +
      label +
      '</h4><div tabindex="0" role="group" class="pad" aria-label="' +
      label +
      '，可拖动或用方向键"><div class="pad-dot"></div></div>';
    const el = col.querySelector('.pad'),
      ids = ['X', 'Y'].map((axis) => 'Param' + k + axis),
      dot = el.firstChild;
    const value = (id, x) => {
      pinned[id] = painter.rig.index[id].keys.at(-1) * clamp(x, -1, 1);
    };
    const drag = (e) => {
      const [x, y] = eventPt(e, el);
      value(ids[0], (x / el.clientWidth - 0.5) * 2);
      value(ids[1], (0.5 - y / el.clientHeight) * 2);
      if (original || tool === 'marks') selectTool('live');
      syncSlidersFromOverride();
    };
    el.title = label + ' · 拖动调整，双击松开控制';
    el.onpointerdown = (e) => {
      el.setPointerCapture(e.pointerId);
      drag(e);
    };
    el.onpointermove = (e) => {
      if (el.hasPointerCapture(e.pointerId)) drag(e);
    };
    const reset = () => {
      for (const id of ids) delete pinned[id];
      render();
    };
    el.ondblclick = reset;
    el.onkeydown = (e) => {
      if (e.key === 'Home') return reset();
      const keys = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'],
        a = keys.indexOf(e.key);
      if (a < 0) return;
      e.preventDefault();
      const id = ids[a >> 1],
        old = lastValues[id] || 0;
      value(id, old / painter.rig.index[id].keys.at(-1) + [-0.06, 0.06, 0.06, -0.06][a]);
      syncSlidersFromOverride();
    };
    pads.push({ el, ids, dot });
    box.append(col);
  }
  section.append(box);
}
let expressions = new Map();
function changeExpression(k) {
  soften(180);
  face = k;
  all('[data-face]').forEach((el) => el.classList.toggle('on', el.dataset.face === face));
  if (tool === 'marks' || original) selectTool('live');
  render();
}
function resetPose() {
  pinned = {};
  changeExpression('');
  render();
}
/* A recipe is local to one revision. Never save video, authorization or a
   model texture alongside the clip names. */
function recipeId() {
  return 'lumimotion.reel.' + job.id + '.' + job.generation;
}
function readRecipe() {
  try {
    const rows = JSON.parse(localStorage.getItem(recipeId()));
    Reel.plan(scene, rows);
    return rows;
  } catch {
    return Reel.defaults(scene);
  }
}
function titleOfClip(key) {
  return clipNames[key] || key;
}
function showReelStatus() {
  const n = $('reelNote');
  if (!n || !recipe.length) return;
  const id = clip === 'Reel' && assembled ? Reel.active(assembled.marks, elapsed) : -1;
  const label =
    id < 0
      ? recipe.map((r) => titleOfClip(r.clip)).join('  /  ')
      : id +
        1 +
        ' / ' +
        recipe.length +
        '　' +
        titleOfClip(recipe[id].clip) +
        (recipe[id].face ? ' · ' + (faces[recipe[id].face] || recipe[id].face) : '');
  if (n.textContent !== label) {
    n.textContent = label;
    n.title = label;
  }
}
function playRecipe(rows, save = false) {
  const edition = Reel.compile(scene, rows);
  recipe = rows.map(({ clip, face, speed }) => ({ clip, face, speed }));
  assembled = edition;
  if (save) {
    try {
      localStorage.setItem(recipeId(), JSON.stringify(recipe));
    } catch {
      toast('浏览器不允许记忆编排。建议另存动作文件。');
    }
  }
  if (!$('clip').querySelector('option[value="Reel"]')) $('clip').add(new Option(clipNames.Reel, 'Reel'));
  resetPose();
  selectTool('live');
  if (
    !rows.some((r) =>
      ['Wrist', 'Wave', 'Like', 'Point', 'Show', 'One', 'Two', 'Three', 'Heart'].includes(r.clip),
    )
  )
    setFit('half');
  changeClip('Reel');
  play(true);
  showReelStatus();
  if (mobile.matches) chooseMobile('work');
}
function saveReel(edition) {
  const data = new Blob([JSON.stringify(edition.motion)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(data);
  a.download = job.report.folder + '_Sequence.motion3.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
function arrange() {
  const rows = recipe.map((r) => ({ ...r }));
  const options = Object.keys(scene.motions);
  sheet(
    '编排动作',
    '<p class="note">用这个角色已有的动作排一段表演。相邻动作会平滑衔接，选「随动作」就保留原本的眼口变化。</p>' +
      '<div class="sequence" id="score"></div><div class="seqFooter"><button id="addStep" class="line">＋ 加一段</button><button id="resetSteps" class="sub">恢复推荐</button><div class="space"></div><span id="runTime" role="status"></span></div>' +
      '<p class="note">最多 8 段、60 秒。应用后只在当前浏览器保存编排。动作文件仅含参数曲线，镜头、录音、临时滑块和 VTS 包各自独立。</p>' +
      '<div class="row">' +
      btn('exportSteps', '另存动作', 'downfile', 'line') +
      btn('applySteps', '应用并预览', 'play', 'accent') +
      '</div>',
  );
  function durationNote() {
    let ok = true;
    try {
      const list = Reel.plan(scene, rows);
      $('runTime').textContent = rows.length + ' 段　' + list.duration.toFixed(2) + ' 秒';
    } catch (e) {
      ok = false;
      $('runTime').textContent = e.message;
    }
    $('runTime').classList.toggle('invalid', !ok);
    $('applySteps').disabled = $('exportSteps').disabled = !ok;
    $('addStep').disabled = rows.length >= 8;
  }
  function paint(focusAt = -1) {
    const area = $('score');
    area.replaceChildren();
    for (const [i, row] of rows.entries()) {
      const line = document.createElement('div');
      line.className = 'seqRow';
      const idx = document.createElement('span');
      idx.textContent = String(i + 1).padStart(2, '0');
      line.append(idx);
      function menu(label, field, choices) {
        const el = document.createElement('select');
        el.setAttribute('aria-label', '第 ' + (i + 1) + ' 段' + label);
        for (const [key, name] of choices) el.add(new Option(name, key));
        el.value = String(row[field]);
        el.onchange = () => {
          row[field] = field === 'speed' ? Number(el.value) : el.value;
          durationNote();
        };
        line.append(el);
      }
      menu(
        '动作',
        'clip',
        options.map((k) => [k, titleOfClip(k)]),
      );
      menu('表情', 'face', [
        ['', '随动作'],
        ...Object.keys(scene.expressions || {}).map((k) => [k, faces[k] || k]),
      ]);
      menu('速度', 'speed', [
        [0.8, '0.8×'],
        [1, '1×'],
        [1.25, '1.25×'],
      ]);
      function control(title, icon, disabled, act) {
        const b = document.createElement('button');
        b.type = 'button';
        b.title = title;
        b.textContent = icon;
        b.setAttribute('aria-label', title + '第 ' + (i + 1) + ' 段');
        b.disabled = disabled;
        b.onclick = act;
        line.append(b);
      }
      function switchBy(d) {
        [rows[i], rows[i + d]] = [rows[i + d], rows[i]];
        paint(i + d);
      }
      control('上移', '↑', !i, () => switchBy(-1));
      control('下移', '↓', i === rows.length - 1, () => switchBy(1));
      control('移除', '×', rows.length === 1, () => {
        rows.splice(i, 1);
        paint(Math.min(i, rows.length - 1));
      });
      area.append(line);
    }
    durationNote();
    area.children[focusAt]?.querySelector('select')?.focus();
  }
  on('addStep', () => {
    if (rows.length >= 8) return;
    const key = options.find((k) => !rows.some((r) => r.clip === k) && k !== 'Idle') || options[0];
    rows.push({ clip: key, face: '', speed: 1 });
    paint(rows.length - 1);
  });
  on('resetSteps', () => {
    rows.splice(0, rows.length, ...Reel.defaults(scene));
    paint();
  });
  on('applySteps', () => {
    try {
      playRecipe(rows, true);
      closeSheet();
    } catch (e) {
      $('runTime').textContent = e.message;
    }
  });
  on('exportSteps', () => {
    try {
      saveReel(Reel.compile(scene, rows));
    } catch (e) {
      $('runTime').textContent = e.message;
    }
  });
  paint();
}

function motionPanel() {
  const b = addPanel('表情', btn('resetPose', '重置', 'reset'));
  const e = document.createElement('div');
  e.className = 'expression';
  for (const [k, name] of Object.entries(faces)) {
    if (k && !scene.expressions[k]) continue;
    const node = document.createElement('button');
    node.dataset.face = k;
    node.classList.toggle('on', k === face);
    node.append(expressions.get(k), name);
    node.onclick = () => changeExpression(k);
    e.append(node);
  }
  b.append(e);
  b.insertAdjacentHTML(
    'beforeend',
    '<div class="poseTools">' +
      btn('saveFace', '另存表情', 'downfile') +
      (sample() ? '' : btn('feel', '调直播手感', 'wave')) +
      '</div>',
  );
  on('saveFace', exportExpression);
  on('feel', () => {
    switchTab('adjust');
    $('tuneReset')?.closest('section')?.scrollIntoView({ block: 'start' });
  });
  on('resetPose', resetPose);
  if (recipe.length) {
    const bar = addPanel('动作组合', btn('arrange', '编排动作', 'wave'));
    bar.insertAdjacentHTML(
      'beforeend',
      '<div class="reelTools">' +
        btn('reelPlay', '连播', 'play', 'line') +
        '<span id="reelNote"></span></div>',
    );
    on('arrange', arrange);
    on('reelPlay', () => {
      try {
        playRecipe(recipe);
      } catch (e) {
        toast(e.message);
      }
    });
    showReelStatus();
  }
  const m = addPanel('姿态', btn('release', '松开控制'));
  padRow(m);
  sliderList(m, [{ key: 'AngleZ', title: '头部倾斜' }, { key: 'BodyAngleX', title: '身体转向' }, 'Breath']);
  on('release', () => {
    soften(190);
    pinned = {};
    render();
  });
  const eye = addPanel('眼睛与嘴型');
  sliderList(eye, [
    { key: 'EyeROpen', title: '左眼开合' },
    { key: 'EyeLOpen', title: '右眼开合' },
    { key: 'MouthOpenY', title: '张嘴' },
    { key: 'MouthForm', title: '嘴角' },
    'IrisSize',
    'EyeShine',
    'MouthWidth',
    'Tongue',
    { key: 'Cheek', title: '脸颊' },
  ]);
  const handItems = scene.parameters.filter((p) => ['手部', '手势', '手指'].includes(p.family));
  if (handItems.length) {
    const hand = addPanel('手部', btn('wave', scene.motions.Wave ? '播放挥手' : '播放转腕', 'play'));
    sliderList(
      hand,
      handItems.filter((p) => !p.id.includes('Digit')).map((p) => p.id.slice(5)),
      false,
      true,
    );
    on('wave', () => {
      changeClip(scene.motions.Wave ? 'Wave' : 'Wrist');
      setFit('all');
      selectTool('live');
      play(true);
    });
  }
  const hair = addPanel('发丝与衣袖');
  sliderList(hair, [
    'Wind',
    'HairSideTip',
    'HairBackTip',
    'PinSwing',
    'Wing',
    'Butterfly',
    'Sleeve',
    'Ribbon',
    'RibbonTip',
    'Pendant',
    'Veil',
    'Hem',
  ]);
  if (['EarR', 'EarL', 'TailSway'].some((n) => painter.rig.index['Param' + n])) {
    const anim = addPanel('耳朵与尾巴');
    sliderList(anim, ['EarR', 'EarL', 'TailSway', 'TailTip']);
  }
  $('rightFoot').innerHTML =
    ic('wave') +
    '<span>' +
    scene.parameters.length +
    ' 个参数</span><div class="space"></div>' +
    btn('advanced', '全部参数', 'mesh');
  on('advanced', () => switchTab('params'));
}
function parameterPanel() {
  const start = addPanel('参数试调', btn('resetAll', '重置', 'reset'));
  start.insertAdjacentHTML(
    'beforeend',
    '<p class="note">双击滑杆释放控制。试调仅影响预览，制模设置可修改导出幅度。</p>',
  );
  on('resetAll', resetPose);
  const families = new Map();
  for (const p of scene.parameters) {
    if (!families.has(p.family)) families.set(p.family, []);
    families.get(p.family).push(p.id.slice(5));
  }
  for (const [family, ids] of families) sliderList(addPanel(escapeText(family)), ids, false, true);
  $('rightFoot').innerHTML = ic('mesh') + scene.parameters.length + ' 个参数' + btn('toAct', '返回试镜');
  on('toAct', () => switchTab('act'));
}
function switchTab(tab, keep = false) {
  if (tab !== 'adjust' && !scene) return;
  activeTab = tab;
  all('[data-tab]').forEach((b) => {
    b.classList.toggle('on', b.dataset.tab === tab);
    b.disabled = !scene && b.dataset.tab !== 'adjust';
  });
  sliders = [];
  pads = [];
  const y = $('inspector').scrollTop;
  if ($('title') && $('title').dataset.job === job.id) draftTitle = $('title').value;
  $('inspector').replaceChildren();
  $('rightFoot').replaceChildren();
  if (tab === 'act') motionPanel();
  else if (tab === 'params') parameterPanel();
  else formPanel();
  $('inspector').scrollTop = keep ? y : 0;
  if (scene) syncSlidersFromOverride();
}

/* Submission, receipts and checkpoints. */
const names = {
  map: '部件分区',
  body: '衣装与颈部',
  back: '后发补全',
  face: '素面与额头',
  fringe: '前发与侧发',
  eyes: '眼睛与睫毛',
  closed: '闭眼线',
  mouth: '说话口型',
  fabric: '领结、首饰和衣摆分区',
  lining: '饰物下方衣料补画',
  pupils: '完整虹膜与眼神光',
  whites: '眼白和睫线补全',
  happy: '笑眼睫线',
  ornament: '头饰与挂件',
  decompose: '图层拆分与补画',
};
let flowChoices = new Map(),
  flowBusy = false;
function flowRoles() {
  const picks = {};
  if (flowBusy) throw Error('正在导入图层，请稍候。');
  for (const row of job.flowFiles || []) {
    const role = flowChoices.get(row.id) ?? row.role;
    if (!role) continue;
    if (picks[role]) throw Error('“' + names[role] + '”重复了，请核对图层。');
    picks[role] = row.id;
  }
  return picks;
}
async function flowImport(files, reset = false) {
  if (flowBusy || (!files.length && !reset)) return;
  const id = job.id,
    prefix = sid(id) + '/flow/';
  flowBusy = true;
  const info = $('flowInfo');
  try {
    if (reset) {
      const updated = await request(prefix + 'reset', {});
      if (job.id === id) {
        job = updated;
        flowChoices.clear();
      }
    } else {
      for (const [i, file] of files.entries()) {
        if (job.id !== id) break;
        if (!/\.(png|zip)$/i.test(file.name)) throw Error('请选择全画布 PNG 或 ZIP。');
        if (file.size > 96 * 1024 * 1024) throw Error('请分批导入，每次最多 96 MB。');
        info.textContent = '核对画布　' + (i + 1) + ' / ' + files.length;
        const updated = await request(prefix + 'upload', file, 'json', {
          'X-File-Title': encodeURIComponent(file.name),
        });
        if (job.id === id) job = updated;
      }
    }
  } catch (e) {
    toast(e.message, 6500);
  } finally {
    flowBusy = false;
    if (job?.id === id && engine === 'flow' && activeTab === 'adjust') {
      switchTab('adjust', true);
      taskList();
    }
  }
}
function flowPanel(b) {
  const id = job.id,
    files = job.flowFiles || [],
    prefix = sid(id) + '/flow/';
  b.insertAdjacentHTML(
    'beforeend',
    '<p class="note">先下载工作包，把其中的 source.png 交给自己的 Flow。在图片编辑中用 Image Extract 提取图层，下载全画布透明 PNG 后拖回这里。Flow 侧操作和扣点由你控制。</p>' +
      '<div class="flowLinks">' +
      btn('flowKit', '工作包', 'downfile', 'line') +
      '<a class="flowGo" href="https://flow.google.com/" target="_blank" rel="noopener noreferrer">打开 Flow ↗</a></div>' +
      '<input type="file" id="flowInput" hidden multiple accept=".png,.zip">' +
      btn('flowPick', '导入 PNG 或 ZIP', 'upload', 'line wide') +
      '<div class="row"><span id="flowInfo" class="note">' +
      (files.length ? files.length + ' 张 · 核对下方部件' : '可多选，保持完整画布') +
      '</span><div class="space"></div>' +
      (files.length ? btn('flowClear', '清空列表', '', 'sub') : '') +
      '</div>' +
      '<div id="flowFiles"></div><p class="note">至少选身体、素面和一层头发。需要独立的手、兽耳或尾巴时，另加分区图。底色、整张合成图选择“忽略”。</p>',
  );
  on('flowKit', async (e) => {
    const button = e.currentTarget;
    button.disabled = true;
    try {
      const url = URL.createObjectURL(await blob(prefix + 'kit')),
        a = document.createElement('a');
      a.href = url;
      a.download = 'Flow-Handoff.zip';
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 45000);
    } catch (err) {
      toast(err.message);
    } finally {
      button.disabled = false;
    }
  });
  on('flowPick', () => $('flowInput').click());
  on('flowInput', (e) => flowImport([...e.target.files]), 'change');
  on('flowClear', () => flowImport([], true));
  const roles = {
    '': '忽略',
    ...Object.fromEntries(Object.entries(names).filter(([k]) => k !== 'decompose')),
  };
  for (const [i, row] of files.entries()) {
    const key = 'flowRow' + i,
      slot = 'flowChoice' + i;
    const pick = flowChoices.get(row.id) ?? row.role;
    $('flowFiles').insertAdjacentHTML(
      'beforeend',
      '<div class="flowRow"><img id="' +
        key +
        '" alt="部件 ' +
        (i + 1) +
        '">' +
        option(slot, roles, pick, '部件 ' + (i + 1)) +
        '</div>',
    );
    const icon = $(key);
    icon.tabIndex = 0;
    icon.title = '放大部件';
    icon.setAttribute('role', 'button');
    icon.onclick = () => {
      sheet(
        '导入部件 ' + (i + 1),
        '<div class="slotLarge"><img id="slotImage" alt="放大部件"></div><p class="note">原始画布　' +
          Number(row.width) +
          ' × ' +
          Number(row.height) +
          ' px</p>',
      );
      previewImage($('slotImage'), prefix + row.id);
    };
    icon.onkeydown = (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        icon.click();
      }
    };
    previewImage(icon, prefix + row.id);
    on(slot, (e) => flowChoices.set(row.id, e.target.value), 'change');
  }
}

const levelName = (name) => ({ base: '标准', fine: '精拆', pro: '直播精修' })[name] || '本机';
function maxJobs() {
  return ['local', 'example', 'authored', 'flow'].includes(engine)
    ? 0
    : state.limits[engine === 'workbench' ? 'rh' : engine][{ base: 0, fine: 1, pro: 2 }[tier] ?? 1];
}
function plan() {
  if (!maxJobs()) return [];
  const ids = ['zzai', 'gemini'].includes(engine)
    ? ['map', 'decompose', 'closed', 'mouth', 'fabric', 'lining', 'pupils', 'whites', 'happy', 'ornament']
    : Object.keys(names).filter((k) => k !== 'decompose');
  return ids.slice(0, maxJobs());
}
function billing() {
  const costs = Object.values(job.tasks || {}).filter((v) => v.cost != null && Number.isFinite(+v.cost));
  if (engine === 'gemini') return '用量请在 Google AI Studio 查看';
  if (engine === 'flow') return '本机合成 · Flow 另行计费';
  if (!costs.length) return '';
  const sum = costs.reduce((s, v) => s + Number(v.cost), 0);
  const units = new Set(costs.map((v) => v.currency || ''));
  if (engine === 'zzai' && units.size > 1) return '金额请核对平台账单';
  return (
    (costs.length < maxJobs() ? '已有回执 ' : '回执合计 ') +
    Number(sum.toFixed(4)) +
    (engine === 'zzai' ? ' ' + (costs[0].currency || '') : ' 积分')
  );
}
function taskList() {
  const list = $('layers'),
    jobs = plan(),
    scroll = list.scrollTop;
  $('leftTitle').textContent = '制作清单';
  $('count').textContent = jobs.length ? jobs.length + ' 项云端' : '本机';
  show('find', false);
  show('collapse', false);
  const status = job.status,
    active = ['input', 'cloud', 'wait', 'starting', 'ready'].includes(job.phase);
  const phases = [
    ['separate', '对齐与拆件'],
    ['rig', '网格与绑定'],
    ['export', '动作与 VTS 输出'],
    ['verify', '文件结构检查'],
  ];
  let html =
    '<div class="panelsection"><img class="preview-tile" id="tile" alt=""><h3 class="trunc">' +
    escapeText(job.title) +
    '</h3><p class="note">' +
    job.width +
    ' × ' +
    job.height +
    ' px</p>';
  if (jobs.length) {
    html += '<section class="block"><h3>Nano Banana 3</h3><div>';
    for (const key of jobs) {
      const t = job.tasks?.[key] || {},
        done = t.state === 'completed',
        running =
          !terminal(job) &&
          ['creating', 'submitting', 'running', 'queued', 'polling', 'downloading'].includes(t.state);
      html +=
        '<div class="task">' +
        (done
          ? '<span class="ok">' + ic('checkcircle') + '</span>'
          : running
            ? '<i class="spin"></i>'
            : ic(['failed', 'uncertain', 'rejected'].includes(t.state) ? 'alert' : 'circle')) +
        names[key] +
        '<small>' +
        (t.cost != null
          ? escapeText(t.cost) + (engine === 'zzai' ? ' ' + escapeText(t.currency) : ' 分')
          : done
            ? '已完成'
            : running
              ? '进行中'
              : '') +
        '</small></div>';
    }
    html += '</div></section>';
  }
  html += '<section class="block"><h3>本地制模</h3><div>';
  const now = phases.findIndex(([k]) => k === job.phase);
  phases.forEach(([k, n], i) => {
    html +=
      '<div class="task">' +
      (status === 'done' || (!active && i < now)
        ? '<span class="ok">' + ic('checkcircle') + '</span>'
        : i === now && !terminal(job)
          ? '<i class="spin"></i>'
          : ic('circle')) +
      n +
      '</div>';
  });
  list.innerHTML = html + '</div></section></div>';
  list.scrollTop = scroll;
  const region = job.agreement && job.tasks?.map?.state === 'completed';
  if (region) previewImage($('tile'), sid(job.id) + '/region.png');
  else $('tile').src = sourceObject;
  $('leftFoot').innerHTML =
    ic(jobs.length ? 'clock' : 'checkcircle') +
    escapeText(billing() || (jobs.length ? '先验证分区，再补画' : '不上传，不计费'));
}
function stageStatus() {
  const running = !terminal(job);
  $('stageFoot').innerHTML =
    '<img alt="" id="statThumb"><div><h3 class="trunc">' +
    escapeText(job.title) +
    '</h3>' +
    '<p class="note trunc">' +
    escapeText(job.status === 'ready' ? '立绘已保存在本机。可直接制作，也可先定位五官。' : job.message) +
    '</p>' +
    (running ? '<div class="progress"><i style="width:' + percent(job.progress) + '"></i></div>' : '') +
    '</div>' +
    (running
      ? '<span class="num">' + percent(job.progress) + '</span>'
      : btn('goSettings', '制作设置', '', 'line'));
  $('statThumb').src = sourceObject;
  on('goSettings', () => {
    switchTab('adjust', true);
    chooseMobile('right');
  });
}
const standardFit = { turn: 1, flow: 1, breath: 1, open: 1, gaze: 1, pace: 1, lag: 1, steady: 1 };
const styles = {
  讲解: {
    turn: 0.76,
    flow: 0.69,
    breath: 0.78,
    open: 1.09,
    gaze: 0.79,
    pace: 0.86,
    lag: 0.87,
    steady: 1.19,
  },
  自然: standardFit,
  灵动: {
    turn: 1.04,
    flow: 1.21,
    breath: 1.13,
    open: 1.06,
    gaze: 1.11,
    pace: 1.095,
    lag: 1.16,
    steady: 0.93,
  },
};
const tuneRatio = (k) => tune[k] / (scene?.modifiers?.[k] ?? 1);
function tunePreview(out) {
  if (!scene || sample()) return out;
  for (const p of scene.parameters) {
    const id = p.id;
    if (!(id in out) || id in pinned) continue;
    const key = /^ParamAngle/.test(id)
      ? 'turn'
      : /^ParamEyeBall/.test(id)
        ? 'gaze'
        : id === 'ParamMouthOpenY'
          ? 'open'
          : /^Param(Breath|Rib$|Collar)/.test(id)
            ? 'breath'
            : /^Param(Hair|Ribbon|Veil|Pendant|Butterfly|Wing|PinSwing|Hem|Chiffon|Tassel|Strays|Loose|Halo|Sleeve|Wind)/.test(
                  id,
                )
              ? 'flow'
              : null;
    if (!key) continue;
    const v = tuneRatio(key);
    if (Number.isFinite(v)) out[id] = p.initial + (out[id] - p.initial) * v;
  }
  return out;
}
function tuneControls() {
  const b = addPanel('直播手感', btn('tuneReset', '还原', 'reset'));
  const bar = document.createElement('div');
  bar.className = 'tuneSets';
  b.append(bar);
  for (const [key, values] of Object.entries(styles)) {
    const option = document.createElement('button');
    option.textContent = key;
    option.onclick = () => {
      Object.assign(tune, values);
      rebuildControls();
      if (scene) {
        selectTool('live');
        play(true);
      }
    };
    bar.append(option);
  }
  sliderList(
    b,
    [
      { key: 'turn', title: '转头', min: 0.2, max: 1.15 },
      { key: 'gaze', title: '视线', min: 0.36, max: 1.34 },
      { key: 'breath', title: '呼吸', min: 0, max: 1.35 },
      { key: 'flow', title: '发丝与衣料', min: 0, max: 1.42 },
      { key: 'open', title: '开口', min: 0.45, max: 1.45 },
      { key: 'pace', title: '待机速度', min: 0.64, max: 1.32 },
      { key: 'lag', title: '跟随延迟', min: 0.56, max: 1.42 },
      { key: 'steady', title: '面捕平滑', min: 0.54, max: 1.69 },
    ],
    true,
  );
  function rebuildControls() {
    for (const el of all('input', b)) {
      el.value = tune[el.dataset.tune];
      el.dispatchEvent(new Event('input'));
    }
  }
  on('tuneReset', () => {
    Object.assign(tune, standardFit, job.adjust);
    rebuildControls();
  });
  b.insertAdjacentHTML(
    'beforeend',
    '<p class="note">' +
      (scene
        ? '画布估算幅度与待机速度。重绑另存后，跟随延迟和追踪平滑写入模型包。'
        : '选一套起始手感，制作好后仍能用原图层重绑。') +
      '</p>',
  );
}
function exportExpression() {
  if (!scene) return;
  const v = Object.fromEntries((scene.expressions[face]?.Parameters || []).map((p) => [p.Id, p.Value]));
  Object.assign(v, pinned);
  const params = scene.parameters
    .filter((p) => p.id in v)
    .map((p) => ({ Id: p.id, Value: clamp(v[p.id], p.keys[0], p.keys.at(-1)), Blend: 'Overwrite' }));
  if (!params.length) {
    toast('先选一种表情，或拖动想保存的参数。');
    return;
  }
  const exp = { Type: 'Live2D Expression', FadeInTime: 0.19, FadeOutTime: 0.23, Parameters: params };
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(exp, null, 2)], { type: 'application/json' }));
  a.download = job.report.folder + '_' + (face || 'Custom') + '_edit.exp3.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  toast('已导出表情。把文件放进 VTS 模型文件夹后，给它设置快捷键。', 6000);
}
function summaryPanel() {
  const r = job.report;
  const b = addPanel(sample() ? '随附示例' : '当前模型', btn('modelExport', '导出', 'downfile'));
  b.insertAdjacentHTML(
    'beforeend',
    '<dl><dt>插画</dt><dd>' +
      job.width +
      ' × ' +
      job.height +
      '</dd><dt>制作方式</dt><dd>' +
      (sample()
        ? 'RH 精拆'
        : engines[engine] + (['local', 'flow', 'authored'].includes(engine) ? '' : ' · ' + levelName(tier))) +
      '</dd>' +
      '<dt>模型</dt><dd>' +
      r.meshes +
      ' 部件 / ' +
      r.parameters +
      ' 参数</dd><dt>变形与物理</dt><dd>' +
      r.deformers +
      ' 变形器 / ' +
      r.physics +
      ' 组</dd>' +
      '<dt>动作与表情</dt><dd>' +
      r.motions +
      ' 动作 / ' +
      r.expressions +
      ' 表情</dd>' +
      '<dt>驱动映射</dt><dd>麦克风 ' +
      r.mic +
      ' / 摄像头 ' +
      r.camera +
      '</dd>' +
      (billing() ? '<dt>费用</dt><dd>' + escapeText(billing()) + '</dd>' : '') +
      '</dl>' +
      '<p class="stat">' +
      ic('checkcircle') +
      '模型包结构已检查</p>',
  );
  on('modelExport', exportsDialog);
  if (!sample()) {
    const old = job.generation > 1 ? btn('versions', '导出历史版本', 'clock', 'line') : '';
    if (old) {
      b.insertAdjacentHTML('beforeend', old);
      on('versions', versionsDialog);
    }
    if (job.engine !== 'local') {
      b.insertAdjacentHTML('beforeend', btn('duplicate', '使用原图另建项目', 'plus', 'line'));
      on('duplicate', () => copyPicture(false));
    }
  }
}
async function copyPicture(refine) {
  if (isSending) return;
  const previous = job,
    button = $(refine ? 'refine' : 'duplicate');
  button.disabled = true;
  try {
    const image = await blob(sid(previous.id) + '/portrait.png');
    if (previous !== job) return;
    const defaults = { manual: structuredClone(manual) };
    if (refine) Object.assign(defaults, { adjust: { ...tune }, tier: 'pro', resolution: '2K' });
    const copy = await importFile(image, previous.title + (refine ? ' · 精修' : ' · 副本'), defaults);
    if (refine && copy && job?.id === copy.id) guideEngine();
  } catch (e) {
    toast(e.message);
  } finally {
    button.disabled = false;
  }
}
function switchEngine(chosen) {
  if (chosen === engine) return;
  // A registration or key warning for the previous provider no longer applies.
  clearTimeout(tid);
  show('toast', false);
  engine = chosen;
  taskList();
  switchTab('adjust', true);
}
function guideEngine() {
  const rows = [
    ['local', '第一次试做', '用本机保留整张底稿，单独做眼睛和嘴。免费试定位、试镜和 VTS 导入。'],
    [
      state.managed ? 'workbench' : 'rh',
      '有 RH 国际站会员',
      '逐项补画。标准 / 精拆 / 直播精修分别最多 4、8、14 项。需要 NORMAL 通道及指定应用权限。',
    ],
    [
      'gemini',
      '有 Google API 项目',
      '用自己的 Gemini API Key。标准 / 精拆 / 直播精修分别最多 2、4、10 项。费用记在 API 项目。',
    ],
    [
      'flow',
      '平常用 Flow 网页',
      '先下载工作包，在自己的 Flow 里手动提取图层，再拖回 PNG 或 ZIP。本机绑定不额外请求 API。',
    ],
    [
      'zzai',
      '有 ZZAI 账号',
      '标准 / 精拆 / 直播精修分别最多 2、4、10 项。此通道会为上传图生成临时公网链接。',
    ],
  ];
  sheet(
    '选择制作通道',
    '<p class="note">点一行只切换通道，不会上传立绘。云端按实际用量计费，一项任务可能包含多张图片。</p>' +
      '<div class="providerRows">' +
      rows
        .map(
          ([k, t, desc]) =>
            '<button type="button" data-channel="' +
            k +
            '"><span><b>' +
            t +
            '</b><small>' +
            engines[k] +
            '</small></span><span>' +
            desc +
            '</span></button>',
        )
        .join('') +
      '</div>',
  );
  for (const b of all('[data-channel]'))
    b.onclick = () => {
      const chosen = b.dataset.channel;
      closeSheet();
      switchEngine(chosen);
    };
}
function formPanel() {
  const ready = job.status === 'ready',
    done = job.status === 'done',
    running = !terminal(job),
    r = $('rightFoot');
  if (done && job.engine === 'local' && !sample()) {
    const upgrade = addPanel('继续补画');
    upgrade.insertAdjacentHTML(
      'beforeend',
      '<p class="note">保留这份草稿。带着原图、定位和手感另建项目，再选拆件服务。确认前不会上传。</p>' +
        btn('refine', '用原图另建精修项目', 'plus', 'line wide'),
    );
    on('refine', () => copyPicture(true));
  }
  if (done) summaryPanel();
  if (done && job.authored) {
    tuneControls();
    r.innerHTML = btn('build', '另存本机调校版', 'reset', 'accent wide');
    on('build', () => submit('rebuild'));
    return;
  }
  if (sample()) {
    const b = addPanel('制作自己的模型');
    b.insertAdjacentHTML(
      'beforeend',
      '<p class="note">这里的花铃是一张真实立绘的拆件结果。导入一张正面图，选择生成通道，就能建立自己的项目。</p>' +
        btn('sampleTry', '用花铃的原图另建项目', 'plus', 'line'),
    );
    on('sampleTry', async () => {
      try {
        await importFile(await blob(sid('example') + '/portrait.png'), '花铃 · 练习');
      } catch (e) {
        toast(e.message);
      }
    });
    r.innerHTML = btn('makeOwn', '导入自己的立绘', 'upload', 'accent wide');
    on('makeOwn', chooseFile);
    return;
  }
  if (running) {
    const b = addPanel('制作中');
    b.insertAdjacentHTML(
      'beforeend',
      '<p class="note">' +
        escapeText(job.message) +
        '</p><div class="progress"><i style="width:' +
        percent(job.progress) +
        '"></i></div><p class="note">本机进程需要保持运行，关掉网页后仍可从项目列表找回。暂停会阻止后续提交，已提交的云任务仍可能产生费用。</p>',
    );
    if (billing()) b.insertAdjacentHTML('beforeend', '<p>' + escapeText(billing()) + '</p>');
    r.innerHTML = btn('pauseJob', '暂停任务', 'pause', 'line wide');
    on('pauseJob', () => submit('pause'));
    return;
  }
  if (!done && !ready) {
    const b = addPanel(states[job.status] || '需要检查');
    b.insertAdjacentHTML('beforeend', '<div class="warn">' + escapeText(job.message) + '</div>');
    if (job.tasks?.map?.state === 'completed' && job.agreement) {
      b.insertAdjacentHTML('beforeend', btn('partial', '只用现有部件合成', 'stack', 'line'));
      on('partial', () => submit('salvage'));
    }
    if (edited()) {
      b.insertAdjacentHTML('beforeend', btn('oldModel', '导出上个成功版本', 'downfile', 'line'));
      on('oldModel', exportsDialog);
    }
  }
  if (localRecovery())
    addPanel('本地恢复').insertAdjacentHTML('beforeend', '<p class="note">仅使用已下载的部件继续绑定。</p>');
  if (!done && !localRecovery()) {
    const b = addPanel(ready ? '生成通道' : '原任务通道', ready ? btn('howChoose', '怎么选', 'help') : '');
    if (ready) on('howChoose', guideEngine);
    const opts = {
      ...(state.managed ? { workbench: engines.workbench } : { rh: engines.rh }),
      zzai: engines.zzai,
      gemini: engines.gemini,
      flow: engines.flow,
      local: engines.local,
    };
    b.insertAdjacentHTML(
      'beforeend',
      ready ? option('engine', opts, engine, '生成通道') : '<p class="note">' + engines[engine] + '</p>',
    );
    if (ready) on('engine', () => switchEngine($('engine').value), 'change');
    if (engine === 'flow') {
      flowPanel(b);
    } else if (engine !== 'local') {
      StudioSignup.mount(b, state, engine, job);
      if (direct(engine)) {
        b.insertAdjacentHTML(
          'beforeend',
          '<label class="field"><span>' +
            (engine === 'gemini' ? 'Gemini' : engines[engine]) +
            ' API Key</span><input type="password" autocomplete="new-password" spellcheck="false" placeholder="仅用于这次任务" id="secret"></label>' +
            '<p class="note">' +
            (engine === 'gemini'
              ? '使用自己的 Gemini API Key。Google 按 API 用量计费，和 Flow 点数分开。已用模拟回执验证。'
              : engine === 'zzai'
                ? '使用 ZZAI 上传接口和 NB3 分层服务。此通道仅通过协议模拟测试。'
                : '使用个人会员普通通道，需有该应用的调用权限。') +
            '</p>',
        );
        if (job.status === 'uncertain' && engine !== 'gemini')
          b.insertAdjacentHTML(
            'beforeend',
            '<label class="field"><span>原任务号</span><input id="task" autocomplete="off" placeholder="从服务商的任务记录复制"></label>',
          );
      } else {
        b.insertAdjacentHTML(
          'beforeend',
          state.workbench
            ? '<p class="stat">' + ic('checkcircle') + '已连接本机 RH 工作台</p>'
            : '<div class="warn">请先开启本机 RH 工作台，然后刷新本页。</div>',
        );
      }
      const spec = addPanel('拆件规格');
      spec.insertAdjacentHTML(
        'beforeend',
        ready
          ? '<div class="filter-row"><button data-tier="base">标准</button><button data-tier="fine">精拆</button><button data-tier="pro">直播精修</button></div>' +
              '<div class="row"><span>生成分辨率</span><div class="space"></div>' +
              option('res', { '1K': '1K', '2K': '2K' }, resolution, '分辨率') +
              '</div>'
          : '<p>' + levelName(tier) + ' · ' + resolution + '</p>',
      );
      spec.insertAdjacentHTML('beforeend', '<p class="note" id="cap"></p>');
      function showSpec() {
        all('[data-tier]').forEach((x) => x.classList.toggle('on', tier === x.dataset.tier));
        $('cap').textContent =
          (tier === 'pro'
            ? '在精拆上再补虹膜、眼白、笑眼、头饰和衣装两层。适合常用形象。'
            : tier === 'base'
              ? '优先补齐后发、素面和衣装。'
              : '增加闭眼线、口型等细节补画。') +
          '本项目最多 ' +
          maxJobs() +
          ' 项付费生成，费用由平台结算。';
      }
      all('[data-tier]').forEach(
        (el) =>
          (el.onclick = () => {
            tier = el.dataset.tier;
            showSpec();
            taskList();
          }),
      );
      on(
        'res',
        () => {
          resolution = $('res').value;
        },
        'change',
      );
      showSpec();
    } else {
      b.insertAdjacentHTML(
        'beforeend',
        '<p class="note">不联网，不计费。适合先试定位、开口和 VTS 导入。单图看不见的区域只能近似填补，适合小幅动作。</p>',
      );
    }
  }
  const src = addPanel('立绘与定位', btn('markers', '校准', 'target'));
  src.insertAdjacentHTML(
    'beforeend',
    '<label class="field"><span>模型名称</span><input type="text" id="title" data-job="' +
      job.id +
      '" value="' +
      escapeText(draftTitle) +
      '" maxlength="48" autocomplete="off"></label>' +
      '<div class="row"><span id="markInfo" class="note">' +
      (Object.keys(manual).length
        ? '已微调 ' + Object.keys(manual).length + ' 个位置'
        : job.landmarks
          ? '自动定位，可直接制作'
          : '建议校准双眼') +
      '</span><div class="space"></div>' +
      btn('undoMarks', '还原', 'reset') +
      '</div>',
  );
  if (job.warnings?.length)
    src.insertAdjacentHTML(
      'beforeend',
      '<div class="warn">' + job.warnings.map(escapeText).join('<br>') + '</div>',
    );
  if (job.partial)
    src.insertAdjacentHTML(
      'beforeend',
      '<div class="warn">当前版本仅使用已收到的图层，缺失部件已由本地合成。</div>',
    );
  on('markers', () => {
    selectTool('marks');
    chooseMobile('work');
  });
  on('undoMarks', () => {
    manual = {};
    $('markInfo').textContent = '已还原项目定位';
    render();
  });
  tuneControls();
  if (done) {
    $('inspector').insertAdjacentHTML(
      'beforeend',
      '<section class="block"><p class="note">重绑只使用已保存的素材，新版本会另存。试镜里的表情和临时参数不会写入模型。</p></section>',
    );
    r.innerHTML = btn('build', '在本机重新绑定', 'reset', 'accent wide');
    on('build', () => submit('rebuild'));
  } else {
    const text =
      engine === 'flow' && !localRecovery()
        ? '使用已导图层绑定'
        : ready
          ? engine === 'local'
            ? '生成本地草稿'
            : '核对并制作'
          : '继续原任务';
    r.innerHTML = btn('build', text, '', 'accent wide');
    $('build').disabled =
      !localRecovery() &&
      ((engine === 'workbench' && !state.workbench) ||
        (engine === 'flow' && !job.flowFiles?.length) ||
        (engine === 'gemini' && job.status === 'uncertain'));
    if (engine === 'gemini' && job.status === 'uncertain') $('build').textContent = '已阻止重复提交';
    on('build', () => {
      const kind = ready ? 'start' : 'resume';
      if (maxJobs() && !localRecovery()) confirmJob(kind);
      else submit(kind);
    });
  }
}
function confirmJob(kind) {
  if (StudioSignup.needed(state, engine, job) && !StudioSignup.choice(state, engine, job)) {
    toast('请先选「已有账号」，或通过指定推广链接完成注册并确认。', 6500);
    document.querySelector('.signup')?.scrollIntoView({ block: 'center' });
    document.querySelector('.have-account')?.focus({ preventScroll: true });
    return;
  }
  if (direct(engine) && !$('secret')?.value.trim()) {
    toast('请在右侧填入自己的 API Key。');
    $('secret')?.focus();
    return;
  }
  if ($('task') && !$('task').value.trim()) {
    toast('请先核对原任务号，避免重复创建。');
    return;
  }
  const submitted = Object.values(job.tasks || {}).filter(
    (j) => j.id || ['creating', 'received', 'completed', 'invalid'].includes(j.state),
  ).length;
  sheet(
    '确认上传和计费',
    '<p><b>' +
      escapeText($('title')?.value || job.title) +
      '</b> · ' +
      engines[engine] +
      '</p><p class="note">' +
      levelName(tier) +
      ' · ' +
      resolution +
      ' · Nano Banana 3</p>' +
      (StudioSignup.needed(state, engine, job)
        ? '<p class="note">' +
          (StudioSignup.choice(state, engine, job) === 'existing'
            ? '使用已有账号'
            : '新注册 · 已自行确认使用推广码 ' + escapeText(StudioSignup.choice(state, engine, job))) +
          '</p>'
        : '') +
      '<p>这张立绘的处理副本会发送给 ' +
      engines[engine] +
      '。' +
      (engine === 'zzai'
        ? '服务将为图像创建临时链接。'
        : engine === 'gemini'
          ? '使用 Google 官方 API，费用由 API 项目承担。一次分层生成可能包含多张收费图片。'
          : '') +
      '请确认你有权使用并上传这张图。</p>' +
      '<div class="block"><p>本项目最多 <b>' +
      maxJobs() +
      '</b> 项付费生成。' +
      (submitted
        ? '已登记 ' + submitted + ' 项，本次最多新增 ' + Math.max(0, maxJobs() - submitted) + ' 项。'
        : '第一项先验证分区，检查通过后自动继续。') +
      '</p><p class="note">任务数不是积分上限。服务商按实际运行结算，已发出的请求可能无法撤销。程序不会自动重发结果不明的提交。</p></div>' +
      '<span id="sheet-note" class="alert"></span><div class="row">' +
      btn('cancelPaid', '返回', '', 'line') +
      btn('agree', '同意上传并计费', '', 'accent') +
      '</div>',
  );
  on('cancelPaid', closeSheet);
  on('agree', () => submit(kind));
}

/* Workspace. Each open invalidates outstanding reads from the prior project. */
function setHeader() {
  $('projectName').textContent = job?.title || '本机项目';
  show('tag', !!job);
  $('tag').textContent = sample()
    ? '示例'
    : job?.generation
      ? job?.authored
        ? '专属'
        : '第 ' + job.generation + ' 稿'
      : states[job?.status] || '制作中';
  $('saved').lastElementChild.textContent = sample() ? '只读示例' : job ? '本机保存' : '本机运行';
  $('export').disabled = !edited();
  $('openStage').disabled = !scene;
  $('openFace').disabled = !scene;
  document.title = (job?.title ? job.title + ' · ' : '') + '风笺 Studio';
}
async function openJob(id, fresh) {
  const key = ++token;
  clearTimeout(cycle);
  play(false);
  working('准备画布');
  closeSheet();
  try {
    const j = fresh || (await request(sid(id)));
    const imageRef = URL.createObjectURL(await blob(sid(id) + '/portrait.png'));
    if (key !== token) {
      URL.revokeObjectURL(imageRef);
      return;
    }
    if (sourceObject) URL.revokeObjectURL(sourceObject);
    sourceObject = imageRef;
    $('source').src = imageRef;
    job = j;
    flowChoices = new Map(Object.entries(j.flow || {}).map(([role, id]) => [id, role]));
    draftTitle = j.title;
    history.replaceState(null, '', '#' + id);
    if (painter) painter.destroy();
    painter = scene = assembled = null;
    recipe = [];
    thumbCache.clear();
    expressions.clear();
    engine = j.engine || (j.flowFiles?.length ? 'flow' : 'local');
    tier = j.tier;
    resolution = j.resolution;
    manual = { ...j.manual };
    tune = { ...standardFit, ...j.adjust };
    crossfade = null;
    elapsed = 0;
    face = '';
    pinned = {};
    selection = null;
    original = false;
    lastValues = {};
    $('filter').value = '';
    closed = new Set();
    $('layers').scrollTop = 0;
    document.body.classList.remove('begin');
    show('splash', false);
    show('timeline', false);
    show('stageFoot', true);
    setHeader();
    if (j.status === 'done') {
      try {
        const data = await request(base(j) + '/scene');
        const imgs = await Promise.all(data.textures.map((t) => texture(base(j) + '/texture/' + t)));
        if (key !== token) return;
        painter = new Painter($('draw'), data, imgs);
        scene = data;
        for (const k of Object.keys(faces))
          if (!k || scene.expressions[k]) expressions.set(k, painter.miniature(k));
        if (!painter.gl) toast('浏览器未启用 WebGL，当前为简化预览。导出仍包含完整网格。', 7000);
      } catch (e) {
        if (key !== token) return;
        painter?.destroy();
        painter = scene = null;
        toast('未能打开动态预览。可尝试刷新或直接导出。' + e.message, 8000);
      }
    }
    setFit(scene ? 'half' : 'all');
    selectTool('live');
    all('[data-tool]').forEach((b) => {
      b.disabled = (b.dataset.tool === 'mesh' && !scene) || (b.dataset.tool === 'marks' && !!job.authored);
    });
    $('compare').disabled = !scene;
    $('openStage').disabled = !scene;
    $('openFace').disabled = !scene;
    show('timeline', !!scene);
    show('stageFoot', !scene);
    if (scene) {
      recipe = readRecipe();
      layerPanel();
      switchTab('act');
      $('clip').innerHTML = Object.keys(scene.motions)
        .map((k) => '<option value="' + k + '">' + escapeText(clipNames[k] || k) + '</option>')
        .join('');
      changeClip(scene.motions.Idle ? 'Idle' : Object.keys(scene.motions)[0]);
      play(!reduced);
    } else {
      taskList();
      stageStatus();
      switchTab('adjust');
    }
    chooseMobile(!scene && mobile.matches ? 'right' : 'work');
    if (!terminal(j)) poll(key, id);
    resize();
  } catch (e) {
    if (key === token) {
      toast(e.message, 7000);
      if (!job) show('splash', true);
    }
  } finally {
    if (key === token) working();
  }
}
async function submit(kind) {
  if (!job || isSending) return;
  isSending = true;
  const j = job,
    submitBtn = $('agree') || $('pauseJob') || $('build');
  if (submitBtn) submitBtn.disabled = true;
  try {
    const paid = !localRecovery() && maxJobs() && ['start', 'resume'].includes(kind);
    const data = { engine, tier, resolution, manual, adjust: tune, title: $('title')?.value || j.title };
    if (engine === 'flow' && ['start', 'resume'].includes(kind) && !localRecovery()) data.roles = flowRoles();
    if (paid) {
      if (StudioSignup.needed(state, engine, j)) {
        data.registration = StudioSignup.choice(state, engine, j);
        if (!data.registration) throw Error('请先确认账号来源。');
      }
      data.allow = maxJobs();
      if (direct(engine)) data.secret = $('secret')?.value.trim() || '';
      if ($('task')) data.task = $('task').value.trim();
    }
    const response = await request(sid(j.id) + '/' + kind, kind === 'pause' ? {} : data);
    if (job?.id !== j.id) return;
    if ($('secret')) $('secret').value = '';
    closeSheet();
    if (kind === 'pause') {
      toast('已请求暂停，正在保留任务进度。');
      return;
    }
    await openJob(j.id, response);
  } catch (e) {
    toast(e.message, 6500);
  } finally {
    if (submitBtn) submitBtn.disabled = false;
    isSending = false;
  }
}
function poll(key, id) {
  clearTimeout(cycle);
  cycle = setTimeout(
    async () => {
      if (key !== token) return;
      try {
        const j = await request(sid(id));
        if (key !== token) return;
        lastError = false;
        if (terminal(j)) {
          await openJob(id, j);
          if (j.status === 'done') toast('模型已完成。试镜后可选择麦克风或摄像头版。');
          return;
        }
        if (j.updated !== job.updated || j.message !== job.message) {
          job = j;
          setHeader();
          stageStatus();
          taskList();
          switchTab('adjust', true);
        }
      } catch (e) {
        if (!lastError) toast(e.message, 6000);
        lastError = true;
      }
      if (key === token) poll(key, id);
    },
    lastError ? 4500 : job?.engine === 'local' ? 500 : 1550,
  );
}
function chooseFile() {
  $('file').value = '';
  $('file').click();
}
async function importFile(file, name = '', defaults = null) {
  if (!file || isSending) return;
  if (file.size > 30 * 1024 * 1024) {
    toast('请选择 30 MB 以内的 PNG、JPEG 或 WebP。');
    return;
  }
  if (file.type && !['image/png', 'image/webp', 'image/jpeg'].includes(file.type)) {
    toast('请使用 PNG、JPEG 或 WebP。');
    return;
  }
  isSending = true;
  closeSheet();
  working('正在本机检查立绘');
  try {
    const title = name || (file.name || '立绘').replace(/\.[^.]*$/, '');
    const j = await request('/api/import', file, 'json', {
      'X-File-Title': encodeURIComponent(title.slice(0, 90)),
    });
    // New controls stay editable until the ordinary, explicit submit action.
    // Never copy agreement fields, provider keys, job references or paid work.
    if (defaults) Object.assign(j, defaults);
    await openJob(j.id, j);
    return j;
  } catch (e) {
    toast(e.message, 7000);
  } finally {
    working();
    isSending = false;
  }
}
function sheet(title, html) {
  $('sheetTitle').textContent = title;
  $('content').innerHTML = html;
  if (!$('sheet').open) $('sheet').showModal();
  $('content').scrollTop = 0;
}
function closeSheet() {
  if ($('sheet').open) $('sheet').close();
}
on('sheet', (e) => {
  const r = $('sheet').getBoundingClientRect();
  if (
    e.target === $('sheet') &&
    (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
  )
    closeSheet();
});
on(
  'sheet',
  () => {
    $('content').replaceChildren();
  },
  'close',
);
async function projectsDialog() {
  try {
    state = await request('/api/state');
    const projects = state.projects.slice();
    if (state.example) projects.unshift({ id: 'example', title: '花铃', status: 'done', engine: 'example' });
    const entries = projects.map((j, i) => {
      const detail =
        j.id === 'example'
          ? '内置示例 · 精拆'
          : (states[j.status] || '制作中') +
            ' · ' +
            (engines[j.engine] || '立绘') +
            ' · ' +
            new Date(j.updated).toLocaleString('zh-CN', {
              month: 'numeric',
              day: 'numeric',
              hour: '2-digit',
              minute: '2-digit',
            });
      return (
        '<button class="entry' +
        (job?.id === j.id ? ' on' : '') +
        '" data-project="' +
        j.id +
        '"><img id="pr' +
        i +
        '" alt=""><div><b>' +
        escapeText(j.title) +
        '</b><small>' +
        escapeText(detail) +
        '</small></div>' +
        (job?.id === j.id ? ic('check') : '') +
        '</button>'
      );
    });
    sheet(
      '本机项目',
      '<p class="note">立绘、任务记录和每次导出保存在这台电脑。点击项目可以继续。</p>' +
        '<div class="project-list">' +
        entries.join('') +
        '</div><div class="row">' +
        btn('newJob', '导入立绘', 'upload', 'accent') +
        '</div>',
    );
    on('newJob', chooseFile);
    all('[data-project]').forEach((node, i) => {
      node.onclick = () => openJob(node.dataset.project);
      previewImage($('pr' + i), sid(node.dataset.project) + '/thumb.png');
    });
  } catch (e) {
    toast(e.message);
  }
}
async function download(j, file, suffix, button) {
  button.disabled = true;
  try {
    const ref = URL.createObjectURL(await blob(base(j) + '/' + file)),
      anchor = document.createElement('a');
    anchor.href = ref;
    anchor.download = j.report.folder + '_' + suffix;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(ref), 40000);
    if ($('sheet-note')) $('sheet-note').textContent = '已交给浏览器下载，请查看下载列表。';
  } catch (e) {
    toast(e.message);
  } finally {
    button.disabled = false;
  }
}
function editLayer(id) {
  const version = job,
    part = scene.layers.find((m) => m.id === id);
  if (!part || sample() || version.authored) return;
  const [x, y, w, h] = part.bounds;
  const fixed = !!version.corrections?.[id];
  let file = null;
  sheet(
    '修整单层 · ' + part.name,
    '<p class="note">' +
      escapeText(id) +
      '　' +
      w +
      ' × ' +
      h +
      ' px　画布位置 (' +
      x +
      ', ' +
      y +
      ')</p>' +
      '<div class="patchProof"><figure><div><img id="oldPart" alt="当前部件"></div><figcaption>当前版本</figcaption></figure>' +
      '<figure><div><img id="newPart" alt="修正预览" hidden><button id="selectPatch">' +
      ic('upload') +
      '选 PNG</button></div><figcaption id="patchState">等待选择</figcaption></figure></div>' +
      '<p>把当前部件下载到本机，保留尺寸和透明背景。也可用 ' +
      job.width +
      ' × ' +
      job.height +
      ' 的原画布 PNG，只显示这一层，位置保持不变。</p>' +
      '<div class="row">' +
      btn('saveLayer', '下载当前层', 'downfile', 'line') +
      btn('choosePatch', '换一张 PNG', 'upload', 'line') +
      '</div>' +
      '<input type="file" id="patchFile" accept="image/png,.png" hidden>' +
      '<p class="note" id="patchNote">使用已保存的定位和动作设置，本机重绑另存一稿，不会提交云端任务。</p>' +
      '<div class="row">' +
      (fixed ? btn('restorePart', '还原该层', 'reset', 'line') : '') +
      btn('applyPatch', '应用并另存', '', 'accent') +
      '</div>',
  );
  const apply = $('applyPatch'),
    input = $('patchFile'),
    notice = $('patchNote'),
    newPart = $('newPart'),
    status = $('patchState');
  apply.disabled = true;
  previewImage($('oldPart'), base(version) + '/layer/' + id);
  on('saveLayer', () => download(version, 'layer/' + id, id + '.png', $('saveLayer')));
  on('choosePatch', () => input.click());
  on('selectPatch', () => input.click());
  let nonce = 0;
  input.onchange = async () => {
    const f = input.files[0],
      run = ++nonce;
    file = null;
    apply.disabled = true;
    if (!f) return;
    input.value = '';
    newPart.hidden = true;
    show('selectPatch', true);
    status.textContent = '等待选择';
    if (f.size > 30 * 1024 * 1024) {
      notice.textContent = '请使用小于 30 MB 的 PNG。';
      return;
    }
    const url = URL.createObjectURL(f);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      if (run !== nonce || !input.isConnected) return;
      const full = img.naturalWidth === version.width && img.naturalHeight === version.height;
      if (!full && (img.naturalWidth !== w || img.naturalHeight !== h))
        throw Error('尺寸不一致，请使用当前部件大小或完整画布。');
      const c = document.createElement('canvas');
      const s = Math.min(1, 560 / w, 420 / h);
      c.width = Math.max(1, Math.round(w * s));
      c.height = Math.max(1, Math.round(h * s));
      c.getContext('2d').drawImage(img, full ? x : 0, full ? y : 0, w, h, 0, 0, c.width, c.height);
      newPart.src = c.toDataURL();
      newPart.hidden = false;
      show('selectPatch', false);
      status.textContent = f.name;
      notice.textContent = '请核对轮廓与位置。应用后，本机将保存新的模型、部件和 PSD。';
      file = f;
      apply.disabled = false;
    } catch (e) {
      if (run === nonce) notice.textContent = e.message || '无法读入 PNG。';
    } finally {
      URL.revokeObjectURL(url);
    }
  };
  async function update(restore) {
    if ((!restore && !file) || isSending || job !== version) return;
    const buttons = all('button', $('content'));
    buttons.forEach((b) => (b.disabled = true));
    isSending = true;
    try {
      const response = await request(
        base(version) + (restore ? '/restore/' : '/layer/') + id,
        restore ? { restore: true } : file,
      );
      if (job !== version) return;
      closeSheet();
      await openJob(version.id, response);
    } catch (e) {
      notice.textContent = e.message;
    } finally {
      isSending = false;
      buttons.forEach((b) => (b.disabled = false));
      apply.disabled = !file;
    }
  }
  on('applyPatch', () => update(false));
  on('restorePart', () => update(true));
}
function versionsDialog() {
  const j = job;
  sheet(
    '导出历史版本',
    '<p class="note">每次重新绑定都会保留一份导出。选择要下载的版本，不会改变当前项目。</p><div id="versionList" class="project-list"></div><p id="sheet-note" class="note"></p>',
  );
  for (let n = j.generation; n > 0; n--) {
    const item = document.createElement('button');
    item.className = 'entry';
    item.innerHTML =
      ic('stack') +
      '<div><b>第 ' +
      n +
      ' 版' +
      (n === j.generation ? ' · 当前' : '') +
      '</b><small>导出此版本</small></div>' +
      ic('downfile');
    if (n >= j.generation - 10) {
      request(base({ ...j, generation: n }) + '/report.json')
        .then((r) => {
          const a = r.adjust;
          if (a)
            item.querySelector('small').textContent =
              '转头 ' +
              percent(a.turn) +
              ' · 飘动 ' +
              percent(a.flow) +
              ' · 呼吸 ' +
              percent(a.breath) +
              ' · 开口 ' +
              percent(a.open);
        })
        .catch(() => {
          item.disabled = true;
          item.querySelector('small').textContent = '此版本未完成';
        });
    }
    item.onclick = async () => {
      try {
        const prev = { ...j, generation: n };
        prev.report = await request(base(prev) + '/report.json');
        prev.title = prev.report.name;
        exportsDialog(prev);
      } catch {
        toast('此版本未生成完整模型包。');
      }
    };
    $('versionList').append(item);
  }
}
function exportsDialog(pick) {
  if (!edited()) return;
  const j = pick?.report ? pick : job;
  const entries = [
    ['mic.zip', '麦克风版_VTS.zip', 'mic', '麦克风口播版', '用声音驱动嘴型，适合录制教程'],
    ['camera.zip', '摄像头版_VTS.zip', 'camera', '摄像头面捕版', '通过 VTube Studio 跟踪头部和眼口'],
    ['art.psd', '分层源画.psd', 'stack', '分层源画', '可编辑 PSD'],
    ['parts.zip', '透明拆件.zip', 'image', '透明拆件', '含全画布 PNG 图层'],
    ['report.json', '制作报告.json', 'doc', '制作报告', '模型结构与质量检查记录'],
  ];
  const link = ([file, suffix, icon, name, hint], index) =>
    '<button data-file="' +
    file +
    '" class="entry ' +
    (index < 2 ? 'call' : '') +
    '">' +
    ic(icon) +
    '<div><b>' +
    name +
    '</b><small>' +
    hint +
    '</small></div>' +
    ic('downfile') +
    '</button>';
  sheet(
    '导出模型 · ' + j.title + (j.id === 'example' ? '' : ' · v' + j.generation),
    '<p class="note">VTube Studio 两版选一个。' +
      (j.engine === 'local' ? '当前为本地草稿，遮挡处可能存在瑕疵。' : '') +
      '预览时隐藏的部件和临时表情不会改变导出包。</p>' +
      entries.slice(0, 2).map(link).join('') +
      '<p class="note tucked">解压后将 <b>' +
      escapeText(j.report.folder) +
      '</b> 整个文件夹放入 VTube Studio 的 Live2DModels，重新载入模型。切换版本前请备份原有设置。</p>' +
      '<div id="installOptions"></div><h3>工程素材</h3>' +
      entries
        .slice(2)
        .map((e, i) => link(e, i + 2))
        .join('') +
      '<p class="note" id="sheet-note"></p>',
  );
  all('[data-file]').forEach((b, i) => (b.onclick = () => download(j, entries[i][0], entries[i][1], b)));
  const row = $('installOptions');
  request('/api/install-target')
    .then((res) => {
      if (!row.isConnected || !res.available) return;
      row.innerHTML =
        '<div class="row">' +
        option('profile', { mic: '麦克风版', camera: '摄像头版' }, 'mic', '安装版本') +
        btn('installVts', '安装到本机 VTS', 'box', 'line') +
        '</div>';
      on('installVts', () => installDialog(j, $('profile').value));
    })
    .catch(() => {});
}
function installDialog(j, profile) {
  sheet(
    '安装到 VTube Studio',
    '<p><b>' +
      escapeText(j.title) +
      '</b> · ' +
      (profile === 'mic' ? '麦克风口播版' : '摄像头面捕版') +
      '</p>' +
      '<p class="note">将在本机 Steam 版 VTube Studio 的 Live2DModels 下新建 <b>' +
      escapeText(j.report.folder) +
      '</b> 文件夹。遇到同名目录会停止。安装过程不会启动摄像头或麦克风。</p>' +
      '<p id="sheet-note" class="alert"></p><div class="row">' +
      btn('backToExport', '返回', '', 'line') +
      btn('installConfirm', '安装模型', '', 'accent') +
      '</div>',
  );
  on('backToExport', () => exportsDialog(j));
  on('installConfirm', async () => {
    const action = $('installConfirm');
    action.disabled = true;
    try {
      const installed = await request(sid(j.id) + '/install', {
        profile,
        generation: j.generation,
        confirm: 'install',
      });
      sheet(
        '已写入模型目录',
        '<p>' +
          escapeText(installed.installed) +
          '</p><p class="note">打开或重启 VTube Studio，在模型列表选择角色，然后启用对应的追踪方式。</p><div class="row">' +
          btn('finishInstall', '完成', '', 'accent') +
          '</div>',
      );
      on('finishInstall', closeSheet);
    } catch (e) {
      toast(e.message);
    } finally {
      action.disabled = false;
    }
  });
}
function helpDialog() {
  sheet(
    '快速开始',
    '<ol><li><b>选一张图。</b>推荐单人、正脸、睁眼、闭嘴、发梢清晰的透明 PNG。也支持浅色纯底、JPEG 与 WebP，最大 30 MB。</li>' +
      '<li><b>导入立绘。</b>先在本机检查。需要时点击定位，拖动眼睛、嘴心与下巴。先用本地草稿可免费试装。做好后到「制模设置」用原图另建精修项目。</li>' +
      '<li><b>选择通道。</b>RunningHub、ZZAI 和 Google Gemini 官方 API 用个人密钥，先确认再上传。使用 Flow 时，按交接包在网页提取图层并导回。</li>' +
      '<li><b>试镜与导出。</b>点击开播试镜，试听台词或导入本机录音。检查闭眼、开口、转头和发丝。到制模设置修改幅度后可本地重绑。VTS 包是运行模型，不含 Cubism 可编辑工程。</li></ol>' +
      '<h3>画布操作</h3><p class="note">滚轮缩放，拖动平移。点部件查看独立网格。双击滑杆或方向板释放控制。<br><kbd>空格</kbd> 播放　<kbd>B</kbd> 原画　<kbd>M</kbd> 网格　<kbd>K</kbd> 定位<br><kbd>0</kbd> 复位　<kbd>F</kbd> 专注　<kbd>Esc</kbd> 返回</p>' +
      '<p class="note">网页预览读取制模网格和动作轨道。发丝惯性为近似预览，点面捕台可用本机摄像头试录。摄像头、录音都由你开启。导出后还需在 VTube Studio 里选择追踪设备。</p>' +
      '<div class="row"><span class="note">风笺 Atelier ' +
      escapeText(state?.version) +
      '</span><div class="space"></div>' +
      btn('shutdown', '退出本机服务', 'off') +
      '</div><div id="sheet-note" class="alert"></div>',
  );
  on('shutdown', async () => {
    try {
      await request('/api/exit', {});
      play(false);
      $('content').textContent = '本机服务已停止，可以关闭此页。';
      $('sheetTitle').textContent = '已退出';
    } catch (e) {
      toast(e.message);
    }
  });
}
function focusMode() {
  document.body.classList.toggle('focus');
  resize();
}
on('home', projectsDialog);
on('switch', projectsDialog);
on('help', helpDialog);
on('close', closeSheet);
on('import', chooseFile);
on('first', chooseFile);
on('trial', () => openJob('example'));
on('openFace', () => {
  if (!scene || !job) return;
  window.open('/perform#' + job.id, '_blank', 'noopener');
});
on('export', exportsDialog);
on('file', () => importFile($('file').files[0]), 'change');
on('play', () => play(!playing));
on('prev', () => flip(-1));
on('next', () => flip(1));
on('repeat', () => {
  loop = !loop;
  toggle('repeat', loop);
});
on(
  'clip',
  () => {
    changeClip($('clip').value);
    play(true);
  },
  'change',
);
on(
  'pace',
  () => {
    speed = Number($('pace').value);
  },
  'change',
);
on('minus', () => moveZoom(zoom / 1.22));
on('plus', () => moveZoom(zoom * 1.22));
on('fit', () => setFit(mode));
on('percent', () => {
  if (job) moveZoom(zoom / view().scale);
});
on('compare', () => {
  if (tool === 'marks') selectTool('live');
  showOriginal(!original);
  tip(original ? '原画 · 再按 B 返回模型' : '', 2300);
});
on('bg', () => {
  const bgs = ['', 'grid', 'dark', 'white', 'green'],
    names = ['点阵', '透明格', '深色', '白底', '绿幕'];
  const s = $('stage'),
    i = bgs.indexOf(s.className),
    next = (Math.max(0, i) + 1) % bgs.length;
  s.className = bgs[next];
  tip(names[next], 1100);
});
on('focus', focusMode);
all('[data-mobile]').forEach((b) => (b.onclick = () => chooseMobile(b.dataset.mobile)));
all('[data-tool]').forEach((b) => (b.onclick = () => selectTool(b.dataset.tool)));
all('[data-tab]').forEach(
  (b) =>
    (b.onclick = () => {
      if (b.dataset.tab !== activeTab) switchTab(b.dataset.tab);
    }),
);
all('[data-fit]').forEach((b) => (b.onclick = () => setFit(b.dataset.fit)));
addEventListener('keydown', (e) => {
  if (
    $('sheet').open ||
    $('audition').open ||
    e.ctrlKey ||
    e.metaKey ||
    e.altKey ||
    e.target.matches('input,textarea,select') ||
    e.repeat
  )
    return;
  const k = e.key.toLowerCase();
  if (k === '?') return helpDialog();
  if (!job) return;
  if (k === 'escape') {
    if (document.body.classList.contains('focus')) focusMode();
    else {
      selection = null;
      selectTool('live');
      layerPanel();
      chooseMobile('work');
    }
  }
  if (k === 'f') focusMode();
  if (k === '0') setFit(mode);
  if (k === 'k') selectTool('marks');
  if (k === 'h') selectTool('pan');
  if (k === 'v') selectTool('live');
  if (!scene) return;
  if (k === ' ') {
    e.preventDefault();
    play(!playing);
  }
  if (k === 'm') selectTool(tool === 'mesh' ? 'live' : 'mesh');
  if (k === 'b') $('compare').click();
  if (k === 'l') $('repeat').click();
  if (k >= '1' && k <= '9') {
    const key = [...expressions.keys()][+k - 1];
    if (key !== undefined) changeExpression(key);
  }
});
addEventListener('dragover', (e) => {
  e.preventDefault();
  if (!$('audition').open && !$('sheet').open && e.dataTransfer.types.includes('Files')) {
    $('drop').textContent = $('flowPick') ? '松开鼠标，导入 Flow 图层' : '松开鼠标，导入这张立绘';
    show('drop', true);
  }
});
addEventListener('dragleave', (e) => {
  if (!e.relatedTarget) show('drop', false);
});
addEventListener('drop', (e) => {
  e.preventDefault();
  show('drop', false);
  if ($('audition').open || $('sheet').open) return;
  if ($('flowPick')) return flowImport([...e.dataTransfer.files]);
  if (e.dataTransfer.files.length !== 1) return toast('每次请导入一张立绘。');
  importFile(e.dataTransfer.files[0]);
});
addEventListener('paste', (e) => {
  if ($('audition').open || e.target.matches('input,textarea') || $('sheet').open) return;
  const pic = [...e.clipboardData.files].find((f) => f.type.startsWith('image/'));
  if (pic) importFile(pic);
});
new ResizeObserver(resize).observe($('work'));
new ResizeObserver(resize).observe($('stage'));
on(
  'draw',
  (e) => {
    e.preventDefault();
    play(false);
    toast('显卡上下文已重置，正在恢复。');
  },
  'webglcontextlost',
);
on(
  'draw',
  () => {
    if (job) openJob(job.id);
  },
  'webglcontextrestored',
);
addEventListener('visibilitychange', () => {
  previous = 0;
  render();
});
async function start() {
  requestAnimationFrame(frame);
  try {
    state = await request('/api/state');
    const [suggested, room] = location.hash.slice(1).split('/');
    const first =
      suggested === 'start'
        ? null
        : (suggested === 'example' && state.example) || state.projects.some((j) => j.id === suggested)
          ? suggested
          : (state.projects.find((q) => q.engine === 'authored' && q.status === 'done')?.id ??
            state.projects[0]?.id);
    if (first) {
      await openJob(first);
      if (scene && room === 'reel' && first === suggested) playRecipe(recipe);
      if (scene && ['live', 'intro'].includes(room) && first === suggested)
        setTimeout(() => {
          $('openStage').click();
          if (room === 'intro') document.querySelector('button[data-shot="intro"]')?.click();
        }, 0);
    } else {
      document.body.classList.add('begin');
      show('trial', state.example);
      show('timeline', false);
      show('splash', true);
      setHeader();
      working();
    }
  } catch (e) {
    working();
    show('splash', true);
    toast(e.message, 8000);
  }
}
start();
