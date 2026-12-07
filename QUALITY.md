# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 8.56.26
Commit: d3197a29b119
Date: 2026-12-07
Assessor: the session that built 8.56.26, from runs measured in that session (doctor-scope suite with the new regression case, full-bundle completion-gap audit, full release gate, full local install + installed-state doctor + blocker strip, exact-SHA CI/Release/alerts read-backs on both the release and evidence commits), not from memory of writing it
Verdict: usable-with-gaps
Bar: an agent toolkit a stranger installs once and never has to debug: one-command install in a few minutes, every routing rule shown to change agent behaviour in real sessions, nothing left behind on disk

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (install, providers, hooks, task controller, release path) | 4 | cmd: release gate PASS (51 checks, 54 run, failures none) and contracts 199/199 on the 8.56.26 tree; run: doctor-scope suite 135 cases PASS incl. the new Hermes-default-reader regression case; run: full local install from the edited tree INSTALL COMPLETE + installed-state doctor PASS (Hermes-open deferrals recorded, not claimed), blocker strip after install (95 files) with post-strip doctor exactly the expected 21 strip lines and zero default-park warnings; cmd: exact-SHA CI/Release/alerts read-backs on both the release and evidence commits (see Evidence row) |
| Output quality (do the rules make agents work better) | 3 | compare: primary-source evidence sweep in docs/TOOL-EVALUATIONS.md (unchanged this train); run: the doctor default-reader fix is code with a regression case; evidence-push/PR/fix-push read-back rules are procedure text whose first live applications are this train's own waves; fresh-chat behaviour of routing text still unmeasured (T131) |
| Robustness (bad input, crashes, other apps) | 4 | cmd: gate PASS including hook/doctor/registry suites; run: profile-scoped HERMES_HOME mislabel reproduced and fixed at the single reader (true-root resolution via Get-UabsHermesHomeRoot), regression-cased in the doctor-scope suite; completion-gap audit closed the remaining push-without-read-back endings (evidence wave, PR finish, manifest fix-push); post-strip doctor surface is exactly the expected 7-skill strip divergence (21 lines) with zero default-park warnings - do not reinstall over the strip |
| Code and data health | 3 | seen: sibling completion-gap audit across procedure skills and templates found no further push-without-read-back endings beyond the three fixed in 8.56.25-8.56.26 (check-work, ci-convergence, verification-before-completion, executing-plans, subagent-driven-development, build-mcp-server, github-fleet-maintenance, one-shot-completion, skill-creator, GENERAL-4/GENERAL-6 all gate on read-back output by design); installed CLAUDE.md 42,080 bytes post-strip (unchanged - no AIO text change this train) |
| Install, docs and packaging | 3 | run: full local install from the edited tree about 8 minutes on this converged PC (installer transcript 18:08:51-18:16:36) INSTALL COMPLETE + doctor PASS (Hermes-open deferrals recorded, not claimed); cmd: manifest verify 1920/1920, product gate files=1768; docs updated with the train (CHANGELOG 8.56.26, STATE release-order/catalog bullets) |
| Evidence (claims backed by runs) | 4 | cmd: release gate PASS (51 checks, 54 run, failures none) and contracts 199/199 on the 8.56.26 tree; cmd: Test-DoctorProviderScope PASS (135 cases) with the profile-scoped HERMES_HOME regression case; run: post-strip doctor on the final tree reports exactly the 21 expected strip lines and zero default-park warnings (the 8.56.25 symptom: code-profile rea/gimp-mcp/craft-anything/github mislabelled as default leaks by a reader trusting the profile-scoped HERMES_HOME); run: full local install INSTALL COMPLETE v8.56.26 + installer doctor PASS (pre-strip claim), blocker strip 95 files; manifest verified 1920/1920; CI run 47932482892 green on release SHA d3197a29 (conclusion read back), Release run 47933299087 success, assets published 9/9 (workflow-verified against SHA256SUMS), alerts 0/0/0 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Routing and agent rules are text; whether models follow them in fresh chats is unmeasured (T131 NOT RUN since the 8.56.20 train: no fresh host session was available to the builder). The TOOL GATE and upgrade reread/reverify/retest mandates inherit that gap: pinned by contracts, not yet observed in behaviour.
- Install time: about 8 minutes on this converged PC this train (installer transcript 18:08:51-18:16:36); still minutes-scale and largely silent - speed is the owner's last priority.
- Installed instruction files are large by design (CLAUDE.md measured 42,080 bytes at the 8.56.24 install, after the personal strip; each instruction once after the assembly dedupe).

## Not checked
- 8.56.26 CI/release/alerts evidence lands in this evidence commit (run IDs in the Evidence row above); the evidence commit's own CI wave is waited on and read back in-session before reporting done, never committed.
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
