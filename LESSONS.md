# Lessons

Durable, evidence-backed lessons from real work. A promoted lesson also lives in
the skill or reference it names; an unverified guess never does.

Status: `observed` (seen once, not reproduced) -> `verified` (evidence recorded)
-> `promoted` (merged into the bundle) or `rejected` (tried, wrong - keep the
reason so it is not retried).

| ID | Date | Scope | Lesson | Evidence | Status | Promoted to |
|---|---|---|---|---|---|---|
| L001 | 2026-11-29 | bundle | The Release workflow owns tag creation: push main and let it tag; a pre-pushed tag with no release is a manual-decision stop. | cmd:gh run rerun 46283528426 @ 4de7fdb exit=0 | promoted | _CANONICAL-SKILLS/ci-convergence/references/learned.md |
| L002 | 2026-11-29 | bundle | Stage new files before generating MANIFEST.json; it is built from git ls-files, so an untracked file is silently absent. | cmd:python TOOLS/generate_manifest.py @ c478701 exit=0 | promoted | _CANONICAL-SKILLS/bundle-release-metadata/SKILL.md |
| L003 | 2026-11-29 | bundle | The installer defers live Hermes plugin/profile wiring while the gateway runs; a skills-only pass leaves the active profile's skill copy stale. | file:STATE.md | promoted | _CANONICAL-SKILLS/release-checklist/SKILL.md |
| L004 | 2026-11-29 | machine | A pm-installed Hermes launcher imports hermes_platform from its workspace copy; after an update, sync the workspace .py files from the checkout or hermes fails with ModuleNotFoundError: hermes_platform.resolver.git. | cmd:hermes --help @ 9977bdb exit=0 | verified | - |
| L005 | 2026-11-30 | hermes-mcp | Hermes per-profile MCP config: a global 'hermes mcp add' lands in the code profile, and a stale GHIDRA path in that profile points rea at a folder that does not exist | profiles/code/config.yaml had GHIDRA_INSTALL_DIR=...\sandbox\tools\ghidra-12.1.4 (absent); the real install is ...\sandbox\tools\ghidra (Ghidra/application.properties application.version=12.2). Fixed 2026-11-30, backup config.yaml.bak-healthcheck-20261130-194045; hermes mcp list shows rea enabled. Also: rbforge agent connect hermes wrote robloxforge into profiles/code/config.yaml (enabled:false by design), not the default profile. | observed | - |
| L007 | 2026-11-30 | windows | Windows: create a directory junction (PowerShell New-Item -ItemType Junction) where a POSIX dir symlink gets EPERM; Node lstat/realpath treat it as a symlink, so 'managed link' checks pass | cmd:node bin/img2threejs.mjs doctor -> 'managed' @ 0c0c49b exit=0; fs.symlinkSync(...,'dir') fails EPERM, fs.symlinkSync(...,'junction') succeeds in the same temp dir | observed | - |
| L008 | 2026-12-01 | testing: env-override fixes in tools that persist state | A red-phase test for an env-var override must also redirect the default location (e.g. LOCALAPPDATA), or the unfixed code writes the machine's real state | comfy-forge 0.11.2: new COMFY_FORGE_STATE_DIR installer test, first (failing) run let Ensure-AnimaSwarmUI.ps1 replace the real anima-swarmui.json frontends; restored by hand; test now also points LOCALAPPDATA at scratch (TESTS/Test-AnimaInstall.ps1 4b) | observed | - |
