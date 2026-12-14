"""Small integration exercises using only the included original sample."""

from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from atelier import registration
from atelier.install import unpack
from atelier.jobs import ROOT, Lease, Manager, NeedReview
from atelier.providers import ZZ_PARTS, Uncertain
from atelier.vision import align_output, analyze, canvas, rgba, skinfield


def small(source):
    with Image.open(source) as im:
        b = io.BytesIO()
        im.convert("RGBA").resize((320, 480), Image.Resampling.LANCZOS).save(b, "PNG")
        return b.getvalue()


class FixtureProvider:
    """Return images from the aligned layers in the example, never call HTTP."""

    def __init__(self):
        self.pending = {}
        self.submitted = []
        self.polls = []
        self.uploads = 0
        self.responses = {"map": small(ROOT / "example/v1/map.png")}
        names = {
            "body": "Body",
            "back": "Back",
            "face": "Face",
            "fringe": "Fringe",
            "mouth": "Mouth",
            "closed": "LidL",
            "eyes": "EyeL",
        }
        with zipfile.ZipFile(ROOT / "example/v1/parts.zip") as parts:
            for k, role in names.items():
                path = next(
                    s
                    for s in parts.namelist()
                    if s.endswith("_" + role + ".png") and "/aligned/" in s
                )
                self.responses[k] = small(io.BytesIO(parts.read(path)))
        self.cut = False

    def check_slot(self):
        pass

    def upload(self, data):
        self.uploads += 1
        return "test_ref"

    def start(self, code, source, ratio, size):
        if code in self.submitted:
            raise AssertionError("Duplicate submission")
        self.submitted.append(code)
        tid = "test_task_" + code
        self.pending[tid] = code
        if self.cut:
            self.cut = False
            raise Uncertain("Creation acknowledgement lost")
        return tid

    def poll(self, tid, code):
        self.polls.append(tid)
        if self.pending[tid] != code:
            raise AssertionError("Wrong task")
        keys = ZZ_PARTS if code == "decompose" else [code]
        return {k: k for k in keys}, 0.125

    def download(self, url):
        return self.responses[url]


class LocalJobs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.art = small(ROOT / "example/portrait.png")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.m = Manager(self.folder)
        self.m.interval = 0.003

    def tearDown(self):
        for th in self.m.active.values():
            th.join(10)
        self.tmp.cleanup()

    def test_local_and_rebuild(self):
        j = self.m.create(self.art, "示例/ local")
        k = j["id"]
        self.assertEqual(j["status"], "ready")
        self.assertFalse((self.m.path(k) / "upload.png").exists())
        a = self.m.launch(k, {"engine": "local"}, blocking=True)
        self.assertEqual(a["status"], "done", a["message"])
        self.assertEqual(a["generation"], 1)
        self.assertEqual(a["tasks"], {})
        self.assertTrue(a["report"]["vtsZipChecked"])
        version = self.m.path(k) / "v1"
        name = a["report"]["folder"]
        vals = {
            "manual": {"left": [136, 101], "right": [183, 101]},
            "adjust": {"turn": 0.8, "open": 1.2},
        }
        b = self.m.launch(k, vals, kind="rebuild", blocking=True)
        self.assertEqual(b["generation"], 2, b["message"])
        self.assertAlmostEqual(b["landmarks"]["left"]["x"], 136)
        self.assertEqual(b["adjust"]["turn"], 0.8)
        self.assertEqual(b["report"]["folder"], name)
        self.assertEqual(
            hashlib.sha256((version / "mic.zip").read_bytes()).hexdigest(),
            a["report"]["generatedFiles"]["mic.zip"]["sha256"],
        )
        self.assertNotEqual(
            b["report"]["generatedFiles"]["mic.zip"]["sha256"],
            a["report"]["generatedFiles"]["mic.zip"]["sha256"],
        )
        for profile in ("mic", "camera"):
            with zipfile.ZipFile(version / (profile + ".zip")) as z:
                self.assertIsNone(z.testzip())
                self.assertTrue(all(p.startswith(name + "/") for p in z.namelist()))
                doc = json.loads(z.read(f"{name}/{name}.vtube.json"))
                self.assertEqual(len(doc["ParameterSettings"]), a["report"][profile])
                self.assertTrue(z.read(f"{name}/{name}.moc3").startswith(b"MOC3"))
        self.assertTrue((version / "art.psd").read_bytes().startswith(b"8BPS"))
        with zipfile.ZipFile(version / "parts.zip") as z:
            paths = [p for p in z.namelist() if "/aligned/" in p]
            self.assertEqual(len(paths), a["report"]["meshes"])
            for p in paths:
                with Image.open(io.BytesIO(z.read(p))) as im:
                    self.assertEqual(im.size, (320, 480))
        with self.assertRaises(NeedReview):
            self.m.launch(k, {"engine": "local"})
        self.assertFalse(Lease.occupied(self.m.path(k)))

    def test_unknown_creation_resume_and_offline_rebuild(self):
        k = self.m.create(self.art, "interruption")["id"]
        provider = FixtureProvider()
        provider.cut = True
        self.m._client = lambda provider_name, secret: provider
        key = "test-secret-in-memory-only"
        a = self.m.launch(
            k,
            {"engine": "zzai", "tier": "base", "allow": 2, "registration": "lk8u.x"},
            key,
            blocking=True,
        )
        self.assertEqual(a["status"], "uncertain", a["message"])
        b = self.m.launch(k, dict(allow=2), key, "resume", True)
        self.assertEqual(b["status"], "uncertain")
        self.assertEqual(provider.submitted, ["map"])
        c = self.m.launch(k, dict(allow=2, task="test_task_map"), key, "resume", True)
        self.assertEqual(c["status"], "done", c["message"])
        self.assertEqual(provider.submitted, ["map", "decompose"])
        self.assertEqual(len(c["tasks"]), 2)
        self.assertNotIn(key, (self.m.path(k) / "project.json").read_text("utf8"))
        self.m._client = lambda *a: self.fail(
            "Offline rebind must not make provider requests"
        )
        d = self.m.launch(k, {}, kind="rebuild", blocking=True)
        self.assertEqual(d["generation"], 2, d["message"])
        self.assertEqual(provider.submitted, ["map", "decompose"])

    def test_invalid_map_blocks_followup(self):
        k = self.m.create(self.art)["id"]
        provider = FixtureProvider()
        provider.responses["map"] = self.art
        self.m._client = lambda *args: provider
        j = self.m.launch(
            k,
            {"engine": "zzai", "tier": "fine", "allow": 4, "registration": "existing"},
            "fixture",
            blocking=True,
        )
        self.assertEqual(j["status"], "failed")
        self.assertEqual(provider.submitted, ["map"])
        self.assertFalse((self.m.path(k) / "plates/map.png").is_file())

    def test_missing_or_wrong_referral_stops_before_any_provider_or_upload(self):
        k = self.m.create(self.art, "account check")["id"]
        self.m._client = lambda *a: self.fail(
            "An unchecked registration must not create a client"
        )
        self.m.bridge.available = lambda: self.fail(
            "No provider request before validation"
        )
        for service, code in [("workbench", "lk8u.x"), ("zzai", "rh-v1211")]:
            for value in (None, "", "other", code, True, {"verified": True}):
                with (
                    self.subTest(service=service, value=value),
                    self.assertRaises(NeedReview),
                ):
                    self.m.launch(
                        k,
                        {
                            "engine": service,
                            "tier": "base",
                            "allow": 4 if service == "workbench" else 2,
                            "registration": value,
                        },
                    )
                j = self.m.load(k)
                self.assertEqual(j["status"], "ready")
                self.assertFalse(j["tasks"])
                self.assertIsNone(j["engine"])

    def test_pinned_referral_paths_and_google_exemptions(self):
        for provider, link, code in [
            ("rh", "https://www.runninghub.ai/?inviteCode=rh-v1211", "rh-v1211"),
            ("workbench", "https://www.runninghub.ai/?inviteCode=rh-v1211", "rh-v1211"),
            ("zzai", "https://www.zzai.app/?s=lk8u.x", "lk8u.x"),
        ]:
            self.assertEqual(registration.program(provider)["url"], link)
            self.assertEqual(registration.program(provider)["code"], code)
            registration.validate(provider, code)
            registration.validate(provider, "existing")
            for other in (None, code.upper(), link, code + " ", "unlisted"):
                with self.assertRaises(NeedReview):
                    registration.validate(provider, other)
        for provider in ("local", "gemini", "flow"):
            self.assertIsNone(registration.program(provider))
            registration.validate(provider, None)
            with self.assertRaises(NeedReview):
                registration.validate(provider, "rh-v1211")

    def test_missing_consent(self):
        k = self.m.create(self.art)["id"]
        self.m._client = lambda *args: self.fail(
            "An unapproved launch cannot call the adapter"
        )
        for cap in (None, 0, 1, 4, 9):
            with self.assertRaises(NeedReview):
                self.m.launch(
                    k,
                    {
                        "engine": "zzai",
                        "tier": "base",
                        "allow": cap,
                        "registration": "existing",
                    },
                )
        self.assertIsNone(self.m.load(k)["engine"])
        self.assertFalse(self.m.busy(k))

    def test_one_worker_across_instances(self):
        k = self.m.create(self.art)["id"]
        other = Manager(self.folder)
        self.m.slot.acquire()
        try:
            self.m.launch(k, {"engine": "local"})
            self.assertEqual(other.load(k)["status"], "wait")
            with self.assertRaises(NeedReview):
                other.launch(k, {"engine": "local"})
            other.pause(k)
        finally:
            self.m.slot.release()
        self.m.active[k].join(8)
        self.assertEqual(other.load(k)["status"], "paused")
        self.assertFalse(Lease.occupied(self.m.path(k)))

    def test_paths_and_unsafe_input(self):
        for key in ["../projects", "A" * 32, "a" * 31, "example", "/tmp/a"]:
            with self.assertRaises(NeedReview):
                self.m.path(key)
        with self.assertRaises(NeedReview):
            self.m.create(b"not an image")
        k = self.m.create(self.art)["id"]
        for data in [
            {"manual": {"jaw": [1, float("nan")]}},
            {"manual": {"left": [-1, 2]}},
            {"adjust": {"turn": 20}},
        ]:
            with self.assertRaises(NeedReview):
                self.m.launch(k, data)
        self.assertEqual(self.m.load(k)["status"], "ready")

    def test_install_to_isolated_folder(self):
        home = self.folder / "Live2DModels"
        home.mkdir()
        folder = unpack(home, ROOT / "example/v1", "mic")
        doc = next(folder.glob("*.vtube.json"))
        before = doc.read_bytes()
        with self.assertRaises(NeedReview):
            unpack(home, ROOT / "example/v1", "camera")
        self.assertEqual(doc.read_bytes(), before)
        self.assertEqual(len(list(home.iterdir())), 1)
        with self.assertRaises(NeedReview):
            unpack(home, ROOT / "example/v1", "../xx")

    def test_pose_across_backgrounds_and_resampling(self):
        # Measure drift in eye-distance units instead of requiring a fixed
        # pixel location or relying on a project-specific detector.
        original = Image.open(ROOT / "example/portrait.png").convert("RGBA")
        original.thumbnail((576, 1024))
        _, _, neutral, _ = analyze(np.array(original))
        # Exercise the low-resolution warning at a measured inter-eye
        # distance instead of assuming the portrait has a fixed head size.
        scale = min(1.0, 35.5 / neutral.distance)
        tiny = original.resize(
            (round(original.width * scale), round(original.height * scale)),
            Image.Resampling.LANCZOS,
        )
        _, _, marks, details = analyze(np.array(tiny))
        self.assertLess(marks.distance, 41)
        self.assertTrue(any("脸部占比小" in notice for notice in details["warnings"]))
        paint = np.array(original)
        skin = skinfield(paint)
        paint[skin, 2] = paint[skin, 0] - 4
        paint[skin, 1] = paint[skin, 0] - 26
        matte = Image.new("RGB", original.size, "#fffbfa")
        matte.paste(original, (0, 0), original.getchannel("A"))
        off = Image.new("RGBA", (original.width + 150, original.height + 20))
        off.alpha_composite(original, (41, 11))
        for source, fmt, x, y in [
            (matte, "JPEG", neutral.center, neutral.ey),
            (Image.fromarray(paint), "PNG", neutral.center, neutral.ey),
            (
                ImageOps.mirror(original),
                "WEBP",
                original.width - neutral.center,
                neutral.ey,
            ),
            (off, "PNG", neutral.center + 41, neutral.ey + 11),
        ]:
            data = io.BytesIO()
            source.save(data, fmt)
            _, _, lm, report = analyze(rgba(data.getvalue()))
            self.assertEqual(lm.mode, "local")
            self.assertLess(abs(lm.center - x), neutral.distance * 0.09)
            self.assertLess(abs(lm.ey - y), neutral.distance * 0.09)
            self.assertLess(
                abs(lm.distance - neutral.distance), neutral.distance * 0.14
            )
            self.assertFalse(report["warnings"])

    def test_canvas_roundtrip(self):
        raw = rgba(self.art)[:439]
        fit, ratio, bounds = canvas(raw)
        self.assertTrue((raw == align_output(fit, fit.shape, bounds)).all())


if __name__ == "__main__":
    unittest.main()
