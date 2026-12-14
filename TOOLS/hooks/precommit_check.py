#!/usr/bin/env python3
"""Fast pre-commit subset: staged endings, manifest, version agreement, wired pin.

Fail-closed on a positive mismatch (prints the exact fix command);
fail-open on exceptions (a broken checker must never brick a commit).
Delegates to the gates' own entry points where they exist:
TOOLS/check_line_endings.py --staged, TOOLS/verify_manifest.py --staged and
.github/scripts/check_versions.py. The wired-prefix assembly mirrors
TESTS/test_release_contract.py:test_wired_preamble_prefix_is_stable
(the pin itself is read from that test file — single source of truth);
the full contract suite stays release_gate's job, not pre-commit's.
"""
import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
EXEMPT_SELFTEST = {"ponytail_auto.py": "stdin-drive classifier; exercised by its own tests"}


def _run(cmd, cwd=ROOT, timeout=180, env=None):
    return subprocess.run(cmd, cwd=cwd, timeout=timeout, env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)


# --- pure helpers (selftest targets) ---------------------------------------

def endings_ok(data: bytes) -> bool:
    """Uniform-CRLF or uniform-LF content passes; mixed or bare-CR fails."""
    crlf = data.count(b"\r\n")
    bare_lf = data.count(b"\n") - crlf
    bare_cr = data.count(b"\r") - crlf
    return bare_cr == 0 and (crlf == 0 or bare_lf == 0)


def manifest_ok(manifest: dict, read_bytes) -> bool:
    """Every recorded file hashes to the recorded bytes via read_bytes(rel)->bytes|None."""
    files = manifest.get("files") or manifest.get("entries") or {}
    if isinstance(files, list):
        files = {e.get("path"): e for e in files if isinstance(e, dict)}
    for rel, entry in files.items():
        if not rel or not isinstance(entry, dict):
            continue
        want = entry.get("sha256")
        if not want:
            continue
        data = read_bytes(rel)
        if data is None or hashlib.sha256(data).hexdigest() != want:
            return False
    return True


def wired_digest(soul_text: str, aio_text: str) -> str:
    """Mirror of the contract test's assembly (dedupe by normalized paragraph)."""
    def _norm(para: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", para.lower()).strip()
    soul = soul_text.strip()
    aio = aio_text.strip()
    seen = {_norm(p) for p in re.split(r"\n[ \t]*\n", soul) if p.strip()}
    kept = []
    for p in re.split(r"\n[ \t]*\n", aio):
        if p.strip() and _norm(p) not in seen:
            kept.append(p.strip())
            seen.add(_norm(p))
    block = soul + "\r\n\r\n" + "\r\n\r\n".join(kept)
    return hashlib.sha256(block.encode("utf-8")).hexdigest()


def wired_pin() -> str | None:
    path = os.path.join(ROOT, "TESTS", "test_release_contract.py")
    try:
        text = io.open(path, encoding="utf-8-sig").read()
    except OSError:
        return None
    m = re.search(r'assert digest == "([0-9a-f]{64})"', text)
    return m.group(1) if m else None


# --- live checks ------------------------------------------------------------

def check_staged_endings():
    r = _run([sys.executable, os.path.join(ROOT, "TOOLS", "check_line_endings.py"), "--staged"])
    if r.returncode != 0:
        return False, ("staged line endings: " + (r.stdout + r.stderr).strip()[:400]
                       + "\nfix: python TOOLS/hooks/eol_guard.py --post <file>  (restores the committed EOL)")
    return True, "staged line endings ok"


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


def check_wired_pin():
    pin = wired_pin()
    if not pin:
        return True, "wired pin: no pin found in contract test, skipped"
    soul = io.open(os.path.join(ROOT, "2-PREAMBLES", "SOUL.md"), encoding="utf-8-sig").read()
    aio = io.open(os.path.join(ROOT, "0-NATIVE-REASONING", "AIO-INSTRUCTION.md"), encoding="utf-8-sig").read()
    got = wired_digest(soul, aio)
    if got != pin:
        return False, (f"wired preamble hash {got} != pinned {pin}\n"
                       "fix: intentional SOUL/AIO edit? re-pin in TESTS/test_release_contract.py; "
                       "otherwise revert the accidental edit")
    return True, "wired pin ok"


CHECKS = [check_staged_endings, check_manifest, check_versions, check_wired_pin]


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
    expect(endings_ok(b"a\r\nb\r\n"), "endings: uniform CRLF passes")
    expect(endings_ok(b"a\nb\n"), "endings: uniform LF passes")
    expect(not endings_ok(b"a\r\nb\n"), "endings: mixed fails")
    expect(not endings_ok(b"a\rb\r"), "endings: bare CR fails")
    good = {"files": {"x.txt": {"sha256": hashlib.sha256(b"hi").hexdigest()}}}
    expect(manifest_ok(good, lambda rel: b"hi"), "manifest: matching hash passes")
    expect(not manifest_ok(good, lambda rel: b"bye"), "manifest: stale hash detected (stale-manifest sim)")
    expect(not manifest_ok(good, lambda rel: None), "manifest: missing file detected")
    d = wired_digest("Para one.\n", "Para one.\n\nPara two.\n")
    manual = hashlib.sha256("Para one.\r\n\r\nPara two.".encode("utf-8")).hexdigest()
    expect(d == manual, "wired digest: assembly matches manual computation")
    short = _short_temp()
    probe = os.path.join(short, "uabs-precommit-selftest.txt")
    try:
        with io.open(probe, "wb") as fh:
            fh.write(b"ok\r\n")
        with io.open(probe, "rb") as fh:
            expect(endings_ok(fh.read()), f"short/process TEMP round-trip ({short})")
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
