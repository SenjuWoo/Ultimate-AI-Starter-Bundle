goal: Owner upgrade of v8.54.10 to 8.55.0: fold in the lesson inbox, fix every verified defect (broken > fragile > slow > untidy), make repository triage, safe component updates and evidence reuse something the bundle does by itself, and ship through the normal release path without changing the owner's settings, models, preamble wording or content scope.

## Baseline (v8.54.10 @ d7d57ee, 2026-12-03)

| Measure | Value |
|---|---|
| `python TOOLS/release_gate.py` | PASS, 46 checks, 460 s, serial, no per-step time, no failures list |
| Gate time by step (second run, machine busy) | pack gate 301 s of 438 s; privacy boundary 25; Core artifact 22; ponytail integration 17; apps by name 15; the other 41 steps 58 s together |
| `UABS-Doctor.ps1` | PASS, 206 s |
| CI / Release on d7d57ee | green; open Dependabot / code-scanning / secret-scanning alerts 0 / 0 / 0 |
| Open issues / pull requests | 0 / 0 |
| Lesson inbox (`lessons/`) | 40 unread files, 33 KB |
| Catalog pins (`audit_catalog_versions.py`) | current 6, held 4, stale 17, skipped 1 |
| Forge manifests rejected by the registry | 3 of 12 (asset-forge, comfy-forge, minecraft-forge) |
| Forge command through the bundle shim (`--help`, median of 3) | mrforge 227 ms, cpforge 210, skyrim-forge 235, ror2-forge 192, wpforge 186; the forge's own launcher 105-152 ms |
| Hook start (installed, per call) | 105-160 ms each; bare Python 65 ms |
| Core / Full-Offline zip | 19.1 MB / 119.4 MB |
| Workspace / `.git` | 312 MB / 546 MB packed + 300 MB loose |
| Always-loaded text (Claude `CLAUDE.md`) | 31,965 bytes |
| Canonical skills | 81; tier-1 index about 4,875 tokens; 1 size warning (skill-creator) |
| `ai-tooling-stack` SKILL + forge standard | 9,620 + 9,960 bytes |

## Decisions
- D1: Owner text (AIO-INSTRUCTION, SOUL, preambles) is not reworded. Two additive sentences the brief asks for go into existing AIO paragraphs (repository inbox in GITHUB ALERTS, evidence reuse in VERIFICATION BUDGET), checked against the Antigravity 24,000-byte cap and named in the report.
- D2: `rea` and `craft-anything` stay at user scope: Reverse THIS! STATE.md records that as the owner's choice (2026-12-03). The bundle reports their cost and parks nothing the owner chose.
- D3: Existing tools are extended where one exists (`audit_catalog_versions.py`, `release_gate.py`, `github-fleet-maintenance`); one new tool (`repo_inbox.py`) and one new skill (`repo-inbox`), because no existing trigger covers "before working in a project that has a GitHub remote".
- D4: Result reuse in the gate is keyed on the whole tracked tree plus the command, and is never used by the release run or CI. A wrong skip would be a silent false PASS.
- D5: A HELD pin stays held. A major-version jump (unity-mcp 1 -> 2) is held unless its handshake and tool list are proven. The `rea` row follows Reverse THIS!, which owns that pin.
- D6: `prune_backups.py --apply`, the `.bak` pile in the private profile folder and the stale `Ai prompts.zip` are reported, not acted on (first cleanup waits for the owner).
- D7: The finished 8.54.2-8.54.10 queue (T01-T46) is in Git history (`git show 6ae7124:PLAN.md`); this file holds the current job only.

## Findings (evidence)
- F1 STATE.md "Next action: release 8.54.10" is stale (v8.54.10 is released at 6ae7124); PLAN.md T35/T38-T46 fail the bundle's own task controller (`task_state.py status`: "evidence is not a record", "unknown status 'reverted'").
- F2 Lesson inbox: 40 unread files. Defects named there and reproduced here: F3-F6.
- F3 Registry rows wrong or stale for ror2-forge, skyrim-forge (MCP name `skyrimforge`, gui false), minecraft-forge and roblox-forge (2 skills; it installs 25) although each forge now ships `uabs-companion.json` (`companion_registry.py --verify`, lessons c87c, 6649, 74da, 713a).
- F4 `companion_registry.py --verify` skips three shipped manifests: asset-forge "doctor interpreter is not allowed" (its doctor is its own launcher `assetforge doctor --json`); minecraft-forge "launch name 'minecraft-forge' is declared twice" (shorthand `launchers: [Minecraft-Forge.ps1, Minecraft-Forge.cmd]` normalises to one name twice); comfy-forge `source_only` with an `asset` (the forge's manifest; lesson to its owner).
- F5 Folder inventory stops at 5,000 entries with `C:\Program Files`, `AppData\Local` and `AppData\Roaming` in the same budget as the named tool roots, so owners deeper in a named root can be reported missing; pbp-studio is AMBIGUOUS.
- F6 `prune_backups.py` reports "0 item(s)" for `artifacts/vX.Y.Z.snapshot.zip` + `artifacts/vX.Y.Z/` (MarvelRivals-Forge: 10 zips, 2 folders) and says nothing about tool-owned rollback folders (Reverse THIS! `sandbox/backups`, 33 copies, 1.84 GB) (lessons a012, eb67).
- F7 `BUNDLED-TOOLS/PACKS.json` carries a fixed Skyrim skill list; Skyrim Forge 6.15.0 moved seven skills to the houseCARL release and renamed `oar-authoring` to `open-animation-replacer` (lesson a2fc).
- F8 17 catalog pins are behind upstream, open since 8.53.5; no tool verifies a newer version before adopting it.
- F9 Nothing tells an agent to read a repository's open issues, pull requests and alerts before working in it (`grep -i issue` over AIO-INSTRUCTION, github-fleet-maintenance, ci-convergence, release-checklist: no rule).
- F10 Gate: 46 steps one after another (460 s); the CI contract list is a second hand-written copy of the same 44 commands (held in step only by `test_gate_parity.py`); no per-step time, no failures list, no machine output, no quick mode.
- F11 Every forge command by name starts two interpreters (shim `uabs_launch.py`, then the forge): +60-90 ms per call measured (lessons fd81, 8b9f).
- F12 `skyrim-forge` is registered at Claude user scope and in the toolbox (about 90 tool names in every chat); the doctor does not say so.
- F13 Private notes outside the repo are stale: `ORGANIZATION.md` says v8.53.15.
- F14 Skills: last full content check of time-sensitive facts is unrecorded; 28 skills unchanged since 2026-10-23.
- F15 Open field report (local inbox): the toolbox catalog has no rule for `gimp-mcp`, so 'remove the background of a picture' finds nothing.
- F16 `test_public_skyrim_workflow_requires_product_and_presentation_quality` pins the heading "Player-facing quality gate" in Skyrim Forge's own skill; Forge 6.15.0 dropped it and CI fetches the latest Forge, so the next CI run on main would be red.
- F17 The machine map (sent with every request, cap 3,000 characters) measured 2,850; a bundle path 70 characters longer broke `Test-UserProfile.ps1` (3,124).
- F18 First real `graph_roots.py --refresh`: a renamed folder with unchanged files kept its old root (the indexer changes nothing), and two existing graphs outside the declared tool roots were refused. Both fixed with tests under T59.
- F19 The weekly pin workflow counted every stale pin, so pins this release had evaluated and declined (licence change, removed tool, major jump) would open an issue no session can close and keep the repository inbox non-empty.
- F20 The catalog said REA 6.9.0; its owner kit (Reverse THIS! 1.23.0) pins rea-agents 7.0.0.
- F21 Verifier (PASS, minor): the repo-inbox skill let any bot pull request merge on green checks; exit 0 in a folder with no GitHub repository read as "inbox clear"; a doc still said 81 skills; the changelog date was UTC, not local.
- F22 Owner report during the 8.55.0 install: "it opened kimi code terminal again I closed it". Measured in a real console: `kimi --version` (the startup probe in `Ensure-Provider-CLIs.ps1` and the doctor) sets the console title to "kimi-code" and leaves it; claude and grok do not. The installer window was the thing closed (exit 0xC000013A at step 2, nothing written).

## Implementation queue
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T47 | [implementer] Fold the lesson inbox into the forge standard, skills and agents; close each file with `lesson.py done` (F2) | complete | - | `cmd:python TESTS/test_lesson.py` | `cmd:python TESTS/test_lesson.py @ 9e2e429 exit=0` |
| T48 | [implementer] Registry: a forge's own manifest wins over the built-in row; shorthand launcher dedupe; a doctor may be the forge's own launcher; named tool roots scanned first; Skyrim pack skills read from the installed Forge; ai-tooling-stack rows and MEMORY.md refreshed (F3-F5, F7) | complete | - | `cmd:python TESTS/test_companion_registry.py` | `cmd:python TESTS/test_companion_registry.py @ 9e2e429 exit=0` |
| T49 | [implementer] `prune_backups.py`: version-named archives and folders under a dist-like folder are one family; tool-owned rollback folders are named in the report (F6) | complete | - | `cmd:python TESTS/test_prune_backups.py` | `cmd:python TESTS/test_prune_backups.py @ 9e2e429 exit=0` |
| T50 | [implementer] Forge shims start the target directly, with the table launcher as fallback (F11) | complete | T48 | `cmd:python TESTS/test_app_paths.py` | `cmd:python TESTS/test_app_paths.py @ 9e2e429 exit=0` |
| T51 | [implementer] Gate: one check table shared with CI, parallel workers, per-step time, `failures` list, `--json`, `--quick`, tree-keyed reuse outside release runs; `verify_cache` usable by any project (F10) | complete | - | `cmd:python TESTS/test_gate_parity.py` | `cmd:python TESTS/test_gate_parity.py @ 9e2e429 exit=0` |
| T52 | [implementer] Repository inbox: `TOOLS/repo_inbox.py` (issues, pull requests, alerts, default-branch CI as JSON), `repo-inbox` skill (triage, replies, untrusted text), routing and a once-a-day hook hint (F9) | complete | - | `cmd:python TESTS/test_repo_inbox.py` | `cmd:python TESTS/test_repo_inbox.py @ 9e2e429 exit=0` |
| T53 | [implementer] Safe pin refresh: `audit_catalog_versions.py --verify/--apply` (age, publisher, install scripts, handshake, tool-list diff), refresh the stale pins that pass, weekly CI report (F8) | complete | - | `cmd:python .github/scripts/check_versions.py` | `cmd:python .github/scripts/check_versions.py @ 9e2e429 exit=0` |
| T54 | [researcher x4, then main] Skills freshness: verify time-sensitive facts against primary sources, fix what is wrong (F14) | complete | T47 | `cmd:python TOOLS/audit_skills.py _CANONICAL-SKILLS` | `cmd:python TOOLS/audit_skills.py _CANONICAL-SKILLS @ 9e2e429 exit=0` |
| T55 | Doctor names a server registered both at user scope and in the toolbox, with its tool count and the park command (F12) | complete | - | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-DoctorProviderScope.ps1` | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-DoctorProviderScope.ps1 @ 9e2e429 exit=0` |
| T59 | [implementer] `graph_roots.py --refresh`: re-point a code graph whose folder was renamed, re-index one source owner at a time, report what moved (doctor warning: Cyberpunk-Forge, illusion-forge) | complete | - | `cmd:python TESTS/test_audit_regressions.py` | `cmd:python TESTS/test_audit_regressions.py @ 9e2e429 exit=0` |
| T56 | Two additive AIO sentences (D1), prompts' orient step, PROMPTS/README, private copies, ORGANIZATION.md (F9, F13) | complete | T51, T52 | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-PreamblePreservation.ps1` | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-PreamblePreservation.ps1 @ 9e2e429 exit=0` |
| T57 | Version 8.55.0, CHANGELOG, STATE.md, README/GUIDE, MANIFEST | complete | T47, T48, T49, T50, T51, T52, T53, T54, T55, T56, T59 | `cmd:python .github/scripts/check_versions.py` | `cmd:python .github/scripts/check_versions.py @ 9e2e429 exit=0` |
| T60 | Toolbox: GIMP rule with keywords for the parked `gimp-mcp` entry; route in `ai-tooling-stack` (F15, open field report) | complete | - | `cmd:python TESTS/test_toolbox.py` | `cmd:python TESTS/test_toolbox.py @ 9e2e429 exit=0` |
| T61 | Contract no longer pins a Skyrim Forge heading that 6.15.0 dropped (CI fetches the latest Forge) (F16) | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 9e2e429 exit=0` |
| T62 | Machine map: one line for the three installed tools, bundle path written once when over budget (F17) | complete | - | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-UserProfile.ps1` | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-UserProfile.ps1 @ 9e2e429 exit=0` |
| T63 | Pin audit: a release already evaluated and declined, or a row another project owns, is not open drift; the weekly issue lists only what a session can act on (F19) | complete | T53 | `cmd:python TESTS/test_catalog_refresh.py` | `cmd:python TESTS/test_catalog_refresh.py @ 9e2e429 exit=0` |
| T64 | Catalog REA row follows its owner pin, Reverse THIS! 1.23.0: 7.0.0 (F20) | complete | - | `cmd:python TOOLS/audit_catalog_versions.py --self-test` | `cmd:python TOOLS/audit_catalog_versions.py --self-test @ 9e2e429 exit=0` |
| T65 | Verifier findings: bot pull-request rule limited to dependency bots, no-repository exit named in the skill, skill-count sentence, release date (F21) | complete | T52 | `cmd:python TESTS/test_repo_inbox.py` | `cmd:python TESTS/test_repo_inbox.py @ 9e2e429 exit=0` |
| T66 | Installer, provider check and doctor keep their window title: Kimi's version probe renamed the installer window to "kimi-code", the owner closed it as a stray terminal and the install died (F22); ships as 8.55.1 | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 9e2e429 exit=0` |
| T58 | Full gate, provider-hidden run, verifier, push, exact-SHA CI, alerts, release assets, install, doctor | complete | T57, T60, T61, T62, T63, T64, T65, T66 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 9e2e429 exit=0` |

## Assumptions (fastest check)
- Test-Pack shards isolate their state well enough to run side by side on one machine: run shards 1-4 at once and compare the 129 check lines with the serial run.
- A direct `.cmd` shim keeps argument quoting: `TESTS/test_awkward_paths.py` plus a `!`, space and `&` round trip.
- npm/PyPI metadata gives publish time and maintainers without a key: one live query per registry in the T53 test, skipped offline.

## Risks
- A ci.yml change can turn main red with nobody here: it lands as its own commit, after the same script passed locally with providers hidden.
- Parallel gate steps sharing a temp name or the working tree: every step keeps its own temp folder; the tree-writing steps (manifest, line endings) stay serial.
- Text contracts (`test_release_contract.py`, 7,060 lines) pin wording across the tree: every package runs it before handing back.

## Not run here
- Fresh-machine install and uninstall: NOT RUN (no clean VM); covered only by the sandboxed installer tests.
- Runtime delegation behaviour in new chats: NOT RUN (needs sessions newer than the install).
