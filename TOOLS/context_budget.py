#!/usr/bin/env python3
"""SurfaceSpec-style context budget and context-rot gate across all providers.

Models every provider's always-on instruction cap (bytes/chars), tier-1 skill
description index budget, and helper-agent budget in one deterministic check.
Never spawns an LLM or makes network calls.

    python TOOLS/context_budget.py              # report source + installed budgets
    python TOOLS/context_budget.py --check      # exit 1 if any surface exceeds its cap
    python TOOLS/context_budget.py --installed  # also check live installed provider homes
    python TOOLS/context_budget.py --json       # machine-readable report
    python TOOLS/context_budget.py --selftest   # run internal unit checks
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class SurfaceSpec:
    """Editable harness surface and measured hard/advisory caps for one provider."""

    name: str
    template_rel: str  # the complete wired file in INSTRUCTION-FILES/ (TOOLS/build_instruction_files.py)
    installed_rel: str
    unit: str  # "bytes" or "chars"
    hard_cap: int | None
    pack_budget: int
    tier1_desc_budget: int
    cap_reason: str


SURFACES: tuple[SurfaceSpec, ...] = (
    SurfaceSpec(
        name="Claude",
        template_rel="INSTRUCTION-FILES/CLAUDE.md",
        installed_rel="CLAUDE.md",
        unit="chars",
        hard_cap=40000,
        pack_budget=34816,
        tier1_desc_budget=11500,
        cap_reason="Claude warns past 40,000 chars per file; pack pins 34,816 chars total.",
    ),
    SurfaceSpec(
        name="Codex",
        template_rel="INSTRUCTION-FILES/Codex-AGENTS.md",
        installed_rel="AGENTS.md",
        unit="bytes",
        hard_cap=None,
        pack_budget=30720,
        tier1_desc_budget=11500,
        cap_reason="Codex loads the global file in full, cuts project AGENTS.md files at 32 KiB, and warns when both together pass 32,768 bytes.",
    ),
    SurfaceSpec(
        name="Antigravity",
        template_rel="INSTRUCTION-FILES/Antigravity-AGENTS.md",
        installed_rel="AGENTS.md",
        unit="bytes",
        hard_cap=24000,
        pack_budget=23800,
        tier1_desc_budget=11500,
        cap_reason="Antigravity truncates each rules file at 24,000 bytes.",
    ),
    SurfaceSpec(
        name="Hermes",
        template_rel="INSTRUCTION-FILES/Hermes-SOUL.md",
        installed_rel="SOUL.md",
        unit="chars",
        hard_cap=40000,
        pack_budget=28000,
        tier1_desc_budget=11500,
        cap_reason="Hermes starter pins context_file_max_chars=40000 (default small window 20k cuts the middle).",
    ),
    SurfaceSpec(
        name="Grok",
        template_rel="INSTRUCTION-FILES/Grok-AGENTS.md",
        installed_rel="AGENTS.md",
        unit="bytes",
        hard_cap=None,
        pack_budget=32768,
        tier1_desc_budget=11500,
        cap_reason="Grok loads project rules in full; keep within 32 KiB pack budget to avoid context rot.",
    ),
    SurfaceSpec(
        name="GrokBot",
        template_rel="INSTRUCTION-FILES/GrokBot-AGENTS.md",
        installed_rel="workspace/AGENTS.md",
        unit="bytes",
        hard_cap=None,
        pack_budget=32768,
        tier1_desc_budget=11500,
        cap_reason="Grok Bot loads AGENTS.md from its workspace in full; 32 KiB pack budget parity with Grok.",
    ),
    SurfaceSpec(
        name="Kimi",
        template_rel="INSTRUCTION-FILES/Kimi-AGENTS.md",
        installed_rel="AGENTS.md",
        unit="bytes",
        hard_cap=32768,
        pack_budget=30720,
        tier1_desc_budget=11500,
        cap_reason="Kimi Code keeps 32 KiB budget parity.",
    ),
)

MAX_SKILL_LINES = 500
MAX_DESCRIPTION_CHARS = 380


def _read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")


def assemble_preamble(root: Path) -> str:
    """Exact SOUL + AIO assembly matching Install-UabsPreambleBlock.

    One implementation, shared with TOOLS/build_instruction_files.py. Installed
    files carry no marker lines (the instruction ledger records the block), so
    none are counted.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_instruction_files import preamble_body
    return preamble_body(root)


def _measure(text: str, unit: str) -> int:
    return len(text.encode("utf-8")) if unit == "bytes" else len(text)


def scan_canonical_skills(root: Path) -> dict:
    canon = root / "_CANONICAL-SKILLS"
    skills = []
    oversized = []
    long_desc = []
    if canon.is_dir():
        for d in sorted(canon.iterdir()):
            sm = d / "SKILL.md"
            if not d.is_dir() or not sm.is_file():
                continue
            txt = _read_text(sm)
            lines = len(txt.splitlines())
            fm_m = re.match(r"^---\s*\n(.*?)\n---", txt, re.S)
            desc = ""
            if fm_m:
                dm = re.search(r"^description:\s*(.*?)(?=^[\w-]+:|\Z)", fm_m.group(1), re.S | re.M)
                if dm:
                    desc = re.sub(r"\s+", " ", dm.group(1)).strip(" >|\"'")
            skills.append({"name": d.name, "desc_chars": len(desc), "lines": lines, "bytes": len(txt.encode("utf-8"))})
            if lines > MAX_SKILL_LINES:
                oversized.append({"name": d.name, "lines": lines})
            if len(desc) > MAX_DESCRIPTION_CHARS:
                long_desc.append({"name": d.name, "desc_chars": len(desc)})
    total_desc = sum(s["desc_chars"] for s in skills)
    avg_desc = round(total_desc / len(skills), 1) if skills else 0.0
    return {
        "count": len(skills),
        "total_desc_chars": total_desc,
        "avg_desc_chars": avg_desc,
        "oversized_skills": oversized,
        "long_descriptions": long_desc,
    }


def provider_home(name: str, home: Path | None = None, local: Path | None = None) -> Path:
    h = home or Path.home()
    loc = local or Path(os.environ.get("LOCALAPPDATA") or (h / "AppData" / "Local"))
    mapping = {
        "Claude": h / ".claude",
        "Codex": h / ".codex",
        "Antigravity": h / ".gemini" / "config",
        "Hermes": loc / "hermes",
        "Grok": h / ".grok",
        "GrokBot": h / ".grokbot",
        "Kimi": h / ".kimi-code",
    }
    return mapping[name]


def check_repo(root: Path, check_installed: bool = False, home: Path | None = None, local: Path | None = None) -> dict:
    preamble = assemble_preamble(root)
    skills = scan_canonical_skills(root)
    rows = []
    errors: list[str] = []
    warnings: list[str] = []

    for spec in SURFACES:
        # The complete file the installer wires (team section + SOUL + AIO), as
        # INSTRUCTION-FILES/ holds it; the assembled preamble when it is absent.
        tpl_path = root / spec.template_rel
        # Measured as installed: the installer writes CRLF, while the repository
        # stores this file with LF (or an editor left either).
        tpl_text = re.sub(r"\r?\n", "\r\n", tpl_path.read_bytes().decode("utf-8-sig")) if tpl_path.is_file() else ""
        assembled = tpl_text if tpl_text.strip() else preamble
        size = _measure(assembled, spec.unit)
        budget = spec.pack_budget
        status = "OK"
        if spec.hard_cap is not None and size > spec.hard_cap:
            status = "FAIL"
            errors.append(f"{spec.name}: assembled always-on size {size} {spec.unit} exceeds hard cap {spec.hard_cap}")
        elif size > budget:
            # Antigravity is allowed to spill into uabs-contract-tail when over pack_budget unless hard_cap hit,
            # though post-tightening it should sit under 24,000 bytes directly.
            status = "WARN"
            warnings.append(f"{spec.name}: assembled size {size} {spec.unit} exceeds pack budget {budget}")

        row = {
            "provider": spec.name,
            "unit": spec.unit,
            "assembled_size": size,
            "pack_budget": budget,
            "hard_cap": spec.hard_cap,
            "headroom": (spec.hard_cap - size) if spec.hard_cap is not None else (budget - size),
            "status": status,
        }

        if check_installed:
            phome = provider_home(spec.name, home=home, local=local)
            inst_file = phome / spec.installed_rel
            if inst_file.is_file():
                inst_txt = inst_file.read_bytes().decode("utf-8-sig", errors="replace")
                inst_size = _measure(inst_txt, spec.unit)
                row["installed_file"] = str(inst_file)
                row["installed_size"] = inst_size
                if spec.hard_cap is not None and inst_size > spec.hard_cap:
                    row["installed_status"] = "FAIL"
                    errors.append(
                        f"{spec.name} installed ({inst_file}): {inst_size} {spec.unit} > hard cap {spec.hard_cap}"
                    )
                else:
                    row["installed_status"] = "OK"
                # Two copies of the operator profile cost every session context,
                # but a differing copy is the operator's own writing, not a
                # broken install: report it, do not fail the install for it.
                if inst_txt.count("Operator profile (private; this PC only)") > 1:
                    warnings.append(
                        f"{spec.name} installed ({inst_file}): holds two operator profile copies; "
                        "keep one (the installer retires only an identical pre-marker copy)"
                    )
                if spec.name == "Antigravity":
                    legacy_ag = phome.parent / "AGENTS.md"
                    if legacy_ag.is_file():
                        errors.append(f"Antigravity: forbidden second rules file exists at {legacy_ag}")
        rows.append(row)

    if skills["oversized_skills"]:
        for ov in skills["oversized_skills"]:
            errors.append(f"skill {ov['name']}: {ov['lines']} lines > {MAX_SKILL_LINES}")
    if skills["long_descriptions"]:
        for ld in skills["long_descriptions"]:
            warnings.append(f"skill {ld['name']}: description {ld['desc_chars']} chars > {MAX_DESCRIPTION_CHARS}")

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "preamble_bytes": len(preamble.encode("utf-8")),
        "preamble_chars": len(preamble),
        "skills": skills,
        "surfaces": rows,
    }


def selftest() -> int:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        (tmp / "2-PREAMBLES").mkdir()
        (tmp / "0-NATIVE-REASONING").mkdir()
        (tmp / "2-PREAMBLES" / "SOUL.md").write_text("Rule A.\n\nRule B.\n", encoding="utf-8")
        (tmp / "0-NATIVE-REASONING" / "AIO-INSTRUCTION.md").write_text("Rule A.\n\nRule C.\n", encoding="utf-8")
        for spec in SURFACES:
            p = tmp / spec.template_rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("# Template\n", encoding="utf-8")
        res = check_repo(tmp)
        assert res["ok"], res
        assert res["preamble_chars"] < 200
        # Test duplicate profile detection + hard cap fail
        home = tmp / "home"
        ag = home / ".gemini" / "config"
        ag.mkdir(parents=True)
        (ag / "AGENTS.md").write_text("x" * 24500, encoding="utf-8")
        bad = check_repo(tmp, check_installed=True, home=home, local=tmp / "local")
        assert not bad["ok"] and any("Antigravity installed" in e for e in bad["errors"]), bad
        (ag / "AGENTS.md").write_text("Operator profile (private; this PC only)\n\nOperator profile (private; this PC only)\n", encoding="utf-8")
        dup = check_repo(tmp, check_installed=True, home=home, local=tmp / "local")
        assert dup["ok"] and any("two operator profile copies" in w for w in dup["warnings"]), dup
    # Also verify real repo runs cleanly
    real = check_repo(ROOT)
    assert isinstance(real["surfaces"], list) and len(real["surfaces"]) == len(SURFACES)
    print("CONTEXT BUDGET SELFTEST: PASS")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--check", action="store_true", help="exit 1 if any hard cap or skill ceiling is violated")
    ap.add_argument("--installed", action="store_true", help="also measure live installed provider instruction files")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    report = check_repo(args.root.resolve(), check_installed=args.installed)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        sk = report["skills"]
        print(f"Preamble: {report['preamble_chars']} chars / {report['preamble_bytes']} bytes")
        print(f"Canonical skills: {sk['count']} | tier-1 desc: {sk['total_desc_chars']} chars (avg {sk['avg_desc_chars']})")
        for row in report["surfaces"]:
            cap = str(row["hard_cap"]) if row["hard_cap"] is not None else f"~{row['pack_budget']}"
            inst = f" | installed={row['installed_size']} ({row.get('installed_status', '?')})" if "installed_size" in row else ""
            print(f"  {row['provider']:<12} assembled={row['assembled_size']:6d} {row['unit']:<5} cap={cap:<6} headroom={row['headroom']:6d} [{row['status']}]{inst}")
        for w in report["warnings"]:
            print(f"WARN  {w}")
        for e in report["errors"]:
            print(f"FAIL  {e}")
        print(f"CONTEXT BUDGET: {'PASS' if report['ok'] else 'FAIL'} ({len(report['errors'])} error(s), {len(report['warnings'])} warning(s))")
    if args.check and not report["ok"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
