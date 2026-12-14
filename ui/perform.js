/* Standalone local performance room. The editor has no device permissions. */
'use strict';
(() => {
  const $ = (id) => document.getElementById(id);
  const all = (q) => Array.from(document.querySelectorAll(q));
  const raw = $('under'),
    canvas = $('model'),
    hud = $('hud'),
    bg = raw.getContext('2d', { alpha: false }),
    hudCtx = hud.getContext('2d');
  const surface = document.createElement('canvas'),
    screen = surface.getContext('2d', { alpha: false });
  const { cut, ease } = LumiFace;
  const token = document.querySelector('meta[name="session"]').content;
  const doc = location.hash.slice(1);
  const valid = /^(?:[a-f0-9]{32}|example)$/.test(doc);
  const url = valid ? '/api/job/' + doc : '';
  const poseNames = {
    Warm: '微笑',
    Smile: '笑眼',
    Surprise: '惊讶',
    Wow: '惊讶',
    Focus: '专注',
    Winking: '单眨',
    Think: '思考',
    Shy: '脸红',
    Blush: '脸红',
    Sleep: '困倦',
    Curious: '好奇',
    Smirk: '得意',
    Pout: '抿嘴',
  };
  const clips = {
    Wave: '挥手',
    Nod: '点头',
    Turn: '左右转头',
    Wink: '单眨',
    Wrist: '转腕',
    Show: '摊手介绍',
    Point: '指向左上',
    Like: '点赞',
    Bow: '鞠躬',
    Breeze: '微风',
    Breathe: '深呼吸',
    One: '一',
    Two: '二',
    Three: '三',
    Glance: '回眸',
    Heart: '手放心口',
    Look: '看镜头',
    Speak: '说话',
  };
  const settings = { turn: 1, open: 1, air: 1, soft: 1, breath: 1, mirror: true };
  const neutral = new LumiFace.Neutral();
  const engine = new LumiFace.Dynamics();
  const params = [
    ['ParamAngleX', '转头', 30],
    ['ParamMouthOpenY', '开口', 1],
    ['ParamEyeLOpen', '左眼', 1],
    ['ParamEyeROpen', '右眼', 1],
  ];
  let job,
    scene,
    painter,
    original,
    timer = 0,
    tag = '角色',
    enabled = false,
    portrait = false,
    mode = 'mouse',
    zoom = 'half',
    theme = 'night',
    overlay = false;
  let target = { x: 0, y: 0 },
    clip = null,
    face = '',
    vowel = '',
    vowelUntil = 0,
    intro = null,
    prev = 0,
    view = null,
    last = {},
    lastLabel = 0;
  let kit = null,
    installing = false,
    stamp = 0,
    booting = false,
    requestId = 0,
    lastSample = null,
    lastSeen = 0,
    busyFrame = false;
  let trackWorker = null,
    camera = null,
    watchdog = 0,
    workerReady = false,
    lastInput = 0,
    receivedAt = 0,
    samplePeriod = 33;
  let capture = null,
    ending = false,
    lastFile = null,
    partOfIntro = false,
    bakeTask = null;
  const v = document.createElement('video');
  v.muted = true;
  v.playsInline = true;
  v.autoplay = true;
  $('back').href = $('toExport').href = valid ? '/#' + doc : '/';
  const show = (id, on) => {
    $(id).hidden = !on;
  };
  const active = (el, on) => {
    el.setAttribute('aria-pressed', String(on));
  };
  function warn(s = '') {
    $('warning').textContent = s;
    show('warning', !!s);
  }
  function hint(s) {
    if ($('hint').textContent !== s) $('hint').textContent = s;
  }
  function signal(label, state = '') {
    if ($('signal').lastElementChild.textContent !== label) $('signal').lastElementChild.textContent = label;
    if ($('signal').dataset.state !== state) $('signal').dataset.state = state;
  }
  function notice(s, delay = 4200) {
    clearTimeout(timer);
    $('message').textContent = s;
    show('message', true);
    timer = setTimeout(() => show('message', false), delay);
  }
  function listen(id, fn) {
    $(id).addEventListener('click', fn);
  }
  function download(data, filename) {
    const a = document.createElement('a'),
      path = URL.createObjectURL(data);
    a.href = path;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(path), 60000);
  }
  async function request(path, payload, as = 'json') {
    const headers = { 'X-Lumi-Session': token };
    const options = { headers, cache: 'no-store' };
    if (payload) {
      headers['Content-Type'] = 'application/json';
      options.method = 'POST';
      options.body = JSON.stringify(payload);
    }
    const r = await fetch(path, options);
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw Error(data.error || '读取本机资源失败。');
    }
    return r[as]();
  }
  async function imageOf(path) {
    const b = await request(path, null, 'blob'),
      src = URL.createObjectURL(b),
      image = new Image();
    try {
      image.src = src;
      await image.decode();
      return image;
    } finally {
      URL.revokeObjectURL(src);
    }
  }
  function rangeControls() {
    for (const [field, label, min, max] of [
      ['turn', '转头幅度', 35, 155],
      ['open', '开口幅度', 40, 165],
      ['soft', '平滑程度', 45, 190],
      ['breath', '呼吸幅度', 0, 125],
      ['air', '发丝跟随', 0, 160],
    ]) {
      const row = document.createElement('label'),
        s = document.createElement('input'),
        n = document.createElement('output');
      s.type = 'range';
      s.min = min;
      s.max = max;
      s.step = 5;
      s.value = 100;
      s.dataset.setting = field;
      s.setAttribute('aria-label', label);
      s.oninput = () => {
        settings[field] = Number(s.value) / 100;
        n.value = s.value + '%';
      };
      s.oninput();
      row.append(label, s, n);
      $('levels').append(row);
    }
    for (const [p, label] of params) {
      const el = document.createElement('div');
      el.innerHTML =
        '<label>' +
        label +
        '<output id="read' +
        p +
        '"></output></label><div class="rail"><b id="bar' +
        p +
        '"></b></div>';
      $('meters').append(el);
    }
  }
  function poseControls() {
    const list = [
      '',
      ...[
        'Warm',
        'Smile',
        'Focus',
        'Winking',
        'Shy',
        'Blush',
        'Wow',
        'Surprise',
        'Think',
        'Curious',
        'Smirk',
        'Pout',
        'Sleep',
      ].filter((k) => scene.expressions?.[k]),
    ];
    // A single row leaves tracking controls and framing visible during a take.
    for (const key of list.slice(0, 5)) {
      const b = document.createElement('button');
      b.dataset.face = key;
      b.append(painter.miniature(key), poseNames[key] || '自然');
      active(b, key === '');
      b.onclick = () => {
        face = key;
        clip = null;
        $('move').textContent = '播放动作';
        for (const item of all('[data-face]')) active(item, item === b);
      };
      $('expressions').append(b);
    }
    for (const key of Object.keys(clips))
      if (scene.motions[key]) $('gesture').add(new Option(clips[key], key));
    if (!$('gesture').options.length) $('move').disabled = true;
    for (const key of ['A', 'I', 'U', 'E', 'O']) {
      const b = document.createElement('button');
      b.textContent = key;
      b.dataset.vowel = key;
      b.onclick = () => {
        vowel = key;
        vowelUntil = performance.now() + 660;
        for (const el of all('[data-vowel]')) active(el, el === b);
      };
      $('vowels').append(b);
    }
  }
  function frameSize() {
    const w = portrait ? 720 : 1280,
      h = portrait ? 1280 : 720;
    for (const c of [raw, canvas, hud, surface]) {
      c.width = w;
      c.height = h;
    }
    $('space').classList.toggle('vertical', portrait);
    document.body.classList.toggle('portrait', portrait);
    $('ratio').textContent = portrait ? '9 : 16' : '16 : 9';
    view = null;
    paintSet();
  }
  function paintSet() {
    const w = raw.width,
      h = raw.height;
    if (theme === 'night') {
      // Bound the orbit by the long side while keeping stars round.
      bg.save();
      if (portrait) {
        bg.translate(w, 0);
        bg.rotate(Math.PI * 0.5);
      }
      AtelierOpening.stage(bg, Math.max(w, h), Math.min(w, h), 0);
      bg.restore();
    } else if (theme === 'ivory') {
      const g = bg.createLinearGradient(w * 0.25, 0, w * 0.9, h);
      g.addColorStop(0, '#fff1e2');
      g.addColorStop(0.46, '#eee6f1');
      g.addColorStop(1, '#bcdaed');
      bg.fillStyle = g;
      bg.fillRect(0, 0, w, h);
      bg.save();
      bg.translate(w * 0.5, h * 0.48);
      bg.strokeStyle = '#ffffffa6';
      bg.lineWidth = 1.2;
      for (const r of [0.265, 0.291, 0.43]) {
        bg.beginPath();
        bg.arc(0, 0, Math.max(w, h) * r, 0, Math.PI * 2);
        bg.stroke();
      }
      bg.restore();
    } else {
      bg.fillStyle = theme === 'green' ? '#00ff00' : '#313239';
      bg.fillRect(0, 0, w, h);
    }
  }
  function lens() {
    const w = raw.width,
      h = raw.height,
      m = scene.landmarks || {},
      d = m.distance || scene.width * 0.15;
    const mid = m.center ?? scene.width * 0.5,
      eye = m.left?.y ?? scene.height * 0.22;
    const top = m.head_top ?? 0;
    if (zoom === 'face') {
      const s = Math.min(w / (3.7 * d), h / (3.86 * d));
      return { scale: s, x: w * 0.5 - mid * s, y: h * 0.46 - eye * s };
    }
    const whole = zoom === 'all',
      crop = whole
        ? scene.height
        : Math.min(scene.height, Math.max(eye + 2.75 * d, (m.waist ?? scene.height * 0.64) * 0.89));
    const s = Math.min(
      ((whole ? 0.974 : 0.926) * h) / Math.max(1, crop - top),
      w / ((whole ? 6.83 : 4.6) * d),
      whole ? (0.985 * w) / scene.width : Infinity,
    );
    const y = s * (crop - top) < 0.87 * h ? (h - (crop - top) * s) * 0.5 - top * s : 0.046 * h - top * s;
    return { scale: s, x: 0.5 * w - mid * s, y };
  }
  function paintOverlay(values) {
    if (!overlay) return;
    const w = hud.width,
      h = hud.height,
      c = hudCtx;
    c.clearRect(0, 0, w, h);
    c.save();
    c.translate(24, h - 96);
    c.fillStyle = '#11152ae6';
    c.beginPath();
    c.roundRect(0, 0, 371, 71, 14);
    c.fill();
    c.font = '500 16px "Microsoft YaHei UI", sans-serif';
    c.textBaseline = 'middle';
    let left = 16;
    for (const [id, title, span] of params) {
      const num = values[id] ?? 0,
        a = span === 1 ? cut(num, 0, 1) : 0.5 + num / (span * 2);
      c.fillStyle = '#f5f6ff';
      c.fillText(title, left, 24);
      c.fillStyle = '#566584';
      c.fillRect(left, 46, 68, 4);
      c.fillStyle = '#90ecd9';
      if (span === 1) c.fillRect(left, 46, 68 * a, 4);
      else {
        c.fillRect(left + 34, 43, 1, 10);
        c.fillRect(left + 34, 46, 68 * a - 34, 4);
      }
      left += 88;
    }
    c.restore();
  }
  function setOverlay(value) {
    overlay = value;
    hud.hidden = !overlay;
    active($('display'), overlay);
    $('display').textContent = overlay ? '移出画面' : '叠到画面';
  }
  function showReadings(values) {
    for (const [p, , span] of params) {
      const x = values[p] ?? 0,
        bar = $('bar' + p);
      const n = cut(x / span, span === 1 ? 0 : -1, 1);
      $('read' + p).value = span === 1 ? Math.round(n * 100) + '%' : Math.round(x) + '°';
      bar.style.left = (span === 1 ? 0 : 50 + Math.min(n * 50, 0)) + '%';
      bar.style.width = (span === 1 ? n * 100 : Math.abs(n) * 50) + '%';
    }
  }
  function composite() {
    screen.save();
    screen.globalAlpha = 1;
    screen.drawImage(raw, 0, 0);
    screen.globalAlpha = Number(canvas.style.opacity || 1);
    screen.drawImage(canvas, 0, 0);
    screen.globalAlpha = 1;
    if (overlay) screen.drawImage(hud, 0, 0);
    screen.restore();
  }

  function stateNow(now = performance.now()) {
    if (!camera || !neutral.center) return false;
    return !!lastSample && now - lastSeen < Math.min(1100, Math.max(320, 2.4 * samplePeriod));
  }
  function updateDevice() {
    const cam = mode === 'camera',
      running = !!(camera || booting);
    active($('camera'), cam);
    active($('mouse'), !cam);
    show('devices', cam);
    show('acting', !cam);
    show('own', cam);
    $('view').classList.toggle('tracking', cam);
    $('startCam').classList.toggle('on', running);
    $('startCam').disabled = installing;
    $('startCam').textContent = installing
      ? '正在校验下载…'
      : booting
        ? '取消启动'
        : camera
          ? '关闭摄像头'
          : kit?.ready
            ? '开启摄像头'
            : '准备面捕组件';
    $('recenter').disabled = !camera || !!capture;
    $('mouse').disabled = $('camera').disabled = $('ratio').disabled = $('intro').disabled = !!capture;
    $('mirror').disabled = !!capture;
    $('record').disabled = !enabled || ending || (!capture && cam && !stateNow());
    $('record').classList.toggle('active', !!capture);
    $('takeList').hidden = !lastFile || !!capture;
    if (!cam) {
      signal('鼠标跟随');
      hint('把鼠标移到画面上，看看眼神、头和肩膀怎样跟随。');
    } else if (installing) {
      signal('准备中');
      hint('仅下载识别组件，校验后缓存在本机。不会启动摄像头。');
    } else if (!running) {
      signal('摄像头未开启');
      hint(
        kit?.ready
          ? '正对镜头，睁眼放松，合嘴保持约半秒。摄像头图像仅用于本机计算。'
          : '首次从 jsDelivr 和 Google 下载约 ' +
              Math.ceil((kit?.remaining ?? 26500000) / 1048576) +
              ' MB 识别组件。可离线复用，不上传画面。',
      );
    }
  }
  function stopDevice(why = '') {
    ++requestId;
    if (capture) endTake('已停止跟踪');
    clearTimeout(watchdog);
    if (trackWorker) {
      trackWorker.terminate();
      trackWorker = null;
    }
    workerReady = false;
    if (camera) {
      const stream = camera;
      camera = null;
      stream.getTracks().forEach((t) => t.stop());
    }
    v.pause();
    v.srcObject = null;
    booting = false;
    lastSample = null;
    lastSeen = 0;
    busyFrame = false;
    neutral.start();
    receivedAt = 0;
    samplePeriod = 33;
    updateDevice();
    if (why) warn(why);
  }
  function switchMode(cam) {
    if (capture) return;
    if (mode === (cam ? 'camera' : 'mouse')) return;
    warn();
    stopDevice();
    mode = cam ? 'camera' : 'mouse';
    clip = null;
    $('move').textContent = '播放动作';
    target = { x: 0, y: 0 };
    resetIntro();
    updateDevice();
  }
  async function setup() {
    if (installing) return;
    warn();
    installing = true;
    updateDevice();
    try {
      kit = await request('/api/face-kit', { install: kit.package });
      if (kit.ready) notice('组件已就绪。点「开启摄像头」开始校准。');
    } catch (e) {
      warn(e.message || '暂时无法下载。请检查网络，或使用离线安装。');
    } finally {
      installing = false;
      updateDevice();
    }
  }
  function onDrop() {
    if (camera) stopDevice('摄像头已断开。请重新连接后开启。');
  }
  function fail(e) {
    const text = {
      NotAllowedError: '浏览器未允许使用摄像头。请检查地址栏权限，或用本机 Chrome / Edge 打开本页。',
      NotFoundError: '没有可用摄像头。可改用鼠标跟随。',
      NotReadableError: '摄像头可能正被其他软件占用，请先关闭它们再重试。',
      SecurityError: '浏览器禁止访问设备，建议在 Chrome 或 Edge 中打开当前地址。',
    };
    return text[e?.name] || '摄像头暂时不可用，请检查隐私设置并重新开启。';
  }
  async function startDevice() {
    if (camera || booting) {
      stopDevice();
      return;
    }
    warn();
    if (!kit) {
      try {
        kit = await request('/api/face-kit');
      } catch {
        warn('无法联系面捕组件，请重启最新版工作室。');
        return;
      }
    }
    if (!kit.ready) {
      await setup();
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || !window.Worker || !window.createImageBitmap) {
      warn('这个浏览器不支持面捕。请用新版 Chrome 或 Edge 打开相同的本机地址。');
      return;
    }
    const run = ++requestId;
    booting = true;
    neutral.start();
    updateDevice();
    hint('正在载入本机识别引擎…');
    signal('准备识别');
    let worker;
    try {
      worker = new Worker('/ui/face-worker.js');
    } catch {
      stopDevice('面捕引擎载入失败，可重启工作室后再试。');
      return;
    }
    trackWorker = worker;
    const abort = () => {
      if (requestId === run) stopDevice('面捕计算中断。请重新开启，或换用桌面 Chrome / Edge。');
    };
    worker.onerror = abort;
    watchdog = setTimeout(abort, 30000);
    worker.onmessage = async ({ data }) => {
      if (requestId !== run) return;
      if (data.kind === 'error') {
        abort();
        return;
      }
      if (data.kind === 'ready') {
        clearTimeout(watchdog);
        hint('等待浏览器的摄像头授权…');
        try {
          const stream = await navigator.mediaDevices.getUserMedia({
            video: {
              width: { ideal: 640 },
              height: { ideal: 480 },
              facingMode: 'user',
              frameRate: { ideal: 30 },
            },
            audio: false,
          });
          if (run !== requestId || document.hidden) {
            stream.getTracks().forEach((t) => t.stop());
            if (run === requestId) stopDevice();
            return;
          }
          camera = stream;
          v.srcObject = stream;
          stream.getVideoTracks().forEach((t) => t.addEventListener('ended', onDrop, { once: true }));
          await v.play();
          if (run !== requestId) return;
          workerReady = true;
          booting = false;
          stamp = -1;
          lastInput = -1;
          updateDevice();
          hint('平视镜头，睁眼放松，轻轻合嘴。');
        } catch (e) {
          if (run === requestId) stopDevice(fail(e));
        }
      } else if (data.kind === 'sample') {
        clearTimeout(watchdog);
        busyFrame = false;
        const now = performance.now();
        if (receivedAt > 0) samplePeriod += 0.32 * (Math.min(860, now - receivedAt) - samplePeriod);
        receivedAt = now;
        const p = now - data.t > 1000 ? null : data.sample;
        if (!neutral.center) {
          if (neutral.feed(p)) {
            hint('校准完成。转头、眨眼、说话，嘴巴和肩膀会跟着你动。');
            warn();
          } else hint(neutral.note);
        }
        if (p) {
          lastSample = p;
          lastSeen = now;
        } else if (now - lastSeen > 300) lastSample = null;
      }
    };
    worker.postMessage({ kind: 'init' });
  }
  async function analyse(now) {
    if (
      !workerReady ||
      !camera ||
      busyFrame ||
      v.readyState < 2 ||
      v.currentTime === stamp ||
      now - lastInput < 31 ||
      document.hidden
    )
      return;
    busyFrame = true;
    lastInput = now;
    stamp = v.currentTime;
    const captureTime = performance.now();
    const run = requestId;
    try {
      const ratio = Math.min(1, 544 / Math.max(v.videoWidth, v.videoHeight));
      const frame = await createImageBitmap(v, {
        resizeWidth: Math.max(1, Math.round(v.videoWidth * ratio)),
        resizeHeight: Math.max(1, Math.round(v.videoHeight * ratio)),
      });
      if (requestId !== run || !trackWorker) {
        frame.close();
        return;
      }
      trackWorker.postMessage({ kind: 'frame', frame, t: captureTime }, [frame]);
      watchdog = setTimeout(() => {
        if (run === requestId) stopDevice('检测超时，摄像头已关闭。');
      }, 5500);
    } catch (e) {
      if (run === requestId) stopDevice(fail(e));
    }
  }
  function drive(now, time, dt) {
    let desired;
    const hasFace = stateNow(now);
    if (mode === 'camera') {
      desired = hasFace ? LumiFace.map(lastSample, neutral.center, settings) : LumiFace.idle;
    } else {
      desired = LumiFace.pointer(cut(target.x * settings.turn), cut(target.y * settings.turn));
      desired.ParamEyeLOpen = desired.ParamEyeROpen = 1 - Math.exp(-((((time % 4.39) - 2.75) / 0.083) ** 2));
      for (const item of scene.expressions?.[face]?.Parameters || []) desired[item.Id] = item.Value;
      if (vowel && now >= vowelUntil) {
        vowel = '';
        for (const el of all('[data-vowel]')) active(el, false);
      }
      if (vowel) {
        desired.ParamMouthOpenY = cut(
          { A: 0.89, I: 0.28, U: 0.36, E: 0.52, O: 0.69 }[vowel] * settings.open,
          0,
          1,
        );
        desired['ParamVoice' + vowel] = 0.95;
        desired.ParamMouthWidth = { A: 0.02, I: 0.62, U: -0.57, E: 0.38, O: -0.33 }[vowel];
        desired.ParamMouthPucker = 'OU'.includes(vowel) ? 0.85 : 0;
      }
      if (clip) {
        const at = (now - clip.at) * 0.001;
        if (at > clip.data.Meta.Duration) {
          clip = null;
          $('move').textContent = '播放动作';
        } else {
          const w = ease(at, 0, 0.16) * ease(clip.data.Meta.Duration - at, 0, 0.22);
          for (const c of clip.data.Curves) {
            if (!/Param(Angle|Arm|Hand|Body|Wrist|Digit|Fan|Relax|Eye|Mouth|Voice|Cheek|Brow)/.test(c.Id))
              continue;
            const a = desired[c.Id] ?? painter.rig.index[c.Id]?.initial ?? 0;
            desired[c.Id] = a + (atTime(c, at) - a) * w;
          }
        }
      }
    }
    const values = engine.step(desired, dt, settings.soft, settings.air, settings.breath, time);
    if (mode === 'mouse' && clip)
      for (const c of clip.data.Curves) {
        if (/^ParamHand[LR]$/.test(c.Id)) values[c.Id] = atTime(c, (now - clip.at) * 0.001);
      }
    return LumiFace.constrain(values, scene.parameters);
  }
  function resetIntro() {
    if (intro === null) return;
    intro = null;
    partOfIntro = false;
    canvas.style.opacity = '1';
    paintSet();
    $('intro').textContent = '播放拆件开场';
  }
  function runIntro(now = performance.now()) {
    if (intro !== null) resetIntro();
    intro = now;
    clip = null;
    $('move').textContent = '播放动作';
    $('intro').textContent = '结束开场';
  }
  function drawMoment(next, view, t) {
    const w = raw.width,
      h = raw.height;
    let values = next,
      place = view,
      project = null;
    if (t !== null && t < 6.45) {
      const a = AtelierOpening.compose(scene, w, h, Math.min(5.78, t));
      const blend = ease(t, 5.75, 6.45),
        alpha = a.opacity;
      if (alpha < 1) {
        paintSet();
        bg.save();
        bg.globalAlpha = 1 - alpha * alpha;
        bg.drawImage(original, a.view.x, a.view.y, scene.width * a.view.scale, scene.height * a.view.scale);
        bg.restore();
      } else if (canvas.style.opacity !== '1') paintSet();
      canvas.style.opacity = String(alpha);
      if (t <= 5.75) {
        values = a.values;
        place = a.view;
        project = a.project;
      } else {
        values = {};
        place = {};
        for (const p of scene.parameters) {
          const old = a.values[p.id] ?? p.initial;
          values[p.id] = old + ((next[p.id] ?? p.initial) - old) * blend;
        }
        for (const k of ['scale', 'x', 'y']) place[k] = a.view[k] + (view[k] - a.view[k]) * blend;
      }
    } else if (canvas.style.opacity !== '1') {
      canvas.style.opacity = '1';
      paintSet();
    }
    painter.draw(values, place, project);
    return values;
  }
  function perform(now, dt) {
    const time = now * 0.001;
    const next = drive(now, time, dt),
      dest = lens();
    if (!view) view = { ...dest };
    for (const k of ['scale', 'x', 'y']) view[k] += (dest[k] - view[k]) * (1 - Math.exp(-dt / 0.105));
    if (intro !== null && now - intro >= 6450) resetIntro();
    const t = intro === null ? null : Math.max(0, (now - intro) / 1000);
    partOfIntro = t !== null;
    const values = drawMoment(next, view, t);
    last = values;
    if (capture) capture.moment = { values: { ...next }, view: { ...view }, theme };
    if (now - lastLabel > 42) {
      showReadings(values);
      paintOverlay(values);
      lastLabel = now;
      if (partOfIntro) signal('拆件开场');
      else if (mode === 'mouse') signal(clip ? '预设动作' : '鼠标跟随');
      else if (camera) {
        if (!neutral.center) signal('校准中');
        else if (stateNow(now)) signal('面捕中', 'live');
        else signal('请回到镜头前', 'missing');
      }
      if (!capture) $('record').disabled = ending || pendingMic || (mode === 'camera' && !stateNow(now));
    }
    if (capture) onCaptureFrame(now);
  }
  let lastRate = 0,
    rendered = 0;
  function loop(now) {
    if (!enabled) return;
    const dt = Math.min(0.11, Math.max(0.001, (now - prev) / 1000 || 0.016));
    prev = now;
    if (!document.hidden && !bakeTask) {
      if (camera) analyse(performance.now());
      if (!lastRate || now - lastRate > 3400) {
        rendered = 0;
        lastRate = now;
      } else if (now - lastRate >= 1300) {
        const hz = Math.round((1000 * rendered) / (now - lastRate));
        $('sampling').textContent = '· 预览 ' + hz + ' 帧/秒';
        $('sampling').dataset.low = String(hz < 17);
        lastRate = now;
        rendered = 0;
      }
      rendered++;
      try {
        perform(now, dt);
      } catch (e) {
        enabled = false;
        stopDevice();
        warn('当前预览已暂停，请刷新后重试。');
        signal('绘制暂停');
        return;
      }
    }
    requestAnimationFrame(loop);
  }

  // Keep a standalone mic take on explicit opt-in. Under load, a browser may
  // drop the tail of a mixed recording while the animation clock keeps going.
  function voiceTake(stream) {
    if (!stream) return null;
    const mimeType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find((v) =>
      MediaRecorder.isTypeSupported(v),
    );
    if (!mimeType) return null;
    try {
      const rec = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 128000 });
      const chunks = [];
      let finish;
      const done = new Promise((resolve) => {
        finish = resolve;
      });
      rec.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      rec.onerror = () => finish(null);
      rec.onstop = () => finish(chunks.length ? new Blob(chunks, { type: rec.mimeType }) : null);
      rec.start(480);
      return () => {
        if (rec.state !== 'inactive') rec.stop();
        const timer = setTimeout(() => finish(null), 2000);
        return done.finally(() => clearTimeout(timer));
      };
    } catch {
      return null;
    }
  }
  let takeSerial = 0,
    pendingMic = false;
  const recordLabel = $('record').querySelector('span');
  const disabledDuringTake = [
    'ratio',
    'still',
    'recenter',
    'intro',
    'camera',
    'mouse',
    'mirror',
    'display',
    'move',
  ];
  const endStream = (stream) => stream?.getTracks().forEach((t) => t.stop());
  function options() {
    if (capture) {
      endTake();
      return;
    }
    if (bakeTask) return;
    if (!LumiTake.format()) {
      notice('当前浏览器不支持画布录制。请使用桌面 Chrome 或 Edge。');
      return;
    }
    if (mode === 'camera' && !stateNow()) {
      notice('请先完成正视校准。');
      return;
    }
    $('spoken').checked = false;
    $('guide').checked = mode === 'camera';
    $('opening').checked = false;
    $('overlay').checked = overlay;
    $('summary').textContent =
      (mode === 'camera' ? '实时面捕' : '鼠标排练') +
      '  ·  ' +
      surface.width +
      ' × ' +
      surface.height +
      '  ·  3 秒倒计时';
    show('options', true);
    show('result', false);
    $('take').showModal();
  }
  function review() {
    if (!lastFile) return;
    show('options', false);
    show('result', true);
    $('takeMeta').textContent = lastFile.caption;
    $('preview').src = lastFile.href;
    $('saveVideo').href = lastFile.href;
    $('saveVideo').download = lastFile.name + '.' + lastFile.ext;
    $('saveTrack').disabled = !lastFile.tape.samples.length;
    $('smooth').disabled = !LumiVideo.supported || !lastFile.replay.frames.length;
    show('saveSmooth', !!lastFile.smooth);
    show('saveVoice', !!lastFile.soundURL);
    if (lastFile.soundURL) {
      $('saveVoice').href = lastFile.soundURL;
      const kind = lastFile.voice.type;
      $('saveVoice').download =
        lastFile.name + '_voice.' + (kind.includes('mp4') ? 'm4a' : kind.includes('ogg') ? 'ogg' : 'webm');
    }
    const rate = lastFile.replay.frames.length / lastFile.length;
    $('exportStatus').textContent = lastFile.smooth
      ? '逐帧版已准备好。'
      : !LumiVideo.supported
        ? '此浏览器缺少逐帧编码能力，请保留原片。'
        : (rate < 12 ? '本次采样较慢。建议用前台 Chrome 或 Edge 再录一次。' : '') +
          '逐帧版会按动作轨重绘，无法恢复漏采的动作。导出时会关闭摄像头。';
    if (!$('take').open) $('take').showModal();
  }
  function clearPrompt() {
    $('cue').textContent = '';
    show('cue', false);
  }
  function prompt(s) {
    if ($('cue').textContent !== s) $('cue').textContent = s;
    show('cue', !!s);
  }
  function release(take) {
    endStream(take.stream);
    endStream(take.mic);
    if (take.oldOverlay !== undefined) setOverlay(take.oldOverlay);
    for (const id of disabledDuringTake) $(id).disabled = false;
    ending = false;
    recordLabel.textContent = '录制角色';
    clearPrompt();
    resetIntro();
    updateDevice();
  }
  function endTake(note = '') {
    const q = capture;
    if (!q) return;
    capture = null;
    q.notice = note;
    clearTimeout(q.endTimer);
    if (q.rec && q.rec.state !== 'inactive') {
      ending = true;
      q.length = Math.max(0.001, Math.min(60, (performance.now() - q.started) / 1000));
      q.sound = q.closeVoice?.();
      q.rec.stop();
      recordLabel.textContent = '正在保存…';
      $('record').disabled = true;
      endStream(q.mic);
      clearPrompt();
    } else {
      release(q);
      if (note) notice(note);
    }
  }
  function launchTake(q, now) {
    if (mode === 'camera' && !stateNow(now)) {
      endTake('镜头里没有检测到人脸，已取消录制。');
      return;
    }
    // Keep the real-time encoder below 30 frames/s. Replay retains the full
    // performance and renders a fixed 60 fps timeline after the take.
    const stream = surface.captureStream(30);
    q.stream = stream;
    if (q.mic) for (const a of q.mic.getAudioTracks()) stream.addTrack(a);
    let mime = LumiTake.format();
    if (!q.mic && mime.endsWith(',opus')) mime = mime.slice(0, -5);
    q.rec = new MediaRecorder(stream, {
      mimeType: mime,
      videoBitsPerSecond: 6200000,
      audioBitsPerSecond: 128000,
    });
    q.started = now;
    q.tape = new LumiTake.MotionTape(scene);
    q.chunks = [];
    q.replay = new LumiTake.Replay(scene, surface.width, surface.height, overlay, q.intro);
    q.rec.ondataavailable = (evt) => {
      if (evt.data.size) q.chunks.push(evt.data);
    };
    q.rec.onerror = () => {
      q.problem = true;
      if (capture === q) endTake();
      notice('编码中断。请尝试较短的录制，或在 Chrome 中重试。');
    };
    q.rec.onstop = async () => {
      if (capture === q) {
        capture = null;
        ending = true;
        q.length = (performance.now() - q.started) * 0.001;
        q.sound = q.closeVoice?.();
        clearTimeout(q.endTimer);
        endStream(q.mic);
      }
      const voice = await q.sound;
      release(q);
      if (!q.chunks.length || q.problem || q.length < 0.18) {
        notice('这次录制过短或编码失败，前一份录像仍可查看。');
        return;
      }
      const blob = new Blob(q.chunks, { type: q.rec.mimeType });

      const limit = q.guide ? (q.intro ? 18.45 : 12) : 60;
      q.length = Math.min(q.length, limit);
      if (!q.tape.samples.length) {
        notice('没有采到可用姿态，请重录。');
        return;
      }
      if (lastFile)
        for (const path of [lastFile.href, lastFile.smooth, lastFile.soundURL])
          if (path) URL.revokeObjectURL(path);
      lastFile = {
        blob,
        voice,
        soundURL: voice ? URL.createObjectURL(voice) : null,
        withMic: !!q.mic,
        replay: q.replay,
        href: URL.createObjectURL(blob),
        ext: blob.type.includes('mp4') ? 'mp4' : 'webm',
        tape: q.tape,
        length: q.length,
        name: tag + '_' + (q.camera ? 'face' : 'pointer') + '_' + Date.now(),
        caption:
          (q.camera ? '摄像头驱动' : '鼠标排练') +
          (q.intro ? ' · 含拆件开场' : '') +
          ' · ' +
          q.length.toFixed(1) +
          ' 秒 · ' +
          (q.mic ? '含麦克风' : '无声') +
          (q.notice ? ' · ' + q.notice : ''),
      };
      show('takeList', true);
      if (!document.hidden) review();
    };
    q.rec.start(700);
    q.closeVoice = voiceTake(q.mic);
    q.endTimer = setTimeout(
      () => {
        if (capture === q) endTake();
      },
      q.guide ? (q.intro ? 18450 : 12000) : 60000,
    );
  }
  function onCaptureFrame(now) {
    const q = capture;
    if (!q) return;
    if (!q.rec) {
      const remaining = q.due - now;
      if (remaining > 0) {
        const number = Math.ceil(remaining / 1000);
        recordLabel.textContent = '取消  ' + number;
        prompt('准备录制    ' + number);
        if (q.intro && remaining < 155 && intro === null) runIntro(q.due);
        return;
      }
      if (q.intro && intro === null) runIntro(now);
      try {
        launchTake(q, now);
      } catch {
        endTake('无法启动编码器，请用新版 Chrome 或 Edge。');
        return;
      }
      if (capture !== q) return;
    }
    const t = (now - q.started) / 1000,
      driven = t - (q.intro ? 6.45 : 0);
    const end = q.guide ? 12 + (q.intro ? 6.45 : 0) : 60;
    recordLabel.textContent = '停止  ' + String(Math.floor(t)).padStart(2, '0') + ' s';
    if (q.camera && !stateNow(now)) {
      if (now - lastSeen > 2300) {
        endTake('跟踪中断，已保存前段');
        return;
      }
      prompt('请回到镜头前');
    } else if (driven < 0) prompt('拆件开场 · ' + Math.ceil(-driven) + ' 秒后接管');
    else if (q.guide) prompt(LumiTake.guide(driven));
    else prompt('');
    if (q.nextPaint === undefined || t >= q.nextPaint - 0.001) {
      composite();
      q.nextPaint = Math.max((q.nextPaint ?? 0) + 1 / 30, t + 0.018);
    }
    q.tape.add(t, last);
    q.replay.add(t, q.moment.values, q.moment.view, q.moment.theme);
    if (t >= end) endTake();
  }
  async function startTake() {
    if (capture || ending || pendingMic) return;
    const micWanted = $('spoken').checked,
      serial = ++takeSerial;
    const q = {
      camera: mode === 'camera',
      guide: $('guide').checked,
      intro: $('opening').checked,
      oldOverlay: overlay,
    };
    $('take').close();
    resetIntro();
    pendingMic = true;
    $('record').disabled = true;
    try {
      if (micWanted) {
        notice('等待麦克风权限…', 2600);
        q.mic = await navigator.mediaDevices.getUserMedia({ video: false, audio: true });
        if (document.hidden || serial !== takeSerial) {
          endStream(q.mic);
          return;
        }
      }
      if ((q.camera && !stateNow()) || q.camera !== (mode === 'camera')) {
        endStream(q.mic);
        notice('状态已变化，请重新开始。');
        return;
      }
      q.due = performance.now() + 3000;
      setOverlay($('overlay').checked);
      capture = q;
      for (const id of disabledDuringTake) $(id).disabled = true;
      clearTimeout(timer);
      show('message', false);
      setSolo(false);
    } catch {
      endStream(q.mic);
      notice('麦克风未启用。可以取消勾选后录制无声片段。');
    } finally {
      pendingMic = false;
      updateDevice();
      if (capture) $('record').disabled = false;
    }
  }
  async function smoothExport() {
    if (bakeTask) {
      bakeTask.cancelled = true;
      return;
    }
    const file = lastFile;
    if (!file || !file.replay.frames.length) return;
    const flag = { cancelled: false },
      replay = file.replay;
    const old = { theme, portrait, overlay, zoom };
    bakeTask = flag;
    $('again').disabled = true;
    $('smooth').textContent = '取消导出';
    if (camera || booting) stopDevice();
    lastRate = 0;
    $('record').disabled = true;
    $('desk').inert = true;
    $('preview').pause();
    const status = $('exportStatus');
    status.textContent = '准备本机音轨…';
    try {
      const samples = Math.max(1, Math.round(file.length * 48000));
      const audio = new AudioBuffer({ length: samples, numberOfChannels: 1, sampleRate: 48000 });
      let audioWarning = '';
      if (file.withMic) {
        const ac = new OfflineAudioContext(1, samples, 48000);
        let sound;
        for (const src of [file.voice, file.blob]) {
          if (!src) continue;
          try {
            const decoded = await ac.decodeAudioData(await src.arrayBuffer());
            if (!sound || decoded.duration > sound.duration) sound = decoded;
            if (sound.duration >= file.length - 0.12) break;
          } catch {}
        }
        if (!sound) throw Error('无法解码声音，请保留原片。');
        if (sound.duration < file.length - 0.18)
          audioWarning =
            ' 声音短了 ' + (file.length - sound.duration).toFixed(1) + ' 秒，请核对尾音并在前台重录。';
        const mono = audio.getChannelData(0);
        for (let i = 0; i < sound.numberOfChannels; i++) {
          const channel = sound.getChannelData(i);
          for (let j = 0; j < Math.min(samples, channel.length); j++)
            mono[j] += channel[j] / sound.numberOfChannels;
        }
      }
      portrait = replay.width < replay.height;
      theme = replay.frames[0].theme;
      resetIntro();
      frameSize();
      setOverlay(replay.overlay);
      const blob = await LumiVideo.encode(
        surface,
        audio,
        (t, i, n) => {
          const key = replay.at(t);
          if (theme !== key.theme) {
            theme = key.theme;
            paintSet();
          }
          const values = drawMoment(key.values, key.view, replay.opening ? t : null);
          paintOverlay(values);
          composite();
          if (i % 9 === 0 || i + 1 === n)
            status.textContent = '逐帧生成中　' + (i + 1) + ' / ' + n + '　·　60 fps';
        },
        flag,
      );
      if (flag.cancelled) return;
      if (file.smooth) URL.revokeObjectURL(file.smooth);
      file.smooth = URL.createObjectURL(blob);
      $('saveSmooth').href = file.smooth;
      $('saveSmooth').download = file.name + '_60fps.webm';
      show('saveSmooth', true);
      status.textContent =
        '已重绘 ' + Math.ceil(audio.duration * 60) + ' 帧。请保存 60 帧版。' + audioWarning;
      $('preview').src = file.smooth;
    } catch (e) {
      status.textContent = flag.cancelled
        ? '已取消，原片仍可保存。'
        : '未能逐帧导出。原片和动作轨仍可下载。' + (e.message || '').slice(0, 60);
    } finally {
      theme = old.theme;
      portrait = old.portrait;
      zoom = old.zoom;
      frameSize();
      setOverlay(old.overlay);
      canvas.style.opacity = '1';
      bakeTask = null;
      $('again').disabled = false;
      $('desk').inert = false;
      $('smooth').textContent = '逐帧导出 60 fps';
      updateDevice();
    }
  }
  function setSolo(value) {
    document.body.classList.toggle('solo', value);
    const label = value ? '显示控制区' : '隐藏控制区';
    $('solo').setAttribute('aria-label', label);
    $('solo').title = label + '（F）';
  }
  function follow(e) {
    if (mode !== 'mouse' || !enabled) return;
    const rect = canvas.getBoundingClientRect();
    target = {
      x: cut(((e.clientX - rect.left) / rect.width) * 2 - 1),
      y: cut(1 - ((e.clientY - rect.top) / rect.height) * 2),
    };
  }
  function events() {
    canvas.addEventListener('pointermove', follow);
    canvas.addEventListener('pointerdown', follow);
    canvas.addEventListener('pointerleave', () => {
      target = { x: 0, y: 0 };
    });
    listen('camera', () => switchMode(true));
    listen('mouse', () => switchMode(false));
    listen('startCam', startDevice);
    listen('recenter', () => {
      neutral.start();
      lastSample = null;
      lastSeen = 0;
      hint(neutral.note);
      updateDevice();
    });
    $('mirror').onchange = () => {
      settings.mirror = $('mirror').checked;
    };
    listen('display', () => setOverlay(!overlay));
    listen('move', () => {
      clip = clip ? null : { data: scene.motions[$('gesture').value], at: performance.now() };
      $('move').textContent = clip ? '停止动作' : '播放动作';
    });
    listen('intro', () => {
      if (intro === null) runIntro();
      else resetIntro();
    });
    listen('reset', () => {
      for (const el of all('[data-setting]')) {
        el.value = 100;
        el.oninput();
      }
      if (!capture) {
        face = '';
        clip = null;
        target = { x: 0, y: 0 };
        for (const el of all('[data-face]')) active(el, !el.dataset.face);
        $('move').textContent = '播放动作';
      }
    });
    for (const el of all('[data-frame]'))
      el.onclick = () => {
        zoom = el.dataset.frame;
        for (const b of all('[data-frame]')) active(b, b === el);
      };
    for (const el of all('[data-bg]'))
      el.onclick = () => {
        theme = el.dataset.bg;
        paintSet();
        for (const b of all('[data-bg]')) active(b, b === el);
      };
    listen('ratio', () => {
      if (!capture && enabled) {
        resetIntro();
        portrait = !portrait;
        frameSize();
      }
    });
    listen('solo', () => setSolo(!document.body.classList.contains('solo')));
    listen('still', () => {
      if (!enabled || bakeTask || capture) return;
      perform(performance.now(), 0.001);
      composite();
      surface.toBlob((x) => {
        if (x) download(x, tag + '_stage.png');
      });
    });
    listen('record', options);
    listen('startTake', startTake);
    listen('smooth', smoothExport);
    listen('takeList', review);
    listen('again', () => {
      $('take').close();
      options();
    });
    $('take').addEventListener('close', () => {
      if (bakeTask) bakeTask.cancelled = true;
      $('preview').pause();
    });
    listen('saveTrack', () => {
      if (lastFile) {
        const data = lastFile.tape.build(lastFile.length);
        download(
          new Blob([JSON.stringify(data)], { type: 'application/json' }),
          lastFile.name + '.motion3.json',
        );
      }
    });
    for (const id of ['back', 'toExport'])
      $(id).addEventListener('click', (e) => {
        if (capture || ending || bakeTask) {
          e.preventDefault();
          endTake('返回前请保存录像');
        }
      });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        ++takeSerial;
        stopDevice();
        if (mode === 'camera') hint('切换页面后已关闭摄像头。回来时请重新开启。');
      } else {
        prev = 0;
        lastRate = 0;
      }
    });
    addEventListener('pagehide', () => {
      ++takeSerial;
      stopDevice();
    });
    addEventListener('keydown', (e) => {
      if (
        e.altKey ||
        e.ctrlKey ||
        e.metaKey ||
        e.repeat ||
        $('take').open ||
        e.target.matches('select,input')
      )
        return;
      if (e.key === 'Escape') {
        if (document.body.classList.contains('solo')) setSolo(false);
        else if (capture) endTake();
        else if (camera || booting) stopDevice();
        else resetIntro();
      }
      if (e.key.toLowerCase() === 'f') $('solo').click();
      if (e.key.toLowerCase() === 'r') $('record').click();
      if (mode === 'mouse' && 'aiueo'.includes(e.key.toLowerCase()))
        all('[data-vowel]')
          .find((el) => el.textContent === e.key.toUpperCase())
          ?.click();
    });
    canvas.addEventListener('webglcontextlost', (e) => {
      e.preventDefault();
      enabled = false;
      stopDevice('显卡环境已重置，请刷新后再试。');
    });
  }
  async function main() {
    try {
      if (!valid) throw Error('请先选择一个已经绑定的模型。');
      job = await request(url);
      if (!job?.generation || job.status !== 'done') throw Error('立绘还没有完成绑定，请回编辑器继续。');
      const ver = url + '/v' + job.generation;
      tag = job.report?.folder || 'LumiMotion';
      scene = await request(ver + '/scene');
      const images = await Promise.all(scene.textures.map((t) => imageOf(ver + '/texture/' + t)));
      original = await imageOf(url + '/portrait.png');
      painter = new Painter(canvas, scene, images);
      kit = await request('/api/face-kit').catch(() => null);
      $('project').textContent = job.title;
      document.title = '面捕台 · ' + job.title;
      poseControls();
      rangeControls();
      frameSize();
      events();
      enabled = true;
      $('desk').inert = false;
      show('busy', false);
      if (!painter.gl) warn('当前浏览器为简化预览，建议在支持 WebGL 的桌面浏览器中打开。');
      updateDevice();
      requestAnimationFrame(loop);
    } catch (e) {
      $('busy').querySelector('b').textContent = '还不能进入面捕台';
      $('busy').querySelector('small').textContent = e.message;
      const a = document.createElement('a');
      a.href = '/';
      a.textContent = '打开 Studio 编辑器';
      $('busy').append(a);
      signal('等待模型');
    }
  }
  main();
})();
