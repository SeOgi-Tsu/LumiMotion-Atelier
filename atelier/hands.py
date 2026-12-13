"""Conservative palm detection on arm mattes.

A well separated upward-facing hand may get five finger controls. A lowered hand
only receives controls for the digits separated by visible notches. Uncertain or truncated silhouettes
remain intact, rather than fabricating joints behind the source image.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2 as cv
import numpy as np

from .vision import HAND, box, close, grow, parts, skinfield


@dataclass
class Palm:
    side: str
    raised: bool
    area: np.ndarray
    wrist: tuple
    palm: tuple
    radius: float
    tips: list

    def record(self):
        return dict(
            wrist=list(self.wrist),
            palm=list(self.palm),
            raised=self.raised,
            radius=round(self.radius, 3),
            tips=[list(p) for p in self.tips],
        )


def resting_fingers(area, d, radius):
    """Find free tips on a lowered hand by measuring the notches between
    local extrema. Leave covered fingers on the palm. Do not infer five."""
    x, y, w, h = box(area)
    crop = area[y : y + h, x : x + w]
    if w < 0.26 * d or h < 0.62 * d:
        return []
    q = max(
        cv.findContours(crop.astype("uint8"), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)[0],
        key=cv.contourArea,
    ).reshape(-1, 2)
    if len(q) < 32:
        return []
    depth = q[:, 1]
    peak = depth.copy()
    step = max(4, round(0.59 * radius))
    for i in range(1, step + 1):
        peak = np.maximum(peak, np.maximum(np.roll(depth, i), np.roll(depth, -i)))
    picks = np.flatnonzero((peak == depth) & (depth > max(0.61 * h, h - 2.46 * radius)))
    # One broad fingertip can have several adjacent maximum pixels.
    # Treat a flat run as one tip, never as a cluster of extra digits.
    runs = np.split(picks, 1 + np.flatnonzero(np.diff(picks) > 1))
    tips = [
        int(row[len(row) // 2] if len(row) > 0.42 * radius else row[0]) for row in runs if row.size
    ]
    group = []
    for i in sorted(tips, key=lambda n: -depth[n]):
        if all(
            abs(q[i, 0] - q[j, 0]) > 0.241 * radius and np.linalg.norm(q[i] - q[j]) > 0.43 * radius
            for j in group
        ):
            group.append(i)
    if not 2 <= len(group) <= 5:
        return []
    group.sort(key=lambda i: q[i, 0])
    for i, j in zip(group, group[1:]):
        # Shortest path around the contour must go up at least a fraction
        # of a fingertip. A flat sleeve or scalloped trim should fail here.
        i, j = sorted((i, j))
        trough = max(depth[i : j + 1].min(), min(depth[: i + 1].min(), depth[j:].min()))
        if min(depth[i], depth[j]) - trough < 0.26 * radius:
            return []
    return [(int(x + q[i, 0]), int(y + q[i, 1])) for i in group]


def joints(area, d, raised):
    # The maximum inscribed circle gives a stable palm centre. Look at local
    # maxima in contour arc length, so close-by pixels on one fingertip
    # cannot become separate digits.
    dist = cv.distanceTransform(area.astype("uint8"), cv.DIST_L2, 5)
    _, radius, _, p = cv.minMaxLoc(dist)
    if not 0.105 * d <= radius <= 0.55 * d:
        return None
    if not raised:
        return p, radius, resting_fingers(area, d, radius)
    contour = max(
        cv.findContours(area.astype("uint8"), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)[0],
        key=cv.contourArea,
    )
    q = contour.reshape(-1, 2)
    delta = q - np.float32(p)
    r = np.linalg.norm(delta, axis=1)
    step = max(3, round(0.58 * radius))
    peak = r.copy()
    for i in range(1, step + 1):
        np.maximum(peak, np.roll(r, i), out=peak)
        np.maximum(peak, np.roll(r, -i), out=peak)
    ids = np.where((peak == r) & (r > 1.43 * radius) & (delta[:, 1] < 0.36 * radius))[0]
    keep = []
    for k in sorted(ids, key=lambda i: -r[i]):
        if all(np.linalg.norm(q[k] - q[i]) > 0.44 * radius for i in keep):
            keep.append(k)
    fingers = []
    if len(keep) == 5:
        keep.sort(key=lambda k: math.atan2(delta[k, 0], -delta[k, 1]))
        angles = np.array([math.atan2(delta[k, 0], -delta[k, 1]) for k in keep])
        gaps = np.diff(angles)
        if (
            (gaps > 0.123).all()
            and (gaps < 1.5).all()
            and angles[-1] - angles[0] > 0.89
            and (r[keep] < 4.5 * radius).all()
        ):
            fingers = [tuple(map(int, q[k])) for k in keep]
    return p, radius, fingers


def marked_palm(stack, side, arm):
    """The hand label often extends to the elbow. Find a neck in the
    silhouette just beyond the palm, so waving does not rotate the forearm.
    Measure the digits on the original silhouette at full working resolution."""
    d, yy = stack.d, stack.y
    rows, index = parts((stack.labels == HAND) & arm, max(30, int(0.086 * d * d)))
    for i, (x, y, w, h, n), _ in sorted(rows, key=lambda t: -t[1][-1]):
        if (
            not 0.32 * d < w < 2.31 * d
            or h < 0.44 * d
            or min(x, y) <= 1
            or x + w >= stack.w - 1
            or y + h >= stack.h - 1
        ):
            continue
        raised = y < stack.m.shoulder - 0.19 * d
        if not raised and y < stack.m.shoulder + 0.25 * d:
            continue
        mark = index == i
        outline = arm & grow(mark, max(2, 0.047 * d))
        flanks, ids = parts(outline, max(24, int(0.07 * d * d)))
        if not flanks:
            continue
        lead = max(flanks, key=lambda t: np.count_nonzero((ids == t[0]) & mark))
        contour = ids == lead[0]
        # Keep the cuff edge on the arm for the downward hand.
        if not raised:
            contour &= mark
        probe = contour & (yy < y + 2.1 * d) if raised else contour & (yy > y + h - 1.98 * d)
        info = joints(probe, d, raised)
        if not info:
            continue
        (px, py), rad, tips = info
        if raised:
            if len(tips) != 5:
                continue
            # First narrow cross-section, biased toward the anatomical wrist.
            strips = []
            for r in range(round(py + 0.74 * rad), min(stack.h, round(py + 1.64 * rad))):
                section = np.flatnonzero(contour[r])
                if section.size < 0.54 * rad or np.ptp(section) > 1.83 * rad:
                    continue
                score = np.ptp(section) + 0.34 * abs(r - py - 1.205 * rad)
                strips.append((score, r))
            if not strips:
                continue
            seam = min(strips)[1]
        else:
            seam = max(y + 1, round(py - 1.1 * rad))
            if not 0.3 * d < y + h - seam < 2.12 * d:
                continue
        start = max(0, seam - max(1, round(0.024 * d)))
        end = min(stack.h, seam + max(1, round(0.024 * d)) + 1)
        near = np.where(contour[start:end])[1]
        if len(near) < 4 or not 0.086 * d < np.ptp(near) < 0.92 * d:
            continue
        wx = int(np.median(near))
        if abs(wx - px) > 0.83 * d:
            continue
        area = contour & ((yy <= seam) if raised else (yy >= seam))
        if area.sum() < d * d * 0.133:
            continue
        return Palm(side, raised, area, (wx, seam), (px, py), float(rad), tips)
    return None


def find_palms(stack, arms):
    if not arms.any() or stack.d < 37:
        return {}
    d = stack.d
    yy, xx = stack.y, stack.x
    r, g, b = [c.astype("int16") for c in cv.split(stack.rgb)]
    warm = skinfield(stack.source) & (r - b >= 20) & (r > 160) & (stack.alpha > 98)
    out = {}
    for side, half in [("R", xx < stack.m.center), ("L", xx >= stack.m.center)]:
        arm = arms & half
        if not arm.any():
            continue
        explicit = marked_palm(stack, side, arm)
        if explicit:
            out[side] = explicit
            continue
        x0, y0, w0, h0 = box(arm)
        for raised in [True, False]:
            if raised and y0 > stack.m.shoulder - 0.24 * d:
                continue
            bound = y0 if raised else y0 + h0 - 1
            # A forearm disappearing through the canvas is not a wrist.
            if bound <= 1 or bound >= stack.h - 2:
                continue
            sign = -1 if raised else 1
            pigment = warm & arm & (r - g >= (14 if raised else 24)) & (abs(yy - bound) < 2.36 * d)
            if not raised:
                # Light cool-pink skin can be bluer than a warm cream sleeve.
                # Select this case from a distal colour sample on the actual arm.
                sample = arm & (abs(yy - bound + 0.52 * d) < 0.24 * d)
                if (
                    sample.sum() > 32
                    and np.median((r - b)[sample]) < 27
                    and np.median((r - g)[sample]) >= 15
                ):
                    pigment = (
                        arm & (r > 149) & (r - g >= 12) & (r > b - 4) & (abs(yy - bound) < 2.15 * d)
                    )
            radius = max(1, round(d * 0.031))
            mask = grow(grow(close(pigment, max(1, round(0.018 * d))), -radius), radius)
            rows, index = parts(mask, max(40, int(0.086 * d * d)))
            for i, (x, y, w, h, n), (cx, cy) in sorted(rows, key=lambda a: -a[1][-1]):
                end = y if raised else y + h - 1
                if (
                    not 0.43 * d < max(w, h) < 2.27 * d
                    or not 0.35 * d < min(w, h)
                    or abs(end - bound) > 0.18 * d
                ):
                    continue
                if not 0.22 < n / (w * h) < 0.92 or x <= 1 or x + w >= stack.w - 1:
                    continue
                core = index == i
                seam = round(y + h - 0.16 * d if raised else y + 0.044 * d)
                region = arm & grow(core, max(3, 0.206 * d)) & ((yy - seam) * sign >= 0)
                if region.sum() < 0.135 * d * d:
                    continue
                # Hit the same connected finger/hand contour as the skin,
                # not a nearby sleeve at the same height.
                matches, ii = parts(region, max(16, int(0.06 * d * d)))
                if not matches:
                    continue
                k = max(matches, key=lambda v: np.count_nonzero((ii == v[0]) & core))[0]
                region = ii == k
                near = np.where(region & (abs(yy - seam) <= max(1, round(0.038 * d))))[1]
                if len(near) < 4 or np.ptp(near) > 0.94 * d or np.ptp(near) < 0.094 * d:
                    continue
                wrist = (int(np.median(near)), seam)
                joint = joints(region, d, raised)
                if joint is None:
                    continue
                p, rad, tips = joint
                if (p[1] - wrist[1]) * sign < 0.11 * d or abs(p[0] - wrist[0]) > 0.77 * d:
                    continue
                if raised and len(tips) != 5:
                    continue
                if not raised and p[1] < stack.m.shoulder + 0.33 * d:
                    continue
                out[side] = Palm(side, raised, region, wrist, p, float(rad), tips)
                break
            if side in out:
                break
    return out
