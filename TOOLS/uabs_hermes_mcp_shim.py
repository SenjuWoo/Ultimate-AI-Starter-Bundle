"""Start the bundle's MCP servers in Hermes on first use, not in every profile at once.

Opening Hermes with ten profiles started 197 child processes (5.3 GB), most of
them copies of three small servers. Hermes has `lazy: true` for this, but two
open defects make it useless with several profiles (checked in Hermes 1.1.2):

1. A server that sends no list lifetime is stored with lifetime 0, so its cached
   tool list always counts as expired and it starts eagerly anyway.
2. A later discovery pass takes "no live session" for "gone" and drops the tools
   of a server that was never started or was put to sleep.

This module fixes both in memory and marks only the bundle's own servers lazy,
also in memory: no config file is changed, so removing the module (or a Hermes
update that replaces its environment) simply brings the old behaviour back.

It does nothing until `hermes_mcp_lazy.py --prove` has run a full life cycle
against these exact Hermes sources and written the proof beside this file. A
Hermes update changes the sources, the proof no longer matches, and Hermes runs
unpatched until the next bundle install proves it again.

UABS_HERMES_MCP_SHIM=0 switches it off. A `lazy` or `idle_timeout_seconds` value
in config.yaml always wins. Loaded by uabs_hermes_mcp_shim.pth in Hermes' own
site-packages, so only the standard library is imported here.
"""
import contextvars
import functools
import hashlib
import importlib.machinery
import inspect
import json
import os
import sys

PROOF = os.path.splitext(os.path.abspath(__file__))[0] + ".json"
SOURCES = ("connection.py", "handlers.py", "manager.py", "models.py", "runtime.py", "schema.py", "transport.py")
# Launches the bundle writes, looked up in "command args".
OURS = ("context7-mcp", "headroom", "uabs-toolbox", "github-mcp-server", "mcp-for-blender", "mcp-for-unity",
        "serena", "codebase-memory-mcp", "housecarl-mcp", "godot-mcp", "@playwright/mcp", "chrome-devtools-mcp")
PROBE = "uabs_mcp_probe_server.py"
# context7 keeps no state between calls; the others hold a live editor, browser or stored originals.
IDLE = {"context7-mcp": 1800}
_PASS = contextvars.ContextVar("uabs_mcp_discovery_pass", default=None)


def fingerprint(folder):
    """One hash over the Hermes files this module depends on and the module itself."""
    digest = hashlib.sha256()
    for path in [os.path.join(folder, name) for name in SOURCES] + [os.path.abspath(__file__)]:
        with open(path, "rb") as handle:
            digest.update(hashlib.sha256(handle.read()).digest())
    return digest.hexdigest()


def mode(folder):
    """'on', 'prove', 'off' (switched off) or 'unproven'."""
    wanted = os.environ.get("UABS_HERMES_MCP_SHIM", "").strip().lower()
    if wanted in ("0", "off", "false", "no"):
        return "off"
    if wanted == "prove":
        return "prove"
    try:
        with open(PROOF, encoding="utf-8") as handle:
            proof = json.load(handle)
        return "on" if proof.get("ok") is True and proof.get("fingerprint") == fingerprint(folder) else "unproven"
    except (OSError, ValueError, AttributeError):
        return "unproven"


def _source(function):
    try:
        return inspect.getsource(function)
    except (OSError, TypeError):
        return ""


def patch_expiry(schema):
    """A lazy server may register from an expired list: the entry still matches the command and
    arguments, and the first call connects and refreshes it."""
    original = schema.get_cached_entry
    if "ttl_ms" not in _source(original):
        return False

    @functools.wraps(original)
    def cached(server_name, config_fingerprint):
        entry = original(server_name, config_fingerprint)
        if entry is None:
            with schema._cache_lock:
                stored = schema._load_all().get(server_name)
            if isinstance(stored, dict) and stored.get("fingerprint") == config_fingerprint and stored.get("tools"):
                entry = stored
        return entry

    schema.get_cached_entry = cached
    return True


def patch_pass(handlers, manager, models):
    """A discovery pass keeps the tools of a server that sleeps or was not started yet."""
    original = handlers._register_connected_into_current_scope
    remove = handlers._remove_server_scope
    if "_remove_server_scope(key, scope)" not in _source(original) or "lazy_configs" in _source(original):
        return False
    store = models.get_runtime_store()

    def dormant(key, scope, servers):
        name = models._key_name(key)
        config = servers.get(name)
        if config is None or not models.mcp_server_enabled(config) or models._key_scope(key) != scope:
            return False
        with store.lock:
            server, lazy = store.servers.get(key), store.lazy_configs.get(key)
        if server is None and lazy is not None:
            spec = models.ServerSpec.from_config
            if spec(name, lazy) == spec(name, config):
                return True
            manager._forget_lazy_server(key)  # a changed entry registers again on the next pass
            return False
        return bool(server is not None and server._is_recycled_stdio()
                    and handlers._same_server_route(server, config, cross_profile=False, resolved_identity=None))

    @functools.wraps(remove)
    def remove_unless_dormant(key, scope):
        servers = _PASS.get()
        if servers is None or not dormant(key, scope, servers):
            remove(key, scope)

    @functools.wraps(original)
    def register(servers):
        token = _PASS.set(servers)
        try:
            return original(servers)
        finally:
            _PASS.reset(token)

    handlers._remove_server_scope = remove_unless_dormant
    handlers._register_connected_into_current_scope = register
    return True


def patch_reconnect(manager):
    """Newer Hermes (2027-01-02 sources): a discovery pass must not wake a sleeping bundle server.

    Hermes now reconnects any known server whose session is None before deciding what is new,
    which includes a stdio server it put to sleep for being idle. Only a tool call should wake
    that one. The wrapper marks the current pass (so every bundle config here is lazy) and
    skips the reconnect signal for a recycled server the pass already marked lazy.
    """
    select = getattr(manager, "_select_new_servers", None)
    if select is None or "stale_cached" not in _source(select):
        return False
    from tools.mcp import runtime as runtime
    original_signal = runtime._signal_reconnect
    if getattr(original_signal, "_uabs_dormant", False):
        return False

    @functools.wraps(original_signal)
    def signal(server):
        servers = _PASS.get()
        if servers:
            config = servers.get(getattr(server, "name", None))
            recycled = getattr(server, "_is_recycled_stdio", None)
            if isinstance(config, dict) and config.get("lazy") and callable(recycled) and recycled():
                return True
        return original_signal(server)

    signal._uabs_dormant = True
    runtime._signal_reconnect = signal

    @functools.wraps(select)
    def wrapped(servers):
        token = _PASS.set(servers)
        try:
            return select(servers)
        finally:
            _PASS.reset(token)

    manager._select_new_servers = wrapped
    return True


def mark(servers, tokens):
    """The config with `lazy` (and an idle limit) on the bundle's own stdio servers."""
    out = {}
    for name, config in servers.items():
        out[name] = config
        if not isinstance(config, dict) or not config.get("command") or "lazy" in config or config.get("events"):
            continue
        args = config.get("args")
        launch = " ".join([str(config["command"])] + [str(arg) for arg in (args if isinstance(args, (list, tuple)) else [])])
        found = [token for token in tokens if token.lower() in launch.lower()]
        if found:
            out[name] = dict(config, lazy=True)
            if found[0] in IDLE:
                out[name].setdefault("idle_timeout_seconds", IDLE[found[0]])
    return out


def patch_loader(transport, tokens):
    original = transport._load_mcp_config

    @functools.wraps(original)
    def load():
        return mark(original(), tokens)

    transport._load_mcp_config = load


def install(manager):
    """Patch once; a failure before the last line leaves servers eager, as Hermes ships them."""
    if getattr(manager, "_uabs_mcp_shim", None):
        return manager._uabs_mcp_shim
    state = mode(os.path.dirname(os.path.abspath(manager.__file__)))
    if state in ("on", "prove"):
        import tools.mcp.handlers as handlers
        import tools.mcp.models as models
        import tools.mcp.schema as schema
        import tools.mcp.transport as transport

        patch_expiry(schema)
        patch_pass(handlers, manager, models)
        patch_reconnect(manager)
        patch_loader(transport, OURS + ((PROBE,) if state == "prove" else ()))
    manager._uabs_mcp_shim = state
    return state


class _UabsMcpFinder:
    """Runs install() right after tools.mcp.manager is imported (it imports the other modules itself)."""

    def find_spec(self, fullname, path=None, target=None):
        if fullname != "tools.mcp.manager":
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.loader is None:
            return None
        run = spec.loader.exec_module

        def exec_module(module):
            run(module)
            try:
                install(module)
            except Exception as exc:  # Hermes must start whatever happens here
                module._uabs_mcp_shim = "failed: %s: %s" % (type(exc).__name__, exc)

        try:
            spec.loader.exec_module = exec_module
        except (AttributeError, TypeError):
            return None
        return spec


if not any(type(finder).__name__ == "_UabsMcpFinder" for finder in sys.meta_path):
    sys.meta_path.insert(0, _UabsMcpFinder())
