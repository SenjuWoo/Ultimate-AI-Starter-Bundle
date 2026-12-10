<#
Arm the git hooks.

Without -Repo: point this checkout at its tracked .githooks folder
(pre-commit: endings, manifest, versions, wired pin; commit-msg: strips AI
attribution lines; pre-push: refuses a push that still carries one). The
installer does the same on every run; this script is the manual route for a
fresh clone.

With -Repo <path>: add the commit-msg and pre-push attribution hooks to another
repository. An existing hook there is never replaced; the line to add is
printed instead.
#>
[CmdletBinding()]
param([string]$PackRoot, [string]$Repo)
if (-not $PackRoot) {
  $PackRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
  if ((Split-Path -Leaf $PackRoot) -eq 'TOOLS') { $PackRoot = Split-Path -Parent $PackRoot }
}

$ErrorActionPreference = 'Stop'
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')

if ($Repo) {
  $python = Get-UabsPythonExecutable
  & $python (Join-Path $PackRoot 'TOOLS\hooks\attribution_guard.py') --install $Repo
  exit $LASTEXITCODE
}

if (-not (Test-Path -LiteralPath (Join-Path $PackRoot '.git'))) {
  Write-Host 'No .git here: this is not a checkout, nothing to arm.' -ForegroundColor Yellow
  exit 0
}
if (-not (Test-Path -LiteralPath (Join-Path $PackRoot '.githooks\pre-commit') -PathType Leaf)) {
  throw '.githooks/pre-commit is missing from this checkout.'
}
& git -C $PackRoot config core.hooksPath .githooks
if ($LASTEXITCODE -ne 0) { throw 'git config core.hooksPath failed.' }
Write-Host 'core.hooksPath=.githooks (pre-commit, commit-msg and pre-push armed)' -ForegroundColor Green
