#!/usr/bin/env python3
"""Warn, never block, when a Claude Code session mis-routes a subagent spawn.

A subagent starts cold: it re-reads every file and its tokens count on top of the
caller's. One on the caller's own model buys only a clean context. The routing
block in CLAUDE.md says so, yet session logs showed Opus chats handing most builds
to the Opus `implementer`. This PreToolUse hook on `Agent`/`Task` reads the main
model from the session transcript and the spawn's brief, then warns on:
  - a same-tier spawn (Opus session -> implementer/planner) or an untiered one;
  - work the routing reserves for Opus (features, refactors, debugging, design,
    creative or adult drafting, likeness/reference matching) handed to a lower
    tier (worker, researcher, Explore, runner). `verifier` gates anything.
It adds one line of context for the model and a visible note for the user. The
spawn still runs: the bundle never ships a hard blocker. Every error fails open
with no output.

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
# The bundled agents on the strongest model's own tier (Opus, since 5.6):
# both build and plan inline. A Fable transcript (old logs) has no same-tier
# agent here any more: planner is Opus, a tier below Fable.
SAME_TIER = {"opus": ("implementer", "planner")}
# Built-in agents that inherit the caller's model.
UNTIERED = {"general-purpose", "claude", "Plan"}
# Brief signals for work that is not a lower tier's to take: the routing
# reserves these for Opus (inline, else implementer). Warn-only heuristics:
# a mechanical spec or a sourced question carries none of them.
BUILD_WORK = re.compile(
    r"(?i)(\bimplement\b|\brefactor\b|\bredesign\b|\barchitect(?:ure)?\b|"
    r"\bdesign (?:a|an|the|new)\b|\bdesign decision\b|\bbug hunt\b|\bdebug\b|\binvestigate\b|"
    r"\broot cause\b|\bdecide\b|\bnew feature\b|\bfeature (?:request|work|build|implementation)\b)")
CREATIVE_WORK = re.compile(
    r"(?i)(\bcreative\b|\badult\b|\bexplicit\b|\berotic\b|\bnsfw\b|"
    r"\blikeness\b|\breference[- ]match\b|\bcharacter sheet\b|"
    r"\bwrite (?:a|an|the) (?:scene|story|chapter|character|profile|bio|sheet)\b|"
    r"\bdraft (?:a|an|the)\b)")
# Explore and runner never write: an edit request is a mis-route by itself.
EDITS = re.compile(r"(?i)(\bfix\b|\bedit\b|\bmodify\b|\bdelete\b|\brename\b|"
                   r"\b(?:write|create|change|add)\s+(?:a|an|the|new)\b)")
# "Do not edit any file" is the opposite of an edit request.
NEGATED = re.compile(r"(?i)\b(?:do not|don'?t|never|no|not|without|must not|cannot|can'?t)\s+(?:\w+\s+){0,2}?"
                     r"(?:fix|edit|modify|change|delete|rename|refactor|implement|debug|write|create|add|decide|design)"
                     r"(?:e?s|ing|ed)?\b(?:(?:,|\s+(?:or|and|nor))\s+\w+)*")
# Which brief signals each lower tier must not be handed. Verifier is the gate
# for any change, so it is not in this map.
LOW_TIER = {
    "worker": (BUILD_WORK, CREATIVE_WORK),
    "researcher": (CREATIVE_WORK,),
    "Explore": (BUILD_WORK, CREATIVE_WORK, EDITS),
    "runner": (CREATIVE_WORK, EDITS),
}
TAIL_BYTES = 512 * 1024


def brief_signal(sub: str, brief: str) -> str:
    """The Opus-reserved word a lower-tier brief asks for, '' when none."""
    if not brief or sub not in LOW_TIER:
        return ""
    brief = NEGATED.sub(" ", brief)
    for pattern in LOW_TIER[sub]:
        found = pattern.search(brief)
        if found:
            return found.group(0).strip().lower()
    return ""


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


def advice(main: str, subagent: str, brief: str = "") -> str:
    sub = (subagent or "").strip()
    if not sub or sub in UNTIERED:
        tiers = ["worker", "verifier", "researcher", "Explore", "runner"]
        if main != "opus":
            tiers.insert(0, "planner")
            tiers.insert(0, "implementer")
        return ("agent-team: '%s' runs on your own model and starts cold. Name a tier "
                "(%s) or do the work inline." % (sub or "default", ", ".join(tiers)))
    if main and sub in SAME_TIER.get(main, ()):
        if sub == "implementer":
            return ("agent-team: Opus builds inline; implementer only for 2+ independent "
                    "packages that share no files. A same-tier subagent re-reads every file "
                    "and doubles the tokens.")
        return ("agent-team: an Opus session plans inline; planner adds a cold Opus "
                "context for no stronger opinion.")
    if sub in LOW_TIER and brief:
        signal = brief_signal(sub, brief)
        if signal:
            return ("agent-team: '%s' is a lower tier than this brief needs ('%s' work "
                    "belongs to Opus: inline, else implementer). Hand down only exact-spec "
                    "edits, sourced answers, lookups and command runs." % (sub, signal))
    return ""


def decide(payload: dict) -> str:
    if payload.get("agent_id"):  # inside a subagent: its own routing is not ours to judge
        return ""
    if payload.get("tool_name") not in ("Agent", "Task"):
        return ""
    tool_input = payload.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        return ""
    if tool_input.get("subagent_type") == "fork" or tool_input.get("model"):
        return ""  # a fork is meant to share the model; a named model is a decision already made
    main = main_model(payload.get("transcript_path") or "")
    brief = " ".join(str(tool_input.get(k) or "") for k in ("description", "prompt"))
    return advice(main, tool_input.get("subagent_type") or "", brief)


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


def _owns(command, script: Path) -> bool:
    m = re.fullmatch(r'\s*(?:"[^"]+"|\S+)\s+"([^"]+)"\s+hook\s*', str(command))
    return bool(m and os.path.normcase(os.path.abspath(m[1])) == os.path.normcase(str(script.resolve())))


def wire_claude(enable=True, settings=None, script=None) -> list:
    """Own one child hook in settings.json; every other hook stays as it was."""
    settings = Path(settings) if settings else Path(
        os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    script = Path(script or __file__).resolve()
    # Imported here: the hook itself runs on every subagent start and needs neither.
    from ponytail_auto import claude_handler, handler_text
    original = settings.read_bytes() if settings.exists() else b""
    data = json.loads(original.decode("utf-8-sig")) if original else {}
    if not isinstance(data, dict):
        raise ValueError("Claude settings must be an object; left untouched")
    if not enable and not (data.get("hooks") or {}).get("PreToolUse"):
        return ["Claude agent-route hook already absent"]
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.get("PreToolUse", []), list):
        raise ValueError("Claude hooks have an unsupported shape; left untouched")
    mine = [h for group in hooks.get("PreToolUse", []) if isinstance(group, dict) for h in group.get("hooks") or []
            if isinstance(h, dict) and _owns(handler_text(h), script)]
    wanted = claude_handler(script, ["hook"], 10, mine)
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
        owned = [isinstance(h, dict) and _owns(handler_text(h), script) for h in group["hooks"]]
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
            agent_id = extra.pop("agent_id", None)
            payload = {"tool_name": "Agent", "transcript_path": transcript(model),
                       "tool_input": {"subagent_type": sub, **extra}}
            if agent_id:
                payload["agent_id"] = agent_id
            got = decide(payload)
            if bool(got) != want:
                failures.append("%s->%s want=%s %s" % (model, sub, want, extra))

        case("claude-opus-5-6", "implementer", True)
        case("claude-opus-5-6", "planner", True)
        case("claude-opus-5-6", "worker", False)
        case("claude-sonnet-5-6", "implementer", False)
        case("claude-sonnet-5-6", "planner", False)
        case("claude-sonnet-5-6", "general-purpose", True)
        case("claude-opus-5-6", "fork", False)
        case("claude-opus-5-6", "implementer", False, agent_id="sub-1")
        case("claude-sonnet-5-6", "Plan", True)
        # Lower-tier handoffs: a brief carrying Opus work warns; mechanical
        # specs, sourced answers and the verifier gate stay quiet.
        case("claude-sonnet-5-6", "worker", False, prompt="Rename the constant in a.py and bump VERSION.txt")
        case("claude-sonnet-5-6", "worker", True, prompt="Implement a dark-mode feature in the settings page")
        case("claude-opus-5-6", "worker", True, prompt="Debug why the build fails on Windows")
        case("claude-sonnet-5-6", "Explore", True, prompt="Write the explicit scene for the adult character sheet")
        case("claude-sonnet-5-6", "runner", True, prompt="Run pytest and fix the failing test")
        case("claude-sonnet-5-6", "researcher", False, prompt="Read the docs and answer one sourced question")
        case("claude-sonnet-5-6", "researcher", False, prompt="Research how to implement a model alias safely")
        case("claude-sonnet-5-6", "Explore", False, prompt="Find where the feature flag is defined")
        case("claude-sonnet-5-6", "researcher", True, prompt="Draft the new story opening")
        case("claude-sonnet-5-6", "verifier", False, prompt="Gate the new feature implementation against the brief")
        # The tier list names only tiers the main session may hand down to.
        def says(model, sub):
            return decide({"tool_name": "Agent", "transcript_path": transcript(model),
                           "tool_input": {"subagent_type": sub}})
        sonnet_msg, opus_msg = says("claude-sonnet-5-6", "general-purpose"), says("claude-opus-5-6", "general-purpose")
        if "implementer" not in sonnet_msg or "planner" not in sonnet_msg:
            failures.append("Sonnet main: tier list must offer planner and implementer")
        if "planner" in opus_msg or "implementer" in opus_msg:
            failures.append("Opus main: tier list must not offer same-tier planner or implementer")
        if decide({"tool_name": "Bash", "tool_input": {}}):
            failures.append("non-Agent tool warned")
        if decide({"tool_name": "Agent", "transcript_path": "missing.jsonl",
                   "tool_input": {"subagent_type": "implementer"}}):
            failures.append("unknown main model warned on implementer")

        settings = Path(tmp) / "settings.json"
        keep = {"matcher": "Bash", "hooks": [{"type": "command", "command": "mine.exe --x"}]}
        settings.write_text(json.dumps({"model": "sonnet", "hooks": {"PreToolUse": [keep]}}), encoding="utf-8")
        os.environ["UABS_CLAUDE_DIRECT_HOOKS"] = "0"
        wire_claude(True, settings)
        os.environ["UABS_CLAUDE_DIRECT_HOOKS"] = "1"  # an upgrade replaces the shell line in place
        wire_claude(True, settings)
        os.environ.pop("UABS_CLAUDE_DIRECT_HOOKS")  # run by hand: the form it has stays
        second = wire_claude(True, settings)
        data = json.loads(settings.read_text(encoding="utf-8"))
        pre = data["hooks"]["PreToolUse"]
        if data.get("model") != "sonnet" or pre[0] != keep or len(pre) != 2 or "current" not in second[0]:
            failures.append("wire not idempotent or lost a user hook")
        if pre[-1]["hooks"][0].get("args") != [str(Path(__file__).resolve()), "hook"]:
            failures.append("wire did not start the program directly")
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
