"""A Stop gate may block a turn once, never again while its own block is in flight.

Claude Code and Codex send `stop_hook_active` (snake_case) on the Stop fire that a
previous block caused. The gate once read only `stopHookActive`, so a finished
turn that still had a finding was blocked again and again until the host's
consecutive-block cap (8 on Claude) ended it: wasted turns and tokens on every
inconsistent repository. Real payloads, real gate processes, temp repositories, and
a temp state folder: the gate records each finding it has reported.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "TOOLS" / "hooks"
WRITERS, FINDINGS = 4, 25


def git(cwd, *args):
    subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=cwd, check=True,
                   capture_output=True)


def repo(tmp):
    git(tmp, "init", "-q")
    git(tmp, "config", "user.email", "t@example.invalid")
    git(tmp, "config", "user.name", "t")
    git(tmp, "config", "commit.gpgsign", "false")


def stop(cwd, state, **extra):
    payload = {"hook_event_name": "Stop", "session_id": "t", "cwd": str(cwd), **extra}
    out = subprocess.run([sys.executable, str(HOOKS / "completeness_gate.py"), "--stop"], cwd=cwd,
                         input=json.dumps(payload), capture_output=True, text=True, timeout=60,
                         env=dict(os.environ, LOCALAPPDATA=str(state)))
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def parallel_writers(state):
    """Sessions ending together must not lose each other's findings; returns the number kept."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import completeness_gate as g; "
            "[g.first_report('t', sys.argv[2] + '-' + str(n)) for n in range(int(sys.argv[3]))]")
    env = dict(os.environ, LOCALAPPDATA=str(state))
    running = [subprocess.Popen([sys.executable, "-c", code, str(HOOKS), str(w), str(FINDINGS)], env=env)
               for w in range(WRITERS)]
    assert not any(p.wait(timeout=60) for p in running), "a writer failed"
    return len(list((state / "Ultimate-AI-Starter-Bundle" / "state" / "stop-gate-seen").iterdir()))


def main():
    failures = []
    tmp = Path(tempfile.mkdtemp(prefix="uabs-stop-guard-"))
    try:
        # Completeness gate: a version bump with no changelog entry is a finding.
        rel = tmp / "release"
        rel.mkdir()
        repo(rel)
        (rel / "VERSION.txt").write_text("Thing 1.0.0\n", encoding="utf-8")
        (rel / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n- first\n", encoding="utf-8")
        (rel / "README.md").write_text("# Thing 1.0.0\n", encoding="utf-8")
        git(rel, "add", "-A")
        git(rel, "commit", "-qm", "init")
        (rel / "VERSION.txt").write_text("Thing 1.1.0\n", encoding="utf-8")
        git(rel, "add", "-A")
        git(rel, "commit", "-qm", "bump")

        state = tmp / "state"
        first = stop(rel, state, stop_hook_active=False)
        if '"block"' not in first:
            failures.append("the fixture produced no first block (%r)" % first)
        for key in ("stop_hook_active", "stopHookActive"):
            # A fresh state folder, so silence comes from the flag and not from the record.
            again = stop(rel, tmp / key, **{key: True})
            if again:
                failures.append("blocked again with %s=true: %s" % (key, again))
        kept = parallel_writers(tmp / "parallel")
        if kept != WRITERS * FINDINGS:
            failures.append("%d of %d findings survived parallel writers" % (kept, WRITERS * FINDINGS))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    for line in failures:
        print("FAIL: " + line)
    print("stop hook guard: %s" % ("FAIL" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
