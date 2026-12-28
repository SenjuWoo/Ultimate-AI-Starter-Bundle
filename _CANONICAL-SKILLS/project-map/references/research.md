# Project map research notes

Checked 2026-12-28 against the public docs. These sources shape the bundle's
`PROJECT-MAP.md` workflow; re-check the links when changing the guidance.

| Source | What it supports | What the bundle does |
|---|---|---|
| Claude Code docs, "Best practices" — https://code.claude.com/docs/en/best-practices | Keep always-loaded instructions short; tell the model what it cannot see; procedures belong in skills or path-scoped rules; deterministic checks belong in hooks or scripts | One short always-on rule; full procedure in this skill (`project-map`); `uabs map check` is the deterministic check |
| Claude Code docs, "How Claude remembers your project" — https://code.claude.com/docs/en/memory | `CLAUDE.md`/`AGENTS.md` are every-session context, not enforcement; keep only facts needed every session and move multi-step procedures to skills or `.claude/rules/` | `PROJECT-MAP.md` is read on demand by the agent, with a pointer in the always-on contract; the template is one page, not a dump |
| AGENTS.md — https://agents.md/ | A README for agents: setup commands, tests and conventions in one predictable file shared by many harnesses | `PROJECT-MAP.md` stays harness-neutral Markdown so Claude, Codex, Grok, Kimi, Hermes and Antigravity all read the same map |
| Chroma, "Context Rot" (July 2025) — https://www.trychroma.com/research/context-rot | Accuracy degrades as input grows even on simple tasks, so more context is not free | Hard 250-line check budget, stale-row deletion, no logs/status/code pastes; map points at files instead of copying them |
| Cline Memory Bank — https://docs.cline.bot/best-practices/memory-bank | Separate current focus (`activeContext`), progress (`progress`) and architecture/patterns (`systemPatterns`, `techContext`) | `STATE.md` = progress/handoff, `PLAN.md` = tasks/decisions, `PROJECT-MAP.md` = structure/wiring, `VISION.md` = art direction |
| Aider repository map — https://aider.chat/docs/repomap.html | A compact structural index of files and relationships is more useful per token than a full source dump | Entry points + File map + Wiring + Edit here: paths, roles and connections only |
| Agent Skills progressive disclosure (Anthropic engineering) | Load a small description first, then the body, then references only when needed | The skill description is in the skill index; the template/research live in tier-3 files; always-on contract only names the workflow |

Design consequences applied here:

- The always-loaded contract names `PROJECT-MAP.md` in one line; the procedure
  and checklists live in the `project-map` skill.
- `uabs map check` verifies real paths and top-level coverage, so an unmapped or
  stale map is visible instead of trusted.
- `STATE.md` no longer duplicates the structure table; it points to
  `PROJECT-MAP.md` so one fact has one home.
