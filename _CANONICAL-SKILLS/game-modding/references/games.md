# Games: where the truth is, and what trips people up

One row per game without an owner forge. Read the row, then the linked source for the installed version; the ownership,
evidence and never-invent rules are in `MODDING-LAWS.md`. Links and loader states checked 2026-12-29.

## Own engines and data-driven games

| Game | Source of truth | Know before you start |
|---|---|---|
| The Witcher 3 | [REDkit docs](https://cdprojektred.atlassian.net/wiki/spaces/W3REDkit/) | Official REDkit is the route for new work; older script-merge mods are a separate, legacy format |
| Baldur's Gate 3 | [bg3.wiki](https://bg3.wiki/wiki/Modding), [Script Extender](https://github.com/Norbyte/bg3se) | UUIDs, stats fields and Osiris signatures come from the unpacked game, never from memory |
| Divinity: Original Sin 2 | [docs.larian.game](https://docs.larian.game/) | Definitive and Classic use different mod folders and editors. Baldur's Gate 3 LSX and Script Extender code does not carry over |
| Factorio | [API](https://lua-api.factorio.com/), [wiki](https://wiki.factorio.com/Modding) | Settings, data and control are three separate Lua stages: prototypes exist only in data, `script` only in control. The saved table is `storage` since 2.0 (before: `global`) |
| Don't Starve Together | the game's own `data/databundles/scripts.zip` | The shipped Lua is the API reference. Server, client and world generation run separately; single-player Don't Starve code does not match |
| Noita | [wiki](https://noita.wiki.gg/wiki/Modding) | Append to the game's Lua and XML instead of replacing files, or every other mod on the same file breaks |
| Garry's Mod | [wiki](https://wiki.facepunch.com/gmod/) | Each function has a realm (client, server, shared). Net messages from a client are untrusted input |
| Barotrauma | [content docs](https://regalis11.github.io/BaroModDoc/), Lua/C#: [LuaCs plugin](https://github.com/Luatrauma/LuaCsForBarotraumaPlugin) | The old `evilfactory/LuaCsForBarotrauma` repository is archived; development moved to the plugin above |
| Cities: Skylines II | [modding](https://cs2.paradoxwikis.com/Modding), [toolchain](https://cs2.paradoxwikis.com/Modding_Toolchain) | Code mod, UI mod, map and asset are four different projects; the toolchain installs from inside the game |
| BeamNG.drive | [docs](https://documentation.beamng.com/modding/) | Vehicles, levels, UI and Lua extensions each have their own folder at the ZIP root; clear the game's cache before judging a change |
| Arma 3 | [Bohemia wiki](https://community.bistudio.com/wiki/Documentation_Sources) | Check `requiredAddons`, the PBO prefix, command locality, and the scheduled or unscheduled environment |
| DayZ | [basics](https://community.bistudio.com/wiki/DayZ:Modding_Basics), [samples](https://github.com/BohemiaInteractive/DayZ-Samples) | `modded class` extends in place; script modules load in a fixed order and cannot see a later one |
| Mount & Blade II: Bannerlord | [official](https://moddocs.bannerlord.com/), [community](https://docs.bannerlordmodding.com/), [Harmony](https://github.com/BUTR/Bannerlord.Harmony) | Windows blocks downloaded DLLs: unblock them before debugging a module that "does not load" |
| Stardew Valley | [SMAPI](https://smapi.io/), [wiki](https://stardewvalleywiki.com/Modding:Index) | MonoGame, not Unity: SMAPI for C#, Content Patcher for data. Never replace `.xnb` files |
| Terraria | [tModLoader docs](https://docs.tmodloader.net/), [source](https://github.com/tModLoader/tModLoader) | A mod targets a tModLoader branch, not a Terraria version. The stable line builds from branch `1.4.5` |
| Starfield | [SFSE](https://github.com/ianpatt/sfse), [CommonLibSF](https://github.com/libxse/commonlibsf), [template](https://github.com/libxse/commonlibsf-template) | Record layouts differ from Skyrim and Fallout 4; the `Starfield-Reverse-Engineering` repository is archived |
| Slay the Spire, No Man's Sky, Project Zomboid, Space Engineers | their own page beside this one | Each has two generations whose mods do not mix |

## Paradox grand strategy

The script languages look alike and are not interchangeable: never carry a trigger, effect or scope from one title to
another. Start with the title's debug option (`-debug_mode` in the newer ones) and read `error.log` after every load.
Prefer additive files with your own namespace: `replace_path` drops the whole vanilla folder, also for other mods.

| Title | Wiki |
|---|---|
| Stellaris | https://stellaris.paradoxwikis.com/Modding |
| Crusader Kings III | https://ck3.paradoxwikis.com/Modding |
| Hearts of Iron IV | https://hoi4.paradoxwikis.com/Modding |
| Victoria 3 | https://vic3.paradoxwikis.com/Modding |
| Europa Universalis IV | https://eu4.paradoxwikis.com/Modding |
| Europa Universalis V | https://eu5.paradoxwikis.com/Modding |

Europa Universalis V has its own layout: a `.metadata/metadata.json` is required, and content goes under one of the three
top folders `in_game/`, `main_menu/` or `loading_screen/` (`<mod>/in_game/events/x.txt`, no extra `game/` level).

## Unity and Unreal titles

Start with the engine page (`unity/GUIDE.md`, `unreal/GUIDE.md`) for loader, runtime and tool reach.

| Game | Library and docs | Know before you start |
|---|---|---|
| Valheim | [Jötunn](https://valheim-modding.github.io/Jotunn/) | A prefab must be in `ZNetScene`, an item also in `ObjectDB`; saved state lives in the ZDO |
| Subnautica, Below Zero | [Nautilus](https://subnauticamodding.github.io/Nautilus/) | Two games, two builds of the mod |
| Lethal Company | [template](https://github.com/LethalCompanyCommunity/LethalCompanyTemplate), [LethalLib](https://github.com/EvaisaDev/LethalLib) | Network prefabs must be registered on host and clients, or players desync |
| Oxygen Not Included | [PLib](https://github.com/peterhaneve/ONIMods) | Base game and Spaced Out! differ: declare which one the mod supports |
| Kerbal Space Program 1 | [docs](https://wiki.kerbalspaceprogram.com/wiki/Main_Page/Documents), [API](https://anatid.github.io/XML-Documentation-for-the-KSP-API/) | ModuleManager patches instead of edited stock files; KSP 2 mods are unrelated |
| Palworld | [wiki](https://pwmodding.wiki/), [PalSchema](https://github.com/Okaetsu/PalSchema) | Large updates break UE4SS signatures and cooked assets; check the date of any layout you copy |
| Satisfactory | [SML docs](https://docs.ficsit.app/satisfactory-modding/) | Stable and Experimental are separate targets; build in the project's own Unreal version |
| XCOM 2 | [WotC Highlander](https://github.com/X2CommunityCore/X2WOTCCommunityHighlander) | Base game and War of the Chosen have separate SDKs and highlanders |
