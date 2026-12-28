#!/usr/bin/env python3
"""The Hermes OpenRouter catalog hook loads the catalog after hermes_cli.models imports.

In the Microsoft Store (MSIX) Hermes layout the payload venv is read-only and
its .pth would run before hermes_cli is importable, so the shim is installed in
the writable interpreter site-packages with uabs_hermes_openrouter_hook.py.
These tests prove the hook installs the catalog beside itself once
hermes_cli.models has executed, without needing hermes_cli at startup.

Run: python TESTS/test_hermes_openrouter_hook.py
"""
from __future__ import annotations

import importlib
import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "TOOLS" / "uabs_hermes_openrouter_hook.py"
CATALOG = ROOT / "TOOLS" / "uabs_hermes_openrouter_catalog.py"


class OpenRouterHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="uabs-or-hook-"))
        self.site = self.tmp / "site"
        self.site.mkdir()
        shutil.copy2(HOOK, self.site / HOOK.name)
        # A stub catalog beside the hook: the hook loads it by file path, so a
        # different module of that name already on sys.path must not be used.
        (self.site / CATALOG.name).write_text(
            "marks = []\n"
            "def install():\n"
            "    import hermes_cli.models as models\n"
            "    models.catalog_installed = True\n"
            "    marks.append('installed')\n",
            encoding="utf-8",
        )
        self.pkg_root = self.tmp / "pkgs"
        pkg = self.pkg_root / "hermes_cli"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "auth.py").write_text("marker = True\n", encoding="utf-8")
        (pkg / "models.py").write_text(
            "catalog_installed = False\n"
            "def fetch_openrouter_models(cache_only=False):\n"
            "    return []\n",
            encoding="utf-8",
        )
        self.saved_path = list(sys.path)
        self.saved_modules = {k: sys.modules.get(k) for k in
                              ("hermes_cli", "hermes_cli.models", "uabs_hermes_openrouter_hook",
                               "uabs_hermes_openrouter_catalog")}
        for k in self.saved_modules:
            sys.modules.pop(k, None)
        sys.path.insert(0, str(self.site))
        sys.path.insert(0, str(self.pkg_root))
        self.hook_mod = None

    def tearDown(self):
        sys.meta_path[:] = [f for f in sys.meta_path if type(f).__name__ != "_UabsOpenRouterFinder"]
        for k, v in self.saved_modules.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        sys.path[:] = self.saved_path
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_catalog_installs_after_models_imports(self):
        import uabs_hermes_openrouter_hook as hook
        self.hook_mod = hook
        import hermes_cli.models as models
        self.assertTrue(models.catalog_installed)
        self.assertEqual(sys.modules["uabs_hermes_openrouter_catalog"].marks, ["installed"])

    def test_other_modules_are_not_touched(self):
        import uabs_hermes_openrouter_hook  # noqa: F401
        import hermes_cli.auth  # a sibling module: not models
        self.assertTrue(hermes_cli.auth.marker)
        self.assertNotIn("uabs_hermes_openrouter_catalog", sys.modules)

    def test_install_is_idempotent_per_process(self):
        import uabs_hermes_openrouter_hook as hook
        import hermes_cli.models  # noqa: F401
        catalog = sys.modules["uabs_hermes_openrouter_catalog"]
        hook.install_hook()
        # Importing a fresh namespaced copy of models must not throw: only one
        # finder is registered and the catalog install stays safe.
        spec = importlib.util.find_spec("hermes_cli.models")
        self.assertIsNotNone(spec)
        self.assertEqual(catalog.marks, ["installed"])

    def test_shipped_catalog_is_next_to_the_hook(self):
        self.assertTrue(CATALOG.is_file())
        self.assertTrue(HOOK.is_file())
        text = HOOK.read_text(encoding="utf-8")
        self.assertIn('"uabs_hermes_openrouter_catalog.py"', text)
        self.assertIn("hermes_cli.models", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
