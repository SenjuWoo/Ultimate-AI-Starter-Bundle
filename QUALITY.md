# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here. Rows for earlier
releases are in this file at their Git tag (up to 9.6.0: `git show v9.6.0:QUALITY.md`).

Version: 9.7.0
Commit: 6fbdd14c
Date: 2026-12-22
Assessor: Local Windows release verification before install and release; the independent review of this commit was still running when this was written.
Verdict: prototype
Bar: Every change that touches what a model reads or waits for is justified by current vendor guidance or a measurement on this machine; every external tool is measured against the shipped one on the same task before a verdict; the install is run from the tree and its wiring read back.

| Dimension | Score | Evidence |
|---|---|---|
| Release gate | 4 | cmd: `python TOOLS/release_gate.py --jobs 3` PASS, 70 run, 0 skipped, 279.4 s, `PRODUCT GATE: PASS version=9.7.0 files=2053`. Not a 5: CI has not run on this commit. |
| Measured vision (`eyeproof`) | 4 | cmd: `TESTS/test_eyeproof.py` in the gate, 37 s, generated pictures and clips with known answers. Not checked yet: awkward input (16-bit, rotated EXIF, variable frame rate, 8K) and an agent choosing the tool unprompted. |
| `uabs` command | 4 | cmd: `python TESTS/test_uabs.py` 8 OK, runs from outside the pack. Not checked yet: the installed launchers in cmd, PowerShell and Git Bash after a real install. |
| Skill text | 3 | compare: 421 audited edits in 160 files, `_CANONICAL-SKILLS` 10,254,120 -> 9,407,213 bytes; contract word diff against 9.6.0 shows only command names and the new vision rule. Not measured: a replayed task set before and after, so "better answers" is a judgement. |
| Plugin serves bundle text | 3 | cmd: `python TOOLS/sync_plugin_skills.py --check` 15 skills match (68 files differed before). Not checked yet: that an upgrade replaces the plugin text already installed in each app. |
| Hooks | 4 | cmd: hook self-tests PASS; `test_ai_attribution.py` PASS and its new case fails on the old hook; post-tool hook about 0.6 -> 0.06 s for a command with a redirect. |
| Tests | 4 | compare: contract suite 8,118 -> about 6,100 lines, 145 passed; each removal reviewed as pinning wording rather than behaviour. Not checked yet: mutation of the code the removed tests touched. |
| Live deployment | 2 | seen: 9.7.0 exists as a local commit only; not installed, pushed or released yet. The verdict stays `prototype` until it is. |

## Weakest points

- No replayed task set compares answers before and after a contract or skill change; quality claims rest on vendor guidance and measurements of size, time and correctness.
- The always-loaded contract is about 24 KB, above current guidance for an always-loaded instruction file; shortening it is owner wording work.
- The shadow check covers the Windows PATH and Git for Windows' bash; WSL, standalone MSYS2 and Cygwin shells are not searched.
- Unattended detection covers `-Unattended`, `UABS_UNATTENDED` and Claude Code child processes; other agent hosts must pass `-Unattended`.

## Not checked

- CI and the clean-runner install on this commit; a live Unity Editor handshake for `unity-mcp`; paid model probes.

## Next to raise the score

- Fold in the independent review, install from the tree, read the plugin text back from each app, release.
- Replay fixed tasks before and after a contract change (docs/TASK-ROUTING.md).

## Post-release checks

- 9.6.0: product commit `f8139f2c` CI `50945467280`, CodeQL `50945467283`, Release `50946873829` green first attempt; tag `v9.6.0` on `f8139f2c`, 9/9 release assets, Latest; GitHub security alerts 0/0/0 (`flags=clean`).
- 9.5.0: product commit `2a761db0` CI `50918666852`, CodeQL `50918666805`, Release `50920467283` green first attempt; tag `v9.5.0` on `2a761db0`, 9/9 release assets, Latest; GitHub security alerts 0/0/0 (`flags=clean`).
- 9.4.0: product commit `0d511125` CI `50823810090`, CodeQL `50823810426`, Release `50825371811` green first attempt; 9/9 release assets (`v9.4.0` is Latest); GitHub security alerts 0/0/0 (`flags=clean`).
- Older releases: this section at tag `v9.6.0`.
