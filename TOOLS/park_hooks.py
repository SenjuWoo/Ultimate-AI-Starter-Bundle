"""Park third-party hook groups that only serve an MCP server the bundle parks.

A tool installer (Roblox Studio today) writes hooks into the machine-wide
Claude settings and Codex hooks.json. They spawn a process on every prompt and
every turn end in every project, yet serve only that tool's own MCP server,
which the park step already moved out of machine-wide config (the toolbox
starts it on demand, under different tool names, so its matchers never fire).

park     moves each matching hook group into the bundle state folder
         (parked-hooks.json), verifies the saved copy, then removes it.
restore  writes the saved groups back exactly as they were.
check    reports what park would move; writes nothing.

Usage:
    python TOOLS/park_hooks.py park|restore|check [--rule roblox-studio] [--json]
"""
from __future__ import annotations

import argparse
import copy
import datetime as _dt
import json
import os
import sys
import time
from pathlib import Path

# rule id -> substring of the hook command that marks the group as that tool's.
RULES = {"roblox-studio": "StudioMCPHook"}


def _home() -> Path:
    return Path(os.environ.get("USERPROFILE") or Path.home())


def targets() -> list[tuple[str, Path]]:
    home = _home()
    return [("Claude", home / ".claude" / "settings.json"), ("Codex", home / ".codex" / "hooks.json")]


def store_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(_home() / "AppData" / "Local")
    return Path(base) / "Ultimate-AI-Starter-Bundle" / "parked-hooks.json"


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _write(path: Path, doc) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Windows: a scanner or indexer can hold the freshly written target for a
    # few milliseconds; os.replace then fails with access denied (WinError 5).
    for attempt in range(6):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.05 * (attempt + 1))


def _is_hit(hook, needles) -> bool:
    return isinstance(hook, dict) and any(n in str(hook.get("command", "")) for n in needles)


def _split(group, needles):
    """(matching hooks, the group without them) or None when nothing in it matches."""
    if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
        return None
    hit = [h for h in group["hooks"] if _is_hit(h, needles)]
    if not hit:
        return None
    rest = [h for h in group["hooks"] if not _is_hit(h, needles)]
    return hit, (dict(group, hooks=rest) if rest else None)


def find(rule_ids) -> list[dict]:
    """One entry per matching group: its position, the original group and what stays.

    A group that also runs another tool's hook keeps that hook in place (remaining);
    a group made only of the parked tool's hooks is removed whole (remaining None).
    Events that are not a list are left alone: they are not a shape either host writes.
    """
    found = []
    for provider, path in targets():
        doc = _read(path)
        hooks = doc.get("hooks") if isinstance(doc, dict) else None
        if not isinstance(hooks, dict):
            continue
        for event, groups in hooks.items():
            if not isinstance(groups, list):
                continue
            for index, group in enumerate(groups):
                for rid in rule_ids:
                    parts = _split(group, [RULES[rid]])
                    if parts:
                        found.append({"provider": provider, "path": str(path), "event": event,
                                      "rule": rid, "index": index, "group": copy.deepcopy(group),
                                      "remaining": copy.deepcopy(parts[1])})
                        break
    return found


def _key(e) -> tuple:
    return (e.get("provider"), e.get("path"), e.get("event"), e.get("rule"),
            json.dumps(e.get("group"), sort_keys=True))


def park(rule_ids) -> list[dict]:
    hits = find(rule_ids)
    if not hits:
        return []
    sp = store_path()
    store = _read(sp) or {"entries": []}
    now = _dt.datetime.now(_dt.timezone.utc).isoformat()
    known = {_key(e) for e in store["entries"]}
    for h in hits:
        if _key(h) not in known:
            store["entries"].append(dict(h, parked_utc=now))
    sp.parent.mkdir(parents=True, exist_ok=True)
    _write(sp, store)
    saved = {_key(e) for e in (_read(sp) or {"entries": []})["entries"]}
    if any(_key(h) not in saved for h in hits):  # never remove what was not saved
        raise SystemExit("the saved copy of a hook group did not verify; nothing was removed")
    needles = [RULES[r] for r in rule_ids]
    for path in {h["path"] for h in hits}:
        doc = _read(Path(path))
        for event, groups in list(doc["hooks"].items()):
            if not isinstance(groups, list):
                continue
            kept = []
            for g in groups:
                parts = _split(g, needles)
                if parts is None:
                    kept.append(g)
                elif parts[1] is not None:
                    kept.append(parts[1])
            if kept:
                doc["hooks"][event] = kept
            elif groups:  # emptied by this park; an event that was already empty stays
                del doc["hooks"][event]
        _write(Path(path), doc)
    return hits


def restore(rule_ids) -> list[dict]:
    sp = store_path()
    store = _read(sp) or {"entries": []}
    back, keep = [], []
    # Lowest position first, so each insert lands where the group was.
    for e in sorted(store["entries"], key=lambda e: (e.get("path", ""), e.get("event", ""), e.get("index", 1 << 30))):
        if e.get("rule") not in rule_ids:
            keep.append(e)
            continue
        path = Path(e["path"])
        doc = _read(path) if path.is_file() else {}
        if not isinstance(doc, dict) or not isinstance(doc.setdefault("hooks", {}), dict):
            keep.append(e)
            continue
        groups = doc["hooks"].setdefault(e["event"], [])
        if not isinstance(groups, list):
            keep.append(e)
            continue
        if e["group"] not in groups:
            remaining = e.get("remaining")
            if remaining is not None and remaining in groups:
                groups[groups.index(remaining)] = e["group"]
            else:
                groups.insert(min(int(e.get("index", len(groups))), len(groups)), e["group"])
            path.parent.mkdir(parents=True, exist_ok=True)
            _write(path, doc)
        back.append(e)
    if store["entries"] or sp.is_file():
        store["entries"] = keep
        sp.parent.mkdir(parents=True, exist_ok=True)
        _write(sp, store)
    return back


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("park", "restore", "check"))
    ap.add_argument("--rule", action="append", choices=sorted(RULES), help="default: every rule")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rules = a.rule or sorted(RULES)
    try:
        result = {"park": park, "restore": restore, "check": find}[a.command](rules)
    except (SystemExit, OSError, ValueError, KeyError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps([{k: r[k] for k in ("provider", "event", "rule")} for r in result]))
    else:
        for r in result:
            print("%s %s %s/%s" % (a.command, r["rule"], r["provider"], r["event"]))
        if not result:
            print("%s: nothing to do" % a.command)
    return 0


if __name__ == "__main__":
    sys.exit(main())
