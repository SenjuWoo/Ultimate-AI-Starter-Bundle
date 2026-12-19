"""Prompt-time workflow selection: one line naming the pipeline, injected without a model call.

Phase 2 shipped `task_route.py` as a CLI, which meant nobody used it. This hook is the
provider-facing half: Claude's `UserPromptSubmit` and Hermes' `pre_llm_call` both pass the
prompt to a command and inject its stdout as context, so the routing decision reaches the
model before it starts work.

It stays quiet on ordinary small work and speaks only when the choice actually changes
something - a lifecycle, an autonomous run, a requirements pass, or a specialist such as
security or game-modding. One line, no methodology prose, no second router.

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

HIGH_VALUE = {"capability-routing", "capability-profiles", "impeccable", "release-checklist",
              "visual-verification", "reliability-engineering", "software-design", "diagram-design",
              "repo-inbox", "systematic-debugging", "ci-convergence", "reverse-engineering"}


def _prompt(payload):
    text = payload.get("prompt") or payload.get("user_message") or ""
    if isinstance(text, list):  # Hermes sends multimodal parts
        text = " ".join(p if isinstance(p, str) else p["text"] for p in text
                        if isinstance(p, str) or (isinstance(p, dict) and
                        p.get("type", "text") in ("text", "input_text") and isinstance(p.get("text"), str)))
    return tr.request_text(text) if isinstance(text, str) else ""


# A host also fires the prompt hook for its own traffic: a finished background
# task, a CI event, the echo of a local command. Nobody asked for anything there,
# so a workflow suggestion would be advice about a message no person wrote.
MACHINE_MESSAGE = re.compile(
    r"^\s*(?:\[SYSTEM NOTIFICATION|<(?:task-notification|ci-monitor-event|side-sessions-event|"
    r"local-command-[a-z]+|system-reminder|command-name)\b)", re.I)


def line_for(prompt, provider=None):
    """The injection, or '' when the default lightweight path needs no announcement."""
    if not prompt.strip() or MACHINE_MESSAGE.match(prompt):
        return ""
    result = tr.route(prompt, provider=provider)
    speaks = result["primary"] != "lightweight" or bool(HIGH_VALUE & set(result["specialists"]))
    if not speaks:
        return ""
    parts = ["Workflow suggestion: %s" % result["primary"]]
    usable = list(dict.fromkeys(x["use"] for x in result["resolved"] if x["use"]))
    # A keyword classifier cannot know the project's state, permissions or
    # creative intent. Never inject invented approval checkpoints or mandates.
    suffix = ". Advisory only; follow the request and project evidence. Preserve creative scope."
    if result["recipes"]:
        parts.append("checks: " + ", ".join(result["recipes"][:3]))
    # Never truncate a skill identifier into the name of a different tool.
    selected = []
    for name in usable:
        candidate = "specialists: " + ", ".join([*selected, name])
        if len("; ".join([*parts, candidate]) + suffix) <= 240:
            selected.append(name)
        if len(selected) == 3:
            break
    if selected:
        parts.append("specialists: " + ", ".join(selected))
    return "; ".join(parts) + suffix


# Preview hint. The contract's PREVIEW BEFORE LOCK-IN rule sits deep in a long
# instruction file; this says it at the moment a short ask names a slow or
# hard-to-undo step. It names the rule and stays advisory: the classifier cannot
# know what was already shown or approved, so it never demands a stop.
LOCK_IN = re.compile(
    r"\b(re-?bak(?:e|ing)|bak(?:e|ing)|final render|render (?:the|all|every|out)\b|"
    r"train(?:ing)? (?:the |a |an |my )?(?:lora|model|checkpoint|embedding)|fine-?tun(?:e|ing)|"
    r"batch[- ](?:export|convert|process|render|generate)|bulk[- ](?:export|rename|edit|delete|convert)|"
    r"mass[- ](?:rename|edit|replace|delete)|migrat(?:e|ion)|overwrite|"
    r"regenerate (?:all|every)|rebuild (?:all|every|the whole)|publish|upload (?:it|this|to)|package (?:it|this|the))\b",
    re.I)
# An ask that opens with an approval is the go the preview was shown for.
APPROVAL = re.compile(
    r"^\W*(?:yes|yep|yeah|ok(?:ay)?|go(?: ahead)?|do it|approved?|looks? (?:good|great|fine)|lgtm|"
    r"ship it|continue|proceed|perfect|good)\b", re.I)
# Past this length the prompt is a pasted spec or template, which carries its own rule.
PREVIEW_MAX_CHARS = 1200


def preview_hint(prompt):
    """One line naming the lock-in step a short ask contains, else ''."""
    if not prompt.strip() or len(prompt) > PREVIEW_MAX_CHARS or MACHINE_MESSAGE.match(prompt):
        return ""
    if APPROVAL.match(prompt):
        return ""
    if tr.creative_request(prompt):
        return ""
    found = LOCK_IN.search(prompt)
    if not found:
        return ""
    return ("Lock-in step named (%s): show the cheapest real sample of the result and a rough time first, "
            "unless one was already approved (PREVIEW BEFORE LOCK-IN). Advisory only; small or "
            "cheap-to-redo work just runs." % found.group(1).lower()[:24])


# Repo inbox hint. Once a day per GitHub repository, tell the agent to read what is
# waiting there (TOOLS/repo_inbox.py) before it starts. This runs on every prompt, so
# the steady state is a few stat calls and one small file read: .git/config is read
# directly (no git process, no network) and the "already hinted" stamp is one file's
# mtime, so parallel sessions never race on a shared JSON document.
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
    if not prompt.strip() or MACHINE_MESSAGE.match(prompt):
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
    return ('Repo inbox: before work, run `python "%s" --json` once for %s and handle what is open '
            "(skill repo-inbox)." % (tool, repo))


# Once per session. The same advisory line re-injected on every turn of one job is
# repeated context the model already has; current Anthropic guidance asks for
# occasional reminders, not per-turn ones (measured 2026-12-17: one sync session
# got the identical line on all of its turns). A line is said again only when the
# suggestion changes. One stamp file per session id, so parallel sessions never
# race; stamps older than a day are swept on write.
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
        if not prompt.strip() or MACHINE_MESSAGE.match(prompt) or tr.creative_request(prompt):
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


def emit(raw, fmt="hermes", state_dir=None):
    try:
        payload = json.loads(raw or "{}")
    except ValueError:
        return ""
    if not isinstance(payload, dict):
        return ""
    prompt = _prompt(payload)
    text = line_for(prompt, provider="claude" if fmt == "claude" else "hermes")
    session = payload.get("session_id") or payload.get("sessionId") or payload.get("session")
    if isinstance(session, str) and _seen_in_session(session, text, state_dir):
        text = ""
    cwd = payload.get("cwd")
    hint = inbox_hint(prompt, cwd if isinstance(cwd, str) and cwd else None)
    watch = watch_hint(prompt, session if isinstance(session, str) else None, state_dir,
                       cwd if isinstance(cwd, str) and cwd else None)
    text = "\n".join(part for part in (text, preview_hint(prompt), hint, watch) if part)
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
    quiet = line_for("summarize this paragraph for me")
    loud = line_for("add oauth login with tests before merge")
    oauth_quiet = line_for("reduce AI token usage in the prompts")
    ok = quiet == "" and "lifecycle" in loud and oauth_quiet == ""
    ok = ok and "PREVIEW BEFORE LOCK-IN" in preview_hint("bake the lightmaps for the whole level")
    ok = ok and preview_hint("yes bake it") == "" and preview_hint("fix the typo in the readme") == ""
    ok = ok and line_for("fix the typo in the readme") == "" and "debug" in line_for("fix the failing test in the parser")
    # Never echo the prompt-derived text: a hook log is not a place for user input.
    print("PASS" if ok else "FAIL: quiet=%s lifecycle=%s token_quiet=%s"
          % (quiet == "", "lifecycle" in loud, oauth_quiet == ""))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Inject the chosen workflow at prompt time")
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
