#!/usr/bin/env python3
"""Create, scan, check and stamp a project's PROJECT-MAP.md.

PROJECT-MAP.md is the structural map an agent reads before exploring a codebase:
entry points, file roles, who calls or loads what, commands and edit targets.
It is not a status log (STATE.md) or a task list (PLAN.md).

    uabs map init  [--root DIR]                 create the map, prefilled from a scan
    uabs map scan  [--root DIR] [--json]        quick inventory to help fill it
    uabs map check [--root DIR] [--strict]      verify content, paths and coverage
    uabs map stamp [--root DIR]                 record today and the git SHA

`check` fails while a prefilled row still says "unverified" or a core section is
empty. In a Git project it also compares the stamped commit with HEAD.

Exit codes: 0 ok; 1 the map needs repair (or init refused an existing file);
2 no PROJECT-MAP.md yet (run `uabs map init`).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

MAP_NAME = "PROJECT-MAP.md"
REQUIRED_SECTIONS = ("Entry points", "File map", "Wiring", "Commands", "Edit here")
# A one-file project can have no wiring; it cannot have no files or commands.
FILLED_SECTIONS = ("Entry points", "File map", "Commands")
UNVERIFIED = "unverified"
IGNORE_TOP = {
    ".git", ".hg", ".svn", "node_modules", "venv", ".venv", "env", "__pycache__",
    "dist", "build", "out", "target", "artifacts", ".pytest_cache", ".ruff_cache",
    ".mypy_cache", ".tox", ".next", ".cache", "_project-template", "coverage",
}
MANIFEST_NAMES = (
    "package.json", "pyproject.toml", "Cargo.toml", "go.mod", "pom.xml",
    "build.gradle", "Makefile", "CMakeLists.txt", "setup.py", "setup.cfg",
)
MANIFEST_NAMES_FOLDED = {name.casefold() for name in MANIFEST_NAMES}
SOURCE_EXTS = {
    ".py", ".ps1", ".psm1", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".cs", ".c", ".h", ".cpp", ".hpp", ".rs", ".go", ".java", ".kt", ".lua",
    ".gd", ".sh", ".bat", ".cmd", ".sql", ".rb", ".php", ".swift",
}


def template_path() -> Path | None:
    """The bundle template beside this script, or through UABS_PACK_ROOT."""
    candidates = [Path(__file__).resolve().parent.parent / "PROJECT-TEMPLATE" / MAP_NAME]
    pack = os.environ.get("UABS_PACK_ROOT")
    if pack:
        candidates.append(Path(pack) / "PROJECT-TEMPLATE" / MAP_NAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def normalize_heading(text: str) -> str:
    return " ".join(text.strip().lower().split())


def read_map(root: Path) -> tuple[Path, str | None]:
    path = root / MAP_NAME
    if not path.is_file():
        return path, None
    return path, path.read_text(encoding="utf-8-sig", errors="replace")


def parse_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        heading = re.match(r"^##\s+(.+?)\s*$", line)
        if heading:
            current = normalize_heading(heading.group(1))
            sections.setdefault(current, [])
            continue
        if line.startswith("# ") and current is None:
            continue
        if current is not None:
            sections[current].append(line)
    return sections


def split_row(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    cells, buf, escaped = [], [], False
    for ch in body:
        if escaped:
            buf.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "|":
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    cells.append("".join(buf).strip())
    return cells


def table_rows(lines: list[str]) -> list[tuple[list[str], list[str]]]:
    """Return (header, row) pairs for Markdown tables in a section."""
    header: list[str] | None = None
    out: list[tuple[list[str], list[str]]] = []
    for raw in lines:
        line = raw.strip()
        if not line.startswith("|"):
            header = None
            continue
        cells = split_row(line)
        if header is None:
            header = cells
            continue
        if all(re.fullmatch(r":?-{2,}:?", cell.replace(" ", "")) for cell in cells if cell):
            continue
        out.append((header, cells))
    return out


def _column(header: list[str], wanted: tuple[str, ...], fallback: int) -> int:
    for index, name in enumerate(header):
        low = name.lower()
        if any(word in low for word in wanted):
            return index
    return min(fallback, max(0, len(header) - 1))


def _candidate_paths(cell: str) -> list[str]:
    spans = re.findall(r"`([^`]+)`", cell)
    if not spans:
        plain = cell.strip()
        if re.fullmatch(r"[\w./\\-]+", plain) and plain not in ("-", "—", ""):
            spans = [plain]
    return spans


def _path_exists(root: Path, value: str) -> tuple[bool, bool]:
    """Return (is_path_reference, exists). Skip placeholders, globs and URLs."""
    value = value.strip()
    if not value or value in ("-", "—"):
        return False, True
    if "://" in value or value.startswith(("cmd:", "http", "~", "$", "%")):
        return False, True
    if any(ch in value for ch in "<>{}*?|"):
        return False, True
    value = re.sub(r":\d+(?::\d+)?$", "", value)
    value = value.strip("` ")
    if not value or " " in value and not re.search(r"\.\w+$|[/\\]$", value):
        return False, True
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    return True, candidate.exists()


def git_output(root: Path, *args: str, stdin: str | None = None) -> str | None:
    """Text of a read-only Git command, or None when Git or the repo is absent."""
    try:
        done = subprocess.run(["git", "--no-optional-locks", "-C", str(root), *args], input=stdin,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    # check-ignore answers 1 for "nothing is ignored".
    return done.stdout if done.returncode == 0 or (args[0] == "check-ignore" and done.returncode == 1) else None


def _wiring_paths(cell: str) -> list[str]:
    """Backticked spans that name a file or folder; bare names there are often functions or keys."""
    return [span for span in re.findall(r"`([^`]+)`", cell)
            if re.search(r"[/\\]", span) and " " not in span and not span.startswith(("/", "@"))
            and re.search(r"(\.\w{1,8}|[/\\])$", span)]


def _command_scripts(line: str) -> list[str]:
    """Script files a command line starts."""
    words = [word.strip("`'\"(),;") for word in line.split()]
    return [word for word in words if Path(word).suffix.lower() in SOURCE_EXTS
            and not word.startswith((".", "-", "/")) or re.match(r"^\.[/\\][\w./\\-]+\.\w+$", word)]


def _is_blank(cell: str) -> bool:
    return cell.strip("` ") in ("", "-", "—", "…", "...")


def is_filled(lines: list[str]) -> bool:
    """False while a section holds only the template's text, dashes and empty labels."""
    if any(not all(_is_blank(cell) for cell in cells) for _, cells in table_rows(lines)):
        return True
    fenced = False
    for raw in lines:
        line = raw.strip()
        if line.startswith("```"):
            fenced = not fenced
        elif fenced and line:
            return True
        elif re.match(r"^(?:[-*+]|\d+\.)\s+", line):
            item = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", line)
            if not _is_blank(item) and not re.fullmatch(r"[^:`]+:", item):
                return True
    return False


def unverified_rows(sections: dict[str, list[str]]) -> int:
    """Rows `init` guessed from the file names and nobody has confirmed."""
    count = 0
    for lines in sections.values():
        count += sum(any(cell == UNVERIFIED for cell in cells) for _, cells in table_rows(lines))
        count += sum(line.rstrip().endswith("(" + UNVERIFIED + ")") for line in lines)
    return count


def structure_drift(root: Path, text: str) -> dict | None:
    """Files added, removed or renamed since the stamped commit; None without a usable stamp."""
    stamp_line = last_verified(text) or ""
    match = re.search(r"@\s*([0-9a-f]{7,40})\b", stamp_line)
    if not match or git_output(root, "rev-parse", "--verify", "HEAD") is None:
        return None
    sha = match.group(1)
    out = git_output(root, "diff", "--name-status", "--no-renames", "--diff-filter=AD", "-z", "--relative", sha + "..HEAD")
    if out is None:
        return {"sha": sha, "known": False, "added": [], "removed": [], "uncovered": []}
    fields = out.split("\0")
    added = [name for state, name in zip(fields[0::2], fields[1::2]) if state == "A" and name != MAP_NAME]
    removed = [name for state, name in zip(fields[0::2], fields[1::2]) if state == "D"]
    flat = text.replace("\\", "/")

    def covered(name: str) -> bool:
        parts = name.split("/")
        if any(part.startswith(".") or part.casefold() in IGNORE_TOP for part in parts):
            return True
        if parts[-1] in flat:
            return True
        return any("/".join(parts[:depth]) + "/" in flat and
                   re.search(r"(?<![\w/.-])" + re.escape("/".join(parts[:depth])) + r"/(?![\w.<*-])", flat)
                   for depth in range(1, len(parts)))
    return {"sha": sha, "known": True, "added": added, "removed": removed,
            "uncovered": [name for name in added if not covered(name)]}


def validate_paths(root: Path, sections: dict[str, list[str]]) -> list[dict[str, str]]:
    broken: list[dict[str, str]] = []
    for header, cells in table_rows(sections.get("wiring", [])):
        for cell in cells:
            for value in _wiring_paths(cell):
                is_ref, exists = _path_exists(root, value)
                if is_ref and not exists:
                    broken.append({"section": "wiring", "path": value, "row": cells[0][:80]})
    names: set[str] | None = None
    for line in sections.get("commands", []):
        for value in _command_scripts(line):
            is_ref, exists = _path_exists(root, value)
            if not is_ref or exists:
                continue
            if names is None:   # a command may start in a subfolder
                names = {item.name.casefold() for item in walk_files(root)}
            if Path(value.replace("\\", "/")).name.casefold() not in names:
                broken.append({"section": "commands", "path": value, "row": line.strip()[:80]})
    checks = (
        ("entry points", ("path", "entry"), 0),
        ("file map", ("path", "file"), 0),
        ("edit here", ("edit", "file", "path"), 1),
    )
    for section_name, wanted, fallback in checks:
        lines = sections.get(section_name, [])
        for header, cells in table_rows(lines):
            column = _column(header, wanted, fallback)
            if column >= len(cells):
                continue
            for value in _candidate_paths(cells[column]):
                is_ref, exists = _path_exists(root, value)
                if is_ref and not exists:
                    broken.append({
                        "section": section_name,
                        "path": value,
                        "row": cells[0][:80],
                    })
    return broken


def top_level_entries(root: Path) -> list[str]:
    """Top-level names a map has to mention; what Git ignores is local to one PC."""
    items = [item for item in sorted(root.iterdir(), key=lambda p: p.name.lower())
             if not item.name.startswith(".") and item.name.casefold() not in IGNORE_TOP]
    ignored: set[str] = set()
    if items:
        out = git_output(root, "check-ignore", "-z", "--stdin",
                         stdin="\0".join(item.name for item in items) + "\0")
        ignored = set(out.split("\0")) if out else set()
    return [item.name + ("/" if item.is_dir() else "") for item in items if item.name not in ignored]


def unmapped_entries(root: Path, text: str) -> list[str]:
    return [name for name in top_level_entries(root)
            if name.rstrip("/") != MAP_NAME and name.rstrip("/") not in text]


def last_verified(text: str) -> str | None:
    match = re.search(r"(?im)^\s*Last verified:\s*(.+?)\s*$", text)
    return match.group(1).strip() if match else None


def check(root: Path, strict: bool = False, max_lines: int = 250,
          max_age_days: int = 0) -> tuple[int, dict]:
    path, text = read_map(root)
    result: dict = {
        "root": str(root), "map": str(path), "status": "ok",
        "lines": 0, "missing_sections": [], "broken_paths": [],
        "unmapped": [], "warnings": [], "errors": [], "last_verified": None,
        "empty_sections": [], "unverified_rows": 0, "drift": None,
    }
    if text is None:
        result["status"] = "missing_map"
        result["errors"].append(f"{MAP_NAME} does not exist; run `uabs map init --root .`")
        return 2, result
    result["lines"] = len(text.splitlines())
    result["last_verified"] = last_verified(text)
    sections = parse_sections(text)
    present = {normalize_heading(name) for name in sections}
    missing = [name for name in REQUIRED_SECTIONS if normalize_heading(name) not in present]
    result["missing_sections"] = missing
    if missing:
        result["errors"].append("missing required section(s): " + ", ".join(missing))
    empty = [name for name in FILLED_SECTIONS
             if normalize_heading(name) in present and not is_filled(sections[normalize_heading(name)])]
    result["empty_sections"] = empty
    if empty:
        result["errors"].append("section(s) not filled in yet: " + ", ".join(empty))
    result["unverified_rows"] = unverified_rows(sections)
    if result["unverified_rows"]:
        result["errors"].append(f"{result['unverified_rows']} row(s) from `uabs map init` still say "
                                f"{UNVERIFIED}: read the file, write its role, or delete the row")
    if "<" in (result["last_verified"] or ""):
        result["errors"].append("Last verified is still the template text; run `uabs map stamp --root .` after reading the code")
    broken = validate_paths(root, sections)
    result["broken_paths"] = broken
    for item in broken:
        result["errors"].append(f"{item['section']}: path not found: {item['path']}")
    unmapped = unmapped_entries(root, text)
    result["unmapped"] = unmapped
    if unmapped:
        message = "top-level entries not mentioned in the map: " + ", ".join(unmapped)
        if strict:
            result["errors"].append(message)
        else:
            result["warnings"].append(message)
    drift = result["drift"] = structure_drift(root, text)
    if drift and not drift["known"]:
        result["warnings"].append(f"the stamped commit {drift['sha']} is not in this clone, so changes since then were not compared")
    elif drift and (drift["added"] or drift["removed"]):
        uncovered = drift["uncovered"]
        message = (f"since the stamp ({drift['sha']}) {len(drift['added'])} file(s) were added and "
                   f"{len(drift['removed'])} removed")
        if uncovered:
            shown = ", ".join(uncovered[:8]) + (f" and {len(uncovered) - 8} more" if len(uncovered) > 8 else "")
            message += "; the map mentions neither these files nor their folders: " + shown
            (result["errors"] if strict else result["warnings"]).append(message)
        else:
            result["warnings"].append(message + "; confirm the rows still hold, then run `uabs map stamp --root .`")
    if result["lines"] > max_lines:
        message = f"{result['lines']} lines exceeds the {max_lines}-line budget; move detail into code links"
        result["warnings"].append(message)
        if strict:
            result["errors"].append(message)
    verified = result["last_verified"]
    if verified and max_age_days > 0:
        match = re.match(r"(\d{4}-\d{2}-\d{2})", verified)
        if match:
            try:
                age = (date.today() - date.fromisoformat(match.group(1))).days
                if age > max_age_days:
                    result["warnings"].append(
                        f"Last verified is {age} days old ({max_age_days} allowed); re-check the map")
            except ValueError:
                result["warnings"].append("Last verified date is not YYYY-MM-DD")
    if result["errors"]:
        result["status"] = "errors"
        return 1, result
    return 0, result


def walk_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if not d.startswith(".") and d.casefold() not in IGNORE_TOP)
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            found.append(Path(dirpath) / name)
    return found


def scan(root: Path, max_files: int = 200) -> dict:
    files = walk_files(root)
    counts: dict[str, int] = {}
    for item in files:
        suffix = item.suffix.lower() or "(none)"
        counts[suffix] = counts.get(suffix, 0) + 1
    largest = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:12]
    entries = sorted({item.relative_to(root).parts[0] for item in files})
    candidates = [str(item.relative_to(root)).replace("\\", "/") for item in files
                  if item.name.casefold() in ("readme.md", "start-here.bat") or
                  item.name.casefold() in MANIFEST_NAMES_FOLDED or
                  re.match(r"^(main|index|app|cli|server)\.[^.]+$", item.name, re.I)]
    tests = [str(item.relative_to(root)).replace("\\", "/") for item in files
             if "test" in item.parts or item.name.startswith("test_")][:max_files]
    manifests = [str(item.relative_to(root)).replace("\\", "/") for item in files
                 if item.name.casefold() in MANIFEST_NAMES_FOLDED]
    return {
        "root": str(root), "files": len(files), "top_level": top_level_entries(root),
        "top_entries": entries, "extensions": [{"ext": e, "count": n} for e, n in largest],
        "manifests": manifests, "entry_candidates": candidates[:max_files],
        "test_candidates": tests[:max_files], "map_exists": (root / MAP_NAME).is_file(),
    }


def print_scan(data: dict) -> None:
    print(f"Project scan: {data['root']}")
    print(f"Files (ignored build/vendor folders skipped): {data['files']}")
    print("Top-level entries: " + (", ".join(data["top_level"]) or "none"))
    print("Counts by extension: " + ", ".join(f"{row['ext']}={row['count']}" for row in data["extensions"]))
    if data["manifests"]:
        print("Manifests: " + ", ".join(data["manifests"]))
    if data["entry_candidates"]:
        print("Entry candidates: " + ", ".join(data["entry_candidates"]))
    if data["test_candidates"]:
        print("Test candidates: " + ", ".join(data["test_candidates"]))
    print("Map: " + ("present" if data["map_exists"] else "missing (run `uabs map init` then fill it)"))


def stamp(root: Path) -> int:
    path, text = read_map(root)
    if text is None:
        print(f"{MAP_NAME} does not exist; run `uabs map init --root .`", file=sys.stderr)
        return 2
    sha = (git_output(root, "rev-parse", "--short=12", "HEAD") or "").strip()
    line = f"Last verified: {date.today().isoformat()}" + (f" @ {sha}" if sha else "")
    if re.search(r"(?im)^\s*Last verified:.*$", text):
        text = re.sub(r"(?im)^\s*Last verified:.*$", line, text, count=1)
    else:
        lines = text.splitlines()
        if lines and lines[0].startswith("# "):
            lines[1:1] = ["", line]
        else:
            lines[0:0] = [line, ""]
        text = "\n".join(lines) + ("\n" if text.endswith("\n") or not text else "\n")
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"stamped {path}: {line}")
    return 0


def prefill(root: Path, text: str) -> str:
    """Template text with rows from a scan, each marked unverified until someone reads the file."""
    data = scan(root)
    starts = [name for name in data["entry_candidates"]
              if name.casefold() != "readme.md" and Path(name).name.casefold() not in MANIFEST_NAMES_FOLDED
              and Path(name).suffix.lower() in SOURCE_EXTS and name not in data["test_candidates"]][:20]
    rows = {
        "entry points": [f"| `{name}` | {UNVERIFIED} | - |" for name in starts],
        "file map": [f"| `{name}` | {UNVERIFIED} | - |" for name in data["top_level"] if name != MAP_NAME],
    }
    commands = []
    package = root / "package.json"
    if package.is_file():
        try:
            scripts = json.loads(package.read_text(encoding="utf-8-sig")).get("scripts") or {}
        except (ValueError, OSError, AttributeError):
            scripts = {}
        commands = [f"- {name}: `npm run {name}` ({UNVERIFIED})" for name in scripts]
    out, section = [], ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = normalize_heading(line[3:])
        if rows.get(section) and re.fullmatch(r"\|(?:\s*-\s*\|)+", line.strip()):
            out.extend(rows.pop(section))
        elif section == "commands" and commands and re.match(r"^- \w+:\s*$", line):
            out.extend(commands)
            commands = []
            out.append(line)
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def init(root: Path) -> int:
    target = root / MAP_NAME
    if target.exists():
        print(f"{target} already exists; edit it instead of overwriting", file=sys.stderr)
        return 1
    template = template_path()
    if template is None:
        print("PROJECT-MAP template is missing from the bundle", file=sys.stderr)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    text = prefill(root, template.read_text(encoding="utf-8-sig"))
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"created {target} with the files a scan found. Read the code, replace every \"{UNVERIFIED}\", "
          "fill Wiring and Commands, then run `uabs map stamp --root .` and `uabs map check --root . --strict`")
    return 0


def render_check(result: dict) -> str:
    lines: list[str] = []
    if result["status"] == "missing_map":
        lines.append(f"no {MAP_NAME}: run `uabs map init --root .` then fill it")
        return "\n".join(lines)
    lines.append(f"{MAP_NAME}: {result['lines']} lines, verified: {result['last_verified'] or 'not recorded'}")
    if result["missing_sections"]:
        lines.append("missing sections: " + ", ".join(result["missing_sections"]))
    for item in result["broken_paths"]:
        lines.append(f"broken path [{item['section']}]: {item['path']} (row: {item['row']})")
    for warning in result["warnings"]:
        lines.append("warning: " + warning)
    for error in result["errors"]:
        if error.startswith("missing required section") or "path not found:" in error:
            continue
        if error in result["warnings"]:
            continue
        lines.append("error: " + error)
    if result["status"] == "ok":
        lines.append("map ok")
    else:
        lines.append(f"map needs repair ({len(result['errors'])} error(s))")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "scan", "check", "stamp"):
        child = sub.add_parser(name)
        child.add_argument("--root", default=".", help="project root (default: current folder)")
        if name == "scan":
            child.add_argument("--json", action="store_true")
            child.add_argument("--max-files", type=int, default=200)
        if name == "check":
            child.add_argument("--strict", action="store_true",
                               help="unmapped entries, new files the map does not cover and length over budget are errors")
            child.add_argument("--json", action="store_true")
            child.add_argument("--max-lines", type=int, default=250)
            child.add_argument("--max-age-days", type=int, default=0,
                               help="warn when Last verified is older than this (0 disables)")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"project root is not a folder: {root}", file=sys.stderr)
        return 1
    if args.command == "init":
        return init(root)
    if args.command == "stamp":
        return stamp(root)
    if args.command == "scan":
        data = scan(root, args.max_files)
        if args.json:
            print(json.dumps(data, indent=1))
        else:
            print_scan(data)
        return 0
    code, result = check(root, args.strict, args.max_lines, args.max_age_days)
    print(json.dumps(result, indent=1) if args.json else render_check(result))
    return code


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
