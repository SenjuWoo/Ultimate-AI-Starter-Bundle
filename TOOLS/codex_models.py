#!/usr/bin/env python3
"""Which model each Codex helper agent runs, decided from the models this Codex really lists.

    python TOOLS/codex_models.py            what every agent runs, and what it would run
    python TOOLS/codex_models.py --apply    write that into the bundle's agents in ~/.codex/agents
    python TOOLS/codex_models.py --check    exit 1 when --apply would change something

The main session stays on MAIN and so does the verifier: the last word belongs to
the strongest model. The other roles take a sibling of the same generation as
soon as Codex offers one, by the job it is made for, and go back to MAIN when it
disappears from the list. Without a readable list that names MAIN nothing moves:
a missing or half-written file says nothing about the models. Nothing older than
FLOOR is ever chosen. The upstream watch runs this
once a day and the installer after it writes the agents, so a new model is picked
up without an update of the bundle, and the prompt hint says that it happened.

An owner's own choice wins: ~/.uabs/profile/codex-models.json, for example
    {"worker": "gpt-6.3-sol", "explorer": {"model": "gpt-6.3-luna", "effort": "low"}}
or {"adopt": false} to keep every agent on MAIN.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

MAIN = "gpt-6.3-astra"
FLOOR = (6, 3)
STAMP = "uabs-managed: agent-tier"
# What an agent runs on MAIN. build_provider_agents.py writes these into the shipped files.
# "" writes no effort: Codex then uses agents.default_subagent_reasoning_effort (medium) and the
# main session can ask for more on a hard package. A written effort cannot be raised at spawn time.
BASE = {"worker": "", "verifier": "", "researcher": "medium", "explorer": "medium", "runner": "low"}
# Families a role may move to, best fit first: Sol builds, Terra reads pages and pictures, Luna is quick.
# MAIN is always the fallback, and a role that is not here never leaves it.
SIBLINGS = {"worker": ("sol",), "researcher": ("terra", "sol"), "explorer": ("luna", "terra", "sol"), "runner": ("luna",)}
SIBLING_EFFORT = {"worker": "high"}   # a smaller model thinks a little longer about a build; the rest use medium
OPEN = "effort per spawn"
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")
SLUG = re.compile(r"^gpt-(\d+(?:\.\d+)*)-([a-z]+)$")


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def owner_file() -> Path:
    return Path(os.environ.get("UABS_CODEX_MODELS") or Path.home() / ".uabs" / "profile" / "codex-models.json")


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def listed(cache) -> dict:
    """slug -> record of every model the model picker shows; {} when the cache is missing or has another shape."""
    rows = cache.get("models") if isinstance(cache, dict) else None
    return {m["slug"]: m for m in (rows if isinstance(rows, list) else []) if isinstance(m, dict) and isinstance(m.get("slug"), str) and m.get("visibility") == "list"}


def version_of(slug: str):
    """((6, 3), 'sol') of 'gpt-6.3-sol', else None."""
    m = SLUG.match(slug)
    return (tuple(int(n) for n in m.group(1).split(".")), m.group(2)) if m else None


def effort_for(record: dict, wanted: str) -> str:
    """The wanted effort, or the nearest one below it that the model has."""
    rows = record.get("supported_reasoning_levels")
    levels = [level.get("effort") if isinstance(level, dict) else level for level in (rows if isinstance(rows, list) else [])]
    known = [e for e in EFFORTS if e in levels]
    if not wanted or not known or wanted in known:
        return wanted
    below = [e for e in known if EFFORTS.index(e) < EFFORTS.index(wanted)]
    return below[-1] if below else known[0]


def choose(cache, owner=None) -> dict:
    """{'roles': {role: {model, effort, why}}, 'notes': [...], 'known': bool} for this cache and the owner's own file.

    `known` is False when the list cannot decide anything; plan() then keeps what each agent runs now."""
    models, notes = listed(cache), []
    roles = {role: {"model": MAIN, "effort": effort, "why": "main model"} for role, effort in BASE.items()}
    owner = owner if isinstance(owner, dict) else {}
    if not models:
        notes.append("no readable model list from Codex yet: every agent keeps the model it has")
    elif MAIN not in models:
        notes.append("Codex does not list %s: agents keep the model they have; check the main model" % MAIN)
    # An agent the main session cannot drive is no use: the same multi-agent protocol, or it is not offered.
    protocol = models.get(MAIN, {}).get("multi_agent_version")
    best, spare = {}, []
    for slug, record in models.items():
        parsed = version_of(slug)
        if not parsed or parsed[0] < FLOOR:
            continue
        number, family = parsed
        if family == "astra":
            if slug != MAIN and number > version_of(MAIN)[0]:
                notes.append("%s is listed: a newer main model is your choice" % slug)
        elif not any(family in wanted for wanted in SIBLINGS.values()):
            spare.append(slug)
        elif protocol and record.get("multi_agent_version") != protocol:
            notes.append("%s is listed but cannot be driven as an agent by %s" % (slug, MAIN))
        elif family not in best or number > best[family][0]:
            best[family] = (number, slug)
    if spare:
        notes.append("no role is set for %s: name one in %s" % (", ".join(sorted(spare)), owner_file().name))
    if owner.get("adopt", True) and MAIN in models:
        for role, families in SIBLINGS.items():
            slug = next((best[f][1] for f in families if f in best), None)
            if slug:
                roles[role] = {"model": slug, "effort": effort_for(models[slug], SIBLING_EFFORT.get(role, "medium")), "why": "listed by Codex"}
    for role, wish in owner.items():
        wish = {"model": wish} if isinstance(wish, str) else wish
        if role not in roles or not isinstance(wish, dict) or not models:
            continue
        model = str(wish.get("model") or roles[role]["model"])
        if model not in models:
            notes.append("%s asks for %s, which Codex does not list: it keeps %s" % (role, model, roles[role]["model"]))
            continue
        roles[role] = {"model": model, "effort": str(wish.get("effort") or effort_for(models.get(model, {}), roles[role]["effort"])), "why": "your choice"}
    return {"roles": roles, "notes": notes, "known": MAIN in models}


LINES = {"model": re.compile(r'(?m)^model = "([^"\r\n]*)"'), "effort": re.compile(r'(?m)^model_reasoning_effort = "([^"\r\n]*)"')}


def plan(home: Path, cache=None, owner=None) -> dict:
    """What every installed bundle agent runs now and should run. Files without the bundle's stamp are the user's own."""
    result = choose(read_json(home / "models_cache.json") if cache is None else cache,
                    read_json(owner_file()) if owner is None else owner)
    for role, want in result["roles"].items():
        path = home / "agents" / (role + ".toml")
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            want["state"] = "not installed"
            continue
        found = {key: rx.search(text) for key, rx in LINES.items()}
        if STAMP not in text or not found["model"]:
            want["state"] = "your own file"
            continue
        want["now"] = {key: m.group(1) if m else "" for key, m in found.items()}
        if not result["known"] and want["why"] != "your choice":
            want.update(want["now"], why="as it is")
        want["state"] = "current" if (want["now"]["model"], want["now"]["effort"]) == (want["model"], want["effort"]) else "change"
    return result


def apply(home: Path | None = None, cache=None, owner=None) -> dict:
    """Write the plan; {'changed': [...]} names every agent that moved."""
    home = home or codex_home()
    result = plan(home, cache, owner)
    result["changed"] = []
    for role, want in result["roles"].items():
        if want["state"] != "change":
            continue
        if not re.fullmatch(r"[\w.:-]+", want["model"]) or not re.fullmatch(r"\w*", want["effort"]):
            result["notes"].append("%s: not a model and effort name, left alone" % role)
            continue
        path = home / "agents" / (role + ".toml")
        text = path.read_bytes().decode("utf-8")
        nl = "\r\n" if "\r\n" in text else "\n"
        text = re.sub(LINES["effort"].pattern + r"\r?\n", "", text, count=1)
        lines = ['model = "%s"' % want["model"]] + (['model_reasoning_effort = "%s"' % want["effort"]] if want["effort"] else [])
        text = LINES["model"].sub(nl.join(lines), text, count=1)
        spare = path.with_name(path.name + ".tmp")
        spare.write_bytes(text.encode("utf-8"))
        os.replace(spare, path)
        want["state"] = "current"
        result["changed"].append("%s: %s -> %s (%s)" % (role, want["now"]["model"], want["model"], want["effort"] or OPEN))
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog="Own choice: %s" % owner_file().name)
    ap.add_argument("--apply", action="store_true", help="write the models into the installed agents")
    ap.add_argument("--check", action="store_true", help="exit 1 when --apply would change something")
    ap.add_argument("--codex-home", type=Path, default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    home = a.codex_home or codex_home()
    result = apply(home) if a.apply else plan(home)
    if a.json:
        print(json.dumps(result, indent=1))
    else:
        print("main session  %s (yours to change in config.toml)" % MAIN)
        for role, want in result["roles"].items():
            was = want.get("now", {})
            moved = "  (now %s, %s)" % (was["model"], was["effort"] or OPEN) if want["state"] == "change" else ""
            print("%-12s  %s, %s  [%s; %s]%s" % (role, want["model"], want["effort"] or OPEN, want["why"], want["state"], moved))
        for line in result.get("changed", []):
            print("changed  " + line)
        for note in result["notes"]:
            print("note  " + note)
    return 1 if a.check and any(w["state"] == "change" for w in result["roles"].values()) else 0


if __name__ == "__main__":
    sys.exit(main())
