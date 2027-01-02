"""INSTRUCTION-FILES/ is the exact text the installer wires, and it ships.

Runs standalone (`python TESTS/test_instruction_files.py`) and under pytest.

- `TOOLS/build_instruction_files.py --check` passes (nothing stale or extra);
- no file carries a marker comment;
- each app file equals, byte for byte, what the installer's own writers
  (TOOLS/UABS-Common.ps1, in install order) write into an empty instruction
  file in an isolated temp home;
- the folder is product, so the release archive carries it
  (TOOLS/build_release.py product rules).
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "TOOLS"))

import build_instruction_files as bif  # noqa: E402
import build_release  # noqa: E402

OUT = ROOT / bif.OUT

# The installer's writers, in its order: agent-team block (Claude, Codex), then
# the SOUL + AIO preamble (Antigravity with its byte cap and the overflow
# skill file). No personal profile: INSTRUCTION-FILES carries none.
WIRE = r"""
param([string]$PackRoot, [string]$Work)
$ErrorActionPreference = 'Stop'
$env:LOCALAPPDATA = Join-Path $Work 'local'
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
function Write-UabsOk([string]$m) { }
$soul = Join-Path $PackRoot '2-PREAMBLES\SOUL.md'
$aio = Join-Path $PackRoot '0-NATIVE-REASONING\AIO-INSTRUCTION.md'
$catalog = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json
foreach ($app in 'Claude', 'Codex', 'Grok', 'GrokBot', 'Kimi', 'Antigravity', 'Hermes') {
  $dir = Join-Path $Work $app
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  $file = Join-Path $dir 'instructions.md'
  if ($app -eq 'Claude') { [void](Update-UabsClaudeAgentTeam -Path $file -Text ([IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\claude-team\AGENT-TEAM.md')))) }
  if ($app -eq 'Codex') { [void](Update-UabsCodexAgentTeam -Path $file -Text ([IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\codex-team\AGENT-TEAM.md')))) }
  $cap = [int]$catalog.providers.$app.instructions_max_bytes
  if ($cap -gt 0) { Install-UabsPreambleBlock -Path $file -SoulFile $soul -AioFile $aio -MaxBytes $cap -OverflowPath (Join-Path $dir 'overflow.md') }
  else { Install-UabsPreambleBlock -Path $file -SoulFile $soul -AioFile $aio }
}
"""


class InstructionFiles(unittest.TestCase):
    def test_check_passes(self):
        run = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "build_instruction_files.py"), "--check"],
                             cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("INSTRUCTION FILES: PASS", run.stdout)

    def test_check_names_a_stale_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("2-PREAMBLES/SOUL.md", "0-NATIVE-REASONING/AIO-INSTRUCTION.md", "BUNDLED-TOOLS/CATALOG.json",
                        "BUNDLED-TOOLS/claude-team/AGENT-TEAM.md", "BUNDLED-TOOLS/codex-team/AGENT-TEAM.md"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, root / rel)
            shutil.copytree(OUT, root / bif.OUT)
            (root / bif.OUT / "Kimi-AGENTS.md").write_bytes(b"stale\r\n")
            run = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "build_instruction_files.py"), "--check",
                                  "--root", str(root)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1, run.stdout)
            self.assertIn("STALE INSTRUCTION-FILES/Kimi-AGENTS.md", run.stdout)

    def test_no_marker_comment(self):
        for path in sorted(OUT.iterdir()):
            self.assertNotIn(b"<!--", path.read_bytes(), path.name)

    def test_files_are_what_the_installer_writers_write(self):
        if os.name != "nt" or not shutil.which("powershell.exe"):
            self.skipTest("the installer writers need Windows PowerShell")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "wire.ps1"
            script.write_text(WIRE, encoding="utf-8")
            work = Path(tmp) / "home"
            run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                  "-File", str(script), "-PackRoot", str(ROOT), "-Work", str(work)],
                                 capture_output=True, text=True, timeout=300)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            for row in bif.apps(ROOT):
                wired = (work / row["app"] / "instructions.md").read_bytes()
                shipped = (OUT / row["out"]).read_bytes()
                # The installer writes CRLF; the shipped copy is stored as git
                # checks it out (LF). Same text, so compare with CRLF folded.
                self.assertNotIn(b"\n", wired.replace(b"\r\n", b""), "%s: installer wrote a bare LF" % row["out"])
                self.assertEqual(shipped.replace(b"\r\n", b"\n"), wired.replace(b"\r\n", b"\n"),
                                 "%s differs from what the installer writes" % row["out"])
                self.assertEqual(bif.render(ROOT)[row["out"]], wired, "%s: render() is not the installed bytes" % row["out"])

    def test_the_folder_ships_in_the_release(self):
        names = sorted(p.name for p in OUT.iterdir() if p.is_file())
        self.assertEqual(names, sorted(bif.render(ROOT)))
        for name in names:
            rel = Path(bif.OUT) / name
            self.assertTrue(build_release.product_path(rel) and not build_release.excluded(rel), rel.as_posix())
        heads = sorted((ROOT / "1-TAILORED-PROVIDER-TREES" / "RETIRED-STARTER-HEADS").glob("*.txt"))
        self.assertTrue(heads, "the retired starter heads the uninstaller recognises are missing")
        for head in heads:
            rel = head.relative_to(ROOT)
            self.assertTrue(build_release.product_path(rel) and not build_release.excluded(rel), rel.as_posix())


if __name__ == "__main__":
    unittest.main(verbosity=2)
