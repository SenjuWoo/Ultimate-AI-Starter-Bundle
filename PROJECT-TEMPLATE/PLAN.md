# Plan

Goal: one sentence describing the finished result.
Must not change: what this work must leave exactly as it is.

Statuses: `pending`, `active`, `complete`, `failed`, `blocked`, `superseded`.
`Depends on` takes task IDs separated by commas, or `-`. `Verify` is the command
(`cmd:<command>`) or file (`file:<path>`) that proves the task is done;
`Evidence` records `cmd:<command> @ <sha> exit=<n>` once it passed. The table
carries live rows only: a completed row leaves at its release's evidence step
(the changelog and Git are the archive).

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T1 | Describe the first real deliverable | pending | - | - | - |

## Decisions

Durable choices with the reason they won and the evidence behind them.

## Assumptions

Unverified ideas and guesses. Never cite one as established; move it to
Decisions or delete it once it is checked.

## Deferred

Work that is explicitly out of scope for now, with the reason. Nothing here is
counted as pending.
