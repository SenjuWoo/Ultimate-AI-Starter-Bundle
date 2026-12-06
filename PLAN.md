goal: Final technical pass after v8.55.4: stop subagent stalls and repeated cheap failures, audit hooks, task controller and gate tooling, leave nothing stale. Owner preambles and instructions are not touched.

## Baseline (v8.55.4 @ 1bd70c8, 2026-12-04)

| Measure | Value |
|---|---|
| Stalled chat (Kia Stinger session) | builder agent ended its turn "Waiting." about 40 times, then died with no result when Claude Code exited at 1.4 GB free of 32 GB |
| Repeated failure (character model session) | a Fable chat sent one package to the Opus builder until it had failed six times |
| Hooks | six Claude hooks, 65-280 ms each, exit 0 on empty, malformed and wrong-typed input |
| Stop hooks in 50 recent sessions | 11 blocks in 570 stops, never more than twice in a row |
| Temp folder | 485 `uabs-*` fixtures left by interrupted tests |

## Decisions
- D1: No hook caused the stall; the fix is in the agent definitions and the routing block, not in the hooks.
- D2: Same-tier parallel Opus agents for independent packages in their own worktrees stay allowed: measured cost is a cold start of 0.5-0.9M cache-write tokens each, a few percent of the run.
- D3: `task_state.py` marking evidence stale after a source commit is correct; a finished plan is replaced by the current job (this file), the old one stays in Git history.
- D4: The one `.before-uabs-*.bak` per agent file in `~/.claude/agents` is the kept rollback, not a leftover.

## Implementation queue
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T76 | [implementer] Command-running agents wait in the same turn with an explicit timeout; routing block covers an agent lost to an app exit; contract | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 93e9de4a31c3 exit=0` |
| T77 | [implementer] Two strikes hand the package to the main session; judgment-heavy work stays with the strongest model; builder returns after two failed attempts; contract | complete | T76 | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 93e9de4a31c3 exit=0` |
| T78 | [implementer] Gate sweeps every `uabs-*` temp fixture older than two days; machine-map test accepts trimmed tool roots | complete | - | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T79 | [runner] 8.55.5 and 8.55.6: version, CHANGELOG, STATE, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T76,T77,T78 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T80 | [implementer] CI waiter: unreported required checks are pending even with zero rows; regression case | complete | - | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-GitHubVerdict.ps1` | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-GitHubVerdict.ps1 @ 93e9de4a31c3 exit=0` |
| T81 | [implementer] quality_record.py (init/check/status), QUALITY.md format, completeness gate requires a fresh record on a version bump, task_state shows it, installer and machine map, routing rules; tests | complete | - | `cmd:python TESTS/test_quality_record.py` | `cmd:python TESTS/test_quality_record.py @ 93e9de4a31c3 exit=0` |
| T82 | [implementer] Bundle's own QUALITY.md for 8.56.0, assessed from this session's evidence | complete | T81 | `cmd:python TOOLS/quality_record.py check --root .` | `cmd:python TOOLS/quality_record.py check --root . @ 93e9de4a31c3 exit=0` |
| T83 | [implementer] MCP path repair: MSIX underscore-version folders resolved via Get-AppxPackage; directory literals beside repaired commands repoint; regression cases | complete | - | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-McpProfiles.ps1` | `cmd:powershell -NoProfile -ExecutionPolicy Bypass -File TESTS/Test-McpProfiles.ps1 @ 93e9de4a31c3 exit=0` |
| T84 | [runner] 8.56.1: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T83 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T85 | [implementer] Checkpoint gates: one-screen plan checkpoint with preview + estimate before big/long work, drift re-check only, cross-owner edit boundary (AIO + writing/executing-plans + contract needles) | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 93e9de4a31c3 exit=0` |
| T86 | [implementer] Hermes deny translation in pre_tool_hook dispatcher (completeness/assumption gates inert under Hermes); dispatch tests | complete | - | `cmd:python TESTS/test_pre_tool_dispatch.py` | `cmd:python TESTS/test_pre_tool_dispatch.py @ 93e9de4a31c3 exit=0` |
| T87 | [implementer] Pins blender-mcp 2.5.0 (GPL-3.0-or-later, --allow-licence) + super-mcp-router 2.9.6; Obsidian skills refreshed; pack-gate section 1 shard split; installer refreshes stale code graphs | complete | - | `cmd:python TOOLS/audit_catalog_versions.py --self-test` | `cmd:python TOOLS/audit_catalog_versions.py --self-test @ 93e9de4a31c3 exit=0` |
| T88 | [runner] 8.56.2: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T85,T86,T87 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T89 | [implementer] Forget-me-not gate: AIO rule + contract needle + game-production-quality conflict-scan step; MarvelRivals-Forge maintainer lesson | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 93e9de4a31c3 exit=0` |
| T90 | [runner] 8.56.3: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T89 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T91 | [implementer] Preview-before-bake rule in AIO DIRECTION CHECK + contract needle/hash; MarvelRivals-Forge maintainer lesson | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 93e9de4a31c3 exit=0` |
| T92 | [runner] 8.56.4: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T91 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T93 | [implementer] Enable-step rule (AIO + contract needle/hash), Hermes toolbox path in capability-profiles, doctor Blender-addon warning | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 93e9de4a31c3 exit=0` |
| T94 | [runner] 8.56.5: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T93 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T95 | [implementer] Agent economics paragraph + contract needles/hash in AIO; cold-start gate in dispatching-parallel-agents | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 93e9de4a31c3 exit=0` |
| T96 | [runner] 8.56.6: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T95 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T97 | [implementer] Skill-pack precedence in AIO + contract needle/hash; superpowers coexistence bullet in RECOMMENDED-SKILLS-PACKS | complete | - | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ 93e9de4a31c3 exit=0` |
| T98 | [runner] 8.56.7: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T97 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T99 | [implementer] Pocock head-to-head evaluation; adopt tdd/diagnosing-bugs/research/prototype/code-review/grilling/improve-codebase-architecture into curated pack at pin f72828b, docs+TOOL-EVALUATIONS updated | complete | - | `cmd:python TESTS/test_recommended_skills.py` | `cmd:python TESTS/test_recommended_skills.py @ 93e9de4a31c3 exit=0` |
| T100 | [runner] 8.56.8: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T99 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ 93e9de4a31c3 exit=0` |
| T101 | [implementer] Integrate pocock winners into canonical TDD/systematic-debugging/code-review/research-verification; new canonical prototype/grilling/improve-codebase-architecture; upstream-issue tweaks applied; pack entries removed, counts 82->85 | complete | - | `cmd:python TESTS/test_release_contract.py @ 8bd1ed06db46 exit=0` | `-` |
| T102 | [runner] 8.56.9: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T101 | `cmd:python TOOLS/release_gate.py @ 8bd1ed06db46 exit=0` | `-` |
| T103 | [implementer] SKILL PRECEDENCE in AIO (canonical leads, load twin never namespaced copy, contract outranks copies); verification-before-completion bundle precedence note; contract needles | complete | - | `cmd:python TESTS/test_release_contract.py @ d88ff830fa0a exit=0` | `-` |
| T104 | [runner] 8.56.10: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on exact SHA, release, install, doctor | complete | T103 | `cmd:python TOOLS/release_gate.py @ d88ff830fa0a exit=0` | `-` |
| T105 | [implementer] Blender MCP vertex-edit guidance in catalog scope_note + engine-blender profile note (Edit mode and evaluated/to_mesh copies no-op silently; safe mode and Object-mode vert.co do not); blender-mcp licence MIT -> GPL-3.0-or-later corrected | complete | - | `cmd:python TESTS/test_release_contract.py @ eefd162d5b14 exit=0` | `-` |
| T106 | [runner] 8.56.11: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on exact SHA, release, install, doctor | complete | T105 | `cmd:python TOOLS/release_gate.py @ eefd162d5b14 exit=0` | `-` |
| T107 | [implementer] Tools\Github triage: CLI-Anything catalog wheel + offline asset (trial PASS), GPU-Forge/Video-Forge placements local-only (no forge pushes), gamedev pin stays sibling-bumped section; merged with sibling Blender 8.56.11 work | complete | - | `cmd:python TESTS/test_release_contract.py @ eefd162d5b14 exit=0` | `-` |
| T108 | [runner] 8.56.11 (merged train): version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push bundle, CI on exact SHA, release, install, doctor | complete | T105, T107 | `cmd:python TOOLS/release_gate.py @ eefd162d5b14 exit=0` | `-` |
| T109 | [implementer] Close nine bundle lessons: field_report --list dual-identity crash (sys.modules alias + LessonError normalization + subprocess regression), prune_backups install content trees (chars/stages/sound SKIP, case 9), playwright-mcp stock-browser probe at both wiring sites (Test-McpProfiles section); MSIX-repair and cross-owner lessons verified already folded (8.56.1/8.56.2) | complete | - | `cmd:python TESTS/test_field_report.py` | `cmd:python TESTS/test_field_report.py @ c7b50e79 exit=0` |
| T110 | [runner] 8.56.12: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on exact SHA, release, install, doctor | complete | T109 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ c7b50e79 exit=0` |
| T111 | [implementer] Close three bundle lessons: machine-lock stale-takeover race (replacement created under guard, guard losers wait and re-read, Windows PermissionError as contention, 10-round x 8-agent test with contender-exception check), release gate one-at-a-time machine lock + per-step UABS_LOCK_DIR (parity test: busy exit 3, lock released after a run), UABS-Common RTK rollback restore retry on transient sharing violations (the mechanism behind the two-gates fixture sighting, reproduced solo), lesson inbox reads legacy docs/lessons via shared _lesson_files (InboxTests); catalog pins chrome-devtools-mcp 1.15.0 + windows-mcp 0.9.1 adopted by audit --verify, context7 4.9.5 / shadcn 4.24.1 HOLD evaluations | complete | - | `cmd:python TESTS/test_machine_lock.py` | `cmd:python TESTS/test_machine_lock.py @ c6b1cf02885b exit=0` |
| T112 | [runner] 8.56.13: version, CHANGELOG, STATE, QUALITY, MANIFEST, gate, push, CI on exact SHA, release, install, doctor | complete | T111 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ c6b1cf02885b exit=0` |

## Risks
- The new routing rules change behaviour only in new chats; their effect is not measured yet.

## Not run here
- A fresh chat exercising the two-strike rule: NOT RUN.
- Fresh-machine install and uninstall: NOT RUN (no clean VM).
