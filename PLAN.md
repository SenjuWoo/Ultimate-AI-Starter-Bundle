goal: Owner upgrade of v8.55.3 to 8.55.4: commit the owner's preamble/prompt edits, make the bundle green again with them, fold in the 11-file lesson inbox, remove dead duplicates, sync docs, and ship through the normal release path without rewording or dropping any owner text.

## Baseline (v8.55.3 @ 417a8e5 + owner edits, 2026-12-04)

| Measure | Value |
|---|---|
| `python TOOLS/release_gate.py --json` | FAIL in 157 s at "release contracts" (196 passed, 2 failed); 9 of 50 steps ran before fail-fast |
| Failure 1 | `test_antigravity_is_a_first_class_provider`: template 933 + SOUL 4,896 + AIO 20,831 = 26,660 B > Antigravity's 24,000 B rules cap (the tail of the preamble would be silently cut) |
| Failure 2 | `test_wired_preamble_prefix_is_stable`: prefix hash constant not updated with the owner's SOUL/AIO edit |
| Installed `~/.gemini/config/AGENTS.md` | 23,917 B (old preamble); the next install would write about 26.6 KB |
| Lesson inbox (`lessons/`) | 11 files, 9.6 KB |
| Workspace / `.git` | 329 MB / 902 MB |
| SOUL.md paragraphs repeated verbatim in AIO-INSTRUCTION.md | 6 (about 3.5 KB wired twice into every provider file) |

## Decisions
- D1: Owner text is not reworded, deduplicated or propagated. The owner's commit `dfb0375` is kept byte for byte. The SOUL/AIO duplicate paragraphs are reported and left for the owner's call (they were added on purpose in this edit).
- D2: Antigravity fix is structural, not a text cut: when a provider declares `instructions_max_bytes` and has a `profile_file` (its second always-on rules file), the preamble writer keeps SOUL plus as many whole AIO paragraphs as fit in the main file and writes the rest as a marked `UABS-PREAMBLE-2` block into the second file. Below the cap nothing changes (no second block; an old one is removed). Every paragraph still reaches the model.
- D3: `1-TAILORED-PROVIDER-TREES` is live and stays: the installer copies its provider-home templates (Claude settings.json, Codex/Grok/Kimi config.toml, Hermes config.yaml, AGENTS/CLAUDE templates) and `Install-SillyTavernGateway.ps1` copies the SillyTavern profile and launcher. Old file dates mean stable, not dead. Dead inside it: `Hermes/profiles/{code,creative,rimworld,roblox,skyrim}/profile.yaml` - nothing reads them; the real descriptions are hard-coded in `TOOLS/Migrate-HermesProfiles.ps1:1462-1470` and `creative` had already drifted.
- D4: `2-PREAMBLES/ZERO-INTERNAL-REASONING.md` is referenced by nothing and its paragraph is already in SOUL and AIO, but 8.54.3 restored it at the owner's request: kept.
- D5: The 0-NATIVE-REASONING web variants and the PRIVATE-* prompts outside the repo are not given the owner's new paragraphs by this pass (that is new owner text in more places, the owner's call); the public GENERAL-* prompts already carry them.
- D6: The finished T47-T66 queue is in Git history (`git show dfb0375:PLAN.md`); this file holds the current job only.

## Findings (evidence), ranked
1. Broken: gate red on the owner's edit (baseline above); Antigravity would drop the end of the preamble.
2. Broken: `prune_backups.py` can delete a release zip the project's build reads (lesson 031208: Vivid Routines lost 3.1.1/3.1.2 while `build_release.py` pinned 3.1.2 by sha).
3. Broken: `companion_registry.py` skips a local-only forge (`repo: null`, `install.kind: source_only`): "repo must be https://github.com/<owner>/<repo>, got None" (lesson 051737).
4. Broken: the Write hook's personal-path check reads a regex such as `\d\d:\d\d` as a drive path (lesson 010443).
5. Fragile: verifier agent rebuilt a runtime-tested binary in place, so the shipped DLL was not the tested one (lesson 034822).
6. Fragile: a hidden-provider gate run with `HERMES_HOME` at a missing path made Hermes bootstrap a 427 MB home there (lesson 233719).
7. Untrue docs: SPID filter gates documented as OR; source and a live run show the four gates per section are ANDed (lesson 031206).
8. Untrue docs: Nexus/Vortex changelog box bullets every line; forges hand over the wrapped project changelog (lesson 032812).
9. Untrue docs: Git Bash heredocs halve backslashes and Python `subprocess(['bash'])` is WSL (lesson 040551).
10. Wasteful: `prune_backups.py` report misses `* Backups/update-YYYY-MM-DD-HHMMSS` folders (lesson 012331), Blender `.blend1` files and clones under ignored scratch folders (lesson 035818).
11. Better: forge doctors should compare the mod loader's date with the game exe and read the last session's crash (lesson 010444).
12. Untidy: dead Hermes `profile.yaml` copies (D3); `2-PREAMBLES/README.md` table has broken `||` rows and says SOUL is copied verbatim to Hermes (it is wired with AIO); `ORGANIZATION.md` names a deleted `Ai prompts.zip` and omits `PRIVATE-5-UPGRADE-FORGE.txt`, which `Guide.md` also omits.

## Implementation queue
| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T67 | [implementer] Commit the owner's pending edits unchanged | complete | - | `cmd:git log -1 --format=%h dfb0375` | `cmd:git log -1 --format=%h dfb0375 @ dfb0375 exit=0` |
| T68 | [implementer] Antigravity preamble overflow into its second rules file (D2); doctor checks both files; contracts and preservation test updated; prefix hash constant updated for the owner edit | complete | T67 | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ e6c42d4 exit=0` |
| T69 | [implementer] Remove the five dead Hermes profile.yaml copies; README and contract follow | complete | T67 | `cmd:python TESTS/test_release_contract.py` | `cmd:python TESTS/test_release_contract.py @ e6c42d4 exit=0` |
| T70 | [implementer] prune_backups: build-input guard, `* Backups` containers with dashed stamps, `.blend1`, ignored nested clones reported | complete | T67 | `cmd:python TESTS/test_prune_backups.py` | `cmd:python TESTS/test_prune_backups.py @ e6c42d4 exit=0` |
| T71 | [implementer] Write hook: a drive path needs a separator after the colon and no regex escape before it | complete | T67 | `cmd:python TESTS/test_audit_regressions.py` | `cmd:python TESTS/test_audit_regressions.py @ e6c42d4 exit=0` |
| T72 | [implementer] companion_registry registers a local-only forge | complete | T67 | `cmd:python TESTS/test_companion_registry.py` | `cmd:python TESTS/test_companion_registry.py @ e6c42d4 exit=0` |
| T73 | [worker] Docs lessons: verifier, environment-parity, forge-standard, spid filters, Nexus changelog, windows-workspace-ops; close each lesson with `lesson.py done` | complete | T67 | `cmd:python TESTS/test_lesson.py` | `cmd:python TESTS/test_lesson.py @ e6c42d4 exit=0` |
| T74 | [worker] 2-PREAMBLES/README table; ORGANIZATION.md and Guide.md outside the repo | complete | T67 | `cmd:python TOOLS/verify_docs.py` | `cmd:python TOOLS/verify_docs.py @ e6c42d4 exit=0` |
| T75 | [runner] 8.55.4: version, CHANGELOG, STATE, MANIFEST, gate, push, CI on the exact SHA, release, install, doctor | complete | T68,T69,T70,T71,T72,T73,T74 | `cmd:python TOOLS/release_gate.py` | `cmd:python TOOLS/release_gate.py @ e6c42d4 exit=0` |

## Assumptions (fastest check)
- Antigravity loads `~/.gemini/AGENTS.md` as an always-on rules file next to `~/.gemini/config/AGENTS.md`: the profile already lives there since 8.5x and the doctor reads it; confirmed only by the existing design, not by a fresh Antigravity session.

## Risks
- Splitting changes the installed bytes of Antigravity's files only; every other provider's preamble stays byte-identical (prefix cache).
- `test_release_contract.py` pins wording across the tree: run after every package.

## Not run here
- A fresh Antigravity session reading both files: NOT RUN (GUI app).
- Fresh-machine install and uninstall: NOT RUN (no clean VM).
