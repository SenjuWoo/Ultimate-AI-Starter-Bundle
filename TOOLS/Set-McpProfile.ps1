<#
.SYNOPSIS
  Turn a named set of MCP servers on or off, for one project, across providers.

.DESCRIPTION
  Skills load bodies on demand; MCP loading depends on the host. Native tool
  filters, deferred discovery and caching change actual usage. Keep optional
  servers scoped to task evidence, not to an assumed universal token charge.

  Two words that are not the same thing, and 7.9.5 shipped them conflated:

    INSTALLED  the executable exists on disk. Costs disk. Costs no context.
    ENABLED    an entry is configured. Trust, connection and tool filtering
               still determine what is callable in a particular session.

  7.9.5 wrote every capability profile with scope "global", so enabling one for
  a single project registered it machine-wide until someone ran -Disable by
  hand. Since 7.9.6 a profile is wired for ONE project, using each provider's
  own project mechanism:

    Claude   projects["<abs path>"].mcpServers in ~/.claude.json
    Grok     <project>\.grok\config.toml
    Codex    <project>/.codex/config.toml (trusted projects only)
    Kimi     <project>/.kimi-code/mcp.json (trusted workspaces only)
    Hermes   native named profiles, not path-scoped project config

  Hermes is skipped with the reason printed rather than registered machine-wide
  behind a comment that says "project-scoped". -Global is the explicit opt-in,
  and it says what it costs. Hermes' profiles are
  owned separately by Migrate-HermesProfiles.ps1; Forge MCPs stay
  out of those native profiles unless compatibility is explicitly requested.

  A profile whose requirements are not met is skipped with the reason printed,
  never written as a config entry that fails on first call. A provider that
  cannot spawn a server just shows no tools and says nothing about why, which is
  the single most expensive failure mode this pack has.

  Servers a tool's own installer registered machine-wide (RimWorldForge,
  AvatarForge, Melty ...) put their tool list in every chat. -Park saves an exact
  copy and removes the machine-wide entry; -Auto (markers match) or -Unpark puts
  the same entry back for ONE project. Nothing is uninstalled; credentials in a
  parked entry are never printed.

  -Park -Server <id> also parks a named server that is registered machine-wide
  while the toolbox can start it too (a capability-profile server such as
  skyrim-forge that its own installer registered for every chat). The doctor
  names these; plain -Park, which the installer runs unattended, leaves them.

.EXAMPLE
  Set-McpProfile.ps1 -List
  Set-McpProfile.ps1 -Detect  -Path C:\code\my-app
  Set-McpProfile.ps1 -Auto    -Path C:\code\my-app
  Set-McpProfile.ps1 -Enable  code-intel -Path C:\code\my-app
  Set-McpProfile.ps1 -Enable  code-intel -Global
  Set-McpProfile.ps1 -Disable code-intel
  Set-McpProfile.ps1 -Park -CheckOnly
  Set-McpProfile.ps1 -Park
  Set-McpProfile.ps1 -Park -Server skyrim-forge
  Set-McpProfile.ps1 -Unpark rimworldforge -Path C:\mods\MyRimWorldMod
#>
[CmdletBinding(DefaultParameterSetName = 'List')]
param(
  [Parameter(ParameterSetName = 'List')][switch]$List,
  [Parameter(ParameterSetName = 'Detect')][switch]$Detect,
  [Parameter(ParameterSetName = 'Auto')][switch]$Auto,
  [Parameter(ParameterSetName = 'Repair')][switch]$Repair,
  [Parameter(ParameterSetName = 'Park', Mandatory = $true)][switch]$Park,
  [Parameter(ParameterSetName = 'Park')][string[]]$Server,
  [Parameter(ParameterSetName = 'Unpark', Mandatory = $true)][string[]]$Unpark,
  [Parameter(ParameterSetName = 'Task', Mandatory = $true)][string[]]$Task,
  [Parameter(ParameterSetName = 'Task')][switch]$Plan,
  [Parameter(ParameterSetName = 'TaskList')][switch]$ListTasks,
  [Parameter(ParameterSetName = 'Enable', Mandatory = $true)][string[]]$Enable,
  [Parameter(ParameterSetName = 'Disable', Mandatory = $true)][string[]]$Disable,
  [string]$Path,
  [switch]$Global,
  [string[]]$Providers = @('Claude', 'Grok', 'Codex', 'Kimi', 'Hermes', 'Antigravity', 'GrokBot'),
  [string]$PackRoot,
  [int]$GrokMcpBudget = 6,
  [switch]$CheckOnly,
  # With -Enable: bring the entries up to date but leave a server the user
  # switched off switched off. -Repair passes it; -Auto and -Task always do so.
  [switch]$KeepUserState,
  # Servers not to build or download now, by id or catalog component; '*' is all of them.
  # An offline install passes '*'; -Repair adds one whose install failed, so that a second
  # project does not wait for the same failure.
  [string[]]$NoInstall = @()
)

$ErrorActionPreference = 'Stop'
# Only the profiles named by an explicit -Enable are switched on (set right
# before they are written); repair, detection and migrations keep the user's choice.
$script:keepSwitchedOff = $true

if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
# Load the shared runtime resolver before the MCP writer. The writer deliberately
# replaces the smaller path helpers below, while keeping Get-UabsPythonExecutable.
. ([IO.Path]::Combine($PSScriptRoot, 'UABS-Common.ps1'))
. (Join-Path $PSScriptRoot 'UABS-Mcp-Write.ps1')
. ([IO.Path]::Combine($PSScriptRoot, 'UABS-Mcp-Park.ps1'))

# Accept both -Providers Claude,Codex (one comma string, which is what
# powershell.exe -File produces) and -Providers @('Claude','Codex').
if ($Providers.Count -eq 1 -and $Providers[0] -match ',') { $Providers = $Providers[0] -split ',' }
$Providers = @($Providers | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$NoInstall = @($NoInstall | Where-Object { $_ } | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() })
# Servers this run registered as the bundle's, and those it found taken by an entry of the user.
$script:bundleServers = @{}
$script:userServers = @{}

$profilesPath = Join-UabsPath $PackRoot 'BUNDLED-TOOLS\PROFILES.json'
if (-not (Test-UabsPath -LiteralPath $profilesPath -PathType Leaf)) {
  throw "PROFILES.json not found at $profilesPath. Pass -PackRoot <pack root>."
}

function Write-Head([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Write-Ok([string]$m)   { Write-Host "  OK  $m" -ForegroundColor Green }
function Write-Skip([string]$m) { Write-Host "  --  $m" -ForegroundColor Yellow }

function ConvertTo-UabsHashtable {
  <# Windows PowerShell 5.1 has no ConvertFrom-Json -AsHashtable, and the writer
     needs hashtables so it can ask .Contains() about optional keys. #>
  param($InputObject)
  if ($null -eq $InputObject) { return $null }
  if ($InputObject -is [System.Collections.IDictionary]) {
    $out = @{}
    foreach ($k in $InputObject.Keys) { $out[$k] = ConvertTo-UabsHashtable $InputObject[$k] }
    return $out
  }
  if ($InputObject -is [string] -or $InputObject.GetType().IsValueType) { return $InputObject }
  if ($InputObject -is [System.Collections.IEnumerable]) {
    return @(foreach ($item in $InputObject) { ConvertTo-UabsHashtable $item })
  }
  if ($InputObject -is [System.Management.Automation.PSCustomObject]) {
    $out = @{}
    foreach ($p in $InputObject.PSObject.Properties) { $out[$p.Name] = ConvertTo-UabsHashtable $p.Value }
    return $out
  }
  return $InputObject
}

$catalog = ConvertTo-UabsHashtable ([IO.File]::ReadAllText($profilesPath) | ConvertFrom-Json)
$allProfiles = @($catalog['profiles'])

# One recipe source feeds both the portable skill and executable selection.
$taskPlan = $null
if ($PSCmdlet.ParameterSetName -in @('Task', 'TaskList')) {
  $recipesPath = Join-UabsPath $PackRoot '_CANONICAL-SKILLS\capability-profiles\references\task-recipes.json'
  $recipes = [IO.File]::ReadAllText($recipesPath) | ConvertFrom-Json
  if ($ListTasks) {
    $recipes.tasks | Select-Object id, when, @{n='profiles'; e={$_.profiles -join ', '}}
    return
  }
  if (-not $Path) { $Path = (Get-Location).Path }
  if (-not (Test-UabsPath -LiteralPath $Path -PathType Container)) { throw "Project directory does not exist: $Path" }
  $Path = (Resolve-Path -LiteralPath $Path).Path.TrimEnd('\', '/')
  $selected = @(foreach ($id in @($Task | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() })) {
    $match = @($recipes.tasks | Where-Object { $_.id -eq $id })
    if ($match.Count -ne 1) { throw "Unknown task '$id'. Use -ListTasks." }
    $match[0]
  })
  $taskPlan = [ordered]@{
    tasks = @($selected.id | Select-Object -Unique)
    path = $Path
    profiles = @($selected | ForEach-Object { $_.profiles } | Select-Object -Unique)
    skills = @($selected | ForEach-Object { $_.skills } | Select-Object -Unique)
    cli = @($selected | ForEach-Object { $_.cli } | Select-Object -Unique)
    hermes_profiles = @($selected.hermes_profile | Where-Object { $_ -ne 'default' } | Select-Object -Unique)
    checks = @($selected | ForEach-Object { $_.checks } | Select-Object -Unique)
    notes = @($selected | ForEach-Object { $_.notes } | Select-Object -Unique)
  }
  if (-not $taskPlan.hermes_profiles.Count) { $taskPlan.hermes_profiles = @('default') }
  foreach ($id in $taskPlan.profiles) {
    if (@($allProfiles | Where-Object { $_['id'] -eq $id }).Count -ne 1) { throw "Recipe references unknown profile '$id'" }
  }
  if ($Plan) { $taskPlan | ConvertTo-Json -Depth 8; return }
  Write-Host ('Task skills (load for the relevant phase): ' + ($taskPlan.skills -join ', ')) -ForegroundColor Cyan
  Write-Host ('CLI capabilities: ' + ($taskPlan.cli -join ', ')) -ForegroundColor DarkGray
  foreach ($note in $taskPlan.notes) { Write-Host ('  ' + $note) -ForegroundColor Yellow }
  if ($Providers -contains 'Hermes') {
    Write-Host ('Hermes native phase profiles: ' + ($taskPlan.hermes_profiles | ForEach-Object { 'hermes -p ' + $_ }) -join '; ') -ForegroundColor Yellow
    Write-Host '  Profiles do not switch an already-running chat. Use available CLIs now; restart in the needed named profile for editor MCPs.' -ForegroundColor Yellow
  }
}

# Profiles that were renamed. The old id has to keep resolving, or every stored
# state, script and habit that names it breaks on upgrade.
$script:UabsProfileAliases = @{ 'code-deep' = 'code-intel' }

# Profiles this pack has WITHDRAWN. Deleting a profile definition does not
# un-register its servers from the machines that enabled it: the entry keeps
# starting and keeps costing its tool schemas, with nothing left in the catalog
# able to turn it off. Each one here is un-registered on the next run, using the
# server ids the state recorded -- so a server the user configured themselves,
# which is not in that state, is never touched.
$script:UabsRetiredProfiles = @{
  'cloud' = 'Supabase: withdrawn in 7.9.7. It was the only profile here needing an account and a personal access token.'
}

function Resolve-UabsProfileId([string]$Id) {
  if ($script:UabsProfileAliases.ContainsKey($Id)) { return $script:UabsProfileAliases[$Id] }
  return $Id
}

function Get-UabsProfile([string]$Id) {
  $wanted = Resolve-UabsProfileId $Id
  $hit = @($allProfiles | Where-Object { $_['id'] -eq $wanted })
  if (-not $hit.Count) {
    throw ("Unknown profile '{0}'. Known: {1}" -f $Id, (($allProfiles | ForEach-Object { $_['id'] }) -join ', '))
  }
  return $hit[0]
}

function Get-UabsProfileScope($ProfileDef, $Server) {
  # A server may narrow its profile's scope but never widen it. The default is
  # 'project': a capability server that is useful everywhere belongs in the
  # always-on core, not here.
  if ($Server.Contains('scope') -and $Server['scope']) { return $Server['scope'] }
  if ($ProfileDef.Contains('scope') -and $ProfileDef['scope']) { return $ProfileDef['scope'] }
  return 'project'
}

# Directories that hold someone else's code. A marker inside one of these is
# a vendored dependency's, not this project's, and matching it is the false
# positive the old top-level-only rule existed to avoid.
$script:UabsDetectSkipDirs = @(
  'node_modules', '.git', '.hg', '.svn', 'vendor', 'dist', 'build', 'out',
  'target', '__pycache__', '.venv', 'venv', '.tox', '.gradle', 'Packages',
  'bin', 'obj', '.next', '.cache', 'site-packages'
)

function Test-UabsProfileMarkersIn($d, [string]$Dir) {
  if ($d.Contains('files')) {
    foreach ($f in @($d['files'])) {
      if (Test-UabsPath -LiteralPath (Join-UabsPath $Dir $f)) { return $true }
    }
  }
  if ($d.Contains('globs')) {
    foreach ($g in @($d['globs'])) {
      if (Get-ChildItem -LiteralPath $Dir -Filter $g -File -ErrorAction SilentlyContinue | Select-Object -First 1) { return $true }
    }
  }
  if ($d.Contains('json')) {
    foreach ($probe in @($d['json'])) {
      $file = Join-UabsPath $Dir $probe['path']
      if (-not (Test-UabsPath -LiteralPath $file -PathType Leaf)) { continue }
      try {
        $obj = [IO.File]::ReadAllText($file) | ConvertFrom-Json
        $prop = $obj.PSObject.Properties[[string]$probe['property']]
        if ($prop -and @($probe['equals']) -contains [string]$prop.Value) { return $true }
      } catch { }
    }
  }
  if ($d.Contains('json_has_any')) {
    foreach ($probe in @($d['json_has_any'])) {
      $file = Join-UabsPath $Dir $probe['path']
      if (-not (Test-UabsPath -LiteralPath $file -PathType Leaf)) { continue }
      try {
        $obj = [IO.File]::ReadAllText($file) | ConvertFrom-Json
        foreach ($property in @($probe['properties'])) {
          $bucket = $obj.PSObject.Properties[[string]$property]
          if (-not $bucket -or -not $bucket.Value) { continue }
          $present = @($bucket.Value.PSObject.Properties.Name)
          if (@($probe['names'] | Where-Object { $present -contains [string]$_ }).Count) { return $true }
        }
      } catch { }
    }
  }
  return $false
}

function Test-UabsProfileDetected($ProfileDef, [string]$ProjectPath) {
  <# The project root, THEN its immediate subdirectories -- depth 1, never
     recursive.

     Root-only was the original rule, for two good reasons: a recursive scan
     of a large tree is slow, and it matches markers belonging to vendored
     dependencies. Both still hold. What it missed is the shape people
     actually work in: a WORKSPACE whose children are the projects.

     Measured 2026-08-27 on the maintainer's Skyrim workspace: 45 mod
     directories holding 327 .esp and 5,877 .psc files, and -Detect reported
     "no profile markers found" because none of them sit at the root. The
     agent then failed on missing houseCARL and Forge tools with nothing to
     suggest, which is the failure this whole area exists to prevent.

     Depth 1 keeps the cost bounded and keeps the vendored-dependency
     objection answered: those live deeper, and the obvious ones are skipped
     by name regardless. #>
  if ([string]::IsNullOrEmpty($ProjectPath)) { return $false }
  if (-not (Test-UabsPath -LiteralPath $ProjectPath -PathType Container)) { return $false }
  $d = $null
  if ($ProfileDef.Contains('detect')) { $d = $ProfileDef['detect'] }
  if (-not $d) { return $false }

  if (Test-UabsProfileMarkersIn $d $ProjectPath) { return $true }

  $children = @()
  try {
    $children = @(Get-ChildItem -LiteralPath $ProjectPath -Directory -ErrorAction SilentlyContinue |
                  Where-Object { $script:UabsDetectSkipDirs -notcontains $_.Name -and -not $_.Name.StartsWith('.') } |
                  Select-Object -First 250)
  } catch { $children = @() }
  foreach ($child in $children) {
    if (Test-UabsProfileMarkersIn $d $child.FullName) { return $true }
  }
  return $false
}

# ---- state -----------------------------------------------------------------
# v1 was a flat map of profile id -> { enabled_utc, servers, path }: one path per
# profile, because a profile could only be on once. A profile is per project now,
# so it can be on for several at the same time, and -Disable has to be able to
# reach every one of them. An orphaned entry is a server that keeps starting
# with nothing turning it off.

$statePath = Join-UabsPath $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\mcp-profiles.json'

function New-UabsProfileState { @{ schema = 2; profiles = @{} } }

function Get-UabsRawProfileState {
  if (-not (Test-UabsPath -LiteralPath $statePath -PathType Leaf)) { return @{} }
  try { return ConvertTo-UabsHashtable ([IO.File]::ReadAllText($statePath) | ConvertFrom-Json) } catch { return @{} }
}

function Convert-UabsProfileState {
  <# Returns @{ State = <v2>; Stale = @(<entries written machine-wide by v1>) }.

     Every v1 entry was written machine-wide, whatever it claimed, so each one is
     also a cleanup job: drop the global registration, then put it back for the
     project it was recorded against. Migrating the state file alone would leave
     Serena in every session with the state file saying it was project-scoped. #>
  param($Raw)
  if (-not $Raw -or -not $Raw.Count) { return @{ State = (New-UabsProfileState); Stale = @() } }
  if ($Raw.Contains('schema') -and [int]$Raw['schema'] -ge 2) {
    $s = New-UabsProfileState
    if ($Raw.Contains('profiles') -and $Raw['profiles']) { $s['profiles'] = $Raw['profiles'] }
    return @{ State = $s; Stale = @() }
  }

  $state = New-UabsProfileState
  $stale = @()
  foreach ($oldId in @($Raw.Keys)) {
    $entry = $Raw[$oldId]
    if ($entry -isnot [System.Collections.IDictionary]) { continue }
    $newId = Resolve-UabsProfileId $oldId
    $servers = @()
    if ($entry.Contains('servers')) { $servers = @($entry['servers']) }
    $projectPath = ''
    if ($entry.Contains('path') -and $entry['path']) { $projectPath = [string]$entry['path'] }
    $when = if ($entry.Contains('enabled_utc')) { $entry['enabled_utc'] } else { [DateTime]::UtcNow.ToString('o') }

    if (-not $state['profiles'].Contains($newId)) { $state['profiles'][$newId] = @{ projects = @{} } }
    if ($projectPath) {
      $state['profiles'][$newId]['projects'][$projectPath] = @{
        enabled_utc = $when; servers = $servers; providers = @()
      }
    }
    $stale += @{ old_id = $oldId; id = $newId; servers = $servers; path = $projectPath }
  }
  return @{ State = $state; Stale = $stale }
}

function Save-UabsProfileState($State) {
  if ($CheckOnly) { return }
  $dir = Split-Path -Parent $statePath
  if (-not (Test-UabsPath -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
  Set-Utf8NoBom -Path $statePath -Text (($State | ConvertTo-Json -Depth 10))
}

function Get-UabsProfileProjects($State, [string]$Id) {
  if (-not $State['profiles'].Contains($Id)) { return @() }
  $p = $State['profiles'][$Id]
  if (-not $p.Contains('projects') -or -not $p['projects']) { return @() }
  return @($p['projects'].Keys)
}

function Test-UabsProfileGlobal($State, [string]$Id) {
  if (-not $State['profiles'].Contains($Id)) { return $false }
  return ($State['profiles'][$Id].Contains('global') -and $State['profiles'][$Id]['global'])
}

# ---- writing ---------------------------------------------------------------

function Get-ClaudeDeclared {
  # Grok can also read ~/.claude.json -- but only while its Claude-compat MCP
  # cell is on, and this pack writes mcps = false. Read INSIDE the provider
  # loop, not before it: Claude is written earlier in the same pass, so a
  # snapshot taken up front would never see what was just added.
  $p = Join-UabsPath $env:USERPROFILE '.claude.json'
  if (-not (Test-UabsPath -LiteralPath $p)) { return @() }
  try {
    $cjServers = Get-UabsJsonSection -Container (Read-UabsJsonDocument -Path $p) -Section 'mcpServers'
    if ($cjServers) { return @($cjServers.Keys) }
  } catch { }
  return @()
}

function Select-UabsRegistered([string]$Provider, [object[]]$Servers) {
  <# The servers a writer did not leave to an entry of the user. Both kinds are noted:
     what is not the bundle's is not recorded, so nothing later repairs or removes it. #>
  $own = @(Select-UabsBundleServers $Provider $Servers)
  foreach ($s in $own) { $script:bundleServers[$s['id']] = $true }
  foreach ($s in $Servers) { if (-not $script:bundleServers.ContainsKey($s['id'])) { $script:userServers[$s['id']] = $true } }
  return $own
}

function Invoke-UabsProfileWrite {
  <# Writes (or removes) one group of servers and returns the providers that
     actually changed.

     Adding goes to the project target only, or to the machine target when
     -Machine. Removing sweeps BOTH, always: an entry left behind by an older
     version of this pack is in the global config, and a removal that only looks
     where the current version writes cannot reach it. #>
  param([object[]]$Servers, [string]$ProjectPath, [switch]$Remove, [switch]$Machine, [switch]$OwnedScope)

  $machineTargets = Get-UabsMcpTargets
  $touched = @()

  foreach ($prov in $Providers) {
    $providerServers = @($Servers | Where-Object {
      -not $_.Contains('providers') -or -not $_['providers'] -or @($_['providers']) -contains $prov
    })
    if (-not $providerServers.Count) { continue }
    $providerIds = @($providerServers | ForEach-Object { $_['id'] })
    $script:UabsKeptEntries.Clear()

    # -- Hermes keeps its servers behind its own Python config API.
    if ($prov -eq 'Hermes') {
      $hpaths = Get-UabsHermesPaths
      if (-not (Test-UabsPath -LiteralPath $hpaths.Exe -PathType Leaf)) { Write-Skip 'Hermes  not installed'; continue }
      if ($Remove) {
        $done = @(Remove-UabsMcpHermes -Ids $providerIds -Servers $providerServers -CheckOnly:$CheckOnly)
        if ($done.Count) { Write-Ok ("Hermes  removed {0}" -f ($done -join ', ')); $touched += 'Hermes' }
        continue
      }
      if (-not $Machine) {
        Write-Skip ("Hermes  not written: {0}" -f (Get-UabsProviderNoProjectScope -Provider 'Hermes'))
        continue
      }
      if ($taskPlan) {
        $owned = if ($state['profiles'].Contains($id)) { $state['profiles'][$id]['global'] } else { $null }
        if (@($providerIds | Where-Object {
          (Test-UabsHermesServerDeclared -Id $_) -and
          (-not $owned -or @($owned['providers']) -notcontains 'Hermes' -or @($owned['servers']) -notcontains $_)
        }).Count) { Write-Skip 'Hermes: personal/unowned entry left intact'; continue }
      }
      $done = @(Add-UabsMcpHermes -Servers $providerServers -Refresh:($null -eq $taskPlan) -KeepUserState:$script:keepSwitchedOff -CheckOnly:$CheckOnly -ProjectPath $ProjectPath -Scope 'global')
      $mine = @(Select-UabsRegistered 'Hermes' $providerServers)
      if ($done.Count) { Write-Ok ("Hermes  {0}  (machine-wide)" -f ($done -join ', ')); $touched += 'Hermes' }
      elseif ($mine.Count -and -not @($mine | Where-Object { -not (Test-UabsHermesServerDeclared -Id $_['id']) }).Count) {
        Write-Skip 'Hermes  already registered'; $touched += 'Hermes'
      } else { Write-Skip 'Hermes  no change' }
      continue
    }

    # Not $machine: variable names are case-insensitive and $Machine is this
    # function's typed switch parameter, so assigning a hashtable to it coerces
    # the hashtable into a SwitchParameter and every .Path after it fails.
    $machineTarget = $machineTargets[$prov]
    if (-not $machineTarget) { Write-Skip ("{0} unknown provider" -f $prov); continue }
    $project = Get-UabsProviderProjectTarget -Provider $prov -ProjectPath $ProjectPath

    if ($taskPlan -and -not $Remove) {
      $taskTarget = if ($Machine) { @{Path=$machineTarget.Path; Style=$machineTarget.Style; Section=$machineTarget.Section; ProjectKey=''} } else { $project }
      if ($taskTarget) {
        $owned = if ($state['profiles'].Contains($id)) {
          if ($Machine) { $state['profiles'][$id]['global'] } else { $state['profiles'][$id]['projects'][$ProjectPath] }
        } else { $null }
        $collisions = @($providerServers | Where-Object {
          (Test-UabsServerDeclared -Path $taskTarget.Path -Style $taskTarget.Style -Section $taskTarget.Section -Id $_['id'] -ProjectKey $taskTarget.ProjectKey) -and
          (-not $owned -or @($owned['providers']) -notcontains $prov -or @($owned['servers']) -notcontains $_['id'])
        })
        if ($collisions.Count) {
          Write-Skip ("{0}: personal/unowned entry already supplies this profile; task wiring left intact ({1})" -f $prov, (@($collisions | ForEach-Object { $_['id'] }) -join ', '))
          continue
        }
      }
    }

    # -- removal: sweep every place this pack has ever written the entry.
    if ($Remove) {
      $done = @()
      $sweep = @()
      if ($project) { $sweep += $project }
      if (-not $OwnedScope -or $Machine) {
        $sweep += @{ Style = $machineTarget.Style; Path = $machineTarget.Path; Section = $machineTarget.Section; ProjectKey = '' }
      }
      foreach ($tgt in $sweep) {
        if (-not (Test-UabsPath -LiteralPath $tgt.Path -PathType Leaf)) { continue }
        if ($tgt.Style -eq 'json') {
          $keys = if ($tgt.ProjectKey) { @(Get-UabsClaudeProjectKeys -ProjectPath $tgt.ProjectKey -ConfigPath $tgt.Path) } else { @('') }
          foreach ($k in $keys) {
            $done += @(Remove-UabsMcpJson -Path $tgt.Path -Section $tgt.Section -Ids $providerIds -Servers $providerServers -Provider $prov -CheckOnly:$CheckOnly -ProjectKey $k)
          }
        } else {
          $done += @(Remove-UabsMcpToml -Path $tgt.Path -Section $tgt.Section -Ids $providerIds -Servers $providerServers -Provider $prov -CheckOnly:$CheckOnly)
        }
      }
      if ($machineTarget.Desktop -and (-not $OwnedScope -or $Machine)) {
        $desktop = Get-ClaudeDesktopConfigPath
        if ($desktop) { $done += @(Remove-UabsMcpJson -Path $desktop -Section 'mcpServers' -Ids $providerIds -Servers $providerServers -Provider $prov -CheckOnly:$CheckOnly) }
      }
      $done = @($done | Select-Object -Unique)
      if ($done.Count) { Write-Ok ("{0,-7} removed {1}" -f $prov, ($done -join ', ')); $touched += $prov }
      else { Write-Skip ("{0,-7} nothing to remove" -f $prov) }
      continue
    }

    # -- addition.
    if (-not $Machine -and -not $project) {
      Write-Skip ("{0,-7} not written: {1}" -f $prov, (Get-UabsProviderNoProjectScope -Provider $prov))
      Write-Host  '          -Global makes it available machine-wide instead; context cost depends on the provider.' -ForegroundColor DarkGray
      continue
    }

    $target = if ($Machine) {
      @{ Style = $machineTarget.Style; Path = $machineTarget.Path; Section = $machineTarget.Section; ProjectKey = '' }
    } else { $project }
    $scope = if ($Machine) { 'global' } else { 'project' }

    $write = $providerServers
    if ($prov -eq 'Grok') {
      # Grok's Claude-compat cell, when this pack has not switched it off.
      if (Test-UabsGrokInheritsClaudeMcp) {
        $claudeHas = @(Get-ClaudeDeclared)
        if ($claudeHas.Count) {
          $write = @($write | Where-Object {
            if ($claudeHas -contains $_['id']) {
              Write-Skip ("Grok    inherits {0} from ~/.claude.json (not duplicated)" -f $_['id'])
              return $false
            }
            return $true
          })
        }
      }
      # grok-cli wedges at eight servers RUNNING, and it runs the union of the
      # user file and the project file -- so the ceiling is counted over both.
      if ($write.Count) {
        # Existing entries consume no NEW slot. Running repair at the ceiling
        # used to reject even the server already present, then erase Grok from
        # the ownership record while leaving its live entry behind.
        $existing = @($write | Where-Object {
          Test-UabsServerDeclared -Path $target.Path -Style $target.Style -Section $target.Section -Id $_['id'] -ProjectKey $target.ProjectKey
        })
        $new = @($write | Where-Object { @($existing | ForEach-Object { $_['id'] }) -notcontains $_['id'] })
        $fit = if ($new.Count) { @(Select-UabsWithinGrokBudget -Servers $new -Budget $GrokMcpBudget -ProjectPath $ProjectPath) } else { @() }
        $write = @($existing + $fit)
      }
      if (-not $write.Count) { continue }
    }

    if ($prov -eq 'Kimi' -and -not $Machine) {
      if (-not (Test-UabsPath -LiteralPath (Split-Path -Parent $machineTarget.Path))) { Write-Skip ("{0,-7} not installed" -f $prov); continue }
      # Kimi also reads the project's own .mcp.json: a server named there is already available.
      $shared = Join-UabsPath $ProjectPath '.mcp.json'
      $write = @($write | Where-Object {
        if (-not (Test-UabsServerDeclared -Path $shared -Style 'json' -Section 'mcpServers' -Id $_['id'] -ProjectKey '')) { return $true }
        Write-Skip ("Kimi    reads {0} from this project's .mcp.json (not duplicated)" -f $_['id'])
        return $false
      })
      if (-not $write.Count) { continue }
      $kimiDir = Split-Path -Parent $target.Path
      if (-not $CheckOnly -and -not (Test-UabsPath -LiteralPath $kimiDir)) { New-Item -ItemType Directory -Force -Path $kimiDir | Out-Null }
    }

    $parent = Split-Path -Parent $target.Path
    if ($target.Style -eq 'json' -and -not ($CheckOnly -and $prov -eq 'Kimi') -and -not (Test-UabsPath -LiteralPath $parent)) {
      Write-Skip ("{0,-7} not installed" -f $prov); continue
    }

    $done = @()
    if ($target.Style -eq 'json') {
      $keys = if ($target.ProjectKey) { @(Get-UabsClaudeProjectKeys -ProjectPath $target.ProjectKey -ConfigPath $target.Path) } else { @('') }
      foreach ($k in $keys) {
        $done += @(Add-UabsMcpJson -Path $target.Path -Section $target.Section -Servers $write -Provider $prov `
                     -Refresh:($null -eq $taskPlan) -KeepUserState:$script:keepSwitchedOff -CheckOnly:$CheckOnly -ProjectPath $ProjectPath -ProjectKey $k -Scope $scope)
      }
      $done = @($done | Select-Object -Unique)
    } else {
      $done = @(Add-UabsMcpToml -Path $target.Path -Section $target.Section -Servers $write -Provider $prov `
                  -Refresh:($null -eq $taskPlan) -KeepUserState:$script:keepSwitchedOff -CheckOnly:$CheckOnly -ProjectPath $ProjectPath -GrokTimeout:($prov -eq 'Grok') -Scope $scope)
    }
    $write = @(Select-UabsRegistered $prov $write)
    if (-not $write.Count) { continue }
    if ($done.Count) {
      $where = if ($Machine) { 'machine-wide' } else { 'this project only' }
      Write-Ok ("{0,-7} {1} -> {2}  ({3})" -f $prov, ($done -join ', '), $target.Path, $where)
      $touched += $prov
      # Grok's only project mechanism puts a file inside the project. Better to
      # say so than to have it turn up in `git status` unexplained.
      if (-not $Machine -and $ProjectPath -and $target.Path.StartsWith($ProjectPath, [StringComparison]::OrdinalIgnoreCase)) {
        $configDir = (Split-Path -Leaf (Split-Path -Parent $target.Path)) + '/'
        Write-Host ("          machine-specific file inside your project; consider ignoring {0} in Git" -f $configDir) -ForegroundColor DarkGray
      }
    } else {
      # An identical rewrite is not a change, but it IS a registration, and
      # that is what the state file has to record -- otherwise a second -Auto
      # run marks the profile off while the server is still wired, and -Disable
      # is then left with nothing to sweep.
      $missing = @($write | Where-Object {
        -not (Test-UabsServerDeclared -Path $target.Path -Style $target.Style -Section $target.Section -Id $_['id'] -ProjectKey $target.ProjectKey)
      })
      if ($write.Count -and -not $missing.Count) { Write-Skip ("{0,-7} already registered" -f $prov); $touched += $prov }
      else { Write-Skip ("{0,-7} no change" -f $prov) }
    }

    # A converted ledger can leave an old Grok global table behind. Retire only
    # an exact recorded, project-bound duplicate after its scoped copy exists.
    if ($prov -eq 'Grok' -and -not $Machine -and $ProjectPath -and
        (Test-UabsPath -LiteralPath $machineTarget.Path -PathType Leaf) -and
        (Test-UabsPath -LiteralPath $target.Path -PathType Leaf)) {
      foreach ($server in $write) {
        $projectOwned = $false; $globalOwned = $false
        foreach ($record in $state['profiles'].Values) {
          $pr = if ($record['projects'] -and $record['projects'].Contains($ProjectPath)) { $record['projects'][$ProjectPath] } else { $null }
          if ($pr -and @($pr['providers']) -contains $prov -and @($pr['servers']) -contains $server['id']) { $projectOwned = $true }
          $gr = $record['global']
          if ($gr -and @($gr['providers']) -contains $prov -and @($gr['servers']) -contains $server['id']) { $globalOwned = $true }
        }
        if (-not $projectOwned -or $globalOwned) { continue }
        $name = Get-UabsTomlNamePattern ([string]$server['id'])
        $globalText = [IO.File]::ReadAllText($machineTarget.Path)
        if ($globalText -match ('(?m)^\[mcp_servers\.' + $name + '\.')) { continue }
        $pattern = '(?ms)^\[mcp_servers\.' + $name + '\].*?(?=^\[|\z)'
        $old = [regex]::Match($globalText, $pattern).Value
        $scoped = [regex]::Match([IO.File]::ReadAllText($target.Path), $pattern).Value
        if (-not $old -or -not $scoped -or -not $old.Contains('--project')) { continue }
        # The writer's default startup timeout is not a personal policy.
        $old = $old -replace '(?m)^startup_timeout_sec\s*=\s*90\s*\r?$', ''
        $scoped = $scoped -replace '(?m)^startup_timeout_sec\s*=\s*90\s*\r?$', ''
        if ((Get-UabsTomlTableFingerprint $old) -ceq (Get-UabsTomlTableFingerprint $scoped)) {
          [void](Remove-UabsMcpToml -Path $machineTarget.Path -Section 'mcp_servers' -Ids @($server['id']) -CheckOnly:$CheckOnly)
          Write-Ok ("Grok    retired duplicate global {0}; project copy retained" -f $server['id'])
        }
      }
    }

    if ($prov -eq 'Kimi' -and -not $Machine) {
      Write-Host '          Kimi loads project servers only in a workspace you trust; it asks once. Trust was not changed.' -ForegroundColor Yellow
    }
    if ($prov -eq 'Codex' -and -not $Machine) {
      Write-Host '          configured, not activation proof: Codex loads project config only after you trust the project. Restart, then verify with codex mcp list from this folder. Trust was not changed.' -ForegroundColor Yellow
    }

    # Claude Desktop has no project, so a capability server there is machine-wide
    # by construction. Only -Global reaches it.
    if ($Machine -and $machineTarget.Desktop) {
      $desktop = Get-ClaudeDesktopConfigPath
      if ($desktop) {
        [void](Add-UabsMcpJson -Path $desktop -Section 'mcpServers' -Servers $write -Provider $prov `
                 -Refresh -KeepUserState:$script:keepSwitchedOff -CheckOnly:$CheckOnly -ProjectPath $ProjectPath -Scope 'global')
      }
    }
  }
  # No comma operator: every caller wraps this in @(), and ,@(...) would hand
  # them a one-element array containing the array.
  return @($touched | Select-Object -Unique)
}

function Invoke-UabsAutoInstall {
  <# A printed command is a handoff, not an install. Where a requirement is a
     package this pack can fetch unattended, fetch it -- then re-check, because
     an install that reported success and produced nothing is still a failure.

     Installing is not enabling. This makes the tool exist on disk; whether an
     entry is written for a project is still decided per project. #>
  param($Server, [string]$ProjectPath)
  if (-not $Server.Contains('auto_install') -or -not $Server['auto_install']) { return $false }
  $spec = $Server['auto_install']
  if (@($NoInstall | Where-Object { $_ -in @('*', $Server['id'], $Server['catalog_component']) }).Count) {
    Write-Skip ("not installing {0} in this run (offline, or it failed already)" -f $Server['id'])
    return $false
  }
  if ($spec.Contains('requires_command') -and $spec['requires_command']) {
    if (-not (Test-UabsCommandAvailable -Command $spec['requires_command'] -ProjectPath $ProjectPath)) {
      Write-Skip ("cannot auto-install {0}: {1} is not available" -f $Server['id'], $spec['requires_command'])
      return $false
    }
  }
  if ($spec.Contains('requires_env') -and $spec['requires_env'] -and -not [Environment]::GetEnvironmentVariable($spec['requires_env'])) {
    Write-Skip ("not auto-installing {0}: {1} is not set" -f $Server['id'], $spec['requires_env'])
    return $false
  }
  foreach ($step in @($spec['steps'])) {
    $exe = Expand-UabsTemplate -Text $step['command'] -ProjectPath $ProjectPath
    $stepArgs = @(@($step['args']) | ForEach-Object { Expand-UabsTemplate -Text ([string]$_) -ProjectPath $ProjectPath })
    $stepArgs = @(Resolve-UabsUvPythonArgs -Command $exe -Arguments $stepArgs)
    if ($exe -eq 'python') { $exe = Get-UabsPythonExecutable }
    Write-Host ("      installing: {0} {1}" -f $exe, ($stepArgs -join ' ')) -ForegroundColor DarkGray
    if ($CheckOnly) { continue }
    # Redirecting a native command's stderr into the pipeline turns each line
    # into an ErrorRecord, and this script runs with $ErrorActionPreference =
    # 'Stop'. `uv tool install serena-agent` prints "already installed" on
    # stderr and exits 0, so a second install run killed the whole script with
    # a NativeCommandError -- the success path, treated as fatal. Judge the exit
    # code, not the stream.
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    # Not from the project's folder: a program or a settings file in there is not part of the install.
    Push-Location -LiteralPath $PackRoot
    try {
      & $exe @stepArgs 2>&1 | ForEach-Object { Write-Host ("        " + $_) -ForegroundColor DarkGray }
    } finally { Pop-Location; $ErrorActionPreference = $prevEap }
    if ($LASTEXITCODE -ne 0) {
      Write-Skip ("auto-install step failed with exit code {0}: {1}" -f $LASTEXITCODE, $exe)
      return $false
    }
  }
  return $true
}

# ---- migration -------------------------------------------------------------

$raw = Get-UabsRawProfileState
$converted = Convert-UabsProfileState -Raw $raw
$state = $converted.State
$stale = @($converted.Stale)

function Invoke-UabsRetiredProfileMigration {
  <# Un-register a profile this pack has withdrawn, wherever the state says this
     pack put it, then forget it. Only the recorded ids in the recorded scopes:
     an independently configured server of the same kind is not in the state file
     and stays exactly where its owner put it. #>
  param($State)
  $retired = @($State['profiles'].Keys | Where-Object { $script:UabsRetiredProfiles.ContainsKey($_) })
  if (-not $retired.Count) { return }
  foreach ($id in $retired) {
    Write-Head ("Withdrawing {0}" -f $id)
    Write-Host ("  {0}" -f $script:UabsRetiredProfiles[$id]) -ForegroundColor DarkGray
    $entry = $State['profiles'][$id]

    $scopes = @()
    if ($entry.Contains('projects') -and $entry['projects']) {
      foreach ($proj in @($entry['projects'].Keys)) { $scopes += @{ Path = $proj; Record = $entry['projects'][$proj] } }
    }
    if ($entry.Contains('global') -and $entry['global']) { $scopes += @{ Path = ''; Record = $entry['global'] } }

    foreach ($scope in $scopes) {
      $ids = @($scope.Record['servers'])
      if (-not $ids.Count) { continue }
      # Synthesised from the recorded ids, not from the catalog: the profile is
      # gone from the catalog, which is the whole reason this runs.
      $servers = @($ids | ForEach-Object { @{ id = $_; command = ''; args = @(); note = $_ } })
      if ($scope.Path) { Write-Host ("  project: {0}" -f $scope.Path) -ForegroundColor DarkGray }
      [void](Invoke-UabsProfileWrite -Servers $servers -ProjectPath $scope.Path -Remove)
    }
    if (-not $CheckOnly) { [void]$State['profiles'].Remove($id) }
  }
  Write-Host ''
}

function Invoke-UabsStaleGlobalMigration {
  <# 7.9.5 registered every enabled profile machine-wide. Upgrading has to move
     those entries, not just rename them in a state file: drop the machine-wide
     registration, then put it back for the project the state recorded.

     Only ids this pack recorded as enabled are touched. A server someone
     registered themselves is not in the state file and is left where it is. #>
  param([object[]]$Entries)
  if (-not @($Entries).Count) { return }
  Write-Head 'Migrating profiles written machine-wide by an earlier version'
  foreach ($e in $Entries) {
    $label = if ($e['old_id'] -ne $e['id']) { "{0} -> {1}" -f $e['old_id'], $e['id'] } else { $e['id'] }
    Write-Host ("  {0}: was machine-wide" -f $label)
    $p = $null
    try { $p = Get-UabsProfile $e['id'] } catch { Write-Skip ("  {0} is no longer in the catalog; leaving its entries alone" -f $e['id']); continue }
    $known = @($p['servers'] | ForEach-Object { $_['id'] })
    $servers = @($p['servers'] | Where-Object { $e['servers'] -contains $_['id'] -or -not @($e['servers']).Count })
    if (-not $servers.Count) { continue }
    $unknown = @($e['servers'] | Where-Object { $known -notcontains $_ })
    if ($unknown.Count) { Write-Skip ("  not in the catalog any more, left alone: {0}" -f ($unknown -join ', ')) }

    [void](Invoke-UabsProfileWrite -Servers $servers -ProjectPath $e['path'] -Remove)

    if ($e['path'] -and (Test-UabsPath -LiteralPath $e['path'] -PathType Container)) {
      $usable = @($servers | Where-Object { (Test-UabsServerRequirement -Server $_ -ProjectPath $e['path']).Ok })
      if ($usable.Count) {
        $provs = @(Invoke-UabsProfileWrite -Servers $usable -ProjectPath $e['path'])
        if ($state['profiles'].Contains($e['id']) -and $state['profiles'][$e['id']]['projects'].Contains($e['path'])) {
          $state['profiles'][$e['id']]['projects'][$e['path']]['providers'] = $provs
        }
      } else {
        Write-Skip ("  {0}: nothing registrable for {1} any more" -f $e['id'], $e['path'])
      }
    } elseif ($e['path']) {
      Write-Skip ("  {0}: recorded project is gone ({1}); left off" -f $e['id'], $e['path'])
      if ($state['profiles'].Contains($e['id'])) { [void]$state['profiles'][$e['id']]['projects'].Remove($e['path']) }
    }
  }
  Write-Host ''
}

# ---- list ------------------------------------------------------------------

if ($PSCmdlet.ParameterSetName -eq 'List') {
  Write-Host ''
  Write-Host 'MCP capability profiles' -ForegroundColor Cyan
  Write-Host '  INSTALLED means the tool is on disk. It costs no model context.'
  Write-Host '  ENABLED means an entry is configured; trust and connection still matter.'
  Write-Host '  Schema size is not a bill: filtering, discovery and caching affect usage.'
  Write-Host '  Profiles are enabled per project, never machine-wide by default.'
  Write-Host ''
  foreach ($p in $allProfiles) {
    $projects = @(Get-UabsProfileProjects $state $p['id'])
    $isGlobal = Test-UabsProfileGlobal $state $p['id']
    $on = ($projects.Count -gt 0) -or $isGlobal
    $mark = if ($on) { '[on ]' } else { '[off]' }
    Write-Host ("{0} {1,-14} {2}" -f $mark, $p['id'], $p['title']) -ForegroundColor $(if ($on) { 'Green' } else { 'Gray' })
    # Which servers this profile ACTUALLY registered, per project. A profile
    # can be enabled with a subset -- code-intel was switched on for one repo
    # with serena alone, while its other server, codebase-memory, was never
    # registered. The listing showed [on] with both servers "installed and
    # ready", which reads as though both were live, and codebase-memory's own
    # SessionStart hook was meanwhile telling every agent to use tools that
    # were not there. "Ready to enable" and "enabled" are different facts and
    # now print differently.
    $registeredIds = @{}
    foreach ($proj in $projects) {
      $provs = @($state['profiles'][$p['id']]['projects'][$proj]['providers'])
      $suffix = if ($provs.Count) { '  -> ' + ($provs -join ', ') } else { '' }
      Write-Host ("       enabled for  {0}{1}" -f $proj, $suffix) -ForegroundColor Green
      $srv = @($state['profiles'][$p['id']]['projects'][$proj]['servers'])
      foreach ($sid in $srv) {
        $sid = ([string]$sid).Trim()
        if ($sid) { $registeredIds[$sid] = $true }
      }
    }
    if ($isGlobal) { Write-Host '       enabled MACHINE-WIDE (-Global): available outside this project too' -ForegroundColor Yellow }
    foreach ($s in @($p['servers'])) {
      $req = Test-UabsServerRequirement -Server $s -ProjectPath $Path
      $status = if ($req.Ok) { 'installed and ready' } else { $req.Reason }
      $colour = if ($req.Ok) { 'DarkGray' } else { 'Yellow' }
      if ($on -and $registeredIds.Count) {
        if ($registeredIds.ContainsKey([string]$s['id'])) {
          $status = 'REGISTERED for the project above'
          $colour = 'Green'
        } elseif ($req.Ok) {
          $status = 'ready, but NOT registered -- this profile was enabled without it'
          $colour = 'Yellow'
        }
      }
      Write-Host ("       {0,-16} {1}" -f $s['id'], $status) -ForegroundColor $colour
      if (-not $req.Ok -and $s.Contains('install_hint') -and $s['install_hint']) {
        Write-Host ("       {0,-16} install: {1}" -f '', $s['install_hint']) -ForegroundColor DarkGray
      }
    }
  }
  Write-Host ''
  Write-Host '  Hermes native profile: hermes -p code  (codebase-memory, isolated from default)' -ForegroundColor DarkGray
  foreach ($skipped in @($catalog['evaluated_not_shipped'])) {
    Write-Host ("  not shipped: {0} -- {1}" -f $skipped['id'], $skipped['reason']) -ForegroundColor DarkGray
  }
  Write-Host ''
  $retiredOn = @($state['profiles'].Keys | Where-Object { $script:UabsRetiredProfiles.ContainsKey($_) })
  if ($retiredOn.Count) {
    Write-Host '  Withdrawn from this pack but still registered on this machine.' -ForegroundColor Yellow
    Write-Host '  Run -Auto or -Enable once to un-register them:' -ForegroundColor Yellow
    foreach ($id in $retiredOn) { Write-Host ("    {0} -- {1}" -f $id, $script:UabsRetiredProfiles[$id]) -ForegroundColor Yellow }
    Write-Host ''
  }
  if ($stale.Count) {
    Write-Host '  An earlier version registered these machine-wide. Run -Auto or -Enable to move them:' -ForegroundColor Yellow
    foreach ($e in $stale) { Write-Host ("    {0}" -f $e['old_id']) -ForegroundColor Yellow }
    Write-Host ''
  }
  Write-Host ("State: {0}" -f $statePath) -ForegroundColor DarkGray
  Write-Host  'Enable:  Set-McpProfile.ps1 -Auto -Path <project>' -ForegroundColor DarkGray
  return
}

# ---- detect ----------------------------------------------------------------

# The current directory answers "which project am I setting up". It does not
# answer "turn this off": -Disable with no -Path means every project the profile
# was enabled for, and defaulting to the cwd there swept a directory nobody
# asked about while leaving the real registrations in place.
if (-not $Path -and -not $Global -and $PSCmdlet.ParameterSetName -notin @('Disable', 'Repair', 'Park')) {
  $Path = (Get-Location).Path
}
if ($Path) {
  if (-not (Test-UabsPath -LiteralPath $Path)) { throw "-Path does not exist: $Path" }
  $Path = (Resolve-Path -LiteralPath $Path).Path.TrimEnd('\', '/')
}

if ($PSCmdlet.ParameterSetName -eq 'Detect') {
  Write-Head "Detecting capability profiles for $Path"
  $any = $false
  foreach ($p in $allProfiles) {
    if (-not (Test-UabsProfileDetected -ProfileDef $p -ProjectPath $Path)) { continue }
    $any = $true
    Write-Host ("  {0,-14} {1}" -f $p['id'], $p['title'])
    foreach ($s in @($p['servers'])) {
      $req = Test-UabsServerRequirement -Server $s -ProjectPath $Path
      if ($req.Ok) { Write-Ok $s['id'] } else { Write-Skip ("{0}: {1}" -f $s['id'], $req.Reason) }
    }
  }
  foreach ($r in @(Get-UabsParkRules -PackRoot $PackRoot | Where-Object { -not $_.profile -and (Test-UabsProfileDetected -ProfileDef $_ -ProjectPath $Path) })) {
    $any = $true
    Write-Host ("  {0,-14} parked server: {1} (-Auto switches it on for this project)" -f $r.id, $r.title)
  }
  if (-not $any) { Write-Host '  no profile markers found; the always-on core is all this project needs' }
  return
}

# ---- park / unpark ---------------------------------------------------------

if ($PSCmdlet.ParameterSetName -eq 'Park') {
  Write-Head 'Task-specific MCP servers registered machine-wide'
  $guarded = @($Providers | Where-Object { $_ -in @('Claude', 'Codex', 'Grok', 'Kimi', 'Antigravity') })
  if ($Server.Count -eq 1 -and $Server[0] -match ',') { $Server = $Server[0] -split ',' }
  $parked = @(Invoke-UabsParkGlobalMcp -PackRoot $PackRoot -Providers $guarded -CheckOnly:$CheckOnly -ToolboxIds @($Server | Where-Object { $_ }))
  # Hermes profiles are native and its app rewrites config.yaml from memory: report, never edit.
  $hermesSeen = @()
  if ($Providers -contains 'Hermes') { $hermesSeen = @(Find-UabsGlobalScopeLeaks -PackRoot $PackRoot -Providers @('Hermes')) }
  foreach ($h in $hermesSeen) {
    Write-Skip ("Hermes/{0} ({1}) is in Hermes' default profile; the Hermes migration parks it (Hermes must be closed), and the toolbox then starts it on demand." -f $h.Id, $h.Rule.title)
  }
  # Hook groups a tool installer wrote for its own (now parked) server: they spawn on
  # every prompt and turn end in every project and never match the toolbox's tool names.
  if (@(Get-UabsKeepGlobalIds) -notcontains 'roblox-studio') {
    try {
      $hookPy = Get-UabsPythonExecutable
      $hookVerb = if ($CheckOnly) { 'check' } else { 'park' }
      $hookOut = @(& $hookPy (Join-UabsPath $PSScriptRoot 'park_hooks.py') $hookVerb 2>&1 | ForEach-Object { [string]$_ })
      $hookCode = $LASTEXITCODE
      if ($hookCode -ne 0) { Write-Skip ('FAILED third-party hook park (exit {0}): {1}' -f $hookCode, ($hookOut -join ' ')) }
      else { foreach ($line in $hookOut) { if ($line -notmatch 'nothing to do$') { Write-Ok ("hook {0} (restore: python TOOLS\park_hooks.py restore)" -f $line) } } }
    } catch { Write-Skip ('third-party hook park: ' + $_.Exception.Message) }
  }
  if (-not $parked.Count) { Write-Ok 'none: nothing task-specific is registered machine-wide in a file this script may edit'; return }
  foreach ($leak in $parked) {
    $how = if ($leak.Rule.profile) { 'the ' + $leak.Rule.profile + ' profile switches it on per project' }
           elseif ($leak.Rule.detect) { 'switches on per project when its markers match' }
           else { 'switch it on per project with -Unpark ' + $leak.Id + ' -Path <project>' }
    Write-Ok ("{0} {1}/{2} ({3}): {4}" -f $(if ($CheckOnly) { 'would park' } else { 'parked' }), $leak.Provider, $leak.Id, $leak.Rule.title, $how)
    if ($leak.Rule.note) { Write-Host ('      ' + $leak.Rule.note) -ForegroundColor DarkGray }
  }
  if (-not $CheckOnly) {
    Write-Host '  Exact copies are in the bundle state folder (parked-mcp.json); nothing was uninstalled.' -ForegroundColor DarkGray
    Write-Host '  Switch one on for a project: Set-McpProfile.ps1 -Auto -Path <project>   or   -Unpark <id> -Path <project>' -ForegroundColor DarkGray
    Write-Host '  Keep one machine-wide instead: set UABS_KEEP_GLOBAL_MCP=<id>[,<id>]' -ForegroundColor DarkGray
    Write-Host 'Restart each AI app for the change to take effect.' -ForegroundColor Yellow
  }
  return
}

if ($PSCmdlet.ParameterSetName -eq 'Unpark') {
  Write-Head ("Switching parked servers on for {0}" -f $Path)
  $unparkable = @($Providers | Where-Object { $_ -in @('Claude', 'Codex', 'Grok', 'Kimi', 'Antigravity') })
  $wrote = @(Invoke-UabsUnparkMcp -Ids $Unpark -ProjectPath $Path -Providers $unparkable -CheckOnly:$CheckOnly)
  if (-not $wrote.Count) { Write-Skip ('nothing to switch on: no parked copy of {0}, or already present here' -f ($Unpark -join ', ')); return }
  foreach ($w in $wrote) { Write-Ok ("{0} -> {1}" -f $w, $Path) }
  Write-Host 'Takes effect in the next chat opened in that project (or /mcp -> reconnect).' -ForegroundColor Yellow
  return
}

# ---- disable ---------------------------------------------------------------

Invoke-UabsStaleGlobalMigration -Entries $stale
Invoke-UabsRetiredProfileMigration -State $state

if ($PSCmdlet.ParameterSetName -eq 'Repair') {
  # A tool can be installed after its profile was first enabled. Reconcile the
  # scopes this pack already owns; do not detect or enable anything new here.
  $jobs = @()
  $stale = @()
  foreach ($id in @($state['profiles'].Keys)) {
    try { [void](Get-UabsProfile $id) } catch { Write-Skip ("{0}: no longer in the profile catalog" -f $id); continue }
    foreach ($proj in @(Get-UabsProfileProjects $state $id)) {
      $driveRoot = [IO.Path]::GetPathRoot($proj)
      if ($driveRoot -and (Test-UabsPath $driveRoot) -and
          -not (Test-UabsPath $proj -PathType Container)) {
        # Drive present but folder gone: the record is stale forever.
        # (Drive absent = unmounted media: keep the record untouched.)
        $stale += @{ Id = $id; Path = $proj }
        continue
      }
      $record = $state['profiles'][$id]['projects'][$proj]
      $owned = @($record['providers'])
      $repairProviders = if ($owned.Count) { @($Providers | Where-Object { $owned -contains $_ }) } else { @($Providers) }
      $jobs += @{ Id = $id; Path = $proj; Global = $false; Providers = $repairProviders }
    }
    if (Test-UabsProfileGlobal $state $id) {
      $record = $state['profiles'][$id]['global']
      $owned = @($record['providers'])
      $repairProviders = if ($owned.Count) { @($Providers | Where-Object { $owned -contains $_ }) } else { @($Providers) }
      $jobs += @{ Id = $id; Path = ''; Global = $true; Providers = $repairProviders }
    }
  }
  foreach ($s in $stale) {
    [void]$state['profiles'][$s.Id]['projects'].Remove($s.Path)
    Write-Skip ("{0}: pruned stale recorded project, folder gone ({1})" -f $s.Id, $s.Path)
  }
  Save-UabsProfileState $state
  if (-not $jobs.Count) { Write-Host '  no enabled profiles to repair'; return }
  foreach ($job in $jobs) {
    if (-not $job.Global -and -not (Test-UabsPath -LiteralPath $job.Path -PathType Container)) {
      Write-Skip ("{0}: recorded project is unavailable, left unchanged ({1})" -f $job.Id, $job.Path)
      continue
    }
    if (-not @($job.Providers).Count) {
      Write-Skip ("{0}: none of its recorded providers were selected for this install" -f $job.Id)
      continue
    }
    $invoke = @{
      Enable = @($job.Id); Providers = @($job.Providers); PackRoot = $PackRoot
      GrokMcpBudget = $GrokMcpBudget; CheckOnly = $CheckOnly.IsPresent; KeepUserState = $true
      NoInstall = $NoInstall
    }
    if ($job.Global) { $invoke['Global'] = $true } else { $invoke['Path'] = $job.Path }
    & $PSCommandPath @invoke
    foreach ($s in @((Get-UabsProfile $job.Id)['servers'] | Where-Object { $_['auto_install'] })) {
      if (-not (Test-UabsServerRequirement -Server $s -ProjectPath $job.Path).Ok) { $NoInstall += $s['id'] }
    }
  }
  return
}

if ($PSCmdlet.ParameterSetName -eq 'Disable') {
  foreach ($rawId in $Disable) {
    $p = Get-UabsProfile $rawId
    $id = $p['id']
    Write-Head ("Disabling {0}" -f $id)
    if (-not $state['profiles'].Contains($id)) {
      Write-Skip 'No bundle ownership record; independently configured servers left unchanged.'
      continue
    }

    # With -Path, only that project. Without, every project it was enabled for,
    # plus a machine-wide registration if one was ever made -- an entry nothing
    # turns off is a server that keeps starting.
    $entry = $state['profiles'][$id]
    $targets = if ($Path) { @($Path | Where-Object { $entry['projects'].Contains($_) }) } else { @(Get-UabsProfileProjects $state $id) }
    if (-not $Path -and $entry.Contains('global') -and $entry['global']) { $targets += '' }
    foreach ($proj in $targets) {
      $record = if ($proj) { $entry['projects'][$proj] } else { $entry['global'] }
      $selectedProviders = $Providers
      $removingProviders = @($Providers | Where-Object { @($record['providers']) -contains $_ })
      if (-not $removingProviders.Count) { continue }
      $ownedServers = @($p['servers'] | Where-Object { @($record['servers']) -contains $_['id'] })
      if ($proj) { Write-Host ("  project: {0}" -f $proj) -ForegroundColor DarkGray }
      try {
        $Providers = $removingProviders
        [void](Invoke-UabsProfileWrite -Servers $ownedServers -ProjectPath $proj -Remove -Machine:([string]::IsNullOrEmpty($proj)) -OwnedScope)
      } finally { $Providers = $selectedProviders }
      if (-not $CheckOnly) {
        $remainingProviders = @($record['providers'] | Where-Object { $removingProviders -notcontains $_ })
        if ($remainingProviders.Count) { $record['providers'] = $remainingProviders }
        elseif ($proj) { [void]$entry['projects'].Remove($proj) }
        else { [void]$entry.Remove('global') }
      }
    }
    if (-not $CheckOnly -and $state['profiles'].Contains($id)) {
      if (-not @($state['profiles'][$id]['projects'].Keys).Count -and -not $state['profiles'][$id].Contains('global')) {
        [void]$state['profiles'].Remove($id)
      }
    }
  }
  Save-UabsProfileState $state
  Write-Host ''
  Write-Host 'Restart each AI app for the change to take effect.' -ForegroundColor Yellow
  return
}

# ---- enable / auto ---------------------------------------------------------

$wanted = @()
if ($PSCmdlet.ParameterSetName -eq 'Task') {
  $wanted = @($taskPlan.profiles)
  if (-not $wanted.Count) {
    Write-Host '  This task uses skills/CLIs and the existing core; no optional MCP registration needed.'
    return
  }
} elseif ($PSCmdlet.ParameterSetName -eq 'Enable') {
  $wanted = @($Enable | ForEach-Object { (Get-UabsProfile $_)['id'] } | Select-Object -Unique)
} else {
  Write-Head ("Auto-detecting capability profiles for {0}" -f $Path)
  # A parked task-specific server whose project markers match comes back for this
  # project only.
  $parkedHere = @(Get-UabsParkRules -PackRoot $PackRoot | Where-Object { -not $_.profile -and (Test-UabsProfileDetected -ProfileDef $_ -ProjectPath $Path) } | ForEach-Object { $_.id })
  if ($parkedHere.Count) {
    $back = @(Invoke-UabsUnparkMcp -Ids $parkedHere -ProjectPath $Path -Providers @($Providers | Where-Object { $_ -in @('Claude', 'Codex', 'Grok', 'Kimi', 'Antigravity') }) -CheckOnly:$CheckOnly)
    foreach ($w in $back) { Write-Ok ("parked server switched on for this project: {0}" -f $w) }
    if ($back.Count) { Write-Host 'Takes effect in the next chat opened in that project (or /mcp -> reconnect).' -ForegroundColor Yellow }
  }
  $wanted = @($allProfiles | Where-Object { Test-UabsProfileDetected -ProfileDef $_ -ProjectPath $Path } | ForEach-Object { $_['id'] })
  if (-not $wanted.Count) {
    Write-Host '  no profile markers found; nothing to wire beyond the always-on core'
    Save-UabsProfileState $state
    return
  }
}

if (-not $Path -and -not $Global) { throw 'Pass -Path <project directory>, or -Global to register machine-wide.' }

if ($PSCmdlet.ParameterSetName -eq 'Enable') { $script:keepSwitchedOff = $KeepUserState.IsPresent }
foreach ($id in $wanted) {
  $p = Get-UabsProfile $id
  Write-Head ("Enabling {0} -- {1}" -f $id, $p['title'])
  if (-not $Global -and (Get-UabsProfileScope $p @{}) -eq 'global') {
    Write-Skip ("{0}: requires explicit -Global; task selection never silently widens scope" -f $id)
    continue
  }
  if ($Global) {
    Write-Host '      -Global: machine-wide availability, not project isolation. Actual usage depends on the provider.' -ForegroundColor Yellow
  }

  $usable = @()
  foreach ($s in @($p['servers'])) {
    $req = Test-UabsServerRequirement -Server $s -ProjectPath $Path
    if ($req.Ok) { $usable += $s; continue }
    Write-Skip ("{0}: {1}" -f $s['id'], $req.Reason)
    if (Invoke-UabsAutoInstall -Server $s -ProjectPath $Path) {
      $req = Test-UabsServerRequirement -Server $s -ProjectPath $Path
      if ($req.Ok) { Write-Ok ("{0}: installed" -f $s['id']); $usable += $s; continue }
      Write-Skip ("{0}: still unsatisfied after install -- {1}" -f $s['id'], $req.Reason)
    }
    foreach ($hintKey in @('install_hint', 'editor_side')) {
      if ($s.Contains($hintKey) -and $s[$hintKey]) {
        $hint = Expand-UabsTemplate -Text $s[$hintKey] -ProjectPath $Path
        if (-not $hint) { $hint = $s[$hintKey] }
        Write-Host ("      run: {0}" -f $hint) -ForegroundColor DarkGray
      }
    }
  }
  if (-not $usable.Count) {
    Write-Skip ("{0}: nothing registrable on this machine, profile left off" -f $id)
    continue
  }

  # Some servers cannot exist outside one project whatever the user asks for:
  # the Unity binary lives inside that project's Library folder, so a
  # machine-wide entry for it would be a path that is wrong everywhere else.
  $forcedGlobal = @($usable | Where-Object { (Get-UabsProfileScope $p $_) -eq 'global' })
  $group        = @($usable | Where-Object { (Get-UabsProfileScope $p $_) -ne 'global' })
  if ($Global -and $group.Count) {
    $bound = @($group | Where-Object { Test-UabsServerIsProjectBound -Server $_ })
    if ($bound.Count) {
      Write-Skip ("not registrable machine-wide, its command is resolved inside one project: {0}" -f (@($bound | ForEach-Object { $_['id'] }) -join ', '))
      $group = @($group | Where-Object { -not (Test-UabsServerIsProjectBound -Server $_) })
    }
  }
  $written = @()
  if ($forcedGlobal.Count) {
    $written += @(Invoke-UabsProfileWrite -Servers $forcedGlobal -ProjectPath $Path -Machine)
  }
  if ($group.Count) {
    $written += @(Invoke-UabsProfileWrite -Servers $group -ProjectPath $Path -Machine:($Global.IsPresent))
  }

  # An editor-side step is not a failure -- the server registers fine and simply
  # has nothing to talk to until the companion plugin is running. Saying so is
  # the difference between "configured" and "working".
  foreach ($s in $usable) {
    if ($s.Contains('editor_side') -and $s['editor_side']) {
      $hint = Expand-UabsTemplate -Text $s['editor_side'] -ProjectPath $Path
      if (-not $hint) { $hint = $s['editor_side'] }
      Write-Host ("      editor side, not automatable from here: {0}" -f $hint) -ForegroundColor Yellow
    }
  }
  foreach ($s in $usable) {
    if ($s.Contains('side_effect_note') -and $s['side_effect_note']) {
      Write-Host ("      note: {0}" -f $s['side_effect_note']) -ForegroundColor DarkGray
    }
  }

  if ($CheckOnly) { continue }
  $written = @($written | Select-Object -Unique)
  if (-not $written.Count) {
    Write-Skip ("{0}: nothing was written, leaving the profile off" -f $id)
    continue
  }
  if (-not $state['profiles'].Contains($id)) { $state['profiles'][$id] = @{ projects = @{} } }
  # Enabling one more provider must not forget previously configured providers.
  # -Repair uses this ownership ledger to keep its scope narrow.
  $previous = if ($Global) { $state['profiles'][$id]['global'] } else { $state['profiles'][$id]['projects'][$Path] }
  $previousProviders = if ($previous) { @($previous['providers']) } else { @() }
  $previousServers = if ($previous) { @($previous['servers']) } else { @() }
  $record = @{
    enabled_utc = [DateTime]::UtcNow.ToString('o')
    servers     = @(@($previousServers) + @($usable | ForEach-Object { $_['id'] } | Where-Object { $script:bundleServers.ContainsKey($_) -or -not $script:userServers.ContainsKey($_) }) | Where-Object { $_ } | Select-Object -Unique)
    providers   = @(@($previousProviders) + $written | Where-Object { $_ } | Select-Object -Unique)
  }
  if ($Global) { $state['profiles'][$id]['global'] = $record }
  if ($Path)   { $state['profiles'][$id]['projects'][$Path] = $record }
}

Save-UabsProfileState $state
Write-Host ''
Write-Host 'Restart each AI app for the change to take effect.' -ForegroundColor Yellow
Write-Host ("Turn one back off with: Set-McpProfile.ps1 -Disable <id>") -ForegroundColor DarkGray
