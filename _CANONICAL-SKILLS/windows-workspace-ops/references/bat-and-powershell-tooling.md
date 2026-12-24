# Windows launcher and release checks

Adapted from the operator's Hermes notes; keep environment-specific observations
separate from universal guarantees. Test the launcher extracted from the archive,
not just the working source tree.

## Batch files

- Quote paths and prefer CRLF for shipped `.bat`/`.cmd` files. Exercise both
  the argument-dispatch path and an interactive menu; stdin EOF is not evidence
  that a real user can navigate the menu.
- Parentheses and other cmd metacharacters in a parenthesized block need
  escaping. Keep dispatch simple; percent variables in a block are expanded
  before its commands run, including `%errorlevel%`.
- Return the child exit code on a separate line outside the block, or use
  a label/subroutine. Check that a failing PowerShell child makes the batch
  caller fail too. Never test only the success path.
- For native calls from Git Bash, verify argument boundaries with paths
  containing spaces and `!`. A tiny wrapper batch file can isolate quoting
  problems; do not diagnose every quoting failure as a broken target program.

## Windows PowerShell 5.1

- Capture `$PSScriptRoot` at script scope before functions need it. For a
  parameter default that depends on it, resolve after `param(...)`.
- BOM-less UTF-8 scripts can be decoded as ANSI. Use ASCII script syntax or
  UTF-8 with BOM where supported; read UTF-8 data with `[IO.File]::ReadAllText`.
- `powershell.exe -File` does not turn a comma-joined argument into an array.
  Split it deliberately only when that is the parameter's documented format.
- An argument with embedded double quotes passed to a native exe loses them
  (`'"<path with spaces>"'` arrives cut at the first space). Pass quoted
  launcher paths from Python `subprocess` with a list instead.
- `powershell.exe` started from `pwsh` inherits its `PSModulePath` and cannot
  autoload `Get-FileHash` (CommandNotFoundException). Hash with
  `[Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::ReadAllBytes($p))`
  or clear `PSModulePath` for the child.
- Parameters and variables share one case-insensitive namespace: a `-Dump`
  parameter and a local `$dump = @{}` are the same variable (the parameter
  then reads `System.Collections.Hashtable`). Give parameters distinct names,
  and avoid one-letter pairs like `-A`/`-B`.
- `"STALL $Tag: text"` is a parse error at load (`$Tag:` reads as a
  drive-qualified variable): write `"${Tag}: text"`. Run a new script once
  with a no-op argument before arming it in the background.
- A here-string carries the caller's line endings. Before splicing it into a
  file with `.Replace()`, normalise both sides to LF and throw when the old
  text is missing or not unique, so a silent no-op or a mixed-ending file
  cannot happen.
- Unattended runners (overnight gates, test batches): call
  `kernel32!SetErrorMode(0x8003)` once at the top so children cannot raise
  missing-DLL or crash dialogs; start each test with
  `Start-Process -PassThru` and `WaitForExit(<ms>)`, kill it on expiry and
  record `TIMEOUT`; put the build's own runtime folder (Qt `bin`, etc.) first
  on `PATH` so an installed app's older DLLs cannot load instead; arm one
  watchdog that ends with `STALL` when the newest log stops changing for N
  minutes. A completion notice is not a liveness signal: a test that blocked
  on a hidden dialog ran four hours with no output.
- Report missing input roots instead of claiming a successful empty scan.
- Test an actual temporary fixture through validation, apply, and restoration
  when the tool can change user files. Resolve destructive targets first.

## Verification and publication

- Extract a release archive and exercise its real entry point. Verify its
  dependencies and data files are present in that archive.
- Arguments from Git Bash to a native Windows program (gh, git, node, python,
  taskkill): pass `C:/...` or a relative path, and write switches with a dash
  (`taskkill -PID N -F`, `tasklist -FI "PID eq 4"`). Both work whether path
  conversion is on or off. Normal Git Bash rewrites an argument that starts
  with `/`: `/c/x` becomes `C:/x`, but `/PID` becomes a folder path. The Hermes
  terminal turns that off, and nothing converts a path inside a script, a
  heredoc or inline code: there `/c/Users/x/out` is rooted on the current
  drive, so a native exe silently creates `C:\c\Users\x\out` and reports
  success (hit 2026-12-06 with `gh release download`). Bash builtins and GNU
  tools take `/c/...` paths fine.
- If a stray `<drive>:\c\...` mirror appears, list it first: delete it only
  when it holds solely the misdirected outputs (compare against the intended
  target), never on sight.
- Match the exact output when parsing test results. Check process exit codes
  as well; empty output must never count as a pass.
- GNU `sha256sum` escapes filenames containing backslashes. Use its `-c`
  verification or hash stdin instead of stripping a filename-bearing line.
- Regenerate manifests after final edits. Push, record the exact SHA, wait
  for all required CI checks, then build/tag/publish that SHA when authorized.
- Fix release-link races in documentation checks, not by publishing before CI.
- Prefer a new patch for a faulty published artifact. Deleting releases or
  rewriting published tags needs explicit permission even with zero downloads.
- Download the public assets and compare nonempty sizes and SHA-256 values
  against the build and checksum records; two missing values are not a match.
