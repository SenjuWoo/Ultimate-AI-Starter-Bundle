[CmdletBinding()]
param([string]$PackRoot)
# codex_config_defaults.py is wired into the install and the doctor:
# Install-Provider-Starter-Settings runs it after the Codex starter template
# (--fix, or report-only under what-if), logs one line and only warns on a
# failure; Test-Installed-State fails a Codex config holding
# personality = "efficient" and names the repair command. Sandboxed: a temp
# Codex home, LOCALAPPDATA and USERPROFILE, and a PATH without any Codex binary
# (so no real Codex is probed and the fills are skipped, not guessed).
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$script:fail = 0
function Assert($ok, $m) { if (-not $ok) { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ } else { Write-Host "  ok   $m" } }

function Get-FunctionAst([string]$Path, [string]$Name) {
  $errors = $null
  $ast = [System.Management.Automation.Language.Parser]::ParseFile($Path, [ref]$null, [ref]$errors)
  if ($errors.Count) { throw "$Path does not parse" }
  return $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $Name }, $true)
}

$starterPath = Join-Path $PackRoot 'TOOLS\Install-Provider-Starter-Settings.ps1'
$doctorPath = Join-Path $PackRoot 'TOOLS\Test-Installed-State.ps1'
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-codex-defaults-' + [guid]::NewGuid().ToString('N'))
$names = @('USERPROFILE', 'LOCALAPPDATA', 'PATH', 'CODEX_HOME')
$saved = @{}
foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }
try {
  # 1. Wiring, read from the scripts themselves.
  $starterText = [IO.File]::ReadAllText($starterPath)
  $codexBranch = [regex]::Match($starterText, "(?s)'Codex' \{.*?\n    \}").Value
  Assert ($codexBranch -match 'Copy-UabsStarterIfMissing[^\n]*\n(?:.*\n)*?\s*Invoke-UabsCodexConfigDefaults -CodexHome \$provHome') 'the Codex branch runs the defaults after the starter template'
  $fn = Get-FunctionAst $starterPath 'Invoke-UabsCodexConfigDefaults'
  Assert ($null -ne $fn) 'Invoke-UabsCodexConfigDefaults exists'
  Assert ($fn.Extent.Text -match 'WhatIfPreference' -and $fn.Extent.Text -match "'--fix'") 'what-if drops --fix'
  $doctorText = [IO.File]::ReadAllText($doctorPath)
  Assert ($doctorText -match "Get-UabsCodexConfigIssues[^\n]*\{ Err \([^\n]*codex_config_defaults\.py --fix") 'the doctor fails the check and names the repair command'

  # 2. The helper and the install step, run for real in a sandbox.
  $userHome = Join-Path $fixture 'home'
  $codexHome = Join-Path $userHome '.codex'
  New-Item -ItemType Directory -Force -Path $codexHome, (Join-Path $fixture 'AppData\Local') | Out-Null
  $env:USERPROFILE = $userHome
  $env:LOCALAPPDATA = Join-Path $fixture 'AppData\Local'
  $env:CODEX_HOME = $null
  . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
  $python = Get-UabsPythonExecutable
  if (-not $python) { throw 'no Python to run codex_config_defaults.py' }
  $env:PATH = (@((Split-Path -Parent $python), (Join-Path $env:SystemRoot 'System32')) -join ';')
  Invoke-Expression $fn.Extent.Text
  $cfg = Join-Path $codexHome 'config.toml'
  $bad = 'model = "gpt-5"' + "`n" + 'personality = "efficient"' + "`n"
  [IO.File]::WriteAllText($cfg, $bad)

  $issues = @(Get-UabsCodexConfigIssues -CodexHome $codexHome)
  Assert ($issues.Count -eq 1 -and $issues[0] -match 'personality = "efficient"') 'the doctor helper reports personality = "efficient"'

  $WhatIfPreference = $true
  $out = (Invoke-UabsCodexConfigDefaults -CodexHome $codexHome 6>&1 | Out-String)
  $WhatIfPreference = $false
  Assert ([IO.File]::ReadAllText($cfg) -ceq $bad) 'what-if leaves the config untouched'
  Assert ($out -match 'Codex defaults: would apply \(repair 1') ("what-if reports one summary line (saw: " + $out.Trim() + ")")
  Assert (-not @(Get-ChildItem -LiteralPath $codexHome -Filter 'config.toml.before-codex-defaults-*.bak').Count) 'what-if writes no backup'

  $out = (Invoke-UabsCodexConfigDefaults -CodexHome $codexHome 6>&1 | Out-String)
  Assert ([IO.File]::ReadAllText($cfg) -notmatch 'personality') 'the install step removes personality = "efficient"'
  Assert ($out -match 'Codex defaults: applied \(repair 1') ("the install step logs one summary line (saw: " + $out.Trim() + ")")
  Assert (@(Get-UabsCodexConfigIssues -CodexHome $codexHome).Count -eq 0) 'the doctor helper is clean after the repair'
  $after = (Get-FileHash -LiteralPath $cfg).Hash
  $baks = @(Get-ChildItem -LiteralPath $codexHome -Filter 'config.toml.before-codex-defaults-*.bak').Count
  $out = (Invoke-UabsCodexConfigDefaults -CodexHome $codexHome 6>&1 | Out-String)
  Assert ((Get-FileHash -LiteralPath $cfg).Hash -eq $after -and @(Get-ChildItem -LiteralPath $codexHome -Filter 'config.toml.before-codex-defaults-*.bak').Count -eq $baks) 'a repeat run writes nothing'
  Assert ($out -match 'Codex defaults: already current') ("a repeat run says so (saw: " + $out.Trim() + ")")

  [IO.File]::WriteAllText($cfg, 'model = [broken' + "`n")
  $threw = $false
  try { $out = (Invoke-UabsCodexConfigDefaults -CodexHome $codexHome *>&1 | Out-String) } catch { $threw = $true }
  Assert (-not $threw) 'a failing run does not fail the install'
  Assert ($out -match 'Codex defaults not applied' -and $out -match 'codex_config_defaults\.py --fix') ("a failing run warns with the repair command (saw: " + $out.Trim() + ")")
} finally {
  foreach ($n in $names) { [Environment]::SetEnvironmentVariable($n, $saved[$n], 'Process') }
  if ($fixture.StartsWith([IO.Path]::GetTempPath(), [StringComparison]::OrdinalIgnoreCase)) { Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue }
}
if ($script:fail) { Write-Host "CODEX DEFAULTS WIRING GATE: FAIL ($script:fail)" -ForegroundColor Red; exit 1 }
Write-Host 'CODEX DEFAULTS WIRING GATE: PASS'
