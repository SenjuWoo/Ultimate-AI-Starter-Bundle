# Select one user-owned Python for agents and uv. Does not delete any runtime.
# -Apply writes only PATH and the documented runtime settings, with rollback.
[CmdletBinding()]
param(
  [string]$Python,
  [switch]$Apply,
  [ValidateSet('User','Process')][string]$Scope = 'User',
  # A provider-scoped AIO run can share Python without editing unselected Hermes.
  [switch]$SkipHermesBinding
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'UABS-Common.ps1')
if (-not $Python) {
  # Reuse the user's configured shared interpreter when it still works. A
  # non-interactive install otherwise inherits the host agent's PATH and picks a
  # private runtime the user never chose.
  $configured = [Environment]::GetEnvironmentVariable('UABS_PYTHON','User')
  if ($configured -and (Test-Path -LiteralPath $configured -PathType Leaf)) {
    $probe = @(Get-UabsNativeStdout -Exe $configured -CmdArgs @('-I','-c','import json,sys;print(json.dumps(dict(exe=sys.executable,base=sys.base_prefix,prefix=sys.prefix,version=sys.version.split()[0])))'))
    if ($LASTEXITCODE -eq 0 -and $probe.Count) {
      $pi = ($probe -join '') | ConvertFrom-Json
      if ($pi.base -ceq $pi.prefix) { $Python = $configured }
    }
  }
}
if (-not $Python) {
  # Re-select the user's working PATH after an upgrade, even if the old binding
  # points at an interpreter they removed. This never downloads a replacement.
  $previousSelection = $env:UABS_PYTHON; $selectionPath = $env:Path
  try {
    if ($Scope -eq 'User') { Refresh-ProcessPath }
    $env:UABS_PYTHON = $null; $Python = Get-UabsPythonExecutable
  } finally { $env:UABS_PYTHON = $previousSelection; $env:Path = $selectionPath }
}
if (-not $Python) { throw 'No runnable Python found. Install one shared base Python first.' }
$raw = @(Get-UabsNativeStdout -Exe $Python -CmdArgs @('-I','-c','import json,sys;print(json.dumps(dict(exe=sys.executable,base=sys.base_prefix,prefix=sys.prefix,version=sys.version.split()[0])))'))
if ($LASTEXITCODE -ne 0 -or -not $raw.Count) { throw 'Selected Python does not run.' }
$info = ($raw -join '') | ConvertFrom-Json
if ($info.base -cne $info.prefix -or (Test-UabsPrivateRuntimePath $info.exe)) { throw 'Choose a base Python installation, not an agent or tool virtual environment.' }
$resolved = [IO.Path]::GetFullPath([string]$info.exe)
if (-not (Test-Path -LiteralPath $resolved -PathType Leaf)) { throw 'Resolved Python executable is missing.' }
Write-Host ('Shared Python candidate: ' + $info.version + ' at ' + $resolved)
if (-not $Apply) { Write-Host 'Check only. Use -Apply to configure PATH and disable extra uv runtime downloads.'; return }
# Preserve the unrelated PATH entries and deduplicate only exact directory names.
$old = @{}; $oldProcess = @{}
foreach ($key in @('Path','UABS_PYTHON','UV_PYTHON','UV_PYTHON_DOWNLOADS','PYTHONUTF8','PYTHON_MANAGER_AUTOMATIC_INSTALL')) {
  $old[$key] = [Environment]::GetEnvironmentVariable($key, $Scope)
  $oldProcess[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}
$base = Split-Path -Parent $resolved
# Keep a working launcher/manager alias so future user upgrades remain the default.
$probePath = $env:Path; $alreadyDefault = $false
try {
  if ($Scope -eq 'User') { Refresh-ProcessPath }
  $current = @(Get-UabsNativeStdout -Exe 'python' -CmdArgs @('-I','-c','import json,sys;print(json.dumps(sys.executable))'))
  if ($LASTEXITCODE -eq 0 -and $current.Count) { $alreadyDefault = ([string]($current[-1] | ConvertFrom-Json) -ieq $resolved) }
} finally { $env:Path = $probePath }
$dirs = @()
if (-not $alreadyDefault) {
  $dirs += $base
  $scripts = Join-Path $base 'Scripts'
  if (Test-Path -LiteralPath $scripts -PathType Container) { $dirs += $scripts }
}
$dirs += @(([string]$old['Path']) -split ';' | Where-Object { $_ })
$seen = @{}; $unique = @()
foreach ($dir in $dirs) {
  $key = [Environment]::ExpandEnvironmentVariables($dir).TrimEnd('\').ToLowerInvariant()
  if (-not $seen.ContainsKey($key)) { $seen[$key] = $true; $unique += $dir }
}
$desired = @{ Path=($unique -join ';'); UABS_PYTHON=$resolved; UV_PYTHON=$resolved; UV_PYTHON_DOWNLOADS='never'; PYTHONUTF8='1'; PYTHON_MANAGER_AUTOMATIC_INSTALL='false' }
# Compare before write: a repeat install whose six values already match writes
# no registry value, broadcasts nothing and leaves no backup behind.
$changedKeys = @($desired.Keys | Where-Object { [string]$old[$_] -cne [string]$desired[$_] })
# Backup is local state, never a portable provider template or repository file.
$backup = $null
if ($Scope -eq 'User' -and $changedKeys.Count) {
  $backupDir = Join-Path (Get-UabsStateRoot) 'backups\shared-python'
  New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
  $backup = Join-Path $backupDir ((Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.json')
  [IO.File]::WriteAllText($backup, ($old | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
}
# Neutralize WindowsApps python stubs registered in App Paths: stock
# Windows 11 ships a python.exe alias there that only opens the Microsoft
# Store ("Python was not found...") and shadows the real interpreter in
# agent tool shells whose PATH order differs. Remove only entries pointing
# into WindowsApps; record them for rollback.
$removedStubs = @()
function Remove-UabsPythonStub {
  foreach ($n in @('python.exe','python3.exe','py.exe')) {
    $k = "HKCU:\Software\Microsoft\Windows\CurrentVersion\App Paths\$n"
    if (Test-Path $k) {
      $def = (Get-ItemProperty -Path $k -ErrorAction SilentlyContinue).'(default)'
      if ($def -match '(?i)WindowsApps') {
        $script:removedStubs += [pscustomobject]@{ Name=$n; Key=$k; Default=$def }
        Remove-Item $k -Recurse -Force
        Write-Host ('Removed WindowsApps python stub from App Paths: ' + $n)
      }
    }
  }
}
try {
  foreach ($key in $changedKeys) { [Environment]::SetEnvironmentVariable($key, $desired[$key], $Scope) }
  if ($Scope -eq 'User') {
    Refresh-ProcessPath
    # An installer launched from an agent venv still has that venv ahead of the
    # persisted user PATH. Put the chosen base first for this process so the
    # verification and every child see the shared interpreter.
    $env:Path = (@($base) + @($env:Path -split ';' | Where-Object {
      $_ -and $_.TrimEnd('\') -ine $base.TrimEnd('\')
    })) -join ';'
  }
  foreach ($key in @('UABS_PYTHON','UV_PYTHON','UV_PYTHON_DOWNLOADS','PYTHONUTF8','PYTHON_MANAGER_AUTOMATIC_INSTALL')) {
    [Environment]::SetEnvironmentVariable($key, $desired[$key], 'Process')
  }
  $got = @(Get-UabsNativeStdout -Exe 'python' -CmdArgs @('-I','-c','import json,sys;print(json.dumps(sys.executable))'))
  if ($LASTEXITCODE -eq 0 -and $got.Count) { $got[-1] = [string]($got[-1] | ConvertFrom-Json) }
  if ($LASTEXITCODE -ne 0 -or $got[-1] -ine $resolved) { throw 'PATH verification failed; prior environment will be restored.' }
  foreach ($key in $desired.Keys) {
    if ([Environment]::GetEnvironmentVariable($key, $Scope) -cne $desired[$key]) { throw ('Environment verification failed: ' + $key) }
  }
  if ($Scope -eq 'User') { Remove-UabsPythonStub }
} catch {
  foreach ($s in $removedStubs) {
    New-Item -Path $s.Key -Force | Out-Null
    New-ItemProperty -Path $s.Key -Name '(default)' -Value $s.Default -Force | Out-Null
  }
  foreach ($key in $old.Keys) {
    [Environment]::SetEnvironmentVariable($key, $old[$key], $Scope)
    [Environment]::SetEnvironmentVariable($key, $oldProcess[$key], 'Process')
  }
  throw
}
if ($Scope -eq 'User' -and -not $SkipHermesBinding) { & (Join-Path $PSScriptRoot 'Set-HermesSharedPython.ps1') }
if ($changedKeys.Count) { Write-Host ('Configured shared Python ' + $info.version + '; uv runtime downloads disabled. Backup: ' + $backup) }
else { Write-Host ('Shared Python ' + $info.version + ' already configured; nothing written.') }
Write-Host 'Reopen agent apps to inherit the new environment. Tool dependency environments stay isolated.'
