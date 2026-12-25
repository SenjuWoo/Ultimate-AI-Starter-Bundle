# Unity 6.7 LTS (6000.7)

Newest long-term version: 6000.7.1f1 (17 December 2026); 6.3 LTS is supported until December 2027, 6.6 no longer is.
Unity 7 is a public beta: not for a game you ship. Read the project's version in `ProjectSettings/ProjectVersion.txt`
and keep it unless the user wants the upgrade.

## Commands

Unity's own command line tool `unity` is the first route: it finds the right editor, passes the right flags and turns
the result into an exit code. Every line below was run with version 1.4.0 on 6000.7.0f1; `run`, `test`, `build` and all of
`uabs engine` again on 6000.7.1f1.

| Need | Command | Result |
|---|---|---|
| All scripts compile, assets import | `uabs engine check <project>`; raw: `unity run <dir> --no-tail --log-file <file>` | exit 6 and the `error CS` lines when a script is broken. **A picture, model, sound or material it cannot import exits 0** and is named in the log once, in the run that tries it; `check`, `test` and `build` keep naming it until it changes. A damaged `.obj` comes in empty and Unity says nothing |
| Run an editor method | `unity run <dir> --log-file <file> -- -executeMethod Class.Method` | `-batchmode`, `-quit` and `-projectPath` are added for you and refused after `--` |
| Tests | `uabs engine test <project>`; raw: `unity test <dir> --mode EditMode -o results.xml` | exit 8 = a test failed; exit 6 = no verdict (often a compile error) and no report |
| The game | `uabs engine build <project> --out <folder>`; raw: `unity build <dir> --target StandaloneWindows64 -o <folder>/Game.exe` | `--list-targets`, `--profile <name>` for a build profile |
| Editors | `unity editors`, `unity releases`, `unity install <version> --dry-run` | an editor is about 4 GB: ask first. Never `--resume` beside `--dry-run`: version 1.4.0 then installed the editor for real |
| Update the tool | `unity self-update` | its guides below follow its version |

The first run of a project builds its `Library` and takes minutes; later runs take seconds. A project open in an editor
cannot be used by a second one: drive the open editor instead.

## Drive the open editor

Once per project: `unity pipeline install --project-path <dir>` (package `com.unity.pipeline`, Unity 6.0 or newer). Then, always with
`--project-path <dir>`:

```
unity status --until-ready                 the editor is connected
unity command --query <word>               find a command; do not guess names
unity recompile                            compile and list the errors
unity command script eval --file <file.cs>  run C# in the editor (Windows PowerShell 5.1 breaks quotes in inline code)
unity command capture game_view --output-path shot.png
unity command console status               errors since the last look
```

An agent with a shell uses these directly. A host without one: `unity mcp configure <client>`. To hide the tools that
delete or run code, add `--exclude-annotations` and `destructive` by hand to the arguments of the entry it wrote, so the
server starts as `unity mcp --exclude-annotations destructive`; `configure` itself refuses that option. The third-party Unity-MCP of the
`engine-unity` profile stays as the alternative; Unity's older MCP server inside its AI Assistant package is retired.
A broken script opens the editor in Safe Mode, where the package does not load: fix the compile errors first.

## Unity's own guides, always current, no install

```
unity skill show                           the command line guide itself
unity skill show --skill unity-pipeline    driving the editor
unity skill show --skill create-ui         menus and HUD (also: light-scene, create-2d-physics, fix-3d-physics-collisions,
                                           urp-postprocessing, optimize-audio, migrate-birp-to-urp, project-auditor-fixes)
unity skill show --skill <name> --list     the files inside; --path <file> prints one
```

Read the one that fits before working in that area: they are written for the installed version. `unity skill install
<client> --local` copies them into one project; without `--local` they load in every chat of that client.

## What changed: habits from older versions that now fail

| Since | Do | Not |
|---|---|---|
| 6.7 | expect packages from OpenUPM and other unsigned sources to be blocked until `ProjectSettings/PackageManager.policy` allows them | adding a scoped registry and moving on |
| 6.7 | the Input System package | `UnityEngine.Input` in a new project |
| 6.6 | reset static fields when Play Mode starts (`[OnEnteringPlayMode]` or `[AutoStaticsCleanup]`): no domain reload by default | assuming Play starts clean |
| 6.6 | `Debug.isDebugBuild`, `UNITY_ENABLE_CHECKS`, `UNITY_INCLUDE_INSTRUMENTATION`; `IntPtr.Size` | `#if DEVELOPMENT_BUILD`, `#if UNITY_64` (both gone in 6.8) |
| 6.6 | `[SerializeField] Dictionary<K,V>` | a serializable dictionary wrapper |
| 6.6 | `[UxmlElement]` / `[UxmlAttribute]`; Cinemachine 3 | `UxmlFactory`, `UxmlTraits`; Cinemachine 2 |
| 6.5 | `GetEntityId()` and `EntityId` | `GetInstanceID()` stored in an `int` |
| 6.5 | `IJobEntity`, `SystemAPI.Query` | `Entities.ForEach`, `Job.WithCode`, `IAspect` |
| 6.5 | the editor log in `<project>/Logs/Editor.log` | the one in `%LOCALAPPDATA%` |
| 6.4 | URP or HDRP; custom URP passes through render graph | the built-in pipeline for a new game, `ScriptableRenderPass.Execute` |

Scripts run on Mono or IL2CPP, so no .NET 10 features; the CoreCLR back end 6.7 adds is experimental, not for a game you ship. An `Awaitable` may be awaited once.
Upgrade pages: <https://docs.unity.com/en-us/engine/6000.7/manual/upgrade-guides/upgrade-guide-unity67>.

## Making it good

- Scenes and prefabs through the editor (`unity command`, or an editor script with `-executeMethod`), not by editing
  YAML. Merge conflicts: `UnityYAMLMerge` beside the editor.
- Assembly definitions for game, editor and tests, so tests run without the player code of other parts.
- `unity command diagnostics run_audit` (Project Auditor) and the profiler before cutting anything.
- Video: Unity Recorder does not work in batch mode; use an open editor.
- `Microsoft.Unity.Analyzers` finds Unity-specific C# mistakes; `dotnet format` or CSharpier formats.

Assets: `assetforge export <asset> --target unity`; a `.glb` needs the glTFast package (`com.unity.cloud.gltfast`).
Modding a finished Unity game is another job: `game-modding`, `references/unity/GUIDE.md`.
