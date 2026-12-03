"""Run every release check in order and stop at the first failure.

A single combined command must never hide an earlier failure, so each step's exit
code is checked immediately and the gate returns the failing step's code.

    python TOOLS/release_gate.py              # full local gate
    python TOOLS/release_gate.py --list       # show the steps
    python TOOLS/release_gate.py --extra "cmd"  # prove fail-fast on purpose
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def base_args(root):
    """Compare against the last release tag: the commits a release would publish."""
    out = subprocess.run(["git", "-C", str(root), "describe", "--tags", "--abbrev=0"],
                         capture_output=True, text=True)
    tag = out.stdout.strip()
    return ["--base", tag] if out.returncode == 0 and tag else []


def steps(root):
    py = sys.executable
    base_args_ = base_args(root)
    pw = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"]
    return [
        ("manifest matches the tree", [py, "TOOLS/verify_manifest.py"]),
        ("docs gate", [py, "TOOLS/verify_docs.py"]),
        ("version declarations agree", [py, ".github/scripts/check_versions.py"]),
        ("release contracts", [py, "TESTS/test_release_contract.py"]),
        ("task controller", [py, "TESTS/test_task_state.py"]),
        ("lesson ledger", [py, "TESTS/test_lesson.py"]),
        ("provider routing safety", [py, "TESTS/test_provider_routing.py"]),
        ("companion registry", [py, "TESTS/test_companion_registry.py"]),
        ("apps and forges by name", [py, "TESTS/test_app_paths.py"]),
        ("Hermes memory", [py, "TESTS/test_hermes_memory.py"]),
        ("skill listing scope", [py, "TESTS/test_skill_scope.py"]),
        ("upstream drift report", [py, "TESTS/test_upstream_drift.py"]),
        ("recommended skill packs", [py, "TESTS/test_recommended_skills.py"]),
        ("skill routing", [py, "TESTS/test_skill_routing.py"]),
        ("task routing", [py, "TESTS/test_task_route.py"]),
        ("task router hook", [py, "TESTS/test_task_router_hook.py"]),
        ("msix appdata redirect", [py, "TESTS/test_msix_redirect.py"]),
        ("claude context audit", [py, "TESTS/test_claude_context_audit.py"]),
        ("ponytail mode", [py, "TESTS/test_ponytail_mode.py"]),
        ("ponytail integration", [py, "TESTS/test_ponytail_integration.py"]),
        ("line endings", [py, "TESTS/test_line_endings.py"]),
        ("line-ending churn", [py, "TOOLS/check_line_endings.py"] + base_args_),
        ("working-tree line endings", [py, "TOOLS/check_line_endings.py"]),
        ("staged line endings", [py, "TOOLS/check_line_endings.py", "--staged"]),
        ("privacy boundary", [py, "TESTS/test_privacy_boundary.py"]),
        # CI's release contracts. The trunk flow pushes after this gate, so a
        # contract that only CI ran turned main red after a local PASS.
        ("workspace ownership", [py, "TESTS/test_workspace_ownership.py"]),
        ("product delivery", [py, "TESTS/test_product_delivery.py"]),
        ("release provenance", [py, "TESTS/test_release_provenance.py"]),
        ("gateway guard lifecycle", [py, "TESTS/test_gateway_guard_lifecycle.py"]),
        ("version bump", [py, "TESTS/test_version_bump.py"]),
        ("skill-creator eval", [py, "TESTS/test_skill_creator_eval.py"]),
        ("skill trigger parser", [py, "TESTS/test_skill_trigger_parser.py"]),
        ("knowledge contract", [py, "TESTS/test_knowledge_contract.py"]),
        ("shared shell config", [py, "TESTS/test_shared_shell.py"]),
        ("Hermes bootstrap", [py, "TESTS/test_hermes_bootstrap.py"]),
        ("AI attribution stripping", [py, "TESTS/test_ai_attribution.py"]),
        ("MCP protocol framing", [py, "TESTS/test_mcp_protocol.py"]),
        ("ponytail auto classifier", [py, "TESTS/test_ponytail_auto.py"]),
        ("free game tools", [py, "TESTS/test_free_game_tools.py"]),
        ("gate parity", [py, "TESTS/test_gate_parity.py"]),
        ("stop hook recursion guard", [py, "TESTS/test_stop_hook_guard.py"]),
        ("field reports", [py, "TESTS/test_field_report.py"]),
        ("machine locks", [py, "TESTS/test_machine_lock.py"]),
        ("backup pruning", [py, "TESTS/test_prune_backups.py"]),
        ("pack gate", pw + ["TESTS/Test-Pack.ps1"]),
        ("Core artifact from its own tree", core_artifact),
    ]


def core_artifact(root=ROOT):
    """CI's last pack-gate step: build Core, extract it, verify it from inside."""
    py = sys.executable
    with tempfile.TemporaryDirectory(prefix="uabs-core-gate ") as td:
        out = Path(td)
        build = subprocess.run([py, "TOOLS/build_release.py", "--root", ".", "--outdir", str(out), "--core-only"],
                               cwd=str(root), capture_output=True, text=True, errors="replace")
        if build.returncode != 0:
            return build
        prefix = "Ultimate-AI-Starter-Bundle-" + (root / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
        extract = out / "extracted-core"
        unzip = subprocess.run([py, "-m", "zipfile", "-e", str(out / (prefix + "-Core.zip")), str(extract)],
                               capture_output=True, text=True, errors="replace")
        if unzip.returncode != 0:
            return unzip
        top = extract / prefix
        return subprocess.run([py, str(top / "TOOLS" / "verify_product.py")], cwd=str(top),
                              capture_output=True, text=True, errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--extra", action="append", default=[],
                    help="run this command after the listed steps; used to prove fail-fast")
    args = ap.parse_args()

    plan = steps(ROOT)
    if args.list:
        for name, cmd in plan:
            print("%-32s %s" % (name, cmd.__name__ if callable(cmd) else " ".join(cmd)))
        return 0

    for name, cmd in plan:
        print("==> %s" % name, flush=True)
        if callable(cmd):
            result = cmd()
            tail = [l for l in (result.stdout + result.stderr).splitlines() if l.strip()]
            if result.returncode != 0:
                print(chr(10).join(tail[-40:]))
                print("RELEASE GATE: FAIL at '%s' (exit %d)" % (name, result.returncode))
                return result.returncode
            if tail:
                print("    %s" % tail[-1])
            continue
        # Capture so a failure prints its own reason instead of vanishing above
        # the next step's output; a passing step keeps only its last line.
        env = os.environ.copy()
        if Path(cmd[0]).name.lower() == "powershell.exe":
            # Python does not perform PowerShell 7's compatibility launch cleanup.
            # An inherited PS7 module path can shadow WinPS 5.1's standard modules
            # and make Get-FileHash disappear. Let the child build its own defaults.
            env = {k: v for k, v in env.items() if k.upper() != "PSMODULEPATH"}
        result = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                                errors="replace", env=env)
        tail = [l for l in (result.stdout + result.stderr).splitlines() if l.strip()]
        if result.returncode != 0:
            print(chr(10).join(tail[-40:]))
            print("RELEASE GATE: FAIL at '%s' (exit %d)" % (name, result.returncode))
            return result.returncode
        if tail:
            print("    %s" % tail[-1])

    for cmd in args.extra:
        print("==> extra: %s" % cmd, flush=True)
        result = subprocess.run(cmd, cwd=str(ROOT), shell=True)
        if result.returncode != 0:
            print("RELEASE GATE: FAIL at extra step (exit %d)" % result.returncode)
            return result.returncode

    print("RELEASE GATE: PASS (%d checks)" % (len(plan) + len(args.extra)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
