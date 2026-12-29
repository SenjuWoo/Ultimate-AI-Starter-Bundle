#!/usr/bin/env python3
"""Honest quality record for a project: QUALITY.md next to STATE.md.

"Done" says the plan's tasks are finished. It does not say the result is good.
A model that built a project, or that leans on the owner's similar projects,
tends to grade its own work high. QUALITY.md is a scored assessment tied to one
version and one commit, with evidence for every score, the weakest points named
and the bar it was measured against. This tool writes the template and checks
the record; it never invents scores.

    python quality_record.py init  --root <project> [--force] [--commit <sha>]
    python quality_record.py stamp --root <project> [--commit <sha>]
    python quality_record.py check --root <project> [--json]
    python quality_record.py status --root <project>

check exit codes: 0 current and valid, 1 invalid, 2 missing, 3 stale
(the version changed or source files changed since the assessed commit).

stamp re-points an existing record at HEAD (or --commit) and the declared
version without touching scores, so a late commit needs no hand edit. The
Commit field may carry a note after the sha ("<sha> (tag v1.2.0)"); only the
leading sha is read. An evidence cell starts with run:, cmd:, seen:, compare:,
file: or user:, optionally with a note in brackets first ("seen (0.5.0): ...").
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

NAME = "QUALITY.md"
# Ranked worst to best. A verdict may not claim more than its lowest score allows.
VERDICTS = ("broken", "prototype", "usable-with-gaps", "solid", "excellent")
# Lowest score -> best verdict it permits.
CEILING = {1: "broken", 2: "prototype", 3: "usable-with-gaps", 4: "solid", 5: "excellent"}
# Evidence must say how the score was established.
#   run:     ran it (game, app, CLI, build) and watched the result
#   cmd:     a command and its result (tests, validator, gate)
#   seen:    looked at the real output (render, screenshot, in-game, page)
#   compare: measured side by side against the bar
#   file:    read the source or a document
#   user:    the owner's own test result or verdict
EVIDENCE = re.compile(r"(?i)^\s*(run|cmd|seen|compare|file|user)(\s*\([^)]*\))?:\s*\S")
OBSERVED = re.compile(r"(?i)^\s*(run|cmd|seen|compare|user)(\s*\([^)]*\))?:")
FIELD = re.compile(r"(?m)^(Version|Commit|Date|Assessor|Verdict|Bar):[ \t]*([^\r\n]*)$")
ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*$")
DEFAULT_DIMENSIONS = (
    "Works as asked (every requested feature, end to end)",
    "Output quality (look, feel, sound, craft against the bar)",
    "Robustness (errors, edge cases, bad input, other mods/apps)",
    "Code and data health (structure, no dead or copied leftovers)",
    "Install, docs and packaging (a stranger can use it)",
    "Evidence (what was really run or seen, not assumed)",
)
# Files whose change does not alter what was assessed.
RECORD_FILES = {"quality.md", "plan.md", "state.md", "changelog.md", "workspace_ownership.md",
                "manifest.json", "readme.md", "workspace.md",
                # generated release reports: rewritten by every evidence commit
                "validation.json", "sbom.spdx.json", "build-receipt.json", "checksums-sha256.txt"}
VERSION_SOURCES = (
    ("VERSION.txt", r"(?m)^[A-Za-z]?[A-Za-z .-]*?v?([0-9]+\.[0-9]+\.[0-9]+)\s*$"),
    ("VERSION", r"(?m)^\s*v?([0-9]+\.[0-9]+\.[0-9]+)\s*$"),
    ("CURRENT.txt", r"(?m)^\s*v?([0-9]+\.[0-9]+\.[0-9]+)\s*$"),
    ("package.json", r'"version"\s*:\s*"([0-9]+\.[0-9]+\.[0-9]+)"'),
    ("pyproject.toml", r'(?m)^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"'),
    ("Cargo.toml", r'(?m)^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"'),
    # Globs, tried after the fixed names: a Python package and a PowerShell pack.
    ("src/*/__init__.py", r'(?m)^__version__\s*=\s*["\']([0-9]+\.[0-9]+\.[0-9]+)["\']'),
    ("*/__init__.py", r'(?m)^__version__\s*=\s*["\']([0-9]+\.[0-9]+\.[0-9]+)["\']'),
    ("lib/*.psm1", r'(?mi)^\s*\$(?:script:)?PackVersion\s*=\s*["\']([0-9]+\.[0-9]+\.[0-9]+)["\']'),
)
LEADING_SHA = re.compile(r"\s*([0-9a-fA-F]{7,40})\b")


def leading_sha(value: str) -> str:
    """The sha a Commit field starts with; notes after it ("(tag v1.2.0)") are ignored."""
    m = LEADING_SHA.match(value or "")
    return m.group(1) if m else ""


def git(root: Path, *args: str) -> tuple[int, str]:
    try:
        out = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, text=True, timeout=15)
        return out.returncode, out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def declared_version(root: Path) -> str:
    for name, pattern in VERSION_SOURCES:
        paths = sorted(root.glob(name)) if "*" in name else [root / name]
        for path in paths:
            if not path.is_file():
                continue
            try:
                m = re.search(pattern, path.read_text(encoding="utf-8-sig", errors="replace"))
            except OSError:
                continue
            if m:
                return m.group(1)
    return ""


def source_changes_since(root: Path, commit: str) -> list[str] | None:
    """Files other than records changed since `commit` (committed or not); None if unknown."""
    commit = leading_sha(commit)
    if not commit:
        return None
    # The files decide, not the history: a squash merge leaves the assessed commit off the branch.
    # Patches a project applies inside a vendored submodule are not a source change; a
    # submodule moved to another commit is.
    code, out = git(root, "diff", "--name-only", "--ignore-submodules=dirty", commit)
    if code != 0:
        return None
    code2, untracked = git(root, "ls-files", "--others", "--exclude-standard")
    names = [n for n in (out.splitlines() + (untracked.splitlines() if code2 == 0 else [])) if n.strip()]
    return sorted({n for n in names if Path(n).name.lower() not in RECORD_FILES})


def parse(text: str) -> dict:
    fields = {k: v.strip() for k, v in FIELD.findall(text)}
    rows, scores = [], False
    for line in text.splitlines():
        m = ROW.match(line.strip())
        if not m:
            scores = False
            continue
        dim, score, evidence = m.groups()
        if dim.lower() == "dimension":
            scores = True  # only the table under this header holds scores; others are evidence
            continue
        if not scores or set(dim) <= set("-: "):
            continue
        rows.append({"dimension": dim, "score": score, "evidence": evidence})
    sections = {}
    current = None
    for line in text.splitlines():
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            current = h.group(1).strip().lower()
            sections[current] = []
        elif current and re.match(r"^\s*[-*]\s+\S", line):
            item = re.sub(r"^\s*[-*]\s+", "", line).strip()
            if not item.startswith("<"):
                sections[current].append(item)
    return {"fields": fields, "rows": rows, "sections": sections}


def validate(record: dict) -> list[str]:
    """Problems that make the record untrustworthy. Empty list: valid."""
    f, rows, sections = record["fields"], record["rows"], record["sections"]
    problems = []
    for key in ("Version", "Commit", "Date", "Assessor", "Verdict", "Bar"):
        if not f.get(key) or f[key].startswith("<"):
            problems.append("%s is not filled in" % key)
    verdict = f.get("Verdict", "").lower()
    if verdict and not verdict.startswith("<") and verdict not in VERDICTS:
        problems.append("Verdict must be one of: %s" % ", ".join(VERDICTS))
    if len(rows) < 4:
        problems.append("score at least 4 dimensions (found %d)" % len(rows))
    scores = []
    for r in rows:
        if not re.fullmatch(r"[1-5]", r["score"]):
            problems.append("'%s' needs a whole score 1-5 (has '%s')" % (r["dimension"], r["score"]))
            continue
        s = int(r["score"])
        scores.append(s)
        if not EVIDENCE.match(r["evidence"]):
            problems.append("'%s' has no evidence (start it with run:, cmd:, seen:, compare:, file: or user:)" % r["dimension"])
        elif s >= 4 and not OBSERVED.match(r["evidence"]):
            # Reading the source is not proof that it works or looks right.
            problems.append("'%s' scores %d on file: evidence alone; a 4 or 5 needs run:, cmd:, seen:, compare: or user:" % (r["dimension"], s))
    if scores and verdict in VERDICTS:
        ceiling = CEILING[min(scores)]
        if VERDICTS.index(verdict) > VERDICTS.index(ceiling):
            problems.append("Verdict '%s' claims more than the lowest score (%d) allows: at most '%s'" % (verdict, min(scores), ceiling))
        if verdict == "excellent" and sum(1 for s in scores if s == 5) * 2 < len(scores):
            problems.append("'excellent' needs at least half the dimensions at 5")
    if not sections.get("weakest points"):
        problems.append("name at least one weakest point: nothing ships without one")
    if "not checked" not in sections:
        problems.append("add a '## Not checked' section (write '- nothing' only if that is true)")
    return problems


def check(root: Path) -> dict:
    path = root / NAME
    result = {"path": str(path), "state": "missing", "problems": [], "verdict": "", "version": "", "commit": ""}
    if not path.is_file():
        return result
    record = parse(path.read_text(encoding="utf-8-sig", errors="replace"))
    f = record["fields"]
    result.update(verdict=f.get("Verdict", ""), version=f.get("Version", ""), commit=f.get("Commit", ""))
    problems = validate(record)
    stale = []
    declared = declared_version(root)
    if declared and f.get("Version") and f["Version"].lstrip("v") != declared:
        stale.append("assessed %s, the project now declares %s" % (f["Version"], declared))
    changed = source_changes_since(root, f.get("Commit", ""))
    if changed:
        shown = ", ".join(changed[:5]) + (" (+%d more)" % (len(changed) - 5) if len(changed) > 5 else "")
        stale.append("%d source file(s) changed since %s: %s" % (len(changed), leading_sha(f.get("Commit", ""))[:12], shown))
    elif changed is None and f.get("Commit") and not f["Commit"].startswith("<"):
        code, _ = git(root, "rev-parse", "--git-dir")
        if code == 0:
            stale.append("commit %s is not in this repository" % f["Commit"][:12])
    result["problems"] = problems
    result["stale"] = stale
    result["state"] = "invalid" if problems else ("stale" if stale else "current")
    return result


def resolve_commit(root: Path, commit: str = "") -> str:
    _, sha = git(root, "rev-parse", "--short=12", (commit or "HEAD") + "^{commit}")
    return sha


def template(root: Path, commit: str = "") -> str:
    sha = resolve_commit(root, commit)
    rows = "\n".join("| %s | <1-5> | <run:/cmd:/seen:/compare:/file:/user: what showed it> |" % d for d in DEFAULT_DIMENSIONS)
    return """# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: {version}
Commit: {sha}
Date: {date}
Assessor: <model and how: e.g. claude-opus-5-6, fresh read of the output, not the builder's memory>
Verdict: <broken | prototype | usable-with-gaps | solid | excellent>
Bar: <the best real work in this category it was measured against, not the owner's other projects>

| Dimension | Score | Evidence |
|---|---|---|
{rows}

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- <the worst thing a user would notice first>

## Not checked
- <what nobody ran or looked at, and why>

## Next to raise the score
- <the one change that would move the lowest score up>
""".format(version=declared_version(root) or "<version>", sha=sha or "<commit>",
           date=_dt.date.today().isoformat(), rows=rows)


def cmd_stamp(root: Path, commit: str) -> int:
    """Point an existing record at a commit and the declared version; scores stay."""
    path = root / NAME
    if not path.is_file():
        print("no %s in %s (run init first)" % (NAME, root))
        return 2
    sha = resolve_commit(root, commit)
    if not sha:
        print("cannot resolve commit %s in %s" % (commit or "HEAD", root))
        return 1
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    text, n = re.subn(r"(?m)^Commit:[ \t]*[^\r\n]*$", "Commit: " + sha, text, count=1)
    if not n:
        print("%s has no Commit: line" % path)
        return 1
    version = declared_version(root)
    if version:
        text = re.sub(r"(?m)^Version:[ \t]*[^\r\n]*$", "Version: " + version, text, count=1)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    print("stamped %s: commit %s%s" % (path, sha, ", version " + version if version else ""))
    return 0


def cmd_init(root: Path, force: bool, commit: str = "") -> int:
    path = root / NAME
    if path.exists() and not force:
        print("%s exists; edit it, or pass --force to start over" % path)
        return 1
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(template(root, commit), encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    print("wrote %s: fill in every <...> from evidence, then run check" % path)
    return 0


def cmd_check(root: Path, as_json: bool) -> int:
    r = check(root)
    if as_json:
        print(json.dumps(r, indent=2))
    else:
        if r["state"] == "missing":
            print("quality: no %s in %s (run: quality_record.py init --root <project>)" % (NAME, root))
        else:
            print("quality: %s - verdict %s, version %s" % (r["state"], r["verdict"] or "?", r["version"] or "?"))
            for p in r["problems"]:
                print("problem: %s" % p)
            for s in r.get("stale", []):
                print("stale: %s" % s)
    return {"current": 0, "invalid": 1, "missing": 2, "stale": 3}[r["state"]]


def status_line(root: Path) -> str:
    r = check(root)
    if r["state"] == "missing":
        return "quality: not assessed (no %s)" % NAME
    extra = "" if r["state"] == "current" else " - %s" % (r["problems"] or r.get("stale") or [""])[0]
    return "quality: %s %s, version %s%s" % (r["state"], r["verdict"] or "?", r["version"] or "?", extra)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="write and check a project's honest quality record")
    ap.add_argument("command", choices=["init", "check", "status", "stamp"])
    ap.add_argument("--root", default=".", help="project root (default: current directory)")
    ap.add_argument("--force", action="store_true", help="init: overwrite an existing record")
    ap.add_argument("--commit", default="", help="init/stamp: record this commit instead of HEAD")
    ap.add_argument("--json", action="store_true", help="check: machine-readable result")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    if a.command == "init":
        return cmd_init(root, a.force, a.commit)
    if a.command == "stamp":
        return cmd_stamp(root, a.commit)
    if a.command == "status":
        print(status_line(root))
        return 0
    return cmd_check(root, a.json)


if __name__ == "__main__":
    sys.exit(main())
