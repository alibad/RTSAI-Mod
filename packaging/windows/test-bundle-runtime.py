#!/usr/bin/env python3
"""Tests for bundle-runtime.py, on tiny made-up Windows programs. Runs anywhere: python3 test-bundle-runtime.py"""
import importlib.util, struct, subprocess, sys, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("bundle-runtime.py")
spec = importlib.util.spec_from_file_location("bundle_runtime", SCRIPT)
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


def program(*names, machine=0x8664):
    """The smallest file with a PE header, one section and an import table naming the given files."""
    table, text = b"", b""
    base = 0x1000
    for name in names:
        table += struct.pack("<5I", 0, 0, 0, base + 20 * (len(names) + 1) + len(text), 0)
        text += name.encode() + b"\0"
    section = table + bytes(20) + text
    optional = struct.pack("<H", 0x20B) + bytes(110) + struct.pack("<4I", 0, 0, base if names else 0, len(table)) + bytes(112)
    header = b"MZ" + bytes(58) + struct.pack("<I", 64) + b"PE\0\0" + struct.pack("<HHIIIHH", machine, 1, 0, 0, 0, len(optional), 0)
    raw = len(header) + len(optional) + 40
    return header + optional + b".rdata\0\0" + struct.pack("<4I", len(section), base, len(section), raw) + bytes(16) + section


class BundleRuntime(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.stage, self.source = Path(folder.name, "stage"), Path(folder.name, "source")
        self.stage.mkdir(), self.source.mkdir()

    def put(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def run_script(self, *extra):
        return subprocess.run([sys.executable, str(SCRIPT), "--stage", str(self.stage), *extra], capture_output=True, text=True)

    def test_copies_the_runtime_and_what_the_runtime_needs(self):
        self.put(self.stage / "soft_oal.dll", program("KERNEL32.dll", "api-ms-win-crt-heap-l1-1-0.dll", "MSVCP140.dll"))
        self.put(self.source / "msvcp140.dll", program("VCRUNTIME140_1.dll"))
        self.put(self.source / "vcruntime140_1.dll", program("KERNEL32.dll"))
        self.assertEqual(self.run_script("--check").returncode, 1)
        self.assertFalse((self.stage / "msvcp140.dll").exists())
        done = self.run_script("--source", str(self.source))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.stage / "vcruntime140_1.dll").exists())
        self.assertEqual(self.run_script("--check").returncode, 0)

    def test_a_local_ai_program_gets_its_own_copy(self):
        self.put(self.stage / "vcomp140.dll", program())
        self.put(self.stage / "companion/ai/runtime/whisper/ggml.dll", program("VCOMP140.DLL"))
        self.put(self.source / "vcomp140.dll", program())
        self.assertEqual(self.run_script("--source", str(self.source)).returncode, 0)
        self.assertTrue((self.stage / "companion/ai/runtime/whisper/vcomp140.dll").exists())

    def test_stops_on_a_missing_file_and_on_a_32_bit_runtime(self):
        self.put(self.stage / "game.exe", program("other.dll", "vcruntime140.dll"))
        self.put(self.source / "vcruntime140.dll", program(machine=0x14C))
        done = self.run_script("--source", str(self.source))
        self.assertEqual(done.returncode, 1)
        self.assertIn("MISSING other.dll", done.stderr)
        self.assertIn("MISSING vcruntime140.dll", done.stderr)


if __name__ == "__main__":
    unittest.main()
