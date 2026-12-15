"""Retire what the removed opt-in pack installer (TOOLS/recommended_skills.py) left behind.

Until 9.0.0 twelve skills from mattpocock/skills and addyosmani/agent-skills were
installed on request as `pocock-*` / `addy-*` folders plus shared files under
`<provider home>/references/`, each listed in a receipt under
`%LOCALAPPDATA%\\Ultimate-AI-Starter-Bundle\\recommended-skills\\`. They are canonical
references now (software-design, reliability-engineering, token-efficiency), so the
copies compete with their owners. TOOLS/Clean-StaleState.ps1 runs this during every
install and does, per receipt, what the old `remove` did:

- delete only paths the receipt lists, and only names the old tool could have written;
- an item must still match what was installed: compared with the pinned upstream
  tree the old tool cached (its SKILL.md frontmatter rewrite replayed), an edited
  item is kept and reported. With no cached tree to compare, the old tool's rule
  applies: a listed path is deleted, and a skill folder must still carry the
  `upstream: <repo>@<pin>` line the old tool wrote into it;
- put back every `<name>.backup-<utc>` original it had moved aside;
- then delete the receipt, the tarball cache and the old tool's installed copies.

    python TOOLS/retire_skill_packs.py            # preview: prints the plan, changes nothing
    python TOOLS/retire_skill_packs.py --apply

No output and exit 0 when the old tool never ran. Exit 1 when something could not be
changed; its receipt stays so the next install retries.
"""

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

# The two packs as the old tool knew them. Skill slugs are not listed: a receipt
# written by an older pin can own a skill a later pin dropped, so a skill is any
# `<prefix><slug>` folder directly under a `skills` folder.
PACKS = {
    "pocock": {"repo": "mattpocock/skills", "prefix": "pocock-"},
    "addy": {"repo": "addyosmani/agent-skills", "prefix": "addy-"},
}
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
REF_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.md$")
CACHE_DIR = re.compile(r"^(pocock|addy)-([0-9a-f]{12})$")
STAMP = re.compile(r"(?m)^upstream:\s*(\S+)@([0-9a-f]{7,40})\s*$")
# Text the old tool starts with; only such a file is our stale copy of it.
OLD_TOOL_HEAD = b'"""Install or remove the two MIT skill packs'


def default_state_root():
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Ultimate-AI-Starter-Bundle"


def _is_link(path):
    try:
        return path.is_symlink() or bool(getattr(os.lstat(path), "st_file_attributes", 0) & 0x400)
    except OSError:
        return False


def _remove(path):
    if path.is_dir() and not _is_link(path):
        shutil.rmtree(path)
    else:
        path.unlink()


def _namespaced(raw, name, repo, pin):
    """The old tool's frontmatter rewrite (recommended_skills._namespaced), on bytes."""
    text = raw.decode("utf-8", errors="replace")
    eol = "\r\n" if "\r\n" in text else "\n"
    text = text.replace("\r\n", "\n")
    if not text.lstrip().startswith("---"):
        return raw
    end = text.find("\n---", 3)
    if end == -1:
        return raw
    head, rest = text[:end], text[end:]
    head = re.sub(r"(?m)^name:.*$", "name: %s" % name, head, count=1)
    if not re.search(r"(?m)^license:", head):
        head += "\nlicense: MIT"
    if not re.search(r"(?m)^upstream:", head):
        head += "\nupstream: %s@%s" % (repo, pin)
    return (head + rest).replace("\n", eol).encode("utf-8")


def _files(root):
    out = {}
    for base, _dirs, names in os.walk(root):
        for n in names:
            p = Path(base) / n
            out[p.relative_to(root).as_posix()] = p
    return out


def _caches(state, pack):
    """{pin12: extracted upstream root} for every complete cached tree of this pack."""
    found = {}
    cache = state / "cache"
    if cache.is_dir():
        for d in cache.iterdir():
            m = CACHE_DIR.match(d.name)
            if m and m.group(1) == pack and (d / ".ok").is_file():
                found[m.group(2)] = d
    return found


def item_kind(path, pack):
    """skill | reference | license for a name the old tool wrote, else foreign."""
    prefix, parent = PACKS[pack]["prefix"], path.parent.name.lower()
    if parent == "skills" and path.name.startswith(prefix) and SLUG.match(path.name[len(prefix):]):
        return "skill"
    if parent == "references" and path.name == "%s-LICENSE.txt" % pack:
        return "license"
    if parent == "references" and pack == "addy" and REF_FILE.match(path.name):
        return "reference"
    return "foreign"


def classify(path, pack, caches):
    """(kind, verdict) for one receipt path.

    kind: skill | reference | license | foreign. verdict: match (still what was
    installed), edited (differs from every cached tree), unverified (no cached tree;
    the old rule applies), foreign (not a name the old tool wrote, or a link).
    """
    spec = PACKS[pack]
    kind = item_kind(path, pack)
    if kind == "foreign" or _is_link(path):
        return "foreign", "foreign"
    if kind == "skill":
        md = path / "SKILL.md"
        if not path.is_dir() or not md.is_file():
            return kind, "edited"
        stamp = STAMP.search(md.read_bytes().decode("utf-8", errors="replace"))
        if not caches:
            # The old rule: a listed path goes. The stamp it wrote is the one sign
            # left that the folder is still its copy and not a replacement.
            return kind, ("unverified" if stamp and stamp.group(1) == spec["repo"] else "edited")
        slug = path.name[len(spec["prefix"]):]
        order = sorted(caches, key=lambda pin: not (stamp and stamp.group(2).startswith(pin)))
        installed = _files(path)
        for pin12 in order:
            root = caches[pin12]
            pin = (root / ".ok").read_text(encoding="utf-8", errors="replace").strip() or pin12
            for src in [root / "skills" / slug] + sorted((root / "skills").glob("*/" + slug)):
                if not (src / "SKILL.md").is_file():
                    continue
                upstream = _files(src)
                if set(upstream) != set(installed):
                    continue
                same = True
                for rel, src_file in upstream.items():
                    want = src_file.read_bytes()
                    if rel == "SKILL.md":
                        want = _namespaced(want, path.name, spec["repo"], pin)
                    if installed[rel].read_bytes() != want:
                        same = False
                        break
                if same:
                    return kind, "match"
        return kind, "edited"
    if not path.is_file():
        return kind, "edited"
    if not caches:
        return kind, "unverified"
    have = path.read_bytes()
    for root in caches.values():
        src = root / "LICENSE" if kind == "license" else root / "references" / path.name
        if src.is_file() and src.read_bytes() == have:
            return kind, "match"
    return kind, "edited"


class Run:
    def __init__(self, apply, out):
        self.apply, self.out = apply, out
        self.lines, self.failed = [], 0

    def say(self, text):
        self.lines.append(text)

    def act(self, verb_done, verb_plan, target, fn):
        if not self.apply:
            self.say("  %s %s" % (verb_plan, target))
            return True
        try:
            fn()
        except OSError as exc:
            self.failed += 1
            self.say("  FAILED to %s %s: %s" % (verb_plan.replace("would ", ""), target, exc))
            return False
        self.say("  %s %s" % (verb_done, target))
        return True


def _recover_pending(data, pack, run):
    """The old tool's crash recovery (recommended_skills._recover_pending), names checked."""
    pending = data.get("pending")
    if not isinstance(pending, dict) or not pending.get("dest"):
        return True
    dest = Path(pending["dest"])
    if not dest.is_absolute() or item_kind(dest, pack) == "foreign":
        run.say("  left alone: interrupted install names %s, not a path the old tool writes" % dest)
        return True
    backup = Path(pending["backup"]) if pending.get("backup") else None
    staging = Path(pending["staging"]) if pending.get("staging") else None
    ok = True
    if staging and staging.parent == dest.parent and staging.name.startswith(dest.name + ".staging-") \
            and staging.exists():
        ok &= run.act("removed interrupted copy", "would remove interrupted copy", staging, lambda: _remove(staging))
    if not pending.get("had_dest", True):
        if dest.exists():
            ok &= run.act("removed partial copy", "would remove partial copy", dest, lambda: _remove(dest))
    elif backup and backup.parent == dest.parent and backup.name.startswith(dest.name + ".backup-") \
            and backup.exists():
        if dest.exists() and pending.get("stage") != "backed_up":
            pass  # the swap had completed; the backups map restores it below
        else:
            def put_back():
                if dest.exists():
                    _remove(dest)
                shutil.move(str(backup), str(dest))
            if run.act("restored", "would restore", "%s from %s" % (dest, backup.name), put_back):
                if data.get("backups", {}).get(str(dest)) == str(backup):
                    data["backups"].pop(str(dest), None)
            else:
                ok = False
    return ok


def retire_receipt(receipt, state, run):
    """Undo one receipt. True when nothing failed (the receipt may go)."""
    try:
        data = json.loads(receipt.read_text(encoding="utf-8-sig"))
        pack = data.get("pack") or receipt.name.split("-", 1)[0]
        if pack not in PACKS or not isinstance(data.get("owned", []), list) \
                or not isinstance(data.get("backups", {}), dict):
            raise ValueError("not a skill-pack receipt")
    except (OSError, ValueError) as exc:
        run.say("  left alone: receipt %s is unreadable (%s)" % (receipt.name, exc))
        return None
    data.setdefault("backups", {})
    caches = _caches(state, pack)
    ok = _recover_pending(data, pack, run)
    kept = set()
    targets = list(dict.fromkeys([str(p) for p in data.get("owned", [])] + list(data["backups"])))
    for item in targets:
        path = Path(item)
        if not path.is_absolute() or not (path.exists() or _is_link(path)):
            continue
        kind, verdict = classify(path, pack, caches)
        if verdict in ("match", "unverified"):
            ok &= run.act("removed", "would remove", path, lambda p=path: _remove(p))
        else:
            kept.add(str(path))
            why = ("not a name the old pack installer writes" if verdict == "foreign"
                   else "changed since the old pack installer wrote it")
            run.say("  kept %s: %s" % (path, why))
    for dest_s, backup_s in data["backups"].items():
        dest, backup = Path(dest_s), Path(str(backup_s))
        if not backup.exists():
            continue
        if backup.parent != dest.parent or not backup.name.startswith(dest.name + ".backup-"):
            run.say("  left alone: %s is not the backup name the old tool used for %s" % (backup, dest.name))
            continue
        if dest_s in kept:
            run.say("  your original %s stays at %s (the copy in its place was kept)" % (dest.name, backup))
            continue
        if run.apply and dest.exists():  # its removal failed above; never merge into it
            run.say("  left alone: %s still exists, so %s was not moved back" % (dest, backup.name))
            ok = False
            continue
        ok &= run.act("restored", "would restore", "%s from %s" % (dest, backup.name),
                      lambda d=dest, b=backup: shutil.move(str(b), str(d)))
    if ok:
        ok &= run.act("deleted receipt", "would delete receipt", receipt.name, lambda: receipt.unlink())
    return ok


def retire(state_root=None, apply=False, out=print):
    state_root = Path(state_root) if state_root else default_state_root()
    state = state_root / "recommended-skills"
    run = Run(apply, out)
    pending = []
    if state.is_dir():
        receipts = sorted(p for p in state.glob("*.json") if p.is_file())
        for receipt in receipts:
            if retire_receipt(receipt, state, run) is not True:
                pending.append(receipt)  # kept for the next run; the cache stays for its comparison
        for tmp in sorted(state.glob("*.tmp")):
            run.act("removed", "would remove", tmp, lambda t=tmp: t.unlink())
        cache = state / "cache"
        if not pending and cache.is_dir():
            for d in sorted(cache.iterdir()):
                if CACHE_DIR.match(d.name) and d.is_dir() and not _is_link(d):
                    run.act("deleted download cache", "would delete download cache", d.name,
                            lambda d=d: shutil.rmtree(d))
            if apply and cache.is_dir() and not any(cache.iterdir()):
                cache.rmdir()
        if apply and not any(state.iterdir()):
            state.rmdir()
    # The old tool was also copied beside the task controller and the router hook.
    for folder in ("tools", "hooks"):
        copy = state_root / folder / "recommended_skills.py"
        try:
            ours = copy.is_file() and copy.read_bytes().lstrip(b"\xef\xbb\xbf").startswith(OLD_TOOL_HEAD)
        except OSError:
            ours = False
        if ours:
            run.act("removed old tool copy", "would remove old tool copy", copy, lambda c=copy: c.unlink())
    if run.lines:
        out("Retired opt-in skill packs (pocock-*, addy-*; now canonical):")
        for line in run.lines:
            out(line)
        if not apply:
            out("  preview only: nothing changed (add --apply)")
    return 1 if run.failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Remove what the retired opt-in skill pack installer left behind")
    ap.add_argument("--apply", action="store_true", help="make the changes (default: preview)")
    ap.add_argument("--state-root", help="the bundle state folder (default %%LOCALAPPDATA%%\\Ultimate-AI-Starter-Bundle)")
    args = ap.parse_args(argv)
    return retire(args.state_root, args.apply)


if __name__ == "__main__":
    sys.exit(main())
