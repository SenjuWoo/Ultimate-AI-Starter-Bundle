# Data Integrity

## Core rule
Persisted state needs validated **serialization**, safe writes, and post-write verification.

## Contract
Parse/validate input before mutation. Write to a temporary sibling and use an **atomic** replace when supported. Preserve the original until the replacement is known-good. Re-open and **validate** the result against schema/invariants after writing.

An atomic rename is not crash-durable by itself: flush and `os.fsync` the temp file before `os.replace` (on NTFS an unsynced result came back after a bugcheck as the right length of NUL bytes). Journal a risky step before starting it, so recovery knows what was in flight.

For multi-file state, define ordering or a transaction marker so interruption cannot leave a believable half-update. For manifests/checksums, generate from final bytes and verify every entry. For caches, make corruption recoverable by rebuilding rather than propagating bad data.

Do not equate “write() returned” with durable correctness. Consider disk-full, interrupted process, encoding errors, duplicate keys, partial JSON, stale cache, and concurrent writers.
