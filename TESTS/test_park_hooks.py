"""park_hooks.py: park only the matching hooks, restore them where they were.

Runs against a temporary USERPROFILE and LOCALAPPDATA; the real settings are
never read or written.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))
import park_hooks as ph  # noqa: E402

STUDIO = {"type": "command", "command": "C:\\Users\\x\\AppData\\Local\\Roblox\\StudioMCPHook.exe --event stop"}
OTHER = {"type": "command", "command": "python keepme.py"}


def group(*hooks, matcher=None):
    g = {"hooks": [copy.deepcopy(h) for h in hooks]}
    if matcher:
        g["matcher"] = matcher
    return g


class ParkHooks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.home, self.local = base / "home", base / "local"
        (self.home / ".claude").mkdir(parents=True)
        (self.home / ".codex").mkdir(parents=True)
        self.env = mock.patch.dict(os.environ, {"USERPROFILE": str(self.home), "LOCALAPPDATA": str(self.local)})
        self.env.start()
        self.claude = self.home / ".claude" / "settings.json"
        self.codex = self.home / ".codex" / "hooks.json"

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def write(self, path, doc):
        path.write_text(json.dumps(doc, indent=2), encoding="utf-8")

    def read(self, path):
        return json.loads(path.read_text(encoding="utf-8"))

    def test_round_trip_keeps_foreign_hooks_order_and_odd_events(self):
        original = {
            "model": "x",
            "hooks": {
                "Stop": [group(STUDIO), group(OTHER)],
                "UserPromptSubmit": [group(OTHER, STUDIO), group(OTHER, matcher="m")],
                "PostToolUse": [group(OTHER), group(STUDIO), group(OTHER, matcher="z")],
                "Odd": {"a": [1]},
                "Empty": [],
            },
        }
        self.write(self.claude, original)
        self.write(self.codex, {"hooks": {"Stop": [group(STUDIO)]}})

        self.assertEqual(len(ph.find(["roblox-studio"])), 4)
        parked = ph.park(["roblox-studio"])
        self.assertEqual(len(parked), 4)
        live = self.read(self.claude)
        text = json.dumps(live)
        self.assertNotIn("StudioMCPHook", text)
        self.assertIn("keepme.py", text)
        self.assertEqual(live["hooks"]["Odd"], {"a": [1]}, "a non-list event was rewritten")
        self.assertEqual(live["hooks"]["Empty"], [], "an already-empty event was deleted")
        self.assertEqual(live["hooks"]["UserPromptSubmit"][0], group(OTHER), "a foreign hook left its group")
        self.assertEqual(live["model"], "x")
        self.assertNotIn("Stop", self.read(self.codex)["hooks"])
        self.assertEqual(ph.find(["roblox-studio"]), [])
        self.assertEqual(ph.park(["roblox-studio"]), [], "a second park found work")

        ph.restore(["roblox-studio"])
        self.assertEqual(self.read(self.claude), original, "restore did not give back the exact file")
        self.assertEqual(self.read(self.codex), {"hooks": {"Stop": [group(STUDIO)]}})
        self.assertEqual(self.read(ph.store_path())["entries"], [])

    def test_restore_without_store_is_a_no_op(self):
        self.assertEqual(ph.restore(["roblox-studio"]), [])
        self.assertFalse(ph.store_path().exists())
        self.assertEqual(ph.main(["restore"]), 0)

    def test_failure_exits_non_zero(self):
        self.write(self.claude, {"hooks": {"Stop": [group(STUDIO)]}})
        with mock.patch.object(ph, "_write", side_effect=OSError("disk full")):
            self.assertEqual(ph.main(["park"]), 1)
        self.assertIn("StudioMCPHook", self.claude.read_text(encoding="utf-8"), "a failed park removed the hook")

    def test_write_retries_a_transient_replace_denial(self):
        doc = {"hooks": {"Stop": []}}
        real = os.replace
        calls = {"n": 0}

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] == 1:
                raise PermissionError(13, "Access is denied")
            return real(src, dst)

        with mock.patch.object(ph.os, "replace", side_effect=flaky):
            ph._write(self.claude, doc)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(self.read(self.claude), doc)


if __name__ == "__main__":
    unittest.main()
