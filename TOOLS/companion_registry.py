"""Companion registry: detect, plan and report — never install.

The bundle coordinates owners; it does not become a second package manager. This module reads
`BUNDLED-TOOLS/COMPANIONS.json`, validates it against the owner allowlist, and reports what is
present on this machine. It does not run a single command from the registry: `--print-doctor`
shows the owner's own entrypoint so the user (or an agent) can run it deliberately.

    python TOOLS/companion_registry.py --verify
    python TOOLS/companion_registry.py --verify --json
    python TOOLS/companion_registry.py --roots "D:/Tools" --print-doctor roblox-forge
"""
import argparse
import glob
import json
import os
import re
import sys
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY = os.path.join(os.path.dirname(HERE), "BUNDLED-TOOLS", "COMPANIONS.json")

# NOT_FOUND             nothing with this owner's markers on any searched root
# DISCOVERED            the folder exists but a required marker is missing
# INSTALLED_UNVERIFIED  markers are present; no owner doctor has run
# DEGRADED              a declared requirement is missing on this machine
# AMBIGUOUS             several folders qualify and nothing says which one is live
#
# These states stop at "on disk". Whether the owner is configured, callable and
# working is the owner doctor's verdict: `--print-doctor ID --json` gives the
# exact argv and working directory to run, and this module never runs it.

DEFAULT_ROOTS = (
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~/AppData/Local")),
    os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~/AppData/Local")), "Skyrim-Tools"),
    os.environ.get("APPDATA", os.path.expanduser("~/AppData/Roaming")),
    os.environ.get("ProgramFiles", ""),
    os.environ.get("ProgramFiles(x86)", ""),
)
# Whole-profile and system folders among the defaults. They hold thousands of
# unrelated folders, so the inventory walks them after the named tool roots and
# on a budget of their own: their size can never hide an owner the user named.
SYSTEM_ROOTS = tuple(root for root in DEFAULT_ROOTS if root and os.path.basename(root) != "Skyrim-Tools")

# User-declared tool roots live outside the shipped bundle: one absolute path per line, '#' comments.
# The bundle carries no maintainer paths, so a public checkout matches nobody's private layout.
PROFILE_ROOTS = os.path.join(os.environ.get("UABS_PROFILE_ROOT") or
                            os.path.join(os.path.expanduser("~"), ".uabs", "profile"), "TOOL-ROOTS.txt")


class RegistryError(ValueError):
    pass


# A forge describes itself: this file in its root carries its own registry entry
# ({"schema": 1, "id": "<id>", "entry": {...}}), so a new forge, or a new doctor or
# launcher in an existing one, needs no bundle release. `--print-manifest ID`
# prints the bundled row in this shape for an owner to adopt.
MANIFEST = "uabs-companion.json"


def load(path=REGISTRY, local=None, search_roots=None):
    """The bundled registry, plus the manifests of forges found on this machine.

    `local` defaults to on for the shipped registry and off for any other file.
    UABS_NO_LOCAL_COMPANIONS=1 turns it off. `search_roots` replaces the declared
    roots for the manifest search (main passes roots(--roots), a superset).
    """
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    validate(data)
    if local is None:
        local = (os.path.abspath(path) == os.path.abspath(REGISTRY)
                 and os.environ.get("UABS_NO_LOCAL_COMPANIONS") != "1")
    return merge_local(data, search_roots) if local else data


def merge_local(data, search_roots=None, directories=None):
    """A copy of `data` with every valid self-registered forge merged in.

    The same trust rules as a bundled row apply, and three more: the manifest sits
    in a folder named after its own repository, it cannot claim an id that the
    bundle gives to another repository, and it cannot reuse a command name. A
    manifest that fails is listed in `local_skipped` and nothing else changes.
    """
    merged = json.loads(json.dumps(data))
    merged["self_registered"], merged["local_skipped"] = {}, []
    if directories is None:
        directories = directory_index(roots() if search_roots is None else search_roots)
    found = {}
    for folder in directories:
        path = os.path.join(folder, MANIFEST)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8-sig") as fh:
                doc = json.load(fh)
            cid, entry = doc.get("id"), doc.get("entry")
            if doc.get("schema") != 1 or not isinstance(entry, dict):
                raise RegistryError("needs schema 1 and an entry object")
            if not isinstance(cid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", cid):
                raise RegistryError("id %r is not a plain lower-case name" % (cid,))
            entry = normalize_entry(cid, entry, folder)
            if not entry.get("repo") and (entry.get("install") or {}).get("kind") == "source_only":
                # A forge on this machine with no published repository yet: found in the
                # user's own tool roots, never downloaded, so the GitHub allowlist (which
                # guards downloads) has nothing to check. It still gets a by-name command.
                entry.update(repo=None, local_only=True, id=cid)
            trial = json.loads(json.dumps(merged))
            trial.pop("self_registered"), trial.pop("local_skipped")
            bundled = trial["companions"].get(cid)
            trial["companions"][cid] = entry
            validate(trial)
            if bundled and entry.get("local_only"):
                raise RegistryError("id %r belongs to %s" % (cid, bundled["repo"]))
            if bundled and bundled["repo"].rstrip("/").lower() != entry["repo"].rstrip("/").lower():
                raise RegistryError("id %r belongs to %s" % (cid, bundled["repo"]))
            # A local-only owner has no repository to name its folder after (miforge sits in
            # "Mugen Ikemen Character Forge"); the search roots and markers are its trust basis.
            if not entry.get("local_only") and _folder_key(os.path.basename(folder.rstrip("\\/"))) not in owner_names(entry):
                raise RegistryError("the folder is not named after %s" % entry["repo"])
        except (OSError, ValueError, AttributeError, TypeError) as exc:
            merged["local_skipped"].append("%s: %s" % (path, exc))
            continue
        found.setdefault(cid, []).append((folder, entry))
    for cid, rows in sorted(found.items()):
        # A checkout and the runtime it installed can both carry the manifest;
        # the runtime is the copy in use (the same choice discover() makes).
        folder = _pick([row[0] for row in rows]) or rows[0][0]
        merged["companions"][cid] = next(entry for path, entry in rows if path == folder)
        merged["self_registered"][cid] = folder
        # Its folder may carry any name (a local-only owner has no repository to be
        # named after), so discover() is told where the manifest was read.
        merged["companions"][cid]["self_registered_at"] = folder
    return merged


# Launcher files every forge ships for humans; never exposed as a by-name command,
# because two forges would claim the same name.
_GENERIC_LAUNCHERS = {"start-here", "install", "uninstall", "verify", "setup", "update", "build"}
_INTERPRETERS = ("python", "python3", "powershell", "pwsh")
# Launcher forms, fastest start first: a batch file or program runs directly,
# a script needs its interpreter started first.
_LAUNCHER_PREFERENCE = (".cmd", ".exe", ".bat", ".ps1", ".py")


def _launch_names(entry):
    """The by-name commands an entry declares for itself."""
    return {str(item.get("name")) for item in entry.get("launch") or [] if isinstance(item, dict)}


def normalize_entry(cid, entry, folder=None):
    """Accept the shorthand a forge author writes by hand, in the canonical shape.

    A forge is the owner of its manifest and the bundle adapts to it: `repository`
    for `repo`, `install` as a sentence naming its script, `doctor` as a bare
    command, `launchers` as file names, `capabilities` as a list, no `title`. Only
    the shape changes; validate() still applies every trust rule afterwards.
    """
    entry = json.loads(json.dumps(entry))
    if "repo" not in entry and isinstance(entry.get("repository"), str):
        entry["repo"] = entry.pop("repository")
    entry.setdefault("title", cid)
    install = entry.get("install")
    if isinstance(install, str):
        script = next((w for w in re.split(r"[\s(),;]+", install)
                       if w.lower().endswith((".ps1", ".bat", ".cmd", ".py"))), None)
        entry["install"] = ({"kind": "owner_installer", "entrypoint": script, "note": install}
                            if script else {"kind": "source_only", "note": install})
    elif isinstance(install, dict) and install.get("kind") == "git_or_source_zip":
        install["kind"] = "source_zip" if install.get("asset") else "source_only"
    launchers = entry.pop("launchers", None)
    if "launch" not in entry and isinstance(launchers, list):
        # One command per name. A forge lists the same launcher in several forms
        # (`Minecraft-Forge.ps1` and `Minecraft-Forge.cmd`); the form present in
        # this folder wins, then the one that starts fastest.
        chosen, order = {}, []
        for item in launchers:
            stem, ext = os.path.splitext(os.path.basename(str(item)))
            name = stem.lower()
            if ext.lower() in _LAUNCHER_PREFERENCE and name not in _GENERIC_LAUNCHERS \
                    and re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", name):
                rank = (not (folder and os.path.isfile(os.path.join(folder, str(item)))),
                        _LAUNCHER_PREFERENCE.index(ext.lower()))
                if name not in chosen:
                    order.append(name)
                if name not in chosen or rank < chosen[name][0]:
                    chosen[name] = (rank, str(item))
        entry["launch"] = [{"name": name, "launcher": chosen[name][1]} for name in order]
    doctor = entry.get("doctor")
    if isinstance(doctor, list) and doctor:
        head = str(doctor[0])
        if head in _INTERPRETERS:
            entry["doctor"] = {"entrypoint": [str(p) for p in doctor]}
        elif head in _launch_names(entry):
            # The forge's own command wins over a module of the same name: its
            # launcher sets up the environment, while `python -m <pkg>` from the
            # root of a src-layout forge without a venv fails with ModuleNotFoundError
            # (Wallpaper-, Cyberpunk- and RimWorld-Forge audits, 2026-12-15).
            entry["doctor"] = {"entrypoint": [str(p) for p in doctor]}
        elif folder and os.path.isfile(os.path.join(folder, "src", head, "__main__.py")):
            entry["doctor"] = {"entrypoint": ["python", "-m", head] + [str(p) for p in doctor[1:]]}
        elif head in {str(i.get("launcher")) for i in entry.get("launch") or [] if isinstance(i, dict)}:
            # Doctor named by its launcher file (miforge.cmd) rather than the command
            # name (miforge): rewrite the head to the name so doctor_command resolves it.
            name = next(i["name"] for i in entry["launch"] if str(i.get("launcher")) == head)
            entry["doctor"] = {"entrypoint": [name] + [str(p) for p in doctor[1:]]}
        else:
            entry["doctor"] = {"note": "run: " + " ".join(str(p) for p in doctor)}
    elif isinstance(doctor, dict):
        ep = doctor.get("entrypoint")
        if isinstance(ep, list) and ep and str(ep[0]) not in _INTERPRETERS:
            # Same launcher-file spelling in canonical dict form (miforge.cmd):
            # rewrite the head to the command name (miforge) doctor_command resolves.
            by_launcher = {str(i.get("launcher")): str(i.get("name"))
                           for i in entry.get("launch") or [] if isinstance(i, dict)}
            if str(ep[0]) in by_launcher:
                doctor["entrypoint"] = [by_launcher[str(ep[0])]] + [str(p) for p in ep[1:]]
    caps = entry.get("capabilities")
    if isinstance(caps, list):
        entry["capabilities"] = {"cli": str(caps[0])} if caps else {}
    return entry


def _repo_parts(repo):
    parts = urlsplit(repo)
    if parts.scheme != "https" or parts.netloc.lower() != "github.com":
        raise RegistryError("repo must be https://github.com/<owner>/<repo>, got %r" % repo)
    if parts.query or parts.fragment or parts.username or parts.password or parts.port:
        raise RegistryError("repo URL must not carry credentials, a port, a query or a fragment: %r" % repo)
    segments = [s for s in parts.path.split("/") if s]
    if len(segments) != 2:
        raise RegistryError("repo path must be /<owner>/<repo>, got %r" % repo)
    return segments[0], segments[1][:-4] if segments[1].endswith(".git") else segments[1]


def _check_relative(cid, value, what):
    if not isinstance(value, str) or not value.strip():
        raise RegistryError("%s: %s must be a non-empty string" % (cid, what))
    normal = value.replace("\\", "/")
    if normal.startswith("/") or re.match(r"^[A-Za-z]:", normal) or ".." in normal.split("/"):
        raise RegistryError("%s: %s must stay inside the owner root: %r" % (cid, what, value))


def validate(data):
    """Schema and trust checks. A registry that fails these is never used."""
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise RegistryError("schema must be 1")
    allow = data.get("owner_allowlist") or []
    if not allow:
        raise RegistryError("owner_allowlist is empty - refusing to trust any repository")
    owners = set()
    for value in allow:
        parsed = urlsplit(value if "://" in value else "https://" + value)
        if parsed.scheme != "https" or parsed.hostname != "github.com":
            raise RegistryError("owner_allowlist entries must be HTTPS github.com owners")
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) != 1:
            raise RegistryError("owner_allowlist entry must be github.com/<owner>/")
        owners.add(parts[0].lower())
    companions = data.get("companions")
    if not isinstance(companions, dict) or not companions:
        raise RegistryError("no companions")
    launch_names = set()
    for cid, entry in companions.items():
        if not isinstance(entry, dict):
            raise RegistryError("%s: not an object" % cid)
        for field in ("title", "repo", "install", "markers", "platforms"):
            if field not in entry:
                raise RegistryError("%s: missing %s" % (cid, field))
        kind = entry["install"].get("kind")
        if entry.get("local_only"):
            if entry["repo"] is not None or kind != "source_only":
                raise RegistryError("%s: a local-only owner has no repo and installs as source_only" % cid)
        else:
            owner, _ = _repo_parts(entry["repo"])
            if owner.lower() not in owners:
                raise RegistryError("%s: owner %r is not on the allowlist" % (cid, owner))
        if kind not in ("release_zip", "source_zip", "owner_installer", "source_only", "external_app", "gui_app"):
            raise RegistryError("%s: unknown install kind %r" % (cid, kind))
        if kind in ("release_zip", "source_zip", "gui_app") and not entry["install"].get("asset"):
            raise RegistryError("%s: %s needs an asset pattern" % (cid, kind))
        if kind in ("source_only", "owner_installer") and entry["install"].get("asset"):
            raise RegistryError("%s: %s must not advertise a downloadable asset" % (cid, kind))
        if kind == "owner_installer" and not entry["install"].get("entrypoint"):
            raise RegistryError("%s: owner_installer needs an entrypoint" % cid)
        markers = entry["markers"]
        if not isinstance(markers, list) or not markers:
            raise RegistryError("%s: markers must be a non-empty list" % cid)
        for marker in markers:
            _check_relative(cid, marker, "marker")
        cwd = (entry.get("doctor") or {}).get("cwd")
        if cwd is not None:
            _check_relative(cid, cwd, "doctor cwd")
        cmd = (entry.get("doctor") or {}).get("entrypoint")
        if isinstance(cmd, list) and cmd and cmd[0] not in _INTERPRETERS and cmd[0] in _launch_names(entry):
            # The forge's own command (`assetforge doctor --json`): doctor_command()
            # resolves the name to that entry's launcher file inside the owner root.
            if not all(isinstance(part, str) for part in cmd):
                raise RegistryError("%s: doctor arguments must be strings" % cid)
        elif cmd is not None:
            if not isinstance(cmd, list) or not cmd or cmd[0] not in _INTERPRETERS:
                raise RegistryError("%s: doctor interpreter is not allowed" % cid)
            scripts = [part for part in cmd[1:] if part.endswith((".py", ".ps1"))]
            if len(scripts) > 1 or (not scripts and "-m" not in cmd):
                raise RegistryError("%s: doctor must name one script or a module" % cid)
            for script in scripts:
                _check_relative(cid, script, "doctor script")
        # Optional by-name launchers: the file inside the owner that TOOLS/app_paths.py
        # exposes as a command. A name is one word; the file stays inside the owner.
        launch = entry.get("launch", [])
        if not isinstance(launch, list):
            raise RegistryError("%s: launch must be a list" % cid)
        for item in launch:
            if not isinstance(item, dict) or set(item) != {"name", "launcher"}:
                raise RegistryError("%s: a launch entry is {name, launcher}" % cid)
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", str(item["name"])):
                raise RegistryError("%s: launch name %r is not a plain command name" % (cid, item["name"]))
            if item["name"] in launch_names:
                raise RegistryError("%s: launch name %r is declared twice" % (cid, item["name"]))
            launch_names.add(item["name"])
            _check_relative(cid, item["launcher"], "launcher")
            if not str(item["launcher"]).lower().endswith((".cmd", ".bat", ".ps1", ".py", ".exe")):
                raise RegistryError("%s: launcher %r is not a script or program" % (cid, item["launcher"]))
    recommended = data.get("recommended") or {}
    if not isinstance(recommended, dict):
        raise RegistryError("recommended must be an object")
    for rid, entry in recommended.items():
        if not isinstance(entry, dict):
            raise RegistryError("%s: recommended entry is not an object" % rid)
        # A recommended pack is a pointer. It is never installed, updated or executed by the
        # bundle, so any executable field is a schema error rather than a silent extra feature.
        for banned in ("install", "update", "doctor", "entrypoint"):
            if banned in entry:
                raise RegistryError("%s: recommended packs must not declare %r" % (rid, banned))
        for field in ("title", "repo", "pin", "license", "markers", "docs"):
            if not entry.get(field):
                raise RegistryError("%s: recommended entry missing %s" % (rid, field))
        parsed = urlsplit(entry["repo"] if "://" in entry["repo"] else "https://" + entry["repo"])
        if parsed.scheme != "https" or parsed.hostname != "github.com":
            raise RegistryError("%s: recommended repo must be HTTPS github.com" % rid)
        if not isinstance(entry["markers"], list) or not entry["markers"]:
            raise RegistryError("%s: recommended markers must be a non-empty list" % rid)
        for marker in entry["markers"]:
            _check_relative(rid, marker, "marker")
        if not all(c in "0123456789abcdef" for c in entry["pin"].lower()) or len(entry["pin"]) < 7:
            raise RegistryError("%s: pin must be a git object id" % rid)
        _check_relative(rid, entry["docs"], "docs")
    return data


def roots(extra=None):
    seen, out = set(), []
    declared = [r.strip() for r in os.environ.get("UABS_TOOL_ROOTS", "").split(os.pathsep) if r.strip()]
    if os.path.exists(PROFILE_ROOTS):
        with open(PROFILE_ROOTS, encoding="utf-8-sig") as fh:
            declared += [line.strip() for line in fh
                         if line.strip() and not line.lstrip().startswith("#")]
    # The Forge parent: the folder an installed Skyrim Forge sits in holds its sibling tools.
    forge = os.environ.get("SKYRIM_FORGE_ROOT", "").strip()
    if forge:
        declared.append(os.path.dirname(os.path.normpath(os.path.expanduser(os.path.expandvars(forge)))))
    for root in list(extra or []) + declared + list(DEFAULT_ROOTS):
        root = os.path.expanduser(os.path.expandvars(root)) if root else ""
        norm = os.path.normcase(os.path.realpath(root)) if root else ""
        if root and norm not in seen and os.path.isdir(root):
            seen.add(norm)
            out.append(root)
    return out


def _norm(name):
    return "".join(ch for ch in name.lower() if ch.isalnum())


def _folder_key(name):
    """The owner key of a folder name. GitHub's Download ZIP names the folder `<repo>-main` or
    `<repo>-master`; that suffix says how it was fetched, not what it is."""
    name = name.rstrip("/\\")
    for suffix in ("-main", "-master"):
        if name.lower().endswith(suffix):
            name = name[:-len(suffix)]
            break
    return _norm(name)


def owner_names(entry):
    """Folder names this owner legitimately installs under (repo name, and title without spaces)."""
    if entry.get("local_only"):
        return {n for n in (_norm(entry.get("id", "")), _norm(entry.get("title", ""))) if n}
    repo = entry["repo"].rstrip("/").split("/")[-1]
    return {_norm(repo), _norm(entry.get("title", ""))}


def pointer_root(entry):
    """Resolve an owner pointer (e.g. Reverse THIS! kit.json) into its root."""
    pointer = entry.get("pointer")
    if not pointer:
        return None
    pointer = os.path.expandvars(pointer)
    try:
        with open(pointer, encoding="utf-8-sig") as fh:
            receipt = json.load(fh)
    except (OSError, ValueError):
        return None
    root = receipt.get("kit_root")
    return root if isinstance(root, str) and os.path.isdir(root) else None


def _children(path):
    try:
        return os.listdir(path)
    except OSError:
        return []


def _marker_present(root, marker):
    if any(ch in marker for ch in "*?["):
        return bool(glob.glob(os.path.join(root, marker)))
    return os.path.exists(os.path.join(root, marker))


# Test output, release staging and test fixtures hold copies of an owner (a
# Backroom-Forge\tests_out\rel025 extract was walked and reported as a skipped
# manifest); an owner never lives in one of them.
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist",
             "artifacts", "cache", "caches", "local-only", "private-tweaks", "textures", "meshes",
             "tests_out", "tests", "release", "staging"}


_INDEX_CACHE = {}
# Upper bound on folders inventoried per tier and report: once for the named
# tool roots, once for the whole-profile SYSTEM_ROOTS. Reaching it is reported
# (stderr once, `index_truncated()`, `index_cut()` and a JSON `warnings` entry
# naming the root that was cut), never silent.
DIRECTORY_CAP = 5000
_TRUNCATED = {}
_WARNED = set()


def _index_key(search_roots):
    return tuple(os.path.normcase(os.path.abspath(root)) for root in search_roots)


def directory_index(search_roots):
    """One bounded inventory per report, shared by every companion lookup."""
    # load() and status() ask for the same roots within one process; walk once.
    key = _index_key(search_roots)
    if key not in _INDEX_CACHE:
        result, cut = _directory_index(search_roots)
        _INDEX_CACHE[key] = result
        if cut:
            # A whole-profile folder (AppData, Program Files) is over the budget on any real
            # machine: that cut goes to index_cut() and the JSON warning. stderr is for a
            # named tool root that was cut, which is the case worth acting on.
            system = {_plain(os.path.expanduser(os.path.expandvars(root))) for root in SYSTEM_ROOTS}
            named = [root for root in cut if _plain(root) not in system]
            message = ("companion_registry: folder inventory stopped at %d entries in %s; owners deeper "
                       "there may be reported missing\n" % (DIRECTORY_CAP, "; ".join(named)))
            if named and message not in _WARNED:  # once per process, however the roots were spelled
                _WARNED.add(message)
                sys.stderr.write(message)
            _TRUNCATED[key] = cut
    return list(_INDEX_CACHE[key])


def index_truncated(search_roots):
    """True when the inventory for these roots hit DIRECTORY_CAP."""
    return _index_key(search_roots) in _TRUNCATED


def index_cut(search_roots):
    """The roots whose walk the cap stopped before it was complete."""
    return list(_TRUNCATED.get(_index_key(search_roots), []))


def _plain(path):
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _directory_index(search_roots):
    """Named tool roots first, then SYSTEM_ROOTS, each tier on its own budget.

    Within a tier every root is walked a level at a time, so one large root
    cannot use the whole budget before its neighbours' top levels are seen.
    """
    system = {_plain(os.path.expanduser(os.path.expandvars(root))) for root in SYSTEM_ROOTS}
    named = [root for root in search_roots if _plain(root) not in system]
    wide = [root for root in search_roots if _plain(root) in system]
    skip = {_plain(root) for root in named}  # walked already; not again from inside a profile folder
    seen, result, cut = set(), [], []
    for tier, avoid in ((named, ()), (wide, skip)):
        count, pending = 0, set()
        for root, candidate, unfinished in _walk_tier(tier, avoid):
            key = os.path.normcase(os.path.realpath(candidate))
            if key in seen:
                continue
            seen.add(key)
            result.append(candidate)
            count += 1
            if count >= DIRECTORY_CAP:
                pending = set(unfinished)
                break
        cut += [root for root in tier if root in pending]
    return result, cut


def _walk_tier(tier, avoid=(), depth=3):
    """(root, folder, roots not yet fully walked) for each root and its subfolders, a level at a time.

    Breadth-first and bounded: a moved owner is usually one level down, and a
    whole-drive walk is not worth the seconds it costs."""
    levels = [(root, [root]) for root in tier]
    unfinished = set(tier)
    for root in tier:
        yield root, root, unfinished
    for _ in range(depth):
        following = []
        for root, level in levels:
            nxt = []
            for parent in level:
                for name in sorted(_children(parent)):
                    candidate = os.path.join(parent, name)
                    if name.lower() in SKIP_DIRS or not os.path.isdir(candidate) or os.path.islink(candidate):
                        continue
                    if avoid and _plain(candidate) in avoid:
                        continue
                    nxt.append(candidate)
                    yield root, candidate, unfinished
            following.append((root, nxt))
            if not nxt:
                unfinished.discard(root)
        levels = following
    unfinished.clear()


def _is_checkout(path):
    return os.path.exists(os.path.join(path, ".git"))


def _pick(candidates):
    """The one live owner among several folders that carry its markers.

    An owner can legitimately exist twice: the git checkout it is developed in and
    the runtime its installer produced. The runtime is the copy to use. Two
    runtimes, or several checkouts and no runtime, stay ambiguous.
    """
    runtimes = [path for path in candidates if not _is_checkout(path)]
    if len(runtimes) == 1:
        return runtimes[0]
    if not runtimes and len(candidates) == 1:
        return candidates[0]
    return None


def checkouts(entry, directories):
    """Git checkouts named after this owner: where its source lives, wherever it was moved."""
    wanted = owner_names(entry)
    return [path for path in directories
            if _folder_key(os.path.basename(path.rstrip("/" + os.sep))) in wanted and _is_checkout(path)]


def doctor_command(entry, owner_root):
    """The owner doctor as argv plus working directory; None when it declares none.

    Returned as data so a caller passes it to a process API unquoted. Owner roots
    contain spaces, '!' and parentheses, and a shell string built from them is
    where those characters get mangled.
    """
    doctor = entry.get("doctor") or {}
    argv = doctor.get("entrypoint")
    if not isinstance(argv, list) or not argv or not owner_root:
        return None
    argv = list(argv)
    launcher = next((item["launcher"] for item in entry.get("launch") or []
                     if isinstance(item, dict) and item.get("name") == argv[0]), None)
    if argv[0] not in _INTERPRETERS and launcher:
        # A doctor named after the forge's own command runs that launcher file.
        path = os.path.normpath(os.path.join(owner_root, launcher.replace("/", os.sep)))
        ext = os.path.splitext(path)[1].lower()
        if ext == ".ps1":
            argv = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path] + argv[1:]
        elif ext == ".py":
            argv = ["python", path] + argv[1:]
        else:
            argv = [path] + argv[1:]
    if argv[0] in ("python", "python3"):
        # An owner that ships its own environment is diagnosed with that interpreter.
        for relative in (os.path.join(".venv", "Scripts", "python.exe"), os.path.join(".venv", "bin", "python")):
            own = os.path.join(owner_root, relative)
            if os.path.isfile(own):
                argv[0] = own
                break
    cwd = os.path.join(owner_root, doctor["cwd"]) if doctor.get("cwd") else owner_root
    plan = {"argv": argv, "cwd": cwd}
    if argv[0] in ("python", "python3") and len(argv) > 2 and argv[1] == "-m":
        # A src-layout package run from the root with the system interpreter: put
        # src on the import path instead of failing with ModuleNotFoundError.
        top = argv[2].split(".")[0]
        if not os.path.isdir(os.path.join(cwd, top)) and os.path.isdir(os.path.join(cwd, "src", top)):
            plan["env"] = {"PYTHONPATH": os.path.join(cwd, "src")}
    return plan


def discover(entry, search_roots, directories=None):
    """A valid explicit owner wins. Otherwise require one unique marker match."""
    markers = entry["markers"]
    env_root = os.environ.get(entry.get("root_env", ""), "")
    if env_root:
        env_root = os.path.expanduser(os.path.expandvars(env_root))
        if all(_marker_present(env_root, m) for m in markers):
            return env_root, [env_root], "environment"
    pointer = pointer_root(entry)
    if pointer and all(_marker_present(pointer, m) for m in markers):
        return pointer, [pointer], "owner-pointer"
    registered = entry.get("self_registered_at")
    if registered and all(_marker_present(registered, m) for m in markers):
        return registered, [registered], "self-registered"
    wanted = owner_names(entry)
    directories = directory_index(search_roots) if directories is None else directories
    candidates = [p for p in directories if _folder_key(os.path.basename(p.rstrip("\\/"))) in wanted
                  and all(_marker_present(p, m) for m in markers)]
    return _pick(candidates), candidates, "bounded-discovery"


def find(entry, search_roots):
    return discover(entry, search_roots)[0]


def status(search_roots, data=None, directories=None):
    data = data or load()
    report = {}
    directories = directory_index(search_roots) if directories is None else directories
    for cid, entry in sorted(data["companions"].items()):
        path, candidates, source = discover(entry, search_roots, directories)
        if path:
            state = "INSTALLED_UNVERIFIED"
        elif len(candidates) > 1:
            state = "AMBIGUOUS"
        else:
            # Only an exact owner-named folder counts as a half-install; the game folder must never
            # be mistaken for its Forge.
            wanted = owner_names(entry)
            path = next((p for p in directories if _folder_key(os.path.basename(p)) in wanted), None)
            state = "DISCOVERED" if path else "NOT_FOUND"
        sources = checkouts(entry, directories)
        doctor = (entry.get("doctor") or {}).get("entrypoint")
        report[cid] = {"state": state, "path": path, "title": entry["title"],
                       "repo": entry["repo"], "kind": entry["install"]["kind"],
                       "doctor": (entry.get("doctor") or {}).get("entrypoint"),
                       "ready": False, "evidence": "markers-only", "source": source,
                       # What would turn markers-only into verified evidence.
                       "verify_with": ("exit 0 from: %s (TOOLS/companion_doctor.py %s)" % (" ".join(doctor), cid)
                                       if isinstance(doctor, list) and doctor else
                                       "no doctor declared: run the owner's own check by hand"),
                       "candidates": candidates,
                       # Where the owner's source is developed, when that is one known place.
                       "source_path": sources[0] if len(sources) == 1 else None,
                       "source_candidates": sources if len(sources) > 1 else []}
    return report


def recommended_status(search_roots, data=None, directories=None):
    """Detect recommended third-party packs. Nothing here is installed or run by the bundle."""
    data = data or load()
    out = {}
    directories = directory_index(search_roots) if directories is None else directories
    for rid, entry in sorted((data.get("recommended") or {}).items()):
        path, candidates, source = discover(entry, search_roots, directories)
        out[rid] = {"state": "MARKERS_FOUND" if path else "NOT_FOUND", "path": path,
                    "title": entry["title"], "repo": entry["repo"], "pin": entry["pin"],
                    "license": entry["license"], "docs": entry["docs"], "ready": False,
                    "evidence": "markers-only"}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Detect installed companion owners (never installs)")
    ap.add_argument("--verify", action="store_true", help="report every companion's state")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--roots", action="append", default=[], help="extra directory to search")
    ap.add_argument("--print-doctor", metavar="ID", help="show the owner's own doctor command")
    ap.add_argument("--print-manifest", metavar="ID",
                    help="print this owner's entry as a %s for its own repository" % MANIFEST)
    args = ap.parse_args(argv)

    try:
        # --roots must reach self-registration as well as detection, or a forge
        # outside TOOL-ROOTS cannot be verified before anyone edits that file.
        data = load(search_roots=roots(args.roots)) if args.roots else load()
    except (OSError, RegistryError) as exc:
        print("registry invalid: %s" % exc)
        return 2

    if args.print_manifest:
        entry = data["companions"].get(args.print_manifest)
        if not entry:
            print("unknown companion %r" % args.print_manifest)
            return 2
        print(json.dumps({"schema": 1, "id": args.print_manifest, "entry": entry}, indent=1))
        return 0

    if args.print_doctor:
        entry = data["companions"].get(args.print_doctor)
        if not entry:
            print("unknown companion %r" % args.print_doctor)
            return 2
        cmd = (entry.get("doctor") or {}).get("entrypoint")
        if args.json:
            owner_root = find(entry, roots(args.roots))
            plan = doctor_command(entry, owner_root) or {"argv": None, "cwd": None}
            plan.update({"id": args.print_doctor, "root": owner_root})
            print(json.dumps(plan, indent=1))
            return 0
        print(" ".join(cmd) if isinstance(cmd, list) else (cmd or "no doctor declared"))
        return 0

    search_roots = roots(args.roots)
    directories = directory_index(search_roots)
    report = status(search_roots, data, directories)
    rec = recommended_status(search_roots, data, directories)
    if args.json:
        doc = {"companions": report,
               "recommended": rec,
               "self_registered": data.get("self_registered") or {},
               "local_skipped": data.get("local_skipped") or []}
        if index_truncated(search_roots):
            doc["warnings"] = ["folder inventory stopped at %d entries in %s; results may be incomplete"
                               % (DIRECTORY_CAP, "; ".join(index_cut(search_roots)))]
        print(json.dumps(doc, indent=1))
        return 0
    own = data.get("self_registered") or {}
    skills = {}
    try:
        import owner_skills
        skills = owner_skills.summary(owner_skills.machine_rows(report)[0])
    except (ImportError, OSError):
        pass
    for cid, row in report.items():
        print("%-16s %-10s %s" % (cid, row["state"], row["path"] or row["repo"]))
        if row["source_path"] and row["source_path"] != row["path"]:
            print("%-16s %-10s %s" % ("", "source", row["source_path"]))
        if cid in own:
            print("%-16s %-10s %s" % ("", "manifest", os.path.join(own[cid], MANIFEST)))
        if cid in skills:
            print("%-16s %-10s %s" % ("", "skill", skills[cid]))
    for line in data.get("local_skipped") or []:
        print("%-16s %-10s %s" % ("", "skipped", line))
    if rec:
        print()
        for rid, row in rec.items():
            print("%-16s %-10s %s" % (rid, row["state"], row["path"] or row["repo"] + "@" + row["pin"][:7]))
    counts = {}
    for row in report.values():
        counts[row["state"]] = counts.get(row["state"], 0) + 1
    print("\n" + ", ".join("%s=%d" % (k, v) for k, v in sorted(counts.items())))
    if counts.get("INSTALLED_UNVERIFIED"):
        print("INSTALLED_UNVERIFIED = markers found, no doctor run; exit 0 from the owner doctor verifies it: "
              "TOOLS/companion_doctor.py [ID] runs it, --print-doctor ID --json shows the command")
    return 0


if __name__ == "__main__":
    sys.exit(main())
