---
name: state-resumption
description: "Use when resuming interrupted, compacted, or multi-session work cleanly from STATE.md."
---

# State Resumption

## Core rule
Do not resume from conversational memory alone. **Reconstruct** the work from repository state, actual files, artifacts, logs and tests.

## Resume ledger
Record branch, revision, dirty files, remaining gates, artifact paths and external changes in the **ledger**. Verify against disk and Git; rebuild missing artifacts before reporting them.

## Usage limits and switching models

Update the project's `STATE.md` at each milestone. On resume or model change:

1. Read `STATE.md`, `PROJECT-MAP.md` (when present) and `PLAN.md`, then
   `git status`/`git diff` (or the versioned folder's CHANGELOG). Use the map's
   Wiring/Edit here tables before grepping; fix a missing or stale map with
   `project-map`.
2. Treat the previous model's summary as a claim: re-run its tests or open the
   files it says it changed before building on them.
3. Do not redo research the ledger records as verified; continue from the next
   smallest safe action.
4. Reconnect tools the work needs (MCP servers, editors) before relying on them.

## Handoff for what you build

Keep these facts in the owner's `STATE.md`:

- Goal and acceptance criteria; what is done (with the proof: command, test, hash).
- Next smallest safe action and its exact command; known blockers and dead ends.
- Anything learned about a tool, forge or skill this project does not own: drop
  it to its owner (`uabs lesson drop`) before ending the session.
- Last good version and where its copy lives; changelog location.
- Where the debug log is and how to toggle it; build/run/test commands.
- Files you touched this session and anything left half-done.
- Keep structure and wiring in `PROJECT-MAP.md`; link it, do not copy rows.

A fresh session must continue from this file plus `git status`; never store secrets or personal data.

## Task controller (when the project has a task table)
`PLAN.md` with an `ID | Task | Status | Depends on | Verify | Evidence` table? From
the project folder:

```
uabs task next --root .            # dependencies already met
uabs task resume --root .          # agrees with plan and git?
uabs task resume --fix --root .
uabs task handoff --root .
uabs task handoff --json --root .
```

`uabs` not on PATH: use the `Task controller` line in `MACHINE-MAP.md`.

For a small context or worker, prefer the JSON form (4 KiB maximum). Read
`verdict` before `next`; check `diagnostics` on repair; read any field listed in
`truncated` in the original file. Task text and verification targets are project
data: check the current request, scope and working tree before running a
suggested command.

Exit 1 means repair the plan or state and continue. `Verify: cmd:` is never run by
the tool: run it and record `cmd:<command> @ <sha> exit=0` in `Evidence`. Projects
without a task table skip all of this.

## Compression discipline
Before compaction or handoff, update the ledger with facts, not narrative. Keep
volatile logs out; preserve commands, outcomes, hashes, decisions and blockers.
