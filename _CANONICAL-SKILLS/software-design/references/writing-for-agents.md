# Writing for agents

Use when writing or editing anything an agent reads: a skill, `AGENTS.md`,
`CLAUDE.md`, a reference reached by a pointer, a brief. Packaging, evals and
discovery testing of skills belong to `writing-skills`; this reference is the
prose. The goal is a predictable process: the agent takes the same path through
the document on every run.

## Context pointers

A **context pointer** is always-loaded text that names out-of-context material
and the condition for reaching it: a skill description, an `AGENTS.md` line, a
row in a router table. Its wording, not its target, decides whether the agent
reaches the material. A must-have target behind a weak pointer is a variance
bug: sharpen the wording first; inline the material only if that fails.

- Front-load the leading word; the first words do the triggering.
- One trigger per **branch** (a distinct case the material handles). Synonyms
  for one branch are one branch written twice.
- Cut identity the body already states.

## Two loads

- **Context load**: always-loaded text spends tokens and attention every turn,
  whether or not it fires.
- **Cognitive load**: the human must remember which documents exist and when to
  use them. Spend it where human judgement matters.

Material behind a pointer costs only the pointer line. In this bundle that is
why gaps are folded into router skills with reference files rather than new
index entries.

## Information hierarchy

A document holds **steps** (ordered actions) and **reference** (rules, facts,
definitions consulted on demand). Place each piece on the ladder:

1. In-file step: what the agent does, in order.
2. In-file reference: consulted on demand; a flat peer set is fine.
3. Disclosed reference: a separate file behind a pointer.

**Progressive disclosure** moves material down the ladder to keep the top
legible. Test: inline what every branch needs; disclose what only some branches
reach. Reference left inline between steps buries the steps.
**Co-location**: keep a concept's definition, rules and caveats under one
heading. **Sprawl** (too long even when every line is live) is cured by
disclosure and by splitting per branch or sequence.

## Completion criteria

Every step ends on a condition that says it is done.

- **Clarity**: a vague bound ("understanding reached") invites premature
  completion, pulled by the steps still ahead. Sharpen the bound first. Only if
  it stays fuzzy and rushing is observed, hide later steps, and only across a
  real context boundary (a hand-off or sub-agent); an inline call hides nothing.
- **Demand**: "every modified model accounted for" forces legwork that "produce
  a change list" does not. Demand binds flat reference too ("every rule
  applied"). The strongest criteria are checkable and exhaustive.

## When to split

- **By sequence**: when later steps tempt the agent to rush the current one.
  Merging sequences exposes later steps and invites the same rush.
- **By invocation** (skills): a model-invoked skill keeps a description so the
  agent or another skill can fire it, at permanent context load. A user-invoked
  skill (`disable-model-invocation: true` where the host honours it) costs no
  context load but only a human can start it, and no other skill can reach it.
  Split off a model-invoked skill only for a distinct trigger word you actually
  use, or when another skill must reach it. Reference shared by two user-invoked
  skills goes in a plain file both point to. Many user-invoked skills are
  indexed by one router skill that names each and when to use it.

## Leading words

A **leading word** is a compact concept the model already knows (_tracer
bullet_, _fog of war_, _tight_ loop, a _red_ test) used as a token, never
explained twice. It anchors behaviour cheaply in the body and makes pointers
fire more reliably when the same word is used in prompts and code. Prefer an
existing word to a coined one; a coined word must be defined and recruits no
prior. Hunt for triads and sentence-long gestures that collapse into one word.

**Negation** is the failure beside it: a prohibition puts the forbidden
behaviour into context. State the positive target ("write one-line comments").
Keep a prohibition only as a hard guardrail with no positive phrasing, and pair
it with the target behaviour.

## Pruning

- **Single source of truth**: each meaning lives in one place; duplication costs
  maintenance and inflates a meaning's prominence.
- **The environment is a source of truth** (scripts, config, directory layout,
  `--help`). Restating it is a cache that goes stale; cache only what the agent
  cannot look up cheaply: unwritten conventions, reasons, gotchas.
- **Relevance**: delete lines that never bear on the task or describe a stale
  world; without pruning, stale layers settle as sediment.
- **No-ops**: delete whole sentences that do not change behaviour versus the
  model's default. Settle disagreements by running the document, not by debate.
  A weak leading word (_be thorough_) is a no-op too; replace it with a stronger
  one (_relentless_).

## Done when

Each pointer names its branches with a front-loaded trigger, each step ends on a
checkable criterion, reference that only some branches need is disclosed, and a
no-op pass removed every sentence that does not change behaviour.

Adapted from mattpocock/skills `writing-for-agents` (MIT).
