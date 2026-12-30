"""Machine-wide resource locks: one holder at a time, stale locks taken over. Temp lock dir only."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))


def main() -> int:
    failures = []

    def check(ok, label):
        if not ok:
            failures.append(label)

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["UABS_LOCK_DIR"] = tmp
        import machine_lock as ml

        ok, info = ml.acquire("GPU", "gpu-forge tune")
        check(ok and info["resource"] == "gpu", "the first holder gets the lock")
        ok, info = ml.acquire("gpu", "minecraft verify")
        check(not ok and info["holder"] == "gpu-forge tune", "a second holder is told who has it")
        ok, _ = ml.acquire("gpu", "gpu-forge  tune")
        check(ok, "the same holder may take it again")
        check(ml.main(["acquire", "gpu", "--holder", "other"]) == 3, "the CLI exits 3 when busy")

        try:
            ml.release("gpu", "other")
            failures.append("another holder released a live lock")
        except PermissionError:
            pass
        check(ml.release("gpu", "gpu-forge tune") and ml.read("gpu") is None, "the holder releases it")

        # A lapsed TTL or a dead owning process frees the lock.
        path = Path(tmp) / "screen.json"
        path.write_text(json.dumps({"resource": "screen", "holder": "old", "pid": 0, "since": "x",
                                    "expires": time.time() - 1}), encoding="utf-8")
        ok, info = ml.acquire("screen", "wpforge capture")
        check(ok and info["holder"] == "wpforge capture", "an expired lock is taken over")
        path.write_text(json.dumps({"resource": "screen", "holder": "old", "pid": 999999, "since": "x",
                                    "expires": time.time() + 600}), encoding="utf-8")
        check(ml.stale(json.loads(path.read_text(encoding="utf-8"))) == "process gone", "a dead owner is stale")
        ok, _ = ml.acquire("screen", "minecraft client")
        check(ok, "a lock whose process is gone is taken over")
        check([r["resource"] for r in ml.status()] == ["screen"], "status lists held locks")

        # A record of the wrong shape is corrupt, not a crash; a bad name is exit 2.
        for junk in ("[]", '{"expires": "x"}', "{bad"):
            (Path(tmp) / "odd.json").write_text(junk, encoding="utf-8")
            ok, _ = ml.acquire("odd", "agent " + junk)
            check(ok, "a malformed lock record is taken over: " + junk)
            ml.release("odd")
        check(ml.main(["acquire", "!!!", "--holder", "x"]) == 2, "an empty resource name exits 2")

        # `run` holds a slot for one command and gives back its exit code; two slots let two run.
        tool = [sys.executable, str(ROOT / "TOOLS" / "machine_lock.py"), "run"]
        mark = str(Path(tmp) / "marks.txt")
        # Each command waits until `together` commands have started (at most 30 s), so a slow PC cannot
        # turn "both at once" into "one after the other".
        # Two processes appending to one file can write over each other on Windows, so each mark
        # is written while a guard file is held.
        code = ("import os, sys, time\n"
                "def mark(sign):\n"
                "    while True:\n"
                "        try: guard = os.open(sys.argv[1] + '.guard', os.O_CREAT | os.O_EXCL); break\n"
                "        except OSError: time.sleep(0.01)\n"
                "    with open(sys.argv[1], 'a') as f: f.write(sign)\n"
                "    os.close(guard); os.remove(sys.argv[1] + '.guard')\n"
                "mark('+'); end = time.time() + 30\n"
                "while open(sys.argv[1]).read().count('+') < int(sys.argv[2]) and time.time() < end: time.sleep(0.05)\n"
                "time.sleep(0.3); mark('-'); sys.exit(7)")
        def together(*options, meet=1):
            Path(mark).write_text("", encoding="utf-8")
            jobs = [subprocess.Popen(tool + ["load", *options, "--", sys.executable, "-c", code, mark, str(meet)],
                                     stderr=subprocess.DEVNULL, env=dict(os.environ, UABS_LOCK_DIR=tmp)) for _ in range(2)]
            codes = [job.wait(60) for job in jobs]
            return codes, Path(mark).read_text(encoding="utf-8")
        check(together() == ([7, 7], "+-+-"), "run: one at a time, exit code kept")
        check(together("--slots", "2", meet=2)[1] == "++--", "run --slots 2: both at once")
        check(not [r for r in ml.status() if r["resource"].startswith("load")], "run releases its slot")
        ml.acquire("load", "someone else")
        busy = subprocess.run(tool + ["load", "--wait", "0", "--", sys.executable, "-c", ""], capture_output=True,
                              text=True, env=dict(os.environ, UABS_LOCK_DIR=tmp))
        check(busy.returncode == 3 and "someone else" in busy.stderr, "run: a busy resource exits 3 and names the holder")
        ml.release("load")

        # Two agents that both saw one stale lock: only one wins the takeover.
        # Several rounds: the old unlink-then-create gap let a second winner
        # through occasionally (seen on CI), so one round was not proof.
        import threading
        for round_no in range(10):
            (Path(tmp) / "race.json").write_text(json.dumps({"resource": "race", "holder": "old", "pid": 0,
                                                             "since": "x", "expires": time.time() - 1}), encoding="utf-8")
            wins, errors, barrier = [], [], threading.Barrier(8)

            def contend(i):
                barrier.wait()
                try:
                    if ml.acquire("race", "agent %d" % i)[0]:
                        wins.append(i)
                except Exception as exc:  # a contender must lose cleanly, never crash out
                    errors.append(repr(exc))
            threads = [threading.Thread(target=contend, args=(i,)) for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            check(len(wins) == 1, "exactly one agent wins a stale lock (round %d), got %d" % (round_no, len(wins)))
            check(not errors, "no contender raised (round %d): %s" % (round_no, errors[:2]))
            ml.release("race")
        check(not list(Path(tmp).glob("*.takeover")), "no takeover guard is left behind")

    for line in failures:
        print("FAIL: " + line)
    print("machine lock: %s" % ("FAIL" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
