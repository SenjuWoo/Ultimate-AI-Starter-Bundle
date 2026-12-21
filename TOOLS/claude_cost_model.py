#!/usr/bin/env python3
"""What your Claude Code usage costs at list prices, by model, agent, workflow and cache policy.

`claude_context_audit.py` measures context size per request in relative units
that do not weigh one model against another. This report prices the same
requests with the published per-model rates (TOOLS/model_prices.json), so an
Opus request, a Sonnet request and a Haiku subagent can be added together and
compared:

- where the money goes: main session or subagent type, and which part of a
  request (cache read, cache write, output, uncached input, advisor);
- workflows: sessions grouped by the prompt that started them (one chat,
  plan only, build from a plan, resume, upgrade) and by main model, with the
  subagents and advisor calls they started;
- the same sessions re-priced on another model: what an identical token flow
  costs on Opus or Sonnet (Fable 5.2 stays in the table for old logs);
- what-if for the main session: a 5-minute cache instead of one hour, and a
  smaller auto-compact window, replayed over the recorded requests;
- what-if for subagents: a one-hour cache instead of five minutes;
- the costliest tasks: one main session with its helpers, with the hours it
  was active, tool calls per request, compactions and file edits, and the
  share of its requests the other model would have to finish in to cost the
  same (Opus for a Sonnet or Haiku chat, Sonnet for an Opus chat). The replays
  keep the token flow fixed; this is the part that shows where a stronger
  model needing fewer rounds would have been cheaper.

Reads local session logs only; nothing is uploaded or written. Prices are API
list prices: a subscription meters usage its own way, so read the result as
relative weight between choices, not as a bill.

    python TOOLS/claude_cost_model.py --days 14
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claude_context_audit as audit  # noqa: E402

PRICE_FILE = Path(__file__).resolve().parent / "model_prices.json"
EDIT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
# The paste prompts this bundle ships; each opens a different kind of session.
WORKFLOWS = (
    ("plan only", "a later, cheaper chat builds"),
    ("build from plan", "execute the architect's plan"),
    ("resume after limit", "hit a usage limit mid-task"),
    ("upgrade/audit", "upgrades it to the best version of itself"),
    ("upgrade/audit", "audits an existing project end to end"),
    ("one chat", "from where it is now to finished and verified"),
)
PARTS = ("read", "write", "output", "input")


def load_prices(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def rate(prices: dict, family: str, ctx: int) -> dict:
    p = prices.get(family) or prices["sonnet"]
    if p.get("over") and ctx > p["over"]:
        return p["long"]
    return p


def request_cost(prices: dict, r: dict, family: str | None = None, ttl: str | None = None) -> dict:
    """USD for one request, split by part. `family` re-prices it on another model."""
    p = rate(prices, family or r.get("family") or audit.family(r.get("model")), r["ctx"])
    w1 = r["cc1h"]
    w5 = r["cache_creation_input_tokens"] - w1
    if ttl == "5m":
        w5, w1 = w5 + w1, 0
    elif ttl == "1h":
        w5, w1 = 0, w5 + w1
    return {"read": r["cache_read_input_tokens"] * p["read"] / 1e6,
            "write": (w5 * p["write_5m"] + w1 * p["write_1h"]) / 1e6,
            "output": r["output_tokens"] * p["output"] / 1e6,
            "input": r["input_tokens"] * p["input"] / 1e6}


def total(c: dict) -> float:
    return sum(c[k] for k in PARTS)


def extras(path: str) -> dict:
    """Facts the request records do not carry: the opening prompt, file edits, the request
    that made the first edit, tool calls per request, and failed tool results."""
    texts, edits, errors, first_edit = [], 0, 0, None
    index, calls, seen = {}, collections.Counter(), set()
    for d in audit.rows(path):
        m = d.get("message") if isinstance(d.get("message"), dict) else {}
        content = m.get("content")
        if d.get("type") == "user":
            if isinstance(content, str):
                if len(texts) < 4 and not d.get("isMeta"):
                    texts.append(content[:20000])
                continue
            for b in content or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and len(texts) < 4 and not d.get("isMeta"):
                    texts.append(str(b.get("text", ""))[:20000])
                elif b.get("type") == "tool_result" and b.get("is_error"):
                    errors += 1
        elif d.get("type") == "assistant" and m.get("model") != "<synthetic>":
            mid = m.get("id") or d.get("requestId") or d.get("uuid")
            index.setdefault(mid, len(index))
            for b in content if isinstance(content, list) else []:
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id") not in seen:
                    seen.add(b.get("id"))
                    calls[mid] += 1
                    if b.get("name") in EDIT_TOOLS:
                        edits += 1
                        if first_edit is None:
                            first_edit = index[mid]
    return {"first": " ".join(texts), "edits": edits, "errors": errors, "split": first_edit,
            "tool_calls": sum(calls.values()), "tool_requests": len(calls)}


def task_row(prices: dict, rec: dict, helpers: list) -> dict:
    """One task: a main session plus the helpers it started. `same_cost_share` is the share
    of the main session's requests the other model would have to finish in to cost the same
    (Opus 5.6 for a Sonnet or Haiku chat, Sonnet 5.6 for an Opus chat)."""
    reqs = rec["reqs"]
    stamps = sorted(r["ts"] for r in reqs if r["ts"])
    other = "sonnet" if rec["family"] == "opus" else "opus"
    repriced = sum(total(request_cost(prices, r, family=other)) for r in reqs)
    return {
        "cost": rec["total"] + rec["advisor"] + sum(h["total"] + h["advisor"] for h in helpers),
        "main_cost": rec["total"], "family": rec["family"], "requests": len(reqs),
        "helper_requests": sum(len(h["reqs"]) for h in helpers),
        "active_hours": sum(min(b - a, 300) for a, b in zip(stamps, stamps[1:])) / 3600,
        "calls_per_request": rec["tool_calls"] / rec["tool_requests"] if rec["tool_requests"] else 0.0,
        "compactions": len(audit.compactions(reqs)), "edits": rec["edits"], "errors": rec["errors"],
        "images": rec.get("images", 0), "other": other, "other_cost": repriced,
        "same_cost_share": rec["total"] / repriced if repriced else 0.0,
        "workflow": workflow(rec["first"]), "where": os.path.basename(os.path.dirname(rec["path"]))[-28:],
    }


def workflow(first: str) -> str:
    low = first.lower()
    return next((name for name, marker in WORKFLOWS if marker in low), "typed request")


def replay_ttl_5m(prices: dict, reqs: list) -> float:
    """Main session on a 5-minute cache: cheaper writes, but an idle gap over five minutes re-writes the context."""
    cost, prev = 0.0, 0.0
    for r in reqs:
        p = rate(prices, r["family"], r["ctx"])
        cached, fresh = r["cache_read_input_tokens"], r["cache_creation_input_tokens"]
        if prev and r["ts"] and r["ts"] - prev > 300:
            fresh, cached = fresh + cached, 0
        cost += (cached * p["read"] + fresh * p["write_5m"] + r["output_tokens"] * p["output"] + r["input_tokens"] * p["input"]) / 1e6
        prev = r["ts"] or prev
    return cost


def replay_ttl_1h(prices: dict, reqs: list) -> float:
    """Subagent on a one-hour cache: dearer writes, but a pause of 5 to 60 minutes keeps the context cached."""
    cost, prev = 0.0, 0.0
    growth = sorted(r["cache_creation_input_tokens"] for r in reqs) or [0]
    typical = growth[len(growth) // 2]
    for r in reqs:
        p = rate(prices, r["family"], r["ctx"])
        cached, fresh = r["cache_read_input_tokens"], r["cache_creation_input_tokens"]
        gap = r["ts"] - prev if prev and r["ts"] else 0
        if 300 < gap <= 3600 and fresh > 0.5 * r["ctx"]:
            kept = max(fresh - typical, 0)   # an expiry re-write that a one-hour cache would have read
            fresh, cached = fresh - kept, cached + kept
        cost += (cached * p["read"] + fresh * p["write_1h"] + r["output_tokens"] * p["output"] + r["input_tokens"] * p["input"]) / 1e6
        prev = r["ts"] or prev
    return cost


def replay_window(prices: dict, reqs: list, window: int, floor: int) -> tuple:
    """The recorded context growth with compaction at `window`; each compaction restarts at `floor`."""
    cost, ctx, prev, count = 0.0, 0, 0, 0
    for r in reqs:
        p = rate(prices, r["family"], r["ctx"])
        grow = max(r["ctx"] - prev, 0) if prev else r["ctx"]
        if prev and r["ctx"] < 0.45 * prev and prev > audit.COMPACT_FLOOR:
            grow = 0                                   # a recorded compaction is not growth
        prev = r["ctx"]
        if ctx and ctx + grow > window:
            # Summarise from the warm cache, then re-write the shorter history once.
            cost += (ctx * p["read"] + 8000 * p["output"] + floor * p["write_1h"]) / 1e6
            ctx, count = floor, count + 1
        cost += (ctx * p["read"] + grow * p["write_1h"] + r["output_tokens"] * p["output"]) / 1e6
        ctx += grow
    return cost, count


def growth(reqs: list) -> list:
    """Context added by each request; a recorded compaction counts as no growth."""
    out, prev = [], 0
    for r in reqs:
        g = r["ctx"] if not prev else max(r["ctx"] - prev, 0)
        if prev > audit.COMPACT_FLOOR and r["ctx"] < 0.45 * prev:
            g = 0
        out.append(g)
        prev = r["ctx"] or prev
    return out


def flow(prices: dict, reqs: list, grows: list, family: str, start: float = 0.0,
         window: int = 367_000, floor: int = 134_000) -> tuple:
    """Replay requests on one model from a starting context: (USD, context at the end)."""
    cost, ctx = 0.0, float(start)
    for r, g in zip(reqs, grows):
        p = rate(prices, family, int(ctx))
        if ctx and ctx + g > window:
            cost += (ctx * p["read"] + 8000 * p["output"] + floor * p["write_1h"]) / 1e6
            ctx = floor
        cost += (ctx * p["read"] + g * p["write_1h"] + r["output_tokens"] * p["output"]) / 1e6
        ctx += g
    return cost, ctx


def scenarios(prices: dict, mains: list, advisor_call: float, floor: int) -> dict:
    """One recorded job, priced as each way of splitting it between models and chats.

    The split point is the request that made the first file edit: everything
    before it is orientation and planning, everything after is building."""
    names = ("Opus, one chat", "Sonnet, one chat", "Sonnet, one chat + 3 Opus advisor calls",
             "Opus plans, same chat switched to Sonnet", "Opus plans, fresh Sonnet chat builds",
             "Opus plans, fresh Sonnet chat (re-reads half)", "Sonnet plans, fresh Sonnet chat builds",
             "Sonnet plans, fresh Sonnet chat (re-reads half)")
    tot, used, shares = collections.Counter(), 0, []
    for m in mains:
        reqs, k = m["reqs"], m.get("split")
        if k is None or k < 5 or len(reqs) - k < 20:
            continue
        used += 1
        shares.append(k / len(reqs))
        g = growth(reqs)
        base = reqs[0]["ctx"]
        fo = prices["sonnet"]["write_1h"] / 1e6
        plan_f, ctx_s = flow(prices, reqs[:k], g[:k], "opus", floor=floor)
        plan_o, _ = flow(prices, reqs[:k], g[:k], "sonnet", floor=floor)
        half = base + 0.5 * max(ctx_s - base, 0)
        build = {start: flow(prices, reqs[k:], g[k:], "sonnet", start=start, floor=floor)[0] for start in (ctx_s, base, half)}
        one_sonnet = flow(prices, reqs, g, "sonnet", floor=floor)[0]
        for name, v in zip(names, (
                flow(prices, reqs, g, "opus", floor=floor)[0], one_sonnet, one_sonnet + 3 * advisor_call,
                plan_f + ctx_s * fo + build[ctx_s], plan_f + base * fo + build[base], plan_f + half * fo + build[half],
                plan_o + base * fo + build[base], plan_o + half * fo + build[half])):
            tot[name] += v
    return {"sessions": used, "plan_share": statistics.median(shares) if shares else 0, "totals": dict(tot), "order": names}


def model(root: Path, days: float, prices: dict) -> dict:
    cut = time.time() - days * 86400
    files = [f for f in glob.glob(str(root / "**" / "*.jsonl"), recursive=True) if os.path.getmtime(f) > cut]
    groups = collections.defaultdict(lambda: collections.Counter())
    mains, subs_of = {}, collections.defaultdict(list)
    floors = []
    daily = collections.defaultdict(collections.Counter)
    facts = collections.defaultdict(collections.Counter)
    for f in files:
        s = audit.parse_session(f)
        reqs = [r for r in s["requests"] if not r["ts"] or r["ts"] >= cut]
        adv = [r for r in s["advisor"] if not r["ts"] or r["ts"] >= cut]
        if not reqs and not adv:
            continue
        kind = "main" if s["agent"] == "main" else "sub:" + s["agent"]
        rec = {"path": f, "kind": kind, "reqs": reqs, "cost": collections.Counter(), "advisor": 0.0, "advisor_calls": len(adv)}
        for r in reqs:
            c = request_cost(prices, r)
            key = f"{kind} ({r['family']})"
            for k in PARTS:
                groups[key][k] += c[k]
                rec["cost"][k] += c[k]
            groups[key]["requests"] += 1
            groups[key]["out_tokens"] += r["output_tokens"]
            groups[key]["ctx_sum"] += r["ctx"]
            if r["ts"]:
                daily[time.strftime("%m-%d", time.localtime(r["ts"]))]["main" if kind == "main" else "sub"] += total(c)
        for r in adv:
            r = dict(r, family=audit.family(r.get("model")))
            a = total(request_cost(prices, r))
            rec["advisor"] += a
            groups["advisor calls"]["input"] += a
            groups["advisor calls"]["requests"] += 1
        rec["total"] = total(rec["cost"])
        rec["images"] = len(s["images"])
        rec["family"] = collections.Counter(r["family"] for r in reqs).most_common(1)[0][0] if reqs else "other"
        rec.update(extras(f))
        fk = facts[f"{kind} ({rec['family']})"]
        for k in ("tool_calls", "tool_requests", "errors", "edits"):
            fk[k] += rec[k]
        rec["writes"] = sum(r["cache_creation_input_tokens"] for r in reqs)
        if kind == "main":
            rec["switches"] = sum(1 for a, b in zip(reqs, reqs[1:]) if a["family"] != b["family"])
            mains[os.path.splitext(f)[0]] = rec
            floors += [reqs[i]["ctx"] for i, _ in audit.compactions(reqs) if i < len(reqs)]
        else:
            subs_of[os.path.dirname(os.path.dirname(f))].append(rec)
    grand = sum(total(c) for c in groups.values())
    floor = int(statistics.median(floors)) if floors else 120_000

    flows = collections.defaultdict(list)
    for key, m in mains.items():
        subs = subs_of.get(key, [])
        sub_cost = sum(s["total"] + s["advisor"] for s in subs)
        row = {"main": m["total"], "subs": sub_cost, "advisor": m["advisor"] + sum(s["advisor"] for s in subs),
               "all": m["total"] + sub_cost + m["advisor"], "edits": m["edits"] + sum(s["edits"] for s in subs),
               "requests": len(m["reqs"]), "spawns": len(subs), "switches": m["switches"],
               "output": sum(r["output_tokens"] for r in m["reqs"])}
        m["row"] = row
        if len(m["reqs"]) >= 20:                      # a real working session, not a one-question chat
            flows[(workflow(m["first"]), m["family"])].append(row)

    def reprice(recs, family):
        return sum(total(request_cost(prices, r, family=family)) for m in recs for r in m["reqs"])

    main_recs = list(mains.values())
    sub_recs = [s for subs in subs_of.values() for s in subs]
    builders = [s for s in sub_recs if s["kind"] in ("sub:implementer", "sub:general-purpose")]
    actual_main = sum(m["total"] for m in main_recs)
    whatif = {
        "main_actual": actual_main,
        "main_5m_cache": sum(replay_ttl_5m(prices, m["reqs"]) for m in main_recs),
        "sub_actual": sum(s["total"] for s in sub_recs),
        "sub_1h_cache": sum(replay_ttl_1h(prices, s["reqs"]) for s in sub_recs),
        "windows": {},
        "floor": floor,
    }
    base_cost, base_n = 0.0, 0
    for w in (10**9, 500_000, 367_000, 300_000, 250_000, 200_000):
        cost = n = 0
        for m in main_recs:
            c, k = replay_window(prices, m["reqs"], w, min(floor, int(w * 0.5)))
            cost, n = cost + c, n + k
        if w == 367_000:
            base_cost, base_n = cost, n
        whatif["windows"][w] = (cost, n)
    whatif["window_base"] = (base_cost, base_n)
    adv_n = int(groups["advisor calls"].get("requests", 0))
    adv_call = groups["advisor calls"].get("input", 0) / adv_n if adv_n else 1.1
    return {
        "scenarios": scenarios(prices, main_recs, adv_call, floor), "advisor_call": adv_call,
        "daily": {k: dict(v) for k, v in sorted(daily.items())}, "facts": {k: dict(v) for k, v in facts.items()},
        "days": days, "grand": grand, "groups": {k: dict(v) for k, v in groups.items()},
        "flows": {f"{k[0]} | {k[1]}": v for k, v in flows.items()},
        "reprice": {
            "main sessions": {fam: reprice(main_recs, fam) for fam in ("opus", "sonnet")},
            "builder subagents": {fam: reprice(builders, fam) for fam in ("opus", "sonnet")},
        },
        "whatif": whatif,
        "tasks": sorted((task_row(prices, m, subs_of.get(key, [])) for key, m in mains.items() if m["reqs"]),
                        key=lambda t: -t["cost"])[:8],
        "switches": sum(m["switches"] for m in main_recs),
        "advisor_calls": sum(m["advisor_calls"] for m in main_recs) + sum(s["advisor_calls"] for s in sub_recs),
        "spawn": {kind: {"n": len(v), "median": statistics.median(s["total"] for s in v),
                         "first_ctx": statistics.median(s["reqs"][0]["ctx"] for s in v if s["reqs"]),
                         "writes": statistics.median(s["writes"] for s in v), "requests": statistics.median(len(s["reqs"]) for s in v),
                         "first_cost": statistics.median(total(request_cost(prices, s["reqs"][0])) for s in v if s["reqs"])}
                  for kind, v in ((k, [s for s in sub_recs if s["kind"] == k and s["reqs"]]) for k in sorted({s["kind"] for s in sub_recs})) if v},
    }


def render(r: dict, prices: dict) -> str:
    g = r["grand"] or 1.0
    out = [f"Claude Code cost at list prices, last {r['days']:g} days: ${g:,.0f} equivalent (relative weight, not a bill)", "",
           f"  {'who':30} {'requests':>8} {'share':>6}  {'read':>4} {'write':>5} {'out':>4}  {'$/request':>9} {'avg ctx':>7} {'calls/req':>9} {'errors/100':>10}"]
    for key, c in sorted(r["groups"].items(), key=lambda kv: -sum(kv[1].get(k, 0) for k in PARTS)):
        t = sum(c.get(k, 0) for k in PARTS)
        if t < 0.002 * g:
            continue
        n = max(int(c.get("requests", 0)), 1)
        fk = r["facts"].get(key, {})
        tail = (f"  {t / n:9.3f} {c.get('ctx_sum', 0) / n / 1000:6.0f}k {fk.get('tool_calls', 0) / max(fk.get('tool_requests', 0), 1):9.2f} "
                f"{100 * fk.get('errors', 0) / n:10.1f}") if key != "advisor calls" else f"  {t / n:9.3f}"
        out.append(f"  {key:30} {n:8d} {100 * t / g:5.1f}%  " + " ".join(
            f"{100 * c.get(k, 0) / t:{w}.0f}%" for k, w in (("read", 3), ("write", 4), ("output", 3))) + tail)
    parts = collections.Counter()
    for key, c in r["groups"].items():
        for k in PARTS:
            parts["advisor" if key == "advisor calls" else k] += c.get(k, 0)
    out += ["", "  by part: " + ", ".join(f"{k} {100 * v / g:.0f}%" for k, v in parts.most_common()),
            f"  model switches inside a main session: {r['switches']} (each one re-reads the whole history uncached)",
            "", "Sessions by the prompt that opened them (20+ requests; cost includes their subagents and advisor calls):",
            f"  {'workflow | main model':34} {'n':>3} {'median $':>9} {'total $':>8} {'main':>5} {'subs':>5} {'adv':>4} {'$ / edit':>8} {'med req':>7}"]
    for key, rows in sorted(r["flows"].items(), key=lambda kv: -sum(x["all"] for x in kv[1])):
        tot = sum(x["all"] for x in rows)
        edits = sum(x["edits"] for x in rows)
        out.append(f"  {key:34} {len(rows):3d} {statistics.median(x['all'] for x in rows):9.2f} {tot:8.0f} "
                   f"{100 * sum(x['main'] for x in rows) / tot:4.0f}% {100 * sum(x['subs'] for x in rows) / tot:4.0f}% "
                   f"{100 * sum(x['advisor'] for x in rows) / tot:3.0f}% {(tot / edits if edits else 0):8.2f} "
                   f"{statistics.median(x['requests'] for x in rows):7.0f}")
    sc = r["scenarios"]
    ref = sc["totals"].get("Sonnet, one chat") or 1.0
    out += ["", f"One job, split between models and chats ({sc['sessions']} recorded sessions replayed; planning = the "
                f"{100 * sc['plan_share']:.0f}% of requests before the first file edit; Sonnet one chat = 100):"]
    out += [f"  {name:46} {100 * sc['totals'][name] / ref:5.0f}   ${sc['totals'][name]:,.0f}" for name in sc["order"] if name in sc["totals"]]
    out += [f"  (one advisor call: ${r['advisor_call']:.2f} measured; a model switch re-writes the context once on the new model)"]
    out += ["", "The same recorded token flow, priced on another model (work and context identical; only the rates change):"]
    for name, by in r["reprice"].items():
        out.append(f"  {name:20} " + "   ".join(f"{fam} ${v:,.0f}" for fam, v in by.items()))
    w = r["whatif"]
    out += ["", "Subagent spawns (median per spawn):",
            *[f"  {k:22} n {v['n']:3d}   whole run ${v['median']:7.2f}, {v['requests']:4.0f} requests, {v['writes'] / 1000:5.0f}k tokens written to cache   first request {v['first_ctx'] / 1000:3.0f}k tokens, ${v['first_cost']:.3f}"
              for k, v in sorted(r["spawn"].items(), key=lambda kv: -kv[1]["median"] * kv[1]["n"])],
            "", "What-if, replayed over the recorded requests:",
            f"  main sessions, cache one hour (as recorded): ${w['main_actual']:,.0f}   five minutes instead: ${w['main_5m_cache']:,.0f}",
            f"  subagents, cache five minutes (as recorded): ${w['sub_actual']:,.0f}   one hour instead: ${w['sub_1h_cache']:,.0f}",
            f"  auto-compact window (compaction restarts near {w['floor'] / 1000:.0f}k, the recorded median):"]
    base = w["window_base"][0]
    for win, (cost, n) in w["windows"].items():
        label = "never" if win >= 10**9 else f"{win // 1000}k"
        out.append(f"    {label:>6}: ${cost:,.0f} ({(100 * (cost - base) / base if base else 0.0):+.0f}% vs 367k), {n} compactions")
    out += ["", "Costliest tasks (a main session with its helpers; 'pays under' is the share of the main",
            "session's requests the other model would have to finish in to cost the same):"]
    for t in r.get("tasks", []):
        verdict = (f"sonnet costs the same at up to {100 * t['same_cost_share']:.0f}% of the requests" if t["family"] == "opus"
                   else f"opus pays under {100 * t['same_cost_share']:.0f}% of the requests")
        out.append(f"  ${t['cost']:>6,.0f}  {t['family']:<6} {t['requests']:>5} req  {t['active_hours']:>4.1f} h  "
                   f"{t['calls_per_request']:.2f} calls/req  {t['compactions']:>2} compactions  {t['edits']:>3} edits  "
                   f"{t['images']:>3} images  {verdict}  [{t['workflow']}] {t['where']}")
    out += ["", "Per day (main / subagents): " + "  ".join(f"{d} ${v.get('main', 0):.0f}/{v.get('sub', 0):.0f}" for d, v in r["daily"].items())]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--root", default=str(base / "projects"))
    ap.add_argument("--prices", default=str(PRICE_FILE))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    prices = load_prices(Path(a.prices))
    r = model(Path(a.root), a.days, prices)
    print(json.dumps(r, indent=1, default=str) if a.json else render(r, prices))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
