#!/usr/bin/env python3
"""Personal-data boundary guard for a public repository.

This repository ships as a public artifact. Chat exports, account records,
real names, personal e-mail addresses, machine home paths and local-only
notes must never be committed. This test scans every tracked file and fails
listing what it found, so a leak is caught before a push.

Policy lives in CONTRIBUTING.md ("Personal data boundary"). Run:

    python TESTS/test_privacy_boundary.py
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Classes of private text any maintainer can leak. Test files that define these as
# regex guards are exempt; nothing else is. The last field is lower-case text every
# match contains: a pattern runs only on a file that has one, which took the scan
# from 45 s to a few seconds on a CI runner.
MARKERS = [
    (re.compile(r"[\w.+-]+@(?:gmail|outlook|hotmail|yahoo|icloud)\.[a-z]{2,}", re.I), "personal e-mail address", ("@gmail.", "@outlook.", "@hotmail.", "@yahoo.", "@icloud.")),
    # A drive-letter Steam library is one machine's layout; skills say <Steam library>.
    (re.compile(r"\b[A-Za-z]:[\\/]{1,2}SteamLibrary\b", re.I), "machine Steam library path", ("steamlibrary",)),
]
# Names, places and drive roots of one maintainer are not written here: a public
# list of what to hide publishes it. They are read on the maintainer's own machine.
PRIVATE_WORDS = Path.home() / ".uabs" / "profile" / "PRIVATE-WORDS.txt"
SHARED_ACCOUNTS = {"runneradmin", "runner", "administrator", "admin", "user", "users", "root", "public", "default", "owner", "home"}


def private_markers() -> list[tuple[re.Pattern[str], str, tuple[str, ...]]]:
    """The account name, and each line of PRIVATE-WORDS.txt (either slash matches both)."""
    account = Path.home().name
    words = [account] if len(account) > 3 and account.lower() not in SHARED_ACCOUNTS else []
    if PRIVATE_WORDS.is_file():
        words += [w.strip() for w in PRIVATE_WORDS.read_text(encoding="utf-8-sig").splitlines() if w.strip() and not w.startswith("#")]
    found = []
    for word in words:
        parts = [part for part in re.split(r"[\\/]+", word) if part]
        found.append((re.compile(r"(?<!\w)" + r"[\\/]{1,2}".join(map(re.escape, parts)) + r"(?!\w)", re.I), "private word", (parts[-1].lower(),)))
    return found


ALLOW_FILES = {
    "TESTS/test_privacy_boundary.py",   # this file defines the markers
}

# Paths that mark an export / private stash, whatever their content.
FORBIDDEN_PATH_PARTS = ("LOCAL-ONLY", "Ai History", "zExport", "/memories/")
FORBIDDEN_FILE_NAMES = ("conversations.json", "users.json", "login_history.json", "chat.html")

# The .gitignore must keep blocking the personal-data classes even when this
# test is not run. Substrings, checked case-sensitively against the file.
REQUIRED_IGNORES = ("/LOCAL-ONLY/", "conversations*.json", "users.json", "login_history.json", "memories/", "*.local.md", "*.local.json")


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z"],
        capture_output=True, check=True,
    )
    return out.stdout.decode("utf-8").split("\0")[:-1]


def main() -> int:
    fails: list[str] = []

    gi = (ROOT / ".gitignore").read_text(encoding="utf-8", errors="replace")
    for pat in REQUIRED_IGNORES:
        if pat not in gi:
            fails.append(f".gitignore no longer blocks {pat!r}")

    markers = MARKERS + private_markers()
    for rel in tracked_files():
        posix = rel.replace("\\", "/")
        if posix in ALLOW_FILES:
            continue
        if ("/" + posix).find("/" + "LOCAL-ONLY") >= 0 or posix.startswith("LOCAL-ONLY"):
            fails.append(f"{rel}: tracked file under a local-only path")
            continue
        if any(part in "/" + posix + "/" for part in FORBIDDEN_PATH_PARTS):
            fails.append(f"{rel}: tracked file under a private path")
            continue
        if any(posix.endswith("/" + name) or posix == name for name in FORBIDDEN_FILE_NAMES):
            fails.append(f"{rel}: tracked export/account file name")
            continue
        try:
            text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lower = text.lower()
        for rx, label, needles in markers:
            if not any(needle in lower for needle in needles):
                continue
            m = rx.search(text)
            if m:
                line = text.count("\n", 0, m.start()) + 1
                fails.append(f"{rel}:{line}: {label} ({m.group(0)[:60]!r})")

    if fails:
        print("PRIVACY BOUNDARY: FAIL (%d finding(s))" % len(fails))
        for f in fails[:40]:
            print("  " + f)
        if len(fails) > 40:
            print("  ... and %d more" % (len(fails) - 40))
        return 1
    print("PRIVACY BOUNDARY: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
