#!/usr/bin/env python3
"""Parity and safety regression tests for TOOLS/sync_skills.py."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "TOOLS"))

import sync_skills  # noqa: E402


class SyncSkillsTests(unittest.TestCase):
    def test_ordinal_and_ledger_digest_parity_with_powershell(self) -> None:
        if sys.platform != "win32":
            self.skipTest("Windows-only PowerShell parity check")
        canonical = ROOT / "_CANONICAL-SKILLS"
        skills = sorted(p.name for p in canonical.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
        self.assertEqual(len(skills), 65)

        ps_script = (
            f". '{ROOT / 'TOOLS' / 'UABS-Common.ps1'}'\n"
            f"$root = '{canonical}'\n"
            "$out = @{}\n"
            "foreach ($d in Get-ChildItem -LiteralPath $root -Directory | Sort-Object Name) {\n"
            "  if (Test-Path -LiteralPath (Join-Path $d.FullName 'SKILL.md')) {\n"
            "    $out[$d.Name] = @((Get-UabsTreeDigest $d.FullName -Ordinal -SkipCaches), (Get-UabsTreeDigest $d.FullName))\n"
            "  }\n"
            "}\n"
            "$out | ConvertTo-Json -Compress\n"
        )
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        ps_map = json.loads(proc.stdout.strip().splitlines()[-1])

        for name in skills:
            skill_dir = str(canonical / name)
            py_ord, _ = sync_skills.compute_tree_digest(skill_dir, ordinal=True, skip_caches=True)
            py_led, _ = sync_skills.compute_tree_digest(skill_dir, ordinal=False, skip_caches=False)
            self.assertEqual([py_ord, py_led], ps_map[name], f"digest mismatch for {name}")

    def test_mixed_case_and_punctuation_ledger_sort_parity(self) -> None:
        if sys.platform != "win32":
            self.skipTest("Windows-only PowerShell parity check")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "mixed-skill"
            refs = d / "references"
            refs.mkdir(parents=True)
            (d / "SKILL.md").write_text("---\nname: mixed-skill\n---\n", encoding="utf-8")
            (d / "README.md").write_text("hi\n", encoding="utf-8")
            (refs / "a-b.md").write_text("1\n", encoding="utf-8")
            (refs / "a_b.md").write_text("2\n", encoding="utf-8")
            (refs / "A.md").write_text("3\n", encoding="utf-8")
            (refs / "b.md").write_text("4\n", encoding="utf-8")

            ps_cmd = (
                f". '{ROOT / 'TOOLS' / 'UABS-Common.ps1'}'\n"
                f"@((Get-UabsTreeDigest '{d}' -Ordinal -SkipCaches), (Get-UabsTreeDigest '{d}')) | ConvertTo-Json -Compress\n"
            )
            proc = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            ps_ord, ps_led = json.loads(proc.stdout.strip().splitlines()[-1])
            py_ord, _ = sync_skills.compute_tree_digest(str(d), ordinal=True, skip_caches=True)
            py_led, _ = sync_skills.compute_tree_digest(str(d), ordinal=False, skip_caches=False)
            self.assertEqual(py_ord, ps_ord)
            self.assertEqual(py_led, ps_led)

    def test_sync_lifecycle_overrides_junctions_and_doctor(self) -> None:
        if sys.platform != "win32":
            self.skipTest("Windows-only junction test")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "src"
            dst = root / "home" / "skills"
            state = root / "state"
            cache_file = root / "src-cache.json"
            (src / "alpha").mkdir(parents=True)
            (src / "alpha" / "SKILL.md").write_text("alpha-v1\n", encoding="utf-8")
            (src / "alpha" / "__pycache__").mkdir()
            (src / "alpha" / "__pycache__" / "junk.pyc").write_bytes(b"\x00\x01")
            (src / "beta").mkdir(parents=True)
            (src / "beta" / "SKILL.md").write_text("beta-v1\n", encoding="utf-8")
            (src / "skyrim-pack").mkdir(parents=True)
            (src / "skyrim-pack" / "SKILL.md").write_text("skyrim\n", encoding="utf-8")

            # Custom non-bundle skill & directory junction in destination
            (dst / "custom-user").mkdir(parents=True)
            (dst / "custom-user" / "SKILL.md").write_text("keep-me\n", encoding="utf-8")
            j_target = root / "ext-tool"
            j_target.mkdir()
            (j_target / "SKILL.md").write_text("external-linked\n", encoding="utf-8")
            (src / "linked-skill").mkdir()
            (src / "linked-skill" / "SKILL.md").write_text("src-linked\n", encoding="utf-8")
            mk = subprocess.run(["cmd", "/c", "mklink", "/J", str(dst / "linked-skill"), str(j_target)], capture_output=True, text=True)
            self.assertEqual(mk.returncode, 0, mk.stderr or mk.stdout)

            # Initial sync
            sync_skills.sync_provider_skills(
                src_root=str(src),
                to_dir=str(dst),
                provider="TestProv",
                state_root=str(state),
                exclude_names=[],
                external_names=["skyrim-pack"],
                source_cache_path=str(cache_file),
            )
            self.assertTrue((dst / "alpha" / "SKILL.md").is_file())
            self.assertFalse((dst / "alpha" / "__pycache__").exists())
            self.assertEqual((dst / "linked-skill" / "SKILL.md").read_text(encoding="utf-8"), "external-linked\n")
            self.assertEqual((dst / "custom-user" / "SKILL.md").read_text(encoding="utf-8"), "keep-me\n")
            self.assertFalse((dst / "skyrim-pack").exists())

            # Unchanged re-sync must not touch mtime
            alpha_md = dst / "alpha" / "SKILL.md"
            mtime_before = alpha_md.stat().st_mtime_ns
            sync_skills.sync_provider_skills(
                src_root=str(src),
                to_dir=str(dst),
                provider="TestProv",
                state_root=str(state),
                exclude_names=[],
                external_names=["skyrim-pack"],
                source_cache_path=None,
            )
            self.assertEqual(alpha_md.stat().st_mtime_ns, mtime_before)

            # Local edit to beta creates preserved replaced backup on update; retiring alpha deletes unmodified copy
            (dst / "beta" / "SKILL.md").write_text("beta-local-edit\n", encoding="utf-8")
            (src / "beta" / "SKILL.md").write_text("beta-v2\n", encoding="utf-8")
            shutil.rmtree(src / "alpha")
            sync_skills.sync_provider_skills(
                src_root=str(src),
                to_dir=str(dst),
                provider="TestProv",
                state_root=str(state),
                exclude_names=[],
                external_names=["skyrim-pack"],
                source_cache_path=None,
            )
            self.assertFalse((dst / "alpha").exists())
            self.assertEqual((dst / "beta" / "SKILL.md").read_text(encoding="utf-8"), "beta-v2\n")
            replaced = list((root / "home" / ".uabs-skill-work").glob("replaced-beta-*"))
            self.assertEqual(len(replaced), 1)
            self.assertEqual((replaced[0] / "SKILL.md").read_text(encoding="utf-8"), "beta-local-edit\n")

            # Override preservation & tamper detection
            beta_ord, _ = sync_skills.compute_tree_digest(str(dst / "beta"), ordinal=True, skip_caches=False)
            (state / "skill-overrides.json").write_text(
                json.dumps({"schema": 1, "providers": {"TestProv": {"beta": {"digest": beta_ord, "reason": "pinned"}}}}),
                encoding="utf-8",
            )
            (src / "beta" / "SKILL.md").write_text("beta-v3\n", encoding="utf-8")
            logs = sync_skills.sync_provider_skills(
                src_root=str(src),
                to_dir=str(dst),
                provider="TestProv",
                state_root=str(state),
                exclude_names=[],
                external_names=["skyrim-pack"],
            )
            self.assertEqual((dst / "beta" / "SKILL.md").read_text(encoding="utf-8"), "beta-v2\n")
            self.assertTrue(any("override preserved: beta" in line for line in logs))

            (dst / "beta" / "SKILL.md").write_text("tampered\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                sync_skills.sync_provider_skills(
                    src_root=str(src),
                    to_dir=str(dst),
                    provider="TestProv",
                    state_root=str(state),
                    exclude_names=[],
                    external_names=[],
                )

            # Remove linked-skill from canonical source and check verify-doctor on beta + skyrim-pack (excluded via native/skyrim)
            shutil.rmtree(src / "linked-skill")
            (state / "skill-overrides.json").unlink()
            (src / "beta" / "SKILL.md").write_text("beta-v3\n", encoding="utf-8")
            sync_skills.sync_provider_skills(
                src_root=str(src),
                to_dir=str(dst),
                provider="TestProv",
                state_root=str(state),
                exclude_names=[],
                external_names=["skyrim-pack"],
            )
            doc = sync_skills.verify_doctor(
                source_dir=str(src),
                dest_dir=str(dst),
                provider="TestProv",
                state_root=str(state),
                pony_off=False,
                native_deduped={"skyrim-pack"},
                builtin_deduped=set(),
                skyrim_pack_skills=set(),
            )
            self.assertEqual(doc["errors"], [])
            self.assertEqual(doc["verified"], 1)
            self.assertEqual(doc["native_owned"], 1)


if __name__ == "__main__":
    unittest.main()
