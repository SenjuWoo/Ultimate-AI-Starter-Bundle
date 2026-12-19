---
name: game-modding
description: "Game modding without an owner forge: Paradox, Unity/BepInEx, Unreal/UE4SS, Starfield, and 20+ titles."
---

# Modding any game other than Skyrim

Read `references/MODDING-LAWS.md` before the first write. It is not optional:
it carries ownership and versioning (Git with a tag per release; snapshot folders only for existing
snapshot projects), the evidence ladder, and the never-invent rules that every game below depends on.

For a new or messy project, read `workspace-organization` (`references/mod-workspace-organization.md`) before the first
write. Run `TOOLS/workspace_doctor.py <root>` before reorganizing anything; a
FOMOD package root and every game/binary asset are path-dependent. Before a
public release, read `mod-presentation` and run
`TOOLS/presentation_check.py <root> --kind <character|armor|environment|animation|tool>`.

For Skyrim use the `skyrim-*` skills instead -- they are deeper and this
skill deliberately does not duplicate them. If they are not installed, the
bundle's Skyrim pack is off on this machine: run the bundle's
`START-HERE.bat -Packs skyrim` yourself (path in the machine map, if present).
It adds those skills plus Skyrim Forge and houseCARL. Use the Forge MCP/CLI
immediately; only a host restart is needed to index the new skills, and that is
the one step you may ask the user to do.

## Look up the route before you build

Before blind binary recon or a custom hook, shader or proxy:

1. Query Context7 for `/senjuwoo/reverse-this` (max 3 calls per turn) when the
   host has it; if it returns "not found", read the local encyclopedia at
   `%ENCYCLOPEDIA_ROOT%` (default `<reverse-this kit>\encyclopedia`).
2. Read `ROUTING.md` and take the lowest tier that can deliver the behavior.
   A higher tier is more expensive, more fragile and harder to verify.
3. Tier 4-6 needs `docs/CONTRACT.md` and a passing offline harness before a
   live game executable. Tier 6 starts with `game-mashup-passthrough`.

`references/MODDING-LAWS.md` carries the full ladder, the first-slice gate,
the three-agent split and the post-mortem encyclopedia sync.

## Pick the family first

| Game family | Skill |
|---|---|
| Paradox grand strategy | `references/paradox/GUIDE.md` (sub-guides in `references/paradox/references/`) |
| Unity / BepInEx / Harmony | `references/unity/GUIDE.md` (sub-guides in `references/unity/references/`) |
| Unreal Engine / UE4SS | `references/unreal/GUIDE.md` (sub-guides in `references/unreal/references/`) |
| Starfield (Fallout 4 has an owner forge, below) | `references/bethesda/GUIDE.md` (`references/bethesda/references/starfield.md`) |
| Has an owner forge (Skyrim, Cyberpunk 2077, Fallout 4, GTA V, Marvel Rivals, Monster Hunter, Risk of Rain 2, Roblox, Minecraft NeoForge, RimWorld, Saints Row 3/4, VRChat avatars) | the forge registry in `ai-tooling-stack`; use the forge's own skill and CLI |

## Games covered here

| Game | Reference |
|---|---|
| Fallout 4 | owner forge Fallout4-Forge: `f4forge`, skill `fallout4-forge`; `references/bethesda/references/fallout4.md` only while the forge is not installed |
| Cyberpunk 2077 | owner forge Cyberpunk Forge: `cpforge doctor`, then `cpforge plan "<task>"`, skill `cyberpunk-forge`; `references/cyberpunk2077.md` only while the forge is not installed |
| The Witcher 3 | `references/witcher3-redkit.md` |
| Baldur's Gate 3 | `references/baldurs-gate3.md` |
| Divinity: Original Sin 2 | `references/divinity-original-sin2.md` |
| Factorio | `references/factorio.md` |
| Terraria | `references/terraria-tmodloader.md` |
| Project Zomboid | `references/project-zomboid.md` |
| Don't Starve Together | `references/dont-starve-together.md` |
| Noita | `references/noita.md` |
| Garry's Mod | `references/garrys-mod.md` |
| Slay the Spire | `references/slay-the-spire.md` |
| Barotrauma | `references/barotrauma.md` |
| Cities: Skylines II | `references/cities-skylines2.md` |
| BeamNG.drive | `references/beamng.md` |
| Arma 3 | `references/arma3.md` |
| DayZ | `references/dayz.md` |
| Space Engineers | `references/space-engineers.md` |
| Mount & Blade II: Bannerlord | `references/bannerlord.md` |
| No Man's Sky | `references/no-mans-sky.md` |
| Stardew Valley (SMAPI) | `references/stardew-valley.md` |

If the game is not listed, read `references/game-mod-unknown-game-fallback.md`
and do not guess an API.

For installed-game/engine discovery, local sprite processing, gameplay video
editing or field-note lookup, use `universal-modder`. Its CLI complements these
engine references; it does not replace their version or release gates.

## Cross-game workflow

| Task | Reference |
|---|---|
| Start a new mod or major feature | `references/game-mod-development.md` |
| Repair, modernize, or extend an existing mod | `references/game-mod-reworking.md` |
| The game or loader is unfamiliar | `references/game-mod-unknown-game-fallback.md` |
| Resolve a version-sensitive fact from installed truth | `references/game-mod-facts.md` |
| Cross-game error registry and lessons | `references/game-mod-memory.md` |
| Versioned workspace and rollback | `references/game-mod-versioned-workspace.md` |
| Read-only review of mod source | `references/game-mod-code-review.md` |
| Final release gate | `references/game-mod-ship-gate.md` |

## Engineering

| Task | Reference |
|---|---|
| Native / managed runtime plugins, loaders, hooks | `references/game-mod-native-plugin.md` |
| Data, reflection, script, config, runtime patches | `references/game-mod-runtime-patching.md` |
| Textures, meshes, materials, animation, audio, UI | `references/game-mod-assets.md` |
| Roots, manifests, dependencies, optional branches | `references/game-mod-packaging.md` |
| Dependency graph, load order, patch precedence | `references/game-mod-load-order-compatibility.md` |
| Startup failures, crashes, loader and script errors | `references/game-mod-crash-diagnostics.md` |
| Toggleable debug log and where each engine writes it | `reliability-engineering` (`references/observability-first/references/game-mod-logging.md`) |
| CPU, GPU, memory, I/O, startup cost | `references/game-mod-performance-profiling.md` |
The cross-game error registry is `references/ERROR-REGISTRY.json`; read it
before substantial repair, packaging, or release work.
