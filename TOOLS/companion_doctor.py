"""Run each found companion owner's declared doctor, on request; a non-zero exit is a defect.

companion_registry.py detects owners and never runs anything. This separate tool
runs the doctor argv the registry offers (`doctor_command`), from the owner root,
so a declared entrypoint that no longer works (`python -m <pkg>` in a src-layout
forge without its venv) is found by the bundle instead of by the next agent.

    python TOOLS/companion_doctor.py                 every owner found on this machine
    python TOOLS/companion_doctor.py asset-forge     only these ids
    python TOOLS/companion_doctor.py --json

Exit 0 when every doctor that ran passed, 1 when one failed or timed out.
Owners not on this machine, or with no runnable doctor, are listed as skipped.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import companion_registry  # noqa: E402


def check(data, search_roots, ids=None, runner=None, timeout=180):
    """{id: row} with result pass | defect | skipped | unknown-id."""
    runner = runner or subprocess.run
    rows = {}
    for cid in (list(ids) if ids else sorted(data["companions"])):
        entry = data["companions"].get(cid)
        if entry is None:
            rows[cid] = {"result": "unknown-id"}
            continue
        root = companion_registry.find(entry, search_roots)
        plan = companion_registry.doctor_command(entry, root)
        if not root or not plan:
            rows[cid] = {"result": "skipped",
                         "why": "not found on this machine" if not root else "no runnable doctor declared"}
            continue
        # Agent-started: an owner launcher may skip its human-only pause.
        env = dict(os.environ, UABS_AGENT=os.environ.get("UABS_AGENT") or "1")
        env.update(plan.get("env") or {})
        started = time.monotonic()
        try:
            done = runner(plan["argv"], cwd=plan["cwd"], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=timeout)
            code, tail = done.returncode, (done.stderr or done.stdout or b"")
        except subprocess.TimeoutExpired:
            code, tail = None, "timed out after %d s" % timeout
        except OSError as exc:
            code, tail = None, str(exc)
        if isinstance(tail, bytes):
            tail = tail.decode("utf-8", "replace")
        row = {"result": "pass" if code == 0 else "defect", "exit": code,
               "seconds": round(time.monotonic() - started, 1), "argv": plan["argv"], "cwd": plan["cwd"]}
        if code != 0:
            row["tail"] = " ".join(str(tail).split())[-300:]
        rows[cid] = row
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run found companion owners' doctors (on request only)")
    ap.add_argument("ids", nargs="*", help="companion ids (default: every one in the registry)")
    ap.add_argument("--roots", action="append", default=[], help="extra directory to search")
    ap.add_argument("--timeout", type=int, default=180, help="seconds per doctor (default 180)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        data = companion_registry.load(search_roots=companion_registry.roots(args.roots)) if args.roots \
            else companion_registry.load()
    except (OSError, companion_registry.RegistryError) as exc:
        print("registry invalid: %s" % exc)
        return 2
    rows = check(data, companion_registry.roots(args.roots), args.ids, timeout=args.timeout)
    if args.json:
        print(json.dumps(rows, indent=1))
    else:
        for cid, row in rows.items():
            detail = row.get("why") or row.get("tail") or "%s s" % row.get("seconds", "-")
            print("%-20s %-10s %s" % (cid, row["result"], detail))
    return 1 if any(row["result"] == "defect" for row in rows.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
