"""Check every model ID configured in every Hermes home against the live OpenRouter catalog.

usage: python check_hermes_models.py   # prints one MISSING line per dead ID; exit 0 always
No API key, no spend: https://openrouter.ai/api/v1/models is public.
The installed-state doctor turns MISSING lines into warnings; IDs rot silently
between visits, so nothing else in the bundle watches them (lesson
20261211-171000-outdated-installed-hermes-profiles-carry-model-ids).
"""
import json
import os
import sys
import urllib.request


def walk(node, path=""):
    """Yield (path, model id) for every OpenRouter-looking model string in a config tree."""
    if isinstance(node, dict):
        provider = str(node.get("provider", "openrouter"))
        for key, value in node.items():
            here = "%s.%s" % (path, key) if path else str(key)
            if key in ("model", "default", "openrouter_model") and isinstance(value, str) and "/" in value:
                if provider in ("openrouter", "auto", ""):
                    yield here, value
            elif path.endswith("aliases") and isinstance(value, str) and value.startswith("openrouter/"):
                yield here, value[len("openrouter/"):]
            else:
                yield from walk(value, here)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            yield from walk(item, "%s[%d]" % (path, index))


def main():
    try:
        import yaml
    except ImportError:
        print("CATALOG_UNAVAILABLE no yaml module")
        return 0
    home = os.environ.get("HERMES_HOME") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "hermes")
    request = urllib.request.Request("https://openrouter.ai/api/v1/models", headers={"User-Agent": "curl/8"})
    try:
        with urllib.request.urlopen(request, timeout=40) as fh:
            data = json.loads(fh.read().decode("utf-8", "replace"))["data"]
    except Exception as exc:
        print("CATALOG_UNAVAILABLE %s" % exc)
        return 0
    known = {m["id"] for m in data} | {m.get("canonical_slug") for m in data}
    roots = {"(default)": home}
    profiles = os.path.join(home, "profiles")
    if os.path.isdir(profiles):
        for name in sorted(os.listdir(profiles)):
            if not name.startswith(".") and os.path.isdir(os.path.join(profiles, name)):
                roots[name] = os.path.join(profiles, name)
    missing = 0
    for name, root in roots.items():
        config = os.path.join(root, "config.yaml")
        if not os.path.isfile(config):
            continue
        try:
            with open(config, encoding="utf-8") as fh:
                tree = yaml.safe_load(fh) or {}
        except Exception:
            continue
        for section in ("model", "delegation", "moa", "image_gen", "auxiliary", "fallback_providers"):
            for path, model in walk(tree.get(section), section):
                if model not in known:
                    missing += 1
                    parked = path.startswith("moa") and not (tree.get("moa") or {}).get("active_preset")
                    live = " (moa preset not active)" if parked else ""
                    print("MISSING %-11s %-58s %s%s" % (name, path, model, live))
    print("catalog %d models; %d configured IDs missing" % (len(data), missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
