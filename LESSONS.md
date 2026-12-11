# Lessons

New findings do not go here: `python TOOLS/lesson.py drop <owner> ...` writes one
file per finding into the owner's `lesson-inbox/` folder, and the owner deletes it once
folded in (see the `self-improvement` skill). This ledger keeps only bundle lessons
recorded with `lesson.py add` and rejected ones, so a later chat does not retry them.
A promoted row is removed once the skill or reference it names carries it.

Status: `observed` (seen once, not reproduced) -> `verified` (evidence recorded)
-> `promoted` (merged into the bundle) or `rejected` (tried, wrong - keep the
reason so it is not retried).

| ID | Date | Scope | Lesson | Evidence | Status | Promoted to |
|---|---|---|---|---|---|---|
