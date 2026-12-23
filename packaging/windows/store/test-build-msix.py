#!/usr/bin/env python3
"""python3 packaging/windows/store/test-build-msix.py"""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPT = Path(__file__).with_name("build-msix.py")
spec = importlib.util.spec_from_file_location("build_msix", SCRIPT)
msix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(msix)


class StorePackage(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.stage = Path(self.folder.name) / "stage"
        for name in ("RTSAI.exe", "OpenRA.Utility.exe", "COPYING", "AUTHORS", "VERSION", "mods/rtsai/mod.yaml", "mods/common/mod.yaml"):
            path = self.stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("abc123\n")

    def add(self, name):
        path = self.stage / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")

    def test_versions_rise_and_suit_the_store(self):
        order = ["0.4.0-alpha.6", "0.4.0-alpha.7", "0.4.0", "0.4.1-alpha.1", "0.5.0-alpha.1", "1.0.0"]
        numbers = [tuple(map(int, msix.package_version(v).split("."))) for v in order]
        self.assertEqual(numbers, sorted(set(numbers)))
        for number in numbers:
            self.assertGreater(number[0], 0)
            self.assertEqual(number[3], 0)
            self.assertLess(max(number), 65536)
        with self.assertRaises(ValueError):
            msix.package_version("nightly")

    def test_refuses_ea_content_other_games_and_the_companion(self):
        self.assertEqual(msix.problems(self.stage), [])
        for name in ("native-original-art.json", "global mix database.dat", "mods/rtsai/web/ea/audio/a.wav",
                     "mods/rtsai/a.MIX", "mods/rtsai-classic-core/mod.yaml", "companion/rtsai-companion.exe"):
            with self.subTest(name):
                self.add(name)
                self.assertTrue(msix.problems(self.stage))
                (self.stage / name).unlink()
                if name.startswith(("companion", "mods/rtsai-classic")):
                    (self.stage / name).parent.rmdir()
        self.assertEqual(msix.problems(self.stage), [])

    def test_folder(self):
        layout = Path(self.folder.name) / "layout"
        command = [sys.executable, str(SCRIPT), "--stage", str(self.stage), "--layout", str(layout), "--version", "0.4.0-alpha.7"]
        subprocess.run(command, check=True, capture_output=True)
        root = ET.parse(layout / "AppxManifest.xml").getroot()
        ns = {"f": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
              "uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10"}
        self.assertEqual(root.find("f:Identity", ns).get("Version"), "1.4.7.0")
        self.assertTrue((layout / root.find("f:Applications/f:Application", ns).get("Executable")).is_file())
        visual = root.find("f:Applications/f:Application/uap:VisualElements", ns)
        for key in ("Square150x150Logo", "Square44x44Logo"):
            self.assertTrue((layout / visual.get(key).replace("\\", "/")).is_file())
        self.assertFalse((layout / "OpenRA.Utility.exe").exists())
        self.assertIn("abc123", (layout / "SOURCE.txt").read_text())
        # Never written over.
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
