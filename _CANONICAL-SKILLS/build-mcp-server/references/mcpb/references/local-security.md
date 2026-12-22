# Local MCP Security

**MCPB provides no sandbox.** There's no `permissions` block in the manifest, no filesystem scoping, no network allowlist enforced by the platform. The server process runs with the user's full privileges — it can read any file the user can, spawn any process, hit any network endpoint.

Claude drives it. That combination means: **tool inputs are untrusted**, even though they come from an AI the user trusts. A prompt-injected web page can make Claude call your `delete_file` tool with a path you didn't intend.

Your tool handlers are the only defense. Everything below is about building that defense yourself.

---

## Path traversal

The #1 bug in local MCP servers. If you take a path parameter and join it to a root, **resolve and check containment**.

```typescript
import { lstatSync, realpathSync } from "node:fs";
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from "node:path";

// Real path, also for a file that does not exist yet (its nearest existing parent is resolved)
function real(path: string): string {
  try {
    return realpathSync(path);
  } catch (err: any) {
    if (err.code !== "ENOENT" || dirname(path) === path) throw err;
    if (lstatSync(path, { throwIfNoEntry: false })) throw new Error(`Dangling link: ${path}`);
    return join(real(dirname(path)), basename(path));
  }
}

function safeJoin(root: string, userPath: string): string {
  const base = real(resolve(root));
  const full = real(resolve(base, userPath));
  const rel = relative(base, full);
  if (rel === ".." || rel.startsWith(".." + sep) || isAbsolute(rel)) {
    throw new Error(`Path escapes root: ${userPath}`);
  }
  return full; // open this path, not the one you were given
}
```

`path.resolve` only edits text: it removes `..` but does not follow symlinks or Windows junctions, so a check built on it alone lets a link inside the root lead out (tested). Python's `Path.resolve()` does follow them.

**Python equivalent:**

```python
from pathlib import Path

def safe_join(root: Path, user_path: str) -> Path:
    full = (root / user_path).resolve()
    if not full.is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes root: {user_path}")
    return full
```

---

## Allowed directories — config first, Roots only for older hosts

Take the allowed directories from configuration: an MCPB `user_config` entry of `type: "directory"` (native folder picker) passed through `mcp_config.env`, or an explicit tool parameter.

```typescript
// ROOT_DIR is set from user_config in manifest.json -> server.mcp_config.env
const allowedRoots = [process.env.ROOT_DIR ?? process.cwd()];
```

```python
allowed = [os.environ.get("ROOT_DIR", os.getcwd())]
```

Roots (`roots/list`) is deprecated in spec 2026-07-28 (SEP-2577) and `notifications/roots/list_changed` is removed; a 2026-07-28 connection has no `initialize`, so an "on initialized, call `listRoots()`" hook never runs there. If you must honor host roots for 2025-era hosts, TS SDK v2 keeps the deprecated `server.server.listRoots()`; FastMCP 4 removed `ctx.list_roots()`. Either way, validate every path against the allowed set.

---

## Command injection

If you spawn processes, **never pass user input through a shell**.

```typescript
// ❌ catastrophic
exec(`git log ${branch}`);

// ✅ array-args, no shell, and the value cannot be read as an option
execFile("git", ["log", "--end-of-options", branch]);
```

An array alone is not enough: with `branch = "--output=somefile"`, `git log` writes that file. Programs without `--end-of-options` usually take `--`; otherwise refuse values that start with `-`.

If you're wrapping a CLI, build the full argv as an array. Validate each flag against an allowlist if the tool accepts flags at all.

---

## Read-only by default

Split read and write into separate tools. Most workflows only need read. A tool that's read-only can't be weaponized into data loss no matter what Claude is tricked into calling it with.

```
list_files   ← safe to call freely
read_file    ← safe to call freely
write_file   ← separate tool, separate scrutiny
delete_file  ← consider not shipping this at all
```

Pair this with tool annotations — `readOnlyHint: true` on every read tool, `destructiveHint: true` on delete/overwrite tools. Hosts surface these in permission UI (auto-approve reads, confirm-dialog destructive). See `references/tool-design.md`.

If you ship write/delete, consider requiring explicit confirmation via elicitation (see `references/elicitation.md`) or a confirmation widget (see `references/mcp-apps/GUIDE.md`) so the user approves each destructive call.

---

## Resource limits

Claude will happily ask to read a 4GB log file. Cap everything:

```typescript
import { open } from "node:fs/promises";

const MAX_BYTES = 1_000_000;
const file = await open(path);
try {
  const { size } = await file.stat();
  const buf = Buffer.alloc(Math.min(size, MAX_BYTES));
  const { bytesRead } = await file.read(buf, 0, buf.length, 0);
  const text = buf.toString("utf8", 0, bytesRead);
  return {
    content: [{
      type: "text",
      text: size > MAX_BYTES ? `File is ${size} bytes. First ${bytesRead}:\n\n${text}` : text,
    }],
  };
} finally {
  await file.close();
}
```

Same for directory listings (cap entry count), search results (cap matches), and anything else unbounded.

---

## Secrets

- **Config secrets** (`sensitive: true` in manifest `user_config`): host stores in OS keychain, delivers via env var. Don't log them. Don't include them in tool results.
- **Never store secrets in plaintext files.** If the host's keychain integration isn't enough, use `@napi-rs/keyring` (Node) / `keyring` (Python) yourself.
- **Tool results flow into the chat transcript.** Anything you return, the user (and any log export) can see. Redact before returning.

---

## Checklist before shipping

- [ ] Every path parameter goes through containment check
- [ ] No `exec()` / `shell=True` — `execFile` / array-argv only
- [ ] Write/delete split from read tools; `readOnlyHint`/`destructiveHint` annotations set
- [ ] Size caps on file reads, listing lengths, search results
- [ ] Secrets never logged or returned in tool results
- [ ] Tested with adversarial inputs: `../../etc/passwd`, a link inside the root that points out, `; rm -rf ~`, a value starting with `-`, 10GB file
