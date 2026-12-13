"""Character-specific registration, facial landmarks and visibility masks.

Input convention: unassociated RGBA, full source-canvas coordinates. A small bundled MIT cascade refines frontal faces locally.
There are no runtime model downloads. Local analysis is a conservative fallback for
frontal, single-subject illustrations. Semantic maps take priority when present.
"""

from __future__ import annotations

import io
import math
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

cv.setNumThreads(2)
cv.ocl.setUseOpenCL(False)
MAX_PIXELS = 32_000_000
MAX_BYTES = 30 * 1024 * 1024
BG, BACK, FRONT, PIN, FACE, EYE, BROW, LIP, BODY, ARM, HAND, EAR, TAIL = range(13)
PALETTE = np.array(
    [
        (0, 0, 0),
        (0, 0, 255),
        (0, 255, 255),
        (128, 0, 255),
        (255, 255, 0),
        (0, 255, 0),
        (255, 128, 0),
        (255, 0, 0),
        (255, 255, 255),
        (255, 0, 255),
        (128, 64, 0),
        (255, 128, 144),
        (0, 128, 64),
    ],
    np.uint8,
)
RATIOS = ((2, 3), (3, 4), (4, 5), (1, 1), (9, 16), (3, 2), (4, 3), (5, 4), (16, 9), (1, 4), (4, 1))


class NeedReview(ValueError):
    """The submitted image needs an explicit correction before proceeding."""


def rgba(f, limit=2880, *, optional=False):
    if isinstance(f, (bytes, bytearray)):
        if len(f) > MAX_BYTES:
            raise NeedReview("图片请控制在 30 MB 以内。")
        f = io.BytesIO(f)
    elif Path(f).stat().st_size > MAX_BYTES:
        raise NeedReview("图片请控制在 30 MB 以内。")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(f, formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > MAX_PIXELS or min(im.size) < 64 or max(im.size) > 8192:
                raise NeedReview(
                    "请使用最短边至少 64 像素、长边不超过 8192 像素且不超过 3200 万像素的图片。"
                )
            if getattr(im, "n_frames", 1) != 1:
                raise NeedReview("请选择一张静帧插画。")
            im = ImageOps.exif_transpose(im).convert("RGBA")
            if limit and max(im.size) > limit:
                im.thumbnail((limit, limit), Image.Resampling.LANCZOS)
            # Keep tall full-length models sharp without unbounded quadratic memory.
            if limit is not None and im.width * im.height > 4_250_000:
                r = math.sqrt(4_250_000 / (im.width * im.height))
                im.thumbnail(
                    (max(1, int(im.width * r)), max(1, int(im.height * r))), Image.Resampling.LANCZOS
                )
            a = np.array(im)
    # A full-canvas blink, mouth or tiny glint can contain fewer than
    # 256 painted pixels. Only the source portrait has a minimum area.
    if not optional and (a[..., 3] > 80).sum() < (8 if limit is None else 256):
        raise NeedReview("画稿几乎完全透明，请检查文件。")
    return a


def png(a, quality=4):
    b = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(a).astype(np.uint8)).save(b, "PNG", compress_level=quality)
    return b.getvalue()


def save(f, a):
    p = Path(f)
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_bytes(png(a))


def box(m):
    x, y, w, h = cv.boundingRect(np.asarray(m, dtype=np.uint8))
    return int(x), int(y), int(w), int(h)


def ellipse(r):
    q = 2 * max(0, round(r)) + 1
    return cv.getStructuringElement(cv.MORPH_ELLIPSE, (q, q))


def grow(m, r):
    if abs(r) < 0.5:
        return m.astype(bool)
    return (cv.dilate if r > 0 else cv.erode)(m.astype("uint8"), ellipse(abs(r))) > 0


def close(m, r):
    return cv.morphologyEx(m.astype("uint8"), cv.MORPH_CLOSE, ellipse(r)) > 0


def parts(m, minimum=1):
    n, lab, stat, cent = cv.connectedComponentsWithStats(m.astype(np.uint8), 8)
    valid = np.flatnonzero(stat[1:, 4] >= minimum) + 1
    return [(int(i), tuple(map(int, stat[i])), cent[i].tolist()) for i in valid], lab


def keep(m, minimum=1, count=9999):
    rows, lab = parts(m, minimum)
    good = np.zeros(lab.max() + 1, np.uint8)
    for i, _, _ in sorted(rows, key=lambda a: -a[1][-1])[:count]:
        good[i] = 1
    return good[lab] > 0


def nearest(seed):
    if not seed.any():
        raise ValueError("No valid pixels")
    d, l = cv.distanceTransformWithLabels(
        (~seed).astype("uint8"), cv.DIST_L2, 5, labelType=cv.DIST_LABEL_PIXEL
    )
    return d, l - 1


def closest_colors(src, valid):
    if not valid.any():
        return np.zeros_like(src)
    _, idx = nearest(valid)
    return src[valid][idx]


def matte(src):
    h, w = src.shape[:2]
    a = src[:, :, 3]
    if np.mean(a < 60) > 0.025:
        clean = keep(a > 4, max(4, w * h // 230000))
        return np.where(clean, a, 0).astype("uint8"), "alpha"
    rgb = src[:, :, :3].astype("float32")
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    co = np.median(border, axis=0)
    spread = np.linalg.norm(border - co, axis=-1)
    if np.percentile(spread, 67) > 38:
        return np.full((h, w), 255, "uint8"), "scene"
    d = np.linalg.norm(rgb - co, axis=-1)
    threshold = max(9, min(37, np.percentile(spread, 67) + 9))
    _, lab, stat, _ = cv.connectedComponentsWithStats((d < threshold).astype("uint8"), 8)
    touched = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    lut = np.ones(len(stat), np.uint8)
    lut[touched] = 0
    lut[0] = 1
    foreground = keep(lut[lab] > 0, max(3, w * h // 130000))
    if foreground.mean() < 0.045:
        return np.full((h, w), 255, "uint8"), "scene"
    base = cv.GaussianBlur(foreground.astype("float32"), (0, 0), 0.58)
    return np.uint8(np.clip(255 * base, 0, 255)), "matte"


def canvas(a, ratio=None):
    h, w = a.shape[:2]
    p, q = (
        min(RATIOS, key=lambda r: abs(math.log((w / h) / (r[0] / r[1]))))
        if not ratio
        else map(int, ratio.split(":"))
    )
    # Preserve proportional output. Do not stretch a portrait to fill a square.
    if abs(w * q - h * p) < max(p, q) + 1:
        return a.copy(), f"{p}:{q}", (0, 0, w, h)
    scale = max(w / p, h / q)
    H, W = round(scale * q), round(scale * p)
    if max(W, H) > 4200:
        raise NeedReview("画面过于狭长，请先裁到角色附近。")
    b = np.zeros((H, W, 4), "uint8")
    left = (W - w) // 2
    top = (H - h) // 2
    b[top : top + h, left : left + w] = a
    return b, f"{p}:{q}", (left, top, w, h)


def align_output(a, shape, rect, nearest_mode=False):
    H, W = shape[:2]
    x, y, w, h = rect
    if abs(math.log((a.shape[1] / a.shape[0]) / (W / H))) > 0.18:
        raise NeedReview("返回图片比例与任务不符，请检查通道的参考图和比例选项。")
    if (a.shape[0], a.shape[1]) != (H, W):
        mode = Image.Resampling.NEAREST if nearest_mode else Image.Resampling.LANCZOS
        a = np.array(Image.fromarray(a).resize((W, H), mode))
    return a[y : y + h, x : x + w].copy()


@dataclass
class Eye:
    x: float
    y: float
    w: float
    h: float


@dataclass
class Marks:
    left: Eye  # screen left, character's anatomical right
    right: Eye
    mouth: Eye
    jaw: float
    head_top: float
    center: float
    shoulder: float
    waist: float
    distance: float
    certainty: float
    mode: str

    @property
    def ey(self):
        return 0.5 * (self.left.y + self.right.y)

    def as_json(self):
        return {
            k: (
                {n: round(float(z), 3) for n, z in v.items()}
                if isinstance(v, dict)
                else v
                if isinstance(v, str)
                else round(float(v), 3)
            )
            for k, v in asdict(self).items()
        }


def palette_map(a):
    h, w = a.shape[:2]
    rgb = a[:, :, :3].astype("float32")
    labels = np.zeros((h, w), "uint8")
    best = np.full((h, w), 1e9, "float32")
    for k, v in enumerate(PALETTE):
        d = np.sum((rgb - v) ** 2, axis=2)
        take = d < best
        labels[take] = k
        best[take] = d[take]
    labels[a[:, :, 3] < 55] = BG
    region = labels > BG
    if (
        region.mean() < 0.023
        or np.mean(best[region] < 85**2) < 0.76
        or np.mean(labels == FACE) < 0.001
    ):
        raise NeedReview("分区结果没有可信的面部色块。已保留任务，可用原画校准或换图。")
    return labels


def register_map(labels, alpha):
    ref = alpha >= 100
    if ref.mean() > 0.975:
        return labels, 1.0
    h, w = alpha.shape
    src = labels > 0

    def score(m):
        return np.count_nonzero(ref & m) / max(1, np.count_nonzero(ref | m))

    best = score(src)
    if best > 0.972:
        return labels, best
    x, y, a, b = box(keep(ref, max(5, w * h // 10000)))
    x1, y1, a1, b1 = box(keep(src, max(5, w * h // 10000)))
    if not a1 * b1:
        return labels, 0.0
    sx, sy = a / a1, b / b1
    if 0.68 < sx < 1.48 and 0.68 < sy < 1.48:
        M = np.float32([[sx, 0, x - x1 * sx], [0, sy, y - y1 * sy]])
        new = cv.warpAffine(labels, M, (w, h), flags=cv.INTER_NEAREST)
        if score(new > 0) > best + 0.002:
            labels = new
            best = score(labels > 0)
    return labels, best


def green_marks(labels):
    h, w = labels.shape
    m = labels == EYE
    rows, _ = parts(close(m, max(1, min(w, h) * 0.004)), max(10, h * w // 62000))
    cand = []
    for _, (x, y, a, b, n), _ in sorted(rows, key=lambda t: -t[1][-1])[:14]:
        if 0.5 < a / b < 7 and x + a * 0.5 < w * 0.98 and n > 0.2 * a * b:
            cand.append(Eye(x + a * 0.5, y + b * 0.5, a, b))
    return eye_pair(cand, w, h)


def eye_pair(cand, w, h):
    score = 0
    best = None
    for l in cand:
        for r in cand:
            d = r.x - l.x
            if d < max(10, 0.045 * min(w, h)) or abs(r.y - l.y) > 0.52 * d:
                continue
            size = (l.w + r.w) * 0.5
            if not 0.23 < size / d < 0.98 or min(l.w, r.w) / max(l.w, r.w) < 0.39:
                continue
            quality = min(l.w, r.w) * math.exp(
                -1.62 * abs(size / d - 0.561)
                - 2.1 * abs(r.y - l.y) / d
                - abs(r.h - l.h) / (l.h + r.h)
            )
            if quality > score:
                score = quality
                best = (l, r)
    return best


def skinfield(a):
    rgb = a[:, :, :3]
    r, g, b = [v.astype("float32") for v in cv.split(rgb)]
    warm = (r >= g + 2) & (g >= b - 14) & (r >= b + 5) & (r >= 126) & (g >= 90) & (b >= 65)
    return warm & (r - g < 104) & (r - b < 128) & (a[:, :, 3] > 86)


def local_marks(src, alpha, narrow_skin=True, cool=False):
    h, w = alpha.shape
    x0, y0, cw, ch = box(alpha > 100)
    scale = min(w, h) / 800
    R, G, B = [q.astype(np.int16) for q in cv.split(src[..., :3])]
    # Use the estimated foreground as well as the original alpha. In a JPEG,
    # a warm white backdrop would otherwise count as part of the face.
    if cool:
        skin = (
            (R - G >= 7)
            & (B - G <= 32)
            & (R - B >= -4)
            & (R > 139)
            & (G > 80)
            & (B > 55)
            & (R - G < 99)
            & (R - B < 127)
            & (alpha > 128)
        )
    else:
        skin = skinfield(src) & (alpha > 86)
    narrow = skin & (R - G >= 9) & (R - B >= 16)
    narrow = grow(close(grow(narrow, -1), max(1, round(3 * scale))), 1)
    rows, _ = parts(narrow, max(30, w * h // 8000))
    if not rows or not narrow_skin:
        rows, _ = parts(close(skin, max(1, round(2.3 * scale))), max(30, w * h // 8000))
    rows = [row for row in rows if row[1][1] < y0 + 0.62 * ch and 0.32 < row[1][2] / row[1][3] < 2.8]

    def weight(row):
        _, (x, y, b, v, n), cen = row
        return n * math.exp(
            -5.8 * ((cen[0] - x0 - 0.5 * cw) / cw) ** 2 - 9.5 * ((cen[1] - y0) / ch - 0.2) ** 2
        )

    if not rows:
        return None
    _, (x, y, a, b, n), (cx, cy) = max(rows, key=weight)
    if a < 20 or b < 13:
        return None
    if b > a * 1.2:
        b = int(a * 1.15)
    gray = cv.cvtColor(src[:, :, :3], cv.COLOR_RGB2GRAY)
    rect = gray[y : y + b, x : x + a]
    inside = skin[y : y + b, x : x + a]
    if inside.sum() < 40:
        return None
    light = np.percentile(rect[inside], 74)
    # Extract the eyelid candidates inside the upper face. Avoid the hairline.
    step = max(1, round(a * 0.013))
    raw = (rect < min(165, light * 0.69)) & (alpha[y : y + b, x : x + a] > 100)
    raw[: round(b * 0.17)] = False
    raw[round(0.72 * b) :] = False
    raw[:, : round(0.038 * a)] = False
    raw[:, round(0.962 * a) :] = False
    comp, _ = parts(close(raw, step), max(2, round(a * b * 0.003)))
    eyes = []
    for _, (i, j, v, u, num), _ in comp:
        if 0.077 * a < v < 0.475 * a and 0.045 * b < u < 0.34 * b and 0.69 < v / u < 6.5:
            eyes.append(Eye(x + i + v / 2, y + j + u * 0.52, v, u))
    pair = eye_pair(eyes, a, b)
    if pair and abs((pair[0].x + pair[1].x) * 0.5 - (x + a * 0.5)) > 0.18 * a:
        pair = None
    if not pair:
        # Correlate paired peaks across the cheek line. This is also useful for
        # painted eyes that touch bangs and cannot form their own components.
        rr = np.clip((light - rect.astype("float32") - 17) / 120, 0, 1)
        rr[:, : max(1, round(a * 0.11))] = 0
        rr[:, round(a * 0.89) :] = 0
        rr[: round(b * 0.246)] = 0
        rr[round(b * 0.664) :] = 0
        rr = cv.GaussianBlur(rr, (0, 0), max(1, a * 0.055), sigmaY=max(1, a * 0.041))
        yy, xx = np.ogrid[:b, :a]
        rr *= np.exp(-7.3 * (yy / b - 0.46) ** 2 - 9.8 * (np.abs(xx / a - 0.5) - 0.257) ** 2)
        halves = [rr[:, : a // 2], rr[:, a // 2 :]]
        peaks = [cv.minMaxLoc(z) for z in halves]
        if min(t[1] for t in peaks) < 0.125:
            return None
        (i, j), (k, t) = [o[3] for o in peaks]
        k += a // 2
        dx = k - i
        if not 0.235 * a < dx < 0.86 * a or abs(j - t) > 0.35 * dx:
            return None
        pair = (Eye(x + i, y + j, 0.56 * dx, 0.33 * dx), Eye(x + k, y + t, 0.56 * dx, 0.33 * dx))
    return pair


def refit_lashes(src, alpha, pair):
    """Re-open the eye search outside the selected skin component.

    Cool makeup, bangs, and chroma subsampling can truncate a warm cheek
    mask at a different column on each side. Only replace the broad estimate
    when both upper lashes form coherent strokes at two luminance levels.
    """
    if pair is None:
        return pair
    l, r = pair
    d = r.x - l.x
    if d < 23 or abs(l.y - r.y) > 0.24 * d:
        return pair
    h, w = alpha.shape
    refined = []
    for eye in pair:
        x0 = max(0, round(eye.x - 0.49 * d))
        x1 = min(w, round(eye.x + 0.49 * d))
        y0 = max(0, round(eye.y - 0.26 * d))
        y1 = min(h, round(eye.y + 0.267 * d))
        if x1 <= x0 or y1 <= y0:
            return pair
        sl = np.s_[y0:y1, x0:x1]
        grey = cv.cvtColor(src[sl][..., :3], cv.COLOR_RGB2GRAY)
        candidates = []
        for limit in (125, 158):
            ink = (grey < limit) & (alpha[sl] > 130)
            rows, _ = parts(ink, max(4, int(0.0046 * d * d)))
            picks = []
            for _, (x, y, b, a, n), (cx, cy) in rows:
                if (
                    x < 1
                    or y < 1
                    or x + b >= x1 - x0
                    or y + a >= y1 - y0
                    or not 0.276 * d < b < 0.788 * d
                    or not 0.068 * d < a < 0.423 * d
                    or b < 1.19 * a
                    or abs(x0 + cx - eye.x) > 0.192 * d
                    or abs(y0 + cy - eye.y) > 0.182 * d
                ):
                    continue
                picks.append((n, x0 + 0.62 * (x + b * 0.5) + 0.38 * cx, y0 + y + 0.53 * a, b, a))
            if not picks:
                return pair
            candidates.append(max(picks))
        (_, tx, ty, tw, _), (_, x, y, b, a) = candidates
        if abs(x - tx) > 0.065 * d or abs(y - ty) > 0.071 * d or tw < 0.66 * b:
            return pair
        # The eyelash ink centroid is normally just inside the long tail.
        refined.append(Eye(float(x), float(y), float(b), float(a)))
    left, right = refined
    delta = right.x - left.x
    if (
        not 0.79 * d < delta < 1.29 * d
        or min(left.w, right.w) < 0.695 * max(left.w, right.w)
        or abs(left.y - right.y) > 0.162 * d
        or abs(left.x + right.x - l.x - r.x) > 0.142 * d
    ):
        return pair
    return tuple(refined)


def eye_from_layer(image):
    if image is None:
        return None
    h, w = image.shape[:2]
    rows, _ = parts(close(image[:, :, 3] > 77, max(1, 0.0025 * w)), max(6, w * h // 55000))
    return eye_pair(
        [Eye(x + a / 2, y + b / 2, a, b) for _, (x, y, a, b, _), _ in rows if 0.47 < a / b < 6.5],
        w,
        h,
    )


def refine_mouth(rgb, labels, cx, ey, d):
    h, w = rgb.shape[:2]
    x1, x2 = max(0, round(cx - 0.42 * d)), min(w, round(cx + 0.42 * d))
    y1, y2 = max(0, round(ey + 0.21 * d)), min(h, round(ey + 1.05 * d))
    if not (x2 - x1 > 6 and y2 - y1 > 6):
        raise NeedReview("下半张脸没有完整入画。请换一张嘴部可见的正脸图。")
    lip = (labels[y1:y2, x1:x2] == LIP) if labels is not None else None
    tx, ty, tw = cx, ey + (0.58 if labels is None else 0.66) * d, 0.39 * d
    if lip is not None and lip.sum() > 0.001 * d * d:
        x, y, a, b = box(keep(lip, 2, 1))
        if a < 0.83 * d and abs(x1 + x + a / 2 - cx) < 0.3 * d:
            tx, ty, tw = x1 + x + a / 2, y1 + y + b / 2, a
    ar = rgb[y1:y2, x1:x2, :3].astype("float32")
    r, g, b = cv.split(ar)
    yy, xx = np.ogrid[y1:y2, x1:x2]
    # Local contrast plus lip chroma. Downweight a dark jaw and the nose.
    dark = np.maximum(0, cv.GaussianBlur(g, (0, 0), max(1, d * 0.061)) - g)
    rosy = np.maximum(0, r - g - np.median(r - g) - 7)
    m = np.maximum(0, dark - 0.085 * abs(cv.Sobel(g, cv.CV_32F, 1, 0, ksize=3))) + rosy * 0.46
    m *= np.exp(-0.5 * ((xx - tx) / (0.195 * d)) ** 2 - 0.5 * ((yy - ty) / (0.135 * d)) ** 2)
    if labels is None:
        # A V-shaped jaw or a collar is also a strong dark stroke.
        # At a lip the cheek beside and below it should still be light.
        sides = abs(xx[0] - cx) > 0.246 * d
        if np.count_nonzero(sides) > 2:
            cheek = np.median(g[:, sides], axis=1)
            blur = cv.GaussianBlur(
                cheek[:, None].astype("float32"), (1, 0), sigmaX=0, sigmaY=max(1, d * 0.028)
            ).ravel()
            target = np.maximum(0, np.percentile(blur, 76) - blur)
            m *= np.clip(1.0 - target[:, None] / 24.0, 0.05, 1.0)
    profile = cv.GaussianBlur(
        m.mean(1).reshape(-1, 1), (1, 0), sigmaX=0, sigmaY=max(0.45, d * 0.012)
    ).ravel()
    iy = int(profile.argmax())
    if profile[iy] > 0.72:
        near = (abs(yy - iy - y1) < max(3, 0.058 * d)) & (abs(xx - tx) < 0.325 * d)
        vis = near & (m > max(4.3, float(np.percentile(m[near], 90)) * 0.23))
        if vis.sum() > 4:
            x, _, a, b = box(vis)
            if a > d * 0.112:
                tx = 0.35 * tx + 0.65 * (x + x1 + 0.5 * a)
                tw = np.clip(max(a + 2, tw * 0.95), d * 0.17, d * 0.59)
        ty = iy + y1
    return Eye(tx, ty, max(0.15 * d, min(0.62 * d, tw * 1.12)), max(4, 0.189 * d))


def find_jaw(src, cx, ey, mouth, d, face_plate=None):
    h, w = src.shape[:2]
    target = mouth.y + d * 0.39
    if face_plate is not None:
        x1, y1, a, b = box(face_plate[..., 3] > 110)
        if 0.12 * d < y1 + b - mouth.y < 0.73 * d and 0.6 * d < a < 3.7 * d:
            target = y1 + b - 1
    # Follow the mid-chin contour. Do not confuse a high collar with the jaw.
    x1 = max(0, round(cx - 0.14 * d))
    x2 = min(w, round(cx + 0.14 * d))
    y1 = max(0, round(mouth.y + 0.137 * d))
    y2 = min(h, round(mouth.y + 0.73 * d))
    if y2 <= y1 + 3:
        return min(h - 1, target)
    crop = cv.cvtColor(src[y1:y2, x1:x2, :3], cv.COLOR_RGB2GRAY)
    if face_plate is None and crop.shape[1] >= 4:
        # Prefer the falling edge of the chin over a wide dark choker.
        mid = max(1, crop.shape[1] // 8)
        fall = np.maximum(0, -cv.Sobel(crop[:, mid:-mid], cv.CV_32F, 0, 1, ksize=3))
        strength = np.percentile(fall, 80, axis=1)
        delta = np.arange(len(strength)) + y1 - mouth.y
        score = strength * np.exp(-0.5 * ((delta - 0.342 * d) / (0.105 * d)) ** 2)
        if score.max() > 77:
            return float(np.clip(y1 + score.argmax() + d * 0.034 + 0.45, mouth.y + 0.16 * d, y2 - 1))
    a = 255.0 - np.percentile(crop, 20, axis=1)
    q = a * np.exp(-0.5 * ((np.arange(len(a)) + y1 - target) / (0.162 * d)) ** 2)
    return float(np.clip(y1 + q.argmax() + 0.02 * d, mouth.y + 0.16 * d, y2 - 1))


def landmarks(src, alpha, labels=None, extras=None, manual=None):
    extras = extras or {}
    manual = manual or {}
    h, w = alpha.shape
    pair = green_marks(labels) if labels is not None else None
    confidence, mode = 0.93, "map"
    cloud = eye_from_layer(extras.get("eyes"))
    if pair is None and cloud:
        pair = cloud
        confidence = 0.86
        mode = "eyes"
    if pair is None:
        pair = local_marks(src, alpha) or local_marks(src, alpha, False)
        confidence = 0.61
        if pair is None:
            # A cooler complexion can turn blue around dark lashes after
            # downsampling or JPEG/WebP chroma subsampling.
            pair = local_marks(src, alpha, False, cool=True)
            confidence = 0.51
        mode = "local"
        from .portrait import localize

        pair, fitted = localize(src, alpha, pair)
        if fitted:
            confidence = 0.76
        pair = refit_lashes(src, alpha, pair)
    if pair is None:
        # Geometric guess for manual preview; publishing code surfaces a warning.
        x, y, a, b = box(alpha > 95)
        if not a * b:
            raise NeedReview("无法找到不透明的角色。")
        d = min(a * 0.261, b * 0.119)
        pair = (
            Eye(x + a / 2 - d / 2, y + 1.79 * d, d * 0.56, d * 0.31),
            Eye(x + a / 2 + d / 2, y + 1.79 * d, d * 0.56, d * 0.31),
        )
        mode = "estimated"
        confidence = 0.15

    def manual_point(name, x, y):
        xy = manual.get(name)
        if xy is None:
            return x, y
        if (
            not isinstance(xy, (list, tuple))
            or len(xy) != 2
            or not all(type(a) in [int, float] and math.isfinite(a) for a in xy)
            or not 0 <= xy[0] < w
            or not 0 <= xy[1] < h
        ):
            raise NeedReview("校准点超出画面，请重新放置。")
        return map(float, xy)

    l, r = pair
    for k, eye in [("left", l), ("right", r)]:
        eye.x, eye.y = manual_point(k, eye.x, eye.y)
    d = r.x - l.x
    if d < min(14, w * 0.06) or abs(r.y - l.y) > 0.52 * d or d > 0.76 * w:
        raise NeedReview("两眼距离或角度异常，请校准画面左眼与右眼。")
    if manual.get("left") and manual.get("right"):
        confidence = 0.99
        mode = "manual"
    for eye in pair:
        eye.w = float(np.clip(eye.w, 0.37 * d, 0.79 * d))
        eye.h = float(np.clip(eye.h, 0.155 * d, 0.55 * d))
    cx = (l.x + r.x) * 0.5
    ey = (l.y + r.y) * 0.5
    if (
        mode == "local"
        and cloud
        and max(abs(cloud[i].x - p.x) for i, p in enumerate(pair)) < d * 0.115
    ):
        confidence = 0.84
    lip = refine_mouth(src, labels, cx, ey, d)
    lip.x, lip.y = manual_point("mouth", lip.x, lip.y)
    if lip.y < ey + 0.12 * d or abs(lip.x - cx) > d * 0.72:
        raise NeedReview("请把嘴部定位点放在两眼下方。")
    jaw = find_jaw(src, lip.x, ey, lip, d, extras.get("face"))
    _, jaw = manual_point("jaw", lip.x, jaw)
    if jaw < lip.y + 1:
        raise NeedReview("下巴位置应在唇线下方。")
    top = box(keep(alpha > 94, max(10, h * w // 6800)))[1]
    shoulder = min(h - 1, jaw + 0.54 * d)
    waist = min(h - 1, shoulder + min(3.25 * d, 0.615 * (h - shoulder)))
    return Marks(l, r, lip, jaw, max(top, ey - 3 * d), cx, shoulder, waist, d, confidence, mode)


def local_map(src, alpha, lm):
    """Approximate foreground hierarchy for offline previews and small repairs."""
    h, w = alpha.shape
    yy, xx = np.ogrid[:h, :w]
    d = lm.distance
    cx = lm.center
    eye_line = lm.ey + (xx - cx) * (lm.right.y - lm.left.y) / d
    y = (yy - eye_line) / d
    x = (xx - cx) / d
    solid = alpha >= 12
    base = skinfield(src)
    facezone = (x / 1.028) ** 2 + ((yy - (lm.jaw - 1.23 * d)) / (1.245 * d)) ** 2 < 1
    facezone &= yy <= lm.jaw + 0.026 * d
    inface = facezone & (base | ((abs(x) < 0.727) & (y > -0.274)))
    # Limit skin to the face and join islands around eyes and brows.
    inface = close(inface, max(1, round(0.035 * d)))
    labels = np.full((h, w), BODY, "uint8")
    cap = (yy < lm.jaw + 0.08 * d) & ~inface
    labels[cap] = FRONT
    labels[inface] = FACE
    # A local gradient in complexion separates an exposed fringe from the face.
    for eye in (lm.left, lm.right):
        ex = (xx - eye.x) / eye.w
        ey = (yy - eye.y) / eye.h
        labels[(ex / 0.518) ** 2 + (ey / 0.535) ** 2 < 1] = EYE
    # Use a few lock samples as a conservative prior outside the shoulders.
    rows = (y < 0.15) & (y > -1.5) & (abs(x) < 1.22) & solid & (labels == FRONT)
    if rows.sum() > 50:
        colors = src[:, :, :3][rows]
        channels = [np.percentile(colors, q, axis=0) for q in [15, 48, 86]]
        ok = np.zeros(alpha.shape, bool)
        for co in channels:
            ok |= np.linalg.norm(src[:, :, :3].astype("float32") - co, axis=2) < 53
        side = ok & (abs(x) > 1.025) & (yy > lm.jaw) & (yy < lm.waist + d * 0.39) & solid
        side = keep(close(side, min(8, d * 0.035)), max(8, int(d * d * 0.04)))
        labels[side] = BACK
    labels[~solid] = BG
    return labels


def analyze(src, extras=None, manual=None, strict=False):
    extras = extras or {}
    alpha, matte_mode = matte(src)
    labels = None
    warning = []
    agreement = None
    if "map" in extras:
        try:
            labels = palette_map(extras["map"])
            labels, agreement = register_map(labels, alpha)
            if matte_mode == "alpha" and agreement < 0.66:
                raise NeedReview("分区轮廓与原画差异过大，请检查参考图。")
        except NeedReview as err:
            if strict:
                raise
            labels = None
            warning.append(str(err))
    if labels is not None and matte_mode != "alpha":
        mask = (labels != BG).astype("float32")
        if mask.mean() > 0.973:
            warning.append("未找到透明背景。建议先去掉原画背景。")
        else:
            alpha = np.uint8(np.clip(cv.GaussianBlur(mask, (0, 0), 0.67) * 255, 0, 255))
            matte_mode = "map"
    if matte_mode == "scene":
        warning.append("原图含复杂背景，本地草稿会将背景一起带动。建议使用透明立绘或云端分区。")
    lm = landmarks(src, alpha, labels, extras, manual)
    if lm.certainty < 0.4:
        warning.append("暂时没有可靠识别双眼。请检查定位点再导出。")
    if lm.distance < 41:
        warning.append("脸部占比小，建议换用分辨率更高的原图。")
    if abs(lm.left.y - lm.right.y) > 0.19 * lm.distance:
        warning.append("头部倾斜较大，请复核眨眼和口型。")
    if labels is None:
        labels = local_map(src, alpha, lm)
    if (labels > 0).any():
        holes = (labels == BG) & (alpha > 0)
        if holes.any():
            valid = labels != BG
            labels[holes] = closest_colors(labels, valid)[holes]
    labels[alpha == 0] = 0
    return (
        alpha,
        labels,
        lm,
        dict(
            matte=matte_mode,
            agreement=None if agreement is None else round(agreement, 5),
            warnings=warning,
        ),
    )
