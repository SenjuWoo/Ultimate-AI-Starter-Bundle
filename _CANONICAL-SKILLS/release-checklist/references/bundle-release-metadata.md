---
name: bundle-release-metadata
description: "Use when shipping a bundle change or fixing a red manifest/version CI gate."
version: 1.0.0
author: Ultimate-AI-Starter-Bundle
license: MIT
metadata:
  hermes:
    tags: [release, ci, manifest, maintenance]
    related_skills: [ci-convergence, release-checklist]
---

# Bundle release metadata

## When to Use

- You are about to commit a change to any shipped file in this bundle.
- CI is red on `MANIFEST verifies against the tree`, a version string, or a docs gate.
- You regenerated a preamble, an instruction archive or a bundled payload.

## Rule

Generated files are never hand-edited, and one of them (MANIFEST.json) is what
`TOOLS/build_release.py` uses to decide what ships. A stale manifest is a
missing file in the release, not a cosmetic diff.

| Generated | Producer |
|---|---|
| `MANIFEST.json` | `python TOOLS/generate_manifest.py .` |
| `BUNDLED-TOOLS/packs/*/legacy/*` | installer archive step |
| `BUNDLED-TOOLS/{CATALOG,PROFILES,OFFLINE-MANIFEST}.json`, `VALIDATION.json` | release stamps |
| `VERSION.txt` | single source for the installer banner and `install-state.json` |

## Order of operations

1. Edit content. Skills are edited only in `_CANONICAL-SKILLS`; every provider installs from it.
2. Finish every other edit, local install and test run: an install or a test can
   create a new archive.
3. **Last**, run `TOOLS\Refresh-Release-Metadata.ps1`: it regenerates and verifies
   `MANIFEST.json`, then checks the version strings and the docs. After any later
   edit, run it again. The gate (`release-checklist` step 4) checks that tree.

## Red CI on the manifest

```
python TOOLS/generate_manifest.py .
python .github/scripts/verify_manifest.py
git add MANIFEST.json && git commit -m "<version>: regenerate manifest" && git push
```

`ci.yml` now refreshes the manifest before the tests, so a stale committed copy
cannot fail the run; the gate still fails when a recorded hash does not match a
file, which is the case that matters. Converge the new SHA (ci-convergence /
Wait-External) and read its verdict back before calling the manifest fixed: a
fix-push whose own CI was never read is an assumption, not a repair.

## Publishing

Bundle releases publish themselves: `.github/workflows/release.yml` runs after
CI passes on a main commit whose `VERSION.txt` has no tag yet, waits for every
other check, builds twice, requires identical bytes, attaches checksums, a build
receipt, an SBOM and the observed checks, attests, publishes and re-downloads to
compare. Manual fallback: `TOOLS/Build-Release.ps1`.

## Evidence commit

This bundle records a release's CI, Release and alert read-backs in an evidence commit
(STATE, QUALITY, PLAN). That push starts a second full CI run on the evidence commit: wait
for its exact-SHA checks and alerts before reporting done, and report them in the session.
Never commit that second read-back, or every evidence commit would need its own.

## Architecture decisions

`docs/decisions/` holds one ADR per decision a future maintainer could undo by
accident, indexed in `docs/decisions/README.md`. A new record needs context,
options, decision, evidence, consequences and a revisit trigger; the
maintainability audit fails a record missing any of them.

Before changing an invariant, read the ADR that owns it. If the decision has
changed, write a new ADR that supersedes the old one; do not silently rewrite
history.

## Maintainability audit

`python TOOLS/audit_maintainability.py . --strict` reports duplicate
non-generated files, skills over 500 lines, orphaned tools and TODO markers.
Known mirrors (workspace AIO, LICENSE) are allowlisted by
path. The pack gate runs it, so a new hard duplicate fails CI.

## Git hooks

`.\TOOLS\Install-GitHooks.ps1` (and every install run) sets
`core.hooksPath=.githooks`. `pre-commit` refuses a stale `MANIFEST.json` or a
version mismatch, so the commit that would
have been red never leaves the machine; `commit-msg` strips AI attribution
lines and `pre-push` refuses a push that still carries one.

## Learned

- Stage new files before `python TOOLS/generate_manifest.py`. The manifest is
  built from `git ls-files`, so an untracked file is silently absent and the
  gate's count is wrong even though the file exists on disk. (Lesson L002.)
