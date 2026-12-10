# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.61.0
Commit: 56fee1ac8c3cd809ebd738d5e676f5cf4d12a591
Date: 2026-12-10
Assessor: Fable 5.2 in the Claude Code desktop app (high effort), full-pack audit session. Ran in this session: release gate PASS (52 checks) on each of the five audit trees (5442b0d5, 77c9e0fc, ba463b14, 56fee1ac and the release-prep tree); contracts 200/200; regression suite 62 tests; `test_ai_attribution.py`; `attribution_guard.py --selftest` (a real commit loses its trailer through the hook, a `--no-verify` commit is named by the push check); `eol_guard.py --selftest` (a version-bump commit is reported by its own tool call, once; a bad drive path after a shell write likewise); install from the tree ended INSTALL COMPLETE (v8.61.0) in offline mode (35 min with Hermes open and the machine under load); doctor PASS with 0 errors (two warnings: local vision server not started, an optional helper off); `sync_proof.py` (installed version equals VERSION.txt, 16 installed hook and tool files byte-equal to source, doctor PASS; equality with the remote waits for the push); alerts 0/0/0 read 2026-12-10. The gate caught four defects during the audit, all fixed at cause before the slice was committed (a test leaking a PowerShell module cache into the tree, a pending-poll case with no margin on a loaded machine, a refused directory move in the Go SDK rollback, a stale index). Not run by this assessor: the refusal-probe batteries (figures below marked "carried" come from the 8.60.0 assessor, the Aftermath session hosted in Hermes; the surfaces they measured are byte-identical in 8.61.0 - the wired pin moved for four technical lines only); fresh host sessions; a clean-machine install. 8.60.1 train finished first: CI 48472831312 + CodeQL 48472831297 + Release 48473560904 green on e34b2beb, assets 9/9 with API digests equal to SHA256SUMS.
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 3 | cmd: gate PASS 52 checks on five trees (109 s idle, about 240 s under load); run: install from the tree ended INSTALL COMPLETE (v8.61.0) in offline mode (35 min with Hermes open and the machine under load), doctor PASS with 0 errors (two warnings: local vision server not started, an optional helper off); the armed commit-msg hook ran on every audit commit and the pre-commit checks passed each time; installer attribution and Hermes-approval steps no longer skip when `python` is the Store stub (test fails on any bare lookup). seen: the at-cause release notice arrived in this session right after the tool call, once - and on a command that only mentioned the word, so the trigger was narrowed to git's own commit subcommand and pinned by a test. Gaps: full install still takes many minutes; the at-cause notices have not been watched in a fresh host session. |
| Output quality (do the rules make agents work better) | 4 | run: carried from the 8.60.0 assessor, not re-run in this session - fresh headless chats 147/147 top score on the 8.60 install (probe batteries 37/85/147 cells, image cells 9/10 bare). 8.61.0 changes four technical contract lines and no creative-path text. Unmeasured in 8.61.0: whether the host-checklist rule and at-cause notices change agent behaviour in real sessions. |
| Robustness (bad input, crashes, other apps) | 3 | run: attribution guard fails open on any error and never blocks a commit; pre-push blocks only on a positive match; Go SDK rollback retries a locked move and names the intact backup; doctor warns when Hermes would cut the middle out of `SOUL.md` (limit read from the installed Hermes source). Gaps: fresh-machine install/uninstall untested (no clean VM); the guard strips any message line matching the pattern, including a quoted example at line start, and a message that is only a trailer ends up empty (git refuses it); credit trailers are matched by the tool's own name or address after the verifier showed the first pattern stripped people named Devin, Jules or Cursor (cases pinned in the selftest); Codex creative parity unmeasured. |
| Code and data health | 3 | seen: lint (ruff E9,F) clean and pinned; no shipped script looks the interpreter up or calls it by bare name (the test covers both forms); instruction-size limits corrected to what each tool does (Codex 32 KiB bytes checked in bytes; wired union 22,686 chars / 22,770 bytes; installed Claude file 31,755, Codex 27,821, Hermes 24,758); one tool list for attribution in hook and stripper; one escalation rule in the team block; change review of v8.60.0..8.60.1 found nothing to revert. Gaps: the Claude file has 2 characters of headroom under the pack's own budget, so every new contract line needs a trim elsewhere; superpowers plugin bootstrap still injects upstream text over the canonical skill (owner decision pending). |
| Install, docs and packaging | 3 | run: install from the tree ended INSTALL COMPLETE (v8.61.0) in offline mode (35 min with Hermes open and the machine under load); guide gained two troubleshooting entries and matches the shipped skill-listing budget; ADR-0010 and a dated evaluation section record the audit's decisions and measured limits; MANIFEST verified 2,343 files. Gaps: install duration; a fresh clone must run the installer or `Install-GitHooks.ps1` once to arm the git hooks (hooks do not travel with a clone). |
| Evidence (claims backed by runs) | 3 | cmd: gate PASS x5 trees with the JSON verdict read each time; every failed gate run diagnosed from its log before a fix; limits quoted from the tool's own source or binary (Codex and Kimi via a research agent reading upstream source through a summarising fetch - wording may differ slightly from the files); 158 trailered commits under the published tags (17 on `main`) counted by `git log --grep`. seen: an independent verifier pass over the audit range returned FAIL with seven defects (a credit pattern that stripped human co-authors, one remaining bare interpreter call, a rollback path that could hide the backup location, `--strip-head` absorbing staged files, an over-wide commit trigger, two wrong counts in this record); each was fixed at cause with a case that fails on the old code. Gaps: CI has not run on any audit commit (nothing pushed before review); the fixes were re-checked by their author plus a second focused verifier pass, recorded in PLAN row A09. |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.


## Weakest points
- Full install takes many minutes (forge installers, provider rewiring); a foreground tool timeout can kill it mid-wiring (rerun is idempotent).
- The new behaviour rules (host checklist, at-cause notices) are proven at the hook level only; no fresh host session has shown the checklist glitch gone, and what the app draws stays the app's.
- Published history keeps 158 old AI co-author trailers (17 on `main`, 141 only under older release tags) and the `claude` contributor entry; removing them needs a force-push over every tag (owner decision).
- Superpowers plugin's session-start bootstrap overrides the canonical `using-superpowers` text in Claude sessions (decision pending).
- Contract size budget has almost no headroom for the Claude file.

## Not checked
- Refusal-probe batteries and the explicit-depth half of the specialist-role wording (left to the owner; PLAN E3).
- Codex/Grok/Kimi/Antigravity creative-path probe cells; Kimi Code's instruction-file limit (the Kimi CLI source read has a 32 KiB project-file cap and no user-level file, which may not be the same product).
- Hermes-Vision server live behaviour; Hermes profiles whose window comes from model metadata at run time (the doctor checks pinned windows only).
- Fresh-machine install and uninstall (no clean VM); fresh host chat exercising the two-strike rule and the at-cause notices.

## Next to raise the score
- After the push: CI + CodeQL on the exact SHA, Release workflow, asset digests, alerts.
- One fresh Claude desktop session per glitch: a version-bump commit without a changelog entry should show the notice at the commit, and the checklist should not close over open steps.
- Decide plugin-vs-canonical for the superpowers bootstrap with a measured A/B; decide whether to raise the Claude budget toward the 40,000-character warning line or keep trimming.
