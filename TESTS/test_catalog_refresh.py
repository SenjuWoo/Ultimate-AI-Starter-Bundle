"""Pin refresh verdicts from canned registry answers (no network, no installs).

`audit_catalog_versions.py --verify` decides whether a newer upstream release
may replace a catalog pin. These tables pin the rules: release age, npm/PyPI/
GitHub facts old vs new, the jump class, the MCP tool diff, owner and held
rows, network errors as "unknown", and `--apply` writing the version and every
launch spec together without re-serialising the file.
"""

import json
import sys
import tempfile
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))

import audit_catalog_versions as cat  # noqa: E402

NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)
OLD_TIME, NEW_TIME, FRESH_TIME = "2026-11-01T00:00:00Z", "2026-11-25T00:00:00Z", "2026-12-02T12:00:00Z"

NPM_ROW = {"id": "srv", "install": "mcp-npx", "mcp": True, "version": "1.0.0",
           "npx_command": "npx", "npx_args": ["-y", "srv-mcp@1.0.0"]}
CLI_ROW = {"id": "cli", "install": "npx-or-npm", "version": "1.0.0", "npm_spec": "cli@1.0.0"}


def npm(old=None, new=None, published=NEW_TIME):
    side = {"maintainers": ["alice"], "scripts": [], "license": "MIT", "deprecated": None,
            "integrity": "sha512-x", "signed": True}
    return {"kind": "npm", "published": published, "old": dict(side, **(old or {})), "new": dict(side, **(new or {}))}


def pypi(old=None, new=None):
    side = {"license": {"expression": "MIT", "text": None, "classifiers": []}, "author": "a",
            "author_email": None, "yanked": False, "sha256": True, "files": []}
    return {"kind": "pypi", "published": NEW_TIME, "old": dict(side, **(old or {})), "new": dict(side, **(new or {}))}


def github(new=None, old_publisher="bot"):
    side = {"publisher": "bot", "draft": False, "prerelease": False, "assets": [{"name": "tool-win.zip"}]}
    return {"kind": "github", "published": NEW_TIME, "old": {"publisher": old_publisher},
            "new": dict(side, **(new or {})), "asset_patterns": ["tool-*.zip"]}


def same_tools():
    return {"status": "compared", "old_tools": ["a", "b"], "new_tools": ["a", "b"], "old_bytes": 10, "new_bytes": 11}


def target(latest="1.0.1", status="stale", hold=None, tid="srv"):
    return {"id": tid, "pinned": "1.0.0", "latest": latest, "status": status, "source": "npm:x",
            **({"hold": hold} if hold else {})}


# (name, row, target, facts, handshake, allow_major, verdict, failing check or None)
CASES = [
    ("clean patch passes", NPM_ROW, target(), npm(), same_tools(), (), "PASS", None),
    ("a release one day old is held", NPM_ROW, target(), npm(published=FRESH_TIME), same_tools(), (), "HOLD", "age"),
    ("a new postinstall is held", NPM_ROW, target(), npm(new={"scripts": ["postinstall"]}), same_tools(), (), "HOLD", "install-scripts"),
    ("an install script the pin already had is fine", NPM_ROW, target(),
     npm(old={"scripts": ["install"]}, new={"scripts": ["install"]}), same_tools(), (), "PASS", None),
    ("a maintainer change is held", NPM_ROW, target(), npm(new={"maintainers": ["mallory"]}), same_tools(), (), "HOLD", "maintainers"),
    ("missing integrity is held", NPM_ROW, target(), npm(new={"integrity": None}), same_tools(), (), "HOLD", "integrity"),
    ("a licence change is held", NPM_ROW, target(), npm(new={"license": "BUSL-1.1"}), same_tools(), (), "HOLD", "licence"),
    ("a deprecated release is held", NPM_ROW, target(), npm(new={"deprecated": "use v2"}), same_tools(), (), "HOLD", "deprecated"),
    ("a major jump is held", CLI_ROW, target("2.0.0", tid="cli"), npm(), None, (), "HOLD", "jump"),
    ("--allow-major lets a major jump pass", CLI_ROW, target("2.0.0", tid="cli"), npm(), None, ("cli",), "PASS", None),
    ("a minor jump passes", CLI_ROW, target("1.1.0", tid="cli"), npm(), None, (), "PASS", None),
    ("a removed tool is held", NPM_ROW, target(), npm(),
     {"status": "compared", "old_tools": ["a", "b"], "new_tools": ["a"]}, (), "HOLD", "handshake"),
    ("an added tool passes", NPM_ROW, target(), npm(),
     {"status": "compared", "old_tools": ["a"], "new_tools": ["a", "c"]}, (), "PASS", None),
    ("a server that did not answer is held", NPM_ROW, target(), npm(),
     {"status": "failed", "reason": "no initialize response within 120s"}, (), "HOLD", "handshake"),
    ("no handshake possible: a minor may pass", NPM_ROW, target("1.1.0"), npm(),
     {"status": "not-possible", "reason": "needs KEY"}, (), "PASS", None),
    ("no handshake possible: a major never passes", NPM_ROW, target("2.0.0"), npm(),
     {"status": "not-possible", "reason": "needs KEY"}, ("srv",), "HOLD", "handshake"),
    ("an MCP row without a handshake is held", NPM_ROW, target(), npm(), None, (), "HOLD", "handshake"),
    ("an owner row is reported, not judged", dict(CLI_ROW, owner="reverse-this"), target(tid="cli"), npm(), None, (), "OWNER", None),
    ("a held row stays held", CLI_ROW, target(status="held", hold="API migration pending", tid="cli"), npm(), None, (), "HOLD", "held"),
    ("a registry error is unknown", CLI_ROW, target(tid="cli"), {"error": "registry.npmjs.org: timed out"}, None, (), "HOLD", "registry"),
    ("a yanked PyPI release is held", CLI_ROW, target(tid="cli"), pypi(new={"yanked": True}), None, (), "HOLD", "yanked"),
    ("a PyPI author change is held", CLI_ROW, target(tid="cli"), pypi(new={"author": "b"}), None, (), "HOLD", "author"),
    ("a PyPI file without sha256 is held", CLI_ROW, target(tid="cli"), pypi(new={"sha256": False}), None, (), "HOLD", "sha256"),
    ("a clean PyPI release passes", CLI_ROW, target(tid="cli"), pypi(), None, (), "PASS", None),
    ("a GitHub prerelease is held", CLI_ROW, target(tid="cli"), github({"prerelease": True}), None, (), "HOLD", "release"),
    ("a new GitHub publisher is held", CLI_ROW, target(tid="cli"), github(old_publisher="someone"), None, (), "HOLD", "publisher"),
    ("a missing GitHub asset is held", CLI_ROW, target(tid="cli"), github({"assets": []}), None, (), "HOLD", "asset-present"),
    ("content pins always wait for a read", CLI_ROW, target(tid="cli"),
     {"kind": "content", "commits": 3, "files": 4, "truncated": False, "added_scripts": [], "instruction_files": ["a.md"]},
     None, (), "HOLD", "content"),
]


def test_verdict_table():
    failures = []
    for name, row, tgt, facts, hs, allow, verdict, failing in CASES:
        got, checks = cat.judge(row, tgt, facts, hs, now=NOW, min_age_days=3, allow_major=allow)
        bad = [c["check"] for c in checks if c["result"] not in ("pass", "owner")]
        if got != verdict or (failing and failing not in bad) or (verdict == "PASS" and bad):
            failures.append(f"{name}: got {got} {bad}, want {verdict} {failing}")
    assert not failures, "\n".join(failures)


def test_another_maintainer_can_be_allowed():
    facts = github(old_publisher="someone")
    for allowed, verdict in ((("other",), "HOLD"), (("cli",), "PASS")):
        got, _ = cat.judge(CLI_ROW, target(tid="cli"), facts, None, now=NOW, min_age_days=3, allow_publisher=allowed)
        assert got == verdict, (allowed, got)


def test_unknown_never_passes():
    _, checks = cat.judge(CLI_ROW, target(tid="cli"), npm(published=None), None, now=NOW, min_age_days=3)
    assert any(c["check"] == "age" and c["result"] == "unknown" for c in checks)


def test_network_error_through_verify_target_is_unknown():
    def offline(url, timeout):
        raise urllib.error.URLError("network unreachable")

    with tempfile.TemporaryDirectory() as tmp:
        result = cat.verify_target(CLI_ROW, dict(target(tid="cli"), source="npm:cli"), timeout=1,
                                   workdir=Path(tmp), min_age_days=3, now=NOW, fetch=offline)
    assert result["verdict"] == "HOLD" and result["unknown"], result
    assert cat.evaluation_line(result, "2026-12-03") is None, "an unknown must not be written into the row"


def test_npm_facts_from_a_canned_packument():
    packument = {"time": {"1.0.0": OLD_TIME, "1.0.1": NEW_TIME}, "versions": {
        "1.0.0": {"maintainers": [{"name": "alice", "email": "a@example.invalid"}], "license": "MIT",
                  "dist": {"integrity": "sha512-old"}},
        "1.0.1": {"maintainers": [{"name": "alice"}], "license": "MIT", "scripts": {"postinstall": "node x.js", "test": "t"},
                  "dist": {"integrity": "sha512-new", "signatures": [{}]}}}}
    with tempfile.TemporaryDirectory() as tmp:
        result = cat.verify_target(CLI_ROW, dict(target(tid="cli"), source="npm:cli"), timeout=1, workdir=Path(tmp),
                                   min_age_days=3, now=NOW, fetch=lambda url, timeout: packument)
    assert result["verdict"] == "HOLD" and not result["unknown"]
    assert [c["check"] for c in result["checks"] if c["result"] == "hold"] == ["install-scripts"], result["checks"]
    assert result["npm_integrity"] == "sha512-new"


def test_github_release_falls_back_through_tags():
    calls = []

    def fetch(url, timeout):
        calls.append(url)
        if url.endswith("/tags/v1.2.0"):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return {"tag_name": "1.2.0", "author": {"login": "bot"}}

    release = cat.github_release("o/r", "1.2.0", {"version": "1.0.0"}, 1, fetch)
    assert release["tag_name"] == "1.2.0" and calls[-1].endswith("/tags/1.2.0"), calls


# A key-required server started without its key is "not possible" only when the
# failure names the key or the pinned release fails the same way; a crash is a failure.
KEY_CASES = [
    ("error names the key", {"ok": False, "reason": "exit [stderr: DEMO_API_KEY is required]"}, None, "not-possible"),
    ("pinned fails the same way", {"ok": False, "reason": "exited early"}, {"ok": False, "reason": "exited early"}, "not-possible"),
    ("new crashes, pinned answers", {"ok": False, "reason": "SyntaxError at startup"}, {"ok": True, "per_tool": []}, "failed"),
]


def test_key_required_handshake_needs_evidence_of_the_key():
    real_launch, real_run = cat.launch_spec, cat.run_handshake
    with tempfile.TemporaryDirectory() as tmp:
        for label, new_r, old_r, want in KEY_CASES:
            answers = {"2.0.0": new_r, "1.0.0": old_r}
            cat.launch_spec = lambda comp, ver, workdir, asset=None: ("npx", [ver])
            cat.run_handshake = lambda command, args, workdir, env, timeout: answers[args[0]]
            try:
                got = cat.handshake({"id": "demo", "api_key_env": "DEMO_API_KEY", "key_required": True},
                                    "1.0.0", "2.0.0", Path(tmp), 5)
            finally:
                cat.launch_spec, cat.run_handshake = real_launch, real_run
            assert got["status"] == want, (label, got)


def test_swap_version_touches_only_the_named_package():
    assert cat.swap_version("-y @scope/srv@1.0.0", "@scope/srv", "1.0.0", "1.0.1") == "-y @scope/srv@1.0.1"
    assert cat.swap_version("pkg[mcp]==1.0.0", "pkg", "1.0.0", "1.1.0") == "pkg[mcp]==1.1.0"
    assert cat.swap_version("other-pkg@1.0.0 pkg@1.0.0", "pkg", "1.0.0", "2.0.0") == "other-pkg@1.0.0 pkg@2.0.0"
    assert cat.swap_version("pkg@1.0.01", "pkg", "1.0.0", "2.0.0") == "pkg@1.0.01"
    assert cat.jump_class("0.0.85", "0.0.86") == "patch" and cat.jump_class("1.11.1", "2.0.1") == "major"
    assert cat.jump_class("2.0.0", "1.9.9") == "not-newer"


CATALOG = {"pack_version": "1.0.0", "components": [
    {"id": "srv", "install": "mcp-npx", "mcp": True, "version": "1.0.0", "npx_command": "npx",
     "npx_args": ["-y", "srv-mcp@1.0.0", "--flag"], "note": "Run `npx -y srv-mcp@1.0.0` by hand; ünïcode stays.",
     "scope_note": "Measured at srv-mcp@1.0.0 on an older day."},
    {"id": "cli", "install": "npx-or-npm", "version": "1.0.0", "npm_spec": "cli@1.0.0",
     "npm_integrity": "sha512-old", "evaluation": "2026-11-13: 1.0.0 checked."},
    {"id": "py", "install": "pip-or-wheel", "version": "0.4.0", "pip_spec": "py-tool[mcp]==0.4.0",
     "release_tag": "v0.4.0", "offline_asset": "py_tool-0.4.0-win.whl"},
]}


def write_catalog(folder: Path) -> Path:
    path = folder / "CATALOG.json"
    path.write_bytes(json.dumps(CATALOG, indent=2, ensure_ascii=False).replace("\n", "\r\n").encode("utf-8") + b"\r\n")
    return path


def passed(tid, pinned, latest, **extra):
    return {"id": tid, "pinned": pinned, "latest": latest, "status": "stale", "verdict": "PASS", "unknown": False,
            "checks": [{"check": "age", "result": "pass", "detail": "published 2026-11-25, 8.0 days old (minimum 3)"}],
            **extra}


def test_apply_writes_version_and_launch_specs_together():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        path = write_catalog(folder)
        offline = folder / "offline"
        offline.mkdir()
        (offline / "py_tool-0.4.0-win.whl").write_bytes(b"old")
        new_wheel = folder / "download.whl"
        new_wheel.write_bytes(b"new wheel")
        manifest = folder / "OFFLINE-MANIFEST.json"
        manifest.write_bytes(b'{\r\n  "assets": [\r\n    {\r\n      "file": "py_tool-0.4.0-win.whl",\r\n'
                             b'      "size": 3,\r\n      "sha256": "aa"\r\n    }\r\n  ]\r\n}\r\n')
        hold = {"id": "cli", "pinned": "1.0.0", "latest": "1.1.0", "status": "stale", "verdict": "HOLD", "unknown": False,
                "checks": [{"check": "maintainers", "result": "hold", "detail": "maintainers changed: a -> b"}]}
        results = [passed("srv", "1.0.0", "1.0.1"), hold,
                   passed("py", "0.4.0", "0.5.0", asset={"file": "py_tool-0.5.0-win.whl", "size": 9,
                                                         "sha256": "bb" * 32, "path": str(new_wheel)})]
        changed = cat.apply_results(results, path, "2026-12-03", offline_dir=offline, manifest_path=manifest)
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
        rows = {c["id"]: c for c in data["components"]}
        assert len(changed) == 4, changed
        assert rows["srv"]["version"] == "1.0.1"
        assert rows["srv"]["npx_args"] == ["-y", "srv-mcp@1.0.1", "--flag"]
        assert rows["srv"]["note"] == "Run `npx -y srv-mcp@1.0.1` by hand; ünïcode stays."
        assert rows["srv"]["scope_note"] == "Measured at srv-mcp@1.0.0 on an older day.", "history must not be rewritten"
        assert rows["srv"]["evaluation"].startswith("2026-12-03: 1.0.1 adopted after audit_catalog_versions.py --verify")
        assert rows["cli"]["version"] == "1.0.0" and rows["cli"]["npm_spec"] == "cli@1.0.0", "a HOLD changes no pin"
        assert rows["cli"]["evaluation"] == ("2026-11-13: 1.0.0 checked. 2026-12-03: 1.1.0 not adopted "
                                             "(maintainers changed: a -> b).")
        assert rows["py"]["pip_spec"] == "py-tool[mcp]==0.5.0" and rows["py"]["release_tag"] == "v0.5.0"
        assert rows["py"]["offline_asset"] == "py_tool-0.5.0-win.whl"
        assert cat.pin_mismatches(data) == []
        # Formatting is kept: the edited file is still the same indent/CRLF layout.
        assert raw == json.dumps(data, indent=2, ensure_ascii=False).replace("\n", "\r\n").encode("utf-8") + b"\r\n"
        assert not (offline / "py_tool-0.4.0-win.whl").exists() and (offline / "py_tool-0.5.0-win.whl").read_bytes() == b"new wheel"
        entry = json.loads(manifest.read_bytes())["assets"][0]
        assert entry == {"file": "py_tool-0.5.0-win.whl", "size": 9, "sha256": "bb" * 32}
        assert b"\r\n" in manifest.read_bytes() and b"\n  " not in manifest.read_bytes().replace(b"\r\n", b"")
        # A second run records the same hold once.
        again = cat.apply_results([hold], path, "2026-12-03", offline_dir=offline, manifest_path=manifest)
        assert again == [] and path.read_bytes() == raw


def test_apply_moves_the_commit_pin_with_the_release_tag():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "CATALOG.json"
        entry = {"id": "built", "version": "0.4.0", "release_tag": "v0.4.0", "source_commit": "a" * 40,
                 "github": {"owner": "o", "repo": "r"}, "install": "mcp-git-build"}
        path.write_text(json.dumps({"pack_version": "1.0.0", "components": [entry]}, indent=2), encoding="utf-8")
        asked = []
        real, cat.tag_commit = cat.tag_commit, lambda github, tag: asked.append(tag) or "b" * 40
        try:
            cat.apply_results([passed("built", "0.4.0", "0.6.0")], path, "2026-12-30")
        finally:
            cat.tag_commit = real
        row = json.loads(path.read_text(encoding="utf-8"))["components"][0]
        assert (row["release_tag"], row["source_commit"], asked) == ("v0.6.0", "b" * 40, ["v0.6.0"])


def test_apply_leaves_a_row_whose_commit_cannot_be_read():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "CATALOG.json"
        entry = {"id": "built", "version": "0.4.0", "release_tag": "v0.4.0", "source_commit": "a" * 40,
                 "github": {"owner": "o", "repo": "r"}, "install": "mcp-git-build"}
        other = {"id": "plain", "version": "1.0.0"}
        path.write_text(json.dumps({"pack_version": "1.0.0", "components": [other, entry]}, indent=2), encoding="utf-8")
        def offline(github, tag):
            raise urllib.error.URLError("offline")
        results = [passed("plain", "1.0.0", "1.0.1"), passed("built", "0.4.0", "0.6.0")]
        real, cat.tag_commit = cat.tag_commit, offline
        try:
            changed = cat.apply_results(results, path, "2026-12-30")
        finally:
            cat.tag_commit = real
        rows = json.loads(path.read_text(encoding="utf-8"))["components"]
        assert [r["version"] for r in rows] == ["1.0.1", "0.4.0"], rows
        assert len(changed) == 1 and results[1]["unknown"] and results[1]["verdict"] == "HOLD", results[1]


def test_apply_refuses_owner_held_and_unknown_rows():
    with tempfile.TemporaryDirectory() as tmp:
        path = write_catalog(Path(tmp))
        before = path.read_bytes()
        owner = {"id": "cli", "pinned": "1.0.0", "latest": "1.1.0", "verdict": "OWNER", "unknown": False,
                 "checks": [{"check": "owner", "result": "owner", "detail": "owned by x"}]}
        held = {"id": "cli", "pinned": "1.0.0", "latest": "1.1.0", "verdict": "HOLD", "unknown": False,
                "checks": [{"check": "held", "result": "hold", "detail": "held: x"}]}
        unknown = {"id": "cli", "pinned": "1.0.0", "latest": "1.1.0", "verdict": "HOLD", "unknown": True,
                   "checks": [{"check": "registry", "result": "unknown", "detail": "unknown: timeout"}]}
        assert cat.apply_results([owner, held, unknown], path, "2026-12-03") == []
        assert path.read_bytes() == before


def test_json_document_and_exit_codes():
    pins = [{"id": "a", "pinned": "1", "latest": "2", "status": "stale"}]
    doc = cat._document(pins, [])
    assert doc["summary"]["stale"] == 1 and doc["pins"] == pins and doc["mismatches"] == []
    workflow = (ROOT / ".github" / "workflows" / "pins.yml").read_text(encoding="utf-8")
    for needle in ("audit_catalog_versions.py --json", "Catalog pins behind upstream", "issues: write",
                   "persist-credentials: false", "workflow_dispatch", "schedule:"):
        assert needle in workflow, needle
    assert "pull_request" not in workflow, "the drift report must not run for pull requests"


def test_a_declined_release_or_an_owner_row_is_not_open_drift():
    """Only a pin a session can still act on keeps the weekly issue open."""
    age = "published 2026-12-03, 0.6 days old (minimum 3)"
    too_new = {"evaluation": f"2026-11-01: 1.0.0 checked (a). 2026-12-03: 1.1.0 not adopted ({age})."}
    licence = {"evaluation": f"2026-12-03: 1.1.0 not adopted ({age}; licence changed: MIT -> GPL-3.0-or-later)."}
    older = {"evaluation": "2026-12-03: 1.1.0 not adopted (removed or renamed: find_tools). 2026-12-09: 1.2.0 adopted (x)."}
    assert cat.declined_reason(too_new, "1.1.0") is None, "a release that was only too new must come back"
    assert cat.declined_reason(licence, "1.1.0") == "licence changed: MIT -> GPL-3.0-or-later"
    assert cat.declined_reason(older, "1.1.0") == "removed or renamed: find_tools"
    assert cat.declined_reason(older, "1.3.0") is None, "a newer upstream release is a new question"
    assert cat.declined_reason({}, "1.1.0") is None
    pins = [{"id": "open", "status": "stale"},
            {"id": "no", "status": "stale", "declined": "licence changed"},
            {"id": "theirs", "status": "stale", "owner": "other-forge"},
            {"id": "ok", "status": "current"}]
    assert [p["id"] for p in pins if cat.needs_action(p)] == ["open"]
    summary = cat._document(pins, [])["summary"]
    assert (summary["stale"], summary["declined"], summary["owner"], summary["current"]) == (1, 1, 1, 1)
    workflow = (ROOT / ".github" / "workflows" / "pins.yml").read_text(encoding="utf-8")
    assert 'p.get("declined") or p.get("owner")' in workflow, "the issue must not stay open over settled rows"


def test_github_lookups_use_a_token_for_the_api_host_only():
    import os
    saved = {k: os.environ.pop(k, None) for k in ("GITHUB_TOKEN", "GH_TOKEN", "UABS_NO_GH_TOKEN")}
    which, run = cat.shutil.which, cat.subprocess.run
    try:
        # The environment's token wins and no process is started.
        cat._TOKEN_CACHE.clear()
        os.environ["GH_TOKEN"] = "env-value-" + "a" * 20
        cat.shutil.which = lambda _name: (_ for _ in ()).throw(AssertionError("gh must not be asked"))
        assert cat._headers("https://api.github.com/repos/a/b")["Authorization"] == "Bearer env-value-" + "a" * 20
        assert "Authorization" not in cat._headers("https://registry.npmjs.org/x")
        assert "Authorization" not in cat._headers("https://github.com/a/b/releases/download/v1/x.zip")

        # No environment token: the signed-in gh CLI is asked once per process.
        del os.environ["GH_TOKEN"]
        cat._TOKEN_CACHE.clear()
        calls = []

        class Done:
            returncode, stdout = 0, "cli-value-" + "b" * 20 + "\n"

        cat.shutil.which = lambda _name: "gh"
        cat.subprocess.run = lambda *a, **k: (calls.append(a), Done())[1]
        assert cat._headers("https://api.github.com/x")["Authorization"] == "Bearer cli-value-" + "b" * 20
        assert cat._headers("https://api.github.com/y")["Authorization"] == "Bearer cli-value-" + "b" * 20
        assert len(calls) == 1 and list(calls[0][0][1:]) == ["auth", "token", "--hostname", "github.com"]
        assert "Authorization" not in cat._headers("https://pypi.org/pypi/x/json")

        # A warning line before the token, or anything not token-shaped: anonymous.
        for answer in ("warning: something\nghp_" + "c" * 30 + "\n", "not a token\n", "\n"):
            cat._TOKEN_CACHE.clear()
            Done.stdout = answer
            assert "Authorization" not in cat._headers("https://api.github.com/x"), answer
        os.environ["GH_TOKEN"] = "bad value with spaces"
        cat._TOKEN_CACHE.clear()
        cat.shutil.which = lambda _name: None
        assert "Authorization" not in cat._headers("https://api.github.com/x")
        del os.environ["GH_TOKEN"]

        # A redirect to another host loses the header; the same host keeps it.
        handler = cat._SameHostAuth()
        req = cat.urllib.request.Request("https://api.github.com/a", headers={"Authorization": "Bearer t", "User-Agent": "u"})
        away = handler.redirect_request(req, None, 302, "Found", {}, "https://objects.example.net/a")
        same = handler.redirect_request(req, None, 302, "Found", {}, "https://api.github.com/b")
        assert not [k for k in away.headers if k.lower() == "authorization"] and away.headers.get("User-agent") == "u"
        assert [k for k in same.headers if k.lower() == "authorization"]

        # No gh, a failing gh, or the opt-out: anonymous lookups, never an error.
        for which_result, opt_out in ((None, None), ("gh", None), ("gh", "1")):
            cat._TOKEN_CACHE.clear()
            cat.shutil.which = lambda _name, r=which_result: r
            cat.subprocess.run = lambda *a, **k: (_ for _ in ()).throw(OSError("no gh"))
            if opt_out:
                os.environ["UABS_NO_GH_TOKEN"] = opt_out
            assert "Authorization" not in cat._headers("https://api.github.com/x")
    finally:
        cat.shutil.which, cat.subprocess.run = which, run
        cat._TOKEN_CACHE.clear()
        for key, value in saved.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok   " + name)
            except Exception as exc:  # report every failure, not just the first
                failed += 1
                print(f"FAIL {name}: {exc}")
    print(f"\n{failed} failed")
    sys.exit(1 if failed else 0)
