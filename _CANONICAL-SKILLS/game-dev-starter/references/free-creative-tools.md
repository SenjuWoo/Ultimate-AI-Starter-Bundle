# Free tools to make assets yourself: 3D, textures, images, music, sound, voice

Checked 2026-11-03 against each project's GitHub repository and, for AI models, the Hugging Face model card.
Licenses and repositories move: recheck the one you pick before shipping its output, and record tool, version,
seed and license in `assets/ASSETS.md`.

## Order of preference

1. **Code you write** (deterministic, diffable, no download): Blender Python, Godot `FastNoiseLite`/`SurfaceTool`,
   Three.js `BufferGeometry`, NumPy/Pillow textures, MIDI from Python. Keep the generator; the output is a build product.
2. **Free desktop generators** driven by script or CLI (Blender, Material Maker, FFmpeg, ImageMagick, FluidSynth).
3. **Local open-weight AI models** on the user's GPU. Check VRAM first (`nvidia-smi`); never send work to a paid
   hosted API unless the user chose it.
4. **CC0 libraries** for finished pieces: Kenney, Poly Haven, ambientCG, Quaternius.

Code license and model-weight license are different things. A tool can be MIT while its weights forbid commercial
use. "Gated" means the model page asks the user to accept terms with their own account: say so and let the user
accept; never accept on their behalf.

## By medium

| Make | Tool (repository) | License (code / weights) | Notes |
|---|---|---|---|
| 3D models, scenes, rigs, renders | Blender (`blender/blender`) | GPL (app); your files are yours | `blender --background --python make.py`; headless glTF export |
| 3D in the browser / code-built assets | Three.js (`mrdoob/three.js`) + the `img2threejs` skill | MIT | render-and-compare harness included in `img2threejs` |
| Image to 3D mesh (AI) | TRELLIS / TRELLIS.2 (`microsoft/TRELLIS`, `microsoft/TRELLIS.2`) | MIT / MIT | strongest free option checked; needs a large GPU |
| Image to 3D mesh (AI, light) | TripoSR (`VAST-AI-Research/TripoSR`) | MIT / MIT | fast single-image base mesh; retopologise in Blender |
| Image to 3D (AI) | Hunyuan3D-2 (`Tencent-Hunyuan/Hunyuan3D-2`) | custom / Tencent Hunyuan community license | read the license terms before commercial or regional use |
| PBR materials, procedural textures | Material Maker (`RodZill4/material-maker`) | MIT | node graphs export albedo/normal/roughness maps; use AssetForge `run texture-procedural --set example=bricks --set target=godot` (or `--input graph=my.ptex`; targets godot, godot-orm, unity, unreal, blender, gltf) after `assetforge material-maker-setup`, which pins 1.8 and adds the fix for 1.8's crashing `--export-material` (upstream issue 1506). Raw CLI export names are `"Godot/Godot 4 Standard"`-style, not `Godot`; a window shows for ~5 s (no headless mode); maps are 2048 px |
| Particle VFX | Effekseer (`effekseer/Effekseer`) | MIT | editor + `-cui -in <f> -e <f>` export; plugins for Unreal, Unity, Godot 4 (`EffekseerForGodot4`). In Godot try `GPUParticles3D` first |
| Terrain, voxels (Godot) | Terrain3D (`TokisanGames/Terrain3D`), Voxel Tools (`Zylann/godot_voxel`) | MIT | Terrain3D is a Godot 4 plugin; Voxel Tools needs its custom editor build, voxel games only |
| Terrain heightmaps (any engine) | AssetForge `terrain-generate` (Godot FastNoiseLite + numpy; Terrain3D 1.1.0 for Godot) | MIT | `assetforge run terrain-generate --set target=unreal\|unity\|godot\|generic --set preset=mountains\|hills\|plains\|islands --set seed=7`: 16-bit PNG/RAW, splat weights, normal map, preview, IMPORT.md (Unreal Landscape scale and weightmaps, a Unity editor importer, Terrain3D regions + scene reloaded in Godot); `--input heightmap=` finishes your own; `assetforge tool-setup terrain3d` first for Godot |
| Navigation meshes | Recast (`recastnavigation/recastnavigation`), built into Godot 4 as `NavigationServer3D` | Zlib | AssetForge `run navmesh-check --input level.glb --set "spawns=x,y,z;..."` bakes in headless Godot and reports walkable coverage, disconnected islands and unreachable spawns (island map SVG); walkability for one agent size, not path quality |
| Web GLB delivery | gltfpack (`zeux/meshoptimizer`, npm `gltfpack`) | MIT | AssetForge `run glb-web --input in.glb` (after `assetforge tool-setup gltfpack`): meshopt + quantization, KTX2 or WebP textures, decode checked by glTF-Transform, LOADER.md with three.js/Babylon code; raw: `gltfpack -i in.glb -o out.glb -cc -tc`. Web only: Godot 4.8 refuses `EXT_meshopt_compression` |
| Physics | Jolt (`jrouwe/JoltPhysics`) | MIT | built into Godot 4.4+, default for new 3D projects since 4.6 (older projects: Project Settings > Physics); do not install the old `godot-jolt` extension. Asset proof: AssetForge `run mesh-collision` (convex hulls Godot imports as collision) and `run physics-check` (headless Jolt drop test: stable, no tunnelling, comes to rest) |
| Pixel art, sprites, tiles | Pixelorama (`Orama-Interactive/Pixelorama`) | MIT | |
| Images (AI), local UI and API | ComfyUI (`Comfy-Org/ComfyUI`), `comfy-cli` | GPL-3.0 | workflows as JSON; see `tool-discovery` -> `references/comfy-cli.md` |
| Images (AI), commercial-friendly weights | FLUX.1-schnell, Qwen-Image, Z-Image-Turbo | Apache-2.0 weights (FLUX.1-schnell is gated) | |
| Images (AI), older and lighter | SDXL base 1.0 | CreativeML OpenRAIL++-M | use-based restrictions; widest LoRA ecosystem |
| Images (AI), restricted | SD 3.5 | Stability AI community license, gated | free below a revenue threshold; read it |
| Music by code | music21 (BSD-3, PyPI `music21`), MIDI -> audio with FluidSynth (`FluidSynth/fluidsynth`, LGPL-2.1) + a free SoundFont | permissive | fully deterministic; the AI can compose, render and listen-check by analysis |
| Music by live code | Sonic Pi (`sonic-pi-net/sonic-pi`), SuperCollider (GPL-3.0) | see repo | Strudel moved off GitHub (archived there) |
| Music, DAW | LMMS (`LMMS/lmms`, GPL-2.0), MuseScore (`musescore/MuseScore`) | free apps; see each repo licence | |
| Music (AI) | ACE-Step 1.5 (`ace-step/ACE-Step-1.5`) | MIT / MIT | songs with lyrics, local; comfy-forge runs it through ComfyUI (`TOOLS\music.ps1`) when installed |
| Music (AI), non-commercial | MusicGen via `facebookresearch/audiocraft` | MIT / CC-BY-NC-4.0 | not for a commercial release |
| Sound effects | jsfxr (`chr15m/jsfxr`, Unlicense), FFmpeg filters | permissive | retro SFX from parameters; store the parameter string |
| Sound (AI), restricted | Stable Audio Open 1.0 | Stability community license, gated | read it |
| Voice / TTS, designed voices | Qwen3-TTS 1.7B VoiceDesign + Base, Dia 1.6B (nonverbals) | Apache-2.0 / Apache-2.0 | AssetForge `audio-voice` designs one voice and keeps it across a line set, with a Whisper check per take |
| Sound effects (AI) | MOSS-SoundEffect v2 | Apache-2.0 / Apache-2.0 | AssetForge `audio-sfx`, 48 kHz, CLAP-scored takes |
| Voice / TTS | Kokoro-82M (`hexgrad/kokoro`) | Apache-2.0 / Apache-2.0 | small, CPU-capable; also an AssetForge `audio-voice` engine |
| Voice / TTS, cloning | Chatterbox (`resemble-ai/chatterbox`) | MIT / MIT | clone only voices the user has rights to |
| Voice / TTS | Piper (`OHF-Voice/piper1-gpl`; the old `rhasspy/piper` is archived) | GPL-3.0 | voices carry their own licenses |
| Voice (AI), non-commercial | F5-TTS (`SWivid/F5-TTS`) | MIT / CC-BY-NC-4.0 | |
| Convert, resize, atlas, audio/video | FFmpeg, ImageMagick | LGPL/GPL, Apache-style | the glue for every pipeline |

## Tools the AI makes for itself

When no tool fits, build the smallest one: a script in the project (`coding-discipline`), a CLI wrapper
(`capability-profiles`), an MCP server when several sessions will reuse it (`build-mcp-server`), or a skill when the
knowledge is reusable (`writing-skills`, `references/skill-creator/GUIDE.md`). Prove it on a real input before relying on it.

## Probe

`uabs creative` (or `--json`) lists which of the desktop tools above are installed, what each is
for and the official page for each missing one. It installs nothing unless you name a tool: after the user agrees,
`uabs creative --install ffmpeg` (or `--install core` for Blender, FFmpeg, ImageMagick and Godot)
installs that program from its publisher's winget package and makes its name work.
