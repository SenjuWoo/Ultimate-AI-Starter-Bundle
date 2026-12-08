# Bundle state

## Current work

- Goal: reliable prompt-first capability discovery across providers, preserving
  creative intent and personal settings with small default context.
- Version: `VERSION.txt`; published revisions and recovery points are Git tags.
- Implemented: advisory workflow routing; conservative Ponytail auto classification;
  bounded companion discovery with explicit-owner precedence; moved MCP path
  repair; active launch-path diagnostics; provider-scoped prompt hook wiring;
  stable instruction boundaries; profile overflow handling; retained legacy skill
  backups; deterministic memory indexing of hooks, companions and profiles.
- Architecture: `docs/decisions/0007-advisory-discovery.md`. Prior model-ranking
  claims in ADR-0003 are historical; provider model selection remains operator-owned.
- Recovery: machine inventories, session exports, graph snapshots and deployment
  receipts stay outside the public payload. Private historical exports are not
  live provider configuration. No source or game tree is moved just to rename it.
- Audit fixes: literal Windows task paths, empty evidence, MCP section/comment
  isolation, uncommitted line-ending checks and bounded manifest traversal.
- Architecture review: `docs/decisions/0008-cheap-hooks-and-truthful-roots.md`
  (hook cost, source/runtime discovery, moved folders, awkward paths).
- Validation commands: `python TOOLS/release_gate.py`; installed diagnostics:
  `powershell -NoProfile -ExecutionPolicy Bypass -File TOOLS/Test-Installed-State.ps1`.

## Current verified state


| | |
|---|---|
| Release | `VERSION.txt` and the git tag are the only source; a contract test fails if this row disagrees with `VERSION.txt`. no literal version is kept here on purpose |
| Branch | `main`; verify the exact SHA against the remote before delivery |
| Next version | the next patch after `VERSION.txt`; nothing to edit here |
| Next action | whatever the Done/Next section below lists; this header stores no release fact it could contradict |
| Released | v8.56.27 at `6539100b`; CI (run 47949985298) and Release (run 47950671156) green on that SHA (conclusions read back before recording), release assets published (9/9, workflow-verified against SHA256SUMS), alerts 0/0/0, installed pre-push from the source tree, doctor PASS pre-strip with the post-strip surface exactly the expected 21 strip lines and zero default-park warnings. Hermes-open deferrals (native plugin refresh, profile migration) apply on the next closed-Hermes install run |
| Evidence | `python TESTS/test_release_contract.py`, `python TESTS/test_task_state.py`, `TESTS/Test-Pack.ps1`, `gh run list --commit <sha>` |

- Build: `python TOOLS/build_release.py`. The release workflow verifies the exact
  main SHA, builds twice, compares bytes and verifies downloaded release assets.
- CI and alert convergence: `TOOLS/Wait-External.ps1` and `TOOLS/Get-GitHubFlags.ps1`.
- A path or registration is not execution evidence. MCP handshakes prove transport
  and tool listing; task calls establish capability. Paid model benchmarks remain
  opt-in and are not implied by deterministic tests.
- Re-index a source owner after structural changes, with a consistent database
  backup first. Verify its current root and a source query afterward.
- Next action: 8.56.27 built (PLAN.md T145-T146): presentation comparison/tagging/community-sweep rules, repo-inbox report-and-ask approval for community-sourced changes, front-loaded grouped questions in GENERAL-1/2 (+ private/MOB mirrors), GENERAL-1 TOOL GATE wording, security-guide credential-stuffing section, PROMPTS README tier-shape rule. Release gate PASS on this tree; full local install INSTALL COMPLETE + installer doctor PASS (pre-strip claim; Hermes-open deferrals recorded), blocker strip applied after install (95 files) and the post-strip doctor surface exactly the expected 21 strip lines with zero default-park warnings - do not reinstall over it. Push, exact-SHA CI, Release workflow, alerts and the evidence commit's own CI wave are recorded in the evidence commit that follows this bullet and read back in-session before reporting done. Restart AI apps, then run START-HERE.bat once with Hermes closed: that closed run applies the deferred native-plugin refresh and profile migration; re-run the personal blocker strip after that closed install. Quality record: QUALITY.md (usable-with-gaps). Install took about 12 minutes on this converged PC (installer transcript 19:48:29-20:00:39). Resume with `python TOOLS/task_state.py resume --root .`. AIO duplication decision stands (8.56.18): source files keep their copies (standalone paste files stay self-contained), but the installer's preamble assembly drops SOUL-duplicate AIO paragraphs, so installed instruction files carry each instruction once.
- Build/run: `python TOOLS/release_gate.py` (gate), `python TOOLS/build_release.py`
  (zips), `START-HERE.bat` (install). Install logs:
  `%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\logs`.
- Open: Antigravity reading its second rules file (`~/.gemini/AGENTS.md`) in a fresh session is still
  unchecked; the files themselves are verified on disk (second file carries the preamble block, both
  under their caps, doctor PASS 2026-12-05). Catalog pins: chrome-devtools-mcp 1.15.0 and windows-mcp
  0.9.1 adopted 2026-12-05 after `audit_catalog_versions.py --verify --apply` (3.6 days old; integrity,
  licence, jump and tools/list handshake PASS); context7 4.9.6 and shadcn-mcp 4.24.1 adopted 2026-12-06 on evidence (age-soak removed 8.56.15; audit stale=0, issue #28 closed); blender-mcp adopted at 2.5.0 under
  GPL-3.0-or-later by owner decision (see History). `--quick` skips unrelated tests but not wall time
  until `Test-Pack.ps1` sections declare inputs. The bundle's own toolbox and `mcp_handshake.py` speak
  the 2025 initialize handshake (every current host still does). Obsidian skills refreshed from upstream
  2026-12-05; upstream's obsidian-headless and knap skills are not vendored. `generate_retired_skills.py`
  would add `unrestraint-packs` (no successor recorded in its map); the committed list leaves it out on
  purpose (owner decision 2026-12-05). Runtime delegation behaviour in new chats still not directly
  observed; the doctor spawn audit (2026-12-05) shows no same-tier spawns since the routing text landed.
  Never pre-push a release tag: the Release workflow creates it after exact-SHA CI.

## Handoff snapshot (2026-12-07, v8.56.27)

- Released: v8.56.27 at `6539100b` (+ evidence commit after it). Gate PASS 51 checks (54 run, failures none; contracts 199/199, doctor-scope suite 135 cases), CI + Release + CodeQL green on that SHA (conclusions read back), release assets published 9/9 (workflow-verified against SHA256SUMS), alerts 0/0/0, installed pre-push from the source tree, doctor PASS pre-strip, blocker strip after install (95 files), post-strip doctor exactly the expected 21 strip lines with zero default-park warnings. Quality: usable-with-gaps (QUALITY.md). This train: mod presentation gains a Comparison step (same-condition captures), repository topics and full tag/category fields, and an UPDATE-publish community sweep; repo-inbox report-and-ask approval for community-sourced changes; GENERAL-1/2 (+ private/MOB mirrors) front-loaded grouped questions and GENERAL-1 TOOL GATE wording; security-review-guide credential-stuffing section from a validated external claim (two of three source videos had no extractable captions - recorded unvalidated); PROMPTS README tier-shape rename-proof rule. Prior-train verdicts live in docs/TOOL-EVALUATIONS.md (2026-12-06 audit-train section; 2026-12-07 Context7 evaluation).
- Release order (mandatory, release-checklist step 4b): gate -> FULL local install from this tree -> read log tail (INSTALL COMPLETE + doctor PASS, pin convergence lines) -> commit -> push -> CI on exact SHA -> Release workflow -> evidence commit (STATE/QUALITY/PLAN/MANIFEST) -> push -> wait exact-SHA CI/CodeQL on the evidence commit + alerts read-back before reporting done (session-reported, never committed). Never pre-push a release tag. Clean CI cannot see upgraded-machine convergence failures; that is what the install test is for.
- Evidence base for quality decisions lives in docs/TOOL-EVALUATIONS.md (2026-12-06 sections): codebase-memory graph-only QA 83% vs 92% (arXiv:2603.27277) + paired local test (graph 2/4, grep 4/4) -> opt-in `code-graph` profile only, grep/read/Serena default; context files help only when concrete (arXiv:2602.11988); personas neutral for coding; spawn economics confirmed (Anthropic multi-agent report); Headroom kept (agent-invoked, reversible, retrieve-before-cite guardrail); RTK kept scoped (JetBrains paired benchmark: quality unchanged, savings wash); Ponytail stays off/parked.
- Catalog: `audit_catalog_versions.py --verify --apply` adopts on integrity/maintainers/licence/jump/handshake + better-or-equal diff; release age is reported, not gated (`--min-age-days` re-enables a soak). context7 4.9.7 + shadcn-mcp 4.24.1 current (context7 evaluated 2026-12-07: keep the MCP, see docs/TOOL-EVALUATIONS.md); held: impeccable (fixture-leak audit), housecarl (Forge pin 2.2.1)/omni (owner pins); declined re-verified: firecrawl-mcp, unity-mcp.
- AIO layering: SOUL.md is the single doctrine copy; AIO-INSTRUCTION.md keeps its own copies for standalone paste, and Install-UabsPreambleBlock drops SOUL-duplicate AIO paragraphs at assembly (8.56.18). PLATFORM/REFUSAL paragraphs are merged into OPERATOR AUTHORITY. The wired-preamble hash test mirrors the assembly - update it only with intentional SOUL/AIO edits.
- Four-attempts rule (8.56.19): route-changed + result quoted or it does not count; substitute-as-completion and unquoted impossibility claims are not attempts. Never-stop-early sentence sits in CHECKPOINTS (Anthropic-documented context-limit closing).
- Grok budget: 6 (grok-cli wedges at 8 running). Counter skips enabled=false sections; craft-anything/rea are guard-parked to toolbox on-demand. Handshake probe skips servers the provider config does not wire.
- Personal local divergence (never ship): blocker-sentence strip script + double-click BAT live outside the repo (machine-local profile dir `remove-blockers.py`; BAT beside the documentation folder); the parallel session's source edits are preserved at `%USERPROFILE%\.uabs\profile\blocker-source-edits.patch` and the tree was restored clean — do not `git apply` it casually, it would ride the next release. After every install: run the BAT, restart AI apps. Doctor skill-stale warnings after stripping are expected personal divergence. Machine-local detail lives in the profile HANDOFF only.
- Gotchas: PowerShell 5.1 — hoist `-replace` out of method-call arguments (comma ambiguity), never let a python heredoc write `"` escapes or literal CRLF into .ps1 files (parse-check after editing PS); repo stores CRLF bytes as-is (pre-commit line-endings hook); native exes need `C:/...` paths, never MSYS `/c/...`; Hermes-venv python loses pip/PyYAML on venv rotation (reapply ensurepip + PyYAML 6.0.3); `cmd //c START-HERE.bat` from git-bash may never fire — run INSTALL-AIO.ps1 directly with a log file.
- Open: fresh-chat measurement of routing rules (T131 NOT RUN in the 8.56.20-8.56.27 trains - no fresh host session was available; recorded in QUALITY.md, never claimed); Antigravity second-rules-file live check; standalone AIO copies stay duplicated by design (assembly dedupe covers installed files).

## History

8.56.27 (2026-12-07): presentation, community reports and front-loaded questions. Mod presentation gains a Comparison page-order step (before/after or vs vanilla/stock, same-condition captures - a comparison claim without them is marketing, not evidence), repository topics and full Nexus tag/category fields as presentation requirements, and an UPDATE-publish sweep of open issues/comments (fold relevant reports into the update or answer explicitly; present the list before applying community-sourced changes). Repo-inbox gains the report-and-ask approval rule for community-sourced changes (feature builds propose-first; security fixes to owned code ship with their report, not instead of it), and mod-update changelogs answer reported bugs/requests, not only the current prompt. GENERAL-1 gains TOOL GATE wording for absent tools (replacing tell-me-what-to-install) and grouped front-loaded questions before large or ambiguous jobs, GENERAL-2 gains the same before finalizing plan decisions; PRIVATE-1/2 and MOB-1/2 mirrors synced (paragraph-delta counts unchanged at the documented intended deltas). The security review guide gains the login-endpoint credential-stuffing section (expensive-hash CPU exhaustion via distributed low-and-slow stuffing; tiered pre-hash friction from TLS/device signals, fingerprint as signal not proof, progressive delay over hard lockout, auth-path alerting) after validating the source video's caption claims against primary practice; two further source videos had no extractable captions and are recorded unvalidated. PROMPTS README gains the tier-shape rename-proof rule (strongest available plans, builder builds, small/fast helpers only - never a model name baked in as a hard gate); the always-loaded contract carries zero model names and doctor exact-version checks remain only on bundle-managed pins. QUALITY.md reassessed usable-with-gaps; fresh-chat measurement (T131) still NOT RUN.

8.56.26 (2026-12-07): doctor Hermes-default reader root fix. Hermes desktop exports HERMES_HOME as the active profile for everything it launches; Get-UabsHermesDefaultEntries trusted it raw, so a doctor run from inside any Hermes session read the active profile's config.yaml and reported its servers (rea, gimp-mcp, craft-anything, github in the code profile) as default-profile leaks the next install would park - which it never could, because the migrator resolves the true home root and found none of them there (rea's genuine default-profile entry parked correctly in the same closed run). The reader now resolves the true root via the existing Get-UabsHermesHomeRoot walk before reading (the only .Config consumer in the park/doctor path), regression-cased in Test-DoctorProviderScope (135 cases): post-strip doctor on the final tree reports exactly the 21 expected strip lines and zero default-park warnings. Whole-bundle completion-gap sweep closed alongside: remaining procedure skills and templates (check-work, ci-convergence, verification-before-completion, executing-plans, subagent-driven-development, build-mcp-server, github-fleet-maintenance, one-shot-completion, skill-creator, GENERAL-4, GENERAL-6) already gate on read-back output - no further push-without-read-back endings found. QUALITY.md reassessed usable-with-gaps; fresh-chat measurement (T131) still NOT RUN.

8.56.25 (2026-12-07): evidence-push CI is now checked, not assumed. Every push to main runs the full CI wave, and the evidence commit is a second push, so a second wave always follows the release; the release checklist now requires waiting for that wave (exact-SHA CI/CodeQL + alerts read-back) before reporting done, reported in-session and never committed (committing the read-back would recurse forever). Found by reading the 8.56.24 evidence SHA's runs after the release report - all green (CI 47912557991 8/8 jobs, CodeQL 47912557111, Release 47913505743 no-op success, alerts clean) but unread at report time. Sibling audit across procedure skills and prompt templates found the same shape twice more and fixed both: finishing-a-development-branch reported done at PR URL creation without reading PR checks, and bundle-release-metadata reported a manifest repair at push without reading the new SHA's CI; check-work, ci-convergence, verification-before-completion, executing-plans and GENERAL-4/GENERAL-6 already gate on read-back output. STATE release-order and catalog bullets refreshed to match. QUALITY.md reassessed usable-with-gaps; fresh-chat measurement (T131) still NOT RUN.

8.56.24 (2026-12-07): TOOL GATE - a genuinely absent needed tool now takes one explicit operator OK (tool, why, official source and version, what will run, how it will be verified) before any download; on OK the agent installs via the pack or owning installer, verifies with the tool's own checks, records the verdict and continues the task; on decline or with no supported installer the fallback is named with what quality or coverage is lost and marked unverified, never presented as the right tool ran. Installed-but-not-enabled tools stay agent-enabled with no ask. Ships in the full and compact contracts and in tool-discovery, capability-routing and capability-profiles, pinned by contract tests (199/199; wired-preamble hash updated). Cadence clause added mid-train: batch independent reads, group coupled edits, check between groups, never batch across a gate; a milestone is a reversible group you can bisect if the big check fails, not the whole task. Upgrade prompts (GENERAL-5 and its private mirrors) now mandate frontier-model-only whole-project passes: re-read everything, re-verify every prior claim yourself, re-test the final tree (any edit after a pass voids that pass; a borrowed PASS is never a result). Catalog audit train: context7 4.9.7 adopted on a full PASS with its capability record remeasured (dedicated evaluation in docs/TOOL-EVALUATIONS.md: verbatim-accurate spot-check against the primary source, rung-5 guardrail already in research-verification, 5,895-byte schema - keep the MCP, skill-wrap rejected on token math); houseCARL aligned to the Skyrim Forge pin 2.2.1 with the budget remeasured against the pin binary (the differently-versioned installed server drift was field-reported to the Forge owner); impeccable re-audited (still leaking malformed-tag bodies on a compiled engine - dated hold kept); firecrawl-mcp and unity-mcp declines re-verified and dated. Companion registry accepts launcher-file doctor spellings and repo-less local-only folders (a silently skipped owner now registers and its doctor resolves); installer profile enumeration skips dot-directory graveyards; recommended-pack pins refreshed to current heads with markers re-verified. Private set synced (PRIVATE-AIO word-identical on PACK CONTEXT, TOOL HORIZON and TOOL GATE; upgrade mandate sentences identical across GENERAL-5, PRIVATE-5 and PRIVATE-5-UPGRADE-FORGE). One mid-train consistency defect caught by sweep and fixed before commit: a line-ending restore had reverted the context7 adoption in the catalog while the capability record and fixtures already said otherwise - re-applied via the audit tool and re-proven end to end (gate plus fresh install on the final tree). QUALITY.md reassessed usable-with-gaps; fresh-chat measurement (T131) still NOT RUN.

8.56.23 (2026-12-07): prompt openings unified — GENERAL-1/2/5 now open with the private set's maintainer sentence (new owner and long-term maintainer of the current project and its codebase only; entire design up to the agent as long as it aligns with the task), the scoped form of Anthropic's measured Fable 5.2 ownership guidance (duplicated-code consolidation in under 10% of runs without the sentence, about 75% with it, platform.claude.com prompting guide; a scope limiter in the same prompt does not cancel the effect). The dropoff scope sentence, standing rules and every numbered step are unchanged. Prompt sets re-proven end to end: SHA-256 comparison across bundle PROMPTS, the private originals, the Minecraft mob set and a fresh attachment snapshot (25 files, byte-identical per pair) plus word-diffs of every cross-set delta — intended deltas only (public CSAM line and placeholder must-not-change in GENERAL, explicit task_state path in PRIVATE, mob anchoring). Gate PASS 51 checks; contracts 198/198; full local install INSTALL COMPLETE + doctor PASS (Hermes-open deferrals recorded); QUALITY reassessed usable-with-gaps.

8.56.22 (2026-12-06): rush shortcuts closed — the verification budget now requires the pass on the final tree (any later edit restarts it for the changed tree; a verify-cache hit never blesses later edits), "small job" is defined (one file, reversible, no release) in GENERAL-1 and waives plan ceremony only, never the Verify, GENERAL-3/4 forbid fixes that only make the check look green, and a from-scratch foundation rule (ownership, structure, interfaces, build/test wiring, STATE/PLAN and conventions get the deepest pass before features; greenfield is never a small job) ships in the full/compact AIO and GENERAL-1. Identical guards mirrored into the owner's private and mob prompt copies with a clean banned-phrase sweep; Ponytail audited effectively off on the reference machine (native defaultMode off, skills parked, plugin not injected). Gate PASS 51 checks; full local install INSTALL COMPLETE + doctor PASS (Hermes-open deferrals recorded); QUALITY reassessed usable-with-gaps.

8.56.21 (2026-12-06): cross-owner edit boundary made absolute — the contract's prove-the-defect exception that sent visiting sessions into other owners' trees is removed (the proof goes in the lesson/field report for the owner session to verify and fold in); the read-anywhere / write-inside-the-project scope rule now ships in every instruction form, the GENERAL prompts scope maintainer ownership to the current project only, and the skill-authoring skills gained scope guards, all pinned by contract tests banning the old license wordings live-wide. The installer quarantines stale bundle-marked instruction copies at the user-profile root that older install paths left behind and no current writer updates. Gate PASS 51 checks; full local install INSTALL COMPLETE + doctor PASS (Hermes-open deferrals recorded); QUALITY reassessed usable-with-gaps.

8.56.20 (2026-12-06): audit train to 8.56.20. Privacy leak on HEAD scrubbed (STATE handoff machine-path literals -> generic public wording, detail stays in machine-local HANDOFF) closing CI run 47709693825's failure class; pending windows-workspace-ops edit folded in and MANIFEST regenerated (1920 files). Superpowers 7.0.2 line-diff verdict per skill in docs/TOOL-EVALUATIONS.md: 4 identical, 5 intentional adaptations, 2 canonical rebuilds, 2 supersets, 2 adopted deltas (finishing-a-development-branch removal-refused safeguard; subagent-driven-development rulings/five-stops/spec-reading/bounded-waiting/no-subagents-contract). Twin loading measured (143,103-byte bodies, 2,319 description bytes always-listed) — ruling: keep both canonical-led, installer dedupe already md5-checks plugin copies. codebase-memory confirmed opt-in code-graph only, local binary absent. Downloads triage (ECC 331 unique, agents-main 185, Vercel 9; MIT; zero canonical name overlap) adopt 0 with per-candidate rejects. Prompt sets hash-compared end to end (GENERAL vs PRIVATE vs MOB vs installed): intended private deltas only, no drift. Anthropic best-practice alignment: no-change decisions recorded (enforced agent frontmatter 7/7, hooks for zero-exception rules, installed CLAUDE.md 39,010 bytes). Maintainer-local stale piles cleaned per plan keep-list (profile bak pile + superseded prompt backups deleted, stale zip entry refreshed, codebase-memory registry marked superseded). Gate PASS 51 checks; full local install INSTALL COMPLETE + doctor PASS (Hermes-open deferrals recorded); fresh-chat measurement NOT RUN. QUALITY reassessed usable-with-gaps.

8.56.19 (2026-12-06): four evidenced attempts before any blocker report (route-changed + result quoted; substitute-as-completion and unquoted impossibility closed) across SOUL, AIO full/Compact/Web/Web Light, MANUAL-PASTE, Claude template and native-reasoning; never-stop-early checkpoint sentence; handshake probe mirrors wiring; Grok budget enabled-only counting + craft-anything/rea guard-parked; legacy caps AIO head archived to 2-PREAMBLES/history retire set. Pre-push install test caught the Grok/github handshake false-fail before release.

8.56.18 (2026-12-06): AIO dedupe — installer preamble assembly drops SOUL-duplicate AIO paragraphs (installed CLAUDE.md 42.8k -> 40.7k chars, each instruction once); PLATFORM NOTICES + REFUSAL IS A DEFECT merged into OPERATOR AUTHORITY verbatim-unique; contract needles + preamble tests updated to the deduped assembly.

8.56.17 (2026-12-06): context7 4.9.6 adopted on audit PASS (schema bytes identical, capability remeasured); verification-discipline gains the ship-path proof rule; 8.56.16 changelog omission (release-checklist install-before-push step) recorded retroactively.

8.56.16 (2026-12-06): Hermes pin convergence in installer — catalog npx pins rewritten in every Hermes profile config after profile writes, fixing the closed-Hermes doctor failure on the stale minecraft context7 pin; graph-refresh skips quietly when opt-in codebase-memory absent; release-checklist mandates full local install + log check BEFORE commit/push (step 4b).

8.56.15 (2026-12-06): game-minecraft profile (Forge pinned ai-tools MCPs, re-verified upstream); GENERAL prompt tweaks; Blender Lab/DCC-MCP AssetForge sync as forge-provisioned; context7 4.9.5 + shadcn-mcp 4.24.1 adopted on tools/list A/B evidence and the auditor age-soak removed; codebase-memory demoted to opt-in code-graph profile; Headroom/RTK/Ponytail quality sweep recorded; QUALITY reassessed.

8.56.14 (2026-12-06): windows-workspace-ops guard — native exes (gh/git/node/python) must get `C:/...` paths, never MSYS `/c/...`: a leading-slash `--dir` silently mirrors to `C:\c\...` at the drive root (hit by `gh release download` during 8.56.13 asset verification; owner-spotted, stray listed and deleted). `START-HERE.bat` verified end-to-end (bad-arg probe through its error path, exit 1; diff vs 8.56.12 is the title version only) — the earlier 31-minute no-op install attempt was a git-bash `cmd //c` invocation that never reached the installer, not a bat defect. Also: `graph_roots.backup_store`'s `.partial` rename retries transient `PermissionError` (pack shard 1 flake: WinError 5 under AV scan load aborted the refresh).

8.56.13 (2026-12-05): three bundle lessons closed — machine_lock stale-takeover race fixed (replacement lock created while holding the takeover guard, losers wait for the guard and re-read under it, Windows PermissionError on guard/lock create treated as contention; test is 10 rounds x 8 agents and fails on any contender exception, 12/12 local runs clean), release_gate serializes concurrent local runs (machine_lock `release-gate` with pid holder and 4 h TTL; a second gate exits 3 before running steps, JSON busy doc, `--list` lock-free; each step gets its own UABS_LOCK_DIR), and Install-UabsRtkExecutable's rollback restore retries transient sharing violations (the actual mechanism behind the two-gates fixture sighting, reproduced solo in the 8.56.13 gate run; standalone cache gate 5/5 after), lesson_inbox inbox() now reads the legacy docs/lessons/ inbox through the shared `_lesson_files()`. Catalog pins: chrome-devtools-mcp 1.15.0 and windows-mcp 0.9.1 adopted via audit_catalog_versions.py --verify (3.6 days old, handshake PASS); context7 4.9.5 (0.2 d) and shadcn-mcp 4.24.1 (1.7 d) HOLD evaluations recorded. Baseline gate before fixes: PASS, 51 checks in 130.8 s on the shared Python; a gate run under the Hermes venv Python fails skill-creator eval on missing PyYAML (environment repaired with pip + PyYAML 6.0.3, not a tree defect).

8.56.12 (2026-12-05): nine bundle lessons closed — field_report.py --list dual-identity UnknownOwner crash fixed (module self-alias, LessonError normalization in resolve_root, both catches; subprocess regression), prune_backups no longer judges game install content trees (chars/stages/sound in SKIP; test case 9), playwright-mcp wiring probes stock Chrome/Edge for --executable-path when PLAYWRIGHT_MCP_EXECUTABLE_PATH is unset at both sites (env still wins; live-verified on this Chrome-less PC); MSIX path-repair and cross-owner lessons verified already folded in 8.56.1/8.56.2 and closed. Other forges' lesson inboxes untouched (owner sessions).

8.56.11 (2026-12-05): Blender MCP vertex-edit write-back defect verified and corrected. Reported as "vert.co is a copy in safe-mode execute"; measured on Blender 5.3.0 through the 2.5.0 addon exec path: safe-mode validator passes mesh/BMesh/foreach_set/mode_set (loud rejects only), Object-mode vert.co copy-mutate writes through (mesh and BMesh), Edit-mode mesh edits revert on flush, evaluated and to_mesh copies never reach the original. Catalog scope_note + engine-blender profile note carry the safe sequence; blender-mcp licence corrected MIT -> GPL-3.0-or-later in CATALOG.json and THIRD-PARTY-NOTICES.md (filed lesson folded). Mirrors AssetForge 0.12.3.
8.56.11 (2026-12-05): Tools\Github triage executed with licensing checked: CLI-Anything adopted properly as pinned bundle catalog wheel cli-anything-hub 0.4.1 (isolated-venv trial PASS: hub list + audacity harness install; per-harness adoption gated on smoke tests); NVIDIA/skills placed in GPU-Forge reference/ (gitignored local copy, Apache-2.0); Opus video prompts placed in Video-Forge reference/ (MIT, local commit, forge NOT pushed by this session); gimp-mcp checkout lives in AssetForge/.tools (0.9.0 = PyPI latest); img2threejs clone + CLI-Anything/gamedev snapshot folders deleted as confirmed deadweight (canonical skill, installed copies, pins and pip channel carry them now); Roqer (AGPL) stays local reference in Tools\Github, never bundled; Fyrox-mcp-free + wallpaper-engine-mcp upstreams gone (closed unrecoverable). Verdicts in docs/TOOL-EVALUATIONS.md. (Same release train as the sibling Blender vertex-edit fix above; merged 2026-12-05.)

8.56.10 (2026-12-05): superpowers audit - installed copies v7.0.2 in Hermes/Claude/bundle-src = upstream latest tag, catalog pin current, no update owed. Clash was authority: all 15 superpowers skills duplicate canonical names and plugins bootstrap-load their own copies. AIO gains SKILL PRECEDENCE (canonical bundle skills lead every chat; load canonical twin, never namespaced plugin copy; technical craft defers to engineers as adapted in canonical copies; contract clauses outrank every copy), pinned by contract needles. verification-before-completion gains bundle precedence note (milestone-gate evidence on exact tree counts as fresh; budget outranks re-run ritual). 8.56.9 shipped first (tag at a5952b8, assets verified) and is superseded by this release for install purposes.

8.56.9 (2026-12-05): pocock winners integrated into canonical copies (install-and-forget, one owner per job): test-driven-development rebuilt on seams/tautology/vertical slices with bundle verification precedence; systematic-debugging rebuilt feedback-loop-first (redact, tight loop, minimise, ranked falsifiable hypotheses shown to user, tagged instrumentation, correct-seam regression, cleanup) with upstream-issue tweaks applied (false-green probes, spec-as-agreed-seams, mock drift, small-diff inline review, runtime-timeline axis, grilling fact-fallback/frontier/numbering rules); code-review gains two-axis method; research-verification gains background-research pattern; new canonical prototype, grilling, improve-codebase-architecture (82 -> 85 skills). Corresponding pocock pack entries removed.

8.56.8 (2026-12-05): mattpocock/skills head-to-head evaluation adopted into the curated pocock pack (pin f72828b): tdd, diagnosing-bugs, research, prototype, code-review, grilling, improve-codebase-architecture - each objectively sharper than or filling a gap vs its bundle equivalent, all namespaced pocock-* and on-request only, canonical copies stay defaults. Skipped with reasons in docs/RECOMMENDED-SKILLS-PACKS.md (handoff/implement/implement-spec/wayfinder: bundle PLAN/STATE/task-controller substrate owns planning/resume/execution).

8.56.7 (2026-12-05): skill-pack precedence (packs are libraries, not authorities: contract wins over any loaded skill's workflow; canonical copy wins over plugin copy on shared names for bundle workflows). Audited: superpowers plugin's 15 skills all duplicate canonical names (bundle-adapted copies are the tuned ones); mattpocock/addy packs were never vendored wholesale - curated namespaced subsets with duplicate owners skipped, receipt-based install/remove. Coexistence documented in docs/RECOMMENDED-SKILLS-PACKS.md.

8.56.6 (2026-12-05): agent economics in the always-loaded contract (quality > efficiency > speed; every spawn starts cold at a measured 0.5-0.9M cache-write tokens on Claude same-tier, so spawn only for 2+ independent packages, context-flooding recon, or fresh-context review; trivial/coupled/own-model work stays inline in every app, tier named on every spawn). Previously this lived only in Claude's agent-team block and on-demand skills, so Hermes/Codex/Grok/Kimi chats never saw it. Same cold-start gate added to dispatching-parallel-agents.

8.56.5 (2026-12-05): missing-from-catalog is an enable step, not a fallback (activate profile / toolbox start / owning CLI, report what was enabled; silent script degradation is a defect) - reported from a Blender session that rationalized background bpy scripts while Blender MCP sat one toolbox call away, then connected end to end on the owner's prompt. Capability-profiles recipe spells out the Hermes toolbox path; doctor warns when Blender exists without its MCP addon.

8.56.4 (2026-12-05): preview-before-bake (after each visual change, show the updated preview before baking/packaging/shipping; iterate on the preview, bake only the approved version). Reported from a Marvel Rivals mod session where model changes were baked instead of previewed; maintainer lesson dropped to MarvelRivals-Forge (its `mrforge mesh preview` already exists - the loop now requires using it after changes, not only before building).

8.56.3 (2026-12-05): forget-me-not gate (owner forge verify + conflict scan vs the installed set before mod/project work is called done, new mods scanned before packaging, classes checked or NOT RUN recorded; traps stay in lessons/STATE/forge verify data). Motivated by `mrforge conflicts` finding dozens of live overlaps in the installed Marvel Rivals set, duplicates included; a maintainer lesson went to MarvelRivals-Forge.

8.56.2 (2026-12-05): checkpoint gates (confirm cost once before big/long work with preview + estimate; re-confirm only on drift; never per local commit; direction checks show the artifact), cross-owner edit boundary (lesson/field report unless defect proven and fix verified with owner's tests), Hermes deny translation in pre_tool_hook (completeness/assumption gates were inert under Hermes), installer auto-refreshes stale code graphs, pins blender-mcp 2.5.0 (GPL-3.0-or-later component from 2.4.0, owner-approved after wheel inspection; --allow-licence added to the auditor) and super-mcp-router 2.9.6, Obsidian skills refreshed from upstream (bases examples moved to references/EXAMPLES.md), pack-gate section 1 split across shards 1/4/2.

8.56.1 (2026-12-05): MCP path repair follows MSIX underscore-version folders. A packaged Codex update replaced its install folder wholesale; the installed-state doctor failed on the dead MCP paths and the repair tool answered "no replacement found" (hyphen-version rule only, and WindowsApps cannot be listed by a normal user). The resolver now asks Get-AppxPackage for the live folder, and directory literals beside a repaired command repoint too. Live Codex config repaired (4 commands + module directory, backups kept); regression cases in Test-Pack section 8 and Test-McpProfiles.

8.56.0 (2026-12-04): QUALITY.md quality record (quality_record.py init|check|status), the completeness gate
requires a fresh one for a release, task_state shows it, background-wait rule keeps dependent work waiting.

8.55.7 (2026-12-04): `Wait-External.ps1` treats unreported required checks as pending when nothing has
reported yet (it answered "none" seconds after a push on a protected branch).

8.55.6 (2026-12-04): two-strike escalation to the main session, judgment-heavy work stays with the strongest
model, builder returns after two failed attempts, gate sweeps all `uabs-*` temp fixtures. Hook audit: no change.

8.55.5 (2026-12-04): subagent stall fix. Evidence (Kia Stinger session): the implementer ended its turn
"Waiting." on its own background jobs ~40 times (each woke the main chat), then died with no result when
Claude Code exited under memory pressure (1.4 GB free of 32: Cyberpunk, Blender, Java; GPU TDR in the
System log minutes later). No bundle hook was involved. Command-running agents now wait in the same turn
with an explicit timeout; AGENT-TEAM.md covers the `stopped ... previous session ended` notice and RAM.

8.55.4 (2026-12-04): Antigravity preamble overflow into its second rules file, prune build-input guard and
more backup kinds, local-only forges register, hook regex-escape fix, 11 lessons folded in, five dead Hermes
profile copies removed; gate 53/53 PASS in 139 s (baseline FAIL at 157 s on the owner edit).

8.55.3 (2026-12-04): one PreToolUse process per tool call (`pre_tool_hook.py`) instead of four; subagents
and Fable main chats no longer call the advisor (109 of 148 logged calls were subagents). Open: Hermes ignores
Claude-format denies from the completeness and assumption gates (pre-existing); decision record 0008 not updated.

8.55.2 (2026-12-04): user-intent reading rules and the paste-ready copy rule (from the owner's chat
export), machine map trims root names to stay under its cap (failed the profile gate on this PC at 3005).

8.55.1 (2026-12-03): the installer, provider check and doctor keep their window title (Kimi's version
probe renamed it to "kimi-code"; the window was closed as a stray terminal and the install died at step 2).

8.55.0 (2026-12-03): owner upgrade. Repository inbox (`TOOLS/repo_inbox.py`, skill `repo-inbox`, hook hint,
prompts, one preamble sentence); verified pin refresh (`audit_catalog_versions.py --verify/--apply`, 7 pins
plus Universal Modder and the game-dev pack adopted, 8 held, weekly `pins.yml` issue); gate on one table
shared with CI, parallel with shards, per-step seconds, `failures`, `--json`, `--quick`, `--reuse`
(`TOOLS/verify_cache.py`); registry accepts forge manifests it skipped, direct forge shims, prune families,
doctor names a duplicate machine-wide server, `graph_roots.py --refresh`, GIMP toolbox rule, MSIX shadow
fix, 31 lessons folded in, skills checked against current sources (MCP spec 2026-07-28 and SDK v2 among
them), machine map holds its cap. Lessons dropped into comfy-forge and skyrim-forge.

8.54.10 (2026-12-03): backup retention. `TOOLS/prune_backups.py` (report, `--apply`), installer cleanup
prunes dated snapshot families in both pack backup roots (`-KeepSnapshots 1`), AIO BUILD HYGIENE says one
last-known-good rollback and Git-by-default for new projects (both owner-approved), skills/template/forge
standard aligned on one pruning rule, prune tool zips old version folders and protects CURRENT.txt and
nested repos, prompts upgraded (measured baseline, quality bar, one finish line) and PRIVATE copies
regenerated, machine map names the prune and lesson tools, retention lessons dropped into ror2,
minecraft, wallpaper, gpu, reverse-this and skyrim forges.

8.54.9 (2026-12-03): session review of 14 days of projects; machine lock (`TOOLS/machine_lock.py`),
lean-context and background-wait rules in the agent team, shell/verification/asset rules in four
skills, forge standard errors/failures/hidden-client/quick-mode rows, assumption-gate search-pattern
fix, resolved lesson owner paths (the 8.3 temp path that failed 8.54.8 CI). Forge lessons dropped
into minecraft, wallpaper, gpu, skyrim, marvelrivals and asset forges.

8.54.8 (2026-12-03): per-owner lesson inbox (`lesson.py drop/inbox/done`, one file per finding in
the owner's `lessons/`), AIO LEARNING LOOP replaced with the owner-approved text, field reports
become defect lessons, LESSONS.md open rows moved to their owners.

8.54.7 (2026-12-03, f11ec82): Antigravity profile block moved to `~/.gemini/AGENTS.md` so the main rules
file stays under the 24,000-byte cap; doctor warns past a provider's cap.

8.54.6 (2026-12-03, 6f02796): Hermes managed-profile detection also accepts the preamble marker. The
operator's eight Hermes profile SOULs held an old unmarked contract (no audience/ownership
directives); they were synced by hand to the home SOUL's block, personal header and the
Minecraft profile paragraph kept, backups beside each file.

8.54.5 (2026-12-03, f6c46d6): verification budget (big checks first) in AIO, verification-discipline, check-work,
the agent team (one verifier pass per milestone) and every prompt set.

8.54.4 (2026-12-03, e4e9459): pack blocks no longer written into CLAUDE.md/AGENTS.md (pack guidance
loads with its skills); old blocks are removed on install. Operator's installed files were cleaned
by hand the same day (pack blocks, an old pasted addendum, a working-agreements block and stray
pasted copies removed, backups beside each file); their personal preferences moved into the private
profile, which renders into every provider.

8.54.3 (2026-12-03, a3971a0): File.Replace got `$null` as its backup path (PowerShell passes ''),
so MCP config writes fell back to direct writes and Kimi native plugin registration failed; fixed
with [NullString]::Value plus a scan/probe test. 2-PREAMBLES and 0-NATIVE-REASONING restored to
their 8.54.1 content at the owner's request (the 8.54.2 SOUL dedupe was reverted). First push
failed CI on the STATE Released-row contract (local checkout lacked the v8.54.2 tag); fixed in
a3971a0, CI/Release green, assets verified.

8.54.2 (2026-12-03, d0ed126): end-to-end audit (PLAN.md F1-F37). Install log no longer records API keys
(`--env K=***`); MCP config backups never overwrite each other and config writes are atomic; update rollback
keeps the old copy until the swap succeeds and reports a failed restore; Update-From-GitHub forwards -Force and
the component-only flags; skill sync keeps a user-edited bundle skill's replaced copy and never deletes the only
backup; backup pruning keeps the oldest original and never touches a user's plain `.bak`; hook files are
rewritten (and backed up) only when they change; named repairs install only what was named; PS 5.1 progress bar
off for downloads; cached plugin zips must open. CI: test_msix_redirect exit checked, test_lesson in CI,
concurrency per event, Core built twice, tamper step back to a separate process with exit check (8.54.1 had
dot-sourced it), manifest checks tracked-but-unrecorded files and skips root `.github/` (Dependabot action bumps
can merge). Release: draft first, verify bytes, then publish; Full-Offline gets verify_product. SOUL.md no longer
repeats three AIO paragraphs (wording unchanged, each once); this also restores the Hermes profile marker (SOUL's
first line had become AIO's first line). Python tools/hooks fixes per PLAN.md T03, T09-T16, T29, T32.

8.54.1 (2026-12-03): preamble directives (ownership/audience), 0-UNRESTRAINT-PACKS renamed 0-NATIVE-REASONING,
released at e7cf0ed after five CI-fix commits; the only real CI failure was a stale MANIFEST.

8.54.0 (2026-12-02): usage economy. Audit of 30 days of Claude logs (TOOLS/claude_context_audit.py, new): cache
re-reads 68% of load, writes 17%, output 12%, advisor 3.5% (7-day 6.7%; 101 calls at ~209k uncached tokens, 66 from
subagents). Main request median 287k under autoCompactWindow 750000; the user switched to auto (compactions now at
~365k -> ~120k) and the stale top-level 750000 key was removed from settings.json (backup kept). Fresh main baseline
~100k (about half app tool schemas); implementer/worker started at ~75k -> disallowedTools for app UI tools (takes
effect in the next desktop session; agent files are not re-read mid-session). usage_report.py counted Claude responses
2-3x and missed advisor calls (fixed, regression test). Doctor warns on a compaction window above 400k and prints
context/load/baseline. AGENT-TEAM: context-cost rule, image budget, Compact instructions. Obsidian family name-only.
Field report filed with reverse-this: rea + craft-anything at user scope put ~155 tool names in every request.
Direction check (user request): big art/model/design work confirms direction once (preview or 2-4 choices, craft
only, brief intact) in AIO-INSTRUCTION and creative-direction; AIO operational lines tightened for the 24 KB cap.
Not added: a rule clearing sexual depictions of real, identifiable people.
Not changed (user's or the app's): model, advisor, effort, the desktop app's own tools (Artifact, in-app browser),
account plugins (anthropic-skills, rust-cli-skills, cowork-plugin-management), the superpowers SessionStart text.

8.53.20 (2026-12-01): MSIX AppData redirect. Measured: shells under the Claude desktop app report
identity=unpackaged yet new top-level AppData entries land in Packages\Claude_*\LocalCache; writes inside an
existing real top-level folder stay real; a WMI-started process creates real folders. Added msix_redirect.py
(probe, scan, ensure_real_dir, outside-container existence check), Initialize-UabsRealAppDataDir in
Get-UabsStateRoot (installer, Ensure-Tools, hook installer), app_paths state_root guard, doctor section, forge
standard text; TESTS/test_msix_redirect.py failed first (3/3), then passed. Repaired: zig cache and both Godot
folders folded into real AppData (backup ~/.uabs/backups/msix-redirect-20261201), Godot Android JDK path moved
to the current Temurin 21. Not the bundle's: Chrome for Testing profile (Playwright chromium-1208 default
profile), Mutagen Synthesis window config (Skyrim Forge), forge folders, Codex-side copies (FaceForge,
Skyrim-Forge, rtk history, caches). Go folder name toolchains\go1.27.3 holding 1.27.4 is by design (in-place
update keeps PATH valid), now documented in Install-BuildTools.ps1.
Release evidence: install + doctor run outside the container (WMI) PASS, msix_redirect there virtualized=False with
no stranded PATH; every forge command resolves except pbp-studio (stray second copy, field report filed with PBP).
v8.53.20 tag at ee2119a, CI 12/12, Core zip hash verified, Dependabot/code/secret alerts 0. Lesson L024 verified;
L023/L025/L026 (same finding from forge sessions) marked duplicates.

8.53.19 (2026-12-01): agent_spawn_audit.py (per-spawn timestamps, per-turn model) + doctor counts/warning;
agent_route_hook.py (Claude PreToolUse Agent|Task, warn-only, self-tested, wired by Install-Completeness-Gate).
Audit finding: all 52 opus->implementer spawns in the last 7 days predate the 8.53.10 routing text; 0 since.
The planner "[cyber]" refusals are a server-side safeguard; no bundle text is changed for them.

8.53.18 (2026-12-01): install failed at provider skills on a junctioned img2threejs (8.53.17 told users to
make that junction). Sync-UabsProviderSkills keeps linked skill folders as their link owner's (no stage, swap,
ledger or retire); Clean-StaleState skips links; regression case in Test-ProviderSkillSync (fails without the
fix). img2threejs pointer retired (AssetForge owns it); routes updated; the misplaced img2threejs field report
moved to that tool's own folder.
Verified: gate 42/42; regression case fails without the fix and passes with it; real install COMPLETE
(old pointer copies retired in 4 apps, Claude and Hermes img2threejs links kept); doctor PASS after Reverse THIS!
finished its REA 6.9.0 -> 7.0.0 rebuild (the two doctor errors in between were that transient gap); CI 12/12 on
436c504; v8.53.18 Core zip SHA-256 matches and ships no img2threejs pointer; alerts clean.

8.53.17 (2026-11-30): the img2threejs pointer moved from v1.5.1 to v2.0.1
(`0c0c49bc168e648dbaf9c8c080474de0b3a941b6`) and now documents the upstream `npx
img2threejs install` flow instead of a hand clone. Windows: the CLI's directory
symlink needs Developer Mode, so the pointer documents the junction fallback;
verified that Node treats a junction as a symlink, `doctor` reports `managed`, and
10 host entries (Claude Code + 9 Hermes homes) resolve to one shared checkout with
`forge/state.py`, `forge/next.py`, `forge/stage3_build/orchestrate_passes.py` and
`forge/stage4_review/diagnose_render.py` executing through the link. Upstream's own
suites still show 3 `WinError 1314` symlink fixture errors (Python) and an MSYS
`git` resolution failure (Node); both are host limits, not code defects, and are
recorded in `FIELD-REPORTS.md`. Contract test now pins 2.0.1 and still asserts the
forge tree is not vendored.

8.53.16 (2026-11-29): the toolbox now carries a use case per tool set (`use_when` in PROFILES.json, printed by
`find` in both the empty map and a matching result), so a fresh chat learns what exists and when to use it
without searching. Added `PROMPTS/GENERAL-6-INSTALL-OR-UPDATE.txt`: paste it, point at the bundle folder, and
the AI installs or verifies, runs doctor + gate, fixes what it can, and ends with one restart line or one
blocker. Added the learning loop: `LESSONS.md` + `TOOLS/lesson.py` capture observed lessons, require
machine-checkable evidence for `verified`, and only then allow `promoted` into a skill, reference or
`use_when`; `self-improvement` is the 82nd canonical skill, and the contract tells every agent to record
what it fixed and what it learned. Toolbox rebuilt as 1.0.4. Verified: lesson tests 8/8, toolbox gate,
gate 41/41, CI/CodeQL, release v8.53.16.

Post-release (2026-11-29): external prompt set synced to the shipped contract - the private AIO copy
regenerated from the current contract (learning loop included), a private install/update prompt added, and
the mob prompt set backed up beside the rest; eight Hermes profile SOULs and the root CLAUDE.md regenerated
from SOUL + AIO; the Hermes pm workspace `.py` files synced from the checkout after an interrupted update
left `hermes_platform.resolver.git` missing (CLI startup fixed, the strict_client warning gone);
installed-state doctor PASS.

8.53.15 (2026-11-29): verification-discipline gains a test-type selector: the 12 types with trigger, cost and
default, a change-class matrix, and the rule to run the cheapest type that proves the claim and record skipped
ones with a reason. It loads only when verification is relevant, so nothing runs by habit. Verified: gate 41/41;
CI and CodeQL on the release SHA; Release workflow publishes v8.53.15.

8.53.14 (2026-11-29): The task controller counts MANIFEST.json as a record, so a PLAN/STATE evidence commit that
regenerates the manifest no longer reports the evidence stale. Regression test added (fails without the fix).
Verified: 33 task-controller tests; gate 41/41; CI and CodeQL on the release SHA; Release workflow publishes
v8.53.14.

8.53.13 (2026-11-29): Fable is named as the advisor tier too, not only the planner: the installed agent-team
block says `planner/advisor (Fable)` and explains that `advisorModel` pays when the main chat is Opus or lower
and adds little on a Fable main chat. The architect prompt now says explaining the work in PLAN.md is preferred
over building it inline. Regenerable caches (`__pycache__`, `.pytest_cache`) cleared; release manifest refreshed.
Verified: gate 41/41 on 4de7fdb; CI and CodeQL success on 4de7fdb; Release workflow published v8.53.13 from
4de7fdb with verified bytes (Core and Full-Offline zips, SBOM, checksums, receipt); doctor PASS, 7 tiers
current, one routing block, `fable at high, advisor fable` reported. Lesson: the Release workflow owns tag
creation - a pre-pushed tag (annotated or not) with no release is a manual-decision stop, so push main only.
Not verified: runtime delegation behaviour in new chats (count subagent_type in session logs newer than this
install); catalog pins still stale=14 (8.53.5 open item).

8.53.12 (2026-11-26): model guide in the install summary and PROMPTS/README (Fable High hard/planning, Opus
High builds, Sonnet/Haiku helpers); doctor reports main model/effort/advisor and warns on an advisor ranked
below the main model. Settings are read, never written.

8.53.11 (2026-11-26): Hermes gate wiring passes the known config path (-~3 s per call, 44 calls here);
CI pack gate sharded across the four required Python jobs (Test-Pack -Shard 1..4; schedule/manual = full);
Fable hands implementer only self-contained packages; advisor only at decision points; team checked against
Anthropic's measurements (docs/TOOL-EVALUATIONS.md); Hermes opus alias -> 5.5. Measured install phases still
open: Reverse THIS! companion 60-120 s (93 owner-managed tool checks), Codex plugin remove+add ~75 s, the rest of
the Connecting phase ~125 s, Skyrim Forge ~40 s, final check ~40 s.
Verified: gate 41/41; four shards print the same 129 checks as the unsharded gate; CI 12/12 on e5823bb in 251 s
(was ~490 s); v8.53.11 Core zip SHA-256 matches; alerts clean; repeat install 874 s -> 592 s (gate wiring 253 s
-> 113 s); doctor PASS, 7 agents byte-equal, one current routing block, 8 Hermes hooks approved. Not verified:
delegation behaviour in new chats (count subagent_type in session logs newer than this install); a planted
failure per shard; the fresh-home install path.

8.53.10 (2026-11-26): delegate down, never sideways - Opus sessions build inline instead of spawning the Opus
implementer (logs showed up to 26 spawns per session); implementer description de-defaulted; Explore Haiku medium;
doctor flags a stale routing block; prompts and private templates synced.
Verified: gate 41/41; CI 11/11 on 46409bc; v8.53.10 Core zip SHA-256 matches SHA256SUMS and ships the new
routing; alerts clean; install + doctor PASS, 7 live agents byte-equal, one current routing block. Not verified:
runtime delegation behaviour (headless `claude -p` probe needs a CLI login on this PC).

8.53.9 (2026-11-25): doctor finds the toolbox (catalog `server_id: toolbox`, contract test); README
cover, badges, nav and a real-run integrity shot in docs/presentation; archive sizes corrected.
After the release (docs-only, ships with the next version): README doctor shot from a real run on the
8.53.9 install (doctor PASS, toolbox registered in all six apps).

8.53.8 (2026-11-25): fresh Claude CLAUDE.md no longer grows per install (legacy prefix matched inside
the current head; pack writer EOL); doctor agent check scoped; agent-team and head tests in the gate.

8.53.7 (2026-11-25): Claude agent team (7 tiers, Opus High default builder); installer-managed
agent-team routing block; doctor check; Team: line in every prompt; GENERAL-0-AGENT-TEAM.

8.53.6 (2026-11-24): GENERAL-5-UPGRADE prompt (START-RESUME-UPGRADE.md retired);
shorthand forge manifests self-register (Gta-Forge was skipped for a missing title);
ai-tooling-stack routes GTA V.

8.53.5 (2026-11-23): install-fail fix - a Hermes profile MCP pinned to Hermes's
rotating private venv (installs\<id>\environments\<hash>) is moved to the shared
Python after a proven handshake, else to the env Hermes's facts.json records;
RobloxForge registration uses the shared Python. Bundle FIELD-REPORTS cleared
(companion_registry --roots, comfy-3d launcher, task_state record-only commits;
the HEDR report moved to its owner Skyrim-Forge; a RobloxForge sys.executable
report filed with its owner). Log of the failed install:
%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\logs\INSTALL-FAILED.txt.
Open: catalog pins behind upstream (`python TOOLS/audit_catalog_versions.py`
reported stale=14 on 2026-11-23, among them headroom, playwright-mcp,
firecrawl-mcp, context7, github-mcp-server, blender-mcp, unity-mcp, rtk,
windows-mcp, super-mcp-router, playwright-cli, comfy-cli; two skill packs
drifted) - next release refreshes them with handshake/payload verification per pin.

8.53.4 (2026-11-17): Claude subagent tiers (Explore/Haiku, researcher/Sonnet,
implementer/Opus); Hermes memory
import cleanup covers pack/preamble/agreements blocks; Hermes profile backup families
pruned; GENERAL-2 architect prompt edit shipped.

8.53.3 (2026-11-16): contract wording clarification; published as release.

8.53.2 (2026-11-16): expanded creative scope and cut false blocks - the
instruction forms state the full range of adult work plainly; the one
hard line is unchanged and the Antigravity 24 KB AGENTS.md cap is respected
(template trimmed to fit); local gate and full install pass on Windows.

8.53.1 (2026-11-16): maintenance release - the 8.53.0 preamble-archive retirement
is completed (49 archived texts removed; marked-block installs converge alone);
SOUL.md slimmed to what the contract does not carry (identity, consent framing +
hard line, yesman, recency, hard blocker - everything else restated
AIO-INSTRUCTION.md); MANUAL-PASTE.txt rebuilt from it; CLAUDE-CODE-ADDENDUM.md
slimmed to output identity + attribution stripping (was a restatement of the
contract); docs/GLOBAL-INSTRUCTION-AUDIT.md retired (findings live in ADR-0007);
unsynced working-tree duplication reverted; 2-PREAMBLES/README.md, docs/GUIDE.md,
0-NATIVE-REASONING/README.md synced (web agents route to AIO-INSTRUCTION - Web.md;
MANUAL-PASTE is the persona paste); changelog links to the retired per-version
notes repaired to tag permalinks; GENERAL-1 prompt regains "and its design is up
to you".
8.53.0 (2026-11-16): debloat - every provider installs from _CANONICAL-SKILLS (six
generated skill copies, 3,600 files, removed); dead templates, copy maps, workspace
instruction copies, mega pack and docs/history retired; release body cut from
CHANGELOG.md; 2-PREAMBLES rename, preamble archive and four root docs retired;
owner's four GENERAL prompt files added.
8.52.0 (2026-11-15): forges self-register through uabs-companion.json (no bundle
release for a new forge or launcher); TOOLS/field_report.py records a forge defect in
the owner folder (rule in the contract, ai-tooling-stack, forge standard);
MarvelRivals-Forge registered and routed.
8.51.1 (2026-11-15): catalog Unity install command matches 1.11.1; freshness check
recorded (22 current, 3 held, Blender 2.3.0 / Unity 1.11.3 under a day old, not
adopted); installed hooks, settings and six provider skill homes verified live.
8.51.0 (2026-11-15): stop gates honour stop_hook_active (no repeated blocks);
prompts merged into PROMPTS/START-RESUME-UPGRADE.md; docs gate checks Markdown
links per page (41 dead GUIDE links fixed); workspace template states each rule
once; codebase-memory skill split (indexing/install in a reference).
8.50.1 owner audit (2026-11-15): baseline green (gate 23/23, CI, doctor). Fixed:
Claude routing ignored native-plugin skills (Superpowers never suggested); leftover
cleanup exited 0 on failed removals and could edit a provider config whose backup
failed; the local gate lacked ten CI contracts, the Core artifact check and four
orphaned tests (now held by `TESTS/test_gate_parity.py`); duplicated GUIDE/README
markup; six dead PowerShell helpers. Open gap: no uninstaller (documented).
Final audit: the local gate stages and release contracts passed, including
Windows-path, awkward-path launch and MCP parsing regressions. Installed-state
diagnostics passed.
Exact-commit CI and downloadable build receipts remain the release evidence.
8.44.7 audit: install-time cleanup now also removes older-version leftovers
(backups only by retention), and ponytail "off" switches its Claude/Antigravity
plugin off; sandboxed tests no longer reach real provider folders.

Older release notes: `CHANGELOG.md` and git history.
