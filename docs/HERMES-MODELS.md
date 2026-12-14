# Hermes model guidance

Catalog check: **2026-12-14**. Consult the [public OpenRouter catalog](https://openrouter.ai/api/v1/models)
for current IDs, pricing, modalities and supported parameters, and
[Hermes provider documentation](https://hermes-agent.nousresearch.com/docs/integrations/providers)
for API, subscription/OAuth and local-endpoint routes. Metadata is compatibility
evidence, not a quality benchmark or guaranteed availability.

## Choose deliberately; keep existing preferences

`hermes model` opens the provider/model picker. `hermes model --refresh` clears
its cache and refetches catalogs; `/model` switches inside a chat. Compare task
accuracy, latency, modalities and budget, not release date alone. The starter
default is `deepseek/deepseek-v4.1-flash-1214` with
`agent.reasoning_effort: high`; the starter config
`1-TAILORED-PROVIDER-TREES/Hermes/COPY-TO-PROVIDER-HOME/config.yaml` is the source of truth for that
routing, and `TESTS/test_release_contract.py` fails if this page disagrees. Verify the
current context, price and modality listing on OpenRouter before quoting a
number. Upgrades do not replace an existing main or auxiliary choice with a
newer paid model: `TOOLS/set_hermes_routing.py` migrates only values the pack
itself shipped (per field, backed up, re-read after writing), so an
owner-chosen model survives every upgrade.

Dated snapshot (2026-11-06) for deliberate comparison only; nothing here is a default:

| Model ID | Context tokens | Base input / output USD per 1M tokens |
| --- | ---: | ---: |
| `openai/gpt-6.1-sol` | 1,050,000 | $2 / $10 |
| `anthropic/claude-sonnet-5.5` | 1,000,000 | $2 / $10 |
| `anthropic/claude-opus-5.5` | 1,000,000 | $4 / $20 |

All three advertise image/file input and tools. GPT-6.1 Sol advertises a prompt
tier at 272,000 tokens: $4 / $15. Cached input, reasoning output, search and
provider routing can change the bill. These are dated catalog rates, not task
quotes. None was benchmarked or promoted to a default by this update.

## Pinned default: quality core, free utility work

Catalog check: **2026-12-14** (`deepseek/deepseek-v4.1-flash-1214` and
`meta/muse-ember-1.1:free` verified in the live catalog; dated snapshot IDs
rotate out, so re-verify before re-pinning). Owner pick 2026-12-14,
superseding the earlier `openrouter/auto` default: one strong paid model
does the thinking, the free model does bulk and utility work, and nothing
automatic reaches a premium endpoint.

- **Main model:** `deepseek/deepseek-v4.1-flash-1214`, reasoning effort
  `high`. Every ordinary turn is single-model.
- **Turn caps: unlimited.** `agent.max_turns: null` and
  `delegation.max_iterations: null` (Hermes' own default). A finite number
  amputates long work mid-task; `hermes setup` writes 150, and older pack
  templates shipped 50 — the installer's routing pass turns those (and the
  temporary 1000) back to null; any other owner-chosen number is kept.
- **Delegation:** `backend: model_map`. `research` (the advisor route) runs
  the main model at `high`; `execute` (bulk implementation) and the
  fallback route (`delegation.model`, used when a child misses the map)
  run `meta/muse-ember-1.1:free`. Default route: `execute`.
- **Quality auxiliaries — vision, approvals, MCP discovery, compression,
  curator — pin the main model** (`openrouter` +
  `deepseek/deepseek-v4.1-flash-1214`): native image input for vision,
  same cache family for the cheap shared-prefix calls, and quality where
  a wrong call costs more than the tokens. Compaction builds its own
  `[system, user]` summarizer request, so the conversation's hot cache
  does **not** carry into it; but the summarizer input is capped at 160k
  chars (~40k tokens) with at most 10k output tokens, roughly $0.01 per
  compaction, and it is rare while its summary steers the rest of the
  session — so it is worth the cent rather than handing the session
  summary to the free model. The curator's LLM pass only runs on an
  explicit `--consolidate` (weekly, off by default).
- **skills_hub** is a leftover slot Hermes no longer calls with an aux
  model; it is pinned to `meta/muse-ember-1.1:free` (no cost either way).
  Automatic title generation and background review are **off**.
- **MoA:** the `deepseek_particle` preset is kept but disabled
  (`moa.enabled: false`, `default_preset: ''`). References are the cheap
  pair (DeepSeek V4.1 Flash 1017 + free Muse); the aggregator runs the
  main model. Enabling it is a deliberate user choice, never a default.
- Dated comparisons of other models live in the 8.37.8 `CHANGELOG.md` entry
  and the release notes, not on this page;
  prices move weekly and a landing page should not carry them.
- `prompt_caching.cache_ttl` is `1h`; `provider_routing` sorts by price and
  requires parameters; `openrouter.response_cache` stays off (that's response
  caching, not prompt caching, and it can serve stale answers).

Cache facts this design relies on: every model keeps its **own** prompt cache,
so two calls do not share cached tokens just because they use the same model,
and a different prefix starts a cold cache. Switching a profile to a new main
model therefore re-bills its cached prefix once at full input price; with
`prompt_caching.cache_ttl: 1h` it stays warm in normal use, so pin once and do
not flip-flop. The 1214 checkpoint reads its cache at $0.003/M against $0.15/M
fresh input (catalog checked 2026-12-14), so warm-cache turns cost a small
fraction of cold ones. Hermes MoA is built to preserve the
aggregator's prefix — the planner's advice is appended after the reusable
context — but the reference call is still extra paid input and output. That is
why MoA is a deliberate `/moa` choice for hard work rather than an always-on
mode.

No automatic route reaches GPT, Claude, Gemini, Grok, Crouton Alpha or any
premium endpoint. Existing user model choices and manual aliases survive an
upgrade; `TOOLS/set_hermes_routing.py` migrates only pack-shipped values
(main `meta/muse-ember-1.1:free` / `openrouter/auto`, research
`deepseek-v4.1-flash-1017` / `openrouter/auto`, unset aux pins, the free
aux pins an earlier 2026-12-14 pack pass wrote, pack MoA aggregators) and
leaves anything else, including local-model profiles, exactly as it is.

If an aux, MoA or delegation model changes, update the starter config, this
guide and `TESTS/test_release_contract.py` together. The sillytavern starter
(`profiles/sillytavern/`) is a deliberate local-model exception and does not
follow this routing.

`auxiliary.vision.fallback_chain` is **not a recognized Hermes key**. Older
configs carried it, and it did nothing; the pack no longer ships it. Use
`fallback_providers` if you want failover, and only with models that accept the
same modalities as the main model.

## No shipped failover chain

`fallback_providers` ships empty. The previous four-entry free chain
(`laguna-s`, `inkling`, `inkling-small`, `laguna-xs`) was weaker than the main
model and text-only in places, so a 429 quietly downgraded the answer instead
of failing loudly. If you want failover, add entries yourself and check their
modalities and quotas first; a free model is not a drop-in replacement for a
multimodal paid one.

## Compression tuning for a 1M-token window

`compression.threshold_tokens: 320000` is an absolute cap: compaction fires at
the lower of `threshold × context` and that count. On a 1,048,576-token window
the ratio would otherwise wait until ~524k tokens, which is a long, expensive
turn and past the range where most models hold quality. 320k keeps the working
set large enough for multi-file work while bounding per-turn input cost and cache
invalidation frequency.

Worked example with the shipped default,
`deepseek/deepseek-v4.1-flash-1214` (OpenRouter catalog checked **2026-12-14**):
$0.15/M input, $0.003/M cached input and $0.60/M output, so the prompt is
**$0.048** uncached or **$0.00096** fully cached at 320,000 input tokens;
output is billed separately. Compression runs on the same model but in its
own bounded `[system, user]` summarizer request (≤160k chars ≈ 40k tokens
in, ≤10k tokens out ≈ $0.01 per compaction), so this arithmetic prices the
main model's turn, not the summary.
`python TOOLS/refresh-provider-routing.py` prints the live per-provider
cache-read prices rather than quoting a table that goes stale. These are catalog
rates, not a bill: reasoning, retries and cache misses change the total.

`proactive_prune_tokens: 80000` reclaims stale large tool results before a
summary is needed; `target_ratio: 0.20`, `tail_mode: lean`, `protect_last_n: 20`
and `min_tail_user_messages: 3` keep recent turns and user messages intact.
`abort_on_summary_failure: true` means a failed summary never replaces retained
context. Raise the cap only after measuring your own turns; lower it if
latency or spend matters more than long-range recall.

## Shipped aliases are shortcuts, not a ranking

Existing mappings are retained. `sol` and `opus` are not moving "latest" pointers:

| Alias | Shipped model ID |
| --- | --- |
| `v4.1-flash-1214` | `deepseek/deepseek-v4.1-flash-1214` |
| `flash-1017` | `deepseek/deepseek-v4.1-flash-1017` |
| `v4.1-flash` | `deepseek/deepseek-v4.1-flash` |
| `flash` | `deepseek/deepseek-v4-flash-0731` |
| `muse` | `meta/muse-spark-1.2-contributor` |
| `v4-pro` | `deepseek/deepseek-v4-pro-0813` |
| `gemini-flash` | `google/gemini-3.7-flash` |
| `glm` | `z-ai/glm-5.3` |
| `grok` | `x-ai/grok-4.6` |
| `sol` | `openai/gpt-5.6-sol` |
| `opus` | `anthropic/claude-opus-5.5` |
| `nemotron-ultra` | `nvidia/nemotron-3-ultra-550b-a55b:free` |
| `nemotron-ultra-nofree` | `nvidia/nemotron-3-ultra-550b-a55b` |

Check the catalog before switching: not every alias accepts images, context
limits differ, and paid/free variants can have different limits.

## Local endpoints and privacy

Use actual loaded IDs and server context settings, not guessed aliases. LM Studio
budget tools estimate GPU/KV fit; measure full GPU residency for the model, cache
type, concurrency and desktop VRAM load. A local main model does not make hosted
compression, vision, search or MCP calls local. Review each auxiliary/tool route
for tasks that must stay on-device.
