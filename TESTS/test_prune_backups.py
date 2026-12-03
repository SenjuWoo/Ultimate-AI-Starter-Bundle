"""prune_backups keeps the current release and one rollback, zips old version folders, keeps the
newest and the original of each backup, and never touches Git history, vendor trees, hash-named
copies or files that only look like backups."""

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
        check(not pb.scan(proj)["remove"], "a second run finds nothing (the zip is not judged again)")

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

    for line in failures:
        print("FAIL: " + line)
    print("prune backups: %s" % ("FAIL" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
