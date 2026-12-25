"""Build an MCP server from one commit, for a fix its package registry never got.

A catalog component with install "mcp-git-build" names a GitHub repository, a full
commit and the file the build produces. That commit is fetched, its locked
dependencies are installed without running their scripts, it is built, and the
result moves in one step to

    <state folder>/mcp-servers/<id>/<commit>/

A client then starts the local file: no download, no build and no registry on any
start. `npx github:owner/repo#commit` was measured against this and is not used:
it builds again on every start, and npm 12 refuses Git packages by default.

    python TOOLS/pinned_mcp.py godot-mcp     build it unless it is there; prints the file
    python TOOLS/pinned_mcp.py --due         the same for each one this PC can use
    python TOOLS/pinned_mcp.py --check       list them; exit 1 when a due one is missing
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
import uuid
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app_paths  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "BUNDLED-TOOLS" / "CATALOG.json"
KIND = "mcp-git-build"
STEP_LIMIT = 900


class BuildError(Exception):
    """One line for the person who reads the log."""


def components(catalog: Path = CATALOG) -> dict[str, dict]:
    rows = json.loads(Path(catalog).read_text(encoding="utf-8-sig"))["components"]
    return {row["id"]: row for row in rows if row.get("install") == KIND}


def relative_entry(row: dict) -> str:
    """Where the built file is, below the state folder. The commit is part of it."""
    commit, entry = str(row.get("source_commit") or ""), str(row.get("entry") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise BuildError("%s: source_commit must be a full 40 character commit, not %r" % (row.get("id"), commit))
    if not re.fullmatch(r"[\w-][\w.-]*(/[\w-][\w.-]*)*", entry):
        raise BuildError("%s: entry must be a path inside the repository, not %r" % (row.get("id"), entry))
    return "/".join(("mcp-servers", row["id"], commit, entry))


def built(row: dict, state: Path) -> Path | None:
    path = Path(state) / relative_entry(row)
    return path if path.is_file() else None


def source_url(row: dict) -> str:
    return "https://github.com/%s/%s" % (row["github"]["owner"], row["github"]["repo"])


def which(name: str) -> str | None:
    return shutil.which(name)


def user_env(name: str) -> str:
    """The variable new programs get: the installer may have set it a minute ago."""
    return app_paths.open_store().env(name)


def run(command: list[str], cwd: Path) -> None:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        done = subprocess.run(command, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=STEP_LIMIT, creationflags=flags)
    except (OSError, subprocess.SubprocessError) as exc:
        raise BuildError("%s could not run: %s" % (Path(command[0]).name, exc)) from exc
    if done.returncode:
        said = [line.strip() for line in (done.stderr + "\n" + done.stdout).splitlines() if line.strip()]
        raise BuildError("%s failed (exit %s): %s" % (
            Path(command[0]).name, done.returncode, " | ".join(said[:3])[:400] or "no message"))


def _remove(folder: Path) -> None:
    def again(function, path, _error):
        os.chmod(path, stat.S_IWRITE)   # Git marks its objects read-only
        function(path)
    if folder.exists():
        shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": again})


def build(row: dict, state: Path) -> Path:
    """The built file; made first when it is not there yet."""
    target = Path(state) / relative_entry(row)
    if target.is_file():
        return target
    tools = {name: which(name) for name in ("git", "node", "npm")}
    for name, path in tools.items():
        if not path:
            raise BuildError("%s: %s is not installed" % (row["id"], name))
    home = Path(state) / "mcp-servers" / row["id"]
    final, work = home / row["source_commit"], home / (".build-" + uuid.uuid4().hex[:8])
    work.mkdir(parents=True)
    git = [tools["git"], "-c", "core.longpaths=true", "-c", "core.autocrlf=false"]
    quiet = ["--ignore-scripts", "--no-audit", "--no-fund"]
    try:
        run(git + ["init", "-q"], work)
        # Git checks what it receives against the commit id: this is that commit or an error.
        run(git + ["fetch", "-q", "--depth", "1", source_url(row), row["source_commit"]], work)
        run(git + ["checkout", "-q", "--detach", row["source_commit"]], work)
        _remove(work / ".git")
        run([tools["npm"], "ci"] + quiet, work)
        run([tools["npm"], "run", "build"], work)
        run([tools["npm"], "prune", "--omit=dev"] + quiet, work)
        if not (work / row["entry"]).is_file():
            raise BuildError("%s: the build finished without %s" % (row["id"], row["entry"]))
        for attempt in range(5):
            try:
                os.replace(work, final)
                break
            except OSError as exc:
                if target.is_file():    # another run finished the same commit first
                    break
                if attempt == 4:
                    raise BuildError("%s: the finished build could not be moved into place: %s" % (row["id"], exc)) from exc
                time.sleep(1)           # a virus scanner still reads the new files
    finally:
        _remove(work)
    return target


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build MCP servers that are pinned to a commit")
    ap.add_argument("id", nargs="?", help="catalog component to build")
    ap.add_argument("--due", action="store_true", help="build each one whose program is installed here")
    ap.add_argument("--check", action="store_true", help="list them and change nothing; exit 1 when a due one is missing")
    ap.add_argument("--catalog", type=Path, default=CATALOG, help=argparse.SUPPRESS)
    ap.add_argument("--state-root", type=Path, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if [bool(args.id), args.due, args.check].count(True) != 1:
        ap.error("name one component, or use --due or --check")
    state = args.state_root or Path(app_paths.state_root())
    rows = components(args.catalog)
    if args.id and args.id not in rows:
        print("%s: not a component this tool builds (%s)" % (args.id, ", ".join(sorted(rows)) or "none"), file=sys.stderr)
        return 1
    failed = False
    for name, row in sorted(rows.items()):
        if args.id not in (None, name):
            continue
        needs = row.get("build_when_env")
        if not args.id and needs and not user_env(needs):
            print("%s: not needed, %s is not set" % (name, needs))
            continue
        try:
            path = built(row, state) if args.check else build(row, state)
        except BuildError as exc:
            print(exc, file=sys.stderr)
            failed = True
            continue
        print(path or "%s: not built" % name)
        failed = failed or path is None
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
