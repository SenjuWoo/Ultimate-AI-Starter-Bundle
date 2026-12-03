"""Regression tests for TOOLS/lesson.py. Fixtures only; never touches the real ledger."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "TOOLS" / "lesson.py"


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
