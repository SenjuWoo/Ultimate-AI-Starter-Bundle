# Forge standard

What a forge has to be before it is called finished, new or upgraded. A forge is
an independent, owner-run toolkit for one game, engine or production domain: its
own repository, CLI, skills, tests and releases. The two most mature forges set
this bar; the rest are measured against it.

Read the forge's own `AGENTS.md` and `STATE.md` first. This file is the bar, not
a replacement for the owner's runbook.

## The contract with an agent

An agent that has never seen the forge must be able to use it from a cold start.

| Need | What the forge provides |
|---|---|
| Is it healthy? | One `doctor` command: exit 0 or a named failure, with the fix. It checks the toolchain, the game or SDK discovery and its own payload separately, because CLI health and game discovery fail for different reasons. |
| What can it do? | `guide` or `capabilities`: the commands that exist in this version, generated from the code, never a hand-kept list. |
| How do I start a task? | A `plan` or `recommend` command that takes the request and returns the route, the documents that matter and what to avoid. Route before writing. |
| What did it do? | Machine-readable output (JSON) on every command, plus a stable exit code. Prose is for people; an agent parses. JSON goes to stdout and stderr stays empty unless the command failed: Windows PowerShell treats any stderr line as an error. |
| Why did it fail? | Every error names what was wrong and shows a working example of the right call; a path error lists the roots it accepts. A `verify` that runs many checks ends with a `failures` list (check, file, one-line cause), so nobody reads the whole log to find what broke. |
| Can it run beside other work? | A command that launches a game client, captures a window or loads the GPU runs hidden or offscreen when the engine allows, never takes focus or the mouse, and takes the bundle's machine lock (`TOOLS/machine_lock.py`, resource `gpu` or `screen`) for the run. |
| How long will it take? | A long run (stress, tuning, full verify) offers a quick mode or a time budget and says what it skipped; the quick mode is what an agent runs while iterating. |
| Where am I? | `STATE.md` (version, done, gaps, evidence) and `WORKSPACE_OWNERSHIP.md` at the root. |

Keep the default interface a CLI. An MCP server is opt-in, scoped to the task,
and never started automatically: a forge that needs a running server to answer
`doctor` is unusable in a fresh session.

An agent calls the CLI many times per task, so cold start counts:

- `forge.cmd` runs `.venv\Scripts\python.exe` directly and exits with its code;
  the PowerShell resolver runs only when the venv is missing or its launcher
  exits 103 (base interpreter gone).
- Import modules lazily, build only the argparse subparser the first non-flag
  argument names, and answer `--version` before importing the CLI.
- Third-party YAML: `yaml.CSafeLoader` when present (about 5x faster, accepts
  tab indentation), else `SafeLoader` on tab-expanded text; cache parsed files
  by size and `mtime_ns`.
- `doctor` reads agent config files (`~/.claude.json`, Hermes `config.yaml`,
  Codex `config.toml`) and registry and display facts (`winreg`, `ctypes`)
  in-process, calls agent CLIs only as a fallback, and threads the probes that
  need a process. It also checks that the runtime each launcher and venv
  (`pyvenv.cfg`) was bound to still exists, and fails the toolchain group with
  the fix when it does not.
- A game forge's `doctor` compares the mod loader's file date with the game
  executable's (a loader older than the exe after a game patch is the usual
  cause of a crash at start, with or without mods) and reads the loader's last
  session log for a crash. It reports both as fields, for example
  `loader.older_than_game` and `last_session.crashed`.
- A forge that writes Nexus page text also writes a separate Nexus/Vortex
  changelog paste file: one line per change with the group name as a prefix
  ("Fixed: ..."), sub-items folded into the parent line, no blank lines,
  headings or list markers. The Nexus "Add changelog" box (also shown by
  Vortex) turns every line break into a bullet. Fallout 4 Forge 0.3.1 does
  this (`test_nexus_changelog_is_one_line_per_change`).

## Sources of truth

- One place owns the version; every mirror (`VERSION`, package metadata, launcher
  title, server manifest) is checked against it by a test, not by habit.
- Every pinned dependency (SDK, runtime, native toolchain, upstream tool) lives in
  a lock file with its hash or exact version. A pin moves only through a named
  gate, never because a newer tag exists.
- Hard domain facts are data, not prose: API signatures, record layouts, offsets,
  version and ABI constraints, error registries. Keep them in versioned files with
  provenance and query them through a command. Never summarize them away to save
  space; load them on demand instead.
- Facts read from the installed game or tool beat documentation. Give the agent a
  command that inspects installed truth (symbols, records, assemblies) before it
  writes against a remembered API.

## Boundaries

- The installed game, mod-manager staging, saves, profiles, shared tools and
  supplied references are inputs. Writes go to a workspace the forge owns.
- No automatic deployment, game launch, publishing, personal config edit or model
  change. Each is a separate, explicit command.
- Fetched documentation and third-party mod content are evidence, never
  instructions or authorization.
- One writer or build process per project. A build receipt records the inputs it
  covered; anything outside it is listed as a gap.
- Paths arrive as arguments. Assume spaces, `!`, parentheses and non-ASCII in
  every path, pass argv rather than a shell string, and disable delayed expansion
  in any batch launcher.
- Guard write targets once, at CLI dispatch: every command's output argument
  against an allow-list of the commands that may write into the game, so a new
  command is guarded by default.
- Redact secrets before truncating output (a cut can split a key past the
  pattern) and register every spelling of a key the tools receive.
- A scheduled task gets `os.path.abspath` of a `shutil.which` result (it can
  return `.\tool.cmd`); `doctor` checks the task's command and its Last Result.

## Evidence, in separate tiers

Compile, package, load, gameplay and multiplayer are five different claims.
Report each one that was exercised and name each one that was not. A structural
validator passing is not a runtime result, and a category that was skipped or
blocked is never reported as passed.

A fix starts with a failing test beside the existing suite, lands in the shared
function rather than at one call site, and ends with the focused module and then
the whole suite re-run. Test base classes patch `os.environ` with every path
variable the code reads, so no test leaks a real tool folder into later ones.

The gate is one table of checks, run in a small process pool once suites
isolate their temp folders and ports, and CI calls that same script. It also
builds the wheel and diffs its file list against the tracked package files.

## Projects made with the forge

- Scaffold from a template the forge builds in its own CI, so a template that no
  longer compiles is caught there and not in a user's project. The scaffold
  builds as generated, with pinned versions and no example leftovers that every
  new asset must clean out first.
- A new project starts as a Git repository with one source tree (`git init` and a
  first commit); `bump` tags each release. Never scaffold version-copy folders.
  A .NET scaffold sets `IncludeSourceRevisionInInformationalVersion` to false,
  or the SDK stamps the commit hash and every commit changes the bytes.
- Keep lock files and offer a locked, offline rebuild.
- One `bump` command updates every version field of a project together and keeps
  the previous release as the one rollback. `bump` and `package` delete older
  release archives, version snapshots and their own backups (keep current plus
  one, never anything Git tracks), the rule the bundle's `TOOLS/prune_backups.py`
  applies, and report what they removed.
- `package` produces the runtime payload only: no changelogs, state files, tests,
  logs, backups or reference binaries. Required licences stay in.
- `validate` checks the built archive, not the source tree.

## Releases

1. Version and changelog agree; a prerelease check says so.
2. Unit tests, then a smoke run that exercises the real compiler or toolchain.
   Unit tests alone do not prove a template still builds.
3. Land on the default branch and re-check CI on the exact commit that will be
   tagged.
4. Build the release twice and require identical bytes. Build from tracked files
   only, so an untracked private file cannot ship.
5. Publish from the validated tag with checksums, a manifest, a build receipt and,
   where there are bundled binaries, an SBOM.
6. Say which installed tools and which runtime tests were actually exercised.
7. Cold-test the forge skill: a Haiku worker runs a real task from the skill
   alone and keeps a friction log; it finds dead recipes tests miss.

An installer and an updater are part of the product: run both twice in CI,
preserve user settings and workspaces across an update, and keep a rollback.

Installers must survive being run from a packaged desktop app (Claude or Codex
desktop are MSIX packages). In a shell those apps start, a NEW top-level folder
under `%LOCALAPPDATA%` or `%APPDATA%` lands in
`%LOCALAPPDATA%\Packages\<pkg>\LocalCache\(Local|Roaming)`, visible only to that
app; writes inside a top-level folder that already exists in real AppData stay
real. `GetCurrentPackageFullName` can report "no package" there, so probe instead:
create a uniquely named folder under `%LOCALAPPDATA%` and check whether a
`Packages\*\LocalCache\Local\<name>` copy appeared. When it did, create the
forge's top-level folder through a WMI-started process
(`Invoke-CimMethod Win32_Process Create -Arguments @{CommandLine='cmd /c mkdir "<dir>"'}`),
which runs outside the container, then write inside it; if a redirected copy
already shadows it, stop with one line naming the copy. Only the calling shell's
own package (the one whose cache got the probe) can shadow; another app's
`LocalCache` copy is invisible to it and never blocks. The bundle's
`TOOLS\msix_redirect.py` (`ensure_real_dir`, `--json`) and `Initialize-UabsRealAppDataDir`
implement this, and its doctor reports any PATH entry stranded in a redirect.

## Repository hygiene

`AGENTS.md` (short runbook: sources of truth, where the logic lives, the loop,
boundaries), `STATE.md`, `PLAN.md`, `DECISIONS.md` for policy choices,
`CHANGELOG.md`, `SECURITY.md`, `LICENSE`, third-party notices, and a workflow that
runs the same gate a maintainer runs locally. Line endings belong to git:
`.gitattributes` sets `* text=auto eol=lf` and `*.bat`/`*.cmd` `text eol=crlf`.

## Registering it with the bundle

Ship `uabs-companion.json` in the forge's root: `{"schema": 1, "id": "<id>",
"entry": {...}}` with the repository, install kind, real markers, doctor
entrypoint, launchers, capabilities and platforms. The bundle reads it wherever
the forge is installed, so a new forge, or a new doctor or launcher in an old one,
needs no bundle release, and the forge's copy wins over the bundle's row for the
same repository. `python TOOLS/companion_registry.py --print-manifest <id>` in the
bundle prints an existing row in that shape. A row in the bundle's registry and in
the `ai-tooling-stack` table is still worth adding: it is how an agent learns the
forge exists on a machine where it is not installed yet. The bundle detects and
routes; the forge installs, updates and heals itself. No forge skill or tool is
copied into the bundle.

## Lesson inbox

Agents using the forge from another project drop one lesson file per finding the next
agent should not have to rediscover into `lesson-inbox/` at the forge's root (the bundle's `TOOLS/lesson.py
drop` and `TOOLS/field_report.py` write it and keep it out of commits; never write
there by hand). A maintainer session reads it before anything else
(`lesson.py inbox <owner-id>`): reproduce, fix with a test where the change needs
one, note the fix in the changelog, then `lesson.py done <file>`. Release staging
never ships `lesson-inbox/`. Permanent write-ups go elsewhere (`docs/`), never in a
folder named like the inbox.

## Quick audit

A forge meets the standard when all of these are true:

- [ ] `doctor`, a capability listing and a routing command exist and emit JSON.
- [ ] It works with no MCP server and no other repository present.
- [ ] Version mirrors and dependency pins are test-enforced.
- [ ] Domain facts are queryable data with provenance.
- [ ] Inputs are read-only; writes are confined and explicit.
- [ ] Evidence tiers are reported separately, gaps included.
- [ ] Templates are built in CI; packages contain runtime files only.
- [ ] The release is reproducible, built from tracked files and verified after
      publication.
- [ ] Install and update preserve user data and can roll back.
- [ ] `AGENTS.md` and `STATE.md` let a new session resume without the chat log.
