"""`uabs` reaches every bundle tool from any folder, and `eyeproof` answers by name beside it."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))
import app_paths  # noqa: E402
import uabs  # noqa: E402


def run(tool, *args, cwd=None):
    return subprocess.run([sys.executable, str(tool), *args], capture_output=True, text=True, timeout=120,
                          cwd=cwd, encoding="utf-8", errors="replace")


class Dispatch(unittest.TestCase):
    def test_every_name_has_its_script_and_no_script_has_two_names(self):
        files = [file for file, _ in uabs.TOOLS.values()]
        self.assertEqual([f for f in files if not (ROOT / "TOOLS" / f).is_file()], [])
        self.assertEqual(len(files), len(set(files)))

    def test_arguments_and_exit_code_belong_to_the_tool(self):
        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / "tools"
            tool.mkdir()
            shutil.copy2(ROOT / "TOOLS" / "uabs.py", tool)
            (tool / "lesson.py").write_text("import sys; print(sys.argv[1:]); sys.exit(7)", encoding="utf-8")
            done = run(tool / "uabs.py", "lesson", "drop", "a b", "--why", 'say "hi" & go', cwd=folder)
            self.assertEqual(done.returncode, 7)
            self.assertEqual(done.stdout.strip(), repr(["drop", "a b", "--why", 'say "hi" & go']))

    def test_an_installed_copy_finds_the_rest_through_the_install_record(self):
        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / "tools"
            tool.mkdir()
            shutil.copy2(ROOT / "TOOLS" / "uabs.py", tool)
            self.assertEqual(run(tool / "uabs.py", "assets", "--help").returncode, 3)
            (Path(folder) / "install-state.json").write_text(json.dumps({"pack_root": str(ROOT)}), encoding="utf-8-sig")
            self.assertEqual(run(tool / "uabs.py", "assets", "--help").returncode, 0)
            self.assertEqual(run(tool / "uabs.py", "context_budget.py", "--help").returncode, 0)

    def test_an_unknown_name_is_an_error_and_never_leaves_the_folder(self):
        for name in ("nope", "../INSTALL-AIO.ps1", "sub/x.py"):
            self.assertEqual(run(ROOT / "TOOLS" / "uabs.py", name).returncode, 2, name)

    @unittest.skipUnless(os.name == "nt", "PowerShell tools")
    def test_help_of_a_powershell_tool_shows_its_parameters_without_running_it(self):
        done = run(ROOT / "TOOLS" / "uabs.py", "mcp", "--help")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("-Auto", done.stdout)

    def test_skills_and_prompts_name_only_commands_that_exist(self):
        """A renamed tool must not leave a dead command in text an agent follows."""
        used, sources = {}, list((ROOT / "PROMPTS").glob("*.*")) + list((ROOT / "0-NATIVE-REASONING").glob("AIO*.md"))
        sources += list((ROOT / "_CANONICAL-SKILLS").rglob("*.md")) + [ROOT / "BUNDLED-TOOLS" / "claude-team" / "AGENT-TEAM.md"]
        for path in sources:
            for name in re.findall(r"(?:^|`)\s*uabs ([A-Za-z][\w.-]*)", path.read_text(encoding="utf-8"), re.M):
                used.setdefault(name, path.name)
        self.assertGreater(len(used), 12)
        dead = {n: f for n, f in used.items() if n not in uabs.TOOLS and not (ROOT / "TOOLS" / n).is_file()}
        self.assertEqual(dead, {})


class OnPath(unittest.TestCase):
    def test_both_commands_get_launchers_and_prefer_the_installed_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            shims = os.path.join(folder, "state", "bin")
            rows = {row["name"]: row for row in app_paths.bundle_commands(shims)}
            self.assertEqual(set(rows), {"uabs", "eyeproof"})
            self.assertTrue(all(row["exists"] and str(ROOT) in row["path"] for row in rows.values()), rows)
            tools = Path(folder, "state", "tools")
            tools.mkdir(parents=True)
            shutil.copy2(ROOT / "TOOLS" / "uabs.py", tools)
            rows = {row["name"]: row for row in app_paths.bundle_commands(shims)}
            self.assertEqual(Path(rows["uabs"]["path"]), tools / "uabs.py")
            store = os.path.join(folder, "path.json")
            Path(store).write_text(json.dumps({"user": "", "machine": "", "env": {}}), encoding="utf-8")
            report = app_paths.survey(app_paths.FileStore(store), app_paths.Machine(isolated=True), shims, versions=False,
                                      apps=(), registry={"companions": {}}, statuses={}, bundle=list(rows.values()))
            self.assertEqual(set(report["launchers"]), {"uabs", "eyeproof"})
            app_paths.write_launchers(shims, report["launchers"])
            if os.name == "nt":
                shim = os.path.join(shims, "uabs.cmd")
                done = subprocess.run('"%s" /d /s /c ""%s" nope"' % (os.environ.get("COMSPEC") or "cmd.exe", shim),
                                      capture_output=True, text=True, timeout=60, env=dict(os.environ, UABS_PYTHON=sys.executable))
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)

    def test_the_installer_copies_them_before_it_writes_the_launchers(self):
        text = (ROOT / "INSTALL-AIO.ps1").read_text(encoding="utf-8-sig")
        copied = re.search(r"foreach \(\$taskTool in @\(([^)]*)\)", text)
        self.assertIn("'uabs.py'", copied.group(1))
        launchers = text.index("app_paths.py'")
        self.assertLess(copied.start(), launchers)
        self.assertLess(text.index("scripts\\eyeproof.py"), launchers)


if __name__ == "__main__":
    unittest.main()
