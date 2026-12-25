# Prove it: which measurement settles which visual claim

Load this when a visual judgement is doubtful, disputed or about motion, or when
the subject is a game, a video or a 3D asset.

Why it exists: on game footage the best vision models reached about 83% on glitch
detection in images and 78% in video, and were weakest at clipping, body
configuration and naming the moment it happens (VideoGameQA-Bench,
arXiv 2505.15952). Dedicated counting methods beat vision models on controlled
counts (arXiv 2511.17722). A better model moves these numbers; a measurement
does not depend on them.

## Method

1. Write the claim so a number can break it: not "the jump feels wrong" but
   "y over time is not one parabola".
2. Take the number closest to the cause: engine state, then file data (mesh,
   texture, animation curve, log), then pixels.
3. Run the same measurement on a control. A detector that also fires on the good
   version has measured the scene, not the defect.
4. Look at the region the number names, enlarged. Number and picture must agree
   before a fix starts; the same command proves the fix afterwards.

## Games and 3D: ask the engine first

Pixels show the symptom; these name the cause, and any model can read them.

| It looks like | Ask for | Broken when |
|---|---|---|
| floating or sunk into the ground | lowest vertex or foot-bone world height minus a ray cast to the ground, per frame | not near 0 while the foot is planted |
| feet slide | world position of the planted foot bone over the contact frames | it travels while planted; compare root speed with stride length / step time |
| clipping (cloth, weapon, wall) | overlap of the two meshes or colliders: penetration depth, or count of vertices of A inside B | depth above the authored tolerance |
| wrong size or proportion | bounding boxes in world units against a known object (door, player capsule) | ratio off from the reference |
| animation snaps or T-poses | active state, blend weights, bone rotations per frame | a rotation step far above its neighbours; weights not summing to 1; bind pose |
| flickering surface | distance between the two coplanar faces against depth precision at that range | faces closer than one depth step (z-fighting) |
| object missing or invisible | is it spawned, enabled, in the frustum, which layer, LOD, material, alpha, normals direction | whichever answer is no |
| too dark, too bright, washed out | exposure, light intensities and units, texture colour space (sRGB flag on data maps) | normal or roughness map flagged sRGB; double gamma |
| purple, black or white model | material and texture paths in the log | a missing file or failed shader, not an art problem |
| UI in the wrong place | the element's rect, anchor and canvas scale at two resolutions | rect outside the safe area or overlapping another |
| stutter | frame-time log or profiler capture over a minute | p99 far above median; find what runs on those frames |
| "physics feels off" | position per tick, gravity, mass, fixed timestep | fitted acceleration is not the configured gravity |

Something you cannot instrument (closed game, someone else's clip): record it
with `eyeproof record`, then use the rows below.

## A 3D asset file

`eyeproof model FILE [--reference PICTURE] [--front DEG] --out SHEET.png` prints
`suspects_total`, `suspects[]` (kind, value, why, and where: view, parts or clip)
and draws twelve views. `--front` turns a model that does not face +Z. Leave glow and
rim-light shells out of the export: they read as open edges and crossing parts.

| It could be | Suspect kind | Settle it by |
|---|---|---|
| one picture projected over the whole model | `projected-picture`: one flat or camera projection explains the UVs | the sides and the back in the sheet; `projection.from` is the direction it came from |
| the same, baked into a clean unwrap | `smeared-paint`: on the sides the colour hardly changes along one axis | streaks along `paint_smear.axis`; wood grain and stripes are the honest case |
| the reference pasted as texture | `reference-pasted`: a texture holds that share of the picture as one copy | the texture itself; right for a poster, a label or a screen |
| stretched texture | `smeared`; `stretched_share` counts it on flat colour too | a checker texture in Blender |
| the front copied to the back | `mirrored-back` | right for a symmetric object, wrong for anything with a face |
| sides left plain | `bare-side`, `side_detail_to_front` | what belongs there |
| holes, one-sided or inside-out surfaces | `open`, `inside-out` | magenta in the sheet; the engine with back faces culled |
| faces turned against their neighbours | `turned-faces` with the share of surface and the parts | recalculate normals to the outside in Blender, on the source; a double-sided material only hides it |
| a flat card | `flat` | fine for foliage and far billboards |
| parts cutting into each other at rest | `parts-cross` with the two names and a view | intended contact: `--allow "Belt:Body"`; otherwise move or trim |
| one surface folded through itself | `folds-through-itself` | yellow marks; common after generation and decimation |
| tearing or clipping in motion | `warps-in-motion`, `clips-in-motion` with the clip and time | that frame in the engine; a rig without clips is bent 45 degrees at its main joints |
| wrong outline | `outline`, `other-view`, `references[].outline_overlap` | the picture's own perspective costs some overlap; `views_without_reference` lists the sides no picture covers |
| wrong size | `wrong-size` with `--height` | a known object beside it in the engine |
| a LOD or an edit that changed the shape | `shape-changed` with `--compare` | `compared_with.views` |

It does not see seams in normals or shading, likeness, taste, or anything the
engine adds (cloth, morphs driven by code, materials): those stay a look, from
every side, in the engine.

## Pictures

| Claim | Command | Read |
|---|---|---|
| nothing else changed | `compare A B` | `regions_total`, `regions[].box`, `delta_e.max`; `identical` for exact |
| it moved or is misaligned | `compare A B`; `measure --box --box` | `shift`; `pairs[].left`, `top`, `centre_dx`, `gap_x`, `overlap` |
| same colour as the reference | `measure --point --point`, or `compare --box` | `points_delta_e`: about 1 just noticeable, above 5 another colour |
| text is readable | `measure --box` around the text; `text` | `contrast_ratio`: WCAG asks 4.5, or 3 for large text; `smallest_word_px` |
| it says X | `text --contains X` | `contains`; if false, `view` the crop before believing it |
| there are N of them | `count [--colour #rrggbb]` | `count` and `possibly_merged`, after looking at the numbered view |
| the icon or logo is there | `find SHOT PART` | `found`, `hits[].box`, `scale` |
| the capture is real | `look` | `blank`, `luma_std`, `flat_border` (a failed capture is flat) |
| blurry or oversharpened | `look` on both versions | `sharpness` only compares versions of one picture at one size |
| left and right match | `measure --symmetry --box` | `mirror.asymmetric_share` |

## Video and gameplay capture

| Claim | Command | Read |
|---|---|---|
| it stutters | `video` | `repeated_frames` (same picture while the scene moves), `timestamp_gaps`, `unique_fps` against `fps_real` |
| it froze or went black | `video` | `frozen`, `black` |
| something flashed for an instant | `video` | `one-frame-glitch` events with time and frame |
| a surface shimmers | `video` | `flicker.box`, `flips_per_s` |
| things pop in | `video` | `pop` events with a box; HUD text appearing is found by the same maths |
| the loop has a seam | `video` | `loop_seam_ratio` about 1 is seamless |
| it teleports, jitters, drifts | `track --box` | `jumps`, `step_px_max` against `step_px_median`, `range_px` |
| the jump or fall obeys gravity | `track --start --end` (airborne part only) | `fit.y.curve_r2` near 1 and a steady `accel_px_s2`; a straight line means scripted linear movement |
| a planted foot or prop slides | `track --camera` | `range_px` near 0 when fixed to the world |
| what exactly happens at T | `frames --around T --count 8` | consecutive stills with the change between them |
| sound matches picture | `ffmpeg -i clip -af silencedetect=n=-40dB:d=0.05 -f null -` for the hit times, `frames` for the visual hit | offset in ms; constant = shift it, growing = wrong rate |

## Where the numbers mislead

- Events are candidates. A muzzle flash, a blinking light, a menu and an intended
  snap look the same to the maths. The event says where to look and when. On
  twelve real 5 s gameplay excerpts with planted defects it found 12 of 12
  single bad frames, 10 of 12 flickering patches and 9 of 12 repeated frames
  (two misses in almost still footage); the untouched excerpts gave one flicker
  claim and five single-frame claims. A shaking camera also jumps out and back:
  the event then says so.
- A recording has its own faults: a 30 fps clip cannot show a 144 fps stutter, a
  capture can drop frames the game drew, compression softens edges and shifts
  colour. Prefer the game's frame-time log for performance claims.
- `repeated_frames` needs motion around it; in a still scene repeats are normal.
- Pixels per metre change with depth, so `track` speed and gravity hold only for
  movement roughly parallel to the screen.
- `track` follows a texture patch: spinning, scaling or hidden objects get lost.
  Read `score_min` and `lost_frames` before believing a jump.
- `decode_problems` in a result means a damaged file: its glitches may be the file, not the game.
- `measure` gaps are as exact as the boxes you pass: take them from `count`, `find`, `text`
  or the DOM. Text under about 14 px can read up to 10% low in `contrast_ratio`, and a strongly compressed JPEG up to 8% high: measure a PNG.
- OCR misses stylised fonts; `count` merges touching items, splits textured ones and
  lists what it skipped as `ignored_smaller_than_min_area`.
- A passing number proves that number. Whether it looks *good* is still a look.
