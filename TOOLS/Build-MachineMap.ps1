<#
.SYNOPSIS
  Write a compact map of where things live on THIS machine for the AI to read.

.DESCRIPTION
  Agents spend real usage rediscovering the same paths every session (and users
  retype them: one user pasted the same folder map into 36 sessions). This
  writes MACHINE-MAP.md into the personal profile folder (default
  %USERPROFILE%\.uabs\profile); the installer adds it, with PROFILE.md, to every
  provider's instruction file. It is regenerated on every install, never
  shipped, and never contains file contents, keys or tokens: only folder paths,
  installed game names and tool roots.

  Read-only except for the one output file.
#>
[CmdletBinding()]
param(
  [string]$ProfileRoot,
  [string]$PackRoot,
  [switch]$Print
)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
$ProfileRoot = Get-UabsProfileRoot $ProfileRoot
$lines = New-Object System.Collections.Generic.List[string]
function Add([string]$label, [string[]]$items, [int]$max = 1200) {
  $items = @($items | Where-Object { $_ } | Select-Object -Unique)
  if (-not $items.Count) { return }
  $text = $items -join '; '
  if ($text.Length -gt $max) { $text = $text.Substring(0, $max).TrimEnd(';', ' ') + ' ...' }
  $lines.Add('- ' + $label + ': ' + $text)
}
function Short([string]$path) {
  # Shorter and still exact: the user folder as %USERPROFILE%.
  if ($env:USERPROFILE -and $path.StartsWith($env:USERPROFILE, [StringComparison]::OrdinalIgnoreCase)) { return '%USERPROFILE%' + $path.Substring($env:USERPROFILE.Length) }
  $pf86 = 'C:\Program Files (x86)\'
  if ($path.StartsWith($pf86, [StringComparison]::OrdinalIgnoreCase)) { return '%ProgramFiles(x86)%\' + $path.Substring($pf86.Length) }
  $pf = 'C:\Program Files\'
  if ($path.StartsWith($pf, [StringComparison]::OrdinalIgnoreCase)) { return '%ProgramFiles%\' + $path.Substring($pf.Length) }
  return $path
}

# Steam libraries and the games installed in each.
$steam = $null
try { $steam = (Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -Name SteamPath -ErrorAction Stop).SteamPath.Replace('/', '\') } catch {}
$libs = @()
if ($steam) {
  # libraryfolders.vdf keeps the real casing; the registry value is lowercase.
  $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
  if (Test-Path -LiteralPath $vdf -PathType Leaf) {
    foreach ($m in [regex]::Matches([IO.File]::ReadAllText($vdf), '"path"\s+"([^"]+)"')) { $libs += $m.Groups[1].Value.Replace('\\', '\') }
  }
  $libs += $steam
}
# The full game list goes to GAMES.md, which is read on demand; only the
# library roots ride on every request.
$seen = @{}
$games = New-Object System.Collections.Generic.List[string]
$commons = @()
foreach ($lib in $libs) {
  $full = [IO.Path]::GetFullPath($lib).TrimEnd('\')
  if ($seen.ContainsKey($full.ToLowerInvariant())) { continue }
  $seen[$full.ToLowerInvariant()] = $true
  $names = @()
  foreach ($acf in @(Get-ChildItem -LiteralPath (Join-Path $full 'steamapps') -Filter 'appmanifest_*.acf' -File -ErrorAction SilentlyContinue)) {
    $m = [regex]::Match([IO.File]::ReadAllText($acf.FullName), '"installdir"\s+"([^"]+)"')
    if ($m.Success -and $m.Groups[1].Value -notmatch '(?i)^(Steamworks Shared|Steam Controller Configs)$|redist|proton|runtime') { $names += $m.Groups[1].Value }
  }
  if ($names.Count) {
    $common = Join-Path $full 'steamapps\common'
    $commons += $common
    $games.Add('## ' + $common)
    # Two manifests can carry one name (a game and its tool or test branch): list it once.
    foreach ($n in ($names | Sort-Object -Unique)) { $games.Add('- ' + $n) }
    $games.Add('')
  }
}
if ($commons.Count) { Add ('Steam game folders (installed list: ' + (Short (Join-Path $ProfileRoot 'GAMES.md')) + ')') $commons }

# Mod managers and game log/config folders.
$vortex = Join-Path $env:APPDATA 'Vortex'
Add ('Vortex staging (' + (Short $vortex) + '\<game>\mods)') @(Get-ChildItem -LiteralPath $vortex -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'mods') } | ForEach-Object Name)
$mo2 = Join-Path $env:LOCALAPPDATA 'ModOrganizer'
Add ('MO2 instances (' + (Short $mo2) + ')') @(Get-ChildItem -LiteralPath $mo2 -Directory -ErrorAction SilentlyContinue | ForEach-Object Name)
$myGames = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games'
Add ('Game logs/configs (' + (Short $myGames) + ')') @(Get-ChildItem -LiteralPath $myGames -Directory -ErrorAction SilentlyContinue | ForEach-Object Name)

# Tool roots the user or the bundle exported (paths only).
$roots = @()
foreach ($scope in 'User', 'Process') {
  foreach ($kv in ([Environment]::GetEnvironmentVariables($scope)).GetEnumerator()) {
    $name = [string]$kv.Key; $value = [string]$kv.Value
    if ($name -notmatch '(_ROOT|_HOME|_INSTANCE|_MCP)$' -or $name -match '(?i)token|key|secret|password|^SPOOKY_') { continue }
    if ($value -and (Test-Path -LiteralPath $value)) { $roots += ($name + '=' + (Short $value)) }
  }
}
Add 'Tool roots' ($roots | Sort-Object -Unique)
$skyrimVaults = @(Get-UabsSkyrimToolDirectories | ForEach-Object { Short $_ })
if ($skyrimVaults.Count) { Add 'Tool folders (UABS_TOOL_ROOTS hints and the Forge parent)' $skyrimVaults }

# AI app homes that exist here.
$homes = @()
foreach ($h in @(
  @('Claude', (Join-Path $env:USERPROFILE '.claude')), @('Codex', (Join-Path $env:USERPROFILE '.codex')),
  @('Codex skills', (Join-Path $env:USERPROFILE '.agents\skills')), @('Grok', (Join-Path $env:USERPROFILE '.grok')),
  @('Hermes', (Join-Path $env:LOCALAPPDATA 'hermes')), @('Kimi', (Join-Path $env:USERPROFILE '.kimi-code')),
  @('Antigravity (Google Gemini; its command is agy)', (Join-Path $env:USERPROFILE '.gemini\config')),
  @('GrokBot (xAI desktop agent)', (Join-Path $env:USERPROFILE '.grokbot'))
)) { if (Test-Path -LiteralPath $h[1]) { $homes += ($h[0] + ' ' + (Short $h[1])) } }
Add 'AI app homes' $homes
Add 'This bundle' @((Short $PackRoot))
# Two commands reach every bundle tool from any project; the full path is given
# once, for a shell that does not have the command folder on PATH.
$uabsCopy = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\tools\uabs.py'
$uabsPath = if (Test-Path -LiteralPath $uabsCopy -PathType Leaf) { $uabsCopy } else { Join-Path $PackRoot 'TOOLS\uabs.py' }
Add ('Bundle tools (`uabs` lists them; without PATH: python ' + (Short $uabsPath) + ')') @(
  'uabs task next|status|resume|handoff --root <project>', 'uabs inbox', 'uabs reuse run -- <command>', 'uabs quality init|check',
  'uabs lesson drop <owner|project> --title ...', 'uabs prune <project>', 'uabs wait -Sha <commit>'
)
Add 'Measure a picture, video, 3D model or game window (never trust a look alone)' @('eyeproof --help')

$gh = Get-Command gh -ErrorAction SilentlyContinue
if ($gh) {
  $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $login = (& $gh.Source api user --jq .login 2>$null | Out-String).Trim() } finally { $ErrorActionPreference = $prev }
  if ($LASTEXITCODE -eq 0 -and $login -match '^[A-Za-z0-9-]+$') { Add 'GitHub account (gh)' @($login) }
}

# Run Python: modern WindowsApps aliases may be the install manager, not a Store stub.
$python = Get-UabsPythonExecutable
if ($python) {
  Add 'Python' @('shared runtime ' + (Short $python) + ' (`python` or `UABS_PYTHON`); venv/uv per tool, never a second base interpreter; embedded app runtimes stay app-owned')
}

# Developer CLIs that answer by name. Without this line an agent (Hermes reads
# only this map, never the inline profile) assumes rg/jq/pwsh are absent and
# falls back to slower routes. Names only: a lookup, no process is started.
# The persisted user + machine PATH is merged in so a tool installed after this
# shell started (winget adds one PATH entry per package) is still seen.
$savedPath = $env:Path
try {
  $env:Path = @($env:Path, [Environment]::GetEnvironmentVariable('Path', 'User'), [Environment]::GetEnvironmentVariable('Path', 'Machine')) -join ';'
  # Only the tools an agent would not assume; git, node, compilers and the like
  # are probed anyway, and every name here costs bytes on each request.
  $devClis = @(foreach ($n in 'rg', 'fd', 'jq', 'yq', 'bat', 'fzf', 'delta', 'ast-grep', 'hyperfine', 'tokei', 'pwsh', 'make', 'bun', 'deno', 'uv', 'ruff', 'pytest', 'mypy', 'pyright', 'rtk', 'docker') {
    if (Get-Command $n -CommandType Application, ExternalScript -ErrorAction SilentlyContinue) { $n }
  })
} finally { $env:Path = $savedPath }
if ($devClis.Count) { Add 'Dev CLIs on PATH' @($devClis -join ' ') }

# Apps and owner forges that answer by name. Read-only here: the installer runs
# `app_paths.py --fix` before this script; this only records the result.
$appScript = Join-Path $PackRoot 'TOOLS\app_paths.py'
if ($python -and (Test-Path -LiteralPath $appScript -PathType Leaf)) {
  $prevApp = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $appJson = @(& $python $appScript '--json' 2>$null) -join "`n" } finally { $ErrorActionPreference = $prevApp }
  try { $appReport = $appJson | ConvertFrom-Json } catch { $appReport = $null }
  $byName = @(); $byPath = @(); $bashNote = ''
  if ($appReport) {
    # An agent that types `bash` in PowerShell gets Windows' WSL starter.
    if (@($appReport.apps | Where-Object { $_.command -eq 'gitbash' -and $_.path }).Count) { $bashNote = '; bash = WSL, use gitbash' }
    foreach ($app in @($appReport.apps | Where-Object { $_.path })) {
      # This text rides on every request: a name that works needs no path.
      $label = $app.command + $(if ($app.version) { ' ' + $app.version } else { '' })
      if ($app.status -eq 'ok') { $byName += $label } else { $byPath += ($label + ' = ' + $(if ($app.note) { $app.note } else { Short $app.path })) }
    }
    Add ('Apps on PATH (user PATH; curated shells: app_paths - never download a second copy' + $bashNote + ')') $byName
    Add 'Apps not on PATH (run by path)' $byPath
    # Names come from each owner's registry row or in-repo uabs-companion.json; no
    # version is written (the owner's tag is the source). Action verbs such as
    # start-vision load a model or start a server on any argument, so they are
    # listed apart from the CLIs that `--help` is safe on.
    $forgeRows = @($appReport.forges | Where-Object { $_.id -ne 'bundle' } | Where-Object { $_.status -eq 'ok' -or $_.status -eq 'provided' })
    $actionRx = '^(start|stop|run|launch|open|kill)-'
    $forgeNames = @($forgeRows | Where-Object { $_.name -notmatch $actionRx } | ForEach-Object { $_.name })
    $forgeActions = @($forgeRows | Where-Object { $_.name -match $actionRx } | ForEach-Object { $_.name })
    # One short suffix, not a second line: this text rides on every request.
    if ($forgeActions.Count) { $forgeNames += ('actions, no --help: ' + ($forgeActions -join ', ')) }
    if ($forgeNames.Count) { Add 'Owner forge commands on PATH (`<name> --help` first)' $forgeNames }
    Add 'Repair a name or PATH' @('uabs paths --fix')
  }
}

# The four programs an asset or game task reaches for first. A missing one is
# named so an agent offers it instead of failing or downloading a stray copy.
$creativeScript = Join-Path $PackRoot 'TOOLS\free_game_tools.py'
if ($python -and (Test-Path -LiteralPath $creativeScript -PathType Leaf)) {
  $prevCreative = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $creativeJson = @(& $python $creativeScript '--json' 2>$null) -join "`n" } finally { $ErrorActionPreference = $prevCreative }
  try { $creativeRows = $creativeJson | ConvertFrom-Json } catch { $creativeRows = @() }
  $creativeMissing = @($creativeRows | Where-Object { $_.core -and -not $_.installed } | ForEach-Object { $_.id })
  if ($creativeMissing.Count) {
    Add ('Creative tools not installed (offer one when a task needs it, then: python ' + (Short $creativeScript) + ' --install <id>)') $creativeMissing
  }
}

$header = "## Machine map (generated " + (Get-Date -Format 'yyyy-MM-dd') + " by the bundle installer; your own folders go in " + (Short (Join-Path $ProfileRoot 'PROFILE.md')) + ")`n"
$text = $header + ($lines -join "`n") + "`n"
# This text rides on every request, and the env-var section grows with whatever
# host launched the installer. Over budget, tool roots keep their names only;
# the value is one env read away, so nothing becomes unfindable.
# 3050 leaves room for the dev-CLI line; past the profile cap the map is
# deferred to an on-demand read anyway (Get-UabsProfileText).
$budget = 3050
$rootsAt = -1
for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i].StartsWith('- Tool roots: ')) { $rootsAt = $i; break } }
if ($text.Length -gt $budget -and $rootsAt -ge 0 -and $roots.Count) {
  $rootNames = @($roots | ForEach-Object { ($_ -split '=', 2)[0] } | Sort-Object -Unique)
  $lines[$rootsAt] = '- Tool roots (env vars; read the value): ' + ($rootNames -join '; ')
  $text = $header + ($lines -join "`n") + "`n"
}
# Still over (a long bundle path is repeated on several lines): name it once.
$packShort = Short $PackRoot
if ($text.Length -gt $budget -and $packShort.Length -gt 10) {
  for ($i = 0; $i -lt $lines.Count; $i++) {
    # Keep the '- This bundle: <path>' prefix: companions parse it (contract).
    if ($lines[$i].StartsWith('- This bundle: ')) { continue }  # <bundle> elsewhere = this line's path
    else { $lines[$i] = $lines[$i].Replace($packShort + '\', '<bundle>\') }
  }
  $text = $header + ($lines -join "`n") + "`n"
}
# Still over: app labels drop their versions and the two app lines take short
# headers. Names and by-path paths stay exact; versions are one probe away.
if ($text.Length -gt $budget -and ($byName.Count -or $byPath.Count)) {
  for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i].StartsWith('- Apps on PATH')) {
      $lines[$i] = '- Apps on PATH (user PATH; curated shells: app_paths' + $bashNote + '): ' + (($byName | ForEach-Object { ($_ -split ' ', 2)[0] }) -join ';')
    }
    if ($lines[$i].StartsWith('- Apps not on PATH')) {
      $lines[$i] = '- Apps not on PATH: ' + (($byPath | ForEach-Object { $pair = $_ -split ' = ', 2; (($pair[0] -split ' ', 2)[0] + ' = ' + $pair[1]) }) -join '; ')
    }
  }
  $text = $header + ($lines -join "`n") + "`n"
}
# Still over: the root names themselves are the growth. Keep as many as fit and
# count the rest; every one is still listed by `Get-ChildItem Env:`.
if ($text.Length -gt $budget -and $rootsAt -ge 0 -and $roots.Count) {
  $rootNames = @($roots | ForEach-Object { ($_ -split '=', 2)[0] } | Sort-Object -Unique)
  for ($keep = $rootNames.Count - 1; $keep -ge 0 -and $text.Length -gt $budget; $keep--) {
    $shown = @($rootNames | Select-Object -First $keep)
    $lines[$rootsAt] = '- Tool roots (env vars; read the value): ' + (@($shown + ('+' + ($rootNames.Count - $keep) + ' more in Env:')) -join '; ')
    $text = $header + ($lines -join "`n") + "`n"
  }
}
if ($Print) { Write-Output $text; return }
New-Item -ItemType Directory -Force -Path $ProfileRoot | Out-Null
if ($games.Count) {
  [IO.File]::WriteAllText((Join-Path $ProfileRoot 'GAMES.md'), ("# Installed Steam games (generated; not sent with every request)`n`n" + ($games -join "`n")), (New-Object System.Text.UTF8Encoding $false))
}
$out = Join-Path $ProfileRoot 'MACHINE-MAP.md'
$old = if (Test-Path -LiteralPath $out -PathType Leaf) { [IO.File]::ReadAllText($out) } else { '' }
# The date line alone changing is not a change worth a rewrite (or a new
# instruction-file backup on every install).
$strip = { param($s) ($s -split "`n" | Select-Object -Skip 1) -join "`n" }
if ((& $strip $old) -ceq (& $strip $text)) { Write-Host ('  OK  machine map unchanged: ' + $out) -ForegroundColor Green; return }
[IO.File]::WriteAllText($out, $text, (New-Object System.Text.UTF8Encoding $false))
Write-Host ('  OK  machine map written (' + $lines.Count + ' lines): ' + $out) -ForegroundColor Green
