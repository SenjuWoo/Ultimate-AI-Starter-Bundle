"""The private prompt mirror check reports drift without exposing private text."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "TOOLS" / "check_prompt_mirrors.py"


class PromptMirrorTests(unittest.TestCase):
    def run_tool(self, *args, env=None):
        full_env = dict(os.environ)
        full_env.pop("UABS_PRIVATE_PROMPTS", None)
        full_env.pop("UABS_PROMPT_MIRROR_FAKE", None)
        if env:
            full_env.update(env)
        return subprocess.run(
            [sys.executable, str(TOOL), *args],
            capture_output=True, text=True, encoding="utf-8", timeout=60, env=full_env,
        )

    def fake_mirror(self, td: str, script: str) -> Path:
        folder = Path(td) / "private"
        folder.mkdir()
        (folder / "sync_private_prompts.py").write_text(script, encoding="utf-8")
        return folder

    def test_absent_mirror_is_skipped_not_failed(self):
        with tempfile.TemporaryDirectory() as td:
            bundle = Path(td) / "bundle"
            (bundle / "TOOLS").mkdir(parents=True)
            (bundle / "PROMPTS").mkdir()
            tool = bundle / "TOOLS" / TOOL.name
            tool.write_bytes(TOOL.read_bytes())
            result = subprocess.run(
                [sys.executable, str(tool)],
                capture_output=True, text=True, encoding="utf-8", timeout=60,
                env={k: v for k, v in os.environ.items() if k != "UABS_PRIVATE_PROMPTS"},
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("SKIPPED", result.stdout)
            self.assertEqual(result.stderr, "")

    def test_missing_explicit_folder_is_a_setup_error(self):
        with tempfile.TemporaryDirectory() as td:
            result = self.run_tool("--private", td)
            self.assertEqual(result.returncode, 2)
            self.assertIn("not found", result.stdout)

    def test_drift_exits_nonzero_and_never_echoes_private_text(self):
        with tempfile.TemporaryDirectory() as td:
            folder = self.fake_mirror(td, (
                "import sys\n"
                "print('DRIFT ' + r'C:\\\\private\\\\PRIVATE-1-START-AND-FINISH.txt')\n"
                "print('1 of 17 files differ from the bundle')\n"
                "print('PRIVATE-SECRET-WORDING-MUST-NOT-LEAK')\n"
                "sys.exit(1)\n"
            ))
            result = self.run_tool("--private", str(folder))
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("DRIFT", result.stdout)
            self.assertIn("PRIVATE-1-START-AND-FINISH.txt", result.stdout)
            self.assertNotIn("PRIVATE-SECRET-WORDING-MUST-NOT-LEAK", result.stdout + result.stderr)

    def test_clean_mirror_exits_zero(self):
        with tempfile.TemporaryDirectory() as td:
            folder = self.fake_mirror(td, (
                "import sys\n"
                "print('0 of 17 files differ from the bundle')\n"
                "sys.exit(0)\n"
            ))
            result = self.run_tool("--private", str(folder))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("current", result.stdout)

    def test_live_private_mirror_is_current_when_present(self):
        live = ROOT.parent.parent / "Ai private"
        if not (live / "sync_private_prompts.py").is_file():
            self.skipTest("private prompt mirror not present beside this checkout")
        result = self.run_tool()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("current", result.stdout)


if __name__ == "__main__":
    unittest.main()
