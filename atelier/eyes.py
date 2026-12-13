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
