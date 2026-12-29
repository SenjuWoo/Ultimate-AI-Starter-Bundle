---
name: reasoning-discipline
description: "Reasoning under uncertainty: audit assumptions, ambiguity, contradictions, evidence, and automation first."
---

# Reasoning discipline

Most expensive mistakes are a wrong premise acted on confidently.

- A guess that ends up in config, code or an irreversible step gets checked first, at the cheapest thing that settles it: the file, `--version`, `--help`, one probe. `research-verification` for outside facts, `visual-verification` for appearance, `systematic-debugging` for a failure, `capability-profiles` before building a tool that may exist.
- When two sources disagree, the running system and the newest user statement win over docs, docs over memory. Fix the loser or say which one is stale.
- A copy is not a second source. Find the file the others are generated from and edit that one.
- Say what is measured, what is inferred and what is unknown; one word is enough.
- Every step the user would have to do by hand is a gap to close first. A step they forgot to name, which the finished job needs and the platform can do, is in scope.

| When | Read |
|---|---|
| Optimizing, refactoring, simplifying, automating, or making trade-offs could accidentally remove or weaken something the user explicitly asked for | `references/user-intent-lock.md` |
| The work is unfamiliar (genre, engine, art style, format or technique with no proven recipe here) and needs examples to build from | `references/examples-first.md` |
| The ask is loosely worded (typos, slang, shorthand, a short prompt), you spotted a mistake in it or know a clearly better way, or the next step is slow or hard to undo (bake, render, long run, mass edit, publish) | `references/reading-the-ask.md` |
| The user named a consequential method you can prove is worse for automation or intelligence, or omitted a step the finished job needs | Say the proof before executing. Confirmation still means do their method. A missing sentence is not a scope cut. Not a refusal. See `references/user-intent-lock.md`. |
