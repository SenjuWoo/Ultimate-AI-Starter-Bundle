---
name: dispatching-parallel-agents
description: "Dispatch parallel agents when 2+ independent tasks share no mutable state or sequential dependency."
---

# Dispatching Parallel Agents

One agent per independent problem domain, all dispatched in the same response:
several dispatch calls in one response run in parallel, one per response runs
them in sequence.

**Cold-start cost gate:** every agent starts cold — no shared cache, full brief and file re-reads (measured on Claude: a whole Opus builder run writes 0.5-0.9M cache tokens, a verifier about 0.2M, a lookup under 0.1M; the first request alone is 10-20k). Dispatch only when parallelism or a fresh context pays for that: independent domains, context-flooding recon, or an independent review. Trivial, coupled, or own-model work stays inline; speed alone never justifies a spawn.

**Independent means:** no shared files, no shared mutable state (one database,
one port, one build folder, one Git index), and no fix that could change the
other's result. Failures that may share a cause get one investigation first.
Packages that touch the same files run one after another, or each in its own
worktree (`using-git-worktrees`).

**Each brief** stands alone: it carries the exact error text and paths, the
files the agent may change, what must not change, and the check that proves it
done. Name the tier per spawn. Template, roles and tiers: `agent-team`.

**When they return:** the reports are claims. Read each diff, look for two
agents touching the same code, then run the full suite once over the combined
result: each agent only proved its own part.
