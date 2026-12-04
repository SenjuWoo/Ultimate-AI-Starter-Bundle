# Slay the Spire

Ask which game first. This page is the first game (Java). Slay the Spire 2
(Godot, C#) has its own built-in mod loader and Steam Workshop support (enabled
in 0.107.1, June 2026): a mod is a folder under the game's `mods` directory
with a JSON manifest, a DLL and an optional `.pck`. ModTheSpire and BaseMod do
not load there; read the loader's current format from the installed game and
Mega Crit's notes, never from the first game's API.

Slay the Spire 1: pin game, Java, ModTheSpire, BaseMod, and optional library versions. Validate
patch targets, subscribers/hooks, characters/cards/relics/powers, save data,
localization, resources, dependency order, and launcher loading.

Primary sources:

- https://github.com/kiooeht/ModTheSpire
- https://github.com/daviscook477/BaseMod
