<#
.SYNOPSIS
  Opt-in Claude Code launcher with permission prompts skipped for this launch only.
.DESCRIPTION
  Runs claude with --dangerously-skip-permissions (shell and file operations
  run without asking). Nothing is persisted: plain `claude` keeps its prompts,
  and no settings file is changed. The bundle contract already rides the wired
  CLAUDE.md, so no system-prompt flag is added by default; -AppendBundlePrompt
  additionally appends 2-PREAMBLES\MANUAL-PASTE.txt via --append-system-prompt-file
  for environments without the wired CLAUDE.md. Use only in workspaces
  trusted with unattended shell access.
.PARAMETER AppendBundlePrompt
  Also pass --append-system-prompt-file with the bundle manual-paste text.
.PARAMETER Remaining
  All remaining arguments go to claude unchanged.
#>
param(
    [switch]$AppendBundlePrompt,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Remaining
)
$ErrorActionPreference = 'Stop'
$claudeArgs = @('--dangerously-skip-permissions')
if ($AppendBundlePrompt) {
    $root = Split-Path -Parent $PSScriptRoot
    $promptFile = Join-Path $root '2-PREAMBLES\MANUAL-PASTE.txt'
    if (-not (Test-Path -LiteralPath $promptFile)) { throw "Bundle prompt file missing: $promptFile" }
    $claudeArgs += @('--append-system-prompt-file', $promptFile)
}
if ($Remaining) { $claudeArgs += $Remaining }
& claude @claudeArgs
exit $LASTEXITCODE
