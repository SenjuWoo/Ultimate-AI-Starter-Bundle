goal: live work only - completed rows leave the table at their release's evidence step (STATE History + git are the archive); STATE.md Handoff snapshot holds current truth.

## Decisions
- D1: No hook caused the stall; the fix is in the agent definitions and the routing block, not in the hooks.
- D2: Same-tier parallel Opus agents for independent packages in their own worktrees stay allowed: measured cost is a cold start of 0.5-0.9M cache-write tokens each, a few percent of the run.
- D3: `task_state.py` marking evidence stale after a source commit is correct; a finished plan is replaced by the current job (this file), the old one stays in Git history.
- D4: The one `.before-uabs-*.bak` per agent file in `~/.claude/agents` is the kept rollback, not a leftover.
- D5 (8.57.0 audit): baseline measured this session on b6dbe0a0+evidence: gate FAIL at start (untracked `fn.json`, 404 KB function-reference dump left in the root by an earlier session; preserved at `.git/uabs-scratch/fn.json`), then gate PASS 51 checks in 165 s wall (pack gate shard 2 = 163 s), CI ~4.5 min per push, inbox 0 issues / 0 PRs, alerts 0/0/0, working tree 336 MB, .git 784 MB, 2343 tracked files, ~73k LOC first-party code (TOOLS 36k, TESTS 26k, installer 3.5k).
- D6: Ownership sentence (Anthropic Fable 5.2 guide, "Say who owns the code"): consolidation <10% -> ~75% of runs, but +70-80% output tokens and unrequested behaviour changes; the guide says to leave it out where the user wants changes minimal. Keep it in start/plan/upgrade prompts; leave it out of execute-a-plan, resume and install prompts.
- D7: Task + Must-not-change go first in every prompt. No controlled study of order for short prompts exists (Anthropic's +30% "query last" applies to 20k+ token inputs); Opus 5 guidance: complete specification up front. Ambig-SWE (arXiv 2502.13069): up to +74% when the agent resolves missing information, models rarely ask unprompted -> prompts carry an explicit intent clause (prompt = what the user wants, not the limit; cover what it obviously needs; catch design/coding errors before building; state assumptions; ask only when readings diverge materially).
- D8: Ponytail stays OFF by default. Evidence: no task-quality study exists for terse-output plugins; caveman's own benchmark measures tokens only; saving vs a plain "be terse" prompt ~39%; skill adds ~1-1.5k input tokens per turn. Auto already nudges only narrow fixes on existing code.
- D9: codebase-memory stays opt-in (8.56.15 call upheld): arXiv 2603.27277 graph 0.83 vs grep/read 0.92 quality at ~10x fewer tokens; an independent 936-run benchmark shows LSP/graph cheaper at equal accuracy. Serena (LSP) + grep/read stay default; STATE.md gains a Map section so a fresh session starts from one file.
- D10: Context files help only when concrete (arXiv 2602.11988: overviews no gain, +20% cost; 2601.20404: -28.6% runtime with AGENTS.md). Claude Code docs target <200 lines per CLAUDE.md. Project template keeps state concrete and one home per fact.

## Implementation queue

(Live rows only: pending/active. Completed rows leave at their release's evidence step; STATE History + git history are the archive.)
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T151 | Hook wiring robustness: task_router wire_hermes aborts the whole install when ONE secondary Hermes profile config is unparseable (dependency verification already skips broken secondary profiles with a warning). Decide fail-loud (current) vs skip-broken-secondary-with-warning in wiring too; root/default config failure stays fatal either way | blocked | - | proposal | repro: 8.56.29 install aborted on sillytavern duplicate-key config (external writer bug, repaired); no code change until the owner picks the semantics |

## Risks
- The new routing rules change behaviour only in new chats; their effect is not measured yet.

## Not run here
- A fresh chat exercising the two-strike rule: NOT RUN.
- Fresh-machine install and uninstall: NOT RUN (no clean VM).
