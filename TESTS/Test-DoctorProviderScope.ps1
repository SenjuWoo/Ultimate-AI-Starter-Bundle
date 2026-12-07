<# Exercise the doctor's actual private-runtime hook inspection against real,
   disposable provider files. The full doctor is never run and no user settings
   or persistent environment variables are changed. #>
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
$doctorPath = Join-Path $PackRoot 'TOOLS\Test-Installed-State.ps1'
$doctorSource = [IO.File]::ReadAllText($doctorPath)
$tokens = $null; $parseErrors = $null
$doctorAst = [Management.Automation.Language.Parser]::ParseInput($doctorSource, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw 'The installed-state doctor does not parse.' }
$start = $null; $end = $null
foreach ($statement in $doctorAst.EndBlock.Statements) {
  if ($statement -is [Management.Automation.Language.AssignmentStatementAst] -and
      $statement.Left.Extent.Text -eq '$gateHookFiles') { $start = $statement.Extent.StartOffset }
  if ($null -ne $start -and $statement -is [Management.Automation.Language.ForEachStatementAst] -and
      $statement.Variable.VariablePath.UserPath -eq 'f' -and $statement.Condition.Extent.Text -eq '$gateHookFiles') {
    $end = $statement.Extent.EndOffset
    break
  }
}
if ($null -eq $start -or $null -eq $end) { throw 'Cannot locate the actual doctor hook inspection block.' }
$inspection = [scriptblock]::Create('param([string[]]$Providers, $catalog)' + [Environment]::NewLine + $doctorSource.Substring($start, $end - $start))
# The doctor's actual "registered machine-wide and in the toolbox" block: the
# $toolboxDuplicates assignment and the try statement that follows it.
$dupStart = $null; $dupEnd = $null
foreach ($statement in $doctorAst.EndBlock.Statements) {
  if ($null -eq $dupStart -and $statement -is [Management.Automation.Language.AssignmentStatementAst] -and
      $statement.Left.Extent.Text -eq '$toolboxDuplicates') { $dupStart = $statement.Extent.StartOffset; continue }
  if ($null -ne $dupStart -and $statement -is [Management.Automation.Language.TryStatementAst]) { $dupEnd = $statement.Extent.EndOffset; break }
}
if ($null -eq $dupStart -or $null -eq $dupEnd) { throw 'Cannot locate the doctor toolbox duplicate block.' }
$dupCheck = [scriptblock]::Create('param([string]$PackRoot, [string[]]$Providers)' + [Environment]::NewLine +
  $doctorSource.Substring($dupStart, $dupEnd - $dupStart) + [Environment]::NewLine + '$toolboxDuplicates')
. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-doctor-scope-' + [guid]::NewGuid().ToString('N'))
$allProviders = @('Claude','Codex','Grok','Kimi','Hermes','Antigravity')
$homeVariables = @{
  Claude='CLAUDE_CONFIG_DIR'; Codex='CODEX_HOME'; Grok='GROK_HOME'
  Kimi='KIMI_CODE_HOME'; Hermes='HERMES_HOME'; Antigravity='ANTIGRAVITY_HOME'
}
$environmentNames = @('USERPROFILE','LOCALAPPDATA','UABS_KEEP_GLOBAL_MCP','UABS_GH_READY','SKYRIM_FORGE_ROOT') + @($homeVariables.Values)
$savedEnvironment = @{}
foreach ($name in $environmentNames) { $savedEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$snapshots = @{}
$failures = @()
$caseCount = 0
function Err([string]$Message) { $script:hookErrors += $Message }
function Invoke-ScopeCase([string]$Name, [string[]]$Selected, [string[]]$ExpectedFiles, $Catalog) {
  $script:hookErrors = @()
  & $inspection -Providers $Selected -catalog $Catalog
  $script:caseCount++
  if ($script:hookErrors.Count -ne $ExpectedFiles.Count) {
    $script:failures += ($Name + ': expected ' + $ExpectedFiles.Count + ' selected hook errors, got ' + $script:hookErrors.Count)
    return
  }
  foreach ($expected in $ExpectedFiles) {
    if (-not @($script:hookErrors | Where-Object { $_.Contains('Bundle hooks in ' + $expected + ' run on ') }).Count) {
      $script:failures += ($Name + ': actual selected hook path was not inspected: ' + $expected)
    }
  }
}

try {
  $env:USERPROFILE = Join-Path $fixture 'profile'
  $env:LOCALAPPDATA = Join-Path $fixture 'local'
  $defaultHomes = @{
    Claude=(Join-Path $env:USERPROFILE '.claude'); Codex=(Join-Path $env:USERPROFILE '.codex')
    Grok=(Join-Path $env:USERPROFILE '.grok'); Kimi=(Join-Path $env:USERPROFILE '.kimi-code')
    Hermes=(Join-Path $env:LOCALAPPDATA 'hermes'); Antigravity=(Join-Path $env:USERPROFILE '.gemini\config')
  }
  $catalog = [pscustomobject]@{ providers = [pscustomobject]@{} }
  foreach ($provider in $allProviders) {
    $catalog.providers | Add-Member -MemberType NoteProperty -Name $provider -Value ([pscustomobject]@{
      home_env=$homeVariables[$provider]; home_default=$defaultHomes[$provider]
    })
  }
  foreach ($mode in @('default','custom')) {
    $hookFiles = @{}
    foreach ($provider in $allProviders) {
      $providerRoot = if ($mode -eq 'default') { $defaultHomes[$provider] } else { Join-Path $fixture ('custom homes [preserve]\' + $provider) }
      [Environment]::SetEnvironmentVariable($homeVariables[$provider], $providerRoot, 'Process')
      $relative = switch ($provider) {
        'Claude' { 'settings.json' } 'Grok' { 'hooks\ultimate-bundle.json' } 'Hermes' { 'config.yaml' }
      }
      if (-not $relative) { continue }
      $path = Join-Path $providerRoot $relative
      New-Item -ItemType Directory -Force -Path (Split-Path -Parent $path) | Out-Null
      $content = '# existing hook: C:\fixture\.cache\codex-runtimes\private\python.exe C:\fixture\completeness_gate.py'
      [IO.File]::WriteAllText($path, $content)
      $snapshots[$path] = $content
      $hookFiles[$provider] = $path
    }
    # Every subset, including each of the six single-provider selections and
    # the empty selection. Default files remain as traps during custom-home cases.
    for ($mask = 0; $mask -lt 64; $mask++) {
      $selected = @(); $expected = @()
      for ($bit = 0; $bit -lt $allProviders.Count; $bit++) {
        if ($mask -band (1 -shl $bit)) {
          $provider = $allProviders[$bit]
          $selected += $provider
          if ($hookFiles.ContainsKey($provider)) { $expected += $hookFiles[$provider] }
        }
      }
      Invoke-ScopeCase -Name ($mode + ' selection ' + $mask) -Selected $selected -ExpectedFiles $expected -Catalog $catalog
    }
  }
  # Selected custom homes can be healthy even when default homes contain old,
  # broken private-runtime hooks. Inspection is read-only in both cases.
  foreach ($provider in @('Claude','Grok','Hermes')) {
    $path = $hookFiles[$provider]
    $clean = '# existing hook: C:\SharedPython\python.exe C:\fixture\completeness_gate.py'
    [IO.File]::WriteAllText($path, $clean)
    $snapshots[$path] = $clean
  }
  Invoke-ScopeCase -Name 'healthy selected custom homes ignore broken defaults' -Selected $allProviders -ExpectedFiles @() -Catalog $catalog
  foreach ($path in $snapshots.Keys) {
    if ([IO.File]::ReadAllText($path) -cne $snapshots[$path]) { throw ('Doctor modified a provider hook file: ' + $path) }
  }

  # ---- A server registered machine-wide while the toolbox can start it ------
  # Sandboxed provider configs only: USERPROFILE and LOCALAPPDATA point into the
  # fixture, the opt-out and gh detection are pinned at Process scope.
  function Warn([string]$m) { $script:dupWarnings += $m }
  function Write-UabsOk([string]$m) { $script:dupOk += $m }
  $forgeRoot = Join-Path $fixture 'apps\Skyrim-Forge'
  $env:SKYRIM_FORGE_ROOT = $forgeRoot
  $env:UABS_GH_READY = '0'
  $targets = Get-UabsMcpTargets
  foreach ($prov in @($targets.Keys)) {
    if (-not $targets[$prov].Path) { continue }
    if (-not ([IO.Path]::GetFullPath($targets[$prov].Path)).StartsWith([IO.Path]::GetFullPath($fixture), [StringComparison]::OrdinalIgnoreCase)) {
      throw ('A provider config resolved outside the fixture: ' + $targets[$prov].Path)
    }
  }
  $claudeCfg = $targets['Claude'].Path
  $codexCfg = $targets['Codex'].Path
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $codexCfg), $env:LOCALAPPDATA | Out-Null
  $py = ($forgeRoot + '\.venv\Scripts\python.exe').Replace('\', '\\')
  $claudeText = @'
{
  "numStartups": 1,
  "mcpServers": {
    "context7": { "command": "npx", "args": ["-y", "@upstash/context7-mcp@4.9.7"] },
    "headroom": { "command": "C:\\fx\\headroom.exe", "args": ["mcp", "serve"] },
    "toolbox": { "command": "C:\\fx\\uabs-toolbox.exe", "args": [] },
    "github": { "command": "GH", "args": ["stdio", "--toolsets", "context,repos,pull_requests,actions,issues"] },
    "skyrim-forge": { "type": "stdio", "command": "PY", "args": ["-m", "skyrim_forge", "mcp"], "env": { "SECRET_X": "FAKE-SECRET" } },
    "sf-renamed": { "command": "C:/elsewhere/Skyrim-Forge/.venv/Scripts/python.exe", "args": ["-m", "skyrim_forge", "mcp"] },
    "serena": { "command": "C:\\fx\\serena.exe", "args": ["start-mcp-server"], "disabled": true },
    "rimworldforge": { "command": "C:\\fx\\RimWorldForge\\python.exe", "args": ["C:\\fx\\RimWorldForge\\mcp_server\\server.py"] },
    "robloxforge": { "command": "python", "args": ["C:\\fx\\RobloxForge\\mcp_server\\server.py"] },
    "my-docs": { "command": "node", "args": ["C:\\fx\\my-docs\\server.js"] }
  }
}
'@
  # github launches exactly what the github profile launches, so only the core rule keeps it out.
  $ghExe = (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\github-mcp-server\github-mcp-server.exe').Replace('\', '\\')
  $claudeText = $claudeText.Replace('"PY"', '"' + $py + '"').Replace('"GH"', '"' + $ghExe + '"')
  $codexText = @'
model = "x"

[mcp_servers.skyrim-forge]
command = "%SKYRIM_FORGE_ROOT%\\.venv\\Scripts\\python.exe"
args = ["-m", "skyrim_forge", "mcp"]
[mcp_servers.skyrim-forge.env]
SECRET_X = "FAKE-SECRET"

[mcp_servers.toolbox]
command = "uabs-toolbox"
args = []
'@
  [IO.File]::WriteAllText($claudeCfg, $claudeText)
  [IO.File]::WriteAllText($codexCfg, $codexText)
  $dupSelected = @('Claude','Codex','Grok','Kimi','Hermes','Antigravity')

  $env:UABS_KEEP_GLOBAL_MCP = 'none-x'
  $script:dupWarnings = @(); $script:dupOk = @()
  $rows = @(& $dupCheck -PackRoot $PackRoot -Providers $dupSelected)
  $caseCount++
  if ([IO.File]::ReadAllText($claudeCfg) -cne $claudeText -or [IO.File]::ReadAllText($codexCfg) -cne $codexText) {
    $failures += 'toolbox duplicates: the doctor modified a provider config'
  }
  $ids = @($rows | ForEach-Object { $_['provider'] + '/' + $_['id'] } | Sort-Object)
  if (($ids -join ',') -ne 'Claude/sf-renamed,Claude/skyrim-forge,Codex/skyrim-forge') {
    $failures += ('toolbox duplicates: expected Claude/sf-renamed,Claude/skyrim-forge,Codex/skyrim-forge, got ' + ($ids -join ',') + ' / ' + ($script:dupWarnings -join ' | '))
  }
  $line = 'Claude: skyrim-forge is registered machine-wide and in the toolbox; its tool list is sent with every chat. Park it: TOOLS\Set-McpProfile.ps1 -Park -Server skyrim-forge. Keep it: UABS_KEEP_GLOBAL_MCP=skyrim-forge'
  if ($script:dupWarnings -notcontains $line) { $failures += ('toolbox duplicates: warning line missing; got ' + ($script:dupWarnings -join ' | ')) }
  if ($script:dupWarnings.Count -ne 3) { $failures += ('toolbox duplicates: expected 3 warnings, got ' + $script:dupWarnings.Count) }
  if (@($script:dupWarnings | Where-Object { $_ -match 'context7|headroom|toolbox: |github|serena|rimworldforge|robloxforge|my-docs|FAKE-SECRET' }).Count) {
    $failures += ('toolbox duplicates: core, disabled, guard-rule, personal or secret text was reported: ' + ($script:dupWarnings -join ' | '))
  }
  $renamed = @($rows | Where-Object { $_['id'] -eq 'sf-renamed' })
  if (-not $renamed.Count -or $renamed[0]['matched_by'] -ne 'program' -or $renamed[0]['toolbox_id'] -ne 'skyrim-forge') {
    $failures += 'toolbox duplicates: a renamed registration was not matched by what it launches'
  }
  $json = @{ toolbox_duplicate_mcp = @($rows) } | ConvertTo-Json -Depth 8 | ConvertFrom-Json
  if (@($json.toolbox_duplicate_mcp).Count -ne 3 -or $json.toolbox_duplicate_mcp[0].provider -notin @('Claude','Codex')) { $failures += 'toolbox duplicates: JSON shape is wrong' }

  # The user's opt-out covers the server under any name it was registered with.
  $env:UABS_KEEP_GLOBAL_MCP = 'skyrim-forge'
  $script:dupWarnings = @(); $script:dupOk = @()
  $rows = @(& $dupCheck -PackRoot $PackRoot -Providers $dupSelected)
  $caseCount++
  if ($rows.Count -or $script:dupWarnings.Count) { $failures += ('toolbox duplicates: UABS_KEEP_GLOBAL_MCP was ignored: ' + ($script:dupWarnings -join ' | ')) }

  # github: core while gh is signed out or it is kept; the guard's leak (an error
  # elsewhere) while gh is signed in. Never a warning here in any of the three.
  foreach ($ghCase in @(@('1', 'none-x'), @('1', 'github'))) {
    $env:UABS_GH_READY = $ghCase[0]; $env:UABS_KEEP_GLOBAL_MCP = $ghCase[1]
    $script:dupWarnings = @(); $script:dupOk = @()
    $rows = @(& $dupCheck -PackRoot $PackRoot -Providers $dupSelected)
    $caseCount++
    if (@($script:dupWarnings | Where-Object { $_ -match 'github' }).Count) { $failures += ('toolbox duplicates: github was warned with gh-ready=' + $ghCase[0] + ' keep=' + $ghCase[1]) }
  }
  $env:UABS_GH_READY = '0'; $env:UABS_KEEP_GLOBAL_MCP = 'none-x'

  # Clean configs: an empty list, the OK line, and JSON writes [].
  [IO.File]::WriteAllText($claudeCfg, '{ "mcpServers": { "context7": { "command": "npx", "args": ["-y", "@upstash/context7-mcp@4.9.7"] } } }')
  [IO.File]::WriteAllText($codexCfg, "model = `"x`"`n")
  $script:dupWarnings = @(); $script:dupOk = @()
  $rows = @(& $dupCheck -PackRoot $PackRoot -Providers $dupSelected)
  $caseCount++
  if ($rows.Count -or $script:dupWarnings.Count -or -not $script:dupOk.Count) { $failures += 'toolbox duplicates: a clean machine was not reported clean' }
  $emptyJson = @{ toolbox_duplicate_mcp = @($rows) } | ConvertTo-Json -Depth 8
  if ($emptyJson -notmatch '"toolbox_duplicate_mcp":\s*\[\s*\]') { $failures += ('toolbox duplicates: an empty list is not [] in JSON: ' + $emptyJson) }
  if ([IO.File]::ReadAllText($claudeCfg) -notmatch 'context7' -or (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\parked-mcp.json'))) {
    $failures += 'toolbox duplicates: the check changed a config or parked something'
  }

  # Hermes default reader: a profile-scoped HERMES_HOME (exported by Hermes
  # desktop for everything it launches, including a doctor run from inside a
  # session) must not turn the active profile's servers into "default
  # profile" leaks the next install promises to park but never can (8.56.26).
  . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
  $hermesRoot = Join-Path $fixture 'hermesroot'
  $codeHome = Join-Path $hermesRoot 'profiles\code'
  New-Item -ItemType Directory -Force -Path $codeHome | Out-Null
  [IO.File]::WriteAllText((Join-Path $hermesRoot 'config.yaml'), "mcp_servers:`n  context7:`n    command: npx`n")
  [IO.File]::WriteAllText((Join-Path $codeHome 'config.yaml'), "mcp_servers:`n  rea:`n    command: rea`n  gimp-mcp:`n    command: gimp`n")
  $env:HERMES_HOME = $codeHome
  $entries = @(Get-UabsHermesDefaultEntries)
  $caseCount++
  $ids = @($entries | ForEach-Object { $_.Id })
  if ($ids -notcontains 'context7' -or $ids -contains 'rea' -or $ids -contains 'gimp-mcp') {
    $failures += ('hermes default reader: profile-scoped HERMES_HOME leaked active-profile servers as default: ' + ($ids -join ','))
  }
  $env:HERMES_HOME = $savedEnvironment['HERMES_HOME']
} finally {
  foreach ($name in $environmentNames) { [Environment]::SetEnvironmentVariable($name, $savedEnvironment[$name], 'Process') }
  $resolvedFixture = [IO.Path]::GetFullPath($fixture)
  $tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
  if (-not $resolvedFixture.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe fixture cleanup target.' }
  if (Test-Path -LiteralPath $resolvedFixture) { Remove-Item -LiteralPath $resolvedFixture -Recurse -Force }
}
if ($failures.Count) {
  throw ('DOCTOR PROVIDER SCOPE GATE: FAIL (' + $failures.Count + '/' + $caseCount + ')' + [Environment]::NewLine + (($failures | Select-Object -First 8) -join [Environment]::NewLine))
}
Write-Host ('DOCTOR PROVIDER SCOPE GATE: PASS (' + $caseCount + ' cases)') -ForegroundColor Green
