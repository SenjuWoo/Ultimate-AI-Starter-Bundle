# Hermes profiles

The shared portable config is `../COPY-TO-PROVIDER-HOME/config.yaml`.
`TOOLS/Migrate-HermesProfiles.ps1` creates specialist profiles by cloning the
user's current default through Hermes itself, not by copying a maintainer dump.
Existing models, reasoning, memory limits and tool filters are preserved.

| Profile | Availability | MCP scope |
| --- | --- | --- |
| default | Hermes installed | Context7, Headroom, toolbox (starts the rest on demand) |
| code | Serena or codebase-memory installed | Core plus the installed one(s) |
| roblox | Official Studio MCP installed | Core plus Studio |
| skyrim | houseCARL and MO2 configured | Core plus houseCARL, user's filter retained |
| creative | uvx installed | Core plus Blender MCP and MCP for Unity; both editors connect when open |
| blender | uvx installed | Core plus Blender only; requires its running editor/addon for scene calls |
| unity | uvx installed | Core plus CoplayDev MCP for Unity only; requires its running editor/package for editor calls |
| godot | npx and configured Godot executable | Core plus Godot; pin/environment from the shared profile catalog |
| web | available browser server prerequisites | Core plus available browser tools; no shadcn without a project registry |
| rimworld | Existing RimWorldForge profile | Core updated, external server retained unchanged |
| sillytavern | `TOOLS\Install-SillyTavernGateway.ps1` | None. Vision, image generation, web, file, memory, and three roleplay skills. Coding tools and the pack MCP servers stay off. |

Run `hermes -p code` (or the other name). The migrator sets each profile's native
description; only the `sillytavern` template ships here. Migration runs with Hermes closed
(`START-HERE.bat`): the app rewrites its config on exit, and the migrator refuses
to write while it is open. RimWorldForge is a separate installation:
the bundle does not download it or guess its location.

Models, effort, compression and caching defaults, and why each was picked:
[current model guidance](../../../docs/HERMES-MODELS.md).

Personal local-model aliases, command approvals, absolute hooks/MCP paths,
generated tool inventories and update-backup disabling are not portable
defaults. Auto-routed auxiliary tasks can choose paid models, so existing
explicit low-cost auxiliary defaults remain. Current Hermes ignores the old
web-extraction model block; the starter no longer includes it.

Deliberate per-profile memory limits, models and filters are retained, not
redistributed as defaults. Only the exact delisted free Ling compression endpoint
is repaired; its paid sibling and custom alternatives stay unchanged.
Original exports are backed up locally, not redistributed.
