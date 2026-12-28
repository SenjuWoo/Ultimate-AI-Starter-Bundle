# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | Owner decisions and follow-ups in `PLAN.md`; otherwise plain bundle maintenance |
| Released | v9.12.0, tag at `e9458e5d` (`PROJECT-MAP.md` workflow with `uabs map` + `project-map` skill, always-lazy Hermes OpenRouter hook for 1.1.2, retired `compression.micro_compact` no longer refilled, unity-mcp 2.3.0; CI 52258757026, CodeQL 52258757017, Release 52260711265). Assets 9/9, digests match, Latest. Installed here from the same tree through `START-HERE.bat`: INSTALL COMPLETE, doctor PASS, 67 canonical skills, post-install private sync 0 differ, prompt mirrors 0 of 24, project-map in all six provider instruction files and skill dirs, workspace seeding includes `PROJECT-MAP.md`, live Hermes v1.1.2 lazy `.pth` probe True; Hermes was running, so native plugin refresh/profile migration deferred. Alerts: Dependabot 643, GHSA-rr9w-vmjp-9cg9 (Pillow, no fixed release, unreachable here); code and secret scanning 0 |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools, instructions and project knowledge, with small default context, preserving the operator's creative scope, personal settings and model choices.
CURRENT TASK: none; 9.12.0 is released, installed and backed up
NEXT ACTION: plain maintenance. Commit ids recorded before 2026-12-22 changed when private words were removed from the history; old clones must be cloned again.
SHA: e9458e5d
INBOX: No open issues or PRs. One Dependabot alert has no fixed version yet: 643, GHSA-rr9w-vmjp-9cg9, Pillow up to 13.0.0 (`ImageMath` division). Not reachable here: no Python file in the pack uses `ImageMath` (`rg ImageMath -g "*.py"` finds nothing). Check it again at the next release.

## Map

| What | Path | Note |
|---|---|---|
| Always-loaded contract | `2-PREAMBLES/SOUL.md` + `0-NATIVE-REASONING/AIO-INSTRUCTION.md` (Compact/Web variants beside it) | installer drops SOUL-duplicate AIO paragraphs at assembly |
| Installer | `INSTALL-AIO.ps1` (entry `START-HERE.bat`), shared functions `TOOLS/UABS-Common.ps1` | logs `%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\logs` |
| Installed-state doctor | `TOOLS/Test-Installed-State.ps1` | last installer step |
| Skills (source of truth) | `_CANONICAL-SKILLS/<name>/SKILL.md` | copied into every provider |
| Paste-ready prompts | `PROMPTS/GENERAL-*.txt` | Bare templates: Task, Must not change, steps; standing rules single-homed in the installed contract; private mirrors live beside the repo |
| Project template | `PROJECT-TEMPLATE/` (PROJECT-MAP.md, STATE with Map, PLAN, ownership, vision) | seeded by `TOOLS/Initialize-Workspace.ps1`; `uabs map check --root .` verifies the map |
| Project structure map | `PROJECT-MAP.md` at each project root; `uabs map` (`TOOLS/project_map.py`); `_CANONICAL-SKILLS/project-map/` | init/scan/check/stamp; always-on rule in the AIO contract; bundle's own map passes `--strict` |
| Catalog and pins | `BUNDLED-TOOLS/CATALOG.json`, `PROFILES.json`, `COMPANIONS.json`, `OFFLINE-MANIFEST.json` | audit: `TOOLS/audit_catalog_versions.py` |
| Which MCP entries are the bundle's | `shipped_launches` in `BUNDLED-TOOLS/PROFILES.json`, read by `Test-UabsBundleLaunch` (`TOOLS/UABS-Common.ps1`); a changed command or argument needs a new expression beside the old one | `TESTS/Test-McpProfiles.ps1` fails when a launch is missing |
| Game engines | `TOOLS/engine_run.py` (`uabs engine`), guides in `_CANONICAL-SKILLS/game-dev-starter/references/{godot,unity,unreal}.md`, modding in `_CANONICAL-SKILLS/game-modding/references/`, watched versions in `upstreams.json` | real-engine runs take the `game-engine` lock |
| MCP servers built from a commit | `TOOLS/pinned_mcp.py` (rows with `install: mcp-git-build` in `CATALOG.json`) | a new commit keeps the old start command recognized: see `shipped_launches` above |
| Commands on PATH | `TOOLS/uabs.py` (one dispatcher for the bundle tools), `eyeproof` (`_CANONICAL-SKILLS/visual-verification/scripts/eyeproof.py`), launchers from `TOOLS/app_paths.py` | text shipped to other projects names `uabs <tool>`, never `python TOOLS/...` |
| Hooks | `TOOLS/hooks/` (wiring `ultimate-bundle.json`); git hooks `.githooks/` | prompt router, pre-tool gates, completeness gate, PostToolUse guard (line endings + findings at cause); git: pre-commit checks, commit-msg and pre-push attribution guard |
| Gate and tests | `TOOLS/release_gate.py`; `TESTS/` (contracts `test_release_contract.py`, pack gate `Test-Pack.ps1` in 4 timed shards) | |
| Release | `TOOLS/build_release.py`, `.github/workflows/release.yml` | Release workflow tags after exact-SHA CI |
| Evidence base | `docs/TOOL-EVALUATIONS.md`, `docs/decisions/` | read before re-litigating a tool decision |

## Commands

- Gate: `python TOOLS/release_gate.py --jobs 3` (`--quick`, `--reuse`, `--json`)
- Build: `python TOOLS/build_release.py`
- Install from this tree: `powershell -NoProfile -ExecutionPolicy Bypass -File INSTALL-AIO.ps1 -Unattended` (no UAC prompt while the operator is away; log to a file; `cmd //c START-HERE.bat` from git-bash may never fire)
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

- Timings are measured, not remembered: `python TOOLS/release_gate.py --json` for the gate, the install log for each installer step, `gh run list` for CI.
- Run the gate with `--jobs 3` on a desktop in use: the default 8 jobs froze it once (2026-12-18).
- On a desktop that other work keeps busy, do not run the gate at all: push the commit to a temporary branch, start CI on it by hand (it also runs the companion install that a push skips), run the four steps CI leaves out one by one, and delete the branch after the release.
- `TESTS/Test-HarnessRealization.ps1` compares the installed instruction files with the public text; on a machine whose post-install hook writes its own wording, its five `preamble installed` lines fail by design. Roblox Studio writes its hooks back at every start; the next install parks them again (`TOOLS/park_hooks.py`).
- After a change to the push check, `python TESTS/compare_shells.py SEED COUNT sh|ps|cmd` runs
  random commands in the real shells with a stand-in for git and shows every wrong folder.
  It found in minutes what several reviews by reading had missed.
- Tool decisions with evidence: `docs/TOOL-EVALUATIONS.md` (codebase-memory opt-in,
  Serena + grep/read default, Headroom kept, RTK scoped, Ponytail off by default).

## Dead ends

- Installing while a private prompt is hand-edited: the machine's post-install hook syncs over it (previous copy in its `_prev-sync.zip`). Run `python TOOLS/check_prompt_mirrors.py` first and carry the edit over.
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
- Line endings: git owns them (`.gitattributes`: `* text=auto eol=lf`, bat/cmd CRLF). Write either ending; nothing to restore.
- Gotchas: PowerShell 5.1 - hoist `-replace` out of method-call arguments; parse-check
  .ps1 after scripted edits. Native exes need
  `C:/...` paths, never MSYS `/c/...`. `git fetch --tags` before a local gate run. Scripted edits through an agent's shell tool can lose one level of backslashes in heredocs (regex `\b` became a backspace byte in 8.57.0): build backslashes with `chr(92)` or use the editor tool, then re-read the line.
- Helper agents for Codex, Grok and Antigravity are generated: edit the role texts in `TOOLS/build_provider_agents.py`, run it, commit the twelve files (`--check` is in the contract suite). A user's own same-named agent file is never replaced; the installer refreshes only files carrying its stamp line.
- Grok reads Claude's instruction file and agents unless `[compat.claude]` has `rules = false` and `agents = false`; `grok inspect --json` lists everything it finds whatever the cells say, so read each item's `compatibilityStatus`, not the counts.
- Open: fresh-chat measurement of routing and agent rules (NOT RUN; no fresh host
  session available to the builder); a real Antigravity turn through the fixed
  hook (v8.68.0 proves it with Antigravity's own payload shape against the
  installed binary, not in a live session) and a helper-agent run inside
  Antigravity and a signed-in Grok;
  fresh-machine install/uninstall (no clean VM).

## History

Release history lives in `CHANGELOG.md` and the git tags; this file holds current truth only.
