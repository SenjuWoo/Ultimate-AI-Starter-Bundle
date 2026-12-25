---
name: godot-mod-frameworks
description: Godot 3 and 4 game mods - PCK packs, GDRE Tools recovery, Godot Mod Loader, override.cfg, C# Godot games.
---

# Godot mod development

Read `game-modding` -> `references/MODDING-LAWS.md` before the first write: ownership and versioning, evidence
ladder and the never-invent rules apply here too. Making a new Godot game is another job: `game-dev-starter`,
`references/godot.md`.

## Know the game first

| Question | How to tell |
|---|---|
| Is it Godot? | a `.pck` beside the exe (starts with `GDPC`), or the pack is glued to the exe; `um scan` reads the version |
| Which version? | the pack header, or the first line of the game's log. Godot 4.7 and 4.8 write pack format 4: a tool that knows only format 2 or 3 cannot open it |
| Script or C#? | a `data_*` folder with `<Game>.dll` means C#: patch it like any .NET game (`references/unity/references/dotnet-harmony-patching.md` for the patch rules) |
| Encrypted? | GDRE Tools says so. It needs the key (`--key=<64 hex>`); look at the game's mod policy first |
| Where are the saves and logs? | `%APPDATA%\Godot\app_userdata\<Project>\`, or a folder named by the project |

## Read it

```
gdre_tools --headless --list-files=<game.pck or .exe>
gdre_tools --headless --recover=<game.pck or .exe> --output=<folder>
```

[GDRE Tools](https://github.com/GDRETools/gdsdecomp) rebuilds an editable project with readable scripts. Version 2.7.4
gave back a small game exported from Godot 4.8 whole: scripts (without their comments), scene and project loaded again in
the 4.8 editor. Open the recovered project in the editor version the game was made with. Recovered code
is for reading and patching: never publish it. With Reverse THIS! installed the tool is there already:
`rethis run gdre -- --headless --recover=<file> --output=<folder>` (absolute paths).
[GodotPckTool](https://github.com/hhyyrylainen/GodotPckTool) lists, extracts and adds files, format 4 included.

## Change it, least invasive first

1. **The game's own mod support** (workshop, a `mods` folder): always the first choice.
2. **[Godot Mod Loader](https://github.com/GodotModding/godot-mod-loader)** when the game or its community uses it. A mod
   is a zip in `mods/` with a manifest; script extensions hook methods. Version 7.0.1 says it supports 4.1 to 4.3:
   on a newer game, prove it loads before building on it.
3. **A pack that overrides files**: `ProjectSettings.load_resource_pack("res://mod.pck")` puts your files over the ones
   with the same path. Make the pack with the matching editor (`--export-pack "<preset>" mod.pck`) and only your files.
   Something has to call it: a mod loader, or step 4.
4. **`override.cfg` beside the exe** changes project settings without touching the game, and starts a script of yours that
   lies there as a plain file. Tried on a game exported from 4.8, with `loader.gd` and `mod.pck` beside the exe:

   ```ini
   [autoload]
   Loader="*res://loader.gd"
   ```

   and in `loader.gd` (`extends Node`): `func _init(): ProjectSettings.load_resource_pack("res://mod.pck")`. An autoload
   that lies only inside `mod.pck` is not found: nothing has loaded the pack yet. A game can switch `override.cfg` off
   (`application/config/disable_project_settings_override`).
5. **Replacing the game's own pack** breaks with every update and every other mod: only for personal tests.

## Prove it

- The game's log shows your autoload or extension starting, and no `SCRIPT ERROR` with your path.
- Run your pack's scripts in the matching editor first: `uabs engine check <mod project>`.
- Record the change in the running game (`eyeproof record`), then test with an old save and without the mod.

## Traps

- A resource saved by a newer editor does not load in an older game. Match major and minor version.
- GDScript 1 (Godot 3) and 2 (Godot 4) are different languages.
- A `class_name` your mod declares can collide with one of the game: prefix it.
- `extends "res://path.gd"` keeps every function you do not override; copying the whole file breaks other mods.
