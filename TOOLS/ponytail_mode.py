"""Ponytail mode for every provider, through Ponytail's own native setting.

Upstream ponytail 5.x resolves its mode as: `PONYTAIL_DEFAULT_MODE` env var, then
`%APPDATA%\\ponytail\\config.json` -> {"defaultMode": ...}, then "full". Its hooks
skip activation entirely at "off" - no rules, no flag, no banner - so the bundle
sets that native value instead of inventing a parallel mode system. The plugin
stays installed everywhere.

Copied skill folders are a second injection path, because skill descriptions
auto-trigger. They are parked on "off" and restored on demand. Parking never
deletes or overwrites anything: each archive carries a hash of its original path,
and a collision is reported instead of resolved by destruction.

An enabled plugin is the same path in another form: it lists its skills,
descriptions included, in every session, and Claude Code's skillOverrides does
not apply to plugin skills. Kimi goes further: an enabled plugin's AGENTS.md is
part of the system prompt. So "off" and "auto" also switch the plugin off where
the bundle owns the switch (PLUGIN_SWITCHES below) - backed up first with every
other key kept; lite/full/ultra switch it back on. Antigravity's config.json is
left untouched (owned by Antigravity's language server; copied ponytail* skills
are still parked). While off, /ponytail is not available in Claude, Codex and
Kimi; `ponytail_mode.py lite --apply` brings it back.

`auto` is the third state: a deterministic classifier in TOOLS/hooks/ponytail_auto.py
reads each prompt and decides off/lite/full (never ultra; creative work stays off).
Here it means "native default off, copied activation skills parked, plugin
switched off, hook decides per turn". The hook carries its own rules, so it does not
need the plugin.

    python TOOLS/ponytail_mode.py status            # read-only
    python TOOLS/ponytail_mode.py off               # dry-run: prints the plan
    python TOOLS/ponytail_mode.py lite --apply      # native config + skills
    python TOOLS/ponytail_mode.py init --apply      # install time: off only if never chosen
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

LEVELS = ("off", "lite", "full", "ultra", "auto")
SKILL_PREFIX = "ponytail"
STATE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Ultimate-AI-Starter-Bundle" / "ponytail-mode"
PARKED = STATE / "parked"


def native_config():
    """Exactly upstream's order: XDG_CONFIG_HOME, then APPDATA, then ~/.config.

    Upstream ponytail-config.js checks XDG_CONFIG_HOME on every platform before the
    Windows %APPDATA% fallback; reading only APPDATA would report OFF while the plugin
    still resolved FULL.
    """
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "ponytail" / "config.json"
    if os.name == "nt":
        base = os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
        return Path(base) / "ponytail" / "config.json"
    return Path.home() / ".config" / "ponytail" / "config.json"


def claude_home(home=None):
    """CLAUDE_CONFIG_DIR overrides ~/.claude, the same way Claude Code resolves it."""
    custom = os.environ.get("CLAUDE_CONFIG_DIR")
    if custom:
        return Path(custom)
    return Path(home or Path.home()) / ".claude"


def provider_homes(home=None):
    # An explicit home is a sandbox: every provider resolves inside it, so a test
    # can never reach the real LOCALAPPDATA (Hermes) or ANTIGRAVITY_HOME.
    explicit = home is not None
    home = Path(home or Path.home())
    if explicit:
        local, antigravity = home / "AppData" / "Local", home / ".gemini" / "config"
    else:
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        # The catalog's Antigravity home: skills and plugins live under config\.
        antigravity = Path(os.environ.get("ANTIGRAVITY_HOME") or home / ".gemini" / "config")
    homes = {
        "Claude": claude_home(home),
        "Codex": home / ".agents",
        "Grok": home / ".grok",
        "GrokBot": home / ".grokbot" / "workspace" / ".agents",
        "Kimi": home / ".kimi-code",
        "Antigravity": antigravity,
        "Hermes": local / "hermes",
    }
    # Hermes loads skills from the shared root *and* from every profile root.
    profiles = homes["Hermes"] / "profiles"
    if profiles.is_dir():
        for profile in sorted(profiles.iterdir()):
            # Dot folders (Hermes keeps removed profiles in `.deleted`) are not profiles.
            if not profile.name.startswith(".") and (profile / "skills").is_dir():
                homes["Hermes/%s" % profile.name] = profile
    return homes


def installed_skill_dirs(home_dir):
    """Ponytail* skill folders under a provider home."""
    found, base = [], home_dir / "skills"
    if not base.is_dir():
        return found
    for child in sorted(base.iterdir()):
        if child.is_dir() and child.name.startswith(SKILL_PREFIX):
            found.append(child)
    return found


# Where each provider records whether the ponytail plugin is enabled. Claude uses
# settings.json (enabledPlugins); Codex uses ~/.codex/config.toml ([plugins."ponytail@ponytail"]);
# Kimi uses plugins/installed.json, where "plugins" is a list of {id, enabled, ...}.
# Antigravity's config.json is owned by its language server and must not be hand-edited.
PLUGIN_SWITCHES = {"Claude": "settings.json", "Codex": "config.toml", "Kimi": "plugins/installed.json"}


def _codex_config_path(home_dir):
    return home_dir.parent / ".codex" / "config.toml"


def _kimi_entry(data):
    """Ponytail's own entry in Kimi's plugin list, or None."""
    plugins = data.get("plugins") if isinstance(data, dict) else None
    for entry in plugins if isinstance(plugins, list) else ():
        if isinstance(entry, dict) and entry.get("id") == SKILL_PREFIX and "enabled" in entry:
            return entry
    return None


def plugin_switch(provider, home_dir):
    """(path, key, enabled) for the provider's ponytail plugin entry, or None if absent."""
    if provider not in PLUGIN_SWITCHES:
        return None
    if provider == "Codex":
        import re
        path = _codex_config_path(home_dir)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            return None
        m = re.search(
            r'(?ms)^\[plugins\."ponytail@ponytail"\][^\r\n]*\r?\n(.*?)(?=^\[|\Z)',
            text,
        )
        if not m:
            return None
        em = re.search(r'(?m)^[ \t]*enabled[ \t]*=[ \t]*(true|false)\b', m.group(1))
        if not em:
            return None
        return path, 'ponytail@ponytail', (em.group(1).lower() == "true")
    path = home_dir / PLUGIN_SWITCHES[provider]
    data, err = read_json(path)
    if err or not isinstance(data, dict):
        return None
    if provider == "Claude":
        for key, value in (data.get("enabledPlugins") or {}).items():
            if key.lower().split("@")[0] == SKILL_PREFIX:
                return path, key, bool(value)
        return None
    entry = _kimi_entry(data)
    return None if entry is None else (path, SKILL_PREFIX, bool(entry["enabled"]))


def read_state():
    data, _ = read_json(STATE / "state.json")
    return data if isinstance(data, dict) else {}


def status(home=None):
    state = read_state()
    requested = state.get("mode", "off")
    data, err = read_json(native_config())
    configured = None if err else (data or {}).get("defaultMode")
    env_mode = (os.environ.get("PONYTAIL_DEFAULT_MODE") or "").strip().lower() or None
    # Upstream resolution order: env var, then config file, then "full".
    native = env_mode or configured or "full (upstream default)"
    homes = provider_homes(home)
    rows, leaks, mismatches = {}, [], []
    for name, home_dir in homes.items():
        dirs = installed_skill_dirs(home_dir)
        switch = plugin_switch(name, home_dir)
        rows[name] = {
            "home": str(home_dir),
            "skills": [p.name for p in dirs],
            "plugin_enabled": None if switch is None else switch[2],
        }
        # The plugin's hook emits nothing at off, but loaded skill copies and an
        # enabled plugin both list skill descriptions that trigger on their own.
        if native == "off" and dirs:
            leaks.append("%s still loads %d ponytail skill(s)" % (name, len(dirs)))
        if native == "off" and rows[name]["plugin_enabled"]:
            leaks.append("%s still has the ponytail plugin enabled, so its skills are listed" % name)
    if err:
        mismatches.append("config.json is not valid JSON: %s" % err)
    if env_mode:
        mismatches.append("PONYTAIL_DEFAULT_MODE=%s overrides the config file" % env_mode)
    if requested in LEVELS and requested != "auto" and native != requested:
        mismatches.append("requested %s but the effective default is %s" % (requested, native))
    if requested == "auto" and (native != "off" or leaks):
        mismatches.append("auto needs the native default at off and no loaded skills")
    effective = "UNKNOWN" if err else native
    if requested == "auto" and native == "off" and not leaks:
        effective = "auto (hook decides per turn; nothing loaded by default)"
    # An enabled plugin also *registers* its bundled skills. That is not injection -
    # the hook stays silent at off - but it does mean the skills can be invoked or
    # matched by a model, so it is reported rather than hidden behind "no leaks".
    plugin_skills = []
    plug_dir = provider_homes(home)["Hermes"] / "plugins" / SKILL_PREFIX / "skills"
    if plug_dir.is_dir():
        plugin_skills = sorted(p.name for p in plug_dir.iterdir() if p.is_dir())
    return {"requested": requested, "native": native, "configured": configured,
            "env_override": env_mode, "effective": effective,
            "native_config": str(native_config()), "providers": rows,
            "leaks": leaks, "mismatches": mismatches, "plugin_skills": plugin_skills,
            # A JSON value is configuration, never proof of what a live session got.
            "runtime_verified": False,
            "note": "native config applies to new sessions; a JSON value is not runtime proof"}


def read_json(path):
    """Read JSON without ever treating a broken file as empty and overwriting it."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig")), None
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError) as exc:
        return None, str(exc)


def _park_name(src):
    # Original path in the archive name: two profiles can hold different copies of
    # the same skill name, and neither may replace the other.
    return "%s__%s" % (Path(src).name, hashlib.sha256(str(src).encode("utf-8")).hexdigest()[:10])


def _tree_digest(root):
    h = hashlib.sha256()
    for path in sorted(Path(root).rglob("*")):
        h.update(str(path.relative_to(root)).encode())
        if path.is_file():
            h.update(path.read_bytes())
    return h.hexdigest()


def plan(mode, home=None, source_tree=None):
    """Pure: describes what a change would do. Never touches the disk."""
    if mode not in LEVELS:
        raise SystemExit("unknown mode %r (use %s)" % (mode, ", ".join(LEVELS)))
    native_mode = "off" if mode == "auto" else mode
    # AUTO injects through the classifier hook only. Leaving the skill folders in
    # place would let a skill description trigger independently and override the
    # classifier's OFF decision, so every non-manual mode parks them.
    want_skills = mode in ("lite", "full", "ultra")
    actions = []

    data, err = read_json(native_config())
    if err:
        actions.append({"kind": "config_malformed", "path": str(native_config()), "error": err})
    elif (data or {}).get("defaultMode") != native_mode:
        actions.append({"kind": "native_config", "path": str(native_config()),
                        "from": (data or {}).get("defaultMode"), "to": native_mode})

    homes = provider_homes(home)
    # Only an existing entry is flipped: a machine without the plugin gets none.
    for provider in PLUGIN_SWITCHES:
        switch = plugin_switch(provider, homes[provider])
        if switch is not None and switch[2] != want_skills:
            actions.append({"kind": "plugin_enable", "provider": provider, "path": str(switch[0]),
                            "key": switch[1], "from": switch[2], "to": want_skills})
    if not want_skills:
        for name, home_dir in homes.items():
            for src in installed_skill_dirs(home_dir):
                actions.append({"kind": "park", "provider": name, "src": str(src),
                                "dest": str(PARKED / name.replace("/", "-") / _park_name(src))})
    else:
        for name, home_dir in homes.items():
            # Where the bundle owns the plugin switch, the plugin (switched on
            # above) delivers the skills; a restored copy would list each twice.
            if plugin_switch(name, home_dir) is not None:
                continue
            present = {p.name for p in installed_skill_dirs(home_dir)}
            archive = PARKED / name.replace("/", "-")
            if archive.is_dir():
                for entry in sorted(archive.iterdir()):
                    original = entry.name.split("__")[0]
                    # Only real parked skills come back. `_duplicates` is an archive of
                    # extra copies, never something a provider may load, and a folder
                    # without a SKILL.md is not a skill at all.
                    if not entry.is_dir() or entry.name == "_duplicates":
                        continue
                    if not original.startswith(SKILL_PREFIX) or not (entry / "SKILL.md").is_file():
                        continue
                    if original not in present:
                        actions.append({"kind": "restore_parked", "provider": name,
                                        "src": str(entry), "dest": str(home_dir / "skills" / original)})
                        present.add(original)
            if source_tree and Path(source_tree).is_dir():
                for src in sorted(Path(source_tree).iterdir()):
                    if src.is_dir() and src.name.startswith(SKILL_PREFIX) and src.name not in present:
                        actions.append({"kind": "restore_bundle", "provider": name,
                                        "src": str(src), "dest": str(home_dir / "skills" / src.name)})
                        present.add(src.name)
    return actions


def execute(actions, stamp=None):
    """Runs a plan. Never deletes: a collision is reported, both copies stay."""
    stamp = stamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    results = []
    for action in actions:
        kind = action["kind"]
        if kind == "config_malformed":
            results.append(dict(action, ok=False,
                                message="config exists but is not valid JSON; left untouched"))
        elif kind == "native_config":
            path = Path(action["path"])
            data, _ = read_json(path)
            data = data if isinstance(data, dict) else {}
            if path.exists():
                shutil.copy2(path, path.with_suffix(".json.bak-ponytail-%s" % stamp))
            data["defaultMode"] = action["to"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
            results.append(dict(action, ok=True))
        elif kind == "plugin_enable":
            path = Path(action["path"])
            if action["provider"] == "Codex":
                import re
                try:
                    raw = path.read_bytes()
                    text = raw.decode("utf-8-sig")
                except (OSError, UnicodeDecodeError) as exc:
                    results.append(dict(action, ok=False, message="%s unreadable (%s)" % (path.name, exc)))
                    continue
                val = "true" if action["to"] else "false"
                new_text, count = re.subn(
                    r'(?ms)(^\[plugins\."ponytail@ponytail"\][^\r\n]*\r?\n(?:(?!^\[).)*?^[ \t]*enabled[ \t]*=[ \t]*)(?:true|false)\b',
                    r'\g<1>' + val,
                    text,
                    count=1,
                )
                if count != 1:
                    results.append(dict(action, ok=False, message="ponytail plugin table missing in config.toml"))
                    continue
                if new_text != text:
                    shutil.copy2(path, path.with_suffix(".toml.bak-ponytail-%s" % stamp))
                    temp = path.with_suffix(".toml.ponytail.tmp")
                    temp.write_bytes(new_text.encode("utf-8"))
                    os.replace(temp, path)
                results.append(dict(action, ok=True))
                continue
            data, err = read_json(path)
            if action["provider"] == "Claude":
                table, key = (data.get("enabledPlugins") if isinstance(data, dict) else None), action["key"]
            else:
                table, key = _kimi_entry(data), "enabled"
            if err or not isinstance(table, dict):
                results.append(dict(action, ok=False, message="%s unreadable; left untouched" % path.name))
                continue
            shutil.copy2(path, path.with_suffix(".json.bak-ponytail-%s" % stamp))
            table[key] = action["to"]
            temp = path.with_suffix(".json.ponytail.tmp")
            temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(temp, path)
            results.append(dict(action, ok=True))
        elif kind == "park":
            src, dest = Path(action["src"]), Path(action["dest"])
            if dest.exists():
                if _tree_digest(src) == _tree_digest(dest):
                    # Identical to the archive: move the live duplicate into a
                    # quarantine folder rather than deleting it, so nothing the tool
                    # did not create can ever vanish.
                    quarantine = dest.parent / "_duplicates" / ("%s__%s" % (src.name, stamp))
                    quarantine.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), str(quarantine))
                    results.append(dict(action, ok=True, message="duplicate moved to _duplicates"))
                else:
                    data_dest = dest.with_name(dest.name + "__" + _tree_digest(src)[:8])
                    if data_dest.exists():
                        results.append(dict(action, ok=False, message="a different copy is already archived"))
                        continue
                    data_dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), str(data_dest))
                    results.append(dict(action, ok=True, message="parked as %s" % data_dest.name))
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            results.append(dict(action, ok=True))
        elif kind in ("restore_parked", "restore_bundle"):
            src, dest = Path(action["src"]), Path(action["dest"])
            if dest.exists():
                results.append(dict(action, ok=False, message="destination exists; both kept"))
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            if kind == "restore_bundle":
                shutil.copytree(src, dest)
            else:
                shutil.move(str(src), str(dest))
            results.append(dict(action, ok=True))
        else:
            results.append(dict(action, ok=False, message="unknown action"))
    return results


def main(argv=None, home=None):
    # `home` exists for tests: a test that calls main() without it acts on the
    # real provider folders, which is how one once flipped a live plugin setting.
    ap = argparse.ArgumentParser(description="Ponytail mode through Ponytail's native config (default: off)")
    ap.add_argument("mode", nargs="?", default="status", choices=("status", "init") + LEVELS)
    ap.add_argument("--apply", action="store_true", help="execute the plan; without it nothing changes")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--source-tree", help="skills tree to restore from (default: this checkout)")
    args = ap.parse_args(argv)

    if args.mode == "status":
        report = status(home=home)
        if args.json:
            print(json.dumps(report, indent=1))
            return 0 if not (report["leaks"] or report["mismatches"]) else 1
        print("requested: %s | native defaultMode: %s | effective: %s"
              % (report["requested"], report["native"], report["effective"]))
        print("native config: %s" % report["native_config"])
        if report["env_override"]:
            print("environment override: PONYTAIL_DEFAULT_MODE=%s" % report["env_override"])
        for name, row in report["providers"].items():
            skills = ", ".join(row["skills"]) or "-"
            plugin = "" if row["plugin_enabled"] is None else " plugin=%s" % row["plugin_enabled"]
            print("  %-16s skills: %s%s" % (name, skills, plugin))
        for leak in report["leaks"]:
            print("  LEAK: %s" % leak)
        for mismatch in report["mismatches"]:
            print("  MISMATCH: %s" % mismatch)
        if report.get("plugin_skills"):
            print("  registered by the plugin (not injected at off): %s"
                  % ", ".join(report["plugin_skills"]))
        print(report["note"])
        return 0 if not (report["leaks"] or report["mismatches"]) else 1

    mode = args.mode
    if mode == "init":
        # Installers re-copy skill folders on every run, so init must re-assert the
        # chosen mode rather than only recording it: an idempotent pass parks what
        # the copy step just laid down.
        existing = read_state().get("mode")
        if existing:
            print("existing choice kept: %s" % existing)
            mode = existing
        else:
            mode = "off"

    actions = plan(mode, home=home, source_tree=_tree(args))
    if args.json:
        print(json.dumps(actions, indent=1))
    else:
        for action in actions:
            detail = action.get("src") or action.get("path")
            if action["kind"] == "plugin_enable":
                detail = "%s %s -> %s (%s)" % (action["provider"], action["key"], action["to"], action["path"])
            print("  %-15s %s" % (action["kind"], detail))
    if not args.apply:
        print("dry-run: nothing changed (add --apply)")
        return 0

    results = execute(actions)
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "state.json").write_text(json.dumps(
        {"mode": mode, "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")},
        indent=1) + "\n", encoding="utf-8")
    failures = [r for r in results if not r["ok"]]
    for item in failures:
        print("  FAILED %s: %s" % (item["kind"], item.get("message")))
    print("applied %d action(s), %d failure(s); new sessions pick this up"
          % (len(results), len(failures)))
    if home is None:
        _sync_claude_auto_hook()
    return 0 if not failures else 1


def _sync_claude_auto_hook():
    """The per-prompt Ponytail hook (Claude, Hermes and its profiles) exists only in AUTO.

    In every other mode the hook decides nothing, yet Claude would still start a
    Python process for it on every prompt (~200 ms measured 2026-12-17), so the
    installed hook is wired when the choice is AUTO and unwired otherwise.
    """
    script = STATE.parent / "hooks" / "ponytail_auto.py"
    if not script.is_file():
        return
    import subprocess
    done = subprocess.run([sys.executable, str(script), "wire", "all", "--if-auto"],
                          capture_output=True, text=True)
    for line in (done.stdout or "").splitlines():
        print("  " + line)


def _tree(args):
    if args.source_tree:
        return Path(args.source_tree)
    return Path(__file__).resolve().parent.parent / "_CANONICAL-SKILLS"


if __name__ == "__main__":
    sys.exit(main())
