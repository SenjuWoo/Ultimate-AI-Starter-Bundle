# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.56.13
Commit: c6b1cf02885b
Date: 2026-12-05
Assessor: the session that built 8.56.13, from runs measured in that session (baseline release gate PASS on the pre-fix tree, targeted lesson/machine-lock/gate-parity tests, catalog audit --verify handshakes for the two adopted pins, release gate, CI on the exact SHA, installed-state doctor), not from memory of writing it
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 4 | cmd: release gate PASS (51 checks, 198 contracts); run: 8.56.1 install wired all six apps and the installed-state doctor passed; run: after a packaged Codex update the doctor failed on dead MCP paths, the repaired repair tool repointed 4 commands plus their module directory to the live folder and the doctor error cleared; cmd: pre-tool dispatch tests pass with Hermes-shape denies translated and honoured |
| Output quality (do the rules make agents work better) | 3 | user: the owner hit stalled chats, a builder failing six times and an idle 25-minute cook in this session; the fixes ship now but their effect in fresh chats is not measured |
| Robustness (bad input, crashes, other apps) | 4 | cmd: all six Claude hooks exit 0 on empty, malformed and wrong-typed input in 65-280 ms; run: 570 Stop fires in 50 sessions, 11 blocks, never more than two in a row |
| Code and data health | 3 | seen: 485 test fixtures had piled up in Temp, the CI waiter answered "no CI" right after a push, a machine-map test failed on a host with many tool roots, and a packaged-app update left Codex MCP configs pointing at a deleted folder the repair tool could not resolve; each fixed only when found |
| Install, docs and packaging | 3 | run: install takes about 23 minutes (6 min final check, 5 min silent after the app check); cmd: docs gate and release metadata PASS |
| Evidence (claims backed by runs) | 4 | cmd: CI 12/12 on the release SHA, release assets match SHA256SUMS.txt, alerts 0/0/0 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing and agent rules are text; whether models follow the new two-strike, wait and quality rules is unmeasured.
- Install time: about 23 minutes on a fast PC, much of it silent.
- Defects keep surfacing only when the owner reports them; no routine session-log audit runs on its own.

## Not checked
- A fresh chat following the two-strike, background-wait and quality-record rules.
- Fresh-machine install and uninstall (no clean VM).
- Antigravity reading its second rules file in a live session.
- Hermes native-plugin refresh and profile migration while Hermes is running (deferred by design; existing plugins, skills and hooks keep working, and a later install with Hermes closed applies it).

## Next to raise the score
- Measure the new routing rules in real sessions (spawn audit and transcript scan), then cut the silent install minutes.
