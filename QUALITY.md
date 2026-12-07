# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.56.24
Commit: 78f3777810db
Date: 2026-12-07
Assessor: the session that built 8.56.24, from runs measured in that session (catalog verify/handshake audits, impeccable fixture audit, houseCARL pin-binary measurement, companion-registry suite + live verify, upstream drift check with marker re-verification, full release gate, full local install + installed-state doctor + blocker strip, private-set word/grep diffs), not from memory of writing it
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 4 | cmd: release gate PASS (51 checks, 54 run, failures none) and contracts 199/199 incl. new TOOL GATE + upgrade-mandate needles and the updated wired-preamble hash; cmd: context7 4.9.7 adopted on PASS + capability record remeasured (keyless split unchanged); run: MCP profile, doctor-scope and task-recipe suites PASS in gate shards; run: full local install INSTALL COMPLETE + doctor PASS (Hermes-open deferrals recorded, not claimed) |
| Output quality (do the rules make agents work better) | 3 | compare: primary-source evidence sweep in docs/TOOL-EVALUATIONS.md (unchanged this train); run: TOOL GATE + upgrade mandates are authored text with contract needles - behaviour in fresh chats still unmeasured (T131), same gap class as the 8.56.20-8.56.23 text trains |
| Robustness (bad input, crashes, other apps) | 4 | cmd: gate PASS including hook/doctor/registry suites; run: silent-skip failure class reproduced live (miforge skipped by the registry on a launcher-file doctor spelling plus the repo-less folder check) and fixed by normalization with regression cases; installer dot-directory profile exclusion in the shared helper and both installer enumerations; post-strip doctor surface is exactly the expected 7-skill strip divergence (21 lines) - do not reinstall over it |
| Code and data health | 3 | seen: PRIVATE-AIO word-diff post-sync (PACK CONTEXT + TOOL HORIZON canon-identical, TOOL GATE present in both; remaining deltas are the private preface and the private set's own three mature-content paragraphs); mandate sentences grep-verified exactly once in GENERAL-5, PRIVATE-5 and PRIVATE-5-UPGRADE-FORGE; PRIVATE-1..6/MOB paragraph-delta counts match the documented intended deltas; installed CLAUDE.md 42,080 bytes post-strip (mandate paragraphs are permanent token rent) |
| Install, docs and packaging | 3 | run: full local install from the edited tree about 9 minutes on this converged PC (installer transcript 16:15:08-16:23:19) INSTALL COMPLETE + doctor PASS (Hermes-open deferrals recorded, not claimed); cmd: manifest verify 1920/1920, product gate files=1768; docs updated with the train (CHANGELOG 8.56.24, prompts README upgrade row, ORGANIZATION/TOOLBELT/machine inventories at closeout) |
| Evidence (claims backed by runs) | 4 | cmd: release gate PASS (51 checks, 54 run, failures none) and contracts 199/199 on the 8.56.24 tree; cmd: audit_catalog_versions --verify context7 PASS (patch jump, signed integrity, MIT unchanged, handshake 2 -> 2, schema 5,599 -> 5,895) then --apply; run: impeccable fixture audit LEAK exit=1 on CLI 4.13.2/engine 0.1.36, firecrawl-mcp + unity-mcp HOLD re-verified, houseCARL measured installed 45 tools/160,043 B vs Forge-pin binary 30 tools/205,811 B (downloaded zip sha256 == pin file); cmd: drift check all tracks-latest after 3 pin refreshes with markers re-verified at the new heads; cmd: companion registry before (miforge skipped) and after (DISCOVERED, doctor resolves by name); run: full local install INSTALL COMPLETE v8.56.24 + installer doctor PASS (pre-strip claim), blocker strip 95 files, post-strip doctor re-audit exactly the 21 expected strip lines; manifest verified 1920/1920; CI run 47911002078 green on release SHA 78f37778 (conclusion read back), Release run 47912022103 success, assets published 9/9 (workflow-verified against SHA256SUMS), alerts 0/0/0 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing and agent rules are text; whether models follow them in fresh chats is unmeasured (T131 NOT RUN since the 8.56.20 train: no fresh host session was available to the builder). The TOOL GATE and upgrade reread/reverify/retest mandates inherit that gap: pinned by contracts, not yet observed in behaviour.
- Install time: about 9 minutes on this converged PC this train (installer transcript 16:15:08-16:23:19); still minutes-scale and largely silent - speed is the owner's last priority.
- Installed instruction files are large by design (CLAUDE.md measured 42,080 bytes at the 8.56.24 install, after the personal strip; each instruction once after the assembly dedupe).

## Not checked
- 8.56.24 CI/release/alerts evidence lands in this evidence commit (run IDs in the Evidence row above).
- A fresh chat following the TOOL GATE and upgrade-mandate rules: NOT RUN in this train (no fresh host session available to the builder).
- Fresh-machine install and uninstall (no clean VM).
- Antigravity reading its second rules file in a live session.
- Hermes native-plugin refresh and profile migration while Hermes is running (deferred by design in the 8.56.24 install; existing plugins, skills and hooks keep working, and an install run with Hermes closed applies it - default-profile parking warnings for gimp-mcp/craft-anything/github clear on that same closed run).
- Post-strip doctor re-audit surface is the expected 7-skill strip divergence only (21 lines across Claude/Grok/Hermes, deletions-only vs bundle source) - the installer-internal doctor PASS (pre-strip) is the release claim; do not reinstall over the strip.

## Next to raise the score
- Measure routing behaviour in real sessions (spawn audit, transcript scan, observed TOOL GATE asks), then cut the silent install minutes.
- Watch impeccable engine releases for a patchable (non-compiled) payload or a fixture fix; re-run TOOLS/audit-impeccable-engine.py per release.
- houseCARL installed-server reconciliation belongs to the Skyrim Forge owner (field report filed 2026-12-07); the bundle follows the Forge pin.
- Revisit the preamble duplicates with the operator once fresh-chat sessions are measured.
