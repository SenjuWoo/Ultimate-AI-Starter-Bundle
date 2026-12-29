---
name: ai-tooling-stack
description: "Tool & forge router: pick general AI tools or the owner forge for a game, asset, video, story, wallpaper, streaming, GPU or reverse-engineering task."
metadata:
  version: 7.7.0
---

# AI tooling stack

Pick the tools that do the job best and load only those. Resolve real paths with `tool-discovery`; a table entry is not
proof that a tool is installed, enabled or healthy. Preserve models, reasoning, trust, credentials and settings.

## General work (owned by this bundle)

| Task | First route |
|---|---|
| AI setup, workspace hygiene, settled project results | `project-intel`, `capability-profiles`, `tool-discovery` |
| Source navigation and impact | Serena + text search by default; codebase-memory only via the opt-in `code-graph` profile; index source, never asset or dependency trees |
| Current library/API documentation | Context7, else the vendor's primary docs |
| Judging a picture, UI, video, gameplay or 3D result | `visual-verification` with `eyeproof` (measures colour, gaps, counts, text, stutter, glitches, motion; records a game window) |
| Context and token management | `headroom`, `token-efficiency`; measure real usage, not schema bytes as billed tokens |
| Coding, tests, releases | `coding-discipline`, `verification-discipline`, `release-checklist`, authenticated `gh` |
| Specs, interfaces, deprecation, triage; diagrams | `software-design`; `diagram-design` (Mermaid, SVG or HTML, checked by its script) |
| Compilers, shared Python/Node | the bundle's prerequisite installer; reuse current tools, keep project pins |
| Free procedural assets: 3D, textures, images, music, sound, games | `game-dev-starter` (`references/free-creative-tools.md`), img2threejs (AssetForge-owned; on Windows clone its release tag into `~/.claude/skills` and `~/.agents/skills`, the npx installer is for macOS and Linux; for a hard subject raise its limits at init with `--max-per-pass`, `--max-total`, `--max-generations`); AssetForge and comfy-forge when installed |
| Unknown game: engine recon, sprites, gameplay video | `universal-modder` (`um`), then `game-modding` (`references/{unity,unreal,godot}/GUIDE.md`) |
| Make a game in Godot, Unity or Unreal | `game-dev-starter` (`references/{godot,unity,unreal}.md`); `uabs engine check <project>` (also `test`, `build`, `shot`) runs the real engine and reads its log |

## Specialist forges (separate public repositories)

Each forge ships its own skill, tools and updates. When a task is in its domain, use the forge's skill and CLI;
the bundle keeps no second copy. If the forge is absent, say which repository owns it (TOOL MISSING template in
`tool-discovery`), install it with its own installer when the user's task needs it, then use it.

| Domain | Repository (github.com/SenjuWoo/...) | Start | Find it |
|---|---|---|---|
| Skyrim SE/AE records, Papyrus, assets, load order | `SkyrimForge` (+ houseCARL) | bundle `START-HERE.bat -Packs skyrim`, or the Forge's `START-HERE.bat`; GUI launcher, MCP `skyrim-forge`; skills `skyrim-memory`, `skyrim-tooling-stack` (Forge vs houseCARL vs MCP), `skyrim-tool-router` | `SKYRIM_FORGE_ROOT`, `HOUSECARL_MCP` |
| Skyrim RaceMenu face from a photo / follower without the Creation Kit | `FaceForge` / `FollowerForge` | release download | the user's install |
| Risk of Rain 2 survivors, items, Thunderstore packages | `Risk-Of-Rain-2-Forge` | `forge.cmd doctor`, `forge guide`; skill `ror2-forge`; builds need no game | `ROR2_FORGE_ROOT` if set, else `UABS_TOOL_ROOTS` |
| Cyberpunk 2077 mods: redscript, CET Lua, TweakXL, ArchiveXL, RED4ext, Input Loader, Mod Settings, Audioware, REDmod, WolvenKit archives, new drivable cars and bikes, conflicts, patch API diffs, Nexus releases | `Cyberpunk-Forge` | `cpforge doctor`, then `cpforge plan "<task>"`; cars and bikes start at `cpforge knowledge vehicles`; skill `cyberpunk-forge`; needs your Cyberpunk 2077 install (REDmod DLC recommended); archive builds use the WolvenKit CLI from the Reverse THIS kit through `WOLVENKIT_CLI` (`uabs paths --fix` sets it) | `CYBERPUNK_FORGE_ROOT` if set, else `UABS_TOOL_ROOTS` |
| GTA V mods: ScriptHookV asi, SHVDN, Lua, Menyoo XML, RPF archives, models, maps/MLO, anims; GTA VI PC readiness | `Gta-Forge` | `gtaforge doctor`, then `gtaforge plan "<task>"`; skill `gta-forge` (its `Install.ps1`); needs your GTA V install | `UABS_TOOL_ROOTS` |
| FiveM / Cfx.re servers: scripts (ESX, QBCore, Qbox, ox), NUI, MLO and maps, vehicles, clothing, peds, weapons, whole servers | `FiveM-Forge` | `fivemforge doctor`, then `fivemforge plan "<task>"`; skill `fivem-forge` | `UABS_TOOL_ROOTS` |
| Marvel Rivals skin mods: recolors, retextures, material tints and glow, mesh edits (Blender + UE 5.3.2) | `MarvelRivals-Forge` | `mrforge doctor`, then `mrforge plan "<task>"`; skill `marvelrivals-forge` (`Install.ps1 -Skills`); needs your Marvel Rivals install with the ASI loader | `UABS_TOOL_ROOTS` |
| Fallout 4 mods: plugins and records, FO4Edit cleaning, Papyrus, F4SE plugins, BA2 archives, textures, NIF meshes, FOMOD, Nexus pages, crash logs | `Fallout4-Forge` | `f4forge` (every command prints JSON; `--json` accepted); skill `fallout4-forge`; needs your Fallout 4 install | `UABS_TOOL_ROOTS` |
| Monster Hunter Wilds mods: REFramework Lua, texture/armor/weapon/monster replacements, mod pak files, Fluffy Mod Manager archives, mods broken by a game update | `MonsterHunter-Forge` | `mhforge capabilities`; skill `monsterhunter-forge` (`Install.ps1` puts `mhforge` on PATH); the forge's `AGENTS.md` is the runbook | `UABS_TOOL_ROOTS` |
| NVIDIA GeForce on Windows: tensor-core unlock (RTX 40), measured overclock/undervolt tuning, presets, GPU benchmarks and stability evidence | `GPU-Forge` | `gpuforge doctor`, then `gpuforge plan "<request>"`; skill `gpu-forge`; `gpuforge capabilities` lists commands | `UABS_TOOL_ROOTS` |
| GTA VI save editing through Save Garage: outfits, playermodel swaps, body sliders, salon, money, items, garage, teleport, completion, previews | `GTA6-Save-Forge` | `gta6forge guide`, `gta6forge plan "<request>"`, `gta6forge doctor` (menu: `START-HERE.bat`); skill `gta6-save-forge` | `UABS_TOOL_ROOTS` |
| Wallpaper Engine wallpapers: living scenes from a still, interactive and shader wallpapers, scene.pkg study, previews, Workshop packages | `Wallpaper-Forge` | `wpforge` (every command prints JSON; follow its `next` line); skill `wallpaper-forge` | `UABS_TOOL_ROOTS` |
| Roblox games, Luau, Studio | `RobloxForge` | `Install.ps1` (installs one skill, `roblox-game-development`, carrying its specialist guides), `rbforge doctor --no-probe --json`, `rbforge docs search` | `ROBLOX_FORGE_ROOT` |
| Minecraft Java: NeoForge, Fabric, Forge (7 targets) | `Minecraft-Forge` | release ZIP + `.sha256`; `minecraft-forge doctor`; optional pinned MCPs via `minecraft-forge ai-tools` (Blockbench headless .bbmodel editing/animation + modding source lookup; bundle profile `game-minecraft`) | `UABS_TOOL_ROOTS` |
| RimWorld 1.6 and 1.7 (default 1.7) | `RimWorldForge` | `START-HERE.bat`, `rwforge doctor`, `rwforge capabilities`; skill `rimworld-forge` | `UABS_TOOL_ROOTS` |
| Darkest Dungeon 1 mods: enable-all patch, conflicts, sprites, saves, new heroes | `DarkestDungeon-Forge` | `ddforge doctor`, `ddforge capabilities`; skill `darkestdungeon-forge` | `DDFORGE_ROOT` if set, else `UABS_TOOL_ROOTS` |
| Saints Row: The Third / IV | `SaintsRowForge` | `START-HERE.bat`; `srforge doctor`; `AI-INTEGRATION.md`, `knowledge/` | `%LOCALAPPDATA%\SaintsRowForge` |
| VRChat avatar from Blender/XPS/MMD/VRM/Source | `AvatarForge` | release ZIP, `INSTALL-TOOLS.bat`; skill `avatarforge` | the user's install |
| Binary/app reverse engineering, game hooks, website API reconstruction | `reverse-this` (Reverse THIS!) | start with `sandbox/bin/re-triage.cmd <file-or-folder>`: it names the format and the installed analyzers to run; `Install-Modkit.ps1 -Doctor`; skill `reverse-engineering`; `reverse-api-engineer.cmd` for private web APIs | installed kit manifest |
| 2D/3D asset production, validation, game-ready meshes, voice lines and sound effects, engine export | `AssetForge` | start with `assetforge probe <file-or-folder>`: it reports triangles, textures, rig and budgets and prints the recipe to run; `mesh-convert` turns FBX/OBJ/USD/.blend into GLB; `assetforge engine-check <file.glb>` imports it into Godot headless; voice lines and sound effects: `run audio-voice` / `run audio-sfx` (after `audio-setup`), finish any audio with `run audio-process`, raster edits in GIMP with no window: `run gimp-cutout` / `run gimp-text` (the toolbox starts `gimp-mcp` for anything else), procedural PBR from Material Maker graphs: `run texture-procedural` (after `material-maker-setup`), collision proven in Godot's Jolt: `run mesh-collision` / `run physics-check`, level walkability: `run navmesh-check`, web GLBs: `run glb-web`, terrain heightmaps for Unreal/Unity/Godot: `run terrain-generate`, pinned helpers: `assetforge tool-setup gltfpack|terrain3d`, `export --target minecraft|godot|roblox`; release ZIP, `Install.ps1`; `assetforge doctor` | `UABS_TOOL_ROOTS` |
| Anima images on ComfyUI/SwarmUI, music (ACE-Step 1.5), checkpoint merges, tagged image folder to training archive, image-to-3D | `comfy-forge` | `TOOLS\image-stack.ps1 status`, then `install` / `generate`; datasets: `python TOOLS/anima_dataset.py inspect --images <folder>`, then build and `validate` (existing tags are kept); finished `.glb` goes to AssetForge via `TOOLS\game-ready.ps1`; songs and instrumentals: `TOOLS\music.ps1 check`, then `generate` (ACE-Step 1.5; weights via `TOOLS\Install-MusicModels.ps1`), finished in AssetForge with `audio-process` | `UABS_TOOL_ROOTS` |
| Finishing footage for viewers: reframe, loudness, captions and burn-in, platform exports, thumbnails, HTML titles to MP4, clip checks (freezes, stutter, cuts, silence) | `Video-Forge` | `videoforge doctor`, then `videoforge plan "<request>"`; `videoforge capabilities` lists commands; needs FFmpeg; asset video (loops, atlas frames) stays with AssetForge | `UABS_TOOL_ROOTS` |
| Stories, roleplay, visual novels, manga and living-world simulation from one line or one picture | `Story-Forge` | `storyforge doctor`, then `storyforge route "<request>"`; `storyforge serve` (or `StoryForge.cmd`) opens the local web app | `UABS_TOOL_ROOTS` |
| OBS Studio streaming and recording setups: profiles, scenes, encoder choice for the installed GPU | `OBS-Forge` | `Install.ps1 -List -Json` and `Verify.ps1 -Json -NoProbe` only read; needs OBS Studio 31+; the user runs `Install.cmd` from Explorer or a Start-menu terminal with OBS closed (an agent app's shell can write to a redirected AppData) | `UABS_TOOL_ROOTS` |
| Koikatsu / Honey Select 2 character cards from a prompt | `illusion-forge` | `Install.ps1`, `forge.cmd doctor`; skill `illusion-forge`; MCP `illusionforge mcp` scoped to the task | `UABS_TOOL_ROOTS`; games via `ILLUSION_KK_ROOT` / `ILLUSION_HS2_ROOT` |
| ReSkate (skate.) plugins, parks, maps, cosmetics | `reskate-forge` | `Forge.cmd doctor`, then `Forge.cmd plan "<task>"`; needs your own ReSkate Studio copy for compile steps | `UABS_TOOL_ROOTS` |
| Castle Crashers custom character (Painter Boss Paradise DLC) from a text idea | `pbp-studio` (PBP Studio) | `pbp-studio` (its `START.bat`) opens the local web app; needs SwarmUI with an Anima model and Flux.2 Klein; offline tests `python -m pytest` in its folder | `UABS_TOOL_ROOTS` |
| Niche unrestrained vision fallback ONLY after ~3 genuine frontier attempts hit a server block (never default `auxiliary.vision`, never general UI/OCR/code; local 9B hallucinates) | `hermes-vision-forge` | Parked in `uabs-toolbox` on-demand; CLI `start-vision` / `stop-vision` (`python hermes_vision.py status` / `stop`) | `UABS_TOOL_ROOTS` |
| Niche unrestrained explicit-description expansion ONLY after ~3 genuine frontier attempts hit a server block (never technical advice, never routine) | `backroom-forge` | Parked in `uabs-toolbox` on-demand (`backroom_consult` / `backroom_describe_image` / `backroom_verify_caption` / `backroom_status` / `backroom_stop`); skill `backroom-consult` | `UABS_TOOL_ROOTS` |
| Image-board (booru) search and download from the CLI | Grabber Woo Edit (`grabber-cli`) | its packaged agent skill `agent-skill/grabber-cli/SKILL.md`: `source list --json`, `-j` JSON-only stdout, exit codes 0/1/2 | `UABS_TOOL_ROOTS` |

Building a forge, or bringing an older one up to date: `references/forge-standard.md` is the bar (doctor,
routing, evidence tiers, reproducible release). Read it before designing the forge's CLI.

Quilt (loads Fabric mods) and other Minecraft loaders have no forge: use their docs (quiltmc.org)
and `game-modding`'s laws. A game with no forge uses `game-modding`.

A row can lag its forge. The installed forge is current: its own skill, `doctor`, `capabilities` and `guide`
win over this table, and a forge that ships `uabs-companion.json` is detected, launchable and doctored with no
row here at all (`uabs owners --verify` lists every owner on this PC).

A defect in a forge you are only using is its owner's to fix. Record it and carry on with a workaround:
`uabs report <owner-id> --title "<what failed>" --command "<cmd>" --expected ... --actual ...`
writes one lesson file into that forge's `lesson-inbox/` folder (`uabs lesson drop <owner-id> --title ...`
for anything else learned that the next agent using the forge should not have to rediscover). Working as the forge's own maintainer, run `uabs lesson inbox <owner-id>`
first and `uabs lesson done <file>` for each one you fold in.

A forge installer run from the Claude or Codex desktop app can land in that app's MSIX redirect
(`%LOCALAPPDATA%\Packages\<pkg>\LocalCache`), invisible to every other terminal: create AppData
folders through the guard in `references/forge-standard.md` or install from a Start-menu terminal.

An installed forge answers by name from any folder (`assetforge`, `skyrim-forge`, `ror2-forge`, `re-triage`,
`comfy-dataset`, ...): the `Owner forge commands` line of `MACHINE-MAP.md` lists the ones on this PC, and
`uabs paths --fix` rewrites them after a forge is installed or moved.

## Rules

The bundle is the general entry point; forges own their catalogs and updates and run independently. Read owner
receipts before downloading another copy. App venvs and pinned project SDKs are legitimate isolation; reuse a
compatible base runtime. Never overwrite an unknown external version or an edited payload to hide uncertainty.
Load only the task's profile and MCP. Diagnose a broken tool first; report a required host restart honestly.
