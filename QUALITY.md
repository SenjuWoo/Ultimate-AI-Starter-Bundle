# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here. Rows for earlier
releases are in this file at their Git tag (up to 9.6.0: `git show v9.6.0:QUALITY.md`).

Version: 9.7.1
Commit: 131cc2fd9fee
Date: 2026-12-22
Assessor: Local Windows release verification after three independent reviews, the release and an install.
Verdict: usable-with-gaps
Bar: Every change that touches what a model reads or waits for is justified by current vendor guidance or a measurement on this machine; every external tool is measured against the shipped one on the same task before a verdict; the install is run from the tree and its wiring read back.

| Dimension | Score | Evidence |
|---|---|---|
| Release gate | 4 | cmd: `python TOOLS/release_gate.py --jobs 3` PASS, 70 run, 0 skipped. CI and CodeQL green. |
| Measured vision (`eyeproof`) | 4 | cmd: `TESTS/test_eyeproof.py` 35 OK on generated pictures and clips with known answers; compare: twelve real gameplay excerpts with planted defects, 12/12 bad frames, 10/12 flickers, 9/12 repeated frames, one flicker claim in the untouched ones. Limits: strong camera shake still gives single-frame candidates; not checked: an agent choosing the tool unprompted. |
| `uabs` command | 4 | cmd: `python TESTS/test_uabs.py` 9 OK; seen: `uabs` and `eyeproof` run after an install from cmd, PowerShell 5.1, PowerShell 7 and Git Bash, with `ssim>=0.98` passed whole. |
| Skill text | 3 | compare: 421 audited edits in 160 files, `_CANONICAL-SKILLS` 10,254,120 -> 9,407,213 bytes; contract word diff against 9.6.0 shows only command names and the new vision rule. Not measured: a replayed task set before and after, so "better answers" is a judgement. |
| Plugin serves bundle text | 4 | cmd: `python TOOLS/sync_plugin_skills.py --check` 15 skills match; compare: after an install the skill files read by Claude, Codex, Grok, Kimi, Hermes and Antigravity equal the bundle, the Claude, Grok and Kimi plugins included. Not checked: Codex with `-WithCodexNativePlugins`. |
| Hooks | 4 | cmd: hook self-tests PASS; `test_ai_attribution.py` PASS, its wrapped-push, folder-change and 50 KB timing cases fail on the older hooks. Limit: a push inside a script reached through an unusual wrapper is not seen. |
| Tests | 4 | compare: contract suite 8,154 -> about 6,100 lines, 145 passed; each removal reviewed as pinning wording rather than behaviour. Not checked yet: mutation of the code the removed tests touched. |
| Live deployment | 4 | seen: Release workflow published 9/9 files, downloaded zip hashes match; installed from the tree on one PC, installed-state doctor PASS with 0 errors. Not a 5: no install from the published zip on a second PC. |

## Weakest points

- No replayed task set compares answers before and after a contract or skill change; quality claims rest on vendor guidance and measurements of size, time and correctness.
- The always-loaded contract is about 24 KB, above current guidance for an always-loaded instruction file; shortening it is owner wording work.
- The shadow check covers the Windows PATH and Git for Windows' bash; WSL, standalone MSYS2 and Cygwin shells are not searched.
- Unattended detection covers `-Unattended`, `UABS_UNATTENDED` and Claude Code child processes; other agent hosts must pass `-Unattended`.

## Not checked

- A live Unity Editor handshake for `unity-mcp`; paid model probes.

## Next to raise the score

- Replay fixed tasks before and after a contract change (PLAN.md, C1).

## Post-release checks

- 9.7.0: CI `51170705579`, CodeQL `51170705535`, Release `51172388197` green first attempt; 9/9 release assets, Latest.
- 9.6.0: product commit `f8139f2c` CI `50945467280`, CodeQL `50945467283`, Release `50946873829` green first attempt; tag `v9.6.0` on `f8139f2c`, 9/9 release assets, Latest; GitHub security alerts 0/0/0 (`flags=clean`).
- 9.5.0: product commit `2a761db0` CI `50918666852`, CodeQL `50918666805`, Release `50920467283` green first attempt; tag `v9.5.0` on `2a761db0`, 9/9 release assets, Latest; GitHub security alerts 0/0/0 (`flags=clean`).
- 9.4.0: product commit `0d511125` CI `50823810090`, CodeQL `50823810426`, Release `50825371811` green first attempt; 9/9 release assets (`v9.4.0` is Latest); GitHub security alerts 0/0/0 (`flags=clean`).
- Older releases: this section at tag `v9.6.0`.
