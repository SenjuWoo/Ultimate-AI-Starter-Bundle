#!/usr/bin/env python3
"""Say a gate finding at the tool call that caused it (PostToolUse).

The two Stop gates raise their findings at the end of the turn. Said that late,
they arrive after the agent has closed its checklist. This hook says them right
after the call that caused them, once each; the Stop gates still block once if
a finding is left unfixed:

- a version bump commit that left the release inconsistent (completeness_gate);
- a shell-written file naming a path this machine does not have (assumption_gate);
- a file the repository's MANIFEST.json records was written, so the manifest
  needs regenerating before the commit.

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

WRITER_TOOLS = frozenset({"Write", "MultiEdit", "Edit", "NotebookEdit", "write_file",
                          "create_file", "str_replace_editor", "str_replace_based_edit_tool"})
SHELL_TOOLS = frozenset({"Bash", "Shell", "Terminal", "PowerShell", "run_command",
                         "execute_command", "terminal"})
# A shell command can only write a file if it carries one of these. Anything
# else leaves before git is started.
SHELL_WRITE_NEEDLES = (b"sed -i", b"perl -i", b">", b"tee ", b"set-content", b"out-file",
                       b"add-content", b"writealltext", b"write_text", b"write_bytes",
                       b"open(", b"writefile", b".write(", b"copy-item", b"move-item",
                       b"cp ", b"mv ", b"unix2dos", b"dos2unix")


def _git(cwd: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, timeout=8)


def _repo_root(path_dir: str):
    try:
        out = _git(path_dir, "rev-parse", "--show-toplevel")
    except Exception:
        return None
    if out.returncode != 0:
        return None
    return out.stdout.decode("utf-8", "replace").strip() or None


def changed_in_repo(root: str) -> list:
    """Tracked files that differ from HEAD (the only ones a shell write can have touched)."""
    try:
        out = _git(root, "diff", "--name-only", "HEAD")
    except Exception:
        return []
    if out.returncode != 0:
        return []
    return [os.path.join(root, n) for n in out.stdout.decode("utf-8", "replace").splitlines() if n]


def _tool_path(tool_input: dict) -> str:
    for key in ("file_path", "path", "filePath", "notebook_path", "target_file"):
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def _manifest_listed(path: str, root) -> bool:
    """True when path is recorded in <root>/MANIFEST.json (edit-time warn, T18)."""
    if not root:
        return False
    mp = os.path.join(root, "MANIFEST.json")
    if not os.path.isfile(mp):
        return False
    try:
        # realpath on both: git reports the long form of a folder that the
        # payload can name by its 8.3 short form (RUNNER~1) or through a junction.
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(root)).replace("\\", "/")
        with open(mp, encoding="utf-8-sig") as fh:
            data = json.load(fh)
        files = data.get("files") or data.get("entries") or {}
        if isinstance(files, list):
            files = {e.get("path"): e for e in files if isinstance(e, dict)}
        return rel in files
    except Exception:
        return False


def _unpack_payload(payload: dict) -> tuple[str, dict]:
    """Return (tool_name, tool_input) across Claude/Grok/Hermes and Antigravity toolCall payloads."""
    if isinstance(payload.get("toolCall"), dict):
        tc = payload["toolCall"]
        tool = str(tc.get("name") or "")
        args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
        ti = dict(args)
        if "CommandLine" in args and "command" not in ti:
            ti["command"] = args["CommandLine"]
        if "Path" in args and "file_path" not in ti:
            ti["file_path"] = args["Path"]
        if "TargetFile" in args and "file_path" not in ti:
            ti["file_path"] = args["TargetFile"]
        return tool, ti
    tool = str(payload.get("tool_name") or payload.get("toolName") or "")
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    return tool, tool_input


def manifest_writes(payload: dict) -> list:
    """MANIFEST-listed files this tool call may have written."""
    tool, tool_input = _unpack_payload(payload)
    cwd = payload.get("cwd") or os.getcwd()
    if tool in SHELL_TOOLS:
        command = str(tool_input.get("command") or tool_input.get("cmd") or "").lower().encode("utf-8", "replace")
        if not any(needle in command for needle in SHELL_WRITE_NEEDLES):
            return []
        root = _repo_root(cwd)
        if not root or not os.path.isfile(os.path.join(root, "MANIFEST.json")):
            return []
        return [path for path in changed_in_repo(root) if _manifest_listed(path, root)]
    if tool in WRITER_TOOLS or not tool:
        path = _tool_path(tool_input)
        if not path:
            return []
        if not os.path.isabs(path):
            path = os.path.join(cwd, path)
        root = _repo_root(os.path.dirname(path) or cwd)
        return [path] if _manifest_listed(path, root) else []
    return []


# git, its own global options, then a subcommand that records a commit. A word
# later on the line (`git log --grep commit`, `git show commit`) is not one, and
# neither is `git commit-tree`.
_ARG = rb"(?:[^\s\"']+|\"[^\"]*\"|'[^']*')+"  # one shell word, quoted parts included
_GIT_COMMIT = re.compile(
    # where a command starts: line start, after a separator, or after a wrapper
    rb"(?:(?:^|[;&|({\n`])\s*|\b(?:rtk|sudo|command|exec|time|then|do|else)\s+)"
    rb"(?:\w+=" + _ARG + rb"\s+)*"
    rb"(?:\"[^\"\n]*[\\/]|'[^'\n]*[\\/]|[^\s\"']*[\\/])?git(?:\.exe|\.cmd)?[\"']?"
    rb"(?:\s+(?:-[cC]\s*" + _ARG
    + rb"|--(?:git-dir|work-tree|namespace|exec-path|config-env|super-prefix)(?:=|\s+)" + _ARG
    + rb"|--?[\w-]+(?:=" + _ARG + rb")?))*"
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
    wrote = any(needle in command for needle in SHELL_WRITE_NEEDLES)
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


def answer(manifest: list, extra: list = ()) -> str:
    notes = []
    if manifest:
        names = ", ".join(os.path.basename(p) for p in manifest[:5])
        more = "" if len(manifest) <= 5 else " (+%d more)" % (len(manifest) - 5)
        notes.append("manifest: %s%s is MANIFEST-listed — regen manifest before commit "
                     "(python TOOLS/generate_manifest.py)." % (names, more))
    notes.extend(extra)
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
        listed = os.path.join(tmp, "win.ps1")
        other = os.path.join(tmp, "unix.py")
        for path in (listed, other):
            with open(path, "wb") as fh:
                fh.write(b"a\nb\n")
        with open(os.path.join(tmp, "MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump({"files": {"win.ps1": {}}}, fh)
        subprocess.run(["git", "-C", tmp, "add", "-A"], check=True, capture_output=True)
        subprocess.run(["git", "-C", tmp, "commit", "-qm", "base"], check=True, capture_output=True)
        # A writer tool on a MANIFEST-listed file is named; an unlisted one is not.
        assert manifest_writes({"tool_name": "Write", "tool_input": {"file_path": listed}, "cwd": tmp}) == [listed]
        assert manifest_writes({"tool_name": "Write", "tool_input": {"file_path": other}, "cwd": tmp}) == []
        # A shell write names the listed files it changed; a read-only command never starts git.
        with open(listed, "wb") as fh:
            fh.write(b"a\nb\nc\n")
        got = manifest_writes({"tool_name": "Bash", "tool_input": {"command": "python -c \"open('win.ps1','w')\""}, "cwd": tmp})
        assert [os.path.basename(p) for p in got] == ["win.ps1"], got
        assert manifest_writes({"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": tmp}) == []
        assert _manifest_listed(listed, tmp) and not _manifest_listed(other, tmp)
        note = json.loads(answer([listed]))["hookSpecificOutput"]["additionalContext"]
        assert "MANIFEST-listed" in note and "generate_manifest" in note, note
        assert answer([]) == ""
        # A shell write leaves the file's bytes alone: this hook never rewrites anything.
        with open(listed, "wb") as fh:
            fh.write(b"x\r\ny\n")
        manifest_writes({"tool_name": "Bash", "tool_input": {"command": "echo x > win.ps1"}, "cwd": tmp})
        assert open(listed, "rb").read() == b"x\r\ny\n"
        # At-cause notes: a version bump commit that leaves the release
        # inconsistent is reported by the commit's own tool call, once.
        os.remove(os.path.join(tmp, "MANIFEST.json"))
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
            assert cause_notes({"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": tmp}) == []
            assert cause_notes({"tool_name": "Write", "tool_input": {"file_path": listed}, "cwd": tmp}) == []
            # A shell-written config file naming a drive this machine lacks.
            if os.name == "nt":
                import string
                free = next(d for d in reversed(string.ascii_uppercase) if not os.path.exists(d + ":\\"))
                with open(os.path.join(tmp, "run.ps1"), "wb") as fh:
                    fh.write(("& '" + free + ":\\Tools\\bin\\thing.exe' --go\r\n").encode())
                write = {"tool_name": "PowerShell", "tool_input": {"command": "Set-Content run.ps1 ..."}, "cwd": tmp}
                notes = cause_notes(write)
                assert len(notes) == 1 and "run.ps1" in notes[0] and "path check" in notes[0], notes
                merged = json.loads(answer([], notes))["hookSpecificOutput"]["additionalContext"]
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
    ag_host = isinstance(payload.get("toolCall"), dict) or "hookEventName" in payload
    try:
        text = answer(manifest_writes(payload), cause_notes(payload))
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
