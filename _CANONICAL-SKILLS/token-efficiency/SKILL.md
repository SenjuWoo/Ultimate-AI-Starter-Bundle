---
name: token-efficiency
description: "Token & CI efficiency: Wait-External.ps1, prompt caching, skill/MCP scoping, and CodeBurn cost analytics."
---

# Token efficiency

Reduce repetition, not verification. Context size, cached input, output and
reasoning usage are different measurements; fewer bytes are not proof of a
lower bill or unchanged answer quality.

## Where usage actually goes

Claude Code, measured per request (2026-12-02, 30 days, 18k requests; run
`python TOOLS/claude_context_audit.py` for your own): cache re-reads were 68%
of load, cache writes 17%, output 12%, advisor calls 3.5%. Every request
re-reads the whole context, so the levers are, in order:

- **Context size.** With `autoCompactWindow` at 750000 the median main
  request carried 287k tokens and 40% of re-read tokens sat above 400k.
  Claude Code's `auto` window compacts near 367k; keep it, or set lower. The
  doctor warns on a window above 400k.
- **Fixed baseline.** A fresh main session starts near 100k tokens (app tool
  schemas, skill listing, CLAUDE.md, MCP names, hooks) before the first word.
  A subagent that omits `tools` inherits every app tool: implementer and
  worker started at ~75k. The bundle's builders carry `disallowedTools` for
  the app UI tools; `/context` shows the live split.
- **Request count.** Each tool call is one more full re-read: batch
  independent calls in one message, read by range, keep logs in a runner.
- **Advisor calls** send the whole conversation uncached (~200k tokens each);
  call it at a real decision point.
- **Images** stay until the next compaction and are re-read every request:
  crop or zoom to the region that answers, or one contact sheet. Never
  downscale a screenshot until text or UI detail blurs (computer-use and
  browser screenshots stay at `scale` 1 when detail matters): a misread
  costs a retake and a wrong answer, more than the pixels saved.

Earlier cross-app sample from one heavy user's local logs (2026-10-10, ~1,100 sessions across
Codex, Claude Code, Hermes and Grok). Run `python TOOLS/usage_report.py` for
your own numbers before changing anything.

- Requests can include substantial prior context. In one historical Codex log
  sample, cumulative input divided by tool-call count was ~124k; this is not a
  measured median request size or an uncached charge. Stable instructions,
  skill indexes, MCP schemas and large outputs can affect subsequent requests;
  caching, deferred loading and compaction determine their actual cost.
  Keep those small; end a phase by updating STATE.md and continue in a fresh
  session instead of one marathon thread.
- Codex approval reviews were ~23% of Codex usage: each escalated command
  started a reviewer that re-read the transcript. Fewer escalations mean fewer
  reviews: work inside the writable roots, batch commands, and let the user
  decide whether to widen `sandbox_workspace_write.writable_roots` for folders
  they always work in. Never change sandbox or approval settings yourself.
- Forked subagents were ~12%: a fork re-reads the parent history. Spawn only for
  independent work and give each a narrow written brief.
- 71 sessions were resumptions after a usage limit. A current STATE.md makes a
  resume a short read instead of a re-investigation (`state-resumption`).

## Wait once, report meaningful changes

Use the host's background/notification mechanism for long builds and CI.
Polling the model repeatedly costs inference even when nothing changes.
Time spent waiting in a process does not itself generate model tokens, though
tool notifications, hosted execution and later model calls may have costs.

For GitHub releases, record the exact pushed SHA, discover its required runs,
and wait with `TOOLS/Wait-External.ps1 -GitHubRun auto -Repo OWNER/REPO -Sha FULL_SHA`.
It reports the explicit verdict for that SHA with bounded polling and failure
tails; `release-checklist` (`references/ci-convergence/GUIDE.md`) owns the truth table. Verify every required check
succeeded on that SHA before publishing.
Never use fixed `sleep` intervals (for example `sleep 300`) to check CI: they
block the session and queue the user's messages behind them. Let
`Wait-External.ps1` poll dynamically (2 seconds, backing off to 30) or run it in
the background; the waiter already reports pass and fail, not only failure.
No runs, failed/cancelled runs, or a different SHA are not success.
Respect the host's wait limits and keep the user informed without busy polling.

Remote CI is the last check, not the test loop: reproduce a failure with the
same command locally, fix it, rerun it locally, then push once. A long build,
test or verify log is read by a script or a cheap runner agent that returns the
verdict and the failing lines; the main session never pages through it, because
every later request re-reads whatever it pulled in.

## Cache evidence, not assumptions

Cache rules and prices depend on the provider, model and billing plan. Do not
apply one API's rates to another API or a subscription quota. For example,
Anthropic's standard API cache writes are 1.25x base input for five minutes
or 2x for one hour, and reads 0.1x or less depending on the model; verify
current applicable pricing first.
Output is not made free by caching an input prefix.

Keep durable instructions/tool definitions stable and put changing task state
later where the host permits. Prefix changes can reduce cache reuse, but the
exact matching, minimum lengths and invalidation rules are host-dependent.
Use actual usage fields (for example Anthropic `cache_read_input_tokens`) or
provider telemetry before claiming a cache hit or saving. Never schedule
requests just to keep an otherwise unused cache warm.

**Keep an ongoing task warm.** While work will resume (a build, CI, a render,
an agent you wait on), check back in intervals shorter than the cache TTL so
the next turn reads the prefix (0.1x) instead of re-writing it (1.25x for 5
min, 2x for 1 h): about 12-20x cheaper per resumed turn. Claude Code: the main
chat on a subscription gets 1 h; API keys, subagents and compaction get 5 min
(`promptCacheTtl` / `CLAUDE_CODE_PROMPT_CACHE_TTL`); `/usage` shows the hit
share and a likely miss cause. Each model has its own cache: switching model,
fast mode, an `opusplan` plan toggle or a skill with a different `model:`
mid-task starts cold (effort changes keep it on Fable 5.1+ and the 5.5 models; bundle policy still forbids mid-task switching).
Prefer `/rewind` over `/compact` to abandon a path: it lands on an already
cached prefix. Compact at a natural break while warm, never after the TTL.

**Other measured levers (Claude Code docs, 2026-12):** MCP tool search is on
by default (only names load; Anthropic measured ~77k -> ~8.7k tokens of tool
definitions), and a CLI beats an MCP server for the same job. Hook stdout is
capped at 10,000 characters and stays in context until compaction: print a
verdict and the failing lines, never a log. MCP results default to a 25k-token
cap (`MAX_MCP_OUTPUT_TOKENS`), Bash readback to 30k characters. A skill body
re-injected after compaction keeps only its first ~5k tokens, so rules go at
the top. Idle sessions still spend on `/loop`, goal check-ins and background
check-ins: stop what you started.

## Never run the same long check twice

- A check that passed on the identical tree is reused: `python TOOLS/verify_cache.py
  run -- <command>` (key = tree + command; `--key` adds tool versions or ignored
  inputs; `--fresh` forces). Gates with their own reuse use it (`release_gate.py
  --reuse`).
- A slow sub-check inside a doctor or gate (an owner forge's own doctor, a model
  load, a network probe) is cached on a hash of its real inputs with a max age,
  as the bundle doctor does for the reverse-this doctor (342 s -> 40 s).
- Long runs go to the background with output to a log file; read only the
  verdict and failing lines, and do only independent work meanwhile. Never edit
  files the run reads; an edit mid-run restarts the run.
- Self-improvement: a measured saving (tokens, context, usage, time) in something
  you do not own goes to its owner as a lesson with before/after numbers. When a
  check, install or test step costs over a minute and
  you meet it twice, time it, find the slow part, and fix it (cache, scope, run
  once) if you own it, or drop a lesson with the timing to its owner
  (`lesson.py drop`). Record the measured number in STATE Known good.

## Load relevant capabilities

- Keep skill names/descriptions compact; load bodies only when relevant.
- Domain families that matter for one kind of work list by name only in Claude
  (`skillOverrides: name-only`) and are disabled in Hermes profiles that are not
  theirs; `python TOOLS/skill_scope.py` reports the listing size, `--fix`
  applies `BUNDLED-TOOLS/SKILL-SCOPE.json`, `--undo` turns it off. A name-only
  skill is still callable by name: when a task matches one, load it.
- Prefer a sufficient native tool or CLI already available. A dormant CLI adds
  no MCP schema; its instructions, commands and output still consume context.
- Scope optional MCP servers. Claude Code supports deferred Tool Search;
  Codex and Hermes support native tool filters. Respect user-owned servers.
- Advertised schema bytes/4 is only a rough size estimate, not loaded, cached
  or billed tokens. Measure the current provider rather than quoting old totals.
- Do not change models, auxiliary routing or providers merely to save tokens
  without the user's requested quality and configuration constraints.
- Do not route the main model through `openrouter/free`. That router picks a
  free model at random, so model/cache reuse is not predictable. A $0 OpenRouter
  account is 50 requests/day and 20/minute. Cloudflare's free pool is
  10,000 neurons/day and is not a token allowance. Confirmed daily quota
  exhaustion is not a retry fan-out. A 429 can also mean temporary rate limits
  or capacity: inspect the error/reset metadata and honor `Retry-After` with
  bounded backoff. Do not silently switch models or paid routes. Checked 2026-10-07.

Free-route sources:
[OpenRouter limits](https://openrouter.ai/docs/api-reference/limits),
[free router](https://openrouter.ai/openrouter/free),
[Cloudflare pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/),
[Cloudflare error codes](https://developers.cloudflare.com/workers-ai/platform/errors/).

## Batch and bound output

Batch independent reads, reuse evidence already in context, and request only
the fields/lines needed. A workspace map (`WORKSPACE.md`, see
`workspace-organization`) replaces re-exploration: read the map, then update
the row you changed. Check exit codes and truncation. Do not rerun a passing
gate unless its inputs or environment changed. Prefer targeted searches to
dumping entire trees, histories or configuration files.

RTK is lossy and command/version dependent, not a universal 97% saving.
This pack's narrow safe hook covers standalone human-facing status/tests;
exact diffs, search, reads, structured output and pipelines stay raw.
Read [the measured policy](references/shell-output-compression.md) before
changing rewrites. Preserve failures, exit status and access to full output.

Sources checked 2026-09-13:
[Anthropic cache rules](https://platform.claude.com/docs/en/build-with-claude/prompt-caching),
[Claude Code caching](https://code.claude.com/docs/en/prompt-caching).

## Deeper references

| When | Read |
|---|---|
| Work is expensive, long-context, retry-prone, irreversible, or billed heavily for repeated input/output | `references/reasoning-economy.md` |
| A task can exhaust context, tokens, API spend, memory, disk, file descriptors, processes, retries, time, concurrency, or rate limits | `references/resource-budgeting.md` |
| Repeated model calls share large instructions, tools, context, or prefixes and cache efficiency materially affects cost or latency | `references/prompt-cache-discipline.md` |
| Long-running work requires summarization, compaction, handoff, or context reduction without losing requirements or state | `references/context-compaction-fidelity.md` |
| Measuring local AI token/cost spend or waste via CodeBurn CLI (`npx codeburn`) | `references/codeburn/GUIDE.md` |
| Shaping what an agent sees: rules files, per-task context packs, trust levels, ordering, trimming a drifting session | `references/context-engineering.md` |
| Designing or auditing memory across sessions (STATE.md, lessons, auto memory, memory MCPs, wikis): what to store, verify, delete | `references/agent-memory.md` |
