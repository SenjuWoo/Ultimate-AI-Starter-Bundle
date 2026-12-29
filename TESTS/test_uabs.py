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

    def test_every_copied_tool_starts_without_the_pack(self):
        text = (ROOT / "INSTALL-AIO.ps1").read_text(encoding="utf-8-sig")
        copied = re.findall(r"'([^']+)'", re.search(r"foreach \(\$taskTool in @\(([^)]*)\)", text).group(1))
        with tempfile.TemporaryDirectory() as folder:
            tools = Path(folder) / "tools"
            tools.mkdir()
            for name in copied:
                shutil.copy2(ROOT / "TOOLS" / name, tools)
            (Path(folder) / "BUNDLED-TOOLS").mkdir()
            shutil.copy2(ROOT / "BUNDLED-TOOLS" / "COMPANIONS.json", Path(folder) / "BUNDLED-TOOLS")
            for name in sorted(set(uabs.TOOLS) - uabs.NEEDS_PACK):
                if uabs.TOOLS[name][0].endswith(".ps1") and os.name != "nt":
                    continue
                done = run(tools / "uabs.py", name, "--help", cwd=folder)
                self.assertEqual(done.returncode, 0, name + ": " + done.stderr)
                self.assertNotIn("Traceback", done.stderr, name)

    def test_an_unknown_name_is_an_error_and_never_leaves_the_folder(self):
        # Stubs, never the real installer: a broken guard would start it on the machine that runs this test.
        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / "tools"
            (tool / "sub").mkdir(parents=True)
            shutil.copy2(ROOT / "TOOLS" / "uabs.py", tool)
            for stub in (Path(folder) / "outside.py", tool / "sub" / "x.py"):
                stub.write_text("print('ran')", encoding="utf-8")
            for name in ("nope", "../outside.py", "sub/x.py"):
                self.assertEqual(run(tool / "uabs.py", name).returncode, 2, name)

    @unittest.skipUnless(os.name == "nt", "PowerShell tools")
    def test_a_powershell_tool_gets_its_arguments_and_returns_its_code(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy2(ROOT / "TOOLS" / "uabs.py", folder)
            (Path(folder) / "Set-McpProfile.ps1").write_text(
                'param([string]$Path) "got $Path $([bool](Get-Command Get-FileHash -EA SilentlyContinue))"; exit 5', encoding="utf-8")
            env = dict(os.environ, PSModulePath=r"C:\Program Files\PowerShell\7\Modules")  # as a PowerShell 7 parent leaves it
            done = subprocess.run([sys.executable, str(Path(folder) / "uabs.py"), "mcp", "-Path", "a b"],
                                  capture_output=True, text=True, timeout=120, env=env)
            self.assertEqual((done.returncode, done.stdout.strip()), (5, "got a b True"))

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
                self.assertTrue(app_paths.shims_complete(shims, report["launchers"]))
                # PowerShell hands a .cmd to cmd.exe, which would run `& ...` and redirect on `>`.
                asked = ["--expect", "ssim>=0.98", "--why", "one & echo TWO\nthree"]
                Path(shims, "probe.py").write_text("import json, sys; print(json.dumps(sys.argv[1:])); sys.exit(7)", encoding="utf-8")
                app_paths.write_launchers(shims, {"uabs": {"path": os.path.join(shims, "probe.py"), "kind": "py"}})
                line = "& uabs --expect 'ssim>=0.98' --why \"one & echo TWO`nthree\"; exit $LASTEXITCODE"
                for shell in filter(shutil.which, ("powershell", "pwsh")):
                    done = subprocess.run([shell, "-NoProfile", "-Command", line], capture_output=True, text=True, timeout=120, cwd=folder,
                                          env=dict(os.environ, PATH=shims + os.pathsep + os.environ["PATH"]))
                    self.assertEqual((done.returncode, json.loads(done.stdout)), (7, asked), shell + done.stderr)
                # UABS_PYTHON names the shared runtime; an activated venv first on PATH must not win over it.
                venv = Path(folder) / "venv"
                subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True, timeout=120)
                Path(shims, "probe.py").write_text("import sys; print(sys.prefix)", encoding="utf-8")
                env = dict(os.environ, PATH=str(venv / "Scripts") + os.pathsep + os.environ["PATH"], UABS_PYTHON=sys.executable)
                done = subprocess.run([str(Path(shims, "uabs.exe"))], capture_output=True, text=True, timeout=120, env=env)
                self.assertEqual(done.stdout.strip().lower(), sys.prefix.lower(), done.stderr)

    def test_the_installer_copies_them_before_it_writes_the_launchers(self):
        text = (ROOT / "INSTALL-AIO.ps1").read_text(encoding="utf-8-sig")
        copied = re.search(r"foreach \(\$taskTool in @\(([^)]*)\)", text)
        self.assertIn("'uabs.py'", copied.group(1))
        # A tool that is neither copied nor marked stops working once the unpacked ZIP is deleted.
        names = set(re.findall(r"'([^']+)'", copied.group(1)))
        self.assertEqual({n for n, (file, _) in uabs.TOOLS.items() if file not in names}, uabs.NEEDS_PACK)
        launchers = text.index("TOOLS\\app_paths.py'")
        self.assertLess(copied.start(), launchers)
        self.assertLess(text.index("scripts\\eyeproof.py"), launchers)


if __name__ == "__main__":
    unittest.main()
