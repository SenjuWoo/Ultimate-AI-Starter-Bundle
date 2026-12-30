#!/usr/bin/env python3
"""claude_context_audit.py counts each API response once, includes advisor calls, finds
compactions and baselines, prices images only until the next compaction, and warns on a
compaction window that lets sessions grow past 400k."""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cca", ROOT / "TOOLS" / "claude_context_audit.py")
cca = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cca)


def png(w: int, h: int) -> str:
    head = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return base64.b64encode(head + struct.pack(">I", zlib.crc32(head[12:]))).decode()


def asst(mid: str, ctx: int, out: int = 100, model: str = "claude-opus-5-5", advisor: int = 0, cc: int = 0) -> list:
    it = {"type": "message", "input_tokens": 0, "cache_creation_input_tokens": cc,
          "cache_read_input_tokens": ctx - cc, "output_tokens": out,
          "cache_creation": {"ephemeral_1h_input_tokens": cc, "ephemeral_5m_input_tokens": 0}}
    iters = [it]
    if advisor:
        iters.append({"type": "advisor_message", "model": "claude-fable-5-2", "input_tokens": advisor,
                      "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 5000})
    usage = dict(it)
    usage["iterations"] = iters
    line = {"type": "assistant", "message": {"id": mid, "model": model, "usage": usage, "content": []}}
    return [line, line]  # Claude Code writes one line per content block with the same usage


def image_result() -> dict:
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t",
            "content": [{"type": "image", "source": {"type": "base64", "data": png(1500, 750)}}]}]}}


def write(path: Path, items: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(x) for x in items) + "\n", encoding="utf-8")


def build(tmp: Path) -> tuple:
    root = tmp / "projects"
    main = []
    main += asst("m1", 100_000, cc=100_000)
    main.append(image_result())
    main += asst("m2", 200_000)
    main += asst("m3", 360_000, advisor=300_000)
    main += asst("m4", 120_000, cc=120_000)        # compaction: 360k -> 120k
    main += asst("m5", 130_000)
    write(root / "p1" / "s1.jsonl", main)
    sub = root / "p1" / "s1" / "subagents" / "agent-a.jsonl"
    write(sub, asst("a1", 75_000, cc=75_000) + asst("a2", 80_000, model="claude-opus-5-5"))
    sub.with_suffix(".meta.json").write_text(json.dumps({"agentType": "implementer"}), encoding="utf-8")
    settings = tmp / "settings.json"
    settings.write_text(json.dumps({"autoCompactWindow": 750000,
                                    "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": "auto"}}}), encoding="utf-8")
    return root, settings


def test_counts_each_response_once_and_includes_advisor() -> None:
    with tempfile.TemporaryDirectory() as t:
        root, settings = build(Path(t))
        r = cca.audit(root, 30, settings)
        main = r["by_kind_model"]["main:opus"]
        assert main["requests"] == 5, main
        assert main["cache_read_input_tokens"] == 100_000 + 200_000 + 360_000 + 0 + 130_000 - 100_000 + 0, main
        assert r["advisor"]["calls"] == 1 and r["advisor"]["input_tokens"] == 300_000, r["advisor"]
        assert r["load_share_pct"]["advisor"] > 0
        assert r["by_kind_model"]["sub:opus"]["requests"] == 2


def test_baseline_compaction_and_images() -> None:
    with tempfile.TemporaryDirectory() as t:
        root, settings = build(Path(t))
        r = cca.audit(root, 30, settings)
        assert r["baseline_first_request"]["main"]["median"] == 100_000
        assert r["baseline_first_request"]["implementer"]["median"] == 75_000
        assert r["compactions"] == {"count": 1, "median_trigger": 360_000}, r["compactions"]
        img = r["images"]
        assert img["count"] == 1
        # 1500x750 is scaled to 1.15 MP: ~1533 tokens, re-read by requests m2 and m3 only (m4 compacted)
        assert 1400 < img["tokens"] < 1700, img
        assert img["reread_tokens"] == img["tokens"] * 2, img
        assert any("implementer" in a and "75k" in a for a in r["advice"]), r["advice"]


def test_window_applies_to_each_request_not_the_file() -> None:
    with tempfile.TemporaryDirectory() as t:
        root = Path(t) / "projects"
        old, new = asst("o1", 500_000), asst("n1", 100_000)
        for line in old:
            line["timestamp"] = "2020-01-01T00:00:00Z"
        write(root / "p" / "s.jsonl", old + new + [image_result()])   # file touched today
        r = cca.audit(root, 7, Path(t) / "missing.json")
        assert r["by_kind_model"]["main:opus"]["requests"] == 1, r["by_kind_model"]
        assert r["context"]["main"]["max"] == 100_000
        assert r["baseline_first_request"] == {}, "an old first request counted as today's baseline"
        assert r["images"]["count"] == 1 and r["images"]["reread_tokens"] == 0


def test_compaction_window_warnings() -> None:
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "s.json"
        p.write_text(json.dumps({"autoCompactWindow": 750000,
                                 "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": "auto"}}}), encoding="utf-8")
        w = cca.compaction_window(p)
        assert len(w["warnings"]) == 1 and "new model release" in w["warnings"][0], w
        p.write_text(json.dumps({"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": "1M"}}}), encoding="utf-8")
        assert cca.compaction_window(p)["warnings"], "a 1M per-model window is not flagged"
        p.write_text(json.dumps({"autoCompactWindow": 300000}), encoding="utf-8")
        assert cca.compaction_window(p)["warnings"] == []
        old = os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")
        os.environ["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = "500k"
        try:
            assert any("CLAUDE_CODE_AUTO_COMPACT_WINDOW" in x for x in cca.compaction_window(p)["warnings"])
        finally:
            if old is None:
                os.environ.pop("CLAUDE_CODE_AUTO_COMPACT_WINDOW", None)
            else:
                os.environ["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = old


def test_cli_json_and_text() -> None:
    import subprocess
    with tempfile.TemporaryDirectory() as t:
        root, settings = build(Path(t))
        for extra in ([], ["--json"]):
            out = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "claude_context_audit.py"), "--root", str(root),
                                  "--settings", str(settings), "--days", "30"] + extra,
                                 capture_output=True, text=True, timeout=60)
            assert out.returncode == 0, out.stderr
            if extra:
                assert json.loads(out.stdout)["files"] == 2
            else:
                assert "first-request baseline" in out.stdout and "advisor: 1 calls" in out.stdout


def test_budget_reads_the_newest_logs_first() -> None:
    import os
    with tempfile.TemporaryDirectory() as t:
        now = cca.time.time()
        for age, (name, size) in enumerate((("new", 400_000), ("huge", 3_000_000), ("old", 400_000), ("older", 400_000))):
            p = Path(t) / "project" / (name + ".jsonl")
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(b"\n" * size)
            os.utime(p, (now - 60 * age - 60, now - 60 * age - 60))
        names = lambda mb: [Path(f).stem for f in cca.newest_logs(Path(t), now - 3600, mb)[0]]
        assert names(0) == ["new", "huge", "old", "older"], names(0)
        assert names(1) == ["new", "old"], names(1)      # the huge one is passed over, the budget still holds
        assert cca.newest_logs(Path(t), now - 3600, 1)[1] == 4
    doctor = (ROOT / "TOOLS" / "Test-Installed-State.ps1").read_text(encoding="utf-8-sig")
    assert "'--budget-mb'" in doctor and "& $appNamePython $ctxAudit" not in doctor


def main() -> int:
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as exc:
                fails += 1
                print("FAIL", name, exc)
    print(f"{sum(1 for n in globals() if n.startswith('test_')) - fails} passed, {fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
