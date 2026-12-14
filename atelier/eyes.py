"""Estimate visible eyeliner boundaries for the local, single-layer draft."""

import cv2 as cv
import numpy as np

from .vision import keep


def local_eye(stack, e, side):
    """Fit an eyelid envelope from dark upper ink and the lower limbal edge.
    Return one mask for the original ink and a smaller region to repair.
    The upper hairline must stay on the canvas even when the eye is closed."""
    d = stack.d
    img = stack.rgb
    cx, cy = e.x, e.y
    x0 = max(0, int(cx - 0.56 * d))
    x1 = min(stack.w, int(cx + 0.56 * d) + 1)
    y0 = max(0, int(cy - 0.44 * d))
    y1 = min(stack.h, int(cy + 0.44 * d) + 1)
    if x1 - x0 < 10 or y1 - y0 < 10:
        return None
    roi = np.s_[y0:y1, x0:x1]
    rgb = img[roi].astype("float32")
    r, g, b = cv.split(rgb)
    u = (np.arange(x0, x1) - cx) / d * (1 if side == "L" else -1)
    v = (np.arange(y0, y1) - cy) / d
    mid = abs(u) < 0.128
    if np.count_nonzero(mid) < 3:
        return None
    light = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    center = light[:, mid]
    dark = np.mean(center < 155, axis=1)
    candidate = np.flatnonzero((dark > 0.4) & (v > -0.305) & (v < -0.039))
    top = float(v[candidate[0]]) if candidate.size else -0.165
    gy = np.abs(cv.Sobel(light, cv.CV_32F, 0, 1, ksize=3))
    score = np.mean(gy[:, mid], 1) * np.exp(-0.5 * ((v - 0.181) / 0.075) ** 2)
    score[(v < 0.091) | (v > 0.31)] = 0
    bottom = float(v[score.argmax()]) if score.max() > 14 else 0.186
    top = np.clip(top, -0.285, -0.112)
    bottom = np.clip(bottom, 0.123, 0.28)
    e.h = float((bottom - top + 0.026) * d)
    # Taper from the central iris to the outer corner, retaining the narrow
    # lash wing but excluding dark hair continuous above and below the eye.
    x = u[None, :]
    y = v[:, None]
    upper = top - 0.035 + 1.23 * (x - 0.042) ** 2
    lower = bottom + 0.048 - 0.84 * (x - 0.029) ** 2
    outer = (x > -0.34) & (x < 0.398)
    envelope = outer & (y > upper) & (y < lower)
    wing = (
        (x > 0.17) & (x < 0.43) & (y > -0.10 - 0.34 * (x - 0.31)) & (y < 0.073 - 0.49 * (x - 0.227))
    )
    support = light < 166
    envelope |= wing & support
    hair = ((r < 155) & (g < 128)) | ((b - r > 11) & (g - r > 0))
    top_hair = hair & (y < top - 0.048)
    low_hair = hair & (y > bottom + 0.03)
    # A bang entering the corner along an oblique trajectory.
    slopes = (x > 0.19) & (y < top + 0.17) & (x > 0.252 + 0.46 * (y - top))
    yband = (y < top - 0.036) & (y > top - 0.115)
    upperhair = np.mean(top_hair[yband[:, 0]], axis=0) if yband.any() else np.zeros_like(u)
    lowerhair = (
        np.mean(low_hair[(y > bottom + 0.048)[:, 0]], axis=0)
        if np.any(y > bottom + 0.048)
        else np.zeros_like(u)
    )
    cap = hair & (
        (slopes & (upperhair > 0.56)) | ((x > 0.257) & (lowerhair > 0.54) & (upperhair > 0.56))
    )
    # Do not discard a warm lash wing just because it touches dark hair.
    lash = (r - g > 18) & (r - b > 19) & (light < 151)
    cap &= ~lash
    cap |= (
        (x > 0.043)
        & (y < top + 0.224)
        & (g > r + 8)
        & (b > r + 22)
        & (light < 140)
        & (upperhair > 0.39)
    )
    cap |= (x > 0.268) & (g > r + 8) & (b > r + 22) & (light < 140)
    # A small skin-side margin covers isolated tapering tips.
    wing_tip = lash & (x > 0.146) & (x < 0.414) & (y > top + 0.011) & (y < 0.159)
    envelope |= wing_tip
    cheek = light[(v > 0.065) & (v < 0.21)]
    if len(cheek) > 1:
        curtain = (np.mean(cheek < 148, axis=0) > 0.78) & (u > 0.29)
        vals = np.sort(u[curtain])
        if len(vals) > 0.063 * d:
            stop = np.percentile(vals[: max(2, round(d * 0.034))], 35)
            envelope &= (x < stop - 0.12 * (y - 0.08)) | (
                (x < stop + 0.032) & (np.abs(y + 0.048) < 0.035) & lash
            )
    core = (x / 0.244) ** 2 + (y / max(0.148, bottom)) ** 2 < 0.85
    mask = (envelope & ~cap) | core
    mask &= stack.alpha[roi] > 84
    if mask.sum() < 0.032 * d * d:
        return None
    mask = keep(mask, max(2, int(0.001 * d * d)), 2)
    out = np.zeros_like(stack.alpha, dtype=bool)
    out[roi] = mask
    return out


def fit_local_lashes(stack, e, side):
    """Follow a connected upper lash instead of erasing a whole eye-sized patch.

    Only applies to a distinct, curved line on a lighter face. A dark fringe,
    ambiguous edges or a very small image use the more conservative envelope.
    """
    d = stack.d
    if d < 38:
        return None
    x0, y0 = max(0, int(e.x - 0.49 * d)), max(0, int(e.y - 0.385 * d))
    x1, y1 = min(stack.w, int(e.x + 0.49 * d) + 1), min(stack.h, int(e.y + 0.365 * d) + 1)
    if x1 - x0 < 0.77 * d or y1 - y0 < 0.56 * d:
        return None
    sl = np.s_[y0:y1, x0:x1]
    rgb = stack.rgb[sl].astype("float32")
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    yy, xx = np.ogrid[y0:y1, x0:x1]
    band = (yy > e.y - 0.298 * d) & (yy < e.y + 0.061 * d)
    ink = (gray < min(153, float(np.percentile(gray, 72)) * 0.77)) & band & (stack.alpha[sl] > 115)
    count, labels, stats, _ = cv.connectedComponentsWithStats(ink.astype("uint8"))
    best = None
    for k in range(1, count):
        left, upper, w, h, area = map(int, stats[k])
        cx = left + x0 + 0.5 * (w - 1)
        if not (
            0.33 * d < w < 0.785 * d and 0.108 * d < h < 0.422 * d and abs(cx - e.x) < 0.16 * d
        ):
            continue
        if not (0.058 * w * w < area < 0.298 * w * w) or left < 2 or left + w >= x1 - x0 - 1:
            continue
        mask = labels == k
        cols = mask[:, left : left + w]
        roof = np.argmax(cols, axis=0).astype("float32") + y0
        # Median central height resists a single strand meeting the lashes.
        mid = roof[round(0.31 * w) : round(0.69 * w)]
        apex = float(np.median(mid))
        ends = np.r_[roof[: max(2, round(0.12 * w))], roof[-max(2, round(0.12 * w)) :]]
        corner = float(np.percentile(ends, 62))
        if not (0.053 * w < corner - apex < 0.37 * w and e.y - 0.27 * d < apex < e.y - 0.025 * d):
            continue
        if np.percentile(gray[mask], 23) > 119:
            continue
        if best is None or w > best[0]:
            best = w, cx, apex, corner, mask, roof
    if best is None:
        return None
    w, cx, apex, corner, ink, roof = best
    outer = -1 if side == "R" else 1
    # Detect the lower rim on colour gradients. A very pale eye can have
    # strong colour variation but little change in luminance.
    inner = abs(xx[0] - cx + outer * w * 0.059) < w * 0.235
    energy = np.abs(np.diff(rgb[:, inner], axis=0)).mean(axis=(1, 2))
    y = np.arange(y0, y1 - 1) + 0.5
    profile = energy * np.exp(-0.5 * ((y - apex - 0.465 * w) / (0.101 * w)) ** 2)
    profile[(y < apex + 0.313 * w) | (y > apex + 0.69 * w) | (y < corner + 0.09 * w)] = 0
    if profile.max() < 6.2:
        return None
    bottom = float(y[profile.argmax()]) + 0.023 * w
    cy = 0.5 * (apex + bottom)
    if abs(cy - e.y) > 0.138 * d or not 0.24 * d < bottom - apex < 0.422 * d:
        return None
    # A wing tapers to a point over the fringe. Only the ink may move at
    # that edge, otherwise a blink takes a rectangle of hair with it.
    u = outer * (xx - cx) / w
    lower = bottom + 0.061 * w - (bottom - corner + 0.08 * w) * ((u + 0.119) / 0.419) ** 2
    curve = np.interp(xx[0], np.arange(w) + cx - 0.5 * (w - 1), roof)[None, :]
    ceiling = np.maximum(curve - 0.02 * w, apex - 0.076 * w)
    core = (u > -0.467) & (u < 0.343) & (yy > ceiling) & (yy < lower)
    extended = (yy > apex - 0.073 * w) & (yy < bottom + 0.026 * w) & (u > -0.42) & (u < 0.385)
    blob = (gray < 190) & extended
    r, g, b = cv.split(rgb)
    # Protect cool hair on pale complexions beyond the corner of the eye.
    skin = (r >= b - 8) & (r > g + 3)
    rim = (u > -0.42) & (u < 0.362) & (yy > corner - 0.035 * w) & (yy < lower + 0.032 * w)
    rim &= skin & (g < 201) & (r - g > 18)
    shape = core | ink | (blob & (skin | (abs(u) < 0.32))) | rim
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (3, 3))
    padded = cv.dilate(shape.astype("uint8"), kernel, iterations=max(1, round(w * 0.024))).astype(
        bool
    )
    shape |= padded & (skin | (gray < 189) | (abs(u) < 0.293))
    # Exclude pale fringe pixels without cutting into the lower iris.
    far = (u > 0.326) | ((u > 0.14) & (yy < apex - 0.018 * w))
    fringe = far & (b > r + 10) & (gray > 146) & (g > 119)
    shape &= ~fringe
    # Complete the lower inner arc on light irises with a nearly white
    # ring. Its chroma is often too low for a dark-ink-only threshold.
    shape |= (
        (u < -0.19)
        & (u > -0.423)
        & (yy > cy - 0.04 * w)
        & (yy < bottom + 0.027 * w)
        & (b > g + 4)
        & (b > r + 18)
    )
    shape |= (
        (u < -0.22)
        & (u > -0.403)
        & (yy > cy - 0.102 * w)
        & (yy < bottom - 0.011 * w)
        & (gray > 221)
    )
    shape &= stack.alpha[sl] > 84
    if shape.sum() < 0.135 * w * w:
        return None
    # Manual centres are authoritative even when we have measured the ink.
    if ("left" if side == "R" else "right") not in stack.manual:
        e.x, e.y = float(cx), float(cy)
    e.w = float(w)
    e.h = float(bottom - apex + 0.05 * w)
    whole = np.zeros_like(stack.alpha, dtype=bool)
    whole[sl] = shape
    return whole


def resting_lash(w, h, rgb, side):
    """Asymmetric tapered lid with a thicker outer corner and fine lash tips."""
    w, h = max(8, w), max(5, h)
    ss = 6
    shade = np.zeros((h * ss, w * ss), np.uint8)
    ink = np.clip(rgb, 0, 255).astype(np.uint8)

    def stroke(x, y, thickness, opacity=255):
        path = np.column_stack(
            (np.r_[x, x[::-1]] * w * ss, np.r_[y - thickness, (y + thickness)[::-1]] * h * ss)
        )
        cv.fillPoly(shade, [np.rint(path).astype(np.int32)], opacity, lineType=cv.LINE_AA)

    def curve(t):
        return 0.515 + 0.177 * (1 - (2 * t - 1) ** 2) + 0.072 * (t - 0.5)

    t = np.linspace(0.032, 0.968, 104)
    wing = np.sin(np.pi * (t - 0.032) / 0.936).clip(0) ** 0.57
    thick = wing * (0.025 + 0.076 * np.exp(-(((t - 0.319) / 0.268) ** 2)))
    stroke(t, curve(t), thick * 1.48, 103)
    stroke(t, curve(t), thick)
    for k, root in enumerate([0.182, 0.259, 0.322, 0.395]):
        s = np.linspace(0, 1, 22)
        x = root - s * (0.117 - 0.011 * k)
        y = curve(root) + (0.099 + 0.015 * k) * s - 0.028 * s * s
        stroke(x, y, (0.057 - 0.005 * k) * (1 - s) ** 0.74, 245 - 14 * k)
    # Preserve colour on anti-aliased edges of a transparent texture.
    alpha = cv.resize(shade, (w, h), interpolation=cv.INTER_AREA)
    if side == "L":
        alpha = alpha[:, ::-1]
    rgba = np.empty((h, w, 4), np.uint8)
    rgba[..., :3] = ink
    rgba[..., 3] = alpha
    return rgba
