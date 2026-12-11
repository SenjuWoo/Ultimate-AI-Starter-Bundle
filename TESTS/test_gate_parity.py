"""The local release gate, CI and the pack gate must run the same tests.

Releases push to main after `python TOOLS/release_gate.py` passes. Ten contracts
CI ran were missing from that gate, and four passing tests ran nowhere at all,
so a regression they cover could ship unnoticed. CI's "Release contracts" step
now calls the gate's own table (`--ci-contracts`) instead of keeping a second
hand-written list, so parity is structural:

- CI's contract step calls the table and names no test itself;
- every test file in TESTS/ is run by a table row, by the pack gate (a table
  row), or is named in an explicit exclusion list below;
- every Python test the table runs directly is also a CI contract;
- every table row CI's contract step does not run has a stated CI home;
- the table runner checks each step's exit code (behaviour, not text).
"""

import contextlib
import io
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))

import release_gate  # noqa: E402

# Probes that need a real executable on the machine (`--rtk`, `--codex`) and say
# so instead of skipping. They are run by hand against an installed tool.
PROBES = {"test_rtk_candidate.py", "test_codex_native_profiles.py"}
# A read-only diagnostic of the live machine's provider homes, not a fixture test.
DIAGNOSTICS = {"Test-HarnessRealization.ps1"}
# Python contracts the local gate runs that CI deliberately does not (none today).
LOCAL_ONLY = set()
# Table rows CI's contract step does not run, and where CI covers each instead.
# A value is text that must appear in ci.yml; None means CI has nothing to check.
CI_ELSEWHERE = {
    "manifest matches the tree": "verify_manifest.py",          # refresh step + manifest job
    "docs gate": "Test-Pack.ps1 -Shard",                        # Test-Pack section 20 (shard 4)
    "version declarations agree": "check_versions.py",          # version-consistency job
    "working-tree line endings": None,                          # a fresh checkout has no edits
    "staged line endings": None,                                # nor staged changes
    "hook selftests": None,                                     # local gate only; hooks' contracts run in the pack gate
    "pack gate": "Test-Pack.ps1 -Shard",                        # one shard per Python
    "Core artifact from its own tree": "build_release.py",      # Core artifact step
}
TEST_NAME = re.compile(r"^(test_\w+\.py|Test-[\w-]+\.ps1|[\w-]+\.(mjs|cjs))$")


def contract_step(ci_text):
    """The run block of CI's "Release contracts" step."""
    part = ci_text.split("- name: Release contracts", 1)
    if len(part) < 2:
        return ""
    return part[1].split("\n      - name:", 1)[0].split("\n  manifest:", 1)[0]


def table_scripts(table):
    names = set()
    for c in table:
        if isinstance(c.cmd, list):
            names.update(Path(str(arg)).name for arg in c.cmd if str(arg).startswith("TESTS/"))
    return names


def structural_failures():
    failures = []
    table = release_gate.checks(ROOT)
    ci_text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    step = contract_step(ci_text)
    if not re.search(r"(?m)^\s*python TOOLS/release_gate\.py --ci-contracts\s*$", step):
        failures.append("CI's Release contracts step does not call `python TOOLS/release_gate.py --ci-contracts`")
    if "$LASTEXITCODE -ne 0" not in step:
        failures.append("CI's Release contracts step does not check the gate's exit code")
    listed = re.findall(r"python TESTS/(\S+)", step)
    if listed:
        failures.append("CI's Release contracts step keeps its own test list again: %s" % ", ".join(listed))

    # Every test file is reachable: a table row, the pack gate, or an exclusion.
    pack = (ROOT / "TESTS" / "Test-Pack.ps1").read_text(encoding="utf-8-sig")
    named = table_scripts(table)
    tests = sorted(p.name for p in (ROOT / "TESTS").iterdir() if p.is_file() and TEST_NAME.match(p.name))
    orphans = [n for n in tests if n not in named and n not in pack and n not in PROBES | DIAGNOSTICS]
    if orphans:
        failures.append("no gate runs these tests (add a T(...) row to CHECKS in TOOLS/release_gate.py, "
                        "or an exclusion here): %s" % ", ".join(orphans))
    for name in sorted(PROBES | DIAGNOSTICS):
        if not (ROOT / "TESTS" / name).is_file():
            failures.append("listed probe no longer exists: %s" % name)

    # Two-way: a Python contract the gate runs directly is a CI contract too
    # (test_lesson.py once ran locally only and was never checked on the release SHA).
    for c in table:
        script = next((Path(str(a)).name for a in c.cmd if str(a).startswith("TESTS/")), None) \
            if isinstance(c.cmd, list) else None
        if script and script.endswith(".py") and not c.ci and script not in LOCAL_ONLY:
            failures.append("the local release gate runs %s, CI's contract step does not" % script)
        if not c.ci:
            if c.name not in CI_ELSEWHERE:
                failures.append("table row %r is not a CI contract and has no stated CI home" % c.name)
            elif CI_ELSEWHERE[c.name] and CI_ELSEWHERE[c.name] not in ci_text:
                failures.append("table row %r: CI no longer runs %s" % (c.name, CI_ELSEWHERE[c.name]))
    for name in CI_ELSEWHERE:
        if name not in {c.name for c in table}:
            failures.append("CI_ELSEWHERE names a row the table no longer has: %s" % name)
    if "verify_docs.py" not in pack:
        failures.append("the docs gate's CI home (Test-Pack section 20) no longer runs verify_docs.py")
    msix = [c for c in table if isinstance(c.cmd, list) and "TESTS/test_msix_redirect.py" in c.cmd]
    if not (msix and msix[0].ci):
        failures.append("test_msix_redirect.py is no longer a CI contract")
    return failures


def run_gate(table, argv):
    """Run the real gate main() over a synthetic table; (exit, stdout, stderr)."""
    saved = release_gate.checks
    release_gate.checks = lambda root=None: table
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = release_gate.main(argv)
    finally:
        release_gate.checks = saved
    return code, out.getvalue(), err.getvalue()


def behaviour_failures():
    failures = []
    py = sys.executable
    C = release_gate.Check
    # Synthetic gate runs take the release-gate lock like real ones; give them
    # a private lock directory so they never contend with an outer gate.
    import os, tempfile
    _lock_tmp = tempfile.TemporaryDirectory()
    _old_lock_dir = os.environ.get("UABS_LOCK_DIR")
    os.environ["UABS_LOCK_DIR"] = _lock_tmp.name

    def step(name, code=0, text="", sleep=0.0, **kw):
        body = "import sys,time; time.sleep(%r); print(%r); sys.exit(%d)" % (sleep, text or name + " done", code)
        return C(name, [py, "-c", body], **kw)

    # Serial: the first failure stops the run, later steps never start, the
    # gate exits with that step's code and names it.
    table = [step("a"), step("b", 3, "b broke here"), step("c")]
    code, out, err = run_gate(table, ["--jobs", "1", "--json"])
    doc = json.loads(out)
    status = {c["name"]: c["status"] for c in doc["checks"]}
    if code != 3 or doc["result"] != "FAIL":
        failures.append("a failing step's exit code is not the gate's exit code (got %r)" % code)
    if status != {"a": "pass", "b": "fail", "c": "not started"}:
        failures.append("fail-fast broke in a serial run: %s" % status)
    if not doc["failures"] or doc["failures"][0]["cause"] != "b broke here" or not doc["failures"][0]["log"]:
        failures.append("failures list lacks the cause line or log: %s" % doc["failures"])
    if err:
        failures.append("--json wrote to stderr: %r" % err)

    # Parallel: running steps finish, no new step starts after the failure,
    # and the exit code is the first failing row in table order.
    table = [step("slow", 0, sleep=1.5), step("bad", 5, "bad broke"), step("bad2", 7, sleep=0.5)] + \
        [step("later%d" % i) for i in range(4)]
    code, out, err = run_gate(table, ["--jobs", "3", "--json"])
    doc = json.loads(out)
    status = {c["name"]: c["status"] for c in doc["checks"]}
    if code != 5:
        failures.append("parallel run: expected the first failing row's code 5, got %r" % code)
    if status["slow"] != "pass" or any(status["later%d" % i] != "not started" for i in range(4)):
        failures.append("parallel run: a running step was abandoned or a new one started: %s" % status)

    # A PASS keeps the release line the rest of the tooling greps for.
    code, out, err = run_gate([step("a"), step("b")], [])
    if code != 0 or not out.rstrip().endswith("RELEASE GATE: PASS (2 checks)") or err:
        failures.append("PASS run does not end with the release PASS line: %r" % out[-200:])

    # A step that never ends is killed at the per-step limit and fails the gate
    # with the timeout exit code and a TIMEOUT line, instead of a silent wait.
    _old_limit = os.environ.get("UABS_GATE_STEP_TIMEOUT")
    os.environ["UABS_GATE_STEP_TIMEOUT"] = "2"
    try:
        started = time.monotonic()
        code, out, err = run_gate([step("hung", sleep=60), step("after")], ["--jobs", "1", "--json"])
        waited = time.monotonic() - started
    finally:
        if _old_limit is None:
            os.environ.pop("UABS_GATE_STEP_TIMEOUT", None)
        else:
            os.environ["UABS_GATE_STEP_TIMEOUT"] = _old_limit
    doc = json.loads(out)
    status = {c["name"]: c["status"] for c in doc["checks"]}
    if code != release_gate.TIMEOUT_EXIT or status != {"hung": "fail", "after": "not started"} or waited > 40:
        failures.append("a hung step was not ended at its limit (code %r, %s, %.0f s)" % (code, status, waited))
    elif "TIMEOUT" not in json.dumps(doc["failures"]):
        failures.append("a timed-out step's failure does not say TIMEOUT: %s" % doc["failures"])

    # CI mode runs only CI rows and prints the failing step's whole output.
    table = [step("local only"), step("contract", 2, "contract output tail", ci=True)]
    code, out, err = run_gate(table, ["--ci-contracts"])
    if code != 2 or "contract output tail" not in out or "local only" in out:
        failures.append("--ci-contracts must run only CI rows and fail with the step's output: %r" % out[-300:])
    if "RELEASE GATE: PASS" in out:
        failures.append("--ci-contracts printed the release PASS line")
    code, out, err = run_gate([step("contract", ci=True)], ["--ci-contracts"])
    if code != 0 or "CI CONTRACTS: PASS (1 checks)" not in out:
        failures.append("--ci-contracts PASS line missing: %r" % out[-200:])

    # One gate at a time: under a held release-gate lock, main() refuses before
    # running any step (exit 3, JSON mode still machine-readable), and a
    # finished run releases its lock.
    lock = release_gate.machine_lock
    lock.acquire(release_gate.GATE_LOCK_RESOURCE, "other gate", ttl=3600, pid=os.getpid())
    code, out, err = run_gate([step("a")], ["--json"])
    try:
        doc = json.loads(out)
        busy_ok = code == 3 and doc["result"] == "FAIL" and doc["mode"] == "busy" and not doc["checks"]
    except Exception:
        busy_ok = False
    if not busy_ok:
        failures.append("a second gate did not refuse cleanly under a held lock: code=%r out=%r" % (code, out[-200:]))
    lock.release(release_gate.GATE_LOCK_RESOURCE, "other gate")
    run_gate([step("a")], ["--json"])
    if lock.read(release_gate.GATE_LOCK_RESOURCE) is not None:
        failures.append("a finished gate run left its lock held")
    if _old_lock_dir is None:
        os.environ.pop("UABS_LOCK_DIR", None)
    else:
        os.environ["UABS_LOCK_DIR"] = _old_lock_dir
    _lock_tmp.cleanup()
    return failures


def main():
    failures = structural_failures() + behaviour_failures()
    for line in failures:
        print("FAIL: " + line)
    print("gate parity: %s" % ("FAIL" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
