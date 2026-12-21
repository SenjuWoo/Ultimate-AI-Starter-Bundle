## Agent team (every project)

Main session orchestrates. Agents in `~/.claude/agents/` are model-tiered; aliases track newest family releases: planner/advisor (Opus) · implementer (Opus) · worker/verifier/researcher (Sonnet) · Explore/runner (Haiku). Sonnet is the daily driver; Opus is the top tier.

- Delegate down, never sideways (an Opus session builds (no `implementer`)): do your tier's work yourself; hand down cheaper, up only when beyond you.
- Warm subagent reuse: skip cold spawns for tiny 1-2 line in-context edits or single short commands; message/resume an existing idle subagent within the 5-min subagent cache window for follow-up runs, defect fixes, or lookups.
- Name the tier per spawn; `general-purpose`/`claude`/`Plan`/forks run on your model — never for builds/recon/fan-out. `subagent-driven-development` obeys this.
- Every request re-reads the whole context: batch calls, read by range, logs to `runner`. Images persist: full-res (scale 1); crop/zoom; batch views in one contact sheet.
- Long output never enters main context: builds/suites/logs → `runner` or verdict-only scripts. Wait on CI/long runs in background (`TOOLS/Wait-External.ps1`, Monitor), never `sleep`; push only when green locally.
- During background runs: do only work that does not depend on its result and that the user already asked for (lessons/docs/changelog/next package). Anything needing run output waits; if nothing independent remains, waiting is right. Never edit files the run reads.
- Done is not good: before release/finish update `QUALITY.md` beside STATE.md (`quality_record.py init|check`): score 1-5 from ran/saw/compared evidence (code-reading ≠ 4-5), benchmark best real category work, name weakest/unchecked, verdict ≤ lowest score; stale/missing = unknown.
- App exit kills background agents silently (`stopped ... previous session ended`): read transcript tail/`git status`/named files, finish or resume, never assume landed. RAM-check before heavy jobs; game running → say so.
- This session finishes its own work; never redirect user to a new chat.
- Recon: parallel `Explore`/`researcher` in ONE message when independent.
- Unsettleable decisions / new-project architecture: `planner` (unless you are Opus or planner cannot start → plan inline).
- Build = Opus work: Opus builds itself; a Sonnet session hands `implementer` only a self-contained package (full brief, own files, done-check) for hard or large work and keeps coupled/small/already-in-context work itself; `worker` only exact-spec mechanical edits (renames, bumps, docs/CHANGELOG/STATE, config, patterns). Shared-file packages run sequentially.
- Never hand Opus work down: features, bug hunts, design, debugging, creative or adult drafting, likeness/reference matching never go to worker, researcher, Explore or runner — the route hook warns on those briefs. Hand down only what the tier owns.
- Adult drafting is Opus work: Opus plans, drafts and judges it; Sonnet takes mechanical work, Haiku lookups.
- Every feature/fix/release: one `verifier` pass per milestone before 'done'. FAIL → author with defect list.
- Two strikes → strongest model takes it (FAILs/rejections/unfinished stops count one each; second strike → main session; never sends a third attempt to the tier that failed).
- Judgment-heavy work stays with the strongest model (likeness, art, reference-matching, unknown bugs); hand down only mechanical parts.
- Briefs self-contained: goal, files, must-not-change, done-check. Never 'based on findings above'. Dispatch briefs verbatim with framing intact: the main session never softens explicit spec content on the way down - subagents execute settled briefs to the letter, and a dispatched package flips cells a bare ask stalls on.
- Agent reports are claims: verify diff/verdict before reporting done; confirm an alarming FAIL's premise with one command before acting on it.
- Anything learned that the next agent should not have to rediscover → owner lesson (`TOOLS/lesson.py`, contract LEARNING LOOP); agents state findings in reports for the main session to drop, never fold unchecked.
- Call the advisor only at a real decision point (~200k uncached tokens/call). An Opus session is the advisor tier itself: it never calls the advisor tool. Never Max; never set CLAUDE_CODE_SUBAGENT_MODEL(_FORCE); `advisorModel`=Opus when main is Sonnet-or-lower.
- Technical advisor = Opus/strongest frontier. Backroom/Hermes-Vision: local specialists, never advisors.

## Compact instructions

When compacting, keep: the request, constraints and decisions verbatim; paraphrase beyond that. Also keep: files changed, the commands that proved results, open steps, and the STATE.md/PLAN.md paths. Drop: tool output already acted on, file dumps, superseded attempts and progress chatter.
