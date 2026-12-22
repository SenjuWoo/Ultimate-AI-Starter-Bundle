# Elicitation — spec-native user input

Elicitation lets a server pause mid-tool-call and ask the user for structured input. The client renders a native form (no iframe, no HTML). User fills it, server continues.

**This is the right answer for simple input.** Widgets (`references/mcp-apps/GUIDE.md`) are for when you need rich UI — charts, searchable lists, visual previews. If you just need a confirmation, a picked option, or a few form fields, elicitation is simpler, spec-native, and works in any compliant host.

---

## Two wire shapes

- **Spec 2026-07-28 (current):** no server-to-client requests. The tool *returns* an `input_required` result (`resultType: "input_required"`, embedded `inputRequests`); the client asks the user and retries the same call with `inputResponses`. This is the Multi Round-Trip Requests (MRTR) pattern. Correlate across rounds with `requestState`; `notifications/elicitation/complete` and URL-mode `elicitationId` are gone.
- **2025-11-25 and earlier:** the server pushes `elicitation/create` mid-call and blocks on the answer (v2 TS: `ctx.mcpReq.elicitInput()`; it throws on a 2026-07-28 request).

## Where Claude shows it, and the limits

Source: https://claude.com/docs/connectors/building/elicitation (read 2026-12-22). In chat this needs spec 2026-07-28; on older versions don't rely on forms in chat.

| Surface | Shown? |
|---|---|
| Chat on claude.ai web, Claude Desktop and mobile | Yes, when the call declares `elicitation` |
| Claude Code: terminal, desktop Code tab, VS Code extension, web | Yes, while a person has the session open (terminal since v2.1.76) |
| Cowork outside chat, `claude -p`, scheduled or unattended runs | No |

Limits in chat: plan for 90 seconds to answer, but accept an answer and its `requestState` for at least four minutes; at most nine rounds, four requests in one result and 10 requests in one call; one result under 32 KiB; 64 fields in a form; 4,000 characters in `message`. Claude Code on the web: plan for 60 seconds. A person can also never answer: treat `cancel` or no second call as normal and return a plain result that says so.

**A call that didn't declare the `elicitation` capability gets no form.** On 2026-07-28 the SDK rejects it with `-32021` (missing required client capability) before anything is sent; on 2025-era connections the TS SDK's legacy shim returns a clean `isError` tool result. The capability can change from one call to the next, so check it on every call (below).

### The canonical pattern (TS SDK v2 — write once, serves both eras)

```typescript
import { McpServer, inputRequired, inputResponse, acceptedContent } from "@modelcontextprotocol/server";
import type { CallToolResult, InputRequiredResult } from "@modelcontextprotocol/server";
import { z } from "zod";

const confirmSchema = z.object({ confirm: z.boolean().optional().meta({ title: "Confirm deletion" }) });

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

On a 2025-era connection the SDK's legacy shim turns the same `inputRequired(...)` into a real `elicitation/create` push — over stdio (`serveStdio`) or a sessionful legacy wiring. Behind `createMcpHandler`'s stateless legacy fallback there is no return path, so 2025-era clients get the capability refusal there. To answer such a client in text, check before you ask:

```typescript
// envelope is the 2026-07-28 request _meta; it is undefined on 2025-era connections
// (import CLIENT_CAPABILITIES_META_KEY from "@modelcontextprotocol/server")
const envelope = ctx.mcpReq.envelope as Record<string, any> | undefined;
if (envelope && !envelope[CLIENT_CAPABILITIES_META_KEY]?.elicitation) {
  return { content: [{ type: "text", text: "Not deleted: this needs the user's confirmation, and no form can be shown here." }] };
}
```

Tested on `@modelcontextprotocol/server` 2.6.0: with the check the call returns that text, without it `-32021`. If the tool must also work without a form, add an optional argument (e.g. `confirm`) and say in the description that it carries the user's own answer.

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
- **Primitives** — `string`, `number`, `integer`, `boolean`, `enum`; the only arrays allowed are multi-select enums
- **Never put a boolean in `required`** — an unticked box can come back `false` or not at all; treat both as no
- Validate every answer again on the server; optional fields can be left out or come back as an empty string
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

Reach for MCP-app widgets (`references/mcp-apps/GUIDE.md`) when you need:
- Nested or complex data structures
- Scrollable/searchable lists (100+ items)
- Visual preview before choosing (image thumbnails, file tree)
- Live-updating progress or streaming content
- Custom layouts, charts, maps
