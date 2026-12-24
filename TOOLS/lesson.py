"""Drop lessons where they belong; record, verify and promote bundle lessons.

The everyday loop is the per-owner inbox (TOOLS/lesson_inbox.py): one file per
finding in the owner's `lesson-inbox/` folder, read and deleted by the owner's session.

    python TOOLS/lesson.py drop <owner-id|project path> --title "..." [--kind <label>] \\
        --target <what it concerns> --says "..." --better "..." \\
        --confidence high|medium|low --why "..." --evidence "..." [--found-in "..."] [--agent "..."]
    python TOOLS/lesson.py inbox [<owner-id|project path>] [--json]   # no owner: every owner found
    python TOOLS/lesson.py done <owner>/lesson-inbox/<file>.md --into "<file or commit>"   # or "rejected: why"

The ledger below (LESSONS.md) keeps the bundle's verified and rejected history.

A lesson is an observation, not a skill. `add` records it as `observed`; only a
machine-checkable evidence record can make it `verified`; only `verified` can be
`promoted` into the bundle. That order is the guard against a weaker model's
guess steering a stronger one.

    python TOOLS/lesson.py add --title "..." [--scope bundle|forge:<owner>] [--evidence "..."]
    python TOOLS/lesson.py verify L001 --evidence "cmd:<command> @ <sha> exit=0"
    python TOOLS/lesson.py promote L001 --to _CANONICAL-SKILLS/<skill>/SKILL.md
    python TOOLS/lesson.py reject L001 --why "..."
    python TOOLS/lesson.py list [--status observed|verified|promoted|rejected]

Evidence forms (the tool never runs the command):
    file:<path>                         the path exists under the root
    cmd:<command> @ <sha> exit=0        <sha> is an ancestor of HEAD
"""

from __future__ import annotations

import argparse
import datetime
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = "LESSONS.md"
HEADER = """# Lessons

Durable, evidence-backed lessons from real work. A promoted lesson also lives in
the skill or reference it names; an unverified guess never does.

Status: `observed` (seen once, not reproduced) -> `verified` (evidence recorded)
-> `promoted` (merged into the bundle) or `rejected` (tried, wrong - keep the
reason so it is not retried).

| ID | Date | Scope | Lesson | Evidence | Status | Promoted to |
|---|---|---|---|---|---|---|
"""
STATUSES = ("observed", "verified", "promoted", "rejected")
ROW = re.compile(r"^\|\s*(L\d+)\s*\|(.*)\|\s*$")


class LessonError(Exception):
    pass


def _root(arg: str | None) -> Path:
    return Path(arg).resolve() if arg else ROOT


def _clean(text: str) -> str:
    return str(text or "").replace("|", "/").replace("\r", " ").replace("\n", " ").strip()


def load(root: Path) -> list[dict]:
    path = root / LEDGER
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        m = ROW.match(line)
        if not m:
            continue
        cells = [c.strip() for c in m.group(2).split("|")]
        if len(cells) < 6:
            continue
        rows.append({"id": m.group(1), "date": cells[0], "scope": cells[1], "lesson": cells[2],
                     "evidence": cells[3], "status": cells[4], "to": cells[5]})
    return rows


def _format_row(r: dict) -> str:
    return f"| {r['id']} | {r['date']} | {r['scope']} | {r['lesson']} | {r['evidence']} | {r['status']} | {r['to']} |"


def _is_full_row(line: str) -> str | None:
    """The lesson ID when `line` is a complete ledger row, else None."""
    m = ROW.match(line)
    if not m or len(m.group(2).split("|")) < 6:
        return None
    return m.group(1)


def save(root: Path, rows: list[dict]) -> None:
    """Round-trip the ledger: rewrite full rows in place, append new ones after the
    last row, and keep every other line (notes, short rows, extra sections) as is."""
    path = root / LEDGER
    if not path.is_file():
        path.write_text(HEADER + "".join(_format_row(r) + "\n" for r in rows),
                        encoding="utf-8", newline="\n")
        return
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    # load() yields exactly the lines _is_full_row accepts, in file order, so the
    # i-th full-row line is rows[i] (duplicate IDs included); rows[n:] are new.
    out: list[str] = []
    last_row = -1
    index = 0
    for line in lines:
        if _is_full_row(line) is None or index >= len(rows):
            out.append(line)
            continue
        out.append(_format_row(rows[index]))
        index += 1
        last_row = len(out) - 1
    new = [_format_row(r) for r in rows[index:]]
    if new:
        if last_row < 0:
            # No table yet in a hand-written file: add the table header, then the rows.
            if out and out[-1].strip():
                out.append("")
            out += HEADER.splitlines()[-2:]
            last_row = len(out) - 1
        out[last_row + 1:last_row + 1] = new
    body = eol.join(out) + (eol if text.endswith(("\n", "\r")) or new else "")
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + body.encode("utf-8"))


def ledger_ids(root: Path) -> list[str]:
    """Every L-number in the ledger, including short rows load() skips."""
    path = root / LEDGER
    if not path.is_file():
        return []
    return [m.group(1) for m in map(ROW.match, path.read_text(encoding="utf-8-sig").splitlines()) if m]


def next_id(rows: list[dict], extra: list[str] | tuple = ()) -> str:
    n = max([int(r["id"][1:]) for r in rows] + [int(i[1:]) for i in extra], default=0) + 1
    return f"L{n:03d}"


def evidence_ok(evidence: str, root: Path) -> tuple[bool, str]:
    ev = evidence.strip()
    if ev.startswith("file:"):
        rel = ev[5:].strip()
        return ((root / rel).exists(), f"artifact {rel} exists" if (root / rel).exists() else f"missing {rel}")
    m = re.match(r"^cmd:(.+) @ ([0-9a-fA-F]{7,40}) exit=0$", ev)
    if not m:
        return False, "expected file:<path> or cmd:<command> @ <sha> exit=0"
    sha = m.group(2)
    try:
        out = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", sha, "HEAD"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"git unavailable: {exc}"
    if out.returncode != 0:
        return False, f"{sha} is not an ancestor of HEAD"
    return True, f"command recorded at {sha[:12]}"


def find(rows: list[dict], lid: str) -> dict:
    for r in rows:
        if r["id"].lower() == lid.lower():
            return r
    raise LessonError(f"no lesson {lid}")


def cmd_add(a) -> int:
    root = _root(a.root)
    scope = a.scope.strip() or "bundle"
    if scope.startswith("forge:"):
        owner = scope.split(":", 1)[1]
        report = root / "TOOLS" / "field_report.py"
        args = [sys.executable, str(report), owner, "--title", a.title]
        if a.evidence and a.evidence != "-":
            args += ["--actual", a.evidence]
        done = subprocess.run(args, capture_output=True, text=True)
        sys.stdout.write(done.stdout + done.stderr)
        return done.returncode
    rows = load(root)
    lid = next_id(rows, ledger_ids(root))
    rows.append({"id": lid, "date": datetime.date.today().isoformat(), "scope": scope,
                 "lesson": _clean(a.title), "evidence": _clean(a.evidence or "-"),
                 "status": "observed", "to": "-"})
    save(root, rows)
    print(f"{lid} observed: {a.title}")
    print("next: reproduce it, then verify with file:<path> or cmd:<command> @ <sha> exit=0")
    return 0


def cmd_verify(a) -> int:
    root = _root(a.root)
    rows = load(root)
    row = find(rows, a.id)
    if row["status"] in ("promoted", "rejected"):
        raise LessonError(f"{row['id']} is {row['status']}; it cannot be re-verified")
    ok, note = evidence_ok(a.evidence, root)
    if not ok:
        raise LessonError(f"evidence rejected: {note}")
    row["evidence"] = _clean(a.evidence)
    row["status"] = "verified"
    save(root, rows)
    print(f"{row['id']} verified ({note})")
    return 0


def cmd_promote(a) -> int:
    root = _root(a.root)
    rows = load(root)
    row = find(rows, a.id)
    if row["status"] != "verified":
        raise LessonError(f"{row['id']} is {row['status']}; only a verified lesson can be promoted")
    row["status"] = "promoted"
    row["to"] = _clean(a.to)
    save(root, rows)
    print(f"{row['id']} promoted -> {a.to}")
    return 0


def cmd_reject(a) -> int:
    root = _root(a.root)
    rows = load(root)
    row = find(rows, a.id)
    row["status"] = "rejected"
    row["to"] = "rejected: " + _clean(a.why)
    save(root, rows)
    print(f"{row['id']} rejected: {a.why}")
    return 0


def cmd_list(a) -> int:
    rows = load(_root(a.root))
    if a.status:
        rows = [r for r in rows if r["status"] == a.status]
    if not rows:
        print("no lessons")
        return 0
    for r in rows:
        print(f"{r['id']}  {r['status']:<9} {r['scope']:<14} {r['lesson']}")
    return 0


def cmd_drop(a) -> int:
    import lesson_inbox
    result = lesson_inbox.drop(a.owner, a.kind, a.title, target=a.target, says=a.says, better=a.better,
                               confidence=a.confidence, why=a.why, evidence=a.evidence,
                               found_in=a.found_in, agent=a.agent, force=a.force,
                               bundle_root=str(_root(a.root)) if a.owner == "bundle" else None)
    print(f"{result['state']}: {result['path']}")
    if result.get("root_note"):
        # A registry id: say which root was chosen and why (a path given is used as is).
        print(f"root: {result['root_note']}")
    return 0


def _all_owners() -> tuple[list[str], dict | None]:
    """(every owner id, the registry they came from): one load serves every owner's lookup."""
    try:
        import companion_registry
        data = companion_registry.load()
        return ["bundle", *sorted(data["companions"])], data
    except Exception:  # noqa: BLE001 - a broken registry must not hide the bundle's own inbox
        return ["bundle"], None


def cmd_init(a) -> int:
    """Create lesson-inbox/ (README + local git exclude) for one owner or every owner found."""
    import lesson_inbox
    root = _root(a.root)
    owners, data = ([a.owner], None) if a.owner else _all_owners()
    # An installed copy of this tool sits in the state folder, not in the pack:
    # the bundle's inbox belongs in the checkout the install record names.
    pack = root
    if not (root / "BUNDLED-TOOLS" / "CATALOG.json").is_file():
        pack = None
        try:
            import upstream_watch
            found = upstream_watch.find_bundle_root()
            pack = Path(found) if found else None
        except Exception:  # noqa: BLE001 - no pack on this machine: skip the bundle's own inbox
            pack = None
    failed = 0
    for owner in owners:
        try:
            if owner == "bundle" and pack is None:
                raise LessonError("no bundle checkout on this machine")
            label, where = lesson_inbox.resolve_root(owner, data, bundle_root=str(pack) if owner == "bundle" else None)
            state = lesson_inbox.ensure(where)
        except Exception as exc:  # noqa: BLE001 - an owner not on this machine is skipped, not fatal
            if a.owner:
                raise LessonError(str(exc))
            failed += 1
            continue
        if state != "present" or not a.quiet:
            print(f"{label:<22} {state:<8} {where / lesson_inbox.DIR}")
    if failed and not a.quiet:
        print(f"{failed} owner(s) not on this machine: skipped")
    return 0


def cmd_inbox(a) -> int:
    import json
    import lesson_inbox
    root = _root(a.root)
    owners, data = ([a.owner], None) if a.owner else _all_owners()
    rows = []
    for owner in owners:
        try:
            rows += lesson_inbox.inbox(owner, data, bundle_root=str(root) if owner == "bundle" else None)
        except Exception as exc:  # noqa: BLE001 - an owner not on this machine is skipped, not fatal
            if a.owner:
                raise LessonError(str(exc))
    if a.json:
        print(json.dumps(rows, indent=1))
        return 0
    if not rows:
        print("no open lessons")
        return 0
    for r in rows:
        print(f"{r['owner']:<18} {r.get('kind', '?'):<8} {r.get('confidence', '?').split(' ')[0]:<6} "
              f"{r.get('recorded', '')[:16]}  {r['title']}")
        print(f"{'':<18} {r['path']}")
    return 0


def cmd_done(a) -> int:
    import lesson_inbox
    result = lesson_inbox.done(a.path, a.into)
    print(f"deleted: {result['deleted']} -> {result['into']}")
    return 0


def cmd_index(a) -> int:
    """Emit a compact cue-indexed summary of LESSONS.md + open lesson-inbox/ items."""
    import json
    import lesson_inbox

    root = _root(a.root)
    entries: list[dict] = []
    for r in load(root):
        if r["status"] == "rejected" and not a.include_rejected:
            continue
        entries.append({
            "id": r["id"],
            "cue": r["lesson"][:100],
            "kind": r["scope"],
            "confidence": "ledger",
            "status": r["status"],
            "target": r["to"] if r["to"] != "-" else r["evidence"],
        })
    inbox_dir = root / "lesson-inbox"
    if inbox_dir.is_dir():
        for item in lesson_inbox.inbox("bundle", bundle_root=str(root)):
            entries.append({
                "id": Path(item["path"]).stem[:28],
                "cue": item.get("title", "")[:100],
                "kind": item.get("kind", "?"),
                "confidence": str(item.get("confidence", "?")).split(" ")[0],
                "status": "inbox",
                "target": item.get("target") or item.get("path", ""),
            })
    if a.json:
        print(json.dumps(entries, indent=1))
        return 0
    if not entries:
        print("no indexed lessons")
        return 0
    lines = ["| ID | Cue | Kind | Confidence | Status | Target |", "|---|---|---|---|---|---|"]
    for e in entries:
        lines.append(
            f"| {e['id']} | {_clean(e['cue'])} | {_clean(e['kind'])} | "
            f"{_clean(e['confidence'])} | {_clean(e['status'])} | {_clean(e['target'])} |"
        )
    text = "\n".join(lines) + "\n"
    if a.write:
        out_path = root / "lesson-inbox" / "INDEX.md" if inbox_dir.is_dir() else root / "LESSONS-INDEX.md"
        out_path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {len(entries)} cue(s) -> {out_path}")
    else:
        print(text, end="")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Drop, read and close lessons; record bundle lessons")
    ap.add_argument("--root", default=None, help="bundle root (default: this checkout)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("add"); p.add_argument("--title", required=True)
    p.add_argument("--scope", default="bundle"); p.add_argument("--evidence", default="-")
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("verify"); p.add_argument("id"); p.add_argument("--evidence", required=True)
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("promote"); p.add_argument("id"); p.add_argument("--to", required=True)
    p.set_defaults(fn=cmd_promote)

    p = sub.add_parser("reject"); p.add_argument("id"); p.add_argument("--why", required=True)
    p.set_defaults(fn=cmd_reject)

    p = sub.add_parser("list"); p.add_argument("--status", choices=STATUSES)
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("drop", help="one finding, one file, in the owner's lesson-inbox/ folder")
    p.add_argument("owner", help="'bundle', a companion registry id, or a project directory")
    p.add_argument("--kind", default="finding",
                   help="optional one-word label for the owner's triage; never limits what may be reported")
    p.add_argument("--title", required=True)
    p.add_argument("--target", default="", help="what the lesson concerns: a skill, file, command, doc, tool or the project itself")
    p.add_argument("--says", default="", help="what the guidance says or does now, if it says anything")
    p.add_argument("--better", default="", help="what the next agent should know or do, and how")
    p.add_argument("--confidence", default="medium", choices=("high", "medium", "low"))
    p.add_argument("--why", default="", help="why you are that confident")
    p.add_argument("--evidence", default="", help="command and result, or a file; required for high")
    p.add_argument("--found-in", "--found-while", default="", help="the task you were doing")
    p.add_argument("--agent", default="", help="app and model, e.g. 'Claude Code Opus 5.5'")
    p.add_argument("--force", action="store_true", help="write a new file even if a matching lesson is open")
    p.set_defaults(fn=cmd_drop)

    p = sub.add_parser("init", help="create lesson-inbox/ with its README (git-excluded) for one owner or every owner found")
    p.add_argument("owner", nargs="?", help="registry id or project folder; omit for every owner found")
    p.add_argument("--quiet", action="store_true", help="print only what was created")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("inbox", help="open lessons of one owner, or of every owner found")
    p.add_argument("owner", nargs="?"); p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_inbox)

    p = sub.add_parser("done", help="delete a lesson once folded in or rejected")
    p.add_argument("path"); p.add_argument("--into", default="folded in", help="where it was folded in, or 'rejected: why'")
    p.set_defaults(fn=cmd_done)

    p = sub.add_parser("index", help="compact cue-indexed summary of LESSONS.md + open lesson-inbox/")
    p.add_argument("--json", action="store_true")
    p.add_argument("--include-rejected", action="store_true")
    p.add_argument("--write", action="store_true", help="write INDEX.md inside lesson-inbox/ (or LESSONS-INDEX.md)")
    p.set_defaults(fn=cmd_index)

    a = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        return a.fn(a)
    except (LessonError, ValueError) as exc:
        print(f"lesson: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
