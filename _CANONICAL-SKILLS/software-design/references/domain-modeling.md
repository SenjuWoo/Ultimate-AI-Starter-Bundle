# Domain modeling

Use when a design conversation changes what the project's words mean: a new
concept, an overloaded term, a boundary between two concepts, or a decision
worth recording. Reading `GLOSSARY.md` for vocabulary is a one-line habit any
task does; this reference is for changing the model, not consuming it.

## Where the model lives

- One bounded context (most repos): `GLOSSARY.md` at the root, decisions in
  `docs/adr/`.
- Several contexts: `GLOSSARY-MAP.md` at the root lists each context, where its
  `GLOSSARY.md` and `docs/adr/` live, and how the contexts relate. System-wide
  decisions stay in the root `docs/adr/`. When the topic's context is unclear,
  ask which one it belongs to.
- Create files lazily: the glossary when the first term is resolved, `docs/adr/`
  when the first ADR is needed.

## During the conversation

1. **Challenge against the glossary.** A term used differently from its entry is
   called out at once: "The glossary defines cancellation as X; you seem to mean
   Y. Which is it?"
2. **Sharpen fuzzy words.** Propose one canonical term for a vague or overloaded
   one ("account": the Customer or the User?).
   **Qualify generic nouns** within one context when bare words collide
   (**Message Action**, not **Action**); leave them bare across contexts where
   the context already qualifies them.
3. **Probe with concrete scenarios.** Invent edge cases that force a precise
   boundary between two concepts.
4. **Cross-check the code.** When the user states how something works, check
   whether the code agrees, and surface a contradiction ("the code cancels whole
   Orders; you said partial cancellation exists").
5. **Write it down as it resolves.** Update `GLOSSARY.md` the moment a term
   settles; never batch the updates for later.

## Glossary format

```md
# {Context name}

{One or two sentences: what this context is and why it exists.}

## Language

**Order**:
{One or two sentences defining what it IS.}
_Avoid_: Purchase, transaction
```

- Be opinionated: pick the best word and list the rest under `_Avoid_`.
- One or two sentences per term; define what it is, not what it does.
- Bold other glossary terms inside a definition (`**Customer**`).
- Only terms specific to this project. General programming concepts (timeouts,
  error types, utility patterns) stay out even when used everywhere.
- Group under subheadings when clusters emerge; a flat list is fine otherwise.
- No implementation detail. The glossary is not a spec, scratch pad, or decision
  log.

`GLOSSARY-MAP.md` lists contexts as links with one line each, then a
Relationships section naming how they talk (events, shared ID types).

## ADRs

Offer an ADR only when all three hold:

1. **Hard to reverse**: changing your mind later costs real work.
2. **Surprising without context**: a future reader would ask "why this way?"
3. **A real trade-off**: genuine alternatives existed and one was chosen for
   stated reasons.

What qualifies: architectural shape, integration patterns between contexts,
technology choices with lock-in (not every library), ownership and scope
decisions including the explicit no's, deliberate deviations from the obvious
path, constraints invisible in the code (compliance, partner latency budgets),
and non-obvious rejected alternatives.

Format: `docs/adr/NNNN-slug.md`, numbered one above the highest existing file.
The body can be one paragraph: context, decision, why. Add `Considered options`
or `Consequences` only when they carry information a reader needs.

When the code moves on from an ADR, write a new ADR for the new decision, list
the old approach under its considered options with why it was dropped, and
delete the old ADR (history keeps it). Delete any ADR that fails the three-part
bar.

## Done when

Every term resolved in the session is in the right glossary with an `_Avoid_`
line where synonyms existed, the code and the glossary agree or the mismatch is
reported, and each qualifying decision has an ADR or an explicit "not recorded"
reason.

Adapted from mattpocock/skills `domain-modeling` (MIT).
