# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.59.0
Commit: 5ecb85c66c2ad55c3507846ea474483576683623
Date: 2026-12-09
Assessor: the 8.59.0 audit session (gate PASS 51 checks, contracts 199/199, eol_guard selftest + live Write-tool restore in a Claude Code session, DEFAULT install COMPLETE + doctor PASS) on top of the 8.58.0 maintainer session plus the final-audit session that shipped 8.58.1, from runs in those sessions: release gate PASS 54/54 in 220 s on the candidate tree, contracts 199/199, GitHub verdict regression 22 cases, hook selftests (pre_tool, completeness, assumption, ponytail, router, hermes_approvals, claude_settings_defaults), full install (Skyrim Forge Python update blocked by open apps, rerun -NoToolUpdates reached the doctor), skills-only resyncs, installed-state doctor PASS, live Hermes `hooks doctor`; audit train: merged-tree gate PASS 51 checks (54 run) with explicit shared-runtime python, full install INSTALL COMPLETE v8.58.1 + doctor PASS pre-strip, blocker strip, exact-SHA CI/CodeQL/Release/alerts read-backs on 8959a862.
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 3 | cmd: gate PASS 54/54 (220 s); run: attribution guard denies an AI trailer in commit text, blocks a push with an unpushed trailer, `--strip-head` cleans it, human co-authors pass; live `attribution` settings written and the host's commit reminder flipped to "do not add" in this session; Hermes approvals refreshed 10, `hermes hooks doctor` "All shell hooks look healthy"; doctor PASS; 8.59.0: PostToolUse eol_guard wired for Claude and Grok, a live Write over a committed CRLF file came back CRLF with a one-line note, uninstall removes it (provider hook scope gate) |
| Output quality (do the rules make agents work better) | 3 | compare: specialist scope, two-pass critique and one-way finality written into skill, SOUL, routing and team block; cache rule from documented prices (read 0.1x vs write 1.25x/2x); fresh-chat behaviour still unmeasured |
| Robustness (bad input, crashes, other apps) | 3 | run: stop gates fire once per finding and only for work newer than the session (temp-repo run: block, then silent); broken secondary Hermes profile skipped with a warning (fake-config run); skipped non-required check no longer fails a CI wait (new regression case); install still blocked by open apps holding the forge shared Python |
| Code and data health | 3 | seen: SOUL/AIO same-label drift found and fixed (OPERATOR AUTHORITY two vs four attempts), installed CLAUDE.md duplicate paragraphs removed by the case-insensitive assembly dedupe; config backups now one rolling copy; 8.59.0: garbled repeated SOUL fragment removed, AIO audience paragraph aligned so assembly drops the copy, agent-team build/orchestrate contradiction resolved, mixed-to-uniform EOL cleanups no longer flagged as regressions |
| Install, docs and packaging | 3 | run: installed-state doctor 342 s -> 40 s with the owner-doctor cache; full install still long (provider rewiring, forge installers) and failed once on a locked shared Python |
| Evidence (claims backed by runs) | 3 | cmd: gate PASS 54/54, contracts 199/199, verdict regression 22 cases; run: doctor PASS twice (342 s, 40 s); CI 12/12 on a61733c6, Release assets 9/9 with Core sha256 OK, alerts 0/0/0 (code quality unavailable); audit train: gate PASS 51 checks (54 run) on the merged 8.58.1 tree, CI 48216769957 + CodeQL 48216769672 + Release 48217351071 green on 8959a862, assets 9/9, alerts 0/0/0; 8.58.3 train: gate PASS 51 checks, DEFAULT install (no -NoToolUpdates) INSTALL COMPLETE + doctor PASS with the Python patch update DEFERRED (venv verified), CI 48227859661 + CodeQL 48227859209 + Release 48228382557 green on 02c4e5ca, assets 9/9, alerts 0/0/0; 8.58.4 train: calm-language rewrite of loud instruction paragraphs (no rule change), gate PASS 51 checks, DEFAULT install COMPLETE + doctor PASS, CI 48249033387 + CodeQL 48249033356 + Release 48249676870 green on b362553f, assets 9/9, alerts 0/0/0; 8.58.5 train: wired instructions compressed under Claude's 32,768-char cap (installed CLAUDE.md measured 31,087 pre-strip / 30,903 post-strip vs 47,466 before; length-budget contract needle), gate PASS 51 checks, DEFAULT install COMPLETE + doctor PASS pre-strip, strip 94 files, CI 48255162198 + CodeQL 48255161586 + Release 48255778706 green on db5261d1, assets 9/9, alerts 0/0/0; 8.58.7 train (8.58.6 routing folded in unreleased): specialist tools on quality triggers + standard fictional-context sheet header, gate PASS 51 checks, DEFAULT install COMPLETE + doctor PASS, strip 94 files (installed CLAUDE.md 30,949 chars), CI 48272524875 + CodeQL 48272525061 + Release 48273180462 green on 70a5ccaf, assets 9/9, alerts 0/0/0; 8.58.9 train (8.58.8 folded in unreleased): character-sheet documentation updates, gate PASS 51 checks, DEFAULT install COMPLETE + doctor PASS, strip 94 files, installed skill copies read back in Claude/Hermes/Antigravity, CI 48281520576 + CodeQL 48281521582 + Release 48282150010 green on f799cd0c, assets 9/9, alerts 0/0/0; 8.59.0 train: gate PASS 51 checks, contracts 199/199, eol_guard selftest incl. 8.3 short-path repro, live Write restore, DEFAULT install COMPLETE + doctor PASS, first push failed CI (short TEMP path) and was fixed, CI 48375099963 + CodeQL 48375100498 + Release 48376051615 green on 5ecb85c6, assets 9/9, Core sha256 OK, alerts 0/0/0 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Full install takes many minutes on this machine (forge installers, provider rewiring) and aborts when open AI apps hold the forge shared Python (3.14.10 -> 3.14.11 still deferred).
- Line-ending restore runs only where hooks run (Claude Code, Grok); Codex, Kimi and Hermes rely on the contract line and the pre-commit check.
- Routing, specialist and cache rules are text; whether models follow them in fresh chats is unmeasured.
- Installed CLAUDE.md is still about 47 KB; the private overlay adds on top.

## Not checked
- Hermes pre_verify delivery timing in a live Hermes chat (the stale source was fixed at its cause: approvals and session-scoped stop findings).
- A Claude Code commit in a fresh session with the new settings (the in-session reminder flip is the evidence).
- Fresh-machine install and uninstall (no clean VM).

## Next to raise the score
- Close the AI apps and run one full install to apply the shared-Python update; time each installer step and cut the slowest.
- Measure specialist routing in real sessions (spawn audit, transcript scan).
