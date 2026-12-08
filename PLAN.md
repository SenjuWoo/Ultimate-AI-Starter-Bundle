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
| T147 | [implementer] Plan compaction: bundle PLAN.md completed rows (72) erased from the live table under the new evidence-step rule (historical Baseline and closed audit-train sections removed; current Decisions/Risks/Not-run kept), STATE History trimmed to the 8.56.22-8.56.27 paragraphs (older remain in CHANGELOG + git); live-table rule added to AIO BUILD HYGIENE, GENERAL-2 and PRIVATE-2/MOB-2 mirrors, contract-needled, preamble hash updated. Proof: task_state.py resume exit 0 with empty queue (was exit 1 with ~30 stale-evidence lines for shipped rows); PLAN 141->23 lines, STATE 432->89 lines; field_report --list shared-scan refactor after gate timeout (55s standalone I/O-bound per-owner re-walks -> 3.6s, identical output, suite OK); installer PYTHONPATH/PYTHONHOME scrub + toolbox dual-name McpError/MCPError import after a contaminated-env handshake failure (Hermes venv mcp 2.3.0 shadowed the pinned 1.30.0); path canonicalization restored after CI short-path mismatch in the field-report suite | complete | - | `cmd:python TOOLS/task_state.py resume --root .` | evidence completed at evidence commit |
| T148 | [runner] Release train 8.56.28 in mandatory order incl. evidence-push CI wait: version + CHANGELOG + QUALITY reassess + MANIFEST -> gate -> FULL local install (log + doctor) -> blocker strip -> commit -> push -> CI on exact SHA -> Release workflow -> evidence commit -> push -> wait evidence-SHA CI/CodeQL + alerts read-back | complete | T147 | `cmd:python TOOLS/release_gate.py` | evidence completed at evidence commit |

## Risks
- The new routing rules change behaviour only in new chats; their effect is not measured yet.

## Not run here
- A fresh chat exercising the two-strike rule: NOT RUN.
- Fresh-machine install and uninstall: NOT RUN (no clean VM).