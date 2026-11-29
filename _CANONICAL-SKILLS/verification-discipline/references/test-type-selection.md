# Choosing test types

Run the smallest set that can prove the claim. Every type below has a trigger;
when the trigger is absent, skip it and say why. Never run all twelve by habit:
the expensive ones produce no signal without the change that needs them.

| # | Type | Catches | Run when | Cost | Default |
|---|---|---|---|---|---|
| 1 | Unit | one function's logic | pure logic changed | seconds | yes, changed units |
| 2 | Integration | parts wired together | a boundary changed: DB, API, config, file format, provider | minutes | on boundary change |
| 3 | End-to-end | a real user path | a user-visible flow changed | minutes–hours | critical path only |
| 4 | Smoke | does it start at all | every build, install or release | seconds | always |
| 5 | Regression | an old bug returns | a bug fix, or shared code changed | minutes | on fix or shared change |
| 6 | Load | normal traffic at scale | a throughput or latency claim | hours | only with that claim |
| 7 | Stress | the breaking point | a capacity or limit claim | hours | only with that claim |
| 8 | Security | auth bypass, injection, secret leaks | a trust boundary, input parsing, auth or secrets changed | minutes–hours | on trust-boundary change |
| 9 | Contract | an API promise broken | a schema, API or event changed | seconds–minutes | on API/schema change |
| 10 | Snapshot | unexpected output change | stable serialized or rendered output | seconds | opt-in; never the only oracle |
| 11 | Property-based | edge inputs break invariants | parsers, math, encoders, state machines | minutes | on input-heavy logic |
| 12 | Mutation | tests that cannot catch bugs | a test-suite quality claim | minutes–hours | periodic, opt-in |

## Selection rule

1. Classify the diff: docs/config, pure logic, boundary, user-visible flow, bug
   fix, release/install, performance claim, security-sensitive, test-only.
2. Start with the cheapest row whose trigger matches. Add a type only when the
   claim you are about to make needs it.
3. Smoke is the floor for anything installable or runnable.
4. Never claim a load, stress, security or performance result without that type.
5. Record each run as `cmd:<command> @ <sha> exit=<n>`; record skipped types and
   the reason in the same note. A skipped expensive test with a reason is honest;
   an unmentioned one reads as "not considered".
6. When two types overlap, run the cheaper first and escalate only on failure or
   ambiguity.

## Change-class matrix

| Change | Run | Skip with reason |
|---|---|---|
| Docs or comments only | syntax/link check | every runtime type |
| Config or data file | the loader's validation + smoke | logic types |
| Pure logic | unit + property-based when input-heavy; regression when fixing | E2E, load, stress, security |
| Boundary or integration | integration + contract | E2E unless a user path changed |
| User-visible flow | E2E on the changed path + smoke | load/stress without a claim |
| Bug fix | a regression reproducer that fails before the fix and passes after | mutation unless the suite is the subject |
| Release or installer | smoke + fresh-install/upgrade proof + artifact proof | load, stress, security unless claimed |
| Performance claim | load or a microbenchmark + performance evidence | unit-only proof |
| Security-sensitive | security + edge-case matrix | mutation on every commit |
| Test-only change | the new test must fail against the broken code, then pass | full E2E rerun |

## Anti-patterns

- Running all twelve on every change: slow, and most rows prove nothing.
- E2E for a one-line pure function, or unit tests pretending to cover a user path.
- Snapshot as the only oracle: it locks in whatever the code did, including bugs.
- Mutation on every commit; it is a suite audit, not a build step.
- A load test with no stated target or threshold.
- Claiming "tested" from a suite that never exercised the changed line.

## Relation to the project gate

If the project has a release gate or CI contract, that gate is authoritative and
always runs. This reference only decides which additional tests are worth adding
for the change at hand, so the cheap ones run by default and the expensive ones
run when their claim is actually on the table.
