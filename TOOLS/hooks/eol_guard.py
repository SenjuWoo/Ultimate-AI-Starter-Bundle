#!/usr/bin/env python3
"""Keep a file's line endings after an agent rewrites it (PostToolUse).

Line endings belong to the file and its repository, not to the operating
system. Agents break them in two predictable ways:

- a whole-file write (Claude Code's Write tool, a heredoc, `sed -i`,
  `Set-Content`) emits LF and flips a CRLF file, which shows up as a
  whole-file diff;
- Python's text mode on Windows writes CRLF and flips an LF file the other way.

The agent then notices the diff and spends turns converting it back. This hook
does that deterministically after the tool runs, so nobody has to remember:

- a tracked file whose bytes no longer use the style git checks it out with
  is rewritten to that style: the committed blob's own style for a file git
  stores as it is, and the converted style (`eol=crlf|lf`, `core.autocrlf`,
  `core.eol`) for a text file git stores with LF;
- a file git does not track yet follows `.gitattributes` (`eol=crlf|lf`), and a
  `.bat`/`.cmd` file is CRLF (cmd.exe misreads labels in LF batch files);
- binary files (a NUL byte), mixed committed blobs and anything it cannot read
  are left alone. The hook never blocks and never fails the tool call.

A deliberate conversion is allowed: `git config uabs.eolguard false` in that
repository, or `UABS_EOL_GUARD=0` in the environment, turns the restore off.

The same process also says, at the tool call that caused them, what the two
Stop gates would otherwise raise only at the end of the turn: a version bump
commit that left the release inconsistent, and a shell-written config file
naming a path this machine does not have. Said late, those arrive after the
agent has closed its checklist. The Stop gates still block once if ignored.

Modes
-----
    eol_guard.py --post       PostToolUse hook (payload on stdin)
    eol_guard.py --selftest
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
# A shell command can only flip line endings if it writes a file. Anything else
# leaves before git is started.
SHELL_WRITE_NEEDLES = (b"sed -i", b"perl -i", b">", b"tee ", b"set-content", b"out-file",
                       b"add-content", b"writealltext", b"write_text", b"write_bytes",
                       b"open(", b"writefile", b".write(", b"copy-item", b"move-item",
                       b"cp ", b"mv ", b"unix2dos", b"dos2unix")
CRLF_EXTENSIONS = (".bat", ".cmd")
MAX_BYTES = 8 * 1024 * 1024


def style(data: bytes) -> str:
    """'crlf', 'lf', 'mixed' or 'none' (no line breaks)."""
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    if crlf and lf:
        return "mixed"
    if crlf:
        return "crlf"
    if lf:
        return "lf"
    return "none"


def convert(data: bytes, target: str) -> bytes:
    flat = data.replace(b"\r\n", b"\n")
    return flat.replace(b"\n", b"\r\n") if target == "crlf" else flat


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


def _guard_off(root) -> bool:
    if os.environ.get("UABS_EOL_GUARD", "").strip().lower() in ("0", "false", "off", "no"):
        return True
    if root:
        try:
            out = _git(root, "config", "--get", "uabs.eolguard")
            if out.stdout.decode().strip().lower() in ("false", "0", "off", "no"):
                return True
        except Exception:
            pass
    return False


def _attributes(here: str, name: str) -> dict:
    out = _git(here, "check-attr", "text", "eol", "--", name)
    found = {}
    for line in out.stdout.decode("utf-8", "replace").splitlines():
        parts = line.rsplit(": ", 2)
        if len(parts) == 3:
            found[parts[1].strip()] = parts[2].strip()
    return found


def _setting(here: str, key: str) -> str:
    return _git(here, "config", "--get", key).stdout.decode("utf-8", "replace").strip().lower()


def checkout_style(here: str, name: str, committed: str) -> str:
    """The line endings git writes to the working tree for a tracked file.

    The committed blob is the witness only for a file git stores as it is
    (`-text`, or no conversion configured). A text file is stored with LF and
    converted on the way out, so its blob says LF while the working tree is
    CRLF under `eol=crlf`, `core.autocrlf=true`, or a text attribute with a
    CRLF `core.eol`. Following the blob there turned every such file to LF.
    """
    attrs = _attributes(here, name)
    text, eol = attrs.get("text", "unspecified"), attrs.get("eol", "unspecified")
    if text == "unset" or committed != "lf":
        return committed  # stored and written back byte for byte
    if eol in ("crlf", "lf"):
        return eol
    autocrlf = _setting(here, "core.autocrlf")
    if text not in ("set", "auto") and autocrlf not in ("true", "input"):
        return committed
    if autocrlf == "true":
        return "crlf"
    if autocrlf == "input":
        return "lf"
    core_eol = _setting(here, "core.eol")
    if core_eol in ("crlf", "lf"):
        return core_eol
    return "crlf" if os.name == "nt" else "lf"


def expected_style(path: str, root) -> str:
    """The style this file should have, or '' when nothing says."""
    if root:
        # Ask git from the file's own folder with a ./ path: a relpath against the
        # top level breaks when one side is an 8.3 short path (RUNNER~1) or a
        # junction and the other is the long form git reports.
        here = os.path.dirname(os.path.abspath(path)) or "."
        rel = "./" + os.path.basename(path)
        try:
            blob = _git(here, "show", "HEAD:" + rel)
            if blob.returncode == 0:
                if b"\0" in blob.stdout[:8192]:
                    return ""
                committed = checkout_style(here, os.path.basename(path), style(blob.stdout))
                return committed if committed in ("crlf", "lf") else ""
            attr = _git(here, "check-attr", "eol", "--", os.path.basename(path))
            value = attr.stdout.decode("utf-8", "replace").strip().rsplit(":", 1)[-1].strip()
            if value in ("crlf", "lf"):
                return value
        except Exception:
            return ""
    if path.lower().endswith(CRLF_EXTENSIONS):
        return "crlf"
    return ""


def fix_file(path: str, root=None) -> str:
    """Restore one file. Returns the style written, or '' when nothing changed."""
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > MAX_BYTES:
            return ""
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return ""
    if b"\0" in data[:8192]:
        return ""
    want = expected_style(path, root)
    have = style(data)
    if not want or have in (want, "none"):
        return ""
    fixed = convert(data, want)
    try:
        with open(path, "wb") as handle:
            handle.write(fixed)
    except OSError:
        return ""
    return want


def changed_in_repo(root: str) -> list:
    """Tracked files that differ from HEAD (the only ones a shell write can have flipped)."""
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


def _mixed_in_repo(root: str) -> list:
    """Tracked files whose WORKTREE endings are mixed.

    git diff cannot see these under core.autocrlf=true (comparison is
    normalized), so changed_in_repo misses them and a mixed file stays
    mixed forever. ls-files --eol reports the worktree style directly.
    """
    try:
        out = _git(root, "ls-files", "--eol")
    except Exception:
        return []
    if out.returncode != 0:
        return []
    paths = []
    for line in out.stdout.decode("utf-8", "replace").splitlines():
        head, sep, name = line.partition("\t")
        if not sep:
            continue
        fields = head.split()
        if len(fields) >= 2 and fields[1] == "w/mixed":
            paths.append(os.path.join(root, name.strip()))
    return paths


def _manifest_listed(path: str, root) -> bool:
    """True when path is recorded in <root>/MANIFEST.json (edit-time warn, T18)."""
    if not root:
        return False
    mp = os.path.join(root, "MANIFEST.json")
    if not os.path.isfile(mp):
        return False
    try:
        rel = os.path.relpath(path, root).replace("\\", "/")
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


def handle(payload: dict, raw: bytes = b"") -> list:
    """Fix what the tool call may have flipped. Returns [(path, style)] restored."""
    tool, tool_input = _unpack_payload(payload)
    cwd = payload.get("cwd") or os.getcwd()
    restored = []
    if tool in SHELL_TOOLS:
        command = str(tool_input.get("command") or tool_input.get("cmd") or "").lower().encode("utf-8", "replace")
        if not any(needle in command for needle in SHELL_WRITE_NEEDLES):
            return []
        root = _repo_root(cwd)
        if not root or _guard_off(root):
            return []
        for path in changed_in_repo(root):
            done = fix_file(path, root)
            if done:
                restored.append((path, done))
            if _manifest_listed(path, root):
                restored.append((path, "manifest"))
        # Mixed worktree files git's normalized diff cannot see: sweep them
        # to the expected style so they converge instead of staying mixed.
        for path in _mixed_in_repo(root):
            done = fix_file(path, root)
            if done:
                restored.append((path, done))
        return restored
    if tool in WRITER_TOOLS or not tool:
        path = _tool_path(tool_input)
        if not path:
            return []
        if not os.path.isabs(path):
            path = os.path.join(cwd, path)
        root = _repo_root(os.path.dirname(path) or cwd)
        if _guard_off(root):
            return []
        done = fix_file(path, root)
        if done:
            restored.append((path, done))
        if _manifest_listed(path, root):
            restored.append((path, "manifest"))
    return restored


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


def answer(restored: list, extra: list = ()) -> str:
    endings = [(p, s) for p, s in restored if s != "manifest"]
    warned = [p for p, s in restored if s == "manifest"]
    notes = []
    if endings:
        names = ", ".join(os.path.basename(p) for p, _ in endings[:5])
        more = "" if len(endings) <= 5 else " (+%d more)" % (len(endings) - 5)
        styles = sorted({s.upper() for _, s in endings})
        notes.append("eol_guard restored %s line endings in %s%s to the style git checks the file out with "
                     "(working copy only; the committed bytes are unchanged). No action needed; to convert on purpose run `git config uabs.eolguard false`. "
                     "Judge endings by the committed side (`git ls-files --eol` i/ column, `git diff --cached --stat`), "
                     "never by `git -c core.autocrlf=false diff`, which shows every CRLF working file as rewritten."
                     % ("/".join(styles), names, more))
    if warned:
        names = ", ".join(os.path.basename(p) for p in warned[:5])
        more = "" if len(warned) <= 5 else " (+%d more)" % (len(warned) - 5)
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
    tmp = tempfile.mkdtemp(prefix="eolguard-")
    try:
        assert style(b"a\r\nb\r\n") == "crlf" and style(b"a\nb\n") == "lf"
        assert style(b"a\r\nb\n") == "mixed" and style(b"ab") == "none"
        assert convert(b"a\nb\r\n", "crlf") == b"a\r\nb\r\n"
        assert convert(b"a\r\nb\n", "lf") == b"a\nb\n"
        subprocess.run(["git", "init", "-q", tmp], check=True, capture_output=True)
        for key, value in (("user.email", "t@t"), ("user.name", "t"), ("core.autocrlf", "false")):
            subprocess.run(["git", "-C", tmp, "config", key, value], check=True, capture_output=True)
        with open(os.path.join(tmp, ".gitattributes"), "wb") as fh:
            fh.write(b"* -text\n*.sh eol=lf\n")
        crlf_file = os.path.join(tmp, "win.ps1")
        lf_file = os.path.join(tmp, "unix.py")
        mixed_file = os.path.join(tmp, "mixed.txt")
        with open(crlf_file, "wb") as fh:
            fh.write(b"a\r\nb\r\n")
        with open(lf_file, "wb") as fh:
            fh.write(b"a\nb\n")
        with open(mixed_file, "wb") as fh:
            fh.write(b"a\r\nb\n")
        subprocess.run(["git", "-C", tmp, "add", "-A"], check=True, capture_output=True)
        subprocess.run(["git", "-C", tmp, "commit", "-qm", "base"], check=True, capture_output=True)
        # Write tool flipped CRLF -> LF: restored.
        with open(crlf_file, "wb") as fh:
            fh.write(b"a\nb\nc\n")
        got = handle({"tool_name": "Write", "tool_input": {"file_path": crlf_file}, "cwd": tmp})
        assert got and open(crlf_file, "rb").read() == b"a\r\nb\r\nc\r\n", got
        # Python text mode flipped LF -> CRLF via the shell: restored.
        with open(lf_file, "wb") as fh:
            fh.write(b"a\r\nb\r\nz\r\n")
        got = handle({"tool_name": "Bash", "tool_input": {"command": "python -c \"open('unix.py','w')\""}, "cwd": tmp})
        assert got and open(lf_file, "rb").read() == b"a\nb\nz\n", got
        # A read-only shell command never starts git.
        assert handle({"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": tmp}) == []
        # A mixed committed blob is left alone.
        with open(mixed_file, "wb") as fh:
            fh.write(b"x\ny\n")
        assert handle({"tool_name": "Write", "tool_input": {"file_path": mixed_file}, "cwd": tmp}) == []
        # New files: .gitattributes and the batch-file rule.
        new_sh = os.path.join(tmp, "new.sh")
        with open(new_sh, "wb") as fh:
            fh.write(b"a\r\nb\r\n")
        handle({"tool_name": "Write", "tool_input": {"file_path": new_sh}, "cwd": tmp})
        assert open(new_sh, "rb").read() == b"a\nb\n"
        new_bat = os.path.join(tmp, "run.bat")
        with open(new_bat, "wb") as fh:
            fh.write(b"@echo off\n:top\n")
        handle({"tool_name": "Write", "tool_input": {"file_path": new_bat}, "cwd": tmp})
        assert open(new_bat, "rb").read() == b"@echo off\r\n:top\r\n"
        # Mixed worktree over an LF blob under autocrlf: git's normalized
        # diff cannot see it, so the sweep must find and fix it.
        subprocess.run(["git", "-C", tmp, "config", "core.autocrlf", "true"], check=True, capture_output=True)
        sweep_file = os.path.join(tmp, "sweep.py")
        with open(sweep_file, "wb") as fh:
            fh.write(b"a\nb\n")
        subprocess.run(["git", "-C", tmp, "add", "sweep.py"], check=True, capture_output=True)
        subprocess.run(["git", "-C", tmp, "commit", "-qm", "sweep"], check=True, capture_output=True)
        with open(sweep_file, "wb") as fh:
            fh.write(b"a\nb\r\n")
        assert any(os.path.abspath(p) == os.path.abspath(sweep_file) for p in _mixed_in_repo(tmp))
        got = handle({"tool_name": "Bash", "tool_input": {"command": "python -c \"open('other.py','w')\""}, "cwd": tmp})
        assert open(sweep_file, "rb").read() == b"a\nb\n", got
        subprocess.run(["git", "-C", tmp, "config", "core.autocrlf", "false"], check=True, capture_output=True)
        # Opt-out: a deliberate conversion stays.
        subprocess.run(["git", "-C", tmp, "config", "uabs.eolguard", "false"], check=True, capture_output=True)
        with open(crlf_file, "wb") as fh:
            fh.write(b"a\nb\n")
        assert handle({"tool_name": "Write", "tool_input": {"file_path": crlf_file}, "cwd": tmp}) == []
        assert open(crlf_file, "rb").read() == b"a\nb\n"
        # Binary files are never touched.
        subprocess.run(["git", "-C", tmp, "config", "uabs.eolguard", "true"], check=True, capture_output=True)
        binary = os.path.join(tmp, "blob.bin")
        with open(binary, "wb") as fh:
            fh.write(b"\0\n\r\n")
        assert fix_file(binary, tmp) == ""
        with open(os.path.join(tmp, "MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump({"files": {"win.ps1": {}, "unix.py": {}}}, fh)
        assert _manifest_listed(crlf_file, tmp) and not _manifest_listed(mixed_file, tmp)
        note = json.loads(answer([(crlf_file, "manifest")]))["hookSpecificOutput"]["additionalContext"]
        assert "MANIFEST-listed" in note and "generate_manifest" in note, note
        assert json.loads(answer([(crlf_file, "crlf")]))["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
        # At-cause notes: a version bump commit that leaves the release
        # inconsistent is reported by the commit's own tool call, once.
        subprocess.run(["git", "-C", tmp, "config", "uabs.eolguard", "true"], check=True, capture_output=True)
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
            assert cause_notes({"tool_name": "Write", "tool_input": {"file_path": crlf_file}, "cwd": tmp}) == []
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
    print("eol_guard selftest PASS")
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
        text = answer(handle(payload, raw), cause_notes(payload))
    except Exception as exc:  # never fail the tool call
        sys.stderr.write("eol_guard skipped: %s\n" % exc)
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
