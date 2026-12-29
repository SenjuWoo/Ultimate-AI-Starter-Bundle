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

GPU inference is unverified here; no ComfyUI server or models are bundled. Set `PYTHONUTF8=1`
when output is redirected on Windows, or the default code page breaks it.

[Official source and documentation](https://github.com/Comfy-Org/comfy-cli)

`workflow validate --workflow <file>` needs a running ComfyUI to read node definitions.
`workflow models <file>` lists the model files a workflow needs that the local ComfyUI lacks, with
folder and, where the workflow's own notes give one, a download link. It asks the running server, or
reads a saved `object_info.json` passed with `--input`.
