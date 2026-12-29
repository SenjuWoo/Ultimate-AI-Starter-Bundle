---
name: unreal-mod-frameworks
description: Unreal Engine 4/5 mods via UE4SS, Lua and C++ hooks, generated SDKs, reflection, and packaged pak/utoc content.
---

# Unreal Engine mod development

Read `../MODDING-LAWS.md` before the first write. Palworld, Satisfactory and XCOM 2 have a row in `../games.md`; Marvel
Rivals belongs to its forge (`ai-tooling-stack`).

Resolve exact Unreal/game/UE4SS versions, installation layout, generated SDK,
mapping files, signatures, and whether the task belongs in Lua, C++, Blueprint,
cooked assets, or data.

Never invent reflected properties or hook signatures.

## Tools and how far they reach (December 2026)

The engine version is in the properties of `<Game>-Win64-Shipping.exe`. `.pak` alone is the older container; `.utoc` and
`.ucas` beside it are IoStore, which pak tools cannot read. Cooked assets without property names need a mappings file
(`.usmap`), which UE4SS writes from the running game.

| Need | Tool | Reaches |
|---|---|---|
| Lua and C++ mods, SDK and mappings dump | UE4SS 4.0.0 | up to 5.8; 5.9 only in its `experimental-latest` build |
| Browse and export assets | FModel | 5.9 needs a current QA build, not the November release |
| The same from a script | CUE4Parse (.NET library) | up to 5.9 (release 1.2.2.202612) |
| Pack and unpack `.pak` | repak 0.2.3 | documented to 5.3; listed and unpacked every file of a pack made with 5.9 (tried); reads encrypted packs with a key, cannot write them |
| Pack and unpack IoStore | retoc 0.1.5 | up to 5.7; on a container made with 5.9 it stops with `failed to fill whole buffer` and writes nothing (tried) |
| Edit cooked assets | UAssetGUI / UAssetAPI 1.1.0 | up to 5.7, 5.8 fixes on the main branch |
| New assets | the editor in the game's exact version: cook, then pack only your files | a newer editor writes assets an older game rejects |

A mod pack loads after the game when its name ends in `_P`, from `<Game>/Content/Paks/~mods`.
Reverse THIS! brings most of these: `rethis tools <name>` says whether one is installed and what it is called here,
`rethis run <shim> -- <arguments>` runs it.
A tool that refuses a new game is usually behind, not broken: look for its newest build before writing your own.

Official sources:

- https://github.com/UE4SS-RE/RE-UE4SS
- https://docs.ue4ss.com/
