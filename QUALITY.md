# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.71.1
Commit: 8f54099996fc91f5851b6de326ecb8c02810528f
Date: 2026-12-14
Assessor: Local Windows release verification; routing addendum (Hermes, 2026-12-14): the pinned routing (1214 quality core, free utility) was applied to all 10 live profiles and re-read through `hermes config get` (mains, delegation routes, aux pins all as designed), then converged again by the installer step inside a full install.
Verdict: usable-with-gaps
Bar: Reproduce failures on the previous revision, exercise the affected paths in the packaged product and identify any remaining live integration gaps.

| Dimension | Score | Evidence |
|---|---|---|
| Cache correctness | 4 | compare: v8.71.0 reused a pass after an equal-length rewrite with restored mtime. The new check returned exit 1 from the actual command. All 18 cache cases passed. |
| Handoff | 4 | run: 54 task-state cases cover invalid task references, wrapped goals, full SHA abbreviations, dependent work and the JSON size bound. |
| Routing | 3 | run: 39 routing and 17 hook tests. Both extracted packages classified a quoted story PDF as a document without debugging. Natural-language matching can still miss unfamiliar wording. |
| Browser cleanup | 4 | run: 10 successful self-tests on the changed helper, including concurrent runs. The final product commit passed 14 checks covering two real browser sessions and a forced child exit. |
| Delivery | 4 | run: 57-check release gate PASS on the final tree (one transient WinError 5 temp-lock flake in test_workspace_tools, green on rerun), contracts incl. the new routing fingerprint test, MANIFEST verified 2376/2376 pre- and post-gate. CI 49338756755, CodeQL 49338756859 and Release 49340112575 all success first attempt; v8.71.1 assets 9/9 sha256-verified against the downloaded SHA256SUMS, alerts 0/0/0. |
| Live deployment | 4 | seen: install-20261214-122819.log records INSTALL COMPLETE (v8.71.1) and doctor PASS; the installer routing step converged all 10 Hermes profiles (main/advisor/vision/approval/mcp on deepseek-v4.1-flash-1214, execute/fallback/compression/hubs/curator on the free model), independently re-read via `hermes config get`. |

## Weakest points

- Content hashing scales with total file size. Two local snapshots took 0.51 and 0.42 seconds on this checkout during development. Prefer direct execution for cheaper commands.
- The routing tests check decisions, tool visibility and output checks. They do not measure gains in generated work or token costs across models.
- The earlier browser-close failure occurred in hosted CI. Local stress testing covers the shutdown path on this machine.

## Not checked

- Deployment to live provider homes and hosted CI for v8.71.1.
- Fresh-machine installation and removal, fresh host session behavior and paid model probes. These remain tracked in PLAN.md.

## Next to raise the score

- Replay fixed tasks across the selected models with full and compact handoffs. Score correctness before latency or token use. See docs/TASK-ROUTING.md for the protocol.
- Keep the full prior assessment and historical evidence available through the v8.71.0 tag.

## Post-release checks

- 8.67.0: release commit `63f29573` CI `49026000212`, CodeQL `49026000335`, Release `49026592321` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`).
- 8.66.4: owner full-run audit (install log, doctor report, PATH and plugin state) recorded in the 8.66.4 addendum above; wave-2 checks run on the evidence commit.
