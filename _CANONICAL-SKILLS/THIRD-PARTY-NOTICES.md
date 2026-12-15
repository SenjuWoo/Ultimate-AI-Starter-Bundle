# Third-party skills bundled here

Most skills in `_CANONICAL-SKILLS/` are written for this pack. The ones below
came from other projects and are redistributed under their own licences. They
are listed so provenance is visible without opening every `SKILL.md`.

This file covers **skills**. For the redistributed tools and binaries, see
[`BUNDLED-TOOLS/THIRD-PARTY-NOTICES.md`](../BUNDLED-TOOLS/THIRD-PARTY-NOTICES.md).

The pack installs these to **every detected provider** (Claude, Codex, Grok,
Kimi, Hermes). That is the point of carrying them here rather than leaving them
as a plugin: a plugin serves one provider, a canonical skill serves all five.

## Universal Modder — `rehan-remade/universal-modder`, MIT

`universal-modder` routes to all eleven upstream skill guides as on-demand
references, from commit `2c2201437ca676fb4e5f06a18fff6e8db99eef0f` (0.2.0, built as 0.2.0+uabs.2c22014).
The CLI source, offline tests and knowledge snapshot are in
`BUNDLED-TOOLS/universal-modder`, with upstream LICENSE and the font OFL notices.
UABS pins dependencies, includes the knowledge snapshot in the wheel, and
discovers Windows Steam roots from the registry, and never echoes matched credentials. Upstream plugin hooks and
fal MCP registrations are not installed; cloud asset calls remain optional.

## Anthropic — `anthropics/claude-plugins-official`, Apache-2.0

| skill | upstream plugin | note |
|---|---|---|
| `skill-creator` | `skill-creator` | Authoring, evaluating and benchmarking skills. Carries its own `LICENSE.txt`. Its `agents/` helpers use Claude Code subagents and do nothing on other providers; the authoring guidance and the Python scripts are portable. |
| `build-mcp-server` | `mcp-server-dev` | Entry point for MCP server development; hands off to the two below. |
| `build-mcpb` | `mcp-server-dev` | Packaging an MCP server as a `.mcpb` bundle. |
| `build-mcp-app` | `mcp-server-dev` | Interactive UI widgets over MCP. |

The three `mcp-server-dev` skills are kept as a **set**: `build-mcp-server`
explicitly hands off to the other two, so taking one alone leaves a dangling
reference.

They were vendored from upstream commit `f4b5494fb45946c1256e883001300dad87ffa036`
and updated locally on 2026-12-03 for MCP spec 2026-07-28, TypeScript SDK v2,
ext-apps 2.x and FastMCP 4, which upstream did not yet cover.

## Impeccable — `pbakaus/impeccable`, Apache-2.0

`impeccable` is the `.agents/skills/impeccable` payload from the official
**skill-v4.1.3** `universal.zip` (29,823,936 bytes, SHA-256
`fdcb41a24ddfb613786e3141bc7bb8466a406ffbd437a2e302f4ca70181bed9f`). UABS
removes its provider-directory pin/self-update path and generated hook cache and
applies the bundle's security hardening. Its vendored detector handles local,
offline scans; the separately pinned CLI supplies explicit CLI and hook actions.
The included `LICENSE` is upstream's.

## skills CLI — `vercel-labs/skills`, MIT

No upstream source is vendored. The `skill-discovery` wrapper invokes the exact
published `skills@1.5.23` package on demand with telemetry disabled and exposes
only its read-only `find` command. Its output is discovery evidence, never an
installation decision.

## Obsidian — `obsidianmd/obsidian-skills`

| skill |
|---|
| `defuddle` |
| `json-canvas` |
| `obsidian-bases` |
| `obsidian-cli` |
| `obsidian-markdown` |

These MIT-licensed guides are included canonically. A native plugin serving
the same files adds duplicate index entries; prefer one owner per provider.
The `obsidian-cli` flag lines (`open`, no `silent`) and the `obsidian-bases`
`kanban` view type follow upstream commit
`9c9560a870fd490b0e1a847f2c8401a50e2d931d`; the Obsidian help links were moved
to `obsidian.md/help` locally on 2026-12-03.
Independently configured user plugins are not globally disabled by this notice.

## Code Review Skill — `awesome-skills/code-review-skill`, MIT

`code-review-skill` retains the upstream `LICENSE` and attribution. Its canonical
copy is distributed across provider trees rather than reinstalled over itself.

## houseCARL — `Avick3110/houseCARL`, GPL-3.0-only

The canonical `housecarl` guide retains upstream GPL text and its third-party
notice. The separate tool payload and prerequisites are listed in the tool
catalog. Inclusion here does not change those terms or enable its MCP globally.

## Process guides — Superpowers and Ponytail, MIT

The canonical process family incorporates guides from
[`obra/superpowers`](https://github.com/obra/superpowers) and
[`DietrichGebert/ponytail`](https://github.com/DietrichGebert/ponytail).
Their native plugin payloads retain upstream licences; provider tailoring and
bundle-specific routing are adaptations, not a claim of original authorship.

## Engineering guides — `mattpocock/skills` and `addyosmani/agent-skills`, MIT

Since 9.0.0 twelve skills that were an opt-in install are adapted into canonical
references (tightened, cross-linked to bundle owners, bundle-specific clauses
dropped as recorded in [`docs/TOOL-EVALUATIONS.md`](../docs/TOOL-EVALUATIONS.md)).
Each adapted file ends with an "Adapted from ..." line.

| bundle file | upstream | upstream path |
|---|---|---|
| `software-design/references/domain-modeling.md` | `mattpocock/skills` | `skills/engineering/domain-modeling/` |
| `software-design/references/module-design.md` | `mattpocock/skills` | `skills/engineering/codebase-design/` |
| `software-design/references/spec-writing.md` | `mattpocock/skills` | `skills/engineering/to-spec/` |
| `software-design/references/triage.md` | `mattpocock/skills` | `skills/engineering/triage/` |
| `software-design/references/retro.md` | `mattpocock/skills` | `skills/engineering/retro/` |
| `software-design/references/writing-for-agents.md` | `mattpocock/skills` | `skills/productivity/writing-for-agents/` |
| `software-design/references/api-and-interface-design.md` | `addyosmani/agent-skills` | `skills/api-and-interface-design/` |
| `software-design/references/deprecation-and-migration.md` | `addyosmani/agent-skills` | `skills/deprecation-and-migration/` |
| `reliability-engineering/references/security-hardening.md` | `addyosmani/agent-skills` | `skills/security-and-hardening/`, `references/security-checklist.md` |
| `reliability-engineering/references/performance-optimization.md` | `addyosmani/agent-skills` | `skills/performance-optimization/`, `references/performance-checklist.md` |
| `reliability-engineering/references/observability-instrumentation.md` | `addyosmani/agent-skills` | `skills/observability-and-instrumentation/`, `references/observability-checklist.md` |
| `token-efficiency/references/context-engineering.md` | `addyosmani/agent-skills` | `skills/context-engineering/` |

Pinned revisions: `mattpocock/skills` at `f72828b1963140a33111a18bb3c4c64ebac305bc`,
`addyosmani/agent-skills` at `301b02b12bff98e4688e6984af6556802322bbde`.

Earlier adaptations from `mattpocock/skills` (8.56.9) carry the same notice:
`test-driven-development` (with `references/mocking.md`, `references/tests.md`),
`systematic-debugging`, `research-verification`, `prototype` (with
`references/LOGIC.md`, `references/UI.md`), `code-review-skill`, `grilling` and
`improve-codebase-architecture` (with `references/HTML-REPORT.md`).

`diagram-design` and `research-verification/references/recent-community-signal.md`
are original text. `cathrynlavery/diagram-design` (MIT) was evaluated at commit
`649625125295c9befca4151a6c06838d2f735fd4` and not adapted; none of its text,
code or assets is included.

Copyright (c) 2026 Matt Pocock (`mattpocock/skills`)

Copyright (c) 2025 Addy Osmani (`addyosmani/agent-skills`)

Both repositories use this permission notice:

> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.

## What was deliberately NOT taken

Reviewed from the same Apache-2.0 marketplace and rejected, so the decision is
not re-litigated every time someone browses it:

- **`hookify/writing-rules`** — teaches the rule syntax of `hookify`, a plugin
  this pack does not install. A skill describing an absent tool is index budget
  spent on nothing.
- **`claude-security`** — `disable-model-invocation: true`, and it orchestrates
  Claude Code agent panels, so it is inert on the other four providers. The pack
  already carries `security-boundaries`, `secret-hygiene` and
  `supply-chain-verification` (now references of `reliability-engineering`).
- **`claude-md-management/claude-md-improver`** — would audit and rewrite the
  same `CLAUDE.md` this pack's own preamble wiring owns. Two writers, one file.
- **`plugin-dev/*`** (7 skills) — Claude Code plugin format: structure,
  settings, commands, agents. Correct for Claude, noise on the other four.
- **`frontend-design`** — prompt-only and now overlapped by Impeccable's
  cross-provider design router plus executable detector.
- **`session-report`, `receipts`, `project-artifact`,
  `playground`, `math-olympiad`, `example-plugin/*`, `cwc-makers/*`** — off
  mission for a provider-setup pack.

Every entry added here costs index budget on every provider, and on Codex that
budget is fixed and split across all entries — so the bar for adding one is
that it works on more than one provider and is not already covered.
