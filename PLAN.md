goal: live work only - completed rows leave the table at their release's evidence step (CHANGELOG + git are the archive); STATE.md holds current truth.

## Active request
None. Standing constraints: scope wording, personal settings and model choices change only on the owner's word; a companion repository is released only when its product files changed.

## Decisions (9.5.0)
- D26: Claude tiers move to Opus 5.6 (top: planner/advisor/implementer; AA 65 at $4/$20) and Sonnet 5.6 (daily driver; AA 59 at $2/$10); Fable 5.2 (AA 62 at $8/$40) retired from the routing. Agents stay on family aliases, which resolve to 5.6 on Claude Code 2.1.354+; the doctor warns below 2.1.354.
- D27: A lower-tier spawn whose brief carries Opus work is a mis-route. The PreToolUse route hook warns (never blocks; regex signals over description+prompt), `agent_spawn_audit.py` reuses the same signals from logs, and the routing text states the rule; `verifier` gates anything and stays exempt.
- D28: Codex runs GPT-6.3 or newer only: every generated Codex agent TOML pins `gpt-6.3-astra` (fast and cheap; the older models are not good enough), agents exist for research/recon/noisy logs/fresh-context gates rather than cheaper tiers. When Codex lists another 6.3 or newer model, `TOOLS/codex_models.py` gives it the roles it fits; the main session and `verifier` stay on Astra.

## Implementation queue

(Live rows only: pending/active. Completed rows leave at their release's evidence step; CHANGELOG + git history are the archive.)
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| F04 | Creative-depth half of the specialist-role wording and the output probe battery (owner; left untouched by the 8.61.0 audit and by 8.62.0; the lesson inbox was empty at the 8.66.0 audit) | pending | - | `cmd:python TOOLS/refusal_probe.py --help` | `wording assessed 2026-12-13: Claude set carries the creative paragraph in all 7 (omitClaudeMd); provider set (12 generated files after v8.70.0) technical-only by pinned design, scope via AGENTS.md trees; harness SELFTEST PASS + dry-run enumerates cells, full battery pending Claude credits` |
| C1 | Shorten the always-loaded contract (~24.7 KB wired, above current guidance for an always-loaded file) without losing a rule; replay the same fixed tasks before and after (frozen checkout and tool list; score correct first action and acceptance separately, then median time, input tokens, retries) (needs owner wording) | pending | - | context budget + replay battery | `9.6.0 trim: wired block 21,208 -> 20,315 bytes, SOUL 6,766 -> 6,395, AIO 18,429 -> 17,637, CLAUDE.md 26,028 -> 24,945, Codex 23,419 -> 22,292; replay battery still pending` |
| W1 | Rare inputs of the Grok and Codex config writer, in one change: a multi-line string whose closing line starts with `#`, as last row of a Grok server's tool table, is cut (new in 9.9.1, the file no longer loads; a `.bak` is kept); a package name in a comment behind a row still removes that server; Grok copies a comment between two tool tables at each version change; per-tool limits as a sub-table and approvals as an inline table are dropped. In the push check: cmd's `if` read as a condition | pending | - | `cmd:powershell -File TESTS/Test-McpUserState.ps1` | Found by the check of `877e5b68`; none is an everyday input, all but the first are older than 9.9.1 |

## Earlier decisions
Reasoning behind shipped choices (D6-D25, 9.0.0): `docs/archive/PLAN-decisions-through-9.4.md`; 8.71-8.74: `docs/archive/PLAN-decisions-8.71-8.74.md`. Read them before reopening one.

## Standing decisions from the 8.61.0 audit
- Published history is not rewritten without the owner's call (F03).
- 8.66.2 owner calls: F03 closed - history stays as-is (superseded 2026-12-22: the owner had private words removed from the history, tags moved with it). F06 clean-machine proof deferred by the owner (no clean machine or credits); standing proof is the gate's product-delivery and installed-state tests plus CI. F02 closed by owner pick A (2026-12-12): canonical-only, no Superpowers plugin installed (no A/B run - no credits). Shipped state differs since: the Claude and Grok starters enable the Superpowers plugin and `TOOLS/sync_plugin_skills.py` mirrors `_CANONICAL-SKILLS` into its skills folder (`docs/TOOL-EVALUATIONS.md`, 2026-12-22); no owner pick changing F02 is recorded. F08 closed by owner pick A (2026-12-12): one model (`openrouter/auto`) on both delegation routes with the effort split execute medium / research high, aligned across starter config, migrator and docs in 8.66.3. Superseded by the 2026-12-14 owner pick (`docs/HERMES-MODELS.md`): the starter now runs research on `deepseek/deepseek-v4.1-flash-1214` at high and execute on `openrouter/free` at medium.
- F10 closed in 8.65.1 (`08d4e6bc`): output-style filled examples kept after measured API A/B (`6/6` vs `3/6` on the spec cell, no leakage either way); removed from active queue.
- "Model names only in quality assessments" means authorship credit. Routing tables, agent `model:` fields and tier docs name models as configuration and stay.
- Technical and code judgment stays with the frontier model on every surface (test-pinned); local specialists are never technical advisors.

## Risks
- The at-cause notices and the checklist rule change behaviour only in new chats; their effect on the app checklist is not measured yet (F01).
- `attribution_guard.py` strips any line matching the attribution pattern from a commit message, including a quoted example at the start of a line; a message that is nothing but a trailer becomes empty and git refuses that commit; a co-author whose whole name is a tool's product name ("Claude" with no address, "Gemini", "Claude Agent") reads as the tool; `git commit --no-verify` keeps such a line and the push check then refuses it.
