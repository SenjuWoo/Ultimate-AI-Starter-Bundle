"""`uabs backup`: only verified downloads replace a file, and a file nobody named stays."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "TOOLS"))
import release_backup as backup  # noqa: E402


def archive(text: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("readme.txt", text)
    return out.getvalue()


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "Back up"
        self.folder.mkdir()
        self.new = archive("2.0.0")
        self.served = self.new
        self.release = {"tagName": "v2.0.0", "releaseAssets": {"nodes": [
            {"name": "Tool-2.0.0.zip", "size": len(self.new), "digest": "sha256:" + hashlib.sha256(self.new).hexdigest()},
            {"name": "Tool-2.0.0.zip.sha256", "size": 9, "digest": "sha256:0"}]}}
        (self.folder / "Tool-1.9.0.zip").write_bytes(archive("1.9.0"))
        (self.folder / "My own.7z").write_bytes(b"mine")
        for name, value in (("gh", self.gh), ("REMEMBERED", Path(self.tmp.name) / "profile" / "BACKUP-DIR.txt")):
            patcher = mock.patch.object(backup, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for function in (backup.releases, backup.wanted, backup.fetch, backup.init):
            patcher = mock.patch.object(function, "__defaults__", (self.gh,))
            patcher.start()
            self.addCleanup(patcher.stop)

    def gh(self, args, output=None):
        if args[:2] == ["api", "graphql"]:
            node = {"nameWithOwner": "me/tool", "latestRelease": self.release}
            if "viewer" in args[3]:
                return json.dumps({"data": {"viewer": {"repositories": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [node]}}}})
            return json.dumps({"data": {"r0": node}})
        if args[0] == "release":
            Path(args[args.index("--output") + 1]).write_bytes(self.served)
            return ""
        if "zipball" in args[1]:
            output.write_bytes(self.served)
            return ""
        raise AssertionError(args)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = backup.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())

    def test_check_reports_and_apply_updates(self):
        code, text = self.run_main("init", str(self.folder))
        self.assertEqual(json.loads((self.folder / "backup.json").read_text())["repos"], {"me/tool": ["Tool-*.zip"]})
        self.assertEqual(code, 1, text)
        self.assertIn("older: Tool-1.9.0.zip", text)
        self.assertTrue((self.folder / "Tool-1.9.0.zip").is_file(), "a check changed the folder")
        code, text = self.run_main("--apply")      # the folder is remembered
        self.assertEqual(code, 0, text)
        self.assertEqual(self.names(), ["My own.7z", "SHA256SUMS.txt", "Tool-2.0.0.zip", "backup.json"])
        sums = (self.folder / "SHA256SUMS.txt").read_text(encoding="utf-8")
        self.assertIn(hashlib.sha256(self.new).hexdigest() + " *Tool-2.0.0.zip\n", sums)
        self.assertIn("*My own.7z", sums)
        code, text = self.run_main()
        self.assertEqual((code, "1 of 1 current" in text), (0, True), text)

    def test_a_wrong_download_keeps_the_old_file(self):
        self.run_main("init", str(self.folder))
        self.served = archive("something else")
        code, text = self.run_main("--apply")
        self.assertEqual(code, 1)
        self.assertIn("does not match the released file", text)
        self.assertIn("Tool-1.9.0.zip", self.names())
        self.assertNotIn("Tool-2.0.0.zip", self.names())
        self.assertFalse([n for n in self.names() if n.endswith(".part")])

    def test_a_changed_file_of_the_same_name_is_behind(self):
        self.run_main("init", str(self.folder))
        (self.folder / "Tool-2.0.0.zip").write_bytes(archive("local edit"))
        self.assertIn("differs from the released one", self.run_main()[1])

    def test_source_archive_when_the_release_has_none(self):
        (self.folder / "backup.json").write_text(json.dumps({"repos": {"me/tool": {"source": "Tool-*-source.zip"}}}))
        code, text = self.run_main("--folder", str(self.folder), "--apply")
        self.assertIn("Tool-2.0.0-source.zip", self.names(), text)
        self.assertIn("Tool-1.9.0.zip", self.names(), "a file of another family was removed")

    def test_no_access_is_unknown_not_current(self):
        self.run_main("init", str(self.folder))
        self.release = None
        code, text = self.run_main("--apply")
        self.assertEqual(code, 1)
        self.assertIn("unknown", text)
        self.assertIn("Tool-1.9.0.zip", self.names())

    def test_it_is_a_uabs_command(self):
        import uabs
        self.assertEqual(uabs.TOOLS["backup"][0], "release_backup.py")


if __name__ == "__main__":
    unittest.main()
