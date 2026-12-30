#!/usr/bin/env python3
"""Refuse to call a release finished while it is demonstrably half-done.

The failure this exists for is not stupidity, it is literalism. An agent told
"push the fix" pushes the fix: it bumps the version, commits, pushes, cuts a
release, and never touches the README or the changelog, because nobody asked it
to. The work is wrong in a way the agent cannot see, and the user finds out
later.

Prose does not fix this. Every provider's instructions already say "be
thorough", and it still happens. So this is a control, not a reminder: a
`PreToolUse` hook that refuses the push, and a `Stop` hook that refuses to end
the turn, while a release is internally inconsistent.

Design rules, in priority order:

1. **Precision over recall.** A gate that cries wolf gets disabled, and then it
   protects nothing. Every check here fires only on hard evidence, and the whole
   thing stays silent otherwise. It is better to miss a stale doc than to block
   a correct push.
2. **Cheap.** No network, no model call, no repo walk. It reads a handful of
   files and a few git objects. Token cost is zero when clean, and one short
   paragraph when it fires.
3. **Fail open.** Any error, any unknown shape, any non-repo: exit 0 and say
   nothing. A broken gate must never be able to stop work.

The trigger is deliberately narrow: it only engages when the *declared version
itself changed* in what is being pushed, published or committed. Editing a
package.json that also holds the version is ordinary work. A command that commits
and then pushes is judged on the working tree, because its commit does not exist
yet when the hook runs.

Modes
-----
    completeness_gate.py --pre     PreToolUse: deny a push/release
    completeness_gate.py --stop    Stop: keep the turn going (`--kimi`: answer in Kimi's form)
    completeness_gate.py --selftest

Wire it with Install-Completeness-Gate.ps1. Claude and Grok read the
Claude-compatible hook shape. Hermes is merged by hermes_wire.py, Kimi by
kimi_wire.py. Antigravity's Stop payload is recognised and translated here.
Codex is not wired: its hook trust stays with the operator.
"""
from __future__ import annotations

import os
import sys

# Fast exit before the heavier imports. A host spawns this file for every shell
# call and almost none of them can concern it, so the first test runs on the raw
# payload bytes with only os and sys loaded. It is a superset test: it may pass an
# irrelevant payload on to the real checks, never drop a relevant one.
_NEEDLES = (b"push", b"publish", b"release", b"upload", b"uthored", b"enerated",
            b"commit", b"gh pr", b"gh issue", b"claude.ai/code")
_RAW = None  # payload bytes the prefilter already consumed


_NOOP_JSON = '{}'  # this host's "nothing to say" reply


def _read_stdin(timeout: float = 2.0) -> bytes:
    """Read the hook payload from stdin without ever blocking the host.

    `sys.stdin.read()` waits for EOF. A host that spawns the hook but never
    closes the pipe (Grok CLI 1.0.4 does not) leaves that read hanging until
    the host's own hook timeout fires -- measured at 60s per turn. Every field
    is optional, so time-box the read and continue without the payload.
    """
    import threading
    # Shared with the reader thread: on a timeout the bytes that already arrived
    # are used, not thrown away with a result the thread never got to publish.
    chunks: list = []

    def slurp() -> None:
        # os.read on the raw fd, not sys.stdin.read: a thread parked inside
        # sys.stdin's BufferedReader holds that object's lock, and interpreter
        # shutdown then blocks trying to finalise it -- which reintroduces the
        # exact hang this function exists to avoid.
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


def _has_unicode_escape(raw: bytes) -> bool:
    """True for a real JSON \\uXXXX escape, which could spell a needle invisibly.

    A Windows path such as C:\\\\Users is an escaped backslash followed by a
    letter, not an escape, so the backslashes before each match are counted.
    """
    at = raw.find(b"\\u")
    while at != -1:
        start = at
        while start > 0 and raw[start - 1] == 0x5C:
            start -= 1
        if (at - start) % 2 == 0:
            return True
        at = raw.find(b"\\u", at + 2)
    return False


if __name__ == "__main__" and "--pre" in sys.argv[1:] and "--selftest" not in sys.argv[1:]:
    _RAW = _read_stdin()
    _low = _RAW.lower()
    # Only the tool input is inspected later. Starting at its key keeps the
    # host's own cwd and transcript paths from matching on every call. Every
    # key a gate may read its command from is listed, so the earliest one wins.
    _keys = [_at for _at in (_low.find(b'"tool_input"'), _low.find(b'"toolinput"'),
                             _low.find(b'"args"')) if _at >= 0]
    _scope = _low[min(_keys):] if _keys else _low
    if not any(_needle in _scope for _needle in _NEEDLES) and not _has_unicode_escape(_scope):
        if b'"toolcall"' in _low or b'"hookeventname"' in _low:
            sys.stdout.write(_NOOP_JSON + "\n")
            sys.stdout.flush()
        os._exit(0)

import json
import re
import subprocess
import threading
from pathlib import Path


# Stop-gate scope (8.58.0). A Stop/pre_verify finding used to re-fire on every
# later turn for files and commits that predate the session, so agents met the
# same stale block at the end of each turn and learned to ignore it. Now a
# finding is reported only for work newer than the session start, and only once.
SESSION_FALLBACK_SECONDS = 4 * 3600


def session_start(payload: dict) -> float:
    """Creation time of the host transcript, else a 4-hour window."""
    import time
    tp = payload.get("transcript_path") or payload.get("transcriptPath")
    if isinstance(tp, str) and tp:
        try:
            st = os.stat(tp)
            return min(st.st_ctime, st.st_mtime)
        except OSError:
            pass
    return time.time() - SESSION_FALLBACK_SECONDS


def first_report(gate: str, key: str) -> bool:
    """True the first time this exact finding is seen in seven days; False on a repeat.

    One empty file per finding. Creating it exclusively is atomic, so parallel
    sessions cannot lose each other's entries, as they did in one shared JSON file.
    """
    import hashlib
    import time
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    folder = Path(base) / "Ultimate-AI-Starter-Bundle" / "state" / "stop-gate-seen"
    stamp = folder / hashlib.sha256((gate + "|" + key).encode("utf-8")).hexdigest()[:24]
    keep = time.time() - 7 * 86400
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.iterdir():
            try:
                if old.stat().st_mtime < keep:
                    old.unlink()
            except OSError:
                pass
        os.close(os.open(stamp, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False
    except OSError:
        pass  # fail open: report without remembering
    return True


TIMEOUT = 10

# Files that conventionally declare the product version, in the order we trust
# them. Each entry is (relative path, regex with one capture group).
VERSION_SOURCES: list[tuple[str, str]] = [
    ("VERSION.txt", r"^[A-Za-z][A-Za-z .-]*?([0-9]+\.[0-9]+\.[0-9]+)\s*$"),
    ("VERSION", r"^\s*v?([0-9]+\.[0-9]+\.[0-9]+)\s*$"),
    ("CURRENT.txt", r"^\s*v?([0-9]+\.[0-9]+\.[0-9]+)\s*$"),
    ("package.json", r'"version"\s*:\s*"([0-9]+\.[0-9]+\.[0-9]+)"'),
    ("pyproject.toml", r'^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"'),
    ("Cargo.toml", r'^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"'),
]

CHANGELOG_NAMES = ("CHANGELOG.md", "CHANGELOG.txt", "CHANGES.md", "HISTORY.md")
README_NAMES = ("README.md", "README.txt", "README.rst")

# Extensions that mean "this was a real change", not a note to self.
CODE_SUFFIXES = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".c", ".h", ".cpp", ".hpp",
    ".cs", ".java", ".rb", ".php", ".swift", ".kt", ".ps1", ".psm1", ".sh", ".bat",
    ".psc", ".pas", ".lua", ".sql",
}

# git's own options between `git` and the subcommand: `git -C dir push`, `git -c a=b commit`.
_WORD = r"""(?:[^\s"']|"[^"]*"|'[^']*')+"""  # one shell word; a quantifier nested in it backtracks exponentially
_GIT_VALUE_OPT = r"(?:-[cC]|--(?:git-dir|work-tree|namespace|config-env))"
_GIT_OPTS = (r"(?:\s+(?:" + _GIT_VALUE_OPT + r"\s+" + _WORD
             + r"|(?!" + _GIT_VALUE_OPT + r"\s)-[\w-]+(?:=" + _WORD + r")?))*\s+")
GIT_PUSH = re.compile(r"\bgit" + _GIT_OPTS + r"push\b")
GIT_COMMIT = re.compile(r"\bgit" + _GIT_OPTS + r"commit(?![\w.-])")
# A push that publishes nothing: a rehearsal, or the deletion of a branch or tag.
_EMPTY_PUSH = re.compile(r"(?:^|\s)(?:--delete|-d|--dry-run|-n)(?=\s|$)")
PUSH_PATTERNS = (
    GIT_PUSH,
    re.compile(r"\bgh\s+release\s+create\b"),
    re.compile(r"\bnpm\s+publish\b"),
    re.compile(r"\btwine\s+upload\b"),
    re.compile(r"\bcargo\s+publish\b"),
)


def run(args: list[str], cwd: Path) -> str:
    try:
        # stdin=DEVNULL, never inherited: read_input's reader thread may still
        # be parked on fd 0 when the host left the pipe open, and a child that
        # inherits that handle deadlocks on Windows instead of returning.
        done = subprocess.run(args, cwd=str(cwd), capture_output=True,
                              encoding="utf-8", errors="replace",
                              timeout=TIMEOUT, shell=False,
                              stdin=subprocess.DEVNULL)
    except Exception:
        return ""
    return done.stdout if done.returncode == 0 else ""


def text_at(root: Path, rel: str, rev: str | None) -> str | None:
    """A file's text in a commit, or in the working tree when rev is None; None when it is not there."""
    if rev is None:
        try:
            return (root / rel).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            return None
    return run(["git", "show", rev + ":" + rel], root).lstrip("\ufeff") or None


def repo_root(start: Path) -> Path | None:
    out = run(["git", "rev-parse", "--show-toplevel"], start).strip()
    return Path(out) if out else None


def version_change(root: Path, base: str, head: str | None) -> tuple[str, str, str] | None:
    """(old, new, source file) when the declared version differs between base and head, else None.

    This is the whole trigger. The first source that declares a version decides, as
    a reader would; a file that merely holds an unchanged version says nothing.
    """
    for rel, pattern in VERSION_SOURCES:
        if not (root / rel).is_file():
            continue
        found = re.search(pattern, text_at(root, rel, head) or "", re.M)
        if not found:
            continue
        before = re.search(pattern, text_at(root, rel, base) or "", re.M)
        if before and before.group(1) != found.group(1):
            return before.group(1), found.group(1), rel
        return None
    return None


def base_revision(root: Path, head: str | None, published: bool) -> str:
    """The commit the outgoing work is compared with: for a push the upstream branch (every
    unpushed commit counts, not only the last), for a publish the previous tag, else the parent."""
    parent = "HEAD" if head is None else "HEAD~1"
    if published:
        return run(["git", "describe", "--tags", "--abbrev=0", parent], root).strip() or parent
    return run(["git", "rev-parse", "--verify", "--quiet", "@{u}"], root).strip() or parent


# A version, and not the front of a longer dotted number: "127.0.0" inside the
# address 127.0.0.1 is not one.
VERSION_TOKEN = r"(?<![0-9.])([0-9]+\.[0-9]+\.[0-9]+)(?![0-9]|\.[0-9])"


def first_existing(root: Path, names: tuple[str, ...]) -> Path | None:
    for name in names:
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


def mentions_version(text: str, version: str) -> bool:
    return re.search(r"(?<![0-9.])" + re.escape(version) + r"(?![0-9]|\.[0-9])", text) is not None


def uncommitted_code(root: Path) -> list[str]:
    """Code changes that will NOT be in the commit being made.

    Porcelain status is two columns, XY: X is index-vs-HEAD, Y is
    worktree-vs-index. A staged file with a clean worktree (Y == ' ') is going
    into the very next commit, so it is not missing from the release -- and
    flagging it blocks the commit that completes the release. Only unstaged
    work (Y != ' ') is genuinely being left behind.
    """
    # No optional locks: a status that refreshes the index makes the agent's own
    # `git add` fail with "index.lock exists" when both run at once.
    out = run(["git", "--no-optional-locks", "status", "--porcelain"], root)
    dirty = []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        status, name = line[:2], line[3:].strip().strip('"')
        if status == "??":
            continue
        if status[1] == " ":
            continue
        # Renames render as "old -> new"; judge the destination path.
        if " -> " in name:
            name = name.split(" -> ", 1)[1]
        if Path(name).suffix.lower() in CODE_SUFFIXES:
            dirty.append(name)
    return dirty


def findings(root: Path, base: str = "HEAD~1", head: str | None = "HEAD") -> list[str]:
    """The concrete inconsistencies of a release between two states; [] when the version did not change.

    head=None judges the working tree: the command commits before it pushes.
    """
    changed = version_change(root, base, head)
    if not changed:
        return []
    previous, version, source = changed
    problems: list[str] = []

    changelog = first_existing(root, CHANGELOG_NAMES)
    if changelog is not None and not mentions_version(text_at(root, changelog.name, head) or "", version):
        written = head is not None and mentions_version(text_at(root, changelog.name, None) or "", version)
        problems.append(
            f"{changelog.name}'s entry for {version} is written but not committed." if written else
            f"{changelog.name} has no entry for {version} (declared in {source}). "
            f"Add what changed in this release before publishing it."
        )

    readme = first_existing(root, README_NAMES)
    if readme is not None:
        # Only complain when the README still carries the version this release
        # replaced. Any other dotted number in it (a dependency, a game build,
        # an address) says nothing about this release.
        stated = re.findall(VERSION_TOKEN, (text_at(root, readme.name, head) or "")[:4000])
        if previous in stated and version not in stated:
            problems.append(
                f"{readme.name} still says {previous} while {source} says {version}. "
                f"Update it or remove the version from it."
            )

    # "Done" is not "good": where a project keeps a quality record, the release
    # carries one for the version it ships. A project without the file (a scrubbed
    # public export, a repository of another practice) is not asked for one.
    quality = text_at(root, "QUALITY.md", head)
    if quality is not None:
        found = re.search(r"(?m)^Version:[ \t]*v?([0-9]+\.[0-9]+\.[0-9]+)", quality)
        assessed = found.group(1) if found else ""
        if assessed != version:
            problems.append(
                f"QUALITY.md assesses {assessed or 'no version'}, not {version}. Re-assess this release "
                f"from evidence and run `uabs quality check`.")

    dirty = uncommitted_code(root) if head is not None else []
    if dirty:
        shown = ", ".join(dirty[:5]) + (f", +{len(dirty) - 5} more" if len(dirty) > 5 else "")
        problems.append(f"uncommitted source changes are not in this release: {shown}")

    return problems


def parse_payload(raw: bytes) -> dict:
    """Payload bytes as a dict; empty when absent or malformed."""
    text = raw.decode("utf-8-sig", "replace")
    try:
        return json.loads(text) if text.strip() else {}
    except Exception:
        return {}


def read_input(timeout: float = 2.0) -> dict:
    """The hook payload as a dict; empty when absent, late or malformed."""
    return parse_payload(_RAW if _RAW is not None else _read_stdin(timeout))


def command_text(payload: dict) -> str:
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    if isinstance(tool_input, dict):
        for key in ("command", "cmd", "script", "input"):
            value = tool_input.get(key)
            if isinstance(value, str):
                return value
    return ""


# AI attribution (8.58.0). A host may tell the model to append a co-author
# trailer or a "Generated with" footer; the operator wants neither, and prose
# alone lost to the host's reminder on at least one pushed commit. This is the
# control: deny the commit/PR text that carries one, and deny a push while an
# unpushed commit still does. Same tool list as Strip-AI-Attribution.py (a test
# keeps the two equal). attribution_guard.py applies the same pattern from
# git's own commit-msg and pre-push hooks, for commits no agent tool call made.
_AI = (r"(?:Claude(?:\s+Code)?|ChatGPT|OpenAI|Anthropic|Gemini|(?:GitHub\s+)?Copilot|Grok|Codex|Kimi|Hermes"
       r"|Cursor|Aider|Antigravity|Windsurf|Devin|Jules|GPT-?\d[\w.-]*|Amazon\s+Q)")
# A credit trailer names a tool, not a person who shares its name or whose
# address contains it: "Devin Carter", "Jules Verne" and jane@devinsoft.com stay.
# It counts when the address is one a tool signs with (inside <>), when the
# name is a bot account ("claude[bot]"), or when the whole name is the tool plus
# product words ("Claude Opus 4.5 (1M context)", "OpenAI Codex CLI"). A tool
# name that is also a first name counts alone only with no address, a no-reply
# address or its vendor's domain. Text after a closing quote is the rest of a
# shell command, so a trailer inside `-m "..."` is seen whatever follows it.
_AI_PERSON = r"(?:Claude|Devin|Jules|Hermes|Kimi)"
_AI_PRODUCT = (r"(?:code|ai|agent|bot|assistant|assist|cli|opus|sonnet|haiku|fable|mythos|gpt[\w.-]*|[vk]?\d[\w.-]*"
               r"|\([^)\n]*\)|\[[^\]\n]*\])")
_AI_WORD = r"(?:" + _AI + r"|" + _AI_PRODUCT + r"|pro|max|mini|flash|preview|developer)"
_AI_BOT = r"[\w-]*(?:claude|copilot|codex|gemini|cursor|devin|jules|openai|chatgpt|aider|windsurf|grok|kimi)[\w-]*\[bot\]"
_AI_MAIL = (r"(?:(?<![\w.+-])(?:noreply@anthropic\.com|noreply@openai\.com|codex@openai\.com|cursoragent@cursor\.com"
            r"|aider@aider\.chat)|\d+\+Copilot@users\.noreply\.github\.com|" + _AI_BOT + r")")
_AI_VENDOR = r"(?:anthropic\.com|claude\.ai|claude\.com|cognition\.ai|google\.com|moonshot\.cn|moonshot\.ai|nousresearch\.com)"
_AI_END = r"[ \t]*(?:['\")][^\n]*)?\r?$"
_AI_TAIL = r"[ \t]*(?:<[^>\n]*>)?" + _AI_END
COAUTHOR = (r"(?:co-authored-by|assisted-by|signed-off-by|generated-by):[ \t]*(?:"
            r"[^\n<]*<[^>\n]*" + _AI_MAIL + r"[^>\n]*>"
            + r"|" + _AI_BOT + _AI_TAIL
            + r"|Copilot[ \t]+Autofix[^\n]*"
            + r"|" + _AI_PERSON + r"[ \t]+" + _AI_PRODUCT + r"(?:[ \t]+" + _AI_WORD + r")*" + _AI_TAIL
            + r"|" + _AI_PERSON + r"[ \t]*<(?:no-?reply[^>\n]*|[^>\n]*@(?:[\w-]+\.)*" + _AI_VENDOR + r")>" + _AI_END
            + r"|" + _AI_PERSON + _AI_END
            + r"|(?!" + _AI_PERSON + r"\b)" + _AI + r"(?:[ \t]+" + _AI_WORD + r")*" + _AI_TAIL + r")")


def remove_tree(path) -> None:
    """Delete a scratch folder, read-only files included (git marks its objects so on Windows)."""
    import shutil
    import stat

    def writable_then_retry(function, target, _error):
        try:
            os.chmod(target, stat.S_IWRITE)
            function(target)
        except OSError:
            pass
    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=writable_then_retry)
        else:
            shutil.rmtree(path, onerror=writable_then_retry)
    except OSError:
        pass
ATTRIBUTION = re.compile(
    r"(?im)^[ \t'\"]*(?:" + COAUTHOR
    + r"|(?:\U0001F916\s*)?generated\s+(?:with|by)\s+\[?" + _AI + r"\b"
    r"|https://claude\.ai/code/\S+\s*$)")
ATTRIBUTION_CMD = re.compile(r"\b(?:git" + _GIT_OPTS + r"(?:commit|tag|merge)|gh\s+(?:pr|release|issue)\s+(?:create|edit|comment))\b")
# A message handed over as a file never shows its text in the command.
_MESSAGE_FILE = re.compile(
    r"""(?:\s-F\s+|\s--(?:file|body-file|notes-file)(?:\s+|=))(?:"([^"]+)"|'([^']+)'|([^\s;&|]+))""")


def message_file_text(text: str, cwd: Path, tool: str = "") -> str:
    """Contents of the message files a commit/PR command names (bounded, best effort)."""
    found, base = [], None
    for k, match in enumerate(_MESSAGE_FILE.finditer(text)):
        if k == 0:
            base = acting_folder(text, cwd, "WORK", tool)
        target = next(group for group in match.groups() if group)
        if target == "-":
            continue
        try:
            path = Path(target).expanduser()
            if not path.is_absolute():
                if base is None:
                    continue
                path = base / path
            if path.is_file() and path.stat().st_size <= 262144:
                found.append(path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
    return "\n".join(found)


def _deny(reason: str) -> dict:
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}


def acting_repo(text: str, cwd: Path, wanted: str, tool: str = "") -> Path | None:
    """The repository a push, commit or publish of the command acts on; None when there is none or the command does not
    show which. `cd X && git push` publishes X, not the folder the session happens to be in."""
    folder = acting_folder(text, cwd, wanted, tool)
    return repo_root(folder) if folder else None


_said = []  # the line below is said once


def acting_folder(text: str, cwd: Path, wanted: str, tool: str = "") -> Path | None:
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        import shell_walk
        return shell_walk.act_folder(text, cwd, getattr(shell_walk, wanted), tool)
    except Exception as exc:
        if not _said:
            _said.append(True)
            print("completeness_gate: shell_walk.py beside it did not answer (" + type(exc).__name__ + "), so the folder a "
                  "command works in is unknown and its push, publish and commit checks were skipped", file=sys.stderr)
        return None


def empty_push(text: str) -> bool:
    """True when every push in the command is a rehearsal or a deletion."""
    pushes = [re.split(r"[;&|\n]", text[m.end():], maxsplit=1)[0] for m in GIT_PUSH.finditer(text)]
    return bool(pushes) and all(_EMPTY_PUSH.search(rest) for rest in pushes)


def attribution_decision(text: str, cwd: Path, tool: str = "") -> dict | None:
    if ATTRIBUTION_CMD.search(text):
        if ATTRIBUTION.search(text):
            return _deny("The operator does not want AI attribution in commits, PRs or releases. "
                         "Remove the Co-Authored-By / 'Generated with' / session-link line and run the command again.")
        if ATTRIBUTION.search(message_file_text(text, cwd, tool)):
            return _deny("The message file this command passes carries an AI attribution line the operator does "
                         "not want. Remove the Co-Authored-By / 'Generated with' / session-link line from that "
                         "file and run the command again.")
    if not GIT_PUSH.search(text) or empty_push(text):
        return None
    root = acting_repo(text, cwd, "PUSH", tool)
    if root is None:
        return None
    upstream = run(["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], root).strip()
    # New branch: only commits no remote has yet (pushed history is not ours to fix).
    rng = [upstream + "..HEAD"] if upstream else ["HEAD", "--not", "--remotes"]
    log = run(["git", "log", "-n", "200", "--format=%H%x00%B%x01", *rng], root)
    bad = []
    for record in log.split("\x01"):
        sha, _, body = record.strip().partition("\x00")
        if sha and ATTRIBUTION.search(body):
            bad.append(sha[:8])
    if not bad:
        return None
    me = Path(__file__).resolve().with_name("attribution_guard.py").as_posix()
    fix = (f'git rebase {upstream} -x "python \\"{me}\\" --strip-head"' if upstream else
           f'python "{me}" --strip-head   (amends HEAD; repeat per commit)')
    return _deny("Unpushed commit(s) " + ", ".join(bad) + " carry an AI attribution trailer the operator does "
                 "not want. Strip it before pushing: " + fix + " - then push again.")


def pre_decision(payload: dict, cwd: Path) -> dict | None:
    """The PreToolUse answer for one payload, or None to stay silent."""
    text = command_text(payload)
    if not text:
        return None
    tool = str(payload.get("tool_name") or payload.get("toolName") or "")
    attributed = attribution_decision(text, cwd, tool)
    if attributed:
        return attributed
    acts = [found for found in (pattern.search(text) for pattern in PUSH_PATTERNS) if found]
    published = any(found.re is not GIT_PUSH for found in acts)
    if not acts or (not published and empty_push(text)):
        return None
    root = acting_repo(text, cwd, "PUBLISH", tool)
    if root is None:
        return None
    committing = GIT_COMMIT.search(text)
    head = None if committing and committing.start() < max(found.start() for found in acts) else "HEAD"
    problems = findings(root, base_revision(root, head, published), head)
    if not problems:
        return None
    reason = ("This release is not finished:\n- " + "\n- ".join(problems) +
              "\nFix those, then run the same command again.")
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}


def mode_pre(payload: dict, cwd: Path) -> int:
    answer = pre_decision(payload, cwd)
    if answer:
        print(json.dumps(answer))
    return 0


def payload_cwd(payload: dict) -> Path:
    # A host may report cwd in a shape this interpreter cannot resolve (a POSIX
    # path under Windows, for one). Falling back keeps the gate working instead
    # of silently disabling it, which is the failure mode that matters.
    reported = payload.get("cwd")
    return Path(reported) if reported and Path(reported).is_dir() else Path(os.getcwd())


def answer_pre(raw: bytes) -> dict | None:
    """The --pre answer for payload bytes already read, or None.

    The one --pre path: main() prints it, pre_tool_hook.py calls it in-process.
    Any error is silence, exactly as the standalone process fails open.
    """
    try:
        payload = parse_payload(raw)
        return pre_decision(payload, payload_cwd(payload))
    except Exception:
        return None


def post_commit_notice(payload: dict, cwd: Path, command: str = "") -> str:
    """The Stop gate's findings, said right after the commit that caused them.

    PostToolUse (post_tool_hook.py) calls this once a shell command has committed.
    Waiting for the end of the turn meant the finding arrived after the agent
    had closed its checklist. The Stop gate still blocks once if it is ignored.
    """
    tool = str(payload.get("tool_name") or payload.get("toolName") or "")
    root = acting_repo(command, cwd, "WORK", tool) if command else repo_root(cwd)
    if root is None and command:  # the host may report the folder the command ended in: `cd sub && git commit`
        ended = Path(os.path.normpath(cwd))
        if any(acting_folder(command, start, "WORK", tool) == ended for start in list(ended.parents)[:4]):
            root = repo_root(ended)
    if root is None:
        return ""
    problems = findings(root)
    if not problems:
        return ""
    try:
        committed = float(run(["git", "log", "-1", "--format=%ct", "HEAD"], root).strip() or 0)
    except ValueError:
        committed = 0.0
    if committed and committed < session_start(payload):
        return ""
    head = run(["git", "rev-parse", "HEAD"], root).strip()
    if not first_report("completeness-post", str(root) + "|" + head + "|" + "|".join(problems)):
        return ""
    return ("release check (the version changed): " + "; ".join(problems) +
            ". Fix these now, while the step is open; the end-of-turn gate blocks on the same list.")


def _antigravity_stop(payload: dict) -> bool:
    # Only its Stop payload has these; Grok's camelCase one has neither.
    return "terminationReason" in payload or "continuationActive" in payload


def _normalize_antigravity_stop(payload: dict) -> dict:
    """Antigravity's Stop payload under the names stop_reason() reads.

    NO_TOOL_CALL is a turn the model finished itself; after an error, a cancel
    or a used-up limit there is no turn to continue.
    """
    folders = payload.get("workspacePaths")
    ended = payload.get("terminationReason") or ""
    root = payload.get("rootConversationId")
    return {
        "cwd": payload.get("cwd") or (folders[0] if isinstance(folders, list) and folders else ""),
        "transcript_path": payload.get("transcriptPath"),
        "stop_hook_active": bool(payload.get("continuationActive")),
        "reason": "end_turn" if ended == "NO_TOOL_CALL" else ended,
        "agent_id": "subagent" if root and root != payload.get("conversationId") else "main",
    }


def _format_stop(reason: str | None, host: str) -> str:
    """The answer in the host's own form; '' is silence.

    Antigravity parses strictly and wants a `decision` in every answer: `continue`
    keeps the turn going, any other value ends it. Kimi ignores a top-level
    `decision` and blocks a Stop on the fields that deny a tool call.
    """
    if host == "antigravity":
        return json.dumps({"decision": "continue", "reason": reason} if reason else {"decision": "allow"})
    if not reason:
        return ""
    if host == "kimi":
        return json.dumps({"hookSpecificOutput": {"hookEventName": "Stop", "permissionDecision": "deny",
                                                  "permissionDecisionReason": reason}})
    return json.dumps({"decision": "block", "reason": reason})


def mode_stop(payload: dict, kimi: bool = False) -> int:
    host = "kimi" if kimi else "antigravity" if _antigravity_stop(payload) else ""
    try:
        if host == "antigravity":
            payload = _normalize_antigravity_stop(payload)
        # Both fire Stop for a subagent too. Its end is its caller's business.
        child = host and payload.get("agent_id") not in (None, "", "main")
        reason = None if child else stop_reason(payload, payload_cwd(payload))
    except Exception:
        reason = None  # fail open, always
    answer = _format_stop(reason, host)
    if answer:
        print(answer)
    return 0


def stop_reason(payload: dict, cwd: Path) -> str | None:
    """Why the turn must go on, or None to let it end."""
    # Never fight a turn that is already being kept alive by this gate, and
    # never speak on the session-end fire, which has no turn left to continue.
    # Claude Code and Codex send stop_hook_active on the fire our own block
    # caused; reading only the camelCase spelling re-blocked a finished turn
    # until the host's consecutive-block cap.
    if payload.get("stop_hook_active") or payload.get("stopHookActive"):
        return None
    if payload.get("reason") not in (None, "", "end_turn"):
        return None
    root = repo_root(cwd)
    if root is None:
        return None
    # A release commit older than this session is not this turn's work.
    try:
        committed = float(run(["git", "log", "-1", "--format=%ct", "HEAD"], root).strip() or 0)
    except ValueError:
        committed = 0.0
    if committed and committed < session_start(payload):
        return None
    # Every commit not pushed yet, then the last one alone (it may be pushed already).
    problems = findings(root, base_revision(root, "HEAD", False)) or findings(root)
    if not problems:
        return None
    head = run(["git", "rev-parse", "HEAD"], root).strip()
    if not first_report("completeness", str(root) + "|" + head + "|" + "|".join(problems)):
        return None
    return ("You changed the version but the release is inconsistent:\n- " +
            "\n- ".join(problems) +
            "\nFinish those now rather than leaving them for the user to find.")


def selftest() -> int:
    import tempfile

    ok = True
    tmp = Path(tempfile.mkdtemp(prefix="gate-selftest-"))
    try:
        run(["git", "init", "-q"], tmp)
        run(["git", "config", "user.email", "t@example.invalid"], tmp)
        run(["git", "config", "user.name", "t"], tmp)
        (tmp / "VERSION.txt").write_text("Thing 1.0.0\n", encoding="utf-8")
        (tmp / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n- first\n", encoding="utf-8")
        (tmp / "README.md").write_text("# Thing 1.0.0\n", encoding="utf-8")
        (tmp / "QUALITY.md").write_text("Version: 1.0.0\n", encoding="utf-8")
        run(["git", "add", "-A"], tmp)
        run(["git", "commit", "-qm", "init"], tmp)

        if findings(tmp):
            print("FAIL: a consistent release must be silent"); ok = False

        # Bump the version and nothing else: the exact reported failure.
        (tmp / "VERSION.txt").write_text("Thing 1.1.0\n", encoding="utf-8")
        run(["git", "add", "-A"], tmp)
        run(["git", "commit", "-qm", "bump"], tmp)
        problems = findings(tmp)
        if not any("CHANGELOG.md" in p for p in problems):
            print("FAIL: missing changelog entry not detected"); ok = False
        if not any("README.md" in p for p in problems):
            print("FAIL: stale README version not detected"); ok = False
        if not any("QUALITY.md assesses 1.0.0" in p for p in problems):
            print("FAIL: a release without a fresh quality assessment not detected"); ok = False

        # Written but not committed is said as such.
        (tmp / "CHANGELOG.md").write_text("# Changelog\n\n## 1.1.0\n- x\n\n## 1.0.0\n- first\n", encoding="utf-8")
        if not any("written but not committed" in p for p in findings(tmp)):
            print("FAIL: an uncommitted changelog entry not named"); ok = False

        # Fix all three: silent again, looking back over both commits.
        (tmp / "CHANGELOG.md").write_text("# Changelog\n\n## 1.1.0\n- x\n\n## 1.0.0\n- first\n", encoding="utf-8")
        (tmp / "README.md").write_text("# Thing 1.1.0\n", encoding="utf-8")
        (tmp / "QUALITY.md").write_text("Version: 1.1.0\n", encoding="utf-8")
        run(["git", "add", "-A"], tmp)
        run(["git", "commit", "-qm", "docs"], tmp)
        if findings(tmp, "HEAD~2") or findings(tmp):
            print(f"FAIL: should be silent once consistent: {findings(tmp, 'HEAD~2')}"); ok = False

        # A commit that does not change the version never triggers the gate, not
        # even when it edits the file that holds the version.
        (tmp / "VERSION.txt").write_text("Thing 1.1.0\n\n", encoding="utf-8")
        (tmp / "QUALITY.md").write_text("Version: 1.0.0\n", encoding="utf-8")
        run(["git", "commit", "-qam", "touch the version file"], tmp)
        if findings(tmp):
            print(f"FAIL: an unchanged version is not a release: {findings(tmp)}"); ok = False
        (tmp / "app.py").write_text("x = 1\n", encoding="utf-8")
        run(["git", "add", "-A"], tmp)
        run(["git", "commit", "-qm", "code"], tmp)
        (tmp / "app.py").write_text("x = 2\n", encoding="utf-8")
        if findings(tmp):
            print("FAIL: ordinary work must never trigger the gate"); ok = False

        # Arm the gate again, then stage a code change. Staged work IS the
        # commit being made, so the gate must stay silent -- otherwise it
        # blocks the very commit that completes the release.
        (tmp / "VERSION.txt").write_text("Thing 1.2.0\n", encoding="utf-8")
        (tmp / "CHANGELOG.md").write_text(
            "# Changelog\n\n## 1.2.0\n- y\n\n## 1.1.0\n- x\n\n## 1.0.0\n- first\n", encoding="utf-8")
        (tmp / "README.md").write_text("# Thing 1.2.0\n", encoding="utf-8")
        (tmp / "QUALITY.md").unlink()
        run(["git", "add", "-A"], tmp)
        run(["git", "commit", "-qm", "bump 1.2.0"], tmp)
        if findings(tmp):
            print(f"FAIL: a project without a quality record is not asked for one: {findings(tmp)}"); ok = False
        (tmp / "app.py").write_text("x = 3\n", encoding="utf-8")
        run(["git", "add", "app.py"], tmp)
        if any("uncommitted source" in p for p in findings(tmp)):
            print("FAIL: staged code is in the commit being made, not missing from it"); ok = False

        # Genuinely unstaged work must still be caught.
        (tmp / "app.py").write_text("x = 4\n", encoding="utf-8")
        if not any("uncommitted source" in p for p in findings(tmp)):
            print("FAIL: unstaged code change must still be reported"); ok = False

        # `git commit && git push`: the commit does not exist yet, so the working
        # tree is judged; a rehearsal and a deletion publish nothing.
        run(["git", "commit", "-qam", "code"], tmp)
        (tmp / "VERSION.txt").write_text("Thing 1.3.0\n", encoding="utf-8")
        for command, loud in (("git commit -am 1.3.0 && git push", True), ("git push", False),
                              ("git commit -am 1.3.0 && git push --dry-run", False),
                              ("git push origin --delete old", False)):
            answer = pre_decision({"tool_name": "Bash", "tool_input": {"command": command}}, tmp)
            if bool(answer) != loud:
                print(f"FAIL: {command!r} answered {answer}"); ok = False

        # Not a repo at all.
        plain = Path(tempfile.mkdtemp(prefix="gate-plain-"))
        try:
            if repo_root(plain) is not None and findings(plain):
                print("FAIL: non-repo must be silent"); ok = False
        finally:
            remove_tree(plain)
    finally:
        remove_tree(tmp)

    print("completeness gate self-test: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main() -> int:
    args = set(sys.argv[1:])
    if "--selftest" in args:
        return selftest()
    if "--pre" in args:
        answer = answer_pre(_RAW if _RAW is not None else _read_stdin())
        if answer:
            print(json.dumps(answer))
        return 0
    if "--stop" in args:
        return mode_stop(read_input(), "--kimi" in args)
    return 0


if __name__ == "__main__":
    # Hard watchdog, armed before anything else runs. Some hosts (Grok) wedge
    # the whole session when they have to kill a hook at the host timeout, so
    # this process must never be alive to be killed: whatever hangs - a stalled
    # git, a network drive, a pipe the host never closed - the process exits
    # quietly first. Budgets sit under every host's timeout (Grok/Claude/Codex
    # allow 15s pre / 30s stop, Hermes 20/40).
    _budget = 120 if "--selftest" in sys.argv else (25 if "--stop" in sys.argv else 10)
    _watchdog = threading.Timer(_budget, os._exit, args=(0,))
    _watchdog.daemon = True
    _watchdog.start()
    try:
        _code = main()
    except SystemExit as _exc:
        _code = _exc.code if isinstance(_exc.code, int) else 0
    except Exception:
        _code = 0  # fail open, always
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass
    # os._exit, not SystemExit: read_input's reader thread may still be parked
    # on a stdin pipe the host never closed, and a normal shutdown waits on it.
    os._exit(_code if isinstance(_code, int) else 0)
