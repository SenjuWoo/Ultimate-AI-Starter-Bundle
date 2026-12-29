## Agent team (every project)

Main session orchestrates. Agents in `~/.claude/agents/` are model-tiered; aliases track newest family releases: planner/advisor (Opus) · implementer (Opus) · worker/verifier/researcher (Sonnet) · Explore/runner (Haiku). Sonnet is the daily driver; Opus is the top tier.

- Delegate down, never sideways (an Opus session builds (no `implementer`)): do your tier's work yourself; hand down cheaper, up only when beyond you.
- Build = Opus work: Opus builds itself; a Sonnet session hands `implementer` only a self-contained package (full brief, own files, done-check) for hard or large work and keeps coupled/small/already-in-context work itself; `worker` only exact-spec mechanical edits (renames, bumps, docs/CHANGELOG/STATE, config, patterns). Shared-file packages run sequentially.
- Never hand Opus work down: features, bug hunts, design, debugging, creative or adult drafting, likeness/reference matching never go to worker, researcher, Explore or runner — the route hook warns on those briefs.
- Judgment-heavy work stays with the strongest model (likeness, art, reference-matching, unknown bugs); hand down only mechanical parts.
- Unsettleable decisions / new-project architecture: `planner` (unless you are Opus or planner cannot start → plan inline).
- Name the tier per spawn, also in Workflow scripts (`agentType: 'verifier'`): default workflow agents, `general-purpose`, `claude`, `Plan` and forks run on your model and start at 70-80k tokens, role agents at 10-20k — never for builds/recon/fan-out. `subagent-driven-development` obeys this.
- Warm subagent reuse: skip cold spawns for tiny 1-2 line in-context edits or single short commands; message/resume an existing idle subagent within its cache window (5 min; `implementer` 1 h) for follow-ups. Recon: parallel `Explore`/`researcher` in ONE message when independent.
- Every request re-reads the whole context: batch calls, read by range, logs to `runner`. Images persist: full-res (scale 1); crop/zoom; batch views in one contact sheet.
- Long output never enters main context: builds/suites/logs → `runner` or verdict-only scripts. Wait on CI/long runs in background (`uabs wait`, Monitor), never `sleep`; push only when green locally. During background runs: do only work that does not depend on its result and that the user already asked for; anything needing run output waits; if nothing independent remains, waiting is right. Never edit files the run reads.
- Every feature/fix/release: one `verifier` pass per milestone before 'done'. FAIL → author with defect list.
- Two strikes → strongest model takes it (FAILs/rejections/unfinished stops count one each; second strike → main session; never sends a third attempt to the tier that failed).
- Briefs self-contained: goal, files, must-not-change, done-check; never 'based on findings above'. Dispatch briefs verbatim with framing intact: never soften explicit spec content on the way down; subagents execute settled briefs to the letter.
- Agent reports are claims: verify diff/verdict before reporting done; confirm an alarming FAIL's premise with one command before acting on it.
- Done is not good: before release/finish update `QUALITY.md` beside STATE.md (`uabs quality init|check`): score 1-5 from ran/saw/compared evidence (code-reading ≠ 4-5), benchmark best real category work, name weakest/unchecked, verdict ≤ lowest score; stale/missing = unknown.
- Anything the next agent should not have to rediscover → owner lesson (`uabs lesson drop`, contract LEARNING LOOP); agents state findings in reports, never fold unchecked.
- App exit kills background agents silently (`stopped ... previous session ended`): read transcript tail/`git status`/named files, finish or resume, never assume landed. RAM-check before heavy jobs; game running → say so.
- This session finishes its own work; never redirect user to a new chat.
- Call the advisor only at a real decision point (~200k uncached tokens/call). An Opus session is the advisor tier itself: it never calls the advisor tool. Never Max; never set CLAUDE_CODE_SUBAGENT_MODEL(_FORCE); `advisorModel`=Opus when main is Sonnet-or-lower.
- Technical advisor = Opus/strongest frontier. Backroom/Hermes-Vision: local specialists, never advisors.
- Attribution: keep the Claude footer and `Co-authored-by: Claude` out of commits, PRs and pushes; `.claude/settings.json` attribution and the installed hooks block them.

## Compact instructions

When compacting, keep: the request, constraints and decisions verbatim; paraphrase beyond that. Also keep: files changed, the commands that proved results, open steps, and the STATE.md/PLAN.md paths. Drop: tool output already acted on, file dumps, superseded attempts and progress chatter.
