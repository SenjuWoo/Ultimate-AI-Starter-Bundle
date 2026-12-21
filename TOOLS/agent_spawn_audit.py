#!/usr/bin/env python3
"""Count which subagents recent Claude Code sessions actually spawned, by main model.

The routing rule ("delegate down, never sideways") lives in CLAUDE.md, and only the
session logs show whether chats follow it. This reads the newest main-session logs
under ~/.claude/projects (subagent transcripts live one folder deeper and are not
read), counts `subagent_type` on every Agent/Task call in a main-thread assistant
turn, and attributes each call to the model of the turn that made it. The window
is applied to each spawn's own timestamp, not the file's mtime: a log resumed today
still holds last week's spawns, and those must not read as today's habit.

Violations it reports (the doctor warns on them, never fails):
  - an Opus turn spawning `implementer` or `planner` (Opus builds and plans inline)
  - any turn spawning `general-purpose`/`claude` (inherits the caller's model)
  - a lower tier (worker, researcher, Explore, runner) handed a brief carrying work
    the routing reserves for Opus (features, refactors, debugging, design, creative
    or adult drafting): the same signals the PreToolUse hook warns on

    python agent_spawn_audit.py [--days 7] [--max 40] [--json] [--root DIR]
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import time
from pathlib import Path


def _load_route():
    """The routing hook module: one source of the brief signals.

    Repo layout: TOOLS/agent_spawn_audit.py + TOOLS/hooks/agent_route_hook.py.
    Installed layout: tools/agent_spawn_audit.py + hooks/agent_route_hook.py.
    """
    here = Path(__file__).resolve().parent
    for cand in (here / "hooks", here.parent / "hooks", here):
        if (cand / "agent_route_hook.py").is_file():
            sys.path.insert(0, str(cand))
            try:
                import agent_route_hook
                return agent_route_hook
            except Exception:
                sys.path.pop(0)
    return None


_ROUTE = _load_route()
FAMILIES = ("fable", "opus", "sonnet", "haiku")
# Both Opus-tier agents: an Opus turn plans and builds inline (planner is
# Opus since 5.6). Fable turns in old logs have no same-tier agent left.
SAME_TIER = {"opus": ("implementer", "planner")}
UNTIERED = {"general-purpose", "claude"}


def family(model) -> str:
    model = str(model or "").lower()
    return next((f for f in FAMILIES if f in model), "?")


def brief_signal(sub: str, brief: str) -> str:
    """The Opus-reserved word a lower-tier brief asks for, '' when none."""
    return _ROUTE.brief_signal(sub, brief) if _ROUTE else ""


def violation_key(fam: str, sub: str, brief: str = "") -> str:
    if sub in UNTIERED or sub in SAME_TIER.get(fam, ()):
        return "%s->%s" % (fam, sub)
    signal = brief_signal(sub, brief)
    return "%s->%s(%s)" % (fam, sub, signal) if signal else ""


def _epoch(stamp) -> float:
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


def scan_file(path: Path):
    """Yield (family, subagent_type, epoch, brief) per spawn; skips lines that cannot hold one.

    A log that cannot be read (locked by a live session, removed mid-scan) yields
    nothing more instead of ending the whole audit.
    """
    try:
        with path.open("rb") as fh:
            for raw in fh:
                if b"subagent_type" not in raw:
                    continue
                try:
                    d = json.loads(raw)
                except Exception:
                    continue
                if d.get("type") != "assistant" or d.get("isSidechain"):
                    continue
                msg = d.get("message") or {}
                fam = family(msg.get("model"))
                when = _epoch(d.get("timestamp"))
                for block in msg.get("content") or []:
                    if (isinstance(block, dict) and block.get("type") == "tool_use"
                            and block.get("name") in ("Agent", "Task")):
                        inp = block.get("input") or {}
                        sub = inp.get("subagent_type") or "general-purpose"
                        brief = " ".join(str(inp.get(k) or "") for k in ("description", "prompt"))
                        yield fam, str(sub), when, brief
    except OSError:
        return


def audit(root: Path, days: float, limit: int) -> dict:
    cutoff = time.time() - days * 86400
    files = []
    if root.is_dir():
        for project in root.iterdir():
            if project.is_dir():
                for f in project.glob("*.jsonl"):
                    try:
                        mtime = f.stat().st_mtime
                    except OSError:
                        continue
                    if mtime >= cutoff:
                        files.append((mtime, f))
    files = [f for _, f in sorted(files, key=lambda x: x[0], reverse=True)[:limit]]
    by_family = collections.defaultdict(collections.Counter)
    sessions = collections.Counter()
    offenders = collections.Counter()
    violations = collections.Counter()
    last_violation = 0.0
    for f in files:
        seen = set()
        for fam, sub, when, brief in scan_file(f):
            if when and when < cutoff:
                continue
            by_family[fam][sub] += 1
            seen.add(fam)
            key = violation_key(fam, sub, brief)
            if key:
                violations[key] += 1
                last_violation = max(last_violation, when)
                offenders[f.parent.name] += 1
        for fam in seen:
            sessions[fam] += 1
    return {
        "root": str(root), "days": days, "files_read": len(files),
        "spawns": {k: dict(v.most_common()) for k, v in sorted(by_family.items())},
        "sessions_with_spawns": dict(sessions),
        "violations": dict(violations.most_common()),
        "violation_total": sum(violations.values()),
        "last_violation_epoch": last_violation,
        "last_violation": (time.strftime("%Y-%m-%d %H:%M", time.localtime(last_violation))
                           if last_violation else ""),
        "top_offenders": [{"project": p, "count": c} for p, c in offenders.most_common(3)],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--max", type=int, default=40)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--root", default=None)
    args = ap.parse_args(argv)
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    root = Path(args.root) if args.root else base / "projects"
    report = audit(root, args.days, args.max)
    if args.json:
        print(json.dumps(report))
        return 0
    print("Read %d session log(s) from the last %g day(s)." % (report["files_read"], args.days))
    for fam, counts in report["spawns"].items():
        print("  %s turns: %s" % (fam, ", ".join("%s %d" % kv for kv in counts.items())))
    if report["violation_total"]:
        print("Routing warnings (same-tier, untiered or lower-tier handoffs): "
              + ", ".join("%s %d" % kv for kv in report["violations"].items()))
        print("Newest: " + report["last_violation"])
        print("Top projects: " + ", ".join("%s (%d)" % (o["project"], o["count"]) for o in report["top_offenders"]))
    else:
        print("No routing warnings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
