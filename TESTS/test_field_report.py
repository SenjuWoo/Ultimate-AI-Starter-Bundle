"""A defect found in an owner's tool is recorded in that owner's folder, not patched
from outside and not dropped. Temp owners only; no real forge is touched."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))

import field_report as fr  # noqa: E402
import lesson_inbox  # noqa: E402

DATA = {"schema": 1, "owner_allowlist": ["github.com/SenjuWoo/"], "companions": {"demo-forge": {
    "title": "Demo Forge", "repo": "https://github.com/SenjuWoo/Demo-Forge",
    "install": {"kind": "source_only", "asset": None}, "markers": ["demo.cmd"], "platforms": ["windows"]},
    "ghost-forge": {
    "title": "Ghost Forge", "repo": "https://github.com/SenjuWoo/Ghost-Forge",
    "install": {"kind": "source_only", "asset": None}, "markers": ["ghost.cmd"], "platforms": ["windows"]}}}


def owner(tmp, git=True):
    root = Path(tmp) / "Demo-Forge"
    root.mkdir()
    (root / "demo.cmd").write_text("", encoding="ascii")
    if git:
        (root / ".git" / "info").mkdir(parents=True)
    return root


def record(tmp, **fields):
    args = {"title": "doctor crashes on a path with a space", "version": "1.2.0",
            "command": "demoforge doctor", "expected": "exit 0", "actual": "traceback",
            "workaround": "ran it from C:\\x", "found_in": "a mod project"}
    args.update(fields)
    return fr.record("demo-forge", data=DATA, search_roots=[tmp], today="2026-11-15", **args)


def main():
    failures = []

    def check(ok, label):
        if not ok:
            failures.append(label)

    with tempfile.TemporaryDirectory() as tmp:
        root = owner(tmp)
        result = record(tmp)
        folder = root.resolve() / "lesson-inbox"
        path = Path(result["path"])
        text = path.read_text(encoding="utf-8")
        check(path.parent == folder and result["state"] == "recorded", "first report is a lesson file in the owner")
        check(path.name.startswith("20261115-000000-defect-doctor-crashes"), "the file name carries time, kind and topic")
        check("# doctor crashes on a path with a space" in text and "Version: 1.2.0" in text
              and "- Target: demoforge doctor" in text and "- Recorded: 2026-11-15" in text, "file carries the facts")
        check("delete it" in (folder / "README.md").read_text(encoding="utf-8"), "the inbox tells the owner what to do")
        check("/lesson-inbox/" in (root / ".git" / "info" / "exclude").read_text(encoding="utf-8").split(),
              "the inbox is kept out of the owner's commits")

        # The same defect again is one file with a second date, not a duplicate.
        again = record(tmp, title="Doctor crashes on a path with a space")
        files = [p for p in folder.glob("*.md") if p.name != "README.md"]
        check(again["state"] == "seen-again" and len(files) == 1 and "- Seen again: 2026-11-15" in path.read_text(encoding="utf-8"),
              "a repeat is counted, not duplicated")

        record(tmp, title="package drops the licence file")
        check(len([p for p in folder.glob("*.md") if p.name != "README.md"]) == 2, "a different defect is a new file")
        listed = fr.open_reports(data=DATA, search_roots=[tmp])
        check(listed == {"demo-forge": {"path": str(folder), "titles": [
            "doctor crashes on a path with a space", "package drops the licence file"]}},
              "list names the open lesson files")

        # Rerunning never duplicates the exclude line.
        check((root / ".git" / "info" / "exclude").read_text(encoding="utf-8").split().count("/lesson-inbox/") == 1,
              "the exclude line is written once")

    with tempfile.TemporaryDirectory() as tmp:
        root = owner(tmp, git=False)
        home = os.path.expanduser("~")
        result = record(tmp, actual="failed in %s\\Projects\\Secret and %s" % (home, home.replace("\\", "/") + "/x"))
        text = Path(result["path"]).read_text(encoding="utf-8")
        check(home not in text and home.replace("\\", "/") not in text and "~" in text,
              "the home folder is not written into another owner's tree")
        check(not (root / ".git").exists(), "no .git is invented for an owner that has none")

    with tempfile.TemporaryDirectory() as tmp:
        # resolve_root normalizes owner_root's UnknownOwner to LessonError, so
        # record() raises that for both an unknown id and a missing install.
        try:
            fr.record("nope", title="x", data=DATA, search_roots=[tmp], today="2026-11-15")
        except lesson_inbox.LessonError as exc:
            check("demo-forge" in str(exc), "an unknown owner names the known ones")
        else:
            failures.append("an unknown owner was accepted")
        try:
            record(tmp)
        except lesson_inbox.LessonError as exc:
            check("not found" in str(exc), "an owner that is not on this machine is named")
        else:
            failures.append("a report was written for an owner that is not installed")

    # Lesson 2026-12-15: `lesson.py inbox Hermes-Vision-Forge` failed with "unknown
    # owner" while the files said 'Owner: Hermes-Vision-Forge'; owner ids match
    # without regard to case, and a report with no command still carries the
    # Owner/Kind/Target header lines lesson.py done reads.
    with tempfile.TemporaryDirectory() as tmp:
        root = owner(tmp)
        result = fr.record("Demo-Forge", title="no command given", data=DATA, search_roots=[tmp], today="2026-11-15")
        text = Path(result["path"]).read_text(encoding="utf-8")
        check(Path(result["path"]).parent == root.resolve() / "lesson-inbox", "a mixed-case owner id resolves")
        check("- Owner: demo-forge" in text and "- Kind: defect" in text and "- Target: -" in text,
              "a field report carries the Owner/Kind/Target lines lesson.py done needs")
        rows = lesson_inbox.inbox("DEMO-FORGE", data=DATA, search_roots=[tmp])
        check([r["title"] for r in rows] == ["no command given"] and rows[0]["owner"] == "demo-forge",
              "inbox matches the owner without regard to case and labels it with the registry id")
        lesson_inbox.done(result["path"], "test")
        check((root / "lesson-inbox" / "README.md").is_file(), "done keeps the inbox README when the last lesson closes")
        check(lesson_inbox.inbox("demo-forge", data=DATA, search_roots=[tmp]) == [], "an emptied inbox is zero lessons")

    # Lesson 2026-12-17: `lesson.py drop skyrim-forge` resolved the id through its
    # root_env to the installed runtime (%LOCALAPPDATA%/Skyrim-Tools/Skyrim-Forge), which
    # the owner's session never reads. A Git checkout under the tool roots whose
    # uabs-companion.json carries the id wins, and the result says why.
    with tempfile.TemporaryDirectory() as tmp:
        runtime = Path(tmp) / "runtime"
        runtime.mkdir()
        installed = owner(runtime, git=False)
        source = Path(tmp) / "src" / "DemoForge-dev"
        (source / ".git").mkdir(parents=True)
        (source / "uabs-companion.json").write_text(json.dumps({"schema": 1, "id": "demo-forge", "entry": {}}),
                                                     encoding="utf-8")
        result = lesson_inbox.drop("demo-forge", "outdated", "pin moved upstream", target="upstreams.json:x",
                                   data=DATA, search_roots=[str(runtime), str(Path(tmp) / "src")])
        check(Path(result["path"]).parent == source.resolve() / "lesson-inbox",
              "a registry id resolving to an installed copy writes to the source checkout")
        check("installed copy" in result["root_note"] and "uabs-companion.json id is demo-forge" in result["root_note"],
              "the drop says which root was chosen and why")
        check(not (installed / "lesson-inbox").exists(), "nothing is written to the installed copy")
        # No source checkout: today's behaviour, said out loud.
        alone = lesson_inbox.drop("demo-forge", "outdated", "another pin moved", data=DATA, search_roots=[str(runtime)])
        check(Path(alone["path"]).parent == installed.resolve() / "lesson-inbox" and "stays the target" in alone["root_note"],
              "with no source checkout the installed copy stays the target and the drop says so")
        # A directory given as the owner is used exactly as before.
        given = lesson_inbox.drop(str(installed), "outdated", "a third pin moved")
        check(Path(given["path"]).parent == installed.resolve() / "lesson-inbox" and given["root_note"] == "",
              "a directory path is used as given")

    # An owner lookup evaluates that owner alone; its row is the one the full report gives.
    with tempfile.TemporaryDirectory() as tmp:
        root = owner(tmp)
        full = fr.companion_registry.status([tmp], DATA)
        check(all(fr.companion_registry.status([tmp], dict(DATA, companions={cid: DATA["companions"][cid]}))[cid] == row
                  for cid, row in full.items()), "a one-companion status differs from the full report's row")
        check(fr.resolve_owner_explained("demo-forge", DATA, [tmp]) ==
              ("demo-forge", full["demo-forge"]["source_path"], "the owner's source checkout")
              and full["demo-forge"]["source_path"] == str(root), "the lookup and the full report name one root")

    # The bundle is an owner too, and the CLI prints one JSON object.
    with tempfile.TemporaryDirectory() as tmp:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = fr.main(["bundle", "--title", "demo", "--json", "--bundle-root", tmp])
        doc = json.loads(out.getvalue())
        check(code == 0 and Path(doc["path"]).parent == Path(tmp).resolve() / "lesson-inbox" and Path(doc["path"]).is_file(),
              "bundle defects are recorded in the bundle")

    # Regression (2026-12-05): --list as a script crashed with UnknownOwner for
    # every registry owner not installed here, because the script module and
    # the imported copy carried different exception classes. Subprocess exit 0
    # and parseable JSON, whatever this machine's registry holds.
    proc = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "field_report.py"), "--list", "--json"],
                          capture_output=True, text=True, timeout=120)
    try:
        json.loads(proc.stdout)
        parsed = True
    except ValueError:
        parsed = False
    check(proc.returncode == 0 and parsed,
          "field_report.py --list exits 0 with JSON on a machine with uninstalled owners (rc=%s, stderr=%s)"
          % (proc.returncode, proc.stderr.strip()[:200]))

    for line in failures:
        print("FAIL: " + line)
    print("field report: %s" % ("FAIL" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
