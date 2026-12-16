# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 9.0.0
Commit: 0a7db7ac0715811c047b60ecb20d64ed4dde6e5a
Date: 2026-12-15
Assessor: Local Windows release verification (Fable orchestrating, Opus builders, Sonnet verifier pass, 2026-12-15): installer fast path, uninstaller, ledger-owned instruction files, generated INSTRUCTION-FILES, git-owned line endings, built-in engineering references, Codex defaults.
Verdict: usable-with-gaps
Bar: Measure the install before and after on the same machine, prove idempotence by file hashes, prove every new mechanism in an isolated home and on the real homes, and name what only a clean machine or a live session can show.

| Dimension | Score | Evidence |
|---|---|---|
| Install speed | 4 | compare: no-op reinstall 511.5 s (8.74.0 log) -> 134 s on the same machine with an app gateway live; 196.7 s on an earlier run with a game running. Converged-step memo, probe and fast-path gates PASS. |
| Install idempotence | 4 | run: two back-to-back real installs left all 16 instruction files and the ledger byte-identical with zero new backups; config hash snapshots (81 files) unchanged except one file the running host app rewrites itself. |
| Instruction files | 4 | seen: 14 installed files with zero marker lines and exactly one copy of the contract; `Test-InstructionLedger.ps1` 29 checks (anchor recovery, legacy migration, missing ledger, uninstall); installed Codex file ends with the exact `INSTRUCTION-FILES/Codex-AGENTS.md` bytes (independent verifier). |
| Uninstall | 3 | run: `Test-Uninstall.ps1` 49 assertions in an isolated home; dry run on the real homes lists remove-blocks for all 14 files and changes nothing. Not run: `-Apply` on a real machine; the clean-runner CI job is new and unproven until its first run. |
| Line endings | 4 | run: renormalized tree, `git ls-files --eol` with no `i/crlf`/`i/mixed`; a foreign CRLF rewrite of a `.py` and a `.md` produced an empty `git diff`; normalized content hash identical for every file across the change. |
| Skills and routing | 3 | run: 67 skills, `audit_skills` PASS (1 warning, pre-existing), context budget PASS, 42 route and 17 hook tests, six demo prompts route to the new owners. Not measured: whether the new references improve generated work. Mermaid examples were not rendered. |
| Codex defaults | 4 | run: 19 tool tests including a live-binary acceptance probe; wiring gate PASS; first real install applied "repair 0, fill 2", later runs no-op. |
| Delivery | 4 | run: release gate on the final tree, 62 checks started, 61 pass; 210 release contracts PASS; manifest verified (2429 files). The one failing check compares an operator-private folder that the repository does not ship and CI does not have. |
| Live deployment | 4 | seen: final-tree install exit 0, INSTALL COMPLETE (v9.0.0), Installed-state doctor PASS; old line-ending hook unhooked; installed files carry the released contract wording. |

## Weakest points

- The uninstaller has only been applied in isolated homes; a real `-Apply` and the hosted clean-runner job are the missing proof.
- Install time depends on what is running: a live app gateway alone costs about 16 s in status calls, and deferred profile changes rerun until it stops.
- The local gate depends on an optional private folder beside the checkout; when that folder is edited by hand the `prompt mirrors` check fails locally while CI stays green.
- Routing tests check decisions, not the quality or token cost of the work that follows.

## Not checked

- Fresh-machine install and uninstall (first hosted run of the new CI job), a fresh host session's behaviour with the marker-free files, paid model probes, rendering of the diagram skill's Mermaid and SVG examples.
- An app that was not included in an install keeps its old markers until the next install that includes it.

## Next to raise the score

- Read the first clean-runner CI run and fix what it shows; then a real `UNINSTALL.bat -Apply` followed by a reinstall.
- Replay fixed tasks across the selected models to measure the new routes (docs/TASK-ROUTING.md).

## Post-release checks

- 9.0.0: product commit `a7dc5246` CI `49679103817`, CodeQL `49679103978`, Release `49680146297` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v9.0.0` is Latest. The first push (`3ecd0f6b`) failed the pack gate on a contract that required the Forge's native helper to report the release's own version; the Forge's 6.19.1 helper reports 6.18.0, the contract now checks a floor-to-release range, and the Forge has a defect lesson. The clean-runner install/uninstall job passed on both pushes.
- 8.74.0: product commit `29b720c2` CI `49467070356`, CodeQL `49467069469`, Release `49468382767` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.74.0` is Latest; issue #31 closed with the pin-audit summary.
- 8.73.0: product commit `0b84da39` CI `49463142820`, CodeQL `49463142988`, Release `49464437297` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.73.0` is Latest. Open issue #31 (weekly catalog pin audit) queued for the next release.
- 8.72.0: release commit `6e284276` CI `49453175774`, CodeQL `49453175584`, Release `49454253380` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.72.0` is Latest. First CI run on `5fb31e86` failed only the Python 3.15 asset-hub leg (`PurePath.is_reserved` removed in 3.15), fixed in `6e284276`.
- 8.71.2: release commit `1025df65` CI `49357631754`, CodeQL `49357631620`, Release `49359639904` green first attempt; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.71.2` is Latest.
- 8.67.0: release commit `63f29573` CI `49026000212`, CodeQL `49026000335`, Release `49026592321` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`).
- 8.66.4: owner full-run audit (install log, doctor report, PATH and plugin state) recorded in the 8.66.4 addendum above; wave-2 checks run on the evidence commit.
