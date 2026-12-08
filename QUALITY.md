# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.57.0
Commit: 620dcb9e73f9
Date: 2026-12-08
Assessor: the audit session that built 8.57.0 plus the merge session that took it over, from runs measured in those sessions: baseline gate (FAIL on a stray untracked file, then PASS 51 checks in 165 s), candidate gate on an isolated worktree, merged-tree gate PASS 51 checks (54 run) after the spelling/MEMORY-index rerun, full local install (INSTALL COMPLETE v8.57.0, doctor PASS pre-strip, blocker strip, post-strip doctor exactly the expected 21 strip lines), exact-SHA CI/CodeQL/Release/alerts read-backs on release SHA 620dcb9e and on the evidence commit; fresh-chat behavior NOT RUN
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 3 | cmd: candidate release gate PASS 51 checks (54 run, 98 s) on an isolated worktree holding only this release's changes, contracts 192/192 with 7 Forge-archive checks covered; run: full local install INSTALL COMPLETE v8.57.0 + installer doctor PASS pre-strip (-NoToolUpdates; forge shared-Python patch update deferred), blocker strip (95 files), post-strip doctor exactly the expected 21 strip lines with forge lines OK; exact-SHA CI 48131041656, CodeQL 48131039412 and Release 48131795660 green on release SHA 620dcb9e, assets 9/9, alerts 0/0/0 |
| Output quality (do the rules make agents work better) | 3 | compare: prompt order and intent rule sourced (Anthropic Fable 5.2 ownership measurement, Ambig-SWE arXiv 2502.13069, arXiv 2602.11988 context files); fresh-chat behaviour still unmeasured |
| Robustness (bad input, crashes, other apps) | 3 | run: Ponytail auto stays off in a new folder and an empty repository, turns on only with a commit or STATE.md, explicit requests still work (unit run); docs gate fails a planted wrong skill count; install ran in two attempts (first aborted at the forge shared-Python patch update, files in use by open Hermes; rerun with -NoToolUpdates clean to INSTALL COMPLETE + doctor PASS) |
| Code and data health | 3 | seen: dead registry-merge script removed, 11 unused imports removed (ruff F401), template shrank from 13 files to 6 with every function kept in STATE/PLAN sections; the always-loaded contract grew by three sentences, then the merged context-hygiene/spelling pass updated 14 instruction files (wired-prefix hash and MEMORY index regenerated) |
| Install, docs and packaging | 3 | cmd: docs gate PASS with the new skill-count check, manifest regenerated on the candidate tree and again on the merged tree (2325 files); GUIDE counts and codebase-memory text corrected; run: full install from the merged tree INSTALL COMPLETE v8.57.0 (log install-20261208-141747) + installer doctor PASS pre-strip |
| Evidence (claims backed by runs) | 3 | cmd: gate baseline PASS in 165 s -> candidate PASS in 98 s after rebalancing pack shards on measured section times (slowest shard 163 s -> 93 s); run: merged-tree gate PASS 51 checks (54 run, failures none) incl. contracts with the task-tag/veto/forge needles, full install + strip (95 files, new sentences survive) + post-strip doctor exactly 21 strip lines; CI run 48131041656 green on release SHA 620dcb9e, Release run 48131795660 success, assets published 9/9 (workflow-verified), alerts 0/0/0; NOT RUN: fresh-chat measurement of the new text |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing, intent and agent rules are text; whether models follow them in fresh chats is unmeasured.
- The forge shared-Python patch update (3.14.10 -> 3.14.11) was deferred by the -NoToolUpdates install because open Hermes python processes held the files; it applies on the next closed-Hermes install run.
- Installed instruction files stay large (CLAUDE.md about 42 KB measured 2026-12-08 against the Claude Code docs' under-200-lines target); the content-policy paragraphs were left untouched by this audit.

## Not checked
- Full local install, installed-state doctor, exact-SHA CI, Release workflow and alerts for 8.57.0.
- A fresh chat following the new prompt order and intent rule.
- Fresh-machine install and uninstall (no clean VM); Antigravity's second rules file in a live session.

## Next to raise the score
- Run the release path on the owner's go and record the numbers here.
- Measure routing behaviour in real sessions (spawn audit, transcript scan), then cut install minutes.
