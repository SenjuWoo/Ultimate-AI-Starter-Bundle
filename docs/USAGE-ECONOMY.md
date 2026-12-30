# Where AI usage goes, and what this bundle does about it

Measure your own machine first:

```bash
python TOOLS/usage_report.py
```

It reads the session logs Codex, Claude Code, Hermes and Grok already keep on
this PC and prints aggregates only (sessions, tool calls, failed commands, token
totals, overhead shares, costliest workspaces, phrases you retype). Nothing is
uploaded or written.

Codex output includes its reasoning detail; the report counts that output only
once. The historical shares below used the older calculation and are not
revalidated billing measurements. Run the current report for a fresh estimate.
Provider output accounting is defined by the
[Codex protocol](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/protocol.rs).

## What each way of working costs (2026-12-21, 14 days, ~25k requests)

```bash
python TOOLS/claude_cost_model.py --days 14
```

The per-request report below counts in units that do not weigh one model
against another. This one prices the same requests at the published rates
(`TOOLS/model_prices.json`, re-checked against the pricing page on 2026-12-21),
so an Opus chat, a Sonnet chat and their subagents add up and compare. A
subscription meters usage its own way: read the figures as relative weight.
The window still contains Fable 5.2 chats from before 2026-12-21; the routing
retired Fable that day (Opus 5.6 scores higher at half the price), so those
rows show what the old top tier cost, not what to pick now.

| Per million tokens | input | cache write 5 min / 1 h | cache read | output |
| --- | --- | --- | --- | --- |
| Opus 5.6 (top tier) | $4 | $5 / $8 | $0.20 | $20 |
| Sonnet 5.6 (daily driver) | $2 | $2.50 / $4 | $0.10 | $10 |
| Haiku 5.5 (prompt up to 100k; five times these above) | $0.10 | $0.125 / $0.20 | $0.01 | $0.50 |
| Fable 5.2 (retired 2026-12-21) | $8 | $10 / $16 | $0.20 | $40 |

Opus costs about twice Sonnet on every line (input, cache write, cache read,
output). An identical session therefore costs about 2.0 times as much on
Opus as on Sonnet.

**Where it went.** Opus main chats 58%, Fable main chats 11% (retired),
`implementer` subagents 16%, `workflow-subagent` 5%, `verifier` 4%, `planner`
and `general-purpose` 2% each, everything else 1%. By part: cache reads 45%,
cache writes 29%, output 25%, advisor under 1%.

| One request | Cost | Average context |
| --- | --- | --- |
| Main chat on Opus 5.6 | $0.092 | 250k |
| Main chat on Fable 5.2 (retired) | $0.190 | 249k |
| `implementer` (Opus subagent) | $0.071 | 154k |
| `verifier` / `researcher` (Sonnet) | $0.031 / $0.025 | 92k / 41k |
| `worker` (Sonnet) | $0.013 | 24k |
| One advisor call (whole conversation, uncached, Opus 5.6) | ~$1.10 | ~210k |

**One job, eight ways to run it.** 30 recorded working sessions were replayed
with their own token flow. Planning is everything before the first file edit
(7% of the requests in the median session); the rest is building.

| How the job is run | Cost (Sonnet, one chat = 100) |
| --- | --- |
| Sonnet plans, a fresh Sonnet chat builds | 99 |
| Sonnet, one chat | 100 |
| Sonnet plans, a fresh Sonnet chat (re-reads half) | 102 |
| Opus plans, a fresh Sonnet chat builds | 106 |
| Opus plans, a fresh Sonnet chat (re-reads half) | 108 |
| Opus plans, then the same chat is switched to Sonnet | 110 |
| Sonnet, one chat, three Opus advisor calls | 130 |
| Opus, one chat | 200 |

The range is the build chat re-reading none or half of what planning read. A
model switch re-writes the context once on the new model (about $0.80 at
200k tokens to Sonnet), which is why switching costs more than a fresh chat.

What follows from it:

- **Opus for the plan, Sonnet for the build** costs 6 to 10% more than doing
  all of it on Sonnet and puts the strongest model on the decisions that cause
  rework. It is the default for anything large or unfamiliar (prompts 2 and 3).
- **Sonnet 5.6 is the daily driver.** It costs half of Opus on the same flow
  and scores 59 on the Artificial Analysis Intelligence Index (Opus 5.6: 65).
  Start chats there; switch to Opus when a chat hits hard design, art, an
  unknown bug or a second failed attempt.
- **An advisor call costs as much as about 12 Sonnet requests (6 Opus
  requests).** Three calls cost 30% more than the whole job and see the
  conversation once, without investigating. Keep the advisor (Opus 5.6 on a
  Sonnet main) for a real fork mid-build; plan on Opus when the job is known
  to be hard. Claude Code's advisor is deprecated: it turns off on 2027-01-05
  for Claude subscriptions and Console accounts (2027-01-20 for Enterprise billed
  through AWS Marketplace) unless
  `CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR=1` is set (Claude Code 2.1.353 or
  later; [advisor docs](https://code.claude.com/docs/en/advisor), checked
  2026-12-23).
- **An Opus chat should build inline.** An `implementer` request costs the
  same as an Opus main-chat request, so a second Opus saves nothing and
  re-reads the files. A Sonnet chat hands hard or large packages to
  `implementer`.
- **Cache lifetime depends on the role.** A 5-minute cache on main chats would
  cost 16% more (idle gaps re-write the context). `implementer` waits minutes on
  builds, so it carries a 1-hour cache (`experimental: cacheTtl: 1h`): replaying
  80 recorded runs costs 22-38% less input. `verifier` and `researcher` rarely
  pause and would cost 8-35% more with it, so they keep five minutes.
- **The compaction window is right at `auto`.** Never compacting costs 131%
  more; 500k costs 7% more; 250k and 200k save 5% and 10% while compacting
  about 2 and 2.5 times as often.
- **Requests are the open lever.** A main Opus chat sends 1.14 tool calls per
  request (Fable 1.47, `researcher` 3.01). Each extra request re-reads about
  250k tokens: $0.05 before it does anything. Independent reads, searches and
  checks belong in one message.

Logs measure cost, not the quality of what was built. The model ranking for
hard work comes from published benchmarks and your own results.

### Cost per task, not per request

The table above keeps the token flow fixed and changes only the price. It
cannot see a stronger model reaching the result in fewer rounds, and that is
where the cheaper model stops being cheaper. The report's "Costliest tasks"
block shows it per task: hours active, tool calls per request, compactions,
file edits, images read, and the share of the requests the other model would
have to finish in to cost the same.

- **Break-even is about 50%.** The same flow costs about 2.0 times as much on
  Opus as on Sonnet. An Opus chat that needs under half the requests a Sonnet
  chat needs is the cheaper one, before counting your time.
- **One measured case.** A 9.8-hour Opus chat building a game app: 1,570
  requests with one tool call each, 180 image reads, 116 file writes, 11
  compactions, $226 with its helpers. Its main-chat flow on Sonnet would cost
  about $113, so Opus pays for itself there by finishing in under about half
  the requests a Sonnet chat would need.
- **Where fewer rounds is likely.** Results judged by eye (art, models,
  textures, likeness, matching a reference), bugs with an unknown cause, and
  any step an independent check has failed twice. Start those chats on Opus:
  it keeps the look-and-judge loop and hands mechanical packages to the
  Sonnet daily chat and `worker`. A build from a fixed plan with objective
  checks stays on Sonnet.
- **Signs a chat is on the wrong model.** Hours active with few file edits,
  about one tool call per request, compaction after compaction. Stop it at
  the next milestone and continue from `STATE.md` in a chat on the stronger
  model (Opus 5.6); that costs one read of the state file, not of the history.
- **Whatever the model, shorten the round.** A loop of run, render and look
  should be one command that builds, renders and writes a contact sheet,
  followed by one image read. Every extra request re-reads the context
  ($0.05 at 250k tokens): the measured chat would have cost about $40 less
  at two calls per request.

No pair of runs of the same task on both models was made, so "Opus would have
finished sooner" is a judgment the numbers bound, not a measurement.

### The other apps

Each app's own documentation names a different lever. The bundle sets the
ones that cannot break an account. Its Codex, Kimi and Hermes starters name
a default model (Grok's leaves the choice to Grok), and a model you already
chose is kept:

| App | Helper agents | Cost lever its docs give | What the bundle does |
| --- | --- | --- | --- |
| Codex | overrides built-in `worker`, `explorer`; custom TOML files in `~/.codex/agents/` | `model`, `model_reasoning_effort`, `model_verbosity` per agent; `[agents] max_depth`, `max_threads` | Pins every agent (`worker`, `verifier`, `researcher`, `explorer` read-only, `runner`) to `gpt-6.3-astra` with `model_verbosity = "low"` (fast and cheap; the older models are not good enough). `uabs codex-models` moves the roles that fit to another 6.3 or newer model once Codex lists one: Sol builds, Terra researches, Luna explores and runs commands; the main session and `verifier` stay on Astra. Plus `[agents]` caps (`max_depth=1`, `max_threads=6`) and `codex-agent-team` routing |
| Grok | built-in `general-purpose`, `explore`, `plan`; files in `~/.grok/agents/` | `[subagents.models]` routes a type to a lighter model | Adds `runner`, `researcher`, `verifier` (no file-writing tools, no nested spawns); stops Grok loading Claude's instruction file |
| Antigravity | built-in `self`, `browser`, `research`, `deepagent`, `review-agent`; files in `~/.gemini/config/agents/` | `Model` parameter on `invoke_subagent` (`inherit`, `flash_lite`, `flash`, `pro`) | Adds `scout`, `runner`, `worker`, and `verifier` (omitting `model:` per `migrate-agent-settings` so they inherit unless the caller passes `Model="flash_lite"` for `scout`/`runner` or `Model="flash"` for `worker`/`verifier`/`browser`) |
| Kimi Code | built-in `coder`, `explore`, `plan`; files in `~/.kimi-code/agents/` | `[secondary_model]` in `config.toml` (or `/secondary-model`) names the models subagents may run on; without it they inherit yours and a `model` on the `Agent` call is rejected | Adds `runner`, `researcher`, `verifier` (no `Write` or `Edit`, no nested spawns); leaves `[secondary_model]` to you |
| Hermes | `delegation` routes; children are capped at a 5-minute cache | `delegation.model`, `max_concurrent_children`, `max_spawn_depth` | Two routes, two children at a time, depth 1, 1-hour cache on the main model, compression at 320k |

Grok reads Claude Code's files unless told not to. With the pack installed
for both, `grok inspect` showed Claude's `CLAUDE.md` loaded next to Grok's
own instruction file (the same contract twice, about 7,900 tokens a session)
and the seven Claude agents offered with model names Grok cannot route. The
installer now turns off `rules` under `[compat.claude]` as well as hooks, MCP
servers and skills. `agents = false` is set too, but Grok 1.0.106 still lists
the Claude agents; its own `runner`, `researcher` and `verifier` are the ones to
use there.

## Claude Code per request (2026-12-02, 30 days, ~18k requests)

```bash
python TOOLS/claude_context_audit.py --days 30
```

Every request re-reads the whole context, so this report measures each
request instead of each session. It counts every API response once (the log
repeats one per content block) and includes advisor calls, which the
top-level usage leaves out. Before 8.54.0 `usage_report.py` counted Claude
responses two to three times and missed advisor calls.

| What | Value | What the bundle does |
| --- | --- | --- |
| Share of load: cache re-reads / cache writes / output / advisor | 68% / 17% / 12% / 3.5% (7-day: advisor 6.7%) | Context size and request count are the levers; output is not. |
| Main request context with `autoCompactWindow` 750000 | median 287k, p90 507k; 40% of re-read tokens above 400k | Claude Code's `auto` compacts near 367k (measured after the switch: compactions at ~365k, back to ~120k). The doctor warns on any window above 400k. A per-model value does not retire the top-level key: it still applies to every model without one. |
| Fresh main session baseline | ~100k tokens | About half is the desktop app's own tool schemas; the bundle's part (skill listing, CLAUDE.md, MCP names, agent listing, hooks) is ~20%. |
| `implementer` / `worker` first request | ~75k tokens | With no tools list they inherited every app UI tool. They now carry `disallowedTools` for those; verifier and researcher already started at ~25k. |
| Advisor calls | 101, ~209k uncached input each, two thirds from subagents | Claude Code attaches the advisor to every subagent whatever `disallowedTools` says, so each role file now tells the agent not to call it. |
| Images in tool results | 1,449; ~115M tokens of re-reads until the next compaction | `visual-verification` sets an image budget: crop, zoom or one contact sheet; `eyeproof` measures without sending an image. |
| Domain skill descriptions | Obsidian family added to the name-only listing | Names stay; descriptions leave every request. |

"load" is relative input-token units at API price ratios (cache read 0.1,
5-minute write 1.25, 1-hour write 2, input 1, output 5). It does not weigh one
model against another.

## Measured on the maintainer machine (2026-10-10, ~1,100 sessions)

| What | Value | Why it matters |
| --- | --- | --- |
| Median per-session cumulative input / tool calls (historical working sessions) | ~124k tokens | A coarse ratio, not individual request sizes or uncached charges; caching and compaction matter. |
| Codex approval-review sessions | 356, ~23% of Codex weight | Each escalated command starts a reviewer that re-reads the transcript. |
| Forked subagent sessions | 95, ~12% of Codex weight | A forked subagent re-reads the parent's history. |
| Sessions resumed after a usage limit | 71 | Without a current STATE.md, each resume re-investigates. |
| Stale V8.0.1 contract still in Codex AGENTS.md | 12.5 KB | ~3k tokens on every Codex request until 8.8.0 stripped it. |
| Folder map retyped by hand | 36 sessions | Now a generated machine map. |

"Weight" is uncached input + 0.1 x cached input + 5 x output: a relative cost,
not a bill. Plans and providers price these differently.

## Measured on the maintainer machine (2026-10-15, CodeBurn + transcripts)

| What | Value | Why it matters |
| --- | --- | --- |
| One ~27 h Claude Code thread (4 compactions, ~2,500 assistant messages) | 28.8M effective input vs 0.78M output (CodeBurn, measured) | Every turn re-reads the cached history: cost follows thread length. Four such sessions were $4.70 measured. |
| Unused MCP tool names left machine-wide (six servers, 0 calls) | ~110.7k tokens over six sessions, ~$0.02 (CodeBurn, estimated) | Real but small, because tool search defers the schemas. They are parked anyway: less noise for tool choice, and providers without deferral pay in full. |
| "Edits more than reads" flag (153 reads / 139 edits) | One session | It counts Read/Edit calls only. The same kind of transcript had 914 shell calls doing the reading and 1 failed Edit in 81. A prompt to look, not a verdict. |
| Native computer-use "0 of 27 tools used" | 2 permission requests, no actions | True, and not removable: it is a host built-in, and the owner had denied input automation. |

## What the bundle does

- **Smaller always-on text.** Skyrim content installs only with the Skyrim
  pack. Old preamble and template copies are stripped exactly. Provider
  templates are a few lines.
- **Machine map.** Paths the agent would otherwise search for are listed once,
  per PC, never shipped.
- **Agent team (Claude Code).** The installer adds seven agents to
  `~/.claude/agents/` and a short routing block to `CLAUDE.md`: `planner`
  (Opus High, decisions and PLAN.md), `implementer` (Opus High, the builder a
  Sonnet session hands hard, large or creative packages to), `worker` (Sonnet,
  small mechanical edits with an exact spec only), `verifier` (Sonnet,
  independent gate, never edits source), `researcher` (Sonnet, sourced
  answers), `Explore` (Haiku, read-only lookups; skips CLAUDE.md like the
  built-in) and `runner` (Haiku, runs commands and returns only the lines
  that matter). Sonnet 5.6 is the daily main chat; Opus 5.6 is the top tier:
  creative, design and hard work stay on Opus, and the route hook warns when
  a lower-tier brief carries that work. Delegation goes down a tier, never
  sideways: a subagent starts cold with its own cache, so an Opus session
  builds and plans inline rather than paying a second Opus to re-read the
  same files.
  A Claude desktop session reads `~/.claude/agents/` at start: an edited or
  new agent file applies from the next session.
  The doctor checks the tiers are current and the block appears once and matches the bundle; a
  same-named file is backed up once before it is replaced, and
  `-SkipClaudeAgents` removes the agents and the block.
- **Helper agents in the other apps.** Codex, Grok, Kimi and Antigravity get the
  roles their built-in agents lack (command runner, researcher, verifier, and
  a lookup scout where there is none), each in the app's documented format and
  from one set of role texts (`TOOLS/build_provider_agents.py`). A same-named
  agent of yours is kept; `-SkipProviderAgents` removes the bundle's copies.
- **Codex defaults an existing config never got.** The starter `config.toml`
  is copied only when none exists, so `TOOLS/codex_config_defaults.py` fills
  two keys when they are absent: `features.omit_skill_descriptions = false`
  (since Codex 0.176 the default lists skills by name only, so the "Use when"
  text never reaches the model; about 3.9k more cached tokens per session) and
  `agents.default_subagent_reasoning_effort = "medium"` (an ad hoc subagent
  otherwise inherits the main chat's effort). A `compact_prompt` is written only
  for a model provider that compacts on this PC: OpenAI and Azure logins compact
  on their server and never read it, so there the durable record is `STATE.md`,
  `PLAN.md` and `AGENTS.md`. The tool also
  removes `personality = "efficient"`, which an older starter template wrote
  and current Codex refuses to load. Each key is written only after every
  Codex binary on the machine loads a config containing it; model, main effort
  and memories are never changed; `--undo` removes exactly what was added and
  keeps the tool off.
- **Hermes memory.** A Hermes import of a bundle instruction file froze the
  machine map, pack blocks and an old preamble copy into every profile's
  memory (~15.7 KB per request on the maintainer machine). The installer
  replaces that import with a pointer to the live map.
- **Resumable work.** `state-resumption` and the provider templates make
  "continue" a short read of STATE.md and `git status`.
- **Parked task servers.** A tool's own installer registers its MCP server for
  every chat. `Set-McpProfile.ps1 -Park` moves such entries out (exact copy kept)
  and `-Auto` puts one back for the project whose files match; the GitHub server is
  skipped where `gh` is signed in. The doctor fails while one is still
  machine-wide.
- **Chat history that survives.** `Backup-AiHistory.ps1` copies transcripts to a
  folder cleaners never touch, and Claude's retention is raised from 30 days to 365.
- **Release ritual.** `release-checklist` ends with the paste-ready changelog
  and payload-only archive, so a release is not a second conversation.

## What only you can decide

- **Codex approvals.** Fewer escalations mean fewer reviews. If you always work
  in the same folders, adding them to `[sandbox_workspace_write] writable_roots`
  in `~/.codex/config.toml` avoids an approval round per write there. That
  widens what Codex may write without asking; the bundle never changes it.
- **Reasoning effort.** Higher effort spends more output tokens per turn. Use
  the highest setting for hard debugging, not as the default for routine edits.
- **Subagents.** Spawn them for independent work with a narrow brief; a full
  fork costs a full re-read.
- **A lighter model for helpers.** Codex agents are already pinned. The Hermes
  starter ships its routes under `delegation.backends.model_map.options`
  (`delegation.model` is only the fallback when a child misses the map). The
  bundle sets no `[subagents.models]` entry for Grok: where your plan has a fast
  model, name it there.
- **Session length.** Bring STATE.md up to date at the end of a phase and let the
  host compact; a later session then starts from STATE.md and `git status`.
