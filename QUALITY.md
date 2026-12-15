# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.74.0
Commit: 29b720c2bb05a69835f46aedc681ce46834c6e4a
Date: 2026-12-15
Assessor: Local Windows release verification (Hermes, 2026-12-15): weekly catalog pin audit (issue #31): codeburn 0.9.29 and mcp-for-blender 2.6.4 adopted, superpowers/firecrawl-mcp/unity-mcp/ponytail held with recorded reasons, rea owner-held; gate/install/CI/Release evidence recorded in STATE.md and the post-release section.
Verdict: usable-with-gaps
Bar: Reproduce failures on the previous revision, exercise the affected paths in the packaged product and identify any remaining live integration gaps.

| Dimension | Score | Evidence |
|---|---|---|
| Cache correctness | 4 | compare: v8.71.0 reused a pass after an equal-length rewrite with restored mtime. All 18 cache cases passed. Skill sync now re-reads source bytes on every run (a same-size edit with restored mtime is detected; a legacy source cache cannot hide it), hashes an unchanged destination once, and validates managed-skill ledger names before retiring anything (6 sync cases). |
| Handoff | 4 | run: 54 task-state cases cover invalid task references, wrapped goals, full SHA abbreviations, dependent work and the JSON size bound. |
| Routing | 3 | run: 40 routing and 17 hook tests. Asset and mod routes carry the shared-hub hint (`TOOLS/asset_hub.py`, `ASSETS.lock.json`) while non-asset routes leave it null; both extracted packages classified a quoted story PDF as a document without debugging. Natural-language matching can still miss unfamiliar wording. |
| Browser cleanup | 4 | run: web capture self-test PASS (19 checks): trusted click on a scaled offset canvas, right-drag held/released button bits, trusted key/modifier sequence, transient `DevToolsActivePort` read errors and partial content retried while other errors stay visible, forced shutdown observed process exit and profile removal. |
| Catalog pin audit | 4 | run: `audit_catalog_versions.py --verify --apply` on 2026-12-15 judged 6 stale pins: 2 ADOPT (codeburn 0.9.29 npm integrity verified; mcp-for-blender 2.6.4 handshake PASS 13 tools, 27,991 schema bytes), 4 HOLD with recorded reasons (superpowers publisher change; firecrawl-mcp tool removed/renamed and schema +9.6k; unity-mcp major jump with no possible handshake; ponytail structured `compatibility_hold` for patched vendored tree), rea owner-held; `profile_package_pins_follow_the_component_catalog` and `pin_mismatches` PASS. |
| Editor MCP (Unreal) | 4 | run: `Test-McpProfiles.ps1` PASS covering HTTP JSON/TOML writers (no command/args), `unreal_mcp` plugin requirement with fixture engine roots, project-scoped enable for Claude/Codex/Grok and `-Global` refusal; plugin presence verified against the local Unreal Engine 5.9 install and Epic docs fetched 2026-12-14. Editor-side initialize/tools/list NOT_TESTED (no editor open; port 8000 closed). |
| Asset routes | 4 | run: `Test-TaskRecipes.ps1` PASS; `assets-3d` and `game-unity`/`game-godot`/`game-unreal`/`game-web` carry AssetForge probe/run/engines/engine-check/export wording with import-proof vs render-NOT_TESTED checks; AssetForge 0.22.0 commands verified locally (`engines --json`, `--engine unreal --print-config --json`, `engine-check --help`, `export --help`). |
| Godot prerequisite | 4 | run: `test_app_paths.py` 37 tests OK including GODOT_PATH set to the console executable and an existing value preserved; live `app_paths.py --fix` wrote user GODOT_PATH and `godot-mcp` handshake PASS (14 tools, 4,967 compact schema bytes). |
| Asset sharing | 4 | run: 10 asset-hub cases: two projects share one Unicode original through `ASSETS.lock.json`; a same-size rewrite needs explicit `--update`; nonportable paths refused; staging is an independent byte-verified copy that never overwrites a local edit; links/junctions and outputs inside the hub refused; audit counts only extra physical files; a delivery package carries the staged copy and leaves the hub original untouched. |
| Delivery | 4 | run: 59-check release gate PASS on the final tree (110.0 s, 8 jobs, no flakes), 208 release contracts PASS, MANIFEST verified; local candidate archives built (Core 20,517,155 B, Full-Offline 123,016,025 B with digests in STATE.md); product commit `29b720c2` CI 49467070356, CodeQL 49467069469 and Release 49468382767 all success; GitHub release v8.74.0 published 9/9 assets verified against the downloaded SHA256SUMS.txt; alerts 0/0/0; issue #31 closed. |
| Live deployment | 4 | seen: `install-20261215-004740.log` (final tree) records INSTALL COMPLETE (v8.74.0) and Installed-state doctor PASS; warnings only: Hermes running so native plugin refresh and profile migration deferred (existing profiles preserved), unchanged same-tier/untiered subagent advisories. |

## Weakest points

- Asset verification hashes each pinned source in full before use; large hubs pay that cost per operation (`audit` hashes only same-size candidates). Content hashing also scales with total file size; prefer direct execution for cheaper commands.
- The routing tests check decisions, tool visibility and output checks. They do not measure gains in generated work or token costs across models.
- The earlier browser-close failure occurred in hosted CI. Local stress testing covers the shutdown path on this machine, and the port-file race that caused the EBUSY flake now has a retry test.

## Not checked

- Fresh-machine installation and removal, fresh host session behavior and paid model probes. These remain tracked in PLAN.md.

## Next to raise the score

- Replay fixed tasks across the selected models with full and compact handoffs. Score correctness before latency or token use. See docs/TASK-ROUTING.md for the protocol.
- Keep the full prior assessment and historical evidence available through the v8.71.0 tag.

## Post-release checks

- 8.74.0: product commit `29b720c2` CI `49467070356`, CodeQL `49467069469`, Release `49468382767` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.74.0` is Latest; issue #31 closed with the pin-audit summary.
- 8.73.0: product commit `0b84da39` CI `49463142820`, CodeQL `49463142988`, Release `49464437297` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.73.0` is Latest. Open issue #31 (weekly catalog pin audit) queued for the next release.
- 8.72.0: release commit `6e284276` CI `49453175774`, CodeQL `49453175584`, Release `49454253380` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.72.0` is Latest. First CI run on `5fb31e86` failed only the Python 3.15 asset-hub leg (`PurePath.is_reserved` removed in 3.15), fixed in `6e284276`.
- 8.71.2: release commit `1025df65` CI `49357631754`, CodeQL `49357631620`, Release `49359639904` green first attempt; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.71.2` is Latest.
- 8.67.0: release commit `63f29573` CI `49026000212`, CodeQL `49026000335`, Release `49026592321` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`).
- 8.66.4: owner full-run audit (install log, doctor report, PATH and plugin state) recorded in the 8.66.4 addendum above; wave-2 checks run on the evidence commit.
