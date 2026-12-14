"""Regression coverage for VTube Studio hotkey slots in both output paths."""

import json
import unittest
import zipfile
from pathlib import Path

from atelier.performance import vtube


class HotkeyTests(unittest.TestCase):
    def check_slots(self, cfg, has_wrist):
        slots = {h["Triggers"]["Trigger1"]: h["Triggers"]["ScreenButton"] for h in cfg["Hotkeys"]}
        self.assertTrue(cfg["HotkeySettings"]["UseKeyboardHotkeys"])
        self.assertFalse(cfg["HotkeySettings"]["UseOnScreenHotkeys"])
        expected = {"N" + str(n): n for n in range(1, 9)}
        expected["N0"] = -1
        if has_wrist:
            expected["N9"] = -1
        self.assertEqual(slots, expected)

    def test_keyboard_only_and_optional_hand(self):
        for cam in (True, False):
            for axes in ([], ["ParamWristL"], ["ParamWristR", "ParamFanR"]):
                with self.subTest(camera=cam, axes=axes):
                    self.check_slots(vtube("test", "test", "test", axes, cam), bool(axes))

    def test_bundled_builds(self):
        for mode in ("mic", "camera"):
            path = Path(__file__).resolve().parents[1] / "example/v1" / (mode + ".zip")
            with zipfile.ZipFile(path) as z:
                config, = [n for n in z.namelist() if n.endswith(".vtube.json")]
                self.check_slots(json.loads(z.read(config)), True)
