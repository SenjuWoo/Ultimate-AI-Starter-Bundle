# Elicitation — spec-native user input

Elicitation lets a server pause mid-tool-call and ask the user for structured input. The client renders a native form (no iframe, no HTML). User fills it, server continues.

**This is the right answer for simple input.** Widgets (`build-mcp-app`) are for when you need rich UI — charts, searchable lists, visual previews. If you just need a confirmation, a picked option, or a few form fields, elicitation is simpler, spec-native, and works in any compliant host.

---

## Two wire shapes

- **Spec 2026-07-28 (current):** no server-to-client requests. The tool *returns* an `input_required` result (`resultType: "input_required"`, embedded `inputRequests`); the client asks the user and retries the same call with `inputResponses`. This is the Multi Round-Trip Requests (MRTR) pattern. Correlate across rounds with `requestState`; `notifications/elicitation/complete` and URL-mode `elicitationId` are gone.
- **2025-11-25 and earlier:** the server pushes `elicitation/create` mid-call and blocks on the answer (v2 TS: `ctx.mcpReq.elicitInput()`; it throws on a 2026-07-28 request).

## ⚠️ Capability and host support — support is new

Host support is very recent:

| Host | Status |
|---|---|
| Claude Code | ✅ since v2.1.76 (both `form` and `url` modes) |
| Claude Desktop | Unconfirmed — likely not yet or very recent |
| claude.ai | Unknown |

**A client that didn't declare the `elicitation` capability gets no form.** On 2026-07-28 the SDK rejects the call with `-32021` (missing required client capability) before anything is sent; on 2025-era connections the TS SDK's legacy shim returns a clean `isError` tool result. The SDK does this outside your handler, so plan the no-elicitation path in the tool design (see below).

### The canonical pattern (TS SDK v2 — write once, serves both eras)

```typescript
import { McpServer, inputRequired, inputResponse, acceptedContent } from "@modelcontextprotocol/server";
import type { CallToolResult, InputRequiredResult } from "@modelcontextprotocol/server";
import { z } from "zod";

const confirmSchema = z.object({ confirm: z.boolean().meta({ title: "Confirm deletion" }) });

server.registerTool("delete_all", {
  description: "Delete all items after confirmation",
  inputSchema: z.object({}),
  annotations: { title: "Delete all items", destructiveHint: true },
}, async (_args, ctx): Promise<CallToolResult | InputRequiredResult> => {
  // First round: nothing answered yet -> ask. The client retries the call with the answer.
  if (inputResponse(ctx.mcpReq.inputResponses, "confirm").kind === "missing") {
    return inputRequired({
      inputRequests: {
        confirm: inputRequired.elicit({ message: "Delete all items? This cannot be undone.", requestedSchema: confirmSchema }),
      },
    });
  }
  // Re-entry: validate the untrusted answer with the same schema (decline/cancel -> undefined).
  const answer = acceptedContent(ctx.mcpReq.inputResponses, "confirm", confirmSchema);
  if (answer?.confirm !== true) return { content: [{ type: "text", text: "Cancelled." }] };
  await deleteAll();
  return { content: [{ type: "text", text: "Deleted." }] };
});
```

On a 2025-era connection the SDK's legacy shim turns the same `inputRequired(...)` into a real `elicitation/create` push — over stdio (`serveStdio`) or a sessionful legacy wiring. Behind `createMcpHandler`'s stateless legacy fallback there is no return path, so 2025-era clients get the capability refusal there. Because the refusal happens before your result reaches the wire, the handler can't return fallback text to a client without elicitation. If such clients matter, add an explicit argument (e.g. `confirm: z.boolean().optional()`) and say in the description that Claude should ask the user in chat and pass it when no form appears.

```python
# fastmcp 4 — handshake-era connections (<= 2025-11-25) only. On 2026-07-28 ctx.elicit raises;
# return an mcp.types.InputRequiredResult and read ctx.input_responses instead (FastMCP "guard pattern").
# Branch on ctx.request_context.protocol_version if you serve both eras.
from fastmcp import Context

@mcp.tool
async def delete_all(ctx: Context) -> str:
    try:
        result = await ctx.elicit("Delete all items? This cannot be undone.", response_type=bool)
    except Exception:  # era error (ToolError) or a client without elicitation
        return "Confirmation required. Ask the user to confirm deletion, then retry."
    if result.action == "accept" and result.data:
        await do_delete()
        return "Deleted."
    return "Cancelled."
```

---

## Schema constraints

Elicitation schemas are deliberately limited — keep forms simple:

- **Flat objects only** — no nesting, no arrays of objects
- **Primitives only** — `string`, `number`, `integer`, `boolean`, `enum`
- String formats limited to: `email`, `uri`, `date`, `date-time`
- Use `title` and `description` on each property — they become form labels

If your data doesn't fit these constraints, that's the signal to escalate to a widget.

---

## Three-state response

| Action | Meaning | `content` present? |
|---|---|---|
| `accept` | User submitted the form | ✅ validated against your schema |
| `decline` | User explicitly said no | ❌ |
| `cancel` | User dismissed (escape, clicked away) | ❌ |

Treat `decline` and `cancel` differently if it matters — `decline` is intentional, `cancel` might be accidental.

The 2025-era push (`ctx.mcpReq.elicitInput()`) validates accepted content against `requestedSchema` before it resolves. On the `input_required` path nothing re-checks it, so validate with `acceptedContent(responses, key, schema)`. fastmcp's `ctx.elicit()` returns a typed discriminated union (`AcceptedElicitation[T] | DeclinedElicitation | CancelledElicitation`).

---

## fastmcp response_type shorthand (handshake-era `ctx.elicit`)

```python
await ctx.elicit("Pick a color", response_type=["red", "green", "blue"])  # enum
await ctx.elicit("Enter email", response_type=str)                         # string
await ctx.elicit("Confirm?", response_type=bool)                           # boolean

@dataclass
class ContactInfo:
    name: str
    email: str
await ctx.elicit("Contact details", response_type=ContactInfo)             # flat dataclass
```

Accepts: primitives, `list[str]` (becomes enum), dataclass, TypedDict, Pydantic BaseModel. All must be flat.

---

## Security

**MUST NOT request passwords, API keys, or tokens via elicitation** — spec requirement. Those go through OAuth or `user_config` with `sensitive: true` (MCPB), not runtime forms.

---

## When to escalate to widgets

Elicitation handles: confirm dialogs, enum pickers, short flat forms.

Reach for `build-mcp-app` widgets when you need:
- Nested or complex data structures
- Scrollable/searchable lists (100+ items)
- Visual preview before choosing (image thumbnails, file tree)
- Live-updating progress or streaming content
- Custom layouts, charts, maps
