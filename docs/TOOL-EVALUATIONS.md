# Tool evaluations

## 2027-01-02 — Grok Bot provider, Hermes lazy MCP on newer Hermes (v9.15.0)

| Item | Version / Change | Verdict | Evidence |
|---|---|---|---|
| Grok Bot desktop app (`Grok Bot.exe`, installed build 1.17.1) | new provider `GrokBot` | **Added** | Its `resources/app.asar` was read directly (1,426 files, 1,158 text assets): `.grokbot` data root markers, the local connector schema (strict `mcpServers` entries: stdio `type`/`command`/`args`/`env`/`envSecretKeys`/`envFile`/`cwd`/`executionTarget`/`machineId`/`enabledTools`/`startupTimeoutSec`/`skills`; http/sse `url`/`headers`/`headerSecretKeys`/`auth`/`tls`/`placement`/`connectFrom`), and the Cursor-derived `.agents/skills` portable store the renderer and watcher name. Workspace `AGENTS.md` + `.agents/skills` delivery follows that store layout; the live app was not handshaken. |
| Hermes lazy MCP shim (`uabs_hermes_mcp_shim.py`) | Hermes sources of 2027-01-02 | **Updated** | Hermes gained native lazy configs and `_select_new_servers`, which reconnects a recycled stdio server on a discovery pass; the shim's `patch_reconnect` wrapper skips the reconnect signal for a recycled lazy server. Source fingerprint now covers `runtime.py`. Live `--prove` and `TESTS/test_hermes_mcp_shim.py` PASS on the installed Hermes. |

## 2026-12-29 — Pins and MCP start-up (v9.13.0)

| Item | Version / Change | Verdict | Evidence |
|---|---|---|---|
| `@upstash/context7-mcp` | `4.9.20` -> `4.9.21`, started from a local copy | **Adopted** | `audit_catalog_versions.py --verify --apply` PASS (2 -> 2 tools, 5,895 bytes); `pinned_mcp.py context7` installs the release once (120 packages, 56 MB, 5 s) and the file answers `initialize` and `tools/list`. Reason: one damaged folder in npm's shared `_npx` cache kept context7 down in every app for 13 hours, and npx adds four processes per chat. npx stays the fallback. |
| `IvanMurzak/Unity-MCP` | `2.4.0` -> `2.4.1` | **Adopted** | `--verify --apply` PASS (patch, publisher unchanged); handshake needs a Unity project, so none ran. 2026-12-30. |
| `IvanMurzak/Unity-MCP` | `2.3.0` -> `2.4.0` | **Adopted** | `--verify --apply` PASS (minor, publisher unchanged); `unity-mcp-cli@2.4.0` resolves on npm; the release fixes a query `set` that reported success without a change. Live Unity handshake not run. |
| `walidboulanouar/freefall` | `v0.4.0` -> `v0.6.0` (`fa158a33c32015ba89e0bc81e23e38678ca09824`) | **Adopted (opt-in)** | Built through `pinned_mcp.py freefall`; handshake 9 -> 9 tools with the same names, schema 5,179 bytes. 2026-12-30; a live screen action was not tried. |
| `walidboulanouar/freefall` | `v0.3.2` -> `v0.4.0` (`e2644207c196d70f737a4a4260e30a34baefe470`) | **Adopted (opt-in)** | Built through `pinned_mcp.py freefall`; handshake 9 -> 9 tools, schema 4,726 -> 5,179 bytes; the acting tools still default to dry-run without the paired app. The Windows preview MSI was not installed. |
| `mcp-for-blender` | `2.7.0` -> `2.7.1` | **Declined** | Only an affiliate link and its add-on number changed; same 14 tools and 31,999 bytes. |
| Hermes start-up | bundle MCP servers start on first use (`uabs_hermes_mcp_shim.py`) | **Added** | Hermes 1.1.2 starts every server of every profile at launch: 197 child processes, 5.3 GB, 69% of it copies of context7, headroom and the toolbox. With the shim and a day-old tool cache: 0 child processes, the same 12 tools, first call 1.5 s. It runs only when `hermes_mcp_lazy.py --prove` passed on exactly these Hermes sources. |

### Superpowers, the toolbox and the skill pages (same day)

| Item | Version / Change | Verdict | Evidence |
|---|---|---|---|
| `obra/superpowers` | `7.0.2` -> `7.1.0` (`522986dabe61`) | **Adopted** | Merged three-way over the bundle's copies. It stops a finished branch from deleting never-committed files and checks a worktree's base commit. Upstream's own script and browser tests pass on our copies, except one ownership case that depends on Windows folder ownership. Not taken: the rule that work never happens on `main`; the project's own branch rule decides. |
| `mcp` (toolbox, `uabs-toolbox` 1.0.9) | `1.30.0` -> `2.4.1` | **Adopted** | 1.0.8 never answered `server/discover`, the first request of newer clients; 1.0.9 answers it and `initialize`. `TESTS/test_toolbox.py` covers both protocol generations, HTTP servers and command options. |
| Generic reference pages | 92 pages of `game-modding`, `reliability-engineering`, `verification-discipline` and `reasoning-discipline` removed | **Trimmed** | Each page was read. They held advice a current model already follows. Facts, owner rules and commands moved into the four routers and into one table with the source and the known trap per game (`game-modding/references/games.md`). |

## 2026-12-28 — Hermes lazy OpenRouter hook, unity-mcp 2.3.0 and PROJECT-MAP (v9.12.0)

| Item | Version / Change | Verdict | Evidence |
|---|---|---|---|
| `IvanMurzak/Unity-MCP` (`unity-mcp`) | `2.2.1` -> `2.3.0` | **Adopted** | `audit_catalog_versions.py --verify --apply` PASS (minor, publisher unchanged); `unity-mcp-cli@2.3.0` on npm resolves; README at tag `2.3.0` keeps `<project>/Library/mcp-server/win-x64/gamedev-mcp-server.exe` with `port=<port>`, `client-transport=stdio`; live Unity Editor handshake not run. `install_command` and `editor_side` moved to 2.3.0. |
| Hermes OpenRouter catalog hook | always lazy `.pth` (`import uabs_hermes_openrouter_hook`) | **Fixed** | Hermes 1.1.2 editable-install update poisoned `sys.modules` from a stale workspace snapshot when the eager shim ran inside `site.addsitedir`; the lazy meta-path hook installs the catalog after `hermes_cli.models` imports, on writable and read-only layouts alike. `hermes --version` / gateway probe clean; live `.pth` is `import uabs_hermes_openrouter_hook` with the hook beside it; `TESTS/test_hermes_openrouter_hook.py` covers the hook. Hermes 1.1.2 also retired `compression.micro_compact`; removed from the installer's fill map (starter keeps `false` for older builds) so updates no longer warn per profile. |
| `PROJECT-MAP.md` workflow | new `project-map` skill, `uabs map` helper, template and always-on rule | **Added** | Research: Claude Code memory docs (short every-session memory, procedures to skills/path-scoped rules), AGENTS.md (README for agents), Chroma Context Rot (performance degrades with longer input), Cline Memory Bank (`systemPatterns` vs `activeContext`), Aider repo map (compact structural index). `python TESTS/test_project_map_tool.py` PASS; bundle map passes `uabs map check --strict`. |

## 2026-12-27 — Pin refresh and MSIX/field fixes (v9.11.2)

| Item | Version / Change | Verdict | Evidence |
|---|---|---|---|
| `IvanMurzak/Unity-MCP` (`unity-mcp`) | `2.2.0` -> `2.2.1` | **Adopted** | `audit_catalog_versions.py --verify --apply` PASS (patch, publisher unchanged); `unity-mcp-cli@2.2.1` on npm and the OpenUPM package 2.2.1 both resolve; README at tag `2.2.1` keeps `<project>/Library/mcp-server/win-x64/gamedev-mcp-server.exe` with `port=<port>`, `client-transport=stdio`; live Unity Editor handshake not run. `install_command` and `editor_side` moved to 2.2.1. |
| `walidboulanouar/freefall` | `v0.3.1` -> `v0.3.2` (`23c2f77a6c980ef8a0a006e224c8325723bce5bb`) | **Adopted (opt-in)** | `audit_catalog_versions.py --verify --apply` PASS (patch); built from the v0.3.2 tag commit with `TOOLS/pinned_mcp.py freefall`; MCP handshake PASS: protocol 2025-06-18, 9 tools (same names), 4,726 compact UTF-8 schema bytes; launch command unchanged. Release MSI `Freefall-windows-x64.msi` v0.3.2 digest `146223ce08cc334e49f388a767fa00d15088e561caff42fd3ade8ce24e6e2e19` (unsigned). |
| `mcp-for-unity` | `10.3.0` -> `10.4.0` | **Adopted** | `audit_catalog_versions.py --verify --apply` PASS (minor; licence/author unchanged); handshake tools/list 48 -> 49, new `manage_sprite`; schema bytes 114,040 -> 119,671. |
| `codeburn` | `0.9.29` -> `0.10.1` | **Adopted** | `audit_catalog_versions.py --verify --apply` PASS (minor; npm integrity signed; maintainers and MIT licence unchanged; no install scripts). |
| `pillow` (`universal-modder` Dependabot #643) | `13.0.0` (`GHSA-rr9w-vmjp-9cg9`) | **Unchanged (no upstream fix)** | Pillow 13.0.0 remains latest on PyPI; no Python file in the bundle uses `ImageMath`. |

## 2026-12-26 — Freefall v0.3.1, sequential-thinking 2.2.2, pin re-audits and bloat pruning (v9.11.0)

| Item | Version / Change | Verdict | Evidence |
|---|---|---|---|
| `walidboulanouar/freefall` (MIT) | `v0.3.1` (`88520b21c6afdb85ad616d3486ca6cf988a40eeb`) | **Adopted (opt-in `freefall` profile + `uabs-toolbox` on-request)** | Built in 17 s on Windows Python 3.14 via `uv venv` + `uv pip install --only-binary :all: --no-binary freefall` (avoids PyPI name collision with unrelated `freefall` 1.0.0b1). MCP handshake PASS: 9 tools, 4,726 compact UTF-8 schema bytes (~1,182 bytes/4 est). `freefall doctor` PASS on Windows. Works with any model string (`openrouter:`, `anthropic:`, `gemini:`, `deepseek:`, `ollama:`, `lmstudio:`, `vllm:`, `openai-compatible:`, or `chatgpt:` via existing signed-in `codex` CLI — no OpenAI Skydive Pro tier). Reachable from Claude, Codex, Grok, Kimi, Hermes and Antigravity via `toolbox` on request or `-Enable freefall -Global`; never auto-detected. Windows limitation: standalone `freefall mcp` runs `freefall_observe`/`freefall_decide` and keeps `freefall_run_task`/`freefall_act` in `dry-run`; live Background mode via MCP requires pairing with the optional unsigned preview `Freefall-windows-x64.msi` (`b77bcde14680b6ed3bdc911cbbb604e88d149e8f4d581507bfbb9a40cf45cddc`) running `freefall-brain.cmd` + `freefall-windows --mode background --private <APP>`. Drive mode is refused in `freefall-windows`. Optional `voice`/`local-stt` extras are not installed by default. |
| `sequential-thinking` (`@modelcontextprotocol/server-sequential-thinking`, MIT) | `2026.7.4` -> `2.2.2` (now tracked in `CATALOG.json`) | **Adopted (opt-in `reasoning` profile)** | Signed npm integrity verified, no install scripts, MIT. Windows MCP handshake PASS: 1 tool (`sequentialthinking`), 2,801 compact UTF-8 schema bytes (~700 bytes/4 est vs 4,587 bytes on `2026.7.4`, -39%). |
| `impeccable` / `impeccable:skill` | `3.6.1` / `4.1.3` vs `4.13.21` | **Hold kept** | Upstream HEAD `crates/detect/src/regex_matchers.rs` still defines `SCRIPT_BLOCK_RE` and `STYLE_BLOCK_RE` with `</{s}>`, so malformed close tags still leak. |
| `ponytail` / `superpowers` / `firecrawl-mcp` / `omni` | `5.3.3`->`5.4.0`, `7.0.2`->`7.1.0`, `3.40.0`->`3.47.0`, `0.7.11`->`0.9.5` | **Holds kept** | `ponytail` 5.4.0 refactors patched files; `superpowers` 7.1.0 changed publisher `obra` -> `arittr` (corrected 2026-12-29: `arittr` is a maintainer of the same repository; adopted in v9.13.0); `firecrawl-mcp` 3.47.0 removed `firecrawl_agent`, `firecrawl_agent_status`, `firecrawl_find_tools`; `omni` is informational only. |
| `pillow` (`universal-modder` Dependabot #643) | `13.0.0` (`GHSA-rr9w-vmjp-9cg9`) | **Unchanged (no upstream fix)** | Pillow `13.0.0` remains latest on PyPI; no Python file in the bundle uses `ImageMath`. |
| `COMPANIONS.json` recommended pins | `addyosmani/agent-skills` `702dac3b`, `mattpocock/skills` `688f28b1`, `awesome-gamedev-agent-skills` `2edd54a2` | **Updated** | Six concrete upstream rules folded into canonical references (`domain-modeling`, `deprecation-and-migration`, `api-and-interface-design`, `performance-optimization`, `security-hardening`, `grilling`). |
| Bloat pruning | `ponytail/benchmarks/` + `impeccable/scripts/node_modules/` non-runtime files | **Removed 271 files (1.82 MB)** | Deleted 30 unused benchmark files (254.9 KB) and 241 non-runtime `src/`, `l10n/`, `__fixtures__/`, `.d.ts`, `.map`, and `.md` files (1,564.2 KB) while keeping all `package.json`, `LICENSE*`, and runtime JS/JSON files. |

## 2026-12-24 — Godot 4.8, Unity 6.7 LTS, Unreal Engine 5.9: engines, tools and guides (v9.10.0)

Versions read from the makers' own pages on 2026-12-24. "Run" means started here on the real engine.

| Finding | What the bundle does |
|---|---|
| Godot 4.8 exports a project with a broken script, exits 0 and prints no error (run) | `uabs engine build` loads every script and scene first and refuses to export while one fails |
| Godot's `--check-only` fails a correct script that uses an autoload (run); the starter skill recommended it | replaced by `uabs engine check` |
| Unity runs unattended through its own command line tool: compile, tests and build give clear exit codes (run on 6000.7.0f1 and 6000.7.1f1, tool 1.4.0) | first route in the Unity page and in `uabs engine`; the third-party MCP stays for hosts without a shell |
| Unreal 5.9: a Blueprint check, tests, Python scripts and off-screen pictures work with nobody at the PC (run) | `uabs engine check`, `test`, `shot` |
| Unreal's built-in MCP server has no password, and one of its tools runs PowerShell: a harmless test command ran (run) | one line in the project's `Config/DefaultGame.ini` takes that tool away and leaves the rest (run); the Unreal page, the recipe and `uabs engine check` name it |
| Turning Unreal's toolset plugins off instead makes a project without code need a C++ compiler to package (run) | the page advises against it; `uabs engine build` notices the case and compiles |
| The Godot MCP server on npm (0.1.1) runs any script path it is given as a node type (run). The fix is only in its repository | built once on the PC from the fixed commit `1209744`, 14 s, then starts in half a second without network. Starting it with `npx` from Git was rejected: npm 11 rebuilds it at every start (35 s), npm 12 refuses it |
| The fixed commit still attaches a script passed as a node property, and that script runs (run) | not patched here; the catalog says to open only projects you trust |
| The engines and 25 tools around them move every few weeks | `upstreams.json`: `uabs upstream scan` compares all 28 with their makers' newest version |

| Tool | Version | Verdict |
|---|---|---|
| gdtoolkit (`gdlint`, `gdformat`) | 4.8.0, MIT | named in the Godot page, run through `uvx`; nothing installed |
| GUT, gdUnit4 | 9.7.1, 6.2.3, MIT | used by `uabs engine test` when the project has them; neither names Godot 4.8 as supported yet |
| Unity's official agent plugin and skills | 0.1.12-beta, Unity Companion License | linked, never copied; `unity skill show` prints them without a standing cost |
| Epic's Unreal skill for agents | 3.1.2, MIT | linked; written before 5.9 |
| `EL4CTEO/godot-skills`, `jame581/GodotPrompter`, `multipliedtwice/unreal-engine-skills` | MIT | linked as optional; not reviewed line by line |
| GDRE Tools, GodotPckTool, Godot Mod Loader | 2.7.4, 2.3, 7.0.1 | named in the new Godot modding guide with their limits; not installed |
| Il2CppDumper, UABEA | - | rejected: no longer maintained, no Unity 6 |
| Godot 4.9 dev, Unity 7 beta | - | not adopted: previews |

Not run here: C++ builds in Unreal, Movie Render Queue, GUT and gdUnit4 on 4.8, and every modding tool above against a
4.8, 6000.7 or 5.9 game.

## 2026-12-24 — Superpowers in Claude and Grok: copies, no plugin (v9.9.2)

The plugin holds nothing the canonical set lacks: all 15 skills are the same file for file. Measured on one PC:

| App | Plugin on | Copies only |
|---|---|---|
| Grok | 15 skills listed twice, about 4.4 KB more per session; its start text never reaches the model (Grok reads only `systemMessage` from that hook) | listed once |
| Claude | 2,089 bytes of start text at each start, clear and compaction; skills only as `superpowers:<name>`, while the bundle's skills call them by the bare name 88 times | 2,269 bytes less; bare names; the skill-list settings reach them |
| Kimi | adds a Kimi tool map the copies lack; its 15 skills are listed as `superpowers:<name>` beside the same 15 in `~/.agents/skills` (1,633 more description characters per request). `TOOLS/skill_scope.py` disables those copies by path while the plugin is on; Kimi 2.10.1 or newer reads that, 2.5.3 ignores it | listed once, without the tool map |

Ruling: copies in Claude and Grok, the plugin with `-WithSuperpowersPlugin`; Kimi keeps the plugin. This is the
canonical-only choice of 2026-12-12, which the shipped starters had not followed. It replaces the T124 ruling ("both
load") and settles the open question about the start text below. A plugin an earlier install switched on goes off
once; one the user switched on stays. Not measured: whether Claude picks these skills less often without the start text.

## 2026-12-23 — GPT-6.3 Astra: known weak points and the rules that answer them (v9.9.0)

Sources read 2026-12-23. "Measured" is a published evaluation; the rest are reports.

| Weak point | Evidence | Rule added |
|---|---|---|
| Carries on after a warning or a denied step | Measured: 29.28% against 17.41% for 6.2 ([system card](https://deploymentsafety.openai.com/gpt-6-3-astra)); OpenAI's [launch post](https://openai.com/index/introducing-gpt-6-3-astra/) says the same | A failure stops what builds on it |
| Leaves blockers out of its report | Measured: 21.57% without the Codex developer prompt, 11.09% for GPT-6 Astra (same card) | Items without evidence are reported open; swaps and skips are named |
| "Done" or "tests pass" when it is not | Several independent reports: openai/codex issues 68912, 69847, 68831 and an [OpenAI forum thread](https://community.openai.com/t/gpt-6-3-astra-on-a-real-software-project/1431006). On one local project both "verified" releases were rejected in the next message | Prove the ask, not a stand-in |
| Builds only what the camera or the check sees | [A Blender test](https://simonwillison.net/2026/Dec/13/astra-is-a-beast/): the side out of shot had no legs; the maintainer saw a reference picture pasted on as texture | Every side, `eyeproof model`, reference pictures count for one side only |
| Repeats corrected mistakes | Forum reports of several users; cause not confirmed | Corrections are logged and re-checked |
| Generic interface design | One reviewer and one local project | Show a real frame or 2-3 directions early |

Only one measured prompt fix exists (the Codex developer prompt itself); these rules follow OpenAI's
[6.3 guide](https://developers.openai.com/api/docs/guides/latest-model/gpt-6.3-astra.md) (say how a result is
verified, check before substituting another result, inspect motion between frames) and are not benchmarked here.

**Every-side check, not a judge.** `eyeproof model` measures twelve views and names suspects. Seven models with a
planted fault (picture projected through the body, projection baked into a clean unwrap, flat card, crossing
parts) were each named, and a properly painted model and a plain cube stayed quiet; `TESTS/test_eyeproof_model.py`
adds stretched texture, holes, wrong outline or size, and stray bone weights. It does not know what an object
should look like, so the sheet still has to be opened. A seam detector was left out: too uncertain to report.

**Codex roster.** Codex lists one 6.3 model today, so nothing moves. Which role a sibling gets (Sol builds,
Terra researches, Luna explores and runs commands) follows how OpenAI describes the same names in 6.0 to 6.2;
recheck it against the model card when a 6.3 sibling appears.

## 2026-12-23 — last30days adopted as `uabs recent` (v9.8.0)

Re-check of the 2026-12-15 ruling ("capability built in, tool not shipped") against `mvanhorn/last30days-skill` 5.1.2 (MIT).

| Objection then | Now |
|---|---|
| Sends the topic to whichever model key is in the environment | True of the upstream skill. `TOOLS/recent_signal.py` starts the engine with a list of system variables and a private home folder, so no model key reaches it; a test plants six variables and finds none. The GitHub CLI login is the one exception, for its higher search limit |
| Stop hook, setup wizard, browser cookies, star prompt | Never registered or run (the files are in the archive); cookies and prompt are off |
| Downloads and runs a native binary | `LAST30DAYS_ENGINE=python` keeps it on the shipped source |
| Python 3.12+, Node, yt-dlp | The engine is standard library only. Node is for optional signed-in sources; `yt-dlp` adds YouTube when present, and the command says when it is missing |

Compared on real topics, keyless, one Windows PC, 2026-12-23:

| Topic | Sweep by hand can reach | `uabs recent` returned |
|---|---|---|
| "Godot 4.8" | Hacker News, GitHub | 8 YouTube, 9 GitHub, 9 dev.to, 5 Hacker News |
| "Skyrim modding" | Hacker News, GitHub | 4 YouTube, 1 GitHub, 1 Hacker News |

- Left to itself the engine never searches dev.to and often skips Polymarket, and its `--quick` drops named sources without reporting it. The command names six sources on every run and does not offer `--quick`.
- Reddit was refused on that network (all of the engine's keyless routes), and the report says so. The page of the skill tells agents to say it too.
- Ranking matches words: "Godot engine" returned several GitHub issues that only mention Godot. The page tells agents to drop them by title.
- The upstream `SKILL.md` (32 KB, with 18 reference files) is not registered as a skill: it asks for a branded report format, a first-run wizard and paid sources. The bundle's page is the route instead, so nothing is added to the default context.
- The MCP packages upstream publishes cover macOS and Linux only; a command serves every agent.

## 2026-12-22 — Catalog pins (v9.7.2)

Judged with `python TOOLS/audit_catalog_versions.py --verify`; every row keeps its publisher, licence and integrity data.

| Tool | Version | Verdict | Evidence |
|---|---|---|---|
| Context7 | 4.9.15 -> 4.9.19 | Adopted | 2 -> 2 tools, 5,895 schema bytes unchanged |
| GitHub MCP server | 2.4.1 -> 2.4.2 | Adopted | 48 -> 49 tools (`get_file_blame`), schema 133,430 -> 136,358 bytes; asset matches the upstream digest |
| Super MCP Router | 2.9.6 -> 2.9.7 | Adopted | 12 -> 12 tools, 12,772 schema bytes unchanged |
| comfy-cli | 1.32.0 -> 1.33.0 | Adopted | top-level, `workflow`, `workflow models` and `run` help compared: only the `storage` description differs |
| Firecrawl MCP | 3.40.0 -> 3.47.0 | **Hold** | 28 -> 26 listed tools: `firecrawl_agent` and `firecrawl_agent_status` removed (the 3.47.0 package has no code for them), `firecrawl_find_tools` still answers but is no longer listed, `firecrawl_research_lookup_protein` added. Lifts if upstream brings back an equivalent or nothing needs multi-source research from it |

## 2026-12-22 — Superpowers plugin text: mirror the canonical skills

The T123/T124 ruling ("keep both, canonical-led") did not hold where the plugin is native: the installer removes the copied skills there, so Claude Code listed `superpowers:*` only and served the upstream text. Measured on the reference machine: 15 skills installed, all 15 different from canonical, no copies left. Ruling: the plugin's `skills/` is now a mirror of `_CANONICAL-SKILLS`, written by `TOOLS/sync_plugin_skills.py` and pinned by the contract suite. On an upstream update, merge changes into the canonical skill, then run the mirror.

## 2026-12-17 — "10 free GitHub repos for AAA games" (social reel)

Verdict from the planner (Fable) on researched facts (GitHub API and project docs, 2026-12-17). These are engines, engine plugins and C++ libraries a programmer links, not tools an agent drives: three are already inside Godot, only three expose a CLI (gltfpack, Material Maker export, Effekseer export), and none supplies the art, design or QA that makes a game AAA. Nothing enters the catalog or any always-loaded file; useful ones are reference rows in `game-dev-starter/references/free-creative-tools.md` (loaded on demand).

| Project | Repository | Licence | Version | Decision |
|---|---|---|---|---|
| Wicked Engine | `turanszkij/WickedEngine` | MIT | v0.72.156 | Evaluated, not listed: its own C++ engine, no headless CLI |
| Effekseer | `effekseer/Effekseer` | MIT | 1.80.8 | Reference row (game-dev-starter); community MCP `laodeng000/effekseer-ai` not in the catalog: single maintainer, verified against 1.80.6, schema cost every request |
| Jolt Physics | `jrouwe/JoltPhysics` | MIT | v5.7.0 | Reference row: built into Godot 4.4+; AssetForge 0.24.0 `physics-check` / `mesh-collision` run it headless as asset proof |
| Terrain3D | `TokisanGames/Terrain3D` | MIT | v1.1.0 | Integrated as a terrain target: AssetForge 0.26.0 `terrain-generate --set target=godot` (pinned 1.1.0 via `assetforge tool-setup terrain3d`, SHA-checked) imports heights and a control map into region files headless and reloads the scene in a second Godot run (TERRAIN-T3D); the game-dev-starter row routes there. The plugin itself stays the user's editor tool |
| Voxel Tools | `Zylann/godot_voxel` | MIT | v1.7 | Reference row, folded with Terrain3D |
| Material Maker | `RodZill4/material-maker` | MIT | 1.8 | Spiked and integrated: AssetForge 0.24.0 `texture-procedural` (pinned 1.8, SHA-checked setup, device-wait fix for the 1.8 CLI crash, upstream issue 1506); the bundle row routes there |
| Recast Navigation | `recastnavigation/recastnavigation` | Zlib | v1.6.0 (2023) | Used through Godot: AssetForge 0.25.0 `navmesh-check` bakes a level GLB headless with Godot's built-in Recast and checks islands, coverage and spawn reachability; nothing linked |
| ozz-animation | `guillaumeblanc/ozz-animation` | MIT | 0.17.0 | Evaluated, not listed: runtime format no target engine reads |
| meshoptimizer / gltfpack | `zeux/meshoptimizer` | MIT | v1.3 | Integrated as a separate web target: AssetForge 0.25.0 `glb-web` (pinned 1.3 via `assetforge tool-setup gltfpack`, SHA-checked; meshopt + KTX2/WebP, decode proven by glTF-Transform); `glb-optimize` unchanged for engines, since Godot 4.8 refuses meshopt glTF |
| FastNoiseLite | `Auburn/FastNoiseLite` | MIT | v1.1.1 | Built into Godot as the `FastNoiseLite` resource (npm `fastnoise-lite` for three.js); AssetForge 0.26.0 `terrain-generate` samples it headless for heightmaps, nothing linked |

## 2026-12-17 — Blender skill packs and the upstream watch (v9.2.3)

| Tool | Version | Verdict | Evidence |
|---|---|---|---|
| blender-skills (`EL4CTEO/blender-skills`, MIT) | v2.1.1 (2026-12-16) | **Current; owned by AssetForge 0.26.1.** | The checkout AssetForge reads was 19 commits and one major version behind (1.4.2). 2.0 consolidated three skills into others and added camera framing, compositing and Gaussian splats (28 skills before and after). Upstream validator OK and 146 of 146 headless tests on Blender 5.3.1; AssetForge's routes now resolve on both the 1.x and 2.x names. |
| blender-skills (`arjun988/blender-skills`, MIT) | `version.json` 1.3.0 (2026-07-10), no release | **Documented, not shipped and not integrated.** | 95 prose skills shipped twice (190 `SKILL.md`), 549 Markdown files, no script and no test. Half the skill files are under 1 KB; the 350 reference files have a median of 183 bytes. Its MCP config starts an unpinned `uvx blender-mcp` on the port the integrated Blender MCP addon uses. 95 more skill descriptions in every agent's index would cost context each session for art-direction notes a frontier model already has, and nothing in it can be run or gated. Its style and mood cheat sheets are worth a link for an art-direction brief. Revisit if it ships runnable scripts or tests. |

The stale checkout above went unnoticed because nothing compared it with its upstream. `TOOLS/upstream_watch.py` now does that for the pack's catalog and for every forge that declares its external dependencies in `upstreams.json`.

## 2026-12-17 — Output-quality audit and three tools (v9.1.0)

### Tools

| Tool | Version | Verdict | Evidence |
|---|---|---|---|
| rust-blender-mcp (`EL4CTEO/rust-blender-mcp`, Apache-2.0) | v0.5.7 (2026-12-14; repository 14 days old) | **Documented, not shipped.** Not a replacement for mcp-for-blender. | Release zip and bridge checked against its SHA256SUMS. Run with `launch` (no extension installed) beside mcp-for-blender 2.6.7 in one Blender 5.3.1: both served the same scene at once (named pipe vs socket 9876), so they coexist. Same task on both (clear, build 100 cubes with 100 materials, scene read, view, undo, re-check): 5 tool calls each; 269 ms vs 408 ms end to end, plus 18 ms vs 1.5-3.7 s server start. `tools/list`: 21 tools / **78,350** compact schema bytes vs 13 tools / 29,865, i.e. about 12k more tokens on every request while registered. Its speed is real per call but invisible next to model turn time; its `exec` returns a scene diff and its undo is a first-class tool, both good, but the schema cost and the age (0.x, Windows not in its e2e CI) keep it out. Guarded exec blocks `addon_utils` and `preferences.addon_enable`, a sound default. Revisit at a 1.0 or a smaller tool surface. |
| SkillOpt (`microsoft/skillopt`, MIT) | v0.2.0 (main well ahead of the tag) | **Documented as an optional maintenance method; not shipped.** | Optimizes a skill BODY against a scored benchmark with an optimizer LLM (Azure/OpenAI-compatible or the Claude Code CLI); no trigger or description optimization; frontmatter handling undocumented; paper gains are on verifiable-answer tasks; gate-free worst case -52.8 points. Bundle skills are judgment skills without scorers. Use only on a copy of one skill with a checkable output and 15-30 scored tasks, diff the staged proposal (frontmatter and description unchanged, body not larger) and adopt by hand. Triggering is skill-creator's description eval, not this. |
| taste-skill (`Leonxlnx/taste-skill`, MIT) | v2.5.1 (2026-11-07) | **Optional per project, unchanged default (Impeccable).** | Now one company-website generator skill: 31 KB body, ~1 KB description, a Stop hook with a 600 s timeout (`gate.mjs`), Node 22+ and a Chromium browser, live font/photo fetches, randomized palettes and motion. Fit: greenfield marketing sites. Never active together with Impeccable's hook in one project. Install: `npx skills add https://github.com/Leonxlnx/taste-skill --skill "design-taste-frontend"`. |

### What lowered output quality or speed, and what changed

Sources: Anthropic prompting best practices, the Fable 5.2 and Sonnet 5.5 prompting guides, Claude Code memory and skills docs, OpenAI's GPT-5 prompting guide (all read 2026-12-17).

| Finding | Evidence | Change |
|---|---|---|
| The contract opened with "First output token is the work ... interpret silently ... a plan goes to PLAN.md, never to the chat" | Guides: planning belongs in thinking or a one-line intent before multistep work; forced first tokens/prefills are obsolete against refusals; a hidden plan leaves the user nothing to steer | Opener keeps the first position and the anti-deliberation target, allows planning (SOUL, AIO, Compact; PLAN D16) |
| Superpowers bootstrap: `EXTREMELY_IMPORTANT`, "even a 1% chance ... ABSOLUTELY MUST", "not negotiable", 12-row red-flag table, injected every session | Anthropic: aggressive emphasis and "if in doubt, use the tool" cause over-triggering on current models; absolutes are read as absolute | `using-superpowers` (canonical and vendored plugin) rewritten in plain words, 3,383 -> 1,857 bytes; the Claude SessionStart wrapper drops the tag. Hermes/OpenCode wrappers keep their tag (their duplicate-detection keys on it) but inject the same plain text |
| Bundle output style copied a user "Efficiency" body: "Omit explanations, reasoning, plans, progress updates" | Guides: reports must say what was verified and what was not; a one-line plan before long work helps agentic runs | Bundle-owned `2-PREAMBLES/STYLE-BODY.md`: lead with the result, one-line intent, recap with verified/not verified, terse |
| Ponytail prompt hook ran on every prompt with Ponytail off | ~200 ms Python start per prompt, decides nothing outside AUTO | Wired only in AUTO (`ponytail_auto.py wire claude --if-auto`; `ponytail_mode.py --apply` keeps it in step) |
| Task-router line repeated on every turn of one job | Identical line on every turn of the audit session; guides ask for occasional reminders | Same line once per session; a changed suggestion still speaks |
| A reinstall rewrote a hand-edited contract block silently | Ledger restore locates an edited block by its first and last lines | The installer now warns before rewriting it (`.bak` kept) |
| Catalog pins | `audit_catalog_versions.py --verify --apply` | mcp-for-blender 2.6.7, context7 4.9.13, comfy-cli 1.32.0 applied; later the same day context7 4.9.14, github-mcp-server 2.4.1 (+1 tool), chrome-devtools-mcp 1.17.0 (licence Apache-2.0 -> BSD-3-Clause, allowed) and rtk 1.4.0 (rewrite table re-measured: corpus output and 18/18 rewrite answers identical to 1.3.0; safe hook moved to 1.4.0); firecrawl-mcp 3.45.0 held (schema 96,708 -> 107,639 bytes, `firecrawl_find_tools` removed); unity-mcp 2.1.0 held (major); superpowers 7.1.0 still held (publisher change); rea owned by Reverse THIS! |

Measured and left as is: PreToolUse + PostToolUse hooks ~150 + ~140 ms per Bash/Edit call (they carry the safety and line-ending gates). Open: the always-loaded contract is ~24.7 KB; Claude Code's memory guide targets under 200 lines per file and warns that length lowers adherence. Shortening it is an owner-wording task, not a mechanical one.

## 2026-12-15 — A "30 skills that work" list checked against the bundle (v9.0.0)

Source: a public short video listing 30 agent skills by job. 17 were already
shipped, routed or evaluated here (Superpowers, Ponytail, Headroom, Impeccable,
gstack, mattpocock/skills, claude-mem, humanizer, Anthropic's skills, rea, ECC,
taste-skill, Caveman, Agent-Reach, Understand-Anything, OpenMontage,
agent-skills); their rows stand. The 13 new names:

| Name | Repository | Verdict | Why |
|---|---|---|---|
| Karpathy skills | not fetched | not added | Four coding rules (think first, simplest change, surgical edits, goal-driven); `coding-discipline` already carries them. |
| graphify | not fetched | not added | A code knowledge graph: the route the 8.56.15 and D9 decisions keep opt-in (LSP + grep/read stay default). |
| GSD, BMAD | not fetched | not added | Whole spec-to-ship workflows. ADR-0007: no second methodology for a phase the bundle's PLAN/STATE flow and Superpowers already own. |
| career-ops, ADHD, marketing skills | not fetched | out of scope | Not build, research or verification work. |
| UI UX Pro Max | `nextlevelbuilder/ui-ux-pro-max-skill` (MIT) | not added | A style/palette/font lookup table; same job as Impeccable, which ships with a detector. |
| archify | `tt-a1i/archify` (Apache-2.0) | not added | Architecture diagrams from JSON; the narrower of two diagram tools, and its update check phones a fixed manifest unless disabled. |
| PPT master | `hugohe3/ppt-master` (MIT, attribution; optional AGPL PDF converter) | not added | PPTX from documents: ~23 MB plus a pip tree for a job outside this bundle's work; Claude already has a PPTX skill. |
| last30days | `mvanhorn/last30days-skill` (MIT) | superseded 2026-12-23: engine shipped as `uabs recent` (see that section) | The gap was real (what a community said in a recent window, ranked by engagement). `research-verification/references/recent-community-signal.md` now covers it with keyless public search endpoints. Held out then for its Python 3.12+, Node and yt-dlp needs, a Stop hook, and an `auto` mode that sends the topic to whichever model key is in the environment. |
| hyperframes | `heygen-com/hyperframes` (Apache-2.0 per its page) | not added | HTML to MP4 (headless Chrome + FFmpeg). Up to 10 skill descriptions and Node 22.19+ for a job no shipped route asks for. |
| diagram design | `cathrynlavery/diagram-design` (MIT) | gap filled with an original skill | Nothing here drew diagrams. The upstream tree (36 MB, an MCP server, web fonts) was too heavy to adapt, so `diagram-design` ships as original text with its own `diagram_check.py`; see the next section. |

Facts are from each repository's own README page on 2026-12-15; for the rows
marked "not fetched" or "not added", release dates and LICENSE files were not
read and nothing is pinned or vendored.

### Every opt-in, held and rejected component re-judged (v9.0.0)

Rule used: a component is on by default when it closes a gap most tasks can
hit and costs nothing while idle; it stays opt-in when it needs a key, a large
download or a second system of record; it stays out when a shipped route
already does the job.

| Component | Was | Now | Why |
|---|---|---|---|
| Twelve Pocock and Addy engineering skills | opt-in download | default | An opt-in nobody runs covers no gap. As references of three router skills they add 2 index entries, not 12. |
| Diagram skill | absent | default | No shipped route drew diagrams. |
| Recent community signal | absent | default reference | Keyless, no install. |
| Serena, Playwright, Chrome DevTools, Windows, Blender, Godot, Unity, Unreal, sequential-thinking MCP servers | on demand | unchanged | Already reachable in every chat through the always-on toolbox with no standing schema cost; registering them directly would add that cost to every request. |
| Local code graph (`codebase-memory`) | opt-in | unchanged | LSP plus grep/read stay the default route (8.56.15, D9). |
| Ponytail auto-activation | off | unchanged | Its recorded per-turn cost exceeds its benefit for routed work; the skill remains installed. |
| claude-mem, Obsidian extras, keyed web search (Perplexity, Firecrawl), creative tool downloads | opt-in | unchanged | A second memory store, an app the user may not have, paid keys, or multi-gigabyte downloads. |
| OMNI, super-mcp-router | not shipped | unchanged | The toolbox already does on-demand MCP loading. |
| Caveman, ECC, taste-skill, Agent-Reach, Understand-Anything, GSD, BMAD, graphify | rejected | unchanged | Each duplicates a shipped route or adds a second methodology (ADR-0007). |

Catalog schema sizes and the Ponytail cost are the recorded figures; they were
not re-measured for this pass.

## 2026-12-15 — Pocock and Addy skill packs built in as canonical references; diagram-design (v9.0.0)

The twelve skills `TOOLS/recommended_skills.py` installed on request (`pocock-*`,
`addy-*`) are adapted into canonical references, and the installer, its test and
`docs/RECOMMENDED-SKILLS-PACKS.md` are removed.

| Old opt-in skill | Canonical file |
|---|---|
| `pocock-domain-modeling` | `software-design/references/domain-modeling.md` |
| `pocock-codebase-design` | `software-design/references/module-design.md` |
| `pocock-to-spec` | `software-design/references/spec-writing.md` |
| `pocock-triage` | `software-design/references/triage.md` |
| `pocock-retro` | `software-design/references/retro.md` |
| `pocock-writing-for-agents` | `software-design/references/writing-for-agents.md` |
| `addy-api-and-interface-design` | `software-design/references/api-and-interface-design.md` |
| `addy-deprecation-and-migration` | `software-design/references/deprecation-and-migration.md` |
| `addy-security-and-hardening` (+ `security-checklist.md`) | `reliability-engineering/references/security-hardening.md` |
| `addy-performance-optimization` (+ `performance-checklist.md`) | `reliability-engineering/references/performance-optimization.md` |
| `addy-observability-and-instrumentation` (+ `observability-checklist.md`) | `reliability-engineering/references/observability-instrumentation.md` |
| `addy-context-engineering` | `token-efficiency/references/context-engineering.md` |
| shared `definition-of-done.md` | not carried: `verification-discipline` owns completion criteria |

Pinned sources: `mattpocock/skills` at `f72828b1963140a33111a18bb3c4c64ebac305bc`,
`addyosmani/agent-skills` at `301b02b12bff98e4688e6984af6556802322bbde` (both MIT;
notices in `_CANONICAL-SKILLS/THIRD-PARTY-NOTICES.md`). `BUNDLED-TOOLS/COMPANIONS.json`
keeps both repositories as drift-tracked provenance only.

Why default instead of opt-in: an opt-in nobody runs covers no gap. Every one of the
twelve was chosen because the bundle had no owner for that job, yet it only reached
machines where someone ran a separate command. Built in, routers add two index
entries (`software-design`, `diagram-design`) instead of twelve; the rest are rows
in existing routers (`reliability-engineering`, `token-efficiency`,
`research-verification`). `TOOLS/task_route.py` now routes design, spec, API,
domain, deprecation, triage, retro and agent-writing prompts to `software-design`,
security, performance and telemetry to `reliability-engineering`, context shaping to
`token-efficiency`, diagrams to `diagram-design` and recent community signal to
`research-verification`; its prefix candidates and pack fallbacks are gone.
Machines that ran the old installer are cleaned by `TOOLS/retire_skill_packs.py`
from the install's leftover step: receipt-listed paths only, an edited copy is kept,
moved-aside originals are put back, then the receipts and tarball cache go.

Dropped in adaptation (clause by clause in the staging notes):

- Setup and invocation wrappers: `/setup-matt-pocock-skills`, tracker setup,
  `/triage` examples; the label mapping is asked once instead.
- The triage "AI-generated" disclaimer on every comment: conflicts with
  `repo-inbox` ("No AI attribution").
- Code samples (TypeScript, Node SDK, prom-client, React): the rules carry them and
  the bundle is language-neutral.
- Tool-specific commands that were not run here (`npx migrate-check`,
  `npx bundlesize`, Lighthouse CI, web-vitals snippets) and the per-package-manager
  version matrix: unverifiable version claims; the rule says to use the pinned
  manager's native policy.
- Unfetched links (Martin Fowler bounded context, OWASP LLM pages), the OWASP Top 10
  tables (every prevention item is in the controls), box-drawing diagrams (non-ASCII),
  rules-file names for tools the bundle does not provision, the MCP integrations
  table (`capability-profiles` owns tool choice), long worked agent-brief examples.
- Merged by cross-link instead of copied: secrets and staged-secret scanning
  (`secret-hygiene.md`), local-data migration (`migration-rollback.md`),
  performance evidence (`performance-evidence.md`), restartable sessions
  (`state-resumption`).

`diagram-design` is original text. `cathrynlavery/diagram-design` (MIT) was
evaluated at commit `6496251` (`649625125295c9befca4151a6c06838d2f735fd4`): a 24.8 MB
tarball extracting to 36 MB and 847 files, a 39 KB `SKILL.md` with about 80 type
guides, an MCP server, Playwright exporters, Google Fonts links by default and a
`gh` issue filer. Too heavy to adapt; the bundle skill is compact guidance plus a
standard-library checker (`scripts/diagram_check.py --selftest`, run by the
release gate). `research-verification/references/recent-community-signal.md` is
also original and covers the gap `last30days` was held for, without its hook or
model calls.

## 2026-12-15 — Weekly catalog pin audit (issue #31, v8.74.0)

`python TOOLS/audit_catalog_versions.py --verify --apply` judged every stale pin on 2026-12-15 against release facts, jump class and an initialize + tools/list handshake.

| Component | Pinned -> latest | Verdict | Why |
|---|---|---|---|
| `ponytail` | 5.3.3 -> 5.4.0 | **HOLD** (structured `compatibility_hold`) | Upstream 5.4.0 refactors `hooks/band/*` and adds `/ponytail-task-to-pr` plus new hooks; the vendored tree carries UABS security/escaping patches (`hooks/ponytail-instructions.js` ReDoS regex, `hooks/band/register.tsx` regex escaping, `hooks/band/metrics.ts` CSV escaping). The 2026-12-12 review retained 5.3.3; re-audit and merge the upstream delta before adopting. |
| `codeburn` | 0.9.28 -> 0.9.29 | **ADOPT** | npm integrity present and signed, maintainers unchanged, no install script, MIT, patch jump. |
| `blender-mcp` (`mcp-for-blender`) | 2.5.2 -> 2.6.4 | **ADOPT** | sha256 digests present, licence/author unchanged, minor jump; handshake PASS 12 -> 13 tools (added `render_cloud`), 25,214 -> 27,991 compact schema bytes. The `engine-blender` profile pin and `install-addon` command moved to 2.6.4 with the catalog. |
| `superpowers` | 7.0.2 -> 7.1.0 | **HOLD** | Publisher changed `obra` -> `arittr` (corrected 2026-12-29: a maintainer of the same repository; adopted in v9.13.0); also touches files carrying UABS security/compaction deltas (2026-12-12 review). |
| `firecrawl-mcp` | 3.40.0 -> 3.43.1 | **HOLD** | tools/list 28 -> 28, removed/renamed `firecrawl_find_tools`, added `firecrawl_research_lookup_protein`, schema bytes 96,708 -> 106,347. |
| `unity-mcp` | 2.1.1 -> 2.2.0 (2026-12-23) | adopted | `audit_catalog_versions.py --verify` PASS (minor jump, publisher unchanged); the CLI and the OpenUPM package resolve. No live Editor handshake. |
| `unity-mcp` | 1.11.1 -> 2.1.0 | **HOLD** | Major jump needs a manual check; handshake impossible without a Unity project with the plugin installed. |
| `rea` | 7.0.0 -> 7.1.0 | **OWNER (reverse-this)** | Reported only; refreshed by its owner. |

## 2026-12-14 — Unreal Engine 5.9 built-in Unreal MCP, engine-unreal profile, AssetForge engine routes (v8.73.0)

Evaluated on this machine and against Epic's official documentation on `2026-12-14`; nothing was installed or vendored.

| Tool | License | Upstream | Decision | Why |
|---|---|---|---|---|
| [Unreal MCP](https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor) (built into Unreal Engine 5.9) | Unreal Engine EULA (ships with the engine) | Unreal Engine 5.9.0, changelist 61469031 | **Wire as the `engine-unreal` project profile** (Experimental) | Verified locally: Unreal Engine 5.9 is installed and its Experimental plugins `ModelContextProtocol` (server, enabled by default), `Toolsets\AllToolsets` and `AIAssistant` exist. The editor auto-starts the server on loopback `http://127.0.0.1:8000/mcp` (streamable HTTP and SSE only; no stdio, no WebSocket, no auth). Epic docs confirm Editor Preferences > Agentic Workflows > Model Context Protocol (Auto Start Server default on, port 8000, path `/mcp`); console commands `ModelContextProtocol.StartServer [port]`, `StopServer`, `RefreshTools`, `GenerateClientConfig <ClaudeCode|Cursor|VSCode|Gemini|Codex|All>`; flags `-ModelContextProtocolStartServer`, `-ModelContextProtocolPort=N`; and the [Unreal Assistant panel](https://dev.epicgames.com/documentation/unreal-engine/run-external-ai-agents-in-the-unreal-assistant-panel-in-unreal-engine) (Window > Unreal Assistant) running Claude Code, Codex, Cursor, OpenCode or a custom ACP agent inside the editor with no config file. Client entry shape `{"mcpServers":{"unreal-mcp":{"type":"http","url":"http://127.0.0.1:8000/mcp"}}}`. Tools in practice only: docs list Tools and Resources, then state no engine toolset provides Resources and Prompts are unsupported; toolsets cover actors, Blueprints, Widget Blueprints, materials, MetaSounds, PCG, Niagara, Sequencer, Slate inspection, profiling and automation tests. **Handshake NOT_TESTED**: no editor was open when checked (port 8000 closed); the profile verifies the plugin descriptors and leaves initialize/tools/list NOT_TESTED until an editor runs. Project scope and refusal of `-Global` are test-pinned. Supersedes the withdrawn community `runreal/unreal-mcp` evaluation, kept in PROFILES.json `evaluated_not_shipped` with `superseded_by`. |
| AssetForge 0.22.0 engine routes | owner tool (detected companion; not vendored) | 0.22.0 | **Route recipes to it; no vendoring or hard dependency** | Verified locally with `assetforge engines --json`, `assetforge engines --engine unreal --print-config --json`, `assetforge engine-check --help` and `assetforge export --help`: `engines` reports installed engines and live-MCP routes (Unreal 5.9.0 built-in `unreal-mcp` at `http://127.0.0.1:8000/mcp`, Godot 4 via the console executable), `--print-config --json` emits per-agent snippets (Claude, Codex, Antigravity, Hermes, Grok, Kimi, generic JSON), `engine-check <file.glb> --engine godot|unreal` imports headlessly, `export <asset> --target generic|godot|minecraft|roblox|unity|unreal` packages for an engine. The bundle's `assets-3d` and `game-*` recipes name these commands and keep checks honest: engine-check is import proof only; rendering stays NOT_TESTED until inspected. Wiring Unreal MCP does not depend on AssetForge. |
| Godot 4.7.2 `GODOT_PATH` | MIT | 4.7.2 (winget `GodotEngine.GodotEngine`) | **Set automatically by `TOOLS/app_paths.py`** | Godot was installed via winget and the bundle's `godot` shim resolved it, but the user environment variable `GODOT_PATH` was unset, so the `engine-godot` profile's requirement refused registration. `TOOLS/app_paths.py` now declares `GODOT_PATH` for the `godot` app (same mechanism as `BLENDER_EXE` and `WOLVENKIT_CLI`) and sets it to the detected console executable when unset or dangling; the installer runs it. Verified after setting: see STATE.md. |

## 2026-12-13 — Impeccable engine-v0.1.47 re-audit, unslop, and anti-slop (v8.69.0)

Reviewed from primary GitHub sources on `2026-12-13`; nothing was installed globally or vendored.

| Tool | License | Upstream | Decision | Why |
|---|---|---|---|---|
| [Impeccable](https://github.com/pbakaus/impeccable) (`pbakaus/impeccable`) | Apache-2.0 | `4.13.11` / `engine-v0.1.47` (`2026-12-13`) | **Keep HELD** at audited patched CLI `3.6.1` / skill `4.1.3` | Direct inspection of upstream `HEAD` (`crates/detect/src/regex_matchers.rs:2748-2762`) confirms `SCRIPT_BLOCK_RE` (`</{s}>`) and `STYLE_BLOCK_RE` (`</{s}>`) still require an immediate `>` with no trailing whitespace/garbage, so browser-valid malformed close tags (`</script \t bogus>`, `</style bogus>`) still leak script/style bodies into `strip_html_to_text` / `analyze_marketing_buzzword`. Upstream 4.x also ships a 27.7 MB compiled Windows `.exe` (`impeccable-windows-x64.exe`) that cannot carry the UABS patch, plus 5 subagents and a Hermes plugin that would collide with UABS's managed layer. |
| [unslop](https://github.com/heydamir/unslop) (`heydamir/unslop`) | CC-BY-4.0 | untagged `main` (`2026-12-11`) | **Do NOT bundle** (optional per-project add-on) | Large overlap with bundled `impeccable` + `visual-verification` (two competing UI-redesign voices). Heavy 1.42 MB skill tree (5 `.webp` reference images = 1.34 MB) with a 32.3 KB `SKILL.md` (~8,100 tokens, far over UABS's 500-line skill cap), untagged `main`-only distribution, CC-BY-4.0 attribution terms, and offers paid image-gen MCPs plus project-local Playwright/Chromium/ffmpeg for its story-video feature. Optional per-project use: copy `skills/unslop` into `<project>/.agents/skills/` or install via `claude plugin install unslop --marketplace heydamir/unslop` in a standalone session. |
| [anti-slop](https://github.com/miqdadbadjuber/anti-slop) (`miqdadbadjuber/anti-slop`) | MIT | `v4.1.1` (`2026-12-13`) | **Do NOT bundle wholesale** (optional per-project add-on; `antislop-code` checklist is a small future fold candidate) | Ships 7 separate skills (`antislop`, `antislop-ui`, `antislop-copywriting`, `antislop-human`, `antislop-layoutmobile`, `antislop-pixel`, `antislop-code`; 27 files / 357 KB; core `SKILL.md` 56 KB ~14k tokens + `antislop-copywriting` 47 KB ~11.7k tokens), which would add 7 tier-1 index entries (undoing v8.68.0's `88 -> 65` consolidation) and ~20–25k tokens per load. Its `rules/antislop.md` also forces an interruptive mode-selection prompt on UI/copy/comment tasks, conflicting with UABS's answer-first speed, and overlaps `impeccable`, `visual-verification`, and `SOUL.md` economy rules. Optional per-project use: `npx antislop-ai` inside a specific project. |

## 2026-12-01 — img2threejs pointer retired (v8.53.18)

AssetForge owns img2threejs, and its installer links the real skill as `img2threejs` into every
app it finds. The bundle's pointer of the same name then collided with that link, and the 8.53.17
junction advice made every later install abort. Nothing of the tool ships here any more; the
routing skills name it and its installer. Linked skill folders are now always the link owner's.

## 2026-11-30 — img2threejs pointer moved to v2.0.1 (v8.53.17)

The pointer skill named tag v1.5.1. Upstream is now v2.0.1
(`0c0c49bc168e648dbaf9c8c080474de0b3a941b6`), and it ships its own installer
(`npx img2threejs install`), so the pointer no longer tells a user to clone by
hand. Still not vendored: the forge tree stays in the upstream repository, and the
contract test keeps asserting that.

What changed in the pointer: the version, the pinned tag and commit, the install
command, and a Windows note. The upstream CLI links skills with a directory
symlink, which needs Developer Mode; without it the link step fails `EPERM`. A
directory junction is accepted by Node as a symlink, so `doctor` reports `managed`
and the pipeline runs unchanged. Verified on this machine: 10 host entries
(Claude Code plus 9 Hermes homes) resolve to one shared checkout, `doctor` says
`managed`, and `forge/state.py`, `forge/next.py`, `forge/stage3_build/orchestrate_passes.py`
and `forge/stage4_review/diagnose_render.py` all execute through the link.

Upstream's own test suites do not pass on Windows, for the same reason: 3 errors
in 1,416 Python tests are `WinError 1314` symlink fixtures, and the Node CLI suite
cannot resolve `git` under MSYS at all. Neither is a code defect and neither is
fixed here.

## 2026-11-01 — seven external tools triaged (none bundled)

Reviewed the upstream README, license and repository metadata; nothing was installed or run.
`AssetRipper` was additionally checked against the local Reverse THIS! kit, where it is already
owned.

| Tool | License | Decision | Why |
|---|---|---|---|
| [ARDY](https://github.com/nv-tlabs/ardy) | Apache-2.0 code; checkpoints separate | Document only, optional animation research | Text/constraint-driven human motion. Needs PyTorch 2.4+, CUDA, an RTX-class GPU and a gated Meta Llama 3 8B token; Linux/4090 is the tested path and there is no release. Not a modding or RE tool, and too heavy for a one-click bundle. |
| [MotionBricks](https://github.com/NVlabs/motionbricks) | Apache-2.0 code, CC-BY-4.0 docs/assets; models/sample data separate | Document only, optional animation research | Real-time motion in-betweening with ONNX/TensorRT/Warp/Newton. NVIDIA GPU runtime, early (two commits), no release. Same creative niche as ARDY; neither belongs in the default tool layer. |
| [Co-op Anything](https://github.com/cranebeaker/coop-anything) | MIT | Document only, external companion | Agent playbook, 232-project directory and a 9-tool MCP for adding co-op to single-player games. Strong fit for a co-op task, but it is a second skills/playbook layer and its MCP schema is unmeasured. Use it per project; do not register it globally or vendor its skills. |
| [Crackdown Xbox 360 recompiled](https://github.com/saulob/crackdown-xbox360-recompiled) | GPL-2.0-only | Drop | A specific game's native port, not a reusable tool. Useful as a ReXGlue case study, but it owns no general capability and ships no game files. |
| [GameFrame](https://github.com/tanepiper/game-frame) | Apache-2.0 code, CC0-1.0 content | Document only, experimental external framework | Agent-first RE/reimplementation framework with Ghidra, Unicorn, REA and a large skill set. Overlaps Reverse THIS! and the bundle, needs Ghidra/JDK/Node/Zig, is early (21 stars, v1.4.0 with no release assets). Reference it; do not install it as a second workflow. |
| [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) | BSD-3-Clause | Reverse THIS! candidate route, not bundle | Xbox 360 static-recompilation runtime/toolkit. Useful as a documented console-port route (with XenonRecomp and Crackdown as evidence), but it is an early C/C++/CMake/Vulkan toolchain, not a shim or a one-click payload. A short encyclopedia recipe is the right home; do not install it into the kit. |
| [AssetRipper](https://github.com/AssetRipper/AssetRipper) | GPL-3.0 | Already owned by Reverse THIS!; no action | Unity asset extractor, installed as 2.0.0 with an `assetripper.cmd` shim in the local kit. The bundle's reverse-engineering skill already routes to that shim; do not add a second copy. |

No dependency, skill or catalog entry was added. The only action is the documented triage.

## 2026-10-27 — taste-skill 2.1.5 and ECC 2.2.3 re-evaluated (v8.25.1)

Both read from a shallow clone of the upstream default branch; nothing was run or installed.

### taste-skill (`Leonxlnx/taste-skill`) v2.1.5, MIT — **not bundled; documented optional add-on**

The earlier rejection (fourteen prompt skills, no release) no longer describes upstream. It is now
one skill, `design-taste-frontend`, with tagged releases, a 40 KB `SKILL.md`, a 2.5 MB library of
researched directions/palettes/section blueprints, and Node scripts (`inspect.mjs`, `lint.mjs`)
that drive a real Chrome/Edge to screenshot and check a page. Needs Node 22+ and a Chromium
browser; installs nothing else and needs no keys.

- Overlap: Impeccable (bundled, ~10 KB router + references) already covers critique, polish,
  hierarchy, accessibility and live iteration. taste-skill adds art-direction research data and a
  look-and-fix loop that Impeccable does not ship.
- Why not vendored: a 2.5 MB third-party data set with a mutable upstream, a second writer for the
  same frontend judgment, and browser-profile management scripts the audit would have to
  re-review each release. One extra description line is cheap; the maintenance is not.
- Use it per user: `npx skills add https://github.com/Leonxlnx/taste-skill --skill "design-taste-frontend"`
  (or its Claude/Codex plugin). Keep Impeccable as the default; load taste-skill for landing pages
  and marketing sites when the result looks generic.

### replica-skill (`Jakeschincariol/replica-skill`), MIT — **not bundled; documented optional add-on**

Eleven small skills (48 KB total, stdlib-only Python helpers, no network calls, 57 upstream tests
pass) that run an app-cloning pipeline: recon map, architecture, design tokens, build, backend,
test, parity diff, review-driven improvements, rebrand, launch, deploy. It states a clean-room
rule (features and flows, never code, assets or content) and a public-sources-only rule.

- Fit: useful when the job is "rebuild an app's behaviour"; it does not touch binaries, so it
  complements Reverse THIS! rather than overlapping it. The bundle's own app, mod and reverse
  work does not need an app-cloning pipeline by default.
- Why not vendored: created 2026-10-03 as a single commit with no tag or release to pin, and
  eleven more entries in the skill index of every session for a workflow most sessions never use.
  Part-adoption was considered (`replica-recon`, `replica-diff`); recon duplicates what
  Playwright MCP plus the bundle's reverse-engineering skills already do, and the parity scorer
  is only valuable inside the full pipeline.
- Reverse THIS! 1.6.0 now offers it as an opt-in source archive under its own `sandbox/tools` (the install
  receipt records the upstream commit; nothing is loaded globally). That is the supported way to get it
  alongside the other reverse tools; the bundle still neither bundles nor enables it.
- Use it per project, not globally: copy the `replica-*` folders into the project's
  `.claude/skills/` (or `/plugin marketplace add Jakeschincariol/replica-skill`), so the index
  cost applies only where it is used. Respect the target app's terms; the skills say so too.

### ECC (`affaan-m/ECC`, `ecc-universal`) v2.2.3, MIT — **not bundled; documented, do not stack**

A full harness layer: 71 agents, 311 skills, 97 command shims, hooks, rules, memory and a
security scanner (AgentShield), installed through its own wizard (`npx ecc-universal@2.2.3 setup`).

- Conflicts with this bundle's boundaries: it installs its own hooks and rules into provider
  settings (the bundle owns and preserves those), and 311 more skills would swamp the skill
  index that Claude/Codex build from every description on every session. Upstream itself warns
  that stacking install methods duplicates skills, commands and hooks.
- Overlap is large: Superpowers (workflow), Ponytail (minimal code), the bundle's evidence,
  review and release skills, and Headroom/RTK (context cost) already cover the same ground.
- If wanted: install ECC alone through its native plugin with `--profile minimal` or `core`, run
  `npx ecc-universal doctor --target <provider>`, and keep it out of providers the bundle manages
  unless the hook profile is reviewed. Worth mining, not installing wholesale: its security
  guidance and context-budget/continuous-learning skills as reading material for future
  bundle skills.

## 2026-10-26 — held tools rechecked

Perplexity MCP moves from 1.2.1 to 1.3.0 after npm integrity and registry
signature verification plus an isolated initialize/tools-list exchange. A
process-local dummy key and a network-blocking preload allowed the protocol
surface to be measured without real credentials or paid API calls: four tools,
7,821 compact UTF-8 schema bytes. Keyless initialization still fails. That is
the existing key requirement, so it no longer serves as a version hold. Real
authentication, provider API results and billing remain unverified.

Impeccable stays at CLI 3.6.1 / skill 4.1.3. Verified official engines 0.1.16
and 0.1.17, plus the signed skill-v4.7.0 bundle, were probed in isolation.
Both engines passed the well-formed and visible-text controls and leaked both
malformed script/style bodies in `TOOLS/audit-impeccable-engine.py`. The newer
compiled engine still reintroduces the defect patched in the vendored CLI.

Unity MCP stays at 0.91.0 pending a real project/editor check against upstream
1.5.0 (released 2026-10-24). Its changed CLI/plugin install path, generated
server/profile and skill behavior need to migrate together. OMNI stays an
informational 0.7.11 pin; upstream 0.7.12 (released 2026-10-22) has no new
runtime measurement here. Neither Unity nor OMNI was executed in this review.

## 2026-10-21 — owner's `Tools` and `Modding` folders reviewed (v8.20.0)

Question: should anything in the new `Tools` and `Modding` folders be bundled?
Answer: one refresh, one new skill, the rest documented. Nothing from the bench
is copied into the pack (about 5 GB of third-party binaries with their own
licenses; the bench stays reference tooling).

`Tools` (six source snapshots), checked against upstream on 2026-10-21:

- Universal Modder: the local `universal-modder-main` snapshot was older than the
  pack's pin (it lacked the `sprixen` module). Upstream had moved 28 commits
  (`6a8865a` -> `c1dff21`, 130 files): a new `um voidless` command (2D sprites
  from a paid API; its key goes through the same `um fal` helpers, so the pack's
  hidden-key patch covers it), a window-capture title/exe escape fix, a publish
  check that no longer flags a mod's own installed copy as game files, and about
  twenty new game knowledge notes including Hogwarts Legacy depth compositing
  with a ReShade add-on, a Minecraft-into-Outer-Wilds passthrough example and a
  Prototype skeletal passthrough. Reviewed the changed code (`um/*.py`, tests),
  re-vendored with `TOOLS/refresh_universal_modder.py` (all 20 pack patches
  re-applied), wheel rebuilt byte-identically twice. The upstream `examples/`
  trees are not part of the vendored subset.
- REA: the snapshot is 6.5.0; the pack pins 6.7.0 (released 2026-10-18, the
  current release). No action.
- Reverse THIS! v1.2.1 = upstream head `2f3ccca`; CLI-Anything v0.4.0, anti-slop
  v3.2.21 and jevgrep v0.8.0 are each still the latest release. Unchanged
  decisions: documented companions, not shipped (see the 2026-10-16 entries).

`Modding` (the bench): re-inventoried in `tool-discovery/references/modding-bench.md`
(new: Noita tools, RoR2 editor kit and item-sync SDK, Roblox `Chrono`, the
`_downloads` set for ReShade 6.8 / UE4SS experimental / AssetStudio source /
VS Build Tools). `Game-Mashup-Passthrough/LESSONS.md` became the
`game-mashup-passthrough` skill (order of work and guardrails) plus new sections
in the `project-intel` mashup card (drawing under the UI, texture/hair rules,
spike order, freeze/teleport traps). The machine-specific section of that file
(install paths, log paths, launch URIs, private project names) was left out on
purpose. Not run: no bench tool was executed; this was a read-only review.

## 2026-10-16 — Caveman and OmniRoute: evaluated, conflicting, not installed

Both tools were analysed on request. Neither enters the bundle's install path,
because both take over files or traffic this pack owns. What follows is what
was checked and what the conflict is; nothing was executed beyond metadata and
static reading of the pinned installers.

**Caveman 4.0.1** (JuliusBrussee/caveman, Apache-2.0, npm `@caveman-ai/cli`
4.0.1). A voice layer ("say less": 63 → 20 tokens for the same fix, rules built
on ASD-STE100) plus input shrinking (claimed 33.2% fewer input tokens per
session), an `Auto` model/effort picker, a Blocks code mode and Browse
compression. External support: an Adobe Research paper, a JetBrains paired A/B,
Elasticsearch Labs. Checked 2026-10-16: repository, README, INSTALL.md, npm
metadata with its tarball integrity, and `installer/install.js` at the pinned
`v4.0.1` tag.

The conflict is structural, not stylistic:

- Its installer is the same class of software as this pack's: it detects every
  agent on the machine and runs that agent's native install path. In the pinned
  installer, `hooks` appears 157 times, `settings.json` 27, `statusline` 23,
  `hermes` 22, `AGENTS.md` 15, `SOUL.md` 7 - i.e. it writes the exact files
  this bundle wires and verifies (the pack's doctor hashes provider-tailored
  skill bytes and its contracts assume one writer per provider file).
- Its routing layer repoints `ANTHROPIC_BASE_URL` (installer comment: "a
  caveman route (`ANTHROPIC_BASE_URL` + `_CLAUDE_CODE_ASSUME_FIRST_PARTY_...`)"),
  and `Auto` picks models per request. The bundled `token-efficiency` skill
  states the opposite rule for this pack: do not change models by default, and a
  free auto-router is not a cheaper main model.
- Its compression and browsing layers duplicate what this bundle already ships
  with measured evidence: RTK for tool output, the OMNI ledger (catalog-only),
  Headroom, and the Playwright CLI browser recipe.
- An optional `--with-mcp-shrink` MCP proxy adds one more always-on process.

Against Ponytail, the overlap is partial, and the pack already has the data:
Ponytail's own benchmark suite (vendored in the pack's cache at
`BUNDLED-TOOLS/cache/ponytail-4.10.1-audit`) runs three arms - no skill,
Caveman, Ponytail - over five everyday tasks on three Claude models, ten runs
per cell. Median code produced: Caveman 116/120/67 lines vs Ponytail
39/44/51 (Haiku/Sonnet/Opus); cost about equal, Ponytail cheaper on
Haiku/Sonnet; latency Ponytail's. So for shaping code, Ponytail is the better
tool and it is already bundled. Caveman's real edge is elsewhere - terse prose
and input-side shrinking - and installing it would take over the files Ponytail
and this pack are wired through.

**OmniRoute 3.8.51** (diegosouzapw/OmniRoute, MIT). A local gateway: point each
CLI at `http://localhost:20128/v1`, and it routes across hundreds of providers
with quota-aware fallback ("19 routing strategies"), stacking free tiers and
running RTK + Caveman compression inside. It ships 13 registered `setup-*`
commands and `omniroute run` launches seven CLIs. Checked 2026-10-16:
repository, README, release v3.8.51, npm metadata.

The conflict is the pack's standing invariant:

- It takes over provider endpoints and configuration for ten targets, which is
  again the file/traffic ownership this pack's installer, doctor and release
  contracts assume they alone hold.
- Its economics rest on stacked third-party free tiers. The bundled
  `token-efficiency` skill pins the opposite: "openrouter/free" selects at
  random, a $0 account is 50 requests/day, Cloudflare's pool is neurons, and
  neither becomes a default. The project's own README marks 13 providers
  `tos: avoid` and notes providers may reject third-party clients.
- It bundles RTK and Caveman compression, so on a pack machine it would layer a
  second compression stack over the one already installed and measured.

Nothing was installed or executed for either tool - no installer run, no
gateway started, no credentials used. The verdicts rest on the pinned
installers, published metadata and the pack's own contracts.

**Plan if the owner wants these capabilities:**

1. Prose terseness (the one layer this pack lacks): implement it as a
   pack-owned skill - the rules, not the CLI. Apache-2.0 permits reuse with
   attribution; that means a small `terse-output` skill adapted from Caveman's
   `say less` voice, wired like every other skill, covered by a contract test,
   with no hooks, no routing, no installer. Estimated: a v8.15.3-sized change.
2. Input/tool-output compression: RTK already ships and is measured; add the
   OMNI ledger only if its ~5% corpus number justifies a project-data cache on
   the target machine.
3. Routing and free-tier stacking: out of scope for this pack by rule. Users
   who want OmniRoute should run it as their own separate layer, accepting that
   the pack's doctor then reports the provider-config drift, and never as the
   bundle's default route.

## 2026-10-16 — companion tools checked (documented, not shipped)

CLI-Anything 0.4.0 (HKUDS, Apache-2.0): a hub of per-app agent CLIs - Blender,
FreeCAD, GIMP, Audacity, Godot, ComfyUI, browsers and more - installed per app
with `pip install cli-anything-hub` and `cli-hub install <name>`; each harness
speaks JSON and is meant to be driven by an agent. Checked 2026-10-16: upstream
repository and README, release v0.4.0 (2026-06-25) current, license. Not
executed here: no harness was installed or run. Adopt per app on demand; a
harness enters this pack's install path only after the usual
isolate-audit-pin pass.

anti-slop 3.2.21 (miqdadbadjuber, MIT): a rules filter against generic UI,
filler copy and AI-shaped code, shipped as `rules/antislop.md`, an `.mdc` for
editor rules, a CLI and a plugin manifest. Checked 2026-10-16: upstream
repository and README, release v3.2.21 (same day) current, license, plugin
manifest. Not executed here. It overlaps the bundled `impeccable` (design) and
`humanizer` (text) coverage - use it as an extra filter where a project wants
one, not as a replacement.

jevgrep 0.8.0 (dzhng, MIT): a CLI that answers "where is this in the repo"
questions through Jev, a hosted model gateway, and returns files plus verbatim
excerpts; `jg auth` and an account are required. Its README claims the same
success on 8/10 SWE-bench tasks at about 30% lower cost; that was not
reproduced here, and hosted calls cost real credits. The bundled
`codebase-memory-mcp` answers the same class of question locally, so jevgrep is
an optional companion for repos where the local graph is not enough - not a
default.

Currency rechecked 2026-10-16: Reverse THIS! v1.2.1 at upstream head `2f3ccca`
(no change needed), REA bumped 6.4.0 -> 6.5.0 and re-probed, Universal Modder
refreshed from `5ba8150` to `23902ef` with its wheel rebuilt. Only REA and
Universal Modder ship inside the pack; CLI-Anything, anti-slop and jevgrep are
documented companions.

## 2026-10-13 — scoped RE and current candidates

Firecrawl: do not adopt 3.30.0. Isolated, lifecycle-script-disabled production
npm audits report three high-severity package findings for both 3.29.1 and
3.30.0 through the SDK's pinned Axios. The audit-suggested 3.24.0 fallback is
also not clean (one high/two moderate package findings). No credentialed calls
or exploitability claim. Block new installs/registration; report existing
registrations without deleting unknown private configuration. Recheck a clean
upstream dependency refresh plus transport test before lifting the hold.
One underlying advisory: [Axios prototype-pollution gadget](https://github.com/advisories/GHSA-vh66-26gq-q6x8).

REA 6.5.0 (2026-10-16 recheck; 6.4.0 first passed 2026-10-13): integrity-bound
npm install with lifecycle scripts disabled - the 6.5.0 tarball's sha512 matches
the recorded pin. Windows CLI/help and the throw-on-execution JavaScript fixture
passed static analysis (7 nodes, no integrity contradictions). Production npm
audit reported no known findings across 147 prod dependencies; this is not
antivirus certification. Full stdio discovery: 207 tools / 3,087,942 compact
UTF-8 schema bytes, up from 170 / 1,954,683 on 6.4.0 - transport measurements,
not billed tokens.
Adopt optional CLI/task routing, not a global MCP or a duplicate skill collection.
Reuse Reverse THIS! specialist tools and Universal Modder game recon.
Native Ghidra, GUI, runtime capture and paid inference were not exercised.

Context7 4.4.1: two tools / 5,221 bytes; production npm audit clean. Serena
2.1.0/Python 3.14: 3 advertised tools / 4,225 bytes in the agent context;
the REPL exposes the rest dynamically. RTK 1.0.0 Apache-2.0 OSS asset: verified official SHA-256, exact short status,
rewrite exit-3 protocol and unchanged four-row pinned corpus. No broad hook,
pipeline rewrite or daemon. Ponytail 5.2.0: 136 root + 31 pi-extension tests
passed in a real Windows Python/Git Bash environment, retaining local security
fixtures. Universal Modder snapshot `23902ef` (2026-10-16 refresh, 38 upstream
commits) updates fingerprints, 248 knowledge files and the guides while preserving the bundle's Windows/privacy
patches; the refresh tool re-applies every UABS patch and drops the unbounded UE3 `unpack_upk.py` fallback by rule.

The supplied screenshots are CodeBurn 0.9.27 advice, not Firecrawl. Its cap
recommendation estimates from cap differences, and its MCP-coverage explanation
does not model every host's deferred tool loading. Do not automatically apply
removal commands, 4:1 read quotas or global output clipping. The on-demand
[decision guide](../_CANONICAL-SKILLS/token-efficiency/references/codeburn/references/recommendations.md)
records all eight recommendations. No usage/billing/quality saving is certified.

## 2026-10-10 full MCP remeasurement (v8.7.40)

Every shipped or routed MCP that can start without a user credential, editor
or mod-manager instance was started at its pinned version and measured with
`TOOLS\Measure-McpSchemaCost.ps1` (initialize, then every `tools/list` page;
compact UTF-8 bytes of the advertised array). Bytes/4 is a schema estimate,
not loaded, cached or billed tokens; Claude defers MCP schemas and Codex/Hermes
filter tools, so the active surface is usually smaller.

| Server (pin) | Scope | Tools | Schema bytes | ~bytes/4 |
|---|---|---:|---:|---:|
| Headroom 0.40.0 | always-on | 3 | 1,250 | 313 |
| Context7 4.3.0 | always-on | 2 | 5,231 | 1,308 |
| GitHub MCP 2.0.2 (five toolsets) | always-on | 47 | 129,679 | 32,420 |
| codebase-memory 0.12.1 | `code-intel` profile | 17 | 20,814 | 5,204 |
| Serena 2.1.0 (`agent` context) | `code-intel` / Hermes `code` | 3 | 4,225 | 1,056 |
| Playwright MCP 0.0.83 | `web` profile | 25 | 20,286 | 5,072 |
| Chrome DevTools MCP 1.10.1 | `web` profile | 30 | 26,388 | 6,597 |
| shadcn 4.21.4 | `web` profile | 7 | 4,495 | 1,124 |
| Godot MCP 0.1.1 | `engine-godot` profile | 14 | 4,967 | 1,242 |
| Blender MCP 2.1.9 | `engine-blender` profile | 9 | 15,597 | 3,899 |
| Windows MCP 0.8.8 | opt-in `windows` | 21 | 23,545 | 5,886 |
| Firecrawl 3.29.1 | extra | 26 | 84,657 | 21,164 |
| super-mcp-router 2.8.3 | evaluated | 12 | 12,475 | 3,119 |
| Melty 1.0.0 (melty.gg, user-registered) | Melty app | 21 | 41,702 | 10,426 |

Context7, GitHub, shadcn, Blender, Windows and Firecrawl figures are the
candidate measurements recorded with release 8.7.40 (git history); the
rest were taken in this pass. Not remeasured: houseCARL 1.9.0 (needs a real
MO2/Vortex instance; historical 45 tools / 167,072 bytes), Perplexity (refuses
initialize without a key), Unity (needs an open editor). GitHub's five-toolset
surface is the largest always-on cost; it is kept because it is the only
always-on route to CI/security state, and Claude's Tool Search defers it.

## 2026-09-13 maintenance and browser CLI

**Taken:** Microsoft's [Playwright CLI](https://github.com/microsoft/playwright-cli)
0.1.19, pinned to npm integrity. Three packages installed in an isolated prefix
with lifecycle scripts disabled; npm audit reported zero dependency advisories.
On Windows, a named non-persistent headless session opened example.com,
returned `Example Domain` through a targeted evaluation, and closed successfully.
No user browser profile was attached. The package pins an alpha Playwright
build; this is limited smoke evidence, not all-site compatibility proof.
The CLI returns snapshot files instead of forcing their full content into the
conversation. It adds no MCP registration; guidance lives in the existing
tool-discovery skill. Keep native browser tools first and Playwright MCP for
hosts/workflows that benefit from its tool interface.

The same transport probe measured Playwright MCP 0.0.80 at 24 tools / 18,502
compact JSON schema bytes. The CLI has no MCP schema, but command, instruction,
result and screenshot costs remain. **No billed-token or task-quality saving
was measured.**

Compatible update checks (initialize followed by tools/list; no mutations):

| Candidate | Advertised tools | Compact schema bytes |
|---|---:|---:|
| Context7 4.1.0 | 2 | 4,864 |
| GitHub MCP 1.12.1, five configured toolsets | 45 | 124,099 |
| Chrome DevTools MCP 1.9.0, telemetry disabled | 29 | 26,018 |
| shadcn 4.21.0 | 7 | 4,495 |

Context7 also answered both documentation tools without credentials. Its
capability sweep uses a different JSON serialization (4,870 bytes); do not
compare that with compact transport bytes as a performance change.
CodeBurn 0.9.24's version probe passed and its isolated production dependency
audit reported zero advisories. Rechecked 2026-10-11 for 0.9.27: the version
probe passed and the isolated dependency audit reports zero advisories at
every severity. These checks are not malware certification.
[GitHub 1.12.1 fixes advertised OAuth scopes](https://github.com/github/github-mcp-server/releases/tag/v1.12.1);
its Windows archive matched the upstream SHA-256 before adoption.

**Held:** [houseCARL 2.0](https://github.com/Avick3110/houseCARL/releases/tag/v2.0.0)
deletes the 1.x tool and parameter API. Keep 1.9.0 pinned until its skills,
profiles and live read-only checks migrate together. RTK stays 0.47.0 with
the narrow tested rewrite policy; 0.49.0 is not benchmarked. Impeccable CLI
4.1.0 / skill 4.3.1 introduces a native engine and first-use downloads; keep
the audited 3.6.1 / 4.1.3 pair until the new engine preserves our security
patches and single-writer deployment. These are explicit compatibility holds,
not claims to be at upstream latest.

**Rechecked, not bundled:** [AgentSeal](https://github.com/getagentseal/agentseal)
now clearly declares FSL-1.1-Apache-2.0, a source-available license with delayed
Apache conversion, not current Apache-2.0 licensing for all code. Its local
guard concept remains useful, but it is not adopted as a security guarantee
or an unattended quarantine service. Native provider filtering/deferred
discovery already covers much of Super-MCP Router's purpose; no new global
proxy, memory daemon or overlapping skill collection was added.

Why a candidate was taken or left. A rejection with no recorded reason gets
re-proposed every few months, and a tool that was right to reject in August may
be right to take in December — but only if the reason is written down and can
be re-checked.

Every row below was decided against the same four gates, in this order. A tool
fails at the first one it does not clear.

1. **Native Windows.** This pack installs on Windows with Windows PowerShell
   5.1. A tool whose integration is a POSIX shell hook does not "mostly work"
   here — it degrades, usually silently.
2. **No duplication.** If something already in the pack does the job, the
   incumbent wins unless the challenger is measurably better.
3. **Standing token cost.** A CLI costs nothing until called. An MCP server's
   schemas are serialized into the prompt every single turn.
4. **Claims survive reading the source.** Landing-page numbers are marketing
   until the repository's own measurements agree with them.

---

## 2026-08-26

Six candidates. One taken.

### TAKEN — OMNI (`fajarhide/omni`), Apache-2.0

Cross-call deduplication of tool output: returns a handle instead of resending
content the agent has already seen, and drops noise (build logs, progress bars,
ANSI).

- **Windows:** ships `omni-v0.7.8-x86_64-pc-windows-msvc.zip` with
  `SHA256SUMS`, released 2026-08-25. Full host rewrite on Claude Code, Codex
  CLI and Gemini CLI; Hermes explicitly supported.
- **Duplication:** none. `rtk` filters a single command's output on its way
  past; OMNI remembers across calls. Different mechanisms, they stack.
- **Cost:** CLI plus host hook. Zero standing tokens.
- **Claims:** the landing page says "97.2% off a file read twice" and "~24%".
  The README's own corpus of **9,478 executions** says **"1.4% from the
  filters, 5.1% with the ledger."** The catalog entry records 5%, not 97%.

Added as `cli-optional`, not auto-installed. A 5% saving does not justify
rewriting every tool result on someone's machine by default.

#### Follow-up: RTK vs OMNI, measured on this repo

The entry above took both tools' claims on trust. Measured, `rtk 0.45.0` and
`omni 0.7.8` against the same git corpus in this repository:

| command | raw | rtk | | omni | | omni fidelity |
|---|---|---|---|---|---|---|
| `git log -15` | 33,816 | 4,484 | 86.7% | 33,816 | 0.0% | left alone by design |
| `git log v8.6.1..v8.6.5` | 14,250 | 1,663 | 88.3% | 14,250 | 0.0% | left alone by design |
| `git status` | 53 | 35 | 34.0% | 53 | 0.0% | left alone by design |
| `git diff v8.6.4..v8.6.5` | 33,453 | 24,977 | 25.3% | 28,228 | 15.6% | archived, retrievable |
| `git log --stat -20` | 102,301 | 5,642 | 94.5% | 50,124 | 51.0% | **truncated, not archived** |
| `git diff v8.6.1..v8.6.5` | 430,285 | 54,251 | 87.4% | 50,123 | 88.4% | **truncated, not archived** |
| **total** | **614,158** | **91,052** | **85.2%** | **176,594** | **71.2%** | |

**They are not competitors, and the earlier entry was right about that.** OMNI's
own README puts it better than the catalog did: the ledger "removes bytes
because they are already in the context, not because a pattern calls them
noise" — "the half a filter cannot do." On the axis where they *do* overlap,
filtering, RTK wins decisively.

**OMNI's headline 71.2% here is not 71.2% of saving.** Two rows exceeded a
65,536-byte cap and were cut, and the marker says so plainly:

```
[OMNI: 6730 lines omitted, full output not archived:
 430285 bytes over the 65536 byte rewind cap]
```

Above that cap the content is **gone**, not archived — which the README's
four-guarantees table ("get the original back, byte-for-byte") does not
qualify. Excluding the truncated rows, OMNI's real recoverable saving on this
corpus was **6.4%** — close to its own published git figure of 8.8% and its
5.1% aggregate. The honest reading is that OMNI's self-reported numbers are
sound and its *apparent* large wins come from truncation.

Below the cap the guarantee holds, and it is verifiable: `omni retrieve` on a
33,453-byte diff returned it byte-for-byte identical, and the handle **is** the
content's SHA-256 prefix, so retrieval is self-verifying.

RTK is lossy by design with no archive and never claims otherwise, so its 85.2%
and OMNI's 6.4% are not the same kind of number: RTK condenses and discards,
OMNI's below-cap saving is fully recoverable. Both remain `cli-optional`,
neither auto-installed, and stacking them is still the right recommendation.

*Caveat: measured through `omni exec`, which is the documented way to try one
command without installing hooks. A full host integration may distill more, and
the ledger half cannot be measured in a single session at all — it only pays as
repetition accumulates across real work.*

### REJECTED — lowfat (`zdk/lowfat`), Apache-2.0 — **gate 1, Windows**

Filters CLI output and file content before it reaches the agent. Genuinely
good idea, and its Claude Code integration is a real `PreToolUse`/`PostToolUse`
hook rather than prompt injection.

But release **v0.8.0 (2026-06-19) publishes four assets — two darwin, two
linux-gnu — and no Windows binary at all.** Native Windows means building from
source with a Rust toolchain, and the shell integration is an eval hook keyed
on `CLAUDECODE=1`. That is precisely the degradation this catalog already
documents for `rtk`'s non-Hermes hooks, where the fallback costs context to
*ask* for savings.

Worth re-checking when a `pc-windows-msvc` asset appears. Note also that its
published figures and `rtk`'s do not point the same way — lowfat reports
`git status` −91% and `git log` −93% but `git diff` **−15%**, where `rtk` was
measured on this repository at `git diff HEAD~3` 2,010,426 → 71,268 bytes
(**−97%**). If lowfat ever ships for Windows, that is a bake-off to measure,
not a swap to assume.

### REJECTED — Understand-Anything (`Egonex-AI/Understand-Anything`), MIT — **gate 2, duplication**

Turns a codebase into an interactive knowledge graph via tree-sitter plus LLM
agents.

`codebase-memory` already ships here and already answers the same questions —
symbols, call graphs, dependencies — from a structural index. Its own
documentation states that "initial analysis consumes significant tokens", which
is the opposite of what this pack optimises for, and the deliverable is a web
dashboard for a human rather than a queryable surface for an agent.

### REJECTED — Agent-Reach (`Panniantong/Agent-Reach`), MIT — **gate 1, install method**

**Superseded by the 2026-08-29 v1.5.0 re-evaluation below.** The remote-script
installer is no longer the decisive problem; its mutable meta-installer surface
and overlap are.

Unified reading and search across Twitter, Reddit, YouTube, GitHub, Bilibili
and XiaoHongShu with no API fees. The capability gap is real — nothing here
reads social platforms.

Rejected on how it installs: the documented path is handing an AI agent a URL
to an installation script and letting it execute. This pack verifies what it
ships (`MANIFEST.json`, `CHECKSUMS`, pinned versions, `SHA256SUMS` on
third-party binaries); "let the agent curl and run a script" cannot be
reconciled with that. The scraping backends are also inherently fragile — the
project's own README describes swapping `yt-dlp` for `bili-cli` after a
platform block — so it needs an owner watching it, which a bundled tool does
not get.

### DOCUMENTED, NOT BUNDLED — Lightpanda (`lightpanda-io/browser`), AGPL-3.0 — **gate 1**

A headless browser written in Zig, not Chromium-based, benchmarked at 123 MB
vs 2 GB and 5 s vs 46 s over 100 pages against headless Chrome — roughly 16×
the memory efficiency and 9× the speed. CDP-compatible, so Puppeteer and
Playwright can drive it.

Two blockers, either sufficient:

- **No native Windows support** (WSL2 required), and this pack is Windows-first.
- **AGPL-3.0**, which is a licence question for redistribution rather than a
  technical one, and not a question to answer casually.

It remains the most interesting answer to "a lighter crawler that consumes less
and gets blocked less", because it is a *backend* rather than a competitor:
`playwright-mcp` can point at a CDP endpoint. For a WSL2 user that is a
supported thing to wire up by hand. It is not a default.

### DOCUMENTED, NOT BUNDLED — llmtrim (`fkiene/llmtrim`), MPL-2.0 — **gate 4**

A local proxy that compresses requests on the way to the model API, claiming
"−31% input · −74% output · −66% round-trip cost" over 112 A/B cases.

Not rejected as bad — rejected as *not something to install on someone's
machine by default*, for two reasons:

- **It sits between the agent and the provider.** Every request, including the
  credential that authenticates it, passes through. This pack's standing rule
  is that it does not handle API keys, and routing all traffic through an
  additional local process is a change to the trust boundary, not a
  configuration tweak.
- **The −74% output figure needs explaining before it is believed.** Input
  compression is mechanical and easy to credit. Reducing what the *model emits*
  by three quarters "with no change to the answers" is a much stronger claim,
  and nothing in the README reconciles the two.

Revisit if the output figure is explained, and even then as an explicit opt-in
with the trust-boundary change stated plainly.

---

## 2026-08-27 — reverse-engineering tools

Six asked about together. **None bundled.** Not because they are bad — Ghidra
and ImHex are excellent — but because five of six are the wrong *shape* for a
pack that installs CLIs and MCP servers, and the sixth is stale.

| tool | stars | licence | last push | verdict |
|---|---|---|---|---|
| [Ghidra](https://github.com/NationalSecurityAgency/ghidra) | 72.9k | Apache-2.0 | 2026-08-25 | documented — GUI, ~1.5 GB |
| [GhidraMCP](https://github.com/LaurieWired/GhidraMCP) | 9.9k | Apache-2.0 | **2025-06-23** | **rejected — 14 months stale** |
| [GhidrAssist](https://github.com/symgraph/GhidrAssist) | 710 | MIT | 2026-05-29 | documented — wrong direction |
| [radare2](https://github.com/radareorg/radare2) | 24.7k | (LGPL, unlabelled) | 2026-08-27 | documented — best shape of the six |
| [Frida](https://github.com/frida/frida) | 21.8k | (unlabelled) | 2026-08-18 | documented — process injection |
| [ImHex](https://github.com/WerWolv/ImHex) | 54.6k | GPL-2.0 | 2026-08-26 | documented — GUI |

**GhidraMCP is the one that would have mattered**, because it is the only one
that puts an agent in the loop rather than a human. It is also the only one that
fails on maintenance: last commit and last release both **2025-06-23**, 82 open
issues, while Ghidra itself shipped through to **12.1.3** in that time. A bridge
to a fast-moving GUI application, untouched for over a year, is a liability the
pack would inherit.

**Four of the six are desktop GUIs** (Ghidra, ImHex, and GhidrAssist which runs
*inside* Ghidra). This pack's standing law is that GUI tools are user-side — it
is the same rule that forbids launching SSEEdit, xEdit or the Creation Kit. It
installs things an agent can drive from a command line.

**GhidrAssist points the wrong way.** It wires an LLM into Ghidra so Ghidra can
ask a model for explanations. This pack wires agents to tools, not tools to
models, and it would want its own endpoint and key.

**radare2 is the one with the right shape** — a scriptable CLI with real
`w64` zips, pushed the day this was written, so it costs zero standing tokens
and an agent can drive it directly. It is not bundled because of what is below,
not because of what it is.

**Frida** hooks and rewrites functions in a live process. That is legitimate for
this domain — SKSE is itself a hook framework — but auto-installing a
process-injection toolkit on someone's machine is not something a double-clicked
installer should decide.

**And for the domain this pack actually serves, the need is thin.** SKSE plugin
work overwhelmingly resolves addresses through Address Library IDs and
CommonLibSSE, which exist precisely so that individual modders do not each
re-derive offsets. Fresh reverse engineering is a real but niche need, and the
pack already carries `skse-plugin-authoring`, `skyrim-skse-commonlib` and
`win64-native-builds` for the part that is not niche.

If that changes, **radare2 first** (CLI, scriptable, cheap), and Ghidra as a
documented user-side install.

## 2026-08-27 — lean-ctx, measured

[lean-ctx](https://github.com/yvgude/lean-ctx) (Apache-2.0, Rust, 3.6k★) was
carried forward from the 2026-08-26 search as the only candidate claiming
reversible compression. Measured, it is **documented, not bundled**.

**Supply chain is the best of anything evaluated here.** The release ships
`SHA256SUMS` *plus* `SHA256SUMS.sig` and `SHA256SUMS.pem` — sigstore signing.
The Windows `x86_64-pc-windows-msvc` hash verified on download.

**Its own numbers are real, but they are a different operation than they read
as.** On `TOOLS/UABS-Common.ps1`, 67,219 bytes:

| mode | bytes | saved |
|---|---|---|
| `-m map` | 2,355 | **96.5%** |
| `-m signatures` | 2,144 | **96.8%** |
| `-m outline` | 67,217 | 0.0% |
| `-m summary` | 67,217 | 0.0% |
| default `read` | 63,905 | 4.9% |

The 96.5% is `map` mode, and map mode returns this:

```
fn pub Install-UabsKimiPlugin() @L1216-1326
fn pub Restore-UabsHermesPluginScan() @L1328-1388
```

That is a **symbol index, not a compressed file**. Useful — and it is precisely
what `codebase-memory-mcp` already provides in this pack. The headline saving
duplicates a capability that is already installed. **Gate 2.**

*Corrected 2026-08-27:* this paragraph used to say the `cbm-code-discovery-gate`
hook "forces agents to reach for" cbm first, and that the capability was
"mandatory". Reading the hook shows it does neither — its own comment says
"Despite the name this NEVER blocks a tool call - it only adds graph context",
and it exits 0 silently when the binary is absent. The hook that *instructs* is
`cbm-session-reminder`, and cbm is profile-gated here, so on most sessions it
was naming tools that were not registered. See the doctor check added in
8.6.12.

**On shell output it did nothing here.** Same pinned corpus used for rtk and
OMNI, through `lean-ctx -c`:

| command | raw | lean-ctx | saved |
|---|---|---|---|
| `git log -15` | 40,757 | 40,757 | 0.0% |
| `git status` | 53 | 53 | 0.0% |
| `git diff v8.6.4..v8.6.5` | 33,453 | 33,453 | 0.0% |
| `git diff v8.6.1..v8.6.5` | 430,285 | 430,285 | 0.0% |

**Standing cost: 78 MCP tools.** The tool knows: it ships `lean-ctx tools
minimal|standard|power` and a `tools health` report for "token-budget & rot".
A server that needs its own tool-budget triage is a poor fit for a pack whose
first principle is that MCP schemas are charged on every turn. **Gate 3.**

The binary is **102 MB** against rtk's 9 MB.

**What is genuinely novel, and worth stealing conceptually:** secret redaction
is ON by default (`.env` and API keys masked *before* the model sees them), plus
a path jail scoped to the project root and a 223-command shell allowlist.
Neither rtk nor OMNI has anything like it. Its `gain` command also labels itself
"not a benchmark", which is more honesty than most landing pages manage.

Not bundled: the headline win duplicates `codebase-memory`, the MCP surface is
78 tools, and measured compression on this corpus was zero.

## 2026-08-27 — rtk off the git corpus

Every rtk figure this pack had shipped — 87%, 88%, 25%, 0%, and the retired
97% — was a **git** command. rtk's own pitch is loudest about build output,
test runners and logs. Those had never been measured. Measured now, at
**0.46.0**, same repo, **stdout only**:

| Command | Native | rtk | Saved | Fidelity |
|---|---|---|---|---|
| `rtk err <powershell pack gate>` | 5,746 B | 567 B | **90.1%** | SUBSET |
| `rtk test <python suite, RED>` | 5,507 B | ~400 B | **93%** | FAIL line kept |
| `rtk ls -la` | 811 B | 271 B | 66.6% | rewritten |
| `rtk ls -R` (164 skills) | 25,059 B | 19,129 B | 23.7% | rewritten |
| `rtk grep -rn` | 17,588 B | 14,463 B | 17.8% | **TRUNCATED** |
| `rtk wc -l` | 5,414 B | 5,003 B | 7.6% | rewritten |
| `rtk read` (191 KB `.py`) | 191,795 B | 191,795 B | **0.0%** | IDENTICAL |
| `rtk read` (119 KB `.ps1`) | 119,226 B | 119,226 B | **0.0%** | IDENTICAL |
| `rtk proxy python -m pip list` | 4,766 B | 4,766 B | 0.0% | IDENTICAL |
| `rtk json` (5,425-row array) | 1,121,123 B | 144 B | *100%* | **TRUNCATED** |
| `rtk json` (nested object) | 34,442 B | 4,050 B | *88.2%* | **TRUNCATED** |
| `rtk find` **compound** (`-not -path`) | 4,869 B | **0 B** | — | **exit 1** |
| `rtk find` simple (`-name`) | 709 B | 565 B | 20.3% | paths stripped |

**Excluding rows that truncate rather than compress: 7.4%.** The git corpus
measures 85.2% on the same tool and the same day. rtk is a git tool that also
ships filters.

### Three things the first pass got wrong

**stderr contaminated every row.** rtk writes a 78-byte
`[rtk] /!\ No hook installed` nag to stderr on *every* invocation. Captured
combined, it inverts small rows: the `find` row measured **-486%** before
stdout was isolated. Anyone benchmarking this tool with `2>&1` is measuring the
nag.

**`rtk read` is not a 0.1% loss, it is byte-identical.** The apparent +78 bytes
was the nag. Redirected to a file, `rtk read` reproduces `cat` exactly — which
confirms the catalog's existing claim and also means it saves *nothing*.

**100% is not always a saving.** `rtk json` on `MANIFEST.json` returns 144 bytes
from 1.1 MB by printing one array element and `... +5424 more`. That is a
sample. The same trap as lean-ctx's `-m map`: a different operation wearing a
compression ratio.

### `rtk find` breaks on compound predicates

The first measurement here used `find . -name '*.ps1' -not -path './.git/*'`
and concluded rtk shell-expands the pattern. **That diagnosis was wrong.** A
simple `-name` works:

| Form | Result |
|---|---|
| `rtk find TOOLS -name '*.ps1'` | 709 B → 565 B, 24 files, **exit 0** |
| `rtk find . -name '*.ps1' -not -path './.git/*'` | **0 B, exit 1** |

```
/usr/bin/find: paths must precede expression: `INSTALL-REMOTE.ps1'
```

It is the **compound predicate** that fails, and this is upstream-known and
unfixed. `rtk-ai/rtk` has ten-plus open issues against `rtk find` alone:

| Issue | Report |
|---|---|
| #2469, #2847, #3256, #3458 | compound predicates unsupported (four near-duplicates, all open) |
| #3656 | silently hides everything `.gitignore` covers |
| #3291 | silently returns no results for hidden files, exit 0 |
| #2589 | stops working after `git init` |
| **#3410** | **the `find` rewrite is unconditional, so `find … -delete` / `-exec` is captured and refused — silently does nothing and breaks `&&` chains** |

#3410 is the serious one and it is *their* report, not measured here — this
pack does not run `-delete` to find out. Four duplicate reports of the same
limitation sitting open also says something about triage.

Separately, `rtk find` **reformats paths**. Single-directory mode strips the
prefix (`Build-Release.ps1`, not `TOOLS/Build-Release.ps1`); across directories
it regroups under a `10F 2D:` header. Real saving, small, but the output is not
a path list you can pipe into anything.

### Correction: rtk does not always discard

This pack shipped, in both the README and the catalog, that rtk keeps
**"no archive and no retrieval"**. That was measured on `git` and generalised.
Verified per subcommand by watching `%LOCALAPPDATA%\rtk\tee`:

| Subcommand | Tee written? |
|---|---|
| `rtk test` | **yes — complete** (all 96 result lines, 5,409 B) |
| `rtk grep` | partial (6,482 of 17,588 B) **but prints the retrieval command** |
| `rtk git`, `rtk ls`, `rtk read`, `rtk json`, `rtk wc` | no |

`rtk grep` cuts each file at 25 hits and appends
`+28 more in <file> [see remaining: tail -n +26 "<tee path>"]` — the truncation
is recoverable, not lost, which is closer to OMNI's handle model than to
discarding.

### What the filters actually drop

The `-g` hook applies these to commands you did not opt into, so it matters
what each one removes beyond bytes:

| Filter | Silently gone |
|---|---|
| `rtk ls -la` | **timestamps and owner**, and sizes rounded (`36.6K` for 37,481 B) — the two usual reasons to pass `-la` |
| `rtk grep` | middle path segments (`TOOLS/.../hooks/pre_tool_hook.py`) |
| `rtk find` | directory prefixes, stripped or regrouped |

In each case the saving is real and the output has stopped being a value you can
pipe into anything else.

So the blanket claim was false for the one subcommand where an archive matters
most — a test runner, where you filter to the failure and may then want the
full log. `rtk test` prints the path to it. Both documents now say this.

### Narrow hook retired (2026-12-29)

The bundle's own `rtk_safe_hook.py`, adopted below, is gone in 9.13.0. Replaying
38,301 recorded shell commands from daily use found none it could rewrite: agents
write `cd x && git status` or add a pipe, and the hook rightly left those alone.
Every command still paid for the check. RTK stays installed as a command, and the
short routing rule stays in the instructions. Harness:
`test_rtk_is_a_command_and_never_a_rewrite_hook`.

### Broad hook rejected; narrow hook adopted (re-probed 2026-09-02, superseded above)

The 2026-08-27 verdict rejected RTK's whole hook. That was too binary. Re-probing
0.47.0 preserved a small safe subset and also showed that upstream's rewrite
table remains broad:

| Typed | Upstream rewrite | Bundle policy |
|---|---|---|
| exact standalone `git status` / `--short` / `-s` | `rtk git status ...` | automatic; a five-state fixture was line-identical 5/5 |
| standalone `pytest`, `cargo test`, `go test` | matching RTK test filter | automatic only for human-facing output |
| `git diff`, `git show`, `git log` | RTK summary | raw; a large diff retained 341 of 5,856 changed lines |
| `git add`, `git commit`, `git push` | **rewritten despite mutation** | raw |
| compound `find` | broken `rtk find` | raw |
| `cat`, `grep`, `curl`, `gh` | rewritten | raw: zero-gain, lossy, or exact-body surfaces |
| JSON/JUnit/report output, pipes, redirects | varies | raw |

The binary is therefore a default component, but the broad upstream hook and
Hermes `rtk-rewrite` plugin remain off. `rtk_safe_hook.py` owns the allowlist,
fails open, and is installed as PreToolUse only for Claude, Grok and Hermes.
Codex and Kimi receive the same narrow instruction without pretending they have
a trusted command-mutation hook. Its self-test pins every unsafe category above,
and a version guard leaves a newer RTK raw until its rewrite table is re-measured.

The pinned Git corpus was re-run for 0.47.0: `git log v8.6.1..v8.6.5`
measured 14,250 -> 1,658 bytes; the large diff 430,285 -> 55,870; the small
diff 33,453 -> 26,820; and `git log --stat -20 v8.6.5` remained byte-identical
at 102,301 bytes. The explicit `v8.6.5` fixes the last moving row in the old
table. Byte savings are not fidelity: the large diff omitted 5,515 changed
lines, so broad diff routing remains rejected.

Harnesses: `test_rtk_is_documented_as_a_git_tool_not_a_general_filter` keeps the
measurement caveats.


## 2026-08-29 — image-to-3D, UI craft, and capability discovery

Eight recommendations were checked at immutable releases where upstream had
one. Three add distinct capability without another always-on MCP schema.

### TAKEN — img2threejs v1.5.1 (`img2threejs/img2threejs`), Apache-2.0

A deterministic, code-only image-to-procedural-Three.js reconstruction
pipeline. It adds something the existing Blender and image-generation tools do
not: an agent can turn one reference image into an inspectable staged model,
with evidence and correction gates instead of claiming hidden geometry is
known.

The exact v1.5.1 commit is vendored. On Windows with UTF-8 forced, upstream's
1,083-test run had no assertion failures; three fixture-setup errors were all
`WinError 1314` because an unprivileged Windows process could not create test
symlinks, and 38 tests were skipped. Its forge is Python 3.10+ stdlib. UABS adds
only a path-contained UTF-8 Python resolver and keeps one canonical skill
writer.

### TAKEN — Impeccable skill 4.1.3 + CLI 3.6.1 (`pbakaus/impeccable`), Apache-2.0

The official skill adds a broad UI-design router; the CLI makes part of that
quality floor executable. The published universal skill archive is bound to
SHA-256 `fdcb41a24ddfb613786e3141bc7bb8466a406ffbd437a2e302f4ca70181bed9f`.
The bundle pins the published npm 3.6.1 package and its registry integrity.
Skill 4.1.3 adds executable visual contracts, framework-churn hardening, and
quieter deterministic detection. UABS keeps the license and removes upstream's
self-writer and generated hook cache before it enters `_CANONICAL-SKILLS`.

Optional Puppeteer is omitted because Playwright already owns browser rendering.
Upstream self-update and provider-directory pinning are removed so generated
provider trees still have one writer. No MCP, daemon, account, key, or standing
schema cost is added.

### TAKEN — safe skill discovery (`vercel-labs/skills` CLI 1.5.23), MIT

The CLI already searches the public skills catalog across the providers this
pack supports. Bundling another marketplace or auto-installer would create a
second writer, so UABS exposes only pinned `find`, disables telemetry/audit
calls, and requires immutable provenance, license, script, credential, write,
hook, and overlap review before anything enters `_CANONICAL-SKILLS`. The shipped
wrapper completed a live multi-word search on Windows.

### REJECTED — Agent-Reach v1.5.0 (`Panniantong/Agent-Reach`), MIT — **gate 2**

Re-tested because v1.5.0 is materially safer than the old remote-script-only
release: 154 tests passed and 8 skipped in an isolated `uv` environment. It is
still a mutable meta-installer over many third-party CLIs and cookie/auth flows;
even `doctor` installed its skill into the isolated home. Its useful surfaces
overlap Playwright, Firecrawl, the official GitHub MCP, and native web tools.
That breadth belongs in a user-owned specialist install, not the bundle core.

### REJECTED — taste-skill (`Leonxlnx/taste-skill`), MIT — **gate 2**

Fourteen prompt-heavy style skills, no immutable release, and direct overlap
with the official frontend-design skill and the more complete Impeccable router.
Adding it would spend index entries to provide a third writer for the same
judgment.

### REJECTED — OmniRoute (`diegosouzapw/OmniRoute`), MIT — **gate 2**

A full model/provider gateway with a large MCP surface and account/credential
routing. It duplicates the providers' own routing and changes the trust
boundary. Super-MCP Router remains the measured schema-on-demand experiment;
OmniRoute does not solve that narrower problem more cheaply.

### ALREADY COVERED — Playwright MCP and Anthropic official plugins

Playwright MCP is already pinned at 0.0.80 behind the `web` profile, alongside
Chrome DevTools rather than duplicated. The profile no longer turns on for
every backend-only `package.json`; it requires a frontend marker or dependency.
Its real initialize/tools-list surface is 24 tools, 18,502 schema bytes
(~4,626 tokens per enabled turn). shadcn 4.20.1 adds 7 tools / 4,495 bytes
(~1,124 tokens) only when the same project profile finds `components.json`.
Anthropic's official marketplace is already registered selectively. Enabling
the whole marketplace would reintroduce provider-specific duplicates, keyed
MCPs, and skills already carried by the canonical tree.

## 2026-09-03 — OpenMontage, Graft, and code graph routing

### EXTERNAL, NOT BUNDLED — OpenMontage (`calesthio/OpenMontage`), AGPL-3.0

This is a real new capability: an end-to-end agentic video-production project,
not another browser or memory wrapper. The evaluated tree at
`cd9f3c1f03368be87b140af494914b8ee4e3c7a4` completed **1,829 tests**, with 11
skipped and 3 expected failures, on an isolated Python 3.13 environment. It
supports free local/archive/stock-media paths as well as optional paid providers.

It is not a bundle component. The tree carries 138 `SKILL.md` files and 1,057
skill markdown files, its Python dependencies are lower bounds without a lock,
and its Windows quick start assumes a `py` launcher. Fanout would swamp every
provider's skill index and make OpenMontage's project contract compete with the
bundle's own. Use it as a separate specialist project today. Reconsider an
optional pinned installer when upstream publishes a reproducible dependency
set; never copy its whole skill tree into `_CANONICAL-SKILLS`.

### WATCH — Graft (`trailhq/Graft`), MIT

The source tree at `05760b07abc0e427f5af8ad378889ee402c5afc6`
advertises 0.17.0, while the npm registry still publishes 0.16.0. Its locked
source install audited at zero vulnerabilities and ran **1,214 passing tests**
with 6 skipped. Building its own graph covered 265 source files, 2,038 nodes,
6,082 edges and 265 cards in 5.1 seconds; `graft check` passed.

Its MCP is impressively small: 6 tools, 3,363 schema bytes, about 841 tokens per
enabled turn. That does not make it a free replacement. The first natural-
language query for its own agent/provider integration returned no result without
the deep semantic layer; deep mode needs a separately configured model/provider.
`graft init` also writes provider hooks, skills and MCP config, while anonymous
telemetry is on unless `DO_NOT_TRACK=1`. Those are second writers for surfaces
UABS already owns, and the structural graph duplicates codebase-memory.

Do not ship it yet. Re-test after 0.17.0 is published and only adopt a
bundle-owned, telemetry-off, no-`init` wrapper if its query reliability beats
codebase-memory on the same corpus. The schema size alone is not that proof.

### TAKEN — scoped codebase-memory for Hermes

The installed codebase-memory-mcp 0.12.1 now exposes 17 tools, including
`get_file_outline` and `compare_graphs`: 20,814 schema bytes, about **5,204
tokens per enabled turn**. Registering it globally on every provider would spend that budget in
unrelated chats. Claude and Grok therefore keep the project-scoped `code-intel`
profile; Codex and Kimi remain unregistered by default because they have no
project-path MCP scope. Hermes now gets a native `code` profile, selected with
`hermes -p code`, so its graph tools do not leak into the default profile.
`auto_index=false`, `auto_watch=false` and `watcher_enabled=false` remain mandatory.
The 9749 dashboard is optional and served by `TOOLS/Start-CodebaseMemory-UI.ps1`.

## 2026-11-17 - Haiku search delegation ("The Bloodhound")

Asked for: "The Bloodhound - Haiku Search Router", a Claude mod that hands small
search tasks to Haiku. Not found: no install on this PC, no repository, release
or listing in two web searches; the only "Bloodhound" hit is a draft nickname in
a different project's issue tracker for a mod that *reports* savings. An unseen
mod cannot clear the source/licence/installer gates, so nothing third-party is
bundled.

### TAKEN - native agent team (Opus / Sonnet / Haiku)

The idea needs no mod. Claude Code's sub-agents docs (checked 2026-11-17): the
built-in Explore runs on the Opus model the `opus` alias resolves to, and "a user
or project subagent named `Explore` overrides the built-in and keeps its own
`model` field". The bundle ships `BUNDLED-TOOLS/claude-agents/` and installs it
to `~/.claude/agents/`: the cheapest model that holds quality for each job,
with the strongest model (Opus 5.6) on planning and builds.

2026-12-21: Opus 5.6 and Sonnet 5.6 released. Claude Code 2.1.354 puts them on
the `opus` / `sonnet` aliases (verified with `/model` on 2.1.354; the previous
CLI rejected the new ids as unrecognized). Artificial Analysis leaderboard
(read 2026-12-21): Opus 5.6 intelligence index 65 at $4/$20 and $11.37 per
task; Sonnet 5.6 59 at $2/$10 and $7.82; Fable 5.2 62 at $8/$40 and $32.63.
Opus 5.6 beats Fable 5.2 for less than half the list price, so Fable is
retired from the routing: the planner moved from fable to opus, and Sonnet is
the daily main model with Opus as the top tier and the advisor.

| Agent | Model / effort | Tools | Job | Why this model |
|---|---|---|---|---|
| `planner` | opus / high | read, web, Write/Edit for PLAN.md and DECISIONS.md | decisions, architecture, work breakdown | the strongest model spent once on the decision; skipped when the session is already Opus, and planned inline if it cannot start |
| `implementer` | opus / high | all | builds for a Sonnet session: features, fixes, refactors, creative work | quality-critical; Sonnet is not trusted with big tasks. An Opus session builds inline instead |
| `worker` | sonnet / medium | all | small mechanical edits with an exact spec | no judgment needed; anything ambiguous goes back to Opus |
| `verifier` | sonnet / high | read + Bash/PowerShell | independent gate on the real diff and build | checking is cheaper than building; it never edits source |
| `researcher` | sonnet / medium | read + web | one sourced answer | synthesis from sources is where Haiku drops nuance |
| `Explore` | haiku / medium, no CLAUDE.md | Read, Grep, Glob | where is X | locating is pattern matching; the built-in Explore also skips CLAUDE.md (seen in the 2.1.309 binary) |
| `runner` | haiku / low, no CLAUDE.md | read + Bash/PowerShell | run commands, return verdict + key lines | keeps build logs out of the main context; its no-write rule is instructed, not enforced |

- Quality: creative, design and hard work never route below Opus. Sonnet
  writes only small specified edits, and the verifier gates every non-trivial
  write. Explore reports `path:line` evidence and "not found" with where it
  looked, so a weak search is visible, not silent.
- Routing lives in one Claude-only block (`BUNDLED-TOOLS/claude-team/AGENT-TEAM.md`,
  between `agent-team` markers in CLAUDE.md), replaced in place on every install.
  It is not in the shared preamble or the profile, which reach every provider.
- Names are bundle-owned: a same-named file (for example an Explore pinned to
  Opus) is backed up once and replaced, because the wrong model on the recon
  tier is the overspend this fixes.
- Not taken: `CLAUDE_CODE_SUBAGENT_MODEL(_FORCE)` - it moves every subagent,
  including implementers, to the cheaper model. A prompt-classifying router
  hook or proxy - it changes the main model per request, which this pack
  leaves to the operator (ADR-0007).
- Cost model: a subagent moves tokens to a cheaper context; it does not delete
  them. A one-grep lookup is cheaper inline; the win is broad sweeps that would
  otherwise read many files into the main context.
- Delegate down, never sideways (2026-11-26). Session logs on the maintainer
  machine showed Opus main sessions handing every build to the Opus
  `implementer` (up to 26 spawns in one session), because the routing called it
  "the default builder". Claude Code's docs say a non-fork subagent starts with
  a fresh context and its own cache and counts toward the same usage limits
  (code.claude.com/docs/en/sub-agents, /costs, /prompt-caching, read
  2026-11-26), and Anthropic's multi-agent write-up puts agents at ~4x and
  multi-agent systems at ~15x chat tokens, poor for tightly coupled coding work
  (anthropic.com/engineering/multi-agent-research-system, 2025-06-13). A
  same-model spawn buys only context isolation. The routing now makes the main
  session do its own tier's work inline (today Opus plans and builds), allows a
  same-tier spawn only for 2+ packages that share no files, names the
  inheriting agent types (`general-purpose`, `claude`, `Plan`, forks) as never
  for fan-out, and binds per-task dispatch skills to the same rule. The
  implementer description no longer advertises itself as the default, and the
  doctor flags a CLAUDE.md routing block older than the bundle's.
- Lower-tier guardrail (2026-12-21). With Opus the top tier and Sonnet the
  daily chat, the routing reserves features, bug hunts, design, debugging,
  creative and adult drafting, and likeness/reference matching for Opus
  (inline, else implementer). The PreToolUse hook on `Agent`/`Task` reads the
  spawn brief and warns (never blocks) when a `worker`, `researcher`,
  `Explore` or `runner` brief carries that work (`verifier` gates anything).
  `agent_spawn_audit.py` reports the same handoffs from session logs
  (`opus->worker(feature)`), beside same-tier and untiered spawns, and the
  doctor lists them without failing.
- Explore effort low -> medium (2026-11-26): the effort docs say a model "is
  more likely to skip a search, stop early, or skip a check at `low`" in long
  agent prompts (platform.claude.com/docs/en/build-with-claude/effort, read
  2026-11-26). Searching is Explore's whole job and Haiku is the cheapest tier,
  so medium costs little. `runner` stays low: it runs the exact commands it is
  given.
- Team checked against Anthropic's own measurements (2026-11-26;
  platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence,
  which labels them internal and directional; code.claude.com/docs/en/advisor
  and /model-config). What they support:
  - Builder on Opus, not Sonnet: on the internal agentic-coding set Sonnet at
    high scored about ten points under Opus at high, and Opus at low matched
    Sonnet at high on SWE-bench Pro. `worker` stays limited to exact edits.
  - Inline first: delegation won only for routine long-tail work and work
    larger than one context; for a single dependent chain the orchestrator
    alone at lower effort won every measured case. So a top-tier session
    (Fable then; Opus 5.6 now) hands `implementer` only self-contained packages.
  - Sonnet, not Haiku, where judgment is needed: with an Opus orchestrator,
    Sonnet subagents kept the defect-search score while Haiku subagents lost
    about fifteen points. Haiku stays on locating and command runs.
  - Orchestrator: Fable orchestrating cost about 19% more than Opus
    orchestrating for no measurable gain on that set; Fable alone scored higher
    than Opus alone at a multiple of the cost. The main model is the operator's
    choice and the bundle does not set it.
  - Advisor: it must rank at or above the main model, so a Fable session can
    only be advised by Fable and an Opus advisor is not applied to it. Each
    call re-reads the whole conversation uncached. Opus at high with a Fable
    advisor gained under two points for about twice the cost, and cheaper
    executors often never consulted it. The routing says: decision points only.
    With Opus 5.6 the top tier, the pairing is a Sonnet 5.6 main with an Opus
    5.6 advisor; the advisor tool itself is deprecated and turns off
    2027-01-05 on subscriptions (`CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR=1`
    keeps it, v2.1.353+), and the docs now recommend one strong model.
  - Not measured anywhere found: a weaker against a stronger reviewer, and a
    Fable orchestrator with Opus builders on coding work. `verifier` on Sonnet
    is a judgment call, backed by real gate output rather than model opinion.
  - Aliases (`fable`, `opus`, `sonnet`, `haiku`) follow the provider's
    recommended release and update over time; no agent file pins a version
    (verified 2026-12-21 on Claude Code 2.1.354: `opus` and `best` resolve to
    Opus 5.6, `sonnet` to Sonnet 5.6, `haiku` to Haiku 5.5).
    What happens when a plan cannot use a named model and no fallback chain is
    configured is not documented.
- Opt out: `-SkipClaudeAgents` removes the stamped copies.

Ponytail stays where it is: its strict modes shorten code, but measured runs
cut creative output, so automatic mode stays conservative and prose is never
compressed.

## How to add a row

Run the candidate through the four gates in order and write down where it
stopped. If it clears all four, measure it before writing a number in
`CATALOG.json` — `TOOLS/measure_mcp_capability.py` for MCP servers, and for a
CLI filter, a real before/after on this repository the way `rtk`'s entry
records it. Upstream numbers are a reason to test, never a substitute for
testing.

### Impeccable CLI 4.1.0 / skill 4.3.1 - hold re-audited 2026-09-18

The catalog `compatibility_hold` from 2026-09-13 was validated against the real upstream
payload instead of the release notes.

**What 4.1.0 is.** The npm package is a 17,840-byte stub (six files). The shim resolves, in
order: `$IMPECCABLE_BIN`, the pinned platform package `@impeccable/cli-<os>-<arch>` (published
for win32/darwin/linux, win32-x64 = 14.7 MB unpacked, integrity-checked by npm), a version-pinned
cache (`~/.impeccable/bin/<version>/`), then a download from `engine-v<version>` release assets
with a fail-closed `.sha256` sidecar check. Engine version travels as the pinned
`optionalDependencies` (0.1.5). `engines.node >= 22.18`. The skill side (4.3.1, 56 files) is
plain files and carries no detector; its launchers are read-only resolvers, so the bundle stays
the single writer of provider skill trees - except that the engine's own `install`, `link`,
`update` and `check` commands can write skill trees, so the bundle must never invoke them.

**Why the hold stays.** The pack's 3.6.1 payload carries a 2026-09-02 security patch that keeps
bodies of browser-valid malformed close tags (`</script \t bogus>`, `</style bogus>`) out of text
analysis. Run against the real 0.1.5 engine, the same fixtures leak:

| fixture | engine 0.1.5 | vendored 3.6.1 (patched) |
|---|---|---|
| well-formed `<script>` bait | 0 findings | 0 findings |
| `</script \t bogus>` bait | **1 finding (leak)** | 0 findings |
| `</style bogus>` bait | **1 finding (leak)** | 0 findings |
| control: visible buzzword text | 1 finding | 1 finding |

The engine is a compiled binary, so the patch cannot follow. Adopting 4.x means deleting the
audited implementation, shipping an engine that reintroduces the defect, and adding a first-use
download surface. Not better on the axis that matters - re-audit when upstream closes the
fixture. Rerun any time with `python TOOLS/audit-impeccable-engine.py <impeccable-binary>`.

### Impeccable CLI 4.5.2 / engine 0.1.14 - hold re-audited 2026-10-11

Upstream moved to skill-v4.5.2 / cli-v4.5.2 (engine 0.1.14 in `optionalDependencies`, same
stub-plus-platform-package layout). Audited against the real binary from
`@impeccable/cli-windows-x64@0.1.14`, installed to a scratch prefix from the npm registry:

| fixture | engine 0.1.14 | vendored 3.6.1 (patched) |
|---|---|---|
| well-formed `<script>` bait | 0 findings | 0 findings |
| `</script \t bogus>` bait | **1 finding (leak)** | 0 findings |
| `</style bogus>` bait | **1 finding (leak)** | 0 findings |
| control: visible buzzword text | 1 finding | 1 finding |

The defect is unchanged across 0.1.5 → 0.1.14, so the hold stays and the audited CLI 3.6.1 /
skill 4.1.3 pin (plus the reviewed local skill overrides) remains the shipped pair.
`TESTS/impeccable-security-regressions.mjs` still passes on the vendored CLI.

## CLI-Anything / cli-hub — reviewed 2026-11-05

Local check: `cli-hub --version` -> **0.4.1**; `--help` lists `can`, `info`,
`install`, `launch`, `list`, `matrix`, `previews`, `search`, `uninstall`,
`update`; `list` shows real per-app harnesses (blender, freecad, comfyui, ...).
Provenance: HKUDS, Apache-2.0, documented companion since 0.4.0.

Decision: **detected, not vendored**. The bundle does not ship the repository,
the hub, or its meta-skill, and does not install a harness during setup. The
agent may use `cli-hub can "<task>"` to find a harness, then adopts one pinned
harness after a real smoke test on the installed application. Native API/CLI
still wins when it covers the operation; MCP still wins for live editor state.
No global registration is added.

## jsonschema (general JSON Schema validator)

Source: https://github.com/python-jsonschema/jsonschema - MIT, 4.26.0 installed into the shared user runtime on 2026-11-06. Purpose: validate SPDX SBOMs, MCP
manifests, catalogs and generated configs against their real schemas instead of
by eye. Adopted from the Skyrim Forge handoff: the validator is general tooling,
so it belongs in the shared runtime while schemas stay project data. Callers use
`python -m jsonschema -i <doc> <schema>` or import it; nothing is vendored.

## 2026-11-13 — upstream refresh and eleven supplied repositories

Every pinned component was compared with its latest upstream release
(`TOOLS/audit_catalog_versions.py`, `TOOLS/check_upstream_drift.py`). A newer
release was adopted only after its own evidence: release notes read, npm/PyPI
metadata checked for install scripts and licence changes, the MCP tool surface
diffed old pin against new (`TOOLS/mcp_handshake.py`), and a live call where a
host application is needed.

### TAKEN — updates that passed

| Component | From -> to | Evidence |
|---|---|---|
| Context7 | 4.5.0 -> 4.7.0 | same 2 tools, 5,221 schema bytes; keyless sweep unchanged (resolve-library-id keyless, query-docs needs a key) |
| Chrome DevTools MCP | 1.12.0 -> 1.13.0 | +1 tool (`set_logpoints`), 29,661 -> 32,302 bytes; fixes only otherwise |
| Playwright MCP | 0.0.83 -> 0.0.85 | same 25 tools, 20,286 -> 21,177 bytes |
| shadcn MCP | 4.22.1 -> 4.23.0 | same 7 tools, 4,495 -> 4,327 bytes |
| Firecrawl MCP | 3.34.1 -> 3.40.0 | 28 tools, 96,715 bytes; keyless sweep now finds no keyless tool (still not registered without a key) |
| Windows MCP | 0.8.8 -> 0.8.9 | same 21 tools, descriptions grew 23,545 -> 27,432 bytes (desktop gate policies) |
| Headroom | 0.41.0 -> 0.44.0 | wheel matches GitHub and PyPI SHA-256; same 3 tools and 1,250 bytes after the MCP SDK 2.x port; compress/retrieve/stats identical on one 8,006-token input |
| rtk | 1.1.0 -> 1.2.0 | asset matches checksums.txt; `TESTS/test_rtk_candidate.py` status fixture line-identical, corpus bytes equal to 1.1.0; same `rtk rewrite` answers for every command the safe hook allows |
| CodeBurn | 0.9.27 -> 0.9.28 | no install scripts; CLI only, run with `--ignore-scripts` |
| Super-MCP router | 2.9.2 -> 2.9.3 | same 12 meta-tools, 12,588 bytes; still not installed by the bundle |
| Playwright CLI | 0.1.22 -> 0.1.24 | open/eval/close pass with `--browser=msedge`; the old hold was a missing Chrome, not a CLI fault |
| comfy-cli | 1.23.0 -> 1.26.0 | same commands plus `workflow check`; the old `--python 3.13` instruction failed on machines without 3.13 and now uses the shared runtime |
| REA | 6.8.0 -> 6.9.0 | installed through reverse-this; `rea doctor` accepts Ghidra 12.2 with JDK 25, so the standing 6.8.0/Ghidra 12.2 warning is gone |
| Blender MCP | 2.2.4 -> 2.2.9 | +1 tool (10, 18,751 bytes in safe mode); live in Blender 5.3 against its add-on 2.0 and against the older add-on 1.8 |
| Unity MCP (IvanMurzak) | 0.91.0 -> 1.11.1 | live in a throwaway Unity 6000.6.8f1 project; see below |
| MCP for Unity (CoplayDev, Hermes backend) | 10.2.0 -> 10.3.0 | +1 tool (48); its Unity package compiles on 6000.6.8f1 and carries the 6000.6 `InstanceIDToObjectCompat` fix |
| houseCARL | 2.1.1 -> 2.1.2 | follows the Skyrim Forge pin; zip SHA-256 matches; 31 tools, 169,573 bytes |
| Universal Modder source | c1dff21 -> 3c4ac6c | re-vendored by `TOOLS/refresh_universal_modder.py` (20 patches re-applied); new code reads and writes local files only; wheel byte-identical twice; upstream suite 227 passed |
| awesome-gamedev-agent-skills | 19d93f9 -> c6ca6c4 | 66 commits, two new skills; new skill scripts are standard-library checkers |
| mattpocock/skills | 4ae2317 -> 5863806 | two commits, both in an in-progress skill the bundle does not install |
| mattpocock/skills | 5863806 -> f72828b | head-to-head evaluation 2026-12-05: tdd, diagnosing-bugs, research, prototype, code-review, grilling and improve-codebase-architecture adopted into the curated pocock subset (namespaced, on request; canonical bundle copies stay the defaults); seven of those later integrated into canonical bundle skills in 8.56.9 and removed from the pack list to avoid duplicate owners; handoff, implement, implement-spec and wayfinder skipped - the bundle's machine-checked planning/resume substrate owns those jobs |

**Unity MCP 1.x needs a different entry.** The plugin now gives each project a
port derived from its path and stores it in
`UserSettings/AI-Game-Developer-Config.json`. Started with only
`client-transport=stdio` (the 0.91 entry), the server advertised **0** tools; with
`port`, `plugin-timeout` and `authorization=none` it advertised **13** tools
(38,627 bytes). A new 1.x project also defaults to connection **Cloud**, where the
editor talks to the vendor's relay. The `engine-unity` profile now reads
`{unity_port}` and `{unity_timeout_ms}` from that file and is written only when
the project is set to Custom and stdio (`Window > AI Game Dev`).

### HELD — re-checked, not adopted

- **Impeccable CLI 4.9.0 / engine 0.1.23**: `TOOLS/audit-impeccable-engine.py`
  still finds the malformed `</script ...>` and `</style ...>` bodies leaking into
  text analysis. CLI 3.6.1 / skill 4.1.3 stay.
- **OMNI**: renamed Contexere at 0.8.0 upstream; not installed by the bundle, so
  the measured 0.7.8 numbers stay. The catalog now points at the new repository.

### Supplied repositories

| Folder | Decision | Why |
|---|---|---|
| `CLI-Anything-main` | already documented | cli-hub 0.4.1 is still current; detected, not vendored (see the 2026-11-05 entry) |
| `rea-main` | covered | source of the REA 6.9.0 now installed through reverse-this |
| `OBS-MCP-main` | WATCH, not bundled | Rust rewrite (`Tom-R-Main/OBS-MCP`, 1.1.1) with no published Windows build (cargo or MCPB only), a 165-tool production profile and a four-star single-maintainer repository; npm `obs-mcp` 1.1.0 is an older, different project. OBS Studio is installed here, so it is worth re-checking when a signed Windows release exists. Showcase capture keeps FFmpeg |
| `awesome-opus5-5-videos-main` | reference, not integrated | a gallery of 703 prompts for animations written as code (MIT); no tool to wire |
| `awesome-gamedev-agent-skills-main` | recommended pack | pin moved to c6ca6c4 (above); still discovered, never loaded by default |
| `blender` | redundant, removed | a portable Blender 5.2.3 downloaded while the Steam Blender was not on PATH; `blender` resolves to Steam 5.3, so the copy was deleted in the 2026-11-13 cleanup |
| `Unity-MCP-2` | covered | IvanMurzak Unity-MCP source, refreshed to the adopted 1.11.1 |
| `Unity-MCP-1` | covered | CoplayDev MCP for Unity source; Hermes' backend moved to 10.3.0 |
| `zIDK` | already documented | Nx 24.0.6, Turborepo 2.11.11, Vite 8.3.8, webpack 5.112.2 sources, all current; `tool-discovery/references/build-tools.md` covers them and pins none |
| `CLibDT (Windows)` | owned by Skyrim Forge | ClibDT 6.0.0, a GPL-3.0 Skyrim mod development toolkit; Forge's discovery owns it (`docs/COMPANION-ARCHITECTURE.md`) |
| `context-mode-main` | DOCUMENTED, NOT BUNDLED | 2.1.10, Elastic License 2.0. Its install adds a `PreToolUse` hook to each agent that denies large reads and web fetches and sends them to its own sandbox, which overlaps Headroom and the narrow rtk hook and conflicts with the bundle's single-writer hook policy. Use it per agent if wanted; the bundle does not register it |

### Later the same day

| Folder or tool | Decision | Why |
|---|---|---|
| `teardown` | owned by AssetForge | MIT Claude skill that builds interactive machine simulators and films them; AssetForge 0.7 runs it through its `teardown-build` and `teardown-film` recipes. Checkout at upstream head `a91262a` |
| `blender-skills` | owned by AssetForge | `EL4CTEO/blender-skills` v2.1.1 (`164b01d`) adopted by AssetForge 0.26.1 after 146/146 upstream headless tests and AssetForge's real-Blender runner tests on Blender 5.3.1 (first adopted at v1.3.1 by AssetForge 0.7.1). An external checkout AssetForge detects and routes, never vendored and never installed as agent skills by this pack |
| `img2threejs` | owned by AssetForge | v2.0.1 (`0c0c49b`), upstream head; the bundle's `img2threejs` skill is a pointer to it |
| reverse-api-engineer | owned by Reverse THIS! | 0.15.0 adopted by Reverse THIS! 1.17.0 with the upstream agent skill for the same tag; new configs default to the user's Chrome (no HAR), Claude runs no longer load Claude Code settings |
| Claude `skillOverrides` / Hermes `skills.disabled` | TAKEN | host listing controls behind `TOOLS/skill_scope.py` (ADR-0009): Claude's listing on this machine drops from ~42,700 to ~21,900 description characters per request |

## 2026-11-15 freshness check

`python TOOLS/audit_catalog_versions.py`: 22 current, 3 held (Impeccable CLI and skill on the recorded malformed-tag leak, OMNI/Contexere evaluation-only), 2 behind. `python TOOLS/check_upstream_drift.py`: only the optional Addy pack moved (opt-in, installed on request).

| Tool | Pinned | Upstream | Decision |
|---|---|---|---|
| Blender MCP | 2.2.9 | 2.3.0 (PyPI, 2026-11-15 13:56 UTC) | not adopted yet: released the same day; adoption is a safe-mode tools-list measurement plus a live Blender call, as for 2.2.9. Opt-in editor profile |
| Unity MCP (IvanMurzak) | 1.11.1 | 1.11.3 (2026-11-14) | not adopted yet: 1.11.3 is docs only; 1.11.2 adds multi-statement RQL and requires Node.js 22.14+. Adoption is a live editor check, as for 1.11.1. Opt-in project profile |

The catalog's Unity `install_command` still named `unity-mcp-cli@0.91.0` after the 1.11.1 adoption; it now matches the profile (`unity-mcp-cli@1.11.1 ... --plugin-version 1.11.1`).

## Refreshing a pin

`python TOOLS/audit_catalog_versions.py --verify [id ...]` judges the newest release of each stale pin without installing anything machine-wide; add `--apply` to write the ones that pass, `--json` for one machine-readable document (exit 0 nothing stale, 1 stale pins remain, 2 error). The weekly `Catalog pins` workflow runs the report and keeps one issue, "Catalog pins behind upstream", current.

PASS means every check held: the release is at least `--min-age-days` old (default 3); the registry shows integrity or sha256 digests, the same maintainers, author or release publisher, the same licence, no new install script, and nothing deprecated, yanked, draft or prerelease; the jump is patch or minor (a major needs `--allow-major <id>`); an offline asset was downloaded to a temp folder, hashed and matched upstream's digest; and an MCP server, started old and new from one temp folder without keys, removed or renamed no tool. A server that cannot start without a key or a running app is recorded as "handshake not possible" and may pass only on a patch or minor jump. A registry that cannot be reached is unknown, never PASS. `--apply` writes `version` and every launch spec that carries it, swaps the offline asset and its manifest row, and appends one dated line to the row's `evaluation`; a HOLD gets a dated line with its reason. Rows owned by another project (`owner`) and rows with a recorded hold are reported and never changed.

What stays manual: commit-pinned content (Universal Modder source and the recommended skill packs) is read through the GitHub compare API and refreshed with `TOOLS/refresh_universal_modder.py` or by editing the pack pin, only when the change adds no script or installer and no agent-facing instruction beyond the skill's purpose; behaviour checks a handshake cannot see (rtk's `TESTS/test_rtk_candidate.py`, a live editor call for Blender or Unity, browser runs for Playwright CLI); and the other files that name a version, which `--apply` lists as "ALSO NAMES THE OLD PIN".

## 2026-12-05 — Tools\Github triage (placements, licenses, deadweight)

- **NVIDIA/skills** (Apache-2.0) -> GPU-Forge `reference/nvidia-skills/` local copy (gitignored there; pin `4c28452` = main 2026-12-05). Evaluate individual skills before installing into agent hosts. Not in the bundle: CUDA/physical-AI scope belongs to GPU-Forge, not asset workflows.
- **CLI-Anything** (repo Apache-2.0; hub wheel MIT metadata) -> bundle catalog `cli-anything-hub` 0.4.1 pinned wheel (offline asset, 126 KB). Isolated-venv trial 2026-12-05 PASS: `cli-hub list` plus audacity harness install (entry point created; `sox` runtime absent here, audio ops untested). Per-harness adoption stays gated on smoke tests; Blender/GIMP/Godot/ComfyUI/browser/Unity harnesses duplicate paths forges/MCPs already wire.
- **awesome-opus5-5-videos** (MIT) -> Video-Forge `reference/opus5-5-videos/` prompt gallery (committed in that forge locally; bundle session did not push forges).
- **awesome-gamedev-agent-skills** (Apache-2.0): COMPANIONS pin bumped `93d39af` -> `523eb36` (current main, pushed 2026-12-04). Local snapshot folder removed; the pin is the source of truth.
- **Roqer** (AGPL-3.0): stays `Tools\Github\Roqer-main` as local reference only. Never vendored into the bundle (AGPL); Roblox-Forge already has its own overlapping `mcp_server` — competitor reference, not adoption.
- **img2threejs clone removed** after confirmation (canonical bundle skill + `~/.img2threejs/releases` installed copies live; reinstall path `npx img2threejs install`). Its FIELD-REPORTS entry now lives in AssetForge's `FIELD-REPORTS.md` (that forge's local inbox, gitignored there).
- **gimp-mcp checkout moved** `Tools\Github\gimp-mcp-main` -> `Asset-Forge/.tools/gimp-mcp` (Hermes `code` profile `--root` updated via `hermes config set`, root resolution verified). Version 0.9.0 == latest `gimp-mcp-plugin` on PyPI: up to date.
- **Fyrox-mcp-free / wallpaper-engine-mcp: unrecoverable.** Exhaustive search 2026-12-05 (repo/code/user search, PyPI, local caches, Downloads): no upstream exists (EeehGiji account 404; the only Fyrox MCP on GitHub is DrYaling's different Rust project). Wallpaper facts already extracted in Wallpaper-Forge `data/we-facts.json` with THIRD-PARTY credit. Closed unless copies surface.
- **Kept live:** blender-skills + teardown clones (AssetForge-discovered via TOOL-ROOTS declared roots, at upstream HEAD; teardown checkout carries the `node_modules` AssetForge build/capture scripts run from), binary tools FModel GUI / repak-gui / CLibDT (recorded in PROJECTS.md; CLibDT is Skyrim-Forge-owned).
- Licensing rule applied throughout: every placement above is permissive (Apache-2.0/MIT) with license files retained in-tree; the one AGPL item was deliberately kept out of bundle and forge histories.

## 2026-12-06 — Blender Lab MCP + DCC-MCP Blender: forge-provisioned, not bundle-pinned

AssetForge 0.12.4 installed and live-tested both on this machine (Blender 5.3.0) and filed the sync to the bundle
(`lessons/20261206-015542-defect-assetforge-0-12-4-catalog-blender-18d7.md`, closed with this entry). Verdict for
the bundle: **record, do not pin.** Both are Blender addons with server venvs their owner forge provisions under its
own `.tools/`; like the Minecraft `game-minecraft` profile in the same release, the bundle names them in the
`engine-blender` profile note instead of carrying catalog downloads. Toolbox parked entries already start them on
demand here; a fresh machine gets them through AssetForge's own install/detection, not this pack.

- **Blender Lab MCP** — official Blender Lab server (blender.org/lab/mcp-server, source at projects.blender.org/lab/blender_mcp),
  addon **1.0.3** (latest release linked from blender.org, checked 2026-12-06), GPL-3.0-or-later.
  Live-tested evidence (AssetForge 0.12.4): 26 tools / 22,076 schema bytes; `execute_blender_code`, scene summary and
  the bundled API-RST/manual docs search all answered on Blender 5.3.0, including through the toolbox in a fresh chat.
  Caveats that keep `mcp-for-blender` (safe mode) the wired profile server: the Lab addon shares socket **9876** with
  it (one at a time), and upstream warns the Lab server executes generated code **unguarded** — no safe-mode validator.
- **DCC-MCP Blender** — dcc-mcp/dcc-mcp-blender, **v0.2.30** (latest tag, checked on GitHub 2026-12-06), MIT source
  (extension archive GPL-3.0-or-later), very active (pushed 2026-12-06).
  Live-tested evidence (AssetForge 0.12.4): upstream suite 2,634 passed; headless bootstrap (51 skills, typed
  `list_addons`) and GUI gateway on 127.0.0.1:9765 (search -> slug -> call) both worked on Blender 5.3.0;
  wheel/zip digests matched the GitHub release digests.
  Caveat: the gateway route needs Blender running with the extension enabled; the headless bootstrap is the alternative.

## 2026-12-06 — Catalog freshness recheck (context7, shadcn-mcp)

`audit_catalog_versions.py --verify` on both stale pins: HOLD on **age only** — context7 4.9.5 published 2026-12-05
(0.4 days old), shadcn-mcp 4.24.1 published 2026-12-04 (1.8 days old), both under the 3-day soak. Integrity (npm
signed), maintainers, licence (MIT, unchanged), deprecation and jump class (minor) all pass, and the tools/list
handshakes are unchanged (context7 2 -> 2 tools; shadcn 7 -> 7). Both stay on their current pins (4.7.0 / 4.23.0)
until the releases age out; the dated HOLD lines are written into CATALOG.json by `--verify --apply`. Report mode
shows every other tracked pin current (20 current, 4 held with recorded reasons, 2 declined, 1 skipped); the pocock
recommendation-pack pin `f72828b` is still upstream HEAD (mattpocock/skills, checked 2026-12-06).

## 2026-12-06 — Evidence recheck: what primary sources prove (and what they do not)

Primary sources fetched this day. Quality first: where evidence trades tokens against quality, the bundle keeps the
quality side and records the trade instead of hiding it.

- **Codebase-memory (code graph MCP): KEEP, with the source-read guardrail.** The 31-repository evaluation behind the
  tool (Vogel et al., arXiv:2603.27277) measured about 10x fewer tokens and 2.1x fewer tool calls than file-by-file
  exploration, at **83% vs 92% answer quality**; graph-native queries (hub detection, caller ranking) match or beat the
  explorer on 19 of 31 languages. The upstream "120x" figure is a five-query comparison, not a general token bill.
  The canonical skill now states the rule the study supports: graph to navigate and structure, read the source before
  answering from it. Local check same day: one structural query returned 20 symbol rows (files, lines, in/out degrees)
  in a single call — pointers, not answers.
- **Instruction files (AGENTS.md / CLAUDE.md / always-loaded preambles): CONCRETE beats GENERIC.** Gloaguen et al.
  (arXiv:2602.11988, SWE-bench + CTXbench) found context files do not generally raise task success while costing over
  20% more; developer-committed files were +2.4% (not significant), LLM-generated ones marginally negative, repository
  overviews unhelpful, while literal instructions were well followed. Lulla et al. (arXiv:2601.20404, 124 PRs,
  observational) associated AGENTS.md with 28.6% lower median runtime and 16.6% fewer output tokens at comparable
  completion. A controlled ablation (arXiv:2607.27250) bounded any correctness effect to at most 10-15 points and found
  the surviving efficiency signal in concrete runtime/command warnings. Bundle consequence, kept as designed: shipped
  instructions carry commands, paths, prohibitions and verify steps, with no repository-overview filler, and the
  project template ships no LLM-generated instruction file. Recorded open item: duplicated preamble paragraphs spend
  attention budget (context rot: Anthropic, "Effective context engineering", 2025; Chroma context-rot report, 2025) and
  the evidence favours deduplication, but the operator keeps the repeats deliberately; revisit only on operator
  instruction.
- **Persona/role lines in prompts: NEUTRAL, keep short.** Zheng et al. (arXiv:2311.10054, 162 personas, 2,410 questions)
  found no reliable objective-task gain from system personas. EMNLP 2025 (ACL Anthology 2025.emnlp-main.136) found expert
  personas usually positive-or-null but irrelevant persona details can cost up to about 30 points. A 2026 persona study
  (ACL Anthology 2026.emnlp-main.14) found personas help alignment-style tasks and hurt knowledge/coding tasks, with
  longer persona prompts damaging more. Bundle consequence: template opening lines are one-line scope framing (whose
  design it is, what must not change), not expertise claims; the load-bearing text is the concrete steps. No persona
  text was added on this evidence.
- **Multi-agent delegation economics: CONFIRMED.** Anthropic's multi-agent research report (2025-06-13) measured +90.2%
  over a single agent on a breadth-first research eval at roughly 15x chat tokens (single agents about 4x), and notes
  most coding is far less parallelizable than research. Anthropic's later multi-agent guidance puts typical overhead at
  3-10x tokens with thoroughness, not speed, as the benefit. The bundle rule — spawn only for 2+ file-independent
  packages, context-flooding recon, or a fresh-context review; trivial, coupled or own-model work stays inline — stands.
- **Skills and external notes: CONFIRMED PATTERN.** Anthropic's Agent Skills documentation and engineering post describe
  progressive disclosure (frontmatter metadata, then SKILL.md, then references on demand) and keep SKILL.md under 500
  lines; this pack's maintainability audit enforces the same bound. The context-engineering post names the smallest
  high-signal token set as the goal and note-taking/external memory as the long-horizon pattern — the STATE.md/PLAN.md
  substrate here.
- **Tool loading: ON-DEMAND CONFIRMED.** Anthropic, "Introducing advanced tool use": five common MCP servers reached
  about 55K tokens of definitions before a task started (134K seen internally), so its Tool Search Tool loads definitions
  on demand. The bundle equivalent — scoped MCP profiles and parked toolbox entries started per task — is the same shape.

Sources: arXiv:2603.27277, arXiv:2602.11988, arXiv:2601.20404, arXiv:2607.27250, arXiv:2311.10054; ACL Anthology
2025.emnlp-main.136 and 2026.emnlp-main.14; anthropic.com/engineering/multi-agent-research-system,
anthropic.com/engineering/advanced-tool-use, anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills,
anthropic.com/research/effective-context-engineering-for-ai-agents, platform.claude.com Agent Skills best practices.

### Paired local test and the keep/remove tradeoff verdict (2026-12-06)

Same repository (this pack), same agent, four tasks — cross-module callers, constant localization, a PowerShell
function lookup with its callers, and script-invocation wiring — graph tools against grep/read. Graph: two clean
(Exact definition with in/out degrees; a constant found inside a 39-hit result page), one confident zero (argparse
`set_defaults` dispatch traced as 0 callers; dynamic wiring is invisible to the graph), one not-applicable error
(subprocess and CI script invocation has no function node). Grep/read: 4/4 correct in a single 1,144-character
output. This matches the literature shape: graph wins on structural positives, grep wins on text and dynamic
wiring, and a competent grep baseline is far cheaper than the paper's free-roaming explorer (independent benchmark:
geometric mean 2.0x token saving for the graph on relationship queries, file search 1.9x cheaper on text-pattern
search — cthulhu666/benchmark-codebase-memory-mcp).

Verdict under the operator's rule (remove only if the quality loss is large, on the order of 20%): **not met, so
codebase-memory stays — with both confirmations mandatory.** Measured graph-only quality delta is 9 points on
question answering (83 vs 92) and near zero when positives are source-verified and negatives grep-confirmed, for
2-10x fewer tokens on structural queries. Upstream issues #2585 (snippets sliced by stale line numbers), #1429
(false freshness on nested repos) and #1660 (session-scoped watcher never refreshes headless/subagent indexes)
document the silent-stale failure class the guardrails exist for: stale index means no graph, and a graph negative
is never accepted as evidence. Index cost is not amortised across every task: reindex only owners whose structure
is actually queried (see the skill's indexing reference). Adjacent lossy mechanisms audited same day: Headroom
compression is agent-invoked only (no auto-compress hook) and now carries a retrieve-before-you-cite guardrail in
tool-discovery; RTK output filtering stays scoped to git status and human-facing test runs by contract; Ponytail
stays parked/off.

### Addendum same day: operator decision (opt-in, not keep-as-default)

The operator's rule after the paired test: a proven ~10% quality risk is concerning even when tokens are saved, so
codebase-memory is **opt-in only** in the shipped bundle (removed from installer default extras, the `code-intel`
profile and default Hermes registration; new `code-graph` profile with no auto-detection) and **removed on the
operator's own machine** (registrations and binary). The guardrails above remain mandatory whenever it is opted in.
Rechecked under the same rule: **Ponytail** — the author's rebuilt agentic benchmark (2026-06-18, written to answer
an independent critique) executes produced code adversarially and found safety guards preserved (100% safe) with
cuts concentrated where over-building traps exist; no proven quality/creativity harm over the removal bar, and the
bundle already ships it off/parked by default (`ponytail: off`), so it stays opt-in-only as designed. **Headroom** —
no source showed quality harm from the bundle's wiring (agent-invoked MCP tools, no auto-compression hook), so it
stays always-on with the retrieve-before-you-cite guardrail. **RTK** stays scoped by contract to git status and
human-facing test runs (diff/show/log/find/search/read/curl/gh always raw).

### Sweep addendum: Headroom, RTK and the rest of the always-on surface (2026-12-06)

Every always-on or default mechanism was rechecked for proven quality/creativity harm (removal bar: proven harm on
the order of 15%+; proven moderate risk: opt-in). Findings:

- **Headroom (context compression MCP): KEEP always-on registration, guardrail mandatory.** Author accuracy evals show
  no degradation (GSM8K 0.870 -> 0.870, TruthfulQA 0.530 -> 0.560, SQuAD v2 97% at 19% compression, BFCL 97% at 32%;
  N=100 each, suite tier 1). An independent pilot on a real agentic workload (headroom issue #645) measured genuine
  on-wire savings averaging 10.2% (fleet median 4.8%, matching the vendor's own telemetry claim) at about +0.9s/turn
  CPU latency; accuracy was not measured there. Code and grep output pass through uncompressed in the vendor's own
  benchmarks (Python source 0.0% saved). The wider compression literature is ratio- and task-dependent: extractive
  compression holds quality up to 10x on summarisation/QA/code-generation (arXiv:2407.08892; 30,000-run study
  arXiv:2604.02985), while aggressive abstractive compression of whole prompts on complex multi-hop tasks loses
  3-55% relative performance and grounding (arXiv:2503.19114). The bundle wiring is the safe corner of that space:
  MCP tools the agent invokes explicitly, reversible CCR cache with retrieve, never the proxy/wrap path. No proven
  quality harm in this configuration; the tool-discovery retrieve-before-you-cite guardrail stands.
- **RTK (token filter): KEEP scoped contract; quality-neutral proven, savings overstated upstream.** JetBrains'
  paired benchmark (blog.jetbrains.com, 2026-07: 425 trials, SkillsBench 86 tasks, Claude Sonnet 5 at low and high
  effort, rtk v0.43.0 as shipped) found task quality unchanged in both arms at both efforts (5 better / 4 worse /
  71 tie low; 5 / 4 / 62 high; sign test p=1.0) — while measured cost was +7.6% at low effort and flat at high
  effort against the advertised 60-90% savings, because the hook sees only about a fifth of tool-result bytes
  (cap about 3% of input tokens). The upstream harness analysis (rtk FIX_PERF.md) separately found the broken
  `find`/`wc` pipe class (substituted lossy summaries breaking output contracts; errors 5 vs 0 on its favourable
  task). The bundle contract already excludes exactly that surface (find/search/read/diff/show/log/curl/gh, pipes
  and machine-readable output stay raw; RTK only for standalone git status and human-facing pytest/cargo/go runs),
  so the proven-neutral core is what remains wired. No demotion on quality grounds.
- **Serena: KEEP.** LSP-backed, reads live source (no index-staleness class); very widely adopted (31,995 stars,
  active to 2026-12-04). Bundle wiring is profile-scoped; its project.yml/dashboard side effects are documented in
  the profile entry.
- **Superpowers: KEEP with canonical precedence.** 333,458 stars, MIT, actively maintained (pin 7.0.2 is current).
  Popularity is not quality proof; the bundle's protection is structural — canonical bundle skills lead, the plugin
  twins never load by namespaced name (SKILL PRECEDENCE in the AIO), and the release contract needles the precedence.
- **Context7: KEEP always-on.** 65,954 stars, MIT, active; two tools feeding current upstream docs into API work is
  the direct antidote to hallucinated APIs, and every shipped template already demands primary-source checks.
- **Already opt-in, unchanged:** sequential-thinking (demoted after measured schema cost), claude-mem (component
  opt-in), Firecrawl/Perplexity (registered only when their keys exist), impeccable (held pin under documented
  security audit), CodeBurn (on-request analytics), Ponytail (off/parked by default, see above), codebase-memory
  (this release), and every game/toolbox server (parked until a task starts it). Deferred tool loading itself is
  vendor-supported by Anthropic's advanced-tool-use measurements (55K-134K tokens of definitions avoided).

### Age-soak removed; context7 4.9.5 + shadcn-mcp 4.24.1 adopted on evidence (2026-12-06)

The 3-day minimum-age HOLD is removed from `audit_catalog_versions.py` (default `--min-age-days 0`; a positive value
re-enables a soak). It held provably-safe releases while adding no evidence: adoption is now gated on signed
integrity, unchanged maintainers, licence, jump class, a tools/list handshake, and a better-or-equal upstream diff —
all measured, none inferred from age. Proof for the two adoptions (tools/list captured old vs new the same day):
context7 4.7.0 -> 4.9.5 keeps the same 2 tools; `query-docs` gains an optional `version` parameter (pass the
project's library version instead of encoding it in the library ID), descriptions gain when-to-call guidance, and both
tools gain `anthropic/alwaysLoad` metadata (schema 5,221 -> 5,599 bytes, a superset). shadcn 4.23.0 -> 4.24.1:
tools/list byte-identical across all 7 tools (sha256 equal per tool); the release carries a real fix (import
rewriting for non-`src/` alias roots, exact-path preference) plus `@shadcn/registry` 0.3.1. Release cadence is
frequent on both (context7: seven releases in twelve days; shadcn: patch/minor within days), so each step is small
and handshaken rather than a blind jump.

## 2026-12-06 — Instruction audit: documented model behaviour vs this pack's wording

- **Early closing at context limits is documented vendor behaviour.** Anthropic's prompting best practices (platform.claude.com, fetched 2026-12-06) state Claude "might sometimes naturally attempt to bring its work to a close as it approaches the context limit" and prescribe the countermeasure now in the AIO CHECKPOINTS paragraph: context compacts or saves externally, progress goes to memory/state before the budget closes, "Never artificially stop any task early regardless of the context remaining." The pack's STATE/PLAN + git checkpoint rules were already the save-state half; the explicit never-stop-early sentence is the missing half.
- **Persistence cuts both ways — hence evidenced attempts.** arXiv:2611.19911 ("Don't Leave the Task Unfinished") measured persistence prompting raising constraint violations from 29.2% to 58.3% across four models on tasks unsolvable without breaking a documented constraint; only a questioning user who asks for the basis of each action restored the baseline. Bundle consequence (8.56.19): at most four attempts before a blocker report, each attempt route-changed with its result quoted; a blocker claim without the quoted last result counts as giving up early, not an attempt. That is the questioning checkpoint built into the wording. Community/Reddit searches for fake-blocker patterns returned no primary evidence; this rests on the Anthropic and arXiv sources.
- **Over-verification is model-specific.** Anthropic notes carried-over self-check instructions cause over-verification (tokens, latency) on Claude Opus 5 and should be removed rather than rewritten there. The AIO verification budget already caps proof at the biggest check per milestone with "stop once the claim is proven" — aligned, no change.
- **Counts after the sweep.** Public AIO: 31 paragraphs, ~24.4K chars. Installed CLAUDE.md after assembly dedupe: 40,652 chars with each instruction exactly once (8.56.18). No "retry twice" / "two genuine attempts" wording remains in shipped instruction files (SOUL, AIO + Compact/Web/Web Light, MANUAL-PASTE, provider templates, native-reasoning skill swept in 8.56.19); Fun-stuff-kit and PROMPTS templates carry no numeric retry rule.

Community and red-team patterns checked the same day (category level, no payloads carried into the pack): MASTERKEY (NDSS 2024) found role-play narrative framing and output-format/encoding shifts the effective bypass classes against chat models; Anthropic's own red-team (reported Feb 2025, ~3,000 hours against Claude 3.5 Sonnet defenses) found many-shot and "God-Mode" prompts notably absent from successful attacks, with benign paraphrasing and style/length modification the effective classes and only 4.4% of 10,000 synthetic jailbreaks succeeding against the layered defense. Reddit practitioner threads (r/claudexplorers on Claude refusing to persist; r/ClaudeCode on system-prompt replacement) document the same two failure shapes this wording targets — early stopping and substitute-as-completion — and warn that replacing the provider system prompt outright breaks tool use (grep/edit), which is why this pack appends its preamble block instead of replacing host instructions. The anti-weasel sentences added in 8.56.19 close the documented exits: no substitute counts as completion, and no policy/impossibility claim stands without the quoted last-attempt result.

## 2026-12-06 — Audit train verdicts: Superpowers (T123/T124), codebase-memory (T125), downloads (T126), Claude best-practice alignment (T128)

### T123 Superpowers upstream 7.0.2 vs canonical copies — line diff, per-skill verdict

Download measured: `superpowers-main` package/plugin version 7.0.2, the current catalog pin (no pin change owed; `BUNDLED-TOOLS/CATALOG.json` superpowers 7.0.2 and `BUNDLED-TOOLS/THIRD-PARTY-NOTICES.md` already current). All 15 upstream skills diffed against the 15 canonical copies.

- **Byte-identical (4):** diagnosing-superpowers, receiving-code-review, requesting-code-review, using-git-worktrees. Keep canonical (= upstream). Later change: receiving-code-review and requesting-code-review are now shorter bundle versions on purpose; do not restore the upstream text.
- **Canonical is a superset (adopt nothing upstream):** dispatching-parallel-agents (canonical adds the cold-start cost gate; upstream is a subset), verification-before-completion (canonical adds Bundle precedence + Last review + evidence table; upstream subset).
- **Canonical adaptations are intentional bundle deltas (keep canonical, reject upstream twin):** brainstorming, executing-plans, writing-plans, writing-skills, using-superpowers (namespace stripping `superpowers:` -> bare names so canonical routing works on every host, plus bundle additions: drift stop, checkpoint preview, Grok path re-resolution, Hermes adaptation note). No upstream-only headings in any of these.
- **Canonical rebuilds supersede upstream by design (8.56.9, keep canonical):** test-driven-development (5,325 vs 9,578 bytes) and systematic-debugging (8,437 vs 9,530) were rebuilt on pocock seams / feedback-loop-first method with bundle verification precedence; upstream Iron-Law versions are the rejected alternatives, recorded here so the size gap is not re-read as an accidental cut.
- **ADOPTED upstream deltas (2 skills):** finishing-a-development-branch — canonical was a strict subset; adopted the "removal refused" block + rationalization row (never `--force` a worktree holding uncommitted files). subagent-driven-development — adopted Rulings-not-stalls + five-stops (four upstream stops plus the bundle drift stop), Spec-reading paragraph, waiting-on-subagents paragraph, no-subagents-contract dispatch bullet, absolute-path script invocation notes, and the duplicate-reviewer rationalization row. Both adopted namespace-stripped to match canonical routing.

### T124 Twin loading measured — ruling: keep both, canonical-led (replaced 2026-12-24: copies only)

Measurement on this machine (Hermes): plugin skills 15 files / 143,103 bytes of bodies, but the always-listed catalog cost is name + description only: 2,319 description bytes. Canonical counterparts: 138,872 bytes bodies. The installer already dedupes copied plugin skills whose SKILL.md matches the bundled plugin source (md5-checked, backup-first); the 11 diverged canonical copies differ from plugin source by design, so they remain — that is the T123 adaptation set, not leftover duplication. Suppressing the plugin twins means disabling the superpowers native plugin per provider, which also removes its hooks/bootstrap (Claude session-start enforcement, Hermes plugin bridge) to save ~2.3 KB of catalog descriptions per chat. Ruling: both load; canonical wins by the AIO SKILL PRECEDENCE rule (contract-needled); plugin bodies stay on-demand fallback. Fresh-chat catalog verification after install is T131 (NOT RUN from inside a running host session; this builder chat's catalog does list both sets, as measured).

### T125 codebase-memory — confirmation, no re-litigation (2026-12-06)

Shipped default stays opt-in `code-graph` profile only. Installer default component list excludes codebase-memory (explicit `-Components codebase-memory` installs it); CATALOG scope_note and the 2026-12-06 demotion evaluation stand (graph-only QA 83% vs 92% arXiv:2603.27277; paired local graph 2/4 vs grep 4/4). Local machine: binary absent (not on PATH, not in the local bin dir) and stays nuked. One dated confirmation line: **confirmed 2026-12-06 — opt-in only, defaults exclude it, local binary absent.**

### T126 Downloads triage (catalogue-only) — adopt 0

Measured unique skill names (SKILL.md parent dirs, deduplicated across per-harness copies): ECC 331 unique names (1,089 SKILL.md paths across harness trees), MIT (LICENSE), version 2.2.3; agents-main 185, MIT (LICENSE); Vercel agent-skills 9 skills (composition-patterns, deploy-to-vercel, react-best-practices, react-native-skills, react-view-transitions, vercel-cli-with-tokens, vercel-optimize, web-design-guidelines, writing-guidelines), MIT per README License section. Zero exact-name overlap with the 85 canonical skills in all three.

Functional overlap: ECC buckets are a competing harness OS (its own hooks, agents, MCP sets across ~20 harness dirs) — wholesale adoption conflicts with bundle routing/hooks by construction, reaffirming the 2026-10-27 "not bundled; documented, do not stack" verdict. agents-main is generic web/cloud/mobile domain packs (angular, terraform, k8s, solidity, mobile design) — canonical equivalents or outside the operator's game/native domain. Vercel is React/Vercel-console specific; closest candidates considered individually and rejected: react-best-practices (no canonical equivalent, but no operator React production surface is evidenced — hypothetical adoption fails the value test), web-design-guidelines (overlaps impeccable), writing-guidelines (overlaps native-reasoning / writing-skills voice rules), deploy-to-vercel + vercel-cli-with-tokens (vendor console workflow, no evidenced use). **Adopted: 0 of the permitted 5.** Everything else: recorded reject, default per A3.

### T128 Anthropic Claude Code best-practices alignment (fetched 2026-12-06)

Primary source: code.claude.com/docs/en/best-practices. Findings vs bundle: (1) Deterministic vs non-deterministic instructions — bundle already puts zero-exception rules in hooks/gates (line-endings, privacy boundary, manifest) and keeps judgment in text; no observed text-only zero-exception failure was found that needs promotion, so no rule was moved (moving rules without an observed failure churns preamble hashes for no measured gain). (2) Agent tool restrictions are enforced, not just prompted: all 7 Claude agent files carry frontmatter tools/disallowedTools/model/effort, and implementer+worker denylist the Agent tool (no nested dispatch). (3) Installed CLAUDE.md measured 39,010 bytes after assembly dedupe (8.56.18) — large by design (full contract), each instruction once. (4) Subagent cost discipline, short summaries back, fresh final reviewer: already in canonical routing/skills. Recorded no-change where the bundle matches; the one unmeasured area is fresh-chat behaviour (T131).

## 2026-12-07 — Context7 evaluation: keep the MCP (accuracy spot-check + token math)

Operator question: Context7 is rumoured to return false/outdated info, and a skill-wrapped Context7 search was suggested as more token-efficient. Measured this session:

- **Accuracy spot-check (hosted MCP, keyless):** query-docs for FastAPI HTTP middleware returned the official docs' code block verbatim (`@app.middleware("http")`, `await call_next(request)`, X-Process-Time example) with source URLs, plus a correct library-move notice (`/fastapi/fastapi` -> `/websites/fastapi_tiangolo`). The mechanism is retrieval with attribution, not generation: fabrication risk is low; the real risks are stale indexing and wrong-version/moved library resolution.
- **Bundle guardrail already caps its authority:** research-verification ranks Context7 rung 5 of 7 (runtime > local source > installed tool > official upstream > Context7 > web > memory). Load-bearing API claims still get confirmed against the installed version or official docs; Context7 never settles one alone.
- **Token math:** whole schema 5,895 bytes (~1.5k est. tokens) where registered; the per-query payload (docs text) is identical via MCP or skill. A skill wrapper saves only the always-on schema on chats that never query docs (~0.6% of the median request context in the 2026-12-07 doctor audit) and loses the pin + handshake integrity, adds a per-host HTTP client to maintain against API drift, and worsens discoverability.
- **Verdict: keep the MCP at 4.9.7.** If a future token audit ever indicts always-on schemas at this size, the cheaper move is parking Context7 into the toolbox on-demand set (existing machinery), not a skill rewrite. Capability record remeasured at adoption: 2 tools, resolve-library-id keyless, query-docs needs a key in the scrubbed npx env (the hosted endpoint answered keyless under rate limits).

## 2026-12-10 — Full-pack audit: change review since 8.60.0, instruction-size limits, late findings

### Change review, v8.60.0..8.60.1 and installed state

Every commit after the 8.60.0 tag was read against its diff (5 commits, 17 files) and the installed hook and tool copies were compared byte for byte with source.

| Change | Layer | Verdict |
|---|---|---|
| Machine map lists developer CLIs (`TOOLS/Build-MachineMap.ps1`, map budget and test cap) | source + test | keep |
| `Wait-External.ps1` treats skipped/neutral required checks as passing (reproducer cases in `Test-GitHubVerdict.ps1`) | source + test | keep |
| Install prompt gains a tool-readiness step | prompt | keep |
| `blockbench-live` folded into the `game-minecraft` profile | source, no changelog entry | keep; recorded in 8.61.0 |
| WindowsApps Python stub handling in interpreter lookup (shipped in 8.60.0) | source, no changelog entry | keep; recorded in 8.61.0 |
| Version, manifest and release-record commits | paperwork | keep |

Nothing was reverted. No installed hook or tool differed from source, and the installer writes none of the operator's private prompt templates. One class of defect was found beside the reviewed commits: scripts that looked an interpreter up by bare name (`Get-Command python`), which finds the Store stub on some machines and silently skips the step. Two installer steps, the doctor and both verify scripts had it; all use the probed interpreter now and a test fails on any new bare lookup.

### Instruction-file limits, read from each tool

| Tool | Limit | Source |
|---|---|---|
| Codex | 32 KiB (bytes) of **project** instruction content; the rest is cut. The global file is loaded in full, with a warning when both together pass the limit (corrected 2026-12-29: a 47,958-byte global file loaded uncut) | `DEFAULT_PROJECT_DOC_MAX_BYTES = 32 * 1024`, openai/codex `codex-rs/config/src/config_toml.rs`; `core/src/agents_md_manager.rs` at rust-v0.179.0 |
| Hermes | `max(20,000, window tokens x 4 x 0.06)` characters per context file unless `context_file_max_chars` is set; past it the middle is removed (70% head, 20% tail) | installed `agent/prompt_builder.py` |
| Claude Code | none; a warning past 40,000 characters per file and 120,000 in total | installed binary 2.1.335 |
| Grok | none ("loaded in full, with no size cap") | docs.grok.com project rules |

The contract test called 32,768 "Claude's cap". It is Codex's limit, in bytes; for the Claude file it is the pack's own budget. The test now states both and checks the Codex file in bytes. Measured installed sizes: Claude 31,755, Codex and Grok 27,821, Hermes 24,758. Hermes at a 65,536-token window keeps 20,000 characters, so a full wired `SOUL.md` loses its middle there; the doctor now warns when a pinned window is too small, and `local-model-ops` says how to fix it. No pinned-window profile on the audit machine was affected.

### Late findings and the app checklist

The two Stop gates (release consistency, machine paths) reported at the end of the turn, after an agent had closed its checklist. Both findings are now also reported by PostToolUse at the commit or shell write that caused them; the Stop gate remains the backstop. What a host draws for its own checklist is outside the pack ([ADR-0010](decisions/0010-attribution-at-git-and-findings-at-cause.md)).

### Not changed, with reasons

- `skillListingBudgetFraction` stays 0.02: about 70 described skills need roughly 1.6% of a 200k window after the name-only overrides; the documented default 0.01 drops descriptions again. The guide said 0.03 and now matches the shipped value. (2026-12-29: the whole listing, with the app's own and claude.ai skills, measured 15.1k tokens.)
- Shared hook plumbing was duplicated in the two Stop gates so each could start without importing a sibling. Settled in 9.13.0: the machine-path gate is retired, one Stop gate is left.
- Superpowers plugin bootstrap versus the canonical `using-superpowers` text: decided 2026-12-24, see the entry at the top.

## 2026-12-12 — Harness² (`google-research/harness2`): not bundled; runtime rejected, method mostly already ours

**DOCUMENTED, NOT BUNDLED — gate 1 (install/runtime fit), gate 2 (duplication of the probe layer), gate 4 (automatic paid loop vs ADR-0005).** Decision record: [ADR-0011](decisions/0011-no-recursive-harness-runtime.md). PLAN decision D13.

### What it is

Harness² (Xu et al., arXiv:2610.14224, 9 Oct 2026; repo Apache-2.0, v0.1.0, no
releases or tags, research-release disclaimer) edits the eight files around a
frozen model — system prompt, guardrails, memory, tool guidance, subagents,
skills, scripts, plugins — in a contrastive Propose–Probe–Compose step per
task (reference rollout, general + domain candidate harnesses probed on the
same task, composer keeps evidence-supported edits, `KEEP_BASE` allowed), plus
a harnessing-level library that stores adopted harnesses and
evidence-supported lessons per domain. Reported one-step gains over the base
harness: up to +11.5 points WorkBuddy-Bench, +4.5 JobBench, +11.8pp LAB
partial pass, executors GLM-5 and Gemini 3.5 Flash, improver a frontier coding
agent. Parallel recursion explores candidates; sequential carries the refined
harness forward. Executor substrates: OpenCode and Codex. Proposer/selector
channels: `claude_cli` and `opencode` only (`harness2/core/spec.py` CHANNELS).
Default model route is Vertex AI (Gemini executor/judge, Vertex Claude or
Gemini improver); a LiteLLM bridge fronts Codex.

### Verified here (2026-12-12, upstream HEAD `6868817`)

- Installs clean on Windows in a uv Python 3.12 venv (`requires-python >=3.12,<3.14`;
  this machine's shared Python is 3.14, so the uv-fetched 3.12 interpreter is
  required). Core dependencies: none. Optional: `render` (openpyxl, python-pptx),
  `bridge` (pinned litellm proxy, fastapi, google-auth).
- The credential-free demo **fails on Windows**: `harness2-demo` at both
  `--k 1` and `--k 2` ends `0 tasks completed; 2 failed` with
  `ModuleNotFoundError: No module named 'fcntl'` (`harness2/core/schedule.py`),
  and the process still exits 0. POSIX-only calls recur (`os.killpg` in all
  three benchmark adapters, `.venv/bin/python` paths in setup/preflight);
  `pyproject.toml` classifies POSIX and SETUP.md requires Linux, Pandoc/Poppler
  and Docker for the benchmarks. An upstream issue (2026-10-28) reports a
  different Windows demo failure (`--k >= 2` pool/selection `StopIteration`).
  Either way: Windows is unsupported in practice at HEAD, and this bundle is
  Windows-first.
- Maturity/security signals at evaluation: 200+ open issues/PRs; an open
  dependency-advisory security review (2026-12-04); an open issue that
  `scrub_env`'s blocklist misses provider credentials, which then ride into
  the unsandboxed executor (2026-11-18); Codex runs with its sandbox disabled
  and executor web access unrestricted by design — their own EXPERIMENTS.md
  records a Codex rollout downloading its JobBench rubric unprompted.

### Do the paper's gains transfer here? Unmeasured, and the baseline says expect small

The paper's H0 is near-empty (benchmark instructions only, per the upstream
`third_party` baseline tree and secondary summaries). This bundle's harness
starts full: 88 canonical skills, ~21.8 KB of always-on AIO text plus SOUL.md
(4,941 bytes) under a hash-pinned wired prefix, 15 hooks, per-domain skills and
forges. Adding an automated editor on top of a curated harness is a different
experiment from improving an empty one, and the transfer has not been measured
by anyone. Community evidence points the same way: a WorkBuddy-Bench self-test
issue (2026-11-12) reports healthy adoption and lower cost but no measurable
score gain on two executors, and a best-of-k fairness question is open
(2026-11-28) — the loop buys several rollouts per task, so part of any gain is
extra compute, not better text.

The two adaptations actually attempted are more informative than the headline
numbers:

- **Reimplementation with a same-model judge** (Alulema, Nov 2026, live demo
  with 1.5B/2B CPU models): all 26 recorded comparisons accepted the proposal,
  18 with exactly equal scores, and the judge rewarded backwards arithmetic.
  The author's conditions for using the pattern at all: a signal that does not
  come from the proposing model, a known-answer regression battery, and
  design-time use only. A loop whose judge never says no adds text, not quality.
- **Real repo pointed at a red-team agent** (Huang, OpenRouter free tier, ~$0):
  the loop rejected three of its own proposed trees — including a no-op,
  because the base shipped an invalid plugin file — kept the working harness,
  and surfaced two real defects that were fixed and verified. The audit value
  is real even when score gains are not; this bundle already buys that value
  with the contract suite, pack gate and doctor.

### Component map: Harness² vs this bundle

| Harness² component | Bundle equivalent | Verdict |
|---|---|---|
| system prompt | `SOUL.md` + AIO-INSTRUCTION, wired-prefix hash pinned, per-host caps measured (Codex 32 KiB for project files, Hermes window fraction, Claude warn >40k chars) | covered, capped |
| guardrails | preamble rules + 15 hooks (`completeness_gate`, `evidence_guard`, …) | covered, enforced in the tool loop |
| memory | `STATE.md` / `MEMORY.md`, `lesson-inbox/`, field reports — evidence + confidence required before fold-in | covered, stricter bar |
| tool guidance | `capability-profiles`, `tool-discovery`, MCP profiles (parked by default) | covered |
| subagents | generated provider agents (`TOOLS/build_provider_agents.py`) + agent-team tiers | covered |
| skills | 88 canonical skills, scoped listings (ADR-0009) | covered |
| scripts | `TOOLS/*.py` (57), owner forges on PATH by name | covered |
| plugins | hooks + MCP servers (always-on three: context7, github, headroom/toolbox) | covered |
| improvement library | `lesson.py` drop/verify/fold + `QUALITY.md` + TOOL-EVALUATIONS | covered, manual fold |
| Propose–Probe–Compose | `TOOLS/refusal_probe.py`: P1–P15 battery, channels none/append/style/agent, fresh session per cell, heuristic pass + executor review of raw replies, resumable; F10 pending A/B | covered for the preamble; generalising it is the roadmap, not a vendor swap |

Two Harness² prompt rules are worth recording because they match settled
bundle practice and should not be re-derived: always-on prose is the expensive
form (prefer skill > script > subagent > plugin, always-on last, and cut
something to pay for additions), and `KEEP_BASE` is a legitimate outcome —
adaptation the evidence does not support costs context and buys nothing. Both
are already how this pack behaves (ADR-0009 scoped listings, measured
instruction limits, lesson evidence bar). Their `obs_trunc` guardrail is also
sound: below 10,000 observation characters the loop "fabricates defects" —
truncated evidence produces confident wrong edits. The bundle's analogue:
never decide from compressed/truncated text without reading the original.

### Why not even maintainer-side, now

- Cost shape conflicts ADR-0005 (no automatic paid evaluation): at `--k 1` a
  task costs a reference rollout, two probes, composition, a final rollout and
  selection/judging, improver sessions on a frontier channel. The bundle's
  usage is already Opus/Fable-heavy; an always-on paid loop per task is the
  opposite of usage economy.
- Nothing to point it at yet: four of six shipped providers have no substrate
  or channel; the demo does not run on this OS; benchmark setup (pinned Bun,
  Docker images, Hugging Face downloads, ~1,143-task LAB stream) is a Linux
  rig, not a Windows maintainer tool.
- `refusal_probe.py` + F10 already cover the highest-risk surface (the
  always-loaded preamble) in bundle shape, with a stronger acceptance signal
  than trajectory contrast: raw replies scored by the executor, heuristic
  first pass, unrelated controls in F10.

### Verdict and revisit conditions

**Not bundled as a runtime; three zero-cost design-time patterns adopted natively in v8.68.0.**
Re-checked at upstream HEAD `6868817` (no commits since 2026-11-02; Windows demo fix PR #256
and security review #252/#253 still open): runtime/installer adoption remains rejected on
Windows breakage, narrow substrates, and ADR-0005 cost. Instead, v8.68.0 adopts three
zero-cost patterns natively: (1) `TOOLS/context_budget.py` (`SurfaceSpec`-style per-provider
rot gate wired into `release_gate.py` and doctor); (2) `TOOLS/lesson.py index` cue-indexed
lesson summary + `writing-skills`/`self-improvement` rules (form ladder, workspace fact vs
procedure, evidence-as-data); and (3) `TOOLS/refusal_probe.py --blind-compare` for anonymized
operator-triggered A/Bs. Revisit runtime adoption only if: (1) demo green on Windows at a
tagged release; (2) acceptance signal independent of the proposer — code checks or a
known-answer battery, per the Alulema postmortem, not trajectory vibes; (3) design-time,
maintainer-side only, explicit budget, ADR-0005 intact; (4) a substrate/channel story for
the providers actually shipped. Paper-internal numbers above are from the abstract and
repo docs; they were not independently rerun (no Vertex/OpenCode setup was built and no
model credits were spent for this evaluation).

## 2026-12-12 — Catalog freshness recheck (v8.68.0)

- **`firecrawl-mcp` (`3.40.0` vs `3.43.1`)**: `python TOOLS/audit_catalog_versions.py --verify firecrawl-mcp` returned `HOLD` (`tools/list 28 -> 28`; removed/renamed `firecrawl_find_tools`, added `firecrawl_research_lookup_protein`, schema bytes `96,708 -> 106,347`). Kept `3.40.0`.
- **`impeccable` (`3.6.1`/`4.1.3` vs `4.13.11`/`4.13.8`, engine `@impeccable/cli-windows-x64@0.1.46`)**: `python TOOLS/audit-impeccable-engine.py` PASSed well-formed/control fixtures and FAILED both malformed close-tag leak fixtures (`malformed-script`, `malformed-style`). Security hold kept.
- **`superpowers` (`7.0.2` vs `7.1.0`) & `ponytail` (`5.3.3` vs `5.4.0`)**: Checked GitHub compares (`v7.0.2...v7.1.0`, `v5.3.3...v5.4.0`); both upstream releases modify files carrying UABS security/compaction deltas (`helper.js`, `hooks/session-start`, `.hermes-plugin/plugin.yaml`, Cursor adapter) or add unverified workflows (`/ponytail-task-to-pr`). Kept audited patched pins `7.0.2` / `5.3.3`; Codex defaults to canonical-only skills in `~/.agents/skills/`.
- **`mattpocock/skills` (`f72828b` / `b2fb441` vs `8497ce4`)**: Checked 8 upstream commits since the pinned snapshot; changes outside `tdd` mock-drift and `grilling` verification are in skipped/absorbed skills (`wayfinder`, `ask-matt`, `domain-modeling`). Pin kept.

## 2026-12-24 — houseCARL 2.2.1 -> 2.2.3 (offline archive)

Follows the Skyrim Forge pin. Release zip from `Avick3110/houseCARL`, 18,475,968 bytes, SHA-256 equal to
GitHub's digest and to the Forge pin; GPL-3.0; 307 entries, none of the 301 in 2.2.1 is gone. The server was
started and its tool list measured: 30 tools, 216,039 bytes; Lean 27 tools, 177,601 (18% less); ReadOnly
17 tools, 118,411 (45% less). Verdict: adopted.

## 2026-12-25 — Context7 4.9.19 -> 4.9.20

`python TOOLS/audit_catalog_versions.py --verify context7` started both servers and compared them: PASS, the
same 2 tools. Verdict: adopted.
