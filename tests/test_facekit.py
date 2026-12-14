"""Exercise optional tracking, offline use and private-media packaging without devices."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atelier import facekit
from atelier.server import studio_path
from atelier.vision import NeedReview
from tools.release import verify_assets


def digest(data):
    return hashlib.sha256(data).hexdigest()


class FaceKitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "projects"
        self.source = self.base / "offline"
        self.source.mkdir()
        self.data = {"vision_bundle.mjs": b"app", "face_landmarker.task": b"net"}
        manifest = {name: (len(data), digest(data)) for name, data in self.data.items()}
        pins = patch.dict(facekit.FILES, manifest, clear=True)
        pins.start()
        self.addCleanup(pins.stop)

    def test_inspect_is_inert_and_offline_cache_is_rechecked(self):
        with patch.object(facekit, "download") as fetch:
            self.assertEqual(facekit.inspect(self.home)["remaining"], 6)
            self.assertFalse(self.home.exists())
            for name, data in self.data.items():
                (self.source / name).write_bytes(data)
            self.assertTrue(facekit.prepare(self.home, self.source)["ready"])
            cache = facekit.directory(self.home)
            self.assertIsNone(facekit.valid_file(cache, "../face_landmarker.task"))
            self.assertEqual(facekit.valid_file(cache, "vision_bundle.mjs"), b"app")
            (cache / "vision_bundle.mjs").write_bytes(b"bad")
            self.assertEqual(facekit.inspect(self.home)["remaining"], 3)
            self.assertIsNone(facekit.valid_file(cache, "vision_bundle.mjs"))
            self.assertTrue(facekit.prepare(self.home, self.source)["ready"])
            self.assertTrue(facekit.prepare(self.home)["ready"])
            fetch.assert_not_called()

    def test_failed_install_keeps_only_verified_inputs_then_resumes(self):
        with patch.object(facekit, "download", side_effect=[b"app", b"bad"]) as fetch:
            with self.assertRaises(NeedReview):
                facekit.prepare(self.home)
            self.assertEqual(fetch.call_count, 2)
        cache = facekit.directory(self.home)
        self.assertEqual([p.name for p in cache.iterdir()], ["vision_bundle.mjs"])
        with patch.object(facekit, "download", side_effect=self.data.get) as fetch:
            self.assertEqual(facekit.prepare(self.home)["remaining"], 0)
            fetch.assert_called_once_with("face_landmarker.task")

    def test_no_implicit_online_fallback_or_parallel_installer(self):
        with patch.object(facekit, "download") as fetch:
            with self.assertRaises(NeedReview):
                facekit.prepare(self.home, self.source)
            with facekit.LOCK:
                with self.assertRaises(NeedReview):
                    facekit.prepare(self.home)
            fetch.assert_not_called()

    def test_studio_destinations_are_local(self):
        key = "f0" * 16
        self.assertEqual(studio_path(), "")
        self.assertEqual(studio_path(key), "/#" + key)
        self.assertEqual(studio_path(view="start"), "/#start")
        self.assertEqual(studio_path(key, "face"), "/perform#" + key)
        self.assertEqual(studio_path(key, "intro"), "/#" + key + "/intro")
        self.assertEqual(studio_path(key, "reel"), "/#" + key + "/reel")
        self.assertEqual(studio_path("example", "live"), "/#example/live")
        for p, mode in [("", "face"), ("../", "editor"), (key, "other"), (key + "?", "face")]:
            with self.subTest(p=p, mode=mode), self.assertRaises(NeedReview):
                studio_path(p, mode)


class ReleaseAssets(unittest.TestCase):
    def test_changed_sample_and_local_recordings_are_rejected(self):
        data = b"frozen"
        pins = {"example/v1/sample.zip": digest(data)}
        reviewed = {
            "tools/share-assets.json": json.dumps(pins).encode(),
            "example/v1/sample.zip": data,
            "docs/demo.md": b"# Example",
        }
        verify_assets(reviewed)
        for name in [
            "docs/my-take.webm",
            "docs/reel.mp4",
            "docs/imported.svg",
            "ui/foo.motion3.json",
            "tests/preview.moc3",
            "tests/notes.txt",
            "ui/media/voice.wav",
            "ui/.tracker/detector.js",
            "example/v1/sample.zip",
            "example/extra.md",
            "ui/custom.wasm",
            "docs/portrait.png",
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify_assets({**reviewed, name: b"\0backup"})
        del reviewed["example/v1/sample.zip"]
        with self.assertRaises(ValueError):
            verify_assets(reviewed)
