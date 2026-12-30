# Security Hardening

Use when building or reviewing anything that accepts untrusted input,
authenticates users, stores sensitive or personal data, fetches URLs, calls an
LLM, uploads files, or adds dependencies. Trust-boundary mechanics live in
`security-boundaries.md`, secrets in `secret-hygiene.md`, third-party bytes in
`supply-chain-verification.md`; this file is the application-level threat model
and control set.

## Threat model first (five minutes)

1. **Map trust boundaries**: requests, form fields, uploads, webhooks,
   third-party APIs, queues, **LLM output**, and local values another process
   wrote (its command line or environment, filenames on a shared volume, paths
   in a job payload). Trust follows who wrote a value, not which channel
   delivered it.
2. **Name the assets**: credentials, personal data, payment data, admin actions,
   money movement.
3. **Run STRIDE per boundary**: Spoofing (authentication, signatures),
   Tampering (integrity checks, parameterized queries, TLS), Repudiation (audit
   log of security events), Information disclosure (encryption, field
   allowlists, generic errors), Denial of service (rate limits, size caps,
   timeouts), Elevation of privilege (authorization checks, least privilege).
4. **Write abuse cases beside use cases** ("how would I misuse this?") and make
   the first one a test.

A feature whose trust boundaries cannot be named is not ready to secure.

## Always / ask first / never

- **Always**: validate external input at the boundary; parameterize every
  query; encode output through framework auto-escaping; TLS for external
  traffic; hash passwords with bcrypt (cost 12 or more), scrypt or argon2;
  security headers; `httpOnly`, `secure`, `sameSite` session cookies; run the
  package manager's native audit against the committed lockfile before release.
- **Ask the user first**: new or changed authentication flows, new categories of
  sensitive data, new external integrations, CORS changes, upload handlers,
  rate-limit changes, elevated roles.
- **Never**: commit secrets; log passwords, tokens or full card numbers; treat
  client-side validation as a boundary; disable security headers for
  convenience; pass user data to `eval` or `innerHTML`; keep auth tokens in
  script-readable storage; expose stack traces or internals to users.

## Controls

- **Injection, XSS, access control.** No SQL, NoSQL or shell built from input
  strings. Raw HTML only after an allowlist sanitizer. Check authorization on
  every request: the caller must own or be permitted on this specific resource
  (prevents IDOR), not merely be logged in.
- **Sessions.** Secret from the environment; cookies `httpOnly`, `secure`,
  `sameSite` `lax` or `strict` (`none` sends them cross-site), bounded max age.
  Reset tokens time-limited (an hour or less) and single-use. JWTs validated
  for signature, expiry and issuer. API keys scoped to the minimum. Optional
  hardening: lockout with notification after repeated failures, MFA for
  sensitive operations.
- **Headers, CORS, responses.** CSP from `default-src 'self'`, tightened, never
  loosened; HSTS, `nosniff`, frame denial, a strict referrer policy. CORS from
  an explicit origin list in config, never `*` with credentials. Strip
  sensitive fields (password hashes, reset tokens) before responding; error
  bodies are generic, detail goes to server logs.
- **Validation and uploads.** Schema at the boundary: allowlisted shape,
  lengths, ranges, enums, formats; reject with structured details; downstream
  code uses only the parsed value. Validate redirect targets (open redirect).
  Uploads: size cap, type detected from the content (magic bytes) and allowlisted;
  the extension and the client's `Content-Type` prove nothing. Store and serve
  as the detected type, with `X-Content-Type-Options: nosniff`.
- **Server-side fetches (SSRF).** For any user-influenced URL (webhooks,
  import-from-URL, previews): allowlist scheme and host, resolve all DNS records
  and reject any private, loopback, link-local (cloud metadata) or unique-local
  address for IPv4 and IPv6, forbid redirects. DNS rebinding still slips
  between check and connect: for high-risk surfaces connect to the pinned
  resolved IP or put a filtering proxy in front.
- **Destructive operations on derived paths.** Before delete, move or overwrite,
  require all three: the symlink-resolved target is under an allowlisted root
  (resolve the allowed roots with `realpath` too, or a symlinked root such as
  `/var` or `/tmp` fails containment against a resolved target);
  it is at least one level below that root; ownership evidence was read before
  the operation. On refusal log the target and stop; never fall back to a
  broader default. Limits: an in-tree marker is self-attestation unless the
  expected owner comes from authenticated state and the marker is
  integrity-protected; resolving then acting on a name races an attacker who
  can swap an ancestor, so hold a descriptor with no-follow, beneath-root
  semantics where that is possible.
- **Rate limiting.** General limit on the API, strict on auth (about 10 attempts
  per 15 minutes). In-memory counters become `max x instances` behind a load
  balancer and reset on serverless; back the limiter with a shared store.
- **Dependencies.** One authoritative lockfile per install root (stop on
  competing lockfiles or a manager mismatch with CI); block dependency install
  scripts before first execution and approve only reviewed ones through the
  pinned manager's native policy; triage critical and high audit findings by
  reachability (runtime, build, test, deploy) and fix availability; never apply
  forced remediation (for example `npm audit fix --force`) automatically; record
  every deferral with a reason and review date. Audits only match known
  advisories: review new packages and lockfile diffs for ownership,
  maintenance, release age, provenance and typosquats, and verify registry
  signatures where the manager supports it.
- **Personal data.** Classify fields as you add them (non-personal, personal,
  sensitive); collect only against a stated purpose; set retention and a
  working deletion path that reaches backups, caches, indexes and analytics
  copies; support the export, correction and deletion rights the jurisdiction
  requires; consent gates collection and third-party sharing (an analytics,
  advertising or LLM vendor is a recipient and needs a processing agreement);
  keep personal data out of telemetry; encrypt it at rest where regulation
  requires, and encrypt backups.
- **LLM features.** Model output is untrusted input: never into `eval`, SQL, a
  shell, `innerHTML` or a path; parse, validate against a schema, then encode.
  Assume prompt injection from any text in context; enforce permissions in
  code, not in the system prompt. Keep secrets, other tenants' data and the full
  system prompt out of context. Scope tool permissions, validate every tool
  argument, confirm destructive actions. Cap tokens, request rate and recursion
  depth. Partition retrieval indexes per tenant and validate documents before
  indexing.

## Red flags

Input reaching a query, shell or HTML unencoded; a destructive path guarded
only by a shape check; endpoints without authorization; wildcard CORS; no rate
limit on auth or an in-memory limiter behind several instances; stack traces
in responses; competing lockfiles or blanket-approved install scripts; URL
fetches without an allowlist; model output in a query, the DOM or a shell;
personal data with no purpose, retention or deletion path; "delete my account"
that only flips a flag.

## Done when

- [ ] Trust boundaries, assets and abuse cases are written down.
- [ ] No unmitigated reachable critical or high audit finding; one lockfile;
      dependency scripts reviewed.
- [ ] No secrets in source or history (`secret-hygiene.md`).
- [ ] Input validated at every boundary; authorization on every protected
      resource; generic errors.
- [ ] Security headers present in a real response; CORS allowlisted.
- [ ] Auth rate limit active on a shared store where several instances serve.
- [ ] Server-side fetches and destructive paths pass their checks.
- [ ] LLM output validated and encoded; tool permissions scoped.
- [ ] Personal data classified, minimized, retained for a set period; export
      and deletion work end to end.

Adapted from addyosmani/agent-skills `security-and-hardening` (MIT).
