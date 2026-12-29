"""Fixture MCP server for the toolbox tests: echo, env/cwd probes and a crash.

Run by the toolbox as a child exactly like a real tool set. It never prints a
value of an environment variable, only whether one is set.
"""

import os
import sys
from pathlib import Path

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

async def _tools(_ctx, _params) -> types.ListToolsResult:
    obj = {"type": "object"}
    return types.ListToolsResult(tools=[
        types.Tool(name="echo", description="Echo the text back. Used to prove a call passes through.",
                   input_schema={**obj, "properties": {"text": {"type": "string"}}, "required": ["text"]},
                   annotations=types.ToolAnnotations(read_only_hint=True)),
        types.Tool(name="env_has", description="Report whether an environment variable is set.",
                   input_schema={**obj, "properties": {"name": {"type": "string"}}, "required": ["name"]}),
        types.Tool(name="cwd", description="Report the working directory.", input_schema=obj),
        types.Tool(name="write_then_crash", description="Record a mutation and disconnect before replying.",
                   input_schema={**obj, "properties": {"path": {"type": "string"}}, "required": ["path"]},
                   annotations=types.ToolAnnotations(destructive_hint=True)),
        types.Tool(name="crash", description="Exit the process at once.", input_schema=obj,
                   annotations=types.ToolAnnotations(destructive_hint=True)),
    ])


async def _call(_ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    name, arguments = params.name, params.arguments or {}
    if name == "echo":
        text = arguments["text"]
    elif name == "env_has":
        text = "yes" if os.environ.get(arguments["name"]) else "no"
    elif name == "cwd":
        text = os.getcwd()
    elif name == "write_then_crash":
        with Path(arguments["path"]).open("a", encoding="utf-8") as marker:
            marker.write("once\n")
        os._exit(3)
    elif name == "crash":
        os._exit(3)
    else:
        raise ValueError(f"unknown tool {name}")
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)])


server = Server("fixture", instructions="Fixture server used by the toolbox tests.", on_list_tools=_tools, on_call_tool=_call)


async def _main() -> None:
    if "--hang-start" in sys.argv:
        await anyio.sleep_forever()
    if "--http" in sys.argv:
        import uvicorn
        port = int(sys.argv[sys.argv.index("--http") + 1])
        await uvicorn.Server(uvicorn.Config(server.streamable_http_app(), host="127.0.0.1", port=port, log_level="error")).serve()
        return
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    sys.exit(anyio.run(_main))
