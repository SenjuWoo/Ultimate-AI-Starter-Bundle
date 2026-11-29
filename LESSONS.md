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
