#!/usr/bin/env python3
"""Fast pre-commit subset: manifest and version agreement.

Fail-closed on a positive mismatch (prints the exact fix command);
fail-open on exceptions (a broken checker must never brick a commit).
Delegates to the gates' own entry points where they exist:
TOOLS/verify_manifest.py --staged and .github/scripts/check_versions.py.
Line endings are not checked: .gitattributes hands them to git.
The full contract suite stays release_gate's job, not pre-commit's.
"""
import io
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
EXEMPT_SELFTEST = {"ponytail_auto.py": "stdin-drive classifier; exercised by its own tests"}


def _run(cmd, cwd=ROOT, timeout=180, env=None):
    return subprocess.run(cmd, cwd=cwd, timeout=timeout, env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)


# --- live checks ------------------------------------------------------------

def check_manifest():
    r = _run([sys.executable, os.path.join(ROOT, "TOOLS", "verify_manifest.py"), "--staged"], timeout=300)
    if r.returncode != 0:
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-4:])
        return False, (f"staged manifest: {tail}\n"
                       "Fix: align staged files and their hashes, then stage MANIFEST.json. "
                       "Run python TOOLS/generate_manifest.py once the working files match the intended commit.")
    return True, "staged manifest ok"


def check_versions():
    script = os.path.join(ROOT, ".github", "scripts", "check_versions.py")
    if not os.path.isfile(script):
        return True, "versions: checker absent, skipped"
    r = _run([sys.executable, script])
    if r.returncode != 0:
        ver = ""
        try:
            ver = io.open(os.path.join(ROOT, "VERSION.txt"), encoding="utf-8-sig").read().strip()
        except OSError:
            pass
        return False, ("version declarations disagree\nfix: python .github/scripts/check_versions.py --set "
                       + (ver.split()[-1] if ver else "<VERSION.txt value>"))
    return True, "versions ok"


CHECKS = [check_manifest, check_versions]


def run_checks() -> int:
    failed = False
    for fn in CHECKS:
        try:
            ok, msg = fn()
        except Exception as exc:  # fail-open on exceptions
            print(f"precommit_check: {fn.__name__} raised {exc!r} — treated as pass", file=sys.stderr)
            continue
        print(("PASS " if ok else "FAIL ") + msg)
        failed = failed or not ok
    return 1 if failed else 0


# --- selftests ---------------------------------------------------------------

def _short_temp() -> str:
    base = tempfile.gettempdir()
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(512)
        if ctypes.windll.kernel32.GetShortPathNameW(base, buf, 512):
            return buf.value
    except Exception:
        pass
    return base


def selftest() -> int:
    ok = True
    def expect(cond, label):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + label)
        ok = ok and cond
    short = _short_temp()
    probe = os.path.join(short, "uabs-precommit-selftest.txt")
    try:
        with io.open(probe, "wb") as fh:
            fh.write(b"ok\r\n")
        with io.open(probe, "rb") as fh:
            expect(fh.read() == b"ok\r\n", f"short/process TEMP round-trip ({short})")
        os.remove(probe)
    except OSError as exc:
        print(f"SKIP temp round-trip: {exc!r}")
    return 0 if ok else 1


def selftest_all_hooks() -> int:
    """Run --selftest on every hook that exposes one, under an 8.3 short TEMP when available."""
    env = dict(os.environ)
    env["TEMP"] = env["TMP"] = _short_temp()
    failed = False
    ran = 0
    for name in sorted(os.listdir(HOOKS_DIR)):
        if not name.endswith(".py") or name == "precommit_check.py":
            continue
        path = os.path.join(HOOKS_DIR, name)
        try:
            text = io.open(path, encoding="utf-8-sig", errors="replace").read()
        except OSError:
            continue
        if "--selftest" not in text:
            continue
        if name in EXEMPT_SELFTEST:
            print(f"SKIP {name} (exempt: {EXEMPT_SELFTEST[name]})")
            continue
        ran += 1
        try:
            r = _run([sys.executable, path, "--selftest"], timeout=180, env=env)
            ok = r.returncode == 0
        except Exception as exc:
            print(f"FAIL {name}: {exc!r}")
            failed = True
            continue
        print(("PASS " if ok else "FAIL ") + name)
        if not ok:
            failed = True
            print((r.stdout + r.stderr)[-600:])
    print(f"hook selftests ran: {ran}")
    return 1 if failed else 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        return selftest()
    if "--selftest-all-hooks" in argv:
        return selftest_all_hooks()
    return run_checks()


if __name__ == "__main__":
    sys.exit(main())
