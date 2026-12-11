---
name: windows-workspace-ops
description: Windows workspace plumbing - directory junctions, paths containing "!" and spaces, git overlay repositories, push recovery, and byte-exact edits that survive PowerShell quoting.
---

# Windows workspace ops (git-bash / Hermes terminal)

Plumbing layer for Windows workspaces: project paths may contain `!` on any
drive (for example, a verified `<workspace>/!game/!!!project` folder).
Never treat one drive root
as the only `!` path. Single-quote every path containing `!`. Projects are
snapshot-heavy (version folders), and CommonLibSSE-style
junctions break on every folder move/copy. These are the exact, verified
methods.

## NTFS junctions

- **`cp -a` FOLLOWS junctions.** Copying a folder tree that contains an
  `extern/CommonLibSSE` junction duplicates the whole target (hundreds of MB).
  Plan around it: after copying, delete the copied contents and re-create the
  junction (see below).
- **`cmd /c mklink /J` from bash is unreliable here:** the spawned cmd can run
  with the wrong CWD (junction lands at the drive root) and MSYS mangles
  `Z:\...` backslash targets into `/z/Z:/...`. Do not fight it.
- **Reliable, no-admin method (a private CPython helper; check it exists on your Python):**
  `python -c "import _winapi; _winapi.CreateJunction(r'TARGET', r'LINK')"`
  - `_winapi.CreateJunction(src, dst)`: `dst` is the link, `src` the target.
  - Verify: `os.path.exists(dst + r'\install\lib\cmake\CommonLibSSE')` (any
    marker file inside the target).
  - Remove a stray/mangled junction with `os.rmdir(path)` — works on junctions
    without admin.
  - Reusable helper: `scripts/create_junction.py <target> <link>`.
- Re-create junctions after ANY copy/move/rename of a version folder
  (absolute targets go stale) before configuring or building.
- Where a directory symlink fails with EPERM (no admin or Developer Mode; Node
  `fs.symlinkSync(target, link, 'dir')`), make a junction instead (Node's
  `'junction'` type, `New-Item -ItemType Junction`, or the helper above). Node
  `lstat`/`realpath` treat it as a link, so link checks still pass.

## Quoting paths that contain `!`

Interactive bash history-expands `!`: `!!` splices in the previous command, so
a path like `D:\!Projects\!!!Workspace\...` inside DOUBLE
quotes gets expanded mid-path, breaking the argument into pieces at spaces.
Rule: **single-quote every path containing `!`**. Avoid `find ... | xargs`
pipelines with such paths — the expansions compound.

## Byte-exact edits when the `patch` tool refuses

`patch` trips its escape-drift guard on C++ string-literal blocks containing
`\"` and `\n` sequences (e.g. `settings.cpp` WriteDefaultINI style), and it has
been seen literalizing a `newline="\r\n"` escape into a real newline. When it
fails or mangles, do the edit in Python instead:

```python
with open(path, 'r', encoding='utf-8') as f: c = f.read()
assert old in c            # exact bytes; fail loudly if drifted
c = c.replace(old, new, 1)
with open(path, 'w', encoding='utf-8', newline='') as f: f.write(c)
```

Re-read the file to verify. This is the fallback for any tooling that fights
the text, not just `patch`.

## Workspace-folder to GitHub publication (overlay flow)

Project convention (Modern NPC Pathing and its kin): GitHub main IS the tree;
the local version folder is the source of truth for a release. Verified flow:

1. `gh repo clone <owner>/<repo> $LOCALAPPDATA/Temp/<name>` (use
   `$LOCALAPPDATA/Temp` for scratch — native tools handle it cleanly).
2. Review the source and copy only release-owned files into the clone. Inspect
   junctions first; do not blindly copy dependency trees or delete directory globs.
   Resolve any cleanup targets inside this disposable clone before removal.
3. Expect phantom `git status` entries: with `core.autocrlf=true`, line-ending
   swaps show as modified but have no real diff. Confirm real changes with
   `git diff --name-only` (not `git status`) and `git diff <file> | head`.
4. Unstage workspace-only artifacts that were never tracked (historical
   audit docs, previous-version Nexus changelogs) with `git reset -q -- <files>`.
5. Commit with the repository's configured identity and push its working branch.
   Wait for every required check on the exact pushed SHA to succeed, then build
   and tag that same commit. Publish only with the user's authorization.
6. Download every published asset; compare nonempty size and SHA-256 with the
   verified build and checksum records. Follow `release-checklist`; an older
   green run or a release page existing is not proof of these artifact bytes.

## Pitfalls

- Batch/PowerShell launchers and artifact checks:
  `references/bat-and-powershell-tooling.md`.
- `gh run watch` on a queued run can block: give it a few seconds first, or
  run it as a background process with notify on completion.
- Passing an MSYS `/c/...` path to a native exe (gh/git/node/python) silently
  creates a `C:\c\...` mirror at the drive root: native tools get `C:/...`
  paths (`references/bat-and-powershell-tooling.md`).
- UABS bin shims (`assetforge`, `*-forge`, ...) fail from git-bash for the same
  reason: the `#!/bin/sh` shim passes `$(dirname "$0")` (an MSYS path) to native
  python, which looks for `C:\c\...`. Invoke the `.cmd` shim, or
  `python C:/.../Ultimate-AI-Starter-Bundle/bin/uabs_launch.py <tool> ...`.
- Background/tracked terminal commands run under the Hermes venv python
  (`installs/<id>/environments/<id>/venv`), not the shared pythoncore runtime,
  and the venv loses pip/PyYAML whenever it rotates - a backgrounded gate that
  fails on a missing module is that, not a code defect. Reapply
  `ensurepip` + `PyYAML==6.0.3` to every `installs/*/environments/*/venv`.
- A fresh Windows clone is LF on disk: do not judge "modified" files by
  `git status` alone; always diff before staging.
- Multi-line scripts: write them to a file with the editor tool and run the
  file. Long heredocs break on quoting and backslashes, and a lost `EOF` hangs
  the shell until it times out. A Windows path in a Python heredoc string
  silently turns `\b`, `\r`, `\t` into control characters; use the Edit tool,
  a raw string or `chr(92)`.
- In the agent's Git Bash tool a doubled backslash in a heredoc can land
  single even under a quoted `'EOF'` (a regex `\b` became byte 0x08). Write
  any file with backslashes (regexes, Windows paths) with the Write or Edit
  tool, never a heredoc.
- From Python on Windows `subprocess.run(['bash', ...])` resolves to the
  System32 `bash.exe` (WSL), not Git Bash. Port the helper to Python or
  resolve Git Bash from git's install folder.
- Git Bash `sed -i` can rewrite a whole CRLF file as LF. After any shell edit,
  check `git diff --stat`: a whole-file change means the line endings flipped.
- Judge an ending flip by what gets committed, never by working-tree bytes:
  the `i/` column of `git ls-files --eol`, or `git diff --cached --stat` after
  staging. Never force `git -c core.autocrlf=false diff` in an
  `autocrlf=true` checkout (the Git for Windows default): its working tree is
  CRLF by design, so every line of every file reads as changed although no
  committed byte differs.
- Windows PowerShell 5.1: never `2>&1` on a native command. It wraps each
  stderr line in a NativeCommandError and sets `$?` false even on exit 0.
- `python -I` is for scripts that read untrusted downloads. It drops the
  script folder from the import path, so a project's own scripts that import a
  sibling module fail with ModuleNotFoundError; run those without it.
- Shared machine resources: before a GPU stress test, benchmark or tune, a
  visible game client, or a live window capture, take the machine lock -
  `python TOOLS/machine_lock.py acquire gpu|screen --holder "<project> <task>"`
  (exit 3 means busy: add `--wait 600` or do other work first) - and
  `release` it when the run ends. Two agents loading one GPU have crashed the
  PC, and two game clients fight over the mouse and spoil both runs.
- Claude Code's Bash tool on Windows collapses one level of backslashes inside heredocs: a regex `\b`, an `\x1f` escape or a `\n` in a Python heredoc becomes a control byte or real newline in the file (reproduced in several sessions, including a null byte that broke two hook files). Write any text with backslashes through the Edit/Write tool, or build bytes with `chr()`/`bytes((...))`; keep heredocs backslash-free, then re-read the line.
