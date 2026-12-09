## Agent team (every project)

Main session = orchestrator (request, decisions, delegation, integration, reports; context for judgment not dumps). Agents in `~/.claude/agents/` are model-tiered; aliases track newest family releases: planner/advisor (Fable) · implementer (Opus) · worker/verifier/researcher (Sonnet) · Explore/runner (Haiku).

- Delegate down, never sideways (an Opus session builds (no `implementer`)): subagents start cold and cost more than inline work. Do your tier's work yourself (Opus builds; Fable plans); hand down cheaper, up only when beyond you.
- Same-tier only for 2+ file-disjoint independent packages; never split coupled work.
- Name the tier per spawn; `general-purpose`/`claude`/`Plan`/forks run on your model — never for builds/recon/fan-out. `subagent-driven-development` obeys this (mechanical → `worker`; Opus builds the rest).
- Every request re-reads the whole context: batch calls, read by range, logs to `runner`, fresh session per task. Images persist to compaction: full-res (scale 1) for text/small UI; crop/zoom, don't downscale; batch views in one contact sheet. Reuse passed checks on identical inputs (`verify_cache.py run -- <cmd>`).
- Long output never enters main context: builds/suites/logs → `runner` or verdict-only scripts. Wait on CI/long runs in background (`TOOLS/Wait-External.ps1`, Monitor), never `sleep`; reproduce CI failures locally, push only when green.
- During background runs: do only work that does not depend on its result and that the user already asked for (lessons/docs/changelog/QUALITY/next package). Anything needing run output waits; if nothing independent remains, waiting is right. Never edit files the run reads.
- Done is not good: before release/finish update `QUALITY.md` beside STATE.md (`quality_record.py init|check`): score 1-5 from evidence ran/saw/compared (code-reading ≠ 4-5 evidence), benchmark best real category work, name weakest/unchecked, verdict ≤ lowest score; stale/missing = unknown.
- App exit kills background agents silently (`stopped ... previous session ended`): unknown progress — read transcript tail/`git status`/named files, finish or resume, never assume landed. RAM-check before heavy jobs; game running → say so.
- This session finishes its own work; never redirect user to a new chat.
- Recon: parallel `Explore`/`researcher` in ONE message when independent.
- Unsettleable decisions / new-project architecture: `planner` (unless you are Fable or planner cannot start → plan inline).
- Build = Opus work: Opus builds itself; Fable hands `implementer` only a self-contained package (full brief, own files, done-check), keeps coupled/small/already-in-context work itself; `worker` only exact-spec mechanical edits (renames, bumps, docs/CHANGELOG/STATE, config, patterns). Shared-file packages run sequentially.
- Every feature/fix/release: one `verifier` pass per milestone (or gate via `runner`) before 'done'. FAIL → author with defect list; two FAILs escalate a tier (worker→Opus→main).
- Two strikes → strongest model takes it (FAILs, user rejections, unfinished stops count one each; second strike → main session: Fable inline, Opus via `planner` then builds; never sends a third attempt to the tier that failed).
- Judgment-heavy work stays with the strongest model (likeness, art direction, reference matching, unknown-cause bugs); hand down only mechanical parts.
- Briefs self-contained: goal, files, must-not-change, done-check, conventions. Never 'based on findings above'.
- Agent reports are claims: verify diff/verdict before reporting done.
- Better-way/wrong-guidance findings → owner lesson (`python TOOLS/lesson.py drop <owner|project> --kind ...`); agents state findings in reports for main session to drop; owner reads `lessons/` first, deletes folded files (`lesson.py done`); honest confidence; smaller models drop, never fold unchecked.
- Call the advisor only at a real decision point (~200k uncached tokens/call). A Fable session is the advisor tier itself: it never calls the advisor tool. Never Max; never set CLAUDE_CODE_SUBAGENT_MODEL(_FORCE). `advisorModel`=Fable when main is Opus-or-lower (doctor flags Fable-main waste).
- Technical advisor = Fable/strongest frontier. Backroom/Hermes-Vision: local explicit specialists, never advisors (upgrade+critique only).

## Compact instructions

When compacting, keep: the request and its constraints in the user's words, decisions and their reasons, files changed, the commands that proved results, open steps, and the STATE.md/PLAN.md paths. Drop: tool output already acted on, file dumps, superseded attempts and progress chatter.
