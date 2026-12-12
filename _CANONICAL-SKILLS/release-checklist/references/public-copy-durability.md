---
name: public-copy-durability
description: Use when writing public-facing copy that outlives a release - mod pages, store listings, README hero text, gallery captions, forum posts, release notes - so it stays true without an edit.
---

# Public copy that survives releases

For the visual layer of a mod page - cover, gallery, screenshots, motion - use
`mod-presentation`; copy alone is not a page.

Public copy splits by one question: **can an agent edit it later?**

| surface | editable later | what belongs there |
|---|---|---|
| Platform-locked pages: Nexus Mods, Steam, itch, CurseForge, forum posts, store listings, app descriptions | No - a human re-types it in a web form | Durable prose only. No version numbers, dates, counts, or "latest". |
| Agent-editable surfaces: GitHub README, CHANGELOG, docs, release bodies, wikis | Yes | Anything, including per-release facts |
| The platform's structured fields: version field, changelog section, release title | Yes, per release | The version number, once |

A locked page cannot be fixed by the agent that notices the staleness. Every volatile fact
written there is a manual edit someone will forget, a re-upload, or a wrong number aging in
public. GitHub is forgiving because an edit is one tool call; treat that as the exception, not
as permission to scatter versions everywhere.

## The rule

Write locked copy so it is still true after ten releases:

- No version numbers in the title, summary, description body, or alt text. "Version 1.4.2 fixes
  the crash" is changelog text, not description text.
- No "latest", "newest", "as of <date>", "updated <month>", file counts, tool counts, download
  sizes, or line counts. All of them rot on the next release.
- No baked version or date inside screenshots, thumbnails, or their captions: on a locked page,
  changing pixels costs a media re-upload.
- Name the thing, not the build. "The installer ships a repair mode" stays true; "the 1.4.2
  installer ships a repair mode" does not.
- Prefer stable phrasing for freshness: "current release", "recent versions".

## One volatile fact, one home

When a version genuinely must appear, put it in exactly one editable place per release - the
platform's version field plus its changelog section. Two places is one edit you may forget;
four is a page that contradicts itself.

## Where the version still goes

- The platform's structured version field and changelog section.
- Agent-editable release notes (GitHub release body, `CHANGELOG.md` entries).
- An archive or asset filename when the platform or an installer requires it.
- A dependency cell (for example "requires SKSE 2.2.6") - that names what the reader must
  install, not this project's own version.

## Before publishing

List every volatile fact in the draft, then move each one to the field that owns it. If a
sentence only makes sense for one release, it is changelog text.

Never invent a version, date, or count to fill a stability gap - leave a placeholder and say so.
The page-shape contract lives in `skyrim-nexus-publishing`; the release gate that checks the
public surface lives in `release-checklist`.

## Public does not mean private

GitHub README, CHANGELOG, release bodies and docs are public even though an agent can edit them later. They may carry versions and per-release facts. They may not carry personal names, machine paths, drive letters, home folders, this PC's layout, or session stories. Those stay in the private profile or a local handoff. Say what the product did. A public repository login already used as the author is not personal data.

## Copy the user will paste somewhere

Text written for the user to post - a chat-server announcement, a guide for a community, an article for a model-sharing site - is delivered ready to paste:

- One fenced code block per destination, holding the whole text, so one copy takes all of it. Never split one post across several blocks or mix prose between them.
- No fenced block inside that block: a nested fence ends it early and the copy stops there. Use indentation or the destination's own markup instead, and write in the markup the destination renders.
- Keep under the destination's length limit; when the text is longer, split at a section break into numbered blocks and say how many there are.
- Written in the user's voice, carrying the opinions and results the user stated. Commentary, sources and caveats go outside the block.
