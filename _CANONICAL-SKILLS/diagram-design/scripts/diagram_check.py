#!/usr/bin/env python3
"""Check an SVG or HTML diagram file for structural and readability defects.

Standard library only. Reads the file as data: nothing in it is executed,
fetched or rendered. One line per finding, exit 1 when any finding exists,
exit 0 when the file is clean, exit 2 on a usage error.

    python diagram_check.py diagram.svg [more.html ...] [--min-font 12]
    python diagram_check.py --selftest

Checks
  XML       an .svg file is not well-formed XML
  HTML      an .html file has stray or unclosed tags
  DOCTYPE   DOCTYPE or ENTITY declarations (not needed in a diagram, refused)
  NOSVG     no <svg> element to check
  VIEWBOX   an outer <svg> lacks a valid viewBox (four numbers, positive size)
  EXTERNAL  a resource the viewer would fetch: src/href on image, use, script,
            link, iframe, object, embed, source; CSS url(...) or @import with
            an http(s) or protocol-relative address. Plain <a href> links and
            data: URIs are allowed.
  DUPID     the same id on two elements
  EDGE      data-from / data-to / data-source / data-target naming no element id
  REF       href="#id" or url(#id) naming no element id
  FONT      text whose rendered size is below --min-font (default 12)
  OVERLAP   two <text> boxes with explicit x/y overlap; text marked
            aria-hidden="true" (itself or an ancestor) counts as decorative
            and is left out of this check only

Geometry is estimated, not rendered: a glyph is taken as 0.58 em wide, the box
runs 0.8 em above and 0.2 em below the baseline, ancestors may only translate
(text under scale, rotate, skew or matrix is skipped), and font sizes come from
the font-size attribute, inline style, simple CSS rules (tag, .class, #id,
tag.class) or inheritance, defaulting to 16. When the outer <svg> has a numeric
width and a viewBox, sizes are scaled to that width before the FONT check.
"""

import argparse
import os
import re
import sys
import tempfile
from html.parser import HTMLParser
from xml.etree import ElementTree

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "param", "source", "track", "wbr", "keygen"}
OPTIONAL_CLOSE = {"p", "li", "dt", "dd", "tr", "td", "th", "option", "optgroup",
                  "thead", "tbody", "tfoot", "colgroup", "caption", "rb", "rt",
                  "rp", "html", "head", "body"}
FETCHING = {"img", "image", "use", "script", "link", "iframe", "object",
            "embed", "source", "audio", "video", "track", "feimage"}
RESOURCE_ATTRS = ("src", "href", "xlink:href", "data", "poster", "srcset")
EDGE_ATTRS = ("data-from", "data-to", "data-source", "data-target")
REF_URL = re.compile(r"url\(\s*['\"]?#([^'\")\s]+)")
CSS_URL = re.compile(r"url\(\s*['\"]?((?:https?:)?//[^'\")\s]+)", re.I)
CSS_IMPORT = re.compile(r"@import\s+(?:url\()?\s*['\"]?([^'\";)\s]+)", re.I)
REMOTE = re.compile(r"^\s*(?:https?:|ftp:)?//", re.I)
NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
GLYPH_EM = 0.58


class Node:
    def __init__(self, tag, attrs, line, parent):
        self.tag, self.attrs, self.line, self.parent = tag, attrs, line, parent
        self.children, self.text = [], []


class TreeBuilder(HTMLParser):
    """Lenient tree with line numbers; records tag-balance problems."""

    def __init__(self, html_mode):
        super().__init__(convert_charrefs=True)
        self.html_mode = html_mode
        self.root = Node("#document", {}, 1, None)
        self.stack = [self.root]
        self.balance = []
        self.decls = []

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs}, self.getpos()[0], self.stack[-1])
        self.stack[-1].children.append(node)
        if not (self.html_mode and tag in VOID):
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs}, self.getpos()[0], self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        line = self.getpos()[0]
        if self.html_mode and tag in VOID:
            return
        names = [n.tag for n in self.stack[1:]]
        if tag not in names:
            self.balance.append((line, "stray </%s>" % tag))
            return
        while self.stack[-1].tag != tag:
            gone = self.stack.pop()
            if not (self.html_mode and gone.tag in OPTIONAL_CLOSE):
                self.balance.append((gone.line, "<%s> is never closed (closed implicitly by </%s> at line %d)"
                                     % (gone.tag, tag, line)))
        self.stack.pop()

    def handle_data(self, data):
        self.stack[-1].text.append(data)

    def handle_decl(self, decl):
        self.decls.append((self.getpos()[0], decl))

    def unknown_decl(self, data):
        if data.upper().startswith("CDATA["):
            self.stack[-1].text.append(data[6:])
        else:
            self.decls.append((self.getpos()[0], data))

    def close_all(self):
        for node in self.stack[1:]:
            if not (self.html_mode and node.tag in OPTIONAL_CLOSE):
                self.balance.append((node.line, "<%s> is never closed" % node.tag))


def walk(node):
    yield node
    for child in node.children:
        yield from walk(child)


def style_props(style):
    out = {}
    for part in style.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def parse_css(text):
    """Return [(kind, key, props)] for simple selectors only."""
    rules = []
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    for sel, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", text):
        props = style_props(body)
        for s in sel.split(","):
            s = s.strip()
            m = re.fullmatch(r"([a-zA-Z][\w-]*)?(?:([.#])([\w-]+))?", s)
            if not s or not m:
                continue
            rules.append((m.group(1), m.group(2), m.group(3), props))
    return rules


def css_value(node, prop, rules):
    inline = style_props(node.attrs.get("style", ""))
    if prop in inline:
        return inline[prop]
    best, rank = None, -1
    classes = node.attrs.get("class", "").split()
    for tag, kind, name, props in rules:
        if prop not in props or (tag and tag != node.tag):
            continue
        if kind == "#" and node.attrs.get("id") != name:
            continue
        if kind == "." and name not in classes:
            continue
        r = (100 if kind == "#" else 10 if kind == "." else 0) + (1 if tag else 0)
        if r >= rank:
            best, rank = props[prop], r
    if best is not None:
        return best
    return node.attrs.get(prop)


def inherited(node, prop, rules, default=None):
    while node is not None and node.tag != "#document":
        v = css_value(node, prop, rules)
        if v not in (None, "", "inherit"):
            return v
        node = node.parent
    return default


def to_px(value, default=16.0):
    if value is None:
        return default
    m = re.match(r"\s*(" + NUM + r")\s*(px|pt|em|rem|%)?\s*$", str(value))
    if not m:
        return default
    n, unit = float(m.group(1)), (m.group(2) or "px").lower()
    return n * {"px": 1.0, "pt": 4.0 / 3.0, "em": 16.0, "rem": 16.0, "%": 0.16}[unit]


def single_number(value):
    if value is None:
        return None
    m = re.fullmatch(r"\s*(" + NUM + r")(px)?\s*", value)
    return float(m.group(1)) if m else None


def offset(node):
    """Cumulative translate from ancestors; None if any other transform applies."""
    tx = ty = 0.0
    cur = node
    while cur is not None and cur.tag != "#document":
        if cur is not node and cur.tag == "svg" and cur.parent is not None and \
                any(a.tag == "svg" for a in ancestors(cur)):
            return None
        t = cur.attrs.get("transform", "").strip()
        if t:
            for name, args in re.findall(r"([a-zA-Z]+)\s*\(([^)]*)\)", t):
                if name != "translate":
                    return None
                nums = [float(x) for x in re.findall(NUM, args)]
                tx += nums[0] if nums else 0.0
                ty += nums[1] if len(nums) > 1 else 0.0
        cur = cur.parent
    return tx, ty


def ancestors(node):
    cur = node.parent
    while cur is not None:
        yield cur
        cur = cur.parent


def all_text(node, skip_positioned=False):
    parts = list(node.text)
    for child in node.children:
        if skip_positioned and child.tag == "tspan" and "x" in child.attrs and "y" in child.attrs:
            continue
        parts.append(all_text(child))
    return " ".join(" ".join(parts).split())


def outer_svgs(root):
    return [n for n in walk(root) if n.tag == "svg" and not any(a.tag == "svg" for a in ancestors(n))]


def svg_scale(svg):
    vb = [float(x) for x in re.findall(NUM, svg.attrs.get("viewbox", ""))]
    width = single_number(svg.attrs.get("width"))
    if len(vb) == 4 and vb[2] > 0 and width:
        return width / vb[2]
    return 1.0


def check_text(path, root, rules, min_font):
    findings, boxes = [], []
    for svg in outer_svgs(root):
        scale = svg_scale(svg)
        for node in walk(svg):
            if node.tag not in ("text", "tspan"):
                continue
            positioned = "x" in node.attrs and "y" in node.attrs
            if node.tag == "tspan" and not positioned:
                continue
            label = all_text(node, skip_positioned=True)
            if not label:
                continue
            size = to_px(inherited(node, "font-size", rules), 16.0)
            if size * scale < min_font:
                findings.append((node.line, "FONT", "text %r renders at %.1fpx, below the %gpx minimum"
                                 % (label[:40], size * scale, min_font)))
            x, y = single_number(node.attrs.get("x")), single_number(node.attrs.get("y"))
            if x is None or y is None:
                continue
            if any(n.attrs.get("aria-hidden") == "true" for n in [node] + list(ancestors(node))):
                continue  # decorative text (watermarks, numerals) may sit under labels
            off = offset(node)
            if off is None:
                continue
            x, y = x + off[0], y + off[1]
            width = len(label) * GLYPH_EM * size
            anchor = (inherited(node, "text-anchor", rules, "start") or "start").strip()
            left = x - width / 2 if anchor == "middle" else x - width if anchor == "end" else x
            base = (inherited(node, "dominant-baseline", rules, "") or "").strip()
            if base in ("middle", "central"):
                top = y - size / 2
            elif base in ("hanging", "text-before-edge"):
                top = y
            else:
                top = y - 0.8 * size
            boxes.append((node.line, label, left, top, left + width, top + size, id(svg)))
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if a[6] != b[6]:
                continue
            ox = min(a[4], b[4]) - max(a[2], b[2])
            oy = min(a[5], b[5]) - max(a[3], b[3])
            if ox > 1 and oy > 1:
                findings.append((b[0], "OVERLAP", "text %r overlaps text %r at line %d (estimated boxes)"
                                 % (b[1][:30], a[1][:30], a[0])))
    return findings


def check(path, min_font=12.0):
    """Return a list of (line, code, message) findings for one file."""
    raw = open(path, "rb").read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [(1, "ENCODING", "not UTF-8: %s" % exc)]
    is_svg = path.lower().endswith(".svg")
    findings = []

    if re.search(r"<!ENTITY", text, re.I) or (is_svg and re.search(r"<!DOCTYPE", text, re.I)):
        line = text[:re.search(r"<!(ENTITY|DOCTYPE)", text, re.I).start()].count("\n") + 1
        findings.append((line, "DOCTYPE", "DOCTYPE/ENTITY declaration; a diagram needs neither"))
    elif is_svg:
        try:
            ElementTree.fromstring(text)
        except ElementTree.ParseError as exc:
            findings.append((exc.position[0], "XML", "not well-formed XML: %s" % exc))

    builder = TreeBuilder(html_mode=not is_svg)
    builder.feed(text)
    builder.close()
    builder.close_all()
    if not is_svg:
        for line, msg in builder.balance:
            findings.append((line, "HTML", msg))
    root = builder.root
    nodes = list(walk(root))

    svgs = outer_svgs(root)
    if not svgs:
        findings.append((1, "NOSVG", "no <svg> element; draw the diagram as inline SVG"))
    for svg in svgs:
        vb = re.findall(NUM, svg.attrs.get("viewbox", ""))
        if len(vb) != 4 or float(vb[2]) <= 0 or float(vb[3]) <= 0:
            findings.append((svg.line, "VIEWBOX", "<svg> needs viewBox=\"minx miny width height\" with positive size"))

    css = " ".join(" ".join(n.text) for n in nodes if n.tag == "style")
    rules = parse_css(css)
    for n in nodes:
        if n.tag in FETCHING or n.tag == "link":
            for attr in RESOURCE_ATTRS:
                value = n.attrs.get(attr)
                if value and any(REMOTE.match(v.strip().split(" ")[0]) for v in value.split(",")):
                    findings.append((n.line, "EXTERNAL", "<%s %s=%r> loads a remote resource" % (n.tag, attr, value[:80])))
        style = n.attrs.get("style", "")
        for m in CSS_URL.finditer(style):
            findings.append((n.line, "EXTERNAL", "inline style url(%s) loads a remote resource" % m.group(1)[:80]))
    for m in CSS_URL.finditer(css):
        findings.append((_line_of(text, m.group(1)), "EXTERNAL", "CSS url(%s) loads a remote resource" % m.group(1)[:80]))
    for m in CSS_IMPORT.finditer(css):
        findings.append((_line_of(text, m.group(1)), "EXTERNAL", "CSS @import %s" % m.group(1)[:80]))

    ids = {}
    for n in nodes:
        i = n.attrs.get("id")
        if i:
            if i in ids:
                findings.append((n.line, "DUPID", "id %r already used at line %d" % (i, ids[i])))
            else:
                ids[i] = n.line
    for n in nodes:
        for attr in EDGE_ATTRS:
            v = n.attrs.get(attr)
            if v is not None and v.strip().lstrip("#") not in ids:
                findings.append((n.line, "EDGE", "%s=%r names no element id" % (attr, v)))
        for attr, v in n.attrs.items():
            if attr in ("href", "xlink:href") and v.startswith("#") and len(v) > 1 and n.tag != "a":
                if v[1:] not in ids:
                    findings.append((n.line, "REF", "%s=%r names no element id" % (attr, v)))
            for ref in REF_URL.findall(v or ""):
                if ref not in ids:
                    findings.append((n.line, "REF", "url(#%s) in %s names no element id" % (ref, attr)))

    findings.extend(check_text(path, root, rules, min_font))
    return sorted(findings, key=lambda f: (f[0], f[1]))


def _line_of(text, needle):
    pos = text.find(needle)
    return text[:pos].count("\n") + 1 if pos >= 0 else 1


GOOD_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 160" width="800"
     font-family="system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif" font-size="14">
  <title>Request flow</title>
  <defs><marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="8" markerHeight="8" orient="auto">
    <path d="M0,0 L10,5 L0,10 z"/></marker></defs>
  <style>.label { text-anchor: middle; dominant-baseline: middle; }</style>
  <g id="client" transform="translate(20,40)"><rect width="120" height="60" rx="6" fill="#eef" stroke="#334"/>
    <text class="label" x="60" y="30">Client</text></g>
  <g id="api" transform="translate(260,40)"><rect width="120" height="60" rx="6" fill="#eef" stroke="#334"/>
    <text class="label" x="60" y="30">API</text></g>
  <path id="e1" data-from="client" data-to="api" d="M140,70 L260,70" stroke="#334" marker-end="url(#arrow)"/>
  <text class="label" x="200" y="58" font-size="12">HTTPS</text>
  <text x="130" y="96" font-size="28" fill-opacity="0.08" text-anchor="end" aria-hidden="true">01</text>
</svg>
"""

BAD_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="400" height="160">
  <style>@import url("https://fonts.example.invalid/css2?family=Fancy");</style>
  <image href="https://images.example.invalid/logo.png" x="0" y="0" width="10" height="10"/>
  <g id="a"><text x="20" y="40" font-size="14">Overlapping label one</text></g>
  <g id="a"><text x="30" y="42" font-size="14">Overlapping label two</text></g>
  <path data-from="a" data-to="missing-node" d="M0,0 L10,10" marker-end="url(#nowhere)"/>
  <text x="300" y="150" font-size="7">tiny</text>
</svg>
"""

GOOD_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Flow</title>
<style>body { font-family: system-ui, sans-serif; background: #111; color: #eee; }</style></head>
<body><figure>
""" + GOOD_SVG + """<figcaption>Client calls the API over HTTPS.</figcaption>
</figure></body></html>
"""

BAD_HTML = """<!doctype html>
<html><head><link rel="stylesheet" href="https://fonts.example.invalid/css">
<script src="//cdn.example.invalid/lib.js"></script></head>
<body><div><span>unclosed span</div>
<p>no diagram here</em>
</body></html>
"""


def selftest():
    expect = {
        "good.svg": set(),
        "good.html": set(),
        "bad.svg": {"VIEWBOX", "EXTERNAL", "OVERLAP", "EDGE", "REF", "FONT", "DUPID"},
        "bad.html": {"HTML", "EXTERNAL", "NOSVG"},
    }
    samples = {"good.svg": GOOD_SVG, "bad.svg": BAD_SVG, "good.html": GOOD_HTML, "bad.html": BAD_HTML}
    failures = 0
    with tempfile.TemporaryDirectory(prefix="diagram_check_") as tmp:
        for name, body in samples.items():
            path = os.path.join(tmp, name)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
            codes = {code for _, code, _ in check(path)}
            ok = codes == expect[name]
            print("selftest %-9s %s  codes=%s" % (name, "PASS" if ok else "FAIL", ",".join(sorted(codes)) or "-"))
            failures += 0 if ok else 1
        malformed = os.path.join(tmp, "malformed.svg")
        with open(malformed, "w", encoding="utf-8", newline="\n") as fh:
            fh.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><g></svg>')
        codes = {code for _, code, _ in check(malformed)}
        ok = "XML" in codes
        print("selftest %-9s %s  codes=%s" % ("malformed", "PASS" if ok else "FAIL", ",".join(sorted(codes)) or "-"))
        failures += 0 if ok else 1
    print("selftest: %s" % ("ok" if not failures else "%d failure(s)" % failures))
    return 0 if not failures else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check SVG/HTML diagram files (standard library only).")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--min-font", type=float, default=12.0, help="minimum rendered font size in px (default 12)")
    ap.add_argument("--selftest", action="store_true", help="check built-in good and bad samples")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")  # labels may hold any script
    if args.selftest:
        return selftest()
    if not args.files:
        ap.print_usage(sys.stderr)
        return 2
    total = 0
    for path in args.files:
        if not os.path.isfile(path):
            print("%s: MISSING file not found" % path)
            total += 1
            continue
        findings = check(path, args.min_font)
        for line, code, msg in findings:
            print("%s:%d: %s %s" % (path, line, code, msg))
        if not findings:
            print("%s: ok" % path)
        total += len(findings)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
