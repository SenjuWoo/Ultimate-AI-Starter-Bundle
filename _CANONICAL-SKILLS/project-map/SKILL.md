---
name: project-map
description: "project-map: create and keep PROJECT-MAP.md so every AI agent knows structure, wiring and edit targets before exploring."
---

# Project Map

`PROJECT-MAP.md` is the compact structural map every new chat or agent reads
before exploring a project. It answers: where does a run start, what owns each
file, who calls or loads whom, and which files move together when I edit.

It is **not** a status log and **not** a task list. One home per fact:

| File | Owns | Loaded / read |
|---|---|---|
| `PROJECT-MAP.md` | Current structure: entry points, file roles, wiring, data flow, commands, edit targets, invariants | Read before exploring code |
| `STATE.md` | Progress and handoff: current task, next action, proven commands, dead ends | Read on resume / handoff |
| `PLAN.md` | Intended work: live task table, decisions, assumptions | Read when planning |
| `WORKSPACE.md` | Multi-project folder map | Read at a workspace root |
| `WORKSPACE_OWNERSHIP.md` | Owner, source tree, publication boundary | Read before substantive writes |

## When to create or update

Create when `PROJECT-MAP.md` is missing and the project has real structure: more
than one source file, a build/test setup, hooks/routes/agents, or the user asks
for a map. Run `uabs map init --root .` (never overwrites): it lists the files a
scan found, each marked `unverified`. Replace those marks from the files, not
from memory.

Update a row whenever its fact stops being true. The triggers:

- Adding, removing, renaming or moving a file, folder, entry point, route, hook,
  config key, schema, build step, dependency or external call.
- Changing who calls, loads, registers or imports something (the Wiring table).
- Changing a build/test/run/release command.
- Finishing a feature, fix or refactor that touched structure or wiring — do
  this before you claim the task is done.
- `uabs map check --root . --strict` reports an empty section, broken path,
  unmapped entry or files added since the stamp; or a fresh session sees a row
  that no longer matches the code.

For a small wording or value edit inside one file, update the map only if its
role, contract or wiring changed. Never regenerate the whole map just to change
one row.

## Fill it in

1. If no map exists, run `uabs map init --root .`; `uabs map scan --root .`
   prints a longer inventory with test files and extension counts.
2. Read the real entry points, manifests and the files you are mapping, then
   replace each `unverified` with the role you read. An area you did not read
   gets no guessed role: delete its row and name it in Gaps.
3. Fill the required sections:
   - **Entry points** — each path that starts the program, route, hook, CLI or
     job, and what it starts.
   - **File map** — each meaningful file/folder with its role and edit notes.
     Mention every top-level entry so `--strict` sees no unmapped gaps.
   - **Wiring** — `From | To | Mechanism | Change together`: callers, loaders,
     registries, hooks, events, config keys, install steps, external services.
   - **Commands** — exact build/test/run/release commands that were run.
   - **Edit here** — task-shaped rows ("add a skill", "change a provider entry")
     pointing at the files to edit and the check that proves the change.
   - Optional when useful: **Data flow** (the path a request or asset takes),
     **Invariants and generated files** (do-not-edit files and rules), **Gaps**
     (unmapped areas, known unknowns).
4. After a real read-through, stamp and check:

```
uabs map stamp --root .
uabs map check --root . --strict
```

`stamp` only records today's date and the Git SHA; it does not prove the content.
`check` exits 0 clean, 2 when no map exists, and 1 for empty or missing sections,
`unverified` rows and broken paths. It also compares the stamped commit with HEAD:
files added or removed since are a warning, and with `--strict` an added file the
map covers by neither name nor folder is an error, as is an unmapped entry.

## Keep it small — no context rot

- Aim for under 150 lines; `uabs map check` treats 250 lines as the budget and
  `--strict` fails over it. Move detail into the code and link the file.
- Paths in real relative form inside backticks; one path per row in Entry
  points, File map and Edit files so the checker can verify them.
- No code blocks, logs, task status, dates of work, secrets, tokens or private
  machine paths. Current status belongs in `STATE.md`; tasks in `PLAN.md`.
- State invariants and ownership, not obvious language trivia. If a row repeats
  code it will rot; if it says "who owns this and who calls it" it stays useful.
- Delete stale rows instead of appending history; Git keeps the history.
- Before finishing a change: run `git diff --name-only` (or the project's change
  list), open the map, update every row whose file, caller or command changed,
  then run `uabs map check --root . --strict`.

## Research basis

The design follows current harness guidance: keep every-session context short
and push detail into on-demand skills/rules; keep a compact structural index
instead of dumping the tree; separate current state from architecture. Sources
and consequences: `references/research.md`.
