# codebase-memory-mcp (opt-in): upgrade and dashboard

Only for a machine where the operator opted in. The bundle's catalog pins the
version; `uabs install -Components codebase-memory` installs or repairs it.

The UI and RPC behaviour below was measured on 0.10.x (2026-08) and not rechecked
on 0.13.0: probe it before relying on it.

## Upgrade by hand

1. Current version: `%LOCALAPPDATA%\Programs\codebase-memory-mcp\codebase-memory-mcp.exe --version`.
   Upstream release notes (`gh release list -R DeusData/codebase-memory-mcp`) say what changed.
2. Stop every running copy first; Windows locks a running exe and replacing it fails with
   `PermissionError: [Errno 13]`:
   `powershell -NoProfile -Command "Stop-Process -Name codebase-memory-mcp -Force"`.
   That ends the MCP-spawned copies and the UI host; the next MCP call starts the new binary.
3. Keep the old exe as `codebase-memory-mcp.exe.bak-<oldver>`.
4. Extract `codebase-memory-mcp.exe` from `codebase-memory-mcp-windows-amd64.zip` over the install folder.
5. Restart the dashboard host (below), then check `--version`, the listener on port 9749 and `list_projects`.

The graphs live in `%USERPROFILE%\.cache\codebase-memory-mcp\`, not beside the exe, and survived the
0.10.5 to 0.10.8 swap unchanged.

## Dashboard host

`uabs Start-CodebaseMemory-UI.ps1` starts one host on loopback port 9749. The dashboard dies when its
serving process' stdin closes, so the script keeps a hidden console open; a foreground or `timeout` run
takes the port down with its shell. MCP clients keep `args: []` and coexist with it. The log line
`version_cohort.claimed_unheld` is normal here.

## UI and RPC behaviour (0.10.x)

- **Two channels, different health.** MCP tools (what agents use) can be healthy while the web UI shows
  zeros. Check agent access through MCP (`list_projects`, `index_status`) before believing the UI.
- **RPC lockdown.** HTTP `/rpc` `tools/call` allows only `list_projects`; `get_graph_schema`,
  `get_code_snippet`, `query_graph` and others return 403 `UI RPC method is not allowed`, so the
  Projects tab can read 0 nodes and edges over a healthy index. No config key changes it. Upstream closed
  DeusData/codebase-memory-mcp#1663 as not planned on 2026-09-04: do not promise that an upgrade fixes it.
- **`list_projects` is paginated since 0.10.8** (upstream #1181): 50 projects, without per-project
  `nodes`/`edges`, so parsing them raises `KeyError: 'nodes'`. Ask for the full view:

  ```bash
  curl -s -X POST http://127.0.0.1:9749/rpc -H 'Content-Type: application/json' \
    -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_projects","arguments":{"include_details":true,"limit":100}}}'
  ```

- **`/api/index-status`** lists the last few jobs (about 4 slots, overwritten), not the project registry.
  POST `/api/index` `{root_path, project_name?}` queues a re-index. `/api/projects` and `/api/stats` are 404.
- **Rate limit.** Bursts of POST `/api/index` get 429. Re-register one project at a time: POST, poll
  `/api/index-status` until that path shows `done`, then the next.
- **Re-indexing** an indexed root takes seconds and can raise coverage. A POST without `project_name` can
  create a duplicate entry; remove it with the MCP tool `delete_project`.
- Deleting a project in the dashboard is immediate and has no backup.
