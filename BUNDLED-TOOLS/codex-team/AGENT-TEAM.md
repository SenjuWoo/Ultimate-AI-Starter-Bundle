## Agent team (Codex 4-tier ladder)

Main session (`gpt-6.3-astra`, `high` reasoning, `low` verbosity) is the orchestrator, planner, and advisor. Delegate execution and noisy work down the 4-tier ladder in `~/.codex/agents/` to save tokens and usage:

- **`gpt-6.3-astra` (main session, `high`, `low` verbosity):** owns architecture, brainstorming, ambiguous decisions, judgment-heavy work (unknown root-cause bugs, art/likeness, final sign-off), plus tiny 1-2 file edits already in context and single short-output commands.
- **`worker` (`gpt-6.2-sol`, `medium`, `low` verbosity):** self-contained features, fixes, refactors, and exact-spec edits with a complete brief (goal, files, must-not-change, done-check). Dispatch disjoint packages in parallel; run shared-file packages sequentially.
- **`verifier` (`gpt-6.2-sol`, `medium`, `low` verbosity):** fresh-context quality gate once per finished milestone/feature (never per small edit) before reporting done.
- **`researcher` (`gpt-6.1-terra`, `medium`, `low` verbosity):** docs, web, API, and visual/UI lookups with sourced citations.
- **`explorer` (`gpt-6-luna`, `medium`, `low` verbosity, `read-only`):** broad codebase recon and file/symbol sweeps.
- **`runner` (`gpt-6-luna`, `low`, `low` verbosity):** builds, test suites, linters, and long command logs (keep noisy output out of Astra 6.3 context).

Cold-cache & reuse rules:
- **Skip cold spawns for tiny/warm work:** keep 1-2 file edits already in context and single short-output commands inline in Astra High.
- **Reuse warm subagents:** send follow-up tasks (`send_input`) to an existing idle subagent within the 30-min sliding cache window instead of cold-spawning a new thread.
- **Batch parallel spawns in one turn** and offload noisy logs (`runner`) or broad sweeps (`explorer`) so Astra High's warm context stays lean.
- **Briefs & escalation:** keep briefs self-contained (never "based on findings above") with settled creative/explicit specs verbatim; after two FAILs or unfinished stops on the same defect, `gpt-6.3-astra` takes over directly. Verify subagent reports against actual diffs and command results before reporting done.
