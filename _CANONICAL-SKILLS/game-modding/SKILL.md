---
name: game-modding
description: "Game modding without an owner forge: Paradox, Unity/BepInEx, Unreal/UE4SS, Godot, Starfield, and 20+ titles."
---

# Modding any game other than Skyrim

Read `references/MODDING-LAWS.md` before the first write. It is not optional:
it carries ownership and versioning (Git with a tag per release; snapshot folders only for existing
snapshot projects), the evidence ladder, and the never-invent rules that every game below depends on.

For a new or messy project, read `workspace-organization` (`references/mod-workspace-organization.md`) before the first
write. Run `uabs workspace <root>` before reorganizing anything; a
FOMOD package root and every game/binary asset are path-dependent. Before a
public release, read `mod-presentation` and run
`uabs page <root> --kind <character|armor|environment|animation|tool>`.

For Skyrim use the `skyrim-*` skills instead -- they are deeper and this
skill deliberately does not duplicate them. If they are not installed, the
bundle's Skyrim pack is off on this machine: run the bundle's
`START-HERE.bat -Packs skyrim` yourself (path in the machine map, if present).
It adds those skills plus Skyrim Forge and houseCARL. Use the Forge MCP/CLI
immediately; only a host restart is needed to index the new skills, and that is
the one step you may ask the user to do.

## Look up the route before you build

Before blind binary recon or a custom hook, shader or proxy, follow "Look up before you build" and the route ladder
in `references/MODDING-LAWS.md`: read the installed Reverse THIS! encyclopedia and take the lowest tier that delivers
the behavior. Tier 4-6 needs `docs/CONTRACT.md` and a passing offline harness before a live game executable; tier 6
starts with `game-mashup-passthrough`.

## Pick the page

| Game | Read |
|---|---|
| Has an owner forge (Skyrim, Cyberpunk 2077, Fallout 4, GTA V, FiveM, Marvel Rivals, Monster Hunter, Darkest Dungeon, Risk of Rain 2, Roblox, Minecraft NeoForge, RimWorld, Saints Row 3/4, VRChat avatars) | the forge registry in `ai-tooling-stack`; use the forge's own skill and CLI |
| Unity (BepInEx, Harmony, MelonLoader) | `references/unity/GUIDE.md` |
| Unreal Engine (UE4SS, pak, IoStore) | `references/unreal/GUIDE.md` |
| Godot 3 and 4 (a `.pck` file) | `references/godot/GUIDE.md` |
| Slay the Spire 1 or 2 | `references/slay-the-spire.md` |
| No Man's Sky | `references/no-mans-sky.md` |
| Project Zomboid | `references/project-zomboid.md` |
| Space Engineers 1 or 2 | `references/space-engineers.md` |
| Paradox titles (Stellaris, CK3, HOI4, Victoria 3, EU4, EU5), Starfield, The Witcher 3, Baldur's Gate 3, Divinity: Original Sin 2, Factorio, Don't Starve Together, Noita, Garry's Mod, Barotrauma, Cities: Skylines II, BeamNG.drive, Arma 3, DayZ, Bannerlord, Stardew Valley, Terraria, Valheim, Subnautica, Lethal Company, Oxygen Not Included, Kerbal Space Program, Palworld, Satisfactory, XCOM 2 | the game's row in `references/games.md` |
| Anything else | `um scan "<game folder>" --json` (engine, runtime, anti-cheat, loaders; `universal-modder`) and `re-triage <file-or-folder>` (what a file is and which installed analyzer reads it; `reverse-engineering`), then the engine page. Missing evidence means research first, never guessed files |

For installed-game/engine discovery, local sprite processing, gameplay video
editing or field-note lookup, use `universal-modder`. Its CLI complements these
engine references; it does not replace their version or release gates.

## Every mod

- Truth, in this order: the installed game and loader files, the framework source for that exact version, its docs, a
  known-good local mod, then community examples.
- One working slice in the running game first, then the rest. A loader that finds the mod proves nothing about what it does.
- After a game patch, compare the loader's file date with the game executable's: an older loader is the usual cause of a
  crash at start.
- Debugging starts from the last version that worked and the smallest set of changes since. Where each engine writes its
  log: `reliability-engineering` (`references/observability-first/references/game-mod-logging.md`).
- Reworking somebody's mod: list its features, options and optional integrations first and compare against that list at the
  end. Say why anything is gone.
- Test on a copy: an old save, the mod removed again, each optional dependency absent, and host plus client when the game
  has multiplayer.
- Assets: `assetforge probe <file>` reports triangles, textures, rig and budgets and names the recipe to run. Prove the
  result in the game with numbers: `eyeproof compare` from the same camera, `eyeproof model FILE --reference PICTURE` for
  every side, `eyeproof record out.mp4 --window "Title" --seconds 5` and then `video` or `track` for motion
  (`visual-verification`, `references/prove-it.md`).
- Generated patch sets: generate, parse every output, and count what each line matched. A filter that matches too much
  looks like success.
- Judge the final archive, not the staging folder: unpack it and check the roots, the manifest and that no secret, cache
  or source ledger is inside.
- A finding that holds beyond this project goes to the owner of the tool or page: `uabs lesson drop`.

| Task | Reference |
|---|---|
| Snapshot-based projects only: version folders and rollback | `references/game-mod-versioned-workspace.md` |
| Final release gate | `references/game-mod-ship-gate.md` |
