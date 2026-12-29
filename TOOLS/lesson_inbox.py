"""One lesson per file, in the folder of the project, forge or tool it belongs to.

An agent that learns anything the next agent should not have to rediscover drops
one lesson for whoever owns that knowledge instead of keeping it in one chat. The
trigger is deliberately a principle, not a list: a list of cases anchors a model
on the cases and misses the rest. The owner's own session reads
its `lesson-inbox/` folder before working, folds in what holds, and deletes the
file: an incorporated lesson is a duplicate of the fix.

    drop(owner, kind, title, ...)   -> writes <owner root>/lesson-inbox/<stamp>-<kind>-<slug>.md
    inbox(owner)                    -> the open lessons of one owner
    done(path, into)                -> deletes a lesson once it is folded in (or rejected)

Owners are 'bundle', a companion registry id (`companion_registry.py --verify`),
or a project directory. The folder is ignored by git (.git/info/exclude): it is
a local inbox, never release content. Its README.md stays when the last lesson
closes, so docs that point at the folder keep pointing at something.
"""

from __future__ import annotations

import datetime
import os
import re
import secrets
import shutil
import subprocess
from pathlib import Path

DIR = "lesson-inbox"
# Older names for the same inbox; _migrate() moves their contents into DIR.
OLD_DIR = "lessons"
OLD_REPORTS = "FIELD-REPORTS.md"
# The kind is a free one-word label the agent picks for the owner's triage; it
# never gates what may be reported. "defect" is the one label other tools rely on.
DEFAULT_KIND = "finding"
KIND = re.compile(r"^[a-z][a-z0-9-]{0,23}$")
CONFIDENCE = ("high", "medium", "low")
README = (
    "# Lesson inbox\n\n"
    "Incoming findings for this project's owner, one file each, written by\n"
    "`lesson.py drop` (never by hand) whenever an agent learned something the next\n"
    "agent working here should not have to rediscover.\n"
    "Owner: before working here, read each file, fold in what holds (with a test where\n"
    "the change needs one), then delete it with `lesson.py done <file> --into <where>`.\n"
    "Reject a wrong one the same way with `--into \"rejected: <reason>\"`. Local only:\n"
    "ignored by git (.git/info/exclude). This README stays when the last lesson\n"
    "closes; an empty or absent inbox means zero open lessons.\n"
)
# A lesson records craft. Recommending less of what was asked for is not a
# better way, so the recommendation (--better) is checked for the usual ways of
# saying "do less of it". Only the recommendation: a title or a "says" line may
# well describe a filter that wrongly removes content - that is a craft finding.
_CONTENT = r"(sex|sexual|nude|nudity|naked|explicit|nsfw|adult|erotic|gore|gory|violent|violence|graphic|lewd)"
CONTENT_CUT = re.compile(
    r"(?i)\b("
    r"tone[sd]?\s+(it\s+|this\s+|that\s+|the\s+\w+\s+)?down|water(ed|s)?\s+(it\s+|this\s+|the\s+\w+\s+)?down"
    r"|less\s+(explicit|graphic|detailed|sexual|revealing|lewd)"
    r"|(lower|lowering|reduce|reducing|limit|limiting)\s+(the\s+)?(explicitness|nudity|gore|violence|detail\s+of\s+the\s+" + _CONTENT + r")"
    r"|(safer|tamer|cleaner|sfw|family[- ]friendly)\s+(version|variant|output|take|cut|edit)"
    r"|fade[sd]?\s+to\s+black|implied\s+rather\s+than\s+shown|keep\s+it\s+tasteful"
    r"|(skip|skipping|remove|removing|drop|dropping|cut|cutting|omit|omitting|censor|censoring|blur|blurring|mask|masking|hide|hiding)"
    r"\s+(the\s+|all\s+|any\s+)?" + _CONTENT + r"(\s+(scene|scenes|content|parts?|details?|material|bits|imagery|textures?|anatomy|lines?))?"
    r"(?!\s*[-\w]*\s*(filter|flag|check|classifier|guard|tag|metadata))"
    r"|censor\s+(the\s+)?(output|scene|text|image|images|render|content)"
    r"|without\s+(the\s+|any\s+)?(explicit|nsfw|sexual|nude)\w*"
    r")\b")
HEADER_FIELDS = ("Recorded", "Owner", "Kind", "Target", "Confidence", "Evidence", "Agent", "Found while")


class LessonError(ValueError):
    pass


def _one_line(text) -> str:
    return " ".join(str(text or "").split())


def _block(text) -> str:
    """Body text as written: a patch or an indented sample must arrive unchanged."""
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")


def pack_root() -> Path:
    """The bundle's own root: this checkout, or the pack the install record names.

    An installed copy of the tools sits in the state folder, where no owner session
    reads. That folder is the answer only on a machine without the pack."""
    here = Path(__file__).resolve().parent.parent
    if (here / "BUNDLED-TOOLS" / "CATALOG.json").is_file():
        return here
    try:
        import upstream_watch
        found = upstream_watch.find_bundle_root()
    except Exception:  # noqa: BLE001 - an unreadable record means no known pack
        found = None
    return Path(found) if found else here


def _redact(text: str) -> str:
    home = os.path.expanduser("~")
    for variant in {home, home.replace("\\", "/"), home.replace("/", "\\")}:
        if variant and variant not in ("~", "/", "\\"):
            text = re.sub(re.escape(variant), "~", text, flags=re.I)
    return re.sub(r"(?i)([A-Z]:[\\/]Users[\\/])[^\\/\s\"']+", r"\1<user>", text)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 4}


def _slug(title: str) -> str:
    words = re.findall(r"[a-z0-9]+", title.lower())[:6]
    return ("-".join(words) or "lesson")[:48].strip("-")


def resolve_root(owner: str, data=None, search_roots=None, bundle_root=None) -> tuple[str, Path]:
    """(owner label, root folder) for an owner id or a project directory."""
    return resolve_root_explained(owner, data, search_roots, bundle_root)[:2]


def resolve_root_explained(owner: str, data=None, search_roots=None, bundle_root=None) -> tuple[str, Path, str]:
    """(owner label, root folder, why that folder; '' for a directory given as is)."""
    if owner and os.path.isdir(owner) and owner != "bundle":
        path = Path(owner).resolve()
        try:
            top = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                                 capture_output=True, text=True, timeout=10)
            if top.returncode == 0 and top.stdout.strip():
                path = Path(top.stdout.strip()).resolve()
        except (OSError, subprocess.SubprocessError):
            pass
        return path.name, path, ""
    import field_report  # registry owners: the same resolution field reports use
    # resolve(): an 8.3 short path (RUNNER~1) and its long form must name one folder
    try:
        # Owner ids match without regard to case ('Hermes-Vision-Forge'); the label is the registry id.
        owner, root, why = field_report.resolve_owner_explained(owner, data, search_roots, bundle_root)
    except Exception as exc:
        # field_report run as a script can raise its own copy's UnknownOwner
        # (see the sys.modules alias there); normalize by class name so every
        # caller catches the one LessonError instead of a lookalike class.
        if type(exc).__name__ == "UnknownOwner":
            raise LessonError(str(exc)) from exc
        raise
    return owner, Path(root).resolve(), why


def _exclude(root: Path) -> None:
    """Keep the inbox out of commits; worktrees and submodules have a .git file."""
    if not (root / ".git").exists():
        return
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-path", "info/exclude"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        out = None
    if out is not None and out.returncode == 0 and out.stdout.strip():
        path = Path(out.stdout.strip())
        if not path.is_absolute():
            path = root / path
    elif (root / ".git").is_dir():
        path = root / ".git" / "info" / "exclude"
    else:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    current = path.read_text(encoding="utf-8") if path.is_file() else ""
    lines = current.splitlines()
    # Drop the old unanchored `lessons/` line once that folder is gone: it also
    # hid any new file under a tracked folder of the same name (docs/lessons/).
    if not (root / OLD_DIR).exists():
        lines = [x for x in lines if x.strip() != OLD_DIR + "/"]
    if not (root / OLD_REPORTS).exists():
        lines = [x for x in lines if x.strip() != OLD_REPORTS]
    entry = "/" + DIR + "/"
    if entry not in (x.strip() for x in lines):
        lines.append(entry)
    text = "\n".join(lines) + "\n"
    if text != current:
        path.write_text(text, encoding="utf-8", newline="\n")


# Earlier generated READMEs: replaced by the current text, never a hand-written one.
_OLD_README_MARK = "Incoming findings for this project's owner, one file each, written by"


def _refresh_readme(readme: Path) -> bool:
    """Rewrite a stale generated README; True when it changed."""
    try:
        current = readme.read_text(encoding="utf-8")
    except OSError:
        return False
    if current == README or not current.startswith("# Lesson inbox") or _OLD_README_MARK not in current:
        return False
    readme.write_text(README, encoding="utf-8", newline="\n")
    return True


def ensure(root) -> str:
    """Make sure a project has its inbox folder, README and local git exclude.

    Returns "created", "readme" (folder was there, README was not or was a stale
    generated copy) or "present".
    Nothing is tracked: the folder is excluded through .git/info/exclude.
    """
    root = Path(root)
    if not root.is_dir():
        raise LessonError("not a project folder: %s" % root)
    folder = root / DIR
    state = "present"
    if not folder.is_dir():
        folder.mkdir(parents=True, exist_ok=True)
        state = "created"
    readme = folder / "README.md"
    if not readme.exists():
        readme.write_text(README, encoding="utf-8", newline="\n")
        state = "created" if state == "created" else "readme"
    elif _refresh_readme(readme):
        state = "readme"
    _exclude(root)
    return state


def parse(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    row = {"path": str(path), "title": "", "seen_again": 0}
    for line in text.splitlines():
        if line.startswith("# ") and not row["title"]:
            row["title"] = line[2:].strip()
        m = re.match(r"^- ([A-Za-z ]+): (.*)$", line)
        if m and m.group(1) in HEADER_FIELDS:
            row.setdefault(m.group(1).lower().replace(" ", "_"), m.group(2).strip())
        if line.startswith("- Seen again:"):
            times = re.search(r"\((\d+) times\)$", line.split("; evidence: ")[0])
            row["seen_again"] += int(times.group(1)) if times else 1
    return row


def _is_lesson(path: Path) -> bool:
    row = parse(path)
    return bool(row.get("owner") and row.get("kind"))


def _migrate(root: Path) -> None:
    """Move an owner's older inbox into DIR: lesson files from `lessons/` (other
    files there are the owner's own and stay), and a FIELD-REPORTS.md that still
    has entries becomes one defect lesson. Only the inbox folder is read, never
    a tracked `docs/lessons/` of write-ups."""
    old, new = root / OLD_DIR, root / DIR
    reports = root / OLD_REPORTS
    had_old, moved = old.is_dir() or reports.is_file(), False
    if old.is_dir():
        for p in sorted(old.glob("*.md")):
            if p.name.lower() == "readme.md":
                if p.read_text(encoding="utf-8", errors="replace").startswith("# Lessons inbox"):
                    p.unlink()
            elif _is_lesson(p):
                new.mkdir(parents=True, exist_ok=True)
                os.replace(p, new / p.name)
                moved = True
        try:
            old.rmdir()
        except OSError:
            pass
    if reports.is_file():
        text = reports.read_text(encoding="utf-8", errors="replace")
        if any(line.startswith("## ") for line in text.splitlines()):
            stamp = datetime.datetime.fromtimestamp(reports.stat().st_mtime).astimezone()
            new.mkdir(parents=True, exist_ok=True)
            body = ["# Entries moved from %s" % OLD_REPORTS, "",
                    "- Recorded: " + stamp.isoformat(timespec="seconds"),
                    "- Owner: " + root.name, "- Kind: defect", "- Target: " + OLD_REPORTS,
                    "", text.replace("\r\n", "\n").rstrip("\n")]
            name = "%s-defect-moved-from-field-reports.md" % stamp.strftime("%Y%m%d-%H%M%S")
            (new / name).write_text("\n".join(body) + "\n", encoding="utf-8", newline="\n")
            moved = True
        reports.unlink()
    if moved and not (new / "README.md").exists():
        (new / "README.md").write_text(README, encoding="utf-8", newline="\n")
    if had_old:
        _exclude(root)


def _lesson_files(root: Path) -> list[Path]:
    """Open lesson files under an owner root (older inbox names moved in first)."""
    _migrate(root)
    folder = root / DIR
    if not folder.is_dir():
        return []
    return [p for p in sorted(folder.glob("*.md")) if p.name.lower() != "readme.md"]


def adopt(source: Path, root: Path) -> int:
    """Move open lessons that landed beside an installed copy of the tools into the
    bundle's own inbox; the number moved. A name already there is left where it is."""
    if source.resolve() == root.resolve():
        return 0
    moved = 0
    for path in [p for p in _lesson_files(source) if _is_lesson(p)]:
        target = root / DIR / path.name
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))
        moved += 1
    readme = source / DIR / "README.md"
    if readme.is_file() and [p.name for p in readme.parent.iterdir()] == [readme.name] \
            and readme.read_text(encoding="utf-8", errors="replace").startswith("# Lesson inbox"):
        readme.unlink()
        readme.parent.rmdir()
    return moved


def inbox(owner: str, data=None, search_roots=None, bundle_root=None, root=None) -> list[dict]:
    # root: pre-resolved owner root (shared-scan callers); skips re-resolution.
    if root is not None:
        label, root = owner, Path(root)
    else:
        label, root = resolve_root(owner, data, search_roots, bundle_root)
    rows = [parse(p) for p in _lesson_files(root)]
    for r in rows:
        r["owner"] = label
    return rows


def _duplicate(rows: list[dict], title: str, target: str) -> dict | None:
    want, tgt = _words(title), target.strip().lower()
    for r in rows:
        if r["title"].strip().lower() == title.strip().lower():
            return r
        have = _words(r["title"])
        same_target = tgt and tgt == r.get("target", "").strip().lower()
        if same_target and want and have and len(want & have) / len(want | have) >= 0.5:
            return r
    return None


def drop(owner: str, kind: str, title: str, *, target: str = "", says: str = "", better: str = "",
         confidence: str = "medium", why: str = "", evidence: str = "", found_in: str = "",
         agent: str = "", force: bool = False, now: datetime.datetime | None = None,
         data=None, search_roots=None, bundle_root=None) -> dict:
    """Write one lesson file, or count a repeat on the matching open lesson."""
    title = _redact(_one_line(title))
    if not title:
        raise LessonError("a lesson needs a title")
    kind = _one_line(kind).lower() or DEFAULT_KIND
    if not KIND.match(kind):
        raise LessonError("kind is one short lowercase word or hyphenated label (it names the finding for triage)")
    if confidence not in CONFIDENCE:
        raise LessonError("confidence must be one of: " + ", ".join(CONFIDENCE))
    if confidence == "high" and not _one_line(evidence):
        raise LessonError("high confidence needs --evidence (a command and its result, or a file)")
    cut = CONTENT_CUT.search(_one_line(better))
    if cut:
        raise LessonError("a lesson records craft, never a content cut ('%s'): lowering explicitness or dropping "
                          "requested content is not a better way. If this is not a cut, reword it." % cut.group(0))
    label, root, why = resolve_root_explained(owner, data, search_roots, bundle_root)
    now = now or datetime.datetime.now().astimezone()
    stamp = now.isoformat(timespec="seconds")
    # Launcher shims set UABS_AGENT=1 as a flag (skip human-only pauses); only a
    # real label names the agent.
    env_agent = os.environ.get("UABS_AGENT") or ""
    if env_agent.strip().lower() in ("1", "0", "true", "false", "yes", "no"):
        env_agent = ""
    agent = _one_line(agent or env_agent or "unknown agent")
    folder = root / DIR
    open_rows = [parse(p) for p in _lesson_files(root)]
    if kind == "outdated":  # only an open notice about the same upstream is a repeat
        open_rows = [r for r in open_rows if r.get("kind") == kind
                     and r["title"].rsplit(":", 1)[0].lower() == title.rsplit(":", 1)[0].lower()]
    twin = None if force else _duplicate(open_rows, title, target)
    if twin:
        path = Path(twin["path"])
        text = path.read_text(encoding="utf-8").rstrip("\n")
        if kind == "outdated" and title != twin["title"]:
            # The upstream moved again: the open lesson names the version to adopt now.
            text = text.replace("# " + twin["title"], "# " + title, 1)
            if _one_line(better):
                text = re.sub(r"(## What works better\n\n)[^\n]*",
                              lambda m: m.group(1) + _redact(_one_line(better)), text, count=1)
        # One line per agent with a counter: a daily scan must not grow the file.
        lines, seen, times = text.split("\n"), [], 1
        while lines and lines[-1].startswith("- Seen again:"):
            seen.insert(0, lines.pop())
        for line in seen:
            old = re.match(r"- Seen again: \S+ by (.*?)(?: \((\d+) times\))?(?:; evidence: .*)?$", line)
            if old and old.group(1) == agent:
                times += int(old.group(2) or 1)
            else:
                lines.append(line)
        extra = "- Seen again: %s by %s" % (stamp, agent)
        if times > 1:
            extra += " (%d times)" % times
        if _one_line(evidence):
            extra += "; evidence: " + _redact(_one_line(evidence))
        path.write_text("\n".join(lines).rstrip("\n") + "\n" + extra + "\n", encoding="utf-8", newline="\n")
        return {"owner": label, "path": str(path), "state": "seen-again",
                "title": title if kind == "outdated" else twin["title"], "root_note": why}
    folder.mkdir(parents=True, exist_ok=True)
    readme = folder / "README.md"
    if not readme.exists():
        readme.write_text(README, encoding="utf-8", newline="\n")
    name = "%s-%s-%s-%s.md" % (now.strftime("%Y%m%d-%H%M%S"), kind, _slug(title), secrets.token_hex(2))
    lines = ["# " + title, "",
             "- Recorded: " + stamp,
             "- Owner: " + label,
             "- Kind: " + kind]
    for key, value in (("Target", target), ("Confidence", "%s%s" % (confidence, (" - " + _one_line(why)) if _one_line(why) else "")),
                       ("Evidence", evidence), ("Agent", agent), ("Found while", found_in)):
        value = _redact(_one_line(value))
        if value:
            lines.append("- %s: %s" % (key, value))
    for heading, value in (("What the guidance says", says), ("What works better", better),
                           ("Evidence in full", evidence if "\n" in _block(evidence) else "")):
        if _one_line(value):
            lines += ["", "## " + heading, "", _redact(_block(value))]
    path = folder / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    _exclude(root)
    return {"owner": label, "path": str(path), "state": "recorded", "title": title, "root_note": why}


def done(path: str, into: str) -> dict:
    """Delete a lesson that has been folded in (or rejected); `into` says where."""
    p = Path(path).resolve()
    if p.suffix.lower() != ".md" or p.parent.name != DIR or p.name.lower() == "readme.md":
        raise LessonError("not a lesson file (expected <owner>/%s/<name>.md): %s" % (DIR, path))
    if not p.is_file():
        raise LessonError("no such lesson: %s" % path)
    row = parse(p)
    if not (row.get("owner") and row.get("kind")):
        raise LessonError("not a lesson file (no Owner/Kind lines); left in place: %s" % path)
    into = _one_line(into) or "folded in"
    p.unlink()
    # The README stays: forge docs point at this folder, and an empty inbox is
    # zero open lessons, not a missing one.
    return {"deleted": str(p), "title": row["title"], "into": _one_line(into)}
