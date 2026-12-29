#!/usr/bin/env python3
"""PROJECT-MAP.md stays verifiable: sections, paths, coverage and the helper CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))
import project_map  # noqa: E402


def write_project(root: Path, extra: str = "") -> None:
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("def run():\n    return 'ok'\n", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (root / "README.md").write_text("# Demo\n", encoding="utf-8")
    if extra:
        (root / "extra.txt").write_text(extra, encoding="utf-8")


def valid_map() -> str:
    return "\n".join([
        "# Project Map",
        "",
        "Last verified: 2026-12-28 @ abcdef123456",
        "",
        "## Entry points",
        "",
        "| Path | Entry | Notes |",
        "|---|---|---|",
        "| `src/app.py` | start | starts the demo |",
        "",
        "## File map",
        "",
        "| Path | Role | Notes |",
        "|---|---|---|",
        "| `src/app.py` | app logic | edit here |",
        "| `tests/test_app.py` | tests | run with pytest |",
        "| `README.md` | docs | overview |",
        "",
        "## Wiring",
        "",
        "| From | To | Mechanism | Change together |",
        "|---|---|---|---|",
        "| `src/app.py` | tests | import | both rows |",
        "",
        "## Commands",
        "",
        "- Test: pytest",
        "",
        "## Edit here",
        "",
        "| To change | Edit files | Check |",
        "|---|---|---|",
        "| greeting | `src/app.py` | `tests/test_app.py` |",
        "",
    ])


class ProjectMapCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="uabs-map-")
        self.root = Path(self.tmp.name)
        write_project(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_map_is_exit_2(self):
        code, result = project_map.check(self.root)
        self.assertEqual(code, 2)
        self.assertEqual(result["status"], "missing_map")
        self.assertIn("uabs map init", result["errors"][0])

    def test_init_creates_template_and_refuses_overwrite(self):
        self.assertEqual(project_map.init(self.root), 0)
        target = self.root / "PROJECT-MAP.md"
        self.assertTrue(target.is_file())
        text = target.read_text(encoding="utf-8")
        for section in project_map.REQUIRED_SECTIONS:
            self.assertIn(f"## {section}", text)
        target.write_text(text + "\ncustom\n", encoding="utf-8")
        self.assertEqual(project_map.init(self.root), 1)
        self.assertTrue(target.read_text(encoding="utf-8").endswith("custom\n"))

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=", *args],
                       check=True, capture_output=True, text=True, timeout=60)

    def commit_map(self, text):
        """A repo whose map is stamped with the commit that holds the project files."""
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "files")
        (self.root / "PROJECT-MAP.md").write_text(text, encoding="utf-8")
        self.assertEqual(project_map.stamp(self.root), 0)

    def test_a_fresh_map_is_prefilled_and_fails_until_it_is_filled(self):
        self.assertEqual(project_map.init(self.root), 0)
        text = (self.root / "PROJECT-MAP.md").read_text(encoding="utf-8")
        self.assertIn("| `src/` | unverified | - |", text)
        self.assertIn("| `src/app.py` | unverified | - |", text)
        code, result = project_map.check(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(result["unverified_rows"], 4, text)   # one entry point, three top-level names
        self.assertEqual(result["empty_sections"], ["Commands"])
        self.assertTrue(any("template text" in error for error in result["errors"]))

    def test_a_blank_template_is_not_a_map(self):
        template = (ROOT / "PROJECT-TEMPLATE" / "PROJECT-MAP.md").read_text(encoding="utf-8")
        (self.root / "PROJECT-MAP.md").write_text(template, encoding="utf-8")
        code, result = project_map.check(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(result["empty_sections"], list(project_map.FILLED_SECTIONS))

    def test_wiring_and_command_paths_are_checked(self):
        text = valid_map().replace("| `src/app.py` | tests | import | both rows |",
                                   "| `src/app.py` | `Run-Thing`, `settings.json`, `src/gone.py` | `~/.x/y.json` | `lib/` |")
        text = text.replace("- Test: pytest", "- Test: `python tests/test_app.py`\n- Sub: `cd tests && python test_app.py`\n- Build: `python tools/none.py --out <file.py>`")
        (self.root / "PROJECT-MAP.md").write_text(text, encoding="utf-8")
        _, result = project_map.check(self.root)
        self.assertEqual([(b["section"], b["path"]) for b in result["broken_paths"]],
                         [("wiring", "src/gone.py"), ("wiring", "lib/"), ("commands", "tools/none.py")])

    def test_files_added_after_the_stamp_are_named(self):
        self.commit_map(valid_map())
        (self.root / "src" / "db.py").write_text("x = 1\n", encoding="utf-8")
        (self.root / "tests" / "test_app.py").write_text("pass\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "more")
        code, result = project_map.check(self.root)
        self.assertEqual(code, 0, result["errors"])
        self.assertIn("src/db.py", " ".join(result["warnings"]))
        code, result = project_map.check(self.root, strict=True)
        self.assertEqual(code, 1)
        self.assertEqual(result["drift"]["uncovered"], ["src/db.py"])
        # A row for the folder covers what is added to it.
        path = self.root / "PROJECT-MAP.md"
        path.write_text(path.read_text(encoding="utf-8").replace("| `README.md` |", "| `src/` | code | - |\n| `README.md` |"), encoding="utf-8")
        code, result = project_map.check(self.root, strict=True)
        self.assertEqual(code, 0, result["errors"])
        self.assertTrue(any("confirm the rows" in warning for warning in result["warnings"]))

    def test_an_unknown_stamp_only_warns(self):
        self.commit_map(valid_map())
        path = self.root / "PROJECT-MAP.md"
        path.write_text(valid_map(), encoding="utf-8")   # stamped abcdef123456, not in this repo
        code, result = project_map.check(self.root, strict=True)
        self.assertEqual(code, 0, result["errors"])
        self.assertTrue(any("not in this clone" in warning for warning in result["warnings"]))

    def test_local_only_and_template_folders_need_no_row(self):
        (self.root / "_PROJECT-TEMPLATE").mkdir()
        (self.root / "private-notes").mkdir()
        (self.root / "private-notes" / "a.txt").write_text("x", encoding="utf-8")
        (self.root / ".gitignore").write_text("private-notes/\n", encoding="utf-8")
        self.commit_map(valid_map())
        self.assertEqual(project_map.top_level_entries(self.root), ["PROJECT-MAP.md", "README.md", "src/", "tests/"])

    def test_valid_map_passes_strict(self):
        (self.root / "PROJECT-MAP.md").write_text(valid_map(), encoding="utf-8")
        code, result = project_map.check(self.root, strict=True)
        self.assertEqual(code, 0, result["errors"])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["broken_paths"], [])

    def test_broken_path_and_missing_section_fail(self):
        text = valid_map().replace("`tests/test_app.py` | tests", "`tests/ghost.py` | tests")
        text = text.replace("## Wiring", "## Connections")
        (self.root / "PROJECT-MAP.md").write_text(text, encoding="utf-8")
        code, result = project_map.check(self.root)
        self.assertEqual(code, 1)
        self.assertIn("Wiring", result["missing_sections"])
        self.assertEqual(result["broken_paths"][0]["path"], "tests/ghost.py")
        rendered = project_map.render_check(result)
        self.assertIn("tests/ghost.py", rendered)
        self.assertIn("missing sections: Wiring", rendered)

    def test_edit_here_files_column_is_validated(self):
        text = valid_map().replace("`src/app.py` | `tests/test_app.py`", "`src/missing.py` | `tests/test_app.py`")
        (self.root / "PROJECT-MAP.md").write_text(text, encoding="utf-8")
        code, result = project_map.check(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(result["broken_paths"][0]["section"], "edit here")
        self.assertEqual(result["broken_paths"][0]["path"], "src/missing.py")

    def test_unmapped_top_level_is_warning_unless_strict(self):
        (self.root / "extra.txt").write_text("surprise", encoding="utf-8")
        (self.root / "PROJECT-MAP.md").write_text(valid_map(), encoding="utf-8")
        code, result = project_map.check(self.root)
        self.assertEqual(code, 0)
        self.assertIn("extra.txt", result["unmapped"])
        code, result = project_map.check(self.root, strict=True)
        self.assertEqual(code, 1)
        self.assertIn("extra.txt", result["unmapped"])
        self.assertIn("top-level entries not mentioned", project_map.render_check(result))

    def test_strict_length_budget(self):
        (self.root / "PROJECT-MAP.md").write_text(valid_map() + "\n" * 260, encoding="utf-8")
        code, result = project_map.check(self.root, strict=True, max_lines=250)
        self.assertEqual(code, 1)
        self.assertTrue(any("exceeds" in error for error in result["errors"]))
        code, result = project_map.check(self.root, strict=False, max_lines=250)
        self.assertEqual(code, 0)
        self.assertTrue(any("exceeds" in warning for warning in result["warnings"]))

    def test_stale_date_warns_only_when_max_age_set(self):
        text = valid_map().replace("2026-12-28", "2020-01-01")
        (self.root / "PROJECT-MAP.md").write_text(text, encoding="utf-8")
        code, result = project_map.check(self.root, max_age_days=30)
        self.assertEqual(code, 0)
        self.assertTrue(any("days old" in warning for warning in result["warnings"]))

    def test_stamp_updates_or_inserts_the_verification_line(self):
        text = valid_map().replace("Last verified: 2026-12-28 @ abcdef123456\n", "")
        (self.root / "PROJECT-MAP.md").write_text(text, encoding="utf-8")
        self.assertEqual(project_map.stamp(self.root), 0)
        stamped = (self.root / "PROJECT-MAP.md").read_text(encoding="utf-8")
        self.assertRegex(stamped, r"Last verified: \d{4}-\d{2}-\d{2}")
        self.assertIn("## Entry points", stamped)
        # Existing stamps are replaced in place, not duplicated.
        self.assertEqual(project_map.stamp(self.root), 0)
        self.assertEqual(stamped.count("Last verified:"), (self.root / "PROJECT-MAP.md").read_text(encoding="utf-8").count("Last verified:"))

    def test_scan_finds_candidates_without_writing(self):
        data = project_map.scan(self.root)
        self.assertFalse(data["map_exists"])
        self.assertEqual(data["files"], 3)
        self.assertIn("src/", data["top_level"])
        self.assertIn("README.md", data["entry_candidates"])
        self.assertIn("tests/test_app.py", data["test_candidates"])
        self.assertFalse((self.root / "PROJECT-MAP.md").exists())

    def test_cli_json_and_exit_codes(self):
        done = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "project_map.py"),
                               "check", "--root", str(self.root), "--json"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertEqual(json.loads(done.stdout)["status"], "missing_map")
        subprocess.run([sys.executable, str(ROOT / "TOOLS" / "project_map.py"),
                        "init", "--root", str(self.root)], check=True,
                       capture_output=True, text=True, timeout=60)
        (self.root / "PROJECT-MAP.md").write_text(valid_map(), encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "project_map.py"),
                               "check", "--root", str(self.root), "--strict"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("map ok", done.stdout)

    def test_shipped_template_is_valid_and_bundle_map_is_strict_clean(self):
        template = ROOT / "PROJECT-TEMPLATE" / "PROJECT-MAP.md"
        text = template.read_text(encoding="utf-8")
        for section in project_map.REQUIRED_SECTIONS:
            self.assertIn(f"## {section}", text)
        self.assertIn("Last verified:", text)
        self.assertIn("uabs map check", text)
        code, result = project_map.check(ROOT, strict=True)
        self.assertEqual(code, 0, result["errors"])
        self.assertLessEqual(result["lines"], 250)


if __name__ == "__main__":
    unittest.main(verbosity=2)
