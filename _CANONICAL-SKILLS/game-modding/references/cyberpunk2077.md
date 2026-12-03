# Cyberpunk 2077

Cyberpunk Forge owns this game: run `cpforge doctor`, then `cpforge plan "<task>"`,
and load its `cyberpunk-forge` skill. It reads classes, TweakDB records and
framework versions from the installed game. Use this page only while the forge
is not installed (`ai-tooling-stack` names its repository).

Treat Cyberpunk as an ecosystem:

- redscript
- RED4ext
- ArchiveXL
- TweakXL
- Codeware
- Cyber Engine Tweaks
- REDmod/archive packaging
- Deceptious Quest Core when explicitly required
- WolvenKit and REDmodding docs

Pin the game patch and every core dependency. Validate compile order, caches,
archive roots, TweakDB identifiers, native plugin versions, and optional
framework presence.

Primary sources:

- https://github.com/CDPR-Modding-Documentation/Cyberpunk-Modding-Docs
- https://github.com/WopsS/RED4ext
- https://github.com/jac3km4/redscript
- https://github.com/psiberx/cp2077-archive-xl
- https://github.com/psiberx/cp2077-tweak-xl
- https://github.com/psiberx/cp2077-codeware
- https://wiki.redmodding.org/

Ownership, versioning (Git with a tag per release; snapshot folders only for existing snapshot projects) and the never-invent laws: `game-modding` -> `references/MODDING-LAWS.md`.
