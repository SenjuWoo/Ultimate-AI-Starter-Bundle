#!/usr/bin/env python3
"""Evidence-only commit detector for CI (Aftermath T19).

An evidence commit is provenance bookkeeping only: every changed file is one of
STATE.md / QUALITY.md / PLAN.md / MANIFEST.json (the files the release evidence
step edits), whatever its title says. On such a push the expensive CI jobs (pack
gate, companions) carry no signal, so ci.yml skips them; the cheap always-on jobs
still run, and a tagged commit gets the full run.

Fail-closed by design (unlike the local hooks): any git error, missing
repo, or ambiguity answers False (full CI). Cheap to run, no network.

Modes:
  (default)    print ``evidence_only=true|false`` for $GITHUB_OUTPUT
  --selftest   exercise classify() on synthetic cases; exit 0/1
"""
from __future__ import annotations

import subprocess
import sys

ALLOWED = {"STATE.md", "QUALITY.md", "PLAN.md", "MANIFEST.json"}


def classify(files: list[str]) -> bool:
    files = [f.strip() for f in files if f.strip()]
    return bool(files) and all(f in ALLOWED for f in files)


def head_evidence_only(root: str = ".") -> bool:
    try:
        files = subprocess.run(
            ["git", "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"],
            cwd=root, capture_output=True, text=True, timeout=30).stdout.splitlines()
        return classify(files)
    except Exception:
        return False


def _selftest() -> int:
    cases = [
        (["STATE.md", "QUALITY.md", "MANIFEST.json"], True),
        (["STATE.md"], True),
        (["PLAN.md", "STATE.md", "QUALITY.md", "MANIFEST.json"], True),
        (["VERSION.txt", "STATE.md"], False),
        (["TOOLS/x.py"], False),
        ([], False),
        (["docs/STATE.md"], False),
        (["docs/PLAN.md"], False),
    ]
    failed = 0
    for files, want in cases:
        got = classify(files)
        ok = got == want
        failed += 0 if ok else 1
        print("%s classify(%r) = %s (want %s)" % ("PASS" if ok else "FAIL", files, got, want))
    print("evidence_guard selftest: %d/%d passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return _selftest()
    print("evidence_only=%s" % ("true" if head_evidence_only() else "false"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
