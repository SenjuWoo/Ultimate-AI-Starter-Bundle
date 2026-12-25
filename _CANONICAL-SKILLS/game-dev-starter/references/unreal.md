# Unreal Engine 5.9

Newest: 5.9.0 (10 December 2026), no hotfix yet; the line before it ends at 5.8.4. The project names its engine in
`EngineAssociation` of the `.uproject`. Epic says Unreal Engine 6 (early access planned for the end of 2027) drops
Blueprints and the Actor framework; both stay in 5.x, so build for 5.x normally.

## Commands

Every line below was run on 5.9.0. Prefer `uabs engine`: one editor start writes a quarter megabyte of log, and it
prints only the verdict and the errors. `ED` is `<engine>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe`; paths are absolute.

| Need | Command | Good to know |
|---|---|---|
| Everything compiles | `uabs engine check <project>`; raw: `ED <x.uproject> -run=CompileAllBlueprints -unattended -nullrhi` | exit code = Blueprints with errors; the raw form also compiles every engine plugin's Blueprints |
| C++ | `<engine>/Engine/Build/BatchFiles/Build.bat <Name>Editor Win64 Development -Project=<x.uproject> -WaitMutex` | there is no separate syntax check |
| Edit assets and levels by script | `ED <x.uproject> "-ExecutePythonScript=<abs>.py" -unattended -nullrhi -nosplash -stdout -FullStdOutLogOutput` | full editor; exits 1 when the script fails. Without the last switch its `print()` lines are only in `Saved/Logs/<Name>.log` |
| Light asset scripts | `ED <x.uproject> -run=pythonscript "-script=<abs>.py" -unattended` | editor subsystems can be missing: use the form above when one is `None` |
| Tests | `uabs engine test <project> [--filter Project.Combat]`; raw: `ED <x.uproject> "-ExecCmds=Automation RunTests ^Project.;Quit" -ReportExportPath=<dir> -unattended -nullrhi -stdout` | name your tests `Project.<Area>.<What>`. Without `^` the filter matches anywhere, and dozens of Epic's tests contain "Project". A filter that matches nothing fails; picture tests must run without `-nullrhi` |
| Pictures, no window | `uabs engine shot <project> --out <folder> [--scene /Game/Maps/Main]`; raw: `ED <x.uproject> <map> -game -RenderOffScreen -ResX=1280 -ResY=720 -ForceRes -benchmark -fps=30 -benchmarkseconds=3 -dumpmovie` | frames land in `Saved/Screenshots/WindowsEditor/MovieFrame*.png`; the first ones show unfinished shaders and streaming. In Git Bash a raw `/Game/...` turns into a Windows path and the map is not found: run it in PowerShell |
| The game itself | `uabs engine build <project> --out <folder> --cores 8`; raw: `RunUAT.bat BuildCookRun -project=<x.uproject> -platform=Win64 -clientconfig=Shipping -build -cook -stage -pak -archive -archivedirectory=<dir>` | a Blueprint-only project packages without `-build` and without a compiler, until its plugins differ from the engine's defaults: then it needs both, and `uabs engine` adds `-build` itself; the first cook compiles shaders on every core unless `--cores` limits it |

`-ExecutePythonScript` switches Python on by itself; for Python inside an editor you open normally, enable
`PythonScriptPlugin` in the `.uproject`. The engine's Python is 3.13. A new level by
script: `unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level("/Game/Maps/Main")`, actors through
`EditorActorSubsystem`, then `EditorAssetLibrary.save_directory("/Game")`.

**Compiler.** 5.9 takes Visual Studio 2026 (14.50.35723 or newer in the 14.50 line) or 2022 (14.44.35211 or newer) and
**refuses 14.51** (it miscompiles) and 14.39 to 14.43. The folder name can show an older number than the compiler in it;
UnrealBuildTool prints which one it picked. The allowed list: `Engine/Config/Windows/Windows_SDK.json`.
**Code navigation.** `Build.bat -mode=GenerateClangDatabase -project=<x.uproject> <Name>Editor Win64 Development
-OutputDir=<project>` writes `compile_commands.json` for clangd; without `-OutputDir` it lands in the engine folder.

## The editor's own MCP server: useful, and open

An open 5.9 editor serves MCP at `http://127.0.0.1:8000/mcp` (profile `engine-unreal`). It has no password, any program
on the PC can reach it, and one of its toolsets runs PowerShell. Take that one away in `Config/DefaultGame.ini`:

```ini
[/Script/ToolsetRegistry.ToolsetRegistrySettings]
+BlockedNames=ShellToolset
```

Tried on 5.9.0: without the line a call to `ShellToolset.RunShellCommand` ran; with it the server answers "not found" and
the other toolsets stay. `SlateInspectorToolset` can still click and type in the editor, its console included: block it the
same way when nothing drives the editor's windows. To have no server at all: Editor Preferences, Model Context Protocol,
Auto Start Server off. Do not turn toolset plugins off in the `.uproject` for this: `ShellToolset` alone comes back through
`AllToolsets`, and without `AllToolsets` a Blueprint-only project needs a C++ compiler to package.

The server starts with the editor; command-line runs (`-run=...`) do not start it. `ModelContextProtocol.GenerateClientConfig <ClaudeCode|Codex|Cursor|...>` in the
editor console writes a client's entry. Epic's own guide for agents:
[unreal-engine-skills](https://github.com/EpicGames/unreal-engine-skills-for-claude-code-plugin) (MIT).

## What changed: habits from older versions that now fail

| Since | Do | Not |
|---|---|---|
| 5.9 | `OnActivated` / `OnDeactivated` in Mover layered moves and modifiers | `OnStart` / `OnEnd` overrides: they compile and may never be called |
| 5.9 | `r.Lumen.HardwareRayTracing` alone | the per-feature Lumen hardware switches |
| 5.9 | `r.LightCulling.*` | `r.MegaLights.MinSampleWeight`, `.LightAttenuationFalloff` |
| 5.9 | Python 3.13 wheels | wheels built for 3.11 |
| 5.8 | cooked output lives in the Zen store | looking for loose cooked files |
| 5.1 | `-ReportExportPath` | `-ReportOutputPath`: still read, with a warning |
| 5.5 | import FBX and glTF through Interchange | `FbxImportUI` options, which may be ignored |
| any | enable `StateTree`, `MovieRenderPipeline`, `PythonScriptPlugin` yourself | assuming they are on; `PCG` is |

## Making it good

- Nanite for static geometry, Lumen for light, virtual shadow maps for shadow: change a default only for a measured reason.
- Gameplay in C++ base classes with Blueprint children; numbers in data assets; `UPROPERTY` on every object pointer.
- `Unreal Insights` (`UnrealInsights.exe`) before cutting anything; GPU time first, then game thread.
- Movies: Movie Render Queue from the command line: `ED <x.uproject> <map> -game -LevelSequence=<path>
  -MoviePipelineConfig=<path>` (plugin `MovieRenderPipeline`, needs a real GPU; not run here).
- Does the packaged game start? `<out>/Windows/<Name>.exe -nullrhi -unattended -nosound -stdout -FullStdOutLogOutput
  "-ExecCmds=quit"`: no window, exit 0, and the log shows `Bringing World <map>` and `Engine is initialized`.

Assets: `assetforge engine-check <file.glb> --engine unreal` proves a model imports. Modding a finished Unreal game is
another job: `game-modding`, `references/unreal/GUIDE.md`.
