---
name: software-design
description: "Software design: domain glossary and ADRs, module and API interfaces, specs, deprecation, issue triage, retros, and writing for agents."
---

# Software design

Design decisions outlive the code that first implements them: the words a
project uses, where its seams sit, what its interfaces promise, and how old
surfaces are retired. Pick the row that matches the task and read that
reference before deciding; several rows often apply.

| When | Read |
|---|---|
| A term is new, overloaded or contradicts `GLOSSARY.md`, or a hard-to-reverse decision may need an ADR | `references/domain-modeling.md` |
| Designing or reshaping a module's interface, placing a seam, deepening shallow modules, comparing alternative interfaces | `references/module-design.md` |
| Designing endpoints, schemas, type contracts, component props, error formats, pagination or idempotency keys | `references/api-and-interface-design.md` |
| A settled conversation must become a written spec before planning | `references/spec-writing.md` |
| Replacing or sunsetting a system, API or feature, removing zombie code, or a zero-downtime schema change | `references/deprecation-and-migration.md` |
| Triaging issues or external pull requests into states, or writing a brief an agent will implement later | `references/triage.md` |
| The user asks for a retrospective on a session: what to change in steering files, checks and tools | `references/retro.md` |
| Writing or pruning a skill, `AGENTS.md`, `CLAUDE.md`, a pointer line or an agent brief | `references/writing-for-agents.md` |

## Shared rules

- Use the project's glossary terms and the module vocabulary (module,
  interface, depth, seam, adapter, leverage, locality) exactly; do not drift
  into synonyms mid-design.
- Respect existing ADRs in the area; re-open one only with a new ADR that names
  what changed.
- Every design output ends on a checkable criterion: the reference's "Done
  when" list, not "looks good".

## Neighbours

- Interview or stress-test before the design is settled: `brainstorming`,
  `grilling`. Throwaway answer to one design question: `prototype`.
- Steps after the spec: `writing-plans`. Architecture scan for deepening
  candidates: `improve-codebase-architecture`.
- Compatibility, schema and local-data migration mechanics:
  `reliability-engineering`. Per-session repo sweep and reply rules:
  `repo-inbox`. Skill packaging and evals: `writing-skills`. Lessons for a
  bundle owner: `self-improvement`. Diagrams of a design: `diagram-design`.

Each reference names the upstream skill it was adapted from.
