goal: live work only - completed rows leave the table at their release's evidence step (CHANGELOG + git are the archive); STATE.md holds current truth.

## Active request
None. Standing constraints: scope wording, personal settings and model choices change only on the owner's word; a companion repository is released only when its product files changed. 9.13.0 (2026-12-29) is the clean-up of the bundle, the forges and this PC; its rows leave with the release evidence.

## Decisions (9.5.0)
- D26: Claude tiers move to Opus 5.6 (top: planner/advisor/implementer; AA 65 at $4/$20) and Sonnet 5.6 (daily driver; AA 59 at $2/$10); Fable 5.2 (AA 62 at $8/$40) retired from the routing. Agents stay on family aliases, which resolve to 5.6 on Claude Code 2.1.354+; the doctor warns below 2.1.354.
- D27: A lower-tier spawn whose brief carries Opus work is a mis-route. The PreToolUse route hook warns (never blocks; regex signals over description+prompt), `agent_spawn_audit.py` reuses the same signals from logs, and the routing text states the rule; `verifier` gates anything and stays exempt.
- D28: Codex runs GPT-6.3 or newer only: every generated Codex agent TOML pins `gpt-6.3-astra` (fast and cheap; the older models are not good enough), agents exist for research/recon/noisy logs/fresh-context gates rather than cheaper tiers. When Codex lists another 6.3 or newer model, `TOOLS/codex_models.py` gives it the roles it fits; the main session and `verifier` stay on Astra.
- D29: C1 and F04 closed. C1: the workspace write rule stood three times in the always-loaded contract and now stands once (21,097 -> 20,605 bytes as installed). The bundle's `CLAUDE.md` is 91 lines, inside Claude Code's 200-line target and 40,000-character warning; further cuts would mean rewording rules. F04: all seven Claude role files carry the creative paragraph, the generated Codex, Grok and Antigravity files leave it out on purpose, and tests pin both. `TOOLS/refusal_probe.py` stays as an optional paid measurement.

## Implementation queue

(Live rows only: pending/active. Completed rows leave at their release's evidence step; CHANGELOG + git history are the archive.)
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T01 | Forges: the rest of the audit of 2026-12-29 (each forge has its findings in its own `lesson-inbox/`, file `20261229-180000-audit-open-findings-*.md`) | pending | - | each forge's gate | major and quick bugs shipped 2026-12-29 |
| T02 | Shared MCP bridge 2.0.0 (`Reverse-this/kit/forge_mcp.py`) into the twelve forges that ship 1.0.0 | pending | - | `python forge_mcp.py --check` in each | the lesson was closed with this promise |
| T03 | `PROJECT-MAP.md` for each forge (`uabs map init`, then the strict check) | pending | - | `uabs map check --root <forge> --strict` | 0 of 20 forges have one |
| T04 | Grok and Kimi: hide the long skill list with their own switch; Kimi gets the process skills once and helper agents | pending | - | `grok inspect --json`; a Kimi chat's context size | audit SK07, SK12 |
| T05 | Impeccable: compare upstream's shorter guides section by section | pending | - | one real design task with both | audit impeccable-hold-criterion |
| T06 | Owner decisions: codebase-memory in the offline ZIP (42% of it), old binaries in Git history (about 97% of the repo), the native-plugin route, which tool servers the Hermes `code` profile keeps (476 tools, 62 s to connect) | blocked (owner) | - | - | audit installer-tools-machine |

## Earlier decisions
Reasoning behind shipped choices (D6-D25, 9.0.0): `docs/archive/PLAN-decisions-through-9.4.md`; 8.71-8.74: `docs/archive/PLAN-decisions-8.71-8.74.md`. Read them before reopening one.

## Standing decisions from the 8.61.0 audit
- Published history is not rewritten without the owner's call (F03).
- 8.66.2 owner calls: F03 closed - history stays as-is (superseded 2026-12-22: the owner had private words removed from the history, tags moved with it). F06 clean-machine proof deferred by the owner (no clean machine or credits); standing proof is the gate's product-delivery and installed-state tests plus CI. F02 closed by owner pick A (2026-12-12): canonical-only, no Superpowers plugin installed (no A/B run - no credits). Shipped state follows it again since 9.9.2: Claude and Grok get copies only; Kimi keeps the plugin for its tool map (exception, 2026-12-24; `docs/TOOL-EVALUATIONS.md`). F08 closed by owner pick A (2026-12-12): one model (`openrouter/auto`) on both delegation routes with the effort split execute medium / research high, aligned across starter config, migrator and docs in 8.66.3. Superseded by the 2026-12-14 owner pick (`docs/HERMES-MODELS.md`): the starter then ran research on `deepseek/deepseek-v4.1-flash-1214` at high and execute on `openrouter/free` at medium; superseded again by the 2026-12-27 owner pick: every Hermes model role follows the profile main model (aux and delegation inherit, every MoA slot names the main model, MoA disabled).
- F10 closed in 8.65.1 (`08d4e6bc`): output-style filled examples kept after measured API A/B (`6/6` vs `3/6` on the spec cell, no leakage either way); removed from active queue.
- "Model names only in quality assessments" means authorship credit. Routing tables, agent `model:` fields and tier docs name models as configuration and stay.
- Technical and code judgment stays with the frontier model on every surface (test-pinned); local specialists are never technical advisors.

## Risks
- The at-cause notices and the checklist rule change behaviour only in new chats; their effect on the app checklist is not measured yet (F01).
- `attribution_guard.py` strips any line matching the attribution pattern from a commit message, including a quoted example at the start of a line; a message that is nothing but a trailer becomes empty and git refuses that commit; a co-author whose whole name is a tool's product name ("Claude" with no address, "Gemini", "Claude Agent") reads as the tool; `git commit --no-verify` keeps such a line and the push check then refuses it.
