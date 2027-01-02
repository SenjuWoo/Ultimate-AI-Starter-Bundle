<!-- Ultimate AI Starter Bundle v9.15.0 -->
# Ultimate AI Starter Bundle v9.15.0

<div align="center">

![Ultimate AI Starter Bundle: the bundle's blue six-dot mark beside the tagline 'One installer gives every AI coding app on Windows the same skills, tools and project knowledge', the line 'Skills load on demand; optional MCPs stay parked' and the chips six AI apps, on-demand skills, live doctor and hash-gated](docs/presentation/hero.png)

[![CI](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle/actions/workflows/ci.yml/badge.svg)](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/SenjuWoo/Ultimate-AI-Starter-Bundle?color=7c9cff)](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle/releases/latest)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-9db0e8)](#install-in-three-steps)
[![PowerShell 5.1](https://img.shields.io/badge/PowerShell-5.1%2B-c5d2f5)](#install-in-three-steps)
[![Python 3.12-3.15](https://img.shields.io/badge/python-3.12%E2%80%933.15-9db0e8)](.github/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-7c9cff)](LICENSE)

**[Install](#install-in-three-steps)** · **[Apps](#supported-apps)** · **[What you get](#what-you-get)** · **[Add-ons](#add-ons-stay-independent)** · **[How it is checked](#verified-not-claimed)** · **[Docs](#documentation)** · **[Changelog](CHANGELOG.md)**

</div>

One installer that gives every AI coding app on Windows the same skills, tools and
project knowledge — so a fresh chat already knows how you work and where your
games, mods and tools live.

Workflow hints remain advisory. Creative work keeps its scope, tool discovery
uses verified owners and bounded local roots, and detailed inventories are read
when needed. Existing model choices and personal settings are preserved.

**What it is not:** another model, a hosted service, or a package manager for
other people's tools. It is the foundation those tools plug into.

## Install in three steps

1. Download **`…-Core.zip`** from the
   [latest release](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle/releases/latest)
   and unzip it. On a slow or restricted network use **Full-Offline** instead.
2. Double-click **`START-HERE.bat`**. If Windows warns, choose *Run*; allow
   administrator rights if asked.
3. Wait for **INSTALL COMPLETE**, then close and reopen your AI apps.

Requires Windows 10/11, an internet connection and at least one supported app.
The default install also adds a compiler suite (several GB); `-SkipBuildTools`
skips it.

| File | Pick it when |
|---|---|
| `…-Core.zip` | Normal connected install (~11 MiB). Payloads are fetched during install; same result as Full-Offline. |
| `…-Full-Offline.zip` | One file for an unreliable network (~110 MiB). Payload snapshots only — inference still needs your provider or a local model. |
| everything else | Checksums, build receipt, SBOM, attestation. Not needed to install. |

## Supported apps

Claude Code · Codex · Grok · Grok Bot · Kimi · Hermes · Google Antigravity. Each gets the
same skills and instructions in its own format; apps you do not have are skipped.
The instructions go in as plain text without marker comments; the installer
keeps track of its sections in an instruction ledger in its state folder
([details](docs/GUIDE.md#instruction-files-and-the-instruction-ledger)).

Install by hand: copy the file for your app from `INSTRUCTION-FILES/` (see its README).

| You want to | Do this |
|---|---|
| Update | Run `START-HERE.bat` again; it installs a newer release and keeps your settings. |
| Only some apps | `START-HERE.bat -Providers Claude,Codex` |
| Check the install | Run `START-HERE.bat` again; the last step prints PASS or the exact problem. |
| Verify by hand | `powershell -File TOOLS/Test-Installed-State.ps1` |
| Redo every step | `START-HERE.bat -Full` (a repeat install skips steps whose inputs and results are unchanged; the final check always runs) |
| Undo leftovers | `powershell -File TOOLS/Clean-StaleState.ps1 -Apply` (dry run without `-Apply`) |
| Uninstall | `UNINSTALL.bat` lists what would be removed; `UNINSTALL.bat -Apply` removes only what the bundle added and keeps your files ([details](docs/UNINSTALL.md)) |

## What you get

| | |
|---|---|
| **67 general skills per AI** | planning, review, debugging, modding routes, publishing, research — loaded only when a task needs them |
| **Base MCPs** | `context7`, `headroom`, `toolbox` everywhere; code-intel in the code profile |
| **Compilers** | Go, Rust, GCC, .NET, CMake/Ninja, Xmake, MSVC and the Windows SDK |
| **Verification** | pack gate, installed-state doctor, RTK routing, evidence rules |
| **`eyeproof`** | measures a picture, video or game window (size, colour, differences, counts, stutter, motion) so the AI proves what it sees; video needs FFmpeg |
| **`eyeproof model`** | checks a 3D asset from twelve sides: a picture pasted over simple geometry, smeared or stretched texture, holes, clipping, and skin that tears when it moves |
| **`uabs`** | one command for the pack's own tools: `uabs` in a new terminal lists them, `uabs doctor` checks the install |
| **`uabs engine`** | runs the installed Godot, Unity or Unreal Engine unattended on a project: does everything load, do the tests pass, what does it look like, does it build; only the verdict and the errors come back |
| **Project state** | `PROJECT-MAP.md`/`PLAN.md`/`STATE.md` templates, `uabs map check` and a deterministic task controller |
| **Intent handling** | prompts read loose wording for the goal, flag a mistake or better way before building, and preview one real sample before slow or hard-to-undo steps |
| **Free routes** | local models, free tiers and local asset generators; no paid component is required |

The installed-state doctor runs as the installer's last step. Here it is on a
live machine, with the companion registry after it:

![Terminal: the installed-state doctor accounts for the bundled skills in Claude, Codex, Grok, Kimi, Hermes and Antigravity, confirms the configured MCP launch paths exist, shows the toolbox, headroom and context7 registered in all six apps while serena stays project-scoped and no task-specific MCP is registered machine-wide, and ends with doctor PASS; the companion registry lists two forges it did not find with their GitHub repositories, then its summary counts](docs/presentation/screenshot-doctor.png)

## Add-ons stay independent

Forge families, Reverse THIS! and comfy-forge own their own code, releases and
doctors. The bundle only **discovers** them, and reports a source checkout and its
installed runtime as one owner:

```
python TOOLS/companion_registry.py --verify     # NOT_FOUND / DISCOVERED / INSTALLED_UNVERIFIED
python TOOLS/companion_registry.py --print-doctor skyrim-forge --json   # its doctor as argv + working directory
python TOOLS/graph_roots.py                     # code graphs that moved, fell behind or are missing
python TOOLS/graph_roots.py --refresh --dry-run # the repair plan; drop --dry-run to repair
python TOOLS/field_report.py <owner-id> --title "<what failed>"   # record a forge defect in that forge's folder
```

A forge that ships `uabs-companion.json` in its root registers itself: it is detected,
launchable by name and doctored with no bundle release, and its own description wins over
the bundle's row. An agent that learns anything about a forge it is only using that the next agent should not have
to rediscover (a defect included) drops one lesson file into that forge's `lesson-inbox/` folder and carries on;
the forge's own maintainer session reads that folder first and deletes each file once
folded in.

The base packs are automatic: the Skyrim pack is
`automatic when Skyrim or Forge is found` and the Reverse THIS! pack is
`automatic when its kit is found`; a missing owner is skipped. Nothing is installed twice,
and turning the pack off leaves the owner intact. Skyrim Forge and Reverse THIS!
install their own **latest release** through their own installers when detected;
the bundle pins no version and never reimplements an owner's tools.

## Projects, skills and private settings

- `TOOLS/Initialize-Workspace.ps1` seeds a project with `PROJECT-MAP.md` (the
  structural map agents read before exploring: entry points, files, wiring,
  commands) and `uabs map check --root .` to verify its paths and coverage,
  `PLAN.md` (task table with IDs, dependencies, verification, evidence),
  `STATE.md` (goal, current task, next action, blockers), `VISION.md` and
  `WORKSPACE_OWNERSHIP.md`.
- With a task table present, a small controller answers "what next" without a
  model call: `next`, `status`, `resume [--fix]`, `handoff`. Its absolute path is
  recorded in `MACHINE-MAP.md`, so it works from any project folder.
  For a [small context window](docs/TASK-ROUTING.md#small-model-workflow), use
  `handoff --json` for the next task and `python TOOLS/task_route.py --brief --provider hermes --stdin`
  for matching skills and verification checks. Replace `hermes` with your app.
- Personal preferences live in `~/.uabs/profile/PROFILE.md`; generated paths live
  in `MACHINE-MAP.md`. Neither is published.
- Your model choices, instructions and configs are preserved; files are backed up
  before any change.

## Models

The starter ships **`deepseek/deepseek-v4.1-flash-1214`** at high
reasoning effort as the main model, and every Hermes model role follows it:
auxiliaries and delegation inherit the main model, and every MoA slot names
it; the MoA presets are defined but disabled. No free or utility side model
ships. Routing sorts by price with `require_parameters: true` and hardcodes no
provider list.

```
python TOOLS/refresh-provider-routing.py          # today's cheapest cache-read providers
python TOOLS/refresh-provider-routing.py --write <config>   # pin them (backup + atomic write)
```

Existing model choices are never replaced on upgrade, and there is **no fallback chain**: a silent downgrade is worse than a clear error. Shipped aliases are kept
and documented but are not recommendations: `hermes model v4.1-flash-1214`, `v4.1-flash`, `flash-1017`, `flash`,
`v4-pro`, `muse`, `gemini-flash`, `glm`, `grok`, `sol`, `opus`,
`nemotron-ultra`, `nemotron-ultra-nofree`; `local` is whatever your own LM Studio
serves, since the portable starter ships no machine-specific endpoint. Dated
prices and a worked cost example: [docs/HERMES-MODELS.md](docs/HERMES-MODELS.md).

## Verified, not claimed

A `PASS` means a command ran and its exit status was checked. The pack gate checks
skill trees, PowerShell parsing, offline hashes and upgrade fixtures; the doctor
re-hashes what each install receipt binds; the release pipeline builds twice and
requires identical bytes before publishing. `reviewer` claims from a model are not
evidence — `PLAN.md` evidence has to name a command, a revision and an exit code.

![Terminal: the manifest check verifies every recorded file with none missing or mismatched, the version check reports that all declared versions agree, the docs gate passes with 0 errors, and the leftover plan is a dry run that removes nothing](docs/presentation/screenshot-integrity.png)

## Documentation

| Document | Contents |
|---|---|
| [Reference guide](docs/GUIDE.md) | every install switch, provider wiring, what gets installed, troubleshooting |
| [Hermes models](docs/HERMES-MODELS.md) | dated prices, aliases, compression, caching |
| [Tool evaluations](docs/TOOL-EVALUATIONS.md) | what was evaluated, what was rejected, why |
| [Decisions](docs/decisions/) | the architecture rules this repository is held to |
| [Changelog](CHANGELOG.md) | release notes |
| [Notices](BUNDLED-TOOLS/THIRD-PARTY-NOTICES.md) | licences and attribution |

## Known limitations

- A few skills exceed the body-size budget; `TOOLS/audit_skills.py` names them.
- The knowledge graph cannot read Papyrus; use source search for `.psc`.
- Compatibility holds are deliberate: newer upstream is not automatically tested.
- Free model availability and prices change; the live catalog outranks any snapshot.
- Full-Offline carries payload snapshots, not every runtime or dependency cache.
- Parsing, packaging and protocol handshakes do not prove gameplay or GPU
  performance.

<a id="ownership"></a>

## Third-party components

This list includes redistributed code, fetched packages and catalog-only candidates.
**A listing does not mean installed or connected.** Evaluated versions, source
commits and compatibility holds belong in [CATALOG.json](BUNDLED-TOOLS/CATALOG.json).

| Catalog ID | Upstream project | Integration |
|---|---|---|
| `universal-modder` | [Universal Modder](https://github.com/rehan-remade/universal-modder) | Vendored CLI/source and routed guides; default install |
| `uabs-toolbox` | [UABS Toolbox](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle) | Bundle-owned; always-on find/describe/call, starts project tools on demand |
| `housecarl` | [houseCARL](https://github.com/Avick3110/houseCARL) | Offline payload; game/profile scope |
| `codebase-memory` | [codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp) | Offline payload; opt-in (`-Components codebase-memory`), `code-graph` profile |
| `headroom` | [Headroom](https://github.com/headroomlabs-ai/headroom) | Wheel/source; core MCP |
| `superpowers` | [Superpowers](https://github.com/obra/superpowers) | Vendored skills, installed as copies; Kimi loads the plugin, Claude and Grok with `-WithSuperpowersPlugin`, Codex with `-WithCodexNativePlugins` |
| `ponytail` | [Ponytail](https://github.com/DietrichGebert/ponytail) | Vendored skills and native plugins; off by default, `python TOOLS/ponytail_mode.py <mode> --apply` switches it on |
| `codeburn` | [CodeBurn](https://github.com/getagentseal/codeburn) | Default on-demand CLI |
| `last30days` | [last30days](https://github.com/mvanhorn/last30days-skill) | Engine behind `uabs recent "<topic>"`: what people said lately on Hacker News, GitHub, YouTube (with `yt-dlp`), Reddit and more; no key, cookies or hook; default install |
| `cli-anything-hub` | [CLI-Anything Hub](https://github.com/HKUDS/CLI-Anything) | On-demand hub of per-app agent CLIs (FreeCAD, Audacity, LibreOffice, Blender, GIMP, Godot, ComfyUI, browsers...); wheel 0.4.1 shipped, not installed by default; install only the harnesses you need |
| `impeccable` | [Impeccable](https://github.com/pbakaus/impeccable) | Vendored skill/detector; separately pinned CLI |
| `code-review-skill` | [Code Review Skill](https://github.com/awesome-skills/code-review-skill) | Vendored canonical skill |
| `obsidian-skills` | [Obsidian Skills](https://github.com/obsidianmd/obsidian-skills) | Five skills vendored as canonical skills; explicit `-WithObsidianSkills` only adds the rest (unpinned upstream clone); the plugin is not enabled, so nothing loads twice |
| `claude-mem` | [claude-mem](https://github.com/thedotmack/claude-mem) | Explicit -WithClaudeMem only |
| `playwright-mcp` | [Playwright MCP](https://github.com/microsoft/playwright-mcp) | Scoped browser MCP |
| `firecrawl-mcp` | [Firecrawl MCP](https://github.com/firecrawl/firecrawl-mcp-server) | Project-scoped web scraping MCP; needs `FIRECRAWL_API_KEY`, not registered without it |
| `perplexity-mcp` | [Perplexity MCP](https://github.com/perplexityai/modelcontextprotocol) | Credential-gated MCP |
| `context7` | [Context7](https://github.com/upstash/context7) | Core documentation MCP |
| `github-mcp-server` | [GitHub MCP Server](https://github.com/github/github-mcp-server) | Official offline binary; registered only where `gh` is not signed in |
| `serena` | [Serena](https://github.com/oraios/serena) | Code-intel / Hermes code profile; LSP navigation and symbol edits |
| `chrome-devtools-mcp` | [Chrome DevTools MCP](https://github.com/ChromeDevTools/chrome-devtools-mcp) | Scoped browser inspection |
| `shadcn-mcp` | [shadcn MCP](https://github.com/shadcn-ui/ui) | Matching project registry profile |
| `blender-mcp` | [Blender MCP](https://github.com/ahujasid/mcp-for-blender) | Editor profile; Blender/addon prerequisite |
| `godot-mcp` | [Godot MCP](https://github.com/Coding-Solo/godot-mcp) | Editor profile; Godot prerequisite |
| `mcp-for-unity` | [MCP for Unity](https://github.com/CoplayDev/unity-mcp) | Hermes `unity` and `creative` profiles; needs its own Unity package |
| `unity-mcp` | [Unity MCP](https://github.com/IvanMurzak/Unity-MCP) | Project package/generated executable prerequisite |
| `rtk` | [RTK](https://github.com/rtk-ai/rtk) | Default CLI; narrow routing |
| `omni` | [OMNI, now Contexere](https://github.com/fajarhide/contexere) | Catalog/evaluation only; not installed |
| `windows-mcp` | [Windows MCP](https://github.com/CursorTouch/Windows-MCP) | Manual opt-in; OFF by default |
| `freefall` | [Freefall](https://github.com/walidboulanouar/freefall) | Opt-in model-agnostic voice + screen agent MCP (Skydive alternative, MIT); OFF by default, invoked via toolbox or `-Enable freefall -Global` |
| `sequential-thinking` | [Sequential Thinking MCP](https://github.com/modelcontextprotocol/servers) | Opt-in (`reasoning` profile, `-Enable reasoning -Global`); 2.2.2, 2,801 schema bytes |
| `super-mcp-router` | [Super MCP Router](https://github.com/mindstone/Super-MCP) | Evaluated catalog entry; no default router wiring |
| `playwright-cli` | [Playwright CLI](https://github.com/microsoft/playwright-cli) | Default CLI; browser installation separate |
| `comfy-cli` | [ComfyUI CLI](https://github.com/Comfy-Org/comfy-cli) | Optional user-managed tool; not installed by default |
| `rea` | [REA](https://github.com/morluto/rea) | Optional pinned CLI; no global MCP or setup writes |
| `reverse-this` | [Reverse THIS!](https://github.com/SenjuWoo/reverse-this) | Optional standalone analysis workbench; reuses an existing discovered tool bench, no duplicate installation; source MIT, individual payload licenses apply |
| anti-slop | [miqdadbadjuber/anti-slop](https://github.com/miqdadbadjuber/anti-slop) | MIT rules filter against generic AI UI, filler copy and AI-shaped code (`rules/antislop.md` plus a CLI). Overlaps the bundled `impeccable` skill; use it as an extra filter. v3.2.21 checked 2026-10-16. |
| jevgrep | [dzhng/jevgrep](https://github.com/dzhng/jevgrep) | Hosted code-search CLI (`jg`) that answers repo questions through Jev and returns files plus verbatim excerpts; needs its own account. Serena plus grep, or the opt-in `codebase-memory-mcp`, answers that class of question locally. 0.8.0 checked 2026-10-16. |
| Caveman | [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman) | Voice/input compression with its own multi-agent installer and an optional routing layer. **Conflicts with this bundle's wiring**: its installer writes the same `SOUL.md` / `AGENTS.md` / skills / hooks / `settings.json` files this pack owns, and its routing layers repoint `ANTHROPIC_BASE_URL`. Evaluated 4.0.1 (Apache-2.0) 2026-10-16 — documented, not installed; see [evaluations](docs/TOOL-EVALUATIONS.md). |
| OmniRoute | [diegosouzapw/OmniRoute](https://github.com/diegosouzapw/OmniRoute) | Local free-tier gateway for CLI agents (`localhost:20128/v1`, 13 `setup-*` commands, RTK + Caveman compression inside). **Conflicts with this bundle's invariants**: it takes over provider endpoints and depends on stacked third-party free tiers, which the bundled `token-efficiency` skill rules out as a default. Evaluated 3.8.51 (MIT) 2026-10-16 — documented, not installed. |

Additional canonical payloads without separate tool-catalog entries:

| Payload | Upstream | Integration |
|---|---|---|
| `img2threejs` | [img2threejs/img2threejs](https://github.com/img2threejs/img2threejs) | Installed from its own repository (Windows: clone the release tag; macOS and Linux: `npx img2threejs install`); owned by AssetForge, not shipped in this bundle |
| AssetForge | [SenjuWoo/AssetForge](https://github.com/SenjuWoo/AssetForge) | Owns 2D/3D asset production, validation and engine export (MIT). Detected by the companion registry; optional providers (Blender, glTF-Transform, comfy-forge) are discovered, never installed by the bundle |
| `mattpocock/skills`, `addyosmani/agent-skills` | [mattpocock/skills](https://github.com/mattpocock/skills), [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) | Built in: twelve engineering guides adapted as references of `software-design`, `reliability-engineering` and `token-efficiency` (MIT, pinned; [notices](_CANONICAL-SKILLS/THIRD-PARTY-NOTICES.md)). Nothing to install; the install cleanup removes copies the old opt-in installer left |
| `awesome-gamedev-agent-skills` | [gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) | Optional engine pack (Apache-2.0, pinned `87a50af`, 2026-12-30). Not vendored and never installed by the bundle: the detector reports it, routing picks the engine, and [the review](docs/RECOMMENDED-GAME-DEV-SKILLS.md) covers install, precedence and removal |
| `skill-creator`, `build-mcp-server`, `build-mcpb`, `build-mcp-app` (folded into `writing-skills` and `build-mcp-server`) | [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official) | Selected cross-provider skills, not the entire marketplace |
| Hermes native Unity bridge | [CoplayDev/unity-mcp](https://github.com/CoplayDev/unity-mcp) | Existing Coplay editor backend, isolated in `unity`/`creative`; distinct from the IvanMurzak project route |

Skyrim Forge is the bundle author's product, released from
[SenjuWoo/SkyrimForge](https://github.com/SenjuWoo/SkyrimForge); the installer takes its latest release, verified by digest.
[Tool notices](BUNDLED-TOOLS/THIRD-PARTY-NOTICES.md) and
[skill notices](_CANONICAL-SKILLS/THIRD-PARTY-NOTICES.md) retain licenses,
credits and adaptation notes. The pack's MIT license does not relicense these
projects. Preserve upstream attribution when redistributing.

## Version

The version is in [VERSION.txt](VERSION.txt). Every release, with notes, checksums,
SBOM and attestation, is on the
[releases page](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle/releases).

## Licence

Original code and docs are [MIT](LICENSE); third-party payloads keep their own
terms — see the [notices](BUNDLED-TOOLS/THIRD-PARTY-NOTICES.md).

Starting a chat, planning a big job for another model to build, resuming after a
break or a usage limit, or handing a project to a newer model for a full audit? Copy one of the
[short cross-provider prompts](PROMPTS/README.md) and add your task.
