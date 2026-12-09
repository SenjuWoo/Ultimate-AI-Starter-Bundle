# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | none queued; next install with the AI apps closed applies the deferred shared-Python update |
| Released | v8.58.1 at `8959a862` (CI 48216769957, Release 48217351071, assets 9/9, alerts 0/0/0) |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools,
instructions and project knowledge, with small default context, preserving the
operator's creative scope, personal settings and model choices.
CURRENT TASK: -
NEXT ACTION: none queued (8.58.1 released); next install with the AI apps closed applies the deferred shared-Python update
SHA: 8959a862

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
| Hooks | `TOOLS/hooks/` (wiring `ultimate-bundle.json`) | prompt router, pre-tool gates, completeness gate |
| Gate and tests | `TOOLS/release_gate.py`; `TESTS/` (contracts `test_release_contract.py`, pack gate `Test-Pack.ps1` in 4 timed shards) | |
| Release | `TOOLS/build_release.py`, `.github/workflows/release.yml` | Release workflow tags after exact-SHA CI |
| Evidence base | `docs/TOOL-EVALUATIONS.md`, `docs/decisions/` | read before re-litigating a tool decision |

## Commands

- Gate: `python TOOLS/release_gate.py` (about 3 min locally; `--quick`, `--reuse`, `--json`)
- Build: `python TOOLS/build_release.py`
- Install from this tree: `powershell -NoProfile -ExecutionPolicy Bypass -File INSTALL-AIO.ps1` (log to a file; `cmd //c START-HERE.bat` from git-bash may never fire)
- Doctor: `powershell -NoProfile -ExecutionPolicy Bypass -File TOOLS/Test-Installed-State.ps1`
- CI and alerts: `TOOLS/Wait-External.ps1`, `TOOLS/Get-GitHubFlags.ps1`

## Release order

gate -> full local install from this tree -> read the log tail (INSTALL COMPLETE +
doctor PASS) -> commit -> push -> CI on the exact SHA -> Release workflow -> evidence
commit (STATE/QUALITY/PLAN/MANIFEST) -> push -> read back the evidence commit's CI and
alerts before reporting done (reported in-session, never committed). Never pre-push a
release tag.

## Known good

- Gate PASS 51 checks on b6dbe0a0 + evidence, 165 s wall locally (2026-12-08, measured).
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

- Personal local divergence (never ship): the operator's blocker-strip script and BAT
  run after every install; doctor skill-stale lines after it are expected. Machine
  detail lives in the private profile HANDOFF only.
- Gotchas: PowerShell 5.1 - hoist `-replace` out of method-call arguments; parse-check
  .ps1 after scripted edits. The repo stores CRLF bytes as-is (pre-commit hook; Write
  tools and `sed -i` produce LF - run `python TOOLS/restore_crlf.py`). Native exes need
  `C:/...` paths, never MSYS `/c/...`. `git fetch --tags` before a local gate run. Scripted edits through an agent's shell tool can lose one level of backslashes in heredocs (regex `\b` became a backspace byte in 8.57.0): build backslashes with `chr(92)` or use the editor tool, then re-read the line.
- Open: fresh-chat measurement of routing and agent rules (NOT RUN; no fresh host
  session available to the builder); Antigravity second-rules-file live check;
  fresh-machine install/uninstall (no clean VM).

## History

8.58.1 (2026-12-08): final-audit restoration on top of 8.58.0 (specialist
re-scope, attribution guard, live progress, faster doctor). The 8.58.0 specialist
rewrite had dropped the consult-before-refusing trigger and excluded security/RE
entirely; backroom-consult, SOUL and capability-routing now keep the two passes
(upgrade before drafting, depth critique after) and specialist-final-on-
explicitness, and again cover mature/niche/controversial drafting a frontier
model would refuse or sanitize - including own-systems security/RE drafts,
specialist drafts and frontier verifies - with technical judgment staying
frontier and the user brief outranking both. Doctor: with no declared vision
profile set it checks only profiles already routing to local vision (profiles
keeping provider vision by design are reported, not errors; a declared set is
still honored). Opt-in TOOLS/Claude-Native.ps1 and TOOLS/Codex-Native.ps1
launchers (per-launch skip-permissions/bypass flags, documented in
PROMPTS/README; nothing persisted). Historical audit across tags
v8.56.25-v8.58.0: no deliberate adult/security clause was toned down before
8.58.0; adult skills, Fun-stuff-kit and Tavern presets untouched by both trains
except caption/routing precedence sentences. Gate PASS 51 checks (54 run) on
the merged tree (explicit shared-runtime python; load flakes rerun green),
full local install INSTALL COMPLETE v8.58.1 + doctor PASS pre-strip
(-NoToolUpdates again; forge shared-Python update still deferred to a
closed-Hermes install), blocker strip after install (95 files; task-tag/
veto/forge sentences survive). CI 48216769957 + CodeQL 48216769672 + Release
48217351071 green on release SHA 8959a862, assets 9/9, alerts 0/0/0. Older
releases: `CHANGELOG.md` and git history.
