#!/usr/bin/env python3
"""Warn, never block, when a Claude Code session spawns a subagent on its own tier.

A subagent starts cold: it re-reads every file and its tokens count on top of the
caller's. One on the caller's own model buys only a clean context. The routing
block in CLAUDE.md says so, yet session logs showed Opus chats handing most builds
to the Opus `implementer`. This PreToolUse hook on `Agent`/`Task` reads the main
model from the session transcript and, on a same-tier or untiered spawn, adds one
line of context for the model and a visible note for the user. The spawn still
runs: a same-tier spawn is right for 2+ independent packages, and the bundle never
ships a hard blocker. Every error fails open with no output.

    python agent_route_hook.py hook          # PreToolUse JSON payload on stdin
    python agent_route_hook.py wire claude [--remove]
    python agent_route_hook.py --selftest
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

TIER_OF = {"fable": "fable", "opus": "opus", "sonnet": "sonnet", "haiku": "haiku"}
# The bundled agent on each main model's own tier.
SAME_TIER = {"opus": "implementer", "fable": "planner"}
# Built-in agents that inherit the caller's model.
UNTIERED = {"general-purpose", "claude", "Plan"}
TAIL_BYTES = 512 * 1024


def family(model) -> str:
    model = str(model or "").lower()
    return next((v for k, v in TIER_OF.items() if k in model), "")


def main_model(transcript) -> str:
    """Model of the newest main-thread assistant turn, read from the file's tail."""
    try:
        path = Path(transcript)
        size = path.stat().st_size
        with path.open("rb") as fh:
            fh.seek(max(0, size - TAIL_BYTES))
            lines = fh.read().splitlines()
    except Exception:
        return ""
    for raw in reversed(lines):
        if b'"assistant"' not in raw or b'"model"' not in raw:
            continue
        try:
            d = json.loads(raw)
        except Exception:
            continue
        if d.get("type") == "assistant" and not d.get("isSidechain"):
            fam = family((d.get("message") or {}).get("model"))
            if fam:
                return fam
    return ""


def advice(main: str, subagent: str) -> str:
    sub = (subagent or "").strip()
    if not sub or sub in UNTIERED:
        tiers = ["worker", "verifier", "researcher", "Explore", "runner"]
        if main in ("fable", ""):
            tiers.insert(0, "implementer")
        if main != "fable":
            tiers.insert(0, "planner")
        return ("agent-team: '%s' runs on your own model and starts cold. Name a tier "
                "(%s) or do the work inline." % (sub or "default", ", ".join(tiers)))
    if main and SAME_TIER.get(main) == sub:
        if sub == "implementer":
            return ("agent-team: Opus builds inline; implementer only for 2+ independent "
                    "packages that share no files. A same-tier subagent re-reads every file "
                    "and doubles the tokens.")
        return ("agent-team: a Fable session plans inline; planner adds a cold Fable "
                "context for no stronger opinion.")
    return ""


def decide(payload: dict) -> str:
    if payload.get("agent_id"):  # inside a subagent: its own routing is not ours to judge
        return ""
    if payload.get("tool_name") not in ("Agent", "Task"):
        return ""
    tool_input = payload.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        return ""
    if tool_input.get("subagent_type") == "fork":
        return ""
    main = main_model(payload.get("transcript_path") or "")
    return advice(main, tool_input.get("subagent_type") or "")


def hook() -> int:
    try:
        raw = sys.stdin.buffer.read()
        payload = json.loads(raw.decode("utf-8-sig") or "{}")
        msg = decide(payload) if isinstance(payload, dict) else ""
    except Exception:
        return 0
    if msg:
        sys.stdout.write(json.dumps({
            "systemMessage": msg,
            "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": msg},
        }))
    return 0


# ---- wiring -----------------------------------------------------------------
MATCHER = "Agent|Task"


def _quote(value) -> str:
    return '"%s"' % str(value)


def _owns(command, script: Path) -> bool:
    m = re.fullmatch(r'\s*(?:"[^"]+"|\S+)\s+"([^"]+)"\s+hook\s*', str(command))
    return bool(m and os.path.normcase(os.path.abspath(m[1])) == os.path.normcase(str(script.resolve())))


def wire_claude(enable=True, settings=None, script=None) -> list:
    """Own one child hook in settings.json; every other hook stays as it was."""
    settings = Path(settings) if settings else Path(
        os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    script = Path(script or __file__).resolve()
    original = settings.read_bytes() if settings.exists() else b""
    data = json.loads(original.decode("utf-8-sig")) if original else {}
    if not isinstance(data, dict):
        raise ValueError("Claude settings must be an object; left untouched")
    if not enable and not (data.get("hooks") or {}).get("PreToolUse"):
        return ["Claude agent-route hook already absent"]
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.get("PreToolUse", []), list):
        raise ValueError("Claude hooks have an unsupported shape; left untouched")
    wanted = {"type": "command", "command": "%s %s hook" % (_quote(sys.executable), _quote(script)), "timeout": 10}
    # The owned group keeps its place. Removing and re-appending it moved it
    # behind the gate dispatcher's group, which the gate installer then moved
    # back: settings.json was rewritten, and backed up, twice on every install
    # with nothing to change. A hook sharing a foreign group still moves out.
    own_group = {"matcher": MATCHER, "hooks": [wanted]}
    placed = False
    groups = []
    for group in hooks.get("PreToolUse", []):
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            raise ValueError("Claude hook group has an unsupported shape; left untouched")
        owned = [isinstance(h, dict) and _owns(h.get("command", ""), script) for h in group["hooks"]]
        if owned and all(owned) and set(group) <= {"matcher", "hooks"}:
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
        hooks["PreToolUse"] = groups
    else:
        hooks.pop("PreToolUse", None)
    if original and json.loads(original.decode("utf-8-sig")) == data:
        return ["Claude agent-route hook already current"]
    settings.parent.mkdir(parents=True, exist_ok=True)
    if original:
        import uuid
        settings.with_name(settings.name + ".bak-agent-route-" + uuid.uuid4().hex).write_bytes(original)
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return [("wired" if enable else "removed") + " Claude agent-route hook (PreToolUse Agent|Task, warns only)"]


# ---- self-test --------------------------------------------------------------
def selftest() -> int:
    import tempfile
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        def transcript(model):
            p = Path(tmp) / (model + ".jsonl")
            rows = [{"type": "user", "message": {"content": "x"}},
                    {"type": "assistant", "isSidechain": True, "message": {"model": "claude-haiku-5-5"}},
                    {"type": "assistant", "message": {"model": model, "content": []}}]
            p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            return str(p)

        def case(model, sub, want, **extra):
            payload = {"tool_name": "Agent", "transcript_path": transcript(model),
                       "tool_input": {"subagent_type": sub}, **extra}
            got = decide(payload)
            if bool(got) != want:
                failures.append("%s->%s want=%s" % (model, sub, want))

        case("claude-opus-5-5", "implementer", True)
        case("claude-opus-5-5", "worker", False)
        case("claude-opus-5-5", "planner", False)
        case("claude-fable-5-2", "implementer", False)
        case("claude-fable-5-2", "planner", True)
        case("claude-sonnet-5-5", "general-purpose", True)
        case("claude-opus-5-5", "fork", False)
        case("claude-opus-5-5", "implementer", False, agent_id="sub-1")
        case("claude-sonnet-5-5", "Plan", True)
        # The tier list names only tiers the main session may hand down to.
        def says(model, sub):
            return decide({"tool_name": "Agent", "transcript_path": transcript(model),
                           "tool_input": {"subagent_type": sub}})
        fable_msg, opus_msg = says("claude-fable-5-2", "general-purpose"), says("claude-opus-5-5", "general-purpose")
        if "implementer" not in fable_msg or "planner" in fable_msg:
            failures.append("Fable main: tier list must offer implementer, not planner")
        if "planner" not in opus_msg or "implementer" in opus_msg:
            failures.append("Opus main: tier list must offer planner, not implementer")
        if decide({"tool_name": "Bash", "tool_input": {}}):
            failures.append("non-Agent tool warned")
        if decide({"tool_name": "Agent", "transcript_path": "missing.jsonl",
                   "tool_input": {"subagent_type": "implementer"}}):
            failures.append("unknown main model warned on implementer")

        settings = Path(tmp) / "settings.json"
        keep = {"matcher": "Bash", "hooks": [{"type": "command", "command": "mine.exe --x"}]}
        settings.write_text(json.dumps({"model": "fable", "hooks": {"PreToolUse": [keep]}}), encoding="utf-8")
        wire_claude(True, settings)
        second = wire_claude(True, settings)
        data = json.loads(settings.read_text(encoding="utf-8"))
        pre = data["hooks"]["PreToolUse"]
        if data.get("model") != "fable" or pre[0] != keep or len(pre) != 2 or "current" not in second[0]:
            failures.append("wire not idempotent or lost a user hook")
        wire_claude(False, settings)
        data = json.loads(settings.read_text(encoding="utf-8"))
        if data["hooks"]["PreToolUse"] != [keep]:
            failures.append("remove touched a user hook")
        if not list(Path(tmp).glob("settings.json.bak-agent-route-*")):
            failures.append("no backup written")
    print("PASS" if not failures else "FAIL: " + "; ".join(failures))
    return 0 if not failures else 1


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        return selftest()
    if argv[:1] == ["hook"]:
        return hook()
    if argv[:1] == ["wire"]:
        for line in wire_claude(enable="--remove" not in argv):
            print(line)
        return 0
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    sys.exit(main())
