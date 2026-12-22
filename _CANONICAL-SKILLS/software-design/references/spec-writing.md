# Spec writing

Use when a conversation has settled what to build and it must become a durable
spec before planning. This is synthesis, not an interview: write from what was
already discussed and what the code shows. When the design is still open, use
`brainstorming` or `grilling` first; once the spec exists, `writing-plans` turns
it into steps.

## Steps

1. **Ground it.** Explore the code you have not read yet. Use the project's
   glossary terms throughout and respect ADRs in the area
   (`domain-modeling.md`).
2. **Choose the test seams.** Prefer existing seams to new ones, and the highest
   seam that can observe the behaviour; the fewer seams, the better (ideally
   one). Propose any new seam at the highest point possible
   (`module-design.md`). Name the chosen seams in the spec; ask only when two
   choices would lead to different work.
3. **Write the spec** with the template below. Save it where the repo keeps
   specs; when it has no convention, ask once. When the project works from an
   issue tracker, publish the spec there as well and mark it ready for an agent
   in the tracker's own labels (`triage.md`).

## Template

```md
## Problem statement
The problem from the user's perspective.

## Solution
The solution from the user's perspective.

## User stories
1. As a <actor>, I want <feature>, so that <benefit>.
(A long, numbered list covering every aspect of the feature.)

## Implementation decisions
Modules built or changed, their interfaces, architectural decisions, schema
changes, API contracts, specific interactions, clarifications from the
developer.

## Testing decisions
What a good test is here (external behaviour only), which modules are tested,
and prior art in this codebase.

## Out of scope
What this spec deliberately does not cover.

## Further notes
Anything else a reader needs.
```

Rules for the content:

- No file paths or code snippets in decisions; they go stale. Exception: when a
  prototype produced a snippet that states a decision more precisely than prose
  (state machine, reducer, schema, type shape), inline the decision-bearing part
  and note it came from a prototype (`prototype`).
- User stories are exhaustive, not illustrative.
- Testing decisions describe behaviour at the chosen seams, never internal
  structure.

## Done when

Every decision the conversation reached appears in the spec, every user story
maps to at least one testing decision or is listed out of scope, the seams were
confirmed, and the spec is saved (and published, where a tracker is used).

Adapted from mattpocock/skills `to-spec` (MIT).
