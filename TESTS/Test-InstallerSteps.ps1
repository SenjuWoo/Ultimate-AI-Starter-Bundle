<# Runs single steps of INSTALL-AIO.ps1, cut out of the script as they stand,
   against fixture homes: the Codex agent models, the Kimi plugins, the list of
   servers that must answer, the Hermes plugin bridge, the state tools copy and
   the timed lesson step. No installer run, no live config. #>
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
# An MSYS/git-bash parent exports these; native git then mangles file:///C:/
# bridge URLs, so the Hermes plugin bridge cases fail only when an agent shell
# runs the suite. INSTALL-AIO.ps1 scrubs them too.
foreach ($msysVar in @('MSYS2_ARG_CONV_EXCL', 'MSYS_NO_PATHCONV', 'MSYS2_PATH_TYPE')) {
  Remove-Item ('Env:' + $msysVar) -ErrorAction SilentlyContinue
}
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-steps-' + [guid]::NewGuid().ToString('N'))
$saved = @{}; foreach ($k in 'LOCALAPPDATA', 'USERPROFILE', 'ANTIGRAVITY_HOME', 'PATH', 'CODEX_HOME', 'UABS_CODEX_MODELS', 'UABS_HERMES_GATEWAY_LIVE') { $saved[$k] = [Environment]::GetEnvironmentVariable($k) }
$utf8 = New-Object Text.UTF8Encoding($false)
$script:failed = 0
$script:said = New-Object System.Collections.Generic.List[string]
$script:UabsCallTimes = New-Object System.Collections.Generic.List[object]
function Assert($Condition, $Message) { if (-not $Condition) { throw $Message } }
function Case([string]$Title, [scriptblock]$Body) {
  try { & $Body; Write-Host ('[PASS] ' + $Title) -ForegroundColor Green }
  catch { $script:failed++; Write-Host ('[FAIL] ' + $Title + ': ' + $_.Exception.Message) -ForegroundColor Red }
}
function Write-Fixture([string]$Path, [string]$Text) {
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
  [IO.File]::WriteAllText($Path, $Text, $utf8)
}
$installer = [IO.File]::ReadAllText((Join-Path $PackRoot 'INSTALL-AIO.ps1')) -replace '\r\n', "`n"
function Get-Step([string]$From, [string]$To, [string]$After = '') {
  $origin = if ($After) { $installer.IndexOf($After) } else { 0 }
  $start = if ($origin -ge 0) { $installer.IndexOf($From, $origin) } else { -1 }
  $end = if ($start -ge 0) { $installer.IndexOf($To, $start) } else { -1 }
  if ($end -lt 0) { throw ('step not found in the installer: ' + $From) }
  return $installer.Substring($start, $end - $start)
}
function Write-UabsOk([string]$m) { $script:said.Add($m) }
function Write-UabsWarn([string]$m) { $script:said.Add('WARN ' + $m) }
function Write-UabsInfo([string]$m) { $script:said.Add($m) }
function Add-UabsDetails { param($Title, $Lines) }

try {
  $env:LOCALAPPDATA = Join-Path $fixture 'local'
  New-Item -ItemType Directory -Force -Path $env:LOCALAPPDATA | Out-Null

  # ---- Codex agent models ---------------------------------------------------
  Case 'Codex agents get their model from the list this Codex has, and keep it' {
    $env:CODEX_HOME = Join-Path $fixture 'codex'
    $env:UABS_CODEX_MODELS = Join-Path $fixture 'no-own-choice.json'
    Write-Fixture (Join-Path $env:CODEX_HOME 'models_cache.json') '{"models":[{"slug":"gpt-6.3-astra","visibility":"list"},{"slug":"gpt-6.3-sol","visibility":"list","supported_reasoning_levels":["low","medium","high"]}]}'
    $catalog = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json
    function Update-UabsCodexAgentTeam { return $false }
    $ToolsOnly = $false; $SkipProviderAgents = $false; $Providers = @('Codex')
    $step = [scriptblock]::Create((Get-Step "if (-not `$ToolsOnly) {`n  `$tierStamp = " '# ---------- Native plugins: superpowers + ponytail'))
    $agent = Join-Path $env:CODEX_HOME 'agents\worker.toml'
    $script:said.Clear(); & $step
    Assert ([IO.File]::ReadAllText($agent) -match '(?m)^model = "gpt-6\.3-sol"') 'the worker still runs the packaged model'
    Assert (@($script:said | Where-Object { $_ -like 'Codex agent models: worker*' }).Count -eq 1) ('no single result line: ' + ($script:said -join ' | '))
    $script:said.Clear(); & $step
    Assert (($script:said -join '|') -ceq 'Codex agent models are current') ('a second install reported: ' + ($script:said -join ' | '))
    # A new version changes the agent's text while Codex lists nothing: the model stays.
    $kept = [IO.File]::ReadAllText($agent)
    [IO.File]::WriteAllText($agent, $kept.Replace('description = "', 'description = "Older. '), $utf8)
    Remove-Item -LiteralPath (Join-Path $env:CODEX_HOME 'models_cache.json')
    $script:said.Clear(); & $step
    Assert ([IO.File]::ReadAllText($agent) -ceq $kept) 'an updated agent text reset its model'
    $hand = $kept -replace '(?m)^model = "[^"]*"', "model='my-model'"
    [IO.File]::WriteAllText($agent, $hand.Replace('description = "', 'description = "Older. '), $utf8)
    & $step
    Assert ([IO.File]::ReadAllText($agent) -ceq $hand) 'a model written by hand was reset'
    [IO.File]::WriteAllText($agent, $kept, $utf8)
    $env:KIMI_CODE_HOME = Join-Path $fixture 'kimi-agents'
    $script:said.Clear(); $Providers = @('Kimi'); & $step
    Assert (-not (($script:said -join '|') -match 'Codex')) ('the Codex part ran without Codex: ' + ($script:said -join ' | '))
    Remove-Item Env:KIMI_CODE_HOME
  }

  # ---- What the user switched off -------------------------------------------
  Case 'Kimi: a plugin that is switched off stays off and its copied skills come back' {
    $kimi = Join-Path $fixture 'kimi'; $providerHome = $kimi; $skillsDir = Join-Path $kimi 'skills'
    . ([scriptblock]::Create((Get-Step '  function New-UabsPluginStateEntry {' '  function Invoke-UabsSkillDedupe {')))
    $script:deduped = @(); $script:restored = @()
    function Invoke-UabsSkillDedupe { param($Provider, $PluginId, $SkillsDir, $StateEntry) $script:deduped += $PluginId }
    function Sync-UabsProviderSkills { param($From, $To, $Provider, $ExcludeNames) $script:restored += , @($ExcludeNames) }
    $plugins = [scriptblock]::Create((Get-Step "foreach (`$pluginId in @('superpowers', 'ponytail')) {" "      }`n`n      'Antigravity' {" "      'Kimi' {"))
    $restore = [scriptblock]::Create((Get-Step '  foreach ($prov in @($script:UabsOwnedSkip.Keys)) {' "}`n`n# Built-in ownership"))
    $ToolsOnly = $false
    foreach ($on in $true, $false) {
      Write-Fixture (Join-Path $kimi 'plugins\installed.json') ('{"version":1,"plugins":[{"id":"superpowers","enabled":' + "$on".ToLowerInvariant() + '}]}')
      $pstate = [ordered]@{ supported = $false; plugins = [ordered]@{} }
      $script:deduped = @(); $script:restored = @(); $script:said.Clear()
      & $plugins
      $entry = $pstate.plugins['superpowers']
      Assert ($entry.native -eq $on) ('switched on = ' + $on + ', but the plugin counts as native = ' + $entry.native)
      Assert ($pstate.plugins['ponytail'].native) 'ponytail follows its mode, not this switch'
      Assert (($script:deduped -contains 'superpowers') -eq $on) 'the copied skills follow the wrong state'
      Assert ((@(Get-UabsKimiEnabledPluginIds -KimiHome $kimi) -contains 'superpowers') -eq $on) 'the switch itself moved'
      # The last install left the copies out because the plugin was on.
      $script:UabsOwnedSkip = @{ Kimi = @{ superpowers = @('brainstorming') } }
      $script:UabsSkillSyncArgs = @{ Kimi = @{ From = 'x'; To = $skillsDir; Exclude = @('else') } }
      $nativePlugins = [ordered]@{ Kimi = $pstate }
      & $restore
      Assert ($script:restored.Count -eq [int](-not $on)) ('copies were synced ' + $script:restored.Count + ' time(s)')
      if (-not $on) { Assert (@($script:restored[0]) -notcontains 'brainstorming') 'the skills of the switched-off plugin were left out again' }
    }
  }
  . ([scriptblock]::Create((Get-Step 'function Get-UabsPriorSuperpowers {' "if (-not `$ToolsOnly -and -not `$SkipNativePlugins) {`n  Write-UabsStep")))
  Case 'Claude: a plugin that is switched off stays off through a reinstall and keeps its copied skills' {
    $claude = Join-Path $fixture 'claude'; $providerHome = $claude; $skillsDir = Join-Path $claude 'skills'; $plugins = Join-Path $PackRoot 'BUNDLED-TOOLS\plugins'
    $cli = Join-Path $fixture 'claude-bin'; Write-Fixture (Join-Path $cli 'claude.cmd') "@exit /b 0`r`n"
    $env:PATH = $cli + ';' + $env:PATH
    . ([scriptblock]::Create((Get-Step '  function New-UabsPluginStateEntry {' '  function Invoke-UabsSkillDedupe {')))
    $script:deduped = @(); $script:calls = @()
    function Invoke-UabsSkillDedupe { param($Provider, $PluginId, $SkillsDir, $StateEntry) $script:deduped += $PluginId }
    $settings = Join-Path $claude 'settings.json'
    # The CLI's own effect: an uninstall drops the switch, an install switches the plugin on.
    $script:cliInstalls = $true
    function Invoke-UabsNative($Exe, $CmdArgs) {
      $script:calls += ($CmdArgs -join ' ')
      if ($CmdArgs[1] -eq 'install' -and -not $script:cliInstalls) { return $false }
      if ($CmdArgs[1] -in 'install', 'uninstall') {
        $doc = Read-UabsJsonDocument -Path $settings
        if ($CmdArgs[1] -eq 'install') { $doc['enabledPlugins'][$CmdArgs[2]] = $true } else { [void]$doc['enabledPlugins'].Remove($CmdArgs[2]) }
        [IO.File]::WriteAllText($settings, (ConvertTo-UabsJsonText $doc), $utf8)
      }
      return $true
    }
    $step = [scriptblock]::Create((Get-Step '$claudeCli = Get-Command claude' '        # Retire the old UNREGISTERED' "      'Claude' {`n        # Native install"))
    $id = 'superpowers@' + (Get-UabsClaudeMarketplaceName -PluginRoot (Join-Path $plugins 'superpowers'))
    $stale = Join-Path $claude ('plugins\cache\' + $id.Split('@')[1] + '\superpowers\1.0.0\hooks\session-start')
    Write-Fixture (Join-Path $claude 'plugins\installed_plugins.json') ('{"plugins":{"' + $id + '":[]}}')
    foreach ($on in $true, $false) {
      Write-Fixture $stale 'an older copy'
      Write-Fixture $settings ('{"enabledPlugins":{"' + $id + '":' + "$on".ToLowerInvariant() + '}}')
      $pstate = [ordered]@{ plugins = [ordered]@{} }; $script:deduped = @(); $script:calls = @(); $script:said.Clear()
      & $step
      Assert (@($script:calls | Where-Object { $_ -like "plugin install $id*" }).Count -eq 1) ('the stale copy was not replaced: ' + ($script:calls -join ' | '))
      Assert ((Test-UabsClaudePluginOff -ClaudeHome $claude -NativeId $id) -ne $on) 'the install changed the switch'
      Assert ($pstate.plugins['superpowers'].native -eq $on) ('switched on = ' + $on + ', but the plugin counts as native = ' + $pstate.plugins['superpowers'].native)
      Assert (($script:deduped -contains 'superpowers') -eq $on) 'the copied skills follow the wrong state'
    }
    # The CLI drops the switch with the plugin and then fails to bring it back: a rerun must still find it off.
    $script:cliInstalls = $false
    Write-Fixture $settings ('{"theme":"dark","enabledPlugins":{"' + $id + '":false}}')
    $pstate = [ordered]@{ plugins = [ordered]@{} }; & $step
    Assert ($pstate.plugins['superpowers'].status -eq 'reinstall-failed') $pstate.plugins['superpowers'].status
    Assert (Test-UabsClaudePluginOff -ClaudeHome $claude -NativeId $id) 'a failed reinstall lost the switch'
    Assert ([IO.File]::ReadAllText($settings).Contains('"theme"')) 'another setting was lost'
    # Two keys that differ only in case are legal JSON; Windows PowerShell 5.1 cannot read them by itself.
    Write-Fixture $settings ('{"env":{"HTTP_PROXY":"x","http_proxy":"x"},"enabledPlugins":{"' + $id + '":false}}')
    Assert (Test-UabsClaudePluginOff -ClaudeHome $claude -NativeId $id) 'a switched-off plugin was read as on'
    # Not installed and switched off: nothing is installed and the copied skills stay.
    $script:cliInstalls = $true
    Write-Fixture (Join-Path $claude 'plugins\installed_plugins.json') '{"plugins":{}}'
    $pstate = [ordered]@{ plugins = [ordered]@{} }; $script:deduped = @(); $script:calls = @(); & $step
    Assert ($pstate.plugins['superpowers'].status -eq 'switched-off') $pstate.plugins['superpowers'].status
    Assert (-not ($script:deduped -contains 'superpowers')) 'the copied skills of a switched-off plugin were removed'
    Assert (Test-UabsClaudePluginOff -ClaudeHome $claude -NativeId $id) 'the install changed the switch'
  }
  # ---- Superpowers: copies in Claude and Grok, the plugin only when asked ----
  Case 'Claude: the Superpowers plugin an earlier install switched on goes off once; the user''s own choice stays' {
    $claude = Join-Path $fixture 'claude-sp'; $providerHome = $claude; $skillsDir = Join-Path $claude 'skills'; $plugins = Join-Path $PackRoot 'BUNDLED-TOOLS\plugins'
    $cli = Join-Path $fixture 'claude-bin'; Write-Fixture (Join-Path $cli 'claude.cmd') "@exit /b 0`r`n"
    $env:PATH = $cli + ';' + $env:PATH
    . ([scriptblock]::Create((Get-Step '  function New-UabsPluginStateEntry {' '  function Invoke-UabsSkillDedupe {')))
    function Invoke-UabsSkillDedupe { param($Provider, $PluginId, $SkillsDir, $StateEntry) $script:deduped += $PluginId }
    $settings = Join-Path $claude 'settings.json'; $registry = Join-Path $claude 'plugins\installed_plugins.json'
    function Invoke-UabsNative($Exe, $CmdArgs) {
      $script:calls += ($CmdArgs -join ' ')
      if ($CmdArgs[1] -eq 'enable') { Write-Fixture $settings ('{"enabledPlugins":{"' + $CmdArgs[2] + '":true}}') }
      return $true
    }
    $step = [scriptblock]::Create((Get-Step '$claudeCli = Get-Command claude' '        # Retire the old UNREGISTERED' "      'Claude' {`n        # Native install"))
    $id = 'superpowers@' + (Get-UabsClaudeMarketplaceName -PluginRoot (Join-Path $plugins 'superpowers'))
    $bundled = [IO.File]::ReadAllText((Join-Path $plugins 'superpowers\hooks\session-start'))
    Write-Fixture (Join-Path $claude ('plugins\cache\' + $id.Split('@')[1] + '\superpowers\1.0.0\hooks\session-start')) $bundled
    $have = '{"plugins":{"' + $id + '":[]}}'; $none = '{"plugins":{}}'
    $before = { param($native, $byUser) '{"Claude":{"plugins":{"superpowers":{"native":' + $native + ',"by_user":' + $byUser + '}}}}' | ConvertFrom-Json }
    $run = { $script:deduped = @(); $script:calls = @(); $script:said.Clear(); $script:pstate = [ordered]@{ plugins = [ordered]@{} }; $pstate = $script:pstate; & $step; $script:entry = $pstate.plugins['superpowers'] }
    $on = '{"theme":"dark","enabledPlugins":{"' + $id + '":true}}'
    # Not installed: nothing is installed.
    $WithSuperpowersPlugin = $false; $priorNative = $null
    Write-Fixture $registry $none; Write-Fixture $settings '{"enabledPlugins":{}}'; & $run
    Assert ($script:entry.status -eq 'copies' -and -not $script:entry.native) ('not installed: ' + $script:entry.status)
    Assert (-not @($script:calls | Where-Object { $_ -match 'superpowers' }).Count) ('Claude was asked for the plugin: ' + ($script:calls -join ' | '))
    # On because the last install put it there: off, and the copies stay.
    $priorNative = & $before 'true' 'false'
    Write-Fixture $registry $have; Write-Fixture $settings $on; & $run
    Assert ((Test-UabsClaudePluginOff -ClaudeHome $claude -NativeId $id) -and $script:entry.status -eq 'switched-off') ('an earlier install''s plugin: ' + $script:entry.status)
    Assert (-not $script:entry.native -and $script:deduped -notcontains 'superpowers') 'the copied skills were removed'
    Assert ([IO.File]::ReadAllText($settings).Contains('"theme"')) 'another setting was lost'
    # The user switches it on again: it stays on, in this run and the next.
    foreach ($prior in (& $before 'false' 'false'), (& $before 'true' 'true'), $null) {
      $priorNative = $prior; Write-Fixture $settings $on; & $run
      Assert ($script:entry.native -and $script:entry.by_user -eq $true -and -not (Test-UabsClaudePluginOff -ClaudeHome $claude -NativeId $id)) 'the user''s plugin was switched off'
      Assert ($script:deduped -contains 'superpowers') 'the skills are listed twice'
    }
    # Taken out by a failed reinstall: tried again. Uninstalled by the user: left alone.
    foreach ($status in 'reinstall-failed', 'updated-official-cli') {
      $priorNative = '{"Claude":{"plugins":{"superpowers":{"native":false,"by_user":true,"status":"' + $status + '"}}}}' | ConvertFrom-Json
      Write-Fixture $registry $none; Write-Fixture $settings '{"enabledPlugins":{}}'; & $run
      Assert (($script:entry.status -eq 'copies') -eq ($status -ne 'reinstall-failed')) ($status + ' led to ' + $script:entry.status)
    }
    Write-Fixture $registry $have
    # A run that leaves plugins alone still records whose plugin it is.
    $env:USERPROFILE = Join-Path $fixture 'sp-user'; $Providers = @('Claude'); $catalog = $null; $canonSkills = $plugins; $log = ''; $nativePlugins = [ordered]@{}; $ToolsOnly = $false; $SkipNativePlugins = $true
    function Get-UabsProviderHome { return $claude }
    function Get-UabsProviderSkillsDir { return $skillsDir }
    function Remove-UabsPluginOwnedSkillCopies { return @{ removed = @(); skipped_modified = @(); skipped = @() } }
    $leave = [scriptblock]::Create((Get-Step "if (-not `$ToolsOnly -and `$SkipNativePlugins) {" "`n# Restore the copies skipped above"))
    foreach ($row in @((& $before 'true' 'true'), $true), @((& $before 'true' 'false'), $false), @($null, $true)) {
      $priorNative = $row[0]; Write-Fixture $settings $on; & $leave
      $left = $nativePlugins['Claude'].plugins['superpowers']
      Assert ($left.native -and [bool]$left.by_user -eq $row[1]) ('recorded by_user = ' + $left.by_user + ', expected ' + $row[1])
    }
    # The user's plugin that a failed reinstall took out is still tried again after such a run.
    $priorNative = '{"Claude":{"plugins":{"superpowers":{"native":false,"by_user":true,"status":"reinstall-failed"}}}}' | ConvertFrom-Json
    Write-Fixture $settings '{"enabledPlugins":{}}'; & $leave
    $priorNative = ($nativePlugins | ConvertTo-Json -Depth 6) | ConvertFrom-Json; $nativePlugins = [ordered]@{}
    Write-Fixture $registry $none; & $run
    Assert ($script:entry.status -ne 'copies') ('the plugin was forgotten: ' + $script:entry.status)
    Write-Fixture $registry $have
    # Asked for: a plugin that is off goes on.
    $WithSuperpowersPlugin = $true; $priorNative = & $before 'false' 'false'
    Write-Fixture $settings ('{"enabledPlugins":{"' + $id + '":false}}'); & $run
    Assert ($script:entry.native -and $script:entry.by_user -eq $true -and -not (Test-UabsClaudePluginOff -ClaudeHome $claude -NativeId $id)) '-WithSuperpowersPlugin left the plugin off'
    # Asked for and not installed: it is installed even when an old switch says off.
    Write-Fixture $registry $none; Write-Fixture $settings ('{"enabledPlugins":{"' + $id + '":false}}'); & $run
    Assert ($script:entry.status -ne 'switched-off' -and $script:entry.status -ne 'copies') ('-WithSuperpowersPlugin installed nothing: ' + $script:entry.status)
  }
  Case 'The copies of a plugin that goes off are there before it does, also after an install that stopped' {
    $hold = [scriptblock]::Create((Get-Step '$script:UabsOwnedSkip = @{}' '  # Ponytail off/auto parks'))
    foreach ($row in @('false', $false, ''), @('true', $false, 'brainstorming'), @('false', $true, 'brainstorming')) {
      $WithSuperpowersPlugin = $row[1]
      Write-Fixture (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\install-state.json') ('{"native_plugins":{"Claude":{"plugins":{"superpowers":{"native":true,"by_user":' + $row[0] + ',"owned":["brainstorming"]},"ponytail":{"native":true,"owned":["ponytail-review"]}}},"Kimi":{"plugins":{"superpowers":{"native":true,"owned":["brainstorming"]}}}}}')
      & $hold
      Assert ((@($script:UabsOwnedSkip.Claude.superpowers) -join ',') -ceq $row[2]) ('by_user ' + $row[0] + ', asked for ' + $row[1] + ': left out of the first copy: ' + ($script:UabsOwnedSkip.Claude.superpowers -join ','))
      Assert ($script:UabsOwnedSkip.Claude.ponytail -and $script:UabsOwnedSkip.Kimi.superpowers) 'the copies of another plugin come in for nothing'
    }
    Remove-Item -LiteralPath (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\install-state.json')
  }
  Case 'Grok: the Superpowers plugin follows the same rule' {
    $env:USERPROFILE = Join-Path $fixture 'grok-user'; $providerHome = Join-Path $env:USERPROFILE '.grok'; $skillsDir = Join-Path $providerHome 'skills'
    $plugins = Join-Path $PackRoot 'BUNDLED-TOOLS\plugins'; $catalog = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json
    Write-Fixture (Join-Path $providerHome 'bin\grok.exe') 'fixture'; $config = Join-Path $providerHome 'config.toml'
    . ([scriptblock]::Create((Get-Step '  function New-UabsPluginStateEntry {' '  function Invoke-UabsSkillDedupe {')))
    $off = "[cli]`nx = 1`n`n[plugins]`nenabled = [`"other`"]`ndisabled = [`"superpowers`"]`n"; $on = "[plugins]`n# disabled = [`"superpowers`"]`nenabled = [`n    `"other`",`n    `"superpowers`",`n]`n`n[ui]`nenabled = []`n"
    foreach ($row in @($on, $true), @($off, $false), @("[plugins]`r`nenabled = [`"user/1a2b/superpowers`"]`r`n", $true), @("[plugins]`nenabled = [`"not-superpowers`"]`n[x]`nenabled = [`"superpowers`"]`n", $false), @("[ui]`ny = 1`n", $false)) {
      Write-Fixture $config $row[0]
      Assert ((Test-UabsGrokPluginOn -GrokHome $providerHome -Name 'superpowers') -eq $row[1]) ('read wrongly: ' + $row[0])
    }
    function Get-UabsGrokPluginList { if ($script:grokHas) { return @([pscustomobject]@{ name = 'superpowers'; version = '99.0.0'; repo_key = 'k'; path = (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\plugins-src\superpowers') }) } }
    function Repair-UabsGrokDuplicatePlugins { return @(Get-UabsGrokPluginList) }
    function Invoke-UabsNative($Exe, $CmdArgs) {
      $script:calls += ($CmdArgs -join ' ')
      if ($CmdArgs[1] -eq 'disable' -and $script:grokObeys) { Write-Fixture $config $off }
      if ($CmdArgs[1] -in 'enable', 'install') { $script:grokHas = $true; Write-Fixture $config $on }
      return $true
    }
    $step = [scriptblock]::Create("switch (1) { 1 {`n" + (Get-Step '$pstate.plugins[''ponytail''] = New-UabsPluginStateEntry' "`n      }`n`n      'Hermes' {" "      'Grok' {") + "`n} }")
    $before = { param($native, $byUser) '{"Grok":{"plugins":{"superpowers":{"native":' + $native + ',"by_user":' + $byUser + '}}}}' | ConvertFrom-Json }
    $run = { $script:calls = @(); $script:said.Clear(); $script:pstate = [ordered]@{ plugins = [ordered]@{} }; $pstate = $script:pstate; & $step 6>$null; $script:entry = $pstate.plugins['superpowers'] }
    $WithSuperpowersPlugin = $false; $script:grokObeys = $true
    $priorNative = $null; $script:grokHas = $false; Write-Fixture $config $off; & $run
    Assert ($script:entry.status -eq 'copies' -and -not $script:calls.Count) ('not installed: ' + $script:entry.status + ' ' + ($script:calls -join ' | '))
    $priorNative = & $before 'true' 'false'; $script:grokHas = $true; Write-Fixture $config $on; & $run
    Assert ($script:entry.status -eq 'switched-off' -and -not $script:entry.native -and ($script:calls -join '|') -eq 'plugin disable superpowers') ('an earlier install''s plugin: ' + $script:entry.status + ' ' + ($script:calls -join ' | '))
    # The Grok program is missing for one run: whose plugin it is stays known.
    $exe = Join-Path $providerHome 'bin\grok.exe'; $path = $env:PATH; $env:PATH = $env:SystemRoot; Remove-Item -LiteralPath $exe
    Write-Fixture $config $on
    foreach ($again in 1, 2) { & $run; $priorNative = (@{ Grok = @{ plugins = @{ superpowers = $script:entry } } } | ConvertTo-Json -Depth 6) | ConvertFrom-Json }
    Assert ($script:entry.status -eq 'fallback-skills' -and -not $script:entry.native) ('without the program: ' + $script:entry.status)
    $env:PATH = $path; Write-Fixture $exe 'fixture'; & $run
    Assert ($script:entry.status -eq 'switched-off') ('after a run without the program: ' + $script:entry.status)
    $priorNative = & $before 'true' 'false'
    $script:grokObeys = $false; Write-Fixture $config $on; & $run
    Assert ($script:entry.status -eq 'switch-off-failed' -and $script:entry.native -and -not $script:entry.by_user) ('a failed switch: ' + $script:entry.status)
    foreach ($prior in (& $before 'false' 'false'), (& $before 'true' 'true'), $null) {
      $priorNative = $prior; Write-Fixture $config $on; & $run
      Assert ($script:entry.native -and $script:entry.by_user -eq $true -and -not @($script:calls | Where-Object { $_ -match 'disable|uninstall' }).Count) ('the user''s plugin was switched off: ' + ($script:calls -join ' | '))
    }
    $WithSuperpowersPlugin = $true; Write-Fixture $config $off; & $run
    Assert ($script:entry.native -and (Test-UabsGrokPluginOn -GrokHome $providerHome -Name 'superpowers')) '-WithSuperpowersPlugin left the plugin off'
    $script:grokHas = $false; Write-Fixture $config $off; & $run
    Assert ($script:entry.status -eq 'installed' -and (Test-UabsGrokPluginOn -GrokHome $providerHome -Name 'superpowers')) ('-WithSuperpowersPlugin did not install: ' + $script:entry.status)
  }
  Case 'A core server that is switched off is not asked to answer' {
    $env:USERPROFILE = Join-Path $fixture 'home'; $env:ANTIGRAVITY_HOME = $null
    $hermesConfig = Join-Path $fixture 'hermes\config.yaml'
    function Get-UabsHermesPaths { return @{ Home = (Split-Path $hermesConfig); Config = $hermesConfig } }
    $json = '{"mcpServers":{"context7":{"command":"npx"%OFF%},"toolbox":{"command":"uabs-toolbox"}}}'
    $toml = "[mcp_servers.%NAME%]`ncommand = `"npx`"`n%OFF%[mcp_servers.%NAME%.tools.x]`nenabled = false`n`n[mcp_servers.toolbox]`ncommand = `"uabs-toolbox`"`n"
    $step = [scriptblock]::Create((Get-Step '      foreach ($prov in $Providers) {' '      # The first provider runs alone' '$hsPlans = New-Object'))
    $SkipGrokMcp = $false; $coreMcp = @('context7', 'toolbox')
    $Providers = @('Claude', 'Codex', 'Grok', 'Kimi', 'Antigravity', 'Hermes')
    foreach ($off in $true, $false) {
      Write-Fixture (Join-Path $env:USERPROFILE '.claude.json') $json.Replace('%OFF%', '')
      Write-Fixture (Join-Path $env:USERPROFILE '.kimi-code\mcp.json') $json.Replace('%OFF%', $(if ($off) { ',"enabled":false' }))
      Write-Fixture (Join-Path $env:USERPROFILE '.gemini\config\mcp_config.json') $json.Replace('%OFF%', $(if ($off) { ',"disabled":true' }))
      Write-Fixture (Join-Path $env:USERPROFILE '.codex\config.toml') $toml.Replace('%NAME%', 'context7').Replace('%OFF%', $(if ($off) { "enabled = false`n" }))
      Write-Fixture (Join-Path $env:USERPROFILE '.grok\config.toml') $toml.Replace('%NAME%', '"context7"').Replace('%OFF%', $(if ($off) { "enabled = false # mine`n" }))
      Write-Fixture $hermesConfig ("mcp_servers:`n  context7:`n    command: npx`n" + $(if ($off) { "    enabled: 'false'`n" } else { "    sampling:`n      enabled: false`n" }) + "  toolbox:`n    command: uabs-toolbox`n")
      $hsPlans = New-Object System.Collections.Generic.List[object]; $script:said.Clear()
      & $step
      foreach ($prov in $Providers) {
        $asked = @($hsPlans | Where-Object { $_.Prov -eq $prov })[0].List
        $want = if ($off -and $prov -ne 'Claude') { 'toolbox' } else { 'context7,toolbox' }
        Assert ($asked -ceq $want) ("$prov is asked for $asked, expected $want")
      }
      Assert (@($script:said | Where-Object { $_ -like '*context7 is switched off*' }).Count -eq $(if ($off) { 5 } else { 0 })) ('said: ' + ($script:said -join ' | '))
    }
    # Parking a server takes every comment line above its table along, as removing it does.
    Write-Fixture (Join-Path $env:USERPROFILE '.grok\config.toml') "# not mine`n`n# one`n# two`n[mcp_servers.context7]`ncommand = `"npx`"`n`n# three`n# four`n[mcp_servers.toolbox]`ncommand = `"x`"`n"
    $parked = @(Get-UabsGlobalMcpEntries -Providers @('Grok') | Where-Object { $_.Id -eq 'context7' })[0].Block
    Assert ($parked.Contains('# one') -and $parked.Contains('# two') -and -not $parked.Contains('# three') -and -not $parked.Contains('# not mine')) ('parked: ' + $parked)
    # The check itself reads a quoted name and names an off server as off, not as missing.
    $probe = Join-Path $PackRoot 'TOOLS\Test-McpHandshake.ps1'
    Write-Fixture (Join-Path $env:USERPROFILE '.grok\config.toml') "[mcp_servers.`"context7`"]`ncommand = `"npx`"`nenabled = false`n"
    $text = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $probe -Provider Grok -Name context7 -RequireMatch 2>&1 | Out-String)
    Assert ($LASTEXITCODE -eq 1 -and $text -match 'Switched off in the Grok config, not tested: context7' -and $text -notmatch 'missing') $text
  }

  # ---- Hermes plugin bridge -------------------------------------------------
  $branch = [scriptblock]::Create("switch ('Hermes') {`n" + (Get-Step "      'Hermes' {" "      'Codex' {" 'function Invoke-UabsSkillDedupe') + "`n}")
  $providerHome = Join-Path $fixture 'hermes'
  $skillsDir = Join-Path $providerHome 'skills'
  $plugins = Join-Path $fixture 'plugins'
  $ids = @('canonical-skills', 'ponytail')
  $config = Join-Path $providerHome 'config.yaml'
  $configText = "plugins:`n  enabled: []`n"
  Write-Fixture $config $configText
  foreach ($id in $ids) {
    Write-Fixture (Join-Path $plugins "$id\plugin.yaml") "name: $id`n"
    Write-Fixture (Join-Path $plugins "$id\package.json") '{"version":"1.0.0"}'
    Write-Fixture (Join-Path $plugins "$id\skills\kept\SKILL.md") 'kept'
    Write-Fixture (Join-Path $plugins "$id\skills\dropped\SKILL.md") 'dropped'
  }
  $fakeHermes = Join-Path $fixture 'hermes.exe'
  Write-Fixture $fakeHermes ''
  $script:foundHermes = $fakeHermes
  # Only git is real here. A Hermes installed on this machine must stay out of
  # reach: off PATH, and refused by name if the branch ever asks for it.
  $env:PATH = (@($env:PATH -split ';' | Where-Object { $_ -and -not (Test-Path -Path ($_.TrimEnd('\') + '\hermes.*')) }) -join ';')
  if (Get-Command hermes -ErrorAction SilentlyContinue) { throw 'Fixture error: a real hermes is still on PATH.' }
  function Assert-Fake($Exe) { if ($Exe -ne 'git' -and $Exe -ne $fakeHermes) { throw "Fixture error: the branch would start $Exe" } }
  $realOutput = ${function:Get-UabsNativeOutput}
  function Get-UabsHermesExecutable { return $script:foundHermes }
  function Get-Process { return $null }
  function New-UabsPluginStateEntry { param($Status, $Reason) return @{ native = $false; status = $Status; reason = $Reason } }
  function Get-UabsNativeOutput {
    param($Exe, $CmdArgs)
    Assert-Fake $Exe
    if ($Exe -eq 'git') { return (& $realOutput -Exe $Exe -CmdArgs $CmdArgs) }
    if ($CmdArgs[0] -eq 'gateway') { return 'not running' }
    return (@(Get-ChildItem -LiteralPath (Join-Path $providerHome 'plugins') -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.Name }) -join "`n")
  }
  # The Hermes CLI installs a plugin by cloning the bridge and updates it by pulling.
  function Invoke-UabsNative {
    param($Exe, $ArgList)
    Assert-Fake $Exe
    $ErrorActionPreference = 'Continue'
    if ($Exe -eq 'git') { $null = & git @ArgList 2>&1; return ($LASTEXITCODE -eq 0) }
    $script:hermesCalls.Add($ArgList -join ' ')
    if ([IO.File]::ReadAllText($config) -match 'scan_on_install: false') { $script:scanOff++ }
    if ($ArgList[1] -eq 'install') { $null = & git clone $ArgList[2] (Join-Path $providerHome ('plugins\' + (Split-Path -Leaf $ArgList[2]))) 2>&1; return ($LASTEXITCODE -eq 0) }
    if ($ArgList[1] -eq 'update') { $null = & git -C (Join-Path $providerHome ('plugins\' + $ArgList[2])) pull 2>&1; return ($LASTEXITCODE -eq 0) }
    return $true
  }
  function Invoke-Branch {
    $script:hermesCalls = New-Object System.Collections.Generic.List[string]
    $script:scanOff = 0
    foreach ($bak in @([IO.Directory]::GetFiles($providerHome, 'config.yaml.bak-*'))) { [IO.File]::Delete($bak) }
    $script:pstate = @{ plugins = @{} }
    $pstate = $script:pstate
    & $branch 6>$null
  }
  function Count-ConfigBackups { return @([IO.Directory]::GetFiles($providerHome, 'config.yaml.bak-*')).Count }

  Case 'Hermes: no launcher found is a fallback, not an error' {
    $script:foundHermes = $null
    try { Invoke-Branch } finally { $script:foundHermes = $fakeHermes }
    foreach ($id in $ids) { Assert ($script:pstate.plugins[$id].status -eq 'fallback-skills') "$id has no fallback state" }
  }
  Case 'Hermes: the scanner is paused only while a plugin is installed' {
    Invoke-Branch
    foreach ($id in $ids) { Assert ($script:pstate.plugins[$id].status -eq 'installed') ("$id is " + $script:pstate.plugins[$id].status + ' ' + $script:pstate.plugins[$id].reason) }
    Assert ($script:scanOff -ge 2) 'the scanner was on during the install'
    Assert ([IO.File]::ReadAllText($config) -ceq $configText) 'the config was not put back'
    Assert ((Count-ConfigBackups) -eq 1) ('backups left: ' + (Count-ConfigBackups))
  }
  Case 'Hermes: current plugins leave the config alone' {
    $stamp = [IO.File]::GetLastWriteTimeUtc($config)
    Invoke-Branch
    foreach ($id in $ids) { Assert ($script:pstate.plugins[$id].status -eq 'already-native') ("$id is " + $script:pstate.plugins[$id].status) }
    Assert ([IO.File]::GetLastWriteTimeUtc($config) -eq $stamp) 'the config was rewritten'
    Assert ((Count-ConfigBackups) -eq 0) 'the config was backed up'
  }
  Case 'Hermes: a file the pack dropped leaves the bridge and the installed plugin' {
    foreach ($id in $ids) { [IO.Directory]::Delete((Join-Path $plugins "$id\skills\dropped"), $true) }
    Invoke-Branch
    foreach ($id in $ids) {
      $stage = Join-Path $env:LOCALAPPDATA "Ultimate-AI-Starter-Bundle\hermes-plugin-src\$id"
      Assert ([IO.Directory]::Exists((Join-Path $stage '.git'))) 'the bridge lost its repository'
      Assert ([IO.File]::Exists((Join-Path $stage 'skills\kept\SKILL.md'))) 'the bridge lost a current file'
      Assert (-not [IO.File]::Exists((Join-Path $stage 'skills\dropped\SKILL.md'))) 'the bridge still has the dropped file'
      Assert (-not [IO.File]::Exists((Join-Path $providerHome "plugins\$id\skills\dropped\SKILL.md"))) 'the installed plugin still has the dropped file'
    }
  }

  $env:PATH = $saved['PATH']

  # ---- State tools, lesson step, houseCARL archive --------------------------
  Case 'The state folder gets every tool with the module it needs' {
    $script:said.Clear()
    & ([scriptblock]::Create((Get-Step "try {`n  `$stateDir = " 'if (-not $ToolsOnly -and -not $SkipAppPaths)' '# ---------- State tools ----------')))
    Assert (-not $script:said.Count) ($script:said -join ' | ')
    foreach ($name in @('uabs.py', 'eyeproof.py', 'eyeproof_model.py', 'codex_models.py')) {
      Assert ([IO.File]::Exists((Join-Path $env:LOCALAPPDATA "Ultimate-AI-Starter-Bundle\tools\$name"))) "$name was not copied"
    }
  }
  Case 'The lesson folder step is in the time table' {
    $stateDir = Join-Path $fixture 'lesson-state'
    Write-Fixture (Join-Path $stateDir 'tools\lesson.py') 'raise SystemExit(0)'
    $script:UabsCallTimes.Clear()
    & ([scriptblock]::Create((Get-Step '$prevEapW = $ErrorActionPreference' '# A partial run must update')))
    Assert (@($script:UabsCallTimes | Where-Object { $_.command -like 'lesson.py init*' }).Count -eq 1) 'no timing was recorded'
  }
  Case 'Servers with a pinned commit are built before their entries are refreshed, never offline' {
    $step = [scriptblock]::Create((Get-Step "`$noInstall = @(if (`$Mode -eq 'BundledOnly')" '# Tool installers register their MCP server').TrimEnd().TrimEnd(',') + "`n)`n")
    $providers = @('Claude'); $told = @()
    $PackRoot = Join-Path $fixture 'pinned-pack'
    $catalog = '{"components":[{"id":"demo","install":"mcp-git-build","build_when_env":"UABS_TEST_NOT_SET"}]}' | ConvertFrom-Json
    $calls = Join-Path $fixture 'pinned-calls.txt'
    foreach ($exit in 0, 1) {
      Write-Fixture (Join-Path $PackRoot 'TOOLS\pinned_mcp.py') ("import sys`nopen(r'$calls', 'a').write(' '.join(sys.argv[1:]) + ';')`nprint('demo: npm is not installed')`nsys.exit($exit)`n")
      foreach ($Mode in 'BundledOnly', 'BundledFirst') { $script:said.Clear(); . $step; $told += (@($profileSteps[0].Args) -join ' ') -replace '^.*?(-NoInstall|$)', '$1' }
      Assert ($script:said.Count -eq $exit) ('said: ' + ($script:said -join ' | '))
    }
    Assert ($script:said[0] -like 'WARN*older entry stays*npm is not installed') $script:said[0]
    Assert ([IO.File]::ReadAllText($calls) -ceq '--due;--due;') ('calls: ' + [IO.File]::ReadAllText($calls))
    # What was not built is not tried again for every project; an offline run downloads nothing.
    Assert (($told -join '|') -ceq '-NoInstall *||-NoInstall *|-NoInstall demo') ('the profile step is told: ' + ($told -join '|'))
    Assert ($installer.IndexOf("'TOOLS\pinned_mcp.py'") -lt $installer.IndexOf("'Set-McpProfile -Repair'")) 'the entries are refreshed first'
  }
  Case 'The toolbox gets its server list, from the pack itself when Python fails' {
    $step = [scriptblock]::Create((Get-Step "try {`n  `$toolboxPython" '# Upstream watch: one scan now'))
    $PackRoot = Join-Path $fixture 'toolbox-pack'; $stateDir = Join-Path $fixture 'toolbox-state'
    New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
    Write-Fixture (Join-Path $PackRoot 'BUNDLED-TOOLS\PROFILES.json') '{"from":"pack"}'
    foreach ($exit in 0, 1) {
      Write-Fixture (Join-Path $PackRoot 'TOOLS\pinned_mcp.py') ("import sys`nassert sys.argv[1:] == ['--toolbox']`nopen(r'" + (Join-Path $stateDir 'toolbox-profiles.json') + "', 'w').write('tool')`nsys.exit($exit)`n")
      $script:said.Clear(); & $step
      Assert (-not $script:said.Count) ($script:said -join ' | ')
      Assert ([IO.File]::ReadAllText((Join-Path $stateDir 'toolbox-profiles.json')) -ceq @('tool', '{"from":"pack"}')[$exit]) "exit $exit"
    }
  }
  Case 'Moving a server out of the machine-wide configs leaves a server of the user alone' {
    . ([scriptblock]::Create((Get-Step 'function Remove-UabsGlobalMcpRegistration {' 'function Find-UabsBunExecutable')))
    $json = Join-Path $fixture 'own-claude.json'; $toml = Join-Path $fixture 'own-codex.toml'
    function Get-UabsMcpTargets { return @{ Claude = @{ Style = 'json'; Path = $json; Section = 'mcpServers' }; Codex = @{ Style = 'toml'; Path = $toml; Section = 'mcp_servers' } } }
    $mine = '{"mcpServers":{"playwright":{"command":"npx","args":["@playwright/mcp@latest"]},"housecarl":{"command":"node","args":["C:/mine/housecarl.js"]}}}'
    Write-Fixture $json $mine
    Write-Fixture $toml "[mcp_servers.playwright]`ncommand = `"docker`"`nargs = [`"run`", `"mcp/playwright`"]`n"
    $before = [IO.File]::ReadAllText($toml)
    $script:said.Clear()
    $moved = @(Remove-UabsGlobalMcpRegistration -Ids @('playwright-mcp', 'playwright', 'housecarl') -FromProviders @('Claude', 'Codex') 6>$null)
    Assert (-not $moved.Count -and -not $script:said.Count) ('reported as removed: ' + ($script:said -join ' | '))
    Assert ([IO.File]::ReadAllText($json) -ceq $mine -and [IO.File]::ReadAllText($toml) -ceq $before) 'a server of the user is gone'
    Write-Fixture $json '{"mcpServers":{"playwright-mcp":{"command":"npx","args":["-y","@playwright/mcp@0.0.83"]},"linear":{"url":"https://l.test"}}}'
    Write-Fixture $toml "[mcp_servers.housecarl]`ncommand = 'C:\tools\housecarl-mcp.exe'`nargs = []`n`n[mcp_servers.linear]`nurl = `"https://l.test`"`n"
    $moved = @(Remove-UabsGlobalMcpRegistration -Ids @('playwright-mcp', 'playwright', 'housecarl') -FromProviders @('Claude', 'Codex'))
    Assert ($moved.Count -eq 2) 'an old entry of the bundle stayed'
    Assert ([IO.File]::ReadAllText($json) -notmatch 'playwright' -and [IO.File]::ReadAllText($json) -match 'l\.test') 'the Claude config is wrong'
    Assert ([IO.File]::ReadAllText($toml) -notmatch 'housecarl' -and [IO.File]::ReadAllText($toml) -match 'l\.test') 'the Codex config is wrong'
  }
  Case 'The bundled houseCARL archive is handed over only when the Forge pins it' {
    $forge = Join-Path $fixture 'forge'; $zip = Join-Path $fixture 'houseCARL.zip'
    $pin = Join-Path $forge 'integrations\skyrim-pack\housecarl-pin.json'
    Write-Fixture $zip 'archive'
    Assert (-not (Test-UabsHouseCarlPin -Zip $zip -ForgeRoot $forge)) 'accepted without a pin file'
    Write-Fixture $pin ('{"sha256":"' + ('0' * 64) + '"}')
    Assert (-not (Test-UabsHouseCarlPin -Zip $zip -ForgeRoot $forge)) 'accepted another release'
    Write-Fixture $pin ('{"sha256":"' + (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant() + '"}')
    Assert (Test-UabsHouseCarlPin -Zip $zip -ForgeRoot $forge) 'refused the pinned release'
    Assert ($installer -match 'if \(Test-UabsHouseCarlPin -Zip \$hcZip -ForgeRoot \$forgeRoot\) \{ \$ownerArgs\+=@\(''-SourceZip'',\$hcZip\) \}') 'the installer does not ask'
  }
} finally {
  foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k], 'Process') }
  if (Test-Path -LiteralPath $fixture) {
    if (-not (Test-UabsPathWithin -Path $fixture -Root ([IO.Path]::GetTempPath()))) { throw 'Fixture cleanup escaped its temporary root.' }
    Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
  }
}
if ($script:failed) { throw "INSTALLER STEPS GATE: FAIL ($script:failed)" }
Write-Host 'INSTALLER STEPS GATE: PASS' -ForegroundColor Green
