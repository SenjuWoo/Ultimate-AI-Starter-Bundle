# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | none queued; next closed-apps START-HERE run applies the deferred shared-Python patch update |
| Released | v8.58.5 at `db5261d1` (CI 48255162198, CodeQL 48255161586, Release 48255778706, assets 9/9, alerts 0/0/0) |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools,
instructions and project knowledge, with small default context, preserving the
operator's creative scope, personal settings and model choices.
CURRENT TASK: 8.58.7 (frontier-first routing + frame-first/output-first anti-deliberation)
NEXT ACTION: ship 8.58.7 (gate, default install, strip, push, CI/Release, evidence)
SHA: db5261d1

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

8.58.5 (2026-12-09) + prior releases (8.58.2 note follows the 8.58.5 paragraph): a locked shared-Python patch update no longer aborts
the install. Forge setup runs the same-feature-line Python patch update
Latest release 8.58.5: wired SOUL/AIO contract and Claude agent-team block
compressed telegraphically (every directive kept, redundant restatements
dropped) so the installed CLAUDE.md fits Claude's 32,768-char instruction
cap: measured 31,087 chars pre-strip / 30,903 post-strip on this machine
(was 47,466). Length-budget contract needle added; gate PASS 51 checks;
DEFAULT install INSTALL COMPLETE + doctor PASS; strip after install.
CI 48255162198 + CodeQL 48255161586 + Release 48255778706 green on
db5261d1, assets 9/9, alerts 0/0/0. Prior releases: 8.58.4 calm-language
rewrite of the loud instruction paragraphs (same rules, declarative prose,
neutral terms) at b362553f (CI 48249033387, Release 48249676870); 8.58.3
full-resolution screenshots in universal-modder guides, untruncated Backroom
critiques at 94063093; 8.58.2 START-HERE no longer aborts when the shared
Python patch update is locked (verify-and-DEFER) at 02c4e5ca; 8.58.1
final-audit restoration of the consult-before-refusing trigger and
own-systems security/RE drafting scope (dropped by 8.58.0), doctor checks
only the chosen vision profile set, opt-in Claude-Native/Codex-Native
launchers; historical audit found no earlier toning-down. Older releases:
`CHANGELOG.md` and git history.
