# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.56.29
Commit: 8390f7af4368
Date: 2026-12-07
Assessor: the session that built 8.56.29, from runs measured in that session (vision/backroom companion wiring with doctor forge proof, full release gate, full local install + installed-state doctor + blocker strip after an external config repair, exact-SHA CI/Release/alerts read-backs on both the release and evidence commits), not from memory of writing it
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 4 | cmd: release gate PASS on the 8.56.29 tree (51 checks, 54 run, failures none; contracts 199/199, doctor-scope suite 135 cases); run: full local install INSTALL COMPLETE + installer doctor PASS (first attempt aborted at Hermes hook wiring on an externally corrupted sillytavern config - duplicate mcp_servers key from Backroom's YAML writer - diagnosed, backed up, repaired preserving the backroom entry; rerun COMPLETE clean), blocker strip after install (95 files), post-strip classification doctor exactly the expected 21 strip lines + all three forge lines OK (every profile routes vision to Hermes-Vision-Forge, local server lists hermes-vision-uncensored, Backroom status answered) + zero default-park warnings |
| Output quality (do the rules make agents work better) | 3 | compare: primary-source evidence sweep in docs/TOOL-EVALUATIONS.md (unchanged this train); run: the new doctor forge section exercised live (vision wiring + probe, Backroom status), including catching and fixing its own pipe-truncation exit-code bug in the same train; fresh-chat behaviour of the new routing rows still unmeasured (T131) |
| Robustness (bad input, crashes, other apps) | 4 | cmd: gate PASS incl. doctor-scope + contracts (new forge needles green); run: install abort traced to external duplicate-key config corruption (not the bundle tree), repaired with backup kept beside the config, rerun PASS; doctor capture bug (Select-Object -First truncating native output flips the exit code) found by the live run and fixed before shipping; broken-secondary-profile wiring semantics recorded as pending T151 for owner decision, not silently changed; post-strip surface exact (21 strip lines, forge lines OK, park warnings 0) - do not reinstall over it |
| Code and data health | 3 | seen: companions 17 -> 19 (hermes-vision-forge owner-installer; backroom-forge source_only local discovery until published), canonical skills 85 -> 86 (backroom-consult canonicalized from profile-only copies, trigger broadened, YAML-quoted after the strict-loader catch); version pins swept across CATALOG/PROFILES/OFFLINE-MANIFEST (pack + catalog), VALIDATION (version/tag/counts), README, START-HERE.txt/.bat, MEMORY index refreshed, RETIRED-SKILLS regenerated; installed CLAUDE.md 42,280 bytes post-strip (no AIO edit this train) |
| Install, docs and packaging | 3 | run: full local install from the edited tree about 16 minutes (installer transcript 02:11:14-02:27:18) INSTALL COMPLETE v8.56.29 + installer doctor PASS pre-strip (a first attempt aborted on the external sillytavern config corruption above; repaired and rerun clean - the claim is the rerun); cmd: manifest verify 1921/1921, product gate files=1769; docs updated with the train (CHANGELOG 8.56.29, COMPANIONS x2, doctor forge section, routing rows in capability-routing/visual-verification/adult-image-caption/ai-tooling-stack) |
| Evidence (claims backed by runs) | 4 | cmd: release gate PASS (51 checks, 54 run, failures none) on the 8.56.29 tree incl. contracts 199/199, doctor-scope 135 cases, check_versions clean; run: companion_registry --verify shows hermes-vision-forge + backroom-forge INSTALLED_UNVERIFIED at their Ai tools paths; run: install COMPLETE (rerun after external config repair) + post-strip doctor all three forge lines OK (vision wiring every profile, /v1/models lists hermes-vision-uncensored, Backroom status answered) with exactly the expected 21 strip lines and zero default-park warnings; manifest verified 1921/1921; CI run 48003182577 green on release SHA 8390f7af (conclusion read back), Release run 48003832115 success, assets published 9/9 (workflow-verified against SHA256SUMS), alerts 0/0/0 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing and agent rules are text; whether models follow them in fresh chats is unmeasured (T131 NOT RUN since the 8.56.20 train: no fresh host session was available to the builder). The TOOL GATE and upgrade reread/reverify/retest mandates inherit that gap: pinned by contracts, not yet observed in behaviour.
- Install time: about 16 minutes on this converged PC this train (installer transcript 02:11:14-02:27:18); still minutes-scale and largely silent - speed is the owner's last priority.
- Installed instruction files are large by design (CLAUDE.md measured 42,280 bytes at the 8.56.29 install, unchanged this train - no AIO edit; each instruction once after the assembly dedupe).

## Not checked
- 8.56.29 CI/release/alerts evidence lands in this evidence commit (run IDs in the Evidence row above); the evidence commit's own CI wave is waited on and read back in-session before reporting done, never committed.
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
