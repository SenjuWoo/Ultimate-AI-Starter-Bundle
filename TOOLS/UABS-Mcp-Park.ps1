# UABS-Mcp-Park.ps1 - keep task-specific MCP servers out of machine-wide config.
#
# Why: a connected MCP server puts its tool list in EVERY chat of a provider, used
# or not. Tool installers (RimWorldForge, AvatarForge, Melty ...) register
# themselves machine-wide, so unrelated chats pay for them. "Parking" saves an
# exact copy of such an entry, then removes it from the machine-wide config;
# "unparking" writes the same entry back for ONE project. Nothing is uninstalled.
#
# Secrets: an entry can carry headers or env values. They are copied only into
# the bundle's own state file (same user profile as the config they came from)
# and are never printed or logged by anything here.
#
# Dot-source after UABS-Common.ps1 and UABS-Mcp-Write.ps1.

function Get-UabsParkRules {
  <# Rules live in BUNDLED-TOOLS/PROFILES.json -> global_scope_guard.rules.
     Each: id, title, match (text found in the entry's launch command/url),
     optional detect {files, globs} (same shape as a profile's), optional
     profile (a profile that already registers it per project), optional
     only_if ('gh-ready': the rule applies only where the gh CLI is signed in), note. #>
  param([string]$PackRoot)
  $path = Join-UabsPath $PackRoot 'BUNDLED-TOOLS\PROFILES.json'
  if (-not (Test-UabsPath -LiteralPath $path -PathType Leaf)) { return @() }
  $guard = ([IO.File]::ReadAllText($path) | ConvertFrom-Json).global_scope_guard
  if (-not $guard) { return @() }
  $rules = @()
  foreach ($r in @($guard.rules)) {
    $detect = $null
    if ($r.detect) {
      $detect = @{ files = @($r.detect.files | Where-Object { $_ }); globs = @($r.detect.globs | Where-Object { $_ }) }
    }
    $rules += @{
      id = [string]$r.id; title = [string]$r.title; match = @($r.match | Where-Object { $_ })
      detect = $detect; profile = [string]$r.profile; note = [string]$r.note; only_if = [string]$r.only_if
    }
  }
  return $rules
}

function Get-UabsKeepGlobalIds {
  <# The user's opt-out: UABS_KEEP_GLOBAL_MCP=id1,id2 keeps those machine-wide. #>
  $v = [Environment]::GetEnvironmentVariable('UABS_KEEP_GLOBAL_MCP', 'Process')
  if (-not $v) { $v = [Environment]::GetEnvironmentVariable('UABS_KEEP_GLOBAL_MCP', 'User') }
  return @(([string]$v) -split '[,; ]+' | Where-Object { $_ })
}

function Test-UabsGhReady {
  <# The gh CLI is installed and signed in, so the GitHub MCP server only repeats it
     (and puts ~46 tool names in every chat). UABS_GH_READY=1|0 overrides detection.
     Offline or signed out reads as "not ready": the MCP stays, which is the safe side. #>
  $force = [Environment]::GetEnvironmentVariable('UABS_GH_READY', 'Process')
  if ($force -eq '1') { return $true }
  if ($force -eq '0') { return $false }
  $gh = Get-Command gh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $gh) { return $false }
  $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try {
    & $gh.Source auth status 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Start-Sleep -Milliseconds 600; & $gh.Source auth status 2>&1 | Out-Null }
  } finally { $ErrorActionPreference = $prev }
  return ($LASTEXITCODE -eq 0)
}

function Test-UabsGithubMcpParked {
  <# True where the GitHub server is left out of the always-on core: gh is signed in
     and the user has not asked to keep it machine-wide. The registrar, the installer's
     handshake and the guard rule all use this one answer. #>
  return ((@(Get-UabsKeepGlobalIds) -notcontains 'github') -and (Test-UabsGhReady))
}

function Get-UabsHermesDefaultEntries {
  <# Hermes' default profile, read for REPORTING only. Hermes profiles are native
     and its desktop app rewrites config.yaml from memory, so nothing here edits it. #>
  param([string]$ConfigPath, [string]$Provider = 'Hermes')
  if (-not $ConfigPath) {
    $hp = Get-UabsHermesPaths
    if ($hp) {
      # HERMES_HOME is exported as the ACTIVE profile by Hermes desktop, so the
      # raw paths config is that profile's, not the default profile's. Resolve
      # the true home root (the walk the migrator/installer use) or this reader
      # reports the active profile's servers as default-profile leaks that no
      # install run can ever park (8.56.26).
      $root = if (Get-Command Get-UabsHermesHomeRoot -ErrorAction SilentlyContinue) { Get-UabsHermesHomeRoot $hp.Home } else { $hp.Home }
      $ConfigPath = Join-Path $root 'config.yaml'
    }
  }
  if (-not (Test-UabsPath -LiteralPath $ConfigPath -PathType Leaf)) { return }
  $yaml = [IO.File]::ReadAllText($ConfigPath)
  $m = [regex]::Match($yaml, '(?ms)^mcp_servers:[ \t]*\r?\n(?<b>.*?)(?=^[^ \t\r\n#]|\z)')
  if (-not $m.Success) { return }
  $name = $null; $buf = New-Object System.Text.StringBuilder
  $flush = {
    if ($name) {
      $block = $buf.ToString()
      [pscustomobject]@{
        Provider = $Provider; Id = $name; Style = 'yaml'; Path = $ConfigPath; Section = 'mcp_servers'
        Text = $block; Definition = $null; Block = $block
        # Its own key only (four spaces in): a nested block has switches of its own.
        Disabled = [bool]($block -match '(?im)^    enabled:\s*(?<q>["'']?)false\k<q>(?:[ \t]+#[^\r\n]*|[ \t]*)\r?$')
      }
    }
  }
  foreach ($line in ($m.Groups['b'].Value -split "`r?`n")) {
    $head = [regex]::Match($line, '^  ["'']?(?<n>[^\s"'':][^"'':]*)["'']?:\s*$')
    if ($head.Success) { & $flush; $name = $head.Groups['n'].Value; [void]$buf.Clear() }
    elseif ($name) { [void]$buf.AppendLine($line) }
  }
  & $flush
}

function Get-UabsGlobalMcpEntries {
  <# Every machine-wide server the file-based provider configs declare. Hermes
     keeps named YAML profiles that Migrate-HermesProfiles.ps1 owns, so it is
     not read here. #>
  param([string[]]$Providers = @('Claude', 'Codex', 'Grok', 'Kimi', 'Hermes', 'Antigravity'), [string]$ProjectPath)
  $targets = Get-UabsMcpTargets
  foreach ($provider in $Providers) {
    if ($provider -eq 'Hermes') { if (-not $ProjectPath) { Get-UabsHermesDefaultEntries }; continue }
    $t = if ($ProjectPath) { Get-UabsProviderProjectTarget -Provider $provider -ProjectPath $ProjectPath } else { $targets[$provider] }
    if (-not $t -or -not (Test-UabsPath -LiteralPath $t.Path -PathType Leaf)) { continue }
    if ($t.Style -eq 'json') {
      $doc = Read-UabsJsonDocument -Path $t.Path
      if ($t.ProjectKey) {
        if (-not $doc['projects'] -or -not $doc['projects'][$t.ProjectKey]) { continue }
        $doc = $doc['projects'][$t.ProjectKey]
      }
      $map = Get-UabsJsonSection -Container $doc -Section $t.Section
      if ($null -eq $map) { continue }
      foreach ($name in @($map.Keys)) {
        $entry = $map[$name]
        # Kimi writes enabled = false, Antigravity disabled = true.
        $off = ($entry -is [System.Collections.IDictionary]) -and
          (($entry.ContainsKey('disabled') -and $entry['disabled'] -eq $true) -or ($entry.ContainsKey('enabled') -and $entry['enabled'] -eq $false))
        [pscustomobject]@{
          Provider = $provider; Id = [string]$name; Style = 'json'; Path = $t.Path; Section = $t.Section
          Text = (ConvertTo-UabsJsonText $entry -Compress); Definition = $entry; Block = ''; Disabled = $off
        }
      }
      continue
    }
    # TOML: a server is its [section.name] table plus any sub-tables ([..env]).
    # The id is the bare name: [s.x], [s."x"] and [s.'x'] are one table.
    $held = Protect-UabsTomlText ([IO.File]::ReadAllText($t.Path))
    $text = $held.Text
    $pattern = Get-UabsTomlServerPattern $t.Section
    $byName = New-Object Collections.Specialized.OrderedDictionary ([StringComparer]::Ordinal)  # Docs and docs are two servers
    $ownTable = New-Object Collections.Hashtable ([StringComparer]::Ordinal)
    foreach ($m in [regex]::Matches($text, $pattern)) {
      $n = $m.Groups['name'].Value.Trim([char[]]@('"', "'"))
      $byName[$n] = [string]$byName[$n] + $m.Value
      if (-not $m.Groups['sub'].Success) { $ownTable[$n] = $m.Value }
    }
    foreach ($n in @($byName.Keys)) {
      $block = Restore-UabsTomlText $byName[$n] $held
      [pscustomobject]@{
        Provider = $provider; Id = [string]$n; Style = 'toml'; Path = $t.Path; Section = $t.Section
        Text = $block; Definition = $null; Block = $block
        # Its own table only: a tools.* sub-table has a switch of its own.
        Disabled = [bool]([string]$ownTable[$n] -match '(?im)^\s*enabled\s*=\s*false\b')
      }
    }
  }
}

function Get-UabsSwitchedOffMcpIds {
  <# The machine-wide servers of one provider that are registered but switched
     off. A later step that expects a server to answer leaves these out. #>
  param([Parameter(Mandatory)][string]$Provider)
  $entries = if ($Provider -eq 'Hermes') {
    # The config the handshake reads, which can be the active profile's.
    $hp = Get-UabsHermesPaths
    if ($hp) { Get-UabsHermesDefaultEntries -ConfigPath $hp.Config }
  } else { Get-UabsGlobalMcpEntries -Providers @($Provider) }
  return @($entries | Where-Object { $_ -and $_.Disabled } | ForEach-Object { $_.Id })
}

function Get-UabsDeadMcpLaunchPaths {
  <# Inspect launch fields only. Never inspect/print headers, env, prompts or
     arbitrary historical paths elsewhere in a provider configuration.
     Existing files do not prove a handshake; this check only disproves a
     launch whose absolute executable or script path is missing. #>
  param([object[]]$Entries)
  $pattern = '(?<p>[A-Za-z]:[\\/](?:[^"''\r\n;]*?)\.(?:exe|cmd|bat|ps1|py|mjs|cjs|js))(?=["''\s,\]]|$)'
  foreach ($entry in $Entries) {
    if ($entry.Disabled) { continue }
    $seen = New-Object 'System.Collections.Generic.HashSet[string]'
    foreach ($match in [regex]::Matches((Get-UabsMcpLaunchText -Entry $entry), $pattern)) {
      $path = $match.Groups['p'].Value.Replace('\\', '\').Replace('/', '\')
      $path = [Environment]::ExpandEnvironmentVariables($path)
      if ($seen.Add($path.ToLowerInvariant()) -and -not (Test-UabsPath -LiteralPath $path -PathType Leaf)) {
        [pscustomobject]@{ provider = $entry.Provider; server = $entry.Id; config = $entry.Path; missing_path = $path }
      }
    }
  }
}

function Get-UabsMcpLaunchText {
  param($Entry)
  if ($Entry.Style -eq 'json') {
    return (ConvertTo-UabsJsonText @{
      command=$Entry.Definition['command']; args=$Entry.Definition['args']; url=$Entry.Definition['url']
    } -Compress)
  }
  if ($Entry.Style -eq 'toml') {
    # Only the server's own table, never its env/header subtables or comments.
    $held = Protect-UabsTomlText $Entry.Text
    $body = Remove-UabsTomlComments @([regex]::Split($held.Text, '(?m)^' + (Get-UabsTomlHeaderPattern)))[1]
    return (@([regex]::Matches([string]$body, '(?m)' + (Get-UabsTomlRowPattern '(?:command|args|url)')) | ForEach-Object { Restore-UabsTomlText $_.Value.Trim() $held }) -join "`n")
  } else {
    $body = $Entry.Text
    $pattern = '(?ms)^    (?:command|args|url):[ \t]*(?:\[(?>"(?:[^"\\]|\\.)*"|''[^'']*''|[^\]"''])*\]|[^\r\n]*(?:\r?\n(?:    |      )-[^\r\n]*)*)'
  }
  # Ignore comments while retaining hashes inside quoted paths and URLs.
  $body = [regex]::Replace([string]$body, '("(?:[^"\\]|\\.)*"|''[^'']*'')|#[^\r\n]*', [System.Text.RegularExpressions.MatchEvaluator]{
    param($m)
    if ($m.Groups[1].Success) { return $m.Value }
    return ''
  })
  return (@([regex]::Matches([string]$body, $pattern) | ForEach-Object { $_.Value }) -join "`n")
}

function Find-UabsGlobalScopeLeaks {
  <# Machine-wide entries that launch a known task-specific server. Matching is on
     what the entry LAUNCHES (command, args, url), not on the name it was given,
     so a renamed registration is still found and a personal server that merely
     shares a name is not. An entry already switched off costs nothing: skipped. #>
  param([string]$PackRoot, [string[]]$Providers = @('Claude', 'Codex', 'Grok', 'Kimi', 'Hermes', 'Antigravity'))
  $rules = @(Get-UabsParkRules -PackRoot $PackRoot)
  $keep = @(Get-UabsKeepGlobalIds)
  $ghReady = $null
  $leaks = @()
  foreach ($e in @(Get-UabsGlobalMcpEntries -Providers $Providers)) {
    if ($e.Disabled) { continue }
    $launchText = Get-UabsMcpLaunchText -Entry $e
    foreach ($r in $rules) {
      if ($keep -contains $r.id) { continue }
      if ($r.only_if -eq 'gh-ready') {
        if ($null -eq $ghReady) { $ghReady = Test-UabsGhReady }
        if (-not $ghReady) { continue }
      }
      $hit = $false
      foreach ($lit in $r.match) {
        if ($launchText.IndexOf($lit, [StringComparison]::OrdinalIgnoreCase) -ge 0) { $hit = $true; break }
      }
      if ($hit) { $leaks += [pscustomobject]@{ Provider = $e.Provider; Id = $e.Id; Rule = $r; Entry = $e }; break }
    }
  }
  return $leaks
}

# ---- registered machine-wide AND startable by the toolbox --------------------

function Get-UabsMcpLaunchSpec {
  <# command, args and url of one provider entry, from its launch fields only
     (never env or headers). JSON entries read their definition; TOML/YAML parse
     the launch text Get-UabsMcpLaunchText returns. #>
  param($Entry)
  if ($Entry.Style -eq 'json') {
    $d = $Entry.Definition
    if (-not ($d -is [System.Collections.IDictionary])) { return @{ Command = ''; Args = @(); Url = '' } }
    return @{ Command = [string]$d['command']; Args = @($d['args'] | Where-Object { $null -ne $_ } | ForEach-Object { [string]$_ }); Url = [string]$d['url'] }
  }
  $text = Get-UabsMcpLaunchText -Entry $Entry
  $sep = if ($Entry.Style -eq 'toml') { '=' } else { ':' }
  $strings = {
    param([string]$s)
    $found = @([regex]::Matches($s, '"((?:[^"\\]|\\.)*)"|''([^'']*)''') | ForEach-Object {
      if ($_.Groups[1].Success) { $_.Groups[1].Value.Replace('\"', '"').Replace('\\', '\') } else { $_.Groups[2].Value }
    })
    if (-not $found.Count) {
      # YAML may leave scalars and "- item" list entries unquoted.
      $found = @(($s -split "`r?`n") | ForEach-Object { ($_ -replace '^\s*-\s*', '').Trim() } | Where-Object { $_ -and $_ -notin @('[', ']', '[]') })
    }
    return ,$found
  }
  $spec = @{ Command = ''; Args = @(); Url = '' }
  foreach ($field in @('command', 'args', 'url')) {
    # A bracket inside a quoted argument ("mcp[cli]") does not end the list.
    $m = [regex]::Match($text, '(?ms)^[ \t]*["'']?' + $field + '["'']?[ \t]*' + $sep + '[ \t]*(?<v>\[(?>"(?:[^"\\]|\\.)*"|''[^'']*''|[^\]"''])*\]|[^\r\n]*(?:\r?\n[ \t]+-[^\r\n]*)*)')
    if (-not $m.Success) { continue }
    $vals = & $strings $m.Groups['v'].Value
    # Hashtable keys ignore case: 'command' sets Command.
    if ($field -eq 'args') { $spec['Args'] = @($vals) } elseif ($vals.Count) { $spec[$field] = [string]$vals[0] }
  }
  return $spec
}

function Get-UabsToolboxServers {
  <# What the toolbox can start, read the way uabs_toolbox/catalog.py reads it: every
     profile server with a command or url (PROFILES.json, which the installer copies
     to toolbox-profiles.json), then every parked copy (parked-mcp.json). #>
  param([string]$PackRoot)
  $out = @()
  $path = Join-UabsPath $PackRoot 'BUNDLED-TOOLS\PROFILES.json'
  if (Test-UabsPath -LiteralPath $path -PathType Leaf) {
    $doc = [IO.File]::ReadAllText($path) | ConvertFrom-Json
    foreach ($p in @($doc.profiles)) {
      foreach ($s in @($p.servers)) {
        if (-not $s.id -or -not ($s.command -or $s.url)) { continue }
        $base = @($s.args | Where-Object { $null -ne $_ } | ForEach-Object { [string]$_ })
        $variants = @(,$base)
        if ($s.global_args) { $variants += ,@($base + @($s.global_args | ForEach-Object { [string]$_ })) }
        $out += [pscustomobject]@{ Id = [string]$s.id; Title = [string]$p.title; Profile = [string]$p.id
          Command = [string]$s.command; ArgSets = $variants; Url = [string]$s.url }
      }
    }
  }
  try { $store = Read-UabsParkStore } catch { $store = $null }
  if ($store) {
    foreach ($e in @($store['entries'])) {
      $sid = [string]$e['rule']; if (-not $sid) { $sid = [string]$e['id'] }
      if (-not $sid -or @($out | Where-Object { $_.Id -eq $sid }).Count) { continue }
      $pseudo = if ($e['style'] -eq 'json') { [pscustomobject]@{ Style = 'json'; Definition = $e['definition'] } }
                else { [pscustomobject]@{ Style = [string]$e['style']; Text = [string]$e['block'] } }
      $spec = Get-UabsMcpLaunchSpec -Entry $pseudo
      if (-not ($spec.Command -or $spec.Url)) { continue }
      $out += [pscustomobject]@{ Id = $sid; Title = $sid; Profile = ''; Command = $spec.Command; ArgSets = @(,@($spec.Args)); Url = $spec.Url }
    }
  }
  return $out
}

function ConvertTo-UabsLaunchKey([string]$Text) {
  <# One spelling for a launch token: variables expanded, one slash style, one case. #>
  return ([Environment]::ExpandEnvironmentVariables([string]$Text).Trim().Replace('/', '\')).ToLowerInvariant()
}

function Find-UabsToolboxDuplicates {
  <# Machine-wide entries the toolbox can also start, so the same tool list is sent
     with every chat for nothing. Matched on what the entry launches (command and
     arguments, or url) like the guard, or on the toolbox id it was registered under.
     Never reported: entries switched off, the always-on core (context7, headroom,
     toolbox; github while it is core), ids in UABS_KEEP_GLOBAL_MCP, Hermes YAML
     (its native profiles are owned elsewhere) and entries the guard rules already
     report as leaks. Read-only. #>
  param([string]$PackRoot, [string[]]$Providers = @('Claude', 'Codex', 'Grok', 'Kimi', 'Antigravity'))
  $toolbox = @(Get-UabsToolboxServers -PackRoot $PackRoot)
  if (-not $toolbox.Count) { return @() }
  $keep = @(Get-UabsKeepGlobalIds)
  $core = @('context7', 'headroom', 'toolbox')
  $githubCore = $null
  $selected = @($Providers | Where-Object { $_ -ne 'Hermes' })
  $leakKeys = @(Find-UabsGlobalScopeLeaks -PackRoot $PackRoot -Providers $selected | ForEach-Object { $_.Provider + '/' + $_.Id })
  $found = @()
  foreach ($e in @(Get-UabsGlobalMcpEntries -Providers $selected)) {
    if ($e.Disabled -or $e.Style -eq 'yaml') { continue }
    if ($core -contains $e.Id -or $leakKeys -contains ($e.Provider + '/' + $e.Id)) { continue }
    $spec = Get-UabsMcpLaunchSpec -Entry $e
    $eCmd = ConvertTo-UabsLaunchKey $spec.Command
    $eLeaf = [IO.Path]::GetFileNameWithoutExtension($eCmd)
    $eArgs = (@($spec.Args | ForEach-Object { ConvertTo-UabsLaunchKey $_ }) -join "`n")
    $hit = $null; $how = ''
    foreach ($t in $toolbox) {
      if ($spec.Url -and $t.Url -and (ConvertTo-UabsLaunchKey $spec.Url).TrimEnd('\') -eq (ConvertTo-UabsLaunchKey $t.Url).TrimEnd('\')) { $hit = $t; $how = 'launch'; break }
      if ($eCmd -and $t.Command) {
        $tCmd = ConvertTo-UabsLaunchKey $t.Command
        foreach ($set in @($t.ArgSets)) {
          $tArgs = (@($set | ForEach-Object { ConvertTo-UabsLaunchKey $_ }) -join "`n")
          if ($tArgs -ne $eArgs) { continue }
          if ($tCmd -eq $eCmd) { $hit = $t; $how = 'launch'; break }
          # The same program file with the same non-empty arguments from another
          # folder (a renamed install). Only where the toolbox can resolve its own
          # command: an unset %VAR% means it could not start the server either.
          if ($eArgs -and $eLeaf -and $tCmd -notmatch '%' -and $eLeaf -eq [IO.Path]::GetFileNameWithoutExtension($tCmd)) { $hit = $t; $how = 'program'; break }
        }
        if ($hit) { break }
      }
    }
    if (-not $hit) {
      # Registered under the toolbox's own id; again only when the toolbox can resolve it.
      $hit = @($toolbox | Where-Object { $_.Id -eq $e.Id -and ($_.Url -or (ConvertTo-UabsLaunchKey $_.Command) -notmatch '%') }) | Select-Object -First 1
      if ($hit) { $how = 'id' }
    }
    if (-not $hit) { continue }
    if ($keep -contains $e.Id -or $keep -contains $hit.Id) { continue }
    if ($hit.Id -like 'github*' -or $e.Id -eq 'github') {
      if ($null -eq $githubCore) { $githubCore = -not (Test-UabsGithubMcpParked) }
      if ($githubCore) { continue }
    }
    $rule = @{ id = $hit.Id; title = $hit.Title; match = @(); detect = $null; profile = $hit.Profile; note = ''; only_if = '' }
    $found += [pscustomobject]@{ Provider = $e.Provider; Id = $e.Id; ToolboxId = $hit.Id; MatchedBy = $how; Rule = $rule; Entry = $e }
  }
  return $found
}

# ---- the park store ----------------------------------------------------------

function Get-UabsParkStorePath { Join-UabsPath (Get-UabsStateRoot) 'parked-mcp.json' }

function Read-UabsParkStore {
  <# entries: provider, id, rule, style, parked_utc, source, definition (json) or
     block (toml), projects (where it was switched back on). A corrupt store
     throws so nothing overwrites it. #>
  $path = Get-UabsParkStorePath
  if (Test-UabsPath -LiteralPath $path -PathType Leaf) {
    $doc = ConvertFrom-UabsJsonText ([IO.File]::ReadAllText($path))
    if ($doc -is [System.Collections.IDictionary] -and $doc.ContainsKey('entries')) { return ,$doc }
  }
  $fresh = New-Object 'System.Collections.Generic.Dictionary[string,object]'
  $fresh['schema'] = 1
  $fresh['entries'] = @()
  return ,$fresh
}

function Save-UabsParkStore {
  param($Store)
  $path = Get-UabsParkStorePath
  $dir = Split-Path -Parent $path
  if (-not (Test-UabsPath -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
  Set-Utf8NoBom -Path $path -Text ((ConvertTo-UabsJsonText $Store) + "`n")
}

function Invoke-UabsParkGlobalMcp {
  <# Park every leak. The exact copy is saved and re-read BEFORE anything is
     removed; if it does not verify, nothing is removed. Returns the leaks acted
     on (or, with -CheckOnly, the ones that would be). #>
  param([string]$PackRoot, [string[]]$Providers = @('Claude', 'Codex', 'Grok', 'Kimi', 'Antigravity'), [switch]$CheckOnly,
        [string[]]$ToolboxIds)
  $leaks = @(Find-UabsGlobalScopeLeaks -PackRoot $PackRoot -Providers $Providers | Where-Object { $_.Entry.Style -ne 'yaml' })
  # Opt-in only (-Park -Server <id>): a machine-wide entry the toolbox can also start.
  # The unattended installer never passes this, so its parking set stays the guard rules.
  if (@($ToolboxIds).Count) {
    $leaks += @(Find-UabsToolboxDuplicates -PackRoot $PackRoot -Providers $Providers |
      Where-Object { $ToolboxIds -contains $_.Id -or $ToolboxIds -contains $_.ToolboxId })
  }
  if (-not $leaks.Count -or $CheckOnly) { return $leaks }

  $store = Read-UabsParkStore
  $entries = @($store['entries'] | Where-Object {
    $old = $_
    -not (@($leaks | Where-Object { $_.Provider -eq $old['provider'] -and $_.Id -ceq ([string]$old['id']).Trim([char[]]@('"', "'")) }).Count)
  })
  foreach ($l in $leaks) {
    $rec = New-Object 'System.Collections.Generic.Dictionary[string,object]'
    $rec['provider'] = $l.Provider; $rec['id'] = $l.Id; $rec['rule'] = $l.Rule.id
    $rec['style'] = $l.Entry.Style; $rec['source'] = $l.Entry.Path
    $rec['parked_utc'] = [DateTime]::UtcNow.ToString('o')
    if ($l.Entry.Style -eq 'json') { $rec['definition'] = $l.Entry.Definition } else { $rec['block'] = $l.Entry.Block }
    $rec['projects'] = @()
    $entries += $rec
  }
  $store['entries'] = $entries
  Save-UabsParkStore -Store $store

  $check = Read-UabsParkStore
  foreach ($l in $leaks) {
    $saved = @($check['entries'] | Where-Object { $_['provider'] -eq $l.Provider -and $_['id'] -ceq $l.Id })
    $same = $saved.Count -eq 1 -and $(if ($l.Entry.Style -eq 'json') {
      (ConvertTo-UabsJsonText $saved[0]['definition'] -Compress) -ceq (ConvertTo-UabsJsonText $l.Entry.Definition -Compress)
    } else { [string]$saved[0]['block'] -ceq $l.Entry.Block })
    if (-not $same) { throw ("the saved copy of {0}/{1} did not verify; nothing was removed" -f $l.Provider, $l.Id) }
  }

  foreach ($group in @($leaks | Group-Object { $_.Provider })) {
    $first = $group.Group[0].Entry
    $ids = @($group.Group | ForEach-Object { $_.Id })
    if ($first.Style -eq 'json') { [void](Remove-UabsMcpJson -Path $first.Path -Section $first.Section -Ids $ids -AnyLaunch) }
    else { [void](Remove-UabsMcpToml -Path $first.Path -Section $first.Section -Ids $ids -AnyLaunch) }
  }
  return $leaks
}

function Invoke-UabsUnparkMcp {
  <# Put parked entries back for ONE project, exactly as saved. Existing entries
     in that project are never overwritten. Returns "Provider/id" for each write. #>
  param([string[]]$Ids, [string]$ProjectPath, [string[]]$Providers = @('Claude', 'Codex', 'Grok', 'Kimi', 'Antigravity'), [switch]$CheckOnly)
  $store = Read-UabsParkStore
  $wrote = @()
  $touched = $false
  # Docs and docs are two servers; only a name nobody has in this spelling is looked up without case.
  $names = @($store['entries'] | ForEach-Object { ([string]$_['id']).Trim([char[]]@('"', "'")) })
  $loose = @($Ids | Where-Object { $names -cnotcontains $_ })
  foreach ($rec in @($store['entries'])) {
    # A rule id (from -Auto) or the name the entry was registered under (from -Unpark).
    # Releases before 9.9.0 saved a quoted TOML name with its quotes.
    $recId = ([string]$rec['id']).Trim([char[]]@('"', "'"))
    if (($Ids -cnotcontains $recId -and $loose -notcontains $recId -and $Ids -notcontains [string]$rec['rule']) -or $Providers -notcontains [string]$rec['provider']) { continue }
    $target = Get-UabsProviderProjectTarget -Provider ([string]$rec['provider']) -ProjectPath $ProjectPath
    if (-not $target) {
      Write-Host ("  --  {0}/{1}: {2}" -f $rec['provider'], $rec['id'], (Get-UabsProviderNoProjectScope -Provider ([string]$rec['provider']))) -ForegroundColor Yellow
      continue
    }
    $did = $false
    if ($target.Style -eq 'json') {
      $doc = Read-UabsJsonDocument -Path $target.Path
      $keys = if ($target.ProjectKey) { @(Get-UabsClaudeProjectKeys -ProjectPath $ProjectPath -ConfigPath $target.Path) } else { @('') }
      foreach ($key in $keys) {
        $section = Get-UabsJsonSection -Container (Get-UabsJsonScopeContainer -Json $doc -ProjectKey $key -Create) -Section $target.Section -Create
        if ($section.ContainsKey($recId)) { continue }
        $section[$recId] = $rec['definition']
        $did = $true
      }
      if ($did -and -not $CheckOnly) { Write-UabsJsonDocument -Path $target.Path -Document $doc }
    } else {
      $existing = if (Test-UabsPath -LiteralPath $target.Path -PathType Leaf) { [IO.File]::ReadAllText($target.Path) } else { '' }
      if (-not (Test-UabsTomlTableDeclared -Text $existing -Section $target.Section -Id $recId)) {
        $did = $true
        if (-not $CheckOnly) {
          $dir = Split-Path -Parent $target.Path
          if (-not (Test-UabsPath -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
          $sep = if ($existing.Trim()) { "`r`n`r`n" } else { '' }
          Set-Utf8NoBom -Path $target.Path -Text ($existing.TrimEnd() + $sep + ([string]$rec['block']).Trim() + "`r`n")
        }
      }
    }
    if (-not $did) { continue }
    $wrote += ('{0}/{1}' -f $rec['provider'], $recId)
    if (-not $CheckOnly) {
      $rec['projects'] = @(@($rec['projects']) + $ProjectPath | Where-Object { $_ } | Select-Object -Unique)
      $touched = $true
    }
  }
  if ($touched) { Save-UabsParkStore -Store $store }
  return $wrote
}
