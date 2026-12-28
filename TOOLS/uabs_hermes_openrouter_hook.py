"""Load the UABS Hermes OpenRouter catalog shim when hermes_cli.models is imported.

In the Microsoft Store (MSIX) Hermes payload the interpreter starts before the
Hermes package is on sys.path, and hermes_bootstrap later replaces sys.path, so
a .pth file cannot import hermes_cli or the catalog module by name.  This small
module only installs a meta-path hook and loads the catalog beside itself by
file path once hermes_cli.models exists.  It is installed beside
uabs_hermes_openrouter_catalog.py in the writable interpreter site-packages.
"""
import importlib.machinery
import importlib.util
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CATALOG_FILE = os.path.join(_HERE, "uabs_hermes_openrouter_catalog.py")


def _install_catalog():
    catalog = sys.modules.get("uabs_hermes_openrouter_catalog")
    if catalog is None:
        spec = importlib.util.spec_from_file_location("uabs_hermes_openrouter_catalog", _CATALOG_FILE)
        if spec is None or spec.loader is None:
            return
        catalog = importlib.util.module_from_spec(spec)
        sys.modules["uabs_hermes_openrouter_catalog"] = catalog
        spec.loader.exec_module(catalog)
    catalog.install()


class _UabsOpenRouterFinder:
    def find_spec(self, fullname, path=None, target=None):
        if fullname != "hermes_cli.models":
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.loader is None:
            return None
        loader = spec.loader
        try:
            original = loader.exec_module
        except AttributeError:
            return spec

        def exec_module(module):
            original(module)
            try:
                _install_catalog()
            except Exception:
                pass

        try:
            loader.exec_module = exec_module
        except Exception:
            pass
        return spec


def install_hook():
    if not any(type(f).__name__ == "_UabsOpenRouterFinder" for f in sys.meta_path):
        sys.meta_path.insert(0, _UabsOpenRouterFinder())


install_hook()
