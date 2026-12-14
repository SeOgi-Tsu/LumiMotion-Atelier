/* Synthetic triangles exercise draw order, atlas splits and stencil reuse.
   No character, rendering SDK, browser, or network connection is required. */
'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');

function fixture(items, planes = 8) {
  const mesh = items.map((obj, i) => {
    const count = obj.size || 3;
    const xy = new Float32Array(count * 2);
    xy[0] = i;
    return {
      id: 'part' + i,
      op: 1,
      mask: -1,
      tex: 0,
      xy,
      uv: new Float32Array(xy.length),
      tri: new Uint16Array([0, count - 1, 1]),
      ...obj,
    };
  });
  class Rig {
    constructor() {
      this.parts = mesh;
    }
    eval() {
      return mesh;
    }
  }
  const Painter = vm.runInNewContext(
    readFileSync(join(__dirname, '..', 'ui/stage.js'), 'utf8') + '\nPainter',
    { LumiStage: Rig, Uint16Array, Uint8Array, Float32Array },
  );
  const draws = [],
    uploads = [],
    removed = [];
  let id = 0,
    alpha = 1,
    mask = 0,
    testMask = false,
    clears = 0,
    atlas = null;
  const state = {
    ARRAY_BUFFER: 1,
    ELEMENT_ARRAY_BUFFER: 2,
    STENCIL_TEST: 4,
    STENCIL_BUFFER_BIT: 8,
    COLOR_BUFFER_BIT: 16,
    EQUAL: 32,
    ALWAYS: 64,
    STENCIL_BITS: 128,
    createTexture: () => ++id,
    createBuffer: () => ++id,
    createShader: () => ++id,
    createProgram: () => ++id,
    getShaderParameter: () => true,
    getProgramParameter: () => true,
    getUniformLocation: (p, name) => name,
    getParameter: (key) => (key === 128 ? planes : 0),
    enable(k) {
      if (k === 4) testMask = true;
    },
    disable(k) {
      if (k === 4) testMask = false;
    },
    bufferData(k, data) {
      if (typeof data !== 'number') uploads.push([k, data.slice()]);
    },
    bindTexture(_target, t) {
      atlas = t;
    },
    uniform1f(k, v) {
      if (k === 'opacity') alpha = v;
    },
    clear(k) {
      if (k & 8) clears++;
    },
    stencilFunc(op, ref) {
      mask = op === 32 ? ref : -ref;
    },
    drawElements(_type, n, _fmt, offset) {
      draws.push([n, offset, alpha, testMask ? mask : 0, atlas]);
    },
    deleteBuffer(v) {
      removed.push(v);
    },
  };
  const gl = new Proxy(state, { get: (o, k) => o[k] ?? (() => {}) });
  const canvas = { getContext: () => gl, width: 640, height: 360 };
  const p = new Painter(canvas, {}, [{}, {}]);
  const draw = (project = null) => p.draw({}, { x: 0, y: 0, scale: 1 }, project);
  return { p, mesh, draws, uploads, draw, removed, clears: () => clears };
}
test('batches only adjacent visible parts with identical alpha, atlas and clipping', () => {
  const r = fixture([{}, {}, { op: 0.5 }, { op: 0.5 }, {}, { tex: 1 }, { tex: 1 }, { op: 0 }, { tex: 1 }]);
  r.p.hidden.add('part4');
  r.draw((parts) => {
    parts[1].xy[0] = 37;
  });
  assert.deepEqual(
    r.draws.map((a) => a.slice(0, 4)),
    [
      [6, 0, 1, 0],
      [6, 12, 0.5, 0],
      [6, 30, 1, 0],
      [3, 48, 1, 0],
    ],
  );
  assert.notEqual(r.draws[1][4], r.draws[2][4]);
  assert.equal(r.uploads.at(-1)[1][6], 37);
  r.p.destroy();
  assert.equal(new Set(r.removed).size, 3);
});
test('interleaved eyes retain separate masks and stencil overflow rebuilds the next parent', () => {
  const r = fixture(
    [{}, {}, {}, { mask: 0 }, { mask: 1 }, { mask: 0 }, { mask: 0 }, { mask: 2 }, { mask: 1 }, {}],
    2,
  );
  r.draw();
  assert.deepEqual(
    r.draws.map((a) => a[3]),
    [0, -1, 1, -2, 2, 1, -1, 1, -2, 2, 0],
  );
  assert.equal(r.draws[5][0], 6);
  assert.equal(r.clears(), 2);
  r.p.hidden.add('part0');
  r.draws.length = 0;
  r.draw();
  assert.deepEqual(
    r.draws.map((a) => a[3]),
    [0, -1, 1, -2, 2, 1, 0],
  );
  assert.equal(r.clears(), 3);
});
test('16-bit pages rebase triangle indices and release both sets of buffers', () => {
  const r = fixture([{ size: 65532 }, {}, {}, {}]);
  const index = r.uploads.filter((a) => a[0] === 2);
  assert.equal(index.length, 2);
  assert.deepEqual([...index[0][1]], [0, 65531, 1, 65532, 65534, 65533]);
  assert.deepEqual([...index[1][1]], [0, 2, 1, 3, 5, 4]);
  r.draw();
  assert.deepEqual(
    r.draws.map((a) => a.slice(0, 2)),
    [
      [6, 0],
      [6, 0],
    ],
  );
  r.p.destroy();
  assert.equal(new Set(r.removed).size, 6);
});
