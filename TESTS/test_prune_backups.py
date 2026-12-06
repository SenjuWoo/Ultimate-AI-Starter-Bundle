"""prune_backups keeps the current release and one rollback, zips old version folders, keeps the
newest and the original of each backup, and never touches Git history, vendor trees, hash-named
copies or files that only look like backups."""

import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))
import prune_backups as pb  # noqa: E402

OLD = time.time() - 3 * 86400


def touch(path: Path, size: int = 10, age: float = 0.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    os.utime(path, (OLD + age, OLD + age))
    return path


def git(repo: Path, *args):
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def init_repo(repo: Path):
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "t@example.invalid")
    git(repo, "config", "user.name", "t")


def main() -> int:
    failures = []

    def check(ok, label):
        if not ok:
            failures.append(label)

    # 1. Releases, backups, snapshots under versions/, dated backup folders; compression on apply.
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "MyMod"
        for i, v in enumerate(["1.0.0", "1.9.0", "1.10.0"]):
            touch(proj / "dist" / ("MyMod-v%s.zip" % v), 1000, age=i)
        touch(proj / "dist" / "MyMod-Patch-v1.0.0.zip", 50)
        for i in range(3):
            touch(proj / ("config.json.bak-2026120%d" % i), 5, age=i)
        for i in range(3):
            touch(proj / "src" / ("a.txt.before-sync-2026120%d.bak" % (3 + i)), 5, age=i)
            touch(proj / ("cfg.2026120%d-101010.bak" % (1 + i)), 5, age=i)
        touch(proj / "notes.old", 5)
        for i, v in enumerate(["0.9.0", "1.0.0", "1.1.0"]):
            touch(proj / "dist" / "versions" / v / "MyMod.esp", 2000, age=i)
        for i in range(3):
            touch(proj / ".uabs" / "workspace-backup" / ("2026120%d-101010" % i) / "manifest.json", 7, age=i)
        touch(proj / "dist" / "MyMod-v0.1.0.zip", 9)
        os.utime(proj / "dist" / "MyMod-v0.1.0.zip", None)              # fresh

        rep = pb.scan(proj)
        gone = {r["path"] for r in rep["remove"]}
        kept = {r["path"]: r["why"] for r in rep["kept"]}
        check("dist/MyMod-v1.0.0.zip" in gone, "the oldest release archive goes")
        check("dist/MyMod-v1.10.0.zip" in kept and "dist/MyMod-v1.9.0.zip" in kept, "current and one rollback stay; 1.10 > 1.9")
        check(kept.get("dist/MyMod-v0.1.0.zip") == "changed in the last 15 minutes", "a fresh file is never removed")
        check("dist/MyMod-Patch-v1.0.0.zip" in kept, "another archive family keeps its own newest")
        check("config.json.bak-20261201" in gone and "config.json.bak-20261202" in kept
              and kept.get("config.json.bak-20261200") == "the original (oldest backup)",
              "a file keeps its newest backup and its original")
        check("src/a.txt.before-sync-20261204.bak" in gone and "cfg.20261202-101010.bak" in gone
              and "cfg.20261203-101010.bak" in kept and "cfg.20261201-101010.bak" in kept,
              "stamped backups group by the file they copy")
        check("notes.old" in kept, "a lone backup stays")
        check("dist/versions/0.9.0" in gone and "dist/versions/1.1.0" in kept, "version folders keep current and one rollback")
        check(".uabs/workspace-backup/20261201-101010" in gone and ".uabs/workspace-backup/20261202-101010" in kept
              and ".uabs/workspace-backup/20261200-101010" in kept, "dated backup folders keep the newest and the original")
        check((proj / "dist" / "MyMod-v1.0.0.zip").exists(), "a report changes nothing")

        freed, errors = pb.apply(rep)
        archive = proj / "dist" / "versions" / "0.9.0.snapshot.zip"
        check(not errors, "apply works: %s" % errors)
        check(not (proj / "dist" / "versions" / "0.9.0").exists() and archive.is_file(), "an old version folder is zipped")
        with zipfile.ZipFile(archive) as zf:
            check(zf.read("0.9.0/MyMod.esp") == b"x" * 2000, "the zip holds the folder's files intact")
        check(freed == rep["reclaim_bytes"] - archive.stat().st_size, "freed space counts the zip that was written")
        check((proj / "dist" / "MyMod-v1.10.0.zip").exists() and (proj / "config.json.bak-20261200").exists(),
              "apply keeps what the report kept")
        os.utime(archive, (OLD, OLD))                                    # as if written days ago
        again = pb.scan(proj)
        check(not again["remove"], "a second run finds nothing (the zip without a Git tag stays)")
        check({r["path"]: r["why"] for r in again["kept"]}.get("dist/versions/0.9.0.snapshot.zip") == "no Git tag for this version",
              "the zip joins its folders' family and says why it stays")

    # 2. A snapshot-folder project root (FaceForge layout): version copies, root installers, CURRENT.txt.
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "Tool"
        touch(proj / "STATE.md", 5)
        (proj / "CURRENT.txt").write_text("Tool 0.24.0\n", encoding="utf-8")
        for i, v in enumerate(["0.23.0", "0.24.0", "0.25.0", "0.26.0"]):
            touch(proj / ("Tool %s" % v) / "src" / "main.cs", 300, age=i)
            touch(proj / ("Tool-%s-STANDALONE.exe" % v), 400, age=i)
        touch(proj / "Docs 2.0" / "a.md", 5)                             # lone versioned folder: not a snapshot
        rep = pb.scan(proj)
        gone = {r["path"] for r in rep["remove"]}
        kept = {r["path"]: r["why"] for r in rep["kept"]}
        check(gone == {"Tool 0.23.0", "Tool-0.23.0-STANDALONE.exe", "Tool-0.24.0-STANDALONE.exe"},
              "root version copies and installers keep current + rollback; got %s" % sorted(gone))
        check(kept.get("Tool 0.24.0") == "named in CURRENT.txt", "the folder CURRENT.txt names always stays")
        check("Docs 2.0" not in gone, "a lone versioned folder at a root is left alone")

    # 3. Names that must never be judged.
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "Workspace"
        for i, v in enumerate(["3.0.0", "3.2.2", "3.2.3"]):
            touch(proj / "versions" / ("For Honor %s" % v) / "a.esp", 100, age=i)
        for i, h in enumerate(["265e55b3047b4e8c88500ff5fe13d730", "70b4137c7ec84d9a9f9ece1c26086a63", "c6a84f13b6ac4043a3872feadb9e6c9b"]):
            touch(proj / "sandbox" / "backups" / ("aob-gen-" + h) / "x.bin", 100, age=i)
        touch(proj / "sandbox" / "backups" / "projects.db", 100)
        touch(proj / "Backup Docs" / "guide.md", 100)
        touch(proj / "Q--Backup-Some-Project" / "t.jsonl", 100)
        touch(proj / "old" / "invoice-20240101.pdf", 100)                # user files in old/ stay
        touch(proj / "old" / "invoice-20240201.pdf", 100, age=1)
        for name in ("notes.old.txt", "notes.old.md", "song.old.wav", "song.old.mp3", "a.original", "a.origin",
                     "settings.backup.yaml", "settings.backup.json"):
            touch(proj / "misc" / name, 10)
        for vendor in ("Vendor", "ThirdParty", "External", "deps"):
            for i, v in enumerate(["1.0", "2.0", "3.0"]):
                touch(proj / vendor / "dist" / ("lib-%s.zip" % v), 10, age=i)
        for i, v in enumerate(["1.0", "2.0", "3.0"]):
            touch(proj / "build" / "downloads" / ("dep-%s.zip" % v), 10, age=i)
            touch(proj / "local" / ("fabric-1.2%s-template.zip" % v), 10, age=i)
        for i, day in enumerate(("20", "23", "26")):
            touch(proj / ".build" / ("install-backup-202611%s-020345" % day) / "f", 100, age=i)
        gone = {r["path"] for r in pb.scan(proj)["remove"]}
        check(gone == {"versions/For Honor 3.0.0", ".build/install-backup-20261123-020345"},
              "only real version copies and dated backups are judged (hash-named copies are not); got %s" % sorted(gone))

    # 4. Git: tracked files in the repo and in a nested repo stay; an unreadable repo is skipped.
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "Forge"
        init_repo(repo)
        touch(repo / "settings.json.bak-1", 5)
        touch(repo / "settings.json.bak-2", 5, age=1)
        for i, v in enumerate(["1.0.0", "1.1.0", "1.2.0"]):
            touch(repo / "releases" / ("Forge-v%s.zip" % v), 50, age=i)
        git(repo, "add", "settings.json.bak-1", "releases/Forge-v1.0.0.zip")
        git(repo, "commit", "-qm", "x")
        sub = repo / "sub"
        init_repo(sub)
        for i, v in enumerate(["1.0.0", "1.1.0", "1.2.0"]):
            touch(sub / "dist" / ("Sub-%s.zip" % v), 50, age=i)
        touch(sub / "cfg.bak-1", 5)
        touch(sub / "cfg.bak-2", 5, age=1)
        git(sub, "add", "-A")
        git(sub, "commit", "-qm", "x")
        rep = pb.scan(repo)
        kept = {r["path"]: r["why"] for r in rep["kept"]}
        check(kept.get("settings.json.bak-1") == "tracked by git" and kept.get("releases/Forge-v1.0.0.zip") == "tracked by git",
              "tracked files are history and stay")
        check(kept.get("sub/dist/Sub-1.0.0.zip") == "tracked by git" and kept.get("sub/cfg.bak-1") == "tracked by git",
              "files tracked in a nested repository stay")
        check(not rep["remove"], "nothing untracked was old enough to go: %s" % rep["remove"])
        for i, v in enumerate(["1.0.0", "1.1.0", "1.2.0"]):              # a version folder with its own repo
            init_repo(repo / "versions" / ("App %s" % v))
            touch(repo / "versions" / ("App %s" % v) / "a.txt", 5, age=i)
        kept = {r["path"]: r["why"] for r in pb.scan(repo)["kept"]}
        check(kept.get("versions/App 1.0.0") == "holds a Git repository", "a folder holding a repository is never judged")
        saved = os.environ.get("PATH", "")
        os.environ["PATH"] = tmp                                         # no git on PATH
        try:
            pb.scan(repo)
            failures.append("a repository git cannot read was judged anyway")
        except pb.GitUnreadable:
            pass
        finally:
            os.environ["PATH"] = saved

    # 5. Read-only files are removed; a missing folder is exit 2.
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "P"
        for i in range(3):
            touch(proj / ("x.cfg.bak-%d" % (i + 1)), 5, age=i)
        os.chmod(proj / "x.cfg.bak-2", stat.S_IREAD)
        rep = pb.scan(proj)
        freed, errors = pb.apply(rep)
        check(not errors and not (proj / "x.cfg.bak-2").exists(), "a read-only backup is removed: %s" % errors)
    check(pb.main([str(Path(tempfile.gettempdir()) / "no-such-project-x9")]) == 2, "a missing folder exits 2")

    # 6. Snapshot zips: one family with the version folders; an old zip goes only when Git has its tag.
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "Forge"
        init_repo(repo)
        touch(repo / "STATE.md", 5)
        git(repo, "add", "STATE.md")
        git(repo, "commit", "-qm", "x")
        git(repo, "tag", "v1.0.0")
        git(repo, "tag", "1.1.0")                                       # a tag without the v counts too
        git(repo, "tag", "v3.0.0")
        for i, v in enumerate(["1.0.0", "1.1.0", "1.2.0", "1.3.0"]):
            touch(repo / "artifacts" / ("v%s.snapshot.zip" % v), 1000, age=i)
        for i, v in enumerate(["1.4.0", "1.5.0"]):
            touch(repo / "artifacts" / ("v" + v) / "a.txt", 100, age=10 + i)
        for i, v in enumerate(["3.0.0", "3.1.0", "3.2.0"]):              # the folder of an old zip is still here
            touch(repo / "snapshots" / v / "a.txt", 100, age=i)
        touch(repo / "snapshots" / "3.0.0.snapshot.zip", 70)
        for i, v in enumerate(["2.0.0", "2.1.0", "2.2.0"]):              # zips only, every one tagged
            git(repo, "tag", "v" + v)
            touch(repo / "releases" / ("Tool %s.snapshot.zip" % v), 40, age=i)
        names = ["triage-336611756b2d4fb8bf6bf42275ac0baf", "aob-gen-265e55b3047b4e8c88500ff5fe13d730",
                 "rea-545bd512-2194-410c-9495-a38013b3a79c"]
        for i, h in enumerate(names):
            touch(repo / "sandbox" / "backups" / h / "x.bin", 300, age=i)
        touch(repo / "maintain.cmd", 5)

        rep = pb.scan(repo)
        gone = {r["path"] for r in rep["remove"]}
        kept = {r["path"]: r["why"] for r in rep["kept"]}
        check({"artifacts/v1.0.0.snapshot.zip", "artifacts/v1.1.0.snapshot.zip"} <= gone,
              "an old snapshot zip with a Git tag (v1.0.0 or 1.1.0) is a candidate; got %s" % sorted(gone))
        check(kept.get("artifacts/v1.2.0.snapshot.zip") == "no Git tag for this version"
              and kept.get("artifacts/v1.3.0.snapshot.zip") == "no Git tag for this version",
              "an old snapshot zip without a tag stays, with the reason")
        check(kept.get("artifacts/v1.5.0") == "newest 1 of 6" and kept.get("artifacts/v1.4.0") == "newest 2 of 6",
              "the newest version folders stay: zips and folders are one family")
        check("releases/Tool 2.0.0.snapshot.zip" in gone and kept.get("releases/Tool 2.2.0.snapshot.zip") == "newest 1 of 3"
              and kept.get("releases/Tool 2.1.0.snapshot.zip") == "newest 2 of 3",
              "in a zip-only family the newest two stay even with tags; the third goes")
        check("snapshots/3.0.0" in gone and kept.get("snapshots/3.0.0.snapshot.zip", "").startswith("its folder is still here"),
              "a zip this run would write is never a candidate in that run")
        check(not any(p.startswith("sandbox/") for p in gone) and not any(p.startswith("sandbox/") for p in kept),
              "hash-named copies are not judged (a digit run in a hash is not a date)")
        piles = rep["left_to_owner"]
        check(len(piles) == 1 and piles[0]["path"] == "sandbox/backups" and piles[0]["entries"] == 3
              and piles[0]["bytes"] == 900 and piles[0]["names"] == sorted(names) and "maintain.cmd" in piles[0]["owner"],
              "the hash-named pile is named with its entry count, size and owner: %s" % piles)

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pb.main([str(repo)])
        text = out.getvalue()
        check(code == 0 and "left to the owner tool" in text and "sandbox/backups" in text and "3 entries" in text,
              "the text report names the pile: %s" % text)
        check("no Git tag for this version" in text and "kept:" in text, "the text report shows what was kept and why")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pb.main([str(repo), "--json"])
        check(code == 0 and json.loads(out.getvalue())["left_to_owner"][0]["entries"] == 3, "JSON carries left_to_owner")

        with contextlib.redirect_stdout(io.StringIO()):
            code = pb.main([str(repo), "--apply"])
        check(code == 0, "apply exits 0")
        check(not (repo / "artifacts" / "v1.0.0.snapshot.zip").exists() and not (repo / "artifacts" / "v1.1.0.snapshot.zip").exists(),
              "apply removes the tagged old zips")
        check(all((repo / "artifacts" / n).exists() for n in ("v1.2.0.snapshot.zip", "v1.3.0.snapshot.zip", "v1.4.0", "v1.5.0")),
              "apply keeps untagged zips and the newest folders")
        check(not (repo / "snapshots" / "3.0.0").exists() and (repo / "snapshots" / "3.0.0.snapshot.zip").is_file()
              and (repo / "snapshots" / "3.1.0").is_dir(), "the old folder is zipped and its zip survives the run")
        with zipfile.ZipFile(repo / "snapshots" / "3.0.0.snapshot.zip") as zf:
            check(zf.read("3.0.0/a.txt") == b"x" * 100, "the zip written this run holds the folder")
        check(all((repo / "sandbox" / "backups" / h / "x.bin").is_file() for h in names), "apply leaves the hash-named pile alone")

    # 7. A pile alone is never reported as a bare "0 item(s)".
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "Kit"
        touch(proj / "sandbox" / "backups" / "ue4ss-9a01e35f0b1c4d2e8f7a6b5c4d3e2f1a" / "f", 50)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pb.main([str(proj)])
        head = out.getvalue().splitlines()[0]
        check("0 item(s)" in head and "1 folder(s) left to the owner tool" in head and "maintenance command owns it" in out.getvalue(),
              "a pile is in the headline even with nothing to remove: %s" % out.getvalue())

    # 8. Field lessons 2026-12-04: "<App> Backups/update-YYYY-MM-DD-HHMMSS" folders, Blender
    # .blend1 copies, a release zip the build pins, clones under an ignored scratch folder.
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "Mod"
        init_repo(repo)
        touch(repo / "STATE.md", 5)
        for i, stamp in enumerate(("2026-12-01-101010", "2026-12-02-101010", "2026-12-03-101010")):
            touch(repo / "Grabber Backups" / ("update-" + stamp) / "a.bin", 100, age=i)
        touch(repo / "work" / "scene.blend", 50)
        touch(repo / "work" / "scene.blend1", 40)
        for i, v in enumerate(("3.1.0", "3.1.1", "3.1.2", "3.2.0", "3.3.0")):
            touch(repo / "releases" / ("Mod-%s.zip" % v), 30, age=i)
        (repo / "build_release.py").write_text("PINNED = 'releases/Mod-3.1.1.zip'\n", encoding="utf-8")
        (repo / "CHANGELOG.md").write_text("3.1.0 shipped as Mod-3.1.0.zip\n", encoding="utf-8")
        (repo / ".gitignore").write_text("work/\nreleases/\nGrabber Backups/\n", encoding="utf-8")
        init_repo(repo / "work" / "ref" / "upstream")
        touch(repo / "work" / "ref" / "upstream" / "big.bin", 500)
        git(repo, "add", "STATE.md", "build_release.py", "CHANGELOG.md", ".gitignore")
        git(repo, "commit", "-qm", "init")
        rep = pb.scan(repo)
        gone = {r["path"] for r in rep["remove"]}
        kept = {r["path"]: r["why"] for r in rep["kept"]}
        check("Grabber Backups/update-2026-12-02-101010" in gone and "Grabber Backups/update-2026-12-03-101010" not in gone,
              "dashed update-* stamps inside '<App> Backups' are judged: %s" % sorted(gone))
        check("work/scene.blend1" in gone, "a .blend1 beside its .blend is reclaimable: %s" % sorted(gone))
        check(kept.get("releases/Mod-3.1.1.zip", "").startswith("build input"), "a zip the build names is kept: %s" % kept)
        check("releases/Mod-3.1.0.zip" in gone, "a changelog mention does not pin a zip: %s" % sorted(gone))
        check([c["path"] for c in rep["ignored_clones"]] == ["work/ref/upstream"] and rep["ignored_clones"][0]["bytes"] >= 500,
              "a clone under an ignored folder is reported: %s" % rep["ignored_clones"])
        check((repo / "work" / "ref" / "upstream" / "big.bin").is_file(), "the clone itself is untouched by a scan")

    # 9. A game install is not a project: authors' .bak copies under chars/, stages/ and
    # sound/ are content, not this project's backups (lessons 2026-12-04 and 2026-12-05;
    # plain folder, no git, so nothing protects them but the skip). A .bak outside those
    # trees in the same folder is still judged.
    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp) / "GameInstall"
        for sub, name in (("chars", "hero.zip.bak"), ("stages", "arena.pak.bak"), ("sound", "song.ogg.bak")):
            for i, suffix in enumerate(("", "2", "3")):
                touch(proj / sub / (name + suffix), 10, age=i)
        for i, suffix in enumerate(("", "2", "3")):
            touch(proj / ("notes.txt.bak" + suffix), 10, age=i)
        rep = pb.scan(proj)
        gone = {r["path"] for r in rep["remove"]}
        check(not any(p.startswith(("chars/", "stages/", "sound/")) for p in gone),
              "install content trees are never judged: %s" % sorted(gone))
        check("notes.txt.bak2" in gone, "a backup outside the content trees is still judged: %s" % sorted(gone))

    for line in failures:
        print("FAIL: " + line)
    print("prune backups: %s" % ("FAIL" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
