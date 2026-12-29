<# Exercise fallback retirement, MoA preset and delegation routing planning in memory; never read or write live profiles. #>
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$path = Join-Path $PackRoot 'TOOLS\Migrate-HermesProfiles.ps1'
$errors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile($path, [ref]$null, [ref]$errors)
if ($errors.Count) { throw 'Hermes profile migrator does not parse.' }
# Load real planning code without executing the migrator's live-profile entry point.
foreach ($name in @('ConvertTo-UabsPlain', 'Copy-UabsValue', 'Get-UabsFallbackSignature', 'Get-MoaModelId',
    'Get-MoaMigrationPlan', 'Get-DelegationMigrationPlan', 'Ensure-UabsProfilePrefs', 'Add-UabsPlan', 'Add-UabsLedger',
    'Test-UabsValueEqual', 'Test-UabsServerFamily', 'Test-UabsUserServer', 'Ensure-UabsServer', 'Get-UabsCoreSpec', 'Test-UabsServerWired', 'Select-UabsTaskServers', 'Remove-UabsServer', 'Get-UabsUnityServerArgs', 'Split-UabsLivePlan')) {
  $definition = $ast.Find({ param($node)
    $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name
  }, $true)
  if (-not $definition) { throw "Missing migrator function: $name" }
  . ([scriptblock]::Create($definition.Extent.Text))
}
$script:UserServers = @{}
# The ownership rule is the shared one of TOOLS\UABS-Common.ps1.
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
foreach ($variable in @('$script:UabsSupersededChains', '$script:UabsRetiredMoaAggregators',
    '$script:UabsInheritedMoaReferences', '$script:UabsMoaReferenceModels',
    '$script:UabsMoaPresetName')) {
  $assignment = $ast.Find({ param($node)
    $node -is [Management.Automation.Language.AssignmentStatementAst] -and
    $node.Left.Extent.Text -eq $variable
  }, $true)
  if (-not $assignment) { throw "Missing migrator constant: $variable" }
  . ([scriptblock]::Create($assignment.Extent.Text))
}
$script:UabsModelAliases = @{}
$script:UabsRetiredModels = @()
$script:UabsDiscouragedPlugins = @()
$script:UabsSharedPlugins = @()
$script:Ledger = @{ kept = (New-Object 'System.Collections.Generic.List[string]'); untouched = (New-Object 'System.Collections.Generic.List[string]'); removed = (New-Object 'System.Collections.Generic.List[string]'); migrated = (New-Object 'System.Collections.Generic.List[string]'); newly_created = (New-Object 'System.Collections.Generic.List[string]') }
$script:Plan = New-Object 'System.Collections.Generic.List[object]'
$script:Failures = New-Object 'System.Collections.Generic.List[string]'
$script:Checked = 0
function Get-UabsProfilePrefs { param($Profile) return $script:Fixture }
function Assert-FallbackOwnership($Chain, [bool]$Retire, [string]$Name) {
  $script:Fixture = @{ fallback = $Chain; aliases = @{}; plugins = @(); vision_chain = @(); compression = @{}; model = @{}; delegation = @{}; moa = @{}; moa_vendor_default = $false }
  $before = ConvertTo-Json -InputObject $Chain -Depth 20 -Compress
  $script:Plan.Clear()
  $script:Prefs = @{}
  Ensure-UabsProfilePrefs 'fixture'
  $writes = @($script:Plan | Where-Object { $_.Key -eq 'fallback_providers' })
  $planned = $script:Prefs.ContainsKey('fixture') -and $script:Prefs['fixture'].ContainsKey('fallback_providers')
  if (($writes.Count -ne [int]$Retire) -or ($planned -ne $Retire)) {
    $script:Failures.Add("$Name : expected retire=$Retire, planned $($writes.Count) fallback write(s)")
  } elseif ($Retire -and (@($writes[0].Value).Count -ne 0 -or @($script:Prefs['fixture']['fallback_providers']).Count -ne 0)) {
    $script:Failures.Add("$Name : retirement did not plan an empty chain")
  }
  if ($before -cne (ConvertTo-Json -InputObject $script:Fixture.fallback -Depth 20 -Compress)) {
    $script:Failures.Add("$Name : planning mutated the original chain")
  }
  $script:Checked++
}
# Literal historical model sequences, independent of the production allowlist.
foreach ($models in @(
    'dots-studio/dots-3-note-preview:free|openrouter/free',
    'dots-studio/dots-3-note-preview:free',
    'openrouter/free',
    'poolside/laguna-s-2.1:free|thinkingmachines/inkling:free|thinkingmachines/inkling-small:free|poolside/laguna-xs-2.1:free')) {
  $legacy = @($models.Split('|') | ForEach-Object { @{ provider = 'openrouter'; model = $_ } })
  Assert-FallbackOwnership $legacy $true "exact default $models"
  $custom = Copy-UabsValue $legacy
  $custom[0]['provider'] = 'custom-provider'
  Assert-FallbackOwnership $custom $false "different provider $models"
  $custom = Copy-UabsValue $legacy
  $custom[0]['base_url'] = 'https://custom.invalid/v1'
  Assert-FallbackOwnership $custom $false "extra option $models"
  $custom = Copy-UabsValue $legacy
  $custom[0]['count'] = 2
  Assert-FallbackOwnership $custom $false "count-named option $models"
  $custom = Copy-UabsValue $legacy
  $custom[0].Remove('provider')
  Assert-FallbackOwnership $custom $false "missing provider $models"
  Assert-FallbackOwnership @($models.Split('|')) $false "string entries $models"
  Assert-FallbackOwnership @($legacy + @($null)) $false "extra null entry $models"
}
Assert-FallbackOwnership @() $false 'empty chain'
Assert-FallbackOwnership @(@{ provider = 'openrouter'; model = 'dots-studio/dots-3-note-preview:free|openrouter/free' }) $false 'model delimiter collision'
Assert-FallbackOwnership @(@{ provider = 'openrouter'; model = 'OPENROUTER/FREE' }) $false 'different model case'
Assert-FallbackOwnership @(@{ provider = 'openrouter'; model = 'my/custom-model' }) $false 'custom model'
# ---- Godot: the npm entry moves to the local build, a user's own entry stays ----
function Assert-That([bool]$Ok, [string]$Name) { $script:Checked++; if (-not $Ok) { $script:Failures.Add($Name) } }
$built = 'C:\Users\x\AppData\Local\Ultimate-AI-Starter-Bundle\mcp-servers\godot-mcp\' + ('0123' * 10) + '\build\index.js'
$items = @(@{ Id = 'godot'; Family = 'godot'; Spec = @{ command = 'node'; args = @($built); enabled = $true; env = @{ GODOT_PATH = 'C:\new.exe' } } })
foreach ($old in @(@{ command = 'npx'; args = @('-y', '@coding-solo/godot-mcp@0.1.1') }, @{ command = 'node'; args = @($built.Replace('0123', 'abcd')) })) {
  $map = @{ godot = ($old + @{ enabled = $false; env = @{ GODOT_PATH = 'C:\old.exe'; MINE = '1' } }) }
  $taken = @(Select-UabsTaskServers 'godot' $map $items)
  Assert-That ($taken.Count -eq 1) 'the bundle''s own Godot entry is not recognised'
  Ensure-UabsServer 'godot' $map 'godot' $taken[0].Spec $taken[0].Family
  Assert-That ($map.godot.command -eq 'node' -and @($map.godot.args).Count -eq 1 -and $map.godot.args[0] -eq $built) 'the Godot entry was not moved to the build'
  Assert-That ($map.godot.enabled -eq $false -and $map.godot.env.MINE -eq '1' -and $map.godot.env.GODOT_PATH -eq 'C:\new.exe') 'a setting of the user was dropped'
}
$own = @{ godot = @{ command = 'node'; args = @('C:\mine\godot-mcp\build\index.js'); enabled = $true } }
Assert-That (@(Select-UabsTaskServers 'godot' $own $items).Count -eq 0) 'a user''s own Godot entry would be overwritten or stop the migration'
Assert-That (@($script:Ledger['untouched'] | Where-Object { $_ -match 'godot' }).Count -eq 1) 'the report does not name the entry it left alone'
foreach ($launch in @(@('node', 'C:\Users\x\mcp-servers\godot-mcp\build\index.js'), @('node', ('C:\Users\x\mcp-servers\godot-mcp\' + ('0123' * 10) + '\build\index.js')),
                      @('npx', '-y', '@coding-solo/godot-mcp-extended@1.0.0'), @('npx', '-y', '@coding-solo/godot-mcp'), @('npx', '-y', '@coding-solo/godot-mcp@0.1.1', '--verbose'),
                      @('cmd', '/c', 'npx', '-y', '@coding-solo/godot-mcp@0.1.1'))) {
  $own = @{ godot = @{ command = $launch[0]; args = @($launch | Select-Object -Skip 1); enabled = $true } }
  Assert-That (@(Select-UabsTaskServers 'godot' $own $items).Count -eq 0) ('taken for the bundle''s Godot entry: ' + ($launch -join ' '))
  # The profiles for other work take the bundle's Godot entry out, and only that one.
  Remove-UabsServer 'web' $own 'godot' 'godot'
  Assert-That $own.ContainsKey('godot') ('removed from another profile: ' + ($launch -join ' '))
}
$old = @{ godot = @{ command = 'npx'; args = @('-y', '@coding-solo/godot-mcp@0.1.1'); enabled = $true } }
Remove-UabsServer 'web' $old 'godot' 'godot'
Assert-That (-not $old.ContainsKey('godot')) 'the bundle''s own Godot entry stays in a profile for other work'
Assert-That (@(Select-UabsTaskServers 'godot' @{} $items).Count -eq 1) 'a missing entry is not created'

# ---- a core server the user replaced: kept, and the migration goes on ----
$core = @{ command = 'npx'; args = @('-y', '@upstash/context7-mcp@4.4.2'); enabled = $true }
foreach ($mine in @(@{ url = 'https://mcp.context7.com/mcp'; enabled = $true }, @{ command = 'docker'; args = @('run', 'mcp/context7'); enabled = $false })) {
  $map = @{ context7 = (Copy-UabsValue $mine) }
  $script:UserServers.Clear()
  Ensure-UabsServer 'default' $map 'context7' $core 'context7'
  Assert-That (Test-UabsValueEqual $map.context7 $mine) 'the user''s own context7 was changed'
  Assert-That $script:UserServers.ContainsKey('default|context7') 'the later check does not know that context7 is the user''s'
}
# The profiles for other work get the bundle's server, not a copy of the one the user wrote for the default profile.
foreach ($mine in @(@{ command = 'npx'; args = @('-y', '@upstash/context7-mcp') }, @{ command = 'npx'; args = @('-y', '@upstash/context7-mcp@4.4.2', '--api-key', 'x') }, @{ url = 'https://mcp.context7.com/mcp' })) {
  $spec = Get-UabsCoreSpec @{ context7 = $mine } 'context7' @('context-7') $core 'context7'
  Assert-That (Test-UabsValueEqual $spec $core) ('the other profiles would get the user''s own context7: ' + (@($mine.args) -join ' '))
  $map = @{}
  Ensure-UabsServer 'skyrim' $map 'context7' $spec 'context7'
  Assert-That (Test-UabsServerWired $map.context7 $map.context7 'context7') 'the check after the migration would stop it'
}
# The bundle's own program in another folder moves to the registered copy, for the default profile and the others.
$folder = Join-Path ([IO.Path]::GetTempPath()) ('uabs-toolbox-' + [guid]::NewGuid().ToString('N'))
$here = Join-Path $folder 'uabs-toolbox.exe'
[void](New-Item -ItemType Directory -Path $folder); [IO.File]::WriteAllText($here, '')
foreach ($case in @(@($here, 'C:\gone\uabs-toolbox.exe', $here), @('C:\new\uabs-toolbox.exe', 'C:\gone\uabs-toolbox.exe', 'C:\new\uabs-toolbox.exe'), @('uabs-toolbox', 'C:\gone\uabs-toolbox.exe', 'C:\gone\uabs-toolbox.exe'))) {
  $spec = Get-UabsCoreSpec @{ toolbox = @{ command = $case[1]; args = @(); enabled = $false } } 'toolbox' @() @{ command = $case[0]; args = @(); enabled = $true } 'toolbox'
  Assert-That ($spec.command -eq $case[2]) ('the toolbox starts ' + $spec.command + ' and not ' + $case[2])
}
# One that npx starts keeps its whole launch: another program would not know those arguments.
$spec = Get-UabsCoreSpec @{ github = @{ command = 'npx'; args = @('-y', '@modelcontextprotocol/server-github'); enabled = $true } } 'github' @() @{ command = $here; args = @('stdio'); enabled = $true } 'github'
Remove-Item -LiteralPath $folder -Recurse -Force
Assert-That ($spec.command -eq 'npx' -and $spec.args[1] -eq '@modelcontextprotocol/server-github') ('the npx launch became ' + $spec.command + ' ' + ($spec.args -join ' '))
$script:UserServers.Clear()
$map = @{ context7 = @{ enabled = $true } }
Ensure-UabsServer 'default' $map 'context7' $core 'context7'
Assert-That ($map.context7.command -eq 'npx' -and -not $script:UserServers.Count) 'an entry that starts nothing was not repaired'
foreach ($pair in @(@('serena', 'node', 'C:\mine\serena.js'), @('headroom', 'node', 'headroom-mcp.js'), @('github', 'docker', 'ghcr.io/github/github-mcp-server'), @('playwright', 'npx', '@playwright/mcp@latest'))) {
  Assert-That (-not (Test-UabsServerFamily @{ command = $pair[1]; args = @($pair[2]) } $pair[0])) ('a server of the user is taken for the bundle''s: ' + $pair[0])
}
Assert-That (Test-UabsServerFamily @{ command = 'cmd.exe'; args = @('/c', 'C:\Roblox\mcp.bat') } 'roblox') 'the Roblox Studio server is not recognised'

# ---- Unity: the Hermes server comes from the catalog, where the version check sees it ----
$catalogRows = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json
$unityArgs = @(Get-UabsUnityServerArgs $catalogRows)
Assert-That (@($unityArgs | Where-Object { $_ -match '^mcpforunityserver@\d+\.\d+\.\d+$' }).Count -eq 1 -and ($unityArgs -join ' ').EndsWith('mcp-for-unity --transport stdio')) ('Unity server arguments: ' + ($unityArgs -join ' '))
$refused = $false
try { [void](Get-UabsUnityServerArgs ([pscustomobject]@{ components = @() })) } catch { $refused = $true }
Assert-That $refused 'a catalog without the Unity server is not an error'

# ---- creative: a name the user gave to a server of their own does not stop the migration ----
$from = $ast.Extent.Text.IndexOf("  if (`$creativeAvailable) {", $ast.Extent.Text.IndexOf('$creativeServers = @(Select-UabsTaskServers') - 60)
$to = $ast.Extent.Text.IndexOf("`n  }", $from) + 4
$choose = [scriptblock]::Create($ast.Extent.Text.Substring($from, $to - $from))
$creativeAvailable = $true; $blenderSpec = @{ command = 'uvx'; args = @('mcp-for-blender@2.0.0') }; $unitySpec = @{ command = 'uvx'; args = @('mcpforunityserver@1') }
$maps = @{ creative = @{ blender = @{ command = 'node'; args = @('C:\mine\blender.js') } } }
. $choose
Assert-That ((@($creativeServers | ForEach-Object { $_.Id }) -join ',') -ceq 'unity') 'a user''s own Blender server is overwritten or stops the creative profile'

# ---- MoA: disabled on-demand preset whose every slot names the main model ----
function Assert-MoaPlan($Moa, [bool]$VendorDefault, [bool]$ExpectPlan, [string]$Name) {
  $plan = Get-MoaMigrationPlan -Moa $Moa -IsVendorDefault $VendorDefault -MainProvider 'openrouter' -MainModel 'deepseek/deepseek-v4.1-flash-1214'
  if ($ExpectPlan) {
    if (-not $plan) { $script:Failures.Add("$Name : expected a MoA plan"); $script:Checked++; return }
    $preset = $plan['preset']
    if ($plan['enabled'] -or $plan['default_preset'] -ne 'deepseek_particle') {
      $script:Failures.Add("$Name : preset is not disabled on demand")
    }
    if ($preset['enabled']) { $script:Failures.Add("$Name : preset is enabled") }
    if ($preset['fanout'] -ne 'user_turn') { $script:Failures.Add("$Name : fanout is not user_turn") }
    $refs = @($preset['reference_models'])
    if ($refs.Count -ne 1) { $script:Failures.Add("$Name : expected exactly one reference") }
    elseif (($refs | ForEach-Object { $_['model'] }) -join ',' -ne 'deepseek/deepseek-v4.1-flash-1214') {
      $script:Failures.Add("$Name : reference is not the main model")
    }
    if ($preset['aggregator']['model'] -ne 'deepseek/deepseek-v4.1-flash-1214') {
      $script:Failures.Add("$Name : aggregator is not the main model")
    }
    if ($preset['aggregator']['reasoning_effort'] -ne 'high' -or ($refs.Count -and $refs[0]['reasoning_effort'] -ne 'high')) {
      $script:Failures.Add("$Name : expected high reasoning on both slots")
    }
  } elseif ($plan) {
    $script:Failures.Add("$Name : a user MoA block was migrated")
  }
  $script:Checked++
}
$vendorMoa = @{ presets = @{ default = @{
  aggregator = @{ provider = 'anthropic'; model = 'anthropic/claude-opus-4.8' }
  reference_models = @(@{ provider = 'openai'; model = 'gpt-5.5'; enabled = $true })
} } }
Assert-MoaPlan $vendorMoa $true $true 'vendor MoA default'
Assert-MoaPlan $vendorMoa $false $false 'vendor block without fingerprint'
Assert-MoaPlan @{ presets = @{ default = @{ aggregator = @{ provider = 'openrouter'; model = 'particle-ai/particle-1' } } } } $true $false 'owner aggregator'
Assert-MoaPlan @{ aggregator = @{ provider = 'anthropic'; model = 'claude-opus-4.8' }; reference_models = @(@{ provider = 'openrouter'; model = 'my/advisor' }) } $true $false 'owner advisor'
Assert-MoaPlan $null $true $false 'missing MoA block'

# ---- Delegation: inherits the main model on an untouched backend, user choices kept ----
function Assert-DelegationPlan($Delegation, [bool]$ExpectPlan, [string]$Name) {
  $plan = Get-DelegationMigrationPlan -Delegation $Delegation
  if ($ExpectPlan) {
    if (-not $plan) { $script:Failures.Add("$Name : expected a delegation plan"); $script:Checked++; return }
    if ($plan['backend'] -ne 'default') { $script:Failures.Add("$Name : backend is not default") }
    if ($plan['provider'] -ne '' -or $plan['model'] -ne '') { $script:Failures.Add("$Name : delegation does not inherit the main model") }
    if ($plan.ContainsKey('model_map')) { $script:Failures.Add("$Name : delegation still ships a model map") }
    if ($plan['max_concurrent_children'] -ne 2) { $script:Failures.Add("$Name : concurrency is not 2") }
  } elseif ($plan) {
    $script:Failures.Add("$Name : a user delegation block was migrated")
  }
  $script:Checked++
}
Assert-DelegationPlan @{} $true 'empty delegation'
Assert-DelegationPlan $null $true 'missing delegation'
Assert-DelegationPlan @{ backend = 'default'; provider = 'auto' } $true 'built-in backend'
Assert-DelegationPlan @{ backend = 'model_map'; backends = @{ model_map = @{ options = @(@{ name = 'execute'; model = 'my/model' }); default = 'execute' } } } $false 'owner model map'
Assert-DelegationPlan @{ backend = 'profile_routes'; backends = @{ profile_routes = @{ profiles = @{}; default = 'code' } } } $false 'owner profile routes'
Assert-DelegationPlan @{ backend = 'my-plugin' } $false 'owner plugin backend'

# ---- Whole-profile planning adds routes without touching the main model ----
$script:Fixture = @{ fallback = @(); aliases = @{}; plugins = @(); vision_chain = @(); compression = @{};
  model = @{ provider = 'openrouter'; default = 'deepseek/deepseek-v4-pro-0813' };
  delegation = @{}; moa = @{}; moa_vendor_default = $false }
$script:Plan.Clear(); $script:Prefs = @{}
Ensure-UabsProfilePrefs 'fixture'
$wanted = $script:Prefs['fixture']
if (-not $wanted -or -not $wanted.ContainsKey('delegation')) { $script:Failures.Add('profile: delegation route was not planned') }
if ($script:Fixture.model['default'] -ne 'deepseek/deepseek-v4-pro-0813') {
  $script:Failures.Add('profile: planning mutated the main model')
}
$script:Checked++

# ---- The code profile needs one code tool, not the opt-in codebase-memory ----
$codeRule = $ast.Find({ param($node)
  $node -is [Management.Automation.Language.AssignmentStatementAst] -and $node.Left.Extent.Text -eq '$codeAvailable'
}, $true)
foreach ($case in @(@($true,$false,$true), @($false,$true,$true), @($false,$false,$false))) {
  $cbmAvailable, $serenaAvailable, $expected = $case
  . ([scriptblock]::Create($codeRule.Extent.Text))
  if ([bool]$codeAvailable -ne $expected) { $script:Failures.Add("code profile: codebase-memory=$cbmAvailable serena=$serenaAvailable gave $codeAvailable") }
  $script:Checked++
}

# ---- Verification expects only the code tools that are installed ----
# It demanded codebase-memory everywhere, so each install without it rolled back.
$expectedRule = $ast.Find({ param($node)
  $node -is [Management.Automation.Language.AssignmentStatementAst] -and $node.Left.Extent.Text -eq '$expected' -and
  $node.Extent.Text -match 'coreIds'
}, $true)
$coreIds = @('context7', 'headroom', 'toolbox')
foreach ($case in @(@($true,$false,'codebase-memory-mcp'), @($false,$true,'serena'), @($true,$true,'codebase-memory-mcp,serena'))) {
  $cbmAvailable, $serenaAvailable, $want = $case
  . ([scriptblock]::Create($expectedRule.Extent.Text))
  $got = @($expected['code'] | Where-Object { $coreIds -notcontains $_ }) -join ','
  if ($got -cne $want) { $script:Failures.Add("code profile verification: codebase-memory=$cbmAvailable serena=$serenaAvailable expects '$got', not '$want'") }
  $script:Checked++
}

# ---- A running Hermes gets its MCP servers now; the rest waits ----
# The whole migration was "deferred until the next restart" on every install, and nothing ran it.

$mixed = @('SetEntry|code', 'SetLeaf|unity', 'RemoveLeaf|unity', 'RemoveEntry|default', 'SetPrefs|code', 'LinkPlugins|web', 'CreateProfile|godot', 'SetEntry|godot') |
  ForEach-Object { $kind, $name = $_.Split('|'); [pscustomobject]@{ Kind = $kind; Profile = $name; Id = 'x' } }
$split = Split-UabsLivePlan $mixed
$gotNow = @($split.Now | ForEach-Object { $_.Kind + '|' + $_.Profile }) -join ','
$gotLater = @($split.Later | ForEach-Object { $_.Kind + '|' + $_.Profile }) -join ','
if ($gotNow -cne 'SetEntry|code,SetLeaf|unity,RemoveLeaf|unity,RemoveEntry|default') { $script:Failures.Add("live plan writes '$gotNow'") }
if ($gotLater -cne 'SetPrefs|code,LinkPlugins|web,CreateProfile|godot,SetEntry|godot') { $script:Failures.Add("live plan defers '$gotLater'") }
$script:Checked += 2

if ($script:Failures.Count) { throw ($script:Failures -join "`n") }
Write-Host "HERMES PROFILE PLANNING: PASS ($script:Checked cases)"
