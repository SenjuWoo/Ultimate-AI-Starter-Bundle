"""TOOLS/upstream_watch.py, offline and hermetic.

Temp forge roots, a temp cache (UABS_UPSTREAM_CACHE), local bare Git repositories as
the "remote" of a git-clone, and replaced fetch functions for the registry kinds. No
test reaches the network or a real forge, and no background scan is really started.
"""

import importlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "TOOLS" / "upstream_watch.py"
sys.path.insert(0, str(ROOT / "TOOLS"))
sys.path.insert(0, str(ROOT / "TOOLS" / "hooks"))

uw = importlib.import_module("upstream_watch")
GH_API = uw.gh_api      # the tests replace it, so that nothing asks GitHub

GIT_ID = ["-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]


def git(*args, cwd=None):
    done = subprocess.run(["git", *GIT_ID, *args], cwd=cwd, capture_output=True, text=True, timeout=60, check=False)
    if done.returncode:
        raise AssertionError(f"git {' '.join(args)}: {done.stderr}")
    return done.stdout.strip()


def no_network(*_a, **_k):
    raise AssertionError("network access in a test")


def write(path, doc):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(doc), encoding="utf-8")


def manifest(owner, *rows):
    return {"schema": 1, "owner": owner, "upstreams": list(rows)}


def pending_row(i, owner="demo-forge", root=None, **extra):
    row = {"owner": owner, "owner_root": root, "origin": "manifest", "id": f"dep-{i:03d}", "kind": "pypi",
           "source": f"dep-{i:03d}", "tested": f"1.{i}", "local": "", "latest": f"2.{i}", "status": "pending",
           "adopt": "docs/UPSTREAMS.md", "reason": "upstream is newer " + "x" * 120,
           "target": f"upstreams.json:dep-{i:03d}"}
    row.update(extra)
    return row


class WatchCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="uabs-watch-")
        self.base = Path(self.tmp.name)
        self.state_root = self.base / "Ultimate-AI-Starter-Bundle"
        self.state_root.mkdir()
        self.cache = self.state_root / "state" / "upstream-watch.json"
        self.env = mock.patch.dict(os.environ, {"UABS_UPSTREAM_CACHE": str(self.cache)})
        self.env.start()
        # Every network seam fails loudly unless a test replaces it.
        self.patches = [mock.patch.object(uw, name, side_effect=no_network)
                        for name in ("fetch_json", "gh_api", "github_head")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.env.stop()
        self.tmp.cleanup()

    def forge(self, name, doc=None):
        root = self.base / "tools" / name
        root.mkdir(parents=True)
        if doc is not None:
            write(root / "upstreams.json", doc)
        return root

    def scan(self, *roots, **kw):
        kw.setdefault("catalog", False)
        return uw.scan([str(r) for r in roots], discover=False, **kw)

    def rows(self, doc):
        return {r["id"]: r for r in doc["rows"]}


class SchemaTests(WatchCase):
    def test_validation_names_each_problem(self):
        good = manifest("demo", {"id": "a", "kind": "pypi", "source": "requests", "tested": "2.0"},
                        {"id": "b", "kind": "git-clone", "source": "https://github.com/o/r", "path": "r"},
                        {"id": "c", "kind": "manual", "note": "no feed"},
                        {"id": "d", "kind": "npm", "source": "@scope/pkg", "tested": "1.0", "range": True})
        self.assertEqual(uw.validate(good), [])
        cases = [
            ({"owner": "x", "upstreams": []}, "schema must be 1"),
            (manifest("x", {"id": "a", "kind": "svn", "source": "s"}), "kind 'svn'"),
            (manifest("x", {"id": "a", "kind": "pypi", "source": "requests"}), "tested is required"),
            (manifest("x", {"id": "a", "kind": "github-release", "source": "https://github.com/o/r", "tested": "1"}),
             "owner/repo"),
            (manifest("x", {"id": "a", "kind": "git-clone", "source": "https://u:tok@github.com/o/r", "path": "r"}),
             "credentials"),
            (manifest("x", {"id": "a", "kind": "git-clone", "source": "https://github.com/o/r"}), "path or path_env"),
            (manifest("x", {"id": "a", "kind": "manual"}, {"id": "a", "kind": "manual"}), "declared twice"),
            (manifest("x", {"id": "a", "kind": "manual", "teste": "1"}), "unknown field"),
            (manifest("x", {"id": "a", "kind": "github-commit", "source": "o/r", "tested": "main"}), "commit sha"),
            (manifest("x", {"id": "a", "kind": "pypi", "source": "p", "tested": "1", "range": "yes"}), "range must be"),
            (manifest("", {"id": "a", "kind": "manual"}), "owner must be"),
            (manifest("x", {"id": "a", "kind": "unity", "source": "hub", "tested": "1"}), "source must be editor, cli or"),
            (manifest("x", {"id": "a", "kind": "nuget", "source": "a/b", "tested": "1"}), "not a package name"),
            (manifest("x", {"id": "a", "kind": "pypi", "source": "p", "tested": "1", "newest": True}),
             "newest applies to github-release only"),
            (manifest("x", {"id": "a", "kind": "github-release", "source": "o/r", "tested": "1", "newest": "yes"}),
             "newest must be"),
        ]
        for doc, needle in cases:
            problems = uw.validate(doc)
            self.assertTrue(any(needle in p for p in problems), (needle, problems))

    def test_validate_cli_fails_cleanly(self):
        empty = self.forge("Empty-Forge")
        out = subprocess.run([sys.executable, str(TOOL), "validate", str(empty)], capture_output=True, text=True,
                             timeout=60, check=False)
        self.assertEqual(out.returncode, 1)
        self.assertIn("no upstreams.json", out.stdout)
        bad = self.forge("Bad-Forge", manifest("bad", {"id": "a", "kind": "rss"}))
        out = subprocess.run([sys.executable, str(TOOL), "validate", str(bad), "--json"], capture_output=True,
                             text=True, timeout=60, check=False)
        self.assertEqual(out.returncode, 1)
        self.assertFalse(json.loads(out.stdout)["valid"])
        good = self.forge("Good-Forge", manifest("good", {"id": "a", "kind": "manual"}))
        out = subprocess.run([sys.executable, str(TOOL), "validate", str(good)], capture_output=True, text=True,
                             timeout=60, check=False)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "valid: 1 upstream(s)"))


class GitCloneTests(WatchCase):
    def setUp(self):
        super().setUp()
        self.remote = self.base / "remote.git"
        git("init", "-q", "--bare", "-b", "main", str(self.remote))
        self.work = self.base / "work"
        git("init", "-q", "-b", "main", str(self.work))
        (self.work / "a.txt").write_text("one", encoding="utf-8")
        git("add", "-A", cwd=self.work)
        git("commit", "-qm", "one", cwd=self.work)
        git("tag", "v1.0.0", cwd=self.work)
        git("remote", "add", "origin", str(self.remote), cwd=self.work)
        git("push", "-q", "origin", "main", "--tags", cwd=self.work)

    def advance(self, tag):
        (self.work / "a.txt").write_text(tag, encoding="utf-8")
        git("commit", "-qam", tag, cwd=self.work)
        git("tag", tag, cwd=self.work)
        git("push", "-q", "origin", "main", "--tags", cwd=self.work)

    def test_current_behind_absent_and_not_own_checkout(self):
        root = self.forge("Demo-Forge", manifest(
            "demo-forge",
            {"id": "current", "kind": "git-clone", "source": str(self.remote), "path": "current"},
            {"id": "behind", "kind": "git-clone", "source": str(self.remote), "path": "behind", "adopt": "docs/UP.md"},
            {"id": "gone", "kind": "git-clone", "source": str(self.remote), "path": "not-here"},
            {"id": "vendored", "kind": "git-clone", "source": str(self.remote), "path": "vendor/copy"},
            {"id": "by-env", "kind": "git-clone", "source": str(self.remote), "path": "missing",
             "path_env": "UABS_TEST_CLONE"}))
        git("init", "-q", str(root))  # the forge is a checkout; vendor/copy is a plain folder inside it
        (root / "vendor" / "copy").mkdir(parents=True)
        git("clone", "-q", str(self.remote), str(root / "behind"))
        self.advance("v2.0.0")
        git("clone", "-q", str(self.remote), str(root / "current"))
        before = git("rev-parse", "HEAD", cwd=root / "behind")
        with mock.patch.dict(os.environ, {"UABS_TEST_CLONE": str(root / "current")}):
            rows = self.rows(self.scan(root))
        self.assertEqual(rows["current"]["status"], "current")
        self.assertEqual(rows["by-env"]["status"], "current", "path_env wins over path when it is set")
        self.assertEqual(rows["behind"]["status"], "pending")
        self.assertEqual((rows["behind"]["tested"], rows["behind"]["latest"]), ("v1.0.0", "v2.0.0"))
        self.assertEqual(rows["gone"]["status"], "absent")
        self.assertEqual(rows["vendored"]["status"], "unknown")
        self.assertIn("not a Git checkout of its own", rows["vendored"]["reason"])
        self.assertEqual(git("rev-parse", "HEAD", cwd=root / "behind"), before, "the clone is never changed")

    def test_self_release_compares_newest_local_tag(self):
        root = self.forge("Demo-Forge")
        git("clone", "-q", str(self.remote), str(root / "x"))
        root = root / "x"
        write(root / "uabs-companion.json", {"schema": 1, "id": "demo-forge", "entry": {
            "repo": "https://github.com/octo/Demo-Forge", "update": {"entrypoint": "Update.ps1"}}})
        with mock.patch.object(uw, "gh_api", return_value={"tag_name": "v1.2.0"}) as gh:
            rows = [r for r in self.scan(root)["rows"] if r["kind"] == "self"]
        gh.assert_called_once()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["status"], rows[0]["tested"], rows[0]["latest"], rows[0]["adopt"]),
                         ("pending", "v1.0.0", "v1.2.0", "Update.ps1"))

    def test_self_release_whose_tag_was_not_fetched_is_current(self):
        root = self.base / "own"
        git("clone", "-q", str(self.remote), str(root))
        write(root / "uabs-companion.json", {"schema": 1, "id": "demo-forge", "entry": {"repo": "https://github.com/octo/Demo-Forge"}})
        self.advance("v1.2.0")
        real = uw.run

        def run(cmd, timeout):
            return real([str(self.remote) if part == "https://github.com/octo/Demo-Forge.git" else part for part in cmd], timeout)

        def status():
            with mock.patch.object(uw, "gh_api", return_value={"tag_name": "v1.2.0"}), mock.patch.object(uw, "run", run):
                row = uw.check_self("demo-forge", str(root), 30, False)
            return row["status"], row["tested"]
        self.assertEqual(status(), ("pending", "v1.0.0"), "the release is not in this checkout yet")
        git("fetch", "-q", "--no-tags", "origin", "main", cwd=root)
        git("merge", "-q", "--ff-only", "FETCH_HEAD", cwd=root)
        self.assertEqual(status(), ("current", "v1.2.0"), "the commit is here, only the tag is not")
        git("tag", "-fam", "release", "v1.2.0", cwd=self.work)
        git("push", "-qf", "origin", "v1.2.0", cwd=self.work)
        self.assertEqual(status(), ("current", "v1.2.0"), "an annotated tag")


class RegistryTests(WatchCase):
    def check(self, up, **patches):
        stack = [mock.patch.object(uw, k, **v) for k, v in patches.items()]
        for p in stack:
            p.start()
        try:
            return uw.check_upstream(up, "demo", str(self.base), 5, False)
        finally:
            for p in stack:
                p.stop()

    def test_version_order(self):
        self.assertEqual(uw.compare("1.9", "v1.10"), -1)
        self.assertEqual(uw.compare("v1.10", "1.10.0"), 0)
        self.assertEqual(uw.compare("2.0.0", "2.0.0-rc1"), 1)
        self.assertIsNone(uw.compare("1.0", "CodeWalker"))
        self.assertEqual(uw.newest_tag(["v1.9", "v1.10", "v2.0.0-rc1", "notes"]), "v1.10")

    def test_github_release_pypi_npm(self):
        rel = {"id": "r", "kind": "github-release", "source": "octo/tool", "tested": "1.9"}
        self.assertEqual(self.check(rel, gh_api={"return_value": {"tag_name": "v1.10"}})["status"], "pending")
        self.assertEqual(self.check(dict(rel, tested="v1.10"), gh_api={"return_value": {"tag_name": "1.10"}})["status"],
                         "current")
        missing = self.check(rel, gh_api={"side_effect": uw.GhMissing("no gh")},
                             fetch_json={"return_value": {"tag_name": "v1.9"}})
        self.assertEqual(missing["status"], "current", "without gh the HTTPS API answers")
        signed_out = (4, "", "To get started with GitHub CLI, please run:  gh auth login")
        with mock.patch.object(uw, "gh_api", GH_API), mock.patch.object(uw, "run", return_value=signed_out), \
                mock.patch("shutil.which", return_value="gh"), \
                mock.patch.object(uw, "fetch_json", return_value={"tag_name": "v1.9"}) as public:
            self.assertEqual(uw.latest_release("octo/tool", 5), "v1.9", "a gh that nobody signed in is no gh")
            public.assert_called_once()
        gone = self.check(rel, gh_api={"side_effect": RuntimeError("gh api x: gh: Not Found (HTTP 404)")})
        self.assertIn("not visible to this GitHub account", gone["reason"])
        pypi = {"id": "p", "kind": "pypi", "source": "demo", "tested": "2.0"}
        self.assertEqual(self.check(pypi, fetch_json={"return_value": {"info": {"version": "2.0.0"}}})["status"],
                         "current")
        npm = {"id": "n", "kind": "npm", "source": "@octo/cli", "tested": "1.9.3"}
        row = self.check(npm, fetch_json={"return_value": {"version": "1.10.0"}})
        self.assertEqual((row["status"], row["latest"]), ("pending", "1.10.0"))
        self.assertEqual(self.check(dict(npm, tested="3.0.0"), fetch_json={"return_value": {"version": "2.9.9"}})["status"],
                         "current", "a tested version ahead of upstream is not an update")

    def test_newest_reads_past_the_latest_badge(self):
        def releases(*rows):
            return {"return_value": [{"tag_name": tag, "published_at": at, "prerelease": pre, "draft": tag == "v99"}
                                     for tag, at, pre in rows]}

        up = {"id": "r", "kind": "github-release", "source": "octo/tool", "newest": True}
        # A fix for an older line came last and carries the badge.
        lines = releases(("v9.6.2", "2026-08-01", False), ("v99", "2026-08-01", False), ("v9.7.1", "2026-07-10", False))
        self.assertEqual(self.check(dict(up, tested="v9.7.1"), gh_api=lines)["status"], "current")
        row = self.check(dict(up, tested="v9.6.2"), gh_api=lines)
        self.assertEqual((row["status"], row["latest"]), ("pending", "v9.7.1"))
        # Tags that carry no order of their own: the later one of the same number is the newer one.
        for older, newer in (("nov-2026", "dec-2026"), ("2.1.0-pre-release.21", "2.1.0-pre-release.22")):
            both = releases((newer, "2026-12-01", True), (older, "2026-11-01", True), ("rolling", "2026-12-02", True))
            row = self.check(dict(up, tested=older), gh_api=both)
            self.assertEqual((row["status"], row["latest"]), ("pending", newer))
            self.assertEqual(self.check(dict(up, tested=newer), gh_api=both)["status"], "current")
        self.assertEqual(self.check(dict(up, tested="1.0"), gh_api=releases())["status"], "unknown")
        self.assertEqual(uw.validate(manifest("x", dict(up, tested="1.0"))), [])

    def test_unity_editor_command_line_tool_and_packages(self):
        self.assertEqual(uw.compare("6000.7.0f1", "6000.7.1f1"), -1)
        self.assertEqual(uw.compare("6000.7.0f2", "6000.7.0f1"), 1)
        editor = {"id": "unity", "kind": "unity", "source": "editor", "tested": "6000.7.0f1"}
        answer = {"results": [{"version": v} for v in ("6000.3.31f1", "6000.7.1f1", "7000.0.0b2", "7000.0.0a23", "6000.7.0f1")]}
        row = self.check(editor, fetch_json={"return_value": answer})
        self.assertEqual((row["status"], row["latest"]), ("pending", "6000.7.1f1"), "a beta or an older line is no update")
        self.assertEqual(self.check(dict(editor, tested="6000.7.1f1"), fetch_json={"return_value": answer})["status"], "current")
        self.assertEqual(self.check(editor, fetch_json={"return_value": {"results": []}})["status"], "unknown")
        tool = {"id": "cli", "kind": "unity", "source": "cli", "tested": "1.4.0"}
        self.assertEqual(self.check(tool, fetch_json={"return_value": {"version": "1.5.0"}})["status"], "pending")
        package = {"id": "pipe", "kind": "unity", "source": "com.unity.pipeline", "tested": "1.2.0"}
        self.assertEqual(self.check(package, fetch_json={"return_value": {"dist-tags": {"latest": "1.2.0"}}})["status"], "current")
        self.assertEqual(uw.validate(manifest("x", editor, tool, package)), [])

    def test_nuget_takes_the_newest_release_not_a_preview(self):
        up = {"id": "n", "kind": "nuget", "source": "Assets.Net", "tested": "3.0.6"}
        with mock.patch.object(uw, "fetch_json", return_value={"versions": ["3.0.6", "3.0.10", "4.0.0-preview1"]}) as fetch:
            row = uw.check_upstream(up, "demo", str(self.base), 5, False)
        self.assertEqual((row["status"], row["latest"]), ("pending", "3.0.10"))
        self.assertIn("/assets.net/", fetch.call_args[0][0], "the address is lower case")
        self.assertEqual(uw.validate(manifest("x", up)), [])

    def test_range_pins(self):
        floor = {"id": "pillow", "kind": "pypi", "source": "pillow", "tested": "10.3", "range": True}
        row = self.check(floor, fetch_json={"return_value": {"info": {"version": "13.0.0"}}})
        self.assertEqual(row["status"], "current")
        self.assertIn("in range", row["reason"])
        noted = {"id": "jsonschema", "kind": "pypi", "source": "jsonschema", "tested": "4",
                 "note": "Range pin (>=4) from pyproject.toml"}
        self.assertEqual(self.check(noted, fetch_json={"return_value": {"info": {"version": "4.26.0"}}})["status"],
                         "current")
        self.assertEqual(self.check(floor, fetch_json={"return_value": {"info": {"version": "9.5"}}})["status"],
                         "pending", "upstream below the floor")
        gone = self.check(floor, fetch_json={"side_effect": uw.PackageGone("no package")})
        self.assertEqual(gone["status"], "pending", "a range pin whose package is gone")
        yanked = self.check(floor, fetch_json={"return_value": {"info": {"version": "13.0.0", "yanked": True}}})
        self.assertEqual(yanked["status"], "pending")
        exact = dict(floor, range=False)
        self.assertEqual(self.check(exact, fetch_json={"side_effect": uw.PackageGone("no package")})["status"],
                         "unknown")

    def test_a_declared_hold_lapses_when_upstream_moves_again(self):
        held = {"id": "torch", "kind": "pypi", "source": "torch", "tested": "2.9.1",
                "hold": "needs a rebuilt GPU environment", "hold_at": "2.16.0"}
        def latest(v):
            return {"fetch_json": {"return_value": {"info": {"version": v}}}}

        row = self.check(held, **latest("2.16.0"))
        self.assertEqual((row["status"], row["reason"]), ("held", "needs a rebuilt GPU environment"))
        moved = self.check(held, **latest("2.17.0"))
        self.assertEqual(moved["status"], "pending")
        self.assertIn("recheck the hold", moved["reason"])
        open_ended = {k: v for k, v in held.items() if k != "hold_at"}
        self.assertEqual(self.check(open_ended, **latest("2.17.0"))["status"], "held")
        self.assertEqual(self.check(held, **latest("2.9.1"))["status"], "current", "a hold never hides a current pin")
        self.assertEqual(uw.validate({"schema": 1, "owner": "f", "upstreams": [held]}), [])

    def test_a_failing_fetch_is_unknown_never_current(self):
        for patch in ({"fetch_json": {"side_effect": OSError("offline")}},
                      {"fetch_json": {"side_effect": TimeoutError("slow")}},
                      {"fetch_json": {"return_value": {"unexpected": 1}}}):
            row = self.check({"id": "p", "kind": "pypi", "source": "demo", "tested": "1.0"}, **patch)
            self.assertEqual(row["status"], "unknown", patch)
            self.assertTrue(row["reason"])
        row = self.check({"id": "g", "kind": "github-release", "source": "octo/x", "tested": "1.0"},
                         gh_api={"side_effect": RuntimeError("HTTP 404")})
        self.assertEqual(row["status"], "unknown")
        row = self.check({"id": "c", "kind": "github-commit", "source": "octo/x", "tested": "abcdef1"},
                         github_head={"side_effect": RuntimeError("ls-remote failed")})
        self.assertEqual(row["status"], "unknown")
        row = self.check({"id": "c", "kind": "github-commit", "source": "octo/x", "tested": "abcdef1"},
                         github_head={"return_value": "abcdef1234567890"})
        self.assertEqual(row["status"], "current")


class CatalogTests(WatchCase):
    def test_audit_classes_map_to_watch_statuses(self):
        cases = [({"status": "current"}, "current"),
                 ({"status": "stale"}, "pending"),
                 ({"status": "held", "hold": "vendored patches"}, "held"),
                 ({"status": "stale", "declined": "major jump"}, "held"),
                 ({"status": "stale", "owner": "reverse-this"}, "held"),
                 ({"status": "error", "error": "HTTP 503"}, "unknown"),
                 ({"status": "skipped", "error": "no deterministic version source"}, "manual")]
        for extra, expected in cases:
            result = dict({"id": "tool", "pinned": "1.0.0", "latest": "1.1.0", "source": "npm:tool"}, **extra)
            row = uw.catalog_row(result, str(self.base))
            self.assertEqual(row["status"], expected, extra)
            if expected == "held":
                self.assertTrue(row["reason"])

    def test_held_rows_never_drop_a_lesson(self):
        (self.base / "lesson-inbox").mkdir()
        rows = [uw.catalog_row({"id": "firecrawl-mcp", "pinned": "3.40.0", "latest": "3.45.0", "source": "npm:f",
                                "status": "held", "hold": "schema grew"}, str(self.base)),
                uw.catalog_row({"id": "unity", "pinned": "1", "latest": "2", "status": "stale",
                                "declined": "major jump"}, str(self.base))]
        uw.write_cache({"scanned_at": time.time(), "rows": rows, "lessons_dropped": {}})
        runner = mock.Mock(return_value=(0, "recorded: x", ""))
        self.assertEqual(uw.drop_lessons(runner=runner), [])
        runner.assert_not_called()


class ScanTests(WatchCase):
    def test_undeclared_forge_is_listed_not_current(self):
        bare = self.forge("Quiet-Forge")
        write(bare / "uabs-companion.json", {"schema": 1, "id": "quiet-forge", "entry": {}})
        declared = self.forge("Loud-Forge", manifest("loud-forge", {"id": "m", "kind": "manual", "note": "by hand"}))
        doc = self.scan(bare, declared)
        self.assertEqual(doc["undeclared"], ["quiet-forge"])
        self.assertFalse([r for r in doc["rows"] if r["owner"] == "quiet-forge"])
        self.assertEqual(self.rows(doc)["m"]["status"], "manual")
        self.assertIn("UNDECLARED", uw.report_text(doc))

    def test_offline_keeps_the_last_answer(self):
        root = self.forge("Demo-Forge", manifest("demo", {"id": "p", "kind": "pypi", "source": "x", "tested": "1.0"}))
        with mock.patch.object(uw, "fetch_json", return_value={"info": {"version": "1.1"}}):
            self.assertEqual(self.rows(self.scan(root))["p"]["status"], "pending")
        row = self.rows(self.scan(root, offline=True))["p"]
        self.assertEqual((row["status"], row["latest"]), ("pending", "1.1"))
        self.assertIn("offline", row["reason"])


class HintTests(WatchCase):
    def cache_with(self, rows, age_hours=0.0):
        uw.write_cache({"scanned_at": time.time() - age_hours * 3600, "scanned": "x", "rows": rows,
                        "undeclared": [], "lessons_dropped": {}})

    def test_quiet_when_clean_one_bounded_line_when_pending(self):
        self.cache_with([dict(pending_row(1), status="current")])
        spawn = mock.Mock()
        self.assertEqual(uw.hint_line(spawn=spawn), "")
        spawn.assert_not_called()
        self.cache_with([pending_row(i, owner="a-very-long-owner-name-forge" * 2) for i in range(40)])
        line = uw.hint_line(spawn=spawn)
        self.assertEqual(line.count("\n"), 0)
        self.assertLess(len(line), 300)
        self.assertIn("40 update(s) pending", line)
        self.assertTrue(line.endswith("Run `uabs upstream report`."), line)

    def test_hint_never_touches_the_network_and_is_fast(self):
        self.cache_with([pending_row(i) for i in range(200)])
        with mock.patch.object(socket, "socket", side_effect=no_network), \
                mock.patch.object(uw, "run", side_effect=no_network), \
                mock.patch("subprocess.run", side_effect=no_network), \
                mock.patch("subprocess.Popen", side_effect=no_network):
            started = time.perf_counter()
            line = uw.hint_line(spawn=mock.Mock())
            took = time.perf_counter() - started
        self.assertIn("200 update(s) pending", line)
        self.assertLess(took, 0.3)

    def test_background_scan_only_when_stale(self):
        spawn = mock.Mock()
        self.cache_with([pending_row(1)], age_hours=1)
        uw.hint_line(spawn=spawn)
        spawn.assert_not_called()
        self.cache_with([pending_row(1)], age_hours=30)
        self.assertTrue(uw.hint_line(spawn=spawn))
        spawn.assert_called_once()
        argv = spawn.call_args[0][0]
        self.assertEqual(argv[-2:], ["scan", "--drop-lessons"])
        uw.hint_line(spawn=spawn)
        self.assertEqual(spawn.call_count, 1, "a second stale hint inside the throttle starts nothing")
        os.remove(str(self.cache) + ".scan-started")
        os.remove(self.cache)
        self.assertEqual(uw.hint_line(spawn=spawn), "", "no cache yet: nothing to say")
        self.assertEqual(spawn.call_count, 2, "no cache: one background scan")

    def test_no_spawn_without_the_bundle_state_root(self):
        spawn = mock.Mock()
        with mock.patch.dict(os.environ, {"UABS_UPSTREAM_CACHE": str(self.base / "nowhere" / "state" / "w.json")}):
            self.assertEqual(uw.hint_line(spawn=spawn), "")
        spawn.assert_not_called()


class LessonTests(WatchCase):
    def test_one_lesson_per_owner_id_and_version_across_runs(self):
        root = self.forge("Demo-Forge", manifest(
            "demo-forge", {"id": "tool", "kind": "github-release", "source": "octo/tool", "tested": "1.0",
                           "adopt": "docs/UPSTREAMS.md"},
            {"id": "floor", "kind": "pypi", "source": "f", "tested": "1.0", "range": True}))
        (root / "lesson-inbox").mkdir()
        with mock.patch.object(uw, "gh_api", return_value={"tag_name": "v1.1"}), \
                mock.patch.object(uw, "fetch_json", return_value={"info": {"version": "5.0"}}):
            self.scan(root)
            first = uw.drop_lessons()
            self.scan(root)
            second = uw.drop_lessons()
        files = [p for p in (root / "lesson-inbox").glob("*.md") if p.name != "README.md"]
        self.assertEqual(len(files), 1, [p.name for p in files])
        self.assertEqual([r["result"] for r in first], ["dropped"])
        self.assertEqual(second, [])
        text = files[0].read_text(encoding="utf-8")
        for part in ("- Kind: outdated", "- Target: upstreams.json:tool", "- Confidence: high",
                     "docs/UPSTREAMS.md", "1.0 -> v1.1"):
            self.assertIn(part, text)
        self.assertIn("demo-forge|tool|v1.1", uw.read_cache()["lessons_dropped"])
        # A newer upstream version is a new lesson.
        with mock.patch.object(uw, "gh_api", return_value={"tag_name": "v1.2"}), \
                mock.patch.object(uw, "fetch_json", return_value={"info": {"version": "5.0"}}):
            self.scan(root)
            self.assertEqual([r["result"] for r in uw.drop_lessons()], ["dropped"])

    def test_drop_passes_the_owner_root_as_a_path(self):
        (self.base / "lesson-inbox").mkdir()
        uw.write_cache({"scanned_at": time.time(), "rows": [pending_row(1, root=str(self.base))],
                        "lessons_dropped": {}})
        runner = mock.Mock(return_value=(0, "recorded: x", ""))
        uw.drop_lessons(runner=runner)
        argv = runner.call_args[0][0]
        self.assertEqual(argv[2:4], ["drop", str(self.base)])


class OutputTests(WatchCase):
    def test_report_is_bounded_with_200_rows(self):
        rows = [pending_row(i, root=str(self.base)) for i in range(200)]
        doc = {"scanned_at": time.time(), "scanned": "now", "rows": rows, "undeclared": ["a", "b"],
               "catalog": "checked", "lessons_dropped": {}}
        text = uw.report_text(doc)
        self.assertLess(len(text.encode("utf-8")) + 2 * (text.count("\n") + 1), 8192)
        self.assertIn("report --full", text)
        self.assertIn("UNDECLARED", text)
        js = json.dumps(uw.report_doc(doc))
        self.assertLess(len(js.encode("utf-8")), 8192)
        self.assertGreater(uw.report_doc(doc)["omitted_rows"], 0)
        self.assertEqual(len(uw.report_doc(doc, full=True)["rows"]), 200)

    def test_no_user_profile_path_in_any_output(self):
        remote = self.base / "remote.git"
        git("init", "-q", "--bare", "-b", "main", str(remote))
        root = self.forge("Demo-Forge", manifest(
            "demo-forge", {"id": "clone", "kind": "git-clone", "source": str(remote), "path": "nope"},
            {"id": "m", "kind": "manual", "note": "see " + str(self.base)}))
        home = os.path.expanduser("~")
        env = dict(os.environ, UABS_UPSTREAM_CACHE=str(self.cache))
        outputs = []
        for args in (["scan", "--no-discover", "--no-catalog", "--root", str(root)],
                     ["scan", "--no-discover", "--no-catalog", "--root", str(root), "--json"],
                     ["report", "--full"], ["report", "--json"], ["hint", "--json"], ["drop-lessons"]):
            out = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, timeout=120,
                                 env=env, check=False)
            self.assertEqual(out.returncode, 0, out.stderr)
            outputs.append(out.stdout + out.stderr)
        self.assertTrue(json.loads(outputs[1])["rows"])
        for text in outputs:
            for variant in (home, home.replace("\\", "/"), home.replace("\\", "\\\\")):
                self.assertNotIn(variant.lower(), text.lower())
        self.assertEqual(uw.redact("https://user:ghp_" + "a" * 30 + "@github.com/o/r"), "https://github.com/o/r")


class WiringTests(WatchCase):
    def test_hook_says_it_once_per_session_and_swallows_failures(self):
        import task_router_hook as hook
        uw.write_cache({"scanned_at": time.time(), "scanned": "x", "rows": [pending_row(1, root=str(self.base))],
                        "lessons_dropped": {}})
        payload = json.dumps({"prompt": "fix the failing build script", "session_id": "s-1", "cwd": str(self.base)})
        elsewhere = json.dumps({"prompt": "fix the failing build script", "session_id": "s-3",
                                "cwd": str(self.base.parent)})
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.base)}):
            first = json.loads(hook.emit(payload, "claude"))["hookSpecificOutput"]["additionalContext"]
            again = hook.emit(payload, "claude")
            with mock.patch.object(uw, "hint_line", side_effect=RuntimeError("broken")):
                broken = hook.emit(json.dumps({"prompt": "fix the failing build script", "session_id": "s-2",
                                               "cwd": str(self.base)}), "claude")
        self.assertIn("Upstream watch: 1 update(s) pending", first)
        self.assertIn("documented procedure", first)
        self.assertNotIn("Upstream watch", again)
        # Only the owner's own project hears about its pending updates.
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.base)}):
            outside = hook.emit(elsewhere, "claude")
        self.assertNotIn("Upstream watch", outside)
        self.assertNotIn("Upstream watch", broken)

    def test_installer_copies_the_tool_and_starts_one_background_scan(self):
        installer = (ROOT / "INSTALL-AIO.ps1").read_text(encoding="utf-8-sig")
        copy_line = next(line for line in installer.splitlines() if "foreach ($taskTool in" in line)
        for name in ("upstream_watch.py", "companion_registry.py", "field_report.py", "lesson.py", "lesson_inbox.py"):
            self.assertIn(f"'{name}'", copy_line)
        self.assertIn("'scan' '--background'", installer)
        doctor = (ROOT / "TOOLS" / "Test-Installed-State.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("upstream-watch.json", doctor)



class BundleManifestTests(WatchCase):
    def test_the_bundle_watches_its_own_list_like_a_forge(self):
        pack = self.forge("Pack", manifest("bundle", {"id": "godot", "kind": "manual", "note": "n"}))
        registry = mock.Mock(**{"roots.return_value": [], "load.return_value": {}, "status.return_value": {}})
        with mock.patch.object(uw, "find_bundle_root", return_value=str(pack)), \
                mock.patch.dict(sys.modules, {"companion_registry": registry}):
            full = uw.scan(catalog=False)
            self.assertEqual([(r["owner"], r["id"]) for r in full["rows"]], [("bundle", "godot")])
            self.assertEqual(full["undeclared"], [])
            # A scan of one forge that also reads the catalog keeps the bundle's own list.
            one = self.forge("one", manifest("one", {"id": "game", "kind": "manual"}))
            tool = uw._row("bundle", str(pack), "catalog", id="tool", kind="catalog", status="current")
            with mock.patch.object(uw, "catalog_tasks", return_value=([lambda: [tool]], "checked")):
                again = uw.scan([str(one)], discover=False)
        self.assertEqual({(r["owner"], r["id"]) for r in again["rows"]},
                         {("bundle", "godot"), ("bundle", "tool"), ("one", "game")})

    def test_the_shipped_list_is_valid_and_leaves_catalog_pins_to_the_catalog(self):
        doc, problems = uw.load_manifest(str(ROOT))
        self.assertEqual(problems, [])
        self.assertEqual(doc["owner"], "bundle")
        catalog = json.loads((ROOT / "BUNDLED-TOOLS" / "CATALOG.json").read_text(encoding="utf-8"))["components"]
        pinned = {"{owner}/{repo}".format(**c["github"]).lower() for c in catalog if c.get("github")}
        auditor = importlib.import_module("audit_catalog_versions")
        pinned |= {src[1].lower() for c in catalog if c.get("version") for _, _, src in auditor.version_targets(c) if src}
        for row in doc["upstreams"]:
            self.assertNotIn(row["source"].lower(), pinned, "one owner per item: " + row["id"])
            self.assertRegex(row["note"], r"^(Run here|Not run)", row["id"] + ": the note says what `tested` stands for")
            self.assertTrue((ROOT / row["adopt"]).is_file(), row["id"] + ": " + row["adopt"])


class TimeLimitTests(unittest.TestCase):
    def test_a_time_limit_ends_the_whole_process_tree(self):
        # As git and its network helper: the child keeps the pipes open after its parent is ended.
        child = "import time; time.sleep(40)"
        parent = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"
        started = time.monotonic()
        code, _, err = uw.run([sys.executable, "-c", parent], 3)
        self.assertEqual((code, err), (124, "timed out after 3s"))
        self.assertLess(time.monotonic() - started, 20)


class RobustnessTests(WatchCase):
    def manifest(self, owner, *ups):
        return {"schema": 1, "owner": owner, "upstreams": list(ups)}

    def test_a_partial_scan_keeps_the_rest_of_the_last_answer(self):
        manual = {"id": "game", "kind": "manual", "source": "the game", "tested": "1.0"}
        one = self.forge("one", self.manifest("one", manual))
        two = self.forge("two", self.manifest("two", dict(manual, id="engine")))
        full = self.scan(one, two)
        full["rows"].append(uw._row("bundle", None, "catalog", id="tool", kind="catalog", status="pending"))
        uw.write_cache(full)
        again = self.scan(two)
        ids = {(r["owner"], r["id"]) for r in again["rows"]}
        self.assertEqual(ids, {("one", "game"), ("two", "engine"), ("bundle", "tool")})
        self.assertEqual(again["scanned_at"], full["scanned_at"], "a partial scan does not reset the full scan's age")
        self.assertTrue(again["partial_at"])

    def test_a_damaged_cache_never_breaks_report_or_hint(self):
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        for body in ('{"rows":[1,2,"a"]}', '{"rows":[],"scanned_at":"abc","invalid":[3],"undeclared":7}', "not json", ""):
            self.cache.write_text(body, encoding="utf-8")
            doc = uw.read_cache()
            if doc is not None:
                uw.report_text(doc)
                uw.report_doc(doc)
            uw.hint(spawn=lambda argv: None)

    def test_a_credential_is_never_echoed_or_cached(self):
        bad = {"id": "x", "kind": "pypi", "source": "user:SECRETPASS@host", "tested": "1"}
        problems = uw.validate(self.manifest("f", bad))
        self.assertTrue(problems)
        self.assertNotIn("SECRETPASS", " ".join(problems))
        url = {"id": "y", "kind": "git-clone", "source": "https://user:SECRETPASS@example.test/o/r", "path": "r"}
        root = self.forge("leaky", self.manifest("leaky", bad, url))
        self.scan(root)
        self.assertNotIn("SECRETPASS", self.cache.read_text(encoding="utf-8"))

    def test_many_invalid_manifests_and_warnings_stay_in_the_report_budget(self):
        doc = {"rows": [], "scanned_at": 0.0, "scanned": "x", "undeclared": [], "lessons_dropped": {},
               "invalid": [{"owner": f"forge-{i}", "problems": ["p" * 400] * 20} for i in range(10)],
               "warnings": ["w" * 900] * 20}
        self.assertLessEqual(len(uw.report_text(doc).encode("utf-8")), 8192)
        self.assertLessEqual(len(json.dumps(uw.report_doc(doc))), 8192)


if __name__ == "__main__":
    unittest.main(verbosity=1)
