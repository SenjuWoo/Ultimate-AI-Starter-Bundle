r"""Generate BUNDLED-TOOLS/RETIRED-SKILLS.json from this repository's own history.

The installer copies the canonical tree into every provider's skills directory.
It has never removed a skill that the pack STOPPED shipping, so a machine
installed against v7 still carries the v7 names forever. Measured on the
maintainer's machine at v8.2.0: seven retired skills present in three provider
trees, twenty-one directories, every one of them loaded and offered to the agent
alongside the skill that replaced it.

That is worse than clutter. `skyrim-kid-distribution` and `kid-authoring` both
claim to own KID syntax, and the retired one documents the older dialect.

The retired set is derived rather than hand-maintained: every directory name
that has ever existed under a canonical skills tree, minus the names that exist
now. Hand-maintaining it would drift the first time someone renamed a skill and
forgot, which is exactly the failure being fixed.

    python TOOLS/generate_retired_skills.py

CI cannot rely on full history (checkout may be shallow), so the RESULT is
committed and a contract checks it against the current tree; the generator is
only re-run when a skill is renamed or removed.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CANON = os.path.join(ROOT, "_CANONICAL-SKILLS")
OUT = os.path.join(ROOT, "BUNDLED-TOOLS", "RETIRED-SKILLS.json")

# Canonical tree has been renamed across major versions; history spans all of
# them, and a name retired under the old root is just as stale today.
TREES = ("_CANONICAL-SKILLS", "_V7-CANONICAL-SKILLS", "_V5-CANONICAL-SKILLS")

# Replacement is stated where one exists, so the removal notice can say what to
# use instead rather than only what is going away.
SUCCESSORS = {
    "skyrim-kid-distribution": "kid-authoring",
    "skyrim-spid-distribution": "spid-authoring",
    "skyrim-archive": "skyrim-assets-pbr",
    "skyrim-esp": "skyrim-plugin-authoring",
    "skyrim-mcm": "skyrim-papyrus-modding",
    "skyrim-papyrus": "skyrim-papyrus-modding",
    "skyrim-skse": "skse-plugin-authoring",
    "skyrim-forge-bridge": "skyrim-forge",
    "spookys-automod-toolkit": "skyrim-forge",
    # Skyrim Forge 6.15 retired it; houseCARL ships the OAR skill under its new name.
    "oar-authoring": "open-animation-replacer",
    # Moved to the owner's forges, which ship their own (richer) copies.
    "roblox-game-development": "ai-tooling-stack",
    "saints-row-modding": "ai-tooling-stack",
    "minecraft-modding": "ai-tooling-stack",
    # One-page discipline skills folded into routers (their bodies are reference files there).
    "adversarial-self-review": "reasoning-discipline",
    "ambiguity-resolution": "reasoning-discipline",
    "api-compatibility": "reliability-engineering",
    "artifact-proof": "verification-discipline",
    "artifact-provenance": "verification-discipline",
    "assumption-audit": "reasoning-discipline",
    "automation-first": "reasoning-discipline",
    "compatibility-matrix": "verification-discipline",
    "concurrency-safety": "reliability-engineering",
    "condition-based-waiting": "reliability-engineering",
    "config-preservation": "reliability-engineering",
    "context-compaction-fidelity": "token-efficiency",
    "contradiction-detection": "reasoning-discipline",
    "data-integrity": "reliability-engineering",
    "dependency-capability-check": "reasoning-discipline",
    "deterministic-selection": "reliability-engineering",
    "edge-case-matrix": "verification-discipline",
    "environment-parity": "verification-discipline",
    "error-taxonomy": "reliability-engineering",
    "evidence-calibration": "reasoning-discipline",
    "failure-injection-testing": "verification-discipline",
    "failure-recovery-loop": "verification-discipline",
    "fallback-degradation": "reliability-engineering",
    "fresh-install-proof": "verification-discipline",
    "invariant-driven-design": "reliability-engineering",
    "migration-rollback": "reliability-engineering",
    "minimal-reproducer": "verification-discipline",
    "numerical-sanity-check": "verification-discipline",
    "partial-success-accounting": "reliability-engineering",
    "path-portability": "reliability-engineering",
    "performance-evidence": "verification-discipline",
    "process-lifecycle-cleanup": "reliability-engineering",
    "prompt-cache-discipline": "token-efficiency",
    "real-boundary-testing": "verification-discipline",
    "reasoning-economy": "token-efficiency",
    "regression-sweep": "verification-discipline",
    "reproducible-builds": "verification-discipline",
    "requirements-traceability": "reasoning-discipline",
    "resource-budgeting": "token-efficiency",
    "retry-idempotency": "reliability-engineering",
    "schema-evolution": "reliability-engineering",
    "secret-hygiene": "reliability-engineering",
    "security-boundaries": "reliability-engineering",
    "shell-boundary-safety": "reliability-engineering",
    "side-effect-safety": "reliability-engineering",
    "source-of-truth": "reasoning-discipline",
    "supply-chain-verification": "reliability-engineering",
    "test-oracle-quality": "verification-discipline",
    "transactional-updates": "reliability-engineering",
    "upgrade-path-testing": "verification-discipline",
    "user-intent-lock": "reasoning-discipline",
    "version-sync": "verification-discipline",
    # v8.68.0 consolidations: 23 sub-skills moved into 13 parent references/ subdirs.
    "bethesda-creation-modding": "game-modding",
    "paradox-modding": "game-modding",
    "unity-mod-frameworks": "game-modding",
    "unreal-mod-frameworks": "game-modding",
    "build-mcp-app": "build-mcp-server",
    "build-mcpb": "build-mcp-server",
    "obsidian-bases": "obsidian-markdown",
    "obsidian-cli": "obsidian-markdown",
    "json-canvas": "obsidian-markdown",
    "defuddle": "tool-discovery",
    "skill-creator": "writing-skills",
    "skill-discovery": "writing-skills",
    "capability-routing": "capability-profiles",
    "check-work": "verification-discipline",
    "observability-first": "reliability-engineering",
    "mod-workspace-organization": "workspace-organization",
    "one-shot-completion": "coding-discipline",
    "scratch-hygiene": "coding-discipline",
    "ci-convergence": "release-checklist",
    "bundle-release-metadata": "release-checklist",
    "public-copy-durability": "release-checklist",
    "c-game-regression-testing": "game-production-quality",
    "codeburn": "token-efficiency",
}

# Skills this pack never SHIPPED but now supersedes. The mega-pack was copied
# onto machines by hand and lived in every provider tree while existing in no
# repository; its 73 skills are consolidated into the routers below. On a machine
# that has both, the loose copy competes with the skill that absorbed it -- so the
# derived history list cannot see them and they are declared instead.
#
# Deliberately absent: autonomous-ai-agents (a Hermes CATEGORY directory holding
# Hermes' own docs, not ours to remove). Retiring a skill removes only copies whose
# digest matches this pack's ledger, so a forge's own copy of the same name stays.
ABSORBED = {
    'arma3-modding': 'game-modding',
    'baldurs-gate3-modding': 'game-modding',
    'bannerlord-modding': 'game-modding',
    'barotrauma-modding': 'game-modding',
    'beamng-modding': 'game-modding',
    'cities-skylines2-modding': 'game-modding',
    'ck3-modding': 'game-modding',
    'cyberpunk2077-modding': 'game-modding',
    'dayz-modding': 'game-modding',
    'divinity-original-sin2-modding': 'game-modding',
    'dont-starve-together-modding': 'game-modding',
    'dotnet-harmony-patching': 'game-modding',
    'eu4-modding': 'game-modding',
    'factorio-modding': 'game-modding',
    'fallout4-modding': 'game-modding',
    'game-mod-assets': 'game-modding',
    'game-mod-code-review': 'game-modding',
    'game-mod-crash-diagnostics': 'game-modding',
    'game-mod-development': 'game-modding',
    'game-mod-facts': 'game-modding',
    'game-mod-load-order-compatibility': 'game-modding',
    'game-mod-memory': 'game-modding',
    'game-mod-native-plugin': 'game-modding',
    'game-mod-packaging': 'game-modding',
    'game-mod-performance-profiling': 'game-modding',
    'game-mod-reworking': 'game-modding',
    'game-mod-runtime-patching': 'game-modding',
    'game-mod-ship-gate': 'game-modding',
    'game-mod-tool-router': 'game-modding',
    'game-mod-unknown-game-fallback': 'game-modding',
    'game-mod-versioned-workspace': 'game-modding',
    'garrys-mod-modding': 'game-modding',
    'hoi4-modding': 'game-modding',
    'kerbal-space-program-modding': 'game-modding',
    'lethal-company-modding': 'game-modding',
    'local-ai-tooling-ops': 'mcp-server-diagnostics',
    'minecraft-content-datagen-worldgen': 'ai-tooling-stack',
    'minecraft-data-components-attachments': 'ai-tooling-stack',
    'minecraft-fabric-quilt-modding': 'ai-tooling-stack',
    'minecraft-forge-neoforge-modding': 'ai-tooling-stack',
    'minecraft-java-game-modding': 'ai-tooling-stack',
    'minecraft-java-modding': 'ai-tooling-stack',
    'minecraft-library-api-integrations': 'ai-tooling-stack',
    'minecraft-mixins-access-control': 'ai-tooling-stack',
    'minecraft-modpack-scripting': 'ai-tooling-stack',
    'minecraft-multiloader-architectury': 'ai-tooling-stack',
    'minecraft-networking-persistence': 'ai-tooling-stack',
    'minecraft-rendering-animation': 'ai-tooling-stack',
    'minecraft-testing-porting-release': 'ai-tooling-stack',
    'no-mans-sky-modding': 'game-modding',
    'noita-modding': 'game-modding',
    'oxygen-not-included-modding': 'game-modding',
    'palworld-modding': 'game-modding',
    'paradox-clausewitz-jomini-modding': 'game-modding',
    'project-zomboid-modding': 'game-modding',
    'repo-release-sweep': 'release-checklist',
    'rimworld-harmony-modding': 'ai-tooling-stack',
    'risk-of-rain2-modding': 'ai-tooling-stack',
    'roblox-docs': 'ai-tooling-stack',
    'satisfactory-sml-modding': 'game-modding',
    'slay-the-spire-modding': 'game-modding',
    'space-engineers-modding': 'game-modding',
    'stardew-valley-modding': 'game-modding',
    'starfield-modding': 'game-modding',
    'stellaris-modding': 'game-modding',
    'subnautica-nautilus-modding': 'game-modding',
    'terraria-tmodloader-modding': 'game-modding',
    'unity-bepinex-harmony': 'game-modding',
    'unreal-ue4ss-modding': 'game-modding',
    'valheim-jotunn-modding': 'game-modding',
    'victoria3-modding': 'game-modding',
    'witcher3-redkit-modding': 'game-modding',
    'xcom2-modding': 'game-modding',
}


def git(*args: str) -> str:
    proc = subprocess.run(["git"] + list(args), cwd=ROOT,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit("git %s failed: %s" % (" ".join(args), proc.stderr.strip()))
    return proc.stdout


def main() -> int:
    ever: set[str] = set()
    log = git("log", "--all", "--name-only", "--pretty=format:",
              "--diff-filter=AMD", "--", *TREES)
    for line in log.splitlines():
        line = line.strip().replace("\\", "/")
        if "/" not in line:
            continue
        parts = line.split("/")
        # A skill is a directory below the tree. Root files such as
        # THIRD-PARTY-NOTICES.md have only two path components and must never
        # become cleanup targets.
        if len(parts) >= 3 and parts[0] in TREES:
            ever.add(parts[1])

    current = {d for d in os.listdir(CANON)
               if os.path.isdir(os.path.join(CANON, d))}
    # Derived history plus declared absorptions; both are stale on a machine.
    # The committed PACKS.json list, never the installed Forge's PACK.json: this
    # output is committed and must not depend on the machine that generated it.
    # Clean-StaleState.ps1 skips the installed Forge's own names at run time.
    packs =json.loads((Path(ROOT) / 'BUNDLED-TOOLS/PACKS.json').read_text(encoding='utf-8-sig'))
    external = {name for pack in packs['packs'].values() if pack.get('owner') for name in pack['skills']}
    # An opt-in skill (BUNDLED-TOOLS/optional-skills) left the default tree but is
    # still shipped: retiring it would delete a copy its component just installed.
    optional_root = Path(ROOT) / "BUNDLED-TOOLS" / "optional-skills"
    optional = {d.name for d in optional_root.iterdir() if d.is_dir()} if optional_root.is_dir() else set()
    retired = sorted(((ever | set(ABSORBED)) - current) - external - optional)

    # A name that is both retired and current is a contradiction; guard rather
    # than emit a list that would delete a shipped skill.
    for name in retired:
        assert name not in current, name

    unknown = [n for n in retired if n not in SUCCESSORS and n not in ABSORBED]
    if unknown:
        print("NOTE: no successor recorded for: %s" % ", ".join(unknown))

    payload = {
        "schema": 1,
        "generated_by": "TOOLS/generate_retired_skills.py",
        "why": (
            "Skills this pack used to ship and no longer does, plus skills it "
            "ABSORBED that were never shipped from here. The installer "
            "copies the canonical tree in but never removed what left it, so a "
            "machine installed against an older version kept loading the "
            "superseded skill next to its replacement -- two skills claiming "
            "the same domain, the retired one documenting the older dialect."
        ),
        "current_skill_count": len(current),
        "retired": [
            {"name": n, "superseded_by": SUCCESSORS.get(n) or ABSORBED.get(n)}
            for n in retired
        ],
    }
    text = json.dumps(payload, indent=2, ensure_ascii=True) + "\n"
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print("%d current skills, %d retired -> %s"
          % (len(current), len(retired), os.path.relpath(OUT, ROOT)))
    for entry in payload["retired"]:
        print("  %-28s -> %s" % (entry["name"], entry["superseded_by"] or "(no successor)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
