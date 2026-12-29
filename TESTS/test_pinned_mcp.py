"""An MCP server built from one commit: fetched exactly, built once, never half there.

Works on a local Git repository and a stand-in for npm; nothing is downloaded.
Runs standalone (`python TESTS/test_pinned_mcp.py`) and under pytest.
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))

import pinned_mcp as pm  # noqa: E402


def git(folder, *args):
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                           "-C", str(folder), *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


class Builds(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.source, self.state = self.temp / "source", self.temp / "state folder"
        self.source.mkdir()
        git(self.source, "init", "-q")
        git(self.source, "config", "uploadpack.allowAnySHA1InWant", "true")
        (self.source / "index.ts").write_text("fixed", encoding="utf-8")
        git(self.source, "add", "-A")
        git(self.source, "commit", "-q", "-m", "one")
        self.row = {"id": "demo-mcp", "install": "mcp-git-build", "entry": "build/index.js", "build_when_env": "DEMO_PATH",
                    "source_commit": git(self.source, "rev-parse", "HEAD"), "github": {"owner": "demo", "repo": "demo-mcp"}}
        self.npm_calls, self.fail_on = [], None
        self.real_run = pm.run
        for patch in (mock.patch.object(pm, "run", self.run_stub),
                      mock.patch.object(pm, "source_url", lambda row: str(self.source)),
                      mock.patch.object(pm, "which", lambda name: name)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_stub(self, command, cwd):
        if command[0] != "npm":
            return self.real_run(command, cwd)
        self.npm_calls.append(command[1:])
        if command[1] == self.fail_on:
            raise pm.BuildError("npm %s failed" % command[1])
        if command[1:3] == ["run", "build"]:
            out = Path(cwd) / "build"
            out.mkdir()
            (out / "index.js").write_text((Path(cwd) / "index.ts").read_text(encoding="utf-8"), encoding="utf-8")

    def test_the_named_commit_is_built_once_and_started_from_its_own_folder(self):
        wanted = self.row["source_commit"]
        (self.source / "index.ts").write_text("newer", encoding="utf-8")
        git(self.source, "commit", "-q", "-am", "two")
        built = pm.build(self.row, self.state)
        self.assertEqual(built, self.state / "mcp-servers" / "demo-mcp" / wanted / "build" / "index.js")
        self.assertEqual(built.read_text(encoding="utf-8"), "fixed", "the pinned commit, not the newest one")
        self.assertEqual([call[0] for call in self.npm_calls], ["ci", "run", "prune"])
        for call in self.npm_calls:
            if call[0] != "run":
                self.assertIn("--ignore-scripts", call)
        self.assertFalse((built.parents[1] / ".git").exists())
        self.npm_calls.clear()
        self.assertEqual(pm.build(self.row, self.state), built)
        self.assertEqual(self.npm_calls, [], "a finished build is started, not repeated")

    def test_a_failed_build_leaves_nothing_behind_and_can_be_repeated(self):
        for step in ("ci", "run", "prune"):
            self.fail_on = step
            with self.assertRaises(pm.BuildError):
                pm.build(self.row, self.state)
            self.assertIsNone(pm.built(self.row, self.state))
            self.assertEqual(list((self.state / "mcp-servers" / "demo-mcp").iterdir()), [], step)
        self.fail_on = None
        self.assertTrue(pm.build(self.row, self.state).is_file())

    def test_a_damaged_build_is_made_again_and_old_leftovers_go(self):
        built = pm.build(self.row, self.state)
        built.unlink()
        home = self.state / "mcp-servers" / "demo-mcp"
        old, young = home / ".build-0000aaaa", home / ".build-0000bbbb"
        for folder in (old, young):
            folder.mkdir()
        os.utime(old, (time.time() - 2 * pm.DAY,) * 2)
        self.assertEqual(pm.build(self.row, self.state), built)
        self.assertTrue(built.is_file())
        self.assertEqual({path.name for path in home.iterdir()}, {self.row["source_commit"], young.name}, "a build of another run stays")

    def test_the_users_git_and_node_settings_do_not_reach_the_build(self):
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.temp / "other"), "GIT_WORK_TREE": str(self.temp), "NODE_ENV": "production"}):
            env = pm.build_env()
            self.assertFalse([name for name in env if name.upper() in ("GIT_DIR", "GIT_WORK_TREE", "NODE_ENV")])
            self.assertTrue(pm.build(self.row, self.state).is_file())
        self.assertIn("--include=dev", self.npm_calls[0])

    def test_a_full_disk_is_a_message_and_not_a_traceback(self):
        with mock.patch.object(pm, "_build", side_effect=OSError(28, "No space left on device")):
            with self.assertRaisesRegex(pm.BuildError, "demo-mcp: .*No space left"):
                pm.build(self.row, self.state)

    def test_a_step_that_hangs_ends_with_everything_it_started(self):
        mark = self.temp / "mark"
        helper = "import sys,time\nfor _ in range(100):\n open(sys.argv[1],'a').write('x')\n time.sleep(0.1)"
        program = "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',%r,%r]);time.sleep(60)" % (helper, str(mark))
        with self.assertRaisesRegex(pm.BuildError, "took longer than 2 seconds"):
            self.real_run([sys.executable, "-c", program], self.temp, 2)
        size = mark.stat().st_size
        time.sleep(1)
        self.assertEqual(mark.stat().st_size, size)

    def test_the_toolbox_list_names_only_what_can_start(self):
        def server(launch):
            return {"id": "demo", "catalog_component": "demo-mcp", "note": "Demo", "command": launch[0], "args": launch[1:]}
        catalog, profiles, listed = self.temp / "CATALOG.json", self.temp / "PROFILES.json", self.state / pm.TOOLBOX
        catalog.write_text(json.dumps({"components": [self.row]}), encoding="utf-8")
        new = ["node", "%LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle\\" + pm.relative_entry(self.row).replace("/", "\\")]
        profiles.write_text(json.dumps({"profiles": [{"id": "p", "servers": [server(new), {"id": "x", "command": "x", "args": []}]}]}), encoding="utf-8")
        arguments = ["--toolbox", "--catalog", str(catalog), "--profiles", str(profiles), "--state-root", str(self.state)]

        def rows():
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pm.main(arguments), 0)
            return json.loads(listed.read_text(encoding="utf-8"))["profiles"][0]["servers"]
        self.assertIn("not built yet: uabs pinned_mcp.py demo-mcp", rows()[0]["note"])
        self.assertEqual(rows()[0]["note"].count("not built yet"), 1, "said once, however often the list is written")
        npm = server(["npx", "-y", "demo-mcp@1.0.0"])
        listed.write_text(json.dumps({"profiles": [{"id": "p", "servers": [npm]}]}), encoding="utf-8")
        self.assertEqual(rows()[0], npm, "the server of the last release can start, so it stays until the new one is built")
        pm.build(self.row, self.state)
        self.assertEqual(rows()[0], server(new))
        self.assertEqual(listed.read_bytes(), profiles.read_bytes())

    def test_only_a_full_commit_is_a_pin(self):
        full = self.row["source_commit"]
        for pin in ("main", "HEAD", full[:7], full[:-1] + "g", full + "0", "", None):
            with self.subTest(pin=pin), self.assertRaises(pm.BuildError):
                pm.build(dict(self.row, source_commit=pin), self.state)
        for entry in ("../index.js", "C:/index.js", "/index.js", ""):
            with self.subTest(entry=entry), self.assertRaises(pm.BuildError):
                pm.build(dict(self.row, entry=entry), self.state)
        self.assertEqual(self.npm_calls, [])
        self.assertFalse(self.state.exists())

    def test_a_missing_program_is_named(self):
        with mock.patch.object(pm, "which", lambda name: None if name == "npm" else name):
            with self.assertRaisesRegex(pm.BuildError, "npm is not installed"):
                pm.build(self.row, self.state)

    def test_due_builds_only_what_this_machine_can_use(self):
        catalog = self.temp / "CATALOG.json"
        catalog.write_text(json.dumps({"components": [self.row, {"id": "other", "install": "mcp-npx"}]}), encoding="utf-8")
        common = ["--catalog", str(catalog), "--state-root", str(self.state)]
        with mock.patch.object(pm, "user_env", lambda name: ""):
            self.assertEqual(pm.main(["--due"] + common), 0)
            self.assertEqual(pm.main(["--check"] + common), 0)
        self.assertEqual(self.npm_calls, [])
        with mock.patch.object(pm, "user_env", lambda name: "x" if name == "DEMO_PATH" else ""):
            self.assertEqual(pm.main(["--check"] + common), 1)
            self.assertEqual(pm.main(["--due"] + common), 0)
            self.assertEqual(pm.main(["--check"] + common), 0)
        self.assertTrue(pm.built(self.row, self.state))
        self.assertEqual(pm.main(["other"] + common), 1, "not a component this tool builds")


class UvVenvBuilds(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.source, self.state = self.temp / "source", self.temp / "state folder"
        self.source.mkdir()
        git(self.source, "init", "-q")
        git(self.source, "config", "uploadpack.allowAnySHA1InWant", "true")
        (self.source / "pyproject.toml").write_text("[project]\nname = 'demo-py'\nversion = '0.1.0'\n", encoding="utf-8")
        git(self.source, "add", "-A")
        git(self.source, "commit", "-q", "-m", "one")
        self.row = {
            "id": "demo-py", "install": "mcp-git-build", "builder": "uv-venv",
            "package_name": "demo-py", "opt_in": True,
            "entry": ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python",
            "source_commit": git(self.source, "rev-parse", "HEAD"),
            "github": {"owner": "demo", "repo": "demo-py"},
        }
        self.uv_calls, self.fail_on = [], None
        self.real_run = pm.run
        for patch in (mock.patch.object(pm, "run", self.run_stub),
                      mock.patch.object(pm, "source_url", lambda row: str(self.source)),
                      mock.patch.object(pm, "which", lambda name: name)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_stub(self, command, cwd):
        if command[0] != "uv":
            return self.real_run(command, cwd)
        self.uv_calls.append(command[1:])
        if command[1] == self.fail_on:
            raise pm.BuildError("uv %s failed" % command[1])
        if command[1] == "venv":
            py = Path(cwd) / self.row["entry"]
            py.parent.mkdir(parents=True, exist_ok=True)
            py.write_text("py", encoding="utf-8")

    def test_uv_venv_builds_from_pinned_commit_with_binary_only_deps(self):
        built = pm.build(self.row, self.state)
        self.assertEqual(built, self.state / "mcp-servers" / "demo-py" / self.row["source_commit"] / self.row["entry"])
        self.assertEqual([c[0] for c in self.uv_calls], ["venv", "pip"])
        pip_args = self.uv_calls[1]
        self.assertIn("--only-binary", pip_args)
        self.assertIn(":all:", pip_args)
        self.assertIn("--no-binary", pip_args)
        self.assertIn("demo-py", pip_args)
        self.assertFalse((built.parents[2] / ".git").exists())

    def test_uv_venv_failed_build_cleans_up(self):
        for step in ("venv", "pip"):
            self.fail_on = step
            with self.assertRaises(pm.BuildError):
                pm.build(self.row, self.state)
            self.assertIsNone(pm.built(self.row, self.state))
            self.assertEqual(list((self.state / "mcp-servers" / "demo-py").iterdir()), [], step)

    def test_opt_in_skipped_by_due_and_check_but_built_explicitly(self):
        catalog = self.temp / "CATALOG.json"
        catalog.write_text(json.dumps({"components": [self.row]}), encoding="utf-8")
        common = ["--catalog", str(catalog), "--state-root", str(self.state)]
        self.assertEqual(pm.main(["--due"] + common), 0)
        self.assertEqual(pm.main(["--check"] + common), 0)
        self.assertEqual(self.uv_calls, [])
        self.assertEqual(pm.main(["demo-py"] + common), 0)
        self.assertTrue(pm.built(self.row, self.state).is_file())

    def test_write_toolbox_checks_command_as_well_as_args(self):
        catalog, profiles, listed = self.temp / "CATALOG.json", self.temp / "PROFILES.json", self.state / pm.TOOLBOX
        catalog.write_text(json.dumps({"components": [self.row]}), encoding="utf-8")
        rel = "%LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle\\" + pm.relative_entry(self.row).replace("/", "\\")
        srv = {"id": "demo-py", "catalog_component": "demo-py", "note": "DemoPy", "command": rel, "args": ["-I", "-B", "-m", "demo"]}
        profiles.write_text(json.dumps({"profiles": [{"id": "p", "servers": [srv]}]}), encoding="utf-8")
        old_commit = "b" * 40
        old_entry = self.state / "mcp-servers" / "demo-py" / old_commit / self.row["entry"]
        old_entry.parent.mkdir(parents=True, exist_ok=True)
        old_entry.write_text("old", encoding="utf-8")
        old_srv = dict(srv, command="%LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle\\mcp-servers\\demo-py\\" + old_commit + "\\" + self.row["entry"].replace("/", "\\"))
        listed.parent.mkdir(parents=True, exist_ok=True)
        listed.write_text(json.dumps({"profiles": [{"id": "p", "servers": [old_srv]}]}), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pm.main(["--toolbox", "--catalog", str(catalog), "--profiles", str(profiles), "--state-root", str(self.state)]), 0)
        got = json.loads(listed.read_text(encoding="utf-8"))["profiles"][0]["servers"][0]
        self.assertEqual(got, old_srv, "existing runnable command path stays until the new commit is built")


class ShippedPins(unittest.TestCase):
    def test_every_profile_starts_the_file_this_tool_builds(self):
        rows = pm.components()
        self.assertIn("godot-mcp", rows)
        self.assertIn("freefall", rows)
        profiles = json.loads((ROOT / "BUNDLED-TOOLS" / "PROFILES.json").read_text(encoding="utf-8"))["profiles"]
        servers = {s["catalog_component"]: s for p in profiles for s in p["servers"] if s.get("catalog_component") in rows}
        self.assertEqual(set(servers), set(rows))
        for name, server in servers.items():
            path = "%LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle\\" + pm.relative_entry(rows[name]).replace("/", "\\")
            if rows[name].get("builder") == "uv-venv":
                self.assertEqual(server["command"], path)
                self.assertEqual(server["args"], ["-I", "-B", "-m", "freefall.cli", "mcp"])
                self.assertEqual(server["requires"]["any_path"], [path])
                self.assertEqual(server["requires"]["command"], "uv")
                self.assertEqual(server["auto_install"]["requires_command"], "uv")
            else:
                self.assertEqual((server["command"], server["args"]), ("node", [path]))
                self.assertEqual(server["requires"]["any_path"], [path])
                self.assertEqual(server["requires"]["env"], rows[name]["build_when_env"])
                self.assertEqual(server["auto_install"]["requires_env"], rows[name]["build_when_env"])


class Packages(unittest.TestCase):
    """An npm server started from a local copy of its pinned release."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.state, self.calls, self.fail = Path(temp.name) / "state folder", [], False
        self.row = {"id": "docs", "install": "mcp-npx", "version": "1.2.3", "npx_args": ["-y", "@team/docs-mcp@1.2.3"],
                    "local_entry": "node_modules/@team/docs-mcp/dist/index.js"}
        for patch in (mock.patch.object(pm, "run", self.run_stub), mock.patch.object(pm, "which", lambda name: name)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_stub(self, command, cwd):
        self.calls.append(command)
        if self.fail:
            raise pm.BuildError("npm failed")
        out = Path(cwd) / self.row["local_entry"]
        out.parent.mkdir(parents=True)
        out.write_text("server", encoding="utf-8")

    def test_the_pinned_release_is_installed_once_without_scripts(self):
        built = pm.build(self.row, self.state)
        self.assertEqual(built, self.state / "mcp-servers" / "docs" / "1.2.3" / self.row["local_entry"])
        self.assertEqual(len(self.calls), 1, "no Git step for a package")
        self.assertEqual(self.calls[0][-1], "@team/docs-mcp@1.2.3")
        self.assertIn("--ignore-scripts", self.calls[0])
        pm.build(self.row, self.state)
        self.assertEqual(len(self.calls), 1)

    def test_a_failed_install_leaves_nothing_and_a_loose_version_is_refused(self):
        self.fail = True
        with self.assertRaises(pm.BuildError):
            pm.build(self.row, self.state)
        self.assertEqual(list((self.state / "mcp-servers" / "docs").iterdir()), [])
        for row in (dict(self.row, version="latest"), dict(self.row, version="1.2.4"), dict(self.row, local_entry="../x.js")):
            with self.assertRaises(pm.BuildError):
                pm.build(row, self.state)

    def test_the_version_before_stays_and_only_old_ones_go(self):
        home = self.state / "mcp-servers" / "docs"
        for name, days in (("1.0.0", 200), ("1.1.0", 100), ("1.2.0", 90)):
            (home / name).mkdir(parents=True)
            when = time.time() - days * pm.DAY
            os.utime(home / name, (when, when))
        pm.build(self.row, self.state)
        self.assertEqual(sorted(path.name for path in home.iterdir()), ["1.2.0", "1.2.3"])

    def test_the_shipped_row_matches_the_launch_the_installer_recognises(self):
        row = pm.packages()["context7"]
        rows = json.loads(pm.PROFILES.read_text(encoding="utf-8-sig"))["shipped_launches"]["servers"]
        known = next(entry["launches"] for entry in rows if "context7" in entry["ids"])
        launch = "node\nC:/Users/x/AppData/Local/Ultimate-AI-Starter-Bundle/" + pm.relative_entry(row)
        self.assertTrue(any(re.fullmatch(pattern, launch) for pattern in known), launch)

if __name__ == "__main__":
    unittest.main()
