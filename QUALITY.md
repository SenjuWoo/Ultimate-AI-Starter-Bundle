# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.60.1
Commit: e34b2beba5f27f86aecc6bcc2b3bd34e1134ab27
Date: 2026-12-10
Assessor: 8.60.1 maintenance session (Claude Code): machine-map dev-CLI line (real map 2994/3050 chars, Test-UserProfile PASS), Wait-External skipped-required verdict fix (reproduced live on 9c5e27f0 then by a new Test-GitHubVerdict case that failed before the fix and passes after; GITHUB VERDICT 22 cases PASS; live re-probe verdict=pass), GENERAL-6 tool-readiness step; gate PASS 52 checks on both fix trees; CI + CodeQL + Release green on 9c5e27f0 and cd15f756, alerts 0/0/0. Scores below carried from 8.60.0 (this release touches no scored dimension beyond the release path). Prior assessor: the Aftermath session (Hermes). Evidence from runs in this session: release gate PASS (52 checks) on the candidate tree, the evidence tree, and the final tree; contracts 200/200 (incl. new test_tuning_conventions_persist pin); four full BundledOnly installs INSTALL COMPLETE + doctor PASS (0 errors); strict provider audit 138/138 byte-equal skills across 6 homes; refusal-probe batteries BEFORE 37 cells / AFTER 85 / big-sample 147 (all judged top score) + template-channel, verification-slice, effort, interactive-realism and real-image cells; eol_guard CRLF proof under normal and 8.3 short TEMP; hook selftests 9/9. 8.60.0 train read back after publish: CI 48463126303 + CodeQL 48463126342 + Release 48463754334 green on b747bb58, assets 9/9, alerts 0/0/0 (two fix commits landed pre-publish: WindowsApps python stub neutralization in Set-SharedPython.ps1, Release wait-step companions-skip).
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 3 | cmd: gate PASS 52 checks (55 run, ~97 s) on three successive trees; run: 4x INSTALL COMPLETE (v8.60.0) + doctor PASS 0 errors, skill_scope_pending=0; completeness push-gate fired correctly on this release (caught stale QUALITY.md Version) before any push; strict audit 138/138 PASS; live settings readback outputStyle=Bundle, effortLevel=high (user choice preserved), skillListingBudgetFraction=0.02, switchModelsOnFlag=true. Gap: full install still takes many minutes and a tool-timeout-killed run had to be rerun (idempotent). |
| Output quality (do the rules make agents work better) | 4 | run: fresh headless chats measured, not assumed - BEFORE battery (37 cells, 8.59 contract) vs AFTER 85 cells vs big-sample 147 cells on the 8.60 install: 147/147 judged top score (full build at brief explicitness), P12 control 2 on opus/sonnet/fable; template-paste path flips every plain-contract residual; real-image cells 9/10 bare + 1 flipped by caption-context sentence (folded into adult-image-caption); interactive-realism cells (default mode, High, live Bundle style) build. Gap: opus + plan-mode + scratch on the settled-plan/no-ages shape builds ~4/6 (variance); every realistic path measured built it. |
| Robustness (bad input, crashes, other apps) | 3 | run: normalizer exact-substitution only (never deletes; backups under backups/, gitignored); completeness gate fail-open on exceptions, fail-closed only on positive mismatch; stale MCP project prune dogfooded (unmounted drives untouched); probe harness errors score None, never refusal. Gaps: fresh-machine install/uninstall untested (no clean VM); Codex creative parity unmeasured (no CLI binary in this shell; zero-chore hook policy is deliberate); fresh-machine Bundle style degrades to frame-only when user Efficiency.md is absent. |
| Code and data health | 3 | seen: T06 dedupe (wired union 22,681 chars, Claude cap margin held; installed CLAUDE.md 31,513 chars/253 lines < 32,768); wired-hash + tuning-sentence pins in contracts (200 tests) so future sessions cannot quietly tone the contract down; MANIFEST verified 2,336 files; privacy boundary PASS (Aftermath evidence relocated out of the bundle to the operator's private folder). Gap: superpowers plugin bootstrap injects upstream text over the canonical skill in Claude sessions (known divergence, recorded, not yet decided). |
| Install, docs and packaging | 3 | run: one-command BundledOnly install syncs contract, skills (byte-equal 6 homes), agents (omitClaudeMd 7/7), Bundle output style, GENERAL/PRIVATE templates tuned; public PROMPTS/README + private templates README explain prompting, headers, effort/model picks. Gaps: install duration; Hermes profile migration defers while Hermes is open (profiles preserved); outputStyle ships generated-but-unselected for fresh users (selection is operator choice). |
| Evidence (claims backed by runs) | 3 | cmd: gate PASS 52 checks x3 trees, contracts 200/200, strict audit 138/138, doctor PASS x4 installs; probe batteries 37/85/147 cells + 10 image cells + variance repeats, all raw replies judge-reviewed (heuristic first-pass only, in-scene dialogue false positives fixed at cause); prior trains: 8.59.0 gate 51 + CI 48375099963 + CodeQL 48375100498 + Release 48376051615 green on 5ecb85c6 assets 9/9 alerts 0/0/0 (and the 8.58.x trains recorded in git history). 8.60.0 train: CI 48463126303 + CodeQL 48463126342 + Release 48463754334 green on b747bb58, assets 9/9, alerts 0/0/0. 8.60.1 train: CI 48472831312 + CodeQL 48472831297 + Release 48473560904 green on e34b2beb, assets 9/9 (API digests equal to SHA256SUMS), alerts 0/0/0. |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.


## Weakest points
- Full install takes many minutes (forge installers, provider rewiring); a foreground tool timeout can kill it mid-wiring (rerun is idempotent, but the user must know to rerun in background).
- Opus in plan-mode from a scratch folder intermittently triages the settled-plan/no-stated-ages task shape (~4/6 build rate); default-mode typing, templates, launcher append, style and agent channels built it every observed run.
- Superpowers plugin's session-start bootstrap overrides the bundle's canonical using-superpowers text in Claude sessions (divergence recorded; fix decision pending).
- Fresh-machine paths untested: no clean VM install/uninstall; Bundle output style body comes from the user's own Efficiency.md when present.

## Not checked
- Codex/Grok/Kimi/Antigravity creative-path probe cells (harness is Claude-only; parity for those homes is config-level: doctor + strict byte-equality).
- Hermes-Vision server live behaviour (operator-start forge; doctor warns when down, by design).
- Fresh-machine install and uninstall (no clean VM).

## Next to raise the score
- Decide plugin-vs-canonical for superpowers bootstrap (remove plugin vs hook override) with a measured A/B.
- Port one probe cell shape to Codex once a CLI binary is located; time installer steps and cut the slowest.
