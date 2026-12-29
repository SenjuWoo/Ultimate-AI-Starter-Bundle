"""Prompt-time hints: the skill that owns the job, and what waits in the project.

Claude's `UserPromptSubmit` and Hermes' `pre_llm_call` both pass the prompt to a
command and inject its stdout as context. This one says at most:

- the installed skill that owns the game, engine or tool the request names, or
  the project folder names (once per session and skill);
- on a session's first request, that the repository has not been read for open
  issues and alerts today, and that a watched upstream moved.

It suggests no workflow and no methodology: measured on 169 real prompts, such
lines fitted 10 to 12 times and pointed elsewhere 20 to 24 times. `uabs route`
still answers that question on demand.

    python task_router_hook.py hook --format claude   # JSON payload on stdin
    python task_router_hook.py wire all
    python task_router_hook.py self-check
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import task_route as tr  # noqa: E402


def _prompt(payload):
    text = payload.get("prompt") or payload.get("user_message") or ""
    if isinstance(text, list):  # Hermes sends multimodal parts
        text = " ".join(p if isinstance(p, str) else p["text"] for p in text
                        if isinstance(p, str) or (isinstance(p, dict) and
                        p.get("type", "text") in ("text", "input_text") and isinstance(p.get("text"), str)))
    return tr.request_text(text) if isinstance(text, str) else ""


# A host also fires the prompt hook for its own traffic: a finished background
# task, a CI event, the echo of a local command, the summary of a compacted chat.
MACHINE_MESSAGE = re.compile(
    r"^\s*(?:\[SYSTEM NOTIFICATION|This session is being continued from a previous|<(?:task-notification|ci-monitor-event|side-sessions-event|"
    r"local-command-[a-z]+|system-reminder|command-name)\b)", re.I)


def _is_request(prompt):
    return bool(prompt.strip()) and not MACHINE_MESSAGE.match(prompt)


def _markers(cwd):
    """The engine a project file in this folder names, else None (one folder, never a search)."""
    root = Path(cwd)
    try:
        if (root / "project.godot").is_file() or (root / "ProjectSettings" / "ProjectVersion.txt").is_file() \
                or any(root.glob("*.uproject")):
            return "game-dev-starter"
    except OSError:
        pass
    return None


OWNER_TEXT = 1500  # what follows in a longer prompt is pasted material


def owner_line(prompt, cwd=None, provider=None, session=None, state_dir=None):
    """One line naming the installed skill that owns this job, or ''.

    A game or tool named in the request decides, then the one the project folder
    is named after, then the general skill for a game or mod. Only a skill this
    provider can load is named, and each one once per session.
    """
    if not _is_request(prompt) or tr.creative_request(prompt):
        return ""
    named, where = tr.domain_skills(prompt[:OWNER_TEXT]), "this request"
    folder = tr.domain_skills(str(cwd)) if cwd else []
    if folder and (not named or folder[0] in named):  # a pasted plan names other games in passing
        named, where = folder[:1], "this project"
    if not named:
        named = tr.owner_skills(prompt[:OWNER_TEXT], cwd) or [m for m in (_markers(cwd) if cwd else None,) if m]
    if not named:
        return ""
    pool = tr.available_skills(provider, None, named)
    usable = [key for key in (tr._in_pool(name, pool) for name in named[:2]) if key]
    usable = [name for name in usable
              if not (isinstance(session, str) and _seen_in_session(session + "#owner:" + name, name, state_dir))]
    if not usable:
        return ""
    return "Skill that owns %s: %s. Load it before working if it is not loaded yet." % (where, ", then ".join(usable))


# Repo inbox hint. Once a day per GitHub repository, tell the agent to read what is
# waiting there (TOOLS/repo_inbox.py) before it starts. .git/config is read directly
# (no git process, no network) and the "already hinted" stamp is one file's mtime, so
# parallel sessions never race on a shared JSON document.
INBOX_TTL = 24 * 60 * 60
RE_GIT_ORIGIN = re.compile(r'(?ms)^[ \t]*\[remote[ \t]+"origin"\][ \t]*$(.*?)(?=^[ \t]*\[|\Z)')
RE_GIT_URL = re.compile(r"(?m)^[ \t]*url[ \t]*=[ \t]*(\S+)")
RE_GITHUB = re.compile(r"^(?:(?:https?|ssh|git)://(?:[^@/]+@)?github\.com(?::\d+)?/|[^@/\s]+@github\.com:)"
                       r"([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$", re.I)


def _state_dir():
    """The bundle's state folder, the same root ponytail_auto and the installer use."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "Ultimate-AI-Starter-Bundle")


def _git_config(start):
    """Path of the config that holds this work tree's remotes, or None outside a work tree."""
    here = os.path.abspath(start)
    while True:
        dot = os.path.join(here, ".git")
        if os.path.isdir(dot):
            return os.path.join(dot, "config")
        if os.path.isfile(dot):  # linked worktree or submodule: "gitdir: <path>"
            try:
                with open(dot, encoding="utf-8", errors="replace") as fh:
                    line = fh.readline().strip()
            except OSError:
                return None
            if not line.startswith("gitdir:"):
                return None
            gitdir = os.path.normpath(os.path.join(here, line[7:].strip()))
            common = os.path.join(gitdir, "commondir")
            if os.path.isfile(common):
                try:
                    with open(common, encoding="utf-8", errors="replace") as fh:
                        gitdir = os.path.normpath(os.path.join(gitdir, fh.readline().strip()))
                except OSError:
                    return None
            return os.path.join(gitdir, "config")
        parent = os.path.dirname(here)
        if parent == here:
            return None
        here = parent


def github_origin(start):
    """'owner/name' when `start` is inside a work tree whose origin is on github.com."""
    config = _git_config(start)
    if not config:
        return None
    try:
        with open(config, encoding="utf-8", errors="replace") as fh:
            text = fh.read(65536)
    except OSError:
        return None
    section = RE_GIT_ORIGIN.search(text)
    url = RE_GIT_URL.search(section.group(1)) if section else None
    m = RE_GITHUB.match(url.group(1).strip('"')) if url else None
    return "%s/%s" % (m.group(1), m.group(2)) if m else None


def _inbox_tool():
    """Installed copy beside task_state.py first, then the checkout's TOOLS folder."""
    for candidate in (HERE.parent / "tools" / "repo_inbox.py", HERE.parent / "repo_inbox.py"):
        if candidate.is_file():
            return candidate
    return None


def inbox_hint(prompt, cwd=None, state_dir=None, now=None):
    """One line naming the inbox tool, at most once per repository per 24 hours, else ''."""
    import time
    if not _is_request(prompt):
        return ""
    # Not work: a creative deliverable (the router's own test). No hint for a story.
    if tr.creative_request(prompt):
        return ""
    try:
        repo = github_origin(cwd or os.getcwd())
    except (OSError, ValueError):
        return ""
    if not repo:
        return ""
    state = state_dir or _state_dir()
    stamp = os.path.join(state, "repo-inbox-hints", repo.replace("/", "__").lower())
    now = time.time() if now is None else now
    try:
        if now - os.stat(stamp).st_mtime < INBOX_TTL:
            return ""
    except OSError:
        pass
    tool = _inbox_tool()
    # Never create the bundle's top-level state folder from a hook: inside an MSIX
    # app that write lands in a redirect copy no other process sees (msix_redirect.py).
    # A folder inside an existing top-level folder is written for real.
    if tool is None or not os.path.isdir(state):
        return ""
    try:
        os.makedirs(os.path.dirname(stamp), exist_ok=True)
        with open(stamp, "a", encoding="ascii"):
            pass
        os.utime(stamp, (now, now))
    except OSError:
        return ""  # unrecorded means it would repeat every prompt; stay quiet instead
    return ("Repo inbox: before work, run `uabs inbox --json` once for %s and handle what is open "
            "(skill repo-inbox)." % repo)


# Once per session. A line the model already has is repeated context. One stamp file
# per session and subject, so parallel sessions never race; stamps older than a day
# are swept on write.
SESSION_TTL = 24 * 60 * 60


def _seen_in_session(session_id, line, state_dir=None, now=None):
    """True when this exact line was already injected in this session (then stay quiet)."""
    import hashlib
    import time
    if not session_id or not line:
        return False
    state = state_dir or _state_dir()
    if not os.path.isdir(state):
        return False
    folder = os.path.join(state, "router-session-lines")
    key = hashlib.sha256(str(session_id).encode("utf-8", "replace")).hexdigest()[:24]
    digest = hashlib.sha256(line.encode("utf-8")).hexdigest()
    stamp = os.path.join(folder, key)
    try:
        with open(stamp, encoding="ascii") as handle:
            if handle.read().strip() == digest:
                return True
    except OSError:
        pass
    now = time.time() if now is None else now
    try:
        os.makedirs(folder, exist_ok=True)
        with open(stamp, "w", encoding="ascii") as handle:
            handle.write(digest)
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            try:
                if now - os.stat(path).st_mtime > SESSION_TTL:
                    os.remove(path)
            except OSError:
                pass
    except OSError:
        pass
    return False


# Upstream watch. Once per session, one line naming updates the bundle or a forge has
# not adopted yet (TOOLS/upstream_watch.py). The hint only reads a cached file and
# never touches the network; when the cache is old it starts a background scan that
# also drops a lesson in each owner's inbox. Any failure here is silence, never a
# broken prompt.
WATCH_ADVICE = (" Adopt each update through its documented procedure (the row's adopt) before related "
                "work and bump tested in the same commit.")


def _watch_module():
    """upstream_watch from the installed tools folder, else this checkout's TOOLS."""
    mod = sys.modules.get("upstream_watch")
    if mod is not None:
        return mod
    import importlib.util
    for candidate in (HERE.parent / "tools" / "upstream_watch.py", HERE.parent / "upstream_watch.py"):
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location("upstream_watch", str(candidate))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            sys.modules["upstream_watch"] = mod
            return mod
    return None


def watch_hint(prompt, session=None, state_dir=None, cwd=None):
    """The watch line plus what to do with it, once per session, else ''."""
    try:
        if not _is_request(prompt) or tr.creative_request(prompt):
            return ""
        mod = _watch_module()
        line = mod.hint_line(cwd=cwd) if mod is not None else ""
        if not line:
            return ""
        line += WATCH_ADVICE
        # Its own stamp key: the router line's stamp holds one digest per session.
        if isinstance(session, str) and _seen_in_session(session + "#upstream-watch", line, state_dir):
            return ""
        return line
    except Exception:  # noqa: BLE001 - a watch failure must never break a prompt
        return ""


def _guard_hermes():
    """Put the Hermes gateway guard back when a Hermes update removed it. Silent, never raises."""
    try:
        import hermes_gateway_guard
        hermes_gateway_guard.repair_if_missing()
    except Exception:  # noqa: BLE001 - a repair failure must never break a prompt
        pass


def emit(raw, fmt="hermes", state_dir=None):
    try:
        payload = json.loads(raw or "{}")
    except ValueError:
        return ""
    if not isinstance(payload, dict):
        return ""
    prompt = _prompt(payload)
    session = payload.get("session_id") or payload.get("sessionId") or payload.get("session")
    session = session if isinstance(session, str) and session else None
    cwd = payload.get("cwd")
    cwd = cwd if isinstance(cwd, str) and cwd else None
    parts = [owner_line(prompt, cwd, "claude" if fmt == "claude" else "hermes", session, state_dir)]
    # What waits in the project is said with a session's first real request.
    if _is_request(prompt) and not tr.creative_request(prompt) and not (
            session and _seen_in_session(session + "#started", "started", state_dir)):
        parts += [inbox_hint(prompt, cwd, state_dir), watch_hint(prompt, session, state_dir, cwd)]
        _guard_hermes()
    text = "\n".join(part for part in parts if part)
    if not text:
        return ""
    if fmt == "claude":
        return json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                   "additionalContext": text}})
    return json.dumps({"context": text})


def _claude_settings():
    import os
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))
    return base / "settings.json"


def _hermes_config():
    import os
    # The installer asks `hermes config path` once (~4 s per ask) and passes the
    # answer down; a value that is not an existing config.yaml is ignored.
    given = os.environ.get("UABS_HERMES_CONFIG", "").strip()
    if given and Path(given).name == "config.yaml" and Path(given).is_file():
        return Path(given)
    try:
        out = subprocess.run(["hermes", "config", "path"], capture_output=True, text=True, timeout=20)
        candidate = Path(out.stdout.strip())
        if candidate.is_file():
            return candidate
    except Exception:
        pass
    import os
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    fallback = local / "hermes" / "config.yaml"
    return fallback if fallback.is_file() else None


def wire_claude(enable=True):
    import ponytail_auto as pa
    return pa.wire_claude_script(Path(__file__), enable=enable, settings=_claude_settings())


def _hermes_configs():
    """Root config plus every named profile, so a desktop profile is not left blind."""
    configs = []
    root = _hermes_config()
    if root:
        configs.append(root)
    import os
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "hermes"
    default = base / "config.yaml"
    if default.is_file() and default not in configs:
        configs.append(default)
    profiles = base / "profiles"
    if profiles.is_dir():
        for candidate in sorted(profiles.glob("*/config.yaml")):
            if candidate not in configs:
                configs.append(candidate)
    return configs


def wire_hermes(enable=True):
    """Reuse Ponytail's Hermes writer: same YAML round-trip, same allowlist approval."""
    sys.path.insert(0, str(HERE))
    try:
        import ponytail_auto as pa
    except Exception as exc:
        return ["ponytail_auto.py unavailable (%s); Hermes hook not wired" % exc]
    actions = []
    for config in _hermes_configs():
        try:
            for action in pa.wire_hermes_script(Path(__file__), enable=enable, config=config):
                actions.append("%s: %s" % (config.parent.name, action))
        except Exception as exc:
            # T151 (8.58.0): a broken secondary profile config (an external
            # writer left a duplicate key) is skipped with a warning, as the
            # dependency check already does; the primary config stays fatal.
            if config.parent.parent.name.lower() == "profiles":
                actions.append("WARNING %s: skipped, config unreadable (%s); repair it and re-run the installer"
                               % (config.parent.name, type(exc).__name__))
                continue
            raise RuntimeError("Hermes hook wiring failed for %s" % config) from exc
    return actions or ["Hermes config not found; hook not wired"]


def self_check():
    """Prove both directions with real payloads, not by inspecting code."""
    import tempfile
    from unittest import mock
    with tempfile.TemporaryDirectory(prefix="uabs-router-") as tmp:
        os.makedirs(os.path.join(tmp, "Ultimate-AI-Starter-Bundle"))

        def said(prompt, cwd=tmp, session="s"):
            return owner_line(prompt, cwd, "claude", session, os.path.join(tmp, "Ultimate-AI-Starter-Bundle"))

        with mock.patch.object(tr, "available_skills", lambda provider, home, wants: {name: "provider" for name in wants}):
            checks = {
                "owner": "rimworld-forge" in said("make a rimworld mod that adds a gun"),
                "once": said("another rimworld mod please") == "",
                "folder": "marvelrivals-forge" in said("fix the texture", os.path.join(tmp, "Marvel-Rivals skins")),
                "plain": said("summarize this paragraph for me") == "" and said("Looks fine I think") == "",
                "story": said("write a story about a minecraft player", session="t") == "",
                "machine": said("<task-notification>rimworld</task-notification>", session="t") == "",
            }
    # Never echo the prompt-derived text: a hook log is not a place for user input.
    failed = [name for name, ok in checks.items() if not ok]
    print("PASS" if not failed else "FAIL: " + ", ".join(failed))
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Name the owner skill and waiting project work at prompt time")
    ap.add_argument("command", choices=("hook", "wire", "status", "self-check"))
    ap.add_argument("target", nargs="?", default="all", choices=("all", "claude", "hermes"))
    ap.add_argument("--format", default="hermes", choices=("hermes", "claude"))
    ap.add_argument("--event", default="pre_llm_call")
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args(argv)

    if args.command == "hook":
        # Bytes decoded as utf-8-sig: a BOM-prefixed payload is still JSON, and the
        # console code page never decides how the prompt is read.
        sys.stdout.write(emit(sys.stdin.buffer.read().decode("utf-8-sig", "replace"), args.format))
        return 0
    if args.command == "self-check":
        return self_check()
    if args.command == "wire":
        actions = []
        if args.target in ("all", "claude"):
            actions += wire_claude(enable=not args.remove)
        if args.target in ("all", "hermes"):
            actions += wire_hermes(enable=not args.remove)
        for action in actions:
            print(action)
        return 0
    print(json.dumps({"claude": str(_claude_settings()), "hermes": str(_hermes_config()),
                      "script": str(Path(__file__).resolve())}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
