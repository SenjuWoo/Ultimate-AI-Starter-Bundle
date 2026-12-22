# Start a new mod or major feature

Ownership, versioning (Git with a tag per release; snapshot folders only for existing snapshot projects) and the never-invent laws: `game-modding` -> `references/MODDING-LAWS.md`.

## Define

Record player-facing behavior, non-goals, exact game build and storefront,
engine/runtime, loader/framework versions, dependencies, save/multiplayer policy,
and package format.

## Design

Separate native or managed code, scripts, data patches, assets, UI, networking,
dependency adapters, and packaging. Do not add a DLL merely because one can be written.

## Implement

Prove one end-to-end slice in the game first, then build the whole feature set. Pin dependencies, keep generated output
reproducible, preserve source/symbols/manifests, and validate each layer.

## Integrate

Test dependency absent/present, clean install, upgrade, uninstall, save
compatibility, multiplayer symmetry, and game-update sensitivity as applicable.

