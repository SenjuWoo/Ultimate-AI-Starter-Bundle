<#
.SYNOPSIS
  Install the release gate, the download rule and the Hermes gateway guard
  using each provider's real hook mechanism.

.DESCRIPTION
  Three deterministic checks on shell commands. Each stays precise, cheap and
  fails open; the gateway guard fails closed only for the one command it names.

    completeness_gate.py  refuses a push, and refuses to end a turn, while a
                          release is internally inconsistent - a version bumped
                          without a changelog entry, a README left declaring the
                          old version, source changes left uncommitted.
    pre_tool_hook.py      runs the gates in one process and refuses remote
                          content piped straight into a shell.
    hermes_gateway_guard.py
                          refuses `hermes --profile <name> gateway run --replace`.
                          That argv kills the multiplex host and the replacement
                          stays standalone, so resume comes back storage_unavailable.
                          Also installs a sitecustomize into Hermes's store Python,
                          which is the process Desktop and `hermes update` actually
                          spawn. `--force` and a default-profile replace still pass.

  PreToolUse runs pre_tool_hook.py only: one Python start per command, and one
  chance for the host to report a hook that gave no answer. A Claude Code that
  supports it starts that program directly, without a shell, and only for the
  commands a check can act on (git, gh, hermes, downloads, nested shells); every
  other shell call starts nothing. An upgrade removes entries of older releases;
  personal hooks are never touched.

  v6.8.0 wired every provider by dropping the same JSON into
  `~/.<provider>/hooks/`. That was an assumption, and it was wrong for three of
  the five. Each provider is now installed the way it actually loads hooks,
  verified against its own documentation or CLI:

    Claude  ~/.claude/settings.json          hooks key, merged. VERIFIED.
    Grok    ~/.grok/hooks/*.json             always trusted, no folder-trust
                                             needed. VERIFIED against Grok's
                                             own docs/user-guide/10-hooks.md.
    Codex   skills/native-plugin rules      Codex supports native hooks.json and
                                             plugin hooks, with trust review.
                                             The bundle does not forge trust or
                                             install its executable gates there.
                                             Legacy bundle handlers in native
                                             hooks.json are backed up/retired;
                                             obsolete global Impeccable
                                             executable hooks are retired;
                                             custom handlers are preserved.
    Hermes  the path `hermes config path`    NOT ~/.hermes/config.yaml. Hermes's
            reports                          own docs name that path; the
                                             resolved one honours HERMES_HOME.
                                             v6.8.1 shipped an installer that
                                             still wrote to the documented path
                                             and detected Hermes by testing for
                                             a directory a working install does
                                             not have. Both are fixed here by
                                             asking the tool instead.
    Kimi    ~/.kimi-code/config.toml         `[[hooks]]` blocks with event, matcher,
                                             command and timeout, per Kimi's own
                                             customization/hooks.md. Kimi refuses
                                             the whole file over one more field, so
                                             hooks\kimi_wire.py asks `kimi doctor
                                             config` about a temp copy before it
                                             replaces the file, and touches only
                                             the bundle's own blocks: PreToolUse
                                             for Bash and the Stop gate. Stop needs
                                             Kimi's own answer form (`--kimi`).
                                             The task router stays off: Kimi 2.5.3
                                             drops its `additionalContext` reply.
                                             ~/.kimi-code/hooks is not a path Kimi
                                             reads, so files dropped there are
                                             still removed.
    Antigravity  ~/.gemini/config/hooks.json one named entry per event: uabs-pre-tool
                                             and uabs-stop.

.PARAMETER CheckOnly
  Report what would change and exit.

.PARAMETER Uninstall
  Remove every bundle hook from the selected providers.
#>
[CmdletBinding()]
param(
  [string]$PackRoot,
  [string[]]$Providers = @('Claude', 'Grok', 'Codex', 'Hermes', 'Kimi', 'Antigravity', 'GrokBot'),
  [switch]$CheckOnly,
  [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'

# powershell.exe -File serializes Claude,Codex as one comma-delimited string.
$Providers = @($Providers | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$AllowedProviders = @('Claude','Grok','Codex','Hermes','Kimi','Antigravity','GrokBot')
foreach ($ProviderName in $Providers) { if ($AllowedProviders -notcontains $ProviderName) { throw "Unknown provider: $ProviderName" } }

# Windows PowerShell 5.1's `Set-Content -Encoding utf8` writes a UTF-8 BOM, and a
# strict JSON reader rejects a file that starts with one. This pack exists partly
# because a BOM once made seven skills invisible.
function Set-Utf8NoBom {
  param([string]$Path, [string]$Text)
  $enc = New-Object System.Text.UTF8Encoding($false)
  [System.IO.File]::WriteAllText($Path, $Text, $enc)
}

if (-not $PackRoot) {
  $here = $PSScriptRoot
  if (-not $here -and $PSCommandPath) { $here = Split-Path -Parent $PSCommandPath }
  if (-not $here) { $here = (Get-Location).Path }
  $PackRoot = Split-Path -Parent $here
}
$hooksSrc  = Join-Path $PackRoot 'TOOLS\hooks'
$wireSrc   = Join-Path $hooksSrc 'hermes_wire.py'
$kimiWire  = Join-Path $hooksSrc 'kimi_wire.py'

# Share the verified Python resolver and configuration merge with the AIO.
$v7Common = Join-Path $PackRoot 'TOOLS\UABS-Common.ps1'
. $v7Common

if (-not $Uninstall) {
  foreach ($issue in @(Repair-UabsHookShellPath -CheckOnly:$CheckOnly)) { Write-Host $issue }
}

# The gates. Stop marks the ones that also judge the end of a turn.
$gates = @(
  @{ Name = 'completeness_gate.py'; Stop = $true }
  @{ Name = 'hermes_gateway_guard.py'; Stop = $false }
)
# PreToolUse runs every gate above through this one dispatcher. PostToolUse says
# the Stop gate's finding at the commit that caused it and never blocks.
$dispatcher = @{ Name = 'pre_tool_hook.py' }
$postHook = @{ Name = 'post_tool_hook.py' }
# Shell tools only: no gate looks at a file write.
$shellMatcher = 'Bash|Shell|Terminal|PowerShell|run_command|execute_command'
# The commands a gate can act on, as Claude Code permission rules. A rule also
# matches inside a compound command and after `cd x &&`; when Claude Code cannot
# split a command it starts the hook anyway. `git push *` would be too narrow:
# it misses `git -C <folder> push`.
$nestedShells = @('bash *','sh *','powershell *','pwsh *','cmd *')
$claudeRules = @{
  Bash       = @('git *','gh *','hermes *','npm publish*','twine upload*','cargo publish*','curl *','wget *') + $nestedShells
  PowerShell = @('git *','gh *','hermes *','npm publish*','twine upload*','cargo publish*','curl *','wget *','iwr *','irm *','Invoke-WebRequest *','Invoke-RestMethod *') + $nestedShells
}
# Hooks an older release wired and this one no longer ships. Their provider
# entries are recognised as the bundle's, so a merge removes them, and their
# installed copies are deleted.
#   eol_guard.py        .gitattributes gives line endings to git
#   assumption_gate.py  blocked paths by drive letter; the pipe rule moved to pre_tool_hook.py
#   rtk_safe_hook.py    0 of 38,301 recorded commands were eligible for its rewrite
$retiredHooks = @(@{ Name = 'eol_guard.py' }, @{ Name = 'assumption_gate.py' }, @{ Name = 'rtk_safe_hook.py' })
# Git-level attribution guard (commit-msg / pre-push). Not wired into a provider:
# git runs it, for commits no agent tool call made. Installed so any repository
# can arm it: python <hooks>\attribution_guard.py --install <repo>
$attributionGuard = @{ Name = 'attribution_guard.py' }
# Imported by completeness_gate.py: reads in which folder a command pushes.
$shellWalk = @{ Name = 'shell_walk.py' }
foreach ($g in @($gates) + @($dispatcher) + @($postHook) + @($attributionGuard) + @($shellWalk)) {
  if (-not (Test-Path -LiteralPath (Join-Path $hooksSrc $g.Name))) { throw "$($g.Name) not found under $hooksSrc" }
}

$installRoot = Join-Path (Get-UabsStateRoot) 'hooks'
$marketRoot  = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\codex-marketplace'
# hermes_wire.py inherits this process. The retired folder name stays in
# Get-UabsLegacyHookRoots; the wire script only receives the path.
$legacyHookRoot = @(Get-UabsLegacyHookRoots) | Select-Object -First 1
if ($legacyHookRoot) { $env:UABS_LEGACY_HOOK_ROOT = $legacyHookRoot }

# Retirement must also work without Python and during uninstall/check-only.
$codexHome = Get-UabsProviderHome -Provider Codex -Catalog (Get-UabsCatalog)
if ($Providers -contains 'Codex') {
  if (-not $Uninstall) {
    foreach ($issue in @(Repair-UabsCodexDuplicatePlugins -CodexHome $codexHome -CheckOnly:$CheckOnly)) { Write-Host $issue }
    foreach ($issue in @(Repair-UabsCodexRetiredFeatures -CodexHome $codexHome -CheckOnly:$CheckOnly)) { if ($CheckOnly) { Write-Host ('Codex   needs repair: ' + $issue) } }
  }
  foreach ($issue in @(Repair-UabsCodexLegacyHooks -Path (Join-Path $codexHome 'hooks.json') -CheckOnly:$CheckOnly)) {
    if ($CheckOnly) { Write-Host ('Codex   needs repair: ' + $issue) }
  }
  $codexConfig = Join-Path $codexHome 'config.toml'
  if ((Test-Path -LiteralPath $codexConfig) -and -not $CheckOnly) {
    # Only our retired plugin flag; never synthesize [hooks.state] trust hashes.
    $toml = [IO.File]::ReadAllText($codexConfig)
    $updated = [regex]::Replace($toml,
      '(?ms)(^\[plugins\."completeness-gate@ultimate-bundle"\][^\r\n]*\r?\n(?:(?!^\[).)*?^enabled[ \t]*=[ \t]*)true\b', '${1}false')
    if ($updated -ne $toml) {
      Copy-Item -LiteralPath $codexConfig -Destination "$codexConfig.bak-gate-$(Get-Date -Format yyyyMMdd-HHmmssfff)" -Force
      Set-Utf8NoBom -Path $codexConfig -Text $updated
    }
  }
}

$python = Get-UabsPythonExecutable
if (-not $python) {
  Write-Host 'SKIP: no working python found. Install Python 3.9+ and re-run.' -ForegroundColor Yellow
  if (@($Providers | Where-Object { $_ -in @('Claude','Grok','Hermes','Kimi','Antigravity') }).Count) { throw 'Required provider gates need a working Python interpreter.' }
  exit 0
}

function Test-BundleHookCommand([string]$Command) {
  # Recognize the generated command shape and the full owned script path.
  # A personal completeness_gate.py elsewhere, or a chained custom command,
  # is not ours to remove merely because the basename matches.
  $shape = '^\s*(?:&\s+)?(?:"[^"]+"|''[^'']+''|[^\s"'']+)\s+(?:"(?<double>[^"]+)"|''(?<single>[^'']+)''|(?<plain>[^\s"'']+))\s+--(?:pre|stop|post)\s*$'
  $match = [regex]::Match($Command, $shape)
  if (-not $match.Success) { return $false }
  $scriptPath = @('double','single','plain' | ForEach-Object { $match.Groups[$_].Value } | Where-Object { $_ }) | Select-Object -First 1
  try { $scriptPath = [IO.Path]::GetFullPath($scriptPath.Replace('/','\')) } catch { return $false }
  $hookRoots = @($installRoot) + @(Get-UabsLegacyHookRoots)
  # Both forms are ours: the per-gate entries older versions wrote and the
  # dispatcher, and so is a retired hook's entry (removed, never re-added).
  foreach ($root in @($hookRoots | Where-Object { $_ })) {
    foreach ($gate in @($gates) + @($dispatcher) + @($postHook) + @($retiredHooks)) {
      if ($scriptPath -ieq [IO.Path]::GetFullPath((Join-Path $root $gate.Name))) { return $true }
    }
  }
  return $false
}

function Backup-ProviderHookFile([string]$Path) {
  $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
  if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw ('Refusing to replace a linked hook file: ' + $Path) }
  $backup = $Path + '.before-retired-' + [guid]::NewGuid().ToString('N') + '.bak'
  [IO.File]::WriteAllBytes($backup, [IO.File]::ReadAllBytes($Path))
  if ((Get-FileHash -LiteralPath $backup -Algorithm SHA256).Hash -cne (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash) {
    throw ('Hook backup verification failed: ' + $Path)
  }
}

function ConvertTo-HookCompareText($Value) {
  <# JSON text with sorted keys, for comparing only. Key order means nothing in
     JSON, and other writers save a hook entry as command/type/timeout: compared
     in file order, that alone was a change, with a backup, on every install.
     The order of a list does matter and is kept. #>
  if ($null -eq $Value) { return 'null' }
  if ($Value -is [string]) { return (ConvertTo-Json -InputObject $Value -Compress) }
  if ($Value -is [Collections.IDictionary] -or $Value -is [Management.Automation.PSCustomObject]) {
    $map = @{}
    if ($Value -is [Collections.IDictionary]) { foreach ($k in $Value.Keys) { $map[[string]$k] = $Value[$k] } }
    else { foreach ($prop in $Value.PSObject.Properties) { $map[$prop.Name] = $prop.Value } }
    $names = [string[]]@($map.Keys)
    [Array]::Sort($names, [StringComparer]::Ordinal)
    return '{' + (@($names | ForEach-Object { (ConvertTo-Json -InputObject $_ -Compress) + ':' + (ConvertTo-HookCompareText $map[$_]) }) -join ',') + '}'
  }
  if ($Value -is [Collections.IEnumerable]) { return '[' + (@(foreach ($item in $Value) { ConvertTo-HookCompareText $item }) -join ',') + ']' }
  return (ConvertTo-Json -InputObject $Value -Compress)
}

function Test-EntireBundleHookDocument($Document) {
  if (@($Document.PSObject.Properties.Name | Where-Object { $_ -ne 'hooks' }).Count -or -not $Document.hooks) { return $false }
  $count = 0
  foreach ($event in $Document.hooks.PSObject.Properties) {
    if ($event.Name -notin @('PreToolUse','PostToolUse','Stop')) { return $false }
    foreach ($group in @($event.Value)) {
      if (@($group.PSObject.Properties.Name | Where-Object { $_ -notin @('matcher','hooks') }).Count) { return $false }
      foreach ($handler in @($group.hooks)) {
        if (@($handler.PSObject.Properties.Name | Where-Object { $_ -notin @('type','command','args','if','timeout') }).Count -or
            $handler.type -ne 'command' -or -not (Test-BundleHookCommand (Get-UabsHookHandlerText $handler))) { return $false }
        $count++
      }
    }
  }
  return ($count -gt 0)
}

function Merge-ProviderHookDocument($Document, $NewBlock) {
  if ($Document.PSObject.Properties.Name -notcontains 'hooks') {
    if (-not $NewBlock) { return }
    $Document | Add-Member -NotePropertyName hooks -NotePropertyValue ([pscustomobject]@{})
  }
  foreach ($evt in @('PreToolUse','PostToolUse','Stop')) {
    $remainingGroups = @()
    $removed = $false
    # The bundle's groups go back where they were. Appending them moved them
    # behind a group another writer had just appended (the agent route), and
    # that writer moved its own back next time: settings.json was rewritten,
    # with a backup, by both on every install while nothing had changed.
    $insertAt = -1
    if ($Document.hooks.PSObject.Properties.Name -contains $evt) {
      foreach ($group in @($Document.hooks.$evt)) {
        if ($group.PSObject.Properties.Name -notcontains 'hooks') { $remainingGroups += $group; continue }
        $remaining = @($group.hooks | Where-Object { -not (Test-BundleHookCommand (Get-UabsHookHandlerText $_)) })
        if ($remaining.Count -eq @($group.hooks).Count) { $remainingGroups += $group }
        else {
          $removed = $true
          # The slot of the first wholly bundle-owned group; a shared group keeps
          # its own place and its personal hooks.
          if ($remaining.Count) { $group.hooks = $remaining; $remainingGroups += $group }
          elseif ($insertAt -lt 0) { $insertAt = $remainingGroups.Count }
        }
      }
    }
    if ($NewBlock) {
      $newGroups = @($NewBlock[$evt])
      if ($insertAt -ge 0 -and $insertAt -lt $remainingGroups.Count) {
        $head = if ($insertAt -gt 0) { @($remainingGroups[0..($insertAt - 1)]) } else { @() }
        $remainingGroups = @($head) + $newGroups + @($remainingGroups[$insertAt..($remainingGroups.Count - 1)])
      } else { $remainingGroups += $newGroups }
    }
    if (-not $NewBlock -and -not $removed) { continue }
    if ($Document.hooks.PSObject.Properties.Name -contains $evt) { $Document.hooks.$evt = @($remainingGroups) }
    elseif ($remainingGroups.Count) { $Document.hooks | Add-Member -NotePropertyName $evt -NotePropertyValue @($remainingGroups) }
  }
}

# Retire only selected providers' proven bundle-only legacy hook drops. A Hermes
# config.yaml can be a current user home and is never deleted as a legacy drop.
$deadDrops = @($Providers | Where-Object { $_ -in @('Codex','Kimi','Hermes') } | ForEach-Object {
  Join-Path (Get-UabsProviderHome -Provider $_ -Catalog (Get-UabsCatalog)) 'hooks\ultimate-bundle.json'
})

function Remove-DeadDrops {
  foreach ($d in $deadDrops) {
    if (Test-Path -LiteralPath $d -PathType Leaf) {
      $item = Get-Item -LiteralPath $d -Force
      if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
      try { $document = [IO.File]::ReadAllText($d) | ConvertFrom-Json } catch { continue }
      if (-not (Test-EntireBundleHookDocument $document)) { continue }
      if (-not $CheckOnly) { Backup-ProviderHookFile $d; Remove-Item -LiteralPath $d -Force }
      Write-Host "  retired owned inert hook: $d"
    }
  }
}

function Get-HermesExe {
  # Use the shared discovery rule for modern launchers and older source venvs.
  return (Resolve-UabsProviderExe -Provider Hermes)
}

function Invoke-KimiWire([string]$Config, [string[]]$More) {
  # Kimi's config.toml also holds settings of the user, of Kimi and of other
  # bundle tools; kimi_wire.py changes only the blocks that start these scripts.
  $wireArgs = @($kimiWire, '--config', $Config, '--hooks', $installRoot) + $More
  foreach ($root in @(Get-UabsLegacyHookRoots | Where-Object { $_ })) { $wireArgs += @('--root', [string]$root) }
  $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $said = @(& $python @wireArgs 2>&1 | ForEach-Object { [string]$_ }); $code = $LASTEXITCODE } finally { $ErrorActionPreference = $eap }
  return [pscustomobject]@{ Code = $code; Text = ($said -join ' ') }
}

function New-HookBlock {
  param([string]$Py, [string]$Root, [switch]$CallOperator, [switch]$Direct)
  if ($Direct) {
    # Claude Code starts the program itself: no shell, so nothing to quote and
    # no Git Bash needed. One handler per rule, because `if` takes a single rule.
    $handler = {
      param([string]$Name, [string]$Mode, [int]$Timeout, [string]$Rule)
      $made = [ordered]@{ type='command' }
      if ($Rule) { $made['if'] = $Rule }
      $made['command'] = $Py; $made['args'] = @((Join-Path $Root $Name), $Mode); $made['timeout'] = $Timeout
      $made
    }
    $pre = @(); $post = @()
    foreach ($tool in @('Bash','PowerShell')) {
      $pre  += [ordered]@{ matcher=$tool; hooks=@($claudeRules[$tool] | ForEach-Object { & $handler $dispatcher.Name '--pre' 15 "$tool($_)" }) }
      $post += [ordered]@{ matcher=$tool; hooks=@(& $handler $postHook.Name '--post' 15 "$tool(git *)") }
    }
    $stop = @($gates | Where-Object { $_.Stop } | ForEach-Object { [ordered]@{ hooks=@(& $handler $_.Name '--stop' 30 '') } })
    return [ordered]@{ PreToolUse = $pre; PostToolUse = $post; Stop = $stop }
  }
  # Grok executes hook commands through PowerShell, where `"exe" "arg"` is a
  # parse error ("Unexpected token ... At line:1 char:65") because a quoted
  # command needs the call operator. Git Bash, which an older Claude Code uses,
  # chokes on a leading `&` instead, so only Grok's block gets the `& ` prefix.
  $co = if ($CallOperator) { '& ' } else { '' }
  $line = { param([string]$Name, [string]$Mode, [int]$Timeout) [ordered]@{ type='command'; command=('{0}"{1}" "{2}" {3}' -f $co,$Py,(Join-Path $Root $Name),$Mode); timeout=$Timeout } }
  $pre  = @([ordered]@{ matcher=$shellMatcher; hooks=@(& $line $dispatcher.Name '--pre' 15) })
  $post = @([ordered]@{ matcher=$shellMatcher; hooks=@(& $line $postHook.Name '--post' 15) })
  $stop = @($gates | Where-Object { $_.Stop } | ForEach-Object { [ordered]@{ hooks=@(& $line $_.Name '--stop' 30) } })
  [ordered]@{ PreToolUse = $pre; PostToolUse = $post; Stop = $stop }
}

if ($Uninstall) {
  Remove-DeadDrops
  foreach ($provider in @($Providers | Where-Object { $_ -in @('Claude','Grok') })) {
    $relative = if ($provider -eq 'Claude') { 'settings.json' } else { 'hooks\ultimate-bundle.json' }
    $target = Join-Path (Get-UabsProviderHome -Provider $provider -Catalog (Get-UabsCatalog)) $relative
    if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { continue }
    $before = [IO.File]::ReadAllText($target)
    $json = $before | ConvertFrom-Json
    if ($provider -eq 'Grok' -and (Test-EntireBundleHookDocument $json)) {
      if (-not $CheckOnly) { Backup-ProviderHookFile $target; Remove-Item -LiteralPath $target -Force }
    } else {
      $beforeSemantic = $json | ConvertTo-Json -Depth 32
      Merge-ProviderHookDocument -Document $json -NewBlock $null
      $after = $json | ConvertTo-Json -Depth 32
      if (-not $CheckOnly -and $after -cne $beforeSemantic) { Backup-ProviderHookFile $target; Set-Utf8NoBom -Path $target -Text $after }
    }
    Write-Host "cleaned selected provider: $target"
  }
  if ($Providers -contains 'Antigravity') {
    $agHome = Get-UabsProviderHome -Provider Antigravity -Catalog (Get-UabsCatalog)
    $agHooks = Join-Path $agHome 'hooks.json'
    if (Test-Path -LiteralPath $agHooks -PathType Leaf) {
      $before = [IO.File]::ReadAllText($agHooks)
      try {
        $doc = $before | ConvertFrom-Json
        $changed = $false
        foreach ($k in @('uabs-pre-tool', 'uabs-stop', 'uabs-post-tool', 'uabs-eol-guard')) {
          if ($null -ne $doc.PSObject.Properties[$k]) {
            $doc.PSObject.Properties.Remove($k)
            $changed = $true
          }
        }
        if ($changed -and -not $CheckOnly) {
          Backup-ProviderHookFile $agHooks
          Set-Utf8NoBom -Path $agHooks -Text ($doc | ConvertTo-Json -Depth 32)
        }
        if ($changed) { Write-Host "cleaned selected provider: $agHooks" }
      } catch { }
    }
  }
  if ($Providers -contains 'Kimi') {
    $kimiConfig = Join-Path (Get-UabsProviderHome -Provider Kimi -Catalog (Get-UabsCatalog)) 'config.toml'
    if (Test-Path -LiteralPath $kimiConfig -PathType Leaf) {
      if (-not (Test-Path -LiteralPath $kimiWire -PathType Leaf)) { throw 'TOOLS\hooks\kimi_wire.py is missing from the pack; the Kimi hooks were not removed.' }
      $wired = Invoke-KimiWire -Config $kimiConfig -More (@('--remove') + @(if ($CheckOnly) { '--check' }))
      if ($wired.Code -ne 0) { throw ('Kimi hook removal failed: ' + $wired.Text) }
      Write-Host ('Kimi    ' + $wired.Text)
    }
  }
  $hx = if ($Providers -contains 'Hermes') { Get-HermesExe } else { $null }
  if ($hx -and -not $CheckOnly -and (Test-Path -LiteralPath $wireSrc)) {
    foreach ($g in @($gates) + @($dispatcher)) {
      $wireArgs = @($wireSrc, $hx, $python, (Join-Path $installRoot $g.Name), '--remove')
      if (-not $g.Stop) { $wireArgs += '--pre-only' }
      Invoke-UabsHermesPython -HermesExe $hx -PythonArgs $wireArgs
      if ($LASTEXITCODE -ne 0) { throw "Hermes hook removal failed for $($g.Name)." }
    }
    if ($python) {
      & $python (Join-Path $hooksSrc 'hermes_gateway_guard.py') --remove-sitecustomize
    }
  }
  if (-not $CheckOnly) {
    foreach ($provider in @($Providers | Where-Object { $_ -in @('Claude','Hermes') })) {
      if ($provider -eq 'Claude') {
        $routeScript = Join-Path $installRoot 'agent_route_hook.py'
        if (Test-Path -LiteralPath $routeScript) {
          & $python $routeScript wire claude --remove
          if ($LASTEXITCODE -ne 0) { throw 'Claude agent route hook removal failed.' }
        }
      }
      foreach ($name in @('ponytail_auto.py','task_router_hook.py')) {
        $script = Join-Path $installRoot $name
        if (-not (Test-Path -LiteralPath $script)) { continue }
        $wireArgs = @($script, 'wire', $provider.ToLowerInvariant(), '--remove')
        if ($provider -eq 'Hermes') {
          if (-not $hx) { continue }
          Invoke-UabsHermesPython -HermesExe $hx -PythonArgs $wireArgs
        } else { & $python @wireArgs }
        if ($LASTEXITCODE -ne 0) { throw "$provider prompt hook removal failed for $name." }
      }
    }
  }
  Write-Host 'Codex: disable [plugins."completeness-gate@ultimate-bundle"] in ~/.codex/config.toml'
  exit 0
}

if (-not $CheckOnly) {
  New-Item -ItemType Directory -Force -Path $installRoot | Out-Null
  # The dispatcher goes last: its self-test imports the gates it runs.
  $hookList = @($shellWalk) + @($gates) + @($dispatcher) + @($postHook) + @($attributionGuard)
  $destList = @()
  foreach ($g in $hookList) {
    $dest = Join-Path $installRoot $g.Name
    Copy-Item -LiteralPath (Join-Path $hooksSrc $g.Name) -Destination $dest -Force
    $destList += $dest
  }
  # A retired hook's provider entries go in the merges below. Its file becomes a stand-in that does
  # nothing: a chat that is open during the install still starts it, and Python answers a missing
  # script with exit code 2, which hosts read as "block". Clean-StaleState removes it later.
  foreach ($g in $retiredHooks) {
    $old = Join-Path $installRoot $g.Name
    if ((Test-Path -LiteralPath $old -PathType Leaf) -and [IO.File]::ReadAllText($old) -notlike '*UABS-RETIRED-HOOK*') {
      # A host can be running it this instant; the next install retries.
      try { [IO.File]::WriteAllText($old, "# UABS-RETIRED-HOOK: chats opened before the update still start this file.`n"); Write-Host "retired hook emptied: $old" }
      catch { Write-Warning ("retired hook not emptied yet (" + $_.Exception.Message + "): " + $old) }
    }
  }
  # Run all hook --selftest checks in one Python process instead of 8 separate spawns.
  $batchPy = @'
import base64, concurrent.futures, json, os, subprocess, sys
paths = json.loads(base64.b64decode(sys.argv[1]).decode('utf-8'))
def run_one(p):
    r = subprocess.run([sys.executable, p, '--selftest'], capture_output=True, text=True)
    return (os.path.basename(p), r.returncode, (r.stdout + r.stderr).strip())
with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(paths)))) as ex:
    res = list(ex.map(run_one, paths))
print(json.dumps(res))
'@
  $pathsB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject @($destList) -Compress)))
  $selftestEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try {
    $batchOut = $batchPy | & $python - $pathsB64 2>&1
    $batchCode = $LASTEXITCODE
  } finally { $ErrorActionPreference = $selftestEap }
  if ($batchCode -ne 0) {
    throw "Hook batch self-test runner failed (exit $batchCode):`n$($batchOut | Out-String)"
  }
  $batchJsonLine = @($batchOut | Where-Object { ([string]$_).TrimStart().StartsWith('[') } | Select-Object -Last 1)
  if (-not $batchJsonLine.Count) {
    throw "Hook batch self-test returned no JSON output."
  }
  $rows = ([string]$batchJsonLine[0]) | ConvertFrom-Json
  foreach ($row in $rows) {
    $name = [string]$row[0]; $code = [int]$row[1]; $msg = [string]$row[2]
    $dest = Join-Path $installRoot $name
    if ($code -ne 0 -or $msg -notmatch '\bPASS$') {
      throw "$name self-test failed (exit $code), refusing to wire it:`n$msg"
    }
    Write-Host "gate: $dest  (self-test PASS)"
  }
}
Write-Host "interpreter: $python"
Remove-DeadDrops

# The prompt and agent hooks wire themselves (Python); both read these two values.
# Hermes runs its wiring in its own interpreter, whose versioned folder moves with
# every Hermes update, so the stable user Python is named here.
$claudeDirect = ($Providers -contains 'Claude') -and (Test-UabsClaudeDirectHooks)
$env:UABS_HOOK_PYTHON = $python
$env:UABS_CLAUDE_DIRECT_HOOKS = if ($claudeDirect) { '1' } else { '0' }

# `hermes config path` starts the whole Hermes CLI (~4 s) and its answer does
# not depend on anything this script writes, so it starts now, in the
# background, with HERMES_HOME cleared exactly as the Hermes section below
# clears it; that section collects the answer. Without a result (no start, a
# failure, another launcher) the section asks again in the foreground.
$script:HermesConfigPathRead = $null
$script:HermesConfigLines = $null
$script:HermesPromptWires = New-Object System.Collections.Generic.List[string]
if (-not $CheckOnly -and ($Providers -contains 'Hermes')) {
  $hxEarly = Get-HermesExe
  if ($hxEarly) {
    try {
      $psi = New-Object System.Diagnostics.ProcessStartInfo
      $psi.FileName = $hxEarly
      $psi.Arguments = 'config path'
      $psi.UseShellExecute = $false
      $psi.CreateNoWindow = $true
      $psi.RedirectStandardInput = $true
      $psi.RedirectStandardOutput = $true
      $psi.RedirectStandardError = $true
      $psi.StandardOutputEncoding = New-Object System.Text.UTF8Encoding $false
      $psi.StandardErrorEncoding = New-Object System.Text.UTF8Encoding $false
      if ($psi.EnvironmentVariables.ContainsKey('HERMES_HOME')) { $psi.EnvironmentVariables.Remove('HERMES_HOME') }
      $earlyProc = [System.Diagnostics.Process]::Start($psi)
      try { $earlyProc.StandardInput.Close() } catch { }
      $script:HermesConfigPathRead = @{ Exe = $hxEarly; Proc = $earlyProc; Out = $earlyProc.StandardOutput.ReadToEndAsync(); Err = $earlyProc.StandardError.ReadToEndAsync() }
    } catch { $script:HermesConfigPathRead = $null }
  }
}

function Get-UabsEarlyHermesConfigPath([string]$Exe) {
  <# The background `hermes config path` stdout lines, or $null to ask again. #>
  $read = $script:HermesConfigPathRead
  $script:HermesConfigPathRead = $null
  if (-not $read -or $read.Exe -ne $Exe) { return $null }
  try {
    if (-not $read.Proc.WaitForExit(120000)) { try { $read.Proc.Kill() } catch { }; return $null }
    $read.Proc.WaitForExit()
    if ($read.Proc.ExitCode -ne 0 -or -not $read.Out.Wait(5000)) { return $null }
    $text = ([string]$read.Out.Result).Replace("`r`n", "`n")
    if ($text.EndsWith("`n")) { $text = $text.Substring(0, $text.Length - 1) }
    return ,([string[]]($text -split "`n"))
  } catch { return $null }
  finally { try { $read.Proc.Dispose() } catch { } }
}

# Ponytail Auto: the mode is decided from the prompt outside the model, so no extra
# call is spent and the choice is reproducible. Only Hermes and Claude expose a
# prompt-time injection point; the other providers keep the manual commands.
$autoSrc = Join-Path $hooksSrc 'ponytail_auto.py'
$autoDest = Join-Path $installRoot 'ponytail_auto.py'
if (-not $CheckOnly -and (Test-Path -LiteralPath $autoSrc)) {
  Copy-Item -LiteralPath $autoSrc -Destination $autoDest -Force
  $autoEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $autoCheck = & $python $autoDest self-check 2>&1 | Out-String } finally { $ErrorActionPreference = $autoEap }
  if ($LASTEXITCODE -eq 0) {
    Write-Host ("ponytail auto: " + $autoCheck.Trim())
    # Only the selected providers may be changed. CheckOnly must not copy or wire.
    foreach ($provider in @($Providers | Where-Object { $_ -in @('Claude','Hermes') })) {
      if ($provider -eq 'Hermes') {
        # Wired below with the task router in one Hermes start.
        if (Get-HermesExe) { $script:HermesPromptWires.Add($autoDest) }
        continue
      }
      & $python $autoDest wire claude --if-auto
      if ($LASTEXITCODE -ne 0) { throw "$provider Ponytail hook wiring failed." }
    }
  } else {
    throw "Ponytail prompt hook self-check failed: $autoCheck"
  }
}

# Task router: the same prompt-time injection point, one line naming the owner skill. It
# copies its local dependency so it also runs from the installed folder, away from
# the repository checkout.
$routerSrc = Join-Path $hooksSrc 'task_router_hook.py'
$routerDest = Join-Path $installRoot 'task_router_hook.py'
if (-not $CheckOnly -and (Test-Path -LiteralPath $routerSrc)) {
  Copy-Item -LiteralPath $routerSrc -Destination $routerDest -Force
  foreach ($dep in @('task_route.py')) {
    $depSrc = Join-Path (Split-Path -Parent $hooksSrc) $dep
    if (Test-Path -LiteralPath $depSrc) { Copy-Item -LiteralPath $depSrc -Destination (Join-Path $installRoot $dep) -Force }
  }
  $routerEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $routerCheck = & $python $routerDest self-check 2>&1 | Out-String } finally { $ErrorActionPreference = $routerEap }
  if ($LASTEXITCODE -eq 0) {
    Write-Host ("task router: " + $routerCheck.Trim())
    foreach ($provider in @($Providers | Where-Object { $_ -in @('Claude','Hermes') })) {
      if ($provider -eq 'Hermes') {
        if (Get-HermesExe) { $script:HermesPromptWires.Add($routerDest) }
        continue
      }
      & $python $routerDest wire claude
      if ($LASTEXITCODE -ne 0) { throw "$provider task router hook wiring failed." }
    }
  } else {
    throw "Task router hook self-check failed: $routerCheck"
  }
}

# Both prompt hooks go into Hermes in one start of its interpreter (~2.5 s each),
# and the config path read once in the background above is handed to them, so
# neither asks `hermes config path` again (~4 s per ask). The path is passed only
# when HERMES_HOME is unset here, which is how that background read ran.
if ($script:HermesPromptWires.Count) {
  $hx = Get-HermesExe
  $script:HermesConfigLines = Get-UabsEarlyHermesConfigPath -Exe $hx
  $primaryConfig = ''
  if ($null -ne $script:HermesConfigLines) { $primaryConfig = ([string]@($script:HermesConfigLines)[0]).Trim() }
  $savedPromptConfig = $env:UABS_HERMES_CONFIG
  $promptWireCode = 'import os, runpy, sys, traceback
failed = []
for path in sys.argv[1:]:
    # Ponytail Auto is wired only while the mode is auto, as for Claude.
    sys.argv = [path, ''wire'', ''hermes''] + ([''--if-auto''] if os.path.basename(path) == ''ponytail_auto.py'' else [])
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    try:
        runpy.run_path(path, run_name=''__main__'')
    except SystemExit as exc:
        if exc.code not in (0, None):
            failed.append(path)
    except Exception:
        traceback.print_exc()
        failed.append(path)
for path in failed:
    print(''Hermes prompt hook wiring failed: '' + path)
sys.exit(1 if failed else 0)
'
  try {
    if (-not $env:HERMES_HOME -and $primaryConfig -and (Test-Path -LiteralPath $primaryConfig -PathType Leaf)) { $env:UABS_HERMES_CONFIG = $primaryConfig }
    else { Remove-Item Env:\UABS_HERMES_CONFIG -ErrorAction SilentlyContinue }
    Invoke-UabsHermesPython -HermesExe $hx -PythonArgs (@('-c', $promptWireCode) + @($script:HermesPromptWires.ToArray()))
    if ($LASTEXITCODE -ne 0) { throw 'Hermes prompt hook wiring failed (the line above names the hook).' }
  } finally {
    if ($null -eq $savedPromptConfig) { Remove-Item Env:\UABS_HERMES_CONFIG -ErrorAction SilentlyContinue }
    else { $env:UABS_HERMES_CONFIG = $savedPromptConfig }
  }
}

# Agent route: a Claude-only PreToolUse note on a same-tier or untiered subagent
# spawn. It warns and never blocks; its own wire step backs up settings.json and
# replaces only its own entry.
$routeSrc = Join-Path $hooksSrc 'agent_route_hook.py'
$routeDest = Join-Path $installRoot 'agent_route_hook.py'
if (-not $CheckOnly -and ($Providers -contains 'Claude') -and (Test-Path -LiteralPath $routeSrc)) {
  Copy-Item -LiteralPath $routeSrc -Destination $routeDest -Force
  $routeEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $routeCheck = & $python $routeDest --selftest 2>&1 | Out-String; $routeCode = $LASTEXITCODE } finally { $ErrorActionPreference = $routeEap }
  if ($routeCode -ne 0 -or $routeCheck.Trim() -notmatch '\bPASS$') { throw "Agent route hook self-test failed: $routeCheck" }
  $routeOut = & $python $routeDest wire claude
  if ($LASTEXITCODE -ne 0) { throw 'Claude agent route hook wiring failed.' }
  Write-Host ('agent route: ' + (@($routeOut) -join ' '))
}

$block = New-HookBlock -Py $python -Root $installRoot -Direct:$claudeDirect

foreach ($p in $Providers) {
  switch ($p) {

    'Claude' {
      $target = Join-Path (Get-UabsProviderHome -Provider Claude -Catalog (Get-UabsCatalog)) 'settings.json'
      if (-not (Test-Path -LiteralPath (Split-Path -Parent $target))) { Write-Host 'Claude  not installed'; break }
      if ($CheckOnly) { Write-Host "Claude  would merge $target"; break }
      $json = if (Test-Path -LiteralPath $target) { [IO.File]::ReadAllText($target) | ConvertFrom-Json } else { [pscustomobject]@{} }
      # Compared as parsed JSON: Claude Code rewrites settings.json in its own
      # layout (plugin updates), and a byte compare rewrote it back every run.
      $settingsBefore = ConvertTo-HookCompareText $json
      Merge-ProviderHookDocument -Document $json -NewBlock $block
      $settingsText = $json | ConvertTo-Json -Depth 32
      # A repeat install with nothing to change writes nothing and leaves no backup.
      if ((Test-Path -LiteralPath $target -PathType Leaf) -and $settingsBefore -ceq (ConvertTo-HookCompareText $json)) {
        Write-Host 'Claude  settings.json already carries the bundle hooks'; break
      }
      if (Test-Path -LiteralPath $target -PathType Leaf) { Backup-ProviderHookFile $target }
      Set-Utf8NoBom -Path $target -Text $settingsText
      Write-Host ('Claude  merged the bundle hooks into settings.json (' + $(if ($claudeDirect) { 'started directly, only for matching commands' } else { 'shell form' }) + ')')
    }

    'Grok' {
      $dir = Join-Path (Get-UabsProviderHome -Provider Grok -Catalog (Get-UabsCatalog)) 'hooks'
      if (-not (Test-Path -LiteralPath (Split-Path -Parent $dir))) { Write-Host 'Grok    not installed'; break }
      if ($CheckOnly) { Write-Host "Grok    would write $dir\ultimate-bundle.json"; break }
      New-Item -ItemType Directory -Force -Path $dir | Out-Null
      # A config reset can resurrect the two incompatible Claude Stop hooks.
      # The standalone repair must fix inheritance too, without changing MCPs.
      Set-UabsGrokCompatCells -HooksOnly
      Repair-UabsGrokImpeccableHook -Path (Join-Path $dir 'impeccable.json')
      $grokBlock = New-HookBlock -Py $python -Root $installRoot -CallOperator
      $hookFile = Join-Path $dir 'ultimate-bundle.json'
      $json = if (Test-Path -LiteralPath $hookFile -PathType Leaf) { [IO.File]::ReadAllText($hookFile) | ConvertFrom-Json } else { [pscustomobject]@{} }
      $hookBefore = ConvertTo-HookCompareText $json
      Merge-ProviderHookDocument -Document $json -NewBlock $grokBlock
      $hookText = $json | ConvertTo-Json -Depth 32
      if ((Test-Path -LiteralPath $hookFile -PathType Leaf) -and $hookBefore -ceq (ConvertTo-HookCompareText $json)) {
        Write-Host 'Grok    ~/.grok/hooks/ultimate-bundle.json already current'; break
      }
      if (Test-Path -LiteralPath $hookFile -PathType Leaf) { Backup-ProviderHookFile $hookFile }
      Set-Utf8NoBom -Path $hookFile -Text $hookText
      Write-Host 'Grok    wired ~/.grok/hooks/ultimate-bundle.json (PowerShell call-operator form)'
    }

    'Codex' {
      $cfg = Join-Path $codexHome 'config.toml'
      if (-not (Test-Path -LiteralPath $cfg)) { Write-Host 'Codex   not installed'; break }
      if ($CheckOnly) { Write-Host 'Codex   skill/native-plugin enforcement (no executable trust prompt)'; break }

      Write-Host 'Codex   skill/native-plugin enforcement (legacy executable gate disabled; trust state untouched)'
    }

    'Hermes' {
      $hx = Get-HermesExe
      if (-not $hx) { Write-Host 'Hermes  not installed'; break }
      $yamlPython = Get-UabsPythonExecutable
      if (-not $yamlPython) { throw 'Hermes hook wiring requires a working shared user Python; none was found.' }
      if (-not (Test-Path -LiteralPath $wireSrc)) { Write-Host 'Hermes  hermes_wire.py missing from pack'; break }
      if ($CheckOnly) { Write-Host "Hermes  would merge hooks into $(& $hx config path)"; break }

      # Desktop and `hermes update` spawn the store Python with -I. A shell
      # hook never sees that process. sitecustomize does, and -I still imports it.
      # Install this before the config merge: a locked profile config must not
      # leave the process-start guard uninstalled.
      $guard = Join-Path $installRoot 'hermes_gateway_guard.py'
      & $yamlPython $guard --install-sitecustomize
      if ($LASTEXITCODE -ne 0) { throw "Hermes store-Python guard install failed with exit $LASTEXITCODE." }

      # Hand off to hermes_wire.py: it asks `hermes config path` for the real
      # location, parses the existing YAML instead of appending text to it, and
      # verifies the result round-trips before reporting success. Writing this
      # config by hand is what shipped broken in v6.8.1.
      # The default config is not the only one agents read. A named profile
      # with its own hooks: block (the desktop primary is one of these) never
      # sees a hook written only at the root.
      $savedHermesHome = $env:HERMES_HOME
      $homes = New-Object System.Collections.Generic.List[string]
      try {
        Remove-Item Env:\HERMES_HOME -ErrorAction SilentlyContinue
        # Already collected for the prompt hooks when they were wired above.
        $earlyLines = if ($null -ne $script:HermesConfigLines) { $script:HermesConfigLines } else { Get-UabsEarlyHermesConfigPath -Exe $hx }
        if ($null -ne $earlyLines){ $primary = @($earlyLines | Select-Object -First 1) }
        else { $primary = @(Get-UabsNativeStdout -Exe $hx -CmdArgs @('config','path') | Select-Object -First 1) }
        $primary = [string]$primary
        if ($primary) { $primary = $primary.Trim() }
        if ($primary) {
          $rootHome = Split-Path -Parent $primary
          $homes.Add($rootHome)
          $profileRoot = Join-Path $rootHome 'profiles'
          if (Test-Path -LiteralPath $profileRoot -PathType Container) {
            foreach ($dir in @(Get-ChildItem -LiteralPath $profileRoot -Directory)) {
              if (Test-Path -LiteralPath (Join-Path $dir.FullName 'config.yaml') -PathType Leaf) {
                $homes.Add($dir.FullName)
              }
            }
          }
        }
      } finally {
        if ($null -eq $savedHermesHome) { Remove-Item Env:\HERMES_HOME -ErrorAction SilentlyContinue }
        else { $env:HERMES_HOME = $savedHermesHome }
      }
      if ($homes.Count -eq 0) { throw 'Hermes config path did not resolve a home to wire.' }
      # One pre_tool_call entry for the terminal tool, then each gate keeps
      # only its pre_verify entry or, without one, is removed. The dispatcher
      # is wired first, so a failure part-way leaves a check doubled, never
      # missing. A retired hook loses both of its entries.
      $hermesWires = @(,@($dispatcher.Name, '--pre-only'))
      foreach ($g in $gates) {
        if ($g.Stop) { $hermesWires += ,@($g.Name, '--stop-only') }
        else { $hermesWires += ,@($g.Name, '--remove', '--pre-only') }
      }
      foreach ($g in $retiredHooks) { $hermesWires += ,@($g.Name, '--remove') }
      # Every wiring for every home goes to hermes_wire.py as one plan: a start
      # of Hermes's interpreter costs about 3 s, and one call per wiring took
      # three minutes on a ten-profile machine. The script sets HERMES_HOME per
      # item and keeps the five attempts each wiring had as its own call.
      $wirePlan = New-Object System.Collections.Generic.List[object]
      foreach ($hermesHome in $homes) {
        foreach ($wire in $hermesWires) {
          $wireArgs = @((Join-Path $installRoot $wire[0])) + @($wire | Select-Object -Skip 1)
          if ($wireArgs -notcontains '--remove') { $wireArgs += '--approve' }
          # This home came from `hermes config path` or its profiles folder above.
          $knownCfg = Join-Path $hermesHome 'config.yaml'
          if (Test-Path -LiteralPath $knownCfg -PathType Leaf) { $wireArgs += @('--config', $knownCfg) }
          $wirePlan.Add(@{ home = [string]$hermesHome; argv = [string[]]$wireArgs })
        }
      }
      $planFile = Join-Path ([IO.Path]::GetTempPath()) ('uabs-hermes-wire-' + [guid]::NewGuid().ToString('N') + '.json')
      $savedHermesHome = $env:HERMES_HOME
      try {
        [IO.File]::WriteAllText($planFile, (ConvertTo-Json -InputObject @($wirePlan.ToArray()) -Depth 4), (New-Object Text.UTF8Encoding $false))
        Invoke-UabsHermesPython -HermesExe $hx -PythonArgs @($wireSrc, $hx, $yamlPython, '--batch', $planFile)
        if ($LASTEXITCODE -ne 0) { throw 'Hermes hook wiring failed (the line above names the gate and home).' }
      } finally {
        Remove-Item -LiteralPath $planFile -Force -ErrorAction SilentlyContinue
        if ($null -eq $savedHermesHome) { Remove-Item Env:\HERMES_HOME -ErrorAction SilentlyContinue }
        else { $env:HERMES_HOME = $savedHermesHome }
      }
      # Only the exact, self-tested bundle commands above are persisted. Never
      # set hooks_auto_accept=true, which would approve future third-party hooks.
      # This run rewrote the hook scripts, and Hermes pins each approval to the
      # script's mtime. Refresh the bundle-owned approvals here, where the
      # rewrite happened: a hooks-only install used to leave every profile
      # warning "script modified since approval" until the next full install.
      $approvalSrc = Join-Path $hooksSrc 'hermes_approvals.py'
      if (Test-Path -LiteralPath $approvalSrc -PathType Leaf) {
        $approvalEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        try { $approvalOut = @(& $python $approvalSrc '--refresh' '--home' $homes[0] 2>&1) } finally { $ErrorActionPreference = $approvalEap }
        if ($LASTEXITCODE -eq 0) { Write-Host ('Hermes  ' + [string]($approvalOut | Select-Object -Last 1)) }
        else { Write-Warning ('Hermes hook approvals not refreshed: ' + (($approvalOut | Select-Object -Last 3) -join ' | ') + '. Run: python TOOLS\hooks\hermes_approvals.py --refresh') }
      }
      & $hx hooks list
      if ($LASTEXITCODE -ne 0) { throw "Hermes hook verification failed with exit $LASTEXITCODE." }
    }

    'Kimi' {
      $kimiHome = Get-UabsProviderHome -Provider Kimi -Catalog (Get-UabsCatalog)
      if (-not (Test-Path -LiteralPath $kimiHome -PathType Container)) { Write-Host 'Kimi    not installed'; break }
      $kimiExe = Resolve-UabsProviderExe -Provider Kimi
      if (-not $kimiExe) { Write-Host 'Kimi    no hooks wired: the kimi command was not found, and only `kimi doctor config` can check its config.toml'; break }
      if (-not (Test-Path -LiteralPath $kimiWire -PathType Leaf)) { throw 'Required TOOLS\hooks\kimi_wire.py is missing from the pack.' }
      $wired = Invoke-KimiWire -Config (Join-Path $kimiHome 'config.toml') -More (@('--python', $python, '--kimi', $kimiExe) + @(if ($CheckOnly) { '--check' }))
      # A config.toml Kimi itself refuses is the user's to repair; the other apps still get their hooks.
      if ($wired.Code -eq 0) { Write-Host ('Kimi    ' + $wired.Text) }
      else { Write-Warning ('Kimi hooks not wired: ' + $wired.Text) }
    }

    'Antigravity' {
      $agHome = Get-UabsProviderHome -Provider Antigravity -Catalog (Get-UabsCatalog)
      if (-not (Test-Path -LiteralPath $agHome -PathType Container)) { Write-Host 'Antigravity not installed'; break }
      $agHooks = Join-Path $agHome 'hooks.json'
      if ($CheckOnly) { Write-Host "Antigravity would merge $agHooks"; break }
      $doc = if (Test-Path -LiteralPath $agHooks -PathType Leaf) {
        try { [IO.File]::ReadAllText($agHooks) | ConvertFrom-Json } catch { [pscustomobject]@{} }
      } else { [pscustomobject]@{} }
      if ($null -eq $doc -or ($doc -is [string])) { $doc = [pscustomobject]@{} }
      $agBefore = ConvertTo-HookCompareText $doc
      $preEntry = [ordered]@{
        PreToolUse = @([ordered]@{
          matcher = 'run_command'
          hooks   = @([ordered]@{
            type    = 'command'
            command = ('"' + $python + '" "' + (Join-Path $installRoot $dispatcher.Name) + '" --pre')
            # The dispatcher ends itself at 12 s. Before 1.5.25 Antigravity blocked
            # the tool when it had to kill a hook, so it gets more time than that.
            timeout = 20
          })
        })
      }
      $doc | Add-Member -NotePropertyName 'uabs-pre-tool' -NotePropertyValue $preEntry -Force
      # Stop is a flat list without a matcher. The gate answers `continue` at most
      # once per finding, and never while Antigravity reports continuationActive.
      $stopEntry = [ordered]@{
        Stop = @($gates | Where-Object { $_.Stop } | ForEach-Object {
          [ordered]@{ type = 'command'; command = ('"' + $python + '" "' + (Join-Path $installRoot $_.Name) + '" --stop'); timeout = 30 }
        })
      }
      $doc | Add-Member -NotePropertyName 'uabs-stop' -NotePropertyValue $stopEntry -Force
      # Older releases also wired a post-write hook whose reply here was always {},
      # and the retired line-ending hook (eol_guard.py): both keys go.
      foreach ($oldKey in @('uabs-post-tool', 'uabs-eol-guard')) {
        if ($null -ne $doc.PSObject.Properties[$oldKey]) { $doc.PSObject.Properties.Remove($oldKey) }
      }
      $hookText = $doc | ConvertTo-Json -Depth 32
      if ((Test-Path -LiteralPath $agHooks -PathType Leaf) -and $agBefore -ceq (ConvertTo-HookCompareText $doc)) {
        Write-Host 'Antigravity ~/.gemini/config/hooks.json already current'; break
      }
      if (Test-Path -LiteralPath $agHooks -PathType Leaf) { Backup-ProviderHookFile $agHooks }
      Set-Utf8NoBom -Path $agHooks -Text $hookText
      Write-Host 'Antigravity wired ~/.gemini/config/hooks.json (uabs-pre-tool, uabs-stop)'
    }

    'GrokBot' {
      Write-Host 'GrokBot no local hook surface (hooks are account-side); skills and the workspace AGENTS.md are wired by the installer'
    }
  }
}

Write-Host ''
Write-Host 'Restart each app. Verify: hermes hooks doctor. Codex uses skill/native-plugin enforcement without an executable trust prompt.'
