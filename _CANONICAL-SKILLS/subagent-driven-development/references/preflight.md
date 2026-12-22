# The Pre-flight Scan

Part of subagent-driven-development. Run it once, before
dispatching Task 1.

Before dispatching Task 1, scan the plan once for conflicts:

- tasks that contradict each other or the plan's Global Constraints
- anything the plan explicitly mandates that the review rubric treats as a
  defect (a test that asserts nothing, verbatim duplication of a logic block)

Where two tasks share a file or an interface, compare what one produces with
what the other consumes and write one ledger row per pair. Rule on every
conflict before execution begins, with the spec as the binding authority, and
record the ruling beside its row. Nothing found: one line in the ledger, then
start. The review loop remains the net for conflicts that only emerge from
implementation.
