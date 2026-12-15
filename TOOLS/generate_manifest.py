"""Regenerate MANIFEST.json (path, size, sha256) for the whole pack.

Excludes the manifest itself so the file cannot try to hash its own output.

    python generate_manifest.py <pack-root>
"""
import hashlib
import io
import json
import os
import sys

# 'dist' holds the release zips TOOLS/Build-Release.ps1 writes. Recording
# them here makes MANIFEST describe a tree that only exists on the machine
# that built them, so a fresh clone fails verification with MISSING dist/...
SKIP_DIRS = {'.git', '.worktrees', '__pycache__', 'node_modules', 'cache', 'dist', 'artifacts', '.venv', 'venv', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.tox', '.nox', 'htmlcov', '.grok', '.codex', '.serena'}
SKIP_NAMES = {'MANIFEST.json', '.git', '.coverage', 'coverage.xml', '.DS_Store',
              # Written by TESTS/evidence-scenarios/check_fixtures.py when it
              # proves scenario C still fails. Output of a fixture, not content.
              'app.log', 'config.MAINTAINER.yaml'}

# Machine caches and recovery exports never belong to the public payload.
# Prune them before walking, rather than visiting every file just to reject it.
SKIP_DIRS.update({'.uabs-cache', 'LOCAL-ONLY', 'PRIVATE-TWEAKS'})

# Repository plumbing at the ROOT only: CI workflows never ship in a release, and
# recording them made every Dependabot action bump fail the manifest check (so
# none could auto-merge). A vendored package's own .github folder still counts.
SKIP_TOP_DIRS = {'.github'}


def checkout_modes(root):
    """Path -> 'lf' or 'crlf' for each tracked text file whose line endings git owns.

    .gitattributes gives line endings to git: a clone on any OS checks text out
    with LF and .bat/.cmd with CRLF. The manifest records those checkout bytes,
    not whatever line endings an editor last wrote, so a clone, a CI runner and
    the release archive all verify. A path git stores as it is (binary, -text)
    is absent and hashed raw. Outside a git checkout (an extracted release) the
    files are the checkout bytes already and the map is empty.
    """
    import subprocess
    try:
        raw = subprocess.run(
            ['git', '-C', root, '-c', 'safe.directory=' + os.path.abspath(root),
             'ls-files', '--eol', '-z'],
            capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return {}
    modes = {}
    for record in raw.split(b'\0'):
        head, sep, name = record.partition(b'\t')
        if not sep:
            continue
        fields = head.decode('ascii', 'replace').split()
        if len(fields) < 3 or fields[0] not in ('i/lf', 'i/none'):
            continue  # binary, or stored with CR bytes git does not convert
        attr = ' '.join(fields[2:])
        if '-text' in attr or not ('eol=' in attr or 'text' in attr):
            continue
        modes[name.decode('utf-8')] = 'crlf' if 'eol=crlf' in attr else 'lf'
    return modes


def checkout_bytes(data, mode):
    """The bytes git checks out for content `data` under `mode` (None: as is)."""
    if not mode:
        return data
    flat = data.replace(b'\r\n', b'\n')
    return flat.replace(b'\n', b'\r\n') if mode == 'crlf' else flat


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    # Only describe git-tracked files. Walking the raw filesystem pins
    # personal/scratch files into MANIFEST, and a fresh clone then fails
    # verification with MISSING for files it never had.
    #
    # -z, and NOT text mode. Plain `git ls-files` OCTAL-QUOTES any path with a
    # non-ASCII byte -- an em dash or an emoji comes back as
    #   "0-NATIVE-REASONING/AIO-INSTRUCTION \342\200\224 Compact.md"
    # quotes and all -- while os.walk yields the real name. The two never
    # matched, so those files were dropped from the manifest without a word.
    # Twelve tracked files were shipping unverified this way, and
    # verify_manifest.py could not see it: it checks that everything RECORDED
    # exists, never that everything that exists is recorded.
    import subprocess
    raw = subprocess.run(
        ['git', '-C', root, '-c', 'safe.directory=' + os.path.abspath(root),
         'ls-files', '-z'],
        capture_output=True, check=True).stdout
    tracked = set(p for p in raw.decode('utf-8').split('\0') if p)
    modes = checkout_modes(root)
    rows = []
    total = 0
    for dp, dirs, fs in os.walk(root):
        vendored_nm = '_CANONICAL-SKILLS/impeccable/scripts/node_modules'
        _rel_now = os.path.relpath(dp, root).replace('\\', '/')
        def _keep(d):
            if d not in SKIP_DIRS:
                return True
            child = d if _rel_now == '.' else _rel_now + '/' + d
            # One vendored runtime tree: impeccable detect's pinned parser deps
            # (see _CANONICAL-SKILLS/impeccable/scripts/package.json). Every
            # other node_modules stays excluded as developer state.
            return child == vendored_nm or child.startswith(vendored_nm + '/') or _rel_now == vendored_nm or _rel_now.startswith(vendored_nm + '/')
        dirs[:] = [d for d in dirs if _keep(d)]
        rel_dir = os.path.relpath(dp, root).replace('\\', '/')
        if rel_dir == '.':
            dirs[:] = [d for d in dirs if d not in SKIP_TOP_DIRS]
        # Offline assets are the zip/whl files in this folder. Extracted
        # copies (same name, no extension) are local cache.
        if rel_dir == 'BUNDLED-TOOLS/offline':
            dirs[:] = []
        for f in sorted(fs):
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, root).replace('\\', '/')
            # MANIFEST.json is skipped only at the ROOT -- that is the file
            # being written, and it cannot hash its own output. Matching the
            # bare name anywhere also excluded the vendored Forge manifest at
            # BUNDLED-TOOLS/skyrim-forge/MANIFEST.json, a tracked file that
            # then shipped unverified.
            if f == 'MANIFEST.json':
                if rel == 'MANIFEST.json':
                    continue
            elif f in SKIP_NAMES:
                continue
            if rel not in tracked:
                continue  # ponytail: untracked personal files are invisible to the pack
            data = checkout_bytes(open(p, 'rb').read(), modes.get(rel))
            total += len(data)
            rows.append({'path': rel,
                         'size': len(data),
                         'sha256': hashlib.sha256(data).hexdigest()})
    rows.sort(key=lambda r: r['path'])
    out = os.path.join(root, 'MANIFEST.json')
    # LF, as git checks it out (.gitattributes); newline='' keeps Windows text
    # mode from writing CRLF.
    io.open(out, 'w', encoding='utf-8', newline='').write(json.dumps(rows, indent=1) + '\n')
    print('%d files, %.1f MB -> %s' % (len(rows), total / 1048576, out))


if __name__ == '__main__':
    main()
