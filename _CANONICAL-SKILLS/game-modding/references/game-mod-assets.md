# Textures, meshes, materials, animation, audio, UI

Inventory source assets, licenses, dimensions, formats, compression, color
space, skeletons, material bindings, and expected paths. Preserve highest-quality
sources, pin engine/cooker versions, validate references, and compare output in game.


With AssetForge installed, `assetforge probe <file>` reports triangles, textures, rig and budgets and names
the recipe to run. Prove the in-game result with numbers, not a look: `eyeproof compare before.png after.png`
from the same camera for a mesh or texture, `eyeproof video` and `eyeproof track` for animation, and the rows in
`visual-verification` -> `references/prove-it.md`.

Judge a model from every side, not from one preview: `eyeproof model FILE --reference PICTURE` (`visual-verification`, "A 3D asset is judged from every side").

Ownership, versioning, the evidence ladder and the never-invent laws: `MODDING-LAWS.md` in this folder.
