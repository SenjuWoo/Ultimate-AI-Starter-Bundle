#!/usr/bin/env python3
"""Merge a pack gate into Hermes's real config.yaml.

Two things make this worth a script rather than a text append:

1. **The path is not `~/.hermes/config.yaml`.** Hermes's own documentation says
   it is, but the resolved location honours `HERMES_HOME`, which on this machine
   points at `%LOCALAPPDATA%\\hermes`. Writing to the documented path produced a
   file Hermes never read, and `hermes hooks list` kept reporting nothing while
   looking perfectly installed. The authoritative answer comes from
   `hermes config path`.

2. **The file already holds real user configuration.** Appending text to a YAML
   document that already has structure is how you corrupt it. This parses,
   merges one key, and writes back.

Usage:
    hermes_wire.py <hermes-exe> <python-exe> <gate.py> [--remove] [--all-tools] [--pre-only|--stop-only] [--approve]

--stop-only keeps only the gate's pre_verify entry: its pre_tool_call entry and
approval are retired because pre_tool_hook.py now runs that check.
"""
from __future__ import annotations

import json
import copy
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# Set from the gate being wired, so wiring a second gate cannot strip the first.
MARKER = "completeness_gate.py"


def _replace(src, dst, attempts=6):
    """os.replace with a short retry.

    On Windows a virus scanner or the search indexer can hold a just-written file
    open for a moment, and the rename then fails with PermissionError although
    nothing is wrong. Retrying keeps the write atomic; the last error still raises.
    """
    import time as _time
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            _time.sleep(0.05 * (2 ** attempt))


def owned_gate_command(command: object, gate: str) -> bool:
    """Only the generated command for this exact owned gate is replaceable."""
    if not isinstance(command, str):
        return False
    match = re.fullmatch(
        r'''\s*(?:&\s+)?(?:"[^"]+"|'[^']+'|[^\s"']+)\s+'''
        r'''(?:"(?P<double>[^"]+)"|'(?P<single>[^']+)'|(?P<plain>[^\s"']+))'''
        r'''\s+--(?:pre|stop)\s*''', command)
    if not match:
        return False
    script = next(value for value in match.groupdict().values() if value)
    actual = Path(script.replace("\\", "/"))
    expected = Path(gate.replace("\\", "/"))
    candidates = [expected]
    # The installer sets this to the retired hooks directory. Recognize a
    # command that still points there so an upgrade can replace it. The
    # folder name stays in the PowerShell helper, not in this file.
    legacy = os.environ.get("UABS_LEGACY_HOOK_ROOT", "").strip()
    if (
        legacy
        and expected.parent.name.lower() == "hooks"
        and expected.parent.parent.name.lower() == "ultimate-ai-starter-bundle"
    ):
        candidates.append(Path(legacy) / expected.name)
    try:
        normalized = os.path.normcase(str(actual.resolve()))
        return any(normalized == os.path.normcase(str(path.resolve())) for path in candidates)
    except (OSError, ValueError):
        return False


def config_path(hermes: str) -> Path | None:
    """Ask Hermes where its config is. Never guess: the docs are wrong here."""
    try:
        out = subprocess.run([hermes, "config", "path"], capture_output=True,
                             text=True, timeout=60)
        line = (out.stdout or "").strip().splitlines()
        if line:
            p = Path(line[0].strip())
            if p.parent.exists():
                return p
    except Exception:
        pass
    return None


def update_allowlist(cfg: Path, command: str, gate: Path, event: str,
                     *, approve: bool) -> bool:
    """Approve/remove one exact installer-owned Hermes hook command."""
    path = cfg.parent / "shell-hooks-allowlist.json"
    if not approve and not path.exists():
        return True
    original = path.read_text(encoding="utf-8") if path.exists() else ""
    try:
        data = json.loads(original) if original else {"approvals": []}
    except Exception:
        print(f"SKIP: {path} is not valid JSON; refusing to touch it.")
        return False
    if not isinstance(data, dict) or not isinstance(data.get("approvals", []), list):
        print(f"SKIP: {path} has an unknown schema; refusing to touch it.")
        return False

    approvals = [entry for entry in data.get("approvals", [])
                 if not (isinstance(entry, dict)
                         and entry.get("event") == event
                         and entry.get("command") == command)]
    if not approve and approvals == data.get("approvals", []):
        return True
    if approve:
        stamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        try:
            mtime = datetime.fromtimestamp(gate.stat().st_mtime, timezone.utc)
            mtime_text = mtime.isoformat().replace("+00:00", "Z")
        except OSError:
            mtime_text = None
        # One current approval for this exact command is already the result:
        # re-stamping approved_at rewrote every allowlist on every install.
        same = [entry for entry in data.get("approvals", [])
                if isinstance(entry, dict) and entry.get("event") == event and entry.get("command") == command]
        if mtime_text and len(same) == 1 and same[0].get("script_mtime_at_approval") == mtime_text:
            return True
        approvals.append({
            "event": event,
            "command": command,
            "approved_at": stamp,
            "script_mtime_at_approval": mtime_text,
        })
    data["approvals"] = approvals

    path.parent.mkdir(parents=True, exist_ok=True)
    backup = path.with_suffix(path.suffix + ".bak-gate")
    if original and not backup.exists():
        # Keep the first (pre-bundle) copy: a later run would back up our own output.
        backup.write_bytes(path.read_bytes())
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        _replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return True


def selftest() -> int:
    with tempfile.TemporaryDirectory(prefix="uabs-hermes-wire-") as root:
        base = Path(root)
        untouched = base / "untouched" / "config.yaml"
        if not update_allowlist(untouched, '"python" "gate" --pre',
                                base / "missing.py", "pre_tool_call", approve=False):
            print("HERMES WIRE SELFTEST: FAIL - absent remove")
            return 1
        if (untouched.parent / "shell-hooks-allowlist.json").exists():
            print("HERMES WIRE SELFTEST: FAIL - absent remove created state")
            return 1
        cfg = base / "config.yaml"
        gate = base / "rtk_safe_hook.py"
        gate.write_text("pass\n", encoding="utf-8")
        command = f'"python" "{gate.as_posix()}" --pre'
        if not update_allowlist(cfg, command, gate, "pre_tool_call", approve=True):
            print("HERMES WIRE SELFTEST: FAIL - approve")
            return 1
        saved = json.loads((base / "shell-hooks-allowlist.json").read_text(encoding="utf-8"))
        if not any(e.get("command") == command for e in saved["approvals"]):
            print("HERMES WIRE SELFTEST: FAIL - approval absent")
            return 1
        if not update_allowlist(cfg, command, gate, "pre_tool_call", approve=False):
            print("HERMES WIRE SELFTEST: FAIL - remove")
            return 1
        saved = json.loads((base / "shell-hooks-allowlist.json").read_text(encoding="utf-8"))
        if any(e.get("command") == command for e in saved["approvals"]):
            print("HERMES WIRE SELFTEST: FAIL - approval survived removal")
            return 1
        # Exercise the real YAML merge while replacing only vendor path lookup.
        # A same-basename script in a personal folder must survive uninstall.
        import yaml
        from unittest.mock import patch

        linked = base / 'linked.yaml'
        linked_target = base / 'link-target.yaml'
        linked_target.write_bytes(b'personal: keep\n')
        try:
            linked.symlink_to(linked_target)
        except OSError as exc:
            if getattr(exc, 'winerror', None) != 1314:
                raise
            # Ordinary Windows accounts cannot create file links. CI also runs
            # the physical-link case on Linux; here exercise the refusal path.
            with patch.object(Path, 'is_symlink', return_value=True), patch(__name__ + '.config_path', return_value=linked), patch.object(
                    sys, 'argv', [__file__, 'unused-hermes', 'python', str(gate)]):
                if main() == 0 or linked_target.read_bytes() != b'personal: keep\n':
                    return 1
            print('LINK REFUSAL: guard verified; Windows file-link creation requires privilege (physical case runs in CI).')
        else:
            try:
                with patch(__name__ + '.config_path', return_value=linked), patch.object(
                        sys, 'argv', [__file__, 'unused-hermes', 'python', str(gate)]):
                    if main() == 0 or not linked.is_symlink() or linked_target.read_bytes() != b'personal: keep\n':
                        print('HERMES WIRE SELFTEST: FAIL - linked config was replaced')
                        return 1
                print('LINK REFUSAL: physical symlink preserved')
            finally:
                linked.unlink()

        # Refused installs must return failure while preserving original bytes.
        for original in (b'key: [\n', b'- personal\n', b'false\n', b'hooks: []\n', b'hooks: [personal]\n', b'hooks: {pre_tool_call: owner-command}\n'):
            cfg.write_bytes(original)
            with patch(__name__ + '.config_path', return_value=cfg), patch.object(
                    sys, 'argv', [__file__, 'unused-hermes', 'python', str(gate), '--pre-only']):
                code = main()
            if code == 0 or cfg.read_bytes() != original:
                print('HERMES WIRE SELFTEST: FAIL - refused install returned success or changed personal data')
                return 1
        with patch(__name__ + '.config_path', return_value=None), patch.object(
                sys, 'argv', [__file__, 'unused-hermes', 'python', str(gate)]):
            if main() == 0:
                print('HERMES WIRE SELFTEST: FAIL - unresolved config returned success')
                return 1

        personal = '"python" "C:/personal/rtk_safe_hook.py" --pre'
        chained = command + ' && echo personal-followup'
        original = {"personal": "keep", "hooks": {"pre_tool_call": [
            {"command": command}, {"command": personal, "future": "keep"},
            {"command": chained},
        ]}}
        cfg.write_text(yaml.safe_dump(original), encoding="utf-8")
        with patch(__name__ + ".config_path", return_value=cfg), patch.object(
                sys, "argv", [__file__, "unused-hermes", "python", str(gate), "--remove", "--pre-only"]):
            if main() != 0:
                print("HERMES WIRE SELFTEST: FAIL - merge execution")
                return 1
        result = yaml.safe_load(cfg.read_text(encoding="utf-8"))
        if result != {"personal": "keep", "hooks": {"pre_tool_call": [
                {"command": personal, "future": "keep"}, {"command": chained}]}}:
            print("HERMES WIRE SELFTEST: FAIL - custom hook with same basename was removed")
            return 1
        # --stop-only retires the gate's own pre entry and approval; its
        # pre_verify entry is (re)written and a personal entry survives.
        stop_command = f'"python" "{gate.as_posix()}" --stop'
        cfg.write_text(yaml.safe_dump({"hooks": {
            "pre_tool_call": [{"matcher": "terminal", "command": command}, {"command": personal}],
            "pre_verify": [{"command": stop_command}]}}), encoding="utf-8")
        (base / "shell-hooks-allowlist.json").write_text(json.dumps({"approvals": [
            {"event": "pre_tool_call", "command": command}]}), encoding="utf-8")
        with patch(__name__ + ".config_path", return_value=cfg), patch.object(
                sys, "argv", [__file__, "unused-hermes", "python", str(gate), "--stop-only", "--approve"]):
            if main() != 0:
                print("HERMES WIRE SELFTEST: FAIL - stop-only execution")
                return 1
        result = yaml.safe_load(cfg.read_text(encoding="utf-8"))
        if result != {"hooks": {"pre_tool_call": [{"command": personal}],
                                "pre_verify": [{"command": stop_command, "timeout": 40}]}}:
            print("HERMES WIRE SELFTEST: FAIL - stop-only kept the pre entry or lost pre_verify")
            return 1
        approvals = json.loads((base / "shell-hooks-allowlist.json").read_text(encoding="utf-8"))["approvals"]
        if any(e.get("command") == command for e in approvals) or not any(
                e.get("command") == stop_command and e.get("event") == "pre_verify" for e in approvals):
            print("HERMES WIRE SELFTEST: FAIL - stop-only approvals")
            return 1
        untouched_yaml = b'# Personal comments\r\npersonal: "keep"\r\n'
        untouched_allowlist = b'{ "approvals": [{ "event": "pre_tool_call", "command": "personal" }] }'
        cfg.write_bytes(untouched_yaml)
        (base / "shell-hooks-allowlist.json").write_bytes(untouched_allowlist)
        with patch(__name__ + ".config_path", return_value=cfg), patch.object(
                sys, "argv", [__file__, "unused-hermes", "python", str(gate), "--remove", "--pre-only"]):
            if main() != 0 or cfg.read_bytes() != untouched_yaml or (base / "shell-hooks-allowlist.json").read_bytes() != untouched_allowlist:
                print("HERMES WIRE SELFTEST: FAIL - no-op uninstall rewrote personal configuration")
                return 1
        absent = base / "absent.yaml"
        with patch(__name__ + ".config_path", return_value=absent), patch.object(
                sys, "argv", [__file__, "unused-hermes", "python", str(gate), "--remove", "--pre-only"]):
            if main() != 0 or absent.exists():
                print("HERMES WIRE SELFTEST: FAIL - absent uninstall created config")
                return 1
        legacy_root = base / "retired-hooks"
        legacy_root.mkdir()
        legacy_gate = legacy_root / gate.name
        legacy_gate.write_text("pass\n", encoding="utf-8")
        bundle_gate = base / "Ultimate-AI-Starter-Bundle" / "hooks" / gate.name
        bundle_gate.parent.mkdir(parents=True)
        bundle_gate.write_text("pass\n", encoding="utf-8")
        legacy_command = f'"python" "{legacy_gate.as_posix()}" --pre'
        previous = os.environ.get("UABS_LEGACY_HOOK_ROOT")
        os.environ.pop("UABS_LEGACY_HOOK_ROOT", None)
        try:
            if owned_gate_command(legacy_command, str(bundle_gate)):
                print("HERMES WIRE SELFTEST: FAIL - retired hook owned without the installer root")
                return 1
            os.environ["UABS_LEGACY_HOOK_ROOT"] = str(legacy_root)
            if not owned_gate_command(legacy_command, str(bundle_gate)):
                print("HERMES WIRE SELFTEST: FAIL - retired hook was not replaceable")
                return 1
            if owned_gate_command(personal, str(bundle_gate)):
                print("HERMES WIRE SELFTEST: FAIL - personal hook became owned")
                return 1
        finally:
            if previous is None:
                os.environ.pop("UABS_LEGACY_HOOK_ROOT", None)
            else:
                os.environ["UABS_LEGACY_HOOK_ROOT"] = previous
        # The installer runs this file on Hermes's interpreter, which has no PyYAML.
        real_yaml = sys.modules["yaml"]
        saved_yaml = sys.modules.pop("yaml", None)
        from ruamel.yaml import YAML
        from ruamel.yaml.resolver import VersionedResolver
        class _Yaml11Resolver(VersionedResolver):
            @property
            def processing_version(self):
                return (1, 1)
        class _HermesYaml:
            def roundtrip_yaml(self):
                editor = YAML(typ='rt')
                editor.Resolver = _Yaml11Resolver
                editor.width = 2**31 - 1
                editor.preserve_quotes = True
                editor.allow_unicode = True
                editor.default_flow_style = False
                editor.indent(mapping=2, sequence=4, offset=2)
                return editor
            def safe_load(self, stream):
                return real_yaml.safe_load(stream)
        sys.modules["hermes_yaml"] = _HermesYaml()
        import builtins
        real_import = builtins.__import__
        def _block_yaml(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "yaml" or (isinstance(name, str) and name.startswith("yaml.")):
                raise ModuleNotFoundError("No module named 'yaml'")
            return real_import(name, globals, locals, fromlist, level)
        builtins.__import__ = _block_yaml
        try:
            fallback = base / "fallback.yaml"
            fallback.write_text("personal: keep\n# note\n", encoding="utf-8")
            with patch(__name__ + ".config_path", return_value=fallback), patch.object(
                    sys, "argv", [__file__, "unused-hermes", "python", str(gate), "--pre-only", "--approve"]):
                if main() != 0:
                    print("HERMES WIRE SELFTEST: FAIL - hermes_yaml fallback")
                    return 1
            loaded = real_yaml.safe_load(fallback.read_text(encoding="utf-8"))
            if loaded.get("personal") != "keep" or "rtk_safe_hook.py" not in str(loaded.get("hooks")):
                print("HERMES WIRE SELFTEST: FAIL - hermes_yaml fallback merge")
                return 1
            # Exercise real ruamel node aliases and CRLF comments, not a PyYAML substitute.
            raw = b'# owner comment\r\ncustom: &shared\r\n  pre_tool_call:\r\n    - command: owner-command\r\nhooks: *shared\r\n'
            fallback.write_bytes(raw)
            before = real_yaml.safe_load(raw)
            with patch(__name__ + '.config_path', return_value=fallback), patch.object(
                    sys, 'argv', [__file__, 'unused-hermes', 'python', str(gate), '--pre-only']):
                if main() != 0:
                    return 1
                first = fallback.read_bytes()
                after = real_yaml.safe_load(first)
                if after['custom'] != before['custom'] or b'\r\r\n' in first or not first.startswith(b'# owner comment\r\n'):
                    print('HERMES WIRE SELFTEST: FAIL - YAML alias or comment preservation')
                    return 1
                if main() != 0 or fallback.read_bytes() != first:
                    print('HERMES WIRE SELFTEST: FAIL - roundtrip retry changed bytes')
                    return 1
        finally:
            builtins.__import__ = real_import
            if saved_yaml is not None:
                sys.modules["yaml"] = saved_yaml
            sys.modules.pop("hermes_yaml", None)
    # Text mode used to turn a mixed ruamel dump into one extra blank per
    # preserved CRLF. The encoder must emit a single ending.
    mixed = "a: 1\r\n# note\r\nb: 2\n"
    encoded = _yaml_bytes(mixed, "\r\n")
    if b"\r\r\n" in encoded or encoded.splitlines() != [b"a: 1", b"# note", b"b: 2"]:
        print("HERMES WIRE SELFTEST: FAIL - newline encoder doubled a CRLF break")
        return 1
    logical = _logical_yaml_text(b"a: 1\r\n# note\r\n\r\nb: 2\r\n")
    if "\r" in logical or logical.splitlines() != ["a: 1", "# note", "", "b: 2"]:
        print("HERMES WIRE SELFTEST: FAIL - logical newlines")
        return 1
    try:
        import hermes_yaml as real_roundtrip
    except ImportError:
        real_roundtrip = None
    if real_roundtrip is not None and hasattr(real_roundtrip, "roundtrip_yaml"):
        from io import StringIO
        raw = b"# comment one\r\n# comment two\r\nkey: 1\r\n# tail\r\nother: 2\r\n"
        editor = real_roundtrip.roundtrip_yaml()
        loaded = editor.load(_logical_yaml_text(raw))
        buffer = StringIO()
        editor.dump(loaded, buffer)
        fixed = _yaml_bytes(buffer.getvalue(), "\r\n")
        if b"\r\r\n" in fixed or len(fixed.splitlines()) != len(raw.splitlines()):
            print("HERMES WIRE SELFTEST: FAIL - CRLF round-trip added blank lines")
            return 1
    # Batch mode: each item is wired into its own home exactly as a single call
    # would, and an item that cannot be wired stops the batch with a failure.
    import contextlib
    import io
    import yaml
    from unittest.mock import patch
    with tempfile.TemporaryDirectory(prefix="uabs-hermes-batch-") as root:
        base = Path(root)
        dispatcher, stop_gate = base / "pre_tool_hook.py", base / "completeness_gate.py"
        for script in (dispatcher, stop_gate):
            script.write_text("pass\n", encoding="utf-8")
        homes, items = [base / "home-one", base / "home-two"], []
        for home in homes:
            home.mkdir()
            cfg = home / "config.yaml"
            cfg.write_bytes(b"personal: keep\n")
            items.append({"home": str(home), "argv": [str(dispatcher), "--all-tools", "--pre-only", "--approve", "--config", str(cfg)]})
            items.append({"home": str(home), "argv": [str(stop_gate), "--stop-only", "--approve", "--config", str(cfg)]})
        plan = base / "plan.json"
        plan.write_text(json.dumps(items), encoding="utf-8")
        wrong = base / "wrong.json"
        wrong.write_text(json.dumps([{"home": str(homes[0]), "argv": [
            str(dispatcher), "--pre-only", "--config", str(homes[1] / "config.yaml")]}]), encoding="utf-8")
        saved_argv, saved_home = sys.argv, os.environ.get("HERMES_HOME")
        sys.argv = [saved_argv[0], "hermes", "python", "--batch", str(plan)]
        try:
            with contextlib.redirect_stdout(io.StringIO()), patch("time.sleep"):
                done = batch(plan)
                refused = batch(wrong)
        finally:
            sys.argv = saved_argv
        if done != 0 or refused == 0:
            print(f"HERMES WIRE SELFTEST: FAIL - batch exit codes ({done}, {refused})")
            return 1
        if os.environ.get("HERMES_HOME") != saved_home:
            print("HERMES WIRE SELFTEST: FAIL - batch left HERMES_HOME changed")
            return 1
        for home in homes:
            wired = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
            hooks = wired.get("hooks") or {}
            pre, verify = hooks.get("pre_tool_call") or [], hooks.get("pre_verify") or []
            approvals = json.loads((home / "shell-hooks-allowlist.json").read_text(encoding="utf-8"))["approvals"]
            if (wired.get("personal") != "keep" or len(pre) != 1 or dispatcher.name not in pre[0]["command"]
                    or len(verify) != 1 or stop_gate.name not in verify[0]["command"] or len(approvals) != 2):
                print(f"HERMES WIRE SELFTEST: FAIL - batch result in {home.name}")
                return 1
    print("HERMES WIRE SELFTEST: PASS")
    return 0


def _plain(value):
    """Drop loader-specific node types so a round-trip edit can be compared by value."""
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value


def _indent_style(text: str) -> tuple:
    """(mapping, sequence, offset) as the file already writes block lists.

    The most common key-to-dash distance decides; a file without a block list
    gets Hermes's own writer style (2, 4, 2). Same rule as ponytail_auto.py.
    """
    lines = [line for line in text.split("\n") if line.strip() and not line.lstrip().startswith("#")]
    offsets, mappings = {}, {}
    for index, line in enumerate(lines[:-1]):
        stripped = line.lstrip(" ")
        if stripped.startswith("- ") or not re.match(r"[^\s#][^#]*:\s*$", stripped):
            continue
        indent = len(line) - len(stripped)
        following = lines[index + 1]
        inner = len(following) - len(following.lstrip(" "))
        if following.lstrip(" ").startswith("- ") or following.lstrip(" ") == "-":
            if inner >= indent:
                offsets[inner - indent] = offsets.get(inner - indent, 0) + 1
        elif inner > indent:
            mappings[inner - indent] = mappings.get(inner - indent, 0) + 1
    mapping = max(mappings, key=mappings.get) if mappings else 2
    if not offsets:
        return mapping, 4, 2
    offset = max(offsets, key=offsets.get)
    return mapping, offset + 2, offset


def _logical_yaml_text(raw: bytes) -> str:
    """Strip CR before a round-trip load.

    ruamel keeps the source break inside comment tokens. A CRLF file therefore
    dumps as a mix of ``\\r\\n`` and ``\\n``. Writing that mix in text mode
    turns every preserved ``\\r\\n`` into ``\\r\\r\\n``, which reads back as a
    blank line. One logical newline on the way in keeps the dump clean.
    """
    return raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def _yaml_bytes(text: str, newline: str) -> bytes:
    """Encode YAML with one newline style and no doubled CR."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    return normalized.replace("\n", newline).encode("utf-8")


def batch(plan: Path) -> int:
    """Run many wirings in one process: [{"home": ..., "argv": [gate, flags...]}, ...].

    Starting an interpreter through the Hermes launcher costs about 3 s, and the
    installer wires five gates into every profile: one call per wiring took
    three minutes on a ten-profile machine. Each item runs exactly as its own
    call would (same HERMES_HOME, same arguments, same five attempts); the
    first item that still fails stops the batch with a non-zero exit.
    """
    import time
    try:
        items = json.loads(plan.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        print(f"SKIP: batch plan {plan} is unreadable ({type(exc).__name__}).")
        return 1
    if not isinstance(items, list):
        print(f"SKIP: batch plan {plan} is not a list.")
        return 1
    program, hermes, python = sys.argv[0], sys.argv[1], sys.argv[2]
    saved_argv, saved_home = sys.argv, os.environ.get("HERMES_HOME")
    try:
        for item in items:
            argv = [str(a) for a in item["argv"]]
            os.environ["HERMES_HOME"] = str(item["home"])
            sys.argv = [program, hermes, python, *argv]
            for attempt in range(5):
                if main() == 0:
                    break
                if attempt < 4:
                    time.sleep(1)
            else:
                print(f"FAILED: Hermes hook wiring for {Path(argv[0]).name} in {item['home']}")
                return 1
    finally:
        sys.argv = saved_argv
        if saved_home is None:
            os.environ.pop("HERMES_HOME", None)
        else:
            os.environ["HERMES_HOME"] = saved_home
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    if len(sys.argv) > 4 and sys.argv[3] == "--batch":
        return batch(Path(sys.argv[4]))
    if len(sys.argv) < 4:
        print("usage: hermes_wire.py <hermes-exe> <python-exe> <gate.py> [--remove] [--pre-only|--stop-only] [--approve] [--config <config.yaml>]")
        return 0
    # Hermes's own interpreter ships ruamel as hermes_yaml, not PyYAML. Returning
    # success on that ImportError left the hooks unwired while the installer passed.
    editor = None
    try:
        import yaml
    except ImportError:
        try:
            import hermes_yaml as yaml
        except ImportError:
            print("SKIP: neither PyYAML nor Hermes YAML is available; refusing to edit Hermes config.")
            return 1
        editor = yaml.roundtrip_yaml()
    hermes, python, gate = sys.argv[1], sys.argv[2], sys.argv[3]
    remove = "--remove" in sys.argv
    pre_only = "--pre-only" in sys.argv
    stop_only = "--stop-only" in sys.argv and not pre_only

    global MARKER
    MARKER = Path(gate).name  # only ever touch the entries for THIS gate

    # The installer wires four gates into every profile. It already asked
    # Hermes for the primary config and listed the profile homes, so it passes
    # the path here: asking `hermes config path` again cost about 3 s per call
    # (over two minutes on a ten-profile machine). A passed path is accepted
    # only when it is the config.yaml of the HERMES_HOME this process runs in.
    cfg = None
    if "--config" in sys.argv:
        given = Path(sys.argv[sys.argv.index("--config") + 1])
        home = os.environ.get("HERMES_HOME", "").strip()
        try:
            same_home = bool(home) and given.parent.resolve() == Path(home).resolve()
        except (OSError, ValueError):
            same_home = False
        if given.name == "config.yaml" and given.is_file() and same_home:
            cfg = given
        else:
            print(f"SKIP: --config {given} is not the config.yaml of HERMES_HOME; refusing to edit it.")
            return 1
    if cfg is None:
        cfg = config_path(hermes)
    if cfg is None:
        print("SKIP: could not resolve the Hermes config path.")
        return 1
    if cfg.is_symlink():
        print('SKIP: linked Hermes config must be edited through its owner; refusing to replace the link.')
        return 1

    original_bytes = cfg.read_bytes() if cfg.exists() else b""
    # Keep the file's existing ending when it is consistent. Mixed or LF
    # sources stay LF so a later text-mode write cannot double a CR.
    newline = "\r\n" if b"\r\n" in original_bytes and b"\n" not in original_bytes.replace(b"\r\n", b"") else "\n"
    text = _logical_yaml_text(original_bytes)
    try:
        if editor is None:
            data = yaml.safe_load(text)
        else:
            data = editor.load(text) if text.strip() else {}
        if data is None:
            data = {}
    except Exception as exc:
        print(f"SKIP: {cfg} is not valid YAML ({type(exc).__name__}); refusing to touch it.")
        return 1
    if not isinstance(data, dict):
        print(f"SKIP: {cfg} is not a mapping; refusing to touch it.")
        return 1
    original_data = copy.deepcopy(data)

    hooks = data.get("hooks")
    if hooks is None:
        hooks = {}
    if not isinstance(hooks, dict):
        print("SKIP: existing 'hooks' is not a mapping; refusing to touch it.")
        return 1
    # YAML aliases can share this object with personal settings outside hooks.
    hooks = copy.deepcopy(hooks)
    for event in ('pre_tool_call', 'pre_verify'):
        if hooks.get(event) is not None and not isinstance(hooks[event], list):
            print(f"SKIP: hooks.{event} is not a list; refusing to touch it.")
            return 1

    def place(event: str, wanted) -> None:
        """This gate's one entry for an event, edited where it already sits.

        Stripping and re-appending moved the entry to the end on every call, so
        two gates sharing an event swapped places and each wiring counted as a
        change: every install rewrote every Hermes config for nothing.
        """
        entries = list(hooks.get(event) or [])
        owned = [index for index, e in enumerate(entries)
                 if isinstance(e, dict) and owned_gate_command(e.get("command"), gate)]
        if wanted is None:
            entries = [e for index, e in enumerate(entries) if index not in owned]
        elif owned:
            entries = [e for index, e in enumerate(entries) if index not in owned[1:]]
            if _plain(entries[owned[0]]) != wanted:
                entries[owned[0]] = wanted
        else:
            entries.append(wanted)
        if entries:
            hooks[event] = entries
        else:
            hooks.pop(event, None)

    py = python.replace("\\", "/")
    gt = gate.replace("\\", "/")
    pre_command = f'"{py}" "{gt}" --pre'
    stop_command = f'"{py}" "{gt}" --stop'

    # Forward slashes: they are valid on Windows and survive both YAML
    # quoting and Hermes's shlex.split, where backslashes do not.
    entry = {"command": pre_command, "timeout": 20}
    # A gate that inspects file writes must see every tool, and Hermes's
    # tool names are not something to guess at: omitting the matcher is the
    # documented way to match all of them, and the gate ignores any payload
    # shape it does not recognise anyway.
    if "--all-tools" not in sys.argv:
        entry = {"matcher": "terminal", **entry}
    place("pre_tool_call", None if (remove or stop_only) else entry)
    place("pre_verify", None if (remove or pre_only) else {"command": stop_command, "timeout": 40})

    if hooks:
        data["hooks"] = hooks
    else:
        data.pop("hooks", None)

    if editor is None:
        changed = data != original_data
    else:
        changed = _plain(data) != _plain(original_data)
    if changed:
        if editor is None:
            payload = _yaml_bytes(yaml.safe_dump(data, sort_keys=False, allow_unicode=True,
                                                default_flow_style=False), newline)
        else:
            from io import StringIO
            # Keep the file's own list indentation when a real change is written.
            mapping, sequence, offset = _indent_style(text)
            editor.indent(mapping=mapping, sequence=sequence, offset=offset)
            buffer = StringIO()
            editor.dump(data, buffer)
            payload = _yaml_bytes(buffer.getvalue(), newline)
        if _plain(yaml.safe_load(payload)) != _plain(data):
            print('VERIFY FAILED: YAML serialization changed configuration values.')
            return 1
        if cfg.exists():
            if cfg.read_bytes() != original_bytes:
                print('VERIFY FAILED: Hermes config changed concurrently; retry setup.')
                return 1
            backup = cfg.with_suffix(cfg.suffix + '.bak-gate')
            if not backup.exists():  # keep the first (pre-bundle) copy, never our own output
                backup.write_bytes(original_bytes)
        # Replace only after parsing the complete payload, keeping a byte backup.
        descriptor, temporary = tempfile.mkstemp(prefix=cfg.name + '.', suffix='.tmp', dir=cfg.parent)
        try:
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(payload)
            _replace(temporary, cfg)
        finally:
            Path(temporary).unlink(missing_ok=True)

    # Prove a write round-trips before claiming success. Nothing written means
    # the file still holds the bytes parsed above, which already equal `data`.
    check = yaml.safe_load(cfg.read_text(encoding="utf-8")) if (changed and cfg.exists()) else data
    ok = isinstance(check, dict) and _plain(check) == _plain(data)
    approve = "--approve" in sys.argv and not remove
    approval_ok = True
    if approve or remove:
        # A stop-only gate's old pre_tool_call approval goes with its entry.
        approval_ok = update_allowlist(cfg, pre_command, Path(gate), "pre_tool_call",
                                       approve=approve and not stop_only)
        if not pre_only:
            approval_ok = update_allowlist(cfg, stop_command, Path(gate), "pre_verify", approve=approve) and approval_ok
    ok = ok and approval_ok
    print(f"{'removed from' if remove else 'wired into'} {cfg}: {'OK' if ok else 'VERIFY FAILED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
