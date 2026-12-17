"""Windows PowerShell 5.1 children get the 5.1 module folders (lesson 2026-12-15).

A 5.1 process whose PSModulePath lists the PowerShell 7 folders first (a pwsh 7
parent's environment passed on through python, or a user-scope PSModulePath that
lists them) loads the 7.x Microsoft.PowerShell.Utility and has no Get-FileHash:
Reverse THIS! verify then reported every payload failed. The companion installers
start their owner scripts through Invoke-WindowsPowerShell51, which sets the
child's PSModulePath to the three 5.1 folders; the doctor does the same inline.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALLERS = ("Install-ReverseThis.ps1", "Install-SkyrimForge.ps1")
PROBE = r"""param([string]$Script)
$ast = [Management.Automation.Language.Parser]::ParseFile($Script, [ref]$null, [ref]$null)
foreach ($name in 'Get-WinPS51ModulePath', 'Invoke-WindowsPowerShell51') {
    $fn = $ast.Find({ param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true)
    . ([scriptblock]::Create($fn.Extent.Text))
}
$probe = '[bool](Get-Command Get-FileHash -ErrorAction SilentlyContinue)'
$before = $env:PSModulePath
'plain=' + (& powershell.exe -NoProfile -Command $probe)
'helper=' + (Invoke-WindowsPowerShell51 { & powershell.exe -NoProfile -Command $probe })
'restored=' + ($env:PSModulePath -ceq $before)
"""


class WindowsPowerShell51Children(unittest.TestCase):
    def test_no_bare_powershell_exe_call_is_left_in_the_installers(self):
        for name in INSTALLERS:
            text = (ROOT / "TOOLS" / name).read_text(encoding="utf-8")
            self.assertIn("function Invoke-WindowsPowerShell51", text, name)
            bare = [line for line in text.splitlines()
                    if "& powershell.exe" in line and "Invoke-WindowsPowerShell51 {" not in line]
            self.assertEqual(bare, [], name + " still starts 5.1 with the caller's PSModulePath")
        doctor = (ROOT / "TOOLS" / "Test-Installed-State.ps1").read_text(encoding="utf-8")
        self.assertIn("-Env @{ PSModulePath = $winPs51ModulePath }", doctor)
        self.assertEqual(doctor.count("$env:PSModulePath=$winPs51ModulePath"), 2, "both inline 5.1 calls set the 5.1 folders")

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell 5.1 is a Windows program")
    def test_a_polluted_parent_still_gives_the_child_get_filehash(self):
        import shutil
        pwsh = shutil.which("pwsh")
        if not pwsh:
            self.skipTest("PowerShell 7 is not installed: nothing to pollute PSModulePath with")
        home = subprocess.run([pwsh, "-NoProfile", "-Command", "$PSHOME"], capture_output=True, text=True,
                              timeout=60).stdout.strip()
        if not os.path.isdir(os.path.join(home, "Modules")):
            self.skipTest("PowerShell 7 has no Modules folder at %r" % home)
        # The order a pwsh 7 process passes on: its own folders first, then the 5.1 ones.
        polluted = ";".join([
            os.path.join(home, "Modules"),
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "WindowsPowerShell", "Modules"),
            os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "Modules"),
        ])
        with tempfile.TemporaryDirectory() as temp:
            probe = os.path.join(temp, "probe.ps1")
            with open(probe, "w", encoding="utf-8") as handle:
                handle.write(PROBE)
            env = dict(os.environ, PSModulePath=polluted)
            for name in INSTALLERS:
                done = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", probe,
                                       "-Script", str(ROOT / "TOOLS" / name)],
                                      env=env, capture_output=True, text=True, timeout=180)
                lines = dict(line.split("=", 1) for line in done.stdout.split() if "=" in line)
                if lines.get("plain") != "False":
                    self.skipTest("the PSModulePath pollution no longer reproduces here: %r" % done.stdout)
                self.assertEqual(lines.get("helper"), "True", (name, done.stdout, done.stderr))
                self.assertEqual(lines.get("restored"), "True", (name, done.stdout))


if __name__ == "__main__":
    unittest.main(verbosity=2)
