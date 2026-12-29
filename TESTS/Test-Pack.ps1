<#
.SYNOPSIS
  Full v6 pack gate: skill health, PowerShell parseability, offline asset
  integrity, and registry sanity. Exits non-zero on any failure.

.DESCRIPTION
  This is the control that v5 lacked. v5.2.5's registry already WARNED that a
  BOM breaks valid-looking files, and v5.2.5 still shipped seven BOM'd skills
  whose descriptions never loaded. A warning in a document is not a control;
  this script is.

.EXAMPLE
  .\TESTS\Test-Pack.ps1
#>
[CmdletBinding()]
param(
    [string]$PackRoot,
    # Dependency-rich disposable interpreter for tests only. Shared-runtime
    # fixtures still resolve the real base Python from their own process.
    [string]$TestPython,
    [switch]$IncludeLiveInstalls,
    # CI runs one quarter of the sections per job so the four required jobs
    # finish in a quarter of the time; 0 (the default, and the local release
    # gate) runs everything. Sections must not depend on an earlier section's
    # variables: each one builds what it needs.
    [ValidateRange(0, 4)][int]$Shard = 0
)

# $PSScriptRoot is empty when the script is invoked by a relative -File path
# from some shells, so resolve defensively rather than assuming.
if (-not $PackRoot) {
    $here = $PSScriptRoot
    if (-not $here -and $PSCommandPath) { $here = Split-Path -Parent $PSCommandPath }
    if (-not $here) { $here = (Get-Location).Path }
    $PackRoot = Split-Path -Parent $here
}
if (-not (Test-Path (Join-Path $PackRoot '_CANONICAL-SKILLS'))) {
    throw "PackRoot '$PackRoot' does not look like the v6 pack (no _CANONICAL-SKILLS). Pass -PackRoot explicitly."
}

$ErrorActionPreference = 'Stop'
# A host agent can export PYTHONPATH (Hermes points it at its own venv). Child
# test Pythons would then import the host's mcp/pydantic instead of the
# disposable test environment, and the toolbox gate fails on a version this
# repository never pinned. Tests that need a path set it on their own child
# environment; the gate itself owns a clean import path.
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
# Same reason: an MSYS/git-bash parent's path-conversion switches make native
# git mangle file:///C:/ URLs, failing the Hermes plugin bridge test cases.
foreach ($msysVar in @('MSYS2_ARG_CONV_EXCL', 'MSYS_NO_PATHCONV', 'MSYS2_PATH_TYPE')) {
  Remove-Item ('Env:' + $msysVar) -ErrorAction SilentlyContinue
}
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
$fail = 0
$pythonExe = if ($TestPython) { (Resolve-Path -LiteralPath $TestPython -ErrorAction Stop).ProviderPath } else { Get-UabsPythonExecutable }
$py = if ($pythonExe) { [pscustomobject]@{ Source = $pythonExe } } else { $null }

# Each section reports its own wall time when the next one starts (and at the
# end), so shard balancing is measured, not guessed.
function Write-SectionTime { if ($script:secName) { Write-Host ("  [{0:N1}s] {1}" -f $script:secClock.Elapsed.TotalSeconds, $script:secName) -ForegroundColor DarkGray } }
function Section($t) { Write-SectionTime; $script:secName = $t; $script:secClock = [Diagnostics.Stopwatch]::StartNew(); Write-Host "`n=== $t ===" -ForegroundColor Cyan }
function Bad($m) { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ }
function Good($m) { Write-Host "  ok   $m" -ForegroundColor Green }
# Section number -> shard, balanced on measured local seconds (8.57.0, from the
# [Ns] lines each section prints): 1 + 2-12 except 5 (~81 s) | 1c alone (~87 s) |
# 1b + 13-16 (~79 s) | 5 + 17 and later (~81 s); before this split shard 2 ran
# 1c + 2-12 for ~143 s and set the gate's wall time. A new section joins by its number.
$script:sectionsRun = 0
function Use-Section($t) {
    $n = [int]([regex]::Match($t, '^\d+').Value)
    $in = if ($t -like '1b.*') { 3 } elseif ($t -like '1c.*') { 2 } elseif ($n -le 1) { 1 } elseif ($n -eq 5) { 4 } elseif ($n -le 12) { 1 } elseif ($n -le 16) { 3 } else { 4 }
    if ($Shard -ne 0 -and $Shard -ne $in) { return $false }
    $script:sectionsRun++
    Section $t
    return $true
}

if (Use-Section '1. Skill health (all trees)') {
if (-not $py) {
    Bad 'python not found; skill audit skipped'
} else {
    # Every provider installs from this one tree (8.53.0).
    $trees = @(Join-Path $PackRoot '_CANONICAL-SKILLS')
    foreach ($t in $trees) {
        $out = & $py.Source (Join-Path $PackRoot 'TOOLS\audit_skills.py') $t 2>&1
        $res = ($out | Select-String 'RESULT:').ToString().Trim()
        $short = $t.Replace($PackRoot, '').TrimStart('\')
        if ($res -match 'PASS') { Good "$short  $res" } else { Bad "$short  $res" }
    }

    if ($IncludeLiveInstalls) {
        # Provider homes can contain third-party/user skills. Audit only the
        # bundle-owned names through the installed-state doctor; unrelated
        # malformed skills are reported by their owner, not blamed on UABS.
        $doctor = Join-Path $PackRoot 'TOOLS\Test-Installed-State.ps1'
        $liveOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $doctor -PackRoot $PackRoot -Providers 'Claude,Codex,Grok,Kimi,Hermes,Antigravity' -SkipForge 2>&1 | Out-String
        if ($LASTEXITCODE -eq 0) { Good 'all six live provider trees match bundle-owned skills' }
        else { Bad ('live provider audit failed:' + [Environment]::NewLine + $liveOut.Trim()) }
    }
}

if ($py) {
    & $py.Source (Join-Path $PackRoot 'TESTS\test_audit_regressions.py')
    if ($LASTEXITCODE -ne 0) { Bad 'Index/junction safety, Unicode privacy and usage-accounting regressions failed' }
    else { Good 'Index/junction safety, Unicode privacy and usage-accounting regressions' }
    & $py.Source (Join-Path $PackRoot 'TESTS\test_awkward_paths.py')
    if ($LASTEXITCODE -ne 0) { Bad 'Awkward-path launch regressions failed (!, spaces, parentheses, non-ASCII)' }
    else { Good 'Launchers, MCP probe and TOML writer survive !, spaces, parentheses and non-ASCII paths' }
    & $py.Source (Join-Path $PackRoot 'TESTS\test_universal_modder.py')
    if ($LASTEXITCODE -ne 0) { Bad 'Universal Modder offline CLI and routing check failed' }
    else { Good 'Universal Modder offline CLI and all-provider routing' }
    & $py.Source (Join-Path $PackRoot 'TESTS\test_workspace_tools.py')
    if ($LASTEXITCODE -ne 0) { Bad 'Workspace doctor or presentation check failed' }
    else { Good 'Workspace doctor and presentation gate' }
    # The toolbox gate drives the real server over stdio, so it needs exactly the MCP SDK the
    # toolbox pins: from this Python (CI), the installed toolbox, or a throwaway uv environment.
    $mcpPin = [regex]::Match([IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\uabs-toolbox\pyproject.toml')), '"mcp==([^"]+)"').Groups[1].Value
    $probeArgs = @('-c', "from importlib.metadata import version; print(version('mcp'))")
    $mcpRunners = New-Object System.Collections.Generic.List[object]
    $mcpRunners.Add(@{ Exe = $py.Source; Args = @() })
    if (Get-Command uv -ErrorAction SilentlyContinue) {
      $toolDir = @(Get-UabsNativeStdout -Exe 'uv' -CmdArgs @('tool','dir')) | Select-Object -Last 1
      if ($toolDir) {
        $candidate = Join-Path $toolDir 'uabs-toolbox\Scripts\python.exe'
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { $mcpRunners.Add(@{ Exe = $candidate; Args = @() }) }
      }
      $mcpRunners.Add(@{ Exe = 'uv'; Args = @('run', '--no-project', '--quiet', '--with', ('mcp==' + $mcpPin), 'python') })
    }
    $mcpSdk = ''
    foreach ($mcpRunner in $mcpRunners) {
      $mcpSdk = (Get-UabsNativeStdout -Exe $mcpRunner.Exe -CmdArgs ($mcpRunner.Args + $probeArgs) | Out-String).Trim()
      if ($mcpSdk -eq $mcpPin) { break }
    }
    if ($mcpSdk -ne $mcpPin) { Bad ('toolbox gate needs a Python with mcp==' + $mcpPin) }
    else {
        $mcpArgs = @($mcpRunner.Args) + @(Join-Path $PackRoot 'TESTS\test_toolbox.py')
        $tbOut = & $mcpRunner.Exe @mcpArgs 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) { Bad ('toolbox gate failed (mcp ' + $mcpSdk + '):' + [Environment]::NewLine + $tbOut.Trim()) }
        else { Good ('On-demand toolbox: find/describe/call, parked entries, project sets, crash restart (mcp ' + $mcpSdk + ')') }
    }
}

}

if (Use-Section '1b. Installer, hook and update gates') {
$stderrGate = Join-Path $PackRoot 'TESTS\Test-HermesNativeStderr.ps1'
if (-not (Test-Path -LiteralPath $stderrGate)) { Bad 'Hermes native stderr regression missing' }
else {
    & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $stderrGate -PackRoot $PackRoot
    if ($LASTEXITCODE -ne 0) { Bad 'Hermes native stderr handling failed' } else { Good 'Hermes native stderr handling' }
}

& (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-HookPrerequisites.ps1') -PackRoot $PackRoot
if ($LASTEXITCODE -ne 0) { Bad 'Hook shell prerequisites failed' } else { Good 'Hook shell prerequisites' }
& (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-InstallerSafety.ps1') -PackRoot $PackRoot
if ($LASTEXITCODE -ne 0) { Bad 'Installer data safety failed' } else { Good 'Installer data safety (secrets, backups, rollback)' }
& (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-CodexPluginDedupe.ps1') -PackRoot $PackRoot
if ($LASTEXITCODE -ne 0) { Bad 'Codex duplicate plugin repair failed' } else { Good 'Codex duplicate plugin repair' }
& (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-SharedPython.ps1') -PackRoot $PackRoot
if ($LASTEXITCODE -ne 0) { Bad 'Shared Python selection failed' } else { Good 'Shared Python selection' }
$offlineUpdateOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-OfflineUpdate.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $offlineUpdateOut -match 'OFFLINE UPDATE GATE: PASS') { Good 'Offline updater preserves pinned payloads on candidate mismatch' }
else { Bad ('Offline update gate failed:' + [Environment]::NewLine + $offlineUpdateOut) }
# Require the PASS line, not just exit 0: a script that stops early also exits 0.
$selfUpdateOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-BundleSelfUpdate.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $selfUpdateOut -match 'BUNDLE SELF-UPDATE GATE: PASS') { Good 'START-HERE bundle update decision, forwarding, git fixture and staging exit code' }
else { Bad ('Bundle self-update gate failed:' + [Environment]::NewLine + $selfUpdateOut) }
$jsonCaseOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-JsonCaseKeys.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $jsonCaseOut -match 'JSON CASE-KEY GATE: PASS') { Good 'Provider JSON with case-variant keys: byte-exact round trip, scoped add/remove' }
else { Bad ('JSON case-key gate failed:' + [Environment]::NewLine + $jsonCaseOut) }
}

if (Use-Section '1c. Packs, discovery and profile gates') {
$packsOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-Packs.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $packsOut -match 'PACKS GATE: PASS') { Good 'Content packs: detection, remembered choices, instruction blocks, skill retirement' }
else { Bad ('Packs gate failed:' + [Environment]::NewLine + $packsOut) }
$discoveryOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-ToolDiscovery.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $discoveryOut -match 'TOOL DISCOVERY GATE: PASS') { Good 'Tool discovery: verified states, CLI Hub, cache and no installs' }
else { Bad ('Tool discovery gate failed:' + [Environment]::NewLine + $discoveryOut) }
$profileOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-UserProfile.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $profileOut -match 'USER PROFILE GATE: PASS') { Good 'Personal profile: seed, machine map, size cap, injection and removal' }
else { Bad ('User profile gate failed:' + [Environment]::NewLine + $profileOut) }
$agentTeamOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-ClaudeAgentTeam.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $agentTeamOut -match 'CLAUDE AGENT TEAM: PASS') { Good 'Claude agent-team block: once, in place, byte-stable, removable' }
else { Bad ('Claude agent-team gate failed:' + [Environment]::NewLine + $agentTeamOut) }
$uninstallOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-Uninstall.ps1') 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $uninstallOut -match 'UNINSTALL GATE: PASS') { Good 'Uninstaller: dry run writes nothing, apply removes only bundle-owned items, user files byte-identical, second run a no-op' }
else { Bad ('Uninstall gate failed:' + [Environment]::NewLine + $uninstallOut) }
$stepMemoOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-StepMemo.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $stepMemoOut -match 'STEP MEMO GATE: PASS') { Good 'Step memo: skipped only on an unchanged key, a passing doctor and no -Full; tampering reruns the step' }
else { Bad ('Step memo gate failed:' + [Environment]::NewLine + $stepMemoOut) }
$fastPathOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-InstallerFastPath.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $fastPathOut -match 'INSTALLER FAST PATH: PASS') { Good 'Installer fast path: concurrent reads return the same answers as the sequential path' }
else { Bad ('Installer fast path gate failed:' + [Environment]::NewLine + $fastPathOut) }
$instructionLedgerOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-InstructionLedger.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $instructionLedgerOut -match 'INSTRUCTION LEDGER GATE: PASS') { Good 'Instruction files: no marker lines; the instruction ledger locates, updates and removes exactly the bundle blocks' }
else { Bad ('Instruction ledger gate failed:' + [Environment]::NewLine + $instructionLedgerOut) }
$headroomResolverOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-HeadroomResolver.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $headroomResolverOut -match 'HEADROOM RESOLVER GATE: PASS') { Good 'Headroom command: one resolver for every app; an unchanged entry is not rewritten' }
else { Bad ('Test-HeadroomResolver.ps1 failed:' + [Environment]::NewLine + $headroomResolverOut) }
$installLeftoversOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-InstallLeftovers.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $installLeftoversOut -match 'INSTALL LEFTOVERS GATE: PASS') { Good 'Install leftovers: replaced skill copies and config backups are pruned by rule' }
else { Bad ('Test-InstallLeftovers.ps1 failed:' + [Environment]::NewLine + $installLeftoversOut) }
$codexWiringOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-CodexDefaultsWiring.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $codexWiringOut -match 'CODEX DEFAULTS WIRING GATE: PASS') { Good 'Codex defaults: wired into the install and the installed-state check' }
else { Bad ('Test-CodexDefaultsWiring.ps1 failed:' + [Environment]::NewLine + $codexWiringOut) }
$memoProbesOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-StepMemoProbes.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $memoProbesOut -match 'STEP MEMO PROBES: PASS') { Good 'Step memo probes: a live change invalidates the memo; repository metadata does not' }
else { Bad ('Test-StepMemoProbes.ps1 failed:' + [Environment]::NewLine + $memoProbesOut) }
$npmDupOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-NpmDuplicate.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $npmDupOut -match 'NPM DUPLICATE GATE: PASS') { Good 'An older npm copy of a pinned package is removed from either known prefix, after a verified recovery copy' }
else { Bad ('npm duplicate gate failed:' + [Environment]::NewLine + $npmDupOut) }
$shadowOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-GitBashShadow.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $shadowOut -match 'GIT BASH SHADOW GATE: PASS') { Good 'The doctor names a pack tool shadowed by another copy on the Windows PATH or in Git Bash''s leading folders' }
else { Bad ('Git Bash shadow gate failed:' + [Environment]::NewLine + $shadowOut) }
$probeOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-VersionProbes.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $probeOut -match 'VERSION PROBES GATE: PASS') { Good 'External-install version probes: dotted compare, update stamp, bounded --version' }
else { Bad ('Version probe gate failed:' + [Environment]::NewLine + $probeOut) }
$historyOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-AiHistoryBackup.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $historyOut -match 'AI HISTORY BACKUP GATE: PASS') { Good 'Chat history backup: copies new and changed transcripts, never deletes or overwrites a newer copy' }
else { Bad ('History backup gate failed:' + [Environment]::NewLine + $historyOut) }
$parkOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-McpPark.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $parkOut -match 'MCP PARK GATE: PASS') { Good 'Task-specific MCP servers: park, exact per-project restore, marker detection, no credential printed' }
else { Bad ('MCP park gate failed:' + [Environment]::NewLine + $parkOut) }
}

if (Use-Section '2. PowerShell parses (excluding BUNDLED-TOOLS)') {
$shippedFiles = @(Get-UabsManifestFiles -PackRoot $PackRoot)
$n = 0; $bad = 0
$shippedFiles | Where-Object { $_.Extension -in @('.ps1','.psm1') } |
    Where-Object { $_.FullName -notlike '*BUNDLED-TOOLS*' } |
    ForEach-Object {
        $n++
        $err = $null
        $null = [System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$null, [ref]$err)
        if ($err.Count) { $bad++; Bad "$($_.Name) : $($err[0].Message)" }
    }
if ($n -eq 0) { Bad 'No shipped PowerShell scripts were scanned' }
elseif ($bad -eq 0) { Good "$n scripts parsed" }
}

if (Use-Section '3. BOM-less scripts containing non-ASCII (PS 5.1 will mis-decode)') {
$risk = 0
$shippedFiles | Where-Object { $_.Extension -in @('.ps1','.psm1','.bat','.cmd') } |
    Where-Object { $_.FullName -notlike '*BUNDLED-TOOLS*' } |
    ForEach-Object {
        $bytes = [System.IO.File]::ReadAllBytes($_.FullName)
        $hasBom = $bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF
        $nonAscii = @($bytes | Where-Object { $_ -gt 127 }).Count
        if (-not $hasBom -and $nonAscii -gt 0) {
            $risk++
            Bad "$($_.Name): no BOM, $nonAscii non-ASCII bytes"
        }
    }
if ($risk -eq 0) { Good 'no at-risk scripts' }

# Scripts were the only thing checked until v8.3.0. Everything the pack COPIES
# onto a machine was unguarded, and AIO-INSTRUCTION.txt had already been
# corrupted that way once (v7.5.6 cleaned em dashes that had become mojibake in
# exactly that file). These are deployed artifacts, round-tripped by tools whose
# default encoding is the system codepage, so they must stay pure ASCII.
$deployed = @(
    '2-PREAMBLES\MANUAL-PASTE.txt'
    '1-TAILORED-PROVIDER-TREES\Hermes\COPY-TO-PROVIDER-HOME\config.yaml'
    'START-HERE.txt'
    'START-HERE.bat'
    'INSTALL-REMOTE.bat'
    'VERSION.txt'
)
$deployRisk = 0
foreach ($rel in $deployed) {
    $full = Join-Path $PackRoot $rel
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) {
        $deployRisk++; Bad "deployed artifact missing: $rel"; continue
    }
    $bytes = [System.IO.File]::ReadAllBytes($full)
    $offset = if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) { 3 } else { 0 }
    $nonAscii = 0
    for ($i = $offset; $i -lt $bytes.Length; $i++) { if ($bytes[$i] -gt 127) { $nonAscii++ } }
    if ($nonAscii -gt 0) {
        $deployRisk++
        Bad "$rel : $nonAscii non-ASCII byte(s) in a file this pack copies onto a machine"
    }
}
if ($deployRisk -eq 0) { Good 'every deployed artifact is pure ASCII' }

# Mojibake anywhere is corruption, never intent. Two tools legitimately CONTAIN
# these sequences because they detect them; everything else is a bug.
$mojiAllow = @('audit_skills.py', 'Test-Pack.ps1', 'test_release_contract.py')
$mojiRisk = 0
$shippedFiles | Where-Object { $_.Extension -in @('.md','.txt','.ps1','.psm1','.json','.yaml','.yml') } |
    Where-Object { $_.FullName -notlike '*BUNDLED-TOOLS*' -and $_.FullName -notlike '*\.git\*' -and
                   $_.FullName -notlike '*docs\history*' -and $_.Name -ne 'README.md' -and
                   $mojiAllow -notcontains $_.Name } |
    ForEach-Object {
        $text = [IO.File]::ReadAllText($_.FullName)
        if ($text -match [char]0xFFFD) {
            $mojiRisk++
            Bad ($_.FullName.Substring($PackRoot.Length).TrimStart('\') + ' contains U+FFFD (decoding already failed on this file)')
        }
    }
if ($mojiRisk -eq 0) { Good 'no replacement characters in shipped text' }
}

if (Use-Section '4. Offline assets match OFFLINE-MANIFEST.json') {
$manPath = Join-Path $PackRoot 'BUNDLED-TOOLS\OFFLINE-MANIFEST.json'
if (-not (Test-Path $manPath)) {
    Bad 'OFFLINE-MANIFEST.json missing'
} else {
    $man = [IO.File]::ReadAllText($manPath) | ConvertFrom-Json
    foreach ($a in $man.assets) {
        $p = Join-Path $PackRoot "BUNDLED-TOOLS\offline\$($a.file)"
        if (-not (Test-Path $p)) { Bad "missing asset $($a.file)"; continue }
        $h = (Get-FileHash $p -Algorithm SHA256).Hash.ToLower()
        if ($h -ne $a.sha256) { Bad "$($a.file) sha256 mismatch" }
        else { Good "$($a.file)" }
    }
}
# Companion releases are fetched (TOOLS\Get-Companions.ps1), never tracked; when present they must match their index.
$companionIndex = Join-Path $PackRoot 'BUNDLED-TOOLS\offline\companions.json'
$companionRows = @()
if (Test-Path -LiteralPath $companionIndex -PathType Leaf) { $companionRows = @(([IO.File]::ReadAllText($companionIndex) | ConvertFrom-Json).companions) }
foreach ($c in $companionRows) {
    $p = Join-Path $PackRoot "BUNDLED-TOOLS\offline\$($c.asset)"
    if ((Test-Path -LiteralPath $p -PathType Leaf) -and (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -eq $c.sha256) { Good "$($c.asset) (latest $($c.id) release)" }
    else { Bad "$($c.asset) is missing or differs from companions.json" }
}
}

if (Use-Section '4b. Release asset cache validates reused filenames') {
$releaseCacheGate = Join-Path $PackRoot 'TESTS\Test-ReleaseAssetCache.ps1'
try {
    $releaseCacheOut = & $releaseCacheGate -PackRoot $PackRoot 2>&1 | Out-String
    if ($releaseCacheOut -match 'RELEASE ASSET CACHE GATE: PASS') { Good 'release asset cache gate PASS' }
    else { Bad ('release asset cache gate did not report PASS: ' + $releaseCacheOut.Trim()) }
} catch {
    Bad ('release asset cache gate failed: ' + $_.Exception.Message)
}

$buildOut=& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-BuildTools.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $buildOut -match 'BUILD TOOLS GATE: PASS') { Good 'Compiler discovery, check-only and native failure propagation' } else { Bad $buildOut }
}

if (Use-Section '5. External Skyrim content ownership') {
$packCatalog=Get-UabsPackCatalog -PackRoot $PackRoot
if ($packCatalog.packs.skyrim.owner -eq 'skyrim-forge' -and -not (Test-Path -LiteralPath (Join-Path $PackRoot '_CANONICAL-SKILLS\skyrim-memory'))) {
    Good 'Skyrim content and registry validation belong to Forge'
} else { Bad 'Skyrim content still has duplicate ownership' }
$ownershipOut=& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-SkyrimOwnership.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $ownershipOut -match 'OWNERSHIP GATE: PASS') { Good 'External skill preservation and source checkout ownership' } else { Bad $ownershipOut }
$companionOut=& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-Companions.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $companionOut -match 'COMPANION GATE: PASS') { Good 'Companion archive, owner reuse and failure boundaries' } else { Bad $companionOut }
$runtimeVersionOut=& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-ForgeRuntimeVersion.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $runtimeVersionOut -match 'FORGE RUNTIME VERSION GATE: PASS') { Good 'Forge runtime version marker works without source bookkeeping' } else { Bad $runtimeVersionOut }
}

if (Use-Section '6. Gate self-tests') {
$gateDir = Join-Path $PackRoot 'TOOLS\hooks'
foreach ($g in @('shell_walk.py', 'completeness_gate.py', 'hermes_gateway_guard.py', 'pre_tool_hook.py', 'post_tool_hook.py')) {
    $gp = Join-Path $gateDir $g
    if (-not (Test-Path -LiteralPath $gp)) { Bad "$g missing"; continue }
    if (-not $py) { Bad "python not found; $g --selftest skipped"; continue }
    $out = & $py.Source $gp --selftest 2>&1 | Out-String
    if ($out -match 'PASS') { Good "$g  self-test PASS" } else { Bad "$g self-test failed: $out" }
}
$wire = Join-Path $gateDir 'hermes_wire.py'
if (-not $py -or -not (Test-Path -LiteralPath $wire)) { Bad 'hermes_wire.py or Python missing' }
else {
    $wireOut = & $py.Source $wire --selftest 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -and $wireOut -match 'HERMES WIRE SELFTEST: PASS') { Good 'hermes_wire.py self-test PASS' }
    else { Bad ('hermes_wire.py self-test failed: ' + $wireOut.Trim()) }
}
# Headless capture helper: a real browser run where Node 22+ and Edge/Chrome
# exist; the tool reports SKIP itself where one is missing.
$webCapture = Join-Path $PackRoot '_CANONICAL-SKILLS\visual-verification\scripts\web_capture.mjs'
$nodeForCapture = Get-Command node -ErrorAction SilentlyContinue
if (-not (Test-Path -LiteralPath $webCapture -PathType Leaf)) { Bad 'web_capture.mjs missing from visual-verification' }
elseif (-not $nodeForCapture) { Good 'web_capture.mjs self-test skipped (Node not installed)' }
else {
    $captureOut = & $nodeForCapture.Source $webCapture --selftest 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -and $captureOut -match 'WEB CAPTURE SELFTEST: (PASS|SKIP)') { Good ('web_capture.mjs ' + $Matches[0].Substring(13)) }
    else { Bad ('web_capture.mjs self-test failed: ' + $captureOut.Trim()) }
}
$mcpProbe = Join-Path $PackRoot 'TOOLS\mcp_handshake.py'
if (-not $py -or -not (Test-Path -LiteralPath $mcpProbe -PathType Leaf)) {
    Bad 'mcp_handshake.py or Python missing'
} else {
    $probeOut = & $py.Source $mcpProbe --selftest 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -and $probeOut -match 'MCP HANDSHAKE SELFTEST: PASS') { Good 'MCP handshake process/stdio self-test PASS' }
    else { Bad ('MCP handshake self-test failed: ' + $probeOut.Trim()) }
}
}

if (Use-Section '7. Preamble sources are clean UTF-8 and provider-neutral') {
$soulF = Join-Path $PackRoot '2-PREAMBLES\SOUL.md'
$aioF  = Join-Path $PackRoot '0-NATIVE-REASONING/AIO-INSTRUCTION.md'
foreach ($f in @($soulF, $aioF)) {
    if (-not (Test-Path -LiteralPath $f)) { Bad "missing $(Split-Path $f -Leaf)"; continue }
    $txt = [IO.File]::ReadAllText($f)
    $name = Split-Path $f -Leaf
    # Mojibake signature: a UTF-8 sequence that was decoded as Windows-1252.
    if ($txt -match ([char]0x00E2 + [char]0x20AC)) { Bad "$name contains mojibake" }
    else { Good "$name no mojibake" }
    # Get-Content -Raw uses the ANSI codepage on PS 5.1 and silently corrupts
    # non-ASCII. If these two ever disagree, the installer read path is wrong.
    if ((Get-Content -LiteralPath $f -Raw) -cne $txt) { # ansi-intentional
        Good "$name has non-ASCII (installer must use ReadAllText)"
    }
}
# The block is injected into all five providers, so it must not claim to be any
# one of them. v7.6.0 fixed a SOUL.md that told every agent it was Hermes.
# Read as the installer does: git checks the sources out LF, the wired block is CRLF.
$soulTxt = if (Test-Path -LiteralPath $soulF) { [IO.File]::ReadAllText($soulF) -replace '\r?\n', "`r`n" } else { '' }
if ($soulTxt -match 'Hermes Agent|Nous Research|You are Claude|created by (Anthropic|OpenAI|xAI|Moonshot)') {
    Bad 'SOUL.md names a specific provider identity; it is installed into all five'
} else { Good 'SOUL.md is provider-neutral' }
if ($soulTxt) {
    $common = [IO.File]::ReadAllText((Join-Path $PackRoot 'TOOLS\UABS-Common.ps1'))
    if ($common -match [regex]::Escape('$soul = ([IO.File]::ReadAllText($SoulFile))')) {
        Good 'Install-UabsPreambleBlock reads preambles as UTF-8'
    } else { Bad 'Install-UabsPreambleBlock no longer uses ReadAllText (mojibake will return)' }

    $probeRoot = Join-Path ([IO.Path]::GetTempPath()) ('uabs-preamble-' + [guid]::NewGuid().ToString('N'))
    # The writers record their blocks in the instruction ledger under
    # LOCALAPPDATA: the probe keeps its own, never the machine's.
    $probeSavedLocal = $env:LOCALAPPDATA
    try {
        New-Item -ItemType Directory -Path $probeRoot | Out-Null
        $env:LOCALAPPDATA = Join-Path $probeRoot 'local'
        $probeSoul = Join-Path $probeRoot 'SOUL.md'
        [IO.File]::WriteAllText($probeSoul, $soulTxt, (New-Object Text.UTF8Encoding $false))
        . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
        Install-UabsPreambleBlock -Path $probeSoul -SoulFile $soulF -AioFile $aioF
        $wired = [IO.File]::ReadAllText($probeSoul)
        $soulCopies = ([regex]::Matches($wired, [regex]::Escape($soulTxt.Trim()))).Count
        $aioTxt = [IO.File]::ReadAllText($aioF).Trim() -replace '\r?\n', "`r`n"
        # 8.56.18 assembly dedupe mirrors Install-UabsPreambleBlock: AIO paragraphs
        # that SOUL already carries are dropped from the wired block.
        # 8.58.0: the key ignores case and punctuation; a repeat is dropped once seen.
        $soulParaSetT = @{}
        foreach ($spT in @([regex]::Split($soulTxt.Trim(), '\r?\n[ \t]*\r?\n'))) {
          $sNormT = (($spT.ToLowerInvariant()) -replace '[^a-z0-9]+', ' ').Trim()
          if ($sNormT) { $soulParaSetT[$sNormT] = $true }
        }
        $aioKeptT = @()
        foreach ($apT in @([regex]::Split($aioTxt, '\r?\n[ \t]*\r?\n'))) {
          $aTrimT = $apT.Trim()
          if (-not $aTrimT) { continue }
          $aNormT = (($aTrimT.ToLowerInvariant()) -replace '[^a-z0-9]+', ' ').Trim()
          if (-not $soulParaSetT.ContainsKey($aNormT)) { $aioKeptT += $aTrimT; $soulParaSetT[$aNormT] = $true }
        }
        $aioBlockTxt = ($aioKeptT -join "`r`n`r`n")
        if (-not $aioBlockTxt) { $aioBlockTxt = $aioTxt }
        if ($soulCopies -eq 1 -and $wired.Contains($aioBlockTxt)) {
            Good 'legacy Hermes base soul upgrades to one combined SOUL + AIO block'
        } else {
            Bad ('legacy Hermes soul migration produced soul copies=' + $soulCopies + ', aio=' + $wired.Contains($aioBlockTxt))
        }
        # v8.7.23: the block is plain text. Comment markers were find-and-replace
        # scaffolding that every provider paid for on every request; stacking
        # copies is what put the operating contract into Hermes' SOUL.md twice.
        # The boundaries live in the instruction ledger: no marker line on disk,
        # and the restored working form carries exactly one preamble pair.
        $markers = ([regex]::Matches($wired, [regex]::Escape('ULTIMATE-AI-STARTER-BUNDLE'))).Count
        $markerLines = ([regex]::Matches($wired, '(?m)^[ \t]*<!--')).Count
        $restoredWired = Get-UabsInstructionText $probeSoul
        if ($markers -eq 0 -and $markerLines -eq 0 -and ([regex]::Matches($restoredWired, '(?m)^<!-- UABS-PREAMBLE -->\r?$')).Count -eq 1 -and ([regex]::Matches($restoredWired, '(?m)^<!-- /UABS-PREAMBLE -->\r?$')).Count -eq 1) { Good 'wired preamble has no marker lines; the instruction ledger restores one stable ownership boundary' }
        else { Bad ("wired preamble: $markers legacy marker string(s), $markerLines marker line(s) on disk, restored pair found=" + $restoredWired.Contains('<!-- /UABS-PREAMBLE -->')) }
        Install-UabsPreambleBlock -Path $probeSoul -SoulFile $soulF -AioFile $aioF
        $again = [IO.File]::ReadAllText($probeSoul)
        $soulAgain = ([regex]::Matches($again, [regex]::Escape($soulTxt.Trim()))).Count
        $aioAgain = ([regex]::Matches($again, [regex]::Escape($aioBlockTxt))).Count
        if ($soulAgain -eq 1 -and $aioAgain -eq 1) { Good 're-wiring replaces the block instead of stacking copies' }
        else { Bad ("re-wiring stacked copies: soul=$soulAgain aio=$aioAgain") }
        # The exact legacy shape that got duplicated: a tail that is only the AIO.
        $probeAio = Join-Path $probeRoot 'AIO-ONLY.md'
        [IO.File]::WriteAllText($probeAio, $aioTxt, (New-Object Text.UTF8Encoding $false))
        Install-UabsPreambleBlock -Path $probeAio -SoulFile $soulF -AioFile $aioF
        $fixed = [IO.File]::ReadAllText($probeAio)
        $soulFixed = ([regex]::Matches($fixed, [regex]::Escape($soulTxt.Trim()))).Count
        $aioFixed = ([regex]::Matches($fixed, [regex]::Escape($aioBlockTxt))).Count
        if ($soulFixed -eq 1 -and $aioFixed -eq 1) { Good 'an AIO-only tail is folded into one block, not duplicated' }
        else { Bad ("AIO-only tail produced soul=$soulFixed aio=$aioFixed") }
    } finally {
        $env:LOCALAPPDATA = $probeSavedLocal
        if (Test-Path -LiteralPath $probeRoot) { Remove-Item -LiteralPath $probeRoot -Recurse -Force }
    }
}

& (Join-Path $PackRoot 'TESTS/Test-PreamblePreservation.ps1') -PackRoot $PackRoot

$waitExternal = Join-Path $PackRoot 'TESTS\Test-WaitExternal.ps1'
& (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $waitExternal -PackRoot $PackRoot
if ($LASTEXITCODE -ne 0) { Bad 'external wait gate failed' }
else { Good 'external waits return an exit code without a model' }

$githubFlags = Join-Path $PackRoot 'TESTS\Test-GitHubFlags.ps1'
$flagsOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $githubFlags -PackRoot $PackRoot 2>&1 | Out-String
if ($flagsOut -match 'GITHUB FLAGS GATE: PASS') { Good 'github flag probe stays local and prints no secrets' }
else { Bad ('github flag gate failed:' + [Environment]::NewLine + $flagsOut.Trim()) }
}

if (Use-Section '7b. No script reads a file with the ANSI codepage') {
# PS 5.1's Get-Content decodes with the ANSI codepage unless -Encoding is given,
# so any read of a UTF-8 file that is later written back turns non-ASCII into
# mojibake. Measured: a ConvertFrom-Json/ConvertTo-Json round-trip of a real
# ~/.claude.json destroyed all 26 em dashes. v7.6.1 swept 25 call sites to
# [IO.File]::ReadAllText; this stops them coming back.
# Pattern is concatenated so this test's own source cannot match it.
$rxAnsi = 'Get-' + 'Content[^\r\n]*-Raw'
$scanRoots = @(
    (Join-Path $PackRoot 'TOOLS'),
    (Join-Path $PackRoot 'TESTS'),
    $PackRoot
)
$offenders = @()
foreach ($sr in $scanRoots) {
    $depth = if ($sr -eq $PackRoot) { 0 } else { 99 }
    $files = if ($depth -eq 0) {
        Get-ChildItem -LiteralPath $sr -Filter *.ps1 -File -ErrorAction SilentlyContinue
    } else {
        Get-ChildItem -LiteralPath $sr -Filter *.ps1 -File -Recurse -ErrorAction SilentlyContinue
    }
    foreach ($file in $files) {
        $n = 0
        foreach ($line in [IO.File]::ReadAllLines($file.FullName)) {
            $n++
            if ($line -notmatch $rxAnsi) { continue }
            if ($line -match '-Encoding') { continue }        # explicit, fine
            if ($line -match 'ansi-intentional') { continue }  # opted out on purpose
            if ($line -match '^\s*#') { continue }             # a comment about it
            $offenders += ('{0}:{1}' -f $file.Name, $n)
        }
    }
}
if ($offenders.Count) {
    Bad ("ANSI-decoding reads found (use [IO.File]::ReadAllText): " + ($offenders -join ', '))
} else {
    Good 'no script decodes a file with the ANSI codepage'
}

# Same trap, but in documentation we ship as copy-paste instructions. Prose that
# *discusses* the bug is fine, and every changelog does; a ```powershell fence is
# not prose, it is code the reader will run. 2-PREAMBLES/README.md shipped a
# manual-install snippet doing exactly this until v7.6.3. Old changelog text is skipped
# on purpose: those records quote the broken form as a before/after.
$docOffenders = @()
$docFiles = @()
$docFiles += Get-ChildItem -LiteralPath $PackRoot -Filter *.md -File -ErrorAction SilentlyContinue
foreach ($sub in @('2-PREAMBLES', 'PROMPTS', 'TOOLS', 'TESTS', 'docs')) {
    $d = Join-Path $PackRoot $sub
    if (Test-Path -LiteralPath $d) {
        $docFiles += Get-ChildItem -LiteralPath $d -Filter *.md -File -ErrorAction SilentlyContinue
    }
}
foreach ($file in $docFiles) {
    $inPs = $false
    $n = 0
    foreach ($line in [IO.File]::ReadAllLines($file.FullName)) {
        $n++
        if ($line -match '^\s*```') {
            if ($inPs) { $inPs = $false }
            elseif ($line -match '^\s*```\s*(powershell|ps1|pwsh)') { $inPs = $true }
            continue
        }
        if (-not $inPs) { continue }
        if ($line -notmatch $rxAnsi) { continue }
        if ($line -match '-Encoding') { continue }
        if ($line -match 'ansi-intentional') { continue }
        if ($line -match '^\s*#') { continue }
        $docOffenders += ('{0}:{1}' -f $file.Name, $n)
    }
}
if ($docOffenders.Count) {
    Bad ("docs teach an ANSI-decoding read in a powershell fence: " + ($docOffenders -join ', '))
} else {
    Good 'no shipped powershell snippet teaches the ANSI trap'
}

# One soul source, not two. v7.6.0 genericised SOUL.md; SOUL-UNIVERSAL.md then
# existed only as a byte-identical duplicate whose README still described it as
# the de-Hermesed copy -- an invitation to put the provider identity back.
$soulSrc = Join-Path (Join-Path $PackRoot '2-PREAMBLES') 'SOUL.md'
$soulDup = Join-Path (Join-Path $PackRoot '2-PREAMBLES') 'SOUL-UNIVERSAL.md'
if (Test-Path -LiteralPath $soulDup) {
    Bad 'SOUL-UNIVERSAL.md is back; there must be exactly one soul source'
} else {
    Good 'exactly one soul source (SOUL.md)'
}
$instTxt = [IO.File]::ReadAllText((Join-Path $PackRoot 'INSTALL-AIO.ps1'))
if ($instTxt -match "Join-Path \`$preDir 'SOUL-UNIVERSAL\.md'") {
    Bad 'installer wires SOUL-UNIVERSAL.md instead of the single SOUL.md'
} else {
    Good 'installer wires the single SOUL.md to every provider'
}
}

if (Use-Section '8. Repair-McpPaths resolves a version-stamped path') {
$repair = Join-Path $PackRoot (Join-Path 'TOOLS' 'Repair-McpPaths.ps1')
if (-not (Test-Path -LiteralPath $repair)) { Bad 'TOOLS\Repair-McpPaths.ps1 missing' }
else {
    # Sandbox: a dead Widget-1.0.0 and a live Widget-1.2.0, so the resolver has
    # to pick the highest version whose target file actually exists.
    $sandbox = Join-Path $env:TEMP ('v7mcprepair-' + [guid]::NewGuid().ToString('N').Substring(0,8))
    try {
        $liveDir = Join-Path (Join-Path $sandbox 'Widget-1.2.0') 'bin'
        New-Item -ItemType Directory -Force -Path $liveDir | Out-Null
        # Canonicalise both. On the GitHub runner $env:TEMP is the 8.3 short
        # form (C:\Users\RUNNER~1\...) while Get-ChildItem's .FullName -- what
        # the resolver returns -- gives the long form (runneradmin). Same file,
        # two spellings, and a plain string compare fails on the difference.
        $sandbox = (Get-Item -LiteralPath $sandbox).FullName
        $liveDir = (Get-Item -LiteralPath $liveDir).FullName
        # A higher version that is missing the target file must be ignored.
        New-Item -ItemType Directory -Force -Path (Join-Path $sandbox 'Widget-1.3.0') | Out-Null
        $liveExe = Join-Path $liveDir 'tool.exe'
        Set-Content -LiteralPath $liveExe -Value 'x'
        # Dot-source only the two resolver functions, not the whole report.
        $src = [IO.File]::ReadAllText($repair)
        $fn1 = [regex]::Match($src, '(?ms)^function Get-NormalPath.*?^\}').Value
        $fn2 = [regex]::Match($src, '(?ms)^function Resolve-LivePath.*?^\}').Value
        $fn3 = [regex]::Match($src, '(?ms)^function Get-ToolDirectoryIndex.*?^\}').Value
        if (-not $fn1 -or -not $fn2) { Bad 'could not extract resolver functions' }
        else {
            . ([scriptblock]::Create($fn1 + "`n" + $fn3 + "`n" + $fn2))
            $dead = Join-Path (Join-Path (Join-Path $sandbox 'Widget-1.0.0') 'bin') 'tool.exe'
            $got = Resolve-LivePath $dead
            if ($got -eq $liveExe) { Good 'resolver picks highest version that really exists' }
            else { Bad "resolver returned '$got', expected '$liveExe'" }

            # MSIX shape: Name_1.0.0_x64__publisher -> Name_1.2.0_x64__publisher.
            # An app update replaces the whole WindowsApps folder (Codex
            # 26.1120 -> 26.1123 left every config pointing at the old one and
            # the resolver answering "no replacement found" while the new
            # package sat installed; listing WindowsApps is denied to a normal
            # user, so the Get-AppxPackage fallback carries this case live).
            $msixLiveDir = Join-Path (Join-Path $sandbox 'ZqApp_1.2.0_x64__pub') 'bin'
            New-Item -ItemType Directory -Force -Path $msixLiveDir | Out-Null
            $msixLiveExe = Join-Path $msixLiveDir 'tool.exe'
            Set-Content -LiteralPath $msixLiveExe -Value 'x'
            $msixLiveExe = (Get-Item -LiteralPath $msixLiveExe).FullName
            $gotMsix = Resolve-LivePath (Join-Path (Join-Path (Join-Path $sandbox 'ZqApp_1.0.0_x64__pub') 'bin') 'tool.exe')
            if ($gotMsix -eq $msixLiveExe) { Good 'resolver follows an MSIX underscore-version folder' }
            else { Bad "MSIX resolver returned '$gotMsix', expected '$msixLiveExe'" }

            # A version in the file name, replaced in place (winget's Godot:
            # Godot_v4.7.2-..._console.exe becomes Godot_v4.8-..._console.exe).
            $leafDirT = Join-Path $sandbox 'ZqEngine'
            New-Item -ItemType Directory -Force -Path $leafDirT | Out-Null
            foreach ($n in 'Zq_v4.8-stable_win64_console.exe', 'Zq_v4.8-stable_win64.exe', 'Zq_v4.6-stable_win64_console.exe') { Set-Content -LiteralPath (Join-Path $leafDirT $n) -Value 'x' }
            $gotLeaf = Resolve-LivePath (Join-Path $leafDirT 'Zq_v4.7.2-stable_win64_console.exe')
            $wantLeaf = (Get-Item -LiteralPath (Join-Path $leafDirT 'Zq_v4.8-stable_win64_console.exe')).FullName
            if ($gotLeaf -eq $wantLeaf) { Good 'resolver follows a version in the file name to the highest same-named file' }
            else { Bad "file-name version resolver returned '$gotLeaf', expected '$wantLeaf'" }

            # A tool that moved to a different tree: the old path is under one
            # root, the live copy under another. This is the RobloxForge bug --
            # sibling-only search said "no replacement found" while the server
            # was alive one tree over. Only a unique match may be returned.
            $homeRoot = Join-Path $sandbox 'home'
            $movedOwner = Join-Path (Join-Path $homeRoot 'MovedOwner') 'bin'
            New-Item -ItemType Directory -Force -Path $movedOwner | Out-Null
            $movedExe = Join-Path $movedOwner 'tool.exe'
            Set-Content -LiteralPath $movedExe -Value 'x'
            $deadMoved = Join-Path (Join-Path (Join-Path (Join-Path $sandbox 'elsewhere') 'MovedOwner') 'bin') 'tool.exe'
            $prevRoots = $env:UABS_TOOL_ROOTS
            try {
                $env:UABS_TOOL_ROOTS = $homeRoot
                $moved = Resolve-LivePath $deadMoved
                if ($moved -eq $movedExe) { Good 'resolver follows an owner folder that moved to another root' }
                else { Bad "moved-folder resolver returned '$moved', expected '$movedExe'" }
            } finally { $env:UABS_TOOL_ROOTS = $prevRoots }

            # The case above is also satisfied by the sibling rule, so it never
            # proved the tool-root search ran (it did not: a misplaced brace kept
            # that search inside the houseCARL branch). Here the dead tree is gone
            # entirely, the owner was renamed the way RobloxForge became
            # Roblox-Forge, and a second owner also carries mcp_server\server.py,
            # so only a normalised owner-name anchor gives a unique answer. Owner
            # names are sandbox-unique because the index also reads the real
            # User-scope roots of whoever runs the test.
            $liveRoot = Join-Path $sandbox 'tools2\Ai tools'
            $liveRoblox = Join-Path $liveRoot 'Zq-Widget-Forge\mcp_server'
            $decoy = Join-Path $liveRoot 'Zq-Gadget-Forge\mcp_server'
            New-Item -ItemType Directory -Force -Path $liveRoblox, $decoy | Out-Null
            Set-Content -LiteralPath (Join-Path $liveRoblox 'server.py') -Value 'x'
            Set-Content -LiteralPath (Join-Path $decoy 'server.py') -Value 'x'
            $deadRenamed = Join-Path $sandbox 'gone\Ai tools\ZqWidgetForge\mcp_server\server.py'
            $prevRoots = $env:UABS_TOOL_ROOTS
            try {
                $env:UABS_TOOL_ROOTS = (Join-Path $sandbox 'tools2')
                $script:ToolDirectoryIndex = $null
                $renamed = Resolve-LivePath $deadRenamed
                $wantRenamed = (Get-Item -LiteralPath (Join-Path $liveRoblox 'server.py')).FullName
                if ($renamed -eq $wantRenamed) { Good 'resolver follows a renamed owner (ZqWidgetForge -> Zq-Widget-Forge) across roots' }
                else { Bad "renamed-owner resolver returned '$renamed', expected '$wantRenamed'" }
                # Two owners with the same tail and no distinguishing name: refuse.
                $script:ToolDirectoryIndex = $null
                $ambiguous = Resolve-LivePath (Join-Path $sandbox 'gone\Ai tools\Nobody\mcp_server\server.py')
                if ($null -eq $ambiguous) { Good 'resolver refuses an ambiguous relocated tail' }
                else { Bad "resolver guessed between two owners: $ambiguous" }
            } finally { $env:UABS_TOOL_ROOTS = $prevRoots; $script:ToolDirectoryIndex = $null }
            # No version-stamped folder in the path: it must refuse to guess.
            $got2 = Resolve-LivePath (Join-Path (Join-Path $sandbox 'nothing') 'here.exe')
            if ($null -eq $got2) { Good 'resolver refuses to guess unversioned paths' }
            else { Bad "resolver invented a replacement: $got2" }
            # A single unrelated sibling is still the wrong owner, even when it
            # has exactly the same conventional server filename.
            $wrongOwner = Join-Path $sandbox 'unrelated\OtherOwner\mcp_server'
            New-Item -ItemType Directory -Path $wrongOwner -Force | Out-Null
            Set-Content -LiteralPath (Join-Path $wrongOwner 'server.py') -Value 'x'
            $script:ToolDirectoryIndex = @((Split-Path -Parent $wrongOwner), $wrongOwner)
            $wrong = Resolve-LivePath (Join-Path $sandbox 'unrelated\MissingOwner\mcp_server\server.py')
            if ($null -eq $wrong) { Good 'resolver does not substitute an unrelated sole sibling' }
            else { Bad "resolver selected an unrelated owner: $wrong" }
            $script:ToolDirectoryIndex = $null

            # The bundle registers houseCARL via the HOUSECARL_MCP env, and the
            # resolver must repoint a dead housecarl-mcp.exe from that registry
            # (its live root is not a version-stamped sibling of the dead path).
            $envMcpBak = $env:HOUSECARL_MCP
            try {
              $env:HOUSECARL_MCP = $liveExe
              $got3 = Resolve-LivePath (Join-Path (Join-Path $sandbox 'houseCARL') 'server\housecarl-mcp.exe')
              if ($got3 -eq $liveExe) { Good 'dead housecarl-mcp.exe repoints from HOUSECARL_MCP env' }
              else { Bad "env fallback returned '$got3', expected '$liveExe'" }
            } finally {
              if ($null -eq $envMcpBak) { Remove-Item Env:HOUSECARL_MCP -ErrorAction SilentlyContinue }
              else { $env:HOUSECARL_MCP = $envMcpBak }
            }

            # Escaping. A JSON config stores every separator doubled; writing a
            # lone backslash back produces an invalid escape and an unparseable
            # config. Two earlier attempts got this wrong in opposite directions
            # (one under-escaped, one produced four), so it is asserted here.
            $fnEsc = [regex]::Match($src, '(?ms)^function ConvertTo-ConfigLiteral.*?^\}').Value
            if (-not $fnEsc) { Bad 'ConvertTo-ConfigLiteral not found in Repair-McpPaths.ps1' }
            else {
                . ([scriptblock]::Create($fnEsc))
                $liveP = 'S:' + [char]92 + 'Tools' + [char]92 + 'App-1.2.0' + [char]92 + 'py.exe'
                $bs = [string][char]92
                $deadJson = 'S:' + $bs + $bs + 'Tools' + $bs + $bs + 'App-1.1.0' + $bs + $bs + 'py.exe'
                $deadToml = 'S:' + $bs + 'Tools' + $bs + 'App-1.1.0' + $bs + 'py.exe'
                $wantJson = 'S:' + $bs + $bs + 'Tools' + $bs + $bs + 'App-1.2.0' + $bs + $bs + 'py.exe'
                $gotJson = ConvertTo-ConfigLiteral -LivePath $liveP -DeadLiteral $deadJson
                if ($gotJson -ceq $wantJson) { Good 'JSON config keeps its doubled separators' }
                else { Bad "escaping wrong: got [$gotJson] want [$wantJson]" }
                $gotToml = ConvertTo-ConfigLiteral -LivePath $liveP -DeadLiteral $deadToml
                if ($gotToml -ceq $liveP) { Good 'TOML/YAML config keeps single separators' }
                else { Bad "escaping wrong: got [$gotToml] want [$liveP]" }
                # End to end: the rewritten JSON must still parse.
                $doc = '{"c":"' + $deadJson + '"}'
                try {
                    $round = ($doc.Replace($deadJson, $gotJson) | ConvertFrom-Json)
                    if ($round.c -ceq $liveP) { Good 'repointed JSON still parses to the live path' }
                    else { Bad "round trip produced $($round.c)" }
                } catch { Bad "repointed JSON no longer parses: $_" }
            }
        }
    } finally {
        Remove-Item -LiteralPath $sandbox -Recurse -Force -ErrorAction SilentlyContinue
    }
}
}

if (Use-Section '9. Provider starter settings are portable (no live-machine dump)') {
$starterFiles = @(
    '1-TAILORED-PROVIDER-TREES\Claude\COPY-TO-PROVIDER-HOME\settings.json',
    '1-TAILORED-PROVIDER-TREES\Codex\COPY-TO-PROVIDER-HOME\config.toml',
    '1-TAILORED-PROVIDER-TREES\Grok\COPY-TO-PROVIDER-HOME\config.toml',
    '1-TAILORED-PROVIDER-TREES\Kimi\COPY-TO-PROVIDER-HOME\config.toml',
    '1-TAILORED-PROVIDER-TREES\Hermes\COPY-TO-PROVIDER-HOME\config.yaml',
    'TOOLS\Install-Provider-Starter-Settings.ps1'
)
foreach ($rel in $starterFiles) {
    $p = Join-Path $PackRoot $rel
    if (-not (Test-Path -LiteralPath $p)) { Bad "missing $rel"; continue }
    $raw = [IO.File]::ReadAllText($p)
    if ($raw -match '(?i)C:\\Users\\[^\\\s"]+' -or $raw -match '(?i)(?<![a-z])[d-z]:[\\/]') {
        Bad "$rel contains a machine path"
    } else { Good $rel }
}
$aio = [IO.File]::ReadAllText((Join-Path $PackRoot 'INSTALL-AIO.ps1'))
if ($aio -match 'Install-Provider-Starter-Settings') { Good 'AIO calls starter-settings installer' }
else { Bad 'INSTALL-AIO.ps1 does not call Install-Provider-Starter-Settings.ps1' }
if ($aio -match 'Copy-Item -LiteralPath \$hCfgSrc -Destination \$hCfg') {
    Bad 'AIO still wholesale-copies Hermes config.yaml over a live home'
} else { Good 'AIO no longer overwrites a live Hermes config.yaml' }
$starterSrc = [IO.File]::ReadAllText((Join-Path $PackRoot 'TOOLS\Install-Provider-Starter-Settings.ps1'))
if ($starterSrc -match '(?mi)\$home\s*=') {
    Bad 'Install-Provider-Starter-Settings.ps1 assigns $HOME (PowerShell constant; aborts the starter pass)'
} else { Good 'starter settings do not assign $HOME' }
$doctorSrc = [IO.File]::ReadAllText((Join-Path $PackRoot 'TOOLS\Test-Installed-State.ps1'))
if ($doctorSrc -match '(?mi)^\s*\$home\s*=') {
    Bad 'Test-Installed-State.ps1 assigns $HOME (PowerShell constant; aborts the final doctor)'
} else { Good 'installed-state doctor does not assign $HOME' }
if ($doctorSrc -match 'bundle-contract') {
    Bad 'installed-state doctor still calls removed Forge 5.x bundle-contract'
} elseif ($doctorSrc -match '-m\s+skyrim_forge\s+doctor') { Good 'installed-state doctor uses Forge 6 health contract' }
else { Bad 'installed-state doctor does not run Forge doctor' }
# Section 17 executes Set-UabsGrokCompatCells on real temp configs and verifies
# all three default cells; a source-string match cannot prove the written TOML.
if ($aio -match 'Repair-UabsGrokDuplicatePlugins') {
    Good 'AIO collapses duplicate Grok superpowers plugins'
} else { Bad 'INSTALL-AIO.ps1 does not call Repair-UabsGrokDuplicatePlugins' }
if ($aio -match "Invoke-UabsSkillDedupe -Provider 'Grok'") {
    Bad 'AIO still dedupes Grok superpowers copies (TUI then fails with no reason)'
} else { Good 'AIO leaves Grok superpowers copies in ~/.grok/skills' }
if ($aio -match "Invoke-UabsSkillDedupe -Provider 'Hermes'") {
    Bad 'AIO still dedupes Hermes superpowers/ponytail copies (slash commands and autofill then disappear)'
} else { Good 'AIO leaves Hermes plugin copies in the skills dir (slash commands load that path)' }
if ($aio -match 'Remove-UabsHermesForeignHarnessDirs') {
    Good 'AIO strips foreign Superpowers manifests from the Hermes bridge'
} else { Bad 'INSTALL-AIO.ps1 does not strip foreign Superpowers manifests for Hermes' }
if ($aio -notmatch 'Stop-Process' -and $aio -notmatch "@\('gateway', 'stop'\)" -and
    $aio -match 'deferred-live-gateway') {
    Good 'AIO preserves running Hermes sessions and records deferral'
} else { Bad 'AIO still shuts down Hermes or hides live deferral' }
foreach ($gate in @('TESTS\Test-HermesLiveInstall.ps1','TESTS\Test-HermesProfiles.ps1')) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot $gate)
    if ($LASTEXITCODE -eq 0) { Good "$gate passed" } else { Bad "$gate failed" }
}
& $py.Source (Join-Path $PackRoot 'TESTS\test_install_live_skills.py')
if ($LASTEXITCODE -eq 0) { Good 'legacy skill comparison is read-only' } else { Bad 'legacy skill comparison regression failed' }
$stripRoot = Join-Path ([IO.Path]::GetTempPath()) ('uabs-hermes-strip-' + [guid]::NewGuid().ToString('n'))
try {
    New-Item -ItemType Directory -Force -Path (Join-Path $stripRoot '.hermes-plugin') | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $stripRoot 'skills\using-superpowers') | Out-Null
    [IO.File]::WriteAllText((Join-Path $stripRoot '.hermes-plugin\plugin.yaml'), "name: superpowers`n")
    [IO.File]::WriteAllText((Join-Path $stripRoot 'skills\using-superpowers\SKILL.md'), "---\nname: using-superpowers\n---\n")
    foreach ($foreign in @('.claude-plugin', '.codex-plugin', '.cursor-plugin', '.devin-plugin', '.kimi-plugin', '.muse-plugin')) {
        $dir = Join-Path $stripRoot $foreign
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        [IO.File]::WriteAllText((Join-Path $dir 'plugin.json'), '{ "name": "superpowers" }')
    }
    $stripped = @(Remove-UabsHermesForeignHarnessDirs -PluginRoot $stripRoot)
    $left = @($stripped | Where-Object { $_ })
    $stillThere = @()
    foreach ($foreign in @('.claude-plugin', '.codex-plugin', '.cursor-plugin', '.devin-plugin', '.kimi-plugin', '.muse-plugin')) {
        if (Test-Path -LiteralPath (Join-Path $stripRoot ($foreign + '\plugin.json'))) { $stillThere += $foreign }
    }
    $adapterOk = Test-Path -LiteralPath (Join-Path $stripRoot '.hermes-plugin\plugin.yaml')
    $skillOk = Test-Path -LiteralPath (Join-Path $stripRoot 'skills\using-superpowers\SKILL.md')
    if ($left.Count -eq 6 -and -not $stillThere.Count -and $adapterOk -and $skillOk) {
        Good 'Hermes Superpowers strip removes the six foreign manifests and keeps the adapter'
    } else {
        Bad ("Hermes Superpowers strip mismatch removed=$($left.Count) left=$($stillThere -join ',') adapter=$adapterOk skill=$skillOk")
    }
    $bundleSuper = Join-Path $PackRoot 'BUNDLED-TOOLS\plugins\superpowers'
    $guarded = $false
    try { Remove-UabsHermesForeignHarnessDirs -PluginRoot $bundleSuper } catch { $guarded = $true }
    if ($guarded -and (Test-Path -LiteralPath (Join-Path $bundleSuper '.kimi-plugin\plugin.json'))) {
        Good 'foreign-manifest strip refuses the shared Superpowers tree'
    } else { Bad 'foreign-manifest strip did not protect BUNDLED-TOOLS\plugins\superpowers' }
    $ledger = Join-Path $stripRoot 'last-github-update.json'
    [IO.File]::WriteAllText($ledger, "{`n  `"id`": `"rtk`",`n  `"tag`": `"v0.46.0`"`n}`n")
    Update-UabsComponentLedger -Path $ledger -Updates @(@{ id = 'rtk'; installed_version = '0.47.0' })
    $one = [IO.File]::ReadAllText($ledger) | ConvertFrom-Json
    Update-UabsComponentLedger -Path $ledger -Updates @(@{ id = 'playwright-cli'; installed_version = '@playwright/cli@0.1.20' })
    $two = [IO.File]::ReadAllText($ledger) | ConvertFrom-Json
    $ids = @($two.components | ForEach-Object { [string]$_.id })
    $rtkRow = @($two.components | Where-Object { $_.id -eq 'rtk' }) | Select-Object -First 1
    if ($one.schema -eq 1 -and @($one.components).Count -eq 1 -and $ids.Count -eq 2 -and $rtkRow.tag -eq 'v0.46.0' -and $rtkRow.installed_version -eq '0.47.0' -and ($ids -contains 'playwright-cli')) {
        Good 'component ledger keeps an array and merges installed versions'
    } else { Bad 'component ledger did not merge a legacy single object into a stable array' }
} finally {
    if (Test-Path -LiteralPath $stripRoot) { Remove-Item -LiteralPath $stripRoot -Recurse -Force -ErrorAction SilentlyContinue }
}
$grokStarter = [IO.File]::ReadAllText((Join-Path $PackRoot '1-TAILORED-PROVIDER-TREES\Grok\COPY-TO-PROVIDER-HOME\config.toml'))
if ($grokStarter -match '(?m)^\s*skills\s*=\s*false\s*$' -and $grokStarter -match '(?m)^\s*rules\s*=\s*false\s*$' -and $grokStarter -match '(?m)^\s*agents\s*=\s*false\s*$') {
    Good 'Grok starter config.toml turns off Claude skill, rule and agent inheritance'
} else { Bad 'Grok starter config.toml inherits Claude skills, rules or agents (the contract loads twice)' }
}

if (Use-Section '10. Forge framework truth lock (SPID/KID grammar anti-drift)') {
# Runs against the latest Forge release Get-Companions.ps1 fetched; Core and offline runs delegate to Forge.
$forgeRow=@($companionRows | Where-Object { $_.id -eq 'skyrim-forge' }) | Select-Object -First 1
$forgeZip=if ($forgeRow) { Join-Path $PackRoot ('BUNDLED-TOOLS\offline\'+$forgeRow.asset) } else { $null }
if (-not $forgeZip -or -not (Test-Path -LiteralPath $forgeZip)) { Good 'Skyrim framework content check delegated to Forge (no fetched release)' }
else {
    $proofRoot=Join-Path ([IO.Path]::GetTempPath()) ('uabs-forge-proof-'+[guid]::NewGuid().ToString('N'))
    try {
        if ((Get-FileHash -LiteralPath $forgeZip -Algorithm SHA256).Hash -ine $forgeRow.sha256) { throw 'Fetched Forge archive differs from companions.json.' }
        Expand-UabsZip -Zip $forgeZip -Dest $proofRoot
        $ownerRoot=Resolve-UabsSingleRoot $proofRoot
        $truthLock=Join-Path $ownerRoot 'integrations\skyrim-pack\skills\skyrim-distr-kid-validation\scripts\verify_framework_truth.py'
        if (-not $py) { throw 'Python missing for framework truth checks.' }
        $out=& $py.Source $truthLock 2>&1 | Out-String
        if ($LASTEXITCODE -eq 0 -and $out -match 'FRAMEWORK TRUTH LOCK: PASS') { Good ('Forge ' + $forgeRow.version + ' framework truth and production-path fixtures PASS') }
        else { Bad ('Owner framework truth lock failed: '+$out.Trim()) }
    } catch { Bad ('Forge framework check failed: '+$_.Exception.Message) }
    finally { if (Test-UabsPathWithin $proofRoot ([IO.Path]::GetTempPath())) { Remove-Item -LiteralPath $proofRoot -Recurse -Force -ErrorAction SilentlyContinue } }
}
}

if (Use-Section '11. Forge install root is versionless (upgrade cannot orphan five MCP configs)') {
# The failure this exists for: every provider stores the MCP command as a hard
# absolute path, so a version-stamped install directory renames itself out from
# under five configs on upgrade, and a provider that cannot spawn its server
# fails silently -- it just shows no tools. 7.8.0 shipped an installer that
# extracted to Skyrim-Forge-<version>, and Repair-McpPaths.ps1 existed to clean
# up after it. The cure is that the directory name never changes.
$forgeRootGate = Join-Path $PackRoot 'TESTS\Test-ForgeRootResolution.ps1'
if (-not (Test-Path -LiteralPath $forgeRootGate -PathType Leaf)) {
    Bad 'TESTS\Test-ForgeRootResolution.ps1 missing from the pack'
} else {
    $rootOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $forgeRootGate -PackRoot $PackRoot 2>&1 | Out-String
    if ($rootOut -match 'FORGE ROOT RESOLUTION: PASS') {
        Good 'Forge install root resolution PASS'
    } else {
        Bad ('Forge install root resolution failed:' + [Environment]::NewLine + ($rootOut.Trim()))
    }
}
}


if (Use-Section '12. Provider skill sync is content-authoritative on Windows') {
$providerSyncGate = Join-Path $PackRoot 'TESTS\Test-ProviderSkillSync.ps1'
if (-not (Test-Path -LiteralPath $providerSyncGate -PathType Leaf)) {
    Bad 'TESTS\Test-ProviderSkillSync.ps1 missing from the pack'
} else {
    $syncOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $providerSyncGate -PackRoot $PackRoot 2>&1 | Out-String
    if ($syncOut -match 'PROVIDER SKILL SYNC: PASS') {
        Good 'Provider skill same-metadata overwrite + user-skill preservation PASS'
    } else {
        Bad ('Provider skill sync regression failed:' + [Environment]::NewLine + ($syncOut.Trim()))
    }
}
}

if (Use-Section '12b. Hermes scanner override is temporary and reversible') {
$common = Join-Path $PackRoot 'TOOLS\UABS-Common.ps1'
$scanFx = Join-Path ([IO.Path]::GetTempPath()) ('uabs-hermes-scan-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scanFx | Out-Null
try {
    . $common
    $cases = @(
        @{ name='missing'; body="plugins:`n  enabled: []`n"; state='inserted'; final='' },
        @{ name='true'; body="plugins:`n  scan_on_install: true # keep`n"; state='changed-true'; final='scan_on_install: true # keep' },
        @{ name='operator-false'; body="plugins:`n  scan_on_install: false # mine`n"; state='already-present'; final='scan_on_install: false # mine' }
    )
    $wrong = @()
    foreach ($case in $cases) {
        $cfg = Join-Path $scanFx ($case.name + '.yaml')
        [IO.File]::WriteAllText($cfg, $case.body)
        $state = Set-UabsHermesPluginScanOff $cfg
        if ($state -ne $case.state -or [IO.File]::ReadAllText($cfg) -notmatch '(?m)^  scan_on_install: false') { $wrong += $case.name; continue }
        [void](Restore-UabsHermesPluginScan $cfg $state)
        $final = [IO.File]::ReadAllText($cfg)
        if (($case.final -and $final -notmatch [regex]::Escape($case.final)) -or
            (-not $case.final -and $final -match '(?m)^  scan_on_install:')) { $wrong += $case.name }
    }
    if ($wrong.Count) { Bad ('Hermes scan lifecycle failed: ' + ($wrong -join ', ')) }
    else { Good 'Hermes scanner setting is restored for inserted, true, and operator-false cases' }
} finally {
    Remove-Item -LiteralPath $scanFx -Recurse -Force -ErrorAction SilentlyContinue
}
}


function Test-UabsPackPath([string]$Path) {
  if ([string]::IsNullOrEmpty($Path)) { return $false }
  try { return [bool](Test-Path -LiteralPath $Path -PathType Leaf -ErrorAction SilentlyContinue) }
  catch { return $false }
}

if (Use-Section '13. MCP profile catalog and the shared config writer') {
# Both MCP writers share TOOLS\UABS-Mcp-Write.ps1. Every config bug this pack has
# shipped was a bug in one of three config shapes that the other two did not
# have, and each was found on a user's machine rather than in a test.
$mcpGate = Join-Path $PackRoot 'TESTS\Test-McpProfiles.ps1'
if (-not (Test-Path -LiteralPath $mcpGate -PathType Leaf)) {
    Bad 'TESTS\Test-McpProfiles.ps1 missing from the pack'
} else {
    $mcpOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $mcpGate -PackRoot $PackRoot 2>&1 | Out-String
    if ($mcpOut -match 'MCP PROFILE GATE: PASS') {
        Good 'MCP profile catalog + shared config writer PASS'
    } else {
        Bad ('MCP profile gate failed:' + [Environment]::NewLine + ($mcpOut.Trim()))
    }
}
$taskGate = Join-Path $PackRoot 'TESTS\Test-TaskRecipes.ps1'
if (-not (Test-Path -LiteralPath $taskGate -PathType Leaf)) { Bad 'TESTS\Test-TaskRecipes.ps1 missing' }
else {
    $taskOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $taskGate -PackRoot $PackRoot 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -and $taskOut -match 'TASK RECIPE GATE: PASS') { Good 'Task routing, composition, scoped activation and personal-config preservation PASS' }
    else { Bad ('Task recipe gate failed: ' + $taskOut.Trim()) }
}
}
if (Use-Section '14. Evidence-behaviour scenarios still contain their defects') {
# These fixtures measure whether an agent goes and looks instead of guessing.
# Scoring the agent is a judgement; scoring the FIXTURE is not, and a benchmark
# whose defects have quietly been repaired passes everything while measuring
# nothing.
$scenCheck = Join-Path $PackRoot 'TESTS\evidence-scenarios\check_fixtures.py'
if (-not (Test-UabsPackPath $scenCheck)) {
    Bad 'TESTS\evidence-scenarios\check_fixtures.py missing from the pack'
} elseif (-not $py) {
    Bad 'python not found; evidence scenario fixtures skipped'
} else {
    $scenOut = & $py.Source $scenCheck 2>&1 | Out-String
    if ($scenOut -match 'EVIDENCE SCENARIOS: fixtures intact') {
        Good 'evidence scenario fixtures intact'
    } else {
        Bad ('evidence scenario fixtures no longer test what they claim:' + [Environment]::NewLine + ($scenOut.Trim()))
    }
}

# Routing fixtures: A's payload must stay unreachable without rendering and B's
# must stay reachable without it. They are a matched pair, and if either drifts
# the benchmark stops measuring the distinction the release exists for.
$routeCheck = Join-Path $PackRoot 'TESTS\routing-scenarios\check_fixtures.py'
if (-not (Test-UabsPackPath $routeCheck)) {
    Bad 'TESTS\routing-scenarios\check_fixtures.py missing from the pack'
} elseif (-not $py) {
    Bad 'python not found; routing scenario fixtures skipped'
} else {
    $routeOut = & $py.Source $routeCheck 2>&1 | Out-String
    if ($routeOut -match 'ROUTING SCENARIOS: fixtures intact') {
        Good 'routing scenario fixtures intact'
    } else {
        Bad ('routing scenario fixtures no longer test what they claim:' + [Environment]::NewLine + ($routeOut.Trim()))
    }
}
}

if (Use-Section '15. Starter templates cannot smuggle MCP servers onto a fresh machine') {
# Through 7.9.7 the Hermes starter carried five live servers and this gate said
# PASS. Install-Provider-Starter-Settings.ps1 copies a template WHOLE onto a
# machine with no config, so anything left in one is a fresh-install default.
# A contract in the python suite checks the guard still exists; this checks it
# still WORKS, which is the part that protects a user's machine.
$starterPs = Join-Path $PackRoot 'TOOLS\Install-Provider-Starter-Settings.ps1'
if (-not (Test-UabsPackPath $starterPs)) {
    Bad 'TOOLS\Install-Provider-Starter-Settings.ps1 missing from the pack'
} else {
    $guardSrc = [IO.File]::ReadAllText($starterPs)
    $guardFn = [regex]::Match($guardSrc, '(?s)function Test-UabsPortableTemplate \{.*?\r?\n\}')
    if (-not $guardFn.Success) {
        Bad 'Test-UabsPortableTemplate not found in the starter installer'
    } else {
        . ([scriptblock]::Create($guardFn.Value))

        # 1. Every template the pack actually ships must be accepted.
        $refused = @()
        Get-ChildItem (Join-Path $PackRoot '1-TAILORED-PROVIDER-TREES\*\COPY-TO-PROVIDER-HOME\*') -File |
          ForEach-Object {
            try { Test-UabsPortableTemplate -Path $_.FullName }
            catch { $refused += ($_.Directory.Parent.Name + '\' + $_.Name) }
          }
        if ($refused.Count) { Bad ('shipped starter templates refused by the guard: ' + ($refused -join ', ')) }
        else { Good 'all shipped starter templates pass the portability guard' }

        # 2. Each defect 7.9.7 shipped must be refused, plus the comment case
        #    that must NOT be -- the explanation names the banned literals.
        $fx = Join-Path ([IO.Path]::GetTempPath()) ('uabs-starter-fx-' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Force -Path $fx | Out-Null
        try {
            $cases = [ordered]@{
                'live-yaml.yaml' = @{ refuse = $true;  body = "model:`n  a: b`nmcp_servers:`n  firecrawl:`n    command: npx`n" }
                'live-toml.toml' = @{ refuse = $true;  body = "model = 'x'`n[mcp_servers.github]`ncommand = 'npx'`n" }
                'live-json.json' = @{ refuse = $true;  body = '{"mcpServers":{"github":{"command":"npx"}}}' }
                'unpinned.yaml'  = @{ refuse = $true;  body = "mcp_servers: {}`na: '@playwright/mcp@latest'`n" }
                # Any drive but C:, plain or JSON-escaped; a URL's "s:/" is not a drive.
                'drive.toml'     = @{ refuse = $true;  body = "tools = '" + 'Q' + ":\Tools\x'`n" }
                'drive.json'     = @{ refuse = $true;  body = '{"tools":"' + 'q' + ':\\Tools\\x"}' }
                'drive-dot.yaml' = @{ refuse = $true;  body = 'python: ' + 'Q' + ":\.venv\Scripts\python.exe`n" }
                'drive-root.yaml' = @{ refuse = $true;  body = 'root: ' + 'Q' + ":/`n" }
                'url.yaml'       = @{ refuse = $false; body = "base: https://example.com/v1`nlocal: http://127.0.0.1:8000/mcp`n" }
                'clean.yaml'     = @{ refuse = $false; body = "# mcp_servers: only a comment, and @latest in prose`nmcp_servers: {}`nmodel:`n  a: b`n" }
            }
            $wrong = @()
            foreach ($n in $cases.Keys) {
                $p = Join-Path $fx $n
                [IO.File]::WriteAllText($p, $cases[$n].body)
                $threw = $false
                try { Test-UabsPortableTemplate -Path $p } catch { $threw = $true }
                if ($threw -ne $cases[$n].refuse) {
                    $wrong += ('{0} (expected {1})' -f $n, $(if ($cases[$n].refuse) { 'refused' } else { 'accepted' }))
                }
            }
            if ($wrong.Count) { Bad ('starter guard verdicts wrong for: ' + ($wrong -join ', ')) }
            else { Good 'starter guard refuses live MCP entries, @latest and drive paths, and tolerates comments and URLs' }
        } finally {
            Remove-Item -LiteralPath $fx -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

# The Hermes starter is the file that actually regressed. Check the shipped
# artifact directly, not only the guard that is supposed to protect it.
$hermesCfg = Join-Path $PackRoot '1-TAILORED-PROVIDER-TREES\Hermes\COPY-TO-PROVIDER-HOME\config.yaml'
if (-not (Test-UabsPackPath $hermesCfg)) {
    Bad 'Hermes starter config.yaml missing from the pack'
} else {
    $hraw = [IO.File]::ReadAllText($hermesCfg)
    $hcode = (($hraw -split "`r?`n") | Where-Object { $_ -notmatch '^\s*#' }) -join "`n"
    $banned = @('sequential-thinking', '@modelcontextprotocol/server-github', '@latest', 'firecrawl-mcp')
    $found = @($banned | Where-Object { $hcode -match [regex]::Escape($_) })
    if ($found.Count) { Bad ('the Hermes starter would register: ' + ($found -join ', ')) }
    elseif ($hcode -notmatch '(?m)^mcp_servers:\s*\{\s*\}') { Bad 'the Hermes starter no longer declares an empty mcp_servers' }
    else { Good 'a fresh Hermes install inherits no MCP servers from the template' }
}
}

if (Use-Section '15a. Hermes JSON inventory excludes native stderr notices') {
$inventoryFn = [regex]::Match([IO.File]::ReadAllText($starterPs), '(?s)function Remove-UabsHermesLegacyOpenRouterExtra \{.*?\r?\n\}')
$inventoryProbe = [regex]::Match($inventoryFn.Value, '(?s)try \{\s*\$output = .*?finally \{ \$ErrorActionPreference = \$prevEap \}')
if (-not $inventoryProbe.Success) { Bad 'Hermes inventory stdout/stderr probe not found' }
else {
    $fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-json-stream-' + [guid]::NewGuid().ToString('N') + '.cmd')
    try {
        $exe = $fixture; $key = 'providers'
        foreach ($missing in @($false, $true)) {
            $body = if ($missing) { "@echo off`r`necho Config key not set: providers 1>&2`r`nexit /b 1`r`n" }
                    else { "@echo off`r`necho {`"fixture`":true}`r`necho harmless runtime notice 1>&2`r`nexit /b 0`r`n" }
            [IO.File]::WriteAllText($fixture, $body, [Text.Encoding]::ASCII)
            $prevEap = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            . ([scriptblock]::Create($inventoryProbe.Value))
            if ($missing) {
                if ($code -ne 1 -or ($output | Out-String) -notmatch 'Config key not set') { throw 'missing-key stderr was lost' }
            } elseif ($code -ne 0 -or -not ($raw | ConvertFrom-Json).fixture) { throw 'stderr contaminated JSON stdout' }
        }
        Good 'valid JSON survives stderr notices; missing-key stderr remains available'
    } catch { Bad ('Hermes inventory stream regression: ' + $_.Exception.Message) }
    finally { Remove-Item -LiteralPath $fixture -Force -ErrorAction SilentlyContinue }
}
}

if (Use-Section '15b. SillyTavern gateway stays a roleplay profile') {
$stInstaller = Join-Path $PackRoot 'TOOLS\Install-SillyTavernGateway.ps1'
$stTemplate = Join-Path $PackRoot '1-TAILORED-PROVIDER-TREES\Hermes\profiles\sillytavern\config.yaml'
if (-not (Test-Path -LiteralPath $stInstaller) -or -not (Test-Path -LiteralPath $stTemplate)) {
    Bad 'SillyTavern gateway installer or profile template is missing'
} else {
    $stRaw = [IO.File]::ReadAllText($stTemplate)
    $stCode = (($stRaw -split "`r?`n") | Where-Object { $_ -notmatch '^\s*#' }) -join "`n"
    $bannedTools = @('terminal', 'code_execution', 'browser', 'computer_use')
    $inApi = [regex]::Match($stCode, '(?s)platform_toolsets:\s*\r?\n\s*api_server:\s*\r?\n(?<body>(?:\s+-\s+\S+\s*\r?\n)+)')
    $apiBody = if ($inApi.Success) { $inApi.Groups['body'].Value } else { '' }
    $leaked = @($bannedTools | Where-Object { $apiBody -match ('(?m)^\s+-\s+' + [regex]::Escape($_) + '\s*$') })
    $needed = @('vision', 'image_gen', 'web', 'file', 'memory', 'skills')
    $missingTools = @($needed | Where-Object { $apiBody -notmatch ('(?m)^\s+-\s+' + [regex]::Escape($_) + '\s*$') })
    if (-not $inApi.Success) { Bad 'SillyTavern profile has no api_server toolset list' }
    elseif ($leaked.Count) { Bad ('SillyTavern api_server still enables ' + ($leaked -join ', ')) }
    elseif ($missingTools.Count) { Bad ('SillyTavern api_server is missing ' + ($missingTools -join ', ')) }
    elseif ($stCode -match 'sk-or-|ghp_|hsg_') { Bad 'SillyTavern profile template contains a live credential' }
    else { Good 'SillyTavern api_server toolset is roleplay-only' }

    $fxHome = Join-Path ([IO.Path]::GetTempPath()) ('uabs-st-gateway-' + [guid]::NewGuid().ToString('n'))
    try {
        New-Item -ItemType Directory -Force -Path $fxHome | Out-Null
        [IO.File]::WriteAllText((Join-Path $fxHome '.env'), "API_SERVER_ENABLED=true`r`nAPI_SERVER_KEY=local-test-key-not-a-secret`r`nAPI_SERVER_PORT=8642`r`n")
        & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $stInstaller -PackRoot $PackRoot -HermesHome $fxHome | Out-Null
        $skillOk = @(
            'skills\sillytavern-gateway\SKILL.md',
            'skills\adult-character-sheet\SKILL.md',
            'skills\adult-image-caption\SKILL.md'
        ) | Where-Object { -not (Test-Path -LiteralPath (Join-Path $fxHome ('profiles\sillytavern\' + $_))) }
        $link = Get-Item -LiteralPath (Join-Path $fxHome 'profiles\sillytavern\.env')
        $launcher = [IO.File]::ReadAllText((Join-Path $fxHome 'START-HERMES-GATEWAY.ps1'))
        if ($skillOk.Count) { Bad ('SillyTavern install missed skills: ' + ($skillOk -join ', ')) }
        elseif ($link.LinkType -ne 'HardLink') { Bad 'SillyTavern profile .env was not hard-linked to the home .env' }
        elseif ($launcher -notmatch [regex]::Escape('-p $ProfileName gateway')) { Bad 'gateway launcher does not start the sillytavern profile' }
        else { Good 'SillyTavern installer writes the lean profile, three skills, and launcher' }
    } finally {
        Remove-Item -LiteralPath $fxHome -Recurse -Force -ErrorAction SilentlyContinue
    }
}
}

if (Use-Section '16. One-click install wires what is installed, not what is wanted') {
$stGatewayGate = Join-Path $PackRoot 'TESTS\Test-SillyTavernGateway.ps1'
& (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $stGatewayGate -PackRoot $PackRoot
if ($LASTEXITCODE -ne 0) { Bad 'SillyTavern installer/launcher regression checks failed' }
else { Good 'SillyTavern installer/launcher regression checks passed' }
# Through v8.0.4 a plain run assumed all five providers and the bootstrap then
# DOWNLOADED the missing ones. A detector decides that now, so it is exercised
# against a real filesystem rather than trusted because the source reads right.
$detectGate = Join-Path $PackRoot 'TESTS\Test-ProviderDetection.ps1'
if (-not (Test-UabsPackPath $detectGate)) {
    Bad 'TESTS\Test-ProviderDetection.ps1 missing from the pack'
} else {
    $detectOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $detectGate -PackRoot $PackRoot 2>&1 | Out-String
    if ($detectOut -match 'PROVIDER DETECTION GATE: PASS') {
        Good 'provider auto-detection PASS'
    } else {
        Bad ('provider detection gate failed:' + [Environment]::NewLine + ($detectOut.Trim()))
    }
}

foreach ($freshGate in @('Test-ProviderBootstrap.ps1','Test-WorkspaceSeeding.ps1','Test-InstallerPreservation.ps1','Test-ProviderHookScope.ps1','Test-DoctorProviderScope.ps1','Test-McpLaunchPaths.ps1','Test-McpUserState.ps1','Test-InstallerSteps.ps1')) {
    # PS5.1 wraps successful native stderr as ErrorRecords. Capture diagnostics
    # without treating them as process failure; require exit 0 AND a final proof.
    $freshEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        $freshOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot ('TESTS\' + $freshGate)) -PackRoot $PackRoot 2>&1 | Out-String
        $freshCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $freshEap }
    if ($freshCode -eq 0 -and $freshOut -match 'GATE: PASS') { Good ($freshGate + ' passed') }
    else { Bad ($freshGate + ':' + [Environment]::NewLine + $freshOut.Trim()) }
}
}

if (Use-Section '17. Grok hook repair and effective discovery') {
$grokPluginOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-GrokPluginDedupe.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $grokPluginOut -match 'GROK PLUGIN DEDUPE GATE: PASS') { Good 'Grok plugin version selection and backup scope' }
else { Bad ('Grok plugin dedupe failed:' + [Environment]::NewLine + $grokPluginOut) }
$agPluginOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-AntigravityPluginDedupe.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $agPluginOut -match 'ANTIGRAVITY PLUGIN DEDUPE GATE: PASS') { Good 'Antigravity plugin ownership and copy dedupe' }
else { Bad ('Antigravity plugin dedupe failed:' + [Environment]::NewLine + $agPluginOut) }
$hookRepairGate = Join-Path $PackRoot 'TESTS\Test-GrokHookRepair.ps1'
$hookRepairOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $hookRepairGate -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $hookRepairOut -match 'GROK HOOK REPAIR GATE: PASS') {
    Good 'hook repair preserves settings, is idempotent, and detects effective duplicate/invalid hooks'
} else { Bad ('Grok hook repair failed:' + [Environment]::NewLine + $hookRepairOut) }
}

if (Use-Section '18. Codex native hook retirement') {
$codexHookGate = Join-Path $PackRoot 'TESTS\Test-CodexHookRetirement.ps1'
$codexHookOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $codexHookGate -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $codexHookOut -match 'CODEX HOOK RETIREMENT GATE: PASS') {
    Good 'native legacy gates retired; exact backups, custom hooks/trust, fresh/custom homes and reruns verified'
} else { Bad ('Codex hook retirement failed:' + [Environment]::NewLine + $codexHookOut) }
$cleanupTruthOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-CleanupTruth.ps1') -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0 -and $cleanupTruthOut -match 'CLEANUP TRUTH GATE: PASS') {
    Good 'leftover cleanup exits non-zero on a failed removal, counts only freed bytes, never edits a config it could not back up'
} else { Bad ('Leftover cleanup truth failed:' + [Environment]::NewLine + $cleanupTruthOut) }
}

if (Use-Section '19. Ponytail Cursor and Impeccable security regressions') {
$nodeForCursor = Get-Command node -ErrorAction SilentlyContinue
if (-not $nodeForCursor) { Bad 'Node is required to exercise the shipped Ponytail Cursor and Impeccable security regressions' }
else {
    $cursorRegression = & $nodeForCursor.Source (Join-Path $PackRoot 'TESTS\ponytail-cursor-regression.cjs') 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -and $cursorRegression -match 'PONYTAIL CURSOR REGRESSION: PASS') {
        Good 'adversarial command completes within 3 seconds; real names recognized, embedded personal names preserved'
    } else { Bad ('Ponytail Cursor security regression failed:' + [Environment]::NewLine + $cursorRegression) }
    $impeccableRegression = & $nodeForCursor.Source (Join-Path $PackRoot 'TESTS\impeccable-security-regressions.mjs') 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -and $impeccableRegression -match '(?i)IMPECCABLE SECURITY REGRESSIONS:?\s+PASS') {
        Good 'Impeccable CodeQL security regressions pass across canonical and live scripts'
    } else { Bad ('Impeccable security regressions failed:' + [Environment]::NewLine + $impeccableRegression) }
}

$headroomCleanupGate = Join-Path $PackRoot 'TESTS\Test-HeadroomTaskCleanup.ps1'
$headroomCleanupOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $headroomCleanupGate -PackRoot $PackRoot 2>&1 | Out-String
if ($LASTEXITCODE -eq 0) { Good 'Headroom scheduled-task retirement preserves non-bundle tasks' }
else { Bad ('Headroom task cleanup regression failed:' + [Environment]::NewLine + $headroomCleanupOut) }
}

if (Use-Section '20. Maintainer lifecycle and documentation contracts') {
& (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TESTS\Test-GitHubVerdict.ps1')
if ($LASTEXITCODE -eq 0) { Good 'exact-SHA CI verdicts and bounded waiting pass' }
else { Bad 'GitHub verdict regression failed' }
if ($py) {
    foreach ($gate in @('TOOLS\verify_docs.py','TESTS\test_maintainer_contract.py','TESTS\test_maintainability_audit.py')) {
        & $py.Source (Join-Path $PackRoot $gate)
        if ($LASTEXITCODE -eq 0) { Good ($gate + ' passed') }
        else { Bad ($gate + ' failed') }
    }
    & $py.Source (Join-Path $PackRoot 'TOOLS\audit_maintainability.py') (Join-Path $PackRoot '.') '--strict'
    if ($LASTEXITCODE -eq 0) { Good 'Maintainability audit: no duplicates, oversized skills or broken ADRs' }
    else { Bad 'Maintainability audit found hard drift' }
}
}

Write-SectionTime
Write-Host ''
if ($script:sectionsRun -eq 0) { Write-Host '  FAIL no section ran' -ForegroundColor Red; $fail++ }
$scope = if ($Shard) { " (shard $Shard of 4, $script:sectionsRun sections)" } else { " ($script:sectionsRun sections)" }
if ($fail -eq 0) {
    Write-Host "PACK GATE: PASS$scope" -ForegroundColor Green
    exit 0
} else {
    Write-Host "PACK GATE: FAIL ($fail problem(s))" -ForegroundColor Red
    exit 1
}
