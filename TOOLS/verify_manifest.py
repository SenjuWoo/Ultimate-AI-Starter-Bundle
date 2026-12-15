"""Verify every file recorded in MANIFEST.json still hashes to the same bytes.

MANIFEST.json records the bytes a checkout holds: .gitattributes gives line
endings to git (text LF, .bat/.cmd CRLF) on every OS, so a clone, a CI runner
and the release archive agree. A file an editor rewrote with other line endings
is compared in its checkout form, as git compares it. Worth checking on every
push rather than only at release time.

Pass --staged to check the manifest and blobs that the next commit would record.
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_manifest import checkout_bytes, checkout_modes  # noqa: E402


def sha256(path, mode=None):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        if mode:
            h.update(checkout_bytes(fh.read(), mode))
            return h.hexdigest()
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _modes():
    """Checkout line-ending mode per tracked path (generate_manifest.checkout_modes)."""
    try:
        return checkout_modes(ROOT)
    except Exception:
        return {}


def main():
    manifest_path = os.path.join(ROOT, "MANIFEST.json")
    if not os.path.isfile(manifest_path):
        print("MANIFEST.json not found")
        return 1

    data = json.load(io.open(manifest_path, encoding="utf-8"))
    entries = data["files"] if isinstance(data, dict) and "files" in data else data

    missing, mismatch, verified = [], [], 0
    modes = _modes()
    for entry in entries:
        rel = entry["path"]
        full = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            missing.append(rel)
            continue
        if sha256(full, modes.get(rel)) != entry.get("sha256"):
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


def _shipped_index_path(path):
    from generate_manifest import SKIP_DIRS, SKIP_NAMES, SKIP_TOP_DIRS

    parts = path.split("/")
    if path == "MANIFEST.json" or parts[0] in SKIP_TOP_DIRS:
        return False
    if parts[-1] != "MANIFEST.json" and parts[-1] in SKIP_NAMES:
        return False
    if parts[:2] == ["BUNDLED-TOOLS", "offline"] and len(parts) > 3:
        return False  # extracted offline bundles are cache
    # The generator allows exactly this vendored dependency tree, including
    # directories inside it whose names would otherwise be pruned.
    vendored = ["_CANONICAL-SKILLS", "impeccable", "scripts", "node_modules"]
    directories = parts[:-1]
    return directories[:len(vendored)] == vendored or not (SKIP_DIRS & set(directories))


def _index_blobs(git):
    # Compare with an empty tree to list exactly the paths that will be committed.
    # ls-files --stage also lists intent-to-add entries as empty blobs.
    empty = subprocess.check_output(git + ["hash-object", "-t", "tree", "--stdin"],
                                    input=b"", timeout=30).strip().decode("ascii")
    raw = subprocess.check_output(git + ["diff", "--cached", "--raw", "--no-abbrev", "--no-renames",
                                         "--ita-invisible-in-index", "-z", empty, "--"], timeout=30)
    fields = iter(raw.rstrip(b"\0").split(b"\0")) if raw else iter(())
    for metadata, name in zip(fields, fields, strict=True):
        _, mode, _, oid, status = metadata.split()
        path = name.decode("utf-8")
        if status != b"A":
            raise ValueError("unmerged index entry: " + path)
        if mode != b"160000":  # a gitlink is a commit, not a packaged file
            yield path, oid


def _read_blob(stream, oid, sink):
    """Stream one object from a persistent Git process, without buffering the full pack."""
    header = stream.readline().split()
    if len(header) != 3 or header[:2] != [oid, b"blob"]:
        raise ValueError("cannot read index blob " + oid.decode("ascii"))
    size = int(header[2])
    remaining = size
    while remaining:
        chunk = stream.read(min(remaining, 1 << 20))
        if not chunk:
            raise ValueError("incomplete index blob " + oid.decode("ascii"))
        sink(chunk)
        remaining -= len(chunk)
    if stream.read(1) != b"\n":
        raise ValueError("invalid batch response for index blob " + oid.decode("ascii"))
    return size


def verify_staged(root):
    git = ["git", "--no-replace-objects", "-C", root, "-c", "safe.directory=" + root]
    try:
        index = dict(_index_blobs(git))
        manifest = index.pop("MANIFEST.json", None)
        if manifest is None:
            raise ValueError("MANIFEST.json is missing from the index")
        expected = {path for path in index if _shipped_index_path(path)}
        # Index blobs hold LF text; the manifest records the checkout form
        # (.bat/.cmd CRLF), so each blob passes through the same conversion.
        modes = _modes()
        crlf_paths = {path for path in expected if modes.get(path) == "crlf"}
        crlf_oids = {index[path] for path in crlf_paths}
        crlf_digests = {}
        oids = dict.fromkeys([manifest, *(oid for path, oid in index.items() if path in expected)])
        with tempfile.TemporaryFile() as requests:
            # Submit all OIDs without a pipe round trip per object. Only the
            # request list is spooled. Response payloads are still streamed.
            requests.write(b"\n".join(oids) + b"\n")
            requests.seek(0)
            with subprocess.Popen(git + ["cat-file", "--batch", "--buffer"], stdin=requests,
                                  stdout=subprocess.PIPE) as blobs:
                manifest_bytes = io.BytesIO()
                _read_blob(blobs.stdout, manifest, manifest_bytes.write)
                data = json.loads(manifest_bytes.getvalue())
                entries = data.get("files") if isinstance(data, dict) else data
                if not isinstance(entries, list):
                    raise ValueError("staged MANIFEST.json must contain a list of files")
                digests = {manifest: (manifest_bytes.tell(), hashlib.sha256(manifest_bytes.getvalue()).hexdigest())}
                for oid in list(oids)[1:]:
                    if oid in crlf_oids:
                        blob = io.BytesIO()
                        _read_blob(blobs.stdout, oid, blob.write)
                        data = blob.getvalue()
                        digests[oid] = (len(data), hashlib.sha256(data).hexdigest())
                        data = checkout_bytes(data, "crlf")
                        crlf_digests[oid] = (len(data), hashlib.sha256(data).hexdigest())
                        continue
                    digest = hashlib.sha256()
                    size = _read_blob(blobs.stdout, oid, digest.update)
                    digests[oid] = (size, digest.hexdigest())
        if blobs.returncode:
            raise ValueError("git cat-file failed while reading the index")
        recorded = set()
        missing, mismatch = [], []
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                raise ValueError("staged MANIFEST.json contains a malformed entry")
            path = entry["path"]
            if path in recorded:
                raise ValueError("duplicate staged manifest entry: " + path)
            recorded.add(path)
            if path not in expected:
                missing.append(path)
            elif (crlf_digests if path in crlf_paths else digests)[index[path]] != (entry.get("size"), entry.get("sha256")):
                mismatch.append(path)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Unable to verify staged manifest: {exc}")
        return 1

    unrecorded = sorted(expected - recorded)
    print("staged verified=%d missing=%d mismatch=%d unrecorded=%d total=%d"
          % (len(entries) - len(missing) - len(mismatch), len(missing), len(mismatch),
             len(unrecorded), len(entries)))
    for label, paths in (("MISSING", missing), ("MISMATCH", mismatch), ("UNRECORDED", unrecorded)):
        for path in paths[:20]:
            print(f"  {label}  {path}")
    return int(bool(missing or mismatch or unrecorded))


if __name__ == "__main__":
    if sys.argv[1:] == ["--staged"]:
        sys.stdout.reconfigure(errors="backslashreplace")
        sys.exit(verify_staged(ROOT))
    sys.exit(main())
