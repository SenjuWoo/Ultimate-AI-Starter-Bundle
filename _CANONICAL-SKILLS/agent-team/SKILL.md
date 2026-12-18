---
name: agent-team
description: "Agent team orchestration: subagent role tiers, self-contained briefs, verifier gates, and two-strike escalation."
---

# Agent team

The main session orchestrates and owns the result. Helpers get packages, never
the judgment calls. Claude Code carries these rules in its instruction file;
this skill is the same team for every other app (Hermes, Codex, Grok, Kimi,
Antigravity).

## Roles and where they live

| Role | Tier | Job | Never |
|---|---|---|---|
| planner / advisor | strongest | unsettled architecture or route decisions; plans only | implement |
| implementer | strong builder | one self-contained package, finished and checked | touch files outside its list; commit unless told |
| worker | cheap | exact-spec edits: renames, bumps, docs/STATE, patterned changes | design, bug hunts, creative calls |
| researcher | mid | one question, primary sources, dated, a URL or `path:line` per claim | edit; essays beyond the ask |
| verifier | mid, fresh context | replays the brief's checks; PASS or defects with evidence | fix anything |
| runner / scout | cheapest | run exact commands or locate paths; verdict plus key lines | edit, install, paraphrase errors |

- Claude Code: `~/.claude/agents/` (planner, implementer, worker, researcher, verifier, runner, Explore).
- Codex (`~/.codex/agents/`): 5 tiered TOMLs (`worker`/`verifier` `gpt-6.2-sol` medium, `researcher` `gpt-6.1-terra` medium, `explorer` `gpt-6-luna` medium read-only, `runner` `gpt-6-luna` low; `model_verbosity = "low"`), overriding built-in `worker`/`explorer`. Reuse idle subagents via `send_input` within the 30-min cache window.
- Antigravity (`~/.gemini/config/agents/`): `scout`, `runner`, `worker`, `verifier` beside built-ins; pass `Model="flash_lite"` for `scout`/`runner` (read-only search via `run_command`) and `Model="flash"` for `worker`/`verifier`/`browser`; reuse idle subagents via `send_message` (`conversationId`).
- Grok (`~/.grok/agents/`): `runner`, `researcher`, `verifier` beside built-ins (`[subagents.models]` routes lighter models if configured).
- Skip cold spawns for tiny 1-2 line in-context edits or single short commands.
- Hermes: `delegate_task`. Children inherit the parent model unless `delegation.provider`/`delegation.model` pin one; name the tier in the goal; never spawn the same model for builds or recon. Children cannot ask the user, so the brief must settle everything.

If you are the strong tier already, build inline and hand down only the
mechanical parts. Judgment-heavy work (likeness, art, reference matching,
unknown bugs) stays with the strongest model.

## Brief template

```text
goal: <one outcome>
where: <absolute path, branch and HEAD, worktree if any>
yours: <files you may change; everything else must not change>
never: commit, push or install unless stated; <other hard bounds>
expected side effects: <hooks that rewrite files, a main session that stays out of the tree>
done-check: <exact command or observable result that proves it>
report: files changed, what ran and its result, anything unverified, and anything
        learned the next agent should not have to rediscover
```

Self-contained: never "based on the findings above". Settled creative or
explicit spec content goes down verbatim, never softened on the way.
Shared-file packages run one after another; disjoint ones in parallel, all
dispatched in one message.

## Team rules

- **Verifier per milestone, before "done".** It is a step in the plan, not a
  tool the model may remember to call: a strong-model advisor that is merely
  available gets called almost never. FAIL goes back to the author with the
  defect list. Spend a strong-model review only at a real decision point; each
  one is a full-context call.
- **Two strikes, then the strongest tier takes it.** A FAIL, a rejection or an
  unfinished stop counts one; a third attempt never goes to the tier that failed.
- **Reports are claims.** Read the diff, rerun the verdict, recount totals in
  code. Before acting on an alarming FAIL, confirm its premise with one command
  (a CRLF/LF-only difference is no change where git owns endings); a hook or your own shell call may be
  the "outside writer" the helper saw.
- **Stable tree during timed runs.** While an install, build, gate or verifier
  runs, do only independent work already asked for and never edit files it
  reads. Batch repeated interpreter or process spawns into one call (fifty
  spawns batched took one install pass from 221 s to 61 s).
- **Interrupted or withheld turns.** Tool calls in a cut-off response may never
  have run: check what actually landed before repeating a side effect.
- **Background work dies with the app.** On resume read the transcript tail and
  `git status`, then finish or rerun; never assume it landed.
- **Long output stays out of the main context:** runner or verdict-only capture,
  then read the tail that matters.
- **Status says where it stands.** A milestone report with work left says
  "in progress" and lists the open steps; visual or audible work is shown in a
  real window or an openable artifact (`verification-discipline`).
