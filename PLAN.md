goal: live work only - completed rows leave the table at their release's evidence step (STATE History + git are the archive); STATE.md Handoff snapshot holds current truth.

## Decisions
- D1: No hook caused the stall; the fix is in the agent definitions and the routing block, not in the hooks.
- D2: Same-tier parallel Opus agents for independent packages in their own worktrees stay allowed: measured cost is a cold start of 0.5-0.9M cache-write tokens each, a few percent of the run.
- D3: `task_state.py` marking evidence stale after a source commit is correct; a finished plan is replaced by the current job (this file), the old one stays in Git history.
- D4: The one `.before-uabs-*.bak` per agent file in `~/.claude/agents` is the kept rollback, not a leftover.

## Implementation queue

(Live rows only: pending/active. Completed rows leave at their release's evidence step; STATE History + git history are the archive.)
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T151 | Hook wiring robustness: task_router wire_hermes aborts the whole install when ONE secondary Hermes profile config is unparseable (dependency verification already skips broken secondary profiles with a warning). Decide fail-loud (current) vs skip-broken-secondary-with-warning in wiring too; root/default config failure stays fatal either way | pending | - | proposal | repro: 8.56.29 install aborted on sillytavern duplicate-key config (external writer bug, repaired); no code change until the owner picks the semantics |
| T152 | Impeccable detector parser deps vendored into the shipped skill (pinned closure in scripts/node_modules + package.json; one named manifest/build carve-out, all other node_modules still excluded) so detect.mjs stops running DEGRADED-regex; skill/CLI version hold kept (4.13.2 engine still leaks, rechecked 2026-12-08 - npm latest unchanged) | complete | T150 | proposal | cmd: canonical smoke - detect --json on contrast fixture fires low-contrast with no DEGRADED banner, context.mjs loads, impeccable-security-regressions PASS; contract needle pins the vendored tree |

## Risks
- The new routing rules change behaviour only in new chats; their effect is not measured yet.

## Not run here
- A fresh chat exercising the two-strike rule: NOT RUN.
- Fresh-machine install and uninstall: NOT RUN (no clean VM).