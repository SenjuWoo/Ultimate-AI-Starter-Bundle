# Bundle state

## Current verified state

| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt` |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next action | Owner decisions and follow-ups in `PLAN.md`; otherwise plain bundle maintenance |
| Released | v9.6.0 at `f8139f2c` (product `f8139f2c`; CI 50945467280, CodeQL 50945467283, Release 50946873829; Release workflow tagged it, Latest; assets 9/9; installed from the tree: INSTALL COMPLETE v9.6.0, doctor PASS, local post-install hook OK; alerts clean) |
| Evidence | `python TOOLS/release_gate.py`, `python TOOLS/task_state.py resume --root .`, `gh run list --commit <sha>` |

GOAL: one installer gives every AI coding app on Windows the same skills, tools, instructions and project knowledge, with small default context, preserving the operator's creative scope, personal settings and model choices.
CURRENT TASK:
NEXT ACTION: none open in the bundle. Pending owner items live in `PLAN.md` (`F04`, `C1`).
SHA: f8139f2c
INBOX: Bundle `lesson-inbox/` empty. No open issues, PRs or security alerts.

### v9.2.9

- Unified scope line across every instruction form (SOUL, AIO + Compact/Web/Web Light, MANUAL-PASTE, NATIVE-BLOCK, addendum, adult skills, wired per-app files): real faces allowed explicit included, never a likeness blocker (invented name/[REF] only as host-balk fallback), depicted non-consent written as briefed, two hard lines (child sexual content with stated age only; malware against private users/data). `normalize_boundary.py` A1 and the contract test carry the canonical wording.
- File-placement map documented in `0-NATIVE-REASONING/README.md` and `INSTRUCTION-FILES/README.md` (SOUL / AIO / INSTRUCTION-FILES / skills / prompts) against Claude Code memory docs and Codex 32 KiB cap.
- Gate PASS (64 checks); install from tree exit 0, doctor PASS; private sync 24/24 current, 0 installed drift. Released v9.2.9 at `79951afc`: CI 50449132766, CodeQL 50449132731, Release 50450056632.

### v9.2.10

- Boundary line wording refined: the malware hard line names private users only; the Compact/Web/Web Light/manual variants carry the explicit sentence again; `normalize_boundary.py` A1 updated; wired preamble hash 02739c2d.
- Gate PASS (64 checks, 136.1 s); full install from tree: INSTALL COMPLETE v9.2.10, doctor PASS in 3.5 min; private sync 24/24 current, 0 installed drift.
- Released v9.2.10 at `075eadee`: CI 50451341408, CodeQL 50451341351, Release 50452270772; 9/9 assets, latest, alerts clean.

### v9.2.11

- Lesson guidance / consistency pass: de-duplicated scope blocks and sentences across SOUL, AIO, Compact, Web, Web Light, MANUAL; wired files carry zero duplicate sentences (5 of 11 AIO paragraphs drop at wiring); refreshed the 7 claude-agents scope paragraphs; last legacy boundary variants on canonical wording; self-improvement skill updated; wired hash f4df0682.
- Gate PASS; install from tree: INSTALL COMPLETE v9.2.11, doctor PASS; private sync 24/24, 0 installed drift.
- Released v9.2.11 at `30be882a`: CI 50458833985, CodeQL 50458834019, Release 50459766702.

### v9.2.12

- Lesson guidance: a lesson is the handoff to an owner outside your workspace; own-project defects fixed directly; a one-line workspace reminder about an outside defect is fine (deleted when fixed, never a context dump). self-improvement skill updated; wired hash f4df0682; contract test asserts the handoff wording in all six forms.
- Context-rot pass: zero duplicate sentences in wired INSTRUCTION-FILES; duplicate/pilot caches, BUNDLED-TOOLS cache dups, artifacts staging, stray probe + test leftovers cleaned (~70 MB freed).
- Gate PASS; install from tree: INSTALL COMPLETE v9.2.12, doctor PASS; private sync 24/24, 0 installed drift; private README notes where the profile header lives.
- Released v9.2.12 at `92d881b0`: CI 50461164601, CodeQL 50461164597, Release 50462059167.

### v9.3.0

- Context-rot + agent-memory evidence: new `token-efficiency/references/agent-memory.md` (four layers; CL-Bench, Pokemon file counts, wiki numbers, shared-page lost updates, memory poisoning; verification rules) and a Context rot section in `context-engineering.md` (Chroma 18-model findings, Anthropic guidance, Claude Code levers, API context editing).
- AIO learning loop adds the memory-hygiene line; `coding-discipline` and `token-efficiency` point at the reference; new contract test `test_context_hygiene_no_repeated_rules_and_dedupe_kept` (211 tests) pins zero repeated sentences in generated INSTRUCTION-FILES, the 5-paragraph AIO/SOUL dedupe and the reference sections; wired hash 263120f4.
- Gate PASS; install from tree: INSTALL COMPLETE v9.3.0, doctor PASS; private sync 24/24, 0 installed drift.
- Released v9.3.0 at `907a643f`: CI 50463331889, CodeQL 50463331862, Release 50464244143.

### v9.3.1

- Optional local post-install hook in INSTALL-AIO.ps1: runs `%USERPROFILE%\.uabs\profile\post-install.bat` after doctor PASS/cleanup, prints to console + details log, never fails the install; START-HERE.txt documents it; new test `test_local_post_install_hook_is_optional_and_cannot_fail_install` (212 tests) also pins no private paths in public files.
- Machine-local hook file written at `%USERPROFILE%\.uabs\profile\post-install.bat` -> calls the private sync bat (write + reinstall + verify); that bat is tested by hand (rc 0) and was exercised inside the real install.
- Gate PASS; install from tree: INSTALL COMPLETE v9.3.1, doctor PASS, hook step printed `[OK] Private prompts are synced and installed.`; private sync 24/24, 0 installed drift.
- Released v9.3.1 at `508fbd79`: CI 50526583287, CodeQL 50526583234, Release 50527667571.

### v9.4.0

- Self-healing `_npx` cache and Antigravity MCP repair: `TOOLS/Repair-McpPaths.ps1` covers Antigravity `mcp_config.json` and removes corrupted 16-hex `_npx/<hash>` caches missing `package.json`; `TOOLS/Test-Installed-State.ps1` reports `broken_npx_caches`; `_CANONICAL-SKILLS/mcp-server-diagnostics/SKILL.md` documents the failure and fix.
- Installer speed and cache reuse: fixed PowerShell 5.1 quote-stripping in Hermes plugin state read (Base64 payload), cached `hermes gateway status` via `UABS_HERMES_GATEWAY_LIVE`, and reused digest-verified `BUNDLED-TOOLS/offline/` archives in online mode. Measured substeps: `Native plugins` 116.2 -> 9.3 s, `Connecting everything` 60.7 -> 44.3 s, `Apps and forges` 25.4 -> 5.5 s, `hermes gateway status` calls 0 (total install 511.8 s because Reverse THIS 85.2 s, houseCARL 52.2 s, and BuildTools 42.1 s ran).
- Doctor reliability: `Get-UabsNativeStdout -TimeoutSeconds` bounds `codex plugin list --json` to 25 s; `codexNameOnlyFormat` scopes to `<skills_instructions>...### Available skills` (`name_only_format: true`, 0 false Codex warnings); Hermes MCP budget and plugin checks cover all non-dot profile directories.
- Companion health (`D1` closed): new `TOOLS/check_companion_health.py` + `TESTS/test_companion_health.py` check companion `SKILL.md` SHA-256 drift and run 25 s stdio MCP smoke probes; wired into doctor and release gate. `companion_registry.py` normalizes `install.kind: "git_or_source_zip"`; `ddforge` registered; 4 bundle lessons closed; lessons dropped to `ddforge` and `asset-forge` (`gimp-mcp` 0.9.0/0.12.0 drift).
- Catalog pins and bloat: `blender-mcp` `2.6.7 -> 2.7.0` (handshake verified: 13 -> 14 tools, +`rig_model`); `unity-mcp` `1.11.1 -> 2.1.1` (CLI `--help` and README contract verified; live Unity Editor handshake `NOT RUN`); stripped 9.33 MB of unused multi-language README images from `BUNDLED-TOOLS/plugins/ponytail/assets/` (all ponytail suites pass).
- Hermes OpenRouter model migration: replaced removed `meta/muse-ember-1.1:free`, `meta/muse-spark-1.2-contributor`, and retired inactive MoA free IDs with `openrouter/free` and `openrouter/deepseek/deepseek-v4.1-flash-1214` (54 -> 0 missing IDs; 0 `muse-spark-1.3` hits across live configs).
- Stabilized `TESTS/Test-WaitExternal.ps1` child lifetime under parallel load; full gate 68/68 PASS (272.2 s); independent verifier PASS; install from tree exit 0, doctor PASS, 0 differing private prompt files.
- Released v9.4.0 at `0d511125`: CI 50823810090, CodeQL 50823810426, Release 50825371811; 9/9 assets, Latest, alerts clean.

### v9.5.0

- Claude tiers on Opus 5.6 / Sonnet 5.6 (Claude Code 2.1.354 aliases: `opus`/`best` -> Opus 5.6, `sonnet` -> Sonnet 5.6, `haiku` -> Haiku 5.5, verified with `/model` on this PC after `claude update` from 2.1.333, which rejected `claude-opus-5-6`): `planner.md` -> `model: opus`; `implementer.md` describes a Sonnet main session; `AGENT-TEAM.md` names Opus planner/advisor/implementer and top tier, Sonnet the daily driver, Fable 5.2 retired (AA 2026-12-21: Opus 5.6 65 / $11.37 per task, Sonnet 5.6 59 / $7.82, Fable 5.2 62 / $32.63).
- Lower-tier handoff guardrail: `agent_route_hook.py` warns (never blocks) when a `worker`/`researcher`/`Explore`/`runner` brief carries Opus work (features, refactors, debugging, design, creative/adult drafting, likeness/reference matching; Explore/runner also edits); `agent_spawn_audit.py` imports the same signals (`opus->worker(implement)`), same-tier is now Opus->implementer and Opus->planner; routing text and `agent-team` skill state the rule; doctor reports the expanded warnings.
- Codex `gpt-6.3-astra` only: all five Codex agent TOMLs pinned to it (`build_provider_agents.py`), `codex-team/AGENT-TEAM.md` and `INSTRUCTION-FILES/Codex-AGENTS.md` say agents are research/recon/noisy-log/fresh-context helpers, never a cheaper-model tier.
- `claude_cost_model.py` replays on Opus 5.6 / Sonnet 5.6 (Sonnet one chat = 100; Opus one chat 200; Opus plans + fresh Sonnet build 106-108; 3 Opus advisor calls 130); `model_prices.json` re-read 2026-12-21; `refusal_probe.py` drops fable; `docs/USAGE-ECONOMY.md` re-measured (2026-12-21, 14 days, ~25k requests, $2,102 equivalent), `docs/GUIDE.md` tier table and `docs/TOOL-EVALUATIONS.md` updated; doctor checks Claude Code >= 2.1.354 and notes a retired `fable` setting.
- Local machine: `~/.claude/settings.json` model `sonnet`, `advisorModel` `opus`, `CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR=1`, 5.6 `modelSettings` entries (backup kept); `claude -p "/model"` -> Sonnet 5.6, `"/advisor"` -> Opus 5.6. Private: Guide.md rewritten for Opus 5.6 / Sonnet 5.6 + Codex section, operator profile carries the model choices, private sync 24/24 current, 0 installed drift.
- Gate PASS 68/68 (230.5 s, `PRODUCT GATE: PASS version=9.5.0 files=2219`); install from tree: INSTALL COMPLETE v9.5.0 (3.8 min), doctor PASS (`Claude agent team: 7 tiers current`, `Claude Code 2.1.354: opus/sonnet aliases resolve to Opus 5.6 / Sonnet 5.6`, routing warnings all predate the routing text), post-install hook `[OK]`.
- Released v9.5.0 at `2a761db0`: CI 50918666852, CodeQL 50918666805, Release 50920467283; 9/9 assets, Latest, alerts clean. Not checked: a live 5.6 model turn (weekly usage limit 429 on this account).

### v9.6.0

- Contract bloat pass: removed the generic "You are the user's AI assistant..." line from SOUL, MANUAL-PASTE and every generated file; SOUL 6,766 -> 6,395 bytes, AIO 18,429 -> 17,637, wired block 21,208 -> 20,315; LEARNING LOOP points at Workspace scope instead of restating it; AIO stays standalone-complete (5 paragraphs dedupe at wiring).
- Local specialists optional last-resort only (off unless installed, used after every other route fails); Scope and Blocked mid-work untouched. Claude-only attribution/footer rule moved from the shared contract into the Claude agent-team block; model-choice lines split per app via private sync `MODEL_NOTES`; team blocks trimmed (Claude 4,806 -> 4,640, Codex 2,197 -> 1,987).
- Private: sync rewritten for per-app model notes, profile header trimmed, README table updated off Fable, BUNDLE-AUDIT standing check updated; 24/24 twins current, 6 installed files refreshed, 0 drift. Wired-preamble hash updated to `cde11b7b`; contract suites 205/68/10/5/5 PASS.
- Gate PASS 68/68 (211.2 s, `PRODUCT GATE: PASS version=9.6.0 files=2219`); install from tree: INSTALL COMPLETE v9.6.0, doctor PASS, post-install hook OK; private sync 24/24 current, 0 installed drift; installed files read back: generic assistant line 0 hits, Codex carries only the Codex model note, Claude only the Claude one.
- Released v9.6.0 at `f8139f2c`: CI 50945467280, CodeQL 50945467283, Release 50946873829; 9/9 assets, Latest, alerts clean.

## Local patch evidence

### v9.2.8

- **Bare-template prompts:** `PROMPTS/*.txt` 36,099 -> 19,787 bytes; each prompt carries only Task, Must not change and the steps; the shared blocks (intent line, ownership paragraph, conventions, Team, Tools) left the templates because the installed contract already carries those rules. `PROMPTS/README.md` 13.5 -> 4.1 KB (table, model/effort tiers, PLAN.md format, launcher note).
- Contract test pins the shape in `test_release_contract.py` (210 passed): per-prompt 3,200-byte ceiling, 22,000-byte total, must-not-change line present, no shared contract blocks; routing asserted on the agent-team block, tuning rules on SOUL/AIO/NATIVE-BLOCK.
- Private prompt mirrors regenerated from the slim prompts (machine-local, not shipped); the private sync gained `--install` / `--check-installed` for the installed harness copies and a guard that fails `--check` if the private lines lose the operator wording.
- Gate PASS (64 checks, 107.6 s); full install from the tree exit 0 in 6.3 min, INSTALL COMPLETE (v9.2.8), doctor PASS (15 instruction files, every recorded block found); MANIFEST regenerated (2,442 files).
- Released v9.2.8 at `6ca02902`: CI 50445156577, CodeQL 50445156632, Release 50445712147; 9/9 assets, Core zip sha256 = SHA256SUMS (772b97ca...), attestation exit 0; alerts 0/0/0.

### v9.2.7

- Foundation audit (four Fable auditors plus a Fable adversarial verifier, read-only; 50 candidates -> 32 verified findings), applied after re-checking each premise: contract dedupe and host-neutral wording, hook latency fixes (turn-end gate, prompt router, upstream hint scoped to its owner tree), third-party hook parking (`park_hooks.py`, round trip proven on copies of the live Claude and Codex configs), codebase-memory skill optional, superpowers cache refresh, skill router rows and retired-name scan.
- Private side (machine-local, not shipped): the hard-line strip script and its BAT/patch removed; private harness twins regenerated from the bundle (they had become a rewrite without the creative-scope section or the hard line; the rewrite is kept in the private `_before-9.2.7-20261218` folder); PRIVATE-AIO gained the hard line; HANDOFF pruned to decisions and gotchas; PROJECTS.md paths re-checked; profile backups consolidated into one archive.
- Verifier pass on the diff (Sonnet, independent): 8 defects, all fixed before the release with tests: stale router/upstream tests, `capability-routing`/`ci-convergence` kept in the router's HIGH_VALUE (removing them silenced game and document routes), `park_hooks.py` rewritten per hook (foreign hooks stay, position restored, non-list events untouched, failure exits 1; `TESTS/test_park_hooks.py` in the gate), failed superpowers reinstall recorded as failed, Hermes ponytail wired only in auto mode, tool-bound optional skills (`optional-skills/REQUIRES.json`) leave when the tool is absent. Skyrim Forge scope-guard rule dropped: the toolbox-duplicate contract keeps a self-registered server on plain -Park; lesson filed to skyrim-forge instead.
- Private AIO mirror rebuilt from PROFILE.md + the wired contract (the 14:52 rewrite had no contract boundary, so the mirror check exited 1); 24/24 mirrors current.
- Install from the tree (unattended): INSTALL COMPLETE v9.2.7; codebase-memory removed from every provider tree; superpowers cache reinstalled; Roblox Studio hook groups parked (8, restorable); Hermes root and 11 profiles without the ponytail hook; `~/.claude/CLAUDE.md` 28,449 B with one contract; installed-state doctor PASS.
- Bundle CI on `cd23fcb5` (context7 pin) failed one contract: the Released row still named 9.2.5 after 9.2.6 was tagged. Fixed in this release; the Released row now updates in the same session as the tag.

### v9.2.6

- Self-improvement trigger generalized: one principle everywhere it is stated (would the next agent do better work, or the same work for less, if it already knew this?), `--kind` optional and free (default `finding`), no enumerated case lists. A sweep (4 agents, critic-verified) found 49 narrower sites; the bundle ones are fixed, including every agent return format (Claude agents and the generated Codex/Grok/Antigravity agents now return a `Learned` slot, since `omitClaudeMd` agents never see the contract), the handoff command, prompts, skills and the forge standard. `TESTS/test_lesson.py` 24 OK; instruction files and provider agents `--check` PASS.
- Fleet: one learning-loop lesson dropped into each of 26 owners; FLEET.md carries the rule. Inbox READMEs refreshed on 29 owners (stale generated copies only).
- Private prompt mirrors: five stale ones regenerated; the six hand-edited operator files kept their edits then (superseded in 9.2.7: regenerated), so the mirror row read DRIFT for those six as before.
- Gate on this PC runs with `--jobs 3`: the default 8 jobs froze the PC once on 2026-12-18.

### v9.2.5

- Verifier (Sonnet) on the 9.2.5 diff: FAIL with three defects, all fixed before the commit and covered by tests (a multi-line `gh` answer reached a header and an error message; `gh auth token` was not pinned to github.com; the installed `lesson.py init` put the bundle's inbox in the state folder). A redirect to another host now drops the header.
- GitHub lookups (catalog audit, upstream watch, installer) take the signed-in `gh` token when `GH_TOKEN`/`GITHUB_TOKEN` are unset (closes PLAN D3). Proof: `audit_catalog_versions.py --json` with both variables unset: current 19, held 5, error 0; the anonymous `rate_limit` budget read 45 before and 45 after; Windows PowerShell 5.1 under strict mode: header present, `UABS_NO_GH_TOKEN=1` removes it; `TESTS/test_catalog_refresh.py` 0 failed.
- `lesson.py init` creates `lesson-inbox/` + README (locally git-excluded) for one owner or all; the installer runs it. On this PC all 27 registered projects and the unregistered tool folders have it; `TESTS/test_lesson.py` 21 OK.
- The private prompt mirror row of the local gate reads DRIFT: six `PRIVATE-*` instruction files beside the checkout were edited by hand on 2026-12-18 01:10 and no longer equal the generator's output. They were left as they are; the other 65 gate rows pass on this tree.
- v9.2.4 was released at `e5d3caf1` (product `a8013f05`; CI 50218730345, CodeQL 50218730193, Release 50219905361; assets 9/9, 8/8 SHA256SUMS OK; alerts 0/0/0; sync proof PASS).
- Fleet state on 2026-12-18: all 24 forges clean, in sync, CI green, alerts 0/0/0, lesson inboxes empty; full watch scan pending 0, unknown 0, held 26.

### v9.2.4

- Upstream watch fixes from the 9.2.3 verifier: partial scans merge into the cache, damaged caches are sanitised on read, credentials masked in messages/cache/lessons, bounded report holds with many invalid manifests. `python TESTS/test_upstream_watch.py` 27 OK.

### v9.2.3

- `TOOLS/upstream_watch.py` (scan, report, hint, drop-lessons, validate), wired into the task hook (one line per session, +4 ms), the installer (background scan) and the doctor (`upstream_watch` row). First real scan: 24 forges declared (`upstreams.json` written and independently checked in each, 20 pushed green the same day), 60 pending updates found in 12.1 s.
- `lesson.py drop <registry id>` writes to the source checkout; `presentation_check.py` three `<img>` edge cases (PLAN D2 closed); firecrawl hold recorded against 3.45.0 (`firecrawl_find_tools` still removed, schema 96,708 -> 107,639 bytes).
- Blender skill packs: `EL4CTEO/blender-skills` 2.1.1 current through AssetForge 0.26.1; `arjun988/blender-skills` documented, not shipped.
- Machine: the Skyrim tools folder moved drives; the private profile maps, `UABS_TOOL_ROOTS` and the Codex houseCARL path were repointed.
- Verifier (Sonnet): AssetForge PASS apart from one stale doc line (fixed); bundle: four watch defects, fixed in 9.2.4.

### v9.2.2

- `quality_record.py`: leading sha only, `stamp`, `init --commit`, version from `src/<pkg>/__init__.py` and `lib/*.psm1`, generated reports ignored, bracketed evidence note; `stamp` used for this release's own record. `presentation_check.py` reads HTML `<img>`. `Get-GitHubFlags.ps1` names the HTTP status behind an unknown count (a 401 is never returned by `Get-HttpStatus`, so only 403/404 print it).
- `Repair-McpPaths.ps1` follows a version in the file name: the Godot 4.7.2 -> 4.8 update had left Hermes' godot profile on a dead path through two installs; live run `Repaired 1 of 1 dead path(s)`.
- Pins: Playwright MCP 0.0.88, Playwright CLI 0.1.27; firecrawl held at 3.40.0.
- Lesson inbox: four closed. Local repository: three dead worktrees pruned, two merged local branches and two stale remote Dependabot branches deleted, `.git` 944 -> 687 MB.
- Verifier (Sonnet) PASS; noted three `<img>` parsing edge cases (PLAN D2).

### v9.2.1

- The doctor's shadowed-tool check also searches Git Bash's leading folders (`%USERPROFILE%\bin`, Git's `mingw64|ucrt64|clang64\bin`, `usr\local\bin`, `usr\bin`) and names the shell (`shadowed_tools[].shell`). `TESTS/Test-GitBashShadow.ps1` PASS on PS 5.1 and 7; the real functions against this PC flag the moved-aside rtk 1.3.0 when placed in a fixture home bin, 0 findings on the live PC.
- Verifier (Sonnet) PASS; noted: when one different copy wins in both the Windows PATH and Git Bash (home bin also on the Windows PATH) the doctor prints two accurate warnings.
- Install from the tree: exit 0 in 373 s, INSTALL COMPLETE (v9.2.1), doctor PASS, errors 0, shadowed_tools 0.

### v9.2.0

- Routing for AssetForge 0.25.0/0.26.0: `free-creative-tools.md` rows for terrain heightmaps (any engine) and navigation meshes, the web GLB row routes to `run glb-web`; `ai-tooling-stack` names navmesh-check, glb-web, terrain-generate and `tool-setup gltfpack|terrain3d`; `task-recipes.json` game-godot/web/unreal/unity notes, AssetForge 0.26.0. AssetForge 0.26.0 itself: release 50176129503, zip sha256 = SHA256SUMS = local rebuild, attested, installed (doctor PASS).
- Pins: context7 4.9.14, github-mcp-server 2.4.1 (new offline zip, 2.3.0 removed), chrome-devtools-mcp 1.17.0 (catalog and web profile), rtk 1.4.0 (hook `EXPECTED_RTK_VERSION`; corpus bytes equal to 1.3.0 except git log 1,662 -> 1,664; 18/18 rewrite answers unchanged); firecrawl held.
- `test_release_contract.py` 210/210 after the pin fixes; release gate 64/65 (prompt mirrors: optional private folder).
- Install from the tree: exit 0 in 596 s, INSTALL COMPLETE (v9.2.0), `rtk 1.4.0 installed and verified`, installed-state doctor PASS.
- Found after install: Git Bash puts `$HOME/bin` first, and `C:\Users\<user>\bin\rtk.exe` (1.3.0, a hand copy from 2026-12-11, not written by the installer) shadowed `.local\bin\rtk.exe` 1.4.0 for Bash-tool hooks, so `rtk_safe_hook.py` would pass every command raw (version gate). Moved aside to `rtk-1.3.0-stale.exe.bak`; `shutil.which` now resolves 1.4.0 and the hook rewrites `git status`. The doctor does not yet check for a shadowing rtk.

### v9.1.4

- The compiler-suite step is memoized: the overnight unattended run deferred the Visual Studio update yet still saved the step, so the next install at the PC would have skipped it. 9.1.4: `build-tools.json` lists `deferred_updates`; an attended INSTALL-AIO run reruns the step when the list is not empty. Verifier (Sonnet) PASS: PS 5.1 + 7 tests, BOM/LF, empty-array JSON, receipt read failures, unknown installer type fails safe.
- Attended install (operator approved the UAC prompt): exit 0, 10.5 min, `Successfully installed` Visual Studio Community 18.13.2 (winget list shows 18.13.2), receipt `deferred_updates` empty, xmake/MSVC proof `uabs-build-ok`, doctor PASS. 9.1.4 install from the tree: exit 0, 6.3 min, compiler step memo-skipped (nothing deferred), INSTALL COMPLETE (v9.1.4), doctor PASS.
- Product `eac56d8a`; CI 50125987037 + CodeQL 50125987090 success; Release 50128239141 published v9.1.4 as Latest; 9/9 assets, 8/8 sums OK.

### v9.1.3

- Overnight 9.1.1 and 9.1.2 installs, run by an agent while the operator was away, each raised a Visual Studio UAC prompt on screen. 9.1.3: unattended runs (`-Unattended`, `UABS_UNATTENDED=1`, or a Claude Code child with `CLAUDECODE=1`) without admin rights start no non-portable winget installer; an available update is logged `update-deferred=<id> reason=unattended-needs-elevation`. Real winget probe with the installer launch blocked: VS (exe) deferred with warning, CMake (wix) and .NET SDK (burn) up to date and silent. `Test-BuildTools.ps1` PASS on PowerShell 5.1 and 7.
- 9.1.3 install from the tree with `-Unattended`: exit 0 in 7.8 min, INSTALL COMPLETE (v9.1.3), doctor PASS; `build-tools.log` shows `update-deferred=Microsoft.VisualStudio.Community reason=unattended-needs-elevation` and no `Starting package install` line. Product `37ffd9b8` (rebased onto Dependabot #33/#34); CI 50113493168 + CodeQL 50113493088 success; Release 50115555429 published v9.1.3 as Latest; 9/9 assets, 8/8 sums OK.

### v9.1.1 / v9.1.2

- 9.1.1: Material Maker row's `--target Godot` matched no export (real names are `Godot/Godot 4 Standard`-style) and the 1.8 CLI crashes; rows now route to AssetForge 0.24.0 (released the same day, installed here, doctor exit 0). Product `fca6014c`, quality `84a632ef`; CI 50003370627 + CodeQL 50003370613 success; Release workflow published v9.1.1; 9/9 assets OK; alerts 0/0/0.
- 9.1.1 install from the tree: exit 1 after 135 s at the compiler suite: winget upgrade of Visual Studio Community to 18.13.2 needed elevation, the UAC prompt was not answered (installer exit 1602, winget 0x8A150006). 9.1.2: `Install-BuildTools.ps1` warns and keeps the existing copy for 1602/1223 only; `Test-BuildTools.ps1` PASS.
- 9.1.2 install from the tree: exit 0 in 11.8 min, INSTALL COMPLETE (v9.1.2), installed-state doctor PASS; `build-tools.log` shows `update-deferred=Microsoft.VisualStudio.Community installer_exit=1602` and the compile-and-run proofs still built (xmake/MSVC `uabs-build-ok`). Installed skills read back: `ai-tooling-stack` and `free-creative-tools.md` name `texture-procedural`.

### v9.1.0

- Contract opener allows planning (thinking, one-line intent, PLAN.md) and still forbids deliberating whether to do the work; installed `~/.claude/CLAUDE.md` read back with the new opener (the operator's hand-edited likeness lines were restored to the shipped wording; `.bak` kept).
- `using-superpowers` plain rewrite (3,383 -> ~1,857 bytes), session-start hook without `<EXTREMELY_IMPORTANT>`; Bundle output style body from `2-PREAMBLES/STYLE-BODY.md`.
- Hooks: Ponytail's prompt hook wired for Claude only in AUTO (after install: UserPromptSubmit = task router + a Roblox hook the operator added); router line once per session.
- Hand-edit notice moved into `Read-UabsInstructionFile -Warn` after the real install showed the contract step never saw the edit (an earlier step re-records the ledger); proven by `Test-InstructionLedger.ps1`, not yet seen in a real install.
- Tool evaluations: rust-blender-mcp documented not shipped (faster, 2.6x schema bytes); SkillOpt documented; taste-skill optional; the "10 repos for AAA games" list became reference rows only (9.1.1).
- Released: product commit `7371157b`, quality `fc5c15dd`; CI 49990561365, CodeQL 49990561378, Release 49991895324; 9/9 assets OK; alerts 0/0/0. Install 13.6 min, exit 0, INSTALL COMPLETE (v9.1.0), doctor PASS.

## Map

| What | Path | Note |
|---|---|---|
| Always-loaded contract | `2-PREAMBLES/SOUL.md` + `0-NATIVE-REASONING/AIO-INSTRUCTION.md` (Compact/Web variants beside it) | installer drops SOUL-duplicate AIO paragraphs at assembly; wired-prefix hash pinned in `TESTS/test_release_contract.py` |
| Installer | `INSTALL-AIO.ps1` (entry `START-HERE.bat`), shared functions `TOOLS/UABS-Common.ps1` | logs `%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\logs` |
| Installed-state doctor | `TOOLS/Test-Installed-State.ps1` | last installer step |
| Skills (source of truth) | `_CANONICAL-SKILLS/<name>/SKILL.md` | copied into every provider |
| Paste-ready prompts | `PROMPTS/GENERAL-*.txt` | Bare templates: Task, Must not change, steps; standing rules single-homed in the installed contract; private mirrors live beside the repo |
| Project template | `PROJECT-TEMPLATE/` (STATE with Map, PLAN, ownership, vision) | seeded by `TOOLS/Initialize-Workspace.ps1` |
| Catalog and pins | `BUNDLED-TOOLS/CATALOG.json`, `PROFILES.json`, `COMPANIONS.json`, `OFFLINE-MANIFEST.json` | audit: `TOOLS/audit_catalog_versions.py` |
| Hooks | `TOOLS/hooks/` (wiring `ultimate-bundle.json`); git hooks `.githooks/` | prompt router, pre-tool gates, completeness gate, PostToolUse guard (line endings + findings at cause); git: pre-commit checks, commit-msg and pre-push attribution guard |
| Gate and tests | `TOOLS/release_gate.py`; `TESTS/` (contracts `test_release_contract.py`, pack gate `Test-Pack.ps1` in 4 timed shards) | |
| Release | `TOOLS/build_release.py`, `.github/workflows/release.yml` | Release workflow tags after exact-SHA CI |
| Evidence base | `docs/TOOL-EVALUATIONS.md`, `docs/decisions/` | read before re-litigating a tool decision |

## Commands

- Gate: `python TOOLS/release_gate.py` (about 3 min locally; `--quick`, `--reuse`, `--json`)
- Build: `python TOOLS/build_release.py`
- Install from this tree: `powershell -NoProfile -ExecutionPolicy Bypass -File INSTALL-AIO.ps1 -Unattended` (no UAC prompt while the operator is away; log to a file; `cmd //c START-HERE.bat` from git-bash may never fire)
- Doctor: `powershell -NoProfile -ExecutionPolicy Bypass -File TOOLS/Test-Installed-State.ps1`
- Sync proof (source = installed = remote, one verdict): `python TOOLS/sync_proof.py --remote`
- CI and alerts: `TOOLS/Wait-External.ps1`, `TOOLS/Get-GitHubFlags.ps1`

## Release order

gate -> full local install from this tree -> read the log tail (INSTALL COMPLETE +
doctor PASS) -> commit -> push -> CI on the exact SHA -> Release workflow -> evidence
commit (STATE/QUALITY/PLAN/MANIFEST) -> push -> read back the evidence commit's CI and
alerts before reporting done (reported in-session, never committed). Never pre-push a
release tag.

## Known good

- Gate PASS 52 checks, 109 s wall on an idle machine and about 240 s with other heavy jobs running (2026-12-10, measured).
- Full install 18.8 min on an idle machine, 11.3 min with Hermes open (its plugin and profile steps deferred); per-step and per-command times are in the tool output log (2026-12-10, measured). v8.68.0 measured 8.3 min with Hermes open (provider skills 168.6 s), doctor PASS.
- Usage at list prices, 14 days: Opus main chats 46%, Fable main chats 23%, implementer 19%, advisor 6%; a Fable plan plus a fresh Opus build chat costs 6-10% more than Opus alone; figures and method in `docs/USAGE-ECONOMY.md` (`python TOOLS/claude_cost_model.py --days 14`).
- CI about 4.5 min per push; CodeQL about 1.5 min (run list read 2026-12-08).
- Tool decisions with evidence: `docs/TOOL-EVALUATIONS.md` (codebase-memory opt-in,
  Serena + grep/read default, Headroom kept, RTK scoped, Ponytail off by default).

## Dead ends

- Graph-only code navigation as the default: lower answer quality than grep/read
  (arXiv 2603.27277); kept opt-in (`-Components codebase-memory`).
- Release-age soak for catalog pins: removed in 8.56.15; adoption gates on integrity,
  licence, handshake and a better-or-equal diff.
- Hand-writing a version or count into STATE or docs: drifts; `VERSION.txt`, the git
  tag and the docs gate's skill-count check are the sources.

## Handoff

- Boundary lines: the personal delete-mode strip was tombstoned 2026-12-09
  (Aftermath T09); the installer now runs `TOOLS/normalize_boundary.py
  --installed` after copying, which substitutes variants with the canonical
  sentence and never deletes. Doctor skill-stale lines from stripping are no
  longer expected. Machine detail lives in the private profile HANDOFF only.
- Attribution: three layers - host setting off (`claude_settings_defaults.py`, tracked `.claude/settings.json`), PreToolUse deny (`completeness_gate.py`), git hooks (`attribution_guard.py`: commit-msg strips, pre-push refuses; `--install <repo>` for other repositories). Published history before 2026-10-29 still carries old trailers (not rewritten).
- Instruction-file limits (read from each tool 2026-12-10): Codex 32 KiB bytes, Hermes max(20,000, window x 0.24) chars, Claude warns past 40,000 chars, Grok none; details in `docs/TOOL-EVALUATIONS.md`.
- Line endings: git owns them (`.gitattributes`: `* text=auto eol=lf`, bat/cmd CRLF). Write either ending; nothing to restore.
- Gotchas: PowerShell 5.1 - hoist `-replace` out of method-call arguments; parse-check
  .ps1 after scripted edits. Native exes need
  `C:/...` paths, never MSYS `/c/...`. `git fetch --tags` before a local gate run. Scripted edits through an agent's shell tool can lose one level of backslashes in heredocs (regex `\b` became a backspace byte in 8.57.0): build backslashes with `chr(92)` or use the editor tool, then re-read the line.
- Helper agents for Codex, Grok and Antigravity are generated: edit the role texts in `TOOLS/build_provider_agents.py`, run it, commit the nine files (`--check` is in the contract suite). A user's own same-named agent file is never replaced; the installer refreshes only files carrying its stamp line.
- Grok reads Claude's instruction file and agents unless `[compat.claude]` has `rules = false` and `agents = false`; `grok inspect --json` lists everything it finds whatever the cells say, so read each item's `compatibilityStatus`, not the counts.
- Open: fresh-chat measurement of routing and agent rules (NOT RUN; no fresh host
  session available to the builder); a real Antigravity turn through the fixed
  hook (v8.68.0 proves it with Antigravity's own payload shape against the
  installed binary, not in a live session) and a helper-agent run inside
  Antigravity and a signed-in Grok;
  fresh-machine install/uninstall (no clean VM).

## History

Release history lives in `CHANGELOG.md` and the git tags; this file holds current truth only.
