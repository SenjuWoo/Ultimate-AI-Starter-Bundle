# Deploy to Cloudflare Workers

Fastest path from zero to a live `https://` MCP URL. Free tier, no credit card to start, two commands to deploy.

**Trade-off:** This is a Workers-native scaffold, not a deploy target for the Express scaffold in `remote-http-scaffold.md`. Different runtime. If you need portability across hosts, stick with Express. If you just want it live, start here.

---

## Bootstrap

```bash
npm create cloudflare@latest -- my-mcp-server \
  --template=cloudflare/ai/demos/remote-mcp-authless
cd my-mcp-server
```

This pulls a minimal template with the right deps (`@modelcontextprotocol/server`, `agents`, `zod`) and a working `wrangler.jsonc`.

---

## `src/index.ts`

Replace the template's calculator example with your tools. `createMcpHandler` from `agents/mcp/server` is stateless: it builds a fresh SDK v2 `McpServer` from your factory on every request, so no Durable Object or session is needed. Register tools inside the factory (same `registerTool()` API as the Express scaffold):

```typescript
import { McpServer } from "@modelcontextprotocol/server";
import { createMcpHandler } from "agents/mcp/server";
import { z } from "zod";

function createServer() {
  const server = new McpServer(
    { name: "my-service", version: "0.1.0" },
    { instructions: "Prefer search_items before get_item — IDs aren't guessable." },
  );

  server.registerTool(
    "search_items",
    {
      description: "Search items by keyword. Returns up to `limit` matches.",
      inputSchema: z.object({
        query: z.string().describe("Search keywords"),
        limit: z.number().int().min(1).max(50).default(10),
      }),
      annotations: { title: "Search items", readOnlyHint: true },
    },
    async ({ query, limit }) => {
      const results = await upstreamApi.search(query, limit);
      return { content: [{ type: "text", text: JSON.stringify(results, null, 2) }] };
    },
  );

  return server;
}

const handler = createMcpHandler(createServer); // serves the default route "/mcp"

export default {
  fetch(request: Request, env: Env, ctx: ExecutionContext) {
    return handler(request, env, ctx);
  },
} satisfies ExportedHandler<Env>;
```

Note the call shape: Cloudflare's handler is `handler(request, env, ctx)`; the SDK's own `createMcpHandler` (in `remote-http-scaffold.md`) is `handler.fetch(request)`. Don't mix them. Keep data that must outlive a request in a binding (KV, D1, a Durable Object). Everything in `tool-design.md` and `server-capabilities.md` applies unchanged.

Migrating an existing `McpAgent` server: `McpAgent` is deprecated and feature-frozen (Agents SDK v0.20.0); follow Cloudflare's "Migrate to MCP SDK v2" guide.

---

## `wrangler.jsonc`

The template ships this — no Durable Object bindings:

```jsonc
{
  "name": "my-mcp-server",
  "main": "src/index.ts",
  "compatibility_date": "2026-07-02",
  "compatibility_flags": ["nodejs_compat"],
  "observability": { "enabled": true }
}
```

---

## Run and deploy

```bash
npx wrangler dev     # → http://localhost:<port>/mcp (wrangler prints the port)
npx wrangler deploy  # → https://my-mcp-server.<account>.workers.dev/mcp
```

`wrangler deploy` prints the live URL. That's the URL users paste into Claude.

Secrets (upstream API keys): `npx wrangler secret put UPSTREAM_API_KEY`, then read it in the factory via `import { env } from "cloudflare:workers"` (`env.UPSTREAM_API_KEY`).

---

## OAuth

Cloudflare ships `@cloudflare/workers-oauth-provider`: build an authorization server Worker with `OAuthAuthorizationServer`, then wrap your `createMcpHandler` in an `OAuthResourceServer`, which validates each request's token with the authorization server over a Service Binding. Tools read the signed-in user with `getMcpAuthContext()` from `agents/mcp/server`. See `auth.md` for the protocol details and Cloudflare's MCP Authorization guide for both Workers.
