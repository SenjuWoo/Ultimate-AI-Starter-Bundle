# ADR-0010: attribution is enforced by git, and gate findings are said at cause

Status: accepted
Date: 2026-12-10

## Context
Two controls depended on the agent's own tool call and the end of its turn.

- AI attribution (a co-author trailer, a "Generated with" footer, a session link) was
  blocked by a host setting and by a PreToolUse check on the command text. A commit made
  by an app button, an IDE, a cloud session, another provider, or with its message in a
  file never passed that check, and one trailer reached a pushed commit.
- The release-consistency gate and the machine-path gate reported at Stop. A finding
  raised there arrives after the agent has closed its checklist, so the extra work runs
  untracked and the checklist already reads complete.

## Options considered
- Keep prose rules and the PreToolUse check only.
- Rewrite published history to remove old trailers.
- Enforce at git (every commit and push passes git's own hooks) and move each finding to
  the tool call that caused it, keeping the Stop gate as the backstop.

## Decision
- `TOOLS/hooks/attribution_guard.py` runs from the tracked `.githooks/commit-msg` (strips
  attribution lines, never blocks) and `.githooks/pre-push` (refuses a push that still
  carries one, prints the fix). The installer arms `core.hooksPath` and installs the guard
  beside the gates; `attribution_guard.py --install <repo>` adds both hooks to any other
  repository without replacing an existing hook.
- The PreToolUse check also reads message files and sees every commit and PR command.
- A tracked `.claude/settings.json` (this repository and the project template) keeps host
  attribution off where user-level settings and hooks do not load.
- `post_tool_hook.py` (PostToolUse; `eol_guard.py` until 9.0.0) reports a release-consistency finding right after the
  commit that caused it and a machine-path finding right after the shell write that
  caused it, once each. The Stop gates still block once if a finding is left unfixed.
- Published history is not rewritten. Old trailers stay until the owner decides otherwise.

## Evidence
`python TESTS/test_ai_attribution.py`, `python TOOLS/hooks/attribution_guard.py --selftest`
(a real commit loses its trailer; a commit made with `--no-verify` is named by the push
check) and `python TOOLS/hooks/post_tool_hook.py --selftest` (a version-bump commit is reported
by its own tool call, once).

## Consequences
- A host that renders its own checklist decides when that checklist closes. In the Claude
  desktop app the closing call marks every remaining step done; the bundle cannot change
  that. It removes the bundle-side cause (late findings) and tells the agent to advance the
  host checklist with each verified step and never to close unrun steps as done.
- A provider without a PostToolUse event keeps the Stop-time report only.
- `git commit --no-verify` skips `commit-msg`; the push check still catches the trailer.
- Hooks do not travel with `git clone`; a fresh clone arms them with
  `TOOLS/Install-GitHooks.ps1` or by running the installer.

## Revisit when
A host exposes checklist state to hooks, or git gains a hook that cannot be skipped.
