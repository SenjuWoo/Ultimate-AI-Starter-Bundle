#!/usr/bin/env python3
"""Bundle-owned Claude Code settings: the few keys that change host behaviour.

Prose in CLAUDE.md cannot outvote a harness that injects its own instruction
every session. Claude Code appends `Co-Authored-By: <model>` to commits and a
"Generated with Claude Code" footer to PRs unless settings say otherwise, and
it reminds the model of that in every session. The settings key is the lever
(https://code.claude.com/docs/en/settings-reference):

    "attribution": {"commit": "", "pr": "", "sessionUrl": false}

It can also load another app's home AGENTS.md (Codex, Kimi, Grok, Antigravity)
as project instructions when that folder is added to the session, on top of the
same contract in CLAUDE.md. `claudeMdExcludes` skips those files for Claude only
(https://code.claude.com/docs/en/memory#exclude-specific-claude-md-files:
globs matched against absolute paths; `**/` patterns checked on Windows with
Claude Code 2.1.354).

Only these keys are touched. An attribution value the operator set to their own
non-AI text is kept; an AI attribution value is blanked. Exclude entries are
added after the operator's own list; the operator's are never removed, and one of
the four below goes again once CLAUDE.md imports that file on purpose. Model,
advisor, effort and every other personal setting are never written here.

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
# The instruction files the other apps keep in their own home folders.
EXCLUDES = ("**/.codex/AGENTS.md", "**/.kimi-code/AGENTS.md", "**/.grok/AGENTS.md", "**/.gemini/config/AGENTS.md")


APPLY = "python TOOLS/claude_settings_defaults.py --apply"


def settings_path(args: list[str]) -> Path:
    if "--settings" in args:
        return Path(args[args.index("--settings") + 1])
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude")) / "settings.json"


FENCE = re.compile(r"[ \t]*(?:(?:[-*+]|\d{1,9}[.)]|>)[ \t]+)*(`{3,}(?=[^`]*$)|~{3,})")


def without_code_blocks(markdown: str) -> str:
    """The text outside fenced code blocks. A fence that is never closed counts as text: an import too many costs
    a few tokens, one too few takes a file away from the user."""
    lines, kept, k = markdown.splitlines(), [], 0
    while k < len(lines):
        fence = FENCE.match(lines[k])
        if fence:
            quoted = ">" in fence.group()
            before = lines[k][:fence.start(1)]
            inside = len(before.expandtabs(4)) if before.strip() and not quoted else 0  # where the text of a list item starts
            closing = re.compile((r"[ \t>]*" if quoted else r"[ \t]*") + re.escape(fence.group(1)[0]) + "{%d,}[ \\t]*" % len(fence.group(1)))
            end = None
            for j in range(k + 1, len(lines)):
                if quoted and not lines[j].lstrip().startswith(">"):
                    break  # the quote is over, and the block in it
                line = lines[j].expandtabs(4)
                if line.strip() and len(line) - len(line.lstrip()) < inside:
                    break  # so is the list item
                if closing.fullmatch(lines[j]):
                    end = j
                    break
            if end is not None:
                k = end + 1
                continue
        kept.append(lines[k])
        k += 1
    return "\n".join(kept)


def imported(claude_md: str) -> set[str]:
    """The EXCLUDES entries whose file CLAUDE.md imports: an exclude would drop that @import too."""
    # Claude Code does not import what stands in a code block or a `code span`.
    text = re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", " ", without_code_blocks(claude_md)).replace("\\", "/")
    return {p for p in EXCLUDES if re.search(r"@\S*" + re.escape(p[2:]), text)}


def desired(current: dict, claude_md: str = "") -> dict:
    """The settings object with the bundle defaults applied."""
    out = dict(current)
    have = current.get("claudeMdExcludes", [])
    if isinstance(have, list):
        wanted = list(imported(claude_md))  # a list: an entry of the user may be of any type
        listed = [p for p in have if p not in wanted] + [p for p in EXCLUDES if p not in have and p not in wanted]
        if listed != have:
            out["claudeMdExcludes"] = listed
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


def imports(path: Path) -> str:
    """The CLAUDE.md beside these settings, which may import another app's file."""
    try:
        return path.with_name("CLAUDE.md").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def excludes_note(data: dict) -> str:
    """Why the excludes could not be added, or ''."""
    if isinstance(data.get("claudeMdExcludes", []), list):
        return ""
    return ("Claude instructions: claudeMdExcludes in settings.json is not a list, so it was left alone and other apps' "
            "AGENTS.md files can still load. Make it a list, or remove it and run: " + APPLY)


def attribution_differs(new: dict, old: dict) -> bool:
    return any(new.get(key) != old.get(key) for key in ("attribution", "includeCoAuthoredBy"))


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
    new = desired(data, imports(path))
    note = excludes_note(data)
    if new == data:
        print("Claude attribution: already off; " + (note or "other apps' AGENTS.md files: already excluded"))
        return 0
    done = [note] if note else []
    turned_off = attribution_differs(new, data)
    if turned_off:
        done.append("Claude attribution: turned off (commit trailer, PR footer, session URL)")
    if new.get("claudeMdExcludes") != data.get("claudeMdExcludes"):
        done.append("Claude instructions: other apps' AGENTS.md files excluded, except those CLAUDE.md imports (claudeMdExcludes)")
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = list(path.parent.glob(path.name + ".before-uabs-attribution*.bak"))
    if raw and (turned_off or not saved):
        # One recovery copy, of the settings before attribution was last turned off:
        # another change must not replace the earlier value the uninstaller points to.
        for old in saved:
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
    print("; ".join(done))
    return 0


def check(path: Path) -> int:
    """One line per finding, each with what to do: the doctor shows them as they are."""
    try:
        data, _ = load(path)
    except (OSError, ValueError) as exc:
        print(f"UNKNOWN: {exc}")
        return 1
    new = desired(data, imports(path))
    note = excludes_note(data)
    if new == data and not note:
        print("Claude attribution: off; other apps' AGENTS.md files: excluded")
        return 0
    if note:
        print(note)
    if attribution_differs(new, data):
        print("Claude attribution: ON (commit trailer / PR footer still added). Run: " + APPLY)
    if new.get("claudeMdExcludes") != data.get("claudeMdExcludes"):
        wanted = list(imported(imports(path)))  # an entry of the user may be of any type
        blocked = [p for p in data.get("claudeMdExcludes") or [] if p in wanted]
        print("Claude instructions: " + ("claudeMdExcludes blocks a file your CLAUDE.md imports" if blocked else
                                         "another app's AGENTS.md can still load into a session (claudeMdExcludes)") + ". Run: " + APPLY)
    return 1


def selftest() -> int:
    skip = {"claudeMdExcludes": list(EXCLUDES)}
    cases = [
        ({}, {"attribution": ATTRIBUTION, **skip}),
        ({"model": "sonnet"}, {"model": "sonnet", "attribution": ATTRIBUTION, **skip}),
        ({"attribution": {"commit": "Co-Authored-By: Claude <noreply@anthropic.com>"}},
         {"attribution": ATTRIBUTION, **skip}),
        ({"attribution": {"commit": "Signed-off-by: me", "pr": "", "sessionUrl": False}},
         {"attribution": {"commit": "Signed-off-by: me", "pr": "", "sessionUrl": False}, **skip}),
        ({"attribution": False}, {"attribution": False, **skip}),
        ({"includeCoAuthoredBy": True}, {"includeCoAuthoredBy": False, "attribution": ATTRIBUTION, **skip}),
        ({"attribution": False, "claudeMdExcludes": ["mine"]},
         {"attribution": False, "claudeMdExcludes": ["mine", *EXCLUDES]}),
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
