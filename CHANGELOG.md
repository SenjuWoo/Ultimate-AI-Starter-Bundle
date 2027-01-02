## 9.15.0 (2027-01-02)

Grok Bot (xAI's desktop agent) joins as a first-class provider. The pack still ships 67 canonical skills.

### Apps

- **Grok Bot (`GrokBot`) is a first-class provider** beside Grok CLI: the same SOUL + AIO contract goes to its workspace rules file (`~/.grokbot/workspace/AGENTS.md`), the 67 general skills to the portable store it reads (`~/.grokbot/workspace/.agents/skills/<name>/SKILL.md`), and the always-on and extra MCP servers to `~/.grokbot/mcp-connectors.json` in Grok Bot's own `mcpServers` schema (the Add custom connector JSON form; the account MCP Box stays the operator's). Detection is `Grok Bot.exe` under `%LOCALAPPDATA%\Programs\Grok Bot`.
- Skill extras (`code-review-skill`, `obsidian-skills`) and MCP extras (context7, sequential-thinking, freefall, perplexity, firecrawl and the bundle's own servers) now also land in Grok Bot; uninstall, starter settings, the MCP profile helper, handshake, machine map and the installed-state doctor know the new provider.
- `INSTRUCTION-FILES/GrokBot-AGENTS.md` installs the contract by hand.

### Fixed

- **Hermes lazy MCP servers on the 2027-01-02 Hermes build:** a discovery pass woke a server the bundle had put to sleep. The shim now skips the new reconnect signal for recycled lazy servers and its source fingerprint covers `runtime.py`; the live `TESTS/test_hermes_mcp_shim.py` proof passes.
- **Hermes starter config** declares schema version 69 to match the installed Hermes migrations.

### Notes

- Grok Bot's hooks and custom rules are account-side (Settings), so the installer writes no hook there; Forge's optional Skyrim pack stays with the apps Forge installs into. The connector file was matched to the app's own schema (read from the installed `app.asar`); a live connector handshake inside the app was not run.
- `PROMPTS/STARTING AI PROMPT.txt` is a complete bare template with the Must-not-change line.

## 9.14.3 (2026-12-30)

The pack still ships 67 canonical skills.

- **Updated:** Unity MCP (`unity-mcp-cli` and its plugin) to 2.4.1. A live Unity project was not tried.

## 9.14.2 (2026-12-30)

The pack still ships 67 canonical skills.

- **Fixed:** a config file with a very long run of `#` characters could stall the Grok skill-list writer (found by code scanning).

## 9.14.1 (2026-12-30)

Tool and pin updates that arrived the same day. The pack still ships 67 canonical skills.

- **freefall 0.6.0** (opt-in screen and voice agent): builds from its release commit and lists the same nine tools.
- **mcp-for-unity 10.4.1.**
- **Upload checks** in the security hardening guide now take the file type from the content, never from the name or `Content-Type` (from the upstream fix).
- **Fixed:** the pin updater moved a source-built tool's version and tag but left its commit on the old release.

## 9.14.0 (2026-12-30)

Grok, Kimi and Antigravity catch up with what Claude and Codex already had. The pack still ships 67 canonical skills.

### Apps

- **Kimi gets the safety hooks.** The push and download check runs before shell commands, and the check for unfinished work runs when a turn ends. The installer writes them to Kimi's `config.toml` only after `kimi doctor config` accepts the new file; uninstall removes exactly these blocks.
- **Antigravity gets the end-of-turn check** as a Stop hook, beside the existing check before commands.
- **Kimi gets the helper agents** `runner`, `researcher` and `verifier`, installed and removed like the Grok ones. They get no `Write` or `Edit` tool and cannot start other agents; shell access stays, so read-only is their instruction.
- **Shorter skill lists in Grok and Kimi.** Roblox specialists installed there as separate skills are hidden (their router carries them as files; a default install has only the router, so nothing changes until you add them), and Kimi no longer lists the 15 process skills twice. Both use the app's own switch, keep your settings and are undone by uninstall. To hide more families, add them in the pack copy of `BUNDLED-TOOLS/SKILL-SCOPE.json` before installing (a newer pack brings its own). Kimi reads these rules from 2.10.1 on; older versions ignore them.

### Instructions

- One garbled sentence that could be read as a limit on thinking now says what it means, and two lines that worked against progress notes and parallel searches are reworded.

### Notes

- UnityPy stays on 1.25.4: 1.26.2 reads Unity 6000.7 files but crashed here on 6000.6 files. The Unity guide says which to use when.
- Corrected a claim about DeepSeek caching in the Hermes model page, and shortened the Impeccable hold note.

## 9.13.0 (2026-12-29)

A clean-up release: every hook, installer step, skill page and pin was checked for whether it still helps a current model. What got in the way is gone, what was broken is fixed, and the rest starts faster.

### Hooks

- **Hooks stop guessing.** The path hook refused correct edits (all 16 of its last objections were wrong) and the command-rewrite hook never fired in 38,301 recorded commands; both are retired; an upgrade takes them out of every app it sets up. The one useful rule, no download piped straight into a shell, stays.
- **The push check judges the release you push.** Ordinary pushes were blocked and a half-finished release could pass; it now reads what the push adds, and a `git commit && git push` in one line is judged on the tree that will be committed.
- The prompt router speaks only when a request names something an installed tool owns, and prints project state once per session.
- Claude hooks start without a shell and only for the commands they judge: about three quarters of the starts are gone, and they work on a PC without Git Bash. Background Git reads no longer lock the index under your own commands.

### Apps

- **Hermes starts its tool servers on first use.** It used to start every server of every profile at launch (197 processes and 5.3 GB on one PC). A small patch, used only when it proves itself on the installed Hermes, lists the tools from a cache and starts a server at the first call. `UABS_HERMES_MCP_SHIM=0` turns it off.
- **Hermes profiles are updated while Hermes runs.** The profile migration was "deferred until the next restart" on every install and nothing ever ran it. MCP servers are now written at once; settings Hermes holds in memory, and profiles that are still to be made, wait for an install with Hermes closed.
- **Context7 runs from a local copy** instead of through npx at every start: one damaged npx folder had kept it down in every app for 13 hours. npx stays the fallback.
- **Claude:** new command-line sessions run at the effort the starter names (the old key was ignored), long builder agents keep a one-hour prompt cache, and the builder can reach the toolbox and Monitor.
- **Codex:** skill descriptions reach the model again, no skill is switched off completely, uninstall keeps your own settings, and the team text names the current tools.
- **Kimi** gets project MCP files, **Claude Desktop's** moved config is found, and **Grok's** read-only helpers can no longer write.
- The toolbox (1.0.9) runs on MCP library 2.4.1, answers both protocol generations and `--help`. The Hermes starter follows the current schema and no longer repeats the app's own defaults.

### Skills

- 92 reference pages that only repeated what a current model already does are gone; their facts moved into the four routers and one table with the source and the known trap per game.
- **Skills of installed forges reach every app.** `uabs paths --fix` copies each forge's own skill where it is missing and removes it where an app listed it twice.
- `impeccable` no longer tells the model to stop polishing after two rounds, plan skills no longer forbid working on `main`, and the img2threejs instructions work on Windows.
- Superpowers 7.1.0 is merged: a finished branch can no longer delete files that were never committed.

### Tools

- **New: `uabs backup`** keeps one folder with the newest release archive of each of your repositories: it says what is behind, downloads and verifies it, and drops the older file.
- `uabs lock run gpu -- <command>` takes turns on the graphics card, processor or screen across all sessions.
- `UnrealEditor-Cmd`, `msbuild`, `vsdev` (any command inside the Visual Studio build environment, for example `vsdev cl /nologo a.c`) and `gitbash` answer by name. `uabs paths` names variables and PATH folders that point nowhere.
- Every `uabs` command except four keeps working after the unpacked ZIP folder is deleted.
- Findings dropped for the bundle reach its own inbox, with line breaks intact; `uabs quality check` reads only the score table; `uabs map check` no longer passes an empty or outdated map.
- The installer adds `uv` when it is missing (Serena, Blender, Unity, Windows and Freefall start through it). Two inventory steps nobody read are gone.
- The installer's final check reads the newest 300 MB of Claude session logs for its usage line, not the whole week, and does not start a reader again that ran out of time: with 6.7 GB of logs on a busy PC it had held an install for 25 minutes.
- The cleaner covers more leftovers: retired components, unpacked Go archives, old routing and Python snapshots, a retired plugin marketplace.
- `uabs upstream` watches the three skill packs the bundle read but does not install.
- **Pins moved:** Context7 4.9.21, Unity-MCP 2.4.0, Freefall 0.4.0 (opt-in), Superpowers 7.1.0. `mcp-for-blender` 2.7.1 declined: it only adds an affiliate link.
- 67 canonical skills total shipped.

## 9.12.0 (2026-12-28)

- **`PROJECT-MAP.md` is now the structure map every new chat reads and keeps current.** The new `project-map` canonical skill and `uabs map` helper (`init`, `scan`, `check`, `stamp`) create the map from a template, verify required sections, real paths in Entry points/File map/Edit here and top-level coverage (with a 250-line budget), and stamp the verified date and Git SHA. The always-on contract now tells every agent to read `PROJECT-MAP.md` with `STATE.md`/`PLAN.md` before exploring, create it when missing and update it when files, entry points, callers, config keys, hooks, commands or other wiring change; `STATE.md` points at it instead of duplicating the map table. The bundle ships its own `PROJECT-MAP.md` and research notes (`_CANONICAL-SKILLS/project-map/references/research.md`, `docs/GUIDE.md`) grounded in Claude Code memory/best-practice docs, AGENTS.md, Chroma's Context Rot, Cline Memory Bank and Aider's repo map.
- **The Hermes OpenRouter catalog hook is always lazy.** `Install-UabsHermesOpenRouterCatalogShim` now always installs `uabs_hermes_openrouter_hook.py` and writes `import uabs_hermes_openrouter_hook` to the `.pth`, for writable PM venvs and the read-only MSIX payload alike. After a Hermes update (for example v1.1.1 -> v1.1.2) uv's editable `.pth` can point at a stale build-time workspace snapshot; an eager shim imported inside `site.addsitedir` poisoned `sys.modules` and crashed gateway startup on new modules. The lazy meta-path hook imports only stdlib during `site.addsitedir` and patches `hermes_cli.models` after it loads; the installed-state diagnostic now names the stale editable workspace too. Hermes 1.1.2 also retired `compression.micro_compact`; the installer no longer fills it through `config set` (the starter keeps `false` for older builds), so a one-click update no longer prints an unrecognized-key warning for every profile.
- **Pin moved:** `unity-mcp` 2.3.0 (with `unity-mcp-cli@2.3.0` and OpenUPM 2.3.0; README at 2.3.0 keeps `<project>/Library/mcp-server/win-x64/gamedev-mcp-server.exe`, `port=<port>` and `client-transport=stdio`; live Unity Editor handshake not run).
- Tests: new `TESTS/test_project_map_tool.py` (12 cases) covers init/scan/check/stamp, path and section failures, strict coverage/length; `test_knowledge_contract.py` pins the `PROJECT-MAP.md` template and STATE pointer; contract tests pin the always-on map rule in all six instruction files and the always-lazy Hermes hook.
- 67 canonical skills total shipped.

## 9.11.2 (2026-12-27)

A field report from a clean Windows 11 PC with only the Microsoft Store Hermes desktop (MSIX) turned up ten install failures; all are fixed.

- **A PC without Skyrim can finish the install again.** The installed-state doctor checked `SKYRIM_FORGE_ROOT` even when the Skyrim pack was off; the check now runs only while that pack is on.
- **The Microsoft Store (MSIX) Hermes desktop is understood.** When `hermes --print-runtime-command` is unknown, the runtime probe derives the Store Python plus payload bootstrap from the launcher's own `Install directory:`; profile migration finds the launcher by name (`hermes.cmd` / alias) instead of fixed `hermes.exe` paths.
- **Deferred profile migration no longer breaks Serena.** Running `Ensure-SerenaHermes.ps1` / `Ensure-CodebaseMemoryHermes.ps1` first creates the `code` profile from `default` (safe while Hermes runs), and the migrator recognises the Store process name `Hermes Agent`.
- **Hermes profile wrappers no longer take a program's name.** New `blender` / `unity` / `godot` aliases are written as `hermes-<profile>`, and `app_paths.py` renames an existing `blender.bat` wrapper before Blender is installed as well as after a later install.
- **`pip-or-wheel` components install without `uv`.** The shared-Python failure now throws only when `uv` was present and failed; otherwise the wheel/pip fallback runs. After the Python install manager's first install the runtime is probed, and Python 3.14 is installed again if its self-update left no default runtime.
- **Git's POSIX shells reach PATH during bootstrap.** `Ensure-Provider-CLIs.ps1` calls `Repair-UabsHookShellPath` right after Git installs, so the first doctor run sees `sh.exe` / `bash.exe`.
- **Corrupt npm `_npx` caches no longer fail the MCP handshake.** The handshake clears `_npx` folders missing `package.json` before probing, warms npx-backed servers one at a time, and retries once after clearing a broken folder.
- **The OpenRouter catalog shim works on the read-only MSIX Hermes payload.** When Hermes' site-packages is not writable, `TOOLS/uabs_hermes_openrouter_hook.py` and the catalog module go into the writable interpreter site-packages and load the catalog after `hermes_cli.models` imports; the install still proves it through Hermes' own runtime.
- **A stale `UABS_PYTHON` in a long-lived shell falls back to the verified User value** instead of failing.
- **Every Hermes model role follows the profile's main model.** Auxiliary tasks inherit it through `provider: auto` + empty model, delegation uses the built-in `default` backend with empty model/provider, and every MoA slot names the main model; MoA ships disabled. `TOOLS/set_hermes_routing.py` converges old free/Particle/1017 side slots in installed profiles too, including profiles whose main model is a custom provider; the starter config, `docs/HERMES-MODELS.md`, `docs/GUIDE.md`, README and contract tests agree.
- **Pins moved:** `unity-mcp` 2.2.1 (with `unity-mcp-cli@2.2.1` and OpenUPM 2.2.1), `freefall` 0.3.2 (rebuilt and MCP handshake checked: same 9 tools, 4,726 schema bytes), `mcp-for-unity` 10.4.0 (49 tools; new `manage_sprite`), `codeburn` 0.10.1, `assetripper` upstream 2.1.0 (Unity modding guidance updated).
- **The always-on contract now tells every new chat that the `toolbox` MCP exists** and how to use it: for any capability the chat does not directly show, call `find` with the task, then `describe` the returned `set.tool`, then `call` it. It names the switched-off tools (forges, Blender/Unity/Godot, browser automation, GIMP, reverse-engineering tools, GitHub, Windows UI Automation and the `freefall` screen/voice desktop agent). Toolbox 1.0.8 describes those desktop sets in its `find` tool, and `freefall` now matches screenshot/screen/click/voice tasks and lists its exact `freefall.<tool>` names in its `use when:` line so an on-request set can actually be described and called.
- **`park_hooks` retries a Windows replace denial** so a scanner holding a freshly written settings file cannot fail park or restore.
- Tests: new Hermes OpenRouter hook test; an MSIX-layout fixture for the Hermes runtime adapter; an `app_paths` case for a wrapper that precedes Blender; a toolbox fixture pins on-request tool names in `find`; installer-step tests scrub inherited MSYS path-conversion variables so agent-run gates match a normal shell.
- 66 canonical skills total shipped.

## 9.11.1 (2026-12-26)

- **Fixed Hermes v1.1.1 model-list crash (HTTP 500 `Failed to list model options`).** Updated `TOOLS/uabs_hermes_openrouter_catalog.py` to accept `cache_only` and forward-compatible `**kwargs`, stop requiring the removed `models._openrouter_catalog_cache` attribute, integrate with Hermes v1.1.1's disk snapshot and SWR refresh helpers (`_read_openrouter_catalog_disk`, `_write_openrouter_catalog_disk`, `_spawn_swr_refresh`), filter fallback kwargs by signature for older and newer Hermes versions, and wrap `clear_provider_models_cache` so the in-memory live catalog clears properly.
- **Strengthened Hermes catalog shim verification.** `TOOLS/Install-Provider-Starter-Settings.ps1` now invokes `fetch_openrouter_models(cache_only=True)` during install instead of only checking an attribute flag, and `TESTS/test_release_contract.py` covers Hermes v1.1.1 disk/SWR, unknown kwargs, and legacy fallback signatures.
- 66 canonical skills total shipped.

## 9.11.0 (2026-12-26)

- **Freefall v0.3.1 is integrated as an opt-in, model-agnostic desktop/screen agent (`freefall`).** It works with Claude, Codex, Grok, Kimi, Hermes and Antigravity through the on-demand toolbox (or `uabs mcp -Enable freefall -Global`) and runs with OpenRouter, Anthropic, Gemini, DeepSeek, Ollama, LM Studio, vLLM, OpenAI-compatible servers or `chatgpt:` via an existing signed-in Codex CLI—no OpenAI Skydive plan needed. It is never auto-detected, is built once from the pinned v0.3.1 commit into an isolated `uv` virtual environment with binary-only dependencies, and is started through `python.exe -I -B -m freefall.cli mcp` so the environment stays relocatable. On Windows, standalone MCP captures the screen, runs `freefall_observe`/`freefall_decide`, and keeps acting tools in `dry-run`; live Background mode requires pairing with the optional preview Windows MSI (`freefall-brain.cmd` + `freefall-windows --mode background --private <APP>`).
- **`TOOLS/pinned_mcp.py` now supports `builder: "uv-venv"` and `opt_in: true`.** Default `--due`/`--check` runs skip opt-in servers, and `write_toolbox()` now checks both `command` and `args` when validating local `mcp-servers/` builds.
- **`sequential-thinking` moves to `2.2.2` and is now tracked in `BUNDLED-TOOLS/CATALOG.json`.** Schema size drops 39% (4,587 -> 2,801 compact UTF-8 bytes) with MIT license, signed npm integrity and no install scripts. It stays opt-in under the `reasoning` profile.
- **Recommended provenance pins updated and six verified refinements folded into canonical skills.** `COMPANIONS.json` moves `addyosmani/agent-skills`, `mattpocock/skills` and `awesome-gamedev-agent-skills` to their current reviewed commits (`docs/RECOMMENDED-GAME-DEV-SKILLS.md` updated to match). Folded: qualifying generic nouns in `domain-modeling`, `NOT NULL` step before dropping columns in `deprecation-and-migration`, declined-vs-ambiguous idempotency states in `api-and-interface-design`, pagination tie-breakers and `Cache-Control: private` vs `public` in `performance-optimization`, `realpath` on allowed roots in `security-hardening`, and tighter verification wording in `grilling`.
- **Verified bloat removed (271 files, 1.82 MB).** Removed unused `BUNDLED-TOOLS/plugins/ponytail/benchmarks/` (30 files, 254.9 KB) and strictly non-runtime files (`src/`, `l10n/`, `__fixtures__/`, `.d.ts`, `.map`, `.md`) from `_CANONICAL-SKILLS/impeccable/scripts/node_modules/` (241 files, 1,564.2 KB), preserving all `package.json`, `LICENSE*` and runtime JS/JSON files.
- **Pin audit & alerts.** `TOOLS/audit_catalog_versions.py` checks release tags for `mcp-git-build` rows that carry `release_tag` + `version` instead of chasing unreleased `main` commits. Re-checked held pins (`impeccable` 4.13.21 still leaks malformed close tags; `ponytail` 5.4.0, `superpowers` 7.1.0, `firecrawl-mcp` 3.47.0, `omni` 0.9.5) and `pillow` 13.0.0 (`GHSA-rr9w-vmjp-9cg9`, still no fixed release on PyPI, unreachable here). All GitHub Actions workflow pins and `upstreams.json` rows are current.
- 66 canonical skills total shipped.

## 9.10.3 (2026-12-25)

- **`uabs wait` no longer gives up right after a push.** GitHub lists the checks of a commit some seconds after the push. In a repository without required checks the wait answered "none" at once, before they had started. It now looks for up to a minute (`-RegisterSeconds`), and only a repository without any workflow is "none" immediately. When it answers "none" it says why and how long it looked.
- 66 canonical skills total shipped.

## 9.10.2 (2026-12-25)

- **`uabs upstream scan` no longer says a project is behind its own release.** A release made on GitHub leaves its tag there, and a checkout that had not fetched it was listed as outdated. The check now asks whether the checkout contains the released commit.
- The scan's time limits hold on Windows. A server that took a request and never answered could keep it waiting far beyond them.
- Context7 4.9.20 replaces 4.9.19, with the same 2 tools.
- 66 canonical skills total shipped.

## 9.10.1 (2026-12-25)

Tested with Unity 6000.7.1f1, and `uabs engine check` finds damaged files it used to miss.

- **A Unity project with a damaged picture could pass.** `uabs engine` now names every picture Unity could not read, with the reason, a JPG or TIFF of which it read only a part, a half-written FBX and an empty font. A cut-off BMP, PSD or TGA it loads without a word, and the report says so. In 6000.6 and 6000.7 the message for these pictures starts in the middle of a log line, where the check did not look.
- Godot stores some damaged files as an empty picture or sound and reports success (a JPG without an image in it, a cut-off OGG). `uabs engine check` names them now, in every run.
- When a file makes Unity itself crash, the answer is still "no verdict", but it now names the file.
- Unity guide: `unity run`, `test` and `build` were run again on 6000.7.1f1, and it warns about `unity install --dry-run --resume`, which installed the editor for real.
- The installed-state check asks a companion server that ran out of time a second time before it warns. Right after an install the PC is busy, and sound servers were reported as broken.
- 66 canonical skills total shipped.

## 9.10.0 (2026-12-25)

Godot 4.8, Unity 6.7 LTS and Unreal Engine 5.9: current guides, one command that runs them, and a watch for the next versions.

- **`uabs engine` runs the engine you have, unattended, on a real project.** `check` finds what does not compile or load, `test` runs the project's tests, `shot` writes real frames (Godot and Unreal), `build` makes the game. It answers pass, fail or "no verdict" with only the lines that matter, uses the engine version the project names, waits when another engine run holds the PC, and can be kept to a few processor threads with `--cores`. A Godot project of another version is left alone until you add `--upgrade`. A run you stop, or that hangs, takes every program it started with it.
- It catches what the engines let through. Godot exports a project with a broken script, reports success and prints no error; `uabs engine build` loads everything first and refuses. Pictures and models that did not import (Unity names them once and then stays silent, so the command remembers them), Godot tests that pass beside a broken scene, skipped tests, a test filter that matches nothing and a build that made no new game never count as a pass. What an engine gives no way to see, such as a broken reference inside a Unity scene, is named as not covered.
- **One page per engine for making games**, written from the makers' current documentation and tried on the real engines: the commands that work, and the habits from older versions that now fail.
- **Modding a finished Godot game has its own guide and route.** Asking for it (a `.pck` file, GDRE Tools, Godot Mod Loader) no longer leads to making a new game. The Unity and Unreal modding pages list today's tools, what each supports and which ones are abandoned. The ones that take a game apart were tried on games built with Godot 4.8, Unity 6000.7 and Unreal 5.9, and the pages say what came back.
- **Unreal's own MCP server runs PowerShell for any program on the PC.** One line in the project takes that tool away; `uabs engine check` names it until it is there, and the Unreal page has the details.
- **Godot MCP is now built once on your PC from a fixed commit.** The npm release ran any script path given as a node type. The server starts in about half a second and needs no network once it is built. An offline or failed build leaves the entry you have working.
- **An update changes only the MCP entries it can prove are its own.** An entry counts as the bundle's when its whole start command is one the bundle has shipped, in any version. A server of yours under the same name (`playwright`, `context7`, `blender` ...) is not updated, recorded or removed any more, also when it is the unpinned command from that server's own manual; until now a name was enough. This holds for all bundle servers in Claude, Codex, Grok, Kimi, Antigravity and the Hermes profiles, and for uninstalling. The one thing that may differ is a folder: an entry that starts the bundle's command from another path moves to the copy the bundle registers. Parking still moves the servers it names out of the machine-wide list: it saves an exact copy and `-Unpark` brings it back. For Godot the setting for the editor is the `GODOT_PATH` variable: a different path inside the bundle's own entry is set back to it.
- Uninstalling with `-RemoveState` also takes out the project entries that start a server from the removed folder, and saves those config files first.
- **`uabs upstream scan` now also watches Godot, Unity, Unreal Engine and 25 engine and modding tools** the bundle writes about, so one command shows what has a new version. It also works when GitHub's `gh` is there but not signed in.
- **`eyeproof model` (1.2.0) also names faces that point the other way than the faces beside them**, such as a blade whose edges face inwards. They look right in most previews, and an engine shows holes or wrong light there. Before, only a whole piece turned inside out was named. A mirrored object (negative scale, as for a left and a right part) is no longer called inside-out.
- Requests about games find the right route more often: Unreal by its short names (`UE5`), taking a game apart, and adding mod support to your own game.
- A folder with a `.uproject` file is recognized as an Unreal project, and `uabs paths` lists an installed Unreal Engine.
- The version check covers the Unity server the Hermes profiles use, and the Hermes profile update no longer stops when a server of your own has the id of a bundle server: it keeps yours and does the rest.
- 66 canonical skills total shipped.

## 9.9.3 (2026-12-24)

Fixes for the push check of 9.9.2, found by a last review after it went out.

- In an app that does not name its shell, `@'file'` in a Bash command (`curl -d @'body.json'`) counted as a sign of PowerShell, and the push check could then judge the wrong folder. Only PowerShell's text over several lines counts now.
- `$( )` and words such as `done` in the middle of a command are no longer taken as signs of Bash. With no other sign, the check answers only when Bash and PowerShell would push from the same folder.
- A quoted table name in a Grok or Codex config, `["mcp_servers"]` or `["mcp_servers".docs]`, is the same table as without the quotes. A second one was added beside it, and the file no longer loaded.
- 66 canonical skills total shipped.

## 9.9.2 (2026-12-24)

- **houseCARL 2.2.3 replaces 2.2.1** in the full offline archive. It is the version Skyrim Forge installs; with 2.2.1 in the archive an offline install had no matching copy. Its three setups were measured again: 30 tools in all, 27 in Lean, 17 read-only.
- **A text over several lines in a Grok or Codex config stays as it is.** The writer read such a text line by line: a line in it that starts with `#` or `[` could be taken for a comment or a new table, and the file no longer loaded.
- **Superpowers loads once in Claude and Grok.** Its 15 skills are the bundle's own copies there now, as in Codex, Hermes and Antigravity. The plugin holds the same skills: Grok listed all of them twice, and Claude had them only under `superpowers:` names. The installer switches off the plugin an earlier version put there; a plugin you switch on yourself stays on. `INSTALL-AIO.ps1 -WithSuperpowersPlugin` keeps the old way. Kimi keeps the plugin, which adds a tool list the copies lack.
- The Claude starter file no longer switches Ponytail on; it is off until you choose a mode, as the guide says.
- The always-loaded rules say where an agent may write once instead of three times. No rule changed. The size check now also measures Grok's installed file.
- A package name that only stands in a comment behind a setting no longer makes the installer remove that server.
- Grok: a comment between two tool tables is no longer copied at each version change. Comments above a server's own tables, and inside its lists, stay, and two equal comment lines stay two.
- Time limits and approvals of single tools stay in every way they can be written, also when they stand elsewhere in the file or the tool's name has brackets. A Codex server whose variables stood apart got them a second time, and Codex did not start with that file.
- **Variables and settings you added to a server the bundle keeps up to date stay.** A key such as `API_KEY` in its `env` went at the next version change, in every app; so did its unknown settings in Grok and Codex, and a longer connection time in Hermes. The bundle takes back only its own paths, such as the folder of a forge you removed. A server that needs no change is not rewritten any more because of a comment behind a value, and one written as a row, such as `docs = { ... }` or `mcp_servers.docs.command = ...`, is left alone: a second entry beside it kept Grok and Codex from starting.
- Two servers whose names differ only in upper and lower case, `Docs` and `docs`, are two servers: switching one off, or keeping it for one project only, leaves the other alone.
- The connection test and the duplicate check read an argument with brackets, `mcp[cli]`, whole; they stopped at the bracket and started the server with half its arguments.
- The push check reads cmd's one-line `if` and `for`: what follows them on the line runs only with them. It recognizes cmd without `cd /d`, and a pipe in cmd no longer passes on a folder change. A commit message or comment that reads like a command no longer decides which shell it is. Where the shells would push from different folders, and after `call` of a script it does not know, the check stays silent. In Bash, `cd a && b &` leaves the folder as it was.
- 66 canonical skills total shipped.

## 9.9.1 (2026-12-24)

9.9.0 went out before its last reviews were finished. This version has the fixes from those reviews.

- **The push check knows which folder a command pushes from.** It reads a command the way Bash, PowerShell or cmd does: folders kept in variables, functions, quotes, subshells, here-documents, `bash -c "..."`, steps that a failed step skips, guards such as `[ -f x ] && { ...; exit 1; }`, `try`/`catch`/`finally`, and branches that end in `exit` or `throw`. Before, it could judge the folder of the chat instead, and block or pass the wrong repository. A push over `ssh` or inside a container is no longer checked against a repository on this PC, also behind `sudo`, `timeout` or a helper function. Where a command does not show the folder, the check stays silent, and it gives up after one second.
- When a part of the push check is missing, it says so instead of skipping the check without a word.
- A Superpowers plugin you switched off in Claude stays off also when its update fails halfway or it is not installed at all.
- **The Grok and Codex MCP writer changes only the rows it has to, where they stand.** It used to write a server's entry anew: your comments, its variables and other settings such as your own time limits could go, a nested list in the entry could break the file, and a server you switched off could come back on. A new API key now also reaches a server that is registered already. The core servers (Context7, Headroom, the toolbox) still get their command, arguments and variables from the bundle on every install; the comments around them, the off switch, tool filters, time limits and working folder stay yours, and tools that move a server take the comments above it along. In Codex, a core server you switched off or gave its own tool filters, approvals or tool time limit also keeps its command and arguments, as before: only a pinned version moves, and variables are added while the command is still the bundle's.
- An old GitHub server you had commented out in a Grok or Codex config no longer makes the installer remove the server next to it.
- A changed helper text no longer puts a Codex helper back on the packaged model.
- Claude's exclude list: a code block in your `CLAUDE.md` no longer hides an import that follows it, and an unusual entry in the list no longer stops the check.
- The installer and the connection test agree on which Hermes servers are switched off.
- Rules that changed in 9.9.0 and were not listed there: a tool that is missing from the PC is installed after one short question, no longer straight away; a tag is pushed by hand only in a repository without a release workflow, and the recovery guide lost its tag commands; `prototype/*` branches may stay beside `main`; without the two optional local models, `backroom-consult` ends in `blocked-recovery` and nobody looks for them.
- Corrected facts in the README, the settings guide and the usage guide: Ponytail, Firecrawl, and the default model in the Grok starter.
- 66 canonical skills total shipped.

## 9.9.0 (2026-12-23)

**Finished work, from every side**

- **New command: `eyeproof model FILE`.** It renders a 3D model from twelve directions and measures it: a picture pasted on as texture, smeared or stretched paint, parts that cut through each other, holes, a mirrored back, wrong size, a shape that changed, and bending faults of a rigged model. It names suspects and saves the views. `--reference PICTURE` compares it with the original. When a file has more clips than were tested, it says so.
- **3D and picture work is judged from all sides.** The contract, the vision skill, the 3D asset recipe and the helper that checks finished work say so. One good angle, or a picture used as its own texture, no longer counts as proof.
- **Extra rules for GPT-6.3 Astra in Codex**, written against its best-documented complaints: prove each point of the request, look at every side, no silent replacement by something easier, a failed step stops what depends on it, corrections stay, and one real frame early for visual work. Sources are in `docs/TOOL-EVALUATIONS.md`.
- **Ready for more GPT-6.3 models.** Codex helpers run on Astra today. When Codex lists another 6.3 or newer model, the helpers it suits move to it, within a day or at the next install; the main chat and the checking helper stay on Astra. `uabs codex-models` shows the current table, and a small settings file turns the change off. A missing or damaged model list changes nothing.
- The command-running helper no longer refuses builds and tests because they write logs or caches. It still refuses everything else that deletes or changes files, installs or pushes.

**Hooks and safety checks**

- Grok's own tool calls are now checked. Its shell and file tools use other names than the hooks expected, so every call was let through.
- Antigravity file writes and edits get the same path and content checks as the other apps.
- The push check follows a folder kept in a variable (`cd "$REPO" && git push`) and a `cd` inside `bash -c "..."`; it judged the folder of the chat instead.
- Claude no longer loads another app's home `AGENTS.md` on top of its own `CLAUDE.md` when that folder is added to a chat. Your own `claudeMdExcludes` entries stay, and a file your `CLAUDE.md` imports is not excluded, also when you add the import later.
- The Ponytail mode also controls the Kimi plugin.

**Installer**

- **An install no longer switches an MCP server back on that you switched off**, in any app, and does not wait for it to answer. Enabling its profile yourself still switches it on.
- A Superpowers plugin you switched off in Claude or Kimi stays off, and its skills stay available as copies.
- The Grok MCP writer, parking and unparking understand quoted server names. A second table was written, and the app then refused the whole config.
- The Codex toolbox entry gets the same Forge folders as in the other apps, also after Codex saved the file in its own format.
- Lines written by your post-install script are not reported as hand edits any more.
- Files are only rewritten and backed up when something changed: not for a different key order, and not a second time for the same text.
- Cleanup covers more kinds of old backups, keeps the complete logs of the last five installs, and removes empty project folders left by probes.
- Adding a tool folder to the user PATH keeps `%VARIABLE%` entries and the registry type.
- The bundled houseCARL archive is only used when the installed Skyrim Forge asks for exactly that release.
- A missing Hermes launcher does not fail the plugin step; the copied skills are used.

**Skills, docs and tools**

- Video-Forge, Story-Forge and OBS-Forge are found and routed like the other forges.
- Skills keep work in the current chat with `STATE.md` up to date instead of advising a new chat, name the `uabs` command instead of bare script names, and give one path rule that works in every shell. The two codebase-memory guides are one short guide.
- The release checklist has a route for a PC in use.
- Toolbox 1.0.7: a tool set whose server script is gone is reported as not installed.
- The release rules name one exception for open security alerts: a Dependabot alert for which no fixed version exists does not block a release once `STATE.md` records proof that the faulty code cannot be reached. Every other open alert still does.
- `uabs lesson init` and `uabs lesson inbox` finish much faster.
- `uabs quality check` compares files instead of history, so a release merged by squash is no longer called stale.
- Unity MCP 2.2.0.
- Corrected settings, model and provider facts across the guide, starters and prompts.
- 66 canonical skills total shipped.

## 9.8.1 (2026-12-23)

- **A `-SkillsOnly` install runs your post-install script.** It rewrote the instruction files of every AI app like a full install does, but skipped `%USERPROFILE%\.uabs\profile\post-install.bat`, so local wording that the script puts back was lost until the next full install. Only `-ToolsOnly`, which leaves those files alone, skips the script now.
- 66 canonical skills total shipped.

## 9.8.0 (2026-12-23)

- **New command: `uabs recent "<topic>"`.** It shows what people said about something lately on Hacker News, GitHub, YouTube (with transcripts, when `yt-dlp` is installed), Reddit, dev.to and Polymarket, ranked by engagement, with links and top comments. Any AI app can run it, and no key or account is needed. It uses the [last30days](https://github.com/mvanhorn/last30days-skill) 5.1.2 engine (MIT), which now installs by default and ships in the offline package.
- The command keeps the engine away from your model keys, browser cookies and home folder, and never runs the upstream hook, setup wizard or native download. If the GitHub CLI is signed in, GitHub is searched with that login. `--pass BRAVE_API_KEY` hands over one named key when you want a full web search. Sources that refuse the request are named in the report; Reddit often does.
- The `research-verification` skill sends "what are people saying about X" to the new command and keeps the manual sweep for machines without it.
- The installer unpacks release archives whose file name does not end in `.zip`.
- `web_capture.mjs` waits longer for its browser to exit. On a fully loaded PC it reported a failed shutdown and left its temporary profile behind.
- `eyeproof` lets go of a video as soon as it is done with it. With FFmpeg from Chocolatey or Scoop, the file could stay locked for a moment after the command ended.
- The `token-efficiency` skill names the current Claude models that keep their prompt cache when the effort level changes.
- 66 canonical skills total shipped.

## 9.7.2 (2026-12-22)

- **Tool updates, each checked against the version it replaces.** Context7 4.9.19 (same 2 tools), GitHub MCP server 2.4.2 (one more tool, `get_file_blame`; the offline copy is updated too), Super MCP Router 2.9.7 (same 12 tools) and comfy-cli 1.33.0 (same local commands).
- **Firecrawl MCP stays at 3.40.0.** 3.47.0 removes `firecrawl_agent` and `firecrawl_agent_status`, its multi-source research tools, and no longer lists `firecrawl_find_tools`.
- The `tool-discovery` skill's comfy-cli page describes `workflow models`, which lists the model files a workflow needs and the local ComfyUI lacks, with the folder and link where they are known.
- **Starter settings refuse any path on another drive.** The check that keeps machine paths out of the shipped starter files knew one folder name; it now rejects every drive path outside `C:`. Example paths in the help and docs are neutral.
- **Hermes profiles migrate again without codebase-memory.** That tool is opt-in, but the final check still demanded it in the `code` profile, so every install without it undid the profile changes and reported "Cannot index into a null array". The check now expects only the code tools that are installed, and a missing server is named.
- 66 canonical skills total shipped.

## 9.7.1 (2026-12-22)

- **The machine map lists Google Antigravity.** The map every AI app reads at the start of a chat named the home folders of the other apps and left Antigravity out, so an agent looked for a `gemini` command and reported Gemini as not installed. It now names the app, its folder and its command, `agy`. A test holds the map to every app the installer supports.
- `sync_proof.py` knows that the installed `eyeproof.py` comes from the visual-verification skill; it reported a false FAIL.
- 66 canonical skills total shipped.

## 9.7.0 (2026-12-22)

- **Measured vision: `eyeproof`.** A model that only sees a still image, or sees it badly, now proves a visual claim with numbers. `eyeproof` measures images and video: size, colour, brightness, sharpness, black or frozen frames, differences between two pictures, position and alignment, counting, grids and zoom crops, frame sheets and motion over time (video needs FFmpeg: `uabs creative --install ffmpeg`). The contract carries one new rule, "A look is a claim": when a picture decides the answer, or a look seems off, measure it. The `visual-verification` skill has the claim-to-measurement table (`references/prove-it.md`).
- **One command for the pack: `uabs`.** `uabs <tool>` runs the pack's own tools from any folder and any shell (`uabs task`, `uabs lesson drop`, `uabs assets`, `uabs quality`, `uabs prune`, ...); `uabs` alone lists them. On Windows `uabs` and `eyeproof` also get a small `.exe` launcher: PowerShell passes a `.cmd` through cmd.exe, which ran whatever followed a `&` in the text and turned `"ssim>=0.98"` into a file. Skills, prompts and templates name these commands instead of `python <path>/TOOLS/...`, which failed outside the pack folder.
- **The Superpowers plugin serves the bundle's skill text.** Where an app installs the plugin natively, the installer removes the copied skills, so the model was reading the plugin's upstream text: 68 files differed and no bundle fix reached it. `TOOLS/sync_plugin_skills.py` now mirrors the 15 skills into the plugin and a test keeps them equal. Grok, and Codex with `-WithCodexNativePlugins`, now get that bundled plugin too instead of the GitHub one. The plugin's upstream-only development material (docs, release notes, CI files, most tests) is no longer shipped: 0.87 MB less. Ponytail's CI files and translated READMEs are gone too.
- **Skills cut to what a strong model does not already know.** A line-by-line pass over every skill, reference, prompt and guide: generic language checklists, pep tables, forced stop-and-ask steps, repeated examples and fixed scripts are gone; exact commands, version traps, tool schemas and measured facts stay. `_CANONICAL-SKILLS` is 0.84 MB smaller. `code-review-skill` drops 20+ language guides that a current model writes better itself and keeps the version-bound traps.
- **Wrong facts corrected** along the way: Codex and Hermes tool call shapes for the current versions, Claude Desktop elicitation support, the Hermes 64K context exception for LM Studio, an empty `cwd` on Windows, stale commit hashes and counts, and unsafe sample code in `build-mcp-server` (path traversal, symlink and shell-injection holes).
- **Fewer, stronger tests.** Tests that pinned wording, hashes or file lists without protecting a behaviour are removed: the contract suite goes from 8,154 to about 6,100 lines. New tests cover behaviour: `eyeproof` against generated pictures and video with known answers, `uabs` from outside the pack, the push check with UTF-8 history. CI runs one Core build per push and really skips the heavy jobs for an evidence-only commit (that skip had never fired).
- **Hook fixes.** The push check reads Git's UTF-8 output on any console code page, sees `git -C <dir> push` and `git -c key=value push`, and no longer mistakes a file written by heredoc, a quoted -m message or a search pattern about a push for a push. The post-tool hook runs for shell commands only and drops a manifest note that could never fire: about 0.6 s to 0.06 s per command with a redirect. It also no longer hangs for 20 s and more on `git -c <long value> ...`. The push check follows `cd`, `Set-Location`, `( ... )` groups and repeated `-C` to the repository a command really pushes.
- **Installer and tool fixes.** `Ensure-Tools.ps1` and `Update-From-GitHub.ps1` no longer install the opt-in codebase-memory. The Hermes `code` profile is created when Serena alone is installed. `Setup-HouseCarl.ps1` accepts every option its README documents. `INSTALL-REMOTE.bat` returns the installer's exit code. After `claude plugin uninstall`, a rerun of the installer no longer takes the leftover cache folder for an installed plugin, which removed the copied skills as well. The "edited by hand" warning appears once per file instead of up to four times. A repeated lesson updates one counter line instead of adding a line every day, and an "upstream moved" lesson names the newest version.
- Removed: `TOOLS/Verify-Release.ps1` (same gates as `release_gate.py`), `TOOLS/Update-MemoryIndex.ps1` (wrapper), `TOOLS/RECOMMENDED-INSTALLS.md`, the old vision canary, and unused functions.
- **Privacy test.** The words one maintainer must keep private are read from `%USERPROFILE%\.uabs\profile\PRIVATE-WORDS.txt` on that machine instead of being listed in the public test.
- 66 canonical skills total shipped.

## 9.6.0 (2026-12-21)

- **Contract bloat pass (SOUL, AIO, agent-team blocks).** Removed the generic "You are the user's AI assistant: helpful, knowledgeable, direct, and complete in what you write." filler from `2-PREAMBLES/SOUL.md`, `2-PREAMBLES/MANUAL-PASTE.txt` and every generated file, and tightened the SOUL core and the six AIO sections without losing a rule: `SOUL.md` 6,766 -> 6,395 bytes, `AIO-INSTRUCTION.md` 18,429 -> 17,637, wired SOUL+AIO block 21,208 -> 20,315. LEARNING LOOP no longer restates Workspace scope (the lesson-handoff sentence and rule links stay); AIO still ships complete standalone — the installer drops the five paragraphs SOUL already carries. `AIO-INSTRUCTION — Compact.md` follows the shared attribution wording.
- **Local specialists stay optional last-resort.** The Backroom / Hermes-Vision sentence in SOUL (and in every file wired from it) now says optional local specialists — off unless the operator installed and enabled them — strictly last resort only when every other way has failed (~3 genuine frontier attempts per `blocked-recovery` hitting a real server/API refusal block). Scope and Blocked mid-work are unchanged.
- **Each provider file carries only its own rules.** The Claude-only footer / `Co-authored-by: Claude` / settings-hooks wording moved out of the shared contract (`PROVIDER BOUNDARIES` now says "AI trailers, footers and co-author lines in commits, PRs and pushes") into `BUNDLED-TOOLS/claude-team/AGENT-TEAM.md` as an Attribution bullet. The Claude and Codex model-choice lines moved out of the shared operator profile into the app they govern: Claude tiers only in the Claude files, `gpt-6.3-astra` only in the Codex files, neither in Grok/Kimi/Hermes/Antigravity (private sync `MODEL_NOTES`).
- **Agent-team blocks trimmed.** `claude-team/AGENT-TEAM.md` 4,806 -> 4,640 bytes (the standalone adult-drafting bullet folded into the retained Opus-work and judgment rules; recon merged into warm reuse; background-run wording shortened; new Attribution bullet), `codex-team/AGENT-TEAM.md` 2,197 -> 1,987 (duplicate cold-spawn bullet dropped). Generated: `INSTRUCTION-FILES/CLAUDE.md` 26,028 -> 24,945, `Codex-AGENTS.md` 23,419 -> 22,292, Grok/Kimi/Antigravity/Hermes 21,221 -> 20,304, `MANUAL-PASTE.txt` 8,672 -> 8,565.
- **Private mirrors synced.** The operator's private prompt folder (not shipped): `sync_private_prompts.py` applies per-app model notes, the profile header lost the shared model block, the README prompt table was updated from retired Fable rows to Opus 5.6 / Sonnet 5.6, the bundle-audit standing check marks Backroom/Hermes-Vision optional; 24/24 twins current and 6 installed provider files refreshed (0 drift).
- Tests: wired-preamble hash updated with the intentional SOUL/AIO edit (`cde11b7b`); contract suites green (`test_release_contract` 205, `test_audit_regressions` 68, `test_maintainer_contract` 10, `test_prompt_mirrors` 5, `test_instruction_files` 5).
- 66 canonical skills total shipped.

## 9.5.0 (2026-12-21)

- **Claude Opus 5.6 / Sonnet 5.6 routing (Fable 5.2 retired).** Artificial Analysis (read 2026-12-21): Opus 5.6 index 65 at $4/$20 and $11.37/task, Sonnet 5.6 59 at $2/$10 and $7.82/task, Fable 5.2 62 at $8/$40 and $32.63/task. Claude Code 2.1.354 puts them on the `opus` / `sonnet` aliases (verified with `/model`: `opus`/`best` → Opus 5.6, `sonnet` → Sonnet 5.6, `haiku` → Haiku 5.5). `BUNDLED-TOOLS/claude-agents/planner.md` now runs `opus`; `implementer.md` describes itself as the builder for a Sonnet session; the routing block (`AGENT-TEAM.md`) names Opus as planner/advisor/implementer and top tier, Sonnet as the daily driver, and retires every Fable mention.
- **Lower-tier handoff guardrail.** `TOOLS/hooks/agent_route_hook.py` (PreToolUse on `Agent`/`Task`) now reads the spawn brief and warns — never blocks — when a `worker`, `researcher`, `Explore` or `runner` brief carries Opus work (features, refactors, debugging, design, creative/adult drafting, likeness/reference matching; Explore/runner also edits). `TOOLS/agent_spawn_audit.py` imports the same signals and reports those handoffs from the session logs (`opus->worker(feature)`) beside same-tier (now Opus→implementer and Opus→planner) and untiered spawns; the doctor lists them without failing. Routing text (`AGENT-TEAM.md`) and the `agent-team` skill state the rule.
- **Codex: `gpt-6.3-astra` only.** The operator wants one model in Codex (fast and cheap; the other models it offers are not good enough): `TOOLS/build_provider_agents.py` pins all five Codex agents (`worker`, `verifier`, `researcher`, `explorer`, `runner`) to `gpt-6.3-astra`; `BUNDLED-TOOLS/codex-team/AGENT-TEAM.md` and the regenerated `INSTRUCTION-FILES/Codex-AGENTS.md` say so and frame agents as research/recon/noisy-log/fresh-context helpers, never a cheaper-model tier.
- **Cost model follows the new lineup.** `TOOLS/claude_cost_model.py` replays the job on Opus 5.6 (top) / Sonnet 5.6 (daily): scenarios reset to Sonnet one chat = 100 (Opus one chat 200, Opus plans + fresh Sonnet build 106-108, 3 Opus advisor calls 130); task break-even compares Opus ↔ Sonnet; `model_prices.json` re-read 2026-12-21 (prices unchanged, model labels added). `docs/USAGE-ECONOMY.md` re-measured (2026-12-21, 14 days, ~25k requests, $2,102 equivalent) and rewritten for the new tiers; `docs/GUIDE.md` tier table and `docs/TOOL-EVALUATIONS.md` agent-team decision record updated with the AA evidence; `TOOLS/refusal_probe.py` drops `fable` from its model set.
- **Doctor.** `TOOLS/Test-Installed-State.ps1` checks Claude Code ≥ 2.1.354 (warns when the aliases still resolve to 5.5), notes a `fable` model/advisor in settings as retired, and reports the expanded routing warnings.
- 66 canonical skills total shipped.

## 9.4.0 (2026-12-21)

- **Self-healing `_npx` cache and Antigravity MCP repair.** `TOOLS/Repair-McpPaths.ps1` now covers Antigravity's `mcp_config.json` and detects/removes corrupted 16-hex `_npx/<hash>` cache folders missing `package.json` (the cause of `ENOENT` / `-4058` `initialize: EOF` failures on `context7`). `TOOLS/Test-Installed-State.ps1` reports broken `_npx` caches in `installed-state-doctor.json` (`broken_npx_caches`). `_CANONICAL-SKILLS/mcp-server-diagnostics/SKILL.md` documents the failure and fix.
- **Installer speed and offline cache reuse.** Fixed a PowerShell 5.1 quote-stripping bug when reading Hermes plugin state during install (Base64-encoded JSON payload with single-quoted Python), eliminating redundant plugin toggle calls. Cached `hermes gateway status` across the install run (`UABS_HERMES_GATEWAY_LIVE`) so `INSTALL-AIO.ps1`, `TOOLS/Migrate-HermesProfiles.ps1`, and `TOOLS/skill_scope.py` do not probe it repeatedly. `Get-ComponentAssetPath` now reuses digest-verified archives from `BUNDLED-TOOLS/offline/` in online mode instead of duplicating them into `BUNDLED-TOOLS/cache/`.
- **Doctor reliability and Codex/Hermes coverage.** `Repair-UabsCodexDuplicatePlugins` short-circuits from `config.toml` and bounds fallback `codex plugin list --json` calls to 25 s instead of stalling. `TOOLS/Test-Installed-State.ps1` recognizes `codex-cli`'s intentional name+path-only `<skills_instructions>` format instead of emitting a false `0 visible description chars` warning, and checks Hermes MCP budgets and plugin states across `default` plus all discovered non-dot profile directories.
- **Companion health checks (`TOOLS/check_companion_health.py`).** Compares SHA-256 hashes of each detected companion forge's source `SKILL.md` files (excluding `skyrim-forge`, which has its own check) against installed provider copies, and runs bounded newline-delimited `initialize` + `tools/list` smoke probes (25 s timeout) against registered forge stdio MCP servers. Wired into `TOOLS/Test-Installed-State.ps1` (`companion_skill_drift`, `companion_mcp_smoke`) and `TOOLS/release_gate.py`.
- **Companion registry and skill updates.** `TOOLS/companion_registry.py` normalizes `install.kind: "git_or_source_zip"` to `source_zip` or `source_only`; registered `ddforge` in `BUNDLED-TOOLS/COMPANIONS.json`, `_CANONICAL-SKILLS/ai-tooling-stack/SKILL.md`, and `BUNDLED-TOOLS/SKILL-SCOPE.json` (plus `gta-forge`, `illusion-forge`, `rimworld-forge`, `ror2-forge` in `forge-games`). Folded lessons into `_CANONICAL-SKILLS/game-dev-starter/SKILL.md` (absolute output paths for `godot`/`blender`) and `_CANONICAL-SKILLS/agent-team/SKILL.md` (background agent `REPORT` file handling).
- **Catalog pin updates and bloat removal.** Updated `blender-mcp` `2.6.7 -> 2.7.0` (handshake verified: `13 -> 14` tools, added `rig_model`; schema bytes `29,865 -> 31,999`) and `unity-mcp` `1.11.1 -> 2.1.1` (CLI `--help` verified and README contract unchanged; live Unity Editor handshake `NOT RUN`). Stripped 9.33 MB of unused multi-language README PNG/JPG assets from `BUNDLED-TOOLS/plugins/ponytail/assets/` (all ponytail tests pass).
- **Hermes retired OpenRouter model migration.** Replaced removed `meta/muse-ember-1.1:free` and `meta/muse-spark-1.2-contributor` (plus retired inactive MoA free IDs) with `openrouter/free` and `openrouter/deepseek/deepseek-v4.1-flash-1214` across the starter config, `TOOLS/set_hermes_routing.py`, `TOOLS/Migrate-HermesProfiles.ps1`, docs, and tests.
- 66 canonical skills total shipped.

## 9.3.1 (2026-12-19)

- **Optional local post-install hook.** After a successful install (doctor PASS, cleanup done, before the closing banner) the installer runs `%USERPROFILE%\.uabs\profile\post-install.bat` if that file exists: its output goes to the console and the details log, and it can never fail the install. Machine-local follow-ups (for example re-applying local wording after an update) no longer need a manual second step. `START-HERE.txt` documents the hook; the contract test pins that it is optional, cannot fail the install and carries no private paths.
- 66 canonical skills total shipped.

## 9.3.0 (2026-12-19)

- **Context-rot evidence in `token-efficiency`.** `references/context-engineering.md` now carries Chroma's Context Rot findings (length alone degrades recall across 18 models; distractors and long history cost more), Anthropic's context-engineering guidance, Claude Code levers (`/clear`, `/context`, `@`-mentions, quiet flags or subagents, `/compact` before breaks, fixed model and effort mid-session) and the API context-editing strategies.
- **New `references/agent-memory.md`.** Four memory layers (transcripts, notes, representations, injected index), the evidence (CL-Bench gains, fixed write-rules hurting, small memory folders beating large ones, wiki gains and limits, shared-page lost updates, memory poisoning) and the rules that follow: a note is a prediction, every entry carries how it was checked, raw files outrank notes, one line per fact, delete stale notes, auto memory and code-graph indices stay candidates until verified.
- **Guidance wired in.** The AIO learning loop adds a memory-hygiene line; `coding-discipline` points auto-memory handling at the new reference; `token-efficiency` lists the reference.
- **Regression guard.** A new contract test pins zero repeated sentences in every generated INSTRUCTION-FILES file, the AIO/SOUL exact-paragraph dedupe (5 shared) and the memory reference's core sections; a duplicate line found during the pass was removed from the AIO learning loop (it already lives in SOUL's workspace paragraph).
- 66 canonical skills total shipped.

## 9.2.12 (2026-12-19)

- **Lesson guidance.** A lesson is the handoff to an owner outside your workspace (tool, forge, bundle); a project's own defects are fixed directly. A short reminder in the workspace about an outside defect is fine as cold-start memory - one line (owner, symptom, evidence), never a context dump - and is deleted once the fix lands. `self-improvement` skill updated; the contract test asserts the handoff wording in all six forms.
- **Context-rot pass.** Always-on forms now carry zero duplicated sentences (the exact-match dedupe at wiring drops 5 of 11 AIO paragraphs); audited the contract, READMEs, agent prompts and skills for context-dump instructions or stale variants (none left); docs stay pointer-first with detail in on-demand skills, aligned with Anthropic's context-engineering guidance and Chroma's context-rot findings.
- 66 canonical skills total shipped.

## 9.2.11 (2026-12-19)

- **Own-workspace lesson rule.** Every instruction form and the `self-improvement` skill now say a lesson goes only to an owner outside your workspace that you do not maintain (bundle, forge/tool/companion, another owner's project): your own project or mod gets the fix directly, never a lesson or a `lesson-inbox/` inside it. Contract test asserts the rule in every form; wired preamble hash refreshed.
- **Consistency pass over the contract.** De-duplicated scope blocks and repeated sentences across SOUL, AIO, Compact, Web, Web Light and MANUAL-PASTE (the exact-match dedupe at wiring now drops a fifth AIO paragraph); put the remaining old boundary-line variants in Compact, Web, Web Light, MANUAL-PASTE, the 0-NATIVE-REASONING README and the capability-routing skill on the canonical two-hard-lines wording; refreshed the seven `BUNDLED-TOOLS/claude-agents` tier prompts to the current scope text (frontmatter untouched).
- 66 canonical skills total shipped.

## 9.2.10 (2026-12-19)

- **Boundary line wording.** Restored the explicit malware phrasing in the Compact/Web/Web Light and manual variants and tightened the canonical line in `normalize_boundary.py` to private users only. Wired preamble hash refreshed.
- 66 canonical skills total shipped.

## 9.2.9 (2026-12-19)

- **Unified scope line across every instruction form.** SOUL, the AIO variants, the manual paste, the native block, the addendum, the adult skills and the wired per-app files now carry one consistent scope statement and the same two boundary lines; the canonical boundary wording in `normalize_boundary.py` and the contract test were updated together. Wired preamble hash refreshed for the edit.
- **File map documented.** `0-NATIVE-REASONING/README.md` and `INSTRUCTION-FILES/README.md` now say what goes where (SOUL = always-on core, AIO = full contract and standalone paste, INSTRUCTION-FILES = assembled per-app file, skills = on-demand detail, prompts = bare templates) against current host guidance on instruction-file size.
- 66 canonical skills total shipped.

## 9.2.8 (2026-12-19)

- **Paste prompts are bare templates.** `PROMPTS/*.txt` now carry only the task, the must-not-change line and the steps for that chat; the standing rules stay single-homed in the installed contract instead of being repeated in every prompt (36 KB -> 20 KB). `PROMPTS/README.md` is trimmed to the prompt table, the model/effort tiers and the `PLAN.md` format. A contract test pins the bare shape (per-prompt size ceiling, no shared contract blocks, must-not-change line) so the duplication cannot creep back.
- 66 canonical skills total shipped.

## 9.2.7 (2026-12-18)

- **Foundation audit: less always-loaded text, fewer wasted hook runs.** An independent audit of everything a model reads or waits for, every finding re-checked before it was applied:
  - The shared contract no longer carries Claude-only model routing (moved into the Claude agent-team block), cache-TTL numbers of one host, or a write-scope rule it repeated from the preamble. Checkpoint records (STATE/PLAN) are exempt from the task-tag rule, so exact requirements survive a hand-off. The `superpowers:*` precedence rule is followable where the canonical twin is not installed.
  - The Codex agent-team block names roles only; models and effort stay in the generated agent TOMLs, and the doctor warns when a tier pins a model Codex no longer lists.
  - Turn-end completeness gate: a release commit older than the session is skipped before the manifest verify (about 2 s per turn end in the bundle checkout), and its verify timeout sits under the host's hook limit.
  - Prompt router: a bare "fix" (a typo, a wording edit) no longer injects the debugging recipe; real failures still route. The upstream-watch line shows only inside the owning project's tree. The agent-route hint names `implementer`/`planner` where the main model makes them the right tier, and covers `Plan`.
  - The MCP park step also parks hook groups a tool installer wrote for its own parked server (`TOOLS/park_hooks.py`, exact copy saved first; only the tool's own hooks leave a shared group, and `restore` puts each back at its position).
  - The codebase-memory skill moved to optional skills and installs with its component (`-Components codebase-memory`), so machines without the tool no longer list it; a copy an earlier install left is removed (backed up) when the tool is absent and the skill was not requested.
  - A stale cached copy of the bundled superpowers plugin is reinstalled through the official CLI when it differs from the bundle copy; a failed reinstall keeps the copied skills and is recorded as failed, not native.
  - Ponytail's per-call hook is removed from Hermes profile configs too when its mode is not auto, and the installer wires it into Hermes only in auto mode.
  - Router and skills: five installed forges gained router rows; references to consolidated skills point at their current homes (and `audit_skills.py` now fails on a retired name); third-party notices list current paths; general prompts name roles instead of one vendor's tiers.
  - The machine map lists each installed game once.
- **Catalog:** context7 4.9.15 (handshake 2 -> 2 tools, schema bytes unchanged).
- 9.2.6 release evidence recorded (STATE).
- 66 canonical skills total shipped.

## 9.2.6 (2026-12-18)

- **Self-improvement is a principle, not a list.** Agents were told to drop a lesson only when they found "a better, newer, faster or higher-quality way" than the guidance, or found it wrong, with one of five fixed kinds. A working route the guidance never mentioned, a reusable fact, or a cheaper way to the same result had no obvious place, and a closed list anchors a model on its items. The trigger is now one test everywhere it is stated (contract, `self-improvement` skill, agent-team rules, inbox README): would the next agent do better work, or the same work for less, if it already knew this? `--kind` is optional and free (one short label, default `finding`) and never limits what may be reported. The craft-only guard, confidence and evidence rules and duplicate merging are unchanged.
- **Stale inbox READMEs refresh themselves.** `lesson.py init` (and the installer) rewrites a README that is an earlier generated copy; a hand-written one is left alone.
- 67 canonical skills total shipped.

## 9.2.5 (2026-12-18)

- **GitHub lookups use the signed-in GitHub CLI when no token is set.** The catalog audit, the upstream watch and the installer's release lookups asked `api.github.com` anonymously unless `GH_TOKEN` or `GITHUB_TOKEN` was exported, so several agent sessions on one PC exhausted the 60-an-hour limit and rows read `error` or `unknown` (403). With neither variable set they now ask `gh auth token` once per run; only github.com's token is asked for (`--hostname github.com`), only a single token-shaped line is accepted, it goes to `api.github.com` only (a redirect to another host drops the header) and it is never printed or stored. No `gh`, a signed-out `gh` or `UABS_NO_GH_TOKEN=1` keeps the anonymous lookup. The installer's bundle update check used the plain headers and now takes the same path.
- **Every project gets its lesson inbox up front.** `lesson-inbox/` and its README used to appear only when the first lesson was dropped, so most projects had no visible place for findings. `lesson.py init [owner|folder]` creates the folder and README and excludes it from Git locally (`.git/info/exclude`, nothing tracked); with no argument it covers every registered project on the PC, and the installer runs it on each install. An existing README is never overwritten.
- 9.2.4 release evidence recorded (STATE).
- 67 canonical skills total shipped.

## 9.2.4 (2026-12-17)

- **Upstream watch hardening, from the 9.2.3 release review.** A partial scan (`--no-catalog`, or one forge with `--no-discover`) replaced the whole cache, so the other forges' and the catalog's pending updates dropped out of the hint until the next full scan; it now refreshes what it looked at, keeps the rest and keeps the full scan's age. A cache with damaged rows or a non-numeric timestamp made `report` and `hint` exit 1; the cache is sanitised on read. A credential typed into a package-name field (`user:secret@host`) was echoed in the validation message and stored in the cache; it is masked in messages, the cache and lesson text. Ten invalid manifests with long warnings pushed the bounded report past 8 KB; invalid entries and warnings are capped and counted.
- A per-dependency `hold` with `hold_at` is documented in `docs/WINDOWS-RECOVERY.md`: the row reads held and lapses when upstream moves past the version the hold was decided against.
- 9.2.3 release evidence recorded (STATE).
- 67 canonical skills total shipped.

## 9.2.3 (2026-12-17)

- **Upstream watch: stale external dependencies surface on their own.** A forge's external checkout sat a major version behind its upstream with no signal. `TOOLS/upstream_watch.py` now compares everything the pack and each forge depends on with its upstream: the pack's catalog (through the existing audit), each forge's own release, and every dependency a forge declares in an `upstreams.json` at its root (Git checkouts, GitHub releases and commits, PyPI, npm; `manual` for things with no machine-readable source). Results are cached; the task hook adds one line per session naming what is pending and how to adopt it, the installer starts a background scan, the doctor reports pending, unknown and undeclared counts, and each pending update is dropped once as a lesson in its owner's inbox. A failed lookup is `unknown`, never `current`; a lower-bound requirement (`"range": true`) is not stale; a recorded hold stays held. `docs/WINDOWS-RECOVERY.md` documents the schema and commands; the `self-improvement` skill says when to declare a dependency.
- **`lesson.py drop <registry id>` writes to the owner's source checkout.** An id that resolved to an installed runtime copy put the lesson where the owner session never looks; the Git checkout with the same companion id now wins, and the command prints which root it chose.
- **`presentation_check.py` image parsing:** `data-src` is no longer read as `src`, an unquoted `src=x.png/>` drops the closing slash, and a `>` inside a quoted `alt` no longer ends the tag.
- **Blender skill packs evaluated** (`docs/TOOL-EVALUATIONS.md`): `EL4CTEO/blender-skills` 2.1.1 is current through AssetForge 0.26.1; `arjun988/blender-skills` is documented, not shipped (95 prose skills, no script, no test, an MCP config on the port the integrated Blender addon uses). firecrawl stays at 3.40.0: the hold is recorded against 3.45.0.
- 67 canonical skills total shipped.

## 9.2.2 (2026-12-17)

- **`quality_record.py` stops reporting a current record as stale.** Findings from seven project builds: the Commit field may carry a note after the sha (`<sha> (tag v1.2.0)`), only the leading sha is read; `stamp` re-points an existing record at HEAD (or `--commit <sha>`) and the declared version without touching scores, and `init --commit <sha>` records a named commit, so a late commit needs no hand edit; the version is also read from `src/<pkg>/__init__.py`, `<pkg>/__init__.py` and `lib/*.psm1` `PackVersion`; generated release reports (`VALIDATION.json`, `SBOM.spdx.json`, `BUILD-RECEIPT.json`, `CHECKSUMS-SHA256.txt`) no longer count as source changes; an evidence cell may carry a bracketed note before the colon (`seen (0.5.0): ...`). `--help` documents the evidence prefixes. `TESTS/test_quality_record.py` covers each case against a real Git repository.
- **`presentation_check.py` counts HTML `<img>` tags.** README galleries written as `<img src alt>` inside `<p>` or `<table>` were invisible to `readme-images` and `readme-alt`; both now read markdown and HTML images.
- **MCP path repair follows a version in the file name.** A Godot update replaces `Godot_v4.7.2-stable_win64_console.exe` with `Godot_v4.8-...` in the same folder; the repair only followed version-stamped folders, so every install reported `DEAD (no replacement found)` for the Godot server. `Repair-McpPaths.ps1` now resolves the same file name with a different version (highest wins); Test-Pack covers it, and the live run repaired the one dead path.
- `Get-GitHubFlags.ps1` prints the HTTP status behind an `unknown` alert count (`<name>_reason=http 403 ...`), so a token that cannot read an alerts API is not mistaken for a clean repository.
- **Catalog pins after a verify run:** Playwright MCP 0.0.88 (25 tools unchanged, schema 21,838 -> 21,857 bytes; catalog and web profile) and Playwright CLI 0.1.27. firecrawl stays at 3.40.0: 3.45.0 still drops `firecrawl_find_tools` and grows the schema to 107,639 bytes.
- 67 canonical skills total shipped.

## 9.2.1 (2026-12-17)

- **The doctor sees tools shadowed inside Git Bash.** Git for Windows' bash searches `%USERPROFILE%\bin` and Git's own `mingw64`/`ucrt64`/`usr` bin folders before the Windows PATH, and Claude Code's Bash tool and hooks run there. The doctor's shadowed-tool check only asked the Windows PATH, so a hand-copied rtk 1.3.0 in `%USERPROFILE%\bin` went unreported while 1.4.0 was "installed and verified", and `rtk_safe_hook.py` (which only rewrites for the measured version) passed every command through raw. `Test-Installed-State.ps1` now checks both and names which shell resolves the other copy (`shadowed_tools[].shell`); `TESTS/Test-GitBashShadow.ps1` runs the real functions against fixture folders (Test-Pack runs it). Still reported, never repaired: the pack does not reorder PATH or delete copies it did not install.
- `START-HERE.bat` restored to CRLF on disk.
- 9.2.0 release evidence recorded (STATE).
- 67 canonical skills total shipped.

## 9.2.0 (2026-12-17)

- **Game-dev routes for AssetForge 0.25.0 and 0.26.0.** `game-dev-starter/references/free-creative-tools.md` gains rows for terrain heightmaps (`assetforge run terrain-generate`: mountains, hills, plains or islands for Unreal, Unity, Godot/Terrain3D or any engine) and navigation meshes (Recast through Godot: `run navmesh-check`), and the web GLB row routes to `run glb-web` (gltfpack 1.3, KTX2/WebP, decode checked). `ai-tooling-stack` names the three recipes and `assetforge tool-setup gltfpack|terrain3d`; `capability-profiles` task recipes route `game-godot` (navmesh, Terrain3D), `game-unreal` / `game-unity` (terrain) and `game-web` (glb-web). Each recipe ran live on this PC before the rows named it.
- **Catalog pins moved to current releases after a verify run:** context7 4.9.14, github-mcp-server 2.4.1 (offline zip refreshed), chrome-devtools-mcp 1.17.0, rtk 1.4.0 (offline zip refreshed; the narrow hook's expected version follows; same output bytes as 1.3.0 on the pinned corpus, 18/18 rewrite answers unchanged). firecrawl stays at its pin: 3.45.0 grows the tool schema from 96,708 to 107,639 bytes and drops `firecrawl_find_tools`.
- `docs/TOOL-EVALUATIONS.md`: Terrain3D, Recast, gltfpack and FastNoiseLite rows record what AssetForge integrated; `docs/GUIDE.md` rtk table measured at 1.4.0.
- 67 canonical skills total shipped.

## 9.1.4 (2026-12-17)

- **A deferred compiler-suite update is retried on the next attended install.** The compiler-suite step is memoized; an unattended (or cancelled-prompt) run that deferred an update still finished the step, so the next install at the PC reused that result and never applied the update. `Install-BuildTools.ps1` now writes `deferred_updates` into `build-tools.json`, and `INSTALL-AIO.ps1` reruns the step instead of reusing its memo when that list is not empty and the run is attended (not `-NoToolUpdates`). `TESTS/Test-BuildTools.ps1` covers the receipt list and the installer's retry rule. Live: the attended install applied the Visual Studio 18.13.2 update after its UAC prompt was approved (receipt `deferred_updates` empty, compile-and-run proofs built, doctor PASS).
- 9.1.3 release evidence recorded (STATE, QUALITY).
- 67 canonical skills total shipped.

## 9.1.3 (2026-12-17)

- **Unattended installs no longer raise UAC prompts.** `TOOLS/Install-BuildTools.ps1`: in an unattended run without admin rights, a managed compiler-suite package whose installer needs elevation (Visual Studio, Build Tools, CMake, .NET SDK, Node: every non-portable winget installer) is not started; when an update is available a warning names it and `build-tools.log` records `update-deferred=<id> reason=unattended-needs-elevation`. Portable packages still update. A run is unattended with `INSTALL-AIO.ps1 -Unattended`, `UABS_UNATTENDED=1`, or inside a Claude Code child process (`CLAUDECODE=1`); `UABS_UNATTENDED=0` forces an attended run. Attended and elevated runs update as before. 9.1.2 only stopped a cancelled prompt from failing the install; the prompt itself still appeared on an unattended PC. Real check: an unattended probe against winget deferred the pending Visual Studio 18.13.2 update without launching its installer. `TESTS/Test-BuildTools.ps1` covers defer, up to date, portable, elevated, attended and detection.
- 9.1.2 release evidence recorded (STATE, QUALITY).
- 67 canonical skills total shipped.

## 9.1.2 (2026-12-17)

- **A cancelled compiler-suite update no longer fails the install.** `TOOLS/Install-BuildTools.ps1`: when a managed package update (Visual Studio, Build Tools, ...) needs elevation and its UAC prompt is declined or times out (installer exit 1602 or 1223), the existing copy is kept, a warning names the skipped update and `build-tools.log` records `update-deferred`; the compile-and-run checks still verify the installed toolchain. Any other updater failure still fails the step. Found by the 9.1.1 install on an unattended PC (Visual Studio 18.13.2 update, exit 1602); `TESTS/Test-BuildTools.ps1` covers both cases.
- 9.1.1 release evidence recorded (STATE, QUALITY).
- 67 canonical skills total shipped.

## 9.1.1 (2026-12-17)

- **Game-dev reference rows from a "10 free GitHub repos for AAA games" list.** `game-dev-starter/references/free-creative-tools.md` (loaded on demand) gains Effekseer (particle VFX, CLI export, engine plugins), Terrain3D and Voxel Tools (Godot), gltfpack (web GLB delivery: meshopt + KTX2, not for engine imports) and Jolt (built into Godot 4.4+). The Material Maker row's old `--target Godot` command matched no export and the 1.8 CLI crashes; it now routes to AssetForge 0.24.0 `texture-procedural`, and the Jolt row to `mesh-collision` / `physics-check`; `ai-tooling-stack` and the Godot task recipe name the same three recipes. Wicked Engine, Recast and ozz-animation were evaluated and left out; nothing enters the catalog or any always-loaded file. Verdicts with versions and licences: `docs/TOOL-EVALUATIONS.md`.
- 9.1.0 release evidence recorded (STATE, QUALITY).
- 67 canonical skills total shipped.

## 9.1.0 (2026-12-17)

- **The contract no longer suppresses planning.** The opening rule said the first output token is the work and plans go only to PLAN.md; current model guidance is that planning in thinking or a one-line intent before multistep work improves results. It now reads: open with the work, no preamble or deliberation about whether to do it; think and plan as much as the task needs (in thinking, one line before multistep work, PLAN.md for long plans). The anti-refusal intent is kept.
- **Superpowers bootstrap in plain language.** `using-superpowers` (canonical and plugin copies) drops the all-caps "MUST / 1% chance / red flags" wording that makes skills over-trigger, and the Claude session-start hook no longer wraps it in `<EXTREMELY_IMPORTANT>`. Same rules: load a skill when its description matches, process skills before domain skills, user instructions first. 3.4 KB -> 1.9 KB per session.
- **Bundle output style is the bundle's own.** `2-PREAMBLES/STYLE-BODY.md` replaces the copy of a personal style file: decide independently, one-line intent before multistep work, lead with the result, recap what was verified and what was not, never trade correctness for brevity.
- **Fewer per-prompt hooks.** Ponytail's prompt hook is wired for Claude only when Ponytail's mode is AUTO (`ponytail_auto.py wire claude --if-auto`; `ponytail_mode.py --apply` re-syncs it), saving ~200 ms per prompt otherwise. The task router says the same workflow line once per session instead of on every prompt.
- **Hand-edited bundle blocks are announced.** When a block the bundle wrote into an instruction file (contract, agent team, profile) was edited by hand since the last install, the first install step that reads the file names it before the bundle rewrites it from its sources (the previous file is kept as `.bak`).
- **Catalog pins.** `mcp-for-blender` 2.6.4 -> 2.6.7 (addon protocol 22; handshake, safe-mode exec and a scene task measured live), `context7` 4.9.13, `comfy-cli` 1.32.0. Held with reasons: `rtk` 1.4.0 (hook rewrite table is measured per version), `firecrawl-mcp` 3.43.1 (schema +10 %, a tool renamed), `unity-mcp` 2.1.0 (major), `superpowers` 7.1.0 (publisher change).
- **Evaluations** (`docs/TOOL-EVALUATIONS.md`): `rust-blender-mcp` 0.5.7 is faster per call and at startup but costs 2.6x the tool schema per request (78 KB vs 30 KB) and needs its own extension; documented, not shipped. SkillOpt is documented as a maintenance method for tuning skill text. `taste-skill` 2.5.1 is an optional design skill; Impeccable stays the default.
- **Companion and lesson tooling** (13 field lessons folded): owner ids match without regard to case; field reports always carry a Target line; an inbox keeps its README when its last lesson closes; launcher shims set `UABS_AGENT=1`, return the target's exit code, write only changed files and take `--owner` for a forge installer; `companion_doctor.py` runs an owner's declared doctor and `companion_registry.py` says how to verify an INSTALLED_UNVERIFIED row; `offline_companions.py` refreshes stale offline companion copies from verified local ones and `build_release.py` refuses stale ones; registry walks skip test and release folders; Windows PowerShell 5.1 children get a clean `PSModulePath`.
- 67 canonical skills total shipped.

## 9.0.0 (2026-12-15)

- **Repeat installs are fast.** A step whose script, shared library, arguments, input files and live result are unchanged is skipped (`step-memo.json`, valid 7 days, cleared whenever the final check does not pass); Hermes profile reads and the final check's read-only probes run side by side. Measured no-op reinstall: 511.5 s -> 134 s. `START-HERE.bat -Full` (or `UABS_FULL_INSTALL=1`) reruns every step; the installed-state check always runs.
- **A repeat install writes nothing.** One resolver picks the Headroom command for every app (an MCP entry no longer flips between two paths on alternate installs), hook wiring leaves an unchanged Hermes config alone, skill sync removes its own `replaced-*` staging folders, and the stale-state cleanup prunes Antigravity MCP and hook backups.
- **Uninstaller.** `UNINSTALL.bat` lists what would be removed; `-Apply` removes only what the bundle added (ledger skills that still match, marked instruction blocks, bundle hook and MCP entries, PATH and variables it recorded), keeps edited skills and your own files, and takes a backup first. CI now installs on a clean Windows runner, runs the installed-state check, uninstalls and asserts nothing of the bundle is left. See `docs/UNINSTALL.md`.
- **Twelve engineering guides are built in.** Security hardening, performance, product telemetry, API and interface design, domain modeling, module design, specs, deprecation and migration, triage, retros, writing for agents and context engineering were an opt-in download; they are now references of `software-design` (new), `reliability-engineering` and `token-efficiency`, adapted from `mattpocock/skills` and `addyosmani/agent-skills` (MIT, notices updated). The opt-in installer is retired; copies it installed are removed by receipt on the next install.
- **New `diagram-design` skill** (chooser, layout and contrast rules, Mermaid and SVG/HTML guides, `diagram_check.py`), and a keyless recent-community-signal sweep in `research-verification`. Task routing sends design, security, performance, diagram and recency prompts to these owners.
- **Codex.** The starter `config.toml` no longer ships `personality = "efficient"`, which current Codex refuses to load. `TOOLS/codex_config_defaults.py` removes that key from an existing config and fills two keys only when absent (`agents.default_subagent_reasoning_effort`, a `compact_prompt` that keeps the request, constraints, decisions and open steps), each written only after every installed Codex binary loads it; `--undo` removes exactly what it added.
- **Smaller always-loaded text.** The wired instruction block is 531 characters shorter in every app (one duplicated paragraph now drops at assembly).
- **Repository hygiene.** The root changelog holds 8.60.0 onward (551 KB -> under 60 KB; older releases in `docs/archive/`, capped by a contract). The generated maintainer index (`MEMORY.md`, 63 KB) is no longer committed: `python TOOLS/update_memory_index.py --find <text>` prints it on demand.
- **Instruction files carry no marker lines.** The installer tracks the blocks it wrote in a ledger (`instruction-blocks.json` in the state folder) instead of HTML comments inside `CLAUDE.md`, `AGENTS.md` and `SOUL.md`; updates still replace in place, text you wrote is kept, uninstall removes only bundle text, and files from older releases convert on the next install.
- **`INSTRUCTION-FILES/`**: the complete, paste-ready instruction file for each app, generated from the same sources the installer wires and checked against the installer's output in the gate. The small starter instruction templates are retired, so a fresh machine and an updated one end up with the same text.
- **Line endings are git's job.** `.gitattributes` is `* text=auto eol=lf` (`.bat`/`.cmd` CRLF, binaries marked); the tree was renormalized once. The guard hook, the restore script, the checker and their contract tests are removed, and an install unhooks the old guard.
- Likeness wording in the contract is explicit: a real person's face builds freely for non-explicit characters, followers, presets and portraits; explicit work with a real reference keeps body, pose and styling with an invented face and name.
- `docs/TOOL-EVALUATIONS.md`: every opt-in, held and rejected component re-judged, and a published 30-skill list checked against the bundle.
- 67 canonical skills total shipped.

---

Releases 8.74 and earlier: [docs/archive/CHANGELOG-through-8.74.md](docs/archive/CHANGELOG-through-8.74.md). The root file holds the current line of releases; move the oldest major there when this file passes 120 KB (contract-checked).
