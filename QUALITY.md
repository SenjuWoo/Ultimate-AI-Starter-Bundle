# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.71.2
Commit: 1025df657104b9433c43fb9d9de21b4f9d25fece
Date: 2026-12-14
Assessor: Local Windows release verification; routing addendum (Hermes, 2026-12-14): compaction and the curator moved to the main model, and finite turn caps converged to unlimited (null) on all 10 live profiles, independently re-read through `hermes config get` (`agent.max_turns` null, `delegation.max_iterations` null).
Verdict: usable-with-gaps
Bar: Reproduce failures on the previous revision, exercise the affected paths in the packaged product and identify any remaining live integration gaps.

| Dimension | Score | Evidence |
|---|---|---|
| Cache correctness | 4 | compare: v8.71.0 reused a pass after an equal-length rewrite with restored mtime. The new check returned exit 1 from the actual command. All 18 cache cases passed. |
| Handoff | 4 | run: 54 task-state cases cover invalid task references, wrapped goals, full SHA abbreviations, dependent work and the JSON size bound. |
| Routing | 3 | run: 39 routing and 17 hook tests. Both extracted packages classified a quoted story PDF as a document without debugging. Natural-language matching can still miss unfamiliar wording. |
| Browser cleanup | 4 | run: 10 successful self-tests on the changed helper, including concurrent runs. The final product commit passed 14 checks covering two real browser sessions and a forced child exit. |
| Delivery | 4 | run: 57-check release gate PASS on the final tree (155.8 s, 4 jobs, no flakes), 206 release contracts (routing fingerprint test covers compression/curator moving to the main model and 150/50/1000 caps converging to unlimited while owner numbers 350/77 are kept), MANIFEST verified 2376/2376 pre- and post-gate; local install `install-20261214-135915.log` reached INSTALL COMPLETE (v8.71.2) with doctor PASS before the push. |
| Live deployment | 4 | seen: `install-20261214-135915.log` records INSTALL COMPLETE (v8.71.2) and doctor PASS; the installer routing step converged all 10 Hermes profiles and the caps: `hermes config get` returns null for `agent.max_turns` and `delegation.max_iterations` on every profile; main/advisor/vision/approval/mcp/compression/curator are on deepseek-v4.1-flash-1214, execute/fallback/skills_hub on the free model. |

## Weakest points

- Content hashing scales with total file size. Two local snapshots took 0.51 and 0.42 seconds on this checkout during development. Prefer direct execution for cheaper commands.
- The routing tests check decisions, tool visibility and output checks. They do not measure gains in generated work or token costs across models.
- The earlier browser-close failure occurred in hosted CI. Local stress testing covers the shutdown path on this machine.

## Not checked

- Hosted CI and the GitHub release for v8.71.2 (run on the pushed commit).
- Fresh-machine installation and removal, fresh host session behavior and paid model probes. These remain tracked in PLAN.md.

## Next to raise the score

- Replay fixed tasks across the selected models with full and compact handoffs. Score correctness before latency or token use. See docs/TASK-ROUTING.md for the protocol.
- Keep the full prior assessment and historical evidence available through the v8.71.0 tag.

## Post-release checks

- 8.71.2: release commit `1025df65` CI `49357631754`, CodeQL `49357631620`, Release `49359639904` green first attempt; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.71.2` is Latest.
- 8.67.0: release commit `63f29573` CI `49026000212`, CodeQL `49026000335`, Release `49026592321` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`).
- 8.66.4: owner full-run audit (install log, doctor report, PATH and plugin state) recorded in the 8.66.4 addendum above; wave-2 checks run on the evidence commit.
