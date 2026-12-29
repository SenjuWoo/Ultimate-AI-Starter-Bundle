---
name: game-dev-starter
description: "Game dev starter: build games and free 3D/texture/audio assets with Godot, Three.js, Blender, and local models."
---

# Game and app starter

This is the free-first route for a new project. It does not replace the
engine-specific modding skills: those are for changing an existing game. This
one gets a new game or app from an idea to a finished, tested build.

**Free means free.** The default path uses open-source runtimes, local
generators and CC0/public-domain assets. Do not add a paid API, a subscription
or a credit-card trial to make the starter work. If the operator explicitly
chooses a paid tool later, that is their choice; the baseline still runs.

## Pick the stack

| Target | Default | Why |
|---|---|---|
| 2D web game | **Phaser 4 + Vite** | MIT, browser-native, fast reload, easy Playwright smoke test |
| 2D desktop game | **Godot 4** | MIT, one editor for 2D/3D, exports Windows/Linux/macOS/web |
| 2D Python game | **Pygame CE** | LGPL-2.1, tiny dependency, good for tools and prototypes |
| 2D Lua game | **LOVE 11** | zlib, one folder, fast iteration |
| 3D game | **Godot 4** | MIT, scene tree, physics, animation, export templates |
| 3D game whose brief is top-end fidelity | **Unreal Engine 5** (or Unity 6) | free to use, not open source; Unreal takes 5% after a product's first $1M lifetime gross (EULA of 2026-12-10). Nanite, Lumen and MegaLights are not worth rebuilding elsewhere |
| 3D web | **Three.js** | MIT, runs on any modern browser, instancing and shaders |
| 3D Rust | **Bevy** | MIT/Apache-2.0, ECS, native and web |
| Desktop app | **Tauri 2 + React or Svelte** | MIT/Apache-2.0, small binary, OS webview |
| Web app | **SvelteKit** or **Next.js** | MIT, routing, SSR when needed |
| Python app/API | **FastAPI + HTMX** | MIT/BSD, one language, no SPA build step |
| Static tool/page | **plain HTML/CSS/JS** | no build chain, easiest to ship |

`assetforge engines` (when AssetForge is installed) lists the engines on this machine and how to turn on a live MCP
server for each: Unreal 5.9 ships its own (experimental, `http://127.0.0.1:8000/mcp`), Unity and Godot use pinned
packages. Driving the running editor beats editing scene files blind.

Use the engine the operator already knows when it can deliver the brief.
Do not scaffold three stacks to avoid choosing. Pick one, list the rejected
options in one line, and start.

## Asset production has an owner

When AssetForge is installed (`assetforge doctor` answers), it owns asset
production, validation and export: GLB/image pipelines, engine export and provider
checks. This skill then plans the asset family and the project layout; it does not
re-implement converters. The bundle only detects it - see
`uabs owners` and the README table.

## Godot, Unity or Unreal: read one page first

`references/godot.md`, `references/unity.md` or `references/unreal.md`: the current version, commands proven on it,
habits from older versions that now fail, tests, tools and the maker's own agent guides. Load only the one you use;
your memory of these engines is older than they are. `uabs engine info <project>` says which engine version the
project wants and whether it is installed.

## Engine skill packs (optional, never vendored)

When the project is a real game engine and no Forge owns it, an engine-specific
skill pack may be loaded on top of this one: `awesome-gamedev-agent-skills`
(Apache-2.0, pinned revision) carries Godot, Unity, Unreal, web-engine, genre and
discipline notes. It is a pointer, not a dependency: the bundle installs nothing,
and the bundle repository's
[RECOMMENDED-GAME-DEV-SKILLS.md](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle/blob/main/docs/RECOMMENDED-GAME-DEV-SKILLS.md)
records the revision, license and the manual install, update and removal steps.

Precedence, first match wins: the project's own instructions and code; the engine
version installed and its official docs; the owning Forge (RobloxForge,
SkyrimForge); the engine pack; this skill. Never copy that pack's router into a
provider that already has these routing skills, and never let generic guidance
overrule a detector or an engine version.

## Procedural asset generators

All of these are free/open-source or CC0 at the source. For local AI generation (images, image-to-3D, music,
voice) with verified code and weight licenses, read `references/free-creative-tools.md`.

| Need | Tool / route | Output |
|---|---|---|
| 3D meshes, kitbash, terrain, simple rigs | **Blender** Python + Geometry Nodes | glTF/GLB, FBX, OBJ |
| PBR materials and procedural textures | **Material Maker** | PNG maps, Godot/Unity/Unreal material |
| Sprites, tiles, pixel animations | **Pixelorama** | PNG sprite sheets, tilesets |
| Paint, concept, texture touch-up | **Krita** | PNG/PSD |
| Vector icons, UI, logos | **Inkscape** | SVG, PNG |
| Image resize, atlas, channel packing | **ImageMagick** | PNG/WebP |
| Video/GIF/audio conversion | **FFmpeg** | MP4/WebM/GIF/WAV/OGG |
| Retro SFX | **jsfxr / sfxr** | WAV |
| Music and sound | **LMMS**, **Audacity** | OGG/WAV |
| Wave-function-collapse layouts | **DeBroglie** (C#) or a small WFC script | tile/room layouts |
| Photogrammetry / scan cleanup | **Meshroom**, **COLMAP** | textured mesh |
| UI mockups and design handoff | **Penpot** | design file, SVG |
| Fonts | **Google Fonts** (OFL/Apache) | TTF/WOFF2 |
| Image-to-3D base mesh | **img2threejs** (AssetForge-owned; Windows: `git clone --branch <release tag> https://github.com/img2threejs/img2threejs` into `~/.claude/skills` and `~/.agents/skills`; macOS and Linux: its npx installer) | Three.js factory or GLB; judge it with `eyeproof model FILE --reference PICTURE` (`visual-verification`, "A 3D asset is judged from every side") |
| Generative sketches and textures | p5.js or a seeded canvas/NumPy script | canvas/PNG |
| Free finished assets | **Kenney**, **Poly Haven**, **ambientCG**, **Quaternius** | CC0 models, textures, audio, UI |

Keep the generator source. A `.blend`, `.pxo` (Pixelorama), `.ptex` (Material Maker) or `.kra` source is
the editable asset; the exported PNG/GLB is a build product. Record the tool,
version, seed/parameters and license in `assets/ASSETS.md` so the asset can be
regenerated instead of guessed.

## Godot procedural recipes

- **Noise:** `FastNoiseLite` + `NoiseTexture2D` for terrain, clouds, masks and
  distortion. Set `noise_type`, `frequency`, `fractal_octaves` and `seed`;
  save the seed in the scene or a resource.
- **Tiles:** `TileMapLayer` with a terrain set for autotiling. Generate the
  layout from a seeded array, then let the terrain set choose corners.
- **Scatter:** `MultiMeshInstance3D` for grass, rocks, trees and debris, one
  node per chunk: culling works on the whole node, never on single instances. Rebuild a chunk only when it changes.
- **Sky/weather:** `ProceduralSkyMaterial` + a directional light; no HDRI
  download required.
- **Meshes:** `ArrayMesh`/`SurfaceTool` for generated terrain, tunnels and
  simple props; commit the generator script, not only the baked mesh.
- **Animation:** `AnimationTree` for blending; since 4.6 IK solvers (`TwoBoneIK3D`, `FABRIK3D`, `CCDIK3D`,
  `SplineIK3D`) plant feet and hands. AssetForge `run motion-generate` and `run motion-retarget` make clips.
- **Current defaults (4.8, December 2026):** new 3D projects use Jolt, new Windows projects Direct3D 12. Worth
  turning on: texture streaming (Rendering > Textures > Streaming), multi-bounce occlusion, contact shadows on the
  directional light, `Trail3D` for sword and projectile trails. C# projects need the .NET 10 SDK.

## Three.js / web recipes

- `BufferGeometry` for generated terrain and props; `InstancedMesh` for one repeated mesh, `BatchedMesh` for many
  different meshes on one material; `MeshStandardMaterial`, or `MeshPhysicalMaterial` for clearcoat, cloth and glass.
- `WebGPURenderer` (import from `three/webgpu`, falls back to WebGL 2) gets the new effects (SSGI, SSS, better DoF);
  the manual still calls it experimental. `ShaderMaterial`, `onBeforeCompile` and `EffectComposer` do not work on
  it: write TSL node materials. Pick the renderer before writing shaders.
- `SimplexNoise` or a small value-noise function for heightmaps and textures;
  seed it and expose the seed in the URL or config.
- `CanvasTexture` for generated sprites, UI and decals: generate once, not
  per frame, at the resolution it covers on screen.
- Use `requestAnimationFrame` with a fixed-step accumulator for deterministic
  movement; keep rendering interpolation separate from simulation.

## Asset pipeline

1. **Brief:** name the art direction, camera, scale, palette, texel density and the frame budget of the target.
2. **Greybox:** primitive meshes or colored rectangles; prove the camera, input
   and core loop before making art.
3. **Generate:** one asset family at a time (terrain, props, characters, UI).
   Use a seed and save the generator source.
4. **Validate:** correct dimensions, pivot/origin, UVs, texture color space,
   triangle count, animation frame count and license/provenance. `assetforge probe <file>` reads most of these;
   `assetforge engine-check <file.glb>` proves the import in a real engine.
5. **Import:** keep source and export separate; use a stable `assets/` layout.
6. **Replace:** swap greybox assets one family at a time and rerun the harness.

## Harness before content

A project is not started until it has a command that fails when the game is
broken:

| Stack | Smoke / regression |
|---|---|
| Godot, Unity, Unreal | `uabs engine check <project>`, then `uabs engine test <project>`; before a release `uabs engine build <project> --out <folder>` and start the result. It reads the engine's log, because the exit code hides faults (Godot 4.8 exports a game with a broken script and reports success). Pixels: `uabs engine shot <project> --out <folder>`. Raw commands, traps and what changed: the engine's page below |
| Phaser/Three.js | `npm run build`; Playwright loads the page, checks the canvas and a known state, and saves a screenshot |
| No-build web game (plain HTML/JS, `file://`) | `node <visual-verification skill>/scripts/web_capture.mjs index.html --eval "<step the game's own tick() and return its state>" --out shot.png --fail-on-error`: the installed browser, no npm; have the eval call the game's draw() before the shot instead of waiting for a frame |
| Pygame | `pytest` with `SDL_VIDEODRIVER=dummy` for logic; one real window run for input/rendering |
| LOVE | `love . --console`; a deterministic headless logic test where possible |
| Tauri | `cargo test`, frontend build, then launch the packaged app and check one real interaction |
| FastAPI | `pytest` + `TestClient`; one browser check for the rendered page |
| SvelteKit/Next | `npm run build`; Playwright route + screenshot |

The harness must exercise the same exported build the player runs, not only a
dev server. Record the exact command and the expected result in `STATE.md`.
Always pass absolute output paths to `godot --path <dir> -- --arg <path>` and
`blender -b -P script -- <path>`: relative paths resolve against the shell cwd
(so `../captures/x.png` lands above the project root), and a leading-slash path
in a Blender script writes to the drive root.
Use `visual-verification` (and the host's browser tools) for exploratory UI
checks; do not replace a real build/run with a screenshot of a mockup. A still cannot show motion: run
`eyeproof video <clip>` on the captured movie (stutter, freezes, one-frame glitches, flicker, pop-in) and
`eyeproof track` on whatever jumps, falls or walks.

## Workflow

1. Brief: core loop, player verb, win/lose or task completion, camera, input, art direction, target platform,
   performance budget. Pick one stack and one asset route.
2. First playable: a scene with player, goal, obstacle, UI and restart, plus the harness and one state assertion. It
   proves the loop; it is a milestone, not the deliverable.
3. Playtest and measure the loop, then build the whole brief to the bar in `game-production-quality`: every greybox
   asset replaced, with sound, feedback, menus, settings and saves where the game needs them.
4. Package a runnable build; document controls, requirements and how to run it.

## Proven-harness pointers

- img2threejs (AssetForge-owned, installs its own skill) — image/reference to a procedural Three.js asset with a
  render-and-compare harness.
- `game-modding` — changing an existing game; use its engine references.
- `game-production-quality` — fidelity, frame budgets, feel, world, systems, assets and
  playtests for any engine; it routes the question and the forge supplies the commands.
- `capability-profiles` — select only the MCPs/tools the current task needs.
- `visual-verification` — inspect real rendered pixels, not assumptions.
- `workspace-organization` — one owner folder, versions, `STATE.md`, recovery.
- `release-checklist` / `verification-discipline` (artifact proof) — package and verify the build.

## Free-tool discovery

Check before installing: `command -v godot`, `blender`, `magick`, `ffmpeg`,
`node`, `python`, `dotnet`, `cargo`. On Windows also check
`%LOCALAPPDATA%\Programs` and `%ProgramFiles%`. The bundle ships a no-network
probe: `uabs creative` (or `--json`) reports present tools and
the official free page for each missing one. Install only from the official
project release page or the OS package manager; record the version and license
in `STATE.md`. Do not add a paid asset pack or a hosted generator to the
baseline.

## Rules

- No paid API, subscription or credit-card trial is required.
- No fake content: generated assets are allowed, but do not present a
  screenshot of a mockup as a running build.
- Respect the license of every imported asset; CC0 and MIT are preferred.
- Keep the operator's stack and asset choices; do not silently replace them.
- The only hard stops are malware and systems the operator does not own.
