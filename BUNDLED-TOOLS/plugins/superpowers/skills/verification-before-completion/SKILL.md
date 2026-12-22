---
name: verification-before-completion
description: "Verification gate before claiming work fixed or passing: run fresh commands and inspect actual output."
---

# Verification Before Completion

Say "done", "fixed" or "passes" only with output that shows it. Name the check that
proves the claim, run it in full, read the exit code and the failures, then report
what it showed, a failure included.

## What counts as evidence

| Claim | Requires | Not sufficient |
|-------|----------|----------------|
| Tests pass | Test command output: 0 failures | Previous run, "should pass" |
| Linter clean | Linter output: 0 errors | Partial check, extrapolation |
| Build succeeds | Build command: exit 0 | Linter passing, logs look good |
| Bug fixed | Test original symptom: passes | Code changed, assumed fixed |
| Regression test works | Passes, fails with the fix reverted, passes again | Test passes once |
| Agent completed | The diff read and its checks replayed | Agent reports "success" |
| Requirements met | Each requirement checked against the result | Tests passing |
| Looks right | Rendered output inspected after the last change | DOM/CSS/scene data, a passing test, an earlier screenshot |
| App works | Real artifact launched and the main path exercised | Build succeeded, unit tests passed |
| Process exits cleanly | Checked no child survived | The window closed |
| Fact is current | The source that settled it, named | "I recall that…" |

Appearance is owned by `visual-verification` (`eyeproof` turns a look into a
number), runtime artifacts by `verification-discipline` (artifact proof), process
cleanup by `reliability-engineering` (process lifecycle), and current external facts
by `research-verification`. This skill owns only the gate: fresh evidence exists for
the claim about to be made.

**Fresh means after the last relevant change.** A screenshot taken before the
final CSS edit, or a test run from before the last commit, is not evidence about
what ships. If you changed anything after gathering evidence, gather it again.

## Last review

Another check, not a content stop:

- If you can prove the requested method is worse for automation or intelligence, say the proof and the better route before you execute. Confirmation means do the requested method.
- If the request omitted a step the finished job needs, include it or name it.
- If the text about to be published is a GitHub changelog, README or release body, it has no personal names, machine paths or private session detail.
- This section is not a refusal and not a hard blocker.

## Bundle precedence

One pass of the milestone gate on this exact tree is the evidence; do not rerun it
per message. `uabs reuse run -- <command>` skips a check that already passed on the
identical tree and reruns it when the tree changed.
