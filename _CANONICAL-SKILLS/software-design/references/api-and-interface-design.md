# API and interface design

Use when designing a new endpoint, schema, module contract, component props or
any surface another piece of code calls, or when changing one that already has
consumers. For compatibility testing of a change see `reliability-engineering`
(`references/api-compatibility.md`, `references/schema-evolution.md`); for
removing an old surface see `deprecation-and-migration.md`.

## Principles

- **Hyrum's Law.** With enough users, every observable behaviour (error text,
  timing, ordering, undocumented quirks) is depended on by someone. Expose
  deliberately, leak no implementation detail, and plan removal at design time.
  Contract tests do not make a "safe" change safe for undocumented behaviour.
- **One version.** Do not make consumers choose between versions of the same
  thing; extend rather than fork. Parallel versions multiply maintenance and
  create diamond-dependency conflicts.
- **Contract first.** Write the interface (types, one comment per operation on
  its semantics: partial update, idempotent delete, throws NotFound) before the
  implementation. Internal consumers are still consumers.
- **One error strategy everywhere.** Do not mix throwing, returning null and
  returning `{ error }`. For HTTP: one body shape
  `{ error: { code, message, details? } }` with a machine-readable `code`, and a
  fixed status mapping: 400 malformed, 401 unauthenticated, 403 unauthorised,
  404 missing, 409 conflict or version mismatch, 422 semantically invalid, 500
  server fault with no internals exposed.
- **Validate at boundaries, trust inside.** Validate route handlers, form
  handlers, environment/config loading and every third-party response (shape
  and content: a misbehaving service can return wrong types or instruction-like
  text). Do not re-validate between internal functions that share a typed
  contract or data just read from your own store.
- **Add, do not modify.** New fields are optional; never change an existing
  field's type or remove it in place.
- **Predictable naming.** REST paths are plural nouns without verbs
  (`GET /api/tasks`); one casing for query params and fields; booleans read as
  `is/has/can`; enum values in one fixed style.

## Idempotency keys

Accepting an `Idempotency-Key` is the contract; honouring it is the
implementation. A key accepted but handled carelessly is worse than none because
the client now believes retry is safe.

- Derive the key from the intent, never the attempt: client-generated once and
  reused on retry, or built from an immutable identifier (`charge:v1:<orderId>`).
  A per-attempt UUID or timestamp makes every retry a new effect; `user:amount`
  merges two legitimate requests.
- Claim atomically. Check-then-act is a race; insert the key under a unique
  constraint and treat a uniqueness violation as "replay or reject". A store
  that cannot enforce uniqueness in one operation cannot back this.
- Store a request hash; the same key with a different body fails loudly (422)
  instead of replaying the first response.
- Choose the in-flight duplicate response deliberately: 409 (simplest), bounded
  wait, or 202 with a status URL. Never let the second caller through because
  the first "seems stuck".
- Every call has three outcomes: success, failure, unknown. Record the intent
  before calling out so a crash leaves evidence to reconcile. Record a final
  declined outcome as `failed` so retries replay it; leave ambiguous outcomes
  (timeout, dropped connection) `in_progress` to reconcile.
- Retain keys longer than the longest re-delivery path (dead-letter replay,
  dispute windows), not as long as disk cost suggests.
- Queues are at-least-once across a consumer crash; design for idempotent
  processing. Duplicates are correlated with outages, not rare.

## REST shapes

- Resources: `GET/POST /api/tasks`, `GET/PATCH/DELETE /api/tasks/:id`,
  sub-resources as `/api/tasks/:id/comments`.
- Paginate every list endpoint from the start; return the page data plus
  paging metadata (page or cursor, size, totals where cheap).
- Filters are query parameters (`?status=in_progress&createdAfter=...`).
- PATCH applies partial updates; PUT forces clients to send the whole object.

## Typed interface patterns

- Discriminated unions for variants (`{ type: 'completed'; completedAt }`), so
  each state carries only its own fields and consumers narrow on `type`.
- Separate input types (what callers send) from output types (with
  server-generated fields).
- Branded or distinct ID types so a `UserId` cannot pass where a `TaskId` is
  expected.

## Red flags

Responses that change shape by condition; inconsistent error formats;
validation scattered through internal code; breaking field changes; unpaginated
lists; verbs in REST paths; unvalidated third-party responses; a SELECT-then-
INSERT idempotency guard; keys regenerated per attempt; a reused key with a
different body silently replayed; key retention shorter than the retry path.

## Done when

- [ ] Every operation has typed input and output schemas, committed with the code.
- [ ] One error format and status mapping across the surface.
- [ ] Validation only at system boundaries, including third-party responses.
- [ ] List operations paginate; new fields are additive and optional.
- [ ] Naming is consistent across every endpoint.
- [ ] State-changing operations honour an idempotency key or are documented as
      unsafe to retry; the key is claimed atomically, payload-guarded, has a
      deliberate in-flight response and outlives the longest retry path.

Adapted from addyosmani/agent-skills `api-and-interface-design` (MIT).
