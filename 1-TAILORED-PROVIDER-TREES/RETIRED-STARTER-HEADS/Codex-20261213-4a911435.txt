# Codex instructions

Skills live in `%USERPROFILE%\.agents\skills`, Codex's supported user-level root. Leave `%CODEX_HOME%\skills` to Codex's own `.system` cache; a second copy there is indexed twice.

- Follow the `AGENTS.md` hierarchy and the closest project override. Keep Codex-native memories under Codex control.
- Subagents (`~/.codex/agents/`): `gpt-6.3-astra` orchestrates and keeps tiny 1-2 file in-context edits inline; delegate bounded work down the 4-tier ladder (`worker`/`verifier` on `gpt-6.2-sol`, `researcher` on `gpt-6.1-terra`, `explorer`/`runner` on `gpt-6-luna`), reuse warm subagents via `send_input`, and escalate back after two strikes.
- On "continue", after a usage-limit reset or in a new session on an existing project, read the project's STATE/handoff file and `git status` before acting; do not redo verified research.
- Compile the exact target against exact local dependencies before packaging.
