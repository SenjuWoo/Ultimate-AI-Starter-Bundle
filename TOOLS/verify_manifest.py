"""Verify every file recorded in MANIFEST.json still hashes to the same bytes.

This repo sets `* -text` in .gitattributes so a checkout is byte-identical to
the released pack. That guarantee is what MANIFEST.json records, so it is worth
checking on every push rather than only at release time.
"""
import hashlib
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    manifest_path = os.path.join(ROOT, "MANIFEST.json")
    if not os.path.isfile(manifest_path):
        print("MANIFEST.json not found")
        return 1

    data = json.load(io.open(manifest_path, encoding="utf-8"))
    entries = data["files"] if isinstance(data, dict) and "files" in data else data

    missing, mismatch, verified = [], [], 0
    for entry in entries:
        rel = entry["path"]
        full = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            missing.append(rel)
            continue
        if sha256(full) != entry.get("sha256"):
            mismatch.append(rel)
        else:
            verified += 1

    print("verified=%d missing=%d mismatch=%d total=%d"
          % (verified, len(missing), len(mismatch), len(entries)))
    for rel in missing[:20]:
        print("  MISSING  %s" % rel)
    for rel in mismatch[:20]:
        print("  MISMATCH %s" % rel)
    if len(missing) > 20 or len(mismatch) > 20:
        print("  ... truncated")

    # The manifest describes git-tracked files only, so a new file that is not
    # added yet is left out of the manifest and of the release without a word
    # (8.53.6 shipped without GENERAL-5, 8.53.7 without four agents). A file
    # that is neither tracked nor ignored is that mistake waiting to ship.
    untracked = _untracked()
    for rel in untracked[:20]:
        print("  UNTRACKED %s" % rel)
    # The other direction: a tracked file the manifest does not record is left
    # out of the release zip (build_release uses MANIFEST as its allowlist).
    recorded = {e["path"] for e in entries}
    unrecorded = sorted(p for p in _tracked() if p not in recorded)
    for rel in unrecorded[:20]:
        print("  UNRECORDED %s" % rel)
    if missing or mismatch or untracked or unrecorded:
        print("\nMANIFEST.json does not describe this tree.")
        if untracked:
            print("Add the new files (git add) or ignore them, then regenerate:")
        print("  python TOOLS/generate_manifest.py")
        return 1
    return 0


def _tracked():
    """Tracked files the manifest must record; empty outside a git checkout."""
    import subprocess
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from generate_manifest import SKIP_TOP_DIRS, SKIP_NAMES, SKIP_DIRS
    except ImportError:
        SKIP_TOP_DIRS, SKIP_NAMES, SKIP_DIRS = {".github"}, set(), set()
    try:
        raw = subprocess.run(["git", "-C", ROOT, "-c", "safe.directory=" + ROOT, "ls-files", "-z"],
                             capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    out = []
    for p in raw.decode("utf-8").split("\0"):
        name = p.rsplit("/", 1)[-1]
        if not p or p == "MANIFEST.json" or p.split("/", 1)[0] in SKIP_TOP_DIRS:
            continue
        if name in SKIP_NAMES and name != "MANIFEST.json":
            continue
        # Same pruning generate_manifest applies while it walks.
        if any(part in SKIP_DIRS for part in p.split("/")[:-1]):
            continue
        if p.startswith("BUNDLED-TOOLS/offline/") and "/" in p[len("BUNDLED-TOOLS/offline/"):]:
            continue
        if not os.path.isfile(os.path.join(ROOT, p.replace("/", os.sep))):
            continue  # deleted in the working tree, not yet committed
        out.append(p)
    return out


def _untracked():
    """Files neither tracked nor ignored; empty outside a git checkout."""
    import subprocess
    try:
        raw = subprocess.run(["git", "-C", ROOT, "-c", "safe.directory=" + ROOT,
                              "ls-files", "-z", "--others", "--exclude-standard"],
                             capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return sorted(p for p in raw.decode("utf-8").split("\0") if p)


if __name__ == "__main__":
    sys.exit(main())
