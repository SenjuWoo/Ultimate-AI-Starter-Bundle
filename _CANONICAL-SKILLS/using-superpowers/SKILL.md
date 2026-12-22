---
name: using-superpowers
description: "Use at the start of a session to know how skills work: load a skill when its description matches the task, process skills before domain skills, user instructions first."
---

<SUBAGENT-STOP>
If you were dispatched as a subagent to execute a specific task, ignore this skill.
</SUBAGENT-STOP>

## When to load a skill

Load a skill when its description matches the task, before you start that part of the work. Reading the matching skill beats guessing at a domain. If it turns out not to fit, say so in one line and continue without it. Skills do not need to be loaded for a quick question, a one-line edit or a lookup that no description matches.

Requested skills (the user names one, or types `/name`) are always loaded.

## Order

When several skills apply, process skills come first: they set the approach, then domain skills carry it out.

- Building something whose direction is open and costly to undo → brainstorming first, then the domain skills. A clear or cheap-to-redo request goes straight to the domain skills.
- A bug or unexpected behaviour → systematic-debugging first, then the domain skills.

Follow a loaded skill's steps; if it has a checklist, track each item.

## Platform adaptation

If your harness appears here, read its reference file for tool-name mapping:

- Claude Code: `references/claude-code-tools.md`
- Codex: `references/codex-tools.md`
- Pi: `references/pi-tools.md`
- Antigravity: `references/antigravity-tools.md`
- Hermes Agent: `references/hermes-tools.md`
- Muse: `references/muse-tools.md`

## Precedence

User instructions (CLAUDE.md, AGENTS.md, GEMINI.md, direct requests) take precedence over skills, and skills over default behaviour.

---

## Bundle note

This skill is bundled so every provider can follow it as markdown.
For native slash commands / hooks, install upstream: https://github.com/obra/superpowers
If the plugin is not installed, still follow this SKILL.md text.
