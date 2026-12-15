"""Old opt-in pack installs are undone by the normal install's stale-state cleanup.

Fixtures reproduce what TOOLS/recommended_skills.py (deleted in 9.0.0) left on disk:
receipts under <state>/recommended-skills/, the pinned upstream tree it cached,
`pocock-*` / `addy-*` folders with its frontmatter rewrite, shared reference files,
and `.backup-<utc>` originals it moved aside.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))

import retire_skill_packs as rsp  # noqa: E402

POCOCK_PIN = "f72828b1963140a33111a18bb3c4c64ebac305bc"
ADDY_PIN = "301b02b12bff98e4688e6984af6556802322bbde"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


class Fixture:
    """One home with Claude skills installed by the old tool from both packs."""

    def __init__(self, root, cache=True):
        self.root = Path(root)
        self.state_root = self.root / "Local" / "Ultimate-AI-Starter-Bundle"
        self.state = self.state_root / "recommended-skills"
        self.skills = self.root / "home" / ".claude" / "skills"
        self.refs = self.skills.parent / "references"
        self.upstream = {"pocock": self.root / "up-pocock", "addy": self.root / "up-addy"}
        write(self.upstream["pocock"] / "skills/engineering/retro/SKILL.md",
              "---\nname: retro\ndescription: Run a retro\n---\nBody\r\n")
        write(self.upstream["pocock"] / "skills/engineering/triage/SKILL.md",
              "---\nname: triage\ndescription: Triage\n---\nBody\n")
        write(self.upstream["pocock"] / "skills/engineering/triage/AGENT-BRIEF.md", "brief\n")
        write(self.upstream["pocock"] / "LICENSE", "MIT pocock\n")
        write(self.upstream["addy"] / "skills/security-and-hardening/SKILL.md",
              "---\nname: security-and-hardening\ndescription: Security\n---\nBody\n")
        write(self.upstream["addy"] / "references/security-checklist.md", "checklist\n")
        write(self.upstream["addy"] / "LICENSE", "MIT addy\n")
        if cache:
            for pack, pin in (("pocock", POCOCK_PIN), ("addy", ADDY_PIN)):
                dest = self.state / "cache" / ("%s-%s" % (pack, pin[:12]))
                shutil.copytree(self.upstream[pack], dest)
                (dest / ".ok").write_text(pin, encoding="utf-8")
        # A user's own skill that happened to carry a pack name before install.
        write(self.skills / "pocock-retro.backup-T1" / "SKILL.md", "my own retro\n")
        self.receipts = {}
        self.install("pocock", POCOCK_PIN, {"pocock-retro": "engineering/retro", "pocock-triage": "engineering/triage"},
                     [], backups={"pocock-retro": "pocock-retro.backup-T1"})
        self.install("addy", ADDY_PIN, {"addy-security-and-hardening": "security-and-hardening"},
                     ["security-checklist.md"])
        # Things the cleanup must never touch.
        write(self.skills / "my-skill" / "SKILL.md", "mine\n")
        write(self.skills / "pocock-notes" / "SKILL.md", "not in any receipt\n")

    def install(self, pack, pin, skills, refs, backups=None):
        owned, repo = [], rsp.PACKS[pack]["repo"]
        for name, rel in skills.items():
            dest = self.skills / name
            shutil.copytree(self.upstream[pack] / "skills" / rel, dest)
            md = dest / "SKILL.md"
            md.write_bytes(rsp._namespaced(md.read_bytes(), name, repo, pin))
            owned.append(str(dest))
        for ref in refs:
            write(self.refs / ref, (self.upstream[pack] / "references" / ref).read_text(encoding="utf-8"))
            owned.append(str(self.refs / ref))
        lic = self.refs / ("%s-LICENSE.txt" % pack)
        write(lic, (self.upstream[pack] / "LICENSE").read_text(encoding="utf-8"))
        owned.append(str(lic))
        data = {"owned": owned, "backups": {str(self.skills / k): str(self.skills / v) for k, v in (backups or {}).items()},
                "pack": pack, "provider": "claude", "pin": pin, "updated": "2026-12-01T00:00:00+00:00"}
        receipt = self.state / ("%s-claude-0123456789.json" % pack)
        write(receipt, json.dumps(data, indent=1) + "\n")
        self.receipts[pack] = receipt

    def run(self, apply):
        lines = []
        code = rsp.retire(self.state_root, apply=apply, out=lines.append)
        return code, "\n".join(lines)


def snapshot(root):
    return sorted((p.relative_to(root).as_posix(), p.read_bytes() if p.is_file() else None)
                  for p in Path(root).rglob("*"))


class RetireSkillPacks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="uabs retire packs ")
        self.addCleanup(self.tmp.cleanup)

    def test_no_receipt_is_a_silent_no_op(self):
        lines = []
        state_root = Path(self.tmp.name) / "Ultimate-AI-Starter-Bundle"
        self.assertEqual(rsp.retire(state_root, apply=True, out=lines.append), 0)
        self.assertEqual(lines, [])
        state_root.mkdir()
        self.assertEqual(rsp.retire(state_root, apply=True, out=lines.append), 0)
        self.assertEqual(lines, [])
        self.assertEqual(list(state_root.iterdir()), [])

    def test_preview_changes_nothing(self):
        fx = Fixture(self.tmp.name)
        before = snapshot(fx.root)
        code, out = fx.run(apply=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(snapshot(fx.root), before)
        self.assertIn("would remove %s" % (fx.skills / "pocock-triage"), out)
        self.assertIn("would restore %s from pocock-retro.backup-T1" % (fx.skills / "pocock-retro"), out)
        self.assertIn("nothing changed", out)

    def test_apply_does_what_the_old_remove_did_and_clears_its_state(self):
        fx = Fixture(self.tmp.name)
        code, out = fx.run(apply=True)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(p.name for p in fx.skills.iterdir()), ["my-skill", "pocock-notes", "pocock-retro"])
        self.assertEqual((fx.skills / "pocock-retro" / "SKILL.md").read_text(encoding="utf-8"), "my own retro\n",
                         "the user's original was not put back")
        self.assertEqual(list(fx.refs.iterdir()), [], "a listed reference or licence copy survived")
        self.assertFalse(fx.state.exists(), "receipts or the tarball cache survived")
        # A second run has nothing left to do and says nothing.
        self.assertEqual(fx.run(apply=True), (0, ""))

    def test_an_edited_copy_is_kept_and_its_backup_left_beside_it(self):
        fx = Fixture(self.tmp.name)
        write(fx.skills / "pocock-retro" / "SKILL.md", "edited by the user\n")
        write(fx.skills / "pocock-triage" / "NOTES.md", "added by the user\n")
        write(fx.refs / "security-checklist.md", "my changes\n")
        code, out = fx.run(apply=True)
        self.assertEqual(code, 0, out)
        self.assertEqual((fx.skills / "pocock-retro" / "SKILL.md").read_text(encoding="utf-8"), "edited by the user\n")
        self.assertTrue((fx.skills / "pocock-retro.backup-T1" / "SKILL.md").is_file(), "the original was lost")
        self.assertTrue((fx.skills / "pocock-triage" / "NOTES.md").is_file())
        self.assertTrue((fx.refs / "security-checklist.md").is_file())
        self.assertFalse((fx.skills / "addy-security-and-hardening").exists())
        self.assertIn("kept %s: changed since" % (fx.skills / "pocock-retro"), out)
        self.assertIn("stays at", out)

    def test_without_the_cache_the_old_rule_applies_with_its_stamp(self):
        fx = Fixture(self.tmp.name, cache=False)
        # A folder replaced wholesale no longer carries the stamp the old tool wrote.
        write(fx.skills / "pocock-triage" / "SKILL.md", "---\nname: pocock-triage\n---\nmine now\n")
        write(fx.refs / "security-checklist.md", "edited, but nothing to compare with\n")
        code, out = fx.run(apply=True)
        self.assertEqual(code, 0, out)
        self.assertTrue((fx.skills / "pocock-triage" / "SKILL.md").is_file())
        self.assertFalse((fx.skills / "addy-security-and-hardening").exists())
        self.assertFalse((fx.refs / "security-checklist.md").exists(), "the old rule deletes a listed file")
        self.assertEqual((fx.skills / "pocock-retro" / "SKILL.md").read_text(encoding="utf-8"), "my own retro\n")

    def test_paths_the_old_tool_never_writes_are_left_alone(self):
        fx = Fixture(self.tmp.name)
        outside = Path(self.tmp.name) / "Documents" / "thesis"
        write(outside / "chapter1.md", "precious\n")
        sneaky = fx.skills / "important-notes"
        write(sneaky / "SKILL.md", "mine\n")
        data = json.loads(fx.receipts["pocock"].read_text(encoding="utf-8"))
        data["owned"] += [str(outside), str(sneaky), "relative/path"]
        fx.receipts["pocock"].write_text(json.dumps(data), encoding="utf-8")
        code, out = fx.run(apply=True)
        self.assertEqual(code, 0, out)
        self.assertTrue((outside / "chapter1.md").is_file())
        self.assertTrue((sneaky / "SKILL.md").is_file())
        self.assertIn("not a name the old pack installer writes", out)

    def test_an_interrupted_install_is_recovered_first(self):
        fx = Fixture(self.tmp.name)
        # Crash after the original was moved aside and before the new copy landed.
        write(fx.skills / "addy-context-engineering.backup-T2" / "SKILL.md", "original\n")
        write(fx.skills / "addy-context-engineering.staging-T2" / "SKILL.md", "half\n")
        data = json.loads(fx.receipts["addy"].read_text(encoding="utf-8"))
        dest = fx.skills / "addy-context-engineering"
        data["pending"] = {"dest": str(dest), "staging": str(dest) + ".staging-T2",
                           "backup": str(dest) + ".backup-T2", "had_dest": True, "stage": "backed_up"}
        data["backups"][str(dest)] = str(dest) + ".backup-T2"
        fx.receipts["addy"].write_text(json.dumps(data), encoding="utf-8")
        code, out = fx.run(apply=True)
        self.assertEqual(code, 0, out)
        self.assertEqual((dest / "SKILL.md").read_text(encoding="utf-8"), "original\n")
        self.assertFalse((fx.skills / "addy-context-engineering.staging-T2").exists())

    def test_a_failed_removal_keeps_the_receipt_and_cache(self):
        fx = Fixture(self.tmp.name)
        real = shutil.rmtree

        def locked(path, *a, **k):
            if Path(path).name == "pocock-triage":
                raise PermissionError(32, "in use")
            return real(path, *a, **k)

        with mock.patch.object(rsp.shutil, "rmtree", locked):
            code, out = fx.run(apply=True)
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED", out)
        self.assertTrue(fx.receipts["pocock"].is_file(), "a receipt with work left was deleted")
        self.assertFalse(fx.receipts["addy"].exists())
        self.assertTrue((fx.state / "cache").is_dir(), "the cache the retry compares against was deleted")
        code, out = fx.run(apply=True)  # retry once nothing holds the folder
        self.assertEqual(code, 0, out)
        self.assertFalse(fx.state.exists())

    def test_installed_copies_of_the_old_tool_go_but_lookalikes_stay(self):
        state_root = Path(self.tmp.name) / "Ultimate-AI-Starter-Bundle"
        write(state_root / "tools" / "recommended_skills.py",
              '"""Install or remove the two MIT skill packs the bundle recommends."""\n')
        write(state_root / "hooks" / "recommended_skills.py", "# someone else's file\n")
        lines = []
        self.assertEqual(rsp.retire(state_root, apply=True, out=lines.append), 0)
        self.assertFalse((state_root / "tools" / "recommended_skills.py").exists())
        self.assertTrue((state_root / "hooks" / "recommended_skills.py").exists())

    def test_namespacing_replays_the_old_rewrite(self):
        raw = b"---\r\nname: retro\r\ndescription: x\r\n---\r\nBody\r\n"
        out = rsp._namespaced(raw, "pocock-retro", "mattpocock/skills", POCOCK_PIN)
        self.assertEqual(out, ("---\r\nname: pocock-retro\r\ndescription: x\r\nlicense: MIT\r\n"
                               "upstream: mattpocock/skills@%s\r\n---\r\nBody\r\n" % POCOCK_PIN).encode())
        self.assertEqual(rsp._namespaced(b"no frontmatter\n", "a", "b", "c"), b"no frontmatter\n")


@unittest.skipUnless(os.name == "nt" and shutil.which("powershell.exe"), "Windows PowerShell cleanup wiring")
class StaleStateWiring(unittest.TestCase):
    """Clean-StaleState.ps1, the step every install runs last, previews and applies it."""

    def test_clean_stale_state_previews_then_applies(self):
        with tempfile.TemporaryDirectory(prefix="uabs retire wiring ") as td:
            fx = Fixture(td)
            env = dict(os.environ, USERPROFILE=str(Path(td) / "home"), LOCALAPPDATA=str(Path(td) / "Local"),
                       CODEX_HOME=str(Path(td) / "home" / ".codex"))
            env.pop("CLAUDE_CONFIG_DIR", None)
            cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                   str(ROOT / "TOOLS" / "Clean-StaleState.ps1"), "-PackRoot", str(ROOT)]
            before = snapshot(fx.skills.parent)  # PowerShell itself creates AppData under a new profile
            preview = subprocess.run(cmd, env=env, capture_output=True, text=True, errors="replace", timeout=300)
            self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
            self.assertIn("would remove", preview.stdout)
            self.assertEqual(snapshot(fx.skills.parent), before, "the preview changed files")
            skipped = subprocess.run(cmd + ["-SkipSkills", "-Apply"], env=env, capture_output=True, text=True,
                                     errors="replace", timeout=300)
            self.assertEqual(skipped.returncode, 0, skipped.stdout + skipped.stderr)
            self.assertTrue(fx.receipts["pocock"].is_file(), "-SkipSkills still removed skills")
            applied = subprocess.run(cmd + ["-Apply"], env=env, capture_output=True, text=True,
                                     errors="replace", timeout=300)
            self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
            self.assertFalse((fx.skills / "pocock-triage").exists())
            self.assertEqual((fx.skills / "pocock-retro" / "SKILL.md").read_text(encoding="utf-8"), "my own retro\n")
            self.assertFalse(fx.state.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
