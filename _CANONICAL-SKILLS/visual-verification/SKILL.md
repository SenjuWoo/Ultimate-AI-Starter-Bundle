---
name: visual-verification
description: "Visual verification: inspect real pixels, screenshots, video, gameplay and 3D assets from every side; prove doubtful visual claims by measuring (eyeproof)."
---

# Visual Verification

## Core rule

**If appearance is part of the requirement, the rendered result is the evidence.**

Source code, DOM structure, CSS, a scene tree, a passing test suite and a clean
build are **not** proof that something looks right. They are proof that it was
described right. Those are different, and the gap between them is where almost
every "finished" UI that the user immediately calls broken lives.

## The loop

```
implement -> launch/render -> capture the actual output -> LOOK at it
   -> find defects -> fix -> render again -> look again -> only then done
```

The second look is not optional. See `verification-before-completion`: evidence
must come from the final state, so a screenshot taken before the last edit
proves nothing about what ships.

## What your vision is worth: a claim, not evidence

A vision model gets a few downscaled stills. It is good at *what is this* and
weak at *how many, how far, which shade, how small, since when*. It sees no
motion at all: stutter, flicker, sliding feet, a glitch that lasts one frame.
Sort every visual statement before you act on it:

| Statement | Settled by |
|---|---|
| what something is, whether it reads well, style, mood, likeness | looking, at full detail (crop, do not squint) |
| count, size, gap, alignment, colour, contrast, sameness, exact text | `eyeproof` |
| anything about time: motion, speed, pacing, flicker, sync, loop | `eyeproof video`, `frames`, `track` |
| a game or 3D scene: position, scale, clipping, contact, collision, animation state | the engine's own numbers first, then pixels |
| a 3D asset: any side, seam, pose or distance you have not opened | `eyeproof model`, then those views |

**The proof rule.** When something looks wrong to you, when two looks disagree,
when the user sees something you do not, or when a fix depends on a detail:
write the claim as something a number can break, measure it, and measure a
control (the known-good version, the frame before, the untouched side). Fix what
the measurement shows. If it contradicts your impression, believe neither yet:
view the exact region it names, then decide. Never report "looks fine" for a
statement from the last four rows without its number, and never "fix" a defect
that only an impression supports.

`eyeproof` (on PATH after install, else `python scripts/eyeproof.py` in this
skill) prints JSON and writes labelled views in source-pixel coordinates; `video`,
`frames`, `track` and `record` need FFmpeg (`uabs creative --install ffmpeg`).
`--expect "key op value"`, with the spaces, turns a claim into an exit code (5 = false):

```text
eyeproof view shot.png --box 900,40,300,120          enlarge a detail, with a ruler
eyeproof compare before.png after.png --expect "regions_total == 1"
eyeproof measure ui.png --box X,Y,W,H --box X,Y,W,H  gap, alignment, contrast (boxes from count, find, text or the DOM, not by eye)
eyeproof count | find | text | look                  how many, is it there, what does it say, is it blank
eyeproof video clip.mp4                              stutter, freezes, one-frame glitches, flicker, pop-in, loop seam
eyeproof frames clip.mp4 --around 12.4               consecutive frames plus what changed between them
eyeproof track clip.mp4 --box X,Y,W,H [--camera]     drift, teleports, speed, gravity fit
eyeproof model hero.glb --reference art.png          twelve sides: pasted picture, smears, holes, clipping, warped poses
eyeproof record out.mp4 --window "Title" --seconds 5 record a running game or app without focusing it
```

Which command or engine value proves which claim, how to read the numbers and
where they mislead: `references/prove-it.md`. Read it before judging a game, a
video or a 3D scene.

**Can this session see at all?** When a visual claim matters and the host is new
to you: `eyeproof canary new DIR`, open the picture, then `eyeproof canary check
DIR ...`. It names the kinds of detail this vision gets wrong. Judge with the
strongest vision available (your own frontier vision); local
`Hermes-Vision-Forge` hallucinates heavily, is never the default
`auxiliary.vision`, and stays a last resort (`backroom-consult`).

If the canary's word is wrong, the session sees no pixels: keep the screenshot
for the user, use measurements, DOM, accessibility tree, console and engine
state, say **"visual verification unavailable in this provider/session"** and
name what remains unchecked.

## A 3D asset is judged from every side

One good render proves one camera. The usual shortcut is to lay the reference
picture over simple geometry: the front matches, and every other side is
smeared, mirrored, flat or open. A picture is evidence only for the faces its
camera saw. Model and paint the rest: what the picture hides is yours to design
in its style, and you say which parts you designed.

Before an asset, character, prop or scene piece is called done:

1. `eyeproof model FILE --reference PICTURE` (more pictures as `back=B.png`,
   `yaw90=S.png`; `--height METRES`; `--compare OLD.glb` for a LOD or an edit).
   It reads GLB/glTF directly and .blend, .fbx, .obj, .usd and others through
   Blender. Each suspect is fixed, or explained by what the sheet shows there.
2. Open the sheet at full size and name what you see in the front, back, both
   sides, above and below; then a close-up of the face, hands, seams and every
   place parts meet. A side you did not open is unchecked, not fine.
3. Look for smeared or stretched paint, the front mirrored onto the back, holes
   and inside-out faces, parts cutting into each other, gaps, visible seams,
   light painted into the colour, melted or repeated detail, wrong scale.
4. Move it: every clip, and the extreme bends of a rig without clips. Skin that
   tears or cloth that sinks into the body shows only there.
5. See it in its target engine, at the distance and in the light it will be used
   in, and while the camera goes around it. Flicker and LOD pops exist only in motion.

The same goes for a level, a room or a set: walk it, look behind, up and down.
Fix the model or its texture, never the camera, crop or light that shows the
defect. Projection painting, billboards and flat cards are fine techniques where
the camera cannot reach the other sides: then say so and name the angles that hold.

## Image budget

An image read into a session stays there until the next compaction and is
re-read on every later request (measured 2026-12-02: 1,449 images in 30 days,
~115M tokens of re-reads). Spend the budget on the region, not on blur: crop or zoom to the
region that answers the question (computer-use `zoom`, browser screenshots of one
element); downscale only a large render you judge as a whole layout, and never
below the point where text, edges or small UI stay crisp (`magick in.png -resize
1568x1568> out.png` keeps most screens readable; computer-use screenshots stay at
`scale` 1 when you read text or click small targets). Several views go in one sheet (`magick montage a.png b.png c.png d.png
-tile 2x2 -geometry 768x768+4+4 sheet.png`). For a long render-and-look loop,
let a subagent with equally strong vision iterate and return the verdict with its `eyeproof` numbers, and keep one
final image in the main session.

## Getting the pixels

Cheapest sufficient route, in order. Do not turn on a browser stack to check a
README, and do not open a full browser when a render-to-file settles it.

| what | route |
|---|---|
| web page / app | the provider's own browser capability; without one, `node scripts/web_capture.mjs <url-or-file> --out shot.png` from this skill's folder (the installed Edge/Chrome, nothing to download; `--eval` for scripted state, `--full-page`, `--json`); Playwright (CLI or MCP) for multi-step flows |
| console errors, failed requests, computed layout | Chrome DevTools MCP - `web` profile |
| desktop app / EXE | launch it, screenshot the window, then close it and check it actually exited (`reliability-engineering`, process lifecycle) |
| Godot / Unreal project | `uabs engine shot <project> --out <folder>`: real frames, unattended |
| Blender / Unity | render or capture through that program's own capability; Unity with an open editor: `unity command capture game_view` |
| running game or any window | `eyeproof record shot.png --window "Title"` (a still) or `.mp4`; works while covered, not while minimized |
| generated image or asset | open the file |

Capability profiles are per project and off by default; see
`capability-profiles`. Enable the one this task needs, not all of them.

Driving a browser over DevTools yourself: never a fixed debugging port. Another
app may already listen on it (Electron apps often do); the new browser then
fails to bind and the script drives that app's window. Start the browser with
`--remote-debugging-port=0` and a fresh `--user-data-dir`, read the port from
that folder's `DevToolsActivePort`, attach only when `/json/version` names the
same browser id, touch only a tab you created, never `Page.bringToFront`. Give
each evaluate its own timeout, and race a `requestAnimationFrame` wait against
a timer: a headless tab can stop delivering frames.

## What to look for

AI-written UI fails in a small number of recognisable ways. Sweep for these
before anything subjective:

- overlapping or clipped elements; text overflowing its container
- content hidden behind a header, footer or fixed bar; off-screen controls
- broken, missing, wrong, stretched or low-resolution images
- blank or grey preview boxes; loading placeholders left behind
- unreadable contrast; text far too small
- modal, dropdown or tooltip positioned wrong; z-index/layering wrong
- horizontal scrollbar on the page body; layout collapse at mobile widths
- default browser or OS chrome showing where custom UI was intended
- controls that do not respond when actually clicked
- empty states that were never designed
- inconsistent spacing or visual hierarchy
- materially different from the reference design or what the user asked for

This list is the floor, not the finish line: a screen can pass it and still be bland. The quality bar comes from
the brief; `impeccable` (UI) and `game-production-quality` (games) say how to raise it.

## Interactions, not just appearance

A screenshot proves the first frame. If the requirement includes behaviour,
exercise it: click the control, submit the form, open the menu, resize to the
breakpoints that matter - then look again. Check the console for errors and the
network panel for failed requests when something is missing rather than ugly; a
grey box is usually a failed request, not a CSS bug, and guessing at CSS is how
that one gets fixed five times without being fixed. See `systematic-debugging`.

For canvas games, import `canvasInput` with `openPage` from `scripts/web_capture.mjs`.
Send a real click or drag and key sequence through CDP, then assert the game's
response. The helper maps logical positions to the canvas's scaled viewport bounds.

## Failed verification is the workflow working

Finding a defect is the point. Do not suppress it, do not weaken a check to make
it pass, and do not narrate a defect you have not fixed as if it were minor.
Observe, fix, render, look again.

## Report honestly

State which of these you did:

- rendered and inspected the actual output (say at what size/state)
- measured it (say the command, the number and the control)
- captured output but could not inspect it (say why; keep the artifact)
- verified structurally only - DOM/CSS/scene data (say what stays unverified)

"I checked the code and it should render correctly" is none of these.
