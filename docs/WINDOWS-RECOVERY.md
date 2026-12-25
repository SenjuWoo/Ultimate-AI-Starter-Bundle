# Windows setup and recovery

Run `START-HERE.bat` from the bundle folder. Setup detects installed supported
apps and configures just those providers. For an explicit selection, including
a single provider, use:

```powershell
.\START-HERE.bat -Providers Claude,Codex
.\START-HERE.bat -Providers Codex
```

Supported choices are Claude, Codex, Grok, Kimi, Hermes and Antigravity. If no
app is found, setup stops with selection guidance before runtime/provider
installation. `-AllProviders` deliberately selects all six. Antigravity itself
requires installation from its vendor; the bundle does not guess a desktop
installer. Desktop detection and runnable CLI detection are separate checks.

Codex's standalone installer URL returned HTTP 404 in the reported fresh-PC
failure. A missing CLI now uses `npm.cmd install -g @openai/codex`, an
[official Windows installation method](https://developers.openai.com/codex/enterprise/windows-deployment).
Existing runnable CLIs are reused. Successful local startup is not proof of
OAuth/API authentication or a successful model request.

Git for Windows is a bundle prerequisite even for a solo Codex selection:
native plugin setup uses Git sources and plugin hooks need its Bash/sh shells.
This is separate from installing additional AI providers.

## Personal files and settings

`-WorkspaceRoot` fills missing AGENTS.md, CLAUDE.md and project-template files;
existing files and type conflicts are preserved. Source/destination junctions
and symlinks are refused to prevent writing outside the requested workspace.
A successful install ends with `TOOLS\Clean-StaleState.ps1 -Apply`, which removes
only leftovers the pack created; `-SkipCleanup` keeps everything. Run the script
without `-Apply` to preview.

Fresh Grok settings retain vendor permission prompts. The installer does not
change existing user permission modes to match its starter template.

Global preferences belong in the provider's user home; project conventions
belong in that project's instruction file. Codex supports user-wide
[AGENTS.md guidance](https://developers.openai.com/codex/guides/agents-md).
Keep machine paths/account details outside this public source tree.

GitHub's connected app and local `gh` authentication are separate. For durable
local access, sign in once with `gh auth login --hostname github.com
--git-protocol https --web`, then `gh auth setup-git`. Verify with
`gh auth status`. Preserve an existing Git identity; a GitHub noreply address
can be used when initially configuring a new identity. Never export connector
tokens into Git config or scripts.

## Diagnostics and checks

Installer diagnostics are saved under
`%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\logs`: `INSTALL-LAST.log`,
`INSTALL-FAILED.txt`, and timestamped transcript/details files. Preserve a failed
run before retrying. To diagnose the current installation explicitly:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File TOOLS\Ensure-Provider-CLIs.ps1 -Providers Claude,Codex -CheckOnly
powershell.exe -NoProfile -ExecutionPolicy Bypass -File TOOLS\Test-Installed-State.ps1 -Providers Claude,Codex
```

Development gates are `TESTS\Test-Pack.ps1` and
`python TESTS\test_release_contract.py`, plus manifest and version checks in
`.github\scripts`. Test-Pack needs the pinned MCP SDK and PyYAML dependencies
listed in CI; use a disposable test environment instead of the shared base.
The test dependencies include `ruamel.yaml==0.18.16` so Hermes fallback tests
exercise its real serializer, including YAML aliases and CRLF comments.
Pass its interpreter through `TESTS\Test-Pack.ps1 -TestPython
<venv>\Scripts\python.exe`; leave `UABS_PYTHON` pointing to the real shared base.
Provider fixtures exercise all 63 nonempty selections and Windows paths;
they do not certify live installations/inference for providers absent from the
test machine. Record actual live checks and remaining gaps in STATE.md.

Catalog freshness is available through
`python TOOLS\audit_catalog_versions.py --json`. A newer version behind a
compatibility/security hold is a candidate requiring its own validation, not
permission to bypass the hold. Local source fixes do not update published
release archives until a new release passes its publication gates.

### Upstream watch

`TOOLS\upstream_watch.py` checks, beside the catalog audit, whether anything the
bundle or a forge depends on has a newer upstream. It reads three sources: every
`upstreams.json` (each forge's, and the bundle's own for the game engines and tools
its skills write about), the bundle catalog (through
`audit_catalog_versions.py`), and each forge's own newest local tag against its
latest GitHub release. Forges are found the way field reports find them
(`TOOL-ROOTS.txt`, `UABS_TOOL_ROOTS`, the companion registry). The answer is
cached in `%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\state\upstream-watch.json`.
The prompt hook shows one line per session when updates are pending. When the
cache is more than a day old, the hook starts a background scan. That scan also
drops one lesson per new update into each owner's `lesson-inbox/`.

```
python TOOLS\upstream_watch.py scan [--root <forge>] [--offline] [--no-catalog]   # check now, write the cache
python TOOLS\upstream_watch.py report [--full]                                     # from the cache, no network
python TOOLS\upstream_watch.py drop-lessons                                        # one lesson per (owner, id, version)
python TOOLS\upstream_watch.py validate <forge root>                               # schema check, offline
```

A forge declares what it depends on in `upstreams.json` at its root:

```json
{"schema": 1, "owner": "asset-forge", "upstreams": [
  {"id": "blender-skills", "kind": "git-clone", "source": "https://github.com/EL4CTEO/blender-skills",
   "path": "blender-skills", "tested": "2.1.1", "adopt": "docs/UPSTREAM-EVALUATIONS.md"}
]}
```

These are the kinds and what each compares:

- `git-clone`: the local HEAD against `git ls-remote`. The clone is never fetched. `path` or `path_env` names the clone.
- `github-release`: `tested` against the latest release. `v1.10` is newer than `1.9`.
- `github-commit`: a sha against the default branch.
- `pypi`, `npm` and `nuget`: `tested` against the registry's latest version.
- `unity`: Unity's own services. `source` is `editor` (newest final release), `cli` (the command line tool) or a `com.unity.*` package.
- `manual`: listed with its note, never checked.

`"newest": true` on a `github-release` compares every published release, pre-releases
included, for projects whose "latest" badge does not show the newest one. What the
bundle installs stays in the catalog only; a tool is never in both lists.

`tested` is required except for `git-clone` and `manual`. A range pin (the
forge requires `>= tested`) sets `"range": true`, or its `note` says "range
pin". It is current whenever the latest version is at or above `tested` (the
reason says `in range`). It is pending only when the latest version is lower,
or when the registry says the package is gone or yanked. To adopt an update,
follow the owner's documented procedure (`adopt`), then bump `tested` in the
same commit.

A deliberate stay is `"hold": "<why, and what would lift it>"`: the row is
`held`, not pending, and gets no lesson. Add `"hold_at": "<the upstream version
the decision was made against>"` so the hold lapses when upstream moves again
and the next release is looked at instead of hidden.

A row is `unknown` when its check could not finish: no network, no `gh`, a
timeout, a tag that is not a version, or a folder that is not a checkout of its
own. An unknown row is never counted as current. A partial scan (`--no-catalog`, or `--no-discover` with `--root`) refreshes only what it looked at and keeps the rest of the last full scan. An `undeclared` forge was found
but has no `upstreams.json`, so nothing it depends on is watched. The
installed-state doctor shows both counts and warns when forges are undeclared or
the cache is more than seven days old.

Required gate failures stop installation with a nonzero result. Repair a
malformed personal configuration from its own backup; setup preserves it and
reports the failure rather than overwriting it or claiming a complete install.
Hermes can retain copied skills when its native plugin installer cannot launch
Git. That fallback does not prove native plugin activation hooks or commands.
