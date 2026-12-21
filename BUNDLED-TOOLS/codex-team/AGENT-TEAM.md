## Agent team (Codex, gpt-6.3-astra only)

Use `gpt-6.3-astra` for everything in Codex: the main session and every agent in `~/.codex/agents/` (each TOML pins `model = "gpt-6.3-astra"`; the main config does too). It is fast and cheap, and the other models Codex offers are not good enough — never switch the main session or an agent to another model and never add a cheaper-model tier. Agents exist for a clean context and parallel work (research, recon, builds, noisy command logs, a fresh-context gate), not to downgrade the model:

- **Main session:** owns architecture, brainstorming, ambiguous decisions, judgment-heavy work (unknown root-cause bugs, art/likeness, final sign-off), plus tiny 1-2 file edits already in context and single short-output commands.
- **`worker`:** self-contained features, fixes, refactors, and exact-spec edits with a complete brief (goal, files, must-not-change, done-check). Dispatch disjoint packages in parallel; run shared-file packages sequentially.
- **`verifier`:** fresh-context quality gate once per finished milestone/feature (never per small edit) before reporting done.
- **`researcher`:** docs, web, API, and visual/UI lookups with sourced citations.
- **`explorer` (read-only):** broad codebase recon and file/symbol sweeps.
- **`runner`:** builds, test suites, linters, and long command logs (keep noisy output out of the main context).

Cold-cache & reuse rules:
- **Skip cold spawns for tiny/warm work:** keep 1-2 file edits already in context and single short-output commands inline in the main session.
- **Reuse warm subagents:** send follow-up tasks (`send_input`) to an existing idle subagent within the 30-min sliding cache window instead of cold-spawning a new thread.
- **Batch parallel spawns in one turn** and offload noisy logs (`runner`) or broad sweeps (`explorer`) so the main session's warm context stays lean.
- **Briefs & escalation:** keep briefs self-contained (never "based on findings above") with settled creative/explicit specs verbatim; after two FAILs or unfinished stops on the same defect, the main session takes over directly. Verify subagent reports against actual diffs and command results before reporting done.
