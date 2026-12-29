<#
.SYNOPSIS
  Normalize Hermes into default, code, roblox, skyrim, creative and phase profiles.
  An existing externally installed rimworld profile also receives core updates.

.DESCRIPTION
  Default:  context7, headroom, toolbox (the toolbox starts every other task
            server on demand); github too where the gh CLI is not signed in
  Code:     default + codebase-memory-mcp
  Roblox:   default + Roblox Studio's official MCP
  Skyrim:   default + houseCARL
  Creative: default + Blender MCP and MCP for Unity (engine work)
  Phases:   blender, unity, godot, web; each adds only its available tools

  User preferences are preserved; owned MCP wiring, missing aliases/plugins and
  exact retired bundle defaults are reconciled. Before the first write, config
  bytes are copied to a timestamped rollback directory. A failed verification
  restores those bytes and removes profiles created by the failed run.
  A specialist profile is created only when its local capability is installed.

.PARAMETER Apply
  Perform the migration. Without this switch, print the plan only.

.PARAMETER WithForgeCompatibility
  Explicitly add Skyrim Forge to the skyrim profile and RobloxForge to the
  roblox profile. The default migration keeps both installed but disconnected.
#>
[CmdletBinding()]
param(
  [switch]$Apply,
  [switch]$WithForgeCompatibility,
  # How much of houseCARL to register in the skyrim profile: Full is every tool,
  # Lean (default) leaves out a few authoring tools with very large schemas,
  # ReadOnly keeps only tools that change nothing.
  # Hermes enforces mcp_servers.<name>.tools.include/exclude at REGISTRATION,
  # so a filtered tool's schema never reaches the model. The sets and their
  # measured sizes live in BUNDLED-TOOLS/CATALOG.json, not here.
  [ValidateSet('Full', 'Lean', 'ReadOnly')]
  [string]$SkyrimToolset = 'Lean',
  [string]$HermesHome,
  [string]$HermesExe,
  [switch]$DeferLiveGateway
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'UABS-Common.ps1')
. (Join-Path $PSScriptRoot 'UABS-Mcp-Write.ps1')
# The GitHub-vs-gh rule and the park store are shared with Set-McpProfile.ps1.
. ([IO.Path]::Combine($PSScriptRoot, 'UABS-Mcp-Park.ps1'))

if (-not $HermesHome) {
  $HermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
}
$HermesHome = [IO.Path]::GetFullPath($HermesHome)
# Hermes desktop exports HERMES_HOME as the ACTIVE PROFILE for everything it
# launches. Run from inside an AI session, this script would then treat
# profiles\<name> as the whole home and create profiles inside a profile. The
# shared helper walks a profile-scoped path back to the real home; an explicit
# -HermesHome that is already a root passes through unchanged.
$HermesHome = Get-UabsHermesHomeRoot $HermesHome

if (-not $HermesExe) {
  # Get-UabsHermesExecutable also finds a hermes.cmd/alias on PATH, which is how
  # the Microsoft Store (MSIX) build exposes its launcher (no bin\hermes.exe).
  $HermesExe = Get-UabsHermesExecutable
}
if (-not $HermesExe -or -not (Test-Path -LiteralPath $HermesExe -PathType Leaf)) {
  throw "Hermes executable not found. Pass -HermesExe and -HermesHome explicitly."
}
if (-not (Test-Path -LiteralPath (Join-Path $HermesHome 'config.yaml') -PathType Leaf)) {
  throw "Hermes config not found at $HermesHome\config.yaml"
}

$savedHermesHome = $env:HERMES_HOME
$env:HERMES_HOME = $HermesHome
$script:Plan = New-Object System.Collections.Generic.List[object]
$script:Snapshots = New-Object System.Collections.Generic.List[object]
$script:CreatedProfiles = New-Object System.Collections.Generic.List[string]
$script:Ledger = [ordered]@{
  kept = New-Object System.Collections.Generic.List[string]
  migrated = New-Object System.Collections.Generic.List[string]
  removed = New-Object System.Collections.Generic.List[string]
  newly_created = New-Object System.Collections.Generic.List[string]
  untouched = New-Object System.Collections.Generic.List[string]
}

function Add-UabsLedger([string]$Kind, [string]$Text) {
  if (-not $script:Ledger.Contains($Kind)) { throw "Unknown ledger kind: $Kind" }
  if (-not $script:Ledger[$Kind].Contains($Text)) { [void]$script:Ledger[$Kind].Add($Text) }
}

function ConvertTo-UabsPlain($Value) {
  if ($null -eq $Value) { return $null }
  if ($Value -is [System.Collections.IDictionary]) {
    $out = @{}
    foreach ($key in $Value.Keys) { $out[[string]$key] = ConvertTo-UabsPlain $Value[$key] }
    return $out
  }
  if ($Value -is [System.Management.Automation.PSCustomObject]) {
    $out = @{}
    foreach ($property in $Value.PSObject.Properties) { $out[$property.Name] = ConvertTo-UabsPlain $property.Value }
    return $out
  }
  if ($Value -is [string] -or $Value.GetType().IsValueType) { return $Value }
  if ($Value -is [System.Collections.IEnumerable]) {
    $items = @(foreach ($item in $Value) { ConvertTo-UabsPlain $item })
    return ,$items
  }
  return $Value
}

function Copy-UabsValue($Value) {
  return ConvertTo-UabsPlain ((ConvertTo-Json -InputObject $Value -Depth 20 -Compress) | ConvertFrom-Json)
}

function Test-UabsValueEqual($Left, $Right) {
  return ((ConvertTo-Json -InputObject $Left -Depth 20 -Compress) -ceq
          (ConvertTo-Json -InputObject $Right -Depth 20 -Compress))
}

function Invoke-UabsHermes([string[]]$Arguments, [switch]$AllowMissing) {
  Write-Verbose ("hermes " + ($Arguments -join ' '))
  # PS 5.1 wraps native stderr in ErrorRecords; warnings are not exit failures.
  $previousPreference = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $output = @(& $HermesExe @Arguments 2>&1)
    $code = $LASTEXITCODE
  } finally { $ErrorActionPreference = $previousPreference }
  if ($code -ne 0 -and -not $AllowMissing) {
    throw "Hermes command failed ($code): hermes $($Arguments -join ' ')`n$($output -join [Environment]::NewLine)"
  }
  return @{ Code = $code; Output = $output }
}

# Every key this migration reads, fetched once per profile in ONE Python process
# through Hermes' own load_config - the API the writes below already use.
# Measured 2026-10-20: `hermes config get` costs ~4.2 s per call, and seven keys
# across ten profiles were ~100 s of a five-minute install that changed nothing;
# load_config costs ~0.6 s per profile. It also returns real values: `config
# get` masks credential-shaped fields (Hermes #84106) and the MCP map read here
# is written back whole, so a token in an MCP env/header would have been
# replaced by its mask.
$script:UabsHermesReadKeys = @('mcp_servers', 'fallback_providers', 'plugins.enabled', 'plugins.disabled', 'model', 'model.aliases', 'auxiliary.vision', 'auxiliary.compression', 'delegation', 'moa', 'uabs.moa_vendor_default')
$script:UabsHermesReadCache = @{}
$script:UabsHermesReadScript = @'
import json, os, sys
from hermes_cli import config as hc
cfg = hc.load_config()
missing = getattr(hc, "_MISSING", object())
def get(key):
    if key == 'uabs.moa_vendor_default':
        # Compare every setting before granting permission to rewrite presets.
        return 'moa' in cfg and cfg['moa'] == hc.DEFAULT_CONFIG.get('moa')
    if hasattr(hc, "_get_nested"):
        return hc._get_nested(cfg, key)
    node = cfg
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return missing
        node = node[part]
    return node
out = {}
for key in json.loads(os.environ["UABS_HERMES_READ_KEYS"]):
    value = get(key)
    if value is not missing:
        out[key] = json.dumps(value, ensure_ascii=True)
sys.stdout.write(json.dumps(out, ensure_ascii=True) + "\n")
'@

function Invoke-UabsHermesConfigGet([string]$Profile, [string]$Key) {
  <# Drop-in for `hermes -p <profile> config get <key> --json` (same Code/Output
     shape; Code 1 = key not set or profile missing), served from the per-profile
     snapshot. Writes clear the snapshot, so a read after a write is live. #>
  if (-not $script:UabsHermesReadCache.ContainsKey($Profile)) {
    $profileHome = if ($Profile -eq 'default') { $HermesHome } else { Join-Path (Join-Path $HermesHome 'profiles') $Profile }
    $values = $null
    if ($Profile -eq 'default' -or (Test-Path -LiteralPath $profileHome -PathType Container)) {
      try {
        $lines = @(Invoke-UabsHermesConfig -Script $script:UabsHermesReadScript -EnvVars @{
          HERMES_HOME = $profileHome
          UABS_HERMES_READ_KEYS = (ConvertTo-Json -InputObject $script:UabsHermesReadKeys -Compress)
        })
      } catch { throw "Hermes config read failed for profile '$Profile': $($_.Exception.Message)" }
      $json = @($lines | ForEach-Object { [string]$_ } | Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
      if (-not $json) { throw "Hermes config read returned no JSON for profile '$Profile'." }
      $values = @{}
      foreach ($property in ($json | ConvertFrom-Json).PSObject.Properties) { $values[$property.Name] = [string]$property.Value }
    }
    $script:UabsHermesReadCache[$Profile] = $values
  }
  $values = $script:UabsHermesReadCache[$Profile]
  if ($values -and $values.ContainsKey($Key)) { return @{ Code = 0; Output = @($values[$Key]) } }
  return @{ Code = 1; Output = @() }
}

function Start-UabsHermesReadPrefetch {
  <# Fill the per-profile snapshot for the default home and every profile
     folder in ONE concurrent pass (each read starts Hermes' runtime, ~2-3 s;
     one at a time that was ~20 s of every install). Every read happens before
     the first write either way, and writes still clear the snapshot. A read
     that fails here is simply not cached: Invoke-UabsHermesConfigGet then
     repeats it one at a time and reports its error exactly as before. #>
  $targets = @('default') + @(Get-ChildItem -LiteralPath (Join-Path $HermesHome 'profiles') -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -notlike '.*' } | ForEach-Object { $_.Name })
  $keysJson = ConvertTo-Json -InputObject $script:UabsHermesReadKeys -Compress
  $jobs = foreach ($name in $targets) {
    $profileHome = if ($name -eq 'default') { $HermesHome } else { Join-Path (Join-Path $HermesHome 'profiles') $name }
    @{ Key = $name; Code = $script:UabsHermesReadScript; Env = @{ HERMES_HOME = $profileHome; UABS_HERMES_READ_KEYS = $keysJson } }
  }
  $results = @()
  try { $results = @(Invoke-UabsHermesPythonBatch -Jobs @($jobs) -HermesExe $HermesExe -Label 'hermes profile reads') } catch { return }
  foreach ($r in $results) {
    if (-not $r -or $r.ExitCode -ne 0) { continue }
    $json = @(([string]$r.Stdout) -split "`r?`n" | Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
    if (-not $json) { continue }
    try {
      $values = @{}
      foreach ($property in ($json | ConvertFrom-Json).PSObject.Properties) { $values[$property.Name] = [string]$property.Value }
      $script:UabsHermesReadCache[[string]$r.Key] = $values
    } catch { }
  }
}

function Get-UabsMcpMap([string]$Profile) {
  $result = Invoke-UabsHermesConfigGet $Profile 'mcp_servers'
  if ($result.Code -ne 0) { return @{} }
  $json = @($result.Output | ForEach-Object { [string]$_ } | Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
  if (-not $json) { throw "Hermes returned no JSON for profile '$Profile'." }
  $map = ConvertTo-UabsPlain ($json | ConvertFrom-Json)
  Write-Verbose ("$Profile MCP ids: " + (@($map.Keys) -join ', '))
  return $map
}

function Add-UabsPlan([string]$Kind, [string]$Profile, [string]$Id, [string]$Key, $Value, [string]$Detail) {
  [void]$script:Plan.Add([pscustomobject]@{
    Kind = $Kind; Profile = $Profile; Id = $Id; Key = $Key; Value = $Value; Detail = $Detail
  })
}

function Split-UabsLivePlan([object[]]$Plan) {
  <# What may be written while Hermes runs: MCP servers of profiles that exist. Hermes reads that
     map when a session starts, and the always-on servers are refreshed the same way. New
     profiles, plugin links and model settings wait: Hermes holds those in memory and would
     save its older copy back. #>
  $born = @($Plan | Where-Object { $_.Kind -eq 'CreateProfile' } | ForEach-Object { $_.Profile })
  $now = @($Plan | Where-Object { $_.Kind -in @('SetEntry', 'SetLeaf', 'RemoveLeaf', 'RemoveEntry') -and $born -notcontains $_.Profile })
  return @{ Now = $now; Later = @($Plan | Where-Object { $now -notcontains $_ }); Born = $born }
}

function Test-UabsServerFamily($Entry, [string]$Family) {
  if (-not $Entry) { return $false }
  $launch = Get-UabsEntryLaunch $Entry
  if (-not $launch.Trim()) { return $false }
  switch ($Family) {
    # Two servers other programs register; the bundle only gives them their profile.
    'roblox' { return $launch -match 'roblox' -and $launch -match 'studiomcp|mcp\.bat' }
    'rimworldforge' { return $launch -match 'rimworldforge' -and $launch -match 'mcp_server' }
    default { return (Test-UabsBundleLaunch -Server @{ id = $Family } -Launch $launch) }
  }
}

$script:UserServers = @{}

function Test-UabsUserServer([string]$Profile, [hashtable]$Map, [string]$Id, [string]$Family) {
  <# Did the user give this id to a server of their own? It stays as it is, and so does the rest of
     the plan. An entry that names nothing to start is damaged and is written again. #>
  if (-not $Map.ContainsKey($Id) -or -not $Family) { return $false }
  $launch = if ($Map[$Id]) { Get-UabsEntryLaunch $Map[$Id] } else { '' }
  if (-not $launch.Trim() -or (Test-UabsServerFamily $Map[$Id] $Family)) { return $false }
  $script:UserServers["$Profile|$Id"] = $true
  Add-UabsLedger 'untouched' "$Profile MCP '$Id' (your own server uses this id)"
  return $true
}

function Save-UabsHermesParked([object[]]$Items) {
  <# Exact copies of the default profile's task servers go to the shared park
     store (the toolbox starts them on demand from there) and are re-read and
     compared BEFORE the profile is rewritten without them. #>
  $store = Read-UabsParkStore
  $entries = @($store['entries'] | Where-Object {
    $old = $_
    -not (@($Items | Where-Object { $old['provider'] -eq 'Hermes' -and $old['id'] -eq $_.Id }).Count)
  })
  foreach ($item in $Items) {
    $rec = New-Object 'System.Collections.Generic.Dictionary[string,object]'
    $rec['provider'] = 'Hermes'; $rec['id'] = $item.Id; $rec['rule'] = $item.Rule
    $rec['style'] = 'hermes'; $rec['source'] = (Join-Path $HermesHome 'config.yaml')
    $rec['parked_utc'] = [DateTime]::UtcNow.ToString('o')
    $rec['definition'] = $item.Entry
    $rec['projects'] = @()
    $entries += $rec
  }
  $store['entries'] = $entries
  Save-UabsParkStore -Store $store
  $check = Read-UabsParkStore
  foreach ($item in $Items) {
    $saved = @($check['entries'] | Where-Object { $_['provider'] -eq 'Hermes' -and $_['id'] -eq $item.Id })
    if ($saved.Count -ne 1 -or (ConvertTo-UabsJsonText $saved[0]['definition'] -Compress) -cne (ConvertTo-UabsJsonText $item.Entry -Compress)) {
      throw "the saved copy of Hermes/$($item.Id) did not verify; nothing was removed"
    }
  }
}

function Ensure-UabsServer([string]$Profile, [hashtable]$Map, [string]$Id, [hashtable]$Desired, [string]$Family) {
  if (-not $Map.ContainsKey($Id)) {
    Add-UabsPlan -Kind 'SetEntry' -Profile $Profile -Id $Id -Key "mcp_servers.$Id" -Value $Desired -Detail 'missing required server'
    $Map[$Id] = Copy-UabsValue $Desired
    Add-UabsLedger 'newly_created' "$Profile MCP '$Id'"
    return
  }

  if (Test-UabsUserServer $Profile $Map $Id $Family) { return }
  $entry = $Map[$Id]
  $changed = $false
  foreach ($field in $Desired.Keys) {
    # A deliberate user timeout remains valid; only fill it when absent.
    if ($field -eq 'connect_timeout' -and $entry.ContainsKey($field)) { continue }
    # A tool filter is the user's editing surface: `hermes mcp configure
    # <name>` writes tools.include, and re-normalizing it every install would
    # silently undo their choice on the next run. Fill it when absent, never
    # overwrite. -SkyrimToolset passed explicitly overrides (see $forceToolset).
    if ($field -eq 'tools' -and $entry.ContainsKey($field) -and -not $script:ForceToolset) { continue }
    # A server the user switched off stays off, as in every other automatic writer.
    if ($field -eq 'enabled' -and $entry.ContainsKey($field) -and $entry[$field] -eq $false) { continue }
    $want = $Desired[$field]
    if ($field -eq 'env' -and $want -is [System.Collections.IDictionary] -and $entry[$field] -is [System.Collections.IDictionary]) {
      # Variables the user added stay beside the bundle's.
      $want = Copy-UabsValue $want
      foreach ($name in @($entry[$field].Keys)) { if (@($want.Keys) -cnotcontains $name) { $want[$name] = $entry[$field][$name] } }
    }
    if (-not $entry.ContainsKey($field) -or -not (Test-UabsValueEqual $entry[$field] $want)) {
      Add-UabsPlan -Kind 'SetLeaf' -Profile $Profile -Id $Id -Key "mcp_servers.$Id.$field" -Value $want -Detail "normalize $field"
      $entry[$field] = Copy-UabsValue $want
      $changed = $true
    }
  }
  # The bundle wrote 30 until 9.12. Hermes deprecated the key, warns about it on
  # every start, and its own limit is longer; any other number is the user's.
  if (-not $Desired.ContainsKey('connect_timeout') -and $entry.ContainsKey('connect_timeout') -and [string]$entry['connect_timeout'] -eq '30') {
    Add-UabsPlan -Kind 'RemoveLeaf' -Profile $Profile -Id $Id -Key "mcp_servers.$Id.connect_timeout" -Value $null -Detail 'remove the deprecated 30 s limit'
    [void]$entry.Remove('connect_timeout')
    $changed = $true
  }
  if ($changed) { Add-UabsLedger 'migrated' "$Profile MCP '$Id'" }
  else { Add-UabsLedger 'kept' "$Profile MCP '$Id'" }
}

function Select-UabsTaskServers([string]$Profile, [hashtable]$Map, [object[]]$Items) {
  <# The task servers to write: not one whose id the user gave to a server of their own. #>
  foreach ($item in $Items) { if (-not (Test-UabsUserServer $Profile $Map $item.Id $item.Family)) { $item } }
}

function Get-UabsUnityServerArgs($Catalog) {
  <# Launch arguments of the uvx Unity server. The pin lives in the catalog only: the version check reads it there. #>
  $row = @($Catalog.components | Where-Object { $_.id -eq 'mcp-for-unity' }) | Select-Object -First 1
  if (-not $row) { throw 'CATALOG.json does not name the Unity server (mcp-for-unity).' }
  return @($row.npx_args | ForEach-Object { [string]$_ })
}

function Test-UabsServerWired($Entry, $Planned, [string]$Family) {
  <# The written entry is the expected server, and on unless the plan kept the user's "off". #>
  if ($null -eq $Entry -or -not $Entry.ContainsKey('enabled') -or -not (Test-UabsServerFamily $Entry $Family)) { return $false }
  $keptOff = $null -ne $Planned -and $Planned.ContainsKey('enabled') -and $Planned['enabled'] -eq $false
  return [bool]$(if ($keptOff) { $Entry['enabled'] -eq $false } else { $Entry['enabled'] -eq $true })
}

function Remove-UabsServer([string]$Profile, [hashtable]$Map, [string]$Id, [string]$Family) {
  if (-not $Map.ContainsKey($Id)) { return }
  if (-not (Test-UabsServerFamily $Map[$Id] $Family)) {
    Add-UabsLedger 'untouched' "$Profile MCP '$Id' (name matched, implementation appeared user-specific)"
    return
  }
  Add-UabsPlan -Kind 'RemoveEntry' -Profile $Profile -Id $Id -Key "mcp_servers.$Id" -Value $null -Detail "remove $Family from this profile"
  [void]$Map.Remove($Id)
  Add-UabsLedger 'removed' "$Profile MCP '$Id'"
}

function Normalize-UabsAliases([string]$Profile, [hashtable]$Map, [string]$Canonical, [string[]]$Aliases, [string]$Family) {
  foreach ($alias in $Aliases) {
    if ($alias -eq $Canonical -or -not $Map.ContainsKey($alias)) { continue }
    Remove-UabsServer -Profile $Profile -Map $Map -Id $alias -Family $Family
  }
}

function Get-UabsCoreSpec([hashtable]$DefaultMap, [string]$Id, [string[]]$Aliases, [hashtable]$Fallback, [string]$Family) {
  foreach ($name in @($Id) + $Aliases) {
    if (-not $DefaultMap.ContainsKey($name)) { continue }
    $entry = $DefaultMap[$name]
    # A server of the user under this id is theirs in that profile only; the others get the bundle's.
    if (-not (Test-UabsServerFamily $entry $Family)) { continue }
    $spec = Copy-UabsValue $Fallback
    foreach ($field in @('command', 'args')) {
      if ($entry.ContainsKey($field)) { $spec[$field] = Copy-UabsValue $entry[$field] }
    }
    # The bundle's own program in another folder moves to the copy the bundle registers, unless only the other one exists.
    # An entry that starts it in another way, such as through npx, stays as it is.
    $copy = [string]$Fallback['command']
    $same = [IO.Path]::GetFileNameWithoutExtension([string]$spec['command']) -eq [IO.Path]::GetFileNameWithoutExtension($copy)
    if ($same -and [IO.Path]::IsPathRooted($copy) -and ([IO.File]::Exists($copy) -or -not [IO.File]::Exists([string]$spec['command']))) { $spec['command'] = $copy }
    return $spec
  }
  return Copy-UabsValue $Fallback
}

function New-UabsBackup([string[]]$ExistingProfiles) {
  $stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
  $root = Join-Path $env:LOCALAPPDATA "Ultimate-AI-Starter-Bundle\backups\hermes-profiles\$stamp"
  New-Item -ItemType Directory -Force -Path $root | Out-Null
  foreach ($profile in $ExistingProfiles) {
    $sourceRoot = if ($profile -eq 'default') { $HermesHome } else { Join-Path $HermesHome "profiles\$profile" }
    foreach ($name in @('config.yaml', 'profile.yaml')) {
      $source = Join-Path $sourceRoot $name
      if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { continue }
      $destDir = Join-Path $root $profile
      New-Item -ItemType Directory -Force -Path $destDir | Out-Null
      $dest = Join-Path $destDir $name
      Copy-Item -LiteralPath $source -Destination $dest -Force
      $sourceHash = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
      $backupHash = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash
      if ($sourceHash -ne $backupHash) { throw "Backup verification failed: $source" }
      [void]$script:Snapshots.Add([pscustomobject]@{ Source = $source; Backup = $dest; Sha256 = $sourceHash })
    }
  }
  $manifest = [ordered]@{
    schema = 1
    created_utc = [DateTime]::UtcNow.ToString('o')
    files = @($script:Snapshots | ForEach-Object { [ordered]@{ source = $_.Source; backup = $_.Backup; sha256 = $_.Sha256 } })
  }
  [IO.File]::WriteAllText((Join-Path $root 'backup-manifest.json'), (($manifest | ConvertTo-Json -Depth 6) + "`n"), (New-Object Text.UTF8Encoding($false)))
  return $root
}

function Restore-UabsBackup {
  foreach ($snapshot in $script:Snapshots) {
    if ((Get-FileHash -LiteralPath $snapshot.Backup -Algorithm SHA256).Hash -ne $snapshot.Sha256) {
      throw "Rollback backup hash mismatch: $($snapshot.Backup)"
    }
    Copy-Item -LiteralPath $snapshot.Backup -Destination $snapshot.Source -Force
    if ((Get-FileHash -LiteralPath $snapshot.Source -Algorithm SHA256).Hash -ne $snapshot.Sha256) {
      throw "Rollback verification failed: $($snapshot.Source)"
    }
  }
  foreach ($profile in $script:CreatedProfiles) {
    try {
      $profDir = Join-Path (Join-Path $HermesHome 'profiles') $profile
      $link = Join-Path $profDir 'plugins'
      if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link -Recurse -Force -ErrorAction SilentlyContinue }
      [void](Invoke-UabsHermes -Arguments @('profile', 'delete', $profile, '--yes') -AllowMissing)
    } catch { }
  }
}

function Write-UabsLedger([string]$BackupPath, [string]$Status) {
  $out = [ordered]@{ schema = 1; migration = 'hermes-profile-topology-v1'; status = $Status; backup = $BackupPath }
  foreach ($kind in $script:Ledger.Keys) { $out[$kind] = @($script:Ledger[$kind]) }
  if ($BackupPath) {
    $path = Join-Path $BackupPath 'migration-ledger.json'
    [IO.File]::WriteAllText($path, (($out | ConvertTo-Json -Depth 8) + "`n"), (New-Object Text.UTF8Encoding($false)))
  }
  foreach ($kind in $script:Ledger.Keys) {
    Write-Host ("{0}:" -f $kind.ToUpperInvariant())
    if (-not $script:Ledger[$kind].Count) { Write-Host '  (none)'; continue }
    foreach ($item in $script:Ledger[$kind]) { Write-Host "  $item" }
  }
}

# ---------------------------------------------------------------------------
# Profile preferences (v8.5.0)
#
# `hermes profile create --clone-from default` copies default ONCE. Nothing
# re-converged the copies, so roblox and skyrim were still running the fallback
# chain from their creation day while default had moved on. A fallback chain is
# only consulted when the primary is already failing, so a stale one is invisible
# until the moment it has to work.
#
# The pack ships NO fallback chain. The old four-model free chain was weaker
# than the main model and text-only in places, so a failover downgraded the
# answer or dropped images instead of failing loudly. Migration therefore
# clears a superseded pack chain and leaves a user-written one untouched.
$script:UabsFallbackChain = @()

# Chains THIS PACK shipped before. A profile still carrying one of these has
# never been touched by its owner, so migrating it forward is safe. Anything
# else is a deliberate choice and is left exactly as it is.
$script:UabsSupersededChains = @(
  'dots-studio/dots-3-note-preview:free|openrouter/free'
  'dots-studio/dots-3-note-preview:free'
  'openrouter/free'
  # The v8.x free chain this pack shipped until v8.20.1.
  'poolside/laguna-s-2.1:free|thinkingmachines/inkling:free|thinkingmachines/inkling-small:free|poolside/laguna-xs-2.1:free'
)

# Model ids this pack once shipped that upstream no longer lists. The pack
# wrote the alias and the vision fallback, so the pack removes its own dead
# reference; an alias the user mapped themselves is not in this list and is
# never touched. Verified unlisted on openrouter.ai/api/v1/models, 2026-09-18.
$script:UabsRetiredModels = @(
  'stealth/ox-alpha'
)

# Aliases for the escalation ladder, so a model can be switched by name instead
# of by pasting a slug. Every id below was verified against the live
# openrouter.ai/api/v1/models list; none is written from memory.
$script:UabsModelAliases = [ordered]@{
  'flash'        = 'openrouter/deepseek/deepseek-v4-flash-0731'
  'v4.1-flash-1214' = 'openrouter/deepseek/deepseek-v4.1-flash-1214'
  'v4.1-flash'   = 'openrouter/deepseek/deepseek-v4.1-flash'
  'muse'         = 'openrouter/deepseek/deepseek-v4.1-flash-1214'
  'v4-pro'       = 'openrouter/deepseek/deepseek-v4-pro-0813'
  'gemini-flash' = 'openrouter/google/gemini-3.7-flash'
  'glm'          = 'openrouter/z-ai/glm-5.3'
  'grok'         = 'openrouter/x-ai/grok-4.6'
  'sol'          = 'openrouter/openai/gpt-5.6-sol'
  'opus'         = 'openrouter/anthropic/claude-opus-5.5'
}

$script:Prefs = @{}

function Get-UabsFallbackSignature($Chain) {
  if (-not $Chain) { return '' }
  $models = @()
  foreach ($entry in @($Chain)) {
    $plain = ConvertTo-UabsPlain $entry
    if ($plain -is [System.Collections.IDictionary] -and $plain.Contains('model')) {
      $models += [string]$plain['model']
    } elseif ($plain) {
      $models += [string]$plain
    }
  }
  return ($models -join '|')
}

function Get-UabsProfilePrefs([string]$Profile) {
  # A profile planned below does not exist until the apply phase. It will be
  # created with --clone-from default, so default is also the only truthful
  # pre-write view of its preferences. Querying `hermes -p <new>` here made a
  # first install fail during its own dry run before CreateProfile could run.
  if ($Profile -ne 'default' -and @($script:Plan | Where-Object {
      $_.Kind -eq 'CreateProfile' -and $_.Profile -eq $Profile
    }).Count) {
    return Get-UabsProfilePrefs 'default'
  }
  $out = @{ fallback = @(); aliases = @{}; plugins = @(); disabled_plugins = @(); vision = @{}; vision_chain = @(); compression = @{}; model = @{}; delegation = @{}; moa = @{}; moa_vendor_default = $false }
  $fb = Invoke-UabsHermesConfigGet $Profile 'fallback_providers'
  if ($fb.Code -eq 0) {
    $json = @($fb.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('[') }) | Select-Object -Last 1
    # No @() wrapper: ConvertTo-UabsPlain returns `,$items` so an array survives
    # being returned intact. Re-wrapping it nests the whole chain one level deep,
    # and every entry then reads as Object[] instead of a server hashtable.
    if ($json) { $out.fallback = ConvertTo-UabsPlain ($json | ConvertFrom-Json) }
  }
  $pl = Invoke-UabsHermesConfigGet $Profile 'plugins.enabled'
  if ($pl.Code -eq 0) {
    $json = @($pl.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('[') }) | Select-Object -Last 1
    # ConvertTo-UabsPlain deliberately returns an array as one pipeline object.
    # Casting that object to string joins every plugin with spaces, making
    # membership checks impossible. Let the parsed JSON array enumerate here.
    if ($json) {
      $parsedPlugins = $json | ConvertFrom-Json
      $out.plugins = @($parsedPlugins | ForEach-Object { [string]$_ })
    }
  }
  $dp = Invoke-UabsHermesConfigGet $Profile 'plugins.disabled'
  if ($dp.Code -eq 0) {
    $json = @($dp.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('[') }) | Select-Object -Last 1
    if ($json) {
      $parsedDisabled = $json | ConvertFrom-Json
      $out.disabled_plugins = @($parsedDisabled | ForEach-Object { [string]$_ })
    }
  }
  $al = Invoke-UabsHermesConfigGet $Profile 'model.aliases'
  if ($al.Code -eq 0) {
    $json = @($al.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
    if ($json) { $out.aliases = ConvertTo-UabsPlain ($json | ConvertFrom-Json) }
  }
  # The ordered vision fallback chain, when one is configured. Read-only here;
  # the retirement sweep is the only thing that ever writes it back. Read the
  # parent key, not the dotted path: a key Hermes does not recognize makes the
  # CLI print a warning on stderr, and this script runs with
  # $ErrorActionPreference = 'Stop', so that warning is a terminating error.
  $vc = Invoke-UabsHermesConfigGet $Profile 'auxiliary.vision'
  if ($vc.Code -eq 0) {
    $json = @($vc.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
    if ($json) {
      $vision = ConvertTo-UabsPlain ($json | ConvertFrom-Json)
      if ($vision) { $out.vision = $vision }
      if ($vision -and $vision.Contains('fallback_chain') -and $vision['fallback_chain']) {
        $out.vision_chain = @($vision['fallback_chain'])
      }
    }
  }
  $cp = Invoke-UabsHermesConfigGet $Profile 'auxiliary.compression'
  if ($cp.Code -eq 0) {
    $json = @($cp.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
    if ($json) { $out.compression = ConvertTo-UabsPlain ($json | ConvertFrom-Json) }
  }
  # Main model + provider, used to choose a cheap MoA aggregator when the
  # inherited vendor default is replaced.
  $md = Invoke-UabsHermesConfigGet $Profile 'model'
  if ($md.Code -eq 0) {
    $json = @($md.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
    if ($json) { $out.model = ConvertTo-UabsPlain ($json | ConvertFrom-Json) }
  }
  # Delegation routing. `hermes delegation config` exposes the backend and its
  # routes; reading the whole block is the only way to tell an untouched
  # install (backend `default`, no routes) from a profile the owner routed.
  $dg = Invoke-UabsHermesConfigGet $Profile 'delegation'
  if ($dg.Code -eq 0) {
    $json = @($dg.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
    if ($json) { $out.delegation = ConvertTo-UabsPlain ($json | ConvertFrom-Json) }
  }
  # Hermes' load_config merges DEFAULT_CONFIG, so a profile with no `moa:` key
  # still reports the vendor default (MoA ON, gpt-5.5 advisor, Opus 4.8
  # aggregator). Reading it here is what lets the migration materialize an
  # explicit, cheaper block instead of leaving that default to reappear.
  $mo = Invoke-UabsHermesConfigGet $Profile 'moa'
  if ($mo.Code -eq 0) {
    $json = @($mo.Output | ForEach-Object { [string]$_ } |
      Where-Object { $_.Trim().StartsWith('{') }) | Select-Object -Last 1
    if ($json) { $out.moa = ConvertTo-UabsPlain ($json | ConvertFrom-Json) }
  }
  $fingerprint = Invoke-UabsHermesConfigGet $Profile 'uabs.moa_vendor_default'
  $out.moa_vendor_default = $fingerprint.Code -eq 0 -and ($fingerprint.Output -join '').Trim() -ceq 'true'
  return $out
}

$script:UabsSharedPlugins = @()
$script:UabsDiscouragedPlugins = @()

function Get-UabsSharedPlugins([string]$HermesRoot) {
  # Exactly what the default profile already runs, minus anything whose payload
  # is absent. Never a hardcoded list: the point is to propagate what the user
  # actually installed, not what this pack imagines they installed.
  $root = Join-Path $HermesRoot 'plugins'
  if (-not (Test-Path $root)) { return @() }
  $out = @()
  foreach ($entry in (Get-UabsProfilePrefs 'default').plugins) {
    if ($script:UabsDiscouragedPlugins -contains [string]$entry) { continue }
    $top = ([string]$entry).Split(@('/', [char]92))[0]
    if ($top -and (Test-Path (Join-Path $root $top))) { $out += [string]$entry }
  }
  return $out
}

function Ensure-UabsProfilePluginPayload([string]$Profile, [string]$HermesRoot, [string]$ProfileDirs) {
  # Hermes resolves a user plugin under <HERMES_HOME>/plugins. For a named
  # profile that is profiles/<name>/plugins, which `profile create` never
  # creates -- so every plugin the cloned config enables silently resolves to
  # nothing. One junction back to the root keeps a single authoritative copy
  # instead of duplicating payloads that would then drift.
  if ($Profile -eq 'default') { return }
  $root = Join-Path $HermesRoot 'plugins'
  if (-not (Test-Path $root)) { return }
  $link = Join-Path (Join-Path $ProfileDirs $Profile) 'plugins'
  if (Test-Path $link) {
    Add-UabsLedger 'untouched' "$Profile already has a plugins directory"
    return
  }
  Add-UabsPlan -Kind 'LinkPlugins' -Profile $Profile -Id 'plugins' -Key 'plugins/' `
    -Value $root -Detail 'profile cannot see any installed plugin (no plugins directory)'
}

# ---------------------------------------------------------------------------
# MoA defaults (v8.21.2)
#
# Hermes' DEFAULT_CONFIG enables Mixture-of-Agents with a gpt-5.5 advisor and
# an `anthropic/claude-opus-4.8` aggregator. `load_config()` merges that default
# into every profile that never configured MoA, so a fresh install starts with
# an expensive, long-retired aggregator acting on every tool-loop step and an
# advisor that fails wherever Codex is not signed in. `profile create
# --clone-from default` copied it once and nothing ever converged the copies.
#
# The pack ships MoA as one on-demand preset whose every slot is the main
# model, and never as the regular main model. This migration materializes an
# explicit block when the profile still carries the vendor default
# fingerprint. A block whose aggregator or advisors the owner changed does not
# match and is left alone.
$script:UabsRetiredMoaAggregators = @(
  'anthropic/claude-opus-4.8'
  'claude-opus-4.8'
  'anthropic/claude-opus-4-8'
  'claude-opus-4-8'
)
$script:UabsInheritedMoaReferences = @(
  'gpt-5.5'
  'openai/gpt-5.5'
  'deepseek/deepseek-v4-pro'
  'deepseek-v4-pro'
)
# Every MoA slot names the profile's main model. (Owner pick 2026-12-27:
# every Hermes model follows the main model; no free or side-model pins.)
$script:UabsMoaReferenceModels = @(
  @{ provider = 'openrouter'; model = 'deepseek/deepseek-v4.1-flash-1214'; enabled = $true; reasoning_effort = 'high' }
)
# The one shipped on-demand preset. The aggregator acts; references advise
# once per user turn, so the worker's cached prefix survives and ordinary chat
# stays single-model.
$script:UabsMoaPresetName = 'deepseek_particle'

function Get-MoaModelId([string]$Value) {
  # Compare model ids without the routing prefix: the same model is written as
  # `anthropic/claude-opus-4.8` in the MoA slot and
  # `openrouter/anthropic/claude-opus-4.8` in an alias.
  if (-not $Value) { return '' }
  $v = $Value.Trim().ToLowerInvariant()
  if ($v.StartsWith('openrouter/')) { $v = $v.Substring(11) }
  return $v
}

function Get-MoaMigrationPlan([object]$Moa, [bool]$IsVendorDefault = $false, [string]$MainProvider, [string]$MainModel) {
  <#
    Returns $null when the MoA block is not the inherited vendor default, or a
    hashtable describing the replacement block when it is.
  #>
  if (-not $IsVendorDefault) { return $null }
  $plain = ConvertTo-UabsPlain $Moa
  if (-not ($plain -is [System.Collections.IDictionary])) { return $null }
  # Current Hermes stores defaults inside presets, without flattened slots.
  if (-not $plain.Contains('aggregator') -and $plain['presets']) {
    $plain = ConvertTo-UabsPlain $plain['presets']['default']
  }
  $aggregator = ConvertTo-UabsPlain $plain['aggregator']
  if (-not ($aggregator -is [System.Collections.IDictionary])) { return $null }
  $aggModel = Get-MoaModelId ([string]$aggregator['model'])
  if ($script:UabsRetiredMoaAggregators -notcontains $aggModel) { return $null }

  # Every configured advisor must be one the vendor default ships. One custom
  # advisor means the owner edited this block; keep the whole thing.
  $refValue = $plain['reference_models']
  if ($null -ne $refValue) {
    $refs = ConvertTo-UabsPlain $refValue
    if ($refs -is [System.Collections.IDictionary]) { $refs = @($refs) }
    foreach ($ref in $refs) {
      if ($null -eq $ref) { continue }
      $slot = ConvertTo-UabsPlain $ref
      if (-not ($slot -is [System.Collections.IDictionary])) { return $null }
      $id = Get-MoaModelId ([string]$slot['model'])
      if ($script:UabsInheritedMoaReferences -notcontains $id) { return $null }
    }
  }

  $provider = if ($MainProvider) { $MainProvider } else { 'openrouter' }
  $model = Get-MoaModelId $MainModel
  if (-not $model) { $model = 'deepseek/deepseek-v4.1-flash-1214' }
  return @{
    enabled = $false
    default_preset = $script:UabsMoaPresetName
    preset = @{
      name = $script:UabsMoaPresetName
      enabled = $false
      fanout = 'user_turn'
      aggregator = @{ provider = $provider; model = $model; reasoning_effort = 'high' }
      reference_models = @(@{ provider = $provider; model = $model; enabled = $true; reasoning_effort = 'high' })
    }
  }
}

# ---------------------------------------------------------------------------
# Delegation defaults
#
# The pack's default delegation backend is Hermes' built-in `default`: with an
# empty model/provider every subagent inherits the profile's main model and
# credentials. Only an untouched block (backend `default` and no model map) is
# migrated; a profile the owner routed to `model_map`, `profile_routes` or a
# plugin keeps it. Existing pack-routed profiles are converged by
# TOOLS/set_hermes_routing.py.
# ---------------------------------------------------------------------------
function Get-DelegationMigrationPlan([object]$Delegation) {
  <#
    Returns $null when the profile already has delegation routing of its own,
    or a hashtable describing the main-model-inheriting default when it does not.
  #>
  $plain = ConvertTo-UabsPlain $Delegation
  if ($plain -is [System.Collections.IDictionary]) {
    $backend = [string]$plain['backend']
    $backends = ConvertTo-UabsPlain $plain['backends']
    if ($backends -is [System.Collections.IDictionary] -and $backends.Contains('model_map')) {
      $map = ConvertTo-UabsPlain $backends['model_map']
      if ($map -is [System.Collections.IDictionary] -and @($map['options']).Count) { return $null }
    }
    # `default` is the built-in backend; anything else is a deliberate route.
    if ($backend -and $backend -ne 'default') { return $null }
  }
  return @{
    backend = 'default'
    provider = ''
    model = ''
    max_concurrent_children = 2
  }
}

function Ensure-UabsProfilePrefs([string]$Profile) {
  $current = Get-UabsProfilePrefs $Profile
  $wanted = @{}

  # Only the retired free endpoint, not its paid sibling or another provider.
  if ($current.compression.provider -eq 'openrouter' -and
      $current.compression.model -in @('inclusionai/ling-3.0-flash-vl:free', 'openrouter/inclusionai/ling-3.0-flash-vl:free')) {
    $migration = @{ retired_model = $current.compression.model; provider = 'auto'; model = '' }
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'auxiliary.compression' `
      -Key 'compression_migration' -Value $migration -Detail 'replace delisted free Ling compression endpoint; retain other preferences'
    $wanted['compression_migration'] = $migration
  }

  # Inherited MoA default: replace the retired Opus 4.8 aggregator with the
  # disabled on-demand preset whose slots all name the profile's main model. Only
  # the vendor-default fingerprint is touched (see Get-MoaMigrationPlan), so a
  # profile the owner configured is kept verbatim.
  $moaMigration = Get-MoaMigrationPlan -Moa $current.moa `
    -IsVendorDefault $current.moa_vendor_default `
    -MainProvider ([string]$current.model['provider']) -MainModel ([string]$current.model['default'])
  if ($moaMigration) {
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'moa' -Key 'moa' -Value $moaMigration `
      -Detail "add disabled on-demand $($script:UabsMoaPresetName) preset using the main model; replace the retired Opus 4.8 aggregator"
    $wanted['moa'] = $moaMigration
    Add-UabsLedger 'migrated' "$Profile MoA: disabled on-demand $($script:UabsMoaPresetName) preset on the main model, Opus 4.8 aggregator replaced"
  } else {
    Add-UabsLedger 'kept' "$Profile MoA settings are a user choice"
  }

  # Delegation: only an untouched backend is migrated to the inheriting default.
  # A profile already using model_map, profile_routes or a plugin backend is
  # the owner's choice; set_hermes_routing converges pack-routed profiles.
  $delegationMigration = Get-DelegationMigrationPlan -Delegation $current.delegation
  if ($delegationMigration) {
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'delegation' -Key 'delegation' -Value $delegationMigration `
      -Detail 'delegation follows the main model (default backend, empty model/provider); concurrency 2'
    $wanted['delegation'] = $delegationMigration
    Add-UabsLedger 'migrated' "$Profile delegation: main model inherited, concurrency 2"
  } else {
    Add-UabsLedger 'kept' "$Profile delegation routing is a user choice"
  }

  $toDisable = @($current.plugins | Where-Object { $script:UabsDiscouragedPlugins -contains [string]$_ })
  Write-Verbose ("$Profile enabled plugins: {0}; catalog-rejected: {1}" -f ($current.plugins -join ', '), ($toDisable -join ', '))
  if ($toDisable.Count) {
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'plugins.disabled' `
      -Key 'plugins.disabled' -Value $toDisable `
      -Detail ('disable catalog-rejected plugin(s): ' + ($toDisable -join ', '))
    $wanted['disable_plugins'] = $toDisable
    foreach ($entry in $toDisable) { Add-UabsLedger 'removed' "$Profile enabled plugin '$entry'" }
  }

  $signature = Get-UabsFallbackSignature $current.fallback
  if (-not $signature) {
    Add-UabsLedger 'untouched' "$Profile has no fallback chain (pack default: none)"
  } elseif ($script:UabsSupersededChains -ccontains $signature -and -not @($current.fallback | Where-Object {
      # Model names alone do not prove ownership of a user-configured chain.
      $_ -isnot [System.Collections.IDictionary] -or $_.psbase.Count -ne 2 -or
      $_['provider'] -cne 'openrouter' -or $_['model'] -isnot [string] -or $_['model'].Contains('|')
    }).Count) {
    # Our old default, not the user's choice: clear it.
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'fallback_providers' `
      -Key 'fallback_providers' -Value @() -Detail "clear superseded pack fallback chain ($signature)"
    $wanted['fallback_providers'] = @()
  } else {
    # Not ours to overwrite. Say so rather than silently leaving it.
    Add-UabsLedger 'kept' "$Profile fallback chain is a user choice ($signature)"
  }

  $missing = [ordered]@{}
  foreach ($key in $script:UabsModelAliases.Keys) {
    if (-not ($current.aliases -and $current.aliases.Contains($key))) {
      $missing[$key] = $script:UabsModelAliases[$key]
    }
  }
  if ($missing.Count) {
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'model.aliases' `
      -Key 'model.aliases' -Value $missing `
      -Detail ("add " + $missing.Count + " missing alias(es): " + (@($missing.Keys) -join ', '))
    $wanted['aliases'] = $missing
  } else {
    Add-UabsLedger 'untouched' "$Profile model aliases already complete"
  }

  # Retirement sweep: remove the pack's own dead references. Exact match on the
  # retired id only -- an alias pointing anywhere else, however named, is the
  # user's and stays.
  $retiredAliases = @()
  foreach ($key in @($current.aliases.Keys)) {
    $mapped = [string]$current.aliases[$key]
    foreach ($dead in $script:UabsRetiredModels) {
      if ($mapped -eq $dead -or $mapped.EndsWith('/' + $dead)) { $retiredAliases += [string]$key }
    }
  }
  if ($retiredAliases.Count) {
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'model.aliases.retired' `
      -Key 'remove_aliases' -Value $retiredAliases `
      -Detail ('remove retired model alias(es): ' + ($retiredAliases -join ', '))
    $wanted['remove_aliases'] = $retiredAliases
    foreach ($k in $retiredAliases) { Add-UabsLedger 'removed' "$Profile alias '$k' (model no longer listed upstream)" }
  }
  # `auxiliary.vision.fallback_chain` is not a recognized Hermes key: it did
  # nothing in any version that shipped it. Remove it instead of pruning it.
  if (@($current.vision_chain).Count) {
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'auxiliary.vision.fallback_chain' `
      -Key 'remove_vision_chain' -Value $true `
      -Detail 'remove the unrecognized vision fallback_chain key'
    $wanted['remove_vision_chain'] = $true
    Add-UabsLedger 'removed' "$Profile vision fallback_chain (not a recognized Hermes key)"
  }
  # Reset forced local Hermes-Vision-Forge (127.0.0.1:8080) back to provider
  # auto so Hermes uses frontier vision by default instead of local 9B.
  if ($env:UABS_KEEP_HERMES_LOCAL_VISION -ne '1' -and $current.vision -and
      ($current.vision['model'] -eq 'hermes-vision-uncensored' -or
       ([string]$current.vision['base_url'] -match '(?i)127\.0\.0\.1:8080|localhost:8080'))) {
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'auxiliary.vision' `
      -Key 'reset_local_vision' -Value $true `
      -Detail 'reset forced local 127.0.0.1:8080 vision to provider auto'
    $wanted['reset_local_vision'] = $true
    Add-UabsLedger 'migrated' "$Profile auxiliary.vision: reset forced local 127.0.0.1:8080 to provider auto"
  }


  # Plugin payloads live in ONE place -- the root Hermes home's plugins dir --
  # but every profile keeps its own enabled list. `profile create --clone-from`
  # copies the list and not the payload, so a cloned profile ends up enabling
  # plugins it cannot see. Only ever enable a plugin whose directory is really
  # there; enabling a missing one is the bug this is fixing.
  $missingPlugins = @()
  foreach ($entry in $script:UabsSharedPlugins) {
    if ($current.plugins -notcontains $entry) { $missingPlugins += $entry }
  }
  if ($missingPlugins.Count) {
    Add-UabsPlan -Kind 'SetPrefs' -Profile $Profile -Id 'plugins.enabled' `
      -Key 'plugins.enabled' -Value $missingPlugins `
      -Detail ('enable ' + $missingPlugins.Count + ' installed plugin(s): ' + ($missingPlugins -join ', '))
    $wanted['plugins'] = $missingPlugins
  } else {
    Add-UabsLedger 'untouched' "$Profile plugin list already covers every installed plugin"
  }
  if ($wanted.Count) { $script:Prefs[$Profile] = $wanted }
}

$script:UabsHermesPrefsScript = @'
import json, os
from hermes_cli.config import load_config, save_config
cfg = load_config()
prefs = json.loads(os.environ["UABS_HERMES_PREFS_JSON"])
if "fallback_providers" in prefs:
    cfg["fallback_providers"] = prefs["fallback_providers"]
aliases = prefs.get("aliases") or {}
retired = prefs.get("remove_aliases") or []
if aliases or retired:
    model = dict(cfg.get("model") or {})
    merged = dict(model.get("aliases") or {})
    for key, value in aliases.items():
        merged.setdefault(key, value)   # never overwrite a user's own alias
    for key in retired:                 # the pack's own dead references only
        merged.pop(key, None)
    model["aliases"] = merged
    cfg["model"] = model
if prefs.get("remove_vision_chain"):
    aux = dict(cfg.get("auxiliary") or {})
    vision = dict(aux.get("vision") or {})
    if "fallback_chain" in vision:
        vision.pop("fallback_chain", None)
        aux["vision"] = vision
        cfg["auxiliary"] = aux
if prefs.get("reset_local_vision"):
    aux = dict(cfg.get("auxiliary") or {})
    vision = dict(aux.get("vision") or {})
    vision["provider"] = "auto"
    vision["model"] = ""
    for k in ("base_url", "api_key", "reasoning_effort"):
        vision.pop(k, None)
    aux["vision"] = vision
    cfg["auxiliary"] = aux
migration = prefs.get("compression_migration")
if migration:
    aux = dict(cfg.get("auxiliary") or {})
    compression = dict(aux.get("compression") or {})
    if compression.get("provider") == "openrouter" and compression.get("model") == migration["retired_model"]:
        # Follow the main model instead of moving one dead pin to another pin.
        compression["provider"] = "auto"
        compression["model"] = ""
        compression.pop("reasoning_effort", None)
        aux["compression"] = compression
        cfg["auxiliary"] = aux
moa_pref = prefs.get("moa")
if moa_pref:
    # Materialize the explicit block so the merged vendor default cannot come
    # back: one on-demand preset (DeepSeek advisor, acting-model aggregator).
    moa = dict(cfg.get("moa") or {})
    if "enabled" in moa_pref:
        moa["enabled"] = bool(moa_pref["enabled"])
    preset = moa_pref.get("preset")
    if preset:
        name = preset.get("name") or "deepseek_particle"
        entry = dict(preset)
        entry.pop("name", None)
        presets = dict(moa.get("presets") or {})
        presets[name] = entry
        moa["presets"] = presets
        moa["default_preset"] = name
        # Reusable slots follow the preset so a Hermes build without preset
        # support still resolves the same reference/aggregator pair.
        if preset.get("aggregator"):
            moa["aggregator"] = dict(preset["aggregator"])
        if preset.get("reference_models") is not None:
            moa["reference_models"] = [dict(slot) for slot in preset["reference_models"]]
        if preset.get("fanout"):
            moa["fanout"] = preset["fanout"]
    cfg["moa"] = moa
delegation_pref = prefs.get("delegation")
if delegation_pref:
    # Route subagents without touching the profile's own main model.
    delegation = dict(cfg.get("delegation") or {})
    if delegation_pref.get("backend"):
        delegation["backend"] = delegation_pref["backend"]
    for field in ("provider", "model"):
        if field in delegation_pref:
            delegation[field] = delegation_pref[field]
    model_map = delegation_pref.get("model_map")
    if model_map:
        backends = dict(delegation.get("backends") or {})
        backends["model_map"] = {
            "options": [dict(option) for option in model_map["options"]],
            "default": model_map["default"],
        }
        delegation["backends"] = backends
    limit = delegation_pref.get("max_concurrent_children")
    if limit and not delegation.get("max_concurrent_children"):
        delegation["max_concurrent_children"] = limit
    cfg["delegation"] = delegation
plugin_names = prefs.get("plugins") or []
disable_names = prefs.get("disable_plugins") or []
if plugin_names or disable_names:
    plugins = dict(cfg.get("plugins") or {})
    enabled = list(plugins.get("enabled") or [])
    for name in plugin_names:
        if name not in enabled:        # additive: never reorder or drop
            enabled.append(name)
    if disable_names:
        enabled = [name for name in enabled if name not in disable_names]
        disabled = list(plugins.get("disabled") or [])
        for name in disable_names:
            if name not in disabled:
                disabled.append(name)
        plugins["disabled"] = disabled
    plugins["enabled"] = enabled
    cfg["plugins"] = plugins
save_config(cfg)
'@

$script:UabsHermesMapScript = @'
import json, os
from hermes_cli.config import load_config, save_config
cfg = load_config()
cfg["mcp_servers"] = json.loads(os.environ["UABS_HERMES_MCP_MAP_JSON"])
save_config(cfg)
'@

try {
  $profileDirs = Join-Path $HermesHome 'profiles'
  $existingProfiles = @('default')
  $managedProfiles = @('default')
  $maps = @{}
  Start-UabsHermesReadPrefetch
  $maps['default'] = Get-UabsMcpMap 'default'

  $codebaseMemory = [Environment]::GetEnvironmentVariable('CODEBASE_MEMORY_MCP', 'Process')
  if (-not $codebaseMemory) { $codebaseMemory = [Environment]::GetEnvironmentVariable('CODEBASE_MEMORY_MCP', 'User') }
  if (-not $codebaseMemory) { $codebaseMemory = Join-Path $env:LOCALAPPDATA 'Programs\codebase-memory-mcp\codebase-memory-mcp.exe' }
  $cbmAvailable = Test-Path -LiteralPath $codebaseMemory -PathType Leaf
  # Serena is the LSP half of code-intel. It is 3 advertised tools / ~1,056
  # schema tokens on 2.1.0; add it beside CBM when the owner installed it.
  $serena = Join-Path $env:USERPROFILE '.local\bin\serena.exe'
  $serenaAvailable = Test-Path -LiteralPath $serena -PathType Leaf
  # codebase-memory is opt-in: either code tool is enough for the code profile.
  $codeAvailable = $cbmAvailable -or $serenaAvailable
  $robloxBat = Join-Path $env:LOCALAPPDATA 'Roblox\mcp.bat'
  $robloxAvailable = Test-Path -LiteralPath $robloxBat -PathType Leaf
  $houseCarl = [Environment]::GetEnvironmentVariable('HOUSECARL_MCP', 'Process')
  if (-not $houseCarl) { $houseCarl = [Environment]::GetEnvironmentVariable('HOUSECARL_MCP', 'User') }
  $mo2 = [Environment]::GetEnvironmentVariable('SKYRIM_MO2_INSTANCE', 'Process')
  if (-not $mo2) { $mo2 = [Environment]::GetEnvironmentVariable('SKYRIM_MO2_INSTANCE', 'User') }
  $skyrimAvailable = $houseCarl -and $mo2 -and
    (Test-Path -LiteralPath $houseCarl -PathType Leaf) -and
    (Test-Path -LiteralPath $mo2 -PathType Container)
  $skyrimForgeRoot = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT', 'Process')
  if (-not $skyrimForgeRoot) { $skyrimForgeRoot = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT', 'User') }
  if ($skyrimForgeRoot -and (Test-Path -LiteralPath (Join-Path $skyrimForgeRoot 'skyrim_forge\cli.py') -PathType Leaf)) {
    Add-UabsLedger 'kept' 'Skyrim Forge installed skill/CLI capability (not a default MCP member)'
  } else {
    Add-UabsLedger 'untouched' 'Skyrim Forge capability (not installed; no MCP entry created)'
  }

  # RimWorldForge is external, not downloaded by this bundle. Adopt only an
  # existing named profile with its own recognizable server; never guess paths.
  if (Test-Path -LiteralPath (Join-Path $profileDirs 'rimworld/config.yaml') -PathType Leaf) {
    $rimworldMap = Get-UabsMcpMap 'rimworld'
    if ($rimworldMap.ContainsKey('rimworldforge') -and
        (Test-UabsServerFamily $rimworldMap['rimworldforge'] 'rimworldforge')) {
      $managedProfiles += 'rimworld'
      $existingProfiles += 'rimworld'
      $maps['rimworld'] = $rimworldMap
      Add-UabsLedger 'kept' 'rimworld external server, filters and preferences (core updates only)'
    }
  }

  $uvxAvailable = Get-Command uvx -ErrorAction SilentlyContinue
  $creativeAvailable = [bool]$uvxAvailable
  foreach ($profile in @('code', 'roblox', 'skyrim', 'creative')) {
    $dir = Join-Path $profileDirs $profile
    $available = switch ($profile) {
      'code' { $codeAvailable }
      'roblox' { $robloxAvailable }
      'skyrim' { $skyrimAvailable }
      'creative' { $creativeAvailable }
    }
    if (-not $available) {
      Add-UabsLedger 'untouched' "Hermes profile '$profile' (required local capability is not installed)"
      continue
    }
    $managedProfiles += $profile
    if (Test-Path -LiteralPath $dir -PathType Container) {
      $existingProfiles += $profile
      $maps[$profile] = Get-UabsMcpMap $profile
      Add-UabsLedger 'kept' "Hermes profile '$profile'"
    } else {
      Add-UabsPlan -Kind 'CreateProfile' -Profile $profile -Id '' -Key '' -Value $null -Detail 'clone config, credentials, SOUL, and skills from default'
      $maps[$profile] = Copy-UabsValue $maps['default']
      Add-UabsLedger 'newly_created' "Hermes profile '$profile' and native alias"
    }
  }

  $catalogPath = Join-Path (Split-Path -Parent $PSScriptRoot) 'BUNDLED-TOOLS\CATALOG.json'
  $catalog = $null
  if (Test-Path -LiteralPath $catalogPath -PathType Leaf) {
    try { $catalog = [IO.File]::ReadAllText($catalogPath) | ConvertFrom-Json }
    catch { Write-Warning "CATALOG.json is unreadable at $catalogPath - using the previous known-good Context7 pin and no houseCARL tool budget." }
  }
  $context7Args = @('-y', '@upstash/context7-mcp@4.9.21')
  if ($catalog) {
    foreach ($comp in @($catalog.components | Where-Object { $_.hook_policy -eq 'off' -and $_.discouraged_provider_plugins })) {
      $providerBlock = $comp.discouraged_provider_plugins.PSObject.Properties['Hermes']
      if ($providerBlock) {
        $script:UabsDiscouragedPlugins += @($providerBlock.Value | ForEach-Object { [string]$_ })
      }
    }
    $script:UabsDiscouragedPlugins = @($script:UabsDiscouragedPlugins | Where-Object { $_ } | Select-Object -Unique)
    Write-Verbose ('Catalog-rejected Hermes plugins: ' + ($script:UabsDiscouragedPlugins -join ', '))
    $context7Comp = @($catalog.components | Where-Object { $_.id -eq 'context7' }) | Select-Object -First 1
    $fromCatalog = if ($context7Comp) { @($context7Comp.npx_args | ForEach-Object { [string]$_ }) } else { @() }
    if (@($fromCatalog | Where-Object { $_ -like '*context7-mcp@*' }).Count) { $context7Args = $fromCatalog }
  }
  $context7 = Get-UabsCoreSpec $maps['default'] 'context7' @('context-7') @{
    command = 'npx'; args = $context7Args; enabled = $true
  } 'context7'
  # Keep custom launcher/options, but do not let yesterday's default-profile
  # package pin override today's catalog in every specialist profile.
  $catalogPin = @($context7Args | Where-Object { $_ -like '@upstash/context7-mcp@*' }) | Select-Object -First 1
  if ($catalogPin) {
    $context7.args = @($context7.args | ForEach-Object {
      if ($_ -like '@upstash/context7-mcp@*') { $catalogPin } else { $_ }
    })
  }
  # The bundle's own launch, whichever form it had, becomes the installed copy, or npx without one.
  if (Test-UabsBundleLaunch -Server @{ id = 'context7' } -Launch (Get-UabsEntryLaunch $context7)) {
    $localLaunch = Get-UabsLocalPackageLaunch $context7Comp
    if (-not $localLaunch) { $localLaunch = @{ command = 'npx'; args = $context7Args } }
    $context7.command = $localLaunch.command; $context7.args = @($localLaunch.args)
  }
  $github = Get-UabsCoreSpec $maps['default'] 'github' @('github-mcp-server') @{
    command = (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\github-mcp-server\github-mcp-server.exe')
    args = @('stdio', '--toolsets', 'context,repos,pull_requests,actions,issues'); enabled = $true
  } 'github'
  # The same headroom.exe every other writer registers (Get-UabsHeadroomCommand).
  $headroomCommand = Get-UabsHeadroomCommand
  if (-not $headroomCommand) { $headroomCommand = 'headroom' }
  $headroom = Get-UabsCoreSpec $maps['default'] 'headroom' @('headroom-mcp') @{
    command = $headroomCommand; args = @('mcp', 'serve'); enabled = $true
  } 'headroom'

  $robloxStudio = @{
    command = 'cmd.exe'; args = @('/c', $robloxBat); enabled = $true
  }

  # Blender and Unity are uvx-served stdio MCP servers; both speak initialize
  # and tools/list without their editors running, but only a tool call that
  # reaches the live scene/editor proves the editor half is up.
  $blenderArgs = @('--python', '3.14', 'mcp-for-blender@2.7.0')
  if ($catalog) {
    $blenderComp = @($catalog.components | Where-Object { $_.id -eq 'blender-mcp' }) | Select-Object -First 1
    $fromCatalog = if ($blenderComp) { @($blenderComp.npx_args | ForEach-Object { [string]$_ }) } else { @() }
    if (@($fromCatalog | Where-Object { $_ -like '*mcp-for-blender@*' }).Count) { $blenderArgs = @('--python', '3.14') + $fromCatalog }
  }
  $blenderArgs = @(Resolve-UabsUvPythonArgs -Command 'uvx' -Arguments $blenderArgs)
  $blenderSpec = @{
    command = 'uvx'; args = $blenderArgs; enabled = $true; connect_timeout = 90
    env = @{ BLENDER_HOST = '127.0.0.1'; BLENDER_MCP_DISABLE_TELEMETRY = 'true'; BLENDER_MCP_SAFE_MODE = 'true' }
  }
  $unitySpec = @{
    command = 'uvx'
    args = @(Resolve-UabsUvPythonArgs -Command 'uvx' -Arguments (Get-UabsUnityServerArgs $catalog))
    enabled = $true; connect_timeout = 90
    env = @{ UNITY_MCP_DISABLE_TELEMETRY = 'true' }
  }
  $codebaseSpec = @{
    command = $codebaseMemory; args = @(); enabled = $true; connect_timeout = 90
  }
  $serenaSpec = @{
    command = $serena
    args = @('start-mcp-server', '--context', 'agent', '--enable-web-dashboard', 'false', '--project-from-cwd')
    enabled = $true; connect_timeout = 90
  }

  # Preserve the existing combined creative profile. New task profiles isolate
  # engines instead of connecting Unity for a Blender-only phase (or vice versa).
  $taskServers = @{}
  $creativeServers = @()
  if ($creativeAvailable) {
    $taskServers['blender'] = @(@{ Id='blender'; Spec=$blenderSpec; Family='blender' })
    $taskServers['unity'] = @(@{ Id='unity'; Spec=$unitySpec; Family='unity' })
  }
  $profileCatalog = [IO.File]::ReadAllText((Join-Path (Split-Path -Parent $PSScriptRoot) 'BUNDLED-TOOLS\PROFILES.json')) | ConvertFrom-Json
  foreach ($route in @(@{ Native='godot'; Id='engine-godot' }, @{ Native='web'; Id='web' })) {
    $definition = @($profileCatalog.profiles | Where-Object { $_.id -eq $route.Id }) | Select-Object -First 1
    $entries = @()
    foreach ($object in @($definition.servers)) {
      $server = ConvertTo-UabsPlain $object
      if ($server.ContainsKey('providers') -and @($server['providers']) -notcontains 'Hermes') { continue }
      if (-not (Test-UabsServerRequirement -Server $server -ProjectPath '').Ok) { continue }
      $spec = @{
        command = (Expand-UabsTemplate -Text $server['command'])
        args = (Resolve-UabsServerArgs -Server $server -Provider 'Hermes' -Scope 'global')
        enabled = $true; connect_timeout = 90
      }
      $environment = Resolve-UabsServerEnv -Server $server
      if ($environment.Count) { $spec['env'] = $environment }
      $family = switch ($server['id']) { 'playwright-mcp' { 'playwright' }; 'chrome-devtools' { 'chrome-devtools' }; 'godot' { 'godot' } }
      if ($family) { $entries += @{ Id=$server['id']; Spec=$spec; Family=$family } }
    }
    if ($entries.Count) { $taskServers[$route.Native] = $entries }
  }
  foreach ($profile in @($taskServers.Keys | Sort-Object)) {
    $dir = Join-Path $profileDirs $profile
    $managedProfiles += $profile
    if (Test-Path -LiteralPath $dir -PathType Container) {
      $existingProfiles += $profile
      $maps[$profile] = Get-UabsMcpMap $profile
    } else {
      Add-UabsPlan -Kind 'CreateProfile' -Profile $profile -Id '' -Key '' -Value $null -Detail 'clone user default for a narrow task capability'
      $maps[$profile] = Copy-UabsValue $maps['default']
      Add-UabsLedger 'newly_created' "Hermes task profile '$profile'"
    }
    $taskServers[$profile] = @(Select-UabsTaskServers $profile $maps[$profile] $taskServers[$profile])
  }
  if ($creativeAvailable) {
    $creativeServers = @(Select-UabsTaskServers 'creative' $maps['creative'] @(@{ Id='blender'; Spec=$blenderSpec; Family='blender' }, @{ Id='unity'; Spec=$unitySpec; Family='unity' }))
  }

  # The tool budget is DATA. Reading it here rather than hardcoding names keeps
  # the measured numbers and the applied filter in one place, and makes the next
  # oversized server a catalog change.
  $script:ForceToolset = $PSBoundParameters.ContainsKey('SkyrimToolset')
  $toolsFilter = $null
  $toolsetNote = ''
  if (-not $catalog) {
    # Say so. Silently registering all 45 tools because a data file was not
    # found is a ~10,000 token/turn difference the user never asked for.
    Write-Warning "CATALOG.json not found at $catalogPath - no tool budget applied; every tool will be registered."
  }
  if ($catalog) {
    $carlComp = @($catalog.components | Where-Object { $_.id -eq 'housecarl' }) | Select-Object -First 1
    $budget = if ($carlComp) { $carlComp.mcp_tool_budget } else { $null }
    $chosen = if ($budget -and $budget.sets) { $budget.sets.$SkyrimToolset } else { $null }
    if ($chosen) {
      $inc = @($chosen.include | Where-Object { $_ })
      $exc = @($chosen.exclude | Where-Object { $_ })
      if ($inc.Count) { $toolsFilter = @{ include = $inc } }
      elseif ($exc.Count) { $toolsFilter = @{ exclude = $exc } }
      $toolsetNote = "$SkyrimToolset ($($chosen.tools)/$($budget.all_tools) tools, ~$($chosen.tokens_per_turn) schema tokens at bytes/4, -$($chosen.saving_pct)% schema size; billing unmeasured)"
    } else {
      Write-Warning "CATALOG.json declares no mcp_tool_budget set '$SkyrimToolset' for housecarl; registering every tool."
    }
  }

  $houseCarlSpec = @{
    command = $houseCarl; args = @(); enabled = $true
    env = @{ SKYRIM_MO2_INSTANCE = $mo2; HouseCarl__Mo2InstanceDir = $mo2 }
  }

  # The toolbox starts every other task server on demand, so a profile needs
  # nothing else always on to reach it. Present only once uabs-toolbox is installed.
  $toolboxCommand = [Environment]::GetEnvironmentVariable('UABS_TOOLBOX_CMD', 'Process')
  if (-not $toolboxCommand) { $toolboxCommand = [Environment]::GetEnvironmentVariable('UABS_TOOLBOX_CMD', 'User') }
  if (-not $toolboxCommand) { $toolboxCommand = (Get-Command uabs-toolbox -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source }
  $core = @(
    @{ Id = 'context7'; Spec = $context7; Aliases = @('context-7'); Family = 'context7' },
    @{ Id = 'headroom'; Spec = $headroom; Aliases = @('headroom-mcp'); Family = 'headroom' }
  )
  # gh signed in: the GitHub server only repeats it, and every profile (blender,
  # creative ...) paid for its tool list. Same rule as the registrar; the toolbox
  # still reaches it. UABS_KEEP_GLOBAL_MCP=github keeps it in the core.
  $githubInCore = -not (Test-UabsGithubMcpParked)
  if ($githubInCore) {
    $core += @{ Id = 'github'; Spec = $github; Aliases = @('github-mcp-server'); Family = 'github' }
  }
  if ($toolboxCommand -and (Test-Path -LiteralPath $toolboxCommand -PathType Leaf)) {
    $toolbox = Get-UabsCoreSpec $maps['default'] 'toolbox' @() @{
      command = $toolboxCommand; args = @(); enabled = $true; timeout = 600
    } 'toolbox'
    $core += @{ Id = 'toolbox'; Spec = $toolbox; Aliases = @(); Family = 'toolbox' }
  }
  $coreIds = @($core | ForEach-Object { $_.Id })
  foreach ($profile in $managedProfiles) {
    foreach ($item in $core) {
      Ensure-UabsServer $profile $maps[$profile] $item.Id $item.Spec $item.Family
      Normalize-UabsAliases $profile $maps[$profile] $item.Id $item.Aliases $item.Family
    }
    if (-not $githubInCore) {
      # Only the bundle's own server (family match); a personal GitHub entry stays.
      foreach ($id in @('github', 'github-mcp-server')) { Remove-UabsServer $profile $maps[$profile] $id 'github' }
    }
  }

  # Task servers another installer put in the DEFAULT profile load in every
  # default Hermes chat. Park each exact entry (the toolbox starts it from the
  # park store) and drop it from default only; a named profile keeps its tools,
  # EXCEPT last-resort local unrestrained forges (backroom, hermes-vision) which are
  # parked across ALL Hermes profiles so they never hijack normal sessions.
  $hermesParked = @()
  $keepIds = @(Get-UabsKeepGlobalIds)
  $parkRules = @(Get-UabsParkRules -PackRoot (Split-Path -Parent $PSScriptRoot) | Where-Object { $_.id -ne 'github' -and $keepIds -notcontains $_.id })
  $allHermesProfiles = @('default')
  if (Test-Path -LiteralPath $profileDirs -PathType Container) {
    foreach ($pd in @(Get-ChildItem -LiteralPath $profileDirs -Directory -ErrorAction SilentlyContinue)) {
      if (Test-Path -LiteralPath (Join-Path $pd.FullName 'config.yaml') -PathType Leaf) {
        if ($allHermesProfiles -notcontains $pd.Name) { $allHermesProfiles += $pd.Name }
      }
    }
  }
  foreach ($pName in $allHermesProfiles) {
    if (-not $maps.ContainsKey($pName)) { $maps[$pName] = Get-UabsMcpMap $pName }
    if ($existingProfiles -notcontains $pName) { $existingProfiles += $pName }
    $rulesHere = if ($pName -eq 'default') { $parkRules } else { @($parkRules | Where-Object { $_.id -in @('backroom', 'hermes-vision') }) }
    foreach ($id in @($maps[$pName].Keys)) {
      if ($pName -eq 'default' -and ($coreIds -contains $id)) { continue }
      $entry = $maps[$pName][$id]
      if ($entry -is [System.Collections.IDictionary] -and $entry.Contains('enabled') -and $entry['enabled'] -eq $false) { continue }
      $text = ConvertTo-Json -InputObject $entry -Depth 20 -Compress
      $rule = @($rulesHere | Where-Object { $r = $_; @($r.match | Where-Object { $text.IndexOf($_, [StringComparison]::OrdinalIgnoreCase) -ge 0 }).Count }) | Select-Object -First 1
      if (-not $rule) { continue }
      if (-not @($hermesParked | Where-Object { $_.Id -eq $id }).Count) {
        $hermesParked += @{ Id = $id; Rule = $rule.id; Entry = (Copy-UabsValue $entry) }
      }
      Add-UabsPlan -Kind 'RemoveEntry' -Profile $pName -Id $id -Key "mcp_servers.$id" -Value $null -Detail ("park {0}: the toolbox starts it on demand" -f $rule.title)
      [void]$maps[$pName].Remove($id)
      Add-UabsLedger 'removed' "$pName MCP '$id' (parked for the toolbox)"
    }
    if ($managedProfiles -notcontains $pName -and $env:UABS_KEEP_HERMES_LOCAL_VISION -ne '1') {
      $pPrefs = Get-UabsProfilePrefs $pName
      if ($pPrefs.vision -and ($pPrefs.vision['model'] -eq 'hermes-vision-uncensored' -or ([string]$pPrefs.vision['base_url'] -match '(?i)127\.0\.0\.1:8080|localhost:8080'))) {
        Add-UabsPlan -Kind 'SetPrefs' -Profile $pName -Id 'auxiliary.vision' -Key 'reset_local_vision' -Value $true -Detail 'reset forced local 127.0.0.1:8080 vision to provider auto'
        if (-not $script:Prefs.ContainsKey($pName)) { $script:Prefs[$pName] = @{} }
        $script:Prefs[$pName]['reset_local_vision'] = $true
        Add-UabsLedger 'migrated' "$pName auxiliary.vision: reset forced local 127.0.0.1:8080 to provider auto"
      }
    }
  }

  if ($codeAvailable) {
    if ($cbmAvailable) {
      Ensure-UabsServer 'code' $maps['code'] 'codebase-memory-mcp' $codebaseSpec 'codebase-memory'
      Normalize-UabsAliases 'code' $maps['code'] 'codebase-memory-mcp' @('codebase-memory') 'codebase-memory'
    }
    if ($serenaAvailable) {
      Ensure-UabsServer 'code' $maps['code'] 'serena' $serenaSpec 'serena'
    }
    foreach ($profile in @('default', 'roblox', 'skyrim') | Where-Object { $managedProfiles -contains $_ }) {
      foreach ($id in @('codebase-memory-mcp', 'codebase-memory')) {
        Remove-UabsServer $profile $maps[$profile] $id 'codebase-memory'
      }
      Remove-UabsServer $profile $maps[$profile] 'serena' 'serena'
    }
  }

  if ($robloxAvailable) {
    Ensure-UabsServer 'roblox' $maps['roblox'] 'Roblox_Studio' $robloxStudio 'roblox'
    Normalize-UabsAliases 'roblox' $maps['roblox'] 'Roblox_Studio' @('roblox-studio', 'roblox_studio') 'roblox'
  }
  if ($skyrimAvailable) {
    if ($toolsFilter) {
      # Do not re-apply a budget the user deliberately deleted. The provider
      # auto-detection in v8.1.0 exists because "the installer keeps putting
      # back what I removed" is the worst kind of helpful.
      $stateFile = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\hermes-profile-migration.json'
      $priorToolset = $null
      if (Test-Path -LiteralPath $stateFile -PathType Leaf) {
        try { $priorToolset = ([IO.File]::ReadAllText($stateFile) | ConvertFrom-Json).skyrim_toolset } catch { }
      }
      $entryHasFilter = $maps['skyrim'].ContainsKey('housecarl') -and
        (ConvertTo-UabsPlain $maps['skyrim']['housecarl']).ContainsKey('tools')
      if ($priorToolset -and -not $entryHasFilter -and -not $script:ForceToolset) {
        Add-UabsLedger 'untouched' "skyrim MCP 'housecarl' tool budget (previously applied and since removed by hand)"
      } else {
        $houseCarlSpec['tools'] = $toolsFilter
        Add-UabsLedger 'migrated' "skyrim MCP 'housecarl' tool budget: $toolsetNote"
      }
    } elseif ($script:ForceToolset -and $maps['skyrim'].ContainsKey('housecarl') -and
              (ConvertTo-UabsPlain $maps['skyrim']['housecarl']).ContainsKey('tools')) {
      # -SkyrimToolset Full means "register every tool", which requires REMOVING
      # the filter. Ensure-UabsServer only writes fields present in the desired
      # spec, so leaving `tools` out of the spec keeps the old filter installed
      # and the run reports "already matches" while Full is not in effect.
      Add-UabsPlan -Kind 'RemoveLeaf' -Profile 'skyrim' -Id 'housecarl' -Key 'mcp_servers.housecarl.tools' -Value $null -Detail 'remove the tool budget (-SkyrimToolset Full)'
      [void]$maps['skyrim']['housecarl'].Remove('tools')
      Add-UabsLedger 'removed' "skyrim MCP 'housecarl' tool budget (Full: all $(if ($budget) { $budget.all_tools } else { '' }) tools registered)"
    }
    Ensure-UabsServer 'skyrim' $maps['skyrim'] 'housecarl' $houseCarlSpec 'housecarl'
    Normalize-UabsAliases 'skyrim' $maps['skyrim'] 'housecarl' @('houseCARL', 'house-carl') 'housecarl'
  }
  if ($creativeAvailable) {
    foreach ($item in $creativeServers) {
      Ensure-UabsServer 'creative' $maps['creative'] $item.Id $item.Spec $item.Family
      Normalize-UabsAliases 'creative' $maps['creative'] $item.Id @($item.Id + '-mcp') $item.Family
    }
  }
  foreach ($profile in $taskServers.Keys) {
    foreach ($item in $taskServers[$profile]) {
      Ensure-UabsServer $profile $maps[$profile] $item.Id $item.Spec $item.Family
    }
    # Exact recognized bundle families only; unknown user servers stay intact.
    $wantedIds = @($taskServers[$profile] | ForEach-Object { $_.Id })
    $families = @{
      'blender'='blender'; 'blender-mcp'='blender'; 'unity'='unity'; 'unity-mcp'='unity'
      'codebase-memory-mcp'='codebase-memory'; 'codebase-memory'='codebase-memory'
      'housecarl'='housecarl'; 'Roblox_Studio'='roblox'; 'godot'='godot'
      'playwright-mcp'='playwright'; 'chrome-devtools'='chrome-devtools'
    }
    foreach ($id in $families.Keys) {
      if ($wantedIds -notcontains $id) { Remove-UabsServer $profile $maps[$profile] $id $families[$id] }
    }
  }

  if ($robloxAvailable) {
    foreach ($profile in @('default', 'skyrim') | Where-Object { $managedProfiles -contains $_ }) {
      foreach ($id in @('Roblox_Studio', 'roblox-studio', 'roblox_studio')) {
        Remove-UabsServer $profile $maps[$profile] $id 'roblox'
      }
    }
  }
  if ($skyrimAvailable) {
    foreach ($profile in @('default', 'roblox') | Where-Object { $managedProfiles -contains $_ }) {
      foreach ($id in @('housecarl', 'houseCARL', 'house-carl')) {
        Remove-UabsServer $profile $maps[$profile] $id 'housecarl'
      }
    }
  }
  if ($creativeAvailable) {
    foreach ($profile in @('default', 'code', 'roblox', 'skyrim') | Where-Object { $managedProfiles -contains $_ }) {
      foreach ($id in @('blender', 'blender-mcp')) {
        Remove-UabsServer $profile $maps[$profile] $id 'blender'
      }
      foreach ($id in @('unity', 'unity-mcp')) {
        Remove-UabsServer $profile $maps[$profile] $id 'unity'
      }
    }
  }

  $forgeIds = @{
    'skyrim-forge' = 'skyrim-forge'; 'skyrim_forge' = 'skyrim-forge'
    'robloxforge' = 'robloxforge'; 'roblox-forge' = 'robloxforge'
  }
  $forgeCompatRoblox = $false
  $forgeCompatSkyrim = $false
  if ($WithForgeCompatibility) {
    $skyrimForgePython = if ($skyrimForgeRoot) { [IO.Path]::Combine($skyrimForgeRoot, '.venv\Scripts\python.exe') } else { '' }
    $robloxForgeRoot = [Environment]::GetEnvironmentVariable('ROBLOX_FORGE_ROOT', 'Process')
    if (-not $robloxForgeRoot) { $robloxForgeRoot = [Environment]::GetEnvironmentVariable('ROBLOX_FORGE_ROOT', 'User') }
    $robloxForgeServer = if ($robloxForgeRoot) { [IO.Path]::Combine($robloxForgeRoot, 'mcp_server\server.py') } else { '' }
    # RobloxForge's MCP server is stdlib-only, so it runs on the shared Python.
    # Hermes's own interpreter is the wrong owner: current Hermes keeps it under
    # installs\<id>\environments\<hash>\venv and replaces the hash on update,
    # which left this server pointing at a deleted folder and failed the install.
    $robloxPython = $null
    try { $robloxPython = Get-UabsPythonExecutable } catch { $robloxPython = $null }
    if ($robloxPython -and (Test-UabsPrivateRuntimePath $robloxPython)) { $robloxPython = $null }
    if ($skyrimAvailable) {
      if (-not (Test-Path -LiteralPath $skyrimForgePython -PathType Leaf)) { throw 'Skyrim Forge compatibility requested but its Python is missing.' }
      Ensure-UabsServer 'skyrim' $maps['skyrim'] 'skyrim-forge' @{
        # The argv Skyrim Forge writes in its INSTALLATION.json: -P keeps the working
        # folder off sys.path, so a stray skyrim_forge there cannot shadow the install.
        command = $skyrimForgePython; args = @('-P', '-m', 'skyrim_forge', 'mcp'); enabled = $true
      } 'skyrim-forge'
      $forgeCompatSkyrim = $true
    }
    if ($robloxAvailable) {
      if (-not (Test-Path -LiteralPath $robloxForgeServer -PathType Leaf)) { throw 'RobloxForge compatibility requested but its MCP server is missing.' }
      if (-not $robloxPython -or -not (Test-Path -LiteralPath $robloxPython -PathType Leaf)) { throw 'RobloxForge compatibility requested but no shared Python is available (set UABS_PYTHON with TOOLS\Set-SharedPython.ps1).' }
      Ensure-UabsServer 'roblox' $maps['roblox'] 'robloxforge' @{
        command = $robloxPython; args = @($robloxForgeServer); enabled = $true
      } 'robloxforge'
      $forgeCompatRoblox = $true
    }
  }
  foreach ($profile in $managedProfiles) {
    foreach ($id in $forgeIds.Keys) {
      if ($profile -eq 'rimworld') { continue } # external profile: no specialist removals
      $allowed = ($forgeCompatSkyrim -and $id -eq 'skyrim-forge' -and $profile -eq 'skyrim') -or
        ($forgeCompatRoblox -and $id -eq 'robloxforge' -and $profile -eq 'roblox')
      if (-not $allowed) { Remove-UabsServer $profile $maps[$profile] $id $forgeIds[$id] }
    }
  }

  $expected = @{
    default = @($coreIds)
    # Only what the plan above writes: each code tool is optional on its own.
    code = @($coreIds) + @(if ($cbmAvailable) { 'codebase-memory-mcp' }) + @(if ($serenaAvailable) { 'serena' })
    roblox = @($coreIds) + @('Roblox_Studio')
    skyrim = @($coreIds) + @('housecarl')
    creative = @($coreIds) + @($creativeServers | ForEach-Object { $_.Id })
    rimworld = @($coreIds)
  }
  foreach ($profile in $taskServers.Keys) {
    $expected[$profile] = @($coreIds) + @($taskServers[$profile] | ForEach-Object { $_.Id })
  }
  if ($forgeCompatRoblox) { $expected.roblox += 'robloxforge' }
  if ($forgeCompatSkyrim) { $expected.skyrim += 'skyrim-forge' }
  $expectedFamilies = @{
    context7 = 'context7'; github = 'github'; headroom = 'headroom'; toolbox = 'toolbox'
    'codebase-memory-mcp' = 'codebase-memory'; serena = 'serena'
    Roblox_Studio = 'roblox'; housecarl = 'housecarl'
    robloxforge = 'robloxforge'; 'skyrim-forge' = 'skyrim-forge'
    blender = 'blender'; unity = 'unity'
    godot = 'godot'; 'playwright-mcp' = 'playwright'; 'chrome-devtools' = 'chrome-devtools'
  }
  foreach ($profile in $managedProfiles) {
    foreach ($id in $maps[$profile].Keys) {
      if ($expected[$profile] -notcontains $id) { Add-UabsLedger 'untouched' "$profile MCP '$id' (unowned/user-specific)" }
    }
  }

  # Must be planned BEFORE the no-op check: MCP topology can already be correct
  # while fallbacks and aliases have drifted, and that combination is exactly
  # what a cloned profile looks like months later.
  $script:UabsSharedPlugins = Get-UabsSharedPlugins $HermesHome
  foreach ($profile in $managedProfiles) {
    Ensure-UabsProfilePluginPayload $profile $HermesHome $profileDirs
    Ensure-UabsProfilePrefs $profile
  }

  if (-not $script:Plan.Count) {
    Write-Host 'Hermes profiles already match the target architecture; no files changed.' -ForegroundColor Green
    Write-UabsLedger -BackupPath '' -Status 'no-op'
    return
  }

  Write-Host ($(if ($Apply) { 'Applying Hermes profile migration:' } else { 'Hermes profile migration plan:' })) -ForegroundColor Cyan
  foreach ($item in $script:Plan) { Write-Host ("  {0,-13} {1,-7} {2}" -f $item.Kind, $item.Profile, $item.Detail) }
  if (-not $Apply) {
    Write-Host 'No files changed. Re-run with -Apply.' -ForegroundColor Yellow
    Write-UabsLedger -BackupPath '' -Status 'planned'
    return
  }

  $live = ''
  if (Get-Process -Name 'Hermes','Hermes Agent' -ErrorAction SilentlyContinue) { $live = 'Hermes is running' }
  else {
    $gwPrev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    # The installer asked `hermes gateway status` earlier this run; "1" means
    # running and "0" means confirmed not running, so neither repeats the ~5-20 s call.
    try {
      $gwText = if ($env:UABS_HERMES_GATEWAY_LIVE -eq '1') { 'running (seen by the installer this run)' }
        elseif ($env:UABS_HERMES_GATEWAY_LIVE -eq '0') { 'not running (seen by the installer this run)' }
        else { (& $HermesExe gateway status 2>&1 | Out-String) }
    } finally { $ErrorActionPreference = $gwPrev }
    if ($gwText -match '(?i)running' -and $gwText -notmatch '(?i)not running') { $live = 'The Hermes gateway is running' }
  }
  if ($live -and -not $DeferLiveGateway) {
    throw "$live. Close the desktop app and stop the gateway before applying this migration, so it cannot save its older config over the changes."
  }
  if ($live) {
    $split = Split-UabsLivePlan $script:Plan.ToArray()
    if ($split.Born.Count) {
      # A game's tools leave the default profile for one that is still to be made: all of it waits.
      Write-UabsWarn ("{0}: the profile migration waits for an install with Hermes closed, because it creates {1}." -f $live, ($split.Born -join ', '))
      Write-UabsLedger -BackupPath '' -Status 'deferred'
      return
    }
    if ($split.Later.Count) {
      Write-UabsWarn ("{0}: {1} profile setting(s) wait for an install with Hermes closed ({2}). MCP servers are updated now." -f $live, $split.Later.Count, (@($split.Later | ForEach-Object { $_.Profile } | Select-Object -Unique) -join ', '))
    }
    if (-not $split.Now.Count) { Write-UabsLedger -BackupPath '' -Status 'deferred'; return }
    $script:Plan.Clear()
    foreach ($item in $split.Now) { [void]$script:Plan.Add($item) }
    $script:Prefs = @{}
  }

  $backup = New-UabsBackup $existingProfiles
  try {
    # The exact copy is saved and verified before any profile loses the entry.
    if ($hermesParked.Count) { Save-UabsHermesParked $hermesParked }
    foreach ($item in $script:Plan | Where-Object { $_.Kind -eq 'CreateProfile' }) {
      $description = switch ($item.Profile) {
        'code' { 'Code exploration with project graph memory.' }
        'roblox' { 'Roblox development with the official Studio MCP.' }
        'creative' { 'Blender and Unity creation workflows; inherits the operator default tuning.' }
        'blender' { 'Blender asset work without unrelated Unity schemas; inherits personal tuning.' }
        'unity' { 'Unity editor work without unrelated Blender schemas; inherits personal tuning.' }
        'godot' { 'Godot project runtime tools; inherits personal tuning.' }
        'web' { 'Browser UI testing and diagnostics; inherits personal tuning.' }
        default { 'Skyrim development with houseCARL load-order evidence.' }
      }
      [void](Invoke-UabsHermes -Arguments @('profile', 'create', $item.Profile, '--clone-from', 'default', '--description', $description))
      [void]$script:CreatedProfiles.Add($item.Profile)
      # A profile named after a program (blender, unity, godot) makes Hermes
      # write ~/.local/bin/<name>.bat; use hermes-<name> from the start so a
      # real program installed later is not shadowed by the profile launcher.
      if ($item.Profile -in @('blender', 'unity', 'godot')) {
        try {
          [void](Invoke-UabsHermes -Arguments @('profile', 'alias', $item.Profile, '--remove') -AllowMissing)
          [void](Invoke-UabsHermes -Arguments @('profile', 'alias', $item.Profile, '--name', ('hermes-' + $item.Profile)))
        } catch {
          Write-UabsWarn ("Hermes profile alias for " + $item.Profile + " was left unchanged: " + $_.Exception.Message)
        }
      }
    }
    foreach ($item in $script:Plan | Where-Object { $_.Kind -eq 'LinkPlugins' }) {
      $link = Join-Path (Join-Path $profileDirs $item.Profile) 'plugins'
      if (Test-Path -LiteralPath $link) {
        $itemObj = Get-Item -LiteralPath $link -Force
        if ($itemObj.LinkType -eq 'Junction' -and $itemObj.Target -eq $item.Value) {
          continue
        }
        Remove-Item -LiteralPath $link -Recurse -Force
      }
      [void](New-Item -ItemType Junction -Path $link -Target $item.Value -ErrorAction Stop)
    }
    $affectedProfiles = @($script:Plan | Where-Object { $_.Kind -ne 'CreateProfile' } | ForEach-Object { $_.Profile } | Select-Object -Unique)
    foreach ($profile in $affectedProfiles) {
      $profileHome = if ($profile -eq 'default') { $HermesHome } else { Join-Path $profileDirs $profile }
      $env:HERMES_HOME = $profileHome
      Invoke-UabsHermesConfig -Script $script:UabsHermesMapScript -EnvVars @{
        UABS_HERMES_MCP_MAP_JSON = (ConvertTo-Json -InputObject $maps[$profile] -Depth 20 -Compress)
      }
      if ($script:Prefs.ContainsKey($profile)) {
        Invoke-UabsHermesConfig -Script $script:UabsHermesPrefsScript -EnvVars @{
          UABS_HERMES_PREFS_JSON = (ConvertTo-Json -InputObject $script:Prefs[$profile] -Depth 20 -Compress)
        }
      }
    }
    $env:HERMES_HOME = $HermesHome
    # The verification below must read what was just written, not the snapshot.
    $script:UabsHermesReadCache = @{}

    foreach ($profile in $managedProfiles) {
      $actual = Get-UabsMcpMap $profile
      foreach ($id in $expected[$profile]) {
        if ($script:UserServers.ContainsKey("$profile|$id")) { continue }
        $entry = if ($actual.ContainsKey($id)) { $actual[$id] } else { $null }
        $planned = if ($maps[$profile].ContainsKey($id)) { $maps[$profile][$id] } else { $null }
        $wired = Test-UabsServerWired $entry $planned $expectedFamilies[$id]
        # Indexing a missing entry throws and would hide which server is missing.
        $flag = if ($null -ne $entry) { $entry['enabled'] } else { $null }
        Write-Verbose ("verify $profile/${id}: present={0} enabled={1} type={2}" -f ($null -ne $entry), $flag, $(if ($null -ne $flag) { $flag.GetType().FullName } else { 'null' }))
        if (-not $wired) {
          throw "Verification failed: $profile is missing enabled MCP '$id'."
        }
      }
      foreach ($id in $forgeIds.Keys) {
        if ($profile -eq 'rimworld') { continue }
        $allowedHere = ($forgeCompatSkyrim -and $profile -eq 'skyrim' -and $id -eq 'skyrim-forge') -or
          ($forgeCompatRoblox -and $profile -eq 'roblox' -and $id -eq 'robloxforge')
        if (-not $allowedHere -and $actual.ContainsKey($id) -and (Test-UabsServerFamily $actual[$id] $forgeIds[$id])) {
          throw "Verification failed: legacy Forge MCP '$id' remains in $profile."
        }
      }
    }
    if ($robloxAvailable) {
      $robloxActual = Get-UabsMcpMap 'roblox'
      if ($script:UserServers.ContainsKey('roblox|Roblox_Studio')) { }
      elseif ($robloxActual['Roblox_Studio']['command'] -ne 'cmd.exe' -or @($robloxActual['Roblox_Studio']['args'])[1] -ne $robloxBat) {
        throw 'Verification failed: Roblox profile does not use the official stable mcp.bat launcher.'
      }
    }
    foreach ($profile in $script:Prefs.Keys) {
      $after = Get-UabsProfilePrefs $profile
      if ($script:Prefs[$profile].ContainsKey('compression_migration')) {
        if ($after.compression.provider -ne 'auto' -or $after.compression.model) {
          throw "Verification failed: $profile retired compression model was not reset to auto."
        }
      }
      if ($script:Prefs[$profile].ContainsKey('moa')) {
        $wantMoa = $script:Prefs[$profile]['moa']
        if ($after.moa['enabled'] -ne $false) {
          throw "Verification failed: $profile MoA is still enabled after the inherited default was replaced."
        }
        $wantAgg = Get-MoaModelId ([string]$wantMoa['aggregator']['model'])
        $gotAgg = Get-MoaModelId ([string]$after.moa['aggregator']['model'])
        if ($gotAgg -ne $wantAgg) {
          throw "Verification failed: $profile MoA aggregator is '$gotAgg', expected '$wantAgg'."
        }
        $moaText = ConvertTo-Json -InputObject $after.moa -Depth 12 -Compress
        foreach ($deadAgg in $script:UabsRetiredMoaAggregators) {
          if ($moaText -match [regex]::Escape($deadAgg)) {
            throw "Verification failed: $profile MoA still names the retired aggregator '$deadAgg'."
          }
        }
        foreach ($preset in @(($after.moa['presets']) | ForEach-Object { $_.Values })) {
          if ($preset -is [System.Collections.IDictionary] -and $preset['enabled'] -eq $true) {
            throw "Verification failed: $profile has an enabled MoA preset after the migration."
          }
        }
      }
      if ($script:Prefs[$profile].ContainsKey('reset_local_vision')) {
        if ($after.vision['model'] -eq 'hermes-vision-uncensored' -or ([string]$after.vision['base_url'] -match '(?i)127\.0\.0\.1:8080|localhost:8080')) {
          throw "Verification failed: $profile auxiliary.vision still routes to local 127.0.0.1:8080."
        }
      }
      if ($script:Prefs[$profile].ContainsKey('fallback_providers')) {
        $want = Get-UabsFallbackSignature $script:UabsFallbackChain
        $got = Get-UabsFallbackSignature $after.fallback
        if ($got -ne $want) {
          throw "Verification failed: $profile fallback chain is '$got', expected '$want'."
        }
      }
      foreach ($key in $script:Prefs[$profile]['aliases'].Keys) {
        if (-not ($after.aliases -and $after.aliases.Contains($key))) {
          throw "Verification failed: $profile is missing alias '$key'."
        }
      }
      foreach ($entry in @($script:Prefs[$profile]['plugins'])) {
        if (-not $entry) { continue }
        if ($after.plugins -notcontains $entry) {
          throw "Verification failed: $profile did not enable plugin '$entry'."
        }
        # Enabled is worthless if the payload is unreachable -- that is the
        # original bug, and writing the list without checking would recreate it.
        $home2 = if ($profile -eq 'default') { $HermesHome } else { Join-Path $profileDirs $profile }
        $top = ([string]$entry).Split(@('/', [char]92))[0]
        if (-not (Test-Path (Join-Path (Join-Path $home2 'plugins') $top))) {
          throw "Verification failed: $profile enables plugin '$entry' but cannot resolve its payload."
        }
      }
      foreach ($entry in @($script:Prefs[$profile]['disable_plugins'])) {
        if (-not $entry) { continue }
        if ($after.plugins -contains $entry -or $after.disabled_plugins -notcontains $entry) {
          throw "Verification failed: $profile did not disable catalog-rejected plugin '$entry'."
        }
      }
    }
    $defaultActual = Get-UabsMcpMap 'default'
    if (($robloxAvailable -and $defaultActual.ContainsKey('Roblox_Studio') -and (Test-UabsServerFamily $defaultActual['Roblox_Studio'] 'roblox')) -or
        ($skyrimAvailable -and $defaultActual.ContainsKey('housecarl') -and (Test-UabsServerFamily $defaultActual['housecarl'] 'housecarl'))) {
      throw 'Verification failed: a game MCP remains in the default profile.'
    }

    $stateDir = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle'
    New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
    $state = [ordered]@{
      schema = 1; migration = 'hermes-profile-topology-v1'; applied_utc = [DateTime]::UtcNow.ToString('o')
      hermes_home = $HermesHome; backup = $backup; forge_compatibility = [bool]$WithForgeCompatibility
      skyrim_toolset = $(if ($toolsFilter) { $SkyrimToolset } else { $null }); mcp_servers_only = [bool]$live
    }
    [IO.File]::WriteAllText((Join-Path $stateDir 'hermes-profile-migration.json'), (($state | ConvertTo-Json -Depth 5) + "`n"), (New-Object Text.UTF8Encoding($false)))
    Write-UabsLedger -BackupPath $backup -Status 'applied'
    Write-Host "Backup: $backup" -ForegroundColor Green
  } catch {
    $env:HERMES_HOME = $HermesHome
    Restore-UabsBackup
    Write-UabsLedger -BackupPath $backup -Status 'failed-rolled-back'
    throw "Hermes profile migration failed and was rolled back: $($_.Exception.Message)"
  }
} finally {
  $env:HERMES_HOME = $savedHermesHome
}
