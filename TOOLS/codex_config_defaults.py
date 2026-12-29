"""Keep an existing Codex config.toml valid and economical without touching a choice.

The starter template is copied only when ~/.codex/config.toml is absent, so an
existing config never received later defaults, and one written from an older
template can carry a key current Codex rejects. This tool does three things:

- repair: remove `personality = "efficient"` (an old bundle template wrote it;
  Codex 0.178 refuses to load a config that has it). Any other value is the
  user's and stays.
- fill, only when the key is absent:
    [features] omit_skill_descriptions = false
        since Codex 0.176 the default lists every skill by name only, so the
        "Use when ..." text that tells the model when to load one never reaches it.
    [agents] default_subagent_reasoning_effort = "medium"
        ad hoc subagents otherwise inherit the main chat's effort; the named
        helper agents already carry their own tier.
    compact_prompt, only for a model provider that compacts on this PC
        the bundle's keep-list for history compaction. OpenAI and Azure compact
        on their server and never read the key; a copy this tool wrote for such
        a login is removed again.
- validate: Codex tables reject unknown keys, so nothing is written unless every
  Codex binary found on this machine loads the candidate config. No binary
  found means no proof and no write.

Model, main reasoning effort, memories and every other existing key are never
changed. Everything added carries a marker and is listed in a receipt, so
`--undo` removes exactly what was added and the tool then stays off. A line
Codex itself saved between this tool's markers is the user's and always stays.

    python TOOLS/codex_config_defaults.py            report
    python TOOLS/codex_config_defaults.py --json
    python TOOLS/codex_config_defaults.py --fix      apply (backup beside the file)
    python TOOLS/codex_config_defaults.py --undo     remove what this tool added
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

MARK = "# uabs-codex-defaults"
BLOCK_BEGIN = MARK + ": begin (python TOOLS/codex_config_defaults.py --undo removes this block)"
BLOCK_END = MARK + ": end"
BAD_PERSONALITY = re.compile(r'(?m)^[ \t]*personality[ \t]*=[ \t]*"efficient"[ \t]*(?:#.*)?\r?\n?')
TABLE_HEADER = re.compile(r"(?m)^[ \t]*\[")

COMPACT_PROMPT = (
    "You are compacting this conversation so another session can continue the task with no other context. "
    "Write a handoff, not a recap.\n"
    "Keep verbatim: the user's request and every later instruction or correction; constraints and "
    "must-not-change items; decisions made, with their reasons.\n"
    "Keep as facts: files changed or created (paths); the commands that proved a result, with exit status; "
    "what is done; open steps in order with the next action first; where the state lives (STATE.md and "
    "PLAN.md paths); unresolved errors exactly as printed.\n"
    "Drop: tool output already acted on, file dumps, superseded attempts and progress chatter.\n"
    "Never weaken or reword the user's stated scope or content requirements. Do not invent results; mark "
    "anything unverified as unverified."
)
# (table, key, TOML value), each written only when the key is absent.
TABLE_FILLS = (
    ("features", "omit_skill_descriptions", "false"),
    ("agents", "default_subagent_reasoning_effort", '"medium"'),
)


# ------------------------------------------------------------------ paths ---
def state_root() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(local, "Ultimate-AI-Starter-Bundle")


def receipt_path() -> str:
    return os.path.join(state_root(), "codex-config-defaults.json")


def config_key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def codex_home() -> str:
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def find_codex_binaries() -> list[str]:
    """Every Codex CLI this machine can run; the config is shared by all of them."""
    found: list[str] = []
    for name in ("codex.exe", "codex.cmd", "codex"):
        hit = shutil.which(name)
        if hit:
            found.append(hit)
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA") or ""
    fixed = [os.path.join(home, ".local", "bin", "codex.exe")]
    for base in filter(None, [local]):
        for rel in (("Programs", "OpenAI", "Codex", "bin"), ("OpenAI", "Codex", "bin")):
            folder = os.path.join(base, *rel)
            fixed.append(os.path.join(folder, "codex.exe"))
            fixed.extend(sorted(glob.glob(os.path.join(folder, "*", "codex.exe")), reverse=True)[:1])
    # The desktop app ships its own CLI inside the package folder.
    apps = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "WindowsApps")
    fixed.extend(sorted(glob.glob(os.path.join(apps, "OpenAI.Codex_*", "app", "resources", "codex.exe")), reverse=True)[:1])
    for path in fixed:
        if os.path.isfile(path):
            found.append(path)
    unique: list[str] = []
    seen: set[str] = set()
    for path in found:
        key = os.path.normcase(os.path.realpath(path))
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


# ------------------------------------------------------------------ probe ---
def probe(binary: str, config_text: str, timeout: int = 45) -> tuple[bool, str]:
    """True when `binary` loads a config with this text (isolated CODEX_HOME)."""
    with tempfile.TemporaryDirectory(prefix="uabs-codex-probe-") as home:
        with open(os.path.join(home, "config.toml"), "w", encoding="utf-8", newline="") as handle:
            handle.write(config_text)
        env = dict(os.environ, CODEX_HOME=home)
        command = [binary, "features", "list"]
        if binary.lower().endswith((".cmd", ".bat")):
            command = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", *command]
        try:
            done = subprocess.run(command, env=env, capture_output=True, text=True, errors="replace",
                                  timeout=timeout, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, "probe could not run: %s" % exc
        if done.returncode == 0:
            return True, ""
        lines = [line.strip() for line in (done.stderr + "\n" + done.stdout).splitlines()
                 if line.strip() and "PATH aliases" not in line]
        return False, (lines[-1] if lines else "exit %d" % done.returncode)[:300]


def accepted_by_all(binaries: list[str], config_text: str, run=None) -> tuple[bool, str]:
    run = run or probe   # resolved at call time so a test can replace it
    for binary in binaries:
        ok, why = run(binary, config_text)
        if not ok:
            return False, "%s: %s" % (os.path.basename(os.path.dirname(binary)) or binary, why)
    return True, ""


# ------------------------------------------------------------------- text ---
def toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)   # a JSON string is a valid TOML basic string


def own_compact_prompt(line: str) -> bool:
    """True for the compact_prompt line this tool wrote; an edited one is the user's."""
    if not re.match(r"[ \t]*compact_prompt[ \t]*=", line):
        return False
    try:
        return tomllib.loads(line).get("compact_prompt") == COMPACT_PROMPT
    except tomllib.TOMLDecodeError:
        return False


def strip_block(text: str) -> str:
    """Without this tool's marked block. Codex saves its own keys (sandbox_mode,
    web_search, ...) before the first table, which can be between the markers:
    those lines stay where they are."""
    nl = "\r\n" if "\r\n" in text else "\n"
    out: list[str] = []
    in_block = False
    for line in text.split(nl):
        mark = line.strip()
        if mark in (BLOCK_BEGIN, BLOCK_END):
            in_block = mark == BLOCK_BEGIN
        elif not (in_block and own_compact_prompt(line)):
            out.append(line)
    return nl.join(out)


def strip_managed(text: str) -> str:
    """The config without anything this tool added."""
    nl = "\r\n" if "\r\n" in text else "\n"
    out = [line for line in strip_block(text).split(nl) if not line.rstrip().endswith(MARK)]
    # A table this tool created goes with it when nothing else was put under it;
    # otherwise only the marker leaves and the table stays the user's.
    kept: list[str] = []
    for index, line in enumerate(out):
        header, _, tail = line.strip().partition("  " + MARK + ": table")
        if header != line.strip() and not tail:
            following = next((later.strip() for later in out[index + 1:] if later.strip()), "")
            if not following or following.startswith("["):
                continue
            kept.append(header)
            continue
        kept.append(line)
    return re.sub(r"(\r?\n){3,}", nl + nl, nl.join(kept))


def add_top_level(text: str, lines: list[str]) -> str:
    nl = "\r\n" if "\r\n" in text else "\n"
    block = nl.join([BLOCK_BEGIN, *lines, BLOCK_END]) + nl
    first_table = TABLE_HEADER.search(text)
    if not first_table:
        body = text if not text or text.endswith(("\n", "\r\n")) else text + nl
        return body + block
    head, tail = text[:first_table.start()], text[first_table.start():]
    if head and not head.endswith(("\n", "\r\n")):
        head += nl
    return head + block + nl + tail


def add_table_key(text: str, table: str, line: str) -> str:
    nl = "\r\n" if "\r\n" in text else "\n"
    header = re.search(r"(?m)^[ \t]*\[%s\][ \t]*(?:#[^\r\n]*)?(?=\r?$)" % re.escape(table), text)
    if header:
        return text[:header.end()] + nl + line + "  " + MARK + text[header.end():]
    body = text if not text or text.endswith(("\n", "\r\n")) else text + nl
    return body + nl + "[" + table + "]  " + MARK + ": table" + nl + line + "  " + MARK + nl


def compacts_on_server(doc: dict) -> bool:
    """OpenAI and Azure logins compact on the server and never read compact_prompt."""
    name = str(doc.get("model_provider") or "openai")
    providers = doc.get("model_providers") if isinstance(doc.get("model_providers"), dict) else {}
    own = providers.get(name) if isinstance(providers.get(name), dict) else {}
    seen = " ".join([name, str(own.get("name", "")), str(own.get("base_url", ""))]).lower()
    return name == "openai" or "azure" in seen


def plan(text: str, binaries: list[str], run=None, opted_out: bool = False) -> dict:
    result = {"repair": [], "retired": [], "fill": [], "skipped": [], "binaries": binaries, "new_text": text, "error": None}
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        result["error"] = "config.toml is not valid TOML (%s); left unchanged" % exc
        return result
    new_text = text
    if BAD_PERSONALITY.search(new_text):
        new_text = BAD_PERSONALITY.sub("", new_text, count=1)
        result["repair"].append('personality = "efficient" (rejected by current Codex)')
    server_side = compacts_on_server(tomllib.loads(new_text))
    if BLOCK_BEGIN in new_text and server_side:
        new_text = strip_block(new_text)
        result["retired"].append("compact_prompt (this login compacts on the server and never reads it)")
    if opted_out:
        result["skipped"].append("fills: turned off by --undo (use --fix --force to turn back on)")
    elif not binaries:
        result["skipped"].append("fills: no Codex binary found to validate against")
    else:
        doc = tomllib.loads(new_text)
        if not server_side and "compact_prompt" not in doc and "experimental_compact_prompt_file" not in doc:
            line = "compact_prompt = " + toml_string(COMPACT_PROMPT)
            ok, why = accepted_by_all(binaries, line + "\n", run)
            if ok:
                new_text = add_top_level(new_text, [line])
                result["fill"].append("compact_prompt")
            else:
                result["skipped"].append("compact_prompt: " + why)
        for table, key, value in TABLE_FILLS:
            name = table + "." + key
            present = doc.get(table)
            if isinstance(present, dict) and key in present:
                continue
            line = key + " = " + value
            ok, why = accepted_by_all(binaries, "[%s]\n%s\n" % (table, line), run)
            candidate = add_table_key(new_text, table, line)
            if ok:
                try:
                    tomllib.loads(candidate)
                except tomllib.TOMLDecodeError:   # the table is written inline or with dotted keys
                    ok, why = False, "[%s] is not a plain table here; add `%s` yourself" % (table, line)
            if ok:
                new_text = candidate
                result["fill"].append(name)
            else:
                result["skipped"].append(name + ": " + why)
    if new_text != text:
        try:
            tomllib.loads(new_text)
        except tomllib.TOMLDecodeError as exc:   # a bug here must never reach the user's file
            result.update(repair=[], retired=[], fill=[], error="internal: edited config does not parse (%s)" % exc)
            return result
        if binaries:
            ok, why = accepted_by_all(binaries, new_text, run)
            if not ok:
                before_ok, _ = accepted_by_all(binaries, text, run)
                note = "edited config rejected by Codex (%s); nothing written" % why
                if not before_ok:
                    note = "Codex already rejects this config (%s); nothing written" % why
                result.update(repair=[], retired=[], fill=[], error=note)
                return result
    result["new_text"] = new_text
    return result


# --------------------------------------------------------------------- io ---
def _receipts() -> dict:
    """One record per config file; a schema 1 receipt held a single one."""
    try:
        with open(receipt_path(), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if isinstance(data.get("configs"), dict):
        return data["configs"]
    return {config_key(data["config"]): data} if isinstance(data.get("config"), str) else {}


def read_receipt(path: str) -> dict:
    row = _receipts().get(config_key(path))
    return row if isinstance(row, dict) else {}


def write_receipt(path: str, opted_out: bool, added: list[str]) -> None:
    rows = _receipts()
    rows[config_key(path)] = {"config": path, "opted_out": opted_out, "added": added}
    os.makedirs(state_root(), exist_ok=True)
    temp = receipt_path() + ".tmp"
    with open(temp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"schema": 2, "configs": rows}, handle, indent=2)
        handle.write("\n")
    os.replace(temp, receipt_path())


def write_config(path: str, text: str) -> str:
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")
    backup = "%s.before-codex-defaults-%s.bak" % (path, stamp)
    shutil.copy2(path, backup)
    temp = path + ".codex-defaults.tmp"
    with open(temp, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(temp, path)
    return backup


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--undo", action="store_true")
    ap.add_argument("--force", action="store_true", help="apply even after --undo opted out")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--home", help="Codex home (default: CODEX_HOME or ~/.codex)")
    ap.add_argument("--codex", action="append", help="Codex binary to validate against (repeatable)")
    args = ap.parse_args(argv)

    path = os.path.join(args.home or codex_home(), "config.toml")
    out: dict = {"config": path, "changed": False}
    if not os.path.isfile(path):
        out["note"] = "no config.toml (the starter template is installed when Codex is set up)"
        print(json.dumps(out, indent=2) if args.json else "codex defaults: " + out["note"])
        return 0
    with open(path, "rb") as handle:
        text = handle.read().decode("utf-8-sig")
    receipt = read_receipt(path)

    if args.undo:
        new_text = strip_managed(text)
        if new_text != text:
            out["backup"] = write_config(path, new_text)
            out["changed"] = True
        write_receipt(path, True, [])
        out["note"] = "removed what this tool added; it now stays off"
        print(json.dumps(out, indent=2) if args.json else "codex defaults: " + out["note"])
        return 0

    binaries = args.codex or find_codex_binaries()
    opted_out = bool(receipt.get("opted_out")) and not args.force
    result = plan(text, binaries, opted_out=opted_out)
    out.update({k: result[k] for k in ("repair", "retired", "fill", "skipped", "error")})
    out["validated_with"] = len(binaries)
    if result["error"]:
        print(json.dumps(out, indent=2) if args.json else "codex defaults: " + result["error"])
        return 1
    if args.fix and result["new_text"] != text:
        out["backup"] = write_config(path, result["new_text"])
        out["changed"] = True
        gone = {item.split(" ")[0] for item in result["retired"]}
        write_receipt(path, opted_out, sorted((set(receipt.get("added") or []) - gone) | set(result["fill"])))
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        verb = "applied" if out["changed"] else ("would apply" if (result["repair"] or result["retired"] or result["fill"]) else "nothing to change")
        parts = ["%s %d" % (kind, len(result[kind])) for kind in ("repair", "retired", "fill")]
        print("codex defaults: %s (%s; validated with %d Codex binar%s)" % (
            verb, ", ".join(parts), len(binaries), "y" if len(binaries) == 1 else "ies"))
        for kind in ("repair", "retired", "fill", "skipped"):
            for item in result[kind]:
                print("  %s: %s" % (kind, item))
    return 0


if __name__ == "__main__":
    sys.exit(main())
