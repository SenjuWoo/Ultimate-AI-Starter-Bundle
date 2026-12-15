# Observability Instrumentation

Use when building a feature, service, endpoint, background job or integration
that runs in production, when reviewing a change that adds I/O, retries, queues
or cross-service calls, when setting up alerts, or after an incident that took
too long to diagnose. This is instrumenting a product so it can be operated.
Debugging a failure happening now, and the toggleable debug log every tool you
write should carry, are `observability-first/GUIDE.md`; profiling measured
slowness is `performance-optimization.md`.

## 1. Questions before signals

Write two to four questions on-call will ask about this feature ("what share of
payments succeed on the first attempt?", "why do permanent failures happen?",
"is the provider slower than usual?"). Every signal added must answer one.
No questions yet means not ready to instrument.

| Signal | Answers | Cost |
|---|---|---|
| Structured log | why, for this case | per event, grows with traffic |
| Metric | that something is wrong, how often, how fast | fixed per series |
| Trace | where the time went across hops | per request, usually sampled |

## 2. Structured logs

- One JSON object per event with a stable event name and machine-readable
  fields; never interpolated prose.
- Levels mean one thing each: `error` an invariant broke and someone may act;
  `warn` degraded but handled (retry succeeded, fallback used); `info` a
  significant business event; `debug` off in production by default.
- A correlation ID generated or accepted at the boundary on every line, span and
  outbound call, carried across HTTP headers and queue metadata.
- When several entry points (scheduler, replay endpoint, manual CLI run) feed
  one log, stamp an entry-point field where the run starts and propagate it with
  the correlation ID; never infer it downstream.
- Allowlist fields. No secrets, tokens, passwords, full request or response
  bodies, auth headers or unredacted personal data (`secret-hygiene.md`).
  External calls log endpoint, status, latency, attempt and sanitized IDs.

## 3. Metrics

- **RED** for every endpoint and external dependency: rate, errors, duration.
  **USE** for every resource (queues, pools, hosts): utilization, saturation,
  errors. Queue depth and processing time for every worker.
- Latency as a histogram with p50/p95/p99 queryable; an average hides the tail.
- Cardinality is the failure mode: each label combination is a series. Labels
  come from small fixed sets (route template, status class `5xx`, provider).
  Never user or tenant IDs, emails, request IDs, raw URLs or error text; those
  belong in logs and traces.

## 4. Traces

- OpenTelemetry (or the platform's equivalent) initialized at startup before
  other imports, with auto-instrumentation for HTTP, RPC and database clients.
- Propagate context on every outbound call (W3C `traceparent`) and extract it
  on every inbound one, including queue messages, or the trace breaks at the gap.
- Manual spans only around meaningful units of work, with the attributes on-call
  filters by; no secrets or personal data as attributes.
- Low head-sampling rate by default; keep all errors when tail sampling exists.

## 5. Alerts and runbooks

- Page on symptoms users feel (error rate over 1% for 5 minutes, p99 latency,
  queue age); causes (CPU, disk, a restart) go on dashboards.
- Every alert is actionable ("it self-heals" means delete it), links a runbook,
  and has a threshold and duration justified by an SLO or history.
- Two severities only: page (users hurt, act now) and ticket (degradation, act
  this week).
- Runbook in `docs/runbooks/` named after the alert; minimum three lines: what
  it means, the first check to run, who to escalate to. Expand only where the
  first check cannot decide; update it when closing every incident it served.
- Dashboards answer the on-call questions: error rate, p99, traffic, saturation
  and per-dependency health, default range of hours not weeks.

## 6. Verify the telemetry

Instrumentation is code and can be wrong. Before calling it done: force an
error in staging and find it by correlation ID with structured fields intact;
send test traffic and see the series with expected labels and sane values;
follow one request end to end without broken spans; fire each new alert once
(temporarily lowered threshold) and confirm channel and runbook link; diagnose
one induced failure from telemetry alone without reading the source.

## Red flags

A change with retries, queues or external calls and no new telemetry;
interpolated log strings; lines with no correlation ID; one stream fed by
several entry points with nothing naming which; unbounded metric labels;
averages without percentiles; alerts acknowledged daily without action; cause
alerts paging while user-facing error rate is unwatched; secrets or bodies in
logs; "works on my machine" as the only production evidence.

## Pre-launch gate

- [ ] On-call questions written; each signal maps to one.
- [ ] Structured logs flowing, correlation and entry-point fields present,
      output spot-checked for secrets.
- [ ] RED metrics for every new endpoint and dependency, bounded labels,
      histogram latency.
- [ ] One request traceable across every service it touches.
- [ ] At least one symptom alert with a runbook, test-fired; on-call knows where
      runbooks live.
- [ ] An induced failure was located from telemetry alone.

Adapted from addyosmani/agent-skills `observability-and-instrumentation` (MIT).
