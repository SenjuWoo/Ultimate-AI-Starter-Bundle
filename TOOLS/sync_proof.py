#!/usr/bin/env python3
"""One verdict for "source = installed = remote".

Three places hold this bundle: the source checkout, the installed copy under
%LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle (plus each provider home, which the
installed-state doctor owns), and the GitHub remote. A release is only
finished when all three agree, and that used to be argued from three separate
commands. This reads each fact once and prints one table.

    sync_proof.py              checks that need no network
    sync_proof.py --remote     also fetch, then compare with origin and the tag
    sync_proof.py --json       one JSON document, nothing else

Exit 0 when every check that ran is OK, 1 otherwise. Nothing is written or
repaired here: a mismatch names the command that fixes it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Installed helper -> the source file it is a copy of.
INSTALLED_FROM = {"hooks": ("TOOLS/hooks", "TOOLS"), "tools": ("TOOLS", "_CANONICAL-SKILLS/visual-verification/scripts")}
DOCTOR_MAX_AGE_HOURS = 24


def git(*args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                             errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def installed_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Ultimate-AI-Starter-Bundle"


def check_tree() -> tuple[bool, str]:
    dirty = [line for line in git("status", "--porcelain").splitlines() if line.strip()]
    if dirty:
        return False, f"{len(dirty)} uncommitted path(s); commit or stash, then re-run"
    return True, "working tree clean at " + git("rev-parse", "--short=8", "HEAD")


def check_version(base: Path) -> tuple[bool, str]:
    declared = (ROOT / "VERSION.txt").read_text(encoding="utf-8-sig").strip().lstrip("vV")
    try:
        state = json.loads((base / "install-state.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False, "no install record; run START-HERE.bat"
    installed = str(state.get("version", "")).lstrip("vV")
    if installed != declared or state.get("status") != "complete":
        return False, f"installed {installed or '?'} ({state.get('status')}) vs source {declared}; run START-HERE.bat"
    return True, f"installed {installed} = VERSION.txt, status complete"


def check_copies(base: Path) -> tuple[bool, str]:
    checked, differ, orphan = 0, [], []
    for folder, sources in INSTALLED_FROM.items():
        for item in sorted((base / folder).glob("*")):
            # Only the Python helpers are copies; other files there are written
            # per machine (the shared-interpreter shell snippet).
            if not item.is_file() or item.suffix != ".py":
                continue
            origin = next((ROOT / s / item.name for s in sources if (ROOT / s / item.name).is_file()), None)
            if origin is None:
                orphan.append(f"{folder}/{item.name}")
            elif digest(origin) != digest(item):
                differ.append(f"{folder}/{item.name}")
            checked += 1
    if differ or orphan:
        parts = (["differs: " + ", ".join(differ)] if differ else []) + (["no source: " + ", ".join(orphan)] if orphan else [])
        return False, "; ".join(parts) + "; reinstall from this tree"
    return (True, f"{checked} installed hook/tool file(s) byte-equal to source") if checked else (False, "no installed hooks or tools found")


def check_doctor(base: Path) -> tuple[bool, str]:
    try:
        report = json.loads((base / "installed-state-doctor.json").read_text(encoding="utf-8-sig"))
        age = (time.time() - (base / "installed-state-doctor.json").stat().st_mtime) / 3600
    except (OSError, ValueError):
        return False, "no doctor report; run TOOLS/Test-Installed-State.ps1"
    errors = report.get("errors") or []
    if report.get("result") != "PASS" or errors:
        return False, f"doctor {report.get('result')} with {len(errors)} error(s); run TOOLS/Test-Installed-State.ps1"
    if age > DOCTOR_MAX_AGE_HOURS:
        return False, f"doctor PASS is {age:.0f} h old; run TOOLS/Test-Installed-State.ps1"
    return True, f"doctor PASS {age:.1f} h ago (provider homes, skills, agents, hooks wiring)"


def check_remote() -> tuple[bool, str]:
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if not git("remote"):
        return False, "no remote configured"
    subprocess.run(["git", "-C", str(ROOT), "fetch", "--quiet", "--tags", "origin"], capture_output=True, timeout=120)
    head, remote = git("rev-parse", "HEAD"), git("rev-parse", f"origin/{branch}")
    if not remote or head != remote:
        ahead = git("rev-list", "--count", f"origin/{branch}..HEAD") or "?"
        behind = git("rev-list", "--count", f"HEAD..origin/{branch}") or "?"
        return False, f"{branch} is {ahead} ahead / {behind} behind origin/{branch}"
    tag = "v" + (ROOT / "VERSION.txt").read_text(encoding="utf-8-sig").strip().lstrip("vV")
    at = git("rev-list", "-n1", tag)
    if not at:
        return True, f"{branch} = origin/{branch} at {head[:8]}; {tag} not tagged yet"
    if subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", at, "HEAD"], capture_output=True).returncode:
        return False, f"{tag} ({at[:8]}) is not an ancestor of HEAD"
    return True, f"{branch} = origin/{branch} at {head[:8]}; {tag} at {at[:8]}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--remote", action="store_true", help="fetch and compare with origin and the release tag")
    parser.add_argument("--json", action="store_true", help="print one JSON document and nothing else")
    args = parser.parse_args(argv)
    base = installed_root()
    checks = [("source tree", check_tree()), ("installed version", check_version(base)),
              ("installed copies", check_copies(base)), ("installed state", check_doctor(base))]
    if args.remote:
        checks.append(("remote", check_remote()))
    ok = all(passed for _, (passed, _) in checks)
    if args.json:
        print(json.dumps({"result": "PASS" if ok else "FAIL", "remote_checked": args.remote,
                          "checks": [{"name": n, "ok": p, "detail": d} for n, (p, d) in checks]}, indent=1))
    else:
        for name, (passed, detail) in checks:
            print(f"{'OK  ' if passed else 'FAIL'} {name}: {detail}")
        print("SYNC PROOF: " + ("PASS" if ok else "FAIL") + ("" if args.remote else " (remote not checked; add --remote)"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
