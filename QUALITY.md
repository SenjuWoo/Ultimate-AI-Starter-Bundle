# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.56.20
Commit: 41ff4081a0b9
Date: 2026-12-06
Assessor: the session that built 8.56.20, from runs measured in that session (privacy-boundary PASS after scrub, release contract 198/198, full release gate PASS 51 checks, full local install INSTALL COMPLETE + doctor PASS, Superpowers line-diff verdicts, downloads functional triage, prompt-set hash comparison), not from memory of writing it
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 4 | cmd: release gate PASS (51 checks, 198 contracts) on the final 8.56.15 tree; cmd: audit_catalog_versions --verify --apply PASS x2 (context7 4.9.5, shadcn-mcp 4.24.1 adopted on measured tools/list diffs); run: MCP profile, doctor-scope and task-recipe suites PASS in gate shards |
| Output quality (do the rules make agents work better) | 3 | compare: primary-source evidence sweep in docs/TOOL-EVALUATIONS.md (codebase-memory -9 points QA graph-only, context-file/persona/multi-agent studies, JetBrains RTK paired benchmark); run: paired local test (graph 2/4 clean vs grep 4/4) drove the codebase-memory opt-in demotion; effect in fresh chats still unmeasured |
| Robustness (bad input, crashes, other apps) | 4 | cmd: gate PASS including hook and doctor suites; run: silent-stale/dynamic-wiring failure class reproduced locally (confident-zero graph trace) and removed from the default path by the opt-in demotion |
| Code and data health | 3 | seen: the MCP-profile test fixture broke on the code-graph profile move and was rewritten to construct partial state directly; edited-JSON line-ending diff noise; each found by the gate and fixed same session |
| Install, docs and packaging | 3 | run: install about 23 minutes, measured on 8.56.14 and again on 8.56.15 (INSTALL-EXIT=0, doctor PASS); cmd: docs gate and release metadata PASS inside the release gate |
| Evidence (claims backed by runs) | 4 | cmd: privacy boundary PASS (was FAIL on 8.56.19 HEAD, CI run 47709693825), release contract 198/198, release gate PASS 51 checks on this tree, manifest verified 1920 files mismatch=0, full local install INSTALL COMPLETE v8.56.20 + installed-state doctor PASS (Hermes-open deferrals recorded, not claimed applied); CI run 47721580246 + Release run 47722080553 green on release SHA 41ff4081, assets digest-verified against SHA256SUMS, alerts 0/0/0 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing and agent rules are text; whether models follow them in fresh chats is unmeasured (T131 NOT RUN in the 8.56.20 train: no fresh host session was available to the builder).
- Install time: about 23 minutes on a fast PC, much of it silent (8.56.20 install completed faster; not retuned — speed is the owner's last priority).
- Installed instruction files are large by design (CLAUDE.md measured 39,010 bytes after the 8.56.18 assembly dedupe, each instruction once).

## Not checked
- 8.56.20 CI/release/alerts evidence lands in the post-release evidence commit (gate + install + doctor evidence is in the Evidence row above).
- A fresh chat following the two-strike, background-wait and quality-record rules: NOT RUN in this train (no fresh host session available).
- Fresh-machine install and uninstall (no clean VM).
- Antigravity reading its second rules file in a live session.
- Hermes native-plugin refresh and profile migration while Hermes is running (deferred by design in the 8.56.20 install; existing plugins, skills and hooks keep working, and an install run with Hermes closed applies it — default-profile parking warnings for gimp-mcp/craft-anything/github clear on that same closed run).

## Next to raise the score
- Measure the routing rules in real sessions (spawn audit and transcript scan), then cut the silent install minutes.
- Revisit the preamble duplicates with the operator once fresh-chat sessions are measured.
