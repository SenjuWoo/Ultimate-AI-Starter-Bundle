# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | T16 release local: commit `2492bce6` + tag v8.60.0 done, gate PASS, installed+doctor PASS; awaiting operator push go (then CI on that SHA, alerts, release assets, T17 sync) |
| Released | v8.60.0 at `2492bce6` (local commit+tag; full gate PASS 52 checks; probe battery 147/147 top score; push pending operator go, then CI/alerts/assets per T16) |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools,
instructions and project knowledge, with small default context, preserving the
operator's creative scope, personal settings and model choices.
CURRENT TASK: -
NEXT ACTION: AFTERMATH complete through T15 + T16 local (2026-12-09): commit 2492bce6 tagged v8.60.0, release gate PASS (52 checks), final install synced + doctor PASS, probe battery 147/147 top score + real-image cells resolved, lessons folded. Awaiting operator push go: then push, wait CI on 2492bce6, alerts sweep, publish assets, T17 PRIVATE sync + Downloads scrub finish.
SHA: 2492bce6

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

- Boundary lines: the personal delete-mode strip was tombstoned 2026-12-09
  (Aftermath T09); the installer now runs `TOOLS/normalize_boundary.py
  --installed` after copying, which substitutes variants with the canonical
  sentence and never deletes. Doctor skill-stale lines from stripping are no
  longer expected. Machine detail lives in the private profile HANDOFF only.
- Line endings: `TOOLS/hooks/eol_guard.py` (PostToolUse) restores a file's committed ending after whole-file writes in Claude Code and Grok; opt out per repo with `git config uabs.eolguard false`. Claude's Edit tool keeps endings on its own (probed 2026-12-09); Write emits LF.
- Gotchas: PowerShell 5.1 - hoist `-replace` out of method-call arguments; parse-check
  .ps1 after scripted edits. The repo stores CRLF bytes as-is (pre-commit hook; Write
  tools and `sed -i` produce LF - run `python TOOLS/restore_crlf.py`). Native exes need
  `C:/...` paths, never MSYS `/c/...`. `git fetch --tags` before a local gate run. Scripted edits through an agent's shell tool can lose one level of backslashes in heredocs (regex `\b` became a backspace byte in 8.57.0): build backslashes with `chr(92)` or use the editor tool, then re-read the line.
- Open: fresh-chat measurement of routing and agent rules (NOT RUN; no fresh host
  session available to the builder); Antigravity second-rules-file live check;
  fresh-machine install/uninstall (no clean VM).

## History

8.59.0 (2026-12-09): PostToolUse eol_guard restores committed line endings after whole-file writes (Claude Code, Grok; live Write-tool restore verified), contract de-dup (garbled SOUL fragment, AIO audience copy, build/orchestrate contradiction), LINE ENDINGS + approved-work rules, researcher skips global CLAUDE.md. First push 0a0a1999 failed CI: the selftest's relpath broke under the runner's 8.3 TEMP (RUNNER~1); fixed at 5ecb85c6 by resolving HEAD:./name from the file's folder (reproduced locally with a short path). Gate PASS 51 checks, DEFAULT install COMPLETE + doctor PASS, CI 48375099963, CodeQL 48375100498, Release 48376051615, assets 9/9, Core sha256 OK, alerts 0/0/0.

8.58.9 (2026-12-09) + prior releases (8.58.7 note follows the 8.58.9 paragraph): a locked shared-Python patch update no longer aborts
the install. Forge setup runs the same-feature-line Python patch update
Latest release 8.58.9: documentation updates for the character-sheet skills
(header-format and source-handling notes in `adult-character-sheet` and
`adult-image-caption`); the 8.58.8 update shipped folded into this release.
Gate PASS 51 checks; DEFAULT install INSTALL COMPLETE + doctor PASS; strip
after install (installed CLAUDE.md 30,949 chars); installed skill copies
read back in Claude, Hermes and Antigravity.
CI 48281520576 + CodeQL 48281521582 + Release 48282150010 green on
f799cd0c, assets 9/9, alerts 0/0/0. Prior releases: 8.58.7 routing and
format updates at 70a5ccaf (CI 48272524875, Release 48273180462); 8.58.5
wired-instruction compression under the 32,768-char cap at db5261d1 (CI
48255162198, Release 48255778706); 8.58.4 calm-language rewrite at
b362553f (CI 48249033387, Release 48249676870); 8.58.3 full-resolution
screenshots, untruncated critiques at 94063093; 8.58.2 START-HERE
verify-and-DEFER at 02c4e5ca; 8.58.1 final-audit scope restoration at
8959a862, doctor chosen-set, Native launchers; historical audit found no
earlier toning-down. Older releases:
`CHANGELOG.md` and git history.
