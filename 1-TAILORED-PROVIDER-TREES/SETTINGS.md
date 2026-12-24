# Provider starter settings

These are **portable** defaults the AIO installer merges into a new user's
provider home. They are not a dump of any one machine.

| Provider | Template | Installed as | Merge rule |
|---|---|---|---|
| Claude | `Claude/COPY-TO-PROVIDER-HOME/settings.json` | `%USERPROFILE%\.claude\settings.json` | Fill missing keys only. Never replace `hooks` (completeness gate owns those) or `CLAUDE.md` (unrestraint/SOUL live there). |
| Codex | `Codex/COPY-TO-PROVIDER-HOME/config.toml` | `%USERPROFILE%\.codex\config.toml` | Copy only if the file does not exist. Never copy MCP, projects, or notify paths. |
| Grok | `Grok/COPY-TO-PROVIDER-HOME/config.toml` | `%USERPROFILE%\.grok\config.toml` | Copy if missing; otherwise keep live MCP and ensure `mcp-search` is disabled. `[compat.claude] skills = false` so Claude plugin skills (claude-mem) do not load. Budget: 7 configured / 6 while a plugin server loads. |
| Kimi | `Kimi/COPY-TO-PROVIDER-HOME/config.toml` | `%USERPROFILE%\.kimi-code\config.toml` | Copy only if missing so OAuth is not wiped. |
| Hermes | `Hermes/COPY-TO-PROVIDER-HOME/config.yaml` | `%LOCALAPPDATA%\hermes\config.yaml` | Copy only if missing. Never overwrite a live YAML (MCP, keys, hooks). |

## What is intentionally absent

- Any `C:\Users\...` path or path on another drive
- Live MCP command lines (AIO discovers houseCARL / Forge / Headroom)
- Preamble / SOUL / AIO prose — that stays in `0-NATIVE-REASONING` and in
  `CLAUDE.md` / `AGENTS.md` / Hermes `SOUL.md`
- Instruction files. The installer merges its blocks into an existing
  `CLAUDE.md` / `AGENTS.md` and never copies one in; each app's complete file is
  in `INSTRUCTION-FILES/` for installing by hand. The starter heads older
  releases copied are kept in `RETIRED-STARTER-HEADS/` only so the installer
  and the uninstaller can recognise an untouched copy.
- A Claude model pick, or a pinned Codex runtime hash. The Codex, Kimi and
  Hermes templates do name a default model; Grok's sets only
  `fork_secondary_model`.

`INSTALL-AIO.ps1` installs these automatically. `-SkipStarterSettings` opts out.
Hermes `-SkipHermesConfig` still skips only Hermes.

A template that contains a user profile path is rejected by the installer and by
`TESTS\Test-Pack.ps1`.
