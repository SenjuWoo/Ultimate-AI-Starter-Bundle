"""One agent at a time on a shared machine resource: the GPU, the screen, a game client.

Two sessions stress-testing one GPU crashed this PC; a game client or window capture
launched while another agent's client runs steals the mouse and wrecks both runs.
Before a GPU stress/benchmark/overclock run, a full game client launch, or a live
window capture, take the lock; release it when the run ends.

    python TOOLS/machine_lock.py run gpu -- python render.py             # wait, run, release
    python TOOLS/machine_lock.py run cpu --slots 3 -- python -m pytest   # at most three at once
    python TOOLS/machine_lock.py acquire gpu --holder "minecraft-forge verify (my-mod)" [--ttl 3600] [--wait 600]
    python TOOLS/machine_lock.py release gpu --holder "minecraft-forge verify (my-mod)"
    python TOOLS/machine_lock.py status [--json]

Resources are free-form names; the usual ones are `gpu` (stress, benchmark, tuning,
AI generation that fills VRAM) and `screen` (a visible game client, window capture,
anything that takes focus or the mouse). A lock whose process is gone or whose TTL
has passed is stale and is taken over. Exit codes: 0 ok, 2 bad input, 3 held by someone else.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


def lock_dir() -> Path:
    base = os.environ.get("UABS_LOCK_DIR") or os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/state"), "Ultimate-AI-Starter-Bundle", "locks")
    path = Path(base)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _name(resource: str) -> str:
    clean = re.sub(r"[^a-z0-9_-]+", "-", resource.strip().lower()).strip("-")
    if not clean:
        raise ValueError("resource name is empty")
    return clean


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _load(path: Path) -> dict | None:
    """The lock record, or None when the file is missing, corrupt or the wrong shape."""
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) else None


def read(resource: str) -> dict | None:
    return _load(lock_dir() / (_name(resource) + ".json"))


def stale(info: dict, now: float | None = None) -> str:
    """Why a lock no longer counts, or '' when it is live."""
    now = now or time.time()
    try:
        expires = float(info.get("expires", 0))
        pid = int(info.get("pid") or 0)
    except (TypeError, ValueError):
        return "unreadable record"
    if expires < now:
        return "ttl passed"
    if pid and not _alive(pid):
        return "process gone"
    return ""


def _take_over(path: Path, holder: str, now: float, info: dict | None = None) -> bool:
    """Remove a stale or own lock. A short-lived side file makes the check-and-remove
    atomic, so two agents that both saw the same stale lock cannot both win.

    With `info`, the replacement lock is created while the guard is still held:
    the gap between unlinking the stale file and creating the new one is where a
    second winner used to slip in (the loser, woken from its guard sleep, created
    the file first and both sides returned True). Contenders that lose the guard
    wait briefly for the holder to finish, then re-read under the guard and lose
    cleanly instead of racing the create."""
    guard = path.with_suffix(".takeover")
    deadline = time.time() + 2.0
    while True:
        try:
            fd = os.open(str(guard), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except (FileExistsError, PermissionError):
            # PermissionError is the same signal on Windows: the guard exists
            # and its holder still has it open (a sharing violation, not a
            # missing file). Both mean "someone else is taking over now".
            try:  # a guard left by a process that died mid-takeover
                if now - guard.stat().st_mtime > 30:
                    guard.unlink()
                    continue
            except OSError:
                pass
            if time.time() >= deadline:
                return False
            time.sleep(0.01)
    os.close(fd)
    try:
        current = _load(path)  # re-read under the guard: another agent may have won already
        if current is None or stale(current, now) or current.get("holder") == holder:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            except PermissionError:
                return False  # a writer still has the old file open; re-read next round
            if info is None:
                return True
            try:
                fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except (FileExistsError, PermissionError):
                return False  # a late newcomer created it in the gap; that holder owns it
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(info, handle)
            return True
        return False
    finally:
        try:
            guard.unlink()
        except OSError:
            pass


def acquire(resource: str, holder: str, ttl: int = 3600, pid: int | None = None) -> tuple[bool, dict]:
    name = _name(resource)
    path = lock_dir() / (name + ".json")
    now = time.time()
    info = {"resource": name, "holder": " ".join(holder.split()) or "unknown", "pid": pid or 0,
            "since": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "expires": now + ttl}
    for _ in range(5):
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except (FileExistsError, PermissionError):
            current = _load(path)
            if current is None or stale(current, now) or current.get("holder") == info["holder"]:
                if _take_over(path, info["holder"], now, info):
                    return True, info
                continue
            return False, current
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(info, handle)
        return True, info
    return False, read(name) or {}


def release(resource: str, holder: str | None = None) -> bool:
    path = lock_dir() / (_name(resource) + ".json")
    current = read(resource)
    if current is None:
        return False
    if holder and current.get("holder") != " ".join(holder.split()) and not stale(current):
        raise PermissionError("held by %r, not %r" % (current.get("holder"), holder))
    path.unlink(missing_ok=True)
    return True


def run(resource: str, command: list[str], slots: int = 1, wait: float = 3600, holder: str = "") -> int:
    """Run one command while holding a slot; its exit code, or 3 when no slot came free.

    The slot belongs to this process, so it is free again however the run ends."""
    program = shutil.which(command[0])
    if not program:
        print("error: %s is not a program on PATH" % command[0], file=sys.stderr)
        return 2
    argv: list[str] | str = [program, *command[1:]]
    if program.lower().endswith((".cmd", ".bat")):
        import uabs_launch
        argv = uabs_launch.command_for({"path": program}, command[1:])
    holder = "%s (pid %d)" % (holder or " ".join(command)[:80], os.getpid())
    names = [resource] + ["%s-%d" % (resource, n) for n in range(2, slots + 1)]
    deadline, told = time.time() + wait, False
    while True:
        for name in names:
            ok, info = acquire(name, holder, ttl=7 * 86400, pid=os.getpid())
            if ok:
                try:
                    return subprocess.call(argv)
                finally:
                    release(name, holder)
        if time.time() >= deadline:
            print("busy: %s is held by %s" % (resource, info.get("holder")), file=sys.stderr)
            return 3
        if not told:
            print("waiting for %s, held by %s" % (resource, info.get("holder")), file=sys.stderr)
            told = True
        time.sleep(1)


def status() -> list[dict]:
    rows = []
    for path in sorted(lock_dir().glob("*.json")):
        info = _load(path)
        if info is None:
            continue
        info["stale"] = stale(info)
        rows.append(info)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Take or release a machine-wide lock on a shared resource")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("acquire"); p.add_argument("resource"); p.add_argument("--holder", required=True)
    p.add_argument("--ttl", type=int, default=3600, help="seconds the lock lasts without renewal")
    p.add_argument("--wait", type=int, default=0, help="seconds to wait for a busy lock")
    p.add_argument("--pid", type=int, default=None, help="process that owns the run; when it exits the lock is free (default: none, TTL only)")
    p = sub.add_parser("run", help="wait for a slot, run a command, release the slot",
                       usage="%(prog)s [-h] resource [--slots N] [--wait S] [--holder NAME] -- program [arguments...]")
    p.add_argument("resource"); p.add_argument("--slots", type=int, default=1, help="how many may run at once (default 1)")
    p.add_argument("--wait", type=int, default=3600, help="seconds to wait for a slot"); p.add_argument("--holder", default="")
    p = sub.add_parser("release"); p.add_argument("resource"); p.add_argument("--holder")
    p = sub.add_parser("status"); p.add_argument("--json", action="store_true")
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if argv[:1] == ["run"] and "--" in argv:  # what follows belongs to the program, options included
        cut = argv.index("--")
        argv, command = argv[:cut], argv[cut + 1:]
    a = ap.parse_args(argv)
    if a.cmd in ("acquire", "release", "run"):
        try:
            _name(a.resource)
        except ValueError:
            print("error: resource name needs a letter or digit, e.g. gpu or screen")
            return 2
    if a.cmd == "run":
        if not command:
            print("error: name the command: run %s -- <program> [arguments]" % a.resource, file=sys.stderr)
            return 2
        return run(a.resource, command, max(1, a.slots), a.wait, a.holder)
    if a.cmd == "acquire":
        deadline = time.time() + max(0, a.wait)
        while True:
            ok, info = acquire(a.resource, a.holder, a.ttl, a.pid)
            if ok:
                print("acquired %s for %s (ttl %ss)" % (info["resource"], info["holder"], a.ttl))
                return 0
            if time.time() >= deadline:
                print("busy: %s is held by %s since %s; wait for it or use another resource"
                      % (info.get("resource", a.resource), info.get("holder"), info.get("since")))
                return 3
            time.sleep(min(15, max(1, deadline - time.time())))
    if a.cmd == "release":
        try:
            print("released" if release(a.resource, a.holder) else "not held")
        except PermissionError as exc:
            print("refused: " + str(exc))
            return 3
        return 0
    rows = status()
    if a.json:
        print(json.dumps(rows, indent=1))
    elif not rows:
        print("no locks held")
    else:
        for r in rows:
            print("%-8s %-40s since %s%s" % (r["resource"], r["holder"], r["since"], (" (stale: %s)" % r["stale"]) if r["stale"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
