#!/usr/bin/env python3
"""Keep AI attribution out of commits at the git level, whoever makes them.

The PreToolUse gate only sees commands an agent runs through a hooked tool. A
commit made by an app button, an IDE, a cloud session, another provider or a
message file never passes it. Git's own hooks do: every commit runs
`commit-msg`, every push runs `pre-push`.

    attribution_guard.py --commit-msg <file>   strip attribution lines in place
    attribution_guard.py --pre-push            refuse a push that carries one
    attribution_guard.py --strip-head          amend HEAD without them
    attribution_guard.py --install <repo>      add both hooks to another repository
    attribution_guard.py --selftest

`--commit-msg` never blocks a commit (it edits the message and exits 0).
`--pre-push` blocks only on a positive match and prints the exact fix. Any
error is silence and exit 0: a broken guard must never stop work.

The pattern is completeness_gate.ATTRIBUTION, imported so the three callers
(PreToolUse gate, these hooks, the selftests) can never disagree.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ZERO = "0" * 40
SHIMS = {
    "commit-msg": '#!/bin/sh\n# Strip AI attribution lines from the commit message (never blocks).\n'
                  '"{python}" "{guard}" --commit-msg "$1"\nexit 0\n',
    "pre-push": '#!/bin/sh\n# Refuse a push that carries an AI attribution trailer.\n'
                '"{python}" "{guard}" --pre-push "$@" || exit 1\n',
}


def pattern():
    sys.path.insert(0, str(HERE))
    from completeness_gate import ATTRIBUTION  # noqa: PLC0415 - deliberate late import
    return ATTRIBUTION


def strip_message(text: str) -> tuple[str, int]:
    """The message without attribution lines, and how many were removed."""
    rx = pattern()
    kept, removed = [], 0
    for line in text.splitlines():
        if not line.lstrip().startswith("#") and rx.search(line):
            removed += 1
        else:
            kept.append(line)
    if not removed:
        return text, 0
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept) + "\n", removed


def git(args: list[str], cwd: Path | None = None) -> str:
    try:
        out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.decode("utf-8", "replace") if out.returncode == 0 else ""


def mode_commit_msg(path: str) -> int:
    target = Path(path)
    raw = target.read_bytes()
    text = raw.decode("utf-8", "replace")
    cleaned, removed = strip_message(text)
    if removed:
        newline = "\r\n" if b"\r\n" in raw else "\n"
        target.write_bytes(cleaned.replace("\n", newline).encode("utf-8"))
        sys.stderr.write(f"attribution_guard: removed {removed} AI attribution line(s) from the commit message\n")
    return 0


def outgoing(lines: list[str]) -> list[str]:
    """Short SHAs of commits about to be pushed that carry an attribution line."""
    rx = pattern()
    bad: list[str] = []
    for line in lines:
        parts = line.split()
        if len(parts) < 4 or parts[1] == ZERO:
            continue  # malformed, or a branch deletion
        local, remote = parts[1], parts[3]
        rng = [f"{remote}..{local}"] if remote != ZERO else [local, "--not", "--remotes"]
        log = git(["log", "-n", "500", "--format=%H%x00%B%x01", *rng])
        for record in log.split("\x01"):
            sha, _, body = record.strip().partition("\x00")
            if sha and rx.search(body) and sha[:8] not in bad:
                bad.append(sha[:8])
    return bad


def mode_pre_push(stdin_text: str) -> int:
    bad = outgoing(stdin_text.splitlines())
    if not bad:
        return 0
    me = Path(__file__).resolve().as_posix()
    sys.stderr.write(
        "Push refused: commit(s) " + ", ".join(bad) + " carry an AI attribution trailer.\n"
        f'Strip them, then push again:\n  git rebase <base> -x "python \\"{me}\\" --strip-head"\n'
        f'(one commit: python "{me}" --strip-head)\n')
    return 1


def _remove_tree(path: Path) -> None:
    """Delete a scratch repository; git marks its objects read-only on Windows."""
    def writable_then_retry(function, target, _error):
        try:
            os.chmod(target, stat.S_IWRITE)
            function(target)
        except OSError:
            pass
    try:
        shutil.rmtree(path, onexc=writable_then_retry)
    except TypeError:  # Python before 3.12 has no onexc
        shutil.rmtree(path, onerror=writable_then_retry)
    except OSError:
        pass


def mode_strip_head() -> int:
    body = git(["log", "-1", "--format=%B"])
    cleaned, removed = strip_message(body)
    if not removed:
        return 0
    # --only: the message is rewritten, staged work stays out of the commit.
    done = subprocess.run(["git", "commit", "--amend", "--only", "--allow-empty", "--no-verify", "-F", "-"],
                          input=cleaned.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if done.returncode:
        sys.stderr.write(done.stderr.decode("utf-8", "replace"))
    return done.returncode


def mode_install(repo: str) -> int:
    """Add the two hooks to another repository; an existing hook is never replaced."""
    root = Path(repo)
    top = git(["rev-parse", "--show-toplevel"], root).strip()
    if not top:
        print(f"not a git repository: {repo}")
        return 1
    configured = git(["config", "core.hooksPath"], root).strip()
    if configured:  # relative values resolve against the work tree, as git does
        hooks = Path(configured).expanduser()
        hooks = hooks if hooks.is_absolute() else Path(top) / hooks
    else:
        hooks = Path(git(["rev-parse", "--absolute-git-dir"], root).strip()) / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    guard, python = Path(__file__).resolve().as_posix(), Path(sys.executable).as_posix()
    code = 0
    for name, body in SHIMS.items():
        target = hooks / name
        if target.exists():
            if "attribution_guard.py" in target.read_text(encoding="utf-8", errors="replace"):
                print(f"already armed: {target}")
                continue
            print(f"kept your existing {target}; add this line to it:\n  " + body.splitlines()[2].format(python=python, guard=guard))
            code = 2
            continue
        target.write_bytes(body.format(python=python, guard=guard).encode("utf-8"))
        print(f"armed: {target}")
    return code


def selftest() -> int:
    import contextlib
    import io
    import tempfile
    failures: list[str] = []

    def expect(cond: bool, label: str) -> None:
        if not cond:
            failures.append(label)

    trailer = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
    cleaned, removed = strip_message("fix the map\n\nbody line\n\n" + trailer + "\n")
    expect(removed == 1 and cleaned == "fix the map\n\nbody line\n", "trailer stripped, body and subject kept")
    footer = "\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)"
    expect(strip_message("x\n\n" + footer + "\n" + trailer + "\n")[1] == 2, "footer and trailer both stripped")
    expect(strip_message("x\n\nhttps://claude.ai/code/session_01ABC\n")[1] == 1, "session link stripped")
    human = "x\n\nCo-authored-by: Jane Dev <jane@example.com>\n"
    expect(strip_message(human) == (human, 0), "a human co-author is kept")
    for person in ("Devin Carter <devin.carter@example.com>", "Jules Verne <jules@example.com>",
                   "Jane Doe <jane@devinsoft.com>", "Anna Cursor <a@example.com>", "Claude Monet <claude@example.com>",
                   "Claude <claude.dupont@example.com>", "Jules Max <jm@example.com>",
                   "Devin Carter <devin.carter@anthropic.com>", "Jane Doe <mynoreply@anthropic.com>",
                   "Jane Doe <jane+Copilot@users.noreply.github.com>", "Jane Doe <jane@example.com> noreply@anthropic.com"):
        line = "x\n\nCo-authored-by: " + person + "\n"
        expect(strip_message(line) == (line, 0), "a person who shares a tool's name is kept: " + person)
    for tool in ("Claude <noreply@anthropic.com>", "Claude", "Claude Code <noreply@anthropic.com>",
                 "Claude Opus 4.5 (1M context) <noreply@anthropic.com>", "Cursor Agent <cursoragent@cursor.com>",
                 "Copilot <175728472+Copilot@users.noreply.github.com>", "GitHub Copilot", "Gemini 2.5 Pro",
                 "Devin AI <158243242+devin-ai-integration[bot]@users.noreply.github.com>", "aider (gpt-4o) <aider@aider.chat>",
                 "Codex <noreply@openai.com>", "claude[bot] <209825114+claude[bot]@users.noreply.github.com>",
                 "github-copilot[bot] <1+github-copilot[bot]@users.noreply.github.com>", "OpenAI Codex <codex@openai.com>",
                 "Copilot Autofix powered by AI <62310815+github-advanced-security[bot]@users.noreply.github.com>",
                 "Gemini Code Assist <noreply@google.com>", "Kimi K2.5 <noreply@moonshot.cn>", "Claude <claude@anthropic.com>",
                 "Jules <noreply@google.com>"):
        expect(strip_message("x\n\nCo-authored-by: " + tool + "\n")[1] == 1, "a tool's credit line is stripped: " + tool)
    expect(strip_message("x\n\nAssisted-by: Claude Code\nSigned-off-by: Claude <noreply@anthropic.com>\n")[1] == 2,
           "other trailer keys that credit a tool are stripped")
    expect(strip_message("x\n\nSigned-off-by: Jane Dev <jane@example.com>\n")[1] == 0, "a human sign-off is kept")
    expect(strip_message("x\n\nGenerated textures with Blender.\n")[1] == 0, "ordinary prose is kept")
    expect(strip_message("x\n# " + trailer + "\n")[1] == 0, "git comment lines are left alone")

    tmp = Path(tempfile.mkdtemp(prefix="uabs-attr-"))
    old = os.getcwd()
    try:
        env = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        git(["init", "-q", str(tmp)])
        os.chdir(tmp)
        git(["config", "core.hooksPath", ".git/hooks"])  # never a machine-wide hooks folder
        for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
            git(["config", key, value])  # --strip-head commits with the repository's own identity
        with contextlib.redirect_stdout(io.StringIO()):
            expect(mode_install(str(tmp)) == 0, "hooks install into a fresh repository")
            expect(mode_install(str(tmp)) == 0, "a second install is a no-op")
        (tmp / "a.txt").write_text("a\n", encoding="utf-8")
        git(["add", "-A"])
        git([*env, "commit", "-q", "-m", "first\n\n" + trailer])
        expect(trailer not in git(["log", "-1", "--format=%B"]), "a real commit loses the trailer via commit-msg")
        (tmp / "a.txt").write_text("b\n", encoding="utf-8")
        git(["add", "-A"])
        git([*env, "commit", "-q", "--no-verify", "-m", "second\n\n" + trailer])
        head = git(["rev-parse", "HEAD"]).strip()
        expect(outgoing([f"refs/heads/x {head} refs/heads/x {ZERO}"]) == [head[:8]], "pre-push names the bypassed commit")
        subprocess.run(["git", *env, "commit", "--amend", "--allow-empty", "--no-verify", "-q", "-F", "-"],
                       input=strip_message(git(["log", "-1", "--format=%B"]))[0].encode("utf-8"), capture_output=True)
        head = git(["rev-parse", "HEAD"]).strip()
        expect(outgoing([f"refs/heads/x {head} refs/heads/x {ZERO}"]) == [], "a stripped history pushes clean")
        expect(outgoing([f"refs/heads/x {ZERO} refs/heads/x {head}"]) == [], "a branch deletion is ignored")
        (tmp / "a.txt").write_text("c\n", encoding="utf-8")
        git(["add", "-A"])
        git([*env, "commit", "-q", "--no-verify", "-m", "third\n\n" + trailer])
        (tmp / "staged.txt").write_text("s\n", encoding="utf-8")
        git(["add", "-A"])
        with contextlib.redirect_stderr(io.StringIO()):
            expect(mode_strip_head() == 0 and trailer not in git(["log", "-1", "--format=%B"]), "--strip-head rewrites the message")
        expect("staged.txt" not in git(["show", "--name-only", "--format=", "HEAD"]), "--strip-head leaves staged work out of the commit")
    finally:
        os.chdir(old)
        _remove_tree(tmp)

    for line in failures:
        print("FAIL: " + line)
    print("attribution_guard selftest: " + ("FAIL" if failures else "PASS"))
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in args:
        return selftest()
    if "--install" in args:
        return mode_install(args[args.index("--install") + 1])
    try:
        if "--commit-msg" in args:
            return mode_commit_msg(args[args.index("--commit-msg") + 1])
        if "--pre-push" in args:
            return mode_pre_push(sys.stdin.read())
        if "--strip-head" in args:
            return mode_strip_head()
    except Exception:  # fail open: a broken guard must never stop a commit or push
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
