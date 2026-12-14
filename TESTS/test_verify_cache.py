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
sys.path.insert(0, str(ROOT / "TOOLS"))

import release_gate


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


def case_clean_stat_same_size_rewrite(base, repo, r):
    # Git can report clean when a writer restores the mtime on Windows.
    # Reinstall the same stat entry deliberately so the test works on Unix too.
    git(repo, "config", "core.trustctime", "false")
    git(repo, "config", "core.checkStat", "minimal")
    source = repo / "a.txt"
    stamp = int(time.time()) - 30
    os.utime(source, (stamp, stamp))
    git(repo, "update-index", "--refresh")
    cmd = [sys.executable, str(TOOL), "run", "--", sys.executable, "-c",
           "from pathlib import Path; raise SystemExit(int(Path('a.txt').read_bytes() != b'one\\n'))"]
    def run():
        return subprocess.run(cmd, cwd=repo, capture_output=True, timeout=30)

    assert run().returncode == 0
    assert b"reused PASS" in run().stdout
    source.write_bytes(b"two\n")
    os.utime(source, (stamp, stamp))
    changed = run()
    assert changed.returncode == 1 and b"reused PASS" not in changed.stdout, changed.stdout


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


def case_failed_refresh_invalidates_old_pass(base, repo, r):
    cmd = [sys.executable, str(TOOL), "run"]
    check = ["--", sys.executable, "-c", "import os; raise SystemExit(int(os.environ['RESULT']))"]
    for options, code in [([], 0), (["--fresh"], 3), ([], 3)]:
        out = subprocess.run(cmd + options + check, cwd=repo, env=dict(os.environ, RESULT=str(code)),
                             capture_output=True, timeout=30)
        assert out.returncode == code, (out.stdout, out.stderr)
    assert not entries(repo)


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
    r.run(root=plain)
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
    r2.run()
    assert r2.count() == 1, "the unignored store must not change the key it records under"
    (repo2 / "a.txt").write_bytes(b"x\n")
    third = r2.run()
    assert "not ignored by Git" not in third.stderr, "the warning repeats"


def case_submodule_skips_reuse(base, repo, r):
    source = Path(base) / "sub-source"
    source.mkdir()
    sub_repo = make_repo(source)
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", str(sub_repo), "sub")
    git(repo, "config", "submodule.sub.ignore", "all")
    git(repo, "commit", "-qm", "add submodule")
    for contents in (b"first change\n", b"second change\n"):
        (repo / "sub" / "a.txt").write_bytes(contents)
        out = r.run()
        assert out.returncode == 0 and "without reuse" in out.stderr, out.stderr
    assert r.count() == 2 and not entries(repo), "untracked submodule state must never reuse a PASS"


def case_assume_unchanged_skips_reuse(base, repo, r):
    r.run()
    git(repo, "update-index", "--assume-unchanged", "a.txt")
    (repo / "a.txt").write_bytes(b"ignored edit\n")
    out = r.run()
    assert out.returncode == 0 and r.count() == 2 and "without reuse" in out.stderr


def case_malformed_entries_miss(base, repo, r):
    r.run()
    (entry,) = entries(repo)
    data = json.loads(entry.read_text())
    too_deep = "[" * 3000 + "]" * 3000
    wrong_key = "0" * 64
    fields = [
        {"seconds": "broken"}, {"seconds": float("nan")}, {"seconds": 10 ** 400},
        {"passed_at": time.time() + 600}, {"passed_at": 1e100}, {"key": wrong_key},
        {"command": "claimed for a different command"}, {"cwd": "elsewhere"}, {"extra": "different"},
        {"schema": float(data["schema"])},
    ]
    invalid = [too_deep, "!", json.dumps({"schema": data["schema"], "key": data["key"]})]
    invalid += [json.dumps(data | updates) for updates in fields]
    for text in invalid:
        entry.write_text(text)
        status = subprocess.run([sys.executable, str(TOOL), "status", "--root", str(repo)],
                                check=False, capture_output=True, text=True, timeout=15)
        assert status.returncode == 0, status.stderr
        out = r.run()
        assert out.returncode == 0 and "reused PASS" not in out.stdout, text
    assert r.count() == len(invalid) + 1


def case_gate_external_bytes_change(base, repo, r):
    (repo / ".gitignore").write_bytes(b".uabs-cache/\n/BUNDLED-TOOLS/cache/\n")
    dependency = repo / "BUNDLED-TOOLS" / "cache" / "archive.bin"
    dependency.parent.mkdir(parents=True)
    dependency.write_bytes(b"first")
    stat = dependency.stat()
    before = release_gate.reuse_inputs(repo)
    assert all(before)
    check = release_gate.Check("fixture", [sys.executable, "-c", "pass"])
    row = release_gate.Row(0, check, status="pass", exit=0)
    row.key = release_gate.verify_cache.make_key(before[0], check.cmd, "", before[1])
    assert release_gate.finish_reuse([row], repo, before) == (1, "")
    assert release_gate.verify_cache.lookup(repo, row.key, command=check.cmd, extra=before[1])
    row.status = "reused"
    dependency.write_bytes(b"other")
    os.utime(dependency, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    after = release_gate.reuse_inputs(repo)
    assert before[0] == after[0] and before[1] != after[1], "old metadata can hide changed bytes"
    count, note = release_gate.finish_reuse([row], repo, before)
    assert count == 0 and "changed" in note and row.status == "invalidated" and row.exit == 1


CASES = [case_hit, case_miss_after_edit, case_clean_stat_same_size_rewrite,
         case_miss_after_untracked, case_miss_after_stage_and_delete,
         case_failure_not_recorded, case_failed_refresh_invalidates_old_pass, case_max_age, case_fresh, case_key_and_command,
         case_tree_changes_during_run, case_not_git, case_status_and_clear, case_not_ignored_warns_once,
         case_submodule_skips_reuse, case_assume_unchanged_skips_reuse, case_malformed_entries_miss,
         case_gate_external_bytes_change]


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
