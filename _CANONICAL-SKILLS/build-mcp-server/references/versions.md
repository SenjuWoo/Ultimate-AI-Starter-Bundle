# Version pins

Every version-sensitive claim in this skill, in one place. When updating the skill, check these first. Paths are relative to the skill folder.

| Claim | Where stated | Last verified |
|---|---|---|
| MCP spec 2026-07-28 is current: stateless (no `initialize`, no sessions), `server/discover` mandatory, MRTR replaces server-initiated requests, Roots/Sampling/Logging deprecated (SEP-2577) | `references/remote-http-scaffold.md`, `references/elicitation.md`, `references/server-capabilities.md`, `references/resources-and-prompts.md` | 2026-12-22 |
| CIMD is the SHOULD path, DCR Deprecated (spec 2026-07-28) | `references/auth.md` | 2026-12-03 |
| TS SDK v2 (`@modelcontextprotocol/server` 2.6.0, stable since 2026-07-27; Node 20+, zod >= 4.2); v1 `@modelcontextprotocol/sdk` maintenance-only | `SKILL.md`, `references/remote-http-scaffold.md`, `references/mcp-apps/GUIDE.md`, `references/mcpb/GUIDE.md` | 2026-12-22 |
| `@modelcontextprotocol/ext-apps` 2.x (2.2.0 latest; peers `/core` + `/client` + `/server` ^2, zod ^4.2); bundled from `node_modules`, no CDN pin; `downloadFile` takes `contents` | `references/mcp-apps/GUIDE.md`, `references/mcp-apps/references/iframe-sandbox.md`, `references/mcp-apps/references/apps-sdk-messages.md` | 2026-12-22 |
| FastMCP 4.x (`ctx.sample` / `ctx.list_roots` removed, `ctx.elicit` handshake-era only) | `SKILL.md`, `references/remote-http-scaffold.md`, `references/elicitation.md`, `references/server-capabilities.md` | 2026-12-03 |
| Where Claude shows elicitation, and its limits | `references/elicitation.md`, `SKILL.md` | 2026-12-22 |
| Claude Code cuts server instructions at 4,096 and searched tool descriptions at 16,384 characters; tool search on by default; result limits | `references/tool-design.md`, `references/server-capabilities.md`, `references/mcp-apps/references/payload-budgeting.md` | 2026-12-22 |
| Claude auth types incl. `static_headers` (custom connectors only) | `references/auth.md`, `references/mcp-apps/GUIDE.md`, `references/mcp-apps/references/directory-checklist.md` | 2026-12-22 |
| Anthropic outbound IPv4 `160.79.104.0/21`, `153.61.208.0/20` | `references/mcp-apps/references/abuse-protection.md` | 2026-12-22 |
| MCPB manifest schema v0.4 (`modelcontextprotocol/mcpb`), `uv` server type; directory no longer accepts MCPB | `references/mcpb/GUIDE.md`, `references/mcpb/references/manifest-schema.md` | 2026-12-22 |
| CF `agents` SDK `createMcpHandler` from `agents/mcp/server` (`McpAgent` deprecated) | `references/deploy-cloudflare-workers.md` | 2026-12-03 |
| CF template path `cloudflare/ai/demos/remote-mcp-authless` | `references/deploy-cloudflare-workers.md` | 2026-12-22 |

## How to verify

```bash
# Claude's own limits and host support: open the page you need from the index
curl -sL https://claude.com/docs/llms.txt | grep connectors/building

# Current spec revision
curl -sL https://modelcontextprotocol.io/specification/versioning.md | grep -i "current"

# SDK and ext-apps latest
npm view @modelcontextprotocol/server version
npm view @modelcontextprotocol/ext-apps version peerDependencies

# FastMCP latest
curl -s https://pypi.org/pypi/fastmcp/json | python -c "import json,sys; print(json.load(sys.stdin)['info']['version'])"

# CF template still exists
gh api repos/cloudflare/ai/contents/demos/remote-mcp-authless/src/index.ts --jq '.sha'

# MCPB schema
curl -sI https://raw.githubusercontent.com/modelcontextprotocol/mcpb/main/schemas/mcpb-manifest-v0.4.schema.json | head -1
```
