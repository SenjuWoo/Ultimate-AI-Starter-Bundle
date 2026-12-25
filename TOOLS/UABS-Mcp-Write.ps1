<#
.SYNOPSIS
  The one place this pack writes an MCP server into a provider config.

.DESCRIPTION
  Four providers keep MCP servers in three different shapes -- two JSON files
  with different section names, two TOML files, and Hermes, which stores them
  through its own Python config API. Every bug this pack has shipped in that
  area was a bug in one of those shapes that the other three did not have:
  a TOML table matcher that stopped at the '[' inside `args = ["-y", ...]`, a
  Hermes check that read `mcp list` output (names only) for a command string, a
  backslash escaped four times instead of two. Two scripts writing configs meant
  the same bug had to be found twice.

  So both writers -- Add-Reasoning-MCPs.ps1 for the always-on core, and
  Set-McpProfile.ps1 for the capability profiles -- dot-source this file and
  share one implementation.

  A server definition is a hashtable:

    id                 name the provider will show
    command            executable; may contain %VARS% and {project}
    args               argument array
    url                HTTP endpoint for an editor-side server (no command/args):
                       JSON hosts get {type: http, url}, TOML gets url = ...,
                       Hermes gets url with enabled/connect_timeout
    project_only       true when -Global must refuse this server
    args_by_provider   optional per-provider override of args
    note               one-line comment written above TOML entries
    key                optional env var name; copied into env when set
    env_passthrough    env var names copied into env when set
    env_static         literal non-secret env values always written for the server
    env_owned          names that are only the bundle's: taken away when it no longer sets them
                       (a name in env_passthrough can hold a key the user typed: it stays)
    project_args       appended when written project-scoped (path is known)
    global_args        appended instead when written machine-wide (-Global)
    match              every launch the bundle has ever written for this id, one regular
                       expression each for the WHOLE launch: command and arguments, one per
                       line, with / for \. Any other entry of that name is the user's, a fork,
                       a wrapper or an extra argument included: it is never refreshed, recorded
                       or removed. Set it when the launcher changed.
    requires           optional preconditions (see Test-UabsServerRequirement)
    scope              'project' (default) or 'global'

  Scope controls availability, not billed tokens. Actual context depends on the
  provider's filtering, deferred discovery and cache. Get-UabsProviderProjectTarget
  returns $null only for providers without a supported project-path mechanism.
#>

# Standalone consumers need the same runtime resolver as the main installer.
if (-not (Get-Command Resolve-UabsUvPythonArgs -CommandType Function -ErrorAction SilentlyContinue)) {
  . ([IO.Path]::Combine($PSScriptRoot, 'UABS-Common.ps1'))
}

# Windows PowerShell 5.1's `Set-Content -Encoding utf8` writes a UTF-8 BOM. A BOM
# in a JSON config is a real hazard: a strict reader rejects the file outright.
function Join-UabsPath {
  <# Join-UabsPath asks the provider to resolve the drive, so it raises "Cannot find
     drive" for a base on a drive that is not mounted -- fatal under
     $ErrorActionPreference = 'Stop', in a function whose whole job is string
     concatenation. [IO.Path]::Combine never touches the filesystem. Same class
     as Test-UabsPath, found in the same CI run. #>
  param([string]$Base, [string]$Child)
  if ([string]::IsNullOrEmpty($Base)) { return $Child }
  return [IO.Path]::Combine($Base, $Child)
}

function Test-UabsPath {
  <# Test-Path does not answer $false for a path on a drive that is not mounted.
     It writes "Cannot find drive. A drive with the name 'Z' does not exist.",
     and every script here runs with $ErrorActionPreference = 'Stop', which makes
     that fatal. An unmounted drive is exactly where a recorded project path, a
     tool on a removable disk or a UNC share ends up, and the answer wanted there
     is "no". Caught in CI, where a test recorded a project on Z:\ and the gate
     died on a runner that has no Z:. #>
  param(
    [string]$LiteralPath,
    [ValidateSet('Any', 'Leaf', 'Container')][string]$PathType = 'Any'
  )
  if ([string]::IsNullOrEmpty($LiteralPath)) { return $false }
  try { return [bool](Test-Path -LiteralPath $LiteralPath -PathType $PathType -ErrorAction SilentlyContinue) }
  catch { return $false }
}

function ConvertTo-UabsJsonArray {
  param([object[]]$Values)
  return (ConvertTo-Json -InputObject @($Values) -Compress)
}

function Test-UabsGrokInheritsClaudeMcp {
  <# grok-cli adopts ~/.claude.json by default, but this pack writes
     [compat.claude] mcps = false because inherited MCP startup cost 65s on the
     first turn of every session and attached zero tools. Assuming inheritance
     after switching it off turns a dedupe into a silent omission. #>
  $cfg = Join-UabsPath $env:USERPROFILE '.grok\config.toml'
  if (-not (Test-UabsPath -LiteralPath $cfg -PathType Leaf)) { return $true }
  $text = [IO.File]::ReadAllText($cfg)
  $m = [regex]::Match($text, '(?ms)^\[compat\.claude\][^\[]*?^\s*mcps\s*=\s*(?<v>true|false)')
  if (-not $m.Success) { return $true }
  return ($m.Groups['v'].Value -ieq 'true')
}

function Get-UabsGrokMcpCount {
  <# Grok runs the union of ~/.grok/config.toml and <project>/.grok/config.toml,
     so the ceiling has to be counted over both. Counting only the user file let
     a project-scoped add push the running total past the budget it was checked
     against. #>
  param([string]$ProjectPath)
  $files = @(Join-UabsPath $env:USERPROFILE '.grok\config.toml')
  if ($ProjectPath) { $files += (Join-UabsPath $ProjectPath '.grok\config.toml') }
  $names = @()
  foreach ($cfg in $files) {
    if (-not (Test-UabsPath -LiteralPath $cfg -PathType Leaf)) { continue }
    $cfgText = [IO.File]::ReadAllText($cfg)
    $ms = [regex]::Matches($cfgText, '(?m)^\[mcp_servers\.(?<n>[^\].]+)\]')
    for ($mi = 0; $mi -lt $ms.Count; $mi++) {
      $m = $ms[$mi]
      $mend = if ($mi + 1 -lt $ms.Count) { $ms[$mi + 1].Index } else { $cfgText.Length }
      $mbody = $cfgText.Substring($m.Index, $mend - $m.Index)
      # A disabled section costs no slot at runtime (robloxforge sits in the
      # global config enabled=false); counting it starved the always-on core.
      if ($mbody -match '(?m)^\s*enabled\s*=\s*false') { continue }
      $names += $m.Groups['n'].Value
    }
  }
  return @($names | Select-Object -Unique).Count
}

function Select-UabsWithinGrokBudget {
  <# grok-cli 1.0.4 wedges at EIGHT servers running, and an enabled Claude
     plugin with a .mcp.json can quietly supply one, so the pack's default
     budget is six. The budget used to be enforced for exactly one server by
     name (skyrim-forge) while every other path added freely -- enumeration
     where a sweep was needed. Returns the servers that fit, and reports the
     rest by name so an omission is never silent. #>
  param([object[]]$Servers, [int]$Budget = 6, [string]$ProjectPath)
  $have = Get-UabsGrokMcpCount -ProjectPath $ProjectPath
  $room = $Budget - $have
  # No comma operator here: every caller wraps the result in @(), and ,@(...)
  # would hand them a one-element array containing the array.
  if ($room -ge @($Servers).Count) { return @($Servers) }
  if ($room -le 0) {
    Write-Host ("Grok    at {0} MCP server(s), budget {1}: not adding {2}" -f $have, $Budget, ((@($Servers) | ForEach-Object { $_['id'] }) -join ', ')) -ForegroundColor Yellow
    Write-Host  '        grok-cli wedges at eight running. Remove one from ~/.grok/config.toml, or raise -GrokMcpBudget.' -ForegroundColor DarkGray
    return @()
  }
  $fit = @($Servers | Select-Object -First $room)
  $cut = @($Servers | Select-Object -Skip $room | ForEach-Object { $_['id'] })
  Write-Host ("Grok    budget {0} reached: not adding {1}" -f $Budget, ($cut -join ', ')) -ForegroundColor Yellow
  return $fit
}

function Get-UabsNpxPackageBase {
  <# '@scope/name@1.2.3' -> '@scope/name'; 'name@1.2.3' -> 'name'. The version
     is deliberately dropped: a pin change must still match the same server. #>
  param([string[]]$Arguments)
  foreach ($a in @($Arguments)) {
    if ($a -like '-*') { continue }
    $at = $a.LastIndexOf('@')
    if ($at -gt 0) { return $a.Substring(0, $at) }
    return $a
  }
  return ''
}

function Find-UabsServerByPackage {
  <# Returns the name of an existing entry that already runs this package, or
     ''. Dedupe keys on the server NAME everywhere else, which cannot see the
     same server declared under a different one -- Hermes ended up with both
     `playwright` and `playwright-mcp`. #>
  param([string]$ConfigText, [string]$PackageBase)
  if (-not $PackageBase -or -not $ConfigText) { return '' }
  if ($ConfigText -notmatch [regex]::Escape($PackageBase)) { return '' }
  # YAML (Hermes): two-space server keys, the package somewhere in the block.
  # Walked rather than matched with one multiline regex: `$` against CRLF and a
  # greedy `\s*` made that version match nothing at all.
  $current = ''
  $block = New-Object System.Text.StringBuilder
  foreach ($line in ($ConfigText -split "`r?`n")) {
    if ($line -match '^  (?<name>[^\s:#][^:]*):[ \t]*$') {
      if ($current -and $block.ToString().Contains($PackageBase)) { return $current }
      $current = $Matches['name']
      [void]$block.Clear()
      continue
    }
    if ($line -match '^    \S' -or $line -match '^      ') { [void]$block.AppendLine($line); continue }
    if ($line -notmatch '^\s*$') {
      if ($current -and $block.ToString().Contains($PackageBase)) { return $current }
      $current = ''
      [void]$block.Clear()
    }
  }
  if ($current -and $block.ToString().Contains($PackageBase)) { return $current }
  # JSON (Kimi/Claude): the whole entry is one object under its name.
  $json = [regex]::Matches($ConfigText, '(?ms)"(?<name>[^"]+)"\s*:\s*\{(?<body>[^{}]*)\}')
  foreach ($m in $json) {
    if ($m.Groups['body'].Value -match [regex]::Escape($PackageBase)) { return $m.Groups['name'].Value }
  }
  return ''
}

function Set-Utf8NoBom {
  <# Atomic replace: the text goes to a sibling temp file first, so a killed
     process leaves either the old config or the new one, never half of it. #>
  param([string]$Path, [string]$Text)
  $enc = New-Object System.Text.UTF8Encoding($false)
  $tmp = $Path + '.uabs-tmp-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
  [System.IO.File]::WriteAllText($tmp, $Text, $enc)
  try {
    if ([System.IO.File]::Exists($Path)) { [System.IO.File]::Replace($tmp, $Path, [NullString]::Value) }
    else { [System.IO.File]::Move($tmp, $Path) }
  } catch {
    # Some volumes (network shares, FAT) refuse File.Replace: fall back to a
    # direct write rather than fail the install.
    [System.IO.File]::WriteAllText($Path, $Text, $enc)
  } finally {
    if ([System.IO.File]::Exists($tmp)) { [System.IO.File]::Delete($tmp) }
  }
}

function Backup-UabsMcpFile {
  <# Copy $Path to $Path.bak-mcp-<stamp>; never overwrite an earlier backup
     (two writes in the same second used to replace the pre-edit copy). #>
  param([string]$Path)
  $base = "$Path.bak-mcp-$(Get-Date -Format yyyyMMdd-HHmmss)"
  $dest = $base; $n = 2
  while (Test-UabsPath -LiteralPath $dest) { $dest = "$base-$n"; $n++ }
  Copy-Item -LiteralPath $Path -Destination $dest
  return $dest
}

function ConvertFrom-UabsJsonText {
  <# Case-sensitive, order-preserving parse into Dictionary[string,object] and
     object[]. Windows PowerShell's ConvertFrom-Json compares keys without case
     and throws on ~/.claude.json, which records each project under the exact
     cwd spelling ("Ai documentation" and "Ai Documentation" both occur). #>
  param([string]$Text)
  if ($PSVersionTable.PSEdition -ne 'Core') {
    Add-Type -AssemblyName System.Web.Extensions
    $serializer = New-Object System.Web.Script.Serialization.JavaScriptSerializer
    $serializer.MaxJsonLength = [int]::MaxValue
    $serializer.RecursionLimit = 1000
    return ,$serializer.DeserializeObject($Text)
  }
  $document = [System.Text.Json.JsonDocument]::Parse($Text)
  try { return ,(ConvertFrom-UabsJsonElement $document.RootElement) } finally { $document.Dispose() }
}

function ConvertFrom-UabsJsonElement($Element) {
  switch ([string]$Element.ValueKind) {
    'Object' {
      $map = New-Object 'System.Collections.Generic.Dictionary[string,object]'
      foreach ($p in $Element.EnumerateObject()) { $map[$p.Name] = ConvertFrom-UabsJsonElement $p.Value }
      return ,$map
    }
    'Array' { return ,@($Element.EnumerateArray() | ForEach-Object { ,(ConvertFrom-UabsJsonElement $_) }) }
    'String' { return $Element.GetString() }
    'Number' { $l = 0L; if ($Element.TryGetInt64([ref]$l)) { return $l }; return $Element.GetDecimal() }
    'True' { return $true }
    'False' { return $false }
    default { return $null }
  }
}

function ConvertTo-UabsJsonText {
  <# JSON.stringify(value, null, 2) layout: what Claude, Kimi and Node tools
     write. -Compress gives one line. Non-ASCII is kept, not \u-escaped. #>
  param($Value, [string]$Indent = '', [switch]$Compress)
  if ($null -eq $Value) { return 'null' }
  if ($Value -is [bool]) { if ($Value) { return 'true' } else { return 'false' } }
  if ($Value -is [string] -or $Value -is [char]) {
    $s = [string]$Value
    if ($s -notmatch '["\\\x00-\x1f]') { return '"' + $s + '"' }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append('"')
    # Ordinal code points: switch/-eq compare culture-sensitively, where control
    # characters are ignorable and an em dash "equals" a newline.
    foreach ($ch in $s.ToCharArray()) {
      $code = [int]$ch
      if ($code -eq 34) { [void]$sb.Append('\"') }
      elseif ($code -eq 92) { [void]$sb.Append('\\') }
      elseif ($code -eq 10) { [void]$sb.Append('\n') }
      elseif ($code -eq 13) { [void]$sb.Append('\r') }
      elseif ($code -eq 9) { [void]$sb.Append('\t') }
      elseif ($code -eq 8) { [void]$sb.Append('\b') }
      elseif ($code -eq 12) { [void]$sb.Append('\f') }
      elseif ($code -lt 32) { [void]$sb.Append(('\u{0:x4}' -f $code)) }
      else { [void]$sb.Append($ch) }
    }
    [void]$sb.Append('"')
    return $sb.ToString()
  }
  if ($Value -is [System.Enum]) { return '"' + [string]$Value + '"' }
  if ($Value -is [datetime]) { return '"' + $Value.ToString('o', [Globalization.CultureInfo]::InvariantCulture) + '"' }
  if ($Value -is [double] -or $Value -is [single]) { return $Value.ToString('R', [Globalization.CultureInfo]::InvariantCulture) }
  if ($Value -is [ValueType]) { return ([IFormattable]$Value).ToString($null, [Globalization.CultureInfo]::InvariantCulture) }
  $inner = $Indent + '  '
  $nl = $(if ($Compress) { '' } else { "`n" })
  $sep = $(if ($Compress) { ':' } else { ': ' })
  $lead = $(if ($Compress) { '' } else { $inner })
  $close = $(if ($Compress) { '' } else { $Indent })
  # Explicit loops into a List: pipeline output unrolls one-element arrays.
  $items = New-Object System.Collections.Generic.List[string]
  if ($Value -is [System.Collections.IDictionary]) {
    foreach ($key in @($Value.Keys)) {
      $items.Add($lead + (ConvertTo-UabsJsonText ([string]$key)) + $sep + (ConvertTo-UabsJsonText -Value $Value[$key] -Indent $inner -Compress:$Compress))
    }
    if (-not $items.Count) { return '{}' }
    return '{' + $nl + ($items -join (',' + $nl)) + $nl + $close + '}'
  }
  if ($Value -is [System.Management.Automation.PSCustomObject]) {
    foreach ($prop in $Value.PSObject.Properties) {
      $items.Add($lead + (ConvertTo-UabsJsonText $prop.Name) + $sep + (ConvertTo-UabsJsonText -Value $prop.Value -Indent $inner -Compress:$Compress))
    }
    if (-not $items.Count) { return '{}' }
    return '{' + $nl + ($items -join (',' + $nl)) + $nl + $close + '}'
  }
  if ($Value -is [System.Collections.IEnumerable]) {
    foreach ($item in $Value) { $items.Add($lead + (ConvertTo-UabsJsonText -Value $item -Indent $inner -Compress:$Compress)) }
    if (-not $items.Count) { return '[]' }
    return '[' + $nl + ($items -join (',' + $nl)) + $nl + $close + ']'
  }
  return ConvertTo-UabsJsonText ([string]$Value)
}

function Read-UabsJsonDocument {
  <# Parsed document as Dictionary[string,object], or an empty one when the
     file is absent. A malformed file throws: callers must not overwrite it. #>
  param([string]$Path)
  $empty = New-Object 'System.Collections.Generic.Dictionary[string,object]'
  if (-not (Test-UabsPath -LiteralPath $Path -PathType Leaf)) { return ,$empty }
  $text = [IO.File]::ReadAllText($Path)
  if (-not $text.Trim()) { return ,$empty }
  $doc = ConvertFrom-UabsJsonText $text
  if ($doc -isnot [System.Collections.IDictionary]) { throw ('JSON root is not an object: ' + $Path) }
  return ,$doc
}

function Write-UabsJsonDocument {
  <# Back up, then write the dictionary in the file's own Node-style layout and
     newline convention. Unchanged keys keep their spelling, order and case. #>
  param([string]$Path, $Document)
  $dir = Split-Path -Parent $Path
  if ($dir -and -not (Test-UabsPath -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
  $newline = "`n"; $trailing = ''
  if (Test-UabsPath -LiteralPath $Path) {
    $old = [IO.File]::ReadAllText($Path)
    if ($old.Contains("`r`n")) { $newline = "`r`n" }
    if ($old.EndsWith("`n")) { $trailing = $newline }
    [void](Backup-UabsMcpFile -Path $Path)
  }
  $text = (ConvertTo-UabsJsonText $Document) -replace "`n", $newline
  Set-Utf8NoBom -Path $Path -Text ($text + $trailing)
}

function Get-UabsAppDataRoot {
  <# %APPDATA% / %LOCALAPPDATA% first: every other path in this pack comes from
     an environment variable, and GetFolderPath returns an EMPTY STRING when the
     folder does not exist -- which is not an error, but does make the next
     Join-UabsPath throw and take the whole run with it. #>
  param([ValidateSet('Roaming', 'Local')][string]$Which)
  $fromEnv = if ($Which -eq 'Roaming') { $env:APPDATA } else { $env:LOCALAPPDATA }
  if ($fromEnv) { return $fromEnv }
  $folder = if ($Which -eq 'Roaming') { 'ApplicationData' } else { 'LocalApplicationData' }
  $resolved = [Environment]::GetFolderPath($folder)
  if ([string]::IsNullOrEmpty($resolved)) { return '' }
  return $resolved
}

function Get-ClaudeDesktopConfigPath {
  # Claude Desktop ships as either a normal install (%APPDATA%\Claude) or a
  # Microsoft Store package. Its MCP surface is claude_desktop_config.json;
  # ~/.claude.json only feeds Claude Code CLI sessions, so a desktop-only user
  # would otherwise get no servers at all.
  #
  # Both roots are checked for emptiness before use. "Claude Desktop is not
  # installed" is the right answer when a folder does not resolve; a crash
  # inside this helper is not.
  $roaming = Get-UabsAppDataRoot -Which 'Roaming'
  if ($roaming) {
    $normal = Join-UabsPath $roaming 'Claude\claude_desktop_config.json'
    if (Test-UabsPath -LiteralPath $normal -PathType Leaf) { return $normal }
  }
  $local = Get-UabsAppDataRoot -Which 'Local'
  if (-not $local) { return $null }
  $packages = Join-UabsPath $local 'Packages'
  if (-not (Test-UabsPath -LiteralPath $packages)) { return $null }
  return Get-ChildItem -LiteralPath $packages -Directory -Filter 'Claude_*' -ErrorAction SilentlyContinue |
    ForEach-Object { Join-UabsPath $_.FullName 'LocalCache\Roaming\Claude\claude_desktop_config.json' } |
    Where-Object { Test-UabsPath -LiteralPath $_ -PathType Leaf } |
    Select-Object -First 1
}

function Get-UabsMcpTargets {
  @{
    'Claude' = @{ Path = Join-UabsPath $env:USERPROFILE '.claude.json'; Section = 'mcpServers'; Style = 'json'; Desktop = $true }
    'Kimi'   = @{ Path = Join-UabsPath $env:USERPROFILE '.kimi-code\mcp.json'; Section = 'mcpServers'; Style = 'json'; Desktop = $false }
    'Grok'   = @{ Path = Join-UabsPath $env:USERPROFILE '.grok\config.toml'; Section = 'mcp_servers'; Style = 'toml'; Desktop = $false }
    'Codex'  = @{ Path = Join-UabsPath $env:USERPROFILE '.codex\config.toml'; Section = 'mcp_servers'; Style = 'toml'; Desktop = $false }
    # Antigravity reads mcpServers from one JSON file, globally or per workspace
    # (.agents/mcp_config.json). Streamable HTTP only - no legacy SSE entries.
    # Resolve through the provider home so ANTIGRAVITY_HOME can redirect it.
    'Antigravity' = @{ Path = $(if ($env:ANTIGRAVITY_HOME) { Join-UabsPath $env:ANTIGRAVITY_HOME 'mcp_config.json' } else { Join-UabsPath $env:USERPROFILE '.gemini\config\mcp_config.json' }); Section = 'mcpServers'; Style = 'json'; Desktop = $false }
  }
}

function Get-UabsProviderProjectTarget {
  <# Where a provider keeps MCP servers for ONE project, or $null when it keeps
     them only machine-wide. Each answer was verified against the installed CLI,
     not recalled:

       Claude  projects["<abs>"].mcpServers in ~/.claude.json -- where
               `claude mcp add --scope local` writes, and what `claude mcp list`
               reads back inside that directory. Chosen over the project's
               .mcp.json because it leaves no file in the user's repository and
               raises no trust prompt.
       Grok    <project>\.grok\config.toml -- `grok mcp add -s project`. This one
               is a file in the project, because grok-cli has no other form.
       Codex   <project>\.codex\config.toml, loaded only in trusted projects.
               Verified with codex-cli 0.152.0 in isolated trusted/untrusted homes.
               Never grant project trust from an installer.
       Kimi    none found. `kimi doctor` in a project holding .kimi-code/mcp.json
               reported only the home configs.
       Hermes  native named profiles exist, but they are not bound to a project
               path; Migrate-HermesProfiles.ps1 owns default/code/roblox/skyrim/creative.
       Antigravity <project>\.agents\mcp_config.json (per-workspace mcpServers). #>
  param([string]$Provider, [string]$ProjectPath)
  if ([string]::IsNullOrEmpty($ProjectPath)) { return $null }
  switch ($Provider) {
    'Claude' {
      return @{
        Style      = 'json'
        Path       = (Join-UabsPath $env:USERPROFILE '.claude.json')
        Section    = 'mcpServers'
        ProjectKey = $ProjectPath.TrimEnd('\', '/')
      }
    }
    'Grok' {
      return @{
        Style      = 'toml'
        Path       = (Join-UabsPath $ProjectPath '.grok\config.toml')
        Section    = 'mcp_servers'
        ProjectKey = ''
      }
    }
    'Codex' {
      return @{
        Style      = 'toml'
        Path       = (Join-UabsPath $ProjectPath '.codex\config.toml')
        Section    = 'mcp_servers'
        ProjectKey = ''
      }
    }
    'Antigravity' {
      return @{
        Style      = 'json'
        Path       = (Join-UabsPath $ProjectPath '.agents\mcp_config.json')
        Section    = 'mcpServers'
        ProjectKey = ''
      }
    }
  }
  return $null
}

function Test-UabsServerIsProjectBound {
  <# True when the server cannot exist outside one project: its command or its
     arguments are resolved from {project}. Unity-MCP is the case -- the server
     executable is generated inside that project's Library folder, so a
     machine-wide entry for it would be a path that is wrong everywhere else.
     project_args are deliberately not consulted: those are only appended when
     the entry IS project-scoped. #>
  param($Server)
  # A loopback editor endpoint can only be meaningful in the project whose
  # editor owns it, whatever its URL looks like.
  if ($Server.Contains('project_only') -and $Server['project_only']) { return $true }
  $parts = @([string]$Server['command']) + @($Server['args'])
  if ($Server.Contains('args_by_provider') -and $Server['args_by_provider']) {
    foreach ($k in $Server['args_by_provider'].Keys) { $parts += @($Server['args_by_provider'][$k]) }
  }
  foreach ($p in $parts) { if ([string]$p -like '*{project}*') { return $true } }
  return $false
}

function Get-UabsProviderNoProjectScope {
  <# The exact reason, so a skipped provider is a decision the user can read
     rather than a capability that silently went missing. #>
  param([string]$Provider)
  switch ($Provider) {
    'Kimi'   { return 'kimi-code reads only %USERPROFILE%\.kimi-code\mcp.json' }
    'Hermes' { return 'Hermes has native named profiles, but no project-path MCP scope; use Migrate-HermesProfiles.ps1 for default/code/roblox/skyrim/creative' }
  }
  return ('{0} has no project-scoped MCP config' -f $Provider)
}

function Get-UabsClaudeProjectKeys {
  <# Claude Code keys a project by the working directory string as its shell
     reported it, and ~/.claude.json on this machine holds both
     a backslash form and a slash form of the same tree -- one written from
     PowerShell, one from a POSIX shell. Write the Windows form, and mirror
     into a slash form
     only when the file already has one, so an entry is never invisible in
     whichever shell the user actually opens. #>
  param([string]$ProjectPath, [string]$ConfigPath)
  # Windows paths are case-insensitive but Claude keys them by the spelling it
  # saw, so "Ai documentation" and "Ai Documentation" can both exist: mirror
  # into every existing spelling of the same folder too.
  $canonical = $ProjectPath.TrimEnd('\', '/')
  $keys = @($canonical)
  $slash = $canonical -replace '\\', '/'
  if (Test-UabsPath -LiteralPath $ConfigPath -PathType Leaf) {
    try {
      $existing = Read-UabsJsonDocument -Path $ConfigPath
      if ($existing.ContainsKey('projects') -and $existing['projects'] -is [System.Collections.IDictionary]) {
        foreach ($key in @($existing['projects'].Keys)) {
          $plain = ([string]$key).TrimEnd('\', '/')
          if (($plain -ieq $canonical -or $plain -ieq $slash) -and $keys -cnotcontains $key) { $keys += [string]$key }
        }
      }
    } catch { }
  }
  # Unrolled on purpose: callers collect with @(...); ,@() nested the array and
  # turned two spellings into one "A B" key.
  return $keys
}

function Get-UabsUnityMcpSettings {
  <# The Unity-MCP plugin (1.x) keeps its connection in the project's
     UserSettings\AI-Game-Developer-Config.json: the port it listens for the
     agent-started server on (deterministic per project path), the timeout, and
     whether it connects to the vendor's cloud relay or to a local server. The
     stdio server must be started with that same port, or it advertises no
     tools. Returns $null when the project has no readable settings yet. #>
  param([string]$ProjectPath)
  if ([string]::IsNullOrEmpty($ProjectPath)) { return $null }
  $file = Join-UabsPath $ProjectPath.TrimEnd('\', '/') 'UserSettings\AI-Game-Developer-Config.json'
  if (-not (Test-UabsPath -LiteralPath $file -PathType Leaf)) { return $null }
  try { $doc = [IO.File]::ReadAllText($file) | ConvertFrom-Json } catch { return $null }
  $port = $null
  if ($doc.host -and ([string]$doc.host) -match ':(\d{2,5})(/|$)') { $port = [int]$Matches[1] }
  if (-not $port) { return $null }
  $timeout = 10000
  if ($doc.timeoutMs -and ([string]$doc.timeoutMs) -match '^\d+$') { $timeout = [int]$doc.timeoutMs }
  return [pscustomobject]@{
    Port = $port; TimeoutMs = $timeout
    ConnectionMode = [string]$doc.connectionMode; Transport = [string]$doc.transportMethod; File = $file
  }
}

function Expand-UabsTemplate {
  <# Expand %ENVVAR%, the {project} placeholder, {pack} (this bundle's folder) and the Unity-MCP
     placeholders {unity_port} / {unity_timeout_ms} read from that project's settings.
     Returns '' for empty input, or when a placeholder cannot be resolved, so
     callers can test the result rather than guarding every call. #>
  param([string]$Text, [string]$ProjectPath)
  if ([string]::IsNullOrEmpty($Text)) { return '' }
  $out = [Environment]::ExpandEnvironmentVariables($Text)
  if ($out -like '*{pack}*') { $out = $out.Replace('{pack}', (Split-Path -Parent $PSScriptRoot)) }
  if ($out -like '*{project}*') {
    if ([string]::IsNullOrEmpty($ProjectPath)) { return '' }
    $out = $out.Replace('{project}', $ProjectPath.TrimEnd('\', '/'))
  }
  if ($out -like '*{unity_port}*' -or $out -like '*{unity_timeout_ms}*') {
    $unity = Get-UabsUnityMcpSettings -ProjectPath $ProjectPath
    if (-not $unity) { return '' }
    $out = $out.Replace('{unity_port}', [string]$unity.Port).Replace('{unity_timeout_ms}', [string]$unity.TimeoutMs)
  }
  # Fresh Windows installs can own a real Python through py, Hermes, Forge, or
  # WindowsApps without exposing a working bare `python` command on this PATH.
  if ($out -ieq 'python' -and (Get-Command Get-UabsPythonExecutable -CommandType Function -ErrorAction SilentlyContinue)) {
    $python = Get-UabsPythonExecutable
    if ($python) { $out = $python }
  }
  return $out
}

function Test-UabsCommandAvailable {
  <# A bare name is looked up on PATH; anything that looks like a path must
     exist as a file. A server whose command cannot run is worse than an absent
     one -- the provider shows no tools and says nothing about why. #>
  param([string]$Command, [string]$ProjectPath)
  $resolved = Expand-UabsTemplate -Text $Command -ProjectPath $ProjectPath
  if ([string]::IsNullOrEmpty($resolved)) { return $false }
  if ($resolved -match '[\\/]') { return (Test-UabsPath -LiteralPath $resolved -PathType Leaf) }
  return [bool](Get-Command $resolved -ErrorAction SilentlyContinue)
}

function Test-UabsAnyPath {
  param([string[]]$Paths, [string]$ProjectPath)
  foreach ($p in @($Paths)) {
    $resolved = Expand-UabsTemplate -Text $p -ProjectPath $ProjectPath
    if ([string]::IsNullOrEmpty($resolved)) { continue }
    # Non-literal on purpose: these entries carry a '*' for a version segment.
    if (Get-Item -Path $resolved -ErrorAction SilentlyContinue) { return $true }
  }
  return $false
}

function Test-UabsUnrealMcpPluginRoot {
  <# Unreal Engine 5.9 ships the Unreal MCP server as two Experimental editor
     plugins: ModelContextProtocol (the server) and Toolsets\AllToolsets (the
     toolsets). There is no standalone executable to look for -- an engine root
     either carries both plugin descriptors or it cannot serve Unreal MCP. #>
  param([string]$Root)
  if ([string]::IsNullOrEmpty($Root)) { return $false }
  $experimental = Join-UabsPath (Join-UabsPath (Join-UabsPath $Root 'Engine') 'Plugins') 'Experimental'
  $mcp = Join-UabsPath $experimental 'ModelContextProtocol\ModelContextProtocol.uplugin'
  $tools = Join-UabsPath $experimental 'Toolsets\AllToolsets\AllToolsets.uplugin'
  return ((Test-UabsPath -LiteralPath $mcp -PathType Leaf) -and (Test-UabsPath -LiteralPath $tools -PathType Leaf))
}

function Get-UabsUnrealMcpRoots {
  <# Candidate engine roots. UABS_UNREAL_ROOT is the sole root when set (tests
     and custom installs); otherwise Epic's LauncherInstalled.dat lists every
     launcher-installed engine location. #>
  if ($env:UABS_UNREAL_ROOT) { return @($env:UABS_UNREAL_ROOT) }
  $roots = @()
  if ($env:ProgramData) {
    $dat = Join-UabsPath $env:ProgramData 'Epic\UnrealEngineLauncher\LauncherInstalled.dat'
    if (Test-UabsPath -LiteralPath $dat -PathType Leaf) {
      try {
        $doc = [IO.File]::ReadAllText($dat) | ConvertFrom-Json
        foreach ($inst in @($doc.InstallationList)) {
          $loc = [string]$inst.InstallLocation
          if ($loc -and (@($roots) -notcontains $loc)) { $roots += $loc }
        }
      } catch { }
    }
  }
  return @($roots)
}

function Test-UabsServerRequirement {
  <# Returns @{ Ok = bool; Reason = string }. Reason is what gets printed when
     a profile is skipped, so it names the missing thing, not just 'skipped'. #>
  param($Server, [string]$ProjectPath)
  $req = $null
  if ($Server.Contains('requires')) { $req = $Server['requires'] }
  if (-not $req) { return @{ Ok = $true; Reason = '' } }

  if ($req.Contains('command') -and $req['command']) {
    if (-not (Test-UabsCommandAvailable -Command $req['command'] -ProjectPath $ProjectPath)) {
      return @{ Ok = $false; Reason = ("command not found: {0}" -f $req['command']) }
    }
  }
  if ($req.Contains('any_path') -and $req['any_path']) {
    if (-not (Test-UabsAnyPath -Paths @($req['any_path']) -ProjectPath $ProjectPath)) {
      return @{ Ok = $false; Reason = ("host application not installed (looked for {0})" -f (@($req['any_path'])[0])) }
    }
  }
  if ($req.Contains('env') -and $req['env']) {
    if (-not [Environment]::GetEnvironmentVariable($req['env'])) {
      return @{ Ok = $false; Reason = ("{0} is not set" -f $req['env']) }
    }
  }
  if ($req.Contains('project_rel') -and $req['project_rel']) {
    if ([string]::IsNullOrEmpty($ProjectPath)) {
      return @{ Ok = $false; Reason = 'project-scoped server needs -Path <project directory>' }
    }
    $full = Join-UabsPath $ProjectPath $req['project_rel']
    if (-not (Test-UabsPath -LiteralPath $full)) {
      return @{ Ok = $false; Reason = ("not present in this project: {0}" -f $req['project_rel']) }
    }
  }
  if ($req.Contains('unity_local_stdio') -and $req['unity_local_stdio']) {
    # A new 1.x project connects to the vendor's cloud relay by default. A
    # local stdio entry would then start a server the editor never reaches,
    # and the agent sees no tools without being told why.
    $unity = Get-UabsUnityMcpSettings -ProjectPath $ProjectPath
    if (-not $unity) {
      return @{ Ok = $false; Reason = 'Unity-MCP has not written UserSettings\AI-Game-Developer-Config.json yet: open the project in Unity once after installing the plugin' }
    }
    if ($unity.ConnectionMode -ine 'Custom' -or $unity.Transport -ine 'stdio') {
      return @{ Ok = $false; Reason = ("Unity-MCP is set to connection '{0}', transport '{1}'; a local entry needs Custom and stdio (in Unity: Window > AI Game Dev)" -f $unity.ConnectionMode, $unity.Transport) }
    }
  }
  if ($req.Contains('unreal_mcp') -and $req['unreal_mcp']) {
    # The server is built into Unreal Engine 5.9; nothing is installed here.
    # Both plugin descriptors must exist under an engine root, otherwise the
    # entry would point at a port no editor can open.
    $found = $false
    foreach ($root in @(Get-UabsUnrealMcpRoots)) {
      if (Test-UabsUnrealMcpPluginRoot -Root $root) { $found = $true; break }
    }
    if (-not $found) {
      return @{ Ok = $false; Reason = 'Unreal Engine 5.9 Unreal MCP plugins (ModelContextProtocol + Toolsets/AllToolsets) not found under the engine root; install Unreal Engine 5.9 or set UABS_UNREAL_ROOT' }
    }
  }
  return @{ Ok = $true; Reason = '' }
}

function Find-UabsBrowserExe {
  <# Stock-browser probe for servers whose extra arg is a browser exe
     (playwright-mcp's --executable-path): with no env override the server
     defaults to the Google Chrome channel and fails outright on a machine
     with no Chrome (Edge-only Windows installs). Chrome first, then Edge,
     ProgramFiles and ProgramFiles(x86) each; $null when neither exists.
     -Roots is injectable so tests can use stub trees. #>
  param([string[]]$Roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}))
  $relative = @(
    'Google\Chrome\Application\chrome.exe',
    'Microsoft\Edge\Application\msedge.exe'
  )
  foreach ($rel in $relative) {
    foreach ($root in $Roots) {
      if ($root) {
        $candidate = Join-UabsPath $root $rel
        if (Test-UabsPath -LiteralPath $candidate -PathType Leaf) { return $candidate }
      }
    }
  }
  return $null
}

function Resolve-UabsServerArgs {
  param($Server, [string]$Provider, [string]$ProjectPath, [string]$Scope = 'project')
  # Not $args: that is an automatic variable inside a function.
  $argv = $Server['args']
  if ($Server.Contains('args_by_provider') -and $Server['args_by_provider']) {
    $byProvider = $Server['args_by_provider']
    if ($byProvider.Contains($Provider)) { $argv = $byProvider[$Provider] }
  }
  # A server that has to know its project gets told, but only in the form that
  # can be true where the entry lands. Serena takes `--project <path>` for a
  # registration written for one known project, and `--project-from-cwd` for a
  # machine-wide one -- a baked absolute path in a global config would activate
  # that one project in every unrelated session.
  $argv = @($argv)
  if ($Scope -eq 'global') {
    if ($Server.Contains('global_args') -and $Server['global_args']) { $argv += @($Server['global_args']) }
  } elseif ($ProjectPath -and $Server.Contains('project_args') -and $Server['project_args']) {
    $argv += @($Server['project_args'])
  }
  if ($Server.Contains('extra_args_env') -and $Server['extra_args_env']) {
    $extra = [Environment]::GetEnvironmentVariable($Server['extra_args_env'])
    if (-not $extra -and $Server.Contains('extra_args_template') -and $Server['extra_args_template'] -and
        @($Server['extra_args_template']) -contains '--executable-path') {
      # The value is a browser exe (playwright-mcp): with the env var unset the
      # server defaults to the Chrome channel and dies where Chrome is absent.
      # Probe a stock browser instead of writing an entry that cannot start;
      # the env var always wins when it is set.
      $extra = Find-UabsBrowserExe
      if ($extra -and (Get-Command Write-UabsWarn -ErrorAction SilentlyContinue)) {
        Write-UabsWarn ("{0}: {1} unset - auto-detected stock browser for --executable-path: {2} (set {1} to override)" -f $Server['command'], $Server['extra_args_env'], $extra)
      }
    }
    if ($extra -and $Server.Contains('extra_args_template')) {
      foreach ($part in @($Server['extra_args_template'])) {
        $argv += ([string]$part).Replace('{value}', $extra)
      }
    }
  }
  # Comma operator, not plain @(): `return` unrolls a pipeline, so a
  # one-argument server ('uvx blender-mcp') came back as a bare string and
  # was written into JSON as "args": "blender-mcp".
  $expanded = @(@($argv) | ForEach-Object { Expand-UabsTemplate -Text ([string]$_) -ProjectPath $ProjectPath })
  return ,@(Resolve-UabsUvPythonArgs -Command $Server['command'] -Arguments $expanded)
}

function Resolve-UabsServerEnv {
  <# Only variables that are actually set get written. An env block naming a
     variable with no value is indistinguishable, to the server, from a user who
     typed their key wrong. #>
  param($Server)
  $out = @{}
  if ($Server.Contains('env_static') -and $Server['env_static']) {
    foreach ($k in $Server['env_static'].Keys) {
      $out[[string]$k] = [string]$Server['env_static'][$k]
    }
  }
  $names = @()
  if ($Server.Contains('key') -and $Server['key']) { $names += $Server['key'] }
  if ($Server.Contains('env_passthrough') -and $Server['env_passthrough']) { $names += @($Server['env_passthrough']) }
  foreach ($n in ($names | Select-Object -Unique)) {
    $v = [Environment]::GetEnvironmentVariable($n)
    if ($v) { $out[$n] = $v }
  }
  return $out
}

function Test-UabsManagedVariable {
  <# Does the bundle alone decide about this variable of a server? The path of a forge is gone
     when the forge is; every other name in an existing entry can be the user's. #>
  param($Server, [string]$Name)
  if ($Server -and $Server.Contains('env_owned') -and @($Server['env_owned']) -ccontains $Name) { return $true }
  return [bool]($Server -and $Server.Contains('env_static') -and $Server['env_static'] -and @($Server['env_static'].Keys) -ccontains $Name)
}

# ---- removal ---------------------------------------------------------------
# One function serves two callers: retiring a withdrawn package (matched on a
# text literal inside the entry) and disabling a profile (matched on the server
# name). Keying only on the name was the bug that would have left every existing
# machine on a dead GitHub package forever -- the name stays valid while the
# command behind it rots.

function Test-UabsTextMatchesAny {
  param([string]$Text, [string[]]$Literals)
  foreach ($lit in @($Literals)) {
    if ($lit -and $Text -and $Text.Contains($lit)) { return $true }
  }
  return $false
}

function Get-UabsJsonScopeContainer {
  <# Returns the object that holds the server section: the document itself for a
     machine-wide entry, or projects["<abs path>"] for a project-scoped one.
     Returns $null when -Create was not asked for and the project is absent. #>
  param($Json, [string]$ProjectKey, [switch]$Create)
  # $Json is a Read-UabsJsonDocument dictionary; project keys match exactly.
  if (-not $ProjectKey) { return ,$Json }
  if (-not $Json.ContainsKey('projects') -or $Json['projects'] -isnot [System.Collections.IDictionary]) {
    if (-not $Create) { return $null }
    $Json['projects'] = New-Object 'System.Collections.Generic.Dictionary[string,object]'
  }
  $projects = $Json['projects']
  if (-not $projects.ContainsKey($ProjectKey) -or $projects[$ProjectKey] -isnot [System.Collections.IDictionary]) {
    if (-not $Create) { return $null }
    $projects[$ProjectKey] = New-Object 'System.Collections.Generic.Dictionary[string,object]'
  }
  return ,$projects[$ProjectKey]
}

function Get-UabsJsonSection {
  <# The server map in a scope container, or $null. #>
  param($Container, [string]$Section, [switch]$Create)
  if ($null -eq $Container) { return $null }
  if (-not $Container.ContainsKey($Section) -or $Container[$Section] -isnot [System.Collections.IDictionary]) {
    if (-not $Create) { return $null }
    $Container[$Section] = New-Object 'System.Collections.Generic.Dictionary[string,object]'
  }
  return ,$Container[$Section]
}

function Remove-UabsMcpJson {
  <# With -Servers (the definitions behind -Ids), an entry the user made under such a name stays. #>
  param([string]$Path, [string]$Section, [string[]]$Ids = @(), [string[]]$MatchLiterals = @(), [switch]$CheckOnly, [string]$ProjectKey, [object[]]$Servers = @(), [string]$Provider)
  if (-not (Test-UabsPath -LiteralPath $Path -PathType Leaf)) { return @() }
  $doc = Read-UabsJsonDocument -Path $Path
  $sectionMap = Get-UabsJsonSection -Container (Get-UabsJsonScopeContainer -Json $doc -ProjectKey $ProjectKey) -Section $Section
  if ($null -eq $sectionMap) { return @() }
  $dropped = @()
  foreach ($name in @($sectionMap.Keys)) {
    $hit = ($Ids -ccontains $name)
    if ($hit -and $sectionMap[$name] -is [System.Collections.IDictionary]) {
      $server = @($Servers | Where-Object { $_ -and $_['id'] -ceq $name }) | Select-Object -First 1
      if ($server -and -not (Test-UabsBundleLaunch -Server $server -Launch (Get-UabsEntryLaunch $sectionMap[$name]))) { Write-UabsOwnEntryKept $Provider $name; continue }
    }
    if (-not $hit -and $MatchLiterals.Count) {
      $hit = Test-UabsTextMatchesAny -Text (ConvertTo-UabsJsonText $sectionMap[$name] -Compress) -Literals $MatchLiterals
    }
    if ($hit) { [void]$sectionMap.Remove($name); $dropped += $name }
  }
  if ($dropped.Count -and -not $CheckOnly) { Write-UabsJsonDocument -Path $Path -Document $doc }
  return $dropped
}

function Get-UabsTomlOwnLength($Blocks, [int]$Index) {
  <# How much of a table (a match of Get-UabsTomlServerPattern) is its own. Comments behind
     its last row belong to what follows, but between a table of the server's tools and
     the server's next table they are the server's. #>
  $m = $Blocks[$Index]
  if ((Get-UabsTomlSubTable $m.Groups['sub'].Value) -and $Index + 1 -lt $Blocks.Count) {
    $next = $Blocks[$Index + 1]
    if ($next.Index -eq $m.Index + $m.Length -and $next.Groups['name'].Value.Trim([char[]]@('"', "'")) -ceq $m.Groups['name'].Value.Trim([char[]]@('"', "'"))) {
      return $m.Value.TrimEnd([char[]]@("`r", "`n")).Length
    }
  }
  return (Get-UabsTomlRowsEnd $m.Value)
}

function Remove-UabsTomlServerText {
  <# The text without the named server tables, and the names it dropped. Names
     compare unquoted: TOML reads [s.x], [s."x"] and [s.'x'] as one table. #>
  param([string]$Text, [string]$Section, [string[]]$Ids = @(), [string[]]$MatchLiterals = @())
  $held = Protect-UabsTomlText $Text
  $Text = $held.Text
  # A table ends at the next line that IS a header, not at the next '['.
  # `args = ["-y", "..."]` contains a bracket, and matching to it truncated the
  # block before the package literal -- which is exactly what was being hunted.
  # The optional leading comment is the one-line note written above each
  # entry. Leaving it behind accumulates an orphan per enable/disable cycle.
  $pattern = Get-UabsTomlServerPattern $Section
  $blocks = [regex]::Matches($text, $pattern)
  # Sub-tables belong to their parent: dropping [x.github] but keeping
  # [x.github.env] leaves an orphan the TOML parser will reject or misread.
  $names = @()
  # A caller may pass the name as the file spells it, quotes included.
  $bareIds = @($Ids | ForEach-Object { ([string]$_).Trim([char[]]@('"', "'")) })
  foreach ($m in $blocks) {
    $name = $m.Groups['name'].Value.Trim([char[]]@('"', "'"))
    $hit = ($bareIds -ccontains $name)
    if (-not $hit -and $MatchLiterals.Count) {
      # What a comment names, such as a commented-out server beside this one, is not this one.
      $hit = Test-UabsTextMatchesAny -Text (Restore-UabsTomlText (Remove-UabsTomlComments $m.Value) $held) -Literals $MatchLiterals
    }
    if ($hit) { $names += $name }
  }
  $names = @($names | Select-Object -Unique)
  if ($names.Count) {
    $nl = if ($Text.Contains("`r`n")) { "`r`n" } else { "`n" }
    $breaks = [char[]]@("`r", "`n")
    for ($i = $blocks.Count - 1; $i -ge 0; $i--) {
      $m = $blocks[$i]
      $name = $m.Groups['name'].Value.Trim([char[]]@('"', "'"))
      if ($names -cnotcontains $name) { continue }
      # One blank line stays, or every enable/disable cycle would leave another run of them.
      $end = Get-UabsTomlOwnLength $blocks $i
      $before = $Text.Substring(0, $m.Index).TrimEnd($breaks)
      $after = $Text.Substring($m.Index + $end).TrimStart($breaks)
      $Text = $before + $(if ($before) { $nl + $(if ($after) { $nl }) }) + $after
    }
  }
  return [pscustomobject]@{ Text = (Restore-UabsTomlText $Text $held); Names = $names }
}

function Remove-UabsMcpToml {
  <# -Servers as in Remove-UabsMcpJson. #>
  param([string]$Path, [string]$Section, [string[]]$Ids = @(), [string[]]$MatchLiterals = @(), [switch]$CheckOnly, [object[]]$Servers = @(), [string]$Provider)
  if (-not (Test-UabsPath -LiteralPath $Path -PathType Leaf)) { return @() }
  $text = [IO.File]::ReadAllText($Path)
  foreach ($server in @($Servers | Where-Object { $_ -and $_['match'] -and $Ids -ccontains $_['id'] })) {
    $held = Protect-UabsTomlText $text
    $table = Find-UabsTomlServer -Text $held.Text -Section $Section -Id $server['id']
    if ($table.Success -and -not (Test-UabsBundleLaunch -Server $server -Launch (Get-UabsTomlLaunch $table.Value $held))) {
      Write-UabsOwnEntryKept $Provider $server['id']
      $Ids = @($Ids | Where-Object { $_ -cne $server['id'] })
    }
  }
  if (-not $Ids.Count -and -not $MatchLiterals.Count) { return @() }
  $r = Remove-UabsTomlServerText -Text $text -Section $Section -Ids $Ids -MatchLiterals $MatchLiterals
  if (-not $r.Names.Count -or $CheckOnly) { return $r.Names }
  [void](Backup-UabsMcpFile -Path $Path)
  Set-Utf8NoBom -Path $Path -Text $r.Text
  return $r.Names
}

# ---- addition --------------------------------------------------------------
# -Refresh brings an entry's transport (command, arguments, environment, pin) up
# to date; the user's tool filters and approvals are never a template target.
# Whether the server is on is the caller's question: with -KeepUserState (the
# installer and every other automatic run) a server the user switched off stays
# off, without it (Set-McpProfile -Enable) it is on afterwards.

function Get-UabsForeignTransportKeys {
  <# Settings that only the other kind of server takes: an app refuses a web setting beside a command. #>
  param([switch]$Url)
  if ($Url) { return @('env_vars', 'cwd') }
  return @('http_headers', 'env_http_headers', 'http_headers_helper', 'http_headers_helper_env_vars', 'headers', 'bearer_token', 'bearer_token_env_var', 'auth', 'scopes', 'oauth', 'oauth_resource', 'transport')
}

function Get-UabsEntryLaunch($Entry) {
  <# What an entry starts, one part per line: command and arguments, or the address
     (Antigravity and others spell that key differently). #>
  $names = @($Entry.Keys)
  return (@(foreach ($key in 'command', 'args', 'url', 'serverUrl', 'httpUrl') { if ($names -ccontains $key) { $Entry[$key] } }) -join "`n")
}

function Test-UabsBundleLaunch {
  <# Did the bundle write the entry with this launch? See `match` above.
     An entry that names nothing to start is damaged, not someone's choice. #>
  param($Server, [string]$Launch)
  if (-not $Server['match'] -or -not $Launch.Trim()) { return $true }
  $said = $Launch -replace '[\\/]+', '/'
  return [bool]@($Server['match'] | Where-Object { [regex]::IsMatch($said, '\A(?:' + $_ + ')\z', 'IgnoreCase, CultureInvariant') }).Count
}

function Get-UabsServerDefinition([string]$Id) {
  <# The bundle's own definition of a profile server, as a hashtable. #>
  if (-not $script:UabsServerDefinitions) {
    $script:UabsServerDefinitions = @{}
    $catalog = [IO.File]::ReadAllText((Join-UabsPath (Split-Path -Parent $PSScriptRoot) 'BUNDLED-TOOLS\PROFILES.json')) | ConvertFrom-Json
    foreach ($server in @($catalog.profiles | ForEach-Object { $_.servers })) {
      $row = @{}
      foreach ($property in $server.PSObject.Properties) { $row[$property.Name] = $property.Value }
      $script:UabsServerDefinitions[[string]$server.id] = $row
    }
  }
  return $script:UabsServerDefinitions[$Id]
}

# The entries this run left to the user, as "provider|id". A caller that records what the
# bundle registered clears it first and asks Select-UabsBundleServers afterwards.
$script:UabsKeptEntries = @{}

function Write-UabsOwnEntryKept([string]$Provider, [string]$Id) {
  $script:UabsKeptEntries["$Provider|$Id"] = $true
  Write-Host ("{0,-7} {1} starts something else than the bundle's server, so it is yours and stays as it is" -f $Provider, $Id) -ForegroundColor Yellow
}

function Select-UabsBundleServers([string]$Provider, [object[]]$Servers) {
  return @($Servers | Where-Object { -not $script:UabsKeptEntries.ContainsKey("$Provider|$($_['id'])") })
}

function Merge-UabsJsonServerEntry {
  <# The wanted entry plus the existing entry's other keys, in the existing
     order: a key the app moved is not a change. #>
  param([System.Collections.IDictionary]$Existing, [System.Collections.IDictionary]$Entry, [switch]$KeepUserState, $Server)
  $merged = New-Object 'System.Collections.Generic.Dictionary[string,object]'
  if (-not $Entry.Contains('url') -and $Existing.ContainsKey('env') -and $Existing['env'] -is [System.Collections.IDictionary]) {
    # Variables the user added stay beside the bundle's.
    $vars = New-Object 'System.Collections.Generic.Dictionary[string,object]'
    $wanted = if ($Entry.Contains('env')) { $Entry['env'] } else { @{} }
    foreach ($name in @($Existing['env'].Keys)) {
      if (@($wanted.Keys) -ccontains $name) { $vars[$name] = $wanted[$name] }
      elseif (-not (Test-UabsManagedVariable -Server $Server -Name $name)) { $vars[$name] = $Existing['env'][$name] }
    }
    foreach ($name in @($wanted.Keys)) { if (-not $vars.ContainsKey($name)) { $vars[$name] = $wanted[$name] } }
    if ($vars.Count) { $Entry['env'] = $vars }
  }
  $foreign = @(if ($Entry.Contains('url') -ne $Existing.ContainsKey('url')) { Get-UabsForeignTransportKeys -Url:$Entry.Contains('url') })
  foreach ($key in @($Existing.Keys)) {
    if ($Entry.Contains($key)) { $merged[$key] = $Entry[$key]; continue }
    if (@('type', 'url', 'command', 'args', 'env') -ccontains $key -or ($foreign -ccontains $key)) { continue }
    $switchedOff = ($key -ceq 'enabled' -and $Existing[$key] -eq $false) -or ($key -ceq 'disabled' -and $Existing[$key] -eq $true)
    if ($switchedOff -and -not $KeepUserState) { continue }
    $merged[$key] = $Existing[$key]
  }
  foreach ($key in @($Entry.Keys)) { if (-not $merged.ContainsKey($key)) { $merged[$key] = $Entry[$key] } }
  return $merged
}

function Add-UabsMcpJson {
  param(
    [string]$Path, [string]$Section, [object[]]$Servers, [string]$Provider,
    [switch]$Refresh, [switch]$CheckOnly, [string]$ProjectPath,
    [string]$ProjectKey, [string]$Scope = 'global', [switch]$KeepUserState
  )
  $doc = Read-UabsJsonDocument -Path $Path
  $sectionMap = Get-UabsJsonSection -Container (Get-UabsJsonScopeContainer -Json $doc -ProjectKey $ProjectKey -Create) -Section $Section -Create
  $added = @()
  foreach ($s in $Servers) {
    if ($s.Contains('url') -and $s['url']) {
      # Editor-side HTTP server: the application owns the endpoint, so there is
      # no command to start. Claude Code, Kimi and Antigravity all read
      # {"type":"http","url":...} (streamable HTTP; Antigravity rejects legacy
      # SSE entries).
      $entry = [ordered]@{
        type = 'http'
        url  = Expand-UabsTemplate -Text ([string]$s['url']) -ProjectPath $ProjectPath
      }
    } else {
      $entry = [ordered]@{
        command = Expand-UabsTemplate -Text $s['command'] -ProjectPath $ProjectPath
        args    = Resolve-UabsServerArgs -Server $s -Provider $Provider -ProjectPath $ProjectPath -Scope $Scope
      }
      $envBlock = Resolve-UabsServerEnv -Server $s
      if ($envBlock.Count) { $entry['env'] = $envBlock }
    }
    if ($sectionMap.ContainsKey($s['id'])) {
      $was = $sectionMap[$s['id']]
      $keyed = $was -is [System.Collections.IDictionary]
      if ($keyed -and -not (Test-UabsBundleLaunch -Server $s -Launch (Get-UabsEntryLaunch $was))) { Write-UabsOwnEntryKept $Provider $s['id']; continue }
      if (-not $Refresh) { continue }
      if ($keyed) {
        $entry = Merge-UabsJsonServerEntry -Existing $was -Entry $entry -KeepUserState:$KeepUserState -Server $s
      }
      # Rewriting a byte-identical entry is not a change. Reporting it as one is
      # noise; taking a timestamped backup for it is litter.
      $before = ConvertTo-UabsJsonText $sectionMap[$s['id']] -Compress
      $after  = ConvertTo-UabsJsonText $entry -Compress
      if ($before -ceq $after) { continue }
    }
    $sectionMap[$s['id']] = $entry
    $added += $s['id']
  }
  if ($added.Count -and -not $CheckOnly) { Write-UabsJsonDocument -Path $Path -Document $doc }
  return $added
}

function Get-UabsTomlHeaderLines([string]$Text) {
  <# The numbers of the lines that open a table; the last row of a nested list looks like one. #>
  $lines = New-Object 'Collections.Generic.HashSet[int]'
  foreach ($m in [regex]::Matches($Text, '(?m)^' + (Get-UabsTomlHeaderPattern))) {
    [void]$lines.Add($Text.Substring(0, $m.Index).Split("`n").Count - 1)
  }
  return , $lines
}

function Get-UabsTomlStrings([string]$Text) {
  <# Every "basic" and 'literal' string in the text, as the program reads it. #>
  return @([regex]::Matches($Text, '"(?:\\.|[^"\\])*"|''[^'']*''') | ForEach-Object {
    $value = $_.Value
    if ($value.StartsWith("'")) { $value = $value.Substring(1, $value.Length - 2) }
    else { try { $value = $value | ConvertFrom-Json } catch { } }
    [string]$value
  })
}

function Get-UabsTomlTableFingerprint([string]$Text) {
  <# What a server table means, however it is written. Codex saves the file again
     in its own spelling (sorted keys, 'literal' strings, 600 as 600.0, no empty
     args, its own `enabled = true`); none of that is a change, and neither are
     comments, whitespace or a quoted table name. #>
  $rows = New-Object System.Collections.Generic.List[string]
  $table = ''
  $Text = Remove-UabsTomlComments $Text
  $heads = Get-UabsTomlHeaderLines $Text
  $at = -1
  foreach ($line in ($Text -split '\r?\n')) {
    $at++
    if ($line -match '^[ \t]*(#.*)?$') { continue }
    if ($heads.Contains($at) -and $line -match '^[ \t]*\[(?<h>(?:"[^"\r\n]*"|''[^''\r\n]*''|[^\[\]"''\r\n])+)\][ \t]*(#.*)?$') {
      $table = $Matches['h'] -replace '(^|\.)(["''])([\w-]+)\2', '$1$3'
    } elseif ($line -match '^[ \t]*(?<up>(?:(?:[\w-]+|"[^"]*"|''[^'']*'')[ \t]*\.[ \t]*)*)(?<k>[\w-]+|"[^"]*"|''[^'']*'')[ \t]*=(?<v>.*)$') {
      # A dotted key (env.X = 1) is the key X of the table [..env].
      $up = ($Matches['up'] -replace '[ \t]', '') -replace '(^|\.)(["''])([\w-]+)\2', '$1$3'
      $rows.Add($table + $(if ($up) { '.' + $up.TrimEnd('.') }) + '|' + $Matches['k'].Trim([char[]]@('"', "'")) + '=' + $Matches['v'])
    } elseif ($rows.Count) { $rows[$rows.Count - 1] += "`n" + $line }   # a value over several lines
  }
  $quoted = '"(?:\\.|[^"\\])*"|''[^'']*'''
  # env = { X = "1" } is the row X of the table [..env] too.
  $rows = @(foreach ($row in $rows) {
    $inline = [regex]::Match($row, '(?s)\A(?<t>[^|]*)\|(?<k>env|http_headers|env_http_headers)=\s*\{(?<b>(?>(?:\s*(?:[\w-]+|' + $quoted + ')\s*=\s*(?:' + $quoted + ')\s*,?)*))\s*\}\s*\z')
    if (-not $inline.Success -or -not $inline.Groups['b'].Value.Trim()) { $row; continue }
    foreach ($pair in [regex]::Matches($inline.Groups['b'].Value, '(?<k>[\w-]+|' + $quoted + ')\s*=\s*(?<v>' + $quoted + ')')) {
      $inline.Groups['t'].Value + '.' + $inline.Groups['k'].Value + '|' + $pair.Groups['k'].Value.Trim([char[]]@('"', "'")) + '=' + $pair.Groups['v'].Value
    }
  })
  $meaning = @(foreach ($row in $rows) {
    # Whitespace inside quoted paths/arguments is data, not TOML formatting.
    $strings = @(Get-UabsTomlStrings $row | ForEach-Object { ConvertTo-Json -InputObject $_ -Compress })
    # Compare syntax separately from string data; TOML arrays allow a trailing comma.
    $shape = [regex]::Replace($row, $quoted, 'STRING') -replace '\s+', '' -replace ',\]', ']' -replace '=(-?\d+)\.0+$', '=$1'
    if ($shape -match '\|(enabled=true|args=\[\])$') { continue }
    $shape + '|' + ($strings -join '|')
  })
  [Array]::Sort($meaning, [StringComparer]::Ordinal)
  return ($meaning -join "`n")
}

function Get-UabsTomlSubTable([string]$Name) {
  <# 'tools' or 'tool_timeouts' for a sub-table (.tools.read, ."tool_timeouts") that
     holds approvals or limits of single tools: the user's. Nothing for .env and others. #>
  $first = [regex]::Match($Name, '\A[ \t]*\.[ \t]*(?:"(?<n>[^"]*)"|''(?<n>[^'']*)''|(?<n>[\w-]+))').Groups['n'].Value
  if (@('tools', 'tool_timeouts') -ccontains $first) { return $first }
}

function Get-UabsTomlServerPolicy {
  <# The part of a server's table family that is the user's, as in JSON: all but the
     transport (command, args, url, type, and the variables the bundle sets). Head holds
     the lines of its own table, Tools its tools.* and tool_timeouts sub-tables, Other
     further ones (http_headers), Env the lines of its variables by name, EnvNote the
     comments right above its env table. `enabled = true` is what an app writes by itself,
     not a policy; treating it as one froze context7 at 4.0.4 for months. Neither is a
     limit equal to the bundle's own: Codex saves 600 as 600.0, and reading that
     as the user's froze the toolbox's environment. A dotted key (env.X = 1,
     tools.y.approval_mode = "auto") counts by its first part. Switches, filters,
     approvals and limits of tools make a table Tuned: that one keeps its launcher in Codex.
     Url says which transport the server gets: an app refuses keys of the other one. #>
  param([string]$Table, [string]$ToolTimeout, [switch]$KeepUserState, [switch]$Url)
  $tunes = @('enabled', 'enabled_tools', 'disabled_tools', 'default_tools_approval_mode', 'required', 'tool_timeout_sec', 'tool_timeouts', 'tools')
  $drops = @('command', 'args', 'url', 'type', 'env') + (Get-UabsForeignTransportKeys -Url:$Url)
  $name = '(?:[\w-]+|"[^"]*"|''[^'']*'')'
  $head = @(); $tools = @(); $other = @(); $env_ = New-Object Collections.Specialized.OrderedDictionary ([StringComparer]::Ordinal); $before = @(); $where = ''; $take = $false; $tuned = $false
  $note = @(); $envNote = @(); $server = ''; $open = 0
  $heads = Get-UabsTomlHeaderLines $Table
  $at = -1
  foreach ($line in ($Table -split '\r?\n')) {
    $at++
    if ($heads.Contains($at) -and $line -match '^[ \t]*\[(?<h>(?:"[^"\r\n]*"|''[^''\r\n]*''|[^\[\]"''\r\n])+)\][ \t]*(#.*)?$') {
      # The first header is the server itself.
      $h = $Matches['h']
      if (-not $where) { $where = 'head'; $server = '\A[ \t]*' + ((@([regex]::Matches($h, '"[^"]*"|''[^'']*''|[\w-]+') | ForEach-Object { Get-UabsTomlNamePattern $_.Value.Trim([char[]]@('"', "'")) })) -join '[ \t]*\.[ \t]*') }
      else {
        $sub = [regex]::Replace($h, $server, '')
        if (Get-UabsTomlSubTable $sub) {
          if ($where -ne 'tools') { $tools += $note }
          if ($where -eq 'other') { $other = @($other | Select-Object -First ($other.Count - $note.Count)) }
          $where = 'tools'
        } else {
          if ($where -eq 'tools') { $tools = @($tools | Select-Object -First ($tools.Count - $note.Count)) }
          if ($where -eq 'other') { $other = @($other | Select-Object -First ($other.Count - $note.Count)) }
          $first = [regex]::Match($sub, '\A[ \t]*\.[ \t]*(?:"(?<n>[^"]*)"|''(?<n>[^'']*)''|(?<n>[\w-]+))').Groups['n'].Value
          $where = if ($first -ceq 'env') { 'env' } elseif ($drops -ccontains $first) { 'gone' } else { 'other' }
          if ($where -eq 'env') { $envNote = $note }
          if ($where -eq 'other') { $other += $note }
        }
      }
      $take = $false; $open = 0; $note = @(); $before = @()
      if ($where -eq 'tools') { $tools += $line }
      if ($where -eq 'other') { $other += $line }
      continue
    }
    if ($where -eq 'env') {
      # The comments and blank lines above a variable stay with it.
      if ($line -match ('^[ \t]*(?<k>' + $name + ')[ \t]*=')) { $env_[$Matches['k'].Trim([char[]]@('"', "'"))] = @($before) + $line; $before = @() }
      elseif ($line -match '^[ \t]*#' -or $before.Count) { $before += $line }
    }
    $note = if ($line -match '^[ \t]*#') { @($note) + $line } else { @() }
    if ($where -eq 'tools') { $tools += $line; continue }
    if ($where -eq 'other') { $other += $line; continue }
    if ($where -ne 'head') { continue }
    $bare = [regex]::Replace((Remove-UabsTomlComments $line), (Get-UabsTomlStringPattern), '')
    $depth = $bare.Split([char[]]'[{').Count - $bare.Split([char[]]']}').Count
    if ($open -gt 0) {  # a list or { .. } that runs over several lines, its comments included
      $open += $depth
      if ($take) { $head += $line }
      continue
    }
    if ($line -match '^[ \t]*(#.*)?$') { continue }
    $open = $depth
    if ($line -match ('^[ \t]*(?<k>' + $name + ')(?<more>(?:[ \t]*\.[ \t]*' + $name + ')*)[ \t]*=[ \t]*(?<v>.*)$')) {
      $key = $Matches['k'].Trim([char[]]@('"', "'"))
      $more = $Matches['more']; $raw = $Matches['v']
      $value = ($raw -replace '#.*$', '').Trim()
      $take = $drops -cnotcontains $key
      if ($key -ceq 'env') {
        if ($more) { $var = $more.Trim().TrimStart('.').Trim(); $env_[$var.Trim([char[]]@('"', "'"))] = @("$var = $raw") }
        else {
          foreach ($pair in [regex]::Matches((Remove-UabsTomlComments $raw), '(?<k>' + $name + ')[ \t]*=[ \t]*(?<v>' + (Get-UabsTomlValuePattern) + ')')) {
            $env_[$pair.Groups['k'].Value.Trim([char[]]@('"', "'"))] = @($pair.Value)
          }
        }
      }
      if ($key -ceq 'enabled' -and ($value -ceq 'true' -or -not $KeepUserState)) { $take = $false }
      if ($key -ceq 'tool_timeout_sec' -and $ToolTimeout -and ($value -replace '\.0+$', '') -eq $ToolTimeout) { $take = $false }
    }
    if ($take) {
      $head += $line
      if ($tunes -ccontains $key) { $tuned = $true }
    }
  }
  if ($Url) { $env_.Clear(); $envNote = @() }
  return [pscustomobject]@{ Head = @($head); Tools = (($tools -join "`r`n").TrimEnd()); Other = (($other -join "`r`n").TrimEnd()); Env = $env_; EnvNote = @($envNote); Tuned = ($tuned -or $tools.Count -gt 0) }
}

function Set-UabsTomlServerEnvText {
  <# One server's table family with the wanted variables set in its env table and
     everything else as it was. An inline env = { ... } or a dotted env.X = is
     left alone: a second env table beside it would be invalid TOML. #>
  param([string]$Table, [string]$Family, [string]$Header, [System.Collections.IDictionary]$Wanted, [string[]]$Gone = @())
  if (-not ($Wanted.Count + $Gone.Count) -or $Table -match '(?m)^[ \t]*(?:env|"env"|''env'')[ \t]*[=.]') { return $Table }
  $nl = if ($Table.Contains("`r`n")) { "`r`n" } else { "`n" }
  $names = @($Wanted.Keys | Sort-Object)
  $m = [regex]::Match($Table, '(?ms)^[ \t]*\[[ \t]*' + $Family + '[ \t]*\.[ \t]*' + (Get-UabsTomlNamePattern 'env') + '[ \t]*\][^\r\n]*(?<body>.*?)(?=^' + (Get-UabsTomlHeaderPattern) + '|\z)')
  if (-not $m.Success -and -not $Wanted.Count) { return $Table }
  if (-not $m.Success) {
    $lines = @("[$Header.env]") + @($names | ForEach-Object { $_ + ' = ' + (ConvertTo-UabsTomlString ([string]$Wanted[$_])) })
    return ($Table.TrimEnd() + $nl + $nl + ($lines -join $nl) + $nl + $nl)
  }
  $body = $m.Groups['body'].Value
  foreach ($name in $names) {
    $want = ConvertTo-UabsTomlString ([string]$Wanted[$name])
    $row = [regex]::Match($body, '(?m)^[ \t]*' + (Get-UabsTomlNamePattern $name) + '[ \t]*=[ \t]*(?<v>[^\r\n]*)')
    if (-not $row.Success) { $kept = $body.Substring(0, (Get-UabsTomlRowsEnd $body)); $body = $kept + $nl + $name + ' = ' + $want + $(if ($body.Length -gt $kept.Length) { $body.Substring($kept.Length) } else { $nl }); continue }
    $v = $row.Groups['v']
    if ((Get-UabsTomlTableFingerprint ('v = ' + $v.Value)) -cne (Get-UabsTomlTableFingerprint ('v = ' + $want))) {
      $body = $body.Substring(0, $v.Index) + $want + $body.Substring($v.Index + $v.Length)
    }
  }
  foreach ($name in $Gone) { $body = [regex]::Replace($body, '(?m)^[ \t]*' + (Get-UabsTomlNamePattern $name) + '[ \t]*=[^\r\n]*(?:\r?\n|\z)', '') }
  $g = $m.Groups['body']
  return ($Table.Substring(0, $g.Index) + $body + $Table.Substring($g.Index + $g.Length))
}

function Get-UabsTomlLaunchRows([string]$Table) {
  <# The command, args and url rows of a server's own table (its first one). #>
  $body = [regex]::Match($Table, '(?ms)\A(?:[ \t]*(?:#[^\r\n]*)?\r?\n)*[ \t]*\[[^\r\n]*.*?(?=^' + (Get-UabsTomlHeaderPattern) + '|\z)').Value
  return @([regex]::Matches($body, '(?m)' + (Get-UabsTomlRowPattern '(?<key>command|args|url)')))
}

function Get-UabsTomlLaunch([string]$Table, $Held) {
  <# Get-UabsEntryLaunch for a table; the app may have sorted its rows. #>
  $rows = @(Get-UabsTomlLaunchRows $Table)
  return (@(foreach ($key in 'command', 'args', 'url') {
    foreach ($row in $rows) {
      if ($row.Groups['key'].Value -ceq $key) { Get-UabsTomlStrings (Restore-UabsTomlText (Remove-UabsTomlComments $row.Groups['v'].Value) $Held) }
    }
  }) -join "`n")
}

function Find-UabsTomlServer([string]$Text, [string]$Section, [string]$Id) {
  <# A declared server: its table, the comments above it and the tables that follow as its own. #>
  $family = [regex]::Escape($Section) + '\.' + (Get-UabsTomlNamePattern $Id)
  return [regex]::Match($Text, '(?ms)' + (Get-UabsTomlNotePattern).Replace('?<note>', '?<own>') + '^[ \t]*\[' + $family + '\].*?(?=' + (Get-UabsTomlNotePattern) + '^(?![ \t]*\[' + $family + '\.)' + (Get-UabsTomlHeaderPattern) + '|\z)')
}

function ConvertTo-UabsTomlString {
  <# A TOML basic string. Escaping only the backslash left an argument that
     carries a double quote (inline JSON, a quoted filter) as invalid TOML,
     which a provider then rejects for the whole file. #>
  param([string]$Value)
  $text = $Value -replace '\\', '\\' -replace '"', '\"'
  $text = $text.Replace("`r", '\r').Replace("`n", '\n').Replace("`t", '\t')
  return '"' + $text + '"'
}

function Add-UabsMcpToml {
  <# Append rather than round-trip. Re-serializing the user's TOML would
     reorder and strip the comments in a file they own. #>
  param(
    [string]$Path, [string]$Section, [object[]]$Servers, [string]$Provider,
    [switch]$Refresh, [switch]$CheckOnly, [string]$ProjectPath, [switch]$GrokTimeout,
    [string]$Scope = 'global', [switch]$KeepUserState
  )
  $held = Protect-UabsTomlText $(if (Test-UabsPath -LiteralPath $Path) { [IO.File]::ReadAllText($Path) } else { '' })
  $text = $held.Text
  $append = ''
  $added = @()
  foreach ($s in $Servers) {
    $header = "[$Section.$($s['id'])]"
    $cmdToml = ''
    $declared = Test-UabsTomlTableDeclared -Text $text -Section $Section -Id $s['id']
    if ($declared) {
      $existing = Find-UabsTomlServer -Text $text -Section $Section -Id $s['id']
      $launch = Get-UabsTomlLaunch $existing.Value $held
      if (-not (Test-UabsBundleLaunch -Server $s -Launch $launch)) { Write-UabsOwnEntryKept $Provider $s['id']; continue }
      if (-not $Refresh) { continue }
    }
    if (Test-UabsTomlServerRow -Text $text -Section $Section -Id $s['id']) {
      # A table of the same name beside `docs = { .. }` would keep the whole file from loading.
      Write-Host ("{0,-7} {1} is written as a row, not as a [{2}.{1}] table; left as it is" -f $Provider, $s['id'], $Section) -ForegroundColor Yellow
      continue
    }
    $argv = @()
    $says = "# $($s['note'])`r`n"
    if ($declared) {
      $family = [regex]::Escape($Section) + '\.' + (Get-UabsTomlNamePattern $s['id'])
      # Comments someone wrote above the server stay with it.
      if ($existing.Groups['own'].Value) { $says = $existing.Groups['own'].Value }
    }
    if ($s.Contains('url') -and $s['url']) {
      # HTTP MCP endpoint (Codex and Grok TOML): no command, no args.
      $urlToml = ConvertTo-UabsTomlString (Expand-UabsTemplate -Text ([string]$s['url']) -ProjectPath $ProjectPath)
      $block = "`r`n$says$header`r`nurl = $urlToml`r`n"
    } else {
      $cmd = Expand-UabsTemplate -Text $s['command'] -ProjectPath $ProjectPath
      $argv = Resolve-UabsServerArgs -Server $s -Provider $Provider -ProjectPath $ProjectPath -Scope $Scope
      # TOML escapes a backslash as exactly two. Four parses back to a doubled
      # separator and a command that does not exist.
      $cmdToml = ConvertTo-UabsTomlString $cmd
      $argList = ($argv | ForEach-Object { ConvertTo-UabsTomlString ([string]$_) }) -join ', '
      $block = "`r`n$says$header`r`ncommand = $cmdToml`r`nargs = [$argList]`r`n"
    }
    # A server that passes long calls through (the toolbox) declares its own limit;
    # Codex and Grok read the same key.
    $toolTimeout = if ($s.Contains('tool_timeout_sec') -and $s['tool_timeout_sec']) { [string][int]$s['tool_timeout_sec'] } else { '' }
    # What the user set on an existing table is not a template target.
    $policy = [pscustomobject]@{ Head = @(); Tools = ''; Other = ''; Env = [ordered]@{}; EnvNote = @(); Tuned = $false }
    $envApart = $null
    if ($declared) {
      $table = $existing.Value.Substring(0, (Get-UabsTomlRowsEnd $existing.Value))
      $all = [regex]::Matches($text, (Get-UabsTomlServerPattern $Section))
      for ($i = 0; $i -lt $all.Count; $i++) {
        # Its tables may also stand elsewhere in the file.
        $m = $all[$i]
        if ($m.Index -ge $existing.Index -and $m.Index -lt $existing.Index + $existing.Length) { continue }
        if (-not $m.Groups['sub'].Success -or $m.Groups['name'].Value.Trim([char[]]@('"', "'")) -cne $s['id']) { continue }
        $table += "`r`n`r`n" + $m.Value.Substring(0, (Get-UabsTomlOwnLength $all $i))
        if ($m.Groups['sub'].Value -match '^\.[ \t]*["'']?env["'']?[ \t]*$') { $envApart = $m }
      }
      $policy = Get-UabsTomlServerPolicy -Table $table -ToolTimeout $toolTimeout -KeepUserState:$KeepUserState -Url:(-not $cmdToml)
    }
    if ($GrokTimeout -and -not @($policy.Head | Where-Object { $_ -match '^[ \t]*["'']?startup_timeout_' }).Count) { $block += "startup_timeout_sec = 90`r`n" }
    if ($toolTimeout -and -not @($policy.Head | Where-Object { $_ -match '^[ \t]*["'']?tool_timeout_sec\b' }).Count) { $block += "tool_timeout_sec = $toolTimeout`r`n" }
    foreach ($line in $policy.Head) { $block += $line + "`r`n" }
    $envBlock = Resolve-UabsServerEnv -Server $s
    $ownVars = @($policy.Env.Keys | Where-Object { @($envBlock.Keys) -cnotcontains $_ -and -not (Test-UabsManagedVariable -Server $s -Name $_) })
    if ($envBlock.Count -or $ownVars.Count) {
      foreach ($line in $policy.EnvNote) { $block += $line + "`r`n" }
      $block += "[$Section.$($s['id']).env]`r`n"
      foreach ($k in ($envBlock.Keys | Sort-Object)) {
        foreach ($line in @($policy.Env[$k] | Where-Object { $_ -match '^[ \t]*#' })) { $block += $line + "`r`n" }
        $block += ("{0} = {1}`r`n" -f $k, (ConvertTo-UabsTomlString ([string]$envBlock[$k])))
      }
      foreach ($k in $ownVars) { $block += (@($policy.Env[$k]) -join "`r`n") + "`r`n" }
    }
    if ($policy.Other) { $block += $policy.Other + "`r`n" }
    if ($policy.Tools) { $block += $policy.Tools + "`r`n" }
    if ($declared) {
      # Same rule as JSON: an identical rewrite is not a change, and taking a
      # backup for it drops a .bak file into the user's project every run.
      if ($existing.Success -and (Get-UabsTomlTableFingerprint $table) -ceq (Get-UabsTomlTableFingerprint $block)) { continue }
      if ($Provider -eq 'Codex' -and $existing.Success -and $policy.Tuned -and $launch.Trim()) {
        # A table the user tuned keeps its launcher and arguments; only a pinned
        # npm package moves to the catalog version, in place. Comments behind its last
        # row belong to what follows. With `match` the launcher is known to be the bundle's.
        $was = $existing.Value.Substring(0, (Get-UabsTomlRowsEnd $existing.Value))
        $updated = $was
        if ($s['match'] -and $cmdToml) {
          $rows = @(Get-UabsTomlLaunchRows $was | Sort-Object Index -Descending)
          if (@($rows | ForEach-Object { $_.Groups['key'].Value } | Sort-Object) -join ' ' -ceq 'args command') {
            foreach ($row in $rows) {
              $value = $row.Groups['v']
              $want = if ($row.Groups['key'].Value -ceq 'command') { $cmdToml } else { "[$argList]" }
              if ((Get-UabsTomlTableFingerprint ('v = ' + $value.Value)) -cne (Get-UabsTomlTableFingerprint ('v = ' + $want))) {
                $updated = $updated.Remove($value.Index, $value.Length).Insert($value.Index, $want)
              }
            }
          }
        }
        $envNow = if ($envApart) { $envApart.Value } else { '' }
        foreach ($a in @($argv)) {
          $pin = [regex]::Match([string]$a, '^(@?[^@\s"'']+)@(\d[^\s"'']*)$')
          if (-not $pin.Success) { continue }
          $updated = [regex]::Replace($updated, '(["''])' + [regex]::Escape($pin.Groups[1].Value) + '@[^"'']+(["''])', { param($m) $m.Groups[1].Value + $a + $m.Groups[2].Value })
        }
        # The bundle's own program also gets the variables it needs, so every
        # provider starts it with the same ones.
        $current = [regex]::Match($updated, '(?m)^[ \t]*command[ \t]*=[ \t]*(?<v>[^\r\n]*)').Groups['v'].Value
        $gone = @($s['env_owned'] | Where-Object { $_ -and @($envBlock.Keys) -cnotcontains $_ })
        if ($cmdToml -and (Get-UabsTomlTableFingerprint ('v = ' + $current)) -ceq (Get-UabsTomlTableFingerprint ('v = ' + $cmdToml))) {
          if ($envApart) { $envNow = Set-UabsTomlServerEnvText -Table $envApart.Value -Family $family -Header "$Section.$($s['id'])" -Wanted $envBlock -Gone $gone }
          else { $updated = Set-UabsTomlServerEnvText -Table $updated -Family $family -Header "$Section.$($s['id'])" -Wanted $envBlock -Gone $gone }
        }
        if (-not $KeepUserState) {
          # Only the server's own table: a tools.* sub-table has its own switch.
          $own = [regex]::Match($updated, '(?ms)\A(?:[ \t]*#[^\r\n]*\r?\n)*[ \t]*\[[^\r\n]*.*?(?=^' + (Get-UabsTomlHeaderPattern) + '|\z)').Value
          $on = [regex]::Replace($own, '(?m)^([ \t]*enabled[ \t]*=[ \t]*)false\b', '${1}true')
          $updated = $on + $updated.Substring($own.Length)
        }
        $updated = $updated.TrimEnd()
        if ($updated -cne $was.TrimEnd() -or ($envApart -and $envNow -cne $envApart.Value)) {
          $edits = @(, @($existing.Index, $was.Length, $updated))
          if ($envApart) { $edits += , @($envApart.Index, $envApart.Length, $envNow) }
          foreach ($e in @($edits | Sort-Object { -$_[0] })) { $text = $text.Remove($e[0], $e[1]).Insert($e[0], $e[2]) }  # from the end
          $added += $s['id']
          Write-Host ("Codex   custom policy for {0} preserved; refreshed in place" -f $s['id']) -ForegroundColor Yellow
        } else {
          Write-Host ("Codex   custom policy for {0} preserved; automatic transport refresh skipped" -f $s['id']) -ForegroundColor Yellow
        }
        continue
      }
      $text = (Remove-UabsTomlServerText -Text $text -Section $Section -Ids @($s['id'])).Text
    }
    $append += $block
    $added += $s['id']
  }
  # Older versions left the bundle's own note behind once per run; a comment of the user is never merged.
  $cleaned = $text + $append
  foreach ($s in $Servers) {
    if ($s['note']) { $one = '# ' + [regex]::Escape([string]$s['note']) + '[ \t]*\r?\n'; $cleaned = [regex]::Replace($cleaned, '(?m)^(?<one>' + $one + ')(?:' + $one + ')+', '${one}') }
  }
  if ($added.Count -and -not $CheckOnly) {
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-UabsPath -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    if (Test-UabsPath -LiteralPath $Path) {
      [void](Backup-UabsMcpFile -Path $Path)
    }
    Set-Utf8NoBom -Path $Path -Text (Restore-UabsTomlText $cleaned $held)
  } elseif (-not $CheckOnly -and (Test-UabsPath -LiteralPath $Path) -and ($cleaned -cne $text)) {
    [void](Backup-UabsMcpFile -Path $Path)
    Set-Utf8NoBom -Path $Path -Text (Restore-UabsTomlText $cleaned $held)
  }
  return $added
}

# ---- Hermes ----------------------------------------------------------------

function Test-UabsTomlTableDeclared {
  param([string]$Text, [string]$Section, [string]$Id)
  $header = '\[' + [regex]::Escape($Section) + '\.' + (Get-UabsTomlNamePattern $Id) + '\]'
  return [regex]::IsMatch((Protect-UabsTomlText $Text).Text, '(?m)^[ \t]*' + $header + '[ \t]*(?:#[^\r\n]*)?\r?$')
}

function Test-UabsServerDeclared {
  <# Is this server registered in that config right now? The add functions
     answer "did I change anything", which is a different question: once an
     identical rewrite correctly stopped counting as a change, a re-run reported
     nothing written and the profile state went back to off while the server was
     still registered. State has to record registration, or -Disable cannot find
     what to remove. #>
  param([string]$Path, [string]$Style, [string]$Section, [string]$Id, [string]$ProjectKey)
  if (-not (Test-UabsPath -LiteralPath $Path -PathType Leaf)) { return $false }
  $text = [IO.File]::ReadAllText($Path)
  if ($Style -eq 'toml') {
    return (Test-UabsTomlTableDeclared -Text $text -Section $Section -Id $Id)
  }
  try { $doc = Read-UabsJsonDocument -Path $Path } catch { return $false }
  $sectionMap = Get-UabsJsonSection -Container (Get-UabsJsonScopeContainer -Json $doc -ProjectKey $ProjectKey) -Section $Section
  return ($null -ne $sectionMap -and $sectionMap.ContainsKey($Id))
}

function Test-UabsHermesServerDeclared {
  param([string]$Id)
  $paths = Get-UabsHermesPaths
  if (-not (Test-UabsPath -LiteralPath $paths.Config -PathType Leaf)) { return $false }
  return [bool]([IO.File]::ReadAllText($paths.Config) -match ('(?m)^[ \t]{2,}' + [regex]::Escape($Id) + '[ \t]*:'))
}

function Get-UabsHermesPaths {
  $home_ = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-UabsPath $env:LOCALAPPDATA 'hermes' }
  $exe = if (Test-UabsPath -LiteralPath $home_ -PathType Container) { Get-UabsHermesExecutable } else { $null }
  @{
    Home   = $home_
    Config = Join-UabsPath $home_ 'config.yaml'
    Exe    = $exe
  }
}

function Invoke-UabsHermesConfig {
  <# Hermes' `mcp add` is interactive after discovery, and hidden stdin piping
     can block on Windows PowerShell 5.1. Drive its own config API instead. #>
  param([string]$Script, [hashtable]$EnvVars)
  $paths = Get-UabsHermesPaths
  if (-not $paths.Exe) { throw 'Hermes launcher missing' }
  $tmp = Join-UabsPath ([IO.Path]::GetTempPath()) ('uabs-hermes-' + [guid]::NewGuid().ToString('N') + '.py')
  $saved = @{}
  try {
    foreach ($k in $EnvVars.Keys) {
      $saved[$k] = [Environment]::GetEnvironmentVariable($k)
      Set-Item -Path ("Env:" + $k) -Value $EnvVars[$k]
    }
    Set-Utf8NoBom -Path $tmp -Text $Script
    Invoke-UabsHermesPython -HermesExe $paths.Exe -PythonArgs @($tmp)
    if ($LASTEXITCODE -ne 0) { throw "Hermes MCP config update failed with exit code $LASTEXITCODE" }
  } finally {
    foreach ($k in $saved.Keys) {
      if ($null -eq $saved[$k]) { Remove-Item ("Env:" + $k) -ErrorAction SilentlyContinue }
      else { Set-Item -Path ("Env:" + $k) -Value $saved[$k] }
    }
    Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
  }
}

$script:UabsHermesAddScript = @'
import json, os
from hermes_cli.config import load_config, save_config
cfg = load_config()
servers = cfg.setdefault("mcp_servers", {})
if os.environ.get("UABS_HERMES_MCP_URL"):
    entry = {
        "url": os.environ["UABS_HERMES_MCP_URL"],
        "enabled": True,
        "connect_timeout": 30,
    }
else:
    entry = {
        "command": os.environ["UABS_HERMES_MCP_COMMAND"],
        "args": json.loads(os.environ["UABS_HERMES_MCP_ARGS_JSON"]),
        "enabled": True,
        "connect_timeout": 30,
    }
env = json.loads(os.environ.get("UABS_HERMES_MCP_ENV_JSON") or "{}")
if env:
    entry["env"] = env
# Tool-call limit for a server that passes long calls through (the toolbox).
if os.environ.get("UABS_HERMES_MCP_TIMEOUT"):
    entry["timeout"] = int(os.environ["UABS_HERMES_MCP_TIMEOUT"])
servers[os.environ["UABS_HERMES_MCP_ID"]] = entry
save_config(cfg)
'@

# Every server for one config in one Hermes start (each start costs ~2.5 s),
# and compare before write: an entry whose parsed value already equals the
# wanted one is not saved again, so a repeat install leaves config.yaml (and
# its mtime) alone. Keys this writer does not own (a tools filter the user
# added), the user's time limits and further variables are kept rather than
# dropped by the refresh.
$script:UabsHermesOwnerScript = @'
import json, os, re
from hermes_cli.config import load_config, save_config
match = json.loads(os.environ.get("UABS_HERMES_MCP_MATCH_JSON") or "{}")
kept = []
def ours(sid, entry):
    """Test-UabsBundleLaunch, for Hermes' own config."""
    parts = []
    for key in ("command", "args", "url", "serverUrl", "httpUrl"):
        value = entry.get(key)
        parts += value if isinstance(value, (list, tuple)) else [] if value is None else [value]
    said = re.sub(r"[\\/]+", "/", "\n".join(str(part) for part in parts))
    if not said.strip() or not match.get(sid) or any(re.fullmatch(one, said, re.IGNORECASE) for one in match[sid]):
        return True
    kept.append(sid)
    return False
'@

$script:UabsHermesAddManyScript = $script:UabsHermesOwnerScript + "`n" + @'
OWNED = ("command", "args", "url", "env", "timeout", "enabled", "connect_timeout")
def plain(value):
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    return value
wanted = json.loads(os.environ["UABS_HERMES_MCP_ENTRIES_JSON"])
managed = json.loads(os.environ.get("UABS_HERMES_MCP_MANAGED_JSON") or "{}")
check_only = os.environ.get("UABS_HERMES_MCP_CHECK_ONLY") == "1"
keep_state = os.environ.get("UABS_HERMES_MCP_KEEP_STATE") == "1"
cfg = load_config()
servers = cfg.get("mcp_servers")
if not isinstance(servers, dict):
    servers = {}
changed = []
for sid, entry in wanted:
    current = servers.get(sid)
    if isinstance(current, dict) and not ours(sid, current):
        continue
    desired = {k: v for k, v in current.items() if k not in OWNED} if isinstance(current, dict) else {}
    desired.update(entry)
    if isinstance(current, dict):
        desired.update({k: current[k] for k in ("timeout", "connect_timeout") if k in current})
        if "url" not in entry and isinstance(current.get("env"), dict):
            own = {k: v for k, v in current["env"].items() if k not in (managed.get(sid) or [])}
            if own or "env" in entry:
                desired["env"] = {**own, **entry.get("env", {})}
    if keep_state and isinstance(current, dict) and "enabled" in current:
        desired["enabled"] = current["enabled"]
    if isinstance(current, dict) and plain(current) == plain(desired):
        continue
    servers[sid] = desired
    changed.append(sid)
if changed and not check_only:
    cfg["mcp_servers"] = servers
    save_config(cfg)
print("UABS_HERMES_MCP_KEPT=" + json.dumps(kept))
print("UABS_HERMES_MCP_CHANGED=" + json.dumps(changed))
'@

$script:UabsHermesRemoveScript = $script:UabsHermesOwnerScript + "`n" + @'
cfg = load_config()
servers = cfg.get("mcp_servers") or {}
gone = []
for name in json.loads(os.environ["UABS_HERMES_MCP_IDS_JSON"]):
    if name in servers and (not isinstance(servers[name], dict) or ours(name, servers[name])):
        gone.append(name)
        del servers[name]
if gone:
    save_config(cfg)
print("UABS_HERMES_MCP_KEPT=" + json.dumps(kept))
print("UABS_HERMES_MCP_CHANGED=" + json.dumps(gone))
'@

function Read-UabsHermesResult([object[]]$Lines) {
  <# The ids a config script changed; the ones it left to the user are reported here. #>
  $found = @{}
  foreach ($name in 'KEPT', 'CHANGED') {
    $marker = @($Lines | Where-Object { ([string]$_).StartsWith("UABS_HERMES_MCP_$name=") }) | Select-Object -Last 1
    if (-not $marker) { throw 'Hermes MCP config update returned no result line.' }
    $ids = ([string]$marker).Substring("UABS_HERMES_MCP_$name=".Length) | ConvertFrom-Json
    $found[$name] = @($ids | Where-Object { $_ } | ForEach-Object { [string]$_ })
  }
  foreach ($id in $found['KEPT']) { Write-UabsOwnEntryKept 'Hermes' $id }
  return $found['CHANGED']
}

function Add-UabsMcpHermes {
  param([object[]]$Servers, [switch]$Refresh, [switch]$CheckOnly, [string]$ProjectPath, [string]$Scope = 'global', [switch]$KeepUserState)
  $paths = Get-UabsHermesPaths
  $existing = ''
  if (Test-UabsPath -LiteralPath $paths.Config -PathType Leaf) { $existing = [IO.File]::ReadAllText($paths.Config) }
  $pairs = @()
  $managed = @{}
  $match = @{}
  foreach ($s in $Servers) {
    # Match the config, never `mcp list`: that prints server NAMES and not the
    # commands behind them, so it can never reveal a stale or withdrawn entry.
    $declared = $existing -match ('(?m)^[ \t]{2,}' + [regex]::Escape($s['id']) + '[ \t]*:')
    if ($declared -and -not $Refresh) { continue }
    $entry = [ordered]@{}
    if ($s.Contains('url') -and $s['url']) {
      $entry['url'] = Expand-UabsTemplate -Text ([string]$s['url']) -ProjectPath $ProjectPath
    } else {
      $entry['command'] = Expand-UabsTemplate -Text $s['command'] -ProjectPath $ProjectPath
      # Resolve-UabsServerArgs already returns ,@(...): no second @() around it.
      $entry['args'] = Resolve-UabsServerArgs -Server $s -Provider 'Hermes' -ProjectPath $ProjectPath -Scope $Scope
      if ($null -eq $entry['args']) { $entry['args'] = @() }
    }
    $entry['enabled'] = $true
    $entry['connect_timeout'] = 30
    $envBlock = Resolve-UabsServerEnv -Server $s
    if ($envBlock -and $envBlock.Count) { $entry['env'] = $envBlock }
    # Tool-call limit for a server that passes long calls through (the toolbox).
    if ($s.Contains('tool_timeout_sec') -and $s['tool_timeout_sec']) { $entry['timeout'] = [int]$s['tool_timeout_sec'] }
    $managed[[string]$s['id']] = @($s['env_owned'] | Where-Object { $_ })
    if ($s['match']) { $match[[string]$s['id']] = @($s['match']) }
    # ConvertTo-Json unrolls a one-element array; keep [id, entry] a pair.
    $pairs += ,@([string]$s['id'], $entry)
  }
  if (-not $pairs.Count) { return @() }
  $lines = @(Invoke-UabsHermesConfig -Script $script:UabsHermesAddManyScript -EnvVars @{
    UABS_HERMES_MCP_ENTRIES_JSON = (ConvertTo-Json -InputObject @($pairs) -Depth 12 -Compress)
    UABS_HERMES_MCP_MANAGED_JSON = (ConvertTo-Json -InputObject $managed -Depth 4 -Compress)
    UABS_HERMES_MCP_MATCH_JSON   = (ConvertTo-Json -InputObject $match -Depth 4 -Compress)
    UABS_HERMES_MCP_CHECK_ONLY   = $(if ($CheckOnly) { '1' } else { '' })
    UABS_HERMES_MCP_KEEP_STATE   = $(if ($KeepUserState) { '1' } else { '' })
  })
  return @(Read-UabsHermesResult $lines)
}

function Test-UabsHermesRetired {
  <# Read the stored config, never `mcp list`: that prints server NAMES and not
     the commands behind them, so a withdrawn package can never show up in it. #>
  param([string[]]$Literals)
  $paths = Get-UabsHermesPaths
  if (-not (Test-UabsPath -LiteralPath $paths.Config -PathType Leaf)) { return $false }
  return (Test-UabsTextMatchesAny -Text ([IO.File]::ReadAllText($paths.Config)) -Literals $Literals)
}

function Remove-UabsMcpHermes {
  <# Removes exactly the ids it is given, and only those that are declared.
     Deciding WHICH ids is the caller's job -- an earlier version folded the
     retired-literal test in here and ended up deleting every id it was handed
     on every run, rewriting a healthy config for no reason. #>
  param([string[]]$Ids, [switch]$CheckOnly, [object[]]$Servers = @())
  $paths = Get-UabsHermesPaths
  if (-not (Test-UabsPath -LiteralPath $paths.Config -PathType Leaf)) { return @() }
  $text = [IO.File]::ReadAllText($paths.Config)
  $targets = @()
  foreach ($id in @($Ids)) {
    if ($text -match ('(?m)^[ \t]{2,}' + [regex]::Escape($id) + '[ \t]*:')) { $targets += $id }
  }
  if (-not $targets.Count -or $CheckOnly) { return $targets }
  $match = @{}
  foreach ($s in @($Servers | Where-Object { $_ -and $_['match'] })) { $match[[string]$s['id']] = @($s['match']) }
  [void](Backup-UabsMcpFile -Path $paths.Config)
  return @(Read-UabsHermesResult @(Invoke-UabsHermesConfig -Script $script:UabsHermesRemoveScript -EnvVars @{
    UABS_HERMES_MCP_IDS_JSON   = (ConvertTo-UabsJsonArray @($targets))
    UABS_HERMES_MCP_MATCH_JSON = (ConvertTo-Json -InputObject $match -Depth 4 -Compress)
  }))
}
