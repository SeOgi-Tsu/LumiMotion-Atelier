"""Offline API, billing-guard and local import contracts. No credentials."""

import base64
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import numpy as np
from PIL import Image

from atelier import flow
from atelier import google_nb3 as google
from atelier.jobs import ROOT, Manager
from atelier.providers import CloudError, Declined, Uncertain, limit
from atelier.vision import NeedReview, png, rgba


def png_small(f):
    with Image.open(f) as img:
        return png(np.array(img.convert("RGBA").resize((342, 608), Image.Resampling.LANCZOS)))


def reply(raw):
    return {
        "status": "completed",
        "id": "simulated_36",
        "steps": [
            {"type": "user_input", "content": [{"type": "image", "data": "ignored"}]},
            {
                "type": "model_output",
                "content": [{"type": "text", "text": "omitted"}]
                + [
                    {
                        "type": "image",
                        "mime_type": "image/png",
                        "data": base64.b64encode(data).decode(),
                    }
                    for data in raw
                ],
            },
        ],
        "usage": {"total_tokens": 200, "unrelated": "omit"},
    }


def archive(pairs):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in pairs:
            z.writestr(name, data)
    return out.getvalue()


class GoogleContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.art = png_small(ROOT / "example" / "portrait.png")
        cls.parts = {
            "map": png_small(ROOT / "example/v1/map.png"),
            "ground": png(np.full((608, 342, 4), 255, dtype="uint8")),
        }
        with zipfile.ZipFile(ROOT / "example/v1/parts.zip") as z:

            def plate(name):
                f = next(
                    f for f in z.namelist() if "/aligned/" in f and f.endswith("_" + name + ".png")
                )
                return Image.open(io.BytesIO(z.read(f))).convert("RGBA")

            for role, keys in {
                "body": ["Body", "ArmR", "ArmL", "HandR", "HandL"],
                "back": ["Back"],
                "face": ["Face"],
                "fringe": ["Fringe", "LockL", "LockR"],
                "eyes": ["EyeL", "EyeR", "IrisL", "IrisR"],
                "closed": ["LidL", "LidR"],
                "mouth": ["Mouth"],
            }.items():
                item = plate(keys[0])
                for key in keys[1:]:
                    item.alpha_composite(plate(key))
                cls.parts[role] = png(np.array(item.resize((342, 608), Image.Resampling.LANCZOS)))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.manager = Manager(self.home)
        self.data = {"engine": "gemini", "tier": "fine", "allow": 4, "resolution": "2K"}

    def test_key_is_header_only_and_store_off(self):
        self.assertEqual([limit("gemini", t) for t in ("base", "fine")], [2, 4])
        self.assertEqual(limit("flow", "fine"), 0)
        key = "development-placeholder"
        api = google.Gemini(key)
        parts = [self.parts[n] for n in google.targets("decompose")]
        with patch.object(google, "build_opener") as http:
            net = http.return_value.open
            net.return_value.__enter__.return_value.read.return_value = json.dumps(
                reply(parts)
            ).encode()
            images, receipt = api.submit("decompose", self.art, "9:16", "2K")
            req = net.call_args.args[0]
            self.assertEqual(
                req.full_url, "https://generativelanguage.googleapis.com/v1beta/interactions"
            )
            self.assertEqual(req.get_header("X-goog-api-key"), key)
            self.assertNotIn(key.encode(), req.data)
            self.assertNotIn(key, req.full_url)
            self.assertEqual(req.get_header("Api-revision"), "2026-05-20")
            body = json.loads(req.data)
            self.assertFalse(body["store"])
            self.assertEqual(body["input"][0]["type"], "image")
            self.assertEqual(body["model"], "gemini-nano-banana-3")
            self.assertNotIn("background", body["response_format"])
            self.assertEqual(list(images), list(google.targets("decompose")))
            self.assertEqual(receipt, {"imageCount": 6, "id": "simulated_36", "total_tokens": 200})
        self.assertEqual(
            google.contract("map", self.art, "9:16", "1K")["response_format"]["background"],
            "transparent",
        )
        with self.assertRaises(CloudError):
            google.Gemini("")
        with self.assertRaises(CloudError):
            google.contract("map", self.art, "8:11", "1K")

    def test_malformed_reply_stops(self):
        blocks = [self.parts[k] for k in google.targets("decompose")]
        for broken in (blocks[:-1], [blocks[0]] * 6, [b"not png"], []):
            with self.assertRaises(CloudError):
                google.unpack(reply(broken), "decompose")
        with self.assertRaises(Uncertain):
            google.unpack({"status": "in_progress"}, "map")
        with self.assertRaises(CloudError):
            google.unpack(
                {"steps": [{"type": "model_output", "content": [{"type": "image", "data": "!"}]}]},
                "map",
            )
        for status, expected in [(401, Declined), (429, Declined), (502, Uncertain)]:
            with patch.object(google, "build_opener") as http:
                http.return_value.open.side_effect = HTTPError(
                    "about:blank", status, "omit", {}, None
                )
                with self.assertRaises(expected):
                    google.Gemini("test-only-key").submit("map", self.art, "9:16", "1K")
                self.assertEqual(http.return_value.open.call_count, 1)

    def test_end_to_end_stateless_gemini(self):
        j = self.manager.create(self.art, "验收")
        key = "simulated-key-not-written"
        with patch.object(google, "build_opener") as http:
            request = http.return_value.open
            with self.assertRaises(NeedReview):
                self.manager.launch(j["id"], dict(self.data, allow=2), key, blocking=True)
            self.assertFalse(request.called)
            request.return_value.__enter__.return_value.read.side_effect = [
                json.dumps(reply([self.parts[k] for k in google.targets(name)])).encode()
                for name in google.STEPS[:4]
            ]
            job = self.manager.launch(j["id"], self.data, key, blocking=True)
            self.assertEqual(job["status"], "done", job["message"])
            self.assertEqual(len(job["tasks"]), 4)
            self.assertEqual(request.call_count, 4)
            self.assertTrue(job["report"]["vtsZipChecked"])
            new = self.manager.launch(j["id"], {}, kind="rebuild", blocking=True)
            self.assertEqual(new["generation"], 2)
            self.assertEqual(request.call_count, 4)
        for f in self.home.rglob("*.json"):
            self.assertNotIn(key.encode(), f.read_bytes())

    def test_uncertain_wont_resend_or_start_followup(self):
        j = self.manager.create(self.art)
        with patch.object(google, "build_opener") as http:
            request = http.return_value.open
            request.side_effect = TimeoutError()
            for op in ("start", "resume"):
                result = self.manager.launch(
                    j["id"], self.data, "fake-key000", kind=op, blocking=True
                )
                self.assertEqual(result["status"], "uncertain")
            self.assertEqual(request.call_count, 1)
        self.assertEqual(list(result["tasks"]), ["map"])

    def test_replay_uses_validated_cached_images_after_pause(self):
        key = self.manager.create(self.art)["id"]
        for_new = []

        def staged(api, name, raw, ratio, res):
            for_new.append(name)
            if name == "map":
                self.manager.pause(key)
            return {n: self.parts[n] for n in google.targets(name)}, {
                "imageCount": len(google.targets(name))
            }

        with patch.object(google.Gemini, "submit", staged):
            j = self.manager.launch(key, self.data, "fake-key000", blocking=True)
            self.assertEqual(j["status"], "paused")
            j = self.manager.launch(key, self.data, "fake-key000", kind="resume", blocking=True)
            self.assertEqual(j["status"], "done", j["message"])
            self.assertEqual(for_new, list(google.STEPS[:4]))

    def test_manual_flow_route(self):
        j = self.manager.create(self.art, "图层")
        key = j["id"]
        with zipfile.ZipFile(io.BytesIO(flow.kit(self.art))) as z:
            self.assertIn("source.png", z.namelist())
            self.assertIn("extract.txt", z.namelist())
            self.assertEqual(len([f for f in z.namelist() if f.startswith("prompts/")]), 14)
        roles = ["eyes", "body", "fringe", "face", "back"]
        files = [(k + ".png", self.parts[k]) for k in roles]
        with patch.object(google, "build_opener") as http:
            saved = flow.stage(self.manager, key, archive(files))
            self.assertEqual([r["role"] for r in saved["flowFiles"]], roles)
            with self.assertRaises(NeedReview):
                flow.select(saved, {"body": "f" * 64})
            with self.assertRaises(NeedReview):
                flow.select(saved, {"body": saved["flowFiles"][1]["id"]})
            job = self.manager.launch(key, {"engine": "flow"}, blocking=True)
            self.assertEqual(job["status"], "done", job["message"])
            self.assertEqual(job["flowMap"], "inferred")
            self.assertTrue(job["report"]["vtsZipChecked"])
            self.assertEqual(job["cap"], 0)
            self.assertFalse(http.called)
            with self.assertRaises(NeedReview):
                flow.stage(self.manager, key, b"", reset=True)

    def test_flow_missing_and_invalid_files(self):
        key = self.manager.create(self.art)["id"]
        with self.assertRaises(NeedReview):
            self.manager.launch(key, {"engine": "flow"}, blocking=True)
        for bad in [
            b"not a png",
            b"PKouch",
            archive([("../map.png", self.parts["map"])]),
            archive([("empty.png", b"X")]),
        ]:
            with self.assertRaises(NeedReview):
                flow.stage(self.manager, key, bad)
        with self.assertRaises(NeedReview):
            flow.stage(self.manager, key, png(np.full((150, 150, 4), 255, dtype="uint8")))
        self.assertFalse((self.home / "map.png").exists())
        job = flow.stage(self.manager, key, self.parts["map"], "map.png")
        self.assertEqual(len(flow.select(job)), 1)
        self.assertEqual(flow.stage(self.manager, key, b"", reset=True)["flowFiles"], [])

    def test_small_feature_is_not_an_empty_source(self):
        data = self.parts["closed"]
        self.assertGreater((rgba(data, limit=None)[..., 3] > 80).sum(), 8)
        with self.assertRaises(NeedReview):
            rgba(data)
        with self.assertRaises(NeedReview):
            rgba(png(np.zeros((160, 160, 4), dtype="uint8")), limit=None)


if __name__ == "__main__":
    unittest.main()
