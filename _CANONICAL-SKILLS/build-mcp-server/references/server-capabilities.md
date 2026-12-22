# Server capabilities — the rest of the spec

Features beyond the three core primitives. Most are optional, a few are near-free wins.

---

## `instructions` — system prompt injection

One line of config, lands directly in Claude's system prompt. Use it for tool-use hints that don't fit in individual tool descriptions.

```typescript
const server = new McpServer(
  { name: "my-server", version: "1.0.0" },
  { instructions: "Always call search_items before get_item — IDs aren't guessable." },
);
```

```python
mcp = FastMCP("my-server", instructions="Always call search_items before get_item — IDs aren't guessable.")
```

This is the highest-leverage one-liner in the spec. If Claude keeps misusing your tools, put the fix here. In Claude Code it also decides whether your tools are found at all: with tool search, only names and `instructions` load at the start. Say what tasks the server covers, first things first; text past 4,096 characters is cut.

---

## Sampling, Roots, Logging — deprecated in spec 2026-07-28

SEP-2577 deprecated all three. They keep working through the deprecation window (at least twelve months), but new servers should not adopt them:

| Feature | Use instead | Older peer (2025-11-25) |
|---|---|---|
| **Sampling** (borrow the host's LLM) | Call an LLM provider API directly | TS v2 `ctx.mcpReq.requestSampling(params)` (deprecated; throws on 2026 requests — there, embed it in an `input_required` result). FastMCP 4 removed `ctx.sample`. |
| **Roots** (host-approved directories) | Tool parameters, resource URIs or server config (MCPB `user_config`) | `server.server.listRoots()` (deprecated). FastMCP 4 removed `ctx.list_roots`. `notifications/roots/list_changed` is removed in 2026-07-28. |
| **Logging** (`notifications/message`) | `stderr` on stdio, OpenTelemetry for remote | TS v2 `ctx.mcpReq.log(level, data)` (deprecated). FastMCP `await ctx.info("Processing", extra={"count": 42})`. |

Logging on 2026-07-28: `logging/setLevel` is removed; the client sets the level per request with `io.modelcontextprotocol/logLevel` in `_meta`, and a server MUST NOT emit `notifications/message` for a request without it. Levels follow syslog: `debug`, `info`, `notice`, `warning`, `error`, `critical`, `alert`, `emergency`.

Roots matter most for MCPB local servers — see `references/mcpb/references/local-security.md`.

---

## Progress — for long-running tools

Client sends a `progressToken` in request `_meta`. Server emits progress notifications against it on the same request's response stream.

```typescript
async (args, ctx) => {
  const token = ctx.mcpReq._meta?.progressToken;
  for (let i = 0; i < 100; i++) {
    if (token !== undefined) {
      await ctx.mcpReq.notify({
        method: "notifications/progress",
        params: { progressToken: token, progress: i, total: 100, message: `Step ${i}` },
      });
    }
    await doStep(i);
  }
  return { content: [{ type: "text", text: "Done" }] };
}
```

```python
async def long_task(ctx: Context) -> str:
    for i in range(100):
        await ctx.report_progress(progress=i, total=100, message=f"Step {i}")
        await do_step(i)
    return "Done"
```

---

## Cancellation — honor the abort signal

Long tools should check the SDK-provided `AbortSignal`:

```typescript
async (args, ctx) => {
  for (const item of items) {
    if (ctx.mcpReq.signal.aborted) throw new Error("Cancelled");
    await process(item);
  }
}
```

On 2026-07-28 Streamable HTTP the client cancels by closing that request's response stream; 2025-era connections and stdio send `notifications/cancelled`. The signal fires either way.

fastmcp handles this via asyncio cancellation — no explicit check needed if your handler is properly async.

---

## Completion — autocomplete for prompt args

If you've registered prompts or resource templates with arguments, you can offer autocomplete:

```typescript
import { completable } from "@modelcontextprotocol/server";

server.registerPrompt("query", {
  argsSchema: z.object({
    table: completable(z.string(), async (partial) => tables.filter(t => t.startsWith(partial))),
  }),
}, ...);
```

Low priority unless your prompts have many valid values.

---

## Which capabilities need client support?

| Feature | Server declares | Client must support | Fallback if not |
|---|---|---|---|
| `instructions` | implicit | — | — (always works) |
| Logging (deprecated) | `logging: {}` | — | stderr |
| Progress | — | sends `progressToken` | silently skip |
| Sampling (deprecated) | — | `sampling: {}` | bring your own LLM |
| Elicitation | — | `elicitation: {}` | return text, ask Claude to relay |
| Roots (deprecated) | — | `roots: {}` | config env var |

Client capabilities: on 2026-07-28 they ride in every request's `_meta` (`io.modelcontextprotocol/clientCapabilities`; TS v2 exposes the envelope as `ctx.mcpReq.envelope`) and the SDK rejects an embedded request the client can't serve with `-32021`. On 2025-era connections `server.getClientCapabilities()` (TS, deprecated, initialize-scoped) still works. fastmcp: branch on `ctx.request_context.protocol_version`.
