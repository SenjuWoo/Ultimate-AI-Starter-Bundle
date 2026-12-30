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
- Grok: family members go into `[skills] disabled` of its config.toml.
- Kimi: the same as `[[skills.config]]` rules (Kimi 2.10.1 or newer reads them),
  plus the shared copies of skills that an enabled Kimi plugin already brings.
  Grok and Kimi send their whole list uncut, so disabling is the only saving
  there; a disabled skill cannot be called either, so the entry points stay on.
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
try:
    import tomllib
except ImportError:  # Python 3.10 and older: Claude, Codex and Hermes still work, Grok and Kimi are skipped
    tomllib = None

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


def grok_home():
    return os.environ.get("GROK_HOME") or os.path.join(os.path.expanduser("~"), ".grok")


def kimi_home():
    return os.environ.get("KIMI_CODE_HOME") or os.path.join(os.path.expanduser("~"), ".kimi-code")


def shared_skills():
    return os.path.join(os.path.expanduser("~"), ".agents", "skills")


def codex_skills_roots():
    return [
        shared_skills(),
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


def scoped_out(policy, provider, installed):
    """Members of the families this provider disables, without the entry points."""
    found = set()
    for family_id in (policy.get(provider) or {}).get("disabled", []):
        if family_id in policy["families"]:
            found |= members(policy, family_id, installed) - set(policy["families"][family_id].get("keep_described", []))
    return found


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
    data.setdefault("grok", {})
    data.setdefault("kimi", {})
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


def write_bytes_atomic(path, data):
    """Replace a file in one step, with a backup of what was there."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")
        shutil.copyfile(path, "%s.before-skill-scope-%s.bak" % (path, stamp))
    temp = path + ".skill-scope.tmp"
    with open(temp, "wb") as handle:
        handle.write(data)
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
    desired = scoped_out(policy, "codex", installed)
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
        write_bytes_atomic(config_path, new_text.encode("utf-8"))
    receipt["codex"] = {"config": config_path, "managed": managed}


# ------------------------------------------------------------- grok, kimi ---
# Both keep one config.toml that they and other tools write too, so every byte
# outside this tool's own block stays, and a result that would change any other
# setting is refused.
_SCOPE_BLOCK = re.compile(
    r"(?s)(?:\A|\r?\n)" + re.escape(CODEX_BEGIN) + r"\r?\n(.*?)" + re.escape(CODEX_END) + r"[ \t]*(?:\r?\n|\Z)"
)
_GROK_TABLE = re.compile(r"(?m)^\ufeff?[ \t]*\[[ \t]*skills[ \t]*\][ \t]*(?:#[^\r\n]*)?(?=\r?\n|\Z)")
_GROK_KEY = re.compile(r"(?m)^[ \t]*disabled[ \t]*=[ \t]*\[")
_GROK_ADDED = {"key": re.compile(r"\r?\ndisabled = \[\Z"), "table": re.compile(r"(?:\r?\n)?\[skills\]\r?\ndisabled = \[\Z")}
_GROK_AFTER = r"(?:\s|#[^\n]*(?:\n|\Z))*(?:\[|\Z)"  # blank and comment lines, then a table or the end
_TOML_HEADER = re.compile(r"(?m)^[ \t]*\[")
_TOML_TOKEN = re.compile(r'"(?:\\.|[^"\\\r\n])*"|\'[^\'\r\n]*\'|#[^\r\n]*|\]')
KIMI_RULES_SINCE = (2, 10, 1)


def parse_toml(text, path):
    try:
        return tomllib.loads(text.removeprefix("\ufeff"))
    except ValueError as exc:
        raise UnreadableSettings("%s is not valid TOML (%s); left unchanged" % (path, exc)) from exc


def read_toml(path):
    """(text, document) of a TOML file; empty when absent, raises when it cannot be read."""
    if not os.path.isfile(path):
        return "", {}
    try:
        with open(path, "rb") as handle:
            text = handle.read().decode("utf-8")
    except (OSError, ValueError) as exc:
        raise UnreadableSettings("%s could not be read (%s); left unchanged" % (path, exc)) from exc
    return text, parse_toml(text, path)


def skills_list(doc, key, kind, path):
    """The list at `[skills] key`, or a refusal when it holds something else."""
    table = doc.get("skills", {})
    values = table.get(key, []) if isinstance(table, dict) else None
    if not isinstance(values, list) or not all(isinstance(value, kind) for value in values):
        raise UnreadableSettings("%s: [skills] %s is not a list this tool knows; left unchanged" % (path, key))
    return values


def _cut(text, start, end):
    """Text without a span, on separate lines even when the span held the only line break."""
    left, right = text[:start], text[end:]
    joined = not left or not right or left.endswith("\n") or right.startswith(("\r", "\n"))
    return left + ("" if joined else "\n") + right


def _grok_array(text):
    """Span between the brackets of `disabled` in [skills], or None."""
    table = _GROK_TABLE.search(text)
    if not table:
        return None
    following = _TOML_HEADER.search(text, table.end())
    key = _GROK_KEY.search(text, table.end(), following.start() if following else len(text))
    if not key:
        return None
    for token in _TOML_TOKEN.finditer(text, key.end()):
        if token.group() == "]":
            return key.end(), token.start()
    return None


def _grok_without(text, managed, path):
    """Text without this tool's names. Grok drops comments when it saves, so without markers the receipt decides."""
    span = _grok_array(text)
    if not span:
        return text
    body = text[span[0]:span[1]]
    block = _SCOPE_BLOCK.search(body)
    if block:
        names = parse_toml("names = [\n%s]" % block.group(1), path)["names"]
        theirs = [name for name in names if managed and name not in managed]
        body = body[:block.start()] + "".join(json.dumps(name) + ", " for name in theirs) + body[block.end():]
    elif managed:
        for name in managed:
            body = re.sub(r"\s*" + re.escape(json.dumps(name)) + r"[ \t]*,?", "", body, count=1)
        body = body if body.strip() else ""
    return text[:span[0]] + body + text[span[1]:]


def grok_text(text, managed, target, added, nl, path):
    """(new text, "table" or "key" when this tool had to add it): `disabled` with the user's names plus `target`."""
    text = _grok_without(text, managed, path)
    span = _grok_array(text)
    if not target:
        if added and span and not text[span[0]:span[1]].strip():
            head = _GROK_ADDED[added].search(text[:span[0]])
            tail = re.match(r"\][ \t]*(?:\r?\n|\Z)" if added == "table" else r"\]", text[span[1]:])
            end = span[1] + tail.end() if tail else 0
            # A key saved under our [skills] line must not slide into the table above it.
            if head and tail and (added == "key" or re.match(_GROK_AFTER, text[end:])):
                text = _cut(text, head.start(), end)
        return text, ""
    if not span:
        table = _GROK_TABLE.search(text)
        at = table.end() if table else len(text)
        lines = nl + "disabled = []" if table else (nl if text else "") + "[skills]" + nl + "disabled = []" + nl
        text = text[:at] + lines + text[at:]
        added = "key" if table else "table"
        span = _grok_array(text)
    lines = [CODEX_BEGIN] + ["    %s," % json.dumps(name) for name in target] + [CODEX_END]
    return text[:span[0]] + nl + nl.join(lines) + nl + text[span[0]:], added


def kimi_rule(key):
    return {"path" if "/" in key else "name": key, "enabled": False}


def kimi_key(rule):
    return rule.get("name", rule.get("path"))


def kimi_skill(rule):
    """The skill a rule is about, whether it gives its name, its plugin copy or its file."""
    if "path" in rule:
        return os.path.basename(os.path.dirname(str(rule["path"]).replace("\\", "/"))).lower()
    return str(rule.get("name", "")).rsplit(":", 1)[-1].lower()


def _kimi_split(text, managed, path):
    """(our block or None, our rules in it, rules in it the user changed, the user's rules outside it)."""
    block = _SCOPE_BLOCK.search(text)
    rest = _cut(text, *block.span()) if block else text
    ours, changed = [], []
    if block:
        inside = parse_toml(block.group(1), path)
        rules = skills_list(inside, "config", dict, path)
        if set(inside) - {"skills"} or set(inside.get("skills", {})) - {"config"}:
            raise UnreadableSettings("%s holds other settings between the UABS-SKILL-SCOPE markers; move them out" % path)
        for rule in rules:
            mine = rule.get("enabled") is False and (not managed or kimi_key(rule) in managed)
            (ours if mine else changed).append(rule)
    return block, ours, changed, skills_list(parse_toml(rest, path), "config", dict, path)


def kimi_text(text, managed, target, nl, path):
    """The file with this tool's rules in one block: where it was, or at the end. Kimi itself keeps comments."""
    block, _, changed, _ = _kimi_split(text, managed, path)
    body = []
    for rule in changed:
        body += _kimi_lines(rule)
    if target:
        body.append(CODEX_BEGIN)
        for key in target:
            body += _kimi_lines(kimi_rule(key))
        body.append(CODEX_END)
    start, end = block.span() if block else (len(text), len(text))
    if not body:
        return _cut(text, start, end)
    return text[:start] + (nl if start else "") + nl.join(body) + nl + text[end:]


def _kimi_lines(rule):
    return ["[[skills.config]]"] + ["%s = %s" % (key, json.dumps(value, ensure_ascii=False)) for key, value in rule.items()]


def kimi_plugin_skills(home, plugin_id):
    """Skills of a Kimi plugin that is switched on; nothing when it is off, absent or unreadable."""
    listed = load_json(os.path.join(home, "plugins", "installed.json"), {})
    for plugin in (listed.get("plugins") if isinstance(listed, dict) else None) or []:
        if isinstance(plugin, dict) and plugin.get("id") == plugin_id and plugin.get("enabled") is True and plugin.get("root"):
            return installed_skills(os.path.join(str(plugin["root"]), "skills"))
    return set()


def kimi_too_old(home):
    """The installed Kimi's version when it predates `[[skills.config]]`, else None."""
    exe = next((p for p in (os.path.join(home, "bin", n) for n in ("kimi.exe", "kimi")) if os.path.isfile(p)), None)
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", out)
    return found.group(0) if found and tuple(map(int, found.groups())) < KIMI_RULES_SINCE else None


def toml_plan(provider, policy, receipt, force=False):
    home = grok_home() if provider == "grok" else kimi_home()
    path = os.path.join(home, "config.toml")
    text, doc = read_toml(path)
    known = receipt.get(provider) or {}
    managed = set(known.get("managed") or [])
    roots = [os.path.join(home, "skills"), shared_skills()]
    if provider == "grok" and doc.get("compat", {}).get("claude", {}).get("skills") is not False:
        roots.append(os.path.join(claude_home(), "skills"))   # Grok reads Claude's folder unless told not to
    folders = {name: root for root in reversed(roots) for name in installed_skills(root)}
    desired = {name: name for name in scoped_out(policy, provider, folders)}   # rule -> skill
    plan = {}
    if provider == "grok":
        present = set(skills_list(doc, "disabled", str, path))
        user = set(skills_list(parse_toml(_grok_without(text, managed, path), path), "disabled", str, path))
        ours = present - user
        # Switching a skill on in Grok takes its name out of the list: that is the user's choice.
        released = set() if force else set(known.get("released") or [])
        if not force and "disabled" in doc.get("skills", {}):
            released |= managed - present
        plan["released"] = sorted((released - user) & set(desired))
        user |= set(plan["released"])
        overridden = set(desired) & user
    else:
        for plugin_id in (policy.get("kimi") or {}).get("plugin_duplicates", []):
            # By path: Kimi matches a plugin's skill by its bare name too, so a name would switch off both.
            for name in kimi_plugin_skills(home, plugin_id) & installed_skills(shared_skills()):
                desired["%s/%s/SKILL.md" % (shared_skills().replace("\\", "/"), name)] = name
        _, rules, changed, outside = _kimi_split(text, managed, path)
        ours = {kimi_key(rule) for rule in rules}
        user = {kimi_skill(rule) for rule in changed + outside}
        overridden = {key for key, name in desired.items() if name.lower() in user}
        if desired and (old := kimi_too_old(home)):
            plan["too_old"] = old
    target = set(desired) - overridden
    chars = {name: description_chars(root, name) for name, root in folders.items()}
    plan.update({
        "skills": len(folders), "listing_chars": sum(chars.values()),
        "listing_chars_after": sum(chars.values()) - sum(chars[name] for name in {desired[key] for key in target}),
        "desired": sorted(target), "add": sorted(target - ours), "remove": sorted(ours - target),
        "user_overrides": sorted(desired[key] for key in overridden), "managed": sorted(target)})
    return plan


def toml_apply(plan, receipt, undo=False):
    """Write the plan (or take everything back) and the receipt; True when the file changed."""
    provider, path = plan["provider"], plan["config"]
    known = receipt.get(provider) or {}
    managed, added = set(known.get("managed") or []), known.get("added", "")
    target = [] if undo else plan["desired"]
    text, doc = read_toml(path)
    new = text
    if undo or plan["add"] or plan["remove"]:
        nl = "\r\n" if "\r\n" in text else "\n"
        if provider == "grok":
            wanted = skills_list(parse_toml(_grok_without(text, managed, path), path), "disabled", str, path) + target
            new, added = grok_text(text, managed, target, added, nl, path)
        else:
            _, _, changed, outside = _kimi_split(text, managed, path)
            wanted = outside + changed + [kimi_rule(key) for key in target]
            new = kimi_text(text, managed, target, nl, path)
        _same_settings(doc, new, "disabled" if provider == "grok" else "config", wanted, path)
    if new != text:
        write_bytes_atomic(path, new.encode("utf-8"))
    if target or known:
        receipt[provider] = {"config": path, "managed": target}
        if provider == "grok":
            receipt[provider].update(added=added, released=[] if undo else plan["released"])
    return new != text


def _same_settings(before, new, key, wanted, path):
    """Refuse a result that changes anything but `[skills] key`, or that holds other values there."""
    def rest(doc):
        skills = {name: value for name, value in doc.get("skills", {}).items() if name != key}
        return dict({name: value for name, value in doc.items() if name != "skills"}, skills=skills)

    def order(values):
        return sorted(values, key=lambda value: json.dumps(value, sort_keys=True, default=str))

    try:
        after = tomllib.loads(new.removeprefix("\ufeff"))
        safe = rest(before) == rest(after) and order(after.get("skills", {}).get(key, [])) == order(wanted)
    except ValueError:
        safe = False
    if not safe:
        raise UnreadableSettings("%s: [skills] is written in a way this tool cannot edit safely; left unchanged" % path)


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
                        help="claude, codex, grok, kimi, hermes, all, or comma-separated list")
    parser.add_argument("--force", action="store_true", help="apply even after --undo opted out")
    args = parser.parse_args(argv)
    prov_tokens = {t.strip().lower() for t in args.provider.split(",") if t.strip()}
    valid_provs = {"claude", "codex", "grok", "kimi", "hermes", "all"}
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

    for provider, home in (("grok", grok_home()), ("kimi", kimi_home())):
        if not ({provider, "all"} & prov_tokens and os.path.isdir(home)):
            continue
        plan = {"provider": provider, "config": os.path.join(home, "config.toml")}
        report["providers"].append(plan)
        if tomllib is None:
            plan["skipped"] = "needs Python 3.11 or newer"
            print("%s: skill list left as it is (%s)" % (provider, plan["skipped"]), file=sys.stderr)
            continue
        try:
            plan.update(toml_plan(provider, policy, receipt, args.force))
            if args.undo or (args.fix and not opted_out):
                changed = toml_apply(plan, receipt, undo=args.undo)
                if args.undo or changed:
                    plan["applied"] = "undone" if args.undo else "yes"
        except UnreadableSettings as exc:
            plan["error"] = str(exc)
            if args.fix or args.undo:
                refused = True
                print("%s: refusing to change config: %s" % (provider, exc), file=sys.stderr)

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
        elif plan["provider"] in ("grok", "kimi"):
            if "skipped" in plan:
                continue
            if "error" in plan:
                print("%s: %s" % (plan["provider"], plan["error"]))
                continue
            print("%s: %d skills, ~%d description chars -> ~%d with %d disabled; add %d, remove %d%s" % (
                plan["provider"], plan["skills"], plan["listing_chars"], plan["listing_chars_after"], len(plan["desired"]),
                len(plan["add"]), len(plan["remove"]), (", applied" if plan.get("applied") else "")))
            if plan.get("too_old"):
                print("  the installed Kimi %s ignores these rules; 2.10.1 or newer reads them" % plan["too_old"])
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
