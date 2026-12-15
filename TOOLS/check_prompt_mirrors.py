"""Report drift between the bundle's public prompts and the private paste mirror.

The private mirror (PRIVATE-*.txt, PRIVATE-AIO-INSTRUCTION.txt and the MOB set)
is regenerated from the bundle by the owner's sync_private_prompts.py. This
check runs that script's --check mode and prints file names only, never any
private text, so divergence is caught without copying private wording into
public output.

    python TOOLS/check_prompt_mirrors.py [--private <folder>]

Exit 0 when the mirror is current or absent, 1 on drift, 2 on a bad path.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_private(explicit: str | None = None) -> Path | None:
    """Explicit path, then UABS_PRIVATE_PROMPTS, else the sibling folder."""
    if explicit:
        candidates = [Path(explicit)]
    elif os.environ.get("UABS_PRIVATE_PROMPTS"):
        candidates = [Path(os.environ["UABS_PRIVATE_PROMPTS"])]
    else:
        candidates = [ROOT.parent.parent / "Ai private", ROOT.parent / "Ai private"]
    for path in candidates:
        if (path / "sync_private_prompts.py").is_file():
            return path
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--private", help="folder holding sync_private_prompts.py")
    args = parser.parse_args(argv)
    folder = find_private(args.private)
    if folder is None:
        if args.private or os.environ.get("UABS_PRIVATE_PROMPTS"):
            print("prompt mirrors: private prompts folder not found")
            return 2
        print("prompt mirrors: SKIPPED (private prompts folder not present)")
        return 0
    proc = subprocess.run(
        [sys.executable, "sync_private_prompts.py", "--check", "--bundle", str(ROOT)],
        cwd=str(folder), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=180,
    )
    # Only file names and the summary leave this tool: the sync script prints no
    # prompt contents today, and this filter keeps a future change to it from
    # leaking private wording into public logs.
    for line in (proc.stdout or "").splitlines():
        if line.startswith(("DRIFT ", "NOTE ")) or line.endswith("files differ from the bundle"):
            print("prompt mirrors: " + line)
        elif line.startswith("STALE "):
            # A private-only prompt still carries retired wording: name the file, not the wording.
            print("prompt mirrors: " + line.split(":", 1)[0])
    if proc.returncode != 0:
        print("prompt mirrors: drift or rule mismatch (exit %d)" % proc.returncode)
        return 1
    print("prompt mirrors: current")
    return 0


if __name__ == "__main__":
    sys.exit(main())
