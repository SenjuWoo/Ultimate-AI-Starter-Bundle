# State

Read this first. It answers "where am I, what is next, what is known good" so
a fresh session (any model, any app) starts from one file instead of
re-exploring. One home per fact: the structure map lives in `PROJECT-MAP.md`,
the task list in `PLAN.md`, the art direction in `VISION.md`. Replace or delete
a line the moment it stops being true; a stale line costs every later session.

GOAL:
CURRENT TASK: (task ID from PLAN.md; task_state.py fills it)
NEXT ACTION:
LAST VERIFIED: `cmd:<command> @ <sha> exit=<n>`
LAST GOOD VERSION:
BLOCKERS:
SHA:

## Map

Structure lives in `PROJECT-MAP.md`: entry points, files, wiring, commands and
edit targets. Read it before exploring; keep it current there instead of
copying it here. `uabs map check --root . --strict` names stale paths, unfilled
rows and files the map does not cover.

- Workspace folder map: `WORKSPACE.md` (when the folder holds several projects)
- Owner record: `WORKSPACE_OWNERSHIP.md`
- Shared asset hub: `ASSETS.lock.json` — read-only originals; verify and stage copies only for delivery
- Shared toolchains and caches: machine-wide; never copied into the project

## Commands

Exact build, test, run and release commands live in `PROJECT-MAP.md` under
Commands. Record here only a session-specific variant you actually proved.

## Known good

Configurations, versions and commands proven to work, each with how and when it
was proven (command, test, version, date). Evidence, not vibes.

## Dead ends

What was tried and why it failed, so nobody retries it. A dead end caused by a
tool or guidance this project does not own also goes to that owner (`uabs lesson drop`). When a finding changes,
edit its entry (supersede, do not sprout); never keep two opposite live entries.

## Handoff

What the next session must know: traps that cost time, what is half-done, what
was NOT verified. "Done" alone is not a handoff. Keep only the current handoff;
history lives in the changelog and Git.

## Vision

Creative projects: the art-direction and design source of truth is `VISION.md` in
this folder. Link it from the task notes; do not copy its contents here. Ordinary
utility or infrastructure projects leave this section empty.
