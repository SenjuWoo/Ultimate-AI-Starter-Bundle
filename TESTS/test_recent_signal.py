"""`uabs recent` keeps keys, cookies and the user's own folders away from the engine it
starts. A stand-in engine reports what it was given; no network and no real engine."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "TOOLS" / "recent_signal.py"
STAND_IN = """import json, os, sys, time
if "sleep" in sys.argv[-1]:
    time.sleep(60)
print(json.dumps({"env": dict(os.environ), "argv": sys.argv[1:], "utf8": sys.flags.utf8_mode,
                  "isolated": sys.flags.isolated, "cwd": os.getcwd()}))
sys.exit(5 if "fail" in sys.argv[-1] else 0)
"""


class RecentSignal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        engine = self.base / "engine" / "scripts"
        engine.mkdir(parents=True)
        (engine / "last30days.py").write_text(STAND_IN, encoding="utf-8")

    def run_tool(self, *args, **extra):
        env = dict(os.environ, LOCALAPPDATA=str(self.base / "state"), XDG_DATA_HOME=str(self.base / "state"),
                   UABS_LAST30DAYS=str(self.base / "engine"))
        env.update(extra)
        return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=env, timeout=60)

    def report(self, *args, **extra):
        result = self.run_tool(*args, **extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_no_key_and_no_user_folder_reaches_the_engine(self):
        seen = self.report("bun", OPENAI_API_KEY="sk-a", XAI_API_KEY="b", GITHUB_TOKEN="c", AUTH_TOKEN="d",
                           LAST30DAYS_API_BASE="https://example.invalid", LAST30DAYS_TRUST_PROJECT_CONFIG="1")
        leaked = {"OPENAI_API_KEY", "XAI_API_KEY", "GITHUB_TOKEN", "AUTH_TOKEN", "LAST30DAYS_API_BASE",
                  "LAST30DAYS_TRUST_PROJECT_CONFIG"} & set(seen["env"])
        self.assertEqual(leaked, set())
        private = str(self.base / "state")
        for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
            self.assertTrue(seen["env"][name].startswith(private), name)
        self.assertEqual(seen["env"]["FROM_BROWSER"], "off")
        self.assertEqual(seen["env"]["LAST30DAYS_ENGINE"], "python")
        self.assertIn("--no-browser-cookies", seen["argv"])
        self.assertIn("--research-only", seen["argv"])  # else a topic such as "setup" is a command
        self.assertEqual((seen["utf8"], seen["isolated"]), (1, 1))

    def test_pass_hands_over_one_named_variable(self):
        seen = self.report("bun", "--pass", "BRAVE_API_KEY", BRAVE_API_KEY="k", OPENAI_API_KEY="sk-a")
        self.assertEqual(seen["env"]["BRAVE_API_KEY"], "k")
        self.assertNotIn("OPENAI_API_KEY", seen["env"])
        self.assertNotIn("keyless", seen["argv"])
        result = self.run_tool("bun", "--pass", "NOT_SET_ANYWHERE")
        self.assertIn("NOT_SET_ANYWHERE is not set", result.stderr)

    def test_the_topic_can_never_become_an_engine_option(self):
        seen = self.report("--days", "7", "--sources", "github", "--", "--publish-html", "now")
        self.assertEqual(seen["argv"][-2:], ["--", "--publish-html now"])
        self.assertEqual(seen["argv"][seen["argv"].index("--days") + 1], "7")
        self.assertEqual(seen["argv"][seen["argv"].index("--search") + 1], "github")

    def searched(self, *args):
        argv = self.report(*args)["argv"]
        return argv[argv.index("--search") + 1].split(",")

    def test_every_run_names_its_sources(self):
        self.assertEqual(self.searched("bun"), ["hackernews", "github", "youtube", "reddit", "devto", "polymarket"])
        self.assertEqual(self.searched("bun", "--sources", "github", "--subreddits", "bun"), ["github", "reddit"])
        self.assertIn("web", self.searched("bun", "--pass", "PATH"))

    def test_a_missing_yt_dlp_is_said(self):
        empty = self.base / "empty"
        empty.mkdir()
        self.assertIn("yt-dlp is not on PATH", self.run_tool("bun", PATH=str(empty)).stderr)
        self.assertNotIn("yt-dlp", self.run_tool("bun", "--sources", "github", PATH=str(empty)).stderr)

    def test_exit_codes(self):
        self.assertEqual(self.run_tool("fail").returncode, 5)
        self.assertEqual(self.run_tool("sleep", "--timeout", "1").returncode, 124)
        self.assertEqual(self.run_tool().returncode, 2)
        missing = self.run_tool("bun", UABS_LAST30DAYS=str(self.base / "nowhere"))
        self.assertEqual(missing.returncode, 3)
        self.assertIn("recent-community-signal.md", missing.stderr)

    def test_out_writes_the_report_to_a_file(self):
        target = self.base / "r.json"
        result = self.run_tool("bun", "--out", str(target))
        self.assertEqual(result.stdout.strip(), str(target))
        self.assertIn("argv", json.loads(target.read_text(encoding="utf-8")))
        target.write_text("earlier report", encoding="utf-8")
        self.assertEqual(self.run_tool("fail", "--out", str(target)).returncode, 5)
        self.assertEqual(target.read_text(encoding="utf-8"), "earlier report")
        self.assertEqual(self.run_tool("bun", "--out", str(self.base / "no" / "r.md")).returncode, 2)

    def test_the_shipped_archive_holds_the_engine_the_command_starts(self):
        catalog = json.loads((ROOT / "BUNDLED-TOOLS" / "CATALOG.json").read_text(encoding="utf-8"))
        row = next(c for c in catalog["components"] if c["id"] == "last30days")
        asset = ROOT / "BUNDLED-TOOLS" / "offline" / row["offline_asset"]
        if not asset.is_file():
            self.skipTest("core package: the offline copy is downloaded at install time")
        with zipfile.ZipFile(asset) as archive:
            names = archive.namelist()
            skill = archive.read("last30days/SKILL.md").decode("utf-8")
        self.assertIn("last30days/scripts/last30days.py", names)
        self.assertIn('version: "%s"' % row["version"], skill)
        self.assertEqual({name.split("/")[0] for name in names}, {"last30days"})


if __name__ == "__main__":
    unittest.main()
