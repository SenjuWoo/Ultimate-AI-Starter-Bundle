# Layout and style

Use while drawing any diagram, in any format. The goal is that a reader gets
the caption's answer in a few seconds and can trace every edge without
guessing.

## Correctness first

- Every node and edge exists in the source of truth (code, config, schema,
  spec). Read it before drawing; do not draw what the system "probably" has.
- One level of abstraction per diagram: services with services, classes with
  classes. A database table beside a whole service is a mixed level.
- Edge direction means one thing per diagram (caller to callee, or data flow)
  and the legend or caption says which.
- Name things with the project's glossary terms (`software-design`,
  `references/domain-modeling.md`).

## Layout

- One primary direction: left to right for flows and dependencies, top to
  bottom for hierarchies and sequences in time. Most edges follow it; a back
  edge is a visible exception (a loop, a retry), not an accident.
- Align nodes on a grid; equal spacing between peers; related nodes grouped in
  a labelled container (subgraph, boundary box) rather than by proximity alone.
- Minimise crossings: reorder nodes before adding bends. When two edges must
  cross, cross at right angles.
- Keep edges off node labels and off other edges' labels; route around boxes,
  never through them.
- Entry point top-left (or left), outcome bottom-right (or right).

## Labels

- Node labels are nouns from the glossary; edge labels are short verbs or the
  protocol ("reads", "HTTPS", "OrderPlaced").
- At most about five words per label. Longer explanation goes in a numbered
  note beside the diagram, referenced by number on the element.
- Labels sit inside their node or directly beside their edge, horizontal, never
  rotated, never overlapping another label or a line.
- Minimum rendered text size 12 px (the checker's default); 14 px or more for
  node names. Measure at the size the diagram is displayed, not in the editor.
- Units and versions in labels only when the question needs them.

## Colour and contrast

- Colour encodes one dimension (ownership, status, layer) and the legend says
  which. Everything else stays neutral.
- Never colour alone: pair it with a shape, line style (dashed for async or
  optional), icon or text label, so the diagram survives greyscale printing and
  colour-vision differences.
- Contrast: text against its background at least 4.5:1, large text (about
  18 px, or 14 px bold) and lines against their background at least 3:1.
- At most about five hues plus neutrals. One accent marks the focus of the
  question.

## Dark backgrounds

- Do not assume white. A diagram embedded in a dark-themed viewer with
  hard-coded black text or transparent background loses its text.
- Either give the diagram its own opaque background (a rect behind everything
  in SVG), or design both palettes: SVG/HTML via a `prefers-color-scheme`
  media query in the embedded `<style>`, lines and text via `currentColor`.
- On dark, lighten fills and keep strokes lighter than fills; pure white text
  on saturated fills often fails 4.5:1, so check it.
- Mermaid: see `mermaid.md` for styling that survives both themes.

## Signs that it should be split

Warning signs, not limits: a larger diagram is fine when every label is readable at its display size and every edge
can be traced. Otherwise split, or move to an overview plus detail diagrams:

- more than about 15-20 nodes, or about 25-30 edges;
- more than about 7 participants in a sequence diagram, or more than about 25
  messages;
- edges cross more than a handful of times after reordering;
- a reader needs to zoom or scroll to read text at the intended display size;
- it answers more than one question.

Split along the seams of the system (one diagram per bounded context, per
service, per flow), and keep ids and names identical across the set so
diagrams can be cross-referenced.

## Done when

Every element traces to the source, the caption states the answer, the text
fallback lists the same facts, the checker exits 0 for SVG/HTML, and the
rendered diagram was looked at on the background it will be shown on.
