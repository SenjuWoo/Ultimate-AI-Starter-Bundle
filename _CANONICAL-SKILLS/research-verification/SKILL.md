---
name: research-verification
description: "Use when verifying current, technical, pricing, compatibility, or disputed facts from primary sources."
---

# Research Verification

## Core rule
Prefer a current **primary source** for factual mechanics; **corroborate** independently where stakes or ambiguity justify it.

## Workflow
- Identify which claims are time-sensitive and set a **freshness** requirement.
- Search broadly for terminology, then open the highest-authority source.
- Compare publication date with the date the event/change actually occurred.
- For software behavior, source/tests can outweigh stale prose documentation.
- Resolve conflicts explicitly instead of silently choosing one result.

Quote sparingly; synthesize the evidence. Never invent a citation for a claim the source does not support.

## Which tool, in which order

Weaker agents fail this by defaulting to recall. Work down until the question is settled, and stop there:

1. **Run it.** Actual runtime output, a test, a repro. Beats every document.
2. **Read the local source**, including the installed package's own code and tests.
3. **Ask the installed tool.** `--help`, `--version`, `<cmd> list` — truth for the version on this machine.
4. **Official upstream** source, release notes, changelog, issue tracker.
5. **Context7** for current library/framework documentation.
6. **Web search / Firecrawl** for discovery, when you do not yet know the terminology or where the answer lives.
7. **Model memory** -- last, and labelled as such.

Whatever you use, record which one settled it. "What are people saying about X lately": run `uabs recent "<topic>"`, then `references/recent-community-signal.md`.

If no research capability is available at all, say which assumption is unresolved instead of presenting recall as a check.

## Do not browse reflexively

"Stop assuming" is not "search the web for everything". That spends tokens, latency and rate limits to re-learn something stable.

Research in proportion to **uncertainty × consequence × freshness**:

- high uncertainty + material consequence + information that changes → research
- stable fact, or an answer that cannot change the implementation → continue
- already answered locally → do not browse

When the authoritative source is unavailable, state the limit and lower confidence.

## Escalate the capability, do not tune the weak one

The ladder above is about **authority**. This is **capability**: when a tool
fails because its class cannot do the job, the fix is a stronger class, not
another parameter on the same one.

```
challenge page / empty JS shell   -> rendered extraction, not another User-Agent
needs a click, login, or scroll   -> browser interaction, not a guessed URL
docs contradict installed runtime -> the runtime wins, not a third blog post
```

Two failures of the same shape settle it; a third try at that class keeps failing. Only "wrong class" justifies switching — `capability-profiles` (`references/capability-routing.md`) owns the ladder.

## Background research pattern

For reading legwork across many sources, delegate to a fresh background
agent: one focused question, primary sources, one cited markdown file saved
where the repo keeps notes (ask where, when no convention exists). Then
verify its load-bearing claims with the workflow above before relying on
them — delegation changes who reads, not the evidence bar.

Adapted from mattpocock/skills `research` (MIT).
