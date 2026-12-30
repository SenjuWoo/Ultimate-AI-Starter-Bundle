#!/usr/bin/env python3
"""Report version drift for pinned catalog components without changing files.

Report mode (default) only reads. `--verify [id ...]` judges the newest release
of each stale pin without installing anything machine-wide and gives PASS, HOLD
or OWNER with reasons: release age, registry facts old vs new (integrity,
maintainers, install scripts, licence, deprecation/yank, publisher, assets),
the jump class (a major jump or licence change is HOLD unless --allow-major/--allow-licence names the row) and,
for MCP servers, the tool names old vs new from an initialize + tools/list
handshake run in one new temp folder. `--apply` writes each PASS into
CATALOG.json (version plus every launch spec that carries it, offline asset
bytes, hash and size) and records a dated `evaluation` line for PASS and HOLD.
A registry that cannot be reached is "unknown", never PASS.

    python TOOLS/audit_catalog_versions.py                 # report
    python TOOLS/audit_catalog_versions.py --json          # one JSON document
    python TOOLS/audit_catalog_versions.py --verify        # judge every stale pin
    python TOOLS/audit_catalog_versions.py --verify context7 --apply
"""

from __future__ import annotations

import argparse
import base64
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / "BUNDLED-TOOLS" / "CATALOG.json"
OFFLINE_DIR = ROOT / "BUNDLED-TOOLS" / "offline"
OFFLINE_MANIFEST = ROOT / "BUNDLED-TOOLS" / "OFFLINE-MANIFEST.json"
HANDSHAKE = ROOT / "TOOLS" / "mcp_handshake.py"
VERSION_RE = re.compile(r"(?<!\d)(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)")


def versioned_package(spec: str | None) -> str | None:
    if not spec:
        return None
    text = str(spec).strip()
    split = text.rfind("@")
    if split <= 0 or not text[split + 1 : split + 2].isdigit():
        return None
    return text[:split]


def version_source(component: dict) -> tuple[str, str] | None:
    """Derive the registry from the install command already used as truth."""
    install = str(component.get("install") or "")
    if install == "bundle-source" or not component.get("version"):
        return None

    npm = versioned_package(component.get("npm_spec"))
    if not npm and ("npx" in install or "npm" in install):
        npm = next((versioned_package(x) for x in component.get("npx_args", [])
                    if versioned_package(x)), None)
    if npm:
        return "npm", npm

    pip_spec = str(component.get("pip_spec") or "")
    pip = re.match(r"^([A-Za-z0-9._-]+)(?:\[[^]]+\])?==", pip_spec)
    if pip:
        return "pypi", pip.group(1)

    if install == "mcp-uvx":
        package = next((versioned_package(x) for x in component.get("npx_args", [])
                        if versioned_package(x)), None)
        if package:
            return "pypi", package

    if install == "uv-tool":
        command = str(component.get("install_command") or "")
        match = re.search(r"\buv\s+tool\s+install\b(.*)$", command)
        if match:
            candidates = [x for x in shlex.split(match.group(1), posix=False)
                          if not x.startswith("-")]
            if candidates:
                package = candidates[-1].split("==", 1)[0]
                return "pypi", package

    github = component.get("github")
    if github and github.get("owner") and github.get("repo"):
        return "github", f"{github['owner']}/{github['repo']}"
    return None


PIN_RE = re.compile(r"(?:^|\s)((?:@[\w.-]+/)?[\w.-]+?)(?:@|==)(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)(?=\s|$)")


def pin_mismatches(catalog: dict) -> list[str]:
    """Offline: install specs that pin a different version than `version` says.

    The freshness check compares only `version` with upstream, so a bump that
    forgot the launch argument (super-mcp-router 2.9.3 still running 2.9.2)
    reported CURRENT while the old release was the one that ran.
    """
    problems = []
    for component in catalog.get("components", []):
        version = component.get("version")
        source = version_source(component)
        # Only the package that `version` describes; a companion CLI (unity-mcp's
        # unity-mcp-cli) has its own release line.
        if not version or not source or source[0] not in ("npm", "pypi"):
            continue
        specs = [component.get("npm_spec"), component.get("pip_spec"), component.get("install_command")]
        specs += list(component.get("npx_args") or [])
        for spec in (str(s) for s in specs if s):
            for package, pinned in PIN_RE.findall(spec):
                if package == source[1] and pinned != version:
                    problems.append(f"{component.get('id')}: version {version} but {package} pinned at {pinned}")
    return problems


_TOKEN_CACHE: list = []
_TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_.\-]{20,255}")


def github_token() -> str | None:
    """A GitHub token for api.github.com: the environment's, else the signed-in gh CLI's.

    Asked once per process. No token is a valid answer (anonymous lookups still
    work, at 60 requests an hour); the value is never printed or written.
    """
    if _TOKEN_CACHE:
        return _TOKEN_CACHE[0]
    token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip() or None
    if token and not _TOKEN_SHAPE.fullmatch(token):
        token = None
    if not token and os.environ.get("UABS_NO_GH_TOKEN") != "1":
        gh = shutil.which("gh")
        if gh:
            try:
                done = subprocess.run(
                    [gh, "auth", "token", "--hostname", "github.com"], capture_output=True, text=True, timeout=10, check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                # Exactly one line that looks like a token; anything else (a warning
                # line, an empty answer) means anonymous lookups, never a header.
                answer = done.stdout.strip()
                if done.returncode == 0 and _TOKEN_SHAPE.fullmatch(answer):
                    token = answer
            except (OSError, subprocess.SubprocessError):
                token = None
    _TOKEN_CACHE.append(token)
    return token


def _headers(url: str) -> dict:
    headers = {"User-Agent": "Ultimate-AI-Starter-Bundle-catalog-audit"}
    # Unauthenticated api.github.com allows 60 requests an hour per address,
    # which a CI runner or several agent sessions share. The token goes to that
    # host only and is never printed.
    if urllib.parse.urlsplit(url).hostname == "api.github.com":
        token = github_token()
        if token:
            headers["Authorization"] = "Bearer " + token
    return headers


class _SameHostAuth(urllib.request.HTTPRedirectHandler):
    """A redirect to another host never carries the Authorization header."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).hostname != urllib.parse.urlsplit(req.full_url).hostname:
            for store in (new.headers, new.unredirected_hdrs):
                for key in [k for k in store if k.lower() == "authorization"]:
                    del store[key]
        return new


def get_json(url: str, timeout: int) -> dict:
    request = urllib.request.Request(url, headers=_headers(url))
    opener = urllib.request.build_opener(_SameHostAuth())
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def latest_version(source: tuple[str, str], timeout: int, tag_prefix: str | None = None) -> str:
    kind, name = source
    encoded = urllib.parse.quote(name, safe="")
    if kind == "npm":
        return str(get_json(f"https://registry.npmjs.org/{encoded}/latest", timeout)["version"])
    if kind == "pypi":
        return str(get_json(f"https://pypi.org/pypi/{encoded}/json", timeout)["info"]["version"])
    if kind == "github":
        if tag_prefix:
            releases = get_json(f"https://api.github.com/repos/{name}/releases?per_page=100", timeout)
            release = next((r for r in releases if not r.get("draft") and not r.get("prerelease")
                            and str(r.get("tag_name", "")).startswith(tag_prefix)), None)
            if not release:
                raise ValueError(f"no stable release with prefix {tag_prefix!r}")
        else:
            release = get_json(f"https://api.github.com/repos/{name}/releases/latest", timeout)
        tag = str(release["tag_name"])
        match = VERSION_RE.search(tag)
        if not match:
            raise ValueError(f"latest GitHub tag has no semantic version: {tag!r}")
        return match.group(1)
    if kind == "github-commit":
        return str(get_json(f"https://api.github.com/repos/{name}/commits/main", timeout)["sha"])
    raise ValueError(f"unknown version source: {kind}")


def version_targets(component: dict) -> list[tuple[str, str, tuple[str, str] | None]]:
    if component.get("source_commit") and component.get("github") and not (component.get("release_tag") and component.get("version")):
        github = component["github"]
        return [(f"{component['id']}:source", component["source_commit"],
                 ("github-commit", f"{github['owner']}/{github['repo']}"))]
    targets = [(str(component.get("id")), str(component.get("version")), version_source(component))]
    github = component.get("github") or {}
    if component.get("skill_version") and github.get("owner") and github.get("repo"):
        targets.append((f"{component.get('id')}:skill", str(component["skill_version"]),
                        ("github", f"{github['owner']}/{github['repo']}")))
    return targets


_AGE_ONLY = re.compile(r"published \S+, [\d.]+ days old \(minimum [\d.]+\)")
_DATED_LINE_END = re.compile(r"\)\.(?= \d{4}-\d{2}-\d{2}:|\s*$)")


def declined_reason(component: dict, latest: str) -> str | None:
    """Why exactly this upstream version was evaluated and not adopted, if waiting cannot change it.

    `--verify --apply` records "<date>: <version> not adopted (<reasons>)." in the row. A release
    that was only too new becomes adoptable by itself, so it stays an open item; any other reason
    (licence change, removed tool, a jump that cannot be handshaken) holds until upstream moves.
    """
    text = str(component.get("evaluation") or "")
    marker = f"{latest} not adopted ("
    start = text.rfind(marker)
    if start < 0:
        return None
    rest = text[start + len(marker):]
    end = _DATED_LINE_END.search(rest)
    reasons = [r.strip() for r in (rest[:end.start()] if end else rest).split("; ")]
    kept = [r for r in reasons if r and not _AGE_ONLY.fullmatch(r)]
    return "; ".join(kept) or None


def needs_action(pin: dict) -> bool:
    """A stale pin this repository can act on: not declined for this version, not another owner's."""
    return pin.get("status") == "stale" and not pin.get("declined") and not pin.get("owner")


def audit(catalog: dict, timeout: int) -> list[dict]:
    results = []
    for component in catalog.get("components", []):
        pinned = component.get("version")
        if not pinned or component.get("install") == "bundle-source":
            continue
        for target_id, target_pin, source in version_targets(component):
            if not source:
                results.append({"id": target_id, "pinned": target_pin,
                                "status": "skipped", "error": "no deterministic version source"})
                continue
            try:
                prefix = component.get("skill_release_prefix") if target_id.endswith(":skill") else None
                latest = latest_version(source, timeout, prefix)
                hold = component.get("compatibility_hold") or component.get("security_hold")
                results.append({
                    "id": target_id,
                    "pinned": target_pin,
                    "latest": latest,
                    "source": f"{source[0]}:{source[1]}",
                    "status": "current" if target_pin == latest else "held" if hold else "stale",
                    **({"hold": hold} if target_pin != latest and hold else {}),
                })
                if results[-1]["status"] == "stale":
                    declined = declined_reason(component, latest)
                    if declined:
                        results[-1]["declined"] = declined
                    if component.get("owner"):
                        results[-1]["owner"] = str(component["owner"])
            except Exception as exc:  # one unavailable registry must not hide the rest
                results.append({"id": target_id, "pinned": target_pin,
                                "source": f"{source[0]}:{source[1]}",
                                "status": "error", "error": str(exc)})
    return results


# ---------------------------------------------------------------------------
# --verify: judge the newest release of a stale pin before it is adopted.
#
# Three layers kept apart so the judgement is testable without a network:
# fetchers turn registry answers into plain "facts", `judge` turns facts into a
# verdict, and `apply_*` edit the JSON text in place (the files keep their
# bytes; only changed values move).
# ---------------------------------------------------------------------------

LIFECYCLE_SCRIPTS = ("preinstall", "install", "postinstall")
# Row fields that launch or install the pinned package; a bump rewrites the
# version inside them. Prose (scope_note, evaluation, keyless_note) is history.
LAUNCH_KEYS = ("npx_args", "npm_spec", "pip_spec", "install_command", "note")
# How a pip-installed MCP server starts over stdio. The row names the package,
# not the entry point; Add-Reasoning-MCPs.ps1 registers `headroom mcp serve`.
PIP_MCP_ENTRY = {"headroom": ["headroom", "mcp", "serve"]}
# Environment the bundle's own profile writes for a server; old and new get it.
HANDSHAKE_ENV = {"blender-mcp": {"BLENDER_MCP_DISABLE_TELEMETRY": "true",
                                 "BLENDER_MCP_SAFE_MODE": "true"}}
SCRIPT_EXTENSIONS = (".py", ".ps1", ".psm1", ".sh", ".bash", ".bat", ".cmd", ".js", ".mjs",
                     ".cjs", ".ts", ".exe", ".dll", ".msi", ".vbs", ".jar")
CONTENT_REFRESH = {"universal-modder": "TOOLS/refresh_universal_modder.py"}


class Unknown(Exception):
    """A registry, API or download answer was unavailable: the check is unknown."""


class NotPossible(Exception):
    """The server cannot be started here (needs a key or a running app)."""


def parse_time(text) -> datetime | None:
    if not text:
        return None
    value = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def version_tuple(version: str) -> tuple[int, int, int] | None:
    match = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", str(version))
    return tuple(int(x) for x in match.groups()) if match else None


def jump_class(old: str, new: str) -> str:
    """Positional semver class. 0.x lines are judged the same way: the MCP
    tool diff and the registry checks are what catch a breaking 0.x minor."""
    a, b = version_tuple(old), version_tuple(new)
    if not a or not b:
        return "unknown"
    if b <= a:
        return "not-newer"
    if b[0] != a[0]:
        return "major"
    return "minor" if b[1] != a[1] else "patch"


def swap_version(text: str, package: str, old: str, new: str) -> str:
    """`pkg@old`, `pkg==old`, `pkg[extra]==old` -> new, for that package only."""
    pattern = (r"(?<![\w./@-])(" + re.escape(package) + r"(?:\[[^\]]*\])?(?:@|==))"
               + re.escape(old) + r"(?![\w.+-])")
    return re.sub(pattern, lambda m: m.group(1) + new, text)


def _fetch(fetch, url: str, timeout: int):
    try:
        return fetch(url, timeout)
    except Exception as exc:  # any transport or HTTP failure is "unknown", never PASS
        raise Unknown(f"{urllib.parse.urlsplit(url).hostname}: {exc}") from exc


def _npm_people(people) -> list[str]:
    names = set()
    for person in people or []:
        if isinstance(person, dict):
            names.add(str(person.get("name") or ""))
        elif isinstance(person, str):
            names.add(person.split("<", 1)[0].strip())
    return sorted(n for n in names if n)


def npm_facts(name: str, old: str, new: str, timeout: int, fetch=None) -> dict:
    doc = _fetch(fetch or get_json, "https://registry.npmjs.org/" + urllib.parse.quote(name, safe=""), timeout)
    versions = doc.get("versions") or {}
    for version in (old, new):
        if version not in versions:
            raise Unknown(f"npm has no {name}@{version} in its packument")

    def side(version: str) -> dict:
        manifest = versions[version]
        licence = manifest.get("license")
        dist = manifest.get("dist") or {}
        return {
            "maintainers": _npm_people(manifest.get("maintainers")),
            "scripts": sorted(k for k in (manifest.get("scripts") or {}) if k in LIFECYCLE_SCRIPTS),
            "license": licence.get("type") if isinstance(licence, dict) else licence,
            "deprecated": manifest.get("deprecated") or None,
            "integrity": dist.get("integrity") or None,
            "signed": bool(dist.get("signatures")),
        }

    return {"kind": "npm", "published": (doc.get("time") or {}).get(new), "old": side(old), "new": side(new)}


def pypi_facts(name: str, old: str, new: str, timeout: int, fetch=None) -> dict:
    def side(version: str) -> dict:
        url = f"https://pypi.org/pypi/{urllib.parse.quote(name, safe='')}/{urllib.parse.quote(version, safe='')}/json"
        doc = _fetch(fetch or get_json, url, timeout)
        info = doc.get("info") or {}
        files = doc.get("urls") or []
        uploads = sorted(f.get("upload_time_iso_8601") or "" for f in files if f.get("upload_time_iso_8601"))
        return {
            "license": {"expression": info.get("license_expression") or None,
                        "text": (info.get("license") or None) and str(info["license"])[:200],
                        "classifiers": sorted(c for c in info.get("classifiers") or [] if c.startswith("License ::"))},
            "author": info.get("author") or None,
            "author_email": info.get("author_email") or None,
            "yanked": bool(info.get("yanked")) or bool(files and all(f.get("yanked") for f in files)),
            "sha256": bool(files) and all((f.get("digests") or {}).get("sha256") for f in files),
            "files": [{"filename": f.get("filename"), "url": f.get("url"), "size": f.get("size"),
                       "sha256": (f.get("digests") or {}).get("sha256")} for f in files],
            "published": uploads[0] if uploads else None,
        }

    o, n = side(old), side(new)
    o.pop("published")
    return {"kind": "pypi", "published": n.pop("published"), "old": o, "new": n}


def github_release(repo: str, version: str, component: dict, timeout: int, fetch=None) -> dict:
    tags = []
    pinned, release_tag = component.get("version"), component.get("release_tag")
    if release_tag and pinned and pinned in release_tag:
        tags.append(release_tag.replace(pinned, version))
    tags += [f"v{version}", version]
    for tag in dict.fromkeys(tags):
        url = f"https://api.github.com/repos/{repo}/releases/tags/{urllib.parse.quote(tag, safe='')}"
        try:
            return (fetch or get_json)(url, timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            raise Unknown(f"api.github.com: {exc}") from exc
        except Exception as exc:
            raise Unknown(f"api.github.com: {exc}") from exc
    raise Unknown(f"{repo} has no release tagged {' or '.join(dict.fromkeys(tags))}")


def github_facts(repo: str, old: str, new: str, component: dict, timeout: int, fetch=None) -> dict:
    new_rel = github_release(repo, new, component, timeout, fetch)
    old_rel = github_release(repo, old, component, timeout, fetch)
    return {
        "kind": "github",
        "published": new_rel.get("published_at"),
        "old": {"publisher": (old_rel.get("author") or {}).get("login")},
        "new": {"publisher": (new_rel.get("author") or {}).get("login"),
                "draft": bool(new_rel.get("draft")), "prerelease": bool(new_rel.get("prerelease")),
                "assets": [{"name": a.get("name"), "url": a.get("browser_download_url"),
                            "size": a.get("size"), "digest": a.get("digest")}
                           for a in new_rel.get("assets") or []]},
        "asset_patterns": list(component.get("asset_match") or []) if component.get("offline_asset") else [],
    }


def content_facts(repo: str, old: str, new: str, timeout: int, fetch=None) -> dict:
    """Commit-pinned content: what the compare API says changed between pins."""
    doc = _fetch(fetch or get_json, f"https://api.github.com/repos/{repo}/compare/{old}...{new}", timeout)
    files = doc.get("files") or []
    commits = int(doc.get("total_commits") or 0)
    return {
        "kind": "content",
        "published": None,
        "commits": commits,
        "files": len(files),
        # The API lists at most 300 files and 250 commits; a cut list is never
        # enough to call a refresh safe.
        "truncated": len(files) >= 300 or commits > len(doc.get("commits") or []),
        "added_scripts": sorted(f["filename"] for f in files
                                if f.get("status") in ("added", "renamed", "copied")
                                and str(f.get("filename", "")).lower().endswith(SCRIPT_EXTENSIONS)),
        "instruction_files": sorted(f["filename"] for f in files
                                    if str(f.get("filename", "")).lower().endswith(".md")),
    }


def _licence_text(licence) -> str:
    if isinstance(licence, dict):  # PyPI: expression, free text, classifiers
        return str(licence.get("expression") or licence.get("text")
                   or ", ".join(licence.get("classifiers") or []) or "none declared")
    return str(licence or "none declared")


def judge(component: dict, target: dict, facts: dict, handshake: dict | None, *,
          now: datetime, min_age_days: float, allow_major=(), allow_licence=(), allow_publisher=()) -> tuple[str, list[dict]]:
    """Pure: catalog row + registry facts + handshake -> (verdict, checks)."""
    checks: list[dict] = []

    def add(name: str, result: str, detail: str) -> None:
        checks.append({"check": name, "result": result, "detail": detail})

    old, new = str(target.get("pinned")), str(target.get("latest"))
    if component.get("owner"):
        add("owner", "owner", f"owned by {component['owner']}: reported here, refreshed by its owner")
        return "OWNER", checks
    if target.get("status") == "held":
        add("held", "hold", "recorded hold kept: " + str(target.get("hold") or "")[:200])
        return "HOLD", checks
    if facts.get("error"):
        add("registry", "unknown", "unknown: " + str(facts["error"]))
        return "HOLD", checks
    if facts.get("kind") == "content":
        tool = CONTENT_REFRESH.get(str(component.get("id")), "its refresh path")
        detail = (f"content pin: {facts['commits']} commits, {facts['files']} files changed"
                  + (" (compare list truncated)" if facts.get("truncated") else "")
                  + f"; added scripts: {', '.join(facts['added_scripts']) or 'none'}"
                  + f"; {len(facts['instruction_files'])} instruction (.md) files changed - read them, then refresh with {tool}")
        add("content", "hold", detail)
        return "HOLD", checks

    # a. age
    published = parse_time(facts.get("published"))
    if not published:
        add("age", "unknown", "unknown: the registry gave no publish time")
    else:
        days = (now - published).total_seconds() / 86400
        if min_age_days and min_age_days > 0:
            add("age", "pass" if days >= min_age_days else "hold",
                f"published {published:%Y-%m-%d}, {days:.1f} days old (minimum {min_age_days:g})")
        else:
            # Since 8.56.15 age is evidence, not a gate: adoption requires the
            # integrity/maintainers/licence/jump/handshake checks below plus a
            # better-or-equal upstream diff. A blanket soak held provably-safe
            # fixes (context7 4.9.5, shadcn 4.24.1) for no measured benefit.
            add("age", "pass",
                f"published {published:%Y-%m-%d}, {days:.1f} days old (age reported, not gated)")

    # b. registry facts, old vs new
    kind, o, n = facts.get("kind"), facts.get("old") or {}, facts.get("new") or {}
    ids = {str(component.get("id")), str(target.get("id"))}
    lic_ok = bool(ids & {str(x) for x in allow_licence})
    publisher_ok = bool(ids & {str(x) for x in allow_publisher})
    if kind == "npm":
        add("integrity", "pass" if n.get("integrity") else "hold",
            "npm integrity present" + (", signed" if n.get("signed") else "") if n.get("integrity")
            else "npm gives no integrity for the new tarball")
        add("maintainers", "pass" if o.get("maintainers") == n.get("maintainers") else "hold",
            "maintainers unchanged" if o.get("maintainers") == n.get("maintainers")
            else f"maintainers changed: {', '.join(o.get('maintainers') or [])} -> {', '.join(n.get('maintainers') or [])}")
        added = sorted(set(n.get("scripts") or []) - set(o.get("scripts") or []))
        add("install-scripts", "hold" if added else "pass",
            f"new install script(s): {', '.join(added)}" if added
            else "no install script" if not n.get("scripts") else "install scripts unchanged")
        add("licence", "pass" if o.get("license") == n.get("license") or lic_ok else "hold",
            f"licence {n.get('license')} unchanged" if o.get("license") == n.get("license")
            else f"licence changed: {o.get('license')} -> {n.get('license')}" + (" (allowed by --allow-licence)" if lic_ok else ""))
        add("deprecated", "hold" if n.get("deprecated") else "pass",
            f"deprecated: {n['deprecated']}" if n.get("deprecated") else "not deprecated")
    elif kind == "pypi":
        add("yanked", "hold" if n.get("yanked") else "pass", "yanked" if n.get("yanked") else "not yanked")
        add("sha256", "pass" if n.get("sha256") else "hold",
            "sha256 digests present" if n.get("sha256") else "a release file has no sha256 digest")
        add("licence", "pass" if o.get("license") == n.get("license") or lic_ok else "hold",
            "licence unchanged" if o.get("license") == n.get("license")
            else f"licence changed: {_licence_text(o.get('license'))} -> {_licence_text(n.get('license'))}" + (" (allowed by --allow-licence)" if lic_ok else ""))
        same_author = (o.get("author"), o.get("author_email")) == (n.get("author"), n.get("author_email"))
        add("author", "pass" if same_author else "hold",
            "author unchanged" if same_author else f"author changed: {o.get('author')} -> {n.get('author')}")
    elif kind == "github":
        state = [x for x in ("draft", "prerelease") if n.get(x)]
        add("release", "hold" if state else "pass", "release is " + " and ".join(state) if state else "published, not a prerelease")
        add("publisher", "pass" if o.get("publisher") == n.get("publisher") or publisher_ok else "hold",
            f"publisher {n.get('publisher')} unchanged" if o.get("publisher") == n.get("publisher")
            else f"publisher changed: {o.get('publisher')} -> {n.get('publisher')}"
            + (" (allowed by --allow-publisher)" if publisher_ok else "; the same repository can have several maintainers: check its contributors"))
        patterns = facts.get("asset_patterns") or []
        if patterns:
            names = [a.get("name") or "" for a in n.get("assets") or []]
            hit = next((x for x in names if any(fnmatch.fnmatch(x, p) for p in patterns)), None)
            add("asset-present", "pass" if hit else "hold",
                f"asset {hit} present" if hit else "no release asset matches " + ", ".join(patterns))
    else:
        add("registry", "unknown", f"unknown: no registry facts for source kind {kind!r}")

    if component.get("offline_asset"):
        asset = facts.get("asset") or {}
        if asset.get("error"):
            add("asset", "unknown" if asset.get("unknown") else "hold", asset["error"])
        elif not asset:
            add("asset", "hold", "the new offline asset was not downloaded")
        elif asset.get("upstream_sha256") and asset["upstream_sha256"].lower() != asset["sha256"].lower():
            add("asset", "hold", f"{asset['file']} sha256 {asset['sha256']} differs from upstream {asset['upstream_sha256']}")
        else:
            add("asset", "pass", f"{asset['file']} downloaded, {asset['size']:,} bytes, sha256 {asset['sha256']}"
                + (" (matches upstream digest)" if asset.get("upstream_sha256") else " (no upstream digest published)"))

    # c. jump class
    jump = jump_class(old, new)
    allowed = {str(x) for x in allow_major}
    if jump == "major":
        ok = bool({str(component.get("id")), str(target.get("id"))} & allowed)
        add("jump", "pass" if ok else "hold", "major jump" + (" allowed by --allow-major" if ok else ": needs --allow-major and a manual check"))
    elif jump in ("minor", "patch"):
        add("jump", "pass", f"{jump} jump")
    else:
        add("jump", "hold", f"{old} -> {new} is not a newer semantic version ({jump})")

    # d. MCP tool surface, old vs new
    if component.get("mcp"):
        hs = handshake or {"status": "skipped", "reason": "handshake did not run"}
        if hs.get("status") == "compared":
            removed = sorted(set(hs["old_tools"]) - set(hs["new_tools"]))
            gained = sorted(set(hs["new_tools"]) - set(hs["old_tools"]))
            detail = f"tools/list {len(hs['old_tools'])} -> {len(hs['new_tools'])} tools"
            if removed:
                detail += "; removed or renamed: " + ", ".join(removed)
            if gained:
                detail += "; added: " + ", ".join(gained)
            if hs.get("old_bytes") is not None:
                detail += f"; schema bytes {hs['old_bytes']:,} -> {hs['new_bytes']:,}"
            add("handshake", "hold" if removed else "pass", detail)
        elif hs.get("status") == "not-possible":
            add("handshake", "pass" if jump in ("patch", "minor") else "hold",
                "handshake not possible: " + str(hs.get("reason")))
        else:
            add("handshake", "hold", str(hs.get("reason") or "handshake failed"))

    results = {c["result"] for c in checks}
    return ("PASS" if results == {"pass"} else "HOLD"), checks


# --- handshake --------------------------------------------------------------

def _handshake_env(component: dict, home: Path) -> dict:
    """Allowlisted environment (no credential survives), a throwaway home."""
    sys.path.insert(0, str(ROOT / "TOOLS"))
    from measure_mcp_capability import ENV_ALLOW  # one allowlist for every MCP probe

    drop = {"USERPROFILE", "HOMEDRIVE", "HOMEPATH"}
    env = {k: v for k, v in os.environ.items() if k.upper() in ENV_ALLOW and k.upper() not in drop}
    env.update(USERPROFILE=str(home), HOME=str(home), NO_UPDATE_NOTIFIER="1",
               npm_config_update_notifier="false", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env.update(HANDSHAKE_ENV.get(str(component.get("id")), {}))
    return env


def launch_spec(component: dict, version: str, workdir: Path, asset_path: Path | None) -> tuple[str, list[str]]:
    install, kind = component.get("install"), component.get("kind")
    if install == "unity-package" or kind == "mcp-project-binary":
        raise NotPossible("needs a Unity project with the plugin installed; the server executable is "
                          "generated inside that project's Library folder")
    source = version_source(component)
    pinned = str(component.get("version"))
    if install in ("mcp-npx", "mcp-uvx"):
        command = shutil.which(component.get("npx_command") or "npx")
        if not command:
            raise NotPossible(f"{component.get('npx_command') or 'npx'} is not on PATH")
        package = source[1] if source else ""
        return command, [swap_version(str(a), package, pinned, version) for a in component.get("npx_args") or []]
    if component.get("pip_spec") and component.get("id") in PIP_MCP_ENTRY:
        command = shutil.which("uvx")
        if not command:
            raise NotPossible("uvx is not on PATH")
        spec = swap_version(component["pip_spec"], source[1], pinned, version)
        return command, ["--from", spec, *PIP_MCP_ENTRY[component["id"]]]
    if kind == "mcp-binary" and asset_path and asset_path.is_file():
        folder = workdir / f"{component['id']}-{version}"
        with zipfile.ZipFile(asset_path) as archive:
            archive.extractall(folder)
        exe = folder / str(component.get("exe_rel") or "")
        if not exe.is_file():
            raise NotPossible(f"{component.get('exe_rel')} not found in {asset_path.name}")
        toolsets = component.get("toolsets")
        return str(exe), ["stdio", *(["--toolsets", str(toolsets)] if toolsets else [])]
    raise NotPossible("no stdio launch command known for this install kind")


def run_handshake(command: str, args: list[str], workdir: Path, env: dict, timeout: int) -> dict:
    spec = base64.b64encode(json.dumps({"command": command, "args": args, "timeout": timeout}).encode("utf-8")).decode("ascii")
    result: dict = {}
    for _attempt in (1, 2):  # a cold npx/uvx download can outlast the first try
        try:
            proc = subprocess.run([sys.executable, str(HANDSHAKE), "--spec", spec], cwd=str(workdir), env=env,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout + 90)
            result = json.loads(proc.stdout.strip().splitlines()[-1])
        except (subprocess.TimeoutExpired, ValueError, IndexError) as exc:
            result = {"ok": False, "reason": f"handshake runner failed: {exc}"}
        if result.get("ok"):
            return result
    return result


def handshake(component: dict, old: str, new: str, workdir: Path, timeout: int,
              new_asset: Path | None = None) -> dict:
    home = workdir / "home"
    home.mkdir(parents=True, exist_ok=True)
    env = _handshake_env(component, home)
    key = component.get("api_key_env")
    needs_key = bool(key) and bool(component.get("key_required") or component.get("api_key_optional") is False)
    old_asset = OFFLINE_DIR / str(component.get("offline_asset")) if component.get("offline_asset") else None
    try:
        new_cmd = launch_spec(component, new, workdir, new_asset)
        old_cmd = launch_spec(component, old, workdir, old_asset)
    except NotPossible as exc:
        return {"status": "not-possible", "reason": str(exc)}
    except (OSError, zipfile.BadZipFile) as exc:
        return {"status": "failed", "reason": f"could not prepare the server: {exc}"}
    new_r = run_handshake(*new_cmd, workdir, env, timeout)
    if not new_r.get("ok"):
        why = str(new_r.get("reason"))
        if needs_key:
            # A keyless start is only "not possible" when the failure is the missing
            # key: the error names it, or the pinned release fails the same way.
            # Anything else (a crash at startup) is a real failure and holds the row.
            if key.lower() in why.lower():
                return {"status": "not-possible",
                        "reason": f"needs {key}; servers are started without keys ({why[:160]})"}
            old_r = run_handshake(*old_cmd, workdir, env, timeout)
            if not old_r.get("ok"):
                return {"status": "not-possible",
                        "reason": f"needs {key}; servers are started without keys and the pinned {old} "
                                  f"fails the same way ({why[:120]})"}
        return {"status": "failed", "reason": f"{new} did not answer initialize + tools/list: {why[:240]}"}
    old_r = run_handshake(*old_cmd, workdir, env, timeout)
    if not old_r.get("ok"):
        return {"status": "failed", "new_tools": [t["name"] for t in new_r.get("per_tool") or []],
                "reason": f"pinned {old} did not answer, so the tool names cannot be compared: {str(old_r.get('reason'))[:200]}"}
    return {"status": "compared",
            "old_tools": [t["name"] for t in old_r.get("per_tool") or []],
            "new_tools": [t["name"] for t in new_r.get("per_tool") or []],
            "old_bytes": old_r.get("schema_bytes"), "new_bytes": new_r.get("schema_bytes")}


# --- offline assets ---------------------------------------------------------

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(url: str, target: Path, timeout: int) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "Ultimate-AI-Starter-Bundle-catalog-audit"})
    with urllib.request.urlopen(request, timeout=max(timeout, 120)) as response, open(target, "wb") as out:
        shutil.copyfileobj(response, out)


def fetch_asset(component: dict, new: str, facts: dict, workdir: Path, timeout: int) -> dict:
    """Download the new offline asset into the temp folder and hash it."""
    old, current = str(component.get("version")), str(component.get("offline_asset"))
    name = current.replace(old, new) if old in current else current
    patterns = list(component.get("asset_match") or [])
    upstream, url = None, None
    if facts.get("kind") == "pypi":
        hit = next((f for f in facts["new"].get("files") or []
                    if any(fnmatch.fnmatch(str(f.get("filename")), p) for p in patterns)), None)
        if hit:
            url, upstream = hit.get("url"), hit.get("sha256")
    elif facts.get("kind") == "github":
        assets = facts["new"].get("assets") or []
        hit = next((a for a in assets if any(fnmatch.fnmatch(str(a.get("name")), p) for p in patterns)), None)
        if hit:
            url = hit.get("url")
            digest = str(hit.get("digest") or "")
            upstream = digest.split(":", 1)[1] if digest.startswith("sha256:") else None
            if not upstream:  # older releases publish a checksums file instead of a digest
                sums = next((a for a in assets if re.search(r"checksums?\.txt$|sha256sums?", str(a.get("name")), re.I)), None)
                if sums:
                    try:
                        sums_path = workdir / "assets" / str(sums["name"])
                        _download(str(sums["url"]), sums_path, timeout)
                        for line in sums_path.read_text(encoding="utf-8", errors="replace").splitlines():
                            parts = line.split()
                            if len(parts) >= 2 and parts[-1].lstrip("*") == hit.get("name"):
                                upstream = parts[0]
                    except Exception as exc:
                        return {"error": f"unknown: checksums download failed: {exc}", "unknown": True}
    if not url:
        return {"error": "no upstream file matches " + ", ".join(patterns)}
    target = workdir / "assets" / name
    try:
        _download(url, target, timeout)
    except Exception as exc:
        return {"error": f"unknown: download of {name} failed: {exc}", "unknown": True}
    return {"file": name, "path": str(target), "size": target.stat().st_size,
            "sha256": _sha256(target), "upstream_sha256": upstream, "source": url}


def verify_target(component: dict, target: dict, *, timeout: int, workdir: Path, min_age_days: float,
                  allow_major=(), allow_licence=(), allow_publisher=(), now: datetime | None = None, fetch=None,
                  do_handshake: bool = True, handshake_timeout: int = 120) -> dict:
    now = now or datetime.now(timezone.utc)
    facts: dict = {}
    hs = None
    if not component.get("owner") and target.get("status") == "stale":
        kind, _, name = str(target.get("source", "")).partition(":")
        old, new = str(target["pinned"]), str(target["latest"])
        try:
            if kind == "npm":
                facts = npm_facts(name, old, new, timeout, fetch)
            elif kind == "pypi":
                facts = pypi_facts(name, old, new, timeout, fetch)
            elif kind == "github":
                facts = github_facts(name, old, new, component, timeout, fetch)
            elif kind == "github-commit":
                facts = content_facts(name, old, new, timeout, fetch)
            else:
                facts = {"error": f"no registry facts for {kind!r}"}
        except Unknown as exc:
            facts = {"error": str(exc)}
        if component.get("offline_asset") and facts.get("kind") in ("pypi", "github"):
            facts["asset"] = fetch_asset(component, new, facts, workdir, timeout)
        if component.get("mcp") and do_handshake and facts.get("kind") in ("npm", "pypi", "github"):
            asset_path = Path(facts["asset"]["path"]) if (facts.get("asset") or {}).get("path") else None
            hs = handshake(component, old, new, workdir, handshake_timeout, asset_path)
    verdict, checks = judge(component, target, facts, hs, now=now, min_age_days=min_age_days, allow_major=allow_major,
                            allow_licence=allow_licence, allow_publisher=allow_publisher)
    out = dict(target, verdict=verdict, checks=checks,
               reasons=[c["detail"] for c in checks if c["result"] != "pass"] or [c["detail"] for c in checks],
               unknown=any(c["result"] == "unknown" for c in checks),
               jump="commit" if facts.get("kind") == "content" else jump_class(str(target.get("pinned")), str(target.get("latest"))))
    if hs:
        out["handshake"] = {k: hs[k] for k in ("status", "reason") if k in hs}
        if hs.get("status") == "compared":
            out["handshake"].update(old_tool_count=len(hs["old_tools"]), new_tool_count=len(hs["new_tools"]),
                                    old_bytes=hs.get("old_bytes"), new_bytes=hs.get("new_bytes"))
    asset = facts.get("asset") or {}
    if asset.get("sha256"):
        out["asset"] = {k: asset[k] for k in ("file", "size", "sha256", "upstream_sha256", "path")}
    if facts.get("kind") == "npm":
        out["npm_integrity"] = facts["new"].get("integrity")
    return out


# --- apply: edit JSON text in place ----------------------------------------

def _object_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) of every {...} object, string-aware."""
    stack, spans, i, in_string = [], [], 0, False
    while i < len(text):
        ch = text[i]
        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == "{":
            stack.append(i)
        elif ch == "}":
            spans.append((stack.pop(), i + 1))
        i += 1
    return spans


def _find_object(text: str, wanted: dict, marker: str) -> tuple[int, int]:
    for start, end in _object_spans(text):
        if text.find(marker, start, end) < 0:
            continue
        try:
            if json.loads(text[start:end]) == wanted:
                return start, end
        except ValueError:
            continue
    raise ValueError(f"object containing {marker} not found in the JSON text")


def _members(text: str, start: int, end: int) -> dict[str, tuple[int, int]]:
    """Top-level members of the object text[start:end]: key -> raw value span."""
    decoder, ws = json.JSONDecoder(), re.compile(r"[\s,]*")
    members, i = {}, start + 1
    while True:
        i = ws.match(text, i).end()
        if text[i] == "}":
            return members
        key, i = json.decoder.scanstring(text, i + 1)
        i = re.compile(r"\s*:\s*").match(text, i).end()
        _value, value_end = decoder.raw_decode(text, i)
        members[key] = (i, value_end)
        i = value_end


def _raw_value(raw: str, old, new) -> str:
    """New raw JSON for one value, touching only what changed."""
    if isinstance(old, str) and isinstance(new, str):
        if new.startswith(old) and raw.endswith('"'):  # an appended evaluation line
            return raw[:-1] + json.dumps(new[len(old):], ensure_ascii=False)[1:-1] + '"'
        for ascii_only in (False, True):
            if json.dumps(old, ensure_ascii=ascii_only) == raw:
                return json.dumps(new, ensure_ascii=ascii_only)
        raise ValueError(f"cannot rewrite {raw[:60]!r} without re-serialising it")
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        decoder, out, i = json.JSONDecoder(), [raw[:1]], 1
        for before, after in zip(old, new):
            start = re.compile(r"[\s,]*").match(raw, i).end()
            _v, stop = decoder.raw_decode(raw, start)
            out.append(raw[i:start])
            out.append(raw[start:stop] if before == after else _raw_value(raw[start:stop], before, after))
            i = stop
        return "".join(out) + raw[i:]
    return json.dumps(new, ensure_ascii=False)


def rewrite_object(text: str, wanted: dict, updated: dict, marker: str, insert_after: str = "version") -> str:
    """Rewrite one JSON object's changed members in place; insert new keys after `insert_after`."""
    start, end = _find_object(text, wanted, marker)
    members = _members(text, start, end)
    eol = "\r\n" if "\r\n" in text else "\n"
    edits = []
    for key, value in updated.items():
        if key in members:
            if wanted.get(key) != value:
                a, b = members[key]
                edits.append((a, b, _raw_value(text[a:b], wanted[key], value)))
        else:
            a, b = members[insert_after]
            line_start = text.rfind("\n", start, a) + 1
            indent = re.match(r"[ \t]*", text[line_start:]).group(0)
            rest = text[b:end]
            if rest.lstrip().startswith(","):  # not the last member: add after its comma
                comma = b + rest.index(",") + 1
                edits.append((comma, comma, f"{eol}{indent}{json.dumps(key)}: {json.dumps(value, ensure_ascii=False)},"))
            else:
                edits.append((b, b, f",{eol}{indent}{json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}"))
    for a, b, raw in sorted(edits, reverse=True):
        text = text[:a] + raw + text[b:]
    return text


def planned_row(component: dict, result: dict, line: str | None) -> dict:
    """The row after a PASS (or only the evaluation line for a HOLD)."""
    row = dict(component)
    if result.get("verdict") == "PASS":
        old, new = str(component["version"]), str(result["latest"])
        source = version_source(component)
        row["version"] = new
        if source and source[0] in ("npm", "pypi"):
            for key in LAUNCH_KEYS:
                value = row.get(key)
                if isinstance(value, str):
                    row[key] = swap_version(value, source[1], old, new)
                elif isinstance(value, list):
                    row[key] = [swap_version(v, source[1], old, new) if isinstance(v, str) else v for v in value]
        if isinstance(row.get("release_tag"), str) and old in row["release_tag"]:
            row["release_tag"] = row["release_tag"].replace(old, new)
        asset = result.get("asset") or {}
        if row.get("offline_asset") and asset.get("file"):
            row["offline_asset"] = asset["file"]
            if "asset_sha256" in row:
                row["asset_sha256"] = asset["sha256"]
        if "npm_integrity" in row and result.get("npm_integrity"):
            row["npm_integrity"] = result["npm_integrity"]
    if line:
        previous = str(row.get("evaluation") or "")
        row["evaluation"] = (previous + " " + line) if previous else line
    return row


def tag_commit(github: dict, tag: str, fetch=None) -> str:
    """The commit a release tag names: a source build pinned by commit moves with its tag."""
    url = f"https://api.github.com/repos/{github['owner']}/{github['repo']}/commits/{urllib.parse.quote(tag, safe='')}"
    return str((fetch or get_json)(url, 30)["sha"])


def evaluation_line(result: dict, today: str) -> str | None:
    """One dated line saying what was checked; None when nothing should be written."""
    if result.get("unknown") or result.get("verdict") not in ("PASS", "HOLD"):
        return None
    if any(c["check"] in ("held", "content") for c in result.get("checks") or []):
        return None  # holds keep their recorded reason; content pins refresh by hand
    details = "; ".join(c["detail"] for c in result["checks"]
                        if result["verdict"] == "PASS" or c["result"] != "pass")
    if result["verdict"] == "PASS":
        return f"{today}: {result['latest']} adopted after audit_catalog_versions.py --verify ({details})."
    return f"{today}: {result['latest']} not adopted ({details})."


def apply_results(results: list[dict], catalog_path: Path, today: str,
                  offline_dir: Path = OFFLINE_DIR, manifest_path: Path = OFFLINE_MANIFEST) -> list[str]:
    """Write PASS rows (and HOLD reasons) into the catalog; returns what changed."""
    text = catalog_path.read_bytes().decode("utf-8")  # a BOM, if any, stays in `text`
    catalog = json.loads(text.lstrip("﻿"))
    by_id = {c.get("id"): c for c in catalog.get("components", [])}
    expected = json.loads(text.lstrip("﻿"))
    expected_by_id = {c.get("id"): c for c in expected.get("components", [])}
    changed, manifest_edits = [], []
    for result in results:
        component_id = str(result["id"]).split(":", 1)[0]
        component = by_id.get(component_id)
        line = evaluation_line(result, today)
        if not component or not line:
            continue
        if result["verdict"] == "HOLD" and f"{result['latest']} not adopted" in str(component.get("evaluation") or ""):
            continue  # this release's hold is already recorded
        row = planned_row(component, result, line)
        if component.get("source_commit") and row.get("release_tag") != component.get("release_tag"):
            try:
                row["source_commit"] = tag_commit(row["github"], row["release_tag"])
            except Exception as exc:  # no commit, no move: the row stays and the run reports it
                result.update(verdict="HOLD", unknown=True)
                result.setdefault("checks", []).append(
                    {"check": "source_commit", "result": "unknown", "detail": f"unknown: {exc}"})
                continue
        text = rewrite_object(text, component, row, f'"id": "{component_id}"')
        expected_by_id[component_id].clear()
        expected_by_id[component_id].update(row)
        changed.append(f"{component_id}: {result['verdict']} {result['pinned']} -> {result['latest']}")
        asset = result.get("asset") or {}
        if result["verdict"] == "PASS" and component.get("offline_asset") and asset.get("path"):
            manifest_edits.append((str(component["offline_asset"]), asset))
    if json.loads(text.lstrip("﻿")) != expected:
        raise RuntimeError("catalog rewrite changed more than the planned values; nothing written")
    for old_name, asset in manifest_edits:
        shutil.copyfile(asset["path"], offline_dir / asset["file"])
        if asset["file"] != old_name and (offline_dir / old_name).is_file():
            (offline_dir / old_name).unlink()
        if manifest_path.is_file():
            mtext = manifest_path.read_bytes().decode("utf-8")
            manifest = json.loads(mtext.lstrip("﻿"))
            entry = next((a for a in manifest.get("assets", []) if a.get("file") == old_name), None)
            if entry:
                new_entry = dict(entry, file=asset["file"], size=asset["size"], sha256=asset["sha256"])
                mtext = rewrite_object(mtext, entry, new_entry, json.dumps(old_name))
                manifest_path.write_bytes(mtext.encode("utf-8"))
        changed.append(f"offline asset {old_name} -> {asset['file']} ({asset['size']} bytes, sha256 {asset['sha256']})")
    if changed:
        catalog_path.write_bytes(text.encode("utf-8"))
    return changed


def other_mentions(results: list[dict], catalog: dict) -> list[str]:
    """Tracked text files that still name a refreshed pin's old version."""
    try:
        files = subprocess.run(["git", "ls-files"], cwd=str(ROOT), capture_output=True, text=True,
                               check=True, timeout=60).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return []
    by_id = {c.get("id"): c for c in catalog.get("components", [])}
    needles = []
    for result in results:
        component = by_id.get(str(result["id"]).split(":", 1)[0]) or {}
        source = version_source(component)
        if result.get("verdict") == "PASS" and source:
            needles.append(re.compile(re.escape(source[1].split("/")[-1]) + r"(?:\[[^\]]*\])?(?:@|==|-)v?"
                                      + re.escape(str(result["pinned"])) + r"(?![\d])"))
    hits = []
    skip = ("CHANGELOG.md", "docs/TOOL-EVALUATIONS.md", "BUNDLED-TOOLS/CATALOG.json", "MANIFEST.json")
    for rel in files:
        if rel in skip or rel.startswith(("BUNDLED-TOOLS/offline/", "BUNDLED-TOOLS/universal-modder/")):
            continue
        try:
            body = (ROOT / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for number, line in enumerate(body.splitlines(), 1):
            if any(n.search(line) for n in needles):
                hits.append(f"{rel}:{number}")
    return hits


def self_test() -> None:
    assert versioned_package("@playwright/mcp@0.0.80") == "@playwright/mcp"
    assert versioned_package("codeburn@0.9.23") == "codeburn"
    assert versioned_package("@latest") is None
    assert version_source({"install": "mcp-npx", "version": "1.2.3",
                           "npx_args": ["-y", "@scope/tool@1.2.3"]}) == ("npm", "@scope/tool")
    assert version_source({"install": "pip-or-wheel", "version": "1.2.3",
                           "pip_spec": "thing[mcp]==1.2.3"}) == ("pypi", "thing")
    assert version_source({"install": "uv-tool", "version": "1.7.0",
                           "install_command": "uv tool install -p 3.13 serena-agent"}) == ("pypi", "serena-agent")
    assert version_source({"install": "zip-extract", "version": "1.2.3",
                           "github": {"owner": "o", "repo": "r"}}) == ("github", "o/r")
    assert version_source({"install": "bundle-source", "version": "6.0.0"}) is None
    assert version_targets({"id": "impeccable", "install": "npx-or-npm",
                            "version": "3.6.1", "npm_spec": "impeccable@3.6.1",
                            "skill_version": "4.1.3",
                            "github": {"owner": "o", "repo": "r"}}) == [
        ("impeccable", "3.6.1", ("npm", "impeccable")),
        ("impeccable:skill", "4.1.3", ("github", "o/r")),
    ]
    assert VERSION_RE.search("release-v1.2.3").group(1) == "1.2.3"
    from unittest.mock import patch
    with patch(__name__ + ".get_json", return_value={"sha": "a" * 40}):
        assert latest_version(("github-commit", "o/r"), 1) == "a" * 40
    assert version_targets({"id": "vendored", "source_commit": "a" * 40,
                            "github": {"owner": "o", "repo": "r"}}) == [
        ("vendored:source", "a" * 40, ("github-commit", "o/r"))]
    with patch(__name__ + ".get_json", return_value=[
        {"tag_name": "engine-v0.1.6"}, {"tag_name": "skill-v4.4.0", "prerelease": True},
        {"tag_name": "skill-v4.3.1"},
    ]):
        assert latest_version(("github", "o/r"), 1, "skill-v") == "4.3.1"
    with patch(__name__ + ".latest_version", return_value="2.0.0"):
        result = audit({"components": [{"id": "held", "version": "1.0.0", "github": {
            "owner": "o", "repo": "r"}, "compatibility_hold": "API migration pending"}]}, 1)
        assert result[0]["status"] == "held" and result[0]["hold"] == "API migration pending"
    assert pin_mismatches({"components": [{"id": "r", "install": "mcp-npx", "version": "2.9.3",
                                           "npx_args": ["-y", "super-mcp-router@2.9.2"]}]}) == [
        "r: version 2.9.3 but super-mcp-router pinned at 2.9.2"]
    assert pin_mismatches({"components": [{"id": "s", "install": "uv-tool", "version": "2.1.0",
                                           "install_command": "uv tool install -p 3.13 serena-agent==2.1.0"}]}) == []
    # A companion CLI on its own release line is not the pinned package.
    assert pin_mismatches({"components": [{"id": "u", "install": "unity-package", "version": "1.11.1",
                                           "github": {"owner": "o", "repo": "r"},
                                           "npx_args": ["-y", "unity-mcp-cli@0.91.0"]}]}) == []
    _now = datetime(2026, 12, 5, tzinfo=timezone.utc)
    _comp = {"id": "thing"}
    _tgt = {"id": "thing", "status": "stale", "pinned": "1.0.0", "latest": "1.1.0"}
    _facts = {"kind": "pypi", "published": "2026-11-20T00:00:00+00:00",
              "old": {"license": {"expression": "MIT"}, "author": "A", "author_email": "a@x.y"},
              "new": {"license": {"expression": "GPL-3.0-or-later"}, "author": "A",
                      "author_email": "a@x.y", "yanked": False, "sha256": "x"}}
    _v, _c = judge(_comp, _tgt, _facts, None, now=_now, min_age_days=3)
    assert _v == "HOLD" and any(c["check"] == "licence" and c["result"] == "hold" for c in _c)
    _v, _c = judge(_comp, _tgt, _facts, None, now=_now, min_age_days=3, allow_licence=("thing",))
    assert _v == "PASS" and any(c["check"] == "licence" and c["result"] == "pass" for c in _c)
    print("catalog freshness self-test PASS")


def _remove_tree(path: Path) -> None:
    for _attempt in range(5):  # a just-stopped server can hold a file for a moment on Windows
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return
        time.sleep(1)


def verify_main(args, catalog: dict, mismatches: list[str], results: list[dict]) -> int:
    wanted = set(args.verify or [])
    by_id = {c.get("id"): c for c in catalog.get("components", [])}
    pending = [r for r in results if r["status"] in ("stale", "held")
               and (not wanted or r["id"] in wanted or r["id"].split(":", 1)[0] in wanted)]
    unknown_ids = wanted - {r["id"] for r in results} - {r["id"].split(":", 1)[0] for r in results}
    workdir = Path(tempfile.mkdtemp(prefix="uabs-pin-verify-"))
    try:
        verdicts = []
        for target in pending:
            component = by_id[target["id"].split(":", 1)[0]]
            if not args.json:
                print(f"verifying {target['id']} {target['pinned']} -> {target.get('latest')} ...", flush=True)
            verdicts.append(verify_target(component, target, timeout=args.timeout, workdir=workdir,
                                          min_age_days=args.min_age_days, allow_major=args.allow_major, allow_licence=args.allow_licence,
                                          allow_publisher=args.allow_publisher,
                                          do_handshake=not args.skip_handshake,
                                          handshake_timeout=args.handshake_timeout))
        # The row's dated lines use the local calendar day, like the rest of the catalog.
        changed = apply_results(verdicts, args.catalog, datetime.now().strftime("%Y-%m-%d")) if args.apply else []
    finally:
        _remove_tree(workdir)
    applied = {v["id"] for v in verdicts if v["verdict"] == "PASS"} if args.apply else set()
    for verdict in verdicts:
        verdict.pop("asset_path", None)
        (verdict.get("asset") or {}).pop("path", None)
        verdict["applied"] = verdict["id"] in applied
    merged = {v["id"]: v for v in verdicts}
    pins = [merged.get(r["id"], r) for r in results]
    stale_left = [p for p in pins if p["status"] == "stale" and not p.get("applied")]
    failed = bool(mismatches or unknown_ids or any(p["status"] == "error" or p.get("unknown") for p in pins))
    if args.json:
        print(json.dumps(_document(pins, mismatches, unknown_ids, changed), indent=2))
    else:
        for problem in mismatches:
            print("MISMATCH " + problem)
        for name in sorted(unknown_ids):
            print(f"UNKNOWN id {name}: not a stale or held catalog pin")
        for verdict in verdicts:
            mark = " (unknown)" if verdict.get("unknown") else ""
            print(f"{verdict['verdict']:5}{mark} {verdict['id']:<24} {verdict['pinned']} -> {verdict.get('latest')}  {verdict.get('jump', '')}")
            for check in verdict["checks"]:
                print(f"        [{check['result']}] {check['check']}: {check['detail']}")
        for line in changed:
            print("APPLIED " + line)
        if changed:
            catalog_after = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
            for hit in other_mentions(verdicts, catalog):
                print("ALSO NAMES THE OLD PIN " + hit)
            for problem in pin_mismatches(catalog_after):
                print("MISMATCH after apply: " + problem)
        print(f"summary: pass={sum(v['verdict'] == 'PASS' for v in verdicts)}, "
              f"hold={sum(v['verdict'] == 'HOLD' for v in verdicts)}, "
              f"owner={sum(v['verdict'] == 'OWNER' for v in verdicts)}, "
              f"unknown={sum(bool(v.get('unknown')) for v in verdicts)}, applied={len(applied)}")
    if failed:
        return 2
    return 1 if stale_left else 0


def _counts(pins: list[dict]) -> dict:
    """Pins by status; `stale` is what waits on a session, `declined` and `owner` are stale but settled."""
    counts = {status: sum(p["status"] == status for p in pins)
              for status in ("current", "held", "stale", "skipped", "error")}
    counts["declined"] = sum(p["status"] == "stale" and bool(p.get("declined")) for p in pins)
    counts["owner"] = sum(p["status"] == "stale" and not p.get("declined") and bool(p.get("owner")) for p in pins)
    counts["stale"] -= counts["declined"] + counts["owner"]
    return counts


def _document(pins: list[dict], mismatches: list[str], unknown_ids=(), changed=()) -> dict:
    counts = _counts(pins)
    return {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "summary": counts, "mismatches": list(mismatches), "unknown_ids": sorted(unknown_ids),
            "applied": list(changed), "pins": pins}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--json", action="store_true",
                        help="one JSON document on stdout; exit 0 nothing stale, 1 stale pins remain, 2 error")
    parser.add_argument("--fail-on-stale", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--verify", nargs="*", metavar="ID",
                        help="judge the newest release of each stale pin (all, or the ids named)")
    parser.add_argument("--apply", action="store_true", help="with --verify: write PASS rows and HOLD reasons")
    parser.add_argument("--allow-licence", action="append", default=[], metavar="ID",
                    help="let a licence change on this row pass (repeatable)")
    parser.add_argument("--allow-publisher", action="append", default=[], metavar="ID",
                        help="let another maintainer of the same repository publish this row's release (repeatable)")
    parser.add_argument("--allow-major", action="append", default=[], metavar="ID",
                        help="let a major jump of this row pass (repeatable)")
    parser.add_argument("--min-age-days", type=float, default=0.0,
                        help="a release younger than this is HOLD (default 0: age reported, not gated; pass a positive value to re-enable a soak)")
    parser.add_argument("--handshake-timeout", type=int, default=120)
    parser.add_argument("--skip-handshake", action="store_true",
                        help="do not start MCP servers (their verdict is then HOLD)")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if args.apply and args.verify is None:
        parser.error("--apply needs --verify")

    catalog = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
    mismatches = pin_mismatches(catalog)
    if args.verify is not None:
        return verify_main(args, catalog, mismatches, audit(catalog, args.timeout))
    if not args.json:
        for problem in mismatches:
            print("MISMATCH " + problem)
    results = audit(catalog, args.timeout)
    if args.json:
        # One parseable document: mismatches travel inside it, not before it.
        print(json.dumps(_document(results, mismatches), indent=2))
        if mismatches or any(x["status"] == "error" for x in results):
            return 2
        return 1 if any(needs_action(x) for x in results) else 0
    else:
        for item in results:
            latest = item.get("latest", "-")
            label = ("declined" if item.get("declined") else "owner" if item.get("owner") else item["status"])
            detail = (item.get("error") or item.get("hold") or item.get("declined")
                      or (item.get("owner") and "updated by its owner: " + item["owner"]) or item.get("source", ""))
            print(f"{label.upper():8} {item['id']:<24} {item['pinned']:<12} {latest:<12} {detail}")
        print("summary: " + ", ".join(f"{key}={value}" for key, value in _counts(results).items()))

    if mismatches or any(x["status"] == "error" for x in results):
        return 2
    if args.fail_on_stale and any(needs_action(x) for x in results):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
