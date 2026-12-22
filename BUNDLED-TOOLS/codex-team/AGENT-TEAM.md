## Agent team (Codex, gpt-6.3-astra only)

Use `gpt-6.3-astra` for everything in Codex: the main session and every agent in `~/.codex/agents/` (each TOML pins `model = "gpt-6.3-astra"`; the main config does too). It is fast and cheap, and the other models Codex offers are not good enough — never switch the main session or an agent to another model and never add a cheaper-model tier. Agents exist for clean context and parallel work (research, recon, noisy logs, a fresh-context gate), not to downgrade the model:

- **Main session:** owns architecture, brainstorming, ambiguous decisions, judgment-heavy work (unknown root-cause bugs, art/likeness, final sign-off), plus tiny 1-2 file edits already in context and single short-output commands.
- **`worker`:** self-contained features, fixes, refactors, and exact-spec edits with a complete brief (goal, files, must-not-change, done-check). Dispatch disjoint packages in parallel; run shared-file packages sequentially.
- **`verifier`:** fresh-context quality gate once per finished milestone/feature (never per small edit) before reporting done.
- **`researcher`:** docs, web, API and visual/UI lookups with sourced citations.
- **`explorer` (read-only):** codebase recon and file/symbol sweeps.
- **`runner`:** builds, test suites, linters, and long command logs (keep noisy output out of the main context).

Cold-cache & reuse rules:
- **Reuse warm subagents:** send follow-up tasks (`send_input`) to an existing idle subagent within the 30-min sliding cache window instead of cold-spawning a new thread.
- **Batch parallel spawns in one turn**; offload noisy logs (`runner`) and broad sweeps (`explorer`) to keep the main session lean.
- **Briefs & escalation:** briefs self-contained (never "based on findings above") with settled creative/explicit specs verbatim; after two FAILs or unfinished stops on the same defect, the main session takes over. Verify subagent reports against real diffs and results before reporting done.
