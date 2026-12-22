goal: live work only - completed rows leave the table at their release's evidence step (CHANGELOG + git are the archive); STATE.md holds current truth.

## Active request (2026-12-22, owner)
Upgrade, fix, update, optimize and de-bloat every owned tool, forge, template and this bundle. Main addition: agents with weak game/video vision must prove visual claims with measurement instead of trusting (or distrusting) one still image. Fewer, more meaningful tests; slow low-value ones go. Guidance must never lower a newer model's native bar: keep facts a model cannot know, drop generic advice. Then install everywhere on this PC (new chats ready, PATH complete), push, CI, release.
Must not change: the core brief, any explicit/adult content or scope wording, personal settings, model choices; no toning down.
Assumptions: every owner repo under `Tools\Ai tools` plus Skyrim-Forge, Fallout4-Forge, Story-Forge, FaceForge and FollowerForge is in scope; parked no-Git folders are not; no game launch, GPU job, multi-GB download or UAC prompt; a repo is released only when its product files changed.

## Decisions (9.5.0)
- D26: Claude tiers move to Opus 5.6 (top: planner/advisor/implementer; AA 65 at $4/$20) and Sonnet 5.6 (daily driver; AA 59 at $2/$10); Fable 5.2 (AA 62 at $8/$40) retired from the routing. Agents stay on family aliases, which resolve to 5.6 on Claude Code 2.1.354+; the doctor warns below 2.1.354.
- D27: A lower-tier spawn whose brief carries Opus work is a mis-route. The PreToolUse route hook warns (never blocks; regex signals over description+prompt), `agent_spawn_audit.py` reuses the same signals from logs, and the routing text states the rule; `verifier` gates anything and stays exempt.
- D28: Codex uses `gpt-6.3-astra` only: every generated Codex agent TOML pins it (fast and cheap; the other models are not good enough), agents exist for research/recon/noisy logs/fresh-context gates rather than cheaper tiers.

## Implementation queue

(Live rows only: pending/active. Completed rows leave at their release's evidence step; CHANGELOG + git history are the archive.)
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| V1 | `visual-verification`: measured-proof route for images, video and games (CLI on PATH, skill reference, one contract line, tests on synthetic ground truth) | in progress | - | `cmd:python TESTS/test_eyeproof.py` | - |
| T1 | Gate/CI: measure every row, drop or merge low-value slow tests, add missing high-value ones | pending | - | `cmd:python TOOLS/release_gate.py` | - |
| K1 | Skills, tools, templates: remove generic advice, quality caps, dead scripts, stale text; STATE.md to current truth only | pending | - | gate + `cmd:python TOOLS/context_budget.py --check` | - |
| FL | Fleet pass over every owned forge (lessons, updates, test value, quality caps, leftovers), each verified and released by its own path | pending | - | per-forge gate, CI on the SHA | - |
| R1 | Install from the tree, PATH audit, doctor, push, CI, release, backup copies | pending | V1,T1,K1,FL | `cmd:python TOOLS/sync_proof.py --remote` | - |
| F04 | Creative-depth half of the specialist-role wording and the output probe battery (owner; left untouched by the 8.61.0 audit and by 8.62.0; the lesson inbox was empty at the 8.66.0 audit) | pending | - | `cmd:python TOOLS/refusal_probe.py --help` | `wording assessed 2026-12-13: Claude set carries the creative paragraph in all 7 (omitClaudeMd); provider set (12 generated files after v8.70.0) technical-only by pinned design, scope via AGENTS.md trees; harness SELFTEST PASS + dry-run enumerates cells, full battery pending Claude credits` |
| C1 | Shorten the always-loaded contract (~24.7 KB wired, above current guidance for an always-loaded file) without losing a rule; replay the same fixed tasks before and after (frozen checkout and tool list; score correct first action and acceptance separately, then median time, input tokens, retries) (needs owner wording) | pending | - | context budget + replay battery | `9.6.0 trim: wired block 21,208 -> 20,315 bytes, SOUL 6,766 -> 6,395, AIO 18,429 -> 17,637, CLAUDE.md 26,028 -> 24,945, Codex 23,419 -> 22,292; replay battery still pending` |

## Earlier decisions
Reasoning behind shipped choices (D6-D25, 9.0.0): `docs/archive/PLAN-decisions-through-9.4.md`; 8.71-8.74: `docs/archive/PLAN-decisions-8.71-8.74.md`. Read them before reopening one.

## Standing decisions from the 8.61.0 audit
- Published history is not rewritten without the owner's call (F03).
- 8.66.2 owner calls: F03 closed - history stays as-is, no rewrite or retag. F06 clean-machine proof deferred by the owner (no clean machine or credits); standing proof is the gate's product-delivery and installed-state tests plus CI. F02 closed by owner pick A (2026-12-12): canonical-only, no Superpowers plugin installed (no A/B run - no credits). F08 closed by owner pick A (2026-12-12): one model (`openrouter/auto`) on both delegation routes with the effort split execute medium / research high, aligned across starter config, migrator and docs in 8.66.3.
- F10 closed in 8.65.1 (`08d4e6bc`): output-style filled examples kept after measured API A/B (`6/6` vs `3/6` on the spec cell, no leakage either way); removed from active queue.
- "Model names only in quality assessments" means authorship credit. Routing tables, agent `model:` fields and tier docs name models as configuration and stay.
- Technical and code judgment stays with the frontier model on every surface (test-pinned); local specialists are never technical advisors.

## Risks
- The at-cause notices and the checklist rule change behaviour only in new chats; their effect on the app checklist is not measured yet (F01).
- `attribution_guard.py` strips any line matching the attribution pattern from a commit message, including a quoted example at the start of a line; a message that is nothing but a trailer becomes empty and git refuses that commit; a co-author whose whole name is a tool's product name ("Claude" with no address, "Gemini", "Claude Agent") reads as the tool; `git commit --no-verify` keeps such a line and the push check then refuses it.
