#!/usr/bin/env python3
"""A repeat install must not rewrite a Hermes config that already holds its hooks.

Two writers share every Hermes config.yaml: ponytail_auto.wire_hermes_script (the
Ponytail and task-router pre_llm_call hooks) and hermes_wire.py (the gates). They
dumped lists with different indentation and compared bytes, so each undid the
other's layout and every install wrote, and backed up, every config. These tests
run the install's wiring order twice in a sandbox config and require the second
pass to change no byte, no mtime and no backup; a real change must keep the
file's own list indentation; and an approval Hermes stamped with microseconds is
the same approval, not a stale one.
"""
from __future__ import annotations

import builtins
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "TOOLS" / "hooks"
sys.path.insert(0, str(HOOKS))

try:
    import ruamel.yaml  # noqa: F401
    import yaml as real_yaml
except ImportError:  # pragma: no cover - the pack's own Python ships both
    real_yaml = None

import hermes_wire  # noqa: E402
import ponytail_auto  # noqa: E402

ROUTER = HOOKS / "task_router_hook.py"
PONYTAIL = HOOKS / "ponytail_auto.py"

HERMES_STYLE = (
    "# personal comment\n"
    "model:\n"
    "  default: keep-me\n"
    "toolsets:\n"
    "  - hermes-cli\n"
    "  - web\n"
    "hooks:\n"
    "  pre_llm_call:\n"
    "    - command: other-tool\n"
    "      timeout: 5\n"
)

FLAT_STYLE = (
    "model:\n"
    "  default: keep-me\n"
    "toolsets:\n"
    "- hermes-cli\n"
    "- web\n"
    "hooks:\n"
    "  pre_llm_call:\n"
    "  - command: other-tool\n"
    "    timeout: 5\n"
)


class _HermesYaml:
    """What Hermes's own interpreter exposes: ruamel round-trip at (2, 4, 2)."""

    def roundtrip_yaml(self):
        from ruamel.yaml import YAML
        editor = YAML(typ="rt")
        editor.width = 2**31 - 1
        editor.preserve_quotes = True
        editor.allow_unicode = True
        editor.default_flow_style = False
        editor.indent(mapping=2, sequence=4, offset=2)
        return editor

    def safe_load(self, stream):
        return real_yaml.safe_load(stream)


@contextlib.contextmanager
def hermes_interpreter():
    """Run hermes_wire.main as it runs under Hermes: no PyYAML, hermes_yaml present."""
    real_import = builtins.__import__

    def block_pyyaml(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "yaml" or (isinstance(name, str) and name.startswith("yaml.")):
            raise ModuleNotFoundError("No module named 'yaml'")
        return real_import(name, globals, locals, fromlist, level)

    sys.modules["hermes_yaml"] = _HermesYaml()
    builtins.__import__ = block_pyyaml
    try:
        yield
    finally:
        builtins.__import__ = real_import
        sys.modules.pop("hermes_yaml", None)


@unittest.skipIf(real_yaml is None, "ruamel.yaml and PyYAML are required")
class HermesConfigNoOpTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="uabs-hermes-noop-")
        self.home = Path(self._tmp.name)
        self.cfg = self.home / "config.yaml"
        self.gates = self.home / "gates"
        self.gates.mkdir()
        self.dispatcher = self.gates / "pre_tool_hook.py"
        self.stop_gate = self.gates / "completeness_gate.py"
        for script in (self.dispatcher, self.stop_gate):
            script.write_text("pass\n", encoding="utf-8")
        self._env = patch.dict(os.environ, {"HERMES_HOME": str(self.home)})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def wire_gate(self, *argv: str) -> None:
        args = [hermes_wire.__file__, "unused-hermes", sys.executable, *argv, "--config", str(self.cfg)]
        with hermes_interpreter(), patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()) as out:
            code = hermes_wire.main()
        self.assertEqual(code, 0, out.getvalue())

    def install_pass(self) -> None:
        """The installer's order: Ponytail and router hooks, then the gate batch."""
        ponytail_auto.wire_hermes_script(PONYTAIL, enable=True, config=self.cfg)
        ponytail_auto.wire_hermes_script(ROUTER, enable=True, config=self.cfg)
        self.wire_gate(str(self.dispatcher), "--all-tools", "--pre-only", "--approve")
        self.wire_gate(str(self.stop_gate), "--stop-only", "--approve")

    def state(self):
        files = sorted(p.name for p in self.home.iterdir() if p.is_file())
        return {name: ((self.home / name).read_bytes(), (self.home / name).stat().st_mtime_ns) for name in files}

    def test_second_install_pass_writes_nothing(self):
        self.cfg.write_text(HERMES_STYLE, encoding="utf-8")
        self.install_pass()
        first = self.state()
        self.install_pass()
        second = self.state()
        self.assertEqual(sorted(first), sorted(second), "a repeat pass created or removed a file (a backup?)")
        for name in first:
            self.assertEqual(first[name], second[name], name + " was rewritten by a pass that changed nothing")
        loaded = real_yaml.safe_load(self.cfg.read_text(encoding="utf-8"))
        hooks = loaded["hooks"]
        self.assertEqual(hooks["pre_llm_call"][0]["command"], "other-tool", "a personal hook moved or vanished")
        self.assertEqual(sum("task_router_hook.py" in e["command"] for e in hooks["pre_llm_call"]), 1)
        self.assertEqual(sum("ponytail_auto.py" in e["command"] for e in hooks["pre_llm_call"]), 1)
        self.assertEqual(len(hooks["pre_tool_call"]), 1)
        self.assertEqual(len(hooks["pre_verify"]), 1)
        self.assertIn("# personal comment", self.cfg.read_text(encoding="utf-8"))

    def test_real_change_keeps_the_files_list_indentation(self):
        self.cfg.write_text(FLAT_STYLE, encoding="utf-8")
        ponytail_auto.wire_hermes_script(ROUTER, enable=True, config=self.cfg)
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("\n- hermes-cli\n", text, "ponytail re-indented an untouched list")
        self.assertIn("\n  - command: other-tool\n", text)
        self.wire_gate(str(self.stop_gate), "--stop-only", "--approve")
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("\n- hermes-cli\n", text, "hermes_wire re-indented an untouched list")
        self.assertIn("\n  - command: other-tool\n", text)

    def test_microsecond_approval_is_current(self):
        self.cfg.write_text(HERMES_STYLE, encoding="utf-8")
        ponytail_auto.wire_hermes_script(ROUTER, enable=True, config=self.cfg)
        allowlist = self.home / "shell-hooks-allowlist.json"
        data = json.loads(allowlist.read_text(encoding="utf-8"))
        mtime = datetime.fromtimestamp(ROUTER.stat().st_mtime, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        for approval in data["approvals"]:
            approval["script_mtime_at_approval"] = mtime  # how Hermes itself records it
        allowlist.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        before = self.state()
        ponytail_auto.wire_hermes_script(ROUTER, enable=True, config=self.cfg)
        self.assertEqual(before, self.state(), "Hermes's microsecond stamp was treated as stale")


class ClaudeSettingsNoOpTests(unittest.TestCase):
    """Claude's settings.json has the same two-writer shape: Ponytail and the task
    router share UserPromptSubmit, the agent route and the gate dispatcher share
    PreToolUse. Each used to strip its own entry and re-append it, so the two
    swapped places, and settings.json was rewritten and backed up on every install."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="uabs-claude-noop-")
        self.home = Path(self._tmp.name)
        self.settings = self.home / "settings.json"
        import agent_route_hook
        self.route = agent_route_hook

    def tearDown(self):
        self._tmp.cleanup()

    def state(self):
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(self.home.iterdir()) if p.is_file()}

    def install_pass(self):
        ponytail_auto.wire_claude_script(PONYTAIL, enable=True, settings=self.settings)
        ponytail_auto.wire_claude_script(ROUTER, enable=True, settings=self.settings)
        self.route.wire_claude(enable=True, settings=self.settings)

    def test_second_pass_writes_nothing(self):
        self.settings.write_text(json.dumps({
            "model": "keep-me",
            "hooks": {
                "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "personal-prompt"}]}],
                "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "personal-gate"}]}],
            },
        }, indent=2) + "\n", encoding="utf-8")
        self.install_pass()
        first = self.state()
        self.install_pass()
        self.assertEqual(first, self.state(), "a repeat pass rewrote settings.json or left a backup")
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        prompt = [h["command"] for g in data["hooks"]["UserPromptSubmit"] for h in g["hooks"]]
        self.assertEqual(prompt[0], "personal-prompt")
        self.assertEqual(sum("ponytail_auto.py" in c for c in prompt), 1)
        self.assertEqual(sum("task_router_hook.py" in c for c in prompt), 1)
        self.assertEqual(data["model"], "keep-me")

    def test_existing_order_is_kept(self):
        """A config where the router sits before Ponytail stays that way."""
        ponytail_auto.wire_claude_script(ROUTER, enable=True, settings=self.settings)
        ponytail_auto.wire_claude_script(PONYTAIL, enable=True, settings=self.settings)
        before = self.state()
        ponytail_auto.wire_claude_script(PONYTAIL, enable=True, settings=self.settings)
        ponytail_auto.wire_claude_script(ROUTER, enable=True, settings=self.settings)
        self.assertEqual(before, self.state())

    def test_gate_merge_keeps_the_agent_route_in_front(self):
        """Install-Completeness-Gate's Merge-ProviderHookDocument, run for real."""
        import shutil
        import subprocess
        shell = shutil.which("powershell") or shutil.which("pwsh")
        if not shell:
            self.skipTest("PowerShell not available")
        installer = ROOT / "TOOLS" / "Install-Completeness-Gate.ps1"
        script = self.home / "merge.ps1"
        script.write_text(r"""
$ErrorActionPreference = 'Stop'
$ast = [System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$null, [ref]$null)
foreach ($name in @('Test-BundleHookCommand', 'Merge-ProviderHookDocument')) {
  $node = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true)
  if (-not $node) { throw "missing $name" }
  . ([scriptblock]::Create($node.Extent.Text))
}
$common = [System.Management.Automation.Language.Parser]::ParseFile($args[2], [ref]$null, [ref]$null)
$node = $common.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Get-UabsHookHandlerText' }, $true)
. ([scriptblock]::Create($node.Extent.Text))
function Test-BundleHookCommand([string]$Command) { return ($Command -like '*pre_tool_hook.py*') }
$block = [ordered]@{
  PreToolUse = @([ordered]@{ matcher = 'Bash'; hooks = @([ordered]@{ type = 'command'; command = '"py" "pre_tool_hook.py" --pre'; timeout = 15 }) })
  PostToolUse = @(); Stop = @()
}
$doc = [IO.File]::ReadAllText($args[1]) | ConvertFrom-Json
$before = $doc | ConvertTo-Json -Depth 32
Merge-ProviderHookDocument -Document $doc -NewBlock $block
$after = $doc | ConvertTo-Json -Depth 32
if ($after -ceq $before) { 'SAME' } else { 'CHANGED' }
($doc.hooks.PreToolUse | ForEach-Object { $_.matcher }) -join ','
""", encoding="utf-8")
        doc = {"hooks": {"PreToolUse": [
            {"matcher": "Agent|Task", "hooks": [{"type": "command", "command": "agent_route_hook.py hook", "timeout": 10}]},
            {"matcher": "Bash", "hooks": [{"type": "command", "command": '"py" "pre_tool_hook.py" --pre', "timeout": 15}]},
            {"matcher": "Write", "hooks": [{"type": "command", "command": "personal", "timeout": 5}]},
        ]}}
        target = self.home / "doc.json"
        target.write_text(json.dumps(doc), encoding="utf-8")
        out = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), str(installer), str(target),
                              str(ROOT / "TOOLS" / "UABS-Common.ps1")],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        lines = out.stdout.split()
        self.assertEqual(lines[0], "SAME", "the gate merge moved its own group: " + out.stdout)
        self.assertEqual(lines[1], "Agent|Task,Bash,Write")


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    if result.wasSuccessful():
        print("HERMES CONFIG NO-OP TESTS: PASS")
    sys.exit(0 if result.wasSuccessful() else 1)
