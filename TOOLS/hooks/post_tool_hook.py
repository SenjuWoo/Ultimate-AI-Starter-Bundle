#!/usr/bin/env python3
"""Say a gate finding at the tool call that caused it (PostToolUse).

The two Stop gates raise their findings at the end of the turn. Said that late,
they arrive after the agent has closed its checklist. This hook says them right
after the call that caused them, once each; the Stop gates still block once if
a finding is left unfixed:

- a version bump commit that left the release inconsistent (completeness_gate);
- a shell-written file naming a path this machine does not have (assumption_gate).

It never blocks and never fails the tool call. Line endings are not its
business: .gitattributes hands them to git.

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
# A shell command can only write a file if it carries one of these. Anything
# else leaves before git is started.
SHELL_WRITE_NEEDLES = (b"sed -i", b"perl -i", b">", b"tee ", b"set-content", b"out-file",
                       b"add-content", b"writealltext", b"write_text", b"write_bytes",
                       b"open(", b"writefile", b".write(", b"copy-item", b"move-item",
                       b"cp ", b"mv ", b"unix2dos", b"dos2unix")
# `2>&1`, `>/dev/null` and `2>$null` carry a ">" and write no file.
_NO_FILE = re.compile(rb"[\d*&]?>>?\s*(?:&\d|/dev/null\b|\$null\b|nul\b(?!\.))")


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


def cause_notes(payload: dict) -> list:
    """End-of-turn gate findings, reported now. Never raises; silence on any error."""
    tool, tool_input = _unpack_payload(payload)
    if tool not in SHELL_TOOLS:
        return []
    text = str(tool_input.get("command") or tool_input.get("cmd") or "")
    command = text.lower().encode("utf-8", "replace")
    # "commit" must be git's own subcommand in the same pipeline stage: a grep
    # for the word after `git show` is not a commit.
    committed = bool(_GIT_COMMIT.search(command)) and b"--dry-run" not in command
    writes = _NO_FILE.sub(b"", command)
    wrote = any(needle in writes for needle in SHELL_WRITE_NEEDLES)
    if not committed and not wrote:
        return []
    from pathlib import Path
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    reported = payload.get("cwd")
    cwd = Path(reported) if reported and os.path.isdir(reported) else Path(os.getcwd())
    notes = []
    if committed:
        try:
            import completeness_gate
            notes.append(completeness_gate.post_commit_notice(payload, cwd, text))
        except Exception:
            pass
    if wrote:
        try:
            import assumption_gate
            notes.append(assumption_gate.post_write_notice(payload, cwd))
        except Exception:
            pass
    return [note for note in notes if note]


def answer(notes: list) -> str:
    if not notes:
        return ""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                "additionalContext": "\n".join(notes)}})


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
        assert answer([]) == ""
        for quiet in (b"ls 2>&1", b"ls 2>/dev/null", b"ls >/dev/null 2>&1", b"dir > $null", b"x > nul"):
            assert b">" not in _NO_FILE.sub(b"", quiet), quiet
        for write in (b"ls > out.txt 2>&1", b"echo x >> run.ps1", b"echo x > nul.txt", b"echo x &> all.log"):
            assert b">" in _NO_FILE.sub(b"", write), write
        # At-cause notes: a version bump commit that leaves the release
        # inconsistent is reported by the commit's own tool call, once.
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
            assert cause_notes(commit) == [], "a consistent release must stay silent"
            with open(os.path.join(tmp, "VERSION.txt"), "wb") as fh:
                fh.write(b"Thing 1.1.0\n")
            subprocess.run(["git", "-C", tmp, "commit", "-qam", "bump"], check=True, capture_output=True)
            notes = cause_notes(commit)
            assert len(notes) == 1 and "CHANGELOG.md" in notes[0] and "end-of-turn" in notes[0], notes
            assert cause_notes(commit) == [], "the same finding is said once"
            # A host may report the folder the command ended in, not the one it started in.
            os.mkdir(os.path.join(tmp, "sub"))
            shutil.rmtree(os.environ["LOCALAPPDATA"])  # what was said before
            moved = {"tool_name": "Bash", "tool_input": {"command": "cd sub && git commit -m bump"}, "cwd": os.path.join(tmp, "sub")}
            assert len(cause_notes(moved)) == 1, "a commit after `cd sub` was not looked at"
            assert cause_notes({"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": tmp}) == []
            assert cause_notes({"tool_name": "Write", "tool_input": {"file_path": os.path.join(tmp, "VERSION.txt")}, "cwd": tmp}) == []
            # A shell-written config file naming a drive this machine lacks.
            if os.name == "nt":
                import string
                free = next(d for d in reversed(string.ascii_uppercase) if not os.path.exists(d + ":\\"))
                with open(os.path.join(tmp, "run.ps1"), "wb") as fh:
                    fh.write(("& '" + free + ":\\Tools\\bin\\thing.exe' --go\r\n").encode())
                write = {"tool_name": "PowerShell", "tool_input": {"command": "Set-Content run.ps1 ..."}, "cwd": tmp}
                notes = cause_notes(write)
                assert len(notes) == 1 and "run.ps1" in notes[0] and "path check" in notes[0], notes
                merged = json.loads(answer(notes))["hookSpecificOutput"]["additionalContext"]
                assert "path check" in merged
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
        text = answer(cause_notes(payload))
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
