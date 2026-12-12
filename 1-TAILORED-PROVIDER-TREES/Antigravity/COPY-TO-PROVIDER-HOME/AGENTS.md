# Antigravity instructions

Where Antigravity keeps customizations:

- Global rules: `%USERPROFILE%\.gemini\config\AGENTS.md` (do not create a second always-on rules file at `%USERPROFILE%\.gemini\AGENTS.md`; operator profile and overflow contract rules live in the on-demand skills `uabs-operator-profile` and `uabs-contract-tail`).
- Workspace rules: `AGENTS.md` or `GEMINI.md` in a project, plus
  `.agents/AGENTS.md` and `.agents/rules/*.md`.
- Global skills: `%USERPROFILE%\.gemini\config\skills\<name>\SKILL.md`.
- Workspace skills: `<workspace>\.agents\skills\<name>\SKILL.md`.
- MCP servers: `%USERPROFILE%\.gemini\config\mcp_config.json` (global) or
  `<workspace>\.agents\mcp_config.json` (per project), both `mcpServers`.

Rules truncate past 24,000 bytes per file and share a 20,000-token budget, so
keep this file terse; put detail in skills. Do not copy skills into another
app's home; duplicate copies drift.

- Read the workspace's `AGENTS.md` / `.agents/rules` first: they win where more
  specific.
- Prefer Antigravity's browser and terminal tools; state what you verified.
