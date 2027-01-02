<#
.SYNOPSIS
  Final fail-closed installed-state doctor for Ultimate AI Starter Bundle.
#>
[CmdletBinding()]
param(
  [string]$PackRoot,
  [string[]]$Providers = @('Claude','Codex','Grok','Kimi','Hermes','Antigravity','GrokBot'),
  [switch]$SkipSkills,
  [switch]$SkipForge
)
$ErrorActionPreference='Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
Sync-UabsProcessPathFromRegistry
Set-UabsConsoleTitle  # this window keeps the title it has now
# Join-Path, not Join-UabsPath: the helper lives inside the file being sourced.
# Needed for Test-UabsServerDeclared in the capability-state section -- without it
# every component reports "registered: none", which is a wrong answer rather
# than a visible failure.
. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
$Providers = @($Providers | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$catalog = Get-UabsCatalog
$state = $null
$rtkRuntime = $null
$errors = New-Object System.Collections.Generic.List[string]
$warnings = New-Object System.Collections.Generic.List[string]
function Err([string]$m){ [void]$errors.Add($m); Write-UabsBad $m }
function Warn([string]$m){ [void]$warnings.Add($m); Write-UabsWarn $m }
function Resolve-Exe([string]$Provider) {
  return (Resolve-UabsProviderExe -Provider $Provider)
}
Write-UabsStep 'Final installed-state doctor'

# Ponytail parking is a deliberate state: record it once so every check agrees.
$script:ponyOff = $false
$ponyStatePath = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\ponytail-mode\state.json'
if (Test-Path -LiteralPath $ponyStatePath -PathType Leaf) {
  # [IO.File]::ReadAllText avoids the ANSI decoding that Get-Content applies.
  try { $script:ponyOff = (([IO.File]::ReadAllText($ponyStatePath) | ConvertFrom-Json).mode -in @('off', 'auto')) } catch { $script:ponyOff = $false }
}
foreach ($issue in @(Repair-UabsHookShellPath -CheckOnly)) { Err $issue }
# VERSION.txt is the one source. The doctor used to restate 7.8.0 in four
# places, so a release bump could leave the doctor failing a correct install.
$packVersion = [IO.File]::ReadAllText((Join-Path $PackRoot 'VERSION.txt')).Trim()
$packBare = $packVersion.TrimStart('v','V')
# Three or more parts. v7.9.8.5 was the pack's first four-part version, and it
# widened check_versions.py and test_version_sources but not this gate -- so the
# doctor failed the release that shipped it, on a correct tree. A version format
# is agreed by every check that reads it or by none of them.
if ($packBare -notmatch '^\d+(\.\d+){2,}$') { Err "Pack VERSION.txt is not a dotted version of three or more parts: $packVersion" }
$statePath=Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\install-state.json'
if(-not(Test-Path -LiteralPath $statePath -PathType Leaf)){Err 'install-state.json is missing.'}
else{
  try{
    $state=[IO.File]::ReadAllText($statePath)|ConvertFrom-Json
    if($state.version -ne $packBare){Err "install-state version is $($state.version), expected $packBare."}
    foreach($prop in $state.components.PSObject.Properties){
      if($prop.Value.status -in @('error','failed')){Err "component $($prop.Name) status=$($prop.Value.status)"}
    }
  }catch{Err ('install-state unreadable: '+$_.Exception.Message)}
}

# The slowest independent read-only probes start now, side by side, and each
# check below reads its own answer at the same place, in the same order, with
# the same verdicts it always had: six Forge-owned skill checks (~3 s each, one
# powershell.exe per provider), the apps-by-name report (~8 s) and the two
# Claude session-log audits were ~35 s of a 33-69 s doctor run one after
# another. A probe that cannot start or does not finish runs inline instead.
$script:DoctorBg = @{}
$bgForgeRoot = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT','User')
if (-not $bgForgeRoot) { $bgForgeRoot = $env:SKYRIM_FORGE_ROOT }
$bgForgeOwner = if ($bgForgeRoot) { Join-Path $bgForgeRoot 'Install-Skyrim-Pack.ps1' } else { $null }
# Windows PowerShell 5.1 children get the 5.1 module folders, never this process's
# PSModulePath: under a pwsh 7 parent (or a user-scope PSModulePath listing the 7.x
# folders) 5.1 loads the 7.x Microsoft.PowerShell.Utility and loses Get-FileHash.
$winPs51ModulePath = (@((Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'WindowsPowerShell\Modules'),
    (Join-Path $(if ($env:ProgramFiles) { $env:ProgramFiles } else { Join-Path $env:SystemDrive 'Program Files' }) 'WindowsPowerShell\Modules'),
    (Join-Path ([Environment]::GetFolderPath('System')) 'WindowsPowerShell\v1.0\Modules')) -join ';')
if (-not $SkipForge -and -not $SkipSkills -and $state -and (@($state.content_packs) -contains 'skyrim') -and $bgForgeOwner -and (Test-Path -LiteralPath $bgForgeOwner -PathType Leaf)) {
  $bgPowerShell = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
  foreach ($bgProvider in $Providers) {
    $script:DoctorBg['forge-check:' + $bgProvider] = @{ Key = $bgForgeOwner; Handle = (Start-UabsBackgroundProcess -Exe $bgPowerShell -ArgList @('-NoProfile','-ExecutionPolicy','Bypass','-File',$bgForgeOwner,'-Provider',$bgProvider,'-Check') -Env @{ PSModulePath = $winPs51ModulePath }) }
  }
}
# Codex's own skills index (`codex debug prompt-input`, 2-7 s, read-only).
if (-not $SkipSkills -and ($Providers -contains 'Codex')) {
  $bgCodex = Resolve-Exe 'Codex'
  if ($bgCodex) { $script:DoctorBg['codex-prompt-input'] = @{ Key = $bgCodex; Handle = (Start-UabsBackgroundProcess -Exe $bgCodex -ArgList @('debug', 'prompt-input')) } }
}
$bgAppScript = Join-Path $PSScriptRoot 'app_paths.py'
$bgAppPython = $null
try { $bgAppPython = Get-UabsPythonExecutable } catch { $bgAppPython = $null }
if ($bgAppPython -and (Test-Path -LiteralPath $bgAppScript -PathType Leaf)) {
  $script:DoctorBg['app-paths'] = @{ Key = ($bgAppPython + '|' + $bgAppScript); Handle = (Start-UabsBackgroundProcess -Exe $bgAppPython -ArgList @($bgAppScript, '--json', '--no-version') -Env @{ PYTHONIOENCODING = 'utf-8' }) }
  # The two Claude session-log audits read the newest logs of the last week (a heavy user has gigabytes: both have a cap);
  # the MSIX redirect scan walks every packaged app's LocalCache (~1.5 s).
  foreach ($bgAudit in @(
      @{ Name = 'spawn-audit'; Script = (Join-Path $PSScriptRoot 'agent_spawn_audit.py'); Args = @('--json', '--days', '7', '--max', '40') },
      @{ Name = 'ctx-audit'; Script = (Join-Path $PSScriptRoot 'claude_context_audit.py'); Args = @('--json', '--days', '7', '--budget-mb', '300') },
      @{ Name = 'msix-redirect'; Script = (Join-Path $PSScriptRoot 'msix_redirect.py'); Args = @('--json') },
      @{ Name = 'companion-health'; Script = (Join-Path $PSScriptRoot 'check_companion_health.py'); Args = @('--json', '--timeout', '25') })) {
    if (Test-Path -LiteralPath $bgAudit.Script -PathType Leaf) {
      $script:DoctorBg[$bgAudit.Name] = @{ Key = ($bgAppPython + '|' + $bgAudit.Script); Handle = (Start-UabsBackgroundProcess -Exe $bgAppPython -ArgList (@($bgAudit.Script) + $bgAudit.Args) -Env @{ PYTHONIOENCODING = 'utf-8' }) }
    }
  }
}
function Receive-UabsDoctorProbe([string]$Name, [string]$Key) {
  <# The prefetched answer for $Name when it was started for the same $Key, else $null. #>
  if (-not $script:DoctorBg.ContainsKey($Name)) { return $null }
  $entry = $script:DoctorBg[$Name]
  $script:DoctorBg.Remove($Name)
  if ([string]$entry.Key -ne [string]$Key -or -not $entry.Handle) { return $null }
  return (Receive-UabsBackgroundProcess -Handle $entry.Handle -TimeoutSeconds 300)
}

# UABS-03: an owner-managed Reverse THIS! component is not healthy just because
# the catalog or install-state says so. Verify the pointer, owner state, shims and
# the owner doctor; a stale/incompatible pairing is visible in the report.
$reverseHealth=[ordered]@{status='not-selected'}
$reverseComponent=@($catalog.components | Where-Object { $_.id -eq 'reverse-this' }) | Select-Object -First 1
$reverseState=$null
if ($state -and $state.components -and $reverseComponent) {
  $reverseProperty=$state.components.PSObject.Properties['reverse-this']
  if ($reverseProperty) { $reverseState=$reverseProperty.Value }
}
if ($reverseComponent -and $reverseState -and $reverseState.status -eq 'owner-managed') {
  $reverseHealth.status='failed'
  $reversePointer=Join-Path $env:LOCALAPPDATA 'ReverseThis\kit.json'
  try {
    if (-not (Test-Path -LiteralPath $reversePointer -PathType Leaf)) { throw 'owner pointer is missing' }
    $reverseReceipt=[IO.File]::ReadAllText($reversePointer) | ConvertFrom-Json
    if (-not $reverseReceipt.kit_root -or -not [IO.Path]::IsPathRooted($reverseReceipt.kit_root)) { throw 'owner pointer is malformed' }
    $reverseRoot=[IO.Path]::GetFullPath($reverseReceipt.kit_root).TrimEnd([char[]]@('\','/'))
    if (-not (Test-Path -LiteralPath $reverseRoot -PathType Container)) { throw 'owner root is missing' }
    $reverseVersionFile=Join-Path $reverseRoot 'VERSION'
    if (-not (Test-Path -LiteralPath $reverseVersionFile -PathType Leaf)) { throw 'owner VERSION is missing' }
    $reverseVersion=([IO.File]::ReadAllText($reverseVersionFile)).Trim()
    if ($reverseVersion -notmatch '^\d+\.\d+\.\d+$') { throw 'owner VERSION is invalid' }
    $reverseStateFile=Join-Path $reverseRoot 'sandbox\installed.json'
    if (-not (Test-Path -LiteralPath $reverseStateFile -PathType Leaf)) { throw 'owner installed.json is missing' }
    $reverseOwnerState=[IO.File]::ReadAllText($reverseStateFile) | ConvertFrom-Json
    if ($reverseOwnerState.schema -ne 1 -or -not $reverseOwnerState.tools) { throw 'owner installed.json is malformed' }
    if (([IO.Path]::GetFullPath([string]$reverseOwnerState.kit_root).TrimEnd([char[]]@('\','/')) -ne $reverseRoot)) { throw 'owner installed.json kit_root disagrees with its pointer' }
    foreach ($toolRow in @($reverseOwnerState.tools.PSObject.Properties.Value)) {
      foreach ($shim in @($toolRow.shims.PSObject.Properties.Value)) {
        if (-not $shim) { continue }
        $shimPath=[IO.Path]::GetFullPath((Join-Path $reverseRoot ([string]$shim)))
        if (-not $shimPath.StartsWith($reverseRoot+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'owner shim escapes its root' }
        if (-not (Test-Path -LiteralPath $shimPath -PathType Leaf)) { throw ('selected owner shim is missing: ' + [string]$shim) }
      }
    }
    # The owner doctor takes ~2.5 min (measured 145 s, 8.58.0). Re-run it only when
    # its install state or installer changed since its last PASS; a PASS is kept
    # for 7 days at most.
    $reverseKeySrc = @((Join-Path $reverseRoot 'Install-Modkit.ps1'), $reverseStateFile) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } |
      ForEach-Object { (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash }
    $reverseKey = ($reverseKeySrc -join '|')
    $reverseCache = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\state\reverse-doctor-pass.json'
    $reverseCached = $false
    if ($reverseKey -and (Test-Path -LiteralPath $reverseCache -PathType Leaf)) {
      try {
        $rc = [IO.File]::ReadAllText($reverseCache) | ConvertFrom-Json
        $reverseCached = ($rc.key -eq $reverseKey) -and (((Get-Date).ToUniversalTime() - [datetime]$rc.at).TotalDays -lt 7)
      } catch { $reverseCached = $false }
    }
    if (-not $reverseCached) {
      $savedModulePath=$env:PSModulePath; $env:PSModulePath=$winPs51ModulePath
      try { $reverseDoctor=& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $reverseRoot 'Install-Modkit.ps1') -Doctor -InstallRoot $reverseRoot 2>&1 | Out-String }
      finally { $env:PSModulePath=$savedModulePath }
      if ($LASTEXITCODE -ne 0) { throw ('owner doctor failed: ' + $reverseDoctor.Trim()) }
      if ($reverseKey) {
        try {
          New-Item -ItemType Directory -Force -Path (Split-Path $reverseCache -Parent) | Out-Null
          [IO.File]::WriteAllText($reverseCache, (@{ key = $reverseKey; at = (Get-Date).ToUniversalTime().ToString('o') } | ConvertTo-Json -Compress))
        } catch { }
      }
    }
    $reaVersion=[string]$reverseOwnerState.tools.rea.version
    $ghidraVersion=[string]$reverseOwnerState.tools.ghidra.version
    # REA 6.9.0 accepts Ghidra 12.x from 12.1 with the JDK that Ghidra declares (its own doctor says
    # so); only the older 6.8.0 refused 12.2.
    if ($reaVersion -eq '6.8.0' -and $ghidraVersion -match '12\.2') {
      $reverseHealth.compatibility='REA 6.8.0 is not compatible with Ghidra 12.2; use the isolated Ghidra 12.1 line + JDK 21 route.'
      Warn $reverseHealth.compatibility
    } else { $reverseHealth.compatibility='not-evaluated' }
    $reverseHealth.status='verified'
    $reverseHealth.version=$reverseVersion
    $reverseHealth.root=$reverseRoot
  } catch {
    $reverseHealth.error=$_.Exception.Message
    Err ('Reverse THIS! owner readiness failed: '+$_.Exception.Message)
  }
}

# A path can be exactly where the installer recorded it and still contain the
# wrong release. This happened when GitHub reused RTK's asset filename: an old
# cache archive was accepted by size alone and copied over the newer offline
# payload. Bind the executable that actually wins on PATH to CATALOG's version.
$rtkComponent = @($catalog.components | Where-Object { $_.id -eq 'rtk' }) | Select-Object -First 1
$rtkInstalled = $null
if ($state -and $state.components) {
  $rtkProperty = $state.components.PSObject.Properties['rtk']
  if ($rtkProperty) { $rtkInstalled = $rtkProperty.Value }
}
if ($rtkComponent -and $rtkInstalled) {
  $rtkCommand = Get-Command rtk -ErrorAction SilentlyContinue
  $rtkPath = $null
  if ($rtkCommand -and $rtkCommand.Source) { $rtkPath = $rtkCommand.Source }
  else {
    foreach ($cand in @([string]$rtkInstalled.exe, (Join-Path $env:USERPROFILE '.local\bin\rtk.exe'))) {
      if ($cand -and (Test-Path -LiteralPath $cand -PathType Leaf)) { $rtkPath = $cand; break }
    }
  }
  if (-not $rtkPath) {
    Err 'rtk is recorded as installed but does not resolve on PATH.'
  } else {
    if (-not $rtkCommand) { Warn "rtk is installed at $rtkPath but this process PATH does not list it yet; a new shell resolves it." }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
      $rtkVersionText = (& $rtkPath --version 2>&1 | Out-String).Trim()
      $rtkVersionExit = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prevEap }
    $rtkVersionMatch = [regex]::Match($rtkVersionText, '(?im)^rtk\s+([0-9]+(?:\.[0-9]+){2,})\s*$')
    $rtkActual = if ($rtkVersionMatch.Success) { $rtkVersionMatch.Groups[1].Value } else { $null }
    $rtkRuntime = [ordered]@{ path = $rtkPath; version = $rtkActual; expected = [string]$rtkComponent.version }
    if ($rtkVersionExit -ne 0 -or -not $rtkActual) {
      Err "rtk failed its active --version check: $rtkVersionText"
    } elseif ($rtkActual -ne [string]$rtkComponent.version) {
      Err "active rtk version is $rtkActual, expected $($rtkComponent.version): $rtkPath"
    } else {
      Write-UabsOk "RTK active version $rtkActual matches CATALOG: $rtkPath"
    }
  }
}
$grokHookIssues = @()
$umRecorded = if ($state -and $state.components) { $state.components.PSObject.Properties['universal-modder'] } else { $null }
if ($umRecorded) {
  $umState = $umRecorded.Value
  $umCommand = Get-Command um -ErrorAction SilentlyContinue
  $umCatalog = @($catalog.components | Where-Object { $_.id -eq 'universal-modder' }) | Select-Object -First 1
  # A PATH edit reaches new processes only. Probe the recorded exe before
  # calling a working install missing, or a fresh install reads as broken
  # until the app is restarted.
  $umPath = $null
  if ($umCommand) { $umPath = [string]$umCommand.Source }
  elseif ($umState.exe -and (Test-Path -LiteralPath ([string]$umState.exe) -PathType Leaf)) { $umPath = [string]$umState.exe }
  if (-not $umPath) { Err 'Universal Modder is recorded as installed but um does not resolve on PATH.' }
  else {
    if (-not $umCommand) { Warn "um is installed at $umPath but this process PATH does not list it yet; a new shell resolves it." }
    $umVersion = (& $umPath --version | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $umVersion -ne ('universal-modder ' + $umCatalog.version)) { Err "Universal Modder active version mismatch: $umVersion" }
    else { Write-UabsOk "Universal Modder active version $($umCatalog.version) matches CATALOG." }
  }
}
# Bash does not inherit the Windows user PATH. The installer writes a generated
# snippet plus BASH_ENV so `bash -c` (the mode tool calls use) resolves the same
# bare names cmd/PowerShell do. Without it an agent concludes the forge shims are
# broken and falls back to `cmd //c`.
$bashToolScript = Join-Path $PSScriptRoot 'Set-BashToolPath.ps1'
if (Test-Path -LiteralPath $bashToolScript -PathType Leaf) {
  try {
    $bashToolResult = (& $bashToolScript -CheckOnly 2>&1 | Out-String).Trim()
    if ($bashToolResult -match '(?m)^\s*BASH TOOL PATH: OK') { Write-UabsOk ('Bash resolves user PATH tools: ' + ($bashToolResult -replace '(?m)^\s*BASH TOOL PATH: OK\s*', '')) }
    else { Warn ('Bash cannot resolve the user PATH: ' + $bashToolResult + ' Re-run START-HERE.bat.') }
  } catch { Warn ('Bash tool path unverified: ' + $_.Exception.Message) }
}
if ($Providers -contains 'Grok') {
  $grokExe = Resolve-Exe 'Grok'
  if ($grokExe) {
    try {
      $inspectionRaw = & $grokExe inspect --json
      if ($LASTEXITCODE -ne 0) { throw 'grok inspect failed' }
      $grokHookIssues = @(Get-UabsGrokHookIssues -Inspection ($inspectionRaw | ConvertFrom-Json))
      foreach ($issue in $grokHookIssues) { Err $issue }
      if (-not $grokHookIssues.Count) { Write-UabsOk 'Grok hook discovery: no inherited bundle duplicates or native PowerShell parse errors.' }
    } catch { Warn ('Grok hook discovery unverified: ' + $_.Exception.Message) }
  }
}
if(-not $SkipSkills){
  foreach($provider in $Providers){
    $exe=Resolve-Exe $provider
    if(-not $exe){
      # A provider the installer never bootstrapped is not a failure of this
      # install. The recorded provider list is authoritative; a provider that
      # IS recorded but has no executable is still an error.
      if ($state -and $state.providers -and (@($state.providers) -notcontains $provider)) {
        Write-UabsInfo "$provider is not part of the recorded install; skipped."
        continue
      }
      Err "$provider executable missing after provider bootstrap.";continue
    }
    # Hermes 0.21's --version performs an upstream git fetch. A local doctor
    # must not become a network health check (or wait minutes when GitHub is
    # slow), so use its local argparse help path as the executable probe.
    # Provider launchers can emit harmless warnings on stderr (Codex does when
    # CODEX_HOME is under TEMP). Under Stop that becomes a terminating
    # NativeCommandError before the exit code can be checked.
    $prevEap=$ErrorActionPreference; $ErrorActionPreference='Continue'
    if ($provider -in @('Antigravity','GrokBot')) {
      # Antigravity.exe and Grok Bot.exe are Electron GUI apps; invoking one with
      # --version launches the app window instead of printing a CLI version string.
      $versionExit = 0
    } elseif ($provider -eq 'Hermes') {
      $startupProbe = @(& $exe --help 2>&1)
      $versionExit = $LASTEXITCODE
    } else {
      & $exe --version 2>&1 | Out-Null
      $versionExit = $LASTEXITCODE
    }
    $ErrorActionPreference=$prevEap
    Restore-UabsConsoleTitle  # a provider's version probe can rename the window (Kimi does)
    if($versionExit -ne 0){Err "$provider executable failed its local startup probe."}
    if ($provider -eq 'Hermes' -and ($startupProbe -join "`n") -match 'Error processing line[^\r\n]*uabs_hermes_openrouter_catalog\.pth') {
      Err 'Hermes starts with a failing bundle-owned catalog hook; rerun the starter installer to refresh the hook and its .pth, or repair its site-packages (a stale editable workspace can poison the import).'
    }

    # PowerShell variable names are case-insensitive; $HOME is a read-only
    # automatic variable on Windows PowerShell 5.1. Never use $home as a local.
    $providerHome=Get-UabsProviderHome -Provider $provider -Catalog $catalog
    if (-not $providerHome) { Err "$provider provider home could not be resolved."; continue }
    $destSkills=Get-UabsProviderSkillsDir -Provider $provider -Catalog $catalog
    $sourceSkills=Join-Path $PackRoot '_CANONICAL-SKILLS'
    if(-not(Test-Path -LiteralPath $sourceSkills -PathType Container)){
      Err "$provider bundled skill source is missing: $sourceSkills"
      continue
    }

    # Native-plugin installs intentionally remove exact duplicate skill copies
    # from a provider's ~/skills tree. A missing copy is accounted for only by a
    # plugin the installer recorded as natively installed, and only for a skill
    # that plugin provides (its bundled tree, plus the recorded owned/deduped
    # lists). "Deduped by this run" alone failed every re-run whose copies an
    # earlier run had already removed. Unexplained omissions stay fatal.
    $nativeDeduped=New-Object System.Collections.Generic.HashSet[string] ([StringComparer]::OrdinalIgnoreCase)
    if($state -and $state.native_plugins){
      $providerState=$state.native_plugins.PSObject.Properties[$provider]
      if($providerState -and $providerState.Value.plugins){
        foreach($pluginProp in $providerState.Value.plugins.PSObject.Properties){
          $pluginState=$pluginProp.Value
          if($pluginState.native -eq $true){
            $ownedNames=@($pluginState.owned)+@($pluginState.deduped)+@(Get-UabsPluginOwnedSkillNames -PluginRoot (Join-Path $PackRoot ('BUNDLED-TOOLS\plugins\'+$pluginProp.Name)))
            foreach($name in $ownedNames){
              if($name){[void]$nativeDeduped.Add([string]$name)}
            }
          }
        }
      }
    }

    # Codex additionally owns skills under <CodexHome>\skills\.system. Discover
    # the live set instead of trusting old install state: if Codex removes a
    # built-in later, the matching pack copy is installed again on the next run.
    $builtinDeduped=New-Object System.Collections.Generic.HashSet[string] ([StringComparer]::OrdinalIgnoreCase)
    if($provider -eq 'Codex'){
      foreach($name in @(Get-UabsCodexBuiltinSkillNames -CodexHome $providerHome)){
        if($name){[void]$builtinDeduped.Add([string]$name)}
      }
    }

    $expectedSkills=@(Get-ChildItem -LiteralPath $sourceSkills -Directory -ErrorAction Stop | Where-Object {
      Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') -PathType Leaf
    })
    if($expectedSkills.Count -eq 0){Err "$provider bundled skill source contains zero skills.";continue}

    $preserved=@(Get-UabsPreservedSkillNames -Provider $provider -SkillsDir $destSkills)
    $skyrimPackSkills=New-Object System.Collections.Generic.HashSet[string]([StringComparer]::OrdinalIgnoreCase)
    # The installed Forge's PACK.json when present, else the fallback list (Get-UabsPackCatalog decides).
    try{
      $packsDoc=Get-UabsPackCatalog -PackRoot $PackRoot
      if($packsDoc){foreach($sk in @($packsDoc.packs.skyrim.skills)){if($sk){[void]$skyrimPackSkills.Add([string]$sk)}}}
    }catch{}
    $ledgerDigests=@{}
    $ledgerPath=Join-Path (Get-UabsStateRoot) ('managed-skills\' + $provider.ToLowerInvariant() + '.json')
    if(Test-Path -LiteralPath $ledgerPath -PathType Leaf){
      try{
        $ledgerDoc=[IO.File]::ReadAllText($ledgerPath) | ConvertFrom-Json
        foreach($item in @($ledgerDoc.skills)){
          if($item.name -and $item.digest){$ledgerDigests[[string]$item.name]=[string]$item.digest}
        }
      }catch{}
    }
    $localOwned=0
    $verified=0
    $nativeOwned=0
    $builtinOwned=0
    $usedFastVerify=$false
    $syncVerifyPy=Join-Path $PackRoot 'TOOLS\sync_skills.py'
    $verifyPython=$null
    if (Test-Path -LiteralPath $syncVerifyPy -PathType Leaf) {
      try { $verifyPython=Get-UabsPythonExecutable } catch { $verifyPython=$null }
    }
    if ($verifyPython) {
      $natB64=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject @($nativeDeduped) -Compress)))
      $bltB64=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject @($builtinDeduped) -Compress)))
      $skyB64=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject @($skyrimPackSkills) -Compress)))
      $vArgs=@($syncVerifyPy,'verify-doctor','--source',$sourceSkills,'--dest',$destSkills,'--provider',$provider,'--state-root',(Get-UabsStateRoot),'--native-b64',$natB64,'--builtin-b64',$bltB64,'--skyrim-b64',$skyB64)
      if ($script:ponyOff) { $vArgs += '--pony-off' }
      $prevV=$ErrorActionPreference; $ErrorActionPreference='Continue'
      try { $vOut=@(& $verifyPython @vArgs 2>&1); $vCode=$LASTEXITCODE } finally { $ErrorActionPreference=$prevV }
      $vJsonLine=@($vOut | Where-Object { ([string]$_).TrimStart().StartsWith('{') } | Select-Object -Last 1)
      if ($vCode -eq 0 -and $vJsonLine.Count) {
        try {
          $vObj=([string]$vJsonLine[0]) | ConvertFrom-Json
          $verified=[int]$vObj.verified
          $nativeOwned=[int]$vObj.native_owned
          $builtinOwned=[int]$vObj.builtin_owned
          $localOwned=[int]$vObj.local_owned
          foreach ($verr in @($vObj.errors)) { if ($verr) { Err ([string]$verr) } }
          $usedFastVerify=$true
        } catch { $usedFastVerify=$false }
      }
    }
    if (-not $usedFastVerify) {
      foreach($skillDir in $expectedSkills){
        $skill=$skillDir.Name
        # Ponytail is installed-but-parked when its mode is off; a missing copy is the
        # intended state, not a missing skill.
        if($script:ponyOff -and $skill -like 'ponytail*'){continue}
        if($preserved -contains $skill){$localOwned++;continue}
        $src=Join-Path $skillDir.FullName 'SKILL.md'
        $dst=Join-Path $destSkills ("$skill\SKILL.md")
        if(Test-Path -LiteralPath $dst -PathType Leaf){
          $srcHash=(Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash
          $dstHash=(Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash
          if($srcHash -ne $dstHash){
            $dstSkillDir=Join-Path $destSkills $skill
            if($skyrimPackSkills.Contains($skill) -and $ledgerDigests.ContainsKey($skill) -and ((Get-UabsTreeDigest -Path $dstSkillDir) -ceq $ledgerDigests[$skill])){
              $verified++
              continue
            }
            Err "$provider bundled skill is stale/modified: $skill";continue
          }
          $verified++
          continue
        }
        if($nativeDeduped.Contains($skill)){
          $nativeOwned++
          continue
        }
        if($builtinDeduped.Contains($skill)){
          $builtinOwned++
          continue
        }
        Err "$provider missing bundled skill with no native-plugin ownership record: $skill"
      }
    }
    $ownedNote=''
    if($builtinOwned){ $ownedNote=", $builtinOwned owned by Codex itself" }
    if($localOwned){ $ownedNote+=", $localOwned verified local override(s)" }
    Write-UabsOk ("$provider bundled skills accounted: $verified exact file(s), $nativeOwned native-plugin-owned$ownedNote, $($expectedSkills.Count) expected.")

    # Codex renders its skills index into a budget (skills.max_context_tokens) and
    # splits it across every entry. Each entry costs its name plus its file path
    # BEFORE it describes anything, so with many entries the descriptions shrink.
    #
    # Measured at the default budget with `codex debug prompt-input` against
    # throwaway CODEX_HOMEs, one variable changed per run:
    #
    #   entries   median visible description
    #   151       80 chars
    #   166       68
    #   181       56
    #   196       40
    #   223       32
    #   255       16
    #
    # Shortening descriptions does NOT help: the allowance follows entry COUNT.
    # Since 0.176 the default also omits every description
    # (features.omit_skill_descriptions); codex_config_defaults.py turns that off.
    #
    # DO NOT re-derive the index by walking plugins\cache. Codex indexes only
    # the plugins ENABLED in config.toml, and the cache also holds marketplaces
    # that were never enabled, backup copies of upgraded plugins, and payload
    # directories meant for other tools (ponytail ships an .openclaw\skills).
    # Counting the whole cache reported 319 entries on this machine when Codex
    # was actually indexing 197 -- a warning that told the user their
    # descriptions had collapsed to 16 chars while they were really at 42.
    #
    # So ask Codex. `codex debug prompt-input` emits the exact block the model
    # receives; the entry count and the visible description width are then
    # measured rather than estimated.
    if($provider -eq 'Codex'){
      $indexCount=0; $packCount=0; $medianWidth=0; $dupes=@(); $measured=$false
      $codexExe=Resolve-Exe 'Codex'
      if($codexExe){
        $prompt=''
        try{
          $prevEap=$ErrorActionPreference; $ErrorActionPreference='Continue'
          $bgPrompt = Receive-UabsDoctorProbe 'codex-prompt-input' $codexExe
          if ($bgPrompt) { $prompt = ((@($bgPrompt.StdoutLines) + @($bgPrompt.StderrLines)) -join "`r`n") + "`r`n" }
          else { try{ $prompt=(& $codexExe 'debug' 'prompt-input' 2>&1 | Out-String) } finally { $ErrorActionPreference=$prevEap } }
          $ErrorActionPreference=$prevEap
        }catch{ $prompt='' }
        # The block is JSON-encoded inside the developer message, so its line
        # breaks are the two characters \n rather than real newlines.
        $block=''
        $m=[regex]::Match($prompt,'### Available skills(?<body>.*?)</skills_instructions>',[Text.RegularExpressions.RegexOptions]::Singleline)
        if($m.Success){ $block=$m.Groups['body'].Value }
        if($block){
          $rootMap=@{}
          foreach($rm in [regex]::Matches($prompt,'- `(?<r>r\d+)` = `(?<p>[^`]+)`')){
            $rootMap[$rm.Groups['r'].Value]=$rm.Groups['p'].Value
          }
          $packRootIds=@($rootMap.Keys | Where-Object {
            $rootMap[$_].Replace('/','\').TrimEnd('\') -ieq $destSkills.TrimEnd('\')
          })
          $widths=New-Object System.Collections.Generic.List[int]
          $packNames=New-Object System.Collections.Generic.HashSet[string] ([StringComparer]::OrdinalIgnoreCase)
          $entries=@()
          # The name pattern must exclude spaces and parens. A loose one lets
          # the optional `plugin:` half swallow "imagegen: Generate ... (file",
          # after which the description runs on into the NEXT entry -- measured
          # 113 entries of 97 chars where the truth was 197 of 42. The (?!\\n)
          # guard makes spanning structurally impossible even if a future name
          # character sneaks past the class.
          foreach($em in [regex]::Matches($block,'\\n- (?<name>[A-Za-z0-9][A-Za-z0-9._-]*(?::[A-Za-z0-9][A-Za-z0-9._-]*)?): (?:(?<desc>(?:(?!\\n).)*?) )?\(file: (?<root>r\d+)/')){
            $entries += ,@($em.Groups['name'].Value, $em.Groups['desc'].Value, $em.Groups['root'].Value)
          }
          if($entries.Count){
            $measured=$true
            $indexCount=$entries.Count
            foreach($e in $entries){
              [void]$widths.Add($e[1].Length)
              if($packRootIds -contains $e[2]){ $packCount++; [void]$packNames.Add($e[0]) }
            }
            foreach($e in $entries){
              if($packRootIds -contains $e[2]){ continue }
              $leaf=$e[0].Substring($e[0].LastIndexOf(':')+1)
              if($packNames.Contains($leaf)){ $dupes+=$e[0] }
            }
            $sorted=@($widths | Sort-Object)
            $medianWidth=$sorted[[int][math]::Floor($sorted.Count/2)]
          }
        }
      }
      if(-not $measured){
        # Fallback only: Codex could not be asked. Count the pack tree plus the
        # system root plus the cached payload of the plugins config.toml
        # actually enables, and say plainly that the width is an estimate.
        $roots=@($destSkills,(Join-Path $destSkills '.system'))
        $cacheRoot=Join-Path $providerHome 'plugins\cache'
        foreach($id in @(Get-UabsCodexEnabledPluginIds -CodexHome $providerHome)){
          $parts=$id.Split('@'); if($parts.Count -ne 2){continue}
          $pluginDir=Join-Path $cacheRoot ($parts[1]+'\'+$parts[0])
          if(-not(Test-Path -LiteralPath $pluginDir -PathType Container)){continue}
          foreach($ver in @(Get-ChildItem -LiteralPath $pluginDir -Directory -EA SilentlyContinue)){
            $sk=Join-Path $ver.FullName 'skills'
            if(Test-Path -LiteralPath $sk -PathType Container){$roots+=$sk}
          }
        }
        foreach($root in $roots){
          if(-not(Test-Path -LiteralPath $root -PathType Container)){continue}
          foreach($d in @(Get-ChildItem -LiteralPath $root -Directory -EA SilentlyContinue)){
            $file=Join-Path $d.FullName 'SKILL.md'
            if(-not(Test-Path -LiteralPath $file -PathType Leaf)){continue}
            $head=''
            try{ $head=([IO.File]::ReadAllText($file)) }catch{ continue }
            if(-not [regex]::IsMatch($head,'(?ms)^description:[ \t]*(?<d>.*?)(?=^[A-Za-z_-]+:|^---)')){continue}
            $indexCount++
            if($root -eq $destSkills){$packCount++}
          }
        }
        $curve=@(
          @{ n=151; d=80 }, @{ n=166; d=68 }, @{ n=181; d=56 },
          @{ n=196; d=40 }, @{ n=223; d=32 }, @{ n=255; d=16 }
        )
        $near=$curve[0]
        foreach($p in $curve){ if([math]::Abs($p.n-$indexCount) -lt [math]::Abs($near.n-$indexCount)){$near=$p} }
        $medianWidth=$near.d
      }
      $foreign=$indexCount-$packCount
      $how='measured'
      if(-not $measured){ $how='estimated from the nearest measured point (codex CLI could not be asked)' }
      $detail="Codex skills index: $indexCount entries ($packCount from this pack, $foreign from Codex itself and enabled plugins); $medianWidth visible description chars, $how."
      $skillsHdrMatch = [regex]::Match($prompt,'<skills_instructions>(?<h>.*?)### Available skills',[Text.RegularExpressions.RegexOptions]::Singleline)
      $skillsHeader = if ($skillsHdrMatch.Success) { $skillsHdrMatch.Groups['h'].Value } else { '' }
      $codexNameOnlyFormat = ($measured -and $medianWidth -eq 0 -and $skillsHeader -match 'Each entry includes a name and a short path' -and $skillsHeader -notmatch 'Each entry includes a name, description, and')
      $script:codexSkillIndex=[ordered]@{entries=$indexCount;from_pack=$packCount;from_elsewhere=$foreign;visible_description_chars=$medianWidth;measured=$measured;name_only_format=$codexNameOnlyFormat;duplicates=@($dupes)}

      if($dupes.Count){
        $shown=[string]::Join(', ',@($dupes|Select-Object -First 6))
        if($dupes.Count -gt 6){ $shown=$shown+' ...' }
        Warn "Codex indexes $($dupes.Count) skill(s) twice -- this pack copied them and an enabled plugin, or Codex's own .system set, also serves its own: $shown"
        Warn "  Each duplicate costs an index entry and narrows every other description. Re-run the installer; it dedupes copies a native plugin OR Codex itself owns."
        Warn "  If duplicates survive that, Codex's plugin inventory is unreadable. Repair it with: codex plugin marketplace upgrade <name>"
      }
      # Only two things here are actionable, and only those two warn: the
      # duplicates above (the pack's own fault, fixed by the installer) and a
      # collapsed width, of which Codex's name-only default is the extreme case.
      if($codexNameOnlyFormat){
        Warn "Codex lists its $indexCount skills by name only, so no 'Use when ...' text reaches the model. Run: python TOOLS\codex_config_defaults.py --fix  (or set omit_skill_descriptions = false under [features] in config.toml)"
      } elseif($medianWidth -lt 32){
        Warn $detail
        Warn "  At this width descriptions read like 'Use when buildin' and Codex routes on skill NAMES alone."
        Warn "  Shortening descriptions does NOT help -- the allowance follows entry COUNT. What does:"
        Warn "    - run the installer; TOOLS\Clean-StaleState.ps1 removes retired and absorbed skills automatically"
        Warn "    - remove Codex plugins you do not use; each contributes its whole skill set"
        Warn "  Reproduce with: codex debug prompt-input"
      } else {
        Write-UabsOk $detail
        if($medianWidth -lt 56){
          Write-Host '     Descriptions are short but still carry their leading clause. Each enabled Codex plugin adds its whole skill set; removing one you do not use is the only lever that costs no skill.' -ForegroundColor DarkGray
          Write-Host '     Reproduce with: codex debug prompt-input' -ForegroundColor DarkGray
        }
      }
    }
  }
}
# Verify optional skills through their owner rather than treating them as general copies.
if (-not $SkipForge -and -not $SkipSkills -and $state -and (@($state.content_packs) -contains 'skyrim')) {
  $ownerRoot=[Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT','User')
  if (-not $ownerRoot) { $ownerRoot=$env:SKYRIM_FORGE_ROOT }
  $owner=if($ownerRoot){Join-Path $ownerRoot 'Install-Skyrim-Pack.ps1'}else{$null}
  if (-not $owner -or -not (Test-Path -LiteralPath $owner)) { Err 'Forge-owned skill checker missing.' }
  else { foreach ($provider in @($Providers | Where-Object { $_ -ne 'GrokBot' })) {
    $bgCheck = Receive-UabsDoctorProbe ('forge-check:' + $provider) $owner
    if ($bgCheck) {
      # The same lines the inline run printed: stdout through the host, stderr to stderr.
      @($bgCheck.StdoutLines) | Out-Host
      foreach ($bgErrLine in @($bgCheck.StderrLines)) { [Console]::Error.WriteLine($bgErrLine) }
      $forgeCheckExit = $bgCheck.ExitCode
    } else {
      $savedModulePath=$env:PSModulePath; $env:PSModulePath=$winPs51ModulePath
      try { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $owner -Provider $provider -Check | Out-Host
        $forgeCheckExit = $LASTEXITCODE }
      finally { $env:PSModulePath=$savedModulePath }
    }
    if ($forgeCheckExit -ne 0) { Err "$provider Forge-owned skill check failed." }
  } }
}
if(-not $SkipForge -and $state -and (@($state.content_packs) -contains 'skyrim')){
  $forge=[Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT','User'); if(-not $forge){$forge=$env:SKYRIM_FORGE_ROOT}
  if(-not $forge -or -not(Test-Path -LiteralPath $forge -PathType Container)){Err 'SKYRIM_FORGE_ROOT missing after bundled Forge install.'}
  else{
    $py=Join-Path $forge '.venv\Scripts\python.exe'
    if(-not(Test-Path -LiteralPath $py -PathType Leaf)){Err 'Forge venv Python missing.'}
    else{
      # Forge has an independent owner and no bundle-handshake command.
      # Prove the installed copy
      # is runnable and read-only ready with the same health contract used by
      # Install-SkyrimForge.ps1.
      $prevEap=$ErrorActionPreference; $ErrorActionPreference='Continue'
      $forgeDoctorRaw = (& $py -m skyrim_forge doctor 2>&1 | Out-String)
      $ErrorActionPreference=$prevEap
      $forgeDoctorExit = $LASTEXITCODE
      if($forgeDoctorExit -ne 0){
        Err "Forge doctor failed with exit code $forgeDoctorExit. $($forgeDoctorRaw.Trim())"
      } else {
        try {
          $forgeDoctor = $forgeDoctorRaw | ConvertFrom-Json
          if($forgeDoctor.result -ne 'PASS'){Err "Forge doctor result=$($forgeDoctor.result), expected PASS."}
          if(-not $forgeDoctor.read_only_ready){Err 'Forge doctor reports read_only_ready=false.'}
        } catch {
          Err ('Forge doctor output is unreadable JSON: '+$_.Exception.Message)
        }
      }
    }
  }
}
# ---------------------------------------------------------------------------
# Capability states. "Installed" is the least informative thing the doctor can
# say about an MCP server, and until 7.9.9 it was the only thing it said.
# Registered-but-useless and installed-but-deliberately-unregistered look
# identical from the outside; they are opposite situations.
$capabilityStates = @()
$mcpPathIssues = @()
$capRecordDir = Join-Path $PackRoot 'BUNDLED-TOOLS\capability-records'
try { $capCatalog = Get-UabsCatalog } catch { $capCatalog = $null }
try { $mcpTargets = Get-UabsMcpTargets } catch { $mcpTargets = @{} }
$projectScopedMcp = @{}
$profileStatePath = Join-Path (Split-Path -Parent $statePath) 'mcp-profiles.json'
if (Test-Path -LiteralPath $profileStatePath -PathType Leaf) {
  try {
    $profileState = [IO.File]::ReadAllText($profileStatePath) | ConvertFrom-Json
    foreach ($profileProp in $profileState.profiles.PSObject.Properties) {
      $profileId = [string]$profileProp.Name
      foreach ($projectProp in $profileProp.Value.projects.PSObject.Properties) {
        $record = $projectProp.Value
        foreach ($serverId in @($record.servers | Where-Object { $_ })) {
          $serverId = [string]$serverId
          if (-not $projectScopedMcp.ContainsKey($serverId)) { $projectScopedMcp[$serverId] = @() }
          foreach ($provider in @($record.providers | Where-Object { $_ })) {
            $projectScopedMcp[$serverId] += ('{0}/{1}' -f $provider, $profileId)
          }
        }
      }
    }
  } catch { }
}
$hermesHomeRoot = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
# Configuration presence is not launchability. Use the same scoped entry reader
# as parking, including named Hermes profiles and known project registrations.
try {
  . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
  $launchEntries = @(Get-UabsGlobalMcpEntries -Providers $Providers)
  $projectPaths = @($PackRoot)
  if ($profileState -and $profileState.profiles) {
    foreach ($pp in $profileState.profiles.PSObject.Properties) {
      if ($pp.Value.projects) { $projectPaths += @($pp.Value.projects.PSObject.Properties.Name) }
    }
  }
  foreach ($projectPath in @($projectPaths | Sort-Object -Unique)) {
    $launchEntries += @(Get-UabsGlobalMcpEntries -Providers $Providers -ProjectPath $projectPath)
  }
  if ($Providers -contains 'Hermes') {
    foreach ($cfg in @(Get-ChildItem -Path (Join-Path $hermesHomeRoot 'profiles\*\config.yaml') -File -ErrorAction SilentlyContinue)) {
      $launchEntries += @(Get-UabsHermesDefaultEntries -ConfigPath $cfg.FullName -Provider ('Hermes/' + $cfg.Directory.Name))
    }
  }
  $mcpPathIssues = @(Get-UabsDeadMcpLaunchPaths -Entries $launchEntries | Sort-Object provider,server,config,missing_path -Unique)
  foreach ($issue in $mcpPathIssues) {
    Err ('{0}/{1}: configured MCP launch path is missing: {2}. Run TOOLS\Repair-McpPaths.ps1 to inspect a repair.' -f $issue.provider, $issue.server, $issue.missing_path)
  }
  if (-not $mcpPathIssues.Count) { Write-UabsOk 'configured MCP absolute launch paths exist (connection not tested)' }
} catch { Warn ('MCP launch-path check unavailable: ' + $_.Exception.Message) }
$brokenNpxCaches = @()
try {
  $npxCacheDir = $env:UABS_NPX_CACHE_DIR
  if (-not $npxCacheDir) { $npxCacheDir = Join-Path $env:LOCALAPPDATA 'npm-cache\_npx' }
  if ($npxCacheDir -and (Test-Path -LiteralPath $npxCacheDir -PathType Container)) {
    foreach ($entry in @(Get-ChildItem -LiteralPath $npxCacheDir -Directory -Force -ErrorAction SilentlyContinue)) {
      if ($entry.Name -notmatch '^[0-9a-fA-F]{16}$') { continue }
      $pkgJson = Join-Path $entry.FullName 'package.json'
      $reason = $null
      if (-not (Test-Path -LiteralPath $pkgJson -PathType Leaf)) { $reason = 'missing package.json' }
      else {
        try { [void]([IO.File]::ReadAllText($pkgJson) | ConvertFrom-Json -ErrorAction Stop) }
        catch { $reason = 'invalid package.json' }
      }
      if ($reason) {
        $brokenNpxCaches += [ordered]@{ path = $entry.FullName; name = $entry.Name; reason = $reason }
        Err ("npx cache $($entry.Name) is corrupted ($reason): $($entry.FullName). Run TOOLS\Repair-McpPaths.ps1 -Apply to clear it.")
      }
    }
  }
} catch { Warn ('npx cache check unavailable: ' + $_.Exception.Message) }
if ($capCatalog) {
  foreach ($comp in @($capCatalog.components | Where-Object { $_.mcp })) {
    # $capState, not $state: $state holds the parsed install-state.json that
    # earlier checks read. Reusing the name worked only because this block runs
    # last, and PowerShell's case-insensitive variables leave no $State escape.
    $cid = [string]$comp.id
    # The MCP entry is not always named after the catalog component:
    # codebase-memory registers as codebase-memory-mcp, github-mcp-server as
    # github. Declared in the catalog, because a guessed alias reports a
    # capability absent on a machine that has it.
    $sid = if ($comp.server_id) { [string]$comp.server_id } else { $cid }
    $capState = [ordered]@{
      component = $cid
      key_env = [string]$comp.api_key_env
      # What the installer RECORDED, not a guess derived from registration.
      # This field used to be (registered -or credentialled), which is the
      # conflation this release exists to remove -- and for an mcp-npx
      # component nothing is installed at all until npx resolves it on first
      # launch, so a boolean here would be false either way.
      install_state = 'unknown'
      registered_for = @()
      scoped_for = @()
      keyless_tools = @()
      credentialled = $false
      schema_bytes = $null
      tools_total = $null
      not_registered_because = $null
    }

    # CREDENTIALLED: presence only. The doctor never reads a key's value.
    if ($comp.api_key_env) {
      $kv = [Environment]::GetEnvironmentVariable([string]$comp.api_key_env, 'User')
      if (-not $kv) { $kv = [Environment]::GetEnvironmentVariable([string]$comp.api_key_env, 'Process') }
      $capState.credentialled = [bool]$kv
    }

    # KEYLESS-CAPABLE + SCHEMA COST: from the generated record, never by hand.
    $rec = Join-Path $capRecordDir ($cid + '.json')
    if (Test-Path -LiteralPath $rec -PathType Leaf) {
      try {
        $r = [IO.File]::ReadAllText($rec) | ConvertFrom-Json
        # @($r.keyless) on a record with no keyless field is Count=1 holding
        # $null, which prints as "1 keyless" -- a confident false capability
        # count from a truncated or older-format record.
        $capState.keyless_tools = @($r.keyless_capable | Where-Object { $_ })
        if (-not $capState.keyless_tools.Count) {
          $capState.keyless_tools = @($r.keyless | Where-Object { $_ })
        }
        $capState.schema_bytes = $r.schema_bytes
        $capState.tools_total = $r.tools
      } catch { }
    }
    # Only explain a skip that actually happened. Without the registered_for
    # guard a machine carrying a pre-7.9.9 registration printed "registered:
    # Claude,Codex,Grok,Kimi" and "registered only with a key" three lines apart.

    # REGISTERED: which provider configs actually name it. Test-UabsServerDeclared
    # takes a resolved config target, not a provider name -- calling it with
    # -Provider throws, and a swallowed throw here reports "registered: none"
    # for a machine where everything is registered. Resolve the target first,
    # and let Hermes use its own YAML-shaped check.
    foreach ($prov in @('Claude','Codex','Grok','Kimi','Hermes','Antigravity','GrokBot')) {
      try {
        if ($prov -eq 'Hermes') {
          if (Test-UabsHermesServerDeclared -Id $sid) { $capState.registered_for += $prov }
          continue
        }
        $tgt = $mcpTargets[$prov]
        if (-not $tgt) { continue }
        if (Test-UabsServerDeclared -Path $tgt.Path -Style $tgt.Style -Section $tgt.Section -Id $sid) {
          $capState.registered_for += $prov
        }
      } catch { }
    }
    if ($projectScopedMcp.ContainsKey($sid)) {
      $capState.scoped_for += @($projectScopedMcp[$sid])
    }
    $hermesProfilesRoot = Join-Path $hermesHomeRoot 'profiles'
    if (Test-Path -LiteralPath $hermesProfilesRoot -PathType Container) {
      foreach ($profileDir in @(Get-ChildItem -LiteralPath $hermesProfilesRoot -Directory -ErrorAction SilentlyContinue)) {
        $profileCfg = Join-Path $profileDir.FullName 'config.yaml'
        if (-not (Test-Path -LiteralPath $profileCfg -PathType Leaf)) { continue }
        try {
          $yaml = [IO.File]::ReadAllText($profileCfg)
          $mcpBlock = [regex]::Match($yaml, '(?ms)^mcp_servers:\s*\r?\n(?<body>(?:^[ \t].*(?:\r?\n|$))*)')
          $serverLine = '(?m)^  ["'']?' + [regex]::Escape($sid) + '["'']?:\s*$'
          if ($mcpBlock.Success -and $mcpBlock.Groups['body'].Value -match $serverLine) {
            $capState.scoped_for += ('Hermes/' + $profileDir.Name)
          }
        } catch { }
      }
    }
    $capState.scoped_for = @($capState.scoped_for | Where-Object { $_ } | Select-Object -Unique)
    if ($state -and $state.components) {
      $rec = $state.components.PSObject.Properties[$cid]
      if ($rec -and $rec.Value.status) { $capState.install_state = [string]$rec.Value.status }
    }

    if ($comp.keyless_registration -eq 'skip' -and -not $capState.credentialled -and
        -not $capState.registered_for.Count) {
      $capState.not_registered_because = [string]$comp.keyless_skip_reason
    }

    if ($comp.security_hold) {
      $capState.not_registered_because = 'SECURITY HOLD: ' + [string]$comp.security_hold
      if ($capState.registered_for.Count -or $capState.scoped_for.Count) {
        Err ("$cid is registered despite a security hold. Review/remove its owned registration; personal configurations were not deleted. " + $comp.security_hold)
      }
    }
    $capabilityStates += $capState
  }
}

if ($capabilityStates.Count) {
  # "registered" here means the MACHINE-WIDE config names it. Capability
  # profiles are project-scoped by design (7.9.6), so a profile enabled for one
  # project correctly shows as not registered machine-wide. Say so, rather than
  # let the column read as "this capability is absent".
  Write-Host '     registered = machine-wide; scoped = project or Hermes named profile' -ForegroundColor DarkGray
  foreach ($s in $capabilityStates) {
    $reg = if ($s.registered_for.Count) { ($s.registered_for -join ',') } else { 'none' }
    $scoped = if ($s.scoped_for.Count) { '; scoped: ' + ($s.scoped_for -join ',') } else { '' }
    $kl  = if ($s.keyless_tools.Count) { "$($s.keyless_tools.Count) keyless" } else { 'keyless unmeasured' }
    $cost = if ($s.schema_bytes) { "~$([math]::Round($s.schema_bytes/4)) schema tokens (bytes/4)" } else { 'cost unmeasured' }
    $cred = if ($s.credentialled) { 'key set' } else { 'no key' }
    Write-UabsOk ("{0,-16} registered: {1,-22} {2}, {3}, {4}{5}" -f $s.component, $reg, $kl, $cred, $cost, $scoped)
    if ($s.not_registered_because) {
      Write-Host ("     " + $s.not_registered_because) -ForegroundColor DarkGray
    }
    # Registered, no key, and only a sliver of it works keyless: the machine is
    # advertising a large schema for a fraction of the server. An
    # earlier -WithExtras run could have done this before 7.9.9 stopped it.
    # Tell, do not edit -- the same rule sequential-thinking got in 7.9.7. A
    # server someone chose does not vanish because a measurement went the other
    # way, but they should be able to see what it costs.
    if ($s.registered_for.Count -and -not $s.credentialled -and
        $s.keyless_tools.Count -and $s.schema_bytes -and $s.tools_total -and
        ($s.keyless_tools.Count * 4) -lt $s.tools_total) {
      $perTurn = [math]::Round($s.schema_bytes / 4)
      Write-Host ("     $($s.component) is registered on $($s.registered_for.Count) provider(s) with no key: ~$perTurn schema-token estimate for $($s.keyless_tools.Count) usable tools out of $($s.tools_total) advertised.") -ForegroundColor DarkGray
      Write-Host ("     Nothing here removed it. Keep it, set $($s.key_env) to unlock the rest, or drop the entry from those configs.") -ForegroundColor DarkGray
    }
  }
}

# ---- Task-specific MCP servers must not be machine-wide ----------------------
# A tool installer registers its server for every chat of a provider, so its tool
# list is loaded whether or not the task has anything to do with it. -Park moves
# the entry to the projects that need it; UABS_KEEP_GLOBAL_MCP=<id> keeps one on
# purpose. Only what the entry launches is matched, never a name alone.
try {
  . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
  $guarded = @($Providers | Where-Object { $_ -in @('Claude','Codex','Grok','Kimi','Hermes','Antigravity','GrokBot') })
  $leaks = @(Find-UabsGlobalScopeLeaks -PackRoot $PackRoot -Providers $guarded)
  foreach ($leak in @($leaks | Where-Object { $_.Entry.Style -eq 'yaml' })) {
    Warn ("Hermes: {0} ({1}) is in Hermes' default profile, so every default Hermes chat loads its tools. The next START-HERE.bat run parks it while Hermes is closed; the toolbox then starts it on demand." -f $leak.Id, $leak.Rule.title)
  }
  foreach ($leak in @($leaks | Where-Object { $_.Entry.Style -ne 'yaml' })) {
    Err ("{0}: {1} ({2}) is registered machine-wide, so every chat loads its tools. START-HERE.bat parks it (the toolbox then starts it on demand), or run TOOLS\Set-McpProfile.ps1 -Park; it comes back per project with -Auto -Path <project>." -f $leak.Provider, $leak.Id, $leak.Rule.title)
  }
  if (-not $leaks.Count) { Write-UabsOk 'no task-specific MCP server is registered machine-wide' }
  elseif (-not @($leaks | Where-Object { $_.Entry.Style -ne 'yaml' }).Count) { Write-UabsOk 'no editable provider config registers a task-specific MCP server machine-wide' }
} catch { Warn ('MCP scope check could not run: ' + $_.Exception.Message) }

# ---- Hermes-Vision-Forge + Backroom-Forge wiring -------------------------------
# Optional last-resort companions with their own installers: Hermes profiles
# must NOT force auxiliary.vision to local 127.0.0.1:8080 by default (local 9B
# hallucinates and hurts normal vision tool calls); Backroom must answer status.
# Absent forges are skipped silently.
try {
  $forgeRoots = @()
  $rootsFile = Join-Path $env:USERPROFILE '.uabs\profile\TOOL-ROOTS.txt'
  if (Test-Path -LiteralPath $rootsFile -PathType Leaf) { $forgeRoots += @(Get-Content -LiteralPath $rootsFile | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith('#') }) }
  if ($env:UABS_TOOL_ROOTS) { $forgeRoots += @($env:UABS_TOOL_ROOTS -split ';' | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
  $findForge = {
    param([string]$DirName, [string]$Marker)
    foreach ($r in @($forgeRoots | Select-Object -Unique)) {
      foreach ($cand in @((Join-Path $r $DirName), (Join-Path $r ('Ai tools\' + $DirName)))) {
        if (Test-Path -LiteralPath (Join-Path $cand $Marker) -PathType Leaf) { return $cand }
      }
    }
    return $null
  }
  $visionForge = & $findForge 'Hermes-Vision-Forge' 'hermes_vision.py'
  if ($visionForge) {
    $hermesHome = $null
    try { $hermesHome = (Get-UabsHermesPaths).Home } catch { }
    if (-not $hermesHome) { $hermesHome = Join-Path $env:LOCALAPPDATA 'hermes' }
    $homeRoot = $hermesHome
    if (Get-Command Get-UabsHermesHomeRoot -ErrorAction SilentlyContinue) { $homeRoot = Get-UabsHermesHomeRoot $hermesHome }
    $cfgFiles = @()
    $rootCfg = Join-Path $homeRoot 'config.yaml'
    if (Test-Path -LiteralPath $rootCfg -PathType Leaf) { $cfgFiles += @{ Name = 'default'; Path = $rootCfg } }
    $profilesDir = Join-Path $homeRoot 'profiles'
    if (Test-Path -LiteralPath $profilesDir -PathType Container) {
      foreach ($pd in @(Get-ChildItem -LiteralPath $profilesDir -Directory)) {
        $pc = Join-Path $pd.FullName 'config.yaml'
        if (Test-Path -LiteralPath $pc -PathType Leaf) { $cfgFiles += @{ Name = $pd.Name; Path = $pc } }
      }
    }
    $forcedLocal = @()
    foreach ($cf in $cfgFiles) {
      $text = [IO.File]::ReadAllText($cf.Path)
      $vm = [regex]::Match($text, '(?ms)^[ \t]*vision:[ \t]*\r?\n(?<b>(?:^[ \t]+.*\r?\n?)+)')
      $block = if ($vm.Success) { $vm.Groups['b'].Value } else { '' }
      if ($block -match 'hermes-vision-uncensored' -or $block -match '127\.0\.0\.1:8080|localhost:8080') {
        $forcedLocal += $cf.Name
      }
    }
    if ($forcedLocal.Count -and $env:UABS_KEEP_HERMES_LOCAL_VISION -ne '1') {
      Warn ('Hermes-Vision-Forge: auxiliary.vision is forced to local 127.0.0.1:8080 in: ' + ($forcedLocal -join ', ') + ' (hurts normal vision tool calls). Re-run START-HERE.bat or TOOLS\Migrate-HermesProfiles.ps1 -Apply to restore provider vision (opt out: UABS_KEEP_HERMES_LOCAL_VISION=1).')
    } else {
      Write-UabsOk 'Hermes-Vision-Forge: installed as last-resort fallback; Hermes profiles use native/provider vision (no forced local 127.0.0.1:8080 override)'
    }
    try {
      $models = Invoke-RestMethod -Uri 'http://127.0.0.1:8080/v1/models' -TimeoutSec 2 -ErrorAction Stop
      $ids = @($models.data | ForEach-Object { $_.id })
      if ($ids -contains 'hermes-vision-uncensored') { Write-UabsOk 'Hermes-Vision-Forge: local vision server is running on 127.0.0.1:8080 (stop with stop-vision when idle to free VRAM)' }
      else { Write-UabsOk ('Hermes-Vision-Forge: server on 8080 lists: ' + ($ids -join ', ')) }
    } catch {
      Write-UabsOk 'Hermes-Vision-Forge: local vision server idle (expected; starts on demand only after ~3 server-blocked frontier attempts)'
    }
  }
  if ($env:UABS_KEEP_EXTERNAL_VISION_SKILL -ne '1') {
    foreach ($p in @($Providers)) {
      try {
        $skDir = Get-UabsProviderSkillsDir -Provider $p -Catalog $catalog
        $hvMd = Join-Path $skDir 'hermes-vision\SKILL.md'
        if (Test-Path -LiteralPath $hvMd -PathType Leaf) {
          Warn "$p`: external hermes-vision skill present at $hvMd (bundle parks it; re-run START-HERE.bat, or set UABS_KEEP_EXTERNAL_VISION_SKILL=1 to keep it)"
        }
      } catch { }
    }
  }
  $backroomForge = & $findForge 'Backroom-Forge' 'backroom.py'
  if ($backroomForge) {
    $pythonExe = $null
    try { $pythonExe = Get-UabsPythonExecutable } catch { }
    if (-not $pythonExe) { $pythonExe = 'python' }
    $statusOut = @(& $pythonExe (Join-Path $backroomForge 'backroom.py') status 2>&1)
    $statusCode = $LASTEXITCODE
    if ($statusCode -eq 0) {
      $statusText = ($statusOut -join "`n")
      $verLine = @($statusOut | Where-Object { $_ -match '^version:\s*\S+' } | Select-Object -First 1)
      $ver = $null
      if ($verLine.Count -and $verLine[0] -match '^version:\s*(\S+)') { $ver = $Matches[1] }
      $presetOk = $statusText -match "'enabled':\s*True"
      if ($ver -and ([version]$ver -ge [version]'0.1.3') -and -not $presetOk) {
        Warn ('Backroom-Forge ' + $ver + ': status answered but the bundled specialist preset (every consult since 0.1.3) is not enabled - check presets/backroom-specialist.json (backroom-advisor.json before 0.2.2) beside backroom.py; python backroom.py status prints its preset error')
      } else {
        Write-UabsOk ('Backroom-Forge: status answered (' + (($statusOut | Select-Object -First 1) -join ' ').Trim() + ')')
      }
    }
    else { Warn 'Backroom-Forge: status command failed - run python backroom.py status in its folder for the detail' }
  }
} catch { Warn ('vision/backroom forge check could not run: ' + $_.Exception.Message) }

# ---- Registered machine-wide AND startable by the toolbox --------------------
# The toolbox starts profile servers (skyrim-forge, serena ...) on demand, so a
# machine-wide registration of the same server only adds its tool list to every
# chat. Warn, never change: the user parks it or keeps it on purpose.
$toolboxDuplicates = @()
try {
  . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
  $dupProviders = @($Providers | Where-Object { $_ -in @('Claude','Codex','Grok','Kimi','Antigravity','GrokBot') })
  foreach ($dup in @(Find-UabsToolboxDuplicates -PackRoot $PackRoot -Providers $dupProviders)) {
    Warn ("{0}: {1} is registered machine-wide and in the toolbox; its tool list is sent with every chat. Park it: TOOLS\Set-McpProfile.ps1 -Park -Server {1}. Keep it: UABS_KEEP_GLOBAL_MCP={1}" -f $dup.Provider, $dup.Id)
    $toolboxDuplicates += [ordered]@{ provider = $dup.Provider; id = $dup.Id; toolbox_id = $dup.ToolboxId; matched_by = $dup.MatchedBy; config = $dup.Entry.Path }
  }
  if (-not $toolboxDuplicates.Count) { Write-UabsOk 'no MCP server is registered machine-wide while the toolbox can start it' }
} catch { Warn ('toolbox duplicate check could not run: ' + $_.Exception.Message) }

# ---- npm launchers: the first one on PATH is the one that runs ----------------
# CodeBurn 0.9.23 in the user npm prefix shadowed the 0.9.27 this pack installed
# in another prefix, and nothing here looked at launchers. Judge what actually
# runs: read the package next to each launcher, in PATH order.
foreach ($npmComp in @($catalog.components | Where-Object { $_.npm_spec -and $_.install -eq 'npx-or-npm' -and $_.version })) {
  try {
    $npmPkg = Get-UabsNpxPackageBase -Arguments @([string]$npmComp.npm_spec)
    $launchers = @()
    foreach ($cmd in @(Get-Command ([string]$npmComp.id) -All -CommandType Application -ErrorAction SilentlyContinue | Where-Object { [IO.Path]::GetExtension($_.Source) -match '(?i)^\.(cmd|exe|bat)$' })) {
      $dir = Split-Path -Parent $cmd.Source
      $pkgJson = Join-Path $dir ('node_modules\' + $npmPkg + '\package.json')
      if (-not (Test-Path -LiteralPath $pkgJson -PathType Leaf)) { continue }
      if (@($launchers | Where-Object { $_.Dir -ieq $dir }).Count) { continue }
      $launchers += [pscustomobject]@{ Dir = $dir; Version = [string](([IO.File]::ReadAllText($pkgJson) | ConvertFrom-Json).version) }
    }
    if (-not $launchers.Count) { continue }
    $want = [string]$npmComp.version
    $first = $launchers[0]
    if ($first.Version -ne $want) {
      $older = $false
      try { $older = ([version]$first.Version) -lt ([version]$want) } catch { }
      $msg = "$($npmComp.id): the launcher that runs first on PATH ($($first.Dir)) is $($first.Version); this pack installs $want."
      # Only a copy this install put there is the bundle's to fix. An optional
      # tool the bundle never installed (REA 6.5.0 installed by hand, measured
      # 2026-10-20) failed every install with advice a re-run cannot carry out.
      $rec = if ($state -and $state.components) { $state.components.PSObject.Properties[[string]$npmComp.id] } else { $null }
      $owned = $rec -and [string]$rec.Value.status -eq 'npm-global'
      if ($older -and $owned) { Err ($msg + ' Re-run START-HERE.bat: it removes the older copy after taking a verified recovery copy.') }
      elseif ($older) { Warn ($msg + ' Left alone: this optional tool was not installed by the bundle.') }
      else { Warn ($msg + ' Left alone: it is not older.') }
    }
    foreach ($other in @($launchers | Select-Object -Skip 1 | Where-Object { $_.Version -ne $want })) {
      Warn "$($npmComp.id) $($other.Version) is also on PATH in $($other.Dir) (shadowed by the first launcher)."
    }
  } catch { Warn ("npm launcher check for $($npmComp.id) could not run: " + $_.Exception.Message) }
}

# ---- Hermes profile tool budgets -------------------------------------------
# Hermes filters MCP servers at the individual-TOOL level (tools.include /
# tools.exclude, enforced at registration). Codex has native filters too.
# It is also completely invisible: `hermes mcp test` reports what the SERVER
# advertises, not what Hermes registers. Report recorded subset schema estimates.
$hermesBudgets = @()
if ($Providers -contains 'Hermes' -and (Test-Path -LiteralPath (Join-Path $hermesHomeRoot 'config.yaml') -PathType Leaf)) {
  $budgetCatalog = @{}
  if ($capCatalog) {
    foreach ($comp in @($capCatalog.components | Where-Object { $_.mcp_tool_budget })) {
      $budgetCatalog[[string]$comp.id] = $comp.mcp_tool_budget
    }
  }
  $hermesBudgetProfiles = @('default')
  $hermesBudgetProfilesRoot = Join-Path $hermesHomeRoot 'profiles'
  if (Test-Path -LiteralPath $hermesBudgetProfilesRoot -PathType Container) {
    $hermesBudgetProfiles += @(Get-ChildItem -LiteralPath $hermesBudgetProfilesRoot -Directory -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -notlike '.*' } | Sort-Object Name | ForEach-Object { $_.Name })
  }
  foreach ($profileName in $hermesBudgetProfiles) {
    $profileCfg = if ($profileName -eq 'default') {
      Join-Path $hermesHomeRoot 'config.yaml'
    } else {
      Join-Path $hermesHomeRoot ('profiles\' + $profileName + '\config.yaml')
    }
    if (-not (Test-Path -LiteralPath $profileCfg -PathType Leaf)) { continue }
    $yaml = [IO.File]::ReadAllText($profileCfg)
    foreach ($sid in $budgetCatalog.Keys) {
      # Cheap YAML slice rather than a parser: take the server's block and look
      # for a tools: filter inside it. PS 5.1 has no YAML reader and adding one
      # to a doctor that must never fail on a malformed config is not worth it.
      $blockMatch = [regex]::Match($yaml, "(?ms)^  " + [regex]::Escape($sid) + ":\r?\n(.*?)(?=^  \S|^\S|\Z)")
      if (-not $blockMatch.Success) { continue }
      $block = $blockMatch.Groups[1].Value
      $budget = $budgetCatalog[$sid]
      $allTools = [int]$budget.all_tools
      $names = @([regex]::Matches($block, "(?m)^\s+-\s+(" + [regex]::Escape($sid) + "_\S+)\s*$") |
                 ForEach-Object { $_.Groups[1].Value })
      $mode = 'Full'
      if ($block -match '(?m)^\s+include:\s*$') { $mode = 'include' }
      elseif ($block -match '(?m)^\s+exclude:\s*$') { $mode = 'exclude' }

      # Match the live filter against the DECLARED sets and report that set's
      # recorded measurement. Never compute one from a per-tool average: the
      # sets exist precisely because schema size is wildly uneven (a handful of
      # houseCARL's tools carry a large share of its bytes), so an average is not
      # an approximation, it is a wrong answer with a confident format.
      $setName = $null; $tokens = $null; $activeTools = $null
      if ($mode -eq 'Full') {
        $setName = 'Full'; $tokens = [int]$budget.all_tokens_per_turn; $activeTools = $allTools
      } else {
        $sorted = @($names | Sort-Object)
        foreach ($candidate in $budget.sets.PSObject.Properties) {
          $set = $candidate.Value
          $declared = @(if ($mode -eq 'include') { $set.include } else { $set.exclude }) | Where-Object { $_ }
          if (-not $declared.Count) { continue }
          if ((@($declared | Sort-Object) -join '|') -eq ($sorted -join '|')) {
            $setName = $candidate.Name
            $tokens = [int]$set.tokens_per_turn
            $activeTools = [int]$set.tools
            break
          }
        }
        if (-not $setName) {
          # A hand-picked selection. Report the shape, refuse to price it.
          $setName = 'custom'
          $activeTools = if ($mode -eq 'include') { $names.Count } else { $allTools - $names.Count }
        }
      }
      $hermesBudgets += [ordered]@{
        profile = $profileName; server = $sid; filter = $mode; set = $setName
        tools_active = $activeTools; tools_total = $allTools
        approx_tokens_per_turn = $tokens
        full_tokens_per_turn = [int]$budget.all_tokens_per_turn
        measurement_basis = 'Legacy *_tokens_per_turn fields are schema bytes/4 estimates; loaded, cached and billed tokens are unmeasured.'
      }
    }
  }
}
if ($hermesBudgets.Count) {
  Write-Host ''
  Write-UabsStep 'Hermes profile tool budgets'
  foreach ($b in $hermesBudgets) {
    $cost = if ($null -ne $b.approx_tokens_per_turn) { "~$($b.approx_tokens_per_turn) schema tokens (bytes/4)" } else { 'cost unmeasured' }
    $line = "{0,-8} {1,-12} {2}/{3} tools  {4}" -f $b.profile, $b.server, $b.tools_active, $b.tools_total, $cost
    if ($b.set -eq 'Full') {
      Write-UabsWarn ($line + '  (no filter)')
      Write-Host ('     Every tool registered. Cheaper: TOOLS\Migrate-HermesProfiles.ps1 -SkyrimToolset ReadOnly -Apply') -ForegroundColor DarkGray
    } elseif ($b.set -eq 'custom') {
      Write-UabsOk ($line + '  (hand-picked selection)')
      Write-Host ('     This combination has not been measured, so no token figure is shown. Measure it: TOOLS\Measure-McpSchemaCost.ps1') -ForegroundColor DarkGray
    } else {
      Write-UabsOk ($line + ("  [{0}] full is ~{1}, saving ~{2}" -f $b.set, $b.full_tokens_per_turn, ($b.full_tokens_per_turn - $b.approx_tokens_per_turn)))
    }
  }
  Write-Host '     Figures estimate recorded per-set schemas, not a per-tool average or a bill. Loaded/cached/billed tokens are unmeasured.' -ForegroundColor DarkGray
  Write-Host '     Change the set: hermes -p skyrim mcp configure housecarl  (interactive, survives re-installs)' -ForegroundColor DarkGray
}

# Native Codex hooks were invisible to older installers/doctors. Only our
# retired executable handlers are actionable here; never run arbitrary custom
# hook commands as a health check or change user/plugin trust state.
$codexHookIssues = @()
if ($Providers -contains 'Codex') {
  foreach ($issue in @(Repair-UabsCodexDuplicatePlugins -CodexHome (Get-UabsProviderHome -Provider Codex -Catalog $catalog) -CheckOnly)) { Err ('Codex plugins: ' + $issue) }
  foreach ($issue in @(Repair-UabsCodexRetiredFeatures -CodexHome (Get-UabsProviderHome -Provider Codex -Catalog $catalog) -CheckOnly)) { Warn ('Codex config: ' + $issue + ' Run TOOLS\Install-Completeness-Gate.ps1 -Providers Codex.') }
  foreach ($issue in @(Get-UabsCodexConfigIssues -CodexHome (Get-UabsProviderHome -Provider Codex -Catalog $catalog))) { Err ('Codex config: ' + $issue + ' Run: python TOOLS\codex_config_defaults.py --fix') }
  try {
    $codexHooks = Join-Path (Get-UabsProviderHome -Provider Codex -Catalog $catalog) 'hooks.json'
    $codexHookIssues = @(Repair-UabsCodexLegacyHooks -Path $codexHooks -CheckOnly)
  } catch { $codexHookIssues += ('Native Codex hooks cannot be checked: ' + $_.Exception.Message) }
  foreach ($issue in $codexHookIssues) { Err ('Codex hooks: ' + $issue + '. Run TOOLS\Install-Completeness-Gate.ps1 -Providers Codex, then restart Codex.') }
}

# Bundle gates wired to an AI app's private Python (Codex ships one under
# ~\.cache\codex-runtimes) stop working when that app updates or is removed.
$gateHookFiles = @()
foreach ($p in @('Claude','Grok','Hermes','Kimi')) {
  if ($Providers -notcontains $p) { continue }
  try { $h = Get-UabsProviderHome -Provider $p -Catalog $catalog } catch { continue }
  $relative = switch ($p) { 'Claude' { 'settings.json' } 'Grok' { 'hooks\ultimate-bundle.json' } 'Hermes' { 'config.yaml' } 'Kimi' { 'config.toml' } }
  $gateHookFiles += Join-Path $h $relative
}
foreach ($f in $gateHookFiles) {
  if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { continue }
  $privateGate = @([IO.File]::ReadAllLines($f) | ForEach-Object { $_.Replace('\\','\') } |
    Where-Object { $_ -match '(completeness_gate|assumption_gate|rtk_safe_hook|hermes_gateway_guard|pre_tool_hook|post_tool_hook)\.py' -and (Test-UabsPrivateRuntimePath $_) })
  if ($privateGate.Count) { Err ('Bundle hooks in ' + $f + ' run on an AI app''s private Python. Run TOOLS\Install-Completeness-Gate.ps1, then restart the apps.') }
}
# The retired line-ending hook (eol_guard.py): .gitattributes gives endings to git,
# and the gate installer removes its entries.
$retiredHookFiles = @($gateHookFiles)
if ($Providers -contains 'Antigravity') {
  try { $retiredHookFiles += Join-Path (Get-UabsProviderHome -Provider Antigravity -Catalog $catalog) 'hooks.json' } catch { }
}
foreach ($f in $retiredHookFiles) {
  if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { continue }
  if ([IO.File]::ReadAllText($f) -match 'eol_guard\.py') { Warn ('Retired line-ending hook eol_guard.py is still wired in ' + $f + '. Run TOOLS\Install-Completeness-Gate.ps1, then restart the app.') }
}

# An app that cuts its instruction file at a byte cap drops the tail silently:
# the end of the preamble never reaches the model and nothing reports it.
foreach ($p in @($Providers)) {
  $cap = $catalog.providers.$p.instructions_max_bytes
  if (-not $cap) { continue }
  try { $h = Get-UabsProviderHome -Provider $p -Catalog $catalog } catch { continue }
  $capped = @(Join-Path $h $catalog.providers.$p.instructions)
  # A provider with a profile_file keeps a second always-on file under the same
  # cap. Antigravity instead keeps everything that does not fit in an on-demand
  # skill (a second always-on rules file there breaks the app with HTTP 429).
  if ($catalog.providers.$p.profile_file) { $capped += [IO.Path]::GetFullPath((Join-Path $h $catalog.providers.$p.profile_file)) }
  if ($catalog.providers.$p.profile_skill) {
    $legacySecond = [IO.Path]::GetFullPath((Join-Path $h '..\AGENTS.md'))
    if (Test-Path -LiteralPath $legacySecond -PathType Leaf) {
      # Marked form from the instruction ledger (read-only); markers of an older release count too.
      $legacyBody = Get-UabsInstructionText $legacySecond
      if ($legacyBody -match '<!-- UABS-PROFILE -->|<!-- UABS-PREAMBLE-2 -->') {
        Err ("{0}: legacy second always-on rules file breaks the app with HTTP 429; re-run the installer to retire {1}" -f $p, $legacySecond)
      }
    }
  }
  foreach ($inst in $capped) {
    if ((Test-Path -LiteralPath $inst -PathType Leaf) -and (Get-Item -LiteralPath $inst).Length -gt $cap) {
      Warn ('{0} instructions are {1} bytes, over the app''s {2}-byte cap; the tail is cut off. Re-run the installer (it fits whole paragraphs under the cap and puts the rest in a skill) and trim personal text from {3}.' -f $p, (Get-Item -LiteralPath $inst).Length, $cap, $inst)
    }
  }
}

# ---- Instruction files: no marker lines; every recorded block found ---------
# The model reads every line of these files on every request, so the bundle's
# blocks are tracked in the instruction ledger instead of marker lines. Read
# only: a leftover marker or a block the ledger can no longer find is reported.
$instIssues = @()
$instChecked = 0
foreach ($instProv in @($Providers)) {
  try { $instHome = Get-UabsProviderHome -Provider $instProv -Catalog $catalog } catch { continue }
  $instFiles = @()
  if ($instProv -eq 'Hermes') {
    $instFiles += (Join-Path $instHome 'SOUL.md')
    try { $instFiles += @(Get-UabsHermesManagedProfiles -HermesHome $instHome -SoulFile (Join-Path $PackRoot '2-PREAMBLES\SOUL.md') | ForEach-Object { Join-Path $_.FullName 'SOUL.md' }) } catch { }
  } else {
    $instLeaf = $catalog.providers.$instProv.instructions
    if (-not $instLeaf) { $instLeaf = 'AGENTS.md' }
    $instFiles += (Join-Path $instHome $instLeaf)
  }
  foreach ($instFile in $instFiles) {
    if (-not (Test-Path -LiteralPath $instFile -PathType Leaf)) { continue }
    $instChecked++
    try {
      $instRead = Read-UabsInstructionFile -Path $instFile
      if ($instRead.Markers) { $instIssues += ($instFile + ': carries bundle marker lines') }
      if (@($instRead.Missing).Count) { $instIssues += ($instFile + ': recorded block not found (' + (@($instRead.Missing) -join ', ') + ')') }
    } catch { $instIssues += ($instFile + ': ' + $_.Exception.Message) }
  }
}
if ($instIssues.Count) { Warn ('Instruction files: ' + ($instIssues -join '; ') + '. Re-run the installer to move markers into the instruction ledger and rewrite a block it can no longer find.') }
elseif ($instChecked) { Write-UabsOk ("Instruction files: $instChecked without marker lines; every recorded block found") }

# ---- Hermes plugin payloads and shell hooks --------------------------------
# Two failures that are invisible from inside Hermes: a profile enabling a
# plugin whose payload it cannot reach, and a configured shell hook that was
# never consented to. Both report success everywhere and simply do nothing.
$hermesPluginIssues = @()
$hermesDiscouragedPluginIssues = @()
$discouragedHermesPlugins = @()
if ($capCatalog) {
  foreach ($comp in @($capCatalog.components | Where-Object { $_.hook_policy -eq 'off' -and $_.discouraged_provider_plugins })) {
    $providerBlock = $comp.discouraged_provider_plugins.PSObject.Properties['Hermes']
    if ($providerBlock) { $discouragedHermesPlugins += @($providerBlock.Value | ForEach-Object { [string]$_ }) }
  }
  $discouragedHermesPlugins = @($discouragedHermesPlugins | Where-Object { $_ } | Select-Object -Unique)
}
if ($Providers -contains 'Hermes' -and (Test-Path -LiteralPath (Join-Path $hermesHomeRoot 'config.yaml') -PathType Leaf)) {
  $hermesPluginProfiles = @('default')
  $hermesPluginProfilesRoot = Join-Path $hermesHomeRoot 'profiles'
  if (Test-Path -LiteralPath $hermesPluginProfilesRoot -PathType Container) {
    $hermesPluginProfiles += @(Get-ChildItem -LiteralPath $hermesPluginProfilesRoot -Directory -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -notlike '.*' } | Sort-Object Name | ForEach-Object { $_.Name })
  }
  foreach ($profileName in $hermesPluginProfiles) {
    $pHome = if ($profileName -eq 'default') { $hermesHomeRoot } else { Join-Path $hermesHomeRoot (Join-Path 'profiles' $profileName) }
    $pCfg = Join-Path $pHome 'config.yaml'
    if (-not (Test-Path -LiteralPath $pCfg -PathType Leaf)) { continue }
    $inPlugins = $false; $inEnabled = $false; $names = @()
    foreach ($line in [IO.File]::ReadAllLines($pCfg)) {
      if ($line -match '^plugins:\s*$') { $inPlugins = $true; continue }
      if ($inPlugins -and $line -match '^\S') { $inPlugins = $false; $inEnabled = $false }
      if (-not $inPlugins) { continue }
      if ($line -match '^  enabled:\s*$') { $inEnabled = $true; continue }
      if ($inEnabled -and $line -match '^  \S') { $inEnabled = $false }
      if ($inEnabled -and $line -match '^\s+-\s+(.+?)\s*$') { $names += $Matches[1].Trim("'" + '"') }
    }
    foreach ($name in @($names | Where-Object { $discouragedHermesPlugins -contains $_ })) {
      $hermesDiscouragedPluginIssues += ('{0}: plugin ''{1}'' is enabled but its catalog hook_policy is off' -f $profileName, $name)
    }
    foreach ($name in $names) {
      $top = ([string]$name).Split(@('/', [char]92))[0]
      $userPath = Join-Path (Join-Path $pHome 'plugins') $top
      $repoPath = Join-Path $hermesHomeRoot (Join-Path 'hermes-agent' (Join-Path 'plugins' $top))
      if ((Test-Path -LiteralPath $userPath) -or (Test-Path -LiteralPath $repoPath)) { continue }
      $hermesPluginIssues += ('{0}: plugin ''{1}'' is enabled but its payload is not reachable' -f $profileName, $name)
    }
  }
}
$hermesHookIssues = @()
$hookAllowlist = Join-Path $hermesHomeRoot 'shell-hooks-allowlist.json'
$hermesCfgPath = Join-Path $hermesHomeRoot 'config.yaml'
if ($Providers -contains 'Hermes' -and (Test-Path -LiteralPath $hermesCfgPath -PathType Leaf)) {
  $approved = @()
  if (Test-Path -LiteralPath $hookAllowlist -PathType Leaf) {
    # ReadAllText, not Get-Content: on PS 5.1 Get-Content decodes as ANSI and
    # mangles any non-ASCII byte in a path. The pack gate enforces this.
    try { $approved = @(([IO.File]::ReadAllText($hookAllowlist) | ConvertFrom-Json).approvals | ForEach-Object { [string]$_.command }) } catch { $approved = @() }
  }
  # Match on the script path, not the whole command: Hermes' YAML writer wraps
  # long command strings across lines, so a literal comparison misses them.
  $cfgText = [IO.File]::ReadAllText($hermesCfgPath)
  $scripts = @([regex]::Matches($cfgText, '[A-Za-z]:/[^\s"'']+?\.py') | ForEach-Object { $_.Value } | Select-Object -Unique)
  foreach ($s in $scripts) {
    if ($cfgText.IndexOf('hooks:') -lt 0) { break }
    $isApproved = $false
    foreach ($cmd in $approved) { if ($cmd -and $cmd.Replace([char]92, '/').Contains($s)) { $isApproved = $true; break } }
    if (-not $isApproved) { $hermesHookIssues += ('shell hook will NOT fire (never consented): {0}' -f (Split-Path -Leaf $s)) }
  }
}
if ($hermesPluginIssues.Count -or $hermesDiscouragedPluginIssues.Count -or $hermesHookIssues.Count) {
  Write-Host ''
  Write-UabsStep 'Hermes plugins and shell hooks'
  foreach ($m in $hermesPluginIssues) {
    Write-UabsWarn $m
    [void]$warnings.Add($m)
  }
  if ($hermesPluginIssues.Count) {
    Write-Host '     A cloned profile copies the enabled list, never the payload. Fix: TOOLS\Migrate-HermesProfiles.ps1 -Apply' -ForegroundColor DarkGray
  }
  foreach ($m in $hermesDiscouragedPluginIssues) {
    Write-UabsWarn $m
    [void]$warnings.Add($m)
  }
  if ($hermesDiscouragedPluginIssues.Count) {
    Write-Host '     Fix with backup and verification: TOOLS\Migrate-HermesProfiles.ps1 -Apply' -ForegroundColor DarkGray
  }
  foreach ($m in $hermesHookIssues) {
    Write-UabsWarn $m
    [void]$warnings.Add($m)
  }
  if ($hermesHookIssues.Count) {
    Write-Host '     Consent is deliberately interactive. Grant once: hermes --accept-hooks   then re-run: hermes hooks doctor' -ForegroundColor DarkGray
  }
}

# ---- Hermes MCP start on demand ---------------------------------------------
# Without it ten profiles start ten copies of every always-on server. A Hermes
# update replaces its environment, and with it the hook, without saying so.
if ($Providers -contains 'Hermes' -and (Test-Path -LiteralPath $hermesCfgPath -PathType Leaf)) {
  $lazyTool = Join-Path $PackRoot 'TOOLS\hermes_mcp_lazy.py'
  $lazyPython = Get-UabsPythonExecutable
  $lazy = $null
  if ($lazyPython -and (Test-Path -LiteralPath $lazyTool -PathType Leaf)) {
    try { $lazy = (@(Get-UabsNativeStdout -Exe $lazyPython -CmdArgs @($lazyTool, '--status', '--json', '--home', $hermesHomeRoot)) -join '') | ConvertFrom-Json } catch { }
  }
  if ($lazy -and $lazy.state -eq 'active') { Write-UabsOk 'Hermes: bundle MCP servers start on first use' }
  elseif ($lazy -and $lazy.why -eq 'off') { Write-UabsOk 'Hermes: MCP start on demand is switched off (UABS_HERMES_MCP_SHIM)' }
  elseif ($lazy -and $lazy.state -in @('inactive', 'absent')) {
    Warn 'Hermes starts every MCP server in every profile at launch: the start-on-demand hook does not match this Hermes version (an update replaces it). Run START-HERE.bat again.'
  }
}

# Hermes parses every plugin.json one level under plugins/. Superpowers has no
# root manifest, so Claude/Codex/Cursor/Devin/Kimi adapters in that tree are
# loaded as Hermes plugins and fail on every gateway start. The shared bundle
# keeps those adapters; the Hermes copy must not.
if ($Providers -contains 'Hermes') {
  $hermesSuperpowers = Join-Path $hermesHomeRoot 'plugins\superpowers'
  if (Test-Path -LiteralPath $hermesSuperpowers -PathType Container) {
    foreach ($foreign in @(Get-ChildItem -LiteralPath $hermesSuperpowers -Directory -Force | Where-Object {
      $_.Name -like '.*-plugin' -and $_.Name -ne '.hermes-plugin'
    } | Select-Object -ExpandProperty Name)) {
      $manifest = Join-Path $hermesSuperpowers ($foreign + '\plugin.json')
      if (Test-Path -LiteralPath $manifest -PathType Leaf) {
        Err ("Hermes Superpowers still contains " + $foreign + " (other-harness manifest; gateway will fail to parse it)")
      }
    }
  }
  $context7Comp = @($catalog.components | Where-Object { $_.id -eq 'context7' }) | Select-Object -First 1
  $context7Pin = $null
  if ($context7Comp) {
    $context7Pin = @($context7Comp.npx_args | Where-Object { $_ -like '@upstash/context7-mcp@*' }) | Select-Object -First 1
  }
  if ($context7Pin) {
    $pinFiles = @()
    $homeCfg = Join-Path $hermesHomeRoot 'config.yaml'
    if (Test-Path -LiteralPath $homeCfg -PathType Leaf) { $pinFiles += $homeCfg }
    $profileRoot = Join-Path $hermesHomeRoot 'profiles'
    if (Test-Path -LiteralPath $profileRoot -PathType Container) {
      foreach ($profileDir in @(Get-ChildItem -LiteralPath $profileRoot -Directory -ErrorAction SilentlyContinue)) {
        $profileCfg = Join-Path $profileDir.FullName 'config.yaml'
        if (Test-Path -LiteralPath $profileCfg -PathType Leaf) { $pinFiles += $profileCfg }
      }
    }
    # The installer deliberately leaves Hermes profiles alone while Hermes or its
    # gateway is running. A pin that is stale for that reason is the expected
    # result of a deferral, not a broken install: report it with the step that
    # finishes it instead of failing the whole install.
    $hermesDeferred = $false
    if ($state -and $state.components) {
      $hermesProfilesState = $state.components.PSObject.Properties['hermes-native-profiles']
      if ($hermesProfilesState -and [string]$hermesProfilesState.Value.status -eq 'deferred-live-gateway') { $hermesDeferred = $true }
    }
    foreach ($pinFile in $pinFiles) {
      $pinText = [IO.File]::ReadAllText($pinFile)
      $seen = @([regex]::Matches($pinText, '(?:@upstash/context7-mcp@|[\\/]mcp-servers[\\/]+context7[\\/]+)([0-9]+\.[0-9]+\.[0-9]+)') | ForEach-Object { '@upstash/context7-mcp@' + $_.Groups[1].Value } | Select-Object -Unique)
      foreach ($foundPin in $seen) {
        if ($foundPin -ne $context7Pin) {
          $rel = $pinFile.Substring($hermesHomeRoot.Length).TrimStart('\')
          if ($hermesDeferred -and $rel -like 'profiles\*') {
            Warn ("Hermes $rel still pins $foundPin (catalog: $context7Pin) because the profile update was deferred while Hermes was running; close Hermes and its gateway, then run the installer again")
          } else {
            Err ("Hermes $rel pins $foundPin; catalog pins $context7Pin")
          }
        }
      }
    }
  }
}
if ($state -and $state.components -and $catalog) {
  foreach ($comp in @($catalog.components | Where-Object { $_.npm_spec })) {
    $recorded = $state.components.PSObject.Properties[[string]$comp.id]
    if (-not $recorded -or -not $recorded.Value.spec) { continue }
    if ([string]$recorded.Value.spec -ne [string]$comp.npm_spec) {
      Err ("$($comp.id) install-state spec is $($recorded.Value.spec); catalog spec is $($comp.npm_spec)")
    }
  }
}

# ------------------------------------ hooks that steer toward absent MCPs ---
# A session hook that TELLS an agent to use an MCP server is only correct while
# that server is registered. This pack deliberately profile-gates most of its
# MCPs, so the two conditions drift apart silently and the cost is invisible:
# the instructions are injected, the tools are not there, and the agent spends
# the turn reaching for something it cannot call.
#
# Measured on the maintainer's machine 2026-08-27: codebase-memory-mcp's own
# SessionStart hook was emitting 695 bytes of "ALWAYS use codebase-memory-mcp
# tools FIRST", naming six tools, on every startup / resume / clear / compact,
# while codebase-memory was registered on no provider at all.
#
# Reported, never rewritten. These hooks belong to the tools that installed
# them, exactly as with autostarts above.
$unregisteredMcp = @()
foreach ($cs in $capabilityStates) {
  $regCount = 0
  if ($cs.registered_for) { $regCount = @($cs.registered_for).Count }
  if ($regCount -eq 0) { $unregisteredMcp += [string]$cs.component }
}

$hookMisdirection = @()
if ($unregisteredMcp.Count) {
  $claudeSettingsPath = Join-Path $env:USERPROFILE '.claude\settings.json'
  if (Test-Path -LiteralPath $claudeSettingsPath -PathType Leaf) {
    try {
      $sj = [IO.File]::ReadAllText($claudeSettingsPath) | ConvertFrom-Json
      $hookCmds = New-Object System.Collections.Generic.List[string]
      foreach ($evt in @('SessionStart', 'SubagentStart', 'UserPromptSubmit', 'PreToolUse')) {
        $group = $null
        try { $group = $sj.hooks.$evt } catch { $group = $null }
        if (-not $group) { continue }
        foreach ($matcher in @($group)) {
          foreach ($h in @($matcher.hooks)) {
            if ($h -and $h.command) { [void]$hookCmds.Add((Get-UabsHookHandlerText $h)) }
          }
        }
      }
      foreach ($cmd in $hookCmds) {
        $p = $cmd.Trim()
        if ($p.StartsWith('"')) { $p = $p.Split('"')[1] }
        else { $p = $p.Split(' ')[0] }
        if ($p.StartsWith('~')) { $p = $env:USERPROFILE + $p.Substring(1) }
        $p = $p.Replace('/', '\')
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { continue }
        $body = ''
        try { $body = [IO.File]::ReadAllText($p) } catch { continue }
        # Only a hook that PRODUCES text can misdirect. One that merely shells
        # out to a binary and exits (like cbm's own augmenter, which its
        # comments describe as never blocking) injects nothing.
        $emitAt = -1
        $m = [regex]::Match($body, 'cat\s*<<|echo\s|printf\s|Write-Output|Write-Host')
        if ($m.Success) { $emitAt = $m.Index }
        if ($emitAt -lt 0) { continue }
        # A hook that gates itself -- a conditional early exit, so it stays
        # quiet when the server is absent -- is correct as written, and
        # flagging it would punish the fix. Only ungated emitters are reported.
        #
        # Checked across the whole body rather than the text before the first
        # print: a gate is normally invoked by piping the payload into it
        # (printf ... | gate || exit 0), and that printf is not the hook
        # speaking, it is the hook asking. Anchoring on the first print
        # construct therefore reads the guard as arriving too late.
        if ($body -match '\|\|\s*(exit\s+0|return)\b') { continue }
        foreach ($id in $unregisteredMcp) {
          if ([string]::IsNullOrWhiteSpace($id)) { continue }
          if ($body -match [regex]::Escape($id)) {
            $hookMisdirection += ('{0} injects text naming MCP ''{1}'', which is registered on no provider' -f (Split-Path -Leaf $p), $id)
          }
        }
      }
    } catch { }
  }
}


# Duplicate Hermes skill names (canonical copy beside a built-in twin) make
# skill_view ambiguous and hide the bundle copy. The installer moves the three
# known twins aside; flag any same-name pair so a new twin cannot hide silently.
try {
  $dupHome = $null
  try { $dupHome = (Get-UabsHermesPaths).Home } catch { }
  if (-not $dupHome) { $dupHome = Join-Path $env:LOCALAPPDATA 'hermes' }
  $dupHomes = @(@{ Name = 'default'; Root = $dupHome })
  $dupProfiles = Join-Path $dupHome 'profiles'
  if (Test-Path -LiteralPath $dupProfiles -PathType Container) {
    foreach ($pd in @(Get-ChildItem -LiteralPath $dupProfiles -Directory)) {
      if ($pd.Name -like '.*') { continue }
      $dupHomes += @{ Name = $pd.Name; Root = $pd.FullName }
    }
  }
  $dupFound = @()
  foreach ($h in $dupHomes) {
    $skillsRoot = Join-Path $h.Root 'skills'
    if (-not (Test-Path -LiteralPath $skillsRoot -PathType Container)) { continue }
    $byName = @{}
    foreach ($sm in @(Get-ChildItem -LiteralPath $skillsRoot -Recurse -Filter 'SKILL.md' -Depth 3 -File -ErrorAction SilentlyContinue)) {
      $n = $sm.Directory.Name
      if (-not $byName.ContainsKey($n)) { $byName[$n] = @() }
      $byName[$n] += $sm.FullName
    }
    foreach ($k in $byName.Keys) {
      if ($byName[$k].Count -gt 1) { $dupFound += ("{0}: skill '{1}' in {2} places ({3})" -f $h.Name, $k, $byName[$k].Count, ($byName[$k] -join '; ')) }
    }
  }
  if ($dupFound.Count) {
    Write-Host ''
    Write-UabsStep 'Hermes duplicate skill names'
    foreach ($m in $dupFound) { Err $m }
  }
} catch { Warn ("Hermes duplicate skill check skipped: " + $_.Exception.Message) }

# Configured Hermes model IDs that left the OpenRouter catalog. Warn-level:
# IDs rot silently between visits and nothing else watches them.
try {
  $modelPy = $null
  try { $modelPy = Get-UabsPythonExecutable } catch { }
  if (-not $modelPy) { $modelPy = 'python' }
  $modelScript = Join-Path $PSScriptRoot 'check_hermes_models.py'
  if (Test-Path -LiteralPath $modelScript -PathType Leaf) {
    $modelOut = @(& $modelPy $modelScript 2>&1)
    $missingLines = @($modelOut | Where-Object { $_ -match '^MISSING' })
    if ($missingLines.Count) {
      Write-Host ''
      Write-UabsStep 'Hermes model IDs missing from the live catalog'
      foreach ($m in $missingLines) { Warn ([string]$m) }
    }
  }
} catch { Warn ("Hermes model-ID check skipped: " + $_.Exception.Message) }

if ($hookMisdirection.Count) {
  Write-Host ''

  Write-UabsStep 'Session hooks pointing at unregistered MCP servers'
  foreach ($m in ($hookMisdirection | Select-Object -Unique)) {
    Write-UabsWarn $m
    [void]$warnings.Add($m)
  }
  Write-Host '     Those instructions reach the model on every session; the tools do not.' -ForegroundColor DarkGray
  Write-Host '     Either register the server for the projects that need it' -ForegroundColor DarkGray
  Write-Host '       (TOOLS\Set-McpProfile.ps1 -Auto -Path <project>)' -ForegroundColor DarkGray
  Write-Host '     or gate the hook so it stays quiet when the server is absent.' -ForegroundColor DarkGray
  Write-Host '     This pack does not rewrite hooks it did not install.' -ForegroundColor DarkGray
}

# --------------------------------- pack tools shadowed by older copies ---
# The installer records where it put each tool. Nothing checked that the
# recorded copy is the one that actually RUNS, and on a machine with more than
# one install location it usually is not: PATH order decides, and an older copy
# earlier on PATH wins silently, forever.
#
# Measured 2026-08-27: codebase-memory-mcp had been updated to 0.10.8 under
# %LOCALAPPDATA%\Programs, while %USERPROFILE%\.local\bin held a 0.9.0 binary
# from six weeks earlier -- and .local\bin came first on PATH, so every caller,
# including codebase-memory's own discovery hook (which hardcodes that path),
# got 0.9.0. The update had "succeeded" every time it ran.
#
# Measured 2026-12-17: rtk 1.4.0 installed and verified under .local\bin, while
# Git Bash ran a hand-copied 1.3.0 from %USERPROFILE%\bin. Git for Windows'
# /etc/profile.d/env.sh puts $HOME/bin first and /etc/profile puts Git's own
# bin folders next, ahead of the Windows PATH, so Get-Command never saw it --
# yet Claude Code's Bash tool runs there.
#
# Reported with both paths, never repaired: which copy should win is a PATH
# decision, and this pack does not reorder anyone's PATH.
function Get-UabsGitBashLeadingDirs([string]$HomeDir = $env:USERPROFILE, [string]$GitRoot) {
  # Folders Git Bash searches before the Windows PATH, in its order.
  if (-not $GitRoot) {
    $git = @(Get-Command git.exe -CommandType Application -ErrorAction SilentlyContinue) | Select-Object -First 1
    if ($git -and $git.Source) {
      $dir = Split-Path -Parent ([string]$git.Source)   # <root>\cmd, <root>\bin or <root>\mingw64\bin
      for ($i = 0; $i -lt 3 -and $dir; $i++) {
        if (Test-Path -LiteralPath (Join-Path $dir 'usr\bin\bash.exe') -PathType Leaf) { $GitRoot = $dir; break }
        $dir = Split-Path -Parent $dir
      }
    }
  }
  $dirs = @()
  if ($HomeDir) { $dirs += (Join-Path $HomeDir 'bin') }
  if ($GitRoot) {
    foreach ($sub in @('mingw64\bin', 'ucrt64\bin', 'clang64\bin', 'usr\local\bin', 'usr\bin')) { $dirs += (Join-Path $GitRoot $sub) }
  }
  @($dirs | Where-Object { Test-Path -LiteralPath $_ -PathType Container })
}

function Find-UabsShadowedTools([string]$StateFile, [string[]]$GitBashDirs) {
  $found = @()
  if (-not (Test-Path -LiteralPath $StateFile -PathType Leaf)) { return @() }
  $st = [IO.File]::ReadAllText($StateFile) | ConvertFrom-Json
  if (-not $st.components) { return @() }
  foreach ($prop in $st.components.PSObject.Properties) {
    $entry = $prop.Value
    if (-not $entry) { continue }
    $recorded = $null
    foreach ($k in @('exe', 'path', 'headroom', 'binary')) {
      $v = $null
      try { $v = $entry.$k } catch { $v = $null }
      if ($v -and ([string]$v).EndsWith('.exe')) { $recorded = [string]$v; break }
    }
    if (-not $recorded) { continue }
    if (-not (Test-Path -LiteralPath $recorded -PathType Leaf)) { continue }
    $leaf = [IO.Path]::GetFileNameWithoutExtension($recorded)
    $a = [IO.Path]::GetFullPath($recorded)
    $sizeA = (Get-Item -LiteralPath $a).Length
    # Who resolves the name: the Windows PATH (PowerShell, cmd, most apps), and
    # Git Bash, which searches its own leading folders first.
    $winners = @()
    $onPath = Get-Command $leaf -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($onPath -and $onPath.Source) { $winners += [pscustomobject]@{ shell = 'PATH'; path = [string]$onPath.Source } }
    foreach ($dir in @($GitBashDirs)) {
      if (-not $dir) { continue }
      $hit = Join-Path $dir ($leaf + '.exe')
      if (Test-Path -LiteralPath $hit -PathType Leaf) { $winners += [pscustomobject]@{ shell = 'Git Bash'; path = $hit }; break }
    }
    foreach ($w in $winners) {
      $b = [IO.Path]::GetFullPath($w.path)
      if ([string]::Equals($a, $b, [StringComparison]::OrdinalIgnoreCase)) { continue }
      # Two copies is normal -- some tools install their own launcher as well
      # as the pack's. Two copies that DIFFER is the hazard, because then an
      # update to one silently leaves every caller on the other. Compared by
      # length: cheap, and these are single-file builds, so a version change
      # always moves it. Hashing a 274 MB binary on every doctor run is not
      # worth the certainty.
      $sizeB = (Get-Item -LiteralPath $b -EA SilentlyContinue).Length
      if ($sizeB -and $sizeA -eq $sizeB) { continue }
      $found += [pscustomobject]@{ component = $prop.Name; installed = $a; wins = $b; shell = $w.shell }
    }
  }
  return $found
}

$shadowed = @()
try {
  $shadowed = @(Find-UabsShadowedTools -StateFile (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\install-state.json') -GitBashDirs @(Get-UabsGitBashLeadingDirs))
} catch { }

if ($shadowed.Count) {
  Write-Host ''
  Write-UabsStep 'Pack-installed tools shadowed by another copy on PATH'
  foreach ($s in $shadowed) {
    if ($s.shell -eq 'Git Bash') {
      $m = ('{0}: this pack installed {1}, but Git Bash (Claude Code''s Bash tool and hooks) resolves {2} first' -f $s.component, $s.installed, $s.wins)
    } else {
      $m = ('{0}: this pack installed {1}, but PATH resolves {2} first' -f $s.component, $s.installed, $s.wins)
    }
    Write-UabsWarn $m
    [void]$warnings.Add($m)
  }
  Write-Host '     Whichever comes first on PATH is what every caller gets, including' -ForegroundColor DarkGray
  Write-Host '     hooks that hardcode a path. An update can succeed and change nothing.' -ForegroundColor DarkGray
  Write-Host '     Git Bash searches %USERPROFILE%\bin and Git''s own bin folders first.' -ForegroundColor DarkGray
  Write-Host '     Compare them:  <path> --version   for each of the two above, then' -ForegroundColor DarkGray
  Write-Host '     rename or remove the copy you do not want.' -ForegroundColor DarkGray
  Write-Host '     This pack does not reorder your PATH.' -ForegroundColor DarkGray
}
$shadowReport = @($shadowed | ForEach-Object {
  [ordered]@{ component = $_.component; installed = $_.installed; wins = $_.wins; shell = $_.shell }
})

# ------------------------------------------------------------- autostarts ---
# Boot-time launchers for AI tooling. This pack has never written one, so
# NOTHING here is deleted: they are reported, and a dead one - an entry whose
# target is no longer on disk - is warned about, because it costs a failed
# process launch at every boot and is invisible outside Task Manager's Startup
# tab. Measured on the maintainer's machine 2026-08-26: three entries written
# by past agent sessions, one pointing into a tree that had been deleted
# entirely.
$autostarts = @()
try { $autostarts = @(Get-UabsAiAutostartEntries) } catch {
  Write-UabsWarn ('could not read autostart entries: ' + $_.Exception.Message)
}
$deadAutostarts = @($autostarts | Where-Object { $_.Dead })
if ($autostarts.Count) {
  Write-Host ''
  Write-UabsStep 'Boot-time autostarts for AI tooling'
  foreach ($a in $autostarts) {
    if ($a.Dead) {
      $m = ('autostart ''{0}'' runs at every boot but its target is missing: {1}' -f $a.Name, ($a.MissingTargets -join '; '))
      Write-UabsWarn $m
      [void]$warnings.Add($m)
    } else {
      Write-Host ('  {0,-34} {1}' -f $a.Name, $a.Source) -ForegroundColor DarkGray
    }
  }
  if ($deadAutostarts.Count) {
    Write-Host '     This pack never creates autostarts, so it will not remove one either.' -ForegroundColor DarkGray
    Write-Host '     Review them yourself:  explorer shell:startup    (and Task Manager > Startup apps)' -ForegroundColor DarkGray
  }
}
$autostartReport = @($autostarts | ForEach-Object {
  [ordered]@{ name = $_.Name; source = $_.Source; dead = $_.Dead; missing_targets = @($_.MissingTargets) }
})


# Ponytail must be reported honestly: an "off" mode that still injects is a failure.
$ponyReport = $null
$ponyScriptPath = Join-Path $PSScriptRoot 'ponytail_mode.py'
if (Test-Path -LiteralPath $ponyScriptPath -PathType Leaf) {
  $prevEapP = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $ponyJson = @(& (Get-UabsPythonExecutable) $ponyScriptPath 'status' '--json' 2>&1) -join "`n"
  $ErrorActionPreference = $prevEapP
  try { $ponyReport = $ponyJson | ConvertFrom-Json } catch { $ponyReport = $null }
  if ($ponyReport) {
    # The tool decides what counts as a leak: at mode off, loaded skill copies and
    # an enabled Claude/Antigravity plugin both list descriptions that trigger alone.
    if (@($ponyReport.leaks).Count -gt 0) {
      [void]$errors.Add("ponytail mode is off but instructions can still reach the model: " + (@($ponyReport.leaks) -join '; '))
    }
    elseif ($ponyReport.effective) { [void]$warnings.Add("ponytail: " + $ponyReport.effective) }
  }
}
# ---------------------------------------------------------- dead PATH entries ---
# A PATH entry whose folder is gone is probed on every command lookup and hides
# which runtime is the live one. Moved tool folders and removed SDKs leave them
# behind. Reported with the one command that removes them; the installer does
# it only when asked (-PrunePath).
$deadPathEntries = @()
foreach ($pathScope in 'User', 'Machine') {
  $pathRaw = [Environment]::GetEnvironmentVariable('Path', $pathScope)
  foreach ($pathEntry in @(([string]$pathRaw) -split ';' | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
    $pathExpanded = [Environment]::ExpandEnvironmentVariables($pathEntry)
    # A folder this account may not read still exists; only a clean 'no' counts.
    $pathExists = $true
    try { $pathExists = Test-Path -LiteralPath $pathExpanded -PathType Container -ErrorAction Stop } catch { $pathExists = $true }
    if (-not $pathExists) { $deadPathEntries += [ordered]@{ scope = $pathScope; entry = $pathEntry } }
  }
}
# An installed app or owner forge that does not answer by its name sends an
# agent off to download a second copy. app_paths.py reports it; --fix repairs it.
$appNameIssues = @()
$appNameScript = Join-Path $PSScriptRoot 'app_paths.py'
$appNamePython = Get-UabsPythonExecutable
if ($appNamePython -and (Test-Path -LiteralPath $appNameScript -PathType Leaf)) {
  $prevEapA = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $bgApps = Receive-UabsDoctorProbe 'app-paths' ($appNamePython + '|' + $appNameScript)
  if ($bgApps) { $appNameJson = @($bgApps.StdoutLines) -join "`n" }
  else { $appNameJson = @(& $appNamePython $appNameScript '--json' '--no-version' 2>$null) -join "`n" }
  $ErrorActionPreference = $prevEapA
  try { $appNameReport = $appNameJson | ConvertFrom-Json } catch { $appNameReport = $null }
  if ($appNameReport) {
    foreach ($row in @($appNameReport.apps | Where-Object { $_.status -eq 'shadowed' -or $_.status -eq 'not-on-path' })) {
      $why = if ($row.status -eq 'shadowed') { 'another file answers first (' + $row.shadow.path + ')' } else { 'its folder is not on PATH' }
      Warn ("'{0}' is installed at {1} but typing its name does not start it: {2}. Run `python TOOLS\app_paths.py --fix` in the bundle." -f $row.command, $row.path, $why)
      $appNameIssues += [ordered]@{ command = $row.command; path = $row.path; status = $row.status }
    }
    foreach ($row in @($appNameReport.apps | Where-Object { $_.addon_gap })) {
      Warn ("{0} {1} is the version that runs, but {2} add-on(s) are only in its {3} profile: {4}. Copy them from {5} to {6} and enable them under Preferences > Add-ons." -f $row.command, $row.addon_gap.current, @($row.addon_gap.missing).Count, $row.addon_gap.previous, (@($row.addon_gap.missing) -join ', '), $row.addon_gap.from, $row.addon_gap.to)
      $appNameIssues += [ordered]@{ command = $row.command; path = $row.addon_gap.to; status = 'addons-in-older-profile' }
    }
    $noLauncher = @($appNameReport.forges | Where-Object { $_.status -eq 'needs-launcher' } | ForEach-Object { $_.name })
    if ($noLauncher.Count) {
      Warn ('owner forge command(s) without a launcher: ' + ($noLauncher -join ', ') + '. Run `python TOOLS\app_paths.py --fix` in the bundle.')
      $appNameIssues += [ordered]@{ command = ($noLauncher -join ','); path = $appNameReport.shim_dir; status = 'needs-launcher' }
    }
    $skillGaps = @($appNameReport.skills | Where-Object { $_ -and $_.state -in 'missing', 'stale', 'double' } | ForEach-Object { '{0} in {1} ({2})' -f $_.skill, $_.host, $_.state })
    if ($skillGaps.Count) {
      Warn ('forge skill(s) an app does not have as the forge ships them: ' + ($skillGaps -join ', ') + '. Run `python TOOLS\app_paths.py --fix` in the bundle.')
    }
  }
}

# The fixer decides what is dead in the user PATH: it keeps a folder a tool
# creates on first use (~\.dotnet\tools), so the warning and the fix never disagree.
if ($appNameReport -and $null -ne $appNameReport.path) {
  $deadPathEntries = @($deadPathEntries | Where-Object { $_.scope -ne 'User' }) + @(@($appNameReport.path.dead) | Where-Object { $_ } | ForEach-Object { [ordered]@{ scope = 'User'; entry = [string]$_ } })
}
$deadUser = @($deadPathEntries | Where-Object { $_.scope -eq 'User' } | ForEach-Object { $_.entry })
$deadMachine = @($deadPathEntries | Where-Object { $_.scope -eq 'Machine' } | ForEach-Object { $_.entry })
if ($deadUser.Count) {
  Warn ('{0} user PATH folder(s) no longer exist: {1}. Run `python TOOLS\app_paths.py --fix --prune-dead` in the bundle (the old PATH is saved first), or the installer with -PrunePath.' -f $deadUser.Count, (@($deadUser | Select-Object -First 6) -join '; '))
}
if ($deadMachine.Count) {
  Warn ('{0} machine-wide PATH folder(s) no longer exist: {1}. Removing them needs an administrator: Environment Variables, System variables, Path.' -f $deadMachine.Count, (@($deadMachine | Select-Object -First 6) -join '; '))
}

# MSIX AppData redirect: installs run from a packaged app's shell (Claude or Codex desktop)
# can land in %LOCALAPPDATA%\Packages\<pkg>\LocalCache, where only that app sees them.
$msixScript = Join-Path $PSScriptRoot 'msix_redirect.py'
if ($appNamePython -and (Test-Path -LiteralPath $msixScript -PathType Leaf)) {
  $prevEapX = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $bgMsix = Receive-UabsDoctorProbe 'msix-redirect' ($appNamePython + '|' + $msixScript)
  if ($bgMsix) { $msixJson = @($bgMsix.StdoutLines) -join "`n" }
  else { $msixJson = @(& $appNamePython $msixScript '--json' 2>$null) -join "`n" }
  $ErrorActionPreference = $prevEapX
  try { $msix = $msixJson | ConvertFrom-Json } catch { $msix = $null }
  if ($msix) {
    foreach ($d in @($msix.stranded_path)) {
      Warn ('PATH names ' + $d + ' but it exists only in the MSIX redirect. Reinstall that tool from a Start-menu terminal (its owner fixes its own folder).')
    }
    $own = @($msix.shadows | Where-Object { $_.name -eq 'Ultimate-AI-Starter-Bundle' })
    foreach ($s in $own) { Warn ('Bundle state is shadowed by an MSIX redirect copy: ' + $s.path + '. Fold it back with TOOLS\msix_redirect.py, then rerun the installer from a Start-menu terminal.') }
    $other = @($msix.shadows | Where-Object { $_.name -ne 'Ultimate-AI-Starter-Bundle' })
    if ($other.Count) {
      $byPkg = $other | Group-Object package | ForEach-Object { ($_.Name -replace '_.*$', '') + ': ' + (@($_.Group | ForEach-Object { $_.side + '\' + $_.name }) -join ', ') }
      Write-UabsInfo ('AppData written from inside a packaged agent app, visible only to that app: ' + ($byPkg -join '; ') + '. Each owner moves its own folder; run installs from a Start-menu terminal.')
    }
  }
}

# Claude agent team: each bundled tier is installed unchanged, the routing block
# appears once, and no environment override silently moves every tier to one model.
$agentIssues = @()
$tierIssues = @()
# Helper agents in the other apps: a stamped copy that differs from the pack's
# is an older one. None installed is a choice (-SkipProviderAgents), not drift.
foreach ($tierProvider in @('Codex', 'Grok', 'Antigravity', 'Kimi')) {
  if ($Providers -notcontains $tierProvider) { continue }
  try {
    $tierDir = Join-Path (Get-UabsProviderHome -Provider $tierProvider -Catalog $catalog) 'agents'
    foreach ($src in @(Get-ChildItem -LiteralPath (Join-Path $PackRoot ('BUNDLED-TOOLS\provider-agents\' + $tierProvider)) -File -ErrorAction SilentlyContinue)) {
      $live = Join-Path $tierDir $src.Name
      if (-not (Test-Path -LiteralPath $live -PathType Leaf)) { continue }
      $liveText = [IO.File]::ReadAllText($live)
      $srcText = [IO.File]::ReadAllText($src.FullName)
      # Which model a Codex agent runs is decided on this machine (codex_models.py), not by the pack's copy.
      if ($tierProvider -eq 'Codex') {
        $liveText = $liveText -replace '(?m)^(model|model_reasoning_effort) = "[^"\r\n]*"', '$1 = ""'
        $srcText = $srcText -replace '(?m)^(model|model_reasoning_effort) = "[^"\r\n]*"', '$1 = ""'
      }
      if ($liveText.Contains('uabs-managed: agent-tier') -and $liveText -cne $srcText) { $tierIssues += ($tierProvider + ' ' + $src.BaseName) }
    }
    if ($tierProvider -eq 'Codex') {
      $codexHome = Get-UabsProviderHome -Provider 'Codex' -Catalog $catalog
      $codexMdPath = Join-Path $codexHome 'AGENTS.md'
      # A pinned tier model Codex no longer lists fails every spawn of that tier.
      $codexModelsCache = Join-Path $codexHome 'models_cache.json'
      if (Test-Path -LiteralPath $codexModelsCache -PathType Leaf) {
        try {
          $knownModels = @(([IO.File]::ReadAllText($codexModelsCache) | ConvertFrom-Json).models | ForEach-Object { $_.slug })
          if ($knownModels.Count) {
            foreach ($tierToml in @(Get-ChildItem -LiteralPath $tierDir -Filter '*.toml' -File -ErrorAction SilentlyContinue)) {
              $pinned = [regex]::Match([IO.File]::ReadAllText($tierToml.FullName), '(?m)^model\s*=\s*"([^"]+)"')
              if ($pinned.Success -and $knownModels -notcontains $pinned.Groups[1].Value) { Warn ('Codex agent ' + $tierToml.BaseName + ' pins model ' + $pinned.Groups[1].Value + ', which Codex no longer lists (models_cache.json). Run: uabs codex-models --apply') }
            }
          }
        } catch { }
      }
      $codexHasStamped = [bool](@(Get-ChildItem -LiteralPath $tierDir -Filter '*.toml' -File -ErrorAction SilentlyContinue |
        Where-Object { [IO.File]::ReadAllText($_.FullName).Contains('uabs-managed: agent-tier') }).Count)
      if ($codexHasStamped -and (Test-Path -LiteralPath $codexMdPath -PathType Leaf)) {
        $codexMdText = Get-UabsInstructionText $codexMdPath
        $codexTeamBlocks = ([regex]::Matches($codexMdText, '<!-- codex-agent-team:start -->')).Count
        if ($codexTeamBlocks -ne 1) { $tierIssues += ('Codex AGENTS.md has ' + $codexTeamBlocks + ' codex-agent-team blocks (expected 1)') }
        $codexTeamSrc = Join-Path $PackRoot 'BUNDLED-TOOLS\codex-team\AGENT-TEAM.md'
        $codexTeamLive = [regex]::Match($codexMdText, '(?s)<!-- codex-agent-team:start -->\r?\n(.*?)\r?\n<!-- codex-agent-team:end -->')
        if ($codexTeamBlocks -eq 1 -and $codexTeamLive.Success -and (Test-Path -LiteralPath $codexTeamSrc -PathType Leaf)) {
          $wantCodexTeam = ([IO.File]::ReadAllText($codexTeamSrc).Trim() -replace '\r\n', "`n")
          if (($codexTeamLive.Groups[1].Value.Trim() -replace '\r\n', "`n") -cne $wantCodexTeam) { $tierIssues += 'Codex AGENTS.md codex-agent-team block is an older routing text' }
        }
      }
    }
  } catch { }
}
if ($tierIssues.Count) { Warn ('Helper agents are an older bundle copy: ' + ($tierIssues -join ', ') + '. Run the installer again (any mode except -ToolsOnly) to refresh them.') }
$agentSrcDir = Join-Path $PackRoot 'BUNDLED-TOOLS\claude-agents'
$claudeHome = $null
if ($Providers -contains 'Claude') { try { $claudeHome = Get-UabsProviderHome -Provider 'Claude' -Catalog $catalog } catch { } }
$claudeMdPath = if ($claudeHome) { Join-Path $claudeHome 'CLAUDE.md' } else { $null }
# Opted out (-SkipClaudeAgents) or never installed: no stamped agent and no
# block. That is a choice, not drift, so nothing is reported.
$teamInstalled = $false
if ($claudeHome -and (Test-Path -LiteralPath $claudeHome)) {
  $teamInstalled = [bool](@(Get-ChildItem -LiteralPath (Join-Path $claudeHome 'agents') -Filter '*.md' -File -ErrorAction SilentlyContinue |
    Where-Object { [IO.File]::ReadAllText($_.FullName).Contains('uabs-managed: claude-agent-tier') }).Count)
  if (-not $teamInstalled -and $claudeMdPath -and (Test-Path -LiteralPath $claudeMdPath -PathType Leaf)) {
    $teamInstalled = (Get-UabsInstructionText $claudeMdPath).Contains('<!-- agent-team:start -->')
  }
}
if ($teamInstalled -and (Test-Path -LiteralPath $agentSrcDir)) {
  foreach ($src in @(Get-ChildItem -LiteralPath $agentSrcDir -Filter '*.md' -File)) {
    $live = Join-Path $claudeHome ('agents\' + $src.Name)
    if (-not (Test-Path -LiteralPath $live -PathType Leaf)) { $agentIssues += ($src.BaseName + ': missing') }
    elseif ([IO.File]::ReadAllText($live) -cne [IO.File]::ReadAllText($src.FullName)) {
      if ([IO.File]::ReadAllText($live).Contains('uabs-managed: claude-agent-tier')) { $agentIssues += ($src.BaseName + ': older bundle copy') }
    }
  }
  if (Test-Path -LiteralPath $claudeMdPath -PathType Leaf) {
    # The bundle's blocks are found through the instruction ledger (read-only).
    $claudeMdText = Get-UabsInstructionText $claudeMdPath
    $teamBlocks = ([regex]::Matches($claudeMdText, '<!-- agent-team:start -->')).Count
    if ($teamBlocks -ne 1) { $agentIssues += ('CLAUDE.md has ' + $teamBlocks + ' agent-team blocks (expected 1)') }
    # An old routing text keeps old delegation habits (an Opus session handing
    # builds to the Opus implementer), so compare it with the bundle's source.
    $teamSrc = Join-Path $PackRoot 'BUNDLED-TOOLS\claude-team\AGENT-TEAM.md'
    $teamLive = [regex]::Match($claudeMdText, '(?s)<!-- agent-team:start -->\r?\n(.*?)\r?\n<!-- agent-team:end -->')
    if ($teamBlocks -eq 1 -and $teamLive.Success -and (Test-Path -LiteralPath $teamSrc -PathType Leaf)) {
      $wantTeam = ([IO.File]::ReadAllText($teamSrc).Trim() -replace '\r\n', "`n")
      if (($teamLive.Groups[1].Value.Trim() -replace '\r\n', "`n") -cne $wantTeam) { $agentIssues += 'CLAUDE.md agent-team block is an older routing text' }
    }
  }
  foreach ($envName in 'CLAUDE_CODE_SUBAGENT_MODEL', 'CLAUDE_CODE_SUBAGENT_MODEL_FORCE') {
    foreach ($scope in 'Process', 'User', 'Machine') {
      if ([Environment]::GetEnvironmentVariable($envName, $scope)) { $agentIssues += ($envName + ' is set (' + $scope + '); it overrides every agent tier') }
    }
  }
  if ($agentIssues.Count) { Warn ('Claude agent team: ' + ($agentIssues -join '; ') + '. Run the installer again (any mode except -ToolsOnly) to refresh it.') }
  else { Write-UabsOk ('Claude agent team: ' + @(Get-ChildItem -LiteralPath $agentSrcDir -Filter '*.md' -File).Count + ' tiers current, one routing block') }
  # The routing text is only advice; the session logs show whether chats follow
  # it. Same-tier (Opus->implementer/planner), untiered and lower-tier briefs
  # that carry Opus work each cost a cold context or a mis-route, so they warn -
  # never fail, since 2+ independent packages are a legitimate same-tier case.
  # Spawns older than the installed routing text are reported as history, not
  # as a current habit.
  $spawnAudit = Join-Path $PSScriptRoot 'agent_spawn_audit.py'
  if ($appNamePython -and (Test-Path -LiteralPath $spawnAudit -PathType Leaf)) {
    $prevEapS = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $bgSpawn = Receive-UabsDoctorProbe 'spawn-audit' ($appNamePython + '|' + $spawnAudit)
    if ($bgSpawn) { $spawnJson = @($bgSpawn.StdoutLines) -join "`n" }
    else { $spawnJson = @(& $appNamePython $spawnAudit '--json' '--days' '7' '--max' '40' 2>$null) -join "`n" }
    $ErrorActionPreference = $prevEapS
    try { $spawn = $spawnJson | ConvertFrom-Json } catch { $spawn = $null }
    if ($spawn) {
      $famText = @($spawn.spawns.PSObject.Properties | ForEach-Object {
        $_.Name + ' (' + (@($_.Value.PSObject.Properties | ForEach-Object { $_.Name + ' ' + $_.Value }) -join ', ') + ')' }) -join '; '
      if (-not $famText) { $famText = 'no subagent spawns' }
      Write-UabsInfo ('Claude subagent spawns, last 7 days over ' + $spawn.files_read + ' session log(s): ' + $famText)
      if ([int]$spawn.violation_total -gt 0) {
        $vText = @($spawn.violations.PSObject.Properties | ForEach-Object { $_.Name + ' ' + $_.Value }) -join ', '
        $topText = @($spawn.top_offenders | ForEach-Object { $_.project + ' (' + $_.count + ')' }) -join ', '
        $routingSince = 0
        $implLive = Join-Path $claudeHome 'agents\implementer.md'
        if (Test-Path -LiteralPath $implLive -PathType Leaf) {
          $routingSince = ([DateTimeOffset](Get-Item -LiteralPath $implLive).LastWriteTimeUtc).ToUnixTimeSeconds()
        }
        if ($routingSince -and [double]$spawn.last_violation_epoch -lt $routingSince) {
          Write-UabsInfo ('Routing warnings ' + $vText + ' all predate the installed routing text (newest ' + $spawn.last_violation + '); none since.')
        } else {
          Warn ('Same-tier, untiered or lower-tier subagent spawns: ' + $vText + ' (newest ' + $spawn.last_violation + '; top: ' + $topText + '). Each re-reads every file on your own model or hands Opus work to a weaker tier: an Opus chat builds and plans inline, Opus work never goes to worker/researcher/Explore/runner, and every spawn names a tier. The agent-route hook warns at spawn time.')
        }
      }
    }
  }
  # Usage economy from the same logs (claude_context_audit.py): every request
  # re-reads the whole context, so the compaction window and the fixed baseline
  # decide most of the usage. Only the window is a setting, so only it warns;
  # the measurements are information.
  $ctxAudit = Join-Path $PSScriptRoot 'claude_context_audit.py'
  if ($appNamePython -and (Test-Path -LiteralPath $ctxAudit -PathType Leaf)) {
    $prevEapC = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $bgCtx = Receive-UabsDoctorProbe 'ctx-audit' ($appNamePython + '|' + $ctxAudit)
    # Information only: a probe that ran out of time on a busy PC is not started a second time.
    $ctxJson = if ($bgCtx) { @($bgCtx.StdoutLines) -join "`n" } else { '' }
    $ErrorActionPreference = $prevEapC
    try { $ctxReport = $ctxJson | ConvertFrom-Json } catch { $ctxReport = $null }
    if ($ctxReport) {
      foreach ($w in @($ctxReport.compaction_window.warnings)) {
        if ($w) { Warn ('Claude compaction window: ' + $w + '. Run /autocompact auto in Claude Code, or remove the key from settings.json.') }
      }
      $ctxMain = $ctxReport.context.main
      if ($ctxMain) {
        $ctxShare = $ctxReport.load_share_pct
        $ctxBase = @($ctxReport.baseline_first_request.PSObject.Properties | ForEach-Object { $_.Name + ' ' + [int]([double]$_.Value.median / 1000) + 'k' }) -join ', '
        Write-UabsInfo ('Claude usage, last 7 days (' + $ctxReport.files + ' newest of ' + $ctxReport.files_in_window + ' logs): median request context ' + [int]([double]$ctxMain.median / 1000) + 'k (' + $ctxMain.over_400k_pct +
          '% of re-read tokens above 400k); load: cache reads ' + $ctxShare.cache_read + '%, writes ' + $ctxShare.cache_write + '%, output ' +
          $ctxShare.output + '%, advisor ' + $ctxShare.advisor + '%; first-request baseline ' + $ctxBase + '. Details: python TOOLS\claude_context_audit.py')
      }
    }
  }
  $attrCheck = Join-Path $PSScriptRoot 'claude_settings_defaults.py'
  if ($appNamePython -and (Test-Path -LiteralPath $attrCheck -PathType Leaf)) {
    $prevEapT = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $attrLines = @(& $appNamePython $attrCheck '--check' '--settings' (Join-Path $claudeHome 'settings.json') 2>$null | ForEach-Object { [string]$_ })
    $attrExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEapT
    if ($attrExit -eq 0) { Write-UabsOk 'Claude attribution off (no co-author trailer, PR footer or session URL)' }
    elseif ($attrLines.Count) { foreach ($attrLine in $attrLines) { Warn $attrLine } }   # each line says what to do
    else { Warn 'Claude settings check gave no answer: python TOOLS\claude_settings_defaults.py --check' }
  }
  # The main model and advisor are the user's choice and are never written
  # here. Claude Code silently ignores an advisor ranked below the main model,
  # so say so instead of letting a setting look active.
  # Claude Code 2.1.354 is the release that puts Opus 5.6 and Sonnet 5.6 on the
  # opus/sonnet aliases; an older CLI resolves the same agent tiers to 5.5.
  $claudeBin = $null
  $claudeCmd = Get-Command claude -ErrorAction SilentlyContinue
  if ($claudeCmd) { $claudeBin = $claudeCmd.Source }
  elseif (Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.local\bin\claude.exe') -PathType Leaf) {
    $claudeBin = Join-Path $env:USERPROFILE '.local\bin\claude.exe'
  }
  $claudeVer = $null
  if ($claudeBin) {
    try {
      $vText = (& $claudeBin '--version' 2>$null | Out-String)
      $vm = [regex]::Match($vText, '(\d+)\.(\d+)\.(\d+)')
      if ($vm.Success) {
        $claudeVer = [version]($vm.Groups[1].Value + '.' + $vm.Groups[2].Value + '.' + $vm.Groups[3].Value)
        if ($claudeVer -lt [version]'2.1.354') {
          Warn ('Claude Code ' + $claudeVer + ' is older than 2.1.354: the opus/sonnet aliases still resolve to the 5.5 models, so the agent tiers run a generation behind. Run: claude update')
        } else {
          Write-UabsOk ('Claude Code ' + $claudeVer + ': opus/sonnet aliases resolve to Opus 5.6 / Sonnet 5.6')
        }
      }
    } catch { }
  }
  $claudeSettings = Join-Path $claudeHome 'settings.json'
  if (Test-Path -LiteralPath $claudeSettings -PathType Leaf) {
    try {
      $cs = [IO.File]::ReadAllText($claudeSettings) | ConvertFrom-Json
      $rank = { param($m) $m = [string]$m; if ($m -match 'fable') { 4 } elseif ($m -match 'opus|best') { 3 } elseif ($m -match 'sonnet') { 2 } elseif ($m -match 'haiku') { 1 } else { 0 } }
      $mainModel = [string]$cs.model; $advisor = [string]$cs.advisorModel
      $line = 'Claude chats start on ' + $(if ($mainModel) { $mainModel } else { 'the account default' }) +
              $(if ($cs.effortLevel) { ' at ' + $cs.effortLevel } else { '' }) + $(if ($advisor) { ', advisor ' + $advisor } else { ', no advisor' })
      # Effort is kept per model version: a new version starts at its own default and
      # ignores the plain effortLevel. `/effort status` answers without a model turn.
      if ($cs.effortLevel -and $claudeBin -and $claudeVer -ge [version]'2.1.354') {
        $levels = @('low', 'medium', 'high', 'xhigh', 'max')
        $effortArgs = @('-p', '/effort status', '--no-session-persistence', '--strict-mcp-config', '--output-format', 'json')
        if ($mainModel) { $effortArgs += @('--model', $mainModel) }
        $effortRun = Receive-UabsBackgroundProcess -Handle (Start-UabsBackgroundProcess -Exe $claudeBin -ArgList $effortArgs -WorkingDirectory $env:USERPROFILE) -TimeoutSeconds 30
        $effortNow = ''
        if ($effortRun) { try { $effortNow = [string]($effortRun.Stdout | ConvertFrom-Json).result } catch { } }
        $effortHit = [regex]::Match($effortNow, '(?i)(?:currently|level:)\s+(low|medium|high|xhigh|max)\b')
        if ($effortHit.Success -and $levels.IndexOf($effortHit.Groups[1].Value.ToLowerInvariant()) -lt $levels.IndexOf([string]$cs.effortLevel)) {
          Warn ('Claude Code runs ' + $(if ($mainModel) { $mainModel } else { 'its default model' }) + ' at ' + $effortHit.Groups[1].Value + ' effort, while settings.json asks for ' + $cs.effortLevel + ': every new model version starts at its own default. In a chat on that model run /effort ' + $cs.effortLevel + ' once.')
        }
      }
      $keepAdvisor = [string]$env:CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR
      if ($cs.env -and $cs.env.CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR) { $keepAdvisor = [string]$cs.env.CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR }
      if ($advisor -and $keepAdvisor -ne '1') {
        Warn ('Claude Code switches the advisor (' + $advisor + ') off on 2027-01-05. To keep it, add CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR = "1" under env in settings.json; otherwise remove advisorModel and run hard work on the stronger model itself.')
      }
      $mr = & $rank $mainModel; $ar = & $rank $advisor
      if ($mainModel -match 'fable' -or $advisor -match 'fable') {
        Write-UabsInfo ($line + '. Fable 5.2 is retired from the bundle routing: Opus 5.6 scores higher on the Artificial Analysis Intelligence Index (65 vs 62) at half the list price ($4/$20 vs $8/$40).')
      } elseif ($advisor -and $mr -and $ar -and $ar -lt $mr) {
        Warn ($line + '. Claude Code does not apply an advisor ranked below the main model, so this advisor is ignored; set it to the same model or a stronger one, or remove it.')
      } elseif ($advisor -and $mr -and $ar -eq $mr) {
        Write-UabsInfo ($line + '. An advisor on the same model re-reads the whole chat on every call and adds little; it pays when the main model is weaker.')
      } else { Write-UabsInfo ($line + '.') }
    } catch { Write-UabsInfo 'Claude settings.json could not be read for the model summary.' }
  }
}

# Hermes hook approvals must match the installed scripts, or Hermes warns
# "script modified since approval" on every hook fire.
$approvalScript = Join-Path $PSScriptRoot 'hooks\hermes_approvals.py'
if ($appNamePython -and (Test-Path -LiteralPath $approvalScript -PathType Leaf) -and (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'hermes'))) {
  $prevEapH = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $approvalCheck = @(& $appNamePython $approvalScript '--check' 2>$null)
  $approvalExit = $LASTEXITCODE
  $ErrorActionPreference = $prevEapH
  if ($approvalExit -eq 0) { Write-UabsOk 'Hermes hook approvals match the installed hook scripts' }
  else { Warn ('Hermes hook approvals are stale (' + (($approvalCheck | Select-Object -Last 1) -join '') + '). Run: python TOOLS\hooks\hermes_approvals.py --refresh') }
}

# Hermes cuts the middle out of a context file longer than its per-model cap:
# max(20,000, window tokens x 4 x 0.06) characters unless context_file_max_chars
# is pinned (hermes-agent agent/prompt_builder.py). A pinned small window, the
# local-model case, can therefore drop contract sections without an error.
$hermesHomeForSoul = Join-Path $env:LOCALAPPDATA 'hermes'
if (Test-Path -LiteralPath $hermesHomeForSoul -PathType Container) {
  $soulHomes = @($hermesHomeForSoul)
  $profilesRoot = Join-Path $hermesHomeForSoul 'profiles'
  if (Test-Path -LiteralPath $profilesRoot -PathType Container) {
    $soulHomes += @(Get-ChildItem -LiteralPath $profilesRoot -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
  }
  $soulCut = @()
  foreach ($soulHome in $soulHomes) {
    $soulFile = Join-Path $soulHome 'SOUL.md'
    $soulConfig = Join-Path $soulHome 'config.yaml'
    if (-not (Test-Path -LiteralPath $soulFile -PathType Leaf) -or -not (Test-Path -LiteralPath $soulConfig -PathType Leaf)) { continue }
    try {
      $soulChars = ([IO.File]::ReadAllText($soulFile)).Length
      $soulYaml = [IO.File]::ReadAllText($soulConfig)
    } catch { continue }
    if ($soulYaml -match '(?m)^context_file_max_chars:\s*(\d+)') { $soulCap = [int]$Matches[1] }
    elseif ($soulYaml -match '(?m)^\s+context_length:\s*(\d+)') { $soulCap = [Math]::Max(20000, [int]([double]$Matches[1] * 4 * 0.06)) }
    else { continue }  # window comes from model metadata at run time; not knowable here
    if ($soulChars -gt $soulCap) { $soulCut += ('{0} ({1:N0} chars, cap {2:N0})' -f (Split-Path -Leaf $soulHome), $soulChars, $soulCap) }
  }
  if ($soulCut.Count) {
    Warn ('Hermes will cut the middle out of SOUL.md for: ' + ($soulCut -join '; ') + '. Pin a larger window for that model or run `hermes config set context_file_max_chars <chars>` in that profile.')
  } else { Write-UabsOk 'Hermes SOUL.md fits the context-file cap wherever the window is pinned' }
}

# A machine map imported into Hermes memory is frozen and repeated to every profile.
$hermesMemoryIssues = @()
$hermesMemoryScript = Join-Path $PSScriptRoot 'hermes_memory.py'
$hermesMemoryHome = Join-Path $env:LOCALAPPDATA 'hermes'
if ($appNamePython -and (Test-Path -LiteralPath $hermesMemoryScript -PathType Leaf) -and (Test-Path -LiteralPath $hermesMemoryHome)) {
  $prevEapM = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $hermesMemoryJson = @(& $appNamePython $hermesMemoryScript '--home' $hermesMemoryHome '--json' 2>$null) -join "`n"
  $ErrorActionPreference = $prevEapM
  try { $hermesMemoryReport = $hermesMemoryJson | ConvertFrom-Json } catch { $hermesMemoryReport = $null }
  if ($hermesMemoryReport -and $hermesMemoryReport.affected) {
    $hermesMemoryIssues = @($hermesMemoryReport.files | Where-Object { $_.imported } | ForEach-Object { $_.path })
    Warn ('{0} Hermes memory file(s) hold a frozen copy of bundle instructions or the machine map (retired wording and old paths repeated to every session). Run `python TOOLS\hermes_memory.py --fix` in the bundle; a backup is written beside each file.' -f $hermesMemoryIssues.Count)
  }
}

# Domain skill families (Roblox specialists, Unity, Replica) belong in Claude's
# listing by name only; their full descriptions cost tokens on every request.
$skillScopePending = 0
$contextBudgetScript = Join-Path $PSScriptRoot 'context_budget.py'
if ($appNamePython -and (Test-Path -LiteralPath $contextBudgetScript -PathType Leaf)) {
  $prevEapCb = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $cbJson = @(& $appNamePython $contextBudgetScript '--installed' '--json' 2>$null) -join "`n"
  $ErrorActionPreference = $prevEapCb
  try { $cbReport = $cbJson | ConvertFrom-Json } catch { $cbReport = $null }
  if ($cbReport) {
    foreach ($cbErr in @($cbReport.errors)) { Err ([string]$cbErr) }
    foreach ($cbWarn in @($cbReport.warnings)) { Write-UabsInfo ('context budget: ' + [string]$cbWarn) }
    if (-not @($cbReport.errors).Count) {
      Write-UabsOk ('Context budget: {0} canonical skills ({1} tier-1 desc chars); all installed instruction files within hard caps' -f $cbReport.skills.count, $cbReport.skills.total_desc_chars)
    }
  }
}
$skillScopeScript = Join-Path $PSScriptRoot 'skill_scope.py'
if ($appNamePython -and (Test-Path -LiteralPath $skillScopeScript -PathType Leaf)) {
  $prevEapS = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $skillScopeJson = @(& $appNamePython $skillScopeScript '--provider' 'claude' '--json' 2>$null) -join "`n"
  $ErrorActionPreference = $prevEapS
  try { $skillScope = $skillScopeJson | ConvertFrom-Json } catch { $skillScope = $null }
  $claudeScope = if ($skillScope) { @($skillScope.providers | Where-Object { $_.provider -eq 'claude' }) | Select-Object -First 1 } else { $null }
  if ($claudeScope -and $claudeScope.add) { $skillScopePending = @($claudeScope.add.PSObject.Properties).Count }
  if ($claudeScope -and -not $skillScope.opted_out -and $skillScopePending) {
    if ($skillScopePending) { Warn ('{0} domain skill(s) still list their full description in Claude (~{1} -> ~{2} chars per request). Run `python TOOLS\skill_scope.py --fix` in the bundle.' -f $skillScopePending, $claudeScope.listing_chars, $claudeScope.listing_chars_after) }
  } elseif ($claudeScope) {
    Write-UabsOk ('Claude skill listing ~{0} chars ({1} skills; domain families by name only)' -f $claudeScope.listing_chars_after, $claudeScope.skills)
  }
}

# A code graph keeps answering after its project folder is moved or renamed, or after
# the code moves on, and nothing in a query result says so. Report it and name the
# repair command; the doctor itself never re-indexes.
$staleGraphRoots = @()
$graphScript = Join-Path $PSScriptRoot 'graph_roots.py'
$graphPython = Get-UabsPythonExecutable
if ($graphPython -and (Test-Path -LiteralPath $graphScript -PathType Leaf)) {
  $prevEapG = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $graphJson = @(& $graphPython $graphScript '--json' 2>$null) -join "`n"
  $ErrorActionPreference = $prevEapG
  try { $graphReport = $graphJson | ConvertFrom-Json } catch { $graphReport = $null }
  if ($graphReport -and $graphReport.available) {
    $graphRepair = 'Run `python TOOLS\graph_roots.py --refresh` in the bundle.'
    foreach ($row in @($graphReport.projects | Where-Object { -not $_.exists })) {
      if ($row.moved_to) {
        $graphFix = if ($row.repair_blocked) { '--refresh will not index it there: ' + $row.repair_blocked + '.' } else { $graphRepair }
        Warn ("code graph '{0}' points at a folder that is gone: {1}; the project is now at {2}. {3}" -f $row.name, $row.root, $row.moved_to, $graphFix)
        $graphKind = 'moved'
      } else {
        $graphCands = @($row.candidates | Where-Object { $_ })
        $graphWhy = if ($graphCands.Count -gt 1) { ('{0} checkouts carry its name ({1}), so none is chosen' -f $graphCands.Count, ($graphCands -join '; ')) } else { 'no checkout with its name is under the declared tool roots' }
        Warn ("code graph '{0}' points at a folder that is gone: {1}; {2}." -f $row.name, $row.root, $graphWhy)
        $graphKind = 'missing'
      }
      $staleGraphRoots += [ordered]@{ kind = $graphKind; name = $row.name; root = $row.root; moved_to = $row.moved_to }
    }
    $graphBehind = @($graphReport.projects | Where-Object { $_.exists -and $null -ne $_.behind_seconds })
    $graphFixable = @($graphBehind | Where-Object { -not $_.repair_blocked })
    if ($graphFixable.Count) {
      $graphBehindList = @($graphFixable | ForEach-Object { '{0} ({1}d)' -f $_.name, [math]::Round($_.behind_seconds / 86400, 1) }) -join ', '
      Warn ('{0} code graph(s) are older than the newest commit in their root: {1}. Run `python TOOLS\graph_roots.py --refresh --stale` in the bundle.' -f $graphFixable.Count, $graphBehindList)
    }
    foreach ($row in @($graphBehind | Where-Object { $_.repair_blocked })) {
      Warn ("code graph '{0}' is {1}d older than the newest commit in {2}, and --refresh will not index it there: {3}." -f $row.name, [math]::Round($row.behind_seconds / 86400, 1), $row.root, $row.repair_blocked)
    }
    foreach ($row in $graphBehind) { $staleGraphRoots += [ordered]@{ kind = 'stale'; name = $row.name; root = $row.root; behind_seconds = $row.behind_seconds; repair_blocked = $row.repair_blocked } }
    foreach ($row in @($graphReport.projects | Where-Object { $_.exists -and $_.stale_error })) {
      Warn ("code graph '{0}' was not checked against its code: {1}" -f $row.name, $row.stale_error)
      $staleGraphRoots += [ordered]@{ kind = 'unchecked'; name = $row.name; root = $row.root }
    }
    foreach ($owner in @($graphReport.unindexed | Where-Object { $_ -and $_.checkout })) {
      $graphFix = if ($owner.repair_blocked) { '--refresh will not index it there: ' + $owner.repair_blocked + '.' } else { $graphRepair }
      Warn ("owner '{0}' has a source checkout ({1}) and no code graph. {2}" -f $owner.id, $owner.checkout, $graphFix)
      $staleGraphRoots += [ordered]@{ kind = 'unindexed'; name = $owner.name; root = $owner.checkout }
    }
  }
}
# Blender's MCP addon is the editor side of the engine-blender profile: without
# it the pinned server starts but reaches no scene, and chats fall back to raw
# scripts without saying so. Warn only - installing the addon (uvx install-addon)
# and enabling it in Blender are editor-side steps the doctor must not fake.
$blenderBase = Join-Path $env:APPDATA 'Blender Foundation\Blender'
if (Test-Path -LiteralPath $blenderBase -PathType Container) {
  $blenderAddonRoots = @()
  if ($env:BLENDER_USER_ADDONS) { $blenderAddonRoots += $env:BLENDER_USER_ADDONS }
  if ($env:BLENDERMCP_ADDONS_DIR) { $blenderAddonRoots += $env:BLENDERMCP_ADDONS_DIR }
  foreach ($vdir in @(Get-ChildItem -LiteralPath $blenderBase -Directory -ErrorAction SilentlyContinue)) {
    $blenderAddonRoots += (Join-Path $vdir.FullName 'scripts\addons')
    $blenderAddonRoots += (Join-Path $vdir.FullName 'extensions\user_default')
  }
  $blenderAddonFound = $false
  foreach ($aroot in $blenderAddonRoots) {
    if (Test-Path -LiteralPath (Join-Path $aroot 'blender_mcp.py') -PathType Leaf) { $blenderAddonFound = $true; break }
  }
  if (-not $blenderAddonFound) {
    $blenderPin = ($catalog.components | Where-Object { $_.id -eq 'blender-mcp' } | Select-Object -First 1).version
    Warn ("Blender MCP addon not found under {0}: live Blender control (engine-blender profile) cannot connect to a scene. Run 'uvx mcp-for-blender@{1} install-addon --addons-dir <Blender user folder>\<version>\scripts\addons', then enable Interface: MCP for Blender in Blender." -f $blenderBase, $blenderPin)
  }
}
# Upstream watch (TOOLS/upstream_watch.py): one informational row from its cache.
# Pending updates are the owners' work, so they never fail the doctor; an old cache
# or a forge that declares no upstreams.json is a warning.
$upstreamWatch = $null
$watchCache = $env:UABS_UPSTREAM_CACHE
if (-not $watchCache) { $watchCache = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\state\upstream-watch.json' }
if (Test-Path -LiteralPath $watchCache -PathType Leaf) {
  try {
    $watchDoc = [IO.File]::ReadAllText($watchCache) | ConvertFrom-Json
    $watchRows = @($watchDoc.rows)
    $watchPending = @($watchRows | Where-Object { $_.status -eq 'pending' }).Count
    $watchUnknown = @($watchRows | Where-Object { $_.status -eq 'unknown' }).Count
    $watchUndeclared = @($watchDoc.undeclared | Where-Object { $_ })
    $watchEpoch = [double]$watchDoc.scanned_at
    $watchNow = ([DateTimeOffset]::UtcNow).ToUnixTimeSeconds()
    $watchAgeDays = [math]::Round(($watchNow - $watchEpoch) / 86400, 1)
    $watchUndeclaredText = 'none'
    if ($watchUndeclared.Count) { $watchUndeclaredText = $watchUndeclared -join ', ' }
    $upstreamWatch = [ordered]@{ pending = $watchPending; unknown = $watchUnknown; undeclared = @($watchUndeclared); age_days = $watchAgeDays }
    Write-UabsInfo ('Upstream watch: {0} pending, {1} unknown, undeclared forges: {2}; cache {3} day(s) old (python TOOLS\upstream_watch.py report)' -f $watchPending, $watchUnknown, $watchUndeclaredText, $watchAgeDays)
    if ($watchAgeDays -gt 7) { Warn ('Upstream watch cache is {0} days old; run: python TOOLS\upstream_watch.py scan' -f $watchAgeDays) }
    if ($watchUndeclared.Count) { Warn ('Upstream watch: {0} forge(s) declare no upstreams.json, so their dependencies are not watched: {1}' -f $watchUndeclared.Count, $watchUndeclaredText) }
  } catch {
    Warn ('Upstream watch cache unreadable: ' + $_.Exception.Message)
  }
} else {
  Write-UabsInfo 'Upstream watch: no scan yet (the prompt hook starts one; or run python TOOLS\upstream_watch.py scan)'
}
# Companion forge skill drift and registered forge MCP smoke (TOOLS/check_companion_health.py).
$companionSkillDrift = @()
$companionMcpSmoke = @()
$companionHealthScript = Join-Path $PSScriptRoot 'check_companion_health.py'
if ($appNamePython -and (Test-Path -LiteralPath $companionHealthScript -PathType Leaf)) {
  $prevEapCh = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $bgCh = Receive-UabsDoctorProbe 'companion-health' ($appNamePython + '|' + $companionHealthScript)
  if ($bgCh) { $chJson = @($bgCh.StdoutLines) -join "`n" }
  else { $chJson = @(& $appNamePython $companionHealthScript '--json' '--timeout' '25' 2>$null) -join "`n" }
  $ErrorActionPreference = $prevEapCh
  try { $chReport = $chJson | ConvertFrom-Json } catch { $chReport = $null }
  if ($chReport) {
    $companionSkillDrift = @($chReport.skill_drift)
    $companionMcpSmoke = @($chReport.mcp_smoke)
    foreach ($d in $companionSkillDrift) {
      Warn ("Companion skill drift: {0}/{1} in {2} differs from forge source ({3} != {4}). Re-run that forge's installer." -f $d.companion, $d.skill, $d.provider, $d.installed_sha256, $d.source_sha256)
    }
    foreach ($m in $companionMcpSmoke) {
      if ($m.ok) { Write-UabsOk ("Companion MCP smoke: {0}/{1} ({2}) OK ({3} tools)" -f $m.companion, $m.server, $m.provider, $m.tool_count) }
      else { Warn ("Companion MCP smoke failed: {0}/{1} ({2}): {3}" -f $m.companion, $m.server, $m.provider, $m.reason) }
    }
    if (-not $companionSkillDrift.Count -and -not $companionMcpSmoke.Count) {
      Write-UabsOk ("Companion health: {0} forge(s) checked, 0 skill drift, 0 registered forge MCPs" -f $chReport.companions_checked)
    }
  }
}
# A prefetched probe whose check was not reached (a skipped branch) is stopped,
# never left running after the doctor.
foreach ($bgLeft in @($script:DoctorBg.Values)) {
  try { if ($bgLeft.Handle -and -not $bgLeft.Handle.Process.HasExited) { $bgLeft.Handle.Process.Kill() } } catch { }
}
$report=[ordered]@{version=$packBare;checked_utc=[DateTime]::UtcNow.ToString('o');errors=@($errors);warnings=@($warnings);reverse_this=$reverseHealth;rtk_runtime=$rtkRuntime;capability_states=@($capabilityStates);hermes_tool_budgets=@($hermesBudgets);hermes_plugin_issues=@($hermesPluginIssues);hermes_discouraged_plugin_issues=@($hermesDiscouragedPluginIssues);hermes_hook_issues=@($hermesHookIssues);codex_skill_index=$script:codexSkillIndex;ai_autostarts=@($autostartReport);hook_misdirection=@($hookMisdirection);shadowed_tools=@($shadowReport)}
$report['result'] = if ($errors.Count) { 'FAIL' } else { 'PASS' }
$reportPath=Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\installed-state-doctor.json'
$report['grok_hook_issues'] = @($grokHookIssues)
$report['claude_agent_issues'] = @($agentIssues)
$report['codex_hook_issues'] = @($codexHookIssues)
$report['mcp_launch_path_issues'] = @($mcpPathIssues)
$report['broken_npx_caches'] = @($brokenNpxCaches)
$report['companion_skill_drift'] = @($companionSkillDrift)
$report['companion_mcp_smoke'] = @($companionMcpSmoke)
$report['toolbox_duplicate_mcp'] = @($toolboxDuplicates)
$report['stale_graph_roots'] = @($staleGraphRoots)
$report['dead_path_entries'] = @($deadPathEntries)
$report['app_name_issues'] = @($appNameIssues)
$report['hermes_memory_issues'] = @($hermesMemoryIssues)
$report['skill_scope_pending'] = $skillScopePending
$report['upstream_watch'] = $upstreamWatch
$enc=New-Object System.Text.UTF8Encoding($false); [IO.File]::WriteAllText($reportPath,($report|ConvertTo-Json -Depth 8),$enc)
if($errors.Count){Write-UabsBad ("Installed-state doctor FAIL ($($errors.Count) error(s)). Report: $reportPath");exit 1}
Write-UabsOk ("Installed-state doctor PASS. Report: $reportPath")
exit 0
