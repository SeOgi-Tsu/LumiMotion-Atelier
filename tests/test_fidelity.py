"""Numerical regressions for optional parts, presets and non-destructive repair.

These tests use small arrays and axis definitions. No service or device access.
"""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from atelier import flow, google_nb3, providers, retouch
from atelier.eyes import fit_local_lashes, resting_lash
from atelier.hands import resting_fingers
from atelier.jobs import settings
from atelier.moc import Axis
from atelier.performance import motions, opening, physics, vtube
from atelier.prompts import DETAIL, MULTI, NAMES, PROMPTS, TIERS
from atelier.vision import Eye, NeedReview, png


class LocalBlink(unittest.TestCase):
    def test_lid_has_mirrored_outer_tips_and_transparent_corners(self):
        left = resting_lash(85, 25, [65, 32, 47], "L")
        right = resting_lash(85, 25, [65, 32, 47], "R")
        np.testing.assert_array_equal(left, right[:, ::-1])
        a = right[..., 3]
        self.assertEqual(a.max(), 255)
        self.assertEqual(a[0].max(), 0)
        self.assertGreater(a[:, :36].sum(), a[:, -36:].sum())

    def test_ink_fit_ignores_fringe_and_respects_manual_center(self):
        # A high contrast connected curve, a lower colour edge and a pale
        # vertical stroke just beyond the outer corner.
        rgb = np.full((130, 150, 3), [249, 211, 218], np.uint8)
        y, x = np.ogrid[:130, :150]
        rgb[40:89, 28:43] = (198, 186, 236)
        rgb[54:79, 56:94] = (245, 243, 252)
        rgb[54:79, 62:88] = (96, 186, 253)
        top = 48 + 13 * ((x - 75) / 30) ** 2
        rgb[(abs(x - 75) <= 30) & (y >= top) & (y <= top + 6)] = (55, 31, 44)
        stack = SimpleNamespace(
            rgb=rgb,
            alpha=np.full(rgb.shape[:2], 255, np.uint8),
            d=110,
            w=150,
            h=130,
            manual={"left": [72, 64]},
        )
        e = Eye(72, 64, 76, 46)
        mask = fit_local_lashes(stack, e, "R")
        self.assertIsNotNone(mask)
        self.assertFalse(mask[:, :42].any())
        self.assertTrue(mask[75, 76])
        self.assertEqual((e.x, e.y), (72, 64))
        rgb[:] = 246
        self.assertIsNone(fit_local_lashes(stack, e, "R"))


def fixture_axes():
    axes = {}
    for k in "AngleX AngleY AngleZ BodyAngleX BodyAngleY BodyAngleZ EyeROpen EyeLOpen EyeBallX EyeBallY MouthOpenY MouthWidth Tongue Breath HairFront HairSide HairSideTip HairBack HairBackTip PinSwing Wing Pendant Hem Ribbon RibbonTip Sleeve Veil Wind Shoulder WristR RelaxR DigitR1 DigitR2 DigitR3".split():
        bound = 30 if k.startswith("Angle") else 10 if k.startswith("BodyAngle") else 1
        keys = (
            (0, 1) if k in ("Breath", "MouthOpenY", "EyeROpen", "EyeLOpen") else (-bound, 0, bound)
        )
        default = 1 if k.endswith("Open") else 0.5 if k == "Breath" else 0
        key = "Param" + k
        axes[key] = Axis(key, k, "test", keys, default)
    return axes


class Recovery(unittest.TestCase):
    def test_coverage(self):
        self.assertEqual(TIERS["fine"], tuple(PROMPTS)[:8])
        self.assertEqual(TIERS["pro"], TIERS["fine"] + DETAIL)
        self.assertEqual(set(NAMES), set(PROMPTS))
        self.assertEqual(google_nb3.STEPS, MULTI)
        self.assertEqual(len(MULTI), 10)
        got = [k for step in MULTI for k in google_nb3.targets(step) if k != "ground"]
        self.assertCountEqual(got, TIERS["pro"])
        self.assertEqual(len(got), len(set(got)))
        self.assertGreaterEqual(flow.MAX_FILES, len(got))
        for k in got:
            self.assertEqual(flow.named(k + ".png"), k)
        for k in DETAIL:
            req = providers.zz_contract(k, "fixture", "2:3", "2K")
            self.assertEqual("solid key green" in req["prompt"], k != "fabric")
            self.assertEqual(google_nb3.LABELS[k], NAMES[k])

    def test_respect_silhouette(self):
        a = np.zeros((120, 90), bool)
        a[7:72, 22:70] = True
        a[57:106, 22:35] = True
        a[57:111, 39:53] = True
        a[57:95, 58:70] = True
        tips = resting_fingers(a, 92, 23)
        self.assertEqual(len(tips), 3)
        self.assertTrue(all(a[y, x] for x, y in tips))
        a[55:111, 22:70] = True
        self.assertFalse(resting_fingers(a, 92, 23))

    def test_lining_covers_deep_cape_after_separation(self):
        from atelier.detail import cloth

        h, w = 206, 202
        y, x = np.ogrid[:h, :w]
        front = (x >= 62) & (x < 140) & (y >= 23) & (y < 185)
        arm = (x >= 148) & (x < 170) & (y >= 102) & (y < 188)
        cape = (x >= 129) & (x < 177) & (y >= 44) & (y < 102)
        torso = front | cape
        solid = torso | arm
        fabric = np.zeros((h, w, 4), "uint8")
        fabric[solid] = 255
        fabric[cape] = [0, 0, 255, 255]
        clean = np.zeros_like(fabric)
        clean[front | ((x >= 130) & (x < 170) & (y >= 44) & (y < 188))] = [216, 207, 183, 255]
        dressed = clean.copy()
        dressed[cape] = [82, 142, 211, 255]
        art = dressed[..., :3].copy()
        a = np.uint8(torso) * 255
        stack = SimpleNamespace(
            h=h,
            w=w,
            x=x,
            y=y,
            d=40,
            m=SimpleNamespace(center=100, jaw=24, waist=170, shoulder=36),
            solid=solid,
            interior=solid,
            alpha=np.uint8(solid) * 255,
            rgb=dressed[..., :3],
            extra={"fabric": fabric, "body": dressed, "lining": clean},
            image=lambda *args, **kwargs: None,
            paint_count=0,
            data=[],
            report={"plates": {"body": {"overlap": 1.0}}, "warnings": []},
        )
        cloth(stack, art, a, torso, arm)
        self.assertTrue(stack.report["plates"]["lining"]["used"])
        self.assertTrue((a[78:102, 151:166] > 128).all())
        self.assertFalse(a[92, 175])
        self.assertLess(abs(int(art[95, 155, 0]) - 216), 2)
        self.assertGreater(stack.report["plates"]["lining"]["shoulderPixels"], 0)

    def test_cropped_and_aligned_png(self):
        art = np.zeros((22, 26, 4), dtype="uint8")
        art[4:16, 3:23] = [43, 119, 162, 255]
        rect = [4, 5, 26, 22]
        size = [64, 96]
        spread = np.zeros((96, 64, 4), dtype="uint8")
        spread[5:27, 4:30] = art
        for pixels in [art, spread]:
            self.assertTrue(np.array_equal(retouch.decode(png(pixels), rect, size), art))
        spread[4, 7] = 255
        for bad in [b"not a PNG", png(spread), png(art[:10]), png(art[:, :, :3]), png(art * 0)]:
            with self.assertRaises(NeedReview):
                retouch.decode(bad, rect, size)

    def test_layer_revisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            layers = root / "v1/layers"
            layers.mkdir(parents=True)
            doc = {"generation": 1, "status": "done", "width": 64, "height": 96}
            item = dict(id="PinL", file="009_PinL.png", bounds=[5, 9, 20, 33])
            (layers / "layers.json").write_text(json.dumps(dict(layers=[item])))
            original = np.full((33, 20, 4), 255, dtype="uint8")
            (layers / item["file"]).write_bytes(png(original))
            corrected = original.copy()
            corrected[..., 1] = 77
            for change in [
                (2, "PinL", png(corrected)),
                (1, "../a", b"xx"),
                (1, "PinL", png(original[4:])),
            ]:
                with self.assertRaises(NeedReview):
                    retouch.stage(root, doc, change)
            self.assertNotIn("corrections", doc)
            retouch.stage(root, doc, (1, "PinL", png(corrected)))
            layer = SimpleNamespace(id="PinL", bounds=item["bounds"], pixels=original.copy())
            stack = SimpleNamespace(
                w=64, h=96, data=[layer], report={"regions": {}, "warnings": []}
            )
            retouch.apply(root, doc, stack)
            self.assertTrue(np.array_equal(layer.pixels, corrected))
            self.assertEqual(stack.report["corrections"], ["PinL"])
            self.assertEqual((layers / item["file"]).read_bytes(), png(original))
            layer.bounds = [6, 9, 20, 33]
            retouch.apply(root, doc, stack)
            self.assertTrue(stack.report["warnings"])
            retouch.stage(root, doc, (1, "PinL", None))
            self.assertFalse(doc["corrections"])


class Tracks(unittest.TestCase):
    def test_timing_and_anchors(self):
        axes = fixture_axes()
        p = settings(dict(pace=1.23, lag=0.73, steady=1.12))
        rest = settings({})
        self.assertEqual(len(p), 8)
        for key in p:
            with self.assertRaises(NeedReview):
                settings({key: float("nan")})
        self.assertAlmostEqual(rest["turn"], 1)
        clips = motions(axes, p)
        self.assertIn("Wrist", clips)
        self.assertNotIn("Wave", clips)
        self.assertAlmostEqual(clips["Idle"]["Meta"]["Duration"], 16 / 1.23, delta=1 / 120)
        self.assertEqual(clips["Speak"]["Meta"]["Duration"], 3.6)
        shots = opening(axes)
        self.assertEqual(shots["Meta"]["Duration"], 8.0)
        for c in shots["Curves"]:
            init = axes[c["Id"]].initial
            self.assertAlmostEqual(c["Segments"][1], init, places=4)
            self.assertAlmostEqual(c["Segments"][-1], init, places=4)
        for m in [*clips.values(), shots]:
            meta = m["Meta"]
            ids = set()
            for c in m["Curves"]:
                self.assertNotIn(c["Id"], ids)
                ids.add(c["Id"])
                a = axes[c["Id"]]
                s = c["Segments"]
                self.assertTrue(np.isfinite(s).all())
                self.assertTrue(np.all(np.diff(s[::3]) > 0))
                self.assertAlmostEqual(s[-2], meta["Duration"], places=5)
                self.assertGreaterEqual(min(s[1::3]), a.keys[0])
                self.assertLessEqual(max(s[1::3]), a.keys[-1])
                if meta["Loop"]:
                    self.assertEqual(s[-1], s[1])

    def test_delay_and_tracking_are_exported(self):
        axes = fixture_axes()
        slow = settings(dict(steady=1.4, lag=1.21))
        f = physics(axes, slow)
        b = physics(axes)
        self.assertEqual(f["Meta"]["PhysicsSettingCount"], 10)
        self.assertNotEqual(b, f)
        for p in f["PhysicsSettings"]:
            for q in p["Output"]:
                self.assertIn(q["Destination"]["Id"], axes)
                self.assertLess(q["VertexIndex"], len(p["Vertices"]))
        camera = vtube("LM", "Demo", "1", axes, True, slow)
        mic = vtube("LM", "Demo", "1", axes, False, slow)
        self.assertEqual(mic["ModelID"], camera["ModelID"])
        self.assertFalse(camera["FileReferences"]["IdleAnimation"])
        self.assertTrue(mic["FileReferences"]["IdleAnimation"])
        self.assertGreater(camera["ParameterSettings"][0]["Smoothing"], 13)
