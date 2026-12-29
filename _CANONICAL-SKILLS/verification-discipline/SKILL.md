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
- Before trusting a green test, name one real defect that should turn it red. For a critical fix, revert the fix once and see it fail.
- A test that compares two pictures needs a no-change control: capture twice with nothing altered and require a match. Without it, temporal anti-aliasing alone made thousands of cells differ, and the test passed with the feature switched off.
- Test a reaction in the order the program really runs. A game loop that applies the new state before it reports the tick's events broke an effect in every match, while the test that fed the event to a fresh actor passed. Assert what was produced, not that something exists.
- An installer has four starting points: empty profile, the previous version, a half-finished install, and itself again. Include a path with a space and a non-ASCII letter.
- Break what can break in the field: no network, a truncated download, a read-only target, a child process that fails, an interruption between backup and commit. The old state must survive.
- After a fix, search for the same construct elsewhere (other providers, copies, generated files) and confirm the shared cause before editing those.
- Counts that go into a record (characters, lines, files, tests, bytes) are measured by a tool in the same step as the claim, never read off a truncated view, and measured again after a generator rewrites the file.
- An untested combination of system, shell, runtime or provider is "unverified", not "supported". A Linux pass says nothing about PowerShell 5.1.
- A published file is hashed again after the upload and compared with the build record. A moved tag does not change bytes that already exist.
- The references below are for when the big check cannot settle a claim; read only the row you need.

| When | Read |
|---|---|
| Deciding which test types a change needs, or a suite that runs everything and proves little | `references/test-type-selection.md` |
| Tests mock subprocesses, filesystems, parsers, databases, networks, CLIs, serialization, or OS/provider integration | `references/real-boundary-testing.md` |
| Code passes locally but fails in CI, production, a clean machine, another shell, or a user's installation due to environmental differences | `references/environment-parity.md` |
| Producing a ZIP, installer, executable, wheel, package, release asset, or other built deliverable | `references/artifact-proof.md` |
| Building release binaries, generated assets, archives, manifests, wheels, native helpers, or supply-chain-sensitive artifacts | `references/reproducible-builds.md` |
| Independent post-change audit of diffs, real build, validators, and artifact completeness | `references/check-work.md` |
