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


def test_a_push_is_judged_in_the_repository_it_publishes() -> None:
    import subprocess
    import tempfile
    gate = _load("completeness_gate_attr3", "TOOLS/hooks/completeness_gate.py")
    with tempfile.TemporaryDirectory() as raw:
        marked, clean = Path(raw) / "my marked", Path(raw) / "clean"
        for repo, body in ((marked, "x\n\nCo-Authored-By: Claude <noreply@anthropic.com>"), (clean, "x")):
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=",
                            "commit", "-q", "--allow-empty", "--no-verify", "-m", body], check=True)
        for command in ("git push", f'git -C "{clean}" commit -m a && git push', "bash <<'EOF'\nset -e\ngit push\nEOF",
                        "sudo bash <<'EOF'\ngit push\nEOF", "cat <<'EOF' | tee x | bash\ngit push\nEOF",
                        "pwsh -Command @'\ngit push\n'@", "@'\ngit push\n'@ | iex"):
            assert gate.attribution_decision(command, marked), command
        for command in (f'git -c a.b=c -C "{marked}" push', f'git --no-pager -C "{marked}" push', f'cd "{marked}"\ngit push',
                        f'cd "{marked}" || exit 1; git push', f'set -e\ncd "{marked}" 2>/dev/null && git push', f'(cd "{marked}" && git push)',
                        f"Set-Location -LiteralPath '{marked}'; git push", f'git -C "{marked.parent}" -C "{marked.name}" push'):
            assert gate.attribution_decision(command, clean), command
        assert gate.acting_repo(f'(cd "{marked}" && ls) && git push', clean, "PUSH", "Bash").samefile(clean), "a closed group kept its cd"
        # A folder the command does not show is not judged, least of all by the folder the chat sits in.
        for command in ('cd "$(mktemp -d)" && git push', f'$F = Get-Item "{clean}"; cd $F.FullName; git push'):
            assert gate.attribution_decision(command, marked) is None, command
        payload = {"tool_name": "PowerShell", "tool_input": {"command": f'cd "{marked}\\"; git add "README.md"; git push'}}
        assert gate.pre_decision(payload, clean), "a quoted folder that ends in a backslash hid the folder change"
        for command in ("cat > notes <<'EOF'\nthen git push\nEOF", "git commit -m @'\nthen git push\n'@", "git status"):
            assert gate.attribution_decision(command, marked) is None, command


def test_hooks_stay_fast_on_ordinary_git_options() -> None:
    """A nested quantifier once took 20 s on these. The regex holds the GIL, so only a process timeout sees it."""
    import json
    import subprocess
    import sys
    import tempfile
    for command in ("git -c user.name=t -c user.email=t@example.invalid commit -m x",
                    "git -c credential.helper=/usr/local/bin/helper fetch origin release", "git " + "--ab=c " * 4000 + "publish",
                    "git commit <<EOF\n" + "a1=1;" * 8000 + "\n" * 20000 + "EOF", "git push " + "<< x | " * 7000,
                    "git push\n" + "std::cout << value << std::endl;\n" * 1500, "git commit -m x\n" + "a=1\n" * 12000):
        # Not a repository: inside one, the commit case also hashes the whole tree.
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": tempfile.gettempdir()})
        for hook, mode in (("completeness_gate.py", "--pre"), ("post_tool_hook.py", "--post"), ("pre_tool_hook.py", "--pre")):
            subprocess.run([sys.executable, str(ROOT / "TOOLS" / "hooks" / hook), mode], input=payload, text=True,
                           capture_output=True, timeout=8)


def test_message_files_and_session_links_are_caught() -> None:
    import tempfile
    gate = _load("completeness_gate_attr2", "TOOLS/hooks/completeness_gate.py")
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw)
        (work / "msg.txt").write_text("fix\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n", encoding="utf-8")
        (work / "clean.txt").write_text("fix\n\nbody\n", encoding="utf-8")
        assert gate.attribution_decision("git commit -F msg.txt", work), "a trailer in a -F message file was not denied"
        assert gate.attribution_decision('gh pr create --title x --body-file "msg.txt"', work), "--body-file was not read"
        assert gate.attribution_decision("git commit --file=msg.txt", work), "--file= was not read"
        assert gate.attribution_decision("git commit -F clean.txt", work) is None, "a clean message file was denied"
        assert gate.attribution_decision("git commit -F missing.txt", work) is None, "a missing file must stay silent"
    link = 'git commit -m "fix\n\nhttps://claude.ai/code/session_01ABC"'
    assert gate.attribution_decision(link, Path.cwd()), "a session link line was not denied"
    cursor = 'git commit -m "fix\n\nCo-authored-by: Cursor <cursoragent@cursor.com>"'
    assert gate.attribution_decision(cursor, Path.cwd()), "another tool's co-author trailer was not denied"
    for needle in (b"commit", b"gh pr"):
        assert needle in gate._NEEDLES, "a commit that passes its message by file never reaches the gate"


def test_without_its_folder_reader_the_gate_says_so() -> None:
    import json
    import shutil
    import subprocess
    import sys
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw:
        hooks, work = Path(raw) / "hooks", Path(raw) / "work"
        work.mkdir()
        shutil.copytree(ROOT / "TOOLS" / "hooks", hooks, ignore=shutil.ignore_patterns("shell_walk.py", "__pycache__"))
        (work / "msg.txt").write_text("fix\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n", encoding="utf-8")

        def ask(command: str):
            payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(work)})
            return subprocess.run([sys.executable, str(hooks / "completeness_gate.py"), "--pre"], input=payload.encode("utf-8"),
                                  capture_output=True, cwd=work)

        whole = ask('git commit -F "' + (work / "msg.txt").as_posix() + '"')
        assert b'"deny"' in whole.stdout, "a message file with its whole path needs no folder"
        for done in (whole, ask("git push")):
            assert done.returncode == 0 and done.stderr.count(b"shell_walk.py") == 1, done.stderr
        assert not ask("git status").stderr, "a command without a check says nothing"


def test_push_check_reads_utf8_and_git_options() -> None:
    """Git prints UTF-8 whatever the console code page, and `git -C dir push` is a push too."""
    import json
    import os
    import subprocess
    import sys
    import tempfile
    hook = ROOT / "TOOLS" / "hooks" / "completeness_gate.py"
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw:
        repo, other = Path(raw) / "repo", Path(raw) / "other"
        other.mkdir()

        def git(*args: str, **kw) -> None:
            subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env, **kw)

        def denied(command: str, cwd: Path) -> bool:
            payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)})
            out = subprocess.run([sys.executable, str(hook), "--pre"], input=payload.encode(), capture_output=True, env=env)
            return b'"deny"' in out.stdout

        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True, env=env)
        for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
            git("config", key, value)
        # The right double quote ends in byte 0x9D, which cp1252 cannot decode.
        message = "fix the \u201cmap\u201d\n\n\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)\n"
        git("commit", "-q", "--allow-empty", "--no-verify", "-F", "-", input=message.encode("utf-8"))
        assert denied("git push", repo), "a footer after non-ASCII text passed the push check"
        assert denied(f'git -C "{repo.as_posix()}" push', other), "git -C <dir> push was not checked"
        assert denied("git -c push.default=current push origin HEAD", repo), "git -c k=v push was not checked"
        assert not denied("cat > notes.md <<'EOF'\nthen run git push\nEOF", repo), "text about a push is not a push"


def test_one_tool_list_everywhere() -> None:
    gate = _load("completeness_gate_attr3", "TOOLS/hooks/completeness_gate.py")
    assert gate._AI == MOD.AI, "the hook and Strip-AI-Attribution.py name different tools"
    assert gate.COAUTHOR == MOD.COAUTHOR, "the hook and Strip-AI-Attribution.py read credit trailers differently"
    kept = "x\n\nCo-authored-by: Devin Carter <devin.carter@example.com>\nCo-authored-by: Jane Doe <jane@devinsoft.com>\n"
    assert MOD.strip_text(kept) == (kept, 0), "a person who shares a tool's name is not attribution"
    assert MOD.strip_text("x\n\nCo-authored-by: Claude Opus 4.5 <noreply@anthropic.com>\n")[1] == 1
    # Inside a shell command the trailer is followed by the rest of the command.
    for tail in ('" && git push', '" -m "more"', '" --no-verify', '" ; git push', "\"\r\n"):
        command = 'git commit -m "fix\n\nCo-authored-by: Claude Code' + tail
        assert gate.ATTRIBUTION.search(command), "a trailer is missed when command text follows it: %r" % tail
    human = 'git commit -m "fix\n\nCo-authored-by: Devin Carter <devin.carter@example.com>" && git push'
    assert not gate.ATTRIBUTION.search(human), "a human co-author inside a command is not attribution"
    out, n = MOD.strip_text("x\n\nhttps://claude.ai/code/session_01ABC\nSee https://claude.ai/code/docs for more.\n")
    assert n == 1 and "for more" in out, "only a bare session-link line is attribution"


def test_git_level_guard() -> None:
    import json
    guard = _load("attribution_guard", "TOOLS/hooks/attribution_guard.py")
    assert guard.selftest() == 0
    for name in ("commit-msg", "pre-push"):
        body = (ROOT / ".githooks" / name).read_bytes()
        assert b"attribution_guard.py" in body and b"\r" not in body, f".githooks/{name} must call the guard, LF only"
    for rel in (".claude/settings.json", "PROJECT-TEMPLATE/.claude/settings.json"):
        attr = json.loads((ROOT / rel).read_text(encoding="utf-8"))["attribution"]
        assert attr == {"commit": "", "pr": "", "sessionUrl": False}, f"{rel} must keep host attribution off"
    installer = (ROOT / "TOOLS" / "Install-Completeness-Gate.ps1").read_text(encoding="utf-8-sig")
    assert "attribution_guard.py" in installer, "the guard is not installed beside the gates"


def test_trailer_and_model_name_rules_say_one_thing() -> None:
    native = ROOT / "0-NATIVE-REASONING"
    texts = {path.name: path.read_text(encoding="utf-8-sig") for path in native.glob("AIO-INSTRUCTION*.md")}
    # The web variants have no commits to sign and carry no such rule; every
    # variant that does state one must state the same one.
    stating = {name: text for name, text in texts.items() if "model names" in text.lower()}
    assert "AIO-INSTRUCTION.md" in stating and len(stating) >= 2, "the full and compact contracts state the rule"
    for name, text in stating.items():
        assert "only in provenance records (QUALITY.md, lesson Agent lines)" in text, f"{name}: model-name rule drifted"
        assert "as credit" in text, f"{name}: the rule is about authorship credit, not routing tables"


def test_settings_and_hermes_approval_selftests() -> None:
    assert _load("claude_settings_defaults", "TOOLS/claude_settings_defaults.py").selftest() == 0
    assert _load("hermes_approvals", "TOOLS/hooks/hermes_approvals.py").selftest() == 0


def test_other_apps_instruction_files_are_excluded_from_claude() -> None:
    """A session with another app's home as an added folder loaded that app's AGENTS.md on top of CLAUDE.md."""
    import contextlib
    import io
    import json
    import tempfile
    tool = _load("claude_settings_defaults_ex", "TOOLS/claude_settings_defaults.py")
    with tempfile.TemporaryDirectory() as raw, contextlib.redirect_stdout(io.StringIO()) as out:
        path = Path(raw) / "settings.json"

        def after_apply(**settings: object) -> dict:
            path.write_text(json.dumps(settings), encoding="utf-8")
            tool.apply(path)
            readable = isinstance(settings.get("claudeMdExcludes", []), list)
            assert tool.check(path) == (0 if readable else 1), out.getvalue()
            return json.loads(path.read_text(encoding="utf-8"))

        off = dict(tool.ATTRIBUTION)
        mine = ["**/monorepo/CLAUDE.md", "**/.grok/AGENTS.md"]
        got = after_apply(attribution=off, claudeMdExcludes=mine, theme="dark")
        assert got["claudeMdExcludes"][:2] == mine, "the user's own entries moved or went missing"
        assert got["claudeMdExcludes"][2:] == [p for p in tool.EXCLUDES if p not in mine], got
        assert got["theme"] == "dark" and got["attribution"] == off
        before = path.read_bytes()
        tool.apply(path)
        assert path.read_bytes() == before, "a second run changed the file"
        assert after_apply(attribution=False) == {"attribution": False, "claudeMdExcludes": list(tool.EXCLUDES)}
        assert after_apply(attribution=off, claudeMdExcludes="x")["claudeMdExcludes"] == "x", "an unknown shape was rewritten"
        # An exclude also drops a file CLAUDE.md imports on purpose: that one stays loadable.
        path.with_name("CLAUDE.md").write_text("Rules\n@~/.codex/AGENTS.md\n", encoding="utf-8")
        assert after_apply()["claudeMdExcludes"] == [p for p in tool.EXCLUDES if ".codex" not in p]
        # Also when the import comes later: the bundle's own entry goes, the user's stay.
        assert after_apply(claudeMdExcludes=[*mine, *tool.EXCLUDES[:2]])["claudeMdExcludes"] == [*mine, *(p for p in tool.EXCLUDES[1:] if p not in mine)]

        # An import written as code is not one, so nothing of the list goes.
        path.with_name("CLAUDE.md").write_text("Codex reads `@~/.codex/AGENTS.md`.\n```\n@~/.grok/AGENTS.md\n```\n", encoding="utf-8")
        assert after_apply(claudeMdExcludes=list(tool.EXCLUDES))["claudeMdExcludes"] == list(tool.EXCLUDES)
        # The end of a block must not be taken for the start of another one, which would swallow the import after it.
        block = "sh\n  uabs doctor\n  ```\n\n"
        for before in ("- Check:\n  ```" + block + "- ```" + block, "1. ```" + block, "```uabs doctor``` checks it.\n\n", "````md\n```\n````\n\n",
                       "~~~\n```\n~~~\n", "> ```\n> x\n> ```\n", "```\nnever closed\n\n", "> ```\n> x\n\n", "- ```\n  x\n\n"):
            for after in ("", "\n```\ny\n```\n" if before.startswith(("> ", "- ```\n")) else ""):
                assert tool.imported(before + "@~/.codex/AGENTS.md\n" + after) == {"**/.codex/AGENTS.md"}, before
        for code in ("- ```\n  @~/.codex/AGENTS.md\n  ```\n", "````md\n```\n@~/.codex/AGENTS.md\n```\n````\n", "~~~\n@~/.codex/AGENTS.md\n~~~\n"):
            assert tool.imported(code) == set(), code
        odd = {"a": 1}
        assert after_apply(claudeMdExcludes=[odd])["claudeMdExcludes"] == [odd, *tool.EXCLUDES], "an entry of another type"
        path.with_name("CLAUDE.md").write_text("@~/.codex/AGENTS.md\n", encoding="utf-8")

        def findings(**settings: object) -> list[str]:
            path.write_text(json.dumps(settings), encoding="utf-8")
            out.seek(0)
            out.truncate(0)
            assert tool.check(path) == 1
            return out.getvalue().splitlines()

        # One line per finding, each with a step that helps: --apply cannot repair a value that is no list.
        assert ["AGENTS.md" in line and line.endswith("--apply") for line in findings(attribution=off)] == [True]
        assert "blocks a file" in findings(attribution=off, claudeMdExcludes=[odd, *tool.EXCLUDES])[0]
        shape, attribution = findings(claudeMdExcludes="x")
        assert "Make it a list" in shape and "attribution: ON" in attribution and attribution.endswith("--apply"), (shape, attribution)
        # The backup holds the settings from before attribution went off; a later, unrelated default keeps it.
        saved = path.with_name(path.name + ".before-uabs-attribution.bak")
        original = {"attribution": {"commit": "Co-Authored-By: Claude", "pr": "", "sessionUrl": True}}
        after_apply(**original)
        path.write_text(json.dumps({"attribution": off, "claudeMdExcludes": []}), encoding="utf-8")
        tool.apply(path)
        assert json.loads(saved.read_text(encoding="utf-8")) == original, "the earlier attribution value was lost"


if __name__ == "__main__":
    test_strips_known_visible_lines_and_keeps_body_text()
    test_pre_tool_guard_blocks_ai_trailers_only()
    test_a_push_is_judged_in_the_repository_it_publishes()
    test_hooks_stay_fast_on_ordinary_git_options()
    test_message_files_and_session_links_are_caught()
    test_without_its_folder_reader_the_gate_says_so()
    test_push_check_reads_utf8_and_git_options()
    test_one_tool_list_everywhere()
    test_git_level_guard()
    test_trailer_and_model_name_rules_say_one_thing()
    test_settings_and_hermes_approval_selftests()
    test_other_apps_instruction_files_are_excluded_from_claude()
    print("ai attribution tests: PASS")
