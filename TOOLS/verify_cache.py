"""Skip a check that already passed with the same command on the identical tree.

    python TOOLS/verify_cache.py run [--root DIR] [--max-age-days 7] [--key TEXT]
                                     [--fresh] -- <command...>
    python TOOLS/verify_cache.py status [--root DIR]
    python TOOLS/verify_cache.py clear  [--root DIR] [--expired]

`run` executes the command unless the same command already passed on the same
tree. The key covers the Git index, working bytes of every tracked file,
untracked non-ignored files outside the cache, the command, the
working directory, this Python's version and `--key`. A hit prints
`reused PASS (<when>, saved <seconds> s)` and exits 0. A miss runs the command,
passes its exit code through and records a PASS only when it exited 0 and the
tree did not change while it ran. A failure is never recorded. `--fresh` always
runs. Outside a Git work tree the command always runs and nothing is recorded.

Reuse is unavailable when the Git index or a changed path cannot be safely
fingerprinted (including submodules, symlinks and sparse indexes). What the key
cannot see:
  - installed tool versions (another Python on PATH, PowerShell, git, a linter);
  - environment variables;
  - ignored files (fetched archives, caches, build output).
Put whatever matters into `--key` (for example `--key "node $(node -v)"`).

The store is `.uabs-cache/verify/` under the project root, one JSON file per
PASS. It must be ignored by Git; the first record in a project where it is not
prints a one-time warning. The local store is disposable and must be trusted
like other local build caches. Standard library only; any project can use it.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import math
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCHEMA = 2
STORE = (".uabs-cache", "verify")
ENTRY = re.compile(r"^[0-9a-f]{64}\.json$")
DEFAULT_MAX_AGE_DAYS = 7.0
MAX_ENTRY_BYTES = 1 << 20


def _git(root, *args):
    """Raw stdout of a git command in `root`, or None when git fails."""
    try:
        out = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True)
    except OSError:
        return None
    return out.stdout if out.returncode == 0 else None


def work_tree_root(path) -> Path | None:
    """Top of the Git work tree containing `path`, or None outside one."""
    out = _git(path, "rev-parse", "--is-inside-work-tree", "--show-toplevel")
    if not out:
        return None
    lines = out.decode("utf-8", "replace").splitlines()
    if len(lines) < 2 or lines[0].strip() != "true":
        return None
    return Path(lines[1].strip())


def store_dir(root) -> Path:
    return Path(root).joinpath(*STORE)


def _in_store(rel: str) -> bool:
    return rel == STORE[0] or rel.startswith(STORE[0] + "/")


def _file_digest(path: Path) -> str | None:
    try:
        mode = path.lstat().st_mode
        if not stat.S_ISREG(mode) or path.is_junction():
            return None
        with open(path, "rb") as fh:
            return f"{stat.S_IMODE(mode):o}:" + hashlib.file_digest(fh, "sha256").hexdigest()
    except FileNotFoundError:
        return "deleted"
    except OSError:
        return None


def _digests(root, paths):
    """Overlap reads on larger trees. Bound the queue and retain stable path order."""
    if len(paths) < 128:
        for rel in paths:
            yield _file_digest(root / rel)
        return
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        for start in range(0, len(paths), 256):
            yield from pool.map(_file_digest, (root / rel for rel in paths[start:start + 256]))


def tree_state(root) -> str | None:
    """Digest the index and actual working bytes, or skip reuse if unsupported.

    A writer can preserve size and mtime. Git status can then say "clean" even
    though the command will see different bytes. Use Git for enumeration only.
    """
    index = _git(root, "ls-files", "-v", "-s", "-z")
    if index is None:
        return None
    paths = set()
    for row in index.split(b"\0"):
        if not row:
            continue
        header, _, name = row.partition(b"\t")
        metadata = header.split()
        # Lowercase status denotes assume-unchanged and S denotes skip-worktree.
        # A gitlink pins a submodule commit but neither its actual checkout nor
        # its dirty content. Symlink targets can change outside the fingerprint.
        if (len(metadata) != 4 or metadata[0] != b"H" or metadata[3] != b"0"
                or metadata[1] not in (b"100644", b"100755")):
            return None
        paths.add(name.decode("utf-8", "surrogateescape"))
    extra = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    if extra is None:
        return None
    paths.update(rel for rel in extra.decode("utf-8", "surrogateescape").split("\0")
                 if rel and not _in_store(rel))
    h = hashlib.sha256()
    h.update(b"index\0")
    h.update(index)
    h.update(b"\0working-bytes\0")
    ordered = sorted(paths)
    for rel, digest in zip(ordered, _digests(Path(root), ordered), strict=True):
        if digest is None:
            return None
        h.update(rel.encode("utf-8", "surrogateescape") + b"\0")
        h.update(digest.encode("ascii") + b"\0")
    return h.hexdigest()


def make_key(tree: str, command, cwd: str = "", extra: str = "") -> str:
    """One key per (tree, command, working directory, Python, extra)."""
    blob = json.dumps({"schema": SCHEMA, "tree": tree, "command": command, "cwd": cwd,
                       "python": sys.version, "platform": sys.platform, "extra": extra},
                      sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _finite(value) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _read(path: Path):
    try:
        with path.open("rb") as fh:
            raw = fh.read(MAX_ENTRY_BYTES + 1)
        if len(raw) > MAX_ENTRY_BYTES:
            return None
        data = json.loads(raw)
    except (OSError, ValueError, RecursionError):
        return None
    if (not isinstance(data, dict) or type(data.get("schema")) is not int
            or data["schema"] != SCHEMA or data.get("key") != path.stem):
        return None
    command = data.get("command")
    if not (isinstance(command, str) and command or
            isinstance(command, list) and command and all(isinstance(arg, str) for arg in command)):
        return None
    if not all(isinstance(data.get(key), str) for key in ("cwd", "extra", "python")):
        return None
    passed_at, seconds = data.get("passed_at"), data.get("seconds")
    if not (_finite(passed_at) and 0 < passed_at <= time.time()
            and _finite(seconds) and seconds >= 0):
        return None
    return data


def _expired(entry, max_age_days: float, now: float) -> bool:
    age = now - entry["passed_at"]
    return not _finite(max_age_days) or not 0 <= age <= max_age_days * 86400


def lookup(root, key: str, max_age_days: float = DEFAULT_MAX_AGE_DAYS, *,
           command=None, cwd: str = "", extra: str = ""):
    """The recorded PASS for `key`, or None when absent or older than the limit."""
    path = store_dir(root) / (key + ".json")
    entry = _read(path)
    if entry is None or entry["python"] != sys.version.split()[0]:
        return None
    if command is not None and (entry["command"], entry["cwd"], entry["extra"]) != (command, cwd, extra):
        return None
    if _expired(entry, max_age_days, time.time()):
        try:
            path.unlink()
        except OSError:
            pass
        return None
    return entry


def warn_if_tracked(root, stream=None) -> None:
    """Say once per project when Git would pick up the store."""
    store = store_dir(root)
    marker = store / ".not-ignored-warned"
    if marker.exists():
        return
    probe = _git(root, "check-ignore", "-q", "/".join(STORE) + "/probe.json")
    if probe is not None:
        return  # exit 0: ignored
    stream = stream or sys.stderr
    print("verify_cache: %s is not ignored by Git; add '%s/' to .gitignore so the cache is never committed"
          % ("/".join(STORE), STORE[0]), file=stream)
    try:
        store.mkdir(parents=True, exist_ok=True)
        marker.write_text("warned\n", encoding="ascii")
    except OSError:
        pass


def record(root, key: str, command, seconds: float, cwd: str = "", extra: str = "", *, prune_after=True) -> Path:
    """Write one PASS atomically. Batch callers can prune once after the last write."""
    store = store_dir(root)
    store.mkdir(parents=True, exist_ok=True)
    warn_if_tracked(root)
    entry = {"schema": SCHEMA, "key": key, "command": command, "cwd": cwd, "extra": extra,
             "python": sys.version.split()[0], "passed_at": time.time(), "seconds": round(seconds, 3)}
    fd, tmp = tempfile.mkstemp(prefix=".entry-", suffix=".tmp", dir=str(store))
    final = store / (key + ".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(entry, fh, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, final)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    if prune_after:
        prune(root, DEFAULT_MAX_AGE_DAYS * 4)
    return final


def entries(root):
    store = store_dir(root)
    try:
        paths = sorted(store.iterdir())
    except OSError:
        return []
    out = []
    for path in paths:
        if ENTRY.match(path.name):
            data = _read(path)
            out.append((path, data))
    return out


def prune(root, max_age_days: float) -> int:
    now, removed = time.time(), 0
    for path, data in entries(root):
        if data is None or _expired(data, max_age_days, now):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def when(epoch: float) -> str:
    return _dt.datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M")


def reused_line(entry) -> str:
    return "reused PASS (%s, saved %.1f s)" % (when(float(entry["passed_at"])), float(entry.get("seconds", 0)))


def _rel_cwd(root: Path) -> str:
    try:
        return Path.cwd().resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(Path.cwd().resolve())


def cmd_run(args) -> int:
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("verify_cache: no command given (use: run -- <command...>)", file=sys.stderr)
        return 2
    root = work_tree_root(args.root or Path.cwd())
    if root is None:
        print("verify_cache: %s is not inside a Git work tree; running without reuse"
              % (args.root or Path.cwd()), file=sys.stderr)
        return subprocess.run(command).returncode
    cwd = _rel_cwd(root)
    before = tree_state(root)
    if before is None:
        print("verify_cache: inputs could not be fingerprinted; running without reuse", file=sys.stderr)
    key = make_key(before, command, cwd, args.key) if before else None
    if key and args.fresh:
        # A failed or interrupted refresh must not leave the older PASS reusable.
        try:
            (store_dir(root) / (key + ".json")).unlink(missing_ok=True)
        except OSError as exc:
            print(f"verify_cache: could not invalidate prior PASS: {exc}", file=sys.stderr)
    if key and not args.fresh:
        hit = lookup(root, key, args.max_age_days, command=command, cwd=cwd, extra=args.key)
        if hit:
            print(reused_line(hit))
            return 0
    start = time.monotonic()
    code = subprocess.run(command).returncode
    seconds = time.monotonic() - start
    if code == 0 and key:
        # A PASS belongs to the tree it ran on. If the command or anything else
        # changed the tree meanwhile, nobody knows which tree passed: keep nothing.
        if tree_state(root) == before:
            try:
                record(root, key, command, seconds, cwd, args.key)
            except OSError as exc:
                print(f"verify_cache: PASS could not be recorded: {exc}", file=sys.stderr)
        else:
            print("verify_cache: the tree changed while the command ran; PASS not recorded", file=sys.stderr)
    return code


def cmd_status(args) -> int:
    root = work_tree_root(args.root or Path.cwd())
    if root is None:
        print("verify_cache: not inside a Git work tree; nothing is cached")
        return 0
    now = time.time()
    rows = entries(root)
    for path, data in rows:
        if data is None:
            print("unreadable  %s" % path.name)
            continue
        age_h = (now - float(data.get("passed_at", 0))) / 3600
        state = "expired" if _expired(data, args.max_age_days, now) else "valid"
        cmd = data["command"] if isinstance(data["command"], str) else " ".join(data["command"])
        print("%-7s %s  age %5.1f h  %6.1f s  %s" % (state, when(float(data.get("passed_at", 0))), age_h,
                                                     float(data.get("seconds", 0)), cmd[:120]))
    print("%d entr%s in %s" % (len(rows), "y" if len(rows) == 1 else "ies", store_dir(root)))
    return 0


def cmd_clear(args) -> int:
    root = work_tree_root(args.root or Path.cwd())
    if root is None:
        print("verify_cache: not inside a Git work tree; nothing to clear")
        return 0
    if args.expired:
        removed = prune(root, args.max_age_days)
    else:
        removed = 0
        for path, _ in entries(root):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    print("removed %d entr%s" % (removed, "y" if removed == 1 else "ies"))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run", help="run a command unless it already passed on this tree")
    run.add_argument("--root", type=Path, help="project root (default: the Git work tree here)")
    run.add_argument("--max-age-days", type=float, default=DEFAULT_MAX_AGE_DAYS)
    run.add_argument("--key", default="", help="extra key text: tool versions, environment, ignored inputs")
    run.add_argument("--fresh", action="store_true", help="always run; still records a PASS")
    run.add_argument("command", nargs=argparse.REMAINDER)
    for name, text in (("status", "list recorded PASS entries"), ("clear", "remove recorded entries")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--root", type=Path)
        p.add_argument("--max-age-days", type=float, default=DEFAULT_MAX_AGE_DAYS)
        if name == "clear":
            p.add_argument("--expired", action="store_true", help="remove only entries past --max-age-days")
    args = ap.parse_args(argv)
    return {"run": cmd_run, "status": cmd_status, "clear": cmd_clear}[args.action](args)


if __name__ == "__main__":
    sys.exit(main())
