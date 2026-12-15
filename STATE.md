# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | Owner decisions and follow-ups in `PLAN.md`; otherwise plain bundle maintenance |
| Released | v8.74.0 at `29b720c2` (CI 49467070356, CodeQL 49467069469, Release 49468382767, assets 9/9 verified against SHA256SUMS, alerts 0/0/0; gate PASS 59 checks, install and doctor PASS) |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools, instructions and project knowledge, with small default context, preserving the operator's creative scope, personal settings and model choices.
CURRENT TASK:
NEXT ACTION: v8.74.0 is released (tag 29b720c2, assets 9/9 sha256-verified, alerts 0/0/0) and installed locally with doctor PASS; issue #31 handled (adopted codeburn 0.9.29 and mcp-for-blender 2.6.4; holds recorded for superpowers, firecrawl-mcp, unity-mcp, ponytail; rea owner-held; audit report stale=0). Hermes ran during install so native plugin refresh and profile migration were deferred and existing profiles preserved. Open PLAN rows: F01, F04, F06.
SHA: 29b720c2
INBOX: No open issues, PRs or security alerts (flags clean). Issue #31 closed with the 2026-12-15 pin audit: adopted codeburn 0.9.29 and mcp-for-blender 2.6.4; held superpowers 7.1.0 (publisher change), firecrawl-mcp 3.43.1 (tool diff), unity-mcp 2.1.0 (major jump), ponytail 5.4.0 (structured compatibility_hold, patched vendored tree); rea owner-held; audit report stale=0, exit 0. v8.74.0: CI 49467070356, CodeQL 49467069469, Release 49468382767 green at 29b720c2.

## Local patch evidence

### v8.74.0 candidate

- Audit: `python TOOLS/audit_catalog_versions.py --verify --apply --json --timeout 90` rc 0; summary after edits `current=19, held=5, stale=0, declined=3, owner=1, error=0`; report run rc 0; CATALOG adopted codeburn 0.9.29 (integrity verified, patch) and mcp-for-blender 2.6.4 (13 tools, new render_cloud, 27,991 compact schema bytes); `engine-blender` profile pin and install-addon command moved to 2.6.4; structured `compatibility_hold` recorded for ponytail 5.3.3 (vendored tree carries UABS ReDoS/CSV-escaping patches over files 5.4.0 refactors and adds /ponytail-task-to-pr); declined/held evaluation lines for superpowers 7.1.0 (publisher changed obra->arittr), firecrawl-mcp 3.43.1 (removed/renamed firecrawl_find_tools, schema 96,708 -> 106,347), unity-mcp 2.1.0 (major jump, handshake needs Unity project); rea owner-held.
- Tests: `check_line_endings` PASS; MEMORY INDEX PASS; DOCS GATE PASS (0 errors); check_versions all agree; 208 release contracts PASS; gate PASS 59 checks on the product tree (110.0 s, 8 jobs, no flakes).
- Local archives: Core `d88cce8ecdd837640645364c006d01d9727477b63d58e77e444405d219e01cf7` (20,517,155 B), Full-Offline `42980ca4b50c8bc481a7443ff8be93d361a26ec511c26a8fd47d43a31bf80c9e` (123,016,025 B).
- Product commit `29b720c2`; CI 49467070356 success, CodeQL 49467069469 success, Release 49468382767 success; GitHub release v8.74.0 published 2026-12-15T05:08:51Z at target `29b720c2`, 9/9 assets verified against downloaded SHA256SUMS.txt; flags clean (0/0/0).
- Local install `install-20261215-004740.log`: INSTALL COMPLETE (v8.74.0), Installed-state doctor PASS; warnings: Hermes running so native plugin refresh and profile migration deferred (existing profiles preserved), same-tier/untiered subagent advisories unchanged.

### v8.73.0 candidate

- Unreal MCP facts verified 2026-12-14: Unreal Engine 5.9.0 recorded in Epic's LauncherInstalled.dat; Experimental plugins `ModelContextProtocol`, `Toolsets/AllToolsets` and `AIAssistant` present; loopback port 8000 closed (`curl` exit 7), so the editor-side handshake is NOT_TESTED until an editor is open. Epic documentation pages for Unreal MCP and the Unreal Assistant panel fetched and checked 2026-12-14.
- `cmd:powershell -File TESTS/Test-McpProfiles.ps1` PASS (HTTP JSON/TOML writers, unreal plugin requirement, project-only `-Global` refusal, existing profile cases).
- `cmd:powershell -File TESTS/Test-TaskRecipes.ps1` PASS (game-unreal -> engine-unreal + AssetForge route wording; assets-3d/game-* AssetForge checks).
- `cmd:python TESTS/test_app_paths.py` 37 tests OK (GODOT_PATH set to the console exe, existing value kept); live `app_paths.py --fix` set user GODOT_PATH; `godot-mcp` handshake PASS 14 tools, 4,967 compact schema bytes.
- `docs/TOOL-EVALUATIONS.md` 2026-12-14 row added; docs gate PASS; MEMORY index PASS.
- Gate PASS 59 checks on the product tree; local build Core `dc71bfba34df68e8f6a309c2db05134fb4c8b72f4835e2882b11cf32008ba314` (20,516,090 B) and Full-Offline `404840824d91cbb902ac77cc32c1b19601c98737a7aaf5574a7583d8d1db9e2a` (123,014,963 B).
- Product commit `0b84da39`; CI 49463142820 success, CodeQL 49463142988 success, Release 49464437297 success; GitHub release v8.73.0 published 2026-12-15T04:38:36Z at target `0b84da39`, 9/9 assets verified against downloaded SHA256SUMS.txt; flags clean (0/0/0).
- Local install `install-20261215-001521.log`: INSTALL COMPLETE (v8.73.0), Installed-state doctor PASS; warnings: Hermes running so native plugin refresh and profile migration deferred (existing profiles preserved).
- The release workflow owns the final tag. Local v8.72.0 archives were built from `6e284276`; the published release was built from the same commit.

- H1 complete. `cmd:python TESTS/test_asset_hub.py @ 63b2f042 exit=0` (10 cases).
- H2 complete. `cmd:python TESTS/test_sync_skills.py @ 63b2f042 exit=0` (6 cases).
- H3 complete. `cmd:node _CANONICAL-SKILLS/visual-verification/scripts/web_capture.mjs --selftest @ 63b2f042 exit=0` (19 checks). `cmd:python TOOLS/release_gate.py @ 6e284276 exit=0` (59 checks, four pack shards, 207 release contracts).
- H4 complete. `cmd:python TOOLS/build_release.py --outdir dist --require-companions @ 6e284276 exit=0`.
- Local candidate Core, 2,222 entries. SHA-256 `3cab31ae166012bac3dc416875e5957499ee8ebf8102acf0628bffa759767f7e`.
- Local candidate Full-Offline, 2,232 entries. SHA-256 `eeb868261f4297fbaca89f9884c5e491f81fe21de2e9e3c26e6197ad0f586d39`.
- Published release assets 9/9: SHA256SUMS.txt verified every listed file (Core `4fddf3b8...`, Full-Offline `77c55505...`); the release build fetched the latest companions, so its archive bytes differ from the local candidate.
- Local installs `install-20261214-222831.log` (candidate tree) and `install-20261214-232849.log` (final tree) reached INSTALL COMPLETE (v8.72.0) with Installed-state doctor PASS; Hermes was running so native plugin refresh and profile migration were deferred and existing profiles preserved. `python TOOLS/sync_proof.py --remote` PASS (source = installed = remote at 6e284276).

## Map

| What | Path | Note |
|---|---|---|
| Always-loaded contract | `2-PREAMBLES/SOUL.md` + `0-NATIVE-REASONING/AIO-INSTRUCTION.md` (Compact/Web variants beside it) | installer drops SOUL-duplicate AIO paragraphs at assembly; wired-prefix hash pinned in `TESTS/test_release_contract.py` |
| Installer | `INSTALL-AIO.ps1` (entry `START-HERE.bat`), shared functions `TOOLS/UABS-Common.ps1` | logs `%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\logs` |
| Installed-state doctor | `TOOLS/Test-Installed-State.ps1` | last installer step |
| Skills (source of truth) | `_CANONICAL-SKILLS/<name>/SKILL.md` | copied into every provider |
| Paste-ready prompts | `PROMPTS/GENERAL-*.txt` | Task + Must not change first; owner's private mirrors live beside the repo |
| Project template | `PROJECT-TEMPLATE/` (STATE with Map, PLAN, ownership, vision) | seeded by `TOOLS/Initialize-Workspace.ps1` |
| Catalog and pins | `BUNDLED-TOOLS/CATALOG.json`, `PROFILES.json`, `COMPANIONS.json`, `OFFLINE-MANIFEST.json` | audit: `TOOLS/audit_catalog_versions.py` |
| Hooks | `TOOLS/hooks/` (wiring `ultimate-bundle.json`); git hooks `.githooks/` | prompt router, pre-tool gates, completeness gate, PostToolUse guard (line endings + findings at cause); git: pre-commit checks, commit-msg and pre-push attribution guard |
| Gate and tests | `TOOLS/release_gate.py`; `TESTS/` (contracts `test_release_contract.py`, pack gate `Test-Pack.ps1` in 4 timed shards) | |
| Release | `TOOLS/build_release.py`, `.github/workflows/release.yml` | Release workflow tags after exact-SHA CI |
| Evidence base | `docs/TOOL-EVALUATIONS.md`, `docs/decisions/` | read before re-litigating a tool decision |

## Commands

- Gate: `python TOOLS/release_gate.py` (about 3 min locally; `--quick`, `--reuse`, `--json`)
- Build: `python TOOLS/build_release.py`
- Install from this tree: `powershell -NoProfile -ExecutionPolicy Bypass -File INSTALL-AIO.ps1` (log to a file; `cmd //c START-HERE.bat` from git-bash may never fire)
- Doctor: `powershell -NoProfile -ExecutionPolicy Bypass -File TOOLS/Test-Installed-State.ps1`
- Sync proof (source = installed = remote, one verdict): `python TOOLS/sync_proof.py --remote`
- CI and alerts: `TOOLS/Wait-External.ps1`, `TOOLS/Get-GitHubFlags.ps1`

## Release order

gate -> full local install from this tree -> read the log tail (INSTALL COMPLETE +
doctor PASS) -> commit -> push -> CI on the exact SHA -> Release workflow -> evidence
commit (STATE/QUALITY/PLAN/MANIFEST) -> push -> read back the evidence commit's CI and
alerts before reporting done (reported in-session, never committed). Never pre-push a
release tag.

## Known good

- Gate PASS 52 checks, 109 s wall on an idle machine and about 240 s with other heavy jobs running (2026-12-10, measured).
- Full install 18.8 min on an idle machine, 11.3 min with Hermes open (its plugin and profile steps deferred); per-step and per-command times are in the tool output log (2026-12-10, measured). v8.68.0 measured 8.3 min with Hermes open (provider skills 168.6 s), doctor PASS.
- Usage at list prices, 14 days: Opus main chats 46%, Fable main chats 23%, implementer 19%, advisor 6%; a Fable plan plus a fresh Opus build chat costs 6-10% more than Opus alone; figures and method in `docs/USAGE-ECONOMY.md` (`python TOOLS/claude_cost_model.py --days 14`).
- CI about 4.5 min per push; CodeQL about 1.5 min (run list read 2026-12-08).
- Tool decisions with evidence: `docs/TOOL-EVALUATIONS.md` (codebase-memory opt-in,
  Serena + grep/read default, Headroom kept, RTK scoped, Ponytail off by default).

## Dead ends

- Graph-only code navigation as the default: lower answer quality than grep/read
  (arXiv 2603.27277); kept opt-in (`-Components codebase-memory`).
- Release-age soak for catalog pins: removed in 8.56.15; adoption gates on integrity,
  licence, handshake and a better-or-equal diff.
- Hand-writing a version or count into STATE or docs: drifts; `VERSION.txt`, the git
  tag and the docs gate's skill-count check are the sources.

## Handoff

- Boundary lines: the personal delete-mode strip was tombstoned 2026-12-09
  (Aftermath T09); the installer now runs `TOOLS/normalize_boundary.py
  --installed` after copying, which substitutes variants with the canonical
  sentence and never deletes. Doctor skill-stale lines from stripping are no
  longer expected. Machine detail lives in the private profile HANDOFF only.
- Attribution: three layers - host setting off (`claude_settings_defaults.py`, tracked `.claude/settings.json`), PreToolUse deny (`completeness_gate.py`), git hooks (`attribution_guard.py`: commit-msg strips, pre-push refuses; `--install <repo>` for other repositories). Published history before 2026-10-29 still carries old trailers (not rewritten).
- Instruction-file limits (read from each tool 2026-12-10): Codex 32 KiB bytes, Hermes max(20,000, window x 0.24) chars, Claude warns past 40,000 chars, Grok none; details in `docs/TOOL-EVALUATIONS.md`.
- Line endings: `TOOLS/hooks/eol_guard.py` (PostToolUse) restores a file's committed ending after whole-file writes in Claude Code and Grok; opt out per repo with `git config uabs.eolguard false`. Claude's Edit tool keeps endings on its own (probed 2026-12-09); Write emits LF.
- Gotchas: PowerShell 5.1 - hoist `-replace` out of method-call arguments; parse-check
  .ps1 after scripted edits. The repo stores CRLF bytes as-is (pre-commit hook; Write
  tools and `sed -i` produce LF - run `python TOOLS/restore_crlf.py`). Native exes need
  `C:/...` paths, never MSYS `/c/...`. `git fetch --tags` before a local gate run. Scripted edits through an agent's shell tool can lose one level of backslashes in heredocs (regex `\b` became a backspace byte in 8.57.0): build backslashes with `chr(92)` or use the editor tool, then re-read the line.
- Helper agents for Codex, Grok and Antigravity are generated: edit the role texts in `TOOLS/build_provider_agents.py`, run it, commit the nine files (`--check` is in the contract suite). A user's own same-named agent file is never replaced; the installer refreshes only files carrying its stamp line.
- Grok reads Claude's instruction file and agents unless `[compat.claude]` has `rules = false` and `agents = false`; `grok inspect --json` lists everything it finds whatever the cells say, so read each item's `compatibilityStatus`, not the counts.
- Open: fresh-chat measurement of routing and agent rules (NOT RUN; no fresh host
  session available to the builder); a real Antigravity turn through the fixed
  hook (v8.68.0 proves it with Antigravity's own payload shape against the
  installed binary, not in a live session) and a helper-agent run inside
  Antigravity and a signed-in Grok;
  fresh-machine install/uninstall (no clean VM).

## History

Release history lives in `CHANGELOG.md` and the git tags; this file holds current truth only.
