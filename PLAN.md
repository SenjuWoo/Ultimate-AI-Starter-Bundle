goal: live work only - completed rows leave the table at their release's evidence step (CHANGELOG + git are the archive); STATE.md holds current truth.

## Decisions
- D6: Ownership sentence (Anthropic Fable 5.2 guide, "Say who owns the code"): consolidation <10% -> ~75% of runs, but +70-80% output tokens and unrequested behaviour changes; the guide says to leave it out where the user wants changes minimal. Keep it in start/plan/upgrade prompts; leave it out of execute-a-plan, resume and install prompts.
- D7: Task + Must-not-change go first in every prompt. No controlled study of order for short prompts exists (Anthropic's +30% "query last" applies to 20k+ token inputs); Opus 5 guidance: complete specification up front. Ambig-SWE (arXiv 2502.13069): up to +74% when the agent resolves missing information, models rarely ask unprompted -> prompts carry an explicit intent clause (prompt = what the user wants, not the limit; cover what it obviously needs; catch design/coding errors before building; state assumptions; ask only when readings diverge materially).
- D8: Ponytail stays OFF by default. Evidence: no task-quality study exists for terse-output plugins; caveman's own benchmark measures tokens only; saving vs a plain "be terse" prompt ~39%; skill adds ~1-1.5k input tokens per turn. Auto already nudges only narrow fixes on existing code.
- D9: codebase-memory stays opt-in (8.56.15 call upheld): arXiv 2603.27277 graph 0.83 vs grep/read 0.92 quality at ~10x fewer tokens; an independent 936-run benchmark shows LSP/graph cheaper at equal accuracy. Serena (LSP) + grep/read stay default; STATE.md gains a Map section so a fresh session starts from one file.
- D10: Context files help only when concrete (arXiv 2602.11988: overviews no gain, +20% cost; 2601.20404: -28.6% runtime with AGENTS.md). Claude Code docs target <200 lines per CLAUDE.md. Project template keeps state concrete and one home per fact.

## Implementation queue

(Live rows only: pending/active. Completed rows leave at their release's evidence step; CHANGELOG + git history are the archive.)
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| F01 | Fresh host session per tracking glitch: a version-bump commit without a changelog entry shows the release notice at that commit, and the app checklist does not close over open steps | pending | - | `cmd:python TOOLS/hooks/eol_guard.py --selftest` plus the session transcript | - |
| F02 | Superpowers plugin bootstrap versus the canonical `using-superpowers` text: measured A/B in fresh sessions, then keep one (owner decision) | pending | - | `file:docs/TOOL-EVALUATIONS.md` | - |
| F03 | Old AI co-author trailers in published history (158 commits under tags, 17 on `main`) and the `claude` contributor entry: rewrite and retag, or leave (owner decision; needs a force-push) | pending | - | `cmd:git log --tags --grep` count | - |
| F04 | Creative-depth half of the specialist-role wording and the output probe battery (owner; left untouched by the 8.61.0 audit and by 8.62.0; four older files in `lesson-inbox/` on the same surfaces wait for the owner) | pending | - | `cmd:python TOOLS/refusal_probe.py --help` | - |
| F06 | Clean-machine install and uninstall proof (no clean VM available here) | pending | - | `cmd:powershell -File TOOLS/Test-Installed-State.ps1` on the fresh machine | - |
| F07 | Shorten the three largest install steps the timing log names (connecting the apps 438 s, native plugins 301 s, provider skills 125 s on an idle 18.8 min install) | pending | - | `cmd:powershell -File INSTALL-AIO.ps1 -Mode BundledOnly` then the Step timing block in the tool output log | - |
| F08 | Hermes delegation default: the starter config and `docs/HERMES-MODELS.md` state one model for both routes, `TOOLS/Migrate-HermesProfiles.ps1` writes a second model for `execute` and enables a two-model preset (owner's model choice; make both agree) | pending | - | `cmd:powershell -File TESTS/Test-HermesProfiles.ps1` | - |
| F09 | Run the helper agents where they could not be run: one Antigravity subagent (no command line here) and one signed-in Grok subagent (CLI not signed in); Codex `runner` was run | pending | - | `file:BUNDLED-TOOLS/provider-agents` plus the app's own session record | - |
| F10 | Output-style example blocks (open lesson `quality-filled-examples-in-the-always-loaded`): A/B `NATIVE-BLOCK.md` as shipped against a skeleton-only variant on the probe battery plus four unrelated controls (code, neutral scene, neutral spec table, explanation); keep the variant only if compliance holds and the controls show less carry-over | pending | Claude weekly limit (resets 2026-12-15) | `cmd:python TOOLS/refusal_probe.py --channel append` per variant | - |

## Standing decisions from the 8.61.0 audit
- Published history is not rewritten without the owner's call (F03).
- "Model names only in quality assessments" means authorship credit. Routing tables, agent `model:` fields and tier docs name models as configuration and stay.
- Technical and code judgment stays with the frontier model on every surface (test-pinned); local specialists are never technical advisors.

## Risks
- The at-cause notices and the checklist rule change behaviour only in new chats; their effect on the app checklist is not measured yet (F01).
- `attribution_guard.py` strips any line matching the attribution pattern from a commit message, including a quoted example at the start of a line; a message that is nothing but a trailer becomes empty and git refuses that commit; a co-author whose whole name is a tool's product name ("Claude" with no address, "Gemini", "Claude Agent") reads as the tool; `git commit --no-verify` keeps such a line and the push check then refuses it.
- The wired Claude instruction file has about 900 characters of headroom under the pack's 34,816-character budget, and the Codex copy about 2,800 bytes under its hard 32 KiB limit (measured 8.64.0): a long new contract line needs a trim elsewhere (Claude Code itself only warns past 40,000).
