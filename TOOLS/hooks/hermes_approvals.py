#!/usr/bin/env python3
"""Keep Hermes hook approvals in step with the bundle's hook scripts.

Hermes records the script mtime when a shell hook is approved. Every install
rewrites the bundle's hook scripts, so the recorded mtime goes stale and Hermes
warns "script modified since approval" on every run of that hook. Agents saw
that warning late (it rides on the hook's next fire, usually at the end of a
turn) and never acted on it: noise that cost tokens and looked like a defect.
Approvals for commands the config no longer lists linger the same way.

This pass touches only approvals whose command runs a script inside the
bundle's own hooks folder:

- an approval whose command is still configured gets the current mtime;
- an approval whose command is no longer configured is dropped.

Everything else in the allowlist (the operator's own hooks) is left byte-equal.

    hermes_approvals.py --refresh [--home <hermes-home>] [--hooks-dir <dir>]
    hermes_approvals.py --check   [--home <hermes-home>] [--hooks-dir <dir>]   exit 1 when stale
    hermes_approvals.py --selftest
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ALLOWLIST = "shell-hooks-allowlist.json"
_CMD_LINE = re.compile(r"""^\s*-?\s*command:\s*(?P<q>['"]?)(?P<cmd>.*?)(?P=q)\s*$""")


def default_home() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "hermes"


def default_hooks_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Ultimate-AI-Starter-Bundle" / "hooks"


def homes(root: Path) -> list[Path]:
    """The primary Hermes home plus every profile home that has a config."""
    found = [root] if (root / "config.yaml").is_file() else []
    prof = root / "profiles"
    if prof.is_dir():
        found += sorted(p for p in prof.iterdir() if (p / "config.yaml").is_file())
    return found


def configured_commands(cfg: Path) -> set[str]:
    out: set[str] = set()
    try:
        text = cfg.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        m = _CMD_LINE.match(line)
        if not m:
            continue
        cmd = m.group("cmd")
        if m.group("q") == "'":
            cmd = cmd.replace("''", "'")
        out.add(cmd)
    return out


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(p))


def script_of(command: str, hooks_dir: Path) -> Path | None:
    """The bundle hook script a command runs, or None when it is not ours."""
    try:
        parts = shlex.split(command, posix=False)
    except ValueError:
        return None
    base = _norm(str(hooks_dir))
    for part in parts:
        cand = part.strip('"').strip("'")
        if cand.lower().endswith(".py") and _norm(str(Path(cand).parent)) == base:
            return Path(cand)
    return None


def _stamp(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


def plan(home: Path, hooks_dir: Path) -> tuple[dict | None, list[str]]:
    """Return (new allowlist data or None when unchanged, findings)."""
    path = home / ALLOWLIST
    if not path.is_file():
        return None, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None, [f"{path}: not valid JSON, left alone"]
    if not isinstance(data, dict) or not isinstance(data.get("approvals"), list):
        return None, [f"{path}: unknown schema, left alone"]
    live = configured_commands(home / "config.yaml")
    kept, findings, changed = [], [], False
    for entry in data["approvals"]:
        cmd = entry.get("command") if isinstance(entry, dict) else None
        script = script_of(cmd, hooks_dir) if isinstance(cmd, str) else None
        if script is None:
            kept.append(entry)
            continue
        if cmd not in live:
            findings.append(f"{home.name}: dropped approval for unconfigured {script.name}")
            changed = True
            continue
        try:
            now = _stamp(script.stat().st_mtime)
        except OSError:
            kept.append(entry)
            continue
        if entry.get("script_mtime_at_approval") != now:
            entry = dict(entry, script_mtime_at_approval=now)
            findings.append(f"{home.name}: refreshed approval for {script.name}")
            changed = True
        kept.append(entry)
    if not changed:
        return None, findings
    return dict(data, approvals=kept), findings


def write(path: Path, data: dict) -> None:
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def run(root: Path, hooks_dir: Path, apply: bool) -> int:
    stale = 0
    for home in homes(root):
        new, findings = plan(home, hooks_dir)
        for f in findings:
            print(f)
        if new is not None:
            stale += 1
            if apply:
                write(home / ALLOWLIST, new)
    if not apply and stale:
        print(f"STALE: {stale} Hermes allowlist(s) need hermes_approvals.py --refresh")
        return 1
    print(f"Hermes hook approvals: {'refreshed ' + str(stale) if apply else 'current'}")
    return 0


def selftest() -> int:
    with tempfile.TemporaryDirectory() as t:
        base = Path(t)
        hooks = base / "bundle" / "hooks"
        hooks.mkdir(parents=True)
        gate = hooks / "gate.py"
        gate.write_text("x", encoding="utf-8")
        home = base / "hermes"
        home.mkdir()
        live = f'"python" "{gate}" --pre'
        gone = f'"other-python" "{gate}" --pre'
        mine = '"python" "C:/personal/hook.py"'
        (home / "config.yaml").write_text(
            "hooks:\n  pre_tool_call:\n    - command: '" + live.replace("'", "''") + "'\n"
            "    - command: '" + mine + "'\n", encoding="utf-8")
        allow = {"approvals": [
            {"event": "pre_tool_call", "command": live, "script_mtime_at_approval": "2000-01-01T00:00:00Z"},
            {"event": "pre_tool_call", "command": gone, "script_mtime_at_approval": "2000-01-01T00:00:00Z"},
            {"event": "pre_tool_call", "command": mine, "script_mtime_at_approval": "2000-01-01T00:00:00Z"}]}
        (home / ALLOWLIST).write_text(json.dumps(allow), encoding="utf-8")
        if run(home, hooks, apply=False) != 1:
            print("HERMES APPROVALS SELFTEST: FAIL - stale not detected"); return 1
        run(home, hooks, apply=True)
        got = json.loads((home / ALLOWLIST).read_text(encoding="utf-8"))["approvals"]
        cmds = [e["command"] for e in got]
        if gone in cmds or live not in cmds or mine not in cmds:
            print("HERMES APPROVALS SELFTEST: FAIL - wrong entries kept", cmds); return 1
        if next(e for e in got if e["command"] == mine)["script_mtime_at_approval"] != "2000-01-01T00:00:00Z":
            print("HERMES APPROVALS SELFTEST: FAIL - personal approval touched"); return 1
        if run(home, hooks, apply=False) != 0:
            print("HERMES APPROVALS SELFTEST: FAIL - not idempotent"); return 1
    print("HERMES APPROVALS SELFTEST: PASS")
    return 0


def main() -> int:
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    root = Path(args[args.index("--home") + 1]) if "--home" in args else default_home()
    hooks_dir = Path(args[args.index("--hooks-dir") + 1]) if "--hooks-dir" in args else default_hooks_dir()
    if "--refresh" in args:
        return run(root, hooks_dir, apply=True)
    if "--check" in args:
        return run(root, hooks_dir, apply=False)
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
