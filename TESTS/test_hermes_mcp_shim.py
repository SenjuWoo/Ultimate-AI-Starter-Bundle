#!/usr/bin/env python3
"""The bundle's MCP servers start on first use in Hermes, and only where that was proved.

The patches themselves are exercised against Hermes' own code when a Hermes is
installed on this PC (skipped otherwise): the full life cycle must pass, and it
must fail as soon as one of the patches is missing. Everything else runs anywhere.

Run: python TESTS/test_hermes_mcp_shim.py
"""
from __future__ import annotations

import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SHIM = ROOT / "TOOLS" / "uabs_hermes_mcp_shim.py"
TOOL = ROOT / "TOOLS" / "hermes_mcp_lazy.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    finders = list(sys.meta_path)
    spec.loader.exec_module(module)
    sys.meta_path[:] = finders
    return module


class Marking(unittest.TestCase):
    def setUp(self):
        self.shim = load(SHIM, "uabs_shim_under_test")

    def mark(self, **servers):
        return self.shim.mark(servers, self.shim.OURS)

    def test_only_the_bundles_own_servers_become_lazy(self):
        out = self.mark(
            context7={"command": "npx", "args": ["-y", "@upstash/context7-mcp@4.9.21"]},
            headroom={"command": r"C:\bin\headroom.exe", "args": ["mcp", "serve"]},
            toolbox={"command": r"C:\bin\uabs-toolbox.exe", "args": None},
            mine={"command": "node", "args": ["my-server.js"]},
            web={"url": "http://127.0.0.1:9/uabs-toolbox"},
            broken="not a mapping",
        )
        self.assertEqual(sorted(name for name, entry in out.items() if isinstance(entry, dict) and entry.get("lazy")),
                         ["context7", "headroom", "toolbox"])
        self.assertEqual(out["broken"], "not a mapping")

    def test_only_a_server_without_state_gets_an_idle_limit(self):
        out = self.mark(context7={"command": "npx", "args": ["context7-mcp"]}, headroom={"command": "headroom"})
        self.assertEqual(out["context7"]["idle_timeout_seconds"], 1800)
        self.assertNotIn("idle_timeout_seconds", out["headroom"])

    def test_a_choice_in_the_config_wins_and_the_config_is_not_edited(self):
        entry = {"command": "uabs-toolbox", "lazy": False}
        slow = {"command": "context7-mcp", "idle_timeout_seconds": 60}
        out = self.mark(toolbox=entry, context7=slow, watched={"command": "headroom", "events": ["x"]})
        self.assertIs(out["toolbox"]["lazy"], False)
        self.assertEqual(out["context7"]["idle_timeout_seconds"], 60)
        self.assertNotIn("lazy", out["watched"])
        self.assertNotIn("lazy", slow)


class Proof(unittest.TestCase):
    """No proof for these exact sources, no patch."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="uabs-mcp-shim-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.sources = self.tmp / "tools" / "mcp"
        self.sources.mkdir(parents=True)
        shutil.copy2(SHIM, self.tmp / SHIM.name)
        self.shim = load(self.tmp / SHIM.name, "uabs_shim_proof_test")
        for name in self.shim.SOURCES:
            (self.sources / name).write_text("# " + name, encoding="utf-8")
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("UABS_HERMES_MCP_SHIM", None)

    def prove(self, ok=True):
        Path(self.shim.PROOF).write_text(
            json.dumps({"ok": ok, "fingerprint": self.shim.fingerprint(str(self.sources))}), encoding="utf-8")

    def test_modes(self):
        self.assertEqual(self.shim.mode(str(self.sources)), "unproven")
        self.prove()
        self.assertEqual(self.shim.mode(str(self.sources)), "on")
        (self.sources / "manager.py").write_text("# a Hermes update", encoding="utf-8")
        self.assertEqual(self.shim.mode(str(self.sources)), "unproven")
        self.prove(ok=False)
        self.assertEqual(self.shim.mode(str(self.sources)), "unproven")
        Path(self.shim.PROOF).write_text("[broken", encoding="utf-8")
        self.assertEqual(self.shim.mode(str(self.sources)), "unproven")
        self.prove()
        os.environ["UABS_HERMES_MCP_SHIM"] = "0"
        self.assertEqual(self.shim.mode(str(self.sources)), "off")

    def test_without_a_proof_nothing_is_imported_or_patched(self):
        manager = types.SimpleNamespace(__file__=str(self.sources / "manager.py"))
        self.assertEqual(self.shim.install(manager), "unproven")
        self.assertNotIn("tools.mcp.handlers", sys.modules)

    def test_status_reads_files_only(self):
        tool = load(TOOL, "uabs_lazy_status_test")
        home = self.tmp / "hermes"
        self.assertEqual(tool.status(str(home))["state"], "unknown")
        shutil.copytree(self.sources, home / "hermes-agent" / "tools" / "mcp")
        self.assertEqual(tool.status(str(home))["state"], "absent")
        site = home / "installs" / "a" / "environments" / "b" / "venv" / "Lib" / "site-packages"
        site.mkdir(parents=True)
        shutil.copy2(SHIM, site)
        self.assertEqual((tool.status(str(home))["state"], tool.status(str(home))["why"]), ("inactive", "unproven"))
        shim = load(site / SHIM.name, "uabs_shim_status_test")
        Path(shim.PROOF).write_text(json.dumps({"ok": True, "proved": "2026-12-29", "fingerprint": shim.fingerprint(
            str(home / "hermes-agent" / "tools" / "mcp"))}), encoding="utf-8")
        self.assertEqual(tool.status(str(home))["state"], "active")

    def test_a_new_package_version_drops_its_cached_list_in_every_profile(self):
        tool = load(TOOL, "uabs_lazy_cache_test")
        for home in (self.tmp, self.tmp / "profiles" / "code"):
            (home / "cache").mkdir(parents=True)
            (home / "cache" / "mcp_schema_cache.json").write_text(json.dumps({"toolbox": 1, "headroom": 2, "mine": 3}), encoding="utf-8")
        changed, files = tool.forget_changed(str(self.tmp), {"toolbox": "1.0.8", "headroom": "0.46.0"},
                                             {"toolbox": "1.0.9", "headroom": "0.46.0"})
        self.assertEqual((changed, files), (["toolbox"], 2))
        left = json.loads((self.tmp / "profiles" / "code" / "cache" / "mcp_schema_cache.json").read_text(encoding="utf-8"))
        self.assertEqual(left, {"headroom": 2, "mine": 3})
        # A first install knows no earlier version, so it clears nothing.
        self.assertEqual(tool.forget_changed(str(self.tmp), {}, {"headroom": "0.46.0"}), ([], 0))


class Installer(unittest.TestCase):
    def test_install_uninstall_and_doctor_know_the_hook(self):
        starter = (ROOT / "TOOLS" / "Install-Provider-Starter-Settings.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("Install-UabsHermesMcpShim -Dest $dest", starter)
        self.assertIn("'--prove'", starter)
        self.assertIn("uabs_hermes_(openrouter_(catalog|hook)|mcp_shim)", (ROOT / "UNINSTALL.ps1").read_text(encoding="utf-8-sig"))
        self.assertIn("hermes_mcp_lazy.py", (ROOT / "TOOLS" / "Test-Installed-State.ps1").read_text(encoding="utf-8-sig"))

    def test_no_writer_sets_the_deprecated_thirty_seconds(self):
        for name in ("UABS-Mcp-Write.ps1", "Migrate-HermesProfiles.ps1"):
            text = (ROOT / "TOOLS" / name).read_text(encoding="utf-8-sig")
            self.assertIsNone(re.search(r"connect_timeout'?\]?\s*[=:]\s*30\b", text), name)


def installed_hermes():
    """(python, source folder) of the Hermes on this PC, or None."""
    home = os.path.join(os.environ.get("LOCALAPPDATA", ""), "hermes")
    source = os.path.join(home, "hermes-agent")
    pythons = glob.glob(os.path.join(glob.escape(home), "installs", "*", "environments", "*", "venv", "Scripts", "python.exe"))
    if not pythons or not os.path.isfile(os.path.join(source, "tools", "mcp", "manager.py")):
        return None
    return max(pythons, key=os.path.getmtime), source


RUN = """
import runpy, site, sys
source, folder, tool = sys.argv[1:4]
sys.path.insert(0, source)
site.addsitedir(folder)
sys.argv = [tool, "--prove"]
runpy.run_path(tool, run_name="__main__")
"""


@unittest.skipUnless(installed_hermes(), "no Hermes on this PC")
class LiveHermes(unittest.TestCase):
    def prove(self, without=None):
        python, source = installed_hermes()
        with tempfile.TemporaryDirectory(prefix="uabs-shim-live-") as tmp:
            site, run = Path(tmp) / "site", Path(tmp) / "run"
            site.mkdir()
            run.mkdir()
            text = SHIM.read_text(encoding="utf-8")
            if without:
                text, count = re.subn(r"\ndef %s\(.*?\n(?=\n\ndef |\n\nclass )" % without,
                                      "\ndef %s(*ignored):\n    return False\n" % without, text, flags=re.S)
                self.assertEqual(count, 1)
            (site / SHIM.name).write_text(text, encoding="utf-8")
            # A stale copy in Hermes itself must not be the one under test.
            (site / "uabs_hermes_mcp_shim.pth").write_text(
                "import sys; sys.meta_path[:] = [f for f in sys.meta_path if type(f).__name__ != '_UabsMcpFinder']; "
                "sys.modules.pop('uabs_hermes_mcp_shim', None); sys.path.insert(0, %r); import uabs_hermes_mcp_shim\n" % str(site),
                encoding="utf-8")
            (run / "run.py").write_text(RUN, encoding="utf-8")
            env = dict(os.environ, HERMES_HOME=str(Path(tmp) / "home"), PYTHONDONTWRITEBYTECODE="1")
            env.pop("UABS_HERMES_MCP_SHIM", None)
            done = subprocess.run([python, "-X", "utf8", "-B", str(run / "run.py"), source, str(site), str(TOOL)],
                                  cwd=run, env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
            line = [row for row in done.stdout.splitlines() if row.startswith("UABS_HERMES_MCP_PROOF=")]
            self.assertTrue(line, done.stdout[-2000:] + done.stderr[-2000:])
            result = json.loads(line[-1].split("=", 1)[1])
            self.assertEqual(done.returncode, 0 if result["ok"] else 1)
            self.assertEqual((site / "uabs_hermes_mcp_shim.json").is_file(), result["ok"])
            return result

    def test_the_life_cycle_holds(self):
        result = self.prove()
        self.assertTrue(result["ok"], result)

    def test_it_needs_both_repairs(self):
        self.assertIn("without a process", self.prove(without="patch_expiry")["why"])
        why = self.prove(without="patch_pass")["why"]
        # Newer Hermes fails the pass repair at the first discovery pass (it drops the
        # tools of a server that was never started); older Hermes at the sleeping pass.
        self.assertTrue("keeps its tools" in why or "registers without a process" in why, why)


if __name__ == "__main__":
    unittest.main(verbosity=2)
