"""Machine-wide resource locks: one holder at a time, stale locks taken over. Temp lock dir only."""

import json
import os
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
