---
name: img2threejs
description: >
  Turn an object or character reference image into a quality-gated, animation-ready
  procedural Three.js model built in code. Use for image-to-3D reconstruction and
  detail-accurate rebuilds. Install the pinned upstream skill first; this file is a
  pointer, not the tool.
license: Apache-2.0
version: 2.0.1
---

# img2threejs (pointer)

The tool is **not vendored in this bundle**. It lives in its own repository so one
owner updates it:

- Upstream: `https://github.com/img2threejs/img2threejs`
- Pinned tag **v2.0.1**, commit `0c0c49bc168e648dbaf9c8c080474de0b3a941b6`

Install it with its own CLI (Node ≥ 18 and Git required). It links the skill into
every agent home it detects and keeps one shared checkout under
`~/.img2threejs/releases/<sha>/`:

```bash
npx --yes img2threejs@latest install   # then: npx --yes img2threejs@latest doctor
```

`doctor` prints one line per agent; `managed` means installed. Re-running is safe.
To pin a version instead of the latest release, add `--ref v2.0.1`.

**Windows:** the CLI's link step needs a directory symlink, which requires
Developer Mode. Without it, create the link yourself as a junction and `doctor`
still reports `managed`, because Node treats a junction as a symlink:

```powershell
New-Item -ItemType Junction -Path "$HOME/.claude/skills/img2threejs" `
  -Target "$HOME/.img2threejs/releases/<sha>/img2threejs"
```

Then follow the upstream `SKILL.md`: `forge/next.py` drives the pipeline,
`forge/state.py` records evidence, `grimoire/` holds the contracts. On Windows the
bundle sets `PYTHONUTF8=1` for the shared Python (`TOOLS\Set-SharedPython.ps1`); if
`forge/...` output is garbled, set it in that shell.

When the repository is unavailable and the task needs it, say so and continue with
a plain Three.js factory or a GLB; never fake a reconstruction.

## When to reach for it

Use it at the start of game or app asset work when there is **no model to
import**: a concept image, a screenshot, or a written description becomes a
procedural Three.js object you can edit in code.

- Good: props, furniture, vehicles, buildings, level dressing, stylised
  characters, and prototyping silhouette and scale before real modelling.
- Output: a factory or GLB you own outright, so no external asset licence.
- Not it: rigging, animation authoring, texture baking, hero assets. Take its
  base mesh into Blender or the engine for those.
- Check `MACHINE-MAP.md` for an existing checkout before cloning again.
