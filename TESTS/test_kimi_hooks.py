#!/usr/bin/env python3
"""The bundle's `[[hooks]]` blocks in Kimi's config.toml (TOOLS/hooks/kimi_wire.py).

config.toml belongs to the user, to Kimi and to other bundle tools, so every test
compares bytes: adding the blocks keeps each foreign byte, a repeat writes
nothing, removing them gives the first file back. A small stand-in plays `kimi
doctor config` for the refusals; where Kimi is installed, its real command judges
the files too. Temp folders only.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS" / "hooks"))

import kimi_wire as kw  # noqa: E402

HOOKS = r"C:\Users\o'neil\AppData\Local\Ultimate-AI-Starter-Bundle\hooks"
PLAIN = r"C:\state\hooks"
PYTHON = r"C:\Program Files\Python\python.exe"
SCOPE = ('# UABS-SKILL-SCOPE-BEGIN\n[[skills.config]]\nname = "x"\nenabled = false\n# UABS-SKILL-SCOPE-END\n')
USER = (
    "# mine\n"
    'default_model = "kimi-code/k3"   # keep\n'
    "\n"
    "[thinking]\n"
    "enabled = true\n"
    'note = """\n'
    "[[hooks]]\n"
    'event = "Stop"\n'
    'command = "\'C:\\\\state\\\\hooks\\\\completeness_gate.py\' --stop"\n'
    '"""\n'
    "list = [\n"
    '  "[[hooks]]", # not a header\n'
    "]\n"
    "\n"
    "[[hooks]]\n"
    "timeout = 5\n"
    'event = "Stop"\n'
    "command = 'node my-hook.mjs'\n"
    "# after my hook\n"
    "\n"
    "[[hooks]]\n"
    'event = "PreToolUse"\n'
    # Our script's name in the user's own folder, and our script in the user's own chain.
    "command = '\"python\" \"D:\\mine\\pre_tool_hook.py\" --pre'\n"
    "[[hooks]]\n"
    'event = "PreToolUse"\n'
    "command = '\"python\" \"C:\\state\\hooks\\pre_tool_hook.py\" --pre && notify'\n"
)


def real_kimi():
    found = shutil.which("kimi") or str(Path.home() / ".kimi-code" / "bin" / "kimi.exe")
    return found if os.path.isfile(found) else None


class KimiConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="uabs kimi hooks "))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.config = self.tmp / "config.toml"
        # Accepts a file unless it holds REFUSE, as `kimi doctor config` would an invalid one.
        script = self.tmp / "doctor.py"
        script.write_text("import sys\nassert sys.argv[1:3] == ['doctor', 'config']\n"
                          "bad = b'REFUSE' in open(sys.argv[3], 'rb').read()\n"
                          "print('hooks[0]: Invalid input' if bad else 'OK')\nsys.exit(bad)\n", encoding="utf-8")
        if os.name == "nt":
            self.kimi = self.tmp / "kimi.cmd"
            self.kimi.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, script), encoding="utf-8")
        else:
            self.kimi = self.tmp / "kimi"
            self.kimi.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script), encoding="utf-8")
            self.kimi.chmod(0o755)

    def wire(self, *more, hooks=PLAIN, python=PYTHON, kimi=None):
        args = ["--config", str(self.config), "--hooks", hooks, "--python", python, "--kimi", str(kimi or self.kimi)]
        done = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "hooks" / "kimi_wire.py"), *args, *more],
                              capture_output=True, text=True, timeout=120)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout

    def backups(self):
        return sorted(self.tmp.glob("config.toml.*"))

    def own(self, hooks=PLAIN):
        return [b for _s, _e, b in kw.hook_blocks(self.config.read_bytes().decode("utf-8")) if kw.owned(b, [hooks])]

    def test_write_repeat_and_uninstall(self):
        cases = {
            "user file": USER, "no last line end": USER.rstrip("\n"), "blank end": USER + "\n\n",
            "CRLF": USER.replace("\n", "\r\n"), "CRLF, no last line end": USER.rstrip("\n").replace("\n", "\r\n"),
            "BOM": "\ufeff" + USER, "scope block": USER + "\n" + SCOPE, "comment only": "# just mine", "umlaut": 'x = "ü"\n',
        }
        for name, text in cases.items():
            for hooks in (PLAIN, HOOKS):
                with self.subTest(name, hooks=hooks):
                    for old in self.backups():
                        old.unlink()
                    before = text.encode("utf-8")
                    self.config.write_bytes(before)
                    code, said = self.wire(hooks=hooks)
                    self.assertEqual(code, 0, said)
                    after = self.config.read_bytes()
                    self.assertTrue(after.startswith(before), "a foreign byte changed")
                    if b"\r\n" in before:
                        self.assertNotIn(b"\n", after.replace(b"\r\n", b""), "mixed line ends")
                    self.assertEqual(self.own(hooks), kw.wanted(PYTHON, hooks))
                    self.assertTrue(all(set(b) <= {"event", "matcher", "command", "timeout"} for b in self.own(hooks)))
                    self.assertEqual([b.read_bytes() for b in self.backups()], [before])
                    stamp = self.config.stat().st_mtime_ns
                    self.assertIn("already current", self.wire(hooks=hooks)[1])
                    self.assertEqual((self.config.stat().st_mtime_ns, len(self.backups())), (stamp, 1), "a repeat wrote")
                    self.assertEqual(self.wire("--remove", hooks=hooks)[0], 0)
                    self.assertEqual(self.config.read_bytes(), before)
                    self.assertIn("no bundle hooks", self.wire("--remove", hooks=hooks)[1])

    def test_the_toml_means_what_was_meant(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib needs Python 3.11")
        self.config.write_text(USER, encoding="utf-8", newline="")
        self.wire(hooks=HOOKS)
        old, new = tomllib.loads(USER), tomllib.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(new["hooks"], old["hooks"] + kw.wanted(PYTHON, HOOKS))
        self.assertEqual({k: v for k, v in new.items() if k != "hooks"}, {k: v for k, v in old.items() if k != "hooks"})

    def test_no_config_yet(self):
        self.assertEqual(self.wire()[0], 0)
        self.assertEqual(len(self.own()), 2)
        self.assertEqual(self.wire("--remove")[0], 0)
        self.assertFalse(self.config.exists(), "an empty file of ours stays and blocks the starter config")

    def test_an_update_stays_in_place_and_other_writers_keep_their_part(self):
        self.config.write_text(USER, encoding="utf-8", newline="")
        self.wire(python=r"C:\old\python.exe")
        with open(self.config, "a", encoding="utf-8", newline="") as handle:  # another bundle tool writes behind ours
            handle.write("\n" + SCOPE)
        self.assertEqual(self.wire()[0], 0)
        text = self.config.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(USER) and text.endswith("\n" + SCOPE) and r"C:\old" not in text, text)
        self.assertEqual(len(self.own()), 2)
        self.assertEqual(self.wire("--remove")[0], 0)
        self.assertEqual(self.config.read_text(encoding="utf-8"), USER + "\n" + SCOPE)

    def test_removal_never_joins_two_foreign_lines(self):
        self.config.write_text("a = 1", encoding="utf-8")
        self.wire()
        with open(self.config, "a", encoding="utf-8", newline="") as handle:
            handle.write("[x]\n")
        self.wire("--remove")
        self.assertEqual(self.config.read_text(encoding="utf-8"), "a = 1\n[x]\n")

    def test_blocks_kimi_saved_in_its_own_layout_are_recognised(self):
        blocks = "".join("[[hooks]]\n" + "".join("%s = %s\n" % (k, json.dumps(v)) for k, v in reversed(list(b.items())))
                         for b in kw.wanted(PYTHON, PLAIN))
        self.config.write_text(blocks, encoding="utf-8")
        self.assertIn("already current", self.wire()[1])
        # A folder of an older release counts when it is named, and only then.
        self.assertIn("no bundle hooks", self.wire("--remove", hooks=r"C:\new\hooks")[1])
        self.assertEqual(self.wire("--remove", "--root", PLAIN.upper(), hooks=r"C:\new\hooks")[0], 0)
        self.assertFalse(self.config.exists())

    def test_what_kimi_refuses_is_not_written(self):
        for text, code in (('REFUSE = "x"\n', 3), ("hooks = []\n", 1), ("a = = 1\n", 1)):
            if code == 1 and sys.version_info < (3, 11):
                continue
            with self.subTest(text):
                self.config.write_text(text, encoding="utf-8")
                self.assertEqual(self.wire()[0], code)
                self.assertEqual((self.config.read_text(encoding="utf-8"), self.backups()), (text, []))
        self.config.write_text("a = 1\n", encoding="utf-8")
        self.assertEqual(self.wire(kimi=self.tmp / "gone.exe")[0], 3)
        self.assertEqual(self.config.read_text(encoding="utf-8"), "a = 1\n")

    def test_check_writes_nothing(self):
        self.config.write_text("a = 1\n", encoding="utf-8")
        self.assertIn("would write", self.wire("--check")[1])
        self.assertEqual((self.config.read_text(encoding="utf-8"), self.backups()), ("a = 1\n", []))

    def test_a_save_in_between_is_not_lost(self):
        self.config.write_text("a = 1\n", encoding="utf-8", newline="")
        seen = []

        def busy(_kimi, _text):
            if not seen:
                self.config.write_text("a = 2\n", encoding="utf-8", newline="")
            seen.append(1)

        with mock.patch.object(kw, "doctor", busy):
            kw.apply(str(self.config), kw.wanted(PYTHON, PLAIN), [PLAIN], "kimi")
        self.assertEqual(len(seen), 2)
        self.assertTrue(self.config.read_text(encoding="utf-8").startswith("a = 2\n"))
        self.assertEqual(len(self.backups()), 1)

    @unittest.skipUnless(real_kimi(), "Kimi is not installed")
    def test_the_real_kimi_accepts_the_file(self):
        home = self.tmp / "home"
        home.mkdir()
        base = 'default_model = "kimi-code/k3"\n\n[[hooks]]\nevent = "Stop"\ncommand = "node mine.mjs"\n'
        self.config.write_text(base, encoding="utf-8", newline="")
        with mock.patch.dict(os.environ, {"KIMI_CODE_HOME": str(home)}):
            code, said = self.wire(hooks=HOOKS, kimi=real_kimi())
            self.assertEqual(code, 0, said)
            done = subprocess.run([real_kimi(), "doctor", "config", str(self.config)], capture_output=True, text=True,
                                  stdin=subprocess.DEVNULL, timeout=90)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            # One field too many in a user's block: Kimi says no, and the file stays as it is.
            broken = base + 'enabled = true\n'
            self.config.write_text(broken, encoding="utf-8", newline="")
            code, said = self.wire(kimi=real_kimi())
            self.assertEqual((code, self.config.read_text(encoding="utf-8")), (3, broken), said)
        print("real `kimi doctor config`: exit 0 on the generated file")


if __name__ == "__main__":
    unittest.main()
