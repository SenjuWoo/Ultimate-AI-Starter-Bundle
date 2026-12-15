Retired starter heads. Not instructions to use.

Releases before 9.0.0 copied a short starter file into an app's home when the
app had no instruction file yet (Claude CLAUDE.md, Codex / Kimi / Antigravity
AGENTS.md). Each file here is one released version of those heads, named
<App>-<date>-<commit>.txt.

The installer removes an exact copy of one of them from an installed
instruction file (Remove-UabsRetiredInstructionHeads, TOOLS\UABS-Common.ps1),
so every machine carries the same wired text, and UNINSTALL.ps1 deletes a file
that holds nothing else. Text that differs is the user's and stays.

The complete text the bundle wires for each app is in INSTRUCTION-FILES\.
