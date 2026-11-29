goal: Tidy the Ai documentation workspace and confirm the Ultimate-AI-Starter-Bundle harness is current, healthy and correctly delegating — removing only provably-useless files, preserving every path the bundle, forges and codebase rely on.

## Decisions
- D1: The owner's private prompt originals at the root (`PRIVATE-*.txt`, `PRIVATE-AIO.txt`) and the `Ai prompts.zip` snapshot are SOURCE OF TRUTH referenced by `Plan.md`, not junk. They are NOT deleted. Only regenerable, gitignored build caches are removed.
- D2: No folder is renamed or moved. PROJECTS.md / MACHINE-MAP.md already map every root; a reorg would break paths the bundle and forges depend on. "Organize" = document + de-duplicate-safe, not restructure.
- D3: Bundle health is proven by the release gate and installed-state diagnostics, not by inspection.
- D4: Prompt/delegation guidance is checked against the live Claude Code docs (agent teams, subagents, model routing). Changes only where the docs contradict the shipped text.
- D5: The one uncommitted edit (GENERAL-2-ARCHITECT-PLAN.txt wording) is preserved and committed as part of this work, not reverted.
- D6: Gate order corrected: the manifest check needs a committed tree, so commit -> regenerate manifest -> gate (not gate-first).
- D7: Fable is documented as BOTH planner and advisor. The advisor is a separate `advisorModel` setting, not the planner subagent; it must rank >= the main model. The bundle deliberately does not set it for new users (measured gain <2 points for ~2x cost), so the fix is documentation, not a forced default. The owner's own machine already has `model: fable`, `advisorModel: fable`.
- D8: The task controller treated a regenerated `MANIFEST.json` as a source change, so every PLAN evidence update invalidated itself. Fixed by counting `manifest.json` as a record (it is a generated index) and adding a regression test that fails without the fix. Shipped in 8.53.14.
- D9: The 12 test types live in `verification-discipline/references/test-type-selection.md`, not a new always-on skill: it loads with the verification skill, selects by trigger, and says to record skipped expensive types with a reason. Nothing runs by habit.

## Assumptions
- A1: `__pycache__` / `.pytest_cache` are regenerable and gitignored — verified via `git status --ignored`; `git ls-files | grep -c __pycache__` = 0.
- A2: The release gate is the authoritative health check — per STATE.md.

## Risks
- R1: Deleting a cache mid-gate could race the running gate. Mitigation: gate runs first, caches cleared after.
- R2: Catalog pins stale (STATE 8.53.5, stale=14). Recorded as OPEN, not half-done here.
- R3: A background gate that reads the tree while files are staged can fail spuriously (observed: yaml import race). Mitigation: final gate runs foreground on a clean staged tree.

## Implementation queue
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T01 | Release gate green on current tree | complete | - | `cmd:python TOOLS/release_gate.py` | cmd:python TOOLS/release_gate.py @ c478701 exit=0 |
| T02 | Remove regenerable caches (__pycache__, .pytest_cache) | complete | T01 | `cmd:git ls-files` | cmd:git ls-files @ c478701 exit=0 |
| T03 | Confirm gate still green after cleanup | complete | T02 | `cmd:python TOOLS/release_gate.py` | cmd:python TOOLS/release_gate.py @ c478701 exit=0 |
| T04 | Verify prompt/delegation text vs live Claude docs; fix drift | complete | - | `file:PROMPTS/README.md` | file:PROMPTS/README.md @ c478701 |
| T05 | Commit the preserved GENERAL-2 edit + this plan; push main | complete | T03,T04 | `cmd:git log --oneline -1` | cmd:git log --oneline -1 @ c478701 exit=0 |
| T06 | Update STATE.md + report | complete | T05 | `file:STATE.md` | file:STATE.md @ c478701 |
| T07 | Fix controller: MANIFEST.json counts as a record; regression test | complete | T06 | `cmd:python TESTS/test_task_state.py` | cmd:python TESTS/test_task_state.py @ c478701 exit=0 |
| T08 | Add the 12-type test selector to verification-discipline | complete | T07 | `file:_CANONICAL-SKILLS/verification-discipline/references/test-type-selection.md` | file:_CANONICAL-SKILLS/verification-discipline/references/test-type-selection.md @ c478701 |

## Verification ledger
| Task | Check | Result | Notes |
|---|---|---|---|
| T01 | release gate | PASS | 41 checks, c478701 |
| T02 | cache removal | PASS | 0 tracked caches; on-disk caches regenerate by design |
| T03 | release gate | PASS | 41 checks, c478701 (foreground, clean tree) |
| T04 | docs vs live Claude docs | PASS | agent-teams experimental/off-by-default; subagents the lighter route; model matrix matches planner=fable/implementer=opus/worker,researcher,verifier=sonnet/Explore,runner=haiku |
| T05 | commit + push | PASS | c478701 pushed to main; v8.53.15 published by the Release workflow |
| T06 | STATE.md | PASS | updated |
| T07 | controller regression test | PASS | 33/33; new test fails without the fix, passes with it |
| T08 | 12-type test selector | PASS | reference added, routed from the skill, manifest + memory index regenerated |

## Open items
- Catalog pins stale (14, per STATE 8.53.5) — separate refresh task, not done here.
- CI + CodeQL on 4de7fdb must reach success before the release is called converged.
- Installed CLAUDE.md agent-team block refreshed by installer run; doctor verdict pending.