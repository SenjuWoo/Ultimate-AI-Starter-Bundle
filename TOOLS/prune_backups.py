"""Keep one rollback, drop the pile: old release archives, version-copy folders and backups.

A project's history is Git (commits, tags, GitHub releases) plus STATE.md and the
changelog. On disk it needs its current release, one previous release to roll back
to, and of each backed-up thing its newest backup plus the original (the oldest copy,
the state before anything changed). Everything in between is dead weight.

    python TOOLS/prune_backups.py <project> [<project> ...]          # report only
    python TOOLS/prune_backups.py <project> --apply                   # act on the report
    python TOOLS/prune_backups.py <project> --keep-releases 2 --keep-backups 1 --no-compress --json

What is judged, per project folder:
  release   versioned archives and installers (.zip .7z .rar .exe .msi) directly inside a
            dist-like folder (dist, release(s), package(s), out, publish, nexus, upload(s),
            artifacts) or at a project root (a folder holding CURRENT.txt, STATE.md or
            WORKSPACE_OWNERSHIP.md); grouped by name with the version stripped, the newest
            --keep-releases of each group stay. Archives anywhere else are never judged.
  snapshot  version-copy folders: "<Name> 1.2.3" siblings at a project root (two or more of
            one name), version-named folders under versions/, releases/, snapshots/ or a
            dist-like folder. The newest --keep-releases per group stay, and so does the
            folder CURRENT.txt names. Older ones are compressed to "<folder>.snapshot.zip"
            (verified, then the folder is removed); --no-compress deletes them instead.
  backup    x.bak, x.bak2, x.bak-20261203, x.20261203-101010.bak, x.old, x.orig, x.prev,
            x.backup, x.before-sync-20261203.bak, x~ - grouped by the file they copy
            (stamps ignored); the newest --keep-backups and the oldest (the original) stay.
  backupdir dated copies inside a backup folder (bak, backup(s), workspace-backup:
            folders and files; old, recovery: folders and backup-named files only), and
            dated folders whose name says backup (install-backup-20261126); grouped by name
            with the stamp stripped, the newest --keep-backups and the oldest stay. Copies
            named by a hash (ue4ss-9a01e35f...) are never grouped: a hash tells apart targets
            (two games, two devices) as often as times.

Never touched: anything Git tracks in the project or in a repository nested inside it, and
a version or backup folder that holds a repository of its own;
a project whose Git cannot be read (it is skipped, not guessed); anything changed in
the last 15 minutes; links and junctions; vendor, third-party, external, deps,
node_modules and .git trees; a backup folder itself; "*.snapshot.zip" archives this
tool made. Exit 0, 1 when something was skipped or could not be removed, 2 on bad input.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path

SKIP = {".git", "node_modules", "__pycache__", ".gradle", ".venv", "venv", "site-packages", ".cache", "library", "obj",
        "vendor", "third_party", "third-party", "thirdparty", "external", "externals", "deps"}
DIST = re.compile(r"(?i)^(dist|release|releases|package|packages|out|publish|nexus|upload|uploads|artifacts)$")
ARCHIVE = re.compile(r"(?i)\.(zip|7z|rar|exe|msi)$")
VERSION = re.compile(r"(?i)(?<![0-9.])v?(\d+(?:\.\d+){1,3})(?![0-9])")
SNAPSHOT_PARENT = re.compile(r"(?i)^(versions|releases|snapshots)$")
PROJECT_MARKERS = ("CURRENT.txt", "STATE.md", "WORKSPACE_OWNERSHIP.md")
_STAMP_SRC = r"\d{8}(?:[-_T]?\d{4,6})?"
STAMP = re.compile(_STAMP_SRC)
# The suffix after .bak/.old/... is only a counter or a stamp, so notes.old.txt is not a backup.
BACKUP_FILE = re.compile(
    r"(?i)^(?P<base>.+?)(?:\.before-[^\\/]*?\.bak"
    r"|(?:\." + _STAMP_SRC + r")?\.(?:bak|old|orig|prev|backup)(?:[-_.]?(?:" + _STAMP_SRC + r"|\d{1,3}))?"
    r"|~)$")
# A container holds dated copies; it is never removed itself.
CONTAINER_ANY = re.compile(r"(?i)^(_?bak|backups?|workspace-backup)$")   # stamped folders and files judged
CONTAINER_DIRS = re.compile(r"(?i)^(_?old|recovery)$")                   # stamped folders, backup-named files
BACKUP_WORD = re.compile(r"(?i)backup|(?:^|[-_.])bak(?:$|[-_.])|before-")
SNAPSHOT_ZIP = ".snapshot.zip"
FRESH_SECONDS = 15 * 60


class GitUnreadable(RuntimeError):
    """A repository is present but Git could not list it: judging would be a guess."""


def _vkey(name: str):
    m = VERSION.search(name)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def _family(name: str) -> str:
    return VERSION.sub("#", ARCHIVE.sub("", name)).lower()


def _copy_family(name: str) -> str:
    return STAMP.sub("#", name).lower()


def _is_link(path: Path) -> bool:
    try:
        return path.is_symlink() or bool(getattr(os.lstat(path), "st_file_attributes", 0) & 0x400)  # reparse point
    except OSError:
        return True


def _walk_files(path: Path):
    for base, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(base, d))]
        for f in files:
            yield os.path.join(base, f)


def _size(path: Path) -> int:
    try:
        if _is_link(path):
            return 0
        if path.is_file():
            return path.stat().st_size
    except OSError:
        return 0
    total = 0
    for f in _walk_files(path):
        try:
            total += os.lstat(f).st_size
        except OSError:
            pass
    return total


def _holds_repo(path: Path) -> bool:
    """A folder with a .git anywhere inside: its history is not ours to judge."""
    if not path.is_dir():
        return False
    for base, dirs, files in os.walk(path):
        if ".git" in dirs or ".git" in files:
            return True
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(base, d))]
    return False


def _mtime(path: Path) -> float:
    """A file's time, or for a folder the newest file inside it. 0 when it vanished."""
    try:
        if not path.is_dir():
            return path.stat().st_mtime
        newest = 0.0
        for f in _walk_files(path):
            try:
                newest = max(newest, os.lstat(f).st_mtime)
            except OSError:
                pass
        return newest or path.stat().st_mtime
    except OSError:
        return 0.0


def _git(args, cwd: Path):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, timeout=120)


def _has_git_marker(path: Path) -> bool:
    return any((p / ".git").exists() for p in (path, *path.parents))


def _tracked_files(repo: Path) -> set[str]:
    """Absolute, case-folded paths Git tracks in one repository (submodules included)."""
    try:
        out = _git(["ls-files", "-z", "--recurse-submodules"], repo)
        if out.returncode != 0:
            out = _git(["ls-files", "-z"], repo)
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitUnreadable("git could not list %s: %s" % (repo, exc))
    if out.returncode != 0:
        raise GitUnreadable("git could not list %s: %s" % (repo, out.stderr.decode("utf-8", "replace").strip()[:200]))
    return {os.path.normcase(os.path.normpath(os.path.join(str(repo), r)))
            for r in out.stdout.decode("utf-8", "replace").split("\0") if r}


def _repo_top(path: Path) -> Path | None:
    """The repository holding path, None when there is none; raises when Git is unreadable."""
    try:
        out = _git(["rev-parse", "--show-toplevel"], path)
    except (OSError, subprocess.SubprocessError) as exc:
        if _has_git_marker(path):
            raise GitUnreadable("a .git folder is here but git did not run: %s" % exc)
        return None
    if out.returncode == 0:
        return Path(out.stdout.decode("utf-8", "replace").strip())
    err = out.stderr.decode("utf-8", "replace").strip()
    if "not a git repository" in err.lower() and not _has_git_marker(path):
        return None
    raise GitUnreadable("git refused %s: %s" % (path, err[:200]))


def _current_names(folder: Path) -> set[str]:
    try:
        text = (folder / "CURRENT.txt").read_text(encoding="utf-8-sig")
    except OSError:
        return set()
    return {line.strip() for line in text.splitlines() if line.strip()}


def scan(root: Path, keep_releases: int = 2, keep_backups: int = 1, now: float | None = None) -> dict:
    root = root.resolve()
    now = now or time.time()
    repos = []
    top = _repo_top(root)
    if top is not None:
        repos.append(top)
    groups: dict[tuple, list[Path]] = {}
    current: set[str] = set()

    def add(kind, key, path):
        groups.setdefault((kind,) + key, []).append(path)

    for base, dirs, files in os.walk(root):
        here = Path(base)
        if here != root and (here / ".git").exists():
            repos.append(here)  # a nested repository or submodule: its tracked files are history too
        is_project = any((here / m).is_file() for m in PROJECT_MARKERS)
        current |= {os.path.normcase(os.path.normpath(str(here / n))) for n in _current_names(here)}
        keep_dirs = []
        for d in dirs:
            p = here / d
            if d.lower() in SKIP or _is_link(p):
                continue
            if CONTAINER_ANY.match(d) or CONTAINER_DIRS.match(d):
                any_file = bool(CONTAINER_ANY.match(d))
                try:
                    children = [c for c in p.iterdir() if not _is_link(c)]
                except OSError:
                    children = []
                for c in children:
                    if STAMP.search(c.name) and (c.is_dir() or any_file or BACKUP_FILE.match(c.name)):
                        add("backupdir", (str(p), _copy_family(c.name)), c)
                continue
            if BACKUP_WORD.search(d) and STAMP.search(d):
                add("backupdir", (str(here), _copy_family(d)), p)
                continue
            if VERSION.search(d) and (SNAPSHOT_PARENT.match(here.name) or DIST.match(here.name) or is_project):
                fam = _family(d)
                # at a project root a lone versioned folder is just a folder; version copies come in families
                if not is_project or SNAPSHOT_PARENT.match(here.name) or DIST.match(here.name) or \
                        sum(1 for x in dirs if VERSION.search(x) and _family(x) == fam) >= 2:
                    add("snapshot", (str(here), fam), p)
                    continue
            keep_dirs.append(d)
        dirs[:] = keep_dirs
        in_release_dir = bool(DIST.match(here.name)) or is_project
        for f in files:
            p = here / f
            if _is_link(p) or f.lower().endswith(SNAPSHOT_ZIP):
                continue
            if in_release_dir and ARCHIVE.search(f) and VERSION.search(f):
                add("release", (str(here), _family(f)), p)
                continue
            m = BACKUP_FILE.match(f)
            if m and m.group("base") and not f.startswith("."):
                add("backup", (str(here), _copy_family(m.group("base"))), p)

    tracked: set[str] = set()
    for repo in dict.fromkeys(repos):
        tracked |= _tracked_files(repo)
    tracked_dirs: set[str] = set()
    for t in tracked:
        parent = os.path.dirname(t)
        while parent and parent not in tracked_dirs:
            tracked_dirs.add(parent)
            nxt = os.path.dirname(parent)
            if nxt == parent:
                break
            parent = nxt

    def protected(p: Path) -> str:
        key = os.path.normcase(os.path.normpath(str(p)))
        if key in tracked or key in tracked_dirs:
            return "tracked by git"
        if key in current:
            return "named in CURRENT.txt"
        if _holds_repo(p):
            return "holds a Git repository"
        if now - _mtime(p) < FRESH_SECONDS:
            return "changed in the last 15 minutes"
        return ""

    remove, kept = [], []
    for key, group in groups.items():
        kind = key[0]
        versioned = kind in ("release", "snapshot")
        keep = max(keep_releases if versioned else keep_backups, 1)
        order = (lambda p: (_vkey(p.name), _mtime(p))) if versioned else _mtime
        ordered = sorted(group, key=order, reverse=True)
        for i, p in enumerate(ordered):
            if i < keep:
                why = "newest %d of %d" % (i + 1, len(ordered))
            else:
                why = protected(p)
                if not why and not versioned and i == len(ordered) - 1:
                    why = "the original (oldest backup)"   # the state before any change: undoes a bad first edit
            row = {"kind": kind, "path": p.relative_to(root).as_posix(), "bytes": _size(p)}
            if why:
                kept.append(dict(row, why=why))
            else:
                remove.append(dict(row, why="older than the newest %d" % keep))
    remove.sort(key=lambda r: -r["bytes"])
    return {"root": str(root), "remove": remove, "kept": kept, "reclaim_bytes": sum(r["bytes"] for r in remove)}


def _force_remove(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _compress(folder: Path) -> Path:
    """Zip a folder beside itself and prove the archive before the folder goes."""
    target = folder.with_name(folder.name + SNAPSHOT_ZIP)
    partial = target.with_name(target.name + ".partial")
    files = [Path(f) for f in _walk_files(folder)]
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in files:
            zf.write(f, (Path(folder.name) / f.relative_to(folder)).as_posix())
    with zipfile.ZipFile(partial) as zf:
        entries = [i for i in zf.infolist() if not i.is_dir()]
        ok = zf.testzip() is None and len(entries) == len(files) and \
            sum(i.file_size for i in entries) == sum(f.stat().st_size for f in files)
    if not ok:
        partial.unlink()
        raise OSError("archive check failed for %s; folder kept" % folder.name)
    os.replace(partial, target)
    return target


def apply(report: dict, compress: bool = True) -> tuple[int, list[str]]:
    root = Path(report["root"])
    freed, errors = 0, []
    for row in report["remove"]:
        p = root / row["path"]
        try:
            if p.is_dir() and not _is_link(p):
                if compress and row["kind"] == "snapshot":
                    archive = _compress(p)
                    row["compressed_to"] = archive.relative_to(root).as_posix()
                    freed -= archive.stat().st_size
                shutil.rmtree(p, onerror=_force_remove)
            else:
                try:
                    p.unlink()
                except PermissionError:
                    os.chmod(p, stat.S_IWRITE)
                    p.unlink()
            freed += row["bytes"]
        except OSError as exc:
            errors.append("%s: %s" % (row["path"], exc))
    return freed, errors


def _human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024
    return str(n)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Report (or with --apply act on) old release archives, version-copy folders and backups")
    ap.add_argument("projects", nargs="+", help="project folders")
    ap.add_argument("--apply", action="store_true", help="act on what the report lists")
    ap.add_argument("--keep-releases", type=int, default=2, help="newest releases/version folders kept per group (default 2: current + one rollback)")
    ap.add_argument("--keep-backups", type=int, default=1, help="newest backups kept per file or folder (default 1)")
    ap.add_argument("--no-compress", action="store_true", help="delete old version-copy folders instead of zipping them")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    reports, code = [], 0
    for proj in a.projects:
        root = Path(proj)
        if not root.is_dir():
            print("error: not a folder: %s (give a project folder, e.g. \"<projects>\\MyMod\")" % proj, file=sys.stderr)
            code = 2
            continue
        try:
            rep = scan(root, a.keep_releases, a.keep_backups)
        except GitUnreadable as exc:
            print("skipped %s: %s; nothing judged (fix git access and run again)" % (proj, exc), file=sys.stderr)
            code = max(code, 1)
            continue
        if a.apply:
            rep["freed_bytes"], rep["errors"] = apply(rep, compress=not a.no_compress)
            if rep["errors"]:
                code = max(code, 1)
        reports.append(rep)
    if a.json:
        print(json.dumps(reports if len(reports) != 1 else reports[0], indent=1))
        return code
    total = 0
    for rep in reports:
        amount = rep.get("freed_bytes", rep["reclaim_bytes"])
        total += amount
        print("%s: %d item(s), %s %s" % (rep["root"], len(rep["remove"]), _human(amount),
                                       "freed" if a.apply else "reclaimable (old version folders are zipped, not lost)"))
        for row in rep["remove"][:40]:
            print("  %-9s %9s  %s%s" % (row["kind"], _human(row["bytes"]), row["path"],
                                       (" -> " + row["compressed_to"]) if row.get("compressed_to") else ""))
        if len(rep["remove"]) > 40:
            print("  ... %d more" % (len(rep["remove"]) - 40))
        for err in rep.get("errors", []):
            print("  error: " + err)
    if len(reports) > 1:
        print("total: %s %s" % (_human(total), "freed" if a.apply else "reclaimable (run again with --apply)"))
    elif reports and not a.apply and reports[0]["remove"]:
        print("run again with --apply to act on it")
    return code


if __name__ == "__main__":
    sys.exit(main())
