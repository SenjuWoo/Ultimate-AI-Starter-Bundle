# Connector-directory submission checklist

Pre-flight before submitting a remote MCP app to the Claude connector
directory. Auth, annotations, tool names, the read/write split and screenshots are
checked at review; the layout and theming rows are Claude's design guidelines.
The live list: https://claude.com/docs/connectors/building/review-criteria.

| Area | Requirement |
|---|---|
| **Auth** | OAuth (CIMD or DCR) or **`none`** (authless). A static request-header credential (`static_headers`) works for custom connectors only and blocks listing. Authless is valid for public-data servers — the server holds any upstream API keys. |
| **Tool annotations** | Every tool sets `annotations.title` plus the relevant hints: `readOnlyHint: true` for fetch/search tools, `destructiveHint` / `idempotentHint` for writes, `openWorldHint: true` if the tool reaches an external system. |
| **Tool names** | ≤ 64 characters, snake/kebab case. |
| **Read/write split** | No tool does both. A tool that takes free-form paths, queries or bodies names the target API or links its docs in the description. |
| **Widget layout** | Inline height follows the content, no nested scroll containers, at most two actions on a card, 44pt minimum touch targets, WCAG-AA contrast in both themes. |
| **Theming** | `html, body { background: transparent }`, `<meta name="color-scheme" content="light dark">`, adopt host CSS tokens via `applyHostStyleVariables`. |
| **External links** | Use `app.openLink`. Declare each origin (e.g. `https://api.example.com`) in the connector's *Allowed link URIs* so the link skips the confirm modal. |
| **Helper tools** | Widget-only tools (geometry/image fetchers) carry `_meta.ui.visibility: ["app"]` so they don't appear in Claude's tool list. |
| **Screenshots** | 3–5 PNGs, ≥ 1000px wide, cropped to the app response only — no prompt text in frame. |

See `abuse-protection.md` for rate-limit and IP-tiering guidance once the
authless endpoint is public.
