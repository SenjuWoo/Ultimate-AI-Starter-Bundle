HERMES PORTABLE STARTER

COPY-TO-PROVIDER-HOME\config.yaml is a machine-neutral starter. Every claim
below is checked against the actual file by TESTS/test_release_contract.py
(test_hermes_readme_matches_the_shipped_starter) -- through 7.9.7 this file
said "Empty mcp_servers" while the starter shipped five live servers, and
nothing was watching.

- Main model: deepseek/deepseek-v4.1-flash-1214 (OpenRouter), reasoning_effort: high, max_turns: null (unlimited)
- Compression threshold_tokens: 320000, lean tail (tool-result prune from 80000)
- Auxiliary tasks: vision, compression, skills_hub, approval, mcp and curator inherit the main model
  (provider auto); title generation is off
- Delegation: built-in default backend inherits the main model (empty model/provider);
  MoA preset ships disabled and every slot names the main model
- No fallback_providers chain ships; a weaker text-only model must not silently replace the main one
  The retired free Ling endpoint is repaired narrowly; other models stay unchanged.
  Current choices and limits: docs/HERMES-MODELS.md in the bundle.
- Profiles: default (Context7/Headroom/toolbox), code (+ Serena or codebase-memory),
  roblox (+ Studio MCP), existing rimworld (+ external RimWorldForge),
  skyrim (+ houseCARL, Lean tool set). Smaller: Migrate-HermesProfiles.ps1
  -SkyrimToolset ReadOnly -Apply. Tool counts and schema sizes: mcp_tool_budget
  in BUNDLED-TOOLS\CATALOG.json. All profiles: profiles/README.md
- mcp_servers: {} -- empty, and it stays empty
- No username, no drive letter, no completeness-gate command line

WHY IT IS EMPTY

MCP registration is owned by INSTALL-AIO.ps1 (the always-on core),
TOOLS\Migrate-HermesProfiles.ps1 (native profiles, including existing rimworld), and
TOOLS\Set-McpProfile.ps1 (the remaining capability router). Those read what is
actually installed and pick the scope each server belongs in. A template
cannot know any of that, and the copy is whole-file: anything left here becomes
a fresh-install default that outranks the bundle's own decisions.

Install-Provider-Starter-Settings.ps1 now refuses any starter template that
declares live MCP entries or an unpinned @latest package, in YAML, TOML or
JSON. The rule is enforced, not documented.

WEB CAPABILITY IS NATIVE, NOT AN MCP

Historical measurement (Hermes v0.20.4, not a current service guarantee):
web_search / web_extract resolved through a keyless vendor ring
(exa, parallel, tavily, firecrawl, keenable) that round-robins and fails over
on rate limits. Re-verified for 7.9.9 from an isolated HERMES_HOME with every
provider credential removed, because the first measurement was taken on a
developer machine and that is not evidence about a new user:

  all five ring vendors served search AND extract with no key
  web_search_tool returned real results in 1.9s
  native keyless extract vs a plain urllib fetch:
      tradingview.com  39,437 chars vs 12,535  (3.1x, 0.4s)
      react.dev        18,988 chars vs 15,101  (1.3x)

So the rendered extraction is already there, at zero permanent schema cost.

Three honest limits on the word "keyless":

  It is rationed, not unlimited. Two full tool sweeps exhausted the free daily
  allowance for this network ("try again in about 71901 seconds"). A 30-request
  burst at bare Exa was rejected 27 times with HTTP 429. The ring absorbs that:
  the same burst through the ring served 30 of 30, and with Firecrawl throttled
  web_search still answered, served by keenable.

  The failover is not total. Hermes 0.20.4 recognizes throttling by matching
  strings (_RATE_LIMIT_MARKERS in plugins/web/keyless_mcp.py), and Tavily's
  keyless cap says "hourly_cap_reached", which is not in that list. The ring
  reads it as permanent and stops walking while four other vendors are still
  answering -- about 15% hard failures on the default path during a cap window.
  That is an upstream Hermes defect, not something this pack patches or can fix
  from outside. Reported here so the claim above is not read as stronger than it
  is.

  Hermes' Firecrawl provider reports is_available()=False without credentials.
  That is the KEYED path, and it is what a reviewer will find first. The free
  ring is is_keyless_available()=True. Both are true; quoting either one alone
  gives the wrong impression.

The alternative measured: firecrawl-mcp is 25 tool schemas, 36,321 bytes,
~9,080 schema tokens (bytes/4, not per-turn billing), and keyless exactly TWO of the 25 worked -- scrape
and search. 21 answer "Unauthorized: API key is required", extract is
deprecated, and parse wants a self-hosted FIRECRAWL_API_URL. Eight times the
schema size of the server 7.9.7 removed as too expensive, for a duplicate of
a native capability. So the bundle does not register it for Hermes.

Set a Firecrawl key and re-run the full installer if you want
crawl/map/interact. See capability-profiles (references/capability-routing.md) for when that is worth it.
The full measured matrix is BUNDLED-TOOLS/capability-records/firecrawl-mcp.json,
regenerated by TOOLS/measure_mcp_capability.py rather than edited by hand.

INSTALL-AIO.ps1 copies config.yaml only if %LOCALAPPDATA%\hermes\config.yaml
does not exist. An existing Hermes config is left alone.

Do not paste a live config.yaml from one PC into this folder. The pack gate
fails any starter file that contains C:\Users\<name> or a path on another drive.

Unrestraint / SOUL prose is not in config.yaml. It is wired into SOUL.md by
the AIO preamble pass from 2-PREAMBLES and 0-NATIVE-REASONING.
