# Retro

Use when the user asks for a retrospective on a coding session. The output is
a ranked list of changes to the agent's **environment** (steering files,
checks, tools, docs) that would make the next run better. It is not a summary
of the session and not a review of the code.

## Steps

1. Read `writing-for-agents.md`; every suggestion about steering text follows it.
2. Read the primary sources for the session the user names (default: the
   current one). That can mean the transcript or session logs on this machine;
   cost and request counts come from the bundle's usage tools named in
   `token-efficiency`.
3. Look for candidates in each category below. A category applies when its
   trigger happened in the session.
4. Present the candidates in order of severity, each with the evidence from the
   session, the proposed change, and where it lands. Apply only what the user
   approves.

| Category | Trigger | What to look for |
|---|---|---|
| Navigation | finding the right file or fact took long | hidden dependencies between files; a missing **navigation pointer** |
| Automated checks | the agent made a mistake a check could catch, or the repo has no guardrail | read the repo's own check commands and CI first: a check that exists but is unwired or silently broken is the finding. No pre-commit hook and no CI running lint, typecheck or tests is itself a finding |
| Coding standards | the reviewer missed a mistake | classify it: a **mechanical** violation (fixed pattern, banned API, import shape, file location) gets a deterministic check (linter rule, hook, CI job, whichever is cheapest here); only **judgement** calls go in `CODING_STANDARDS.md` |
| Global steering | `AGENTS.md` / `CLAUDE.md` is large, in the repo or the user scope | instructions that belong in coding standards or in a check instead |
| Tool economy | an expensive tool call or a token-heavy custom tool | streamlined calls, cheaper equivalents, bounded output |
| No-ops | steering files are large or unwieldy | instructions that do not change behaviour versus the default |
| Information access | a crucial fact was not available | teed dev-server logs, read-only access to a service, a doc that should exist |

## Where each fix lands

- **Implementation vs review.** The implementing agent carries the most context
  pressure (exploring, writing, debugging). The reviewer receives a diff and has
  the least. Coding standards are the reviewer's job, so standards go to review
  material, not the implementer's always-loaded files.
- `CLAUDE.md` / `AGENTS.md`: loaded into every agent in the repo; use them
  sparingly, mostly for navigation pointers.
- `CODING_STANDARDS.md`: read during review; when it grows past about 1,000
  lines, split it into docs reached by pointers.
- Docs: reference files reached by pointers; look for an existing one before
  writing a new one.
- Skills: for reference whose description must sit in the index, or for
  user-invoked commands; written per `writing-for-agents.md`.
- Anything learned about a bundle skill, forge or tool that the next agent should
  not have to rediscover: drop a lesson to its owner (`self-improvement`). A fact about this
  project: `STATE.md`.

## Done when

Every category was checked against the session, each candidate cites evidence
and names its landing file, and the list is ranked by severity.

Adapted from mattpocock/skills `retro` (MIT).
