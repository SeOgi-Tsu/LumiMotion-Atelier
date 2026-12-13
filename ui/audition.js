/* Rehearse against the generated meshes. Browser-only sound, no audio POST,
   recording permission or remote assets. The editor and the programme view
   share one WebGL context, including on 4K texture atlases. */
'use strict';
(() => {
  const pane = $('audition'),
    video = $('avCanvas'),
    ctx = video.getContext('2d', { alpha: false });
  const wave = $('avWaveform'),
    seek = $('avSeek'),
    layer = $('draw'),
    label = $('avLabel');
  const easy = VoiceStage.ease;
  const captions = [
    [0.14, 2.55, '晚上好呀，听得到我说话吗？'],
    [2.73, 4.2, '让我再靠近一点。'],
    [4.35, 5.46, '这样呢？'],
    [5.64, 7.91, '好啦，欢迎来到我的直播间！'],
    [7.99, 10.13, '今天也请多多关照啦。'],
  ];
  const backdrops = { sakura: '/ui/media/sakura.jpg', swan: '/ui/media/swan.jpg' };
  const colours = { sky: '#283467', green: '#00ff00', cream: '#f0eae5' };
  let storedVoice = null,
    initialRoom = null;
  let lastView = '',
    snapshot = false,
    freshBadges = true,
    layerWasHidden = false,
    stable = '';
  let room = 'sakura',
    back = null,
    cached = {},
    localImage = null;
  let ac,
    source = null,
    buffer = null,
    track = null,
    script = true,
    userFile = '',
    hold = 0,
    begin = 0;
  let shot = 'talk',
    auto = true,
    amount = 1,
    work = 0,
    frameID = 0,
    rest = 0,
    fade = 0;
  let originalState = null,
    browsing = false,
    previousValues = null,
    restorePlay = false,
    activeId = '';
  let clipFile = null,
    task = null;
  let recording = false,
    messageTimer = 0,
    stamp = 0,
    tokenRoom = 0;
  const clock = (x) =>
    String(Math.floor(x / 60)).padStart(2, '0') + ':' + String(Math.floor(x % 60)).padStart(2, '0');
  function notice(text, seconds = 3.5) {
    clearTimeout(messageTimer);
    $('avMessage').textContent = text;
    if (seconds > 0) messageTimer = setTimeout(() => ($('avMessage').textContent = ''), seconds * 1000);
  }
  function saveAs(data, filename) {
    const url = URL.createObjectURL(data),
      anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  function filename(ext) {
    return (job.report?.folder || 'Lumi') + '_' + ext;
  }
  function audioContext() {
    ac ||= new AudioContext({ sampleRate: 24000 });
    return ac;
  }
  function position() {
    return source ? clamp(ac.currentTime - begin, 0, track.duration) : hold;
  }
  function controls() {
    $('avPlay').innerHTML = ic(source ? 'pause' : 'play');
    $('avPlay').setAttribute('aria-label', source ? '暂停试音' : '播放试音');
    for (const id of ['avSeek', 'avPlay', 'avVoice', 'avReset', 'avMotion', 'avLocal', 'avRoom']) {
      $(id).disabled =
        recording || browsing || (!track && !['avVoice', 'avReset', 'avRoom', 'avLocal'].includes(id));
    }
    $('avSave').hidden = !clipFile || clipFile.id !== activeId || recording;
    $('avRecord').disabled = !track || browsing;
    for (const el of all('[data-shot],#avGain,#avGesture,#avShot')) el.disabled = recording;
    $('avRecord').classList.toggle('recording', recording);
    $('avRecord').querySelector('span').textContent = recording ? '取消导出' : '导出视频';
    const intro = shot === 'intro';
    $('avReset').hidden = intro || (script && !!buffer);
    for (const id of ['avVoice', 'avMotion', 'avGesture', 'avGain']) if (intro) $(id).disabled = true;
    $('avPlay').setAttribute('aria-label', source ? '暂停' : intro ? '播放拆件开场' : '播放试音');
    pane.classList.toggle('inIntro', intro);
    seek.setAttribute('aria-label', intro ? '开场进度' : '台词进度');
  }
  function halt(reset = false) {
    hold = reset ? 0 : position();
    if (source) {
      source.onended = null;
      source.stop();
      source.disconnect();
      source = null;
    }
    controls();
  }
  async function playClip(fromZero = false) {
    if (!buffer || !pane.open) return;
    const now = work;
    if (fromZero) halt(true);
    fade = performance.now();
    await audioContext().resume();
    if (now !== work || !pane.open || source || !buffer) return;
    if (hold >= track.duration - 0.025) hold = 0;
    source = ac.createBufferSource();
    source.buffer = buffer;
    source.connect(ac.destination);

    begin = ac.currentTime - hold;
    source.onended = () => {
      if (!source) return;
      hold = track.duration;
      source.disconnect();
      source = null;
      fade = performance.now();

      controls();
    };
    source.start(0, hold);
    controls();
  }
  async function toggleAudio() {
    if (!track || browsing || recording) return;
    try {
      if (source) halt();
      else await playClip();
    } catch {
      halt();
      notice('未能播放，请检查浏览器的声音权限。');
    }
  }
  async function loadSound(file) {
    if (recording) return;
    const current = ++work;
    halt(true);
    browsing = true;
    controls();
    try {
      if (file && file.size > 56 * 1024 * 1024) throw Error('请选取小于 56 MB 的人声片段。');
      const context = audioContext();
      if (file) await context.resume();
      const bytes = file
        ? await file.arrayBuffer()
        : await (await fetch('/ui/media/greeting.mp3')).arrayBuffer();
      const decoded = await context.decodeAudioData(bytes);
      if (!pane.open || work !== current) return;
      const next = VoiceStage.analyse(decoded);
      buffer = decoded;
      track = next;
      script = !file;
      userFile = file?.name || '本地合成示范台词';
      hold = 0;
      stamp = 0;
      label.textContent = userFile;
      if (file) notice('录音已在本机分析，点击播放试听。');
    } catch (error) {
      if (current === work)
        notice(error instanceof DOMException ? '无法解码，请换用 WAV 或 MP3 录音。' : error.message, 5);
    } finally {
      if (current === work) {
        browsing = false;
        controls();
      }
    }
  }
  async function imageFor(key, local = null) {
    const requestId = ++tokenRoom;
    try {
      let img = null;
      if (local) {
        if (
          local.size > 30 * 1024 * 1024 ||
          !['image/jpeg', 'image/png', 'image/webp'].includes(local.type)
        )
          throw Error('请选择 30 MB 以内的 JPG、PNG 或 WebP 图片。');
        const ref = URL.createObjectURL(local);
        try {
          img = new Image();
          img.src = ref;
          await img.decode();
        } finally {
          URL.revokeObjectURL(ref);
        }
        if (!img.naturalWidth || img.naturalWidth * img.naturalHeight > 32000000)
          throw Error('请使用小于 3200 万像素的背景图。');
      } else if (backdrops[key]) {
        img = cached[key] || new Image();
        if (!img.src) img.src = backdrops[key];
        await img.decode();
        cached[key] = img;
      } else if (key === 'custom') img = localImage;
      if (requestId !== tokenRoom || !pane.open || recording) return;
      back = img;
      room = key;
      lastView = '';
      freshBadges = true;
      stable = '';
      if (local) localImage = img;
      $('avRoom').value = key;
      document.querySelector('.avSwatch').style.background = backdrops[key]
        ? 'center / cover url("' + backdrops[key] + '")'
        : colours[key] || '#adb8d4';
    } catch (e) {
      if (requestId === tokenRoom) {
        $('avRoom').value = room;
        notice(e instanceof DOMException ? '背景图不可用。' : e.message);
      }
    }
  }
  function poster(image, x, y, w, h) {
    const s = Math.max(w / image.naturalWidth, h / image.naturalHeight);
    const a = s * image.naturalWidth,
      b = s * image.naturalHeight;
    ctx.drawImage(image, x + (w - a) * 0.5, y + (h - b) * 0.5, a, b);
  }
  function drawSet(w, h, t = 0) {
    if (room === 'sky') {
      AtelierOpening.stage(ctx, w, h, t);
      return;
    }
    if (back) poster(back, 0, 0, w, h);
    else {
      ctx.fillStyle = colours[room] || '#211d28';
      ctx.fillRect(0, 0, w, h);
    }
    if (backdrops[room]) {
      ctx.fillStyle = room === 'swan' ? '#130d2214' : '#15111e21';
      ctx.fillRect(0, 0, w, h);
    }
  }
  function makeView(mode, w, h, t) {
    let m = scene.landmarks,
      d = m.distance,
      top = m.head_top,
      cx = m.center;
    const eye = (m.left.y + m.right.y) / 2;
    if (mode === 'full') return fit(scene, w, h, 'all');
    let crop = Math.min(scene.height, Math.max(eye + 2.36 * d, top + 4.28 * d), top + 6.65 * d);
    // Preserve the full chin on an unusual, tight upper-body crop.
    crop = Math.max(crop, Math.min(scene.height, m.jaw + 0.65 * d));
    let scale = Math.min((0.945 * h) / Math.max(1, crop - top), w / (mode === 'compare' ? 8.1 : 4.1) / d);
    if (mode === 'compare') {
      scale *= 0.875;
      if (scene.authored && scene.motions.Wave) scale = Math.min(scale, (w * 0.242) / (cx + 1.03 * d));
      // Keep an upright palm inside each half, including at the wave apex.
      for (const part of scene.layers) {
        if (part.role !== 'hand' || !part.details?.raised) continue;
        const [x, , wide] = part.bounds;
        scale = Math.min(
          scale,
          (w * 0.242) / Math.max(d, Math.abs(x - cx) + 0.44 * d, Math.abs(x + wide - cx) + 0.44 * d),
        );
      }
    }
    if (mode === 'pip') {
      scale *= 0.483;
      const x = w * 0.842 - cx * scale;
      return { x, y: h - (crop + 0.025 * d) * scale, scale };
    }
    const push = auto && script && mode === 'talk' ? easy(t, 2.78, 4.35) * easy(t, 6.49, 5.48) : 0;
    const zoom = 1 + push * 0.396;
    const referenceY = (eye - top) * scale + 0.051 * h;
    const y = referenceY * (1 - push) + push * h * 0.463 - eye * scale * zoom;
    return { x: w * (mode === 'compare' ? 0.75 : 0.5) - cx * scale * zoom, y, scale: scale * zoom };
  }

  function badge(text, x, y, w) {
    ctx.font = '500 ' + Math.round(w * 0.0126) + 'px "Microsoft YaHei UI",sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const width = ctx.measureText(text).width + 0.036 * w;
    ctx.fillStyle = '#1b1423bc';
    ctx.beginPath();
    ctx.roundRect(x - width * 0.5, y - 0.014 * w, width, 0.028 * w, 0.014 * w);
    ctx.fill();
    ctx.fillStyle = '#fff8f1';
    ctx.fillText(text, x, y);
  }
  function grab(w, h) {
    if (!snapshot) return;
    snapshot = false;
    const file = filename(shot === 'intro' ? 'opening.png' : 'frame.png');
    video.toBlob((x) => {
      if (x) saveAs(x, file);
    }, 'image/png');
  }
  function introFrame(t, w, h) {
    const { values, view, project, opacity } = AtelierOpening.compose(scene, w, h, t);
    const flat = recording || snapshot;
    drawSet(w, h, t);
    layer.style.clipPath = '';
    const plate = $('source');
    const a = plate.naturalWidth ? opacity : 1;
    if (a < 1 && plate.naturalWidth) {
      ctx.save();
      ctx.globalAlpha = clamp(1 - a * a);
      ctx.drawImage(plate, view.x, view.y, scene.width * view.scale, scene.height * view.scale);
      ctx.restore();
    }
    layer.style.opacity = flat ? '0' : String(a);
    if (a > 0) {
      painter.draw(values, view, project);
      if (flat) {
        ctx.save();
        ctx.globalAlpha = a;
        ctx.drawImage(layer, 0, 0, w, h);
        ctx.restore();
      }
    }
    if (flat && !recording) layer.style.opacity = '0';
    lastView = '';
    grab(w, h);
  }
  function programme(t, now) {
    const w = video.width,
      h = video.height;
    if (layer.width !== w || layer.height !== h) {
      layer.width = w;
      layer.height = h;
    }
    if (shot === 'intro') {
      introFrame(t, w, h);
      return;
    }
    layer.style.opacity = '';
    const idling = !recording && !source && !browsing && (!hold || hold >= track?.duration);
    let params;
    if (idling || !track) {
      const span = scene.motions.Idle.Meta.Duration;
      params = pose(scene.motions.Idle, ((now - rest) / 1000) % span);
      if (hold > 0 && track) t = track.duration;
    } else params = VoiceStage.perform(scene, track, t, amount, auto, script);
    if (previousValues && fade) {
      const f = easy(now, fade, fade + 162);
      if (f < 1) {
        for (const p of scene.parameters) {
          const a = previousValues[p.id] ?? p.initial,
            b = params[p.id] ?? p.initial;
          params[p.id] = a + (b - a) * f;
        }
      } else fade = 0;
    }
    previousValues = params;
    const v = makeView(shot, w, h, t),
      key = room + ' ' + shot + ' ' + w;
    const split = shot === 'compare';
    const flat = recording || snapshot;
    // Stacked canvases keep playback on the GPU. Copy the live WebGL plane
    // into the 2D output only while capturing pixels for a file.
    if (lastView !== key || flat) {
      freshBadges = true;
      drawSet(w, h);
      if (split) {
        ctx.fillStyle = '#f3efea';
        ctx.fillRect(0, 0, w / 2, h);
        ctx.save();
        ctx.beginPath();
        ctx.rect(0, 0, w / 2, h);
        ctx.clip();
        if ($('source').naturalWidth)
          ctx.drawImage($('source'), v.x - 0.5 * w, v.y, scene.width * v.scale, scene.height * v.scale);
        ctx.restore();
      }
      layer.style.clipPath = split ? 'inset(0 0 0 50%)' : '';
      lastView = flat ? '' : key;
    }
    painter.draw(params, v);
    if (flat) {
      ctx.save();
      if (split) {
        ctx.beginPath();
        ctx.rect(0.5 * w, 0, 0.5 * w, h);
        ctx.clip();
      }
      ctx.drawImage(layer, 0, 0, w, h);
      ctx.restore();
    }
    if (split && (flat || freshBadges)) {
      badge('立绘原图', w * 0.068, h * 0.07, w);
      badge('实时绑定', w * 0.568, h * 0.07, w);
      freshBadges = false;
    }
    grab(w, h);
  }
  function showWave(t) {
    if (!track) return;
    const w = Math.max(4, Math.round(wave.clientWidth * 2)),
      h = 60;
    if (wave.width !== w || wave.height !== h) {
      wave.width = w;
      wave.height = h;
    }
    const g = wave.getContext('2d');
    const cursor = clamp(t / track.duration) * w;
    g.clearRect(0, 0, w, h);
    const n = track.energy.length;
    for (let x = 1; x < w; x += 6) {
      let level = 0;
      for (let i = Math.floor((x * n) / w); i < Math.min(n, Math.ceil(((x + 6) * n) / w)); i++)
        level = Math.max(level, track.energy[i]);
      g.fillStyle = x <= cursor ? '#ffb5bd' : '#77747f';
      const size = 3 + clamp(Math.pow(level / track.peak, 0.6)) * 44;
      g.fillRect(x, (h - size) / 2, 3.4, size);
    }
    g.fillStyle = '#ffe0d9';
    g.fillRect(clamp(cursor - 1, 0, w - 2), 0, 2, h);
    seek.value = String(Math.round((t / track.duration) * 10000));
    const time = clock(t) + ' / ' + clock(track.duration);
    $('avClock').textContent = time;
    seek.setAttribute('aria-valuetext', time);
    const line = script ? captions.find(([a, b]) => a <= t && t <= b) : null;
    label.textContent =
      shot === 'intro'
        ? t < 1.32
          ? '01　原始立绘'
          : t < 3.36
            ? '02　分层展开'
            : t < 4.61
              ? '03　回到绑定位置'
              : t < 6.53
                ? '04　回眸与单眨眼'
                : '05　右下角开播'
        : line
          ? '示范台词　' + line[2]
          : userFile;
  }
  function tick(now) {
    if (!pane.open) return;
    if (recording) {
      frameID = requestAnimationFrame(tick);
      return;
    }
    if (!scene || !painter || activeId !== job.id) {
      pane.close();
      return;
    }
    try {
      const t = position();
      const stopped = !source && track && (shot === 'intro' || (hold > 0 && hold < track.duration));
      const key =
        stopped && !fade && !recording && !snapshot
          ? [t, amount, auto, room, shot, lastView].join(':')
          : '';
      if (!document.hidden && (!key || key !== stable || snapshot)) {
        programme(t, now);
        stable = key;
      }
      if (!stamp || (source && now - stamp > 42)) {
        stamp = now;
        showWave(t);
      }
    } catch (e) {
      notice('渲染已暂停，请返回制模后重开试镜。', 0);
      throw e;
    }
    frameID = requestAnimationFrame(tick);
  }
  function cancelExport() {
    if (task) task.cancelled = true;
  }
  async function record() {
    if (recording) {
      cancelExport();
      return;
    }
    if (!track || !buffer || browsing) return;
    if (!LumiVideo.supported) {
      notice('浏览器缺少本机编码功能。请在本机新版 Chrome 或 Edge 里导出视频。', 5);
      return;
    }
    halt(true);
    const id = activeId,
      ownTask = { cancelled: false };
    task = ownTask;
    recording = true;
    fade = 0;
    snapshot = false;
    layer.style.visibility = 'hidden';
    controls();
    notice('准备画面与配音…', 0);
    try {
      const data = await LumiVideo.encode(
        video,
        buffer,
        (t, i, n) => {
          programme(t, performance.now());
          if (i % 9 === 0 || i === n - 1) {
            notice('正在导出　' + (i + 1) + ' / ' + n + ' 帧　·　60 fps', 0);
            showWave(t);
          }
        },
        ownTask,
      );
      if (ownTask.cancelled || !pane.open || task !== ownTask) return;
      clipFile = { id, data, name: filename(shot === 'intro' ? 'opening.webm' : 'audition.webm') };
      notice('导出完成。点击右上角「保存录像」下载。', 6);
    } catch (e) {
      if (pane.open && task === ownTask)
        notice(
          ownTask.cancelled
            ? '视频导出已取消。'
            : e instanceof DOMException
              ? '本机编码失败，请更新 Chrome 或 Edge 后重试。'
              : e.message,
          6,
        );
    } finally {
      if (task === ownTask) {
        task = null;
        recording = false;
        layer.style.visibility = '';
        stable = '';
        lastView = '';
        previousValues = null;
        rest = performance.now();
        hold = stamp = 0;
        controls();
      }
    }
  }
  async function full() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await video.parentElement.requestFullscreen();
    } catch {
      notice('当前浏览器不支持全屏。');
    }
  }

  function startSession() {
    if (!scene || !painter || pane.open) return;
    activeId = job.id;
    resume = false;
    restorePlay = playing;
    play(false);
    originalState = painter.hidden;
    painter.hidden = new Set();
    $('avName').textContent = job.title;
    layerWasHidden = layer.hidden;
    layer.hidden = false;
    video.after(layer);
    lastView = stable = '';
    freshBadges = true;
    snapshot = false;
    pane.showModal();
    history.replaceState(null, '', '#' + job.id + '/live');
    video.width = innerWidth >= 1470 && devicePixelRatio >= 1 ? 1920 : 1280;
    video.height = (video.width * 9) / 16;
    rest = performance.now();
    hold = 0;
    fade = 0;
    stamp = 0;
    previousValues = null;
    shot = 'talk';
    for (const b of all('[data-shot]')) b.setAttribute('aria-pressed', String(b.dataset.shot === shot));
    notice('', 0);
    imageFor(scene.authored ? 'sky' : 'sakura');
    loadSound(null);
    frameID = requestAnimationFrame(tick);
  }
  function endSession() {
    ++work;
    ++tokenRoom;
    cancelAnimationFrame(frameID);
    layer.style.clipPath = '';
    layer.style.opacity = '';
    layer.style.visibility = '';
    storedVoice = initialRoom = null;
    layer.hidden = layerWasHidden;
    $('stage').insertBefore(layer, $('source'));
    cancelExport();
    task = null;
    recording = false;
    halt(true);
    buffer = track = localImage = previousValues = back = null;
    browsing = false;
    script = true;
    userFile = '';
    if (painter && originalState) painter.hidden = originalState;
    originalState = null;
    if (job?.id === activeId) history.replaceState(null, '', '#' + activeId);
    resize();
    render();
    play(restorePlay && !!scene);
    if (ac) ac.suspend().catch(() => {});
  }
  on('openStage', startSession);
  on('avClose', () => {
    if (recording) {
      cancelExport();
    } else pane.close();
  });
  pane.addEventListener('cancel', (e) => {
    if (recording) {
      e.preventDefault();
      cancelExport();
    }
  });
  pane.addEventListener('close', endSession);
  on('avPlay', toggleAudio);
  on('avVoice', () => $('avFile').click());
  on('avReset', () => loadSound(null));
  on(
    'avFile',
    (e) => {
      const file = e.target.files?.[0];
      e.target.value = '';
      if (file) loadSound(file);
    },
    'change',
  );
  on('avCanvas', full, 'dblclick');
  on('avFull', full);
  on('avRecord', record);
  on('avSave', () => {
    if (clipFile?.id === activeId) saveAs(clipFile.data, clipFile.name);
  });
  on('avShot', () => {
    snapshot = true;
    stable = '';
  });
  on('avMotion', () => {
    if (!track) return;
    const data = VoiceStage.motion(scene, track, amount, auto, script);
    saveAs(new Blob([JSON.stringify(data)], { type: 'application/json' }), filename('voice.motion3.json'));
    notice('已保存口型曲线，声音和镜头不写入动作文件。');
  });
  on(
    'avRoom',
    (e) => {
      if (e.target.value === 'custom') {
        e.target.value = room;
        if (room === 'custom') e.target.selectedIndex = -1;
        $('avLocal').click();
      } else imageFor(e.target.value);
    },
    'change',
  );
  on(
    'avLocal',
    (e) => {
      const file = e.target.files?.[0];
      e.target.value = '';
      if (file) imageFor('custom', file);
      else $('avRoom').value = room;
    },
    'change',
  );
  $('avLocal').addEventListener('cancel', () => ($('avRoom').value = room));
  on('avGesture', () => {
    auto = !auto;
    $('avGesture').setAttribute('aria-pressed', String(auto));
    fade = performance.now();
  });
  on(
    'avGain',
    (e) => {
      amount = Number(e.target.value) / 100;
      $('avGainNum').textContent = e.target.value + '%';
    },
    'input',
  );
  function selectShot(next, playNow) {
    if (recording || next === shot) return;
    const was = shot;
    if (next === 'intro' || was === 'intro') {
      const at = position();
      halt(true);
      ++work;
      browsing = false;
      previousValues = null;
      stamp = fade = 0;
      if (next === 'intro') {
        storedVoice = track && buffer ? { track, buffer, script, userFile, at } : null;
        initialRoom = room;
        if (room !== 'green' && room !== 'custom') imageFor('sky');
        buffer = AtelierOpening.score(audioContext());
        track = VoiceStage.analyse(buffer);
        script = false;
        userFile = '拆件开场 · 8 秒';
      } else {
        layer.style.opacity = '';
        if (initialRoom && room === 'sky') imageFor(initialRoom);
        if (storedVoice) {
          ({ track, buffer, script, userFile } = storedVoice);
          hold = storedVoice.at;
        } else {
          track = buffer = null;
          hold = 0;
        }
        storedVoice = initialRoom = null;
      }
    }
    shot = next;
    history.replaceState(null, '', '#' + activeId + (shot === 'intro' ? '/intro' : '/live'));
    lastView = stable = '';
    for (const b of all('[data-shot]')) b.setAttribute('aria-pressed', String(b.dataset.shot === shot));
    if (!track && was === 'intro') loadSound(null);
    controls();
    if (next === 'intro') {
      showWave(0);
      if (playNow) playClip(true).catch(() => notice('点击播放观看拆件开场。'));
      else notice('点击播放观看 8 秒开场，可拖动时间线逐帧查看。', 5);
    }
  }
  for (const button of all('[data-shot]'))
    button.onclick = (e) => selectShot(button.dataset.shot, e.isTrusted);
  let resume = false;
  on(
    'avSeek',
    () => {
      if (!track || recording) return;
      if (source) {
        resume = true;
        halt();
      }
      hold = (Number(seek.value) / 10000) * track.duration;
      stamp = 0;
    },
    'input',
  );
  on(
    'avSeek',
    () => {
      if (resume) {
        resume = false;
        playClip().catch(() => notice('未能恢复播放。'));
      }
    },
    'change',
  );
  pane.addEventListener('keydown', (e) => {
    const k = e.key.toLowerCase();
    if (e.target.matches('input,select') || e.repeat) return;
    if (k === ' ') {
      e.preventDefault();
      toggleAudio();
    } else if (k === 'f') {
      e.preventDefault();
      full();
    }
  });
  pane.addEventListener('drop', (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (recording) return;
    const file = e.dataTransfer.files[0];
    if (file?.type.startsWith('audio/')) {
      if (shot === 'intro') selectShot('talk', false);
      loadSound(file);
    } else if (file?.type.startsWith('image/')) imageFor('custom', file);
    else notice('请拖入声音文件或背景图片。');
  });
})();
