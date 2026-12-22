# The game or loader is unfamiliar

Detect executable architecture, engine, managed/native runtime, asset containers,
existing loaders, mod directories, official tooling, storefront, anti-cheat,
multiplayer constraints, and update cadence.

Choose the smallest supported path: official SDK, data/config mod, script
framework, managed plugin, native plugin, cooked asset package, or no safe path.
When evidence is missing, stop at research/design instead of shipping guessed files.


Two commands answer most of the first paragraph: `um scan "<game folder>" --json` (engine, runtime, anti-cheat,
loaders; `universal-modder`) and `re-triage <file-or-folder>` (what a file is and which installed analyzer reads
it; `reverse-engineering`).

Ownership, versioning, the evidence ladder and the never-invent laws: `MODDING-LAWS.md` in this folder.
