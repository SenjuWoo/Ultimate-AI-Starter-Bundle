---
name: diagram-design
description: "Diagram design: choose and draw correct, readable architecture, flow, sequence, state, ER, timeline and dependency diagrams as Mermaid, SVG or HTML."
---

# Diagram design

A diagram answers one question faster than prose. It fails when it is wrong
(an edge that does not exist in the system), unreadable (overlapping labels,
tiny text, low contrast) or unrenderable where it lands. Draw from the source
of truth (code, config, the spec), never from memory of it.

## Steps

1. **State the question** the diagram answers in one sentence; it becomes the
   caption. Two questions means two diagrams.
2. **Pick the type** from the chooser below.
3. **Pick the format.** Mermaid where the destination renders it: GitHub
   Markdown files, issues, pull requests, discussions and wikis; Obsidian notes
   (`obsidian-markdown`). Elsewhere, or when layout must be controlled, a
   standalone `.svg` or a self-contained `.html` with inline SVG. No CDN
   scripts, web fonts or remote images in either (`references/svg-html.md`).
4. **Draw** following `references/layout-and-style.md`; Mermaid specifics are in
   `references/mermaid.md`.
5. **Check.** SVG/HTML: `python scripts/diagram_check.py <file>` must exit 0
   (`--selftest` proves the checker itself). Then look at the rendered result
   (`visual-verification`): the checker estimates text boxes, it does not
   render. `node <visual-verification skill>/scripts/web_capture.mjs diagram.svg --out d.png`, then
   `eyeproof text d.png --contains "<label>"` proves that a label is readable. Mermaid: render it once in the destination or a previewer and read
   every label.
6. **Ship the text fallback** with it (below).

## Chooser

| Question | Type | Mermaid header |
|---|---|---|
| What are the parts and who talks to whom? | Architecture / container | `flowchart LR` with subgraphs |
| What happens, in what order, with which branches? | Flowchart | `flowchart TD` |
| Who calls whom, in time order, with which replies? | Sequence | `sequenceDiagram` |
| Which states exist and what moves between them? | State machine | `stateDiagram-v2` |
| What data exists and how does it relate? | Entity-relationship | `erDiagram` |
| What types exist and how do they extend or hold each other? | Class | `classDiagram` |
| What happened or will happen when? | Timeline | `timeline` |
| Which work depends on which, over what dates? | Gantt | `gantt` |
| What depends on what (packages, modules, services)? | Dependency graph | `flowchart LR` |
| How did branches and merges unfold? | Git graph | `gitGraph` |
| How do items compare on two axes? | Quadrant | `quadrantChart` |

Several questions about one system: one overview diagram plus one per
question, each linked from the overview, rather than one diagram that answers
all of them badly.

## Text fallback

Every diagram ships with text that carries the same facts: a caption with the
takeaway, then the nodes and edges (or steps, states, entities) as a list or
table. In SVG/HTML also give the `<svg>` a `<title>` and `<desc>` and
`role="img"`. Where nothing renders (terminal, plain-text message, commit
body), send the text form first; add a small fenced ASCII sketch only when it
stays under about 10 boxes.

## References

| When | Read |
|---|---|
| Placing nodes, routing edges, writing labels, choosing colours, dark backgrounds, deciding to split | `references/layout-and-style.md` |
| Writing Mermaid: syntax per type, label quoting, styling that survives light and dark themes | `references/mermaid.md` |
| Writing standalone SVG or HTML: skeleton, ids and edge attributes the checker reads, fonts, accessibility | `references/svg-html.md` |

Original guidance written for this bundle after evaluating
cathrynlavery/diagram-design (MIT); no upstream text or code is included.
