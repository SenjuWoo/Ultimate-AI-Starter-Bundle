"""Share original assets by reference. A hub is an existing read-only folder.

Pin a relative source in ASSETS.lock.json, resolve it for a tool, or stage one
independent copy for editing or export. Audit only the folders explicitly named.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

LOCK = "ASSETS.lock.json"
# Windows device names are reserved with or without an extension. Checked here
# instead of PureWindowsPath.is_reserved(), which was removed in Python 3.15.
_RESERVED = re.compile(r"^(?:con|prn|aux|nul|com[1-9\u00b9\u00b2\u00b3]|lpt[1-9\u00b9\u00b2\u00b3])(?:\..*)?$", re.IGNORECASE)


def relative(name: str) -> str:
    """Use portable paths even when a Windows project is checked on Linux."""
    if not isinstance(name, str) or re.search(r'[<>:"\\|?*\x00-\x1f]', name):
        raise ValueError(f"unsafe relative path: {name!r}")
    for part in name.split("/"):
        if (not part or part.endswith((".", " ")) or part.casefold() == ".git"
                or _RESERVED.match(part)):
            raise ValueError(f"unsafe path component in {name!r}")
    return name


def linked(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def inside(root: Path, name: str) -> Path:
    path = root
    for part in relative(name).split("/"):
        path = path / part
        if linked(path):
            raise ValueError(f"linked path: {name}")
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"path escapes root: {name}")
    return path


def fingerprint(path: Path) -> tuple[int, str]:
    if linked(path) or not path.is_file():
        raise ValueError(f"missing or linked file: {path.name}")
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        after = os.fstat(stream.fileno())
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError(f"file changed during hashing: {path.name}")
    return after.st_size, digest


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


def load_assets(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if (not isinstance(data, dict) or set(data) != {"schema", "assets"}
            or type(data["schema"]) is not int or data["schema"] != 1
            or not isinstance(data["assets"], dict) or not data["assets"]):
        raise ValueError(f"unsupported or empty {LOCK}")
    assets = data["assets"]
    if len({name.casefold() for name in assets}) != len(assets):
        raise ValueError("asset names collide on Windows")
    for name, row in assets.items():
        relative(name)
        if (not isinstance(row, dict) or set(row) != {"bytes", "source", "sha256"}
                or type(row["bytes"]) is not int or row["bytes"] < 0
                or not isinstance(row["sha256"], str) or not re.fullmatch("[a-f0-9]{64}", row["sha256"])):
            raise ValueError(f"invalid record: {name}")
        relative(row["source"])
    return assets


def pin(lock: Path, hub: Path, source: str, name: str, update: bool):
    relative(name)
    size, digest = fingerprint(inside(hub, source))
    row = {"source": source, "sha256": digest, "bytes": size}
    # Two agents may pin different assets concurrently. Serialize the short
    # manifest transaction, keeping large reads out of the critical section.
    guard = lock.with_suffix(".writing")
    try:
        guard.touch(exist_ok=False)
    except FileExistsError:
        raise ValueError(f"{guard.name} exists. Retry after the other writer finishes.") from None
    try:
        assets = load_assets(lock) if lock.exists() else {}
        if name not in assets and name.casefold() in {key.casefold() for key in assets}:
            raise ValueError(f"asset name differs only by case: {name}")
        if assets.get(name) == row:
            return {"name": name, **row, "changed": False}
        if name in assets and not update:
            raise ValueError(f"{name} changed. Review the source before using --update.")
        assets[name] = row
        payload = json.dumps({"schema": 1, "assets": assets}, indent=2, sort_keys=True, ensure_ascii=False)
        with guard.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(guard, lock)
    except BaseException:
        guard.unlink(missing_ok=True)
        raise
    finally:
        # A no-op leaves the original lockfile (and its timestamp) untouched.
        if 'assets' in locals() and assets.get(name) == row and 'payload' not in locals():
            guard.unlink(missing_ok=True)
    return {"name": name, **row, "changed": True}


def checked(hub, row):
    path = inside(hub, row["source"])
    if fingerprint(path) != (row["bytes"], row["sha256"]):
        raise ValueError(f"asset drift: {row['source']}")
    return path


def stage(root: Path, hub: Path, row: dict, target: str):
    source = checked(hub, row)
    out = inside(root, target)
    if out.is_relative_to(hub) or target.split("/")[0].casefold() in {LOCK.casefold(), "assets.lock.writing"}:
        raise ValueError("choose a separate project output, outside the hub and lockfile")
    expected = row["bytes"], row["sha256"]
    if out.exists():
        if out.stat().st_nlink != 1 or fingerprint(out) != expected:
            raise ValueError(f"refusing to overwrite or reuse a linked output: {target}")
        return {"to": target, "created": False}
    out.parent.mkdir(parents=True, exist_ok=True)
    # Publish without replacing a file another process created during the copy.
    with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        shutil.copyfile(source, tmp)
        if fingerprint(tmp) != expected:
            raise ValueError("source changed while staging")
        if os.name == "nt":
            tmp.rename(out)
        else:
            os.link(tmp, out)  # Link the independent temporary copy, never the master.
    finally:
        tmp.unlink(missing_ok=True)
    return {"to": target, "created": True}


def audit(folders):
    """Group physical files by length first. Hash only possible matches."""
    seen, sizes, groups = set(), defaultdict(list), []
    def on_error(error):
        raise error

    for folder in folders:
        root = Path(folder).resolve(strict=True)
        if not root.is_dir() or root == root.parent or linked(Path(folder)):
            raise ValueError("select a specific source folder, not a link or drive root")
        for parent, dirs, files in root.walk(on_error=on_error):
            dirs[:] = sorted(d for d in dirs if d not in (".git", ".uabs-cache") and not linked(parent / d))
            for name in sorted(files):
                path = parent / name
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or linked(path) or not info.st_size:
                    continue
                identity = (info.st_dev, info.st_ino) if info.st_ino else path
                if identity not in seen:
                    seen.add(identity)
                    sizes[info.st_size].append(path)
    for size, paths in sizes.items():
        if len(paths) < 2:
            continue
        matches = defaultdict(list)
        for path in paths:
            actual, digest = fingerprint(path)
            if size != actual:
                raise ValueError(f"file size changed during audit: {path.name}")
            matches[digest].append(str(path))
        for digest, copies in matches.items():
            if len(copies) > 1:
                groups.append({"sha256": digest, "bytes": size, "paths": sorted(copies),
                               "duplicate_bytes": size * (len(copies) - 1)})
    groups.sort(key=lambda g: (-g["duplicate_bytes"], g["sha256"]))
    return {"files": len(seen), "duplicate_bytes": sum(g["duplicate_bytes"] for g in groups), "groups": groups}


def execute(args):
    if args.command == "audit":
        return audit(args.folders)
    if not args.hub:
        raise ValueError("use --hub or set UABS_ASSET_HUB to an existing source directory")
    root, hub = args.root.resolve(strict=True), Path(args.hub).resolve(strict=True)
    if not root.is_dir() or not hub.is_dir() or root.is_relative_to(hub):
        raise ValueError("use an existing project outside the hub")
    lock = inside(root, LOCK)
    if args.command == "pin":
        return pin(lock, hub, args.source, args.alias or args.source, args.update)
    assets = load_assets(lock)
    if args.command == "verify":
        for row in assets.values():
            checked(hub, row)
        return {"verified": len(assets), "source_bytes": sum(row["bytes"] for row in assets.values())}
    if args.name not in assets:
        raise ValueError(f"unknown asset: {args.name}")
    row = assets[args.name]
    if args.command == "resolve":
        return {"path": str(checked(hub, row))}
    return stage(root, hub, row, args.to)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for action in ("pin", "verify", "resolve", "stage", "audit"):
        cmd = commands.add_parser(action)
        cmd.add_argument("--json", action="store_true")
        if action == "audit":
            cmd.add_argument("folders", nargs="+")
            continue
        cmd.add_argument("--root", type=Path, default=Path.cwd())
        cmd.add_argument("--hub", default=os.environ.get("UABS_ASSET_HUB"))
        if action == "pin":
            cmd.add_argument("source")
            cmd.add_argument("--as", dest="alias")
            cmd.add_argument("--update", action="store_true")
        if action in ("resolve", "stage"):
            cmd.add_argument("name")
        if action == "stage":
            cmd.add_argument("--to", required=True)
    args = parser.parse_args()
    try:
        result = execute(args)
    except (ValueError, OSError, RuntimeError) as error:
        if args.json:
            print(json.dumps({"error": str(error)}))
        else:
            print(f"asset_hub: {error}", file=sys.stderr)
        return 1
    if args.command == "resolve" and not args.json:
        print(result["path"])
    else:
        print(json.dumps(result, indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
