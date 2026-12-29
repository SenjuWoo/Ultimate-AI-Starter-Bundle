"""Every installed forge's own skill reaches every AI app, and nobody's edit is lost on the way."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))
import owner_skills  # noqa: E402

TEXT = "---\nname: demo-forge\ndescription: Demo.\n---\n\n# Demo %s\n"


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "core.autocrlf=false", *args], check=True, capture_output=True)


class OwnerSkills(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.forge, self.home, self.state = base / "Demo-Forge", base / "home", base / "state"
        self.skill = self.forge / "skills" / "demo-forge"
        self.skill.mkdir(parents=True)
        (self.home / ".claude").mkdir(parents=True)
        (self.home / ".codex").mkdir()
        git(self.forge.parent, "init", "-q", str(self.forge))
        self.write(1)
        self.commit()

    def write(self, version):
        (self.skill / "SKILL.md").write_text(TEXT % version, encoding="utf-8", newline="\n")

    def commit(self):
        git(self.forge, "add", "-A")
        git(self.forge, "commit", "-qm", "x")

    def rows(self):
        status = {"demo": {"path": str(self.forge), "source_path": None, "repo": "https://github.com/x/Demo-Forge"}}
        return owner_skills.survey(status, owner_skills.hosts(str(self.home), hermes=str(self.home / "none")),
                                   str(self.state), str(self.home / ".codex" / "skills"))

    def states(self):
        return {r["host"]: r["state"] for r in self.rows()}

    def copy(self, host=".claude"):
        return self.home / host / "skills" / "demo-forge" / "SKILL.md"

    def test_missing_then_installed_then_quiet(self):
        self.assertEqual(self.states(), {"claude": "missing", "agents": "missing"})
        lines = owner_skills.fix(self.rows(), str(self.state))
        self.assertEqual(len(lines), 2, lines)
        self.assertEqual(self.states(), {"claude": "current", "agents": "current"})
        self.assertEqual(owner_skills.fix(self.rows(), str(self.state)), [])
        self.assertEqual([p.name for p in (self.home / ".claude").iterdir()], ["skills"], "a work folder was left behind")

    def test_an_older_copy_from_the_forges_own_installer_is_updated(self):
        # No ledger entry: only the forge's history says this text was ever its own. CRLF is not an edit.
        self.copy().parent.mkdir(parents=True)
        self.copy().write_bytes((TEXT % 1).replace("\n", "\r\n").encode())
        self.assertEqual(self.states()["claude"], "current")
        self.write(2)
        self.commit()
        self.assertEqual(self.states()["claude"], "stale")
        owner_skills.fix(self.rows(), str(self.state))
        self.assertIn("Demo 2", self.copy().read_text(encoding="utf-8"))

    def test_a_local_edit_stays(self):
        owner_skills.fix(self.rows(), str(self.state))
        self.copy().write_text(TEXT % "mine", encoding="utf-8")
        self.write(2)
        self.commit()
        self.assertEqual(self.states()["claude"], "edited")
        owner_skills.fix(self.rows(), str(self.state))
        self.assertIn("Demo mine", self.copy().read_text(encoding="utf-8"))
        self.assertIn("Demo 2", self.copy(".agents").read_text(encoding="utf-8"))

    def test_uncommitted_work_in_the_forge_is_not_handed_out(self):
        self.write("half done")
        lines = owner_skills.fix(self.rows(), str(self.state))
        self.assertTrue(all("waiting" in line for line in lines) and lines, lines)
        self.assertFalse(self.copy().exists())

    def test_codex_does_not_list_the_skill_twice(self):
        twin = self.home / ".codex" / "skills" / "demo-forge"
        twin.mkdir(parents=True)
        (twin / "SKILL.md").write_text(TEXT % 1, encoding="utf-8", newline="\n")
        self.assertEqual(self.states()["codex"], "double")
        owner_skills.fix(self.rows(), str(self.state))
        self.assertFalse(twin.exists())
        self.assertTrue(self.copy(".agents").is_file())

    def test_the_codex_copy_stays_when_the_shared_one_could_not_be_written(self):
        twin = self.home / ".codex" / "skills" / "demo-forge"
        twin.mkdir(parents=True)
        (twin / "SKILL.md").write_text(TEXT % 1, encoding="utf-8", newline="\n")
        blocked = self.home / ".agents"
        blocked.write_text("a file where the folder belongs", encoding="utf-8")
        lines = owner_skills.fix(self.rows(), str(self.state))
        self.assertTrue(any("FAILED" in line for line in lines), lines)
        self.assertTrue(twin.exists(), "Codex lost its only copy")

    def test_only_the_forges_own_skill_counts(self):
        other = self.forge / "skills" / "somebody-elses-skill"
        other.mkdir()
        (other / "SKILL.md").write_text(TEXT % 1, encoding="utf-8")
        self.assertEqual({r["skill"] for r in self.rows()}, {"demo-forge"})
        (self.skill / "SKILL.md").unlink()
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
