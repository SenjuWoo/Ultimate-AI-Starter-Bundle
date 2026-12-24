#!/usr/bin/env python3
"""Run every bundle PreToolUse gate in one process.

The bundle used to register four separate PreToolUse commands for every shell
call: completeness_gate.py, assumption_gate.py, rtk_safe_hook.py and
hermes_gateway_guard.py. That was four Python starts per command (about
0.1-0.17 s each), and under load single starts failed (exit 127/66,
`uv_spawn EUNKNOWN`), which the host reports as a hook that gave no usable
answer. This file reads the payload once and runs each gate's own `answer_pre`
in-process, so a tool call costs one start and one chance to fail.

Decisions are the gates' own. Nothing here judges a command:

- Shell tools run all four gates; any other named tool (the file writers) runs
  only assumption_gate, which is the only gate those tools ever reached. A
  payload without a tool name runs all four, as the host already matched it.
- Each gate keeps its prefilter: it is only imported when its own needles occur
  in the tool input, so the common call leaves with only os and sys loaded.
- Answer: any deny the host honours wins. One deny is printed as its gate
  produced it; several are merged into one answer that carries every reason.
  With no deny, a rewrite (rtk_safe_hook) is printed; otherwise nothing, except
  under Antigravity, which is fail-closed on PreToolUse: a reply without a
  `decision` blocks the tool, so every no-op there answers `{"decision":"allow"}`.
- A gate that crashes or overruns is skipped with one stderr line naming it.
  That is fail-open for that gate only; the other gates' answers still count.

Modes
-----
    pre_tool_hook.py --pre
    pre_tool_hook.py --selftest

The four gates stay complete standalone hooks with their own flags; the Stop
hooks, Hermes's sitecustomize and the tests call them directly.
"""
from __future__ import annotations

import os
import sys

# Each gate's own prefilter needles, in registration order. Copied rather than
# imported so the common call leaves before any import; --selftest and
# TESTS/test_pre_tool_dispatch.py fail when this drifts from a gate's _NEEDLES.
HOOK_NEEDLES = {
    "completeness_gate": (b"push", b"publish", b"release", b"upload", b"uthored", b"enerated",
                          b"commit", b"gh pr", b"gh issue", b"claude.ai/code"),
    "assumption_gate": (b":\\", b":/", b"/home/", b"|"),
    "rtk_safe_hook": (b"status", b"test"),
    "hermes_gateway_guard": (b"hermes",),
}
_NEEDLES = tuple(needle for needles in HOOK_NEEDLES.values() for needle in needles)
_RAW = None  # payload bytes the prefilter already consumed


_NOOP_JSON = '{"decision":"allow"}'  # this host's "nothing to say" reply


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

import copy
import importlib
import json
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = tuple(HOOK_NEEDLES)
# The shell names the installer's matcher used for the three shell-only gates,
# plus Hermes's `terminal` (hermes_wire.py wired those gates with that matcher)
# and Grok's `run_terminal_command` (its matcher maps `Bash` to that name).
SHELL_TOOLS = frozenset({"Bash", "Shell", "Terminal", "PowerShell", "run_command",
                         "execute_command", "terminal", "run_terminal_command"})
# The only gate the file-write tools ever reached.
OTHER_TOOL_HOOKS = ("assumption_gate",)
# Gates run side by side; whatever has not answered by then is skipped (fail
# open). Ten seconds is the budget each gate's own watchdog gave it, counted
# like theirs from after the stdin read, so a host that never closes the pipe
# (2 s) still gets an answer inside its 15 s PreToolUse timeout.
DEADLINE = 10.0


def tool_scope(raw: bytes) -> bytes:
    """The payload from its earliest tool-input key on, lower-cased (the gates' own scope)."""
    low = raw.lower()
    keys = [at for at in (low.find(b'"tool_input"'), low.find(b'"toolinput"'),
                          low.find(b'"args"')) if at >= 0]
    return low[min(keys):] if keys else low


def parse_payload(raw: bytes) -> dict:
    text = raw.decode("utf-8-sig", "replace")
    try:
        loaded = json.loads(text) if text.strip() else {}
    except Exception:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def selected_hooks(raw: bytes, payload: dict) -> list:
    """Gates that would have run for this payload and whose own prefilter passes."""
    tool = payload.get("tool_name") or payload.get("toolName")
    names = OTHER_TOOL_HOOKS if isinstance(tool, str) and tool and tool not in SHELL_TOOLS else HOOKS
    scope = tool_scope(raw)
    escaped = _has_unicode_escape(scope)
    return [name for name in names if escaped or any(needle in scope for needle in HOOK_NEEDLES[name])]


def load_hook(name: str):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    return importlib.import_module(name)


def _skipped(name: str, why: str) -> None:
    try:
        sys.stderr.write("pre_tool_hook: %s %s; its check was skipped\n" % (name, why))
    except Exception:
        pass


def run_hooks(raw: bytes, names: list, loader=load_hook, deadline: float = DEADLINE) -> list:
    """[(name, answer)] for every gate that answered; answer is a dict or None."""
    modules = {}
    for name in names:
        try:
            modules[name] = loader(name)  # rtk_safe_hook raises SystemExit when incomplete
        except BaseException as exc:
            _skipped(name, "failed to load (%s)" % type(exc).__name__)
    answers: dict = {}
    failed: dict = {}

    def work(name: str) -> None:
        try:
            answers[name] = modules[name].answer_pre(raw)
        except BaseException as exc:
            failed[name] = exc

    threads = []
    for name in modules:
        thread = threading.Thread(target=work, args=(name,), daemon=True)
        thread.start()
        threads.append(thread)
    end = time.monotonic() + deadline
    for thread in threads:
        thread.join(max(0.0, end - time.monotonic()))
    result = []
    for name in modules:
        if name in failed:
            _skipped(name, "crashed (%s)" % type(failed[name]).__name__)
        elif name not in answers:
            _skipped(name, "did not answer within %gs" % deadline)
        else:
            result.append((name, answers[name]))
    return result


def _hermes_host(payload: dict) -> bool:
    # The gates pick their own output dialect from the same field.
    return payload.get("hook_event_name") == "pre_tool_call"


def _antigravity_host(payload: dict) -> bool:
    # Only `toolCall` tells: Grok sends `hookEventName` too, with toolName/toolInput.
    return isinstance(payload.get("toolCall"), dict)


def _normalize_antigravity(raw: bytes, payload: dict):
    """Translate Antigravity camelCase toolCall payload into Claude-like internal payload."""
    tc = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    orig_tool = str(tc.get("name") or "")
    args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
    ti = dict(args)
    if "CommandLine" in args and "command" not in ti:
        ti["command"] = args["CommandLine"]
    if "Path" in args and "file_path" not in ti:
        ti["file_path"] = args["Path"]
    if "TargetFile" in args and "file_path" not in ti:
        ti["file_path"] = args["TargetFile"]
    # The written text, under the names the assumption gate reads. An entry of
    # Edits is {Target, Replacement}; Target is the text the edit removes.
    if "Content" in args and "content" not in ti:
        ti["content"] = args["Content"]
    if "Replacement" in args and "new_string" not in ti:
        ti["new_string"] = args["Replacement"]
    if isinstance(args.get("Edits"), list) and "edits" not in ti:
        ti["edits"] = [{"new_string": edit["Replacement"]} for edit in args["Edits"]
                       if isinstance(edit, dict) and "Replacement" in edit]
    norm = {
        "cwd": payload.get("cwd") or "",
        "hook_event_name": str(payload.get("hookEventName") or "PreToolUse"),
        "tool_name": orig_tool,
        "tool_input": ti,
    }
    return json.dumps(norm).encode("utf-8"), norm, orig_tool


def _format_antigravity(answer, orig_tool: str) -> dict:
    """Translate combined gate decision back into strict Antigravity protojson.

    `decision` is required: Antigravity is fail-closed on PreToolUse, so a reply
    without it (including `{}`) blocks the tool with an empty reason. Every
    no-op therefore answers `allow`, which leaves the call to Antigravity's own
    permission rules. `overwrite` is a shallow merge into `toolCall.args`.
    """
    if not isinstance(answer, dict) or not answer:
        return {"decision": "allow"}
    if _deny_slot(answer, False):
        return {
            "decision": "deny",
            "reason": _any_deny_reason(answer) or "blocked by a bundle gate",
        }
    if _is_rewrite(answer, False) and orig_tool == "run_command":
        cmd = (answer.get("hookSpecificOutput") or {}).get("updatedInput", {}).get("command")
        if cmd:
            return {"decision": "allow", "overwrite": {"CommandLine": cmd}}
    return {"decision": "allow"}


def _deny_slot(answer: dict, hermes: bool):
    """(object, reason key) when the host honours this answer as a deny, else None.

    Claude Code and Grok read hookSpecificOutput.permissionDecision (and the
    older top-level decision: block). Hermes reads only top-level
    action/decision: block, so a hookSpecificOutput deny is inert there.
    """
    if not hermes:
        hso = answer.get("hookSpecificOutput")
        if isinstance(hso, dict) and hso.get("permissionDecision") == "deny":
            return hso, "permissionDecisionReason"
    verbs = (("action", "message"), ("decision", "reason")) if hermes else (("decision", "reason"),)
    for verb, key in verbs:
        if answer.get(verb) == "block":
            return answer, key
    return None


def _any_deny_reason(answer: dict) -> str:
    """The reason of a deny in either dialect, honoured by this host or not."""
    for hermes in (False, True):
        slot = _deny_slot(answer, hermes)
        if slot:
            obj, key = slot
            for field in (key, "message", "reason", "permissionDecisionReason"):
                if isinstance(obj.get(field), str) and obj[field].strip():
                    return obj[field].strip()
            return ""
    return ""


def _is_rewrite(answer: dict, hermes: bool) -> bool:
    if hermes:
        return answer.get("action") == "modify" and isinstance(answer.get("args"), dict)
    hso = answer.get("hookSpecificOutput")
    return isinstance(hso, dict) and isinstance(hso.get("updatedInput"), dict)


def combine(payload: dict, answers: list):
    """One answer standing for what the host did with each gate's separate answer."""
    hermes = _hermes_host(payload)
    spoken = [answer for _name, answer in answers if isinstance(answer, dict) and answer]
    honoured = [answer for answer in spoken if _deny_slot(answer, hermes)]
    if honoured:
        reasons = []
        for answer in honoured + [a for a in spoken if a not in honoured]:
            reason = _any_deny_reason(answer)
            if reason and reason not in reasons:
                reasons.append(reason)
        if len(honoured) == 1 and len(reasons) <= 1:
            return honoured[0]
        merged = copy.deepcopy(honoured[0])
        obj, key = _deny_slot(merged, hermes)
        obj[key] = "\n\n".join(reasons)
        return merged
    if hermes:
        # The completeness and assumption gates answer in Claude's shape under
        # every host; Hermes reads only top-level action/decision, so their
        # denies were inert there (the gateway guard and rtk hook already
        # answer in Hermes shape themselves). Translate the deny instead of
        # passing it through; deny still beats a rewrite, as for Claude.
        reasons = []
        denied = False
        for answer in spoken:
            if _deny_slot(answer, False):
                denied = True
            reason = _any_deny_reason(answer)
            if reason and reason not in reasons:
                reasons.append(reason)
        if denied:
            return {"action": "block", "message": "\n\n".join(reasons) or "blocked by a bundle gate"}
    rewrites = [answer for answer in spoken if _is_rewrite(answer, hermes)]
    if rewrites:
        return rewrites[0]
    # A deny in the other dialect: the host ignores it, as it ignored that gate's own output.
    return spoken[0] if spoken else None


def selftest() -> int:
    failures = []
    for name in HOOKS:
        try:
            module = load_hook(name)
        except BaseException as exc:
            failures.append("%s does not import (%s)" % (name, type(exc).__name__))
            continue
        if tuple(getattr(module, "_NEEDLES", ())) != HOOK_NEEDLES[name]:
            failures.append(name + " needles drifted from HOOK_NEEDLES")
        if not callable(getattr(module, "answer_pre", None)):
            failures.append(name + " has no answer_pre")

    def deny(reason):
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": "deny", "permissionDecisionReason": reason}}

    claude = {"hook_event_name": "PreToolUse"}
    hermes = {"hook_event_name": "pre_tool_call"}
    rewrite = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": {"command": "rtk x"}}}
    modify = {"action": "modify", "args": {"command": "rtk x"}}
    block = {"action": "block", "message": "guard"}
    if combine(claude, [("a", None), ("b", None)]) is not None:
        failures.append("silence is not silence")
    if combine(claude, [("a", deny("one"))]) != deny("one"):
        failures.append("a single deny is not passed through")
    two = combine(claude, [("a", deny("one")), ("b", deny("two"))])
    if two.get("hookSpecificOutput", {}).get("permissionDecisionReason") != "one\n\ntwo":
        failures.append("several denies lost a reason")
    if combine(claude, [("a", deny("one")), ("r", rewrite)]) != deny("one"):
        failures.append("a rewrite beat a deny")
    if combine(claude, [("r", rewrite)]) != rewrite:
        failures.append("a lone rewrite was lost")
    mixed = combine(hermes, [("a", deny("one")), ("g", block)])
    if mixed.get("action") != "block" or "one" not in mixed.get("message", "") or "guard" not in mixed["message"]:
        failures.append("a Hermes block did not carry every reason")
    translated = combine(hermes, [("a", deny("one"))])
    if translated.get("action") != "block" or translated.get("message") != "one":
        failures.append("a Claude-shaped deny was not translated for Hermes")
    mixed = combine(hermes, [("a", deny("one")), ("r", modify)])
    if mixed.get("action") != "block" or "one" not in mixed.get("message", ""):
        failures.append("a translated Hermes deny did not beat a rewrite")

    class Crash:
        @staticmethod
        def answer_pre(raw):
            raise RuntimeError("boom")

    class Deny:
        @staticmethod
        def answer_pre(raw):
            return deny("kept")

    fake = {"crash": Crash, "deny": Deny}
    saved = sys.stderr
    try:
        import io
        sys.stderr = io.StringIO()
        got = run_hooks(b"{}", ["crash", "deny"], loader=fake.__getitem__)
        note = sys.stderr.getvalue()
    finally:
        sys.stderr = saved
    if got != [("deny", deny("kept"))] or "crash" not in note:
        failures.append("a crashing gate hid another gate's deny or left no note")
    if failures:
        print("PRE TOOL HOOK SELFTEST: FAIL - " + ", ".join(failures))
        return 1
    print("PRE TOOL HOOK SELFTEST: PASS")
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    if "--pre" not in sys.argv:
        return 0
    raw = _RAW if _RAW is not None else _read_stdin()
    payload = parse_payload(raw)
    ag_host = _antigravity_host(payload)
    orig_tool = ""
    if ag_host:
        raw, payload, orig_tool = _normalize_antigravity(raw, payload)
    names = selected_hooks(raw, payload)
    if not names:
        if ag_host:
            print('{"decision":"allow"}')
        return 0
    answer = combine(payload, run_hooks(raw, names))
    if ag_host:
        print(json.dumps(_format_antigravity(answer, orig_tool)))
    elif answer is not None:
        print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    # Last-resort watchdog: the gates get DEADLINE; this only covers a wedge
    # outside them. The process must never be alive for the host to kill.
    _watchdog = threading.Timer(120 if "--selftest" in sys.argv else DEADLINE + 2, os._exit, args=(0,))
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
    # os._exit, not SystemExit: the stdin reader thread may still be parked on
    # a pipe the host never closed, and a normal shutdown waits on it.
    os._exit(_code if isinstance(_code, int) else 0)
