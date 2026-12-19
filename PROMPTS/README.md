# PROMPTS

Paste-ready prompts, not installed automatically. Paste one at the start of a
chat, fill in the bracketed parts, and do not repeat it later. Skyrim prompt
packs live in Skyrim Forge (`docs/prompts`).

| Situation | Prompt |
|---|---|
| Claude Code: check and repair the installed agent team (after an install, update or new model) | [GENERAL-0-AGENT-TEAM.txt](GENERAL-0-AGENT-TEAM.txt) |
| A new chat with a new task, start to finish | [GENERAL-1-START-AND-FINISH.txt](GENERAL-1-START-AND-FINISH.txt) |
| A large or unfamiliar job: a strong model plans, a cheaper one builds | [GENERAL-2-ARCHITECT-PLAN.txt](GENERAL-2-ARCHITECT-PLAN.txt) |
| Build a finished plan, or continue unfinished work | [GENERAL-3-WORKER-EXECUTE.txt](GENERAL-3-WORKER-EXECUTE.txt) |
| A usage limit cut the last chat short | [GENERAL-4-USAGE-LIMIT-RESUME.txt](GENERAL-4-USAGE-LIMIT-RESUME.txt) |
| A newer model takes over, or a project went unchecked: audit, update, optimize and clean it up | [GENERAL-5-UPGRADE.txt](GENERAL-5-UPGRADE.txt) |
| A fresh or updated install: point the AI at the bundle folder and let it install, verify and report the restart | [GENERAL-6-INSTALL-OR-UPDATE.txt](GENERAL-6-INSTALL-OR-UPDATE.txt) |
| A small/fast model (Flash-class) builds or stitches a slice of frontier-made work | [FLASH-WORKER-EXECUTE.txt](FLASH-WORKER-EXECUTE.txt) |
| A small/fast model does a whole job in one chat under frontier-made material | [FLASH-START-AND-FINISH.txt](FLASH-START-AND-FINISH.txt) |

Each prompt is a bare template: the task, what must not change, and the steps
for that chat. The installed instructions carry the standing rules (how to read
a task, when to speak up or preview, the creative scope, delegation and tools),
so the prompt does not repeat them. The operator's request authorizes the work a
prompt describes; a prompt grants no tools or permissions of its own, and
destructive actions, costs or public publication still need the operator's
explicit request.

## Model and effort

Model and effort are picked in the host, not by the prompt: the strongest model
at High plans and orchestrates (Xhigh only when High cannot settle it); the
builder tier builds; small/fast models are helpers only. Tier names are today's
lineup: after a rename keep the tier shape and update the names here - and
never bake a model name into project instructions as a hard gate.

| The chat is for | Start on | Why |
|---|---|---|
| Hard, new, architectural, creative or bug-hunting work; builds judged by eye; planning | Strongest model, High | Highest measured quality; does the hard part itself and hands only self-contained packages down |
| Building from a finished plan with objective checks, everyday fixes and features | Builder tier, High | Close on routine builds at a fraction of the cost; builds inline |
| Small mechanical edits, research, lookups, command runs | Small/fast tier | Helpers only, never the main chat |

The full cost model and measurements live in `docs/USAGE-ECONOMY.md`.

## PLAN.md format

`PLAN.md` starts with `goal:` and has one table
`| ID | Task | Status | Depends on | Verify | Evidence |`. Status is `pending`,
`active`, `complete`, `failed`, `blocked` or `superseded`; Verify is
`cmd:<command>` or `file:<path>`; Evidence for a command is
`cmd:<the Verify command> @ <short SHA> exit=0`. That is what the task
controller (`task_state.py`) parses; any other column name, status word or
prose evidence reads as unverified.

## Skip-permission launchers (opt-in, per launch)

`TOOLS/Claude-Native.ps1` starts Claude Code with
`--dangerously-skip-permissions` and `TOOLS/Codex-Native.ps1` starts Codex with
`--dangerously-bypass-approvals-and-sandbox`. Per-launch only: nothing is
persisted to settings. Use them only in workspaces you trust with unattended
shell access.

The operating contract lives in `0-NATIVE-REASONING/AIO-INSTRUCTION.md`,
installed by `INSTALL-AIO.ps1`, with smaller opt-in variants beside it
(`AIO-INSTRUCTION — Compact.md`, `AIO-INSTRUCTION — Web.md`,
`AIO-INSTRUCTION — Web Light.md`).
