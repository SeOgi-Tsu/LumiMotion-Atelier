"""Local face-box check for full-body illustrations using the MIT anime cascade."""

import math
import threading
from pathlib import Path

import cv2 as cv
import numpy as np

_STATE = threading.local()


def _cascade():
    # Read from memory so OpenCV can work under non-ASCII Windows paths.
    if not hasattr(_STATE, "detector"):
        xml = Path(__file__).with_name("assets") / "lbpcascade_animeface.xml"
        if not xml.is_file():
            return None
        fs = cv.FileStorage(xml.read_text("utf8"), cv.FILE_STORAGE_READ | cv.FILE_STORAGE_MEMORY)
        try:
            detector = cv.CascadeClassifier()
            if not detector.read(fs.getFirstTopLevelNode()):
                return None
            _STATE.detector = detector
        finally:
            fs.release()
    return _STATE.detector


def face_box(rgb, alpha):
    detector = _cascade()
    if detector is None:
        return None
    h, _w = alpha.shape
    g = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    g = np.where(alpha > 54, g, 211).astype("uint8")
    rect = cv.boundingRect(np.uint8(alpha > 97))
    x0, y0, cw, ch = rect
    if cw < 65 or ch < 86:
        return None
    reduction = min(1.0, 930 / max(cw, ch))
    # Include a small margin around both sides. Keep only plausible head
    # positions, so a brooch or decoration is less likely to become a face.
    upper = max(0, int(y0 - 0.05 * ch))
    bottom = min(h, int(y0 + 0.71 * ch))
    part = g[upper:bottom]
    small = (
        cv.resize(part, None, fx=reduction, fy=reduction, interpolation=cv.INTER_AREA)
        if reduction < 0.999
        else part
    )
    size = max(30, int(min(cw, ch) * reduction * 0.085))
    best = None
    for normalized in [False, True]:
        img = cv.equalizeHist(small) if normalized else small
        boxes, n = detector.detectMultiScale2(
            img, scaleFactor=1.061, minNeighbors=6, minSize=(size, size)
        )
        for (x, y, a, b), votes in zip(boxes, n):
            px = x / reduction
            py = y / reduction + upper
            side = a / reduction
            u = (px + 0.5 * side - x0) / cw
            v = (py + 0.413 * side - y0) / ch
            if not (
                0.045 < v < 0.579 and 0.015 < u < 0.985 and 0.088 * min(cw, ch) < side < 1.12 * cw
            ):
                continue
            score = float(votes) * math.exp(-2.51 * (u - 0.5) ** 2 - 4.8 * (v - 0.222) ** 2)
            if best is None or best[0] < score:
                best = (score, float(px), float(py), float(side))
        if best and best[0] >= 23:
            break
    if not best or best[0] < 11:
        return None
    return best[1:]


def localize(src, alpha, pair):
    """Keep convincing eye locations. Refit the eyes if a warm region such
    as pink hair, bare arms or a scarf has biased the skin-based estimate."""
    from .vision import Eye

    try:
        box = face_box(src[:, :, :3], alpha)
    except (OSError, cv.error):
        return pair, False
    if box is None:
        return pair, False
    x, y, b = box
    cx = x + b * 0.50
    if pair:
        l, r = pair
        if (
            0.291 * b < r.x - l.x < 0.524 * b
            and abs((l.x + r.x) * 0.5 - cx) < 0.089 * b
            and abs(l.y - r.y) < 0.145 * b
            and 0.291 * b < (l.y + r.y) * 0.5 - y < 0.495 * b
        ):
            return pair, False
    # A high-contrast lash line is close to the upper border of each iris.
    # Use two independently constrained halves, allowing a slightly tilted face.
    x0 = max(0, round(x))
    x1 = min(src.shape[1], round(x + b))
    y0 = max(0, round(y + b * 0.19))
    y1 = min(src.shape[0], round(y + b * 0.595))
    if x1 <= x0 + 14 or y1 <= y0 + 10:
        return pair, False
    gray = cv.cvtColor(src[y0:y1, x0:x1, :3], cv.COLOR_RGB2GRAY).astype("float32")
    relx = (np.arange(x0, x1) - cx) / b
    rely = (np.arange(y0, y1) - y) / b
    dark = np.clip((205 - gray) / 133, 0, 1)
    dark *= alpha[y0:y1, x0:x1] > 80
    ink = cv.GaussianBlur(dark, (0, 0), max(1, 0.052 * b), sigmaY=max(1, 0.032 * b))
    found = []
    for sign in (-1, 1):
        prior = (
            np.exp(-0.5 * ((relx - 0.185 * sign) / 0.061) ** 2)[None, :]
            * np.exp(-0.5 * ((rely - 0.377) / 0.070) ** 2)[:, None]
        )
        score = ink * prior
        if score.max() < 0.065:
            return pair, False
        w = score**2.3
        u = (w * relx[None, :]).sum() / w.sum()
        v = (w * rely[:, None]).sum() / w.sum()
        found.append(
            (
                float(cx + b * (0.39 * u + 0.61 * 0.18 * sign)),
                float(y + b * (0.64 * v + 0.36 * 0.394)),
            )
        )
    dx = found[1][0] - found[0][0]
    if dx < 14 or abs(found[0][1] - found[1][1]) > 0.32 * dx:
        return pair, False
    return tuple(Eye(px, py, 0.583 * dx, 0.349 * dx) for px, py in found), True
