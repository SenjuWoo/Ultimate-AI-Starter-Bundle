# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | Owner decisions and follow-ups in `PLAN.md`; otherwise plain bundle maintenance |
| Released | v9.15.0 (Grok Bot provider, Hermes lazy MCP on newer Hermes). Run ids, tag and install proof: see the evidence lines in `QUALITY.md` |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools, instructions and project knowledge, with small default context, preserving the operator's creative scope, personal settings and model choices.
CURRENT TASK: none; 9.15.0 is released and installed
NEXT ACTION: owner decisions and the follow-ups in `PLAN.md`. Commit ids recorded before 2026-12-22 changed when private words were removed from the history; old clones must be cloned again.
SHA: 9c38d924 (tag v9.15.0)
INBOX: No open issues or PRs. One Dependabot alert has no fixed version yet: 643, GHSA-rr9w-vmjp-9cg9, Pillow up to 13.0.0 (`ImageMath` division). Not reachable here: no Python file in the pack uses `ImageMath` (`rg ImageMath -g "*.py"` finds nothing). Check it again at the next release.

## Map and commands

`PROJECT-MAP.md`: entry points, files, wiring, commands and edit targets.
`uabs map check --root . --strict` names stale rows. The local install runs with
`-Unattended` and logs to a file: `cmd //c START-HERE.bat` from Git Bash may never start.

## Release order

gate -> full local install from this tree -> read the log tail (INSTALL COMPLETE +
doctor PASS) -> commit -> push -> CI on the exact SHA -> Release workflow -> evidence
commit (STATE/QUALITY/PLAN/MANIFEST) -> push -> read back the evidence commit's CI and
alerts before reporting done (reported in-session, never committed). Never pre-push a
release tag.

## Known good

- Timings are measured, not remembered: `python TOOLS/release_gate.py --json` for the gate, the install log for each installer step, `gh run list` for CI.
- Run the gate with `--jobs 3` on a desktop in use: the default 8 jobs froze it once (2026-12-18).
- On a desktop that other work keeps busy, do not run the gate at all (2026-12-29: at 100% CPU one test took 43 s instead of 2, and a lesson test timed out): push the commit to a temporary branch, start CI on it by hand (it also runs the companion install that a push skips), run the four steps CI leaves out one by one, and delete the branch after the release.
- `TESTS/Test-HarnessRealization.ps1` compares the installed instruction files with the public text; on a machine whose post-install hook writes its own wording, its five `preamble installed` lines fail by design. Roblox Studio writes its hooks back at every start; the next install parks them again (`TOOLS/park_hooks.py`).
- The installer's green lines are not proof for a new chat: start one (`claude -p ... --model haiku`) and ask which MCP servers connected. On 2026-12-29 that found a skipped context7 that the gate, CI and the doctor had passed.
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
- Instruction-file limits (read from each tool 2026-12-10): Codex 32 KiB for project files (global file in full), Hermes max(20,000, window x 0.24) chars, Claude warns past 40,000 chars, Grok none; details in `docs/TOOL-EVALUATIONS.md`.
- Line endings: git owns them (`.gitattributes`: `* text=auto eol=lf`, bat/cmd CRLF). Write either ending; nothing to restore.
- Gotchas: PowerShell 5.1 - hoist `-replace` out of method-call arguments; parse-check
  .ps1 after scripted edits. Native exes need
  `C:/...` paths, never MSYS `/c/...`. `git fetch --tags` before a local gate run. Scripted edits through an agent's shell tool can lose one level of backslashes in heredocs (regex `\b` became a backspace byte in 8.57.0): build backslashes with `chr(92)` or use the editor tool, then re-read the line.
- Helper agents for Codex, Grok, Antigravity and Kimi are generated: edit the role texts in `TOOLS/build_provider_agents.py`, run it, commit the generated files (`--check` is in the contract suite). A user's own same-named agent file is never replaced; the installer refreshes only files carrying its stamp line.
- Grok Bot (GrokBot, added 9.15.0): workspace rules `~/.grokbot/workspace/AGENTS.md`, portable skills `~/.grokbot/workspace/.agents/skills`, bundle connectors `~/.grokbot/mcp-connectors.json` in the app's own strict `mcpServers` schema (read from `app.asar`); hooks and custom rules are account-side, and the doctor skips the GUI exe's `--version` probe. Forge's Skyrim pack skips GrokBot. Not checked: a connector imported through the app's Add custom connector UI, a signed-in Grok Bot turn.
- Grok reads Claude's instruction file and agents unless `[compat.claude]` has `rules = false` and `agents = false`; `grok inspect --json` lists everything it finds whatever the cells say, so read each item's `compatibilityStatus`, not the counts.
- Open: fresh-chat measurement of routing and agent rules (NOT RUN; no fresh host
  session available to the builder); a real Antigravity turn through the fixed
  hook (v8.68.0 proves it with Antigravity's own payload shape against the
  installed binary, not in a live session) and a helper-agent run inside
  Antigravity and a signed-in Grok; a signed-in Grok Bot turn with the bundle's
  connectors imported;
  fresh-machine install/uninstall (no clean VM).

## History

Release history lives in `CHANGELOG.md` and the git tags; this file holds current truth only.
