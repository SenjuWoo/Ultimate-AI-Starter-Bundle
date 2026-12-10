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
| A01 | Slice 1 - sync and install health: interpreter lookups by bare name (installer attribution and Hermes-approval steps, doctor, verify scripts) use the probed interpreter; doctor parses under PowerShell 7; pinned lint; `TOOLS/sync_proof.py` (source = installed = remote, one verdict) | complete | - | `cmd:python TOOLS/release_gate.py --json` | `cmd:python TOOLS/release_gate.py --json @ 5442b0d5 exit=0` (52 checks) |
| A05 | Slice 4 - attribution: git-level guard (`.githooks/commit-msg` strips, `.githooks/pre-push` refuses, `attribution_guard.py --install <repo>`), tool gate reads message files and session links, tracked `.claude/settings.json` (repo + template), one model-name rule, tests | complete | A01 | `cmd:python TESTS/test_ai_attribution.py` | `cmd:python TOOLS/release_gate.py --json @ 77c9e0fc exit=0` (52 checks) |
| A06 | Slice 5 - tracking: release and path findings reported by PostToolUse at the commit or shell write that caused them (Stop gates stay the backstop); contract live-progress rule covers the host checklist; one escalation rule in the team block; ADR-0010 with the host-side remainder | complete | A01 | `cmd:python TOOLS/hooks/eol_guard.py --selftest` | `cmd:python TOOLS/release_gate.py --json @ ba463b14 exit=0` (52 checks) |
| A02 | Slices 2-3 - code health, context cost, technical roles: instruction-size limits stated as read from each tool (Codex 32 KiB bytes checked in bytes), Hermes context-file cap check in the doctor + `local-model-ops`, guide/setting drift (`skillListingBudgetFraction`), STATE history and stale decisions trimmed, technical-role wording pinned by test | complete | A06 | `cmd:python TOOLS/release_gate.py --json` | `cmd:python TOOLS/release_gate.py --json @ 56fee1ac exit=0` (PASS, 52 checks); `cmd:python TESTS/test_audit_regressions.py @ 56fee1ac exit=0` |
| A07 | Slice 6 - change review v8.60.0..8.60.1 + installed state: verdict per change in `docs/TOOL-EVALUATIONS.md`; two undocumented changes recorded in the next CHANGELOG entry | complete | A01 | `file:docs/TOOL-EVALUATIONS.md` | `file:docs/TOOL-EVALUATIONS.md @ 56fee1ac` (section 2026-12-10: every change since 8.60.0 kept, nothing reverted); `cmd:python TOOLS/release_gate.py --json @ 56fee1ac exit=0` (PASS, 52 checks) |
| A08 | Slice 7 - forge handoffs: lesson per forge only where its source wording must change | complete | A02 | `cmd:python TOOLS/lesson.py --help` | `cmd:python TOOLS/lesson.py --help @ 56fee1ac exit=0`; no handoff written: both forges' server instructions already keep technical judgment with the frontier model (read 2026-12-10); the creative-depth half is the owner's (E3) |
| A09 | Release prep: version call from the diff, CHANGELOG, QUALITY, STATE, MANIFEST, full gate, install from tree, doctor, sync proof, verifier pass; stop and report slice list + diffstat before the push | active | A01-A08 | `cmd:python TOOLS/release_gate.py --json` | `cmd:python TOOLS/release_gate.py --json @ ec262801 exit=0` (PASS, 52 checks); install from the tree INSTALL COMPLETE (v8.61.0), doctor PASS 0 errors, `verify_manifest` 0 missing 0 mismatch, `sync_proof` PASS; verifier pass 1 FAIL (7 defects) and pass 2 FAIL (3 defects) fixed in `61ab1aa9` and `ec262801`, then checked by the main session with 180 break cases; push, CI and Release results are added at the evidence step |

## Audit baseline (measured 2026-12-10 on dc108e91)
- Gate PASS 52 checks, 55 steps run, 108.8 s wall. Doctor PASS 41 s. Installed 8.60.1 = `VERSION.txt` = remote tag (`e34b2beb`); `main` = `origin/main`.
- Inbox 0 issues / 0 PRs; alerts 0/0/0. Tracked files 2347; first-party code: TOOLS 1987 KB, TESTS 1516 KB, installer 212 KB.
- ruff F (TOOLS, TESTS, .github): 6 unused variables, 2 unused imports.
- Claude Code logs, last 14 days: first-request context median main 103k tokens, general-purpose 70k, implementer 51k, verifier 28k, researcher 22k, runner 12k, Explore 6k; 46 advisor calls at ~205k uncached tokens each (26 from subagents).
- Installed instruction files: Claude 31,755 bytes, Codex and Grok 27,821, Hermes 24,758. Limits read from each tool: `docs/TOOL-EVALUATIONS.md` (2026-12-10).
- History: 158 commits reachable from the published tags carry an AI co-author trailer (`git log --tags --grep`, re-counted after the verifier disputed an earlier 162): 17 on `main`, newest 2026-10-29 (`8be8d954`), and 141 only under older release tags. None since. PRs #17-#25 and release v8.58.0 notes carry an AI footer. No owner forge repo has one since 2026-11-20 (24 repos scanned).

## Audit decisions
- E1: 8.60.1 was unfinished at session start (Release workflow running, no evidence commit). Finished first: Release 48473560904 green, assets 9/9 with API digests equal to SHA256SUMS, evidence commit `dc108e91` pushed.
- E2: Published history is not rewritten. The 158 trailered commits (17 on `main`, 141 only under older tags) and the `claude` entry in GitHub's contributor list stay; removing them needs a force-push over every tag (operator decision, not taken here).
- E3: The creative-scope paragraphs and the output probe battery are out of this audit's edits: those sections stay byte-identical, so the wired-prefix pin changes only for technical lines. The role slice covers the technical-role wording only; the creative-depth half of the role wording is left for the operator.
- E4: "Model names only in quality assessments" is read as authorship credit. Routing tables, agent `model:` fields and tier docs name models as configuration and stay.
- E5: Audit slices after `dc108e91` stayed local until the operator authorized the push (2026-12-10, after two verifier passes and their fixes).
- E6: Wired contract lines changed by this audit (all technical): trailer-control line, model-name line, live-progress line, "Keep current" line; team block lost the older of two escalation rules. Each is listed in the 8.61.0 CHANGELOG entry.

## Risks
- The at-cause notices and the checklist rule change behaviour only in new chats; their effect on the app checklist is not measured yet.
- `attribution_guard.py` strips any line matching the attribution pattern from a commit message, including a quoted example at the start of a line; a message that is nothing but a trailer becomes empty and git refuses that commit; a co-author whose whole name is a tool's product name ("Claude" with no address, "Gemini", "Claude Agent") reads as the tool; `git commit --no-verify` keeps such a line and the push check then refuses it.

## Not run here
- A fresh chat exercising the two-strike rule and the at-cause notices: NOT RUN.
- Fresh-machine install and uninstall: NOT RUN (no clean VM).
- Output probe battery: NOT RUN (E3).
