[CmdletBinding()]
param([string]$PackRoot)
# Installer data-safety regressions: secrets never reach the details log, backups
# never overwrite an earlier backup, rollbacks report what really happened.
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$script:fail = 0
function Assert($ok, $m) { if (-not $ok) { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ } else { Write-Host "  ok   $m" } }
function Import-UabsFunction([string]$File, [string[]]$Names) {
  $errors = $null
  $ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot $File), [ref]$null, [ref]$errors)
  if ($errors.Count) { throw "$File does not parse" }
  foreach ($n in $Names) {
    $def = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $n }, $true)
    if (-not $def) { throw "$n not found in $File" }
    . ([scriptblock]::Create($def.Extent.Text.Replace('function ' + $n, 'function global:' + $n)))
  }
}

$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-installer-safety-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $fixture | Out-Null
try {
  # --- T01: --env values never reach the details log ---------------------------
  Import-UabsFunction 'INSTALL-AIO.ps1' @('Invoke-UabsNative', 'Hide-UabsEnvSecrets', 'Add-UabsDetails', 'Show-UabsTail')
  Import-UabsFunction 'TOOLS\UABS-Common.ps1' @('Add-UabsCallTime')
  function global:Resolve-UabsExecutable($e) { $e }
  $script:UabsDetailsLog = Join-Path $fixture 'details.log'
  $script:UabsCallTimes = New-Object System.Collections.Generic.List[object]
  $secret = 'sk-FIXTURE-0123456789abcdef'
  $env:UABS_FIXTURE_SECRET = $secret
  # The child echoes the key from its environment, as a CLI that prints its config would.
  $echo = @('/d', '/c', 'echo got %UABS_FIXTURE_SECRET%& exit /b 3')
  # cmd ignores the extra tokens; they stand in for `claude mcp add --env K=V`.
  $native = 'Invoke-UabsNative'   # defined in INSTALL-AIO.ps1, imported above
  $ok = & $native $env:COMSPEC (@($echo) + @('--env', ('PERPLEXITY_API_KEY=' + $secret)))
  $log = [IO.File]::ReadAllText($script:UabsDetailsLog)
  Assert (-not $ok) 'failing native call reports failure'
  Assert ($log -notmatch [regex]::Escape($secret)) 'details log does not contain the --env secret'
  Assert ($log -match 'PERPLEXITY_API_KEY=\*\*\*') 'details log names the masked key'
  $masked = @(Hide-UabsEnvSecrets -ArgList @('mcp', 'add', '-e', 'A=abcdef', 'x'))
  Assert (($masked -join ' ') -eq 'mcp add -e A=*** x') '-e short form is masked too'
  # The command timing list keeps the program and its first arguments only.
  Add-UabsCallTime -Exe 'claude.exe' -CmdArgs @('mcp', '--env', ('KEY=' + $secret)) -Clock ([Diagnostics.Stopwatch]::StartNew())
  $timed = (@($script:UabsCallTimes | ForEach-Object { $_.command }) -join "`n")
  Assert ($script:UabsCallTimes.Count -eq 2 -and $timed -match 'KEY=\*\*\*') 'command timing records each call with a masked value'
  Assert ($timed -notmatch [regex]::Escape($secret)) 'command timing does not contain the secret'
  Add-UabsCallTime -Exe 'claude.exe' -CmdArgs @(('KEY=first' + "`n" + $secret)) -Clock ([Diagnostics.Stopwatch]::StartNew())
  Add-UabsCallTime -Exe '' -CmdArgs @('x') -Clock ([Diagnostics.Stopwatch]::StartNew())
  $timed = (@($script:UabsCallTimes | ForEach-Object { $_.command }) -join "`n")
  Assert ($script:UabsCallTimes.Count -eq 3 -and $timed -notmatch [regex]::Escape($secret)) 'a value that spans lines is masked whole and an empty program name records nothing'

  # --- T04/T25: MCP writer backups never collide; writes are atomic -----------
  . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
  $cfg = Join-Path $fixture 'config.toml'
  [IO.File]::WriteAllText($cfg, 'original')
  $b1 = Backup-UabsMcpFile -Path $cfg
  Set-Utf8NoBom -Path $cfg -Text 'after-first-edit'
  $b2 = Backup-UabsMcpFile -Path $cfg
  Set-Utf8NoBom -Path $cfg -Text 'after-second-edit'
  Assert ($b1 -ne $b2) 'two backups in the same second get distinct names'
  Assert ([IO.File]::ReadAllText($b1) -eq 'original') 'the pre-edit backup still holds the original'
  Assert ([IO.File]::ReadAllText($cfg) -eq 'after-second-edit') 'atomic write lands the new text'
  Assert (-not @(Get-ChildItem -LiteralPath $fixture -Filter '*.uabs-tmp-*').Count) 'atomic write leaves no temp file'
  # PowerShell turns $null into '' for a string argument and File.Replace rejects ''
  # as a backup path, so a $null backup silently drops every atomic write to its fallback.
  $nullBackup = @(Get-ChildItem -LiteralPath (Join-Path $PackRoot 'TOOLS'), $PackRoot -Filter '*.ps1' | Select-String -Pattern 'File\]::Replace\([^)]*,\s*\$null\s*\)' | ForEach-Object { $_.Filename + ':' + $_.LineNumber })
  Assert (-not $nullBackup.Count) ('File.Replace never gets a $null backup path (' + ($nullBackup -join ', ') + ')')
  $probe = Join-Path $fixture 'probe.txt'; [IO.File]::WriteAllText($probe, 'a'); $probeTmp = $probe + '.tmp'; [IO.File]::WriteAllText($probeTmp, 'b')
  # A scanner can hold the fresh file for a moment while the parallel gate runs: retry a sharing violation.
  $replaced = $false
  foreach ($try in 1..5) { try { [IO.File]::Replace($probeTmp, $probe, [NullString]::Value); $replaced = $true; break } catch [IO.IOException] { Start-Sleep -Milliseconds 200 } catch { break } }
  Assert ($replaced -and [IO.File]::ReadAllText($probe) -eq 'b') 'File.Replace with [NullString]::Value swaps in place'

  # --- T06: Update-From-GitHub forwards -Force to the bundle update -----------
  $pack = Join-Path $fixture 'pack'
  New-Item -ItemType Directory -Force -Path (Join-Path $pack 'TOOLS'), (Join-Path $pack 'BUNDLED-TOOLS') | Out-Null
  foreach ($f in 'TOOLS\Update-From-GitHub.ps1', 'TOOLS\UABS-Common.ps1', 'BUNDLED-TOOLS\CATALOG.json', 'VERSION.txt') {
    Copy-Item -LiteralPath (Join-Path $PackRoot $f) -Destination (Join-Path $pack $f)
  }
  $argsOut = Join-Path $fixture 'remote-args.txt'
  [IO.File]::WriteAllText((Join-Path $pack 'INSTALL-REMOTE.ps1'), "[IO.File]::WriteAllText('$argsOut', (`$args -join ' ')); exit 0")
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $pack 'TOOLS\Update-From-GitHub.ps1') -Force *> $null
  $seen = if (Test-Path -LiteralPath $argsOut) { [IO.File]::ReadAllText($argsOut) } else { '' }
  Assert ($seen -match '(^| )-Force( |$)') ("-Force reaches INSTALL-REMOTE (saw: '$seen')")

  # --- T07: a bundle skill the user edited keeps its replaced copy ------------
  $prevLocal = $env:LOCALAPPDATA
  $env:LOCALAPPDATA = Join-Path $fixture 'state'
  try {
    . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
    $src = Join-Path $fixture 'skills-src'; $dst = Join-Path $fixture 'apps\skills'
    New-Item -ItemType Directory -Force -Path (Join-Path $src 'alpha'), (Join-Path $src 'beta') | Out-Null
    [IO.File]::WriteAllText((Join-Path $src 'alpha\SKILL.md'), "v1`n"); [IO.File]::WriteAllText((Join-Path $src 'beta\SKILL.md'), "v1`n")
    Sync-UabsProviderSkills -From $src -To $dst -Provider Safety *> $null
    [IO.File]::WriteAllText((Join-Path $dst 'alpha\SKILL.md'), "user edit`n")
    [IO.File]::WriteAllText((Join-Path $src 'alpha\SKILL.md'), "v2`n"); [IO.File]::WriteAllText((Join-Path $src 'beta\SKILL.md'), "v2`n")
    Sync-UabsProviderSkills -From $src -To $dst -Provider Safety *> $null
    $work = Join-Path $fixture 'apps\.uabs-skill-work'
    $edits = Join-Path (Get-UabsStateRoot) 'backups\skill-edits\Safety'
    $keptAlpha = Join-Path $edits 'alpha'
    Assert ([IO.File]::ReadAllText((Join-Path $dst 'alpha\SKILL.md')) -eq "v2`n") 'edited bundle skill is still updated'
    Assert ((Test-Path -LiteralPath (Join-Path $keptAlpha 'SKILL.md')) -and [IO.File]::ReadAllText((Join-Path $keptAlpha 'SKILL.md')) -eq "user edit`n") 'the user-edited copy is kept in the state folder'
    Assert (-not (Test-Path -LiteralPath (Join-Path $edits 'beta'))) 'an unedited skill leaves no kept copy'
    Assert (-not @(Get-ChildItem -LiteralPath $work -Directory -Filter 'replaced-*' -ErrorAction SilentlyContinue).Count) 'no replaced-* folder stays in the provider home'
    # A second edit replaces the kept copy: one per skill, never one per install.
    [IO.File]::WriteAllText((Join-Path $dst 'alpha\SKILL.md'), "second edit`n")
    [IO.File]::WriteAllText((Join-Path $src 'alpha\SKILL.md'), "v3`n")
    Sync-UabsProviderSkills -From $src -To $dst -Provider Safety *> $null
    Assert ([IO.File]::ReadAllText((Join-Path $keptAlpha 'SKILL.md')) -eq "second edit`n" -and @(Get-ChildItem -LiteralPath $edits -Directory).Count -eq 1) 'the kept copy is the newest edit only'
  } finally { $env:LOCALAPPDATA = $prevLocal }

  # --- T08: backup pruning spares the user's own .bak and the oldest backup ---
  $home2 = Join-Path $fixture 'home'; $claude2 = Join-Path $home2 '.claude'
  New-Item -ItemType Directory -Force -Path $claude2 | Out-Null
  [IO.File]::WriteAllText((Join-Path $claude2 'settings.json.bak'), 'mine')
  $day = [DateTime]'2026-01-01'
  foreach ($i in 1..6) {
    $b = Join-Path $claude2 ("settings.json.bak-2026010{0}-000000" -f $i)
    [IO.File]::WriteAllText($b, "b$i"); [IO.File]::SetCreationTimeUtc($b, $day.AddDays($i))
  }
  $savedHome = $env:USERPROFILE; $savedLocal2 = $env:LOCALAPPDATA
  try {
    $env:USERPROFILE = $home2; $env:LOCALAPPDATA = Join-Path $home2 'AppData\Local'
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TOOLS\Clean-StaleState.ps1') -PackRoot $PackRoot -SkipSkills -Apply *> $null
  } finally { $env:USERPROFILE = $savedHome; $env:LOCALAPPDATA = $savedLocal2 }
  $left = @(Get-ChildItem -LiteralPath $claude2 -Filter 'settings.json.bak-*' | ForEach-Object Name | Sort-Object)
  Assert (Test-Path -LiteralPath (Join-Path $claude2 'settings.json.bak')) "the user's own settings.json.bak is never pruned"
  Assert (($left -join ',') -eq 'settings.json.bak-20260101-000000,settings.json.bak-20260104-000000,settings.json.bak-20260105-000000,settings.json.bak-20260106-000000') ("newest three and the oldest backup kept (left: " + ($left -join ',') + ')')
}
finally {
  Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
}
if ($script:fail) { Write-Host "Installer safety: $($script:fail) failure(s)"; exit 1 }
Write-Host 'Installer safety: PASS'
exit 0
