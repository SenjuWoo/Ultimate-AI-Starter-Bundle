# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.56.23
Commit: e284634ca88f
Date: 2026-12-07
Assessor: the session that built 8.56.23, from runs measured in that session (full prompt-set hash comparison across bundle/private/mob/attachment copies with word-diff of every intended delta, release contracts 198/198 on the edited tree, full release gate, full local install + installed-state doctor), not from memory of writing it
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 4 | cmd: release gate PASS (51 checks, 54 run, failures none) and contracts 198/198 on the final 8.56.23 tree; cmd: audit_catalog_versions --verify --apply PASS x2 (context7 4.9.5, shadcn-mcp 4.24.1 adopted on measured tools/list diffs); run: MCP profile, doctor-scope and task-recipe suites PASS in gate shards |
| Output quality (do the rules make agents work better) | 3 | compare: primary-source evidence sweep in docs/TOOL-EVALUATIONS.md (codebase-memory -9 points QA graph-only, context-file/persona/multi-agent studies, JetBrains RTK paired benchmark); run: paired local test (graph 2/4 clean vs grep 4/4) drove the codebase-memory opt-in demotion; effect in fresh chats still unmeasured |
| Robustness (bad input, crashes, other apps) | 4 | cmd: gate PASS including hook and doctor suites; run: silent-stale/dynamic-wiring failure class reproduced locally (confident-zero graph trace) and removed from the default path by the opt-in demotion |
| Code and data health | 3 | seen: prompt-set sync proven by SHA-256 hash comparison (bundle PROMPTS vs private originals vs mob set vs attachment snapshot, 25/25 pairs identical) plus word-diffs of every GENERAL/PRIVATE/MOB delta (intended deltas only); the release-contract STATE-row test failed on a stale local tag set again (workflow-created v8.56.22 tag not yet fetched locally); fixed by `git fetch --tags`, no tree change |
| Install, docs and packaging | 3 | run: install about 23 minutes on this PC; 8.56.23 INSTALL COMPLETE + doctor PASS (a first attempt cut by a 600 s tool timeout before the final doctor was rerun uncapped to completion); cmd: docs gate and release metadata PASS inside the release gate |
| Evidence (claims backed by runs) | 4 | cmd: prompt-set hash matrix (25 pairs byte-identical) + delta word-diffs, release contract 198/198, release gate PASS 51 checks (54 run, failures none) on this tree, manifest verified, full local install INSTALL COMPLETE v8.56.23 + installed-state doctor PASS (Hermes-open deferrals recorded, not claimed applied), personal blocker strip applied after install (95 files); CI run 47769014356 green on release SHA e284634c (conclusion read back), Release run 47769617145 success, assets digest-verified against SHA256SUMS (8/8), alerts 0/0/0 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing and agent rules are text; whether models follow them in fresh chats is unmeasured (T131 NOT RUN in the 8.56.20 train: no fresh host session was available to the builder).
- Install time: about 23 minutes on a fast PC, much of it silent (8.56.20 install completed faster; not retuned — speed is the owner's last priority).
- Installed instruction files are large by design (CLAUDE.md measured 40,346 bytes at the 8.56.23 install, after the personal strip; each instruction once after the assembly dedupe).

## Not checked
- 8.56.23 CI/release/alerts evidence landed in this evidence commit (run IDs in the Evidence row above).
- A fresh chat following the two-strike, background-wait and quality-record rules: NOT RUN in this train (no fresh host session available).
- Fresh-machine install and uninstall (no clean VM).
- Antigravity reading its second rules file in a live session.
- Hermes native-plugin refresh and profile migration while Hermes is running (deferred by design in the 8.56.23 install; existing plugins, skills and hooks keep working, and an install run with Hermes closed applies it — default-profile parking warnings for gimp-mcp/craft-anything/github clear on that same closed run).

## Next to raise the score
- Measure the routing rules in real sessions (spawn audit and transcript scan), then cut the silent install minutes.
- Revisit the preamble duplicates with the operator once fresh-chat sessions are measured.
