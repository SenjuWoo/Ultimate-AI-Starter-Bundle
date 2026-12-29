"""Keep skill listings small without taking a skill away.

Every installed skill puts its name and description in front of every request.
Claude Code caps that listing at a share of the context window and drops what
does not fit, so 180 skills cost tokens on every turn and, on a smaller window,
hide skills outright. Most of that weight is domain families that only matter
for one kind of work: 24 Roblox specialists behind one router, Unity's 35
skills, the 10-step Replica pack.

`BUNDLED-TOOLS/SKILL-SCOPE.json` names those families. This tool applies it:

- Claude: `skillOverrides` set to `name-only` for family members, except the
  entry points the policy keeps described. The skill stays installed and
  callable; only its description leaves the listing. A family with `"host": true`
  names skills that ship inside Claude itself.
- Codex: nothing is disabled (a disabled skill cannot be called there); an older
  release's entries are taken out again.
- Hermes: each named profile disables the families that are not its own
  (`skills.disabled`, through Hermes' own config API). The default profile is
  the generalist and is not changed.

Names matching the policy's `protected` pattern are never touched. A value the
user set is never overwritten, and only entries this tool recorded in its
receipt are ever removed.

    python TOOLS/skill_scope.py              report
    python TOOLS/skill_scope.py --json
    python TOOLS/skill_scope.py --measure    also ask Claude Code what its whole listing costs (no model turn)
    python TOOLS/skill_scope.py --fix        apply (Hermes waits while its gateway runs)
    python TOOLS/skill_scope.py --fix --hermes-live
    python TOOLS/skill_scope.py --undo       remove what this tool added and stay off
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PACK_ROOT = os.path.dirname(HERE)
POLICY = os.path.join(PACK_ROOT, "BUNDLED-TOOLS", "SKILL-SCOPE.json")
PACKS = os.path.join(PACK_ROOT, "BUNDLED-TOOLS", "PACKS.json")
CANONICAL = os.path.join(PACK_ROOT, "_CANONICAL-SKILLS")
NAME_ONLY = "name-only"

HERMES_SCRIPT = r'''
import json, os
from hermes_cli.config import load_config
from hermes_cli.skills_config import get_disabled_skills, save_disabled_skills
cfg = load_config()
before = sorted(get_disabled_skills(cfg))
wanted = os.environ.get("UABS_SKILL_SCOPE_SET")
if wanted is not None:
    save_disabled_skills(cfg, set(json.loads(wanted)))
print(json.dumps(before))
'''


# ------------------------------------------------------------------ paths ---
def state_root():
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(local, "Ultimate-AI-Starter-Bundle")


def receipt_path():
    return os.path.join(state_root(), "skill-scope.json")


def claude_home():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def codex_home():
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def codex_skills_roots():
    return [
        os.path.join(os.path.expanduser("~"), ".agents", "skills"),
        os.path.join(codex_home(), "skills"),
    ]


def hermes_root():
    """The Hermes home, never a profile: Hermes desktop exports HERMES_HOME as the active profile."""
    explicit = os.environ.get("HERMES_HOME")
    local = os.environ.get("LOCALAPPDATA")
    path = explicit or (os.path.join(local, "hermes") if local else os.path.join(os.path.expanduser("~"), ".hermes"))
    path = os.path.normpath(path)
    parent = os.path.dirname(path)
    if os.path.basename(parent).lower() == "profiles":
        path = os.path.dirname(parent)
    return path


def hermes_exe(root):
    for candidate in (os.path.join(root, "bin", "hermes.exe"), os.path.join(root, "bin", "hermes"),
                      os.path.join(root, "hermes-agent", "venv", "Scripts", "hermes.exe")):
        if os.path.isfile(candidate):
            return candidate
    return None


# ----------------------------------------------------------------- policy ---
def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


class UnreadableSettings(Exception):
    """An existing settings file that does not parse; it must never be rewritten."""


def load_settings(path):
    """settings.json as a value, {} when absent; raise when it exists but cannot be parsed."""
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        raise UnreadableSettings("%s could not be read or parsed (%s); left unchanged" % (path, exc)) from exc


def forge_pack_skills():
    """The Skyrim pack's skills as the installed Forge declares them, or None.

    Skyrim Forge owns the list (integrations/skyrim-pack/PACK.json: `skills` plus
    `housecarl.skills.names`, which its installer takes from the houseCARL
    release). No Forge, or an unreadable file, means the PACKS.json fallback.
    """
    root = os.environ.get("SKYRIM_FORGE_ROOT", "").strip()
    if not root:
        return None
    try:
        with open(os.path.join(root, "integrations", "skyrim-pack", "PACK.json"), encoding="utf-8-sig") as handle:
            doc = json.load(handle)
        housecarl = ((doc.get("housecarl") or {}).get("skills") or {}).get("names") or []
        names = [name for name in list(doc.get("skills") or []) + list(housecarl) if isinstance(name, str) and name]
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    return names or None


def load_policy(path=POLICY, packs=PACKS):
    policy = load_json(path)
    if not isinstance(policy, dict) or policy.get("schema") != 1:
        raise SystemExit("skill scope policy missing or unreadable: %s" % path)
    pack_doc = load_json(packs, {}) or {}
    for family in policy["families"].values():
        pack = family.get("names_from_pack")
        if pack:
            entry = (pack_doc.get("packs") or {}).get(pack) or {}
            names = (forge_pack_skills() if entry.get("owner") == "skyrim-forge" else None) \
                or entry.get("skills") or []
            family["names"] = sorted(set(family.get("names", [])) | set(names))
    return policy


def members(policy, family_id, installed):
    """Installed skills that belong to a family, without protected names."""
    family = policy["families"][family_id]
    protected = re.compile(policy.get("protected") or r"(?!x)x")
    names = set(family.get("names", []))
    if family.get("host"):   # shipped inside the app: there is no folder to find
        return {name for name in names if not protected.search(name)}
    prefixes = tuple(family.get("prefixes", []))
    return {name for name in installed
            if (name in names or (prefixes and name.startswith(prefixes))) and not protected.search(name)}


def policy_gaps(policy, installed, canonical):
    """(names a family lists that are gone, installed skills nobody placed).

    An owner that renames its skills leaves both behind: the old names match
    nothing and the new ones are described in every request.
    """
    gone, placed = [], set()
    for family_id, family in policy["families"].items():
        found = members(policy, family_id, installed)
        placed |= found | set(family.get("keep_described", []))
        names = set(family.get("names", []))
        if family.get("host") or family.get("optional") or family.get("names_from_pack") or len(found & names) * 2 < len(names):
            continue   # not installed here, installed one by one, or listed by its owner
        gone += ["%s (%s)" % (name, family_id) for name in names - set(installed)]
    protected = re.compile(policy.get("protected") or r"(?!x)x")
    return sorted(gone), sorted(name for name in set(installed) - placed - set(canonical) if not protected.search(name))


def claude_listing():
    """Claude Code's own figure for its skill listing (`/context all`, no model turn), or None."""
    exe = shutil.which("claude")
    if not exe:
        return None
    try:
        run = subprocess.run([exe, "-p", "/context all", "--no-session-persistence", "--output-format", "json"],
                             stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                             timeout=60, cwd=os.path.expanduser("~"))
        text = json.loads(run.stdout)["result"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None
    row = re.search(r"(?m)^\| Skills \| ([\d.]+k?) \|", text)
    return row.group(1) if row else None


def installed_skills(folder):
    try:
        return {name for name in os.listdir(folder) if os.path.isfile(os.path.join(folder, name, "SKILL.md"))}
    except OSError:
        return set()


def description_chars(folder, name):
    try:
        with open(os.path.join(folder, name, "SKILL.md"), encoding="utf-8", errors="replace") as handle:
            text = handle.read(20000)
    except OSError:
        return 0
    match = re.search(r"^description:\s*(.*?)(?=^[\w-]+:|^---)", text, re.S | re.M)
    return len(re.sub(r"\s+", " ", match.group(1)).strip(" >|\"'")) if match else 0


# ------------------------------------------------------------- receipt io ---
def read_receipt():
    data = load_json(receipt_path(), {}) or {}
    data.setdefault("schema", 1)
    data.setdefault("claude", {})
    data.setdefault("codex", {})
    data.setdefault("hermes", {})
    return data


def write_json_atomic(path, data, backup=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if backup and os.path.isfile(path):
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")
        with open(path, "rb") as handle:
            original = handle.read()
        with open("%s.before-skill-scope-%s.bak" % (path, stamp), "wb") as handle:
            handle.write(original)
    temp = path + ".skill-scope.tmp"
    with open(temp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(temp, path)


# ----------------------------------------------------------------- claude ---
def claude_plan(policy, receipt, home=None):
    home = home or claude_home()
    folder = os.path.join(home, "skills")
    settings_path = os.path.join(home, "settings.json")
    installed = installed_skills(folder)
    try:
        settings = load_settings(settings_path)
    except UnreadableSettings as exc:
        return {"provider": "claude", "error": str(exc), "settings": settings_path}
    if not isinstance(settings, dict):
        return {"provider": "claude", "error": "settings.json is not a JSON object", "settings": settings_path}
    current = settings.get("skillOverrides") or {}
    managed = dict((receipt.get("claude") or {}).get("managed") or {})
    desired = {}
    for family_id in (policy.get("claude") or {}).get("name_only", []):
        keep = set(policy["families"][family_id].get("keep_described", []))
        for name in members(policy, family_id, installed) - keep:
            desired[name] = NAME_ONLY
    add, remove, user = {}, [], []
    for name, value in sorted(desired.items()):
        if name not in current:
            add[name] = value
        elif current[name] != value and managed.get(name) != current[name]:
            user.append(name)             # the user chose something else; leave it
    for name, value in managed.items():
        if name not in desired and current.get(name) == value:
            remove.append(name)
    gone, unplaced = policy_gaps(policy, installed, installed_skills(CANONICAL))
    all_chars = sum(description_chars(folder, name) for name in installed)
    hidden = sum(description_chars(folder, name) for name in desired if name not in user)
    return {"provider": "claude", "settings": settings_path, "skills": len(installed),
            "listing_chars": all_chars, "listing_chars_after": all_chars - hidden,
            "add": add, "remove": sorted(remove), "user_overrides": user,
            "names_not_installed": gone, "in_no_family": unplaced,
            "managed": sorted((set(managed) | set(add)) - set(remove))}


def claude_apply(plan, receipt, undo=False):
    settings_path = plan["settings"]
    settings = load_settings(settings_path)   # raises rather than overwrite a broken file
    if not isinstance(settings, dict):
        raise UnreadableSettings("%s is not a JSON object; left unchanged" % settings_path)
    overrides = dict(settings.get("skillOverrides") or {})
    managed = dict((receipt.get("claude") or {}).get("managed") or {})
    if undo:
        for name, value in list(managed.items()):
            if overrides.get(name) == value:
                overrides.pop(name)
        managed = {}
    else:
        for name in plan["remove"]:
            overrides.pop(name, None)
            managed.pop(name, None)
        for name, value in plan["add"].items():
            overrides[name] = value
            managed[name] = value
    if overrides:
        settings["skillOverrides"] = dict(sorted(overrides.items()))
    else:
        settings.pop("skillOverrides", None)
    write_json_atomic(settings_path, settings, backup=True)
    receipt["claude"] = {"settings": settings_path, "managed": managed}


# ------------------------------------------------------------------ codex ---
CODEX_BEGIN = "# UABS-SKILL-SCOPE-BEGIN"
CODEX_END = "# UABS-SKILL-SCOPE-END"
_CODEX_BLOCK_RE = re.compile(
    r"(?ms)(?:^|\r?\n)" + re.escape(CODEX_BEGIN) + r"\r?\n.*?" + re.escape(CODEX_END) + r"[ \t]*(?:\r?\n|$)"
)


def _strip_codex_scope_block(text):
    cleaned = _CODEX_BLOCK_RE.sub("\n", text)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip("\r\n")


def _codex_user_disabled_names(text):
    """Names configured via [[skills.config]] outside the bundle's own marker block."""
    outside = _strip_codex_scope_block(text)
    names = set()
    for m in re.finditer(r'(?ms)^\[\[skills\.config\]\][ \t]*\r?\n(.*?)(?=^\[|\Z)', outside):
        nm = re.search(r'(?m)^name[ \t]*=[ \t]*["\']([^"\']+)["\']', m.group(1))
        if nm:
            names.add(nm.group(1))
    return names


def codex_plan(policy, receipt, home=None, roots=None):
    c_home = home or codex_home()
    config_path = os.path.join(c_home, "config.toml")
    scan_roots = roots if roots is not None else codex_skills_roots()
    installed = set()
    for r in scan_roots:
        installed |= installed_skills(r)
    desired = set()
    for family_id in (policy.get("codex") or {}).get("disabled", []):
        if family_id not in policy.get("families", {}):
            continue
        keep = set(policy["families"][family_id].get("keep_described", []))
        desired |= members(policy, family_id, installed) - keep
    text = ""
    if os.path.isfile(config_path):
        try:
            with open(config_path, encoding="utf-8-sig") as handle:
                text = handle.read()
        except OSError as exc:
            return {"provider": "codex", "error": str(exc), "config": config_path}
    user_owned = _codex_user_disabled_names(text)
    managed = set((receipt.get("codex") or {}).get("managed") or [])
    target = sorted(desired - user_owned)
    add = sorted(set(target) - managed)
    remove = sorted(managed - set(target))
    return {
        "provider": "codex",
        "config": config_path,
        "skills": len(installed),
        "desired": target,
        "add": add,
        "remove": remove,
        "user_overrides": sorted(desired & user_owned),
        "managed": target,
    }


def codex_apply(plan, receipt, undo=False):
    config_path = plan["config"]
    text = ""
    crlf = True
    if os.path.isfile(config_path):
        with open(config_path, "rb") as handle:
            raw = handle.read()
        crlf = b"\r\n" in raw or b"\n" not in raw
        text = raw.decode("utf-8-sig", "replace")
    nl = "\r\n" if crlf else "\n"
    base = _strip_codex_scope_block(text.replace("\r\n", "\n"))
    if undo or not plan["desired"]:
        new_text = (base.replace("\n", nl) + nl) if base else ""
        managed = []
    else:
        lines = [CODEX_BEGIN]
        for name in plan["desired"]:
            esc = name.replace("\\", "\\\\").replace('"', '\\"')
            lines.append("[[skills.config]]")
            lines.append('name = "%s"' % esc)
            lines.append("enabled = false")
        lines.append(CODEX_END)
        block = "\n".join(lines)
        merged = (base + "\n\n" + block) if base else block
        new_text = merged.replace("\n", nl) + nl
        managed = list(plan["desired"])
    norm_before = text.replace("\r\n", nl)
    if new_text != norm_before and (os.path.isfile(config_path) or new_text):
        os.makedirs(os.path.dirname(config_path), exist_ok=True)
        if os.path.isfile(config_path):
            stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")
            with open(config_path, "rb") as handle:
                original = handle.read()
            with open("%s.before-skill-scope-%s.bak" % (config_path, stamp), "wb") as handle:
                handle.write(original)
        temp = config_path + ".skill-scope.tmp"
        with open(temp, "wb") as handle:
            handle.write(new_text.encode("utf-8"))
        os.replace(temp, config_path)
    receipt["codex"] = {"config": config_path, "managed": managed}


# ----------------------------------------------------------------- hermes ---
def hermes_runtime(exe):
    """The command Hermes itself uses for a script file (same bootstrap as the bundle's PowerShell)."""
    out = subprocess.run([exe, "--print-runtime-command", "--module", "runpy"], capture_output=True,
                         text=True, timeout=60)
    command = json.loads(out.stdout)
    call = "runpy.run_module('runpy', run_name='__main__', alter_sys=True)"
    if not isinstance(command, list) or len(command) < 2 or call not in command[-1]:
        raise RuntimeError("Hermes runtime bootstrap format changed; skill_scope.py needs review")
    command[-1] = command[-1].replace(call, "runpy.run_path(sys.argv.pop(1), run_name='__main__')")
    return command


def hermes_disabled(runtime, profile_home, wanted=None):
    import tempfile
    env = dict(os.environ, HERMES_HOME=profile_home)
    env.pop("UABS_SKILL_SCOPE_SET", None)
    if wanted is not None:
        env["UABS_SKILL_SCOPE_SET"] = json.dumps(sorted(wanted))
    fd, script = tempfile.mkstemp(prefix="uabs-skill-scope-", suffix=".py")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(HERMES_SCRIPT)
        out = subprocess.run(runtime + [script], capture_output=True, text=True, env=env, timeout=120)
    finally:
        os.remove(script)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout).strip()[-400:] or "Hermes config call failed")
    return set(json.loads(out.stdout.strip().splitlines()[-1]))


def gateway_running(exe):
    # The installer already asked `hermes gateway status` this run (~5-20 s per
    # call); "1" means running, "0" means confirmed not running. Anything else asks here.
    live = os.environ.get("UABS_HERMES_GATEWAY_LIVE")
    if live == "1":
        return True
    if live == "0":
        return False
    try:
        text = subprocess.run([exe, "gateway", "status"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(re.search(r"(?i)running", text)) and not re.search(r"(?i)not running", text)


def hermes_plan(policy, receipt, root=None, read_disabled=None):
    root = root or hermes_root()
    profiles_dir = os.path.join(root, "profiles")
    conf = policy.get("hermes") or {}
    families = conf.get("families", [])
    owned = conf.get("profiles") or {}
    rows = []
    try:
        # Dot folders (Hermes keeps removed profiles in `.deleted`) are not profiles.
        names = sorted(n for n in os.listdir(profiles_dir)
                       if not n.startswith(".") and os.path.isdir(os.path.join(profiles_dir, n)))
    except OSError:
        names = []
    # Each read starts Hermes' runtime (~2-3 s, more under load) and reads one
    # profile's config only, so the reads run side by side; results are still
    # consumed in profile order and a failed read raises at its own profile,
    # exactly as the one-at-a-time loop did. Writes stay sequential in main().
    prefetched = {}
    if read_disabled and len(names) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(8, len(names))) as pool:
            prefetched = {name: pool.submit(read_disabled, os.path.join(profiles_dir, name)) for name in names}
    for profile in names:
        home = os.path.join(profiles_dir, profile)
        installed = installed_skills(os.path.join(home, "skills"))
        mine = set(owned.get(profile, []))
        desired = set()
        for family_id in families:
            if family_id not in mine:
                desired |= members(policy, family_id, installed)
        managed = set((receipt.get("hermes") or {}).get(profile, []))
        row = {"profile": profile, "home": home, "skills": len(installed), "desired": sorted(desired),
               "managed": sorted(managed)}
        if read_disabled:
            current = prefetched[profile].result() if profile in prefetched else read_disabled(home)
            row["current"] = sorted(current)
            row["add"] = sorted(desired - current)
            row["remove"] = sorted((managed - desired) & current)
        else:
            row["add"], row["remove"] = sorted(desired), []
        rows.append(row)
    return {"provider": "hermes", "root": root, "profiles": rows}


# ------------------------------------------------------------------- main ---
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--fix", action="store_true")
    parser.add_argument("--undo", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--measure", action="store_true", help="ask Claude Code for the size of its whole skill listing")
    parser.add_argument("--hermes-live", action="store_true", help="change Hermes profiles while its gateway runs")
    parser.add_argument("--provider", default="all",
                        help="claude, codex, hermes, all, or comma-separated list")
    parser.add_argument("--force", action="store_true", help="apply even after --undo opted out")
    args = parser.parse_args(argv)
    prov_tokens = {t.strip().lower() for t in args.provider.split(",") if t.strip()}
    valid_provs = {"claude", "codex", "hermes", "all"}
    bad = prov_tokens - valid_provs
    if not prov_tokens or bad:
        parser.error("invalid --provider value: %s" % ", ".join(sorted(bad or {""})))

    policy = load_policy()
    receipt = read_receipt()
    receipt_before = json.dumps({k: v for k, v in receipt.items() if k != "updated"}, sort_keys=True)
    opted_out = bool(receipt.get("opted_out")) and not args.force
    report = {"policy": POLICY, "opted_out": opted_out, "providers": []}
    refused = False

    if ("claude" in prov_tokens or "all" in prov_tokens) and os.path.isdir(claude_home()):
        plan = claude_plan(policy, receipt)
        report["providers"].append(plan)
        if "error" in plan and (args.fix or args.undo):
            refused = True
            print("claude: refusing to change settings: %s" % plan["error"], file=sys.stderr)
        if "error" not in plan:
            if args.measure:
                plan["whole_listing_tokens"] = claude_listing()
            if args.undo:
                claude_apply(plan, receipt, undo=True)
                plan["applied"] = "undone"
            elif args.fix and not opted_out and (plan["add"] or plan["remove"]):
                claude_apply(plan, receipt)
                plan["applied"] = "yes"

    if ("codex" in prov_tokens or "all" in prov_tokens) and os.path.isdir(codex_home()):
        plan = codex_plan(policy, receipt)
        report["providers"].append(plan)
        if "error" in plan and (args.fix or args.undo):
            refused = True
            print("codex: refusing to change config: %s" % plan["error"], file=sys.stderr)
        if "error" not in plan:
            if args.undo:
                codex_apply(plan, receipt, undo=True)
                plan["applied"] = "undone"
            elif args.fix and not opted_out and (plan["add"] or plan["remove"] or (
                not (receipt.get("codex") or {}).get("managed") and plan["desired"]
            )):
                codex_apply(plan, receipt)
                plan["applied"] = "yes"

    root = hermes_root()
    exe = hermes_exe(root) if ("hermes" in prov_tokens or "all" in prov_tokens) else None
    if exe and os.path.isdir(os.path.join(root, "profiles")):
        runtime = None
        reader = None
        try:
            runtime = hermes_runtime(exe)
            reader = lambda home: hermes_disabled(runtime, home)  # noqa: E731
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            report["hermes_error"] = str(exc)
        plan = hermes_plan(policy, receipt, root, reader)
        report["providers"].append(plan)
        wants_change = args.undo or (args.fix and not opted_out)
        pending = any(row["add"] or row["remove"] or (args.undo and row["managed"]) for row in plan["profiles"])
        if runtime and wants_change and not pending:
            plan["applied"] = "nothing to change"
        elif runtime and wants_change:
            if gateway_running(exe) and not args.hermes_live:
                plan["applied"] = "deferred: the Hermes gateway is running (rerun with --hermes-live, or after it stops)"
            else:
                for row in plan["profiles"]:
                    current = set(row.get("current", []))
                    managed = set(row["managed"])
                    if args.undo:
                        wanted = current - managed
                        kept = set()
                    else:
                        wanted = (current - set(row["remove"])) | set(row["add"])
                        kept = (managed - set(row["remove"])) | set(row["add"])
                    if wanted != current:
                        hermes_disabled(runtime, row["home"], wanted)
                    receipt["hermes"][row["profile"]] = sorted(kept)
                    # Record each profile as soon as it changes, so a later failure
                    # still leaves --undo a receipt for the profiles already touched.
                    write_json_atomic(receipt_path(), receipt)
                plan["applied"] = "undone" if args.undo else "yes"

    if args.undo:
        receipt["opted_out"] = True
    elif args.fix and args.force:
        receipt.pop("opted_out", None)
    # Compare before write: a run that changed nothing leaves the receipt (and
    # its "updated" stamp) as it was, so a no-op install writes nothing here.
    receipt_after = json.dumps({k: v for k, v in receipt.items() if k != "updated"}, sort_keys=True)
    if (args.fix or args.undo) and (receipt_after != receipt_before or not os.path.isfile(receipt_path())):
        receipt["updated"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        write_json_atomic(receipt_path(), receipt)

    if args.json:
        print(json.dumps(report, indent=2))
        return 1 if refused else 0
    if opted_out:
        print("skill scope: turned off with --undo; --fix --force turns it back on")
    for plan in report["providers"]:
        if plan["provider"] == "claude":
            if "error" in plan:
                print("claude: %s (%s)" % (plan["error"], plan["settings"]))
                continue
            print("claude: %d skills in the skills folder, ~%d description chars -> ~%d with name-only families; add %d, remove %d%s" % (
                plan["skills"], plan["listing_chars"], plan["listing_chars_after"], len(plan["add"]),
                len(plan["remove"]), (", applied" if plan.get("applied") else "")))
            if "whole_listing_tokens" in plan:
                print("  whole listing with app, claude.ai and plugin skills, measured by Claude Code: "
                      + (("%s tokens" % plan["whole_listing_tokens"]) if plan["whole_listing_tokens"] else "no answer"))
            if plan["names_not_installed"]:
                print("  named in SKILL-SCOPE.json but gone (renamed by their owner?): " + ", ".join(plan["names_not_installed"]))
            if plan["in_no_family"]:
                print("  installed, not from this pack and in no family, so described in every request: "
                      + ", ".join(plan["in_no_family"]))
            if plan["user_overrides"]:
                print("  left as you set them: " + ", ".join(plan["user_overrides"]))
        elif plan["provider"] == "codex":
            if "error" in plan:
                print("codex: %s (%s)" % (plan["error"], plan["config"]))
                continue
            print("codex: %d skills; disable %d dormant domain skill(s)%s" % (
                plan["skills"], len(plan["desired"]), (", applied" if plan.get("applied") else "")))
            if plan["user_overrides"]:
                print("  left as you set them: " + ", ".join(plan["user_overrides"]))
        else:
            for row in plan["profiles"]:
                if row["add"] or row["remove"] or row["managed"]:
                    print("hermes %-12s %3d skills; disable +%d, re-enable %d, managed %d" % (
                        row["profile"], row["skills"], len(row["add"]), len(row["remove"]), len(row["managed"])))
            if plan.get("applied"):
                print("hermes: " + plan["applied"])
    if report.get("hermes_error"):
        print("hermes: not read (%s)" % report["hermes_error"])
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
