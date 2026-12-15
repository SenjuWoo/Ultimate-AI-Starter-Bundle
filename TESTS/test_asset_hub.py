"""Exercise the shared asset hub through its public command line."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


TOOL = Path(__file__).resolve().parents[1] / "TOOLS" / "asset_hub.py"
SOURCE = "textures/pierre-é.png"
PAYLOAD = b"\x89PNG\r\n\x1a\nshared-original"


class AssetHubTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="uabs-asset-hub-")
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.hub = self.base / "shared assets"
        self.project = self.base / "Mod Alpha"
        self.other = self.base / "Mod Bêta"
        for path in (self.project, self.other):
            path.mkdir()
        self.source = self.hub / SOURCE
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(PAYLOAD)
        self.lock = self.project / "ASSETS.lock.json"

    def cli(self, *args, ok=True, hub_env=None):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        env.pop("UABS_ASSET_HUB", None)
        if hub_env is not None:
            env["UABS_ASSET_HUB"] = str(hub_env)
        proc = subprocess.run(
            [sys.executable, str(TOOL), *map(str, args)],
            cwd=self.base,
            env=env,
            capture_output=True,
            encoding="utf-8",
            timeout=20,
        )
        detail = (args, proc.returncode, proc.stdout, proc.stderr)
        if ok:
            self.assertEqual(proc.returncode, 0, detail)
        else:
            self.assertNotEqual(proc.returncode, 0, detail)
            self.assertNotIn("Traceback", proc.stderr, detail)
        return proc.stdout.strip()

    def asset(self, command, *args, project=None, hub=None, ok=True):
        return self.cli(
            command, "--root", project or self.project, "--hub", hub or self.hub, *args, ok=ok
        )

    def state(self):
        return json.loads(self.lock.read_text(encoding="utf-8"))

    def test_two_projects_share_one_unicode_original(self):
        logical = "materials/sol-é.png"
        self.asset("pin", "--as", logical, SOURCE)
        self.cli("pin", "--root", self.other, SOURCE, hub_env=self.hub)
        self.assertEqual(list(self.project.iterdir()), [self.lock])
        self.assertEqual(list(self.other.iterdir()), [self.other / self.lock.name])
        actual = self.state()
        self.assertEqual(actual["schema"], 1)
        self.assertEqual(actual["assets"], {logical: {
            "source": SOURCE, "sha256": hashlib.sha256(PAYLOAD).hexdigest(), "bytes": len(PAYLOAD),
        }})
        self.assertEqual(Path(self.asset("resolve", logical)), self.source)
        self.assertEqual(Path(self.asset("resolve", SOURCE, project=self.other)), self.source)
        self.asset("verify")
        self.asset("verify", project=self.other)
        self.assertEqual(list(self.source.parent.iterdir()), [self.source])
        self.assertEqual(self.source.read_bytes(), PAYLOAD)

    def test_same_size_rewrite_needs_explicit_update(self):
        self.asset("pin", SOURCE)
        original_lock = self.lock.read_bytes()
        self.asset("pin", SOURCE)
        self.assertEqual(self.lock.read_bytes(), original_lock)
        before = self.source.stat()
        updated = bytes([PAYLOAD[0] ^ 1]) + PAYLOAD[1:]
        self.source.write_bytes(updated)
        os.utime(self.source, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(self.source.stat().st_mtime_ns, before.st_mtime_ns)
        self.asset("verify", ok=False)
        self.asset("resolve", SOURCE, ok=False)
        self.asset("stage", SOURCE, "--to", "artifacts/changed.png", ok=False)
        self.assertFalse((self.project / "artifacts/changed.png").exists())
        self.asset("pin", SOURCE, ok=False)
        self.assertEqual(self.lock.read_bytes(), original_lock)
        self.asset("pin", "--update", SOURCE)
        self.assertEqual(
            self.state()["assets"][SOURCE]["sha256"], hashlib.sha256(updated).hexdigest()
        )
        self.asset("verify")

    def test_missing_and_corrupt_references_fail(self):
        self.asset("pin", "absent.png", ok=False)
        self.assertFalse(self.lock.exists())
        self.asset("pin", SOURCE)
        self.asset("resolve", "unregistered.png", ok=False)
        self.source.unlink()
        self.asset("verify", ok=False)
        self.asset("resolve", SOURCE, ok=False)
        self.lock.write_text("{broken", encoding="utf-8")
        self.asset("verify", ok=False)
        self.asset("pin", SOURCE, ok=False)
        self.assertEqual(self.lock.read_text(encoding="utf-8"), "{broken")
        self.source.write_bytes(PAYLOAD)
        self.lock.write_text(
            json.dumps({"schema": 1, "assets": {SOURCE: {"source": SOURCE, "sha256": "bogus"}}}),
            encoding="utf-8",
        )
        self.asset("verify", ok=False)

    def test_pin_and_stage_refuse_nonportable_paths(self):
        self.asset("pin", SOURCE)
        prior = self.lock.read_bytes()
        for invalid in (
            "../escape.png", "textures/../escape.png", str(self.source), "C:/escape.png",
            "C:relative.png", "//server/share/escape.png", "textures\\unsafe.png",
            "textures/nuL.png", "textures/LPT1.txt", "textures/bad?.png",
            "textures/trailing. ", "textures/source:stream", "textures//stone.png",
        ):
            with self.subTest(path=invalid):
                self.asset("pin", invalid, ok=False)
                self.asset("pin", "--as", invalid, SOURCE, ok=False)
                self.asset("stage", SOURCE, "--to", invalid, ok=False)
        self.assertEqual(self.lock.read_bytes(), prior)
        self.assertEqual(self.source.read_bytes(), PAYLOAD)
        self.assertEqual(list(self.project.iterdir()), [self.lock])
        self.assertFalse((self.base / "escape.png").exists())

    def test_stage_is_an_independent_copy_and_never_overwrites(self):
        self.asset("pin", SOURCE)
        rel = "artifacts/mod/textures/pierre-é.png"
        dest = self.project / rel
        self.asset("stage", SOURCE, "--to", rel)
        self.assertEqual(dest.read_bytes(), PAYLOAD)
        self.assertFalse(dest.samefile(self.source))
        stamp = dest.stat().st_mtime_ns
        self.asset("stage", SOURCE, "--to", rel)
        self.assertEqual(dest.stat().st_mtime_ns, stamp)
        dest.write_bytes(b"local edit")
        self.asset("stage", SOURCE, "--to", rel, ok=False)
        self.assertEqual(dest.read_bytes(), b"local edit")
        prior = self.lock.read_bytes()
        self.asset("stage", SOURCE, "--to", self.lock.name, ok=False)
        self.assertEqual(self.lock.read_bytes(), prior)
        self.assertEqual(self.source.read_bytes(), PAYLOAD)

    def test_stage_refuses_output_inside_hub(self):
        nested = self.project / "asset-hub"
        src = nested / SOURCE
        src.parent.mkdir(parents=True)
        src.write_bytes(PAYLOAD)
        self.asset("pin", SOURCE)
        self.asset("stage", SOURCE, "--to", "asset-hub/new.png", hub=nested, ok=False)
        self.assertFalse((nested / "new.png").exists())
        self.assertEqual(src.read_bytes(), PAYLOAD)

    def test_source_and_staging_do_not_follow_links(self):
        outside = self.base / "external"
        outside.mkdir()
        (outside / "private.png").write_bytes(PAYLOAD)
        source_link = self.hub / "linked-source"
        output_link = self.project / "linked-output"
        try:
            if sys.platform == "win32":
                from _winapi import CreateJunction

                CreateJunction(str(outside), str(source_link))
                CreateJunction(str(outside), str(output_link))
            else:
                source_link.symlink_to(outside, target_is_directory=True)
                output_link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"directory links unavailable: {exc}")
        self.asset("pin", "linked-source/private.png", ok=False)
        self.asset("pin", SOURCE)
        self.asset("stage", SOURCE, "--to", "linked-output/new.png", ok=False)
        self.assertFalse((outside / "new.png").exists())

    def test_stage_refuses_an_existing_hardlink_to_the_source(self):
        self.asset("pin", SOURCE)
        dest = self.project / "alias.png"
        try:
            os.link(self.source, dest)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"hardlinks unavailable: {exc}")
        self.asset("stage", SOURCE, "--to", dest.name, ok=False)
        self.assertTrue(dest.samefile(self.source))
        self.assertEqual(self.source.read_bytes(), PAYLOAD)

    def test_audit_counts_only_extra_physical_files(self):
        copied = self.project / "identical.png"
        copied.write_bytes(PAYLOAD)
        (self.project / "same-length.png").write_bytes(b"x" * len(PAYLOAD))
        (self.other / "another-copy.png").write_bytes(PAYLOAD)
        args = ("audit", "--json", self.project, self.hub, self.other)
        result = json.loads(self.cli(*args))
        self.assertEqual(result["duplicate_bytes"], 2 * len(PAYLOAD))
        try:
            os.link(copied, self.other / "hardlink.png")
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"hardlinks unavailable: {exc}")
        result = json.loads(self.cli(*args, self.project))
        self.assertEqual(result["duplicate_bytes"], 2 * len(PAYLOAD))

    def test_delivery_package_carries_staged_copy_and_keeps_hub_original(self):
        self.asset("pin", SOURCE)
        rel = "artifacts/package/textures/pierre-é.png"
        self.asset("stage", SOURCE, "--to", rel)
        package = self.project / "artifacts" / "mod.zip"
        with zipfile.ZipFile(package, "w") as archive:
            archive.write(self.project / rel, "textures/pierre-é.png")
        with zipfile.ZipFile(package) as archive:
            names = archive.namelist()
            self.assertEqual(names, ["textures/pierre-é.png"])
            self.assertEqual(archive.read("textures/pierre-é.png"), PAYLOAD)
        self.assertNotIn(self.lock.name, names)
        self.assertEqual(self.source.read_bytes(), PAYLOAD)
        self.assertEqual(list(self.hub.iterdir()), [self.hub / "textures"])


if __name__ == "__main__":
    unittest.main()
