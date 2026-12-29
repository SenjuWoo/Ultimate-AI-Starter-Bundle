"""Decide Ponytail's mode outside the model, deterministically.

The model is not asked to choose a mode, and nothing here calls a model. A short
rule set reads the operator's prompt plus two small config files and emits the
exact instruction the next request will carry, or nothing at all.

The operator's selected mode is authoritative; this hook acts only in AUTO.
Within AUTO, the priority order is:

1. An explicit request in the prompt wins ("stop ponytail", "ponytail lite").
2. A choice made earlier in the same session sticks, so a mode does not flip
   between turns of one job.
3. A project file (`.ponytail.json`) wins over classification.
   Classification runs only in an existing project (a commit or a STATE.md).
4. Otherwise the classifier runs, and its default answer is OFF.
5. ULTRA is only ever produced by an explicit request.

The classifier is deliberately dull: keyword families plus a "concrete token"
test (a path, a code fence, an error signature, an issue or line number). A
prompt that cannot prove it is a narrow fix stays OFF, because a wrong LITE on a
creative or architectural request costs the operator the thing they wanted.

Hook contract (Hermes `pre_llm_call`, Claude `UserPromptSubmit`): JSON on stdin,
`{"context": "..."}` on stdout. Any error exits 0 with no output, so a broken
install can never block a turn.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LEVELS = ("off", "lite", "full", "ultra")
STATE_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Ultimate-AI-Starter-Bundle"
STATE = STATE_DIR / "ponytail-auto.json"
SESSION_TTL = 12 * 60 * 60

# One instruction per level. This is the text the model receives; a test asserts
# that the level token and its rule body arrive together.
RULES = {
    "lite": (
        "Build exactly what was asked; name the smaller alternative in one line and let the user pick. "
        "Shortest diff, no new abstraction, option or dependency. Fix the root cause once and check the callers. "
        "One small test or self-check for non-trivial logic. End with one line: what you skipped, and any risk."
    ),
    "full": (
        "Solve the whole problem with the least new code. Read the task and the code it touches; list every place the change must reach "
        "(callers, tests, fixtures, config, exports) and what it could break. Take the first option that fully works: skip what need not exist, "
        "reuse what the codebase has, then the standard library, then an installed dependency, then one line, then the minimum that works. "
        "No abstraction, option or 'for later' code nobody asked for; deletion beats addition; keep the existing structure. "
        "Never cut validation at trust boundaries, error handling that prevents data loss, security, or anything the user asked for. "
        "Lazy code without its check is unfinished: one small test for non-trivial logic. End with one line: what you skipped or did not check, and any risk."
    ),
    "ultra": (
        "As FULL, and also question the request itself: before building, push back on any part the need does not justify."
    ),
}
PREFIX = "PONYTAIL MODE"

# Prompt-level control. Parsed before anything else, case-insensitively.
RE_OFF = re.compile(r"(?:^|[\s.])(?:stop ponytail|ponytail off|normal mode|disable ponytail)\b", re.I)
RE_MODE = re.compile(r"(?:/ponytail|ponytail)\s+(lite|full|ultra)\b", re.I)
RE_LAZY = re.compile(r"\b(be lazy|simplest solution|yagni|smallest change|minimal change)\b", re.I)

RE_CREATIVE = re.compile(
    r"\b(story|stories|poem|scene|chapter|novel|character|characters|dialogue|lore|brainstorm|"
    r"ideas?|design|mockup|mock-up|concept|mood ?board|poster|logo|thumbnail|video|compose|"
    r"write me|write a|draft|marketing|tagline|pitch|essay|article|script for)\b", re.I)
RE_ARCHITECTURE = re.compile(r"\b(architecture|architectural|from scratch|"
                             r"major rework|redesign|new product|whole system)\b", re.I)
RE_AMBIGUOUS = re.compile(
    r"^\s*(what|why|how|should|can|could|would|is|are|do|does|thoughts|opinions?)\b|"
    r"\bwhat do you think\b|\bshould i\b|\bhow would you\b", re.I)
RE_SIMPLIFY = re.compile(
    r"\b(simplify|refactor (?:this|it|the)|de-?dupe|duplicat(?:e|ed|ion)|dead code|over-?engineer\w*|"
    r"reduce (?:the )?(?:code|complexity|size)|make it (?:smaller|simpler)|clean ?up)\b", re.I)
RE_FIX = re.compile(
    r"\b(fix|fixes|fixed|typo|rename|bump|patch|revert|hotfix|crash(?:es|ed)?|regression|"
    r"broken|fails?|failing|failure|traceback|exception|error|bug)\b|"
    r"\b\w*(?:Error|Exception)\b|\bexit code\b|\bbuild fails?\b", re.I)
# Compiler / toolchain codes such as MSB3073 or C1083: concrete evidence of a real
# failure, even when the prompt names no file.
RE_CODE = re.compile(r"\b[A-Z]{2,}\d{3,}\b")
RE_ARTIFACT = re.compile(
    r"\b(manifest|changelog|release notes?|readme|docs?|documentation|version|tests?|suite|workflow|installer)\b", re.I)
RE_MAINT = re.compile(
    r"\b(changelog|release notes?|regenerate|refresh the manifest|update the docs|version bump|"
    r"bump (?:the )?version|add (?:the )?missing test|wire up)\b", re.I)

# Proof that the prompt points at something real. Without one, a fix request is
# still ambiguous: "fix it" names no artifact and stays OFF.
RE_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\.{0,2}/)[\w.\-/\\]+|\b[\w-]+\.(?:ps1|psm1|py|js|ts|tsx|cs|cpp|h|rs|go|md|json|ya?ml|toml|ini|xaml|xaml\.cs|bat|cmd)\b")
RE_ISSUE = re.compile(r"(?:#\d{1,6}|\bline \d+\b|\bcommit [0-9a-f]{7,40}\b|\bv?\d+\.\d+\.\d+\b)", re.I)
RE_FENCE = re.compile(r"```")
RE_STACK = re.compile(r"(?:Traceback \(most recent call last\)|at [\w.$]+\([\w.]+:\d+\)|Exit code:?\s*\d+|\bE[A-Z]{3,}\b)")


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _project_config(start: Path | None = None) -> dict:
    """Nearest `.ponytail.json` at or above the working directory."""
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        candidate = folder / ".ponytail.json"
        if candidate.is_file():
            data = _load_json(candidate)
            data["_path"] = str(candidate)
            return data
    return {}


def _established(start: Path | None = None) -> bool:
    """True when the working directory belongs to an existing project.

    Lean mode helps maintenance and hurts invention, so automatic activation
    needs proof that there is something to maintain: a Git work tree with at
    least one commit, or a STATE.md at or above the folder. File checks only -
    no subprocess on the per-turn path.
    """
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / "STATE.md").is_file():
            return True
        git = folder / ".git"
        if git.is_file():
            return True  # a linked worktree or submodule exists because commits do
        if git.is_dir():
            try:
                head = (git / "HEAD").read_text(encoding="utf-8").strip()
            except OSError:
                return False
            if not head.startswith("ref: "):
                return bool(head)  # detached at a commit
            ref = head[5:].strip()
            if (git / ref).is_file():
                return True
            try:
                return ref in (git / "packed-refs").read_text(encoding="utf-8")
            except OSError:
                return False
    return False


def _ts(entry: dict) -> float:
    """A session's timestamp; a hand-edited or foreign value counts as expired."""
    try:
        return float(entry.get("ts", 0))
    except (TypeError, ValueError):
        return 0.0


def _write_atomic(path: Path, text: str) -> None:
    """Write through a temp file and os.replace, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _session_state(session_id: str | None, mode: str | None = None) -> dict | None:
    # STATE is also the global config (max, auto). An existing file that cannot be
    # read must not be rewritten from {}: that would drop every non-session key.
    readable = True
    if STATE.exists():
        try:
            loaded = json.loads(STATE.read_text(encoding="utf-8-sig"))
            data = loaded if isinstance(loaded, dict) else {}
            readable = isinstance(loaded, dict)
        except (OSError, ValueError):
            data, readable = {}, False
    else:
        data = {}
    sessions = data.get("sessions") if isinstance(data.get("sessions"), dict) else {}
    now = time.time()
    sessions = {k: v for k, v in sessions.items() if isinstance(v, dict) and now - _ts(v) < SESSION_TTL}
    if mode is not None and session_id:
        if not readable:
            return None  # keep the operator's file; the session choice is just not remembered
        sessions[session_id] = {"mode": mode, "ts": now}
        data["sessions"] = sessions
        _write_atomic(STATE, json.dumps(data, indent=1) + "\n")
        return None
    return sessions.get(session_id or "")


def _cap(mode: str, ceiling: str) -> str:
    order = {m: i for i, m in enumerate(LEVELS)}
    return mode if order.get(mode, 0) <= order.get(ceiling, 2) else ceiling


def classify(prompt: str) -> tuple[str, str]:
    """The deterministic decision for one prompt. Never returns ultra."""
    text = (prompt or "").strip()
    if not text:
        return "off", "empty prompt"

    concrete = bool(RE_PATH.search(text) or RE_ISSUE.search(text) or RE_FENCE.search(text)
                    or RE_STACK.search(text) or RE_CODE.search(text))
    creative = bool(RE_CREATIVE.search(text))
    simplify = bool(RE_SIMPLIFY.search(text))
    fix = bool(RE_FIX.search(text))
    maint = bool(RE_MAINT.search(text))
    question = bool(RE_AMBIGUOUS.search(text))

    if creative or RE_ARCHITECTURE.search(text):
        return "off", "creative, architectural or exploratory request"
    if question and not (concrete and (fix or maint)):
        return "off", "open question without a concrete target"
    if simplify and not creative:
        return "full", "requested simplification"
    if maint and (concrete or RE_ARTIFACT.search(text)):
        return "full", "well-defined maintenance"
    if fix and concrete:
        return "lite", "narrow fix with a concrete target"
    if fix and not concrete:
        return "off", "fix request with no file, error or issue"
    return "off", "no clear coding task"


MODE_STATE = STATE_DIR / "ponytail-mode" / "state.json"


def selected_mode() -> str:
    """The operator's choice from TOOLS/ponytail_mode.py - the one authority.

    Missing, unreadable or unknown state means OFF: a hook must never invent a
    level the operator did not ask for.
    """
    data = _load_json(MODE_STATE)
    mode = str(data.get("mode", "")).lower()
    return mode if mode in ("off", "lite", "full", "ultra", "auto") else "off"


def resolve(prompt: str, session_id: str | None = None, cwd: Path | None = None,
            global_config: dict | None = None) -> dict:
    """Full decision: selected mode > explicit > session > project > classification."""
    text = prompt or ""
    global_config = _load_json(STATE_DIR / "ponytail-auto.json") if global_config is None else global_config
    project = _project_config(cwd)

    # The chosen mode wins over everything. Only AUTO delegates the decision, and
    # the plugin itself already injects a manual level, so the hook must stay silent
    # there instead of adding a competing instruction.
    chosen = selected_mode()
    if chosen != "auto":
        reason = ("the selected mode is off" if chosen == "off"
                  else "the selected mode is %s; the plugin injects it, the hook does not" % chosen)
        return {"mode": "off", "source": "mode", "reason": reason}

    if RE_OFF.search(text):
        _session_state(session_id, "off")
        return {"mode": "off", "source": "explicit", "reason": "turn-off phrase in the prompt"}

    explicit = RE_MODE.search(text)
    if explicit:
        mode = explicit.group(1).lower()
        _session_state(session_id, mode)
        return {"mode": mode, "source": "explicit", "reason": "requested in the prompt"}
    if RE_LAZY.search(text):
        _session_state(session_id, "full")
        return {"mode": "full", "source": "explicit", "reason": "lazy-mode phrase in the prompt"}

    session = _session_state(session_id)
    if session and session.get("mode") in LEVELS:
        reason = "turned off earlier this session" if session["mode"] == "off" else "kept from this session"
        return {"mode": session["mode"], "source": "session", "reason": reason}

    if project.get("auto") is False or str(project.get("mode", "")).lower() == "off":
        return {"mode": "off", "source": "project", "reason": "project configuration"}

    forced = str(project.get("mode", "")).lower()
    if forced in LEVELS:
        return {"mode": _cap(forced, str(global_config.get("max", "full"))), "source": "project", "reason": "project default"}

    if global_config.get("auto") is False:
        return {"mode": "off", "source": "config", "reason": "automatic activation is off"}

    if not _established(cwd):
        return {"mode": "off", "source": "auto", "reason": "new project: no commit or STATE.md yet"}

    mode, reason = classify(text)
    return {"mode": _cap(mode, str(global_config.get("max", "full"))), "source": "auto", "reason": reason}


def instruction(mode: str) -> str:
    """The exact text injected for a mode. OFF injects nothing at all."""
    if mode not in RULES:
        return ""
    body = RULES[mode]
    if mode == "lite":
        head = f"{PREFIX}: LITE (narrow fix). "
    elif mode == "full":
        head = f"{PREFIX}: FULL. "
    else:
        head = f"{PREFIX}: ULTRA (explicit request). "
    return f"{head}{body} Stop when the user says \"stop ponytail\" or \"normal mode\"."


def emit(raw: str, fmt: str = "hermes") -> str:
    """Hook entry: read the payload, print the context, or nothing."""
    try:
        payload = json.loads(raw or "{}")
    except ValueError:
        return ""
    if not isinstance(payload, dict):
        return ""
    prompt = payload.get("prompt") or payload.get("user_message") or ""
    if isinstance(prompt, list):  # Hermes passes multimodal content as parts
        prompt = " ".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in prompt)
    decision = resolve(str(prompt), session_id=payload.get("session_id"), cwd=Path.cwd())
    text = instruction(decision["mode"])
    if not text:
        return ""
    if fmt == "claude":
        return json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}})
    return json.dumps({"context": text})


def status() -> dict:
    state = _load_json(STATE)
    sessions = len(state.get("sessions") or {})
    chosen = selected_mode()
    config = _load_json(STATE_DIR / "ponytail-auto.json")
    would_inject = chosen == "auto" and config.get("auto") is not False
    return {
        # "auto" here is the hook's own switch; the operator's selected mode decides
        # whether that switch is reachable at all.
        "auto": "on" if would_inject else "off",
        "selected_mode": chosen,
        "would_inject": would_inject,
        "ceiling": str(config.get("max", "full")),
        "sessions": sessions,
        "state": str(STATE),
        "mode_state": str(MODE_STATE),
        "hermes_hook": _wired("hermes"),
        "claude_hook": _wired("claude"),
        "script": str(Path(__file__).resolve()),
    }


def _quote(path: str) -> str:
    return '"' + str(path).replace('"', '') + '"'


def _hermes_config() -> Path | None:
    override = os.environ.get("PONYTAIL_HERMES_CONFIG")
    if override:
        candidate = Path(override)
        return candidate if candidate.parent.exists() else None
    # The installer asks `hermes config path` once (~4 s per ask) and passes the
    # answer down; a value that is not an existing config.yaml is ignored.
    given = os.environ.get("UABS_HERMES_CONFIG", "").strip()
    if given and Path(given).name == "config.yaml" and Path(given).is_file():
        return Path(given)
    exe =os.environ.get("HERMES_EXE") or shutil.which("hermes")
    if not exe:
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / "hermes-agent" / ".hermes" / "bin" / "hermes.exe"
        exe = str(candidate) if candidate.exists() else None
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "config", "path"], capture_output=True, text=True, timeout=60)
        first = (out.stdout or "").strip().splitlines()
        if first:
            path = Path(first[0].strip())
            if path.parent.exists():
                return path
    except Exception:
        return None
    return None


def _wired(provider: str) -> str:
    if provider == "hermes":
        cfg = _hermes_config()
        if not cfg or not cfg.exists():
            return "unknown"
        return "on" if "ponytail_auto.py" in cfg.read_text(encoding="utf-8-sig", errors="ignore") else "off"
    settings = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    if not settings.exists():
        return "missing"
    data = _load_json(settings)
    return "on" if "ponytail_auto.py" in json.dumps(data) else "off"


def wire_hermes(enable: bool = True) -> list[str]:
    """Merge one pre_llm_call hook into Hermes's real config, preserving the file.

    Removal also covers every profile config: a profile cloned from a wired root
    keeps the hook, which then spawns Python on every LLM call to decide nothing.
    """
    out = wire_hermes_script(Path(__file__), enable=enable)
    cfg = _hermes_config()
    if not enable and cfg:
        for prof in sorted((cfg.parent / "profiles").glob("*/config.yaml")):
            if "ponytail_auto.py" in prof.read_text(encoding="utf-8-sig", errors="ignore"):
                out += ["profile %s: %s" % (prof.parent.name, line)
                        for line in wire_hermes_script(Path(__file__), enable=False, config=prof)]
    return out


def wire_hermes_script(script, enable: bool = True, config=None, event: str = "pre_llm_call") -> list[str]:
    """Shared Hermes hook writer: one command, one event, other hooks untouched.

    Used by the Ponytail hook and by the task router so both go through the same YAML
    round-trip and the same approval record instead of two fragile copies.
    """
    cfg = Path(config) if config else _hermes_config()
    if not cfg:
        return ["Hermes config not found (is `hermes` on PATH?)"]
    from ruamel.yaml import YAML

    script = Path(script).resolve()
    marker = script.name
    command = "%s %s hook --event %s --format hermes" % (_quote(hook_python()), _quote(str(script)), event)
    # Bytes in, bytes out: read_text/write_text would turn an LF config into CRLF
    # on Windows. Work on LF text and restore the file's own newline and BOM.
    original_bytes = cfg.read_bytes()
    bom = original_bytes.startswith(b"\xef\xbb\xbf")
    newline = _newline_of(original_bytes)
    original = original_bytes.decode("utf-8-sig").replace("\r\n", "\n")
    yaml = YAML(typ="rt")
    yaml.preserve_quotes = True
    yaml.width = 4096
    document = yaml.load(original) or {}
    if not enable and (not document.get("hooks") or event not in document["hooks"]):
        return ["Hermes hook already absent"]
    # Compare meaning, not bytes: this round-trip and Hermes's own writer indent
    # lists differently, so a byte compare rewrote (and backed up) every Hermes
    # config on every install while nothing had changed.
    before = _plain(document)
    hooks = document.get("hooks")
    if hooks is None:
        hooks = {}
        document["hooks"] = hooks
    current = hooks.get(event)
    if current is None:
        current = []
    owned = [index for index, entry in enumerate(current)
             if isinstance(entry, dict) and _owns_command(entry.get("command", ""), script)]
    actions = []
    wanted = {"command": command, "timeout": 15}
    # Edit the list in place: the owned entry keeps its position (and the list
    # its comments), so wiring an unchanged hook changes nothing at all.
    for index in reversed(owned[1:] if enable else owned):
        del current[index]
    if enable:
        if owned:
            if _plain(current[owned[0]]) != wanted:
                current[owned[0]] = wanted
        else:
            current.append(wanted)
    if len(current):
        hooks[event] = current
    elif event in hooks:
        del hooks[event]

    if _plain(document) == before:
        actions.append("Hermes hook already current")
    else:
        # A real change keeps the file's own list indentation.
        mapping, sequence, offset = _yaml_indent_style(original)
        yaml.indent(mapping=mapping, sequence=sequence, offset=offset)
        from io import StringIO
        buffer = StringIO()
        yaml.dump(document, buffer)
        updated = buffer.getvalue().replace("\r\n", "\n")
        _backup(cfg, marker)
        _write_bytes_atomic(cfg, (b"\xef\xbb\xbf" if bom else b"") + updated.replace("\n", newline).encode("utf-8"))
        actions.append(("wired" if enable else "removed") + " Hermes %s hook" % event)
    if enable:
        _approve(cfg.parent, event, command, script)
        actions.append("approved the hook in shell-hooks-allowlist.json")
    return actions


def _plain(value):
    """A round-trip YAML node as plain dicts and lists, for comparing by value."""
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _yaml_indent_style(text: str) -> tuple[int, int, int]:
    """(mapping, sequence, offset) as the file already writes them.

    The most common key-to-dash distance decides the list style; a file without
    a block list gets Hermes's own writer style (2, 4, 2).
    """
    lines = [line for line in text.split("\n") if line.strip() and not line.lstrip().startswith("#")]
    offsets: dict[int, int] = {}
    mappings: dict[int, int] = {}
    for index, line in enumerate(lines[:-1]):
        stripped = line.lstrip(" ")
        if stripped.startswith("- ") or not re.match(r"[^\s#][^#]*:\s*$", stripped):
            continue
        indent = len(line) - len(stripped)
        following = lines[index + 1]
        inner = len(following) - len(following.lstrip(" "))
        if following.lstrip(" ").startswith("- ") or following.lstrip(" ") == "-":
            if inner >= indent:
                offsets[inner - indent] = offsets.get(inner - indent, 0) + 1
        elif inner > indent:
            mappings[inner - indent] = mappings.get(inner - indent, 0) + 1
    mapping = max(mappings, key=mappings.get) if mappings else 2
    if not offsets:
        return mapping, 4, 2
    offset = max(offsets, key=offsets.get)
    return mapping, offset + 2, offset


def _same_second(recorded, stamp: str) -> bool:
    """True when two UTC ISO stamps name the same second (with or without microseconds)."""
    if not isinstance(recorded, str):
        return False
    return recorded == stamp or (recorded.endswith("Z") and recorded.split(".")[0].rstrip("Z") == stamp.rstrip("Z"))


def _newline_of(data: bytes, default: str = "\n") -> str:
    """CRLF only when every line break in the file is CRLF (as hermes_wire.py decides)."""
    if not data:
        return default
    if b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b""):
        return "\r\n"
    return "\n" if b"\n" in data else default


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _backup(path: Path, label: str, data: bytes | None = None) -> None:
    """Keep one rolling recovery copy per file and label (one last-known-good
    rollback); every install used to add another uuid-named copy."""
    import uuid
    for old in path.parent.glob(path.name + ".bak-" + label + "-*"):
        try:
            old.unlink()
        except OSError:
            pass
    path.with_name(path.name + ".bak-" + label + "-" + uuid.uuid4().hex).write_bytes(
        path.read_bytes() if data is None else data)


def hook_python() -> str:
    """The interpreter a wired hook starts with: the one the installer names, else this one."""
    return os.environ.get("UABS_HOOK_PYTHON") or sys.executable


def handler_text(hook) -> str:
    """One command line for a hook entry, whole in `command` or split over `command` and `args`."""
    command, args = str(hook.get("command", "")), hook.get("args")
    if not isinstance(args, list) or not args:
        return command
    return " ".join([_quote(command), _quote(str(args[0]))] + [str(a) for a in args[1:]])


def claude_handler(script: Path, args: list, timeout: int, owned: list) -> dict:
    """The hook entry for Claude Code: the program with its arguments, or one shell line.

    The installer decides by the Claude Code version. Without its word the form the
    entry already has stays, and a new entry gets the line every version reads.
    """
    choice = os.environ.get("UABS_CLAUDE_DIRECT_HOOKS")
    if choice == "1" or (choice is None and any("args" in hook for hook in owned)):
        return {"type": "command", "command": hook_python(), "args": [str(script)] + args, "timeout": timeout}
    return {"type": "command", "command": " ".join([_quote(hook_python()), _quote(script)] + args), "timeout": timeout}


def _owns_command(command, script: Path) -> bool:
    # Match the full script argument and generated command shape. A personal
    # script with the same basename, or a chained command, is not bundle-owned.
    match = re.fullmatch(r'\s*(?:"[^"]+"|\S+)\s+"([^"]+)"\s+hook'
                         r'(?:\s+--event\s+pre_llm_call)?\s+--format\s+(?:claude|hermes)\s*', str(command))
    return bool(match and os.path.normcase(os.path.abspath(match[1])) == os.path.normcase(str(script.resolve())))


def _approve(folder: Path, event: str, command: str, script: Path) -> None:
    path = folder / "shell-hooks-allowlist.json"
    existing = path.read_bytes() if path.exists() else b""
    data = json.loads(existing.decode("utf-8-sig")) if existing else {"approvals": []}
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(script.stat().st_mtime))
    # Hermes (and hermes_approvals.py --refresh) record the same mtime with
    # microseconds; that is the same approval, not a stale one. Rewriting it here
    # and refreshing it back there rewrote every allowlist on every install.
    if any(isinstance(a, dict) and a.get("event") == event and a.get("command") == command
           and _same_second(a.get("script_mtime_at_approval"), stamp) for a in data.get("approvals", [])):
        return
    approvals = [a for a in data.get("approvals", [])
                 if not (isinstance(a, dict) and a.get("event") == event and a.get("command") == command)]
    approvals.append({
        "event": event,
        "command": command,
        "approved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "script_mtime_at_approval": stamp,
    })
    data["approvals"] = approvals
    if path.exists():
        _backup(path, script.stem)
    # Keep the file's newline; a new file gets the platform one, as hermes_wire.py writes it.
    newline = _newline_of(existing, default=os.linesep)
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    _write_bytes_atomic(path, text.replace("\n", newline).encode("utf-8"))


def wire_claude(enable: bool = True) -> list[str]:
    """Merge a UserPromptSubmit hook into ~/.claude/settings.json."""
    return wire_claude_script(Path(__file__), enable=enable)


def wire_claude_script(script, enable=True, settings=None) -> list[str]:
    """Own one child hook, never the other hooks sharing its matcher group."""
    settings = Path(settings) if settings else Path(
        os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    original = settings.read_bytes() if settings.exists() else b""
    data = json.loads(original.decode("utf-8-sig")) if original else {}
    if not isinstance(data, dict):
        raise ValueError("Claude settings must be an object; left untouched")
    if not enable and (not data.get("hooks") or "UserPromptSubmit" not in data["hooks"]):
        return ["Claude hook already absent"]
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.get("UserPromptSubmit", []), list):
        raise ValueError("Claude hooks have an unsupported shape; left untouched")
    script = Path(script).resolve()
    mine = [h for group in hooks.get("UserPromptSubmit", []) if isinstance(group, dict) for h in group.get("hooks") or []
            if isinstance(h, dict) and _owns_command(handler_text(h), script)]
    wanted = claude_handler(script, ["hook", "--format", "claude"], 15, mine)
    # The owned group keeps its place. Removing and re-appending it moved it behind
    # the other prompt hook (Ponytail and the task router share this event), and
    # that one moved back on its own turn: two rewrites and two backups of
    # settings.json on every install with nothing to change. A hook sharing a
    # foreign group still moves out into a group of its own.
    own_group = {"hooks": [wanted]}
    placed = False
    groups = []
    for group in hooks.get("UserPromptSubmit", []):
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            raise ValueError("Claude hook group has an unsupported shape; left untouched")
        owned = [isinstance(h, dict) and _owns_command(handler_text(h), script) for h in group["hooks"]]
        if owned and all(owned) and set(group) == {"hooks"}:
            if enable and not placed:
                groups.append(group if group == own_group else own_group)
                placed = True
            continue
        remaining = [h for h, mine in zip(group["hooks"], owned) if not mine]
        if remaining or not group["hooks"]:
            groups.append({**group, "hooks": remaining})
    if enable and not placed:
        groups.append(own_group)
    if groups:
        hooks["UserPromptSubmit"] = groups
    else:
        hooks.pop("UserPromptSubmit", None)
    # Semantic no-op: preserve formatting, mtime and the original recovery copy.
    if original and json.loads(original.decode("utf-8-sig")) == data:
        return ["Claude hook already current"]
    settings.parent.mkdir(parents=True, exist_ok=True)
    if original:
        _backup(settings, script.stem, original)
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return [("wired" if enable else "removed") + " Claude UserPromptSubmit hook"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ponytail automatic mode (deterministic, off by default)")
    sub = parser.add_subparsers(dest="command")

    hook = sub.add_parser("hook", help="hook entry: JSON on stdin, context on stdout")
    hook.add_argument("--event", default="pre_llm_call")
    hook.add_argument("--format", default="hermes", choices=("hermes", "claude"))

    explain = sub.add_parser("explain", help="show the decision for a prompt")
    explain.add_argument("prompt", nargs="+")
    explain.add_argument("--json", action="store_true")

    wire = sub.add_parser("wire", help="install the hook where the provider supports it")
    wire.add_argument("provider", choices=("hermes", "claude", "all"))
    wire.add_argument("--remove", action="store_true")
    wire.add_argument("--if-auto", action="store_true",
                      help="wire only when the selected mode is auto, otherwise remove (the hook decides nothing outside auto)")

    sub.add_parser("status", help="current configuration")
    sub.add_parser("self-check", help="run the built-in decision corpus")
    sub.add_parser("selftest", help="alias of self-check (installer gate convention)")

    args = parser.parse_args(argv)
    if args.command in (None, "hook"):
        # The hook contract: any error exits 0 with no output, so a broken state
        # file or payload can never block a turn.
        try:
            # Bytes, decoded as utf-8-sig: a BOM-prefixed payload is still JSON,
            # and the console code page never decides how the prompt is read.
            raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace") if not sys.stdin.isatty() else ""
            out = emit(raw, fmt=getattr(args, "format", "hermes"))
            if out:
                sys.stdout.write(out + "\n")
        except Exception:
            return 0
        return 0
    if args.command == "wire":
        targets = ("hermes", "claude") if args.provider == "all" else (args.provider,)
        enable = not args.remove and (not args.if_auto or selected_mode() == "auto")
        for target in targets:
            for line in (wire_hermes if target == "hermes" else wire_claude)(enable=enable):
                print(f"{target}: {line}")
        return 0
    if args.command == "explain":
        decision = resolve(" ".join(args.prompt))
        if args.json:
            print(json.dumps(decision, indent=1))
        else:
            print(f"{decision['mode']} ({decision['source']}: {decision['reason']})")
        return 0
    if args.command == "status":
        print(json.dumps(status(), indent=1))
        return 0
    if args.command in ("self-check", "selftest"):
        return _self_check()
    parser.print_help()
    return 2


def _self_check() -> int:
    """A tiny corpus so a hook install can prove itself without the test suite."""
    cases = [
        ("write me a short story about a lighthouse", "off"),
        ("refactor the whole app into services", "full"),
        ("fix the typo in README.md line 12", "lite"),
        ("why is the sky blue?", "off"),
        ("major rework of the installer architecture", "off"),
    ]
    bad = 0
    for prompt, want in cases:
        got, reason = classify(prompt)
        if got != want:
            print(f"FAIL {want}!={got}: {prompt} ({reason})")
            bad += 1
    print("PONYTAIL AUTO SELF-CHECK: " + ("PASS" if not bad else f"FAIL ({bad})"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
