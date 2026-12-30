#!/usr/bin/env python3
"""Add or remove the bundle's `[[hooks]]` blocks in Kimi Code's config.toml.

Kimi reads hooks only from `~/.kimi-code/config.toml` and from its plugins, as
`[[hooks]]` blocks with exactly `event`, `matcher`, `command` and `timeout`; one
more field and Kimi refuses the whole file
(https://moonshotai.github.io/kimi-code/en/customization/hooks.md).

That file belongs to the user, to Kimi itself and to other bundle tools
(skill_scope.py keeps a marked block in it), so it is edited as text:

- A block is ours only when its command starts one of our scripts in one of our
  hook folders, in the form written here. Nothing else is touched, byte for byte.
- The new text is checked by `kimi doctor config` on a temp copy and replaces the
  file only when Kimi accepts it. Nothing is written when nothing changes.
- Removing the blocks gives back the file as it was before they were added.

What is wired:

- PreToolUse for `Bash`. No gate looks at a file write, so `Write` and `Edit`
  would only start a Python that never answers.
- Stop for the release gate, with `--kimi`: Kimi ignores Claude's top-level
  `decision: block` and blocks on `hookSpecificOutput.permissionDecision: deny`.

Not wired: the task router. Its reply carries `additionalContext`, which Kimi
2.5.3 drops, while the router would already have noted the hint as given.

    kimi_wire.py --config FILE --hooks DIR --python EXE --kimi EXE [--root DIR]... [--check]
    kimi_wire.py --config FILE --hooks DIR [--root DIR]... --remove [--check]

Exit 0 done or nothing to do, 1 not possible, 3 Kimi refuses the resulting file.
"""
from __future__ import annotations

import argparse
import json
import ntpath
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

# event, matcher, script, arguments, timeout in seconds. Each script ends itself
# before its timeout (12 s and 25 s).
WIRES = (
    ("PreToolUse", "^Bash$", "pre_tool_hook.py", "--pre", 15),
    ("Stop", None, "completeness_gate.py", "--stop --kimi", 30),
)
OWN_SCRIPTS = frozenset(wire[2] for wire in WIRES)
OWN_COMMAND = re.compile(r'^\s*(?:"[^"]+"|[^\s"]+)\s+(?:"(?P<quoted>[^"]+)"|(?P<plain>[^\s"]+))'
                         r'\s+--(?:pre|stop)(?:\s+--kimi)?\s*$')
HOOKS_HEADER = re.compile(r"""^\s*\[\[\s*(?:hooks|"hooks"|'hooks')\s*\]\]""")
KEY_VALUE = re.compile(r"""^\s*(?:"(?P<dq>[^"]*)"|'(?P<sq>[^']*)'|(?P<bare>[\w-]+))\s*=\s*(?P<value>.*)$""", re.S)
# One lexical step of a TOML value. Only what decides where a statement ends.
TOKEN = re.compile(r'"""(?:\\[\s\S]|[^\\])*?"{3,5}|' r"'''[\s\S]*?'{3,5}|"
                   r'"(?:\\.|[^"\\\n])*"|' r"'[^'\n]*'|" r"#[^\n]*|\n|[^\"'#\[\]{}\n]+|[\s\S]")


class Refused(Exception):
    """The file is left alone; the message says why."""


class KimiRefused(Refused):
    pass


def statements(text: str) -> list:
    """[(start, end)] of every statement: a header, a key with its whole value, a comment or a blank line.

    A line inside a multi-line string or array is part of its statement, so text
    that only looks like a `[[hooks]]` header is never taken for one.
    """
    found, start, at, depth, header = [], 0, 0, 0, None
    while at < len(text):
        if header is None:  # first token of a statement: a table header ends with its line
            header = text[at:].lstrip(" \t\ufeff")[:1] == "[" if text[at] in " \t\ufeff[" else False
            if header:
                end = text.find("\n", at)
                at = len(text) if end < 0 else end + 1
                found.append((start, at))
                start, header = at, None
                continue
        token = TOKEN.match(text, at).group()
        at += len(token)
        if token in ("[", "{"):
            depth += 1
        elif token in ("]", "}"):
            depth = max(0, depth - 1)
        elif token == "\n" and not depth:
            found.append((start, at))
            start, header = at, None
    if start < len(text):
        found.append((start, len(text)))
    return found


def decode(value: str):
    """A one-line TOML string or integer; None for anything else."""
    value = value.strip()
    literal = re.match(r"'([^'\n]*)'\s*(?:#.*)?$", value)
    if literal:
        return literal.group(1)
    basic = re.match(r'("(?:\\.|[^"\\\n])*")\s*(?:#.*)?$', value)
    if basic:
        try:
            return json.loads(basic.group(1))
        except ValueError:
            return None
    number = re.match(r"(\d+)\s*(?:#.*)?$", value)
    return int(number.group(1)) if number else None


def hook_blocks(text: str) -> list:
    """[(start, end, {key: value})] of every `[[hooks]]` block, comments and blank lines after it left out."""
    blocks, current = [], None
    for start, end in statements(text):
        raw = text[start:end]
        head = raw.lstrip(" \t\r\n\ufeff")
        if head.startswith("["):
            current = None
            if HOOKS_HEADER.match(raw.lstrip("\ufeff")):
                current = [start, end, {}]
                blocks.append(current)
        elif current is not None and head and not head.startswith("#"):
            pair = KEY_VALUE.match(raw)
            if pair:
                name = next(pair.group(g) for g in ("dq", "sq", "bare") if pair.group(g) is not None)
                current[2][name] = decode(pair.group("value"))
            current[1] = end
    return [tuple(block) for block in blocks]


def _folder(path: str) -> str:
    return ntpath.normcase(ntpath.normpath(path)).rstrip("\\")


def owned(block: dict, roots: list) -> bool:
    command = block.get("command")
    shape = OWN_COMMAND.match(command) if isinstance(command, str) else None
    if not shape:
        return False
    folder, name = ntpath.split(ntpath.normpath(shape.group("quoted") or shape.group("plain")))
    return name.lower() in OWN_SCRIPTS and _folder(folder) in {_folder(root) for root in roots}


def wanted(python: str, hooks: str) -> list:
    made = []
    for event, matcher, script, arguments, timeout in WIRES:
        block = {"event": event}
        if matcher:
            block["matcher"] = matcher
        block["command"] = '"%s" "%s" %s' % (python, os.path.join(hooks, script), arguments)
        block["timeout"] = timeout
        made.append(block)
    return made


def _toml(value) -> str:
    if isinstance(value, int):
        return str(value)
    # A literal string keeps Windows paths readable; json.dumps escapes are valid TOML too.
    return "'%s'" % value if "'" not in value and value.isprintable() else json.dumps(value)


def render(block: dict, eol: str) -> str:
    return "[[hooks]]" + eol + "".join("%s = %s%s" % (key, _toml(value), eol) for key, value in block.items())


def without_own(text: str, roots: list) -> tuple:
    """(text without our blocks, where the first one stood or None, our blocks)."""
    kept, at, first, mine = "", 0, None, []
    for start, end, block in hook_blocks(text):
        if not owned(block, roots):
            continue
        # The one line break written in front of the block goes with it.
        for eol in ("\r\n", "\n"):
            if start - len(eol) >= at and text[:start].endswith(eol):
                start -= len(eol)
                break
        kept += text[at:start]
        first = len(kept) if first is None else first
        mine.append(block)
        at = end
    if first is None:
        return text, None, mine
    rest = text[at:]
    if kept and rest and not kept.endswith("\n") and not rest.startswith(("\n", "\r\n")):
        kept += "\r\n" if "\r\n" in text else "\n"  # two foreign lines never become one
    return kept + rest, first, mine


def rewrite(text: str, blocks: list, roots: list) -> str:
    """The text with exactly these blocks of ours, in the place the old ones had, else at the end."""
    base, first, mine = without_own(text, roots)
    if sorted(mine, key=json.dumps) == sorted(blocks, key=json.dumps):
        return text
    if not blocks:
        return base
    eol = "\r\n" if "\r\n" in text else "\n"
    first = len(base) if first is None else first
    # A line break before each block: a blank line after a finished line, or the
    # missing end of a last line without one. without_own() takes back just that.
    added = eol.join(render(block, eol) for block in blocks)
    return base[:first] + (eol if base[:first].strip("\ufeff") else "") + added + base[first:]


def _parsed(text: str):
    try:
        import tomllib
    except ImportError:  # Python 3.9 and 3.10; `kimi doctor config` still checks the file
        return None
    return tomllib.loads(text.lstrip("\ufeff"))


def verify(before: str, after: str, roots: list) -> None:
    """Every setting that is not one of our blocks means the same before and after."""
    try:
        old = _parsed(before)
    except ValueError as exc:
        raise Refused("config.toml is not valid TOML (%s); not edited" % exc)
    if old is None:
        return
    try:
        new = _parsed(after)
    except ValueError as exc:
        raise Refused("the bundle's hooks do not fit into this config.toml (%s); not edited" % exc)
    for doc in (old, new):
        hooks = doc.get("hooks")
        if isinstance(hooks, list):
            doc["hooks"] = [hook for hook in hooks if not (isinstance(hook, dict) and owned(hook, roots))]
            if not doc["hooks"]:
                del doc["hooks"]
    if old != new:
        raise Refused("the edit would change other settings in config.toml; not edited")


def doctor(kimi: str, text: str) -> None:
    """Raise KimiRefused unless `kimi doctor config` accepts this text."""
    folder = tempfile.mkdtemp(prefix="uabs-kimi-config-")
    try:
        candidate = os.path.join(folder, "config.toml")
        with open(candidate, "wb") as handle:
            handle.write(text.encode("utf-8"))
        try:
            done = subprocess.run([kimi, "doctor", "config", candidate], capture_output=True, encoding="utf-8",
                                  errors="replace", timeout=90, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            raise KimiRefused("`kimi doctor config` did not run (%s); config.toml not edited" % type(exc).__name__)
        if done.returncode:
            said = " | ".join(line.strip() for line in (done.stdout + done.stderr).splitlines() if line.strip())
            raise KimiRefused("`kimi doctor config` refuses the file (exit %d); config.toml not edited: %s"
                              % (done.returncode, said[:600]))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def read(path: str):
    """The file's bytes, or None when there is none."""
    if os.path.islink(path):
        raise Refused("config.toml is a link; not edited: " + path)
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


def apply(path: str, blocks: list, roots: list, kimi: str = "", check: bool = False) -> str:
    """Bring the file to exactly these blocks of ours; returns what happened."""
    for _attempt in range(3):
        raw = read(path)
        try:
            before = (raw or b"").decode("utf-8")
        except UnicodeDecodeError:
            raise Refused("config.toml is not UTF-8; not edited")
        after = rewrite(before, blocks, roots)
        if after == before:
            return "already current" if blocks else "no bundle hooks to remove"
        if check:
            return "would %s the bundle hooks" % ("write" if blocks else "remove")
        verify(before, after, roots)
        if blocks:
            doctor(kimi, after)
        temp = "%s.uabs-hooks-%d.tmp" % (path, os.getpid())
        try:
            with open(temp, "wb") as handle:
                handle.write(after.encode("utf-8"))
            if read(path) != raw:
                continue  # Kimi or another tool saved meanwhile: start from its version
            if raw is not None:
                # Named so the bundle's cleanup prunes it with Kimi's other config backups.
                stamp = time.strftime("%Y%m%d-%H%M%S") + "-%06d" % (time.time_ns() // 1000 % 1000000)
                with open("%s.before-starter-hooks-%s.bak" % (path, stamp), "xb") as handle:
                    handle.write(raw)
            if after:
                os.replace(temp, path)
            else:
                os.remove(path)  # only our blocks were ever in it
        finally:
            if os.path.exists(temp):
                os.remove(temp)
        return "wrote %d hooks" % len(blocks) if blocks else "removed the bundle hooks"
    raise Refused("config.toml keeps changing while it is edited; close Kimi and run this again")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Add or remove the bundle's hooks in Kimi's config.toml")
    ap.add_argument("--config", required=True)
    ap.add_argument("--hooks", required=True, help="folder the installed hook scripts are in")
    ap.add_argument("--root", action="append", default=[], help="another folder whose hook entries are the bundle's")
    ap.add_argument("--python", default="")
    ap.add_argument("--kimi", default="")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--check", action="store_true", help="say what would change and write nothing")
    args = ap.parse_args(argv)
    if not args.remove and not (args.python and args.kimi):
        ap.error("--python and --kimi are needed to add the hooks")
    blocks = [] if args.remove else wanted(args.python, args.hooks)
    try:
        print("%s: %s" % (apply(args.config, blocks, [args.hooks] + args.root, args.kimi, args.check), args.config))
        return 0
    except KimiRefused as exc:
        print(exc)
        return 3
    except (Refused, OSError) as exc:
        print(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
