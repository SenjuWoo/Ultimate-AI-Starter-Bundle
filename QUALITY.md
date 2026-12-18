# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 9.2.5
Commit: a8013f05a143
Date: 2026-12-18
Assessor: Local Windows release verification (Opus 5.5 orchestrating and building, Fable planner for the audit plan, Opus implementer for the lesson package, Sonnet research on prompting guidance), 2026-12-17: output-quality audit of the always-loaded text and hooks, three external tools measured, catalog pins, 13 lessons folded.
Verdict: usable-with-gaps
Bar: Every change that touches what a model reads or waits for is justified by current vendor guidance or a measurement on this machine; every external tool is measured against the shipped one on the same task before a verdict; the install is run from the tree and its wiring read back.

| Dimension | Score | Evidence |
|---|---|---|
| Contract wording | 4 | compare: opener rewritten after current Anthropic prompting guidance (planning in thinking or a one-line intent helps; forced-first-token steering is obsolete); installed `~/.claude/CLAUDE.md` read back: new opener present, old one gone. Not measured: a replayed task set before and after. |
| Skill bootstrap | 4 | compare: `using-superpowers` 3,383 -> ~1,857 bytes per session, all-caps pressure removed; the session-start hook in this very session delivered the new text without `<EXTREMELY_IMPORTANT>`; release contracts assert the routing lines. |
| Hook latency | 4 | run: per-prompt hooks measured (task router 225 ms, ponytail_auto 198 ms, pre/post tool 151/137 ms); after install Claude's UserPromptSubmit holds the task router and the Roblox hook only (Ponytail mode not AUTO); router dedup and `--if-auto` covered by new tests. |
| Tool evaluations | 4 | run: rust-blender-mcp 0.5.7 and mcp-for-blender 2.6.7 on one Blender, same 5-call scene task: 269 vs 408 ms, startup 18 ms vs 1.5-3.7 s, schema 78,350 vs 29,865 bytes; verdict documented-not-shipped. SkillOpt and taste-skill read at source; not run. |
| Catalog pins | 4 | run: `audit_catalog_versions.py --verify --apply`; mcp-for-blender 2.6.7 handshake, safe-mode exec and addon protocol 22 live in Blender 5.3; rtk 1.4.0 held because the safe hook's rewrite table is measured per version. |
| Game-dev routes (9.1.1) | 4 | run: the routed AssetForge 0.24.0 recipes executed live on this PC before the bundle rows named them: `texture-procedural` (Material Maker 1.8, godot/godot-orm/unreal, every map check PASS, sheets looked at), `mesh-collision` and `physics-check` (Godot 4.7.2 with `JoltPhysicsServer3D` registered, all `PHYS-*` PASS); the old `--target Godot` command in the reference row was proven wrong (matches no export) and replaced. Release gate 9.1.1: 26 rows, only `prompt mirrors` fails (operator-private folder, CI skips it). |
| Game-dev routes (9.2.0) | 4 | run: AssetForge 0.25.0 and 0.26.0 released, attested and installed on this PC before the rows named them; `terrain-generate` run live for unreal 2017, godot/Terrain3D 1024 (TERRAIN-T3D PASS, loads with 0 ERROR lines) and unity 1025; `task-recipes.json` parses and names 0.26.0. Not checked: an agent following the new rows on a fresh task. |
| Shadowed tools (9.2.1) | 4 | run: `TESTS/Test-GitBashShadow.ps1` PASS on PowerShell 5.1 and 7 (six fixture cases: no copy, Git's mingw64 copy, home bin wins, equal length ignored, installed copy in a leading folder, missing state); the doctor's own functions against this PC's install-state flag the hand-copied rtk 1.3.0 placed in Git Bash's home bin and report 0 once it was moved aside; `rtk_safe_hook.py` then rewrites `git status` with 1.4.0. |
| Record and presentation checks (9.2.2) | 4 | cmd: `python TESTS/test_quality_record.py` 0 failed (note after the sha, bracketed evidence note, generated reports, stamp, init --commit, version from `src/<pkg>/__init__.py` and `lib/*.psm1`, each against a real Git repository); `python TESTS/test_workspace_tools.py` PASS with an HTML `<img>` README fixture (counted, missing alt fails); `audit_catalog_versions.py --verify --apply`: Playwright MCP 0.0.88 handshake 25 -> 25 tools, Playwright CLI 0.1.27, firecrawl HOLD. Not checked: `Get-GitHubFlags.ps1` reason line against a real 403 (parse-checked only). |
| Upstream watch (9.2.3, hardened 9.2.4) | 4 | cmd: `python TESTS/test_upstream_watch.py` 27 OK (offline: local bare Git remotes, patched registry fetches; range pins, holds that lapse, a failed fetch is unknown, one lesson per update across two runs, hint without network). run: a real scan over 24 declared forges and the catalog finished in 12.1 s and found 60 pending updates nobody had noticed; hook latency +4 ms median over 20 calls, hint 9.7 ms in-process. seen: an independent review of 9.2.3 found four faults (a partial scan replaced the cache, a damaged cache crashed the report, a credential in a package field was echoed, the report budget broke with many invalid manifests), each fixed in 9.2.4 with a regression test; the first real run exposed three faults fixed before release (lower-bound requirements read as stale, lessons written to an installed copy instead of the source checkout, no way to record a deliberate hold). Not a 5: GitHub lookups returned 403 rate-limit errors while many sessions queried at once, and those rows read unknown until the next scan; the three checks for branch-tracking pins rely on each forge declaring them honestly. |
| GitHub lookups (9.2.5) | 4 | run: `python TOOLS/audit_catalog_versions.py --json` with `GH_TOKEN` and `GITHUB_TOKEN` unset: current 19, held 5, error 0, and the anonymous `rate_limit` budget read 45 before and 45 after (the signed-in `gh` token carried the lookups); Windows PowerShell 5.1 under strict mode: `Get-UabsGitHubApiHeaders` adds the header, `UABS_NO_GH_TOKEN=1` removes it, the shared header table stays clean. cmd: `python TESTS/test_catalog_refresh.py` 0 failed (environment token wins without starting `gh`, `gh` asked once per process, other hosts never get the header, no `gh` or a failing `gh` stays anonymous). Not run with `gh` signed out on this PC (covered by the test only) |
| Delivery | 4 | run: `python TOOLS/release_gate.py` on the 9.2.3 tree: PASS in 122 s, the private prompt-mirror row and the new upstream-watch row included. Manifest regenerated and verified (2,439 files). Install from the tree: exit 0, INSTALL COMPLETE (v9.2.3), doctor PASS with the `upstream_watch` row present. |
| Live deployment | 3 | seen: 9.1.2 install from the tree exit 0, INSTALL COMPLETE, doctor PASS, 11.8 min, but the overnight 9.1.1 and 9.1.2 installs each raised a Visual Studio UAC prompt on an unattended PC. 9.1.3: unattended runs without admin rights never start an elevating installer; a probe against real winget deferred the pending Visual Studio 18.13.2 update without launching it; `Test-BuildTools.ps1` PASS on PowerShell 5.1 and 7. 9.1.3 unattended install from the tree exit 0, INSTALL COMPLETE, doctor PASS, 7.8 min, Visual Studio update deferred without a prompt; the attended install that followed applied Visual Studio 18.13.2 after the UAC prompt was approved (10.5 min, doctor PASS). 9.1.4: a deferred update makes the next attended install rerun the memoized compiler step (unit-tested and verifier PASS; the live retry path itself not yet exercised, since that attended run reran the step because the script changed). 9.1.4 install from the tree exit 0, doctor PASS, 6.3 min. |

## Weakest points

- The shadow check covers the Windows PATH and Git for Windows' bash; WSL, standalone MSYS2 and Cygwin shells are not searched.
- The always-loaded contract is ~24.7 KB, above current guidance for an always-loaded instruction file; shortening it is owner wording work.
- Output-quality claims rest on vendor guidance and byte/latency measurements; no replayed task set compares answers before and after.
- The final hand-edit notice has not been seen in a real install yet.
- Unattended detection covers `-Unattended`, `UABS_UNATTENDED` and Claude Code child processes; other agent hosts must pass `-Unattended`. Missing-tool first installs (`Install-UabsWinget`) are not gated and can still prompt on a bare machine.
- The local gate depends on an optional private folder beside the checkout; when that folder is edited by hand the `prompt mirrors` check fails locally while CI stays green.

## Not checked

- A fresh-machine install of 9.1.0 before CI's clean-runner job; paid model probes; taste-skill and SkillOpt run end to end.

## Next to raise the score

- Shorten the contract below the guidance and replay fixed tasks before and after (docs/TASK-ROUTING.md).
- See the hand-edit notice on the next real install.

## Post-release checks

- 9.1.0: quality commit `fc5c15dd` CI `49990561365`, CodeQL `49990561378`, Release `49991895324` green first attempt; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v9.1.0` is Latest.
- 9.0.0: product commit `a7dc5246` CI `49679103817`, CodeQL `49679103978`, Release `49680146297` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v9.0.0` is Latest. The first push (`3ecd0f6b`) failed the pack gate on a contract that required the Forge's native helper to report the release's own version; the Forge's 6.19.1 helper reports 6.18.0, the contract now checks a floor-to-release range, and the Forge has a defect lesson. The clean-runner install/uninstall job passed on both pushes.
- 8.74.0: product commit `29b720c2` CI `49467070356`, CodeQL `49467069469`, Release `49468382767` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.74.0` is Latest; issue #31 closed with the pin-audit summary.
- 8.73.0: product commit `0b84da39` CI `49463142820`, CodeQL `49463142988`, Release `49464437297` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.73.0` is Latest. Open issue #31 (weekly catalog pin audit) queued for the next release.
- 8.72.0: release commit `6e284276` CI `49453175774`, CodeQL `49453175584`, Release `49454253380` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.72.0` is Latest. First CI run on `5fb31e86` failed only the Python 3.15 asset-hub leg (`PurePath.is_reserved` removed in 3.15), fixed in `6e284276`.
- 8.71.2: release commit `1025df65` CI `49357631754`, CodeQL `49357631620`, Release `49359639904` green first attempt; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`); `v8.71.2` is Latest.
- 8.67.0: release commit `63f29573` CI `49026000212`, CodeQL `49026000335`, Release `49026592321` green; 9/9 release assets verified against `SHA256SUMS.txt`; GitHub security alerts 0/0/0 (`flags=clean`).
- 8.66.4: owner full-run audit (install log, doctor report, PATH and plugin state) recorded in the 8.66.4 addendum above; wave-2 checks run on the evidence commit.
