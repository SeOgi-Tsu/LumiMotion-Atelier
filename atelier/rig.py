"""Build a native hierarchy of warp grids and expression keyforms.

All measurements use the submitted canvas. Character right is screen left.
Parameters are evaluated in local deformer coordinates before attachment to
the parent. The preview and binary are built from the very same arrays.
"""

import math
from itertools import product

import cv2 as cv
import numpy as np

from .moc import Axis, Deformer, Mesh, write_moc


def smooth(v, a, b):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def rotate(x, y, cx, cy, degrees):
    t = np.radians(degrees)
    co, si = np.cos(t), np.sin(t)
    return cx + (x - cx) * co - (y - cy) * si, cy + (x - cx) * si + (y - cy) * co


def grid(rect, nx, ny):
    x, y, w, h = rect
    return np.meshgrid(
        np.linspace(x, x + w, nx + 1, dtype=np.float64),
        np.linspace(y, y + h, ny + 1, dtype=np.float64),
    )


def padding(rect, pad):
    a, b, c, d = rect
    return a - pad, b - pad, c + 2 * pad, d + 2 * pad


def placements(layers, size):
    # Max-rect style guillotine split. Padding is extruded outside the UVs.
    result = {}
    pages = []
    for k in sorted(layers, key=lambda p: -p.bounds[2] * p.bounds[3]):
        _, _, tw, th = k.bounds
        w, h = tw + 12, th + 12
        if max(w, h) > size:
            return None
        matches = [
            (min(dw - w, dh - h), dw * dh - w * h, i, j)
            for i, areas in enumerate(pages)
            for j, (x, y, dw, dh) in enumerate(areas)
            if w <= dw and h <= dh
        ]
        if not matches:
            pages.append([(0, 0, size, size)])
            i = len(pages) - 1
            j = 0
        else:
            _, _, i, j = min(matches)
        x, y, dw, dh = pages[i].pop(j)
        if dw - w > dh - h:
            areas = [(x + w, y, dw - w, dh), (x, y + h, w, dh - h)]
        else:
            areas = [(x + w, y, dw - w, h), (x, y + h, dw, dh - h)]
        pages[i].extend(t for t in areas if min(t[2:]) >= 12)
        result[k.id] = (i, x + 6, y + 6, tw, th)
    return result, len(pages)


def atlas(layers):
    choices = []
    for size in (1024, 2048, 4096):
        trial = placements(layers, size)
        if not trial:
            continue
        p, n = trial
        if n <= 6:
            choices.append((size * size * (n + 0.56 * (n - 1)), size, n, p))
    if not choices:
        raise ValueError("图集过大，请缩小原图后重试。")
    _, size, n, packed = min(choices, key=lambda a: a[0])
    pages = [np.zeros((size, size, 4), "uint8") for _ in range(n)]
    for layer in layers:
        k, x, y, w, h = packed[layer.id]
        area = pages[k][y - 4 : y + h + 4, x - 4 : x + w + 4]
        area[4 : 4 + h, 4 : 4 + w] = layer.pixels
        valid = area[..., 3] > 10
        if not valid.any():
            continue
        d, idx = cv.distanceTransformWithLabels(
            (~valid).astype("uint8"), cv.DIST_L2, 5, labelType=cv.DIST_LABEL_PIXEL
        )
        border = (~valid) & (d <= 4.1)
        area[border, :3] = area[valid, :3][idx[border] - 1]
    return packed, pages


def combinations(axes):
    names = [p.key[5:] for p in axes]
    for row in product(*(a.keys for a in reversed(axes))):
        yield dict(zip(names, row[::-1]))


def chain_ids(nx, ny, alpha=None):
    start = np.arange(nx * ny, dtype="int32")
    a = start + start // nx
    b = a + nx + 1
    ids = np.stack([a, b, a + 1, a + 1, b, b + 1], axis=1).astype("<u2")
    if alpha is None:
        return ids
    # Retain every grid coordinate for the affine fallback and the expression
    # keys. Only submit triangles that may sample visible paint, with a guard
    # for antialiasing, mip levels and the finest hair/eyelash strokes.
    h, w = alpha.shape
    occupied = cv.integral((alpha > 0).astype("uint8"))

    def edges(pixels, n):
        v = np.linspace(0, pixels, n + 1)
        return (
            np.maximum(0, np.floor(v[:-1]).astype(int) - 4),
            np.minimum(pixels, np.ceil(v[1:]).astype(int) + 4),
        )

    l, r = edges(w, nx)
    t, b = edges(h, ny)
    area = (
        occupied[b[:, None], r]
        - occupied[t[:, None], r]
        - occupied[b[:, None], l]
        + occupied[t[:, None], l]
    )
    keep = area.ravel() > 0
    return ids[keep] if keep.any() else ids


class Binding:
    def __init__(self, stack, adjust=None):
        self.w, self.h = stack.w, stack.h
        self.stack = stack
        self.m = stack.m
        self.d = stack.d
        self.warps = []
        self.meshes = []
        self.params = {}
        self.ids = {}
        self.cover, self.pages = atlas(stack.data)
        self.size = len(self.pages[0])
        self.adjust = adjust or {}
        self.turn = float(np.clip(self.adjust.get("turn", 1), 0.2, 1.15))
        self.flow = float(np.clip(self.adjust.get("flow", 1), 0, 1.42))
        self.air = float(np.clip(self.adjust.get("breath", 1), 0, 1.35))
        self.open = float(np.clip(self.adjust.get("open", 1), 0.45, 1.45))
        self.gaze = float(np.clip(self.adjust.get("gaze", 1), 0.36, 1.34))
        self.setup()
        self.bind()
        used = {a.key for e in self.warps + self.meshes for a in e.axes}
        self.axes = [a for a in self.params.values() if a.key in used]

    def setup(self):
        def add(k, name, group, keys=(-1.0, 0.0, 1.0), initial=0.0):
            self.params[k] = Axis("Param" + k, name, group, keys, initial)

        for k, title in zip("XYZ", ["左右", "抬低", "倾斜"]):
            add("Angle" + k, "头部 · " + title, "头部", (-30, -22.5, -15, -7.5, 0, 7.5, 15, 22.5, 30))
            add("BodyAngle" + k, "身体 · " + title, "躯干", (-10, 0, 10))
        add("Breath", "呼吸", "躯干", (0, 0.5, 1), 0.5)
        add("WeightShift", "重心", "躯干")
        for k, title in [("R", "画面左"), ("L", "画面右")]:
            add(
                "Eye" + k + "Open", title + " · 睁眼", "眼睛", (0, 0.09, 0.24, 0.48, 0.73, 1, 1.18), 1
            )
            add("Eye" + k + "Smile", title + " · 笑眼", "眼睛", (0, 1))
            add("Brow" + k + "Y", title + " · 眉高", "眉毛")
            add("Brow" + k + "Form", title + " · 眉形", "眉毛")
        add("EyeBallX", "视线 · 左右", "眼睛")
        add("EyeBallY", "视线 · 上下", "眼睛")
        add("IrisSize", "虹膜大小", "眼睛")
        add("EyeShine", "眼神光偏移", "眼睛")
        add("BangsShadow", "刘海投影", "表情", (0.0, 1.0), 0.58)
        add("MouthWidth", "口宽", "嘴部")
        add("MouthX", "嘴角偏向", "嘴部")
        add("Tongue", "抬舌", "嘴部")
        add("MouthOpenY", "开口", "嘴部", (0, 0.046, 0.125, 0.27, 0.54, 0.81, 1))
        add("MouthForm", "嘴角", "嘴部")
        add("MouthPucker", "收圆", "嘴部", (0, 1))
        for k in "AIUEO":
            add("Voice" + k, "元音 " + k, "嘴部", (0, 1))
        add("Cheek", "脸颊暖色", "表情", (0, 1))
        for k, label in [
            ("HairFront", "刘海"),
            ("HairSide", "侧发"),
            ("HairSideTip", "侧发末端"),
            ("HairBack", "后发"),
            ("HairBackTip", "后发末端"),
            ("PinSwing", "发饰"),
            ("Sleeve", "袖口"),
            ("Ribbon", "领结"),
            ("RibbonTip", "飘带尾端"),
            ("Veil", "外披"),
            ("Pendant", "吊坠"),
            ("Wing", "发饰 · 翼尖"),
            ("Wind", "微风"),
        ]:
            add(k, label, "飘动")
        add("Shoulder", "肩线", "躯干")
        add("Hem", "下摆 · 回弹", "飘动")
        for layer in self.stack.data:
            if layer.role == "ear":
                title = "画面左" if layer.side == "R" else "画面右"
                add("Ear" + layer.side, title + " · 耳尖", "飘动")
            if layer.role == "tail":
                add("TailSway", "尾巴 · 摆动", "飘动", (-1, -0.5, 0, 0.5, 1))
                add("TailTip", "尾巴 · 末端", "飘动")
            if layer.role != "hand":
                continue
            side = layer.side
            title = "画面左" if side == "R" else "画面右"
            add("Wrist" + side, title + " · 转腕", "手部", (-1, -0.5, 0, 0.5, 1))
            if layer.details["tips"]:
                if layer.details["raised"]:
                    add("Fan" + side, title + " · 展指", "手部")
                else:
                    add("Relax" + side, title + " · 松指", "手部")
                for i in range(1, len(layer.details["tips"]) + 1):
                    add("Digit" + side + str(i), title + " · 指尖 " + str(i), "手部")

    def local(self, x, y, parent):
        if parent < 0:
            scale = max(self.w, self.h) * 0.5
            x = (x - self.w / 2) / scale
            y = (y - self.h / 2) / scale
        else:
            bx, by, w, h = self.warps[parent].box
            x = (x - bx) / w
            y = (y - by) / h
        return np.stack([x, y], -1).astype("<f4")

    def deformer(self, name, parent, params, bounds, cols, rows, op):
        axes = [v for k, v in self.params.items() if k in params]
        if len(axes) != len(params):
            raise ValueError("Missing parameter binding " + name)
        x, y = grid(bounds, cols, rows)
        frames = np.stack([self.local(*op(x, y, s), parent) for s in combinations(axes)])
        num = len(self.warps)
        self.warps.append(Deformer("Warp" + name, parent, axes, frames, cols, rows, bounds))
        return num

    def mesh(self, layer, pa, axis=(), op=None, opacity=None):
        role = layer.role
        size = (
            0.044
            if role
            in [
                "eye",
                "iris",
                "shine",
                "happy",
                "lower",
                "lid",
                "lash",
                "lip",
                "mouth",
                "teeth",
                "tongue",
                "brow",
            ]
            else 0.114
        )
        if role == "hand":
            size = 0.047
        x0, y0, w, h = layer.bounds
        nx = int(np.clip(math.ceil(w / max(2, self.d * size)), 6, 36 if role != "paper" else 76))
        ny = int(np.clip(math.ceil(h / max(2, self.d * size)), 5, 55 if role != "paper" else 90))
        axes = [v for k, v in self.params.items() if k in axis]
        if len(axes) != len(axis):
            raise ValueError("Missing mesh parameter")
        x, y = grid(layer.bounds, nx, ny)
        states = list(combinations(axes))
        frames = np.stack([self.local(*(op(x, y, s) if op else (x, y)), pa) for s in states])
        alpha = [float(np.clip(opacity(s) if opacity else 1, 0, 1)) for s in states]
        page, x0, y0, w, h = self.cover[layer.id]
        uv = np.stack(grid((x0, y0, w, h), nx, ny), axis=-1).astype("<f4") / self.size
        self.ids[layer.id] = len(self.meshes)
        self.meshes.append(
            Mesh(
                layer.id,
                pa,
                axes,
                frames,
                uv,
                chain_ids(nx, ny, layer.pixels[..., 3]),
                alpha,
                page,
                self.ids[layer.mask] if layer.mask else -1,
            )
        )

    def bind(self):
        M = self.m
        d = self.d
        cx = M.center
        ey = M.ey
        pad = max(0.19 * max(self.w, self.h), d)
        canvas = (-pad, -pad, self.w + 2 * pad, self.h + 2 * pad)
        cloud = "map" in self.stack.extra
        turn = self.turn * (1 if cloud else 0.64)
        warp = self.deformer

        # Follow the waist before the shoulders and keep the lower body planted.
        def weight(x, y, s):
            z = s["WeightShift"]
            a = smooth(y, M.waist + 1.1 * d, ey)
            low = 1 - smooth(y, M.waist + 0.93 * d, M.waist + 3.23 * d)
            return x + (0.014 * low + 0.096 * a) * d * z, y + 0.007 * (x - cx) * a * z

        root = warp("Weight", -1, ["WeightShift"], canvas, 8, 26, weight)

        def body(x, y, s):
            z = s["BodyAngleZ"]
            a = 1 - 0.89 * smooth(y, M.waist - 0.42 * d, M.waist + 2 * d)
            a *= 1 - smooth(y, M.waist + 2.04 * d, M.waist + 4.23 * d)
            sx, sy = rotate(x, y, cx, M.waist, z * 0.52 * a)
            u = s["BodyAngleX"] / 10
            v = s["BodyAngleY"] / 10
            return sx + d * 0.126 * u * a - (x - cx) * 0.019 * u * u * a, sy - d * 0.072 * v * a

        root = warp("Body", root, ["BodyAngleX", "BodyAngleY", "BodyAngleZ"], canvas, 10, 26, body)

        def inhale(x, y, s):
            pulse = (s["Breath"] - 0.5) * 2 * self.air
            bend = smooth(y, M.waist + 0.18 * d, M.shoulder - 0.32 * d)
            chest = np.exp(-(((y - M.shoulder - 0.73 * d) / (1.31 * d)) ** 2))
            return x + (x - cx) * 0.0135 * chest * pulse, y - (
                0.049 * bend + 0.018 * chest
            ) * d * pulse + (x - cx) * 0.024 * s["Shoulder"] * chest

        root = warp("Respiration", root, ["Breath", "Shoulder"], canvas, 10, 32, inhale)
        if not cloud:

            def longhair(x, y, s):
                # Lateral falloff isolates the two locks from the torso.
                gain = smooth(abs(x - cx), 0.81 * d, 1.74 * d) * smooth(y, ey - 0.11 * d, M.waist)
                gain *= 1 - 0.76 * smooth(y, M.waist, M.waist + d * 1.75)
                f = (
                    gain
                    * self.flow
                    * d
                    * (s["HairSide"] * 0.082 + s["HairSideTip"] * 0.095 + s["Wind"] * 0.05)
                )
                return x + f, y - 0.035 * f

            root = warp(
                "LocalHair", root, ["HairSide", "HairSideTip", "Wind"], canvas, 21, 28, longhair
            )

        def tip(x, y, s):
            gain = 1 - 0.82 * smooth(y, M.jaw + 1.04 * d, M.waist + 0.41 * d)
            if not cloud:
                gain = smooth(y, M.jaw - 0.07 * d, M.shoulder + 0.275 * d) * -1 + 1
            return rotate(x, y, cx, M.jaw + 0.127 * d, s["AngleZ"] * 0.47 * gain * turn)

        tilt = warp("Tilt", root, ["AngleZ"], canvas, 12, 31, tip)

        def skull(x, y, s):
            yaw = s["AngleX"] / 30 * turn
            pitch = s["AngleY"] / 30 * turn
            a = 1 - 0.81 * smooth(y, M.jaw + 0.17 * d, M.waist)
            if not cloud:
                a = 1 - smooth(y, M.jaw - 0.125 * d, M.shoulder + 0.118 * d)
            gain = np.exp(-0.34 * ((x - cx) / (1.24 * d)) ** 2 - 0.17 * ((y - ey) / (1.26 * d)) ** 2)
            return (
                x + a * ((0.045 + 0.105 * gain) * d * yaw - (x - cx) * 0.042 * yaw * yaw),
                y - a * ((0.029 + 0.078 * gain) * d * pitch + 0.012 * yaw * (x - cx)),
            )

        skull_pa = warp("Skull", tilt, ["AngleX", "AngleY"], canvas, 25, 31, skull)
        # A facial plane has more depth near the nose. Foreground bangs and
        # rear locks stay on separate surfaces, leaving visible parallax.
        facebox = (cx - 2.14 * d, ey - 2.28 * d, 4.28 * d, 4.91 * d)

        def cheeks(x, y, s):
            u = (x - cx) / d
            v = (y - ey) / d
            yaw = s["AngleX"] / 30 * turn
            pitch = s["AngleY"] / 30 * turn
            if not cloud:
                crest = np.exp(-0.93 * u * u - 0.53 * (v - 0.14) ** 2)
                return (
                    x + d * (0.102 * crest * yaw - 0.038 * u * yaw * yaw + 0.01 * u * pitch),
                    y - d * (0.059 * crest * pitch + 0.020 * u * yaw + 0.014 * v * pitch * pitch),
                )
            # Turn the temples conservatively. The lower jaw sweeps an arc
            # above the collar and remains attached to the base of the neck.
            jaw = smooth(y, ey, M.jaw)
            temple = smooth(v, -1.26, -0.05)
            side = np.minimum(1.22, np.abs(u) * 1.14)
            axis = 0.046 + 0.054 * temple + jaw * (0.144 + 0.032 * (1 - side * side))
            lift = 0.048 + 0.138 * smooth(v, -1.42, 0.51) - 0.033 * jaw * (pitch < 0)
            return (
                x
                + d
                * (
                    yaw * axis * (1 - 0.038 * abs(pitch))
                    - yaw * yaw * u * (0.023 + 0.035 * jaw)
                    + 0.01 * pitch * u * jaw
                ),
                y
                + d
                * (
                    -lift * pitch
                    + 0.019 * yaw * yaw * jaw
                    + 0.051 * yaw * pitch * u * temple
                    + 0.015 * pitch * side * side * temple
                ),
            )

        face = warp(
            "Face",
            tilt if cloud else skull_pa,
            ["AngleX", "AngleY"],
            facebox if cloud else canvas,
            18 if cloud else 25,
            22 if cloud else 32,
            cheeks,
        )
        sockets = {}
        self.gaze_parents = {}

        # A separately projected feature plane avoids double-compression on
        # the far side of the face. Always measure from each real eye centre.
        def project(x, y, s, e=None, sign=0, nose=False):
            yaw = s["AngleX"] * turn / 30
            pitch = s["AngleY"] * turn / 30
            far = max(0, sign * yaw)
            near = max(0, -sign * yaw)
            if e is None:
                anchor, cy = (
                    (0.56 * M.mouth.x + 0.44 * cx, ey + 0.26 * d) if nose else (M.mouth.x, M.mouth.y)
                )
                arc = 0.399 if nose else 0.333
                radius = (0.269 if pitch >= 0 else 0.24) if nose else (0.229 if pitch >= 0 else 0.183)
                shrink = (0.06 if nose else 0.10) * yaw * yaw
            else:
                anchor, cy = e.x, e.y
                arc = 0.297 - 0.063 * sign * yaw
                radius = 0.234 if pitch >= 0 else 0.22
                shrink = 0.138 * far + 0.047 * far**2 - 0.026 * near
            dx = x - anchor
            return (
                x + d * (arc * yaw * (1 - 0.044 * abs(pitch)) + 0.005 * sign * pitch) - dx * shrink,
                y
                + d * (-radius * pitch + 0.034 * sign * pitch * yaw + 0.012 * yaw * yaw)
                + dx * pitch * (0.048 * sign + 0.036 * yaw)
                - (y - cy) * (0.039 * pitch * pitch - 0.012 * pitch),
            )

        for k, sign, e in [("R", -1, M.left), ("L", 1, M.right)]:

            def socket(x, y, s):
                if cloud:
                    return project(x, y, s, e, sign)
                yaw = s["AngleX"] * turn / 30
                far = max(0, sign * yaw)
                return (
                    e.x
                    + (x - e.x) * (1 - 0.116 * far + 0.023 * max(0, -sign * yaw))
                    - 0.026 * d * sign * far,
                    e.y + (y - e.y) * (1 - 0.047 * far),
                )

            rect = (e.x - d, e.y - 0.87 * d, 2 * d, 1.74 * d)
            sockets[k] = warp(
                "Socket" + k,
                tilt if cloud else face,
                ["AngleX", "AngleY"] if cloud else ["AngleX"],
                rect,
                6,
                6,
                socket,
            )
        mouth_box = (M.mouth.x - d, M.mouth.y - 0.61 * d, 2 * d, 1.22 * d)
        mouth_base = (
            warp("Perioral", tilt, ["AngleX", "AngleY"], mouth_box, 6, 5, project) if cloud else face
        )

        def vocal_shape(x, y, s):
            return (
                x + (x - M.mouth.x) * 0.207 * s["MouthWidth"] + 0.116 * M.mouth.w * s["MouthX"],
                y - 0.078 * (x - M.mouth.x) * s["MouthX"],
            )

        mouth_base = warp(
            "Enunciation", mouth_base, ["MouthWidth", "MouthX"], mouth_box, 6, 5, vocal_shape
        )

        def rounded(x, y, s):
            return (
                M.mouth.x
                + (x - M.mouth.x)
                * (1 - 0.23 * s["MouthPucker"] - 0.12 * s["VoiceO"] - 0.10 * s["VoiceU"]),
                y + (y - M.mouth.y) * 0.15 * s["VoiceO"],
            )

        lip = warp(
            "RoundLips", mouth_base, ["MouthPucker", "VoiceO", "VoiceU"], mouth_box, 6, 5, rounded
        )

        def broad(x, y, s):
            return (
                x + (x - M.mouth.x) * (0.119 * s["VoiceI"] + 0.072 * s["VoiceE"]),
                y + (y - M.mouth.y) * (0.065 * s["VoiceA"] - 0.143 * s["VoiceI"]),
            )

        lip = warp("Vowels", lip, ["VoiceA", "VoiceI", "VoiceE"], mouth_box, 6, 5, broad)
        hand_parents = {}
        hands = {a.side: a for a in self.stack.data if a.role == "hand"}
        neck_parent = None
        for layer in self.stack.data:
            role, side = layer.role, layer.side
            sign = 1 if side == "L" else -1
            if role == "paper":
                self.mesh(layer, face)
            elif role == "body":

                def neck(x, y, s):
                    # The collar stays on the body. Let its hidden neck end
                    # follow the jaw to keep it connected through the turn.
                    yaw = s["AngleX"] / 30 * turn
                    pitch = s["AngleY"] / 30 * turn
                    f = 1 - smooth(y, M.jaw - 0.26 * d, M.shoulder + 0.17 * d)
                    f *= 1 - smooth(abs(x - cx), 0.41 * d, 1.23 * d)
                    return (x + d * 0.148 * yaw * f, y - d * 0.111 * pitch * f)

                garment = root
                lx, ly, w, h = layer.bounds
                offset = max(0, round(M.waist + 1.4 * d - ly))
                outside = abs(lx + np.arange(w) - cx) > 1.73 * d
                # Only add a hem when there is a substantial amount of paint
                # *outside* the legs below the waist. Never slide the feet.
                if (
                    offset < h
                    and np.count_nonzero(layer.pixels[offset:, outside, 3] > 95) > 0.41 * d * d
                ):

                    def swing(x, y, s):
                        out = smooth(abs(x - cx), 1.39 * d, 3.16 * d)
                        low = smooth(y, M.waist + 1.01 * d, min(ly + h, M.waist + 6.65 * d))
                        f = out * low * self.flow
                        phase = s["Hem"] + 0.41 * s["Wind"]
                        shift = phase * d * 0.155 * f
                        return x + shift, y - 0.18 * shift * np.tanh(
                            (x - cx) / d
                        ) - 0.017 * f * d * phase * phase

                    garment = warp("Hem", root, ["Hem", "Wind"], canvas, 22, 28, swing)
                neck_parent = warp(
                    "Neck", garment, ["AngleX", "AngleY"], (0, 0, self.w, self.h), 18, 44, neck
                )
                self.mesh(layer, neck_parent)
            elif role in ("bow", "charm", "ribbon", "veil", "skirt"):
                self.bind_costume(
                    layer, neck_parent if role == "charm" and neck_parent is not None else root
                )
            elif role == "nose":
                self.mesh(
                    layer, tilt, ["AngleX", "AngleY"], lambda x, y, s: project(x, y, s, nose=True)
                )
            elif role == "shade":

                def shade(x, y, s):
                    f = smooth(y, ey - 0.87 * d, ey + 0.16 * d)
                    return x + d * self.flow * 0.052 * f * s["HairFront"], y + 0.02 * d * s[
                        "HairFront"
                    ] * f

                self.mesh(
                    layer, skull_pa, ["HairFront", "BangsShadow"], shade, lambda s: s["BangsShadow"]
                )
            elif role == "ear":
                k = "Ear" + side
                x0, y0, w, h = layer.bounds

                def flick(x, y, s):
                    # Only free the tip above the crown. The hidden base
                    # shares its transform with the skull.
                    f = smooth(y, y0 + 0.56 * h, y0 + 0.008 * h)
                    amp = s[k] * self.flow
                    ax = x0 + w * (0.5 - 0.17 * sign)
                    bx, by = rotate(x, y, ax, y0 + 0.65 * h, sign * 13.8 * f * amp)
                    return bx, by + 0.095 * h * f * amp

                self.mesh(layer, skull_pa, [k], flick)
            elif role == "tail":
                px, py = layer.details["pivot"]
                _, y0, _, h = layer.bounds
                up = layer.details["up"]
                reach = max(d, py - y0 if up else y0 + h - py)

                def sway(x, y, s):
                    # Keep the clothing seam planted. Propagate the motion
                    # along the visible length of a curled or hanging tail.
                    distance = (py - y) if up else (y - py)
                    body = smooth(distance, 0.11 * reach, 0.88 * reach)
                    tip = smooth(distance, 0.42 * reach, reach)
                    turn = body * s["TailSway"] * 5.6 + tip * s["TailTip"] * 4.48
                    bx, by = rotate(x, y, px, py, self.flow * turn)
                    return bx, by + tip * 0.078 * d * self.flow * s["TailTip"]

                self.mesh(layer, root, ["TailSway", "TailTip"], sway)
            elif role == "arm":

                def arm(x, y, s):
                    f = smooth(y, M.shoulder, M.shoulder + 3.38 * d)
                    return x + f * d * 0.056 * s["Sleeve"] * self.flow, y + 0.012 * d * f * s[
                        "Sleeve"
                    ] * sign

                if side in hands:
                    # Mesh and palm inherit a single attached sleeve warp.
                    parent = warp("Sleeve" + side, root, ["Sleeve"], canvas, 5, 32, arm)
                    hand_parents[side] = parent
                    self.mesh(layer, parent)
                else:
                    self.mesh(layer, root, ["Sleeve"], arm)
            elif role == "hand":
                self.bind_hand(layer, hand_parents.get(side, root))
            elif role == "face":
                self.mesh(layer, face)
            elif role == "blush":
                self.mesh(layer, face, ["Cheek"], opacity=lambda s: s["Cheek"])
            elif role in ["eye", "iris", "shine", "happy", "lower", "lid", "lash", "brow"]:
                self.bind_eye(layer, sockets[side], M.left if side == "R" else M.right)
            elif role in ["lip", "mouth", "teeth", "tongue"]:
                self.bind_mouth(layer, lip)
            elif role in ["lock", "fringe", "back", "pin"]:
                self.bind_hair(layer, skull_pa)
            else:
                raise ValueError("Unknown layer role " + role)

    def bind_costume(self, layer, pa):
        x0, y0, w, h = layer.bounds
        role = layer.role
        sign = 1 if layer.side == "L" else -1
        d = self.d
        px, py = layer.details.get("pivot", (x0 + w * 0.5, y0))
        if role == "charm":

            def hang(x, y, s):
                strength = smooth(y, py, py + h * 0.71)
                return rotate(x, y, px, py, 6.7 * self.flow * s["Pendant"] * strength)

            return self.mesh(layer, pa, ["Pendant"], hang)
        if role == "bow":

            def lift(x, y, s):
                outer = smooth(abs(x - px), 0.10 * w, 0.5 * w)
                return x + outer * 0.018 * d * self.flow * s["Ribbon"], y + 0.04 * (
                    x - px
                ) * self.flow * outer * s["Ribbon"]

            return self.mesh(layer, pa, ["Ribbon"], lift)
        if role == "ribbon":

            def flutter(x, y, s):
                t = smooth(y, y0, y0 + h)
                lag = smooth(y, y0 + h * 0.39, y0 + h)
                gain = self.flow * d
                dx = gain * (
                    0.076 * t * s["Ribbon"] + 0.096 * lag * s["RibbonTip"] + 0.041 * lag * s["Wind"]
                )
                return x + dx, y - 0.082 * sign * dx - 0.38 * dx**2 / d

            return self.mesh(layer, pa, ["Ribbon", "RibbonTip", "Wind"], flutter)
        if role == "veil":

            def wave(x, y, s):
                fall = smooth(y, y0 + 0.08 * h, y0 + 0.93 * h)
                side = smooth(abs(x - self.m.center), 0.89 * d, 2.4 * d)
                flutter = smooth(y, y0 + 0.44 * h, y0 + h)
                k = (
                    0.082 * fall * s["Veil"]
                    + 0.074 * flutter * s["Wind"]
                    + 0.056 * fall * s["Sleeve"]
                )
                dx = self.flow * d * side * k
                return x + dx, y - 0.18 * sign * dx - 0.34 * dx**2 / d

            return self.mesh(layer, pa, ["Veil", "Wind", "Sleeve"], wave)

        def sway(x, y, s):
            swing = smooth(y, py + 0.032 * h, y0 + 0.79 * h)
            # The inside hem remains covered by the underlying leg plate.
            dist = smooth(abs(x - px), 0.68 * d, 1.96 * d)
            dx = swing * self.flow * d * (0.035 + 0.052 * dist) * (s["Hem"] + 0.34 * s["Wind"])
            return x + dx, y - 0.074 * dx * np.tanh((x - px) / d)

        return self.mesh(layer, pa, ["Hem", "Wind"], sway)

    def bind_hand(self, layer, pa):
        """Taper wrist torque to zero on the cuff. Use one bend surface per
        outlined fingertip. No duplicate or disconnected finger cutouts."""
        info = layer.details
        side = layer.side
        wx, wy = info["wrist"]
        cx, cy = info["palm"]
        r = info["radius"]
        raised = info["raised"]
        bounds = padding(layer.bounds, 0.48 * self.d)
        main = "Wrist" + side

        def wrist(x, y, s):
            angle = (9.4 if raised else 3.7) * s[main] * self.flow
            gain = smooth((wy - y) if raised else (y - wy), 0.14 * r, 1.28 * r)
            return rotate(x, y, wx, wy, angle * gain)

        pa = self.deformer("Wrist" + side, pa, [main], bounds, 13, 26, wrist)
        if not info["tips"]:
            return self.mesh(layer, pa)
        if not raised:
            # Each visible tip bends around the last free joint. A smooth
            # distance falloff prevents joints migrating onto a neighbour.
            # The palm and the sleeve share their anchor above the knuckles.
            tips = info["tips"]
            fkey = "Relax" + side
            center = sum(x for x, y in tips) / len(tips)
            bottom = max(y for x, y in tips)
            lo = bottom - 2.26 * r

            def loose(x, y, s):
                t = smooth(y, lo, bottom)
                return (
                    x + (x - center) * 0.122 * t * s[fkey] * self.flow,
                    y - 0.056 * r * t * s[fkey] * self.flow,
                )

            pa = self.deformer(fkey, pa, [fkey], bounds, 11, 24, loose)
            for n, (tx, ty) in enumerate(tips, 1):
                key = "Digit" + side + str(n)
                head = max(lo, ty - 1.47 * r)
                other = min(math.hypot(tx - a, ty - b) for a, b in tips if a != tx or b != ty)
                radius = min(0.494 * r, 0.54 * other)

                def articulate(x, y, s):
                    gate = smooth(y, head, ty + 0.08 * r)
                    dx = (x - tx) / (radius + 0.282 * np.maximum(0, ty - y))
                    dy = np.maximum(0, y - ty) / radius
                    amount = np.exp(-0.5 * (dx * dx + dy * dy)) * gate * s[key] * self.flow
                    return x + 0.067 * r * amount * (1 if side == "L" else -1), y - 0.082 * r * amount

                pa = self.deformer(
                    key, pa, [key], padding(layer.bounds, 0.13 * self.d), 32, 46, articulate
                )
            return self.mesh(layer, pa)
        # Gates are smooth along and across each finger, including outside
        # the visible triangle. This avoids a hard hinge on padded vertices.
        for i, (tx, ty) in enumerate(info["tips"], 1):
            dx, dy = tx - cx, ty - cy
            length = math.hypot(dx, dy)
            dx /= length
            dy /= length
            control = "Digit" + side + str(i)

            def bend(x, y, s):
                axial = (x - cx) * dx + (y - cy) * dy
                radial = (y - cy) * dx - (x - cx) * dy
                u = axial / length
                w = np.exp(-0.5 * (radial / max(1, 0.32 * r)) ** 2)
                w *= 0.38 * smooth(u, 0.29, 0.77) + 0.62 * smooth(u, 0.55, 1.03)
                f = w * s[control] * self.flow
                # Slight foreshortening plus lateral flex at the two joints.
                arc = (0.039 if i % 2 else -0.042) * f
                curl = 0.055 * f
                return x - length * (dx * curl + dy * arc), y - length * (dy * curl - dx * arc)

            pa = self.deformer(control, pa, [control], bounds, 27, 29, bend)
        fan = "Fan" + side

        def spread(x, y, s):
            amount = s[fan] * self.flow
            w = smooth(np.hypot(x - cx, y - cy), 0.84 * r, 2.53 * r) * smooth(
                wy - y, 0.47 * r, 1.67 * r
            )
            return x + 0.089 * (x - cx) * amount * w, y + 0.026 * (y - cy) * amount * w

        self.mesh(layer, pa, [fan], spread)

    def bind_eye(self, layer, pa, e):
        side = layer.side
        sign = 1 if side == "L" else -1
        role = layer.role
        opened = "Eye" + side + "Open"
        smile = "Eye" + side + "Smile"
        if role == "brow":
            high = "Brow" + side + "Y"
            shape = "Brow" + side + "Form"

            def pose(x, y, s):
                return x, y - self.d * 0.079 * s[high] - (x - e.x) * 0.248 * s[shape] * sign

            return self.mesh(layer, pa, [high, shape], pose)
        if role in ("lid", "happy"):
            paired = any(p.id == "Happy" + side for p in self.stack.data)

            def closed(x, y, s):
                u = (x - e.x) / max(1, e.w)
                if paired:
                    # Bring the two curves towards the same point at half
                    # smile so crossfading cannot form two separate lashes.
                    shift = 0.236 * e.h * (4.8 * u * u - 1)
                    return x, y + shift * (s[smile] - (role == "happy")) - 0.066 * e.h * s[opened]
                return x, y + e.h * (0.29 * s[smile] * (5.3 * u * u - 1) - 0.072 * s[opened])

            def weight(s):
                mix = (s[smile] if role == "happy" else 1 - s[smile]) if paired else 1
                return (1 - smooth(s[opened], 0.051, 0.223)) * mix

            return self.mesh(layer, pa, [opened, smile], closed, weight)
        if role in ("iris", "shine"):
            if side not in self.gaze_parents:

                def gaze(x, y, s):
                    return x + e.w * 0.114 * self.gaze * s[
                        "EyeBallX"
                    ], y - e.h * 0.131 * self.gaze * s["EyeBallY"]

                bounds = (e.x - self.d, e.y - self.d, self.d * 2, self.d * 2)
                pa2 = self.deformer("Iris" + side, pa, ["EyeBallX", "EyeBallY"], bounds, 5, 5, gaze)
                x0, y0, w, h = layer.bounds
                px = layer.details.get("cx", x0 + 0.5 * w)
                py = layer.details.get("cy", y0 + 0.5 * h)

                def iris_scale(x, y, s):
                    f = 1 + 0.131 * s["IrisSize"]
                    return px + (x - px) * f, py + (y - py) * f

                self.gaze_parents[side] = self.deformer(
                    "Pupil" + side, pa2, ["IrisSize"], bounds, 4, 4, iris_scale
                )
            pa2 = self.gaze_parents[side]

            def iris(x, y, s):
                k = s[opened]
                a = e.y + 0.13 * e.h
                return x, a + (y - a) * (0.88 + 0.12 * k) - 0.114 * e.h * s[smile]

            if role == "shine":

                def glint(x, y, s):
                    xx, yy = iris(x, y, s)
                    return xx + 0.033 * e.w * s["EyeShine"], yy - 0.022 * e.h * s["EyeShine"]

                return self.mesh(
                    layer,
                    pa2,
                    [opened, smile, "EyeShine"],
                    glint,
                    lambda s: smooth(s[opened], 0.092, 0.315),
                )
            return self.mesh(
                layer, pa2, [opened, smile], iris, lambda s: smooth(s[opened], 0.08, 0.295)
            )

        if role == "lower" or (role == "lash" and layer.details.get("upper")):

            def eyelid(x, y, s):
                k = s[opened]
                happy = s[smile]
                u = np.clip((x - e.x) / e.w, -0.67, 0.67)
                anchor = e.y + 0.164 * e.h
                # A separate thin strip moves with each eyelid margin.
                # Use the same anchor as the aperture at the contact line.
                rim = e.y + e.h * (0.448 - 0.52 * u * u if role == "lower" else -0.191 + 0.59 * u * u)
                carry = 1 - k * (1 - 0.15 * happy)
                factor = 1 - 0.31 * carry
                yy = rim + (y - rim) * factor + (anchor - rim) * 0.956 * carry
                yy -= happy * 0.115 * e.h * (1 - u * u * 4)
                return x, yy

            return self.mesh(
                layer, pa, [opened, smile], eyelid, lambda s: smooth(s[opened], 0.067, 0.246)
            )

        def eye(x, y, s):
            k = s[opened]
            happy = s[smile]
            anchor = e.y + 0.164 * e.h
            u = np.clip((x - e.x) / e.w, -0.7, 0.7)
            factor = 0.044 + 0.956 * k
            return x, anchor + (y - anchor) * factor * (1 - 0.15 * happy) - happy * 0.115 * e.h * (
                1 - u * u * 4
            )

        self.mesh(layer, pa, [opened, smile], eye, lambda s: smooth(s[opened], 0.054, 0.233))

    def bind_mouth(self, layer, pa):
        m = self.m.mouth

        def mouth(x, y, s):
            jaw = s["MouthOpenY"]
            smile = s["MouthForm"]
            curve = np.minimum(1.52, ((x - m.x) / max(1, m.w * 0.49)) ** 2)
            k = (0.092 + 0.908 * jaw * self.open) if layer.role != "lip" else 1 - 0.24 * jaw
            return m.x + (x - m.x) * (1 + 0.136 * smile - 0.084 * jaw), m.y + (
                y - m.y
            ) * k - 0.239 * m.h * curve * smile + 0.058 * m.h * jaw - 0.211 * m.h * s.get(
                "Tongue", 0
            ) * jaw

        def alpha(s):
            k = smooth(s["MouthOpenY"], 0.025, 0.14)
            return k if layer.role != "lip" else 1 - k

        self.mesh(
            layer,
            pa,
            ["MouthOpenY", "MouthForm"] + (["Tongue"] if layer.role == "tongue" else []),
            mouth,
            alpha,
        )

    def bind_hair(self, layer, pa):
        m = self.m
        d = self.d
        role = layer.role
        x0, y0, w, h = layer.bounds
        sg = -1 if layer.side == "R" else 1
        if role == "pin":

            def move(x, y, s):
                tall = h > 1.38 * w
                out = smooth(sg * (x - x0 - 0.5 * w), -0.098 * w, 0.44 * w)
                drop = smooth(y, y0 + 0.31 * h, y0 + 0.95 * h)
                # Only drift free ornaments. A tight gem stays fixed where
                # an overlapping strand would otherwise show a pin-shaped gap.
                cx = x0 + (0.5 - 0.18 * sg) * w
                cy = y0 + 0.47 * h
                f = drop if tall else (0.044 + 0.21 * out)
                tx, ty = rotate(x, y, cx, cy, 5.25 * f * self.flow * s["PinSwing"])
                if w > 0.58 * d:
                    flex = s["Wing"] * self.flow * out
                    tx = tx - 0.054 * (x - cx) * flex
                    ty = ty + 0.052 * (y - cy) * flex
                return tx, ty

            return self.mesh(layer, pa, ["PinSwing", "Wing"] if w > 0.58 * d else ["PinSwing"], move)
        if role == "fringe":

            def move(x, y, s):
                f = smooth(y, m.ey - d * 0.89, m.ey + 0.08 * d)
                f *= smooth(np.abs(x - m.center), 1.045 * d, 0.36 * d)
                yaw = s["AngleX"] * self.turn / 30
                pitch = s["AngleY"] * self.turn / 30
                f *= 0.87 + 0.13 * np.tanh((x - m.center) / (0.187 * d))
                offset = 0.054 * self.flow * s["HairFront"] + 0.087 * yaw
                return (
                    x + d * f * offset,
                    y + d * f * (0.012 * self.flow * s["HairFront"] - 0.064 * pitch),
                )

            self.mesh(layer, pa, ["HairFront", "AngleX", "AngleY"], move)
            return
        side = role == "lock"
        k = "HairSide" if side else "HairBack"
        end = k + "Tip"

        def move(x, y, s):
            f = smooth(y, m.ey + 0.03 * d, min(m.ey + 4.4 * d, max(m.ey + d, y0 + h)))
            damp = smooth(y, m.ey + 0.69 * d, min(m.ey + 5.63 * d, max(m.ey + 1.43 * d, y0 + h)))
            bend = 0.094 * f * s[k] + 0.164 * damp * s[end] + 0.113 * damp * s["Wind"]
            amount = self.flow * d * (1 if side else 0.826)
            return x + amount * bend, y + amount * (0.093 * bend * sg - 0.37 * bend * bend)

        self.mesh(layer, pa, [k, end, "Wind"], move)

    def binary(self):
        return write_moc(self.w, self.h, self.axes, self.meshes, self.warps)
