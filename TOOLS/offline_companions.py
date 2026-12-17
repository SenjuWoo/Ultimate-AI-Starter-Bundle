"""Keep the Full-Offline companion payload on the newest verified owner release, offline.

BUNDLED-TOOLS/offline holds the companion archives a Full-Offline build carries
(listed in companions.json, written by TOOLS/Get-Companions.ps1). That folder is
ignored by git, so a local copy goes stale while the owners release: on
2026-12-15 it still held Skyrim-Forge 6.15.0 and Reverse-This 1.23.0 while the
installer's own download cache had verified 6.19.1 and 1.28.0.

This tool never downloads. It compares the payload with the installer's verified
download cache (%LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle\\downloads, each archive
checked against the owner's GitHub digest and SHA256SUMS when it was fetched, and
re-hashed here), and with --apply takes the newer copy and deletes superseded ones.

    python TOOLS/offline_companions.py            report; exit 1 when the payload is stale
    python TOOLS/offline_companions.py --apply    take newer verified copies, drop superseded zips
    python TOOLS/offline_companions.py --json
"""
import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = "companions.json"


def _version(text):
    try:
        return tuple(int(part) for part in str(text).split("."))
    except ValueError:
        return ()


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _rows(index):
    try:
        with open(index, encoding="utf-8-sig") as handle:
            return {str(r.get("id")): r for r in json.load(handle).get("companions") or [] if isinstance(r, dict)}
    except (OSError, ValueError):
        return {}


def default_cache():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or ""
    return os.path.join(base, "Ultimate-AI-Starter-Bundle", "downloads") if base else ""


def catalog(root):
    with open(os.path.join(root, "BUNDLED-TOOLS", "CATALOG.json"), encoding="utf-8-sig") as handle:
        return [c for c in json.load(handle)["components"] if c.get("install") == "latest-release"]


def _verified(folder, row, template):
    """The row when its archive is present, named by the template and hashes to its record."""
    asset = str(row.get("asset") or "")
    if not asset or os.path.basename(asset) != asset or not fnmatch.fnmatchcase(asset, template.replace("{version}", "*")):
        return None
    path = os.path.join(folder, asset)
    if not os.path.isfile(path) or _sha256(path) != str(row.get("sha256") or "").lower():
        return None
    return dict(row, path=path)


def plan(root=ROOT, cache=None):
    """Per companion: the payload copy, the newest verified local copy and what --apply does."""
    offline = os.path.join(root, "BUNDLED-TOOLS", "offline")
    cache = default_cache() if cache is None else cache
    have, cached = _rows(os.path.join(offline, INDEX)), _rows(os.path.join(cache, INDEX)) if cache else {}
    out = []
    for comp in catalog(root):
        cid, template = comp["id"], comp["asset_template"]
        current = _verified(offline, have[cid], template) if cid in have else None
        newer = _verified(cache, cached[cid], template) if cid in cached else None
        if newer and _version(newer.get("version")) < _version(comp.get("min_version", "0")):
            newer = None
        take = newer if newer and (not current or _version(newer["version"]) > _version(current["version"])) else None
        keep = take["asset"] if take else (current or {}).get("asset")
        pattern = template.replace("{version}", "*")
        superseded = sorted(name for name in (os.listdir(offline) if os.path.isdir(offline) else [])
                            if fnmatch.fnmatchcase(name, pattern) and name != keep)
        out.append({"id": cid, "offline": (current or {}).get("version") or (have.get(cid) or {}).get("version"),
                    "offline_verified": bool(current), "cache": (newer or {}).get("version"),
                    "take": take, "superseded": superseded, "github": comp.get("github") or {},
                    "stale": bool(take) or (cid in have and not current)})
    return out


def apply(rows, root=ROOT):
    """Copy the newer verified archives in, rewrite the index, delete superseded copies."""
    offline = os.path.join(root, "BUNDLED-TOOLS", "offline")
    index = os.path.join(offline, INDEX)
    have = _rows(index)
    done = []
    for row in rows:
        take = row["take"]
        if take:
            os.makedirs(offline, exist_ok=True)
            target = os.path.join(offline, take["asset"])
            shutil.copyfile(take["path"], target + ".tmp")
            if _sha256(target + ".tmp") != take["sha256"].lower():
                os.remove(target + ".tmp")
                raise OSError("%s did not copy intact" % take["asset"])
            os.replace(target + ".tmp", target)
            gh = row["github"]
            tag = "v" + take["version"]
            have[row["id"]] = {"id": row["id"], "version": take["version"], "tag": tag, "asset": take["asset"],
                               "size": os.path.getsize(target), "sha256": take["sha256"].lower(),
                               "url": "https://github.com/%s/%s/releases/download/%s/%s"
                                      % (gh.get("owner"), gh.get("repo"), tag, take["asset"])}
            done.append("%s %s from the verified download cache" % (row["id"], take["version"]))
        for name in row["superseded"]:
            os.remove(os.path.join(offline, name))
            done.append("removed superseded %s" % name)
    if any(r["take"] for r in rows):
        doc = {"schema": 1, "companions": [have[k] for k in sorted(have)]}
        with open(index + ".tmp", "w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(doc, indent=4) + "\n")
        os.replace(index + ".tmp", index)
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description="Refresh the Full-Offline companion payload from verified local copies")
    ap.add_argument("--apply", action="store_true", help="take newer verified copies and delete superseded zips")
    ap.add_argument("--cache", help="verified download folder (default: the installer's downloads folder)")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    rows = plan(args.root, args.cache)
    done = apply(rows, args.root) if args.apply else []
    if args.apply:
        rows = plan(args.root, args.cache)
    if args.json:
        print(json.dumps({"companions": [{k: v for k, v in r.items() if k not in ("take", "github")} for r in rows],
                          "applied": done}, indent=1))
    else:
        for r in rows:
            state = "stale" if r["stale"] else "current"
            print("%-14s offline %-9s cache %-9s %s%s" % (r["id"], r["offline"] or "-", r["cache"] or "-", state,
                                                     (" - superseded: " + ", ".join(r["superseded"])) if r["superseded"] else ""))
        for line in done:
            print("  " + line)
        if any(r["stale"] for r in rows) and not args.apply:
            print("a newer verified copy is on this machine: --apply takes it (or run TOOLS/Get-Companions.ps1 online)")
    return 1 if any(r["stale"] or r["superseded"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
