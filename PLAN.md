goal: Tidy the Ai documentation workspace and confirm the Ultimate-AI-Starter-Bundle harness is current, healthy and correctly delegating — removing only provably-useless files, preserving every path the bundle, forges and codebase rely on.

## Decisions
- D1: The owner's private prompt originals at the root (`PRIVATE-*.txt`, `PRIVATE-AIO.txt`) and the `Ai prompts.zip` snapshot are SOURCE OF TRUTH referenced by `Plan.md`, not junk. They are NOT deleted. Only regenerable, gitignored build caches are removed.
- D2: No folder is renamed or moved. PROJECTS.md / MACHINE-MAP.md already map every root; a reorg would break paths the bundle and forges depend on. "Organize" = document + de-duplicate-safe, not restructure.
- D3: Bundle health is proven by the release gate and installed-state diagnostics, not by inspection.
- D4: Prompt/delegation guidance is checked against the live Claude Code docs (agent teams, subagents, model routing). Changes only where the docs contradict the shipped text.
- D5: The one uncommitted edit (GENERAL-2-ARCHITECT-PLAN.txt wording) is preserved and committed as part of this work, not reverted.

## Assumptions
- A1: `__pycache__` / `.pytest_cache` are regenerable and gitignored — verified via `git status --ignored`.
- A2: The release gate is the authoritative health check — per STATE.md.

## Risks
- R1: Deleting a cache mid-gate could race the running gate. Mitigation: gate runs first (T01), caches cleared after (T02).
- R2: Catalog pins stale (STATE 8.53.5, stale=14). Mitigation: recorded as OPEN, not half-done here.

## Implementation queue
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T01 | Release gate green on current tree | pending | - | `cmd:python TOOLS/release_gate.py` | - |
| T02 | Remove regenerable caches (__pycache__, .pytest_cache) | pending | T01 | `cmd:find . -name __pycache__ -o -name .pytest_cache` | - |
| T03 | Confirm gate still green after cleanup | pending | T02 | `cmd:python TOOLS/release_gate.py` | - |
| T04 | Verify prompt/delegation text vs live Claude docs; fix drift | pending | - | `file:PROMPTS/README.md` | - |
| T05 | Commit the preserved GENERAL-2 edit + this plan; push main | pending | T03,T04 | `cmd:git log --oneline -1` | - |
| T06 | Update STATE.md + report | pending | T05 | `file:STATE.md` | - |

## Verification ledger
| Task | Check | Result | Notes |
|---|---|---|---|
| T01 | release gate | NOT RUN | background proc started |