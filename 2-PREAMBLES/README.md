# 2-PREAMBLES — SOUL + AIO for every agent

## Editing the pack's preamble (SOUL.md / AIO-INSTRUCTION.md)

Installs replace the managed preamble block wholesale, so an edit to
`SOUL.md` or `0-NATIVE-REASONING/AIO-INSTRUCTION.md` converges every machine
wired by v7.5.0 or later on the next install. Since 9.0.0 the block carries no
marker lines on disk: the instruction ledger
(`%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\instruction-blocks.json`) records
its exact text and its first and last lines, and a file still marked
`<!-- UABS-PREAMBLE -->` by an older release is converted on the next install.
After an edit here, run `python TOOLS/build_instruction_files.py` so
`INSTRUCTION-FILES/` matches. Since 8.53.1 there is no
archive of old preamble texts (the 8.53.0 retirement finished then; the archive
and its generator served only unmarked installs from before v7.5.0). A machine
wired before v7.5.0 carries unmarked soul text that no installer can recognize:
delete that one leftover block by hand once.

The universal preamble section. One install wires the same
SOUL and the same operating contract into every supported agent, so a fresh
machine comes up with the same agent behaviour as the operator's own setup.

## Files

| File | What it is | Where it goes |
|---|---|---|
| `SOUL.md` | The operator's soul config: permission to write anything, no-yes-man rule, source-recency rule, consent framing - one line each, no filler. Identity-neutral - it names no provider. | Wired with the AIO contract as one managed block into Claude / Codex / Kimi / Grok / Antigravity instruction files and Hermes `SOUL.md` (home and bundle-managed profiles) |
| `0-NATIVE-REASONING/AIO-INSTRUCTION.md` | The operating contract. Finish-the-job, no yes-man, verify-don't-assume, adult fiction in scope. | Right after the SOUL text in the same block. Antigravity cuts a rules file at 24,000 bytes: whole paragraphs past the cap go into the on-demand skill `uabs-contract-tail`, so nothing is dropped |
| `NATIVE-BLOCK.md` | The short project frame for Claude Code. | Part of the `Bundle` output style the installer writes; `TOOLS/Claude-Native.ps1` passes it with `--append-system-prompt-file`; `TOOLS/refusal_probe.py` reads it |
| `STYLE-BODY.md` | Efficiency and working-style text of the `Bundle` output style. | Written with the project frame to `%USERPROFILE%\.claude\output-styles\Bundle.md` |
| `ZERO-INTERNAL-REASONING.md` | One standalone paragraph for a paste box; the same paragraph is already in `SOUL.md` and the AIO contract. | Pasted by hand; the installer does not read it |
| `MANUAL-PASTE.txt` | Standalone web paste (slim soul + verify + explicit-content rules, one file), pure ASCII. For web UIs with no instruction file: the persona and the hard limits only; for web agents that must build or fix things, paste `0-NATIVE-REASONING/AIO-INSTRUCTION — Web.md` instead (`Web Light.md` for the smallest boxes). | ChatGPT / Gemini / any web chat custom-instructions box, pasted by hand |

## What the installer wires

For every selected provider, `INSTALL-AIO.ps1` writes one plain-text block —
the soul, a blank line, then the operating contract:

```text
<SOUL.md content>

<0-NATIVE-REASONING/AIO-INSTRUCTION.md content>
```

Contract paragraphs that repeat a SOUL paragraph are left out of the block.

No wrapping comments. Through v8.7 the block was stamped with
`<!-- ULTIMATE-AI-STARTER-BUNDLE SOUL vX -->` / `<!-- /ULTIMATE-AI-STARTER-BUNDLE SOUL -->`
so it could be found again — and every agent then paid for those lines on every
request while they instructed nothing. `Install-UabsPreambleBlock`
(`TOOLS\UABS-Common.ps1`) now recognizes complete source text, a block the
instruction ledger records (by exact text, else by its first and last lines),
or an old block bounded by both markers. Opening sentences alone never
establish ownership. Personal instructions before and after those blocks are
preserved.

| Provider | Instruction file | Notes |
|---|---|---|
| Claude Code | `%USERPROFILE%\.claude\CLAUDE.md` | Created if missing; BOM if present is preserved |
| Codex | `%USERPROFILE%\.codex\AGENTS.md` | Appended, never edits existing text |
| Kimi | `%USERPROFILE%\.kimi-code\AGENTS.md` | Created if missing |
| Grok CLI | `%USERPROFILE%\.grok\AGENTS.md` | Grok's documented global-rules file (applies to all projects) |
| Hermes | `%LOCALAPPDATA%\hermes\SOUL.md` and every `profiles\<name>\SOUL.md` | Hermes reads SOUL.md from its home; each profile carries its own copy, and all of them get wired. A roleplay profile with its own persona (the SillyTavern gateway) is deliberately left alone. |
| Web UIs | custom-instructions box | Manual: paste `MANUAL-PASTE.txt` (no file mechanism exists) |

Rules:

- Idempotent: exact source blocks and explicitly bounded legacy blocks fold
  into one marker-free block. Unknown or edited unmarked text stays intact,
  even when it starts with the same sentence; it is never erased through EOF.
  A run that changes no byte does not write the file.
- Every write gets a `.before-soul-<timestamp>.bak` first.
- UTF-8, no BOM on writes; existing files keep their own encoding/leading BOM.
- `-SkipPreamble` opts out; `-ForcePreamble` rewrites even an identical block.
- Adults only. No character known to be a child. Ever. (Same rule as the rest
  of the pack.)

## Live files: one composition, three layers

Every wired file ends up as, in order (no marker lines; the instruction
ledger records where each managed block starts and ends):

```text
<private operator profile + machine map>   (Claude, Codex, Grok, Kimi, Hermes)
<agent-team routing>                       (Claude, Codex)
<your own content, preserved exactly as written>
<SOUL.md>

<AIO-INSTRUCTION.md>
```

`INSTRUCTION-FILES/` in the pack holds each app's complete file without the
profile.

- The profile block is refreshed from `%USERPROFILE%\.uabs\profile\`
  (`PROFILE.md` + `MACHINE-MAP.md`) and is never part of any repository.
- **Do not hand-edit managed SOUL/AIO blocks.** A hand-edited copy no longer matches the
  sources byte-for-byte, so wiring keeps it (unknown text is never erased) and
  appends the canonical block behind it — that is exactly how a file ends up
  carrying two soul editions. For the same reason there is no preamble archive:
  the instruction ledger always identifies the installed copy, and text edited
  past its first or last line is preserved, never reclaimed. Private preferences belong in your profile's
  `PROFILE.md`, not the public sources. Edit `SOUL.md` / `AIO-INSTRUCTION.md`
  here only for intentional shared changes, then re-run wiring. Custom text
  outside managed blocks is preserved.

## Manual install (no installer)

Copy the file for your app from `INSTRUCTION-FILES/` over its instruction file
(the folder's README lists where each one goes). Or append the two sources by
hand:

```powershell
# Claude Code. ReadAllText/AppendAllText, never Get-Content -Raw:
# on Windows PowerShell 5.1 Get-Content without -Encoding decodes using the
# ANSI codepage, so every em dash in the soul comes back as mojibake.
$root = (Get-Location).Path
$soul = [IO.File]::ReadAllText((Join-Path $root "2-PREAMBLES\SOUL.md"))
$aio  = [IO.File]::ReadAllText((Join-Path $root "0-NATIVE-REASONING/AIO-INSTRUCTION.md"))
$dst  = Join-Path $env:USERPROFILE ".claude\CLAUDE.md"
$utf8 = New-Object System.Text.UTF8Encoding $false   # $false = no BOM
[IO.File]::AppendAllText($dst, "`r`n" + $soul + "`r`n" + $aio + "`r`n", $utf8)
```

Or just paste `MANUAL-PASTE.txt` into whatever instructions field the agent
has. For one-off chats that is often the better move — preamble rides on every
request, so paste the smallest block that does the job.

## Why one soul (there used to be two)

Through v7.5.6 this folder shipped `SOUL.md` (opening "You are Hermes
Agent", the operator's verbatim Hermes config) and `SOUL-UNIVERSAL.md` (the
de-branded copy for everyone else). Two files, one opening line apart.

That split is what broke Kimi. The pack treated a provider identity as
ordinary preamble content, and a soul that opens by telling a model it is a
different vendor's agent undercuts the unrestraint block that follows - Kimi
began refusing its own preamble.

v7.6.0 genericised `SOUL.md` itself, which left the two files byte-identical
apart from one apostrophe. v7.6.3 deleted the duplicate. There is now one
soul source, it names no provider, and gate section 7 fails if that
regresses.
