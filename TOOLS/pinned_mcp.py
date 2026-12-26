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
    python TOOLS/pinned_mcp.py --toolbox     write the toolbox's copy of the server list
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
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app_paths  # noqa: E402
from engine_run import kill_tree, let_go, start, which  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "BUNDLED-TOOLS" / "CATALOG.json"
PROFILES = ROOT / "BUNDLED-TOOLS" / "PROFILES.json"
TOOLBOX = "toolbox-profiles.json"
KIND = "mcp-git-build"
STEP_LIMIT = 900
DAY = 24 * 60 * 60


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
    parts = entry.split("/")
    if not parts or any(part in ("", ".", "..") or not re.fullmatch(r"[\w.-]+", part) for part in parts):
        raise BuildError("%s: entry must be a path inside the repository, not %r" % (row.get("id"), entry))
    return "/".join(("mcp-servers", row["id"], commit, entry))


def built(row: dict, state: Path) -> Path | None:
    path = Path(state) / relative_entry(row)
    return path if path.is_file() else None


def source_url(row: dict) -> str:
    return "https://github.com/%s/%s" % (row["github"]["owner"], row["github"]["repo"])


def user_env(name: str) -> str:
    """The variable new programs get: the installer may have set it a minute ago."""
    return app_paths.open_store().env(name)


def build_env() -> dict[str, str]:
    """The user's environment without what would point Git at another repository or make npm
    leave the build tools out."""
    env = {name: value for name, value in os.environ.items() if not name.upper().startswith("GIT_") and name.upper() != "NODE_ENV"}
    return dict(env, GIT_TERMINAL_PROMPT="0", NoDefaultCurrentDirectoryInExePath="1")


def run(command: list[str], cwd: Path, limit: float = STEP_LIMIT) -> None:
    name = Path(command[0]).name
    # A file, not a pipe: a program that a stopped step left running would keep a pipe open.
    with tempfile.TemporaryFile() as said:
        try:
            process = start(command, cwd=str(cwd), env=build_env(), stdin=subprocess.DEVNULL, stdout=said,
                            stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except OSError as exc:
            raise BuildError("%s could not run: %s" % (name, exc)) from exc
        try:
            code = process.wait(timeout=limit)
        except BaseException as exc:
            kill_tree(process)
            process.wait()
            if isinstance(exc, subprocess.TimeoutExpired):
                raise BuildError("%s took longer than %d seconds and was stopped" % (name, limit)) from exc
            raise
        let_go(process)
        if code:
            said.seek(0)
            lines = [line.strip() for line in said.read().decode("utf-8", "replace").splitlines() if line.strip()]
            raise BuildError("%s failed (exit %s): %s" % (name, code, " | ".join(lines[:3])[:400] or "no message"))


def _remove(folder: Path) -> None:
    """Delete one of this tool's own folders. What a scanner still holds goes a day later."""
    def again(function, path, _error):
        os.chmod(path, stat.S_IWRITE)   # Git marks its objects read-only
        function(path)
    try:
        if folder.exists():
            shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": again})
    except OSError:
        pass


def build(row: dict, state: Path) -> Path:
    """The built file; made first when it is not there yet."""
    target = Path(state) / relative_entry(row)
    if target.is_file():
        return target
    try:
        return _build(row, Path(state), target)
    except OSError as exc:
        raise BuildError("%s: %s" % (row["id"], exc)) from exc


def _build(row: dict, state: Path, target: Path) -> Path:
    builder = str(row.get("builder") or "npm")
    if builder == "uv-venv":
        needed = ("git", "uv")
    elif builder == "npm":
        needed = ("git", "node", "npm")
    else:
        raise BuildError("%s: unknown builder %r" % (row.get("id"), builder))
    tools = {name: which(name) for name in needed}
    for name, path in tools.items():
        if not path:
            raise BuildError("%s: %s is not installed" % (row["id"], name))
    home = state / "mcp-servers" / row["id"]
    final, work = home / row["source_commit"], home / (".build-" + uuid.uuid4().hex[:8])
    for left in home.glob(".build-*"):      # by a run that was killed
        if time.time() - left.stat().st_mtime > DAY:
            _remove(left)
    work.mkdir(parents=True)
    git = [tools["git"], "-c", "core.longpaths=true", "-c", "core.autocrlf=false",
           "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=60"]
    quiet = ["--ignore-scripts", "--no-audit", "--no-fund"]
    try:
        run(git + ["init", "-q"], work)
        # Git checks what it receives against the commit id: this is that commit or an error.
        run(git + ["fetch", "-q", "--depth", "1", source_url(row), row["source_commit"]], work)
        run(git + ["checkout", "-q", "--detach", row["source_commit"]], work)
        _remove(work / ".git")
        if builder == "uv-venv":
            base_py = user_env("UABS_PYTHON") or sys.executable
            venv_dir = work / ".venv"
            venv_cmd = [tools["uv"], "venv", str(venv_dir), "--python", base_py]
            if Path(base_py).is_file():
                venv_cmd.append("--no-python-downloads")
            run(venv_cmd, work)
            pkg = str(row.get("package_name") or row["id"])
            py_exe = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            run([tools["uv"], "pip", "install", "--python", str(py_exe), "--only-binary", ":all:", "--no-binary", pkg, str(work)], work)
        else:
            run([tools["npm"], "ci", "--include=dev"] + quiet, work)
            run([tools["npm"], "run", "build"], work)
            run([tools["npm"], "prune", "--omit=dev"] + quiet, work)
        if not (work / row["entry"]).is_file():
            raise BuildError("%s: the build finished without %s" % (row["id"], row["entry"]))
        for attempt in range(5):
            try:
                if final.exists() and not target.is_file():     # damaged: out of the way first
                    broken = work.with_name(work.name + "-broken")
                    os.replace(final, broken)
                    _remove(broken)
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


def write_toolbox(state: Path, catalog: Path = CATALOG, profiles: Path = PROFILES) -> list[str]:
    """The server list the on-demand toolbox reads, and the ids whose build is missing.

    Such a server keeps the row it had while that one can start; without one, its note says
    what to run."""
    state = Path(state)
    dest = state / TOOLBOX
    missing = {name for name, row in components(catalog).items() if not built(row, state)}
    data = json.loads(Path(profiles).read_text(encoding="utf-8-sig"))
    before = {}
    if missing:
        try:
            rows = json.loads(dest.read_text(encoding="utf-8-sig"))["profiles"]
            before = {server["id"]: server for profile in rows for server in profile["servers"]}
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def starts(server: dict) -> bool:
        parts = [re.split(r"[\\/]mcp-servers[\\/]", str(arg), maxsplit=1) for arg in [server.get("command")] + list(server.get("args") or []) if arg]
        return all((state / "mcp-servers" / part[1]).is_file() for part in parts if len(part) == 2)

    waiting = []
    for profile in data["profiles"]:
        for at, server in enumerate(profile["servers"]):
            if server.get("catalog_component") not in missing:
                continue
            waiting.append(server["id"])
            was = before.get(server["id"])
            if was and starts(was):
                profile["servers"][at] = was
            else:
                server["note"] = "%s (not built yet: uabs pinned_mcp.py %s)" % (server.get("note") or server["id"], server["catalog_component"])
    state.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + "." + uuid.uuid4().hex[:8])
    try:
        if waiting:
            part.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(profiles, part)
        os.replace(part, dest)
    finally:
        part.unlink(missing_ok=True)
    return waiting


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser(description="Build MCP servers that are pinned to a commit")
    ap.add_argument("id", nargs="?", help="catalog component to build")
    ap.add_argument("--due", action="store_true", help="build each one whose program is installed here")
    ap.add_argument("--check", action="store_true", help="list them and change nothing; exit 1 when a due one is missing")
    ap.add_argument("--toolbox", action="store_true", help="write the toolbox's copy of the server list")
    ap.add_argument("--catalog", type=Path, default=CATALOG, help=argparse.SUPPRESS)
    ap.add_argument("--profiles", type=Path, default=PROFILES, help=argparse.SUPPRESS)
    ap.add_argument("--state-root", type=Path, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if [bool(args.id), args.due, args.check, args.toolbox].count(True) != 1:
        ap.error("name one component, or use --due, --check or --toolbox")
    state = args.state_root or Path(app_paths.state_root())
    if args.toolbox:
        try:
            waiting = write_toolbox(state, args.catalog, args.profiles)
        except (OSError, ValueError, BuildError) as exc:
            print("the toolbox's server list was not written: %s" % exc, file=sys.stderr)
            return 1
        print("%s%s" % (state / TOOLBOX, " (not built: %s)" % ", ".join(waiting) if waiting else ""))
        return 0
    rows = components(args.catalog)
    if args.id and args.id not in rows:
        print("%s: not a component this tool builds (%s)" % (args.id, ", ".join(sorted(rows)) or "none"), file=sys.stderr)
        return 1
    failed = False
    for name, row in sorted(rows.items()):
        if args.id not in (None, name):
            continue
        if args.id is None and row.get("opt_in") is True:
            print("%s: opt-in (build with uabs pinned_mcp.py %s)" % (name, name))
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
    if not args.check and (state / TOOLBOX).is_file():
        try:
            write_toolbox(state, args.catalog, args.profiles)
        except (OSError, ValueError, BuildError) as exc:
            print("the toolbox's server list was not refreshed: %s" % exc, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
