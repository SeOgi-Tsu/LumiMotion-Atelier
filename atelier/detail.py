"""Local articulation of registered parts. Nothing here depends on a character name.

Auxiliary plates are hints. An accepted silhouette still uses original paint at
neutral pose. Reject poor alignments independently without resubmitting.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np

from .layers import blend, feature_crop, nice_fill, pad, scale_rgba, soft, u8
from .vision import box, close, grow, keep, parts


def accepted(s, key, ok, note=None, **values):
    s.report["plates"][key] = {"used": bool(ok), **values}
    if not ok and note and key in s.extra:
        s.report["warnings"].append(note)


def cloth(s, base, a, torso, arms):
    layer = s.extra.get("fabric")
    if layer is None:
        return
    d = s.d
    m = s.m
    x = s.x
    y = s.y
    r, g, b = cv.split(layer[:, :, :3])
    active = (layer[..., 3] > 54) & s.solid & (y > m.jaw - 0.1 * d)
    data = (r > 158).astype("uint8") + 2 * (g > 158).astype("uint8") + 4 * (b > 158).astype("uint8")
    data[~active] = 0
    all_cloth = np.isin(data, [1, 2, 4, 5, 7])
    cov = float(np.count_nonzero(all_cloth & torso) / max(1, torso.sum()))
    if cov < 0.66 or np.count_nonzero((data == 7) & torso) < 0.12 * torso.sum():
        accepted(s, "fabric", False, "衣装分区与人物错位，保留原来的身体层。", overlap=round(cov, 4))
        return
    accepted(s, "fabric", True, overlap=round(cov, 4))
    dressed = s.extra.get("body")
    if dressed is not None and s.report["plates"].get("body", {}).get("overlap", 0) > 0.94:
        # A visible neckline or lock on the source must not be printed
        # twice. In these corridors, prefer unoccluded shoulder paint.
        region = (y > m.shoulder - 0.187 * d) & (y < m.waist - 0.12 * d) & ~arms
        reliable = region & (dressed[..., 3] > 30) & (a > 0)
        base[reliable] = dressed[..., :3][reliable]
        a[region & (dressed[..., 3] < 9)] = 0
    contact = grow(torso, 2) & (a > 36)
    garment = (abs(x - m.center) < 1.63 * d) & (y < m.waist + 0.67 * d) & (y > m.jaw)
    bow = keep((data == 1) & contact & garment, max(8, int(0.014 * d * d)), 5)
    jewel = keep((data == 2) & contact & garment, max(7, int(0.0037 * d * d)), 5)
    veil = keep(
        (data == 4) & contact & (abs(x - m.center) > 0.68 * d) & (y > m.jaw + 0.15 * d),
        max(12, int(0.061 * d * d)),
        8,
    )
    if veil.sum() > 0.51 * torso.sum():
        veil[:] = False
    if (bow | jewel).sum() > 0.29 * torso.sum():
        bow[:] = False
        jewel[:] = False
    # Skirt motion is confined to a continuous span, below the measured waist.
    skirt = keep((data == 5) & contact & (y > m.shoulder + 0.86 * d), max(36, int(0.17 * d * d)), 2)
    if skirt.any():
        sx, sy, sw, sh = box(skirt)
        if sw < d or sh < 0.61 * d or sy > m.waist + 1.9 * d or skirt.sum() > 0.59 * torso.sum():
            skirt[:] = False
    # Repair a base beneath moving accessories only when the clean
    # underpainting and the dressed body coincide around the occlusion.
    under = s.extra.get("lining")
    good = False
    if under is not None:
        unmasked = torso & ~grow(veil | bow | jewel, 2) & (y > m.shoulder)
        use = under[..., 3] > 92
        overlap = float(np.count_nonzero(unmasked & use) / max(1, unmasked.sum()))
        ok = unmasked & use
        rgb_error = (
            float(np.median(np.abs(s.rgb[ok].astype("int16") - under[ok, :3]))) if ok.any() else 255.0
        )
        good = overlap > 0.74 and rgb_error < 43 and use.mean() < 0.946
        accepted(
            s,
            "lining",
            good,
            "饰物下方的衣料补画未对齐，改用局部接缝延展。",
            overlap=round(overlap, 4),
            medianError=round(rgb_error, 3),
        )
    # Work on the real body texture. Erase each foreground feature at its
    # original position before drawing a moving duplicate.
    if good and dressed is not None:
        # Estimate the local colour cast from areas visible in both
        # requests. A translated underpainting should not leave a
        # necklace-shaped patch of warmer or cooler skin.
        around = torso & ~grow(veil | bow | jewel, 0.055 * d) & s.interior
        around &= (under[..., 3] > 217) & (dressed[..., 3] > 217)
        diff = dressed[..., :3].astype("float32") - under[..., :3]
        around &= np.max(np.abs(diff), axis=2) < 39
        step = max(1, round(d * 0.024))
        size = (max(1, s.w // step), max(1, s.h // step))
        sigma = max(1, 0.168 * d / step)

        def blur(field):
            return cv.GaussianBlur(cv.resize(field, size, interpolation=cv.INTER_AREA), (0, 0), sigma)

        numerator = blur(diff * around[..., None])
        divisor = blur(around.astype("float32"))
        correction = cv.resize(numerator / np.maximum(0.094, divisor[..., None]), (s.w, s.h))
        under = under.copy()
        under[..., :3] = u8(under[..., :3] + np.clip(correction, -22, 22))
        del correction, diff
    clean = base.copy()
    opacity = a.copy()
    remove = bow | jewel
    if remove.any():
        coverage = grow(remove, max(1, 0.029 * d)) & contact
        x0, y0, w, h = pad(box(coverage), round(0.186 * d), a.shape)
        sl = np.s_[y0 : y0 + h, x0 : x0 + w]
        ok = coverage[sl]
        patch = cv.inpaint(clean[sl], ok.astype("uint8") * 255, max(2, 0.058 * d), cv.INPAINT_NS)
        if good:
            replace = ok & (under[sl][..., 3] > 166)
            patch[replace] = under[sl][..., :3][replace]
            s.paint_count += int(replace.sum())
        base[sl][ok] = patch[ok]
    if good:
        # The registered underpainting must also fill the top of a shoulder
        # which was never visible on the dressed input. Avoid borrowing a
        # second set of arms or hands from this full-body illustration.
        core = (under[..., 3] > 93) & (y > m.jaw + 0.18 * d) & (y < m.waist - 0.28 * d) & ~arms
        # Trace the shoulder all the way to the actual arm. A fixed
        # horizontal cutoff can leave a crescent of empty pixels when
        # a deep ruffle is pulled aside for the layer reveal.
        contact_band = grow(arms, 0.67 * d) if arms.any() else False
        sleeve_zone = (
            core & s.solid & (abs(x - m.center) < 2.02 * d) & ((y < m.shoulder + d) | contact_band)
        )
        edge = sleeve_zone & (veil | ~torso | grow(veil, 0.09 * d))
        edge |= core & grow(bow | jewel, 0.069 * d)
        base[edge] = under[edge, :3]
        a[edge] = under[edge, 3]
        # Use a broad lining around the tie. Tight patches can look like
        # a faint second bow during the split.
        stable = core & (abs(x - m.center) < 0.914 * d) & (y > m.jaw + 0.12 * d)
        where = soft(stable, max(2, 0.056 * d)) * (under[..., 3] / 255.0)
        base[:] = blend(base, under[..., :3], where)
    if veil.any():
        # A semantic mask can exclude a bright seam, or a strand over the
        # shoulder. Recover the outside silhouette from the dressed plate.
        dressed = s.extra.get("body")
        # Include the entire free edge when a clean lining is available.
        extra = (a > 3) & ~arms & ~skirt & ~veil & (y > m.shoulder - 0.012 * d)
        if good:
            outside = (under[..., 3] < 36) & grow(veil, 0.165 * d)
            extra &= outside
        else:
            extra &= grow(veil, 0.026 * d)
        if extra.sum() < 0.21 * veil.sum():
            veil |= extra
        if good and dressed is not None:
            # Reveal occluded folds beyond the visible edge of the shoulder.
            upper = (dressed[..., 3] > 63) & s.solid & (y < m.shoulder + 0.836 * d)
            edge = upper & (under[..., 3] < 57) & grow(veil, 0.146 * d) & ~arms
            veil |= edge
            clean[edge] = dressed[..., :3][edge]
            opacity[edge] = dressed[..., 3][edge]
        cloth_core = torso & ~veil & ~skirt
        nearest = veil & grow(cloth_core, 0.052 * d) & s.interior
        a[veil] = 0
        if good:
            # Keep a connected shoulder behind the transparent cape. Never
            # extend an opaque arm colour into a moving cape.
            nearest &= (under[..., 3] > 122) & ~grow(arms, 0.044 * d)
            base[nearest] = under[nearest, :3]
            a[nearest] = under[nearest, 3]
            a[(a > 0) & ~torso & (under[..., 3] < 23) & grow(veil, 0.165 * d) & (y > m.shoulder)] = 0
            a[arms & grow(veil, 0.249 * d) & (y > m.shoulder + 0.61 * d)] = 0
            join = sleeve_zone & (veil | ((a < 31) & grow(veil, 0.086 * d)))
            join |= sleeve_zone & (a < 40) & grow(a > 94, 0.018 * d) & (under[..., 3] > 155)
            base[join] = under[join, :3]
            a[join] = under[join, 3]
            s.report["plates"]["lining"]["shoulderPixels"] = int(join.sum())
            if dressed is not None:
                # The metallic edging belongs to the moving cape and is
                # already covered by its tuck. Continue the upper arm with
                # the lining instead of showing a ghost of the bright trim.
                cap = (
                    (y > m.shoulder + 0.171 * d)
                    & (y < m.shoulder + 1.66 * d)
                    & (abs(x - m.center) < 1.94 * d)
                )
                cap &= (under[..., 3] > 165) & (dressed[..., 3] > 110) & s.solid
                s.cape_seam = cap & grow(veil, 0.081 * d) & grow(arms, 0.061 * d)
                s.cape_lining = under
                s.cape_soft = soft(grow(s.cape_seam, 0.091 * d), max(1.0, 0.083 * d))
        elif nearest.any():
            filled = nice_fill(base, cloth_core, nearest, 0.10 * d)
            base[nearest] = filled[nearest]
            a[nearest] = 255
        for side, word, half in [("R", "左", x < m.center), ("L", "右", x >= m.center)]:
            part = veil & half
            if not part.any():
                continue
            tuck = grow(part, 0.104 * d) & (arms | cloth_core | skirt) & s.interior
            # Sample the interior silk, avoiding a dark edge from the arm.
            interior = grow(part, -0.034 * d)
            donor = interior if interior.sum() > 0.38 * part.sum() else part
            borders = tuck | (part & grow(arms, 0.031 * d))
            rgb = nice_fill(clean, donor, borders, 0.119 * d) if borders.any() else clean
            ag = np.where(part, opacity, 0).astype("uint8")
            ag[tuck] = 255
            if good and dressed is not None:
                top = (y < m.shoulder + 1.683 * d) & (ag > 0) & (dressed[..., 3] > 36)
                rgb = rgb.copy() if rgb is clean else rgb
                rgb[top] = dressed[top, :3]
                ag[top] = dressed[top, 3]
            s.image("Veil" + side, word + "侧 · 外披与薄纱", "veil", rgb, ag, side)
    if skirt.any():
        # Sample from far enough inside the thighs to exclude the skirt's
        # drawn hem, including pixels just outside the semantic outline.
        seam = skirt & grow(torso & ~skirt & ~veil, 0.092 * d) & s.interior
        a[skirt] = 0
        if seam.any():
            donor = torso & ~grow(skirt, 0.046 * d) & ~veil
            if donor.any():
                underneath = nice_fill(base, donor, seam, 0.16 * d)
                base[seam] = underneath[seam]
                a[seam] = 255
        sa = np.where(skirt, opacity, 0).astype("uint8")
        anchor = [int(sx + sw * 0.5), int(sy)]
        s.image("Skirt", "裙摆 · 裙褶外缘", "skirt", clean, sa, pivot=anchor)
    if good and arms.any():
        # Drop the duplicated cuff/skin fringe left by the arm plate, while
        # keeping the inpainted shoulder cap and a short registration strip.
        a[
            arms
            & (y > m.shoulder + 1.05 * d)
            & ~grow(skirt, 0.094 * d)
            & ~grow(torso & ~veil, 0.035 * d)
        ] = 0
        if hasattr(s, "cape_seam"):
            export_seam = s.cape_seam
            base[export_seam] = s.cape_lining[export_seam, :3]
            a[export_seam] = s.cape_lining[export_seam, 3]
    items = []

    def put(*args, **kw):
        item = s.image(*args, **kw)
        if item:
            items.append(s.data.pop())

    if bow.any():
        bx, by, bw, bh = box(bow)
        center_x = bx + 0.5 * bw
        center_y = by + min(0.29 * bh, 0.34 * d)
        nodes, index = parts(jewel, max(6, int(0.004 * d * d)))
        for i, (_, _, _, _, area), (cx, cy) in sorted(nodes, key=lambda v: -v[1][-1]):
            if abs(cx - center_x) < bw * 0.33 and by - 0.18 * d < cy < by + bh * 0.61:
                center_x, center_y = cx, cy
                break
        split = center_y + min(0.226 * d, bh * 0.21)
        loops = bow.copy()
        for side, word, half in [("R", "左", x < center_x), ("L", "右", x >= center_x)]:
            strip = keep(bow & (y > split) & half, max(8, int(0.044 * d * d)), 2)
            if not strip.any() or box(strip)[3] < 0.31 * d:
                continue
            pivot = [round(center_x), round(center_y)]
            put(
                "Tie" + side,
                word + "侧 · 领结垂带",
                "ribbon",
                clean,
                np.where(strip, opacity, 0),
                side,
                pivot=pivot,
            )
            loops &= ~strip
        if loops.any():
            put(
                "Bow",
                "领结 · 结翼",
                "bow",
                clean,
                np.where(loops, opacity, 0),
                pivot=[round(center_x), round(center_y)],
            )
    if jewel.any():
        rows, idx = parts(grow(jewel, 0.042 * d), max(4, int(0.004 * d * d)))
        for n, (i, (sx, sy, sw, sh, _), _) in enumerate(sorted(rows, key=lambda t: t[1][1])[:4], 1):
            bit = (idx == i) & jewel
            if bit.any():
                put(
                    "Charm" + str(n),
                    "宝石与挂坠 " + str(n),
                    "charm",
                    clean,
                    np.where(bit, opacity, 0),
                    pivot=[round(sx + sw * 0.5), int(sy)],
                )
    return items


def mouth_parts(s, tile, x0, y0, paint):
    """Lift teeth and tongue only from reliable painted mouth interiors."""
    h, w = tile.shape[:2]
    if w < 15 or h < 10 or paint != "completion":
        return False
    rgb = tile[:, :, :3].copy()
    r, g, b = cv.split(rgb.astype("int16"))
    y, x = np.ogrid[:h, :w]
    opaque = tile[..., 3] > 176
    teeth = keep(opaque & (g > 179) & (b > 151) & (y < h * 0.47), max(2, int(h * w * 0.004)), 2)
    vivid = opaque & (y > 0.46 * h) & (r - g > 25) & (r > 169) & (g > 78) & (g < 200)
    tongue = keep(vivid, max(4, int(0.028 * h * w)), 1)
    total = np.count_nonzero(opaque)
    if not total or teeth.sum() + tongue.sum() > 0.77 * total:
        return False
    active = []
    for name, key, region in [("牙齿", "Teeth", teeth), ("舌尖", "Tongue", tongue)]:
        if region.sum() >= 3:
            active.append((name, key, region))
    if not active:
        return False
    donor = opaque & ~(tongue | teeth) & (g < 154) & (y < h * 0.73)
    if donor.sum() < 6:
        return False
    cleaned = tile.copy()
    base_color = np.percentile(rgb[donor], 58, axis=0)
    cleaned[tongue | teeth, :3] = u8(base_color)
    s.add("Mouth", "口腔 · 开合", "mouth", x0, y0, cleaned, paint=paint)
    for name, k, bit in active:
        aa = np.where(bit, tile[..., 3], 0).astype("uint8")
        s.add(k, name, k.lower(), x0, y0, np.dstack((rgb, aa)), mask="Mouth", paint=paint)
    return True


def nose(s, fr, fa):
    """Keep a short independent nose plane on a blank face. Avoid
    synthesizing a nose on styles which draw none."""
    if "map" not in s.extra or s.d < 36:
        return None
    m = s.m
    d = s.d
    cx = 0.49 * m.center + 0.51 * m.mouth.x
    top = m.ey + 0.135 * d
    low = m.mouth.y - 0.114 * d
    x0, x1 = max(0, round(cx - d * 0.191)), min(s.w, round(cx + d * 0.191))
    y0, y1 = max(0, round(top)), min(s.h, round(low))
    if min(y1 - y0, x1 - x0) < 8:
        return None
    sl = np.s_[y0:y1, x0:x1]
    raw = s.rgb[sl]
    img = fr[sl]
    valid = fa[sl] > 202
    if valid.mean() < 0.83:
        return None
    h, w = raw.shape[:2]
    y, x = np.ogrid[:h, :w]
    ypos = (m.ey + 0.28 * d) - y0
    gray = cv.cvtColor(raw, cv.COLOR_RGB2GRAY).astype("float32")
    diff = gray - np.median(gray[valid])
    window = ((x - w * 0.5) / (0.156 * d)) ** 2 + ((y - ypos) / (0.134 * d)) ** 2 < 1
    lit = (diff > 7) & window & valid
    ink = (diff < -18) & window & valid & (abs(x - w * 0.5) < 0.074 * d)
    if (lit | ink).sum() < max(3, d * d * 0.00045) or ink.sum() > 0.007 * d * d:
        return None
    bit = close(lit | ink, max(1, d * 0.012))
    bit = grow(bit, max(1, d * 0.012)) & valid
    if bit.sum() > 0.175 * h * w:
        bit &= window
    fill = cv.inpaint(
        img, np.uint8(grow(bit, max(2, d * 0.024))) * 255, max(2, 0.067 * d), cv.INPAINT_NS
    )
    # Fill both skin and highlight in the original. A soft matte over this
    # patch preserves the painted edges without a sticker-shaped rectangle.
    alpha = u8(np.clip(soft(grow(bit, max(1, d * 0.009)), max(0.57, 0.008 * d)) * 1.22, 0, 1) * 255)
    matte = np.minimum(1, soft(grow(bit, max(1, d * 0.012)), max(0.62, d * 0.011)) * 1.3)
    fr[sl] = blend(img, fill, matte)
    return x0, y0, np.dstack([raw, alpha])


def occlusion(s, front, face_alpha):
    if "map" not in s.extra or not front.any():
        return
    d = s.d
    m = s.m
    x0 = max(0, int(m.center - d * 1.23))
    x1 = min(s.w, int(m.center + d * 1.23))
    y0 = max(0, int(m.ey - 1.18 * d))
    y1 = min(s.h, round(m.ey + 0.41 * d))
    sl = np.s_[y0:y1, x0:x1]
    hair = front[sl]
    if not hair.any():
        return
    yy = np.arange(y0, y1).reshape(-1, 1)
    shade = soft(hair, max(1, d * 0.026))
    shade = np.roll(shade, max(1, round(0.041 * d)), axis=0)
    shade[: max(1, round(0.041 * d))] = 0
    shade *= np.clip((m.ey + 0.36 * d - yy) / (0.38 * d), 0, 1)
    if not np.any(shade > 0.18):
        return
    rgba_ = np.zeros((*hair.shape, 4), np.uint8)
    rgba_[..., :3] = [125, 65, 112]
    rgba_[..., 3] = np.minimum(face_alpha[sl], u8(shade * 36))
    s.add("BangShade", "额前 · 刘海投影", "shade", x0, y0, rgba_, mask="Face", paint="procedural")


def detailed_eye(s, e, side, mask):
    if not all(t in s.extra for t in ("pupils", "whites")):
        return False
    wh = feature_crop(s.extra["whites"], e, side, round(s.m.center))
    pup = feature_crop(s.extra["pupils"], e, side, round(s.m.center))
    ok = bool(wh and pup)
    if ok:
        pupil, (px, py, pw, ph) = pup
        white, (x, y, w, h) = wh
        pcx = px + pw * 0.5
        pcy = py + ph * 0.5
        ok = bool(
            abs(pcx - e.x) < 0.32 * e.w
            and abs(pcy - e.y) < 0.39 * e.h
            and 0.205 * e.w <= pw < 0.85 * e.w
            and 0.56 < pw / ph < 1.46
            and abs(x + w * 0.5 - e.x) < 0.19 * e.w
            and abs(y + h * 0.5 - e.y) < 0.36 * e.h
            and 0.71 < w / e.w < 1.37
            and 0.47 < h / e.h < 1.47
        )
    accepted(s, "pupils" + side, ok)
    accepted(s, "whites" + side, ok)
    if not ok:
        return False
    rgb = white[:, :, :3]
    grey = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    alpha = white[..., 3]
    yy, xx = np.ogrid[y : y + h, x : x + w]
    sclera = (grey > 139) & (alpha > 116) & (abs(xx - e.x) < 0.478 * e.w)
    sclera = keep(close(sclera, max(1, round(0.014 * s.d))), 6, 1)
    if sclera.sum() < 0.125 * e.w * e.h:
        return False
    # Cap travel to the actual aperture, even for independently placed eyes.
    opening = grow(sclera, 1)
    shade = u8(255 * soft(opening, 0.52) * 1.13)
    cornea = np.minimum(alpha, shade)
    area = u8(255 * soft(sclera, 0.58))
    lash_alpha = u8(np.maximum(alpha.astype("float32") - area.astype("float32") * 0.99, 0))
    lash_alpha = np.maximum(lash_alpha, u8(alpha * np.clip((186.0 - grey) / 58.0, 0, 1)))
    # Protect the original lash flick. The separate white is only needed
    # where the pupil will no longer cover a painted eye.
    col = s.rgb[y : y + h, x : x + w]
    keep_src = np.max(np.abs(col.astype("int16") - rgb), axis=2) < 58
    lash_rgb = blend(rgb, col, 0.73 * keep_src)
    alt = s.extra.get("eyes")
    if alt is not None:
        # Rescue the lash tips and the skin-coloured upper fold. A blank
        # sclera pass can omit them entirely.
        rim = alt[y : y + h, x : x + w]
        gray_alt = cv.cvtColor(rim[..., :3], cv.COLOR_RGB2GRAY)
        detail = (rim[..., 3] > 12) & (yy < e.y) & (gray_alt < 201) & ~grow(opening, 1)
        lash_rgb[detail] = rim[detail, :3]
        lash_alpha[detail] = np.maximum(lash_alpha[detail], rim[detail, 3])
    q = pupil.copy()
    # Preserve source iris hues and the position of the main highlight.
    # The missing upper arc comes from the dedicated transparent plate.
    region = s.rgb[py : py + ph, px : px + pw]
    same = np.max(np.abs(q[..., :3].astype("int16") - region), axis=2) < 59
    q[..., :3] = blend(q[..., :3], region, 0.55 * same)
    light = cv.cvtColor(q[..., :3], cv.COLOR_RGB2GRAY)
    py0, px0 = np.ogrid[:ph, :pw]
    spots = (light > 231) & (q[..., 3] > 175) & (py0 < 0.61 * ph) & (abs(px0 - pw * 0.5) < 0.41 * pw)
    picks, idx = parts(spots, max(2, int(0.004 * pw * ph)))
    spark = None
    if picks:
        ix, (_, _, _, _, count), _ = max(picks, key=lambda o: o[1][-1])
        if count < 0.155 * pw * ph:
            hit = grow(idx == ix, max(1, pw * 0.032)) & (q[..., 3] > 24)
            spark = q.copy()
            spark[..., 3] = np.where(hit, q[..., 3], 0)
            q[..., :3] = cv.inpaint(
                q[..., :3], np.uint8(hit) * 255, max(1, 0.058 * pw), cv.INPAINT_NS
            )
    name = "画面左" if side == "R" else "画面右"
    prop = dict(cx=float(pcx), cy=float(pcy), radius=float(pw * 0.48))
    s.add(
        "Eye" + side,
        name + " · 眼白与遮罩",
        "eye",
        x,
        y,
        np.dstack([rgb, cornea]),
        side,
        paint="completion",
        **prop,
    )
    s.add(
        "Iris" + side,
        name + " · 完整虹膜",
        "iris",
        px,
        py,
        q,
        side,
        mask="Eye" + side,
        paint="completion",
        **prop,
    )
    if spark is not None:
        s.add(
            "Light" + side,
            name + " · 眼神光",
            "shine",
            px,
            py,
            spark,
            side,
            mask="Eye" + side,
            **prop,
        )
    # The lid turns on the canthi. Its upper rim lowers further than
    # the lower lash rises, keeping the painted lash thickness intact.
    split = np.broadcast_to(yy > e.y + 0.054 * e.h, lash_alpha.shape)
    below = np.where(split, lash_alpha, 0).astype("uint8")
    if np.count_nonzero(below > 94) > 0.011 * e.w * e.h:
        s.add(
            "Lower" + side,
            name + " · 下睫毛",
            "lower",
            x,
            y,
            np.dstack([lash_rgb, below]),
            side,
            paint="completion",
        )
        lash_alpha[split] = 0
    s.add(
        "Lash" + side,
        name + " · 睫线与眼褶",
        "lash",
        x,
        y,
        np.dstack([lash_rgb, lash_alpha]),
        side,
        paint="completion",
        upper=bool(not np.any(lash_alpha[split])),
    )
    return True


def smile_lid(s, e, side):
    tile = feature_crop(s.extra.get("happy"), e, side, round(s.m.center))
    if not tile:
        return
    pixels, (_, _, w, h) = tile
    if h > e.w * 0.63 or not 0.68 < w / e.w < 1.4:
        return
    width = round(np.clip(w, e.w * 0.82, e.w * 1.06))
    height = max(4, round(h * width / w))
    s.add(
        "Happy" + side,
        ("左" if side == "R" else "右") + " · 笑眼睫线",
        "happy",
        e.x - width * 0.5,
        e.y - height * 0.51,
        scale_rgba(pixels, width, height),
        side,
        paint="completion",
    )


def ornament(s, side, raw, mask):
    title = "左" if side == "R" else "右"
    part = s.extra.get("ornament")
    keep_original = np.where(mask, s.alpha, 0).astype("uint8")
    ok = False
    if part is not None:
        pick = grow(mask, max(2, 0.095 * s.d)) & (part[..., 3] > 26)
        overlap = np.count_nonzero(mask & pick) / max(1, mask.sum())
        if overlap > 0.776 and pick.sum() < 1.84 * mask.sum():
            # Preserve the crossing lock in front of accessories. Only trust
            # occluded paint within a very small band of the source mask.
            band = grow(mask, 0.024 * s.d) & pick & s.solid
            hint = part[..., 3]
            keep_original[band & ~mask] = hint[band & ~mask]
            take = band & ~mask
            if take.any():
                raw = raw.copy()
                raw[take] = part[take, :3]
                s.paint_count += int(take.sum())
                ok = True
        accepted(s, "ornament" + side, ok, overlap=round(float(overlap), 4))
    # Relative motion is confined to the outer half of each accessory.
    s.image(
        "Pin" + side,
        title + "侧 · 发饰",
        "pin",
        raw,
        keep_original,
        side,
        paint="repaired" if ok else "original",
    )


def front_plate(s, fp, rgb, alpha, front, pin, arms):
    """Restore sub-pixel strokes from a clean, registered fringe matte.
    The semantic map is a guide only. It cannot describe a one-pixel strand.
    """
    if fp is None:
        return rgb, alpha
    m = s.m
    d = s.d
    zone = (s.y < m.jaw + 0.3 * d) & (np.abs(s.x - m.center) < 1.41 * d)
    hint = fp[..., 3] > 116
    core = front & zone
    overlap = np.count_nonzero(core & hint) / max(1, core.sum())
    if overlap < 0.83 or (hint & zone).sum() > 1.94 * max(1, core.sum()):
        return rgb, alpha
    known = hint & core
    delta = np.abs(fp[known, :3].astype("int16") - s.rgb[known])
    if not delta.size or np.median(delta) > 31:
        return rgb, alpha
    # Reject a plate which filled either eye instead of separating the fringe.
    for e in [m.left, m.right]:
        section = hint[
            max(0, round(e.y - 0.084 * d)) : round(e.y + 0.07 * d),
            max(0, round(e.x - 0.11 * d)) : round(e.x + 0.11 * d),
        ]
        if section.size and section.mean() > 0.39:
            return rgb, alpha
    keep = hint & grow(front, 0.32 * d)
    if not keep.any():
        return rgb, alpha
    good = grow(keep, 0.071 * d) & (alpha > 1)
    near = zone | good
    # Only replace the foreground of the face and locks crossing the body.
    # A clean plate without an isolated part can still omit a whole curl.
    near &= grow(hint, 0.063 * d)
    edge = grow(hint, 0.022 * d) & (fp[..., 3] > 2) & s.solid
    edge &= grow(front, 0.28 * d) & ~arms
    near |= edge
    # A completed curl can reach past the flat map. Keep its taper even
    # where the original line disappears into a shoulder of the same hue.
    bridge = grow(front, 0.215 * d) & (s.y < m.waist) & (s.y > m.ey)
    actual = (fp[..., 3] > 32) & bridge
    if np.count_nonzero(actual) > 0.056 * d * d:
        near |= (fp[..., 3] > 1) & grow(actual, 0.161 * d) & ~arms & s.solid
    shade = fp[..., :3]
    original = (
        (np.max(np.abs(s.rgb.astype("int16") - shade), axis=2) < 54)
        & grow(front, -max(1, d * 0.017))
        & ~pin
    )
    ink = blend(shade, s.rgb, soft(original, 0.82) * 0.91)
    rgb[near] = ink[near]
    alpha[near] = np.minimum(fp[near, 3], s.alpha[near])
    alpha[(s.y > m.ey + 0.25 * d) & (abs(s.x - m.center) < 0.387 * d) & ~front & ~hint] = 0
    s.report["plates"]["fringe"]["fineEdge"] = True
    return rgb, alpha


def brow_layer(s, side, brow):
    """Extend the interrupted arc behind bangs from the sampled brow colour.
    The visible pixels of a short eyebrow are too few to follow a head turn."""
    e = s.m.left if side == "R" else s.m.right
    by, bx = np.where(brow)
    if not len(bx) or np.ptp(bx) > 0.742 * e.w or len(bx) < 4:
        return False
    sample = s.rgb[brow]
    light = cv.cvtColor(sample[None], cv.COLOR_RGB2GRAY)[0]
    good = light < np.percentile(light, 58) + 1
    if good.sum() < 3:
        return False
    color = np.median(sample[good], axis=0)
    span = max(4.0, 0.716 * e.w)
    sign = 1 if side == "L" else -1
    cx = e.x - sign * 0.027 * e.w
    x0 = max(0, round(cx - 0.53 * span))
    x1 = min(s.w, round(cx + 0.53 * span))
    ybase = float(np.median(by[good]))
    if not 0.145 * s.d < e.y - ybase < 0.78 * s.d:
        return False
    y0 = max(0, round(ybase - 0.196 * span))
    y1 = min(s.h, round(ybase + 0.242 * span))
    y, x = np.ogrid[y0:y1, x0:x1]
    u = sign * (x - cx) / (0.5 * span)
    slope = 0.072 * span
    shape = ybase - 0.038 * span + 0.078 * span * u**2 + slope * u
    thickness = max(0.65, 0.026 * span)
    field = np.exp(-0.5 * ((y - shape) / thickness) ** 2)
    taper = np.clip((1 - abs(u)) * 5, 0, 1) * (1 - 0.29 * u)
    alpha = u8(field * taper * 214)
    title = "画面左" if side == "R" else "画面右"
    return (
        s.add(
            "Brow" + side,
            title + " · 补齐眉弧",
            "brow",
            x0,
            y0,
            np.dstack((np.broadcast_to(u8(color), (*alpha.shape, 3)), alpha)),
            side,
            paint="repaired",
        )
        is not None
    )


def under_hair(s, rgb, a, back, rear, front, arms, face, body, tail, ear):
    """Keep the completed hair card intact inside the silhouette. A turn
    may reveal hair behind the cheek, upper arm, crown, collar and skirt.
    The visible edge still comes from the source painting."""
    d = s.d
    m = s.m
    matte = rear[..., 3]
    mask = matte > 93
    x, y = s.x, s.y
    central = (abs(x - m.center) < 1.13 * d) & (y > m.ey - 0.97 * d) & (y < m.jaw + 0.66 * d)
    # A back pass containing skin or eyes instead of the inner mass is
    # unsafe: retain only the registered, shallow extension in that case.
    inside = central & face
    if not inside.any() or np.count_nonzero(mask & inside) < 0.78 * inside.sum():
        return
    old = s.rgb[inside].astype("int16")
    copy = rear[inside, :3].astype("int16")
    if np.mean(np.max(np.abs(old - copy), axis=-1) < 27) > 0.52:
        return
    half = abs(x - m.center) < 1.76 * d
    # Follow the cap, avoid floating islands in transparent hair ornaments.
    allowed = s.interior & ~back & ~ear & ~tail & mask
    allowed &= front | arms | face | body | half
    # Do not extend an invented silhouette alongside a distant raised arm.
    allowed &= ~arms | half | (y > m.shoulder) | grow(back, 0.134 * d)
    core = keep(allowed | back, max(11, int(0.064 * d * d)), 5)
    fill = allowed & core
    a[fill] = matte[fill]
    rgb[fill] = rear[fill, :3]
    # Ease the hue difference across the hidden continuation when NB3
    # paints a darker inner mass behind a gap in the original hair.
    donors = (abs(x - m.center) < 1.81 * d) & back & mask
    if donors.sum() > 0.041 * d * d:
        step = max(1, round(d * 0.032))
        k = max(1, 0.21 * d / step)

        def low(arr):
            return cv.resize(
                arr.astype("float32"),
                (max(1, s.w // step), max(1, s.h // step)),
                interpolation=cv.INTER_AREA,
            )

        delta = (s.rgb.astype("float32") - rear[..., :3]) * donors[..., None]
        den = cv.GaussianBlur(low(donors), (0, 0), k)
        value = cv.GaussianBlur(low(delta), (0, 0), k) / np.maximum(0.11, den[..., None])
        spread = cv.resize(value, (s.w, s.h))
        rgb[fill] = u8(rgb[fill].astype("float32") + spread[fill] * 0.74)
    s.report["plates"]["back"]["interior"] = int(fill.sum())
