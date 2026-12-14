/* Fixed-time WebM export. No audio leaves this page. The encoder is fed a
   video frame for every time step, independently of animation frame rate.
   Container references: https://www.webmproject.org/docs/container/
   and https://www.matroska.org/technical/elements.html */
'use strict';
(() => {
  const utf8 = new TextEncoder();
  const integer = (n, length = Math.max(1, Math.ceil(Math.log2(n + 1) / 8))) => {
    const out = new Uint8Array(length);
    for (let p = length - 1; p >= 0; p--) {
      out[p] = n % 256;
      n = Math.floor(n / 256);
    }
    if (n !== 0) throw Error('整数超出视频容器范围。');
    return out;
  };
  function real(n) {
    const a = new Uint8Array(8);
    new DataView(a.buffer).setFloat64(0, n);
    return a;
  }
  function size(n) {
    let k = 1;
    while (n >= 2 ** (7 * k) - 1) k++;
    if (k > 7) throw Error('录像文件过大。');
    const a = integer(n, k);
    a[0] |= 1 << (8 - k);
    return a;
  }
  function element(id, ...args) {
    const parts = args.map((v) =>
      typeof v === 'string' ? utf8.encode(v) : typeof v === 'number' ? integer(v) : v,
    );
    return new Blob([integer(id), size(parts.reduce((n, v) => n + (v.byteLength ?? v.size), 0)), ...parts]);
  }
  function mux(video, audio, options) {
    const { width, height, duration, fps, channels } = options;
    const e = element;
    const header = e(
      0x1a45dfa3,
      e(0x4286, 1),
      e(0x42f7, 1),
      e(0x42f2, 4),
      e(0x42f3, 8),
      e(0x4282, 'webm'),
      e(0x4287, 4),
      e(0x4285, 2),
    );
    const descriptor = e(
      0x1549a966,
      e(0x2ad7b1, 1000000),
      e(0x4489, real(duration * 1000)),
      e(0x4d80, 'LumiMotion'),
      e(0x5741, 'LumiMotion'),
    );
    const opus =
      options.opus ||
      new Uint8Array([...utf8.encode('OpusHead'), 1, channels, 56, 1, 128, 187, 0, 0, 0, 0, 0]);
    if (opus.length < 19 || String.fromCharCode(...opus.slice(0, 8)) !== 'OpusHead')
      throw Error('浏览器的 Opus 音频信息不完整。');
    const delay = Math.round(((opus[10] + 256 * opus[11]) * 1000000000) / 48000);
    const tracks = e(
      0x1654ae6b,
      e(
        0xae,
        e(0xd7, 1),
        e(0x73c5, 1),
        e(0x83, 1),
        e(0x9c, 0),
        e(0x86, 'V_VP8'),
        e(0x23e383, Math.round(1000000000 / fps)),
        e(0xe0, e(0xb0, width), e(0xba, height)),
      ),
      e(
        0xae,
        e(0xd7, 2),
        e(0x73c5, 2),
        e(0x83, 2),
        e(0x9c, 0),
        e(0x86, 'A_OPUS'),
        e(0x63a2, opus),
        e(0x56aa, delay),
        e(0x56bb, 80000000),
        e(0xe1, e(0xb5, real(48000)), e(0x9f, channels)),
      ),
    );
    // Interleave packets and start a seekable cluster at each video keyframe.
    const cues = [],
      clusters = [];
    let at = descriptor.size + tracks.size,
      start = 0,
      parts = [],
      bytes = 0;
    function flush() {
      if (!parts.length) return;
      cues.push(e(0xbb, e(0xb3, start), e(0xb7, e(0xf7, 1), e(0xf1, at))));
      const chunk = e(0x1f43b675, e(0xe7, start), ...parts);
      clusters.push(chunk);
      at += chunk.size;
      parts = [];
    }
    const rows = video.concat(audio).sort((a, b) => a.time - b.time || a.track - b.track);
    for (const row of rows) {
      if (row.track === 1 && row.key) {
        flush();
        start = row.time;
      }
      const dt = row.time - start;
      if (dt < 0 || dt > 32767) throw Error('视频时间戳异常，请重试。');
      const flags = new Uint8Array([128 | row.track, dt >> 8, dt & 255, row.key ? 128 : 0]);
      parts.push(e(0xa3, flags, row.data));
      bytes += row.data.byteLength;
    }
    flush();
    if (!video.length || !audio.length || bytes < 800) throw Error('未收到完整的音画数据。');
    const index = e(0x1c53bb6b, ...cues);
    const segment = e(0x18538067, descriptor, tracks, ...clusters, index);
    return new Blob([header, segment], { type: 'video/webm' });
  }
  function readPacket(chunk, track, shift = 0) {
    const data = new Uint8Array(chunk.byteLength);
    chunk.copyTo(data);
    return {
      track,
      time: Math.max(0, Math.round((chunk.timestamp - shift) / 1000)),
      key: chunk.type === 'key',
      data,
    };
  }
  const pause = () => window.scheduler?.yield?.() ?? new Promise((resolve) => setTimeout(resolve, 0));
  async function encode(canvas, buffer, render, task) {
    const fps = 60;
    const width = canvas.width,
      height = canvas.height;
    const channels = Math.min(2, buffer.numberOfChannels);
    const options = { width, height, fps, channels, duration: buffer.duration };
    const config = {
      codec: 'vp8',
      width,
      height,
      framerate: fps,
      bitrate: width >= 1800 ? 12600000 : 7350000,
      latencyMode: 'quality',
    };
    const sound = {
      codec: 'opus',
      numberOfChannels: channels,
      sampleRate: 48000,
      bitrate: channels === 1 ? 112000 : 160000,
    };
    const support = await Promise.all([
      VideoEncoder.isConfigSupported(config),
      AudioEncoder.isConfigSupported(sound),
    ]);
    if (!support.every((c) => c.supported))
      throw Error('浏览器缺少 VP8 或 Opus 编码器，请用新版 Chrome 或 Edge。');
    const audio = [],
      video = [];
    let v, a, failure, firstAudio;
    const check = () => {
      if (task.cancelled) throw new DOMException('已取消视频导出。', 'AbortError');
      if (failure) throw failure;
    };
    try {
      const graph = new OfflineAudioContext(channels, Math.ceil(buffer.duration * 48000), 48000);
      const source = graph.createBufferSource();
      source.buffer = buffer;
      source.connect(graph.destination);
      source.start();
      const mix = await graph.startRendering();
      check();
      a = new AudioEncoder({
        error: (e) => (failure = e),
        output: (chunk, meta) => {
          if (meta?.decoderConfig?.description)
            options.opus = new Uint8Array(meta.decoderConfig.description).slice();
          firstAudio ??= chunk.timestamp;
          audio.push(readPacket(chunk, 2, firstAudio));
        },
      });
      a.configure(sound);
      const step = 960;
      for (let i = 0; i < mix.length; i += step) {
        check();
        const data = new Float32Array(step * channels);
        for (let j = 0; j < channels; j++) data.set(mix.getChannelData(j).subarray(i, i + step), j * step);
        const pcm = new AudioData({
          format: 'f32-planar',
          numberOfChannels: channels,
          sampleRate: 48000,
          numberOfFrames: step,
          data,
          timestamp: Math.round((i * 1e6) / 48000),
        });
        try {
          a.encode(pcm);
        } finally {
          pcm.close();
        }
        if (a.encodeQueueSize > 48) await pause();
      }
      await a.flush();
      check();
      const count = Math.ceil(buffer.duration * fps);
      const micros = (i) => Math.round((i * 1e6) / fps);
      v = new VideoEncoder({
        error: (e) => (failure = e),
        output: (chunk) => video.push(readPacket(chunk, 1)),
      });
      v.configure(config);
      for (let i = 0; i < count; i++) {
        check();
        render(i / fps, i, count);
        const frame = new VideoFrame(canvas, { timestamp: micros(i), duration: micros(i + 1) - micros(i) });
        try {
          v.encode(frame, { keyFrame: i % (fps * 2) === 0 });
        } finally {
          frame.close();
        }
        if (i % 3 === 0) await pause();
        if (v.encodeQueueSize > 12) await v.flush();
      }
      await v.flush();
      check();
      if (video.length !== count) throw Error('有丢帧，已阻止保存。请缩短台词后重试。');
      if (!audio.length || audio.at(-1).time < buffer.duration * 1000 - 75) throw Error('音轨不完整。');
      return mux(video, audio, options);
    } finally {
      if (a && a.state !== 'closed') a.close();
      if (v && v.state !== 'closed') v.close();
    }
  }
  globalThis.LumiVideo = {
    encode,
    supported: !!(
      window.VideoEncoder &&
      window.AudioEncoder &&
      window.AudioData &&
      window.VideoFrame &&
      window.OfflineAudioContext
    ),
  };
})();
