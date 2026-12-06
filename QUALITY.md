# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.56.16
Commit: cb5c85e9b583
Date: 2026-12-06
Assessor: the session that built 8.56.16, from runs measured in that session (8.56.15 gate/CI/release/doctor evidence, closed-install failure log reproduced and fixed by Hermes pin convergence, local install from the source tree with doctor PASS before pushing), not from memory of writing it
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 4 | cmd: release gate PASS (51 checks, 198 contracts) on the final 8.56.15 tree; cmd: audit_catalog_versions --verify --apply PASS x2 (context7 4.9.5, shadcn-mcp 4.24.1 adopted on measured tools/list diffs); run: MCP profile, doctor-scope and task-recipe suites PASS in gate shards |
| Output quality (do the rules make agents work better) | 3 | compare: primary-source evidence sweep in docs/TOOL-EVALUATIONS.md (codebase-memory -9 points QA graph-only, context-file/persona/multi-agent studies, JetBrains RTK paired benchmark); run: paired local test (graph 2/4 clean vs grep 4/4) drove the codebase-memory opt-in demotion; effect in fresh chats still unmeasured |
| Robustness (bad input, crashes, other apps) | 4 | cmd: gate PASS including hook and doctor suites; run: silent-stale/dynamic-wiring failure class reproduced locally (confident-zero graph trace) and removed from the default path by the opt-in demotion |
| Code and data health | 3 | seen: the MCP-profile test fixture broke on the code-graph profile move and was rewritten to construct partial state directly; edited-JSON line-ending diff noise; each found by the gate and fixed same session |
| Install, docs and packaging | 3 | run: install about 23 minutes, measured on 8.56.14 and again on 8.56.15 (INSTALL-EXIT=0, doctor PASS); cmd: docs gate and release metadata PASS inside the release gate |
| Evidence (claims backed by runs) | 4 | cmd: CI 8/8 jobs on cb5c85e9, release v8.56.16 assets match SHA256SUMS.txt, alerts 0/0/0; run: pre-push local install from the source tree INSTALL COMPLETE + doctor PASS with the stale minecraft Hermes pin converged by the installer itself; gate PASS 51 checks, contracts 198/198 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing and agent rules are text; whether models follow them in fresh chats is unmeasured.
- Install time: about 23 minutes on a fast PC, much of it silent.
- The AIO preamble duplicates its SOUL paragraphs in installed provider files (measured 2x, about 10.7K tokens in one provider CLAUDE.md); dedupe is the evidence favourite but kept off by operator decision.

## Not checked
- Nothing carried over: 8.56.15 CI, release assets, install and doctor completed after the assessment (see the Evidence row).
- A fresh chat following the two-strike, background-wait and quality-record rules.
- Fresh-machine install and uninstall (no clean VM).
- Antigravity reading its second rules file in a live session.
- Hermes native-plugin refresh and profile migration while Hermes is running (deferred by design; existing plugins, skills and hooks keep working, and a later install with Hermes closed applies it).

## Next to raise the score
- Measure the routing rules in real sessions (spawn audit and transcript scan), then cut the silent install minutes.
- Revisit the preamble duplicates with the operator once fresh-chat sessions are measured.
