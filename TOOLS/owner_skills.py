#!/usr/bin/env python3
"""Give every AI app the skill each installed forge ships.

A forge keeps its skill in its own repository (`skills/<name>/SKILL.md`). Until now each forge's installer
copied it, so a forge that was never installed that way was a tool no app had heard of: Minecraft Forge had a
skill and no copy anywhere, and nothing said so.

    python TOOLS/owner_skills.py            what is installed, stale or missing, per app
    python TOOLS/owner_skills.py --fix      copy what is missing, update what is stale

`uabs paths --fix` and the installer run the second form; `uabs owners --verify` shows the first.

Hosts: `~/.claude/skills`, `~/.agents/skills` (Codex, Grok, Kimi and Antigravity read it) and the default Hermes
skills folder, each only when the app is there. A copy is replaced only when it is ours: this tool wrote it, or every
file in it is a version the forge's own Git history knows. Anything else is somebody's edit and stays, with a line that
says so. Nothing is ever written into a forge.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

LEDGER = "owner-skills.json"
SKIP_DIRS = {"__pycache__", ".git"}
PENDING = {"missing", "stale", "double"}
WORDS = {"current": "installed", "missing": "missing", "stale": "older version", "edited": "has local edits, kept",
         "linked": "linked", "double": "listed twice in Codex"}


def _run_git(root, *args, data=None):
    try:
        done = subprocess.run(["git", "--no-optional-locks", "-c", "safe.directory=*", "-C", root, *args],
                              input=data, capture_output=True, timeout=60,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def is_link(path):
    return os.path.islink(path) or bool(getattr(os.path, "isjunction", lambda p: False)(path))


def read_files(root):
    """{relative path: bytes} of a skill folder; a link inside it is a reason to stay away."""
    out = {}
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in dirs + files:
            if is_link(os.path.join(folder, name)):
                raise OSError("link inside %s" % root)
        for name in files:
            path = os.path.join(folder, name)
            with open(path, "rb") as fh:
                out[os.path.relpath(path, root).replace("\\", "/")] = fh.read()
    return out


def _lf(data):
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")


def digest(files):
    """Line endings are the checkout's business, not a difference between two copies."""
    total = hashlib.sha256()
    for rel in sorted(files):
        total.update(("%s\0%s\n" % (rel, hashlib.sha256(_lf(files[rel])).hexdigest())).encode())
    return total.hexdigest()


def known_to_repository(files, root):
    """True when the forge's own history holds every one of these files."""
    wanted = {}
    for rel, data in files.items():
        lf = _lf(data)
        wanted[rel] = {hashlib.sha1(b"blob %d\0" % len(v) + v).hexdigest()
                       for v in (data, lf, lf.replace(b"\n", b"\r\n"))}
    ask = sorted(set().union(*wanted.values())) if wanted else []
    answer = _run_git(root, "cat-file", "--batch-check", data=("\n".join(ask) + "\n").encode()) if ask else None
    if answer is None:
        return False
    found = {line.split()[0] for line in answer.splitlines() if " blob " in line}
    return all(shas & found for shas in wanted.values())


def _key(text):
    return "".join(ch for ch in text.lower() if ch.isalnum())


def owner_skill(cid, root, repo=""):
    """(name, folder) of the skill a forge ships under its own name, or None.

    A forge with a whole set (Roblox, Skyrim) has its own installer, and a third-party skill that happens to lie in a
    forge's `skills` folder is not the forge's to hand out."""
    base = os.path.join(root, "skills")
    own = {_key(cid), _key(repo.rstrip("/").split("/")[-1])}
    try:
        names = sorted(n for n in os.listdir(base)
                       if _key(n) in own and os.path.isfile(os.path.join(base, n, "SKILL.md")))
    except OSError:
        return None
    if not names:
        return None
    name = names[0]
    try:
        with open(os.path.join(base, name, "SKILL.md"), encoding="utf-8-sig") as fh:
            head = fh.read(4000)
    except (OSError, UnicodeDecodeError):
        return None
    declared = re.search(r"(?m)^name:\s*[\"']?([A-Za-z0-9_-]+)", head)
    return (name, os.path.join(base, name)) if declared and declared.group(1) == name else None


def hosts(home=None, hermes=None):
    """{app: skills folder} for the apps on this machine."""
    home = home or os.path.expanduser("~")
    out = {}
    if os.path.isdir(os.path.join(home, ".claude")):
        out["claude"] = os.path.join(home, ".claude", "skills")
    if any(os.path.isdir(os.path.join(home, d)) for d in (".agents", ".codex", ".grok", ".kimi-code", ".gemini")):
        out["agents"] = os.path.join(home, ".agents", "skills")
    if hermes is None:
        hermes = os.environ.get("HERMES_HOME") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "hermes")
    if hermes and os.path.isdir(os.path.join(hermes, "skills")):
        out["hermes"] = os.path.join(hermes, "skills")
    return out


def _ledger_path(state):
    return os.path.join(state, LEDGER)


def load_ledger(state):
    try:
        with open(_ledger_path(state), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def survey(statuses, targets, state, codex=None):
    """One row per forge skill and app. `statuses` is companion_registry.status()."""
    ledger, rows = load_ledger(state), []
    for cid, row in sorted(statuses.items()):
        root = row.get("source_path") or row.get("path")
        found = owner_skill(cid, root, row.get("repo") or "") if root else None
        if not found:
            continue
        name, source = found
        try:
            wanted = digest(read_files(source))
        except OSError:
            continue
        dirty = _run_git(root, "status", "--porcelain", "--", "skills/" + name)
        base = {"owner": cid, "skill": name, "source": source, "root": root, "digest": wanted,
                "uncommitted": bool(dirty and dirty.strip())}
        for host, folder in targets.items():
            path = os.path.join(folder, name)
            if is_link(path):
                verdict = "linked"
            elif not os.path.isdir(path):
                verdict = "missing"
            else:
                verdict = _judge(path, wanted, ledger.get(host, {}).get(name), root)
            rows.append(dict(base, host=host, path=path, state=verdict))
        # Codex reads ~/.agents/skills too and lists a skill found in both folders twice.
        twin = os.path.join(codex, name) if codex and "agents" in targets else None
        if twin and os.path.isdir(twin) and not is_link(twin):
            mine = _judge(twin, wanted, ledger.get("codex", {}).get(name), root)
            rows.append(dict(base, host="codex", path=twin, state="edited" if mine == "edited" else "double"))
    return rows


def _judge(path, wanted, recorded, root):
    try:
        files = read_files(path)
    except OSError:
        return "edited"
    have = digest(files)
    if have == wanted:
        return "current"
    return "stale" if have == recorded or known_to_repository(files, root) else "edited"


def _swap(source, path):
    """Build the new copy beside the skills folder, then exchange it, so no app reads half a skill."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    token = uuid.uuid4().hex[:8]
    fresh = os.path.join(os.path.dirname(folder), ".uabs-skill-new-" + token)
    old = os.path.join(os.path.dirname(folder), ".uabs-skill-old-" + token)
    try:
        shutil.copytree(source, fresh, ignore=shutil.ignore_patterns(*SKIP_DIRS))
        if os.path.isdir(path):
            os.replace(path, old)
        try:
            os.replace(fresh, path)
        except OSError:
            if os.path.isdir(old):
                os.replace(old, path)
            raise
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)


def fix(rows, state):
    """Apply the pending rows. Returns the lines to print; a failure is a line, not an exception."""
    ledger, lines = load_ledger(state), []
    # The second Codex copy goes last, and only when the shared one is really there.
    for row in sorted(rows, key=lambda r: r["state"] == "double"):
        if row["state"] not in PENDING:
            continue
        label = "%s in %s" % (row["skill"], row["host"])
        if row["uncommitted"]:
            lines.append("%s: waiting, the forge has uncommitted changes in this skill" % label)
            continue
        try:
            if row["state"] == "double":
                if not any(r["host"] == "agents" and r["skill"] == row["skill"] and r["state"] in ("current", "linked")
                           for r in rows):
                    lines.append("%s: kept, there is no good copy in ~/.agents/skills yet" % label)
                    continue
                shutil.rmtree(row["path"])
                lines.append("%s: removed, Codex reads the copy in ~/.agents/skills" % label)
            else:
                _swap(row["source"], row["path"])
                ledger.setdefault(row["host"], {})[row["skill"]] = row["digest"]
                lines.append("%s: %s" % (label, "added" if row["state"] == "missing" else "updated"))
            row["state"] = "current"
        except OSError as exc:
            lines.append("%s: FAILED, %s" % (label, exc))
    os.makedirs(state, exist_ok=True)
    temp = _ledger_path(state) + ".new"
    with open(temp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(ledger, fh, indent=1, sort_keys=True)
    os.replace(temp, _ledger_path(state))
    return lines


def summary(rows):
    """{owner: "skill installed in claude, agents; missing in hermes"} for `uabs owners --verify`."""
    out = {}
    for owner in sorted({r["owner"] for r in rows}):
        mine = [r for r in rows if r["owner"] == owner]
        parts = []
        for state in ("current", "linked", "stale", "missing", "edited", "double"):
            where = [r["host"] for r in mine if r["state"] == state]
            if where:
                parts.append("%s: %s" % (WORDS[state], ", ".join(where)))
        out[owner] = "%s (%s)" % (mine[0]["skill"], "; ".join(parts))
    return out


def machine_rows(statuses=None, home=None):
    """The rows for this machine, with the registry read only when the caller has not done it."""
    if statuses is None:
        import companion_registry
        statuses = companion_registry.status(companion_registry.roots())
    codex = os.path.join(os.environ.get("CODEX_HOME") or os.path.join(home or os.path.expanduser("~"), ".codex"), "skills")
    try:
        import app_paths
        state = app_paths.state_root()
    except ImportError:  # the installed copy in <state>/tools travels without it
        state = os.path.dirname(HERE)
    return survey(statuses, hosts(home), state, codex), state


def main(argv=None):
    ap = argparse.ArgumentParser(description="Install each forge's own skill in every AI app")
    ap.add_argument("--fix", action="store_true", help="copy missing skills and update older ones")
    ap.add_argument("--check", action="store_true", help="exit 1 when --fix would change something")
    ap.add_argument("--owner", help="only this forge id")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    rows, state = machine_rows()
    if args.owner:
        rows = [r for r in rows if r["owner"] == args.owner]
        if not rows:
            print("%s ships no single skill of its own, or is not installed (uabs owners --verify)" % args.owner)
            return 2
    lines = fix(rows, state) if args.fix else []
    if args.json:
        print(json.dumps({"rows": rows, "applied": lines}, indent=1))
    else:
        for owner, text in summary(rows).items():
            print("%-20s %s" % (owner, text))
        for line in lines:
            print("  " + line)
    if any("FAILED" in line for line in lines):
        return 1
    return 1 if args.check and any(r["state"] in PENDING for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
