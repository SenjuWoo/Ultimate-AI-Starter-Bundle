<#
.SYNOPSIS
  Instruction files carry no bundle marker lines; the instruction ledger
  (instruction-blocks.json in the state folder) says where the bundle's blocks are.

.DESCRIPTION
  Runs the installer's own writers (Update-UabsInstructionProfile,
  Update-UabsClaudeAgentTeam, Install-UabsPreambleBlock) and UNINSTALL.ps1 in an
  isolated temp home and proves:
    fresh write leaves zero marker lines and matches INSTRUCTION-FILES\CLAUDE.md;
    a second run is byte-identical and makes no backup;
    changed bundle text replaces its block in place; user text before, between
    and after the blocks is kept;
    a hand-edited block is found by its first and last lines and replaced;
    what the local post-install hook writes into a block is recorded, not
    reported as a hand edit, and never backed up twice; a real one still is;
    a block that cannot be found is reported, its remnant stays as user text and
    one fresh block is written (no silent second copy of the bundle's text);
    a file with markers from an older release migrates (also with a stale ledger);
    a missing ledger converges back to the same bytes;
    uninstall removes exactly the bundle text and the ledger entry, and reports
    a file it cannot judge without the ledger.
  Exit 1 when any check fails.
#>
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$PackRoot = [IO.Path]::GetFullPath($PackRoot)

$results = New-Object System.Collections.Generic.List[object]
function Check([string]$Name, [bool]$Ok, [string]$Detail = '') {
  $results.Add(@{ Name = $Name; Ok = $Ok })
  if ($Ok) { Write-Host ('PASS  ' + $Name) -ForegroundColor Green }
  else { Write-Host ('FAIL  ' + $Name + $(if ($Detail) { ' :: ' + $Detail } else { '' })) -ForegroundColor Red }
}

$envNames = @('USERPROFILE', 'HOME', 'LOCALAPPDATA', 'APPDATA', 'CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'HERMES_HOME',
  'GROK_HOME', 'KIMI_CODE_HOME', 'ANTIGRAVITY_HOME', 'UABS_UNINSTALL_SANDBOX', 'UABS_UNINSTALL_ENV_STORE', 'UABS_PROFILE_ROOT')
$savedEnv = @{}
foreach ($n in $envNames) { $savedEnv[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }
$T = Join-Path ([IO.Path]::GetTempPath()) ('uabs-ledger-test-' + [guid]::NewGuid().ToString('N').Substring(0, 10))
$exitCode = 1
try {
  $H = Join-Path $T 'home'
  $L = Join-Path $H 'AppData\Local'
  $claude = Join-Path $H '.claude'
  New-Item -ItemType Directory -Force -Path $L, (Join-Path $H 'AppData\Roaming'), $claude | Out-Null
  $env:USERPROFILE = $H; $env:HOME = $H; $env:LOCALAPPDATA = $L; $env:APPDATA = Join-Path $H 'AppData\Roaming'
  $env:CLAUDE_CONFIG_DIR = $claude; $env:CODEX_HOME = Join-Path $H '.codex'; $env:HERMES_HOME = Join-Path $L 'hermes'
  $env:GROK_HOME = Join-Path $H '.grok'; $env:KIMI_CODE_HOME = Join-Path $H '.kimi-code'; $env:ANTIGRAVITY_HOME = Join-Path $H '.gemini\config'
  $env:UABS_PROFILE_ROOT = Join-Path $T 'profile'
  . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
  $script:warned = New-Object System.Collections.Generic.List[string]
  function Write-UabsWarn([string]$m) { $script:warned.Add($m) }
  function Write-UabsOk([string]$m) { }
  $ledger = Join-Path $L 'Ultimate-AI-Starter-Bundle\instruction-blocks.json'
  $soulF = Join-Path $PackRoot '2-PREAMBLES\SOUL.md'
  $aioF = Join-Path $PackRoot '0-NATIVE-REASONING\AIO-INSTRUCTION.md'
  $soulLine = (([IO.File]::ReadAllText($soulF)).Trim() -split '\r?\n')[0]
  $team = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\claude-team\AGENT-TEAM.md'))
  $teamFirst = (($team.Trim()) -split '\r?\n')[0]
  $profile = "# Operator profile (private; this PC only)`n- Prefers tea.`n- Metric units.`n- Answers in English."
  $crlf = "`r`n"
  function Wire([string]$Path, [string]$TeamText, [string]$ProfileText) {
    # The installer's order: agent team, personal profile, then the preamble.
    $w = @{}
    $w.Team = Update-UabsClaudeAgentTeam -Path $Path -Text $TeamText
    $w.Profile = Update-UabsInstructionProfile -Path $Path -Text $ProfileText
    Install-UabsPreambleBlock -Path $Path -SoulFile $soulF -AioFile $aioF
    return $w
  }
  function Markers([string]$Path) { ([regex]::Matches([IO.File]::ReadAllText($Path), '(?m)^.*<!--')).Count }
  function Count([string]$Text, [string]$Needle) { ([regex]::Matches($Text, [regex]::Escape($Needle))).Count }
  function Baks([string]$Dir) { @(Get-ChildItem -LiteralPath $Dir -Filter '*.bak' -File -ErrorAction SilentlyContinue).Count }
  function Names([string]$Path) {
    $e = (Read-UabsInstructionLedger $ledger)[(Get-UabsInstructionLedgerKey $Path)]
    if (-not $e) { return '' }
    return (@($e.blocks | ForEach-Object { $_.name }) -join ',')
  }
  function Norm([string]$s) { ($s.Trim() -replace '\r?\n', "`r`n") }

  # ---- 1. fresh write ---------------------------------------------------------
  $md = Join-Path $claude 'CLAUDE.md'
  [void](Wire $md $team $profile)
  $fresh = [IO.File]::ReadAllText($md)
  Check 'fresh write: zero marker lines' ((Markers $md) -eq 0) ([string](Markers $md))
  Check 'fresh write: one soul copy' ((Count $fresh $soulLine) -eq 1)
  Check 'fresh write: ledger records profile, agent team and preamble in file order' ((Names $md) -eq 'UABS-PROFILE,agent-team:start,UABS-PREAMBLE') (Names $md)
  $profSection = (Norm $profile) + $crlf + $crlf
  # The shipped copy is stored as git checks it out (LF); the installer writes CRLF.
  $shipped = [IO.File]::ReadAllText((Join-Path $PackRoot 'INSTRUCTION-FILES\CLAUDE.md')) -replace '\r?\n', "`r`n"
  Check 'fresh write: without its profile section the file is INSTRUCTION-FILES\CLAUDE.md byte for byte' ($fresh.StartsWith($profSection, [StringComparison]::Ordinal) -and $fresh.Substring($profSection.Length) -ceq $shipped)
  Check 'fresh write: restored text has each block once' (((Count (Get-UabsInstructionText $md) '<!-- UABS-PROFILE -->') -eq 1) -and ((Count (Get-UabsInstructionText $md) '<!-- agent-team:start -->') -eq 1) -and ((Count (Get-UabsInstructionText $md) '<!-- UABS-PREAMBLE -->') -eq 1))

  # ---- 2. second run ----------------------------------------------------------
  $bytes1 = [IO.File]::ReadAllBytes($md); $ledger1 = [IO.File]::ReadAllBytes($ledger); $baks1 = Baks $claude
  $w = Wire $md $team $profile
  Check 'second run: writers report no change' (-not $w.Team -and -not $w.Profile)
  Check 'second run: file and ledger byte-identical, no backup' (([Convert]::ToBase64String([IO.File]::ReadAllBytes($md)) -ceq [Convert]::ToBase64String($bytes1)) -and ([Convert]::ToBase64String([IO.File]::ReadAllBytes($ledger)) -ceq [Convert]::ToBase64String($ledger1)) -and ((Baks $claude) -eq $baks1))

  # ---- 3. user text before, between and after; update in place -----------------
  $before = '# My rules' + $crlf + 'Keep answers short.' + $crlf + $crlf
  $between1 = 'My note between profile and team.' + $crlf + $crlf
  $between2 = 'My note between team and contract.' + $crlf + $crlf
  $after = $crlf + 'My closing note.' + $crlf
  $teamAt = $fresh.IndexOf($teamFirst); $soulAt = $fresh.IndexOf($soulLine)
  $edited = $before + $fresh.Substring(0, $teamAt) + $between1 + $fresh.Substring($teamAt, $soulAt - $teamAt) + $between2 + $fresh.Substring($soulAt) + $after
  [IO.File]::WriteAllText($md, $edited, (New-Object Text.UTF8Encoding $false))
  [void](Wire $md $team $profile)
  $kept = [IO.File]::ReadAllText($md)
  Check 'user text: before, between and after the blocks kept once each' (((Count $kept $before) -eq 1) -and ((Count $kept $between1) -eq 1) -and ((Count $kept $between2) -eq 1) -and ((Count $kept 'My closing note.') -eq 1))
  # Update-UabsInstructionProfile keeps the profile first in the file (after any
  # pack block), as it did with markers; the other blocks stay where they are.
  Check 'user text: team stays where it was, the profile keeps its place at the top' ($kept.StartsWith($profSection + $before + $between1 + (Norm $team) + $crlf + $crlf + $between2, [StringComparison]::Ordinal))
  $stable = [IO.File]::ReadAllBytes($md); $baks2 = Baks $claude
  [void](Wire $md $team $profile)
  Check 'user text: the next run is byte-identical with no backup' (([Convert]::ToBase64String([IO.File]::ReadAllBytes($md)) -ceq [Convert]::ToBase64String($stable)) -and ((Baks $claude) -eq $baks2))
  $team2 = $team.TrimEnd() + "`r`n- One more routing rule for this test."
  $profile2 = $profile.Replace('Prefers tea.', 'Prefers coffee.')
  $expected = [IO.File]::ReadAllText($md).Replace((Norm $team), (Norm $team2)).Replace((Norm $profile), (Norm $profile2))
  $w = Wire $md $team2 $profile2
  $updated = [IO.File]::ReadAllText($md)
  Check 'update: changed team and profile replace their blocks in place (exact expected bytes)' ($w.Team -and $w.Profile -and $updated -ceq $expected)
  Check 'update: no marker lines, one copy of each block' (((Markers $md) -eq 0) -and ((Count $updated $teamFirst) -eq 1) -and ((Count $updated 'Prefers tea.') -eq 0) -and ((Count $updated 'Prefers coffee.') -eq 1) -and ((Count $updated $soulLine) -eq 1))

  # ---- 4. hand-edited block: found by its first and last lines ------------------
  $teamLines = @((Norm $team2) -split "`r`n")
  $middle = $teamLines[[int]($teamLines.Count / 2)]
  [IO.File]::WriteAllText($md, $updated.Replace($middle, 'A LINE THE USER EDITED INSIDE THE BLOCK'), (New-Object Text.UTF8Encoding $false))
  Check 'hand-edited block: reported as edited by name' (@((Read-UabsInstructionFile -Path $md).Edited) -contains 'agent-team:start')
  $script:warned.Clear()
  [void](Read-UabsInstructionFile -Path $md -Warn)   # an earlier step that only reads must not double the warning
  [void](Update-UabsClaudeAgentTeam -Path $md -Text $team2)
  Check 'hand-edited block: located by its first and last lines and replaced with the bundle text' ([IO.File]::ReadAllText($md) -ceq $updated) ($script:warned -join ' | ')
  Check 'hand-edited block: one warning names the edited block before it is rewritten' (($script:warned.Count -eq 1) -and ($script:warned[0] -like '*agent-team:start block was edited by hand*')) ($script:warned -join ' | ')

  # ---- 4b. the local post-install hook is not a hand edit ------------------------
  # The hook rewrites a line inside a block after every successful install.
  $hooked = $updated.Replace($middle, 'A LINE THE LOCAL HOOK WRITES')
  function HookedInstall { [void](Wire $md $team2 $profile2); [IO.File]::WriteAllText($md, $hooked, (New-Object Text.UTF8Encoding $false)); Sync-UabsInstructionLedger }
  HookedInstall
  $script:warned.Clear()
  HookedInstall
  Check 'post-install hook: its edit is recorded, the next install does not report a hand edit' ($script:warned.Count -eq 0) ($script:warned -join ' | ')
  $baksHook = Baks $claude
  HookedInstall
  Check 'post-install hook: an identical backup is not taken again' (((Baks $claude) -eq $baksHook) -and ($script:warned.Count -eq 0)) ('{0} -> {1}' -f $baksHook, (Baks $claude))
  [IO.File]::WriteAllText($md, $hooked.Replace('A LINE THE LOCAL HOOK WRITES', 'A LINE THE USER WROTE LATER'), (New-Object Text.UTF8Encoding $false))
  [void](Wire $md $team2 $profile2)
  $handBaks = @(Get-ChildItem -LiteralPath $claude -Filter '*.bak' -File | Where-Object { [IO.File]::ReadAllText($_.FullName).Contains('A LINE THE USER WROTE LATER') }).Count
  Check 'post-install hook: a real hand edit is still reported and backed up' ((@($script:warned | Where-Object { $_ -like '*was edited by hand*' }).Count -eq 1) -and $handBaks -eq 1 -and ([IO.File]::ReadAllText($md) -ceq $updated)) (($script:warned -join ' | ') + ' backups: ' + $handBaks)

  # Cleanup may remove an older backup right after the install, so only the newest one counts as "already saved".
  $spare = Join-Path $claude 'SPARE.md'
  $versions = @('first', 'second') | ForEach-Object { , (New-Object Text.UTF8Encoding $false).GetBytes($_) }
  foreach ($i in 0, 1) {
    $bak = $spare + ".before-test-$i.bak"
    # Made one after the other; the later one keeps an older LastWriteTime from its source, as Copy-Item does.
    [IO.File]::WriteAllBytes($bak, $versions[$i]); $item = Get-Item -LiteralPath $bak
    $item.CreationTimeUtc = [datetime]::UtcNow.AddMinutes($i - 5); $item.LastWriteTimeUtc = [datetime]::UtcNow.AddHours(-$i - 1)
  }
  Check 'backups: only the newest copy makes a new one unnecessary' ((Test-UabsInstructionBackedUp $spare $versions[1]) -and -not (Test-UabsInstructionBackedUp $spare $versions[0]))
  foreach ($i in 0, 1) { Remove-Item -LiteralPath ($spare + ".before-test-$i.bak") -Force }

  # A provider the install did not write: its hand edit is there before the hook runs.
  [IO.File]::WriteAllText($md, $updated.Replace($middle, 'AN EDIT FROM BEFORE THE HOOK'), (New-Object Text.UTF8Encoding $false))
  Sync-UabsInstructionLedger -EditedBefore @(Get-UabsEditedInstructionFiles | ForEach-Object { $_.Path })
  $script:warned.Clear()
  [void](Wire $md $team2 $profile2)
  Check 'post-install hook: an edit from before the hook is still reported' (@($script:warned | Where-Object { $_ -like '*was edited by hand*' }).Count -eq 1) ($script:warned -join ' | ')

  # ---- 5. block that cannot be found ---------------------------------------------
  [IO.File]::WriteAllText($md, $updated.Replace($teamFirst, '## My own agent notes'), (New-Object Text.UTF8Encoding $false))
  $state = Read-UabsInstructionFile -Path $md
  Check 'unlocatable block: reported by name' (@($state.Missing) -contains 'agent-team:start') (@($state.Missing) -join ',')
  $script:warned.Clear()
  [void](Wire $md $team2 $profile2)
  $after5 = [IO.File]::ReadAllText($md)
  Check 'unlocatable block: the installer warns once per writer and names the file' (@($script:warned | Where-Object { $_ -match 'agent-team:start' -and $_.Contains($md) }).Count -ge 1)
  Check 'unlocatable block: remnant kept as user text, exactly one fresh team block, no marker lines' (((Count $after5 '## My own agent notes') -eq 1) -and ((Count (Get-UabsInstructionText $md) '<!-- agent-team:start -->') -eq 1) -and ((Count $after5 $teamFirst) -eq 1) -and ((Markers $md) -eq 0))
  $script:warned.Clear()
  $b5 = [IO.File]::ReadAllBytes($md)
  [void](Wire $md $team2 $profile2)
  Check 'unlocatable block: the ledger converged; next run silent and byte-identical' (($script:warned.Count -eq 0) -and ([Convert]::ToBase64String([IO.File]::ReadAllBytes($md)) -ceq [Convert]::ToBase64String($b5)))

  # ---- 6. legacy marked file -----------------------------------------------------
  $legacyMd = Join-Path $H 'legacy\CLAUDE.md'
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $legacyMd) | Out-Null
  $ref = Join-Path $H 'ref\CLAUDE.md'
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $ref) | Out-Null
  [void](Wire $ref $team $profile)
  $refMarked = Get-UabsInstructionText $ref
  $legacyText = $refMarked.Insert($refMarked.IndexOf('<!-- UABS-PREAMBLE -->'), 'User line.' + $crlf + $crlf)
  [IO.File]::WriteAllText($legacyMd, $legacyText, (New-Object Text.UTF8Encoding $false))
  Check 'legacy: fixture carries markers and has no ledger entry' (((Markers $legacyMd) -eq 6) -and -not (Names $legacyMd))
  [void](Wire $legacyMd $team $profile)
  Check 'legacy: markers moved into the ledger, text otherwise unchanged' (((Markers $legacyMd) -eq 0) -and ((Get-UabsInstructionText $legacyMd) -ceq $legacyText) -and ((Names $legacyMd) -eq 'UABS-PROFILE,agent-team:start,UABS-PREAMBLE'))
  $bl = [IO.File]::ReadAllBytes($legacyMd); $bk = Baks (Split-Path -Parent $legacyMd)
  [void](Wire $legacyMd $team $profile)
  Check 'legacy: second run byte-identical, no backup' (([Convert]::ToBase64String([IO.File]::ReadAllBytes($legacyMd)) -ceq [Convert]::ToBase64String($bl)) -and ((Baks (Split-Path -Parent $legacyMd)) -eq $bk))
  # An older release rewrote the file with markers while a ledger entry exists:
  # an older team text inside markers, the current one recorded.
  $oldTeam = '## Agent team (every project)' + $crlf + 'An older routing text.'
  $stale = (Get-UabsInstructionText $legacyMd) -replace '(?s)<!-- agent-team:start -->\r?\n.*?\r?\n<!-- agent-team:end -->', ('<!-- agent-team:start -->' + $crlf + $oldTeam + $crlf + '<!-- agent-team:end -->')
  [IO.File]::WriteAllText($legacyMd, $stale, (New-Object Text.UTF8Encoding $false))
  [void](Wire $legacyMd $team $profile)
  $conv = [IO.File]::ReadAllText($legacyMd)
  Check 'legacy with a stale ledger: converges to one current block, no marker lines' (((Markers $legacyMd) -eq 0) -and ((Count $conv 'An older routing text.') -eq 0) -and ((Count $conv $teamFirst) -eq 1) -and ([Convert]::ToBase64String([IO.File]::ReadAllBytes($legacyMd)) -ceq [Convert]::ToBase64String($bl)))

  # ---- 7. ledger missing -----------------------------------------------------------
  $bRef = [IO.File]::ReadAllBytes($ref)
  Remove-Item -LiteralPath $ledger -Force
  Check 'ledger missing: the file reads as having no recorded blocks' (-not (Read-UabsInstructionFile -Path $ref).Recorded)
  [void](Wire $ref $team $profile)
  Check 'ledger missing: the writers take over their exact text; same bytes, ledger rebuilt' (([Convert]::ToBase64String([IO.File]::ReadAllBytes($ref)) -ceq [Convert]::ToBase64String($bRef)) -and ((Names $ref) -eq 'UABS-PROFILE,agent-team:start,UABS-PREAMBLE') -and ((Markers $ref) -eq 0)) (Names $ref)

  # ---- 8. uninstall ----------------------------------------------------------------
  $userBefore = '# Mine' + $crlf + 'User before.' + $crlf
  $userAfter = $crlf + 'User after.' + $crlf
  $un = Join-Path $claude 'CLAUDE.md'
  [IO.File]::WriteAllText($un, $userBefore, (New-Object Text.UTF8Encoding $false))
  [void](Update-UabsInstructionProfile -Path $un -Text $profile)
  Install-UabsPreambleBlock -Path $un -SoulFile $soulF -AioFile $aioF
  [void](Update-UabsClaudeAgentTeam -Path $un -Text $team)
  [IO.File]::AppendAllText($un, $userAfter, (New-Object Text.UTF8Encoding $false))
  Check 'uninstall seed: no marker lines on disk' ((Markers $un) -eq 0)
  $envStore = Join-Path $T 'env-store.json'
  [IO.File]::WriteAllText($envStore, '{"user": "C:\\Windows", "machine": "", "env": {}}')
  $env:UABS_UNINSTALL_SANDBOX = '1'; $env:UABS_UNINSTALL_ENV_STORE = $envStore
  $psExe = (Get-Command powershell.exe -ErrorAction Stop).Source
  $uninstall = Join-Path $PackRoot 'UNINSTALL.ps1'
  function Invoke-Uninstall([string[]]$UArgs) {
    $saved = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $out = & $psExe -NoProfile -ExecutionPolicy Bypass -File $uninstall @UArgs 2>&1 | Out-String; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $saved }
    return @{ Code = $code; Out = $out }
  }
  $dryReport = Join-Path $T 'dry.json'
  $beforeDry = [IO.File]::ReadAllBytes($un)
  $dry = Invoke-Uninstall @('-Providers', 'Claude', '-ReportPath', $dryReport)
  $dryDoc = [IO.File]::ReadAllText($dryReport) | ConvertFrom-Json
  $planned = @($dryDoc.actions | Where-Object { $_.path -eq $un -and $_.detail -match 'remove bundle blocks \(claude-agent-team, profile, preamble\)' })
  Check 'uninstall dry run: lists the three blocks as removable and changes nothing' (($dry.Code -eq 0) -and $planned.Count -eq 1 -and ([Convert]::ToBase64String([IO.File]::ReadAllBytes($un)) -ceq [Convert]::ToBase64String($beforeDry))) ($dry.Out)
  $apply = Invoke-Uninstall @('-Apply', '-Providers', 'Claude', '-ReportPath', (Join-Path $T 'apply.json'))
  Check 'uninstall: removes exactly the bundle text (user text byte for byte)' (($apply.Code -eq 0) -and ([IO.File]::ReadAllText($un) -ceq ($userBefore + $userAfter))) ([IO.File]::ReadAllText($un))
  Check 'uninstall: the file''s ledger entry is gone, another file''s entry stays' ((-not (Names $un)) -and (Names $ref))
  # -RemoveState deletes the ledger: the uninstaller reads it first.
  [IO.File]::WriteAllText($un, $userBefore, (New-Object Text.UTF8Encoding $false))
  [void](Update-UabsInstructionProfile -Path $un -Text $profile)
  Install-UabsPreambleBlock -Path $un -SoulFile $soulF -AioFile $aioF
  [IO.File]::AppendAllText($un, $userAfter, (New-Object Text.UTF8Encoding $false))
  $rs = Invoke-Uninstall @('-Apply', '-RemoveState', '-ReportPath', (Join-Path $T 'remove-state.json'))
  Check 'uninstall -RemoveState: blocks removed from the ledger read before the state folder goes' (($rs.Code -eq 0) -and ([IO.File]::ReadAllText($un) -ceq ($userBefore + $userAfter)) -and -not (Test-Path -LiteralPath $ledger)) ($rs.Out)
  # Without the ledger, a file without markers cannot be judged: reported, not guessed at.
  $orphan = Join-Path $H 'orphan\CLAUDE.md'
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $orphan) | Out-Null
  [void](Wire $orphan $team $profile)
  $env:CLAUDE_CONFIG_DIR = Split-Path -Parent $orphan
  if (Test-Path -LiteralPath $ledger) { Remove-Item -LiteralPath $ledger -Force }
  $noLedger = Join-Path $T 'no-ledger.json'
  $nl = Invoke-Uninstall @('-Providers', 'Claude', '-ReportPath', $noLedger)
  $nlDoc = [IO.File]::ReadAllText($noLedger) | ConvertFrom-Json
  Check 'uninstall without a ledger: the file is left in place and reported with a hint' (($nl.Code -eq 0) -and @($nlDoc.left_in_place | Where-Object { $_.path -eq $orphan -and $_.reason -match 'instruction ledger is gone' -and $_.hint }).Count -eq 1 -and -not @($nlDoc.actions | Where-Object { $_.path -eq $orphan }).Count)

  $failed = @($results | Where-Object { -not $_.Ok }).Count
  if ($failed) { Write-Host ('INSTRUCTION LEDGER GATE: FAIL ({0} of {1} checks)' -f $failed, $results.Count) -ForegroundColor Red; $exitCode = 1 }
  else { Write-Host ('{0} checks passed' -f $results.Count); Write-Host 'INSTRUCTION LEDGER GATE: PASS' -ForegroundColor Green; $exitCode = 0 }
} catch {
  Write-Host ('FAIL  test harness: ' + $_.Exception.Message + ' at line ' + $_.InvocationInfo.ScriptLineNumber) -ForegroundColor Red
  Write-Host 'INSTRUCTION LEDGER GATE: FAIL' -ForegroundColor Red
  $exitCode = 1
} finally {
  foreach ($n in $envNames) { [Environment]::SetEnvironmentVariable($n, $savedEnv[$n], 'Process') }
  $tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
  if ($T.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) -and $T -match 'uabs-ledger-test-' -and $env:UABS_KEEP_TEST_DIR -ne '1') { Remove-Item -LiteralPath $T -Recurse -Force -ErrorAction SilentlyContinue }
}
exit $exitCode
