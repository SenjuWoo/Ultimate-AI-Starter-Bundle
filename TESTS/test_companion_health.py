#!/usr/bin/env python3
"""Tests for TOOLS/check_companion_health.py (D1 companion skill drift & MCP smoke)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))

import check_companion_health as ch  # noqa: E402


GOOD_MCP_SERVER = r"""
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    mid = msg.get("id")
    method = msg.get("method")
    if method == "initialize":
        resp = {"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "fixture", "version": "1.0"}}}
    elif method == "tools/list":
        resp = {"jsonrpc": "2.0", "id": mid, "result": {"tools": [{"name": "ping", "description": "pong", "inputSchema": {"type": "object"}}]}}
    else:
        continue
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
"""

BROKEN_MCP_SERVER = "import sys; sys.stderr.write('boom\\n'); sys.exit(1)\n"


class CompanionHealthTests(unittest.TestCase):
    def test_skill_drift_detects_stale_copy_and_ignores_matching(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            forge = base / "Demo-Forge"
            src_skill = forge / "skills" / "demo-forge" / "SKILL.md"
            src_skill.parent.mkdir(parents=True)
            src_skill.write_text("---\nname: demo-forge\n---\nnew body\n", encoding="utf-8")

            claude_skills = base / "claude" / "skills"
            codex_skills = base / "codex" / "skills"
            stale = claude_skills / "demo-forge" / "SKILL.md"
            fresh = codex_skills / "demo-forge" / "SKILL.md"
            stale.parent.mkdir(parents=True)
            fresh.parent.mkdir(parents=True)
            stale.write_text("---\nname: demo-forge\n---\nold body\n", encoding="utf-8")
            fresh.write_text("---\nname: demo-forge\n---\nnew body\n", encoding="utf-8")

            # skyrim-forge is excluded because it has its own checker.
            skyrim = base / "Skyrim-Forge"
            skyrim_src = skyrim / "skills" / "skyrim-test" / "SKILL.md"
            skyrim_src.parent.mkdir(parents=True)
            skyrim_src.write_text("v2", encoding="utf-8")
            skyrim_dst = claude_skills / "skyrim-test" / "SKILL.md"
            skyrim_dst.parent.mkdir(parents=True)
            skyrim_dst.write_text("v1", encoding="utf-8")

            report = ch.run_check(
                companion_paths={"demo-forge": forge, "skyrim-forge": skyrim},
                provider_skill_dirs={"Claude": claude_skills, "Codex": codex_skills},
                skip_mcp=True,
            )
            self.assertEqual(report["companions_checked"], 1)
            self.assertEqual(len(report["skill_drift"]), 1)
            row = report["skill_drift"][0]
            self.assertEqual(row["companion"], "demo-forge")
            self.assertEqual(row["skill"], "demo-forge")
            self.assertEqual(row["provider"], "Claude")

    def test_mcp_smoke_pass_and_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            good_forge = base / "Good-Forge"
            bad_forge = base / "Bad-Forge"
            good_forge.mkdir()
            bad_forge.mkdir()
            good_srv = good_forge / "server.py"
            bad_srv = bad_forge / "server.py"
            good_srv.write_text(GOOD_MCP_SERVER, encoding="utf-8")
            bad_srv.write_text(BROKEN_MCP_SERVER, encoding="utf-8")

            cfg = base / "mcp.json"
            cfg.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "good-mcp": {"command": sys.executable, "args": [str(good_srv)]},
                            "bad-mcp": {"command": sys.executable, "args": [str(bad_srv)]},
                            "disabled-mcp": {"command": sys.executable, "args": [str(bad_srv)], "disabled": True},
                        }
                    }
                ),
                encoding="utf-8",
            )
            report = ch.run_check(
                companion_paths={"good-forge": good_forge, "bad-forge": bad_forge},
                provider_skill_dirs={},
                config_sources=[("json", "TestProvider", cfg)],
                skip_mcp=False,
                timeout=10,
            )
            by_name = {r["server"]: r for r in report["mcp_smoke"]}
            self.assertEqual(set(by_name.keys()), {"good-mcp", "bad-mcp"})
            self.assertTrue(by_name["good-mcp"]["ok"], by_name["good-mcp"])
            self.assertEqual(by_name["good-mcp"]["tool_count"], 1)
            self.assertFalse(by_name["bad-mcp"]["ok"])
            self.assertTrue(by_name["bad-mcp"]["reason"])

    def test_a_server_that_ran_out_of_time_is_asked_once_more(self) -> None:
        late, silent = "no initialize response within 25s", "initialized but never answered tools/list"
        good = {"ok": True, "tool_count": 3}
        # seconds until the answer, the answer; a server that ends at once gives the same reason as one that is late
        answers = {"busy": [(25, {"ok": False, "reason": late}), (2, good)], "slow": [(25, {"ok": False, "reason": silent}), (2, good)],
                   "dead": [(25, {"ok": False, "reason": late})] * 2, "gone": [(0.2, {"ok": False, "reason": late})],
                   "wrong": [(1, {"ok": False, "reason": "invalid initialize response"})], "fine": [(24, good)]}
        asked, clock = [], [1000.0]

        def probe(command, args, timeout):
            asked.append(command)
            seconds, answer = answers[command].pop(0)
            clock[0] += seconds
            return answer

        def smoke(*names):
            entries = [{"command": name, "args": [], "provider": "P", "server": name} for name in names]
            with mock.patch.object(ch.mcp_handshake, "probe", probe), mock.patch.object(ch.time, "monotonic", lambda: clock[0]):
                return {row["server"]: row for row in ch.smoke_test_mcps(entries, timeout=25)}
        rows = smoke("busy", "slow", "dead", "gone", "wrong", "fine")
        self.assertEqual(asked, ["busy", "slow", "dead", "gone", "wrong", "fine", "busy", "slow", "dead"])
        self.assertEqual({name: row["ok"] for name, row in rows.items()},
                         {"busy": True, "slow": True, "dead": False, "gone": False, "wrong": False, "fine": True})
        self.assertEqual((rows["busy"]["tool_count"], rows["dead"]["reason"]), (3, late))
        # The doctor waits 300 seconds for the whole list, so late servers are not asked again near its end.
        names, asked[:] = ["late%d" % number for number in range(9)], []
        answers.update({name: [(25, {"ok": False, "reason": late})] * 2 for name in names})
        smoke(*names)
        self.assertEqual(asked, names)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CompanionHealthTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
