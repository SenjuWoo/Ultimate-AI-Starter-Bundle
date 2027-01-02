<#
.SYNOPSIS
  Prove a configured MCP server actually starts, speaks MCP, and lists tools.

.DESCRIPTION
  A provider that cannot spawn its server shows no tools and says nothing about
  why. Every silent-no-tools failure this pack has shipped looked identical from
  the outside: a command that does not exist, a package upstream withdrew, a
  backslash escaped twice too many. Writing the config is not the finish line.

  This reads configured stdio command/args and runs a transport smoke test:

    initialize -> notifications/initialized -> tools/list

  Counts are advertised tools, not loaded schemas or billed tokens. Config env,
  cwd overrides and provider-specific tool filters are not replayed; the test
  inherits this shell's environment. Codex discovery uses its native CLI so
  untrusted project configuration is never launched by this diagnostic.

  Nothing is written. This is a read-only check.

.PARAMETER Provider
  Claude (default), Codex, Grok, Kimi or Hermes.

.PARAMETER Name
  Check one server instead of all of them.

.PARAMETER Path
  A project directory. Capability profiles are registered per project, so
  without this the generic check sees machine-wide config only. Codex uses the
  native CLI's effective configuration in -Path (or the current directory).

.PARAMETER TimeoutSeconds
  Per-server budget. Default 60: a cold `npx -y` has to download the package.
#>
[CmdletBinding()]
param(
  [ValidateSet('Claude', 'Codex', 'Grok', 'Kimi', 'Hermes', 'Antigravity', 'GrokBot')][string]$Provider = 'Claude',
  [string[]]$Name,
  [string]$Path,
  [int]$TimeoutSeconds = 60,
  [switch]$RequireMatch,
  [string]$CacheFile
)

$ErrorActionPreference = 'Stop'
# Join-Path, not Join-UabsPath: the helper lives in the file being sourced.
. ([IO.Path]::Combine($PSScriptRoot, 'UABS-Common.ps1'))
. (Join-Path $PSScriptRoot 'UABS-Mcp-Write.ps1')

# Registered but switched off: not tested, and named as off instead of missing.
$script:SwitchedOff = @()

function Get-HermesServers {
  <# Hermes writes one predictable shape: two-space nesting under mcp_servers,
     a scalar `command`, and `args` as either [] or a block list. This reads
     that shape, not YAML in general -- anything unrecognised is skipped with a
     note rather than guessed at. #>
  $paths = Get-UabsHermesPaths
  if (-not (Test-UabsPath -LiteralPath $paths.Config -PathType Leaf)) {
    throw "Hermes config not found at $($paths.Config)"
  }
  $lines = [IO.File]::ReadAllText($paths.Config) -split "`r?`n"
  $out = @()
  $inBlock = $false
  $cur = $null
  $inArgs = $false
  function Get-YamlScalar([string]$v) {
    $v = $v.Trim()
    if ($v.Length -ge 2 -and (($v[0] -eq "'" -and $v[-1] -eq "'") -or ($v[0] -eq '"' -and $v[-1] -eq '"'))) {
      return $v.Substring(1, $v.Length - 2)
    }
    return $v
  }
  foreach ($line in $lines) {
    if ($line -match '^mcp_servers:\s*$') { $inBlock = $true; continue }
    if (-not $inBlock) { continue }
    if ($line -match '^\s*$' -or $line -match '^\s*#') { continue }
    if ($line -match '^\S') { break }                      # back to top level

    if ($line -match '^  (?<name>[^\s:#][^:]*):\s*$') {
      if ($cur -and $cur.command) { $out += $cur }
      $cur = @{ id = (Get-YamlScalar $Matches['name']); command = ''; args = @(); enabled = $true }
      $inArgs = $false
      continue
    }
    if (-not $cur) { continue }
    if ($line -match '^    command:\s*(?<v>.+)$') { $cur.command = Get-YamlScalar $Matches['v']; $inArgs = $false; continue }
    if ($line -match '^    enabled:\s*(?<v>\S+)') { $cur.enabled = ((Get-YamlScalar $Matches['v']) -ine 'false'); $inArgs = $false; continue }
    if ($line -match '^    args:\s*\[\s*\]\s*$') { $cur.args = @(); $inArgs = $false; continue }
    if ($line -match '^    args:\s*$') { $inArgs = $true; continue }
    # Hermes/ruamel emits block-sequence items at four spaces, while older
    # configs used six. Both are valid beneath `args:` in this constrained
    # shape; accepting only six silently launched every server with no args.
    if ($inArgs -and $line -match '^\s{4,6}-\s*(?<v>.*)$') { $cur.args += (Get-YamlScalar $Matches['v']); continue }
    if ($line -match '^    \S') { $inArgs = $false }
  }
  if ($cur -and $cur.command) { $out += $cur }
  $script:SwitchedOff += @($out | Where-Object { -not $_.enabled } | ForEach-Object { $_.id })
  return @($out | Where-Object { $_.enabled })
}

function Get-TomlString($Match) {
  <# A basic string unescapes; a literal string is taken exactly as written. #>
  if ($Match.Groups['b'].Success) {
    return ($Match.Groups['b'].Value -replace '\\\\', '\')
  }
  return $Match.Groups['l'].Value
}

function Get-ServersFromFile {
  param([string]$ConfigPath, [string]$Style, [string]$Section, [string]$ProjectKey, [string]$Scope = 'machine')
  if (-not (Test-UabsPath -LiteralPath $ConfigPath -PathType Leaf)) { return @() }
  $text = [IO.File]::ReadAllText($ConfigPath)
  $out = @()
  if ($Style -eq 'json') {
    $doc = Read-UabsJsonDocument -Path $ConfigPath
    $sectionMap = Get-UabsJsonSection -Container (Get-UabsJsonScopeContainer -Json $doc -ProjectKey $ProjectKey) -Section $Section
    if ($null -eq $sectionMap) { return @() }
    foreach ($name in @($sectionMap.Keys)) {
      $v = $sectionMap[$name]
      if ($v -isnot [System.Collections.IDictionary]) { continue }
      if (($v.ContainsKey('enabled') -and $v['enabled'] -eq $false) -or
          ($v.ContainsKey('disabled') -and $v['disabled'] -eq $true)) { $script:SwitchedOff += [string]$name; continue }
      $out += @{ id = $name; command = $v['command']; args = @($v['args']); scope = $Scope }
    }
    return $out
  }
  $t = @{ Section = $Section }
  $held = Protect-UabsTomlText $text; $text = $held.Text  # a line inside a text is no table
  # TOML: read only what this check needs -- the command and args of each
  # server table. A full TOML parser is not a dependency worth adding to a
  # read-only diagnostic.
  $pattern = '(?ms)^[ \t]*\[' + [regex]::Escape($t.Section) + '\.(?<name>"[^"\r\n]+"|''[^''\r\n]+''|[^\].]+)\](?<body>.*?)(?=^' + (Get-UabsTomlHeaderPattern) + '|\z)'
  foreach ($m in [regex]::Matches($text, $pattern)) {
    $id = $m.Groups['name'].Value.Trim([char[]]@('"', "'"))
    $body = $m.Groups['body'].Value
    $enabledLine = [regex]::Match($body, '(?m)^\s*enabled\s*=\s*(?<v>true|false)[ \t]*(?:#[^\r\n]*)?\r?$')
    if ($enabledLine.Success -and $enabledLine.Groups['v'].Value -eq 'false') { $script:SwitchedOff += $id; continue }
    # TOML has two string forms and Codex writes both: basic "..." (escapes
    # apply) and literal '...' (no escapes at all). Reading only the first
    # silently dropped two real servers from this report.
    $strPat = '"(?<b>(?:[^"\\]|\\.)*)"|''(?<l>[^'']*)'''
    $says = {
      # A text over several lines comes back from its stand-in, without the quotes and its first line break.
      param($m)
      $value = Get-TomlString $m
      if (-not $value.StartsWith($held.Mark)) { return $value }
      return ((Restore-UabsTomlText ('"' + $value + '"') $held) -replace '\A(?:"{3}|''{3})(?:\r?\n)?|(?:"{3}|''{3})\z', '')
    }
    $cmd = [regex]::Match($body, '(?m)^\s*["'']?command["'']?\s*=\s*(?:' + $strPat + ')')
    if (-not $cmd.Success) { continue }
    $argLine = [regex]::Match((Remove-UabsTomlComments $body), '(?m)' + (Get-UabsTomlRowPattern 'args'))
    $argv = @()
    if ($argLine.Success) {
      foreach ($a in [regex]::Matches($argLine.Groups['v'].Value, $strPat)) {
        $argv += (& $says $a)
      }
    }
    $out += @{
      id      = $id
      command = (& $says $cmd)
      args    = $argv
      scope   = $Scope
    }
  }
  return $out
}

function Get-ServersFromConfig {
  # For Codex, ask the native trust/config resolver instead of guessing trust
  # from files. Other readers cover the pack's command/args config shape.
  param([string]$Provider, [string]$ProjectPath)
  if ($Provider -eq 'Codex') {
    # Same resolver as bootstrap. Get-Command misses a CLI that is installed
    # off the current process PATH, including the npm global shim, and it
    # treats a desktop app as if it were the CLI.
    $cli = Get-UabsCodexCli
    if (-not $cli) { throw 'Codex CLI was not found. A desktop app is not enough. Install it with: npm.cmd install -g @openai/codex' }
    $pushed = $false
    try {
      if ($ProjectPath) { Push-Location -LiteralPath $ProjectPath; $pushed = $true }
      $savedPreference = $ErrorActionPreference
      try {
        $ErrorActionPreference = 'Continue'
        $raw = @(& $cli.Source mcp list --json 2>$null)
      } finally { $ErrorActionPreference = $savedPreference }
      if ($LASTEXITCODE -ne 0) { throw 'Codex native MCP discovery failed; no config-file fallback was launched.' }
      $entries = ($raw -join "`n") | ConvertFrom-Json
      $script:SwitchedOff += @($entries | Where-Object { $_.enabled -eq $false } | ForEach-Object { [string]$_.name })
      return @($entries | Where-Object { $_.enabled -ne $false -and $_.transport.type -eq 'stdio' } | ForEach-Object {
        @{ id = $_.name; command = $_.transport.command; args = @($_.transport.args); scope = 'native-effective' }
      })
    } finally {
      if ($pushed) { Pop-Location }
    }
  }
  $t = (Get-UabsMcpTargets)[$Provider]
  if (-not (Test-UabsPath -LiteralPath $t.Path -PathType Leaf)) {
    throw "$Provider config not found at $($t.Path)"
  }
  $out = @(Get-ServersFromFile -ConfigPath $t.Path -Style $t.Style -Section $t.Section -ProjectKey '' -Scope 'machine')
  if ($ProjectPath) {
    $proj = Get-UabsProviderProjectTarget -Provider $Provider -ProjectPath $ProjectPath
    if ($proj) {
      $names = @($out | ForEach-Object { $_.id })
      foreach ($s in @(Get-ServersFromFile -ConfigPath $proj.Path -Style $proj.Style -Section $proj.Section -ProjectKey $proj.ProjectKey -Scope 'project')) {
        # A project entry of the same name overrides, it does not duplicate:
        # one server runs, not two.
        $out = @($out | Where-Object { $_.id -ne $s.id })
        $out += $s
      }
    }
  }
  return $out
}

function Resolve-McpCommandSpec {
  param([string]$Command, [string[]]$Arguments, [int]$TimeoutSeconds)
  $exe = $Command
  $argv = @($Arguments)
  if ($Command -eq 'npx') {
    # Bypass npx.cmd's batch trampoline while preserving the exact package args.
    $npxCmd = (Get-Command npx.cmd -ErrorAction Stop).Source
    $nodeDir = Split-Path $npxCmd -Parent
    $exe = Join-UabsPath $nodeDir 'node.exe'
    if (-not (Test-UabsPath -LiteralPath $exe -PathType Leaf)) { $exe = (Get-Command node -ErrorAction Stop).Source }
    $argv = @((Join-UabsPath $nodeDir 'node_modules\npm\bin\npx-cli.js')) + @($Arguments)
  } elseif ($Command -notmatch '[\\/]' -and $Command -notmatch '\.exe$') {
    $exe = $env:ComSpec
    $argv = @('/d', '/v:off', '/s', '/c', $Command) + @($Arguments)
  }
  return @{ command = $exe; args = $argv; timeout = $TimeoutSeconds }
}

function Invoke-McpHandshake {
  param([string]$Command, [string[]]$Arguments, [int]$TimeoutSeconds)
  $python = Get-UabsPythonExecutable
  if (-not $python) { throw 'No working Python interpreter found (checked system launchers, local Python, Skyrim Forge, and Hermes).' }
  $probe = Join-UabsPath $PSScriptRoot 'mcp_handshake.py'
  if (-not (Test-UabsPath -LiteralPath $probe -PathType Leaf)) { throw "MCP probe missing: $probe" }

  $spec = (Resolve-McpCommandSpec -Command $Command -Arguments $Arguments -TimeoutSeconds $TimeoutSeconds) | ConvertTo-Json -Depth 4 -Compress
  $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($spec))
  $raw = @(& $python $probe --spec $encoded 2>&1)
  $exitCode = $LASTEXITCODE
  $json = @($raw | Where-Object { ([string]$_).TrimStart().StartsWith('{') } | Select-Object -Last 1)
  if (-not $json.Count) { return @{ Ok = $false; Reason = 'MCP probe returned no JSON result' } }
  $result = ([string]$json[0]) | ConvertFrom-Json
  if ($exitCode -ne 0 -or -not $result.ok) { return @{ Ok = $false; Reason = $result.reason } }
  return @{ Ok = $true; Protocol = $result.protocol; ServerName = $result.server_name; ToolCount = $result.tool_count }
}

function Invoke-McpHandshakeBatch {
  param([array]$Servers, [int]$TimeoutSeconds)
  $python = Get-UabsPythonExecutable
  if (-not $python) { throw 'No working Python interpreter found (checked system launchers, local Python, Skyrim Forge, and Hermes).' }
  $probe = Join-UabsPath $PSScriptRoot 'mcp_handshake.py'
  if (-not (Test-UabsPath -LiteralPath $probe -PathType Leaf)) { throw "MCP probe missing: $probe" }

  $specs = @()
  foreach ($s in $Servers) {
    $specs += (Resolve-McpCommandSpec -Command $s.command -Arguments $s.args -TimeoutSeconds $TimeoutSeconds)
  }
  $jsonArr = ConvertTo-Json -InputObject $specs -Depth 4 -Compress
  $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($jsonArr))
  $raw = @(& $python $probe --batch $encoded 2>&1)
  $json = @($raw | Where-Object { ([string]$_).TrimStart().StartsWith('[') } | Select-Object -Last 1)
  if (-not $json.Count) {
    return @($Servers | ForEach-Object { @{ Ok = $false; Reason = 'MCP batch probe returned no JSON result' } })
  }
  $parsed = ([string]$json[0]) | ConvertFrom-Json
  $arr = if ($parsed -is [System.Array]) { $parsed } else { @($parsed) }
  $out = @()
  for ($i = 0; $i -lt $Servers.Count; $i++) {
    $item = if ($i -lt $arr.Count) { $arr[$i] } else { $null }
    if ($item -and $item.ok) {
      $out += @{ Ok = $true; Protocol = [string]$item.protocol; ServerName = [string]$item.server_name; ToolCount = [int]$item.tool_count }
    } elseif ($item) {
      $out += @{ Ok = $false; Reason = [string]$item.reason }
    } else {
      $out += @{ Ok = $false; Reason = 'MCP batch probe omitted server result' }
    }
  }
  return $out
}

if ($Path) {
  if (-not (Test-UabsPath -LiteralPath $Path -PathType Container)) { throw "-Path does not exist: $Path" }
  $Path = (Resolve-Path -LiteralPath $Path).Path.TrimEnd('\', '/')
}
$servers = if ($Provider -eq 'Hermes') { @(Get-HermesServers) } else { @(Get-ServersFromConfig -Provider $Provider -ProjectPath $Path) }
$wantedNames = @()
if ($Name) {
  $wantedNames = @($Name | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
  if ($wantedNames.Count) { $servers = @($servers | Where-Object { $wantedNames -contains $_.id }) }
}
if (-not $servers.Count -or ($RequireMatch -and $wantedNames.Count -and (@($servers | ForEach-Object { $_.id }) | Select-Object -Unique).Count -lt ($wantedNames | Select-Object -Unique).Count)) {
  if (-not $servers.Count) { Write-Host "No matching servers in the $Provider config." }
  else {
    $present = @($servers | ForEach-Object { $_.id })
    $missing = @($wantedNames | Where-Object { $present -notcontains $_ -and $script:SwitchedOff -notcontains $_ })
    if ($missing.Count) { Write-Host ("Requested server(s) missing in {0} config: {1}" -f $Provider, ($missing -join ', ')) -ForegroundColor Red }
  }
  $off = @($wantedNames | Where-Object { $script:SwitchedOff -contains $_ -and @($servers | ForEach-Object { $_.id }) -notcontains $_ })
  if ($off.Count) { Write-Host ("Switched off in the {0} config, not tested: {1}" -f $Provider, ($off -join ', ')) -ForegroundColor Yellow }
  if ($RequireMatch) { exit 1 }
  exit 0
}

Write-Host ("MCP handshake: {0} ({1} server(s))" -f $Provider, $servers.Count) -ForegroundColor Cyan
if ($Path) { Write-Host ("  project: {0}" -f $Path) -ForegroundColor DarkGray }
elseif ($Provider -ne 'Codex') { Write-Host '  machine-wide config only -- pass -Path <project> to include that project''s own servers' -ForegroundColor DarkGray }
if ($Provider -eq 'Codex') { Write-Host '  Codex: native effective discovery (trust respected), stdio servers only.' }
Write-Host '  Transport smoke test only: shell environment; config env/cwd and provider tool filters are not replayed.'
Write-Host ''
function Get-McpCacheKey([hashtable]$Spec) {
  $payload = ConvertTo-Json -InputObject @{ cmd = [string]$Spec.command; args = @($Spec.args) } -Depth 4 -Compress
  $sha = [Security.Cryptography.SHA256]::Create()
  try { return ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($payload)))).Replace('-', '').ToLowerInvariant() }
  finally { $sha.Dispose() }
}

$hsCache = @{}
if ($CacheFile -and (Test-UabsPath -LiteralPath $CacheFile -PathType Leaf)) {
  try {
    $loadedCache = [IO.File]::ReadAllText($CacheFile) | ConvertFrom-Json
    if ($loadedCache) {
      foreach ($p in @($loadedCache.PSObject.Properties)) {
        if ($p.Value -and $p.Value.Ok) {
          $hsCache[$p.Name] = @{
            Ok = $true
            Protocol = [string]$p.Value.Protocol
            ServerName = [string]$p.Value.ServerName
            ToolCount = [int]$p.Value.ToolCount
            Cached = $true
          }
        }
      }
    }
  } catch { $hsCache = @{} }
}

$resolvedSpecs = @()
$specKeys = @()
$uncachedIndices = @()
$uncachedServers = @()

function Clear-UabsBrokenNpxCaches {
  <# npm's libnpmexec reads _npx\<hash>\package.json and dies with ENOENT when
     an interrupted install left the folder without one. Clear such folders so a
     half-made cache cannot fail a handshake. #>
  $cacheDir = $env:UABS_NPX_CACHE_DIR
  if (-not $cacheDir) { $cacheDir = Join-UabsPath $env:LOCALAPPDATA 'npm-cache\_npx' }
  if (-not $cacheDir -or -not (Test-UabsPath -LiteralPath $cacheDir -PathType Container)) { return }
  foreach ($entry in @(Get-ChildItem -LiteralPath $cacheDir -Directory -Force -ErrorAction SilentlyContinue)) {
    if ($entry.Name -notmatch '^[0-9a-fA-F]{16}$') { continue }
    $pkgJson = Join-UabsPath $entry.FullName 'package.json'
    $broken = -not (Test-UabsPath -LiteralPath $pkgJson -PathType Leaf)
    if (-not $broken) {
      try { [void]([IO.File]::ReadAllText($pkgJson) | ConvertFrom-Json -ErrorAction Stop) } catch { $broken = $true }
    }
    if ($broken) {
      try { Remove-Item -LiteralPath $entry.FullName -Recurse -Force -ErrorAction SilentlyContinue } catch { }
    }
  }
}
Clear-UabsBrokenNpxCaches

for ($i = 0; $i -lt $servers.Count; $i++) {
  $sp = Resolve-McpCommandSpec -Command $servers[$i].command -Arguments $servers[$i].args -TimeoutSeconds $TimeoutSeconds
  $resolvedSpecs += $sp
  $k = Get-McpCacheKey $sp
  $specKeys += $k
  if ($CacheFile -and $hsCache.ContainsKey($k)) {
    continue
  }
  $uncachedIndices += $i
  $uncachedServers += $servers[$i]
}

$failed = 0
$totalTools = 0
$results = New-Object object[] $servers.Count
for ($i = 0; $i -lt $servers.Count; $i++) {
  if ($CacheFile -and $hsCache.ContainsKey($specKeys[$i])) {
    $results[$i] = $hsCache[$specKeys[$i]]
  }
}

if ($uncachedServers.Count -gt 1) {
  # Warm npx-backed servers one at a time: several first-time npx starts at
  # once race npm's shared _npx cache, and a half-made folder makes later starts
  # die on a missing package.json. Clear a broken folder and retry once.
  $batchIndices = @(); $batchServers = @()
  for ($j = 0; $j -lt $uncachedIndices.Count; $j++) {
    $srv = $uncachedServers[$j]
    if ($srv.command -ne 'npx') { $batchIndices += $uncachedIndices[$j]; $batchServers += $srv; continue }
    $warm = $null
    try { $warm = Invoke-McpHandshake -Command $srv.command -Arguments $srv.args -TimeoutSeconds $TimeoutSeconds }
    catch { $warm = @{ Ok = $false; Reason = $_.Exception.Message } }
    if (-not $warm.Ok) {
      Clear-UabsBrokenNpxCaches
      try { $warm = Invoke-McpHandshake -Command $srv.command -Arguments $srv.args -TimeoutSeconds $TimeoutSeconds }
      catch { $warm = @{ Ok = $false; Reason = $_.Exception.Message } }
    }
    $results[$uncachedIndices[$j]] = $warm
  }
  $uncachedIndices = $batchIndices
  $uncachedServers = $batchServers
}
if ($uncachedServers.Count -gt 1) {
  try {
    $uncachedResults = @(Invoke-McpHandshakeBatch -Servers $uncachedServers -TimeoutSeconds $TimeoutSeconds)
  } catch {
    $errMsg = $_.Exception.Message
    $uncachedResults = @($uncachedServers | ForEach-Object { @{ Ok = $false; Reason = $errMsg } })
  }
  for ($j = 0; $j -lt $uncachedIndices.Count; $j++) {
    $results[$uncachedIndices[$j]] = $uncachedResults[$j]
  }
} elseif ($uncachedServers.Count -eq 1) {
  $idx0 = $uncachedIndices[0]
  $s0 = $servers[$idx0]
  try {
    $results[$idx0] = Invoke-McpHandshake -Command $s0.command -Arguments $s0.args -TimeoutSeconds $TimeoutSeconds
    if (-not $results[$idx0].Ok -and $s0.command -eq 'npx') {
      Clear-UabsBrokenNpxCaches
      $results[$idx0] = Invoke-McpHandshake -Command $s0.command -Arguments $s0.args -TimeoutSeconds $TimeoutSeconds
    }
  } catch {
    $results[$idx0] = @{ Ok = $false; Reason = $_.Exception.Message }
  }
}

$cacheDirty = $false
if ($CacheFile) {
  for ($i = 0; $i -lt $servers.Count; $i++) {
    $r = $results[$i]
    if ($r -and $r.Ok -and -not $r.Cached) {
      $hsCache[$specKeys[$i]] = @{ Ok = $true; Protocol = [string]$r.Protocol; ServerName = [string]$r.ServerName; ToolCount = [int]$r.ToolCount }
      $cacheDirty = $true
    }
  }
  if ($cacheDirty) {
    $cacheDir = Split-Path -Parent $CacheFile
    if ($cacheDir -and -not (Test-UabsPath -LiteralPath $cacheDir -PathType Container)) { New-Item -ItemType Directory -Force -Path $cacheDir | Out-Null }
    $tmpCache = $CacheFile + '.tmp-' + $PID
    [IO.File]::WriteAllText($tmpCache, (ConvertTo-Json -InputObject $hsCache -Depth 5 -Compress), (New-Object Text.UTF8Encoding $false))
    Move-Item -LiteralPath $tmpCache -Destination $CacheFile -Force
  }
}

for ($idx = 0; $idx -lt $servers.Count; $idx++) {
  $s = $servers[$idx]
  $tag = if ($s.scope -eq 'project') { ' [project]' } else { '' }
  Write-Host ("  {0,-24} " -f ($s.id + $tag)) -NoNewline
  $r = $results[$idx]
  if ($r.Ok) {
    $totalTools += $r.ToolCount
    $cachedNote = if ($r.Cached) { '   (cached)' } else { '' }
    Write-Host ("OK   {0,3} tools   proto {1}{2}" -f $r.ToolCount, $r.Protocol, $cachedNote) -ForegroundColor Green
  } else {
    $failed++
    Write-Host ("FAIL {0}" -f $r.Reason) -ForegroundColor Red
  }
}
Write-Host ''
Write-Host ("  {0} advertised tools; loaded/cached/billed tokens unmeasured" -f $totalTools) -ForegroundColor DarkGray
if ($failed) {
  Write-Host ("  {0} server(s) did not complete a handshake" -f $failed) -ForegroundColor Red
  exit 1
}
Write-Host '  all servers completed an MCP handshake' -ForegroundColor Green
exit 0
