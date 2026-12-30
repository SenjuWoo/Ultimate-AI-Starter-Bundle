#!/usr/bin/env python3
"""Where Claude Code usage really goes: context re-reads, baselines, images, advisor calls.

Reads (read-only) the session logs under ~/.claude/projects. Every request re-reads the
whole context, so the cost of a session is roughly (context size x requests); this
report measures exactly that, per request, instead of per session:

- requests, cache reads, cache writes (5m and 1h), output, per main/subagent and model
- context size per request (median, p90, max) and the share spent above 200k / 400k
- the fixed baseline: context of the first request of a session, per agent type
- observed compactions (where the context fell) and the configured compaction window
- images in tool results and an estimate of how often they were re-read afterwards
- advisor calls: they send the whole conversation uncached to the advisor model

Log facts this relies on (Claude Code 2.1.33x): one API response is written as several
lines that repeat the same message id and usage, so each id is counted once; the usage
`iterations` list carries each model call of that response, including `advisor_message`
calls that the top-level usage leaves out.

"load" is relative input-token units at API price ratios (cache read 0.1, 5m write 1.25,
1h write 2, input 1, output 5). It is the same scale for every model; it is not a bill
and it does not weigh one model against another.

    python claude_context_audit.py [--days 14] [--budget-mb 0] [--json] [--root DIR] [--settings FILE]
Exit code 0; warnings are printed, never fatal.
"""
from __future__ import annotations

import argparse
import base64
import collections
import glob
import json
import os
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

FAMILIES = ("fable", "opus", "sonnet", "haiku")
WINDOW_WARN = 400_000      # Claude Code's own "auto" compacts near 367k on 1M models
COMPACT_FLOOR = 150_000    # a drop from above this to under 45% is a compaction
IMAGE_TOKENS_DEFAULT = 1600


def family(model) -> str:
    model = str(model or "").lower()
    return next((f for f in FAMILIES if f in model), "other")


def rows(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def image_tokens(block: dict) -> int:
    """Estimate one image block: the API scales to <=1568 px long edge and ~1.15 MP; tokens ~ w*h/750."""
    data = (block.get("source") or {}).get("data") or ""
    try:
        head = base64.b64decode(data[:64] + "=" * (-len(data[:64]) % 4))
    except (ValueError, TypeError):
        return IMAGE_TOKENS_DEFAULT
    if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
        w, h = struct.unpack(">II", head[16:24])
        if w and h:
            s = min(1.0, 1568 / max(w, h), (1_150_000 / (w * h)) ** 0.5)
            return max(1, int(w * s * h * s / 750))
    return IMAGE_TOKENS_DEFAULT


def agent_type(path: str) -> str:
    if os.sep + "subagents" + os.sep not in path:
        return "main"
    meta = Path(path).with_suffix(".meta.json")
    try:
        return json.loads(meta.read_text(encoding="utf-8")).get("agentType") or "untyped"
    except (OSError, ValueError):
        return "untyped"


def epoch(stamp) -> float:
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def parse_session(path: str) -> dict:
    """One transcript -> list of requests plus image and advisor facts.

    Each request keeps its own timestamp: a log resumed today still holds last
    week's requests, and the report window applies to the request, not the file."""
    s = {"path": path, "agent": agent_type(path), "requests": [], "images": [], "advisor": []}
    seen = set()
    for d in rows(path):
        t = d.get("type")
        m = d.get("message") if isinstance(d.get("message"), dict) else {}
        if t == "assistant":
            mid = m.get("id") or d.get("requestId") or d.get("uuid")
            if mid in seen or m.get("model") == "<synthetic>":
                continue
            seen.add(mid)
            u = m.get("usage") or {}
            iters = u.get("iterations") or [u]
            for it in iters:
                rec = {k: int(it.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                       "cache_read_input_tokens", "output_tokens")}
                cc = it.get("cache_creation") or {}
                rec["cc1h"] = int(cc.get("ephemeral_1h_input_tokens") or 0)
                rec["ctx"] = rec["input_tokens"] + rec["cache_creation_input_tokens"] + rec["cache_read_input_tokens"]
                if not rec["ctx"] and not rec["output_tokens"]:
                    continue
                rec["ts"] = epoch(d.get("timestamp"))
                if it.get("type") == "advisor_message":
                    rec["model"] = it.get("model") or ""
                    s["advisor"].append(rec)
                    continue
                rec["family"] = family(m.get("model"))
                s["requests"].append(rec)
        elif t == "user":
            content = m.get("content")
            for part in content if isinstance(content, list) else []:
                if not (isinstance(part, dict) and part.get("type") == "tool_result"):
                    continue
                inner = part.get("content")
                for b in inner if isinstance(inner, list) else []:
                    if isinstance(b, dict) and b.get("type") == "image":
                        s["images"].append((len(s["requests"]), image_tokens(b)))
    return s


def compactions(reqs: list) -> list:
    """Indices where the context fell from a large size to under 45% of it."""
    out, prev = [], 0
    for i, r in enumerate(reqs):
        if prev > COMPACT_FLOOR and r["ctx"] and r["ctx"] < 0.45 * prev:
            out.append((i, prev))
        if r["ctx"]:
            prev = r["ctx"]
    return out


def load(c) -> float:
    return (c["input_tokens"] + 0.1 * c["cache_read_input_tokens"] + 5 * c["output_tokens"]
            + 2.0 * c["cc1h"] + 1.25 * (c["cache_creation_input_tokens"] - c["cc1h"]))


def pct(values, q):
    if not values:
        return 0
    v = sorted(values)
    return v[min(len(v) - 1, int(len(v) * q))]


def compaction_window(settings_path: Path) -> dict:
    """The configured window: env beats the per-model /autocompact value, which beats the top-level key."""
    out = {"env": os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW") or "", "top": None, "models": {}, "warnings": []}
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    out["top"] = data.get("autoCompactWindow")
    for model, cfg in (data.get("modelSettings") or {}).items():
        if isinstance(cfg, dict) and "autoCompactWindow" in cfg:
            out["models"][model] = cfg["autoCompactWindow"]

    def big(v):
        try:
            s = str(v).strip().lower()
            n = float(s[:-1]) * (1e6 if s.endswith("m") else 1e3) if s[-1:] in "mk" else float(s)
            return n > WINDOW_WARN
        except (ValueError, IndexError):
            return False
    if out["env"] and big(out["env"]):
        out["warnings"].append(f"CLAUDE_CODE_AUTO_COMPACT_WINDOW={out['env']} lets sessions grow past 400k; every request re-reads it")
    for model, v in out["models"].items():
        if big(v):
            out["warnings"].append(f"modelSettings.{model}.autoCompactWindow={v} lets sessions grow past 400k")
    if big(out["top"]):
        covered = out["models"] and all(str(v) == "auto" for v in out["models"].values())
        note = (" (today only models without a per-model value fall back to it; a new model release would)"
                if covered else "")
        out["warnings"].append(f"autoCompactWindow={out['top']} lets sessions grow past 400k{note}; "
                               "'auto' compacts near 367k")
    return out


def newest_logs(root: Path, cut: float, budget_mb: float) -> tuple:
    """(logs to read, how many the window holds): newest first; a budget above 0 stops at that many megabytes."""
    found = []
    for f in glob.glob(str(root / "**" / "*.jsonl"), recursive=True):
        try:
            st = os.stat(f)
        except OSError:
            continue
        if st.st_mtime > cut:
            found.append((st.st_mtime, st.st_size, f))
    found.sort(reverse=True)
    left = budget_mb * 1048576 if budget_mb > 0 else float("inf")
    files = []
    for _, size, f in found:
        if size <= left:      # one huge log does not use up the budget of the others
            files.append(f)
            left -= size
    return files, len(found)


def audit(root: Path, days: float, settings: Path, budget_mb: float = 0) -> dict:
    cut = time.time() - days * 86400
    files, in_window = newest_logs(root, cut, budget_mb)
    agg = collections.defaultdict(collections.Counter)
    ctx = collections.defaultdict(list)
    first = collections.defaultdict(list)
    sessions, comp_points = [], []
    img = collections.Counter()
    adv = collections.Counter()
    for f in files:
        s = parse_session(f)
        allreqs = s["requests"]
        kind = "main" if s["agent"] == "main" else "sub"
        # A request without a timestamp counts (fixtures, older logs); a dated one
        # outside the window does not. Positions stay on the full list.
        live = [not r["ts"] or r["ts"] >= cut for r in allreqs]
        reqs = [r for r, ok in zip(allreqs, live) if ok]
        for r in reqs:
            key = f"{kind}:{r['family']}"
            a = agg[key]
            a["requests"] += 1
            for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens", "cc1h"):
                a[k] += r[k]
            ctx[kind].append(r["ctx"])
        if allreqs and live[0]:
            first[s["agent"]].append(allreqs[0]["ctx"])
        comps = compactions(allreqs)
        comp_points += [p for i, p in comps if live[i]]
        cuts = [i for i, _ in comps] + [len(allreqs)]
        for pos, tok in s["images"]:
            if pos < len(live) and not live[pos]:
                continue
            end = next((c for c in cuts if c > pos), len(allreqs))
            img["count"] += 1
            img["tokens"] += tok
            img["reread"] += tok * max(end - pos, 0)
        for r in s["advisor"]:
            if r["ts"] and r["ts"] < cut:
                continue
            adv["calls"] += 1
            adv["sub_calls"] += kind == "sub"
            adv["input_tokens"] += r["input_tokens"] + r["cache_read_input_tokens"] + r["cache_creation_input_tokens"]
            adv["output_tokens"] += r["output_tokens"]
            adv["load"] += load(r)
        if reqs:
            tot = collections.Counter()
            for r in reqs:
                for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens", "cc1h"):
                    tot[k] += r[k]
            parent = Path(f).parents[2].name if kind == "sub" else Path(f).parent.name
            sessions.append({"project": parent, "session": Path(f).stem[:12], "agent": s["agent"],
                             "requests": len(reqs), "load": round(load(tot)), "max_ctx": max(r["ctx"] for r in reqs)})
    total = collections.Counter()
    for a in agg.values():
        total.update(a)
    tl = load(total) + adv["load"]
    shares = {}
    if tl:
        shares = {"cache_read": round(100 * 0.1 * total["cache_read_input_tokens"] / tl, 1),
                  "cache_write": round(100 * (2.0 * total["cc1h"] + 1.25 * (total["cache_creation_input_tokens"] - total["cc1h"])) / tl, 1),
                  "output": round(100 * 5 * total["output_tokens"] / tl, 1),
                  "advisor": round(100 * adv["load"] / tl, 1)}
    bands = {}
    for kind, values in ctx.items():
        s = sum(values) or 1
        bands[kind] = {"over_200k_pct": round(100 * sum(v for v in values if v > 200_000) / s, 1),
                       "over_400k_pct": round(100 * sum(v for v in values if v > 400_000) / s, 1),
                       "median": pct(values, 0.5), "p90": pct(values, 0.9), "max": max(values or [0])}
    window = compaction_window(settings)
    report = {
        "days": days, "files": len(files), "files_in_window": in_window,
        "by_kind_model": {k: dict(v) for k, v in sorted(agg.items())},
        "context": bands,
        "baseline_first_request": {k: {"sessions": len(v), "median": pct(v, 0.5)} for k, v in sorted(first.items())},
        "compactions": {"count": len(comp_points), "median_trigger": pct(comp_points, 0.5)},
        "compaction_window": window,
        "images": {"count": img["count"], "tokens": img["tokens"], "reread_tokens": img["reread"],
                   "reread_load_pct": round(100 * 0.1 * img["reread"] / tl, 1) if tl else 0},
        "advisor": dict(adv),
        "load_share_pct": shares,
        "top_sessions": sorted(sessions, key=lambda r: -r["load"])[:10],
    }
    report["advice"] = advice(report)
    return report


def advice(r: dict) -> list:
    out = list(r["compaction_window"]["warnings"])
    for agent, b in r["baseline_first_request"].items():
        if agent not in ("main", "untyped") and b["median"] > 50_000:
            out.append(f"subagent '{agent}' starts at ~{b['median'] // 1000}k tokens: give it a tools list or "
                       "disallowedTools so it does not inherit every app tool")
    if r["images"]["reread_load_pct"] >= 3:
        out.append(f"images were re-read for ~{r['images']['reread_load_pct']}% of all load: crop or zoom renders to the "
                   "region that answers (never blur them by downscaling), or combine views into one contact sheet (`magick montage`)")
    a = r["advisor"]
    if a.get("calls"):
        out.append(f"{a['calls']} advisor calls sent ~{a['input_tokens'] // max(a['calls'], 1) // 1000}k uncached "
                   f"tokens each ({a.get('sub_calls', 0)} from subagents): call it at real decision points only")
    main = r["context"].get("main") or {}
    if main.get("over_400k_pct", 0) > 15:
        out.append(f"{main['over_400k_pct']}% of main-session context tokens were re-read above 400k")
    return out


def render(r: dict) -> str:
    lines = [f"Claude Code requests, last {r['days']:g} days ({r['files']} of {r['files_in_window']} logs). load = relative input-token units."]
    lines.append("  kind:model        requests  cacheRead  cacheWrite(1h)   output")
    for k, a in r["by_kind_model"].items():
        lines.append(f"  {k:16s} {a['requests']:9d} {a['cache_read_input_tokens'] / 1e6:9.1f}M "
                     f"{a['cache_creation_input_tokens'] / 1e6:8.1f}M ({a['cc1h'] / 1e6:5.1f}M) {a['output_tokens'] / 1e6:7.2f}M")
    sh = r["load_share_pct"]
    if sh:
        lines.append(f"  load share: cache reads {sh['cache_read']}%, cache writes {sh['cache_write']}%, "
                     f"output {sh['output']}%, advisor {sh['advisor']}%")
    for kind, b in r["context"].items():
        lines.append(f"  {kind} context per request: median {b['median'] // 1000}k, p90 {b['p90'] // 1000}k, "
                     f"max {b['max'] // 1000}k; {b['over_200k_pct']}% of tokens above 200k, {b['over_400k_pct']}% above 400k")
    base = ", ".join(f"{k} {v['median'] // 1000}k" for k, v in r["baseline_first_request"].items())
    lines.append(f"  first-request baseline (median): {base}")
    c = r["compactions"]
    lines.append(f"  compactions seen: {c['count']}, median trigger {c['median_trigger'] // 1000}k")
    i = r["images"]
    lines.append(f"  images: {i['count']} (~{i['tokens'] / 1e6:.1f}M tokens), re-read ~{i['reread_tokens'] / 1e6:.0f}M tokens afterwards")
    a = r["advisor"]
    if a.get("calls"):
        lines.append(f"  advisor: {a['calls']} calls, {a['input_tokens'] / 1e6:.1f}M uncached input, {a['output_tokens'] / 1e6:.2f}M output")
    lines.append("  heaviest sessions:")
    for s in r["top_sessions"][:5]:
        lines.append(f"    {s['load'] / 1e6:6.1f}M load  {s['requests']:5d} req  max {s['max_ctx'] // 1000}k  {s['agent']:11s} {s['project'][:60]}")
    if r["advice"]:
        lines.append("Advice:")
        lines += [f"  - {x}" for x in r["advice"]]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=float, default=14)
    # CLAUDE_CONFIG_DIR moves Claude Code's whole config folder; honor it as agent_spawn_audit.py does.
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    ap.add_argument("--root", default=str(base / "projects"))
    ap.add_argument("--settings", default=str(base / "settings.json"))
    ap.add_argument("--budget-mb", type=float, default=0, help="read the newest logs up to this many megabytes; 0 = all")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    r = audit(Path(a.root), a.days, Path(a.settings), a.budget_mb)
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        print(render(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
