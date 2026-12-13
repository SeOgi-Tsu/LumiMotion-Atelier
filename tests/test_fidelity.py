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
from atelier.hands import resting_fingers
from atelier.jobs import settings
from atelier.moc import Axis
from atelier.performance import motions, opening, physics, vtube
from atelier.prompts import DETAIL, MULTI, NAMES, PROMPTS, TIERS
from atelier.vision import NeedReview, png


def fixture_axes():
    axes = {}
    for k in "AngleX AngleY AngleZ BodyAngleX BodyAngleY BodyAngleZ EyeROpen EyeLOpen EyeBallX EyeBallY MouthOpenY MouthWidth Tongue Breath HairFront HairSide HairSideTip HairBack HairBackTip PinSwing Wing Pendant Hem Ribbon RibbonTip Sleeve Veil Wind Shoulder WristR RelaxR DigitR1 DigitR2 DigitR3".split():
        bound = 30 if k.startswith("Angle") else 10 if k.startswith("BodyAngle") else 1
        keys = (0, 1) if k in ("Breath", "MouthOpenY", "EyeROpen", "EyeLOpen") else (-bound, 0, bound)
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
            stack = SimpleNamespace(w=64, h=96, data=[layer], report={"regions": {}, "warnings": []})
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
