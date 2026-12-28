"""Converge Hermes model routing on every profile (pack fingerprint migration).

usage: python set_hermes_routing.py --home <hermes-root> [--check]

Routing (owner pick, 2026-12-27; supersedes the 2026-12-14 free-utility split;
see docs/HERMES-MODELS.md):
  main model     deepseek/deepseek-v4.1-flash-1214   (quality core, native vision)
  every other role follows the profile's main model:
    - auxiliary.* slots: provider auto + empty model (Hermes inherits the main
      model through its runtime; no side model pins)
    - delegation.*: backend default + empty model/provider (subagents inherit
      the main model); pack model_map routes are rewritten to the main model
      and the backend is switched to default
    - moa.* aggregator/reference slots and presets: the profile's main
      provider/model; MoA ships disabled by default
  agent.max_turns + delegation.max_iterations = null (unlimited: Hermes setup
      writes 150 and older pack templates wrote 50; both amputate long work)
  model.aliases.muse               openrouter/deepseek/deepseek-v4.1-flash-1214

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
FREE_MODEL = "openrouter/free"
MUSE_ALIAS_MODEL = "openrouter/deepseek/deepseek-v4.1-flash-1214"
PROVIDER = "openrouter"

MAIN_FINGERPRINT = {"meta/muse-ember-1.1:free", "openrouter/auto"}
EXECUTE_FINGERPRINT = {"openrouter/auto", "meta/muse-ember-1.1:free", "openrouter/free"}
RESEARCH_FINGERPRINT = {
    "deepseek/deepseek-v4.1-flash-1017",
    "deepseek/deepseek-v4.1-flash-1214",
    "openrouter/auto",
    "nvidia/nemotron-3.5-lightning:free",
}
AGGREGATOR_FINGERPRINT = {
    "deepseek/deepseek-v4.1-flash-1017",
    "deepseek/deepseek-v4.1-flash-1214",
    "particle-ai/particle-1",
    "particle-ai/particle-1:free",
    "openrouter/free",
    "openrouter/auto",
    "meta/muse-ember-1.1:free",
    "thinkingmachines/inkling-2-small:free",
}
RETIRED_FREE_REFS = {
    "meta/muse-ember-1.1:free",
    "thinkingmachines/inkling-2-small:free",
    "baidu/ernie-5.5-flash-preview:free",
    "inclusionai/ling-3.2-flash:free",
    "particle-ai/particle-1",
    "particle-ai/particle-1:free",
    "recursive/flint-v1.0:free",
}
# Every model id the pack has ever shipped in a side slot. A profile carrying
# one of these is converged to the main model; any other id is an owner choice.
PACK_SIDE_MODELS = {
    MAIN_MODEL,
    FREE_MODEL,
    "openrouter/auto",
    "deepseek/deepseek-v4.1-flash-1017",
    "particle-ai/particle-1",
    "particle-ai/particle-1:free",
    "meta/muse-ember-1.1:free",
    "meta/muse-spark-1.2-contributor",
    "meta/muse-spark-1.3",
    "thinkingmachines/inkling-2-small:free",
    "baidu/ernie-5.5-flash-preview:free",
    "inclusionai/ling-3.2-flash:free",
    "nvidia/nemotron-3.5-lightning:free",
    "recursive/flint-v1.0:free",
    "inclusionai/ling-3.0-flash-vl:free",
    "openrouter/inclusionai/ling-3.0-flash-vl:free",
}
RETIRED_MUSE_ALIASES = {"meta/muse-spark-1.2-contributor", "meta/muse-spark-1.3"}
LING_RETIRED = {
    "inclusionai/ling-3.0-flash-vl:free",
    "openrouter/inclusionai/ling-3.0-flash-vl:free",
}
LOCAL_PROVIDERS = {"lmstudio", "ollama", "local", "llamacpp", "llama.cpp"}
# Finite turn caps that came from Hermes setup (150, hermes_cli/setup.py
# _apply_default_agent_settings) or from the old pack template (50 for child
# iterations) and the setup-era temporary numbers owners typed to get past
# those cutoffs (1000). Any other number is an owner choice and stays.
# Unlimited is YAML null (Hermes resolve_turn_limit: null/none = no limit).
CAP_FINGERPRINT = {50, 150, 1000}


def _norm(value):
    if not isinstance(value, str):
        return ""
    v = value.strip()
    if v.lower().startswith("openrouter/"):
        v = v[len("openrouter/"):]
    return v


def _in(value, options):
    return _norm(value) in {_norm(o) for o in options}


def _cap_number(value):
    """Parse a turn-cap config value to int; None when unset/unlimited/invalid."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        n = int(value)
    else:
        s = str(value).strip().lower()
        if s in ("", "none", "null", "unlimited", "infinite", "infinity", "inf", "-1", "0"):
            return None
        try:
            n = int(float(s))
        except ValueError:
            return None
    return n if n > 0 else None


def _is_pack_model(value):
    """True when the model id is one this pack has shipped in a side slot."""
    return isinstance(value, str) and _in(value, PACK_SIDE_MODELS)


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

    # The profile's main target: every side slot converges to this provider/model.
    target_provider = str(model.get("provider") or "").strip()
    if not target_provider or target_provider == "auto":
        target_provider = PROVIDER
    target_model = default.strip() if isinstance(default, str) and default.strip() else MAIN_MODEL

    # Main model: pack default (free / routed auto / unset) -> pinned 1214.
    if default is None or default == "" or _in(default, MAIN_FINGERPRINT):
        target_model = MAIN_MODEL
        target_provider = PROVIDER
        if _norm(default) != _norm(MAIN_MODEL):
            add("model.default", MAIN_MODEL)
            if provider in ("auto", ""):
                add("model.provider", PROVIDER)

    # Retired pack alias: update model.aliases.muse only when it carries the removed ID.
    aliases = model.get("aliases") if isinstance(model.get("aliases"), dict) else {}
    if _in(aliases.get("muse"), RETIRED_MUSE_ALIASES):
        add("model.aliases.muse", MUSE_ALIAS_MODEL)

    delegation = raw.get("delegation") if isinstance(raw.get("delegation"), dict) else {}
    # Subagent fallback: pack free/auto/empty values inherit the main model
    # (empty model + provider in Hermes means inherit parent).
    dmodel = delegation.get("model")
    dprov = delegation.get("provider")
    if dmodel in (None, "", "auto") or _is_pack_model(dmodel):
        if dmodel not in (None, ""):
            add("delegation.model", "")
        if dprov not in (None, ""):
            add("delegation.provider", "")

    # Turn caps: Hermes setup writes max_turns 150 and the old pack template
    # wrote max_iterations 50; both amputate long work. Fingerprint-era finite
    # caps converge to null (unlimited); any other number stays as the owner set it.
    agent_raw = raw.get("agent")
    if isinstance(agent_raw, dict) and _cap_number(agent_raw.get("max_turns")) in CAP_FINGERPRINT:
        add("agent.max_turns", None)
    if isinstance(delegation, dict) and _cap_number(delegation.get("max_iterations")) in CAP_FINGERPRINT:
        add("delegation.max_iterations", None)

    # Pack delegation routes: both routes become the main model, and the
    # built-in default backend inherits it. Owner-written routes stay untouched.
    backends = delegation.get("backends") if isinstance(delegation.get("backends"), dict) else {}
    mmap = backends.get("model_map") if isinstance(backends.get("model_map"), dict) else {}
    options = mmap.get("options") if isinstance(mmap.get("options"), list) else []
    if options:
        pack_map = all(
            isinstance(opt, dict)
            and (opt.get("model") in (None, "", "auto") or _is_pack_model(opt.get("model")))
            for opt in options
        )
        if pack_map:
            if delegation.get("backend") == "model_map":
                add("delegation.backend", "default")
            for i, opt in enumerate(options):
                base = "delegation.backends.model_map.options.%d" % i
                if opt.get("model") != target_model:
                    add(base + ".model", target_model)
                if opt.get("provider") != target_provider:
                    add(base + ".provider", target_provider)

    # Every auxiliary task follows the main model through Hermes' provider:
    # auto + empty model. Only pack-pinned/free values are migrated.
    aux = raw.get("auxiliary") if isinstance(raw.get("auxiliary"), dict) else {}
    for key, block in aux.items():
        if not isinstance(block, dict) or ("model" not in block and "provider" not in block):
            continue
        prov = block.get("provider")
        mdl = block.get("model")
        if prov in (None, "", "auto") and mdl in (None, ""):
            continue
        if _is_pack_model(mdl) or (prov == PROVIDER and mdl in (None, "")):
            if prov != "auto":
                add("auxiliary.%s.provider" % key, "auto")
            if mdl != "":
                add("auxiliary.%s.model" % key, "")

    moa = raw.get("moa") if isinstance(raw.get("moa"), dict) else {}

    def fix_slot(path, holder, key):
        slot = holder.get(key) if isinstance(holder, dict) else None
        if not isinstance(slot, dict) or not _is_pack_model(slot.get("model")):
            return False
        if slot.get("model") != target_model:
            add(path + ".model", target_model)
        if slot.get("provider") != target_provider:
            add(path + ".provider", target_provider)
        return True

    def fix_refs(path, holder):
        refs = holder.get("reference_models") if isinstance(holder, dict) else None
        if not isinstance(refs, list):
            return False
        touched = False
        for idx, ref in enumerate(refs):
            if not isinstance(ref, dict) or not _is_pack_model(ref.get("model")):
                continue
            touched = True
            if ref.get("model") != target_model:
                add("%s.reference_models.%d.model" % (path, idx), target_model)
            if ref.get("provider") != target_provider:
                add("%s.reference_models.%d.provider" % (path, idx), target_provider)
        return touched

    any_pack = fix_slot("moa.aggregator", moa, "aggregator")
    any_pack = fix_refs("moa", moa) or any_pack
    presets = moa.get("presets") if isinstance(moa.get("presets"), dict) else {}
    for pname, preset in presets.items():
        if not isinstance(preset, dict):
            continue
        touched = fix_slot("moa.presets.%s.aggregator" % pname, preset, "aggregator")
        touched = fix_refs("moa.presets.%s" % pname, preset) or touched
        if touched and preset.get("enabled") is True:
            add("moa.presets.%s.enabled" % pname, False)
        any_pack = any_pack or touched
    if any_pack and moa.get("enabled") is True:
        add("moa.enabled", False)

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
            if exp is None and path in ("agent.max_turns", "delegation.max_iterations"):
                ok = _cap_number(got) is None
            elif isinstance(exp, bool) or exp is None or isinstance(exp, (int, float)):
                ok = got == exp
            else:
                ok = _norm(got) == _norm(exp)
            if not ok:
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
    profiles = _profiles(home)

    def run_profile_worker(profile_dir, check):
        env = dict(os.environ)
        env["HERMES_HOME"] = profile_dir
        env["PYTHONUTF8"] = "1"
        cmd = runtime_prefix + [script, "--worker", "--profile-dir", profile_dir]
        if check:
            cmd.append("--check")
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=env)
        if r.returncode != 0:
            raise RuntimeError("worker exit %d: %s" % (r.returncode, (r.stderr or "")[-400:]))
        lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip().startswith("{")]
        if not lines:
            raise RuntimeError("worker returned no JSON")
        return json.loads(lines[-1])

    # Every worker starts Hermes' runtime (~2-3 s each, more under load) and a
    # converged profile only needs the read-only plan. Plan all profiles side by
    # side first; a profile whose plan has changes (or whose plan read failed)
    # then runs its own writing worker below, one profile at a time, exactly as
    # before. plan_changes() is a pure function of the profile's config.yaml,
    # and nothing writes that file between the two reads.
    planned = {}
    if len(profiles) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(8, len(profiles))) as pool:
            futures = {name: pool.submit(run_profile_worker, profile_dir, True) for name, profile_dir in profiles}
        for name, future in futures.items():
            # A failed plan read is left out: the profile's own pass below
            # repeats the read and reports it.
            try:
                planned[name] = future.result()
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                planned.pop(name, None)
    for name, profile_dir in profiles:
        config_path = os.path.join(profile_dir, "config.yaml")
        label = name
        try:
            result = planned.get(name)
            if result is None or (not args.check and result.get("changes")):
                # Back up only a profile its writing worker may change: a
                # converged install used to copy every profile's config into a
                # new backups\routing-<stamp> folder on every run.
                if not args.check:
                    os.makedirs(backup_dir, exist_ok=True)
                    shutil.copy2(config_path, os.path.join(backup_dir, name + ".yaml"))
                result = run_profile_worker(profile_dir, args.check)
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
