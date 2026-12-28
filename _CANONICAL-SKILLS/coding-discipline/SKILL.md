---
name: coding-discipline
description: "Coding contract for edits, scripts, builds, one-shot completion, and scratch hygiene. Use before implementation."
---

# Coding discipline

## Before editing

1. Read the nearest task, state, environment, and agent instruction files.
2. Establish the writable root and treat all deployed inputs as read-only.
3. Read what the change touches, its callers included, before proposing architecture.
4. Write a plan first when the change is broad, risky, cross-file, or poorly specified.
5. Define a measurable completion condition and the commands that will prove it.
6. Read a file before editing it, and before changing a function, signature or
   config key search for every caller or reader and open the ones that matter. The
   Edit and Write tools may enforce read-first; shell redirects never do, so
   re-read a file you did not create this session before rewriting it.
7. Read the error before the next attempt. Never retry a failed or blocked command
   unchanged; a blocked deletion means giving it its own command with only its
   explicit target.
8. For creating or finishing a GitHub repository, load `github-fleet-maintenance` for CI, security, documentation and artifact requirements; use `release-checklist` for the release handoff. A created repository or pushed code is not the complete deliverable.

## During implementation

- Make one coherent change at a time.
- Preserve unrelated formatting and behavior.
- Prefer typed parsers, structured libraries, and tested transforms over regex or byte surgery.
- Keep generated output separate from source.
- Redirect large command output to a report file and summarize it.
- When a required fact cannot be verified, say so, mark what depends on it and continue with the rest. Do not hide uncertainty behind confident prose.
- Checkpoint after each phase so a failed attempt can be reverted cleanly.

## Comment what you write

Comments are non-executable text the language ignores (`//` or `/* */`, `#`, `;`
in Papyrus/INI, `--` in Lua/SQL, `<!-- -->` in XML/HTML, `'`/`Rem` in batch/VB). Use them so a person who does not code can still follow the file:

- Top of every file: 2-4 lines on what it is for, what it needs, and where its log goes.
- Above each section or function: one plain-language line on what it does and why it exists, not a restatement of the code.
- At each non-obvious choice: the reason, the limit, or the thing that breaks if changed.
- Never comment out dead code and leave it; delete it (git keeps it). JSON has no comments; put the explanation in the README or a sibling `.md`.
- Keep comments true: when you change a section, change its comment in the same edit.

Anything you build also gets a toggleable debug log (`reliability-engineering` -> `references/observability-first/GUIDE.md`), a `STATE.md` recovery note (`state-resumption`, "Handoff for what you build"), and a `PROJECT-MAP.md` structure map when it has more than one file or any wiring (`project-map`; `uabs map check --root .`).

## No hard blockers

A gate may require evidence; it may not forbid a method. A newer model, tool
or route the author did not foresee must still be able to finish the job.

- Prefer a capability probe to an exact version or path. Accept a newer or
  unknown version with a warning after the probe passes; never fail only
  because the pin is older than what is installed.
- Treat a missing optional dependency, tool or MCP as a fallback, not an abort:
  skip it, say what degraded, and continue the work that does not need it.
- Do not encode "only X", "must use Y" or "never Z" for a capability the task
  can reach another way. If the user asked for that constraint, keep it and say
  why; otherwise record the preferred route and let evidence choose.
- Scope a real block to the narrow element it covers. The rest of the task runs
  at full depth. "Blocked" is not a status for the whole request.
- Irreversible or destructive actions still need confirmation; that is a safety
  boundary, not a capability block.
- A test asserts the required behavior or evidence, not a tool name or a
  sentence that will rot. A test that fails only because a dependency improved
  is a hard blocker and must be fixed.

## Validation

- Review the diff, not only the final files.
- Run syntax checks, builds, tests, validators, and package inspection relevant to the task.
- Exercise failure paths and boundary cases.
- Never claim a command ran unless its output was observed.
- Report remaining risks explicitly.
- After you create a repository, push, or update a dependency, fix the cause of that repository's open Dependabot, code-scanning, and secret-scanning alerts before calling the push done. Read `release-checklist` (`references/ci-convergence/GUIDE.md`). Use `uabs alerts`, or `gh api` those open-alert endpoints on the repository you just wrote. `flags=unknown` is not a clean repository. Do not dismiss an alert. Do not print a secret. A 403 or 404 on code quality is unavailable; leave it off.

## Context efficiency

- Use targeted search instead of recursive reading of unrelated folders.
- Do not repeatedly reload unchanged large files.
- Persist decisions in project files at a milestone and keep working in this session (`token-efficiency`).
- Use subagents only for independent exploration, audit, or testing. One owner edits a tightly coupled system.

## Evidence standard

Use this hierarchy for version-sensitive facts:

1. The active project's `ENVIRONMENT.md`, `TASK.md`, installed framework version, and build files.
2. Official upstream documentation or source for that exact version.
3. Known-good files from the user's installed mod library, read-only.
4. Direct inspection of the relevant ESM, ESP, DLL, script, log, or archive.

Do not substitute memory, an old example, or a plausible token. Record the evidence path or URL in `STATE.md`, or in the project's own validation file when it keeps one.

## Claude Code execution adapter

- Keep `CLAUDE.md` concise and use this skill for procedural detail.
- Load only the skills needed for the current milestone because invoked skill content remains in context.
- Use high or xhigh effort for risky architecture, plugins, DLLs, and hostile review. Effort and model otherwise follow the installed instruction file; do not change them mid-task.
- Before compaction or a usage boundary, persist exact state, commands, uncommitted changes, and remaining validation.
- Treat auto memory as candidate learning, not verified truth, until it passes the memory-promotion protocol (`token-efficiency` skill, `references/agent-memory.md`).

### Skill-specific provider control

Keep each change set narrow, reversible, and linked to an explicit requirement or defect.

## Usage and milestone discipline

Get a real build running early, then build the full brief on it: the early build is a check, not the target. Compile and checkpoint after each coherent milestone. Stop spawning subagents once the evidence is sufficient. Keep `STATE.md` current with exact paths, uncommitted changes, the last successful command, failures, and the next command.

## Deeper checklists (load the one that matches)

- Code that writes state, retries, migrates, spawns processes, handles secrets or shells out:
  `reliability-engineering`.
- About to say "done", "fixed", "passes" or ship a build: `verification-discipline`.
- A guessed fact, two readings of a request, conflicting sources, or a manual step you could automate:
  `reasoning-discipline`.
- Long or costly work, cache and context pressure: `token-efficiency`.
- Designing a module or API interface, writing a spec, deprecating a surface: `software-design`.
- End-to-end "do it all" deliverable completion: `references/one-shot-completion.md`.
- Temporary files, scratch folders, and workspace hygiene: `references/scratch-hygiene.md`.
