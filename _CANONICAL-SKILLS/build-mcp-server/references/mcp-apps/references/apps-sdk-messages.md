# ext-apps messaging — widget ↔ host ↔ server

The `@modelcontextprotocol/ext-apps` package provides the `App` class (browser side) and `registerAppTool`/`registerAppResource` helpers (server side). Messaging is bidirectional and persistent.

## Construction

```js
const app = new App(
  { name: "MyWidget", version: "1.0.0" },
  {},                       // capabilities
  { autoResize: true },     // options
);
```

`autoResize: true` wires a `ResizeObserver` that emits `ui/notifications/size-changed` so the host iframe height tracks your rendered content. Without it the frame is fixed-height and tall renders get clipped — set it for any widget whose height depends on data.

---

## Widget → Host

### `app.sendMessage({ role, content })`

Inject a visible message into the conversation. This is how user actions become conversation turns.

```js
app.sendMessage({
  role: "user",
  content: [{ type: "text", text: "User selected order #1234" }],
});
```

The message appears in chat and Claude responds to it. Use `role: "user"` — the widget speaks on the user's behalf.

### `app.updateModelContext({ content })`

Update Claude's context **silently** — no visible message. Use for state that informs but doesn't warrant a chat bubble.

```js
app.updateModelContext({
  content: [{ type: "text", text: "Currently viewing: orders from last 30 days" }],
});
```

### `app.callServerTool({ name, arguments })`

Call a tool on your MCP server directly, bypassing Claude. Returns the tool result.

```js
const result = await app.callServerTool({
  name: "fetch_order_details",
  arguments: { orderId: "1234" },
});
```

Use for data fetches that don't need Claude's reasoning — pagination, detail lookups, refreshes.

### `app.openLink({ url })`

Open a URL in a new browser tab, host-mediated. **Required** for any outbound navigation — the iframe sandbox blocks `window.open()` and `<a target="_blank">`.

```js
await app.openLink({ url: "https://example.com/cart" });
```

For anchors in rendered HTML, intercept the click:

```js
card.querySelector("a").addEventListener("click", (e) => {
  e.preventDefault();
  app.openLink({ url: e.currentTarget.href });
});
```

### `app.downloadFile({ contents })`

Host-mediated download (the sandbox blocks `<a download>`, `blob:` and `data:` URLs). Call it from a click; Claude asks the user first, so give it a long timeout. Not every surface offers it: check the capability after `connect()`.

```js
if (app.getHostCapabilities()?.downloadFile) {
  const { isError } = await app.downloadFile({
    contents: [{
      type: "resource",
      // the last segment of uri is the file name; use `blob` (plain base64) instead of `text` for binary
      resource: { uri: "file:///export.csv", mimeType: "text/csv", text: csv },
    }],
  }, { timeout: 600_000 });
}
```

Claude does not fetch `resource_link` items here; send the data itself.

### `app.requestDisplayMode({ mode })`

Ask the host to switch the widget. The SDK defines `"inline"`, `"pip"` and `"fullscreen"`; Claude offers inline and fullscreen, and opens fullscreen as a side panel where it can. Declare what the view supports in the `App` constructor's second argument, `{ availableDisplayModes: ["inline", "fullscreen"] }`, or Claude refuses the request. Then check `getHostContext().availableDisplayModes` first; hide the control if the mode isn't offered. The host responds by firing `onhostcontextchanged` with new `displayMode` and `containerDimensions` — re-render at the new size.

```js
if (app.getHostContext()?.availableDisplayModes?.includes("fullscreen")) {
  expandBtn.hidden = false;
  expandBtn.onclick = () => app.requestDisplayMode({ mode: "fullscreen" });
}
```

---

## Host → Widget

### `app.ontoolresult = ({ content }) => {...}`

Fires when the tool handler's return value is piped to the widget. This is the primary data-in path.

```js
app.ontoolresult = ({ content }) => {
  const data = JSON.parse(content[0].text);
  renderUI(data);
};
```

**Set this BEFORE `await app.connect()`** — the result may arrive immediately after connection.

### `app.ontoolinput = ({ arguments }) => {...}`

Fires with the arguments Claude passed to the tool. Useful if the widget needs to know what was asked for (e.g., highlight the search term).

### `app.ontoolinputpartial = ({ arguments }) => {...}` / `app.ontoolcancelled = () => {...}`

`ontoolinputpartial` fires while Claude is still streaming arguments — use it to show a skeleton ("Preparing: <title>…") before the result lands. `ontoolcancelled` fires if the call is aborted; clear the skeleton.

### `app.getHostContext()` / `app.onhostcontextchanged = (ctx) => {...}`

Read and subscribe to host context. Call `getHostContext()` **after** `connect()`. Subscribe for live updates (user toggles dark mode, expands to fullscreen).

| `ctx.` field | Use |
|---|---|
| `theme` | `"light"` / `"dark"` — toggle a `.dark` class |
| `styles.variables` | Host CSS tokens — pass to `applyHostStyleVariables()` so colors/fonts match host chrome |
| `displayMode` / `availableDisplayModes` | Current mode and which `requestDisplayMode` targets are valid |
| `containerDimensions.{maxHeight,width}` | Size your render to this instead of hard-coded px |
| `deviceCapabilities.touch` | Switch hover-only affordances to tap (`pointerdown`) |
| `safeAreaInsets` | Padding for notches / composer overlay |

```js
const applyTheme = (t) =>
  document.documentElement.classList.toggle("dark", t === "dark");

app.onhostcontextchanged = (ctx) => applyTheme(ctx.theme);
await app.connect();
applyTheme(app.getHostContext()?.theme);
```

Keep colors in CSS custom props with a `:root.dark {}` override block and set `color-scheme: light | dark` so native form controls follow.

---

## Server → Widget (progress)

For long-running operations, emit progress notifications. The client sends a `progressToken` in the request's `_meta`; the server emits against it.

```typescript
// In the tool handler
async ({ query }, ctx) => {
  const token = ctx.mcpReq._meta?.progressToken;
  for (let i = 0; i < steps.length; i++) {
    if (token !== undefined) {
      await ctx.mcpReq.notify({
        method: "notifications/progress",
        params: { progressToken: token, progress: i, total: steps.length, message: steps[i].name },
      });
    }
    await steps[i].run();
  }
  return { content: [{ type: "text", text: "Complete" }] };
}
```

With ext-apps 2.x the handler's second argument is the SDK v2 context (`ServerContext`): progress goes through `ctx.mcpReq.notify` (v1's `extra.sendNotification`), the abort signal is `ctx.mcpReq.signal`, the request id `ctx.mcpReq.id`, and auth `ctx.http?.authInfo`.

---

## Lifecycle

1. Claude calls a tool with `_meta.ui.resourceUri` declared
2. Host fetches the resource (your HTML) and mounts a **fresh iframe** for this call
3. Widget script runs, sets handlers, calls `await app.connect()`
4. Host pipes the tool's return value → `ontoolresult` fires
5. Widget renders, user interacts
6. Widget calls `sendMessage` / `updateModelContext` / `callServerTool` as needed
7. Iframe persists in the transcript; **the next call to the same tool mounts another iframe** alongside it

There's no explicit "submit and close" — each instance is long-lived, but instances are not reused across calls.

### Supersession

Because earlier instances stay mounted, a click on a stale widget can `sendMessage` after a newer one has rendered. Let the server stamp each result and let the newest stamp win over a `BroadcastChannel`. Don't use the time the widget mounted: when a stored chat is reopened, Claude mounts widgets as they scroll into view, so an old one can mount last and would win.

```js
// Tool handler returns structuredContent: { ..., createdAt: Date.now(), seq: ++callSeq }
let superseded = false;
let mine;
const newer = (a, b) => a.createdAt - b.createdAt || a.seq - b.seq;
const bc = new BroadcastChannel("my-widget");
bc.onmessage = ({ data }) => {
  if (!mine) return;
  if (newer(data, mine) > 0) {
    superseded = true;
    document.body.classList.add("superseded"); // opacity:.45; pointer-events:none
  } else if (newer(data, mine) < 0) {
    bc.postMessage(mine); // tell an older copy that mounted late
  }
};
// call this from ontoolresult with result.structuredContent
function announce({ createdAt, seq }) {
  mine = { createdAt, seq };
  bc.postMessage(mine);
}

// Guard outbound calls:
function safeSend(msg) {
  if (!superseded) app.sendMessage(msg);
}
```

---

## Sandbox & CSP gotchas

The iframe runs under both an HTML `sandbox` attribute **and** a restrictive Content-Security-Policy. The practical effect is that almost nothing external is allowed — widgets should be self-contained.

| Symptom | Cause | Fix |
|---|---|---|
| Widget is a blank rectangle, nothing renders | CDN `import` of ext-apps blocked (transitive SDK fetches) | **Inline** the `ext-apps/app-with-deps` bundle — see `iframe-sandbox.md` |
| Widget renders but JS doesn't run | Inline event handlers blocked | Use `addEventListener` — never `onclick="..."` in HTML |
| `eval` / `new Function` errors | Script-src restriction | Don't use them; use JSON.parse for data |
| `fetch()` to your API fails | Cross-origin blocked | Route through `app.callServerTool()` instead |
| External CSS doesn't load | `style-src` restriction | Inline styles in a `<style>` tag |
| Fonts don't load | `font-src` restriction | Use system fonts (`font: 14px system-ui`) |
| External `<img src>` broken | CSP `img-src` + referrer hotlink blocking | Fetch server-side, inline as `data:` URL in the tool result payload |
| `window.open()` does nothing | Sandbox lacks `allow-popups` | Use `app.openLink({url})` |
| `<a target="_blank">` does nothing | Same | Intercept click → `preventDefault()` → `app.openLink` |
| Edited HTML doesn't appear in Desktop | Desktop caches UI resources | Fully quit (⌘Q) + relaunch, not just window-close |

When in doubt, open the **iframe's own** devtools console (not the main app's) — CSP violations log there. See `iframe-sandbox.md` for the bundle-inlining pattern.
