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
| T153 | Bundle side of Backroom-Forge 0.1.3: canonical backroom-consult preset paragraph (preset default, sampling inheritance, use_preset/BACKROOM_PRESET opt-out), COMPANIONS row owner_installer on the published repo with all five MCP tools, doctor preset-enabled warning for >=0.1.3 forges | complete | - | proposal | cmd: forge units 49/49 + direct MCP handshake (5 tools, use_preset/top_p) + status preset-enabled on v0.1.3; bundle release gate on this tree; contract needles pin all three |

## Risks
- The new routing rules change behaviour only in new chats; their effect is not measured yet.

## Not run here
- A fresh chat exercising the two-strike rule: NOT RUN.
- Fresh-machine install and uninstall: NOT RUN (no clean VM).