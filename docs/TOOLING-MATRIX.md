# Free tooling and verification tiers

Audit date: **2026-11-05**. Nothing below is installed by the bundle unless it
is already on the operator's PATH. FAST verification uses only PowerShell and
the shared Python; optional linters are probes, not requirements.

## Current inventory

| Layer | What exists | Gap found |
|---|---|---|
| PowerShell syntax | AST parse in `Verify-Fast.ps1` (new) | no linter, only parse |
| Python syntax | `py_compile` in FAST; full tests in the pack gate | no style lint |
| JSON | `ConvertFrom-Json` on changed files | schema validation absent |
| Workflows | release-provenance contract; no YAML lint | actionlint absent |
| Docs links | `verify_docs.py` checks local links | external URL checking absent |
| Tests | 161 contracts + pack gate | no incremental selection |
| Git hooks | pre-push metadata guard | no pre-commit hook |
| Caching | content-hash cache for FAST (new) | build cache in CI only |

## Adoption matrix

| Tool | Source | Licence | Windows | Decision | Why |
|---|---|---|---|---|---|
| actionlint | github.com/rhysd/actionlint | MIT | yes (single exe) | **optional probe** | catches workflow schema errors the release contract cannot see |
| Ruff | github.com/astral-sh/ruff | MIT | yes | **optional probe** | fast Python lint; not installed to keep the base free of a Rust runtime requirement |
| check-jsonschema | github.com/python-jsonschema/check-jsonschema | Apache-2.0 | yes (Python) | **not adopted** | the only schemas are the pack's own JSON, already parsed by FAST |
| ast-grep | github.com/ast-grep/ast-grep | MIT | yes | **rejected for now** | duplicates grep/rg for every current search need |
| lychee | github.com/lycheeverse/lychee | check repo | yes | **not adopted** | `verify_docs.py` owns link policy; a second link checker would disagree |
| hyperfine | github.com/sharkdp/hyperfine | check repo | yes | **manual only** | useful for one-off benchmarks, not a gate |
| watchexec | github.com/watchexec/watchexec | check repo | yes | **manual only** | a watcher must be started by the operator, never by install |
| prek | github.com/j178/prek | check repo | yes | **rejected** | the existing pre-push hook is smaller and has no runtime |
| PSScriptAnalyzer | github.com/PowerShell/PSScriptAnalyzer | MIT | yes (module) | **optional probe** | earns its place for 5.1/7 compatibility: enable `PSUseCompatibleSyntax` (TargetVersions 5.1, 7.4) and include `ParseError` in `-Severity` (Error,Warning alone silently drops parse errors); set `PSAvoidOverwritingBuiltInCmdlets` PowerShellVersion to desktop-5.1 + core-6.1 so one host catches both. Install from the GitHub release nupkg (sha256-checked) when the NuGet bootstrap fails under -NonInteractive |
| Biome / ty | biomejs.dev / docs.astral.sh/ty | check repo | yes | **not adopted** | no JS/TS app and no type checking need in this pack |

"Check repo" means the licence was not verified in this audit; verify it at the
official repo before installing. No tool is vendored or auto-installed.

## Verification tiers

| Tier | Command | Covers | Never replaces |
|---|---|---|---|
| FAST | `.\TOOLS\Verify-Fast.ps1` | changed-file PowerShell parse, Python compile, JSON parse, optional linters; content-hash cache in `.uabs-cache/verify` | pack gate |
| QUICK | `python TOOLS/release_gate.py --quick` | release-gate checks whose inputs changed vs HEAD, plus the always-on ones; prints every check it skipped | the plain release gate |
| REUSE | `python TOOLS/release_gate.py --reuse` | skips a step that passed with the same command on the identical tree (`TOOLS/verify_cache.py`) | the plain release gate |
| FULL | `.\TESTS\Test-Pack.ps1` | every regression suite and gate | CI |
| RELEASE | `python TOOLS/release_gate.py` | every release check (one table shared with CI's contract step), parallel, per-step time, `failures` list, `--json` | exact-SHA CI and the release workflow |
| RELEASE | `.\TOOLS\Verify-Release.ps1` | metadata refresh + FULL | exact-SHA CI and the release workflow |

`Verify-Release.ps1` adds no checks: it runs the same mandatory gates in the
same order and prints one verdict. Incremental checking is an inner loop only.
`--quick` and `--reuse` never print the release PASS line; only the plain run is
release evidence. `verify_cache.py run -- <command>` works in any Git project:
its key is the tree (tracked, staged, modified and untracked files), the command
and the Python version; tool versions, environment variables and ignored files
are outside the key, so pass them with `--key`.

## Measured baseline

| Action | Before | After |
|---|---|---|
| Syntax check of 3 changed scripts | full pack gate (~4-6 min) | FAST parse (<2 s), cache hit on re-run |
| Workflow YAML errors | found by reading CI logs | found locally by actionlint when installed |

No token or cost saving is claimed: FAST runs locally and calls no model.
