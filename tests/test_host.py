"""The web UI stays local. No networking beyond the temporary loopback server."""

import io
import json
import re
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from atelier import facekit
from atelier.jobs import Manager
from atelier.server import Handler, Service


class Host(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.manager = Manager(cls.tmp.name)
        cls.service = Service(cls.manager, 0)
        cls.origin = cls.service.origin
        cls.thread = threading.Thread(target=cls.service.serve_forever, daemon=True)
        cls.thread.start()
        cls.client = build_opener(ProxyHandler({}))
        with cls.client.open(cls.origin + "/", timeout=10) as f:
            html = f.read().decode()
            cls.page = html
            cls.policy = f.headers["Content-Security-Policy"]
            cls.token = re.search(r'<meta name="session" content="([^"]+)"', html).group(1)

    @classmethod
    def tearDownClass(cls):
        cls.service.shutdown()
        cls.service.server_close()
        cls.thread.join(4)
        cls.tmp.cleanup()

    def issue(self, path, value=None, auth=True, origin=None, extra=None):
        h = {"Origin": self.origin if origin is None else origin}
        if auth:
            h["X-Lumi-Session"] = self.token
        if extra:
            h.update(extra)
        if value is not None and not isinstance(value, bytes):
            value = json.dumps(value).encode()
        req = Request(self.origin + path, data=value, headers=h)
        try:
            with self.client.open(req, timeout=20) as f:
                return f.status, f.read()
        except HTTPError as e:
            with e:
                return e.code, e.read()

    def test_tab_closed_mid_response(self):
        for status in (200, 404):
            for stage in ("headers", "body"):
                with self.subTest(status=status, stage=stage):
                    h = Handler.__new__(Handler)
                    h.command = "GET"
                    h.close_connection = False
                    h.send_response = Mock()
                    h.send_header = Mock()
                    h.end_headers = Mock()
                    h.wfile = Mock()
                    stop = h.end_headers if stage == "headers" else h.wfile.write
                    stop.side_effect = ConnectionAbortedError()
                    h.route = lambda: h.reply(status, b"frame")
                    h.handle_one()
                    self.assertTrue(h.close_connection)
                    h.send_response.assert_called_once_with(status)
                    stop.assert_called_once()

    def test_face_stage_permissions_and_explicit_setup(self):
        with patch("atelier.facekit.prepare", return_value={"ready": True}) as install:
            for path in ("/", "/perform", "/ui/face-worker.js", "/ui/perform.html"):
                with self.client.open(self.origin + path, timeout=10) as page:
                    perm = page.headers["Permissions-Policy"]
                    csp = page.headers["Content-Security-Policy"]
                    self.assertIn("connect-src 'self'", csp)
                    self.assertEqual("camera=(self)" in perm, path == "/perform")
                    self.assertEqual("microphone=(self)" in perm, path == "/perform")
                    self.assertEqual(
                        "wasm-unsafe-eval" in csp, path in ("/perform", "/ui/face-worker.js")
                    )
                    if path == "/perform":
                        html = page.read().decode()
                        self.assertIn('id="startCam"', html)
                        self.assertNotIn("%%SESSION%%", html)
            endpoint = "/api/face-kit"
            choice = {"install": facekit.BUNDLE}
            self.assertEqual(self.issue(endpoint, auth=False)[0], 403)
            self.assertEqual(self.issue(endpoint, choice, auth=False)[0], 403)
            self.assertEqual(
                self.issue(endpoint, choice, origin="https://unrelated.invalid")[0], 403
            )
            self.assertEqual(self.issue(endpoint, {"install": "latest"})[0], 422)
            self.assertFalse(json.loads(self.issue(endpoint)[1])["ready"])
            for item in ["face_landmarker.task", "unknown", "%2e%2e/project.json"]:
                self.assertEqual(self.issue("/face-runtime/" + item)[0], 404)
            install.assert_not_called()
            self.assertEqual(self.issue(endpoint, choice)[0], 200)
            install.assert_called_once_with(self.manager.home)

    def test_loopback(self):
        self.assertIn("connect-src 'self'", self.policy)
        with patch.object(self.manager.bridge, "available", return_value=False):
            registration = json.loads(self.issue("/api/state")[1])["registration"]
        self.assertEqual(set(registration), {"rh", "zzai"})
        self.assertEqual(
            registration["rh"]["url"], "https://www.runninghub.ai/?inviteCode=rh-v1211"
        )
        self.assertEqual(registration["zzai"]["url"], "https://www.zzai.app/?s=lk8u.x")
        self.assertEqual(self.issue("/ui/reel.js")[0], 200)
        self.assertEqual(self.issue("/ui/signup.js")[0], 200)
        self.assertNotIn("%%SESSION%%", self.page)
        self.assertEqual(self.issue("/api/job/example", auth=False)[0], 403)
        self.assertEqual(self.issue("/api/job/example/start", {})[0], 422)
        self.assertEqual(
            self.issue("/api/import", b"nothing", origin="https://unrelated.invalid")[0], 403
        )
        self.assertEqual(self.issue("/health", extra={"Host": "other.test"})[0], 403)
        for url in [
            "/api/job/example/%2e%2e/portrait.png",
            "/ui/..%5cstudio.py",
            "/api/job/example/v1/unknown",
            "/api/job/example/v2/mic.zip",
            "/api/job/example/project.json",
            "/atelier/jobs.py",
        ]:
            self.assertEqual(self.issue(url)[0], 404, url)
        self.assertEqual(self.issue("/api/import", b"bad image")[0], 422)

    def test_example_endpoints(self):
        status, state = self.issue("/api/job/example")
        self.assertEqual(status, 200)
        j = json.loads(state)
        self.assertEqual(j["id"], "example")
        self.assertFalse(j.get("workbench"))
        self.assertFalse(j.get("tasks"))
        self.assertNotIn(b"apiKey", state)
        self.assertEqual(self.issue("/api/job/example/v1/scene")[0], 200)
        status, model = self.issue("/api/job/example/v1/camera.zip")
        self.assertEqual(status, 200)
        self.assertIsNone(zipfile.ZipFile(io.BytesIO(model)).testzip())

    def test_user_initiated_install_only(self):
        home = Path(self.tmp.name) / "Live2DModels"
        home.mkdir()
        choice = dict(generation=1, profile="camera", confirm="install")
        with patch("atelier.install.detect", return_value=home):
            path = "/api/job/example/install"
            self.assertEqual(self.issue(path, {})[0], 422)
            for _ in range(16):
                code, body = self.issue(path, choice, auth=False)
                self.assertEqual(code, 403)
                self.assertIn("重新加载", json.loads(body)["error"])
            self.assertEqual(self.issue(path, {**choice, "generation": 0})[0], 422)
            self.assertEqual(list(home.iterdir()), [])
            self.assertEqual(self.issue(path, choice)[0], 201)
            self.assertEqual(self.issue(path, choice)[0], 422)
            self.assertEqual(len(list(home.iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
