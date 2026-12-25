# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here. Rows for earlier
releases are in this file at their Git tag (up to 9.6.0: `git show v9.6.0:QUALITY.md`).

Version: 9.9.3
Commit: 55887190f40a
Date: 2026-12-24
Assessor: Local Windows verification and independent reviews of the installer, hook, skill and document changes; the faults they found were fixed and re-tested. Rows this version did not touch keep their earlier evidence and say so.
Verdict: usable-with-gaps
Bar: Every change that touches what a model reads or waits for is justified by current vendor guidance or a measurement on this machine; every external tool is measured against the shipped one on the same task before a verdict; the install is run from the tree and its wiring read back.

| Dimension | Score | Evidence |
|---|---|---|
| Release gate | 3 | cmd: full CI on the released commit, four Python versions (run ids under post-release checks). The one-piece local gate was not run: the PC was in use by other projects. |
| 3D check (`eyeproof model`, 9.9.0) | 4 | cmd: `python TESTS/test_eyeproof_model.py` 16 OK, each fault built next to a sound control; run: nine generated test models, all seven faulty ones named, both sound ones quiet. Limits: it names suspects and saves the views, a person or model still looks; added glow or rim-light shells read as open edges, so leave them out of the export. Not checked: a large set of real game assets. |
| GPT-6.3 rules and model table (9.9.0) | 3 | cmd: `python TESTS/test_codex_models.py` 11 OK with made-up, missing and cut-off model lists; run: the live table keeps every helper on Astra, the only 6.3 model listed today. The Astra rules answer documented complaints with sources in `docs/TOOL-EVALUATIONS.md`. Not measured: the same tasks with and without the rules. |
| Switched-off servers, config writer (9.9.2) | 4 | compare: `TESTS/Test-McpUserState.ps1` holds every app's writer and the Hermes profile migration to "off stays off, the version still moves"; `TESTS/Test-InstallerSteps.ps1` runs the installer's own Claude, Kimi and core-server steps with things switched off, and fails on the version before. Several reviews were needed; they found writers that switched things on again, an install that failed on a switched-off server, a plugin that came back after a failed update, and a config writer that lost comments, variables and limits. That writer now also runs on random config files (load, values, other servers, comments, second run changes nothing): 2,400 files with 0 faults, where 9.9.0 fails 26 of 100 for Codex and 62 of 100 for Grok. 9.9.2 adds texts over several lines, limits and approvals in every spelling and tables that stand apart: 310 random files with 0 faults on the final code, where 9.9.1 fails 47 of 60; the check also expects every setting and variable the user added to stay, and an entry that is right to stay byte for byte. Eight reviews found faults in earlier versions of this change (one dropped a user's table on a refresh with nothing to change, one forgot that a plugin was the user's own); all are test cases now. Not checked: Codex or Grok started with those files, and a full install on a PC with something switched off. |
| Installer upkeep (9.9.0) | 4 | cmd: `Test-InstallerSteps`, `Test-InstallLeftovers`, `Test-InstructionLedger` and `Test-HermesProfiles` PASS on throw-away folders. |
| Post-install script (9.8.1) | 4 | cmd: the contract test runs the installer's own block in Windows PowerShell 5.1 for a full, a skills-only, a tools-only and a failing run; it fails on 9.8.0 (skills-only skipped) and passes now, and a failing script still cannot fail the install. |
| `uabs recent` (9.8.0) | 3 | run: the installed command answered a real topic with exit 0 and 29 items from YouTube, GitHub, Hacker News and dev.to, plus a coverage list; cmd: `python TESTS/test_recent_signal.py` 8 OK (six planted variables do not reach the engine, a topic cannot become an option, all six named sources are requested, a failed run keeps an earlier report, exit codes). An independent review found 8 defects in the first version; all were fixed and re-tested, and the review was not repeated. Limits: Reddit refused every keyless route on that network, and word-match ranking lets off-topic items through. Not checked: Polymarket hits, `--pass` with a real key, another PC. |
| Tool updates (9.7.2) | 4 | cmd (9.7.2; the 2026-12-23 check finds 0 stale pins): `python TOOLS/audit_catalog_versions.py --verify` 4 PASS, 1 HOLD with old and new servers started and their tool lists compared; Context7 4.9.19 answered a live call without a key; comfy-cli 1.32.0 and 1.33.0 help compared. Not checked: calls that need a key. |
| Starter path guard (9.7.2) | 4 | cmd: pack gate section 9 PASS with four drive-path cases refused and web addresses accepted; compare: the review found the first version let dot folders and drive roots through, now cases of their own. |
| Hermes profile migration (9.7.2) | 4 | compare: `TESTS/Test-HermesProfiles.ps1` fails on the old script and passes on the new one (50 cases); seen: the live migration applied, all expected servers verified, a second run plans no change. Not checked: a chat opened in the `code` profile. |
| Measured vision (`eyeproof`) | 4 | cmd: `python TESTS/test_eyeproof.py` 36 OK (9.9.0) on generated pictures and clips with known answers; compare: twelve real gameplay excerpts with planted defects, 12/12 bad frames, 10/12 flickers, 9/12 repeated frames, one flicker claim in the untouched ones. Limits: strong camera shake still gives single-frame candidates; not checked: an agent choosing the tool unprompted. The excerpt comparison is from 9.7.0. 9.8.0 changes one thing: a clip stayed locked after an early stop when FFmpeg came through a Chocolatey or Scoop launcher; the new case fails on the old code and passes on the new. |
| `uabs` command | 4 | cmd: `python TESTS/test_uabs.py` 9 OK; seen: `uabs` and `eyeproof` run after an install from cmd, PowerShell 5.1, PowerShell 7 and Git Bash, with `ssim>=0.98` passed whole. Evidence from 9.7.0; 9.9.0 adds `codex-models` to the table, 9 OK again. |
| Skill text | 3 | compare: 421 audited edits in 160 files, `_CANONICAL-SKILLS` 10,254,120 -> 9,407,213 bytes; contract word diff against 9.6.0 shows only command names and the new vision rule. Not measured: a replayed task set before and after, so "better answers" is a judgement. Evidence from 9.7.0; 9.9.0 edits 47 more files (the all-sides rules, command names, one merged guide), and a review compared every removed rule with the old text. |
| Plugin serves bundle text | 4 | cmd: `python TOOLS/sync_plugin_skills.py --check` 15 skills match; compare: after an install the skill files read by Claude, Codex, Grok, Kimi, Hermes and Antigravity equal the bundle, the Claude, Grok and Kimi plugins included. Not checked: Codex with `-WithCodexNativePlugins`. The check passes on 9.9.0; the comparison of installed files is from 9.7.0. |
| Hooks | 4 | cmd: `test_pre_tool_dispatch.py`, `test_ai_attribution.py` and the hook self-tests PASS; the Grok, Antigravity and folder cases fail on the 9.8.1 hooks; compare (9.9.1): the folder reader against real Bash and PowerShell with a stand-in git, the 400 rows of `TESTS/test_shell_walk.py` those shells can answer with 0 wrong folders, 4,000 random PowerShell commands with 0 and 2,400 random Bash ones with 1; a separate review with 160 everyday commands of its own: 0 wrong, 44 without an answer, 9.9.0 had 64 wrong; cmd's `if` (9.9.2): 36 lines against the real cmd, no wrong folder for a push that runs, 9.9.1 had 7; cmd without `/d`, `call` and batch files are cases in the test. `TESTS/compare_shells.py` runs random commands in the real cmd, PowerShell and Bash with a stand-in git: 2,000 cmd, PowerShell and Bash commands on the 9.9.3 code with 0 wrong folders, and 182 everyday ones without an answer that 9.9.2 had and it lacks; of 920 that 9.9.1 was given too, it had 40 wrong. About half of these deliberately awkward commands get no answer, as in 9.9.1. Limits: a command that does not show its folder gets no check; a push inside a script file is not seen; a variable from the environment that a sourced file changes keeps its old value. Not checked: a live Grok or Antigravity chat hitting a block; a real Python 3.9. |
| Tests | 4 | compare: contract suite 8,154 -> about 6,100 lines, 145 passed; each removal reviewed as pinning wording rather than behaviour. Not checked yet: mutation of the code the removed tests touched. Evidence from 9.7.0; 9.9.0 adds cases for the faults its reviews found, run against the code before the fix. |
| Live deployment | 3 | seen (9.9.1): installed from the released commit on one PC in 10.9 minutes, installed-state doctor PASS, `sync_proof.py` PASS (29 hook and tool files byte-equal), always-on tools answer in all six apps, 9/9 release files with matching digests and contents equal to the tag. Hermes was running, so its plugin refresh and profile migration waited. 9.8.0: installed from the tree on one PC, installed-state doctor PASS, `sync_proof.py` PASS (26 hook and tool files byte-equal), 9/9 release files with matching digests. 9.8.1: a skills-only install from the tree ended with the local script, doctor and `sync_proof.py` PASS, 9/9 release files with matching digests. |

## Weakest points

- `uabs recent` depends on public services that throttle keyless clients: its coverage changes from hour to hour, and Reddit is the least reliable source.
- No replayed task set compares answers before and after a contract or skill change; quality claims rest on vendor guidance and measurements of size, time and correctness.
- The always-loaded contract is about 21 KB on 62 long lines. It is inside Claude Code's published limits (under 200 lines, warning at 40,000 characters), but every session pays for it.
- The shadow check covers the Windows PATH and Git for Windows' bash; WSL, standalone MSYS2 and Cygwin shells are not searched.
- Unattended detection covers `-Unattended`, `UABS_UNATTENDED` and Claude Code child processes; other agent hosts must pass `-Unattended`.

## Not checked

- A live Unity Editor handshake for `unity-mcp`; paid model probes.
- Whether the Claude desktop app honours `claudeMdExcludes` for a folder added to a chat: needs a new chat after the install.

## Next to raise the score

- Replay fixed tasks before and after a contract change that alters a rule.

## Post-release checks

- 9.9.1: CI `51535368288`, CodeQL `51535368296`, Release `51536474998` green first attempt; tag on `d9ceb423`, 9/9 release assets with matching digests, Latest. Known fault: a Grok tool table that ends in a multi-line string whose closing line starts with `#` is written wrongly (`W1` in `PLAN.md`).
- 9.9.0: CI `51494333586`, CodeQL `51494333498`, Release `51495411099` green first attempt; tag on `643b3a3d`, 9/9 release assets with matching digests. It went out before its last review was finished and was not installed from the tree first; 9.9.1 replaces it.
- 9.8.1: CI `51444650805`, CodeQL `51444651004`, Release `51446238106` green first attempt; tag on `bf1fea1e`, 9/9 release assets, Latest.
- 9.8.0: CI `51396414939`, CodeQL `51396414882`, Release `51397692798` green; the CI run before it (`51393717671`) failed on a locked video file, fixed in `d6b985b0`; tag on `c59a1d36`, 9/9 release assets, Latest.
- 9.7.2: CI `51229562808`, CodeQL `51229588954`, Release `51231138025` green first attempt; tag on `b60b90c2`, 9/9 release assets, Latest.
- 9.7.0: CI `51170705579`, CodeQL `51170705535`, Release `51172388197` green first attempt; 9/9 release assets, Latest.
- 9.6.0: product commit `f8139f2c` CI `50945467280`, CodeQL `50945467283`, Release `50946873829` green first attempt; tag `v9.6.0` on `f8139f2c`, 9/9 release assets, Latest; GitHub security alerts 0/0/0 (`flags=clean`).
- 9.5.0: product commit `2a761db0` CI `50918666852`, CodeQL `50918666805`, Release `50920467283` green first attempt; tag `v9.5.0` on `2a761db0`, 9/9 release assets, Latest; GitHub security alerts 0/0/0 (`flags=clean`).
- 9.4.0: product commit `0d511125` CI `50823810090`, CodeQL `50823810426`, Release `50825371811` green first attempt; 9/9 release assets (`v9.4.0` is Latest); GitHub security alerts 0/0/0 (`flags=clean`).
- Older releases: this section at tag `v9.6.0`.
