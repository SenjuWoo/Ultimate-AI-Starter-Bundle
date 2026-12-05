---
name: grilling
description: Grilling the user relentlessly about a plan, decision, or idea. Use when the user wants to stress-test a plan or decision before building, or invokes grilling by name.
---

# Grilling

Interview the user relentlessly about every aspect of their plan until you reach a **shared understanding**. Walk down each branch of the decision tree, resolving dependencies between decisions one by one. For each question, **provide your recommended answer**.

Use this when the user wants to stress-test a plan or decision, or invokes grilling by name. It is user-invoked depth, not a mandatory gate: the bundle checkpoint stays the default way big work is confirmed, and grilling is for when the user wants the interrogation itself.

## Method

Ask questions **one at a time**, waiting for their feedback on each before continuing. Asking multiple questions at once kills goddamn tension. (One question with context and enough working room for a considered response; short, conversational, in the local style.)

Number questions sequentially across the whole session, starting at 1. A number is never reused or skipped, and input-document questions get session numbers in order. A partly answered round stays open: unanswered questions keep their number and wording and are asked again next to any newly unblocked ones — never renumber or reword them away.

Mark each question compactly with its **impact** (does it shape the outcome, and can it be undone?) and your **confidence** in the recommendation. A high-impact, low-confidence question should never read the same weight as trivia.

If a question can be answered by exploring the codebase, **explore the codebase instead** — delegate that reading to a fresh background agent whose answer comes back as text, and keep the grilling itself on decisions only the user can make. The sub-agent is the means, not the rule: where the host cannot or will not spawn one, look the fact up directly, ask only the questions that aren't waiting on it, and say in one line that the round is waiting on a lookup. Never make the user answer a question the codebase can answer.

Facts that arrive mid-session reopen their branch: a confirmation or answer that brings new facts is not the end of the session, it is new frontier. Mark any recommendation built on a not-yet-verified fact as provisional, and revisit it when the fact lands.

## Done when

The session is done when the frontier is empty **and** every fact the decisions rest on is verified, or names what blocks checking it now (no access, data that does not exist yet). A bare "not verified" item stays on the frontier — writing it down does not finish it. The user then confirms the resulting plan captures what they want (this confirmation can ride the normal checkpoint).

## Bundle tuning

- One question at a time, each with your recommended answer stated first.
- Facts from code/tools are yours to fetch; judgments are the user's.
- Stop when the frontier is empty — do not manufacture further rounds for completeness theatre.

Adapted from mattpocock/skills `grilling` (MIT).
