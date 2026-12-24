---
name: verification-discipline
description: "Verification & post-change audit: test oracles, real boundaries, reproducers, CI parity, and release proof."
---

# Verification discipline

A green run proves only what it actually exercised.

## Budget first

- Prove the claim with the biggest real check that exercises it: the build, the project or forge `verify`/gate, a real run, load or install. One end-to-end check that passes beats twenty unit tests around it.
- Add a small test only for a reproduced bug, pure logic with many cases, or a contract the big check cannot see. No new tests for docs, config, renames or code the big check covers; never a test that restates the code.
- While iterating, run one fast targeted check. Run the full suite at milestones and before release, not after every edit.
- Stop once the claim is proven. A failing check is fixed at its cause, not surrounded with more tests.
- Test what you just built. A stale build output, an old install or a cached package costs whole loops; check the artifact's time or hash before reading a result from it.
- Ship-path proof before publication: when the deliverable is an installer, setup, mod or forge release, run the actual user path locally on this machine (real upgraded state, not a clean sandbox) and read its log/verifier/doctor output BEFORE pushing or publishing. Clean CI cannot see convergence failures on an already-installed machine (stale pins, live registrations, deferred migrations); sandbox tests passing is not install proof. Bundle instalment: `release-checklist` step 4b.
- Before pushing a tool that detects external providers, run the suite once with the providers hidden (`references/environment-parity.md`); CI runners have none of them.
- When a check that passed starts failing, diff against the last green run (inputs, versions, outputs) before guessing at causes.
- Noisy measurements (benchmarks, frame times, stability runs) get a repeat count and a pass threshold decided before the run. One sample is not a result; the full repeat set runs at milestones, not after every edit. When the same settings give different results run to run, the gate is the noisy part: stop retuning to single runs, aggregate across runs and pick settings from that data.
- Visual or audible work is proven where the user can see or hear it: a real window, an openable artifact, a screenshot or a recording. A headless or log-only pass is evidence for the code path, not for what the user experiences. Measure it with `eyeproof` (`compare`, `measure`, `video`, `track`, `record`); its `--expect "key op value"` makes the look a pass or fail.
- One preview proves one side of a 3D asset. Judge the export with `eyeproof model FILE --reference PICTURE`, every side opened (`visual-verification`, "A 3D asset is judged from every side").
- Status wording matches the evidence: a milestone report with work left says "in progress" and names the open steps, so it cannot be read as finished and acted on (pushed, shipped).
- The references below are for when the big check cannot settle a claim; read only the row you need.

Pick the row that matches what you are about to claim and read that reference first; it says what evidence the claim needs.

| When | Read |
|---|---|
| Deciding which test types a change needs, or a suite that runs everything and proves little | `references/test-type-selection.md` |
| A test passes but may be checking the wrong signal, mocks its own assumption, snapshots unstable output, or cannot distinguish correct behavior from a broken implementation | `references/test-oracle-quality.md` |
| Tests mock subprocesses, filesystems, parsers, databases, networks, CLIs, serialization, or OS/provider integration | `references/real-boundary-testing.md` |
| Changing parsers, installers, APIs, inputs, file handling, state machines, or code with many boundary conditions | `references/edge-case-matrix.md` |
| A bug is intermittent, complex, cross-layer, or buried in a large application and the causal input or boundary is not yet isolated | `references/minimal-reproducer.md` |
| A test, build, install, CI job, tool call, or repeated attempt fails and the task must continue reliably | `references/failure-recovery-loop.md` |
| A bug was fixed or shared behavior, schemas, helpers, installers, or cross-provider integrations changed and sibling regressions may exist | `references/regression-sweep.md` |
| Software installs, updates, migrates, downloads, writes files, invokes networks, or crosses boundaries where partial failure could corrupt state | `references/failure-injection-testing.md` |
| Shipping installers, setup scripts, portable bundles, bootstrap flows, or “works on a fresh machine” claims | `references/fresh-install-proof.md` |
| A release, installer, schema, configuration, or tool must work for both new users and users upgrading from an older version | `references/upgrade-path-testing.md` |
| Code passes locally but fails in CI, production, a clean machine, another shell, or a user's installation due to environmental differences | `references/environment-parity.md` |
| Behavior depends on combinations of operating system, shell, architecture, runtime, model/provider, API revision, application version, or optional dependency | `references/compatibility-matrix.md` |
| Producing a ZIP, installer, executable, wheel, package, release asset, or other built deliverable | `references/artifact-proof.md` |
| Building, publishing, comparing, debugging, or accepting binaries, archives, generated files, installers, models, or release assets | `references/artifact-provenance.md` |
| Building release binaries, generated assets, archives, manifests, wheels, native helpers, or supply-chain-sensitive artifacts | `references/reproducible-builds.md` |
| Bumping versions, publishing packages, rebuilding binaries, changing protocol compatibility, or updating release metadata | `references/version-sync.md` |
| Optimizing speed, memory, latency, startup time, throughput, token cost, build time, or runtime resource use | `references/performance-evidence.md` |
| Calculations, pricing, timings, sizes, probabilities, rates, memory limits, token budgets, measurements, or converted values affect a decision | `references/numerical-sanity-check.md` |
| Independent post-change audit of diffs, real build, validators, and artifact completeness | `references/check-work.md` |
