"""Record a defect found in an owner's forge or tool while using it from another project.

The session that hits the defect does not own that code, so it neither patches it
nor drops it: it writes one lesson file (kind: defect) into the owner's
lesson-inbox/ folder and carries on with a workaround. The owner's own session
reproduces it, fixes it with a test and deletes the file (`lesson.py done`).

    python TOOLS/field_report.py roblox-forge --title "doctor fails on a path with a space" \
        --version 0.16.3 --command "rbforge doctor" --expected "exit 0" --actual "traceback ..." \
        --workaround "ran it from a short path" --found-in "a Roblox obby project"
    python TOOLS/field_report.py bundle --title "..."      # a defect in this bundle
    python TOOLS/field_report.py --list [--json]            # open reports on this machine

Owner ids are the ones `python TOOLS/companion_registry.py --verify` prints.
"""

import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import companion_registry  # noqa: E402

# Run as a script this module is __main__, and lesson_inbox imports it again as
# field_report: two module copies would mean two UnknownOwner classes and an
# except in one would never catch the other's raise. Register this copy under
# its import name so both spellings are the same module.
sys.modules.setdefault("field_report", sys.modules[__name__])

FIELDS = (("version", "Version"), ("command", "Command"), ("expected", "Expected"),
          ("actual", "Actual"), ("workaround", "Workaround"), ("found_in", "Found while"))


class UnknownOwner(ValueError):
    pass


def _redact(text):
    """Another owner's tree is not the place for this user's home folder."""
    home = os.path.expanduser("~")
    for variant in {home, home.replace("\\", "/"), home.replace("/", "\\")}:
        if variant and variant not in ("~", "/", "\\"):
            text = re.sub(re.escape(variant), "~", text, flags=re.I)
    return re.sub(r"(?i)([A-Z]:[\\/]Users[\\/])[^\\/\s\"']+", r"\1<user>", text)


def _one_line(text):
    return " ".join(str(text).split())


def owner_id(owner, data):
    """The registry id for `owner`, matched without regard to case: the files
    lesson.py writes say 'Owner: Hermes-Vision-Forge' for id hermes-vision-forge."""
    if owner in data["companions"]:
        return owner
    wanted = str(owner or "").strip().lower()
    for cid in data["companions"]:
        if cid.lower() == wanted:
            return cid
    raise UnknownOwner("unknown owner %r; known: bundle, %s" % (owner, ", ".join(sorted(data["companions"]))))


def owner_root(owner, data=None, search_roots=None, bundle_root=None):
    """Where this owner's source lives: its checkout when there is one, else its install."""
    return resolve_owner(owner, data, search_roots, bundle_root)[1]


def resolve_owner(owner, data=None, search_roots=None, bundle_root=None):
    """(registry id, root) for an owner typed in any case."""
    if str(owner).lower() == "bundle":
        return "bundle", bundle_root or os.path.dirname(HERE)
    data = data or companion_registry.load()
    owner = owner_id(owner, data)
    roots = companion_registry.roots() if search_roots is None else search_roots
    row = companion_registry.status(roots, data)[owner]
    root = row["source_path"] or row["path"]
    if not root:
        raise UnknownOwner("%s was not found on this machine (%s); report it at %s"
                           % (owner, row["state"], row["repo"]))
    return owner, root


def record(owner, title, data=None, search_roots=None, today=None, bundle_root=None, **fields):
    """One defect, one lesson file in the owner's lesson-inbox/ folder (kind: defect).

    A repeat of an open defect adds a 'Seen again' line to that file instead of a
    second file."""
    import lesson_inbox
    now = None
    if today:
        now = datetime.datetime.fromisoformat(today).astimezone()
    facts = [(label, _one_line(fields.get(key) or "")) for key, label in FIELDS
             if key in ("version", "expected", "actual")]
    says = "; ".join("%s: %s" % (label, value) for label, value in facts if value)
    workaround = _one_line(fields.get("workaround") or "")
    # lesson.py done needs Owner and Kind; Target is always written so every
    # inbox file has the same header lines, even when no command was given.
    result = lesson_inbox.drop(owner, "defect", title, target=_one_line(fields.get("command") or "") or "-",
                               says=says, better=("Workaround: " + workaround) if workaround else "",
                               found_in=_one_line(fields.get("found_in") or ""), now=now,
                               data=data, search_roots=search_roots, bundle_root=bundle_root)
    return {"owner": owner, "path": result["path"], "state": result["state"], "title": result["title"]}


def open_reports(data=None, search_roots=None, bundle_root=None):
    """Every owner on this machine with an open defect lesson."""
    import lesson_inbox
    data = data or companion_registry.load()
    roots = companion_registry.roots() if search_roots is None else search_roots
    found = {}
    owners = [("bundle", bundle_root)] if bundle_root or search_roots is None else []
    owners += [(cid, None) for cid in sorted(data["companions"])]
    # One shared directory walk for every registry owner: resolving per owner
    # re-scans all tool roots each time (~55s for a four-owner report on this
    # machine). The bundle owner resolves without any scan.
    directories = companion_registry.directory_index(roots)
    rows_by_owner = companion_registry.status(roots, data, directories)
    for cid, explicit in owners:
        try:
            if cid == "bundle":
                root = lesson_inbox.resolve_root(cid, data, roots, explicit)[1]
            else:
                row = rows_by_owner.get(cid) or {}
                chosen = row.get("source_path") or row.get("path")
                if not chosen:
                    continue
                # Canonicalize like resolve_root did: status paths can carry
                # 8.3 short segments (CI temp dirs) that must name the same
                # folder as the resolved path callers compare against.
                root = os.path.realpath(chosen)
            titles = [r["title"] for r in lesson_inbox.inbox(cid, data, roots, explicit, root=root) if r.get("kind") == "defect"]
        except (UnknownOwner, lesson_inbox.LessonError):
            continue
        if titles:
            found[cid] = {"path": os.path.join(root, lesson_inbox.DIR), "titles": titles}
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description="Record a defect in the owner's own folder (never patches it)")
    ap.add_argument("owner", nargs="?", help="registry id, or 'bundle'")
    ap.add_argument("--title", help="the defect in one line")
    for key, label in FIELDS:
        ap.add_argument("--" + key.replace("_", "-"), help=label.lower())
    ap.add_argument("--list", action="store_true", help="show the open reports on this machine")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--bundle-root", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if args.list:
        found = open_reports(bundle_root=args.bundle_root)
        if args.owner:
            found = {k: v for k, v in found.items() if k == args.owner}
        if args.json:
            print(json.dumps(found, indent=1))
        else:
            for cid, row in found.items():
                print("%s  (%s)" % (cid, row["path"]))
                for title in row["titles"]:
                    print("  - " + title)
            if not found:
                print("no open field reports")
        return 0
    if not args.owner or not args.title:
        ap.error("give an owner id and --title, or --list")
    import lesson_inbox
    try:
        result = record(args.owner, args.title, bundle_root=args.bundle_root,
                        **{key: getattr(args, key) for key, _ in FIELDS})
    except (UnknownOwner, lesson_inbox.LessonError, companion_registry.RegistryError) as exc:
        print(json.dumps({"error": str(exc)}) if args.json else str(exc))
        return 2
    print(json.dumps(result, indent=1) if args.json else "%s: %s" % (result["state"], result["path"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
