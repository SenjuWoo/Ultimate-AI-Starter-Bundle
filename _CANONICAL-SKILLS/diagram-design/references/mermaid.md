# Mermaid

Use when the diagram lands where Mermaid is rendered natively (a fenced block
with the `mermaid` identifier in GitHub Markdown files, issues, pull requests,
discussions and wikis; Obsidian notes). For a standalone file or a page
without a Mermaid renderer, draw SVG instead (`svg-html.md`): loading the
Mermaid library from a CDN is a network dependency.

## Shapes per type

````md
```mermaid
flowchart LR
  subgraph edge["Edge"]
    cdn["CDN"]
  end
  client["Browser"] -->|HTTPS| cdn
  cdn --> api["API service"]
  api -.->|async| queue[("Order queue")]
```
````

```text
sequenceDiagram
  participant C as Client
  participant A as API
  C->>A: POST /orders
  A-->>C: 201 Created

stateDiagram-v2
  [*] --> Pending
  Pending --> Paid: payment confirmed
  Paid --> [*]

erDiagram
  CUSTOMER ||--o{ ORDER : places
```

The chooser in `SKILL.md` maps each question to its header (`flowchart`,
`sequenceDiagram`, `stateDiagram-v2`, `erDiagram`, `classDiagram`, `timeline`,
`gantt`, `gitGraph`, `quadrantChart`).

## Writing rules

- Separate ids from labels: short ASCII ids without spaces (`api`, `orderDb`)
  and the human label in quotes (`api["API service"]`). Quote any label that
  contains parentheses, brackets, colons, slashes or other punctuation.
- Avoid `end` as a node id or bare label in flowcharts; it closes subgraphs.
  Use `done` or quote it inside a label.
- Declare nodes in reading order; the automatic layout follows declaration
  order and edges, so reorder lines before adding invisible helpers.
- Direction: `LR` for flows and dependencies, `TD` for hierarchies. A graph that
  grows too wide in `LR` usually reads better as `TD` or split.
- Use dotted edges (`-.->`) for async or optional paths and labelled edges
  (`-->|verb|`) for anything the caption relies on.
- Group with `subgraph id["Label"] ... end`; keep nesting to two levels.
- Keep clicks, links and HTML in labels out: hosts often strip them, and they
  turn the diagram into an executable surface.

## Styling that survives light and dark themes

- Let the host theme choose colours. Mark emphasis with structure first:
  stroke width and dashes, e.g. `classDef focus stroke-width:3px` then
  `class api focus`.
- When a fill is unavoidable, set the text colour in the same statement
  (`style api fill:#fde68a,stroke:#92400e,color:#111`) so text keeps contrast
  on both themes, and check the result in both.
- Colour encodes one dimension, named in the caption (`layout-and-style.md`).

## Check

Mermaid is not covered by `diagram_check.py`. Render it once where it will be
read (the destination's preview), confirm every node and edge label is visible
and unclipped, compare against the source of truth, and keep the text fallback
from `SKILL.md` beside it. A syntax error renders as an error box or raw text:
fix it rather than shipping it.
