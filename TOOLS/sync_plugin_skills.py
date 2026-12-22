"""Keep the vendored Superpowers plugin serving the bundle's own skill text.

Where an app installs the plugin natively, the installer removes the matching
copied skills, so the plugin's files are the ones the model reads. Two texts for
one skill meant every bundle fix was invisible there. `_CANONICAL-SKILLS` is the
source; the plugin's `skills/<name>` is a mirror of it.

    python TOOLS/sync_plugin_skills.py            write the mirror
    python TOOLS/sync_plugin_skills.py --check    exit 1 and name what differs
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tree(folder: Path) -> dict[str, bytes]:
    """Relative path -> bytes, line endings aside (git may check text out either way)."""
    return {p.relative_to(folder).as_posix(): p.read_bytes().replace(b"\r\n", b"\n")
            for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def pairs(root: Path) -> list[tuple[Path, Path]]:
    plugin = root / "BUNDLED-TOOLS" / "plugins" / "superpowers" / "skills"
    canonical = root / "_CANONICAL-SKILLS"
    return [(canonical / d.name, d) for d in sorted(plugin.iterdir())
            if d.is_dir() and (canonical / d.name / "SKILL.md").is_file()]


def differences(root: Path) -> list[str]:
    out = []
    for source, mirror in pairs(root):
        want, have = tree(source), tree(mirror)
        out += [f"{mirror.name}/{rel}" for rel in sorted(want.keys() | have.keys()) if want.get(rel) != have.get(rel)]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="report only")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    changed = differences(args.root)
    if args.check:
        for rel in changed:
            print("differs:", rel)
        print("plugin skills: " + (f"{len(changed)} file(s) differ; run TOOLS/sync_plugin_skills.py" if changed
                                   else f"{len(pairs(args.root))} skills match"))
        return 1 if changed else 0
    for name in sorted({rel.split("/", 1)[0] for rel in changed}):
        source = args.root / "_CANONICAL-SKILLS" / name
        mirror = args.root / "BUNDLED-TOOLS" / "plugins" / "superpowers" / "skills" / name
        shutil.rmtree(mirror)
        shutil.copytree(source, mirror, ignore=shutil.ignore_patterns("__pycache__"))
    print(f"plugin skills: {len(changed)} file(s) updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
