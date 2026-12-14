"""Converge Hermes model routing on every profile (pack fingerprint migration).

usage: python set_hermes_routing.py --home <hermes-root> [--check]

Routing (owner pick, 2026-12-14; see docs/HERMES-MODELS.md):
  main model     deepseek/deepseek-v4.1-flash-1214   (quality core, native vision)
  delegation research ("advisor")  deepseek/deepseek-v4.1-flash-1214 @ high
  delegation execute + fallback    meta/muse-ember-1.1:free (bulk work, $0)
  auxiliary vision/approval/mcp    deepseek/deepseek-v4.1-flash-1214 (quality)
  auxiliary compression/skills_hub/curator  meta/muse-ember-1.1:free (utility)
  MoA aggregator (top + deepseek_particle preset)        deepseek-v4.1-flash-1214

Only pack-shipped values migrate (per field): a profile carrying an
owner-chosen value keeps it. Decisions are made on the RAW file values;
writes go through hermes_cli load_config/save_config in a per-profile
worker (the same runtime the migrator uses), each file is backed up
first, and every profile is re-read through `hermes config get` after
the write. A failed profile is restored from its backup.

Exit 0 = converged or kept, 1 = a profile failed (restored), 2 = cannot run.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

MAIN_MODEL = "deepseek/deepseek-v4.1-flash-1214"
FREE_MODEL = "meta/muse-ember-1.1:free"
PROVIDER = "openrouter"

MAIN_FINGERPRINT = {"meta/muse-ember-1.1:free", "openrouter/auto"}
EXECUTE_FINGERPRINT = {"openrouter/auto"}
RESEARCH_FINGERPRINT = {
    "deepseek/deepseek-v4.1-flash-1017",
    "openrouter/auto",
    "nvidia/nemotron-3.5-lightning:free",
}
AGGREGATOR_FINGERPRINT = {
    "deepseek/deepseek-v4.1-flash-1017",
    "openrouter/auto",
    "meta/muse-ember-1.1:free",
}
LING_RETIRED = {
    "inclusionai/ling-3.0-flash-vl:free",
    "openrouter/inclusionai/ling-3.0-flash-vl:free",
}
AUX_FREE_KEYS = ("compression", "skills_hub", "curator")
LOCAL_PROVIDERS = {"lmstudio", "ollama", "local", "llamacpp", "llama.cpp"}


def _norm(value):
    if not isinstance(value, str):
        return ""
    v = value.strip()
    if v.lower().startswith("openrouter/"):
        v = v[len("openrouter/"):]
    return v


def _in(value, options):
    return _norm(value) in {_norm(o) for o in options}


def plan_changes(raw):
    """Pure fingerprint decision on raw (declared) config values.

    Returns (changes, skip_reason). changes: list of
    {"path": dotted, "to": value} for fields carrying a pack-shipped
    value. skip_reason is set when the whole profile is left alone.
    """
    raw = raw if isinstance(raw, dict) else {}
    model = raw.get("model") if isinstance(raw.get("model"), dict) else {}
    provider = _norm(model.get("provider")) or "auto"
    default = model.get("default")
    if provider in LOCAL_PROVIDERS or (isinstance(default, str) and default.strip().lower().startswith("local-")):
        return [], "local-model profile (main provider %r kept)" % model.get("provider")

    changes = []

    def add(path, to):
        changes.append({"path": path, "to": to})

    # Main model: pack default (free / routed auto / unset) -> pinned 1214.
    if default is None or default == "" or _in(default, MAIN_FINGERPRINT):
        if _norm(default) != _norm(MAIN_MODEL):
            add("model.default", MAIN_MODEL)
            if provider in ("auto", ""):
                add("model.provider", PROVIDER)

    delegation = raw.get("delegation") if isinstance(raw.get("delegation"), dict) else {}
    # Fallback child route: unset/auto follows the cheap model, never a
    # premium vendor default (a child missing the map lands here).
    dmodel = delegation.get("model")
    if dmodel is None or dmodel in ("", "auto"):
        add("delegation.model", FREE_MODEL)
        add("delegation.provider", PROVIDER)

    backends = delegation.get("backends") if isinstance(delegation.get("backends"), dict) else {}
    mmap = backends.get("model_map") if isinstance(backends.get("model_map"), dict) else {}
    options = mmap.get("options") if isinstance(mmap.get("options"), list) else []
    for i, opt in enumerate(options):
        if not isinstance(opt, dict):
            continue
        name = opt.get("name")
        base = "delegation.backends.model_map.options.%d" % i
        if name == "execute" and _in(opt.get("model"), EXECUTE_FINGERPRINT):
            add(base + ".model", FREE_MODEL)
            add(base + ".provider", PROVIDER)
            add(base + ".reasoning_effort", "medium")
        elif name == "research" and _in(opt.get("model"), RESEARCH_FINGERPRINT):
            add(base + ".model", MAIN_MODEL)
            add(base + ".provider", PROVIDER)
            add(base + ".reasoning_effort", "high")

    aux = raw.get("auxiliary") if isinstance(raw.get("auxiliary"), dict) else {}

    def aux_pin(key, target, also_free=False):
        block = aux.get(key) if isinstance(aux.get(key), dict) else {}
        prov = block.get("provider")
        mdl = block.get("model")
        if key == "compression" and mdl in LING_RETIRED:
            add("auxiliary.%s.model" % key, target)
            add("auxiliary.%s.provider" % key, PROVIDER)
            return
        if also_free and prov == PROVIDER and _norm(mdl) == _norm(FREE_MODEL):
            add("auxiliary.%s.model" % key, target)
            return
        if prov in (None, "", "auto") and mdl in (None, ""):
            add("auxiliary.%s.model" % key, target)
            add("auxiliary.%s.provider" % key, PROVIDER)

    aux_pin("vision", MAIN_MODEL)
    # Approval and MCP discovery are quality-sensitive judgments; both are
    # infrequent and small, so the main model costs little there. Their
    # fingerprint also accepts the free pin an earlier pack run wrote
    # (2026-12-14 first pass), so those converge forward.
    aux_pin("approval", MAIN_MODEL, also_free=True)
    aux_pin("mcp", MAIN_MODEL, also_free=True)
    for key in AUX_FREE_KEYS:
        aux_pin(key, FREE_MODEL)

    moa = raw.get("moa") if isinstance(raw.get("moa"), dict) else {}

    def agg_pin(path, holder):
        agg = holder.get("aggregator") if isinstance(holder.get("aggregator"), dict) else {}
        if _in(agg.get("model"), AGGREGATOR_FINGERPRINT):
            add(path + ".model", MAIN_MODEL)
            add(path + ".provider", PROVIDER)

    agg_pin("moa.aggregator", moa)
    presets = moa.get("presets") if isinstance(moa.get("presets"), dict) else {}
    preset = presets.get("deepseek_particle") if isinstance(presets.get("deepseek_particle"), dict) else {}
    if preset:
        agg_pin("moa.presets.deepseek_particle.aggregator", preset)

    return changes, ""


def _set_path(cfg, dotted, value):
    parts = dotted.split(".")
    node = cfg
    for part in parts[:-1]:
        if part.isdigit():
            node = node[int(part)]
        else:
            node = node.setdefault(part, {})
    last = parts[-1]
    if last.isdigit():
        node[int(last)] = value
    else:
        node[last] = value


def _get_path(cfg, dotted):
    node = cfg
    for part in dotted.split("."):
        if node is None:
            return None
        node = node[int(part)] if part.isdigit() else (node.get(part) if isinstance(node, dict) else None)
    return node


# ---------------------------------------------------------------- worker

def _load_yaml_module():
    try:
        import hermes_yaml as _yaml
        return _yaml
    except ImportError:
        import yaml as _yaml
        return _yaml


def run_worker(profile_dir, check):
    """Runs under the Hermes runtime python; HERMES_HOME=profile_dir."""
    _yaml = _load_yaml_module()
    config_path = os.path.join(profile_dir, "config.yaml")
    with open(config_path, encoding="utf-8-sig") as fh:
        raw = _yaml.safe_load(fh) or {}
    changes, skip = plan_changes(raw)
    result = {"changes": changes, "skip": skip, "applied": False}
    if changes and not check:
        from hermes_cli.config import load_config, save_config
        cfg = load_config()
        for change in changes:
            _set_path(cfg, change["path"], change["to"])
        save_config(cfg)
        result["applied"] = True
    print(json.dumps(result))
    return 0


# ---------------------------------------------------------------- parent

def _hermes_exe_candidates(home):
    return [
        os.path.join(home, "bin", "hermes.exe"),
        os.path.join(home, "hermes-agent", ".hermes", "bin", "hermes.exe"),
        os.path.join(home, "hermes-agent", "venv", "Scripts", "hermes.exe"),
        os.path.join(home, "hermes-agent", ".hermes", "bin", "hermes"),
    ]


def _resolve_runtime(home):
    """Mirror Invoke-UabsHermesPython: launcher -> runtime command list."""
    for exe in _hermes_exe_candidates(home):
        if not os.path.isfile(exe):
            continue
        try:
            r = subprocess.run([exe, "--print-runtime-command", "--module", "runpy"],
                               capture_output=True, text=True, timeout=60)
        except Exception:
            continue
        if r.returncode != 0:
            continue
        try:
            runtime = json.loads((r.stdout or "").strip().splitlines()[-1])
        except Exception:
            continue
        if not (isinstance(runtime, list) and len(runtime) >= 1 and os.path.isfile(str(runtime[0]))):
            continue
        call = "runpy.run_module('runpy', run_name='__main__', alter_sys=True)"
        if len(runtime) > 1 and call in str(runtime[-1]):
            runtime[-1] = str(runtime[-1]).replace(
                call, "runpy.run_path(sys.argv.pop(1), run_name='__main__')")
        return exe, [str(runtime[0]), "-X", "utf8"] + [str(x) for x in runtime[1:]]
    return None, None


def _profiles(home):
    out = [("default", home)]
    base = os.path.join(home, "profiles")
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            root = os.path.join(base, name)
            if not name.startswith(".") and os.path.isdir(root) and os.path.isfile(os.path.join(root, "config.yaml")):
                out.append((name, root))
    return out


def _cli_get(exe, name, section):
    args = [exe]
    if name != "default":
        args += ["-p", name]
    args += ["config", "get", section, "--json"]
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError("exit %d: %s" % (r.returncode, (r.stderr or r.stdout or "")[:200]))
    text = r.stdout or ""
    # the JSON value is one line; take the last line starting with { or [
    lines = [ln for ln in text.splitlines() if ln.strip().startswith(("{", "["))]
    if not lines:
        raise RuntimeError("no JSON in config get output")
    return json.loads(lines[-1])


def _expected_after(changes):
    expect = {}
    for change in changes:
        expect[change["path"]] = change["to"]
    return expect


def _verify(exe, name, profile_dir, changes):
    """Re-read through the CLI; fall back to the saved file. Returns notes."""
    notes = []
    want = _expected_after(changes)
    # model.default is the headline proof on every migrated profile.
    try:
        model = _cli_get(exe, name, "model") or {}
        got = model.get("default")
        exp = want.get("model.default")
        if exp is not None and _norm(got) != _norm(exp):
            return ["verify FAIL model.default=%r expected %r" % (got, exp)]
        notes.append("cli model=%s" % got)
    except Exception as exc:
        notes.append("cli re-read unavailable (%s); file re-read used" % exc)
    # File re-read for the remaining planned paths.
    try:
        _yaml = _load_yaml_module()
        with open(os.path.join(profile_dir, "config.yaml"), encoding="utf-8-sig") as fh:
            saved = _yaml.safe_load(fh) or {}
        bad = []
        for path, exp in want.items():
            if path == "model.default":
                continue
            got = _get_path(saved, path)
            if _norm(got) != _norm(exp):
                bad.append("%s=%r!=%r" % (path, got, exp))
        if bad:
            return ["verify FAIL " + ", ".join(bad)]
    except Exception as exc:
        return ["verify FAIL file re-read: %s" % exc]
    return notes


def main(argv=None):
    ap = argparse.ArgumentParser(description="Converge Hermes model routing (fingerprint migration)")
    ap.add_argument("--home", default=os.environ.get("LOCALAPPDATA", "") and os.path.join(os.environ["LOCALAPPDATA"], "hermes"))
    ap.add_argument("--check", action="store_true", help="report would-change fields; write nothing")
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--profile-dir", default="", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if args.worker:
        return run_worker(args.profile_dir or args.home, args.check)

    home = os.path.abspath(args.home)
    if not os.path.isfile(os.path.join(home, "config.yaml")):
        print("FAIL Hermes home not found at %s" % home)
        return 2
    exe, runtime_prefix = _resolve_runtime(home)
    if not exe:
        print("FAIL Hermes launcher not found under %s; nothing changed" % home)
        return 2

    script = os.path.abspath(__file__)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = os.path.join(home, "backups", "routing-" + stamp)
    failures = 0
    for name, profile_dir in _profiles(home):
        config_path = os.path.join(profile_dir, "config.yaml")
        label = name
        try:
            if not args.check:
                os.makedirs(backup_dir, exist_ok=True)
                shutil.copy2(config_path, os.path.join(backup_dir, name + ".yaml"))
            env = dict(os.environ)
            env["HERMES_HOME"] = profile_dir
            env["PYTHONUTF8"] = "1"
            cmd = runtime_prefix + [script, "--worker", "--profile-dir", profile_dir]
            if args.check:
                cmd.append("--check")
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=env)
            if r.returncode != 0:
                raise RuntimeError("worker exit %d: %s" % (r.returncode, (r.stderr or "")[-400:]))
            lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip().startswith("{")]
            if not lines:
                raise RuntimeError("worker returned no JSON")
            result = json.loads(lines[-1])
        except Exception as exc:
            failures += 1
            restored = ""
            if not args.check:
                bak = os.path.join(backup_dir, name + ".yaml")
                if os.path.isfile(bak):
                    shutil.copy2(bak, config_path)
                    restored = " (backup restored)"
            print("FAIL %s: %s%s" % (label, exc, restored))
            continue

        changes = result.get("changes") or []
        skip = result.get("skip") or ""
        if skip:
            print("KEPT %s: %s" % (label, skip))
            continue
        if not changes:
            print("OK %s: routing already converged" % label)
            continue
        paths = ", ".join(c["path"] for c in changes)
        if args.check:
            print("WOULD %s: %s" % (label, paths))
            continue
        problems = _verify(exe, name, profile_dir, changes)
        if problems and problems[0].startswith("verify FAIL"):
            failures += 1
            bak = os.path.join(backup_dir, name + ".yaml")
            if os.path.isfile(bak):
                shutil.copy2(bak, config_path)
            print("FAIL %s: %s (backup restored)" % (label, problems[0]))
            continue
        print("OK %s: %s [%s]" % (label, paths, "; ".join(problems)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
