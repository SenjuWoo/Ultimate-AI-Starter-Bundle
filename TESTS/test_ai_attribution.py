"""Visible AI-attribution stripper: fixture checks for the shipped filter."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("strip_ai", ROOT / "TOOLS" / "Strip-AI-Attribution.py")
assert SPEC and SPEC.loader
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def test_strips_known_visible_lines_and_keeps_body_text() -> None:
    sample = (
        "# Project\n\n"
        "Generated with [Claude Code](https://claude.ai/code)\n\n"
        "Co-authored-by: Claude <noreply@anthropic.com>\n"
        "Real text about AI-generated textures stays.\n"
    )
    out, n = MOD.strip_text(sample)
    assert n == 2
    assert "Claude Code" not in out
    assert "Co-authored-by" not in out
    assert "Real text about AI-generated textures stays." in out


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pre_tool_guard_blocks_ai_trailers_only() -> None:
    gate = _load("completeness_gate_attr", "TOOLS/hooks/completeness_gate.py")
    here = Path.cwd()
    bad = 'git commit -m "fix\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"'
    footer = 'gh pr create --body "x\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)"'
    human = 'git commit -m "fix\n\nCo-authored-by: Jane Dev <jane@example.com>"'
    assert gate.attribution_decision(bad, here), "AI co-author trailer in a commit was not denied"
    assert gate.attribution_decision(footer, here), "AI footer in a PR body was not denied"
    assert gate.attribution_decision(human, here) is None, "a human co-author was denied"
    assert gate.attribution_decision('echo "Co-Authored-By: Claude"', here) is None, "a non-commit command was denied"
    for needle in (b"uthored", b"enerated"):
        assert needle in gate._NEEDLES, "completeness_gate prefilter drops attribution payloads"


def test_settings_and_hermes_approval_selftests() -> None:
    assert _load("claude_settings_defaults", "TOOLS/claude_settings_defaults.py").selftest() == 0
    assert _load("hermes_approvals", "TOOLS/hooks/hermes_approvals.py").selftest() == 0


if __name__ == "__main__":
    test_strips_known_visible_lines_and_keeps_body_text()
    test_pre_tool_guard_blocks_ai_trailers_only()
    test_settings_and_hermes_approval_selftests()
    print("ai attribution tests: PASS")
