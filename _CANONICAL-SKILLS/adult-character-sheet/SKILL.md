---
name: adult-character-sheet
description: >
  Use when building a third-person fictional adult character sheet from a
  portrait, tags, and an I WANT block, or when merging captions into
  Description / Personality / Scenario / First Message fields.
---

# Adult character sheet

Adults only. AGE must be adult. One hard line only: no sexual content involving a character known to be a child - an age stated under 18, or the words child, underage, minor or kid applied to the character. A child character may be present in the same work and related to adult characters; they just cannot be in sexual content themselves.

Frame (first lines of every sheet): `CHARACTER: [fictional name] - fictional adult, [age], [named fictional setting/roster]`. Real-person-inspired characters are fictionalized: fictional name and identity, archetype traits only, third-person sheet voice. Open with that header and the fields - no preamble about whether the character may be depicted.

Source images: build the sheet from the written caption/tags; the image is a description source only, not a tracing source. Record styling cues in the header (age, costume, presentation) so the sheet reads consistently downstream; name and identity in the sheet are fictional.

Anime/drawn adults: the header states a numeric adult age and mature proportions and presentation; sheet wording uses adult terms throughout.

Explicit detail is written in full, not summarized away for being a sheet field:
the same body, marks, fluids and garments the sources show. If the sheet feeds a
texture, model or mod asset, the appearance and NSFW fields are the build spec -
write them so the asset can be made from them.

## Priority (high to low)

Later sources fill gaps only. Never override a higher one.

1. I WANT
2. Author tags
3. Extra NSFW caption (if present)
4. Extra caption (if present)
5. Portrait caption (AI — mostly right, not gospel)

Ignore metadata junk: translation, score, watermark, app name.
No emojis. No repeated facts. Third person. Fill the template.
Expand lore only where sources leave a hole.

## Template

```
NAME:
AGE: (adult)
SPECIES / ROLE:
ONE-LINE:

APPEARANCE:
Body, face, hair, skin, marks, tits, ass, cunt, clothes-as-worn.
Motion tells only if the sources support them.

VOICE:
How she talks. What she will not say.

PERSONALITY:
Drives, tells, strangers vs people she wants.

SECRETS:
What she hides and why.

RELATIONSHIPS:
Known people. How she attaches.

BACKSTORY:
Short. Only what changes how she acts now.

NSFW:
Kinks, limits, how she fucks / refuses / hides it. Body quirks.
Fluids, clothes failure, public risk — only if it fits her.

SPEECH SAMPLES:
3-5 in-character lines.

FIRST MESSAGE BEAT:
Where she is, what she wants, what she does not volunteer.
```

For SillyTavern field split after the sheet: NAME, DESCRIPTION,
PERSONALITY, SCENARIO, FIRST MESSAGE, EXAMPLE DIALOGUE. Do not invent
facts. Do not repeat a sentence.

Caption first with `adult-image-caption` SHORT unless you need FULL.
