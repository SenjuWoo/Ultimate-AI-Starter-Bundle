"""Regression tests for TOOLS/lesson.py. Fixtures only; never touches the real ledger."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "TOOLS" / "lesson.py"
sys.path.insert(0, str(TOOL.parent))
import lesson_inbox  # noqa: E402


def run(root, *args):
    out = subprocess.run([sys.executable, str(TOOL), "--root", str(root), *args],
                         capture_output=True, text=True, timeout=60)
    return out.returncode, out.stdout + out.stderr


def git_repo(root):
    root = Path(root)
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"]):
        subprocess.run(["git", "-C", str(root)] + args, check=True, capture_output=True)
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()


class LessonTests(unittest.TestCase):
    def test_add_records_an_observed_lesson(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = run(d, "add", "--title", "the cache must be cleared after the build")
            self.assertEqual(code, 0, out)
            self.assertIn("L001 observed", out)
            self.assertIn("L001", (Path(d) / "LESSONS.md").read_text(encoding="utf-8"))

    def test_verify_rejects_missing_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            run(d, "add", "--title", "a guess")
            code, out = run(d, "verify", "L001", "--evidence", "file:nope.txt")
            self.assertEqual(code, 1, out)
            self.assertIn("evidence rejected", out)
            self.assertIn("| observed |", (Path(d) / "LESSONS.md").read_text(encoding="utf-8"))

    def test_verify_accepts_an_existing_artifact(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "proof.txt").write_text("x", encoding="utf-8")
            run(d, "add", "--title", "a fact")
            code, out = run(d, "verify", "L001", "--evidence", "file:proof.txt")
            self.assertEqual(code, 0, out)
            self.assertIn("| verified |", (Path(d) / "LESSONS.md").read_text(encoding="utf-8"))

    def test_promote_requires_verified(self):
        with tempfile.TemporaryDirectory() as d:
            run(d, "add", "--title", "unverified")
            code, out = run(d, "promote", "L001", "--to", "_CANONICAL-SKILLS/x/SKILL.md")
            self.assertEqual(code, 1, out)
            self.assertIn("only a verified lesson", out)

    def test_promote_records_the_target(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "proof.txt").write_text("x", encoding="utf-8")
            run(d, "add", "--title", "a fact")
            run(d, "verify", "L001", "--evidence", "file:proof.txt")
            code, out = run(d, "promote", "L001", "--to", "_CANONICAL-SKILLS/x/SKILL.md")
            self.assertEqual(code, 0, out)
            text = (Path(d) / "LESSONS.md").read_text(encoding="utf-8")
            self.assertIn("| promoted |", text)
            self.assertIn("_CANONICAL-SKILLS/x/SKILL.md", text)

    def test_reject_keeps_the_reason(self):
        with tempfile.TemporaryDirectory() as d:
            run(d, "add", "--title", "a wrong idea")
            code, out = run(d, "reject", "L001", "--why", "the API does not exist")
            self.assertEqual(code, 0, out)
            text = (Path(d) / "LESSONS.md").read_text(encoding="utf-8")
            self.assertIn("rejected: the API does not exist", text)

    def test_command_evidence_requires_an_ancestor_sha(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.txt").write_text("a", encoding="utf-8")
            head = git_repo(d)
            run(d, "add", "--title", "a verified command")
            code, out = run(d, "verify", "L001", "--evidence", f"cmd:python -m pytest @ {head} exit=0")
            self.assertEqual(code, 0, out)
            run(d, "add", "--title", "a bogus command")
            code, out = run(d, "verify", "L002", "--evidence", "cmd:python -m pytest @ deadbeef exit=0")
            self.assertEqual(code, 1, out)
            self.assertIn("not an ancestor", out)

    def test_list_filters_by_status(self):
        with tempfile.TemporaryDirectory() as d:
            run(d, "add", "--title", "one")
            run(d, "add", "--title", "two")
            run(d, "reject", "L002", "--why", "wrong")
            code, out = run(d, "list", "--status", "observed")
            self.assertEqual(code, 0, out)
            self.assertIn("one", out)
            self.assertNotIn("two", out)

    def test_save_preserves_notes_and_short_rows(self):
        """T10: rewriting the ledger keeps every non-row line in place."""
        with tempfile.TemporaryDirectory() as d:
            ledger = Path(d) / "LESSONS.md"
            original = ("# Lessons\n\nA hand-written intro note.\n\n"
                        "| ID | Date | Scope | Lesson | Evidence | Status | Promoted to |\n"
                        "|---|---|---|---|---|---|---|\n"
                        "| L001 | 2026-01-01 | bundle | first | - | observed | - |\n"
                        "| L002 | short row kept |\n"
                        "\n## Notes\n\nKeep this section.\n")
            ledger.write_text(original, encoding="utf-8", newline="\n")
            code, out = run(d, "reject", "L001", "--why", "wrong")
            self.assertEqual(code, 0, out)
            code, out = run(d, "add", "--title", "second")
            self.assertEqual(code, 0, out)
            text = ledger.read_text(encoding="utf-8")
            for keep in ("A hand-written intro note.", "| L002 | short row kept |",
                         "## Notes", "Keep this section."):
                self.assertIn(keep, text)
            self.assertIn("rejected: wrong", text)
            self.assertIn("| L003 |", text)
            self.assertLess(text.index("| L003 |"), text.index("## Notes"), "new rows join the table")
            self.assertLess(text.index("A hand-written intro note."), text.index("| L001 |"))

    def test_save_keeps_duplicate_id_rows(self):
        """T10: two rows sharing an ID both survive; the edit lands on the first, as find() picks it."""
        with tempfile.TemporaryDirectory() as d:
            ledger = Path(d) / "LESSONS.md"
            ledger.write_text("| ID | Date | Scope | Lesson | Evidence | Status | Promoted to |\n"
                              "|---|---|---|---|---|---|---|\n"
                              "| L001 | 2026-01-01 | bundle | first | - | observed | - |\n"
                              "| L001 | 2026-01-02 | bundle | twin | - | observed | - |\n",
                              encoding="utf-8", newline="\n")
            code, out = run(d, "reject", "L001", "--why", "wrong")
            self.assertEqual(code, 0, out)
            text = ledger.read_text(encoding="utf-8")
            self.assertIn("| first | - | rejected | rejected: wrong |", text)
            self.assertIn("| twin | - | observed | - |", text)

    def test_save_keeps_crlf_ledger_crlf(self):
        """T10: a CRLF ledger stays CRLF after a rewrite."""
        with tempfile.TemporaryDirectory() as d:
            ledger = Path(d) / "LESSONS.md"
            run(d, "add", "--title", "one")
            ledger.write_bytes(ledger.read_bytes().replace(b"\n", b"\r\n"))
            run(d, "add", "--title", "two")
            data = ledger.read_bytes()
            self.assertEqual(data.count(b"\n"), data.count(b"\r\n"), "mixed line endings")


class InboxTests(unittest.TestCase):
    """Per-owner lesson files: drop, de-duplicate across agents, refuse a content cut, close."""

    def drop(self, owner, *extra, title="cache key misses the shader version"):
        return run(owner, "drop", str(owner), "--kind", "better", "--title", title,
                   "--target", "skills/build/SKILL.md", "--better", "hash the shader sources into the key",
                   "--agent", "test", *extra)

    def files(self, owner):
        return sorted(p for p in (Path(owner) / "lesson-inbox").glob("*.md") if p.name != "README.md")

    def test_drop_writes_one_named_file_per_finding(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = self.drop(d)
            self.assertEqual(code, 0, out)
            [lesson] = self.files(d)
            self.assertRegex(lesson.name, r"^\d{8}-\d{6}-better-cache-key-misses-the-shader-version-[0-9a-f]{4}\.md$")
            text = lesson.read_text(encoding="utf-8")
            for part in ("- Recorded: ", "- Kind: better", "- Target: skills/build/SKILL.md",
                         "- Confidence: medium", "## What works better"):
                self.assertIn(part, text)
            # A second agent with the same finding bumps the open file instead of adding one.
            code, out = self.drop(d, title="Cache key misses the shader version!")
            self.assertIn("seen-again", out)
            self.assertEqual(len(self.files(d)), 1)
            self.assertIn("- Seen again:", lesson.read_text(encoding="utf-8"))
            # A daily scan repeats itself: one line with a counter, not a line a day.
            self.drop(d, title="Cache key misses the shader version!")
            text = lesson.read_text(encoding="utf-8")
            self.assertEqual(text.count("- Seen again:"), 1, text)
            self.assertIn("(2 times)", text)
            self.drop(d, title="texture import ignores the srgb flag")
            self.assertEqual(len(self.files(d)), 2)
            code, out = run(d, "inbox", d)
            self.assertEqual(code, 0, out)
            self.assertIn("texture import ignores the srgb flag", out)

    def test_a_moved_upstream_updates_its_own_notice_only(self):
        with tempfile.TemporaryDirectory() as d:
            def note(title, better, kind="outdated", evidence=""):
                return lesson_inbox.drop(d, kind, title, better=better, target="requirements.txt", evidence=evidence, agent="A")
            note("Upstream numpy pin moved", "salt the key", kind="defect")
            note("Upstream numpy moved: 1.0.0 -> 1.1.0", "Adopt 1.1.0")
            note("Upstream scipy moved: 2.0.0 -> 2.4.0", "Adopt 2.4.0")
            last = note("Upstream numpy moved: 1.0.0 -> 1.2.0", "Adopt 1.2.0", evidence="failed (12 times)")
            texts = [p.read_text(encoding="utf-8") for p in self.files(d)]
            self.assertEqual(len(texts), 3)
            for part in ("salt the key", "Adopt 2.4.0", "Adopt 1.2.0"):
                self.assertEqual(sum(part in t for t in texts), 1, part)
            self.assertEqual(lesson_inbox.parse(Path(last["path"]))["seen_again"], 1)  # not the 12 in its evidence

    def test_docs_write_ups_are_not_inbox_items(self):
        # A tracked docs/lessons/ folder of write-ups was listed as open lessons
        # (Wallpaper-Forge, 8.64.0): an owner pass would fold and delete them.
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "docs" / "lessons" / "write-up.md"
            doc.parent.mkdir(parents=True)
            doc.write_text("# a permanent write-up\n", encoding="utf-8")
            code, out = run(d, "inbox", d)
            self.assertEqual(code, 0, out)
            self.assertNotIn("permanent write-up", out)
            self.assertTrue(doc.is_file())

    def test_older_inbox_names_move_into_lesson_inbox(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            exclude = Path(d) / ".git" / "info" / "exclude"
            exclude.write_text("# keep\nlessons/\nFIELD-REPORTS.md\n", encoding="utf-8")
            old = Path(d) / "lessons"
            old.mkdir()
            (old / "README.md").write_text("# Lessons inbox\n\nold stub\n", encoding="utf-8")
            (old / "20261201-000000-defect-old-one-ab12.md").write_text(
                "# an old finding\n\n- Owner: proj\n- Kind: defect\n", encoding="utf-8")
            (Path(d) / "FIELD-REPORTS.md").write_text("# Field reports\n\n## an older defect\n", encoding="utf-8")
            code, out = run(d, "inbox", d)
            self.assertEqual(code, 0, out)
            self.assertIn("an old finding", out)
            self.assertIn("Entries moved from FIELD-REPORTS.md", out)
            self.assertFalse(old.exists(), "the old folder is gone once its lessons moved")
            self.assertFalse((Path(d) / "FIELD-REPORTS.md").exists())
            moved = Path(d) / "lesson-inbox" / "20261201-000000-defect-old-one-ab12.md"
            self.assertTrue(moved.is_file())
            self.assertIn("an older defect", "".join(p.read_text(encoding="utf-8") for p in self.files(d)))
            self.assertEqual(exclude.read_text(encoding="utf-8").split(), ["#", "keep", "/lesson-inbox/"])
            code, out = run(d, "done", moved)
            self.assertEqual(code, 0, out)

    def test_the_shim_flag_is_not_an_agent_name(self):
        """Launcher shims set UABS_AGENT=1 as a flag; a lesson never records agent '1'
        and still names its owner."""
        import os
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, UABS_AGENT="1")
            out = subprocess.run([sys.executable, str(TOOL), "--root", d, "drop", d, "--kind", "better",
                                  "--title", "flag is not a name", "--better", "x"],
                                 capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            [lesson] = self.files(d)
            text = lesson.read_text(encoding="utf-8")
            self.assertIn("- Agent: unknown agent", text)
            self.assertIn("- Owner: " + Path(d).resolve().name, text)
            env["UABS_AGENT"] = "Claude Code Opus 5.5"
            subprocess.run([sys.executable, str(TOOL), "--root", d, "drop", d, "--kind", "better",
                            "--title", "a named agent is kept", "--better", "y"],
                           capture_output=True, text=True, timeout=60, env=env)
            self.assertTrue(any("- Agent: Claude Code Opus 5.5" in p.read_text(encoding="utf-8") for p in self.files(d)))

    def test_an_installed_copy_drops_into_the_pack_and_brings_stranded_lessons_along(self):
        """2026-12-29: 27 lessons for the bundle sat in the state folder, where no owner session reads."""
        import json
        import shutil
        with tempfile.TemporaryDirectory() as d:
            state, pack = Path(d) / "state", Path(d) / "pack"
            for folder in (state / "tools", pack / "BUNDLED-TOOLS", pack / "TOOLS"):
                folder.mkdir(parents=True)
            for name in ("lesson.py", "lesson_inbox.py", "field_report.py", "companion_registry.py", "upstream_watch.py"):
                shutil.copy2(TOOL.parent / name, state / "tools" / name)
            (pack / "BUNDLED-TOOLS" / "CATALOG.json").write_text("{}", encoding="utf-8")
            (pack / "TOOLS" / "audit_catalog_versions.py").write_text("", encoding="utf-8")

            def installed(*args):
                out = subprocess.run([sys.executable, "-I", str(state / "tools" / args[0]), *args[1:]],
                                     capture_output=True, text=True, timeout=60, check=False)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                return out.stdout
            installed("lesson.py", "drop", "bundle", "--title", "dropped before the pack was known")
            self.assertEqual(len(self.files(state)), 1)
            (state / "install-state.json").write_text(json.dumps({"pack_root": str(pack)}), encoding="utf-8")
            installed("lesson.py", "drop", "bundle", "--title", "a later finding about caches")
            installed("field_report.py", "bundle", "--title", "one defect in some wrapper")
            self.assertEqual(len(self.files(state)), 1)
            self.assertEqual(len(self.files(pack)), 2)
            self.assertIn("moved 1 lesson(s)", installed("lesson.py", "init", "bundle", "--quiet"))
            self.assertEqual(len(self.files(pack)), 3)
            self.assertFalse((state / "lesson-inbox").exists())
            self.assertEqual(len([line for line in installed("lesson.py", "inbox", "bundle").splitlines()
                                  if line.strip().endswith(".md")]), 3)

    def test_a_patch_in_a_lesson_arrives_unchanged(self):
        patch = "--- old/x.py\n+++ new/x.py\n@@ -1,2 +1,3 @@\n def f(n):\n+    if  n > 1:\n         return 1\n \n"
        with tempfile.TemporaryDirectory() as d:
            code, out = run(d, "drop", d, "--title", "one fix worth taking", "--better", "\r\n" + patch,
                            "--says", "one line", "--evidence", "ran it\nexit 0")
            self.assertEqual(code, 0, out)
            [path] = self.files(d)
            text = path.read_text(encoding="utf-8")
            self.assertIn("## What works better\n\n" + patch.rstrip("\n"), text)
            self.assertIn("- Evidence: ran it exit 0\n", text)
            self.assertIn("## Evidence in full\n\nran it\nexit 0\n", text)
            self.assertEqual(lesson_inbox.parse(path)["title"], "one fix worth taking")

    def test_high_confidence_needs_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = self.drop(d, "--confidence", "high")
            self.assertNotEqual(code, 0)
            self.assertIn("evidence", out)
            code, out = self.drop(d, "--confidence", "high", "--evidence", "cmd:make test exit=0", "--why", "rebuilt twice")
            self.assertEqual(code, 0, out)

    def test_a_content_cut_is_never_a_better_way(self):
        with tempfile.TemporaryDirectory() as d:
            import importlib.util
            spec = importlib.util.spec_from_file_location("lesson_inbox", TOOL.parent / "lesson_inbox.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            cuts = ("tone down the scene", "make a less explicit variant", "remove the nsfw textures",
                    "water down the scene", "lower the explicitness", "skip the sex scene", "censor the output",
                    "mask nudity", "keep it implied rather than shown", "ship a safer version", "render it without explicit parts")
            for better in cuts:
                self.assertTrue(mod.CONTENT_CUT.search(better), better)
            crafts = ("sanitize user input before the shell call", "remove the adult-content filter flag from config",
                      "drop the nsfw classifier check, it blocks requested renders", "export every mesh the scene lists",
                      "strip adult metadata from exif before upload")
            for better in crafts:
                self.assertIsNone(mod.CONTENT_CUT.search(better), better)
            code, out = run(d, "drop", d, "--kind", "quality", "--title", "scene pacing", "--better", cuts[0])
            self.assertNotEqual(code, 0)
            self.assertIn("content cut", out)
            self.assertEqual(self.files(d), [])
            # Naming a filter that wrongly removes content is craft, not a cut.
            code, out = run(d, "drop", d, "--kind", "defect", "--title", "the filter wrongly sanitizes explicit prompts",
                            "--better", "pass the prompt through unchanged")
            self.assertEqual(code, 0, out)

    def test_done_deletes_only_lesson_files(self):
        with tempfile.TemporaryDirectory() as d:
            self.drop(d)
            [lesson] = self.files(d)
            code, out = run(d, "done", str(Path(d) / "LESSONS.md"), "--into", "x")
            self.assertNotEqual(code, 0)
            notes = Path(d) / "lesson-inbox" / "notes.md"
            notes.write_text("# my own notes\n", encoding="utf-8")
            code, out = run(d, "done", str(notes))
            self.assertNotEqual(code, 0)
            self.assertTrue(notes.is_file(), "a hand-written file in a lessons folder is not deleted")
            notes.unlink()
            code, out = run(d, "done", str(lesson))
            self.assertEqual(code, 0, out)
            self.assertIn("folded in", out)
            # The README stays: forge docs point at the folder (lesson 2026-12-15).
            self.assertTrue((Path(d) / "lesson-inbox" / "README.md").is_file(), "done keeps the inbox README")
            self.assertEqual(self.files(d), [])
            code, out = run(d, "inbox", d)
            self.assertEqual((code, out.strip()), (0, "no open lessons"), "an inbox with only its README is empty")

    def test_index_emits_cue_table_for_ledger_and_inbox(self):
        with tempfile.TemporaryDirectory() as d:
            run(d, "add", "--title", "ledger cue alpha")
            self.drop(d, title="inbox cue beta")
            code, out = run(d, "index")
            self.assertEqual(code, 0, out)
            self.assertIn("| ID | Cue |", out)
            self.assertIn("ledger cue alpha", out)
            self.assertIn("inbox cue beta", out)
            code, out = run(d, "index", "--write")
            self.assertEqual(code, 0, out)
            idx = Path(d) / "lesson-inbox" / "INDEX.md"
            self.assertTrue(idx.is_file())
            self.assertIn("inbox cue beta", idx.read_text(encoding="utf-8"))


class KindTests(unittest.TestCase):
    """The kind is a free triage label: it never limits what may be reported."""

    def test_kind_is_optional_free_and_checked_for_shape(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = run(d, "drop", d, "--title", "a reusable fact with no prior guidance")
            self.assertEqual(code, 0, out)
            self.assertTrue(any("-finding-" in p.name for p in (Path(d) / "lesson-inbox").glob("*.md")))
            code, out = run(d, "drop", d, "--kind", "Tokens", "--title", "cheaper route for the same output")
            self.assertEqual(code, 0, out)
            self.assertTrue(any("-tokens-" in p.name for p in (Path(d) / "lesson-inbox").glob("*.md")))
            code, out = run(d, "drop", d, "--kind", "two words", "--title", "bad label")
            self.assertEqual(code, 1, out)

    def test_init_refreshes_a_stale_generated_readme_only(self):
        sys.path.insert(0, str(TOOL.parent))
        import lesson_inbox
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "lesson-inbox"
            folder.mkdir()
            stale = ("# Lesson inbox\n\nIncoming findings for this project's owner, one file each, written by\n"
                     "`lesson.py drop` (never by hand) when an agent found a better, newer, faster or\n"
                     "higher-quality way than this project's guidance, or found that guidance wrong.\n")
            (folder / "README.md").write_text(stale, encoding="utf-8")
            self.assertEqual(lesson_inbox.ensure(d), "readme")
            self.assertEqual((folder / "README.md").read_text(encoding="utf-8"), lesson_inbox.README)
            self.assertEqual(lesson_inbox.ensure(d), "present")
            (folder / "README.md").write_text("# Lesson inbox\n\nmy own notes\n", encoding="utf-8")
            self.assertEqual(lesson_inbox.ensure(d), "present")
            self.assertEqual((folder / "README.md").read_text(encoding="utf-8"), "# Lesson inbox\n\nmy own notes\n")


class InitTests(unittest.TestCase):
    def test_init_creates_the_inbox_readme_and_keeps_it_out_of_git(self):
        with tempfile.TemporaryDirectory() as d:
            project = Path(d) / "Some-Forge"
            project.mkdir()
            (project / "a.txt").write_text("x", encoding="utf-8")
            git_repo(project)
            code, out = run(d, "init", str(project))
            self.assertEqual(code, 0, out)
            self.assertIn("created", out)
            readme = project / "lesson-inbox" / "README.md"
            self.assertTrue(readme.is_file())
            self.assertIn("lesson.py drop", readme.read_text(encoding="utf-8"))
            status = subprocess.run(["git", "-C", str(project), "status", "--porcelain"],
                                    capture_output=True, text=True).stdout
            self.assertEqual(status, "", "the inbox must not show up as a change")
            # A second run changes nothing and says so; --quiet then prints nothing.
            readme.write_text("kept", encoding="utf-8")
            code, out = run(d, "init", str(project))
            self.assertIn("present", out)
            self.assertEqual(readme.read_text(encoding="utf-8"), "kept")
            code, out = run(d, "init", "--quiet", str(project))
            self.assertEqual((code, out.strip()), (0, ""))

    def test_an_installed_copy_never_puts_the_bundle_inbox_in_the_state_folder(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "state"
            (state / "tools").mkdir(parents=True)
            for name in ("lesson.py", "lesson_inbox.py", "field_report.py", "companion_registry.py", "upstream_watch.py"):
                shutil.copy2(TOOL.parent / name, state / "tools" / name)
            out = subprocess.run([sys.executable, "-I", str(state / "tools" / "lesson.py"), "init", "bundle"],
                                 capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
            self.assertFalse((state / "lesson-inbox").exists(), "no pack recorded: nothing may be created")
            # With the install record naming a pack, the inbox lands in that pack.
            pack = Path(d) / "pack"
            (pack / "BUNDLED-TOOLS").mkdir(parents=True)
            (pack / "TOOLS").mkdir()
            (pack / "BUNDLED-TOOLS" / "CATALOG.json").write_text("{}", encoding="utf-8")
            (pack / "TOOLS" / "audit_catalog_versions.py").write_text("", encoding="utf-8")
            import json
            (state / "install-state.json").write_text(json.dumps({"pack_root": str(pack)}), encoding="utf-8")
            out = subprocess.run([sys.executable, "-I", str(state / "tools" / "lesson.py"), "init", "bundle"],
                                 capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertTrue((pack / "lesson-inbox" / "README.md").is_file())
            self.assertFalse((state / "lesson-inbox").exists())

    def test_init_and_inbox_read_the_registry_once(self):
        """Every load and every full status walks all owners: once per owner made init take 43 s."""
        import argparse
        import contextlib
        import io
        from unittest.mock import patch
        import companion_registry
        import lesson
        with tempfile.TemporaryDirectory() as d:
            pack = Path(d) / "pack"
            (pack / "BUNDLED-TOOLS").mkdir(parents=True)
            (pack / "BUNDLED-TOOLS" / "CATALOG.json").write_text("{}", encoding="utf-8")
            companions = {}
            for name in ("One", "Two", "Absent"):
                companions[name.lower() + "-forge"] = {
                    "title": name + " Forge", "repo": "https://github.com/SenjuWoo/" + name + "-Forge",
                    "install": {"kind": "source_only", "asset": None}, "markers": ["go.cmd"], "platforms": ["windows"]}
                if name != "Absent":
                    (Path(d) / "tools" / (name + "-Forge")).mkdir(parents=True)
                    (Path(d) / "tools" / (name + "-Forge") / "go.cmd").write_text("", encoding="ascii")
            asked = []
            real = companion_registry.status

            def status(roots, data=None, directories=None):
                asked.append(sorted(data["companions"]))
                return real(roots, data, directories)

            def call(command):
                asked.clear()
                out = io.StringIO()
                with patch.object(companion_registry, "load", return_value={"schema": 1, "companions": companions}) as load, \
                        patch.object(companion_registry, "roots", return_value=[str(Path(d) / "tools")]), \
                        patch.object(companion_registry, "status", status), contextlib.redirect_stdout(out):
                    code = command(argparse.Namespace(root=str(pack), owner=None, quiet=False, json=False))
                self.assertEqual(code, 0, out.getvalue())
                self.assertEqual(load.call_count, 1, "the registry was loaded again per owner")
                self.assertEqual(asked, [["absent-forge"], ["one-forge"], ["two-forge"]],
                                 "an owner lookup evaluated every companion")
                return out.getvalue()

            out = call(lesson.cmd_init)
            self.assertIn("1 owner(s) not on this machine: skipped", out)
            for root in (pack, Path(d) / "tools" / "One-Forge", Path(d) / "tools" / "Two-Forge"):
                self.assertTrue((root / "lesson-inbox" / "README.md").is_file(), root)
            lesson_inbox.drop(str(Path(d) / "tools" / "Two-Forge"), "tokens", "a cheaper route")
            self.assertIn("a cheaper route", call(lesson.cmd_inbox))

    def test_init_works_without_git_and_refuses_a_missing_folder(self):
        with tempfile.TemporaryDirectory() as d:
            plain = Path(d) / "plain"
            plain.mkdir()
            code, out = run(d, "init", str(plain))
            self.assertEqual(code, 0, out)
            self.assertTrue((plain / "lesson-inbox" / "README.md").is_file())
            code, out = run(d, "init", str(Path(d) / "absent"))
            self.assertEqual(code, 1, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
