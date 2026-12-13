"""Little-endian Cubism 3.00 model writer with linear warp deformers.

Python adaptation of the MIT-licensed PrismRig/KomaRig section layout.
Attribution and license are in licenses/PrismRig.txt. No SDK is embedded.
Coordinates of a child are relative to its parent grid, not canvas pixels.
"""

import struct
from dataclasses import dataclass
from itertools import accumulate

import numpy as np


@dataclass
class Axis:
    key: str
    label: str
    family: str
    keys: tuple
    initial: float


@dataclass
class Deformer:
    key: str
    parent: int
    axes: list
    frames: np.ndarray
    nx: int
    ny: int
    box: tuple


@dataclass
class Mesh:
    key: str
    parent: int
    axes: list
    frames: np.ndarray
    uv: np.ndarray
    indices: np.ndarray
    alpha: list
    texture: int = 0
    mask: int = -1


def names(seq):
    data = []
    for name in seq:
        s = name.encode("ascii")
        if len(s) > 63 or not s or b"\0" in s:
            raise ValueError("Invalid model identifier")
        data.append(s.ljust(64, b"\0"))
    if len(set(data)) != len(data):
        raise ValueError("Duplicate model identifier")
    return b"".join(data)


def i32(values):
    return np.asarray(list(values), dtype="<i4").tobytes()


def f32(values):
    return np.asarray(list(values), dtype="<f4").tobytes()


def ints(n, value=0):
    return struct.pack("<i", value) * n


def starts(sizes):
    return i32(list(accumulate([0] + sizes))[:-1])


def pad64(byte_string):
    return byte_string + b"\0" * (-len(byte_string) % 64)


def write_moc(width, height, parameters, meshes, warps):
    n, w, p = len(meshes), len(warps), len(parameters)
    geometry = meshes + warps
    pos = bytearray()
    offsets = []
    for item in geometry:
        required = 1
        for axis in item.axes:
            required *= len(axis.keys)
        if len(item.frames) != required or not np.isfinite(item.frames).all():
            raise ValueError("Invalid keyform matrix " + item.key)
        for f in item.frames:
            offsets.append(len(pos) // 4)
            pos += pad64(f.astype("<f4", copy=False).tobytes())
    for j, m in enumerate(meshes):
        if not (-1 <= m.parent < w and -1 <= m.mask < j and len(m.alpha) == len(m.frames)):
            raise ValueError("Invalid mesh relationship " + m.key)
        if m.uv.size != m.frames[0].size or m.uv.size > 65534 or m.indices.max() >= m.uv.size // 2:
            raise ValueError("Invalid mesh indices " + m.key)
        if not np.isfinite(m.uv).all() or m.uv.min() < 0 or m.uv.max() > 1:
            raise ValueError("Invalid UV bounds")
    for j, m in enumerate(warps):
        if not -1 <= m.parent < j or (m.nx + 1) * (m.ny + 1) * 2 != m.frames[0].size:
            raise ValueError("Invalid deformer " + m.key)
    bindings = [parameters.index(a) for m in geometry for a in m.axes]
    bind_sizes = [0] * n + [len(m.axes) for m in geometry]
    key_sizes = [len(a.keys) for a in parameters]
    keys = [v for a in parameters for v in a.keys]
    uvs = [m.uv.size for m in meshes]
    indices = [m.indices.size for m in meshes]
    mask_sizes = [int(m.mask >= 0) for m in meshes]
    mask_links = [m.mask for m in meshes if m.mask >= 0]
    warp_sizes = [len(g.frames) for g in warps]
    mesh_sizes = [len(g.frames) for g in meshes]
    ww, mm = sum(warp_sizes), sum(mesh_sizes)
    order = range(100, 100 + n)
    counts = [
        n,
        w,
        w,
        0,
        n,
        p,
        n,
        ww,
        0,
        mm,
        len(pos) // 4,
        len(bindings),
        len(bind_sizes),
        p,
        len(keys),
        sum(uvs),
        sum(indices),
        len(mask_links),
        1,
        n,
        0,
        0,
        0,
    ]
    chunks = [
        i32(counts),
        f32([max(width, height) / 2, width / 2, height / 2, width, height, 0]),
        # Static parts.
        bytes(8 * n),
        names("Part" + m.key for m in meshes),
        i32(range(n)),
        i32(range(n)),
        ints(n, 1),
        ints(n, 1),
        ints(n, 1),
        ints(n, -1),
        # Warp deformers, followed by empty rotation-deformer tables.
        bytes(8 * w),
        names(m.key for m in warps),
        i32(range(2 * n, 2 * n + w)),
        ints(w, 1),
        ints(w, 1),
        ints(w, -1),
        i32(m.parent for m in warps),
        ints(w),
        i32(range(w)),
        i32(range(2 * n, 2 * n + w)),
        starts(warp_sizes),
        i32(warp_sizes),
        i32((g.nx + 1) * (g.ny + 1) for g in warps),
        i32(g.ny for g in warps),
        i32(g.nx for g in warps),
        *([b""] * 4),
        # Drawables. Double-sided, normal blend.
        *([bytes(n * 8)] * 4),
        names("ArtMesh" + m.key for m in meshes),
        i32(range(n, n * 2)),
        starts(mesh_sizes),
        i32(mesh_sizes),
        ints(n, 1),
        ints(n, 1),
        i32(range(n)),
        i32(m.parent for m in meshes),
        i32(m.texture for m in meshes),
        bytes([4]) * n,
        i32(size // 2 for size in uvs),
        starts(uvs),
        starts(indices),
        i32(indices),
        starts(mask_sizes),
        i32(mask_sizes),
        # Parameters and per-keyform fields.
        bytes(p * 8),
        names(a.key for a in parameters),
        f32(a.keys[-1] for a in parameters),
        f32(a.keys[0] for a in parameters),
        f32(a.initial for a in parameters),
        ints(p),
        ints(p, 4),
        i32(range(p)),
        ints(p, 1),
        f32(order),
        struct.pack("<f", 1) * ww,
        i32(offsets[mm:]),
        *([b""] * 7),
        f32(v for m in meshes for v in m.alpha),
        f32(100 + j for j, m in enumerate(meshes) for _ in m.frames),
        i32(offsets[:mm]),
        bytes(pos),
        # Bindings and mesh topology.
        i32(bindings),
        starts(bind_sizes),
        i32(bind_sizes),
        starts(key_sizes),
        i32(key_sizes),
        f32(keys),
        b"".join(m.uv.astype("<f4").tobytes() for m in meshes),
        b"".join(m.indices.astype("<i2").tobytes() for m in meshes),
        i32(mask_links),
        ints(1),
        ints(1, n),
        ints(1, n),
        ints(1, max(1000, n + 100)),
        ints(1),
        ints(n),
        i32(range(n)),
        ints(n, -1),
        *([b""] * 12),
    ]
    out = bytearray(0x7C0)
    out[:6] = b"MOC3\x01\x00"
    for j, buf in enumerate(chunks):
        struct.pack_into("<I", out, 64 + 4 * j, len(out))
        out.extend(pad64(buf))
    return bytes(out)
