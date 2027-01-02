<#
.SYNOPSIS
  Remove what the Ultimate AI Starter Bundle installed, and nothing else.

.DESCRIPTION
  Dry run by default: every change is printed and written to a JSON report.
  -Apply performs it. Each rule is the installer's own ownership proof:

    skills        a managed-skill ledger row whose digest still matches the tree
                  (TOOLS\sync_skills.py); an optional skill identical to its source
    blocks        the installer's blocks in CLAUDE.md / AGENTS.md / SOUL.md, found
                  through the instruction ledger (instruction-blocks.json in the
                  state folder; the files carry no marker lines) or the marker
                  lines an older release wrote
    hooks         handlers whose command runs a bundle hook script from a bundle
                  hook folder, in the exact shape the installer writes
    MCP           context7 / github / headroom / toolbox entries that match the
                  definition TOOLS\Add-Reasoning-MCPs.ps1 writes
    agents        files stamped uabs-managed: claude-agent-tier / agent-tier
    environment   values equal to what the bundle recorded, or paths inside the
                  bundle state folder

  Anything that cannot be proven stays and is listed under left_in_place, with
  a hint. Every changed or removed file is copied first to
  <state>\backups\uninstall-<yyyyMMdd-HHmmss>\. A second -Apply is a no-op.

  Never removed: the AI apps, Node/Python, compilers and toolchains, companions
  and forges (Reverse THIS!, Skyrim Forge, houseCARL, Headroom, RTK, CodeBurn,
  Playwright CLI, Universal Modder, the toolbox), %USERPROFILE%\.uabs\profile
  and anything inside project folders.

.PARAMETER Apply
  Perform the changes. Without it nothing is changed (except the report file).

.PARAMETER Providers
  Limit the run to these providers: Claude, Codex, Grok, Kimi, Hermes,
  Antigravity. Shared machine state (PATH, variables, bash profile, the state
  folder) is only handled when every provider is in scope.

.PARAMETER RemoveState
  Also move the bundle state folder's contents into this run's backup.
  Backups and logs stay unless -Purge. Toolchains, plugin sources and companion
  folders always stay.

.PARAMETER Purge
  With -RemoveState: also delete older backups, logs and parked copies. This
  run's own backup folder is kept so the uninstall itself can be undone.

.PARAMETER NoMachineState
  Never read or write the registry (user PATH and variables). Also switched on
  by UABS_UNINSTALL_SANDBOX=1. Tests use it with -EnvStore.

.PARAMETER EnvStore
  A JSON file standing in for the user environment ({"user": PATH, "env": {}}),
  the same shape TOOLS\app_paths.py --path-store uses. Implies no registry.
  Also read from UABS_UNINSTALL_ENV_STORE.

.PARAMETER ReportPath
  Where the JSON report goes. Default: <state>\logs\uninstall-<stamp>.json.

.EXAMPLE
  powershell -File UNINSTALL.ps1                       # dry run
  powershell -File UNINSTALL.ps1 -Apply                # remove bundle artifacts
  powershell -File UNINSTALL.ps1 -Apply -RemoveState   # and the state folder
  powershell -File UNINSTALL.ps1 -Providers Codex      # one provider only
#>
[CmdletBinding()]
param(
  [switch]$Apply,
  [string[]]$Providers = @(),
  [switch]$RemoveState,
  [switch]$Purge,
  [switch]$NoMachineState,
  [string]$EnvStore,
  [string]$ReportPath
)

$ErrorActionPreference = 'Stop'
$PackRoot = $PSScriptRoot
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $MyInvocation.MyCommand.Path }
$commonScript = Join-Path $PackRoot 'TOOLS\UABS-Common.ps1'
$mcpScript = Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1'
foreach ($required in @($commonScript, $mcpScript, (Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json'))) {
  if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
    Write-Host ('  XX  missing from the pack: ' + $required) -ForegroundColor Red
    exit 2
  }
}
. $commonScript
. $mcpScript

# ---------------------------------------------------------------- arguments ---
$KnownProviders = @('Claude', 'Codex', 'Grok', 'Kimi', 'Hermes', 'Antigravity', 'GrokBot')
# powershell.exe -File passes "Claude,Codex" as one string.
$requested = @($Providers | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$AllProviders = ($requested.Count -eq 0)
$Scope = @()
if ($AllProviders) { $Scope = $KnownProviders }
else {
  foreach ($name in $requested) {
    $hit = @($KnownProviders | Where-Object { $_ -ieq $name })
    if (-not $hit.Count) {
      Write-UabsBad ('Unknown provider: ' + $name + '. Use: ' + ($KnownProviders -join ', '))
      exit 2
    }
    if ($Scope -notcontains $hit[0]) { $Scope += $hit[0] }
  }
}
if ($Purge -and -not $RemoveState) { Write-UabsBad '-Purge needs -RemoveState.'; exit 2 }
if ($RemoveState -and -not $AllProviders) { Write-UabsBad '-RemoveState removes state every provider shares; run it without -Providers.'; exit 2 }

$Sandbox = [bool]$NoMachineState -or ($env:UABS_UNINSTALL_SANDBOX -eq '1')
if (-not $EnvStore -and $env:UABS_UNINSTALL_ENV_STORE) { $EnvStore = $env:UABS_UNINSTALL_ENV_STORE }
if ($EnvStore) { $EnvStore = [IO.Path]::GetFullPath($EnvStore) }

# Same folder as Get-UabsStateRoot (TOOLS\UABS-Common.ps1), computed
# directly: that helper also runs a write probe in LOCALAPPDATA.
$localBase = $env:LOCALAPPDATA
if (-not $localBase) { $localBase = $env:TEMP }
if (-not $localBase) { Write-UabsBad 'LOCALAPPDATA and TEMP are both unset.'; exit 2 }
$StateRoot = [IO.Path]::GetFullPath((Join-Path $localBase 'Ultimate-AI-Starter-Bundle'))
$LegacyStateRoot = Join-Path $localBase 'Skyrim-AI-V5'
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$Catalog = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json
$InstallState = $null
$installStatePath = Join-Path $StateRoot 'install-state.json'
if (Test-Path -LiteralPath $installStatePath -PathType Leaf) {
  try { $InstallState = [IO.File]::ReadAllText($installStatePath) | ConvertFrom-Json } catch { $InstallState = $null }
}
# Installed instruction files carry no marker lines; the instruction ledger
# records where the bundle's blocks are. Read now, before -RemoveState can
# delete the state folder ($null: no ledger on this machine).
$InstructionLedgerPath = Join-Path $StateRoot 'instruction-blocks.json'
$InstructionLedger = Read-UabsInstructionLedger $InstructionLedgerPath
$SoulMark = ''
try { $SoulMark = (([IO.File]::ReadAllText((Join-Path $PackRoot '2-PREAMBLES\SOUL.md'))).Trim() -split '\r?\n')[0] } catch { $SoulMark = '' }

# -------------------------------------------------------------- bookkeeping ---
$Actions = New-Object System.Collections.Generic.List[object]
$Left = New-Object System.Collections.Generic.List[object]
$script:Failures = 0
$script:BackupRoot = $null
$script:BackupIndex = 0
$script:Manifest = New-Object System.Collections.Generic.List[object]
$script:EnvChanged = $false
$script:Python = $null
$script:PythonLooked = $false

function Add-Left([string]$Kind, [string]$Path, [string]$Reason, [string]$Hint = '') {
  foreach ($row in $Left) { if ($row.kind -eq $Kind -and $row.path -eq $Path) { return } }
  $Left.Add([ordered]@{ kind = $Kind; path = $Path; reason = $Reason; hint = $Hint })
  Write-UabsInfo ('kept: ' + $Path + ' - ' + $Reason)
}

function Get-UninstallBackupRoot {
  if (-not $script:BackupRoot) {
    $candidate = Join-Path $StateRoot ('backups\uninstall-' + $Stamp)
    $n = 2
    while (Test-Path -LiteralPath $candidate) { $candidate = Join-Path $StateRoot ('backups\uninstall-' + $Stamp + '-' + $n); $n++ }
    New-Item -ItemType Directory -Force -Path $candidate | Out-Null
    $script:BackupRoot = $candidate
  }
  return $script:BackupRoot
}

function Save-Manifest {
  $root = Get-UninstallBackupRoot
  $doc = [ordered]@{ schema = 1; tool = 'UNINSTALL.ps1'; items = $script:Manifest }
  [IO.File]::WriteAllText((Join-Path $root 'manifest.json'), (ConvertTo-UabsJsonText $doc) + "`n", (New-Object Text.UTF8Encoding $false))
}

function Get-FileCount([string]$Dir) {
  return @(Get-ChildItem -LiteralPath $Dir -Recurse -Force -File -ErrorAction Stop).Count
}

function Save-Backup([string]$Path) {
  # A numbered slot keeps the original leaf name and stays short: skill trees
  # are deep, and a mirrored drive path would pass MAX_PATH on PS 5.1.
  $root = Get-UninstallBackupRoot
  $script:BackupIndex++
  $slot = Join-Path $root ('items\{0:D4}' -f $script:BackupIndex)
  New-Item -ItemType Directory -Force -Path $slot | Out-Null
  $dest = Join-Path $slot (Split-Path -Leaf $Path)
  if (Test-Path -LiteralPath $Path -PathType Container) {
    Copy-Item -LiteralPath $Path -Destination $dest -Recurse -Force
    if ((Get-FileCount $Path) -ne (Get-FileCount $dest)) { throw ('backup copy is incomplete: ' + $Path) }
  } else {
    [IO.File]::Copy($Path, $dest, $true)
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -cne (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash) {
      throw ('backup copy did not verify: ' + $Path)
    }
  }
  $script:Manifest.Add([ordered]@{ original = $Path; backup = $dest })
  Save-Manifest
  return $dest
}

function Save-EnvBackup([string]$Name, $Value) {
  $root = Get-UninstallBackupRoot
  $path = Join-Path $root 'environment-before.json'
  $doc = New-Object 'System.Collections.Generic.Dictionary[string,object]'
  if (Test-Path -LiteralPath $path -PathType Leaf) { $doc = ConvertFrom-UabsJsonText ([IO.File]::ReadAllText($path)) }
  if (-not $doc.ContainsKey($Name)) { $doc[$Name] = $Value }
  [IO.File]::WriteAllText($path, (ConvertTo-UabsJsonText $doc) + "`n", (New-Object Text.UTF8Encoding $false))
  $script:Manifest.Add([ordered]@{ original = ('user environment: ' + $Name); backup = $path })
  Save-Manifest
}

# One change: recorded always, performed only with -Apply after its backups
# verify. Parameter names are rc* so the action block (resolved dynamically in
# the caller's scope) never sees one of them in place of the caller's variable.
function Register-Change {
  param([string]$rcKind, [string]$rcPath, [string]$rcDetail, [string[]]$rcBackups = @(), [scriptblock]$rcAction)
  $rcEntry = [ordered]@{ kind = $rcKind; path = $rcPath; detail = $rcDetail; status = 'planned'; backup = @() }
  $Actions.Add($rcEntry)
  if (-not $Apply) { Write-UabsInfo ('would ' + $rcDetail + ': ' + $rcPath); return $true }
  try {
    foreach ($rcB in @($rcBackups)) {
      if ($rcB -and (Test-Path -LiteralPath $rcB)) { $rcEntry['backup'] = @($rcEntry['backup']) + @(Save-Backup $rcB) }
    }
    & $rcAction
    $rcEntry['status'] = 'done'
    Write-UabsOk ($rcDetail + ': ' + $rcPath)
    return $true
  } catch {
    $rcEntry['status'] = 'failed'
    $rcEntry['error'] = $_.Exception.Message
    $script:Failures++
    Write-UabsBad ('could not ' + $rcDetail + ': ' + $rcPath + ' - ' + $_.Exception.Message)
    return $false
  }
}

# ------------------------------------------------------- machine-state seam ---
# Every registry read and write goes through these two functions. With
# -NoMachineState / UABS_UNINSTALL_SANDBOX=1 the registry is never opened; an
# -EnvStore file stands in for it.
function Read-EnvStoreDocument {
  if (Test-Path -LiteralPath $EnvStore -PathType Leaf) {
    $text = [IO.File]::ReadAllText($EnvStore)
    if ($text.Trim()) { return ,(ConvertFrom-UabsJsonText $text) }
  }
  return ,(New-Object 'System.Collections.Generic.Dictionary[string,object]')
}

function Get-MachineUserEnv([string]$Name) {
  if ($EnvStore) {
    $doc = Read-EnvStoreDocument
    if ($Name -eq 'Path') { if ($doc.ContainsKey('user')) { return [string]$doc['user'] }; return $null }
    if ($doc.ContainsKey('env') -and $doc['env'] -is [System.Collections.IDictionary] -and $doc['env'].ContainsKey($Name)) { return [string]$doc['env'][$Name] }
    return $null
  }
  if ($Sandbox) { return $null }
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $false)
  if (-not $key) { return $null }
  try {
    $value = $key.GetValue($Name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
    if ($null -eq $value) { return $null }
    return [string]$value
  } finally { $key.Close() }
}

function Set-MachineUserEnv([string]$Name, $Value) {
  if ($EnvStore) {
    $doc = Read-EnvStoreDocument
    if ($Name -eq 'Path') { $doc['user'] = [string]$Value }
    else {
      if (-not ($doc.ContainsKey('env') -and $doc['env'] -is [System.Collections.IDictionary])) { $doc['env'] = New-Object 'System.Collections.Generic.Dictionary[string,object]' }
      if ($null -eq $Value) { [void]$doc['env'].Remove($Name) } else { $doc['env'][$Name] = [string]$Value }
    }
    [IO.File]::WriteAllText($EnvStore, (ConvertTo-UabsJsonText $doc) + "`n", (New-Object Text.UTF8Encoding $false))
    return
  }
  if ($Sandbox) { throw 'machine state is switched off for this run' }
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
  try {
    if ($null -eq $Value) { $key.DeleteValue($Name, $false) }
    else {
      # Keep the value type: a REG_EXPAND_SZ PATH holds %VARIABLES%.
      $kind = [Microsoft.Win32.RegistryValueKind]::String
      try { $kind = $key.GetValueKind($Name) } catch { }
      $key.SetValue($Name, [string]$Value, $kind)
    }
  } finally { $key.Close() }
  $script:EnvChanged = $true
}

function Send-EnvironmentChange {
  if (-not $script:EnvChanged) { return }
  try {
    if (-not ('UabsUninstallNative' -as [type])) {
      Add-Type -Namespace '' -Name 'UabsUninstallNative' -MemberDefinition '[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint Msg, UIntPtr wParam, string lParam, uint fuFlags, uint uTimeout, out UIntPtr lpdwResult);'
    }
    $result = [UIntPtr]::Zero
    [void][UabsUninstallNative]::SendMessageTimeout([IntPtr]0xffff, 0x1A, [UIntPtr]::Zero, 'Environment', 2, 5000, [ref]$result)
  } catch { Write-UabsWarn 'environment change broadcast failed; open a new terminal or sign out to pick it up' }
}

# ------------------------------------------------------------------ helpers ---
function Get-ProviderHomePath([string]$Provider) {
  # Process scope, then the user variable through the seam, then the default:
  # the order of Get-UabsProviderHome (TOOLS\UABS-Common.ps1).
  $meta = $Catalog.providers.$Provider
  $value = [Environment]::GetEnvironmentVariable([string]$meta.home_env, 'Process')
  if (-not $value) { $value = Get-MachineUserEnv ([string]$meta.home_env) }
  if ($value) { $value = [Environment]::ExpandEnvironmentVariables($value) }
  else { $value = [Environment]::ExpandEnvironmentVariables([string]$meta.home_default) }
  if ($Provider -eq 'Hermes') { $value = Get-UabsHermesHomeRoot $value }
  return [IO.Path]::GetFullPath($value)
}

function Get-ProviderSkillsPath([string]$Provider) {
  # Codex reads $HOME\.agents\skills (Get-UabsProviderSkillsDir, TOOLS\UABS-Common.ps1).
  if ($Provider -eq 'Codex') { return (Join-Path $env:USERPROFILE '.agents\skills') }
  # The catalog's skills path is relative to the provider home (GrokBot:
  # workspace\.agents\skills).
  $rel = ''
  if ($Catalog -and $Catalog.providers -and $Catalog.providers.$Provider) { $rel = [string]$Catalog.providers.$Provider.skills }
  if (-not $rel) { $rel = 'skills' }
  return (Join-Path (Get-ProviderHomePath $Provider) $rel)
}

function Get-HermesProfileDirs {
  $root = Join-Path (Get-ProviderHomePath 'Hermes') 'profiles'
  return @(Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike '.*' })
}

function Test-Within([string]$Child, [string]$Root) {
  try {
    $c = [IO.Path]::GetFullPath($Child).TrimEnd('\')
    $r = [IO.Path]::GetFullPath($Root).TrimEnd('\')
  } catch { return $false }
  return ($c -ieq $r) -or $c.StartsWith($r + '\', [StringComparison]::OrdinalIgnoreCase)
}

function Test-SamePath([string]$A, [string]$B) {
  if (-not $A -or -not $B) { return $false }
  try {
    return ([IO.Path]::GetFullPath([Environment]::ExpandEnvironmentVariables($A).Replace('/', '\')).TrimEnd('\') -ieq
            [IO.Path]::GetFullPath([Environment]::ExpandEnvironmentVariables($B).Replace('/', '\')).TrimEnd('\'))
  } catch { return $false }
}

function Test-Reparse([string]$Path) {
  try { return [bool](([IO.File]::GetAttributes($Path)) -band [IO.FileAttributes]::ReparsePoint) } catch { return $false }
}

function Test-TreeHasReparse([string]$Dir) {
  # Walks without following links; a linked folder anywhere inside means the
  # tree is not only ours.
  $stack = New-Object System.Collections.Generic.Stack[string]
  $stack.Push($Dir)
  while ($stack.Count) {
    $current = $stack.Pop()
    foreach ($entry in [IO.Directory]::GetFileSystemEntries($current)) {
      $attr = [IO.File]::GetAttributes($entry)
      if ($attr -band [IO.FileAttributes]::ReparsePoint) { return $true }
      if ($attr -band [IO.FileAttributes]::Directory) { $stack.Push($entry) }
    }
  }
  return $false
}

function Read-TextFile([string]$Path) {
  $bytes = [IO.File]::ReadAllBytes($Path)
  $bom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
  return @{ Text = [IO.File]::ReadAllText($Path); Bom = $bom }
}

function ConvertTo-NormalText([string]$Text) {
  if ($null -eq $Text) { return '' }
  return (($Text.TrimStart([char]0xFEFF)) -replace "`r`n", "`n").Trim()
}

function Get-PythonPath {
  if (-not $script:PythonLooked) {
    $script:PythonLooked = $true
    try { $script:Python = Get-UabsPythonExecutable } catch { $script:Python = $null }
  }
  return $script:Python
}

function Invoke-PackPython([string[]]$PyArgs) {
  $py = Get-PythonPath
  if (-not $py) { throw 'no working Python found' }
  $saved = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try { $out = & $py @PyArgs 2>&1 | Out-String; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $saved }
  if ($code -ne 0) { throw ('exit ' + $code + ': ' + $out.Trim()) }
}

# ------------------------------------------------------ marker block removal ---
# Installed files carry no marker lines: Get-RestoredInstruction puts them back
# in memory from the instruction ledger first, then these patterns apply as
# they always did. The installer's block patterns, each closed by its line ending:
#   preamble, overflow, legacy soul   Install-UabsPreambleBlock
#   packs                             Update-UabsInstructionPacks
#   profile                           Update-UabsInstructionProfile
#   agent teams                       Update-UabsClaudeAgentTeam, Update-UabsCodexAgentTeam
# (all in TOOLS\UABS-Common.ps1)
$BlockPatterns = [ordered]@{
  'claude-agent-team' = '(?ms)^[ \t]*<!-- agent-team:start -->[ \t]*\r?\n.*?^[ \t]*<!-- agent-team:end -->[ \t]*(?:\r?\n|\z)'
  'codex-agent-team'  = '(?ms)^[ \t]*<!-- codex-agent-team:start -->[ \t]*\r?\n.*?^[ \t]*<!-- codex-agent-team:end -->[ \t]*(?:\r?\n|\z)'
  'profile'           = '(?ms)^[ \t]*<!-- UABS-PROFILE -->[ \t]*\r?\n.*?^[ \t]*<!-- /UABS-PROFILE -->[ \t]*(?:\r?\n|\z)'
  'pack'              = '(?ms)^[ \t]*<!-- UABS-PACK:([a-z0-9-]+) -->[ \t]*\r?\n.*?^[ \t]*<!-- /UABS-PACK:\1 -->[ \t]*(?:\r?\n|\z)'
  'preamble'          = '(?ms)^[ \t]*<!-- UABS-PREAMBLE -->[ \t]*\r?\n.*?^[ \t]*<!-- /UABS-PREAMBLE -->[ \t]*(?:\r?\n|\z)'
  'preamble-overflow' = '(?ms)^[ \t]*<!-- UABS-PREAMBLE-2 -->[ \t]*\r?\n.*?^[ \t]*<!-- /UABS-PREAMBLE-2 -->[ \t]*(?:\r?\n|\z)'
  'legacy-soul'       = '(?ms)^[ \t]*<!-- ULTIMATE-AI-STARTER-BUNDLE SOUL[^\r\n]*-->[ \t]*\r?\n.*?^[ \t]*<!-- /ULTIMATE-AI-STARTER-BUNDLE SOUL -->[ \t]*(?:\r?\n|\z)'
}
$MarkerOpeners = '<!-- (?:agent-team:start|codex-agent-team:start|UABS-PROFILE|UABS-PACK:|UABS-PREAMBLE|/UABS-PREAMBLE|ULTIMATE-AI-STARTER-BUNDLE SOUL)'

function Remove-MarkerBlocks([string]$Text) {
  # A removed block takes the one blank-line separator the installer added with
  # it; every other byte stays where it was.
  $removed = New-Object System.Collections.Generic.List[string]
  foreach ($key in @($BlockPatterns.Keys)) {
    while ($true) {
      $m = [regex]::Match($Text, $BlockPatterns[$key])
      if (-not $m.Success) { break }
      $before = $Text.Substring(0, $m.Index)
      $after = $Text.Substring($m.Index + $m.Length)
      if ([regex]::IsMatch($before, '(?:\A|\n)[ \t]*\r?\n\z')) {
        if ($before.EndsWith("`r`n")) { $before = $before.Substring(0, $before.Length - 2) }
        else { $before = $before.Substring(0, $before.Length - 1) }
      } elseif ($before.Length -eq 0) {
        if ($after.StartsWith("`r`n")) { $after = $after.Substring(2) }
        elseif ($after.StartsWith("`n")) { $after = $after.Substring(1) }
      }
      $Text = $before + $after
      $removed.Add($key)
    }
  }
  return @{ Text = $Text; Removed = $removed }
}

function Get-RestoredInstruction([string]$Path) {
  <# The file's marked form: installed files carry no marker lines, the
     instruction ledger (read once, before -RemoveState can delete it) says
     where the bundle's blocks are (Restore-UabsInstructionText, TOOLS\UABS-Common.ps1). #>
  $file = Read-TextFile $Path
  $r = @{ Text = $file.Text; Bom = $file.Bom; Missing = @(); Recorded = $false }
  if ($null -ne $InstructionLedger) {
    $entry = $InstructionLedger[(Get-UabsInstructionLedgerKey $Path)]
    if ($entry -and $entry.blocks) {
      $r.Recorded = $true
      $restored = Restore-UabsInstructionText -Text $file.Text -Blocks @($entry.blocks)
      $r.Text = $restored.Text
      if (-not (Test-UabsInstructionHasMarkers $file.Text)) { $r.Missing = @($restored.Missing) }
    }
  }
  return $r
}

function Get-RetiredHeads([string]$Provider) {
  # Starter heads older installers copied into a missing instruction file
  # (Remove-UabsRetiredInstructionHeads, TOOLS\UABS-Common.ps1).
  $dir = Join-Path $PackRoot '1-TAILORED-PROVIDER-TREES\RETIRED-STARTER-HEADS'
  return @(Get-ChildItem -LiteralPath $dir -Filter ($Provider + '-*.txt') -File -ErrorAction SilentlyContinue | ForEach-Object { ConvertTo-NormalText ([IO.File]::ReadAllText($_.FullName)) })
}

function Clear-InstructionFile {
  param([string]$Provider, [string]$Path, [string]$HeadsOf, [switch]$DeleteIfEmpty)
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
  if (Test-Reparse $Path) { Add-Left 'instructions' $Path 'linked file; never edited'; return }
  $file = Get-RestoredInstruction $Path
  if (@($file.Missing).Count) {
    Add-Left 'instructions' $Path ('bundle block not found (' + ((@($file.Missing) | Select-Object -Unique) -join ', ') + '): edited beyond its first and last lines; that text is left as is') 'Remove what is left of it by hand.'
  }
  $result = Remove-MarkerBlocks $file.Text
  $new = $result.Text
  if (-not $result.Removed.Count) {
    if ([regex]::IsMatch($new, $MarkerOpeners)) { Add-Left 'instructions' $Path 'a bundle marker without its closing pair; left as is' 'Remove the marker by hand.' }
    elseif ($null -eq $InstructionLedger -and $SoulMark -and $new.Contains($SoulMark)) {
      # No markers and no ledger: the bundle cannot say which text is its own.
      Add-Left 'instructions' $Path 'holds bundle text, but the instruction ledger is gone and the file has no markers; left in place rather than guessed at' 'Remove the bundle sections by hand (INSTRUCTION-FILES\ in the pack shows the text the bundle wires).'
    }
    return
  }
  $blockList = (@($result.Removed) | Select-Object -Unique) -join ', '
  $norm = ConvertTo-NormalText $new
  $delete = $false
  $why = ''
  if ($HeadsOf -and $norm -and (@(Get-RetiredHeads $HeadsOf) -ccontains $norm)) {
    # Older installers copied a starter head only when no instruction file
    # existed, so a file holding nothing but one was created by the bundle.
    $delete = $true; $why = 'only the bundle starter head was left'
  } elseif ($DeleteIfEmpty -and -not $norm) {
    $delete = $true; $why = 'empty'
  }
  $ledgerPath = $InstructionLedgerPath
  if ($delete) {
    [void](Register-Change -rcKind 'remove-file' -rcPath $Path -rcDetail ($Provider + ': remove bundle blocks (' + $blockList + '); file deleted, ' + $why) -rcBackups @($Path) -rcAction {
      Remove-Item -LiteralPath $Path -Force
      Remove-UabsInstructionLedgerEntry -Path $Path -LedgerPath $ledgerPath
    })
  } else {
    [void](Register-Change -rcKind 'edit-file' -rcPath $Path -rcDetail ($Provider + ': remove bundle blocks (' + $blockList + ')') -rcBackups @($Path) -rcAction {
      [IO.File]::WriteAllText($Path, $new, (New-Object Text.UTF8Encoding $file.Bom))
      Remove-UabsInstructionLedgerEntry -Path $Path -LedgerPath $ledgerPath
    })
    if (-not $norm) { Add-Left 'instructions' $Path 'now empty; kept because the bundle cannot prove it created this file' 'Delete it by hand if you do not need it.' }
  }
  if ([regex]::IsMatch($new, $MarkerOpeners)) { Add-Left 'instructions' $Path 'a bundle marker without its closing pair remains' 'Remove the marker by hand.' }
}

# ------------------------------------------------------------------ skills ---
function Remove-OwnedSkill {
  param([string]$Dir, [string]$Expected, [string]$Label, [switch]$Ordinal)
  if (-not (Test-Path -LiteralPath $Dir)) { return }
  if (Test-Reparse $Dir) { Add-Left 'skill-link' $Dir 'linked skill folder (junction or symlink); never touched'; return }
  if (-not (Test-Path -LiteralPath $Dir -PathType Container)) { return }
  if (Test-TreeHasReparse $Dir) { Add-Left 'skill' $Dir 'contains a linked folder; left as is'; return }
  # The ledger digest is Get-UabsTreeDigest's (TOOLS\sync_skills.py compute_tree_digest); a
  # skill that ran since install may only add interpreter caches.
  $owned = $false
  if ($Ordinal) {
    $owned = ((Get-UabsTreeDigest $Dir -Ordinal) -ceq $Expected) -or ((Get-UabsTreeDigest $Dir -Ordinal -SkipCaches) -ceq $Expected)
  } else {
    $owned = ((Get-UabsTreeDigest $Dir) -ceq $Expected) -or ((Get-UabsTreeDigest $Dir -SkipCaches) -ceq $Expected)
  }
  if (-not $owned) {
    Add-Left 'skill-edited' $Dir ('changed since the bundle installed it (' + $Label + '); kept') 'Delete the folder by hand if you no longer want it.'
    return
  }
  [void](Register-Change -rcKind 'remove-skill' -rcPath $Dir -rcDetail ('remove bundle skill (' + $Label + ')') -rcBackups @($Dir) -rcAction {
    [IO.Directory]::Delete($Dir, $true)
  })
}

# ---------------------------------------------------------------- JSON io ---
function Read-JsonFile([string]$Path) {
  $raw = Read-TextFile $Path
  $doc = $null
  if ($raw.Text.Trim()) { $doc = ConvertFrom-UabsJsonText $raw.Text }
  return @{ Doc = $doc; Text = $raw.Text; Bom = $raw.Bom }
}

function Write-JsonFile([string]$Path, $Doc, $Original) {
  # Node-style layout (what the apps and the installer write), with the file's
  # own newline convention, trailing newline and BOM.
  $nl = "`n"
  if ($Original.Text.Contains("`r`n")) { $nl = "`r`n" }
  $text = (ConvertTo-UabsJsonText $Doc) -replace "`n", $nl
  if ($Original.Text.EndsWith("`n")) { $text += $nl }
  [IO.File]::WriteAllText($Path, $text, (New-Object Text.UTF8Encoding $Original.Bom))
}

# ------------------------------------------------------------------- hooks ---
# assumption_gate.py, rtk_safe_hook.py and eol_guard.py are retired: an older install still carries their entries.
$GateNames = @('completeness_gate.py', 'assumption_gate.py', 'rtk_safe_hook.py', 'hermes_gateway_guard.py', 'pre_tool_hook.py', 'post_tool_hook.py', 'eol_guard.py')
$HookRoots = @((Join-Path $StateRoot 'hooks'), (Join-Path $LegacyStateRoot 'hooks'), (Join-Path $PackRoot 'TOOLS\hooks'))
if ($InstallState -and $InstallState.pack_root) { $HookRoots += (Join-Path ([string]$InstallState.pack_root) 'TOOLS\hooks') }
$HookRoots = @($HookRoots | ForEach-Object { try { [IO.Path]::GetFullPath($_).TrimEnd('\') } catch { } } | Where-Object { $_ } | Select-Object -Unique)
# Command shapes the installer writes:
#   gates          Test-BundleHookCommand / New-HookBlock, TOOLS\Install-Completeness-Gate.ps1
#   prompt hooks   _owns_command, TOOLS\hooks\ponytail_auto.py (also task_router_hook.py)
#   agent route    _owns, TOOLS\hooks\agent_route_hook.py
$HookShapes = @(
  @{ Rx = '^\s*(?:&\s+)?(?:"[^"]+"|''[^'']+''|[^\s"'']+)\s+(?:"(?<double>[^"]+)"|''(?<single>[^'']+)''|(?<plain>[^\s"'']+))\s+--(?:pre|stop|post)\s*$'; Names = $GateNames },
  @{ Rx = '^\s*(?:"[^"]+"|\S+)\s+"(?<double>[^"]+)"\s+hook(?:\s+--event\s+pre_llm_call)?\s+--format\s+(?:claude|hermes)\s*$'; Names = @('ponytail_auto.py', 'task_router_hook.py') },
  @{ Rx = '^\s*(?:"[^"]+"|\S+)\s+"(?<double>[^"]+)"\s+hook\s*$'; Names = @('agent_route_hook.py') }
)

function Test-OwnedHookCommand([string]$Command) {
  if (-not $Command) { return $false }
  foreach ($shape in $HookShapes) {
    $m = [regex]::Match($Command, $shape.Rx)
    if (-not $m.Success) { continue }
    $script = @('double', 'single', 'plain' | ForEach-Object { $m.Groups[$_].Value } | Where-Object { $_ }) | Select-Object -First 1
    if (-not $script) { continue }
    try { $full = [IO.Path]::GetFullPath($script.Replace('/', '\')) } catch { continue }
    $dir = [IO.Path]::GetDirectoryName($full).TrimEnd('\')
    $leaf = [IO.Path]::GetFileName($full)
    if (@($HookRoots | Where-Object { $_ -ieq $dir }).Count -and @($shape.Names | Where-Object { $_ -ieq $leaf }).Count) { return $true }
  }
  return $false
}

function Test-OwnedCodexLegacyCommand([string]$Command) {
  # Retired Codex executable gates: Repair-UabsCodexLegacyHooks, TOOLS\UABS-Common.ps1.
  if (-not $Command) { return $false }
  $alt = (@($HookRoots | ForEach-Object { [regex]::Escape($_.Replace('\', '/')) })) -join '|'
  $rx = '(?i)(?:^|[\s"''])(?:' + $alt + ')/(completeness_gate\.py|assumption_gate\.py|rtk_safe_hook\.py|hermes_gateway_guard\.py|pre_tool_hook\.py)(?=[\s"'']|$)'
  return [regex]::IsMatch($Command.Replace('\', '/'), $rx)
}

function Remove-OwnedHookHandlers($Doc, [switch]$CodexLegacy) {
  if ($Doc -isnot [System.Collections.IDictionary] -or -not $Doc.ContainsKey('hooks')) { return 0 }
  $hooks = $Doc['hooks']
  if ($hooks -isnot [System.Collections.IDictionary]) { return 0 }
  $removed = 0
  foreach ($evt in @($hooks.Keys)) {
    $groups = $hooks[$evt]
    if ($groups -isnot [System.Collections.IList]) { continue }
    $kept = New-Object System.Collections.Generic.List[object]
    $evtRemoved = 0
    foreach ($group in @($groups)) {
      if ($group -isnot [System.Collections.IDictionary] -or -not $group.ContainsKey('hooks') -or $group['hooks'] -isnot [System.Collections.IList]) { $kept.Add($group); continue }
      $handlers = New-Object System.Collections.Generic.List[object]
      $groupRemoved = 0
      foreach ($handler in @($group['hooks'])) {
        $ours = $false
        if ($handler -is [System.Collections.IDictionary]) {
          # `command` plus `args` is how Claude Code starts a program without a shell.
          if ($handler.ContainsKey('args') -and (Test-OwnedHookCommand (Get-UabsHookHandlerText $handler))) { $ours = $true }
          foreach ($field in @('command', 'commandWindows', 'command_windows')) {
            if (-not $handler.ContainsKey($field) -or $handler[$field] -isnot [string]) { continue }
            if (Test-OwnedHookCommand $handler[$field]) { $ours = $true }
            elseif ($CodexLegacy -and (Test-OwnedCodexLegacyCommand $handler[$field])) { $ours = $true }
          }
        }
        if ($ours) { $groupRemoved++ } else { $handlers.Add($handler) }
      }
      if (-not $groupRemoved) { $kept.Add($group); continue }
      $evtRemoved += $groupRemoved
      if ($handlers.Count) { $group['hooks'] = $handlers.ToArray(); $kept.Add($group) }
    }
    if ($evtRemoved) {
      $removed += $evtRemoved
      if ($kept.Count) { $hooks[$evt] = $kept.ToArray() } else { [void]$hooks.Remove($evt) }
    }
  }
  if ($removed -and $hooks.Count -eq 0) { [void]$Doc.Remove('hooks') }
  return $removed
}

function Clear-HookFile {
  param([string]$Provider, [string]$Path, [switch]$BundleFile, [switch]$CodexLegacy)
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
  if (Test-Reparse $Path) { Add-Left 'hooks' $Path 'linked file; never edited'; return }
  try { $json = Read-JsonFile $Path } catch { Add-Left 'hooks' $Path ('not valid JSON; not edited: ' + $_.Exception.Message); return }
  $doc = $json.Doc
  if ($doc -isnot [System.Collections.IDictionary]) { return }
  $count = Remove-OwnedHookHandlers $doc -CodexLegacy:$CodexLegacy
  if (-not $count) { return }
  if ($BundleFile -and $doc.Count -eq 0) {
    # hooks\ultimate-bundle.json is the bundle's own file
    # (Grok branch of TOOLS\Install-Completeness-Gate.ps1); nothing of the user's is left.
    [void](Register-Change -rcKind 'remove-file' -rcPath $Path -rcDetail ($Provider + ': remove bundle hook file (' + $count + ' handler(s))') -rcBackups @($Path) -rcAction {
      Remove-Item -LiteralPath $Path -Force
    })
  } else {
    [void](Register-Change -rcKind 'edit-file' -rcPath $Path -rcDetail ($Provider + ': remove ' + $count + ' bundle hook handler(s)') -rcBackups @($Path) -rcAction {
      Write-JsonFile -Path $Path -Doc $doc -Original $json
    })
  }
}

# --------------------------------------------------------------------- MCP ---
$GithubMcpExe = Join-Path $StateRoot 'github-mcp-server\github-mcp-server.exe'
$ToolboxEnvNames = @('CODEBASE_MEMORY_MCP', 'UABS_PYTHON', 'ROBLOX_FORGE_ROOT', 'SAINTSROW_FORGE_ROOT', 'HOUSECARL_MCP', 'HOUSECARL_ROOT', 'SKYRIM_MO2_INSTANCE', 'HouseCarl__Mo2InstanceDir', 'SKYRIM_FORGE_ROOT')
# Server definitions: $servers in TOOLS\Add-Reasoning-MCPs.ps1; the TOML note
# line is written above each table by Add-UabsMcpToml (TOOLS\UABS-Mcp-Write.ps1).
$McpNotes = @{
  'context7' = 'live library/API docs - stops invented signatures'
  'github'   = 'repos, PRs, releases, CI status (official server, scoped toolsets)'
  'headroom' = 'context inspection and compression'
  'toolbox'  = 'switched-off project tools on demand (find, describe, call)'
}

function Test-OwnProgram([string]$Id, [string]$Command) {
  <# The copy the bundle registers or recorded, or one that is no longer there. Another copy
     that still works is the user's. #>
  if (-not [IO.Path]::IsPathRooted($Command)) { return $true }
  if (-not [IO.File]::Exists($Command)) { return $true }
  $leaf = [IO.Path]::GetFileName($Command)
  $known = @(Join-Path $env:USERPROFILE ".local\bin\$leaf") + @(if ($Id -ne 'headroom') { Get-MachineUserEnv 'UABS_TOOLBOX_CMD' } elseif ($Sandbox -or $EnvStore) { Get-MachineUserEnv 'HEADROOM_CMD' } else { Get-UabsHeadroomCommand })
  if ($InstallState -and $InstallState.components) {
    $known += @($InstallState.components.PSObject.Properties | ForEach-Object { if ($_.Value -and $_.Value.PSObject.Properties['exe']) { [string]$_.Value.exe } })
  }
  return [bool]@($known | Where-Object { Test-SamePath $Command $_ }).Count
}

function Test-OwnedMcp([string]$Id, [string]$Command, [string[]]$ArgList, [string[]]$EnvKeys, [string[]]$ExtraKeys) {
  if (@($ExtraKeys).Count) { return 'extra settings: ' + (@($ExtraKeys) -join ', ') }
  if (-not $Command) { return 'no command' }
  $leaf = [IO.Path]::GetFileNameWithoutExtension($Command.Replace('/', '\'))
  $argText = (@($ArgList) -join ' ')
  $allowedEnv = @()
  # The same rule as every writer: a whole start command the bundle has shipped.
  if ($McpNotes.ContainsKey($Id) -and -not (Test-UabsBundleLaunch -Server @{ id = $Id } -Launch ((@($Command) + @($ArgList)) -join "`n"))) { return 'different command or arguments' }
  switch ($Id) {
    'context7' { $allowedEnv = @('CONTEXT7_API_KEY') }
    'github' {
      if (-not (Test-SamePath $Command $GithubMcpExe) -or $argText -cne 'stdio --toolsets context,repos,pull_requests,actions,issues') { return 'different command or arguments' }
      $allowedEnv = @('GITHUB_PERSONAL_ACCESS_TOKEN')
    }
    'headroom' {
      if ($leaf -ine 'headroom' -or $argText -cne 'mcp serve') { return 'different command or arguments' }
      if (-not (Test-OwnProgram $Id $Command)) { return 'another copy of the program' }
    }
    'toolbox' {
      if ($leaf -ine 'uabs-toolbox' -or @($ArgList).Count -ne 0) { return 'different command or arguments' }
      if (-not (Test-OwnProgram $Id $Command)) { return 'another copy of the program' }
      $allowedEnv = $ToolboxEnvNames
    }
    default { return 'not a bundle server name' }
  }
  $foreign = @($EnvKeys | Where-Object { $allowedEnv -notcontains $_ })
  if ($foreign.Count) { return 'extra environment: ' + ($foreign -join ', ') }
  return ''
}

function Clear-McpJson([string]$Provider, [string]$Path) {
  if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
  if (Test-Reparse $Path) { Add-Left 'mcp' $Path 'linked file; never edited'; return }
  try { $json = Read-JsonFile $Path } catch { Add-Left 'mcp' $Path ('not valid JSON; not edited: ' + $_.Exception.Message); return }
  $doc = $json.Doc
  if ($doc -isnot [System.Collections.IDictionary] -or -not $doc.ContainsKey('mcpServers') -or $doc['mcpServers'] -isnot [System.Collections.IDictionary]) { return }
  $servers = $doc['mcpServers']
  $drop = @()
  foreach ($id in @($McpNotes.Keys)) {
    if (-not $servers.ContainsKey($id)) { continue }
    $entry = $servers[$id]
    if ($entry -isnot [System.Collections.IDictionary]) { Add-Left 'mcp' ($Path + ' :: ' + $id) 'not the shape the bundle writes; yours'; continue }
    $cmd = if ($entry.ContainsKey('command')) { [string]$entry['command'] } else { '' }
    $argList = @()
    if ($entry.ContainsKey('args') -and $entry['args'] -is [System.Collections.IList]) { $argList = @($entry['args'] | ForEach-Object { [string]$_ }) }
    $envKeys = @()
    if ($entry.ContainsKey('env') -and $entry['env'] -is [System.Collections.IDictionary]) { $envKeys = @($entry['env'].Keys) }
    $extra = @($entry.Keys | Where-Object { $_ -notin @('command', 'args', 'env') -and -not ($_ -eq 'type' -and [string]$entry[$_] -eq 'stdio') })
    $why = Test-OwnedMcp -Id $id -Command $cmd -ArgList $argList -EnvKeys $envKeys -ExtraKeys $extra
    if ($why) { Add-Left 'mcp' ($Path + ' :: ' + $id) ('same name, not the bundle definition (' + $why + '); yours') ; continue }
    $drop += $id
  }
  if (-not $drop.Count) { return }
  [void](Register-Change -rcKind 'edit-file' -rcPath $Path -rcDetail ($Provider + ': remove bundle MCP server(s) ' + ($drop -join ', ')) -rcBackups @($Path) -rcAction {
    foreach ($id in $drop) { [void]$servers.Remove($id) }
    Write-JsonFile -Path $Path -Doc $doc -Original $json
  })
}

function ConvertFrom-TomlScalar([string]$Value) {
  $v = $Value.Trim()
  $m = [regex]::Match($v, '^"((?:[^"\\]|\\.)*)"$')
  if ($m.Success) { return @{ Ok = $true; Value = [string](ConvertFrom-Json ('"' + $m.Groups[1].Value + '"')) } }
  $m = [regex]::Match($v, "^'([^']*)'$")
  if ($m.Success) { return @{ Ok = $true; Value = $m.Groups[1].Value } }
  if ($v -match '^(?:true|false|\d+)$') { return @{ Ok = $true; Value = $v } }
  return @{ Ok = $false; Value = $null }
}

function Find-TomlServer([string]$Text, [string]$Id) {
  $e = [regex]::Escape($Id)
  $alt = '(?:' + $e + '|"' + $e + '"|''' + $e + ''')'
  # A table ends where the next header (or the comments right above it)
  # starts, unless that header is its own sub-table (as Add-UabsMcpToml matches it).
  $rx = '(?ms)^[ \t]*\[mcp_servers\.' + $alt + '\][ \t]*\r?\n.*?(?=^[ \t]*(?:#[^\r\n]*\r?\n[ \t]*)*\[(?!mcp_servers\.' + $alt + '\.)|\z)'
  $m = [regex]::Match($Text, $rx)
  if (-not $m.Success) { return $null }
  $block = $m.Value
  $why = ''
  $command = ''
  $argList = @()
  $envKeys = @()
  $extra = @()
  $am = [regex]::Match($block, '(?ms)^[ \t]*args[ \t]*=[ \t]*\[(?<v>.*?)\]')
  $body = $block
  if ($am.Success) {
    foreach ($s in [regex]::Matches($am.Groups['v'].Value, '"(?:[^"\\]|\\.)*"|''[^'']*''')) {
      $parsed = ConvertFrom-TomlScalar $s.Value
      $argList += [string]$parsed.Value
    }
    $leftover = [regex]::Replace($am.Groups['v'].Value, '"(?:[^"\\]|\\.)*"|''[^'']*''', '') -replace '[\s,]', ''
    if ($leftover) { $why = 'arguments are not plain strings' }
    $body = $block.Remove($am.Index, $am.Length)
  }
  $section = 'main'
  foreach ($line in ($body -split '\r?\n')) {
    $t = $line.Trim()
    if (-not $t -or $t.StartsWith('#')) { continue }
    $h = [regex]::Match($t, '^\[([^\]]+)\]$')
    if ($h.Success) {
      $name = $h.Groups[1].Value -replace '"', '' -replace "'", ''
      if ($name -ceq ('mcp_servers.' + $Id)) { $section = 'main' }
      elseif ($name -ceq ('mcp_servers.' + $Id + '.env')) { $section = 'env' }
      else { $section = 'other'; $extra += ('[' + $name + ']') }
      continue
    }
    $kv = [regex]::Match($t, '^([A-Za-z0-9_-]+)\s*=\s*(.*)$')
    if (-not $kv.Success) { $extra += $t; continue }
    $key = $kv.Groups[1].Value
    $val = ConvertFrom-TomlScalar $kv.Groups[2].Value
    if ($section -eq 'env') { $envKeys += $key; continue }
    if ($section -ne 'main') { continue }
    switch ($key) {
      'command' { if ($val.Ok) { $command = [string]$val.Value } else { $extra += 'command' } }
      'startup_timeout_sec' { if (-not ($val.Ok -and $val.Value -match '^\d+$')) { $extra += $key } }
      'tool_timeout_sec' { if (-not ($val.Ok -and $val.Value -match '^\d+$')) { $extra += $key } }
      'enabled' { if ($val.Value -cne 'true') { $extra += $key } }
      default { $extra += $key }
    }
  }
  if (-not $why) { $why = Test-OwnedMcp -Id $Id -Command $command -ArgList $argList -EnvKeys $envKeys -ExtraKeys $extra }
  # The bundle's one-line note directly above the header goes with the table.
  $start = $m.Index
  $prefix = $Text.Substring(0, $m.Index)
  $note = [regex]::Match($prefix, '(?m)^#[ \t]?(?<n>[^\r\n]*)\r?\n\z')
  if ($note.Success -and $McpNotes.ContainsKey($Id) -and $note.Groups['n'].Value.TrimEnd() -ceq $McpNotes[$Id]) { $start = $note.Index }
  return @{ Start = $start; End = ($m.Index + $m.Length); Why = $why }
}

function Clear-McpToml([string]$Provider, [string]$Path) {
  if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
  if (Test-Reparse $Path) { Add-Left 'mcp' $Path 'linked file; never edited'; return }
  $file = Read-TextFile $Path
  $text = $file.Text
  $drop = @()
  foreach ($id in @($McpNotes.Keys)) {
    $found = Find-TomlServer $text $id
    if (-not $found) { continue }
    if ($found.Why) { Add-Left 'mcp' ($Path + ' :: ' + $id) ('same name, not the bundle definition (' + $found.Why + '); yours'); continue }
    $before = $text.Substring(0, $found.Start)
    $after = $text.Substring($found.End)
    # A table appended at the end took a blank separator line with it.
    if (-not $after -and [regex]::IsMatch($before, '(?:\A|\n)[ \t]*\r?\n\z')) {
      if ($before.EndsWith("`r`n")) { $before = $before.Substring(0, $before.Length - 2) } else { $before = $before.Substring(0, $before.Length - 1) }
    }
    $text = $before + $after
    $drop += $id
  }
  if (-not $drop.Count) { return }
  [void](Register-Change -rcKind 'edit-file' -rcPath $Path -rcDetail ($Provider + ': remove bundle MCP server(s) ' + ($drop -join ', ')) -rcBackups @($Path) -rcAction {
    [IO.File]::WriteAllText($Path, $text, (New-Object Text.UTF8Encoding $file.Bom))
  })
}

# =============================================================== the run ===
$mode = if ($Apply) { 'apply' } else { 'dry run' }
Write-UabsStep ('Ultimate AI Starter Bundle uninstall (' + $mode + ')')
Write-UabsInfo ('providers: ' + ($Scope -join ', '))
Write-UabsInfo ('state folder: ' + $StateRoot)
if ($Sandbox -or $EnvStore) { Write-UabsInfo 'machine state is off: the registry is never read or written in this run' }

$mutex = $null
# The installer's lock is one name per Windows session and guards this user's
# real homes. The fully synthetic test seam (machine state off AND a JSON
# environment store, both test-only) runs on redirected homes, so it cannot
# collide with a real install and must not fail because one is running beside
# it. Any other run, -NoMachineState alone included, takes the lock.
$sandboxHomes = $Sandbox -and [bool]$EnvStore
if ($Apply -and $sandboxHomes) { Write-UabsInfo 'test environment store: the installer lock does not apply to this run' }
if ($Apply -and -not $sandboxHomes) {
  # The installer's own lock (INSTALL-AIO.ps1): never undo half of a running install.
  $mutex = New-Object System.Threading.Mutex($false, 'Local\UltimateAIStarterBundle-Install')
  $owned = $false
  try { $owned = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $owned = $true }
  if (-not $owned) { Write-UabsBad 'The installer is running. Let it finish, then run the uninstaller again.'; exit 1 }
}

try {
  # ---------------------------------------------------------------- a. skills
  Write-UabsStep 'Bundle skills (managed-skill ledgers)'
  $ledgerDir = Join-Path $StateRoot 'managed-skills'
  $ledgers = @(Get-ChildItem -LiteralPath $ledgerDir -Filter '*.json' -File -ErrorAction SilentlyContinue)
  if (-not $ledgers.Count) { Write-UabsInfo 'no managed-skill ledger found' }
  foreach ($lf in $ledgers) {
    $ledger = $null
    try { $ledger = [IO.File]::ReadAllText($lf.FullName) | ConvertFrom-Json } catch { $ledger = $null }
    if (-not $ledger -or $ledger.schema -ne 1 -or $null -eq $ledger.skills) { Add-Left 'ledger' $lf.FullName 'unreadable ledger; its skills were not touched'; continue }
    $ledgerProvider = [string]$ledger.provider
    if (-not $ledgerProvider) { $ledgerProvider = $lf.BaseName }
    $baseName = ($ledgerProvider -split '\.', 2)[0]
    $base = @($KnownProviders | Where-Object { $_ -ieq $baseName }) | Select-Object -First 1
    if (-not $base) { Add-Left 'ledger' $lf.FullName ('unknown provider ' + $ledgerProvider); continue }
    if ($Scope -notcontains $base) { continue }
    $skillDirs = @()
    $profileMatch = [regex]::Match($ledgerProvider, '^(?i)hermes\.(?<p>[A-Za-z0-9][A-Za-z0-9._-]*)$')
    if ($profileMatch.Success) {
      # Hermes profile ledgers are written as provider Hermes.<profile> (Sync-UabsProviderSkills -Provider ('Hermes.' + name), INSTALL-AIO.ps1).
      $skillDirs += (Join-Path (Get-ProviderHomePath 'Hermes') ('profiles\' + $profileMatch.Groups['p'].Value + '\skills'))
    } elseif ($ledgerProvider -match '\.') {
      Add-Left 'ledger' $lf.FullName ('unrecognised profile name in ' + $ledgerProvider); continue
    } else {
      $skillDirs += (Get-ProviderSkillsPath $base)
      # Codex's old root (CODEX_HOME\skills): the installer retires a copy there
      # by the same ledger digest (Codex legacy skill migration, INSTALL-AIO.ps1).
      if ($base -eq 'Codex') { $skillDirs += (Join-Path (Get-ProviderHomePath 'Codex') 'skills') }
    }
    foreach ($row in @($ledger.skills)) {
      $name = [string]$row.name
      $digest = [string]$row.digest
      if ($name -notmatch '^[A-Za-z0-9][A-Za-z0-9._ -]*$' -or $name -match '\.\.' -or -not $digest) { continue }
      foreach ($sd in @($skillDirs | Select-Object -Unique)) {
        Remove-OwnedSkill -Dir (Join-Path $sd $name) -Expected $digest -Label ($ledgerProvider + ' ledger')
      }
    }
  }

  # Opt-in skills carry no ledger; one identical to its source is the bundle's
  # copy (Sync-UabsOptionalSkills, TOOLS\UABS-Common.ps1).
  $optionalRoot = Join-Path $PackRoot 'BUNDLED-TOOLS\optional-skills'
  $allSkillDirs = @()
  foreach ($prov in $Scope) {
    $allSkillDirs += (Get-ProviderSkillsPath $prov)
    if ($prov -eq 'Hermes') { foreach ($pf in (Get-HermesProfileDirs)) { $allSkillDirs += (Join-Path $pf.FullName 'skills') } }
  }
  $allSkillDirs = @($allSkillDirs | Select-Object -Unique)
  foreach ($opt in @(Get-ChildItem -LiteralPath $optionalRoot -Directory -ErrorAction SilentlyContinue)) {
    $expected = $null
    foreach ($sd in $allSkillDirs) {
      $target = Join-Path $sd $opt.Name
      if (-not (Test-Path -LiteralPath $target)) { continue }
      if (-not $expected) { $expected = Get-UabsTreeDigest $opt.FullName -Ordinal }
      Remove-OwnedSkill -Dir $target -Expected $expected -Label 'optional skill' -Ordinal
    }
  }
  # sync_skills.py stages next to the skills folder (work_root in TOOLS\sync_skills.py).
  foreach ($sd in $allSkillDirs) {
    $work = Join-Path (Split-Path -Parent $sd) '.uabs-skill-work'
    if (-not (Test-Path -LiteralPath $work -PathType Container) -or (Test-Reparse $work)) { continue }
    if (@(Get-ChildItem -LiteralPath $work -Force).Count) { Add-Left 'skill-work' $work 'bundle staging folder is not empty; left as is' 'Delete it by hand once no install is running.'; continue }
    [void](Register-Change -rcKind 'remove-dir' -rcPath $work -rcDetail 'remove empty bundle staging folder' -rcAction { Remove-Item -LiteralPath $work -Force })
  }

  # ---------------------------------------------------- b. instruction blocks
  Write-UabsStep 'Instruction files (bundle blocks from the instruction ledger)'
  foreach ($prov in $Scope) {
    $provHome = Get-ProviderHomePath $prov
    if ($prov -eq 'Hermes') {
      Clear-InstructionFile -Provider 'Hermes' -Path (Join-Path $provHome 'SOUL.md')
      foreach ($pf in (Get-HermesProfileDirs)) { Clear-InstructionFile -Provider ('Hermes.' + $pf.Name) -Path (Join-Path $pf.FullName 'SOUL.md') }
      continue
    }
    $meta = $Catalog.providers.$prov
    $instName = [string]$meta.instructions
    if (-not $instName) { $instName = 'AGENTS.md' }   # the preamble step's default
    Clear-InstructionFile -Provider $prov -Path (Join-Path $provHome $instName) -HeadsOf $prov
    if ($prov -eq 'Antigravity') {
      # A second rules file older releases wrote; the installer itself deletes
      # it once empty (legacy profile file, INSTALL-AIO.ps1).
      Clear-InstructionFile -Provider $prov -Path ([IO.Path]::GetFullPath((Join-Path $provHome '..\AGENTS.md'))) -DeleteIfEmpty
      # Overflow skill and operator-profile skill, written whole by the
      # installer (uabs-contract-tail and profile_skill writers, INSTALL-AIO.ps1).
      $tail = Join-Path $provHome 'skills\uabs-contract-tail'
      $tailRef = Join-Path $tail 'references\preamble-tail.md'
      if ((Test-Path -LiteralPath $tail -PathType Container) -and -not (Test-Reparse $tail)) {
        $tailSkill = (@('---', 'name: uabs-contract-tail', 'description: >-',
          "  The closing sections of the delivery contract that do not fit this app's",
          '  24 KB rules-file cap. Read references/preamble-tail.md when a task reaches',
          '  delivery, verification, refusals, or public-facing text.', '---', '',
          'Read [preamble-tail.md](./references/preamble-tail.md) before finishing a task:',
          "it carries the contract sections the app's rules cap cuts off.", '') -join "`n")
        $files = @(Get-ChildItem -LiteralPath $tail -Recurse -Force -File -ErrorAction SilentlyContinue)
        $skillMd = Join-Path $tail 'SKILL.md'
        $whole = (Test-Path -LiteralPath $skillMd -PathType Leaf) -and ([IO.File]::ReadAllText($skillMd) -ceq $tailSkill) -and
          -not @($files | Where-Object { $_.FullName -ine $skillMd -and $_.FullName -ine $tailRef }).Count -and -not (Test-TreeHasReparse $tail)
        if ($whole -and (Test-Path -LiteralPath $tailRef -PathType Leaf)) {
          $whole = -not (ConvertTo-NormalText (Remove-MarkerBlocks (Get-RestoredInstruction $tailRef).Text).Text)
        }
        if ($whole) {
          [void](Register-Change -rcKind 'remove-dir' -rcPath $tail -rcDetail 'Antigravity: remove bundle overflow skill' -rcBackups @($tail) -rcAction { [IO.Directory]::Delete($tail, $true) })
        } else {
          Clear-InstructionFile -Provider $prov -Path $tailRef
          Add-Left 'skill' $tail 'overflow skill holds more than the bundle wrote; kept'
        }
      }
      $opDir = $null
      if ($meta.profile_skill) { $opDir = Join-Path $provHome (([string]$meta.profile_skill).Replace('/', '\')) }
      if ($opDir -and (Test-Path -LiteralPath $opDir -PathType Container) -and -not (Test-Reparse $opDir)) {
        $opHead = (@('---', 'name: uabs-operator-profile', 'description: >-',
          "  The operator's machine map, project owners, working preferences and public-name",
          '  rules for this PC. Use when a task needs local paths, project ownership, model',
          '  routing preferences, or anything about how this operator wants work delivered.', '---', '', '') -join "`n")
        $opMd = Join-Path $opDir 'SKILL.md'
        $opFiles = @(Get-ChildItem -LiteralPath $opDir -Recurse -Force -ErrorAction SilentlyContinue)
        if ($opFiles.Count -eq 1 -and (Test-Path -LiteralPath $opMd -PathType Leaf) -and ([IO.File]::ReadAllText($opMd)).StartsWith($opHead, [StringComparison]::Ordinal)) {
          [void](Register-Change -rcKind 'remove-dir' -rcPath $opDir -rcDetail 'Antigravity: remove bundle operator-profile skill (the source stays in %USERPROFILE%\.uabs\profile)' -rcBackups @($opDir) -rcAction { [IO.Directory]::Delete($opDir, $true) })
        } else {
          Add-Left 'skill' $opDir 'operator-profile skill was changed; kept'
        }
      }
    }
  }

  # --------------------------------------------- output style and agent files
  Write-UabsStep 'Agent files and output style'
  if ($Scope -contains 'Claude') {
    # Install-UabsBundleStyle writes this exact head (Install-UabsBundleStyle, TOOLS\UABS-Common.ps1).
    $style = Join-Path $env:USERPROFILE '.claude\output-styles\Bundle.md'
    $styleHead = "---`nname: `"Bundle`"`ndescription: `"Bundle efficiency style with project frame.`"`nkeep-coding-instructions: true`n---`n`n"
    if ((Test-Path -LiteralPath $style -PathType Leaf) -and -not (Test-Reparse $style)) {
      if (([IO.File]::ReadAllText($style)).StartsWith($styleHead, [StringComparison]::Ordinal)) {
        [void](Register-Change -rcKind 'remove-file' -rcPath $style -rcDetail 'Claude: remove bundle output style' -rcBackups @($style) -rcAction { Remove-Item -LiteralPath $style -Force })
      } else { Add-Left 'output-style' $style 'not the file the bundle writes; kept' }
    }
  }
  # Stamps: $agentStamp and $tierStamp in INSTALL-AIO.ps1.
  $agentSets = @(
    @{ Provider = 'Claude'; Stamp = 'uabs-managed: claude-agent-tier' },
    @{ Provider = 'Codex'; Stamp = 'uabs-managed: agent-tier' },
    @{ Provider = 'Grok'; Stamp = 'uabs-managed: agent-tier' },
    @{ Provider = 'Kimi'; Stamp = 'uabs-managed: agent-tier' },
    @{ Provider = 'Antigravity'; Stamp = 'uabs-managed: agent-tier' }
  )
  foreach ($set in $agentSets) {
    if ($Scope -notcontains $set.Provider) { continue }
    $agentDir = Join-Path (Get-ProviderHomePath $set.Provider) 'agents'
    foreach ($agent in @(Get-ChildItem -LiteralPath $agentDir -File -Force -ErrorAction SilentlyContinue)) {
      if ($agent.Name -match '\.bak$|\.bak-') { continue }
      if ($agent.Length -gt 1MB -or (Test-Reparse $agent.FullName)) { continue }
      if (-not ([IO.File]::ReadAllText($agent.FullName)).Contains($set.Stamp)) { continue }
      $agentPath = $agent.FullName
      $restore = $null
      if ($set.Provider -eq 'Claude') {
        # The installer saved a same-named agent of yours first (Claude subagent tiers, INSTALL-AIO.ps1).
        $restore = @(Get-ChildItem -LiteralPath $agentDir -File -Force -Filter ($agent.Name + '.before-uabs-*.bak') -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1)
        if ($restore.Count) { $restore = $restore[0].FullName } else { $restore = $null }
      }
      if ($restore) {
        [void](Register-Change -rcKind 'restore-file' -rcPath $agentPath -rcDetail ($set.Provider + ': replace bundle agent with your earlier copy ' + (Split-Path -Leaf $restore)) -rcBackups @($agentPath) -rcAction {
          [IO.File]::Copy($restore, $agentPath, $true)
        })
      } else {
        [void](Register-Change -rcKind 'remove-file' -rcPath $agentPath -rcDetail ($set.Provider + ': remove bundle agent') -rcBackups @($agentPath) -rcAction { Remove-Item -LiteralPath $agentPath -Force })
      }
    }
  }

  # ------------------------------------------------------ f. skill scope etc.
  Write-UabsStep 'Skill listing scope and Codex defaults'
  $scopeTokens = @()
  $receiptPath = Join-Path $StateRoot 'skill-scope.json'
  $receipt = $null
  if (Test-Path -LiteralPath $receiptPath -PathType Leaf) { try { $receipt = [IO.File]::ReadAllText($receiptPath) | ConvertFrom-Json } catch { $receipt = $null } }
  $codexConfig = Join-Path (Get-ProviderHomePath 'Codex') 'config.toml'
  $codexText = ''
  if (Test-Path -LiteralPath $codexConfig -PathType Leaf) { $codexText = [IO.File]::ReadAllText($codexConfig) }
  # @($null).Count is 1 in PowerShell: count only real values.
  if ($Scope -contains 'Claude' -and $receipt -and $receipt.claude -and $receipt.claude.managed -and @($receipt.claude.managed.PSObject.Properties).Count) { $scopeTokens += 'claude' }
  # The Codex block markers: CODEX_BEGIN / CODEX_END in TOOLS\skill_scope.py.
  $codexManaged = ($receipt -and $receipt.codex -and $null -ne $receipt.codex.managed -and @($receipt.codex.managed).Count)
  if ($Scope -contains 'Codex' -and ($codexManaged -or $codexText.Contains('# UABS-SKILL-SCOPE-BEGIN'))) { $scopeTokens += 'codex' }
  # Grok drops comments when it saves its config, so there the receipt decides; a lost receipt leaves the marker.
  $scopeConfigs = @()
  foreach ($prov in @('Grok', 'Kimi')) {
    if ($Scope -notcontains $prov) { continue }
    $key = $prov.ToLowerInvariant()
    $scopeConfig = Join-Path (Get-ProviderHomePath $prov) 'config.toml'
    $scoped = ($receipt -and $receipt.$key -and $null -ne $receipt.$key.managed -and @($receipt.$key.managed).Count)
    if (-not $scoped -and (Test-Path -LiteralPath $scopeConfig -PathType Leaf)) { $scoped = [IO.File]::ReadAllText($scopeConfig).Contains('# UABS-SKILL-SCOPE-BEGIN') }
    if ($scoped) { $scopeTokens += $key; $scopeConfigs += $scopeConfig }
  }
  $hermesScoped = $false
  if ($Scope -contains 'Hermes' -and $receipt -and $receipt.hermes) {
    foreach ($p in @($receipt.hermes.PSObject.Properties)) { if ($null -ne $p.Value -and @($p.Value).Count) { $hermesScoped = $true } }
  }
  if ($hermesScoped) {
    $hRoot = Get-ProviderHomePath 'Hermes'
    $hExe = @((Join-Path $hRoot 'bin\hermes.exe'), (Join-Path $hRoot 'bin\hermes'), (Join-Path $hRoot 'hermes-agent\venv\Scripts\hermes.exe')) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }
    if (@($hExe).Count) { $scopeTokens += 'hermes' }
    else { Add-Left 'skill-scope' $receiptPath 'Hermes profile skill lists need Hermes to change them' 'With Hermes installed: python TOOLS\skill_scope.py --undo --provider hermes' }
  }
  if ($scopeTokens.Count) {
    $scopeBackups = @($receiptPath, $codexConfig, (Join-Path (Get-ProviderHomePath 'Claude') 'settings.json')) + $scopeConfigs
    [void](Register-Change -rcKind 'run-tool' -rcPath 'TOOLS\skill_scope.py --undo' -rcDetail ('undo skill listing scope for ' + ($scopeTokens -join ', ')) -rcBackups $scopeBackups -rcAction {
      Invoke-PackPython @((Join-Path $PackRoot 'TOOLS\skill_scope.py'), '--undo', '--provider', ($scopeTokens -join ','))
    })
  } else { Write-UabsInfo 'no skill listing scope to undo' }
  # Marked keys of TOOLS\codex_config_defaults.py (MARK, line 44); it undoes its own.
  $defaultsTool = Join-Path $PackRoot 'TOOLS\codex_config_defaults.py'
  if ($Scope -contains 'Codex' -and $codexText.Contains('# uabs-codex-defaults')) {
    if (Test-Path -LiteralPath $defaultsTool -PathType Leaf) {
      [void](Register-Change -rcKind 'run-tool' -rcPath 'TOOLS\codex_config_defaults.py --undo' -rcDetail 'undo Codex config defaults' -rcBackups @($codexConfig, (Join-Path $StateRoot 'codex-config-defaults.json')) -rcAction {
        Invoke-PackPython @($defaultsTool, '--undo')
      })
    } else { Add-Left 'codex-defaults' $codexConfig 'marked Codex defaults present, but this pack has no codex_config_defaults.py to undo them' 'Run --undo from the release that added them.' }
  }
  # Receipts of the opt-in skill pack installer retired in 9.0.0 (pocock-* / addy-*
  # copies). TOOLS\retire_skill_packs.py removes only what a receipt lists, and it
  # needs those receipts, so this runs before -RemoveState deletes the state folder.
  $packReceipts = Join-Path $StateRoot 'recommended-skills'
  if (Test-Path -LiteralPath $packReceipts -PathType Container) {
    $retireTool = Join-Path $PackRoot 'TOOLS\retire_skill_packs.py'
    if (Test-Path -LiteralPath $retireTool -PathType Leaf) {
      [void](Register-Change -rcKind 'run-tool' -rcPath 'TOOLS\retire_skill_packs.py --apply' -rcDetail 'remove skill copies the retired opt-in pack installer recorded' -rcBackups @($packReceipts) -rcAction {
        Invoke-PackPython @($retireTool, '--state-root', $StateRoot, '--apply')
      })
    } else { Add-Left 'skill-packs' $packReceipts 'receipts of the retired opt-in skill packs, but this pack has no retire_skill_packs.py' 'Run python TOOLS\retire_skill_packs.py --apply from release 9.0.0 or later.' }
  }

  # ------------------------------------------------------------------ c. hooks
  Write-UabsStep 'Hook entries'
  if ($Scope -contains 'Claude') { Clear-HookFile -Provider 'Claude' -Path (Join-Path (Get-ProviderHomePath 'Claude') 'settings.json') }
  if ($Scope -contains 'Grok') { Clear-HookFile -Provider 'Grok' -Path (Join-Path (Get-ProviderHomePath 'Grok') 'hooks\ultimate-bundle.json') -BundleFile }
  if ($Scope -contains 'Codex') { Clear-HookFile -Provider 'Codex' -Path (Join-Path (Get-ProviderHomePath 'Codex') 'hooks.json') -CodexLegacy }
  # Inert drops of older releases ($deadDrops / Remove-DeadDrops, TOOLS\Install-Completeness-Gate.ps1).
  foreach ($prov in @('Codex', 'Kimi', 'Hermes')) {
    if ($Scope -contains $prov) { Clear-HookFile -Provider $prov -Path (Join-Path (Get-ProviderHomePath $prov) 'hooks\ultimate-bundle.json') -BundleFile }
  }
  if ($Scope -contains 'Kimi') {
    # `[[hooks]]` blocks (Kimi branch of TOOLS\Install-Completeness-Gate.ps1); the tool that writes them removes them.
    $kimiConfig = Join-Path (Get-ProviderHomePath 'Kimi') 'config.toml'
    $kimiTool = Join-Path $PackRoot 'TOOLS\hooks\kimi_wire.py'
    if (Test-Path -LiteralPath $kimiConfig -PathType Leaf) {
      $kimiText = [IO.File]::ReadAllText($kimiConfig).Replace('\\', '\').Replace('/', '\')
      $kimiRoots = @($HookRoots | Where-Object { $kimiText.IndexOf($_ + '\', [StringComparison]::OrdinalIgnoreCase) -ge 0 })
      if ($kimiRoots.Count -and (Test-Path -LiteralPath $kimiTool -PathType Leaf)) {
        [void](Register-Change -rcKind 'edit-file' -rcPath $kimiConfig -rcDetail 'Kimi: remove the bundle hook blocks' -rcBackups @($kimiConfig) -rcAction {
          Invoke-PackPython (@($kimiTool, '--config', $kimiConfig, '--hooks', $kimiRoots[0], '--remove') + @($kimiRoots | ForEach-Object { '--root'; $_ }))
        })
      } elseif ($kimiRoots.Count) { Add-Left 'hooks' $kimiConfig 'bundle hook blocks present, but this pack has no kimi_wire.py to remove them' 'Delete the [[hooks]] blocks whose command starts a bundle hook script.' }
    }
  }
  if ($Scope -contains 'Antigravity') {
    $agHooks = Join-Path (Get-ProviderHomePath 'Antigravity') 'hooks.json'
    if ((Test-Path -LiteralPath $agHooks -PathType Leaf) -and -not (Test-Reparse $agHooks)) {
      try {
        $agJson = Read-JsonFile $agHooks
        $agDoc = $agJson.Doc
        # Bundle-named keys (Antigravity branch and -Uninstall of TOOLS\Install-Completeness-Gate.ps1).
        $agKeys = @('uabs-pre-tool', 'uabs-stop', 'uabs-post-tool', 'uabs-eol-guard' | Where-Object { $agDoc -is [System.Collections.IDictionary] -and $agDoc.ContainsKey($_) })
        if ($agKeys.Count) {
          [void](Register-Change -rcKind 'edit-file' -rcPath $agHooks -rcDetail ('Antigravity: remove bundle hook entries ' + ($agKeys -join ', ')) -rcBackups @($agHooks) -rcAction {
            foreach ($k in $agKeys) { [void]$agDoc.Remove($k) }
            Write-JsonFile -Path $agHooks -Doc $agDoc -Original $agJson
          })
        }
      } catch { Add-Left 'hooks' $agHooks ('not valid JSON; not edited: ' + $_.Exception.Message) }
    }
  }
  $hermesStillWired = $false
  if ($Scope -contains 'Hermes') {
    $hHome = Get-ProviderHomePath 'Hermes'
    # The two start hooks in Hermes' own Python environment (TOOLS\Install-Provider-Starter-Settings.ps1).
    foreach ($pattern in @('installs\*\environments\*\venv\Lib\site-packages', 'hermes-agent\venv\Lib\site-packages')) {
      foreach ($shim in @(Get-ChildItem -Path (Join-Path $hHome ($pattern + '\uabs_hermes_*')) -File -ErrorAction SilentlyContinue)) {
        $shimPath = $shim.FullName
        if ($shim.Name -notmatch '^uabs_hermes_(openrouter_(catalog|hook)|mcp_shim)\.(py|pth|json)$') { continue }
        [void](Register-Change -rcKind 'remove-file' -rcPath $shimPath -rcDetail 'Hermes: remove bundle start hook' -rcBackups @($shimPath) -rcAction { Remove-Item -LiteralPath $shimPath -Force })
      }
    }
    $yamls = @((Join-Path $hHome 'config.yaml')) + @(Get-HermesProfileDirs | ForEach-Object { Join-Path $_.FullName 'config.yaml' })
    foreach ($y in $yamls) {
      if (-not (Test-Path -LiteralPath $y -PathType Leaf)) { continue }
      $yText = [IO.File]::ReadAllText($y)
      foreach ($root in $HookRoots) {
        if ($yText.Replace('/', '\').IndexOf($root + '\', [StringComparison]::OrdinalIgnoreCase) -ge 0) {
          $hermesStillWired = $true
          Add-Left 'hooks' $y 'Hermes hooks live in its YAML config, which Hermes itself must rewrite' 'With Hermes installed: powershell -File TOOLS\Install-Completeness-Gate.ps1 -Uninstall -Providers Hermes'
          break
        }
      }
    }
  }

  # -------------------------------------------------------------------- d. MCP
  Write-UabsStep 'Always-on MCP entries'
  $targets = Get-UabsMcpTargets
  $seenMcp = @{}
  $mcpList = @()
  if ($Scope -contains 'Claude') {
    $mcpList += @{ P = 'Claude'; Path = $targets['Claude'].Path; Style = 'json' }
    $desktop = $null
    try { $desktop = Get-ClaudeDesktopConfigPath } catch { $desktop = $null }
    if ($desktop) { $mcpList += @{ P = 'Claude Desktop'; Path = $desktop; Style = 'json' } }
  }
  if ($Scope -contains 'Kimi') { $mcpList += @{ P = 'Kimi'; Path = $targets['Kimi'].Path; Style = 'json' } }
  if ($Scope -contains 'Antigravity') {
    $mcpList += @{ P = 'Antigravity'; Path = $targets['Antigravity'].Path; Style = 'json' }
    $mcpList += @{ P = 'Antigravity'; Path = (Join-Path (Get-ProviderHomePath 'Antigravity') 'mcp_config.json'); Style = 'json' }
  }
  foreach ($prov in @('Grok', 'Codex')) {
    if ($Scope -notcontains $prov) { continue }
    # Add-Reasoning-MCPs writes the home-relative file; INSTALL-AIO.ps1
    # writes the provider home's (extras branch). Both are checked.
    $mcpList += @{ P = $prov; Path = $targets[$prov].Path; Style = 'toml' }
    $mcpList += @{ P = $prov; Path = (Join-Path (Get-ProviderHomePath $prov) 'config.toml'); Style = 'toml' }
  }
  foreach ($t in $mcpList) {
    if (-not $t.Path) { continue }
    $key = [IO.Path]::GetFullPath($t.Path).ToLowerInvariant()
    if ($seenMcp.ContainsKey($key)) { continue }
    $seenMcp[$key] = $true
    if ($t.Style -eq 'json') { Clear-McpJson -Provider $t.P -Path $t.Path } else { Clear-McpToml -Provider $t.P -Path $t.Path }
  }
  if ($Scope -contains 'Hermes') {
    $hCfg = Join-Path (Get-ProviderHomePath 'Hermes') 'config.yaml'
    if ((Test-Path -LiteralPath $hCfg -PathType Leaf) -and ([IO.File]::ReadAllText($hCfg) -match '@upstash/context7-mcp|uabs-toolbox|github-mcp-server\.exe|headroom[^\r\n]*mcp')) {
      Add-Left 'mcp' $hCfg 'Hermes MCP servers live in its YAML config, which Hermes itself must rewrite' 'With Hermes installed: hermes mcp remove context7 (and github, headroom, toolbox)'
    }
  }

  # -------------------------------------------- g/h. shell and user environment
  if (-not $AllProviders) {
    Write-UabsInfo 'user PATH, variables, bash profile and the state folder are shared: handled only when every provider is in scope'
  } else {
    Write-UabsStep 'Bash tool path'
    # Update-UabsProfileFile in TOOLS\Set-BashToolPath.ps1: LF block plus one trailing LF.
    $bashRx = '(?s)' + [regex]::Escape('# >>> uabs tool path >>>') + '.*?' + [regex]::Escape('# <<< uabs tool path <<<') + '(?:\r?\n)?'
    foreach ($rcName in @('.bashrc', '.profile')) {
      $rcPath = Join-Path $env:USERPROFILE $rcName
      if (-not (Test-Path -LiteralPath $rcPath -PathType Leaf) -or (Test-Reparse $rcPath)) { continue }
      $rcFile = Read-TextFile $rcPath
      if (-not [regex]::IsMatch($rcFile.Text, $bashRx)) { continue }
      $rcNew = [regex]::Replace($rcFile.Text, $bashRx, '')
      # A file that existed was backed up before the first write
      # (Update-UabsProfileFile); no backup means the bundle created it.
      $hadOne = @(Get-ChildItem -LiteralPath (Join-Path $StateRoot 'backups\bash-profile') -Filter ($rcName + '-*') -File -ErrorAction SilentlyContinue).Count
      if (-not $rcNew.Trim() -and -not $hadOne) {
        [void](Register-Change -rcKind 'remove-file' -rcPath $rcPath -rcDetail 'remove bash tool-path block; file deleted, the bundle created it' -rcBackups @($rcPath) -rcAction { Remove-Item -LiteralPath $rcPath -Force })
      } else {
        [void](Register-Change -rcKind 'edit-file' -rcPath $rcPath -rcDetail 'remove bash tool-path block' -rcBackups @($rcPath) -rcAction {
          [IO.File]::WriteAllText($rcPath, $rcNew, (New-Object Text.UTF8Encoding $rcFile.Bom))
        })
      }
    }

    Write-UabsStep 'User environment'
    if ($Sandbox -and -not $EnvStore) {
      Add-Left 'user-environment' 'HKCU\Environment' 'machine state is off for this run' 'Run without -NoMachineState to handle the user PATH and variables.'
    } else {
      $envLabel = if ($EnvStore) { 'env-store:' } else { 'HKCU\Environment\' }
      # PATH: folders inside the bundle state folder (bin shims added by INSTALL-AIO.ps1).
      $userPath = Get-MachineUserEnv 'Path'
      if ($userPath) {
        $keepParts = @(); $dropParts = @()
        foreach ($part in ($userPath -split ';')) {
          $exp = [Environment]::ExpandEnvironmentVariables($part.Trim())
          if ($part.Trim() -and (Test-Within $exp $StateRoot)) {
            if (Test-Within $exp (Join-Path $StateRoot 'toolchains')) {
              Add-Left 'user-path' $part 'compiler toolchain folder; toolchains are never removed' 'Remove it from PATH by hand if you delete the toolchain.'
              $keepParts += $part
            } else { $dropParts += $part }
          } else { $keepParts += $part }
        }
        if ($dropParts.Count) {
          $newPath = $keepParts -join ';'
          [void](Register-Change -rcKind 'user-path' -rcPath ($envLabel + 'Path') -rcDetail ('remove bundle folder(s) from the user PATH: ' + ($dropParts -join '; ')) -rcAction {
            Save-EnvBackup 'Path' $userPath
            Set-MachineUserEnv 'Path' $newPath
          })
        }
        # Folders the installer added outside its own state (recorded in
        # backups\user-path-*.json by Ensure-UabsUserPathDirs, TOOLS\UABS-Common.ps1).
        foreach ($rec in @(Get-ChildItem -LiteralPath (Join-Path $StateRoot 'backups') -Filter 'user-path-*.json' -File -ErrorAction SilentlyContinue)) {
          try { $recDoc = [IO.File]::ReadAllText($rec.FullName) | ConvertFrom-Json } catch { continue }
          foreach ($added in @($recDoc.added_directories)) {
            if (-not $added -or (Test-Within ([string]$added) $StateRoot)) { continue }
            $onPath = @($keepParts | Where-Object { Test-SamePath $_ ([string]$added) }).Count
            if ($onPath) { Add-Left 'user-path' ([string]$added) 'added to the user PATH by the installer, but other tools use it too' 'Remove it from PATH by hand if nothing else needs it.' }
          }
        }
      }
      $envChanges = New-Object System.Collections.Generic.List[object]
      # BASH_ENV: exactly the bundle snippet ($snippetFile, TOOLS\Set-BashToolPath.ps1).
      $snippet = Join-Path $StateRoot 'bash-tool-path.sh'
      $bashEnv = Get-MachineUserEnv 'BASH_ENV'
      if ($bashEnv -and (Test-SamePath $bashEnv $snippet)) { $envChanges.Add(@{ Name = 'BASH_ENV'; Old = $bashEnv; Why = 'points at the bundle bash snippet' }) }
      # Component commands: value equal to the exe recorded in install-state.json
      # ($cliEnv and CODEBASE_MEMORY_MCP in INSTALL-AIO.ps1).
      $cliEnv = @{ 'headroom' = 'HEADROOM_CMD'; 'codebase-memory' = 'CODEBASE_MEMORY_MCP' }
      foreach ($comp in @($Catalog.components)) { if ($comp.cli_env) { $cliEnv[[string]$comp.id] = [string]$comp.cli_env } }
      if ($InstallState -and $InstallState.components) {
        foreach ($prop in @($InstallState.components.PSObject.Properties)) {
          $envName = $cliEnv[$prop.Name]
          $exe = [string]$prop.Value.exe
          if (-not $envName -or -not $exe) { continue }
          $cur = Get-MachineUserEnv $envName
          if (-not $cur) { continue }
          if (Test-SamePath $cur $exe) { $envChanges.Add(@{ Name = $envName; Old = $cur; Why = 'equals the command recorded at install' }) }
          else { Add-Left 'user-variable' ($envLabel + $envName) 'value differs from what the installer recorded; yours' }
        }
      }
      # Shared Python (TOOLS\Set-SharedPython.ps1): owned only where the
      # first backup shows the variable unset before the bundle touched it.
      $spFirst = @(Get-ChildItem -LiteralPath (Join-Path $StateRoot 'backups\shared-python') -Filter '*.json' -File -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -First 1)
      $spNames = @('UABS_PYTHON', 'UV_PYTHON', 'UV_PYTHON_DOWNLOADS', 'PYTHONUTF8', 'PYTHON_MANAGER_AUTOMATIC_INSTALL')
      $spFixed = @{ 'UV_PYTHON_DOWNLOADS' = 'never'; 'PYTHONUTF8' = '1'; 'PYTHON_MANAGER_AUTOMATIC_INSTALL' = 'false' }
      $spOld = $null
      if ($spFirst.Count) { try { $spOld = [IO.File]::ReadAllText($spFirst[0].FullName) | ConvertFrom-Json } catch { $spOld = $null } }
      $uabsPy = Get-MachineUserEnv 'UABS_PYTHON'
      $uvPy = Get-MachineUserEnv 'UV_PYTHON'
      foreach ($n in $spNames) {
        $cur = Get-MachineUserEnv $n
        if (-not $cur) { continue }
        $wasUnset = $spOld -and -not [string]$spOld.$n
        $matchesWrite = $false
        if ($spFixed.ContainsKey($n)) { $matchesWrite = ($cur -ceq $spFixed[$n]) }
        else { $matchesWrite = ($uabsPy -and $uvPy -and (Test-SamePath $uabsPy $uvPy)) }
        if ($wasUnset -and $matchesWrite) { $envChanges.Add(@{ Name = $n; Old = $cur; Why = 'set by the shared-Python step, unset before it' }) }
        else { Add-Left 'user-variable' ($envLabel + $n) 'set before the bundle, changed since, or no record of the bundle setting it' 'Python itself stays installed.' }
      }
      # Recorded nowhere: kept unless the value lives in the bundle state folder.
      foreach ($n in @('GODOT_PATH', 'BLENDER_EXE', 'WOLVENKIT_CLI', 'ROBLOX_FORGE_ROOT', 'SAINTSROW_FORGE_ROOT', 'SKYRIM_FORGE_ROOT', 'HOUSECARL_ROOT', 'HOUSECARL_MCP')) {
        $cur = Get-MachineUserEnv $n
        if (-not $cur) { continue }
        if (Test-Within ([Environment]::ExpandEnvironmentVariables($cur)) $StateRoot) { $envChanges.Add(@{ Name = $n; Old = $cur; Why = 'points inside the bundle state folder' }) }
        else { Add-Left 'user-variable' ($envLabel + $n) 'an app or companion location the bundle keeps no record of setting' 'Remove it by hand if you no longer use that app.' }
      }
      foreach ($change in $envChanges) {
        $envName = $change.Name
        $oldValue = $change.Old
        [void](Register-Change -rcKind 'user-variable' -rcPath ($envLabel + $envName) -rcDetail ('remove user variable (' + $change.Why + ')') -rcAction {
          Save-EnvBackup $envName $oldValue
          Set-MachineUserEnv $envName $null
        })
      }
    }
  }

  # ------------------------------------------------ installer backup files
  Write-UabsStep 'Installer backup copies in the provider homes'
  # Names the installer and its tools give their backups (.before-<label>-<stamp>.bak
  # and .bak-<label>-<stamp>), next to files it edits. Moved, not deleted.
  $bakRx = '^(?<base>.+?)\.(?:before-(?:pack|agent-team|codex-agent-team|profile|soul|retired|uabs|skill-scope|starter|compat|dedupe|powershell|headroom-repair|codebase-memory-fix|mcprepair|codex-defaults|sync)-(?=[^.]*\d)[0-9A-Za-z_-]+\.bak|before-uabs-attribution\.bak|bak-(?:mcp|gate|retired|uabs|plugin|plugin-dedupe|retired-features|agent-route|ponytail_auto|task_router_hook|agent_route_hook|ponytail)-(?=[^.]*\d)[0-9A-Za-z_-]+)$'
  $bakBases = @('CLAUDE.md', 'AGENTS.md', 'SOUL.md', 'settings.json', 'config.toml', 'hooks.json', 'mcp.json', 'mcp_config.json', '.claude.json', 'claude_desktop_config.json', 'ultimate-bundle.json', 'preamble-tail.md')
  $bakDirs = @()
  foreach ($prov in $Scope) {
    $ph = Get-ProviderHomePath $prov
    $bakDirs += @{ Dir = $ph; AnyBase = $false }, @{ Dir = (Join-Path $ph 'hooks'); AnyBase = $false }, @{ Dir = (Join-Path $ph 'agents'); AnyBase = $true }
    if ($prov -eq 'Hermes') { foreach ($pf in (Get-HermesProfileDirs)) { $bakDirs += @{ Dir = $pf.FullName; AnyBase = $false } } }
    if ($prov -eq 'Antigravity') { $bakDirs += @{ Dir = (Join-Path $ph 'skills\uabs-contract-tail\references'); AnyBase = $false } }
    if ($prov -eq 'Claude') {
      $bakDirs += @{ Dir = $env:USERPROFILE; AnyBase = $false }
      try { $dcfg = Get-ClaudeDesktopConfigPath; if ($dcfg) { $bakDirs += @{ Dir = (Split-Path -Parent $dcfg); AnyBase = $false } } } catch { }
    }
    if ($targets[$prov]) { $bakDirs += @{ Dir = (Split-Path -Parent $targets[$prov].Path); AnyBase = $false } }
  }
  $seenDirs = @{}
  foreach ($bd in $bakDirs) {
    $dirKey = [IO.Path]::GetFullPath($bd.Dir).ToLowerInvariant()
    if ($seenDirs.ContainsKey($dirKey)) { continue }
    $seenDirs[$dirKey] = $true
    if (-not (Test-Path -LiteralPath $bd.Dir -PathType Container)) { continue }
    $hits = @()
    foreach ($f in @(Get-ChildItem -LiteralPath $bd.Dir -File -Force -ErrorAction SilentlyContinue)) {
      $m = [regex]::Match($f.Name, $bakRx)
      if (-not $m.Success) { continue }
      if (-not $bd.AnyBase -and $bakBases -notcontains $m.Groups['base'].Value) { continue }
      if (Test-Reparse $f.FullName) { continue }
      $hits += $f.FullName
    }
    if (-not $hits.Count) { continue }
    $bakFiles = $hits
    [void](Register-Change -rcKind 'move-backups' -rcPath $bd.Dir -rcDetail ('move ' + $hits.Count + ' installer backup file(s) into the uninstall backup') -rcBackups $hits -rcAction {
      foreach ($f in $bakFiles) { Remove-Item -LiteralPath $f -Force }
    })
  }

  # The installer's step memo (Get-UabsStepMemoPath, TOOLS\UABS-Common.ps1)
  # describes outputs this run removed: it goes too, so the next install
  # re-runs every step instead of trusting a stale record.
  $memo = Join-Path $StateRoot 'step-memo.json'
  if (-not $RemoveState -and $Actions.Count -and (Test-Path -LiteralPath $memo -PathType Leaf)) {
    [void](Register-Change -rcKind 'remove-file' -rcPath $memo -rcDetail 'retire the installer step memo (it describes what was just removed)' -rcBackups @($memo) -rcAction { Remove-Item -LiteralPath $memo -Force })
  }

  # ------------------------------------------------------------- i. state root
  if ($AllProviders) {
    Write-UabsStep 'Bundle state folder'
    if (Test-Path -LiteralPath $LegacyStateRoot -PathType Container) {
      Add-Left 'state' $LegacyStateRoot 'state folder of an older release (Skyrim-AI-V5)' 'Delete it by hand once nothing uses it.'
    }
    if (-not $RemoveState) {
      if (Test-Path -LiteralPath $StateRoot -PathType Container) { Add-Left 'state' $StateRoot 'kept by default (ledgers, logs, backups)' 'Run with -Apply -RemoveState to clear it.' }
    } elseif (Test-Path -LiteralPath $StateRoot -PathType Container) {
      # A server built into this folder (TOOLS\pinned_mcp.py) goes with it, so the project entries
      # that start it go first, while the record of them is still here.
      $builtServers = Join-Path $StateRoot 'mcp-servers'
      if (Test-Path -LiteralPath $builtServers -PathType Container) {
        $record = $null
        try { $record = ([IO.File]::ReadAllText((Join-Path $StateRoot 'mcp-profiles.json')) | ConvertFrom-Json).profiles } catch { }
        $defined = ([IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\PROFILES.json')) | ConvertFrom-Json).profiles
        $builtProfiles = @($defined | Where-Object {
          @($_.servers | Where-Object { ($_.args -join ' ') -like '*\Ultimate-AI-Starter-Bundle\mcp-servers\*' }).Count -and
          $record -and @($record.PSObject.Properties.Name) -contains $_.id
        } | ForEach-Object { [string]$_.id })
        if ($builtProfiles.Count) {
          $builtConfigs = @(foreach ($id in $builtProfiles) {
            $known = $record.$id.projects
            foreach ($project in @(if ($known) { $known.PSObject.Properties.Name })) {
              foreach ($prov in 'Claude', 'Grok', 'Codex', 'Kimi', 'Antigravity') { (Get-UabsProviderProjectTarget -Provider $prov -ProjectPath $project).Path }
            }
          }) + @((Get-UabsMcpTargets).Values | ForEach-Object { $_.Path }) | Select-Object -Unique
          [void](Register-Change -rcKind 'run-tool' -rcPath ('TOOLS\Set-McpProfile.ps1 -Disable ' + ($builtProfiles -join ',')) -rcDetail 'remove the project entries of MCP servers built into the state folder' -rcBackups $builtConfigs -rcAction {
            & (Join-Path $PackRoot 'TOOLS\Set-McpProfile.ps1') -Disable $builtProfiles -PackRoot $PackRoot 6>&1 | Out-Null
          })
        }
        $hRoot = Get-ProviderHomePath 'Hermes'
        foreach ($y in @((Join-Path $hRoot 'config.yaml')) + @(Get-HermesProfileDirs | ForEach-Object { Join-Path $_.FullName 'config.yaml' })) {
          if ((Test-Path -LiteralPath $y -PathType Leaf) -and ([IO.File]::ReadAllText($y) -replace '[\\/]+', '/').Contains('/Ultimate-AI-Starter-Bundle/mcp-servers/')) {
            Add-Left 'mcp' $y 'Hermes starts an MCP server from the state folder, and only Hermes itself may rewrite its YAML config' 'With Hermes installed: hermes -p <profile> mcp remove godot'
          }
        }
      }
      # Kept even with -RemoveState: compilers, plugin sources the apps load,
      # companion folders and the companion registry.
      $alwaysKeep = @('toolchains', 'plugins-src', 'hermes-plugin-src', 'codex-plugin-src', 'codex-marketplace', 'forge-src', 'spookys-automod-toolkit', 'BUNDLED-TOOLS')
      if ($hermesStillWired) { $alwaysKeep += 'hooks' }
      $backupClass = @('backups', 'logs', 'parked', 'parked-mcp.json', 'graph-store-backups')
      foreach ($item in @(Get-ChildItem -LiteralPath $StateRoot -Force -ErrorAction SilentlyContinue)) {
        $itemPath = $item.FullName
        $itemName = $item.Name
        if ($alwaysKeep -contains $itemName) {
          $hint = 'Delete it by hand if you no longer need it.'
          if ($itemName -eq 'hooks') { $hint = 'Hermes still runs these hooks; unwire Hermes first (see above), then run again.' }
          Add-Left 'state' $itemPath 'toolchain, plugin source or companion data; never removed' $hint
          continue
        }
        if ($backupClass -contains $itemName -or $itemName -match '\.bak') {
          if (-not $Purge) { continue }
          if ($itemName -eq 'backups') {
            foreach ($old in @(Get-ChildItem -LiteralPath $itemPath -Force -ErrorAction SilentlyContinue)) {
              if ($script:BackupRoot -and (Test-SamePath $old.FullName $script:BackupRoot)) { continue }
              if ($old.Name -like ('uninstall-' + $Stamp + '*')) { continue }
              $oldPath = $old.FullName
              [void](Register-Change -rcKind 'purge' -rcPath $oldPath -rcDetail 'delete older backup (-Purge)' -rcAction { Remove-Item -LiteralPath $oldPath -Recurse -Force })
            }
            continue
          }
          [void](Register-Change -rcKind 'purge' -rcPath $itemPath -rcDetail 'delete (-Purge)' -rcAction { Remove-Item -LiteralPath $itemPath -Recurse -Force })
          continue
        }
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { Add-Left 'state' $itemPath 'linked item; never touched'; continue }
        [void](Register-Change -rcKind 'move-state' -rcPath $itemPath -rcDetail 'move bundle state into the uninstall backup' -rcAction {
          $stateDest = Join-Path (Get-UninstallBackupRoot) 'state'
          New-Item -ItemType Directory -Force -Path $stateDest | Out-Null
          Move-Item -LiteralPath $itemPath -Destination (Join-Path $stateDest $itemName) -Force
          $script:Manifest.Add([ordered]@{ original = $itemPath; backup = (Join-Path $stateDest $itemName) })
          Save-Manifest
        })
      }
    }
  }

  # ------------------------------------------------------------- left in place
  Write-UabsStep 'Not removed by design'
  Add-Left 'apps' 'AI apps (Claude, Codex, Grok, Grok Bot, Kimi, Hermes, Antigravity)' 'never removed' 'Uninstall them from Windows Settings > Apps.'
  Add-Left 'runtimes' 'Node.js, Python, Git, compilers' 'never removed' 'Uninstall them from Windows Settings > Apps or winget.'
  if ($InstallState -and $InstallState.components) {
    foreach ($prop in @($InstallState.components.PSObject.Properties)) {
      if ($prop.Name -in 'github-mcp-server', 'last30days') { continue }   # lives in the state folder
      $c = $prop.Value
      # Only records of something installed: an exe, a root, a package spec or a pointer.
      if (-not ($c.exe -or $c.root -or $c.spec -or $c.pointer)) { continue }
      Add-Left 'companion' $prop.Name ('installed tool or companion (' + [string]$c.status + '); never removed') 'Remove it with its own uninstaller or package manager (uv tool uninstall, npm uninstall -g, pip uninstall).'
    }
  }
  if ($InstallState -and $InstallState.native_plugins) {
    Add-Left 'native-plugins' ('superpowers and ponytail plugins: ' + (@($InstallState.native_plugins) -join ', ')) 'registered through each app''s own plugin system' 'Remove them in each app''s plugin manager.'
  }
  Add-Left 'settings' 'starter settings, Claude attribution off, claudeMdExcludes entries for other apps'' AGENTS.md files' 'merged into keys you may since rely on; the installer keeps no record that tells them apart' 'Edit settings.json / config.toml by hand; settings.json.before-uabs-attribution.bak (now in the uninstall backup) holds the earlier attribution value.'
  $profileRoot = Join-Path $env:USERPROFILE '.uabs\profile'
  if (Test-Path -LiteralPath $profileRoot) { Add-Left 'profile' $profileRoot 'your private profile; never removed' 'Delete it by hand if you want it gone.' }
  Add-Left 'projects' 'project folders' 'never touched' ''
} finally {
  if ($mutex) { try { $mutex.ReleaseMutex() } catch { }; $mutex.Dispose() }
  Send-EnvironmentChange
}

# ------------------------------------------------------------------ report ---
$done = @($Actions | Where-Object { $_.status -eq 'done' }).Count
$failed = @($Actions | Where-Object { $_.status -eq 'failed' }).Count
$planned = @($Actions | Where-Object { $_.status -eq 'planned' }).Count
$report = [ordered]@{
  schema = 1
  tool = 'UNINSTALL.ps1'
  mode = $(if ($Apply) { 'apply' } else { 'dry-run' })
  created_utc = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
  pack_root = $PackRoot
  state_root = $StateRoot
  providers = $Scope
  machine_state = $(if ($EnvStore) { 'env-store' } elseif ($Sandbox) { 'off' } else { 'registry' })
  remove_state = [bool]$RemoveState
  purge = [bool]$Purge
  backup_dir = $script:BackupRoot
  summary = [ordered]@{ actions = $Actions.Count; done = $done; failed = $failed; planned = $planned; left_in_place = $Left.Count }
  actions = $Actions
  left_in_place = $Left
}
if (-not $ReportPath) {
  if ($Purge -and $Apply) { $ReportPath = Join-Path (Get-UninstallBackupRoot) 'uninstall-report.json' }
  else { $ReportPath = Join-Path $StateRoot ('logs\uninstall-' + $Stamp + $(if ($Apply) { '' } else { '-dryrun' }) + '.json') }
}
try {
  $reportDir = Split-Path -Parent $ReportPath
  if ($reportDir) { New-Item -ItemType Directory -Force -Path $reportDir | Out-Null }
  [IO.File]::WriteAllText($ReportPath, (ConvertTo-UabsJsonText $report) + "`n", (New-Object Text.UTF8Encoding $false))
} catch {
  Write-UabsBad ('report not written: ' + $_.Exception.Message)
  $failed++
}

Write-UabsStep 'Summary'
if ($Apply) { Write-UabsOk ('{0} change(s) made, {1} failed, {2} item(s) left in place' -f $done, $failed, $Left.Count) }
else { Write-UabsOk ('{0} change(s) would be made, {1} item(s) left in place. Run with -Apply to perform them.' -f $planned, $Left.Count) }
if ($script:BackupRoot) { Write-UabsOk ('backup: ' + $script:BackupRoot) }
Write-UabsOk ('report: ' + $ReportPath)
if ($failed) {
  Write-UabsBad 'Some changes failed (listed above and in the report). Close the AI apps and run the uninstaller again.'
  exit 1
}
if ($Apply -and $done) { Write-UabsOk 'Close and reopen your AI apps once.' }
exit 0
