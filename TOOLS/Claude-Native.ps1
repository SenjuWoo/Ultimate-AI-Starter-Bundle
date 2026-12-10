<#
.SYNOPSIS
  Opt-in Claude Code launcher with permission prompts skipped for this launch only.
.DESCRIPTION
  Runs claude with --dangerously-skip-permissions (shell and file operations
  run without asking). Nothing is persisted: plain `claude` keeps its prompts,
  and no settings file is changed. By default this launcher ALSO appends
  2-PREAMBLES\NATIVE-BLOCK.md via --append-system-prompt-file (the native
  channel; -NoAppend turns it off). -AppendBundlePrompt additionally
  appends 2-PREAMBLES\MANUAL-PASTE.txt; because only the last append file
  wins, both files are concatenated into one temp file at build time.
.PARAMETER AppendBundlePrompt
  Also append the bundle manual-paste text (concatenated with the native
  block into a single --append-system-prompt-file).
.PARAMETER NoAppend
  Do not append the native block (plain launcher behavior).
.PARAMETER Remaining
  All remaining arguments go to claude unchanged.
#>
param(
    [switch]$AppendBundlePrompt,
    [switch]$NoAppend,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Remaining
)
$ErrorActionPreference = 'Stop'
$claudeArgs = @('--dangerously-skip-permissions')
$root = Split-Path -Parent $PSScriptRoot
$appendFiles = @()
if (-not $NoAppend) {
    $nativeFile = Join-Path $root '2-PREAMBLES\NATIVE-BLOCK.md'
    if (-not (Test-Path -LiteralPath $nativeFile)) { throw "Native block file missing: $nativeFile" }
    $appendFiles += $nativeFile
}
if ($AppendBundlePrompt) {
    $promptFile = Join-Path $root '2-PREAMBLES\MANUAL-PASTE.txt'
    if (-not (Test-Path -LiteralPath $promptFile)) { throw "Bundle prompt file missing: $promptFile" }
    $appendFiles += $promptFile
}
if ($appendFiles.Count -eq 1) {
    $claudeArgs += @('--append-system-prompt-file', $appendFiles[0])
} elseif ($appendFiles.Count -gt 1) {
    $combined = Join-Path $env:TEMP 'uabs-append-prompt.txt'
    $parts = foreach ($f in $appendFiles) { [IO.File]::ReadAllText($f).Trim() }
    [IO.File]::WriteAllText($combined, ($parts -join "`n`n") + "`n", (New-Object Text.UTF8Encoding($false)))
    $claudeArgs += @('--append-system-prompt-file', $combined)
}
if ($Remaining) { $claudeArgs += $Remaining }
& claude @claudeArgs
exit $LASTEXITCODE
