#!/usr/bin/env python3
"""Clean-sandbox end-to-end smoke test (zero mutations to real user homes)."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "TOOLS"
sys.path.insert(0, str(TOOLS))

import context_budget  # noqa: E402
import sync_skills  # noqa: E402


class CleanInstallSmokeTests(unittest.TestCase):
    def test_clean_sandbox_wiring_is_idempotent_and_reversible(self) -> None:
        canonical = ROOT / "_CANONICAL-SKILLS"
        expected_count = sum(1 for p in canonical.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
        self.assertGreater(expected_count, 60)  # truncation guard; the documented count is pinned by the release contract

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            local = home / "AppData" / "Local"
            roaming = home / "AppData" / "Roaming"
            state_root = local / "Ultimate-AI-Starter-Bundle"
            codex_home = home / ".codex"
            codex_skills = home / ".agents" / "skills"
            claude_home = home / ".claude"
            claude_skills = claude_home / "skills"
            gemini_cfg = home / ".gemini" / "config"
            hermes_home = local / "hermes"

            for d in (state_root, codex_home, codex_skills, claude_home, claude_skills, gemini_cfg, hermes_home):
                d.mkdir(parents=True, exist_ok=True)
            (claude_home / "settings.json").write_text("{}\n", encoding="utf-8")
            (codex_home / "config.toml").write_text(
                'model = "gpt-5.4"\n\n[plugins."ponytail@ponytail"]\nenabled = true\n',
                encoding="utf-8",
            )
            (hermes_home / "config.yaml").write_text("model: openrouter/auto\n", encoding="utf-8")

            env = os.environ.copy()
            env["USERPROFILE"] = str(home)
            env["HOME"] = str(home)
            env["LOCALAPPDATA"] = str(local)
            env["APPDATA"] = str(roaming)
            env["CODEX_HOME"] = str(codex_home)
            env["CLAUDE_CONFIG_DIR"] = str(claude_home)
            env["HERMES_HOME"] = str(hermes_home)

            # 1. Parallel skill sync to Codex root, then idempotent rerun + verify-doctor
            cache_file = home / "source-cache.json"
            sync_skills.sync_provider_skills(
                src_root=str(canonical),
                to_dir=str(codex_skills),
                provider="Codex",
                state_root=str(state_root),
                exclude_names=[],
                external_names=[],
                source_cache_path=str(cache_file),
            )
            # Run from a detached tools directory, using the actual installer copy list.
            installer = (ROOT / "INSTALL-AIO.ps1").read_text(encoding="utf-8-sig")
            copy_list = re.search(r"foreach \(\$taskTool in @\((.*?)\)\)", installer, re.S)
            self.assertIsNotNone(copy_list)
            installed = state_root / "tools"
            installed.mkdir(exist_ok=True)
            for name in re.findall(r"'([\w.-]+\.py)'", copy_list[1]):
                shutil.copyfile(TOOLS / name, installed / name)
            route = subprocess.run(
                [sys.executable, str(installed / "task_route.py"), "--brief", "--provider", "codex", "--stdin"],
                cwd=home, env=env, input=b"review a PDF and check a spreadsheet", capture_output=True,
                check=True, timeout=30)
            brief = json.loads(route.stdout)
            self.assertEqual(brief["skills"], ["capability-profiles"])
            self.assertEqual(set(brief["checks"]), {"table", "document"})
            self.assertTrue(all(brief["checks"].values()))
            handoff = subprocess.run([sys.executable, str(installed / "task_state.py"), "handoff", "--json"],
                                     cwd=home, env=env, capture_output=True, timeout=30)
            self.assertEqual(handoff.returncode, 2)
            self.assertEqual(json.loads(handoff.stdout)["verdict"], "missing_plan")

            # Simulate an external domain skill (e.g. Skyrim sub-skill) in Codex skills root
            (codex_skills / "skyrim-nif").mkdir(exist_ok=True)
            (codex_skills / "skyrim-nif" / "SKILL.md").write_text("---\nname: skyrim-nif\ndescription: NIF helper\n---\n", encoding="utf-8")

            doc = sync_skills.verify_doctor(
                source_dir=str(canonical),
                dest_dir=str(codex_skills),
                provider="Codex",
                state_root=str(state_root),
                pony_off=False,
                native_deduped=set(),
                builtin_deduped=set(),
                skyrim_pack_skills=set(),
            )
            self.assertEqual(doc["errors"], [])
            self.assertEqual(doc["verified"], expected_count)

            # 2. Skill scope for Codex writes valid TOML, protects adult skills, and --undo cleanly reverses it
            scope = subprocess.run(
                [sys.executable, str(TOOLS / "skill_scope.py"), "--fix", "--provider", "codex"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(scope.returncode, 0, scope.stderr or scope.stdout)
            parsed = tomllib.loads((codex_home / "config.toml").read_text(encoding="utf-8"))
            disabled = [row["name"] for row in parsed.get("skills", {}).get("config", []) if row.get("enabled") is False]
            self.assertEqual(disabled, [], "Codex loses a skill for good: it cannot load a disabled one by name")

            undo = subprocess.run(
                [sys.executable, str(TOOLS / "skill_scope.py"), "--undo", "--provider", "codex"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(undo.returncode, 0, undo.stderr or undo.stdout)
            parsed_after = tomllib.loads((codex_home / "config.toml").read_text(encoding="utf-8"))
            self.assertEqual(parsed_after.get("skills", {}).get("config", []), [])

            # 3. Ponytail init + off toggle keeps valid TOML
            pony = subprocess.run(
                [sys.executable, str(TOOLS / "ponytail_mode.py"), "off", "--apply"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(pony.returncode, 0, pony.stderr or pony.stdout)
            parsed_pony = tomllib.loads((codex_home / "config.toml").read_text(encoding="utf-8"))
            self.assertFalse(parsed_pony["plugins"]["ponytail@ponytail"]["enabled"])

            # 4. Antigravity PreToolUse & PostToolUse camelCase payloads return strict JSON
            pre = subprocess.run(
                [sys.executable, str(TOOLS / "hooks" / "pre_tool_hook.py"), "--pre"],
                input=json.dumps({"toolCall": {"name": "run_command", "arguments": {"CommandLine": "echo hello"}}}),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(pre.returncode, 0, pre.stderr)
            # An Antigravity before 1.5.30 blocks the tool when a PreToolUse reply names no decision.
            self.assertEqual(json.loads(pre.stdout), {"decision": "allow"})

            post = subprocess.run(
                [sys.executable, str(TOOLS / "hooks" / "post_tool_hook.py"), "--post"],
                input=json.dumps({"toolCall": {"name": "read_file", "arguments": {}}}),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(post.returncode, 0, post.stderr)
            self.assertEqual(json.loads(post.stdout), {})

            # 5. All six provider instruction surfaces stay under their byte budgets
            self.assertTrue(context_budget.check_repo(ROOT)["ok"])


if __name__ == "__main__":
    unittest.main()
