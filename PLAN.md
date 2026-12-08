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
| T149 | Hermes-Vision-Forge is registered and verified as the vision path when installed (companion entry, doctor profile-wiring check + live /v1/models probe, routing in capability-routing + visual-verification + ai-tooling-stack) | complete | T148 | proposal | cmd: doctor vision section OK lines on the installed machine + /v1/models probe lists hermes-vision-uncensored; registry verify shows hermes-vision-forge discovered (contract needles in the tool-gate suite) |
| T150 | Backroom-Forge registered (local-only until published) with the backroom-consult skill canonicalized into the bundle and broadened (automatic consult for adult creative depth; cloud-caption cross-check via backroom_describe_image in backroom-consult + adult-image-caption + routing) | complete | T148 | proposal | cmd: doctor Backroom status OK line; registry verify shows backroom-forge discovered; canonical skill present with cross-check section (contract needles) |
| T151 | Hook wiring robustness: task_router wire_hermes aborts the whole install when ONE secondary Hermes profile config is unparseable (dependency verification already skips broken secondary profiles with a warning). Decide fail-loud (current) vs skip-broken-secondary-with-warning in wiring too; root/default config failure stays fatal either way | pending | - | proposal | repro: 8.56.29 install aborted on sillytavern duplicate-key config (external writer bug, repaired); no code change until the owner picks the semantics |

## Risks
- The new routing rules change behaviour only in new chats; their effect is not measured yet.

## Not run here
- A fresh chat exercising the two-strike rule: NOT RUN.
- Fresh-machine install and uninstall: NOT RUN (no clean VM).