# Remote Streamable-HTTP MCP Server — Scaffold

Minimal working servers in both recommended frameworks. Start here, then add tools.

---

## TypeScript SDK v2 (`@modelcontextprotocol/server`)

SDK v2 (stable since 2026-07-27) needs Node 20+ and zod >= 4.2. The v1 package `@modelcontextprotocol/sdk` is maintenance-only; migrate with `npx @modelcontextprotocol/codemod@latest v1-to-v2 .` at the package root.

```bash
npm init -y
npm install @modelcontextprotocol/server @modelcontextprotocol/node @modelcontextprotocol/express express zod
npm install -D typescript @types/express @types/node tsx
```

**`src/server.ts`**

```typescript
import { createMcpHandler, McpServer } from "@modelcontextprotocol/server";
import { toNodeHandler } from "@modelcontextprotocol/node";
import { createMcpExpressApp } from "@modelcontextprotocol/express";
import { z } from "zod";

// The factory runs once per request: register tools inside it, keep pools/caches at module scope.
function buildServer() {
  const server = new McpServer(
    { name: "my-service", version: "0.1.0" },
    { instructions: "Prefer search_items before calling get_item directly — IDs aren't guessable." },
  );

  // Pattern A: one tool per action
  server.registerTool(
    "search_items",
    {
      description: "Search items by keyword. Returns up to `limit` matches ranked by relevance.",
      inputSchema: z.object({
        query: z.string().describe("Search keywords"),
        limit: z.number().int().min(1).max(50).default(10),
      }),
      annotations: { title: "Search items", readOnlyHint: true },
    },
    async ({ query, limit }, ctx) => {
      // ctx.mcpReq.signal is an AbortSignal — check it in long loops for cancellation
      const results = await upstreamApi.search(query, limit);
      return {
        content: [{ type: "text", text: JSON.stringify(results, null, 2) }],
      };
    },
  );

  server.registerTool(
    "get_item",
    {
      description: "Fetch a single item by its ID.",
      inputSchema: z.object({ id: z.string() }),
      annotations: { title: "Get item", readOnlyHint: true },
    },
    async ({ id }) => {
      const item = await upstreamApi.get(id);
      return { content: [{ type: "text", text: JSON.stringify(item) }] };
    },
  );

  return server;
}

// Serves spec 2026-07-28 per request and, by default, 2025-era (initialize-handshake) clients statelessly.
const handler = createMcpHandler(buildServer);

// Defaults validate Host/Origin for localhost only. Deployed (or behind a tunnel), name your hosts:
// createMcpExpressApp({ host: "0.0.0.0", allowedHosts: ["mcp.example.com"] })
const app = createMcpExpressApp();
const node = toNodeHandler(handler);
app.all("/mcp", (req, res) => void node(req, res, req.body));

app.listen(Number(process.env.PORT ?? 3000));
```

On web-standard runtimes (Workers, Deno, Bun) `export default handler` is the whole mount; put `hostHeaderValidationResponse` / `originValidationResponse` (from `@modelcontextprotocol/server`) in front of `handler.fetch`.

**State:** spec 2026-07-28 has no sessions (`Mcp-Session-Id`, the GET stream and `Last-Event-ID` resumability are gone). Keep cross-call state in explicit handles passed as tool arguments or in a store keyed by user. A sessionful 2025 deployment (`NodeStreamableHTTPServerTransport` from `@modelcontextprotocol/node`, or `WebStandardStreamableHTTPServerTransport`) serves 2025-era clients only; keep it for those by routing `isLegacyRequest(request)` to it in front of `createMcpHandler(buildServer, { legacy: "reject" })`.

---

## FastMCP 4.x (Python)

FastMCP 4 builds on MCP Python SDK v2 and needs Python 3.11+.

```bash
pip install "fastmcp>=4"
```

**`server.py`**

```python
from fastmcp import FastMCP

mcp = FastMCP(
    name="my-service",
    instructions="Prefer search_items before calling get_item directly — IDs aren't guessable.",
)

@mcp.tool(annotations={"readOnlyHint": True})
def search_items(query: str, limit: int = 10) -> list[dict]:
    """Search items by keyword. Returns up to `limit` matches ranked by relevance."""
    return upstream_api.search(query, limit)

@mcp.tool(annotations={"readOnlyHint": True})
def get_item(id: str) -> dict:
    """Fetch a single item by its ID."""
    return upstream_api.get(id)

if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=3000)
```

FastMCP derives the JSON schema from type hints and the docstring becomes the tool description. Keep docstrings terse and action-oriented — they land in Claude's context window verbatim.

---

## Search + execute pattern (large API surface)

When wrapping 50+ endpoints for hosts that load every schema, register a search tool plus one execute tool for reads and one for writes. The Claude directory rejects a single tool that does both.

```typescript
const CATALOG = loadActionCatalog(); // { id, description, paramSchema, readOnly }[]

server.registerTool(
  "search_actions",
  {
    description: "Find available actions matching an intent. Call this first to discover what's possible. Returns action IDs, descriptions, and parameter schemas.",
    inputSchema: z.object({ intent: z.string().describe("What you want to do, in plain English") }),
    annotations: { title: "Search actions", readOnlyHint: true },
  },
  async ({ intent }) => {
    const matches = rankActions(CATALOG, intent).slice(0, 10);
    return { content: [{ type: "text", text: JSON.stringify(matches, null, 2) }] };
  },
);

for (const readOnly of [true, false]) {
  server.registerTool(
    readOnly ? "read_action" : "write_action",
    {
      description: `Run a ${readOnly ? "read-only" : "changing"} action of the Example API (https://api.example.com/docs) by ID. IDs and params schemas come from search_actions.`,
      inputSchema: z.object({
        action_id: z.string(),
        params: z.record(z.string(), z.unknown()),
      }),
      annotations: { title: readOnly ? "Read action" : "Write action", readOnlyHint: readOnly, destructiveHint: !readOnly },
    },
    async ({ action_id, params }) => {
      const action = CATALOG.find(a => a.id === action_id && a.readOnly === readOnly);
      if (!action) {
        return { isError: true, content: [{ type: "text", text: `No ${readOnly ? "read-only" : "changing"} action ${action_id}. Use search_actions.` }] };
      }
      validate(params, action.paramSchema);
      const result = await dispatch(action, params);
      return { content: [{ type: "text", text: JSON.stringify(result) }] };
    },
  );
}
```

Return `readOnly` with each search result so Claude picks the right tool. `rankActions` can be simple keyword matching to start. Upgrade to embeddings if precision matters.

---

## Test it

The MCP Inspector connects to any transport and lets you poke tools interactively.

```bash
# Interactive — opens a UI on localhost:6274
npx @modelcontextprotocol/inspector
# → select "Streamable HTTP", paste http://localhost:3000/mcp, Connect
```

For scripted checks (CI, smoke tests):

```bash
npx @modelcontextprotocol/inspector --cli http://localhost:3000/mcp \
  --transport http --method tools/list

npx @modelcontextprotocol/inspector --cli http://localhost:3000/mcp \
  --transport http --method tools/call --tool-name search_items --tool-arg query=test
```

Raw spec 2026-07-28 probe: every POST carries `MCP-Protocol-Version` and `Mcp-Method` headers that match the body, and the version also rides in `_meta`. `server/discover` is mandatory on every 2026 server:

```bash
curl -s -X POST http://localhost:3000/mcp \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -H 'MCP-Protocol-Version: 2026-07-28' -H 'Mcp-Method: server/discover' \
  -d '{"jsonrpc":"2.0","id":1,"method":"server/discover","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{}}}}'
```

A 2025-era client opens with `initialize` instead and sends no `_meta` envelope; `createMcpHandler` answers both.

---

## Connect users

Once deployed, users add the URL directly — no install step.

| Surface | How |
|---|---|
| **Claude Code** | `claude mcp add --transport http <name> <url>` (add `--scope user` for global, `--header "Authorization: Bearer ..."` for auth) |
| **Claude Desktop / Claude.ai** | Settings → Connectors → Add custom connector. **Not** `claude_desktop_config.json` — remote servers configured there are ignored. |
| **Connector directory** | Anthropic maintains a submission guide for listing in the public connector directory. |

---

## Deploy

**Fastest path:** Cloudflare Workers — two commands from zero to a live `https://` URL on the free tier. Uses a Workers-native scaffold (not Express). → `deploy-cloudflare-workers.md`

**This Express scaffold** runs on any Node host — Render, Railway, Fly.io, a VPS. Containerize it (`node:24-slim` or another image in LTS, copy, `npm ci`, `node dist/server.js`) and ship. FastMCP is the same story with a Python base image.

---

## Deployment checklist

- [ ] `POST /mcp` answers `server/discover` (spec 2026-07-28) and, if you serve 2025-era clients, `initialize`
- [ ] `tools/list` returns your tools with complete schemas
- [ ] Errors return structured MCP errors, not HTTP 500s with HTML bodies
- [ ] CORS headers set if browser clients will connect
- [ ] `Origin` header validated on `/mcp` (spec MUST — DNS rebinding prevention)
- [ ] `MCP-Protocol-Version` header honored (400 + `UnsupportedProtocolVersionError` for unsupported versions); `Mcp-Method` / `Mcp-Name` must match the body
- [ ] `instructions` field set if tool-use needs hints
- [ ] Health check endpoint separate from `/mcp` (hosts poll it)
- [ ] Secrets from env vars, never hardcoded
- [ ] If OAuth: CIMD (DCR only for authorization servers without CIMD) — see `auth.md`
