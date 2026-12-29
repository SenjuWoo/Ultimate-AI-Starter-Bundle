"""Keep a folder with the newest release archive of each of your repositories.

    uabs backup init <folder>      map the archives in it to your GitHub repositories
    uabs backup                    compare it with the latest releases (exit 1 when something is behind)
    uabs backup --apply            download what is behind, then drop the older file of the same family
    uabs backup --add owner/repo   follow one more repository
    uabs backup --json

`backup.json` in the folder lists what is followed:

    "owner/repo": ["Product-*.zip"]           release assets; `*` is a version number and nothing else
    "owner/repo": {"source": "Repo-*-source.zip"}      no archive in the release: GitHub's source archive of its tag
    "local": {"D:/work/tool": "Tool-*-source.zip"}     a repository without a remote: git archive of HEAD

A download is kept only when its size and SHA-256 are the ones GitHub lists. An older file, the same
name with another version, goes only after the new one is in place and verified. Files no pattern
names are never touched: `Product-notes.zip` is yours, `Product-1.2.0.zip` is a release. SHA256SUMS.txt is
rewritten from the real files. Uses the signed-in `gh`. The folder is remembered in
%USERPROFILE%\\.uabs\\profile\\BACKUP-DIR.txt; pass --folder for another one.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

NAME, SUMS = "backup.json", "SHA256SUMS.txt"
REMEMBERED = Path(os.path.expanduser("~")) / ".uabs" / "profile" / "BACKUP-DIR.txt"
RELEASE = "nameWithOwner latestRelease{tagName releaseAssets(first:60){nodes{name size digest}}}"
VERSION = re.compile(r"\d+(?:\.\d+)+")
# What `*` stands for: 1.2.0, 1.2.0-rc.1, or the short commit id of an archive of a local repository.
STAR = r"(?:\d+(?:\.\d+)+(?:[-+.]?(?:alpha|beta|rc|pre|preview|dev)[-.]?\d*)?|[0-9a-f]{7,40})"


class BackupError(Exception):
    pass


def gh(args: list[str], output: Path | None = None) -> str:
    exe = shutil.which("gh")
    if not exe:
        raise BackupError("the GitHub command line `gh` is not installed")
    with (open(output, "wb") if output else tempfile.TemporaryFile()) as stream:
        done = subprocess.run([exe] + args, stdout=stream, stderr=subprocess.PIPE, timeout=1800)
        text = ""
        if not output:
            stream.seek(0)
            text = stream.read().decode("utf-8", "replace")
    if done.returncode:
        raise BackupError(done.stderr.decode("utf-8", "replace").strip()[:300] or "gh failed")
    return text


def releases(repos: list[str], ask=gh) -> dict[str, dict | None]:
    """The latest release of each repository, in one request."""
    if not repos:
        return {}
    for repo in repos:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise BackupError("not a repository: %r" % repo)
    query = "{" + " ".join('r%d: repository(owner:"%s",name:"%s"){%s}' % (i, *repo.split("/"), RELEASE)
                           for i, repo in enumerate(repos)) + "}"
    data = json.loads(ask(["api", "graphql", "-f", "query=" + query]))["data"]
    return {repo: (data["r%d" % i] or {}).get("latestRelease") for i, repo in enumerate(repos)}


def assets(release: dict | None) -> list[dict]:
    return ((release or {}).get("releaseAssets") or {}).get("nodes") or []


def pattern(name: str) -> str | None:
    """The family of an asset name; None when nothing but a version would name it."""
    glob = VERSION.sub("*", name, count=1)
    return glob if re.search(r"[^\W\d_]{2,}", glob.rsplit(".", 1)[0]) else None


def matches(name: str, glob: str) -> bool:
    return re.fullmatch(STAR.join(re.escape(part) for part in glob.split("*")), name, re.IGNORECASE) is not None


def sha256(path: Path) -> str:
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(folder: Path) -> dict:
    try:
        doc = json.loads((folder / NAME).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BackupError("no %s in %s: run `uabs backup init <folder>` once" % (NAME, folder)) from None
    except ValueError as exc:
        raise BackupError("%s is not valid JSON: %s" % (folder / NAME, exc)) from exc
    doc.setdefault("repos", {})
    doc.setdefault("local", {})
    for glob in followed(doc):
        if pattern(str(glob).replace("*", "1.0")) is None or str(glob).count("*") > 1:
            raise BackupError("%s: the pattern %r would match other files; name the product before the *" % (folder / NAME, glob))
    return doc


def write(path: Path, text: str) -> None:
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8", newline="\n")
    os.replace(part, path)


def save(folder: Path, doc: dict) -> None:
    write(folder / NAME, json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


def files(folder: Path) -> list[str]:
    return sorted((p.name for p in folder.iterdir() if p.is_file() and p.name not in (NAME, SUMS)
                   and not p.name.endswith(".part")), key=str.lower)


def family(folder: Path, glob: str) -> list[str]:
    return [name for name in files(folder) if matches(name, glob)]


def wanted(folder: Path, doc: dict, ask=gh) -> list[dict]:
    """One row per file that belongs here, with its state."""
    rows = []
    latest = releases(sorted(doc["repos"]), ask)
    for repo, rule in sorted(doc["repos"].items(), key=lambda item: item[0].lower()):
        release = latest[repo]
        if release is None:
            rows.append({"repo": repo, "state": "unknown", "note": "no release, or no access to it"})
            continue
        if isinstance(rule, dict):
            glob = rule["source"]
            version = VERSION.search(release["tagName"])
            name = glob.replace("*", version.group(0) if version else release["tagName"], 1)
            rows.append(state(folder, glob, {"repo": repo, "name": name, "source": release["tagName"]}))
            continue
        for glob in rule:
            hits = [a for a in assets(release) if matches(a["name"], glob)]
            if not hits:
                rows.append({"repo": repo, "state": "unknown", "note": "%s has no asset like %s" % (release["tagName"], glob)})
            for asset in hits:
                digest = str(asset.get("digest") or "")
                rows.append(state(folder, glob, {"repo": repo, "name": asset["name"], "tag": release["tagName"], "size": asset["size"],
                                                 "sha256": digest[7:] if digest.startswith("sha256:") else ""}))
    for place, glob in sorted(doc["local"].items()):
        done = subprocess.run(["git", "-C", place, "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True)
        if done.returncode:
            rows.append({"repo": place, "state": "unknown", "note": "no Git repository there"})
            continue
        rows.append(state(folder, glob, {"repo": place, "name": glob.replace("*", done.stdout.strip(), 1), "local": place}))
    # A file that belongs to the current releases is no older one, whichever pattern finds it.
    taken = {str(row.get("name")).lower() for row in rows}
    for row in rows:
        row["older"] = [name for name in row.get("older", []) if name.lower() not in taken]
        taken |= {name.lower() for name in row["older"]}
        if row.get("state") == "leftover" and not row["older"]:
            row["state"] = "current"
    return rows


def state(folder: Path, glob: str, row: dict) -> dict:
    here = folder / row["name"]
    row["older"] = [name for name in family(folder, glob) if name.lower() != row["name"].lower()]
    if not here.is_file():
        row["state"] = "behind"
    elif "sha256" in row and not row["sha256"]:
        row["state"], row["older"] = "unknown", []
        row["note"] = "GitHub lists no SHA-256 for it, so it cannot be compared"
    elif row.get("sha256") and sha256(here) != row["sha256"]:
        row["state"] = "behind"
        row["note"] = "the file differs from the released one"
    else:
        row["state"] = "current" if not row["older"] else "leftover"
    return row


def fetch(folder: Path, row: dict, ask=gh) -> None:
    part = folder / (row["name"] + ".part")
    try:
        if row.get("local"):
            subprocess.run(["git", "-C", row["local"], "archive", "--format=zip", "-o", str(part), "HEAD"], check=True, capture_output=True)
        elif row.get("source"):
            ask(["api", "repos/%s/zipball/%s" % (row["repo"], row["source"])], part)
        else:
            if not row["sha256"]:
                raise BackupError("%s: GitHub lists no SHA-256 for %s" % (row["repo"], row["name"]))
            ask(["release", "download", row["tag"], "--repo", row["repo"], "--pattern", row["name"], "--output", str(part), "--clobber"])
            if part.stat().st_size != row["size"] or sha256(part) != row["sha256"]:
                raise BackupError("%s: the download does not match the released file" % row["name"])
        if row["name"].lower().endswith(".zip") and zipfile.ZipFile(part).testzip():
            raise BackupError("%s: the archive is damaged" % row["name"])
        os.replace(part, folder / row["name"])
    except (OSError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        raise BackupError("%s: %s" % (row["name"], exc)) from exc
    finally:
        part.unlink(missing_ok=True)


def sums_text(folder: Path) -> str:
    return "".join("%s *%s\n" % (sha256(folder / name), name) for name in files(folder))


def init(folder: Path, ask=gh) -> dict:
    """Map the archives in the folder to your own repositories, by the names in their latest releases."""
    doc = {"schema": 1, "repos": {}, "local": {}}
    if (folder / NAME).is_file():
        doc.update(load(folder))
    query = "query($after:String){viewer{repositories(first:50,after:$after,ownerAffiliations:OWNER,isFork:false){pageInfo{hasNextPage endCursor} nodes{%s}}}}" % RELEASE
    after, have = None, files(folder)
    while True:
        page = json.loads(ask(["api", "graphql", "-f", "query=" + query] + (["-f", "after=" + after] if after else [])))["data"]["viewer"]["repositories"]
        for repo in page["nodes"]:
            globs = sorted({g for a in assets(repo["latestRelease"]) if (g := pattern(a["name"]))})
            globs = [g for g in globs if any(matches(name, g) for name in have)]
            if globs:
                doc["repos"].setdefault(repo["nameWithOwner"], globs)
        if not page["pageInfo"]["hasNextPage"]:
            return doc
        after = page["pageInfo"]["endCursor"]


def followed(doc: dict) -> list[str]:
    out = list(doc["local"].values())
    for rule in doc["repos"].values():
        out += [rule["source"]] if isinstance(rule, dict) else rule
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="uabs backup", description=__doc__.split("\n\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", choices=["init", "check"], default="check")
    ap.add_argument("where", nargs="?", help="the backup folder (init)")
    ap.add_argument("--folder")
    ap.add_argument("--check", action="store_true", help="compare only (the default)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--add", metavar="OWNER/REPO")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        text = args.where or args.folder or (REMEMBERED.read_text(encoding="utf-8-sig").strip() if REMEMBERED.is_file() else "")
        if not text:
            raise BackupError("which folder? run `uabs backup init <folder>` once")
        folder = Path(text)
        if not folder.is_dir():
            raise BackupError("not a folder: %s" % folder)
        if args.action == "init":
            doc = init(folder)
            save(folder, doc)
            REMEMBERED.parent.mkdir(parents=True, exist_ok=True)
            write(REMEMBERED, str(folder.resolve()) + "\n")
        doc = load(folder)
        if args.add:
            globs = sorted({g for a in assets(releases([args.add])[args.add]) if (g := pattern(a["name"])) and a["name"].lower().endswith((".zip", ".7z", ".exe", ".msi"))})
            if not globs:
                raise BackupError("%s: its latest release has no archive; add {\"source\": \"Name-*-source.zip\"} to %s by hand" % (args.add, folder / NAME))
            doc["repos"][args.add] = globs
            save(folder, doc)
        rows = wanted(folder, doc)
        failed = []
        if args.apply:
            for row in rows:
                if row["state"] == "unknown":
                    continue
                try:
                    if row["state"] == "behind":
                        fetch(folder, row)
                        row["state"] = "updated"
                    if not (folder / row["name"]).is_file():
                        raise BackupError("%s is not in the folder; nothing older was removed" % row["name"])
                    for name in row["older"]:
                        (folder / name).unlink()
                    if row["older"] and row["state"] == "leftover":
                        row["state"] = "updated"
                except (BackupError, OSError) as exc:
                    row["state"], row["note"] = "failed", str(exc)
                    failed.append(row)
            write(folder / SUMS, sums_text(folder))
        listed = {line.split(" *", 1)[1]: line[:64] for line in (folder / SUMS).read_text(encoding="utf-8").splitlines() if " *" in line} \
            if (folder / SUMS).is_file() else {}
        sums_ok = set(listed) == set(files(folder))
        own = [name for name in files(folder) if not any(matches(name, g) for g in followed(doc))]
        behind = [row for row in rows if row["state"] not in ("current", "updated")]
        if args.json:
            print(json.dumps({"folder": str(folder), "rows": rows, "sums_current": sums_ok, "not_followed": own}, indent=1))
        else:
            for row in rows:
                extra = [row["note"]] if row.get("note") else []
                if row["older"]:
                    extra.append(("removed " if args.apply and row["state"] == "updated" else "older: ") + ", ".join(row["older"]))
                print("%-8s %s%s" % (row["state"], row.get("name") or row["repo"], "  (" + "; ".join(extra) + ")" if extra else ""))
            if own:
                print("your own files, never touched: " + ", ".join(own))
            print("%d of %d current%s" % (len(rows) - len(behind), len(rows), "" if sums_ok else "; %s does not list the real files (--apply rewrites it)" % SUMS))
        return 1 if behind or failed or not sums_ok else 0
    except (BackupError, OSError, ValueError, KeyError) as exc:
        print("backup: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
