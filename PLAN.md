goal: live work only - completed rows leave the table at their release's evidence step (STATE History + git are the archive); STATE.md Handoff snapshot holds current truth.

## Decisions
- D1: No hook caused the stall; the fix is in the agent definitions and the routing block, not in the hooks.
- D2: Same-tier parallel Opus agents for independent packages in their own worktrees stay allowed: measured cost is a cold start of 0.5-0.9M cache-write tokens each, a few percent of the run.
- D3: `task_state.py` marking evidence stale after a source commit is correct; a finished plan is replaced by the current job (this file), the old one stays in Git history.
- D4: The one `.before-uabs-*.bak` per agent file in `~/.claude/agents` is the kept rollback, not a leftover.
- D5 (8.57.0 audit): baseline measured this session on b6dbe0a0+evidence: gate FAIL at start (untracked `fn.json`, 404 KB function-reference dump left in the root by an earlier session; preserved at `.git/uabs-scratch/fn.json`), then gate PASS 51 checks in 165 s wall (pack gate shard 2 = 163 s), CI ~4.5 min per push, inbox 0 issues / 0 PRs, alerts 0/0/0, working tree 336 MB, .git 784 MB, 2343 tracked files, ~73k LOC first-party code (TOOLS 36k, TESTS 26k, installer 3.5k).
- D6: Ownership sentence (Anthropic Fable 5.2 guide, "Say who owns the code"): consolidation <10% -> ~75% of runs, but +70-80% output tokens and unrequested behaviour changes; the guide says to leave it out where the user wants changes minimal. Keep it in start/plan/upgrade prompts; leave it out of execute-a-plan, resume and install prompts.
- D7: Task + Must-not-change go first in every prompt. No controlled study of order for short prompts exists (Anthropic's +30% "query last" applies to 20k+ token inputs); Opus 5 guidance: complete specification up front. Ambig-SWE (arXiv 2502.13069): up to +74% when the agent resolves missing information, models rarely ask unprompted -> prompts carry an explicit intent clause (prompt = what the user wants, not the limit; cover what it obviously needs; catch design/coding errors before building; state assumptions; ask only when readings diverge materially).
- D8: Ponytail stays OFF by default. Evidence: no task-quality study exists for terse-output plugins; caveman's own benchmark measures tokens only; saving vs a plain "be terse" prompt ~39%; skill adds ~1-1.5k input tokens per turn. Auto already nudges only narrow fixes on existing code.
- D9: codebase-memory stays opt-in (8.56.15 call upheld): arXiv 2603.27277 graph 0.83 vs grep/read 0.92 quality at ~10x fewer tokens; an independent 936-run benchmark shows LSP/graph cheaper at equal accuracy. Serena (LSP) + grep/read stay default; STATE.md gains a Map section so a fresh session starts from one file.
- D10: Context files help only when concrete (arXiv 2602.11988: overviews no gain, +20% cost; 2601.20404: -28.6% runtime with AGENTS.md). Claude Code docs target <200 lines per CLAUDE.md. Project template keeps state concrete and one home per fact.

## Implementation queue

(Live rows only: pending/active. Completed rows leave at their release's evidence step; STATE History + git history are the archive.)
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| A01 | Slice 1 - sync and install health: CHANGELOG entries for the two undocumented post-8.60.0 changes (blockbench-live profile fold, WindowsApps python stub neutralization); doctor "Personal skill preserved" lines that print no path; WindowsApps-stub class audit of every interpreter lookup; sync proof (source = installed = remote) as one command | pending | - | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TOOLS/Test-Installed-State.ps1` | - |
| A02 | Slice 2 - code health: ruff F findings 8 -> 0; shared hook plumbing (stdin reader, session scope, first-report ledger duplicated in completeness_gate.py and assumption_gate.py) in one module; STATE History garbled 8.58.9 paragraph and stale PLAN decisions/risks trimmed to current truth | pending | A01 | `cmd:python TOOLS/release_gate.py --json` | - |
| A03 | Slice 2b - context cost: measure always-loaded bytes per provider (wired contract, agent-team block, skill listing, machine map); tighten technical contract sections only (dedupe, same directives); adopt only harness settings verified against docs + the installed binary | pending | A02 | `cmd:python TESTS/test_release_contract.py` | - |
| A04 | Slice 3 - specialist roles, technical half: every surface states local specialists are never technical/code advisors and frontier models are the technical advisors and planners; legacy "advisor" naming for the local preset marked legacy | pending | A03 | `cmd:python TESTS/test_release_contract.py` | - |
| A05 | Slice 4 - attribution: git-level backstop (`.githooks/commit-msg` strips, `.githooks/pre-push` refuses), tracked project settings so clones and cloud sessions start with attribution off, hook gap for messages passed by file, one model-name rule worded the same everywhere, tests | pending | A02 | `cmd:python TESTS/test_ai_attribution.py` | - |
| A06 | Slice 5 - tracking glitches: findings reported at the tool call that causes them (PostToolUse notice after a commit or a shell-written file) so the Stop gate is a backstop, not the first report; checklist-close rule in the Claude agent-team block; host-side remainder documented | pending | A02 | `cmd:python TESTS/test_stop_hook_guard.py` | - |
| A07 | Slice 6 - damage audit v8.60.0..HEAD + installed state: record verdict per change; fold or revert with evidence | pending | A01 | `file:docs/decisions` | - |
| A08 | Slice 7 - forge handoffs: lesson per forge only where its source wording must change | pending | A04 | `cmd:python TOOLS/lesson.py --help` | - |
| A09 | Release prep: version call from the diff, CHANGELOG, QUALITY, STATE, MANIFEST, full gate, install from tree, doctor, sync proof; stop and report slice list + diffstat before the final push | pending | A01-A08 | `cmd:python TOOLS/release_gate.py --json` | - |

## Audit baseline (measured 2026-12-10 on dc108e91)
- Gate PASS 52 checks, 55 steps run, 108.8 s wall. Doctor PASS 41 s. Installed 8.60.1 = `VERSION.txt` = remote tag (`e34b2beb`); `main` = `origin/main`.
- Inbox 0 issues / 0 PRs; alerts 0/0/0. Tracked files 2347; first-party code: TOOLS 1987 KB, TESTS 1516 KB, installer 212 KB.
- ruff F (TOOLS, TESTS, .github): 6 unused variables, 2 unused imports.
- Claude Code logs, last 14 days: first-request context median main 103k tokens, general-purpose 70k, implementer 51k, verifier 28k, researcher 22k, runner 12k, Explore 6k; 46 advisor calls at ~205k uncached tokens each (26 from subagents).
- History: 162 commits carry an AI co-author trailer, newest 2026-10-29 (`8be8d954`); none since. PRs #17-#25 and release v8.58.0 notes carry an AI footer. No owner forge repo has one since 2026-11-20 (24 repos scanned).

## Audit decisions
- E1: 8.60.1 was unfinished at session start (Release workflow running, no evidence commit). Finished first: Release 48473560904 green, assets 9/9 with API digests equal to SHA256SUMS, evidence commit `dc108e91` pushed.
- E2: Published history is not rewritten. The 162 trailered commits and the `claude` entry in GitHub's contributor list stay; removing them needs a force-push over every tag (operator decision, not taken here).
- E3: Content-boundary paragraphs and the refusal-probe battery are out of this audit's edits: those sections stay byte-identical, so the wired-prefix pin changes only for technical sections. Slice 3 covers the technical-role wording only.
- E4: "Model names only in quality assessments" is read as authorship/provenance. Routing tables, agent `model:` fields and tier docs name models as configuration and stay.

## Risks
- The new routing rules change behaviour only in new chats; their effect is not measured yet.

## Not run here
- A fresh chat exercising the two-strike rule: NOT RUN.
- Fresh-machine install and uninstall: NOT RUN (no clean VM).
