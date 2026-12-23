# Local image/video workflows without another MCP

Comfy-Org's optional `comfy-cli` can inspect, compose, validate and run
ComfyUI workflows through shell access. It is not installed by the default
bundle, and does not replace image-generation tools already available to the
agent. First discover the user's actual ComfyUI installation and running local
server; never guess a model, node class, workflow schema, or checkpoint name.

For a process-local, pinned invocation:

```powershell
$env:COMFY_NO_TELEMETRY = '1'
$env:PYTHONUTF8 = '1' # Windows redirected help contains Unicode; cp1252 raises an error.
uvx --from comfy-cli==1.33.0 comfy --where local --version
uvx --from comfy-cli==1.33.0 comfy --where local workflow ls-nodes .\workflow.json
uvx --from comfy-cli==1.33.0 comfy --where local workflow validate --help
uvx --from comfy-cli==1.33.0 comfy --where local run --help
```

Inspect only the relevant subcommand's help. `--help-json` describes the entire
CLI and is very large: filter its JSON locally instead of returning it to the
model. Use `--json` for a compact result envelope. Keep `--where local` explicit:
the CLI also supports cloud execution, which is not the bundle's default.

Copy the user's workflow to the project before changing it. Validate against
the real local node catalog before submitting a run, then inspect the generated
image/video. Successful JSON validation is not proof of visual quality.

Do not run setup, install, login, cloud commands, custom-node installation or
model downloads without that task being authorized. Do not install the CLI's
agent skills into provider folders; the bundle owns skill installation from `_CANONICAL-SKILLS`.

Prior Windows evidence (2026-09-28, CLI 1.21.0): isolated install, version/help, offline graph
inspection, and malformed-file rejection. GPU inference and live-server
workflow validation are unverified; no ComfyUI server or models are bundled.

[Official source and documentation](https://github.com/Comfy-Org/comfy-cli)

2026-10-02: isolated CLI 1.22.0 version and workflow-validation help pass with
telemetry disabled. No GPU/server/model setup was performed.

2026-10-22: 1.23.0 workflow-validation help passes with UTF-8 enabled. The
redirected default-codepage failure was reproduced before adding PYTHONUTF8.

2026-11-13: 1.26.0 runs on the shared Python runtime (`uvx` uses it; there is no need for a
separate 3.13). Same commands as 1.23.0 plus `workflow check`; `workflow validate --workflow <file>`
needs a running ComfyUI to read node definitions.

2026-12-22: 1.33.0 keeps the same local commands as 1.32.0. `workflow models <file>` lists the model
files a workflow needs that the local ComfyUI lacks, with folder and download link where known
(a link appears only when the workflow's own notes give one). It asks the running server, or reads a
saved `object_info.json` passed with `--input`.
