# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.57.0
Commit: candidate (release/8.57.0 worktree, base d7077670)
Date: 2026-12-08
Assessor: the audit session that built 8.57.0, from runs measured in that session only: baseline gate (FAIL on a stray untracked file, then PASS 51 checks in 165 s), per-section pack-gate timings, candidate gate on an isolated worktree holding only this release's changes, targeted unit runs (ponytail auto 19/19, knowledge contract 7/7, docs gate with a planted wrong count). Earlier releases' install and CI evidence is not carried into any score below.
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 3 | cmd: candidate release gate PASS 51 checks (54 run, 98 s) on an isolated worktree holding only this release's changes, contracts 192/192 with 7 Forge-archive checks covered; NOT RUN this train: full local install and installed-state doctor, exact-SHA CI and Release (held at the owner's go because a second writer was editing the same working tree) |
| Output quality (do the rules make agents work better) | 3 | compare: prompt order and intent rule sourced (Anthropic Fable 5.2 ownership measurement, Ambig-SWE arXiv 2502.13069, arXiv 2602.11988 context files); fresh-chat behaviour still unmeasured |
| Robustness (bad input, crashes, other apps) | 3 | run: Ponytail auto stays off in a new folder and an empty repository, turns on only with a commit or STATE.md, explicit requests still work (unit run); docs gate fails a planted wrong skill count; install robustness not re-run this train |
| Code and data health | 3 | seen: dead registry-merge script removed, 11 unused imports removed (ruff F401), template shrank from 13 files to 6 with every function kept in STATE/PLAN sections; the always-loaded contract grew by three sentences |
| Install, docs and packaging | 3 | cmd: docs gate PASS with the new skill-count check, manifest regenerated on the candidate tree; GUIDE counts and codebase-memory text corrected; install time not re-measured |
| Evidence (claims backed by runs) | 3 | cmd: gate baseline PASS in 165 s -> candidate PASS in 98 s after rebalancing pack shards on measured section times (slowest shard 163 s -> 93 s); NOT RUN: install, CI, release, fresh-chat measurement |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing, intent and agent rules are text; whether models follow them in fresh chats is unmeasured.
- This train's install, doctor, CI and release were not run before the owner's go, so the works-as-asked score is held at 3.
- Installed instruction files stay large (CLAUDE.md about 42 KB measured 2026-12-08 against the Claude Code docs' under-200-lines target); the content-policy paragraphs were left untouched by this audit.

## Not checked
- Full local install, installed-state doctor, exact-SHA CI, Release workflow and alerts for 8.57.0.
- A fresh chat following the new prompt order and intent rule.
- Fresh-machine install and uninstall (no clean VM); Antigravity's second rules file in a live session.

## Next to raise the score
- Run the release path on the owner's go and record the numbers here.
- Measure routing behaviour in real sessions (spawn audit, transcript scan), then cut install minutes.
