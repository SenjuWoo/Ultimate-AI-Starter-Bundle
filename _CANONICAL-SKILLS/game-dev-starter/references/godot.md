# Godot 4.8

Newest stable: 4.8 (10 December 2026). 4.7 still gets all fixes, 4.6 only security fixes; Godot has no long-term
version. C# needs the .NET build of the editor and the .NET 10 SDK. Read the project's own version first
(`config/features` in `project.godot`): opening an older project in a newer editor rewrites its files. `uabs engine`
refuses that (exit 3) until you add `--upgrade`; commit first, or point `GODOT_PATH` at the project's own version.

## Commands

Every line below was run on 4.8. Prefer `uabs engine`: it runs them, reads the log and prints only the verdict.

| Need | Command | What the exit code hides |
|---|---|---|
| All scripts, scenes and resources load | `uabs engine check <project>` | see the two traps below |
| Import after a fresh clone | `godot --headless --path <dir> --import` | exits 0 and says nothing about a broken script |
| Tests | `uabs engine test <project>` (GUT, gdUnit4 or `tests/run.gd`; includes `check`) | a script error inside a passing run |
| Export | `uabs engine build <project> --out <folder>`; raw: `godot --headless --path <dir> --export-release "<preset name>" <absolute file>` | **exits 0 with a broken script in the game**; a wrong preset or a missing folder does exit 1 |
| Run what the player runs | `game.exe --headless --quit-after 60 --log-file <file>` | read the file for `SCRIPT ERROR` |
| Pictures | `uabs engine shot <project> --out <folder> [--scene res://x.tscn]`; raw: `godot --path <dir> --write-movie <abs>.png --fixed-fps 30 --quit-after 90` | opens a window for a moment; with `--headless` there is no picture. The size is the project's window size: `--resolution` does not change it |
| Speed | `--print-fps`, `--gpu-profile`, `--benchmark-file <json>` (editor builds) | |

**Trap 1: `--check-only --script x.gd` lies about autoloads.** It reads one file without the project running, so a
correct script that uses an autoload ends in `Identifier not found` and exit 1. Use `uabs engine check`.
**Trap 2: `--quit` and `--import` exit 0 when the main scene or a script does not load.** Judge by the log.
**Trap 3: a timeout on `godot` from PATH ends only the `.cmd` launcher**; the engine keeps rendering. In your own scripts
start it with `Popen` and end the tree (`taskkill /PID <pid> /T /F`), or use `uabs engine`, which does.
**Trap 4: a borderless window parked off-screen does not take the size you ask for**, so frame times and captures come out
at another resolution. Read `root.get_texture().get_size()` and report it, or render into a `SubViewport` of the wanted size.
Shaders compile only with a window: a shader error shows in `shot`, never in a headless run. The shader baker is an
export preset option and does not run in a headless export; make the release that needs it from a normal export.

A test script without any addon (`tests/run.gd`), run with `-s`. Godot compiles it before the autoloads exist, so it may not
name a class that uses one (`Identifier not found`): get that class with `load()` inside `_initialize()`, as below, or use GUT.

```gdscript
extends SceneTree
func _initialize() -> void:
	var level: Node = load("res://level.tscn").instantiate()
	root.add_child(level)
	for i in 30:
		await physics_frame
	var player: Node3D = level.get_node("Player")
	var ok := player.position.y < 0.0
	print("the player has started to fall: ", ok)
	quit(0 if ok else 1)
```

## What changed: habits from older versions that now fail

| Since | Do | Not |
|---|---|---|
| 4.8 | `ProjectSettings.get_global_class_list()` to find a `class_name` | `ClassDB.can_instantiate` for script classes |
| 4.8 | leave Alt+Enter alone: it toggles fullscreen by itself | a second handler for it |
| 4.8 | build editor main screens as an `EditorDock` | `get_editor_main_screen()` |
| 4.8 | `Image.compress(..., profile)` | the `astc_format` argument |
| 4.8, new projects | expect no gamepad input while the window is in the background | input tests on an unfocused window |
| 4.7, new projects | stretch mode is `canvas_items`, aspect `expand` | assuming `disabled` |
| 4.7 | `InputEvent.DEVICE_ID_KEYBOARD` / `DEVICE_ID_MOUSE` | `event.device == 0` |
| 4.7 | assign the whole packed array to run its setter | `arr[i] = x` and expecting the setter |
| 4.7 | `return` in an override whose base has a typed return | leaving it out |
| 4.6, new projects | Jolt physics and Direct3D 12 on Windows | assuming GodotPhysics3D and Vulkan |
| 4.6 | set `MeshInstance3D.skeleton` yourself in code | relying on `..` |
| 4.6 | scenes without `load_steps`; node ids are saved | writing `load_steps` by hand |
| 4.4 | commit the `.uid` file beside every script and shader, move them together | `*.uid` in `.gitignore` |

Ignore `.godot/` in Git. `.tscn` and `.tres` put each object property on its own line since 4.8: parse them with the
engine, not with one-line patterns.

## Making it good

- Text files are the project: write `.tscn`, `.tres` and `.gd` directly, then `uabs engine check`, then `shot`.
- Type everything (`var speed: float`, `-> void`); a type error is found by the check, a wrong name at runtime is not.
- A release export prints no script error, and a call on a freed object can close the game with an empty log. Check an
  `--export-debug` build, and ship with `application/run/flush_stdout_on_print=true` so the last lines reach the file.
- A spatial shader with `render_mode unshaded` writes `ALBEDO` only: the engine drops `EMISSION`, so a marker or ID pass
  written there reads back black.
- Movement in `_physics_process`, input in `_unhandled_input`, one scene per thing, signals up and calls down.
- Live view and control: the `engine-godot` profile (`uabs mcp -Auto -Path <project>`) runs the project, reads scene
  trees and catches runtime errors. The GDScript language server listens on port 6005 and the debugger on 6006 while
  an editor is open.

## Tools (none is installed by default)

| Tool | Use | Note |
|---|---|---|
| `uvx --from gdtoolkit==4.8.0 gdlint <dir>`, `uvx --from gdtoolkit==4.8.0 gdformat --check <dir>` | style and simple mistakes | formatting rewrites files: commit first |
| [GUT](https://github.com/bitwes/Gut) | GDScript tests, JUnit report | take the release for your Godot version; its "latest" badge can point at an older line |
| [gdUnit4](https://github.com/godot-gdunit-labs/gdUnit4) | GDScript and C# tests, scene runner | needs `--ignoreHeadlessMode`; input tests need a window |
| [godot-cpp](https://github.com/godotengine/godot-cpp) 10.0.1 | native code | an extension built for 4.8 does not load in 4.7 |
| [setup-godot](https://github.com/chickensoft-games/setup-godot) | Godot in GitHub Actions | pin it by commit |

Skill packs worth a look for a long Godot project, not checked line by line here:
[GodotPrompter](https://github.com/jame581/GodotPrompter) (large, active, written for 4.3 and up) and
[godot-skills](https://github.com/EL4CTEO/godot-skills) (small, compiled against 4.8).

Assets: `assetforge engine-check <file.glb> --engine godot` proves a model loads. Godot makes mesh LODs by itself on
import. Migration pages: <https://docs.godotengine.org/en/4.8/tutorials/migrating/index.html>. Modding a finished
Godot game is another job: `game-modding`, `references/godot/GUIDE.md`.
