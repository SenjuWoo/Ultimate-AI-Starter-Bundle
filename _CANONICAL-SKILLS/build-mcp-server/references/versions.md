# Version pins

Every version-sensitive claim in this skill, in one place. When updating the skill, check these first.

| Claim | Where stated | Last verified |
|---|---|---|
| MCP spec 2026-07-28 is current: stateless (no `initialize`, no sessions), `server/discover` mandatory, MRTR replaces server-initiated requests, Roots/Sampling/Logging deprecated (SEP-2577) | `remote-http-scaffold.md`, `elicitation.md`, `server-capabilities.md`, `resources-and-prompts.md` | 2026-12-03 |
| CIMD is the SHOULD path, DCR Deprecated (spec 2026-07-28) | `auth.md` | 2026-12-03 |
| TS SDK v2 (`@modelcontextprotocol/server` 2.x, stable 2026-07-27; Node 20+, zod >= 4.2); v1 `@modelcontextprotocol/sdk` maintenance-only | `build-mcp-server/SKILL.md`, `remote-http-scaffold.md`, `build-mcp-app/SKILL.md`, `build-mcpb/SKILL.md` | 2026-12-03 |
| `@modelcontextprotocol/ext-apps` 2.x (2.0.4 latest; peers `/client` + `/server` ^2, zod ^4.2); bundled from `node_modules`, no CDN pin | `build-mcp-app/SKILL.md`, `build-mcp-app/references/iframe-sandbox.md` | 2026-12-03 |
| FastMCP 4.x (`ctx.sample` / `ctx.list_roots` removed, `ctx.elicit` handshake-era only) | `build-mcp-server/SKILL.md`, `remote-http-scaffold.md`, `elicitation.md`, `server-capabilities.md` | 2026-12-03 |
| Claude Code >=2.1.76 for elicitation | `elicitation.md`, `build-mcp-server/SKILL.md` | 2026-12-03 |
| Claude auth types incl. `static_headers` (custom connectors only) | `auth.md`, `build-mcp-app/SKILL.md`, `directory-checklist.md` | 2026-12-03 |
| Anthropic outbound IPv4 `160.79.104.0/21`, `153.61.208.0/20` | `build-mcp-app/references/abuse-protection.md` | 2026-12-03 |
| MCPB manifest schema v0.4 (`modelcontextprotocol/mcpb`), `uv` server type; directory no longer accepts MCPB | `build-mcpb/SKILL.md`, `build-mcpb/references/manifest-schema.md` | 2026-12-03 |
| CF `agents` SDK `createMcpHandler` from `agents/mcp/server` (`McpAgent` deprecated) | `deploy-cloudflare-workers.md` | 2026-12-03 |
| CF template path `cloudflare/ai/demos/remote-mcp-authless` | `deploy-cloudflare-workers.md` | 2026-12-03 |

## How to verify

```bash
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
