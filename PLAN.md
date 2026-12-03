goal: End-to-end audit of v8.54.1 and fix every verified defect (broken > fragile > slow > untidy) without changing the bundle's vision, preamble wording, names, formats or the owner's settings; ship as 8.54.2 through the normal release path.

## Decisions
- D1: Baseline `python TOOLS/release_gate.py` @ e7cf0ed exit=0 (44 checks, 8m43s). CI/Release green on e7cf0ed; v8.54.1 published from it.
- D2: The five "CI fix" commits 334ed23..2b68077 chased a MANIFEST mismatch (CHANGELOG.md) and rewrote the tamper step to dot-source the installer and drop its exit-code check. Restore the subprocess + exit-code form; make the contract check the step's behaviour markers, not one literal.
- D3: Preamble/prompt wording is the owner's vision and is not edited. Only verbatim duplicate paragraphs between SOUL.md and AIO-INSTRUCTION.md are removed from one side (owner approved, wording kept exactly).
- D4: LESSONS.md is being edited by another session (L032). This work does not edit LESSONS.md content until that edit is committed; lesson.py is fixed in code only.
- D5: Finished plan files in docs/superpowers/plans are deleted (owner approved); private machine details are scrubbed from public records (owner approved).
- D6: Release 8.54.2 via push to main; the Release workflow tags after exact-SHA CI (owner approved).

## Findings (evidence)
- F1 INSTALL-AIO.ps1:439 logs `claude mcp add --env KEY=<real key>` (envMap from user env at :2540) into install-*-details.log.
- F2 ci.yml:151 `python TESTS/test_msix_redirect.py` has no exit check; next line overwrites $LASTEXITCODE.
- F3 workspace_doctor.py:24-26,153,217 classifies code files as loose docs; --apply moves them to docs/ (auditor repro).
- F4 UABS-Mcp-Write.ps1:307,746,888,1043 backup name has 1 s resolution + -Force: same-second writes overwrite the original backup.
- F5 INSTALL-REMOTE.ps1:177-183,215-219 rollback deletes .previous before an unguarded move; restore warns "restored" even when Remove/Move silently failed.
- F6 Update-From-GitHub.ps1:27-36 returns after INSTALL-REMOTE; -Force/-Components/-InstallAfter/-UpdateCatalogOffline ignored.
- F7 UABS-Common.ps1:1741-1832 skill sync: failed restore then finally deletes the only backup; user-edited bundle skills replaced without a retained copy.
- F8 Clean-StaleState.ps1:259-309 keeps 3 per glob family; one install writes up to 4 names; globs match user's own *.bak.
- F9 skill_scope.py:91-96 load_json returns {} on parse error; --fix rewrites settings.json.
- F10 lesson.py:63-79 save() drops non-row lines.
- F11 task_state.py:387-392 line endings; :280-282,345 STATE SHA check never converges; :37,220 FAIL_WORDS scans command text.
- F12 hooks _read_stdin drops partial payload on 2 s timeout; utf-8 (not utf-8-sig) decode reads BOM payloads as empty.
- F13 ponytail_auto.py:129 float(ts) crash; non-atomic state write :134.
- F14 assumption_gate.py:294-300 scans whole command text, denies prose in commit messages/heredocs.
- F15 app_paths.py:387-391 _best nondeterministic + text version compare.
- F16 hermes_gateway_guard.py:167,180 misses --profile=code.
- F17 release.yml:194 `gh release create` public before byte verification.
- F18 dependabot-auto-merge: bumps fail MANIFEST check, PRs 3-26 closed unmerged.
- F19 ci.yml:29-31 schedule/dispatch share concurrency group with push and cancel it.
- F20 see D2 (ci.yml:305-325, test_release_contract.py:1583).
- F21 STATE.md:34 Released row says v8.54.0; test_release_contract.py:300 matches only `| Release |`.
- F22 `||` table rows (2-PREAMBLES/README.md, 0-NATIVE-REASONING/README.md, lm-studio/README.md) from a4891bb; GUIDE.md:894 old folder, :188 "79"; README.md:244 "six"; RECOMMENDED-GAME-DEV-SKILLS.md:35 "77"; stale size table; GUIDE.md:350 "14 KB".
- F23 Ensure-Tools.ps1:32-40 + INSTALL-AIO.ps1:205-213 repair installs all extras; Install-BuildTools unconditional.
- F24 INSTALL-AIO.ps1:3226 ponytail init via PATH python, unchecked.
- F25 non-atomic config writes (UABS-Mcp-Write.ps1:296-311; Kimi installed.json UABS-Common.ps1:3205).
- F26 INSTALL-AIO.ps1:681-686 truncated zip reused.
- F27 UABS-Common.ps1:2790-2800 null runtime python with -SkipRuntimes.
- F28 Install-Completeness-Gate.ps1:441-463 GUID backups each install, never pruned.
- F29 EOL conversion in ponytail_auto wire_hermes_script, recommended_skills._namespaced; hermes_wire single .bak-gate.
- F30 build_release.py:233 off-by-one; Full-Offline not verify_product'd.
- F31 test_release_contract.py:5558 bare except -> PASS; gate parity one-way (test_lesson not in CI); CI Core build single.
- F32 companion_registry.py:396 silent 5000 cap; toolbox catalog.py:362,380 non-dict state; msix_redirect.py:130 ')' in path.
- F33 Invoke-WebRequest with progress bar on (INSTALL-REMOTE.ps1:128, UABS-Common.ps1:815, Install-BuildTools.ps1:248).
- F34 MANIFEST churn; contract tests on 4 legs.
- F35 SOUL.md and AIO-INSTRUCTION.md share 3 verbatim paragraphs (~1.1 KB per request).
- F36 orphan 2-PREAMBLES/ZERO-INTERNAL-REASONING.md; finished plans; VALIDATION.json date; START-HERE.bat version literal; dead code; ADR 0007 date.
- F37 private machine detail in public LESSONS.md/STATE.md.

## Implementation queue
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T01 | Redact secrets in install details log (F1) | pending | - | `cmd:python TESTS/test_audit_regressions.py` | - |
| T02 | CI exit check after test_msix_redirect (F2) | pending | - | `cmd:python TESTS/test_release_contract.py` | - |
| T03 | workspace_doctor never moves code/config files (F3) | pending | - | `cmd:python TESTS/test_workspace_tools.py` | - |
| T04 | Unique backup names in MCP writer (F4) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-McpProfiles.ps1` | - |
| T05 | INSTALL-REMOTE rollback verified, .previous kept until move succeeds (F5) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-BundleSelfUpdate.ps1` | - |
| T06 | Update-From-GitHub forwards its parameters (F6) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-OfflineUpdate.ps1` | - |
| T07 | Skill sync keeps backup on failed restore; retain edited copy (F7) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-ProviderSkillSync.ps1` | - |
| T08 | Backup rotation keeps oldest original; bundle-only globs (F8) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-Pack.ps1` | - |
| T09 | skill_scope refuses unparseable settings (F9) | pending | - | `cmd:python TESTS/test_skill_scope.py` | - |
| T10 | lesson.py preserves non-row lines (F10) | pending | - | `cmd:python TESTS/test_lesson.py` | - |
| T11 | task_state EOL, SHA convergence, evidence words (F11) | pending | - | `cmd:python TESTS/test_task_state.py` | - |
| T12 | Hook stdin keeps partial payload; utf-8-sig (F12) | pending | - | `cmd:python TESTS/test_audit_regressions.py` | - |
| T13 | ponytail_auto never crashes; atomic state (F13) | pending | - | `cmd:python TESTS/test_ponytail_mode.py` | - |
| T14 | assumption_gate ignores quoted prose in commands (F14) | pending | - | `cmd:python TOOLS/hooks/assumption_gate.py --selftest` | - |
| T15 | app_paths deterministic numeric version pick (F15) | pending | - | `cmd:python TESTS/test_app_paths.py` | - |
| T16 | hermes guard handles --profile= (F16) | pending | - | `cmd:python TOOLS/hooks/hermes_gateway_guard.py --selftest` | - |
| T17 | Release as draft, verify, then publish (F17) | pending | - | `cmd:python TESTS/test_release_contract.py` | - |
| T18 | Dependabot PRs get MANIFEST regenerated or excluded (F18) | pending | - | `file:.github/workflows/dependabot-auto-merge.yml` | - |
| T19 | CI concurrency never cancels push runs (F19) | pending | - | `file:.github/workflows/ci.yml` | - |
| T20 | Restore subprocess tamper test + behavioural contract (F20) | pending | - | `cmd:python TESTS/test_release_contract.py` | - |
| T21 | STATE Released row + contract regex (F21) | pending | - | `cmd:python TESTS/test_release_contract.py` | - |
| T22 | Doc fixes (F22) | pending | - | `cmd:python TOOLS/verify_docs.py` | - |
| T23 | Repair installs only requested components (F23) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-Pack.ps1` | - |
| T24 | Ponytail init via bundle python, checked (F24) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-Pack.ps1` | - |
| T25 | Atomic config writes (F25) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-McpProfiles.ps1` | - |
| T26 | Plugin zip via .part + rename (F26) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-Pack.ps1` | - |
| T27 | Companion discovery python fallback (F27) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-Companions.ps1` | - |
| T28 | Hook backups only on change + pruned (F28) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-HookPrerequisites.ps1` | - |
| T29 | EOL-preserving writers; hermes_wire first-backup kept (F29) | pending | - | `cmd:python TESTS/test_audit_regressions.py` | - |
| T30 | build_release companion count; verify Full-Offline (F30) | pending | - | `cmd:python TESTS/test_release_contract.py` | - |
| T31 | Test robustness: no bare-except PASS, two-way gate parity, double Core build (F31) | pending | - | `cmd:python TESTS/test_gate_parity.py` | - |
| T32 | companion cap reported; toolbox state guard; msix ')' (F32) | pending | - | `cmd:python TESTS/test_companion_registry.py` | - |
| T33 | Progress bar off for downloads (F33) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-Pack.ps1` | - |
| T34 | MANIFEST churn reduced where safe (F34) | pending | - | `cmd:python .github/scripts/verify_manifest.py` | - |
| T35 | Remove verbatim SOUL/AIO duplicate paragraphs (F35) | pending | - | `cmd:powershell -NoProfile -File TESTS/Test-PreamblePreservation.ps1` | - |
| T36 | Tidy records (F36) | pending | - | `cmd:python TOOLS/verify_docs.py` | - |
| T37 | Scrub private detail from public records (F37) | pending | T10 | `cmd:python TESTS/test_privacy_boundary.py` | - |
| T38 | Full gate, verifier, release 8.54.2, install, doctor | pending | T01-T37 | `cmd:python TOOLS/release_gate.py` | - |

## Open items
- LESSONS.md has an uncommitted L032 from another session (D4).
