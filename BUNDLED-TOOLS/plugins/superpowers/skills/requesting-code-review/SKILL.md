---
name: requesting-code-review
description: "Request code review after completing features or before merging to verify requirements and quality."
---

# Requesting Code Review

A fresh reader catches what the author cannot see. Use one at a milestone: a finished
feature, a hard bug fix, or before a merge or release. Inside a plan, the plan
skill (`subagent-driven-development`, `executing-plans`) sets when reviews happen.
A small edit you can check in full yourself does not need a cold agent.

1. **Pin the whole range.** `HEAD~1` misses every earlier commit of the task:

   ```bash
   BASE_SHA=$(git merge-base origin/main HEAD)   # or the commit the task started from
   HEAD_SHA=$(git rev-parse HEAD)
   ```

   Uncommitted work is not in that range; commit it or name the files.
2. **Dispatch with [code-reviewer.md](code-reviewer.md).** Use the bundle's `verifier`
   agent to replay a brief's checks, and the strongest available model for a
   whole-branch review. Give the reviewer the requirements, the range and known
   risks, never your session history or the answer you expect.
3. **Act on it.** Confirm each finding against the code (`receiving-code-review`), fix
   Critical and Important ones, and record the Minor ones you leave. One fix pass for
   all findings, then one scoped re-review of the fix.

Without a subagent tool, do the review yourself as a separate pass from the same
template, and report it as a self-review.
