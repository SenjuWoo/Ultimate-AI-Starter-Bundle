"""TOOLS/offline_companions.py: the Full-Offline payload follows the newest verified
local copy and never downloads (lesson 2026-12-15: offline Skyrim-Forge 6.15.0 and
Reverse-This 1.23.0 while 6.19.1 and 1.28.0 sat verified in the download cache).

Temp folders only; the real payload and download cache are never read."""
import hashlib
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "TOOLS"))

import offline_companions as oc  # noqa: E402

CATALOG = {"components": [
    {"id": "demo-forge", "install": "latest-release", "asset_template": "Demo-Forge-{version}.zip",
     "min_version": "1.0.0", "github": {"owner": "SenjuWoo", "repo": "DemoForge"}},
    {"id": "other", "install": "pip"}]}


def _zip(folder, name, body):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path, "wb") as handle:
        handle.write(body)
    return {"id": "demo-forge", "version": name.rsplit("-", 1)[1][:-4], "asset": name,
            "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def _index(folder, rows):
    with open(os.path.join(folder, "companions.json"), "w", encoding="utf-8") as handle:
        json.dump({"schema": 1, "companions": rows}, handle)


class OfflineCompanions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        os.makedirs(os.path.join(self.root, "BUNDLED-TOOLS"))
        with open(os.path.join(self.root, "BUNDLED-TOOLS", "CATALOG.json"), "w", encoding="utf-8") as handle:
            json.dump(CATALOG, handle)
        self.offline = os.path.join(self.root, "BUNDLED-TOOLS", "offline")
        self.cache = os.path.join(self.root, "cache")
        _index_rows = [_zip(self.offline, "Demo-Forge-1.2.0.zip", b"old")]
        _zip(self.offline, "Demo-Forge-1.1.0.zip", b"older, unlisted")
        _index(self.offline, _index_rows)

    def test_a_newer_verified_cache_copy_replaces_the_payload(self):
        _index(self.cache, [_zip(self.cache, "Demo-Forge-1.10.0.zip", b"new")])
        [row] = oc.plan(self.root, self.cache)
        self.assertTrue(row["stale"])
        self.assertEqual((row["offline"], row["cache"]), ("1.2.0", "1.10.0"), "versions compare as numbers")
        self.assertEqual(row["superseded"], ["Demo-Forge-1.1.0.zip", "Demo-Forge-1.2.0.zip"])
        done = oc.apply(oc.plan(self.root, self.cache), self.root)
        self.assertTrue(any("1.10.0" in line for line in done), done)
        self.assertEqual(sorted(n for n in os.listdir(self.offline) if n.endswith(".zip")), ["Demo-Forge-1.10.0.zip"])
        with open(os.path.join(self.offline, "companions.json"), encoding="utf-8") as handle:
            [listed] = json.load(handle)["companions"]
        self.assertEqual(listed["version"], "1.10.0")
        self.assertEqual(listed["url"], "https://github.com/SenjuWoo/DemoForge/releases/download/v1.10.0/Demo-Forge-1.10.0.zip")
        self.assertEqual(listed["sha256"], hashlib.sha256(b"new").hexdigest())
        [row] = oc.plan(self.root, self.cache)
        self.assertFalse(row["stale"] or row["superseded"], row)
        self.assertEqual(oc.main(["--root", self.root, "--cache", self.cache]), 0)

    def test_a_cache_copy_that_does_not_hash_is_never_taken(self):
        row = _zip(self.cache, "Demo-Forge-2.0.0.zip", b"new")
        row["sha256"] = "0" * 64
        _index(self.cache, [row])
        [plan] = oc.plan(self.root, self.cache)
        self.assertIsNone(plan["take"])
        self.assertEqual(plan["superseded"], ["Demo-Forge-1.1.0.zip"], "only the unlisted copy is superseded")

    def test_an_older_or_missing_cache_changes_nothing_but_superseded_copies(self):
        _index(self.cache, [_zip(self.cache, "Demo-Forge-1.0.5.zip", b"older")])
        for cache in (self.cache, os.path.join(self.root, "absent")):
            [plan] = oc.plan(self.root, cache)
            self.assertIsNone(plan["take"])
            self.assertFalse(plan["stale"])
        oc.apply(oc.plan(self.root, self.cache), self.root)
        self.assertEqual(sorted(n for n in os.listdir(self.offline) if n.endswith(".zip")), ["Demo-Forge-1.2.0.zip"])
        self.assertEqual(oc.main(["--root", self.root, "--cache", self.cache]), 0)

    def test_a_listed_payload_that_no_longer_hashes_is_stale(self):
        with open(os.path.join(self.offline, "Demo-Forge-1.2.0.zip"), "wb") as handle:
            handle.write(b"tampered")
        [plan] = oc.plan(self.root, os.path.join(self.root, "absent"))
        self.assertTrue(plan["stale"] and not plan["offline_verified"])

    def test_the_release_build_refuses_a_stale_payload(self):
        with open(os.path.join(ROOT, "TOOLS", "build_release.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("offline_companions.plan(root)", source)
        self.assertIn("older than verified copies on this machine", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
