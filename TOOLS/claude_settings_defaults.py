#!/usr/bin/env python3
"""Bundle-owned Claude Code settings: the few keys that change host behaviour.

Prose in CLAUDE.md cannot outvote a harness that injects its own instruction
every session. Claude Code appends `Co-Authored-By: <model>` to commits and a
"Generated with Claude Code" footer to PRs unless settings say otherwise, and
it reminds the model of that in every session. The settings key is the lever
(https://code.claude.com/docs/en/settings-reference):

    "attribution": {"commit": "", "pr": "", "sessionUrl": false}

Only keys listed in DEFAULTS are touched. A key the operator set to their own
non-AI value is kept; an AI attribution value is blanked. Model, advisor,
effort and every other personal setting are never written here.

    claude_settings_defaults.py --apply [--settings <path>]
    claude_settings_defaults.py --check [--settings <path>]   exit 1 when a default is missing
    claude_settings_defaults.py --selftest
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

AI = re.compile(r"claude|anthropic|openai|codex|gemini|copilot|grok|generated with", re.I)
ATTRIBUTION = {"commit": "", "pr": "", "sessionUrl": False}


def settings_path(args: list[str]) -> Path:
    if "--settings" in args:
        return Path(args[args.index("--settings") + 1])
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude")) / "settings.json"


def desired(current: dict) -> dict:
    """The settings object with the bundle defaults applied."""
    out = dict(current)
    attr = current.get("attribution")
    if attr is False:
        return out  # Claude Code >= 2.1.281 shorthand for all three off
    attr = dict(attr) if isinstance(attr, dict) else {}
    for key, value in ATTRIBUTION.items():
        have = attr.get(key)
        if key not in attr:
            attr[key] = value
        elif isinstance(have, str) and have and AI.search(have):
            attr[key] = ""
        elif key == "sessionUrl" and have is True:
            attr[key] = False
    out["attribution"] = attr
    # The deprecated key is ignored once attribution is set; drop a stale true.
    if out.get("includeCoAuthoredBy") is True:
        out["includeCoAuthoredBy"] = False
    return out


def load(path: Path) -> tuple[dict, bytes]:
    if not path.is_file():
        return {}, b""
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8-sig") or "{}")
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")
    return data, raw


def apply(path: Path) -> int:
    try:
        data, raw = load(path)
    except (OSError, ValueError) as exc:
        print(f"SKIP: {exc}; settings left alone")
        return 1
    new = desired(data)
    if new == data:
        print("Claude attribution: already off")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    if raw:
        # One rolling recovery copy (one last-known-good rollback).
        for old in path.parent.glob(path.name + ".before-uabs-attribution*.bak"):
            try:
                old.unlink()
            except OSError:
                pass
        path.with_name(path.name + ".before-uabs-attribution.bak").write_bytes(raw)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(new, fh, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    print("Claude attribution: turned off (commit trailer, PR footer, session URL)")
    return 0


def check(path: Path) -> int:
    try:
        data, _ = load(path)
    except (OSError, ValueError) as exc:
        print(f"UNKNOWN: {exc}")
        return 1
    if desired(data) == data:
        print("Claude attribution: off")
        return 0
    print("Claude attribution: ON (commit trailer / PR footer still added)")
    return 1


def selftest() -> int:
    cases = [
        ({}, {"attribution": ATTRIBUTION}),
        ({"model": "sonnet"}, {"model": "sonnet", "attribution": ATTRIBUTION}),
        ({"attribution": {"commit": "Co-Authored-By: Claude <noreply@anthropic.com>"}},
         {"attribution": ATTRIBUTION}),
        ({"attribution": {"commit": "Signed-off-by: me", "pr": "", "sessionUrl": False}},
         {"attribution": {"commit": "Signed-off-by: me", "pr": "", "sessionUrl": False}}),
        ({"attribution": False}, {"attribution": False}),
        ({"includeCoAuthoredBy": True}, {"includeCoAuthoredBy": False, "attribution": ATTRIBUTION}),
    ]
    for given, want in cases:
        if desired(given) != want:
            print("CLAUDE SETTINGS SELFTEST: FAIL", given, desired(given))
            return 1
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "settings.json"
        p.write_text(json.dumps({"model": "sonnet", "advisorModel": "opus"}), encoding="utf-8")
        apply(p)
        if check(p) != 0 or json.loads(p.read_text(encoding="utf-8"))["model"] != "sonnet":
            print("CLAUDE SETTINGS SELFTEST: FAIL - apply/check round trip")
            return 1
    print("CLAUDE SETTINGS SELFTEST: PASS")
    return 0


def main() -> int:
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    if "--apply" in args:
        return apply(settings_path(args))
    if "--check" in args:
        return check(settings_path(args))
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
