# Standalone SVG and HTML

Use when the diagram must render without a Mermaid host, needs controlled
layout, or ships as a file (docs folder, report, release asset). Output is one
self-contained file with no network dependency: system fonts, inline styles,
no CDN scripts, no remote images. `scripts/diagram_check.py` enforces the
mechanical parts of this page.

## Skeleton

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400" width="800"
     role="img" aria-labelledby="t d"
     font-family="system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
     font-size="14">
  <title id="t">Checkout request flow</title>
  <desc id="d">Browser calls the API over HTTPS; the API queues the order.</desc>
  <style>
    svg { color: #3f3f46; }
    .bg { fill: #ffffff; }
    .node { fill: #f4f4f5; stroke: currentColor; }
    .label { fill: #18181b; text-anchor: middle; dominant-baseline: middle; }
    @media (prefers-color-scheme: dark) {
      svg { color: #d4d4d8; }
      .bg { fill: #18181b; }
      .node { fill: #27272a; }
      .label { fill: #fafafa; }
    }
  </style>
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5"
            markerWidth="8" markerHeight="8" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="currentColor"/>
    </marker>
  </defs>
  <rect class="bg" width="800" height="400"/>
  <g id="browser" transform="translate(40,160)">
    <rect class="node" width="160" height="64" rx="6"/>
    <text class="label" x="80" y="32">Browser</text>
  </g>
  <g id="api" transform="translate(320,160)">
    <rect class="node" width="160" height="64" rx="6"/>
    <text class="label" x="80" y="32">API service</text>
  </g>
  <path data-from="browser" data-to="api" d="M200,192 L320,192"
        stroke="currentColor" fill="none" marker-end="url(#arrow)"/>
</svg>
```

## Rules the checker reads

- **viewBox** on the outer `<svg>` (four numbers, positive size) so the diagram
  scales; add a numeric `width` for the intended display size, which the font
  check uses to compute rendered text size.
- **No external resources**: no `http(s)://` or `//` in `src`/`href` of
  `image`, `use`, `script`, `link`, `iframe`, `object`, `embed`, `source`, and
  none in CSS `url(...)` or `@import`. Embed small images as `data:` URIs or
  draw them. Plain `<a href>` links are allowed. The `xmlns` namespace value is
  an identifier, not a fetch.
- **Ids and edges**: every node gets a unique `id`; every edge carries
  `data-from` and `data-to` with the ids it connects. Every `href="#id"` and
  `url(#id)` (markers, gradients, clip paths) must resolve.
- **Text**: explicit `x`/`y` on each `<text>` (or positioned `<tspan>`),
  ancestors only translated, at least 12 px rendered. Decorative text that
  intentionally sits under labels (a faint numeral, a watermark) carries
  `aria-hidden="true"`.
- **Well-formed**: `.svg` must parse as XML with no DOCTYPE or ENTITY; `.html`
  must close every non-optional tag.

## Fonts

Use system stacks only; a web-font link is a network request and fails offline.

- Sans: `system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif`
- Mono (ids, code, ports): `ui-monospace, SFMono-Regular, Consolas, 'Liberation Mono', Menlo, monospace`

Text widths differ between these fonts; leave at least 20% spare width inside
boxes so a wider fallback font does not overflow.

## HTML wrapper

```html
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Checkout request flow</title>
<style>body { font-family: system-ui, sans-serif; margin: 2rem; }</style></head>
<body>
<figure>
  <!-- inline <svg> from the skeleton here -->
  <figcaption>Browser calls the API over HTTPS; the API queues the order.</figcaption>
</figure>
<ol><!-- text fallback: one item per node or edge --></ol>
</body></html>
```

The page needs no script. If interaction is genuinely required (toggling
layers), keep it inline and make the static state complete without it.

## Check

```
python scripts/diagram_check.py diagram.svg page.html
```

Exit 0 means no finding. Each finding is one line
`file:line: CODE message`; fix the cause, not the checker's input (do not mark
real labels `aria-hidden` to silence an overlap). Then open the file in a
browser on both light and dark settings and look (`visual-verification`).
