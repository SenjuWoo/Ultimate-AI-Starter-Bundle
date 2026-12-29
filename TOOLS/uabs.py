#!/usr/bin/env python3
"""One command for the bundle's own tools, from any project and any AI app.

    uabs                      what there is, one line each
    uabs <tool> [arguments]   run it (`uabs <tool> --help` for its options)
    uabs <script file name>   any other script of the bundle's TOOLS folder

`app_paths.py --fix` puts `uabs` and `eyeproof` on PATH. Before this, the shared
instructions named `TOOLS/lesson.py`, a path that exists only inside the bundle.
The exit code is the tool's own; 2 means the name is unknown, 3 that the tool is
not installed on this machine.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOWS = os.name == "nt"
TOOLS = {
    "task": ("task_state.py", "next ready PLAN.md task, project status, resume and handoff"),
    "map": ("project_map.py", "PROJECT-MAP.md: init | scan | check | stamp the structural map"),
    "route": ("task_route.py", "which skills and tools fit a request"),
    "inbox": ("repo_inbox.py", "open issues, pull requests, alerts and CI of a repository"),
    "reuse": ("verify_cache.py", "run -- <command>: skip a check that already passed on this exact tree"),
    "quality": ("quality_record.py", "init or check the QUALITY.md of a release"),
    "lesson": ("lesson.py", "drop <owner|project> --title ...: hand a finding to its owner"),
    "report": ("field_report.py", "<owner> --title ...: record a defect in a forge"),
    "upstream": ("upstream_watch.py", "newer versions of what the forges build on"),
    "lock": ("machine_lock.py", "run <gpu|cpu|screen> -- <command>: take turns on a shared resource across all sessions"),
    "prune": ("prune_backups.py", "<project>: keep the current version and one rollback"),
    "backup": ("release_backup.py", "[--apply]: keep the newest release archive of each of your repositories in one folder"),
    "paths": ("app_paths.py", "--fix: make installed apps and forges answer by name, with their skill in every AI app"),
    "owners": ("companion_registry.py", "--verify: every forge on this machine, its id, folder and installed skill"),
    "forges": ("companion_doctor.py", "run the installed forges' own health checks"),
    "mcp": ("Set-McpProfile.ps1", "-Auto -Path <project>: turn on the MCP servers a project needs"),
    "handshake": ("Test-McpHandshake.ps1", "start a configured MCP server and list its tools"),
    "engine": ("engine_run.py", "check|test|build|shot <project>: run the real Godot, Unity or Unreal, unattended"),
    "creative": ("free_game_tools.py", "free art, 3D, audio and video programs; --install <id>"),
    "assets": ("asset_hub.py", "share one original asset between projects, checked by hash"),
    "workspace": ("workspace_doctor.py", "<project>: stale folders, duplicates and ownership"),
    "page": ("presentation_check.py", "<project> --kind <kind>: check a mod page before upload"),
    "recent": ("recent_signal.py", "\"<topic>\": what people said lately on Hacker News, GitHub, YouTube, Reddit; no key"),
    "usage": ("usage_report.py", "where the tokens went, per app"),
    "codex-models": ("codex_models.py", "which model each Codex agent runs; --apply uses new GPT-6.3+ models"),
    "wait": ("Wait-External.ps1", "wait for a process or for the CI of one commit"),
    "alerts": ("Get-GitHubFlags.ps1", "open security alerts of a repository"),
    "install": ("Ensure-Tools.ps1", "find or install the bundle's command-line tools"),
    "doctor": ("Test-Installed-State.ps1", "check this machine's bundle install"),
}

# These work on the whole pack, so they run from its folder only. The installer copies
# every other tool, with what it imports, so it outlives the folder a ZIP was unpacked in.
NEEDS_PACK = {"mcp", "handshake", "install", "doctor"}


def folders():
    """Where the tools live: beside this file, then the checkout the install record names."""
    out = [HERE]
    try:
        with open(os.path.join(os.path.dirname(HERE), "install-state.json"), encoding="utf-8-sig") as handle:
            pack = json.load(handle).get("pack_root")
    except (OSError, ValueError, AttributeError):
        pack = None
    if isinstance(pack, str):
        out.append(os.path.join(pack, "TOOLS"))
    return out


def script_of(name):
    """The file a name stands for. Any script of the TOOLS folder answers to its own file name."""
    if name in TOOLS:
        return TOOLS[name][0]
    if os.path.basename(name) == name and name.endswith((".py", ".ps1")):
        return name
    return None


def locate(name):
    for folder in folders():
        path = os.path.join(folder, script_of(name))
        if os.path.isfile(path):
            return path
    return None


def command(path, args):
    if path.endswith(".py"):
        return [sys.executable, path, *args]
    shell = shutil.which("powershell") if WINDOWS else shutil.which("pwsh")
    return [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path, *args] if shell else None


def script_help(path):
    """A PowerShell script has no --help: print its header comment and its parameters."""
    with open(path, encoding="utf-8-sig") as handle:
        for line in handle:
            if line.startswith(("[CmdletBinding", "param")):
                break
            print(line.rstrip())
    sys.stdout.flush()
    argv = command(path, [])
    if not argv:
        return 3
    query = "Get-Command -Syntax -Name '%s'" % path.replace("'", "''")
    return subprocess.run(argv[:4] + ["-Command", query]).returncode


def usage():
    width = max(map(len, TOOLS))
    lines = ["uabs <tool> [arguments]   (uabs <tool> --help for its options)", ""]
    for name, (_, text) in TOOLS.items():
        lines.append("  %-*s  %s%s" % (width, name, text, "" if locate(name) else "  [not installed here]"))
    lines += ["", "Any other script in the bundle's TOOLS folder runs by its file name: uabs <name>.py|.ps1", "Also on PATH: eyeproof (measure a picture, video, 3D model or window instead of trusting a look)"]
    return "\n".join(lines)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help", "list"):
        print(usage())
        return 0
    name, rest = args[0], args[1:]
    if not script_of(name):
        print("uabs: no tool named '%s'\n\n%s" % (name, usage()), file=sys.stderr)
        return 2
    path = locate(name)
    if not path:
        print("uabs %s: %s is not beside this command and the bundle folder it was installed from is gone; "
              "run the bundle installer again." % (name, script_of(name)), file=sys.stderr)
        return 3
    if path.endswith(".ps1") and rest and rest[0] in ("-h", "--help"):
        return script_help(path)
    argv = command(path, rest)
    if not argv:
        print("uabs %s needs PowerShell, which is not on PATH." % name, file=sys.stderr)
        return 3
    try:
        # Windows PowerShell 5.1 under a PowerShell 7 parent would load the 7.x modules and lose Get-FileHash.
        env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"} if path.endswith(".ps1") else None
        return subprocess.run(argv, env=env).returncode
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
