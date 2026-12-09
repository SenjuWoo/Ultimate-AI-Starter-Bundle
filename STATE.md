# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | none queued; next closed-apps START-HERE run applies the deferred shared-Python patch update |
| Released | v8.58.4 at `b362553f` (CI 48249033387, Release 48249676870, assets 9/9, alerts 0/0/0) |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools,
instructions and project knowledge, with small default context, preserving the
operator's creative scope, personal settings and model choices.
CURRENT TASK: 8.58.5 (compress wired instructions under Claude's 32,768-char cap)
NEXT ACTION: ship 8.58.5 (gate, default install with installed-CLAUDE.md size read-back, strip, push, CI/Release, evidence)
SHA: b362553f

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

8.58.2 (2026-12-09): a locked shared-Python patch update no longer aborts
the install. Forge setup runs the same-feature-line Python patch update
(3.14.10 -> 3.14.11); while AI apps/MCP servers hold pythoncore files that
update fails and previously killed the whole START-HERE run before any
content installed (reproduced 2026-12-09 with all apps closed - detached
MCP/tool processes still held files). TOOLS/Install-SkyrimForge.ps1 now
verifies the existing Forge venv (>=3.11) and, when it works, warns that
the patch update is DEFERRED and continues; a genuinely broken Forge still
aborts. Lesson filed to the Skyrim-Forge owner to make the same change in
Install-or-Update.ps1 itself. Gate PASS 51 checks, DEFAULT install (no
-NoToolUpdates) INSTALL COMPLETE + doctor PASS with the deferral exercised,
strip after install. CI 48227859661 + CodeQL 48227859209 + Release
48228382557 green on 02c4e5ca, assets 9/9, alerts 0/0/0. Prior release
8.58.1: final-audit restoration of the consult-before-refusing trigger and
own-systems security/RE drafting scope (dropped by 8.58.0), doctor checks
only the chosen vision profile set, opt-in Claude-Native/Codex-Native
launchers; historical audit found no earlier toning-down. Older releases:
`CHANGELOG.md` and git history.
