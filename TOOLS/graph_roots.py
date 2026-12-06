"""Find code graphs that no longer match their code, and repair them on request.

A graph keeps answering after its project folder is moved or renamed, and after the
code moves on: every query returns the old structure and nothing says so. This lists
the indexed projects through the owner CLI and reports:

  MOVED      the recorded root is gone and exactly one Git checkout under the declared
             tool roots has the same folder name, ignoring case and the separators
             space, hyphen, underscore and dot ("Illusion forge" -> "Illusion-Forge").
  MISSING    the root is gone and no such checkout, or several (listed, never guessed).
  STALE      the root is a Git work tree whose newest commit is later than the graph's
             index time (`indexed_at` from index_status).
  UNINDEXED  an owner in the companion registry has one source checkout and no graph.

    python TOOLS/graph_roots.py                       # report, exit 0
    python TOOLS/graph_roots.py --json
    python TOOLS/graph_roots.py --strict              # exit 1 when a root is missing
    python TOOLS/graph_roots.py --refresh --dry-run   # print the repair plan
    python TOOLS/graph_roots.py --refresh [--stale]   # repair

--refresh re-indexes a moved root at its new folder under the SAME project name, indexes
an unindexed owner under its repository name (the naming the store already uses), and
with --stale re-indexes stale graphs. Before the first write it copies every SQLite file
of the store with the SQLite backup API into the bundle state folder and keeps the newest
two copies. One project at a time with `--mode moderate`; never a drive root, a folder
outside the declared tool roots, a folder outside Git, a mod-manager staging folder or an
asset tree. A graph already in the store is re-indexed at its own root wherever that is.
A graph is replaced (deleted, then indexed again) in one case only: its recorded folder is
gone and the indexer, seeing unchanged files, kept the old root. Exit with --refresh: 0 everything in scope ended
current (with --dry-run: would end current), 1 something could not be repaired, 2 bad input.
"""
import argparse
import datetime
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import companion_registry as registry  # noqa: E402  (bounded root discovery lives there)

TIMEOUT = 60
INDEX_TIMEOUT = 3600          # a large owner takes minutes; the default would cut it off
INDEX_MODE = "moderate"       # the mode the codebase-memory skill documents
KEEP_BACKUPS = 2
BACKUP_PREFIX = "cbm-store-"
REPAIR = "python TOOLS/graph_roots.py --refresh"
SEPARATORS = " -_."
# Folder names that hold game or art assets, not source (codebase-memory "Never index").
ASSET_NAMES = {"data", "meshes", "textures", "sound", "sounds", "music", "interface",
               "materials", "assets", "zassets"}
SYSTEM_NAMES = {".claude", ".grok", ".codex", "windowsapps", "system32"}


def find_cli(explicit=None):
    """The codebase-memory executable: explicit, declared, on PATH, then its default home."""
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    candidates = [explicit, os.environ.get("CODEBASE_MEMORY_MCP"), shutil.which("codebase-memory-mcp"),
                  os.path.join(local, "Programs", "codebase-memory-mcp", "codebase-memory-mcp.exe")]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def cli_argv(cli):
    """A .py stand-in (the tests' fake CLI) runs under this interpreter; anything else directly."""
    return [sys.executable, cli] if cli.lower().endswith(".py") else [cli]


def run_cli(cli, tool, *flags, timeout=TIMEOUT):
    # Flags, not raw JSON: the CLI deprecated positional JSON arguments in 0.12.
    return subprocess.run(cli_argv(cli) + ["cli", "--quiet", tool] + list(flags), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)


def payload(done, what):
    """The JSON object a CLI call printed; raises on a failed call or a reply without one."""
    if done.returncode != 0:
        detail = (done.stderr or "").strip() or (done.stdout or "").strip()
        raise RuntimeError("%s exited %d: %s" % (what, done.returncode, detail[-300:]))
    text = done.stdout or ""
    # The last line that is a JSON object is the result (what Setup-CodebaseMemory-Index.ps1
    # reads); progress lines may precede it. Fall back to the first object in the text.
    for line in reversed(text.splitlines()):
        if line.lstrip().startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                break
            if isinstance(value, dict):
                return value
            break
    start = text.find("{")
    if start < 0:
        raise RuntimeError("%s returned no JSON" % what)
    value = json.JSONDecoder().raw_decode(text, start)[0]
    if not isinstance(value, dict):
        raise RuntimeError("%s returned no JSON object" % what)
    return value


def list_projects(cli):
    """[{name, root_path}] as the graph store records them, every page; raises on an unusable CLI."""
    projects, offset = [], 0
    while True:
        flags = ["--format", "json"] + (["--offset", str(offset)] if offset else [])
        page = payload(run_cli(cli, "list_projects", *flags), "list_projects")
        rows = page.get("projects")
        if not isinstance(rows, list):
            raise RuntimeError("list_projects JSON has no project list")
        projects += [p for p in rows if isinstance(p, dict) and p.get("name") and p.get("root_path")]
        if not page.get("has_more") or not rows:
            return projects
        offset += len(rows)


def index_status(cli, name):
    return payload(run_cli(cli, "index_status", "--project", name, "--format", "json"), "index_status")


def parse_time(text):
    """An ISO-8601 time as an aware UTC datetime; None for anything else."""
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        value = datetime.datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return value.replace(tzinfo=datetime.timezone.utc) if value.tzinfo is None else value


def iso(value):
    return value.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def newest_commit(root):
    """Committer time of the newest commit under `root`; None outside a Git work tree."""
    try:
        done = subprocess.run(["git", "-C", root, "log", "-1", "--format=%ct", "--", "."],
                              capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = (done.stdout or "").strip()
    if done.returncode != 0 or not out.isdigit():
        return None
    return datetime.datetime.fromtimestamp(int(out), datetime.timezone.utc)


def age(seconds):
    """3d 4h / 5h 12m / 9m: how far a graph is behind its code."""
    minutes = max(0, int(seconds)) // 60
    days, hours, mins = minutes // 1440, minutes // 60 % 24, minutes % 60
    if days:
        return "%dd %dh" % (days, hours)
    return "%dh %dm" % (hours, mins) if hours else "%dm" % mins


def name_key(name):
    """A folder name with case and the separators space, hyphen, underscore and dot ignored."""
    return "".join(ch for ch in name.casefold() if ch not in SEPARATORS)


def path_key(path):
    return os.path.normcase(os.path.normpath(path)) if path else ""


def leaf(path):
    return os.path.basename(path.replace("\\", "/").rstrip("/")) if path else ""


def is_checkout(path):
    return os.path.exists(os.path.join(path, ".git"))


def candidates(old_root, directories):
    """Every Git checkout whose folder name matches the missing root's, after normalising."""
    wanted = name_key(leaf(old_root))
    if not wanted:
        return []
    seen, found = set(), []
    for path in directories:
        key = path_key(path)
        if key not in seen and name_key(leaf(path)) == wanted and is_checkout(path):
            seen.add(key)
            found.append(path)
    return found


def relocated(old_root, directories):
    """The one checkout that carries the missing root's folder name, else None (none or ambiguous)."""
    found = candidates(old_root, directories)
    return found[0] if len(found) == 1 else None


def audit(projects, directories):
    rows = []
    for project in projects:
        root = project["root_path"]
        exists = os.path.isdir(root)
        found = [] if exists else candidates(root, directories)
        rows.append({"name": project["name"], "root": root, "exists": exists,
                     "moved_to": found[0] if len(found) == 1 else None, "candidates": found,
                     "indexed_at": None, "newest_commit": None, "behind_seconds": None})
    return rows


def check_stale(cli, rows):
    """Fill index time, newest commit and the gap; returns a note when the CLI gives no index time."""
    # Not a Git work tree, or no commit yet: nothing to compare.
    pending = [(row, commit) for row in rows if row["exists"]
               for commit in [newest_commit(row["root"])] if commit is not None]

    def status_of(row):
        try:
            return parse_time(index_status(cli, row["name"]).get("indexed_at")), None
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
            return None, str(exc)

    # One CLI spawn per graph costs about half a second; the doctor runs this, so ask in parallel.
    with ThreadPoolExecutor(max_workers=6) as pool:
        answers = list(pool.map(status_of, [row for row, _ in pending]))
    asked, exposed = bool(pending), False
    for (row, commit), (indexed, error) in zip(pending, answers):
        if error:
            row["stale_error"] = error
            continue
        if indexed is None:
            continue
        exposed = True
        row["indexed_at"], row["newest_commit"] = iso(indexed), iso(commit)
        if commit > indexed:
            row["behind_seconds"] = int((commit - indexed).total_seconds())
    errors = [error for _, error in answers if error]
    if asked and not exposed and errors:
        return "index_status failed for every graph (%s); stale graphs are not checked" % errors[0]
    if asked and not exposed:
        return ("this codebase-memory version reports no index time (index_status has no indexed_at); "
                "stale graphs are not checked")
    return None


def repo_name(entry):
    return entry.get("repo", "").rstrip("/").split("/")[-1]


def unindexed(companions, projects, directories):
    """Registry owners with a source checkout and no graph by name or by root.

    A new graph is named after the owner's repository: that rule reproduces the names
    already in the store (Gta-Forge, RimWorldForge, comfy-forge, pbp-studio, ...).
    """
    graph_names = {name_key(p["name"]) for p in projects}
    graph_roots = {path_key(p["root_path"]) for p in projects}
    owners = []
    for cid, entry in sorted(companions.items()):
        if not isinstance(entry, dict) or not entry.get("repo"):
            continue
        found = registry.checkouts(entry, directories)
        if not found:
            continue
        keys = {name_key(cid), name_key(repo_name(entry)), name_key(entry.get("title", ""))}
        if keys & graph_names or any(path_key(path) in graph_roots for path in found):
            continue
        owners.append({"id": cid, "name": repo_name(entry), "checkouts": found,
                       "checkout": found[0] if len(found) == 1 else None})
    return owners


def build_report(cli, search_roots):
    projects = list_projects(cli)
    directories = registry.directory_index(search_roots)
    rows = audit(projects, directories)
    notes = []
    if registry.index_truncated(search_roots):
        notes.append("the folder inventory stopped at %d entries; checkouts deeper in the tool roots "
                     "may be missed" % registry.DIRECTORY_CAP)
    stale_note = check_stale(cli, rows)
    if stale_note:
        notes.append(stale_note)
    try:
        companions = registry.load(search_roots=search_roots).get("companions") or {}
    except (OSError, ValueError) as exc:  # RegistryError is a ValueError
        companions = {}
        notes.append("companion registry not read: %s" % exc)
    # Name the repair command only where --refresh would act; say why where it would refuse.
    for row in rows:
        target = row["moved_to"] if not row["exists"] else row["root"] if row["behind_seconds"] is not None else None
        blocked = refusal(target, search_roots, known=row["exists"]) if target else None
        row["repair_blocked"] = blocked
        row["repair"] = None if (blocked or not target) else REPAIR if not row["exists"] else REPAIR + " --stale"
    owners = unindexed(companions, projects, directories)
    for owner in owners:
        owner["repair_blocked"] = refusal(owner["checkout"], search_roots) if owner["checkout"] else None
        owner["repair"] = REPAIR if owner["checkout"] and not owner["repair_blocked"] else None
    return {"available": True, "projects": rows, "unindexed": owners, "stale_checked": stale_note is None,
            "notes": notes, "search_roots": list(search_roots)}


# ---------- repair ----------

def within(path, root):
    path, root = path_key(path), path_key(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def refusal(path, search_roots, known=False):
    """Why `path` must not be indexed, or None. Guards a write, so it errs on refusing.

    `known`: the store already holds a graph at this exact root, so the owner chose it;
    only a NEW root has to sit under the declared tool roots."""
    norm = os.path.normpath(os.path.abspath(path))
    if os.path.dirname(norm) == norm:
        return "a drive root"
    if not known and not any(within(norm, root) for root in search_roots):
        return "outside the declared tool roots (add its parent to TOOL-ROOTS.txt or pass --roots)"
    parts = [part.casefold() for part in Path(norm).parts]
    if any(part in SYSTEM_NAMES for part in parts):
        return "an agent session or system folder"
    if any(part == "overwrite" or part.endswith("staging") for part in parts) or (
            "vortex" in parts and "mods" in parts[parts.index("vortex"):]):
        return "a mod-manager staging folder"
    if any(os.path.isfile(os.path.join(str(parent), "ModOrganizer.ini")) for parent in Path(norm).parents):
        return "inside a Mod Organizer instance (mod-manager staging)"
    if parts[-1] in ASSET_NAMES:
        return "an asset tree"
    if not any(is_checkout(str(folder)) for folder in [Path(norm)] + list(Path(norm).parents)):
        return "not inside a Git checkout"
    return None


def make_plan(report, search_roots, stale=False):
    """(actions, blocked, left_stale): what --refresh does, what it cannot, what --stale would add."""
    actions, blocked, left_stale = [], [], []
    for row in report["projects"]:
        if not row["exists"]:
            if row["moved_to"]:
                actions.append({"kind": "moved", "name": row["name"], "root": row["moved_to"]})
            elif row["candidates"]:
                blocked.append((row["name"], "%d checkouts carry its name, none chosen: %s"
                                % (len(row["candidates"]), "; ".join(row["candidates"]))))
            else:
                blocked.append((row["name"], "root gone and no checkout with its name under the declared tool roots"))
        elif row["behind_seconds"] is not None:
            if stale:
                actions.append({"kind": "stale", "name": row["name"], "root": row["root"],
                                "behind": age(row["behind_seconds"])})
            else:
                left_stale.append(row["name"])
    for owner in report["unindexed"]:
        if owner["checkout"]:
            actions.append({"kind": "unindexed", "name": owner["name"], "root": owner["checkout"], "owner": owner["id"]})
        else:
            blocked.append((owner["name"], "owner %s has %d checkouts, none chosen: %s"
                            % (owner["id"], len(owner["checkouts"]), "; ".join(owner["checkouts"]))))
    roots_in_use = {path_key(row["root"]): row["name"] for row in report["projects"] if row["exists"]}
    allowed = []
    for action in actions:
        reason = refusal(action["root"], search_roots, known=action["kind"] == "stale")
        owner = roots_in_use.get(path_key(action["root"]))
        if not reason and owner and owner != action["name"]:
            reason = "already the root of graph %s" % owner
        if reason:
            blocked.append((action["name"], "%s: %s" % (action["root"], reason)))
        else:
            allowed.append(action)
    return allowed, blocked, left_stale


def store_dir():
    """Where the graph store lives: CBM_CACHE_DIR, else ~/.cache/codebase-memory-mcp (the CLI's rule)."""
    return os.path.abspath(os.environ.get("CBM_CACHE_DIR") or
                           os.path.join(os.path.expanduser("~"), ".cache", "codebase-memory-mcp"))


def backup_root(explicit=None):
    state = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.abspath(explicit or os.path.join(state, "Ultimate-AI-Starter-Bundle", "graph-store-backups"))


def prune_backups(root, keep=KEEP_BACKUPS):
    """Keep the newest `keep` finished backups; drop older ones and any unfinished leftover."""
    names = sorted(name for name in os.listdir(root)
                   if name.startswith(BACKUP_PREFIX) and os.path.isdir(os.path.join(root, name)))
    finished = [name for name in names if not name.endswith(".partial")]
    for name in [n for n in names if n.endswith(".partial")] + finished[:-keep]:
        shutil.rmtree(os.path.join(root, name), ignore_errors=True)


def backup_store(store, root, keep=KEEP_BACKUPS):
    """One consistent copy of every *.db in the store, via the SQLite online backup API.

    Each database is read through a read-only connection while the CLI daemon may hold
    it open, so a copy never catches a half-written page. The copy is written under a
    .partial name and renamed only when every file succeeded; then old copies are pruned.
    """
    if not os.path.isdir(store):
        raise RuntimeError("graph store folder not found: %s" % store)
    files = sorted(name for name in os.listdir(store)
                   if name.lower().endswith(".db") and os.path.isfile(os.path.join(store, name)))
    if not files:
        raise RuntimeError("no graph database files in %s" % store)
    os.makedirs(root, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    final, n = os.path.join(root, BACKUP_PREFIX + stamp), 1
    while os.path.exists(final) or os.path.exists(final + ".partial"):
        n += 1
        final = os.path.join(root, "%s%s-%d" % (BACKUP_PREFIX, stamp, n))
    partial = final + ".partial"
    os.makedirs(partial)
    try:
        for name in files:
            source = sqlite3.connect(Path(os.path.join(store, name)).as_uri() + "?mode=ro", uri=True, timeout=30)
            try:
                target = sqlite3.connect(os.path.join(partial, name))
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        # Renaming the just-written backup directory can hit a transient
        # sharing violation (an AV scan holding a file inside it); retry
        # briefly instead of failing the whole refresh over a settled rename.
        for attempt in range(10):
            try:
                os.replace(partial, final)
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.1)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    prune_backups(root, keep)
    return final


def index_one(cli, name, root, replaced=False):
    """Index `root` as graph `name`, then prove the store now says exactly that."""
    try:
        before = parse_time(index_status(cli, name).get("indexed_at"))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        before = None  # a new graph has no status yet
    try:
        done = run_cli(cli, "index_repository", "--repo-path", root, "--mode", INDEX_MODE, "--name", name,
                       timeout=INDEX_TIMEOUT)
        result = payload(done, "index_repository")
    except subprocess.TimeoutExpired:
        return False, "index_repository did not finish in %d s" % INDEX_TIMEOUT
    except (OSError, ValueError, RuntimeError) as exc:
        return False, str(exc)
    if str(result.get("status", "")).lower() in ("failed", "error", "cancelled"):
        return False, "index_repository status %s" % result.get("status")
    try:
        status = index_status(cli, name)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        return False, "no graph named %s after indexing (the CLI may have renamed it): %s" % (name, exc)
    kept = status.get("root_path") or ""
    if not replaced and kept and path_key(kept) != path_key(root) and not os.path.isdir(kept):
        # The indexer found every file unchanged and kept the graph as it was, old root
        # included (measured on 0.12.1). That folder is gone and the store was backed up
        # before this run, so replace the graph: delete it and index the new root once.
        try:
            gone = run_cli(cli, "delete_project", "--project", name)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, "graph %s keeps the gone root %s and could not be replaced: %s" % (name, kept, exc)
        if gone.returncode != 0:  # the exit code is the contract; the reply text is not parsed
            return False, "graph %s keeps the gone root %s; delete_project exited %d: %s" % (
                name, kept, gone.returncode, ((gone.stderr or "").strip() or (gone.stdout or "").strip())[-200:])
        return index_one(cli, name, root, replaced=True)
    if path_key(status.get("root_path") or "") != path_key(root):
        return False, "graph %s points at %s after indexing, not %s" % (name, status.get("root_path"), root)
    after = parse_time(status.get("indexed_at"))
    if before and after and after <= before:
        return False, "graph %s kept its old index time %s" % (name, iso(before))
    return True, "nodes %s, edges %s" % (result.get("nodes", "?"), result.get("edges", "?"))


VERBS = {"moved": "reindex", "stale": "reindex", "unindexed": "index"}


def describe(action):
    why = {"moved": "moved", "stale": "stale %s" % action.get("behind", ""),
           "unindexed": "owner %s" % action.get("owner", "")}[action["kind"]]
    return "%-24s %s  (%s)" % (action["name"], action["root"], why)


def refresh(cli, report, search_roots, stale, dry_run, backup_dir):
    actions, blocked, left_stale = make_plan(report, search_roots, stale)
    for note in report["notes"]:
        print("note       %s" % note)
    if not report["stale_checked"] and stale:
        blocked.append(("--stale", "no index time from the CLI, so stale graphs cannot be found"))
    failed = list(blocked)
    store, root = store_dir(), backup_root(backup_dir)
    backup = None
    if dry_run and actions:
        print("would back up %s to %s (keeps the newest %d)" % (store, root, KEEP_BACKUPS))
    for action in actions:
        verb = VERBS[action["kind"]]
        if dry_run:
            print("would %-8s %s" % (verb, describe(action)))
            continue
        if backup is None:
            try:
                backup = backup_store(store, root)
            except (OSError, sqlite3.Error, RuntimeError) as exc:
                print("FAILED     backup of the graph store: %s - nothing was indexed" % exc)
                failed += [(a["name"], "not indexed: the store backup failed") for a in actions]
                break
            print("backup     %s" % backup)
        ok, detail = index_one(cli, action["name"], action["root"])
        if ok:
            print("%-10s %s - %s" % (verb + "ed", describe(action), detail))
        else:
            print("FAILED     %s - %s" % (describe(action), detail))
            failed.append((action["name"], detail))
    for name, reason in blocked:
        print("skipped    %-24s %s" % (name, reason))
    if left_stale:
        print("stale      %d graph(s) left as they are (add --stale): %s" % (len(left_stale), ", ".join(left_stale)))
    if not actions and not blocked:
        print("nothing to repair")
    print("\n%d %s, %d could not be repaired" % (len(actions), "planned" if dry_run else "attempted",
                                                  len(failed)))
    return 1 if failed else 0


def print_report(report):
    for row in report["projects"]:
        if not row["exists"]:
            label = "MOVED" if row["moved_to"] else "MISSING"
        elif row.get("stale_error"):
            label = "?"  # index time unknown: never print "ok" for a graph that was not checked
        else:
            label = "STALE" if row["behind_seconds"] is not None else "ok"
        print("%-9s %-28s %s" % (label, row["name"], row["root"]))
        if label == "MOVED":
            print("          now at %s" % row["moved_to"])
        elif label == "MISSING" and row["candidates"]:
            print("          %d checkouts carry its name, none chosen: %s"
                  % (len(row["candidates"]), "; ".join(row["candidates"])))
        elif label == "MISSING":
            print("          no checkout with its name under the declared tool roots")
        elif label == "STALE":
            print("          indexed %s, newest commit %s later" % (row["indexed_at"], age(row["behind_seconds"])))
        elif label == "?":
            print("          not checked: %s" % row["stale_error"])
        if row.get("repair_blocked"):
            print("          --refresh will not touch it: %s" % row["repair_blocked"])
    for owner in report["unindexed"]:
        print("%-9s %-28s %s" % ("UNINDEXED", owner["name"], owner["checkout"] or "; ".join(owner["checkouts"])))
        if not owner["checkout"]:
            print("          owner %s has %d checkouts, none chosen" % (owner["id"], len(owner["checkouts"])))
        elif owner.get("repair_blocked"):
            print("          --refresh will not touch it: %s" % owner["repair_blocked"])
    for note in report["notes"]:
        print("note: %s" % note)
    rows = report["projects"]
    moved = sum(1 for r in rows if not r["exists"] and r["moved_to"])
    missing = sum(1 for r in rows if not r["exists"])
    stale = sum(1 for r in rows if r["behind_seconds"] is not None)
    unchecked = sum(1 for r in rows if r["exists"] and r.get("stale_error"))
    fixable = sum(1 for r in rows if r.get("repair") == REPAIR) + sum(1 for o in report["unindexed"] if o["repair"])
    fixable_stale = sum(1 for r in rows if r.get("repair") == REPAIR + " --stale")
    print("\n%d project(s): %d missing root (%d moved), %d stale, %d not checked; %d owner(s) without a graph"
          % (len(rows), missing, moved, stale, unchecked, len(report["unindexed"])))
    if fixable:
        print("repair: %s%s" % (REPAIR, "   (add --stale to re-index stale graphs too)" if fixable_stale else ""))
    elif fixable_stale:
        print("repair: %s --stale" % REPAIR)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find code graphs that moved, fell behind their code or are "
                                             "missing, and repair them with --refresh")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    ap.add_argument("--strict", action="store_true", help="report mode: exit 1 when any root is missing")
    ap.add_argument("--exe", help="codebase-memory executable (default: discover it)")
    ap.add_argument("--roots", action="append", default=[], help="extra tool root: searched for moved projects and owners, "
                         "and allowed as an index location by --refresh")
    ap.add_argument("--refresh", action="store_true", help="repair what the report finds")
    ap.add_argument("--stale", action="store_true", help="with --refresh: also re-index stale graphs")
    ap.add_argument("--dry-run", action="store_true", help="with --refresh: print the plan, change nothing")
    ap.add_argument("--backup-dir", help="where store backups go (default: the bundle state folder)")
    args = ap.parse_args(argv)
    if (args.stale or args.dry_run or args.backup_dir) and not args.refresh:
        ap.error("--stale, --dry-run and --backup-dir go with --refresh")
    if args.refresh and (args.json or args.strict):
        ap.error("--json and --strict are report options; they do not combine with --refresh")

    cli = find_cli(args.exe)
    if not cli:
        report = {"available": False, "reason": "codebase-memory-mcp is not installed", "projects": []}
    else:
        try:
            search_roots = registry.roots(args.roots)
            report = build_report(cli, search_roots)
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
            report = {"available": False, "reason": str(exc), "projects": []}

    if args.refresh:
        if not report["available"]:
            print("code graph not repaired: %s" % report["reason"])
            return 1
        return refresh(cli, report, search_roots, args.stale, args.dry_run, args.backup_dir)
    missing = [row for row in report["projects"] if not row["exists"]]
    if args.json:
        print(json.dumps(report, indent=1))
    elif not report["available"]:
        print("code graph not checked: %s" % report["reason"])
    else:
        print_report(report)
    return 1 if (args.strict and missing) else 0


if __name__ == "__main__":
    sys.exit(main())
