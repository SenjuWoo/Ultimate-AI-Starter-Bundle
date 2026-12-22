---
name: code-review-skill
description: "Code review for PRs, architecture, security, performance, maintainability, and language defects."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
  - WebFetch
---

# Code Review Skill

Find what will break, prove it, and say how bad it is. Leave formatting, import
order and anything a linter already reports to the tooling.

## How a finding earns its place

- **Prove a suspected bug.** Run it: a failing test, a one-off script, the built
  program. A finding you could not run is marked as unproven, with the input that
  would trigger it.
- **Trace behavior, not text.** For every behavior change follow one concrete
  timeline through the new code: something happening _during_ something else, a
  restart, the end state. Text-only review passes race and restart bugs that a
  timeline catches, and a diff that was never run is a claim, not a review.
- **Open the callers.** A changed signature, default, config key or return value
  is reviewed at every place that reads it, not only in the diff.
- **Look for the existing helper** before accepting a new one.
- **Future-proofing:** flag a hard-coded version, path, tool name or "only X" rule
  that would refuse a valid newer route.
- **Check version-bound claims** against the version the project installs. Many
  "bugs" are correct for an older or newer release; see
  [Common Bugs](reference/common-bugs-checklist.md).
- For visual or interactive changes, measure the result with `eyeproof` instead of
  judging from the CSS or scene code.

Report each finding with `file:line`, the input or state that triggers it, the
wrong result, and the fix. Order by severity:

- `[blocking]` must be fixed before merge
- `[important]` should be fixed; say why if it stays
- `[nit]` optional

End with a clear verdict: approve, or the list that blocks it. No finding is a
valid result; never pad the list.

## Two-axis review since a fixed point

For a branch or PR-sized diff, review two independent axes separately —
never let one axis pass mask the other:

1. **Pin the fixed point.** `git rev-parse <fixed-point>` (commit, tag, branch,
   PR base), then `git diff <fixed-point>...HEAD` for the scope, including
   untracked files. Verify the rev-parse and that the diff is non-empty
   before thinking.
2. **Standards axis.** Repo-documented standards first (contributing rules,
   `CODING_STANDARDS.md`, `.editorconfig`, lint configs, instruction files),
   then the smell baseline below. Repo standards override the baseline
   everywhere they conflict; document smells as judgement calls only when
   they are not already captured by tooling, and skip anything tooling
   enforces. Smell baseline: *Shotgun Surgery*, *Divergent Change*,
   *Speculative Generality*, *Refused Bequest*, *Middle Man*, *Feature Envy*,
   *Inappropriate Intimacy*, *Mysterious Name*, *Duplicated Code*, *Primitive
   Obsession*, *Dead Code*, *Laziness*, and the test smells: tautological or
   implementation-coupled tests, and mocks that don't match the real
   dependency's behavior.
3. **Spec axis.** Identify the originating spec/issue/PR description, then
   check: missing requirements, unrequested scope, wrong implementation of
   a stated requirement. Quote the spec line for each finding.

Run the axes as two parallel agents only when the diff is big enough to pay
the cold-start cost (see AGENT ECONOMICS in the contract; under about 20
changed lines, always inline both axes in the main context). Standards first in the report, then Spec,
each finding labelled by axis — never aggregate counts across the two.

Adapted from mattpocock/skills `code-review` (MIT).

## References

| Read | When |
|---|---|
| [Security Review](reference/security-review-guide.md) | The diff touches login, tokens, URLs the server fetches, paths, shell commands, uploads or access checks |
| [Common Bugs](reference/common-bugs-checklist.md) | The diff uses a framework listed there; version-bound traps that look fine on the page |

Neighbours: `reliability-engineering` (state, retries, migrations, processes,
shell quoting), `software-design` (module and API shape), `skyrim-code-review`
(Papyrus, plugins, SKSE). Open security alerts of the repository: `uabs alerts`.

## Concern radar (advisory)

Before a costly implementation, release or architecture change, spend one pass on
the concerns below. Report only what the evidence supports, in five lines each:
observation, evidence, impact, adjustment, and whether the work continued.

- A component is unnecessary for the people who will use it.
- An installed tool already solves this; a new dependency duplicates it.
- An offline artefact is being built for a user who only needs the online path.
- The change grows size, cost, maintenance or install complexity without a
  measurable benefit.
- A version or compatibility assumption is stale (check, do not guess).
- The approach contradicts the project's `VISION.md`.
- The agent is about to stop after a partial result.

Rules: never invent a concern to fill the list, never use this section to avoid
finishing the task, and keep routine output to the findings that would change a
decision. This is advice, not a gate — a confirmed instruction still wins.
