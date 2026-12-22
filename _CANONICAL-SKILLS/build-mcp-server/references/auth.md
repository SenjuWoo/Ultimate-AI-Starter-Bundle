# Auth for MCP Servers

Auth is the reason most people end up needing a **remote** server even when a local one would be simpler. OAuth redirects, token storage, and refresh all work cleanly when there's a real hosted endpoint to redirect back to.

## Claude-specific authentication

Claude's MCP client supports a specific set of auth types — not every spec-compliant flow works. Full reference: https://claude.com/docs/connectors/building/authentication

| Type | Notes |
|---|---|
| `oauth_dcr` | Supported. For high-volume directory entries, prefer CIMD or Anthropic-held creds — DCR registers a new client on every fresh connection. |
| `oauth_cimd` | Supported, recommended over DCR for directory entries. |
| `oauth_anthropic_creds` | Partner provides `client_id`/`client_secret` to Anthropic (entered in the developer portal); user-consent-gated. |
| `custom_connection` | User supplies URL/creds at connect time (Snowflake-style). Contact Anthropic's MCP review team (address in the MCP connector docs). |
| `static_headers` | Fixed API key or bearer token sent in a request header; whoever adds the custom connector enters it once. Custom connectors only — a directory listing needs OAuth or `none`. |
| `none` | Authless. |

**Not supported:** pure machine-to-machine `client_credentials` grant without user consent.

**Callback URLs:** hosted Claude apps (claude.ai, Desktop, mobile, Cowork) use `https://claude.ai/api/mcp/auth_callback`; Claude Code uses a loopback redirect on an ephemeral port, so accept `http://localhost/callback` and `http://127.0.0.1/callback` with the port ignored.

---

## The three tiers

### Tier 1: No auth / static API key

Server reads a key from env. User provides it once at setup. Done.

```typescript
const apiKey = process.env.UPSTREAM_API_KEY;
if (!apiKey) throw new Error("UPSTREAM_API_KEY not set");
```

Works for local stdio, MCPB, and remote servers alike. If this is all you need, stop here.

### Tier 2: OAuth 2.0 via CIMD (SHOULD per spec 2026-07-28)

**Client ID Metadata Document.** The MCP host publishes its client metadata at an HTTPS URL and uses that URL *as* its `client_id`. Your authorization server fetches the document, validates it, and proceeds with the auth-code flow. No registration endpoint, no stored client records.

CIMD is the SHOULD registration path in spec 2026-07-28 (it already was in 2025-11-25). Advertise support via `client_id_metadata_document_supported: true` in your OAuth AS metadata. Claude picks CIMD only when that flag is set **and** `token_endpoint_auth_methods_supported` includes `"none"`; otherwise it falls back to DCR.

**Server responsibilities:**

1. Serve OAuth Authorization Server Metadata (RFC 8414) at `/.well-known/oauth-authorization-server` with `client_id_metadata_document_supported: true` and `"none"` in `token_endpoint_auth_methods_supported`
2. Serve an MCP-protected-resource metadata document pointing at (1)
3. At authorize time: fetch `client_id` as an HTTPS URL, validate the returned client metadata, proceed
4. Validate bearer tokens on incoming `/mcp` requests

```
┌─────────┐  client_id=https://...  ┌──────────────┐   upstream OAuth   ┌──────────┐
│ MCP host│ ──────────────────────> │ Your MCP srv │ ─────────────────> │ Upstream │
└─────────┘ <─── bearer token ───── └──────────────┘ <── access token ──└──────────┘
```

### Tier 3: OAuth 2.0 via Dynamic Client Registration (DCR)

**Backward-compat fallback** — Deprecated in spec 2026-07-28 (it was MAY in 2025-11-25); kept for authorization servers that don't support CIMD. The host discovers your `registration_endpoint`, POSTs its metadata to register itself as a client, gets back a `client_id`, then runs the auth-code flow.

Implement DCR if you need to support hosts that haven't moved to CIMD yet. Same server responsibilities as CIMD, but instead of fetching the `client_id` URL you run a registration endpoint that stores client records.

**Client priority order:** pre-registered → CIMD (if AS advertises `client_id_metadata_document_supported`) → DCR (if AS has `registration_endpoint`) → prompt user.

---

## Hosting providers with built-in DCR/CIMD support

Several MCP-focused hosting providers handle the OAuth plumbing for you — you implement tool logic, they run the authorization server. Check their docs for current capabilities. If the user doesn't have strong hosting preferences, this is usually the fastest path to a working OAuth-protected server.

---

## Local servers and OAuth

Local stdio servers **can** do OAuth (open a browser, catch the redirect on a localhost port, stash the token in the OS keychain). It's fragile:

- Breaks in headless/remote environments
- Every user re-does the dance
- No central token refresh or revocation

If OAuth is required, lean hard toward remote HTTP. If you *must* ship local + OAuth, the SDK's client package (`@modelcontextprotocol/client` in v2) carries the OAuth helpers, and MCPB is the right packaging so at least the runtime is predictable.

---

## Token storage

| Deployment | Store tokens in |
|---|---|
| Remote, stateless | Nowhere — host sends bearer each request |
| Remote, stateful | Store keyed by the token's user/subject (Redis, etc.). Spec 2026-07-28 has no MCP sessions; only 2025-era sessionful servers can key by `Mcp-Session-Id`. |
| MCPB / local | OS keychain (`@napi-rs/keyring` on Node, `keyring` on Python; `keytar` is archived). **Never plaintext on disk.** |

---

## Token audience validation (spec MUST)

Validating "is this a valid bearer token" isn't enough. The spec requires validating "was this token minted *for this server*" — RFC 8707 audience. A token issued for `api.other-service.com` must be rejected even if the signature checks out.

**Token passthrough is explicitly forbidden.** Don't accept a token, then forward it upstream. If your server needs to call another service, exchange the token or use its own credentials.

---

## SDK helpers — don't hand-roll

SDK v2 covers the resource-server half (your MCP server verifies tokens; it never issues them):
- `requireBearerAuth({ verifier, requiredScopes, resourceMetadataUrl, expectedResource })` — `@modelcontextprotocol/express` middleware; the same gate for fetch runtimes is exported by `@modelcontextprotocol/server`. Answers `401 invalid_token` / `403 insufficient_scope` with the `WWW-Authenticate` challenge.
- `mcpAuthMetadataRouter({ oauthMetadata, resourceServerUrl })` (`@modelcontextprotocol/express`) or `oauthMetadataResponse` (`@modelcontextprotocol/server`) — serves the RFC 9728 protected-resource metadata the challenge points at.
- `scopeChallenge` / `requireScopes` on a tool, resource or prompt registration — per-operation step-up.

The v1 authorization-server helpers (`mcpAuthRouter`, `ProxyOAuthServerProvider`) are frozen in the deprecated `@modelcontextprotocol/server-legacy/auth`; use a dedicated identity provider for new servers. If you're wiring auth from scratch, check these first.
