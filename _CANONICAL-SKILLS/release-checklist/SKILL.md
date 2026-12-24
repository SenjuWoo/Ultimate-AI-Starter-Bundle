---
name: release-checklist
description: "Release checklist: version bumps, CI convergence, alerts, bundle metadata, durable copy, and shipped asset proof."
compatibility: Windows 10/11; PowerShell 5.1 and Python 3; gh CLI authenticated.
metadata:
  version: 1.2.0
  updated: '2026-10-10'
---

# Release checklist

Run in order; skip only a step that does not apply to this repository, and say so.
The ones that look redundant previously shipped broken releases. Nothing below depends on memory:
each step reads the repo's actual files.

## Default flow

Sync the live install through the ownership-aware installer (for skills only:
`powershell -NoProfile -ExecutionPolicy Bypass -File INSTALL-AIO.ps1 -SkillsOnly -SkipNativePlugins -SkipStarterSettings -SkipPreamble -SkipCleanup`).
Use the selected providers; preserve local override hashes and native-owned skills.
Sync the local bundle, run the FULL installer locally from this tree, and
read its log (INSTALL COMPLETE + final doctor PASS) BEFORE committing. A
clean-machine CI install cannot see upgraded-machine convergence failures
(stale pins in existing Hermes profiles, live registrations), and an
open-Hermes run defers profile migration, so report any remaining deferral
rather than calling it applied. Only then commit -> push -> converge CI on
the exact pushed SHA -> tag -> publish -> verify the shipped bytes (steps
5-7). The installer never closes running AI apps.

Put planned changes and local evidence in the release commit. Keep final
publication receipts in release assets/job records and local diagnostics; fold
source ledger updates into the next substantive change. This bundle is the
exception: it records the release's CI/Release/alerts read-backs in an
evidence commit (STATE/QUALITY/PLAN), and that push triggers a second full
CI wave on the evidence SHA. That wave is the final-tree proof for the doc
edits: wait for its exact-SHA checks and alerts read-back exactly as in
step 5 before reporting done, and report the conclusions in the session -
never commit the read-back itself, or every evidence commit would need its
own evidence commit.

## 0. Prove the public surface

- Edited the pack's own preamble (`2-PREAMBLES/SOUL.md` or
  `0-NATIVE-REASONING/AIO-INSTRUCTION.md`)? Run `python TOOLS/build_instruction_files.py` to regenerate `INSTRUCTION-FILES/`.

For new repositories, also apply `github-fleet-maintenance`'s repository completion contract: real CI, applicable security settings, CodeQL/scanning and Dependabot must be verified separately from files merely existing. Resolve publication authorization from the current request and earlier approvals; prepare the release fully before asking if approval is still missing.

Before versioning, make the repository understandable and credible without requiring the user to open the source tree:

- one sentence saying what it does and who it is for;
- a real final-state hero screenshot or short demo near the top when the product has a visual surface;
- a small feature list, quick start, supported platform/requirements, and an honest current-status note;
- a compact gallery for distinct workflows, with alt text and captions that explain what each image proves;
- verification/test commands and results kept separate from unperformed runtime tests;
- authors, data/assets, licences, permissions, and source provenance; and
- no stale screenshots, placeholders, private paths, tokens, personal data, or claims unsupported by the shipped artifact. A GitHub CHANGELOG and release body are public user-facing text too: product facts only, no personal names, machine paths or session stories (see `references/public-copy-durability.md`);
- public copy stays true across releases: no version numbers, dates or counts on platform-locked pages (Nexus, Steam, itch, forums) - the version lives in the platform's version field and the changelog, and agent-editable surfaces are the only place per-release facts may be scattered. See `references/public-copy-durability.md`.

Inspect the rendered README/release page and the actual image pixels with `visual-verification`. A file existing is not visual proof.
If no real final-state screenshot is available, say so and provide a capture plan instead of inventing one.

## 1. Read the CI workflow before touching anything

    cat .github/workflows/*.yml

List every job and every command it runs. CI checks things the local gate does
NOT — treat the workflow as the contract. Common CI-only traps:

- A version-consistency script (`.github/scripts/check_versions.py`) that
  requires a `## X.Y.Z` section in `CHANGELOG.md` (the date is convention, not
  checked); that section is also the release body.
- A manifest verifier (`.github/scripts/verify_manifest.py`) that hashes every
  tracked file — adding/removing/renaming a file without regenerating
  `MANIFEST.json` fails it.

## 2. Bump the version in EVERY place CI checks

This bundle: `python .github/scripts/check_versions.py --set X.Y.Z` rewrites every
declaration; then write the `## X.Y.Z` changelog section. Elsewhere:

    grep -rn '<old-version>' --include='*.md' --include='*.txt' \
      --include='*.ps1' --include='*.json' --include='*.toml' --include='*.py' .

Then read `check_versions.py` (if present) and satisfy its exact file list —
it names files a blind grep can miss (AIO banner vs state, CATALOG, the
changelog section). Write the `## X.Y.Z` section for the new version even if the entry
is three lines; its absence is the #1 CI failure.

## 3. Regenerate integrity manifests

If the repo has `MANIFEST.json` + a generator (`TOOLS/generate_manifest.py`):

    python TOOLS/generate_manifest.py .
    python .github/scripts/verify_manifest.py   # expect 0 missing / 0 mismatch

Regenerate after ANY file add/remove/rename, not just content edits. Run the
verifier — a manifest that "looks fine" but was never verified is not proof.

## 4. Run the local gate

    python TOOLS/release_gate.py --jobs 3   # this bundle; elsewhere the project's own gate

On a PC that other work keeps busy, do not run it locally: push the commit to a
temporary branch, start CI on that branch by hand, run the steps CI leaves out one
by one, and delete the branch after the release.

A local PASS is necessary but NOT sufficient — see step 5.

## 4b. Install-test from this tree, before pushing

    powershell -NoProfile -ExecutionPolicy Bypass -File INSTALL-AIO.ps1 -Unattended

`-Unattended`: an agent-run install must never raise a UAC prompt; updates that need
administrator approval are deferred and logged (`build-tools.log` `update-deferred`).
Read the log tail: `INSTALL COMPLETE` and the final installed-state doctor
PASS are required before step 5. This is the only step that exercises
convergence on an already-installed machine. 8.56.15 shipped a stale Hermes
profile pin (context7 4.7.0 vs catalog 4.9.5) that a clean CI install and an
open-Hermes (deferred-migration) install both passed, and only the closed
install failed. Catalog npx pins now converge in the installer itself, but
the install test stays: it is the proof, not the hope.

## 5. Push, then converge CI for the exact pushed commit

**REQUIRED SUB-GUIDE:** Read `references/ci-convergence/GUIDE.md` (also `references/ci-convergence/references/{github-alerts,learned}.md`).

Also consult when needed: `references/bundle-release-metadata.md` (bundle manifest/version CI gates) and `references/public-copy-durability.md` (durable release/store copy).

Record the exact pushed SHA and keep it as the release identity:

    SHA=$(git rev-parse HEAD)
    git push origin HEAD

Do not use "latest on main" as a proxy. Query workflow/check state for that
**exact pushed SHA**. GitHub CLI examples:

    uabs wait -GitHubRun auto -Repo OWNER/REPO -Sha FULL_SHA

`references/ci-convergence/GUIDE.md` owns the verdict truth table, branch policy and lifecycle.
`uabs wait` prints explicit evidence for both green and red, reads
check-runs and external statuses, and bounds waiting and failure output.
Proceed only on `verdict=pass` / exit 0. `none` (no CI) and `unknown` (query
failure) block publication just like pending/failing evidence; a gh error is
not a failed check. Open the PR or dispatch CI when no run exists.

Wait through queued/in-progress states. Every required check must reach a
terminal successful state according to branch policy. If any required
check fails, inspect its job/log, fix the root cause, commit and push a NEW SHA,
and restart this section from that new SHA. Never tag, build a release, or end
the release task while the chosen SHA is pending or red.

Then query open Dependabot, code-scanning, and secret-scanning alerts on that
same repository. Use `uabs alerts`, or `gh api` on those
open-alert endpoints. Required checks do not include
those alerts, and they can open after the workflow is green. `flags=open` or
`flags=unknown` blocks the tag the same way a red check does (one recorded
exception, a Dependabot alert without a fixed version:
`references/ci-convergence/references/github-alerts.md`). Fix the cause,
push a new SHA, wait for that SHA's checks, and query again. Do not dismiss an
alert. A failed query is not zero alerts. Do not print a secret. A 403 or 404
on code quality is unavailable on that repository; leave it off.

## 6. Tag and build artifacts from the GREEN commit

When the repository publishes automatically after green CI (this bundle does),
wait for that workflow's exact-SHA result and verify its tag/assets in step 7.
Do not also tag, build or publish manually. Use the commands below only for
repositories without automatic publication or a diagnosed manual recovery.

    git tag -a vX.Y.Z -m '<summary>'
    git push origin vX.Y.Z
    powershell -NoProfile -ExecutionPolicy Bypass -File TOOLS/Build-Release.ps1

Build zips AFTER the fix. Artifacts built from a red commit stay broken even
if the tag is later moved. Run `git archive` with `TZ=UTC` so a local rebuild
matches the CI asset byte for byte.

## 7. Publish, then verify what actually shipped

Invoke `gh release create` below only for the manual path; automatic releases
already publish here. Both paths must complete the same verification.

    gh release create vX.Y.Z --title '...' --notes '...' <zip>... 
    gh release view vX.Y.Z --json tagName,targetCommitish,assets

Confirm the tag resolves to the exact green SHA from step 5 (`gh api repos/OWNER/REPO/commits/vX.Y.Z --jq .sha`; `targetCommitish` is only what the release was created from, not proof) and EVERY asset name is present. Re-check the required checks for that SHA. A release is not done until the shipped assets and exact commit are both proven.

Download every published asset into a fresh temporary directory. Require it to exist and be nonempty, then compare its size and SHA-256 with the verified local build and checksum record. Two missing or empty values must never count as a match. A source-code ZIP generated by GitHub is not a substitute for a promised usable installer or binary.

## 8. Mod and app sites (Nexus, LoversLab, itch, Steam Workshop)

After the GitHub release is proven, hand the user what they paste and upload:

- **Changelog:** plain text, short `- ` lines, from the version users have
  installed to the new one (several versions combined if the site skipped
  some), one block per project. No markdown headers or tables; mod-site editors
  mangle them.
- **Upload archive:** runtime product files, required licences, and the mod's
  `Data` layout/FOMOD where applicable. Keep changelogs and development/publication
  paperwork outside the archive. Toolkits retain actual installers, help, skills
  and templates. No build scripts, tests, root README or unrelated PowerShell
  files inside a mod archive. A full new version unless the
  user asked for a patch.
- **Source:** push the matching source to GitHub with the release; published
  binaries without published source invite tampering accusations.
- Version numbers, dates and counts go in the site's version field and the
  changelog, never in platform-locked page copy (`references/public-copy-durability.md`).

## 9. If a release already shipped red (recovery)

1. Fix the cause, push, get CI green.
2. Prefer a new patch version that preserves the old release and shared tag.
3. Build and publish the new version when authorized; verify as in step 7.
4. Deleting a published release or rewriting its tag requires explicit authorization; ordinary maintenance does not authorize either.

## Why these exist (evidence)

History; the steps above are the current rules.

- v7.7.13/7.7.14 CI failed: the version bump missed the CHANGELOG.md section that
  `check_versions.py` requires. Local pack gate passed; CI did not.
- The release zips were built from the red commit and had to be deleted and
  rebuilt after the tag was force-moved to green.
- SkyrimForge v5.1.7: manifest hashed CRLF working-tree bytes while CI
  verifies LF — same class of failure (CI-only trap), same fix discipline.

## Learned

- CI, tag-order, archive-content and agent-host traps from the 2026-12-15 fleet
  pass (matrix renames a required check, QUALITY commit before the tag, packaged
  host AppData redirect, ...): `references/release-and-host-facts.md`.
- The installer defers live Hermes plugin/profile wiring while the Hermes
  gateway runs. A skills-only pass then leaves the active profile's skill copy
  stale; rerun with Hermes closed or sync that profile explicitly, and say which
  happened. (Lesson L003.)
