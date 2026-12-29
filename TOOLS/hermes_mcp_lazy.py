#!/usr/bin/env python3
"""Prove, or report on, the on-demand start of the bundle's MCP servers in Hermes.

    hermes_mcp_lazy.py --prove [--versions toolbox=1.0.9,headroom=0.46.0]
        run inside Hermes' own Python by the installer: plays one server's whole
        life in a throwaway home and writes the proof beside the installed
        uabs_hermes_mcp_shim.py only when every step held
    hermes_mcp_lazy.py --status [--home DIR] [--json]
        plain Python, read-only: is it active for the installed Hermes?

The steps: start from an old cached tool list without a process, answer the
first call, sleep when idle, keep the tools through later discovery passes, wake
again, follow a config edit, and disappear when the entry is removed.

Exit codes: 0 proved, or status read; 1 a step failed (the shim stays inactive).
"""
import argparse
import datetime
import json
import os
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager

SHIM = "uabs_hermes_mcp_shim"
MARK = "UABS_HERMES_MCP_PROOF="
SERVER = r'''
import json, os, sys
with open(os.environ["UABS_PROBE_LOG"], "a", encoding="utf-8") as log:
    log.write("start\n")
TOOLS = [{"name": n, "description": n, "inputSchema": {"type": "object", "properties": {}}} for n in ("echo", "pid")]
for line in sys.stdin:
    try:
        message = json.loads(line)
    except ValueError:
        continue
    number, method = message.get("id"), message.get("method")
    if number is None:
        continue
    reply = {"jsonrpc": "2.0", "id": number}
    if method == "initialize":
        reply["result"] = {"protocolVersion": message["params"]["protocolVersion"], "capabilities": {"tools": {}},
                           "serverInfo": {"name": "probe", "version": "1"}}
    elif method == "tools/list":
        reply["result"] = {"tools": TOOLS}
    elif method == "tools/call":
        reply["result"] = {"content": [{"type": "text", "text": str(os.getpid())}]}
    elif method == "ping":
        reply["result"] = {}
    else:
        reply["error"] = {"code": -32601, "message": "Method not found"}
    sys.stdout.write(json.dumps(reply) + "\n")
    sys.stdout.flush()
'''


class StepFailed(Exception):
    pass


def need(condition, step, detail=""):
    if not condition:
        raise StepFailed(step + (": " + str(detail) if detail else ""))


def play(root):
    """One server's life under Hermes' own code. Raises StepFailed naming the first step that did not hold."""
    from hermes_constants import get_hermes_home, reset_hermes_home_override, set_hermes_home_override
    from pathlib import Path

    need(os.path.normcase(os.path.realpath(str(get_hermes_home()))) == os.path.normcase(os.path.realpath(root)),
         "Hermes did not take the throwaway home")
    from agent.secret_scope import set_multiplex_active
    set_multiplex_active(True)          # the state of a host that serves several profiles
    import tools.mcp.manager as manager
    need(getattr(manager, "_uabs_mcp_shim", None) == "prove", "the shim is not loaded",
         getattr(manager, "_uabs_mcp_shim", "no .pth hook ran"))
    from tools.mcp.models import _resolve_server_key, get_runtime_store
    from tools.mcp.runtime import shutdown_mcp_servers
    from tools.mcp.schema import config_fingerprint, write_cache_entry
    from tools.registry import registry

    home = Path(root) / "profiles" / "probe"
    home.mkdir(parents=True)
    log = Path(root) / "starts.log"
    script = Path(root) / "uabs_mcp_probe_server.py"
    script.write_text(SERVER, encoding="utf-8")
    entry = {"command": sys.executable, "args": ["-B", str(script)], "env": {"UABS_PROBE_LOG": str(log)},
             "idle_timeout_seconds": 2}

    def write(servers):
        # A second apart: Hermes notices an edit by the file's time stamp.
        time.sleep(1.1)
        (home / "config.yaml").write_text(json.dumps({"mcp_servers": servers}), encoding="utf-8")

    def starts():
        return len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0

    def names():
        return sorted(name.rsplit("__", 1)[-1] for name in registry.get_tool_names_for_toolset("mcp-probe"))

    def call():
        tool = registry.get_entry("mcp__probe__pid")
        need(tool is not None, "the tool is registered")
        answer = tool.handler({})
        answer = answer if isinstance(answer, dict) else json.loads(answer)
        return str(answer.get("result", answer))

    @contextmanager
    def scope():
        token = set_hermes_home_override(home)
        try:
            yield
        finally:
            reset_hermes_home_override(token)

    listed = [{"name": name, "description": name, "inputSchema": {"type": "object", "properties": {}}} for name in ("echo", "pid")]
    write({"probe": entry})
    try:
        with scope():
            write_cache_entry("probe", config_fingerprint(entry), tools=listed)
            cache = home / "cache" / "mcp_schema_cache.json"
            stored = json.loads(cache.read_text(encoding="utf-8"))
            stored["probe"].update(ttl_ms=0, written_at=time.time() - 86400)
            cache.write_text(json.dumps(stored), encoding="utf-8")

            manager.discover_mcp_tools()
            need(names() == ["echo", "pid"] and starts() == 0, "a day-old list registers without a process", (names(), starts()))
            need(call().isdigit() and starts() == 1, "the first call starts the server", starts())
            server = get_runtime_store().servers[_resolve_server_key("probe")]
            limit = time.monotonic() + 30
            while not server._is_recycled_stdio() and time.monotonic() < limit:
                time.sleep(0.2)
            need(server._is_recycled_stdio(), "an idle server goes to sleep")
            for _ in range(2):
                manager.discover_mcp_tools()
                manager.reconcile_mcp_servers_with_config()
            need(names() == ["echo", "pid"] and starts() == 1, "a sleeping server keeps its tools", (names(), starts()))
            need(call().isdigit() and starts() == 2, "the next call wakes it", starts())
            write({"probe": dict(entry, tools={"exclude": ["echo"]})})
            manager.reconcile_mcp_servers_with_config()
            manager.discover_mcp_tools()
            need(names() == ["pid"], "a config edit is followed", names())
            write({})
            manager.reconcile_mcp_servers_with_config()
            need(names() == [], "a removed entry takes its tools along", names())
    finally:
        shutdown_mcp_servers()


def forget_changed(hermes_home, before, now):
    """Drop cached tool lists of servers whose package changed: their command line carries no version."""
    changed = {name for name, version in now.items() if before.get(name) not in (None, version)}
    profiles = os.path.join(hermes_home, "profiles")
    homes = [hermes_home] + ([os.path.join(profiles, n) for n in os.listdir(profiles)] if os.path.isdir(profiles) else [])
    cleared = 0
    for home in homes if changed else []:
        path = os.path.join(home, "cache", "mcp_schema_cache.json")
        try:
            with open(path, encoding="utf-8-sig") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        kept = {name: value for name, value in data.items() if name not in changed}
        if len(kept) != len(data):
            write_json(path, kept)
            cleared += 1
    return sorted(changed), cleared


def write_json(path, data):
    temp = path + ".uabs.tmp"
    with open(temp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1)
        handle.write("\n")
    os.replace(temp, path)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def prove(versions):
    real_home = os.environ.get("HERMES_HOME") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "hermes")
    root = tempfile.mkdtemp(prefix="uabs-hermes-mcp-")
    os.environ.update(HERMES_HOME=root, UABS_HERMES_MCP_SHIM="prove", PYTHONDONTWRITEBYTECODE="1")
    sys.dont_write_bytecode = True
    try:
        shim = sys.modules.get(SHIM)
        need(shim is not None, "Hermes did not load the shim at start (its .pth file did not run)")
        import tools.mcp
        now = shim.fingerprint(list(tools.mcp.__path__)[0])
        old = read_json(shim.PROOF)
        result = {"ok": True, "fingerprint": now, "versions": versions or old.get("versions", {}), "reused": True}
        if not (old.get("ok") is True and old.get("fingerprint") == now):
            cwd = os.getcwd()
            os.chdir(root)
            try:
                play(root)
            finally:
                os.chdir(cwd)
            result.update(reused=False, proved=datetime.date.today().isoformat())
        else:
            result["proved"] = old.get("proved")
        result["refreshed"] = forget_changed(real_home, old.get("versions", {}), result["versions"])[0]
        write_json(shim.PROOF, {key: result[key] for key in ("ok", "fingerprint", "versions", "proved")})
    except Exception as exc:  # any surprise means: not proved
        result = {"ok": False, "why": "%s: %s" % (type(exc).__name__, exc)}
        module = sys.modules.get(SHIM)
        if module and os.path.isfile(module.PROOF):
            os.remove(module.PROOF)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print(MARK + json.dumps(result))
    return 0 if result["ok"] else 1


def status(home):
    """active | inactive | absent | unknown, from files alone."""
    import glob
    import importlib.util

    source = os.path.join(home, "hermes-agent", "tools", "mcp")
    found = sorted(glob.glob(os.path.join(glob.escape(home), "installs", "*", "environments", "*", "venv", "Lib", "site-packages", SHIM + ".py"))
                   + glob.glob(os.path.join(glob.escape(home), "hermes-agent", "venv", "Lib", "site-packages", SHIM + ".py")),
                   key=os.path.getmtime)
    if not os.path.isdir(source):
        return {"state": "unknown", "why": "this Hermes keeps its sources elsewhere"}
    if not found:
        return {"state": "absent", "why": "not installed in the current Hermes environment"}
    spec = importlib.util.spec_from_file_location("uabs_shim_status", found[-1])
    shim = importlib.util.module_from_spec(spec)
    finders = list(sys.meta_path)
    spec.loader.exec_module(shim)
    sys.meta_path[:] = finders
    state = shim.mode(source)
    return {"state": "active" if state == "on" else "inactive", "why": state, "shim": found[-1], "proved": read_json(shim.PROOF).get("proved")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--prove", action="store_true")
    what.add_argument("--status", action="store_true")
    parser.add_argument("--versions", default="", help="name=version pairs, comma separated")
    parser.add_argument("--home", default=os.path.join(os.environ.get("LOCALAPPDATA", ""), "hermes"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.prove:
        return prove(dict(pair.split("=", 1) for pair in args.versions.split(",") if "=" in pair))
    result = status(args.home)
    print(json.dumps(result) if args.json else "Hermes MCP start on demand: %s (%s)" % (result["state"], result["why"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
