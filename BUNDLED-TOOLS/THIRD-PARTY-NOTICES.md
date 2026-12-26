# Third-party tools and integrations

Catalog entries are not all bundled binaries or enabled servers. Installation
lanes, pins, hashes and compatibility holds live in [CATALOG.json](CATALOG.json).
OMNI and Super MCP Router are evaluations, Windows MCP is opt-in, claude-mem
requires `-WithClaudeMem`, and ComfyUI CLI is optional/user-managed.

Upstream licences and included notices govern each payload; the pack's MIT
licence does not relicense them. Labels identify upstream terms, not an audit
of every dependency. Preserve all included licences and attribution.

| Component ID | Project / upstream | Licence |
| --- | --- | --- |
| `universal-modder` | [Universal Modder](https://github.com/rehan-remade/universal-modder) | MIT; fonts SIL OFL |
| `uabs-toolbox` | [UABS Toolbox](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle) | MIT (this bundle); depends on the MIT `mcp` SDK |
| `housecarl` | [houseCARL](https://github.com/Avick3110/houseCARL) | GPL-3.0-only |
| `codebase-memory` | [codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp) | MIT |
| `headroom` | [Headroom](https://github.com/headroomlabs-ai/headroom) | Apache-2.0 |
| `superpowers` | [Superpowers](https://github.com/obra/superpowers) | MIT |
| `ponytail` | [Ponytail](https://github.com/DietrichGebert/ponytail) | MIT |
| `codeburn` | [CodeBurn](https://github.com/getagentseal/codeburn) | MIT |
| `last30days` | [last30days](https://github.com/mvanhorn/last30days-skill) | MIT, Copyright (c) 2026 Matt Van Horn; bundled X client MIT (its LICENSE is in the archive) |
| `cli-anything-hub` | [CLI-Anything Hub](https://github.com/HKUDS/CLI-Anything) | MIT (wheel); Apache-2.0 (repo) |
| `impeccable` | [Impeccable](https://github.com/pbakaus/impeccable) | Apache-2.0 |
| `code-review-skill` | [Code Review Skill](https://github.com/awesome-skills/code-review-skill) | MIT |
| `obsidian-skills` | [Obsidian Skills](https://github.com/obsidianmd/obsidian-skills) | MIT |
| `claude-mem` | [claude-mem](https://github.com/thedotmack/claude-mem) | Apache-2.0 |
| `playwright-mcp` | [Playwright MCP](https://github.com/microsoft/playwright-mcp) | Apache-2.0 |
| `firecrawl-mcp` | [Firecrawl MCP](https://github.com/firecrawl/firecrawl-mcp-server) | MIT |
| `perplexity-mcp` | [Perplexity MCP](https://github.com/perplexityai/modelcontextprotocol) | MIT |
| `context7` | [Context7 Documentation MCP](https://github.com/upstash/context7) | MIT |
| `github-mcp-server` | [GitHub MCP Server (official)](https://github.com/github/github-mcp-server) | MIT |
| `serena` | [Serena](https://github.com/oraios/serena) | See upstream LICENSE |
| `chrome-devtools-mcp` | [Chrome DevTools MCP](https://github.com/ChromeDevTools/chrome-devtools-mcp) | Apache-2.0 |
| `shadcn-mcp` | [shadcn registry MCP](https://github.com/shadcn-ui/ui) | MIT |
| `blender-mcp` | [Blender MCP](https://github.com/ahujasid/mcp-for-blender) | GPL-3.0-or-later |
| `godot-mcp` | [Godot MCP](https://github.com/Coding-Solo/godot-mcp) | MIT |
| `unity-mcp` | [Unity MCP](https://github.com/IvanMurzak/Unity-MCP) | Apache-2.0 |
| `mcp-for-unity` | [MCP for Unity](https://github.com/CoplayDev/unity-mcp) | MIT |
| `rtk` | [RTK (Rust Token Killer)](https://github.com/rtk-ai/rtk) | Apache-2.0 |
| `omni` | [OMNI, now Contexere (context distillation)](https://github.com/fajarhide/contexere) | Apache-2.0 |
| `windows-mcp` | [Windows MCP](https://github.com/CursorTouch/Windows-MCP) | MIT |
| `freefall` | [Freefall](https://github.com/walidboulanouar/freefall) | MIT |
| `super-mcp-router` | [Super MCP Router](https://github.com/mindstone/Super-MCP) | Apache-2.0 |
| `sequential-thinking` | [Sequential Thinking MCP Server](https://github.com/modelcontextprotocol/servers) | MIT |
| `playwright-cli` | [Playwright CLI](https://github.com/microsoft/playwright-cli) | Apache-2.0 |
| `comfy-cli` | [ComfyUI CLI](https://github.com/Comfy-Org/comfy-cli) | GPL-3.0 |
| `rea` | [REA](https://github.com/morluto/rea) | MIT; optional CLI, not a bundled tool suite |
| `reverse-this` | [Reverse THIS!](https://github.com/SenjuWoo/reverse-this) | Optional standalone analysis workbench; source MIT, individual payload licenses apply |
| Reverse THIS! integration | [Reverse THIS!](https://github.com/SenjuWoo/reverse-this) | MIT kit; each discovered tool retains its licence |

The last30days archive carries no licence file of its own, so its notice is here:

> MIT License. Copyright (c) 2026 Matt Van Horn.
>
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

Skyrim Forge is maintained by the bundle author at
[SenjuWoo/SkyrimForge](https://github.com/SenjuWoo/SkyrimForge); its release
archive carries its own licence and dependency notices. The bundle installs the
pinned, SHA-256-verified release only with the Skyrim pack.

Additional sources—Anthropic MCP/skill-creator guides, img2threejs, the discovery
CLI and canonical process/design/Obsidian skills—are in
[the skill notices](../_CANONICAL-SKILLS/THIRD-PARTY-NOTICES.md).
Optional cloud services have their own accounts, quotas and terms; listing one
here does not provision an account or authorize uploading user data.
