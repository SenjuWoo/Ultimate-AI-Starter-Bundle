#!/usr/bin/env python3
"""Say a release finding right after the commit that caused it (PostToolUse).

The Stop gate raises its findings at the end of the turn. Said that late, they
arrive after the agent has closed its checklist. After a shell command that
committed, this hook says once what a version bump left inconsistent
(completeness_gate); the Stop gate still blocks once if it is left unfixed.

It never blocks and never fails the tool call. Every other command leaves before
git is started.

Modes
-----
    post_tool_hook.py --post       PostToolUse hook (payload on stdin)
    post_tool_hook.py --selftest
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

SHELL_TOOLS = frozenset({"Bash", "Shell", "Terminal", "PowerShell", "run_command",
                         "execute_command", "terminal", "run_terminal_command"})
def _unpack_payload(payload: dict) -> tuple[str, dict]:
    """Return (tool_name, tool_input) across Claude/Grok/Hermes and Antigravity toolCall payloads."""
    if isinstance(payload.get("toolCall"), dict):
        tc = payload["toolCall"]
        tool = str(tc.get("name") or "")
        args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
        ti = dict(args)
        if "CommandLine" in args and "command" not in ti:
            ti["command"] = args["CommandLine"]
        return tool, ti
    tool = str(payload.get("tool_name") or payload.get("toolName") or "")
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    return tool, tool_input


# git, its own global options, then a subcommand that records a commit. A word
# later on the line (`git log --grep commit`, `git show commit`) is not one, and
# neither is `git commit-tree`.
_ARG = rb"(?:[^\s\"']|\"[^\"]*\"|'[^']*')+"  # one shell word, quoted parts included
_GIT_COMMIT = re.compile(
    # where a command starts: line start, after a separator, or after a wrapper
    rb"(?:(?:^|[;&|({\n`])[ \t\r]*|\b(?:rtk|sudo|command|exec|time|then|do|else)\s+)"
    # bounded, and on one line: an open repeat is tried again from every separator
    rb"(?:\w{1,64}=(?:[^\s\"';&|]|\"[^\"]*\"|'[^']*'){0,400}[ \t]+){0,9}"
    rb"(?:\"[^\"\n]{0,260}[\\/]|'[^'\n]{0,260}[\\/]|[^\s\"';&|]{0,260}[\\/])?git(?:\.exe|\.cmd)?[\"']?"
    rb"(?:\s+(?:-[cC]\s*" + _ARG
    + rb"|--(?:git-dir|work-tree|namespace|exec-path|config-env|super-prefix)(?:=|\s+)" + _ARG
    + rb"|(?!-[cC]|--(?:git-dir|work-tree|namespace|exec-path|config-env|super-prefix)(?:=|\s))"
    + rb"-[\w-]+(?:=" + _ARG + rb")?))*"
    rb"\s+(?:commit|merge|cherry-pick|revert|am|rebase)(?![\w.-])")


def commit_note(payload: dict) -> str:
    """What the commit just made left unfinished, else ''. Never raises."""
    tool, tool_input = _unpack_payload(payload)
    if tool not in SHELL_TOOLS:
        return ""
    text = str(tool_input.get("command") or tool_input.get("cmd") or "")
    command = text.lower().encode("utf-8", "replace")
    # "commit" must be git's own subcommand in the same pipeline stage: a grep
    # for the word after `git show` is not a commit.
    if not _GIT_COMMIT.search(command) or b"--dry-run" in command:
        return ""
    from pathlib import Path
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    reported = payload.get("cwd")
    cwd = Path(reported) if reported and os.path.isdir(reported) else Path(os.getcwd())
    try:
        import completeness_gate
        return completeness_gate.post_commit_notice(payload, cwd, text)
    except Exception:
        return ""


def answer(note: str) -> str:
    if not note:
        return ""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}})


def _read_stdin(timeout: float = 2.0) -> bytes:
    import threading
    chunks: list = []

    def slurp() -> None:
        try:
            fd = sys.stdin.fileno()
            while True:
                part = os.read(fd, 65536)
                if not part:
                    break
                chunks.append(part)
        except Exception:
            pass

    reader = threading.Thread(target=slurp, daemon=True)
    reader.start()
    reader.join(timeout)
    return b"".join(list(chunks))


def selftest() -> int:
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="posttool-")
    try:
        subprocess.run(["git", "init", "-q", tmp], check=True, capture_output=True)
        for key, value in (("user.email", "t@t"), ("user.name", "t"), ("commit.gpgsign", "false")):
            subprocess.run(["git", "-C", tmp, "config", key, value], check=True, capture_output=True)
        assert answer("") == ""
        # A version bump commit that leaves the release inconsistent is reported
        # by the commit's own tool call, once.
        saved_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = os.path.join(tmp, ".state")
        try:
            for name, body in (("VERSION.txt", "Thing 1.0.0\n"), ("CHANGELOG.md", "# Changelog\n\n## 1.0.0\n- a\n"),
                               ("README.md", "# Thing 1.0.0\n"), ("QUALITY.md", "Version: 1.0.0\n")):
                with open(os.path.join(tmp, name), "wb") as fh:
                    fh.write(body.encode())
            subprocess.run(["git", "-C", tmp, "add", "-A"], check=True, capture_output=True)
            subprocess.run(["git", "-C", tmp, "commit", "-qm", "release"], check=True, capture_output=True)
            commit = {"tool_name": "Bash", "tool_input": {"command": "git commit -m bump"}, "cwd": tmp}
            assert commit_note(commit) == "", "a consistent release must stay silent"
            with open(os.path.join(tmp, "VERSION.txt"), "wb") as fh:
                fh.write(b"Thing 1.1.0\n")
            subprocess.run(["git", "-C", tmp, "commit", "-qam", "bump"], check=True, capture_output=True)
            note = commit_note(commit)
            assert "CHANGELOG.md" in note and "end-of-turn" in note, note
            assert "CHANGELOG.md" in json.loads(answer(note))["hookSpecificOutput"]["additionalContext"]
            assert commit_note(commit) == "", "the same finding is said once"
            # A host may report the folder the command ended in, not the one it started in.
            os.mkdir(os.path.join(tmp, "sub"))
            shutil.rmtree(os.environ["LOCALAPPDATA"])  # what was said before
            moved = {"tool_name": "Bash", "tool_input": {"command": "cd sub && git commit -m bump"}, "cwd": os.path.join(tmp, "sub")}
            assert commit_note(moved), "a commit after `cd sub` was not looked at"
            assert commit_note({"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": tmp}) == ""
            assert commit_note({"tool_name": "Write", "tool_input": {"file_path": os.path.join(tmp, "VERSION.txt")}, "cwd": tmp}) == ""
        finally:
            if saved_local is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = saved_local
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.isdir(tmp):  # a scratch git repository holds read-only objects
            try:
                import completeness_gate
                completeness_gate.remove_tree(tmp)
            except Exception:
                pass
    print("post_tool_hook selftest PASS")
    return 0


def main() -> int:
    if "--selftest" in sys.argv[1:]:
        return selftest()
    if "--post" not in sys.argv[1:]:
        print(__doc__)
        return 0
    raw = _read_stdin()
    try:
        payload = json.loads(raw.decode("utf-8", "replace") or "{}")
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    ag_host = isinstance(payload.get("toolCall"), dict)  # Grok sends hookEventName too
    try:
        text = answer(commit_note(payload))
    except Exception as exc:  # never fail the tool call
        sys.stderr.write("post_tool_hook skipped: %s\n" % exc)
        if ag_host:
            sys.stdout.write("{}\n")
        return 0
    if ag_host:
        sys.stdout.write("{}\n")
    elif text:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
