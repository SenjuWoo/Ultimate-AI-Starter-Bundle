# Startup failures, crashes, loader and script errors

Build a timeline of game build, frameworks, mod versions, last known-good state,
recent changes, launch path, and clean-profile reproduction.

Collect loader logs, game logs, dumps, stacks, managed exceptions, module lists,
dependency resolution, and package inventories. Restore the last known-good
snapshot and isolate the smallest changed set.


After a game patch, first compare the loader's file date with the game executable's: a loader older than the
executable is the usual cause of a crash at start.

Ownership, versioning, the evidence ladder and the never-invent laws: `MODDING-LAWS.md` in this folder.
