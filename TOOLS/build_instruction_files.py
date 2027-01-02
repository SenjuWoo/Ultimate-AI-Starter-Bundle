#!/usr/bin/env python3
"""Write INSTRUCTION-FILES/: the complete instruction file the installer wires per app.

One file per app, the bundle text the installer writes into that app's
instruction file on a machine that had none (no personal profile, no machine
map, no marker lines): the agent-team routing section where the app has one,
then SOUL + the AIO contract assembled exactly as Install-UabsPreambleBlock
(TOOLS/UABS-Common.ps1) assembles it. A README.md table says where each file
goes. TESTS/test_instruction_files.py runs the installer's own writers in a
temp home and compares.

Line endings: the installer writes CRLF, whatever endings the sources have on
disk, and render() returns those installed bytes. The files here are stored
with LF like every text file in the repository (.gitattributes), and --check
ignores the difference.

    python TOOLS/build_instruction_files.py           write the folder
    python TOOLS/build_instruction_files.py --check   exit 1 and name each stale file
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = "INSTRUCTION-FILES"
NL = "\r\n"  # Install-UabsPreambleBlock writes CRLF; a new file follows it
PARA = re.compile(r"\r?\n[ \t]*\r?\n")


def _source(path: Path) -> str:
    """A source file as [IO.File]::ReadAllText returns it: BOM dropped, line endings kept."""
    return path.read_bytes().decode("utf-8-sig")


def _wired(text: str) -> str:
    """Text with the installer's line endings (CRLF), whatever the file on disk had."""
    return re.sub(r"\r?\n", NL, text)


def _stored(data: bytes) -> bytes:
    """The bytes as the repository stores them: LF."""
    return data.replace(b"\r\n", b"\n")


def _key(paragraph: str) -> str:
    # Same words = same rule: case, punctuation and line breaks do not count.
    return re.sub(r"[^a-z0-9]+", " ", paragraph.lower()).strip()


def preamble_parts(root: Path = ROOT) -> tuple[str, list[str]]:
    """(SOUL text, AIO paragraphs SOUL does not already carry), source bytes kept."""
    soul = _wired(_source(root / "2-PREAMBLES" / "SOUL.md").strip())
    aio = _wired(_source(root / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md").strip())
    seen = {_key(p) for p in PARA.split(soul) if _key(p)}
    kept = []
    for paragraph in PARA.split(aio):
        trimmed = paragraph.strip()
        if not trimmed:
            continue
        if _key(trimmed) not in seen:
            kept.append(trimmed)
            seen.add(_key(trimmed))
    return soul, kept


def preamble_body(root: Path = ROOT, max_bytes: int = 0) -> str:
    """The wired SOUL + AIO block without its marker lines.

    With a byte cap (Antigravity: 24,000) the installer keeps SOUL plus as many
    whole AIO paragraphs as fit, measured on the marked block it builds; the
    rest goes to an on-demand skill, not into the rules file.
    """
    soul, kept = preamble_parts(root)
    aio_block = (NL + NL).join(kept) if kept else _wired(_source(root / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md").strip())
    body = soul + NL + NL + aio_block
    marked = "<!-- UABS-PREAMBLE -->" + NL + body + NL + "<!-- /UABS-PREAMBLE -->" + NL
    if not max_bytes or len(marked.encode("utf-8")) <= max_bytes:
        return body
    paragraphs = [NL.join(re.split(r"\r?\n", p.strip())) for p in PARA.split(aio_block)]
    paragraphs = [p for p in paragraphs if p]
    body = soul
    for paragraph in paragraphs:
        trial = body + NL + NL + paragraph
        candidate = "<!-- UABS-PREAMBLE -->" + NL + trial + NL + "<!-- /UABS-PREAMBLE -->" + NL
        if len(candidate.encode("utf-8")) > max_bytes:
            break
        body = trial
    return body


def team_body(root: Path, rel: str) -> str:
    """An agent-team routing section as Update-Uabs*AgentTeam writes it into a new file."""
    return re.sub(r"\r?\n", NL, _source(root / rel).strip())


def apps(root: Path = ROOT) -> list[dict]:
    """Per app: output name, team source, default path, home override, cap."""
    providers = json.loads(_source(root / "BUNDLED-TOOLS" / "CATALOG.json"))["providers"]
    rows = []
    for app, out, team in (
        ("Claude", "CLAUDE.md", "BUNDLED-TOOLS/claude-team/AGENT-TEAM.md"),
        ("Codex", "Codex-AGENTS.md", "BUNDLED-TOOLS/codex-team/AGENT-TEAM.md"),
        ("Grok", "Grok-AGENTS.md", None),
        ("GrokBot", "GrokBot-AGENTS.md", None),
        ("Kimi", "Kimi-AGENTS.md", None),
        ("Antigravity", "Antigravity-AGENTS.md", None),
        ("Hermes", "Hermes-SOUL.md", None),
    ):
        meta = providers[app]
        leaf = "SOUL.md" if app == "Hermes" else (meta.get("instructions") or "AGENTS.md")
        rows.append({"app": app, "out": out, "team": team, "leaf": leaf,
                     "home": meta["home_default"], "env": meta.get("home_env"),
                     "cap": int(meta.get("instructions_max_bytes") or 0)})
    return rows


def render(root: Path = ROOT) -> dict[str, bytes]:
    files = {}
    for row in apps(root):
        body = preamble_body(root, row["cap"])
        if row["team"]:
            body = team_body(root, row["team"]) + NL + NL + body
        files[row["out"]] = (body + NL).encode("utf-8")
    lines = [
        "# Instruction files",
        "",
        "The complete text the installer wires into each app's instruction file, one",
        "file per app: the agent-team routing section where the app has one, then the",
        "SOUL + AIO contract. Your personal profile and machine map are not in them;",
        "the installer adds those from `%USERPROFILE%\\.uabs\\profile` when it runs.",
        "Generated by `python TOOLS/build_instruction_files.py`; do not edit by hand.",
        "",
        "What goes where: `0-NATIVE-REASONING/AIO-INSTRUCTION.md` is the source contract",
        "(and the standalone paste for hosts without the bundle); `2-PREAMBLES/SOUL.md`",
        "is the always-on core wired ahead of it; the files here are the assembled",
        "per-app result (agent-team block + SOUL + the AIO paragraphs SOUL does not",
        "already carry). Deep procedures live in the installed skills, loaded on demand,",
        "so these files stay short: Claude Code's memory docs ask for under 200 lines per",
        "`CLAUDE.md`, and Codex warns when global plus project text passes 32 KiB.",
        "",
        "Install by hand: replace the whole file at the path below with the file from",
        "this folder, or run START-HERE.bat to have it written and kept current.",
        "",
        "| App | File here | Where it goes |",
        "|---|---|---|",
    ]
    for row in apps(root):
        where = "`%s\\%s`" % (row["home"], row["leaf"])
        if row["env"]:
            where += " (`%%%s%%\\%s` when %s is set)" % (row["env"], row["leaf"], row["env"])
        if row["app"] == "Hermes":
            where += "; also `profiles\\<name>\\SOUL.md` of each profile that uses the bundle soul"
        lines.append("| %s | `%s` | %s |" % (row["app"], row["out"], where))
    lines += [
        "",
        "Antigravity cuts a rules file at 24,000 bytes. If the contract outgrows that,",
        "its file here holds the whole paragraphs that fit and the installer puts the",
        "rest in the on-demand skill `uabs-contract-tail`.",
        "",
        "The installer keeps no marker lines in these files: it records where its",
        "sections are in `%LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle\\instruction-blocks.json`.",
        "Text pasted by hand is not recorded: the installer takes a pasted section",
        "over only while it is exactly the current text. Remove an older or edited",
        "paste before running the installer, or the file ends up with both.",
        "",
    ]
    files["README.md"] = NL.join(lines).encode("utf-8")
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--check", action="store_true", help="exit 1 when a committed file differs from a fresh build")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    out = root / OUT
    files = render(root)
    if args.check:
        stale = [name for name, data in sorted(files.items())
                 if not (out / name).is_file() or _stored((out / name).read_bytes()) != _stored(data)]
        extra = sorted(p.name for p in out.iterdir() if p.is_file() and p.name not in files) if out.is_dir() else []
        for name in stale:
            print("STALE %s/%s (run: python TOOLS/build_instruction_files.py)" % (OUT, name))
        for name in extra:
            print("EXTRA %s/%s is not generated; remove it" % (OUT, name))
        print("INSTRUCTION FILES: %s (%d files)" % ("FAIL" if stale or extra else "PASS", len(files)))
        return 1 if stale or extra else 0
    out.mkdir(exist_ok=True)
    for name, data in sorted(files.items()):
        target = out / name
        if not target.is_file() or target.read_bytes() != _stored(data):
            target.write_bytes(_stored(data))
            print("wrote %s/%s" % (OUT, name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
