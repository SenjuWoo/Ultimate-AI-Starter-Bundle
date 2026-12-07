---
name: test-driven-development
description: "Use when implementing features or fixing bugs test-first: pre-agreed seams, vertical slices, and tests that verify behavior through public interfaces"
---

# Test-Driven Development

TDD is the red → green loop. This skill is the reference that makes that loop
produce tests worth keeping: what a good test is, where tests go, the
anti-patterns, and the rules of the loop. Every section applies on every
cycle: consult them before and during the loop, not after.

When exploring the codebase, read the project's glossary and ADRs (if it
keeps them) so test names and interface vocabulary match the domain language
and recorded decisions in the area you're touching.

## What a good test is

Tests verify behavior through public interfaces, not implementation details.
Code can change entirely; tests shouldn't. A good test reads like a
specification: "user can checkout with valid cart" tells you exactly what
capability exists, and it survives refactors because it doesn't care about
internal structure.

See [tests.md](references/tests.md) for examples and
[mocking.md](references/mocking.md) for mocking guidelines.

## Seams: where tests go

A **seam** is the public boundary you test at: the interface where you
observe behavior without reaching inside. Tests live at seams, never against
internals.

**Test only at pre-agreed seams.** Before writing any test, write down the
seams under test and confirm them with the user (at the checkpoint when the
work is big enough to have one). No test is written at an unconfirmed seam.
You can't test everything, so agreeing the seams up front is how testing
effort lands on the critical paths and complex logic instead of every edge
case.

Ask: "What's the public interface, and which seams should we test?" Give
each proposed seam a one-line note on what it catches and what it misses.
When a reviewed spec or plan already lists verification rows, those rows
count as the agreed seams: map each row to a public function or route,
state the mapping in your first progress note, and ask only about rows the
spec leaves ambiguous.

Use one vocabulary at seams: **module** (anything with an interface and an
implementation), **interface** (everything a caller must know: types,
invariants, ordering, error modes), **depth** (implementation hidden behind
a small interface), **seam** (a place to alter behavior without editing in
place), **adapter** (a concrete thing satisfying an interface at a seam),
**leverage** (capability per interface learned), **locality** (change,
bugs, and knowledge concentrate in one place). When the shape of an
interface is itself in question - how deep the module is, where the seam
belongs, what the interface should expose - settle that first (design
discussion or the `improve-codebase-architecture` vocabulary), not mid-loop.

## Anti-patterns

- **Implementation-coupled**: mocks internal collaborators, tests private
  methods, or verifies through a side channel (querying the database instead
  of using the interface). The tell: the test breaks when you refactor but
  behavior hasn't changed.
- **Tautological**: the assertion recomputes the expected value the way the
  code does, so it passes by construction and can never disagree with the
  code. Expected values must come from an independent source of truth: a
  known-good literal, a worked example, the spec.
- **Horizontal slicing**: writing all tests first, then all implementation.
  Bulk tests verify _imagined_ behavior: you test the _shape_ of things
  rather than user-facing behavior, the tests go insensitive to real
  changes, and you commit to test structure before understanding the
  implementation. Work in **vertical slices** instead: one test → one
  implementation → repeat, each test a **tracer bullet** that responds to
  what the last cycle taught you.
- **Mock drift**: a mock whose returns, side effects, or errors differ from
  the real dependency's, so the test passes against behavior that doesn't
  exist. A mock's behavior must come from an independent source — recorded
  responses, the dependency's docs, or a contract test — never invented to
  match what the code under test happens to pass along.

## Rules of the loop

- **Red before green.** Write the failing test first, then only enough code
  to pass it. Don't anticipate future tests or add speculative features.
- **One slice at a time.** One seam, one test, one minimal implementation
  per cycle.
- **Refactoring is not part of the loop.** It belongs to the review stage,
  not the red → green implementation cycle.

## Bundle precedence

The verification budget still governs: prove a change with the biggest real
check that exercises it, once per coherent group of related edits (a milestone
is a reversible group you can bisect if the check fails, not the whole task).
Test-first is the default for
features and bugfixes at agreed seams, not a ritual that outranks that
check — a tautological or seam-less test written to satisfy the loop adds
nothing. Exceptions (throwaway prototypes, generated code, configuration)
are the prototype skill's territory or the user's explicit call. And a
green single test is not a green suite: run the project's test command
before calling the change done, and report any failure it shows by name.

Adapted from mattpocock/skills `tdd` (MIT), tuned to this bundle's
verification budget and checkpoints.
