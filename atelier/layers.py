"""Recover an ordered, centre-registered set of painted layers.

Visible pixels are sourced from the illustration. A matched completion is used
under the occluder. If a returned plate drifts, reject it and use a limited
underlap. Targeted mouth and eyelid replacements remain separate drawables.
"""

from dataclasses import dataclass, field

import cv2 as cv
import numpy as np
from PIL import Image

from .vision import (
    ARM,
    BACK,
    BODY,
    BROW,
    EAR,
    EYE,
    FACE,
    FRONT,
    HAND,
    LIP,
    PIN,
    TAIL,
    NeedReview,
    analyze,
    box,
    close,
    closest_colors,
    grow,
    keep,
    parts,
)


def u8(a):
    return np.clip(a + 0.5, 0, 255).astype(np.uint8)


def blend(a, b, t):
    return u8(
        a.astype("float32") + (b.astype("float32") - a) * np.asarray(t, dtype="float32")[..., None]
    )


def pad(rect, extra, shape):
    x, y, w, h = rect
    a = max(0, int(x - extra))
    b = max(0, int(y - extra))
    return a, b, min(shape[1], int(x + w + extra)) - a, min(shape[0], int(y + h + extra)) - b


def scale_rgba(a, w, h):
    return np.array(Image.fromarray(a).resize((int(w), int(h)), Image.Resampling.LANCZOS))


def soft(m, s):
    return cv.GaussianBlur(m.astype("float32"), (0, 0), max(s, 0.33))


def smooth_weight(distance, radius):
    v = np.clip(1 - distance / max(1, radius), 0, 1)
    return v * v * (3 - 2 * v)


def fill_holes(mask):
    b = np.pad(mask.astype("uint8"), 1)
    cv.floodFill(b, None, (0, 0), 2)
    return b[1:-1, 1:-1] != 2


@dataclass
class Layer:
    id: str
    name: str
    role: str
    bounds: tuple
    pixels: np.ndarray
    side: str = ""
    mask: str = ""
    paint: str = "original"
    details: dict = field(default_factory=dict)

    def record(self):
        return dict(
            id=self.id,
            name=self.name,
            role=self.role,
            bounds=list(map(int, self.bounds)),
            side=self.side,
            mask=self.mask,
            paint=self.paint,
            details=self.details,
        )


def nice_fill(src, mask, hidden, radius=6):
    if not hidden.any():
        return src.copy()
    a = src.copy()
    # The local extension is confined to the overlap, never smeared across
    # the visible exterior of the drawing.
    x, y, w, h = pad(box(hidden), int(max(5, 2 * radius)), mask.shape)
    region = np.s_[y : y + h, x : x + w]
    valid = mask[region]
    if valid.any():
        scores = closest_colors(src[region], valid)
        miss = hidden[region]
        a[region][miss] = scores[miss]
    return a


def contour_eyelid(width, height, color, smile=False):
    w, h = max(12, round(width)), max(6, round(height))
    scale = 5
    tile = np.zeros((h * scale, w * scale, 4), "uint8")
    ink = tuple(map(int, color)) + (255,)
    x = np.linspace(0.04, 0.96, 64)
    u = (x - 0.5) / 0.46
    y = 0.5 + (1 - u * u) * (-0.29 if smile else 0.24)

    def xy(x, y):
        return np.int32(np.c_[x, y] * [scale * w, scale * h])

    path = np.vstack((xy(x, y - 0.11 * (1 - u * u)), xy(x, y + 0.076 * (1 - u * u))[::-1]))
    cv.fillPoly(tile, [path], ink, lineType=cv.LINE_AA)
    for i in range(2):
        cv.line(
            tile,
            (round((0.24 + i * 0.06) * w * scale), int(h * 0.6 * scale)),
            (round((0.14 + i * 0.05) * w * scale), int(h * 0.75 * scale)),
            ink,
            max(1, int(h * 0.073 * scale)),
            cv.LINE_AA,
        )
    return scale_rgba(tile, w, h)


def talking(width, height, ink):
    w, h = max(16, round(width)), max(8, round(height))
    im = np.zeros((h * 5, w * 5, 4), "uint8")
    t = np.linspace(0, 1, 72)

    def pts(x, y):
        return np.int32(np.c_[x, y] * [im.shape[1], im.shape[0]])

    a = np.sin(t * np.pi)
    path = np.vstack(
        [
            pts(0.065 + t * 0.87, 0.247 - 0.121 * a),
            pts(0.065 + t * 0.87, 0.247 + 0.663 * a**0.81)[::-1],
        ]
    )
    base = np.clip(np.array(ink, dtype="float32") * 0.61 + [86, 12, 25], 6, 230)
    cv.fillPoly(im, [path], tuple(map(int, base)) + (255,), lineType=cv.LINE_AA)
    x = t * 0.62 + 0.19
    tongue = np.vstack([pts(x, 0.65 - 0.19 * a), pts(x, 0.65 + 0.2 * a)[::-1]])
    cv.fillPoly(im, [tongue], (233, 134, 138, 255), lineType=cv.LINE_AA)
    teeth = np.vstack([pts(x, 0.216 - 0.035 * a), pts(x, 0.216 + 0.062 * a)[::-1]])
    cv.fillPoly(im, [teeth], (255, 239, 226, 255), lineType=cv.LINE_AA)
    cv.polylines(
        im, [path], True, tuple(map(int, ink)) + (255,), max(2, round(h * 0.225)), cv.LINE_AA
    )
    return scale_rgba(im, w, h)


def feature_crop(plate, feature, side="", limit=None):
    if plate is None:
        return None
    h, w = plate.shape[:2]
    x, y, a, b = feature.x, feature.y, feature.w, feature.h
    alpha = plate[..., 3]
    if np.mean(alpha > 140) > 0.41:
        return None
    m = alpha > 55
    if limit is not None:
        m[:, limit:] = False if side == "R" else m[:, limit:]
    if side == "L" and limit is not None:
        m[:, :limit] = False
    # Denoise strays, but preserve thin strokes near the main feature.
    rows, lab = parts(m, max(1, int(0.002 * a * b)))
    if not rows:
        return None
    i, r, c = max(rows, key=lambda row: row[1][4])
    if abs(c[0] - x) > max(1.1 * a, w * 0.1) or abs(c[1] - y) > max(1.8 * b, h * 0.1):
        return None
    mask = lab == i
    for j, (u, v, rw, rh, n), center in rows:
        if abs(center[0] - c[0]) < a * 0.66 and abs(center[1] - c[1]) < b * 0.68:
            mask |= lab == j
    x0, y0, ww, hh = box(mask)
    if not 0.4 < a / ww < 2.2 or hh > max(a * 0.91, b * 2.0) or hh < 0.035 * a:
        return None
    x0, y0, ww, hh = pad((x0, y0, ww, hh), 2, m.shape)
    result = plate[y0 : y0 + hh, x0 : x0 + ww].copy()
    result[..., 3] = np.where(grow(mask[y0 : y0 + hh, x0 : x0 + ww], 2), result[..., 3], 0)
    return result, (x0, y0, ww, hh)


class Stack:
    def __init__(self, src, extras=None, manual=None, strict=False):
        self.source = src
        self.manual = manual or {}
        self.extra = extras or {}
        self.h, self.w = src.shape[:2]
        self.alpha, self.labels, self.m, self.report = analyze(src, self.extra, manual, strict)
        self.d = self.m.distance
        self.rgb = src[:, :, :3].copy()
        self.solid = self.alpha > 0
        self.interior = self.alpha > 219
        self.y, self.x = np.ogrid[: self.h, : self.w]
        self.data = []
        self.report["plates"] = {}
        self.report["generated"] = []
        self.report["landmarks"] = self.m.as_json()
        self.report["regions"] = {}
        self.paint_count = 0

    def add(self, key, label, role, x, y, pixels, side="", mask="", paint="original", **info):
        x, y = round(float(x)), round(float(y))
        h, w = pixels.shape[:2]
        i = max(0, -x)
        j = max(0, -y)
        tile = pixels[j : min(h, self.h - y), i : min(w, self.w - x)]
        if tile.size == 0 or not np.any(tile[..., 3] > 9):
            return None
        q, z, r, t = pad(box(tile[..., 3] > 1), 1, tile.shape)
        tile = tile[z : z + t, q : q + r].copy()
        tile[tile[..., 3] == 0, :3] = 0
        if r < 2 or t < 2:
            return None
        layer = Layer(key, label, role, (x + i + q, y + j + z, r, t), tile, side, mask, paint, info)
        if any(k.id == key for k in self.data):
            raise ValueError("Duplicate part ID")
        self.data.append(layer)
        if paint == "completion":
            self.report["generated"].append(key)
        return layer

    def image(self, key, label, role, img, mask, side="", paint="original", **info):
        if not mask.any():
            return None
        x, y, w, h = pad(box(mask > 0), 1, mask.shape)
        if w * h == 0:
            return None
        pixels = np.dstack([img[y : y + h, x : x + w], mask[y : y + h, x : x + w].astype("uint8")])
        return self.add(key, label, role, x, y, pixels, side=side, paint=paint, **info)

    def check_plate(self, key, visible, mincov=0.39):
        p = self.extra.get(key)
        if p is None:
            return None
        solid = p[..., 3] > 72
        if solid.mean() > 0.957 or not solid.any() or visible.sum() < 12:
            self.report["plates"][key] = {"used": False, "reason": "empty-or-opaque"}
            return None
        overlap = float(np.count_nonzero(solid & visible) / max(1, visible.sum()))
        ok = overlap >= mincov
        self.report["plates"][key] = dict(used=bool(ok), overlap=round(overlap, 4))
        if not ok:
            self.report["warnings"].append(
                {"face": "素面", "back": "后发", "body": "身体", "fringe": "刘海"}.get(key, key)
                + "补画偏移过大，已保留可见原色并限制接缝延展。"
            )
        return p if ok else None

    def paint(self, visible, occluder, plate=None, underlap=0, horizon=0):
        # Underdraw only where a higher visible part will cover it. Keep the
        # reference image unmodified at the silhouette, including partial alpha.
        visible = visible & self.solid
        if not visible.any():
            return self.rgb, np.zeros_like(self.alpha), 0
        allow = occluder & self.interior & ~visible
        near = grow(visible, underlap) & allow if underlap >= 0.6 else np.zeros_like(visible)
        if plate is not None:
            near &= plate[..., 3] > 45
        rgb = nice_fill(self.rgb, visible, near, underlap + 2)
        alpha = np.where(visible, self.alpha, np.uint8(0))
        alpha[near] = 255
        used = 0
        if plate is not None:
            use = allow & (plate[..., 3] > 96)
            if horizon > 0:
                f = cv.distanceTransform((~visible).astype("uint8"), cv.DIST_L2, 3)
                use &= f < horizon
            if use.any():
                rgb[use] = plate[use, :3]
                alpha[use] = plate[use, 3]
                alpha[use & near] = 255
                used = int(use.sum())
                self.paint_count += used
        return rgb, alpha, used


def separate_eyes(stack, img, feature, side, mask):
    # Cut the original iris out of the eye, restore the white and keep a
    # stationary upper lash. The pupil receives an independent gaze deformer.
    h, w = mask.shape
    xx, yy = feature.x, feature.y
    left, top, ww, hh = pad(box(mask > 4), 1, mask.shape)
    if ww < 4 or hh < 4:
        return
    patch = img[top : top + hh, left : left + ww].copy()
    alpha = mask[top : top + hh, left : left + ww]
    y, x = np.ogrid[top : top + hh, left : left + ww]
    gray = cv.cvtColor(patch, cv.COLOR_RGB2GRAY)
    dist = (x - xx) / feature.w
    direction = 1 if side == "R" else -1
    center = xx + direction * feature.w * 0.06
    inside = (alpha > 100) & (abs(dist) < 0.345)
    yband = (y >= yy - feature.h * 0.013) & (y <= yy + feature.h * 0.4)
    dark = (gray < 190) & inside & yband
    weight = dark.sum(axis=0).astype("float32") * np.exp(
        -(((x.ravel() - center) / (feature.w * 0.274)) ** 2)
    )
    if weight.sum() > 0:
        center = round(float((weight * (x.ravel())).sum() / weight.sum()), 2)
    rows = np.flatnonzero(weight > max(0.19, weight.max() * 0.208))
    rad = float(
        np.clip(
            0.52 * (1 + rows[-1] - rows[0]) if len(rows) else feature.w * 0.22,
            feature.w * 0.131,
            feature.w * 0.284,
        )
    )
    cy = yy + feature.h * 0.088
    ellipse = ((x - center) / rad) ** 2 + ((y - cy) / (0.463 * feature.h)) ** 2 < 1.045
    # Pull a shallow arc out of the pupil region so the upper lashes remain fixed.
    iris = (
        ellipse
        & (alpha > 0)
        & (y > yy - feature.h * (0.213 + 0.055 * (1 - np.minimum(1, abs(x - center) / rad))))
    )
    if not iris.any():
        return
    base = patch.copy()
    white = (alpha > 140) & (gray > 196) & ~ellipse
    white_color = np.median(patch[white], axis=0) if white.sum() > 2 else np.array([251, 242, 239])
    whites = white_color - (np.clip(0.28 - (y - yy) / feature.h, 0, 1) * 36)[..., None]
    base[iris] = u8(np.broadcast_to(whites, base.shape)[iris])
    name = "画面左眼" if side == "R" else "画面右眼"
    prop = dict(cx=round(float(center), 3), cy=round(float(cy), 3), radius=round(rad, 3))
    stack.add(
        "Eye" + side,
        name + " · 眼白与睫线",
        "eye",
        left,
        top,
        np.dstack([base, alpha]),
        side,
        **prop,
    )
    stack.add(
        "Iris" + side,
        name + " · 眼珠与高光",
        "iris",
        left,
        top,
        np.dstack([patch, np.uint8(iris) * 255]),
        side,
        mask="Eye" + side,
        **prop,
    )
    # Keep the upper eyelash above the pupil even on partially closed eyes.
    # A single clipping mask otherwise lets the iris obscure the lash while
    # travelling through the upper half of the eye.
    top_edge = np.clip((yy - y) / max(1, 0.092 * feature.h) - 0.13, 0, 1)
    ink_level = np.clip((184 - gray.astype("float32")) / 45, 0, 1)
    top_mask = u8(alpha.astype("float32") * top_edge * ink_level)
    if np.count_nonzero(top_mask > 78) > 6:
        stack.add(
            "Lash" + side, name + " · 上睫线", "lash", left, top, np.dstack([patch, top_mask]), side
        )


def cut(stack):
    s = stack
    l = s.labels
    M = s.m
    d = s.d
    H, W = s.h, s.w
    X, Y = s.x, s.y
    u = (X - M.center) / d
    v = (Y - M.ey) / d
    alpha = s.alpha
    # A bright shirt, an eye white and a transparent hair gap can share a map
    # colour. Resolve the head neighbourhood before building the layer stack.
    core = ((u / 0.995) ** 2 + ((Y - M.jaw + 1.23 * d) / (1.224 * d)) ** 2) < 1
    forehead = (abs(u) < 1.3) & (v > -2.5) & (Y < M.jaw + 0.1 * d)
    lower = M.jaw - d * 0.73 * np.clip(abs((X - M.mouth.x) / d), 0, 1) ** 1.56
    profile = Y < lower
    visible_face = np.isin(l, [FACE, EYE, BROW, LIP]) & forehead & profile
    face_plate = s.check_plate("face", visible_face, 0.64)
    if face_plate is not None:
        blank = face_plate[..., 3] > 85
        jaw = box(blank)[1] + box(blank)[3]
        if abs(jaw - M.jaw) > 0.47 * d:
            face_plate = None
            s.report["plates"]["face"]["used"] = False
        else:
            profile = np.where(
                Y < M.ey + 0.27 * d, True, (blank & (Y < M.jaw + 0.05 * d)) | (Y < lower - 3)
            )
    face = np.isin(l, [FACE, EYE, BROW, LIP]) & forehead & profile
    face |= (l == BODY) & core & (v < 0.64)
    # Skin around the eyes is needed even when a segmentation model assigned
    # white sclera and coloured makeup to clothing.
    for e in (M.left, M.right):
        small = (np.abs(X - e.x) < 0.478 * e.w) & (np.abs(Y - e.y) < 0.51 * e.h)
        face |= small & (l != FRONT) & (l != PIN) & (l != BACK)
    if "map" not in s.extra:
        for e, name in [(M.left, "left"), (M.right, "right")]:
            e.w = max(e.w, 0.685 * d)
            e.h = max(e.h, 0.446 * d)
            if name not in s.manual:
                e.y += 0.053 * d
                e.x += d * (-0.043 if e is M.left else 0.043)
            face |= (np.abs((X - e.x) / e.w) / 0.592) ** 3 + (
                np.abs((Y - e.y) / e.h) / 0.60
            ) ** 3 < 1
    front = (l == FRONT) & ~face
    pin = (l == PIN) & (Y < M.shoulder + 1.1 * d) & (abs(u) < 2.12)
    pin = keep(pin, max(6, int(d * d * 0.0012)))
    front |= (l == PIN) & ~pin
    back = (l == BACK) & ~face
    # Ear tips are behind the crown. Keep a stud that touches an isolated
    # ear on its parent, separate from the larger pendants at the temples.
    ear = keep((l == EAR) & (Y < M.ey - 0.34 * d) & (abs(u) < 2.6), max(24, int(0.058 * d * d)), 2)
    if ear.any():
        pins, idx = parts(pin, max(2, int(0.001 * d * d)))
        touched = grow(ear, 0.035 * d)
        for index, (_, _, _, _, area), _ in pins:
            if area < 0.072 * d * d and (touched & (idx == index)).any():
                piece = idx == index
                ear |= piece
                pin &= ~piece
    tail = keep((l == TAIL) & (Y > M.jaw) & ~face, max(40, int(0.113 * d * d)), 4)
    hair = back | front
    body = s.solid & ~(face | pin | hair | ear | tail)
    bp = s.check_plate("body", body & (Y > M.shoulder), 0.68)
    fp = s.check_plate("fringe", front, 0.34)
    if fp is not None:
        # A brow on the semantic map can cross a lock. Recover the fringe edge.
        clipped = (fp[..., 3] > 162) & (Y < M.ey + 0.28 * d) & (abs(u) < 1.4) & (face | front)
        closecolor = np.max(np.abs(fp[..., :3].astype("int16") - s.rgb), axis=-1) < 69
        take = clipped & closecolor
        front |= take
        face &= ~take
    rear = s.check_plate("back", back | ((abs(u) > 1.15) & hair & (Y < M.waist)), 0.31)
    # Treat outer locks which pass behind the garment as rear hair, even if
    # the marker labelled both types identically.
    if bp is not None and rear is not None:
        under = (bp[:, :, 3] < 28) & front & (Y > M.jaw) & (abs(u) > 1.07) & (rear[..., 3] > 65)
        if fp is not None:
            under &= fp[:, :, 3] < 65
        front &= ~under
        back |= under
    if back.sum() < 5 and rear is not None:
        back = (rear[:, :, 3] > 96) & (Y > M.ey) & hair & ~grow(body, 2) & (abs(u) > 1.38)
        front &= ~back
    # Correct speckles instead of issuing tiny meshes.
    layerid = np.zeros_like(l)
    for k, mask in [(1, back), (2, front), (3, pin), (4, face), (5, body), (6, ear), (7, tail)]:
        layerid[keep(mask & s.solid, max(3, int(0.00042 * d * d)))] = k
    valid = layerid != 0
    if not valid.any():
        raise NeedReview("分区太小，无法组装。")
    lost = s.solid & ~valid
    if lost.any():
        layerid[lost] = closest_colors(layerid, valid)[lost]
    back, front, pin, face, body, ear, tail = [layerid == k for k in range(1, 8)]
    if face.sum() < d * d * 0.18:
        raise NeedReview("眼睛附近没有足够的脸部像素。请检查定位。")
    arms = keep(((l == ARM) | (l == HAND)) & body, max(15, int(0.02 * d * d)))
    from . import detail
    from .hands import find_palms

    palms = find_palms(s, arms) if "map" in s.extra else {}
    s.report["hands"] = {side: p.record() for side, p in palms.items()}
    palm_layers = []
    torso = body & ~arms
    if tail.any():
        # A narrow underlap follows the contact edge with the clothes. The
        # root is pinned there, while the fluffy tip can travel much farther.
        tail_rgb, tail_a, _ = s.paint(tail, body | back, None, round(0.143 * d))
        # A nearest pixel at the mask edge can be a cuff outline. Propagate
        # the interior coat instead, including under the moving cuff.
        core_tail = tail & ~grow(body, 0.069 * d) & s.interior
        seam = (tail_a > 0) & grow(body, 0.018 * d) & grow(core_tail, 0.257 * d)
        if core_tail.any() and seam.any():
            tail_rgb = nice_fill(s.rgb, core_tail, seam, 0.31 * d)
        tail_a[(l == HAND) & ~tail] = 0
        yy, xx = np.where(tail)
        sign = 1 if np.median(xx) >= M.center else -1
        ax, ay, aw, ah = box(tail)
        root_candidates = tail & grow(body, 0.064 * d)
        ry, rx = np.where(root_candidates)
        if len(ry) > 8:
            # Use the seam nearest hip height, avoiding an upturned tip.
            hip = M.waist + 0.78 * d
            band = abs(ry - hip) < np.min(abs(ry - hip)) + 0.38 * d
            pivot = [int(np.median(rx[band])), int(np.median(ry[band]))]
        else:
            pivot = [
                int(ax if sign == 1 else ax + aw),
                int(np.clip(M.waist + 0.78 * d, ay, ay + ah)),
            ]
        s.image(
            "Tail",
            "尾巴 · 尾根与尾尖",
            "tail",
            tail_rgb,
            tail_a,
            "R" if sign < 0 else "L",
            pivot=pivot,
            up=bool(pivot[1] > ay + 0.49 * ah),
        )
    if ear.any():
        for side, title, half in [("R", "左", X < M.center), ("L", "右", X >= M.center)]:
            patch = ear & half
            if patch.sum() >= 8:
                rgb, a, _ = s.paint(patch, front | back | pin, None, round(0.045 * d))
                s.image("Ear" + side, title + "侧 · 兽耳", "ear", rgb, a, side)
    # A flat source can still be previewed. In that case the visible, uncut
    # base below the head carries the breathing warp.
    if back.any():
        br, ba, used = s.paint(
            back, ~(back | ear | tail), rear, round(0.103 * d), 0 if rear is not None else 2 * d
        )
        if rear is not None:
            ba[(Y < M.ey - 1.18 * d) & ~back] = 0
        if rear is not None:
            # Preserve interior colour in uncovered strips behind the temples.
            band = cv.distanceTransform((~back).astype("uint8"), cv.DIST_L2, 3)
            band_weight = smooth_weight(band, d * 0.29) * (
                (Y > M.ey + 0.04 * d) & (Y < M.waist) & (ba > 20) & ~back
            )
            if band_weight.any():
                # Blur a weighted sum along the inner portion of the lock.
                # Nearest-colour extrusion here would drag isolated outlines
                # into a visible comb under shoulder rotation.
                pure = grow(back, -max(1, 0.024 * d)).astype("float32")
                spread = max(2.5, 0.119 * d)
                weight = soft(pure, spread)
                colors = cv.GaussianBlur(s.rgb.astype("float32") * pure[..., None], (0, 0), spread)
                nearcolor = colors / np.maximum(0.003, weight)[..., None]
                band_weight *= np.clip(weight / 0.09, 0, 1)
                br = blend(br, nearcolor, band_weight * 0.82)
            br = blend(
                br,
                rear[..., :3],
                (back & ~grow(back, -1) & (rear[..., 3] > 128) & (Y > M.ey + 0.3 * d)) * 0.59,
            )
        if rear is not None:
            for p in palms.values():
                if p.raised:
                    # A hallucinated long lock must not sprout from an isolated
                    # wrist. Only reconnect hair when it approaches the palm.
                    under = grow(p.area, max(4, 0.332 * d))
                    if not (under & back).any():
                        ba[under & ~back] = 0
                        continue
                    under &= grow(back, 0.16 * d)
                    band = soft(under, max(1, 0.023 * d))
                    br = blend(br, rear[..., :3], band)
                    ba = u8(ba * (1 - band) + np.minimum(s.alpha, rear[..., 3]) * band)
            lost = pin & (Y > M.ey + 0.16 * d) & ~grow(back, 0.052 * d)
            ba[lost] = 0
            # An occluded extension must end beneath another part.
            # Limit the painted extension to the trusted boundary of visible
            # locks. A full generated hair plate can invent a different cut
            # behind an opaque torso, then peek over it when the head tilts.
            far = cv.distanceTransform((~back).astype("uint8"), cv.DIST_L2, 3)
            lower = (arms | torso) & (Y > M.jaw - 0.045 * d) & ~back
            ba[lower] = u8(ba[lower] * smooth_weight(far[lower] - 0.079 * d, 0.153 * d))
            ba[(l == HAND) & (far > 0.06 * d)] = 0
            if "fabric" in s.extra and s.report["plates"]["back"].get("overlap", 0) > 0.78:
                detail.under_hair(s, br, ba, back, rear, front, arms, face, torso, tail, ear)
        s.image(
            "Back",
            "后发 · 补全内层",
            "back",
            br,
            ba,
            paint="repaired" if used else "original",
            restored=used,
        )
    apparel = []
    if torso.any():
        inner = (front | face | pin | arms) & (Y > M.ey + 0.19 * d)
        br, ba, used = s.paint(torso, inner, bp, round(0.11 * d))
        # The inpainted garment must not duplicate arms on their own tracks.
        if arms.any():
            ba[arms & ~grow(torso, max(3, d * 0.142))] = 0
        if bp is not None:
            # Trace the supplied completion through hair-covered shoulders and
            # the neck. Remove any original chin contour baked into the collar.
            legit = (bp[..., 3] > 38) & s.solid & ~ear & ~tail
            if arms.any():
                neararm = ~arms | grow(torso, max(3, d * 0.118))
                legit &= neararm
            use = legit & ((ba > 0) | neararm) if arms.any() else legit
            protect = grow(torso, -max(1, 0.029 * d)) & (Y > M.jaw + 0.056 * d)
            weight = soft(protect, 0.97)
            diff = np.abs(s.rgb.astype("int16") - bp[..., :3]).mean(2)
            weight *= np.where(diff > 70, 0.08, 1)
            weight *= ~grow(front | face | pin | back, round(0.094 * d))
            br = blend(bp[..., :3], s.rgb, np.where(use, weight, 1))
            ba = np.where(use, bp[..., 3], 0).astype("uint8")
            # Sparse jaw-line pixels in the class map are not a second neck.
            keep_source = (
                torso & (Y > M.shoulder + 0.4 * d) & (bp[..., 3] < 12) & ~grow(front | back, 2)
            )
            ba[keep_source] = alpha[keep_source]
        if bp is not None:
            # Continue the short neck cap beneath the chin. The centre remains
            # hidden even when head pitch exposes the far side of the neck.
            xlo = max(0, int(M.center - 0.49 * d))
            xhi = min(W, int(M.center + 0.49 * d))
            ylo = max(0, int(M.jaw - 0.57 * d))
            yhi = min(H, int(M.jaw + 0.005 * d))
            cap = ba[ylo:yhi, xlo:xhi] > 155
            if cap.size and cap.any():
                yy0 = np.argmax(cap, axis=0) + ylo
                ok = cap.any(0) & (yy0 > ylo + 1)
                if np.count_nonzero(ok) > 0.19 * d:
                    xs = np.arange(xlo, xhi)[ok]
                    rows = np.minimum(yhi - 1, yy0[ok] + max(1, int(0.031 * d)))
                    # Some completions follow the chin instead of drawing
                    # past it. Detect the inverted V at the first opaque row.
                    mid = abs(xs - M.center) < 0.08 * d
                    out = (abs(xs - M.center) > 0.22 * d) & (abs(xs - M.center) < 0.36 * d)
                    chin = bool(
                        mid.any()
                        and out.any()
                        and np.median(yy0[ok][mid]) - np.median(yy0[ok][out]) > 0.051 * d
                    )
                    if chin:
                        rows = np.minimum(H - 1, yy0[ok] + max(2, round(0.068 * d)))
                    for xx0, lo, sy in zip(xs, yy0[ok], rows):
                        if ba[sy, xx0] < 95:
                            continue
                        up = max(ylo, round(lo - 0.37 * d))
                        end = lo + 1
                        if chin and abs(xx0 - M.center) < 0.316 * d:
                            # Extend from shaded neck skin below the old outline.
                            # Keep the collar and both vertical contour lines.
                            pixels = br[lo : sy + 1, xx0]
                            ok_skin = (pixels[:, 0].astype(int) > pixels[:, 1].astype(int) + 6) & (
                                pixels[:, 0] > 120
                            )
                            if ok_skin.any():
                                sy = lo + int(np.flatnonzero(ok_skin)[-1])
                                end = sy + 1
                        ba[up:end, xx0] = max(int(ba[sy, xx0]), 205)
                        br[up:end, xx0] = br[sy, xx0]
        if palms:
            # A cloud body plate may include the hand. Never leave a second
            # set of fingers in the negative space behind the moving hand.
            for p in palms.values():
                hand = grow(p.area, max(2, round(d * 0.25)))
                if p.raised:
                    ba[hand & (Y <= p.wrist[1] + 0.285 * d) & ~torso] = 0
                    ba[hand & (Y <= p.wrist[1] + 0.068 * d)] = 0
                    continue
                if not hand.any():
                    continue
                # Estimate the garment from the trusted interior, discarding
                # even thin erroneous skin-colour pixels on the map boundary.
                region = hand & (Y >= p.wrist[1] - 0.13 * d) & grow(arms, max(4, 0.069 * d))
                x0, y0, w0, h0 = pad(box(region), round(0.58 * d), s.alpha.shape)
                sl = np.s_[y0 : y0 + h0, x0 : x0 + w0]
                ok = torso[sl] & (ba[sl] > 128) & ~grow(arms[sl], max(4, 0.059 * d))
                ok = keep(ok, max(8, int(0.03 * d * d)))
                if ok.any():
                    dst, idx = cv.distanceTransformWithLabels(
                        (~ok).astype("uint8"), cv.DIST_L2, 5, labelType=cv.DIST_LABEL_PIXEL
                    )
                    under = br[sl][ok][idx - 1]
                    under = cv.GaussianBlur(under, (0, 0), max(1, 0.028 * d))
                    contact = region[sl] & (dst < 0.196 * d)
                    br[sl][contact] = under[contact]
                    aa = smooth_weight(dst - 0.167 * d, max(2, 0.029 * d))
                    ba[sl][region[sl]] = u8(aa[region[sl]] * s.alpha[sl][region[sl]])
                else:
                    ba[region] = 0
        # The plate can contain a few disconnected flecks at the cuff.
        ba[~grow(keep(ba > 18, max(6, int(0.019 * d * d))), 1)] = 0
        apparel = detail.cloth(s, br, ba, torso, arms) or []
        s.image(
            "Body",
            "颈部与躯干",
            "body",
            br,
            ba,
            paint="repaired" if used else "original",
            restored=used,
        )
    if s.data and s.data[-1].role == "body":
        # The garment is in front of the lining, behind the forearms.
        start = len(s.data) - 1
        while start and s.data[start - 1].role in ("skirt", "veil"):
            start -= 1
        s.data.insert(start, s.data.pop())
    for side, text, mask in [("R", "画面左", X < M.center), ("L", "画面右", X >= M.center)]:
        arm = arms & mask
        if not arm.any():
            continue
        br, ba, used = s.paint(arm, (front | face | pin) & mask, bp, round(0.049 * d), 0.56 * d)
        if bp is not None:
            ba[~arm] = 0
            within = grow(arm, round(0.04 * d)) & (bp[..., 3] > 96) & (Y > M.ey + 0.7 * d)
            within &= ~tail
            ba[within] = np.maximum(ba[within], np.minimum(bp[..., 3][within], s.alpha[within]))
            w = soft(grow(arm, -round(0.017 * d)), 0.82) * (~grow(front | back, round(0.097 * d)))
            br = blend(bp[..., :3], s.rgb, np.where(bp[..., 3] > 40, w, 1))
        if side in palms:
            p = palms[side]
            sign = -1 if p.raised else 1
            delta = sign * (Y - p.wrist[1])
            shadow = grow(p.area, round(0.238 * d)) & (delta >= 0)
            # Root motion is zero in this overlap. It hides the seam without
            # putting a ghost of a moving fingertip on the sleeve.
            ha = np.where(shadow & arm, s.alpha, 0).astype("uint8")
            ha[~grow(p.area, 2)] = 0
            hr = s.rgb
            # With a separate hand matte the source already has full edge
            # definition. Resampling a new hand would change its proportions.
            native_hand = np.count_nonzero(p.area & (l == HAND)) > 0.83 * p.area.sum()
            if p.raised and bp is not None and not native_hand:
                # The painted arm plate often resolves fine fingertip edges
                # overlooked by a flat colour index, especially against hair.
                region = shadow & (bp[..., 3] > 2)
                mat, ids = parts(region, max(6, int(0.03 * d * d)))
                if mat:
                    ii = max(mat, key=lambda t: np.count_nonzero((ids == t[0]) & p.area))[0]
                    valid = ids == ii
                    overlap = (valid & p.area).sum() / p.area.sum()
                    if overlap > 0.88 and valid.sum() < 1.24 * p.area.sum():
                        ha = np.where(valid, bp[..., 3], 0).astype("uint8")
                        safe = grow(valid, -max(1, round(d * 0.025))) & p.area
                        hr = blend(bp[..., :3], s.rgb, soft(safe, 0.72) * 0.82)
            palm_layers.append((side, text, p, hr, ha))
            affected = grow(p.area | (ha > 0), max(2, round(0.061 * d)))
            if native_hand and not p.raised:
                sleeve = arm & (l == ARM)
                clear = (delta > 1) & (p.area | (ha > 0))
                ba[clear] = 0
                contact = clear & grow(sleeve, max(3, 0.053 * d)) & s.interior
                if contact.any():
                    br = nice_fill(br, sleeve, contact, 0.094 * d)
                    ba[contact] = 255
            else:
                ba[affected & (delta > 1)] = 0
            if p.raised and native_hand:
                wrist_patch = (delta <= 1) & (delta > -0.27 * d) & grow(p.area, 0.29 * d) & arm
                br[wrist_patch] = s.rgb[wrist_patch]
                ba[wrist_patch] = s.alpha[wrist_patch]
            elif p.raised and bp is not None:
                wrist_patch = (delta <= 1) & (delta > -0.16 * d) & grow(p.area, 0.127 * d)
                br[wrist_patch] = bp[wrist_patch, :3]
                ba[wrist_patch] = bp[wrist_patch, 3]
        if hasattr(s, "cape_seam"):
            # A cape casts a broad shadow. Ease from the unshaded,
            # hidden upper arm back to the visible, shaded forearm.
            ba[s.cape_seam & mask] = 0
            deposit = (ba > 1) & (s.cape_lining[..., 3] > 170) & (s.cape_soft > 0.005)
            if deposit.any():
                value = s.cape_soft[deposit, None]
                br[deposit] = u8(br[deposit] * (1.0 - value) + s.cape_lining[deposit, :3] * value)
        s.image(
            "Arm" + side,
            text + " · 手臂与袖口",
            "arm",
            br,
            ba,
            side,
            paint="repaired" if used else "original",
            restored=used,
        )
    s.data.extend(apparel)
    # A clean face extends behind strands. The contour at the lower jaw must
    # remain a hard edge, so do not feather it into the neck.
    fr, fa, used = s.paint(face, (front | pin) & forehead, face_plate, round(0.1 * d))
    if face_plate is not None:
        # Preserve facial details from the original, except at the border
        # where contamination from the previously visible hair would appear.
        diff = np.abs(s.rgb.astype("int16") - face_plate[..., :3]).mean(2)
        zone = grow(face, -max(1, round(0.04 * d))) & (abs(u) < 0.82) & (v > -0.37)
        protection = soft(zone, max(1, 0.026 * d)) * np.clip((85 - diff) / 39, 0, 1)
        protection *= ~grow((l == BROW) | front, round(0.026 * d))
        fr = blend(face_plate[..., :3], s.rgb, protection)
        fa = face_plate[..., 3].copy()
        fa[~s.solid] = 0
        # Remove isolated alpha noise below the chin on generated blank faces.
        fa[(Y > M.jaw + 0.21 * d) | (Y < M.ey - 2.7 * d) | (abs(u) > 1.72)] = 0
        islands = keep(fa > 8, max(8, int(d * d * 0.003)), 3)
        if islands.any():
            fa[~grow(islands, 1)] = 0
    if "map" not in s.extra:
        fr = s.rgb.copy()
        fa = s.alpha.copy()
    else:
        fr = fr.copy()
    remove = np.zeros_like(face)
    eyes = []
    fitted_lashes = set()
    brows = []
    for e, side in [(M.left, "R"), (M.right, "L")]:
        sx = (X - e.x) / e.w
        sy = (Y - e.y) / e.h
        zone = (abs(sx) < 0.624) & (sy > -0.74) & (sy < 0.68)
        region = (sx / 0.534) ** 2 + ((sy + 0.023) / 0.54) ** 2 < 1
        frommap = (l == EYE) & zone
        if "map" in s.extra and frommap.sum() > 0.092 * e.w * e.h:
            shape = fill_holes(close(frommap, max(1, 0.027 * d)))
            shape |= region & ((l == BODY) | (l == FACE)) & (abs(sx) < 0.405)
            shape = grow(shape, max(1, 0.012 * d))
        else:
            region = (np.abs(sx) / 0.582) ** 3 + (np.abs(sy) / 0.58) ** 3 < 1
            shape = region
        shape &= (face | core) & zone
        if "map" not in s.extra:
            from .eyes import fit_local_lashes, local_eye

            measured = fit_local_lashes(stack, e, side)
            if measured is not None:
                fitted_lashes.add(side)
            else:
                measured = local_eye(stack, e, side)
            if measured is not None:
                shape = measured
        browmask = (l == BROW) & (abs(sx) < 0.65) & (sy < -0.54) & (sy > -1.44)
        # Keep ambiguous brows on an unsplit local drawing. A bang should
        # never move as a separate eyebrow.
        browmask = grow(browmask, 1) & face & (fa > 20)
        if "map" in s.extra and browmask.any():
            # Exclude the translucent eyelid crease from the eyebrow curve.
            browmask = keep(browmask, max(2, int(d * 0.046)), 2)
        if browmask.sum() > 0.3 * e.w * e.h:
            browmask = np.zeros_like(face)
        if browmask.any():
            # Keep skin wedges from riding the eyebrow through the fringe.
            grey = cv.cvtColor(s.rgb, cv.COLOR_RGB2GRAY)
            browmask &= (grey < 195) | (l == BROW)
            brows.append((side, browmask))
        isolated = feature_crop(s.extra.get("eyes"), e, side, round(M.center))
        ink = s.rgb
        eye_mask = None
        if isolated is not None:
            tile, (x0, y0, w0, h0) = isolated
            if abs(x0 + w0 * 0.5 - e.x) < 0.19 * d and abs(y0 + h0 * 0.5 - e.y) < 0.15 * d:
                eye_mask = np.zeros_like(alpha)
                eye_mask[y0 : y0 + h0, x0 : x0 + w0] = tile[..., 3]
                # Highlights on the real face are kept when the reference
                # aligns. Use the lifted eye rims under overlapping strands.
                ink = s.rgb.copy()
                section = np.s_[y0 : y0 + h0, x0 : x0 + w0]
                ink[section] = blend(tile[..., :3], ink[section], 0.27)
                shape |= eye_mask > 43
        if eye_mask is None:
            eye_mask = np.uint8(np.clip(soft(grow(shape, 1), 0.62) * 255, 0, 255))
        remove |= (grow(shape, round(0.019 * d)) if "map" in s.extra else shape) | grow(browmask, 1)
        if eye_mask.max() <= 14:
            raise NeedReview("眼部区域为空，请校准眼位。")
        eyes.append((side, e, eye_mask, ink))
        s.report["plates"]["eyes" + side] = {"used": ink is not s.rgb}
    lip = M.mouth
    mw = lip.w
    mh = lip.h
    mx = (X - lip.x) / mw
    my = (Y - lip.y) / mh
    mouth_area = (abs(mx) < 0.595) & (my > -0.49) & (my < 0.87)
    mouth_area &= face
    if not mouth_area.any():
        raise NeedReview("嘴部超出脸部区域。请核对嘴和下巴的定位。")
    remove |= grow(mouth_area, 2)
    # Replace skin only in expression corridors. Use a centred inpaint patch
    # for the entire eye to keep a second line from appearing during closure.
    changes = remove & (fa > 0)
    if not changes.any():
        raise NeedReview("表情区域未覆盖脸部，请核对定位后重试。")
    x, y, w, h = pad(box(changes), round(0.1 * d), fa.shape)
    sl = np.s_[y : y + h, x : x + w]
    target = fr[sl]
    fixed = cv.inpaint(
        target, (changes[sl] * 255).astype("uint8"), min(12, max(2, d * 0.057)), cv.INPAINT_NS
    )
    if face_plate is not None:
        good = changes[sl] & (face_plate[sl][..., 3] > 92)
        # Neutralize a generated skin tone using surrounding visible pixels.
        # Facial plates can be a different colour temperature from the base.
        plate = face_plate[sl][..., :3].astype("float32")
        diff = target.astype("float32") - plate
        ok = (
            face[sl]
            & ~grow(changes[sl], 2)
            & (face_plate[sl][..., 3] > 174)
            & (abs(diff).max(2) < 48)
            & (target[..., 0] > 110)
        )
        if ok.sum() >= 12:
            # A normalized local mean is continuous across the unpainted gap.
            sigma = max(3.5, d * 0.181)
            denom = soft(ok, sigma)
            estimate = cv.GaussianBlur(diff * ok[..., None], (0, 0), sigma)
            offset = estimate / np.maximum(denom, 0.026)[..., None]
            plate += np.clip(offset, -31, 31)
        # Inpaint the lip alone on the original complexion. Replacing the
        # entire lip zone with plate pixels leaves a box during mouth motion.
        low = grow(mouth_area[sl], max(2, round(0.032 * d)))
        use = good & ~low
        fixed[use] = u8(plate[use])
        used += int(good.sum())
        s.paint_count += int(good.sum())
    else:
        # Estimate neutral complexion from both cheeks (useful for dense lashes).
        samples = face & ~changes & (abs(u) < 0.48) & (v > 0.14) & (Y < lip.y)
        if samples.sum() > 10:
            skin = np.median(s.rgb[samples], axis=0)
            near_color = np.linalg.norm(target.astype("float32") - skin, axis=-1)
            ok = (
                (near_color < 67)
                & ~grow(changes[sl], max(1, d * 0.017))
                & (target[..., 0] >= target[..., 1])
            )
            if fitted_lashes:
                # Sample actual cheeks and forehead rather than adjacent pale
                # bangs when restoring the skin exposed during a blink.
                pixel = target.astype("float32")
                warmth = pixel[..., 0] - pixel[..., 2]
                reliable = (
                    ok & (warmth >= min(4, float(skin[0] - skin[2]) * 0.35)) & (near_color < 49)
                )
                if np.count_nonzero(reliable) > max(60, 0.024 * d * d):
                    ok = reliable
                    skin = np.median(target[ok], axis=0)
            radius = max(2.2, d * 0.165)
            den = soft(ok, radius)
            accum = cv.GaussianBlur(target.astype("float32") * ok[..., None], (0, 0), radius)
            local = (accum + skin * 0.021) / (den[..., None] + 0.021)
            if fitted_lashes:
                # Use the true neighbouring colour to continue hair over the
                # pointed wing. Use the cheek estimate under the iris itself.
                xx = np.arange(x, x + w, dtype="float32")[None, :]
                match = np.minimum.reduce(
                    [
                        np.clip((0.465 - direction * (xx - eye.x) / eye.w) / 0.164, 0, 1)
                        for eye, label, direction in [(M.left, "R", -1), (M.right, "L", 1)]
                        if label in fitted_lashes
                    ]
                )
                local = fixed.astype("float32") + (local - fixed) * match[..., None]
            lipmask = grow(mouth_area[sl], max(3, round(0.028 * d)))
            fixed[~lipmask] = u8(local[~lipmask])
    if face_plate is not None:
        weight = np.minimum(1, soft(changes[sl], max(0.88, 0.013 * d)) * 1.48)
        weight = np.maximum(weight, 1.0 * grow(changes[sl], -2))
    else:
        # Feather outward onto the surrounding skin without letting original
        # iris pigment survive inside the expression corridor.
        sigma = max(0.8, d * 0.012)
        weight = np.minimum(1, soft(changes[sl], sigma) * 1.33)
    fr[sl] = blend(target, fixed, weight)
    # Preserve tiny original cheek details outside the eyelid corridor.
    # A clean-face plate often erases moles, sequins and a single freckle.
    if face_plate is not None:
        marks = (cv.cvtColor(s.rgb, cv.COLOR_RGB2GRAY) < 131) & face & (fa > 178)
        rows, ids = parts(marks, max(2, int(0.00012 * d * d)))
        for i, (x0, y0, ww, hh, n), (cx, cy) in rows:
            if not (0.12 * d < cy - M.ey < 0.57 * d and 0.28 * d < abs(cx - M.center) < 0.915 * d):
                continue
            if max(ww, hh) > 0.077 * d or n < 0.32 * ww * hh or not 0.46 < ww / hh < 2.03:
                continue
            mark = grow(ids == i, max(1, 0.007 * d))
            if (mark & (front | pin | (l == EYE))).any():
                continue
            fr[mark] = s.rgb[mark]
    nose = detail.nose(s, fr, fa)
    s.image(
        "Face",
        "面部 · 素面与补绘",
        "face",
        fr,
        fa,
        paint="repaired" if used else "original",
        restored=used,
    )
    if nose:
        s.add("Nose", "鼻尖 · 受光", "nose", *nose)
    detail.occlusion(s, front, fa)
    # A subtle cheek tint is separately controllable and defaults to invisible.
    blush = np.zeros_like(alpha)
    for e in (M.left, M.right):
        yn = np.exp(-(((Y - (e.y + 0.296 * d)) / (0.124 * d)) ** 2))
        xn = np.exp(-(((X - e.x) / (0.247 * d)) ** 2))
        blush = np.maximum(blush, u8(115 * yn * xn))
    blush[fa < 115] = 0
    s.image(
        "Flush",
        "双颊 · 暖色",
        "blush",
        np.broadcast_to(np.uint8([255, 107, 114]), s.rgb.shape),
        blush,
        paint="procedural",
    )
    for side, e, eye_mask, ink in eyes:
        if not detail.detailed_eye(s, e, side, eye_mask):
            separate_eyes(s, ink, e, side, eye_mask)
        closed = feature_crop(s.extra.get("closed"), e, side, round(M.center))
        if closed:
            tile, (x0, y0, w0, h0) = closed
            q = int(np.clip(w0, e.w * 0.8, e.w * 1.03))
            r = max(4, round(h0 * q / w0))
            tile = scale_rgba(tile, q, r)
            tag = "completion"
        else:
            q = max(9, round(e.w * 1.04))
            r = max(5, round(0.498 * e.h))
            colors = s.rgb[eye_mask > 100]
            color = np.percentile(colors, 12, axis=0) if len(colors) > 1 else [59, 32, 48]
            if side in fitted_lashes:
                from .eyes import resting_lash

                band = (eye_mask > 140) & (Y < e.y + 0.005 * d)
                tones = s.rgb[band]
                if len(tones):
                    light = tones @ np.float32([0.299, 0.587, 0.114])
                    color = np.median(tones[light <= np.percentile(light, 29)], axis=0)
                q = max(12, round(e.w * 1.034))
                r = max(7, round(e.h * 0.534))
                tile = resting_lash(q, r, color, side)
            else:
                tile = contour_eyelid(q, r, color)
            tag = "procedural"
        s.add(
            "Lid" + side,
            ("左" if side == "R" else "右") + " · 闭眼线",
            "lid",
            e.x - q * 0.5,
            e.y + 0.175 * e.h - r * 0.52,
            tile,
            side,
            paint=tag,
        )
        detail.smile_lid(s, e, side)
    for side, mask in brows:
        if fp is not None and detail.brow_layer(s, side, mask):
            continue
        s.image(
            "Brow" + side,
            ("左" if side == "R" else "右") + " · 眉形",
            "brow",
            s.rgb,
            np.where(mask, s.alpha, 0),
            side,
        )
    baseline = ((mx / 0.56) ** 2 + ((my - 0.053) / 0.53) ** 2 < 1) & face
    # Fall off into real skin instead of rotating an opaque rectangular patch.
    lipalpha = u8(np.minimum(1, soft(baseline, max(1.25, d * 0.017)) * 1.17) * 255)
    s.image("Lip", "原画唇线", "lip", s.rgb, lipalpha)
    opened = feature_crop(s.extra.get("mouth"), lip)
    if opened:
        tile, (x0, y0, ww, hh) = opened
        ww = int(np.clip(ww, 0.64 * mw, 1.1 * mw))
        hh = round(np.clip(hh, 0.31 * ww, 0.772 * ww))
        tile = scale_rgba(tile, ww, hh)
        tag = "completion"
    else:
        ww = round(mw)
        hh = max(8, round(ww * 0.557))
        lipcolors = s.rgb[mouth_area]
        ink = np.percentile(lipcolors, 3, axis=0)
        tile = talking(ww, hh, np.minimum(ink, [141, 70, 79]))
        tag = "procedural"
    if not detail.mouth_parts(s, tile, lip.x - ww / 2, lip.y - hh * 0.355, tag):
        s.add(
            "Mouth", "开口 · 口腔与舌", "mouth", lip.x - ww / 2, lip.y - hh * 0.355, tile, paint=tag
        )
    # Relative motion vanishes at the locks' root. A few covered texels at the
    # boundary keep the silhouette continuous when the character turns.
    if front.any():
        hairRGB, hairAlpha, used = s.paint(front, pin, fp, round(0.048 * d), 0.58 * d)
        if fp is not None:
            reliable = hairAlpha > 72
            supplement = (fp[..., 3] > 93) & (Y > M.ey + 0.285 * d) & s.solid & ~pin
            underside = supplement & (~reliable)
            match = (abs(u) > 0.63) & ~tail & ~ear & (~body | grow(front, max(2, d * 0.038)))
            use = underside & match
            hairRGB[use] = fp[use, :3]
            hairAlpha[use] = fp[use, 3]
        hairAlpha[pin & (Y > M.ey + 0.09 * d) & ~grow(front, 0.047 * d)] = 0
        if fp is not None:
            # A translucent eyebrow crossing a bang is frequently classified
            # as a hole. Fill it from the independent fringe plate.
            crossing = grow(l == BROW, 1) & (fp[..., 3] > 152) & grow(front, 0.052 * d) & ~pin
            hairRGB[crossing] = fp[crossing, :3]
            hairAlpha[crossing] = fp[crossing, 3]
        hairRGB, hairAlpha = detail.front_plate(s, fp, hairRGB, hairAlpha, front, pin, arms)
        separate = ((Y > M.ey - 0.045 * d) & (abs(u) > 0.58)) | (Y > M.ey + 0.48 * d)
        # A small overlapping strip where the upper lock meets the crown.
        overlap = (Y <= M.ey + 0.052 * d) | ((abs(u) < 0.638) & (Y < M.ey + 0.58 * d))
        sides = separate & (hairAlpha > 0)
        top = keep(((~separate) | overlap) & (hairAlpha > 0), max(7, int(0.004 * d * d)), 2)
        sides |= (hairAlpha > 0) & ~top
        for side, title, half in [("R", "左", X < M.center), ("L", "右", X >= M.center)]:
            mask = keep(sides & half, max(7, int(d * d * 0.002)))
            if mask.any():
                s.image(
                    "Lock" + side,
                    title + "侧 · 发束",
                    "lock",
                    hairRGB,
                    np.where(mask, hairAlpha, 0),
                    side,
                )
        if top.any():
            s.image(
                "Fringe",
                "头顶与刘海",
                "fringe",
                hairRGB,
                np.where(top, hairAlpha, 0),
                paint="repaired" if used else "original",
                restored=used,
            )
    if pin.any():
        for side, title, half in [("R", "左", X < M.center), ("L", "右", X >= M.center)]:
            m = pin & half
            if m.sum() > 7:
                detail.ornament(s, side, s.rgb, m)
    for side, name, p, hr, ha in palm_layers:
        if ha.any():
            s.image(
                "Hand" + side,
                name + (" · 张掌" if p.raised else " · 手腕"),
                "hand",
                hr,
                ha,
                side,
                **p.record(),
            )
    if "map" not in s.extra:
        # Without a re-painted back plate the silhouette has to remain
        # continuous. Keep the clean face in the common skin and drive that
        # skin through a localised grid. Expressions still have real layers.
        base = s.rgb.copy()
        base[sl] = fr[sl]
        s.data = [
            p
            for p in s.data
            if p.role in ["eye", "lid", "iris", "lash", "brow", "lip", "mouth", "blush"]
        ]
        s.image("Canvas", "局部网格 · 联动底稿", "paper", base, s.alpha, paint="local")
        s.data.insert(0, s.data.pop())
        s.report["warnings"].append(
            "本地草稿保留连贯底稿，五官分层。独立发束与遮挡补画需要云端精拆。"
        )
    pieces = {p.id for p in s.data}
    if not {"EyeR", "EyeL", "IrisR", "IrisL", "LidR", "LidL", "Lip", "Mouth"} <= pieces:
        raise NeedReview("未获得完整的双眼或口型。请检查眼、嘴位置并调整后重试。")
    s.report["landmarks"] = s.m.as_json()
    s.report["underpaintPixels"] = s.paint_count
    s.report["layers"] = len(s.data)
    s.report["regions"] = {x.id: int(np.count_nonzero(x.pixels[..., 3] > 80)) for x in s.data}
    return s


def separate(src, extras=None, manual=None, strict=False):
    return cut(Stack(src, extras, manual, strict))
