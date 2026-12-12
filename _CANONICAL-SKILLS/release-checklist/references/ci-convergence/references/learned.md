# Learned

Lessons promoted from `LESSONS.md` after real work. Keep each one short and
imperative; cite the lesson id so the evidence stays findable.

- **L001 - The Release workflow owns tag creation.** Push main and let the
  workflow tag. A pre-pushed tag with no release is a manual-decision stop:
  delete it and rerun the workflow; do not force a release onto a tag the
  workflow did not create.
