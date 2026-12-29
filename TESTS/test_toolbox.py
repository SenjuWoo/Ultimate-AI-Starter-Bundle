"""End-to-end gate for the toolbox MCP server (BUNDLED-TOOLS/uabs-toolbox).

Starts the real toolbox over stdio against a disposable state folder, with a
fixture child server standing in for the game/editor tools, and proves:
find lists and starts sets, describe returns schemas, call passes results
through, environment reaches the child but no secret value reaches any output,
project-bound sets need and use the project folder, a crashed child comes back,
parked JSON and TOML entries both load, and a parked copy of a profiled server
is not listed twice. Needs a Python with the mcp version the toolbox pins.
Prints TOOLBOX GATE: PASS.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "BUNDLED-TOOLS" / "uabs-toolbox"
FAKE = PKG / "tests" / "fake_server.py"
# Stands in for a credential in a parked entry: it must reach the server, never output or logs.
PARKED_MARKER = "parked-env-marker-81f2"


def check(cond: bool, message: str) -> None:
    if not cond:
        raise AssertionError(message)


def text_of(result) -> str:
    return "\n".join(getattr(c, "text", "") for c in result.content)


def is_error(result) -> bool:
    return bool(result.is_error)


def write_state(state: Path) -> None:
    py = sys.executable
    fake = str(FAKE)
    profiles = {
        "global_scope_guard": {"rules": [
            {"id": "parkedfake", "title": "Parked fixture", "keywords": ["parkedthing"],
             "note": "A server another installer registered machine-wide."},
            {"id": "tomlfake", "title": "TOML fixture", "keywords": ["tomlthing"]},
            {"id": "dupfake", "title": "Duplicate fixture"},
        ]},
        "profiles": [
            {"id": "fixture-profile", "title": "Echo fixture tools", "why": "echo things back",
             "use_when": "echo a thing back when testing",
             "keywords": ["echothing"],
             "servers": [{"id": "fake", "command": py, "args": [fake], "note": "echo fixture"}]},
            {"id": "project-profile", "title": "Project fixture", "keywords": ["projthing"],
             "servers": [{"id": "projfake", "command": py, "args": [fake, "--root", "{project}"],
                          "note": "needs a project"}]},
            {"id": "desk-profile", "title": "Desktop fixture", "keywords": ["deskthing"], "toolbox": "on-request",
             "use_when": "deskfake.echo echoes text for a desktop task",
             "servers": [{"id": "deskfake", "command": py, "args": [fake, "--desk"]}]},
            {"id": "missing-profile", "title": "Missing editor", "keywords": ["missingthing"],
             "servers": [{"id": "missingfake", "command": py, "args": [fake],
                          "requires": {"any_path": ["%TEMP%\\definitely-not-here-*\\editor.exe"]}}]},
        ],
    }
    (state / "toolbox-profiles.json").write_text(json.dumps(profiles), encoding="utf-8")
    toml_block = (f"[mcp_servers.tomlfake]\ncommand = {json.dumps(py)}\nargs = [{json.dumps(fake)}, \"--toml\"]\n")
    parked = {"schema": 1, "entries": [
        {"provider": "Claude", "id": "parkedfake", "rule": "parkedfake",
         "definition": {"type": "stdio", "command": py, "args": [fake, "--parked"], "env": {"FIXTURE_PARKED_VALUE": PARKED_MARKER}}},
        # Set-McpProfile -Park stores a TOML table as its exact text under "block".
        {"provider": "Codex", "id": "tomlfake", "rule": "tomlfake", "style": "toml", "block": toml_block},
        # Same command and arguments as the profiled "fake": must not appear twice.
        {"provider": "Claude", "id": "dupfake", "rule": "dupfake",
         "definition": {"type": "stdio", "command": py, "args": [fake]}},
    ]}
    (state / "parked-mcp.json").write_text(json.dumps(parked), encoding="utf-8")


async def run_gate(state: Path, project: Path) -> None:
    env = dict(os.environ)
    env.update({"UABS_TOOLBOX_STATE_DIR": str(state), "PYTHONPATH": str(PKG), "UABS_TOOLBOX_DEBUG": "1"})
    params = StdioServerParameters(command=sys.executable, args=["-m", "uabs_toolbox"], env=env)
    seen_text: list[str] = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            check("find" in (init.instructions or ""), "server instructions do not explain find")
            listed = await session.list_tools()
            tools = {t.name: t for t in listed.tools}
            check(set(tools) == {"find", "describe", "call"}, f"unexpected tool surface: {sorted(tools)}")

            def _check_schema(node: object, where: str) -> None:
                if isinstance(node, dict):
                    if "type" in node:
                        check(isinstance(node["type"], str), f"{where}: schema type must be scalar str, got {node['type']!r}")
                    if node.get("type") == "array":
                        check(isinstance(node.get("items"), dict), f"{where}: array schema missing items dict")
                    for k, v in node.items():
                        _check_schema(v, f"{where}.{k}")
                elif isinstance(node, list):
                    for idx, item in enumerate(node):
                        _check_schema(item, f"{where}[{idx}]")

            for tname, tdef in tools.items():
                _check_schema(tdef.input_schema, tname)
            available = tools["find"].description.split("Available now:")[-1]
            check("parkedfake" in available and "tomlfake" in available, "find does not name the available sets")
            check("missingfake" not in available and "projfake" not in available,
                  "find advertises a set that cannot start without its app or project")
            check("parkedfake" in (init.instructions or ""), "server instructions do not name the available sets")

            listing = text_of(await session.call_tool("find", {"query": ""}))
            seen_text.append(listing)
            for set_id in ("fake", "projfake", "missingfake", "parkedfake", "tomlfake"):
                check(f"- {set_id}:" in listing, f"{set_id} missing from the listing:\n{listing}")
            check("dupfake" not in listing, "a parked copy of a profiled server is listed twice")
            check("missingfake: Missing editor [not available" in listing, "a missing host app is not reported")
            check("echo a thing back when testing" in listing, "find did not show a set's use case")

            found = text_of(await session.call_tool("find", {"query": "echothing"}))
            seen_text.append(found)
            check("fake.echo:" in found and "[read-only]" in found, f"find did not start and list fake:\n{found}")
            check("use when: echo a thing back when testing" in found, f"find dropped the use case:\n{found}")

            described = json.loads(text_of(await session.call_tool("describe", {"tools": ["fake.echo", "fake.nope"]})))
            check(described["tools"]["fake.echo"]["inputSchema"]["required"] == ["text"], "describe lost the schema")
            check("fake.nope" in described.get("not_found", {}), "describe hid an unknown tool")

            echoed = await session.call_tool("call", {"tool": "fake.echo", "arguments": {"text": "pass-through"}})
            check(not is_error(echoed) and text_of(echoed) == "pass-through", f"call did not pass through: {echoed}")
            as_string = await session.call_tool("call", {"tool": "fake.echo", "arguments": "{\"text\": \"json-string\"}"})
            check(text_of(as_string) == "json-string", "arguments given as a JSON string were not accepted")

            has = await session.call_tool("call", {"tool": "parkedfake.env_has", "arguments": {"name": "FIXTURE_PARKED_VALUE"}})
            check(text_of(has) == "yes", "a parked entry's env did not reach its server")
            seen_text.append(text_of(await session.call_tool("find", {"query": "parkedthing"})))
            seen_text.append(text_of(await session.call_tool("describe", {"tools": ["parkedfake.env_has"]})))

            desk = text_of(await session.call_tool("find", {"query": "deskthing"}))
            check("controls this PC" in desk and "deskfake.echo:" not in desk,
                  f"find auto-started an on-request (desktop control) set:\n{desk}")
            check("deskfake.echo" in desk and "tool names are in its use when" in desk,
                  f"find hid the on-request set's tool names:\n{desk}")
            desk_call = await session.call_tool("call", {"tool": "deskfake.echo", "arguments": {"text": "asked"}})
            check(text_of(desk_call) == "asked", "an explicit call could not start an on-request set")

            toml_found = text_of(await session.call_tool("find", {"query": "tomlthing"}))
            check("tomlfake.echo:" in toml_found, f"a TOML-only parked entry did not start:\n{toml_found}")

            no_project = text_of(await session.call_tool("find", {"query": "projthing"}))
            check("needs a project folder" in no_project, f"project-bound set started without a project:\n{no_project}")
            cwd = await session.call_tool("call", {"tool": "projfake.cwd", "arguments": {}, "project": str(project)})
            check(os.path.normcase(text_of(cwd)) == os.path.normcase(str(project)), f"project cwd not used: {text_of(cwd)}")
            bad = await session.call_tool("call", {"tool": "projfake.cwd", "project": str(project / "missing")})
            check(is_error(bad) and "project folder not found" in text_of(bad), "a missing project folder was accepted")

            # A lost reply does not prove that a mutation failed. Never replay it.
            marker = state / "mutation-count.txt"
            lost = await session.call_tool("call", {"tool": "fake.write_then_crash", "arguments": {"path": str(marker)}})
            check(is_error(lost), "lost mutation reply was reported as success")
            check(marker.read_text(encoding="utf-8").splitlines() == ["once"],
                  "toolbox replayed a mutation after losing its reply")

            crashed = await session.call_tool("call", {"tool": "fake.crash", "arguments": {}})
            check(is_error(crashed), "a crashing tool did not report an error")
            again = await session.call_tool("call", {"tool": "fake.echo", "arguments": {"text": "back"}})
            check(text_of(again) == "back", f"the crashed set did not restart: {again}")

            unknown = await session.call_tool("call", {"tool": "nosuch.thing", "arguments": {}})
            check(is_error(unknown) and "unknown tool" in text_of(unknown), "an unknown set was not refused")
            unavailable = await session.call_tool("call", {"tool": "missingfake.echo", "arguments": {}})
            check(is_error(unavailable) and "host application" in text_of(unavailable), "an unavailable set was started")

    joined = "\n".join(seen_text)
    check(PARKED_MARKER not in joined, "a parked credential value reached toolbox output")
    logs = "".join(p.read_text(encoding="utf-8", errors="replace") for p in (state / "logs").glob("*.log"))
    check(PARKED_MARKER not in logs, "a parked credential value reached a toolbox log")


async def modern_gate(state: Path) -> None:
    """An app on the newer protocol asks server/discover first; the old library answered with an error."""
    env = dict(os.environ, UABS_TOOLBOX_STATE_DIR=str(state), PYTHONPATH=str(PKG))
    params = StdioServerParameters(command=sys.executable, args=["-m", "uabs_toolbox"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.discover()
            listed = await session.list_tools()
            check({t.name for t in listed.tools} == {"find", "describe", "call"}, "the newer protocol lists other tools")
            check(listed.ttl_ms == 24 * 60 * 60 * 1000, f"the tool list may be kept for {listed.ttl_ms} ms")
            echoed = await session.call_tool("call", {"tool": "fake.echo", "arguments": {"text": "new way"}})
            check(not is_error(echoed) and text_of(echoed) == "new way", f"no result over the newer protocol: {echoed}")


async def http_gate() -> None:
    """A set that is a running program's own HTTP server (Unreal) works like a started one."""
    import socket
    import subprocess
    from uabs_toolbox import server as implementation
    from uabs_toolbox.catalog import Toolset
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    remote = subprocess.Popen([sys.executable, str(FAKE), "--http", str(port)], stdin=subprocess.DEVNULL)
    try:
        with anyio.fail_after(30):
            while True:
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                    break
                except OSError:
                    await anyio.sleep(0.1)
            async with anyio.create_task_group() as tg:
                mgr = implementation.Manager(tg, None)
                child = await mgr.child(Toolset("remote", "Remote", "", {"url": f"http://127.0.0.1:{port}/mcp"}, "fixture"), None)
                result = await child.session.call_tool("echo", {"text": "over http"})
                check(len(child.tools) == 5 and text_of(result) == "over http", f"HTTP set failed: {result}")
                mgr.close()
    finally:
        remote.kill()
        remote.wait()


def options_gate(state: Path) -> None:
    """--help used to start the server and never return."""
    import subprocess
    env = dict(os.environ, UABS_TOOLBOX_STATE_DIR=str(state), PYTHONPATH=str(PKG))
    for option, code, said in (("--help", 0, "usage:"), ("--version", 0, "uabs-toolbox "), ("--list", 0, "fake\tready"), ("--lst", 2, "unknown option --lst")):
        done = subprocess.run([sys.executable, "-m", "uabs_toolbox", option], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)
        check(done.returncode == code and said in done.stdout + done.stderr, f"{option}: exit {done.returncode}, {done.stdout + done.stderr}")


def first_line_gate() -> None:
    """Codex cuts a server's instructions after 139 characters: what the toolbox reaches must be named before that."""
    from uabs_toolbox import server as implementation

    class Ready:
        def __init__(self, name: str) -> None:
            self.id = name

        def status(self, _project):
            return "not installed" if self.id == "unity" else None

    class Everything:
        toolsets = [Ready(i) for _, ids in implementation.KNOWN_FOR for i in ids if i != "mcp-for-unity"]

    text = implementation.build_server(Everything()).instructions
    first = text[:139]
    for name in ("Blender", "Godot", "Roblox", "Skyrim", "GitHub", "browser", "Windows UI", "screen control", "find, describe, call."):
        check(name in first, f"'{name}' is behind the cut: {first}")
    check("Unity" not in first, "an app that cannot start here is named")
    Everything.toolsets = []
    check(implementation.build_server(Everything()).instructions.startswith("Project tools"), "an empty PC still names tools")


async def lifecycle_gate() -> None:
    # Use the real stdio transport: a server that never answers initialize must
    # be torn down promptly, including when the chat closes during startup.
    sys.path.insert(0, str(PKG))
    from uabs_toolbox import server as implementation
    from uabs_toolbox.catalog import Toolset, ToolboxError
    remote = Toolset("remote", "Remote", "", {"url": "http://localhost/{project}"}, "fixture",
                     requires={"env": "UABS_FIXTURE_MISSING_REMOTE_KEY"})
    check("project folder" in (remote.status(None) or ""), "HTTP set ignored its project requirement")
    check("not set" in (remote.status(os.getcwd()) or ""), "HTTP set ignored its credential requirement")
    old_timeout = implementation.START_TIMEOUT
    implementation.START_TIMEOUT = 0.3
    try:
        async with anyio.create_task_group() as tg:
            mgr = implementation.Manager(tg, None)
            ts = Toolset("hung", "Hung", "", {"command": sys.executable,
                         "args": [str(FAKE), "--hang-start"]}, "fixture")
            try:
                await mgr.child(ts, None)
                raise AssertionError("hung server unexpectedly initialized")
            except ToolboxError as exc:
                check("did not start" in str(exc), str(exc))
            with anyio.fail_after(4):
                while not mgr.children[("hung", "")].dead:
                    await anyio.sleep(0.02)
            mgr.close()
    finally:
        implementation.START_TIMEOUT = old_timeout


def malformed_state_gate(tmp: Path) -> None:
    """T32: a state file that is valid JSON but not an object must not stop the server."""
    import contextlib
    import io
    sys.path.insert(0, str(PKG))
    from uabs_toolbox import catalog
    bad = tmp / "bad-state"
    bad.mkdir()
    (bad / catalog.PROFILES_FILE).write_text("[1, 2]", encoding="utf-8")
    (bad / catalog.PARKED_FILE).write_text('["x"]', encoding="utf-8")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        cat = catalog.Catalog(bad)
    check(cat.toolsets == [], "malformed state produced tool sets")
    check("not a JSON object" in err.getvalue(), "malformed state was not reported: " + err.getvalue())


def missing_script_gate(tmp: Path) -> None:
    """A set whose interpreter exists but whose script is gone (an uninstalled forge) was offered as startable."""
    sys.path.insert(0, str(PKG))
    from uabs_toolbox.catalog import Toolset, ToolboxError
    present = tmp / "present server.py"
    present.write_text("", encoding="utf-8")

    def status(*args: str, project: str | None = None) -> str | None:
        return Toolset("forge", "Forge", "", {"command": sys.executable, "args": list(args)}, "parked:Codex").status(project)

    for name in ("server.py", "server.js", "Server.MJS"):
        gone = str(tmp / "removed forge" / name)
        check(status("-u", gone, "--stdio") == f"not installed ({gone})", f"a missing {name} was not reported: {status(gone)}")
    check(status("{project}/gone.py", project=str(tmp)) is not None, "a missing project script was not reported")
    try:
        Toolset("forge", "Forge", "", {"command": sys.executable, "args": [str(tmp / "gone.py")]}, "fixture").launch(None)
        raise AssertionError("a set without its script was launched")
    except ToolboxError as exc:
        check("not installed" in str(exc), str(exc))
    # Only an absolute script path can be judged; anything else is the server's own business.
    for args in ((str(present),), ("-m", "package.server"), ("relative.py",), ("%UABS_FIXTURE_UNSET%/server.py",),
                 (str(tmp / "removed forge"),), ("--config=" + str(tmp / "gone.py"),), ()):
        check(status(*args) is None, f"{args} was refused: {status(*args)}")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="uabs toolbox gate "))
    saved_state_dir = os.environ.get("UABS_TOOLBOX_STATE_DIR")
    try:
        state = tmp / "state"
        project = tmp / "project with space"
        state.mkdir()
        project.mkdir()
        # lifecycle_gate starts a real child in this parent process too; the
        # stdio server's private env alone does not isolate its stderr logs.
        os.environ["UABS_TOOLBOX_STATE_DIR"] = str(state)
        write_state(state)
        anyio.run(run_gate, state, project)
        anyio.run(modern_gate, state)
        options_gate(state)
        anyio.run(lifecycle_gate)
        anyio.run(http_gate)
        first_line_gate()
        malformed_state_gate(tmp)
        missing_script_gate(tmp)
        check((state / "logs" / "toolbox-hung.log").is_file(),
              "parent lifecycle fixture stderr log escaped the temporary state folder")
        from uabs_toolbox import catalog
        saved_selection = os.environ.get("UABS_PYTHON")
        try:
            os.environ["UABS_PYTHON"] = sys.executable
            catalog._PYTHON = None
            check(catalog.resolve_python() == [sys.executable], "toolbox ignored shared Python")
            actual = catalog.shared_uv_args("uvx", ["--python", "3.11", "--from", "fixture", "child", "--python", "keep"])
            check(actual == ["--python", sys.executable, "--no-python-downloads", "--from", "fixture", "child", "--python", "keep"], "toolbox rewrote child options")
            os.environ["UABS_PYTHON"] = str(tmp / "missing-python.exe")
            catalog._PYTHON = None
            check(catalog.resolve_python() is None, "missing shared Python silently fell back")
            try:
                catalog.shared_uv_args("uvx", ["fixture"])
                raise AssertionError("missing shared Python allowed launch")
            except catalog.ToolboxError:
                pass
            saved_mo2 = os.environ.get("SKYRIM_MO2_INSTANCE")
            saved_hc_mo2 = os.environ.get("HouseCarl__Mo2InstanceDir")
            try:
                os.environ["SKYRIM_MO2_INSTANCE"] = str(project)
                os.environ.pop("HouseCarl__Mo2InstanceDir", None)
                hc_ts = catalog.Toolset(
                    "housecarl", "houseCARL", "",
                    {"command": sys.executable, "args": [], "env_passthrough": ["SKYRIM_MO2_INSTANCE", "HouseCarl__Mo2InstanceDir"]},
                    "fixture",
                )
                hc_spec = hc_ts.launch(None)
                check(hc_spec["env"].get("HouseCarl__Mo2InstanceDir") == str(project),
                      "housecarl launch did not propagate SKYRIM_MO2_INSTANCE to HouseCarl__Mo2InstanceDir")
            finally:
                if saved_mo2 is None:
                    os.environ.pop("SKYRIM_MO2_INSTANCE", None)
                else:
                    os.environ["SKYRIM_MO2_INSTANCE"] = saved_mo2
                if saved_hc_mo2 is None:
                    os.environ.pop("HouseCarl__Mo2InstanceDir", None)
                else:
                    os.environ["HouseCarl__Mo2InstanceDir"] = saved_hc_mo2
        finally:
            if saved_selection is None:
                os.environ.pop("UABS_PYTHON", None)
            else:
                os.environ["UABS_PYTHON"] = saved_selection
            catalog._PYTHON = None
    finally:
        if saved_state_dir is None:
            os.environ.pop("UABS_TOOLBOX_STATE_DIR", None)
        else:
            os.environ["UABS_TOOLBOX_STATE_DIR"] = saved_state_dir
        shutil.rmtree(tmp, ignore_errors=True)
    print("TOOLBOX GATE: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
