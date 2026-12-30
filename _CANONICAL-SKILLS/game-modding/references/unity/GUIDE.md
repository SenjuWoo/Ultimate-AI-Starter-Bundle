---
name: unity-mod-frameworks
description: Unity game mods via BepInEx, Harmony, MonoMod, IL2CPP or Mono. RimWorld and Risk of Rain 2 have their own forges.
---

# Unity / BepInEx / Harmony mod development

Read `../MODDING-LAWS.md` before the first write. Valheim, Subnautica, Lethal Company, Oxygen Not Included and Kerbal
Space Program have a row in `../games.md`. RimWorld and Risk of Rain 2 belong to their forges (`ai-tooling-stack`);
Stardew Valley is not Unity.

Determine Unity version, Mono versus IL2CPP, BepInEx build/game pack, target
framework, reference assemblies, Harmony/MonoMod versions, client/server
symmetry, and AssetBundle/Addressables behavior.

Do not mix Mono and IL2CPP templates.

## Tools and how far they reach (December 2026)

`GameAssembly.dll` beside the exe means IL2CPP; `<Game>_Data/Managed/Assembly-CSharp.dll` means Mono. The Unity version
is in the properties of `UnityPlayer.dll` and at the start of `Player.log`.

| Need | Tool | Reaches |
|---|---|---|
| Load plugins, Mono | BepInEx 5.4.23.6 | the stable line; Mono only |
| Load plugins, IL2CPP | BepInEx 6 bleeding-edge build, or MelonLoader 0.7.5 | BepInEx 6 has no stable release. No loader is proven on Unity 6000.7 yet, or on a game built with the experimental CoreCLR runtime |
| Read IL2CPP | Cpp2IL | release: up to metadata 106; Unity 6000.7 writes 112, which only its development build reads. Il2CppDumper stopped in 2024 and knows no Unity 6 |
| Read .NET code | `ilspycmd` (ILSpy 11.3 or newer) or dnSpyEx | any version. Decompile, do not open an unknown decompiled project in an IDE: project files can run code |
| Take assets out | AssetRipper 2.1.0 (whole project), AssetStudio by aelurum 0.20.0 (browse), UnityPy 1.25.4 (script) | AssetRipper documents up to 6000.4; from a game built with 6000.7 it took nothing (tried with 2.0.0), and UnityPy read that game's textures, sounds and meshes, but not the fields of its own scripts. It refuses files with Unity 6000.7 type trees (editor resources); UnityPy 1.26.2 reads those but crashed on 6000.6 files (2026-12-30), so stay on 1.25.4 |
| Put assets back | an AssetBundle built with the game's exact Unity version; AssetsTools.NET to edit in place | a bundle from another version often loads with pink or missing materials |

Reverse THIS! brings most of these: `rethis tools <name>` says whether one is installed and what it is called here,
`rethis run <shim> -- <arguments>` runs it, `rethis unity-export` takes assets out without a window.

A tool that refuses a new game is usually behind, not broken: look for its newest build before writing your own.

## Harmony

Read the exact method in the installed assembly first: overloads, generics and the declaring type decide whether a patch
binds. Never reuse a transpiler without comparing the IL it was written for. Set `priority`, `before` and `after` when
another mod patches the same method, and name your own Harmony ID so your patches alone can be removed.

Official sources:

- https://github.com/BepInEx/BepInEx
- https://docs.bepinex.dev/
- https://github.com/pardeike/Harmony
