"""Upstream watch: has anything the bundle or a forge depends on moved upstream?

A forge that reads a local clone, a release or a package declares it in an
`upstreams.json` at its root. The bundle has one too, for the engines and tools it writes
about; what it installs is pinned in BUNDLED-TOOLS/CATALOG.json and is not repeated there.
`scan` checks all of them (plus each forge's own latest release), writes one
cache, and `hint` turns the cache into one line for the prompt hook. Nothing here
updates anything: adopting an update is the owner's documented procedure.

    python TOOLS/upstream_watch.py scan [--root DIR ...] [--offline] [--timeout 8] [--no-catalog]
    python TOOLS/upstream_watch.py report [--full]
    python TOOLS/upstream_watch.py hint [--max-age-hours 24]
    python TOOLS/upstream_watch.py drop-lessons
    python TOOLS/upstream_watch.py validate <forge root>

Every subcommand takes --json. A check that fails (no network, no gh, a timeout)
is `unknown` with its reason, never `current`. A discovered forge without an
upstreams.json is `undeclared`, never "up to date".

upstreams.json (schema 1):
    {"schema": 1, "owner": "asset-forge", "upstreams": [
      {"id": "blender-skills", "kind": "git-clone", "source": "https://github.com/EL4CTEO/blender-skills",
       "path": "blender-skills", "tested": "2.1.1", "adopt": "docs/UPSTREAM-EVALUATIONS.md"}]}
kinds: git-clone, github-release, github-commit, pypi, npm, nuget, unity, manual.
unity takes `editor` (newest final release), `cli` (the command line tool) or a com.unity package.
`"newest": true` on a github-release reads every published release, pre-releases included: the highest
version, of two equal ones the later. Use it where GitHub's `latest` badge or the tags do not give the order.

The cache is %LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle\\state\\upstream-watch.json
(UABS_UPSTREAM_CACHE overrides it). `hint` never touches the network: when the
cache is missing or old it starts `scan --drop-lessons` as a detached process with
no window and returns at once.
"""

import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = "upstreams.json"
COMPANION = "uabs-companion.json"
KINDS = ("git-clone", "github-release", "github-commit", "pypi", "npm", "nuget", "unity", "manual")
FIELDS = {"id", "kind", "source", "path", "path_env", "tested", "adopt", "note", "range", "newest", "hold", "hold_at"}
STATUSES = ("pending", "unknown", "absent", "held", "manual", "current")
ORIGIN_ORDER = {"self": 0, "manifest": 1, "catalog": 2}
REPORT_BYTES = 8000
HINT_CHARS = 300
SPAWN_THROTTLE = 30 * 60
REPO_RE = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")
PACKAGE_RE = re.compile(r"^(?:@[A-Za-z0-9._-]+/)?[A-Za-z0-9._-]+$")
UNITY_RE = re.compile(r"^(?:editor|cli|com\.unity\.[a-z0-9][a-z0-9.-]*)$")
UNITY_FINAL_RE = re.compile(r"(?<![0-9A-Za-z.])(\d+)\.(\d+)\.(\d+)f(\d+)(?![0-9A-Za-z])")
ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


class GhMissing(OSError):
    pass


class PackageGone(LookupError):
    """The registry says the package (or its latest release) is gone or yanked."""


# ---------------------------------------------------------------- paths and privacy

def cache_path():
    given = os.environ.get("UABS_UPSTREAM_CACHE", "").strip()
    if given:
        return given
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "Ultimate-AI-Starter-Bundle", "state", "upstream-watch.json")


def _placeholders():
    pairs = []
    for var in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME"):
        value = (os.environ.get(var) or "").rstrip("\\/")
        if len(value) > 3:
            pairs.append((value, "%" + ("USERPROFILE" if var == "HOME" else var) + "%"))
    home = os.path.expanduser("~").rstrip("\\/")
    if len(home) > 3:
        pairs.append((home, "%USERPROFILE%"))
    return sorted(set(pairs), key=lambda pair: -len(pair[0]))


def redact(text):
    """No user-profile path, credential or token in anything this tool prints."""
    out = str(text)
    for value, name in _placeholders():
        for variant in {value, value.replace("\\", "/"), value.replace("/", "\\"), value.replace("\\", "\\\\")}:
            out = re.sub(re.escape(variant), lambda _m, n=name: n, out, flags=re.IGNORECASE)
    out = re.sub(r"(?i)\b[A-Z]:(?:\\\\|[\\/])Users(?:\\\\|[\\/])[^\\/\s\"'%]+", "%USERPROFILE%", out)
    out = re.sub(r"(?i)(?<![\w.])/(?:[a-z]/)?(?:Users|home)/[^/\s\"']+", "%USERPROFILE%", out)
    out = re.sub(r"(?i)(https?://)[^/\s@]+@", r"\1", out)
    return re.sub(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", "<token>", out)


def _redact_doc(value):
    if isinstance(value, dict):
        return {k: _redact_doc(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_doc(v) for v in value]
    return redact(value) if isinstance(value, str) else value


def _clean_source(source):
    return re.sub(r"(?i)(https?://)[^/\s@]+@", r"\1", str(source or ""))


_CREDENTIAL_RE = re.compile(r"""[^\s/@'"]+:[^\s/@'"]+@""")


def _mask(value):
    """user:secret@ never reaches a message, the cache or a lesson, in a URL or out of one."""
    if isinstance(value, str):
        return _CREDENTIAL_RE.sub("***@", value)
    if isinstance(value, list):
        return [_mask(v) for v in value]
    if isinstance(value, dict):
        return {k: _mask(v) for k, v in value.items()}
    return value


def _rel(path, root):
    try:
        rel = os.path.relpath(path, root)
    except ValueError:
        return redact(path)
    return rel.replace("\\", "/")


def _short(text, limit):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _iso(stamp):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp))


# ---------------------------------------------------------------- versions

def version_key(text):
    """(numbers with trailing zeros dropped, 1 for a release / 0 for a pre-release), or None.

    The first number group not glued to a word: v1.10, cli-v4.5.2, Ghidra_12.2_build,
    nightly-01473-c79b (a pre-release of 1473). A tag with no number ('CodeWalker') is None.
    A final Unity release (6000.7.1f1) counts with all four numbers."""
    unity = UNITY_FINAL_RE.search(str(text or ""))
    if unity:
        return tuple(int(part) for part in unity.groups()), 1
    m = re.search(r"(?<![0-9A-Za-z])[vV]?(\d+(?:\.\d+)*)(?![0-9A-Za-z])((?:[-+][0-9A-Za-z.+-]*)?)",
                  str(text or "").strip().replace("_", "-"))
    if not m:
        return None
    nums = [int(part) for part in m.group(1).split(".")]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    suffix = (m.group(2) or "").lower()
    release = not suffix or suffix.startswith("+") or suffix.strip("-") in ("build", "stable", "final", "release", "ga", "lts")
    return tuple(nums), 1 if release else 0


def compare(tested, latest):
    """-1 when latest is newer, 0 the same, 1 when tested is ahead; None when not comparable."""
    a, b = str(tested or "").strip(), str(latest or "").strip()
    if a.lstrip("vV") == b.lstrip("vV") and a:
        return 0
    ka, kb = version_key(a), version_key(b)
    if ka is None or kb is None:
        return None
    return (ka > kb) - (ka < kb)


def newest_tag(tags):
    keyed = [(version_key(t), t) for t in tags if version_key(t)]
    stable = [item for item in keyed if item[0][1] == 1]
    pool = stable or keyed
    return max(pool)[1] if pool else None


# ---------------------------------------------------------------- I/O seams (tests replace these)

def run(argv, timeout, cwd=None):
    """(exit code, stdout, stderr). Never opens a window or prompts for credentials."""
    import subprocess
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GH_PROMPT_DISABLED="1",
               GH_NO_UPDATE_NOTIFIER="1", GIT_ASKPASS="", SSH_ASKPASS="")
    flags = CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                            errors="replace", cwd=cwd, env=env, creationflags=flags, start_new_session=os.name != "nt")
    try:
        out, err = proc.communicate(timeout=timeout)
        return proc.returncode, out, err
    except subprocess.TimeoutExpired:
        # git's network helper is a child of git and holds the same pipes: ending git alone waits for the helper.
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], check=False, capture_output=True, creationflags=flags)
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
        try:
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        return 124, "", f"timed out after {timeout}s"


def _auditor(bundle_root=None):
    """TOOLS/audit_catalog_versions.py of the bundle checkout, or None."""
    root = bundle_root or find_bundle_root()
    if not root:
        return None
    tools = os.path.join(root, "TOOLS")
    if not os.path.isfile(os.path.join(tools, "audit_catalog_versions.py")):
        return None
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        import audit_catalog_versions
    except Exception:  # noqa: BLE001 - a broken auditor means "catalog unavailable", never a crash
        return None
    return audit_catalog_versions


def _why(exc):
    hidden = "404" in str(exc)
    return _short(f"{type(exc).__name__}: {exc}", 140 if hidden else 200) + (" (gone, or not visible to this GitHub account)" if hidden else "")


def fetch_json(url, timeout):
    """One registry document over HTTPS (the catalog auditor's fetch when it is present)."""
    aud = _auditor()
    if aud is not None:
        return aud.get_json(url, timeout)
    import urllib.request
    request = urllib.request.Request(url, headers={"User-Agent": "Ultimate-AI-Starter-Bundle-upstream-watch"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def gh_api(path, timeout):
    import shutil
    if not shutil.which("gh"):
        raise GhMissing("gh is not installed")
    code, out, err = run(["gh", "api", path], timeout)
    if code == 4 or (code and "gh auth login" in (err or out)):
        raise GhMissing("gh is not signed in")
    if code != 0:
        raise RuntimeError(f"gh api {path}: {_short(err or out, 160)}")
    return json.loads(out)


def _releases(path, timeout):
    try:
        return gh_api(path, timeout)
    except GhMissing:
        return fetch_json("https://api.github.com/" + path, timeout)


def newest_release(repo, timeout):
    """Tag of the highest version published here, pre-releases included; of two equal ones the later."""
    rows = [(version_key(r.get("tag_name")), str(r.get("published_at") or ""), str(r.get("tag_name")))
            for r in _releases(f"repos/{repo}/releases?per_page=50", timeout) if not r.get("draft")]
    rows = [row for row in rows if row[0]]
    if not rows:
        raise ValueError(f"no release with a version for {repo}")
    return max(rows)[2]


def latest_release(repo, timeout):
    data = _releases(f"repos/{repo}/releases/latest", timeout)
    tag = str((data or {}).get("tag_name") or "")
    if not tag:
        raise ValueError(f"no release tag for {repo}")
    return tag


def registry_latest(kind, name, timeout):
    from urllib.error import HTTPError
    from urllib.parse import quote
    encoded = quote(name, safe="@") if kind == "npm" else quote(name, safe="")
    url = (f"https://registry.npmjs.org/{encoded}/latest" if kind == "npm"
           else f"https://pypi.org/pypi/{encoded}/json")
    try:
        doc = fetch_json(url, timeout)
    except HTTPError as exc:
        if exc.code in (404, 410):
            raise PackageGone(f"{kind} has no package {name} (HTTP {exc.code})") from exc
        raise
    if kind == "npm":
        return str(doc["version"])
    if doc["info"].get("yanked"):
        raise PackageGone(f"{name} {doc['info']['version']} is yanked on PyPI")
    return str(doc["info"]["version"])


def nuget_latest(name, timeout):
    doc = fetch_json(f"https://api.nuget.org/v3-flatcontainer/{name.lower()}/index.json", timeout)
    return newest_tag(doc["versions"]) or ""


def unity_latest(source, timeout):
    """Unity's own release service, download manifest or package registry."""
    if source == "cli":
        return str(fetch_json("https://public-cdn.cloud.unity3d.com/hub/prod/cli/latest.json", timeout)["version"])
    if source != "editor":
        return str(fetch_json(f"https://packages.unity.com/{source}", timeout)["dist-tags"]["latest"])
    doc = fetch_json("https://services.api.unity.com/unity/editor/release/v1/releases?limit=25&order=RELEASE_DATE_DESC",
                     timeout)
    final = [r["version"] for r in doc["results"] if UNITY_FINAL_RE.fullmatch(r["version"])]
    if not final:
        raise ValueError("no final release among the newest Unity releases")
    return max(final, key=version_key)


def is_range(up):
    """A floor (the forge requires >= tested), not an exact pin: `range: true` or a note saying 'range pin'."""
    return up.get("range") is True or bool(re.search(r"(?i)\brange[- ]pin", str(up.get("note") or "")))


def ls_remote(source, timeout):
    """(default-branch head sha, [tag names]) without fetching anything."""
    code, out, err = run(["git", "ls-remote", source, "HEAD", "refs/tags/*"], timeout)
    if code != 0:
        raise RuntimeError("git ls-remote failed: " + _short(err or out or f"exit {code}", 160))
    head, tags = None, []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        sha, ref = parts
        if ref == "HEAD":
            head = sha
        elif ref.startswith("refs/tags/") and not ref.endswith("^{}"):
            tags.append(ref[len("refs/tags/"):])
    if not head:
        raise RuntimeError("the remote reports no default-branch HEAD")
    return head, tags


def github_head(repo, timeout):
    return ls_remote(f"https://github.com/{repo}.git", timeout)[0]


# ---------------------------------------------------------------- schema

def validate(doc):
    """Problems with an upstreams.json document; an empty list means valid."""
    if not isinstance(doc, dict):
        return ["the document must be a JSON object"]
    problems = []
    if doc.get("schema") != 1:
        problems.append("schema must be 1")
    if not isinstance(doc.get("owner"), str) or not doc.get("owner", "").strip():
        problems.append("owner must be a non-empty string")
    rows = doc.get("upstreams")
    if not isinstance(rows, list):
        return problems + ["upstreams must be a list"]
    seen = set()
    for index, row in enumerate(rows):
        where = f"upstreams[{index}]"
        if not isinstance(row, dict):
            problems.append(where + ": not an object")
            continue
        uid = row.get("id")
        if not isinstance(uid, str) or not uid.strip():
            problems.append(where + ": id must be a non-empty string")
        else:
            where = f"upstreams[{index}] ({uid})"
            if uid in seen:
                problems.append(where + ": id is declared twice")
            seen.add(uid)
        extra = sorted(set(row) - FIELDS)
        if extra:
            problems.append(where + ": unknown field(s) " + ", ".join(extra))
        for key in FIELDS - {"id", "range", "newest"}:
            if key in row and not isinstance(row[key], str):
                problems.append(where + f": {key} must be a string")
        if "range" in row and not isinstance(row["range"], bool):
            problems.append(where + ": range must be true or false")
        if row.get("range") is True and row.get("kind") not in ("github-release", "pypi", "npm"):
            problems.append(where + ": range applies to github-release, pypi and npm only")
        if "newest" in row and not isinstance(row["newest"], bool):
            problems.append(where + ": newest must be true or false")
        elif row.get("newest") and (row.get("kind") != "github-release" or row.get("range")):
            problems.append(where + ": newest applies to github-release only, without range")
        kind = row.get("kind")
        if kind not in KINDS:
            problems.append(where + ": kind {!r} is not one of {}".format(kind, ", ".join(KINDS)))
            continue
        source = row.get("source") if isinstance(row.get("source"), str) else ""
        tested = row.get("tested") if isinstance(row.get("tested"), str) else ""
        if kind != "manual" and not source.strip():
            problems.append(where + f": source is required for {kind}")
        if re.search(r"(?i)https?://[^/\s@]+@", source):
            problems.append(where + ": source must not carry credentials")
        if kind not in ("git-clone", "manual") and not tested.strip():
            problems.append(where + f": tested is required for {kind}")
        if kind in ("github-release", "github-commit") and source and not REPO_RE.match(source):
            problems.append(where + f": source must be owner/repo, got {source!r}")
        if kind in ("pypi", "npm", "nuget") and source and not PACKAGE_RE.match(source):
            problems.append(where + f": source {source!r} is not a package name")
        if kind == "unity" and source and not UNITY_RE.match(source):
            problems.append(where + f": source must be editor, cli or a com.unity package, got {source!r}")
        if kind == "github-commit" and tested and not SHA_RE.match(tested):
            problems.append(where + ": tested must be a commit sha (7-40 hex)")
        if kind == "git-clone":
            path, env = row.get("path"), row.get("path_env")
            if not (isinstance(path, str) and path.strip()) and not (isinstance(env, str) and env.strip()):
                problems.append(where + ": git-clone needs path or path_env")
            if isinstance(env, str) and env and not ENV_RE.match(env):
                problems.append(where + ": path_env must be an environment variable name")
    return _mask(problems)


def load_manifest(root):
    """(document or None, problems). A missing file is (None, [])."""
    path = os.path.join(root, MANIFEST)
    if not os.path.isfile(path):
        return None, []
    try:
        with open(path, encoding="utf-8-sig") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        return None, [f"{MANIFEST} is not readable JSON: {exc}"]
    return doc, validate(doc)


# ---------------------------------------------------------------- checks

def _row(owner, root, origin, **fields):
    row = {"owner": owner, "owner_root": root, "origin": origin, "id": "", "kind": "", "source": "",
           "tested": "", "local": "", "latest": "", "status": "unknown", "adopt": "", "reason": "",
           "target": ""}
    row.update(fields)
    row["source"] = _clean_source(row["source"])
    return row


def _by_range(row, tested, latest):
    """A range pin is satisfied by anything at or above its floor."""
    row["latest"] = latest
    order = compare(tested, latest)
    if order is None:
        row.update(status="unknown", reason=f"cannot compare {tested!r} with {latest!r}")
    elif order > 0:
        row.update(status="pending", reason=f"upstream latest {latest} is below the range floor {tested}")
    else:
        row.update(status="current", reason=f"in range (>= {tested})")
    return row


def _by_version(row, tested, latest, exact=False):
    """exact: the same number under another tag is an update too (nov-2026, dec-2026)."""
    row["latest"] = latest
    order = compare(tested, latest)
    if exact and order == 0 and tested.lstrip("vV") != latest.lstrip("vV"):
        order = -1
    if order is None:
        row.update(status="unknown", reason=f"cannot compare {tested!r} with {latest!r}")
    elif order < 0:
        row.update(status="pending", reason=f"upstream {latest} is newer than tested {tested}")
    else:
        row.update(status="current", reason="")
    return row


def check_upstream(up, owner, root, timeout, offline):
    kind = up["kind"]
    row = _row(owner, root, "manifest", id=up["id"], kind=kind, source=up.get("source", ""),
               tested=up.get("tested", ""), adopt=up.get("adopt", ""), note=up.get("note", ""),
               target="{}:{}".format(MANIFEST, up["id"]))
    if kind in ("github-release", "pypi", "npm") and is_range(up):
        row["range"] = True
    try:
        if kind == "manual":
            row.update(status="manual", reason=up.get("note") or "no machine-readable source")
        elif kind == "git-clone":
            _check_clone(row, up, root, timeout, offline)
        elif offline:
            row.update(status="unknown", reason="offline: not checked")
        elif kind == "github-release" and up.get("newest"):
            _by_version(row, row["tested"], newest_release(up["source"], timeout), exact=True)
        elif kind in ("nuget", "unity"):
            _by_version(row, row["tested"], (nuget_latest if kind == "nuget" else unity_latest)(up["source"], timeout))
        elif kind == "github-release":
            (_by_range if row.get("range") else _by_version)(row, row["tested"], latest_release(up["source"], timeout))
        elif kind in ("pypi", "npm"):
            (_by_range if row.get("range") else _by_version)(row, row["tested"],
                                                             registry_latest(kind, up["source"], timeout))
        elif kind == "github-commit":
            head = github_head(up["source"], timeout)
            row["latest"] = head[:12]
            same = head.lower().startswith(row["tested"].lower())
            row.update(status="current" if same else "pending",
                       reason="" if same else f"default branch is at {head[:12]}")
    except PackageGone as exc:
        # Gone or yanked upstream: a range pin has nothing left to satisfy it.
        row.update(status="pending" if row.get("range") else "unknown", reason=_short(str(exc), 200))
    except Exception as exc:  # noqa: BLE001 - any failure is unknown, never current
        row.update(status="unknown", reason=_why(exc))
    return _apply_hold(row, up)


def _apply_hold(row, up):
    """A declared hold keeps a pending update out of the pending list.

    `hold` is the owner's reason for staying on `tested`. With `hold_at` (the upstream
    version the hold was decided against) the hold lapses when upstream moves again, so a
    hold never hides a release nobody looked at; without it the hold stands until removed.
    """
    hold = str(up.get("hold") or "").strip()
    if not hold or row.get("status") != "pending":
        return row
    seen = str(up.get("hold_at") or "").strip().lstrip("vV").lower()
    latest = str(row.get("latest") or "").strip().lstrip("vV").lower()
    if seen and latest and not (latest.startswith(seen) or seen.startswith(latest)):
        row["reason"] = _short(f"held at {up['hold_at']} ({hold}); upstream moved to {row['latest']}: recheck the hold", 200)
        return row
    row.update(status="held", reason=_short(hold, 200))
    return row


def _check_clone(row, up, root, timeout, offline):
    # The variable wins when it is set; the declared path is the fallback.
    path = os.environ.get(up["path_env"], "").strip() if up.get("path_env") else ""
    path = path or (up.get("path") or "").strip()
    if not path:
        row.update(status="absent", reason="{} is not set".format(up["path_env"]))
        return
    path = os.path.expanduser(os.path.expandvars(path))
    if not os.path.isabs(path):
        path = os.path.normpath(os.path.join(root, path))
    row["path"] = _rel(path, root)
    if not os.path.isdir(path):
        row.update(status="absent", reason="no folder at {}".format(row["path"]))
        return
    code, out, err = run(["git", "-C", path, "rev-parse", "--show-toplevel"], timeout)
    if code != 0 or not out.strip():
        row.update(status="unknown", reason=f"not a Git checkout: {_short(err or out, 120)}")
        return
    if _key(out.strip()) != _key(path):
        # A folder inside another checkout (a source download in vendor/) has no HEAD of its own.
        row.update(status="unknown", reason=f"{row['path']} is not a Git checkout of its own, so its revision is unknown")
        return
    code, out, err = run(["git", "-C", path, "rev-parse", "HEAD"], timeout)
    if code != 0 or not out.strip():
        row.update(status="unknown", reason=f"no commit checked out: {_short(err or out, 120)}")
        return
    local = out.strip()
    row["local"] = local[:12]
    if not row["tested"]:
        code, out, _ = run(["git", "-C", path, "describe", "--tags", "--always"], timeout)
        row["tested"] = out.strip() if code == 0 and out.strip() else local[:12]
    if offline:
        row.update(status="unknown", reason="offline: not checked")
        return
    head, tags = ls_remote(up["source"], timeout)
    row["remote"] = head[:12]
    latest = newest_tag(tags) or head[:12]
    if latest.lstrip("vV") == row["tested"].lstrip("vV") and head != local:
        latest = head[:12]
    row["latest"] = latest
    if head == local:
        row.update(status="current", reason="")
        return
    ahead = run(["git", "-C", path, "merge-base", "--is-ancestor", head, local], timeout)[0] == 0
    if ahead:
        row.update(status="current", reason="local HEAD contains the remote HEAD")
    else:
        row.update(status="pending", reason=f"local HEAD {local[:12]}, remote HEAD {head[:12]}")


def _companion(root):
    try:
        with open(os.path.join(root, COMPANION), encoding="utf-8-sig") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("entry"), dict) else None


def _entrypoint(value):
    if isinstance(value, dict):
        value = value.get("entrypoint")
    if isinstance(value, list):
        return " ".join(str(part) for part in value)
    return str(value) if value else ""


def _contains_release(root, source, tag, timeout):
    """True when the checkout holds the commit of this release, also when its tag was never fetched."""
    ref = "refs/tags/" + tag
    code, out, _ = run(["git", "ls-remote", f"https://github.com/{source}.git", ref, ref + "^{}"], timeout)
    shas = [line.split()[0] for line in out.splitlines() if line.strip()] if code == 0 else []
    # An annotated tag lists its commit last.
    return bool(shas) and run(["git", "-C", root, "merge-base", "--is-ancestor", shas[-1], "HEAD"], timeout)[0] == 0


def check_self(owner, root, timeout, offline):
    """The forge's own newest local tag against its latest GitHub release; None when it has neither."""
    doc = _companion(root)
    if not doc or not os.path.exists(os.path.join(root, ".git")):
        return None
    entry = doc["entry"]
    repo = str(entry.get("repo") or entry.get("repository") or "")
    m = re.match(r"(?i)^https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$", repo)
    if not m:
        return None
    code, out, _ = run(["git", "-C", root, "tag", "--list"], timeout)
    tag = newest_tag(out.split()) if code == 0 else None
    if not tag:
        return None
    source = f"{m.group(1)}/{m.group(2)}"
    adopt = _entrypoint(entry.get("update")) or _entrypoint(entry.get("install")) or "the owner's update procedure"
    row = _row(owner, root, "self", id=owner, kind="self", source=source, tested=tag, adopt=adopt,
               target="release:" + source)
    if offline:
        row.update(status="unknown", reason="offline: not checked")
        return row
    try:
        _by_version(row, tag, latest_release(source, timeout))
        # A release workflow makes the tag on GitHub, so the checkout it was made from may not have it.
        if row["status"] == "pending" and _contains_release(root, source, row["latest"], timeout):
            row.update(status="current", tested=row["latest"], reason="the checkout contains this release")
    except Exception as exc:  # noqa: BLE001 - one failing check is reported, never fatal
        row.update(status="unknown", reason=_why(exc))
    return row


# ---------------------------------------------------------------- bundle catalog

def find_bundle_root():
    """This checkout, or (installed copy) the pack the install record names."""
    parent = os.path.dirname(HERE)
    if os.path.isfile(os.path.join(parent, "BUNDLED-TOOLS", "CATALOG.json")) and \
            os.path.isfile(os.path.join(HERE, "audit_catalog_versions.py")):
        return parent
    try:
        with open(os.path.join(parent, "install-state.json"), encoding="utf-8-sig") as fh:
            pack = json.load(fh).get("pack_root")
    except (OSError, ValueError, AttributeError):
        return None
    if isinstance(pack, str) and os.path.isfile(os.path.join(pack, "BUNDLED-TOOLS", "CATALOG.json")) and \
            os.path.isfile(os.path.join(pack, "TOOLS", "audit_catalog_versions.py")):
        return pack
    return None


def catalog_row(result, bundle_root):
    """One audit_catalog_versions result as a watch row."""
    pid = str(result.get("id"))
    component = pid.split(":", 1)[0]
    status = result.get("status")
    row = _row("bundle", bundle_root, "catalog", id=pid, kind="catalog", source=result.get("source", ""),
               tested=str(result.get("pinned") or ""), latest=str(result.get("latest") or ""),
               adopt=f"python TOOLS/audit_catalog_versions.py --verify {component} --apply",
               target="BUNDLED-TOOLS/CATALOG.json:" + pid)
    if status == "current":
        row["status"] = "current"
    elif status == "stale" and result.get("declined"):
        row.update(status="held", reason="declined: " + _short(result["declined"], 200))
    elif status == "stale" and result.get("owner"):
        row.update(status="held", reason="updated by its owner: " + str(result["owner"]))
    elif status == "stale":
        row.update(status="pending", reason="pin {}, upstream {}".format(row["tested"], row["latest"]))
    elif status == "held":
        row.update(status="held", reason=_short(result.get("hold") or "held", 200))
    elif status == "skipped":
        row.update(status="manual", reason=result.get("error") or "no version source")
    else:
        row.update(status="unknown", reason=_short(result.get("error") or "registry unavailable", 200))
    return row


def catalog_tasks(bundle_root, timeout, offline):
    """(list of callables returning rows, note)."""
    aud = _auditor(bundle_root)
    if aud is None:
        return [], "catalog auditor not found"
    try:
        with open(os.path.join(bundle_root, "BUNDLED-TOOLS", "CATALOG.json"), encoding="utf-8-sig") as fh:
            catalog = json.load(fh)
    except (OSError, ValueError) as exc:
        return [], f"catalog unreadable: {exc}"
    tasks = []
    for component in catalog.get("components", []):
        if not component.get("version") or component.get("install") == "bundle-source":
            continue
        if offline:
            for tid, pin, src in aud.version_targets(component):
                tasks.append(lambda tid=tid, pin=pin, src=src: [catalog_row(
                    {"id": tid, "pinned": pin, "source": "{}:{}".format(*src) if src else "", "status": "error",
                     "error": "offline: not checked"}, bundle_root)])
        else:
            tasks.append(lambda c=component: [catalog_row(r, bundle_root) for r in aud.audit({"components": [c]}, timeout)])
    return tasks, "checked" if not offline else "offline"


# ---------------------------------------------------------------- discovery

def _key(path):
    return os.path.normcase(os.path.realpath(path))


def discover_forges(extra_roots=(), discover=True):
    """([{owner, root}], warnings): the bundle, registry owners found on this machine and explicit roots."""
    forges, warnings = {}, []
    for root in extra_roots:
        if not os.path.isdir(root):
            warnings.append(f"--root {redact(root)} is not a folder")
            continue
        owner = None
        doc, _ = load_manifest(root)
        if isinstance(doc, dict) and isinstance(doc.get("owner"), str) and doc["owner"].strip():
            owner = doc["owner"].strip()
        companion = _companion(root)
        owner = owner or (companion or {}).get("id") or os.path.basename(os.path.normpath(root))
        forges[_key(root)] = {"owner": str(owner), "root": os.path.abspath(root)}
    if discover:
        bundle = find_bundle_root()
        if bundle and _key(bundle) not in forges:
            forges[_key(bundle)] = {"owner": "bundle", "root": bundle}
        try:
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import companion_registry
            search = companion_registry.roots()
            data = companion_registry.load(search_roots=search)
            for cid, row in companion_registry.status(search, data).items():
                # The same choice field_report.resolve_owner makes: the checkout, else the install.
                root = row.get("source_path") or row.get("path")
                if root and os.path.isdir(root) and _key(root) not in forges:
                    forges[_key(root)] = {"owner": cid, "root": root}
        except Exception as exc:  # noqa: BLE001 - one failing check is reported, never fatal
            warnings.append(_short(f"forge discovery failed: {type(exc).__name__}: {exc}", 200))
    return sorted(forges.values(), key=lambda f: f["owner"].lower()), warnings


# ---------------------------------------------------------------- cache

def read_cache(path=None):
    try:
        with open(path or cache_path(), encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("rows"), list):
        return None
    # A cache edited by hand or cut short by a crash must never break a report or a prompt.
    doc["rows"] = [r for r in doc["rows"] if isinstance(r, dict)]
    try:
        doc["scanned_at"] = float(doc.get("scanned_at") or 0)
    except (TypeError, ValueError):
        doc["scanned_at"] = 0.0
    for key in ("undeclared", "warnings"):
        doc[key] = [str(x) for x in doc.get(key, [])] if isinstance(doc.get(key), list) else []
    doc["invalid"] = [{"owner": str(x.get("owner")), "problems": [str(p) for p in x.get("problems", [])
                                                                 if isinstance(x.get("problems"), list)]}
                      for x in (doc.get("invalid") if isinstance(doc.get("invalid"), list) else [])
                      if isinstance(x, dict)]
    if not isinstance(doc.get("lessons_dropped"), dict):
        doc["lessons_dropped"] = {}
    moved = doc.get("codex_agents")
    if not (isinstance(moved, dict) and isinstance(moved.get("changed"), list) and isinstance(moved.get("at"), (int, float))):
        doc["codex_agents"] = None
    return doc


def write_cache(doc, path=None):
    path = path or cache_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(_mask(doc), fh, indent=1)
        fh.write("\n")
    os.replace(tmp, path)


def _carry_forward(rows, previous):
    """Offline: keep the last network answer for a row whose local facts did not change."""
    if not previous:
        return rows
    old = {(r.get("owner"), r.get("id"), r.get("kind"), r.get("source")): r for r in previous.get("rows", [])}
    when = _iso(float(previous.get("scanned_at") or 0))
    for row in rows:
        prior = old.get((row["owner"], row["id"], row["kind"], row["source"]))
        if row["status"] != "unknown" or not row["reason"].startswith("offline") or not prior:
            continue
        if prior.get("status") in ("pending", "current", "held", "manual") and prior.get("tested") == row["tested"] \
                and prior.get("local", "") == row.get("local", ""):
            row.update(status=prior["status"], latest=prior.get("latest", ""),
                       reason=f"offline; as of the scan at {when}")
    return rows


# ---------------------------------------------------------------- scan

def scan(roots=(), offline=False, timeout=8, catalog=True, discover=True, now=None, path=None):
    """Check everything, write the cache, return the cache document."""
    from concurrent.futures import ThreadPoolExecutor
    started = time.time() if now is None else now
    path = path or cache_path()
    previous = read_cache(path) or {}
    forges, warnings = discover_forges(roots, discover)
    tasks, undeclared, invalid = [], [], []
    for forge in forges:
        owner, root = forge["owner"], forge["root"]
        doc, problems = load_manifest(root)
        if doc is None and not problems:
            undeclared.append(owner)
        elif problems:
            invalid.append({"owner": owner, "problems": problems[:20]})
            tasks.append(lambda o=owner, r=root, p=problems: [_row(
                o, r, "manifest", id=MANIFEST, kind="manifest", status="unknown",
                reason=_short("invalid {}: {}".format(MANIFEST, "; ".join(p)), 300), target=MANIFEST)])
        else:
            for up in doc["upstreams"]:
                declared = doc["owner"].strip()
                tasks.append(lambda u=up, o=declared, r=root: [check_upstream(u, o, r, timeout, offline)])
        tasks.append(lambda o=owner, r=root: [x for x in [check_self(o, r, timeout, offline)] if x])
    catalog_note = "skipped (--no-catalog)"
    bundle_root = None
    if catalog:
        bundle_root = find_bundle_root()
        if bundle_root:
            more, catalog_note = catalog_tasks(bundle_root, timeout, offline)
            tasks += more
        else:
            catalog_note = "bundle checkout not found"
    rows = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for result in pool.map(lambda task: _safe(task), tasks):
            rows.extend(result)
    if offline:
        rows = _carry_forward(rows, previous)
    # A partial scan (one forge, or without the catalog) refreshes what it looked at and keeps the
    # rest of the last full answer: it never makes unwatched updates disappear from the hint.
    partial = bool(previous) and (not catalog or not discover)
    if partial:
        # The catalog's rows say nothing about the bundle's own upstreams.json.
        seen = {str(f["owner"]).lower() for f in forges} | {
            str(r.get("owner")).lower() for r in rows if r.get("origin") != "catalog"}
        for old in previous.get("rows", []):
            from_catalog = old.get("origin") == "catalog"
            if (from_catalog and not catalog) or \
                    (not from_catalog and not discover and str(old.get("owner")).lower() not in seen):
                rows.append(old)
        if not discover:
            undeclared += [o for o in previous.get("undeclared", []) if o.lower() not in seen]
            invalid += [x for x in previous.get("invalid", []) if x["owner"].lower() not in seen]
        if not catalog:
            catalog_note = "{} (kept from the scan at {})".format(
                previous.get("catalog") or "not scanned", previous.get("scanned") or "?")
    rows.sort(key=_order)
    full_at = float(previous.get("scanned_at") or 0) if partial else started
    doc = {"schema": 1, "scanned_at": full_at, "scanned": _iso(full_at), "offline": bool(offline),
           "partial_at": _iso(started) if partial else "",
           "duration_s": round(time.time() - started, 1) if now is None else 0.0,
           "catalog": catalog_note, "rows": rows, "undeclared": sorted(set(undeclared), key=str.lower),
           "invalid": invalid, "warnings": warnings,
           "lessons_dropped": previous.get("lessons_dropped") or {}}
    # A full scan only: one forge's own check has no business with Codex.
    doc["codex_agents"] = (_codex_agents(started) if catalog and discover and not offline else None) or previous.get("codex_agents")
    write_cache(doc, path)
    return doc


def _codex_agents(now):
    """Give new Codex models to the agents they fit (TOOLS/codex_models.py): {"at", "changed"}, or None when nothing moved."""
    try:
        import codex_models
        changed = [str(line) for line in codex_models.apply()["changed"]]
    except Exception:  # noqa: BLE001 - no Codex here, or a file it cannot write: never a failed scan
        return None
    return {"at": now, "changed": changed} if changed else None


def _safe(task):
    try:
        return task()
    except Exception as exc:  # noqa: BLE001 - one failing check is reported, never fatal
        return [_row("?", None, "manifest", id="?", status="unknown", reason=_short(repr(exc), 200))]


def _order(row):
    return (STATUSES.index(row.get("status")) if row.get("status") in STATUSES else 9,
            ORIGIN_ORDER.get(row.get("origin"), 3), str(row.get("owner")).lower(), str(row.get("id")).lower())


# ---------------------------------------------------------------- report and hint

def counts(doc):
    out = {status: 0 for status in STATUSES}
    for row in doc.get("rows", []):
        out[row.get("status", "unknown")] = out.get(row.get("status", "unknown"), 0) + 1
    return out


def _public(row, full):
    keep = ("owner", "id", "kind", "origin", "source", "path", "tested", "range", "local", "latest", "status",
            "adopt", "reason", "note")
    out = {k: row[k] for k in keep if row.get(k)}
    if not full and out.get("reason"):
        out["reason"] = _short(out["reason"], 160)
    return out


def report_doc(doc, full=False, now=None, path=None):
    now = time.time() if now is None else now
    rows = [_public(r, full) for r in sorted(doc.get("rows", []), key=_order)]
    out = {"scanned": doc.get("scanned"), "age_hours": round((now - float(doc.get("scanned_at") or 0)) / 3600, 1),
           "cache": redact(path or cache_path()), "catalog": doc.get("catalog"), "counts": counts(doc),
           "undeclared": doc.get("undeclared", []), "invalid": doc.get("invalid", []),
           "warnings": doc.get("warnings", []), "rows": rows, "omitted_rows": 0}
    out = _redact_doc(out)
    if not full:
        while out["rows"] and len(json.dumps(out)) > REPORT_BYTES:
            out["rows"].pop()
            out["omitted_rows"] += 1
        while len(json.dumps(out)) > REPORT_BYTES and (out["undeclared"] or out["invalid"] or out["warnings"]):
            (out["warnings"] or out["invalid"] or out["undeclared"]).pop()
            out["omitted_notes"] = out.get("omitted_notes", 0) + 1
    return out


def report_text(doc, full=False, now=None, path=None):
    now = time.time() if now is None else now
    c = counts(doc)
    age = (now - float(doc.get("scanned_at") or 0)) / 3600
    head = ["Upstream watch: scanned {} ({:.1f} h ago){}; cache {}".format(doc.get("scanned"), age, " offline" if doc.get("offline") else "", path or cache_path()),
            ", ".join(f"{k} {v}" for k, v in c.items()) + "; bundle catalog: {}".format(doc.get("catalog"))]
    body, section = [], None
    for row in sorted(doc.get("rows", []), key=_order):
        status = row.get("status")
        if status == "current" and not full:
            continue
        if status != section:
            section = status
            body.append(status.upper())
        versions = "{} -> {}".format(row.get("tested") or "?", row.get("latest") or "?") \
            if status in ("pending", "held", "current") or row.get("latest") else (row.get("tested") or "")
        line = "  {}: {} [{}] {}".format(row.get("owner"), row.get("id"), row.get("kind"), versions)
        if row.get("adopt") and status == "pending":
            line += "; adopt: " + row["adopt"]
        if row.get("reason"):
            line += "; " + (row["reason"] if full else _short(row["reason"], 140))
        body.append(line.rstrip())
    tail = []
    if c.get("current") and not full:
        tail.append(f"CURRENT: {c['current']} row(s) (--full lists them)")
    if doc.get("undeclared"):
        tail.append("UNDECLARED (no {}, so nothing is watched): {}".format(MANIFEST, ", ".join(doc["undeclared"])))
    invalid, warnings = doc.get("invalid", []), doc.get("warnings", [])
    for item in invalid if full else invalid[:5]:
        problems = item["problems"] if full else item["problems"][:3]
        more = len(item["problems"]) - len(problems)
        text = "INVALID {} in {}: {}{}".format(MANIFEST, item["owner"], "; ".join(problems),
                                               f" (+{more} more)" if more else "")
        tail.append(text if full else _short(text, 400))
    for warning in warnings if full else warnings[:5]:
        tail.append("WARNING " + (warning if full else _short(warning, 300)))
    hidden = (len(invalid) - min(len(invalid), 5)) + (len(warnings) - min(len(warnings), 5))
    if hidden and not full:
        tail.append(f"... {hidden} more invalid manifest(s) or warning(s); report --full shows all")
    moved = doc.get("codex_agents") or {}
    if moved.get("changed"):
        tail.append("CODEX AGENTS moved {}: {}".format(_iso(moved["at"]), "; ".join(map(str, moved["changed"]))))
    lines = [redact(x) for x in head + body + tail]
    text = "\n".join(lines)
    # Counted as printed on Windows: every line ends in two bytes there.
    if full or len(text.encode("utf-8")) + 2 * len(lines) <= REPORT_BYTES:
        return text
    tail = [redact(_short(x, 600)) for x in tail]
    fixed = sum(len(x.encode("utf-8")) + 2 for x in [redact(x) for x in head] + tail) + 80
    kept, used = [], fixed
    for line in [redact(x) for x in body]:
        size = len(line.encode("utf-8")) + 2
        if used + size > REPORT_BYTES:
            break
        kept.append(line)
        used += size
    more = len(body) - len(kept)
    return "\n".join([redact(x) for x in head] + kept +
                     ([f"... {more} more line(s); report --full shows all"] if more else []) + tail)


def _display_self():
    shown = redact(os.path.abspath(__file__))
    return f'"{shown}"' if " " in shown else shown


def _item(row):
    def cut(text, n=20):
        text = str(text or "?")
        return text[:10] if SHA_RE.match(text) and len(text) > 12 else _short(text, n)
    return "{}: {} {} -> {}".format(cut(row.get("owner"), 24), cut(row.get("id"), 28), cut(row.get("tested")),
                                cut(row.get("latest")))


def format_hint(pending):
    if not pending:
        return ""
    pending = sorted(pending, key=lambda r: (ORIGIN_ORDER.get(r.get("origin"), 3),
                                             str(r.get("owner")).lower(), str(r.get("id")).lower()))
    tails = [f"run: python {_display_self()} report", "run: python upstream_watch.py report"]
    for tail in tails:
        for top in (3, 2, 1, 0):
            items = "; ".join(_item(r) for r in pending[:top])
            more = f" (+{len(pending) - top} more)" if len(pending) > top else ""
            listed = (" - " + items + more) if top else ""
            line = f"Upstream watch: {len(pending)} update(s) pending{listed}. {tail}"
            line = redact(line)
            if len(line) < HINT_CHARS:
                return line
    return ""


def codex_news(doc, now):
    """One sentence for two days after Codex agents moved to other models, else ''."""
    moved = (doc or {}).get("codex_agents")
    if not moved or now - moved["at"] > 48 * 3600:
        return ""
    return redact(_short("Codex agents now run: " + "; ".join(map(str, moved["changed"])), HINT_CHARS - 40) + ". See: uabs codex-models.")


def spawn_detached(argv):
    """Start argv with no console window, not awaited, all streams closed."""
    import subprocess
    flags = (CREATE_NO_WINDOW | DETACHED_PROCESS) if os.name == "nt" else 0
    kwargs = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                  "close_fds": True, "cwd": os.path.dirname(os.path.abspath(argv[1]))}
    if os.name != "nt":
        kwargs["start_new_session"] = True
    try:
        # Outside the host app's job object when it allows that, so the scan outlives the hook.
        return subprocess.Popen(argv, creationflags=flags | (CREATE_BREAKAWAY_FROM_JOB if os.name == "nt" else 0),
                                **kwargs)
    except OSError:
        return subprocess.Popen(argv, creationflags=flags, **kwargs)


def _maybe_spawn(path, now, spawn):
    """Start one background scan; at most once per SPAWN_THROTTLE. Never creates the bundle's state root."""
    if not os.path.isdir(os.path.dirname(os.path.dirname(os.path.abspath(path)))):
        return False
    stamp = path + ".scan-started"
    try:
        if now - os.stat(stamp).st_mtime < SPAWN_THROTTLE:
            return False
    except OSError:
        pass
    try:
        os.makedirs(os.path.dirname(stamp), exist_ok=True)
        with open(stamp, "a", encoding="ascii"):
            pass
        os.utime(stamp, (now, now))
        (spawn or spawn_detached)([sys.executable, os.path.abspath(__file__), "scan", "--drop-lessons"])
    except Exception:  # noqa: BLE001 - a hint path never raises
        return False
    return True


def _within(cwd, root):
    try:
        cwd, root = os.path.normcase(os.path.abspath(cwd)), os.path.normcase(os.path.abspath(root))
        return cwd == root or cwd.startswith(root.rstrip(os.sep) + os.sep)
    except (TypeError, ValueError):
        return False


def hint(max_age_hours=24.0, now=None, spawn=None, path=None, cwd=None):
    """{'line', 'pending', 'stale', 'spawned'} from the cache alone; never touches the network.

    With cwd, only rows whose owner root holds cwd: another project's pending
    update is noise in this session."""
    path = path or cache_path()
    now = time.time() if now is None else now
    doc = read_cache(path)
    stale = doc is None or now - float(doc.get("scanned_at") or 0) > max_age_hours * 3600
    spawned = _maybe_spawn(path, now, spawn) if stale else False
    pending = [r for r in (doc or {}).get("rows", []) if r.get("status") == "pending"]
    if cwd:
        pending = [r for r in pending if r.get("owner_root") and _within(cwd, r["owner_root"])]
    line = " ".join(part for part in (codex_news(doc, now), format_hint(pending)) if part)
    return {"line": line, "pending": len(pending), "stale": stale, "spawned": spawned}


def hint_line(max_age_hours=24.0, now=None, spawn=None, path=None, cwd=None):
    """The prompt hook's entry point: one line, or ''."""
    return hint(max_age_hours, now, spawn, path, cwd)["line"]


# ---------------------------------------------------------------- lessons

def drop_lessons(path=None, runner=None):
    """One lesson per (owner, id, latest) in each owner's lesson-inbox/; remembered in the cache."""
    path = path or cache_path()
    doc = read_cache(path)
    if not doc:
        return []
    runner = runner or run
    tool = os.path.join(HERE, "lesson.py")
    dropped = doc.setdefault("lessons_dropped", {})
    results = []
    for row in doc["rows"]:
        if row.get("status") != "pending":
            continue
        root = row.get("owner_root")
        if not root or not os.path.isdir(os.path.join(root, "lesson-inbox")):
            continue
        key = "{}|{}|{}".format(row.get("owner"), row.get("id"), row.get("latest"))
        if key in dropped:
            continue
        if not os.path.isfile(tool):
            results.append({"key": key, "result": "lesson.py is not beside this tool"})
            continue
        adopt = row.get("adopt") or "the owner's documented procedure"
        argv = [sys.executable, tool, "drop", root, "--kind", "outdated", "--target", row.get("target") or row["id"],
                "--title", "Upstream {} moved: {} -> {}".format(row["id"], row.get("tested") or "?", row.get("latest")),
                "--says", "{} declares {} at {}".format(row.get("target") or row["id"], row["id"], row.get("tested") or "?"),
                "--better", redact(_mask("Adopt {} {} through {}, then bump tested in the same commit".format(
                    row["id"], row.get("latest"), adopt))),
                "--confidence", "high",
                "--why", "the upstream watch compared the declared version with the upstream source",
                "--evidence", redact("upstream_watch.py scan {}: {} {} {}, upstream {} ({})".format(doc.get("scanned"), row.get("kind"), row.get("source"),
                                        row.get("tested"), row.get("latest"), row.get("reason") or "pending")),
                "--found-in", "upstream watch scan", "--agent", "upstream_watch.py"]
        code, out, err = runner(argv, 120)
        if code == 0:
            dropped[key] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "result": _short(out.split(":")[0], 40)}
            results.append({"key": key, "result": "dropped"})
        else:
            results.append({"key": key, "result": redact(_short(err or out, 200))})
    if any(r["result"] == "dropped" for r in results):
        write_cache(doc, path)
    return results


# ---------------------------------------------------------------- CLI

def _emit(doc, as_json, text=None):
    if as_json:
        tty = sys.stdout.isatty()
        print(json.dumps(_redact_doc(doc), indent=1 if tty else None, separators=None if tty else (",", ":")))
    elif text:
        print(redact(text))


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Watch the upstreams of the bundle and its forges")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan", help="check everything now and write the cache")
    p.add_argument("--root", action="append", default=[], help="an explicit forge root (repeatable)")
    p.add_argument("--no-discover", action="store_true", help="check only the --root folders")
    p.add_argument("--offline", action="store_true", help="no network; keep the last answers where nothing changed")
    p.add_argument("--timeout", type=float, default=8.0, help="seconds per check (default 8)")
    p.add_argument("--no-catalog", action="store_true", help="skip the bundle's own catalog")
    p.add_argument("--drop-lessons", action="store_true", help="then drop one lesson per new pending update")
    p.add_argument("--background", action="store_true",
                   help="start `scan --drop-lessons` detached (no window, not awaited) and return")
    p.add_argument("--full", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("report", help="print from the cache, no network")
    p.add_argument("--full", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("hint", help="one line when updates are pending; starts a background scan when old")
    p.add_argument("--max-age-hours", type=float, default=24.0)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("drop-lessons", help="one lesson per pending update in each owner's lesson-inbox/")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("validate", help="check a forge's upstreams.json offline")
    p.add_argument("root")
    p.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "scan" and args.background:
        try:
            spawn_detached([sys.executable, os.path.abspath(__file__), "scan", "--drop-lessons"])
        except OSError as exc:
            _emit({"started": False, "error": str(exc)}, args.json, f"background scan not started: {exc}")
            return 0
        _emit({"started": True}, args.json)
        return 0
    if args.cmd == "scan":
        doc = scan(args.root, offline=args.offline, timeout=args.timeout, catalog=not args.no_catalog,
                   discover=not args.no_discover)
        dropped = drop_lessons() if args.drop_lessons and not args.offline else []
        out = report_doc(doc, args.full)
        if dropped:
            out["lessons"] = dropped
        _emit(out, args.json, report_text(doc, args.full) +
              ("\nlessons: " + "; ".join("{} {}".format(d["key"], d["result"]) for d in dropped) if dropped else ""))
        return 0
    if args.cmd == "report":
        doc = read_cache()
        if not doc:
            _emit({"error": "no scan yet", "cache": redact(cache_path())}, args.json,
                  f"Upstream watch: no scan yet; run: python {_display_self()} scan")
            return 0
        _emit(report_doc(doc, args.full), args.json, report_text(doc, args.full))
        return 0
    if args.cmd == "hint":
        result = hint(args.max_age_hours)
        if args.json:
            _emit(result, True)
        elif result["line"]:
            print(result["line"])
        return 0
    if args.cmd == "drop-lessons":
        results = drop_lessons()
        _emit({"lessons": results}, args.json,
              "\n".join("{}: {}".format(r["key"], r["result"]) for r in results) or "no new lessons to drop")
        return 0
    root = os.path.abspath(args.root)
    doc, problems = load_manifest(root)
    if doc is None and not problems:
        problems = [f"no {MANIFEST} in {root}: declare the forge's upstreams there (schema 1; see docs/WINDOWS-RECOVERY.md)"]
    ok = not problems
    _emit({"valid": ok, "problems": problems, "upstreams": len(doc.get("upstreams", [])) if ok else 0},
          args.json, (f"valid: {len(doc['upstreams'])} upstream(s)") if ok else
          "invalid:\n" + "\n".join("  - " + p for p in problems))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
