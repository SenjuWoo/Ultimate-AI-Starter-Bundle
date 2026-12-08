# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.56.31
Commit: b6dbe0a05d2d
Date: 2026-12-08
Assessor: the session that audited Backroom-Forge 0.1.3 against the bundle and built 8.56.31, from runs measured in that session (forge offline units 49/49, direct MCP initialize/tools-list + status handshake against the live forge, companion_registry verify, release gate on this tree); exact-SHA CI/Release/alerts read-backs on release SHA b6dbe0a0 (CI 48018754536, Release 48019436514, assets 9/9, alerts 0/0/0) recorded at the evidence step; no full local install this train, so the 8.56.30 install evidence below is carried only where a row is unchanged, not from memory of writing it
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 4 | cmd: release gate PASS on the 8.56.31 tree (51 checks, 54 run, failures none; contracts 199/199 incl. the backroom preset/doctor/verify_caption needles, core artifact built version=8.56.31 files=2181); run: installed-state doctor from this tree exercised live - Backroom-Forge line OK with the new preset check (status version 0.1.3 parsed, preset enabled), both Hermes-Vision-Forge lines OK; overall doctor FAIL (28) is the known post-strip surface on this PC incl. backroom-consult copies in all six providers that the forge's own installer overwrote with its public skill (next START-HERE install restores the canonical preset merge) - no reinstall this train, strip preserved, 8.56.30 install evidence carried for unchanged rows |
| Output quality (do the rules make agents work better) | 3 | compare: primary-source evidence sweep in docs/TOOL-EVALUATIONS.md (unchanged this train); run: the shipped detector went from regex-degraded empty findings to full-fidelity contrast/selector evaluation, proven on the canonical and installed copies; fresh-chat behaviour of routing text still unmeasured (T131) |
| Robustness (bad input, crashes, other apps) | 4 | cmd: gate PASS incl. core-artifact build (product 2181 files with the vendored tree inside) and the strict identity scan clean after JSON-aware email scrub of vendored package metadata (14 files; scan itself unchanged); maintainability duplicates pass via the audit's existing VENDORED exemption extended to this one upstream-owned tree (byte-identical MIT LICENSEs across packages); install clean single attempt; post-strip surface exact (21 strip lines, forge lines OK, park warnings 0) - do not reinstall over it |
| Code and data health | 3 | seen: manifest 1921 -> 2333 rows and product files 1769 -> 2181 (410 vendored dependency files + pins); node_modules carve-outs are one named tree in generate_manifest.py, build_release.py (excluded + ZIP forbidden scan) and .gitignore - every other node_modules stays excluded as developer state; version pins swept (CATALOG/PROFILES/OFFLINE pack+catalog, VALIDATION, README, START-HERE.txt/.bat); installed CLAUDE.md 42,280 bytes post-strip (no AIO edit this train) |
| Install, docs and packaging | 3 | run: full local install from the edited tree about 16 minutes (installer transcript 02:56:44-03:12:21) INSTALL COMPLETE v8.56.30 + installer doctor PASS pre-strip, installed-profile detect smoke green after install; cmd: manifest verify 2333/2333, product gate files=2181; docs updated with the train (CHANGELOG 8.56.30, catalog hold recheck, skill Setup note on the DEGRADED floor) |
| Evidence (claims backed by runs) | 4 | cmd: release gate PASS on the 8.56.31 tree (51 checks, 54 run, failures none) incl. contracts 199/199 with the backroom preset needles and the core-artifact build (version=8.56.31, files=2181); run: forge-side proof against the live Backroom-Forge 0.1.3 (offline units 49/49, direct MCP tools/list = 5 tools with use_preset/top_p, status preset enabled); run: installed-state doctor from this tree exercised live (Backroom preset parse OK, vision lines OK; overall FAIL 28 = known post-strip surface); manifest verified 2333/2333; CI run 48018754536 green on release SHA b6dbe0a0 (conclusion read back), Release run 48019436514 success, assets published 9/9 (workflow-verified against SHA256SUMS), alerts 0/0/0; NOT RUN this train: full local install (strip preserved by design), fresh-chat routing measurement (T131) |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing and agent rules are text; whether models follow them in fresh chats is unmeasured (T131 NOT RUN since the 8.56.20 train: no fresh host session was available to the builder). The TOOL GATE and upgrade reread/reverify/retest mandates inherit that gap: pinned by contracts, not yet observed in behaviour.
- Install time: about 16 minutes on this converged PC this train (installer transcript 02:56:44-03:12:21); still minutes-scale and largely silent - speed is the owner's last priority.
- Installed instruction files are large by design (CLAUDE.md measured 42,280 bytes at the 8.56.30 install, unchanged this train - no AIO edit; each instruction once after the assembly dedupe).

## Not checked
- 8.56.30 CI/release/alerts evidence lands in this evidence commit (run IDs in the Evidence row above); the evidence commit's own CI wave is waited on and read back in-session before reporting done, never committed.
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
