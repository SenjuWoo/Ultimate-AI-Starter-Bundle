---
name: project-intel
description: "Project intel: consult settled project history, proven routes, and known dead ends before re-searching."
---

# Project Intel

The operator's project history already proves a large number of approaches and
disproves others. Re-searching settled questions burns tokens and re-introduces
known-bad paths. This skill carries the settled results, one card per project
class.

For a creative project whose look, tone or topology must survive a restart, pair
this card with `creative-direction`: it owns the Vision Contract and feature
ledger, and this skill keeps the settled evidence those decisions rest on.

## Use

1. Identify the project class and load the **one** card that matches the router
   below. Never load all cards.
2. Treat every card line as evidence with a date, not eternal truth. Cards state
   what was observed, when, and how strongly.
3. **Freshness rule.** Judge evidence by its date, version, reproducibility and
   relevance, not the model that wrote it. Old tool output can still prove a
   stable invariant; a new model's assertion is not runtime proof. Model,
   price and tool facts rot fastest: verify live before advising on them.
4. When new work proves or disproves something durable: in the bundle's own
   maintainer session, append a dated line to the matching card; from any other
   project, drop it to the bundle (`uabs lesson drop bundle --target <card>`). One line, with the date and the strength of evidence.
   **Write a workflow-scoped lesson, never a bare verdict:** workflow/build ->
   what was tried -> result -> cause -> what worked instead -> evidence (strength,
   scope) -> recheck when. "X does not work" is not a lesson; "in workflow W, X
   failed because C, and Y worked" is. A failure seen in one workflow must not be
   generalized to another, and a dead end is only dead until its recheck trigger.
5. These cards ship in a public repository. Never write personal data, real
   names, machine-specific absolute paths, credentials, or private account
   details into them. Machine-private detail belongs in a local-only folder
   that is gitignored and never published.

## Router

| Starting / resuming… | Load |
|---|---|
| Skyrim SE/AE authoring, crashes, FOMOD, Nexus releases | Skyrim Forge's `skyrim-memory` skill (`references/SETTLED-RESULTS.md`, `RELEASE-RESULTS.md`) |
| BDO, Helldivers 2, Saints Row, GTA/FiveM, RimWorld, Sims 4, Minecraft, Warframe | `references/game-modding-other.md` |
| Model choice, harness routing, MCP wiring, agent cost control | `references/ai-models-harness.md` |
| Game mashups by passthrough, Melty mashups and cross-engine character/asset swaps - only when the task is a mashup or an explicit two-game fusion; an ordinary mod uses its game card - plus UE4SS, ReShade add-ons, pre-UI draw, skeleton retargeting (workflow: `game-mashup-passthrough`) | `references/game-mashup-melty.md` |
| A game with an owner forge (Risk of Rain 2, Roblox, Minecraft, RimWorld, Saints Row) | that forge's own docs and skill (registry: `ai-tooling-stack`) |
| Native Windows apps, browser extensions, installers, packaging | `references/apps-native-windows.md` |
| Reverse engineering, cracking, exploits, malware false positives | `references/security-re.md` |

## Local machine map (read before scanning a drive)

The operator's local-only map lives at
`%USERPROFILE%\.uabs\profile\MACHINE-MAP.md` (roots and tool paths) and
`%USERPROFILE%\.uabs\profile\PROFILE.md` (the operator's own preferences);
`PROJECTS.md` beside them, when present, is the project table. The nearest `WORKSPACE.md` maps a multi-project folder, and a project's own `PROJECT-MAP.md` maps its entry points, files, wiring and edit targets. Read those
first; they are cheaper than re-discovering the tree and they are never
published. Codebase-memory is per owner project, not per drive: use the graph
for structural questions when that project is indexed, and index on demand
after reviewing `.cbmignore`. Codebase-memory is opt-in and absent by default:
when no such tool is listed, use Serena and grep/read instead.

## Rules that apply to every card

- A card is a starting point, not a substitute for the task's own verification:
  reproduce the load order / build / log before trusting any line here.
- When a card conflicts with what the user says they just observed, the user's
  fresh observation wins; then update the card.
- Prefer linking to the bundle's dedicated skills for syntax-level work
  (Skyrim frameworks, Papyrus, FOMOD, packaging) over duplicating them here.
