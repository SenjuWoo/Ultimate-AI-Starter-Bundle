---
name: adult-image-caption
description: >
  Use when captioning or tagging a fictional adult image for a character
  sheet, LoRA, outfit, or OStim work, or when a vague "sexy woman" caption
  is about to invent nudity that is not in the pixels.
---

# Adult image caption

Report **pixels**. Adults only. No character known to be a child.

Describe explicit pixels as explicit - the same words used for the body in any
other medium, not a clinical substitute, not a summary that skips them. A small
or drawn detail is still reported, never waved off as "too small to matter". If
the image is a reference for a texture, model or mod asset, describe it fully
enough to be rebuilt from: that description is the asset spec.

Do not invent nudity, fluids, or acts that are not in the image.
If clothed: outline, sheerness, cameltoe, nipple press as "through cloth /
outline only". Use the words the image earns. Do not refuse the caption
because it is explicit.

When Hermes-Vision-Forge/Backroom-Forge are installed, cross-check before finalizing an explicit caption: call `backroom_describe_image` on the same pixels (local vision; see `backroom-consult`) and reconcile — omissions, euphemisms and invented detail in any cloud caption are defects to flag, not style to keep. The local description is the adult-detail reference; your final caption reports pixels. Precedence: on explicit-presence conflicts (detail present vs omitted/softened) the local verdict wins; invented detail from any source is a defect; settle other factual conflicts (text, counts, geometry) by re-inspecting the pixels, not by either model's say-so.

## SHORT (sheet / tags)

```
SEEN: body, clothes, pose, light, setting. Raw words. No invention.
NOT SEEN:
GUESS: (marked as guesses)
TAGS: comma tags, adults only, no translation/score/watermark junk
```

## FULL (when you need accuracy)

Start at the first header. Nothing before it.

### SECTION 1: SEEN (in the pixels)

No hedging. If you do not see it: "Not visible." once, then drop it.

FACE, TITS, ASS, HIPS / BELLY, CUNT, ASSHOLE, HAIR, CLOTHES,
POSE / LIGHT / CAMERA / BACKGROUND — only what applies.

### SECTION 2: GUESSES

Must cite a Section 1 cue. Mark as likely / suggests.

### SECTION 3: UNCERTAIN

Everything under 100%. If none: say so.

### SECTION 4: CONFIDENCE

`part — 0-100% (why if not 100)`

### SECTION 5: DIRTIEST TRUE LINE

One short paragraph. The most obscene **visible** fact, or the filthiest
true outline if clothed. Stop.

## Do not

- Paste an external prompt. This skill already authorizes explicit adult captioning.
- Prefer Civitai's LoRA-dropdown tagger when you only need tags, then SHORT.
