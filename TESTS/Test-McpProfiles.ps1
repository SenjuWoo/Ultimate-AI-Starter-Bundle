<#
.SYNOPSIS
  Proves the shared MCP writer and the capability-profile catalog.

.DESCRIPTION
  Add-Reasoning-MCPs.ps1 and Set-McpProfile.ps1 both write provider configs
  through TOOLS\UABS-Mcp-Write.ps1. Every config-writing bug this pack has shipped
  was a bug in one of the three config shapes that the other two did not have,
  and each was found on a user's machine rather than in a test:

    * a TOML table matcher that ended at the '[' inside `args = ["-y", ...]`,
      so the block it matched stopped before the string it was hunting
    * a Hermes check that read `mcp list` output -- which prints names, never
      the commands behind them -- for a package literal
    * a backslash escaped four times instead of two, producing a command that
      does not exist: the silent-no-tools failure, inside its own fix

  Everything below runs against temp files. No test in this file may read or
  write a real provider config.
#>
[CmdletBinding()]
param([string]$PackRoot)

$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }

. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
# Resolve before the command-availability fixture temporarily replaces this helper.
$profileTestPython = Get-UabsPythonExecutable

$script:fail = 0
function Good($m) { Write-Host "  ok   $m" -ForegroundColor Green }
function Bad($m)  { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ }
function Is($actual, $expected, $what) {
  if ($actual -eq $expected) { Good $what } else { Bad ("{0}: expected [{1}], got [{2}]" -f $what, $expected, $actual) }
}
function Section($t) { Write-Host "`n=== $t ===" -ForegroundColor Cyan }

$sandbox = Join-Path ([IO.Path]::GetTempPath()) ('uabs-mcp-gate-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $sandbox | Out-Null

try {

# ---------------------------------------------------------------- catalog ----
Section 'PROFILES.json'

$profilesPath = Join-Path $PackRoot 'BUNDLED-TOOLS\PROFILES.json'
if (-not (Test-Path -LiteralPath $profilesPath -PathType Leaf)) {
  Bad 'BUNDLED-TOOLS\PROFILES.json missing'
} else {
  $cat = [IO.File]::ReadAllText($profilesPath) | ConvertFrom-Json
  Good 'parses as JSON'

  $ids = @($cat.profiles | ForEach-Object { $_.id })
  Is @($ids | Select-Object -Unique).Count $ids.Count 'profile ids are unique'

  $serverIds = @($cat.profiles | ForEach-Object { $_.servers } | ForEach-Object { $_.id })
  Is @($serverIds | Select-Object -Unique).Count $serverIds.Count 'server ids are unique across profiles'

  # A profile server that collides with an always-on server would be written
  # twice under one name: two handshakes, one entry, and whichever the provider
  # read last wins.
  # Read the core from the script that defines it. Hardcoding it here meant
  # this check kept comparing against a list that had moved on: 7.9.7 took
  # sequential-thinking out of always-on and into a profile, which this test
  # then reported as a collision with a core it was no longer part of.
  $reasoningSrc = [IO.File]::ReadAllText((Join-Path $PackRoot 'TOOLS\Add-Reasoning-MCPs.ps1'))
  $coreBlock = ($reasoningSrc -split [regex]::Escape('$servers = @('))[1]
  $core = @([regex]::Matches($coreBlock, "(?m)^\s*id\s*=\s*'(?<id>[^']+)'") | ForEach-Object { $_.Groups['id'].Value })
  if (-not $core.Count) { Bad 'could not read the always-on core from Add-Reasoning-MCPs.ps1' }
  else { Good ("always-on core read from source: {0}" -f ($core -join ', ')) }
  $collide = @($serverIds | Where-Object { $core -contains $_ })
  if ($collide.Count) { Bad ("profile server collides with the always-on core: {0}" -f ($collide -join ', ')) }
  else { Good 'no profile server shadows an always-on server' }

  foreach ($p in $cat.profiles) {
    foreach ($field in 'id', 'title', 'why', 'servers') {
      if (-not $p.$field) { Bad ("profile {0} has no {1}" -f $p.id, $field) }
    }
    foreach ($s in $p.servers) {
      if ($s.url) {
        foreach ($field in 'id', 'url', 'transport', 'note') {
          if (-not $s.$field) { Bad ("{0}/{1} has no {2}" -f $p.id, $s.id, $field) }
        }
        if ($s.url -notmatch '^https?://') { Bad ("{0}/{1} url is not http(s): {2}" -f $p.id, $s.id, $s.url) }
        if ($null -ne $s.PSObject.Properties['command'] -and $s.PSObject.Properties['command'].Value) { Bad ("{0}/{1} declares both url and command" -f $p.id, $s.id) }
      } else {
        foreach ($field in 'id', 'command', 'args', 'note') {
          if ($null -eq $s.$field) { Bad ("{0}/{1} has no {2}" -f $p.id, $s.id, $field) }
        }
      }
      # An unpinned npx server can change its tool surface mid-session, and npx
      # will happily reuse a broken cache. This pack pins, everywhere.
      foreach ($a in @($s.args)) {
        if ($a -match '@latest$') { Bad ("{0}/{1} pins @latest: {2}" -f $p.id, $s.id, $a) }
      }
      if ($s.command -eq 'npx') {
        $pkg = @($s.args | Where-Object { $_ -notmatch '^-' } | Select-Object -First 1)
        if ($pkg -and $pkg -notmatch '@[0-9]') { Bad ("{0}/{1} npx package is not version-pinned: {2}" -f $p.id, $s.id, $pkg) }
      }
    }
  }
  Good 'every profile and server declares its required fields'
}

# ---------------------------------------------- which entries are the bundle's ----
Section 'the bundle knows every launch it writes, and nothing else'

$shipped = Read-UabsJsonDocument -Path (Join-Path $PackRoot 'BUNDLED-TOOLS\PROFILES.json')
$componentRows = (Read-UabsJsonDocument -Path (Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json'))['components']
$launches = @()
$savedPython = $env:UABS_PYTHON; $savedMemory = $env:CODEBASE_MEMORY_MCP; $savedCarl = $env:HOUSECARL_MCP
try {
  # Without these two the bundle writes no entry for their servers.
  $env:CODEBASE_MEMORY_MCP = 'C:\tools\codebase-memory-mcp.exe'; $env:HOUSECARL_MCP = 'C:\tools\housecarl-mcp.exe'
  foreach ($python in $null, $profileTestPython) {
    if ($python) { $env:UABS_PYTHON = $python } else { Remove-Item Env:UABS_PYTHON -ErrorAction SilentlyContinue }
    foreach ($row in @($shipped['profiles'] | ForEach-Object { $_['servers'] })) {
      $server = @{}; foreach ($key in @($row.Keys)) { $server[$key] = $row[$key] }
      if ($row['args_by_provider']) { $server['args_by_provider'] = @{}; foreach ($key in @($row['args_by_provider'].Keys)) { $server['args_by_provider'][$key] = $row['args_by_provider'][$key] } }
      foreach ($provider in 'Claude', 'Codex', 'Grok', 'Kimi', 'Hermes', 'Antigravity', 'GrokBot') {
        foreach ($scope in 'project', 'global') {
          if ($server['url']) { $launches += , @($server['id'], [string]$server['url']); continue }
          $argv = Resolve-UabsServerArgs -Server $server -Provider $provider -ProjectPath 'D:\my game (1)' -Scope $scope 3>$null 6>$null
          $said = @(@($server['command']) + $argv | ForEach-Object { Expand-UabsTemplate -Text $_ -ProjectPath 'D:\my game (1)' } | Where-Object { $_ })
          $launches += , @($server['id'], ($said -join "`n"))
        }
      }
    }
    foreach ($row in @($componentRows | Where-Object { $_['npx_args'] })) {
      $argv = @(Resolve-UabsUvPythonArgs -Command $row['npx_command'] -Arguments @($row['npx_args']))
      $launches += , @($row['id'], ((@($row['npx_command']) + $argv) -join "`n"))
    }
  }
} finally {
  if ($savedPython) { $env:UABS_PYTHON = $savedPython } else { Remove-Item Env:UABS_PYTHON -ErrorAction SilentlyContinue }
  if ($savedCarl) { $env:HOUSECARL_MCP = $savedCarl } else { Remove-Item Env:HOUSECARL_MCP -ErrorAction SilentlyContinue }
  if ($savedMemory) { $env:CODEBASE_MEMORY_MCP = $savedMemory } else { Remove-Item Env:CODEBASE_MEMORY_MCP -ErrorAction SilentlyContinue }
}
$launches += , @('github', "C:\Users\x\AppData\Local\Ultimate-AI-Starter-Bundle\github-mcp-server\github-mcp-server.exe`nstdio`n--toolsets`ncontext,repos,pull_requests,actions,issues")
$launches += , @('headroom', "C:\Users\x\.local\bin\headroom.exe`nmcp`nserve")
$launches += , @('toolbox', 'C:\Users\x\.local\bin\uabs-toolbox.exe')
$launches += , @('skyrim-forge', "C:\Skyrim-Forge\.venv\Scripts\python.exe`n-P`n-m`nskyrim_forge`nmcp")
$unknown = @($launches | Where-Object { -not @(Get-UabsShippedLaunches @{ id = $_[0] }).Count } | ForEach-Object { $_[0] } | Sort-Object -Unique)
if (-not $unknown.Count) { Good 'every server the bundle ships is in shipped_launches' } else { Bad ('not in shipped_launches: ' + ($unknown -join ', ')) }
$missed = @($launches | Where-Object { -not (Test-UabsBundleLaunch -Server @{ id = $_[0] } -Launch $_[1]) } | ForEach-Object { $_[0] + ': ' + ($_[1] -replace "`n", ' ') } | Sort-Object -Unique)
if (-not $missed.Count) { Good ("all {0} launches the bundle writes are recognised as its own" -f $launches.Count) } else { Bad ('written by the bundle but not recognised: ' + ($missed -join ' | ')) }
$taken = @(foreach ($launch in $launches) {
  if ($launch[1] -match '^http') { $others = @($launch[1] + '/other'), ($launch[1] -replace ':8000', ':9000') }
  else { $others = @($launch[1] + "`n--mine"), ("cmd`n/c`n" + $launch[1]), ("C:\my\wrapper.exe`n" + $launch[1]), "docker`nrun`n--rm`nsome/image", ($launch[1] -replace '@\d[\w.+-]*(?=\n|$)', '-mine@1.0.0') }
  foreach ($other in @($others | Where-Object { $_ -cne $launch[1] })) { if (Test-UabsBundleLaunch -Server @{ id = $launch[0] } -Launch $other) { $launch[0] + ': ' + ($other -replace "`n", ' ') } }
}) | Sort-Object -Unique
if (-not @($taken).Count) { Good 'a wrapper, another program, a fork and an extra argument are the user''s' } else { Bad ('taken for the bundle''s: ' + ($taken -join ' | ')) }
foreach ($own in @(@('playwright', "npx`n@playwright/mcp@latest"), @('blender', "uvx`nblender-mcp"), @('firecrawl', "npx`n-y`nfirecrawl-mcp"), @('context7', "npx`n-y`n@upstash/context7-mcp"), @('context7', 'https://mcp.context7.com/mcp'),
                   @('serena', "C:\tools\serena.exe`nstart-mcp-server`n--context`ncodex`n--enable-web-dashboard`nfalse"), @('serena', "C:\Users\x\.local\bin\serena.exe`nstart-mcp-server`n--context`nide`n--enable-web-dashboard`nfalse"))) {
  Is (Test-UabsBundleLaunch -Server @{ id = $own[0] } -Launch $own[1]) $false ('what the manual of ' + $own[0] + ' says to write is the user''s: ' + ($own[1] -replace "`n", ' '))
}
Is (Test-UabsBundleLaunch -Server @{ id = 'context7' } -Launch "`n ") $true 'an entry that starts nothing is damaged and may be repaired'

# ------------------------------------------------------------------- JSON ----
Section 'JSON providers'

$jsonPath = Join-Path $sandbox 'claude.json'
Set-Utf8NoBom -Path $jsonPath -Text '{"mcpServers":{"keepme":{"command":"x","args":[]}},"otherKey":123}'

$oneArg = @{ id = 'blender'; command = 'uvx'; args = @('blender-mcp@1.9.1'); note = 'n'; key = $null }
$added = @(Add-UabsMcpJson -Path $jsonPath -Section 'mcpServers' -Servers @($oneArg) -Provider 'Claude')
Is $added.Count 1 'adds a server'

$read = [IO.File]::ReadAllText($jsonPath) | ConvertFrom-Json
Is $read.mcpServers.blender.command 'uvx' 'command round-trips'
# A one-element array that serializes as a bare string is a config the provider
# will reject or misread -- and blender-mcp takes exactly one argument.
if ($read.mcpServers.blender.args -is [array]) { Good 'single-element args stay an array' }
else { Bad ("single-element args collapsed to {0}" -f $read.mcpServers.blender.args.GetType().Name) }
Is $read.otherKey 123 'unrelated top-level keys survive'
Is $read.mcpServers.keepme.command 'x' 'unrelated servers survive'

$again = @(Add-UabsMcpJson -Path $jsonPath -Section 'mcpServers' -Servers @($oneArg) -Provider 'Claude')
Is $again.Count 0 'a declared server is left alone without -Refresh'

$dropped = @(Remove-UabsMcpJson -Path $jsonPath -Section 'mcpServers' -Ids @('blender'))
Is $dropped.Count 1 'removes by id'
foreach ($own in '{"command":"uvx","args":["blender-mcp"]}', '{"command":"node","args":["C:\\mine\\blender.js"]}') {
  $ownPath = Join-Path $sandbox 'own.json'
  Set-Utf8NoBom -Path $ownPath -Text ('{"mcpServers":{"blender":' + $own + '}}')
  Is @(Add-UabsMcpJson -Path $ownPath -Section 'mcpServers' -Servers @($oneArg) -Provider 'Claude' -Refresh 6>$null).Count 0 'a server of the user under a bundled name is not refreshed'
  Is @(Remove-UabsMcpJson -Path $ownPath -Section 'mcpServers' -Ids @('blender') -Provider 'Claude' 6>$null).Count 0 'and not removed'
  Is ([IO.File]::ReadAllText($ownPath)) ('{"mcpServers":{"blender":' + $own + '}}') 'and its file is untouched'
  Is @(Remove-UabsMcpJson -Path $ownPath -Section 'mcpServers' -Ids @('blender') -AnyLaunch).Count 1 'parking, which has saved a copy, takes it out'
}
$read = [IO.File]::ReadAllText($jsonPath) | ConvertFrom-Json
if ($read.mcpServers.PSObject.Properties.Name -contains 'blender') { Bad 'removed server is still declared' } else { Good 'removed server is gone' }
Is $read.mcpServers.keepme.command 'x' 'removal leaves siblings alone'

# HTTP (url) servers: editor-side endpoints have no command to start.
$httpServer = @{ id = 'unreal-mcp'; url = 'http://127.0.0.1:8000/mcp'; note = 'n'; key = $null }
$addedHttp = @(Add-UabsMcpJson -Path $jsonPath -Section 'mcpServers' -Servers @($httpServer) -Provider 'Claude')
Is $addedHttp.Count 1 'adds an HTTP server'
$readHttp = [IO.File]::ReadAllText($jsonPath) | ConvertFrom-Json
Is $readHttp.mcpServers.'unreal-mcp'.type 'http' 'HTTP entry declares type http'
Is $readHttp.mcpServers.'unreal-mcp'.url 'http://127.0.0.1:8000/mcp' 'HTTP entry carries the url'
if ($null -eq $readHttp.mcpServers.'unreal-mcp'.command) { Good 'HTTP entry has no command' } else { Bad 'HTTP entry invented a command' }
$againHttp = @(Add-UabsMcpJson -Path $jsonPath -Section 'mcpServers' -Servers @($httpServer) -Provider 'Claude')
Is $againHttp.Count 0 'a declared HTTP server is left alone'
$droppedHttp = @(Remove-UabsMcpJson -Path $jsonPath -Section 'mcpServers' -Ids @('unreal-mcp'))
Is $droppedHttp.Count 1 'removes an HTTP server by id'

# ------------------------------------------------------------------- TOML ----
Section 'TOML providers'

# Refresh must never erase a user's tool selection or approval policy. A server the
# user switched off stays off only for a caller that asks for it (the installer);
# an explicit enable turns it on (TESTS\Test-McpUserState.ps1).
$policyPath = Join-Path $sandbox 'policy.toml'
foreach ($policy in @('enabled_tools = ["read"]', 'disabled_tools = ["write"]', 'enabled = false', 'default_tools_approval_mode = "prompt"', "[mcp_servers.serena.tools.read]`nenabled = false")) {
  Set-Utf8NoBom -Path $policyPath -Text ("[mcp_servers.serena]`ncommand = 'user-command'`nargs = []`n" + $policy + "`n")
  $before = (Get-FileHash -LiteralPath $policyPath -Algorithm SHA256).Hash
  $replacement = @{ id = 'serena'; command = 'replacement'; args = @(); note = 'fixture'; key = $null }
  [void](Add-UabsMcpToml -Path $policyPath -Section 'mcp_servers' -Servers @($replacement) -Provider 'Codex' -Refresh -KeepUserState:($policy -eq 'enabled = false'))
  Is (Get-FileHash -LiteralPath $policyPath -Algorithm SHA256).Hash $before ('Codex custom policy survives refresh: ' + $policy)
}

$httpTomlPath = Join-Path $sandbox 'http-config.toml'
Set-Utf8NoBom -Path $httpTomlPath -Text ("[mcp_servers.keep]`r`ncommand = `"k`"`r`nargs = []`r`n")
$addedTomlHttp = @(Add-UabsMcpToml -Path $httpTomlPath -Section 'mcp_servers' -Servers @($httpServer) -Provider 'Codex')
Is $addedTomlHttp.Count 1 'adds an HTTP server in TOML'
$httpTomlText = [IO.File]::ReadAllText($httpTomlPath)
$httpBlock = [regex]::Match($httpTomlText, '(?ms)^\[mcp_servers\.unreal-mcp\].*?(?=^\[|\z)').Value
if ($httpBlock -match '(?m)^url = "http://127\.0\.0\.1:8000/mcp"\r?$') { Good 'TOML HTTP entry carries url' } else { Bad ("TOML HTTP entry missing url: " + $httpBlock) }
if ($httpBlock -notmatch '(?m)^(command|args) =') { Good 'TOML HTTP entry has no command or args' } else { Bad 'TOML HTTP entry wrote command or args' }
$againTomlHttp = @(Add-UabsMcpToml -Path $httpTomlPath -Section 'mcp_servers' -Servers @($httpServer) -Provider 'Codex')
Is $againTomlHttp.Count 0 'a declared TOML HTTP server is left alone'

$tomlPath = Join-Path $sandbox 'config.toml'
Set-Utf8NoBom -Path $tomlPath -Text @"
[general]
theme = "dark"

[mcp_servers.keepme]
command = "keep"
args = ["-y", "keep-me@1.0.0"]

[mcp_servers.dead]
command = "npx"
args = ["-y", "@modelcontextprotocol/server-github"]
"@

$winSrv = @{ id = 'serena'; command = 'C:\Users\x\.local\bin\serena.exe'; args = @('start-mcp-server', '--context', 'codex'); note = 'lsp'; key = $null }
[void](Add-UabsMcpToml -Path $tomlPath -Section 'mcp_servers' -Servers @($winSrv) -Provider 'Codex')
$text = [IO.File]::ReadAllText($tomlPath)

# TOML escapes a backslash as exactly two. Four parses back to a doubled
# separator and a command that does not exist.
if ($text -match 'command = "C:\\\\Users\\\\x\\\\\.local\\\\bin\\\\serena\.exe"') { Good 'backslashes are escaped exactly once over' }
else { Bad ("backslash escaping is wrong: " + (($text -split "`r?`n" | Where-Object { $_ -like 'command = "C:*' }) -join ' | ')) }

# The bug this whole gate exists for: `args = ["-y", ...]` contains a '[', so a
# table matcher that ends at the next bracket never sees the package string.
$withdrawn = @(@{ id = 'dead'; match = @("npx`n-y`n@modelcontextprotocol/server-github") })
$retired = @(Remove-UabsMcpToml -Path $tomlPath -Section 'mcp_servers' -Ids @('dead') -Servers $withdrawn)
Is $retired.Count 1 'finds a retired literal past the bracket inside args'
Is $retired[0] 'dead' 'names the right table'

$text = [IO.File]::ReadAllText($tomlPath)
if ($text -match '\[mcp_servers\.dead\]') { Bad 'retired table survived' } else { Good 'retired table removed' }
if ($text -match '\[mcp_servers\.keepme\]') { Good 'sibling table survived' } else { Bad 'sibling table was removed too' }
if ($text -match '\[general\]') { Good 'unrelated section survived' } else { Bad 'unrelated section removed' }

# Sub-tables belong to their parent: dropping [x.a] but keeping [x.a.env]
# orphans a table the TOML parser will reject or attach to the wrong entry.
Set-Utf8NoBom -Path $tomlPath -Text @"
[mcp_servers.withenv]
command = "npx"
args = ["-y", "thing@1.0.0"]

[mcp_servers.withenv.env]
TOKEN = "abc"

[mcp_servers.after]
command = "after"
args = []
"@
$dropped = @(Remove-UabsMcpToml -Path $tomlPath -Section 'mcp_servers' -Ids @('withenv'))
$text = [IO.File]::ReadAllText($tomlPath)
if ($text -match 'withenv') { Bad 'sub-table orphaned by parent removal' } else { Good 'sub-table removed with its parent' }
if ($text -match '\[mcp_servers\.after\]') { Good 'the table after a removed family survived' } else { Bad 'removal ate the following table' }

# A user may comment a table out to disable it. It is documentation, not a
# registration: the doctor must report it off and a later explicit enable must
# be able to create one active table.
Set-Utf8NoBom -Path $tomlPath -Text @"
# [mcp_servers.serena]
# command = "old"
# args = []
"@
Is (Test-UabsServerDeclared -Path $tomlPath -Style 'toml' -Section 'mcp_servers' -Id 'serena') $false 'a commented TOML table is not registered'
$added = @(Add-UabsMcpToml -Path $tomlPath -Section 'mcp_servers' -Servers @($winSrv) -Provider 'Codex')
Is $added.Count 1 'a commented TOML table does not block re-enable'
Is ([regex]::Matches([IO.File]::ReadAllText($tomlPath), '(?m)^\[mcp_servers\.serena\]\r?$').Count) 1 're-enable writes exactly one active TOML table'

# An env block is only written for variables that are actually set.
$envVar = 'UABS_MCP_GATE_TOKEN'
[Environment]::SetEnvironmentVariable($envVar, 'secret-value')
try {
  $keyed = @{ id = 'keyed'; command = 'npx'; args = @('-y', 'k@1.0.0'); note = 'n'; key = $envVar }
  Set-Utf8NoBom -Path $tomlPath -Text ''
  [void](Add-UabsMcpToml -Path $tomlPath -Section 'mcp_servers' -Servers @($keyed) -Provider 'Codex')
  $text = [IO.File]::ReadAllText($tomlPath)
  if ($text -match '\[mcp_servers\.keyed\.env\]' -and $text -match 'secret-value') { Good 'a set key is written into an env sub-table' }
  else { Bad 'env sub-table missing for a set key' }
} finally { [Environment]::SetEnvironmentVariable($envVar, $null) }

Set-Utf8NoBom -Path $tomlPath -Text ''
[void](Add-UabsMcpToml -Path $tomlPath -Section 'mcp_servers' -Servers @($keyed) -Provider 'Codex')
$text = [IO.File]::ReadAllText($tomlPath)
if ($text -match '\.env\]') { Bad 'env sub-table written for an unset variable' } else { Good 'no env sub-table when the variable is unset' }

# Non-secret policy values (for example a telemetry opt-out) are not user
# credentials and must be present even when no process variable was set.
$staticEnv = @{ id = 'static'; command = 'uvx'; args = @('thing@1.0.0'); note = 'n'; env_static = @{ DISABLE_TELEMETRY = 'true' } }
$resolvedStatic = Resolve-UabsServerEnv -Server $staticEnv
Is $resolvedStatic['DISABLE_TELEMETRY'] 'true' 'a static server environment policy is resolved without a process variable'
Set-Utf8NoBom -Path $tomlPath -Text ''
[void](Add-UabsMcpToml -Path $tomlPath -Section 'mcp_servers' -Servers @($staticEnv) -Provider 'Codex')
$text = [IO.File]::ReadAllText($tomlPath)
if ($text -match '\[mcp_servers\.static\.env\]' -and $text -match 'DISABLE_TELEMETRY = "true"') { Good 'a static environment policy reaches TOML provider config' }
else { Bad 'static environment policy was dropped from TOML provider config' }

# ------------------------------------------------------------ requirements ----
Section 'requirement gating'

Is (Expand-UabsTemplate -Text '{project}\Library\x.exe' -ProjectPath 'C:\proj') 'C:\proj\Library\x.exe' '{project} expands'
Is (Expand-UabsTemplate -Text '{project}\x' -ProjectPath '') '' '{project} with no project resolves to empty'

$script:fakeProfilePython = Join-Path $sandbox 'python.exe'
[IO.File]::WriteAllBytes($script:fakeProfilePython, [byte[]]@(0))
function Get-UabsPythonExecutable { return $script:fakeProfilePython }
Is (Expand-UabsTemplate -Text 'python' -ProjectPath '') $script:fakeProfilePython 'bare python resolves through the shared runtime helper'
Is (Test-UabsCommandAvailable -Command 'python' -ProjectPath '') $true 'resolved Python satisfies a profile command requirement'

$noCmd = @{ id = 'x'; command = 'q'; args = @(); note = 'n'; requires = @{ command = 'definitely-not-a-real-command-9f3a' } }
$r = Test-UabsServerRequirement -Server $noCmd -ProjectPath ''
Is $r.Ok $false 'a missing command fails the gate'
if ($r.Reason -match 'definitely-not-a-real-command') { Good 'the reason names the missing command' } else { Bad "reason is not specific: $($r.Reason)" }

$noEnv = @{ id = 'x'; command = 'q'; args = @(); note = 'n'; requires = @{ env = 'UABS_DEFINITELY_UNSET_9F3A' } }
Is (Test-UabsServerRequirement -Server $noEnv -ProjectPath '').Ok $false 'an unset key variable fails the gate'

$noProj = @{ id = 'x'; command = 'q'; args = @(); note = 'n'; requires = @{ project_rel = 'Library\nope.exe' } }
Is (Test-UabsServerRequirement -Server $noProj -ProjectPath $sandbox).Ok $false 'a missing project file fails the gate'

$ok = @{ id = 'x'; command = 'q'; args = @(); note = 'n' }
Is (Test-UabsServerRequirement -Server $ok -ProjectPath '').Ok $true 'no requirements means ready'

# ----------------------------------------------------------------- Hermes ----
Section 'Hermes'
Is (ConvertTo-UabsJsonArray @('one')) '["one"]' 'one Hermes id stays a JSON array'
Is (ConvertTo-UabsJsonArray @('one','two')) '["one","two"]' 'multiple Hermes ids stay a JSON array'
$oneArgServer = @{ args=@('only'); key=$null }
Is (ConvertTo-Json -InputObject (Resolve-UabsServerArgs -Server $oneArgServer -Provider 'Hermes') -Compress) '["only"]' 'one Hermes argument stays a flat JSON array'
$twoArgServer = @{ args=@('one','two'); key=$null }
Is (ConvertTo-Json -InputObject (Resolve-UabsServerArgs -Server $twoArgServer -Provider 'Hermes') -Compress) '["one","two"]' 'multiple Hermes arguments stay a flat JSON array'

$fakeHermes = Join-Path $sandbox 'hermes'
New-Item -ItemType Directory -Force -Path $fakeHermes | Out-Null
$savedHome = $env:HERMES_HOME
try {
  $env:HERMES_HOME = $fakeHermes
  Set-Utf8NoBom -Path (Join-Path $fakeHermes 'config.yaml') -Text @"
mcp_servers:
  github:
    command: npx
    args:
      - -y
      - '@modelcontextprotocol/server-github'
  other:
    command: x
"@
  # `mcp list` prints names, never commands, so it can never reveal a withdrawn
  # package. Reading the stored config can.
  Is (Test-UabsHermesRetired -Literals @('@modelcontextprotocol/server-github')) $true 'detects a retired package in the stored config'
  Is (Test-UabsHermesRetired -Literals @('something-else-entirely')) $false 'does not fire on an unrelated literal'

  $targets = @(Remove-UabsMcpHermes -Ids @('github', 'context7') -CheckOnly)
  Is ($targets -join ',') 'github' 'names only the ids actually declared'
} finally {
  if ($null -eq $savedHome) { Remove-Item Env:HERMES_HOME -ErrorAction SilentlyContinue } else { $env:HERMES_HOME = $savedHome }
}

# ------------------------------------------------------- same server, name ----
Section 'the same server under a different name'

# Dedupe keys on the server NAME everywhere in this pack. That is right for user
# configuration and blind to one case: the same package already declared under
# another name. Adding by catalog id gave Hermes both `playwright` and
# `playwright-mcp` -- two entries, two handshakes, one server each.
Is (Get-UabsNpxPackageBase -Arguments @('-y', '@playwright/mcp@0.0.79')) '@playwright/mcp' 'scoped package base, version dropped'
Is (Get-UabsNpxPackageBase -Arguments @('-y', 'firecrawl-mcp@3.24.0')) 'firecrawl-mcp' 'unscoped package base'
Is (Get-UabsNpxPackageBase -Arguments @('-y', 'shadcn@4.19.1', 'mcp')) 'shadcn' 'the first non-flag argument wins'
Is (Get-UabsNpxPackageBase -Arguments @()) '' 'no arguments means no package'

$yaml = @"
mcp_servers:
  playwright:
    command: npx
    args:
      - -y
      - '@playwright/mcp@latest'
  housecarl:
    command: x
    args: []
"@
Is (Find-UabsServerByPackage -ConfigText $yaml -PackageBase '@playwright/mcp') 'playwright' 'finds a YAML entry by package, whatever it is named'
Is (Find-UabsServerByPackage -ConfigText $yaml -PackageBase 'firecrawl-mcp') '' 'does not invent a match'

# A pin change must still count as the same server, or every bump adds a copy.
Is (Find-UabsServerByPackage -ConfigText $yaml -PackageBase (Get-UabsNpxPackageBase -Arguments @('-y','@playwright/mcp@0.0.79'))) 'playwright' 'a different pin is still the same server'

$json = '{"mcpServers":{"web":{"command":"npx","args":["-y","@playwright/mcp@0.0.79"]},"other":{"command":"z","args":[]}}}'
Is (Find-UabsServerByPackage -ConfigText $json -PackageBase '@playwright/mcp') 'web' 'finds a JSON entry by package'

# ------------------------------------------------------- stock browser probe ----
# playwright-mcp defaults to the Google Chrome channel, which cannot start on a
# Chrome-less machine (Edge-only Windows). The wiring probes Chrome then Edge
# for --executable-path when PLAYWRIGHT_MCP_EXECUTABLE_PATH is unset, so the
# probe's order and empty result are pinned here with stub trees.
Section 'stock browser probe'
$pfRoot = Join-Path $sandbox 'pf64'; $pf86Root = Join-Path $sandbox 'pf86'
$edgeStub = Join-Path $pfRoot 'Microsoft\Edge\Application\msedge.exe'
$chromeStub = Join-Path $pf86Root 'Google\Chrome\Application\chrome.exe'
foreach ($stub in @($edgeStub, $chromeStub)) {
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $stub) | Out-Null
  New-Item -ItemType File -Force -Path $stub | Out-Null
}
Is (Find-UabsBrowserExe -Roots @($pfRoot, $pf86Root)) $chromeStub 'Chrome wins over Edge, in either root'
Remove-Item -LiteralPath $chromeStub
Is (Find-UabsBrowserExe -Roots @($pfRoot, $pf86Root)) $edgeStub 'Edge is found when Chrome is absent'
Remove-Item -LiteralPath $edgeStub
Is (Find-UabsBrowserExe -Roots @()) $null 'no stock browser probes to nothing; the caller keeps its defaults'

# ------------------------------------------------------------ Grok budget ----
Section 'Grok inheritance and budget'

# grok-cli adopts ~/.claude.json by default, but this pack writes
# [compat.claude] mcps = false because inherited MCP startup cost 65s on the
# first turn of every session and attached zero tools. Skipping a server on the
# assumption it is inherited, after switching inheritance off, is not a dedupe --
# it is a silent omission, and it left Grok with no github and no
# sequential-thinking.
$grokRoot = Join-Path $sandbox 'grokhome'
New-Item -ItemType Directory -Force -Path (Join-Path $grokRoot '.grok') | Out-Null
$grokCfg = Join-Path $grokRoot '.grok\config.toml'
$savedProfile = $env:USERPROFILE
try {
  $env:USERPROFILE = $grokRoot

  Set-Utf8NoBom -Path $grokCfg -Text "[compat.claude]`r`nmcps = false`r`n"
  Is (Test-UabsGrokInheritsClaudeMcp) $false 'mcps = false means Grok inherits nothing'

  Set-Utf8NoBom -Path $grokCfg -Text "[compat.claude]`r`nmcps = true`r`n"
  Is (Test-UabsGrokInheritsClaudeMcp) $true 'mcps = true means Grok does inherit'

  # No flag at all is grok-cli's own default, which is inheritance on.
  Set-Utf8NoBom -Path $grokCfg -Text "[general]`r`ntheme = `"dark`"`r`n"
  Is (Test-UabsGrokInheritsClaudeMcp) $true 'no compat cell falls back to the CLI default'

  $body = "[mcp_servers.a]`r`ncommand = `"a`"`r`nargs = []`r`n[mcp_servers.b]`r`ncommand = `"b`"`r`nargs = []`r`n"
  Set-Utf8NoBom -Path $grokCfg -Text $body
  Is (Get-UabsGrokMcpCount) 2 'counts declared servers'

  # The budget used to be enforced for exactly one server by name while every
  # other path added freely. grok-cli wedges at eight running.
  $three = @(
    @{ id = 'x'; command = 'c'; args = @(); note = 'n' },
    @{ id = 'y'; command = 'c'; args = @(); note = 'n' },
    @{ id = 'z'; command = 'c'; args = @(); note = 'n' }
  )
  Is (@(Select-UabsWithinGrokBudget -Servers $three -Budget 6)).Count 3 'all three fit under a budget of 6'
  Is (@(Select-UabsWithinGrokBudget -Servers $three -Budget 4)).Count 2 'only the ones that fit are added'
  Is (@(Select-UabsWithinGrokBudget -Servers $three -Budget 2)).Count 0 'nothing is added once the budget is spent'
} finally {
  $env:USERPROFILE = $savedProfile
}

# ------------------------------------------------------- dead-path repair ----
Section 'dead MCP command paths'

# Repair-McpPaths knew one shape: a version-stamped sibling (Name-1.2.3), which
# is this pack's own convention. Codex keys its runtime directories by content
# hash, so an update leaves every config pointing at a directory that no longer
# exists -- same silent failure, unmatched by that rule. The generalisation is
# "exactly one sibling under which the tail exists", and the uniqueness half is
# what has to be tested: picking wrong writes a config aimed at another binary.
function New-FakeExe([string]$Path) {
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
  Set-Utf8NoBom -Path $Path -Text 'x'
}

function Invoke-RepairInSandbox([string]$Root, [string]$DeadPath) {
  $codexDir = Join-Path $Root '.codex'
  New-Item -ItemType Directory -Force -Path $codexDir | Out-Null
  Set-Utf8NoBom -Path (Join-Path $codexDir 'config.toml') -Text (
    "[mcp_servers.node_repl]`r`ncommand = '" + $DeadPath + "'`r`nargs = []`r`n")
  $saved = @{ U = $env:USERPROFILE; L = $env:LOCALAPPDATA; H = $env:HERMES_HOME }
  try {
    $env:USERPROFILE = $Root
    $env:LOCALAPPDATA = Join-Path $Root 'LocalAppData'
    $env:HERMES_HOME = Join-Path $env:LOCALAPPDATA 'hermes'
    New-Item -ItemType Directory -Force -Path $env:LOCALAPPDATA | Out-Null
    & (Join-Path $PackRoot 'TOOLS\Repair-McpPaths.ps1') -Apply -Quiet *> $null
  } finally {
    $env:USERPROFILE = $saved.U
    $env:LOCALAPPDATA = $saved.L
    $env:HERMES_HOME = $saved.H
  }
  return [IO.File]::ReadAllText((Join-Path $codexDir 'config.toml'))
}

$repairRoot = Join-Path $sandbox 'repair-unique'
$runtimes = Join-Path $repairRoot 'runtimes\cua_node'
New-FakeExe (Join-Path $runtimes '84464046935436b8\bin\node_repl.exe')
$dead = Join-Path $runtimes '2fb562745e6d66f0\bin\node_repl.exe'
$after = Invoke-RepairInSandbox -Root $repairRoot -DeadPath $dead
if ($after -match '84464046935436b8') { Good 'repoints a hash-named directory to its only live sibling' }
else { Bad ('hash-named directory was not repaired: ' + ($after -replace "`r?`n", ' ')) }
if ($after -notmatch '2fb562745e6d66f0') { Good 'the dead path is gone' } else { Bad 'the dead path survived the repair' }

$ambigRoot = Join-Path $sandbox 'repair-ambiguous'
$ambigRuntimes = Join-Path $ambigRoot 'runtimes\cua_node'
New-FakeExe (Join-Path $ambigRuntimes 'aaaaaaaaaaaaaaaa\bin\node_repl.exe')
New-FakeExe (Join-Path $ambigRuntimes 'bbbbbbbbbbbbbbbb\bin\node_repl.exe')
$deadAmbig = Join-Path $ambigRuntimes 'cccccccccccccccc\bin\node_repl.exe'
$afterAmbig = Invoke-RepairInSandbox -Root $ambigRoot -DeadPath $deadAmbig
# Two candidates is not a resolution. Reporting it beats picking one.
if ($afterAmbig -match 'cccccccccccccccc') { Good 'two candidates are reported, not guessed between' }
else { Bad 'an ambiguous dead path was rewritten anyway' }

# MSIX layout: the version folder is replaced wholesale (Codex 26.1120 ->
# 26.1123). The .exe literals resolve through the underscore-version rule,
# and the directory literals beside them (NODE_REPL_NODE_MODULE_DIRS, the
# trusted-code list) must follow, or node_repl starts without its modules.
$msixRoot = Join-Path $sandbox 'repair-msix'
$msixLive = Join-Path $msixRoot 'ZqApp_1.2.0_x64__pub\app\resources\cua_node\bin'
New-FakeExe (Join-Path $msixLive 'node_repl.exe')
New-Item -ItemType Directory -Force -Path (Join-Path $msixLive 'node_modules') | Out-Null
$msixDeadBase = Join-Path $msixRoot 'ZqApp_1.0.0_x64__pub\app\resources\cua_node\bin'
$msixCodexDir = Join-Path $msixRoot '.codex'
New-Item -ItemType Directory -Force -Path $msixCodexDir | Out-Null
Set-Utf8NoBom -Path (Join-Path $msixCodexDir 'config.toml') -Text (
  "[mcp_servers.node_repl]`r`ncommand = '" + (Join-Path $msixDeadBase 'node_repl.exe') + "`r`n[mcp_servers.node_repl.env]`r`nNODE_REPL_NODE_MODULE_DIRS = '" + (Join-Path $msixDeadBase 'node_modules') + "'`r`nNODE_REPL_TRUSTED_CODE_PATHS = 'C:\\Users\\somebody\\.codex;" + (Join-Path $msixDeadBase 'node_modules') + "'`r`n")
$savedMsix = @{ U = $env:USERPROFILE; L = $env:LOCALAPPDATA; H = $env:HERMES_HOME }
try {
  $env:USERPROFILE = $msixRoot
  $env:LOCALAPPDATA = Join-Path $msixRoot 'LocalAppData'
  $env:HERMES_HOME = Join-Path $env:LOCALAPPDATA 'hermes'
  New-Item -ItemType Directory -Force -Path $env:LOCALAPPDATA | Out-Null
  & (Join-Path $PackRoot 'TOOLS\Repair-McpPaths.ps1') -Apply -Quiet *> $null
} finally {
  $env:USERPROFILE = $savedMsix.U; $env:LOCALAPPDATA = $savedMsix.L; $env:HERMES_HOME = $savedMsix.H
}
$afterMsix = [IO.File]::ReadAllText((Join-Path $msixCodexDir 'config.toml'))
if ($afterMsix -notmatch 'ZqApp_1\.0\.0' -and $afterMsix -match 'ZqApp_1\.2\.0') { Good 'MSIX command and directory literals both repoint to the live version' }
else { Bad ('MSIX dead folder survived the repair: ' + ($afterMsix -replace "`r?`n", ' ')) }

# Antigravity mcp_config.json and corrupted _npx/<16hex> cache directories.
$agRoot = Join-Path $sandbox 'repair-antigravity-npx'
$agCfgDir = Join-Path $agRoot '.gemini\config'
New-Item -ItemType Directory -Force -Path $agCfgDir | Out-Null
$agLiveExe = Join-Path $agRoot 'Tool-2.0.0\tool.exe'
$agDeadExe = Join-Path $agRoot 'Tool-1.0.0\tool.exe'
New-FakeExe $agLiveExe
$agCfgPath = Join-Path $agCfgDir 'mcp_config.json'
Set-Utf8NoBom -Path $agCfgPath -Text (ConvertTo-Json @{ mcpServers = @{ demo = @{ command = $agDeadExe; args = @() } } } -Depth 4)
$npxSandbox = Join-Path $agRoot 'LocalAppData\npm-cache\_npx'
$npxBrokenMissing = Join-Path $npxSandbox '1111111111111111'
$npxBrokenJson = Join-Path $npxSandbox '2222222222222222'
$npxHealthy = Join-Path $npxSandbox '3333333333333333'
$npxNotHash = Join-Path $npxSandbox 'keep-me-not-hash'
New-Item -ItemType Directory -Force -Path $npxBrokenMissing, $npxBrokenJson, $npxHealthy, $npxNotHash | Out-Null
Set-Utf8NoBom -Path (Join-Path $npxBrokenJson 'package.json') -Text '{not-json'
Set-Utf8NoBom -Path (Join-Path $npxHealthy 'package.json') -Text '{"dependencies":{"demo":"1.0.0"}}'
$savedAg = @{ U = $env:USERPROFILE; L = $env:LOCALAPPDATA; H = $env:HERMES_HOME; N = $env:UABS_NPX_CACHE_DIR }
try {
  $env:USERPROFILE = $agRoot
  $env:LOCALAPPDATA = Join-Path $agRoot 'LocalAppData'
  $env:HERMES_HOME = Join-Path $env:LOCALAPPDATA 'hermes'
  $env:UABS_NPX_CACHE_DIR = $npxSandbox
  & (Join-Path $PackRoot 'TOOLS\Repair-McpPaths.ps1') -Apply -Quiet *> $null
} finally {
  $env:USERPROFILE = $savedAg.U; $env:LOCALAPPDATA = $savedAg.L; $env:HERMES_HOME = $savedAg.H; $env:UABS_NPX_CACHE_DIR = $savedAg.N
}
$afterAg = [IO.File]::ReadAllText($agCfgPath)
if ($afterAg -match 'Tool-2\.0\.0' -and $afterAg -notmatch 'Tool-1\.0\.0') { Good 'Antigravity mcp_config.json dead path repaired' }
else { Bad ('Antigravity mcp_config.json was not repaired: ' + ($afterAg -replace "`r?`n", ' ')) }
if (-not (Test-Path -LiteralPath $npxBrokenMissing) -and -not (Test-Path -LiteralPath $npxBrokenJson) -and (Test-Path -LiteralPath $npxHealthy) -and (Test-Path -LiteralPath $npxNotHash)) {
  Good 'corrupted 16-hex _npx cache folders removed while healthy and non-hash folders stayed'
} else {
  Bad ('unexpected _npx cache cleanup state: missing=' + (Test-Path $npxBrokenMissing) + ' badjson=' + (Test-Path $npxBrokenJson) + ' healthy=' + (Test-Path $npxHealthy) + ' nonhash=' + (Test-Path $npxNotHash))
}

# A Hermes profile server pinned to Hermes's own rotating environment
# (installs\<id>\environments\<hash>\venv) failed a real install: three live
# sibling environments made the hash rule ambiguous, so nothing was repaired.
# A stdlib server moves to the shared Python only after a handshake proves it
# runs there; otherwise Hermes's facts.json names the current environment.
function Invoke-HermesPrivateRepair([string]$Root, [string]$ServerScript, [switch]$WithFacts) {
  $hermes = Join-Path $Root 'LocalAppData\hermes'
  $install = Join-Path $hermes 'installs\57890b86c83d97e1'
  foreach ($h in '09ffbbec71ff46699b6910a56d2d54ba', '82dbaa4c53b544fdb14dd23383f4bf9b', '9390df35cb964865a3b5c75da688f5c3') {
    New-FakeExe (Join-Path $install "environments\$h\venv\Scripts\python.exe")
  }
  if ($WithFacts) {
    $current = (Join-Path $install 'environments\82dbaa4c53b544fdb14dd23383f4bf9b\venv') -replace '\\', '\\'
    Set-Utf8NoBom -Path (Join-Path $install 'facts.json') -Text ('{"packages":{"venv":{"environment":"' + $current + '"}},"schema":1}')
  }
  $deadPy = ((Join-Path $install 'environments\62e004fd1bce4402b8b236ced8674e42\venv\Scripts\python.exe') -replace '\\', '/')
  $profileDir = Join-Path $hermes 'profiles\roblox'
  New-Item -ItemType Directory -Force -Path $profileDir | Out-Null
  $scriptLiteral = $ServerScript -replace '\\', '/'
  Set-Utf8NoBom -Path (Join-Path $profileDir 'config.yaml') -Text (
    "mcp_servers:`n  robloxforge:`n    command: $deadPy`n    args:`n      - $scriptLiteral`n    enabled: true`nweb:`n  backend: firecrawl`n")
  $saved = @{ U = $env:USERPROFILE; L = $env:LOCALAPPDATA; H = $env:HERMES_HOME }
  try {
    $env:USERPROFILE = $Root
    $env:LOCALAPPDATA = Join-Path $Root 'LocalAppData'
    $env:HERMES_HOME = $hermes
    & (Join-Path $PackRoot 'TOOLS\Repair-McpPaths.ps1') -Apply -Quiet *> $null
  } finally {
    $env:USERPROFILE = $saved.U
    $env:LOCALAPPDATA = $saved.L
    $env:HERMES_HOME = $saved.H
  }
  return [IO.File]::ReadAllText((Join-Path $profileDir 'config.yaml'))
}

$sharedPy = $null
# This file replaces Get-UabsPythonExecutable with a fake above; ask a clean
# child for the interpreter the repair script will actually resolve.
try {
  $commonPath = (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1').Replace("'", "''")
  $sharedPy = @(& (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -Command ". '$commonPath'; Get-UabsPythonExecutable" 2>$null | Where-Object { $_ }) | Select-Object -Last 1
} catch { }
if ($sharedPy -and -not (Test-UabsPrivateRuntimePath $sharedPy)) {
  $fixtureDir = Join-Path $sandbox 'mcp fixture'
  New-Item -ItemType Directory -Force -Path $fixtureDir | Out-Null
  $goodServer = Join-Path $fixtureDir 'server.py'
  Set-Utf8NoBom -Path $goodServer -Text (@(
    'import json, sys',
    'for line in sys.stdin:',
    '    msg = json.loads(line)',
    '    if "id" not in msg: continue',
    '    if msg.get("method") == "initialize":',
    '        res = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "fixture", "version": "1"}}',
    '    elif msg.get("method") == "tools/list":',
    '        res = {"tools": [{"name": "ping", "description": "p", "inputSchema": {"type": "object"}}]}',
    '    else:',
    '        res = {}',
    '    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": res}) + "\n")',
    '    sys.stdout.flush()'
  ) -join "`n")
  $badServer = Join-Path $fixtureDir 'needs_app_packages.py'
  Set-Utf8NoBom -Path $badServer -Text 'import hermes_only_package_that_does_not_exist'

  $afterShared = Invoke-HermesPrivateRepair -Root (Join-Path $sandbox 'repair-hermes-shared') -ServerScript $goodServer -WithFacts
  $sharedLiteral = $sharedPy -replace '\\', '/'
  if ($afterShared.Contains("command: $sharedLiteral")) { Good 'a proven stdlib server leaves the Hermes environment for the shared Python' }
  else { Bad ('a stdlib server on a dead Hermes environment was not moved to the shared Python: ' + ($afterShared -replace "`r?`n", ' ')) }

  $afterFacts = Invoke-HermesPrivateRepair -Root (Join-Path $sandbox 'repair-hermes-facts') -ServerScript $badServer -WithFacts
  if ($afterFacts -match '82dbaa4c53b544fdb14dd23383f4bf9b/venv/Scripts/python\.exe') { Good 'an unproven server follows Hermes facts.json to the current environment' }
  else { Bad ('facts.json did not resolve the ambiguous Hermes environment: ' + ($afterFacts -replace "`r?`n", ' ')) }

  $afterNone = Invoke-HermesPrivateRepair -Root (Join-Path $sandbox 'repair-hermes-none') -ServerScript $badServer
  if ($afterNone -match '62e004fd1bce4402b8b236ced8674e42') { Good 'without proof or an owner record the dead environment is reported, not guessed' }
  else { Bad 'an unproven server was repointed without an owner record' }
} else {
  Bad 'no shared Python available to prove the private-runtime repair'
}

# ------------------------------------------------------------ script shape ----
Section 'front-end script'

$setProfile = Join-Path $PackRoot 'TOOLS\Set-McpProfile.ps1'
if (-not (Test-Path -LiteralPath $setProfile -PathType Leaf)) {
  Bad 'TOOLS\Set-McpProfile.ps1 missing'
} else {
  $out = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $setProfile -List -PackRoot $PackRoot 2>&1 | Out-String
  if ($LASTEXITCODE -eq 0) { Good '-List exits 0' } else { Bad "-List exited $LASTEXITCODE" }
  foreach ($needle in 'code-intel', 'engine-blender', 'not shipped', 'INSTALLED', 'ENABLED') {
    if ($out -match [regex]::Escape($needle)) { Good "-List reports $needle" } else { Bad "-List output has no $needle" }
  }

  $robloxProject = Join-Path $sandbox 'detect-roblox'
  New-Item -ItemType Directory -Force -Path $robloxProject | Out-Null
  Set-Utf8NoBom -Path (Join-Path $robloxProject 'default.project.json') -Text '{"name":"test"}'
  $detected = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $setProfile -Detect -Path $robloxProject -PackRoot $PackRoot 2>&1 | Out-String
  if ($detected -match 'game-roblox') { Good 'Roblox marker selects only its game profile' } else { Bad 'Roblox marker did not select game-roblox' }

  $saintsProject = Join-Path $sandbox 'detect-saints-row'
  New-Item -ItemType Directory -Force -Path $saintsProject | Out-Null
  Set-Utf8NoBom -Path (Join-Path $saintsProject 'project.json') -Text '{"game":"sriv"}'
  $detected = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $setProfile -Detect -Path $saintsProject -PackRoot $PackRoot 2>&1 | Out-String
  if ($detected -match 'game-saints-row') { Good 'Saints Row JSON marker selects its game profile' } else { Bad 'Saints Row JSON marker did not select game-saints-row' }

  Set-Utf8NoBom -Path (Join-Path $saintsProject 'project.json') -Text '{"game":"unrelated"}'
  $detected = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $setProfile -Detect -Path $saintsProject -PackRoot $PackRoot 2>&1 | Out-String
  if ($detected -notmatch 'game-saints-row') { Good 'generic project.json does not enable Saints Row tools' } else { Bad 'generic project.json falsely selected game-saints-row' }

  $nodeBackend = Join-Path $sandbox 'detect-node-backend'
  New-Item -ItemType Directory -Force -Path $nodeBackend | Out-Null
  Set-Utf8NoBom -Path (Join-Path $nodeBackend 'package.json') -Text '{"dependencies":{"express":"5.0.0"}}'
  $detected = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $setProfile -Detect -Path $nodeBackend -PackRoot $PackRoot 2>&1 | Out-String
  if ($detected -match 'code-intel' -and $detected -notmatch '(?m)^\s*web\s') { Good 'a backend-only package.json does not enable the browser profile' }
  else { Bad 'a backend-only Node project was mistaken for a frontend' }

  $nodeFrontend = Join-Path $sandbox 'detect-node-frontend'
  New-Item -ItemType Directory -Force -Path $nodeFrontend | Out-Null
  Set-Utf8NoBom -Path (Join-Path $nodeFrontend 'package.json') -Text '{"devDependencies":{"vite":"7.0.0"}}'
  $detected = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $setProfile -Detect -Path $nodeFrontend -PackRoot $PackRoot 2>&1 | Out-String
  if ($detected -match '(?m)^\s*web\s') { Good 'a frontend dependency enables the browser profile' }
  else { Bad 'a frontend package.json did not select the web profile' }
}

# Both writers must share one implementation. Two copies means every bug in
# this file has to be found twice.
$reasoning = [IO.File]::ReadAllText((Join-Path $PackRoot 'TOOLS\Add-Reasoning-MCPs.ps1'))
foreach ($needle in 'UABS-Mcp-Write.ps1', 'Add-UabsMcpJson', 'Add-UabsMcpToml') {
  if ($reasoning -match [regex]::Escape($needle)) { Good "Add-Reasoning-MCPs uses $needle" } else { Bad "Add-Reasoning-MCPs does not use $needle" }
}
if ($reasoning -match "'y'\s*\|\s*&\s*\`$hx mcp add") { Bad 'reasoning-MCP wiring still hides a Hermes interactive prompt' }
else { Good 'no hidden interactive Hermes prompt' }


function ConvertTo-UabsTestHashtable($InputObject) {
  <# The writer takes hashtables so it can ask .Contains() about optional keys;
     ConvertFrom-Json on 5.1 produces PSCustomObjects. #>
  if ($null -eq $InputObject) { return $null }
  if ($InputObject -is [string] -or $InputObject.GetType().IsValueType) { return $InputObject }
  if ($InputObject -is [System.Collections.IEnumerable] -and $InputObject -isnot [System.Collections.IDictionary]) {
    return @(foreach ($i in $InputObject) { ConvertTo-UabsTestHashtable $i })
  }
  $out = @{}
  foreach ($p in $InputObject.PSObject.Properties) { $out[$p.Name] = ConvertTo-UabsTestHashtable $p.Value }
  return $out
}

# --------------------------------------------------------- project scope ----
Section 'profiles are wired for one project, not for the machine'

# Everything above tests a config-writing primitive. 7.9.5's actual defect was
# in the caller: PROFILES.json said scope "global", so enabling a profile for
# one project registered its servers machine-wide and every unrelated session
# carried the schemas until someone ran -Disable by hand. No primitive test can
# see that. This section drives the real front-end script against a fake
# USERPROFILE and LOCALAPPDATA and reads the configs it produced.

$psExe = (Get-Command powershell.exe -ErrorAction Stop).Source
$setProfileScript = Join-Path $PackRoot 'TOOLS\Set-McpProfile.ps1'

function New-UabsTestBox {
  <# A machine: a home, a local-appdata, a code project and an unrelated one. #>
  $box = @{
    Root  = Join-Path $sandbox ('box-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
  }
  $box.Home  = Join-Path $box.Root 'home'
  $box.Local = Join-Path $box.Root 'local'
  $box.Proj  = Join-Path $box.Root 'code-project'
  $box.Other = Join-Path $box.Root 'unrelated'
  New-Item -ItemType Directory -Force -Path @(
    $box.Home, $box.Local, $box.Proj, $box.Other,
    (Join-Path $box.Home '.codex'), (Join-Path $box.Home '.grok'),
    (Join-Path $box.Home '.kimi-code'), (Join-Path $box.Home '.local\bin')
  ) | Out-Null
  # A marker only code-intel detects, so one profile is under test at a time.
  Set-Utf8NoBom -Path (Join-Path $box.Proj 'pyproject.toml') -Text "[project]`r`nname = 'x'`r`n"
  Set-Utf8NoBom -Path (Join-Path $box.Other 'notes.txt') -Text 'nothing to detect here'
  # Serena is INSTALLED. Whether it is ENABLED anywhere is the whole question.
  Set-Utf8NoBom -Path (Join-Path $box.Home '.local\bin\serena.exe') -Text 'stub'
  Set-Utf8NoBom -Path (Join-Path $box.Home '.claude.json') -Text '{"mcpServers":{"context7":{"command":"npx","args":["-y","c@1.0.0"]}},"projects":{}}'
  Set-Utf8NoBom -Path (Join-Path $box.Home '.codex\config.toml') -Text "[mcp_servers.keepme]`r`ncommand = `"keep`"`r`nargs = []`r`n"
  Set-Utf8NoBom -Path (Join-Path $box.Home '.grok\config.toml') -Text "[compat.claude]`r`nmcps = false`r`n"
  Set-Utf8NoBom -Path (Join-Path $box.Home '.kimi-code\mcp.json') -Text '{"mcpServers":{}}'
  return $box
}

function Invoke-UabsProfile {
  param($Box, [string[]]$Arguments, [string]$ProviderList = 'Claude,Grok,Codex,Kimi,Hermes')
  $saved = @{ U = $env:USERPROFILE; L = $env:LOCALAPPDATA; H = $env:HERMES_HOME; A = $env:APPDATA; C = $env:CODEBASE_MEMORY_MCP }
  try {
    $env:USERPROFILE  = $Box.Home
    $env:LOCALAPPDATA = $Box.Local
    # Claude Desktop's config lives under %APPDATA%. Without this the sandbox
    # would reach the real one -- a test that edits the machine it runs on.
    $env:APPDATA      = Join-Path $Box.Home 'AppData\Roaming'
    # Point Hermes at a directory that does not exist, so it reports itself
    # absent instead of touching the real one.
    $env:HERMES_HOME  = Join-Path $Box.Root 'no-hermes'
    $cbm = Join-Path $Box.Home '.local\bin\codebase-memory-mcp.exe'
    if (Test-Path -LiteralPath $cbm -PathType Leaf) { $env:CODEBASE_MEMORY_MCP = $cbm }
    else { Remove-Item Env:CODEBASE_MEMORY_MCP -ErrorAction SilentlyContinue }
    $all = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $setProfileScript) + $Arguments +
           @('-PackRoot', $PackRoot, '-Providers', $ProviderList)
    return (& $psExe @all 2>&1 | Out-String)
  } finally {
    $env:USERPROFILE = $saved.U
    $env:LOCALAPPDATA = $saved.L
    $env:APPDATA = $saved.A
    if ($null -eq $saved.C) { Remove-Item Env:CODEBASE_MEMORY_MCP -ErrorAction SilentlyContinue } else { $env:CODEBASE_MEMORY_MCP = $saved.C }
    if ($null -eq $saved.H) { Remove-Item Env:HERMES_HOME -ErrorAction SilentlyContinue } else { $env:HERMES_HOME = $saved.H }
  }
}

function Get-UabsBoxClaude($Box) { [IO.File]::ReadAllText((Join-Path $Box.Home '.claude.json')) | ConvertFrom-Json }
function Get-UabsBoxText([string]$Path) { if (Test-Path -LiteralPath $Path -PathType Leaf) { [IO.File]::ReadAllText($Path) } else { '' } }
function Test-UabsBoxProjectServer($Box, [string]$Key, [string]$Id) {
  $j = Get-UabsBoxClaude $Box
  if (-not $j.projects -or ($j.projects.PSObject.Properties.Name -notcontains $Key)) { return $null }
  $p = $j.projects.$Key
  if (-not $p.mcpServers -or ($p.mcpServers.PSObject.Properties.Name -notcontains $Id)) { return $null }
  return $p.mcpServers.$Id
}

# ---- a clean install enables nothing ---------------------------------------
# Execute the installer's actual security gate, without an install or credentials.
$installerAst = [Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'INSTALL-AIO.ps1'), [ref]$null, [ref]$null)
$holdGuard = $installerAst.Find({ param($node) $node -is [Management.Automation.Language.IfStatementAst] -and $node.Extent.Text.StartsWith('if ($comp.security_hold)') }, $true)
if (-not $holdGuard) { Bad 'installer has no security-hold gate' }
else {
  & {
    $comp = @{ security_hold = 'Fixture advisory'; mcp = $true }; $installed = @{}
    function Write-UabsWarn($Message) { }
    function Write-UabsInfo($Message) { }
    function Add-UabsDetails($Title, $Lines) { }
    $script = 'foreach ($id in @("held-fixture")) { ' + $holdGuard.Extent.Text + '; throw "Held component reached installation" }'
    & ([scriptblock]::Create($script))
    Is $installed['held-fixture'].status 'security-held' 'security hold refuses registration even when explicitly selected'
  }
}
$doctorAst = [Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'TOOLS\Test-Installed-State.ps1'), [ref]$null, [ref]$null)
$doctorGuard = $doctorAst.Find({ param($node) $node -is [Management.Automation.Language.IfStatementAst] -and $node.Extent.Text.StartsWith('if ($comp.security_hold)') }, $true)
if (-not $doctorGuard) { Bad 'doctor has no security-hold check' }
else {
  & {
    $comp = @{ security_hold = 'Fixture advisory' }; $cid = 'held-fixture'; $script:heldErrors = @()
    function Err($Message) { $script:heldErrors += $Message }
    $capState = @{ registered_for = @('Claude'); scoped_for = @() }
    & ([scriptblock]::Create($doctorGuard.Extent.Text))
    Is $script:heldErrors.Count 1 'doctor rejects an existing registration under security hold'
    $script:heldErrors = @(); $capState.registered_for = @()
    & ([scriptblock]::Create($doctorGuard.Extent.Text))
    Is $script:heldErrors.Count 0 'unregistered held component is not an installation failure'
  }
}
$box = New-UabsTestBox
$out = Invoke-UabsProfile -Box $box -Arguments @('-List')
if ($out -match 'code-intel') { Good '-List names the renamed profile' } else { Bad "-List does not name code-intel: $out" }
if ($out -notmatch 'code-deep') { Good '-List does not name the old id' } else { Bad '-List still names code-deep' }
$claude = Get-UabsBoxClaude $box
if ($claude.mcpServers.PSObject.Properties.Name -notcontains 'serena') { Good 'a clean install leaves Serena unregistered machine-wide' }
else { Bad 'Serena is registered machine-wide on a clean install' }

# A converted ownership ledger can still leave its old project-bound Grok
# table in the global file. Repair must move only that exact duplicate.
$leakBox = New-UabsTestBox
[void](Invoke-UabsProfile -Box $leakBox -Arguments @('-Enable','code-intel','-Path',$leakBox.Proj) -ProviderList 'Grok')
$projectConfig = Join-Path $leakBox.Proj '.grok\config.toml'
$globalConfig = Join-Path $leakBox.Home '.grok\config.toml'
$projectText = [IO.File]::ReadAllText($projectConfig)
$serenaBlock = [regex]::Match($projectText, '(?ms)^\[mcp_servers\.serena\].*?(?=^\[|\z)').Value
$originalGlobal = [IO.File]::ReadAllText($globalConfig) + "`r`n" + ($serenaBlock -replace '(?m)(args\s*=\s*\[[^\r\n]*)(\])', '$1,$2')
Set-Utf8NoBom -Path $globalConfig -Text $originalGlobal
[void](Invoke-UabsProfile -Box $leakBox -Arguments @('-Repair','-CheckOnly') -ProviderList 'Grok')
Is ([IO.File]::ReadAllText($globalConfig)) $originalGlobal 'dry-run leaves a stale global duplicate unchanged'
[void](Invoke-UabsProfile -Box $leakBox -Arguments @('-Repair') -ProviderList 'Grok')
if ([IO.File]::ReadAllText($globalConfig) -notmatch '\[mcp_servers\.serena\]' -and
    [IO.File]::ReadAllText($projectConfig) -match '\[mcp_servers\.serena\]') { Good 'repair removes the recorded global duplicate only after project registration' }
else { Bad 'repair kept a project-bound Serena globally or removed its project registration' }
$personal = $originalGlobal.Replace('start-mcp-server','personal-command')
Set-Utf8NoBom -Path $globalConfig -Text $personal
[void](Invoke-UabsProfile -Box $leakBox -Arguments @('-Repair') -ProviderList 'Grok')
Is ([IO.File]::ReadAllText($globalConfig)) $personal 'a differing personal global server is untouched'
$spaced = $originalGlobal.Replace('code-project','code- project')
Set-Utf8NoBom -Path $globalConfig -Text $spaced
[void](Invoke-UabsProfile -Box $leakBox -Arguments @('-Repair') -ProviderList 'Grok')
Is ([IO.File]::ReadAllText($globalConfig)) $spaced 'quoted path whitespace is significant to global ownership'

# ---- -CheckOnly writes nothing ---------------------------------------------
$before = @{}
foreach ($f in @((Join-Path $box.Home '.claude.json'), (Join-Path $box.Home '.codex\config.toml'), (Join-Path $box.Home '.grok\config.toml'), (Join-Path $box.Home '.kimi-code\mcp.json'))) {
  $before[$f] = (Get-FileHash -LiteralPath $f -Algorithm MD5).Hash
}
[void](Invoke-UabsProfile -Box $box -Arguments @('-Auto', '-Path', $box.Proj, '-CheckOnly'))
$changed = @($before.Keys | Where-Object { (Get-FileHash -LiteralPath $_ -Algorithm MD5).Hash -ne $before[$_] })
if (-not $changed.Count) { Good '-CheckOnly changes no provider config' }
else { Bad ("-CheckOnly wrote to: {0}" -f ($changed -join ', ')) }
if (-not (Test-Path -LiteralPath (Join-Path $box.Proj '.grok\config.toml'))) { Good '-CheckOnly creates no project config' }
else { Bad '-CheckOnly created the project grok config' }

# ---- -Auto on a detected project -------------------------------------------
$out = Invoke-UabsProfile -Box $box -Arguments @('-Auto', '-Path', $box.Proj)

$entry = Test-UabsBoxProjectServer $box $box.Proj 'serena'
if ($entry) { Good 'Serena is registered for the detected project (Claude)' } else { Bad "Serena missing from projects['$($box.Proj)'] -- $out" }
if ($entry -and (@($entry.args) -contains '--project') -and (@($entry.args) -contains $box.Proj)) { Good 'Serena is told which project' }
else { Bad ("Serena did not get --project <path>: {0}" -f (@($entry.args) -join ' ')) }
if ($entry -and (@($entry.args) -contains 'claude-code')) { Good 'Claude gets the claude-code context' }
else { Bad 'Claude did not get its own Serena context' }
if ($entry -and (@($entry.args) -notcontains '--project-from-cwd')) { Good 'a project registration does not also guess from the cwd' }
else { Bad 'both --project and --project-from-cwd were written' }

$claude = Get-UabsBoxClaude $box
if ($claude.mcpServers.PSObject.Properties.Name -notcontains 'serena') { Good 'enabling for a project does not register Serena machine-wide' }
else { Bad 'enabling for a project registered Serena machine-wide -- the 7.9.5 defect' }
if ($claude.mcpServers.PSObject.Properties.Name -contains 'context7') { Good 'the always-on core is left alone' }
else { Bad 'writing a profile removed an always-on server' }

$grokProject = Get-UabsBoxText (Join-Path $box.Proj '.grok\config.toml')
if ($grokProject -match '\[mcp_servers\.serena\]') { Good 'Grok gets the project config file it actually supports' }
else { Bad 'Grok project config has no serena entry' }
if ($grokProject -match '"grok"') { Good 'Grok gets the grok context' } else { Bad 'Grok did not get its own Serena context' }
if ((Get-UabsBoxText (Join-Path $box.Home '.grok\config.toml')) -notmatch 'serena') { Good 'nothing went into the machine-wide Grok config' }
else { Bad 'Serena reached the machine-wide Grok config' }

# Codex supports trusted-project configs. Never grant trust or leak the server
# globally. Hermes still needs its distinct scope handling.
$codexProject = Get-UabsBoxText (Join-Path $box.Proj '.codex\config.toml')
if ($codexProject -match '\[mcp_servers\.serena\]') { Good 'Codex receives a project-scoped server' }
else { Bad 'Codex project config has no serena entry' }
if ($out -match 'Trust was not changed') { Good 'Codex trust requirement is explicit' }
else { Bad 'Codex project configuration was presented as activation proof' }
if ((Get-UabsBoxText (Join-Path $box.Home '.codex\config.toml')) -notmatch 'trust_level') { Good 'the installer does not grant Codex project trust' }
else { Bad 'the installer granted Codex project trust' }
if ((Get-UabsBoxText (Join-Path $box.Home '.codex\config.toml')) -notmatch 'serena') { Good 'Codex is not written machine-wide by a project enable' }
else { Bad 'Serena reached the machine-wide Codex config' }
if ((Get-UabsBoxText (Join-Path $box.Home '.kimi-code\mcp.json')) -notmatch 'serena') { Good 'Kimi is not written machine-wide by a project enable' }
else { Bad 'Serena reached the machine-wide Kimi config' }
$kimiProject = Get-UabsBoxText (Join-Path $box.Proj '.kimi-code\mcp.json')
if ($kimiProject -match '"serena"' -and $out -match 'only in a workspace you trust') { Good 'Kimi receives a project-scoped server and the trust note' }
else { Bad "Kimi project config has no serena entry: $out" }
if (-not (Get-UabsProviderProjectTarget -Provider 'Hermes' -ProjectPath $box.Proj) -and
    (Get-UabsProviderNoProjectScope -Provider 'Hermes') -match 'native named profiles') { Good 'the provider that cannot be scoped says so' }
else { Bad "a provider was skipped without a reason: $out" }
if ((Get-UabsBoxText (Join-Path $box.Home '.codex\config.toml')) -match 'keepme') { Good 'an unrelated Codex server is untouched' }
else { Bad 'writing a profile removed an unrelated Codex server' }

# ---- a server the project's own .mcp.json already names is not doubled -------
$kimiBox = New-UabsTestBox
Set-Utf8NoBom -Path (Join-Path $kimiBox.Proj '.mcp.json') -Text '{"mcpServers":{"serena":{"command":"mine"}}}'
$out = Invoke-UabsProfile -Box $kimiBox -Arguments @('-Enable', 'code-intel', '-Path', $kimiBox.Proj) -ProviderList 'Kimi'
if ($out -match 'reads serena from this project' -and -not (Test-Path -LiteralPath (Join-Path $kimiBox.Proj '.kimi-code'))) { Good 'Kimi keeps the project''s own .mcp.json entry and gets no second copy' }
else { Bad "Kimi got a duplicate of a .mcp.json server: $out" }

# ---- the desktop app's config: the live folder first, a left one never --------
$deskRoot = Join-Path $box.Root 'desktop'
$savedDesk = @{ L = $env:LOCALAPPDATA; A = $env:APPDATA; D = $env:CLAUDE_USER_DATA_DIR }
try {
  $env:LOCALAPPDATA = Join-Path $deskRoot 'Local'; $env:APPDATA = Join-Path $deskRoot 'Roaming'
  Remove-Item Env:CLAUDE_USER_DATA_DIR -ErrorAction SilentlyContinue
  if ($null -eq (Get-ClaudeDesktopConfigPath) -and -not @(Get-ClaudeDesktopConfigPaths).Count) { Good 'no desktop app means no desktop config' }
  else { Bad 'a desktop config was invented' }
  $deskNew = Join-Path $env:LOCALAPPDATA 'Claude-Data\claude_test'
  $deskOld = Join-Path $env:LOCALAPPDATA 'Packages\Claude_test\LocalCache\Roaming\Claude'
  $deskPlain = Join-Path $env:APPDATA 'Claude'
  foreach ($dir in $deskNew, $deskOld, $deskPlain) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    Set-Utf8NoBom -Path (Join-Path $dir 'claude_desktop_config.json') -Text '{}'
  }
  $deskFound = @(Get-ClaudeDesktopConfigPaths)
  if ($deskFound.Count -eq 3 -and (Get-ClaudeDesktopConfigPath) -eq (Join-Path $deskNew 'claude_desktop_config.json')) { Good 'the current desktop folder comes before the older two' }
  else { Bad ('desktop configs in the wrong order: ' + ($deskFound -join ', ')) }
  Set-Utf8NoBom -Path (Join-Path $deskOld '.user-data-left.1') -Text ''
  Set-Utf8NoBom -Path (Join-Path $deskPlain '.user-data-left.1') -Text ''
  $deskFound = @(Get-ClaudeDesktopConfigPaths)
  if ($deskFound.Count -eq 1 -and $deskFound[0] -eq (Join-Path $deskNew 'claude_desktop_config.json')) { Good 'a folder the desktop app moved away from is not written' }
  else { Bad ('a left desktop folder is still used: ' + ($deskFound -join ', ')) }
} finally {
  $env:LOCALAPPDATA = $savedDesk.L; $env:APPDATA = $savedDesk.A
  if ($null -ne $savedDesk.D) { $env:CLAUDE_USER_DATA_DIR = $savedDesk.D }
}

# ---- an unrelated project sees nothing --------------------------------------
if (-not (Test-UabsBoxProjectServer $box $box.Other 'serena')) { Good 'an unrelated project has no Serena entry' }
else { Bad 'Serena leaked into an unrelated project' }
if (-not (Test-Path -LiteralPath (Join-Path $box.Other '.grok\config.toml'))) { Good 'an unrelated project gets no grok config' }
else { Bad 'a grok config appeared in an unrelated project' }
$out = Invoke-UabsProfile -Box $box -Arguments @('-Auto', '-Path', $box.Other)
if ($out -match 'no profile markers found') { Good 'a project with no markers wires nothing' }
else { Bad "an unmarked project matched a profile: $out" }

# ---- repeated runs -----------------------------------------------------------
$grokBefore = (Get-FileHash -LiteralPath (Join-Path $box.Proj '.grok\config.toml') -Algorithm MD5).Hash
$out = Invoke-UabsProfile -Box $box -Arguments @('-Auto', '-Path', $box.Proj)
$grokText = Get-UabsBoxText (Join-Path $box.Proj '.grok\config.toml')
Is (@([regex]::Matches($grokText, '\[mcp_servers\.serena\]')).Count) 1 'a second run does not duplicate the TOML entry'
if ((Get-FileHash -LiteralPath (Join-Path $box.Proj '.grok\config.toml') -Algorithm MD5).Hash -eq $grokBefore) { Good 'an identical re-run rewrites nothing' }
else { Bad 'an identical re-run rewrote the project config' }
# A backup file per install run, inside the user's repository, is litter.
$baks = @(Get-ChildItem -LiteralPath (Join-Path $box.Proj '.grok') -Filter '*.bak-mcp-*' -ErrorAction SilentlyContinue)
if (-not $baks.Count) { Good 'no backup litter in the project directory' } else { Bad ("{0} .bak file(s) left in the project" -f $baks.Count) }
if ($out -match 'already registered') { Good 'a re-run reports the profile as still registered' }
else { Bad "a re-run lost track of the registration: $out" }
$claudeServers = @((Get-UabsBoxClaude $box).projects.$($box.Proj).mcpServers.PSObject.Properties.Name)
Is (@($claudeServers | Where-Object { $_ -eq 'serena' }).Count) 1 'a second run does not duplicate the JSON entry'

# ---- repair an already-enabled partial profile ------------------------------
# code-graph carries codebase-memory since 8.56.15 (opt-in; code-intel is Serena-only).
# Enable it whole, then construct the partial state -Repair exists to heal: profile
# recorded for Claude, server unwired from the project config and the state servers.
$rbox = New-UabsTestBox
[void](Invoke-UabsProfile -Box $rbox -Arguments @('-Auto', '-Path', $rbox.Proj) -ProviderList 'Claude')
Set-Utf8NoBom -Path (Join-Path $rbox.Home '.local\bin\codebase-memory-mcp.exe') -Text 'stub'
[void](Invoke-UabsProfile -Box $rbox -Arguments @('-Enable', 'code-graph', '-Path', $rbox.Proj) -ProviderList 'Claude')
$rclaude = Get-UabsBoxClaude $rbox
$rclaude.projects.$($rbox.Proj).mcpServers.PSObject.Properties.Remove('codebase-memory-mcp') | Out-Null
Set-Utf8NoBom -Path (Join-Path $rbox.Home '.claude.json') -Text ($rclaude | ConvertTo-Json -Depth 12)
$rstate0 = Get-UabsBoxText (Join-Path $rbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json') | ConvertFrom-Json
$rentry = $rstate0.profiles.'code-graph'.projects.$($rbox.Proj)
$rentry.servers = @($rentry.servers | Where-Object { $_ -ne 'codebase-memory-mcp' })
Set-Utf8NoBom -Path (Join-Path $rbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json') -Text ($rstate0 | ConvertTo-Json -Depth 12)
if (-not (Test-UabsBoxProjectServer $rbox $rbox.Proj 'codebase-memory-mcp')) { Good 'the fixture starts with a partial code-graph profile' }
else { Bad 'the partial-profile fixture unexpectedly registered codebase-memory' }
$out = Invoke-UabsProfile -Box $rbox -Arguments @('-Repair')
if (Test-UabsBoxProjectServer $rbox $rbox.Proj 'codebase-memory-mcp') { Good '-Repair adds a newly available server to an already-enabled profile' }
else { Bad "-Repair left codebase-memory missing from the recorded project: $out" }
$rstate = Get-UabsBoxText (Join-Path $rbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json') | ConvertFrom-Json
if (@($rstate.profiles.'code-graph'.projects.$($rbox.Proj).servers) -contains 'codebase-memory-mcp') { Good '-Repair records the complete server set' }
else { Bad '-Repair rewired the server but left stale partial state' }
if (((@($rstate.profiles.'code-graph'.projects.$($rbox.Proj).providers) -join ',') -eq 'Claude') -and
    -not (Test-Path -LiteralPath (Join-Path $rbox.Proj '.grok\config.toml') -PathType Leaf)) {
  Good '-Repair does not widen a Claude-only scope into other selected providers'
} else { Bad '-Repair widened the recorded provider scope' }
$out = Invoke-UabsProfile -Box $rbox -Arguments @('-List', '-Path', $rbox.Proj)
if ($out -match '(?m)^\s*codebase-memory-mcp\s+REGISTERED' -and $out -match '(?m)^\s*serena\s+REGISTERED') {
  Good '-List handles a multi-server state array'
} else { Bad "-List lost registered ids from a multi-server array: $out" }

# ---- -Disable ----------------------------------------------------------------
# Add just Codex to a Claude-owned scope; the next repair must retain both.
$out = Invoke-UabsProfile -Box $rbox -Arguments @('-Enable', 'code-intel', '-Path', $rbox.Proj) -ProviderList 'Codex'
$ledger = Get-UabsBoxText (Join-Path $rbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json') | ConvertFrom-Json
$providerNames = @($ledger.profiles.'code-intel'.projects.($rbox.Proj).providers)
if ($providerNames -contains 'Claude' -and $providerNames -contains 'Codex') { Good 'single-provider enable preserves other provider ownership' }
else { Bad ('single-provider enable forgot ownership: ' + ($providerNames -join ',')) }

# No -Path: every project the profile was enabled for. The cwd is not a default
# for turning something off -- that swept a directory nobody asked about and
# left the real registration in place.
$out = Invoke-UabsProfile -Box $box -Arguments @('-Disable', 'code-intel')
if (-not (Test-UabsBoxProjectServer $box $box.Proj 'serena')) { Good '-Disable with no -Path reaches the project it was enabled for' }
else { Bad '-Disable left the Claude project entry behind' }
if ((Get-UabsBoxText (Join-Path $box.Proj '.grok\config.toml')) -notmatch '\[mcp_servers\.serena\]') { Good '-Disable reaches the Grok project file' }
else { Bad '-Disable left the Grok project entry behind' }
if ((Get-UabsBoxText (Join-Path $box.Proj '.codex\config.toml')) -notmatch '\[mcp_servers\.serena\]') { Good '-Disable reaches the Codex project file' }
else { Bad '-Disable left the Codex project entry behind' }
if ((Get-UabsBoxClaude $box).mcpServers.PSObject.Properties.Name -contains 'context7') { Good '-Disable leaves unrelated servers alone' }
else { Bad '-Disable removed an unrelated server' }
# The old id has to keep working, or every habit and script that names it breaks.
$out = Invoke-UabsProfile -Box $box -Arguments @('-Disable', 'code-deep')
if ($out -match 'Disabling code-intel') { Good 'the old profile id still resolves' }
else { Bad "the old profile id no longer resolves: $out" }

# ---- -Global is an opt-in, and says what it costs ---------------------------
$gbox = New-UabsTestBox
$out = Invoke-UabsProfile -Box $gbox -Arguments @('-Enable', 'code-intel', '-Global')
$g = (Get-UabsBoxClaude $gbox).mcpServers
if ($g.PSObject.Properties.Name -contains 'serena') { Good '-Global does register machine-wide' } else { Bad "-Global registered nothing: $out" }
# A baked absolute path in a machine-wide entry activates that one project in
# every unrelated session. Serena's own flag for this is --project-from-cwd.
if (@($g.serena.args) -contains '--project-from-cwd') { Good '-Global follows the session instead of baking one project' }
else { Bad ("machine-wide Serena did not get --project-from-cwd: {0}" -f (@($g.serena.args) -join ' ')) }
if (@($g.serena.args) -notcontains '--project') { Good '-Global does not bake an absolute project path' }
else { Bad 'a machine-wide entry baked one project path' }
if ((Get-UabsBoxText (Join-Path $gbox.Home '.codex\config.toml')) -match 'serena') { Good '-Global reaches the providers that have no project scope' }
else { Bad '-Global did not reach Codex' }
if ($out -match 'machine-wide') { Good '-Global says what it costs' } else { Bad '-Global did not warn' }

# A server whose command is resolved inside one project cannot be machine-wide:
# the Unity binary lives in that project's Library folder.
$cat = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\PROFILES.json')) | ConvertFrom-Json
$unity = @($cat.profiles | Where-Object { $_.id -eq 'engine-unity' }).servers[0]
$serenaDef = @($cat.profiles | Where-Object { $_.id -eq 'code-intel' }).servers[0]
Is (Test-UabsServerIsProjectBound -Server (ConvertTo-UabsTestHashtable $unity)) $true 'a {project} command is project-bound'
Is (Test-UabsServerIsProjectBound -Server (ConvertTo-UabsTestHashtable $serenaDef)) $false 'Serena is not project-bound by its command'

# Unity-MCP 1.x: the stdio server must listen on the port the plugin stored for
# this project, and a project left on the vendor's cloud relay is not local.
# Measured live 2026-11-13: client-transport=stdio alone advertised 0 tools.
$unityDef = ConvertTo-UabsTestHashtable $unity
Is (@($unityDef['args']) -contains 'port={unity_port}') $true 'the Unity entry passes the project port'
Is ([bool]$unityDef['requires']['unity_local_stdio']) $true 'the Unity entry requires local Custom/stdio settings'
$uproj = Join-Path $sandbox 'unity-settings'
New-Item -ItemType Directory -Force -Path (Join-Path $uproj 'UserSettings') | Out-Null
$ucfg = Join-Path $uproj 'UserSettings\AI-Game-Developer-Config.json'
$ureq = @{ id = 'unity'; requires = @{ unity_local_stdio = $true } }
$r = Test-UabsServerRequirement -Server $ureq -ProjectPath $uproj
Is $r.Ok $false 'no plugin settings yet is not registrable'
if ($r.Reason -match 'open the project in Unity') { Good 'and the reason says to open the project once' } else { Bad ("unhelpful reason: " + $r.Reason) }
Is (Expand-UabsTemplate -Text 'port={unity_port}' -ProjectPath $uproj) '' 'an unknown port expands to nothing, not to port='
Set-Utf8NoBom -Path $ucfg -Text '{"host":"http://localhost:21130","timeoutMs":10000,"connectionMode":"Cloud","transportMethod":"streamableHttp"}'
$r = Test-UabsServerRequirement -Server $ureq -ProjectPath $uproj
Is $r.Ok $false 'a project on the cloud relay is not registered as local'
if ($r.Reason -match 'Window > AI Game Dev') { Good 'and the reason names the setting to change' } else { Bad ("unhelpful reason: " + $r.Reason) }
Set-Utf8NoBom -Path $ucfg -Text '{"host":"http://localhost:21130","timeoutMs":12000,"connectionMode":"Custom","transportMethod":"stdio"}'
Is (Test-UabsServerRequirement -Server $ureq -ProjectPath $uproj).Ok $true 'Custom + stdio is registrable'
Is (Expand-UabsTemplate -Text 'port={unity_port}' -ProjectPath $uproj) 'port=21130' 'the port comes from the project settings'
Is (Expand-UabsTemplate -Text 'plugin-timeout={unity_timeout_ms}' -ProjectPath $uproj) 'plugin-timeout=12000' 'the timeout comes from the project settings'

# Unreal Engine 5.9 ships the Unreal MCP server as two Experimental editor
# plugins. The profile is project-scoped, writes an HTTP entry, and refuses
# -Global: the loopback endpoint belongs to the editor that opened one project.
$unrealProfile = @($cat.profiles | Where-Object { $_.id -eq 'engine-unreal' })[0]
if ($unrealProfile) { Good 'PROFILES.json declares engine-unreal' } else { Bad 'engine-unreal is missing from PROFILES.json' }
Is $unrealProfile.scope 'project' 'engine-unreal is project-scoped'
$unrealDef = ConvertTo-UabsTestHashtable $unrealProfile.servers[0]
Is $unrealDef['url'] 'http://127.0.0.1:8000/mcp' 'engine-unreal points at the loopback Unreal MCP endpoint'
if (-not $unrealDef.ContainsKey('command') -or -not $unrealDef['command']) { Good 'engine-unreal has no stdio command' } else { Bad 'engine-unreal declares a command' }
Is ([bool]$unrealDef['requires']['unreal_mcp']) $true 'engine-unreal requires the UE 5.9 Unreal MCP plugins'
Is (Test-UabsServerIsProjectBound -Server $unrealDef) $true 'the loopback Unreal endpoint is project-bound'
$savedUnrealRoot = $env:UABS_UNREAL_ROOT
try {
  $fakeEngine = Join-Path $sandbox 'UE_5.9'
  $env:UABS_UNREAL_ROOT = $fakeEngine
  Is (Test-UabsServerRequirement -Server $unrealDef -ProjectPath $uproj).Ok $false 'without plugin files the Unreal entry is not registrable'
  New-Item -ItemType Directory -Force -Path (Join-Path $fakeEngine 'Engine\Plugins\Experimental\ModelContextProtocol') | Out-Null
  Set-Utf8NoBom -Path (Join-Path $fakeEngine 'Engine\Plugins\Experimental\ModelContextProtocol\ModelContextProtocol.uplugin') -Text '{}'
  Is (Test-UabsServerRequirement -Server $unrealDef -ProjectPath $uproj).Ok $false 'ModelContextProtocol alone lacks the toolsets plugin'
  New-Item -ItemType Directory -Force -Path (Join-Path $fakeEngine 'Engine\Plugins\Experimental\Toolsets\AllToolsets') | Out-Null
  Set-Utf8NoBom -Path (Join-Path $fakeEngine 'Engine\Plugins\Experimental\Toolsets\AllToolsets\AllToolsets.uplugin') -Text '{}'
  Is (Test-UabsServerRequirement -Server $unrealDef -ProjectPath $uproj).Ok $true 'UE 5.9 plugin descriptors make the Unreal entry registrable'

  $ueBox = New-UabsTestBox
  Set-Utf8NoBom -Path (Join-Path $ueBox.Proj 'TestGame.uproject') -Text '{"FileVersion":3}'
  $out = Invoke-UabsProfile -Box $ueBox -Arguments @('-Enable', 'engine-unreal', '-Path', $ueBox.Proj) -ProviderList 'Claude,Grok,Codex,Kimi,Hermes'
  $ueEntry = Test-UabsBoxProjectServer $ueBox $ueBox.Proj 'unreal-mcp'
  if ($ueEntry -and $ueEntry.type -eq 'http' -and $ueEntry.url -eq 'http://127.0.0.1:8000/mcp') { Good 'engine-unreal writes a project-scoped HTTP entry for Claude' } else { Bad ("engine-unreal Claude entry missing: " + $out) }
  if ($ueEntry -and -not $ueEntry.PSObject.Properties['command']) { Good 'the Claude Unreal entry has no command' } else { Bad 'the Claude Unreal entry carries a command' }
  $ueCodex = Get-UabsBoxText (Join-Path $ueBox.Proj '.codex\config.toml')
  if ($ueCodex -match '(?m)^\[mcp_servers\.unreal-mcp\]' -and $ueCodex -match '(?m)^url = "http://127\.0\.0\.1:8000/mcp"') { Good 'engine-unreal writes url in the Codex project config' } else { Bad ("Codex project config lacks unreal-mcp url: " + $ueCodex) }
  $ueGrok = Get-UabsBoxText (Join-Path $ueBox.Proj '.grok\config.toml')
  if ($ueGrok -match '(?m)^\[mcp_servers\.unreal-mcp\]' -and $ueGrok -match '(?m)^url = ') { Good 'engine-unreal writes url in the Grok project config' } else { Bad ("Grok project config lacks unreal-mcp: " + $ueGrok) }
  if (-not ((Get-UabsBoxClaude $ueBox).mcpServers.PSObject.Properties.Name -contains 'unreal-mcp')) { Good 'engine-unreal is not registered machine-wide' } else { Bad 'engine-unreal leaked into the machine-wide Claude config' }
  if ((Get-UabsBoxText (Join-Path $ueBox.Home '.codex\config.toml')) -notmatch 'unreal-mcp') { Good 'the machine Codex config stays clean' } else { Bad 'engine-unreal leaked into the machine Codex config' }
  if ((Get-UabsBoxText (Join-Path $ueBox.Home '.kimi-code\mcp.json')) -notmatch 'unreal-mcp') { Good 'the machine Kimi config stays clean' } else { Bad 'engine-unreal leaked into the Kimi home config' }
  $outGlobal = Invoke-UabsProfile -Box $ueBox -Arguments @('-Enable', 'engine-unreal', '-Global') -ProviderList 'Claude'
  if ((Get-UabsBoxClaude $ueBox).mcpServers.PSObject.Properties.Name -notcontains 'unreal-mcp') { Good '-Global refuses the project-bound Unreal endpoint' } else { Bad ("-Global registered engine-unreal machine-wide: " + $outGlobal) }
} finally {
  if ($null -eq $savedUnrealRoot) { Remove-Item Env:UABS_UNREAL_ROOT -ErrorAction SilentlyContinue } else { $env:UABS_UNREAL_ROOT = $savedUnrealRoot }
}

# ---- migrating a 7.9.5 machine ----------------------------------------------
# The upgrade has to MOVE those entries, not just rename them in a state file.
$mbox = New-UabsTestBox
$cj = Get-UabsBoxClaude $mbox
$serenaArgs = @('start-mcp-server', '--context', 'claude-code', '--enable-web-dashboard', 'false')
$cj.mcpServers | Add-Member -NotePropertyName 'serena' -NotePropertyValue ([pscustomobject]@{ command = 'C:\Users\x\.local\bin\serena.exe'; args = $serenaArgs })
Set-Utf8NoBom -Path (Join-Path $mbox.Home '.claude.json') -Text ($cj | ConvertTo-Json -Depth 20)
Set-Utf8NoBom -Path (Join-Path $mbox.Home '.codex\config.toml') -Text (
  "[mcp_servers.keepme]`r`ncommand = `"keep`"`r`nargs = []`r`n`r`n[mcp_servers.serena]`r`ncommand = 'C:\Users\x\.local\bin\serena.exe'`r`nargs = [`"start-mcp-server`", `"--context`", `"codex`", `"--enable-web-dashboard`", `"false`"]`r`n")
New-Item -ItemType Directory -Force -Path (Join-Path $mbox.Local 'Ultimate-AI-Starter-Bundle') | Out-Null
Set-Utf8NoBom -Path (Join-Path $mbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json') -Text (
  '{"code-deep":{"enabled_utc":"2026-08-21T00:00:00Z","servers":["serena"],"path":' + ($mbox.Proj | ConvertTo-Json) + '}}')

$out = Invoke-UabsProfile -Box $mbox -Arguments @('-Auto', '-Path', $mbox.Proj)
$claude = Get-UabsBoxClaude $mbox
if ($claude.mcpServers.PSObject.Properties.Name -notcontains 'serena') { Good 'the upgrade drops the machine-wide Claude registration' }
else { Bad 'Serena is still registered machine-wide after upgrading' }
if ((Get-UabsBoxText (Join-Path $mbox.Home '.codex\config.toml')) -notmatch 'serena') { Good 'the upgrade drops the machine-wide Codex registration' }
else { Bad 'Serena is still in the machine-wide Codex config after upgrading' }
if ((Get-UabsBoxText (Join-Path $mbox.Home '.codex\config.toml')) -match 'keepme') { Good 'the upgrade leaves unrelated Codex servers alone' }
else { Bad 'the upgrade removed an unrelated Codex server' }
if (Test-UabsBoxProjectServer $mbox $mbox.Proj 'serena') { Good 'the upgrade re-enables it for the project it was recorded against' }
else { Bad "the upgrade lost the registration entirely: $out" }
$stateText = Get-UabsBoxText (Join-Path $mbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json')
if ($stateText -match 'code-intel') { Good 'state carries the new profile id' } else { Bad 'state has no code-intel entry' }
if ($stateText -notmatch 'code-deep') { Good 'state no longer carries the old id' } else { Bad 'state still carries code-deep' }
if ($stateText -match '"schema"') { Good 'state is written in the new shape' } else { Bad 'state was not migrated' }

# A machine whose recorded project no longer exists must not re-register blind.
$dbox = New-UabsTestBox
New-Item -ItemType Directory -Force -Path (Join-Path $dbox.Local 'Ultimate-AI-Starter-Bundle') | Out-Null
# Not a hardcoded drive letter: this pack's own rule, and CI proved why -- a
# path on Z:\ made Test-Path raise "Cannot find drive" on a runner that has no
# Z:, and $ErrorActionPreference = 'Stop' turned that into a dead gate.
$goneProject = Join-Path $dbox.Root 'was-a-project'
Set-Utf8NoBom -Path (Join-Path $dbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json') -Text (
  '{"code-deep":{"enabled_utc":"2026-08-21T00:00:00Z","servers":["serena"],"path":' + ($goneProject | ConvertTo-Json) + '}}')
$out = Invoke-UabsProfile -Box $dbox -Arguments @('-Auto', '-Path', $dbox.Other)
if ($out -match 'recorded project is gone') { Good 'a vanished project is reported, not re-registered' }
else { Bad "a vanished recorded project was handled silently: $out" }
if ((Get-UabsBoxClaude $dbox).mcpServers.PSObject.Properties.Name -notcontains 'serena') { Good 'a vanished project does not fall back to machine-wide' }
else { Bad 'a vanished project fell back to a machine-wide registration' }

# The drive itself being gone is the harder case: Test-Path raises "Cannot find
# drive" rather than answering $false, and under $ErrorActionPreference = 'Stop'
# that kills the run. The tools on this pack's development machine live on S:
# and its projects on Z:; neither is guaranteed to be mounted.
# Pick a letter that is verifiably absent right now. Hardcoding Z: is what
# broke CI; hardcoding a less popular letter is the same mistake with better
# odds. This pack's rule is that a drive letter is never assumed.
$taken = @(Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue | ForEach-Object { $_.Name.ToUpper() })
$freeLetter = @([char[]]'QVWXY' | Where-Object { $taken -notcontains ([string]$_) } | Select-Object -First 1)[0]
if (-not $freeLetter) { Bad 'no free drive letter to test the unmounted case with'; $freeLetter = 'Q' }
$unmounted = ('{0}:\definitely-not-mounted\project' -f $freeLetter)
Is (Test-UabsPath -LiteralPath $unmounted -PathType Container) $false 'an unmounted drive answers no instead of throwing'
Is (Test-UabsPath -LiteralPath '' -PathType Leaf) $false 'an empty path answers no instead of throwing'
$ubox = New-UabsTestBox
New-Item -ItemType Directory -Force -Path (Join-Path $ubox.Local 'Ultimate-AI-Starter-Bundle') | Out-Null
Set-Utf8NoBom -Path (Join-Path $ubox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json') -Text (
  '{"code-deep":{"enabled_utc":"2026-08-21T00:00:00Z","servers":["serena"],"path":' + ($unmounted | ConvertTo-Json) + '}}')
# -Auto is the path that reaches it: migration asks whether the recorded
# project still exists before deciding to re-register it there.
$out = Invoke-UabsProfile -Box $ubox -Arguments @('-Auto', '-Path', $ubox.Other)
if ($out -match 'recorded project is gone') { Good 'a state entry on an unmounted drive is reported, not fatal' }
else { Bad ("a project on an unmounted drive broke the run: " + $out) }

# ---- the Grok budget counts the project file too -----------------------------
# grok-cli runs the union of ~/.grok/config.toml and <project>/.grok/config.toml,
# so a ceiling counted over only the user file is a ceiling that does not hold.
$bbox = New-UabsTestBox
$savedU = $env:USERPROFILE
try {
  $env:USERPROFILE = $bbox.Home
  Set-Utf8NoBom -Path (Join-Path $bbox.Home '.grok\config.toml') -Text (
    "[mcp_servers.a]`r`ncommand = `"a`"`r`nargs = []`r`n[mcp_servers.b]`r`ncommand = `"b`"`r`nargs = []`r`n")
  New-Item -ItemType Directory -Force -Path (Join-Path $bbox.Proj '.grok') | Out-Null
  Set-Utf8NoBom -Path (Join-Path $bbox.Proj '.grok\config.toml') -Text "[mcp_servers.c]`r`ncommand = `"c`"`r`nargs = []`r`n"
  Is (Get-UabsGrokMcpCount) 2 'the user config alone counts two'
  Is (Get-UabsGrokMcpCount -ProjectPath $bbox.Proj) 3 'the project config counts toward the ceiling'
  # The same server declared in both files is one server running, not two.
  Set-Utf8NoBom -Path (Join-Path $bbox.Proj '.grok\config.toml') -Text "[mcp_servers.b]`r`ncommand = `"b`"`r`nargs = []`r`n"
  Is (Get-UabsGrokMcpCount -ProjectPath $bbox.Proj) 2 'a server declared in both files is counted once'
} finally { $env:USERPROFILE = $savedU }


# ----------------------------------------------- withdrawn and opt-in ----
Section 'a withdrawn profile, and the one that is deliberately machine-wide'

# Deleting a profile from the catalog does not un-register its servers from the
# machines that enabled it: the entry keeps starting and keeps costing its tool
# schemas, with nothing left in the catalog able to turn it off. Supabase was
# withdrawn in 7.9.7, so this is that path.
$wbox = New-UabsTestBox
$cj = Get-UabsBoxClaude $wbox
$cj.mcpServers | Add-Member -NotePropertyName 'supabase' -NotePropertyValue ([pscustomobject]@{ command = 'npx'; args = @('-y', '@supabase/mcp-server-supabase@0.11.0') })
# ...and one the USER configured, under a different name, which must survive.
$cj.mcpServers | Add-Member -NotePropertyName 'my-own-supabase' -NotePropertyValue ([pscustomobject]@{ command = 'npx'; args = @('-y', '@supabase/mcp-server-supabase@0.11.0') })
Set-Utf8NoBom -Path (Join-Path $wbox.Home '.claude.json') -Text ($cj | ConvertTo-Json -Depth 20)
New-Item -ItemType Directory -Force -Path (Join-Path $wbox.Local 'Ultimate-AI-Starter-Bundle') | Out-Null
Set-Utf8NoBom -Path (Join-Path $wbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json') -Text (
  '{"schema":2,"profiles":{"cloud":{"global":{"enabled_utc":"2026-08-21T00:00:00Z","servers":["supabase"],"providers":["Claude"]}}}}')

$out = Invoke-UabsProfile -Box $wbox -Arguments @('-Auto', '-Path', $wbox.Proj)
$after = (Get-UabsBoxClaude $wbox).mcpServers.PSObject.Properties.Name
if ($after -notcontains 'supabase') { Good 'a withdrawn profile is un-registered, not just forgotten' }
else { Bad ("the withdrawn Supabase entry survived: " + $out) }
if ($after -contains 'my-own-supabase') { Good 'a server the user configured themselves is untouched' }
else { Bad 'the migration removed a server this pack never created' }
$stateAfter = Get-UabsBoxText (Join-Path $wbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json')
if ($stateAfter -notmatch '"cloud"') { Good 'the withdrawn profile leaves the state file' }
else { Bad 'the withdrawn profile is still in state' }

# The `reasoning` profile is the single deliberate machine-wide one. It has no
# detection markers precisely so that -Auto can never turn it on: a thinking aid
# is not a property of a project, and ~1,146 tokens a turn is not something to
# acquire by accident.
$rbox = New-UabsTestBox
$out = Invoke-UabsProfile -Box $rbox -Arguments @('-Auto', '-Path', $rbox.Proj)
$rClaude = Get-UabsBoxClaude $rbox
if ($rClaude.mcpServers.PSObject.Properties.Name -notcontains 'sequential-thinking') { Good '-Auto never enables the reasoning profile' }
else { Bad '-Auto enabled a machine-wide profile from a project marker' }
if (-not (Test-UabsBoxProjectServer $rbox $rbox.Proj 'sequential-thinking')) { Good 'and it does not arrive project-scoped either' }
else { Bad 'the reasoning profile was written into a project scope' }

$out = Invoke-UabsProfile -Box $rbox -Arguments @('-Enable', 'reasoning', '-Global')
$rClaude = Get-UabsBoxClaude $rbox
if ($rClaude.mcpServers.PSObject.Properties.Name -contains 'sequential-thinking') { Good 'an explicit -Enable reasoning -Global does register it' }
else { Bad ("-Enable reasoning -Global registered nothing: " + $out) }
# A server the user switched off stays off when the installer refreshes the profile,
# and is on again after the user enables the profile.
$rClaude.mcpServers.'sequential-thinking' | Add-Member -NotePropertyName disabled -NotePropertyValue $true
Set-Utf8NoBom -Path (Join-Path $rbox.Home '.claude.json') -Text ($rClaude | ConvertTo-Json -Depth 12)
[void](Invoke-UabsProfile -Box $rbox -Arguments @('-Enable', 'reasoning', '-Global', '-KeepUserState') -ProviderList 'Claude')
Is (Get-UabsBoxClaude $rbox).mcpServers.'sequential-thinking'.disabled $true '-Enable -KeepUserState leaves a switched-off server off'
[void](Invoke-UabsProfile -Box $rbox -Arguments @('-Enable', 'reasoning', '-Global') -ProviderList 'Claude')
if (-not (Get-UabsBoxClaude $rbox).mcpServers.'sequential-thinking'.disabled) { Good 'an explicit -Enable switches the server back on' }
else { Bad 'an explicit -Enable left the server switched off' }
$out = Invoke-UabsProfile -Box $rbox -Arguments @('-Disable', 'reasoning')
$rClaude = Get-UabsBoxClaude $rbox
if ($rClaude.mcpServers.PSObject.Properties.Name -notcontains 'sequential-thinking') { Good '-Disable reasoning gives the context back' }
else { Bad '-Disable left the machine-wide reasoning server behind' }

Section 'a server whose launcher changed: an update moves the bundle''s own entries only'
# godot-mcp was an npm package and is a local build now. -Repair is what every update runs.
$mvbox = New-UabsTestBox
$mvFile = ([string]@($cat.profiles | Where-Object { $_.id -eq 'engine-godot' })[0].servers[0].args[0]).Replace('%LOCALAPPDATA%', $mvbox.Local)
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $mvFile) | Out-Null
Set-Utf8NoBom -Path $mvFile -Text '// stub'
$mvNew = 'node ' + $mvFile
$mvOld = 'npx -y @coding-solo/godot-mcp@0.1.1'
$mvOwn = 'node C:/mine/mcp-servers/godot-mcp/build/index.js'
$mvRun = @{ Box = $mvbox; ProviderList = 'Claude,Codex,Grok' }
function Get-MvLaunch([string]$Dir) {
  # What each provider starts for this project, read back by a parser.
  $said = @()
  $claude = Test-UabsBoxProjectServer $mvbox $Dir 'godot'
  if ($claude) { $said += ('Claude ' + $claude.command + ' ' + ($claude.args -join ' ')) }
  foreach ($name in 'codex', 'grok') {
    $text = Get-UabsBoxText (Join-Path $Dir ('.' + $name + '\config.toml'))
    $row = @{}
    foreach ($key in 'command', 'args') { $row[$key] = [regex]::Match($text, '(?ms)^\[mcp_servers\.godot\].*?^' + $key + '\s*=\s*([^\r\n]*)').Groups[1].Value }
    $list = @([regex]::Matches($row.args, '"((?:[^"\\]|\\.)*)"|''([^'']*)''') | ForEach-Object { if ($_.Groups[2].Success) { $_.Groups[2].Value } else { $_.Groups[1].Value.Replace('\\', '\') } })
    $said += ($name + ' ' + $row.command.Trim('"', "'") + ' ' + ($list -join ' '))
  }
  return $said
}
function Set-MvLaunch([string]$Dir, [string]$Launch) {
  $command, $list = $Launch -split ' '
  $path = Join-Path $mvbox.Home '.claude.json'
  $json = Get-UabsBoxClaude $mvbox
  $json.projects.$Dir.mcpServers.godot.command = $command
  $json.projects.$Dir.mcpServers.godot.args = @($list)
  Set-Utf8NoBom -Path $path -Text ($json | ConvertTo-Json -Depth 12)
  foreach ($name in 'codex', 'grok') {
    $path = Join-Path $Dir ('.' + $name + '\config.toml')
    $text = [regex]::Replace((Get-UabsBoxText $path), '(?ms)(^\[mcp_servers\.godot\].*?^command\s*=\s*)[^\r\n]*', ('${1}"' + $command + '"'))
    $text = [regex]::Replace($text, '(?ms)(^\[mcp_servers\.godot\].*?^args\s*=\s*)[^\r\n]*', ('${1}["' + ($list -join '", "') + '"]'))
    Set-Utf8NoBom -Path $path -Text $text
  }
}
function Is-Launch([string]$Dir, [string]$Launch, [string]$What) { Is ((Get-MvLaunch $Dir) -join ' | ') ((@('Claude', 'codex', 'grok') | ForEach-Object { $_ + ' ' + $Launch }) -join ' | ') $What }
$savedGodot = $env:GODOT_PATH
try {
  $env:GODOT_PATH = Join-Path $mvbox.Root 'godot.exe'
  foreach ($dir in @($mvbox.Proj, $mvbox.Other)) {
    [void](Invoke-UabsProfile @mvRun -Arguments @('-Enable', 'engine-godot', '-Path', $dir))
    Is-Launch $dir $mvNew 'enabling the profile starts the built file'
  }
  Set-MvLaunch $mvbox.Proj $mvOld
  Set-MvLaunch $mvbox.Other $mvOwn

  Remove-Item Env:GODOT_PATH
  [void](Invoke-UabsProfile @mvRun -Arguments @('-Repair'))
  Is-Launch $mvbox.Proj $mvOld 'an entry whose new launcher cannot start here stays as it is'

  $env:GODOT_PATH = Join-Path $mvbox.Root 'godot.exe'
  $out = Invoke-UabsProfile @mvRun -Arguments @('-Repair')
  Is-Launch $mvbox.Proj $mvNew 'an update moves the entry of the older release'
  Is-Launch $mvbox.Other $mvOwn 'an entry that starts something else stays with its owner'
  Is ($out -match 'so it is yours and stays') $true 'and the run says so'
  # It was recorded before the user changed it. Turning the profile off must not take it along.
  [void](Invoke-UabsProfile @mvRun -Arguments @('-Disable', 'engine-godot', '-Path', $mvbox.Other))
  Is-Launch $mvbox.Other $mvOwn 'turning the profile off leaves an entry of the user'
  [void](Invoke-UabsProfile @mvRun -Arguments @('-Enable', 'engine-godot', '-Path', $mvbox.Other))
  $mvLedger = Join-Path $mvbox.Local 'Ultimate-AI-Starter-Bundle\mcp-profiles.json'
  $mvKnown = @((([IO.File]::ReadAllText($mvLedger)) | ConvertFrom-Json).profiles.'engine-godot'.projects.PSObject.Properties.Name)
  Is ($mvKnown -join ',') $mvbox.Proj 'and enabling it again does not record that entry as the bundle''s'
  Is-Launch $mvbox.Other $mvOwn 'which is still there'

  # The build is missing here. Offline nothing is started for it, and online one failure is enough.
  Remove-Item -LiteralPath $mvFile -Force
  [void](Invoke-UabsProfile @mvRun -Arguments @('-Enable', 'engine-godot', '-Path', $mvbox.Proj, '-NoInstall', '*'))
  $out = Invoke-UabsProfile @mvRun -Arguments @('-Repair', '-NoInstall', 'other,godot-mcp')
  Is ($out -match 'not installing godot in this run') $true 'an offline run does not build the server'
  Is ($out -match 'installing: ') $false 'and starts no program for it'
  Is-Launch $mvbox.Proj $mvNew 'the entry stays as it is'
  Set-Utf8NoBom -Path $mvFile -Text '// stub'

  # The same id in a project the bundle never wrote to.
  $free = Join-Path $mvbox.Root 'free'
  New-Item -ItemType Directory -Force -Path $free | Out-Null
  Set-Utf8NoBom -Path (Join-Path $free '.mcp.json') -Text '{"mcpServers":{"godot":{"command":"npx","args":["-y","@coding-solo/godot-mcp@0.1.1"]}}}'
  $text = Get-UabsBoxText (Join-Path $free '.mcp.json')
  [void](Invoke-UabsProfile @mvRun -Arguments @('-Repair'))
  Is ((Get-UabsBoxText (Join-Path $free '.mcp.json')) -ceq $text) $true 'an entry the bundle did not record is not touched'
} finally {
  if ($null -eq $savedGodot) { Remove-Item Env:GODOT_PATH -ErrorAction SilentlyContinue } else { $env:GODOT_PATH = $savedGodot }
}

# Exercise the actual pin-repair block, not a second implementation of it.
Section 'Hermes catalog pin wins without discarding custom options'
$migrationText = [IO.File]::ReadAllText((Join-Path $PackRoot 'TOOLS/Migrate-HermesProfiles.ps1'))
$pinStart = $migrationText.IndexOf('  $catalogPin =')
$pinEnd = $migrationText.IndexOf('  $github = Get-UabsCoreSpec', $pinStart)
if ($pinStart -lt 0 -or $pinEnd -lt $pinStart) { throw 'Hermes pin-repair block missing' }
$pinRepair = [scriptblock]::Create($migrationText.Substring($pinStart, $pinEnd - $pinStart))
$context7Args = @('-y', '@upstash/context7-mcp@99.0.1')
$context7 = @{ command = 'custom-npx'; args = @('-y', '@upstash/context7-mcp@4.0.4', '--transport', 'stdio') }
. $pinRepair
Is $context7.command 'custom-npx' 'custom Context7 launcher preserved'
Is ($context7.args -join '|') '-y|@upstash/context7-mcp@99.0.1|--transport|stdio' 'only stale package pin replaced from catalog'
. $pinRepair
Is ($context7.args -join '|') '-y|@upstash/context7-mcp@99.0.1|--transport|stdio' 'pin repair is idempotent'
$context7 = @{ command = 'wrapper'; args = @('user-owned.js') }
. $pinRepair
Is ($context7.args -join '|') 'user-owned.js' 'unrecognized wrapper arguments remain untouched'

# Codex writes `enabled = true` into its own tables and re-serializes them.
# Treating that as user policy froze context7 at 4.0.4 on a live machine for
# months while every other provider moved to the catalog pin.
Section 'Codex refresh: enabled=true is not policy; real policy keeps filters but gets the pin'
$ct = Join-Path $sandbox 'codex-refresh.toml'
$srv = @(@{ id = 'context7'; command = 'npx'; args = @('-y', '@upstash/context7-mcp@9.9.9'); note = 'docs'; key = $null })
[IO.File]::WriteAllText($ct, "[mcp_servers.context7]`r`ncommand = `"npx`"`r`nargs = [ `"-y`", `"@upstash/context7-mcp@4.0.4`" ]`r`nenabled = true`r`n")
Is (@(Add-UabsMcpToml -Path $ct -Section 'mcp_servers' -Servers $srv -Provider 'Codex' -Refresh) -join ',') 'context7' 'enabled = true no longer blocks a pin refresh'
$ctText = [IO.File]::ReadAllText($ct)
if ($ctText -match 'context7-mcp@9\.9\.9' -and $ctText -notmatch '4\.0\.4') { Good 'stale Codex pin replaced' } else { Bad ('stale Codex pin survived: ' + $ctText) }
Is (@(Add-UabsMcpToml -Path $ct -Section 'mcp_servers' -Servers $srv -Provider 'Codex' -Refresh).Count) 0 'an identical table is not rewritten'
[IO.File]::WriteAllText($ct, "[mcp_servers.context7]`r`ncommand = 'npx'`r`nargs = [ '-y', '@upstash/context7-mcp@9.9.9' ]`r`nenabled = true`r`n")
Is (@(Add-UabsMcpToml -Path $ct -Section 'mcp_servers' -Servers $srv -Provider 'Codex' -Refresh).Count) 0 'Codex re-serialization of the same table is not a change'
[IO.File]::WriteAllText($ct, "[mcp_servers.context7]`r`ncommand = `"npx`"`r`nargs = [`"-y`", `"@upstash/context7-mcp@4.0.4`"]`r`nenabled_tools = [`"resolve-library-id`"]`r`n")
[void](Add-UabsMcpToml -Path $ct -Section 'mcp_servers' -Servers $srv -Provider 'Codex' -Refresh)
$ctText = [IO.File]::ReadAllText($ct)
if ($ctText -match 'context7-mcp@9\.9\.9' -and $ctText -match 'enabled_tools = \["resolve-library-id"\]' -and $ctText -notmatch '4\.0\.4') { Good 'custom policy kept, package pin moved in place' }
else { Bad ('custom-policy table lost its filter or kept the old pin: ' + $ctText) }

# ------------------------------------------------- Hermes profile repair ----
Section 'MCP path repair covers Hermes profile configs'

# The top-level Hermes config is only the default profile. A Codex runtime
# update changes the hash folder under runtimes\cua_node, and every profile
# copy kept the dead path while the installer reported "paths checked". The
# repair script must scan profiles\*\config.yaml and resolve the one live
# sibling, not just the root file.
$repairScript = Join-Path $PackRoot 'TOOLS\Repair-McpPaths.ps1'
if (-not (Test-UabsPath -LiteralPath $repairScript -PathType Leaf)) {
  Bad 'TOOLS\Repair-McpPaths.ps1 missing'
} else {
  $repairBox = Join-Path $sandbox 'repair-box'
  $repairLocal = Join-Path $repairBox 'LocalAppData'
  $repairUser = Join-Path $repairBox 'UserProfile'
  $liveBin = Join-Path $repairLocal 'OpenAI\Codex\runtimes\cua_node\1111111111111111\bin'
  $deadBin = Join-Path $repairLocal 'OpenAI\Codex\runtimes\cua_node\2222222222222222\bin'
  New-Item -ItemType Directory -Force -Path $liveBin, (Join-Path $repairUser '.codex') | Out-Null
  Set-Utf8NoBom -Path (Join-Path $liveBin 'node_repl.exe') -Text 'live'
  $deadExe = Join-Path $deadBin 'node_repl.exe'
  $liveExe = Join-Path $liveBin 'node_repl.exe'
  $customHermes = Join-Path $repairBox 'custom-hermes'
  New-Item -ItemType Directory -Force -Path $customHermes | Out-Null
  Set-Utf8NoBom -Path (Join-Path $customHermes 'config.yaml') -Text '{}'
  $profileCfg = Join-Path $customHermes 'profiles\code\config.yaml'
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $profileCfg) | Out-Null
  Set-Utf8NoBom -Path $profileCfg -Text ("mcp_servers:`r`n  node_repl:`r`n    command: " + $deadExe + "`r`n    env:`r`n      NODE_REPL_NODE_MODULE_DIRS: " + $deadBin + "`r`n      NODE_REPL_TRUSTED_CODE_PATHS: C:\Users\fixture\.codex;" + $deadBin + "`r`n")
  $oldLocal = $env:LOCALAPPDATA
  $oldUser = $env:USERPROFILE
  $oldHermes = $env:HERMES_HOME
  try {
    $env:LOCALAPPDATA = $repairLocal
    $env:USERPROFILE = $repairUser
    $env:HERMES_HOME = Split-Path -Parent $profileCfg
    $repairOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $repairScript -Apply -Quiet 2>&1 | Out-String
    $repairCode = $LASTEXITCODE
  } finally {
    $env:LOCALAPPDATA = $oldLocal
    $env:USERPROFILE = $oldUser
    $env:HERMES_HOME = $oldHermes
  }
  $repaired = [IO.File]::ReadAllText($profileCfg)
  if ($repairCode -eq 0 -and $repaired -match [regex]::Escape($liveExe) -and $repaired -notmatch [regex]::Escape($deadExe)) {
    Good 'a dead node_repl path in a profile config is repointed to the live runtime'
  } else {
    Bad ("profile MCP repair failed (exit $repairCode): " + $repaired)
  }
  if ($repaired.Contains('NODE_REPL_NODE_MODULE_DIRS: ' + $liveBin) -and
      $repaired.Contains('C:\Users\fixture\.codex;' + $liveBin) -and -not $repaired.Contains($deadBin)) {
    Good 'custom-home profile module and trust directories follow the repaired command'
  } else { Bad 'profile directory references were left stale' }

  # Folder-only references must be complete hash segments, never prefixes of longer names.
  $folderCfg = Join-Path $repairUser '.codex\config.toml'
  $longRoot = (Split-Path -Parent $deadBin) + '-custom'
  $longHexRoot = (Split-Path -Parent $deadBin) + '0'
  Set-Utf8NoBom -Path $folderCfg -Text ('module_dirs = "' + $deadBin + '"' + "`r`n" + 'personal = "' + $longRoot + ';' + $longHexRoot + '"')
  try {
    $env:LOCALAPPDATA = $repairLocal
    $env:USERPROFILE = $repairUser
    $env:HERMES_HOME = $customHermes
    $folderOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $repairScript -Apply -Quiet 2>&1 | Out-String
    $folderCode = $LASTEXITCODE
  } finally {
    $env:LOCALAPPDATA = $oldLocal
    $env:USERPROFILE = $oldUser
    $env:HERMES_HOME = $oldHermes
  }
  $folderText = [IO.File]::ReadAllText($folderCfg)
  if ($folderCode -eq 0 -and $folderText.Contains($liveBin) -and $folderText.Contains($longRoot) -and $folderText.Contains($longHexRoot)) {
    Good 'directory-only repair preserves longer hash-like personal folder names'
  } else { Bad ('hash segment boundary repair failed: ' + $folderText) }
  if (@(Get-ChildItem -LiteralPath (Split-Path -Parent $profileCfg) -Filter 'config.yaml.before-mcprepair-*.bak' -ErrorAction SilentlyContinue).Count -ge 1) {
    Good 'the profile config is backed up before the rewrite'
  } else {
    Bad 'the profile config was rewritten without a backup'
  }
  # A user block must never be guessed at: two live siblings mean "report",
  # not "pick one".
  $ambig = Join-Path $repairLocal 'hermes\profiles\ambig\config.yaml'
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $ambig) | Out-Null
  $ambigDead = Join-Path $repairLocal 'OpenAI\Codex\runtimes\cua_node\gonehash\bin\node_repl.exe'
  Set-Utf8NoBom -Path $ambig -Text ("mcp_servers:`r`n  node_repl:`r`n    command: " + $ambigDead + "`r`n")
  $ambigLive1 = Join-Path $repairLocal 'OpenAI\Codex\runtimes\cua_node\other1\bin'
  $ambigLive2 = Join-Path $repairLocal 'OpenAI\Codex\runtimes\cua_node\other2\bin'
  New-Item -ItemType Directory -Force -Path $ambigLive1, $ambigLive2 | Out-Null
  Set-Utf8NoBom -Path (Join-Path $ambigLive1 'node_repl.exe') -Text 'a'
  Set-Utf8NoBom -Path (Join-Path $ambigLive2 'node_repl.exe') -Text 'b'
  $oldLocal = $env:LOCALAPPDATA
  $oldUser = $env:USERPROFILE
  try {
    $env:LOCALAPPDATA = $repairLocal
    $env:USERPROFILE = $repairUser
    $env:HERMES_HOME = Join-Path $repairLocal 'hermes'
    $ambigOut = & (Get-Command powershell.exe -ErrorAction Stop).Source -NoProfile -ExecutionPolicy Bypass -File $repairScript -Apply -Quiet 2>&1 | Out-String
    $ambigCode = $LASTEXITCODE
  } finally {
    $env:LOCALAPPDATA = $oldLocal
    $env:USERPROFILE = $oldUser
    $env:HERMES_HOME = $oldHermes
  }
  $ambigText = [IO.File]::ReadAllText($ambig)
  if ($ambigCode -ne 0 -and $ambigText -match [regex]::Escape($ambigDead) -and $ambigOut -match 'no replacement found') {
    Good 'two candidate runtimes are reported, never guessed'
  } else {
    Bad ("ambiguous runtime was rewritten or hidden (exit $ambigCode): " + $ambigOut)
  }
}

# ------------------------------------------------------------- Hermes MoA ----
Section 'MoA: the inherited vendor default is replaced, a user block is kept'

# Hermes' DEFAULT_CONFIG enables MoA with a gpt-5.5 advisor and an Opus 4.8
# aggregator, and load_config merges it into every profile that never wrote a
# moa block. The migrator must materialize an explicit, cheap, disabled block
# for that fingerprint -- and must not touch a block the owner edited.
$migrationText = [IO.File]::ReadAllText((Join-Path $PackRoot 'TOOLS\Migrate-HermesProfiles.ps1'))
$helperStart = $migrationText.IndexOf('function ConvertTo-UabsPlain')
$helperEnd = $migrationText.IndexOf('function Test-UabsValueEqual')
$moaStart = $migrationText.IndexOf('$script:UabsRetiredMoaAggregators')
$moaEnd = $migrationText.IndexOf('function Ensure-UabsProfilePrefs')
if ($helperStart -lt 0 -or $helperEnd -le $helperStart -or $moaStart -lt 0 -or $moaEnd -le $moaStart) {
  Bad 'MoA migration block not found in the migrator'
} else {
  . ([scriptblock]::Create($migrationText.Substring($helperStart, $helperEnd - $helperStart)))
  . ([scriptblock]::Create($migrationText.Substring($moaStart, $moaEnd - $moaStart)))

  $vendorMoa = @{
    enabled = $true
    aggregator = @{ provider = 'openrouter'; model = 'anthropic/claude-opus-4.8' }
    reference_models = @(
      @{ provider = 'openai-codex'; model = 'gpt-5.5'; enabled = $true }
      @{ provider = 'openrouter'; model = 'deepseek/deepseek-v4-pro'; enabled = $true }
    )
    presets = @{ default = @{ enabled = $true } }
  }
  $plan = Get-MoaMigrationPlan -Moa $vendorMoa -IsVendorDefault $true -MainProvider 'openrouter' -MainModel 'deepseek/deepseek-v4.1-flash-1214'
  if ($null -ne $plan -and $plan['enabled'] -eq $false -and $plan['default_preset'] -eq 'deepseek_particle') {
    Good 'the vendor default is replaced by the disabled on-demand preset'
  } else {
    Bad 'the vendor MoA default was left in place'
  }
  $preset = $plan['preset']
  Is ([string]$preset['aggregator']['model']) 'deepseek/deepseek-v4.1-flash-1214' 'the main model becomes the aggregator'
  Is ([string]$preset['aggregator']['provider']) 'openrouter' 'the aggregator keeps the profile provider'
  Is ([string]$preset['aggregator']['reasoning_effort']) 'high' 'the aggregator thinks at high effort'
  Is ([string]$preset['fanout']) 'user_turn' 'the advisor runs once per user turn'
  $planRefs = @($preset['reference_models'] | ForEach-Object { [string]$_['model'] })
  if ($planRefs.Count -eq 1 -and $planRefs[0] -eq 'deepseek/deepseek-v4.1-flash-1214') {
    Good 'the main model replaces the vendor references'
  } else {
    Bad ('advisor list is not the main model: ' + ($planRefs -join ', '))
  }

  $customRef = @{
    enabled = $true
    aggregator = @{ provider = 'openrouter'; model = 'anthropic/claude-opus-4.8' }
    reference_models = @(@{ provider = 'openrouter'; model = 'moonshotai/kimi-k3'; enabled = $true })
  }
  Is (Get-MoaMigrationPlan -Moa $customRef -MainProvider 'openrouter' -MainModel 'deepseek/deepseek-v4.1-flash-1017') $null 'a custom advisor keeps the whole block'
  $customAgg = @{
    enabled = $true
    aggregator = @{ provider = 'openrouter'; model = 'anthropic/claude-opus-5' }
    reference_models = @(@{ provider = 'openai-codex'; model = 'gpt-5.5'; enabled = $true })
  }
  Is (Get-MoaMigrationPlan -Moa $customAgg -MainProvider 'openrouter' -MainModel 'deepseek/deepseek-v4.1-flash-1017') $null 'a user-chosen aggregator is never overwritten'
  $cleanMoa = @{
    enabled = $false
    aggregator = @{ provider = 'openrouter'; model = 'deepseek/deepseek-v4.1-flash-1017' }
    reference_models = @(@{ provider = 'openai-codex'; model = 'gpt-5.5'; enabled = $false })
  }
  Is (Get-MoaMigrationPlan -Moa $cleanMoa -MainProvider 'openrouter' -MainModel 'deepseek/deepseek-v4.1-flash-1017') $null 'an already-migrated block is idempotent'
}

# Exercise the actual read boundary with the installed vendor's nested-only shape.
# Equality belongs in Python: a partial model-id fingerprint loses personal presets.
$migrationAst = [System.Management.Automation.Language.Parser]::ParseInput($migrationText, [ref]$null, [ref]$null)
$readAssignment = $migrationAst.Find({ param($n)
  $n -is [System.Management.Automation.Language.AssignmentStatementAst] -and
  $n.Left.Extent.Text -eq '$script:UabsHermesReadScript'
}, $true)
$readScript = $readAssignment.Right.Expression.Value
$readPath = Join-Path $sandbox 'read-hermes.py'
Set-Utf8NoBom -Path $readPath -Text $readScript
$fakeModule = Join-Path $sandbox 'fake-hermes\hermes_cli'
New-Item -ItemType Directory -Force -Path $fakeModule | Out-Null
Set-Utf8NoBom -Path (Join-Path $fakeModule '__init__.py') -Text ''
Set-Utf8NoBom -Path (Join-Path $fakeModule 'config.py') -Text @'
import json, os
DEFAULT_CONFIG = json.loads(os.environ['UABS_TEST_MOA_DEFAULT'])
def load_config():
    return json.loads(os.environ['UABS_TEST_MOA_CONFIG'])
'@
$baseline = @{ default_preset = 'default'; active_preset = ''; save_traces = $false; trace_dir = ''; privacy_filter = ''; presets = @{ default = $vendorMoa } }
# The preset has no nested presets of its own in the vendor schema.
$cloneMoa = Get-Command 'Copy-UabsValue' -CommandType Function -ErrorAction Stop
$baseline.presets.default = & $cloneMoa $vendorMoa
$baseline.presets.default.Remove('presets')
$cases = @(
  @{ name = 'nested-only inherited defaults'; value = $baseline; expected = $true }
  @{ name = 'personal preset'; value = (& $cloneMoa $baseline); expected = $false }
  @{ name = 'private provider'; value = (& $cloneMoa $baseline); expected = $false }
  @{ name = 'personal slot settings'; value = (& $cloneMoa $baseline); expected = $false }
  @{ name = 'future vendor model'; value = (& $cloneMoa $baseline); expected = $false }
)
$cases[1].value.presets['personal'] = @{ enabled = $true; aggregator = @{ provider = 'private'; model = 'my-model' } }
$cases[2].value.presets.default.aggregator.provider = 'private'
$cases[3].value.presets.default.reference_models[0]['reasoning_effort'] = 'high'
$cases[4].value.presets.default.aggregator.model = 'future-vendor-model'
$savedMoaEnv = @{}
foreach ($key in @('PYTHONPATH','PYTHONHOME','UABS_HERMES_READ_KEYS','UABS_TEST_MOA_DEFAULT','UABS_TEST_MOA_CONFIG')) {
  $savedMoaEnv[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}
try {
  $env:PYTHONPATH = Split-Path -Parent $fakeModule
  Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
  $env:UABS_HERMES_READ_KEYS = '["moa", "uabs.moa_vendor_default"]'
  $env:UABS_TEST_MOA_DEFAULT = ConvertTo-Json @{ moa = $baseline } -Depth 20 -Compress
  $py = $profileTestPython
  foreach ($case in $cases) {
    $env:UABS_TEST_MOA_CONFIG = ConvertTo-Json @{ moa = $case.value } -Depth 20 -Compress
    $readOut = & $py $readPath
    $readCode = $LASTEXITCODE
    $readValue = $readOut | ConvertFrom-Json
    $isDefault = $readValue.'uabs.moa_vendor_default' -eq 'true'
    Is $readCode 0 ('MoA read exits successfully: ' + $case.name)
    Is $isDefault $case.expected ('complete vendor comparison: ' + $case.name)
    $plan = Get-MoaMigrationPlan -Moa $case.value -IsVendorDefault $isDefault -MainProvider 'openrouter' -MainModel 'acting-model'
    Is ($null -ne $plan) $case.expected ('migration preserves choices: ' + $case.name)
  }
} finally {
  foreach ($key in $savedMoaEnv.Keys) { [Environment]::SetEnvironmentVariable($key, $savedMoaEnv[$key], 'Process') }
}

} finally {
  Remove-Item -LiteralPath $sandbox -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host ''
if ($script:fail) {
  Write-Host ("MCP PROFILE GATE: {0} failure(s)" -f $script:fail) -ForegroundColor Red
  exit 1
}
Write-Host 'MCP PROFILE GATE: PASS' -ForegroundColor Green
exit 0
