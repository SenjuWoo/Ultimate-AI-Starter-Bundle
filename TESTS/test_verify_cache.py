"""verify_cache reuses a PASS only for the same command on the identical tree.

A wrong skip is a silent false PASS, so every way the tree can change must miss:
an edit, a new untracked file, a staged change, a deletion. A failure is never
recorded, an old PASS expires, --fresh always runs, and outside Git it always
runs. Each case drives the real CLI against a throwaway Git repository.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "TOOLS" / "verify_cache.py"
GIT_ID = ["-c", "user.name=gate", "-c", "user.email=gate@example.invalid", "-c", "commit.gpgsign=false"]


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo)] + GIT_ID + list(args), check=True, capture_output=True)


def make_repo(base, ignore_store=True):
    repo = Path(base) / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "a.txt").write_bytes(b"one\n")
    (repo / "b.txt").write_bytes(b"two\n")
    if ignore_store:
        (repo / ".gitignore").write_bytes(b".uabs-cache/\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    return repo


class Runner:
    """Runs `verify_cache run` with a command that counts its own executions."""

    def __init__(self, base, repo):
        self.repo, self.counter = repo, Path(base) / "runs.txt"

    def run(self, *extra, code=0, root=None):
        body = "open(r'%s','a').write('x'); raise SystemExit(%d)" % (self.counter, code)
        cmd = [sys.executable, str(TOOL), "run", "--root", str(root or self.repo)] + list(extra) + [
            "--", sys.executable, "-c", body]
        out = subprocess.run(cmd, capture_output=True, text=True, cwd=str(root or self.repo))
        return out

    def count(self):
        return len(self.counter.read_text()) if self.counter.exists() else 0


def entries(repo):
    store = repo / ".uabs-cache" / "verify"
    return sorted(p for p in store.glob("*.json")) if store.is_dir() else []


def case_hit(base, repo, r):
    first = r.run()
    second = r.run()
    assert first.returncode == 0 and second.returncode == 0
    assert r.count() == 1, "the second run on an identical tree must be reused"
    assert second.stdout.startswith("reused PASS (") and ", saved " in second.stdout, second.stdout


def case_miss_after_edit(base, repo, r):
    r.run()
    (repo / "a.txt").write_bytes(b"changed\n")
    r.run()
    assert r.count() == 2, "an edit to a tracked file must change the key"
    (repo / "a.txt").write_bytes(b"one\n")
    r.run()
    assert r.count() == 2, "restoring the exact bytes is the same tree again"


def case_miss_after_untracked(base, repo, r):
    r.run()
    (repo / "new.txt").write_bytes(b"new\n")
    r.run()
    assert r.count() == 2, "a new untracked file must change the key"
    (repo / "new.txt").write_bytes(b"newer\n")
    r.run()
    assert r.count() == 3, "editing an untracked file must change the key"


def case_miss_after_stage_and_delete(base, repo, r):
    r.run()
    (repo / "b.txt").write_bytes(b"staged\n")
    git(repo, "add", "b.txt")
    r.run()
    assert r.count() == 2, "a staged change must change the key"
    (repo / "a.txt").unlink()
    r.run()
    assert r.count() == 3, "a deleted file must change the key"


def case_failure_not_recorded(base, repo, r):
    out = r.run(code=3)
    assert out.returncode == 3, "the exit code passes through"
    assert not entries(repo), "a failure was recorded"
    out = r.run(code=3)
    assert out.returncode == 3 and r.count() == 2, "a failure must run again"


def case_max_age(base, repo, r):
    r.run()
    (entry,) = entries(repo)
    data = json.loads(entry.read_text())
    data["passed_at"] = time.time() - 8 * 86400
    entry.write_text(json.dumps(data))
    r.run()
    assert r.count() == 2, "a PASS older than --max-age-days must not be reused"
    r.run("--max-age-days", "0.000000001")
    assert r.count() == 3, "--max-age-days applies to fresh entries too"


def case_fresh(base, repo, r):
    r.run()
    r.run("--fresh")
    assert r.count() == 2, "--fresh must always run"
    r.run()
    assert r.count() == 2, "--fresh still records its PASS"


def case_key_and_command(base, repo, r):
    r.run()
    r.run("--key", "tool 2.0")
    assert r.count() == 2, "--key is part of the key"
    out = subprocess.run([sys.executable, str(TOOL), "run", "--root", str(repo), "--", sys.executable, "-c",
                          "open(r'%s','a').write('x')  # other" % r.counter], capture_output=True, text=True)
    assert out.returncode == 0 and r.count() == 3, "a different command is a different key"


def case_tree_changes_during_run(base, repo, r):
    body = "open(r'%s','w').write('made')" % (repo / "made.txt")
    out = subprocess.run([sys.executable, str(TOOL), "run", "--root", str(repo), "--", sys.executable, "-c", body],
                         capture_output=True, text=True)
    assert out.returncode == 0
    assert not entries(repo), "a PASS on a tree that changed while it ran was recorded"
    assert "tree changed" in out.stderr


def case_not_git(base, repo, r):
    plain = Path(base) / "plain"
    plain.mkdir()
    first = r.run(root=plain)
    second = r.run(root=plain)
    assert first.returncode == 0 and r.count() == 2, "outside Git the command must always run"
    assert "not inside a Git work tree" in first.stderr
    assert not (plain / ".uabs-cache").exists(), "nothing may be recorded outside Git"


def case_status_and_clear(base, repo, r):
    r.run()
    status = subprocess.run([sys.executable, str(TOOL), "status", "--root", str(repo)], capture_output=True, text=True)
    assert status.returncode == 0 and "1 entry" in status.stdout and "valid" in status.stdout, status.stdout
    clear = subprocess.run([sys.executable, str(TOOL), "clear", "--root", str(repo)], capture_output=True, text=True)
    assert clear.returncode == 0 and "removed 1 entry" in clear.stdout
    assert not entries(repo)
    r.run()
    assert r.count() == 2, "after clear the command runs again"


def case_not_ignored_warns_once(base, repo, r):
    other = Path(base) / "other"
    other.mkdir()
    repo2 = make_repo(other, ignore_store=False)
    r2 = Runner(other, repo2)
    first = r2.run()
    assert "not ignored by Git" in first.stderr, first.stderr
    second = r2.run()
    assert r2.count() == 1, "the unignored store must not change the key it records under"
    (repo2 / "a.txt").write_bytes(b"x\n")
    third = r2.run()
    assert "not ignored by Git" not in third.stderr, "the warning repeats"


CASES = [case_hit, case_miss_after_edit, case_miss_after_untracked, case_miss_after_stage_and_delete,
         case_failure_not_recorded, case_max_age, case_fresh, case_key_and_command,
         case_tree_changes_during_run, case_not_git, case_status_and_clear, case_not_ignored_warns_once]


def main():
    failures = 0
    for case in CASES:
        with tempfile.TemporaryDirectory(prefix="uabs-vc-") as base:
            repo = make_repo(base)
            try:
                case(base, repo, Runner(base, repo))
                print("PASS %s" % case.__name__)
            except AssertionError as exc:
                failures += 1
                print("FAIL %s - %s" % (case.__name__, exc))
    print("verify cache: %s (%d cases)" % ("FAIL" if failures else "OK", len(CASES)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
