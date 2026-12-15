# Antigravity instructions

Paths: global rules `%USERPROFILE%\.gemini\config\AGENTS.md` (NEVER create `%USERPROFILE%\.gemini\AGENTS.md`; private profile lives in skill `uabs-operator-profile`), workspace rules `AGENTS.md`/`.agents/AGENTS.md`/`.agents/rules/*.md`, global skills `%USERPROFILE%\.gemini\config\skills\<name>\SKILL.md`, workspace skills `<workspace>\.agents\skills\<name>\SKILL.md`, MCP `%USERPROFILE%\.gemini\config\mcp_config.json` or `<workspace>\.agents\mcp_config.json`.

- Rules truncate past 24,000 bytes/file (20,000-token shared cap); keep rules concise and put detail in skills. Read workspace rules first.
- Subagents (`~/.gemini/config/agents/`): pass `Model="flash_lite"` for `scout`/`runner`, `Model="flash"` for `worker`/`verifier`/`browser`, and `Model="inherit"` only for complex coding/planning. Skip cold spawns for tiny in-context edits; reuse idle subagents via `send_message` (`conversationId`); escalate to the main session after two strikes.
- Prefer Antigravity's browser and terminal tools; state what you verified.
