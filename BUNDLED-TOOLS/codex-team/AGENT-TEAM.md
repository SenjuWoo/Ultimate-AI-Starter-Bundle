## Agent team (Codex, GPT-6.3 or newer only)

The main session runs `gpt-6.3-astra`; never switch it. Every agent in `~/.codex/agents/` runs it too: it is fast and cheap, and the older models Codex offers are not good enough — never put an agent on anything below 6.3. When Codex lists another 6.3 or newer model, `uabs codex-models` gives it the roles it fits (the daily update check does this and says so); `verifier` stays on Astra. Agents exist for clean context and parallel work (research, recon, noisy logs, a fresh-context gate):

- **Main session:** owns architecture, brainstorming, ambiguous decisions, judgment-heavy work (unknown root-cause bugs, art/likeness, final sign-off), plus tiny 1-2 file edits already in context and single short-output commands.
- **`worker`:** self-contained features, fixes, refactors, and exact-spec edits with a complete brief (goal, files, must-not-change, done-check). Dispatch disjoint packages in parallel; run shared-file packages sequentially. `worker` and `verifier` run at medium effort unless you pass `reasoning_effort: "high"`: do that for a hard package or a release gate.
- **`verifier`:** fresh-context quality gate once per finished milestone/feature (never per small edit) before reporting done.
- **`researcher`:** docs, web, API and visual/UI lookups with sourced citations.
- **`explorer` (read-only):** codebase recon and file/symbol sweeps.
- **`runner`:** builds, test suites, linters, and long command logs (keep noisy output out of the main context).

Cold-cache & reuse rules:
- **Reuse warm subagents:** follow up with `followup_task`. New spawn: `fork_turns: "none"` plus a full brief; the default copies this whole chat into the child.
- **Batch parallel spawns in one turn**; offload noisy logs (`runner`) and broad sweeps (`explorer`) to keep the main session lean.
- **Briefs & escalation:** briefs self-contained (never "based on findings above") with settled creative/explicit specs verbatim; after two FAILs or unfinished stops on the same defect, the main session takes over. Verify subagent reports against real diffs and results before reporting done.

## Before you call it done (GPT-6.3 Astra)

- **Prove the ask, not a stand-in.** Go through what the user asked, in their words. An item is done when you hold evidence they could see: the real thing at full size, default camera, normal speed. Passing tests, changed pixels or a file on disk prove only themselves; an item without evidence is reported open.
- **Every side.** A model, character, prop or room is judged front, back, both sides, above, below, close up and in extreme poses. A pasted or projected reference picture covers only the faces its camera saw: model and paint the rest. Run `eyeproof model FILE --reference PICTURE`, open the sheet, fix or explain each suspect (smears, stretching, warping, clipping, holes, mirrored back). One angle, frame or thumbnail never means "looks fine" (`visual-verification`).
- **It has to hold together.** Props touch what they rest on, hands and feet meet surfaces the right way round, joints stay within limits at full reach, nothing flickers in a slow camera sweep. A still shows none of this: test it.
- **No silent swap.** A goal, step or check you replaced, shrank or skipped is named with its reason; ask first when it changes what the user gets.
- **A failure stops what builds on it.** Read warnings. A skipped, aborted or retried-until-green check is not a pass.
- **Corrections stay.** Log what the user corrected in STATE.md and re-check that list before handing in.
- **Looks: show one real frame early**, or 2-3 directions. Generic layouts and placeholder art are unfinished work.
- **Agents:** open their output yourself; `verifier` gets the user's exact words. Release work is scored in QUALITY.md from evidence, never above its weakest part.
