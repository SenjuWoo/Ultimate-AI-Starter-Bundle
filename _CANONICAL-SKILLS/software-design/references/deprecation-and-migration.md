# Deprecation and migration

Use when replacing or sunsetting a system, API, library or feature, consolidating
duplicate implementations, deciding whether to keep maintaining legacy code, or
changing a production database schema without downtime. For local persisted
state and installers (backup, idempotent re-run, rollback proof) read
`reliability-engineering` (`references/migration-rollback.md`).

## Principles

- **Code is a liability.** Every line costs tests, patches, dependency updates
  and attention. When less code delivers the same function, the old code goes.
- **Hyrum's Law makes removal hard.** Consumers depend on quirks the replacement
  may not reproduce, so deprecation needs active migration, not an announcement.
- **Plan removal at design time.** Ask "how would we remove this in three
  years?" Small surfaces, clean interfaces and feature flags make it possible.

## Decide first

1. Does it still provide unique value? Yes: maintain it.
2. How many consumers depend on it? Quantify the scope.
3. Does a replacement exist? No: build it first; never deprecate without one.
4. What does migration cost each consumer? Automate trivial migrations; weigh
   manual ones against ongoing maintenance.
5. What does keeping it cost (security exposure, engineer time, complexity)?

**Advisory** (default): the old system is stable; warnings and docs, consumers
move on their own timeline. **Compulsory**: security problems, blocked progress
or unsustainable cost; a hard removal date plus migration tooling, docs and
support. A deadline alone is not a compulsory deprecation.

## Process

1. **Replacement first.** It covers every critical use case, has docs and a
   migration guide, and is proven in production, not just theoretically better.
2. **Announce.** A notice with status and date, replacement, removal date (or
   "advisory, no date"), the reason, and concrete migration steps with examples.
3. **Migrate one consumer at a time.** For each: find every touchpoint, switch to
   the replacement, verify behaviour matches (tests, integration checks), remove
   old references, confirm no regression. **Churn rule:** the owner of the
   deprecated system migrates its consumers, or ships backward-compatible
   updates that need no migration.
4. **Remove** only after usage is verified at zero (metrics, logs, dependency
   analysis): delete the code, its tests, docs, configuration and the
   deprecation notices.

## Patterns

- **Strangler:** run old and new side by side and shift traffic in steps (0%,
  canary, half, all); remove the old one when it serves nothing.
- **Adapter:** keep the old interface, translate calls to the new
  implementation, migrate the backend underneath.
- **Feature flag:** switch consumers per user or per tenant, reversibly.

## Schema changes: expand, migrate, contract

Data cannot be rolled back by reverting a deploy, and during a rollout old and
new code run at once. Never rename or retype a column in place.

1. **Expand:** add the new column (nullable) beside the old one. Deploy.
2. **Dual-write:** the app writes both. Deploy.
3. **Backfill:** copy existing rows in throttled batches, off the hot path; one
   statement over millions of rows locks the table.
4. **Switch reads** to the new column while still writing both. Deploy and bake.
5. **Contract:** stop writing the old column, then drop it in a separate, later
   deploy. If the old column is `NOT NULL`, make it nullable before the app
   stops writing it; otherwise every insert fails until the drop.

Rules: additive changes may ship anywhere; destructive ones (drop, rename) ship
alone after no code references the old shape. Every migration has a down path
that was run before merge. Build large indexes without blocking writes (for
example PostgreSQL `CREATE INDEX CONCURRENTLY`). Gate a risky cutover behind a
feature flag. Each phase is a thin, independently deployable, reversible slice.

## Zombie code

Signs: no commits in months while consumers exist, no owner, failing tests
nobody fixes, dependencies with known vulnerabilities, docs naming systems that
no longer exist. Assign an owner and maintain it, or deprecate it with a plan;
limbo is not an option.

## Red flags

Deprecation with no replacement or no migration tooling; advisory deprecation
stalled for years; new features added to a deprecated system; removal without
measured zero usage; "someone might need it later" as the reason to keep code;
"we can maintain both indefinitely"; a schema change shipped in the same deploy
as the code that needs it; an add and a drop in one migration; no tested down
path; a backfill that locks the table.

## Done when

- [ ] The replacement is production-proven and covers every critical use case.
- [ ] A migration guide with concrete steps exists.
- [ ] All consumers migrated, verified by metrics or logs.
- [ ] Old code, tests, docs, config and notices are gone; nothing references it.
- [ ] Schema work: shipped in expand/backfill/contract phases, old and new code
      valid at every step, down paths tested, backfills batched, destructive
      steps in their own later deploy.

Adapted from addyosmani/agent-skills `deprecation-and-migration` (MIT).
