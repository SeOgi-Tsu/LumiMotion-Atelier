/* Local preview of the exact mesh data and linear motion segments sent to the compiler.
   Rendering is in top-left pixel coordinates. The spring preview is approximate. */
'use strict';

const clamp = (x, l = 0, h = 1) => Math.min(h, Math.max(l, x));
function atTime(curve, t) {
  const s = curve.Segments;
  if (t <= s[0]) return s[1];
  let a = 0,
    b = (s.length - 2) / 3;
  while (a + 1 < b) {
    const i = (a + b) >> 1;
    if (s[3 * i] <= t) a = i;
    else b = i;
  }
  const u = a * 3,
    v = b * 3;
  return s[u + 1] + (s[v + 1] - s[u + 1]) * clamp((t - s[u]) / (s[v] - s[u] || 1));
}
function pose(clip, t, expression, values = {}) {
  const params = {};
  for (const c of clip?.Curves || []) params[c.Id] = atTime(c, t);
  for (const p of expression?.Parameters || []) params[p.Id] = p.Value;
  const tracks = clip?.Curves || [];
  const sample = (name, lag) => {
    const r = tracks.find((o) => o.Id === name);
    if (name in values) return values[name];
    if (!r) return 0;
    let u = t - lag;
    if (u < 0 && clip.Meta.Loop) u += clip.Meta.Duration;
    return atTime(r, Math.max(0, u));
  };
  const sway = (d) =>
    -sample('ParamAngleZ', d) / 30 -
    sample('ParamBodyAngleZ', d) * 0.044 +
    (sample('ParamAngleX', d + 0.13) - sample('ParamAngleX', d)) * 0.023 +
    sample('ParamWind', d) * 0.44;
  return Object.assign(
    {
      ParamHairFront: sway(0.067) * 0.42,
      ParamHairSide: sway(0.142) * 0.78,
      ParamHairSideTip: sway(0.245) * 0.93,
      ParamHairBack: sway(0.184) * 0.86,
      ParamHairBackTip: sway(0.32),
      ParamPinSwing: sway(0.23) * 0.73,
      ParamRibbon: sway(0.153) * 0.551,
      ParamRibbonTip: sway(0.263) * 0.737,
      ParamPendant: sway(0.195) * 0.64,
      ParamWing: sway(0.117) * 0.46,
      ParamVeil: sway(0.38) * 0.696,
      ParamButterfly: sway(0.169) * 0.37,
      ParamSleeve: sample('ParamBodyAngleZ', 0.21) * 0.086 + sample('ParamWind', 0.14) * 0.23,
    },
    params,
    values,
  );
}
function fit(scene, width, height, fitMode) {
  const { width: w, height: h, landmarks: m } = scene;
  const center = m?.center || w * 0.5,
    eye = m?.left?.y || h * 0.235;
  const top = m?.head_top ?? h * 0.04;
  const verge = m?.distance || w * 0.157;
  let scale, x, y;
  switch (fitMode) {
    case 'face':
      scale = Math.min(width / (verge * 3.75), height / (verge * 3.17));
      x = width * 0.5 - center * scale;
      y = height * 0.46 - eye * scale;
      break;
    case 'half':
      scale = Math.min(
        width / (verge * 4.42),
        height / Math.min(h, Math.max(verge * 4.9, (m?.waist || h * 0.7) - top) * 0.86),
      );
      x = width * 0.5 - center * scale;
      y = height * 0.05 - top * scale;
      break;
    case 'detail':
      scale = Math.min(width / (verge * 2.66), height / (verge * 2.17));
      x = width * 0.5 - center * scale;
      y = height * 0.35 - eye * scale;
      break;
    default:
      scale = Math.min((width * 0.96) / w, height / h);
      x = width * 0.5 - w * scale * 0.5;
      y = height - h * scale;
  }
  return { scale, x, y };
}
class Painter {
  constructor(canvas, scene, textures) {
    this.canvas = canvas;
    this.hidden = new Set();
    this.rig = new LumiStage(scene);
    this.textures = textures;
    this.scene = scene;
    const gl = canvas.getContext('webgl', {
      stencil: true,
      alpha: true,
      antialias: true,
      premultipliedAlpha: true,
      depth: false,
    });
    if (!gl) {
      this.ctx = canvas.getContext('2d');
      this.maskBuffer = document.createElement('canvas');
      if (!this.ctx) throw Error('无法打开画布，请刷新页面。');
      return;
    }
    this.gl = gl;
    this.initialize();
  }
  initialize() {
    const gl = this.gl;
    const shader = (type, source) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, source);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error('浏览器的图形加速不可用。');
      gl.attachShader(this.program, s);
      gl.deleteShader(s);
    };
    this.program = gl.createProgram();
    shader(
      gl.VERTEX_SHADER,
      `
      precision highp float;
      attribute vec2 coord,tex;
      uniform vec4 view;
      varying vec2 uv;
      void main(){
        gl_Position=vec4(coord*view.xy+view.zw,0.0,1.0);
        uv=tex;
      }`,
    );
    shader(
      gl.FRAGMENT_SHADER,
      `
      precision mediump float;
      uniform sampler2D art;
      uniform float opacity,cutoff;
      varying vec2 uv;
      void main(){
        vec4 p=texture2D(art,uv);
        if(p.a<cutoff)discard;
        gl_FragColor=p*opacity;
      }`,
    );
    const p = this.program;
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error('图形程序初始化失败。');
    gl.useProgram(p);
    this.vertex = gl.getAttribLocation(p, 'coord');
    this.uv = gl.getAttribLocation(p, 'tex');
    gl.enableVertexAttribArray(this.vertex);
    gl.enableVertexAttribArray(this.uv);
    for (const n of ['view', 'opacity', 'cutoff']) this[n] = gl.getUniformLocation(p, n);
    gl.uniform1i(gl.getUniformLocation(p, 'art'), 0);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    const T = gl.TEXTURE_2D;
    this.maps = this.textures.map((image) => {
      const t = gl.createTexture();
      gl.bindTexture(T, t);
      gl.texImage2D(T, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
      gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.generateMipmap(T);
      return t;
    });
    function buffer(target, data, mode) {
      const b = gl.createBuffer();
      gl.bindBuffer(target, b);
      gl.bufferData(target, data, mode);
      return b;
    }
    this.buffers = [];
    this.ranges = [];
    const parts = this.rig.parts;
    this.maskBits = new Uint8Array(parts.length);
    this.stencilPlanes = Math.max(1, Math.min(8, gl.getParameter(gl.STENCIL_BITS)));
    // Pack consecutive meshes into shared buffers once. Stay within WebGL 1
    // index limits even on devices without OES_element_index_uint.
    for (let first = 0; first < parts.length;) {
      let end = first,
        vertices = 0,
        count = 0;
      while (end < parts.length) {
        const part = parts[end];
        const size = part.xy.length / 2;
        if (end > first && vertices + size > 65535) break;
        vertices += size;
        count += part.tri.length;
        end++;
      }
      const uv = new Float32Array(vertices * 2);
      const tri = new Uint16Array(count);
      let at = 0,
        offset = 0;
      const page = this.buffers.length;
      for (let i = first; i < end; i++) {
        const p = parts[i];
        this.ranges.push({ page, at, offset, count: p.tri.length });
        uv.set(p.uv, at);
        for (let k = 0; k < p.tri.length; k++) tri[offset + k] = p.tri[k] + at / 2;
        at += p.xy.length;
        offset += p.tri.length;
      }
      this.buffers.push({
        xy: new Float32Array(vertices * 2),
        first,
        end,
        v: buffer(gl.ARRAY_BUFFER, vertices * 8, gl.STREAM_DRAW),
        u: buffer(gl.ARRAY_BUFFER, uv, gl.STATIC_DRAW),
        i: buffer(gl.ELEMENT_ARRAY_BUFFER, tri, gl.STATIC_DRAW),
      });
      first = end;
    }
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.clearColor(0, 0, 0, 0);
  }
  object(index, count, stencil = false) {
    const gl = this.gl,
      p = this.rig.parts[index],
      range = this.ranges[index],
      b = this.buffers[range.page];
    if (this.boundPage !== range.page) {
      this.boundPage = range.page;
      gl.bindBuffer(gl.ARRAY_BUFFER, b.v);
      gl.vertexAttribPointer(this.vertex, 2, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, b.u);
      gl.vertexAttribPointer(this.uv, 2, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b.i);
    }
    gl.uniform1f(this.opacity, stencil ? 1 : clamp(p.op));
    gl.uniform1f(this.cutoff, stencil ? 0.24 : 0);
    gl.bindTexture(gl.TEXTURE_2D, this.maps[p.tex]);
    gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_SHORT, range.offset * 2);
  }
  draw(values, view, project = null) {
    const { scale: s, x, y } = view,
      w = this.canvas.width,
      h = this.canvas.height;
    const parts = this.rig.eval(values);
    if (project) project(parts);
    if (!this.gl) return this.affinePreview(parts, view);
    const gl = this.gl;
    this.boundPage = -1;
    for (const b of this.buffers) {
      for (let i = b.first; i < b.end; i++) b.xy.set(parts[i].xy, this.ranges[i].at);
      gl.bindBuffer(gl.ARRAY_BUFFER, b.v);
      gl.bufferData(gl.ARRAY_BUFFER, b.xy, gl.STREAM_DRAW);
    }
    gl.viewport(0, 0, w, h);
    // Retain a bit per active clipping parent, including interleaved eyes.
    // Wipe the stencil only once per frame or when its planes are exhausted.
    gl.stencilMask(0xff);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
    gl.uniform4f(this.view, (2 * s) / w, (-2 * s) / h, (2 * x) / w - 1, 1 - (2 * y) / h);
    const bits = this.maskBits;
    bits.fill(0);
    let used = 0;
    let clipping = false;
    for (let i = 0; i < parts.length; i++) {
      const m = parts[i];
      if (m.op < 0.001 || this.hidden.has(m.id)) continue;
      if (m.mask >= 0) {
        if (this.hidden.has(parts[m.mask].id)) continue;
        if (!clipping) {
          gl.enable(gl.STENCIL_TEST);
          clipping = true;
        }
        let bit = bits[m.mask];
        if (!bit) {
          if (used === this.stencilPlanes) {
            gl.stencilMask(0xff);
            gl.clear(gl.STENCIL_BUFFER_BIT);
            bits.fill(0);
            used = 0;
          }
          bit = bits[m.mask] = 1 << used++;
          gl.stencilMask(bit);
          gl.colorMask(false, false, false, false);
          gl.stencilFunc(gl.ALWAYS, bit, bit);
          gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
          this.object(m.mask, this.ranges[m.mask].count, true);
          gl.colorMask(true, true, true, true);
          gl.stencilOp(gl.KEEP, gl.KEEP, gl.KEEP);
        }
        gl.stencilFunc(gl.EQUAL, bit, bit);
      } else if (clipping) {
        gl.disable(gl.STENCIL_TEST);
        clipping = false;
      }
      // Keep painter's order. Merge adjacent spans only when all GL state
      // agrees. Mask, alpha, page, texture and hidden boundaries are strict.
      const begin = i;
      let count = this.ranges[i].count;
      while (i + 1 < parts.length) {
        const n = parts[i + 1];
        if (
          this.ranges[begin].page !== this.ranges[i + 1].page ||
          m.mask !== n.mask ||
          m.tex !== n.tex ||
          m.op !== n.op ||
          this.hidden.has(n.id)
        )
          break;
        count += this.ranges[++i].count;
      }
      this.object(begin, count);
    }
    if (clipping) gl.disable(gl.STENCIL_TEST);
  }
  // A compact Canvas fallback for machines with GPU acceleration disabled.
  // Each part is fitted independently. The exported model keeps all vertices.
  affinePreview(parts, view) {
    const { x, y, scale } = view,
      c = this.ctx;
    const mask = this.maskBuffer;
    if (mask.width !== this.canvas.width) mask.width = this.canvas.width;
    if (mask.height !== this.canvas.height) mask.height = this.canvas.height;
    c.resetTransform();
    c.clearRect(0, 0, this.canvas.width, this.canvas.height);
    const paintPart = (ctx, p, opacity) => {
      const tex = this.textures[p.tex],
        uv = p.uv,
        xy = p.xy;
      let r = 2;
      while (r < uv.length - 2 && uv[r + 1] === uv[1]) r += 2;
      const a = r - 2,
        b = uv.length - r;
      const w = tex.width * (uv[a] - uv[0]),
        h = tex.height * (uv[b + 1] - uv[1]);
      if (w <= 0 || h <= 0) return;
      ctx.save();
      ctx.globalAlpha = clamp(opacity);
      ctx.setTransform(scale, 0, 0, scale, x, y);
      ctx.transform(
        (xy[a] - xy[0]) / w,
        (xy[a + 1] - xy[1]) / w,
        (xy[b] - xy[0]) / h,
        (xy[b + 1] - xy[1]) / h,
        xy[0],
        xy[1],
      );
      ctx.drawImage(tex, uv[0] * tex.width, uv[1] * tex.height, w, h, 0, 0, w, h);
      ctx.restore();
    };
    for (const p of parts) {
      if (this.hidden.has(p.id) || p.op < 0.001 || (p.mask >= 0 && this.hidden.has(parts[p.mask].id)))
        continue;
      if (p.mask < 0) {
        paintPart(c, p, p.op);
        continue;
      }
      const temp = mask.getContext('2d');
      temp.clearRect(0, 0, mask.width, mask.height);
      paintPart(temp, p, p.op);
      temp.globalCompositeOperation = 'destination-in';
      paintPart(temp, parts[p.mask], 1);
      temp.globalCompositeOperation = 'source-over';
      c.drawImage(mask, 0, 0);
    }
  }
  miniature(expr) {
    const out = document.createElement('canvas'),
      old = this.canvas;
    out.width = 160;
    out.height = 122;
    if (old.width !== 160) old.width = 160;
    if (old.height !== 122) old.height = 122;
    this.draw(pose(null, 0, this.scene.expressions[expr]), fit(this.scene, 160, 122, 'detail'));
    out.getContext('2d').drawImage(old, 0, 0);
    return out;
  }
  thumb(index) {
    const p = this.rig.parts[index],
      uv = p.uv,
      tex = this.textures[p.tex];
    const x = uv[0] * tex.width,
      y = uv[1] * tex.height,
      w = uv[uv.length - 2] * tex.width - x,
      h = uv[uv.length - 1] * tex.height - y;
    const c = document.createElement('canvas'),
      r = Math.max(w, h) / 59;
    c.width = c.height = 64;
    c.getContext('2d').drawImage(tex, x, y, w, h, 32 - (0.5 * w) / r, 32 - (0.5 * h) / r, w / r, h / r);
    return c;
  }
  destroy() {
    if (!this.gl) return;
    const gl = this.gl;
    this.maps.forEach((x) => gl.deleteTexture(x));
    for (const b of this.buffers) [b.v, b.u, b.i].forEach((x) => gl.deleteBuffer(x));
    gl.deleteProgram(this.program);
  }
}
