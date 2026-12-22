# Cross-game modding laws

Stated once here; every game page and workflow page in this skill points to this file.

## Mandatory ownership before the first write

Create/read WORKSPACE_OWNERSHIP.md via workspace-organization before substantive edits. A new project is one source
tree under Git (`git init` first, a tag per release); an existing Git project keeps its layout and uses commits and
tags. An established snapshot-based project (`CURRENT.txt` plus version folders) follows
`game-mod-versioned-workspace.md`; never start a new project that way.

Record changed files, commands, validation, failed approaches, runtime status and unresolved risks in the project's
changelog and `STATE.md`.


## Evidence ladder

1. `user-confirmed-runtime`
2. `runtime-evidenced`
3. `tool-validated`
4. `assistant-claimed`
5. `contradicted`

Never promote a successful compile, data generation, package build, or loader
discovery beyond what it actually proves.


## Non-negotiable controls

- Resolve the exact game build, storefront, engine/runtime, mod loader, mappings,
  framework versions, dependencies, and package format before implementation.
- Never invent APIs, class names, hooks, signatures, offsets, IDs, XML keys,
  script effects, reflected properties, asset paths, or serialization fields.
- Prefer current official documentation, upstream source, exact installed files,
  generated SDKs, decompiled assemblies, and known-good local examples.
- Deployed game directories, active manager staging, profiles, saves, and
  framework installations are read-only.
- Build, parser, loader, semantic, save, multiplayer, and runtime validation are
  separate gates.
- One writer owns each tightly coupled DLL, mod JAR, plugin, package, generated
  output set, or release archive.

## Ownership and publication scope

Preserve existing Git source layouts and use Git tags; the snapshot-copy rules apply only to snapshot-based projects. Before edits, create/read WORKSPACE_OWNERSHIP.md via workspace-organization. New work stays local until publication is requested; explicit GitHub means public/MIT for original work, subject to rights/terms and existing licences. Publish mods to their appropriate distribution site without duplicate GitHub hosting for mods needing no compilation. Keep source ledgers/changelogs outside runtime ZIPs.

## Look up before you build

Before blind binary recon or a custom hook, shader or proxy:

1. Read the local encyclopedia at `%ENCYCLOPEDIA_ROOT%` (default `<kit_root>\encyclopedia`, with `kit_root` from
   `%LOCALAPPDATA%\ReverseThis\kit.json`). Without the kit, try Context7 `/senjuwoo/reverse-this` once; it
   answered "not found" when last checked (2026-12-22).
2. Read `ROUTING.md` and take the lowest route tier that can deliver the
   behavior. A higher tier is not more impressive; it is more expensive and
   harder to verify.
3. Read the engine card for axes, units, depth convention and proxy DLL before
   writing a conversion or a hook.

If neither is present, say so and use the
target's own documentation. Never invent an offset, signature or route.

## Route ladder

| Tier | Route | Use when | Minimum proof |
|---|---|---|---|
| 1 | Data overrides (loose files, plugin records, INI/CVAR, pak patch) | The engine loads the value from a replaceable source | Changed value appears and survives a restart |
| 2 | Loader APIs (SKSE, BepInEx 5, MelonLoader, UE4SS, ScriptHookV, ASI, Fabric, SMAPI, tModLoader, REFramework) | A supported script/plugin surface exists | Loader log shows the plugin; a downstream sink fires |
| 3 | Managed patching (Harmony, MonoMod, Fabric Mixin, IL2CPP detour) | The behavior is managed or has a stable managed entry | Patched method runs; disabling restores the original behavior |
| 4 | Native proxy DLL / module-scoped IAT hook / inline detour | No supported surface, or the behavior is native | Hook fires under a debugger; unhook restores the bytes |
| 5 | Headless simulation or decompiler library (Ghidra headless, Unicorn, reimplementation) | You must understand or replay without the game | Reimplementation matches recorded input/output traces |
| 6 | Concurrent shared-memory passthrough | Two runtimes must coexist frame-by-frame and no in-engine route exists | Offline IPC harness passes; live frames align without torn reads |

Stop at the lowest tier that can deliver the feature. Tier 4-6 needs the
offline harness first; never test them in a protected online session. A
multiplayer title with anti-cheat is a risk decision, not an automatic no:
some publishers tolerate client-side cosmetic mods, but memory injection and
patched game files are what trigger detection, the policy changes by patch, and
the account risk is the user's. Verify the current official statement and
`%ENCYCLOPEDIA_ROOT%\anticheat-risk.md`, keep the change cosmetic and
client-side, and never bypass or disable the anti-cheat.
For Tier 6 use `game-mashup-passthrough`; the encyclopedia holds the seqlock and
D3D11 harness sources.

## Contract and first slice

Every tier: before the first deployment, back up the saves and write a SHA256 recovery manifest of every file the mod
replaces. Tier 1-3 can then be tested in a live single-player session.

Tier 4-6: no live game executable until the project has:

- `docs/CONTRACT.md` with the goal, non-goals, target build, loader version,
  route tier, downstream sink and rollback plan;
- an offline harness that passes: `ipc_link_test` for shared memory and a
  fake D3D11 host for depth/pixel math (the encyclopedia's `blueprints/`
  holds `ipc_link_test.cpp`, `fake_host_d3d11.cpp` and `ipc_seqlock.h`).

For Tier 6 the first slice is deliberately small: log one line from the host
plugin, then pass one `float` (`player.x`) plus a synchronized frame counter
across shared memory. Do not attempt framebuffer compositing until that slice
passes with aligned frames and no torn reads.

## Separate the claim from the check

One capable agent can plan, build and test a complex mod. When the work is split, use the role names
`mod-orchestrator`, `mod-offline-worker` and `mod-game-worker`. Either way:

- Only one agent at a time touches the live game. It backs up saves first, deploys the built artifacts, runs windowed
  probes, polls the file/socket command bridge (for example a Z-floor safety teleport) and captures the logs.
- Offline work (code, shaders, harnesses) runs only synthetic tests and never needs the game.
- "It works" is accepted from the sink log, frame numbers, file timestamps or a diff image, never from a summary.

## Workspace layout and public presentation

- A mod project separates **source**, **package**, **release** and **state**.
  Read `workspace-organization` (`references/mod-workspace-organization.md`); run `uabs workspace <root>`
  before reorganizing a messy tree.
- A FOMOD root is path-dependent. Never move or rename `fomod/`, `00 Core/`,
  `01 .../` or a game asset to "tidy" the folder; the installer will break.
- Keep one version source. If `CURRENT.txt`, `VERSION`, `fomod/info.xml` and
  `publication/<ver>` disagree, stop and reconcile before shipping. Archive old
  packages under `dist/versions/<ver>/` only after checking references.
- Caches (`build/`, `vcpkg/`, `ForgeVault/`, `ghidra-cache/`) are ignored or
  outside the package; they never ship.
- A public page needs real visual proof: a 16:9 cover, at least three gallery
  stills, at least three local README images with alt text, and the
  kind-specific shot (face for characters, angles for armor, wide/detail for
  environments, motion for animation, installer/menu for tools). Run
  `uabs page <root> --kind <kind>`. A text-only page is a
  release defect, not a style choice.

## Post-mortem encyclopedia sync

At `game-mod-ship-gate.md`, before the release is called done:

1. Write or update the version-pinned field note under
   `%ENCYCLOPEDIA_ROOT%\games\<game>.md` (start from `TEMPLATE.md` there: build hash, loader version, route
   tier, sink, evidence, unresolved risks).
2. Add the error signature to `%ENCYCLOPEDIA_ROOT%\ERROR-REGISTRY.json` when the
   file exists, or record it in the project and drop it to the encyclopedia's owner as a lesson
   (`uabs lesson drop`).
3. If the encyclopedia is not present, keep the same content in the project's
   `STATE.md` and say the sync is pending. Never invent a hash or a registry
   entry.
