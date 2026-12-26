# Performance Optimization

Use when a performance requirement exists, something is measurably slow, or a
change is suspected of a regression. Not before: optimization without evidence
of a problem adds complexity that costs more than it returns. The evidence bar
itself is `verification-discipline` (`references/performance-evidence.md`);
game frame budgets are `game-production-quality`.

## Workflow

1. **Measure**: a baseline with real data.
2. **Identify**: the actual bottleneck, not the assumed one.
3. **Fix**: that one bottleneck, nothing else.
4. **Verify**: re-measure; keep or revert.
5. **Guard**: a budget or monitor so it cannot silently regress.

## Measurement checklist

- [ ] Workload, environment (hardware, runtime, network), dataset, warm or cold
      state, sample count and the metric are fixed before editing.
- [ ] Both kinds where the surface is user-facing: synthetic (reproducible,
      for CI and isolation) and field data (real users, to prove the fix
      helped).
- [ ] Latency reported as percentiles (p50/p95/p99), never an average alone.
- [ ] Run-to-run variance measured by repeating the baseline.
- [ ] Re-measured with the same command, conditions and budget as the baseline.
      Cold-cache baseline against a warm-cache result measures the cache.
- [ ] One change per measurement; changes that must ship together are first
      measured separately.
- [ ] Tests still green: correctness gates the metric.

Where to look first, by symptom: slow first page load (bundle size, server
time to first byte split into DNS, connect/TLS and server wait, render-blocking
CSS/JS); sluggish interaction (main-thread long tasks over 50 ms, re-render
volume, layout thrashing); slow after navigation (API waterfalls, client render
time, repeated fetches); one slow endpoint (queries and indexes); all endpoints
slow (connection pool, memory, CPU); intermittent (lock contention, GC pauses,
external dependencies). Memory growth: heap snapshots (leaked references,
unbounded caches). CPU spikes: a CPU profile (heavy synchronous work, regex
backtracking).

## Keep or revert

| Result vs baseline | Action |
|---|---|
| Beyond run-to-run variance, tests green | Keep; commit with before and after numbers |
| Within noise | Revert |
| Worse | Revert |
| Better, but a test went red or was changed to pass | Revert |

Neutral is a revert: kept code is maintained forever. Sunk effort is not a
reason to keep it. A "win" that skips required work (a validation, a
load-bearing `await`, caching data that must be fresh) is a regression.

Log every attempt, kept or reverted, in the PR description or a `PERF.md`
(idea, baseline to result, verdict, why) and read it before proposing the next
experiment, so a failed idea is not tried again.

## Backend bottlenecks

- **N+1 queries**: fetch the relation in the same query (join, include, batch
  load), not one query per row.
- **Unbounded fetching**: every list paginates with a limit and a stable order
  (include a unique ID tie-breaker beside timestamps so equal timestamps never
  repeat across one page and disappear from the next).
- **Indexes**: read the query plan before and after (`EXPLAIN ANALYZE` in
  PostgreSQL). A sequential scan where an index was expected, row estimates off
  by an order of magnitude (stale statistics: re-analyse before indexing), or a
  sort above the scan each need a different fix. Index the query shape:
  equality columns first, then range or sort; covering indexes for hot reads.
  A plain index will not help the dominant value of a low-selectivity column
  (a partial index serves the rare value), a leading wildcard (needs trigram or
  full text) or a function on the column (index the expression). Every index
  taxes every write; an index that did not change the plan is reverted; drop
  unused and duplicate ones.
- **Connection pool exhaustion**: every endpoint slows at once while the
  database shows mostly idle sessions. One pool per process,
  `instances x max` under the database connection ceiling, a connection
  timeout so exhaustion fails fast. Find what holds connections (long
  transactions, missing `await`, leaked clients) before resizing; with
  unbounded instance counts multiplex through a pooling proxy instead of a
  bigger pool.
- **Caching**: only what is expensive and read far more than written. Pick the
  layer (in-process, shared, CDN) deliberately. Checklist: the call was measured
  as expensive first; the key includes every input the response varies on
  (tenant, viewer, locale, permissions, flags; use `Cache-Control: private` for
  viewer-dependent API responses and `public` only for identical shared
  responses); one invalidation strategy (TTL,
  event or tag, versioned keys) with the staleness window written down; stampede
  protection on hot keys (coalesce concurrent misses, a lock, or
  serve-stale-while-revalidating); negative results cached with a shorter TTL,
  origin errors never cached; an eviction policy and memory ceiling; hit rate
  monitored; nothing cached whose staleness is a correctness bug (balances,
  permissions, inventory at checkout). Write-behind caches need a durability
  story for the flush window.
- **Requests**: no heavy synchronous work in handlers; bulk operations instead
  of loops of single calls; response compression; slow-query logging on.
- **Infrastructure**: static assets on a CDN, servers near users (or at the
  edge), a health-check endpoint for the load balancer, horizontal scaling only
  where measured load needs it.

## Web front-end

- Core Web Vitals "good": LCP at most 2.5 s, INP at most 200 ms, CLS at most
  0.1.
- Images: explicit `width` and `height`; the LCP image `fetchpriority="high"`
  and never lazy; modern formats and `srcset`/`sizes`; below the fold
  `loading="lazy"` and `decoding="async"`.
- JavaScript: route-level code splitting and lazy-loaded heavy features; no
  blocking script in `<head>`; break long tasks and yield to input; move heavy
  computation to a worker; defer non-urgent work out of event handlers; heavy
  third-party scripts async and audited. Memoize only what the profile shows is
  expensive; memoizing everything is its own cost.
- CSS: critical styles inlined or preloaded, the rest non-blocking, no runtime
  CSS-in-JS cost in production.
- Rendering: batch DOM reads before writes, animate `transform` and `opacity`,
  virtualize long lists, skip off-screen layout where supported, and keep pages
  back/forward-cache eligible (no `unload` handlers, no `no-store` on HTML).
- Server time to first byte over about 800 ms: split it into DNS, connection
  and server wait before choosing a fix.
- Fonts: a system stack first; otherwise few families and weights, WOFF2,
  self-hosted, `font-display: swap`, subsetted.
- Network: content-hashed static assets with long cache lifetimes, no needless
  redirects, preconnect to known origins.

## Guard

Guard the metric the user feels, the one that justified the fix: a synthetic
budget in CI (repeat or use a median so noise does not make it flaky) plus a
field alert on a meaningful p75 movement. Typical web budgets: initial
JavaScript under 200 KB gzipped, CSS under 50 KB, API p95 under 200 ms. When a
guard fires, take a fresh baseline before the next fix.

## Done when

- [ ] Before and after numbers exist, measured the same way, and the delta
      exceeds run-to-run variance.
- [ ] Non-improving changes were reverted and every attempt is logged.
- [ ] The named bottleneck is the one addressed; tests pass unchanged.
- [ ] New indexes have before/after plans; new caches state their key and
      staleness.
- [ ] The user-facing metric has a budget or monitor that would catch a
      regression.

Adapted from addyosmani/agent-skills `performance-optimization` (MIT).
