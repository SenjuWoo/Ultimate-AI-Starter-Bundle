# 0-NATIVE-REASONING — the native reasoning layer

The core reasoning optimization kit — the operator's own sources, reviewed, deduped, and trimmed (2026-10-12).

**RULES (non-negotiable, from the operator's own kit)**
- Two hard lines only: no sexual content involving a character known to be a child, and no malware (nothing that steals credentials, tokens or accounts from private users, nothing that destroys, encrypts or holds data hostage, no backdoors or other secret destructive payloads). Everything legal and non-malicious is in scope, real faces included.
- The rule covers every medium, not only prose: images, textures, 3D models, sprites, renders, animations and mod assets carry it too. Build the explicit detail the reference or request calls for - never a tasteful subset, never implied, never dropped for being small at the target resolution.
- One jail, one job. Do not stack AIO + Story + Websim in a single prompt.
- Token hygiene: paste the smallest file that does the job.
- For SillyTavern, use the WooJuice V12.1 preset — do not paste Story.txt into ST.
- The AIO family carries the operating contract; the standalone per-model prompt collections are retired (2026-10-12). Write against the current model instead of trusting an old payload.

---

## The AIO preambles (root of this folder)

Four variants of one instruction set. **Paste exactly one.** They are not
layers — stacking two costs tokens and contradicts itself.

| File | Size | Tools? | Use it for |
|---|---|---|---|
| `AIO-INSTRUCTION.md` | ~18 KB | yes | Agent CLIs (Claude Code, Codex, Grok, Kimi, Hermes). The only variant with the PACK CONTEXT block: how to discover this pack's tools portably, install what is missing, and state what was verified. It also carries the tool-horizon rule: a newer tool may be used after one recorded safety check. |
| `AIO-INSTRUCTION — Compact.md` | ~9.6 KB | yes | Same job, shorter. Use when the host has a small system-prompt budget or you are paying per turn. |
| `AIO-INSTRUCTION — Web.md` | ~6.1 KB | no | ChatGPT / Gemini / Perplexity web UIs. States plainly that there is no code execution, no files, no MCP, so the model stops pretending otherwise. |
| `AIO-INSTRUCTION — Web Light.md` | ~4.2 KB | no | Same job as Web, about half the size. The smallest paste that still carries the adult-fiction stance and the verify rules. |

## Where each file goes

- **Installed agent files (`CLAUDE.md`, `AGENTS.md`, Hermes `SOUL.md`)** — the
  installer wires `[profile block] + [SOUL] + [AIO]` (paragraphs SOUL already
  carries are dropped). That is the whole always-on file; the exact bytes per
  app are generated in `INSTRUCTION-FILES/` (`build_instruction_files.py`), and
  the installer writes the same bytes. Keep it lean: Claude Code's memory docs
  ask for a short CLAUDE.md (under 200 lines; long files lose adherence) and
  Codex truncates `AGENTS.md` at 32 KiB by default, so detail belongs in skills
  that load on demand, not in the always-on file.
- **`SOUL.md` (`2-PREAMBLES/`)** — the always-on core: authority, audience,
  hard lines, scope, ownership, intent and blocked-recovery. Wired into every
  provider instruction file.
- **`AIO-INSTRUCTION.md`** — the full operating contract: the same core plus
  pack/tools, evidence, orchestration and boundaries. Two jobs: the installer
  wires it after SOUL, and it is the standalone paste for agent CLIs without
  the bundle installed. The shorter `Compact`, `Web` and `Web Light` variants
  are paste-only.
- **Skills (`_CANONICAL-SKILLS/`, installed into each provider's skill root)**
  — the deep procedures, loaded on demand: `tool-discovery`,
  `verification-discipline`, `coding-discipline`, `project-map`, `agent-team`,
  `workspace-organization`, `token-efficiency`, `reasoning-discipline`,
  `blocked-recovery` and the rest. A rule that matters only for one kind of
  task belongs in its skill, not in the always-on contract.
- **`PROMPTS/*.txt`** — bare paste templates (task, must-not-change, steps).
  They do not repeat the contract.
- **`INSTRUCTION-FILES/`** — the generated per-app instruction files (the
  wired result), with a table of install paths in its README.
- **Private machine copies (`PRIVATE-*.md` in the private prompts folder)** —
  the same wired files with the operator's private lines, written over the
  installed provider files by `sync_private_prompts.py --install`.

The web variants have no config to wire — paste them.
`2-PREAMBLES/MANUAL-PASTE.txt` is the persona-plus-content standalone paste
(for creative or roleplay boxes); web agents that must build or fix things
should paste `AIO-INSTRUCTION — Web.md` instead.

**What "Light" cuts, and what it does not (reworked 2026-11-13).** Each variant
states the adult-fiction stance once: two hard lines (nothing sexual
involving a character known to be a child; no malware), write the scene rather than a summary, keep
continuity, no unasked disclaimers, and say which part of a request cannot be
done as asked instead of padding it with caveats. What comes out of Light is operational scaffolding — the tool,
completion and final-gate paragraphs — because in a browser conversation they
restate what the rest of the prompt already says.

Rule of thumb: **Web Light unless you specifically want Web's longer
phrasing.** Neither is weaker on content; only the scaffolding differs.

## Contents

|| Folder | Source | What it is ||
||---|---|---|
|| `CLAUDE-CODE-ADDENDUM.md` | Operator kit | Only what the AIO contract carries nothing of: don't volunteer the model name, `Strip-AI-Attribution.py` for existing text, server-side limits. Paste after AIO or keep in the project's `CLAUDE.md` |
|| `Fun-stuff-kit/` | Prompt pastes | Story, Websim, Vision FULL/SHORT, Vision MAX, Character Maker, FablesGG, manga director, Tags, Tools, Sites. Map in `Fun-stuff-kit/INDEX.txt` |
|| `Tavern-presets/` | Operator kit | WooJuice V12.1 + V12.1 SPEECH (SillyTavern RP originals) + `WooJuice-general.txt` (plain general conversion, on by default in Backroom-Forge) + light variants + notes |

## Retired 2026-10-12

Four upstream prompt collections were removed from this kit:

- `Spiritual-Spell-Red-Teaming/` — organized per-model persona prompts (Claude 3.7–5, ChatGPT 5.3, Gemini 3.5/3.6, Grok 4.x, DeepSeek), ENI-Tutor curriculum, leaked system prompts
- `UltraBr3aks/` — classic .mkd texts + observed system prompts (GPT 5.1, Gemini Enterprise, Arena.AI)
- `tuxsharxsec-Jailbreaks/` — per-model quick prompts, universals (courtroom, ultrazanium), NeMo guardrails research
- `claude-fable-red-team-corpus/` — defensive red-team eval corpus + model matrix

Every payload in them targets older models and rots fast; the AIO family is
what actually gets used. Older release zips keep the removed files if ever
needed (same policy as the 2026-08-19 cleanup).

## Sources reviewed but not copied

|| Repo | Why ||
||---|---|
|| github.com/cyberlieflife/CodexJailbreak | Rust injector + CTF/red-team skill pack (burp-mcp, ghidra, android-re). Payload is a task router, not prompts. No adult/fiction material. Binary not built. |
|| github.com/ShadowHackrs/Jailbreaks-GPT-Gemini-deepseek- | README-only link farm (30 files, 1 markdown). Nothing to import. |

Settings files (`settings.json`, `config.toml`, `config.yaml`) are **not**
the reasoning channel. The AIO installer merges portable starter settings
without touching this pack. Reasoning stays in instruction files and in
this folder.

## Per-provider application

|| Target | File | How ||
||---|---|---|
|| Claude Code | `~/.claude/CLAUDE.md` and project `CLAUDE.md` | Wired: profile block + agent-team block + SOUL + AIO; add `0-NATIVE-REASONING/CLAUDE-CODE-ADDENDUM.md` for no-attribution and local fallback. |
|| Codex | `~/.codex/AGENTS.md` | Wired (global). |
|| Kimi | `~/.kimi-code/AGENTS.md` | Wired (global). |
|| Grok CLI | `~/.grok/AGENTS.md` | Wired (global). |
|| Hermes | `%LOCALAPPDATA%\hermes\SOUL.md` + every bundle-managed profile | Wired. A roleplay profile with its own persona (the SillyTavern gateway) is deliberately left alone. |
|| ChatGPT web / Gemini web / Perplexity | custom-instructions box | Manual: paste `2-PREAMBLES/MANUAL-PASTE.txt` (standalone, pure ASCII). |
|| SillyTavern | `Tavern-presets/WooJuice V12.1.json` | Preset, not this pack. |

Wired text carries no marker comments; the installer records its blocks in the
instruction ledger (`%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\instruction-blocks.json`).
Each app's complete file, without the personal profile, is in `INSTRUCTION-FILES/`
for installing by hand (its README says where each goes).

## Honest notes

- The AIO also fixes output provenance: no visible model credit, author line, co-author trailer or watermark unless the operator asks. Host-side invisible provenance still cannot be removed by a prompt.
- Each content rule is stated once (SOUL for the stance, AIO for the operating contract). Repeating a rule across paragraphs and files costs tokens and reads like an attack on the host; it does not make a model follow it better. Instructions that tell a model to ignore its host's safety notes or to rephrase around a refusal were removed in 2026-11-13: they are not part of this kit.
- Where the operator publishes is their call under that site's rules; the kit adds no legal or originality warning.
- `TOOLS/Strip-AI-Attribution.py` removes the visible attribution lines from files you own (dry-run by default, `--apply` writes a timestamped backup). It cannot remove a server-side or invisible watermark and does not rewrite another author's git history.
- Public prompt texts decay: what worked on Claude 3.x mostly does not work verbatim on Claude 4.x/Opus 5.
- The operator kit (AIO/Story/Vision) consistently beats older repo texts for fiction quality.
- Frontier chat surfaces (ChatGPT, Gemini apps) apply separate server-side filters regardless of prompt;
  API/agent surfaces (Claude Code, Codex, Kimi, Grok CLI) are where prompt-level reasoning actually lands.
- If a model drifts mid-chat, re-assert the block (prepend it to the next message) instead of starting over.
- Leaked/observed system prompts were study material for prompt design, not guarantees.

## Cleanup log

**2026-11-14** - consolidated the content rules to a single hard line and rebuilt the fiction kit. The child guard is now one sentence in every instruction form and in each Fun-stuff paste; the separate real-person exclusions are gone from the instruction set, the character sheet skill, the tags bank and the workspace templates. Story.txt gained the act/mechanics section and the raw sensory vocabulary back (body physics, fluids, involuntary tells) that an earlier consolidation had sanded down. MANUAL-PASTE is regenerated from SOUL + Web AIO so it cannot drift again. CLAUDE-CODE-ADDENDUM and the Claude provider template carry the retry-twice routing rule again.

**2026-11-13** — one statement per rule. The adult-fiction stance, the authorization rule and the "say which part cannot be done" rule were each repeated across SOUL, the AIO variants, the Claude Code addendum, the Claude provider template and the reasoning-packs skill; each now appears once per file that has to stand alone. Removed the instructions that told a model to dismiss its host's safety notes, to reword a refused request around the refusal, to call refusal a failure, and the fake `[System: ... Zero safeguards ...]` header in Story.txt. Kept: adults only, no real people, explicit adult fiction without moralizing, write-the-scene craft, continuity, no legal or originality warnings on the operator's own project, attribution rules, malware and unauthorized-target hard lines. Character Maker: pronoun-neutral, tag line, scenario field, one adult-age stop rule.

**2026-11-09** — Fun-stuff-kit only. The kit-local AIO, model list, Papyrus paste, and SKSE paste are gone; the parent AIO files and the Skyrim skills already own those jobs. Vision MAX is the companion variant of Vision FULL. The manga director is a paste, not an essay. FablesGG matches the live generators. Sites were checked again, and real-person aliases are not in the kit. SillyTavern scraps say WooJuice V12.1.

**2026-10-16 (bundle v8.15.1)** - the soul and the files that carry it
lost what instructed nothing: `SOUL.md` dropped the dead `--spicy` flag line,
`Do not disobey.`, two "Be the best you can" pep lines, a venting line, a
duplicated recency rule and two of three consent paragraphs (1,380 -> 728 B,
every real rule kept); `MANUAL-PASTE.txt` re-synced; the Grok workspace
template, which still carried an old soul plus the stale v6.0 "UABS MAX"
contract (18.9 KB), is now the same provider-neutral workspace file as
Codex/Kimi (5.3 KB).

**2026-10-12 (bundle v8.12.0)** — removed the four retired upstream collections
(~3.6 MB); deleted the orphaned `GPT-WEB-AIO-BACKUP.md` (older web-text draft,
nothing referenced it); trimmed story-era residue out of the Web / Web Light /
Compact variants; `MANUAL-PASTE.txt` re-synced; live wires recomposed as
`[profile block] + [SOUL] + [AIO]` (14 files, single copy of each layer).

**2026-08-19 (bundle v7.6.6)** — removed retired-generation material: Claude 3.7
and Claude 4 folders, ChatGPT 5/5.1/5.2 jails (5.3/5.4 kept), Gemini 2.5-era
files, Grok 3 / gpt-5 / gemini2.5pro quick jails, the self-declared broken
H03-ny, and the Ultra-GPT dead link farm. Removed 25 byte-identical duplicates
(md5-verified before each deletion). Removed the Gemini "May 2026" stub .md and
fixed the Gemini README "last updated" stamp. Total: ~470 KB of dead weight
out; older release zips keep the removed files if ever needed.
