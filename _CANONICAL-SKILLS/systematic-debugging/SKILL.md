---
name: systematic-debugging
description: "Systematic debugging for bugs, crashes, or test regressions: build a red reproducer before hypothesizing."
---

# Systematic Debugging

## Operating principle

Diagnose by building the tightest possible feedback loop that goes red on
*this* bug, then let that loop drive everything: hypotheses, instrumentation,
and the regression test. Get a red-capable command before Phase 2; if none can be built, say so and report any fix as unproven.

## Redact first

Before Phase 1, scan the error, logs, and repro materials you are about to
share or paste anywhere (issues, PRs, chats) for secrets: credentials, API
keys, tokens, passwords, connection strings, private keys, full URLs with
query parameters, customer PII. Redact every secret value; replace it with
its "shape" (a KEY=… pair, a 20-char hex string). The debugging process
needs the structure, not the credential.

## When to use

Any bug, test failure, unexpected behavior, or performance regression. Skip
nothing because it looks simple: simple bugs have root causes too, and
systematic is faster than thrashing.

## Phase 1: Build a feedback loop

This is the skill. Everything else is downstream. Spend disproportionate
effort here.

Ways to construct one, roughly in order:

1. **Failing test** at the seam nearest the bug (unit, integration, e2e).
2. **Curl / HTTP script** against a running dev server.
3. **CLI invocation** with fixture input, asserting on stdout.
4. **Headless browser script** (Playwright/Puppeteer) asserting on DOM/console/network.
5. **Picture, clip or game window**: `eyeproof compare|measure|video|track ... --expect "key op value"` exits 5 when the expectation fails, so a visual or motion bug gets a real red check.
6. **Replay a captured trace**: real request, payload, event log, or webdriver session, stripped to the failing case.
7. **Throwaway harness**: minimal code path exercising the bug with the smallest possible call.
8. **Property/fuzz loop**: generate many inputs, look for the failure class.
9. **Bisection harness**: automate "boot at state X, check, repeat" for `git bisect run`.
10. **Differential loop**: old vs new version, two configs, two environments; diff outputs.
11. **Human-in-the-loop script**: drive the GUI manually (documented click path) when nothing automated exists; only then automate the captured sequence.

Then **tighten** it: faster (cache setup, narrow scope to one file/subsystem, skip unrelated boot), sharper signal (assert the specific error, not "didn't crash"), more deterministic (pin time, seed randomness, freeze network, isolate filesystem). A 30-second flaky loop is barely better than none; a 2-second deterministic one is a debugging superpower.

For **non-deterministic** bugs, aim for a higher reproduction rate, not a binary red/green: run the loop 100×, parallelize, add stress, narrow timing windows, inject sleeps. A 50% flake is debuggable; 1% is not — keep raising the rate until it is.

If no loop can be built, say what you tried and what would unlock it: (a) access to the environment that triggers it, (b) a captured artifact (HAR, core dump, screen recording, log bundle with timestamps), or (c) permission to add temporary production instrumentation. Keep going on the best evidence you have, and report any fix as unproven.

**Done when:** one command/script that is already run at least once and meets all of:
- [ ] **Red-capable**: it drives the actual bug path and asserts the *exact* symptom (error message, wrong output, slow timing), so it can go red/green on a fix, not merely "didn't crash"
- [ ] **Deterministic** (or a measured high reproduction rate for flakes)
- [ ] **Fast**: seconds, not minutes
- [ ] **Agent-runnable**: unattended, human only for the scripted GUI path
- [ ] **Green you can trust**: every command the loop drives shows its exit status and errors beside its verdict — a probe that swallows a command's failure (discarded output, ignored exit code) reports a false green, so a crashed step looks like a ruled-out suspect

## Phase 2: Reproduce and minimize

Run the loop until it goes red. Confirm:

- The failure is the user's symptom, not a nearby different failure
- It is reproducible (or its measured rate is high enough to debug)
- You have captured the exact symptom (error message, wrong output, slow timing)

### Minimise

Once it's red, shrink the repro to the **smallest scenario that still goes red**. Cut inputs, callers, config, data, and steps **one at a time**, re-running the loop after each cut, and keep only what's load-bearing for the failure.

Why bother: a minimal repro shrinks the hypothesis space in Phase 3 (fewer moving parts left to suspect) and becomes the clean regression test in Phase 5.

Done when **every remaining element is load-bearing**: removing any one of them makes the loop go green.

Reproduce **and** minimize before Phase 3, unless Phase 1 showed that no loop can be built.

## Phase 3: Hypothesize

Rank **several hypotheses** before testing any of them. Single-hypothesis generation anchors on the first plausible idea.

Each hypothesis must be **falsifiable**: state the prediction it makes.

> Format: "If <X> is the cause, then <changing Y> will make the bug disappear / <changing Z> will make it worse."

If you cannot state the prediction, the hypothesis is a vibe: discard or sharpen it.

If the user is around, name the ranking in your progress note: they may know what changed or what is already ruled out. Do not wait for an answer.

## Phase 4: Instrument

Each probe must map to a specific prediction from Phase 3. **Change one variable at a time.**

Tool preference:

1. **Debugger / REPL inspection** if the env supports it. One breakpoint beats ten logs.
2. **Targeted logs** at the boundaries that distinguish hypotheses.
3. Never "log everything and grep".

**Tag every debug log** with a unique prefix, e.g. `[DEBUG-a4f2]`. Cleanup at the end becomes a single grep. Untagged logs survive; tagged logs die.

**Perf branch.** For performance regressions, logs are usually wrong. Instead: establish a baseline measurement (timing harness, `performance.now()`, profiler, query plan), then bisect. Measure first, fix second.

## Phase 5: Fix + regression test

Write the regression test **before the fix**, but only if there is a **correct seam** for it (see the `test-driven-development` skill for writing it). A correct seam is one where the test exercises the **real bug pattern** as it occurs at the call site. If the only available seam is too shallow (single-caller test when the bug needs multiple callers, unit test that can't replicate the chain that triggered the bug), a regression test there gives false confidence.

**If no correct seam exists, that itself is the finding.** Note it. The codebase architecture is preventing the bug from being locked down. Flag this for the next phase.

If a correct seam exists:

1. Turn the minimized repro into a failing test at that seam.
2. Watch it fail. If you forced the red by mutating code or a fixture, `diff` against a pristine copy to prove the mutation landed before you trust it.
3. Apply the fix — one change, root cause, no bundled refactoring.
4. Watch it pass.
5. Re-run the Phase 1 feedback loop against the original (un-minimized) scenario.

If 3+ fixes fail: each reveals new coupling or symptoms elsewhere — stop and question the architecture before a fourth attempt. That is a wrong-pattern signal, not a failed hypothesis.

## Phase 6: Cleanup

Required before declaring done (use `verification-before-completion` for the final claim):

- [ ] Original repro no longer reproduces (re-run the Phase 1 loop)
- [ ] Regression test passes (or absence of seam is documented)
- [ ] All `[DEBUG-...]` instrumentation removed (`grep` the prefix)
- [ ] Throwaway prototypes deleted (or moved to a clearly-marked debug location)
- [ ] The hypothesis that turned out correct is stated in the commit / PR message, so the next debugger learns

Adapted from mattpocock/skills `diagnosing-bugs` (MIT), tuned to this
bundle's checkpoints and verification budget.

## Supporting Techniques

These techniques are part of systematic debugging and available in this directory:

- **`root-cause-tracing.md`** - Trace a bad value back to where it was made; `find-polluter.sh` finds the test that leaves files behind
- Waiting for a condition instead of a sleep: `reliability-engineering` (`references/condition-based-waiting.md`)
