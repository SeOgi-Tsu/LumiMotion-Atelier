"""Recorded response shapes, with zero network and zero billable calls."""

import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from atelier import providers as p
from atelier.prompts import PROMPTS


class Contracts(unittest.TestCase):
    def test_limits(self):
        for name, counts in [
            ("local", [0, 0, 0]),
            ("flow", [0, 0, 0]),
            ("gemini", [2, 4, 10]),
            ("zzai", [2, 4, 10]),
            ("rh", [4, 8, 14]),
            ("workbench", [4, 8, 14]),
        ]:
            self.assertEqual([p.limit(name, k) for k in ("base", "fine", "pro")], counts)
        with self.assertRaises(p.CloudError):
            p.limit("rh", "unexpected")

    def test_zzai_api_contract(self):
        key = "test-key-never-sent"
        c = p.Direct("zzai", key)
        items = ["https://media.invalid/%d.png" % i for i in range(6)]
        responses = [
            {"url": "https://media.invalid/ref.png", "file_type": "image", "expires_in": 86400},
            {"id": "task_map", "task_id": "task_map", "status": "queued"},
            {"code": "success", "data": {"status": "NOT_START"}},
            {"data": {"status": "SUBMITTED"}},
            {"data": {"status": "IN_PROGRESS"}},
            {
                "data": {
                    "status": "SUCCESS",
                    "result_url": items[1],
                    "usage": {"amount": "0.14", "currency": "CNY"},
                }
            },
            {"task_id": "task_decompose", "status": "queued"},
            {
                "code": "success",
                "data": {
                    "status": "SUCCESS",
                    "data": {"content": {"image_urls": items}},
                    "usage": {"amount": 1.07},
                },
            },
            b"pngdata",
        ]
        with (
            patch.object(p, "request", side_effect=responses) as api,
            patch.object(p, "public_url", side_effect=lambda x: x),
        ):
            src = c.upload(b"png")
            self.assertTrue(api.call_args.args[0].endswith("/v1/files/upload"))
            self.assertIn(b'name="file"', api.call_args.args[1][0])
            tid = c.start("map", src, "2:3", "2K")
            self.assertEqual(tid, "task_map")
            url, body, headers = api.call_args.args
            self.assertEqual(url, p.ZZ + "/v1/image/generations")
            self.assertEqual(headers["Authorization"], "Bearer " + key)
            self.assertEqual(
                body,
                dict(
                    images=[src],
                    resolution="2K",
                    aspect_ratio="2:3",
                    prompt=PROMPTS["map"],
                    model="zhenzhen-image-nb-3",
                ),
            )
            for _ in range(3):
                self.assertIsNone(c.poll(tid, "map"))
            self.assertEqual(c.poll(tid, "map"), ({"map": items[1]}, 0.14))
            self.assertEqual(c.currency, "CNY")
            tid = c.start("decompose", src, "2:3", "1K")
            body = api.call_args.args[1]
            self.assertEqual(body["model"], "zhenzhen-image-nb-3-layer-decomposition")
            self.assertEqual(len(body["metadata"]["layers"]), len(p.ZZ_PARTS))
            self.assertEqual(body["metadata"]["aspect_ratio"], "auto")
            self.assertFalse(set(body) & {"output_format", "negative_prompt", "background"})
            files, cost = c.poll(tid, "decompose")
            self.assertEqual(files, dict(zip(p.ZZ_PARTS, items)))
            self.assertEqual(cost, 1.07)
            self.assertEqual(c.download(files["face"]), b"pngdata")
            self.assertEqual(api.call_args.args, (files["face"],))
            self.assertTrue(api.call_args.kwargs["media"])
            self.assertNotIn(key, str(api.call_args))

    def test_zzai_reorders_and_rejects_incomplete(self):
        layers = [{"zindex": i, "url": "image" + str(i)} for i in reversed(range(6))]
        doc = {"data": {"status": "SUCCESS", "data": {"content": {"layers": layers}}}}
        self.assertEqual(p.zz_results(doc, "decompose")[0]["fringe"], "image5")
        layers.pop()
        with self.assertRaises(p.CloudError):
            p.zz_results(doc, "decompose")
        with self.assertRaises(p.Declined):
            p.zz_results({"data": {"status": "FAILURE"}}, "map")
        with self.assertRaises(p.Uncertain):
            p.provider_id({"code": 200})

    def test_rh_contract_and_membership(self):
        good = {"code": 0, "data": {"apiType": "NORMAL", "currentTaskCounts": 1, "remainPoint": 246}}
        token = "only-used-in-tests"
        c = p.Direct("rh", token)
        responses = [
            {"code": 0, "data": {"apiType": "ENTERPRISE"}},
            {"code": 0, "data": {"apiType": "NORMAL", "currentTaskCounts": 3, "remainPoint": 246}},
            good,
            {"code": 0, "data": {"fileName": "tmp/source.png"}},
            {"code": 0, "data": {"taskId": "rh_001", "taskStatus": "QUEUED"}},
            {"code": 804, "data": None},
            {"code": 0, "data": {"taskStatus": "SUCCESS"}},
            {
                "code": 0,
                "data": [
                    {"fileUrl": "https://media.invalid/result.png", "consume": {"chargedPoint": "89"}}
                ],
            },
        ]
        with patch.object(p, "request", side_effect=responses) as api:
            with self.assertRaises(p.Declined):
                c.check_slot()
            with self.assertRaises(p.Declined):
                c.check_slot()
            c.check_slot()
            src = c.upload(b"png")
            self.assertTrue(api.call_args.args[0].endswith("/task/openapi/upload"))
            raw = api.call_args.args[1][0]
            self.assertIn(b'name="fileType"', raw)
            self.assertIn(b'name="file"', raw)
            tid = c.start("fringe", src, "2:3", "1K")
            url, body, headers = api.call_args.args
            self.assertEqual(url, p.RH + "/task/openapi/ai-app/run")
            self.assertTrue(api.call_args.kwargs["create"])
            self.assertEqual(body["webappId"], p.APP_ID)
            attrs = {(q["nodeId"], q["fieldName"]): q["fieldValue"] for q in body["nodeInfoList"]}
            self.assertEqual(attrs["1", "image"], "tmp/source.png")
            self.assertEqual(attrs["32", "outputFormat"], "png")
            self.assertEqual(attrs["32", "prompt"], PROMPTS["fringe"])
            self.assertEqual(attrs["32", "aspectRatio"], "2:3")
            self.assertIsNone(c.poll(tid, "fringe"))
            self.assertEqual(
                c.poll(tid, "fringe"), ({"fringe": "https://media.invalid/result.png"}, 89)
            )

    def test_uncertain_submission_and_header(self):
        with patch.object(p, "build_opener") as factory:
            http = factory.return_value
            http.open.side_effect = TimeoutError()
            with self.assertRaises(p.Uncertain):
                p.request(p.ZZ + "/v1/image/generations", {}, create=True)
            self.assertEqual(http.open.call_count, 1)
            http.open.side_effect = HTTPError(
                p.ZZ, 502, "down", {"X-Task-Id": "task_created"}, io.BytesIO(b"")
            )
            self.assertEqual(p.request(p.ZZ, {}, create=True), {"id": "task_created"})

    def test_safe_download(self):
        for url in [
            "http://images.invalid/item",
            "https://127.0.0.1/a",
            "https://user@a.invalid/img",
            "file:///some",
            "https://[::1]/q",
        ]:
            with self.assertRaises(p.CloudError):
                p.public_url(url)
        for tid in ["..", "a/ab", "/?local", "xx", "a" * 180]:
            with self.assertRaises(p.CloudError):
                p.valid_id(tid)
        with self.assertRaises(p.CloudError):
            p.Direct("zzai", "line\nbreak")
        with self.assertRaises(p.CloudError):
            p.Direct("rh", "abc123456").download("https://media.invalid/abc123456")


if __name__ == "__main__":
    unittest.main()
