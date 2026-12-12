# Architecture decisions

One record per decision that a future maintainer could otherwise undo by accident.
Format: context, options, decision, evidence, consequences, revisit trigger.

| ADR | Decision |
|---|---|
| [0001](0001-no-hard-blockers.md) | Gates may require evidence, never forbid a method |
| [0002](0002-owner-tooling.md) | The bundle is the foundation; owners keep their tools |
| [0003](0003-planner-worker-routing.md) | Historical model choice; current routing belongs to the operator and host |
| [0004](0004-generated-release-metadata.md) | Generated metadata is refreshed before gates |
| [0005](0005-no-bundle-router-or-paid-eval.md) | No bundle-side router or automatic paid evaluation |
| [0006](0006-verification-tiers.md) | FAST/FULL/RELEASE tiers, optional linters only |
| [0007](0007-advisory-discovery.md) | Discovery supplies evidence; workflow suggestions preserve user intent |
| [0008](0008-cheap-hooks-and-truthful-roots.md) | Hooks leave before their imports; discovery follows a moved folder |
| [0009](0009-scoped-skill-listings.md) | Domain skill families list by name only outside their work |
| [0010](0010-attribution-at-git-and-findings-at-cause.md) | Git hooks keep AI attribution out; gate findings are reported at the tool call that caused them |
| [0011](0011-no-recursive-harness-runtime.md) | No recursive harness mutation at install/runtime; maintainer probing stays refusal_probe + gates |

New record: copy the shape below, number it next, and add a row above.

```markdown
# ADR-NNNN: title

Status: accepted | superseded by ADR-NNNN
Date: YYYY-MM-DD

## Context
## Options considered
## Decision
## Evidence
## Consequences
## Revisit when
```
