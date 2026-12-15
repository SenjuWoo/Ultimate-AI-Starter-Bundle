# Make the Windows user PATH reach bash, so installed tools and owner-forge shims
# answer by bare name in every shell mode an agent uses.
#
# Why this exists: Git bash builds its own PATH and does not inherit the Windows
# user PATH, so `uabs-toolbox`, `rwforge`, `cpforge` and the rest resolved in
# cmd/PowerShell but not in `bash -c` (the mode tool calls use), `bash -lc` or
# `bash -ic`. An agent then concluded the forge shims "mangle paths" and fell
# back to `cmd //c`, which is both wrong and slower.
#
# What it writes:
#   %USERPROFILE%\.uabs\bash-tool-path.sh   marker-guarded snippet, regenerated
#                                           here on every install
#   BASH_ENV (user variable)                -> the snippet, so `bash -c` sources it
#   ~/.bashrc, ~/.profile                   -> a marker-guarded `source` line each
#
# Entries are appended, never prepended: bash's own /usr/bin and /bin keep
# priority, so a Windows folder can never shadow a coreutil. Nothing is
# downloaded and the user PATH itself is not modified.
[CmdletBinding()]
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'UABS-Common.ps1')

$markerStart = '# >>> uabs tool path >>>'
$markerEnd = '# <<< uabs tool path <<<'

function ConvertTo-UabsPosixPath([string]$windowsPath) {
  if (-not $windowsPath) { return $null }
  $p = [Environment]::ExpandEnvironmentVariables($windowsPath).Trim().TrimEnd('\')
  if (-not $p) { return $null }
  if ($p -match '^([A-Za-z]):(.*)$') {
    $drive = $Matches[1].ToLowerInvariant()
    $rest = ($Matches[2] -replace '\\', '/')
    return "/$drive$rest"
  }
  # UNC or already-POSIX entry: leave alone rather than guess.
  return $null
}

function Get-UabsBashPathEntries {
  $entries = [System.Collections.Generic.List[string]]::new()
  $seen = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
  foreach ($scope in @('User', 'Machine')) {
    $raw = [Environment]::GetEnvironmentVariable('Path', $scope)
    if (-not $raw) { continue }
    foreach ($item in ($raw -split ';')) {
      $trimmed = $item.Trim()
      if (-not $trimmed) { continue }
      $expanded = [Environment]::ExpandEnvironmentVariables($trimmed).TrimEnd('\')
      # Only folders that exist now: a stale PATH entry is not a tool. Some
      # entries are ACL-protected (the machine PATH names the SYSTEM profile's
      # WindowsApps folder), and Test-Path throws "Access is denied" for those
      # under -ErrorAction Stop; even caught, every install transcript logged a
      # TerminatingError. Directory.Exists answers false instead of throwing.
      $exists = $false
      try { $exists = [IO.Directory]::Exists($expanded) } catch { $exists = $false }
      if (-not $exists) { continue }
      $posix = ConvertTo-UabsPosixPath $trimmed
      if (-not $posix) { continue }
      if ($seen.Add($posix)) { $entries.Add($posix) }
    }
  }
  return $entries
}

function Get-UabsBashSnippet([string[]]$entries) {
  $sb = [System.Text.StringBuilder]::new()
  [void]$sb.AppendLine($markerStart)
  [void]$sb.AppendLine('# Bundle-owned: Windows PATH folders appended for bash, regenerated on every install.')
  [void]$sb.AppendLine('# Appended (not prepended) so bash coreutils always win a name clash.')
  [void]$sb.AppendLine('for _uabs_dir in \')
  foreach ($entry in $entries) {
    [void]$sb.AppendLine('  "' + $entry + '" \')
  }
  [void]$sb.AppendLine('; do')
  [void]$sb.AppendLine('  case ":$PATH:" in')
  [void]$sb.AppendLine('    *":$_uabs_dir:"*) ;;')
  [void]$sb.AppendLine('    *) if [ -d "$_uabs_dir" ]; then PATH="${PATH}:$_uabs_dir"; export PATH; fi ;;')
  [void]$sb.AppendLine('  esac')
  [void]$sb.AppendLine('done')
  [void]$sb.AppendLine('unset _uabs_dir')
  [void]$sb.AppendLine($markerEnd)
  return $sb.ToString()
}

# Replace our marker block in a profile file, or append one. Any other content
# in the file is preserved byte for byte. The block carries the same markers as
# the snippet so a re-run finds and replaces it instead of appending again.
function Update-UabsProfileFile {
  param([string]$Path, [string]$Snippet, [string]$SourceLine)
  $existing = ''
  if (Test-Path -LiteralPath $Path -PathType Leaf) {
    $existing = [IO.File]::ReadAllText($Path)
  }
  $block = $markerStart + "`n" + $SourceLine + "`n" + $markerEnd
  $pattern = [regex]::Escape($markerStart) + '.*?' + [regex]::Escape($markerEnd)
  # -match does not take RegexOptions, and without Singleline `.` cannot cross
  # the newline between the markers, so the block would never be found and
  # every run would append another copy.
  $options = [Text.RegularExpressions.RegexOptions]::Singleline
  if ([regex]::IsMatch($existing, $pattern, $options)) {
    $updated = [regex]::Replace($existing, $pattern, { param($m) $block }, $options)
  } else {
    $sep = ''
    if ($existing.Length -and -not $existing.EndsWith("`n")) { $sep = "`n" }
    $updated = $existing + $sep + $block + "`n"
  }
  if ($updated -ceq $existing) { return $false }
  if (Test-Path -LiteralPath $Path -PathType Leaf) {
    $backupRoot = Join-Path (Get-UabsStateRoot) 'backups\bash-profile'
    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
    Copy-Item -LiteralPath $Path -Destination (Join-Path $backupRoot ((Split-Path -Leaf $Path) + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))) -Force
  }
  # LF endings: a CRLF .bashrc breaks `source` on some Git bash builds.
  [IO.File]::WriteAllText($Path, ($updated -replace "`r`n", "`n"), (New-Object Text.UTF8Encoding $false))
  return $true
}

$stateRoot = Get-UabsStateRoot
$snippetFile = Join-Path $stateRoot 'bash-tool-path.sh'
$entries = @(Get-UabsBashPathEntries)
$snippet = Get-UabsBashSnippet -entries $entries

if ($CheckOnly) {
  $problems = @()
  if (-not (Test-Path -LiteralPath $snippetFile -PathType Leaf)) {
    $problems += 'bash tool path snippet missing'
  } else {
    $current = [IO.File]::ReadAllText($snippetFile)
    if ($current -cne $snippet) { $problems += 'bash tool path snippet is stale' }
  }
  if ([Environment]::GetEnvironmentVariable('BASH_ENV', 'User') -ine $snippetFile) {
    $problems += 'BASH_ENV user variable not set to the snippet'
  }
  foreach ($name in @('.bashrc', '.profile')) {
    $p = Join-Path $env:USERPROFILE $name
    if (-not (Test-Path -LiteralPath $p -PathType Leaf) -or
        ([IO.File]::ReadAllText($p) -notmatch [regex]::Escape($snippetFile.Replace('\', '/')))) {
      $problems += "$name does not source the snippet"
    }
  }
  if ($problems.Count) {
    Write-Output ('BASH TOOL PATH: ' + ($problems -join '; '))
    exit 1
  }
  Write-Output ("BASH TOOL PATH: OK ($($entries.Count) folders)")
  exit 0
}

New-Item -ItemType Directory -Force -Path $stateRoot | Out-Null
$previous = ''
if (Test-Path -LiteralPath $snippetFile -PathType Leaf) { $previous = [IO.File]::ReadAllText($snippetFile) }
# Compare before write: an unchanged snippet keeps its bytes and its mtime.
if ($previous -cne $snippet) { [IO.File]::WriteAllText($snippetFile, $snippet, (New-Object Text.UTF8Encoding $false)) }
if (-not (Test-Path -LiteralPath $snippetFile -PathType Leaf)) { throw 'bash tool path snippet was not written.' }
if ($previous -cne $snippet) {
  $backupRoot = Join-Path $stateRoot 'backups\bash-tool-path'
  New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
  if ($previous) {
    [IO.File]::WriteAllText((Join-Path $backupRoot ((Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.sh')), $previous, (New-Object Text.UTF8Encoding $false))
  }
  Write-UabsOk ("bash tool path snippet written ($($entries.Count) folders)")
} else {
  Write-UabsOk ("bash tool path snippet current ($($entries.Count) folders)")
}

# BASH_ENV is what makes `bash -c` (the mode tool calls use) read the snippet.
$posixSnippet = $snippetFile.Replace('\', '/')
$oldBashEnv = [Environment]::GetEnvironmentVariable('BASH_ENV', 'User')
if ($oldBashEnv -ine $snippetFile) {
  [Environment]::SetEnvironmentVariable('BASH_ENV', $snippetFile, 'User')
  if ([Environment]::GetEnvironmentVariable('BASH_ENV', 'User') -ine $snippetFile) {
    [Environment]::SetEnvironmentVariable('BASH_ENV', $oldBashEnv, 'User')
    throw 'BASH_ENV verification failed; original restored.'
  }
  Write-UabsOk 'BASH_ENV set so bash -c sees the user PATH'
} else {
  Write-UabsOk 'BASH_ENV already set'
}
# Current process too, so this run's own child shells behave the same way.
$env:BASH_ENV = $snippetFile

$sourceLine = "if [ -f `"$posixSnippet`" ]; then . `"$posixSnippet`"; fi"
foreach ($name in @('.bashrc', '.profile')) {
  $profilePath = Join-Path $env:USERPROFILE $name
  if (Update-UabsProfileFile -Path $profilePath -Snippet $snippet -SourceLine $sourceLine) {
    Write-UabsOk "$name sources the bash tool path"
  } else {
    Write-UabsOk "$name already sources the bash tool path"
  }
}
