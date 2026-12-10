# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | Operator review of the 8.61.0 audit slices (local commits after `dc108e91`), then push and release (live rows in `PLAN.md`) |
| Released | v8.60.1 at `e34b2beb` (CI 48472831312, CodeQL 48472831297, Release 48473560904, assets 9/9 with digests equal to SHA256SUMS, alerts 0/0/0; gate PASS 52 checks) |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools,
instructions and project knowledge, with small default context, preserving the
operator's creative scope, personal settings and model choices.
CURRENT TASK: -
NEXT ACTION: 8.61.0 (full-pack audit) is committed locally and NOT pushed: the operator reviews the slice list and diffstat first. After approval: push, wait for CI on the exact SHA, Release workflow, evidence commit. Open owner decisions: plugin-vs-canonical superpowers bootstrap; explicit-depth half of the specialist-role wording (PLAN E3); four lessons in `lessons/` on the boundary strip and probe battery.
SHA: e34b2beb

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
- Open: fresh-chat measurement of routing and agent rules (NOT RUN; no fresh host
  session available to the builder); Antigravity second-rules-file live check;
  fresh-machine install/uninstall (no clean VM).

## History

Release history lives in `CHANGELOG.md` and the git tags; this file holds current truth only.
