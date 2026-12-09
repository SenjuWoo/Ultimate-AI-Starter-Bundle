<#
.SYNOPSIS
  Opt-in Codex launcher with approvals and sandbox bypassed for this launch only.
.DESCRIPTION
  Runs codex with --dangerously-bypass-approvals-and-sandbox (no approval
  prompts, no sandbox restrictions). Nothing is persisted: plain `codex`
  keeps its approval prompts, and no config file is changed. The bundle
  contract already rides the wired AGENTS.md. Use only in workspaces
  trusted with unattended shell access.
.PARAMETER Remaining
  All remaining arguments go to codex unchanged.
#>
param(
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Remaining
)
$ErrorActionPreference = 'Stop'
$codexArgs = @('--dangerously-bypass-approvals-and-sandbox')
if ($Remaining) { $codexArgs += $Remaining }
& codex @codexArgs
exit $LASTEXITCODE
