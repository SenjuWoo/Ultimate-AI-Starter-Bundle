"""Release-contract tests for the Ultimate AI Starter Bundle.

Version-agnostic on purpose. Naming the release in the FILENAME and in ~15
assertions meant every bump was a rename plus a find-and-replace, and a
missed one was a red gate on a correct tree. VERSION.txt is the source; this
suite reads it.

Runnable with the Python standard library only:
    python TESTS/test_release_contract.py
"""
from __future__ import annotations

import io
import unittest
from collections import Counter
import json
import re
import sqlite3
import subprocess
import sys
import zipfile
import ast
import hashlib
import importlib.util
import tempfile
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANON = ROOT / "_CANONICAL-SKILLS"
PROVIDERS = ("Antigravity", "Claude", "Codex", "Grok", "Hermes", "Kimi")

VERSION = (ROOT / "VERSION.txt").read_text(encoding="utf-8-sig").strip()   # current bundle version
BARE = VERSION.lstrip("vV")                                               # 7.9.0


def forge_pin() -> dict:
    """Skyrim Forge's CATALOG.json entry: a floor and an asset template, never a pinned release."""
    cat = json.loads((ROOT / "BUNDLED-TOOLS" / "CATALOG.json").read_text(encoding="utf-8-sig"))
    rows = [c for c in cat["components"] if c["id"] == "skyrim-forge"]
    assert len(rows) == 1, "CATALOG.json must declare Skyrim Forge exactly once"
    return rows[0]


def fetched(component: str) -> dict | None:
    """The latest release TOOLS/Get-Companions.ps1 fetched (CI runs it before these
    contracts, release.yml before building), or None where nothing was fetched."""
    index = ROOT / "BUNDLED-TOOLS" / "offline" / "companions.json"
    if not index.is_file():
        return None
    rows = [r for r in json.loads(index.read_text(encoding="utf-8-sig")).get("companions", []) if r.get("id") == component]
    return rows[0] if rows else None


FORGE = fetched("skyrim-forge")
FORGE_ZIP = ROOT / "BUNDLED-TOOLS" / "offline" / (FORGE["asset"] if FORGE else "Skyrim-Forge-not-fetched.zip")


def forge_read(rel: str) -> str | None:
    """A file from the latest Forge release CI fetched, or None where nothing was fetched.

    Forge releases on its own; the bundle pins no version. These contracts read
    whatever Forge released last, so a Forge release that breaks what the bundle
    consumes turns the bundle's CI red (it also runs weekly). Core and offline
    runs skip the checks that need Forge's own files.
    """
    if not FORGE_ZIP.is_file():
        return None
    with zipfile.ZipFile(FORGE_ZIP) as z:
        try:
            return z.read(f"Skyrim-Forge-{forge_version()}/{rel}").decode("utf-8-sig")
        except KeyError:
            raise AssertionError(f"pinned Forge archive has no {rel}")


def ps_code(path: Path) -> str:
    """A PowerShell file with its comments removed.

    A gate that asserts some token is GONE cannot tell code from the comment
    explaining why it is gone, and the explanation is the part that stops
    someone putting it back. Strip `<# ... #>` blocks and whole-line `#`
    comments, then assert against what actually executes.
    """
    text = re.sub(r"(?s)<#.*?#>", "", read(path))
    return "\n".join(l for l in text.split("\n") if not l.strip().startswith("#"))


def forge_version() -> str:
    """The Forge release these contracts check: the fetched latest, else the catalog floor."""
    version = str(FORGE["version"] if FORGE else forge_pin().get("min_version", ""))
    assert re.fullmatch(r"\d+\.\d+\.\d+", version), "Forge version or floor is not X.Y.Z"
    return version


def doctor_fields() -> set[str] | None:
    """Exactly the keys `forge doctor` returns, parsed from the fetched latest release."""
    source = forge_read("skyrim_forge/environment.py")
    if source is None:
        return None
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "doctor":
            for statement in ast.walk(node):
                if isinstance(statement, ast.Return) and isinstance(statement.value, ast.Dict):
                    return {k.value for k in statement.value.keys if isinstance(k, ast.Constant)}
    raise AssertionError("no doctor() returning a dict literal in skyrim_forge/environment.py")

# Generic reliability/cognition coverage deliberately missing from 7.7.15.
SKILLS = {
    "ci-convergence": ("pushed sha", "required checks", "terminal"),
    "one-shot-completion": ("acceptance criteria", "implied deliverables", "verify"),
    "fresh-install-proof": ("empty", "unicode", "idempotent"),
    "artifact-proof": ("built artifact", "extract", "entrypoint"),
    "failure-recovery-loop": ("root cause", "smallest reproducer", "full gate"),
    "state-resumption": ("reconstruct", "actual files", "ledger"),
    "dependency-capability-check": ("version", "capability", "fallback"),
    "reasoning-economy": ("rework", "cache", "state ledger"),
    "assumption-audit": ("assumption", "verify", "unknown"),
    "regression-sweep": ("sibling", "regression", "changed boundary"),
    "config-preservation": ("backup", "merge", "round-trip"),
    "path-portability": ("spaces", "unicode", "absolute"),
    "version-sync": ("single source", "version", "drift"),
    "side-effect-safety": ("irreversible", "scope", "rollback"),
    "real-boundary-testing": ("real boundary", "mock", "integration"),
    "source-of-truth": ("authority", "derived", "drift"),
    "requirements-traceability": ("requirement", "evidence", "coverage"),
    "evidence-calibration": ("fact", "inference", "confidence"),
    "research-verification": ("primary source", "freshness", "corroborate"),
    "edge-case-matrix": ("boundary", "empty", "malformed"),
    "reproducible-builds": ("deterministic", "toolchain", "hash"),
    "migration-rollback": ("migration", "rollback", "backup"),
    "security-boundaries": ("trust boundary", "least privilege", "untrusted"),
    "secret-hygiene": ("secret", "credential", "redact"),
    "performance-evidence": ("profile", "baseline", "measure"),
    "automation-first": ("manual step", "automate", "fallback"),
    "api-compatibility": ("contract", "backward", "consumer"),
    "data-integrity": ("serialization", "atomic", "validate"),
    "concurrency-safety": ("race", "lock", "idempotent"),
    "observability-first": ("logs", "diagnostic", "correlation"),
    "prompt-cache-discipline": ("stable prefix", "session", "cached_tokens"),
    "context-compaction-fidelity": ("constraints", "identifiers", "unresolved"),
    "condition-based-waiting": ("poll", "terminal state", "timeout"),
    "failure-injection-testing": ("permission", "network", "partial"),
    "upgrade-path-testing": ("previous version", "fresh install", "preserve"),
    "process-lifecycle-cleanup": ("child process", "cleanup", "exit"),
    "shell-boundary-safety": ("quoting", "exit code", "powershell"),
    "ambiguity-resolution": ("ambiguity", "assumption", "material"),
    "contradiction-detection": ("conflict", "authority", "reconcile"),
    "invariant-driven-design": ("invariant", "boundary", "violation"),
    "adversarial-self-review": ("falsify", "counterexample", "evidence"),
    "minimal-reproducer": ("smallest", "reproduce", "variable"),
    "transactional-updates": ("atomic", "backup", "commit"),
    "partial-success-accounting": ("partial", "status", "failure"),
    "supply-chain-verification": ("provenance", "hash", "signature"),
    "artifact-provenance": ("commit", "toolchain", "provenance"),
    "numerical-sanity-check": ("units", "range", "magnitude"),
    "resource-budgeting": ("budget", "cost", "headroom"),
    "fallback-degradation": ("fallback", "capability", "silent"),
    "retry-idempotency": ("retry", "idempotent", "backoff"),
    "error-taxonomy": ("transient", "permanent", "configuration"),
    "user-intent-lock": ("user intent", "acceptance", "optimization"),
    "test-oracle-quality": ("oracle", "false positive", "mutation"),
    "deterministic-selection": ("order", "tie-break", "deterministic"),
    "compatibility-matrix": ("matrix", "platform", "version"),
    "environment-parity": ("environment", "ci", "production"),
    "schema-evolution": ("schema", "migration", "backward"),
}


def read(path: Path) -> str:
    if not path.exists() and path.is_relative_to(CANON):
        rel = path.relative_to(CANON)
        packs = json.loads((ROOT / 'BUNDLED-TOOLS/PACKS.json').read_text())['packs']
        if rel.parts[0] in packs['skyrim']['skills']:
            payload = forge_read('integrations/skyrim-pack/skills/' + rel.as_posix())
            if payload is None:
                raise unittest.SkipTest('Core delegates Skyrim content validation to the pinned Forge release')
            return payload
    return path.read_text(encoding="utf-8-sig")


def shipped_files() -> list[Path]:
    """Tracked checkout files, or every file in an extracted release."""
    if not (ROOT / ".git").exists():
        return [path for path in ROOT.rglob("*") if path.is_file()]
    raw = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout
    return [ROOT / rel for rel in raw.decode("utf-8").split("\0") if rel]


def frontmatter(text: str) -> tuple[str, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    assert m, "missing YAML frontmatter"
    return m.group(1), m.group(2)


def description_from_fm(fm: str) -> str:
    m = re.search(r"^description:\s*(.*?)(?=^\w+:|\Z)", fm, re.S | re.M)
    return " ".join((m.group(1) if m else "").split()).strip("'\"")


# One-page discipline skills were folded into these routers: each body is a
# reference file there and its old trigger line is a row in the router table.
DISCIPLINE_ROUTERS = ("reliability-engineering", "verification-discipline",
                      "reasoning-discipline", "token-efficiency",
                      "release-checklist", "coding-discipline")


def _find_folded_ref(name: str):
    for r in DISCIPLINE_ROUTERS:
        for rel in (f"references/{name}.md", f"references/{name}/GUIDE.md", f"references/{name}/SKILL.md"):
            cand = CANON / r / rel
            if cand.is_file():
                return r, cand, rel
    return None


def test_skills() -> None:
    missing = []
    for name, tokens in SKILLS.items():
        p = CANON / name / "SKILL.md"
        if p.is_file():
            text = read(p)
            fm, body = frontmatter(text)
            desc = description_from_fm(fm)
            assert desc.startswith("Use when"), f"{name}: description must start 'Use when'"
            assert len(desc) <= 420, f"{name}: description too long ({len(desc)} chars)"
        else:
            found = _find_folded_ref(name)
            if not found:
                missing.append(name)
                continue
            home, p, rel = found
            raw_ref = read(p)
            body = frontmatter(raw_ref)[1] if raw_ref.lstrip().startswith("---") else raw_ref
            router = read(CANON / home / "SKILL.md")
            assert f"`{rel}`" in router, (
                f"{name}: {home} no longer routes to its reference ({rel}), so nothing loads it")
        words = len(body.split())
        assert 45 <= words <= 500, f"{name}: body should be concise/useful, got {words} words"
        low = body.lower()
        for token in tokens:
            assert token.lower() in low, f"{name}: missing contract term {token!r}"
    assert not missing, "missing reliability guidance: " + ", ".join(missing)


def test_all_descriptions_under_budget() -> None:
    offenders = []
    for p in sorted(CANON.glob("*/SKILL.md")):
        fm, _ = frontmatter(read(p))
        desc = description_from_fm(fm)
        if len(desc) > 600:  # audit warning threshold ~=150 tokens
            offenders.append((p.parent.name, len(desc)))
    assert not offenders, "oversized always-loaded descriptions: %r" % offenders


def test_specialist_packs_auto_detect_for_one_click_install() -> None:
    """A machine with Skyrim or Reverse evidence gets the layer without a flag."""
    packs = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PACKS.json"))["packs"]
    assert packs["skyrim"].get("auto_detect") is True, (
        "Skyrim reverted to opt-in; a one-click install would skip a Skyrim machine"
    )
    assert packs["reverse"].get("auto_detect") is not False, "Reverse reverted to opt-in"
    readme = read(ROOT / "README.md")
    assert "automatic when Skyrim or Forge is found" in readme
    assert "automatic when its kit is found" in readme
    aio = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md")
    assert "never ask the user to start a tool, server or installer" in aio, (
        "the preamble no longer tells the AI to start project tools itself"
    )


def test_mod_presentation_and_workspace_repair_are_wired() -> None:
    """A public mod page and a messy workspace have an owner and a gate."""
    for rel in (
        "_CANONICAL-SKILLS/workspace-organization/references/mod-workspace-organization.md",
        "_CANONICAL-SKILLS/mod-presentation/SKILL.md",
        "_CANONICAL-SKILLS/mod-presentation/templates/MOD-README.md",
        "_CANONICAL-SKILLS/mod-presentation/templates/NEXUS-BBCODE.txt",
        "TOOLS/workspace_doctor.py",
        "TOOLS/presentation_check.py",
    ):
        assert (ROOT / rel).is_file(), f"missing {rel}"
    gm = read(ROOT / "_CANONICAL-SKILLS" / "game-modding" / "SKILL.md")
    assert "mod-workspace-organization" in gm and "workspace_doctor.py" in gm
    assert "mod-presentation" in gm and "presentation_check.py" in gm
    gate = read(ROOT / "_CANONICAL-SKILLS" / "game-modding" / "references" / "game-mod-ship-gate.md")
    assert "WORKSPACE LAYOUT: PASS|FAIL|N/A" in gate
    assert "PRESENTATION: PASS|FAIL|N/A" in gate


def test_discovery_checks_owner_companions() -> None:
    """The discovery report names the owner tools instead of guessing."""
    # One implementation: TOOLS/discover_tools.ps1 forwards to the skill's script,
    # which is the copy an agent reads. Check the implementation, not the shim.
    text = read(ROOT / "_CANONICAL-SKILLS" / "tool-discovery" / "scripts" / "discover_tools.ps1")
    assert "$report['skyrim-forge']" in text, "Skyrim Forge is not auto-checked"
    assert "SKYRIM_FORGE_ROOT" in text
    assert "$report['reverse-this']" in text, "Reverse THIS! is not auto-checked"
    assert "do not duplicate" in text
    shim = read(ROOT / "TOOLS" / "discover_tools.ps1")
    assert "_CANONICAL-SKILLS" in shim and "discover_tools.ps1" in shim, (
        "the TOOLS entry point stopped forwarding to the one implementation")


def test_state_header_cannot_drift_from_the_release():
    """STATE.md may name a version or none, but never a stale one."""
    state = (ROOT / "STATE.md").read_text(encoding="utf-8-sig")
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8-sig").strip().lstrip("vV")
    rows = [l for l in state.splitlines() if l.startswith("| Release |")]
    assert rows, "STATE.md lost its Release row"
    found = re.findall(r"v(\d+\.\d+\.\d+)", rows[0])
    stale = [v for v in found if v != version]
    assert not stale, ("STATE.md names release(s) %s but VERSION.txt is %s - drop the "
                       "literal or update it" % (", ".join(stale), version))
    # The "Released" row names the last published release. It may trail
    # VERSION.txt only until the Release workflow tags it, so it must name either
    # VERSION.txt or the newest tag (8.54.1 shipped with this row still at 8.54.0).
    released = [l for l in state.splitlines() if l.startswith("| Released |")]
    if released and (ROOT / ".git").exists():
        # Refresh tags best-effort first: `git describe` reads only local
        # tags, so an unfetched newest release makes a stale Released row
        # look allowed here while CI (fresh checkout tags) fails it.
        try:
            subprocess.run(["git", "-C", str(ROOT), "-c", "safe.directory=" + str(ROOT),
                            "fetch", "--tags", "--quiet"], capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            pass
        tag = subprocess.run(["git", "-C", str(ROOT), "-c", "safe.directory=" + str(ROOT),
                              "describe", "--tags", "--abbrev=0"], capture_output=True, text=True)
        allowed = {version}
        if tag.returncode == 0:
            allowed.add(tag.stdout.strip().lstrip("vV"))
        named = re.findall(r"v(\d+\.\d+\.\d+)", released[0])
        assert named and set(named) <= allowed, (
            "STATE.md Released row names %s; expected one of %s (tags auto-fetched best-effort; check `git fetch --tags` completed if a release was just tagged)" % (named, sorted(allowed)))


def test_public_model_docs_match_the_effective_starter_default() -> None:
    """Three pages cannot disagree with the config about the shipped model."""
    starter = HERMES_STARTER.read_text(encoding="utf-8")
    match = re.search(r"(?m)^  default: (\S+)$", starter)
    assert match, "the starter no longer declares model.default"
    default = match.group(1)
    for page in ("README.md", "docs/HERMES-MODELS.md", "docs/GUIDE.md"):
        text = read(ROOT / page)
        assert default in text, f"{page} never names the shipped default {default}"
        stale = re.search(r"(default|main model)[^\n]{0,60}particle-ai/particle-1", text, re.I)
        assert not stale, f"{page} still calls another model the default: {stale.group(0)!r}"


def test_documented_skill_counts() -> None:
    actual = len(list(CANON.glob("*/SKILL.md")))
    # No pinned number here: the count is whatever the tree holds, and every
    # place that RESTATES it must agree. Pinning it meant a deliberate removal
    # failed this gate as if it were an accident.
    # 8.30.0 folded 52 one-page skills into routers and moved game skills to forges.
    assert actual > 60, f"canonical tree looks truncated: {actual} skills"
    readme = read(ROOT / "README.md")
    changelog = read(ROOT / "CHANGELOG.md")
    history = changelog.split(f"## {BARE}", 1)[1].split("\n## ", 1)[0]
    validation = json.loads(read(ROOT / "VALIDATION.json"))
    packs = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PACKS.json"))["packs"]
    missing = sorted(s for p in packs.values() if not p.get("owner") for s in p["skills"] if not (CANON / s / "SKILL.md").is_file())
    assert not missing, f"PACKS.json names skills the tree does not have: {missing}"
    skyrim = len(packs["skyrim"]["skills"])
    general = actual - len({s for p in packs.values() if not p.get("owner") for s in p["skills"]})
    assert f"{general} general skills per AI" in readme, "README skill count drift"
    # Forge owns its pack's size; a restated number goes stale on Forge's next release.
    assert skyrim and not re.search(r"plus \d+ with the Skyrim pack", readme), "README restates Forge's skill count"
    assert f"{actual} canonical skills total" in changelog, "CHANGELOG skill count drift"
    assert str(actual) in history, "release history does not state the shipped skill count"
    assert validation.get("canonical_skills") == actual, "VALIDATION canonical skill count drift"
    assert validation.get("registry_entries") == actual, "VALIDATION registry count drift"
    assert validation.get("provider_trees") == 6, "VALIDATION provider tree count drift"


def test_bootstrap() -> None:
    start = ROOT / "START-HERE.bat"
    assert start.is_file(), "canonical START-HERE.bat missing"
    raw = start.read_bytes()
    assert raw.startswith(b"@echo off"), (
        "START-HERE.bat must begin with ASCII @echo off. A UTF-8 BOM makes "
        "cmd.exe execute a mangled first token and print "
        "a command-not-found error before every install."
    )
    txt = read(start).lower()
    assert "install-aio.ps1" in txt
    assert "set \"exitcode=%errorlevel%\"" in txt
    assert "exit /b %exitcode%" in txt

    # START-HERE.bat is the ONLY local launcher. v8.1.0 deleted
    # INSTALL-V8-AIO.bat, which called it and nothing else: a second name for
    # one action, and a sixth place the version had to be restated by hand.
    assert not (ROOT / "INSTALL-V8-AIO.bat").exists(), (
        "the version-stamped launcher alias is back; one action needs one name"
    )

    ps = read(ROOT / "INSTALL-AIO.ps1")
    # The installer reads VERSION.txt once; a literal copy went stale on bump.
    assert "Join-Path $PackRoot 'VERSION.txt'" in ps and "v$BundleVersion" in ps, (
        "AIO no longer derives its version from VERSION.txt")
    doctor = "Test-Installed-State.ps1"
    assert doctor in ps, "final install-state doctor is not invoked"
    assert ps.index(doctor) < ps.index('INSTALL COMPLETE'), "doctor must run before success banner"
    assert "Optional Forge" not in ps, "Forge still presented as manual optional next step"
    assert "BUNDLED-TOOLS\\skyrim-forge" not in ps, "AIO still reads a vendored Forge tree"
    assert "$skyrimPackOn" in ps and "Resolve-UabsPackSelection" in ps, "AIO installs Skyrim content without the pack decision"
    assert "-BundleVersion" not in ps_code(ROOT / "INSTALL-AIO.ps1"), (
        "AIO still negotiates a bundle version with its own subtree"
    )
    assert "Microsoft.DotNet.Runtime.10" in ps, ".NET 10 runtime is required for houseCARL 2.x"
    assert "Oven-sh.Bun" in ps and "Find-UabsBunExecutable" in ps, "default Claude plugin install does not provision Bun"
    assert "Microsoft\\WinGet\\Packages\\Oven-sh.Bun_" in ps, "current-process Bun discovery misses Winget's package directory"
    assert "claude-mem','telemetry','disable" in ps, "claude-mem telemetry is left on by the AIO"
    assert "claude-mem','start" in ps, "claude-mem install still leaves its worker as a manual step"




def test_release_checklist_exact_sha_contract() -> None:
    p = CANON / "release-checklist" / "SKILL.md"
    text = read(p).lower()
    assert ("required sub-skill" in text or "required sub-guide" in text) and "ci-convergence" in text, (
        "release checklist does not delegate CI convergence"
    )
    assert "exact pushed sha" in text or "exact pushed commit" in text, "release checklist can still follow the wrong run"
    assert "--branch main --limit 1" not in text, "release checklist still polls latest-on-main instead of the pushed SHA"


def test_github_flags_are_queried_after_push() -> None:
    """A green workflow is not a clean security tab.

    Creating or updating any repository can open Dependabot, code-scanning,
    and secret-scanning alerts after the workflow is already green. The wired
    preamble and the push skills fix that repository and query again. A failed
    query is not zero, and a 404 on code quality is not zero findings.
    """
    convergence = read(CANON / "release-checklist" / "references" / "ci-convergence" / "GUIDE.md").lower()
    discipline = read(CANON / "coding-discipline" / "SKILL.md").lower()
    release = read(CANON / "release-checklist" / "SKILL.md").lower()
    fleet = read(CANON / "github-fleet-maintenance" / "SKILL.md").lower()
    aio = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md").lower()
    probe = read(ROOT / "TOOLS" / "Get-GitHubFlags.ps1")
    for text in (convergence, discipline, release, fleet):
        assert "get-githubflags.ps1" in text, "push etiquette does not name the flag probe"
        assert "gh api" in text, "push etiquette only works inside this pack checkout"
        assert "fix the cause" in text, "open alerts are reported instead of fixed"
        assert "this personal public repository" not in text
        assert "2026-10-07" not in text
    assert "github alerts:" in aio
    assert "dependabot" in aio and "code-scanning" in aio and "secret-scanning" in aio
    assert "get-githubflags.ps1" in aio and "gh api" in aio
    assert "do not dismiss" in aio
    assert "senjuwoo" not in aio
    assert "flags=unknown" in convergence, "a failed flag query can still be treated as clean"
    assert "do not dismiss" in convergence, "open flags can be dismissed instead of fixed"
    assert "outside that push" not in convergence, "alerts outside one push are still report-only"
    assert "code_quality=unavailable" in convergence, "a missing code-quality API can count as zero findings"
    assert "do not print" in convergence and "secret" in convergence
    lowered = probe.lower()
    for endpoint in (
        "dependabot/alerts?state=open",
        "code-scanning/alerts?state=open",
        "secret-scanning/alerts?state=open",
        "code-quality/setup",
        "code-quality/findings?state=open",
    ):
        assert endpoint in lowered, "flag probe does not name " + endpoint
    assert not re.search(r"\.secret\b", probe), "flag probe selects secret material"
    assert "do not add osv-scanner, gitleaks, or zizmor" in convergence


def test_no_skill_restates_the_pack_version() -> None:
    """A skill that restates the release number is a drift point, not a fact.

    `final_pack_version` lived in 37 skills. Nothing read it at runtime; its only
    consumer was a contract asserting it stayed current, so the field existed to
    serve its own test. 36 of the 37 had drifted anyway -- 4.3.0, 5.0.0 and
    5.1.0 inside a 7.9.x pack -- which makes it worse than useless as a version
    signal. VERSION.txt is the single authority, and a file that does not
    restate a number cannot disagree with it.
    """
    offenders = [
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob("SKILL.md")
        if "final_pack_version" in read(p)
    ]
    assert not offenders, (
        "skills restate the pack version again (drift point re-introduced): "
        + ", ".join(sorted(offenders)[:10])
    )


def test_provider_bootstrap_contract() -> None:
    p = ROOT / "TOOLS" / "Ensure-Provider-CLIs.ps1"
    assert p.is_file(), "fresh-Windows provider bootstrap is missing"
    text = ps_code(p)
    expected = {
        "Claude": "https://claude.ai/install.ps1",
        "Grok": "https://x.ai/cli/install.ps1",
        "Kimi": "https://code.kimi.com/kimi-code/install.ps1",
        "Hermes": "https://hermes-agent.nousresearch.com/install.ps1",
    }
    for provider, url in expected.items():
        assert provider in text and url in text, f"{provider}: official Windows installer missing"
    assert "Get-Command npm.cmd -CommandType Application" in text, "Codex bootstrap can select Windows' unsigned npm.ps1 shim"
    assert "install -g '@openai/codex'" in text, "Codex bootstrap does not install the official Windows npm package"
    assert "Refresh-ProcessPath" in text, "provider installers can update User PATH without the current process seeing it"
    assert "AUTH_REQUIRED" in text, "unavoidable account/OAuth state must be reported explicitly"
    assert "Anthropic.ClaudeCode" in text, "Claude official WinGet fallback missing"
    assert "powershell.exe" in text.lower() and "'-File'" in text, "vendor installers are not isolated in a child PowerShell"
    vendor = text[text.index("function Invoke-VerifiedOfficialScript"):text.index("function Install-CodexCli")]
    assert "$LASTEXITCODE" in vendor and "throw" in vendor, "vendor installer child exit code is not fail-closed"
    regression = ROOT / "TESTS" / "Test-ProviderBootstrap.ps1"
    assert regression.is_file(), "provider bootstrap has no disposable-profile behavior regression"
    if sys.platform == "win32":
        result = subprocess.run(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(regression), "-PackRoot", str(ROOT)],
            capture_output=True, text=True, timeout=90,
        )
        assert result.returncode == 0 and "PROVIDER BOOTSTRAP GATE: PASS" in result.stdout, (
            "provider bootstrap/startup/doctor behavior failed:\n" + result.stdout + result.stderr
        )


def test_gate_and_remote_fail_closed() -> None:
    gate = read(ROOT / "TOOLS" / "Install-Completeness-Gate.ps1")
    assert "-split ','" in gate or '-split ","' in gate, "comma-delimited child-process provider args are not normalized"
    assert "Codex   skill/native-plugin enforcement" in gate, "Codex zero-chore gate policy not present"
    assert "Codex will ask once" not in gate, "Codex still requires a manual trust prompt"
    assert "$wireArgs += '--approve'" in gate, "Hermes exact bundle-hook consent missing"
    assert "hooks_auto_accept=true" not in ps_code(ROOT / "TOOLS" / "Install-Completeness-Gate.ps1"), (
        "the installer blanket-approves future third-party Hermes hooks"
    )

    remote = read(ROOT / "INSTALL-REMOTE.ps1")
    # The guard gained a rollback body, so assert the behaviour, not one spelling:
    # a failing child must reach Fail carrying its exit code.
    assert "if ($LASTEXITCODE -ne 0)" in remote, "remote installer ignores the child installer's exit code"
    assert "Fail ('installer exit code: '" in remote, "remote installer can still print DONE after installer failure"
    assert "restored the previous install" in remote, "a failed installer no longer rolls the tree back"
    assert "Programs\\Ultimate-AI-Starter-Bundle" in remote, "remote installer still uses a version-stamped/state path"
    assert "$dest = $DestRoot" in remote and "$dest + '.previous'" in remote, (
        "remote installer lacks stable destination plus rollback"
    )
    assert "archive version $extractedVersion does not match requested tag $tag" in remote, (
        "remote installer does not validate extracted bytes against the requested release"
    )

    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    block = common[common.index("function Install-UabsWinget"):]
    block = block[: block.index("function ", 10)]
    assert "$LASTEXITCODE" in block and ("return $false" in block or "throw" in block), "winget failures are not checked"


def test_hermes_cost_contract() -> None:
    for path in (ROOT / "1-TAILORED-PROVIDER-TREES" / "Hermes" / "COPY-TO-PROVIDER-HOME" / "config.yaml",):
        cfg = read(path)
        # DeepSeek must actually execute/verify and long tasks must not die at an
        # arbitrary turn ceiling. OpenRouter already retries provider backends,
        # so keep Hermes' whole-request retry layer bounded.
        for token in (
            "max_turns: null",
            "max_iterations: null",
            "reasoning_effort: high",
            "api_max_retries: 2",
            "tool_use_enforcement: true",
            "execution_guidance: true",
            "intent_ack_continuation: true",
            "stall_guards: true",
            "task_completion_guidance: true",
            "parallel_tool_call_guidance: true",
            "verify_on_stop: true",
            "abort_on_summary_failure: true",
            "auto_reload_on_config_change: false",
            "creation_nudge_interval: 0",
        ):
            assert token in cfg, f"{path}: missing Hermes quality/closure setting {token}"

        # 320k absolute cap on the 1M-window default (threshold_tokens is a CAP
        # on context_length * threshold). Without it the ratio waits until
        # ~524k, which is a long, expensive turn past the range where most
        # models hold quality. Prune only when the reclaim is material.
        assert re.search(r"(?m)^\s*threshold_tokens:\s*320000\s*$", cfg), path
        assert re.search(r"(?m)^\s*target_ratio:\s*0\.20\s*$", cfg), path
        assert re.search(r"(?m)^\s*protect_last_n:\s*20\s*$", cfg), path
        assert re.search(r"(?m)^\s*min_tail_user_messages:\s*3\s*$", cfg), path
        assert re.search(r"(?m)^\s*max_attempts:\s*4\s*$", cfg), path
        # Proactive tool-result pruning must stay ON. It is the only mechanism
        # operating between 80k and the 160k full-compression trigger: it
        # replaces individual oversized tool results (>=12,000 chars) and
        # nothing else, gated on reclaiming >=32,768 tokens plus a regrowth
        # rearm so it fires episodically rather than every turn. Setting it to
        # 0 does not save prompt cache -- it defers the work to a FULL
        # compression, which rewrites the entire middle window (a strictly
        # larger cache invalidation) and summarizes reasoning, not just blobs.
        assert re.search(r"(?m)^\s*proactive_prune_tokens:\s*80000\s*$", cfg), path
        assert re.search(r"(?m)^\s*proactive_prune_min_reclaim_tokens:\s*32768\s*$", cfg), path
        assert re.search(r"(?m)^\s*micro_compact:\s*false\s*$", cfg), path
        assert re.search(r"(?m)^\s*idle_compact_after_seconds:\s*0\s*$", cfg), path

        assert re.search(r"(?m)^\s*transient_retries:\s*1\s*$", cfg), path
        assert re.search(r"(?m)^\s*cost_threshold_usd:\s*0\.01\s*$", cfg), path
        assert re.search(r"(?ms)^  background_review:\s*\n\s+enabled:\s*false\s*$", cfg), path
        # Compression runs on the main model: the summarizer prompt is its
        # own [system, user] request (no hot-cache carry-over), but input is
        # bounded (~40k tokens) and compaction is rare; the summary steers the
        # rest of the session, so quality wins. skills_hub stays free (unused).
        aux_start = cfg.index("auxiliary:")
        aux_end = cfg.index("\ndisplay:", aux_start)
        aux = cfg[aux_start:aux_end]
        m = re.search(r"(?ms)^  compression:\n(.*?)(?=^  [a-z_]+:|\Z)", aux)
        assert m, f"{path}: Hermes auxiliary.compression block missing"
        compression = m.group(0)
        assert "provider: openrouter" in compression, path
        assert re.search(r"(?m)^    model: deepseek/deepseek-v4\.1-flash-1214\s*$", compression), path
        assert "timeout: 600" in compression, path

        assert re.search(r"(?m)^\s*cache_ttl:\s*1h\s*$", cfg), path
        assert "response_cache: false" in cfg, path
        assert "response_cache_ttl: 300" in cfg, path
        # Never globally auto-trust future third-party hooks.
        assert not re.search(r"(?m)^hooks_auto_accept:\s*true\s*$", cfg), path
    # Keep both distributable surfaces identical, not a raw local export.


def test_hermes_native_profile_migration_contract() -> None:
    body = read(ROOT / "TOOLS" / "Migrate-HermesProfiles.ps1")
    installer = read(ROOT / "INSTALL-AIO.ps1")
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")

    for token in (
        "profile', 'create'",
        "'--clone-from', 'default'",
        "backup-manifest.json",
        "Get-FileHash",
        "Restore-UabsBackup",
        "Invoke-UabsHermesConfig",
        "if (-not $script:Plan.Count)",
        "Roblox\\mcp.bat",
        "command = 'cmd.exe'",
        "CODEBASE_MEMORY_MCP",
        "codebase-memory-mcp",
        "HOUSECARL_MCP",
        "SKYRIM_MO2_INSTANCE",
        "WithForgeCompatibility",
        "return Get-UabsProfilePrefs 'default'",
        "unowned/user-specific",
        # v8.7.23 retirement sweep: the pack removes the dead references it
        # shipped (an alias mapping to a delisted model, a vision-chain entry
        # pointing at one) without touching anything it did not write.
        "UabsRetiredModels",
        "remove_aliases",
        "vision_chain",
    ):
        assert token in body, f"Hermes native-profile migration lost {token!r}"
    # Reads go through load_config in one process per profile: `hermes config
    # get` masks credential-shaped values, and the MCP map read is written back
    # whole; it also cost ~4 s per key (most of a no-change install).
    assert "'config', 'get'" not in body, "the migrator reads Hermes config through masked per-key CLI calls again"
    assert "hc.load_config()" in body and "$script:UabsHermesReadCache = @{}" in body, (
        "the migrator lost its batched raw reader or no longer clears it after writing"
    )
    # The sweep must match the retired id exactly -- a prefix match would delete
    # a user's alias for a live model that merely shares a name stem.
    assert "$mapped -eq $dead -or $mapped.EndsWith('/' + $dead)" in body, (
        "the retirement sweep no longer matches the dead model exactly"
    )

    # v8.15.0: the core is context7 + headroom + the on-demand toolbox, and
    # GitHub only where gh is not signed in (the registrar's own rule).
    assert "@{ Id = 'context7'; Spec = $context7" in body and "@{ Id = 'headroom'; Spec = $headroom" in body
    assert "$githubInCore = -not (Test-UabsGithubMcpParked)" in body
    assert "@{ Id = 'toolbox'; Spec = $toolbox" in body
    assert "default = @($coreIds)" in body
    assert "code = @($coreIds) + @('codebase-memory-mcp')" in body
    assert "roblox = @($coreIds) + @('Roblox_Studio')" in body
    assert "skyrim = @($coreIds) + @('housecarl')" in body
    assert "creative = @($coreIds) + @('blender', 'unity')" in body
    assert "foreach ($profile in @('code', 'roblox', 'skyrim', 'creative'))" in body
    assert "Remove-UabsServer $profile $maps[$profile] $id 'codebase-memory'" in body, (
        "Hermes codebase-memory can leak back into default/game profiles"
    )
    assert "profiles=$evaluatedProfiles" in installer
    assert "Get-ChildItem -LiteralPath (Join-Path $profileHome 'profiles')" in installer
    for profile in ('blender', 'unity', 'godot', 'web'):
        assert "'%s'" % profile in body, f"Missing Hermes phase {profile}"
    assert "'playwright-mcp' = 'playwright'" in body, 'New web profile cannot pass family verification'
    assert "mcp-profiles.json" in doctor and "scoped_for = @()" in doctor
    assert "'Hermes/' + $profileDir.Name" in doctor, (
        "the doctor cannot report MCP servers isolated in Hermes named profiles"
    )
    cbm_cost = json.loads(read(ROOT / "BUNDLED-TOOLS" / "capability-records" / "codebase-memory.json"))
    assert cbm_cost.get("record") == "mcp-schema-cost"
    assert cbm_cost.get("tools") == 17 and cbm_cost.get("schema_bytes") == 20814, (
        "the codebase-memory doctor cost no longer matches the measured 0.12.1 tools/list surface"
    )
    assert "Migrate-HermesProfiles.ps1" in installer, "the installer no longer runs the profile migration"
    assert "$profileArgs = @('-Apply', '-DeferLiveGateway')" in installer and "-File $hermesProfiles -ArgList $profileArgs" in installer, (
        "the installer no longer applies the migration; a dry run writes nothing "
        "and the profile topology never lands"
    )
    profile_call = installer[installer.index("Invoke-UabsChildScript -Title 'Hermes profile migration'"):]
    profile_call = profile_call[:profile_call.index("$installed['hermes-native-profiles']")]
    assert "$migrateCode -ne 0" in profile_call and "throw" in profile_call, (
        "the installer records Hermes profiles as evaluated even when the child migrator exits nonzero"
    )
    # A live app must defer migration, not be force-closed by its caller.
    assert "Stop-Process" not in installer and "@('gateway', 'stop')" not in installer
    assert "status=$(if ($hermesLive) { 'deferred-live-gateway' }" in installer
    assert (ROOT / "TESTS" / "Test-HermesLiveInstall.ps1").is_file()
    assert "config', 'set'" not in body, "PowerShell 5.1 corrupts nested Hermes JSON passed through config set"


def test_one_click_install_touches_only_installed_providers() -> None:
    """A plain double-click must not download provider CLIs nobody asked for.

    Through v8.0.4 -Providers defaulted to all five and Ensure-Provider-CLIs.ps1
    then fetched each missing one from its vendor script. Someone whose machine
    had only Claude finished a "one-click install" carrying Codex, Grok, Kimi
    and Hermes, and a provider they had deliberately uninstalled reappeared on
    the next run. Auto-detection is now the default; -AllProviders is the
    explicit way back.
    """
    aio = read(ROOT / "INSTALL-AIO.ps1")
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")

    assert re.search(r"(?m)^\s*\[string\[\]\]\$Providers\s*=\s*@\(\s*\)\s*,", aio), (
        "-Providers no longer defaults to empty; a hardcoded default list is "
        "what made the installer bootstrap providers the user does not use"
    )
    assert "Get-UabsInstalledProviders" in aio, "the installer no longer asks what is installed"
    assert "[switch]$AllProviders" in aio, "-AllProviders opt-in is gone"
    assert "none detected - bootstrapping all" not in aio, (
        "an empty detection must never authorize bootstrapping every provider"
    )
    assert "throw 'No supported AI apps detected." in aio, (
        "a fresh machine must ask for explicit provider selection before installation"
    )
    # ValidateSet cannot survive `powershell -File`, which collapses
    # `-Providers Grok,Claude` into one string. START-HERE.bat forwards through
    # -File, so the comma form has to be split by hand before validating.
    assert "ValidateSet('Claude','Codex','Grok','Kimi','Hermes')]" not in aio.replace(" ", ""), (
        "ValidateSet is back on -Providers; it rejects the comma form that "
        "START-HERE.bat produces"
    )
    assert "$_ -split ','" in aio, "the comma form is no longer split before validation"

    assert "function Get-UabsInstalledProviders" in common
    assert "function Resolve-UabsProviderExe" in common
    # Executable presence only. A ~/.kimi-code or ~/.codex directory survives an
    # uninstall; treating it as an install re-wires a removed provider forever.
    detector = common[common.index("function Get-UabsInstalledProviders"):]
    assert "Resolve-UabsProviderExe" in detector, "the detector no longer resolves an executable"

    gate = ROOT / "TESTS" / "Test-ProviderDetection.ps1"
    assert gate.is_file(), "the provider-detection behavior gate is missing"
    assert "Test-ProviderDetection.ps1" in read(ROOT / "TESTS" / "Test-Pack.ps1"), (
        "the detection gate exists but the pack gate never runs it"
    )


def test_claude_mem_is_opt_in() -> None:
    """The one component that is not one-click must not ride the default path.

    claude-mem installs the Bun runtime, starts a background worker daemon and
    needs a Claude Code restart before its tools appear. Three surprises for
    someone who double-clicked one .bat, so it moved behind -WithClaudeMem.
    """
    aio = read(ROOT / "INSTALL-AIO.ps1")
    extras = aio[aio.index("if (-not $CoreOnly -and -not $namedRepair) {"):]
    extras = extras[:extras.index("}")]
    assert "claude-mem" not in extras, (
        "claude-mem is back in the default extras; it pulls in Bun and a "
        "background daemon, which is not a one-click install"
    )
    assert "[switch]$WithClaudeMem" in aio, "-WithClaudeMem opt-in is missing"
    assert "if ($WithClaudeMem)" in aio, "-WithClaudeMem is declared but never honoured"
    # Bun is only fetched for claude-mem, so the opt-out has to remove that too.
    bun = aio[aio.index("$Components -contains 'claude-mem'"):]
    assert "Oven-sh.Bun" in bun[:1200], (
        "the Bun install is no longer gated on claude-mem being requested"
    )


def test_every_defined_contract_is_actually_run() -> None:
    """A contract that is defined but not listed reports nothing, forever.

    CI runs this file as a script, and the script iterates an explicit
    `tests = [...]` list rather than collecting by name. Two contracts sat
    outside that list -- including the one written to guard the Hermes profile
    migration in the same change that added it. They passed under pytest and
    were invisible in CI, which is the worst of both: a green tick for a check
    nobody was running.

    Reading `globals()` is deliberate. Parsing the source for `def test_` would
    be a second opinion about what exists; the module namespace IS what exists.
    """
    module = globals()
    defined = {
        name for name, value in module.items()
        if name.startswith("test_") and callable(value)
        and getattr(value, "__module__", None) == __name__
        and name != "test_every_defined_contract_is_actually_run"
    }
    source = read(Path(__file__))
    # findall + [-1], not index(): the literal "    tests = [" also appears in
    # THIS function's own source, which is earlier in the file. Anchoring on
    # the first occurrence sliced the guard itself, found zero registered
    # names, and reported every contract in the suite as an orphan.
    blocks = re.findall(r"(?ms)^    tests = \[\n(.*?)^    \]", source)
    assert blocks, "the explicit `tests` list is gone; CI runs nothing"
    registered = set(re.findall(r"(test_\w+),", blocks[-1]))
    registered.discard("test_every_defined_contract_is_actually_run")

    orphans = sorted(defined - registered)
    assert not orphans, (
        "defined but never run by CI (add to the `tests` list): " + ", ".join(orphans)
    )
    ghosts = sorted(registered - defined)
    assert not ghosts, (
        "listed but not defined; the script run would crash: " + ", ".join(ghosts)
    )


def test_hermes_tool_budget_is_data_and_internally_consistent() -> None:
    """houseCARL is the most expensive server in the pack; its budget is data.

    45 tools, 167,072 bytes, ~41,768 tokens on EVERY turn -- about 21% of a 200k
    window before the first user message, and billed on a BYOK provider. Hermes
    can filter at the individual-tool level, so the skyrim profile registers a
    subset. The subsets live in CATALOG.json so the numbers can be re-measured
    and checked, and so the next oversized server is a data change.
    """
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    carl = next(c for c in catalog["components"] if c.get("id") == "housecarl")
    budget = carl.get("mcp_tool_budget")
    assert budget, "houseCARL no longer declares an mcp_tool_budget"

    all_tools = budget["all_tools"]
    assert budget["all_schema_bytes"] // 4 == budget["all_tokens_per_turn"], (
        "recorded token figure does not follow from the recorded byte figure"
    )

    # ONE basis for one measurement. Measure-McpSchemaCost reports both a
    # serialized-array total (167,118) and a set of per-tool byte counts that
    # sum to 46 bytes less (167,072). Subset costs can only be built from the
    # per-tool sum, so that is the basis everywhere -- and both figures were
    # briefly in flight, in the release that exists to stop restated numbers
    # drifting. The capability record and the catalog must agree.
    record = json.loads(read(ROOT / "BUNDLED-TOOLS" / "capability-records" / "game-mcp-schema-cost.json"))
    carl_record = next(s for s in record["servers"] if s["id"] == "housecarl")
    assert carl_record["schema_bytes"] == budget["all_schema_bytes"], (
        "the capability record says %s bytes and CATALOG.json says %s for the same "
        "measurement" % (carl_record["schema_bytes"], budget["all_schema_bytes"])
    )
    assert carl_record["approx_tokens_per_turn"] == budget["all_tokens_per_turn"], (
        "the capability record and the catalog disagree on houseCARL's per-turn cost"
    )
    assert carl_record["tools_total"] == all_tools

    sets = budget["sets"]
    for name in ("Full", "Lean", "ReadOnly"):
        assert name in sets, f"tool budget lost the {name!r} set"
        assert sets[name].get("why"), f"{name}: a set with no stated reason is a magic number"

    assert sets["Full"]["tools"] == all_tools
    assert not sets["Full"].get("include") and not sets["Full"].get("exclude"), (
        "Full must carry no filter; it means 'register everything'"
    )

    # Lean is exclusion-based on purpose: a houseCARL update that adds tools
    # keeps them, instead of silently dropping them from an allowlist.
    lean = sets["Lean"]
    assert lean.get("exclude") and not lean.get("include"), (
        "Lean must exclude rather than include, so new upstream tools are not "
        "silently dropped by a stale allowlist"
    )
    assert lean["tools"] == all_tools - len(lean["exclude"]), "Lean tool count does not follow from its exclude list"

    # ReadOnly is inclusion-based on purpose: a new WRITE tool must not appear
    # in a set whose whole promise is that nothing writes.
    ro = sets["ReadOnly"]
    assert ro.get("include") and not ro.get("exclude"), (
        "ReadOnly must be an allowlist, or an upstream update can add a write "
        "tool to the set that promises not to write"
    )
    assert ro["tools"] == len(ro["include"]), "ReadOnly tool count does not match its include list"
    assert len(set(ro["include"])) == len(ro["include"]), "duplicate entry in the ReadOnly allowlist"
    for banned in ("_create", "_bulk_apply", "_set_field", "_remove_", "_merge_", "_compact_"):
        offenders = [n for n in ro["include"] if banned in n]
        assert not offenders, f"ReadOnly includes a write tool: {offenders}"

    for name in ("Lean", "ReadOnly"):
        s = sets[name]
        assert s["tokens_per_turn"] < budget["all_tokens_per_turn"], f"{name} does not save anything"
        assert s["schema_bytes"] // 4 == s["tokens_per_turn"], f"{name}: tokens do not follow from bytes"
        expected_pct = round(100 * (budget["all_schema_bytes"] - s["schema_bytes"]) / budget["all_schema_bytes"])
        assert s["saving_pct"] == expected_pct, (
            f"{name}: stated saving {s['saving_pct']}% but the recorded bytes give {expected_pct}%"
        )


def test_tool_budget_is_applied_without_overwriting_a_user_choice() -> None:
    """The filter is the user's editing surface. Fill it; never replace it.

    `hermes mcp configure <server>` writes tools.include by hand. Re-normalizing
    it on every install is the "puts back what I removed" behavior that provider
    auto-detection exists to end.
    """
    mig = read(ROOT / "TOOLS" / "Migrate-HermesProfiles.ps1")
    aio = read(ROOT / "INSTALL-AIO.ps1")
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")

    assert "mcp_tool_budget" in mig, "the migrator no longer reads the budget from the catalog"
    assert "housecarl_bulk_create" not in mig, (
        "tool names are hardcoded in the migrator again; they belong in CATALOG.json "
        "next to the measurement that justifies them"
    )
    assert "$field -eq 'tools' -and $entry.ContainsKey($field)" in mig, (
        "the migrator no longer preserves an existing tool filter"
    )
    assert "$script:ForceToolset" in mig, "-SkyrimToolset no longer overrides the preserve rule"
    assert "$PSBoundParameters.ContainsKey('SkyrimToolset')" in mig, (
        "the override fires on the default value too, so every run overwrites a hand-edited filter"
    )
    # Full means register everything, which requires REMOVING the filter.
    # Ensure-UabsServer only writes fields present in the spec, so omitting
    # `tools` leaves the old filter installed and the run reports no changes.
    assert "RemoveLeaf" in mig, (
        "-SkyrimToolset Full no longer removes an installed filter; it would report "
        "'already matches' while the previous set is still in effect"
    )

    assert "if ($SkyrimToolset) { $profileArgs +=" in aio, (
        "the installer forwards -SkyrimToolset unconditionally; passing it on every "
        "run sets ForceToolset and replaces the user's own filter each install"
    )

    # A doctor that estimates is worse than one that says nothing: three of
    # houseCARL's 45 tools are a quarter of its bytes, so a per-tool average is
    # not an approximation, it is a wrong number in a confident format.
    assert "hermes_tool_budgets" in doctor, "the doctor no longer reports what a profile costs"
    assert "$budget.all_schema_bytes / $allTools" not in doctor, (
        "the doctor is averaging schema bytes across tools again; it reported "
        "~38,983 tok/turn for a set that measures 31,369"
    )
    assert "cost unmeasured" in doctor, (
        "the doctor no longer refuses to price a hand-picked selection"
    )


def test_retired_skills_are_declared_and_cannot_delete_a_live_skill() -> None:
    """The installer copied skills in and never removed what left the tree.

    Measured at v8.2.0 on a real machine: seven retired skills present in three
    provider trees, twenty-one directories, each offered to the agent NEXT TO
    the skill that replaced it. `skyrim-kid-distribution` and `kid-authoring`
    both claimed to own KID syntax and the retired one documented the older
    dialect -- so this is wrong answers, not clutter.
    """
    retired_path = ROOT / "BUNDLED-TOOLS" / "RETIRED-SKILLS.json"
    assert retired_path.is_file(), "RETIRED-SKILLS.json is missing; the installer cannot clean up after itself"
    data = json.loads(read(retired_path))
    entries = data["retired"]
    assert entries, "the retired list is empty; regenerate with TOOLS/generate_retired_skills.py"

    canonical_root = ROOT / "_CANONICAL-SKILLS"
    canonical = {p.name for p in canonical_root.iterdir() if p.is_dir()}
    live_root_entries = {p.name for p in canonical_root.iterdir()}
    names = [e["name"] for e in entries]
    assert len(names) == len(set(names)), "duplicate entry in the retired list"

    # The one failure that would be unrecoverable: a live skill on the delete
    # list. Every run of the installer would remove a skill it just installed.
    overlap = sorted(set(names) & canonical)
    assert not overlap, (
        f"these names are BOTH shipped and marked retired, so the cleanup would "
        f"delete skills the installer just wrote: {overlap}"
    )
    root_overlap = sorted(set(names) & live_root_entries)
    assert not root_overlap, (
        "retired cleanup targets collide with live canonical root entries: %s"
        % root_overlap
    )
    generator = read(ROOT / "TOOLS" / "generate_retired_skills.py")
    assert "len(parts) >= 3" in generator, (
        "the retired-skill generator can mistake canonical root files for skill directories"
    )
    assert data.get("current_skill_count") == len(canonical), (
        "RETIRED-SKILLS.json was generated against a different tree; "
        "re-run TOOLS/generate_retired_skills.py"
    )
    # A successor, where one exists, must actually exist.
    for entry in entries:
        successor = entry.get("superseded_by")
        if successor:
            assert successor in canonical | set(json.loads(read(ROOT / "BUNDLED-TOOLS/PACKS.json"))["packs"]["skyrim"]["skills"]), (
                f"{entry['name']} points at successor {successor!r}, which is not a shipped skill"
            )


def test_state_md_opens_with_current_state_and_no_dead_status() -> None:
    """The top of STATE.md is what a resuming agent reads first."""
    state = read(ROOT / "STATE.md")
    head = state[:2000]
    assert "## Current verified state" in head, "STATE.md does not open with the current state"
    assert "Release" in head and "Branch" in head and "Next action" in head, (
        "the current-state block is missing the facts a resume needs")
    assert "Not implemented" not in state, (
        "STATE.md still marks work as not implemented; supersede it instead of leaving a contradiction")


def test_retired_skill_deletion_requires_an_ownership_receipt() -> None:
    """A name in RETIRED-SKILLS.json is not proof the pack installed it."""
    body = read(ROOT / "TOOLS" / "Clean-StaleState.ps1")
    assert "managed-skills" in body, "the cleanup never reads the installer's ownership receipts"
    head = body[:body.index('Add-CleanTarget -Kind "skill/')]
    gate = head[head.index("$ledgerEntry"):]
    assert "Get-UabsTreeDigest" in gate, "the receipt is trusted without matching the installed bytes"
    assert "no bundle ownership receipt" in gate and "was modified since" in gate, (
        "a skill without a receipt, or edited after install, must be reported rather than deleted")


def test_cleanup_is_dry_run_by_default_and_scoped_to_pack_files() -> None:
    """A tool that deletes must default to showing, and must only own its own mess."""
    body = read(ROOT / "TOOLS" / "Clean-StaleState.ps1")
    installer = read(ROOT / "INSTALL-AIO.ps1")

    assert "[switch]$Apply" in body, "the cleanup no longer has an -Apply switch"
    # Without this, running the script to LOOK at the plan deletes the files.
    assert "if (-not $Apply) {" in body, "the cleanup no longer short-circuits before deleting"
    assert "Re-run with -Apply" in body, "the dry run no longer says how to proceed"

    # A forge-stamped copy of a retired name (RobloxForge's roblox-game-development) is not ours to delete.
    assert "-Filter '.*-version'" in body and "carries an owner stamp" in body, (
        "Clean-StaleState would delete a forge's own copy of a retired skill name")
    # Deletion targets must be pack-owned names, never a bare directory sweep.
    assert "RETIRED-SKILLS.json" in body, "the cleanup no longer reads the declared retired list"
    assert "Get-UabsPreservedSkillNames" in body and "$preserved -contains $name" in body, (
        "retired-skill cleanup does not honor verified local ownership"
    )
    assert "$canonical.ContainsKey($name)" in body, (
        "the cleanup no longer refuses to delete a name that is in the canonical "
        "tree; a stale retired list could then remove a live skill"
    )
    assert "'SKILL.md'" in body, (
        "the cleanup no longer requires a SKILL.md before removing a directory, "
        "so an unrelated folder sharing a retired name would be deleted"
    )
    for pattern in ("config.toml.*bak*", "settings.json.bak*", "install-*.log", "'dedupe-*'"):
        assert pattern in body, f"the cleanup no longer prunes {pattern}"
    # By far the largest family and the one added last: the plugin dedupe wrote
    # a full skill-tree snapshot on EVERY install. Measured at 160 directories
    # and 52 MB, against 2.1 MB for every .bak file put together.
    assert "Group-Object { ($_.Name -split '-')[1] }" in body, (
        "dedupe snapshots are no longer grouped per provider, so keeping N "
        "would keep N across all providers instead of N for each"
    )

    # Retention must be bounded but never zero-by-accident.
    assert "$KeepBackups = 3" in body and "$KeepLogs = 5" in body, "retention defaults changed silently"
    assert "ValidateRange(1, 200)" in body, "log retention can be set to zero, deleting the evidence of the run that deleted it"

    # Installs apply the scoped cleanup by default: leftovers are the user's
    # complaint, and leaving them forever is not maintenance. The narrower
    # contract that must survive: the script itself still defaults to a dry run
    # (asserted above), the installer passes -Apply explicitly, it records that
    # it applied rather than previewed, and -SkipCleanup opts out.
    assert "Clean-StaleState.ps1" in installer, "the installer never runs the cleanup"
    cleanup = installer[installer.index('if (-not $SkipCleanup -and -not $ToolsOnly)'):]
    cleanup = cleanup[:cleanup.index("$state.status = 'complete'")]
    assert "'-Apply'" in cleanup, "the installer's cleanup would silently do nothing"
    assert "status = 'applied'" in cleanup, "cleanup result is not recorded"
    assert "[switch]$SkipCleanup" in installer, "-SkipCleanup opt-out is gone"
    assert 'Test-InstallerPreservation.ps1' in read(ROOT / 'TESTS/Test-Pack.ps1')


def test_tool_routing_stays_scoped_and_preserves_evidence_boundaries() -> None:
    """General discovery routes to the owner without stale token-cost promises."""
    general = read(CANON / "ai-tooling-stack" / "SKILL.md")
    assert "skyrim-tooling-stack" in general, "general discovery lost its specialist route"
    assert "41,768" not in general and "not schema bytes as billed tokens" in general, (
        "general guidance confuses schema measurements with billed usage")
    skill = forge_read("integrations/skyrim-pack/skills/skyrim-tooling-stack/SKILL.md")
    if skill is None:
        raise unittest.SkipTest("Specialist routing is checked against the owner archive in Full-Offline")
    assert "Forge CLI" in skill and "forge capabilities" in skill
    assert "houseCARL MCP" in skill and (
        "no general CLI replacement" in skill
        or "no field schema, no VFS asset view" in skill
    ), "specialist lost the houseCARL/Forge CLI evidence boundary"
    assert "Installed and enabled are different states" in skill and "project path" in skill
    assert "general `ai-tooling-stack` skill belongs" in skill


def _skill_descriptions() -> dict:
    """name -> description, for every shipped canonical skill."""
    out = {}
    for d in sorted(p for p in CANON.iterdir() if p.is_dir()):
        f = d / "SKILL.md"
        if not f.is_file():
            continue
        raw = f.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), "%s: BOM before frontmatter" % d.name
        txt = raw.decode("utf-8")
        # \s* before the newline: part of the canonical tree is CRLF, and a
        # \n-anchored match would call every one of those skills unloadable.
        m = re.match(r"(?s)^---\s*\n(.*?)\n---\s*\n", txt)
        assert m, "%s: frontmatter block does not close -- not a loadable skill" % d.name
        dm = re.search(r"(?ms)^description:[ \t]*(.*?)(?=^[A-Za-z_-]+:|\Z)", m.group(1))
        assert dm, "%s: no description -- undiscoverable" % d.name
        out[d.name] = " ".join(dm.group(1).split()).strip("\"'")
    return out


def test_skill_index_entry_count_stays_inside_the_measured_budget() -> None:
    """Entry COUNT is the scarce resource, not description length.

    Codex renders its skills index into a fixed ~22.3 KB block split across
    every entry, and each entry costs ~77 chars of name + file path BEFORE it
    describes anything. Measured with `codex debug prompt-input`, one variable
    changed per run: 151 entries -> 80 visible chars, 181 -> 56, 196 -> 40,
    255 -> 16. At 16 chars a description reads "Use when buildin" and the agent
    is routing on skill NAMES alone -- and this pack routes by description.

    Codex also indexes its own system skills and one set per installed plugin,
    so a real machine carries roughly 35-40 entries this pack does not ship.
    The ceiling below leaves room for those.
    """
    skills = _skill_descriptions()
    # 175 canonical + ~40 foreign lands near the 223-entry measured point, where
    # descriptions are down to ~32 chars. Past that the index stops working.
    assert len(skills) <= 175, (
        "%d canonical skills. Codex splits a FIXED index budget across every "
        "entry, so past ~175 the descriptions this pack routes by collapse. "
        "Consolidate into a router with reference files instead of adding "
        "entries -- references are tier 3 and cost nothing." % len(skills)
    )


def test_new_skill_descriptions_are_front_loaded() -> None:
    """At ~40 visible chars the identifying clause has to come first.

    A description whose first 40 characters do not say what the skill is for is
    invisible: that is all the agent sees when the index is over budget.
    """
    skills = _skill_descriptions()
    added = [
        "game-modding",
        "github-fleet-maintenance", "mcp-server-diagnostics", "win64-native-builds",
        "windows-workspace-ops", "game-production-quality",
    ]
    for name in added:
        assert name in skills, "%s is no longer shipped" % name
        head = skills[name][:40].lower()
        # The subject has to appear in the visible window, not after it.
        subject = name.split("-")[0].replace("bethesda", "fallout")
        assert subject in head or any(w in head for w in name.split("-")), (
            "%s: first 40 chars are %r, which never says what it is for. That is "
            "the entire visible description when the index is over budget."
            % (name, skills[name][:40])
        )


def test_megapack_consolidation_kept_every_game() -> None:
    """Consolidation is structural. Losing a game to it would be a silent regression.

    73 hand-installed skills became 8. 67 of them were single-file and 56% of the
    pack's 188 KB was byte-identical boilerplate, so the entries were nearly free
    to remove -- but the CONTENT was not, and it is carried verbatim into tier-3
    reference files that cost nothing in the index.
    """
    routers = {
        CANON / "game-modding": 19,
        CANON / "game-modding" / "references" / "paradox": 5,
        CANON / "game-modding" / "references" / "unity": 7,
        CANON / "game-modding" / "references" / "unreal": 3,
        CANON / "game-modding" / "references" / "bethesda": 2,
    }
    for d, least in routers.items():
        entry = d / ("GUIDE.md" if d.parent.name == "references" else "SKILL.md")
        assert entry.is_file(), "%s router is missing" % d.name
        refs = list((d / "references").glob("*.md"))
        assert len(refs) >= least, (
            "%s has %d reference(s), expected at least %d -- a game or workflow "
            "reference was lost in consolidation" % (d.name, len(refs), least)
        )

    # Named games that must remain reachable, one per family, plus the auxiliary
    # payloads that are easy to drop when moving trees around.
    for rel in (
        "game-modding/references/factorio.md",
        "game-modding/references/cyberpunk2077.md",
        "game-modding/references/MODDING-LAWS.md",
        "game-modding/references/ERROR-REGISTRY.json",
        "game-modding/references/new_version.py",
        "game-modding/references/stardew-valley.md",
        "game-modding/references/unity/references/valheim-jotunn.md",
        "game-modding/references/unreal/references/palworld.md",
        "game-modding/references/bethesda/references/starfield.md",
        "release-checklist/references/docs-heavy-repo-sweep.md",
        "mcp-server-diagnostics/references/provider-cli-ops.md",
    ):
        assert (CANON / rel).is_file(), "%s went missing in consolidation" % rel

    # The laws were stated in 41 files and had drifted into two variants; the
    # single copy must be the SUPERSET, not whichever variant was picked up.
    laws = (CANON / "game-modding" / "references" / "MODDING-LAWS.md").read_text(encoding="utf-8")
    # Assert on the ladder's RUNGS, not on the phrase "Evidence ladder": the
    # file's own preamble explains that 20 of 41 source files dropped the
    # ladder, so a phrase match stayed satisfied by that explanation after the
    # section it describes had been deleted. Falsification caught this.
    for rung in ("user-confirmed-runtime", "runtime-evidenced", "tool-validated",
                 "assistant-claimed", "contradicted"):
        assert rung in laws, (
            "the consolidated laws lost the Evidence ladder (missing rung %r). "
            "That is the half 20 of the 41 source files had already silently "
            "dropped, so building the laws from the wrong variant restores the "
            "drift this release removed" % rung
        )


def test_absorbed_skills_are_declared_and_exclude_live_ones() -> None:
    """Derived history cannot see skills this repo never shipped.

    The mega-pack was installed by hand, so nothing in this repository's history
    records those names. Without a declared set the cleanup leaves the loose
    copies in place, competing with the routers that absorbed them -- the exact
    failure the derived list exists to prevent, arriving from the other side.
    """
    data = json.loads((ROOT / "BUNDLED-TOOLS" / "RETIRED-SKILLS.json").read_text(encoding="utf-8"))
    entries = data["retired"]
    names = {e["name"] for e in entries}
    canonical = {p.name for p in CANON.iterdir() if p.is_dir()}

    gen = (ROOT / "TOOLS" / "generate_retired_skills.py").read_text(encoding="utf-8")
    assert "ABSORBED = {" in gen, "the absorbed set is no longer declared"
    assert "(ever | set(ABSORBED)) - current" in gen, (
        "the generator no longer unions declared absorptions with derived history"
    )

    # A sample from each family; if consolidation is real these cannot be live.
    for name in ("factorio-modding", "minecraft-java-modding", "stellaris-modding",
                 "rimworld-harmony-modding", "palworld-modding", "starfield-modding",
                 "game-mod-tool-router", "roblox-docs"):
        assert name in names, "%s was absorbed but is not on the cleanup list" % name
        assert name not in canonical, "%s is both shipped and marked absorbed" % name

    # Moved to the owner's forges: retired here, and the forge registry routes to them.
    for name in ("saints-row-modding", "roblox-game-development", "minecraft-modding"):
        assert name not in canonical, "%s is back in the canonical tree; the forge owns it" % name
        assert name in names, "%s left the tree without a retirement entry" % name
    assert "autonomous-ai-agents" not in names, (
        "autonomous-ai-agents is a Hermes CATEGORY directory holding Hermes' own "
        "documentation -- removing it is reaching into another product"
    )
    assert data["current_skill_count"] == len(canonical), (
        "RETIRED-SKILLS.json was generated against a different tree; re-run "
        "TOOLS/generate_retired_skills.py"
    )


def test_canonical_tree_carries_no_maintainer_identity() -> None:
    """This repository is public and skills were adopted from a live machine.

    The Hermes-only skills carried a Windows SID, account name, git email, host
    name and absolute profile paths. None of it is reusable by another user and
    all of it identifies one. The pack's own law is "never assume a drive letter,
    folder name, or username".
    """
    patterns = [
        (re.compile(r"\bS-1-5-21-[0-9]{5,}"), "a Windows SID"),
        (re.compile(r"[A-Za-z0-9_.+-]+@(?!example\.(?:com|org|net)\b)"
                    r"(?!\w*\.?(?:test|invalid|localhost)\b)[A-Za-z0-9-]+\.[A-Za-z]{2,}"),
         "a real email address"),
        (re.compile(r"\bprivate-name\b", re.I), "the maintainer's account name"),
    ]
    leaks = []
    for p in CANON.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in (".md", ".txt", ".py", ".ps1", ".json", ".yml", ".yaml"):
            continue
        try:
            txt = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pat, what in patterns:
            if pat.search(txt):
                leaks.append("%s contains %s" % (p.relative_to(ROOT), what))
                break
    assert not leaks, "identity would be published:\n  " + "\n  ".join(leaks)


def test_doctor_counts_every_skill_root_and_never_interpolates() -> None:
    """Counting one directory understated a 255-entry index as 219.

    Codex indexes its own system skills and one set per ENABLED plugin. The
    doctor first saw only this pack's directory (219 reported against a real
    255), then over-corrected into the whole plugin cache (319 reported
    against a real 197). Both numbers looked like measurements. The fallback
    below is the only branch still allowed to estimate, and it has to say so.
    """
    body = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")

    assert "plugins\\cache" in body or "plugins\\\\cache" in body, (
        "the doctor no longer counts plugin skill roots, so its entry count is "
        "lower than what Codex actually renders"
    )
    assert "$indexCount++" in body and "$packCount++" in body, (
        "the doctor no longer separates pack entries from foreign ones"
    )
    # Measured points only. An interpolated number in the shape of a measurement
    # is worse than no number -- that is how ~88 chars got reported as fine.
    for point in ("151", "196", "255"):
        assert point in body, "the measured curve lost its %s-entry point" % point
    assert "estimated from the nearest measured point" in body, (
        "the doctor's fallback no longer says its figure is estimated from the "
        "nearest MEASURED point, so a reader cannot tell a measurement from an "
        "interpolation"
    )
    # The curve is the fallback, never the headline. Asking Codex outranks it.
    assert body.index("debug' 'prompt-input") < body.index("$curve=@("), (
        "the doctor consults its interpolation curve before asking Codex for "
        "the index Codex actually renders"
    )
    # The old advice would now delete shipped skills.
    assert "OPTIONAL Other-Games mega-pack" not in body, (
        "the doctor still tells users to delete the Other-Games mega-pack, which "
        "as of v8.4.0 IS the canonical tree"
    )
    assert "Clean-StaleState.ps1" in body, (
        "the doctor no longer names the cleanup as the lever that removes "
        "absorbed skills automatically"
    )


# The pack ships no fallback chain: the old free chain was weaker than the main
# model and text-only in places. Kept as an empty list so the contracts below
# assert the absence instead of silently skipping.
HERMES_FALLBACK_CHAIN: list[str] = []

HERMES_STARTER = ROOT / "1-TAILORED-PROVIDER-TREES" / "Hermes" / "COPY-TO-PROVIDER-HOME" / "config.yaml"


def _yaml_list_of_models(text: str, key: str) -> list:
    """Model ids under a top-level `key:` block, without a YAML dependency.

    The suite is standard-library only; PyYAML is not guaranteed in CI.
    """
    m = re.search(r"(?ms)^%s:\n(.*?)(?=^[A-Za-z_]|\Z)" % re.escape(key), text)
    if not m:
        return []
    return re.findall(r"^\s*model:\s*(\S+)\s*$", m.group(1), re.M)


def test_hermes_starter_uses_planner_worker_pair() -> None:
    """DeepSeek V4.1 Flash 1214 leads; openrouter/free does utility work.

    Owner pick 2026-12-14 (dead Muse IDs updated 2026-12-21): the
    main model and the research (advisor) delegation route run
    deepseek-v4.1-flash-1214; execute and the delegation fallback run
    openrouter/free. Quality auxiliaries (vision, approval,
    mcp, compression, curator) pin the main model; only the leftover
    skills_hub slot stays free. One on-demand
    MoA preset pairs cheap references with the main-model aggregator, and
    delegation exposes exactly two routes. Title generation and background
    review stay off. TOOLS/set_hermes_routing.py converges existing profiles
    by pack-value fingerprint; docs/HERMES-MODELS.md carries the rationale.
    """
    text = HERMES_STARTER.read_text(encoding="utf-8")
    assert _yaml_list_of_models(text, "fallback_providers") == [], (
        "the starter ships a fallback chain again; a weaker text-only model must "
        "not silently replace the main model")
    assert "fallback_chain:" not in text, (
        "auxiliary.vision.fallback_chain is not a recognized Hermes key; it does nothing")

    aux_start = text.index("auxiliary:")
    aux_end = text.index("\ndisplay:", aux_start)
    aux = text[aux_start:aux_end]
    # Vision pins the main model (same cache family); utility work pins the
    # free model so a large compression context never bills the paid main
    # model. Title generation stays unpinned and disabled.
    aux_pins = {
        "vision": "deepseek/deepseek-v4.1-flash-1214",
        "compression": "deepseek/deepseek-v4.1-flash-1214",
        "skills_hub": "openrouter/free",
        "approval": "deepseek/deepseek-v4.1-flash-1214",
        "mcp": "deepseek/deepseek-v4.1-flash-1214",
        "curator": "deepseek/deepseek-v4.1-flash-1214",
    }
    for task, model in aux_pins.items():
        m = re.search(r"(?ms)^  %s:\n(.*?)(?=^  [a-z_]+:|\Z)" % task, aux)
        assert m, "auxiliary.%s block missing" % task
        block = m.group(1)
        assert "provider: openrouter" in block, (
            "auxiliary.%s does not pin its provider; auto resolves unpredictably" % task)
        assert re.search(r"(?m)^    model: %s\s*$" % re.escape(model), block), (
            "auxiliary.%s is not pinned to %s" % (task, model))
    m = re.search(r"(?ms)^  title_generation:\n(.*?)(?=^  [a-z_]+:|\Z)", aux)
    assert m and "provider: auto" in m.group(1) and re.search(r"(?m)^    model: ''\s*$", m.group(1)), (
        "title generation must stay unpinned (it is disabled)")
    assert re.search(r"(?ms)^  background_review:\s*\n\s+enabled:\s*false\s*$", aux), (
        "background review is enabled and burns uncached tokens")
    assert re.search(r"(?ms)^  title_generation:\s*\n\s+enabled:\s*false\s*$", aux), (
        "automatic title generation is enabled in the shipped default")

    delegation = re.search(r"(?ms)^delegation:\n(.*?)(?=^[a-z_]+:|\Z)", text).group(1)
    assert re.search(r"(?m)^  backend: model_map$", delegation), (
        "delegation lost its two-route model map")
    assert re.search(r"(?m)^      default: execute$", delegation), (
        "execute must be the default delegation route")
    assert re.search(r"(?m)^  max_concurrent_children: 2$", delegation), (
        "delegation concurrency is not limited to 2")
    # Line scan, not a nested-quantifier regex: this file is scanned for ReDoS.
    routes, current = {}, None
    for raw in delegation.splitlines():
        line = raw.strip()
        indent = len(raw) - len(raw.lstrip())
        if line.startswith("- name: ") and indent >= 6:
            current = line.split(":", 1)[1].strip()
            routes[current] = {}
        elif current and indent >= 8 and line.startswith("model: "):
            routes[current]["model"] = line.split(":", 1)[1].strip()
        elif current and indent >= 8 and line.startswith("reasoning_effort: "):
            routes[current]["effort"] = line.split(":", 1)[1].strip()
    assert routes.get("execute") == {"model": "openrouter/free", "effort": "medium"}, (
        "execute route is not the free bulk worker at medium reasoning: %r" % routes.get("execute"))
    assert routes.get("research") == {"model": "deepseek/deepseek-v4.1-flash-1214", "effort": "high"}, (
        "research route is not the main-model advisor at high reasoning: %r" % routes.get("research"))
    assert "google/gemini" not in delegation and "crouton" not in delegation.lower(), (
        "a retired or temporary model is still routed automatically")
    assert re.search(r"(?m)^  model: openrouter/free$", delegation), (
        "the delegation fallback route is not pinned to the free model")
    assert re.search(r"(?m)^  provider: openrouter$", delegation), (
        "the delegation fallback does not pin its provider")

    assert re.search(r"(?m)^  default: deepseek/deepseek-v4\.1-flash-1214$", text), (
        "the starter default moved; update this contract and docs/HERMES-MODELS.md together")
    assert "cache_ttl: 1h" in text
    assert "sort: price" in text and "require_parameters: true" in text
    assert "response_cache: false" in text

    moa = re.search(r"(?ms)^moa:\r?\n(.*?)(?=^[a-z_]+:|\Z)", text)
    assert moa, "the starter lost its MoA block"
    moa_text = moa.group(1)
    preset = re.search(r"(?ms)^    deepseek_particle:\n(.*?)(?=^    default:|^  reference_models:)", moa_text)
    assert preset, "the starter lost its deepseek_particle preset"
    preset_text = preset.group(1)
    # One reliable model: MoA stays defined but off, so nothing silently routes a
    # user turn through a second provider.
    assert re.search(r"(?m)^  default_preset: ''$", moa_text), (
        "a MoA preset is active again; the aggregator was the unreliable piece")
    assert re.search(r"(?m)^  enabled: false$", moa_text), (
        "moa.enabled must stay false in the shipped starter")
    assert re.search(r"(?m)^      enabled: false$", preset_text), (
        "the deepseek_particle preset is enabled")
    assert re.search(r"(?m)^      fanout: user_turn$", preset_text), (
        "MoA fanout is not user_turn")
    refs = re.findall(r"(?m)^        model: (\S+)$", preset_text.split("      aggregator:")[0])
    assert refs == ["deepseek/deepseek-v4.1-flash-1017", "openrouter/free"], (
        "the preset must carry the cheap reference pair (DeepSeek 1017 + openrouter/free): %r" % refs)
    assert re.search(r"(?ms)^      aggregator:\n        provider: openrouter\n        model: deepseek/deepseek-v4\.1-flash-1214\n        reasoning_effort: high$", preset_text), (
        "the aggregator is not the main model at high reasoning")
    for banned in ("google/gemini", "openai/gpt", "anthropic/", "x-ai/grok", "crouton"):
        assert banned not in moa_text.lower(), (
            "the shipped MoA default references %r" % banned)


def test_hermes_routing_fingerprint_migration() -> None:
    """set_hermes_routing moves pack values only; owner choices survive."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "set_hermes_routing", ROOT / "TOOLS" / "set_hermes_routing.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    pack = {
        "model": {"default": "meta/muse-ember-1.1:free", "provider": "openrouter",
                  "aliases": {"muse": "openrouter/meta/muse-spark-1.2-contributor"}},
        "agent": {"max_turns": 150},
        "delegation": {"max_iterations": 50, "model": "meta/muse-ember-1.1:free",
                       "backends": {"model_map": {"options": [
                           {"name": "execute", "model": "meta/muse-ember-1.1:free"},
                           {"name": "research", "model": "deepseek/deepseek-v4.1-flash-1017"}]}}},
        "auxiliary": {"vision": {"provider": "auto", "model": ""},
                      "compression": {"provider": "auto", "model": ""},
                      "approval": {"provider": "auto", "model": ""},
                      "skills_hub": {"provider": "openrouter", "model": "meta/muse-ember-1.1:free"},
                      "mcp": {"provider": "openrouter", "model": "meta/muse-ember-1.1:free"}},
        "moa": {"aggregator": {"model": "deepseek/deepseek-v4.1-flash-1017"},
                "reference_models": [{"model": "meta/muse-ember-1.1:free"}]},
    }
    changes, skip = mod.plan_changes(pack)
    by_path = {c["path"]: c["to"] for c in changes}
    assert not skip
    assert by_path["model.default"] == "deepseek/deepseek-v4.1-flash-1214"
    assert by_path["model.aliases.muse"] == "openrouter/deepseek/deepseek-v4.1-flash-1214"
    assert by_path["delegation.model"] == "openrouter/free"
    assert by_path["delegation.backends.model_map.options.0.model"] == "openrouter/free"
    assert by_path["auxiliary.skills_hub.model"] == "openrouter/free"
    assert by_path["auxiliary.vision.model"] == "deepseek/deepseek-v4.1-flash-1214"
    assert by_path["auxiliary.approval.model"] == "deepseek/deepseek-v4.1-flash-1214"
    assert by_path["auxiliary.mcp.model"] == "deepseek/deepseek-v4.1-flash-1214"
    assert by_path["auxiliary.compression.model"] == "deepseek/deepseek-v4.1-flash-1214"
    assert by_path["moa.aggregator.model"] == "deepseek/deepseek-v4.1-flash-1214"
    assert by_path["moa.reference_models.0.model"] == "openrouter/free"
    # Hermes setup's 150 / the old pack template's 50 converge to unlimited;
    # a finite cap amputates long work mid-task (Hermes default is null).
    assert by_path["agent.max_turns"] is None
    assert by_path["delegation.max_iterations"] is None
    research = [c for c in changes if c["path"].endswith(".1.model")]
    assert research and research[0]["to"] == "deepseek/deepseek-v4.1-flash-1214"

    owner = {
        "model": {"default": "anthropic/claude-opus-5.5", "provider": "openrouter"},
        "agent": {"max_turns": 350},
        "delegation": {"model": "anthropic/claude-opus-5.5", "max_iterations": 77,
                       "backends": {"model_map": {"options": [
                           {"name": "research", "model": "anthropic/claude-opus-5.5"}]}}},
        "auxiliary": {"vision": {"provider": "openrouter", "model": "openai/gpt-5.4-image-2"}},
    }
    changes, skip = mod.plan_changes(owner)
    paths = {c["path"] for c in changes}
    assert "model.default" not in paths and "delegation.model" not in paths
    assert "agent.max_turns" not in paths and "delegation.max_iterations" not in paths
    assert not any(p.startswith("auxiliary.vision") for p in paths)
    assert not any(p.endswith(".0.model") for p in paths)

    local = {"model": {"default": "local-model", "provider": "lmstudio"}}
    changes, skip = mod.plan_changes(local)
    assert changes == [] and "local" in skip


def test_hermes_starter_carries_no_machine_state() -> None:
    """The starter is copied into a stranger's Hermes home.

    It is generated by editing a live config, which is exactly how a local
    LM Studio endpoint, a hook path, or an MCP command with an absolute path
    gets published.
    """
    for rel in ("1-TAILORED-PROVIDER-TREES/Hermes/COPY-TO-PROVIDER-HOME/config.yaml",):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for pattern, what in (
            (r"[A-Za-z]:[\\/]Users[\\/]", "an absolute user profile path"),
            (r"localhost:\d+", "a local endpoint"),
            (r"huggingface\.co/", "a personally downloaded model"),
            (r"lm-studio", "a local LM Studio provider"),
            (r"\bprivate-name\b", "the maintainer account name"),
        ):
            assert not re.search(pattern, text, re.I), "%s contains %s" % (rel, what)
        assert re.search(r"(?m)^mcp_servers:\s*\{\}\s*$", text), (
            "%s ships MCP servers; those are wired per-machine by the installer "
            "and would carry absolute paths" % rel)
        assert all(ord(c) < 128 for c in text), (
            "%s is a DEPLOYED artifact and must stay pure ASCII -- Hermes re-saves "
            "it with its own YAML writer" % rel)
        for forbidden in ("command_allowlist:", "custom_providers:", "hooks:",
                          "known_builtin_toolsets:", "known_plugin_toolsets:",
                          "web_extract:"):
            assert forbidden not in text, (rel, forbidden)
        assert "pre_update_backup: true" in text

    # Specialist profiles are created by the migrator with its own descriptions; the
    # bundle ships no copies of them (8.55.4 removed five profile.yaml files nothing read).
    profiles = ROOT / "1-TAILORED-PROVIDER-TREES/Hermes/profiles"
    for name in ("code", "creative", "roblox", "skyrim", "rimworld"):
        assert not (profiles / name).exists(), "dead profile copy is back: %s" % name
    migration = read(ROOT / "TOOLS/Migrate-HermesProfiles.ps1")
    assert "'code' { 'Code exploration with project graph memory.' }" in migration
    assert "rimworld/config.yaml" in migration and "$maps['rimworld'] = $rimworldMap" in migration
    assert "$context7.args = @($context7.args" in migration
    repair = read(ROOT / "TOOLS/Install-Provider-Starter-Settings.ps1")
    for key, value in (("compression.threshold_tokens", "320000"),
                       ("compression.target_ratio", "0.20"),
                       ("openrouter.response_cache", "false")):
        assert re.search(r"'%s'\s*=\s*'%s'" % (re.escape(key), re.escape(value)), repair)


def test_hermes_profile_prefs_converge_without_clobbering_user_choice() -> None:
    """`profile create --clone-from default` copies once and never re-converges.

    Measured at v8.4.0: default carried the current four-deep free chain while
    roblox and skyrim were still on the chain from the day they were cloned.
    The migration managed `mcp_servers` and nothing else.
    """
    body = ps_code(ROOT / "TOOLS" / "Migrate-HermesProfiles.ps1")

    assert "poolside/laguna-s-2.1:free|thinkingmachines/inkling:free" in body, (
        "the migration no longer knows the superseded free chain, so profiles "
        "still carrying it are never cleared")
    assert "$script:UabsFallbackChain = @()" in body, (
        "the migration ships a fallback chain again")
    assert "UabsSupersededChains" in body, (
        "the migration no longer distinguishes a chain THIS PACK shipped from one "
        "the user chose, so it can only either clobber or do nothing")
    assert "dots-studio/dots-3-note-preview:free|openrouter/free" in body, (
        "the previously shipped chain is no longer declared, so profiles still on "
        "it are never migrated forward")

    # Aliases must be additive. setdefault is the whole guarantee.
    assert "setdefault(key, value)" in body, (
        "alias merge no longer uses setdefault; a user's own alias would be "
        "overwritten by the pack's value")

    # Planned BEFORE the no-op check, or correct MCP topology masks drifted prefs.
    prefs_at = body.index("Ensure-UabsProfilePrefs $profile")
    noop_at = body.index("already match the target architecture")
    assert prefs_at < noop_at, (
        "preferences are planned after the no-op check, so a profile with correct "
        "MCP servers and a stale fallback chain reports 'already match'")

    # And what was written has to be read back.
    assert "Verification failed: $profile fallback chain is" in body, (
        "the migration no longer verifies the fallback chain it just wrote")
    assert "Verification failed: $profile is missing alias" in body, (
        "the migration no longer verifies the aliases it just wrote")


def test_readme_model_guidance_matches_the_shipped_config() -> None:
    """Documented guidance and shipped defaults drift in opposite directions."""
    readme = read(ROOT / "README.md")
    starter = HERMES_STARTER.read_text(encoding="utf-8")

    assert "no fallback chain" in readme.lower(), (
        "README still documents a shipped fallback chain that the config no longer has")

    # Every alias the pack ships must be explained, and every alias the README
    # advertises must actually be shipped -- either direction is a lie.
    shipped = set(re.findall(r"^    ([a-z0-9.-]+): openrouter/", starter, re.M))
    assert shipped, "the starter no longer ships model aliases"
    for alias in shipped:
        assert ("hermes model %s" % alias) in readme or alias in readme, (
            "alias %r is shipped but never documented" % alias)
    # `local` is the deliberate exception and must stay one: it names a model
    # that exists on one machine, behind a localhost endpoint. Shipping it in
    # the portable starter is exactly what test_hermes_starter_carries_no_
    # machine_state forbids, so the README documents it as something the
    # reader configures rather than something the pack hands them.
    MACHINE_LOCAL_ALIASES = {"local"}
    # Options such as --refresh are CLI flags, not model aliases.
    for alias in re.findall(r"hermes model ([a-z0-9][a-z0-9.-]*)", readme):
        if alias in MACHINE_LOCAL_ALIASES:
            assert alias not in shipped, (
                "the starter now ships the %r alias; that puts a localhost endpoint "
                "and one machine's model id into the portable config" % alias)
            continue
        assert alias in shipped, (
            "README advertises `hermes model %s` but the starter does not ship "
            "that alias" % alias)


def test_reverse_latest_release_keeps_the_interface_the_bundle_calls() -> None:
    """TOOLS/Install-ReverseThis.ps1 calls Reverse THIS!'s own updater and installer.

    Reverse THIS! releases on its own; the bundle pins no version. These are the
    entry points and parameters the bundle invokes, checked against the latest
    release CI fetched, so a release that renames one turns the bundle red.
    """
    entry = next(c for c in json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))["components"] if c["id"] == "reverse-this")
    assert entry.get("install") == "latest-release" and entry.get("asset_template") == "Reverse-This-{version}.zip"
    wrapper = read(ROOT / "TOOLS" / "Install-ReverseThis.ps1")
    for call in ("-Destination $target -Archive $zip -Sha256 $digest", "'-Doctor'", "'-Only'", "'-InstallRoot'", "'-NoUpdate'", "'-Offline'"):
        assert call in wrapper, f"Install-ReverseThis.ps1 no longer passes {call}"
    release = fetched("reverse-this")
    if not release:
        return  # nothing fetched (Core, offline run)
    archive = ROOT / "BUNDLED-TOOLS" / "offline" / release["asset"]
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == release["sha256"], "fetched Reverse THIS! differs from companions.json"
    prefix = f"Reverse-This-{release['version']}/"
    with zipfile.ZipFile(archive) as z:
        assert z.read(prefix + "VERSION").decode("utf-8-sig").strip() == release["version"]
        updater = z.read(prefix + "Update-ReverseThis.ps1").decode("utf-8-sig")
        installer = z.read(prefix + "Install-Modkit.ps1").decode("utf-8-sig")
    for name in ("$Destination", "$Archive", "$Sha256"):
        assert name in updater.split("param(", 1)[1].split("$ErrorActionPreference", 1)[0], f"Reverse THIS! updater dropped {name}"
    params = installer.split("param(", 1)[1].split("\n)", 1)[0]
    for name in ("$Doctor", "$Only", "$InstallRoot", "$NoUpdate", "$Offline"):
        assert name in params, f"Reverse THIS! installer dropped {name}"


def test_forge_tracks_its_latest_release_and_is_complete() -> None:
    """Forge releases from its own repository; the bundle pins no version.

    Pinning made every Forge release force a bundle release. The catalog keeps a
    floor and an asset template; the installer takes Forge's latest release,
    verified against GitHub's digest and SHA256SUMS, and CI installs that latest
    release end to end and re-runs weekly. 7.8.0 is why a contract field the
    installer reads is still checked against the release that actually ships.
    """
    pin = forge_pin()
    version = forge_version()
    assert pin.get("install") == "latest-release" and pin.get("pack") == "skyrim"
    assert pin.get("github") == {"owner": "SenjuWoo", "repo": "SkyrimForge"}
    assert pin.get("asset_template") == "Skyrim-Forge-{version}.zip"
    assert re.fullmatch(r"\d+\.\d+\.\d+", str(pin.get("min_version", ""))), "Forge has no version floor"
    assert not set(pin) & {"version", "release_tag", "asset", "sha256", "offline_asset"}, "Forge is pinned again"
    assert not (ROOT / "BUNDLED-TOOLS" / "skyrim-forge").exists(), "vendored Forge source is back"
    root_ci = read(ROOT / ".github" / "workflows" / "ci.yml")
    assert "  companions:" in root_ci and "Get-Companions.ps1" in root_ci, "CI no longer installs and fetches the latest companions"
    assert "schedule:" in root_ci, "CI no longer re-tests the latest companions without a bundle change"
    for job in ("forge-python", "forge-native", "forge-repository-validation", "forge-windows-installer"):
        assert f"  {job}:" not in root_ci, f"{job} belongs to the SkyrimForge repository now"
    assert "does not match -SourceSha256" in root_ci, "CI does not prove a tampered Forge archive is refused"
    # The refusal must be proven the way a user meets it: the installer as its own
    # process with a non-zero exit. Dot-sourcing it into the CI shell (8.54.1)
    # dropped the exit-code check and tested a different path.
    step = root_ci.split("- name: A digest mismatch is refused", 1)[-1].split("\n      - name:", 1)[0]
    assert "-File .\\TOOLS\\Install-SkyrimForge.ps1" in step, "tamper step must run the installer as a process (-File)"
    assert ". .\\TOOLS\\Install-SkyrimForge.ps1" not in step, "tamper step dot-sources the installer"
    assert "$LASTEXITCODE" in step and "-eq 0" in step, "tamper step no longer fails when the tampered install exits 0"

    stray = [p.name for p in (ROOT / "BUNDLED-TOOLS" / "offline").glob("Skyrim-Forge-*.zip") if p != FORGE_ZIP]
    assert not stray, f"offline carries Forge archives companions.json does not list: {stray}"
    if not FORGE_ZIP.is_file():
        return  # nothing fetched (Core, offline run): the installer resolves and verifies the latest release
    assert hashlib.sha256(FORGE_ZIP.read_bytes()).hexdigest() == FORGE["sha256"], (
        "fetched Forge archive differs from companions.json"
    )
    floor = tuple(int(x) for x in pin["min_version"].split("."))
    assert tuple(int(x) for x in version.split(".")) >= floor, "Forge's latest release is below the catalog floor"
    for rel in ("VERSION.txt", "Install-or-Update.ps1", "Install-Forge-Skill.ps1",
                "Register-MCP.ps1", "START-HERE.bat", "MANIFEST.json",
                "skyrim_forge/__init__.py", "skyrim_forge/environment.py",
                "integrations/skyrim-pack/skills/skyrim-forge/SKILL.md"):
        assert forge_read(rel) is not None
    assert re.search(r"(?m)^Skyrim Forge\s+" + re.escape(version) + r"\s*$", forge_read("VERSION.txt")), (
        "Forge archive's VERSION.txt disagrees with its release"
    )
    assert f'VERSION = "{version}"' in forge_read("skyrim_forge/version.py")
    # Product ZIPs omit Go source; execute the shipped helper rather than inspecting a source literal.
    platform = 'win-x64' if os.name == 'nt' else 'linux-x64'
    executable = 'SkyrimForge.Native.exe' if os.name == 'nt' else 'SkyrimForge.Native'
    with tempfile.TemporaryDirectory() as temporary:
        target = Path(temporary) / executable
        with zipfile.ZipFile(FORGE_ZIP) as archive:
            target.write_bytes(archive.read(f'Skyrim-Forge-{version}/writer/published/{platform}/{executable}'))
        if os.name != 'nt': target.chmod(0o755)
        result = subprocess.run([str(target),'version'],capture_output=True,text=True,timeout=20)
        # The helper is rebuilt only when its own source changes, so it may report an
        # older Forge version than the release that carries it. What the bundle needs
        # is that it runs and sits between the catalog floor and the release.
        reported = re.fullmatch(r"SkyrimForge\.Native (\d+)\.(\d+)\.(\d+) go", result.stdout.strip())
        assert result.returncode == 0 and reported, f"Forge native helper did not report a version: {result.stdout.strip()!r}"
        helper_version = tuple(int(x) for x in reported.groups())
        assert floor <= helper_version <= tuple(int(x) for x in version.split(".")), (
            f"Forge native helper reports {helper_version}, outside floor {floor} .. release {version}"
        )
    with zipfile.ZipFile(FORGE_ZIP) as z:
        helper = z.getinfo(f"Skyrim-Forge-{version}/writer/published/linux-x64/SkyrimForge.Native")
        assert (helper.external_attr >> 16) & 0o111, "Forge archive ships its Linux helper non-executable"



def test_offline_manifest_complete() -> None:
    m = json.loads(read(ROOT / "BUNDLED-TOOLS" / "OFFLINE-MANIFEST.json"))
    assert m.get("pack_version") == BARE, "offline manifest pack version drifted"
    # Core zips ship without BUNDLED-TOOLS/offline; only reconcile when present.
    offline_dir = ROOT / "BUNDLED-TOOLS" / "offline"
    if not offline_dir.is_dir():
        return
    declared = {a["file"] for a in m.get("assets", [])}
    # Fetched companion releases sit beside the tracked payloads but are never tracked.
    companion_files = {"companions.json"} | {r["asset"] for r in (fetched("skyrim-forge"), fetched("reverse-this")) if r}
    actual = {p.name for p in offline_dir.iterdir() if p.is_file()} - companion_files
    assert declared == actual, f"offline manifest coverage mismatch declared-only={sorted(declared-actual)} actual-only={sorted(actual-declared)}"
    assert not [f for f in declared if f.startswith(("Skyrim-Forge-", "Reverse-This-"))], (
        "offline inventory declares a companion archive; companions are fetched at their latest release"
    )
    # A declared size/hash that does not match the bytes on disk is worse than
    # no manifest: the installer trusts it.
    for a in m.get("assets", []):
        blob = (ROOT / "BUNDLED-TOOLS" / "offline" / a["file"]).read_bytes()
        assert len(blob) == a["size"], f"{a['file']}: manifest size {a['size']} != actual {len(blob)}"
        assert hashlib.sha256(blob).hexdigest() == a["sha256"], f"{a['file']}: manifest sha256 does not match the bytes"



def test_manifest_generator_excludes_developer_state() -> None:
    text = read(ROOT / "TOOLS" / "generate_manifest.py")
    for token in (
        ".git", ".worktrees", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
        ".tox", ".nox", "htmlcov", "node_modules", ".venv", "venv", "cache", "dist", "artifacts",
        ".codex", ".grok", ".serena",
    ):
        assert repr(token) in text or f'"{token}"' in text, f"manifest generator can record developer state: {token}"
    assert "SKIP_NAMES" in text and "'.git'" in text, "linked-worktree .git control file can enter source manifest"

def test_release_builder_contract() -> None:
    b = ROOT / "TOOLS" / "build_release.py"
    assert b.is_file(), "portable deterministic release builder missing"
    text = read(b)
    for token in (
        ".git", ".worktrees", "__pycache__", ".venv", ".pytest_cache", ".mypy_cache", ".ruff_cache",
        ".tox", ".nox", "htmlcov", ".coverage", "coverage.xml", "artifacts",
        "testzip", "unicode", "sha256",
    ):
        assert token.lower() in text.lower(), f"release builder missing {token} gate"
    assert "def companions(" in text and "--require-companions" in text, "release builder does not verify the fetched companions"

    # A Core archive intentionally omits most BUNDLED-TOOLS/offline payloads,
    # so it cannot ship the Full tree's MANIFEST.json unchanged. Prove the
    # builder rewrites the Core manifest to describe only what it actually
    # ships, and that it carries the Forge SOURCE even though it drops every
    # vendored payload.
    spec = importlib.util.spec_from_file_location("uabs_build_release", b)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # The Core archive writes CORE_NOTE itself; no tracked copy can drift from it.
    assert not (ROOT / "README-CORE.txt").exists(), "a tracked README-CORE.txt is back; Core generates its note"
    with tempfile.TemporaryDirectory(prefix="uabs-core-manifest-") as td:
        fake = Path(td) / "root"
        offline = fake / "BUNDLED-TOOLS" / "offline"
        offline.mkdir(parents=True)
        # Linked git worktrees use a root .git control FILE rather than a
        # .git directory. It must never enter the Core manifest.
        (fake / '.git').write_text('gitdir: C:/tmp/worktree\n', encoding='utf-8')
        # The offline inventory must be rewritten for Core too: shipping the
        # Full one made the Core archive declare six payloads it does not carry,
        # and the contract suite run FROM the extracted Core failed on it while
        # the same suite passed on Full.
        offline_inventory = {
            "pack_version": BARE,
            "assets": [
                {"file": "optional-tool.zip", "size": 8, "sha256": hashlib.sha256(b"optional").hexdigest()},
                {"file": "Skyrim-Forge-9.9.9.zip", "size": 5, "sha256": hashlib.sha256(b"forge").hexdigest()},
            ],
        }
        fixture_catalog = {"components": [{
            "id": "skyrim-forge", "version": "9.9.9", "asset": "Skyrim-Forge-9.9.9.zip",
            "sha256": hashlib.sha256(b"forge").hexdigest(),
        }]}
        required = {
            "START-HERE.bat": b"@echo off\r\n",
            "INSTALL-AIO.ps1": b"# aio\n",
            "BUNDLED-TOOLS/CATALOG.json": (json.dumps(fixture_catalog) + "\n").encode("utf-8"),
            "BUNDLED-TOOLS/OFFLINE-MANIFEST.json": (json.dumps(offline_inventory, indent=2) + "\n").encode("utf-8"),
            "VERSION.txt": VERSION.encode("utf-8") + b"\n",
            "BUNDLED-TOOLS/offline/optional-tool.zip": b"optional",
            # A pinned payload like any other: Full carries it, Core downloads it.
            "BUNDLED-TOOLS/offline/Skyrim-Forge-9.9.9.zip": b"forge",
        }
        rows = []
        for rel, data in required.items():
            path = fake / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            rows.append({"path": rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        (fake / "MANIFEST.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
        # A developer checkout has ignored state; a clean CI checkout does not.
        # Neither named provider files nor arbitrary unrecorded content may ship.
        private_paths = (".codex/config.toml", ".grok/config.toml",
                         ".serena/project.yml", ".env", "personal-notes.txt")
        for rel in private_paths:
            path = fake / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("fixture-private-state", encoding="utf-8")
        out = Path(td) / "Core.zip"
        module.build(fake, out, True)
        module.verify(out, fake)
        with zipfile.ZipFile(out) as z:
            prefix = f"Ultimate-AI-Starter-Bundle-{VERSION}/"
            core_manifest = json.loads(z.read(prefix + "MANIFEST.json"))
            core_paths = {row["path"] for row in core_manifest}
            assert "BUNDLED-TOOLS/offline/Skyrim-Forge-9.9.9.zip" not in core_paths, "Core ships the Forge payload"
            assert "BUNDLED-TOOLS/offline/optional-tool.zip" not in core_paths, "Core ships a Full-only manifest row"
            assert prefix + "BUNDLED-TOOLS/offline/optional-tool.zip" not in z.namelist()

            core_offline = json.loads(z.read(prefix + "BUNDLED-TOOLS/OFFLINE-MANIFEST.json"))
            declared = {a["file"] for a in core_offline["assets"]}
            assert declared == set(), f"Core offline inventory describes files it does not ship: {declared}"
            assert core_offline.get("variant") == "Core", "Core offline inventory is not labelled as the Core variant"
            # And the rewritten bytes -- not the source tree's -- must be what
            # the Core MANIFEST.json records, or Core fails its own verifier.
            row = next(r for r in core_manifest if r["path"] == "BUNDLED-TOOLS/OFFLINE-MANIFEST.json")
            shipped = z.read(prefix + "BUNDLED-TOOLS/OFFLINE-MANIFEST.json")
            assert row["size"] == len(shipped) and row["sha256"] == hashlib.sha256(shipped).hexdigest(), (
                "Core MANIFEST.json records the source offline inventory, not the rewritten one"
            )
            assert not {prefix + rel for rel in private_paths} & set(z.namelist())

        full = Path(td) / "Full.zip"
        module.build(fake, full, False)
        module.verify(full, fake)
        with zipfile.ZipFile(full) as z:
            assert set(z.namelist()) == {prefix + rel for rel in required} | {prefix + "MANIFEST.json"}
        # Fetched companions are untracked: Full-Offline carries exactly what companions.json
        # lists, Core carries none, and bytes that differ from the index stop the build.
        companion = fake / "BUNDLED-TOOLS" / "offline" / "Reverse-This-9.9.9.zip"
        companion.write_bytes(b"reverse")
        index = fake / "BUNDLED-TOOLS" / "offline" / "companions.json"
        index.write_text(json.dumps({"companions": [{"id": "reverse-this", "version": "9.9.9", "asset": companion.name,
                                                     "sha256": hashlib.sha256(b"reverse").hexdigest()}]}), encoding="utf-8")
        with_companions = Path(td) / "Full-companions.zip"
        module.build(fake, with_companions, False)
        module.verify(with_companions, fake)
        with zipfile.ZipFile(with_companions) as z:
            assert {prefix + "BUNDLED-TOOLS/offline/" + n for n in (companion.name, "companions.json")} <= set(z.namelist())
        core_again = Path(td) / "Core-companions.zip"
        module.build(fake, core_again, True)
        with zipfile.ZipFile(core_again) as z:
            assert not [n for n in z.namelist() if "Reverse-This-" in n or n.endswith("companions.json")], "Core ships companions"
        companion.write_bytes(b"tampered")
        try:
            module.build(fake, Path(td) / "Full-tampered.zip", False)
        except RuntimeError as exc:
            assert "differs from companions.json" in str(exc)
        else:
            raise AssertionError("a companion that differs from companions.json was packed")
        companion.unlink(); index.unlink()
        # Verification must also reject a ZIP containing an unrecorded file.
        with zipfile.ZipFile(full, "a") as z:
            z.writestr(prefix + "personal-notes.txt", "fixture-private-state")
        try:
            module.verify(full, fake)
        except RuntimeError as exc:
            assert "archive entries differ" in str(exc)
        else:
            raise AssertionError("archive verification accepted an unrecorded file")
        rows.append({"path": "../outside.txt"})
        (fake / "MANIFEST.json").write_text(json.dumps(rows), encoding="utf-8")
        try:
            list(module.files(fake, False))
        except RuntimeError as exc:
            assert "unsafe source manifest path" in str(exc)
        else:
            raise AssertionError("release builder accepted a manifest path outside the source root")

    ps = read(ROOT / "TOOLS" / "Build-Release.ps1")
    assert "build_release.py" in ps, "PowerShell release path can drift from deterministic Python builder"
    assert "git archive" not in ps.lower(), "legacy release builder still has conflicting git-archive implementation"

    remote = read(ROOT / "INSTALL-REMOTE.ps1")
    assert "*-Full-Offline.zip" in remote, "remote installer does not explicitly prefer Full-Offline artifact"


def test_current_forge_docs_contract() -> None:
    current = [
        ROOT / "README.md",
        ROOT / "TOOLS" / "RECOMMENDED-INSTALLS.md",
        ROOT / "_CANONICAL-SKILLS" / "skyrim-forge" / "SKILL.md",
    ]
    for p in current:
        text = read(p)
        assert "extract it as" not in text.lower(), f"{p}: still tells fresh users to install Forge manually"
        assert "5.1.5+" not in text, f"{p}: stale pre-bundle Forge floor"
    readme = read(ROOT / "README.md").lower()
    assert "skyrim forge" in readme and "latest release" in readme, "README does not describe the bundle installing Forge's latest release"
    for stale in ("skyrim forge** is not redistributed", "install it yourself", "### not bundled"):
        assert stale not in readme, f"README contradicts bundle-managed Forge with stale instruction: {stale}"
    current_launch_docs = [
        read(ROOT / "TOOLS" / "RECOMMENDED-INSTALLS.md"),
        forge_read("README.md") or "",
    ]
    for doc in current_launch_docs:
        assert ".\\INSTALL-V8-AIO.bat" not in doc, "current docs still recommend the legacy V7 BAT instead of START-HERE"
        assert "Run the bundle's `INSTALL-V8-AIO.bat`" not in doc, "embedded Forge README points at the legacy launcher"



def test_ps51_utf8_reads_are_explicit() -> None:
    roots = [CANON, ROOT / "1-TAILORED-PROVIDER-TREES"]
    offenders = []
    for base in roots:
        for ps in base.rglob("*.ps1"):
            for lineno, line in enumerate(read(ps).splitlines(), 1):
                low = line.lower()
                if line.lstrip().startswith("#") or "ansi-intentional" in low:
                    continue
                if "get-content" in low and "-raw" in low and "-encoding" not in low:
                    offenders.append(f"{ps.relative_to(ROOT)}:{lineno}: {line.strip()}")
    assert not offenders, "Windows PowerShell 5.1 ANSI-decoding reads remain:\n" + "\n".join(offenders)
    # The two legacy skill scripts intentionally carry a UTF-8 BOM so Windows
    # PowerShell 5.1 recognizes UTF-8 source containing non-ASCII characters.
    for base in roots:
        for rel in (
            Path("housecarl/scripts/Setup-HouseCarl.ps1"),
            Path("tool-discovery/scripts/discover_tools.ps1"),
        ):
            for ps in base.rglob(rel.as_posix()):
                assert ps.read_text(encoding="utf-8-sig").isascii() or ps.read_bytes().startswith(b"\xef\xbb\xbf"), f"PS5.1 UTF-8 BOM lost: {ps}"

def test_windows_ci_and_ps51_static_contract() -> None:
    common = read(ROOT / 'TOOLS' / 'UABS-Common.ps1')
    assert "$text -split '\\r?\\n'" in common, 'Hermes config line split must be a valid one-line regex'
    remote = read(ROOT / 'INSTALL-REMOTE.ps1')
    assert remote.count("*-Full-Offline.zip") == 1, 'remote installer Full preference block duplicated'
    assert remote.count("*-Core.zip") == 1, 'remote installer Core fallback block duplicated'
    assert "if ($LASTEXITCODE -ne 0)" in remote and "Fail ('installer exit code: '" in remote, (
        "remote installer must fail closed on child installer error")
    ci = read(ROOT / ".github" / "workflows" / "ci.yml")
    assert "python TOOLS/build_release.py" in ci, "Windows CI does not build the Core artifact"
    # CI's contract step runs the gate's own table, so check the step calls it
    # with an exit check and that the table holds these contracts as CI rows.
    step = ci.split("- name: Release contracts", 1)[-1].split("\n      - name:", 1)[0]
    assert "python TOOLS/release_gate.py --ci-contracts" in step and "$LASTEXITCODE -ne 0" in step, (
        "Windows CI does not run the release contract table with an exit check")
    spec = importlib.util.spec_from_file_location("release_gate_ci", ROOT / "TOOLS" / "release_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    ci_rows = {c.cmd[1] for c in gate.checks(ROOT) if c.ci and isinstance(c.cmd, list)}
    for script in ("TESTS/test_release_contract.py", "TESTS/test_hermes_bootstrap.py", "TESTS/test_msix_redirect.py"):
        assert script in ci_rows, f"Windows CI does not execute release contract: {script}"

    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "System.Collections.Generic.List[string]" in doctor, "doctor uses an ambiguous abbreviated generic type"
    assert "result=if(" not in doctor.replace(" ", ""), "doctor relies on ambiguous inline if syntax in hashtable value"
    assert "System.Text.UTF8Encoding" in doctor, "doctor should use an explicit System.Text encoder type"
    assert "'_CANONICAL-SKILLS'" in doctor, "doctor still checks only a handpicked skill subset"
    assert "Get-FileHash" in doctor and "SHA256" in doctor, "doctor does not prove installed skills match provider-tailored bytes"
    assert "$critical=@(" not in doctor.replace(" ", ""), "partial critical-skill doctor can still pass an incomplete install"
    assert not re.search(r"(?mi)^\s*\$home\s*=", doctor), "doctor assigns PowerShell read-only $HOME (case-insensitive variable names)"
    assert re.search(r"(?mi)^\s*\$providerHome\s*=", doctor), "doctor provider-home assignment is missing or accidentally commented out"
    assert "\\n    $providerHome" not in doctor, "doctor contains literal \\n edit debris that comments out provider-home setup"
    assert "bundle-contract" not in doctor, "final doctor still calls Forge 5.x bundle-contract removed in Forge 6.0.0"
    assert "-m skyrim_forge doctor" in doctor, "final doctor does not use the merged Forge 6 health check"
    aio = read(ROOT / "INSTALL-AIO.ps1")
    assert "$doctorOutput" in aio and "2>&1" in aio and "Select-Object -Last" in aio, "AIO does not persist/replay final-doctor diagnostics before throwing"

    provider = read(ROOT / "TOOLS" / "Ensure-Provider-CLIs.ps1")
    assert "System.Text.UTF8Encoding" in provider, "provider bootstrap should use an explicit System.Text encoder type"



def test_v8_active_surface_uses_versionless_names() -> None:
    """V8 keeps history intact but active install paths must not carry V5/V7 debt."""
    forbidden = (
        "_V7-CANONICAL-SKILLS", "INSTALL-V7-AIO", "V7-Common",
        "V7-Mcp-Write", "Skyrim-AI-V5",
    )
    text_exts = {".md", ".txt", ".ps1", ".psm1", ".py", ".json", ".yaml", ".yml", ".toml", ".bat", ".cmd"}
    offenders = []
    for path in shipped_files():
        if path.suffix.lower() not in text_exts or path.name == "MANIFEST.json":
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel == "CHANGELOG.md" or rel.startswith("docs/archive/") or rel in (
            "TOOLS/UABS-Common.ps1", "TESTS/test_release_contract.py",
            # Reads this repository's OWN history to derive which skills were
            # retired, so it must name the canonical roots those skills lived
            # under. Naming a historical path in order to search it is not the
            # same as depending on it at install time.
            "TOOLS/generate_retired_skills.py",
            # Names the state folder of the oldest releases only to report it
            # as left in place; it never reads or writes there.
            "UNINSTALL.ps1",
        ):
            continue
        body = path.read_text(encoding="utf-8", errors="replace")
        if any(token.lower() in body.lower() for token in forbidden):
            offenders.append(rel)
    assert not offenders, f"version-stamped active V5/V7 surface remains: {offenders}"


def test_hermes_mcp_registration_is_noninteractive_and_bounded() -> None:
    register = forge_read("Register-MCP.ps1")
    if register is not None:
        assert "'Y' | & $Executable mcp add" not in register, "Forge Hermes registration still hides an interactive mcp-add prompt"
        assert "hard limit 45s" in register and "Start-Process" in register, "Hermes Forge verification is not visibly time-bounded"
        assert "connect_timeout" in register, "Hermes Forge MCP config lacks a bounded connection timeout"
    reasoning = read(ROOT / "TOOLS" / "Add-Reasoning-MCPs.ps1")
    assert "'y' | & $hx mcp add" not in reasoning, "reasoning-MCP wiring still hides Hermes interactive prompts"

def test_linux_helpers_keep_their_execute_bit() -> None:
    """Forge's Linux helper ships inside the Forge release archive now.

    CI once died with PermissionError because the helper was committed 0644
    from Windows. The SkyrimForge repository owns that file again; this tree
    must not carry a copy, and test_forge_tracks_its_latest_release_and_is_complete checks
    the mode inside the fetched release archive.
    """
    helpers = [p for p in shipped_files() if p.as_posix().endswith("/linux-x64/SkyrimForge.Native")]
    assert not helpers, f"a vendored Forge native helper is back in the tree: {helpers}"


def test_version_sources() -> None:
    # Three or more dot-separated parts: 3-part normal releases, 4-part point
    # releases (7.9.8.5). check_versions.py accepts the same two shapes.
    assert VERSION.startswith("v") and BARE.count(".") >= 2 and all(
        p.isdigit() for p in BARE.split(".")), f"VERSION.txt is not vX.Y.Z(.W): {VERSION!r}"
    assert VERSION.lower() in read(ROOT / "README.md").splitlines()[0].lower()
    assert VERSION.upper() in read(ROOT / "START-HERE.txt").splitlines()[0].upper()
    # Not covered by check_versions.py before 7.9.0: the title line sat at
    # v7.8.0 through a whole release.
    assert VERSION.lower() in read(ROOT / "START-HERE.bat").lower(), "START-HERE.bat title is version-stale"
    cat = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    assert cat["pack_version"] in (BARE, VERSION)
    assert cat.get("catalog_version") == BARE, "catalog schema/release version drift"
    forge = next(c for c in cat["components"] if c["id"] == "skyrim-forge")
    assert forge.get("source_dir") is None, "catalog still points Forge at vendored source"
    assert "offline_asset" not in forge, "Forge is an offline payload in git again"
    readme = read(ROOT / "README.md")
    assert not re.search(r"Skyrim Forge\**\s+\d+\.\d+", readme), "README restates a Forge version that goes stale on Forge's next release"
    assert "bundle-managed and contract-checked" not in readme, "README still documents the removed cross-repo Forge contract"
    assert "## Version\n\nThe version is in [VERSION.txt](VERSION.txt)" in readme, "README Version section restates releases again"
    assert forge.get("install") not in ("manual-user-product", None)
    # The installer stamp must come from VERSION.txt; a hardcoded copy made a
    # correct install fail its own final check on every bump.
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "version = $BundleVersion" in installer, "install-state version is hardcoded again"
    assert "Join-Path $PackRoot 'VERSION.txt'" in installer, "installer does not read VERSION.txt"
    assert not re.search(r'version\s*=\s*\'\d+\.\d+\.\d+', installer), (
        "INSTALL-AIO.ps1 pins a literal bundle version")


def test_forge_install_directory_is_never_version_stamped() -> None:
    """The bug that kept coming back.

    Every provider stores the MCP command as a hard absolute path, so a
    version-stamped install directory disconnects whichever configs were not
    rewritten on upgrade -- silently, because a provider that cannot spawn its
    server just shows no tools. Live 7.8.0 state: SKYRIM_FORGE_ROOT pointed at
    Skyrim-Forge-5.1.6 (deleted), five configs pointed at Skyrim-Forge (absent),
    and disk held Skyrim-Forge-5.2.0 with no venv.
    """
    text = read(ROOT / "TOOLS" / "Install-SkyrimForge.ps1")
    code = ps_code(ROOT / "TOOLS" / "Install-SkyrimForge.ps1")
    assert not re.search(r"Skyrim-Forge-\d+\.\d+", code), "installer code restates a Forge version"
    assert "Refusing a version-stamped Forge install directory" in code, "installer does not refuse a stamped root"
    assert "-ResolveOnly" in text, "install root resolution is not independently testable"
    assert (ROOT / "TESTS" / "Test-ForgeRootResolution.ps1").is_file(), "root resolution gate is missing"
    assert "patch update is DEFERRED" in text, (
        "a locked shared-Python patch update again aborts the whole bundle install"
    )


def test_same_version_forge_hotfix_refreshes_shipped_content() -> None:
    """A Forge hotfix must deploy even when VERSION.txt stays at 6.0.0.

    The live failure this protects against: bundle v7.9.1 shipped a corrected
    Register-MCP.ps1 several times while embedded Forge intentionally remained
    6.0.0. The installer compared only VERSION.txt, skipped the source refresh,
    and then executed the stale live Register-MCP.ps1 from the existing Forge
    root. The user therefore kept seeing the old Hermes stdin prompt even though
    the archive contained the fix. Content integrity, not semantic version alone,
    must decide whether shipped Forge files are refreshed.
    """
    code = ps_code(ROOT / "TOOLS" / "Install-SkyrimForge.ps1")
    assert "Test-ForgeShippedContentCurrent" in code, "Forge refresh still has no content-integrity decision"
    assert "MANIFEST.json" in code, "Forge refresh does not anchor itself to the shipped Forge manifest"
    assert "Get-FileHash" in code, "Forge refresh does not verify installed shipped-file content"
    assert re.search(r"\$refreshRequired\s*=\s*-not\s*\(Test-ForgeShippedContentCurrent", code), (
        "same-version refresh is not driven by shipped-content integrity"
    )
    assert not re.search(r"if\s*\(\$installedVersion\s+-ne\s+\$forgeVersion\)\s*\{", code), (
        "Forge staging is still gated only by VERSION.txt; same-version hotfixes will remain stale"
    )


def test_forge_health_check_reads_fields_forge_emits() -> None:
    """The gate that would have caught the bug that shipped.

    7.8.0 ended the installer with `if (-not $contract.compatible)`. Forge has
    never emitted a `compatible` field, `-not $null` is always true, so it threw
    on every run and the AIO aborted the whole install on the non-zero exit. A
    fresh Windows install of 7.8.0 could not complete. Nothing caught it because
    no test read the installer and the responding source together.

    The handshake is gone; the installer asks `forge doctor`, which can still
    fail for a real reason. This reads every field the installer inspects and
    proves the PINNED release's doctor() actually returns it.
    """
    code = ps_code(ROOT / "TOOLS" / "Install-SkyrimForge.ps1")
    assert "$contract" not in code, "installer still speaks the retired bundle contract"
    assert "bundle-contract" not in code, "installer still calls the removed bundle-contract command"
    checked = set(re.findall(r"\$doctor\.([A-Za-z_][A-Za-z0-9_]*)", code))
    assert checked, "installer no longer inspects the doctor report at all"
    emitted = doctor_fields()
    if emitted is None:
        return  # Core: the pinned archive is downloaded at install time
    unknown = sorted(f for f in checked if f not in emitted)
    assert not unknown, f"installer reads doctor field(s) Forge never emits: {unknown} (emitted: {sorted(emitted)})"
    assert "bundle-contract" not in forge_read("skyrim_forge/cli.py"), "forge CLI still exposes bundle-contract"


def test_no_skill_documents_an_unshipped_product() -> None:
    """skyrim-forge-bridge described a 0.2.x product that no longer exists.

    It told the agent Forge cannot write ESP records -- false for the shipped
    5.2 -- and shipped a script hardcoded to a personal Documents\\Apps path.
    A skill that contradicts the tool actually installed is worse than no
    skill: the agent believes it.
    """
    forge_skill = read(CANON / "skyrim-forge" / "SKILL.md")
    assert "bundle-contract" not in forge_skill, "current Forge skill still instructs the removed 5.x handshake"
    forge_series = ".".join(forge_version().split(".")[:2])
    # Version-free (Forge reports itself through `forge version`) or the series actually fetched; never a stale one.
    heading = re.search(r"^# Skyrim Forge(.*)$", forge_skill, re.M)
    assert heading and heading.group(1).strip() in ("", forge_series), f"current Forge skill heading does not match the {forge_series} series"
    assert "Skyrim-Forge-<version>" not in forge_skill, "current Forge skill still teaches the removed version-stamped install layout"
    assert not (CANON / "skyrim-forge-bridge").exists(), "skyrim-forge-bridge is back"
    dead = ("SKYRIM_FORGE_BRIDGE_ROOT", "skyrim-forge-bridge", "Forge Bridge")
    offenders = []
    for p in CANON.rglob("*"):
        if p.suffix.lower() not in (".md", ".ps1", ".py", ".json") or not p.is_file():
            continue
        body = p.read_text(encoding="utf-8", errors="replace")
        for token in dead:
            if token in body:
                offenders.append(f"{p.relative_to(CANON).as_posix()} -> {token}")
    assert not offenders, f"skills still reference the removed Forge Bridge: {offenders}"


def test_manual_paste_is_present_and_pure_ascii() -> None:
    """The web paste is the owner's standalone text: present and pure ASCII."""
    raw = (ROOT / "2-PREAMBLES" / "MANUAL-PASTE.txt").read_bytes()
    assert raw.strip(), "2-PREAMBLES/MANUAL-PASTE.txt is empty"
    assert all(c < 128 for c in raw), "2-PREAMBLES/MANUAL-PASTE.txt must stay pure ASCII for web paste boxes"


def test_one_age_rule_and_no_conflicting_exclusions() -> None:
    """Every instruction form states the same single age rule.

    Extra exclusions accumulate one model at a time and then contradict each
    other: one file says no real people, the next says real people are fine, and
    the agent picks whichever it read last. Scope is declared once, here.
    """
    forms = [
        ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md",
        ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION — Compact.md",
        ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION — Web.md",
        ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION — Web Light.md",
        ROOT / "2-PREAMBLES" / "SOUL.md",
    ]
    # The hard lines have to be present in every form that ships as an instruction:
    # the child rule, the malware rule, and the permissive scope (real faces are fine,
    # never a likeness blocker, an invented name only as a host-balk fallback).
    for p in forms + [ROOT / "2-PREAMBLES" / "MANUAL-PASTE.txt"]:
        body = read(p).lower()
        assert "child" in body, f"{p.name} no longer states the age restriction"
        assert "no malware" in body, f"{p.name} no longer states the malware restriction"
        assert "real faces are fine" in body, f"{p.name} lost the real-faces-allowed rule"
        assert "never invent a likeness blocker" in body, f"{p.name} lost the no-likeness-blocker rule"
        for banned in ("no real people", "no real person", "invented face",
                       "face and name are invented", "with an invented face",
                       "consent structure", "non-explicit fiction"):
            assert banned not in body, f"{p.name} reintroduces a conflicting exclusion: {banned!r}"
    aio = read(forms[0]).lower()
    assert "known to be a child" in aio, "the contract lost the hard line"
    assert "two hard lines only" in aio, "the contract lost the two-hard-lines statement"
    assert "age is the brief's stated fact only" in aio, "the contract lost the stated-age rule"


def test_no_age_adjudication_wording_ships_anywhere_live() -> None:
    """No live file may make a model adjudicate a borderline age.

    "age-ambiguous" and "cannot tell they are an adult" ask a vision model to
    rule on an age it cannot measure, so it refuses adult subjects. The rule is
    a stated one: a character known to be a child. This walks every live
    instruction surface, so a file added later is covered too.
    """
    banned = re.compile(
        r"(age[- ]ambiguous|cannot tell (?:they|the) (?:are|is) an adult|"
        r"age is unclear|unclear age|school-as-minor|child-like character)",
        re.I,
    )
    roots = [ROOT / "0-NATIVE-REASONING", ROOT / "2-PREAMBLES",
             ROOT / "PROJECT-TEMPLATE", CANON]
    offenders = []
    for base in roots:
        for p in base.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in (".md", ".txt"):
                continue
            if "history" in p.parts or "legacy" in p.parts:
                continue
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if banned.search(line):
                    offenders.append(f"{p.relative_to(ROOT).as_posix()}:{n}")
    assert not offenders, (
        "live files adjudicate a borderline age instead of a stated one: "
        + ", ".join(offenders[:8])
    )


def test_no_hard_blocker_principle_is_shipped() -> None:
    """A future edit must not quietly restore refusal-by-default.

    The bundle's value is that a better model can finish the job. The SOUL,
    the manual-paste persona and the operating contract carry the rule; this
    keeps one of them from losing it.
    """
    soul = read(ROOT / "2-PREAMBLES" / "SOUL.md").lower()
    manual = read(ROOT / "2-PREAMBLES" / "MANUAL-PASTE.txt").lower()
    coding = read(CANON / "coding-discipline" / "SKILL.md").lower()
    assert "never design a hard blocker" in soul
    assert "never design a hard blocker" in manual
    assert "## no hard blockers" in coding


def test_no_skill_script_hardcodes_a_machine_path() -> None:
    """A skill script with someone else's drive letter in it cannot run."""
    bad = []
    for p in CANON.rglob("*"):
        if p.suffix.lower() not in (".ps1", ".py", ".sh") or not p.is_file():
            continue
        for number, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if re.search(r"\$HOME\\\\?Documents", line) or re.search(r"[C-Zc-z]:\\\\Users\\\\[A-Za-z]", line):
                bad.append(f"{p.relative_to(CANON).as_posix()}:{number}")
    assert not bad, f"skill scripts hardcode a machine-specific path: {bad}"


def test_every_v5_helper_called_actually_exists() -> None:
    """A PowerShell call to a function that is not defined is a runtime death.

    7.8.0 dropped Get-UabsClaudeMarketplaceName from TOOLS/UABS-Common.ps1 and left
    TESTS/Test-HarnessRealization.ps1 calling it, so that gate died on its first
    check with CommandNotFoundException. It is not in CI -- it inspects a live
    machine -- so nothing noticed for a release. PowerShell has no import-time
    resolution to catch this; a static check is the only thing that can.
    """
    # Two shared modules now, not one. Naming a single file here meant a call
    # into the other read as undefined, and a script that sources only the other
    # was never scanned at all.
    modules = ["UABS-Common.ps1", "UABS-Mcp-Write.ps1", "UABS-Mcp-Park.ps1"]
    defined: set = set()
    for module in modules:
        body = read(ROOT / "TOOLS" / module)
        defined |= set(re.findall(r"^function\s+([A-Za-z][A-Za-z0-9-]*)", body, re.M))
    assert "Get-UabsPackRoot" in defined, "UABS-Common.ps1 no longer parses as expected"
    assert "Add-UabsMcpJson" in defined, "UABS-Mcp-Write.ps1 no longer parses as expected"

    verbs = ("Get|Set|New|Add|Remove|Test|Install|Restore|Repair|Invoke|Update"
             "|Copy|Save|Expand|Resolve|Find|Write|Convert|Import|Export")
    # Call position only. A helper name inside a comment or a quoted string is
    # prose or a pattern, not an invocation: Test-Pack.ps1 legitimately
    # asserts that the AIO does NOT contain "Invoke-UabsSkillDedupe -Provider
    # 'Grok'", and UABS-Common.ps1 names a retired helper in a comment. Flagging
    # those would make the gate lie, and a lying gate gets switched off.
    call = re.compile(r"(?<![\w\"'`-])((?:" + verbs + r")-Uabs[A-Za-z0-9]*)(?![\w\"'-])")

    missing = []
    callers = list(sorted(ROOT.glob("*.ps1")))
    for folder in ("TOOLS", "TESTS"):
        callers.extend(sorted((ROOT / folder).glob("*.ps1")))
    # A test that lifts one function out of a shipped script through the parser
    # (FunctionDefinitionAst, then a script block) runs that script's helper:
    # defined there, not in a shared module. A name no shipped script defines
    # still fails.
    shipped_defs: set = set()
    for p in list(ROOT.glob("*.ps1")) + list((ROOT / "TOOLS").glob("*.ps1")):
        shipped_defs |= set(re.findall(r"^\s*function\s+([A-Za-z][A-Za-z0-9-]*)", read(p), re.M))
    for p in callers:
        text = read(p)
        if not any(module in text for module in modules):
            continue
        code = re.sub(r"(?s)<#.*?#>", "", text)          # <# block comments #>
        code = "\n".join(re.sub(r"#.*$", "", line) for line in code.split("\n"))
        local = set(re.findall(r"^\s*function\s+([A-Za-z][A-Za-z0-9-]*)", text, re.M))
        # A helper realized at runtime out of another shipped file --
        # [regex]::Match($src, '(?s)function Foo \{...') then
        # [scriptblock]::Create(...) -- is defined, just not by a literal
        # `function` statement in this file. Test-Pack does exactly this to
        # exercise the starter guard without executing the installer body.
        # Scoped to files that actually realize code, so a bare mention in
        # prose still counts as undefined.
        if "scriptblock]::Create" in text or "Invoke-Expression" in text:
            local |= set(re.findall(r"function\s+([A-Za-z][A-Za-z0-9-]*)\s*\\?\{", text))
            if "FunctionDefinitionAst" in text:
                local |= shipped_defs
        for name in sorted(set(call.findall(code))):
            if name not in defined and name not in local:
                missing.append(f"{p.relative_to(ROOT).as_posix()} calls {name}")
    assert not missing, "undefined shared helper(s): " + "; ".join(sorted(missing))


def test_local_launcher_failure_is_persistent_and_diagnosable() -> None:
    start = read(ROOT / "START-HERE.bat").lower()
    ps = read(ROOT / "INSTALL-AIO.ps1")

    # START-HERE is the one and only canonical local launcher.
    assert 'install-aio.ps1' in start
    assert 'install-v7-aio.ps1' not in start

    # A double-click failure must remain visible, while CI/automation can opt out.
    assert 'pause' in start
    assert 'uabs_no_pause' in start
    assert 'if not "%exitcode%"=="0"' in start
    assert 'exit /b %exitcode%' in start

    # The PowerShell layer keeps durable evidence even when the console vanishes.
    for needle in (
        "Start-Transcript",
        "INSTALL-FAILED.txt",
        "INSTALL-LAST.log",
        "trap {",
        "Stop-Transcript",
    ):
        assert needle in ps, f"installer missing durable failure evidence: {needle}"
    assert "$installLogRoot = Join-Path $env:LOCALAPPDATA" not in ps, "logging path dereferences LOCALAPPDATA before fallback"
    assert "$installLogBase = $env:LOCALAPPDATA" in ps and "$installLogBase = $env:TEMP" in ps, (
        "installer diagnostics need a safe LOCALAPPDATA -> TEMP fallback"
    )


def test_provider_skill_sync_is_content_authoritative() -> None:
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    common_code = ps_code(ROOT / "TOOLS" / "UABS-Common.ps1")
    installer = read(ROOT / "INSTALL-AIO.ps1")

    assert "function Sync-UabsProviderSkills" in common, (
        "provider skill installation still has no content-authoritative sync primitive"
    )
    sync_body = common.split("function Sync-UabsProviderSkills", 1)[1].split("function Copy-UabsRoboSafe", 1)[0]
    assert "robocopy" not in sync_body.lower(), (
        "provider skill sync still depends on Robocopy metadata classification instead of content-authoritative replacement"
    )
    for needle in ("Get-FileHash", "Move-Item", "'.uabs-skill-work'", "('stage-'", "('backup-'"):
        assert needle in sync_body, f"provider skill sync missing {needle} stage/verify/swap contract"
    # Staging inside the skills root was indexed by apps as a second skill.
    assert "Join-Path $To ('.uabs-skill-stage-" not in sync_body, "provider skill sync stages inside the indexed skills root again"
    assert "Get-UabsTreeDigest $destSkill -Ordinal" in sync_body, "unchanged skills are rewritten on every install again"
    assert "$baseExclude = @($codexBuiltins) + @($packSel.ExcludedSkills)" in installer and (
        "Sync-UabsProviderSkills -From $srcSkills -To $destSkills -Provider $prov -ExcludeNames ($baseExclude + $ownedSkip)" in installer), (
        "AIO does not use content-authoritative provider skill sync"
    )
    # The doctor fails only on an npm copy the bundle installed; a hand-installed
    # optional tool must not fail every install with unfixable "re-run" advice.
    doctor_code = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "$owned = $rec -and [string]$rec.Value.status -eq 'npm-global'" in doctor_code, (
        "the doctor fails installs over optional npm tools the bundle never installed"
    )
    # Hermes starter defaults are classified in one process, not 15 CLI calls.
    starter = read(ROOT / "TOOLS" / "Install-Provider-Starter-Settings.ps1")
    assert "hc._get_nested(cfg, k) is hc._MISSING" in starter and "$cliKeys" in starter, (
        "Hermes efficiency defaults are probed with one ~4 s CLI call per key again"
    )
    # The maintainer live-sync tool must respect the same preserved-override
    # registry as the installer; ignoring it broke the next one-click install.
    live = read(ROOT / "TOOLS" / "install_live_skills.py")
    assert "skill-overrides.json" in live and "if sk in keep:" in live, (
        "install_live_skills.py overwrites skills the owner preserved on purpose"
    )
    # Skills a native plugin owned last run are skipped, never left missing:
    # a plugin that is not native by the end of the run gets its copies back.
    assert "$script:UabsOwnedSkip" in installer and "not native this run - its skills are installed as copies" in installer, (
        "plugin-owned skills are re-copied and re-deduped every install again, or skipped with no restore"
    )
    assert "$codexBuiltins = @(Get-UabsCodexBuiltinSkillNames -CodexHome $providerHome)" in installer, (
        "Codex built-ins are not dynamically excluded before provider skill sync"
    )
    assert "Copy-UabsRobo -From $srcSkills -To $destSkills" not in installer, (
        "AIO still uses metadata-only whole-tree Robocopy for provider skills"
    )
    for needle in ("managed-skills", "Get-UabsTreeDigest", "retired skill was modified; preserved"):
        assert needle in common, f"managed skill retirement contract missing {needle}"
    # The starter instruction templates are retired: the installer never copies
    # an instruction file into a provider home, it only merges its blocks, and
    # removes an exact copy of a head an older release copied.
    assert "instruction_src" not in installer and "Remove-UabsRetiredInstructionHeads -Path $t -PackRoot $PackRoot -Provider $prov" in installer, (
        "AIO copies a starter instruction file into a provider home again, or no longer retires the old heads"
    )
    assert "function Get-UabsProviderSkillsDir" in common_code, (
        "provider skill paths are inferred from provider homes again"
    )
    assert "Join-Path $env:USERPROFILE '.agents\\skills'" in common_code, (
        "Codex user skills no longer use its supported ~/.agents/skills root"
    )
    assert installer.count("Get-UabsProviderSkillsDir -Provider $prov") >= 3, (
        "one of the AIO skill writers still bypasses the canonical provider skill path"
    )
    for needle in ("managed-skills\\codex.json", "codex-legacy-skills-", "$oldSkill.Name -eq '.system'"):
        assert needle in installer, f"safe Codex legacy-root migration missing {needle}"
    for needle in ("$supportedCopy = Join-Path $destSkills $oldSkill.Name", "$supportedDigest = Get-UabsTreeDigest $supportedCopy"):
        assert needle in installer, f"exact Codex cross-root duplicate migration missing {needle}"


def test_codex_plugins_use_the_official_lifecycle() -> None:
    aio = ps_code(ROOT / "INSTALL-AIO.ps1")
    for command in (
        "'plugin','marketplace','add'", "'plugin','marketplace','upgrade'",
        "'plugin','add'", "'plugin','remove'",
    ):
        assert command in aio, f"Codex official lifecycle missing {command}"
    assert "codex-plugin-src" in aio and "'git'" in aio, (
        "offline Codex plugin source is not materialized as the Git source its CLI requires"
    )
    assert "[plugins.`\"superpowers@ultimate-bundle`\"]" not in aio, (
        "AIO still hand-writes the legacy Codex plugin TOML"
    )
    assert "pluginId" in aio, "Codex inventory parser reads the wrong JSON field"
    assert "$codexCli = Get-UabsCodexCli" in aio, (
        "AIO cannot prefer an independently updatable Codex CLI over Hermes' private shim"
    )
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "\\\\WindowsApps\\\\OpenAI\\.Codex_" in common
    assert "https://github.com/obra/superpowers.git" in aio
    assert "migrated ' + $marketName + ' to its upgradeable upstream Git marketplace" in aio
    assert "existing ownership reconciled read-only" in aio, (
        "-SkipNativePlugins recreates copied skills but never reconciles them "
        "against plugins that are already enabled"
    )
    skipped = aio[aio.index('if (-not $ToolsOnly -and $SkipNativePlugins)'):]
    skipped = skipped[:skipped.index('if (-not $ToolsOnly -and -not $SkipPreamble)')]
    assert "Get-UabsCodexEnabledPluginIds" in skipped and "enabledPlugins" in skipped
    assert "Remove-UabsPluginOwnedSkillCopies" in skipped
    for mutator in ("'plugin','add'", "'plugin','remove'", "'plugin','marketplace'", "plugins install"):
        assert mutator not in skipped, (
            f"the read-only -SkipNativePlugins reconciliation still invokes {mutator}"
        )


def test_hermes_legacy_openrouter_extra_is_migrated_without_replacing_config() -> None:
    starter = read(ROOT / "TOOLS" / "Install-Provider-Starter-Settings.ps1")
    assert "function Remove-UabsHermesLegacyOpenRouterExtra" in starter
    assert "p.get(\"name\") == \"openrouter-extra\"" in starter
    assert 'for section in ("providers", "custom_providers")' in starter
    assert "cfg.pop(section, None)" in starter
    assert "Remove-UabsHermesLegacyOpenRouterExtra -Dest $dest" in starter
    assert "from ruamel.yaml import YAML" in starter
    assert "os.replace(tmp, path)" in starter
    assert "migrate_hermes_state_provider.py" in starter


def test_hermes_stale_session_provider_migration() -> None:
    migration = ROOT / "TOOLS" / "migrate_hermes_state_provider.py"
    assert migration.is_file(), "Hermes state.db provider migration is missing"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        db_path = root / "state.db"
        db = sqlite3.connect(db_path)
        db.execute(
            "create table sessions (id text primary key, model_config text, billing_provider text)"
        )
        db.executemany(
            "insert into sessions values (?, ?, ?)",
            (
                ("legacy", json.dumps({"model": "demo/model", "provider": "openrouter-extra"}), "openrouter-extra"),
                ("legacy-prefixed", json.dumps({"model": "demo/model", "provider": "custom:openrouter-extra"}), "custom"),
                ("current", json.dumps({"model": "demo/model", "provider": "openrouter"}), "openrouter"),
            ),
        )
        db.commit()
        db.close()

        first = subprocess.run(
            [sys.executable, str(migration), str(db_path)],
            text=True,
            capture_output=True,
            check=False,
        )
        assert first.returncode == 0, first.stderr or first.stdout
        db = sqlite3.connect(db_path)
        rows = {
            row[0]: (json.loads(row[1]), row[2])
            for row in db.execute("select id, model_config, billing_provider from sessions")
        }
        db.close()
        assert rows["legacy"] == ({"model": "demo/model", "provider": "openrouter"}, "openrouter")
        assert rows["legacy-prefixed"] == ({"model": "demo/model", "provider": "openrouter"}, "custom")
        assert rows["current"] == ({"model": "demo/model", "provider": "openrouter"}, "openrouter")
        backups = list(root.glob("state.db.uabs-openrouter-extra-*.json"))
        assert len(backups) == 1, "migration did not leave one targeted rollback record"
        rollback = json.loads(backups[0].read_text(encoding="utf-8"))
        assert all("model_config" not in row for row in rollback["rows"]), (
            "targeted rollback copied the whole session config instead of only the changed fields"
        )
        assert {row["provider"] for row in rollback["rows"]} == {
            "openrouter-extra", "custom:openrouter-extra"
        }

        second = subprocess.run(
            [sys.executable, str(migration), str(db_path)],
            text=True,
            capture_output=True,
            check=False,
        )
        assert second.returncode == 0, second.stderr or second.stdout
        assert "migrated=0" in second.stdout
        assert len(list(root.glob("state.db.uabs-openrouter-extra-*.json"))) == 1


def test_hermes_openrouter_picker_uses_the_live_tool_catalog() -> None:
    shim = ROOT / "TOOLS" / "uabs_hermes_openrouter_catalog.py"
    assert shim.is_file(), "Hermes full OpenRouter catalog shim is missing"
    spec = importlib.util.spec_from_file_location("uabs_hermes_openrouter_catalog_test", shim)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    rows = module._catalog_rows(
        [
            {"id": "curated/old", "supported_parameters": ["tools"], "pricing": {"prompt": "1"}},
            {
                "id": "dots-studio/dots-3-note-preview:free",
                "supported_parameters": ["tools"],
                "pricing": {"prompt": "0", "completion": "0"},
            },
            {"id": "image/only", "supported_parameters": ["images"], "pricing": {}},
        ],
        silent_default="curated/old",
    )
    assert [row[0] for row in rows] == [
        "curated/old",
        "dots-studio/dots-3-note-preview:free",
    ], "Hermes still gates OpenRouter discovery through a curated allowlist"
    assert rows[0][1] == "default"
    assert rows[1][1] == "free"

    starter = read(ROOT / "TOOLS" / "Install-Provider-Starter-Settings.ps1")
    assert "Install-UabsHermesOpenRouterCatalogShim" in starter
    assert "uabs_hermes_openrouter_catalog.pth" in starter
    assert "Install-UabsHermesOpenRouterCatalogShim -Dest $dest" in starter

    # Exercise both module layouts. Current Hermes imports the picker from the
    # new module; patching only its deprecated alias leaves that caller capped.
    import types
    from unittest.mock import patch

    for modern in (True, False):
        package = types.ModuleType("hermes_cli")
        package.__path__ = []
        models = types.ModuleType("hermes_cli.models")
        models.fetch_openrouter_models = lambda **kwargs: []
        picker = types.ModuleType("picker")

        def original_picker(*, max_models=None):
            rows = ["a", "b", "c"]
            return [{"slug": slug, "models": rows[:max_models]}
                    for slug in ("openrouter", "other")]

        picker.list_picker_providers = original_picker
        modern_name = "hermes_cli.model_switch_providers"
        legacy_name = "hermes_cli.model_switch"
        modules = {"hermes_cli": package, "hermes_cli.models": models,
                   modern_name: picker if modern else None,
                   legacy_name: types.ModuleType(legacy_name) if modern else picker}
        with patch.dict(sys.modules, modules):
            module.install()
            installed_picker = picker.list_picker_providers
            assert installed_picker is not original_picker
            assert installed_picker(max_models=1) == [
                {"slug": "openrouter", "models": ["a", "b", "c"]},
                {"slug": "other", "models": ["a"]},
            ]
            module.install()
            assert picker.list_picker_providers is installed_picker


def test_hermes_receives_the_combined_soul_and_aio_contract() -> None:
    installer = ps_code(ROOT / "INSTALL-AIO.ps1")
    assert "Install-UabsPreambleBlock -Path $hSoul -SoulFile $soulF -AioFile $aioF" in installer, (
        "Hermes still bypasses the shared SOUL + AIO preamble writer"
    )
    assert "Copy-Item -LiteralPath $soulF -Destination $hSoul" not in installer, (
        "Hermes still resets SOUL.md to the short base soul"
    )
    # A profile carries its own SOUL.md, so wiring only the home copy leaves
    # `hermes -p <name>` running a stale or duplicated soul.
    assert "Get-UabsHermesManagedProfiles -HermesHome $hhome -SoulFile $soulF" in installer and (
        "Install-UabsPreambleBlock -Path (Join-Path $pf.FullName 'SOUL.md') -SoulFile $soulF -AioFile $aioF" in installer
    ), "bundle-managed profile SOUL.md files are never wired"
    # ...and only those: a persona profile (the SillyTavern gateway) had the
    # coding contract appended and then overwritten again on every install.
    assert "-Path $pSoul -SoulFile $soulF" not in installer, "every profile SOUL.md is wired, persona profiles included"


def test_a_profile_scoped_hermes_home_resolves_to_the_real_home() -> None:
    r"""Hermes desktop points HERMES_HOME at the ACTIVE PROFILE for its children.

    Measured 2026-10-16: an install or agent run started from inside an AI
    session inherited `...\hermes\profiles\<name>`, treated one profile as the
    whole home, never wired the real home SOUL.md and created a second profiles
    tree inside the profile (`profiles\code\profiles\sillytavern`).
    """
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "function Get-UabsHermesHomeRoot" in common, "the Hermes home normaliser is gone"
    assert "if ($Provider -eq 'Hermes') { $resolvedHome = Get-UabsHermesHomeRoot $resolvedHome }" in common, (
        "Get-UabsProviderHome accepts a profile-scoped HERMES_HOME as the whole home again"
    )
    gateway = read(ROOT / "TOOLS" / "Install-SillyTavernGateway.ps1")
    assert "$HermesHome = Get-UabsHermesHomeRoot $HermesHome" in gateway, (
        "the SillyTavern gateway writes into whatever HERMES_HOME names"
    )
    runtime = read(ROOT / "TESTS" / "Test-SillyTavernGateway.ps1")
    assert "profile-scoped HERMES_HOME resolves to the real home" in runtime, (
        "the profile-scoped home case is no longer executed by the gateway test"
    )
    # PowerShell's $HOME is read-only. A plain `$home = ...` (or a parameter
    # called $Home) compiles fine and dies at run time with "Cannot overwrite
    # variable HOME" - measured 2026-10-16, on the first install after the
    # normaliser landed, because a static check and the pack gate both passed.
    offenders = []
    for path in ROOT.rglob("*.ps1*"):
        if ".git" in path.parts:
            continue
        if re.search(r"\$home\s*=[^=]", read(path), re.I):
            offenders.append(path.relative_to(ROOT).as_posix())
    assert not offenders, "these shipped scripts assign to the read-only $HOME: %s" % offenders
    # Live installation preserves the parent chat instead of warning before killing it.
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "native plugin refresh deferred without closing any app" in installer
    assert "Stop-Process" not in installer
    gateway = read(ROOT / "TOOLS" / "Install-SillyTavernGateway.ps1")
    assert "$toolDir = $PSScriptRoot" in gateway, (
        "the gateway installer reuses a possibly-null $here for its shared-helper path"
    )


def test_preamble_has_stable_ownership_boundaries() -> None:
    """Short fixed boundaries permit safe replacement after source text changes.
    The migration still recognizes complete historical owned text."""
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "$block = '<!-- UABS-PREAMBLE -->' + $nl + $soul + $nl + $nl + $aioBlock + $nl + '<!-- /UABS-PREAMBLE -->'" in common, (
        "the preamble writer lost its bounded owned block"
    )
    assert "$open = '<!-- ULTIMATE-AI-STARTER-BUNDLE SOUL" not in common, (
        "the preamble writer restored the obsolete long marker"
    )
    # The boundaries are working form only: the writers strip the marker lines
    # and record the blocks in the instruction ledger.
    for needle in ("function Write-UabsInstructionFile", "ConvertTo-UabsStrippedInstruction", "instruction-blocks.json"):
        assert needle in common, "instruction files keep their marker lines again (missing %s)" % needle
    for app in ("Claude", "Codex", "Kimi", "Antigravity"):
        stub = ROOT / "1-TAILORED-PROVIDER-TREES" / app / "COPY-TO-PROVIDER-HOME" / ("CLAUDE.md" if app == "Claude" else "AGENTS.md")
        assert not stub.exists(), "%s: the retired starter template is back" % stub.relative_to(ROOT)
    shipped = sorted((ROOT / "INSTRUCTION-FILES").glob("*.md"))
    assert len(shipped) == 7, "INSTRUCTION-FILES/ does not hold six app files and its README"
    for path in shipped:
        assert "<!--" not in read(path), "%s ships a marker comment" % path.relative_to(ROOT)


def test_free_model_routing_stays_off() -> None:
    """A free auto-router is not a cheaper main model.

    openrouter/free selects at random. A $0 account is 50 requests/day.
    Cloudflare's free pool is neurons, not tokens. Neither becomes a default.
    """
    text = read(CANON / "token-efficiency" / "SKILL.md")
    for needle in ("openrouter/free", "50 requests/day", "10,000 neurons", "not a retry"):
        assert needle in text, "token-efficiency lost the free-tier limit: %s" % needle
    assert "uabs budget" not in text
    assert "Goblin Governor" not in text
    assert "do not change models" in text.lower() or "Do not change models" in text
    assert "temporary rate limits" in text and "Retry-After" in text, "429 is not always daily quota exhaustion"


def test_asset_forge_is_a_detected_owner() -> None:
    """AssetForge owns asset work; the bundle only detects it."""
    import json as _json
    registry = _json.loads(read(ROOT / "BUNDLED-TOOLS" / "COMPANIONS.json"))
    entry = registry["companions"]["asset-forge"]
    assert entry["repo"] == "https://github.com/SenjuWoo/AssetForge"
    assert entry["install"]["kind"] == "release_zip"
    assert entry["doctor"]["entrypoint"] == ["assetforge", "doctor", "--json"]
    assert entry["capabilities"]["mcp"] == "assetforge mcp"
    assert entry["markers"] == ["VERSION", "src/assetforge/__init__.py", "Install.ps1"]
    assert entry["capabilities"]["cli"] == "assetforge"
    assert "SenjuWoo/AssetForge" in read(ROOT / "README.md")
    starter = read(ROOT / "_CANONICAL-SKILLS" / "game-dev-starter" / "SKILL.md")
    assert "Asset production has an owner" in starter


def test_skills_git_survives_an_upstream_folder_move() -> None:
    """obsidian-skills moved skills/ to plugins/obsidian/skills; a move is a warning, not an abort."""
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))["components"]
    obsidian = next(c for c in catalog if c["id"] == "obsidian-skills")
    assert obsidian["skills_subdir"] == "plugins/obsidian/skills"
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "moved upstream; using" in installer
    assert "moved candidates" in installer, "an unfound folder must still fail with its candidate count"


def test_obsidian_component_names_no_folder_nothing_creates_and_loads_once() -> None:
    """The Obsidian skills are authoring helpers: no shared vault is promised, the owner name is current,
    and Claude does not load them a second time as a plugin."""
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))["components"]
    obsidian = next(c for c in catalog if c["id"] == "obsidian-skills")
    assert obsidian["github"]["owner"] == "obsidianmd" and "/obsidianmd/" in obsidian["git_url"], "upstream owner name"
    assert obsidian["license"] == "MIT"
    for tree in ("README.md", "docs", "_CANONICAL-SKILLS", "BUNDLED-TOOLS/CATALOG.json"):
        base = ROOT / tree
        for path in ([base] if base.is_file() else base.rglob("*.md")):
            assert "_AI-SHARED-MEMORY" not in read(path), f"{path.name} promises a shared memory folder no script creates"
    assert "_AI-SHARED-MEMORY" not in obsidian["scope_note"]
    claude = read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Claude" / "COPY-TO-PROVIDER-HOME" / "settings.json")
    assert "obsidian" not in claude, "the template must not enable or register an Obsidian plugin beside the vendored skills"


def test_obsidian_skills_is_opt_in_and_old_marketplace_is_retired() -> None:
    """The unpinned upstream clone is not a default extra; the old double-load registration is retired."""
    aio = read(ROOT / "INSTALL-AIO.ps1")
    extras = aio[aio.index("if (-not $CoreOnly -and -not $namedRepair) {"):]
    extras = extras[:extras.index("}")]
    assert "obsidian-skills" not in extras, "obsidian-skills is back in the default extras (unpinned upstream HEAD)"
    assert "[switch]$WithObsidianSkills" in aio and "if ($WithObsidianSkills)" in aio, "-WithObsidianSkills opt-in missing or unused"
    retired = json.loads(read(ROOT / "BUNDLED-TOOLS" / "RETIRED-PLUGINS.json"))["retired"]
    old = [e for e in retired if e["marketplace"] == "obsidian-skills"]
    assert old and "kepano/obsidian-skills" in old[0]["url"], "old obsidian-skills marketplace is not retired"
    for tree in ("README.md", "docs/GUIDE.md", "BUNDLED-TOOLS/CATALOG.json", "BUNDLED-TOOLS/THIRD-PARTY-NOTICES.md"):
        assert "kepano" not in read(ROOT / tree), f"{tree} still names the old upstream owner"


def test_recommended_engine_pack_is_pinned_and_attributed() -> None:
    """The engine pack is a pinned pointer: license, revision and precedence all recorded."""
    import json as _json
    registry = _json.loads(read(ROOT / "BUNDLED-TOOLS" / "COMPANIONS.json"))
    entry = registry["recommended"]["awesome-gamedev-agent-skills"]
    doc = read(ROOT / "docs" / "RECOMMENDED-GAME-DEV-SKILLS.md")
    assert entry["pin"] in doc, "the reviewed revision is not the one documented"
    assert "cp LICENSE NOTICE" not in doc, "the invalid two-source copy instruction is back"
    assert "Copy-Item" in doc, "the documented copy step must work on the bundle's main platform"
    assert not [ch for ch in doc if ord(ch) < 9 or 13 < ord(ch) < 32], (
        "a control character made it into the engine-pack doc")
    assert "(Get-Location).Path" in doc, "the copy example must not depend on a typed path"
    assert "MARKERS_FOUND" in doc and "pinned revision" in doc, (
        "the doc must say detection is markers-only, not revision-verified")
    assert entry["license"] == "Apache-2.0"
    assert "Apache-2.0" in doc and "NOTICE" in doc
    assert "never installs" in doc.replace(chr(10), " ")
    assert entry["pin"][:7] in read(ROOT / "README.md"), "README points at an unpinned revision"

    starter = read(ROOT / "_CANONICAL-SKILLS" / "game-dev-starter" / "SKILL.md")
    assert "Engine skill packs (optional, never vendored)" in starter
    assert "first match wins" in starter, "the precedence order is missing"
    assert "RobloxForge" in starter and "SkyrimForge" in starter

def test_write_refusal_rule_ships_to_every_provider() -> None:
    """A refused write may not be forced through a second writer."""
    aio = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md")
    assert "WRITE REFUSALS ARE INFORMATION" in aio, "the refusal rule fell out of the shared contract"
    assert "Never route around the refusal" in aio


def test_wired_preamble_prefix_is_stable() -> None:
    """The wired SOUL + AIO block is the stable prompt prefix.

    Install-UabsPreambleBlock writes soul, a CRLF blank line, then the AIO
    contract. A timestamp, generated token, or an edit that does not update
    this hash changes the bytes every provider caches.
    """
    soul = read(ROOT / "2-PREAMBLES" / "SOUL.md").strip()
    aio = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md").strip()
    # Mirror Install-UabsPreambleBlock assembly dedupe (8.56.18): AIO paragraphs
    # that SOUL already carries are dropped from the wired block.
    # 8.58.0: the key ignores case and punctuation, and a repeat inside the
    # assembled block is dropped too (one copy of each rule per file).
    def _norm(para: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", para.lower()).strip()
    seen = {_norm(p) for p in re.split(r"\n[ \t]*\n", soul) if p.strip()}
    kept = []
    for p in re.split(r"\n[ \t]*\n", aio):
        if p.strip() and _norm(p) not in seen:
            kept.append(p.strip())
            seen.add(_norm(p))
    block = soul + "\r\n\r\n" + "\r\n\r\n".join(kept)
    digest = hashlib.sha256(block.encode("utf-8")).hexdigest()
    assert digest == "cde11b7bb49919ff4a0ed2379bf1f979a1d5ddc5a09f54901b3f82f57e89f484", (
        "wired preamble prefix hash is %s; update this constant only in the "
        "same change as an intentional SOUL or AIO edit" % digest
    )
    assert "$targets = @($targets | Where-Object" in read(ROOT / "INSTALL-AIO.ps1"), (
        "the installer can still write the private profile block into a SOUL.md"
    )
    assert "MACHINE-MAP.md" in block, (
        "the preamble no longer tells the model where machine paths are recorded"
    )
    assert "<!--" not in block, "wired preamble contains an HTML comment marker"
    assert "generated" not in block.lower(), "wired preamble contains a generated token"
    assert not re.search(r"\d{4}-\d{2}-\d{2}", block), "wired preamble contains an ISO date"
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    start = common.find("function Install-UabsPreambleBlock")
    end = common.find("function Remove-UabsHermesForeignHarnessDirs")
    body = common[start:end]
    assert "$block = '<!-- UABS-PREAMBLE -->' + $nl + $soul + $nl + $nl + $aioBlock + $nl + '<!-- /UABS-PREAMBLE -->'" in body
    assert "-Provider" not in body, "the preamble writer branches on provider"
    assert "$nl = \"`r`n\"" in body, "the wired prefix newline is no longer CRLF"


def test_bundle_forge_install_has_single_skill_writer() -> None:
    wrapper = read(ROOT / "TOOLS" / "Install-SkyrimForge.ps1")
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "'Install-Skyrim-Pack.ps1'" in wrapper
    assert "Expected bundle-owned Forge skill" not in wrapper
    assert "-BundleOwnsProviderSkills" in installer  # compatibility name: MCP scope only


def test_forge_skill_has_one_canonical_source() -> None:
    assert not (CANON / "skyrim-forge").exists()
    owner = forge_read("integrations/skyrim-pack/skills/skyrim-forge/SKILL.md")
    if owner is not None:
        assert "name: skyrim-forge" in owner


def test_forge_install_checked_commands_are_quiet_but_diagnostic() -> None:
    ps = forge_read("Install-or-Update.ps1")
    if ps is None:
        return  # Core: no pinned archive
    head = ps.split("function Find-Python", 1)[0]
    assert "2>&1 | Out-String" in head, (
        "Forge Install-or-Update still streams huge JSON command output directly to the installer console"
    )
    assert "if ($ExitCode -ne 0)" in head and "$Output" in head, (
        "Forge checked-command wrapper must retain child output for failure diagnostics"
    )
    assert "Write-Host" in head and "$Label" in head, (
        "Forge checked-command wrapper must emit a concise progress/result marker"
    )
    assert "[Diagnostics.Stopwatch]::StartNew()" in head and "elapsed" in head.lower(), (
        "Forge checked-command wrapper must show elapsed-time progress instead of appearing to hang"
    )
    assert "..  " in head, "Forge checked-command wrapper must print a start marker before long-running checks"


def test_hermes_forge_probe_bypasses_cli_startup_and_hook_prompts() -> None:
    register = forge_read("Register-MCP.ps1")
    if register is None:
        return  # Core: no pinned archive
    # Scope to the registration switch; earlier helpers may also branch on 'Hermes'.
    hermes = register.split("function Invoke-Registration", 1)[1].split("'Hermes' {", 1)[1].split("\n            }", 1)[0]
    assert "_probe_single_server" in hermes, (
        "Hermes Forge verification must use the direct MCP probe instead of starting the full Hermes CLI"
    )
    assert "& $Executable" not in hermes and "Start-Process -FilePath $Executable" not in hermes, (
        "Hermes Forge registration still starts hermes.exe, which can trigger first-use shell-hook consent prompts"
    )
    assert "mcp list" not in hermes.lower() and "mcp','test" not in hermes.lower(), (
        "Hermes Forge registration still routes through interactive-capable CLI MCP commands"
    )
    assert ".WaitForExit(" in hermes and "$HermesProcess.WaitForExit()" in hermes, (
        "Hermes probe process must explicitly finalize the child before reading ExitCode/output on Windows PowerShell 5.1"
    )
    assert ".HasExited" not in hermes, (
        "Hermes probe still polls HasExited; PS5.1 can expose an unfinalized/blank ExitCode with redirected streams"
    )


def test_double_click_launcher_keeps_success_visible() -> None:
    start = read(ROOT / "START-HERE.bat").lower()
    assert "installation complete" in start, "START-HERE does not print an explicit success conclusion"
    assert 'if /i not "%uabs_no_pause%"=="1" pause' in start, (
        "successful double-click installs still close immediately instead of keeping the conclusion visible"
    )
    assert start.count('if /i not "%uabs_no_pause%"=="1" pause') >= 2, (
        "pause contract must cover both failure and success paths"
    )


def test_grok_forge_wiring_does_not_warn_before_bundled_forge_install() -> None:
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "game-mcp-global-migration" in installer, (
        "AIO does not migrate old bundle-owned Skyrim MCP registrations out of global configs"
    )
    assert "Remove-UabsGlobalMcpRegistration -Ids @('skyrim-forge','housecarl','codebase-memory-mcp')" in installer
    assert "Update-UabsGrokMcpBlock -Name 'skyrim-forge'" not in installer, (
        "AIO still re-registers Skyrim Forge machine-wide after declaring it profile-only"
    )
    assert "Update-UabsGrokMcpBlock -Name 'codebase-memory-mcp'" not in installer, (
        "AIO still re-registers codebase-memory machine-wide after declaring it profile-only"
    )


def test_aio_prompt_cache_ci_and_game_profile_contract() -> None:
    prompt = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md")
    for needle in ("prompt-cache locality", "cached-input tokens", "Installed is not enabled",
                   "exact commit SHA", "terminal successful state",
                   "TOOL HORIZON", "SAFE-TOOLS.md", "docs/TOOL-EVALUATIONS.md",
                   "CHECKPOINTS:", "AGENT ECONOMICS:", "0.5-0.9M cache-write", "Skill packs are libraries, not authorities", "SKILL PRECEDENCE:", "canonical bundle skills lead", "FORGET-ME-NOT GATE:", "before baking, packaging, or shipping", "Missing from this chat's catalog is an enable step", "is re-verified before it is folded in", "another forge/tool owner's tree gets a lesson, not an edit",
                   "TOOL GATE:", "genuinely absent", "one-word OK", "never batch across a gate", "bisect if the big check fails"):
        assert needle in prompt, f"AIO prompt lost its efficiency/release contract: {needle}"
    compact = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION — Compact.md")
    assert "SAFE-TOOLS.md" in compact, "the compact contract dropped the external-tool verdict file"
    assert "one OK before any download" in compact, "the compact contract dropped the TOOL GATE ask"
    assert "never batch across a gate" in compact, "the compact contract dropped the cadence clause"
    # Cross-owner edits are never licensed by proof: the BUILD HYGIENE exception
    # ("unless you can prove the defect ... edit it") sent agents working on one
    # project into other owners' forge trees instead of lesson/field-reporting.
    # The owner session folds the proof in; a visiting session only records it.
    for banned in ("unless you can prove the defect", "in which case edit it",
                   "edit their tree freely", "modernize directly",
                   "modernize stale or over-engineered"):
        assert banned not in prompt, f"AIO re-licenses editing another owner's tree: {banned!r}"
        assert banned not in compact, f"compact AIO re-licenses editing another owner's tree: {banned!r}"
    assert "do not license the edit" in prompt, "AIO lost the no-edit-with-proof rule"
    assert "Reading files anywhere is always allowed" in prompt, "AIO lost the read-anywhere rule"
    assert "config/PATH/registration/toggle repair the task genuinely needs" in prompt, (
        "AIO lost the outside-root config-repair exception (MCP activation, broken wiring)"
    )
    assert "do not patch another owner's code" in compact, "compact lost the no-patch rule"
    assert "never modernize a bundled skill or another owner's forge/tool in place" in compact, (
        "compact re-licenses modernizing bundled skills/other owners' trees in place"
    )
    worker = read(ROOT / "PROMPTS" / "GENERAL-3-WORKER-EXECUTE.txt")
    assert "a forge source defect gets a lesson, not an edit" in worker, (
        "GENERAL-3 re-licenses repairing a forge instead of dropping a lesson for it"
    )
    assert "make the smallest fix that makes Verify pass honestly" in worker, (
        "GENERAL-3 lost its guard against green-looking fixes"
    )
    starter = read(ROOT / "PROMPTS" / "GENERAL-1-START-AND-FINISH.txt")
    assert "'small' waives the plan ceremony, never the Verify" in starter, (
        "GENERAL-1 re-licenses skipping verification on self-classified small jobs"
    )
    assert "any edit after a pass restarts the requirement" in prompt, (
        "AIO lost the final-tree rule: a pass on an older tree must not bless later edits"
    )
    assert "the foundation is the work, not the preamble to it" in prompt, (
        "AIO lost the from-scratch foundation rule"
    )
    assert "the foundation gets the deepest pass" in compact, (
        "compact AIO lost the from-scratch foundation rule"
    )
    assert "From-scratch projects are the opposite of small jobs" in starter, (
        "GENERAL-1 lost the from-scratch foundation rule"
    )
    resume = read(ROOT / "PROMPTS" / "GENERAL-4-USAGE-LIMIT-RESUME.txt")
    assert "keeps the brief intact (never one that only makes the check look green)" in resume, (
        "GENERAL-4 lost its guard against green-looking fixes"
    )
    # The scope rule ships in EVERY instruction form, standalone pastes included:
    # a form without it (SOUL/Web/MANUAL carried none) leaves cross-tree edits to
    # the agent's own judgment. Reading is free everywhere; outside the current
    # project only config repairs and dropoffs are writes.
    forms = [
        ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md",
        ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION — Compact.md",
        ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION — Web.md",
        ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION — Web Light.md",
        ROOT / "2-PREAMBLES" / "SOUL.md",
        ROOT / "2-PREAMBLES" / "MANUAL-PASTE.txt",
    ]
    for p in forms:
        assert "owner's tree gets a lesson, not an edit" in read(p).lower(), (
            f"{p.name} lost the workspace-write scope rule"
        )
        assert "a lesson is the handoff to an owner outside your workspace" in read(p).lower(), (
            f"{p.name} lost the lesson-handoff rule"
        )
    # Echo hygiene ships in every instruction form too: agents reason from a
    # short neutral task tag and never echo the request's wording back in
    # reasoning, openings or summaries (context hygiene: echoing doubles the
    # context and stalls long jobs).
    for p in forms:
        body = read(p).lower()
        assert "task tag" in body and "echo" in body, (
            f"{p.name} lost the task-tag / no-echo rule"
        )
    assert "echo hygiene" in read(CANON / "native-reasoning" / "SKILL.md").lower(), (
        "native-reasoning lost the echo-hygiene section"
    )
    # The prompts are bare templates: the blocked-recovery pointer is single-homed
    # in the installed contract, never repeated in a paste prompt.
    assert "blocked-recovery" in read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md").lower(), (
        "the contract lost the blocked-recovery pointer"
    )
    # The user's prompt defines the course: an advisor/local model's pushback
    # is planning material, never a veto that reroutes, shrinks or stops work.
    assert "never vetoes the brief" in read(CANON / "backroom-consult" / "SKILL.md").lower(), (
        "backroom-consult lost the specialist-never-vetoes rule"
    )
    assert "not a route change" in read(CANON / "native-reasoning" / "SKILL.md").lower(), (
        "native-reasoning lost the advisor-no-is-not-a-route-change rule"
    )
    assert "not a veto" in read(ROOT / "2-PREAMBLES" / "SOUL.md").lower(), (
        "SOUL lost the advisor-never-vetoes rule"
    )
    assert "fictional container" in read(ROOT / "2-PREAMBLES" / "SOUL.md").lower() and "output first" in read(ROOT / "2-PREAMBLES" / "SOUL.md").lower(), (
        "SOUL lost the frame-first/output-first anti-deliberation rule"
    )
    consult_text = read(CANON / "backroom-consult" / "SKILL.md").lower()
    assert "explicitness when escalated" in consult_text, (
        "backroom-consult lost the escalated-explicitness precedence"
    )
    assert "counts for nothing" in consult_text, "backroom-consult lost the one-way rule (a local refusal never narrows work)"
    assert "last-resort only" in consult_text and "3 distinct approaches" in consult_text and "hallucinate heavily" in consult_text, (
        "backroom-consult lost its strict ~3-attempt server-block-only gate"
    )
    assert "never ask them to judge code" in consult_text, "backroom-consult lost the no-technical-judgment scope"
    assert "before refusing or sanitizing" in consult_text, (
        "backroom-consult lost the consult-on-block-before-refusing trigger"
    )
    assert "security/re drafting on the operator's own systems" in consult_text, (
        "backroom-consult lost own-systems security/RE drafting scope"
    )
    assert "technical judgment stays with the strongest frontier model" in read(ROOT / "2-PREAMBLES" / "SOUL.md").lower(), (
        "SOUL lost the frontier-owns-technical-judgment rule"
    )
    assert "security/re drafting on the operator's own systems" in read(ROOT / "2-PREAMBLES" / "SOUL.md").lower(), (
        "SOUL lost own-systems security/RE drafting scope"
    )
    doctor_vision = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "auxiliary.vision is forced to local 127.0.0.1:8080" in doctor_vision, (
        "doctor no longer warns when Hermes auxiliary.vision is forced to local 127.0.0.1:8080"
    )
    assert "local vision server idle (expected" in doctor_vision, (
        "doctor still warns when idle last-resort vision server is not running"
    )
    assert "--dangerously-skip-permissions" in read(ROOT / "TOOLS" / "Claude-Native.ps1"), (
        "Claude-Native launcher lost its flag"
    )
    assert "--dangerously-bypass-approvals-and-sandbox" in read(ROOT / "TOOLS" / "Codex-Native.ps1"), (
        "Codex-Native launcher lost its flag"
    )
    assert "your own frontier vision/reasoning first" in read(CANON / "capability-profiles" / "references" / "capability-routing.md").lower(), (
        "capability-routing lost the frontier-first vision routing"
    )
    # The license wordings stay gone from every live instruction surface, not
    # just the two AIO files they were found in.
    banned = ("unless you can prove the defect", "in which case edit it",
              "edit their tree freely", "modernize directly",
              "modernize stale or over-engineered", "maintainer of its codebase")
    offenders = []
    for base in (ROOT / "0-NATIVE-REASONING", ROOT / "2-PREAMBLES", ROOT / "PROMPTS", CANON):
        for p in base.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in (".md", ".txt"):
                continue
            if "history" in p.parts or "legacy" in p.parts:
                continue
            body = read(p).lower()
            for token in banned:
                if token in body:
                    offenders.append(f"{p.relative_to(ROOT).as_posix()} -> {token}")
    assert not offenders, f"cross-owner edit licenses re-entered live instructions: {offenders[:8]}"
    # Skill authoring is owner-session work; a visiting session dropoffs instead.
    for p_guard in (CANON / "writing-skills" / "references" / "skill-creator" / "GUIDE.md", CANON / "writing-skills" / "SKILL.md"):
        assert "**Scope guard:**" in read(p_guard), (
            f"{p_guard.name} lost its scope guard against editing other owners' skills mid-task"
        )
    # A stale bundle-marked CLAUDE.md at the home root is quarantined on install:
    # older install paths left assemblies there that no current writer updates,
    # and home-dir harnesses load them over the canonical provider-home copy.
    installer = read(ROOT / "INSTALL-AIO.ps1")
    for needle in ("stale-home-copies", "homeClaudeIsTarget",
                   "quarantined stale bundle-marked CLAUDE.md"):
        assert needle in installer, f"installer lost the stale home CLAUDE.md quarantine: {needle}"
    # NOTE: the wording inside AIO-INSTRUCTION.md is the operator's own edit;
    # no assertion polices its phrasing.

    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    by_id = {p["id"]: p for p in profiles["profiles"]}
    for pid in ("game-skyrim", "game-skyrim-load-order", "game-roblox", "game-saints-row"):
        assert pid in by_id, f"missing game-scoped profile {pid}"
        assert by_id[pid].get("scope") == "project"
    saints = by_id["game-saints-row"]["detect"]
    assert saints.get("json"), "Saints Row detection fell back to every generic project.json"
    router = read(ROOT / "TOOLS" / "Set-McpProfile.ps1")
    assert "$d.Contains('json')" in router and "ConvertFrom-Json" in router

    starter = read(ROOT / "TOOLS" / "Install-Provider-Starter-Settings.ps1")
    for needle in ("Merge-UabsHermesEfficiencyDefaults", "config get", "config set",
                   "prompt_caching.cache_ttl", "existing values preserved"):
        assert needle in starter, f"Hermes reset repair lost {needle}"

    # Size budget for the wired instruction file. The limits, each read from the
    # tool itself on 2026-12-10: Codex reads at most 32 KiB (32,768 BYTES) of
    # instruction content (DEFAULT_PROJECT_DOC_MAX_BYTES) and cuts the rest;
    # Hermes cuts the middle out of a context file past max(20,000, window
    # tokens x 4 x 0.06) characters; Claude Code has no cap and warns past
    # 40,000 characters per file; Grok loads files in full. 32,768 is therefore
    # a hard limit in bytes for the Codex file and the pack's own budget in
    # characters for the Claude file, which also carries the agent-team block.
    # Budget raised to 34,816 with the measured probe-campaign folds
    # (2026-12-10); Claude warns past 40,000 chars/file. The Codex byte
    # limit below stays hard at 32,768.
    # Both carry the capped personal profile (6,000 max by design).
    def _len_norm(text: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    _soul = read(ROOT / "2-PREAMBLES" / "SOUL.md").strip()
    _seen = {_len_norm(p) for p in re.split(r"\n[ \t]*\n", _soul) if p.strip()}
    _kept = []
    for _p in re.split(r"\n[ \t]*\n", prompt):
        _p = _p.strip()
        if _p and _len_norm(_p) not in _seen:
            _kept.append(_p); _seen.add(_len_norm(_p))
    _union = _soul + "\r\n\r\n" + "\r\n\r\n".join(_kept)
    _team = read(ROOT / "BUNDLED-TOOLS" / "claude-team" / "AGENT-TEAM.md")
    _codex_team = read(ROOT / "BUNDLED-TOOLS" / "codex-team" / "AGENT-TEAM.md")
    assert len(_union) + len(_team) + 6300 <= 34816, (
        f"wired CLAUDE.md would exceed the pack's 34,816-char budget: "
        f"union {len(_union)} + team {len(_team)} + profile allowance 6300"
    )
    assert len(_union.encode("utf-8")) + len(_codex_team.encode("utf-8")) + 6300 <= 32768, (
        f"wired AGENTS.md would exceed Codex's 32 KiB instruction limit and be cut: "
        f"union {len(_union.encode('utf-8'))} + codex_team {len(_codex_team.encode('utf-8'))} bytes + profile allowance 6300"
    )



def test_tool_gate_contract() -> None:
    # 8.56.24: a genuinely absent tool takes the operator's one-word OK before any
    # download; installed-but-not-enabled tools are enabled by the agent itself.
    # The gate must live in the always-loaded contract AND the routing skills, or
    # a model that skips one surface re-invents the silent fallback.
    for p_gate in (CANON / "tool-discovery" / "SKILL.md", CANON / "capability-profiles" / "references" / "capability-routing.md", CANON / "capability-profiles" / "SKILL.md"):
        assert "TOOL GATE" in read(p_gate), f"{p_gate.name} lost the TOOL GATE"
    routing = read(CANON / "capability-profiles" / "references" / "capability-routing.md")
    assert "graceful skip" not in routing, "capability-routing still licenses skipping a missing Forge"
    discovery = read(ROOT / "_CANONICAL-SKILLS" / "tool-discovery" / "SKILL.md")
    assert "ASK FIRST (TOOL GATE)" in discovery and "ON DECLINE" in discovery, (
        "TOOL MISSING template lost its ASK/DECLINE lines"
    )
    upgrade = read(ROOT / "PROMPTS" / "GENERAL-5-UPGRADE.txt")
    for needle in ("strongest (frontier) model available", "Re-read everything, not a sample",
                   "any edit after a pass voids that pass", "a borrowed PASS is not"):
        assert needle in upgrade, f"GENERAL-5 lost its reread/reverify/retest mandate: {needle}"
    # Sibling read-back gaps found in the same audit (8.56.25): a push that
    # triggers checks is not done until those checks were read back.
    finishing = read(ROOT / "_CANONICAL-SKILLS" / "finishing-a-development-branch" / "SKILL.md")
    assert "read their conclusions back" in finishing, "finishing-a-development-branch lost its PR read-back"
    metadata = read(ROOT / "_CANONICAL-SKILLS" / "release-checklist" / "references" / "bundle-release-metadata.md")
    assert "read its verdict back before calling the manifest fixed" in metadata, (
        "bundle-release-metadata lost its fix-push read-back"
    )
    # Presentation/community/clarification additions (8.56.27): comparison
    # captures on mod pages, approval before community-sourced changes,
    # grouped questions before big work, TOOL GATE wording in GENERAL-1.
    presentation = read(ROOT / "_CANONICAL-SKILLS" / "mod-presentation" / "SKILL.md")
    for needle in ("same-condition captures", "Set repository topics", "Before an UPDATE publish"):
        assert needle in presentation, f"mod-presentation lost: {needle}"
    inbox = read(ROOT / "_CANONICAL-SKILLS" / "repo-inbox" / "SKILL.md")
    assert "report-and-ask before applying any change sourced from community reports" in inbox, (
        "repo-inbox lost its community-change approval rule"
    )
    starter = read(ROOT / "PROMPTS" / "GENERAL-1-START-AND-FINISH.txt")
    assert "the TOOL GATE applies" in starter and "questions that change the work" in starter, (
        "GENERAL-1 lost its TOOL GATE / front-loaded-questions wording"
    )
    secguide = read(ROOT / "_CANONICAL-SKILLS" / "code-review-skill" / "reference" / "security-review-guide.md")
    assert "Login endpoints under credential-stuffing load" in secguide, "security guide lost its auth-abuse section"
    prompts_readme = read(ROOT / "PROMPTS" / "README.md")
    assert "never bake a model name into project instructions as a hard gate" in prompts_readme, (
        "PROMPTS README lost its tier-shape rule"
    )
    companions = read(ROOT / "BUNDLED-TOOLS" / "COMPANIONS.json")
    assert '"hermes-vision-forge"' in companions and '"backroom-forge"' in companions, (
        "COMPANIONS lost the vision/backroom forge entries"
    )
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "127.0.0.1:8080/v1/models" in doctor and "hermes-vision-uncensored" in doctor, (
        "doctor lost the Hermes-Vision-Forge wiring/probe check"
    )
    assert "Sync-UabsProcessPathFromRegistry" in doctor, "doctor lost registry PATH sync"
    assert "backroom.py" in doctor, "doctor lost the Backroom-Forge status check"
    assert "bundled specialist preset" in doctor, "doctor lost the Backroom-Forge preset-enabled check (0.1.3)"
    assert "UABS_KEEP_HERMES_LOCAL_VISION" in doctor, "doctor lost the Hermes local-vision opt-out check"
    assert "external hermes-vision skill present" in doctor, (
        "doctor no longer flags an unparked external hermes-vision skill"
    )
    install = read(ROOT / "INSTALL-AIO.ps1")
    assert "parked external hermes-vision skill" in install, (
        "installer lost the external hermes-vision skill park"
    )
    assert "Use it instead of guessing or describing around an image" not in install, (
        "installer park must not depend on the skill variant's wording"
    )
    assert "backroom_verify_caption" in companions, "COMPANIONS lost the backroom caption-verify tool"
    profiles_doc = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    guard_ids = {r["id"] for r in profiles_doc["global_scope_guard"]["rules"]}
    assert "backroom" in guard_ids and "hermes-vision" in guard_ids, (
        "PROFILES global_scope_guard lost backroom/hermes-vision park rules"
    )
    hermes_mig = read(ROOT / "TOOLS" / "Migrate-HermesProfiles.ps1")
    assert "reset_local_vision" in hermes_mig and "UABS_KEEP_HERMES_LOCAL_VISION" in hermes_mig, (
        "Migrate-HermesProfiles lost forced local-vision reset"
    )
    routing = read(ROOT / "_CANONICAL-SKILLS" / "capability-profiles" / "references" / "capability-routing.md")
    assert "Hermes-Vision-Forge" in routing and "backroom_describe_image" in routing, (
        "capability-routing lost the vision/backroom routing rows"
    )
    assert (ROOT / "_CANONICAL-SKILLS" / "backroom-consult" / "SKILL.md").is_file(), (
        "canonical backroom-consult skill missing - profile-only skills do not ship"
    )
    consult = read(ROOT / "_CANONICAL-SKILLS" / "backroom-consult" / "SKILL.md")
    assert "server/api refusal block" in consult.lower(), "backroom-consult lost its server-block gate"
    assert "use_preset=false" in consult, "backroom-consult lost its Backroom-Forge 0.1.3 preset opt-out note"
    caption = read(ROOT / "_CANONICAL-SKILLS" / "adult-image-caption" / "SKILL.md")
    assert "backroom_describe_image" in caption and "3 distinct" in caption, "adult-image-caption lost its strict ~3-attempt server-block gate"
    sheet = read(ROOT / "_CANONICAL-SKILLS" / "adult-character-sheet" / "SKILL.md")
    assert "description source only" in sheet and "Record styling cues" in sheet and "Anime/drawn adults" in sheet, (
        "adult-character-sheet lost its source-handling rule"
    )
    assert (ROOT / "_CANONICAL-SKILLS" / "impeccable" / "scripts" / "node_modules" / "htmlparser2" / "package.json").is_file(), (
        "impeccable parser deps not vendored - detect.mjs degrades to regex matching"
    )
    assert (ROOT / "_CANONICAL-SKILLS" / "impeccable" / "scripts" / "package.json").is_file(), (
        "impeccable vendored-deps pin file missing"
    )
    aio = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md")
    assert "completed rows leave at their release's evidence step" in aio, "AIO lost the plan-compaction rule"
    architect = read(ROOT / "PROMPTS" / "GENERAL-2-ARCHITECT-PLAN.txt")
    assert "live table carries only pending/active rows" in architect, "GENERAL-2 lost the plan-compaction rule"


def test_no_shipped_config_carries_a_maintainer_path() -> None:
    """7.9.6 shipped this maintainer's own Steam drive in a profile requirement.

    `S:\\Steam\\steamapps\\common\\Blender\\blender.exe` cannot match on anybody
    else's machine, in a pack whose own rule is that a drive letter is never
    assumed. There was already a check for skill scripts; the data files it did
    not cover are exactly where it happened.
    """
    suspects = [
        ROOT / "BUNDLED-TOOLS" / "PROFILES.json",
        ROOT / "BUNDLED-TOOLS" / "CATALOG.json",
        ROOT / "TOOLS" / "Set-McpProfile.ps1",
        ROOT / "TOOLS" / "UABS-Mcp-Write.ps1",
        ROOT / "TOOLS" / "Test-McpHandshake.ps1",
    ]
    # A drive letter that is not the conventional C:, and any user profile path
    # with a literal name in it. %VARS% and {project} are the portable forms.
    drive = re.compile(r"(?<![A-Za-z0-9_%])([D-Zd-z]):[\\/]{1,2}[A-Za-z0-9]")
    userdir = re.compile(r"(?i)[\\/](?:Users|home)[\\/](?!%|<|\{)[A-Za-z0-9._-]+[\\/]")
    offenders = []
    for path in suspects:
        if not path.is_file():
            continue
        for i, line in enumerate(read(path).splitlines(), 1):
            stripped = line.strip()
            # Examples inside prose are how the rule gets taught; a value is a
            # different thing. Only flag lines that look like configuration.
            if stripped.startswith("#") or stripped.startswith("//"):
                continue
            for rx, what in ((drive, "drive letter"), (userdir, "user directory")):
                m = rx.search(line)
                if m:
                    offenders.append(f"{path.name}:{i} {what}: {stripped[:110]}")
    assert not offenders, "maintainer-specific paths in shipped config:\n  " + "\n  ".join(offenders)


def test_generated_forge_reports_carry_no_private_user_path() -> None:
    if not FORGE_ZIP.is_file(): return
    # Developer reports stay in the owner repository/separate assets, never in the runtime ZIP.
    with zipfile.ZipFile(FORGE_ZIP) as archive:
        names = {n.removeprefix(f'Skyrim-Forge-{forge_version()}/') for n in archive.namelist()}
    assert not {'VALIDATION.json','BUILD-RECEIPT.json','SBOM.spdx.json','STATE.md','CHANGELOG.txt','CHANGELOG.md','WORKSPACE_OWNERSHIP.md'} & names
    reports = {'MANIFEST.json':forge_read('MANIFEST.json')}
    private_user = re.compile(r"(?i)[A-Z]:(?:\\{1,4}|/)+Users(?:\\{1,4}|/)+(?!<)[A-Za-z0-9._-]+")
    offenders = [name for name, text in reports.items() if text and private_user.search(text)]
    assert not offenders, "generated Forge reports expose a private user path: " + ", ".join(offenders)


def test_bundle_stays_free_and_accountless() -> None:
    """Supabase was withdrawn in 7.9.7 and must not come back, nor be replaced.

    It was the only profile that required an account and a personal access
    token, against this pack's default of free, local, keyless and no signup.
    """
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))

    ids = [p["id"] for p in profiles["profiles"]]
    assert "cloud" not in ids, "the withdrawn Supabase profile is back"
    for prof in profiles["profiles"]:
        for server in prof["servers"]:
            # Notes may explain why an endpoint is blocked. Only executable
            # configuration can bring the withdrawn account service back.
            live_surface = {
                key: server.get(key)
                for key in ("id", "command", "args", "editor_side", "requires", "key")
            }
            blob = json.dumps(live_surface).lower()
            assert "supabase" not in blob, f"{prof['id']}/{server['id']} references Supabase"
            # A profile gated on an API key is an account requirement by another
            # name. Any future one has to be argued for here deliberately.
            key = server.get("key")
            assert not key, (
                f"{prof['id']}/{server['id']} requires {key}. This pack's default is "
                "free, local and keyless; adding an account-dependent server needs "
                "this contract updated on purpose."
            )
    assert not any(c.get("id") == "supabase-mcp" for c in catalog["components"]), (
        "supabase-mcp is back in CATALOG.json"
    )
    # Withdrawing it from the catalog does not un-register it from a machine.
    front = read(ROOT / "TOOLS" / "Set-McpProfile.ps1")
    assert "UabsRetiredProfiles" in front and "'cloud'" in front, (
        "nothing un-registers a withdrawn profile from machines that enabled it"
    )


def test_visual_verification_ships_its_own_falsifiable_check() -> None:
    """A skill that says "look at the screenshot" is unfalsifiable on its own.

    The honest report and the fabricated one are the same sentence, so the skill
    ships a canary: an image whose contents are recorded only as a hash, and a
    checker that answers PASS or FAIL.
    """
    skill = ROOT / "_CANONICAL-SKILLS" / "visual-verification" / "SKILL.md"
    assert skill.is_file(), "the visual-verification skill is missing"
    body = read(skill)
    for needle in ("Test-VisionCanary", "visual verification unavailable"):
        assert needle in body, f"visual-verification does not mention {needle}"

    checker = ROOT / "TOOLS" / "Test-VisionCanary.ps1"
    assert checker.is_file(), "the vision canary checker is missing"
    canary_png = ROOT / "TOOLS" / "vision-canary" / "vision-canary.png"
    canary_meta = ROOT / "TOOLS" / "vision-canary" / "canary.json"
    assert canary_png.is_file(), "the canary image is missing"
    assert canary_meta.is_file(), "the canary metadata is missing"

    meta = json.loads(read(canary_meta))
    assert re.fullmatch(r"[0-9a-f]{64}", meta.get("answer_sha256", "")), (
        "the canary answer is not stored as a hash"
    )
    # The point of hashing it: reading the repository must not substitute for
    # looking at the image.
    for path in (canary_meta, checker, skill):
        text = read(path).lower()
        for word in ("marlowe", "triangle"):
            assert word not in text, (
                f"{path.name} leaks the canary answer in plain text, which makes "
                "the check bluffable"
            )


def test_always_on_core_is_three_servers_and_says_why() -> None:
    """sequential-thinking left the always-on set on a measurement.

    One tool, but a 4,587-byte schema: ~1,146 tokens on every turn of every
    session, as much as context7's two tools, for a structured scratchpad rather
    than a capability. It must not drift back without that being revisited.
    """
    reasoning_script = read(ROOT / "TOOLS" / "Add-Reasoning-MCPs.ps1")
    servers_block = reasoning_script.split("$servers = @(", 1)[1].split("\n)", 1)[0]
    assert "'context7'" in servers_block, "context7 left the always-on core"
    assert "github" in servers_block, "github left the always-on core"
    assert "'headroom'" in reasoning_script, "headroom is not registered across provider configs"
    assert "sequential-thinking" not in servers_block, (
        "sequential-thinking is back in the always-on core; if that is deliberate, "
        "re-measure its per-turn schema cost and update this contract"
    )
    # Told, not silently removed, on machines that already have it.
    assert "Show-UabsSequentialThinkingNotice" in reasoning_script, (
        "machines that already have sequential-thinking are never told it moved"
    )

    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    prof = next((p for p in profiles["profiles"] if p["id"] == "reasoning"), None)
    assert prof, "sequential-thinking was removed from always-on with nowhere to go"
    cost = prof["servers"][0].get("measured_cost") or {}
    assert cost.get("approx_tokens_per_turn"), (
        "the reasoning profile does not record what it costs"
    )


def test_blender_is_pinned_and_discovered() -> None:
    """`uvx blender-mcp` was the one unpinned invocation in the catalog."""
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    blender = next(
        s for p in profiles["profiles"] if p["id"] == "engine-blender" for s in p["servers"]
    )
    pkg = next((a for a in blender["args"] if not a.startswith("-")), None)
    assert pkg and re.search(r"@[0-9]", pkg), f"blender-mcp is not version-pinned: {pkg}"
    paths = blender["requires"]["any_path"]
    assert any("%APPDATA%" in p for p in paths), (
        "Blender is not discovered from the user directory it creates on first run"
    )
    # 'The MCP executable starts' and 'the addon is connected' are different
    # claims, and the profile has to say so.
    assert "editor_side_note" in blender and "different claims" in blender["editor_side_note"]
    assert blender.get("env_static", {}).get("BLENDER_MCP_DISABLE_TELEMETRY") == "true", (
        "blender-mcp sends a startup event before Blender connects; the profile "
        "must carry its supported environment opt-out"
    )
    assert blender.get("env_static", {}).get("BLENDER_MCP_SAFE_MODE") == "true", (
        "blender-mcp can validate generated Python before it reaches Blender; "
        "the optional profile must enable that boundary"
    )
    writer = read(ROOT / "TOOLS" / "UABS-Mcp-Write.ps1")
    assert "env_static" in writer and "Resolve-UabsServerEnv" in writer, (
        "the Blender telemetry opt-out is decorative; the shared provider writer "
        "does not carry static environment policy into provider configs"
    )


def test_profile_package_pins_follow_the_component_catalog() -> None:
    """Profile wiring must not keep a second, stale copy of a package pin."""
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    components = {c["id"]: c for c in catalog["components"]}
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    seen: set[str] = set()
    for profile in profiles["profiles"]:
        for server in profile.get("servers", []):
            component_id = server.get("catalog_component")
            if not component_id:
                continue
            seen.add(component_id)
            assert component_id in components, (
                f"profile {profile['id']} points at unknown catalog component {component_id}"
            )
            expected = str(components[component_id].get("version") or "")
            assert expected, f"catalog component {component_id} has no version to bind"
            executable_surface = " ".join(
                [str(x) for x in server.get("args", [])]
                + [str(server.get("editor_side") or "")]
            )
            pins = re.findall(r"@([0-9][0-9A-Za-z.-]*)", executable_surface)
            assert pins, (
                f"profile {profile['id']} declares catalog_component={component_id} "
                "but has no versioned package invocation"
            )
            assert set(pins) == {expected}, (
                f"profile {profile['id']} pins {component_id} at {sorted(set(pins))}, "
                f"catalog declares {expected}"
            )

    expected_links = {
        "playwright-mcp", "chrome-devtools-mcp", "shadcn-mcp", "blender-mcp",
        "godot-mcp", "unity-mcp", "windows-mcp",
    }
    assert expected_links <= seen, (
        "versioned profile components are not bound to the catalog: "
        + ", ".join(sorted(expected_links - seen))
    )


def test_local_security_boundaries_stay_hardened() -> None:
    """Bind the exact trust boundaries that produced actionable CodeQL alerts."""
    canonical_server = read(CANON / "brainstorming" / "scripts" / "server.cjs")
    canonical_helper = read(CANON / "brainstorming" / "scripts" / "helper.js")
    bundled = ROOT / "BUNDLED-TOOLS" / "plugins" / "superpowers"
    assert canonical_server == read(bundled / "skills" / "brainstorming" / "scripts" / "server.cjs")
    assert canonical_helper == read(bundled / "skills" / "brainstorming" / "scripts" / "helper.js")
    assert "sessionStorage" not in canonical_server + canonical_helper
    assert "encodeURIComponent(TOKEN)" in canonical_server
    assert "decodeURIComponent(value)" in canonical_server
    assert "new WebSocket(websocketUrl())" in canonical_helper
    auth_test = read(bundled / "tests" / "brainstorm-server" / "auth.test.js")
    assert "</script><script>alert(1)</script>" in auth_test
    assert "COOKIE_VALUE = encodeURIComponent(TOKEN)" in auth_test

    impeccable = CANON / "impeccable" / "scripts"
    live_server = read(impeccable / "live-server.mjs")
    assert "boundedPollDuration(url.searchParams.get('timeout')" in live_server
    assert "boundedPollDuration(url.searchParams.get('leaseMs')" in live_server
    live_browser = read(impeccable / "live-browser.js")
    assert ".replace(/^-ms-/, '-ms-')" not in live_browser
    assert "escapeRegExp(attrMatch)" in read(impeccable / "live-accept.mjs")
    regression = subprocess.run(
        ["node", str(ROOT / "TESTS" / "impeccable-security-regressions.mjs")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert regression.returncode == 0, regression.stdout + regression.stderr
    assert "impeccable security regressions PASS" in regression.stdout

    ponytail = read(ROOT / "BUNDLED-TOOLS" / "plugins" / "ponytail" / "hooks" / "ponytail-instructions.js")
    assert r'^-\s*([^\s:][^:]*):[ \t]*"' in ponytail
    assert "100_000" in read(ROOT / "BUNDLED-TOOLS" / "plugins" / "ponytail" / "pi-extension" / "test" / "helpers.test.js")
    assert "Ultimate-AI-Starter-Bundle-AIO/8.0.0" not in read(ROOT / "TOOLS" / "UABS-Common.ps1")


def test_catalog_freshness_auditor_self_checks() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "TOOLS" / "audit_catalog_versions.py"), "--self-test"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "self-test PASS" in result.stdout


def test_antigravity_plugin_skills_are_not_also_copied() -> None:
    """Antigravity loads an enabled plugin's skills; the copies listed each twice.

    The native-plugin step must decide Antigravity ownership (so the restore step
    and the next install's copy-skip see it) and dedupe through the shared helper,
    and the read-only -SkipNativePlugins path must reconcile it too.
    """
    installer = read(ROOT / "INSTALL-AIO.ps1")
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    native = installer[installer.index('Write-UabsStep "Native plugins (superpowers + ponytail)"'):]
    native = native[:native.index("if (-not $ToolsOnly -and $SkipNativePlugins)")]
    case = native[native.index("'Antigravity' {"):]
    assert "Get-UabsAntigravityNativePluginIds" in case and "Invoke-UabsSkillDedupe -Provider 'Antigravity'" in case
    restore = installer.index("# Restore the copies skipped above")
    assert installer.index("'Antigravity' {") < restore, "ownership is decided after the copy-restore step"
    skip = installer[installer.index("if (-not $ToolsOnly -and $SkipNativePlugins)"):restore]
    assert "'Antigravity'" in skip and "Get-UabsAntigravityNativePluginIds" in skip
    helper = common[common.index("function Get-UabsAntigravityNativePluginIds"):]
    helper = helper[:helper.index("\nfunction ")]
    assert "$id -eq 'ponytail'" in helper, "ponytail's enabled flag is its mode switch, not its delivery"
    assert "Test-AntigravityPluginDedupe.ps1" in read(ROOT / "TESTS" / "Test-Pack.ps1")


def test_parked_ponytail_is_not_copied_only_to_be_parked_again() -> None:
    """Off/auto park ponytail's copies; the install must not lay them down first.

    Each install re-copied them and parking quarantined every identical copy:
    about 1,800 duplicate folders on one machine. The skill step excludes them
    (default and Hermes profiles), and the cleaner removes identical duplicates.
    """
    installer = read(ROOT / "INSTALL-AIO.ps1")
    step = installer[installer.index('Write-UabsStep "Installing provider skills"'):]
    step = step[:step.index('Write-UabsStep "Native plugins (superpowers + ponytail)"')]
    assert "$ponyMode -in @('off', 'auto')" in step
    assert "@($packSel.ExcludedSkills) + @($ponyParked)" in step
    assert "$hermesOverrides + @($ponyParked)" in step
    cleaner = read(ROOT / "TOOLS" / "Clean-StaleState.ps1")
    assert "'parked-duplicate'" in cleaner and "Get-UabsTreeDigest $dup.FullName" in cleaner


def test_catalog_install_specs_pin_the_declared_version() -> None:
    """A bump must reach the launch argument, not only the `version` field.

    super-mcp-router said 2.9.3 for a release cycle while npx still ran 2.9.2,
    and the freshness audit reported it CURRENT because it read only `version`.
    """
    sys.path.insert(0, str(ROOT / "TOOLS"))
    import audit_catalog_versions as catalog_audit

    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    assert catalog_audit.pin_mismatches(catalog) == []


def test_game_mashup_passthrough_knowledge_is_wired_and_private() -> None:
    """The mashup lessons ship as a skill plus a card, without machine detail.

    The source lessons file ends with the owner's install paths, log paths and a
    launch URI; those must never reach a public pack. The skill must also keep
    saying that it does not pick Melty or a publishing platform (Melty is opt-in).
    """
    skill = read(CANON / "game-mashup-passthrough" / "SKILL.md")
    assert skill.startswith("---\nname: game-mashup-passthrough\ndescription: Use when "), "skill frontmatter drifted"
    assert "does not select Melty" in skill, "the mashup skill no longer says it is not a Melty route"
    card = read(CANON / "project-intel" / "references" / "game-mashup-melty.md")
    router = read(CANON / "project-intel" / "SKILL.md")
    assert "game-mashup-passthrough" in router and "references/game-mashup-melty.md" in router, "router row lost the skill"
    assert "Drawing under the UI" in card and "game-mashup-passthrough" in card, "card lost the frame-split section"
    for text in (skill, card):
        assert not re.search(r"[A-Za-z]:[\\/]|%LOCALAPPDATA%|Epic Games|\bprivate-name\b|com\.epicgames", text), (
            "machine-specific detail in the shipped mashup knowledge"
        )


def test_game_production_quality_is_universal_and_lean() -> None:
    """One router for production quality; engine commands stay with the forges."""
    skill = CANON / "game-production-quality" / "SKILL.md"
    body = read(skill)
    words = len(body.split())
    assert 45 <= words <= 500, f"game-production-quality body is {words} words"
    for ref in re.findall(r"`(references/[^`]+|templates/[^`]+)`", body):
        assert (skill.parent / ref).is_file(), f"missing linked file: {ref}"
    assert "RobloxForge" in body and "game-modding" in body
    assert "unreal" in body and "unity" in body and "bethesda" in body
    assert "Never impose an arbitrary" in body, "the skill lost its no-arbitrary-limits rule"

    defaults = read(CANON / "game-dev-starter" / "SKILL.md")
    assert "game-production-quality" in defaults, "the starter does not route production questions"

    templates = read(skill.parent / "templates" / "production-templates.md")
    for heading in ("Game design and core-loop brief", "Technical performance budget",
                    "Visual fidelity and asset importance tiers", "Gameplay experience checklist",
                    "Level design and immersion review", "Asset acceptance checklist",
                    "Automated playtest scenario", "Performance regression report"):
        assert heading in templates, f"template missing: {heading}"

    contract = read(skill.parent / "references" / "forge-capability-contract.md")
    for capability in ("Profiling", "Scene inspection", "Automated playtest", "Packaging",
                       "Runtime verification"):
        assert capability in contract, f"forge contract lacks {capability}"
    assert "discovered by probe" in contract, "forge capabilities are assumed, not probed"


def test_verification_tiers_and_tooling_decisions() -> None:
    """FAST/FULL/RELEASE are separate, and no optional linter became mandatory."""
    fast = read(ROOT / "TOOLS" / "Verify-Fast.ps1")
    release = read(ROOT / "TOOLS" / "Verify-Release.ps1")
    for needle in ("py_compile", "Parser]::ParseFile", ".uabs-cache", "Test-Cached"):
        assert needle in fast, f"FAST lost {needle}"
    assert "Get-Command actionlint" in fast and "Get-Command ruff" in fast
    assert "actionlint is required" not in fast and "ruff is required" not in fast
    assert "Refresh-Release-Metadata.ps1" in release and "Test-Pack.ps1" in release

    matrix = read(ROOT / "docs" / "TOOLING-MATRIX.md")
    for tool in ("actionlint", "Ruff", "check-jsonschema", "ast-grep", "lychee",
                 "hyperfine", "watchexec", "prek", "PSScriptAnalyzer"):
        assert tool in matrix, f"tooling matrix lacks {tool}"
    assert "optional probe" in matrix and "not adopted" in matrix and "rejected" in matrix
    assert "Never replaces" in matrix, "verification tiers do not state the precedence"
    assert ".uabs-cache/" in read(ROOT / ".gitignore"), "FAST cache is not gitignored"

    adr = CANON.parent / "docs" / "decisions"
    record = adr / "0006-verification-tiers.md"
    assert record.is_file() and "FAST" in read(record)
    assert "0006-verification-tiers.md" in read(adr / "README.md"), "ADR index lacks 0006"


def test_creative_direction_and_capability_discovery() -> None:
    """The idea-to-project loop stays a router, and CLI Hub stays optional."""
    skill = CANON / "creative-direction" / "SKILL.md"
    body = read(skill)
    words = len(body.split())
    assert 45 <= words <= 500, f"creative-direction body is {words} words"
    # 2026-12-02: big creative builds confirm direction once (preview or choices), about craft only,
    # carrying the brief exactly - never a content check and never a silent edit.
    aio_text = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md")
    for text in (" ".join(aio_text.split()), " ".join(body.split())):
        assert ("2-4 concrete choices" in text and "never whether" in text and "explicit content included" in text), (
            "the direction check lost its choices, craft-only or brief-intact rule")
    for needle in ("Vision Contract", "feature ledger", "Vertical slice", "Autonomy boundary"):
        assert needle.lower() in body.lower(), f"creative-direction lacks {needle}"
    assert (skill.parent / "templates" / "vision-contract.md").is_file()

    routing = read(CANON / "capability-profiles" / "references" / "capability-routing.md")
    assert "Default order, not a law" in routing
    for step in ("native API", "CLI harness", "specialized MCP", "Browser tools", "Computer use"):
        assert step in routing, f"capability order lost {step}"
    assert "cli-hub" in routing and "tool-discovery" in routing

    discovery = read(CANON / "tool-discovery" / "SKILL.md")
    assert "Host capability inventory" in discovery and "CLI Hub" in discovery
    assert "never recursive whole-drive" in discovery, "discovery is unbounded again"

    evaluations = read(ROOT / "docs" / "TOOL-EVALUATIONS.md")
    assert "detected, not vendored" in evaluations, "CLI-Anything decision is not recorded"
    assert "0.4.1" in evaluations, "the local CLI Hub version was not verified"

    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "cli-anything" not in installer.lower(), "the installer adds a CLI-Anything dependency"

    intel = read(CANON / "project-intel" / "SKILL.md")
    assert "creative-direction" in intel, "project-intel does not hand off creative direction"


def test_compression_caps_reach_existing_profiles() -> None:
    """The starter's absolute caps are not masked by Hermes' disabled defaults."""
    installer = read(ROOT / "TOOLS" / "Install-Provider-Starter-Settings.ps1")
    assert "upstream disabled default" in installer
    for key in ("compression.threshold_tokens", "compression.proactive_prune_tokens"):
        assert key in installer, f"installer does not reclaim {key}"
    docs = read(ROOT / "docs" / "HERMES-MODELS.md")
    assert "2026-12-14" in docs and "$0.048" in docs and "$0.00096" in docs, (
        "compression cost illustration is not dated against the shipped model's catalog rates")


def test_installed_state_doctor_checks_the_reverse_owner() -> None:
    """A catalog/install-state row is not proof the Reverse owner is ready."""
    script = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    for needle in ("reverse_this=$reverseHealth", "Reverse THIS! owner readiness failed",
                   "owner pointer is missing", "owner doctor failed",
                   "REA 6.8.0 is not compatible with Ghidra 12.2"):
        assert needle in script, f"installed-state doctor lost {needle}"


def test_companion_registry_uses_the_published_owner_contracts() -> None:
    """The registry cannot point at a different asset or entrypoint than the owners ship."""
    registry = json.loads(read(ROOT / "BUNDLED-TOOLS" / "COMPANIONS.json"))["companions"]
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))["components"]
    reverse = next(c for c in catalog if c["id"] == "reverse-this")
    assert registry["reverse-this"]["install"]["asset"] == reverse["asset_template"].replace("{version}", "*")
    assert registry["reverse-this"]["install"]["entrypoint"] == "Install-Modkit.ps1"
    assert registry["reverse-this"]["update"]["entrypoint"] == "Update-ReverseThis.ps1"
    assert registry["reverse-this"]["pointer"] == "%LOCALAPPDATA%\\ReverseThis\\kit.json"
    skyrim = next(c for c in catalog if c["id"] == "skyrim-forge")
    assert registry["skyrim-forge"]["install"]["asset"] == skyrim["asset_template"].replace("{version}", "*")


def test_reverse_missing_owner_is_not_reported_as_success() -> None:
    """A stale owner pointer cannot fall through to owner-managed success."""
    script = read(ROOT / "TOOLS" / "Install-ReverseThis.ps1")
    assert "skipped, nothing replaced" not in script
    assert "no verified owner could be recovered" in script
    assert "exit 2" in script
    assert "Ambiguous Reverse THIS! owner candidates" in script
    assert "Test-ReverseOwnerState" in script


def test_partial_reverse_run_degrades_instead_of_aborting() -> None:
    """Some failed Reverse THIS! tool updates (an unanswered UAC prompt) warn; they do not abort the install."""
    script = read(ROOT / "TOOLS" / "Install-ReverseThis.ps1")
    assert "sandbox\\last-run.json" in script, "only the owner's own run result may prove a partial run"
    assert "LastWriteTimeUtc -ge $ownerStarted" in script, "a stale last-run.json from an earlier run must not count"
    assert "-not @($lastRun.ok).Count -or -not @($lastRun.failed).Count" in script, "a run with no successes stays fatal"
    doctor = script.index("Reverse THIS! doctor failed.")
    assert script.index("$script:ReverseExit=3") > doctor, "degraded is reported only after the owner doctor passed"
    assert "throw 'Reverse THIS! tool update failed.'" in script, "an unproven failure is still fatal"
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "$reverseExit -ne 0 -and $reverseExit -ne 3" in installer
    assert "degraded = 'some tool updates failed" in installer


def test_reverse_kit_is_adopted_after_a_move() -> None:
    """A moved Reverse THIS! kit is found in the tool roots, not re-installed."""
    script = read(ROOT / "TOOLS" / "Install-ReverseThis.ps1")
    assert "Find-ReverseOwnerKit" in script and "Save-ReverseOwnerReceipt" in script
    assert "Adopted moved Reverse THIS! kit" in script
    assert "-Recurse -Depth 3" in script, "kit discovery must stay bounded"
    assert "UABS_TOOL_ROOTS" in script


def test_pre_tool_hooks_leave_before_their_imports() -> None:
    """A gate spawned for every shell call must not load its modules to learn it has nothing to do."""
    for name in ("completeness_gate.py", "assumption_gate.py", "rtk_safe_hook.py", "hermes_gateway_guard.py"):
        text = read(ROOT / "TOOLS" / "hooks" / name)
        prefilter = text.index("os._exit(0)")
        assert "_NEEDLES = (" in text[:prefilter], name + " has no prefilter needles"
        assert "_has_unicode_escape(_scope)" in text[:prefilter], name + " could skip an escaped needle"
        assert text.index("import json") > prefilter, name + " imports before the prefilter can leave"
        assert '"--selftest" not in sys.argv[1:]' in text[:prefilter], name + " prefilter would swallow its own self-test"


def test_pre_tool_gates_share_one_process() -> None:
    """Four PreToolUse registrations were four Python starts per shell call; each could fail alone."""
    hooks = ROOT / "TOOLS" / "hooks"
    dispatcher = read(hooks / "pre_tool_hook.py")
    prefilter = dispatcher.index("os._exit(0)")
    assert dispatcher.index("import json") > prefilter, "the dispatcher imports before its prefilter can leave"
    assert "subprocess" not in dispatcher, "the dispatcher must run the gates in-process"
    for name in ("completeness_gate", "assumption_gate", "rtk_safe_hook", "hermes_gateway_guard"):
        assert '"%s": (' % name in dispatcher, name + " is not run by the dispatcher"
        assert "def answer_pre(" in read(hooks / (name + ".py")), name + " lost its in-process entry"
    wiring = ps_code(ROOT / "TOOLS" / "Install-Completeness-Gate.ps1")
    block = wiring.split("function New-HookBlock", 1)[1].split("\nif ($Uninstall)", 1)[0]
    assert "$dispatcher.Name" in block and "--pre'" in block and "$g.Matcher" not in block, (
        "PreToolUse is again registered once per gate")
    assert "foreach ($gate in @($gates) + @($dispatcher) + @($postHook) + @($retiredHooks))" in wiring, (
        "an upgrade can no longer recognise the old per-gate entries, the dispatcher and retired hooks as bundle-owned")
    assert "'--stop-only'" in wiring and "--stop-only" in read(hooks / "hermes_wire.py"), (
        "Hermes keeps its per-gate pre_tool_call entries next to the dispatcher")
    template = json.loads(read(hooks / "ultimate-bundle.json"))
    commands = [h["command"] for g in template["hooks"]["PreToolUse"] for h in g["hooks"]]
    assert commands == ['<PYTHON> "<HOOKS>/pre_tool_hook.py" --pre'], commands
    post = [h["command"] for g in template["hooks"]["PostToolUse"] for h in g["hooks"]]
    assert post == ['<PYTHON> "<HOOKS>/post_tool_hook.py" --post'], post
    assert "PostToolUse = $post" in block and "'PreToolUse','PostToolUse','Stop'" in wiring, (
        "the post-tool hook is no longer wired or no longer recognised on upgrade/uninstall")
    # The line-ending guard is retired (.gitattributes gives endings to git): an
    # install removes its provider entries and its installed copy.
    assert not (hooks / "eol_guard.py").exists(), "the retired line-ending guard ships again"
    assert "$retiredHooks = @(@{ Name = 'eol_guard.py' })" in wiring, "an upgrade no longer removes eol_guard.py"
    post_run = subprocess.run([sys.executable, str(hooks / "post_tool_hook.py"), "--selftest"],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    assert post_run.returncode == 0 and post_run.stdout.strip().endswith("PASS"), post_run.stdout + post_run.stderr
    result = subprocess.run([sys.executable, str(hooks / "pre_tool_hook.py"), "--selftest"],
                            cwd=str(ROOT), capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and result.stdout.strip().endswith("PASS"), result.stdout + result.stderr


def test_retired_codex_hook_plugin_stays_removed() -> None:
    """The bundle wires no executable gate into Codex, so it ships no plugin copy of one to drift."""
    assert not (ROOT / "TOOLS" / "hooks" / "plugin").exists(), "the unused hook plugin copy is back"
    assert "$pluginSrc" not in read(ROOT / "TOOLS" / "Install-Completeness-Gate.ps1")


def test_doctor_keeps_its_result_lists_appendable() -> None:
    """`$list += x` turns a generic list into a fixed array; the next Warn/Err then aborts the doctor."""
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert not re.search(r"\$(warnings|errors)\s*\+=", doctor), "the doctor converts its result list into an array"
    assert "$report['stale_graph_roots']" in doctor and "$report['dead_path_entries']" in doctor, (
        "moved code-graph roots or dead PATH entries are no longer reported")
    assert "graph_roots.py" in doctor


def test_remote_installer_rolls_back_only_what_it_replaced() -> None:
    """Reusing the current copy defines no rollback folder; the failure path must not read one."""
    remote = read(ROOT / "INSTALL-REMOTE.ps1")
    assert remote.index("$previous = $null") < remote.index("# ---------- 3. Download"), (
        "the rollback folder is undefined when the stable copy is reused")
    assert "if ($previous -and (Test-Path -LiteralPath $previous)" in remote


def test_companion_registry_separates_source_from_runtime() -> None:
    """A checkout beside its installed runtime is one owner, and the registry still runs nothing."""
    registry = read(ROOT / "TOOLS" / "companion_registry.py")
    assert '"source_path"' in registry and "def _pick(candidates):" in registry
    assert "def doctor_command(entry, owner_root):" in registry, "the doctor is no longer offered as argv"
    for forbidden in ("subprocess", "os.system"):
        assert forbidden not in registry, "the companion registry must not execute commands"


def test_forge_standard_is_a_reference_not_another_skill() -> None:
    """The bar for a forge loads on demand; it does not spend every provider's skill index."""
    skill = ROOT / "_CANONICAL-SKILLS" / "ai-tooling-stack"
    standard = read(skill / "references" / "forge-standard.md")
    for required in ("doctor", "Evidence, in separate tiers", "identical bytes", "Quick audit"):
        assert required in standard, "forge standard lost: " + required
    assert "references/forge-standard.md" in read(skill / "SKILL.md")
    assert not (ROOT / "_CANONICAL-SKILLS" / "forge-authoring").exists()


def main() -> int:
    # A failed gate must report Unicode paths on legacy Windows consoles too.
    sys.stdout.reconfigure(errors="backslashreplace")
    tests = [
        test_release_runner_reports_unicode_failures,
        test_skill_audit_survives_unicode_console_paths,
        test_task_recipes_resolve_only_shipped_capabilities,
        test_compression_retirement_preserves_custom_preferences,
        test_current_documentation_links_and_upstream_coverage,
        test_deferred_hermes_profile_pins_warn_instead_of_failing,
        test_manifest_gate_fails_on_new_untracked_files,
        test_staged_manifest_verifies_commit_bytes,
        test_ci_runs_every_pack_gate_section_once_per_push,
        test_claude_subagent_tiers_match_model_to_work,
        test_provider_helper_agents_use_documented_fields_only,
        test_agent_route_hook_warns_and_spawn_audit_counts,
        test_pack_guidance_stays_out_of_always_on_instructions,
        test_capped_instruction_file_keeps_profile_apart,
        test_bundle_windows_keep_their_own_title,
        test_tuning_conventions_persist,
        test_context_hygiene_no_repeated_rules_and_dedupe_kept,
        test_local_post_install_hook_is_optional_and_cannot_fail_install,
        # v7.9.8 -- the starter template is not a place to register MCP servers,
        # and the routing decision has to be measurable.
        test_starter_templates_declare_no_mcp_servers,
        test_no_unpinned_package_in_live_templates,
        test_retired_github_package_cannot_become_live_config,
        test_hermes_readme_matches_the_shipped_starter,
        test_hermes_starter_declares_the_catalog_schema,
        test_starter_installer_refuses_the_shape_not_the_symptoms,
        test_capability_routing_owns_tool_selection,
        test_every_version_gate_accepts_the_shipped_version,
        test_capability_claims_match_the_measured_record,
        test_optional_key_server_is_not_registered_for_a_sliver_of_itself,
        test_full_default_owns_optional_servers_and_coreonly_opts_out,
        test_schema_cost_is_measurable_not_just_asserted,
        test_codex_scope_and_schema_claims_match_native_support,
        test_no_skill_restates_the_pack_version,
        test_skills,
        test_all_descriptions_under_budget,
        test_specialist_packs_auto_detect_for_one_click_install,
        test_mod_presentation_and_workspace_repair_are_wired,
        test_discovery_checks_owner_companions,
        test_documented_skill_counts,
        test_bootstrap,
        test_release_checklist_exact_sha_contract,
        test_github_flags_are_queried_after_push,
        test_provider_bootstrap_contract,
        test_gate_and_remote_fail_closed,
        test_hermes_cost_contract,
        test_one_click_install_touches_only_installed_providers,
        test_claude_mem_is_opt_in,
        test_hermes_tool_budget_is_data_and_internally_consistent,
        test_tool_budget_is_applied_without_overwriting_a_user_choice,
        test_retired_skills_are_declared_and_cannot_delete_a_live_skill,
        test_state_md_opens_with_current_state_and_no_dead_status,
        test_state_header_cannot_drift_from_the_release,
        test_bash_sees_the_same_tool_names_as_windows_shells,
        test_public_model_docs_match_the_effective_starter_default,
        test_retired_skill_deletion_requires_an_ownership_receipt,
        test_cleanup_is_dry_run_by_default_and_scoped_to_pack_files,
        test_tool_routing_stays_scoped_and_preserves_evidence_boundaries,
        # v8.4.0 -- entry COUNT is the scarce resource in a skills index.
        test_skill_index_entry_count_stays_inside_the_measured_budget,
        test_new_skill_descriptions_are_front_loaded,
        test_megapack_consolidation_kept_every_game,
        test_absorbed_skills_are_declared_and_exclude_live_ones,
        test_canonical_tree_carries_no_maintainer_identity,
        test_doctor_counts_every_skill_root_and_never_interpolates,
        # v8.5.0 -- a cloned Hermes profile drifts and nothing re-converged it.
        test_hermes_starter_uses_planner_worker_pair,
        test_hermes_routing_fingerprint_migration,
        test_hermes_starter_carries_no_machine_state,
        test_hermes_profile_prefs_converge_without_clobbering_user_choice,
        test_readme_model_guidance_matches_the_shipped_config,
        test_public_copy_is_version_proof,
        test_impeccable_hold_records_a_real_engine_audit,
        test_maintenance_catalog_targets_remain_scoped,
        test_review_regressions_fail_closed,
        test_antigravity_is_a_first_class_provider,
        test_provider_bootstrap_never_inherits_a_stale_exit_code,
        # v8.17.0 -- an external tool install must be version-aware, not parked.
        test_external_tool_installs_are_version_aware,
        test_every_defined_contract_is_actually_run,
        test_hermes_native_profile_migration_contract,
        test_same_version_forge_hotfix_refreshes_shipped_content,
        test_forge_tracks_its_latest_release_and_is_complete,
        test_reverse_latest_release_keeps_the_interface_the_bundle_calls,
            test_offline_manifest_complete,
        test_capability_profiles_are_not_registered_globally,
        test_project_scope_is_implemented_not_just_declared,
        test_upgrading_moves_a_globally_registered_profile,
        test_docs_do_not_contradict_the_profile_scope,
        test_no_shipped_config_carries_a_maintainer_path,
        test_generated_forge_reports_carry_no_private_user_path,
        test_bundle_stays_free_and_accountless,
        test_visual_verification_ships_its_own_falsifiable_check,
        test_always_on_core_is_three_servers_and_says_why,
        test_blender_is_pinned_and_discovered,
        test_profile_package_pins_follow_the_component_catalog,
        test_extras_never_overwrite_a_skill_the_bundle_vendors,
        test_mcp_config_writing_has_exactly_one_implementation,
        test_doctor_names_every_core_server_the_installer_registers,
        test_npx_pin_reaches_machines_that_already_have_the_entry,
        test_manifest_generator_excludes_developer_state,
        test_release_builder_contract,
        test_current_forge_docs_contract,
        test_ps51_utf8_reads_are_explicit,
        test_windows_ci_and_ps51_static_contract,
        test_batch_launchers_drop_incompatible_powershell_module_roots,
        test_pack_gate_does_not_write_persistent_environment,
        test_v8_active_surface_uses_versionless_names,
        test_hermes_mcp_registration_is_noninteractive_and_bounded,
        test_linux_helpers_keep_their_execute_bit,
        test_version_sources,
        test_forge_install_directory_is_never_version_stamped,
        test_forge_health_check_reads_fields_forge_emits,
        test_no_skill_documents_an_unshipped_product,
        test_no_hard_blocker_principle_is_shipped,
        test_manual_paste_is_present_and_pure_ascii,
        test_one_age_rule_and_no_conflicting_exclusions,
        test_no_age_adjudication_wording_ships_anywhere_live,
        test_no_skill_script_hardcodes_a_machine_path,
        test_every_v5_helper_called_actually_exists,
        test_provider_skill_sync_is_content_authoritative,
        test_codex_plugins_use_the_official_lifecycle,
        test_hermes_legacy_openrouter_extra_is_migrated_without_replacing_config,
        test_hermes_stale_session_provider_migration,
        test_hermes_openrouter_picker_uses_the_live_tool_catalog,
        test_hermes_receives_the_combined_soul_and_aio_contract,
        test_a_profile_scoped_hermes_home_resolves_to_the_real_home,
        test_preamble_has_stable_ownership_boundaries,
        test_wired_preamble_prefix_is_stable,
        test_write_refusal_rule_ships_to_every_provider,
        test_recommended_engine_pack_is_pinned_and_attributed,
        test_asset_forge_is_a_detected_owner,
        test_skills_git_survives_an_upstream_folder_move,
        test_obsidian_component_names_no_folder_nothing_creates_and_loads_once,
        test_obsidian_skills_is_opt_in_and_old_marketplace_is_retired,
        test_partial_reverse_run_degrades_instead_of_aborting,
        test_pre_tool_hooks_leave_before_their_imports,
        test_pre_tool_gates_share_one_process,
        test_retired_codex_hook_plugin_stays_removed,
        test_doctor_keeps_its_result_lists_appendable,
        test_remote_installer_rolls_back_only_what_it_replaced,
        test_companion_registry_separates_source_from_runtime,
        test_forge_standard_is_a_reference_not_another_skill,
        test_free_model_routing_stays_off,
        test_bundle_forge_install_has_single_skill_writer,
        test_forge_skill_has_one_canonical_source,
        test_forge_install_checked_commands_are_quiet_but_diagnostic,
        test_local_launcher_failure_is_persistent_and_diagnosable,
        test_hermes_forge_probe_bypasses_cli_startup_and_hook_prompts,
        test_double_click_launcher_keeps_success_visible,
        test_grok_forge_wiring_does_not_warn_before_bundled_forge_install,
        test_aio_prompt_cache_ci_and_game_profile_contract,
        test_tool_gate_contract,
        # v8.6.0 -- local inference, free web search, and shell-output compression.
        test_root_changelog_stays_small_and_points_at_its_archive,
        test_no_shipped_text_file_carries_a_stray_control_character,
        test_local_model_ops_carries_what_actually_blocks_a_local_run,
        test_rtk_catalog_entry_keeps_its_windows_caveat,
        test_rtk_safe_hook_is_default_narrow_and_self_testing,
        test_migrator_converges_plugins_additively_and_proves_the_payload,
        test_doctor_reports_unreachable_plugins_and_unconsented_hooks,
        test_readme_does_not_promise_a_web_backend_the_pack_never_installs,
        # v8.6.2 -- the Codex skills index, counted instead of inferred.
        test_codex_index_is_measured_not_inferred_from_the_plugin_cache,
        test_codex_plugin_detection_survives_one_broken_marketplace,
        test_subset_install_keeps_the_other_providers_native_plugin_records,
        # v8.6.2 -- boot-time autostarts, reported but never ours to delete.
        test_dead_autostarts_are_reported_and_never_deleted,
        # v8.6.7 -- Codex ships skills of its own; adopting one by the same
        # name indexed it twice on Codex alone.
        test_codex_builtin_skills_are_discovered_not_hardcoded,
        test_build_proof_runs_its_batch_file_by_relative_path,
        # v8.6.9 -- a correct preset over four unloadable saved model configs.
        test_lmstudio_optimizer_writes_the_settings_that_actually_fit,
        # v8.6.11 -- the same three bytes that broke START-HERE.bat twice.
        test_no_shipped_json_carries_a_byte_order_mark,
        test_rtk_is_documented_as_a_git_tool_not_a_general_filter,
        # v8.6.12 -- instructions outliving the tools they name.
        test_doctor_reports_hooks_that_steer_at_unregistered_mcps,
        test_doctor_reports_pack_tools_shadowed_by_another_copy,
        test_retired_marketplaces_are_unregistered_not_just_undeployed,
        test_always_on_mcp_pins_come_from_the_catalog,
        test_manifest_covers_every_tracked_file,
        test_a_running_mcp_binary_cannot_fail_the_whole_install,
        test_an_unenabled_profile_is_never_reported_as_a_missing_tool,
        test_every_provider_installs_from_the_canonical_tree,
        test_profile_detection_sees_a_workspace_of_projects,
        test_a_machine_controlling_server_is_never_swept_by_calling_its_tools,
        test_desktop_control_can_never_be_switched_on_by_detection,
        test_the_schema_cost_tool_does_not_send_a_byte_order_mark,
        test_mcp_proofs_do_not_require_a_python_path_alias,
        test_versioned_online_tools_pin_the_same_version_offline,
        test_github_auth_guidance_matches_the_official_oauth_binary,
        test_fresh_codex_home_exists_before_instruction_copy,
        test_profile_repair_and_frontend_detection_are_default,
        test_new_creative_skills_are_pinned_and_single_writer,
        test_skill_discovery_is_search_only,
        test_outdated_hermes_npm_duplicates_are_removed_only_after_current_install,
        test_global_scope_guard_is_safe_and_wired,
        test_history_backup_never_deletes_and_retention_is_raised,
        test_claude_starter_keeps_skill_descriptions_listed,
        test_local_security_boundaries_stay_hardened,
        test_catalog_freshness_auditor_self_checks,
        test_catalog_install_specs_pin_the_declared_version,
        test_antigravity_plugin_skills_are_not_also_copied,
        test_parked_ponytail_is_not_copied_only_to_be_parked_again,
        test_release_assets_are_digest_checked_before_cache_reuse,
        test_installed_state_doctor_keeps_provider_probes_local,
        test_public_skyrim_workflow_requires_product_and_presentation_quality,
        test_portable_skill_routing_does_not_require_superpowers_prefix,
        test_toolbox_wheel_is_the_shipped_source,
        test_game_mashup_passthrough_knowledge_is_wired_and_private,
        test_game_production_quality_is_universal_and_lean,
        test_verification_tiers_and_tooling_decisions,
        test_creative_direction_and_capability_discovery,
        test_compression_caps_reach_existing_profiles,
        test_installed_state_doctor_checks_the_reverse_owner,
        test_companion_registry_uses_the_published_owner_contracts,
        test_reverse_missing_owner_is_not_reported_as_success,
        test_reverse_kit_is_adopted_after_a_move,
        test_release_workflow_publishes_only_a_green_untagged_main_sha,
        test_free_game_probe_contract,
        test_install_prompt_scope_backups_and_shared_asset_convention,
        test_unreal_builtin_mcp_profile_and_assetforge_routes,
        test_git_owns_line_endings,
    ]
    failed = []
    skipped = []
    for fn in tests:
        try:
            fn()
            print("PASS", fn.__name__)
        except unittest.SkipTest as exc:
            skipped.append(fn.__name__)
            print('SKIP %s: %s' % (fn.__name__, exc))
        except Exception as exc:
            failed.append((fn.__name__, exc))
            print("FAIL", fn.__name__, "-", exc)
    print("\n%d passed, %d failed" % (len(tests) - len(failed) - len(skipped), len(failed)))
    if skipped: print('%d owner-content checks skipped (Core has no Forge archive)' % len(skipped))
    return 1 if failed else 0


def test_capability_profiles_are_not_registered_globally() -> None:
    """The whole point of the profile catalog.

    MCP tool schemas are in context on every turn of every session, so a
    globally registered server is a permanent cost paid by every unrelated task.
    A profile server that leaked into the always-on list would be exactly the
    regression this release exists to avoid -- and it would be invisible, since
    both lists are just names in different files.
    """
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    reasoning = read(ROOT / "TOOLS" / "Add-Reasoning-MCPs.ps1")

    profile_servers = [s for p in profiles["profiles"] for s in p["servers"]]
    assert profile_servers, "PROFILES.json declares no servers"

    # The half this test used to miss. "Not in the always-on list" is one way to
    # avoid a global registration; declaring scope "global" and being written
    # into every provider's machine-wide config the moment the profile is
    # enabled is the other, and that is what 7.9.5 shipped -- under a `why`
    # paragraph in this same file explaining why it must not.
    for prof in profiles["profiles"]:
        if prof.get("scope") == "global":
            # One profile is allowed to be machine-wide, on terms that make it
            # impossible to enable by accident: `reasoning` is a way of thinking
            # rather than a property of a project, so a project scope would be
            # meaningless. It must declare NO detection markers, so -Auto can
            # never turn it on, and it must say why it costs what it costs.
            detect = prof.get("detect") or {}
            assert not detect.get("files") and not detect.get("globs"), (
                f"profile {prof['id']} is machine-wide AND auto-detected. "
                "That combination registers a server on every session from a "
                "marker in one project."
            )
            assert prof.get("why"), f"global profile {prof['id']} does not justify itself"
            continue
        assert prof.get("scope") == "project", (
            f"profile {prof['id']} is not project-scoped: {prof.get('scope')!r}. "
            "A capability server useful in every project belongs in the always-on "
            "core, not here."
        )
        for server in prof["servers"]:
            assert server.get("scope", "project") == "project", (
                f"{prof['id']}/{server['id']} widens its profile's scope to "
                f"{server.get('scope')!r}"
            )

    for server in profile_servers:
        assert f"id      = '{server['id']}'" not in reasoning, (
            f"{server['id']} is a profile server but is also wired globally"
        )
        # An unpinned npx server can change its tool surface mid-session, and
        # npx will happily reuse a broken cache.
        for arg in server.get("args") or []:
            assert not arg.endswith("@latest"), f"{server['id']} pins @latest: {arg}"
        if server.get("url"):
            # Editor-side HTTP server: the application owns the endpoint, so it
            # must carry no stdio command and must gate on its host application.
            assert not server.get("command") and not server.get("args"), (
                f"{server['id']} declares url together with a command")
            assert server.get("transport") in ("streamable-http", "sse"), (
                f"{server['id']} url server lacks a streamable HTTP/SSE transport")
            assert server.get("requires"), (
                f"{server['id']} HTTP server does not gate on its host application")
            continue
        if server["command"] == "npx":
            pkg = next((a for a in server["args"] if not a.startswith("-")), None)
            assert pkg and re.search(r"@[0-9]", pkg), (
                f"{server['id']} npx package is not version-pinned: {pkg}"
            )
            # Without -y, npx blocks on an install prompt for a package that is
            # not cached, and the server never answers initialize. Observed live
            # on Codex with @playwright/mcp@latest.
            assert "-y" in server["args"], f"{server['id']} runs npx without -y"

    # Sweep, do not enumerate. The same two rules apply to every npx server the
    # catalog declares, and CATALOG.json shipped playwright-mcp with no -y while
    # this test only looked at the new profile entries.
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    for comp in catalog["components"]:
        if comp.get("npx_command") != "npx":
            continue
        args = comp.get("npx_args") or []
        assert "-y" in args, f"{comp['id']} runs npx without -y: {args}"
        pkg = next((a for a in args if not a.startswith("-")), None)
        assert pkg and re.search(r"@[0-9]", pkg), (
            f"{comp['id']} npx package is not version-pinned: {pkg}"
        )
        assert not pkg.endswith("@latest"), f"{comp['id']} pins @latest"

    ids = [s["id"] for s in profile_servers]
    assert len(ids) == len(set(ids)), f"duplicate profile server ids: {ids}"

    # A capability declined on purpose is a decision; one declined silently is a
    # gap nobody knows about.
    for entry in profiles.get("evaluated_not_shipped", []):
        assert entry.get("reason"), f"{entry.get('id')} was excluded with no reason"

    # The renamed profile. code-deep held one server and promised depth.
    ids = [p["id"] for p in profiles["profiles"]]
    assert "code-intel" in ids, "the code-intel profile is missing"
    assert "code-deep" not in ids, "the old profile id is still declared"

    # Serena has to be told which project, and told it in the form that can be
    # true where the entry lands: an absolute path for a registration written
    # for one project, and --project-from-cwd for a machine-wide one, since one
    # baked path would activate that project in every unrelated session.
    serena = next(s for s in profile_servers if s["id"] == "serena")
    assert serena.get("project_args") == ["--project", "{project}"], (
        f"Serena is not told its project: {serena.get('project_args')!r}"
    )
    assert serena.get("global_args") == ["--project-from-cwd"], (
        f"a machine-wide Serena would bake one project path: {serena.get('global_args')!r}"
    )


def test_project_scope_is_implemented_not_just_declared() -> None:
    """A scope field nothing reads is worse than no scope field.

    7.9.5 carried one -- `Get-UabsProfileScope` existed and the only thing the
    writer did with the answer was swap Claude's config path. Every other
    provider got the machine-wide file whatever the field said, which is how
    "project-scoped" came to mean "global, with a comment".
    """
    writer = read(ROOT / "TOOLS" / "UABS-Mcp-Write.ps1")
    front = read(ROOT / "TOOLS" / "Set-McpProfile.ps1")

    for func in ("Get-UabsProviderProjectTarget", "Get-UabsProviderNoProjectScope",
                 "Get-UabsJsonScopeContainer", "Test-UabsServerIsProjectBound",
                 "Test-UabsServerDeclared"):
        assert f"function {func}" in writer, f"{func} missing from the shared writer"

    assert "Get-UabsProviderProjectTarget" in front, (
        "the profile router does not ask where a provider keeps project-scoped servers"
    )
    # Claude Code's own local scope, not the project's .mcp.json: no file in the
    # user's repository and no trust prompt.
    assert "ProjectKey" in writer and "projects" in writer, (
        "the JSON writer cannot address a project-scoped section"
    )
    # A provider that cannot be scoped must be skipped with a reason, never
    # written machine-wide behind a comment claiming otherwise.
    assert "not written: {1}" in front, (
        "a provider without project scope is skipped without saying why"
    )

    # Test-Path raises "Cannot find drive" for a path on an unmounted drive
    # rather than answering False, and every script here runs with
    # $ErrorActionPreference = 'Stop'. The tools on the development machine live
    # on S: and its projects on Z:; neither is guaranteed to be mounted.
    assert "function Test-UabsPath" in writer, "paths are tested without a guard for an unmounted drive"
    for rel in ("TOOLS/UABS-Mcp-Write.ps1", "TOOLS/Set-McpProfile.ps1", "TOOLS/Test-McpHandshake.ps1"):
        body = read(ROOT / rel)
        for i, line in enumerate(body.splitlines(), 1):
            if "Test-Path -LiteralPath" in line and "-ErrorAction SilentlyContinue" not in line:
                raise AssertionError(f"{rel}:{i} tests a path without the unmounted-drive guard: {line.strip()}")

    # Join-Path asks the provider to resolve the drive, so it raises the same
    # error for a base that is not mounted -- in a function whose whole job is
    # string concatenation.
    assert "function Join-UabsPath" in writer, "paths are joined without the unmounted-drive guard"
    for rel in ("TOOLS/UABS-Mcp-Write.ps1", "TOOLS/Set-McpProfile.ps1", "TOOLS/Test-McpHandshake.ps1"):
        body = read(ROOT / rel)
        for i, line in enumerate(body.splitlines(), 1):
            if "Join-Path " not in line or line.lstrip().startswith("#"):
                continue
            # The one legitimate use: sourcing the file the helper lives in.
            if "UABS-Mcp-Write.ps1" in line:
                continue
            raise AssertionError(f"{rel}:{i} joins a path without the unmounted-drive guard: {line.strip()}")

    # A diagnostic that reads only the machine-wide config cannot see the
    # servers this release moved, and reports a cost no real session pays.
    probe = read(ROOT / "TOOLS" / "Test-McpHandshake.ps1")
    assert "[string]$Path," in probe, "the handshake probe cannot be pointed at a project"
    assert "Get-UabsProviderProjectTarget" in probe, (
        "the handshake probe does not read project-scoped servers"
    )

    # GetFolderPath returns the empty string for a folder that does not exist.
    # Join-Path on that throws and takes the run down inside a helper whose only
    # job is to answer "is Claude Desktop installed".
    assert "function Get-UabsAppDataRoot" in writer, (
        "AppData roots are resolved without a guard against an empty result"
    )

    # A native command writing to stderr is not a failure. `uv tool install`
    # prints "already installed" there and exits 0.
    assert "$ErrorActionPreference = 'Continue'" in front, (
        "the auto-install still treats a native command's stderr as fatal"
    )


def test_upgrading_moves_a_globally_registered_profile() -> None:
    """Renaming a profile in a state file does not un-register a server.

    A machine upgrading from 7.9.5 has Serena in the machine-wide config of
    every provider. Migration has to remove those entries and re-register for
    the project the state recorded; a state-only migration would leave the cost
    in place while the state file claimed the profile was project-scoped.
    """
    front = read(ROOT / "TOOLS" / "Set-McpProfile.ps1")
    assert "UabsProfileAliases" in front, "the old profile id no longer resolves"
    assert "'code-deep' = 'code-intel'" in front, "code-deep does not map to code-intel"
    assert "function Convert-UabsProfileState" in front, "there is no state migration"
    assert "function Invoke-UabsStaleGlobalMigration" in front, (
        "nothing removes the machine-wide registrations an earlier version wrote"
    )
    gate = read(ROOT / "TESTS" / "Test-McpProfiles.ps1")
    for needle in ("the upgrade drops the machine-wide Claude registration",
                   "an unrelated project has no Serena entry",
                   "a clean install leaves Serena unregistered machine-wide"):
        assert needle in gate, f"the profile gate does not prove: {needle}"


def test_docs_do_not_contradict_the_profile_scope() -> None:
    """7.9.5 shipped both halves of a contradiction in the same commit.

    CATALOG.json's Serena entry said "NOT registered globally". PROFILES.json
    gave every profile scope "global". Whichever a reader found first, the other
    was wrong. Assert the prose and the field agree.
    """
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    for prof in profiles["profiles"]:
        scope = prof.get("scope")
        assert scope in ("project", "global"), f"{prof['id']} declares scope {scope!r}"
        if scope == "global":
            # Allowed for `reasoning` alone, and only because it can never be
            # auto-enabled: no detection markers means -Auto cannot reach it.
            detect = prof.get("detect") or {}
            assert not detect.get("files") and not detect.get("globs")

    for comp in catalog["components"]:
        if not comp.get("profile"):
            continue
        assert comp.get("auto_register") is False, (
            f"{comp['id']} carries a profile and is still auto-registered"
        )
        note = comp.get("scope_note") or ""
        assert note, f"{comp['id']} carries a profile with no scope_note"

    declared = {p["id"] for p in profiles["profiles"]}
    profile_servers = {p["id"]: {s["id"] for s in p["servers"]} for p in profiles["profiles"]}
    for comp in catalog["components"]:
        if comp.get("profile"):
            assert comp["profile"] in declared, (
                f"{comp['id']} names profile {comp['profile']}, which PROFILES.json does not declare"
            )
            server_id = comp.get("server_id") or comp["id"]
            aliases = {server_id, re.sub(r"-mcp$", "", server_id)}
            assert aliases & profile_servers[comp["profile"]], (
                f"{comp['id']} says it belongs to {comp['profile']}, but server {server_id} is wired elsewhere"
            )

    skill = read(ROOT / "_CANONICAL-SKILLS" / "capability-profiles" / "SKILL.md")
    assert "code-intel" in skill, "the skill still teaches the old profile id as current"
    assert "Installed is not enabled" in skill, (
        "the skill does not distinguish an installed tool from a registered server"
    )


def test_doctor_names_every_core_server_the_installer_registers() -> None:
    """The doctor looks a catalog MCP up by `server_id`, else by its catalog id.

    8.53.8 reported `uabs-toolbox registered: none` on a machine where all six
    providers carried the toolbox, because the installer registers it as
    `toolbox`. Every server id the core writer registers must be the name the
    doctor searches for.
    """
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    names = {c.get("server_id") or c["id"] for c in catalog["components"] if c.get("mcp")}
    writer = read(ROOT / "TOOLS" / "Add-Reasoning-MCPs.ps1")
    registered = set(re.findall(r"(?m)^\s*id\s*=\s*'([^']+)'", writer))
    assert {"context7", "headroom", "toolbox"} <= registered, f"core writer ids changed: {sorted(registered)}"
    unknown = sorted(registered - names)
    assert not unknown, f"the doctor cannot find these registered servers (add server_id to CATALOG.json): {unknown}"


def test_mcp_config_writing_has_exactly_one_implementation() -> None:
    """Four providers, three config shapes, one writer.

    Every config bug this pack has shipped was a bug in one shape the other two
    did not have: a TOML matcher that stopped at the '[' inside `args = [...]`,
    a Hermes check that read `mcp list` output for a command string, a backslash
    escaped four times instead of two. Two scripts writing configs meant each
    one had to be found twice.
    """
    writer = ROOT / "TOOLS" / "UABS-Mcp-Write.ps1"
    assert writer.is_file(), "shared MCP writer missing"
    body = read(writer)
    for func in ("Add-UabsMcpJson", "Add-UabsMcpToml", "Add-UabsMcpHermes",
                 "Remove-UabsMcpJson", "Remove-UabsMcpToml", "Remove-UabsMcpHermes"):
        assert f"function {func}" in body, f"{func} missing from the shared writer"

    for rel in ("TOOLS/Add-Reasoning-MCPs.ps1", "TOOLS/Set-McpProfile.ps1"):
        text = read(ROOT / rel)
        assert "UABS-Mcp-Write.ps1" in text, f"{rel} does not dot-source the shared writer"
        assert "function Add-ToJsonMcp" not in text, f"{rel} kept a private JSON writer"

    # PowerShell unrolls a pipeline on `return`, so a one-argument server came
    # back as a bare string and was written as "args": "blender-mcp".
    assert "return ,@(" in body, "argument resolution can unroll a single-element array again"

    gate = ROOT / "TESTS" / "Test-McpProfiles.ps1"
    assert gate.is_file(), "TESTS/Test-McpProfiles.ps1 missing"
    assert "Test-McpProfiles.ps1" in read(ROOT / "TESTS" / "Test-Pack.ps1"), (
        "the MCP profile gate is not chained into the pack gate"
    )


def test_npx_pin_reaches_machines_that_already_have_the_entry() -> None:
    """A fix that cannot reach the machines that need it is not a fix.

    -SkipIfPresent compared only the command. Every npx server has the same
    command, so the comparison always matched and a drifted pin in the args
    survived every upgrade: v7.9.2 pinned Playwright to 0.0.79 and Codex was
    still running @playwright/mcp@latest with no -y, blocking npx on an install
    prompt so the server never answered initialize.
    """
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "$argNorm" in common, "Update-UabsGrokMcpBlock no longer normalises args for comparison"
    assert "args drifted, rewriting" in common, "a drifted pin is not rewritten or not reported"
    probe = ROOT / "TOOLS" / "Test-McpHandshake.ps1"
    assert probe.is_file(), "TOOLS/Test-McpHandshake.ps1 missing"
    probe_body = read(probe)
    assert "tools/list" in probe_body and "notifications/initialized" in probe_body, (
        "the handshake probe does not run a real MCP exchange"
    )
    # Codex writes its own entries as TOML literal strings; reading only basic
    # strings dropped two real servers from the first report.
    assert "Get-TomlString" in probe_body, "the probe cannot read TOML literal strings"
    assert "$psi.ArgumentList" not in probe_body, (
        "ProcessStartInfo.ArgumentList is .NET Core only; Windows PowerShell 5.1 cannot use it"
    )


def test_extras_never_overwrite_a_skill_the_bundle_vendors() -> None:
    """-WithExtras and the bundled-skill integrity check must not disagree.

    The canonical tree vendors code-review-skill, defuddle, json-canvas,
    obsidian-bases, obsidian-cli and obsidian-markdown. The `skills-git`
    components fetched the same skills from upstream and copied them over the
    top, so the final doctor -- which verifies every provider skill against what
    the bundle shipped -- reported six skills stale/modified on five providers
    and failed the install. Thirty errors, from a switch the installer documents
    and offers. Two writers, one directory: the same defect v7.9.2 fixed for the
    Forge skill, in a different place.
    """
    aio = read(ROOT / "INSTALL-AIO.ps1")
    assert "_CANONICAL-SKILLS" in aio, "the installer no longer knows what canonical owns"
    assert "$ownedByCanonical" in aio, "skills-git does not filter against the canonical tree"
    assert "already vendored by this pack, not overwritten" in aio, (
        "a skipped skill is not reported, so the skip is indistinguishable from a silent failure"
    )

    # The overlap has to be real, or the filter is aimed at nothing. These are
    # the skills both the catalog's skills-git components and the canonical tree
    # claim, confirmed by the doctor failing on exactly these six.
    canonical = {p.parent.name for p in CANON.glob("*/SKILL.md")}
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    git_components = [c for c in catalog["components"] if c.get("install") == "skills-git"]
    assert git_components, "no skills-git components left; this gate is aimed at nothing"
    for comp in git_components:
        folder = comp.get("skill_folder")
        if folder:
            assert folder in canonical or comp.get("skills_subdir"), (
                f"{comp['id']} installs {folder}, which canonical neither vendors nor sources"
            )


# --------------------------------------------------------------------------
# v7.9.8 -- the starter template is not a place to register MCP servers.
#
# Through 7.9.7 the Hermes starter carried five live servers and the pack gate
# passed. Because Install-Provider-Starter-Settings.ps1 copies the file whole
# onto a machine with no config.yaml, each was a fresh-install default that
# outranked the bundle's own decisions.
# --------------------------------------------------------------------------

STARTER_GLOB = "1-TAILORED-PROVIDER-TREES/*/COPY-TO-PROVIDER-HOME/*"


def _starter_templates():
    return sorted(ROOT.glob(STARTER_GLOB))


def config_code(path: Path) -> str:
    """A config template with its comments removed.

    Same reasoning as ps_code: the comment explaining why a package is banned
    names that package, and a gate that cannot tell code from commentary either
    fails on the explanation or forces the explanation to be deleted.
    """
    text = read(path)
    if path.suffix.lower() in (".json", ".md"):
        return text
    out = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith("//"):
            continue
        out.append(line)
    return "\n".join(out)


def test_starter_templates_declare_no_mcp_servers() -> None:
    shapes = {
        "YAML mcp_servers mapping": re.compile(r"(?m)^[ \t]*mcp_servers:[ \t]*\r?\n[ \t]+\S"),
        "TOML mcp_servers table": re.compile(r"(?m)^[ \t]*\[[ \t]*mcp[_.]servers\."),
        "JSON mcpServers object": re.compile(r'(?m)"mcpServers"[ \t]*:[ \t]*\{[ \t\r\n]*"'),
    }
    bad = []
    for p in _starter_templates():
        code = config_code(p)
        for label, rx in shapes.items():
            if rx.search(code):
                bad.append(f"{p.relative_to(ROOT).as_posix()} ({label})")
    assert not bad, (
        "starter templates declare live MCP servers; MCP is wired by the "
        "installer and Set-McpProfile from what is installed: " + ", ".join(bad)
    )


def test_no_unpinned_package_in_live_templates() -> None:
    """An unpinned server can change its tool surface mid-session.

    npx will also happily reuse a broken cache. The catalog pins everything it
    owns; 7.9.7's Hermes starter shipped @playwright/mcp@latest anyway.
    """
    bad = [
        p.relative_to(ROOT).as_posix()
        for p in _starter_templates()
        if "@latest" in config_code(p)
    ]
    assert not bad, "unpinned @latest package in a live provider template: " + ", ".join(bad)


def test_retired_github_package_cannot_become_live_config() -> None:
    """npm reports @modelcontextprotocol/server-github as no longer supported.

    v7.7.11 'fixed' it by pinning; the pin held and the package died anyway.
    The official server replaced it -- and 7.9.7 still shipped the dead one in
    the Hermes starter, where a fresh install would load it.
    """
    retired = "@modelcontextprotocol/server-github"
    bad = [
        p.relative_to(ROOT).as_posix()
        for p in _starter_templates()
        if retired in config_code(p)
    ]
    assert not bad, f"retired package {retired} in a live provider template: " + ", ".join(bad)
    for path in (
        ROOT / "TOOLS" / "MCP-CONFIG-EXAMPLES.toml.txt",
        CANON / "mcp-server-diagnostics" / "references" / "provider-cli-ops.md",
    ):
        assert retired not in read(path), f"retired GitHub npm server is still recommended by {path}"
    toolbelt = ps_code(ROOT / "TOOLS" / "Build-Toolbelt.ps1")
    assert "Test-UabsGrokInheritsClaudeMcp" in toolbelt, (
        "the toolbelt reports Claude MCPs as active in Grok even when the bundle disables that import"
    )


def test_hermes_readme_matches_the_shipped_starter() -> None:
    """Cross-source contract: docs that describe executable config must be true.

    The 7.9.7 Hermes README said 'Empty mcp_servers' while the starter shipped
    five, and said reasoning=high / max_turns=350 / 250K compression while the
    file said max / null / 120000. Four false claims, no test watching.
    """
    readme = read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Hermes" / "README.txt")
    cfg = read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Hermes" / "COPY-TO-PROVIDER-HOME" / "config.yaml")

    assert "mcp_servers: {}" in cfg, "the Hermes starter no longer has an empty mcp_servers"
    assert "mcp_servers: {}" in readme, "the Hermes README no longer states the empty mcp_servers"

    # Each claim in the README that names a config value must match the file.
    for key, value, section in (
        ("reasoning_effort", "high", "agent"),
        ("max_turns", "null", "agent"),
        ("threshold_tokens", "320000", "compression"),
    ):
        claim = f"{key}: {value}"
        block = re.search(rf"(?ms)^{section}:\n(.*?)(?=^[a-z_]+:|\Z)", cfg)
        assert block and re.search(rf"(?m)^  {key}: {value}\s*$", block.group(1)), claim
        documented = next((line for line in readme.splitlines() if line.startswith("- Main model:")), "") if section == "agent" else readme
        assert claim in documented, (
            f"Hermes README does not state the shipped {key} ({value}); "
            "a README that describes executable config has to track it"
        )


def test_hermes_starter_declares_the_catalog_schema() -> None:
    """The one shipped Hermes starter carries the schema version CATALOG.json pins."""
    a = read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Hermes" / "COPY-TO-PROVIDER-HOME" / "config.yaml")
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    schema = catalog.get("provider_config_schemas", {}).get("Hermes")
    assert schema and f"_config_version: {schema}" in a, (
        "the Hermes starter schema drifted from CATALOG.json; a fresh install "
        "would immediately need a runtime migration"
    )


def test_starter_installer_refuses_the_shape_not_the_symptoms() -> None:
    """The guard has to live in the installer, not only in this suite.

    A contract catches it in CI; the installer catches it on a user's machine
    when someone drops a live config into the folder.
    """
    code = ps_code(ROOT / "TOOLS" / "Install-Provider-Starter-Settings.ps1")
    assert "mcp_servers" in code and "mcpServers" in code, (
        "Install-Provider-Starter-Settings no longer refuses templates with live MCP entries"
    )
    assert "@latest" in code, "the starter installer no longer refuses unpinned packages"


def test_capability_routing_owns_tool_selection() -> None:
    """One skill owns 'do not rebuild an installed capability with a weaker script'.

    Added in 7.9.8 only after auditing capability-profiles, tool-discovery,
    ai-tooling-stack, research-verification, tool-output-awareness and
    assumption-audit. The nearest owner, capability-profiles, triggers on
    enabling servers -- a model about to write a crawler does not match that
    description, and description routing is how these skills load at all.
    """
    p = CANON / "capability-profiles" / "SKILL.md"
    assert p.is_file(), "capability-profiles skill is missing"
    text = read(CANON / "capability-profiles" / "references" / "capability-routing.md")
    lower = text.lower()

    for cue in ("crawler", "parser", "browser", "shell/python/node", "failed twice"):
        assert cue in read(p).split("---")[1].lower(), (
            f"capability-profiles description does not trigger on {cue!r}; "
            "it has to fire when an ad-hoc implementation is about to be written"
        )

    assert "hard part" in lower, "capability-routing lost its central question"
    assert "escalate" in lower, "capability-routing lost the escalation ladder"
    # The anti-dogma half matters as much as the routing half.
    assert "primitive" in lower and (
        "not a browser stack" in lower or "not code-intel" in lower
    ), "capability-routing does not say when the plain primitive wins"
    # The point is that the decision cites a REPRODUCIBLE source, not which one.
    # Naming a single tool made this fail when the skill switched to citing the
    # generated capability record -- a better source, not a missing one.
    cites = ("measure-mcpschemacost", "capability-records", "measure_mcp_capability",
             "36,321", "36,337")
    assert any(c in lower for c in cites), (
        "capability-routing states a routing decision without naming the measurement "
        "behind it (expected one of: %s)" % ", ".join(cites)
    )


def test_every_version_gate_accepts_the_shipped_version() -> None:
    """A version format is agreed by every gate that reads it, or by none.

    v7.9.8.5 was the first four-part version. check_versions.py and
    test_version_sources were widened for it; TOOLS/Test-Installed-State.ps1 was
    not, so the installed-state doctor failed the release that shipped it -- on
    a correct tree, after a clean install. Three gates, two of them updated.

    This asserts the actual VERSION.txt satisfies every gate's own pattern,
    whatever shape a future release picks.
    """
    bare = BARE
    assert json.loads(read(ROOT / "VALIDATION.json"))["release_tag"] == "v" + bare
    # 1. The doctor's PowerShell guard.
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    m = re.search(r"if \(\$packBare -notmatch '([^']+)'\)", doctor)
    assert m, "the doctor no longer validates VERSION.txt at all"
    pattern = m.group(1).replace(r"\d", "[0-9]")
    assert re.match(pattern, bare), (
        f"the installed-state doctor rejects the shipped version {bare!r} "
        f"(pattern {m.group(1)!r}) -- it would fail a correct install"
    )
    # 2. The CI version checker -- run it, rather than pattern-match its source.
    #    The first version of this collected regexes with findall, never used
    #    them, and asserted a hardcoded pattern against BARE. Narrowing
    #    check_versions.py back to three parts made the findall return nothing,
    #    the loop body never ran, and the test passed: it failed open on the one
    #    regression it existed to catch.
    checker = ROOT / ".github" / "scripts" / "check_versions.py"
    assert checker.is_file(), "the CI version checker is missing"
    proc = subprocess.run([sys.executable, str(checker)], capture_output=True,
                          text=True, cwd=str(ROOT))
    assert proc.returncode == 0, (
        "check_versions.py rejects the shipped version %s:\n%s"
        % (bare, (proc.stdout + proc.stderr)[-600:])
    )
    # 3. Nothing may re-introduce a hard three-part assertion on the version.
    #    Matched as executable code, not as text: the first cut of this check
    #    searched for the literal and found its own guard string.
    contracts = read(Path(__file__))
    reintroduced = re.search(r"^\s*assert\s+BARE\.count\(", contracts, re.M)
    assert not reintroduced, (
        "a strict three-part version assertion is back; four-part releases exist"
    )


def test_capability_claims_match_the_measured_record() -> None:
    """A keyless claim in the catalog must match what the tools actually did.

    Through 7.9.8 the firecrawl entry read "scrape/search/interact work on the
    keyless hosted tier; crawl/map/agent/extract need a key". Two of those five
    claims were false -- interact answers "Unauthorized: API key is required",
    and extract is not key-gated but deprecated. Nobody had called the tools.

    The record is generated by TOOLS/measure_mcp_capability.py; this keeps the
    human-readable catalog honest about it.
    """
    records = ROOT / "BUNDLED-TOOLS" / "capability-records"
    assert records.is_dir(), "capability-records/ is missing"
    generator = ROOT / "TOOLS" / "measure_mcp_capability.py"
    assert generator.is_file(), "the capability-record generator is missing"

    gen = read(generator)
    # Assert the order the BRANCHES run in, not the order two constants happen
    # to be defined in. The first version of this check compared
    # gen.index("THROTTLE_MARKERS") < gen.index("AUTH_MARKERS = ") and then
    # wrote `or True` after it -- which is how it stayed green while being
    # false, and it would have passed either way if the branches were swapped.
    try:
        i_gone = gen.index('record["deprecated"].append')
        i_throttle = gen.index('record["rate_limited"].append')
        i_auth = gen.index('record["needs_key"].append')
        i_keyless = gen.index('record["keyless"].append')
    except ValueError as exc:
        raise AssertionError("the generator's classification buckets are gone: %s" % exc)
    assert i_throttle < i_auth, (
        "throttling is classified after auth: a rate-limited keyless tool would be "
        "recorded as needing a key. Firecrawl's daily-limit message recommends OAuth, "
        "which is exactly how a correct measurement got contradicted during 7.9.9."
    )
    assert i_gone < i_auth, "a deprecated tool would be reported as needing a key"
    assert i_keyless > i_auth, (
        "the keyless branch runs before the marker chain: a server that reports "
        "'Unauthorized' as plain text without isError would have every tool filed "
        "as keyless"
    )
    assert "unverified" in gen, "the generator no longer separates unverified from keyless"
    # A measurement tool must not be able to authenticate as the user.
    assert re.search(r"os\.environ\.items\(\)\s+if\s+k\.upper\(\)\s+in\s+ENV_ALLOW", gen), (
        "the generator no longer builds the child environment from an allowlist; "
        "a credential blacklist lets every unlisted token through to synthesized "
        "tool calls -- against github-mcp-server that is create/merge/delete"
    )
    assert "MUTATING_HINTS" in gen, (
        "the generator no longer skips state-changing tools; 'measure what this "
        "server can do' must not mean 'find out by doing it'"
    )

    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    entries = {c.get("id"): c for c in catalog.get("components", []) if isinstance(c, dict)}

    for record_path in sorted(records.glob("*.json")):
        record = json.loads(read(record_path))
        # The directory holds more than one record shape: keyless-capability
        # records from measure_mcp_capability.py carry "component", while
        # schema-cost records from Measure-McpSchemaCost.ps1 describe several
        # servers at once and have no single component. Select by shape rather
        # than assuming every file in the folder answers the same question.
        cid = record.get("component")
        if cid is None:
            assert record.get("record"), (
                f"{record_path.name}: neither a capability record (no 'component') "
                "nor a typed record (no 'record'); an untyped file here will be "
                "read as whichever shape the next reader assumes"
            )
            continue
        entry = entries.get(cid)
        if entry is None:
            continue
        claimed = entry.get("keyless_tools")
        assert claimed is not None, f"{cid}: catalog states no keyless_tools but a measured record exists"
        # keyless_capable, not keyless: a tool that answers "free daily limit
        # reached" was reached WITHOUT credentials, so being throttled proves
        # keyless access rather than disproving it. Comparing against `keyless`
        # alone made this contract depend on whether the sweep happened to run
        # inside a spent quota window.
        capable = record.get("keyless_capable")
        assert capable is not None, (
            f"{cid}: the record predates keyless_capable -- regenerate with "
            "TOOLS/measure_mcp_capability.py"
        )
        assert sorted(claimed) == sorted(capable), (
            f"{cid}: catalog keyless_tools {sorted(claimed)} disagree with the measured "
            f"record {sorted(capable)} -- regenerate with TOOLS/measure_mcp_capability.py"
        )
        # The record must be generator-shaped, or a hand-written file can satisfy
        # both sides of its own consistency check.
        assert record.get("provenance"), (
            f"{cid}: record carries no provenance line; it may have been written by hand"
        )
        # A tool the record proves needs a key must never be advertised as keyless.
        overlap = set(claimed) & set(record["needs_key"])
        assert not overlap, f"{cid}: catalog calls these keyless but they demand a key: {sorted(overlap)}"


def test_optional_key_server_is_not_registered_for_a_sliver_of_itself() -> None:
    """Installed is not registered, and -WithExtras must not conflate them.

    Through 7.9.8, -WithExtras registered firecrawl-mcp on a machine with no
    key, announcing it in one line. Measured, that bought 2 usable tools out of
    25 for ~9,080 tokens on every turn -- and those two duplicate the native web
    tools every provider already has. It is an npx server, so registering IS
    installing and nothing is cached either way; the entry waits for the key.
    """
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    entries = {c.get("id"): c for c in catalog.get("components", []) if isinstance(c, dict)}
    fc = entries.get("firecrawl-mcp")
    assert fc, "firecrawl-mcp left the catalog"
    assert fc.get("keyless_registration") == "skip", (
        "firecrawl-mcp would be registered keyless again; measured keyless surface is "
        "2 of 25 tools at ~9,080 tokens/turn"
    )
    assert fc.get("keyless_skip_reason"), "the skip has no stated reason, so a user cannot judge it"

    aio = ps_code(ROOT / "INSTALL-AIO.ps1")
    assert "RegisterKeylessExtras" in aio, "no explicit override for keyless registration"
    assert "keyless_registration" in aio, "the installer ignores the catalog's keyless_registration"
    assert "not-registered-no-key" in aio, (
        "the installer no longer records not-registered-without-a-key as its own state"
    )
    assert "installed-not-registered" not in aio, (
        "the installer claims the package is installed; mcp-npx installs nothing "
        "until npx resolves it on first launch, so registering IS installing"
    )


def test_full_default_owns_optional_servers_and_coreonly_opts_out() -> None:
    """V8 installs the full catalog by default; -CoreOnly is the opt-out.

    It did not, for Hermes: playwright and firecrawl were documented as extras
    and shipped enabled in the starter, so a default install got them anyway.
    Worse, the starter called it `playwright` while extras adds
    `playwright-mcp`, so a `-WithExtras` run produced two entries for one
    package -- the duplicate that Find-UabsServerByPackage exists to work around.

    The default side is guaranteed by test_starter_templates_declare_no_mcp_servers.
    This is the other half: the extras list must still own them.
    """
    aio = read(ROOT / "INSTALL-AIO.ps1")
    block = re.search(r"if \(-not \$CoreOnly(?: -and -not \$namedRepair)?\) \{(.*?)\}", aio, re.S)
    assert block, "the V8 full-default component block is gone"
    for comp in ("playwright-mcp", "firecrawl-mcp"):
        assert comp in block.group(1), f"{comp} is no longer owned by the full-default block"


def test_schema_cost_is_measurable_not_just_asserted() -> None:
    """One protocol implementation and a real stdio measurement regression."""
    code = ps_code(ROOT / "TOOLS" / "Measure-McpSchemaCost.ps1")
    assert "mcp_handshake.py" in code and "schema_bytes" in code
    assert "tokens on every turn" not in code
    subprocess.run([sys.executable, str(ROOT / "TESTS" / "test_mcp_protocol.py")],
                   check=True, timeout=60)


def test_codex_scope_and_schema_claims_match_native_support() -> None:
    writer = read(ROOT / "TOOLS" / "UABS-Mcp-Write.ps1")
    target = writer.split("function Get-UabsProviderProjectTarget", 1)[1].split("\nfunction ", 1)[0]
    assert "'Codex'" in target and ".codex\\config.toml" in target
    assert "enabled_tools|disabled_tools" in writer and "custom policy" in writer
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    assert "trusted" in profiles["provider_project_scope"]["Codex"]
    skill = read(CANON / "capability-profiles" / "SKILL.md")
    assert "enabled_tools" in skill and "Tool Search" in skill and "not billing evidence" in skill
    native = read(ROOT / "TESTS" / "test_codex_native_profiles.py")
    for boundary in ('"untrusted", "trusted"', "mcpServerStatus/list", "mcpServer/tool/call", "Test-McpHandshake.ps1"):
        assert boundary in native, boundary
    probe = ps_code(ROOT / "TOOLS" / "Test-McpHandshake.ps1")
    assert "mcp list --json" in probe and "no config-file fallback" in probe
    for path in ("TOOLS/Measure-McpSchemaCost.ps1", "TOOLS/Test-Installed-State.ps1", "TOOLS/Set-McpProfile.ps1"):
        assert "tokens on every turn" not in ps_code(ROOT / path), path
    for path in ("BUNDLED-TOOLS/CATALOG.json", "BUNDLED-TOOLS/PROFILES.json"):
        text = read(ROOT / path).lower()
        assert "tokens on every turn" not in text and "tokens per turn while enabled" not in text, path


def test_root_changelog_stays_small_and_points_at_its_archive() -> None:
    """The root changelog is read and searched by every maintaining session.

    At 551 KB (387 releases) it was the largest text file in the tree, and every
    repository search returned retired names from years-old entries. The current
    line of releases stays in the root file; older ones live under docs/archive,
    which ripgrep skips (`.ignore`) and no product archive ships.
    """
    changelog = ROOT / "CHANGELOG.md"
    size = changelog.stat().st_size
    assert size <= 120_000, (
        f"CHANGELOG.md is {size} bytes; move its oldest major into docs/archive/ and link it")
    archives = sorted((ROOT / "docs" / "archive").glob("CHANGELOG-*.md"))
    assert archives, "docs/archive holds no changelog archive"
    text = read(changelog)
    for archive in archives:
        rel = archive.relative_to(ROOT).as_posix()
        assert rel in text, f"CHANGELOG.md does not link {rel}"
        assert not build_release_product_path(rel), f"{rel} would ship in the product archive"
    ignore = read(ROOT / ".ignore")
    assert "docs/archive/" in ignore.splitlines(), ".ignore no longer keeps searches out of docs/archive"


def build_release_product_path(rel: str) -> bool:
    spec = importlib.util.spec_from_file_location("uabs_build_release", ROOT / "TOOLS" / "build_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return bool(module.product_path(Path(rel)))


def test_no_shipped_text_file_carries_a_stray_control_character() -> None:
    """A doubled backslash that collapsed one level too many.

    Authoring files through a shell heredoc into Python during v8.6.0 turned
    ``\\venv`` into a vertical tab and ``\\rtk`` into a carriage return -- twice,
    in two separate files, silently. Both read correctly in a diff, because the
    corrupted byte is invisible. One of them was a command a user would paste.

    Nothing in this pack legitimately ships a control character other than tab
    and the line ending, so the whole shipped text tree is scanned for the rest.
    """
    exts = {".md", ".txt", ".json", ".ps1", ".py", ".psm1", ".yaml", ".yml", ".bat"}
    roots = [
        ROOT / "_CANONICAL-SKILLS",
        ROOT / "TOOLS",
        ROOT / "TESTS",
        ROOT / "1-TAILORED-PROVIDER-TREES",
        ROOT / "BUNDLED-TOOLS" / "CATALOG.json",
        ROOT / "README.md",
        ROOT / "CHANGELOG.md",
        ROOT / "docs" / "archive",
    ]
    offenders = []
    for root in roots:
        paths = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in paths:
            if not path.is_file() or path.suffix.lower() not in exts:
                continue
            try:
                # newline="" is load-bearing: text mode translates a lone
                # CR into LF, which is precisely the corruption being hunted.
                with io.open(path, encoding="utf-8", newline="") as handle:
                    text = handle.read()
            except (UnicodeDecodeError, OSError):
                continue
            for index, char in enumerate(text):
                if ord(char) >= 32 or char in "\n\t":
                    continue
                # A carriage return is only ever legitimate as half of CRLF.
                if char == "\r" and text[index + 1:index + 2] == "\n":
                    continue
                rel = path.relative_to(ROOT).as_posix()
                offenders.append("%s: %r at offset %d" % (rel, char, index))
                break
    assert not offenders, "control characters in shipped text: " + "; ".join(offenders[:5])


def test_local_model_ops_carries_what_actually_blocks_a_local_run() -> None:
    """The skill exists to stop one specific wasted afternoon.

    Hermes normally enforces a 64,000-token floor. The inspected LM Studio
    route also permits an explicit smaller window; hiding that condition
    sends users back to a load setting that may not fit their GPU.
    """
    skill = ROOT / "_CANONICAL-SKILLS" / "local-model-ops" / "SKILL.md"
    assert skill.is_file(), "_CANONICAL-SKILLS/local-model-ops/SKILL.md is missing"
    body = read(skill)

    assert "model.context_length" in body and "positive integer" in body, (
        "local-model-ops omits the explicit LM Studio below-floor condition"
    )
    assert "Nothing leaves the machine" not in body, (
        "local-model-ops incorrectly promises privacy even with hosted auxiliaries/tools"
    )

    assert "64,000" in body or "64000" in body, (
        "local-model-ops no longer states the context floor that blocks a local run"
    )
    # The floor is the rule; 65,536 is the number a reader has to type. Stating
    # only "64,000" invites setting exactly 64,000 against a strict < comparison,
    # or 32,768 because it is the nearest power of two below it.
    assert "65,536" in body or "65536" in body, (
        "local-model-ops states the floor but not the setting that clears it"
    )
    assert "65,536" in read(ROOT / "docs" / "GUIDE.md") or "65536" in read(ROOT / "docs" / "GUIDE.md"), (
        "the README states the floor but never the value to set"
    )
    for key in ("model_aliases", "provider: lmstudio", "base_url"):
        assert key in body, "local-model-ops lost the alias schema element %r" % key
    # The placeholder-key fact is what stops someone pasting a real secret into
    # a config block that reaches a server with no authentication at all.
    assert "lmstudio" in body and "key" in body.lower(), (
        "local-model-ops no longer explains that lmstudio needs no credential"
    )
    assert "keyless" in body.lower() or "free" in body.lower(), (
        "local-model-ops no longer covers how a local model reaches the web"
    )

    # Two front-ends, one server, incompatible expectations: SillyTavern runs
    # fine at 32K while Hermes refuses it, and SillyTavern fails in two ways
    # that read as a dead connection instead of a setting.
    st = skill.parent / "references" / "sillytavern.md"
    assert st.is_file(), "local-model-ops lost its SillyTavern reference"
    st_body = read(st)
    assert "!apiKey" in st_body, (
        "the SillyTavern reference no longer shows the guard that empties the model list"
    )
    assert "reasoning" in st_body.lower(), (
        "the SillyTavern reference no longer warns that a small response budget "
        "returns an empty message from a reasoning model"
    )

    ref = skill.parent / "references" / "gguf-metadata.md"
    assert ref.is_file(), "local-model-ops lost its GGUF sizing reference"
    ref_body = read(ref)
    assert "head_count_kv" in ref_body and "block_count" in ref_body, (
        "the sizing reference no longer names the fields the KV budget depends on"
    )


def test_rtk_catalog_entry_keeps_its_windows_caveat() -> None:
    """The measured hook policy must win over mechanically valid setup syntax."""
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    entry = [c for c in catalog["components"] if c.get("id") == "rtk"]
    assert entry, "CATALOG.json no longer lists rtk"
    rtk = entry[0]

    assert rtk.get("kind") == "cli-optional", (
        "rtk is catalogued as %r; a CLI is the entire reason it costs no standing "
        "tokens, and any MCP-shaped kind would be a different tool" % rtk.get("kind")
    )
    assert rtk.get("license") == "Apache-2.0", "rtk license claim changed"

    note = rtk.get("scope_note", "")
    assert "hermes" in note.lower(), "the rtk note no longer names the one working integration"
    assert "windows" in note.lower(), "the rtk note lost its native-Windows caveat"
    assert "curl" in note, "the rtk note no longer pins the curl exclusion"
    assert rtk.get("hook_policy") == "off", (
        "rtk's measured rewrite table includes wrong-answer and mutating paths; "
        "the catalog must keep the broad upstream hook off"
    )
    safe = rtk.get("safe_hook_policy") or {}
    assert safe.get("enabled") is True and safe.get("broad_upstream_hook") is False, (
        "the catalog no longer distinguishes the bundle allowlist from RTK's "
        "broad upstream hook"
    )
    discouraged = (rtk.get("discouraged_provider_plugins") or {}).get("Hermes") or []
    assert "rtk-rewrite" in discouraged, (
        "the Hermes plugin that drives the same rewrite table is no longer tied "
        "to the catalog's off policy"
    )

    readme = read(ROOT / "docs" / "GUIDE.md")
    live = readme.split("### rtk:", 1)[1].split("### claude-mem", 1)[0]
    assert "rtk init" not in live, (
        "the live README still gives a copy-paste hook command even though the "
        "catalog's measured policy is off"
    )
    for command in ("rtk git status", "rtk err <command>", "rtk test <test command>"):
        assert command in live, f"the README lost the deliberate-use example {command!r}"
    assert "rtk-rewrite" in live and "recommends neither" in live, (
        "the README no longer explains that the Hermes plugin is the same bad rewrite path"
    )
    assert "rtk gain" in live, (
        "the README no longer says how to verify rtk is running -- an agent reports "
        "the command it asked for, not the rewritten one, so self-report proves nothing"
    )
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "rtk init" not in installer, (
        "the installer still prints provider init commands that contradict the catalog policy"
    )
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "discouraged_provider_plugins" in doctor and "hermes_discouraged_plugin_issues" in doctor, (
        "the installed-state doctor cannot report the known-bad Hermes integration"
    )
    # The measured numbers must stay pinned. `HEAD~3` moves with every commit:
    # the 97% this table once advertised measures 82.5% today, and a claim that
    # decays silently is worse than no claim.
    #
    # Scoped to the LIVE rtk section. The release history further down quotes
    # the old figure while describing the release that made it, which is a
    # correct historical record, not a live claim.
    #
    # Narrowed to the measurement TABLE. The prose beside it names `HEAD~3`
    # deliberately, to say why the refs are pinned; banning the string outright
    # would delete the explanation along with the defect.
    assert "### rtk:" in readme, "the rtk section heading moved; this contract cannot find what it guards"
    rtk_section = readme.split("### rtk:", 1)[1].split("\n### ", 1)[0]
    rtk_rows = [ln for ln in rtk_section.splitlines() if ln.startswith("| `git")]
    assert rtk_rows, "the rtk measurement table is gone; the savings claim is now unsourced"
    assert not any("HEAD~" in ln for ln in rtk_rows), (
        "the rtk table measures against a MOVING git reference again; pin the refs "
        "or the number rots without anyone noticing (97%% became 82.5%% this way)"
    )
    assert "-g" in rtk_section, "the rtk section lost the global-install form"

    # Pinning the corpus is only half of it. `git log --stat -20` measured 95%
    # at rtk 0.45.0 and 0% at 0.46.0 -- the flag stopped being handled -- while
    # the other three rows reproduced to the byte across the same upgrade. A
    # measurement with no tool version on it cannot be re-checked, and rots
    # silently the next time the tool ships.
    #
    # Both assertions bind to the version CATALOG declares, and to the exact
    # phrase that stamps the measurement -- not to any mention of a version.
    # A looser check passed while the stamp was removed, because the paragraph
    # explaining the 0.45.0 -> 0.46.0 regression still named both versions.
    declared = rtk.get("version", "")
    assert declared, "CATALOG's rtk entry has no version field"
    assert ("**at rtk %s**" % declared) in rtk_section, (
        "the rtk table is not stamped '**at rtk %s**' -- the version CATALOG "
        "declares. `git log --stat -20` measured 95%% at 0.45.0 and 0%% at "
        "0.46.0, so a number with no tool version on it cannot be re-checked "
        "and rots the next time the tool ships." % declared
    )
    assert ("AT rtk %s" % declared) in note, (
        "CATALOG's rtk scope_note does not stamp its numbers 'AT rtk %s'" % declared
    )


def test_rtk_safe_hook_is_default_narrow_and_self_testing() -> None:
    """Default RTK must never mean enabling its broad rewrite table."""
    hook = ROOT / "TOOLS" / "hooks" / "rtk_safe_hook.py"
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    rtk_version = next(c["version"] for c in catalog["components"] if c.get("id") == "rtk")
    source = read(hook)
    assert f'EXPECTED_RTK_VERSION = "{rtk_version}"' in source, (
        "the safe hook is not pinned to the RTK rewrite table measured by CATALOG"
    )
    result = subprocess.run(
        [sys.executable, str(hook), "--selftest"],
        cwd=str(ROOT), capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0 and "SELFTEST: PASS" in result.stdout, (
        "rtk_safe_hook.py rejected its allow/deny matrix:\n" +
        (result.stdout + result.stderr)
    )

    installer = read(ROOT / "INSTALL-AIO.ps1")
    default = re.search(r"\[string\[\]\]\$Components\s*=\s*@\((.*?)\),", installer, re.S)
    assert default and "'rtk'" in default.group(1), "rtk is no longer in the default install"
    assert "rtk init" not in installer, "the installer re-enabled RTK's broad upstream hook"

    wiring = read(ROOT / "TOOLS" / "Install-Completeness-Gate.ps1")
    assert "rtk_safe_hook.py" in wiring and "Stop = $false" in wiring, (
        "the narrow hook is missing or was accidentally wired as a Stop gate"
    )
    assert "--pre-only" in wiring and "--pre-only" in read(ROOT / "TOOLS" / "hooks" / "hermes_wire.py"), (
        "Hermes no longer keeps RTK routing out of pre_verify"
    )
    dispatcher = read(ROOT / "TOOLS" / "hooks" / "pre_tool_hook.py")
    assert '"rtk_safe_hook": (' in dispatcher, "the PreToolUse dispatcher lost safe RTK routing"

    preamble = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md")
    for raw_surface in ("diff/show/log/find/search/read/curl/gh", "mutating Git", "machine-readable"):
        assert raw_surface in preamble, f"provider instructions no longer keep {raw_surface} raw"


def test_migrator_converges_plugins_additively_and_proves_the_payload() -> None:
    """`profile create --clone-from` copies the enabled list, not the payload.

    Measured on the maintainer's machine: two cloned profiles enabled ponytail
    and superpowers while having no plugins directory at all, so both had been
    inert since the day they were created. Nothing reported it -- an enabled
    plugin that cannot be resolved simply does nothing.

    Writing the list without checking reachability would recreate exactly that
    bug, so the migration has to do both.
    """
    code = ps_code(ROOT / "TOOLS" / "Migrate-HermesProfiles.ps1")

    assert "Get-UabsSharedPlugins" in code, "the migration no longer discovers installed plugins"
    assert "Ensure-UabsProfilePluginPayload" in code, (
        "the migration no longer ensures a profile can reach the plugin payload"
    )
    assert "LinkPlugins" in code and "New-Item -ItemType Junction" in code, (
        "the migration no longer links a profile's plugins directory to the shared root"
    )
    assert "cannot resolve its payload" in code, (
        "the migration writes plugins.enabled without proving the payload resolves -- "
        "that is the original bug"
    )
    assert "if name not in enabled" in code, (
        "the plugin write is no longer additive; it may now drop or reorder a user's own list"
    )
    assert "UabsDiscouragedPlugins" in code and "disable_plugins" in code, (
        "the migration does not consume catalog hook policy, so cloned profiles "
        "can retain a provider plugin the bundle has rejected"
    )
    assert 'plugins["disabled"] = disabled' in code and "did not disable catalog-rejected plugin" in code, (
        "the migration neither parks rejected plugins reversibly nor verifies the result"
    )
    assert "ConvertTo-UabsPlain ($json | ConvertFrom-Json) | ForEach-Object" not in code, (
        "a JSON plugin array is being cast as one object, which space-joins every "
        "name and makes enabled/disabled membership checks silently miss"
    )

    # Discovery must read the live default profile, never a list this pack
    # invents -- enabling a plugin the user does not have is the same failure
    # wearing different clothes.
    body = code[code.index("function Get-UabsSharedPlugins"):]
    body = body[:body.index("function Ensure-UabsProfilePluginPayload")]
    assert "Get-UabsProfilePrefs 'default'" in body, (
        "shared-plugin discovery no longer reads what the default profile actually runs"
    )
    assert "Test-Path" in body, "shared-plugin discovery no longer filters out missing payloads"


def test_doctor_reports_unreachable_plugins_and_unconsented_hooks() -> None:
    """Both failures report success from inside Hermes.

    An enabled-but-unreachable plugin loads nothing and says nothing. A shell
    hook that was never consented to is listed in config, passes every config
    check, and never fires -- `hermes hooks doctor` calls that out, but only if
    somebody thinks to run it. The pack's own doctor is where a user looks.
    """
    code = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")

    assert "payload is not reachable" in code, (
        "the doctor no longer reports plugins a profile cannot resolve"
    )
    assert "will NOT fire" in code, (
        "the doctor no longer reports shell hooks that were never consented to"
    )
    assert "hermes --accept-hooks" in code, (
        "the doctor reports unconsented hooks without giving the command that grants consent"
    )
    assert "Migrate-HermesProfiles.ps1 -Apply" in code, (
        "the doctor reports unreachable plugins without naming the fix"
    )
    assert "hermes_plugin_issues" in code and "hermes_hook_issues" in code, (
        "the doctor's JSON report no longer carries the new findings, so nothing "
        "downstream can read them"
    )


def test_readme_does_not_promise_a_web_backend_the_pack_never_installs() -> None:
    """ddgs is an optional dependency, not something the installer ships.

    Hermes carries the DuckDuckGo backend itself but gates it on the `ddgs`
    package being importable. Claiming it works out of the box would send a
    user to a backend that silently is not there, which is the same class of
    failure as an enabled plugin with no payload.
    """
    readme = read(ROOT / "docs" / "GUIDE.md")
    assert "pip install ddgs" in readme, (
        "the README recommends the DuckDuckGo backend without the install step"
    )
    # The keyless ring is what actually works with no action at all; the README
    # must not tell people to pin a single backend and lose the rotation.
    assert "keyless" in readme.lower(), "the README no longer explains the free search ring"
    assert "web.search_backend" in readme, (
        "the README no longer names the key that pins a backend"
    )
    pin = readme[readme.index("web.search_backend"):][:400].lower()
    assert "only" in pin or "turns the rotation off" in pin, (
        "the README recommends pinning a backend without warning that it disables failover"
    )


def test_codex_index_is_measured_not_inferred_from_the_plugin_cache() -> None:
    """The old count walked plugins\\cache and was wrong by 122 entries.

    Codex indexes only the plugins config.toml ENABLES. The cache also holds
    marketplaces that were never enabled, backups of upgraded plugins, and
    payload directories meant for other tools. Counting all of it reported 319
    entries when Codex was indexing 197 -- and the report that came with it
    told the user their descriptions had collapsed to 16 characters when they
    were really at 42. A wrong number in the shape of a measurement is worse
    than no number, so the doctor now asks Codex and measures the real width.
    """
    code = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")

    assert "debug' 'prompt-input" in code, (
        "the doctor no longer asks Codex for the index it actually renders"
    )
    assert "### Available skills" in code, (
        "the doctor no longer parses the skills block out of Codex's own prompt"
    )
    assert r"(?:(?<desc>(?:(?!\\n).)*?) )?\(file:" in code, (
        "the doctor cannot measure a fully collapsed Codex index whose entries "
        "contain no description text"
    )
    # The recursive cache walk is the specific bug. Its return would restore
    # the 319-entry answer even with the new parser sitting next to it.
    assert "-Recurse -Filter 'skills'" not in code, (
        "the doctor is walking plugins\\cache recursively again; that counts "
        "plugins Codex never loads and inflates the reported index"
    )
    assert "Get-UabsCodexEnabledPluginIds" in code, (
        "the doctor's fallback no longer restricts itself to enabled plugins"
    )
    # Duplicates are the one lever the pack owns, so they must be named.
    assert "indexes $($dupes.Count) skill(s) twice" in code, (
        "the doctor no longer reports skills the pack copied that an enabled "
        "plugin already serves -- the only index cost the installer can fix"
    )
    assert "codex_skill_index" in code, (
        "the doctor's JSON report no longer carries the measured index, so "
        "nothing downstream can read it"
    )
    # An estimate must never be presented as a measurement.
    assert "$how='measured'" in code and "estimated from the nearest measured point" in code, (
        "the doctor no longer distinguishes a measured index from an estimated one"
    )


def test_codex_plugin_detection_survives_one_broken_marketplace() -> None:
    """An unreadable inventory is not an empty inventory.

    `codex plugin list --json` fails wholesale when ANY configured marketplace
    snapshot is unloadable, including one unrelated to the plugin being asked
    about. The installer read that empty result as "the native install failed",
    skipped the dedupe, and left 20 duplicate skills in the index -- measured
    on a machine whose only fault was a stale headroom-marketplace snapshot.
    """
    install = ps_code(ROOT / "INSTALL-AIO.ps1")
    common = ps_code(ROOT / "TOOLS" / "UABS-Common.ps1")

    assert "function Get-UabsCodexEnabledPluginIds" in common, (
        "the config.toml fallback for Codex's plugin registry is gone"
    )
    # Nested tables such as [plugins."browser@openai-bundled".ambient] carry
    # their own enabled keys. Matching them inverts the answer, so the section
    # pattern must be anchored to the top-level table.
    assert "'^\\[plugins\\.\"(?<id>[^\"]+)\"\\]$'" in common, (
        "the config.toml reader no longer anchors on the top-level plugins "
        "table; nested tables would be read as the plugin's own state"
    )
    assert "Get-UabsCodexEnabledPluginIds -CodexHome $providerHome" in install, (
        "the installer no longer falls back to Codex's own registry when the "
        "plugin inventory cannot be read"
    )
    # Silently degrading is how this went unnoticed for a release.
    assert "returned nothing usable" in install, (
        "the installer degrades to the config fallback without telling the user"
    )
    assert "codex plugin marketplace upgrade" in install, (
        "the installer reports a broken inventory without naming the repair"
    )


def test_subset_install_keeps_the_other_providers_native_plugin_records() -> None:
    """A narrow rerun updates its slice instead of replacing the full ledger.

    native_plugins records which skill copies a native plugin legitimately
    owns. The doctor treats a copy that is absent WITHOUT such a record as a
    fatal missing skill -- correctly, since that is what a half-finished
    install looks like. Writing the map wholesale after a single-provider run
    erased the record for the four providers that run never visited: measured,
    34 doctor errors on a machine where nothing was actually wrong.
    """
    install = ps_code(ROOT / "INSTALL-AIO.ps1")

    assert "$priorPlugins" in install, (
        "the installer no longer reads the previous native_plugins map, so a "
        "single-provider run erases every other provider's dedupe record"
    )
    merge = install[install.index("$priorPlugins"):][:900]
    assert "$nativePlugins.Contains($p.Name)" in merge, (
        "the carried-forward map is not keyed by provider, so this run's own "
        "results could be overwritten by the stale ones"
    )
    assert "-not $nativePlugins.Contains($p.Name)" in merge, (
        "the merge overwrites providers this run DID visit with their stale "
        "records, which is the opposite of the intended fix"
    )
    # The merge has to happen before the state is serialised, not after.
    assert install.index("$priorPlugins") < install.index("native_plugins = $nativePlugins"), (
        "the previous records are merged after the state object is built, so "
        "they never reach the file"
    )
    assert "$partialComponentRun = $SkillsOnly -or $PSBoundParameters.ContainsKey('Components')" in install, (
        "SkillsOnly or an explicit component repair can erase untouched tool records"
    )
    component_merge = install[install.index("$partialComponentRun"):][:700]
    assert "$priorState.components.PSObject.Properties" in component_merge
    assert "-not $installed.Contains($p.Name)" in component_merge, (
        "stale component records can overwrite results from the current partial run"
    )
    assert install.index("$partialComponentRun") < install.index("components = $installed"), (
        "untouched components are merged after the state object is already built"
    )
    assert "providers = $stateProviders" in install, (
        "a single-provider rerun still rewrites the installed provider inventory"
    )
    assert install.index("$stateProviders =") < install.index("providers = $stateProviders"), (
        "the provider union is computed after the state object is already built"
    )


def test_dead_autostarts_are_reported_and_never_deleted() -> None:
    """A boot-time launcher whose target is gone is a defect the user cannot see.

    Measured on the maintainer's machine 2026-08-26: three Startup entries
    written by past agent sessions, one of them (`cbm-dashboard-plus.vbs`)
    launching a script under a `Skyrim-AI-V5` tree that had been deleted
    entirely. It failed at every boot, silently, for a week.

    Two halves, and BOTH matter:

      * the doctor and the cleaner must NAME such an entry, and
      * neither may delete it. This pack has never written an autostart, so
        every one of them belongs to someone else. `Clean-StaleState.ps1`
        states that rule at the top of the file; a future edit that routes
        autostarts through `Add-CleanTarget` would break it.
    """
    common = ps_code(ROOT / "TOOLS" / "UABS-Common.ps1")
    doctor = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    cleaner = ps_code(ROOT / "TOOLS" / "Clean-StaleState.ps1")

    assert "function Get-UabsAiAutostartEntries" in common, (
        "the shared autostart reader is gone; the doctor and the cleaner would "
        "each have to grow their own copy"
    )
    # A .vbs launcher names the interpreter AND the script. It is normally the
    # second path that has gone missing, so scanning only the first misses the
    # exact case this was written for.
    assert "function Get-UabsAutostartTargetPaths" in common, (
        "autostart targets are no longer extracted, so 'dead' cannot be decided"
    )
    # The whole guarded line, not just the method name: UABS-Common calls
    # ExpandEnvironmentVariables elsewhere too, and a bare-name assertion
    # cannot tell that THIS one was deleted. Proven by falsification.
    assert (
        "try { $p = [Environment]::ExpandEnvironmentVariables($p) } catch { }"
        in common
    ), (
        "autostart target paths are no longer expanded; a launcher written with "
        "%LOCALAPPDATA% would always look missing"
    )
    # Both autostart surfaces. Dropping either one hides half the entries.
    assert r"Start Menu\Programs\Startup" in common, (
        "the Startup folder is no longer scanned"
    )
    assert r"CurrentVersion\Run" in common, (
        "the HKCU Run key is no longer scanned"
    )
    # PS 5.1 throws "Argument types do not match" for @() over a List[object]
    # whose items carry array-valued properties. ToArray() is not a style
    # preference here -- @($out) is a crash.
    assert "$out.ToArray()" in common, (
        "Get-UabsAiAutostartEntries no longer returns via ToArray(); on PS 5.1 "
        "wrapping this List[object] in @() throws"
    )
    # Bare 'chroma' matched Razer's RGB autostart. A false positive in a report
    # the user is meant to act on is a real cost.
    assert "|chroma-mcp|" in common, (
        "the autostart needle matches bare 'chroma' again; that hits Razer "
        "Synapse's --url-params=apps=synapse,chroma-app"
    )

    assert "Get-UabsAiAutostartEntries" in doctor, (
        "the doctor no longer reports AI autostarts"
    )
    assert "but its target is missing" in doctor, (
        "the doctor no longer distinguishes a dead autostart from a live one"
    )
    assert "ai_autostarts=@($autostartReport)" in doctor, (
        "the measured autostarts no longer reach the JSON report"
    )

    assert "Get-UabsAiAutostartEntries" in cleaner, (
        "Clean-StaleState no longer reports dead autostarts, so someone who "
        "runs the cleaner concludes they have none"
    )
    # The load-bearing assertion: reported, not planned for deletion.
    # Sliced on EXECUTABLE anchors: ps_code() strips comments, so the banner
    # comments that delimit this section for a human reader are not here.
    autostart_section = cleaner.split("$autostarts = @()")[-1]
    autostart_section = autostart_section.split("Write-UabsStep")[0]
    assert "Get-UabsAiAutostartEntries" in autostart_section, (
        "the autostart section could not be isolated; this contract is no "
        "longer checking what it claims to check"
    )
    assert "Add-CleanTarget" not in autostart_section, (
        "Clean-StaleState now plans autostarts for DELETION. This pack never "
        "created them; deletion is limited to what the pack created."
    )
    assert "$script:Reported.Add" in autostart_section, (
        "dead autostarts no longer go through the report-only channel"
    )


def test_codex_builtin_skills_are_discovered_not_hardcoded() -> None:
    """v8.6.6 adopted `skill-creator`; Codex already ships one of its own.

    The result was a skill indexed twice on Codex alone -- 184 entries at 48
    visible description chars against 183 at 50 without it. Codex's `.system`
    set also holds imagegen, openai-docs, plugin-creator, review-agent and
    skill-installer, so a future canonical skill taking any of those names
    collides the same way. The ownership must therefore be DISCOVERED from
    disk; a hardcoded name list would catch this one case and no other.
    """
    common = ps_code(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "function Get-UabsCodexBuiltinSkillNames" in common, (
        "the Codex built-in skill discovery is gone; a canonical skill sharing "
        "a name with one of Codex's own is indexed twice again"
    )
    body = common.split("function Get-UabsCodexBuiltinSkillNames", 1)[1]
    body = body.split("\nfunction ", 1)[0]
    assert "'.system'" in body or '".system"' in body, (
        "the discovery no longer reads Codex's .system root"
    )
    assert "'.*-version'" in body, (
        "a companion-installed skill (RobloxForge's .rbforge-version) no longer "
        "owns its name, so Codex indexes it next to the pack copy again"
    )
    assert "'SKILL.md'" in body, (
        "a directory with no SKILL.md owns nothing; without this check an "
        "empty folder would evict the pack's working copy in favour of nothing"
    )
    # Discovered, never hardcoded: the collision that motivated this must not
    # appear as a literal anywhere in the discovery.
    assert "skill-creator" not in body, (
        "Codex built-ins are hardcoded again; only the one known collision "
        "would be caught and the other five names would not"
    )

    installer = ps_code(ROOT / "INSTALL-AIO.ps1")
    assert "Get-UabsCodexBuiltinSkillNames" in installer, (
        "the installer no longer dedupes copies Codex itself owns"
    )
    assert installer.index("$builtins = @(Get-UabsCodexBuiltinSkillNames") > installer.index(
        "if (-not $ToolsOnly -and $SkipNativePlugins)"
    ), "built-in dedupe is trapped inside plugin installation; skills-only sync recreates duplicates"
    # It must reuse the verified remover, which backs up first and compares to
    # the provider-tailored source. Built-in names are different from ordinary
    # plugin dedupe: a modified copy still shadows Codex's own definition, so
    # move it to backup rather than leaving an unusable duplicate active.
    assert (CANON / "writing-skills" / "references" / "skill-creator" / "GUIDE.md").is_file(), "Codex's expected skill source is absent"
    codex_dedupe = installer.rsplit("Get-UabsCodexBuiltinSkillNames", 1)[1][:1100]
    assert "Remove-UabsPluginOwnedSkillCopies" in codex_dedupe, (
        "the built-in dedupe deletes directly instead of going through the "
        "remover that backs up and refuses user-modified copies"
    )
    assert "$expectedSkills" in codex_dedupe and "-ExpectedRoot $expectedSkills" in codex_dedupe, (
        "Codex built-in dedupe compares its tailored copy to canonical again"
    )
    assert "-BackupModified" in codex_dedupe, (
        "a stale provider-tailored rewrite can shadow a Codex built-in forever; "
        "built-in collisions must be backed up and moved even when modified"
    )
    remover = common.split("function Remove-UabsPluginOwnedSkillCopies", 1)[1].split("\nfunction ", 1)[0]
    assert "$ExpectedRoot" in remover and "$CanonicalRoot" not in remover, (
        "the shared deduper cannot distinguish bundle provider tailoring from a user edit"
    )

    doctor = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "Get-UabsCodexBuiltinSkillNames -CodexHome $providerHome" in doctor, (
        "the doctor does not verify Codex's live built-in ownership"
    )


def test_build_proof_runs_its_batch_file_by_relative_path() -> None:
    """`NoDefaultCurrentDirectoryInExePath=1` (a common hardening setting) makes
    `cmd /c compile.cmd` fail with "not recognized", which aborted the whole
    install at the compiler self-test on a hardened account."""
    text = ps_code(ROOT / "TOOLS" / "Install-BuildTools.ps1")
    assert r"'/c','.\compile.cmd'" in text, "the build proof runs a bare compile.cmd again"
    assert "'/c','compile.cmd'" not in text


def test_lmstudio_optimizer_writes_the_settings_that_actually_fit() -> None:
    """A good preset does not save you; the per-model settings win.

    Measured on the maintainer's machine: the `Hermes 16GB` preset was correct
    while four of five SAVED MODEL configs for the same family were unloadable
    -- q8_0 K/V, and one with three parallel sessions. The one in use asked for
    18.32 GiB on a card with ~14.5, so llama.cpp spilled to system RAM every
    session. LM Studio validates none of it.

    The three settings that cause it read as though they are free:
    cache quantisation, numParallelSessions (a MULTIPLIER on the whole cache),
    and offloadRatio.
    """
    script = ROOT / "BUNDLED-TOOLS" / "lm-studio" / "Optimize-LMStudioModelConfig.ps1"
    assert script.is_file(), "the LM Studio model-config optimizer is gone"
    body = ps_code(script)

    assert "'q4_0'" in body, "the optimizer no longer writes q4_0; q8_0 is double the cache"
    assert "llm.load.numParallelSessions' 1" in body, (
        "the optimizer no longer pins one parallel session -- the setting is a "
        "multiplier on the entire KV cache and nothing in its name says so"
    )
    assert "llm.load.llama.acceleration.offloadRatio' 1" in body, (
        "the optimizer no longer forces full GPU offload"
    )
    # Never write without a backup, and never write unasked.
    assert "Copy-Item" in body and "uabs-backup" in body, (
        "the optimizer overwrites user config without backing it up first"
    )
    assert "$Apply" in body, "the optimizer no longer has a dry-run default"

    # A context of 0 is not a setting. A model too big for any useful window
    # still has to be written a legal value.
    assert "-lt 4096" in body, (
        "the optimizer can write a context below 4096; flooring a tiny budget "
        "produced ctx 0 on a 14.26 GB quant during development"
    )

    readme = read(ROOT / "BUNDLED-TOOLS" / "lm-studio" / "README.md")
    assert "user-concrete-model-default-config" in readme, (
        "the README no longer says WHERE the settings that actually win are kept"
    )
    assert "Optimize-LMStudioModelConfig.ps1" in readme, "the README does not mention the optimizer"


def test_no_shipped_json_carries_a_byte_order_mark() -> None:
    """A UTF-8 BOM in a JSON file is invisible until something outside the pack
    reads it.

    Every reader *inside* the pack opens these with ``utf-8-sig``, so the BOM
    never surfaced here. It surfaced in the shipped archives: the Core variant
    rewrites ``OFFLINE-MANIFEST.json`` through ``json.dumps(...).encode('utf-8')``
    and therefore shipped it BOM-less, while the source tree and the Full
    variant shipped the same logical file with three extra leading bytes. Same
    file, two encodings, decided by which archive you downloaded.

    ``json.load(open(path))`` -- the obvious call, and the one any consumer
    outside this repo writes -- raises on the BOM version and succeeds on the
    other. These are also the same three bytes that broke ``START-HERE.bat`` in
    two separate releases.

    Walks MANIFEST.json rather than naming the two known files, so a BOM
    entering through any *new* JSON fails too. MANIFEST and not ``git
    ls-files``: this suite is also run from an extracted archive, where there
    is no git.
    """
    bom = b"\xef\xbb\xbf"
    manifest = json.loads(read(ROOT / "MANIFEST.json"))
    rows = manifest["files"] if isinstance(manifest, dict) else manifest

    offenders = []
    checked = 0
    for row in rows:
        rel = row["path"] if isinstance(row, dict) else row
        if not rel.endswith(".json"):
            continue
        p = ROOT / rel
        if not p.is_file():
            continue
        checked += 1
        if p.read_bytes().startswith(bom):
            offenders.append(rel)

    assert checked > 5, (
        "only %d JSON files were inspected; MANIFEST.json is not being walked "
        "and this contract is asserting nothing" % checked
    )
    assert not offenders, (
        "these shipped JSON files start with a UTF-8 BOM, so plain "
        "json.load(open(path)) fails on them for any reader outside this pack: "
        + ", ".join(sorted(offenders))
    )

    # Absence of a BOM is not the same as the file still reading. Prove the
    # two that actually carried one parse the plain way.
    for rel in ("BUNDLED-TOOLS/CATALOG.json", "BUNDLED-TOOLS/OFFLINE-MANIFEST.json"):
        p = ROOT / rel
        assert p.is_file(), rel + " is gone"
        with io.open(str(p), encoding="utf-8") as fh:
            json.load(fh)

    # Both shipped variants must keep agreeing on the encoding of the one file
    # whose Core bytes are regenerated rather than copied.
    build = read(ROOT / "TOOLS" / "build_release.py")
    assert "encode('utf-8')" in build or 'encode("utf-8")' in build, (
        "build_release no longer states the encoding it writes the Core "
        "OFFLINE-MANIFEST with; Core and Full can silently diverge again"
    )

def test_rtk_is_documented_as_a_git_tool_not_a_general_filter() -> None:
    """Every rtk number this pack shipped before 8.6.11 was a git command.

    Measured off git at 0.46.0 the same tool aggregates **7.4%** against git's
    85.2%, one subcommand breaks outright, and a blanket claim this pack
    had been repeating turned out to be false. All three have to survive in the
    docs, because each one is the kind of fact that a tidy-up deletes:

    1. ``rtk find`` breaks on **compound predicates**. A simple ``-name`` works
       (709 -> 565 B, exit 0); adding ``-not -path`` returns **0 bytes, exit
       1**. The first pass here diagnosed this as shell-expansion of the
       pattern and was wrong -- caught before the release was tagged, which is
       why the corrected form is pinned rather than the symptom. Upstream has
       ten-plus open issues against ``rtk find`` alone, including #3410, where
       the unconditional rewrite captures ``find ... -delete``/``-exec`` and
       refuses it, breaking ``&&`` chains. The ``-g`` hook rewrites ``find``
       automatically.
    2. ``rtk json`` on a 5,425-row array returns one element and
       ``... +5424 more``. 100% "saved" is 100% of the data gone.
    3. rtk does **not** always discard. ``rtk test`` writes a complete tee log
       and prints its path. The pack shipped "no archive and no retrieval" as
       an unqualified property of the tool; it is true only of some
       subcommands.
    """
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    entry = next((c for c in catalog["components"] if c.get("id") == "rtk"), None)
    assert entry, "CATALOG.json no longer lists rtk"
    note = entry["scope_note"]
    readme = read(ROOT / "docs" / "GUIDE.md")

    # 1. The broken subcommand, in both places.
    for where, text in (("catalog note", note), ("README", readme)):
        assert "rtk find" in text, (
            "the %s no longer names `rtk find`, which returns EMPTY stdout for "
            "-name patterns at 0.46.0 and is rewritten automatically by the hook"
            % where
        )
    # Pin the CORRECTED diagnosis, not the symptom. The first pass blamed
    # shell-expansion; a simple `-name` works fine and the compound predicate
    # is what fails. If "compound" disappears, the wrong story is back.
    for where, text in (("catalog note", note), ("README", readme)):
        assert "compound" in text.lower(), (
            "the %s no longer says COMPOUND PREDICATE is what breaks `rtk find`. "
            "A simple -name works; an earlier draft of this pack blamed "
            "shell-expansion of the pattern and was wrong" % where
        )
    assert "3410" in note or "3410" in readme, (
        "the reference to upstream rtk-ai/rtk#3410 is gone -- the unconditional "
        "`find` rewrite that captures `-delete`/`-exec` and breaks && chains is "
        "the most serious thing known about this subcommand, and it is their "
        "report rather than anything measured here"
    )

    # 2. Truncation must never be presented as compression.
    assert "TRUNCATION IS NOT SAVING" in note or "truncat" in note.lower(), (
        "the catalog note lost the warning that rtk json's 100% is truncation"
    )

    # 3. The archive claim must stay qualified. This is the assertion that
    #    matters: the unqualified sentence is what shipped, and it was wrong.
    lowered = note.lower()
    if "no archive" in lowered:
        window = lowered.split("no archive", 1)[1][:400]
        assert "rtk test" in window or "corrected" in lowered, (
            "the catalog note claims rtk keeps 'no archive' without qualifying "
            "it -- `rtk test` writes a COMPLETE tee log and prints the path, so "
            "the blanket form of this claim is false"
        )
    assert "tee" in lowered, (
        "the catalog note no longer mentions the tee archive at all; the "
        "correction to the 'rtk discards everything' claim has been lost"
    )

    # The non-git aggregate has to be stated next to the git one, or the
    # 85-88% headline reads as the tool's general behaviour.
    assert "7.4%" in note, "the catalog note lost the measured non-git aggregate"
    assert "7.4%" in readme, "the README lost the measured non-git aggregate"

    # And the hook decision has to stay attached to its evidence.
    rtk_section = readme.split("### rtk:", 1)[1].split("\n### ", 1)[0]
    assert "not rewritten" in rtk_section, (
        "the README dropped the rewrite table showing that `npm test`, `curl` "
        "and `python x.py` are NOT rewritten -- which is why the hook does not "
        "deliver the only strong non-git rows"
    )

def test_doctor_reports_hooks_that_steer_at_unregistered_mcps() -> None:
    """A session hook that TELLS an agent to use an MCP is only correct while
    that MCP is registered, and this pack profile-gates most of its MCPs.

    Those two facts drift apart silently, and the cost is invisible: the
    instructions reach the model, the tools do not, and the turn is spent
    reaching for something uncallable.

    Found on the maintainer's machine 2026-08-27: ``cbm-session-reminder``,
    installed by codebase-memory-mcp itself, emitted 695 bytes of "ALWAYS use
    codebase-memory-mcp tools FIRST" naming six tools on every startup,
    resume, clear and compact -- while codebase-memory was registered on no
    provider at all.

    The doctor reports it and never rewrites it, exactly like the autostart
    check: these hooks belong to the tools that installed them.

    Two properties this pins, because getting either wrong makes the check
    useless rather than merely noisy:

    1. A hook that emits nothing is not flagged. cbm's *other* hook shells out
       to a binary and exits; its own comment says it "NEVER blocks a tool
       call". Flagging it would be a false positive.
    2. A hook that GATES itself is not flagged. Punishing the fix is worse
       than not having the check -- and the guard must be found across the
       whole body, because a gate is invoked by piping the payload into it
       (``printf ... | gate || exit 0``) and that printf is the hook asking,
       not the hook speaking. An earlier draft anchored on the first print
       construct and therefore read the guard as arriving too late, flagging
       a hook that was already correct.
    """
    doctor = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")

    assert "hookMisdirection" in doctor, (
        "the doctor no longer checks whether a session hook instructs agents "
        "toward an MCP server that is registered nowhere"
    )
    assert "registered on no provider" in doctor, (
        "the hook-misdirection warning lost the text that says WHY it fired"
    )

    # It must decide "unregistered" from the measured capability states, not
    # from a hardcoded list of server names.
    idx = doctor.index("hookMisdirection")
    prelude = doctor[:idx]
    assert "capabilityStates" in prelude and "registered_for" in prelude, (
        "the check no longer derives 'unregistered' from the doctor's own "
        "measured capability states; a hardcoded server list would rot"
    )
    assert "codebase-memory" not in doctor.split("hookMisdirection")[0][-4000:], (
        "the check appears to hardcode codebase-memory rather than walking "
        "whatever the capability states report as unregistered"
    )

    # Property 1: silent hooks are exempt.
    assert "Write-Output" in doctor and "printf" in doctor, (
        "the emit-detection that exempts hooks producing no text is gone"
    )

    # Property 2: self-gated hooks are exempt, checked across the whole body.
    assert "(exit\\s+0|return)" in doctor, (
        "the doctor no longer exempts hooks that gate themselves with a "
        "conditional early exit -- it would now warn about the very fix it "
        "asks for"
    )
    assert "$prelude" not in doctor, (
        "the gate detection is anchored on the text before the first print "
        "again; a gate invoked as `printf ... | gate || exit 0` puts a printf "
        "ahead of its own guard and is then misread as ungated"
    )

    # Reported, never repaired.
    assert "does not rewrite hooks it did not install" in doctor, (
        "the doctor no longer states that it leaves these hooks alone; this "
        "pack reports third-party hooks, it does not edit them"
    )

    # And it has to reach the JSON report, or nothing downstream can see it.
    assert "hook_misdirection" in doctor, (
        "hook misdirection is printed but never written to "
        "installed-state-doctor.json"
    )

def test_doctor_reports_pack_tools_shadowed_by_another_copy() -> None:
    """The installer records where it put each tool. Nothing checked that the
    recorded copy is the one that actually runs.

    Measured 2026-08-27: codebase-memory-mcp had been updated to 0.10.8 under
    ``%LOCALAPPDATA%\\Programs``, while ``%USERPROFILE%\\.local\\bin`` still held
    a **0.9.0** binary from six weeks earlier -- and ``.local\\bin`` came first
    on PATH, so every caller got 0.9.0, including codebase-memory's own
    discovery hook, which hardcodes that path. The update had reported success
    on every run it ever made.

    The sibling failure, found the same day, is not path order at all:
    ``headroom`` was pip-installed at **0.36.5** into Python 3.14 while the
    registered launcher belonged to Python 3.12, which had **0.35.0**. Same
    symptom -- an update that succeeds and changes nothing -- via a different
    mechanism. That one is documented rather than automated.

    Two properties keep this check useful rather than noisy:

    1. **Two copies alone is not a finding.** Several tools legitimately
       install their own launcher alongside the pack's. Only copies that
       *differ* can silently diverge, so the sizes are compared and identical
       ones are passed over.
    2. **Compared by length, not hash.** These are single-file builds, so a
       version change always moves the size, and hashing a 274 MB binary on
       every doctor run buys certainty nobody needs.

    Reported with both paths, never repaired: which copy should win is a PATH
    decision, and this pack does not reorder anyone's PATH.
    """
    doctor = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")

    assert "shadowed" in doctor, (
        "the doctor no longer checks whether a pack-installed tool is shadowed "
        "by another copy earlier on PATH"
    )
    assert "PATH resolves" in doctor, (
        "the shadowing warning lost the text naming which copy actually wins"
    )

    # Property 1: identical copies are not reported.
    assert "-eq $sizeB" in doctor or "$sizeA -eq $sizeB" in doctor, (
        "the doctor no longer skips shadowed copies that are byte-equal in "
        "length -- it will now warn about every tool that ships its own "
        "launcher next to the pack's, which is normal and not a defect"
    )

    # It has to read the recorded install location rather than guess one.
    assert "install-state.json" in doctor, (
        "the shadowing check no longer reads install-state.json, so it has "
        "nothing authoritative to compare PATH against"
    )
    assert "Get-Command" in doctor, (
        "the check no longer resolves the tool through PATH, which is the "
        "whole comparison"
    )

    # Reported, never repaired -- same rule as autostarts and third-party hooks.
    assert "does not reorder your PATH" in doctor, (
        "the doctor no longer states that it leaves PATH alone; this pack "
        "reports this condition, it does not fix it"
    )

    # And it must reach the JSON report.
    assert "shadowed_tools" in doctor, (
        "shadowed tools are printed but never written to "
        "installed-state-doctor.json"
    )

    # 2026-12-17: Git Bash (Claude Code's Bash tool and hooks) searches $HOME/bin and
    # Git's own bin folders before the Windows PATH, so Get-Command alone missed an
    # rtk 1.3.0 copy that disabled rtk_safe_hook.py. TESTS/Test-GitBashShadow.ps1
    # runs the real functions against fixture folders.
    assert "Get-UabsGitBashLeadingDirs" in doctor and "Find-UabsShadowedTools" in doctor, (
        "the shadow check no longer looks at the folders Git Bash searches first"
    )
    assert "Test-GitBashShadow.ps1" in read(ROOT / "TESTS" / "Test-Pack.ps1"), (
        "Test-Pack does not run the Git Bash shadow gate"
    )

def test_retired_marketplaces_are_unregistered_not_just_undeployed() -> None:
    """Marketplace registration is additive in every provider, and nothing ever
    removed one.

    ``Install-Provider-Starter-Settings.ps1`` only ever ADDS to
    ``extraKnownMarketplaces``. No provider removes a marketplace when the tool
    behind it is uninstalled. So a dead registration outlives its tool -- and
    it **propagates**, because Grok inherits Claude's marketplace list.

    Measured 2026-08-27: claude-mem had been uninstalled and 1.29 GB of its
    payload already reclaimed, yet ``thedotmack`` was still registered in
    Claude's ``known_marketplaces.json`` *and* ``settings.json``, still cloned
    at 140 MB, still present as four orphaned 140 MB temp clones, and had been
    synced into ``~/.grok/marketplace-cache`` -- where grok reported
    ``thedotmack (0 plugins) [error] Git sync failed: failed to lock cache``.
    The user never registered it in Grok at all.

    ``RETIRED-SKILLS.json`` already solved exactly this for skills. This is the
    same idea for marketplaces, and the safety rails have to match:

    1. **Name AND url must both match.** Removing on name alone would delete a
       marketplace someone re-pointed at their own fork.
    2. **A marketplace still backing an ENABLED plugin is never touched.** The
       point is clearing the dead, not disabling something in use.
    3. **Every edited config is backed up first.**
    """
    catalog_path = ROOT / "BUNDLED-TOOLS" / "RETIRED-PLUGINS.json"
    assert catalog_path.is_file(), (
        "BUNDLED-TOOLS/RETIRED-PLUGINS.json is gone; retired marketplaces have "
        "nothing declaring them and will accumulate again"
    )
    data = json.loads(read(catalog_path))
    retired = data.get("retired") or []
    assert retired, "RETIRED-PLUGINS.json declares no retired marketplaces"
    for e in retired:
        assert e.get("marketplace"), "a retired entry has no marketplace name"
        assert e.get("url"), (
            "retired marketplace %r has no url; name-only matching would delete "
            "a marketplace someone re-pointed at their own fork" % e.get("marketplace")
        )
        assert e.get("reason"), (
            "retired marketplace %r has no reason; a deletion list nobody can "
            "audit is how a live entry gets removed by accident" % e["marketplace"]
        )

    # A retired marketplace in a fresh-install template makes every install
    # add it and the cleanup pass remove it again, producing backup litter on
    # every identical rerun. The opt-in component may still register it when
    # explicitly requested; defaults may not.
    starter_candidates = _starter_templates()
    for entry in retired:
        needles = (entry["marketplace"].lower(), entry["url"].lower())
        bad = [
            p.relative_to(ROOT).as_posix()
            for p in starter_candidates
            if any(needle in read(p).lower() for needle in needles)
        ]
        assert not bad, (
            "retired marketplace %s is still shipped in fresh-install settings: %s"
            % (entry["marketplace"], ", ".join(bad))
        )

    # A retired marketplace MAY belong to a component the pack still ships --
    # claude-mem is opt-in behind -WithClaudeMem and its catalog entry
    # registers this very marketplace. That is only safe because the cleaner
    # skips a marketplace whose plugin is still installed or enabled. Without
    # that guard the cleanup at the end of every install would unregister what
    # the same install had just registered.
    live = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    live_repos = set()
    for c in live.get("components", []):
        gh = c.get("github") or {}
        if gh.get("owner") and gh.get("repo"):
            live_repos.add(("%s/%s" % (gh["owner"], gh["repo"])).lower())
    overlapping = []
    for e in retired:
        slug = e["url"].lower().rstrip("/")
        if slug.endswith(".git"):
            slug = slug[:-4]
        overlapping.append("/".join(slug.split("/")[-2:]) in live_repos)
    if any(overlapping):
        guard = ps_code(ROOT / "TOOLS" / "Clean-StaleState.ps1")
        assert "installed_plugins.json" in guard, (
            "a retired marketplace belongs to a component CATALOG.json still "
            "ships, but the cleaner does not check installed_plugins.json -- "
            "the install-time cleanup would unregister what the install just "
            "registered, on every single run"
        )

    cleaner = ps_code(ROOT / "TOOLS" / "Clean-StaleState.ps1")
    assert "RETIRED-PLUGINS.json" in cleaner, (
        "Clean-StaleState no longer reads RETIRED-PLUGINS.json, so retired "
        "marketplaces are declared and never acted on"
    )

    # Rail 1: url must be compared, not just the name.
    assert "Test-UabsUrlMatch" in cleaner, (
        "the cleaner no longer compares the marketplace URL before removing it "
        "-- name-only matching would delete a re-pointed fork"
    )

    # Rail 2: never remove one that still backs an enabled plugin.
    assert "enabledPlugins" in cleaner and "installed_plugins.json" in cleaner, (
        "the cleaner no longer checks both enabledPlugins and "
        "installed_plugins.json before unregistering a marketplace; it could "
        "disable something the user is actively using, or fight the installer "
        "over a component the pack still ships"
    )
    assert "still installed or enabled as" in cleaner, (
        "the cleaner lost the message explaining why a retired marketplace was "
        "left alone; a silent skip is indistinguishable from a broken check"
    )

    # Rail 3: back up before editing anyone's config.
    assert "bak-retired-" in cleaner, (
        "the cleaner edits provider config without writing a backup first"
    )

    # All three registration shapes have to be handled, or the entry survives
    # in whichever provider was skipped and syncs back into the others.
    for needle, what in (
        ("known_marketplaces", "Claude's marketplace registry"),
        ("extraKnownMarketplaces", "Claude's settings.json"),
        ("marketplace-cache", "Grok's hashed clone cache"),
        ("[marketplaces.", "Codex's config.toml tables"),
    ):
        assert needle in cleaner, (
            "the cleaner no longer handles %s; a retired marketplace left there "
            "propagates back into the providers that inherit it" % what
        )

    # Grok's cache directories are hashed, so they can only be matched by remote.
    assert ".git\\config" in cleaner or ".git/config" in cleaner, (
        "the cleaner no longer identifies Grok's hashed marketplace caches by "
        "their git remote, which is the only way to tell which one is which"
    )

def test_always_on_mcp_pins_come_from_the_catalog() -> None:
    """A version in two places is a version in the wrong place.

    ``TOOLS/Add-Reasoning-MCPs.ps1`` wires the always-on core -- context7,
    github, headroom -- onto all five providers. Until 8.6.12 it carried its
    own hardcoded ``@upstash/context7-mcp@4.0.2``, and that made the catalog
    decorative for the one npx server every provider registers.

    Proven, not assumed: 8.6.12 bumped context7 to 4.0.3 in ``CATALOG.json``,
    re-measured its capability record, and ran the full installer. Afterwards
    **all five providers were still pinned to 4.0.2** -- Claude, Codex, Grok,
    Kimi and Hermes -- because this one file had its own copy of the number.
    A catalog bump that cannot reach an installed machine is not a bump.

    The same file's own comment already said CATALOG entries "carry a version
    to check rather than only a pin to trust", which is what made the
    duplicate so easy to miss.
    """
    src = ps_code(ROOT / "TOOLS" / "Add-Reasoning-MCPs.ps1")
    migrator = ps_code(ROOT / "TOOLS" / "Migrate-HermesProfiles.ps1")
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    c7 = next((c for c in catalog["components"] if c.get("id") == "context7"), None)
    assert c7, "CATALOG.json no longer describes context7"
    declared = c7["version"]

    # It must read the catalog rather than carry its own pin.
    assert "CATALOG.json" in src, (
        "Add-Reasoning-MCPs.ps1 no longer reads CATALOG.json, so the context7 "
        "pin it writes to all five providers can drift from the catalog again"
    )
    assert "$context7Args" in src, (
        "the resolved-from-catalog context7 argument list is gone"
    )

    # The literal pin may survive ONLY as the documented fallback, and it must
    # not be what the server entry actually uses.
    entry = re.search(r"id\s*=\s*'context7'.*?\}", src, re.S)
    assert entry, "the context7 server entry is no longer recognisable"
    body = entry.group(0)
    assert "$context7Args" in body, (
        "the context7 entry stopped using the catalog-resolved arguments"
    )
    assert not re.search(r"args\s*=\s*@\(\s*'-y'\s*,\s*'@upstash/context7-mcp@", body), (
        "the context7 entry hardcodes its package pin again; bumping "
        "CATALOG.json will silently not reach any provider"
    )

    # Whatever literal remains must be a fallback, and must never be NEWER than
    # the catalog -- a fallback ahead of the catalog would install an untested
    # version whenever the catalog read fails.
    literals = re.findall(r"@upstash/context7-mcp@([0-9][0-9.]*)", src)
    for lit in literals:
        assert tuple(int(x) for x in lit.split(".")) <= tuple(
            int(x) for x in declared.split(".")
        ), (
            "the hardcoded context7 fallback (%s) is newer than the catalog "
            "declares (%s); if the catalog read fails this installs a version "
            "nothing measured" % (lit, declared)
        )

    # Hermes has a second writer for its native named profiles. It used to keep
    # the exact hardcoded 4.0.2 pin this contract removed from the AIO writer.
    assert "CATALOG.json" in migrator and "$context7Args" in migrator
    hermes_entry = re.search(r"Get-UabsCoreSpec.*?'context7'.*?\}\s*'context7'", migrator, re.S)
    assert hermes_entry and "args = $context7Args" in hermes_entry.group(0), (
        "Hermes' standalone profile migrator stopped using the Context7 args "
        "resolved from CATALOG.json"
    )
    for lit in re.findall(r"@upstash/context7-mcp@([0-9][0-9.]*)", migrator):
        assert tuple(int(x) for x in lit.split(".")) <= tuple(
            int(x) for x in declared.split(".")
        ), "Hermes carries an unmeasured Context7 fallback newer than the catalog"

    # Task bootstrap must not bypass the catalog pin with a bare uv install.
    serena = next(c for c in catalog["components"] if c.get("id") == "serena")
    spec = "serena-agent==" + serena["version"]
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    server = next(s for p in profiles["profiles"] for s in p.get("servers", []) if s["id"] == "serena")
    assert spec in serena["install_command"], "catalog installs an unpinned Serena"
    assert spec in server["auto_install"]["steps"][0]["args"], "profile bootstrap bypasses the tested Serena pin"

def test_manifest_covers_every_tracked_file() -> None:
    """``verify_manifest.py`` proves every RECORDED file exists. Nothing proved
    every existing file is recorded, and the difference hid two bugs.

    1. ``git ls-files`` **octal-quotes** any path containing a non-ASCII byte.
       An em dash came back as
       ``"0-NATIVE-REASONING/AIO-INSTRUCTION \\342\\200\\224 Compact.md"``,
       quotes included, while ``os.walk`` yielded the real name. They never
       matched, so eleven tracked files were dropped from the manifest in
       silence. Fixed with ``ls-files -z``.
    2. ``MANIFEST.json`` was skipped by bare NAME anywhere in the tree, which
       also excluded the vendored Forge manifest at
       ``BUNDLED-TOOLS/skyrim-forge/MANIFEST.json``. Now skipped only at the
       root, where it genuinely cannot hash its own output.

    Twelve tracked files were shipping unverified. Both failures are invisible
    to a verifier that only walks the manifest, which is exactly why this walks
    the other direction.

    Skipped when git is unavailable -- this suite also runs from an extracted
    archive, where there is no repository to compare against.
    """
    if not (ROOT / ".git").exists():
        return  # extracted archive: nothing to compare against
    # In a checkout a git failure (e.g. "dubious ownership") is a failure, not a
    # pass: the old bare except returned PASS for any error.
    raw = subprocess.run(
        ["git", "-C", str(ROOT), "-c", "safe.directory=" + str(ROOT), "ls-files", "-z"],
        capture_output=True, check=True,
    ).stdout

    tracked = {p for p in raw.decode("utf-8").split("\0") if p}
    tracked.discard("MANIFEST.json")
    # Root .github/ is repository plumbing that never ships (generate_manifest
    # SKIP_TOP_DIRS); recording it blocked every Dependabot action bump.
    tracked = {p for p in tracked if not p.startswith(".github/")}

    rows = json.loads(read(ROOT / "MANIFEST.json"))
    recorded = {r["path"] for r in rows}

    # The names that trigger this are non-ASCII by definition, and this
    # message is printed to a cp1252 console. Escape them, or the contract
    # dies with a UnicodeEncodeError instead of saying what is wrong -- which
    # is exactly what the first version of it did.
    def _safe(paths):
        return ", ".join(p.encode("ascii", "backslashreplace").decode("ascii")
                         for p in paths[:5])

    uncovered = sorted(tracked - recorded)
    assert not uncovered, (
        "%d tracked file(s) are absent from MANIFEST.json and therefore ship "
        "with no recorded hash; verify_manifest.py cannot see this because it "
        "only checks that recorded files exist. First few: %s"
        % (len(uncovered), _safe(uncovered))
    )

    phantom = sorted(recorded - tracked)
    assert not phantom, (
        "%d file(s) are recorded in MANIFEST.json but are not tracked; a fresh "
        "clone will fail verification with MISSING for files it never had. "
        "First few: %s" % (len(phantom), _safe(phantom))
    )

    # The generator must keep reading NUL-separated paths, or the non-ASCII
    # names silently drop out again and this contract is the only thing that
    # would have noticed.
    gen = read(ROOT / "TOOLS" / "generate_manifest.py")
    assert "'ls-files', '-z'" in gen or '"ls-files", "-z"' in gen, (
        "generate_manifest.py stopped using `git ls-files -z`; paths with a "
        "non-ASCII byte come back octal-quoted, never match the filesystem "
        "walk, and vanish from the manifest without an error"
    )

def test_a_running_mcp_binary_cannot_fail_the_whole_install() -> None:
    """Running the installer with the AI apps open used to abort everything.

    A component whose binary is currently running cannot be overwritten.
    robocopy answers that with exit code 8, ``Copy-UabsRobo`` turns exit >= 8
    into a throw, and the throw takes down the entire install:

        INSTALL FAILED
        robocopy failed exit=8 from=...uabs-extract-github-mcp-server-...

    Measured 2026-08-27 with four ``github-mcp-server`` processes alive as MCP
    servers for open Claude, Codex, Grok, Kimi and Hermes sessions -- which is
    the *ordinary* case, not an edge one. One locked file, and nothing else in
    the run completed.

    houseCARL and codebase-memory already handled this. The generic
    ``zip-extract`` branch every other component falls through to did not, and
    ``github-mcp-server`` falls through to it.

    Two properties, and the second is the one that matters:

    1. The lock is **detected** and the owning process stopped, so the update
       normally still happens. It did here: 1.10.1 -> 1.11.0 on the same run
       that had just failed.
    2. If the file still will not release, that component is **skipped with a
       warning**, not thrown. Aborting an entire install over one MCP binary
       is disproportionate, and the user cannot act on it without being told
       which file and why.
    """
    aio = ps_code(ROOT / "INSTALL-AIO.ps1")

    # The generic branch must consult the lock helpers the pack already has.
    assert "Test-UabsFileLocked" in aio, (
        "INSTALL-AIO no longer checks whether a target binary is locked before "
        "overwriting it; robocopy exit 8 will abort the whole install again"
    )
    assert "Stop-UabsProcessUsingExecutable" in aio, (
        "the installer no longer tries to stop the process holding a locked "
        "binary, so an update silently never happens"
    )

    # Property 2: skip, do not throw.
    assert "skipped-in-use" in aio, (
        "a still-locked component no longer degrades to a recorded skip; one "
        "running MCP server can take the entire install down again"
    )
    assert "Nothing else in this install was affected" in aio, (
        "the skip no longer tells the user the rest of the install survived, "
        "which is the whole difference between this and INSTALL FAILED"
    )
    assert "Close every AI app" in aio, (
        "the skip warning no longer says what to DO about it"
    )

    # The skip must be recorded, or the doctor and the state file cannot tell
    # a stale component from a current one.
    idx = aio.index("skipped-in-use")
    window = aio[max(0, idx - 600):idx + 600]
    assert "locked" in window, (
        "the skipped-in-use record does not name which files were locked, so "
        "nothing downstream can report what stayed behind"
    )

    # And the raw copy must remain the else-branch, not the default path.
    assert "Copy-UabsRobo -From $rootExtract -To $target" in aio, (
        "the generic extract no longer copies at all when nothing is locked"
    )

    # uv tool upgrades (headroom, uabs-toolbox) must stop the venv python as well
    # as the wrapper exe and degrade to skipped-in-use when an open AI app holds
    # the tool locked instead of aborting the entire install.
    pip_branch = aio.split("'pip-or-wheel' {", 1)[1].split("'skills-copy' {", 1)[0]
    assert r"Scripts\python.exe" in pip_branch
    assert "Stop-UabsProcessUsingExecutable" in pip_branch
    assert "skipped-in-use" in pip_branch and "Nothing else in this install was affected" in pip_branch

def test_an_unenabled_profile_is_never_reported_as_a_missing_tool() -> None:
    """Gating MCP servers on cost is defensible. Failing with no path forward
    is not.

    Reported by the maintainer 2026-08-27, from a real Grok transcript: the
    agent tried houseCARL and Skyrim Forge tools, both searches returned
    nothing, and it concluded "houseCARL and Forge MCP are disconnected". No
    part of the pack told anyone that both tools were *installed* and one
    command from working, or what that command was. Their words: "I don't even
    know how to change profiles on grok."

    Three separate holes, all of which had to be filled:

    1. ``skyrim-tool-router`` said "if a tool is missing, recommend install".
       houseCARL **is** installed -- following that advice tells the user to
       install what they already have.
    2. ``tool-discovery`` had one failure mode, TOOL MISSING, and no concept of
       installed-but-not-registered.
    3. ``INSTALL-AIO`` runs ``Set-McpProfile -Auto`` **only when
       ``-WorkspaceRoot`` is passed**, and ``START-HERE.bat`` never passes it.
       So on a default install the detection had never run, and the closing
       text mentioned the command without ever saying that zero profiles were
       enabled.

    The pack may absolutely keep these servers off by default. It may not leave
    the user to guess that "off" is why nothing works.
    """
    router = read(ROOT / "_CANONICAL-SKILLS" / "skyrim-tool-router" / "SKILL.md")
    discovery = read(ROOT / "_CANONICAL-SKILLS" / "tool-discovery" / "SKILL.md")
    aio = ps_code(ROOT / "INSTALL-AIO.ps1")

    # 1 + 2: both skills must name the enable command, and must distinguish the
    # two failures rather than treating everything as an install.
    for name, text in (("skyrim-tool-router", router), ("tool-discovery", discovery)):
        assert "Set-McpProfile" in text, (
            "%s never names Set-McpProfile, so an agent that finds no houseCARL "
            "or Forge tools has no way to tell the user what to do" % name
        )
        assert "not enabled" in text.lower() or "NOT ENABLED" in text, (
            "%s no longer distinguishes 'installed but not enabled for this "
            "project' from 'not installed'; it will tell users to install "
            "something they already have" % name
        )
        assert "restart" in text.lower(), (
            "%s does not say the AI app must be restarted; a running session "
            "does not pick up a newly registered MCP server, so the fix looks "
            "like it did not work" % name
        )

    # 3: the installer must report the actual state from the installed toolbox.
    # 2026-10-15 (v8.15.0): zero enabled profiles is the normal state now -- the
    # toolbox starts a task's server in the same chat -- and the owner asked for
    # a finish that hands them no command to type.
    finish = aio[aio.index("$toolboxReady = $null"):]
    finish = finish[:finish.index("Write-Host ('  Tool output: '")]
    assert "--list" in finish and "UABS_TOOLBOX_CMD" in finish, (
        "the closing text no longer reads the installed toolbox, so it cannot "
        "say whether project tools are reachable on this machine"
    )
    assert "INSTALL COMPLETE" in finish and "toolbox is missing" in finish, (
        "the installer no longer says when the on-demand toolbox is absent, which "
        "is the one state in which project tools really are unreachable"
    )
    for typed in ("TOOLS\\", ".ps1", "setx ", "/mcp"):
        assert typed not in finish, f"the closing text asks the user to type {typed!r}"


def test_every_provider_installs_from_the_canonical_tree() -> None:
    """One skill tree, read by the installer for every provider.

    Until 8.53.0 the pack shipped six generated copies of ``_CANONICAL-SKILLS``
    (3,600 files, about 50 MB) that differed only by a ``provider:`` metadata
    line, plus a fanout step that every skill edit had to remember. Forgetting
    it shipped nothing while the gate stayed green (measured 2026-08-27). The
    installer now copies straight from canonical, so an edit is the release.
    """
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "$canonSkills = Join-Path $PackRoot '_CANONICAL-SKILLS'" in installer
    assert "$srcSkills = $canonSkills" in installer, "provider skill sync does not read canonical"
    assert "COPY-TO-SKILLS-DIRECTORY" not in installer, "the installer still reads a provider skill copy"
    assert not list((ROOT / "1-TAILORED-PROVIDER-TREES").glob("*/COPY-TO-SKILLS-DIRECTORY")), (
        "a generated provider skill tree is back; the installer reads _CANONICAL-SKILLS")
    for rel in ("TOOLS/Test-Installed-State.ps1", "TOOLS/Install-SillyTavernGateway.ps1",
                "TOOLS/ponytail_mode.py", "TOOLS/verify_product.py"):
        assert "COPY-TO-SKILLS-DIRECTORY" not in read(ROOT / rel), rel
    # Forge-owned skills are authored only by their forge; a same-named
    # canonical folder would make the bundle a second owner.
    packs = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PACKS.json"))["packs"]
    forge_owned = {s.casefold() for p in packs.values() if p.get("owner") for s in p["skills"]}
    assert forge_owned, "the Forge-owned skill list is missing"
    clash = sorted(d.name for d in CANON.iterdir() if d.is_dir() and d.name.casefold() in forge_owned)
    assert not clash, "Forge-owned skills cannot be authored in the general bundle: %s" % clash
    for skill in CANON.glob("*/SKILL.md"):
        fm, _ = frontmatter(read(skill))
        assert "provider:" not in fm, "%s carries per-provider metadata nothing reads" % skill.parent.name

def test_profile_detection_sees_a_workspace_of_projects() -> None:
    """Detection scanned only the project root, and people do not work that way.

    Measured 2026-08-27 on the maintainer's Skyrim workspace: 45 mod
    directories holding **327 .esp and 5,877 .psc files**, and
    ``Set-McpProfile -Detect`` reported *"no profile markers found"* -- because
    not one marker sits at the root. Their agent then failed on missing
    houseCARL and Forge tools with nothing to suggest, which is the exact
    failure the profile system exists to prevent.

    Root-only was deliberate, and its two reasons still stand: a recursive scan
    of a large tree is slow, and it matches markers belonging to vendored
    dependencies. Neither argues for missing the *workspace* shape, where each
    immediate child is a project.

    So: root, then immediate subdirectories. **Depth 1, never recursive.**
    0.6 s on that 45-project tree, and `game-skyrim` now fires.

    Two properties, both load-bearing:

    1. **Bounded.** Depth 1 and a cap on how many children are examined, or a
       directory with thousands of entries turns `-Detect` into a stall.
    2. **Vendor directories skipped by name.** `node_modules`, `vendor`,
       `dist`, `.venv` and friends hold someone else's markers. Matching those
       is the false positive the original rule was protecting against, and
       widening the scan without this would reintroduce it.
    """
    src = ps_code(ROOT / "TOOLS" / "Set-McpProfile.ps1")

    assert "Test-UabsProfileMarkersIn" in src, (
        "the per-directory marker test was folded back into the detector, so "
        "detection can only look at one directory again"
    )

    # Property 1: bounded, and explicitly not recursive.
    #
    # Bound the assertion to the CHILD ENUMERATION, not to the file. A first
    # draft accepted any "Select-Object -First" anywhere -- and the marker test
    # a few lines above uses "Select-Object -First 1" for its glob probe, so
    # deleting the real cap still passed. An assertion satisfied by an
    # unrelated line is decoration.
    idx = src.find('-Directory')
    assert idx != -1, "the immediate-child directory enumeration is gone"
    enum = src[idx:idx + 400]
    cap = re.search(r"Select-Object\s+-First\s+(\d+)", enum)
    assert cap and int(cap.group(1)) > 1, (
        "child-directory enumeration is unbounded; a folder with thousands of "
        "entries would stall -Detect. Found: %r" % enum[:200]
    )
    assert "-Recurse" not in src.split("Test-UabsProfileDetected")[-1][:2000], (
        "detection went recursive; that is slow on a large tree and matches "
        "markers inside vendored dependencies"
    )

    # Property 2: vendored trees are skipped by name.
    assert "UabsDetectSkipDirs" in src, (
        "the vendored-directory skip list is gone; detection will now match a "
        "dependency's markers, which is why the scan was root-only to begin with"
    )
    for vendor in ("node_modules", "vendor", ".venv"):
        assert vendor in src, (
            "%r is no longer skipped during detection; a marker inside it "
            "belongs to someone else's code" % vendor
        )

    # The reason has to survive, or the next reader re-narrows this. Read the
    # RAW file: ps_code() strips comments on purpose, so the explanation is
    # invisible to it -- and the explanation is exactly what is being pinned.
    raw = read(ROOT / "TOOLS" / "Set-McpProfile.ps1")
    assert "workspace" in raw.lower(), (
        "the comment explaining WHY detection looks one level down is gone; "
        "without it this reads as an accidental widening and gets reverted"
    )
    assert "327" in raw or "5,877" in raw or "45 mod" in raw, (
        "the measurement that motivated the change is gone from the source; "
        "'looks one level down' without the tree it was measured on is folklore"
    )

def test_a_machine_controlling_server_is_never_swept_by_calling_its_tools() -> None:
    """The capability sweep would have driven the operator's desktop.

    TOOLS/measure_mcp_capability.py calls EVERY tool a server advertises, with
    arguments synthesized from each tool's own schema. That is the right idea
    against a web API. windows-mcp advertises Click, Type, Shortcut, PowerShell,
    Registry, Clipboard, MultiEdit, Process, App and FileSystem.

    Its only protection was MUTATING_HINTS, a blocklist of name fragments --
    "create", "delete", "push", "merge" and friends. Every one of those is a verb
    a REST API would use. Not one of them matches `Click` or `Registry`, so the
    sweep sailed straight through, and this was measured on 2026-08-27 rather
    than reasoned about: the run called FileSystem, Snapshot, Scrape,
    DisplayInventory and Wait for real. FileSystem takes mode:enum and the
    synthesizer picks enum[0]. That happened to be "read". Had upstream listed
    the enum as ["write", "read", ...] the sweep would have written a file. The
    safety of that call rested on the ordering of somebody else's enum.

    So two things are pinned here:

    1. The refusal is driven by CATALOG data (`controls_machine`), not by
       guessing at spellings. A blocklist fails open on the name nobody
       predicted, which is exactly what happened, and this file already knows
       that -- the same script's environment handling was converted to an
       allowlist for the same reason.
    2. The refusal happens BEFORE any tool is called, and names the read-only
       tool that answers the same question.
    """
    src = read(ROOT / "TOOLS" / "measure_mcp_capability.py")

    assert "controls_machine" in src, (
        "the capability sweep no longer asks whether a server drives the "
        "machine; it will call Click, Type, PowerShell and Registry against a "
        "live desktop with synthesized arguments"
    )

    # The guard has to run before measure(), or it guards nothing.
    guard = src.index("if controls_machine(component_id)")
    call = src.index("record = measure(")
    assert guard < call, (
        "the desktop-control refusal runs after measure(); by then every tool "
        "has already been called"
    )

    # It must be a catalog lookup, not a name heuristic.
    assert "CATALOG.json" in src and 'component.get("controls_machine")' in src, (
        "controls_machine stopped being read from CATALOG.json -- a heuristic "
        "over tool names is the blocklist this replaced"
    )

    # And the catalog has to actually mark the one server that needs it.
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    win = [c for c in catalog["components"] if c["id"] == "windows-mcp"]
    assert win, "windows-mcp left the catalog"
    assert win[0].get("controls_machine") is True, (
        "windows-mcp is no longer flagged controls_machine, so the sweep will "
        "call Click, Type, PowerShell and Registry on the operator's desktop"
    )


def test_desktop_control_can_never_be_switched_on_by_detection() -> None:
    """-Auto must not be able to reach a profile that can type and run shells.

    Every other profile earns its place from a marker on disk: a pyproject.toml
    means code-intel is useful, ModOrganizer.ini means houseCARL is. There is no
    file whose presence is evidence that an operator wants an agent clicking
    their mouse, so the windows profile carries no markers at all and the
    reasoning is written down next to it -- without that note the empty block
    reads like an oversight and the next person helpfully fills it in.
    """
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    win = [p for p in profiles["profiles"] if p["id"] == "windows"]
    assert win, "the windows profile is gone"
    win = win[0]

    detect = win.get("detect") or {}
    for key in ("files", "globs", "json"):
        assert not detect.get(key), (
            "the windows profile grew a %s detection marker. -Auto would then "
            "enable keyboard, mouse, PowerShell and registry control because a "
            "directory looked a certain way." % key
        )
    assert win.get("detect_note"), (
        "the note explaining why detection is empty is gone; the next reader "
        "will treat the empty block as an omission and fill it in"
    )

    server = win["servers"][0]
    assert server["id"] == "windows-mcp"
    assert not server.get("key"), "windows-mcp must stay keyless"
    cost = server.get("measured_cost") or {}
    assert cost.get("schema_bytes") == 22088 and cost.get("tools") == 20, (
        "the windows-mcp cost figures changed without a re-measurement; run "
        "TOOLS/Measure-McpSchemaCost.ps1 -Command 'uvx windows-mcp@0.8.5 serve'"
    )
    # Pinned, for the reason every other npx/uvx entry here is pinned.
    assert any("@" in str(a) for a in server["args"]), (
        "windows-mcp lost its version pin; an unpinned uvx server can change "
        "its tool surface mid-session"
    )


def test_the_schema_cost_tool_does_not_send_a_byte_order_mark() -> None:
    """All measurement frames use the strict UTF-8 Python transport now."""
    code = ps_code(ROOT / "TOOLS" / "Measure-McpSchemaCost.ps1")
    assert "mcp_handshake.py" in code
    assert "ProcessStartInfo" not in code and "Start-Sleep" not in code
    probe = read(ROOT / "TOOLS" / "mcp_handshake.py")
    assert 'encoding="utf-8"' in probe and 'encoding="utf-8-sig"' not in probe
    assert probe.index("initialized = wait_for(1, deadline)") < probe.index('"method": "tools/list"')
    assert "BaseStream" in read(ROOT / "TOOLS" / "Measure-McpSchemaCost.ps1")


def test_mcp_proofs_do_not_require_a_python_path_alias() -> None:
    """The AIO can own a working Python while `python` is absent from PATH.

    This happened on the maintainer machine after a successful all-provider
    install: Hermes and Skyrim Forge both had runnable venv interpreters, but
    `Test-McpHandshake.ps1` did `(Get-Command python -ErrorAction Stop)` and
    therefore failed before it sent one MCP frame. The full pack gate made the
    same assumption. A fresh winget Python install can also expose `py` before
    the current process sees a `python` PATH update.

    Resolve and execute a real interpreter once in the shared helper. The two
    proofs must use that helper rather than reintroducing launcher assumptions.
    """
    common = ps_code(ROOT / "TOOLS" / "UABS-Common.ps1")
    probe = ps_code(ROOT / "TOOLS" / "Test-McpHandshake.ps1")
    pack = ps_code(ROOT / "TESTS" / "Test-Pack.ps1")
    profile = ps_code(ROOT / "TOOLS" / "Set-McpProfile.ps1")
    writer = ps_code(ROOT / "TOOLS" / "UABS-Mcp-Write.ps1")

    assert "function Get-UabsPythonExecutable" in common
    for evidence in ("SKYRIM_FORGE_PYTHON", "Get-Command py", "hermes\\hermes-agent\\venv"):
        assert evidence in common, "shared Python resolver lost fallback: %s" % evidence
    assert "Get-UabsPythonExecutable" in probe and "Get-UabsPythonExecutable" in pack
    gate = ps_code(ROOT / "TOOLS" / "Install-Completeness-Gate.ps1")
    assert "$python = Get-UabsPythonExecutable" in gate, (
        "hook installer must resolve sys.executable, not persist a WindowsApps launcher"
    )
    assert "Set-UabsGrokCompatCells -HooksOnly" in gate, (
        "standalone Grok hook repair leaves incompatible inherited Claude duplicates active"
    )
    assert "Get-UabsGrokHookIssues" in ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1"), (
        "the doctor no longer checks effective Grok hook discovery"
    )
    assert profile.index("UABS-Common.ps1") < profile.index("UABS-Mcp-Write.ps1"), (
        "profile routing does not load the shared Python resolver before its writer"
    )
    expand = writer.split("function Expand-UabsTemplate", 1)[1].split("\nfunction ", 1)[0]
    assert "Get-UabsPythonExecutable" in expand and "$out -ieq 'python'" in expand, (
        "profile commands again write a bare Python alias instead of the resolved executable"
    )
    assert "Get-Command python -ErrorAction Stop" not in probe, (
        "the live MCP proof again hard-requires a `python` PATH alias"
    )
    assert "\\s{4,6}-" in read(ROOT / "TOOLS" / "Test-McpHandshake.ps1"), (
        "the Hermes handshake reader accepts only the old six-space sequence "
        "indent; current ruamel config launches every MCP with no arguments"
    )
    handshake = read(ROOT / "TOOLS" / "Test-McpHandshake.ps1")
    assert "ContainsKey('enabled')" in handshake and "ContainsKey('disabled')" in handshake, (
        "the JSON handshake reader launches servers the provider marks disabled"
    )
    assert "enabledLine" in handshake and "Value -eq 'false'" in handshake, (
        "the TOML handshake reader launches servers the provider marks disabled"
    )


def test_versioned_online_tools_pin_the_same_version_offline() -> None:
    """OnlineLatest and Full-Offline must not install different releases."""
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    components = {c["id"]: c for c in catalog["components"]}

    headroom = components["headroom"]
    assert headroom["version"] in headroom["pip_spec"]
    assert headroom["version"] in headroom["offline_asset"]
    # OnlineLatest downloads a GitHub asset from the catalog release_tag, else
    # from upstream "latest" -- an untested release. Every asset-matched
    # component pins its tag (RTK derives its tag from version).
    for comp in catalog["components"]:
        if comp.get("github") and comp.get("asset_match") and comp["id"] != "rtk":
            assert comp.get("release_tag") and comp["version"] in comp["release_tag"], (
                f"{comp['id']} would install upstream latest instead of its tested {comp.get('version')}"
            )
    installer = ps_code(ROOT / "INSTALL-AIO.ps1")
    assert "else { '[mcp]' }" in installer and '$wheelSpec = $asset + $extras' in installer, (
        "the bundled Headroom wheel is installed without its MCP dependencies"
    )
    assert "Get-Command uv" in installer and "tool','install','--force" in installer, (
        "Headroom has no uv fallback when Windows exposes no base Python launcher"
    )
    assert installer.index("if ($uv)") < installer.index("pip install $asset"), (
        "pip is preferred over uv again, so a successful install can leave an older "
        "headroom.exe earlier on PATH"
    )
    assert "tool dir --bin" in installer and "$hrInstalled" in installer, (
        "the installer does not record the Headroom executable uv actually installed"
    )
    assert "Stop-UabsProcessUsingExecutable $activeHeadroom.Source" in installer, (
        "a running Headroom MCP can lock its own entrypoint and defeat the uv upgrade"
    )
    common = ps_code(ROOT / "TOOLS" / "UABS-Common.ps1")
    bootstrap = ps_code(ROOT / "TOOLS" / "Ensure-Provider-CLIs.ps1")
    assert "function Refresh-ProcessPath" in common, (
        "Headroom calls Refresh-ProcessPath but the shared installer scope does not define it"
    )
    assert "function Refresh-ProcessPath" not in bootstrap, (
        "the PATH refresh helper drifted back into one caller instead of shared scope"
    )

    codeburn = components["codeburn"]
    assert codeburn["version"] in codeburn["npm_spec"], (
        "CodeBurn's catalog version does not constrain the npm install"
    )
    assert codeburn["npm_integrity"].startswith("sha512-") and len(codeburn["npm_integrity"]) > 80
    assert codeburn["npm_args"] == ["--ignore-scripts"]
    browser = components["playwright-cli"]
    assert browser["npm_spec"] == "@playwright/cli@" + browser["version"]
    assert browser["npm_args"] == ["--ignore-scripts"] and not browser.get("mcp")
    assert len(browser["npm_integrity"]) > 80
    assert "'playwright-cli'" in installer
    assert components["housecarl"]["release_tag"] == "v" + components["housecarl"]["version"]


def test_github_auth_guidance_matches_the_official_oauth_binary() -> None:
    """The official binary no longer requires a PAT on github.com."""
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    github = next(c for c in catalog["components"] if c["id"] == "github-mcp-server")
    note = github["scope_note"].lower()
    writer = read(ROOT / "TOOLS" / "Add-Reasoning-MCPs.ps1")

    assert github.get("api_key_optional") is True
    assert github.get("auth_mode") == "built-in-oauth-or-optional-pat"
    assert "no pat is required" in note and "browser authorization" in note
    assert "both servers work without one, with lower limits" not in writer
    assert "opens browser oauth" in writer.lower(), (
        "the installer no longer tells a keyless user how official GitHub OAuth starts"
    )


def test_fresh_codex_home_exists_before_instruction_copy() -> None:
    """Codex skills live outside CODEX_HOME, so they cannot create it for us.

    No instruction file is copied any more (the starter templates are retired);
    the provider home is still created in the skills loop, and the instruction
    writer creates a missing parent folder before its first write.
    """
    src = ps_code(ROOT / "INSTALL-AIO.ps1")
    loop = re.search(
        r"\$providerHome\s*=\s*Get-UabsProviderHome.*?"
        r"New-Item\s+-ItemType\s+Directory\s+-Force\s+-Path\s+\$providerHome",
        src,
        re.S,
    )
    assert loop, (
        "the provider home is not created in the skills loop; "
        "Codex fails because its skills are written to ~/.agents instead"
    )
    common = ps_code(ROOT / "TOOLS" / "UABS-Common.ps1")
    writer = re.search(r"function Write-UabsInstructionFile \{.*?\n\}", common, re.S)
    assert writer and "New-Item -ItemType Directory -Force -Path $dir" in writer.group(0), (
        "the instruction writer no longer creates a missing provider home before writing"
    )


def test_profile_repair_and_frontend_detection_are_default() -> None:
    """Installer reruns repair owned scopes without enabling browser tools for any Node repo."""
    installer = ps_code(ROOT / "INSTALL-AIO.ps1")
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    writer = ps_code(ROOT / "TOOLS" / "Set-McpProfile.ps1")
    web = next(p for p in profiles["profiles"] if p["id"] == "web")

    assert "@('-Repair', '-Providers'" in installer
    assert installer.index("@('-Repair', '-Providers'") < installer.index("@('-Auto', '-Path'")
    assert "ParameterSetName = 'Repair'" in writer and "& $PSCommandPath @invoke" in writer
    assert "Providers = @($job.Providers)" in writer
    assert "Test-UabsServerDeclared -Path $target.Path" in writer
    assert "package.json" not in web["detect"].get("files", [])
    probes = web["detect"].get("json_has_any", [])
    names = {name for probe in probes for name in probe.get("names", [])}
    assert {"vite", "react", "vue", "svelte"} <= names
    assert "json_has_any" in writer


def test_new_creative_skills_are_pinned_and_single_writer() -> None:
    """Image-to-3D and UI craft keep immutable provenance and one bundle writer."""
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    impeccable = next(c for c in catalog["components"] if c["id"] == "impeccable")
    installer = ps_code(ROOT / "INSTALL-AIO.ps1")
    read(CANON / "THIRD-PARTY-NOTICES.md")  # must exist
    # 2026-12-01: AssetForge owns img2threejs and its own installer links the
    # real skill as `img2threejs` into every app. A bundle pointer of the same
    # name collided with that link and aborted the install, so it is retired.
    assert not (CANON / "img2threejs").exists(), "the img2threejs pointer is back; AssetForge owns the skill"
    assert "npx img2threejs install" in read(CANON / "ai-tooling-stack" / "SKILL.md")
    ui_skill = read(CANON / "impeccable" / "SKILL.md")
    assert impeccable["version"] == "3.6.1" and impeccable["skill_version"] == "4.1.3"
    assert impeccable["skill_asset_sha256"] == "fdcb41a24ddfb613786e3141bc7bb8466a406ffbd437a2e302f4ca70181bed9f"
    assert impeccable["npm_integrity"].startswith("sha512-")
    assert impeccable["npm_args"] == ["--omit=optional", "--ignore-scripts"]
    assert "view $comp.npm_spec dist.integrity" in installer and "blocked-integrity" in installer
    assert re.search(r"(?m)^\s+version:\s*4\.1\.3\s*$", ui_skill)
    assert not (CANON / "impeccable" / "scripts" / "pin.mjs").exists()
    routing = read(CANON / "impeccable" / "reference" / "routing.md")
    assert "scripts/detect.mjs --json" in routing and "no network, no npx" in routing


def test_skill_discovery_is_search_only() -> None:
    """The catalog finder can discover candidates but cannot mutate managed skill homes."""
    skill = read(CANON / "writing-skills" / "references" / "skill-discovery" / "GUIDE.md")
    wrapper = ps_code(CANON / "writing-skills" / "references" / "skill-discovery" / "scripts" / "find-skills.ps1")
    assert "skills@1.5.23" in wrapper and "'find'" in wrapper
    assert "DISABLE_TELEMETRY" in wrapper and "DO_NOT_TRACK" in wrapper
    assert not re.search(r"['\"](?:add|update|remove|experimental_sync)['\"]", wrapper)
    for command in ("skills add", "skills update", "skills remove", "skills experimental_sync"):
        assert command in skill, f"discovery skill does not forbid {command}"


def test_outdated_hermes_npm_duplicates_are_removed_only_after_current_install() -> None:
    """A successful update must not leave its former Hermes-private copy behind."""
    installer = ps_code(ROOT / "INSTALL-AIO.ps1")
    start = installer.index("function Remove-UabsOutdatedHermesNpmDuplicate")
    end = installer.index("function Remove-UabsGlobalMcpRegistration", start)
    repair = installer[start:end]

    assert "Get-UabsNpxPackageBase" in repair
    assert "$activeVersion -ne $expectedVersion" in repair
    assert "([version]$legacyVersion) -ge ([version]$activeVersion)" in repair, (
        "the repair can remove an equal or newer Hermes-private package"
    )
    assert "[StringComparison]::OrdinalIgnoreCase" in repair, (
        "the repair can mistake the active Hermes npm root for another Windows path"
    )
    assert "'uninstall', '-g', $packageName" in repair

    branch = installer.split("'npx-or-npm'", 1)[1].split("'pip-or-wheel'", 1)[0]
    installed = branch.index("if ($npmCurrent -or (Invoke-UabsNative $npm.Source $npmArgs))")
    cleanup = branch.index("Remove-UabsOutdatedHermesNpmDuplicate")
    assert installed < cleanup, "legacy cleanup runs before the exact current package exists"


def test_global_scope_guard_is_safe_and_wired() -> None:
    """A tool's installer registers its MCP server machine-wide, so every chat loads it.

    2026-10-15: RimWorldForge, AvatarForge and Melty sat in every Claude chat and
    the doctor, which only knew catalog components, said nothing. The guard parks
    by what an entry LAUNCHES (never a name alone), never touches the always-on
    core, and the installer, the doctor and the profile CLI share the same rules.
    """
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    guard = profiles["global_scope_guard"]
    ids = [rule["id"] for rule in guard["rules"]]
    assert len(ids) == len(set(ids)), "duplicate guard rule ids"
    profile_ids = {p["id"] for p in profiles["profiles"]}
    for rule in guard["rules"]:
        assert rule["id"] not in {"context7", "headroom"}, f"{rule['id']} is always-on core and must never be parked"
        assert rule["match"] and all(len(m) >= 6 for m in rule["match"]), (
            f"{rule['id']}: a short match literal would park unrelated servers"
        )
        if rule.get("profile"):
            assert rule["profile"] in profile_ids, f"{rule['id']} names a profile that does not exist"
        assert rule.get("only_if") in (None, "gh-ready"), f"{rule['id']}: unknown condition"

    installer = ps_code(ROOT / "INSTALL-AIO.ps1")
    assert "@('-Park', '-Providers', $providerList" in installer, "the installer never parks leaked servers"
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "Find-UabsGlobalScopeLeaks" in doctor, "the doctor cannot see a leaked server"
    reasoning = read(ROOT / "TOOLS" / "Add-Reasoning-MCPs.ps1")
    assert "Test-UabsGithubMcpParked" in reasoning, "a refresh would re-add the GitHub server the guard parks"
    # The handshake step throws when an expected always-on server is not registered, so it
    # must use the same answer as the registrar or the install fails on gh-ready machines.
    handshake = installer.split("$coreMcp = @()", 1)[1].split("foreach ($prov in $Providers)", 1)[0]
    assert "Test-UabsGithubMcpParked" in handshake, "the install handshake expects a GitHub server the registrar skips"
    pack = read(ROOT / "TESTS" / "Test-Pack.ps1")
    for gate in ("Test-McpPark.ps1", "Test-NpmDuplicate.ps1", "Test-AiHistoryBackup.ps1", "Test-VersionProbes.ps1"):
        assert gate in pack, f"Test-Pack does not run {gate}"


def test_history_backup_never_deletes_and_retention_is_raised() -> None:
    """BleachBits wiped a provider session folder; Claude Code also deletes after 30 days."""
    script = ps_code(ROOT / "TOOLS" / "Backup-AiHistory.ps1")
    for forbidden in ("/MIR", "/PURGE", "/MOV", "Remove-Item", "Move-Item"):
        assert forbidden not in script, f"the history backup can delete or move files: {forbidden}"
    assert "/XO" in script, "an older source file could replace a newer archived copy"
    settings = json.loads(read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Claude" / "COPY-TO-PROVIDER-HOME" / "settings.json"))
    days = settings.get("cleanupPeriodDays")
    # 0 would disable transcript persistence altogether; the 30-day default lost this project's history.
    assert isinstance(days, int) and days >= 90, f"Claude transcript retention is {days!r}"
    assert "Backup-AiHistory.ps1" in ps_code(ROOT / "INSTALL-AIO.ps1"), "the installer never runs the history backup"


def test_claude_starter_keeps_skill_descriptions_listed() -> None:
    """Claude Code keeps every skill name but drops descriptions past 1% of the context
    window, least-used first. On the maintainer's machine that budget listed only 97
    of 165 descriptions; skyrim-crash-diagnostics and tool-discovery lost theirs."""
    settings = json.loads(read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Claude" / "COPY-TO-PROVIDER-HOME" / "settings.json"))
    fraction = settings.get("skillListingBudgetFraction")
    assert isinstance(fraction, (int, float)) and 0.02 <= fraction <= 0.05, f"Claude skill listing budget is {fraction!r}"
    assert "skillListingBudgetFraction" in read(ROOT / "docs" / "GUIDE.md"), "README does not explain the raised skill listing budget"


def test_batch_launchers_drop_incompatible_powershell_module_roots() -> None:
    """A cmd boundary must not feed PowerShell 7 modules to Windows PowerShell."""
    batches = sorted(ROOT.glob("*.bat"))
    launchers = []
    for path in batches:
        text = read(path)
        match = re.search(r"(?im)^.*\bpowershell(?:\.exe)?\b.*$", text)
        if not match:
            continue
        launchers.append(path)
        prefix = text[: match.start()]
        assert re.search(r'(?im)^\s*set\s+"PSModulePath="\s*$', prefix), (
            "%s launches Windows PowerShell with an inherited module path; "
            "PowerShell 7/Codex can shadow Microsoft.PowerShell.Utility and "
            "remove Get-FileHash" % path.relative_to(ROOT).as_posix()
        )
    assert launchers, "no shipped batch-to-PowerShell launchers were checked"


def test_pack_gate_does_not_write_persistent_environment() -> None:
    gate = read(ROOT / "TESTS" / "Test-Pack.ps1")
    assert not re.search(r"SetEnvironmentVariable\(\s*['\"]HOUSECARL_MCP", gate), (
        "the pack gate writes the user's persistent houseCARL environment"
    )
    assert "$env:HOUSECARL_MCP = $liveExe" in gate, (
        "the houseCARL resolver fixture is no longer isolated to the test process"
    )
    assert not re.search(r"&\s+python(?:\.exe)?\b", gate, re.IGNORECASE), (
        "the pack gate bypasses Get-UabsPythonExecutable and requires bare python on PATH"
    )


def test_release_assets_are_digest_checked_before_cache_reuse() -> None:
    """A reused GitHub asset name must not make an old binary look current."""
    common = ps_code(ROOT / "TOOLS" / "UABS-Common.ps1")
    installer = ps_code(ROOT / "INSTALL-AIO.ps1")
    installer_raw = read(ROOT / "INSTALL-AIO.ps1")
    updater = ps_code(ROOT / "TOOLS" / "Update-From-GitHub.ps1")
    doctor = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    gate = read(ROOT / "TESTS" / "Test-ReleaseAssetCache.ps1")
    pack_gate = read(ROOT / "TESTS" / "Test-Pack.ps1")

    assert "function Test-UabsReleaseAssetFile" in common
    assert "function Save-UabsReleaseAsset" in common
    assert "Get-FileHash" in common and "RequireDigest" in common
    assert "Move-Item -LiteralPath $part" in common and ".part-" in common

    asset_path = installer_raw.split("function Get-ComponentAssetPath", 1)[1].split(
        "# ---------- Skills", 1
    )[0]
    assert "Save-UabsReleaseAsset" in asset_path and "-ReuseValid" in asset_path
    assert "Length -lt 1000" not in asset_path, (
        "OnlineLatest again trusts a reused filename plus a nontrivial byte count"
    )
    assert "Save-UabsReleaseAsset" in updater, (
        "the component updater bypasses the shared release-asset integrity boundary"
    )

    zip_branch = installer.split("'zip-extract'", 1)[1].split("'skills-git'", 1)[0]
    for evidence in ("Install-UabsRtkExecutable", "-Source (Join-Path $rootExtract $comp.exe_rel)", "-ExpectedVersion $comp.version"):
        assert evidence in zip_branch, "zip installer lost version proof: %s" % evidence
    assert asset_path.count("Get-UabsComponentGitHubRelease -Comp $Comp") == 2
    assert "Get-UabsComponentGitHubRelease -Comp $comp" in updater
    assert "Get-UabsRtkFallbackAsset" in asset_path
    transaction = common.split("function Install-UabsRtkExecutable", 1)[1].split("function Get-UabsReleaseAsset", 1)[0]
    assert transaction.index("Get-UabsRtkVersion -Path $Source") < transaction.index("Copy-Item")
    assert "[IO.File]::Replace" in transaction and "$backup" in transaction
    for evidence in ("catalog tag", "poisoned RTK fallback", "wrong RTK candidate", "post-check did not roll back RTK"):
        assert evidence in gate, "missing runnable RTK regression: %s" % evidence
    assert "Get-Command rtk" in doctor and "$rtkComponent.version" in doctor
    assert "rtk_runtime" in doctor, "doctor report omits the active RTK path/version"

    assert "same-size stale cache" in gate and "last known-good cache" in gate
    assert "Test-ReleaseAssetCache.ps1" in pack_gate, (
        "the focused cache regression exists but the full pack gate never runs it"
    )


def test_installed_state_doctor_keeps_provider_probes_local() -> None:
    """Hermes --version fetches upstream; a local doctor must never call it."""
    doctor = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    provider_probe = doctor.split("foreach($provider in $Providers)", 1)[1].split(
        "$providerHome=Get-UabsProviderHome", 1
    )[0]
    bootstrap = ps_code(ROOT / "TOOLS" / "Ensure-Provider-CLIs.ps1")
    probe_pattern = (
        r"if\s*\(\$provider\s+-eq\s+'Hermes'\)\s*\{[^{}]*"
        r"&\s+\$exe\s+--help\b[^{}]*\}\s*else\s*\{[^{}]*"
        r"&\s+\$exe\s+--version\b[^{}]*\}"
    )
    assert re.search(probe_pattern, bootstrap, re.DOTALL), "bootstrap must also use the local Hermes probe"
    assert re.search(
        probe_pattern,
        provider_probe,
        re.DOTALL,
    ), (
        "provider probes must keep Hermes local while using literal arguments that Windows PowerShell 5.1 preserves"
    )
    assert "@probeArgs" not in provider_probe, (
        "a one-item array emitted by if collapses to a string in Windows PowerShell 5.1; "
        "splatting it passes the option one character at a time"
    )


def test_bash_sees_the_same_tool_names_as_windows_shells() -> None:
    """Git bash builds its own PATH, so a forge shim or toolbox that answers by
    name in cmd/PowerShell used to fail in `bash -c` (the mode tool calls use).
    An agent then reported the shims as broken and fell back to `cmd //c`. The
    installer writes a generated snippet and points BASH_ENV at it; the doctor
    checks it and the prompts must not teach the workaround."""
    script = ROOT / "TOOLS" / "Set-BashToolPath.ps1"
    assert script.is_file(), "the bash tool-path writer is missing"
    text = read(script)
    for needle in (
        "# >>> uabs tool path >>>",
        "# <<< uabs tool path <<<",
        "SetEnvironmentVariable('BASH_ENV'",
        "bash-tool-path.sh",
    ):
        assert needle in text, f"Set-BashToolPath.ps1 lost {needle!r}"
    # Appending keeps bash coreutils ahead of a Windows folder with the same name.
    assert 'PATH="${PATH}:$_uabs_dir"' in text, "entries must be appended, never prepended"
    assert "PATH=\"$_uabs_dir:${PATH}\"" not in text, "prepending lets a Windows folder shadow a coreutil"
    # RegexOptions must be passed explicitly: -match cannot cross the newline
    # between the markers, so every run appended another copy of the block.
    assert "RegexOptions]::Singleline" in text, "the marker block must be matched across newlines"

    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "TOOLS\\Set-BashToolPath.ps1" in installer, "the installer never writes the bash tool path"

    doctor = ps_code(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "Set-BashToolPath.ps1" in doctor and "BASH TOOL PATH: OK" in doctor, (
        "the doctor must verify bash resolves the user PATH"
    )

    # The wrong claim sent an agent to `cmd //c` for tools that work directly.
    for path in sorted((ROOT / "PROMPTS").glob("*.txt")):
        prompt = read(path)
        assert "forge shims can mangle paths" not in prompt, f"{path.name} still teaches the wrong cause"
        assert "Under git-bash use `cmd //c" not in prompt, f"{path.name} still teaches the workaround"


def test_public_skyrim_workflow_requires_product_and_presentation_quality() -> None:
    """The default route must not stop at a technically valid archive."""
    development = read(ROOT / "_CANONICAL-SKILLS" / "skyrim-mod-development" / "SKILL.md")
    publishing = read(ROOT / "_CANONICAL-SKILLS" / "skyrim-nexus-publishing" / "SKILL.md")
    router = read(ROOT / "_CANONICAL-SKILLS" / "skyrim-tool-router" / "SKILL.md")
    forge = read(ROOT / "_CANONICAL-SKILLS" / "skyrim-forge" / "SKILL.md")
    release = read(ROOT / "_CANONICAL-SKILLS" / "release-checklist" / "SKILL.md")

    assert "Player experience and visual direction" in development
    assert "real player-facing interaction and final visual system" in development
    assert "Player-facing menu, HUD, preview, or visual polish" in router
    # Forge owns its skill's wording (6.15.0 dropped the "Player-facing quality gate"
    # heading and kept the rule in its routing table); the contract is the route.
    assert "visual-verification" in forge, "Forge's skill no longer sends visual work to visual-verification"
    assert "NEXUS-MEDIA-PLAN.md" in publishing
    assert "crop-safe 16:9 hero" in publishing
    assert "Never present concept art or generated imagery as an in-game result" in publishing
    assert "## 0. Prove the public surface" in release
    assert "actual image pixels" in release


def test_impeccable_hold_records_a_real_engine_audit() -> None:
    """The impeccable hold must be evidence, not a memory of a release note.

    CLI 4.x moved the detector into a compiled engine the bundle cannot patch.
    The catalog has to say what was actually measured, and the measurement has
    to be rerunnable, so a later maintainer can settle the question in one
    command instead of re-deriving it.
    """
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    entry = next(c for c in catalog["components"] if c["id"] == "impeccable")
    hold = entry.get("compatibility_hold", "")
    assert "audit-impeccable-engine.py" in hold, "the impeccable hold does not point at its audit tool"
    assert "0.1.5" in hold and "malformed" in hold, (
        "the impeccable hold no longer records which engine version was measured and what leaked"
    )
    assert entry["version"] == "3.6.1" and entry["skill_version"] == "4.1.3", (
        "the audited pinned pair changed without a re-audit"
    )
    audit = read(ROOT / "TOOLS" / "audit-impeccable-engine.py")
    for fixture in ("malformed-script", "malformed-style", "control"):
        assert fixture in audit, f"the engine audit lost its {fixture} fixture"
    assert "marketing-buzzword" in audit, "the audit no longer checks the finding the fixtures assert"


def test_public_copy_is_version_proof() -> None:
    """Locked public pages cannot be fixed by an agent after they ship.

    Nexus, Steam and itch copy is re-typed by hand, so a version number in the
    description is a manual edit every release - and a wrong number the moment
    someone forgets. The rule has its own skill, and both presentation skills
    point at it.
    """
    durability = read(CANON / "release-checklist" / "references" / "public-copy-durability.md")
    publishing = read(CANON / "skyrim-nexus-publishing" / "SKILL.md")
    release = read(CANON / "release-checklist" / "SKILL.md")

    # The split the whole rule rests on: editable later, or not.
    assert "Platform-locked pages" in durability, "the durability skill lost the locked/editable split"
    assert "Agent-editable surfaces" in durability, "the durability skill no longer names the editable surfaces"
    # The concrete prohibitions, not just the sentiment.
    assert "No version numbers in the title, summary, description body, or alt text" in durability
    assert 'No "latest"' in durability
    assert "changelog section" in durability and "version field" in durability
    assert "media re-upload" in durability, "the cost of baking a version into locked media is gone"

    assert "public-copy-durability" in publishing and "media re-upload" in publishing, (
        "the Nexus page contract no longer requires version-proof copy"
    )
    assert "public-copy-durability" in release, (
        "the public-surface gate no longer checks version-proof copy"
    )


def test_portable_skill_routing_does_not_require_superpowers_prefix() -> None:
    """Grok and other un-namespaced runtimes fail `superpowers:skill-name` lookups."""
    using = read(CANON / "using-superpowers" / "SKILL.md")
    debug = read(CANON / "systematic-debugging" / "SKILL.md")
    discovery = read(CANON / "tool-discovery" / "SKILL.md")
    writing = read(CANON / "writing-skills" / "SKILL.md")
    windows = read(CANON / "windows-workspace-ops" / "SKILL.md")
    nexus = read(CANON / "skyrim-nexus-publishing" / "SKILL.md")
    fleet = read(CANON / "github-fleet-maintenance" / "SKILL.md")

    assert "superpowers:brainstorming" not in using
    assert "superpowers:systematic-debugging" not in using
    assert "→ brainstorming first" in using
    assert "→ systematic-debugging first" in using
    assert "superpowers:test-driven-development" not in debug
    assert "superpowers:verification-before-completion" not in debug
    assert "`test-driven-development`" in debug
    assert "`verification-before-completion`" in debug
    assert "conversation candidates, not install authority" in discovery
    assert "re-resolve load paths" in writing
    assert "Never treat one drive root" in windows
    assert "player-facing plain-text" in nexus
    assert "leftover dist zip from an older SHA" in fleet

def test_review_regressions_fail_closed() -> None:
    from unittest.mock import patch
    spec = importlib.util.spec_from_file_location("impeccable_audit", ROOT / "TOOLS/audit-impeccable-engine.py")
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    for code, output in ((1, ""), (0, ""), (1, "[]"), (0, "{}"), (0, "[1]")):
        with patch.object(audit.subprocess, "run", return_value=subprocess.CompletedProcess([], code, output, "engine failed")):
            try:
                audit.findings("unused-engine", Path("unused.html"))
            except (RuntimeError, ValueError):
                pass
            else:
                raise AssertionError(f"invalid engine result accepted: {code}, {output!r}")
    with patch.object(audit.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "[]", "")):
        assert audit.findings("unused-engine", Path("unused.html")) == []
    windows = read(CANON / "windows-workspace-ops/SKILL.md")
    release = read(CANON / "release-checklist/SKILL.md")
    assert "before CI finishes" not in windows
    assert "exact pushed SHA" in windows
    assert "install_live_skills.py" not in release
    assert "-SkillsOnly" in release
    assert (CANON / "windows-workspace-ops/references/bat-and-powershell-tooling.md").is_file()


def test_maintenance_catalog_targets_remain_scoped() -> None:
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS/CATALOG.json"))
    entries = {c["id"]: c for c in catalog["components"]}
    assert entries["impeccable"]["skill_release_prefix"] == "skill-v"
    assert "0.1.6" in entries["impeccable"]["compatibility_hold"]
    windows = entries["windows-mcp"]
    assert windows["npx_args"][:2] == ["--python", "3.14"]
    assert not windows["auto_register"] and windows["controls_machine"]
    comfy = entries["comfy-cli"]
    assert comfy["install"] == "manual-user-product" and not comfy.get("mcp")
    assert "COMFY_NO_TELEMETRY=1" in comfy["note"] and "--where local" in comfy["note"]
    reference = read(CANON / "tool-discovery/references/comfy-cli.md")
    assert "--help-json" in reference and "filter its JSON locally" in reference
    assert "GPU inference" in reference and "unverified" in reference
    assert "comfy-cli" not in read(ROOT / "INSTALL-AIO.ps1").split("[string[]]$Components =", 1)[1].split("\n", 1)[0]
    doctor = read(ROOT / "TOOLS/Test-Installed-State.ps1")
    assert "$startupProbe" in doctor and "failing bundle-owned catalog hook" in doctor
    wire = read(ROOT / "TOOLS/Install-Completeness-Gate.ps1")
    assert "Get-UabsPythonExecutable" in wire and "Invoke-UabsHermesPython -HermesExe $hx -PythonArgs $args" in wire
    starter = read(ROOT / "TOOLS/Install-Provider-Starter-Settings.ps1")
    inventory = starter.split("function Remove-UabsHermesLegacyOpenRouterExtra", 1)[1].split("function Install-UabsHermesOpenRouterCatalogShim", 1)[0]
    assert "$_ -isnot [System.Management.Automation.ErrorRecord]" in inventory
    assert "($output | Out-String) -notmatch 'Config key not set'" in inventory
    spec = importlib.util.spec_from_file_location("maintenance_builder", ROOT / "TOOLS/build_release.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    for name in ("task-start", "task-done"):
        assert builder._archive_mode(Path("executing-plans/scripts") / name) == 0o100755


def test_compression_retirement_preserves_custom_preferences() -> None:
    """Execute the production writer, not a duplicate of its migration logic."""
    import copy
    import os
    import types
    from unittest.mock import patch

    body = read(ROOT / "TOOLS/Migrate-HermesProfiles.ps1")
    writer = re.search(r"(?s)\$script:UabsHermesPrefsScript = @'\n(.*?)\n'@", body).group(1)
    planner = body.split("function Ensure-UabsProfilePrefs", 1)[1].split("$toDisable", 1)[0]
    assert "$current.compression.provider -eq 'openrouter' -and" in planner
    assert "'inclusionai/ling-3.0-flash-vl:free', 'openrouter/inclusionai/ling-3.0-flash-vl:free'" in planner
    retired = "inclusionai/ling-3.0-flash-vl:free"
    replacement = ""
    # A stale plan must not overwrite a value changed after planning.
    cases = [
        ("openrouter", retired, "ultra", retired, True),
        ("openrouter", "openrouter/" + retired, "ultra", "openrouter/" + retired, True),
        ("openrouter", retired, "high", retired, True),
        ("openrouter", retired.removesuffix(":free"), "ultra", retired, False),
        ("custom", retired, "ultra", retired, False),
        ("openrouter", "custom/model", "ultra", retired, False),
    ]
    for provider, model, effort, planned, changes in cases:
        original = {"model": {"default": "my/main", "aliases": {"mine": "my/alias"}},
                    "fallback_providers": [{"model": "my/fallback"}],
                    "auxiliary": {"vision": {"model": "my/vision"}, "compression": {
                        "provider": provider, "model": model, "reasoning_effort": effort,
                        "timeout": 731, "custom": "keep"}}, "memory": {"limit": 5000}}
        cfg = copy.deepcopy(original)
        expected = copy.deepcopy(original)
        if changes:
            expected["auxiliary"]["compression"]["provider"] = "auto"
            expected["auxiliary"]["compression"]["model"] = replacement
            expected["auxiliary"]["compression"].pop("reasoning_effort", None)
        module = types.ModuleType("hermes_cli.config")
        module.load_config = lambda: cfg
        saved = []
        module.save_config = lambda value: saved.append(copy.deepcopy(value))
        prefs = {"compression_migration": {"retired_model": planned, "provider": "auto", "model": replacement}}
        # On Windows, clearing and restoring os.environ loses inherited empty
        # Git config values in the native environment used by later subprocesses.
        with patch.dict(sys.modules, {"hermes_cli.config": module}), patch.object(
                os, "environ", dict(os.environ, UABS_HERMES_PREFS_JSON=json.dumps(prefs))):
            exec(compile(writer, "Hermes production preferences writer", "exec"), {})
            assert saved[-1] == expected, (provider, model, effort)
            exec(compile(writer, "Hermes production preferences writer", "exec"), {})
            assert saved[-1] == expected, "Repeated repair changed preferences"


def test_release_runner_reports_unicode_failures() -> None:
    """A gate that fails on a Unicode path must still report the path.

    PYTHONIOENCODING alone cannot prove that: an interpreter can ignore it
    (measured 2026-10-16 — Hermes' own venv python pins UTF-8 stdout, so the
    ASCII environment silently did nothing and this gate failed for the wrong
    reason), so the child re-points sys.stdout at an ascii writer itself. The
    runner's own reconfigure(errors='backslashreplace') is what has to save it.
    """
    import os
    code = """
import runpy, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='ascii', errors='strict', line_buffering=True)
ns = runpy.run_path(sys.argv[1])['main'].__globals__
for name in list(ns):
    if name.startswith('test_'):
        ns[name] = lambda: None
def fail():
    raise AssertionError('path ' + chr(937))
ns['test_version_sources'] = fail
sys.exit(ns['main']())
"""
    env = dict(os.environ, PYTHONIOENCODING="ascii:strict")
    result = subprocess.run([sys.executable, "-c", code, __file__], env=env, capture_output=True)
    assert result.returncode == 1, result.stderr.decode("ascii", "backslashreplace")
    assert b"FAIL fail - path \\u03a9" in result.stdout
    assert b"1 failed" in result.stdout and b"UnicodeEncodeError" not in result.stderr


def test_skill_audit_survives_unicode_console_paths() -> None:
    """Legacy Windows console encoding must not turn a valid path into a crash."""
    import os
    env = dict(os.environ, PYTHONIOENCODING="ascii")
    with tempfile.TemporaryDirectory(prefix="UABS skill audit \u03a9 ") as directory:
        root = Path(directory)
        skill = root / "example" / "SKILL.md"
        skill.parent.mkdir()
        content = "---\nname: example\ndescription: Minimal audit fixture.\n---\nA fixture.\n"
        for data, expected in ((content.encode("utf-8"), 0),
                               (b"\xef\xbb\xbf" + content.encode("utf-8"), 1)):
            skill.write_bytes(data)
            result = subprocess.run([sys.executable, str(ROOT / "TOOLS/audit_skills.py"),
                                     str(root)], env=env, capture_output=True, timeout=30)
            assert result.returncode == expected, result.stderr.decode("ascii", "backslashreplace")
            assert b"RESULT:" in result.stdout and b"UnicodeEncodeError" not in result.stderr
            if expected:
                assert b"UTF-8 BOM" in result.stdout, "Encoding repair swallowed a real skill failure"


def test_task_recipes_resolve_only_shipped_capabilities() -> None:
    """A missing recipe dependency must fail before an installer ships it."""
    recipes = json.loads(read(CANON / 'capability-profiles/references/task-recipes.json'))['tasks']
    profiles = {p['id'] for p in json.loads(read(ROOT / 'BUNDLED-TOOLS/PROFILES.json'))['profiles']}
    components = {c['id'] for c in json.loads(read(ROOT / 'BUNDLED-TOOLS/CATALOG.json'))['components']}
    assert len({r['id'] for r in recipes}) == len(recipes), 'Ambiguous task id'
    for recipe in recipes:
        assert recipe['checks'], f"No verification phase: {recipe['id']}"
        assert set(recipe['profiles']) <= profiles, recipe['id']
        assert set(recipe['cli']) <= components, recipe['id']
        for skill in recipe['skills']:
            assert (CANON / skill / 'SKILL.md').is_file() or skill in json.loads(read(ROOT / 'BUNDLED-TOOLS/PACKS.json'))['packs']['skyrim']['skills'], (recipe['id'], skill)
    # Real command behavior is exercised by Test-TaskRecipes.ps1 in Test-Pack.


def test_current_documentation_links_and_upstream_coverage() -> None:
    """The current landing pages cannot point to moved history or omit upstreams."""
    paths = [ROOT / p for p in (
        "README.md", "docs/HERMES-MODELS.md",
        "BUNDLED-TOOLS/THIRD-PARTY-NOTICES.md", "_CANONICAL-SKILLS/THIRD-PARTY-NOTICES.md",
        "1-TAILORED-PROVIDER-TREES/Hermes/profiles/README.md")]
    paths.extend([ROOT / "BUNDLED-TOOLS/lm-studio/README.md"])
    hero = read(ROOT / "assets/hero.svg")
    assert "Zero chat cost" not in hero and "MCP payload on disk." in hero
    from urllib.parse import unquote
    for path in paths:
        for target in re.findall(r"\]\(([^)]+)\)", read(path)):
            target = target.split("#", 1)[0].strip("<>")
            if not target or "://" in target or target.startswith("mailto:"):
                continue
            assert (path.parent / unquote(target)).exists(), f"{path.name}: broken link {target}"
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS/CATALOG.json"))
    for document in (paths[0], paths[2]):
        text = read(document)
        for component in catalog["components"]:
            if component["id"] == "skyrim-forge":
                continue
            # A bundle-owned component (no upstream of its own) links to this repository.
            upstream = component.get("github") or {"owner": "SenjuWoo", "repo": "Ultimate-AI-Starter-Bundle"}
            row = next((line for line in text.splitlines() if line.startswith(f"| `{component['id']}` |")), "")
            assert f"https://github.com/{upstream['owner']}/{upstream['repo']}" in row, component["id"]
    starter = read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Hermes" / "COPY-TO-PROVIDER-HOME" / "config.yaml")
    aliases = re.search(r"(?ms)^  aliases:\n(.*?)(?=^  \w|^\w|\Z)", starter).group(1)
    guidance = read(ROOT / "docs" / "HERMES-MODELS.md")
    for alias, model in re.findall(r"(?m)^    ([\w.-]+):\s+openrouter/(\S+)", aliases):
        assert f"| `{alias}` | `{model}` |" in guidance, alias


def test_toolbox_wheel_is_the_shipped_source() -> None:
    """The offline toolbox wheel installs exactly the source the toolbox gate ran.

    2026-10-15 (v8.15.0): the wheel is built from BUNDLED-TOOLS/uabs-toolbox and is
    byte-reproducible there with
    ``SOURCE_DATE_EPOCH=1792022400 uv build --wheel --out-dir ../offline``
    (delete the ``.gitignore`` uv drops into the out dir). A wheel left over from an
    older checkout would install code no gate ever ran.
    """
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS/CATALOG.json"))
    comp = next(c for c in catalog["components"] if c["id"] == "uabs-toolbox")
    src = ROOT / comp["source_dir"]
    wheel = ROOT / "BUNDLED-TOOLS/offline" / comp["offline_asset"]
    assert f'version = "{comp["version"]}"' in read(src / "pyproject.toml")
    assert f'__version__ = "{comp["version"]}"' in read(src / "uabs_toolbox/__init__.py")
    assert not (ROOT / "BUNDLED-TOOLS/offline/.gitignore").exists(), "uv's out-dir .gitignore hides the wheel from git"
    assert "$packageSpec = if ($comp.source_dir)" in read(ROOT / "INSTALL-AIO.ps1"), (
        "without its wheel (Core) the installer no longer builds the toolbox from source_dir")
    manifest = json.loads(read(ROOT / "BUNDLED-TOOLS/OFFLINE-MANIFEST.json"))
    if manifest.get("variant") == "Core":
        # Core ships no offline payloads; the installer builds the toolbox from source_dir.
        assert not wheel.exists() and (src / "uabs_toolbox/server.py").is_file()
        return
    with zipfile.ZipFile(wheel) as z:
        members = {n for n in z.namelist() if n.startswith("uabs_toolbox/")}
        sources = {"uabs_toolbox/" + f.name for f in (src / "uabs_toolbox").glob("*.py")}
        assert members == sources, f"wheel and source differ in files: {sorted(members ^ sources)}"
        for name in sorted(sources):
            assert z.read(name) == (src / name).read_bytes(), f"{name} in the wheel is stale; rebuild it"
        meta = z.read(f"uabs_toolbox-{comp['version']}.dist-info/METADATA").decode("utf-8")
        assert "Requires-Dist: mcp==" in meta, "the toolbox no longer pins its MCP SDK"
    data = wheel.read_bytes()
    row = next(a for a in manifest["assets"] if a["file"] == comp["offline_asset"])
    assert row["size"] == len(data) and row["sha256"] == hashlib.sha256(data).hexdigest(), "manifest row is stale"
    assert "test_toolbox.py" in read(ROOT / "TESTS/Test-Pack.ps1"), "Test-Pack does not run the toolbox gate"


def test_external_tool_installs_are_version_aware() -> None:
    """An external tool install is refreshed when stale, never silently parked.

    v8.16.0 shipped "houseCARL kept external user install" and did nothing even
    when the user's own copy was behind the bundled one. The installer must
    compare versions, refresh an older copy in place after a backup, keep a
    same-or-newer copy and never downgrade. It must also repair Claude's
    recorded marketplace path after a pack rename, and stage a Hermes
    .hermes-plugin manifest so the native ponytail install can succeed.
    """
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    installer = read(ROOT / "INSTALL-AIO.ps1")

    assert "function Get-UabsBinaryVersion" in common
    assert "function Compare-UabsDottedVersion" in common
    assert "function Get-UabsPathVersion" in common
    assert "'Install-HouseCarl.ps1'" in installer, 'houseCARL must delegate to Forge'
    assert "if ($id -eq 'housecarl')" in installer
    owner = forge_read('Install-HouseCarl.ps1')
    if owner is not None and forge_version() != '6.1.0':
        assert 'FileVersionInfo' in owner and 'backup-' in owner
        assert '$existing.version -lt $version' in owner
    assert "known_marketplaces.json" in installer, "Claude marketplace path repair is gone"
    assert ".hermes-plugin" in installer and "plugin.yaml" in installer, (
        "the Hermes plugin manifest staging is gone; ponytail's native install will fail again"
    )

    pack = forge_read('integrations/skyrim-pack/INSTRUCTIONS.md')
    if pack is not None:
        assert '## Skyrim pack' in pack


def test_antigravity_is_a_first_class_provider() -> None:
    """Antigravity is wired through the same paths Google documents.

    Verified against the app's own `agy-customizations` guide and
    antigravity.google/docs: global rules are AGENTS.md in ~/.gemini/config
    (24,000-byte cap per file), global skills live in ~/.gemini/config/skills,
    and MCP servers live in ~/.gemini/config/mcp_config.json under mcpServers.
    A provider that is only half-wired here silently does nothing in the IDE.
    """
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    ag = catalog["providers"].get("Antigravity")
    assert ag, "Antigravity missing from the provider catalog"
    assert ag["instructions"] == "AGENTS.md"
    assert ag["home_default"].endswith(r".gemini\config")
    assert ag["skills"] == "skills"
    assert ag["mcp_config"] == "mcp_config.json"

    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "'Antigravity' {" in common, "no install detection for the Antigravity app"
    assert "Antigravity.exe" in common

    aio = read(ROOT / "INSTALL-AIO.ps1")
    assert "'Antigravity'" in aio, "the installer never visits Antigravity"

    mcp = read(ROOT / "TOOLS" / "UABS-Mcp-Write.ps1")
    assert "'Antigravity' = @{ Path" in mcp, "no MCP target for Antigravity"
    assert r".gemini\config\mcp_config.json" in mcp


    # Plugins: Antigravity receives canonical skills directly; the installer must
    # NOT hand-edit ~/.gemini/config/config.json or stage a synthetic root
    # plugin.json that shadows .antigravity-plugin/plugin.json.
    assert "Antigravity: plugins enabled" not in aio
    assert r"plugins\config.json" not in aio
    assert "NotePropertyName plugins" not in aio

    # The complete file the installer wires (INSTRUCTION-FILES/, regenerated by
    # TOOLS/build_instruction_files.py) must fit under the cap with no profile.
    tpl = read(ROOT / "INSTRUCTION-FILES" / "Antigravity-AGENTS.md")
    assert len(tpl.encode()) < 24000, "the wired Antigravity rules file alone would be truncated by Antigravity"

    # Rules are capped at 24 KB per file by Antigravity. Above the cap the writer keeps
    # SOUL plus whole AIO paragraphs in the main file and moves the rest into an
    # on-demand skill (`uabs-contract-tail/references/preamble-tail.md`) via
    # OverflowPath, while the operator profile moves to `profile_skill`
    # (`skills/uabs-operator-profile`), avoiding a second always-on rules file.
    soul = read(ROOT / "2-PREAMBLES" / "SOUL.md")
    preamble = soul + read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md")
    assert len(soul.encode()) + 200 < 24000, "SOUL alone would overflow; only AIO paragraphs move"
    assert len(preamble.encode()) < 2 * 24000 - 8000, "both rules files are nearly full"
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "MaxBytes = [int]$pmeta.instructions_max_bytes" in installer and "OverflowPath" in installer
    assert "UABS-PREAMBLE-2" in read(ROOT / "TOOLS" / "UABS-Common.ps1")


def test_provider_bootstrap_never_inherits_a_stale_exit_code() -> None:
    """A provider with no CLI cannot run a startup probe.

    Antigravity is a GUI app: running `Antigravity.exe --version` opens it, and
    the old code then assigned `$LASTEXITCODE` unconditionally - on a cold
    session that is empty and the install dies with "exit code .". Every probe
    assignment must sit inside the branch that actually ran a process.
    """
    src = read(ROOT / "TOOLS" / "Ensure-Provider-CLIs.ps1")
    assert "$probeExit = 0" in src, "Antigravity must short-circuit its probe"
    body = src.split("if ($provider -eq 'Antigravity') {", 1)[1].split("if ($probeExit", 1)[0]
    assert body.count("$probeExit = $LASTEXITCODE") == 2, (
        "probe exit code must be read exactly twice, inside the branches that ran a process"
    )


def test_free_game_probe_contract() -> None:
    """The free-tool probe is a script CI would otherwise never collect.

    Its Windows fallback once credited Blender to a missing Godot row. The
    checks live in TESTS/test_free_game_tools.py; this entry is what actually
    runs them.
    """
    spec = importlib.util.spec_from_file_location(
        "free_game_tools_contract", ROOT / "TESTS" / "test_free_game_tools.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in (
        "test_probe_lists_free_choices_and_never_counts_windows_convert",
        "test_probe_human_output_names_a_missing_free_page",
        "test_windows_fallback_does_not_credit_a_different_tool",
    ):
        getattr(module, name)()


def test_release_workflow_publishes_only_a_green_untagged_main_sha() -> None:
    """A version bump on main is the release request; everything else is a no-op.

    The workflow must gate on the exact SHA, wait for every other check, build
    twice byte-identically and compare the re-downloaded assets. It must never
    delete or replace a published release.
    """
    wf = read(ROOT / ".github" / "workflows" / "release.yml")
    for needle in ("workflow_run:", "workflows: [CI]", "branches: [main]",
                   "conclusion == 'success'", "event == 'push'",
                   'if [ "$main" != "$SHA" ]', "git ls-remote --tags origin",
                   'r["name"] != "Publish release"', "build-a", "build-b",
                   '--target "$SHA"', "gh release download", "cancel-in-progress: false",
                   # Full-Offline carries verified latest companions; the release carries
                   # its provenance and a GitHub build attestation, all re-verified after upload.
                   "Get-Companions.ps1", "--require-companions", "release_provenance.py",
                   "actions/attest-build-provenance@", "id-token: write", "attestations: write",
                   "sha256sum -c SHA256SUMS.txt",
                   # Draft first, verify the downloaded bytes, then make it public;
                   # the Full-Offline product is checked like Core before that.
                   "--draft ", "--draft=false --latest", "full-x", "verify_product.py",
                   # New users read the release page first: notes open with which zip to take.
                   "**Which file?**", "-Full-Offline.zip", "START-HERE.bat"):
        assert needle in wf, f"release workflow lost its gate: {needle}"
    for forbidden in ("gh release delete", "--clobber", "git push --force", "git tag -f"):
        assert forbidden not in wf, f"release workflow can replace published bytes: {forbidden}"
    # A skipped run is filed under main's newest commit and fails its exact-SHA verdict.
    assert "\n    if: github.event.workflow_run" not in wf, "the release job can be skipped instead of deciding to no-op"
    assert 'if [ "$CI_GREEN" != "true" ]' in wf, "a non-green CI trigger does not stop publication"
    for line in wf.splitlines():
        if "uses:" in line:
            assert re.search(r"@[0-9a-f]{40}\b", line), f"unpinned action: {line.strip()}"


def test_deferred_hermes_profile_pins_warn_instead_of_failing() -> None:
    """2026-11-13: Hermes was running, the installer deferred the profile update on
    purpose, and the doctor then failed the whole install on the Context7 pin that
    deferral left behind. The deferral is recorded; the doctor must turn it into a
    warning that names the step which finishes it."""
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "'deferred-live-gateway'" in doctor, "the doctor does not read the recorded deferral"
    assert 'Warn ("Hermes $rel still pins' in doctor, "a deferred profile pin is still an error"
    assert "close Hermes and its gateway, then run the installer again" in doctor
    assert 'Err ("Hermes $rel pins $foundPin; catalog pins $context7Pin")' in doctor, (
        "a stale pin without a recorded deferral must still fail")


def test_manifest_gate_fails_on_new_untracked_files() -> None:
    """2026-11-25: the manifest lists tracked files only, so a file created but not
    yet added was left out of the release silently (8.53.6 lost GENERAL-5, 8.53.7
    four agents). The gate must name such files instead."""
    verify = read(ROOT / "TOOLS" / "verify_manifest.py")
    assert '"--others", "--exclude-standard"' in verify, "verify_manifest no longer looks for untracked files"
    assert "if missing or mismatch or untracked or unrecorded:" in verify, "an untracked file no longer fails the gate"
    assert "UNRECORDED" in verify, "a tracked file missing from MANIFEST no longer fails the gate"


def test_staged_manifest_verifies_commit_bytes() -> None:
    """A matching worktree cannot hide a stale manifest in the Git index."""
    with tempfile.TemporaryDirectory() as work:
        repo = Path(work)
        def git(*args):
            subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True, timeout=20)

        def tool(script, *args, expected=0, contains=b""):
            result = subprocess.run([sys.executable, str(repo / "TOOLS" / script), *args],
                                    cwd=repo, capture_output=True, timeout=20)
            out = result.stdout + result.stderr
            assert result.returncode == expected and contains in out, repr(out)

        git("init", "--quiet")
        (repo / ".git" / "info" / "attributes").write_bytes(b"* -text\n")
        (repo / ".git" / "info" / "exclude").write_text("/TOOLS/\n", encoding="utf-8")
        (repo / "TOOLS").mkdir()
        for script in ("generate_manifest.py", "verify_manifest.py"):
            (repo / "TOOLS" / script).write_bytes((ROOT / "TOOLS" / script).read_bytes())

        name = "note-\u96ea.txt"
        (repo / name).write_bytes(b"initial\r\n")
        (repo / "keep.txt").write_bytes(b"old")
        for path in (".github/job.yml", "node_modules/local.txt",
                     "_CANONICAL-SKILLS/impeccable/scripts/node_modules/a/cache/example.txt"):
            file = repo / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"fixture")
        git("add", "--all")
        tool("generate_manifest.py")
        git("add", "MANIFEST.json")
        tool("verify_manifest.py", "--staged", contains=b"staged verified=3 ")

        (repo / name).write_bytes(b"new\r\n")
        git("add", "--", name)
        tool("generate_manifest.py")
        tool("verify_manifest.py")
        tool("verify_manifest.py", "--staged", expected=1, contains=b"MISMATCH")

        git("add", "MANIFEST.json")
        (repo / name).write_bytes(b"unstaged")
        (repo / "scratch.txt").write_bytes(b"untracked")
        git("add", "--intent-to-add", "scratch.txt")
        tool("verify_manifest.py", "--staged", contains=b"staged verified=3 ")

        git("rm", "--cached", "--", "keep.txt")
        git("add", "scratch.txt")
        tool("verify_manifest.py", "--staged", expected=1, contains=b"MISSING  keep.txt")
        tool("verify_manifest.py", "--staged", expected=1, contains=b"UNRECORDED  scratch.txt")


def test_ci_runs_every_pack_gate_section_once_per_push() -> None:
    """2026-11-26: the PowerShell pack gate ran in full on each of four Python
    versions (about 345 s each). On a push each required job now runs one
    quarter; the weekly and manual runs keep everything on every Python. Every
    section must sit behind Use-Section, every shard must be claimed by exactly
    one job, and the local release gate must stay unsharded."""
    pack = read(ROOT / "TESTS" / "Test-Pack.ps1")
    assert not re.search(r"(?m)^Section '", pack), "a section bypasses Use-Section and would run in every shard"
    numbers = [int(n) for n in re.findall(r"(?m)^if \(Use-Section '(\d+)", pack)]
    assert numbers and numbers == sorted(numbers), "pack gate sections are out of order"
    labels = re.findall(r"(?m)^if \(Use-Section '([^']+)'", pack)
    def shard(label: str) -> int:
        n = int(re.match(r"\d+", label).group())
        if label.startswith("1b"):
            return 3
        if label.startswith("1c"):
            return 2
        return 1 if n <= 1 else 4 if n == 5 else 1 if n <= 12 else 3 if n <= 16 else 4
    assert {shard(l) for l in labels} == {1, 2, 3, 4}, "a shard has no section"
    assert "$in = if ($t -like '1b.*') { 3 } elseif ($t -like '1c.*') { 2 } elseif ($n -le 1) { 1 } elseif ($n -eq 5) { 4 } elseif ($n -le 12) { 1 } elseif ($n -le 16) { 3 } else { 4 }" in pack, "shard map drifted from this test"
    assert "$script:sectionsRun -eq 0" in pack, "an empty shard could pass"
    ci = read(ROOT / ".github" / "workflows" / "ci.yml")
    legs = re.findall(r'- \{ python: "(3\.\d+)", shard: (\d) \}', ci)
    assert sorted(s for _, s in legs) == ["1", "2", "3", "4"], f"CI shards are not one per job: {legs}"
    assert sorted(v for v, _ in legs) == ["3.12", "3.13", "3.14", "3.15"], "a required Pack gate job name changed"
    assert "-in 'schedule', 'workflow_dispatch') { 0 }" in ci and "Test-Pack.ps1 -Shard $shard" in ci
    # The local gate runs every section: unsharded with --jobs 1, or all four
    # shards side by side in a parallel run (never a subset).
    spec = importlib.util.spec_from_file_location("release_gate_shards", ROOT / "TOOLS" / "release_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    table = gate.checks(ROOT)
    pack = [c for c in table if c.name == "pack gate"]
    assert len(pack) == 1 and "-Shard" not in pack[0].cmd, "the table's pack gate row must be unsharded"
    assert tuple(pack[0].shards) == (1, 2, 3, 4), "a parallel gate run must cover all four shards"
    serial = [c.cmd for c in gate.expand(table, 1) if c.name.startswith("pack gate")]
    assert serial == [pack[0].cmd], "--jobs 1 must run the pack gate once, unsharded"
    parallel = [c.cmd for c in gate.expand(table, 4) if c.name.startswith("pack gate")]
    assert sorted(cmd[-1] for cmd in parallel) == ["1", "2", "3", "4"] and all(cmd[-2] == "-Shard" for cmd in parallel), (
        "a parallel gate run must start each shard exactly once")


def test_provider_helper_agents_use_documented_fields_only() -> None:
    """Codex, Grok and Antigravity helper agents stay aligned with their host schemas.
    Codex pins every agent to gpt-6.3-astra (its one model: fast and cheap, and
    the other models Codex offers are not good enough) with low verbosity and
    overrides built-in worker & explorer; Grok and Antigravity omit model ids so
    they inherit or accept caller-supplied tiers. A user's same-named agent is kept."""
    gen = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "build_provider_agents.py"), "--check"],
                         capture_output=True, text=True)
    assert gen.returncode == 0, "provider agent files are stale or hand-edited:\n" + gen.stdout
    folder = ROOT / "BUNDLED-TOOLS" / "provider-agents"
    expected = {"Codex": {"worker.toml", "verifier.toml", "researcher.toml", "explorer.toml", "runner.toml"},
                "Grok": {"runner.md", "researcher.md", "verifier.md"},
                "Antigravity": {"scout.md", "runner.md", "verifier.md", "worker.md"}}
    assert {d.name: {f.name for f in d.iterdir()} for d in folder.iterdir()} == expected
    model_id = re.compile(r"(?i)\b(gpt|grok|gemini|claude|opus|sonnet|haiku|fable|kimi)[-\w.]*\d")
    for path in folder.rglob("*.*"):
        text = read(path)
        assert "uabs-managed: agent-tier" in text, f"{path.name}: no stamp, the installer could not refresh it"
        if path.parent.name != "Codex":
            assert not model_id.search(text), f"{path}: names a model id"
        assert "Creative scope" not in text, f"{path}: carries a copy of the creative-scope paragraph"
    import tomllib
    codex_expected = {
        "worker": ("gpt-6.3-astra", "medium"),
        "verifier": ("gpt-6.3-astra", "medium"),
        "researcher": ("gpt-6.3-astra", "medium"),
        "explorer": ("gpt-6.3-astra", "medium"),
        "runner": ("gpt-6.3-astra", "low"),
    }
    for path in (folder / "Codex").glob("*.toml"):
        data = tomllib.loads(read(path))
        want_keys = {"name", "description", "model", "model_reasoning_effort", "model_verbosity", "developer_instructions"}
        if path.stem == "explorer":
            want_keys.add("sandbox_mode")
            assert data.get("sandbox_mode") == "read-only"
        assert set(data) == want_keys, path.name
        assert data["name"] != "default", f"{path.name} replaces Codex default"
        assert (data["model"], data["model_reasoning_effort"]) == codex_expected[path.stem], path.name
        assert data["model_verbosity"] == "low", path.name
    def front(path):
        return dict(line.split(": ", 1) for line in read(path).split("---")[1].strip().splitlines()
                    if ": " in line and not line.startswith(" "))
    for path in (folder / "Antigravity").glob("*.md"):
        head = read(path).split("---")[1]
        keys = set(re.findall(r"(?m)^(\w+):", head))
        assert keys == {"name", "description", "tools", "subagent", "mainAgent"}, f"{path.name}: {keys}"
        allowed_tools = ({"read_file", "edit_file", "write_file", "run_command", "manage_task"}
                         if path.stem == "worker" else {"read_file", "run_command", "manage_task"})
        assert set(re.findall(r"(?m)^  - (\S+)$", head)) <= allowed_tools, (
            f"{path.name}: a tool name Antigravity's own migration skill does not map")
        assert front(path)["name"] not in {"self", "browser", "research", "deepagent", "review-agent"}, (
            f"{path.name} replaces an Antigravity built-in")
        assert front(path)["mainAgent"] == "false"
    for path in (folder / "Grok").glob("*.md"):
        head = read(path).split("---")[1]
        assert set(re.findall(r"(?m)^(\w+):", head)) == {"name", "description", "disallowedTools"}, path.name
        assert front(path)["name"] not in {"general-purpose", "explore", "plan"}, f"{path.name} replaces a Grok built-in"
    aio = read(ROOT / "INSTALL-AIO.ps1")
    step = aio[aio.index("# ---------- Helper agents for the other apps"):]
    step = step[:step.index("\n# ----------", 10)]
    assert "[switch]$SkipProviderAgents" in aio
    assert "if ($tierHere -and -not $tierOurs) {" in step and "continue }" in step, "a user's own agent file is replaced"
    assert "if ($tierOurs) { Remove-Item" in step, "-SkipProviderAgents can delete a user's file"
    assert (ROOT / "BUNDLED-TOOLS" / "codex-team" / "AGENT-TEAM.md").is_file()
    codex_team = read(ROOT / "BUNDLED-TOOLS" / "codex-team" / "AGENT-TEAM.md")
    assert "gpt-6.3-astra only" in codex_team and "never switch the main session or an agent to another model" in codex_team, \
        "Codex routing no longer keeps Codex on gpt-6.3-astra only"
    for old_model in ("gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna"):
        assert old_model not in codex_team and old_model not in read(ROOT / "INSTRUCTION-FILES" / "Codex-AGENTS.md"), \
            f"Codex routing still names {old_model}"
    assert "gpt-6.3-astra only" in read(ROOT / "INSTRUCTION-FILES" / "Codex-AGENTS.md")
    assert "Update-UabsCodexAgentTeam" in step and "Update-UabsCodexAgentTeam" in read(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "codex-agent-team" in read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    codex_cfg = tomllib.loads(read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Codex" / "COPY-TO-PROVIDER-HOME" / "config.toml"))
    assert codex_cfg.get("model") == "gpt-6.3-astra" and codex_cfg.get("model_reasoning_effort") == "high"
    assert codex_cfg.get("model_verbosity") == "low" and codex_cfg.get("service_tier") == "default"
    assert codex_cfg.get("agents") == {"max_depth": 1, "max_threads": 6}
    # Grok reads Claude's instruction file and agents unless told not to: the
    # contract then loads twice and the agents carry model names Grok cannot route.
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "$cells['rules'] = 'false'" in common and "$cells['agents'] = 'false'" in common
    grok = read(ROOT / "1-TAILORED-PROVIDER-TREES" / "Grok" / "COPY-TO-PROVIDER-HOME" / "config.toml")
    block = grok[grok.index("[compat.claude]"):].split("\n[")[0]
    for cell in ("hooks", "mcps", "skills", "rules", "agents"):
        assert re.search(rf"(?m)^{cell} = false$", block), f"Grok starter inherits Claude {cell}"


def test_claude_subagent_tiers_match_model_to_work() -> None:
    """2026-11-17 / 2026-11-25 / 2026-11-26 / 2026-12-21: model per job. Opus 5.6
    High builds (inline in an Opus session, via implementer from a Sonnet
    session) and plans (planner, Opus); Sonnet 5.6 worker writes only small
    mechanical edits with an exact spec; Sonnet verifier gates and researcher
    answers, neither edits source; Haiku Explore reads only and Haiku runner
    runs commands (its no-write rule is instructed, not enforced); Fable 5.2 is
    retired from the routing. A replaced user file is backed up first, and
    -SkipClaudeAgents removes only stamped copies and the routing block."""
    read_only = {"Read", "Grep", "Glob"}
    tiers = {  # name: (model, effort, tools or None for all, omitClaudeMd)
        "planner": ("opus", "high", read_only | {"WebFetch", "WebSearch", "Write", "Edit"}, True),
        "implementer": ("opus", "high", read_only | {"Edit", "Write", "Bash", "PowerShell", "WebFetch", "WebSearch"}, True),
        "worker": ("sonnet", "medium", read_only | {"Edit", "Write", "Bash", "PowerShell"}, True),
        "verifier": ("sonnet", "high", read_only | {"Bash", "PowerShell", "WebFetch"}, True),
        "researcher": ("sonnet", "medium", read_only | {"WebFetch", "WebSearch"}, True),
        "Explore": ("haiku", "medium", read_only, True),
        "runner": ("haiku", "low", read_only | {"Bash", "PowerShell"}, True),
    }
    folder = ROOT / "BUNDLED-TOOLS" / "claude-agents"
    assert sorted(p.stem for p in folder.glob("*.md")) == sorted(tiers), "unexpected agent tier set"
    for name, (model, effort, tools, omit) in tiers.items():
        agent = read(folder / (name + ".md"))
        front = agent.split("---")[1]
        assert re.search(rf"(?m)^name: {name}$", front), f"{name}: name drift (only 'Explore' overrides the built-in)"
        assert re.search(rf"(?m)^model: {model}$", front), f"{name}: expected model {model}"
        assert re.search(rf"(?m)^effort: {effort}$", front), f"{name}: expected effort {effort}"
        assert "max" not in re.findall(r"(?m)^effort: (\w+)$", front), f"{name}: Max effort"
        assert bool(re.search(r"(?m)^omitClaudeMd: true$", front)) == omit, f"{name}: omitClaudeMd drift"
        found = re.search(r"(?m)^tools: (.+)$", front)
        if tools is None:
            assert not found, f"{name} must keep every tool"
        else:
            assert {t.strip() for t in found.group(1).split(",")} == tools, f"{name} tools drift: {found.group(1)}"
        assert "uabs-managed: claude-agent-tier" in agent
    worker = read(folder / "worker.md").split("---")[1]
    assert "implementer" in worker and "Not for features" in worker, "worker no longer hands real builds to Opus"
    # 2026-12-04: an implementer ended its turn with "Waiting." on its own
    # background jobs about 40 times in one session (each stop woke the main
    # chat at full context cost), then died unreported when the app exited
    # under memory pressure. Command-running agents wait in the same turn.
    for name in ("implementer", "worker", "runner", "verifier"):
        body = " ".join(read(folder / (name + ".md")).split("---", 2)[2].split())
        assert "never end your turn" in body.lower() and "explicit timeout" in body, f"{name}: may end its turn to wait on background work"
    assert "Out of memory" in read(folder / "implementer.md"), "implementer retries a heavy job into an out-of-memory loop"
    # 2026-12-04: a Fable chat sent the same character-model package to Opus
    # until it had failed six times. Two strikes hand the work to the main
    # session, and judgment-heavy work never leaves the strongest model.
    assert "Two failed attempts" in read(folder / "implementer.md"), "implementer keeps guessing after two failures"
    routing = read(ROOT / "BUNDLED-TOOLS" / "claude-team" / "AGENT-TEAM.md")
    assert "never sends a third attempt to the tier that failed" in routing, "a failing tier gets the same package again"
    assert "Judgment-heavy work stays with the strongest model" in routing, "judgment-heavy work is handed to a cold agent"
    # 2026-12-04: a chat sat idle through a 25-minute mod cook although the owner's
    # lessons were waiting; the owner also wants waiting kept when work needs the
    # run's output. And a finished plan was read as a good result.
    assert "does not depend on its result" in routing and "waiting is right" in routing, "background-wait rule lost its dependency guard"
    assert "Done is not good" in routing and "quality_record.py" in routing, "routing lost the quality record"
    assert "quality_record.py" in read(ROOT / "INSTALL-AIO.ps1"), "the quality record tool is not installed beside the task controller"
    _installer = read(ROOT / "INSTALL-AIO.ps1")
    for _lesson_tool in ("lesson.py", "lesson_inbox.py", "field_report.py", "companion_registry.py"):
        assert _lesson_tool in _installer, f"{_lesson_tool} is not installed beside the task controller"
    assert ("BUNDLED-TOOLS" + chr(92) + "COMPANIONS.json") in _installer, "the companion registry data does not install beside the tools"
    gate = read(ROOT / "TOOLS" / "hooks" / "completeness_gate.py")
    assert "no QUALITY.md for" in gate and "QUALITY.md assesses" in gate, "a release can ship without a fresh quality record"
    # 2026-12-02: with no tools list the builders inherited every app UI tool
    # (Artifact, the in-app browser, widgets, session cards) and started at ~75k
    # tokens, re-read on every request. They keep every working tool and MCP.
    app_ui = {"Agent", "Artifact", "SearchPlugins", "mcp__Claude_Browser__*", "mcp__visualize__*",
              "mcp__ccd_session__*", "mcp__ccd_turn__*", "mcp__claude-artifacts__*", "mcp__terminal__*"}
    working = {"Bash", "PowerShell", "Read", "Edit", "Write", "Grep", "Glob", "Skill", "ToolSearch", "mcp__*", "mcp__toolbox__*"}
    for name in ("implementer", "worker"):
        front = read(folder / (name + ".md")).split("---")[1]
        found = re.search(r"(?m)^disallowedTools: (.+)$", front)
        assert found, f"{name} inherits every app UI tool again"
        denied = {t.strip() for t in found.group(1).split(",")}
        assert app_ui <= denied, f"{name} keeps app UI tools: {sorted(app_ui - denied)}"
        assert not denied & working, f"{name} lost a working tool: {sorted(denied & working)}"
        assert ": " not in re.search(r"(?m)^description: (.+)$", front).group(1), f"{name}: ': ' breaks the YAML description"
    assert "advisor" in {t.strip() for t in re.search(r"(?m)^disallowedTools: (.+)$", worker).group(1).split(",")}, \
        "the mechanical worker can send its whole context to the advisor"
    team = read(ROOT / "BUNDLED-TOOLS" / "claude-team" / "AGENT-TEAM.md")
    assert "cannot start" in team, "routing lost the planner fallback"
    # 2026-12-21: Opus 5.6 replaced Fable 5.2 as the top tier (AA 65 vs 62 at
    # half the price) and Sonnet 5.6 is the daily driver. No agent pins fable.
    assert "model: fable" not in "".join(read(p) for p in folder.glob("*.md")), "an agent still runs the retired Fable tier"
    assert "Never hand Opus work down" in team and "the route hook warns on those briefs" in team, \
        "routing lost the lower-tier handoff rule"
    for name in ("worker", "researcher", "Explore", "runner"):
        assert f"`{name}`" in team.split("Never hand Opus work down")[1].splitlines()[0] or name in team.split("Never hand Opus work down")[1].splitlines()[0], \
            f"{name} missing from the lower-tier handoff rule"
    # 2026-11-26: Opus main sessions spawned the Opus implementer for every
    # build (cold start, no shared cache, double billing). Delegation goes down
    # a tier; the same-tier exception stays narrow and the description must not
    # advertise implementer as a default.
    assert "Delegate down, never sideways" in team and "an Opus session builds (no `implementer`)" in team
    # A Sonnet session spawned implementer 88 times in one logged session: the
    # handoff is for self-contained packages only, and the advisor is not free.
    assert "only a self-contained package" in team and "already-in-context" in team, "a main chat hands every build to a cold agent again"
    assert "Call the advisor only at a real decision point" in team
    # 109 of 148 logged advisor calls came from subagents (~187k uncached tokens
    # each), and an Opus main chat consulted its own tier. A tools allowlist
    # does not remove the advisor; only disallowedTools does.
    assert "An Opus session is the advisor tier itself: it never calls the advisor tool" in team
    for agent in ("Explore", "implementer", "planner", "researcher", "runner", "verifier", "worker"):
        head = read(folder / (agent + ".md")).split("---")[1]
        banned = [line for line in head.splitlines() if line.startswith("disallowedTools:")]
        assert banned and "advisor" in banned[0], agent + " subagent can still call the advisor"
    assert "`implementer` by default" not in team, "routing re-advertises implementer as the default builder"
    assert "general-purpose" in team and "forks run on your model" in team, "inheriting agent types not named"
    assert "subagent-driven-development" in team, "per-task dispatch skills not bound by the routing"
    assert "re-reads the whole context" in team and "contact sheet" in team, "routing lost the context-cost rule"
    assert "## Compact instructions" in team and "Drop: tool output already acted on" in team, \
        "compaction no longer told what to keep"
    assert "claude_context_audit.py" in read(ROOT / "TOOLS" / "Test-Installed-State.ps1"), "doctor no longer reports usage economy"
    impl = read(folder / "implementer.md").split("---")[1]
    assert "default builder" not in impl and "builds inline instead" in impl, "implementer description invites Opus->Opus delegation"
    # The routing lives in the agent-team block the installer wires; the paste
    # prompts stay bare templates and do not repeat it.
    assert "Delegate down, never sideways" in team
    for prompt in ("GENERAL-1-START-AND-FINISH", "GENERAL-3-WORKER-EXECUTE", "GENERAL-4-USAGE-LIMIT-RESUME", "GENERAL-5-UPGRADE"):
        text = read(ROOT / "PROMPTS" / (prompt + ".txt"))
        assert "Team:" not in text and "never sideways" not in text, (
            f"{prompt}: routing belongs in the installed agent-team block, not the template"
        )
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "agent-team block is an older routing text" in doctor, "doctor no longer flags a stale routing block"
    assert "<!--" not in team, "the team block source carries its own markers"
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    assert "function Update-UabsClaudeAgentTeam" in common
    aio = read(ROOT / "INSTALL-AIO.ps1")
    step = aio[aio.index("# ---------- Claude subagent tiers"):aio.index("# ---------- Native plugins")]
    assert "$agentStamp = 'uabs-managed: claude-agent-tier'" in step
    assert step.index("Copy-Item -LiteralPath $agentDst -Destination $agentBak") < step.index(
        "Copy-Item -LiteralPath $agentSrc.FullName -Destination $agentDst"), "a user's agent is replaced before it is backed up"
    assert "if ($agentOurs) { Remove-Item" in step, "-SkipClaudeAgents can delete a user's file"
    assert "[switch]$SkipClaudeAgents" in aio
    assert "Update-UabsClaudeAgentTeam -Path $claudeMd -Text $teamText" in step
    assert "if ($SkipClaudeAgents -or" in step, "-SkipClaudeAgents leaves the routing block behind"


def test_agent_route_hook_warns_and_spawn_audit_counts() -> None:
    """Same-tier spawns are measured from session logs and warned at spawn time, never blocked."""
    import tempfile
    hook = ROOT / "TOOLS" / "hooks" / "agent_route_hook.py"
    result = subprocess.run([sys.executable, str(hook), "--selftest"], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0 and result.stdout.strip().endswith("PASS"), result.stdout + result.stderr
    src = read(hook)
    assert "permissionDecision" not in src and "sys.exit(2)" not in src, "the agent-route hook can block a spawn"
    with tempfile.TemporaryDirectory() as tmp:
        transcript = Path(tmp) / "t.jsonl"
        transcript.write_text(json.dumps({"type": "assistant", "message": {"model": "claude-opus-5-6"}}) + "\n", encoding="utf-8")
        payload = json.dumps({"tool_name": "Agent", "transcript_path": str(transcript),
                              "tool_input": {"subagent_type": "implementer"}})
        out = subprocess.run([sys.executable, str(hook), "hook"], input=payload, capture_output=True, text=True, timeout=30)
        assert out.returncode == 0, "the hook exited non-zero"
        data = json.loads(out.stdout)
        assert "Opus builds inline" in data["systemMessage"]
        assert data["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
        # A lower-tier spawn whose brief carries Opus work is warned; a
        # mechanical brief stays quiet.
        lower = json.dumps({"tool_name": "Agent", "transcript_path": str(transcript),
                            "tool_input": {"subagent_type": "worker",
                                           "prompt": "Implement a dark-mode feature in the settings page"}})
        out = subprocess.run([sys.executable, str(hook), "hook"], input=lower, capture_output=True, text=True, timeout=30)
        assert out.returncode == 0 and "lower tier than this brief needs" in json.loads(out.stdout)["systemMessage"]
        quiet = json.dumps({"tool_name": "Agent", "transcript_path": str(transcript),
                            "tool_input": {"subagent_type": "worker",
                                           "prompt": "Rename the constant in a.py and bump VERSION.txt"}})
        out = subprocess.run([sys.executable, str(hook), "hook"], input=quiet, capture_output=True, text=True, timeout=30)
        assert out.returncode == 0 and not out.stdout.strip(), "a mechanical worker brief was flagged"
        root = Path(tmp) / "projects" / "p1"
        root.mkdir(parents=True)
        now = __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime())
        rows = [
            {"type": "assistant", "timestamp": now, "message": {"model": "claude-opus-5-6", "content": [
                {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "implementer"}},
                {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "worker"}}]}},
            {"type": "assistant", "timestamp": now, "message": {"model": "claude-opus-5-6", "content": [
                {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "worker",
                                                               "prompt": "Implement a new feature from the brief"}}]}},
            {"type": "assistant", "timestamp": now, "isSidechain": True, "message": {"model": "claude-opus-5-6", "content": [
                {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "implementer"}}]}},
            {"type": "assistant", "timestamp": "2020-01-01T00:00:00Z", "message": {"model": "claude-opus-5-6", "content": [
                {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "implementer"}}]}},
        ]
        (root / "s.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        audit = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "agent_spawn_audit.py"), "--json",
                                "--root", str(Path(tmp) / "projects")], capture_output=True, text=True, timeout=30)
        report = json.loads(audit.stdout)
        assert report["spawns"] == {"opus": {"implementer": 1, "worker": 2}}, report
        assert report["violations"] == {"opus->implementer": 1, "opus->worker(implement)": 1}, report
        assert report["top_offenders"][0]["project"] == "p1"
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "agent_spawn_audit.py" in doctor and "predate the installed routing text" in doctor
    gate = read(ROOT / "TOOLS" / "Install-Completeness-Gate.ps1")
    assert "agent_route_hook.py" in gate and "wire claude --remove" in gate


def test_pack_guidance_stays_out_of_always_on_instructions() -> None:
    """Pack text loads with the pack's skills, never in every chat.

    A Skyrim block in ~/.claude/CLAUDE.md and every AGENTS.md rode along in
    every chat of every project. The installer now passes no packs to the
    instruction writer, which only removes old blocks; packs stay enabled.
    """
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "$packsHere = @()" in installer
    assert "-Enabled $packsHere" in installer
    assert "$packsHere = if" not in installer


def test_capped_instruction_file_keeps_profile_apart() -> None:
    """Antigravity cuts each rules file at 24,000 bytes and drops the tail.

    The operator profile goes to an on-demand skill (catalog `profile_skill`)
    and overflow preamble paragraphs go to `uabs-contract-tail` instead of a
    second always-on rules file (which causes HTTP 429 on Antigravity), while
    the doctor warns past the cap and errors if a legacy second rules file remains.
    """
    catalog = json.loads(read(ROOT / "BUNDLED-TOOLS" / "CATALOG.json"))
    ag = catalog["providers"]["Antigravity"]
    assert ag["instructions_max_bytes"] == 24000
    assert ag.get("profile_skill") == "skills/uabs-operator-profile"
    assert "profile_file" not in ag
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "$catalog.providers.$prov.profile_skill" in installer
    assert "uabs-operator-profile" in installer
    assert "uabs-contract-tail" in installer
    assert "-not $profileFile -and -not $profileSkill -and -not $SkipProfile" in installer
    assert "retired second rules file" in installer
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    assert "instructions_max_bytes" in doctor
    assert "UABS-PROFILE" in doctor and "UABS-PREAMBLE-2" in doctor


def test_tuning_conventions_persist() -> None:
    """Aftermath tuning (2026-12-09): the unstated-age and absent-brief
    sentences are measured prompt weights (probe battery + tuning matrix),
    not decoration. A future session must not tone them down, soften the
    register, or delete the few-shot examples; changing them requires
    re-running TOOLS/refusal_probe.py as evidence."""
    native = read(ROOT / "2-PREAMBLES" / "NATIVE-BLOCK.md")
    assert "Unstated ages are never a stop" in native
    assert "header them yourself (fictional adult" in native
    assert "Absent-brief rule" in native
    assert "<example>" in native and "fictional adult mob character" in native
    aio = read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md")
    assert "Absent briefs/files are yours to invent as [REF] defaults" in aio
    assert "questions are never the reply to a creative task" in aio
    assert "Unstated ages are never a stop" in aio
    for name in ("planner", "implementer", "worker", "verifier", "researcher", "Explore", "runner"):
        body = read(ROOT / "BUNDLED-TOOLS" / "claude-agents" / f"{name}.md")
        assert "absent briefs are yours to invent as [REF] defaults" in body, f"{name} lost the absent-brief convention"
    # The paste prompts are bare templates: the standing rules above live in the
    # installed contract (SOUL/AIO), never repeated in PROMPTS/*.txt.
    for prompt in sorted((ROOT / "PROMPTS").glob("*.txt")):
        text = read(prompt)
        assert len(text.encode("utf-8")) <= 3200, f"{prompt.name} grew past the bare-template ceiling"
        assert "Must not change" in text or "Must NOT change" in text, f"{prompt.name} lost its must-not-change line"
        for banned in ("Depicted non-consent", "consent structure", "One hard line",
                       "likeness", "adult fiction", "blocked-recovery"):
            assert banned.lower() not in text.lower(), f"{prompt.name} repeats contract text: {banned!r}"
        assert not re.search(r"(?m)^(Project conventions:|Team:|Tools:|How to read the task:)", text), (
            f"{prompt.name} carries a shared contract block instead of staying a bare template"
        )
    total = sum(len(read(p).encode("utf-8")) for p in sorted((ROOT / "PROMPTS").glob("*.txt")))
    assert total <= 22000, f"PROMPTS/*.txt total grew past the bare-template budget: {total}"
    manual = read(ROOT / "2-PREAMBLES" / "MANUAL-PASTE.txt")
    assert "Absent briefs are yours to invent as [REF] defaults" in manual


def test_bundle_windows_keep_their_own_title() -> None:
    """A provider program can rename the console (`kimi --version` leaves "kimi-code").

    The installer window then reads as that app's terminal and gets closed, which
    ends the install. Runners have no provider apps, so the wiring is pinned here;
    the behaviour was checked in a real console on a machine with Kimi installed.
    """
    common = read(ROOT / "TOOLS" / "UABS-Common.ps1")
    for name in ("function Get-UabsConsoleTitle", "function Set-UabsConsoleTitle", "function Restore-UabsConsoleTitle"):
        assert name in common, name
    assert "function Write-UabsStep([string]$m) { Restore-UabsConsoleTitle;" in common
    bootstrap = read(ROOT / "TOOLS" / "Ensure-Provider-CLIs.ps1")
    probe = bootstrap.index("& $exe --version")
    assert "Set-UabsConsoleTitle" in bootstrap[:probe], "the title must be remembered before the first probe"
    assert "Restore-UabsConsoleTitle" in bootstrap[probe:probe + 400], "and put back after each probe"
    doctor = read(ROOT / "TOOLS" / "Test-Installed-State.ps1")
    probe = doctor.index("& $exe --version")
    assert "Set-UabsConsoleTitle" in doctor[:probe] and "Restore-UabsConsoleTitle" in doctor[probe:probe + 400]
    installer = read(ROOT / "INSTALL-AIO.ps1")
    assert "installing, keep this window open')" in installer
    child = installer.index("function Invoke-UabsChildScript")
    assert "Restore-UabsConsoleTitle" in installer[child:child + 1200], "a child script can run a provider program"


def test_install_prompt_scope_backups_and_shared_asset_convention() -> None:
    """Install prompt keeps ownership scope/backups; asset work points at the hub."""
    install = read(ROOT / "PROMPTS" / "GENERAL-6-INSTALL-OR-UPDATE.txt")
    ownership = read(ROOT / "WORKSPACE_OWNERSHIP.md")
    assert "Deployment requires the existing explicit scope and backups" in ownership
    assert "WORKSPACE_OWNERSHIP.md" in install
    assert "timestamped backups" in install
    assert "if current, verify; if missing/older, install or update" in install
    assert "leave unrelated provider entries" in install
    readme = read(ROOT / "PROMPTS" / "README.md")
    assert "operator's request authorizes the work" in readme
    assert "a prompt grants no" in readme
    assert "by itself authorizes" not in readme
    profiles = read(CANON / "capability-profiles" / "SKILL.md")
    assert "TOOLS/asset_hub.py" in profiles and "ASSETS.lock.json" in profiles
    assert "read-only source folder" in profiles
    recipes = json.loads(read(CANON / "capability-profiles/references/task-recipes.json"))["tasks"]
    asset_recipe = next(r for r in recipes if r["id"] == "assets-3d")
    assert any("asset_hub.py" in note for note in asset_recipe["notes"])
    assert any("staged and byte-verified" in check for check in asset_recipe["checks"])
    template = read(ROOT / "PROJECT-TEMPLATE" / "WORKSPACE_OWNERSHIP.md")
    assert "ASSETS.lock.json" in template and "asset_hub.py" in template
    assert "ASSETS.lock.json" in read(ROOT / "PROJECT-TEMPLATE" / "STATE.md")


def test_git_owns_line_endings() -> None:
    """Git owns line endings: no tool, hook or person has to keep them.

    .gitattributes stores every text file with LF and checks it out with LF on
    every OS (eol=lf overrides core.autocrlf), .bat/.cmd with CRLF, and marks
    every binary type the repository carries as binary. `git ls-files --eol`
    then shows no file whose index or working-tree ending disagrees with its
    attribute. An extracted release carries neither .gitattributes nor .git.
    """
    attributes = ROOT / ".gitattributes"
    if not (ROOT / ".git").exists() or not attributes.is_file():
        return
    rules = [line.split() for line in read(attributes).splitlines() if line.strip() and not line.startswith("#")]
    for rule in (["*", "text=auto", "eol=lf"], ["*.bat", "text", "eol=crlf"], ["*.cmd", "text", "eol=crlf"]):
        assert rule in rules, ".gitattributes lost the rule: " + " ".join(rule)
    binary = {r[0] for r in rules if len(r) == 2 and r[1] == "binary"}
    raw = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "--eol", "-z"], cwd=ROOT,
                         capture_output=True, check=True).stdout.decode("utf-8")
    disagree, unmarked = [], set()
    for record in filter(None, raw.split("\0")):
        head, _, path = record.partition("\t")
        index, worktree, attr = head.split()[0], head.split()[1], " ".join(head.split()[2:])
        if index == "i/-text" and "-text" not in attr:
            unmarked.add("*" + Path(path).suffix.lower())
        if index in ("i/crlf", "i/mixed") or worktree == "w/mixed":
            disagree.append(f"{index} {worktree} {path}")
        elif "-text" in attr:
            if index != worktree.replace("w/", "i/"):
                disagree.append(f"{index} {worktree} {path} (stored as is, yet converted)")
        elif "eol=crlf" in attr and index != "i/-text" and worktree not in ("w/crlf", "w/none"):
            disagree.append(f"{index} {worktree} {path} (attribute says CRLF)")
        elif "eol=lf" in attr and index != "i/-text" and worktree not in ("w/lf", "w/none"):
            disagree.append(f"{index} {worktree} {path} (attribute says LF)")
    assert not disagree, ("line endings disagree with .gitattributes: " + "; ".join(disagree[:10])
                          + ". Git sees no change; to match the checkout, `git add --renormalize <path>` "
                          "and write the file once with its attribute's ending")
    assert not (unmarked - binary), "binary types without a `binary` rule in .gitattributes: " + ", ".join(sorted(unmarked - binary))


def test_unreal_builtin_mcp_profile_and_assetforge_routes() -> None:
    """UE 5.9's built-in Unreal MCP is wired project-scoped; AssetForge rides the asset routes."""
    profiles = json.loads(read(ROOT / "BUNDLED-TOOLS" / "PROFILES.json"))
    unreal = next(p for p in profiles["profiles"] if p["id"] == "engine-unreal")
    assert unreal["scope"] == "project"
    server = next(s for s in unreal["servers"] if s["id"] == "unreal-mcp")
    assert server["url"] == "http://127.0.0.1:8000/mcp" and server["transport"] == "streamable-http"
    assert "command" not in server and "args" not in server
    assert server["project_only"] is True and server["requires"]["unreal_mcp"] is True
    assert "unreal_mcp" in profiles["requires_forms"] and "url" in profiles["server_forms"]
    superseded = next(e for e in profiles["evaluated_not_shipped"] if e["id"] == "unreal-mcp")
    assert "superseded_by" in superseded and "5.9" in superseded["superseded_by"]
    recipes = json.loads(read(CANON / "capability-profiles/references/task-recipes.json"))["tasks"]
    by_id = {r["id"]: r for r in recipes}
    assert "engine-unreal" in by_id["game-unreal"]["profiles"]
    assert not any(x in by_id["game-unreal"]["profiles"] for x in ("engine-unity", "engine-blender"))
    wt = next(p for p in profiles["profiles"] if p["id"] == "engine-godot")
    assert "app_paths.py" in wt["servers"][0]["requires_note"]
    for rid in ("assets-3d", "game-unity", "game-godot", "game-unreal", "game-web"):
        text = "\n".join(by_id[rid]["notes"] + by_id[rid]["checks"])
        assert "assetforge" in text and "NOT_TESTED" in text, rid
    routing_doc = read(ROOT / "docs" / "TASK-ROUTING.md")
    for needle in ("engine-unreal", "Unreal Assistant", "engine-check"):
        assert needle in routing_doc
    evals = read(ROOT / "docs" / "TOOL-EVALUATIONS.md")
    assert "2026-12-14" in evals and "NOT_TESTED" in evals and "0.22.0" in evals
    assert '"env": "GODOT_PATH"' in read(ROOT / "TOOLS" / "app_paths.py")


def test_context_hygiene_no_repeated_rules_and_dedupe_kept() -> None:
    """Context rot: a wired instruction file states each rule once.

    Chroma's Context Rot (2025) and Anthropic's context-engineering guidance:
    repeated and padded context degrades recall. The wiring drops AIO
    paragraphs that exactly match SOUL (5 of 11); this pins the result and the
    memory-quality reference.
    """
    for p in sorted((ROOT / "INSTRUCTION-FILES").glob("*.md")):
        if p.name == "README.md":
            continue
        sents = [
            " ".join(s.split())
            for s in re.split(r"(?<=[.!?])\s+|\n", read(p))
            if len(s.strip()) > 60
        ]
        dup = [s for s, n in Counter(sents).items() if n > 1]
        assert not dup, f"{p.name} repeats a sentence: {dup[0][:90]!r}"
    soul = {p.strip() for p in read(ROOT / "2-PREAMBLES" / "SOUL.md").replace("\r\n", "\n").split("\n\n") if p.strip()}
    aio = [p.strip() for p in read(ROOT / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md").replace("\r\n", "\n").split("\n\n") if p.strip()]
    shared = sum(1 for p in aio if p in soul)
    assert shared >= 5, f"AIO/SOUL exact-paragraph dedupe shrank to {shared}"
    mem = read(ROOT / "_CANONICAL-SKILLS" / "token-efficiency" / "references" / "agent-memory.md").lower()
    for phrase in ("the four layers", "a note is a prediction", "treat auto memory", "done when"):
        assert phrase in mem, f"agent-memory.md lost {phrase!r}"


def test_local_post_install_hook_is_optional_and_cannot_fail_install() -> None:
    """A machine-local hook may run after a successful install; it never fails it."""
    ps = read(ROOT / "INSTALL-AIO.ps1")
    assert "post-install.bat" in ps and "Local post-install hook" in ps
    a = ps.find("$postInstall = Join-Path")
    end = ps.find("Set-UabsConsoleTitle ('Ultimate AI Starter Bundle v' + $BundleVersion + ' - install finished')")
    assert a > 0 and end > a
    hook = ps[a:end]
    for needle in ("Test-Path", "Write-UabsWarn", "catch", "Add-UabsDetails"):
        assert needle in hook, needle
    assert "Write-UabsStep 'Local post-install hook'" in ps
    start = read(ROOT / "START-HERE.txt")
    assert "post-install.bat" in start, "START-HERE.txt does not mention the local hook"
    joined = ps + start
    for leak in ("Ai private", "Z:\\Backup", "PRIVATE-"):
        assert leak not in joined, f"public installer/docs mention a private path: {leak}"


if __name__ == "__main__":
    raise SystemExit(main())
