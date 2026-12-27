"""tools/compare_ports.py agrees a tree with itself and sees a changed driver."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from harness import ROOT

TOOL = ROOT / "tools" / "compare_ports.py"


def compare(base, *arguments):
    return subprocess.run([sys.executable, str(TOOL), str(base), *arguments],
                          capture_output=True, text=True)


class ComparePorts(unittest.TestCase):
    def test_a_tree_is_the_same_as_itself(self):
        done = compare(ROOT, "all", "--cases", "150")
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
        self.assertEqual(done.stdout.count(" 0 different"), 3)
        self.assertNotIn("not run", done.stdout)

    def test_one_poll_less_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(ROOT / "src", src)
            core = src / "ay_core.inc"
            text = core.read_text()
            self.assertEqual(text.count("UART_START_POLLS    EQU 240"), 1)
            core.write_text(text.replace("UART_START_POLLS    EQU 240", "UART_START_POLLS    EQU 239"))
            done = compare(tmp, "ay", "--cases", "150")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("DIFFERENT", done.stdout)

    def test_included_reset_wait_is_not_covered_by_the_reset_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(ROOT / "src", src)
            wait = src / "next_esp_reset.inc"
            wait.write_text(wait.read_text().replace("ld b, UART_RESET_FRAMES", "ld b, 1"))
            controls = src / "next_reset.inc"
            controls.write_bytes(controls.read_bytes() + b"; other\n")
            done = compare(tmp, "next", "--cases", "150")
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
        self.assertIn("uart_esp_reset_", done.stdout)
        self.assertIn("changed but not run here: next_esp_reset.inc\n", done.stdout)

    def test_unselected_unsampled_and_removed_files_are_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(ROOT / "src", src)
            (src / "next_im2_ring.inc").write_text("; other\n")
            (src / "removed.inc").write_text("; base only\n")
            for name in ("next_core.inc", "next_ready.inc", "ay_core.inc"):
                path = src / name
                path.write_bytes(path.read_bytes() + b"; other\n")
            done = compare(tmp, "next", "--cases", "1", "--seed", "1")
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
        self.assertIn("uart_read ", done.stdout)
        self.assertIn("changed but not run here: ay_core.inc, next_im2_ring.inc, next_ready.inc, removed.inc\n",
                      done.stdout)


if __name__ == "__main__":
    unittest.main()
