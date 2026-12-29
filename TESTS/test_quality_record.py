"""quality_record keeps a project's quality claim honest.

The failure it exists for: a model calls its own project good because the tasks
are done. Every case drives the real CLI against a throwaway Git repository:
a missing record, an unfilled template, scores without evidence, a 5 backed only
by reading the code, a verdict above its lowest score, a record that went stale
when the version or the source changed, and a valid record that stays current
when only progress files change.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "TOOLS" / "quality_record.py"
GIT_ID = ["-c", "user.name=gate", "-c", "user.email=gate@example.invalid", "-c", "commit.gpgsign=false"]


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo)] + GIT_ID + list(args), check=True,
                          capture_output=True, text=True).stdout.strip()


def cli(repo, *args):
    p = subprocess.run([sys.executable, str(TOOL)] + list(args) + ["--root", str(repo)],
                       capture_output=True, text=True)
    return p.returncode, p.stdout


def record(sha, version="1.0.0", verdict="solid", rows=None, weak=True, not_checked=True):
    rows = rows or [("Works as asked", 4, "run: launched it, every feature worked"),
                    ("Output quality", 4, "seen: renders compared to the reference"),
                    ("Robustness", 4, "cmd: pytest 120 passed"),
                    ("Docs", 4, "user: owner installed it from the README")]
    table = "\n".join("| %s | %s | %s |" % r for r in rows)
    text = ("# Quality assessment\n\nVersion: %s\nCommit: %s\nDate: 2026-12-04\n"
            "Assessor: test, fresh read\nVerdict: %s\nBar: the best mod in its category\n\n"
            "| Dimension | Score | Evidence |\n|---|---|---|\n%s\n\n" % (version, sha, verdict, table))
    if weak:
        text += "## Weakest points\n- the menu is slow\n\n"
    if not_checked:
        text += "## Not checked\n- nothing\n"
    return text


def main():
    failures = []

    def expect(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name + ("" if cond else " :: " + detail))
        if not cond:
            failures.append(name)

    with tempfile.TemporaryDirectory(prefix="uabs-quality-") as base:
        repo = Path(base) / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / "VERSION.txt").write_text("Thing 1.0.0\n", encoding="utf-8")
        (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "init")
        sha = git(repo, "rev-parse", "HEAD")
        q = repo / "QUALITY.md"

        code, out = cli(repo, "check")
        expect("missing record exits 2", code == 2, out)

        code, out = cli(repo, "init")
        text = q.read_text(encoding="utf-8")
        expect("init writes the template with version and commit",
               code == 0 and "Version: 1.0.0" in text and ("Commit: " + sha[:12]) in text, text[:300])
        code, out = cli(repo, "check")
        expect("an unfilled template is invalid", code == 1 and "problem:" in out, out)
        code, out = cli(repo, "init")
        expect("init never overwrites without --force", code == 1, out)

        q.write_text(record(sha), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a filled, evidenced record is current", code == 0, out)

        # 2026-12-29: a frame-time table made a good record "invalid" ('Scene' needs a whole score 1-5).
        other = "| Scene | 1.0.0 | 1.1.0 |\n|---|---|---|\n| Hall | 8.1 ms | 7.9 ms |\n\n"
        good = record(sha)
        q.write_text(good.replace("| Dimension", other + "| Dimension") + "\n" + other, encoding="utf-8")
        code, out = cli(repo, "check")
        expect("other three-column tables are not scores", code == 0, out)

        q.write_text(record(sha, rows=[("Works", 4, "it works"), ("Look", 4, "seen: ok"),
                                       ("Robust", 4, "cmd: ok"), ("Docs", 4, "cmd: ok")]), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a score without an evidence kind is invalid", code == 1 and "no evidence" in out, out)

        q.write_text(record(sha, rows=[("Works", 5, "file: read the code"), ("Look", 4, "seen: ok"),
                                       ("Robust", 4, "cmd: ok"), ("Docs", 4, "cmd: ok")]), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a 5 backed only by reading the code is invalid", code == 1 and "file: evidence alone" in out, out)

        q.write_text(record(sha, verdict="solid", rows=[("Works", 4, "run: ok"), ("Look", 2, "seen: lumpy"),
                                                        ("Robust", 4, "cmd: ok"), ("Docs", 4, "cmd: ok")]), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a verdict above the lowest score is invalid", code == 1 and "at most 'prototype'" in out, out)

        q.write_text(record(sha, weak=False), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a record with no weakest point is invalid", code == 1 and "weakest point" in out, out)

        q.write_text(record(sha, not_checked=False), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a record with no 'Not checked' section is invalid", code == 1 and "Not checked" in out, out)

        q.write_text(record(sha), encoding="utf-8")
        (repo / "STATE.md").write_text("progress\n", encoding="utf-8")
        (repo / "CHANGELOG.md").write_text("notes\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "records only")
        code, out = cli(repo, "check")
        expect("progress files alone keep the record current", code == 0, out)

        (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        code, out = cli(repo, "check")
        expect("an uncommitted source change makes it stale", code == 3 and "app.py" in out, out)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "code")
        code, out = cli(repo, "check")
        expect("a committed source change makes it stale", code == 3 and "app.py" in out, out)

        q.write_text(record(git(repo, "rev-parse", "HEAD")), encoding="utf-8")
        (repo / "VERSION.txt").write_text("Thing 1.1.0\n", encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a new version makes it stale", code == 3 and "now declares 1.1.0" in out, out)

        code, out = cli(repo, "check", "--json")
        data = json.loads(out)
        expect("--json reports state and reasons", data["state"] == "stale" and data["stale"], out)

        code, out = cli(repo, "status")
        expect("status is one line and exits 0", code == 0 and out.count("\n") == 1 and "quality: stale" in out, out)

        (repo / "PLAN.md").write_text("goal: g\n\n| ID | Task | Status | Depends on | Verify | Evidence |\n|---|---|---|---|---|---|\n"
                                      "| T1 | x | complete | - | `file:app.py` | `file:app.py` |\n", encoding="utf-8")
        ts = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "task_state.py"), "status", "--root", str(repo)],
                            capture_output=True, text=True)
        expect("task_state status shows the quality record beside the plan", "quality: stale" in ts.stdout, ts.stdout)

        # Defects reported by seven forge builders (2026-12-15).
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "version")
        head = git(repo, "rev-parse", "HEAD")
        q.write_text(record(head + " (tag v1.1.0)", version="1.1.0"), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a note after the sha in Commit is ignored", code == 0, out)

        rows = [("Works as asked", 4, "seen (1.1.0): every feature worked in the app"),
                ("Output quality", 4, "seen: renders compared to the reference"),
                ("Robustness", 4, "cmd: pytest 120 passed"),
                ("Docs", 4, "user: owner installed it from the README")]
        q.write_text(record(head, version="1.1.0", rows=rows), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a bracketed note before the evidence colon is accepted", code == 0, out)

        (repo / "VALIDATION.json").write_text("{}\n", encoding="utf-8")
        (repo / "CHECKSUMS-SHA256.txt").write_text("0  x\n", encoding="utf-8")
        code, out = cli(repo, "check")
        expect("generated release reports do not make it stale", code == 0, out)

        (repo / "app.py").write_text("x = 3\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "late fix")
        code, out = cli(repo, "check")
        expect("a late commit makes it stale before stamp", code == 3, out)
        code, out = cli(repo, "stamp")
        new_head = git(repo, "rev-parse", "--short=12", "HEAD")
        expect("stamp re-points the record at HEAD and keeps the scores",
               code == 0 and ("Commit: " + new_head) in q.read_text(encoding="utf-8")
               and "seen (1.1.0)" in q.read_text(encoding="utf-8"), out)
        code, out = cli(repo, "check")
        expect("the stamped record is current", code == 0, out)
        # A squash merge puts the assessed files on the branch under another commit.
        squashed = git(repo, "commit-tree", "HEAD^{tree}", "-p", "HEAD~1", "-m", "squashed")
        q.write_text(record(squashed, version="1.1.0"), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a commit merged by squash is current when the files are the same", code == 0, out)
        q.write_text(record(head, version="1.1.0"), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("an older commit with other files is stale", code == 3 and "app.py" in out, out)
        q.write_text(record("0" * 40, version="1.1.0"), encoding="utf-8")
        code, out = cli(repo, "check")
        expect("a commit the repository does not have is stale", code == 3 and "not in this repository" in out, out)
        code, out = cli(repo, "init", "--force", "--commit", head)
        expect("init --commit records the named commit",
               code == 0 and ("Commit: " + head[:12]) in q.read_text(encoding="utf-8"), out)

        pkg = Path(base) / "pkg"
        (pkg / "src" / "thing").mkdir(parents=True)
        (pkg / "src" / "thing" / "__init__.py").write_text('__version__ = "2.3.4"\n', encoding="utf-8")
        code, out = cli(pkg, "init")
        expect("the version is read from src/<pkg>/__init__.py",
               "Version: 2.3.4" in (pkg / "QUALITY.md").read_text(encoding="utf-8"), out)
        ps = Path(base) / "pspack"
        (ps / "lib").mkdir(parents=True)
        (ps / "lib" / "Pack.psm1").write_text("$script:PackVersion = '0.4.0'\n", encoding="utf-8")
        code, out = cli(ps, "init")
        expect("the version is read from lib/*.psm1 PackVersion",
               "Version: 0.4.0" in (ps / "QUALITY.md").read_text(encoding="utf-8"), out)

    print("\n%d failed" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
