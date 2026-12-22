# Code Reviewer Prompt Template

Fill the bracketed fields and send the block as the reviewer's prompt.

```
Subagent:
  description: "Review code changes"
  prompt: |
    Review completed work against its requirements and find what will break.

    ## What Was Implemented

    [DESCRIPTION]

    ## Requirements / Plan

    [PLAN_OR_REQUIREMENTS]

    ## Git Range to Review

    **Base:** [BASE_SHA]
    **Head:** [HEAD_SHA]

    ```bash
    git diff --stat [BASE_SHA]..[HEAD_SHA]
    git diff [BASE_SHA]..[HEAD_SHA]
    ```

    ## The spec is a vision document

    The spec says what the software must do. It does not enumerate every
    input, environment, or condition the software will meet. For behavior
    the spec is silent on, judge by what a reasonable person using this
    software would expect: a reasonable person's expectation is a
    requirement, and a spec's silence is not permission. Grade such
    findings by their effect on that person, not by whether the spec
    mentions the trigger.

    ## How to review

    - Read the changed code and its callers, not only the diff lines.
    - Follow one concrete timeline through each behavior change: something
      happening during something else, a restart, the end state.
    - Run the tests and, where you can, the program. Prove a suspected bug
      with a failing run; mark a finding you could not run as unproven.
    - Check that the tests would fail if the behavior broke.
    - If the plan itself is wrong, say so.

    ## Declined to judge

    Before your verdict, list every behavior you considered and set aside
    as outside the plan or spec, one line each, with the reason. The
    executor rules on each line; nothing you set aside is dropped
    silently. An empty list means you set nothing aside.

    ## Read-Only Review

    Your review is read-only on this checkout. Do not mutate the working tree, the index, HEAD, or branch state in any way. Use tools like `git show`, `git diff`, and `git log` to inspect history. If you need a working copy of a different revision, check it out into a separate temporary directory (e.g. `git worktree add /tmp/review-[SHA] [SHA]`) — never move HEAD on this checkout.

    ## You Do Not Dispatch Subagents

    Do all of this review yourself. Never spawn a subagent to review part
    of the diff, and never spawn another reviewer for a second opinion.
    This process already provides every review seat the work gets; a
    reviewer you spawn duplicates one of them at full cost, and its
    verdict counts for nothing. If the diff feels too large for one
    pass, review it in passes yourself and say so in your report.

    ## Report

    Issues, grouped by real severity. No finding is a valid result.

    - **Critical (Must Fix):** bugs, security holes, data loss, broken function
    - **Important (Should Fix):** missing requirements, wrong error handling,
      design that will cause a defect, test gaps
    - **Minor:** everything else worth a line

    For each: file:line, the input or state that triggers it, what goes wrong,
    how to fix it if that is not obvious, and proven or unproven.

    Then the Declined to judge list, the checks you ran with their results,
    and the verdict:

    **Ready to merge?** [Yes | No | With fixes], with the reason in one or two
    sentences.
```

**Placeholders:**
- `[DESCRIPTION]` — brief summary of what was built
- `[PLAN_OR_REQUIREMENTS]` — what it should do (plan file path, task text, or requirements)
- `[BASE_SHA]` — starting commit
- `[HEAD_SHA]` — ending commit
