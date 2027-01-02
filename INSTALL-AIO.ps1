<#
.SYNOPSIS
  Ultimate AI Starter Bundle - All-In-One installer for skills, plugins, MCP tools, and houseCARL (MO2/Vortex).

.DESCRIPTION
  New users: run this once from the pack root.
  - Installs provider skills (Claude/Codex/Grok/Kimi/Hermes)
  - Installs bundled offline tools OR fetches GitHub latest
  - Disables Grok's inheritance of Claude Code hooks (measured 60s/turn) and
    of the Claude MCP import; wires Grok MCP natively, budgeting six configured
    servers when a plugin-provided server may also run
  - NEVER wraps Grok inference through Headroom for subscription/OIDC logins
    (that caused model "unknown" / 401). Opt-in wrap only with XAI_API_KEY.
  - Installs the full catalog by default. Use -CoreOnly for the smaller core.
  - Runs houseCARL MO2/Vortex setup
  - Wires the SOUL + AIO preamble into every selected provider's
    instruction file (Claude CLAUDE.md, Codex/Kimi/Grok AGENTS.md, Hermes
    SOUL.md) - idempotent, backup first, -SkipPreamble to opt out
  - Writes discovery state

.PARAMETER Providers
  Which AI apps to configure. Default: installed apps only. Use -Providers
  Claude,Codex or -AllProviders to explicitly install missing provider CLIs.

.PARAMETER Mode
  BundledFirst | OnlineLatest | BundledOnly

.PARAMETER Components
  Base components to install. V8 adds the full optional catalog unless
  -CoreOnly is passed. codebase-memory is OPT-IN ONLY since 8.56.15 (quality
  over tokens: arXiv:2603.27277 measured -9 points of answer quality for
  graph-only exploration, and dynamic/stale wiring is invisible to it);
  -Components codebase-memory installs it explicitly. Accepts arrays or
  comma-separated names through -File.

.PARAMETER WorkspaceRoot
  Optional workspace to receive _PROJECT-TEMPLATE (STATE with map, PLAN, ownership, vision)

.PARAMETER SkipRuntimes
  Do not try winget for .NET/Python/Node

.PARAMETER SkipHouseCarlSetup
  Do not run Setup-HouseCarl.ps1 at the end

.PARAMETER SkipMcpWire
  Do not edit Grok config.toml

.PARAMETER SkipGrokMcp
  Do not wire MCP servers into Grok. Wiring is on by default. Keep Grok at six
  configured servers when an enabled plugin contributes another server: seven
  running is fine; eight wedges startup.
  See GROK-MCP-TROUBLESHOOTING.md.

.PARAMETER SkipNativePlugins
  Do not install the two bundled skills-plugins (superpowers, ponytail) as
  NATIVE plugins per provider. Native install is on by default for every
  provider with a real plugin mechanism - Grok, Hermes, Codex, Kimi, and
  Claude through its own plugin CLI; fallback everywhere is the copied
  skills.
  -SkipNativePlugins keeps the plain copied-skills behavior and skips the
  plugin-owned skill dedupe.

.PARAMETER WithSuperpowersPlugin
  Load Superpowers in Claude and Grok through its plugin. By default both get
  its 15 skills as plain copies, like Codex, Hermes and Antigravity; the plugin
  holds the same skills and would list them a second time.

.EXAMPLE
  .\INSTALL-AIO.ps1
  .\INSTALL-AIO.ps1 -Providers Grok,Claude -Mode OnlineLatest
  .\INSTALL-AIO.ps1 -WorkspaceRoot "D:\Modding\AI-Workspace"
#>
[CmdletBinding()]
param(
  # Empty = auto-detect. Through v8.0.4 this defaulted to all five, and the
  # provider bootstrap then DOWNLOADED the ones that were missing: a machine
  # with only Claude finished the install carrying four vendor CLIs nobody
  # asked for. Now a plain run wires the providers you already have.
  # -AllProviders restores the install-everything behavior for a fresh box.
  # Accepts 'Grok,Claude' as one token because START-HERE.bat forwards through
  # powershell -File, which does not split arrays.
  [string[]]$Providers = @(),
  [switch]$AllProviders,
  [ValidateSet('BundledFirst','OnlineLatest','BundledOnly')]
  [string]$Mode = 'OnlineLatest',
  [string[]]$Components = @('housecarl','headroom','superpowers','ponytail','codeburn','impeccable','playwright-cli','github-mcp-server','rtk','last30days','universal-modder','uabs-toolbox'),
  [string]$WorkspaceRoot = '',
  # The directory Skyrim Forge is installed INTO, not the folder that
  # contains it: -ForgeRoot 'D:\Modding\Skyrim Tools\Skyrim-Forge' keeps Forge
  # next to xEdit and friends. Defaults to
  # %LOCALAPPDATA%\Skyrim-Tools\Skyrim-Forge, which needs no admin rights and
  # assumes no drive letter. An existing install or a set
  # SKYRIM_FORGE_ROOT is honoured without this. Never version-stamped.
  [string]$ForgeRoot = '',
  [switch]$SkipRuntimes,
  [switch]$SkipBuildTools,
  [switch]$NoToolUpdates,
  # Nobody at the PC (agent-run or scheduled install): updates whose installer needs administrator
  # approval are deferred and logged instead of raising a UAC prompt. Claude Code child processes
  # (CLAUDECODE=1) are unattended by default; UABS_UNATTENDED=0 forces an attended run.
  [switch]$Unattended,
  [switch]$SkipHouseCarlSetup,
  [switch]$SkipMcpWire,
  [switch]$SkillsOnly,
  [switch]$ToolsOnly,
  # Grok MCP is wired by default again as of v7.4.2 (v7.4.1 disabled it on a
  # false premise - see CHANGELOG.md 7.4.2). grok-cli 1.0.4
  # wedges at eight RUNNING MCP servers; reserve one slot for a plugin-provided
  # server and keep six configured.
  [switch]$SkipGrokMcp,
  # Max MCP servers to leave configured in ~/.grok/config.toml. grok-cli 1.0.4
  # wedges at EIGHT running; an enabled Claude plugin with a .mcp.json quietly
  # supplies one, so 6 configured is the safe default. Raise to 7 only if no
  # enabled plugin contributes a server.
  [int]$GrokMcpBudget = 6,
  # Compatibility alias. V8 installs extras by default; -CoreOnly opts out.
  #   code-review-skill
  #   playwright-mcp     firecrawl-mcp    perplexity-mcp
  [switch]$WithExtras,
  [switch]$CoreOnly,
  # claude-mem is opt-in as of v8.1.0. It is the only component that is not
  # one-click: it pulls in the Bun runtime, runs a background worker daemon,
  # and needs a Claude Code restart before its tools appear. Good software,
  # but three surprises for someone who double-clicked one .bat.
  [switch]$WithClaudeMem,
  # obsidian-skills is opt-in: it clones upstream HEAD (unpinned) and adds
  # the skills this pack does not vendor (knap, obsidian-headless). The five
  # vendored Obsidian skills ship either way.
  [switch]$WithObsidianSkills,
  # Compatibility alias: rtk is now a default component. The bundle's narrow
  # hook handles only exact status and standalone human-facing tests; the broad
  # upstream hook remains disabled.
  [switch]$WithRtk,
  # Register an optional-key MCP server even when its keyless surface is a
  # fraction of what it charges in schema. Off by default: see
  # keyless_skip_reason in CATALOG.json for the measured numbers.
  [switch]$RegisterKeylessExtras,
  # SOUL + AIO preamble wiring (v7.5.0). On by default: appends the marked
  # preamble block (SOUL.md + 0-NATIVE-REASONING/AIO-INSTRUCTION.md) to every selected
  # provider's instruction file and copies the same SOUL.md into Hermes'
  # home. -SkipPreamble opts out; -ForcePreamble rewrites an identical block.
  [switch]$SkipPreamble,
  [switch]$ForcePreamble,
  # Portable starter settings (v7.7.3; $HOME abort fixed in v7.7.4). On by default: merge/copy
  # 1-TAILORED-PROVIDER-TREES\<Provider>\COPY-TO-PROVIDER-HOME settings
  # into each provider home. Never overwrites CLAUDE.md / AGENTS.md /
  # SOUL.md (unrestraint + preamble live there) and never copies MCP
  # command lines from a live dump. -SkipStarterSettings opts out.
  [switch]$SkipStarterSettings,
  # Hermes config.yaml wiring. Kept as an alias for skipping only Hermes
  # in the starter-settings pass. -SkipHermesConfig opts out.
  [switch]$SkipHermesConfig,
  # Claude subagent tiers (BUNDLED-TOOLS\claude-agents): Explore on Haiku for
  # recon (overrides the built-in, which runs on Opus), researcher on Sonnet for
  # small research, implementer on Opus for hard work. The bundle owns these
  # three names: a same-named file without the bundle stamp is backed up once
  # and replaced. -SkipClaudeAgents opts out and removes the bundle's copies.
  [switch]$SkipClaudeAgents,
  # Helper agents for Codex, Grok and Antigravity (BUNDLED-TOOLS\provider-agents):
  # the roles those apps' own built-in agents lack, in each app's documented
  # format. A same-named file of yours is kept. -SkipProviderAgents opts out
  # and removes the bundle's copies.
  [switch]$SkipProviderAgents,
  # Native plugins for the two bundled skills-plugins (superpowers, ponytail):
  # Kimi loads both, Claude loads ponytail. Superpowers' skills reach every
  # other app as copies. -SkipNativePlugins leaves all plugins alone.
  [switch]$SkipNativePlugins,
  # Superpowers through its plugin in Claude and Grok, instead of copies only.
  [switch]$WithSuperpowersPlugin,
  # Codex uses canonical skills in ~/.agents/skills by default with bundled
  # Codex plugins disabled. Pass this to opt in to Codex's upstream native
  # plugins via `codex plugin marketplace add`.
  [switch]$WithCodexNativePlugins,
  # Fresh-machine default: install missing provider CLIs from each vendor's official Windows installer.
  [switch]$SkipProviderBootstrap,
  # Default install proves each always-on MCP with initialize + tools/list.
  [switch]$SkipMcpHandshake,
  # How much of houseCARL the Hermes 'skyrim' profile registers. Empty = leave
  # it to Migrate-HermesProfiles.ps1's own default (Lean) AND do not override a
  # filter the user set by hand -- passing the switch through on every install
  # would replace their `hermes mcp configure housecarl` choice every time.
  # Full is every tool, Lean leaves out a few authoring tools with very large
  # schemas, ReadOnly keeps only tools that change nothing. The sets and their
  # measured sizes live in BUNDLED-TOOLS\CATALOG.json.
  [ValidateSet('', 'Full', 'Lean', 'ReadOnly')]
  [string]$SkyrimToolset = '',
  # Self-maintenance: after a successful install, remove only what this pack
  # created and no longer needs -- backups past the retention window, logs past
  # the last five, retired skills whose ledger digest still matches, retired
  # marketplace entries. Anything with an owner stamp, a modified digest or a
  # name outside the pack's own records is reported and left alone. -SkipCleanup
  # keeps everything (diagnosing a bad install); TOOLS\Clean-StaleState.ps1 on
  # its own is always a preview.
  [switch]$SkipCleanup,
  # START-HERE checks GitHub for a newer bundle release first: a clean git
  # clone fast-forwards, a release copy installs the new release through
  # INSTALL-REMOTE.ps1. Offline/failed checks fall back to this copy.
  # -SkipSelfUpdate (or UABS_NO_SELF_UPDATE=1) installs this copy as-is.
  [switch]$SkipSelfUpdate,
  # Opt-in skills from BUNDLED-TOOLS\optional-skills, e.g. -OptionalSkills
  # melty-mashups. Never installed by default; refreshed once present.
  [string[]]$OptionalSkills = @(),
  # Content packs from BUNDLED-TOOLS\PACKS.json (today: skyrim). A pack
  # installs when this machine shows evidence for it (game install, mod
  # manager, tool env vars). -Packs turns one on, -ExcludePacks turns it off;
  # both are remembered for later runs. A disabled pack costs no skill index
  # entries, no instruction text and no tool downloads.
  [string[]]$Packs = @(),
  [string[]]$ExcludePacks = @(),
  # Personal profile folder (PROFILE.md + MACHINE-MAP.md). Default
  # %USERPROFILE%\.uabs\profile; its compact text is added to every provider's
  # instruction file. -ProfileTemplate <name> seeds PROFILE.md from
  # BUNDLED-TOOLS\optional-profiles when the user has none yet.
  [string]$ProfileRoot = '',
  [string]$ProfileTemplate = '',
  [switch]$SkipProfile,
  # Installed apps (Blender, the Unity CLI, ...) and owner forges answer by
  # name: TOOLS\app_paths.py appends a found app's folder to the user PATH,
  # moves a Hermes profile wrapper off a real program's name and writes the
  # forge launchers. -SkipAppPaths leaves PATH alone; -PrunePath also drops
  # user PATH folders that no longer exist. The previous PATH is saved first.
  [switch]$SkipAppPaths,
  [switch]$PrunePath,
  # Blender, FFmpeg, ImageMagick and Godot are reported when missing, never
  # installed by default. -CreativeTools installs the missing ones from their
  # publishers' winget packages (TOOLS\free_game_tools.py --install core).
  [switch]$CreativeTools,
  # A reinstall skips a companion step (Reverse THIS!, the compiler suite,
  # Skyrim Forge, houseCARL) whose script, arguments, inputs and installed
  # outputs are unchanged since its last successful run, for up to seven days,
  # and only after an install that ended with a passing doctor. -Full (or
  # UABS_FULL_INSTALL=1) reruns every step; the record is step-memo.json in
  # the bundle state folder.
  [switch]$Full
)

# Match -Providers: powershell -File forwards comma-separated names as one string.
$Components = @($Components | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ } | Select-Object -Unique)
# A tools-only repair of named components (TOOLS\Ensure-Tools.ps1 -Components X)
# installs exactly those; the default extras belong to a full install.
$namedRepair = $ToolsOnly -and $PSBoundParameters.ContainsKey('Components') -and @($Components).Count
if (-not $CoreOnly -and -not $namedRepair) {
  $Components = @($Components) + @(
    'code-review-skill',
    'playwright-mcp', 'firecrawl-mcp', 'perplexity-mcp'
  ) | Select-Object -Unique
}
if ($WithClaudeMem) { $Components = @($Components) + @('claude-mem') | Select-Object -Unique }
if ($WithObsidianSkills) { $Components = @($Components) + @('obsidian-skills') | Select-Object -Unique }
$OptionalSkills = @($OptionalSkills | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ } | Select-Object -Unique)
# The codebase-memory skill only helps where its MCP is installed: it rides with the component.
if (@($Components) -contains 'codebase-memory') { $OptionalSkills = @(@($OptionalSkills) + 'codebase-memory' | Select-Object -Unique) }
foreach ($opt in $OptionalSkills) {
  if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot ('BUNDLED-TOOLS\optional-skills\' + $opt + '\SKILL.md')) -PathType Leaf)) {
    throw ("Unknown optional skill '$opt'. Available: " + ((Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'BUNDLED-TOOLS\optional-skills') -Directory -ErrorAction SilentlyContinue).Name -join ', '))
  }
}
if ($WithRtk) { $Components = @($Components) + @('rtk') | Select-Object -Unique }
$Packs = @($Packs | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ } | Select-Object -Unique)
$ExcludePacks = @($ExcludePacks | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ } | Select-Object -Unique)
foreach ($both in @($Packs | Where-Object { $ExcludePacks -contains $_ })) { throw "Pack '$both' is in both -Packs and -ExcludePacks." }
if ($Unattended) { $env:UABS_UNATTENDED = '1' }

$ErrorActionPreference = 'Stop'
# A Hermes (or other agent) session exports its venv on PYTHONPATH for
# everything it launches; inheriting it shadows pinned tool envs (measured:
# the toolbox handshake imported the Hermes venv's mcp 2.3.0 over its pinned
# 1.30.0 and died on a renamed exception). Installer subprocesses must run
# on their own envs, like the HERMES_HOME profile walk: scrub both, process-
# wide, before anything launches python.
$env:PYTHONPATH = $null
$env:PYTHONHOME = $null
# An MSYS/git-bash parent shell exports MSYS2_ARG_CONV_EXCL=* (and friends);
# native git then mangles file:///C:/ clone URLs (the Hermes plugin bridge
# install dies with "does not appear to be a git repository"). Scrubbed
# process-wide for the same reason as PYTHONPATH above.
foreach ($msysVar in @('MSYS2_ARG_CONV_EXCL', 'MSYS_NO_PATHCONV', 'MSYS2_PATH_TYPE')) {
  Remove-Item ('Env:' + $msysVar) -ErrorAction SilentlyContinue
}
# Optional components that failed without invalidating the install. Reported in
# the receipt and once at the end, so "complete" never hides a broken step.
$script:Degraded = @()
$PackRoot = $PSScriptRoot

# Durable installer diagnostics. A double-clicked .bat used to vanish on the
# first terminating error, leaving only a one-frame red message. Keep one
# timestamped transcript plus stable LAST/FAILED files under LOCALAPPDATA so a
# rerun is self-diagnosing even when the console is gone.
$installLogBase = $env:LOCALAPPDATA
if (-not $installLogBase) { $installLogBase = $env:TEMP }
if (-not $installLogBase) { $installLogBase = $PackRoot }
$installLogRoot = Join-Path $installLogBase 'Ultimate-AI-Starter-Bundle\logs'
New-Item -ItemType Directory -Force -Path $installLogRoot | Out-Null
$installLogPath = Join-Path $installLogRoot ('install-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
$installLastPath = Join-Path $installLogRoot 'INSTALL-LAST.log'
$installFailedPath = Join-Path $installLogRoot 'INSTALL-FAILED.txt'
# Every tool's own output (npm, uv, plugin CLIs, child scripts) goes here; the
# console and transcript keep one line per step.
$script:UabsDetailsLog = $installLogPath -replace '\.log$', '-details.log'
$script:UabsTranscriptStarted = $false
try {
  Start-Transcript -LiteralPath $installLogPath -Force | Out-Null
  $script:UabsTranscriptStarted = $true
} catch {
  # Logging must never become the reason installation fails.
}
# Claude, Hermes and npm print UTF-8; decode it as UTF-8 so a check mark is not
# shown as three junk characters in the window and the log.
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

trap {
  $failure = $_
  # A failed install leaves nothing it may vouch for: the next run is a full one.
  try { if (Get-Command Clear-UabsStepMemo -ErrorAction SilentlyContinue) { Clear-UabsStepMemo } } catch { }
  Write-Host ''
  Write-Host '=====================================================' -ForegroundColor Red
  Write-Host ' INSTALL FAILED' -ForegroundColor Red
  Write-Host (' ' + $failure.Exception.Message) -ForegroundColor Red
  Write-Host (' Diagnostics: ' + $installFailedPath) -ForegroundColor Yellow
  Write-Host (' Transcript:  ' + $installLogPath) -ForegroundColor Yellow
  Write-Host (' Tool output: ' + $script:UabsDetailsLog) -ForegroundColor Yellow
  Write-Host ' Running START-HERE.bat again is safe.' -ForegroundColor Yellow
  Write-Host '=====================================================' -ForegroundColor Red
  # The details log is the file people open. A child Python failure used to
  # land only in the transcript, so this file looked like nothing went wrong.
  try {
    if ($script:UabsDetailsLog) {
      $failText = "==== INSTALL FAILED (" + (Get-Date -Format 'HH:mm:ss') + ")`r`n" + [string]$failure.Exception.Message + "`r`n" + [string]$failure.ScriptStackTrace + "`r`n"
      [IO.File]::AppendAllText($script:UabsDetailsLog, $failText, (New-Object System.Text.UTF8Encoding($false)))
    }
  } catch {}
  $summary = @(
    'Ultimate AI Starter Bundle installation failed.'
    ('UTC: ' + [DateTime]::UtcNow.ToString('o'))
    ('Pack: ' + $PackRoot)
    ('Error: ' + $failure.Exception.Message)
    ('Category: ' + $failure.CategoryInfo)
    ('Target: ' + $failure.TargetObject)
    ('ScriptStackTrace: ' + $failure.ScriptStackTrace)
    ('Transcript: ' + $installLogPath)
    ('Tool output: ' + $script:UabsDetailsLog)
  ) -join [Environment]::NewLine
  try {
    $enc = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($installFailedPath, $summary, $enc)
  } catch {}
  if ($script:UabsTranscriptStarted) {
    try { Stop-Transcript | Out-Null } catch {}
    $script:UabsTranscriptStarted = $false
  }
  try { Copy-Item -LiteralPath $installLogPath -Destination $installLastPath -Force } catch {}
  exit 1
}

if (-not (Test-Path (Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json'))) {
  throw "Run INSTALL-AIO.ps1 from the pack root (folder containing BUNDLED-TOOLS)."
}
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
Sync-UabsProcessPathFromRegistry
. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
$script:UabsPackRoot = $PackRoot
# Create the bundle state folder in real AppData first: run from a packaged app's shell,
# a new top-level AppData folder would otherwise land in that app's MSIX redirect.
[void](Get-UabsStateRoot)

# ---------- Quiet console, complete details log ----------
function Add-UabsDetails {
  <# Append a step's full output to the details log beside the transcript. #>
  param([string]$Title, [string[]]$Lines)
  if (-not $script:UabsDetailsLog) { return }
  $text = '==== ' + $Title + ' (' + (Get-Date -Format 'HH:mm:ss') + ")`r`n" + ((@($Lines) | ForEach-Object { [string]$_ }) -join "`r`n") + "`r`n"
  try { [IO.File]::AppendAllText($script:UabsDetailsLog, $text, (New-Object System.Text.UTF8Encoding($false))) } catch { }
}

# ---------- Step timing: where an install spends its time ----------
# Each announced step is timed until the next one starts; the ranked list goes
# to the details log, so a slow install names its slow step instead of a guess.
$script:UabsStepTimes = New-Object System.Collections.Generic.List[object]
$script:UabsCallTimes = New-Object System.Collections.Generic.List[object]
$script:UabsPartTimes = New-Object System.Collections.Generic.List[object]
$script:UabsStepName = $null
$script:UabsStepClock = [Diagnostics.Stopwatch]::StartNew()
$script:UabsInstallClock = [Diagnostics.Stopwatch]::StartNew()
function Close-UabsStepTimer {
  if ($script:UabsStepName) {
    $script:UabsStepTimes.Add([pscustomobject]@{ step = $script:UabsStepName; seconds = [math]::Round($script:UabsStepClock.Elapsed.TotalSeconds, 1) })
  }
  $script:UabsStepName = $null
}
function Write-UabsStep([string]$m) {
  Close-UabsStepTimer
  $script:UabsStepName = $m
  $script:UabsStepClock.Restart()
  Restore-UabsConsoleTitle
  Write-Host ("==> " + $m) -ForegroundColor Cyan
}
function Enter-UabsTimedStep([string]$m) {
  # A timing boundary without a console line: a section that prints its own
  # header, or one inside a visible step, still gets its own row in the table.
  Close-UabsStepTimer
  $script:UabsStepName = $m
  $script:UabsStepClock.Restart()
}
function Write-UabsStepTiming {
  Close-UabsStepTimer
  $total = [math]::Round($script:UabsInstallClock.Elapsed.TotalSeconds, 1)
  $ranked = @($script:UabsStepTimes | Sort-Object seconds -Descending)
  $lines = @('total ' + $total + ' s over ' + $ranked.Count + ' steps') + @($ranked | ForEach-Object { ('{0,8:N1} s  {1}' -f $_.seconds, $_.step) })
  # The external commands behind those steps, so a slow step names its cause.
  $calls = @($script:UabsCallTimes | Where-Object { $_.seconds -ge 1 } | Sort-Object seconds -Descending | Select-Object -First 40)
  if ($calls.Count) {
    $callTotal = [math]::Round((@($script:UabsCallTimes | Measure-Object seconds -Sum).Sum), 1)
    $lines += @('', ('external commands: ' + $script:UabsCallTimes.Count + ' calls, ' + $callTotal + ' s; slowest:'))
    $lines += @($calls | ForEach-Object { ('{0,8:N1} s  {1}   [{2}]' -f $_.seconds, $_.command, $_.step) })
  }
  # Each step's time not covered by a recorded command or part, so a slow step
  # with no named cause shows up instead of hiding behind its total.
  $parts = @($script:UabsPartTimes | Sort-Object seconds -Descending)
  if ($parts.Count) {
    $lines += @('', 'in-process parts (1 s or more):')
    $lines += @($parts | ForEach-Object { ('{0,8:N1} s  {1}   [{2}]' -f $_.seconds, $_.part, $_.step) })
  }
  $gaps = @()
  foreach ($s in $ranked) {
    # A part's own time excludes the timed commands inside it (Start-UabsPartClock).
    $byCalls = [double](@($script:UabsCallTimes | Where-Object { $_.step -eq $s.step } | Measure-Object seconds -Sum).Sum)
    $byParts = [double](@($script:UabsPartTimes | Where-Object { $_.step -eq $s.step } | Measure-Object own -Sum).Sum)
    $gap = [math]::Round($s.seconds - $byCalls - $byParts, 1)
    if ($gap -ge 5) { $gaps += ('{0,8:N1} s  {1}' -f $gap, $s.step) }
  }
  if ($gaps.Count) { $lines += @('', 'not covered by a timed command or part (5 s or more):') + $gaps }
  $memoSkips = @()
  # .ToArray(): @() over a generic List throws "Argument types do not match" in Windows PowerShell 5.1.
  if ($script:UabsStepMemo -and $script:UabsStepMemo.Skipped) { $memoSkips = $script:UabsStepMemo.Skipped.ToArray() }
  if ($memoSkips.Count) {
    $lines += @('', ('memoized steps skipped (unchanged; -Full reruns them): ' + $memoSkips.Count))
    $lines += @($memoSkips | ForEach-Object { ('{0,8:N1} s  {1}   unchanged since {2}' -f $_.seconds, $_.name, $_.since) })
  }
  Add-UabsDetails -Title 'Step timing (slowest first)' -Lines $lines
  if ($ranked.Count) {
    Write-UabsInfo ('Install took ' + [math]::Round($total / 60, 1) + ' min; slowest step: ' + $ranked[0].step + ' (' + $ranked[0].seconds + ' s). Full list in the tool output log.')
  }
}

function Start-UabsPartClock {
  <# Start timing an in-process section: $c = Start-UabsPartClock; ...; Measure-UabsPart 'name' $c #>
  return [pscustomobject]@{ Clock = [Diagnostics.Stopwatch]::StartNew(); Calls = $script:UabsCallTimes.Count }
}

function Measure-UabsPart {
  <# Record an in-process section of the current step that took 1 s or more.
     'own' is its time minus the timed external commands that ran inside it,
     so the step's unexplained remainder counts nothing twice. #>
  param([string]$Name, $Clock)
  if ($null -eq $Clock) { return }
  try {
    $seconds = [math]::Round($Clock.Clock.Elapsed.TotalSeconds, 1)
    if ($seconds -lt 1) { return }
    $inner = 0.0
    for ($i = [int]$Clock.Calls; $i -lt $script:UabsCallTimes.Count; $i++) { $inner += [double]$script:UabsCallTimes[$i].seconds }
    $own = [math]::Round([math]::Max([double]0, [double]($seconds - $inner)), 1)
    $script:UabsPartTimes.Add([pscustomobject]@{ seconds = $seconds; own = $own; part = $Name; step = [string]$script:UabsStepName })
  } catch { }
}

# ---------- Memoized companion steps ----------
# Each converged step names what it depends on; Get-UabsStepMemoKey (UABS-Common)
# hashes that with the step's script, this bundle's common library and a live
# probe of the step's outputs. The probes read sizes, write times and small
# receipts only, so a skipped step costs well under a second.
function Get-UabsCatalogEntryText([string]$Id) {
  $entry = @($catalog.components | Where-Object { $_.id -eq $Id }) | Select-Object -First 1
  if (-not $entry) { return '' }
  return ($entry | ConvertTo-Json -Depth 8 -Compress)
}

function Get-UabsOfflineAssetProbe([string]$Id) {
  # A Full-Offline archive the step could install from is an input too.
  $entry = @($catalog.components | Where-Object { $_.id -eq $Id }) | Select-Object -First 1
  $names = @()
  foreach ($pattern in @($entry.offline_asset, $entry.asset_template)) {
    if ($pattern) { $names += ([string]$pattern).Replace('{version}', '*') }
  }
  $files = @()
  foreach ($n in $names) { $files += @(Get-ChildItem -Path (Join-Path $offline $n) -File -ErrorAction SilentlyContinue | ForEach-Object FullName) }
  return (Get-UabsMemoProbe -Files @($files | Sort-Object -Unique) -Values @('offline-patterns:' + ($names -join ',')))
}

function Get-UabsUserEnvValues([string[]]$Names) {
  return @($Names | ForEach-Object { $_ + '=' + [Environment]::GetEnvironmentVariable($_, 'User') })
}

function Get-UabsStepMemoProbeText {
  <# The live-output probe of one memoized step. #>
  param([string]$Name)
  $stateRoot = Get-UabsStateRoot
  switch ($Name) {
    'build-tools' {
      $receiptPath = Join-Path $stateRoot 'build-tools.json'
      $tools = @(); $dirs = @()
      try {
        $receipt = [IO.File]::ReadAllText($receiptPath) | ConvertFrom-Json
        foreach ($k in @('go','gcc','rust','cargo','cmake','xmake','ninja','dotnet')) { if ($receipt.$k) { $tools += [string]$receipt.$k } }
        $vsRoot = [string]$receipt.visual_studio
      } catch { $vsRoot = '' }
      $userPath = @(([string][Environment]::GetEnvironmentVariable('PATH', 'User')) -split ';' | Where-Object { $_ })
      foreach ($t in $tools) { $d = Split-Path -Parent $t; $dirs += ($d + '=' + [bool]($userPath -contains $d)) }
      $children = @((Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\Include'), (Join-Path $env:USERPROFILE '.rustup\toolchains'))
      foreach ($t in $tools) { if ((Split-Path -Leaf $t) -ieq 'dotnet.exe') { $children += (Join-Path (Split-Path -Parent $t) 'sdk') } }
      if ($vsRoot) { $children += (Join-Path $vsRoot 'VC\Tools\MSVC') }
      return (Get-UabsMemoProbe -Hashes @($receiptPath) -Files $tools -Children $children -Values $dirs)
    }
    'reverse-this' {
      $pointer = Join-Path $env:LOCALAPPDATA 'ReverseThis\kit.json'
      $hashes = @($pointer); $files = @(); $children = @(); $values = @()
      try {
        $kit = [IO.File]::ReadAllText($pointer) | ConvertFrom-Json
        $root = [string]$kit.kit_root
        $hashes += @((Join-Path $root 'VERSION'), [string]$kit.installed_json)
        $files += @((Join-Path $root 'Install-Modkit.ps1'), (Join-Path $root 'sandbox\last-run.json'))
        $children += @([string]$kit.bin)
        # The kit root one level deep, without .git: any later `git status` in
        # the kit repo (toolbelt, discovery) renames .git\index.lock and moved
        # the folder's mtime, so this memo never matched on the next run.
        $values += ('root:' + $root + '|' + ((@(Get-ChildItem -LiteralPath $root -Force -ErrorAction Stop | Where-Object { $_.Name -ne '.git' } |
          ForEach-Object { $_.Name + '|' + $_.LastWriteTimeUtc.Ticks }) | Sort-Object) -join ';'))
        $state = [IO.File]::ReadAllText([string]$kit.installed_json) | ConvertFrom-Json
        foreach ($row in @($state.tools.PSObject.Properties.Value)) {
          $dir = if ([IO.Path]::IsPathRooted([string]$row.dir)) { [string]$row.dir } else { Join-Path $root ([string]$row.dir) }
          $children += $dir
          foreach ($n in @($row.files.PSObject.Properties.Name)) { $files += (Join-Path $dir $n) }
        }
      } catch { $hashes += 'reverse-owner-unreadable' }
      return (Get-UabsMemoProbe -Hashes $hashes -Files $files -Children $children -Values $values)
    }
    'skyrim-forge' {
      $root = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT', 'User')
      $hashes = @(); $files = @(); $children = @((Join-Path $stateRoot 'forge-src'))
      if ($root) {
        $hashes += @((Join-Path $root 'VERSION.txt'), (Join-Path $root 'MANIFEST.json'), (Join-Path $root '.venv\pyvenv.cfg'))
        $files += @((Join-Path $root '.venv\Scripts\python.exe'))
        $children += @($root, (Join-Path $root '.venv\Lib\site-packages'))
      }
      # Forge's own skill ledgers, and the skill folders they name.
      $ledgerDir = Join-Path $env:LOCALAPPDATA 'Skyrim-Forge\managed-skills'
      foreach ($ledger in @(Get-ChildItem -LiteralPath $ledgerDir -Filter '*.json' -File -ErrorAction SilentlyContinue | Sort-Object Name)) {
        $hashes += $ledger.FullName
        try {
          $doc = [IO.File]::ReadAllText($ledger.FullName) | ConvertFrom-Json
          foreach ($s in @($doc.skills)) { if ($s.name -and $doc.skills_dir) { $children += (Join-Path ([string]$doc.skills_dir) ([string]$s.name)) } }
        } catch { }
      }
      return (Get-UabsMemoProbe -Values @('SKYRIM_FORGE_ROOT=' + $root) -Hashes $hashes -Files $files -Children $children)
    }
    'housecarl' {
      $envNames = @('HOUSECARL_ROOT','HOUSECARL_MCP','SKYRIM_MO2_INSTANCE','HouseCarl__Mo2InstanceDir','SKYRIM_SE_PATH')
      $hcRoot = [Environment]::GetEnvironmentVariable('HOUSECARL_ROOT', 'User')
      $hcMcp = [Environment]::GetEnvironmentVariable('HOUSECARL_MCP', 'User')
      $files = @($hcMcp); $children = @(); $trees = @($hcRoot)
      $setupState = Join-Path $env:LOCALAPPDATA 'houseCARL-data\uabs-setup-state.json'
      try {
        $st = [IO.File]::ReadAllText($setupState) | ConvertFrom-Json
        foreach ($n in @('plugins.txt','loadorder.txt')) { if ($st.skyrim_appdata) { $files += (Join-Path ([string]$st.skyrim_appdata) $n) } }
        if ($st.vortex_staging) { $children += [string]$st.vortex_staging }
        if ($st.mo2_instance_or_shim) { $children += [string]$st.mo2_instance_or_shim; $trees += (Join-Path ([string]$st.mo2_instance_or_shim) 'profiles') }
        $files += @([string]$st.mo2_instance_or_shim | Where-Object { $_ } | ForEach-Object { Join-Path $_ 'ModOrganizer.ini' })
        $mode = 'mode=' + [string]$st.mode
      } catch { $mode = 'setup-state-unreadable' }
      return (Get-UabsMemoProbe -Values (@($mode) + (Get-UabsUserEnvValues $envNames)) -Files $files -Children $children -Trees $trees)
    }
    'hermes-routing' {
      # set_hermes_routing.py plans from each profile's config.yaml alone and
      # writes only those files: their bytes are both its inputs and its
      # outputs. Hermes's own version decides how a write is saved.
      $hh = Get-UabsProviderHome -Provider 'Hermes' -Catalog $catalog
      $configs = Get-UabsHermesConfigFiles $hh
      $agent = Join-Path $hh 'hermes-agent'
      return (Get-UabsMemoProbe -Values @('profiles=' + (($configs | ForEach-Object { Split-Path -Leaf (Split-Path -Parent $_) }) -join ',')) `
        -Hashes (@($configs) + @((Join-Path $agent 'pyproject.toml'), (Join-Path $agent 'hermes_cli\config.py'))) `
        -Files @((Join-Path $hh 'bin\hermes.exe'), (Join-Path $agent '.hermes\bin\hermes.exe'), (Join-Path $agent 'venv\Scripts\hermes.exe')))
    }
    'skill-scope' {
      # skill_scope.py --fix: the policy, the installed skill names per home,
      # and the files it may write (Claude settings.json, the config.toml of
      # Codex, Grok and Kimi, each named Hermes profile's config.yaml) plus its
      # receipt. Kimi's plugin list decides which shared skill copies it needs.
      $claudeHome = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $env:USERPROFILE '.claude' }
      $codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
      $grokHome = if ($env:GROK_HOME) { $env:GROK_HOME } else { Join-Path $env:USERPROFILE '.grok' }
      $kimiHome = if ($env:KIMI_CODE_HOME) { $env:KIMI_CODE_HOME } else { Join-Path $env:USERPROFILE '.kimi-code' }
      $hh = Get-UabsProviderHome -Provider 'Hermes' -Catalog $catalog
      $profileConfigs = @(Get-UabsHermesConfigFiles $hh | Select-Object -Skip 1)
      $skillDirs = @((Join-Path $claudeHome 'skills'), (Join-Path $env:USERPROFILE '.agents\skills'), (Join-Path $codexHome 'skills'),
        (Join-Path $grokHome 'skills'), (Join-Path $kimiHome 'skills')) +
        @($profileConfigs | ForEach-Object { Join-Path (Split-Path -Parent $_) 'skills' })
      $forgeRoot = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT')
      $hashes = @((Join-Path $claudeHome 'settings.json'), (Join-Path $codexHome 'config.toml'), (Join-Path $stateRoot 'skill-scope.json'),
        (Join-Path $grokHome 'config.toml'), (Join-Path $kimiHome 'config.toml'), (Join-Path $kimiHome 'plugins\installed.json'),
        (Join-Path $PackRoot 'BUNDLED-TOOLS\SKILL-SCOPE.json'), (Join-Path $PackRoot 'BUNDLED-TOOLS\PACKS.json'),
        (Join-Path $hh 'hermes-agent\pyproject.toml')) + $profileConfigs
      if ($forgeRoot) { $hashes += (Join-Path $forgeRoot 'integrations\skyrim-pack\PACK.json') }
      return (Get-UabsMemoProbe -Values @(('SKYRIM_FORGE_ROOT=' + $forgeRoot), ('HERMES_HOME=' + $env:HERMES_HOME)) -Hashes $hashes -Children $skillDirs)
    }
  }
  return ''
}

function Get-UabsHermesConfigFiles([string]$HermesHome) {
  <# The root config.yaml, then every named profile's (dot folders are not profiles). #>
  if (-not $HermesHome) { return @() }
  $files = @(Join-Path $HermesHome 'config.yaml')
  $files += @(Get-ChildItem -LiteralPath (Join-Path $HermesHome 'profiles') -Directory -ErrorAction SilentlyContinue |
    Where-Object { -not $_.Name.StartsWith('.') } | Sort-Object Name |
    ForEach-Object { Join-Path $_.FullName 'config.yaml' } | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf })
  return $files
}

function Test-UabsUnattendedRun {
  <# Same rule as TOOLS\Install-BuildTools.ps1 Test-BuildUnattended. #>
  if ($env:UABS_UNATTENDED -eq '0') { return $false }
  return ($env:UABS_UNATTENDED -eq '1' -or $env:CLAUDECODE -eq '1')
}

function Get-UabsDeferredBuildUpdates {
  <# Updates the last compiler-suite run deferred (no admin approval). An attended
     install retries them instead of reusing that run's step memo. #>
  param([string]$ReceiptPath)
  try { return @(([IO.File]::ReadAllText($ReceiptPath) | ConvertFrom-Json).deferred_updates | Where-Object { $_ }) } catch { return @() }
}

function Get-UabsStepMemoState {
  <# Key + skip decision for one memoized step. Never throws: a probe that
     cannot be computed means "run the step". #>
  param([string]$Name, [string[]]$Files = @(), [string[]]$Strings = @())
  $clock = [Diagnostics.Stopwatch]::StartNew()
  $state = [pscustomobject]@{ Name = $Name; Files = $Files; Strings = $Strings; Key = $null; Entry = $null; Seconds = 0 }
  try {
    $probe = Get-UabsStepMemoProbeText -Name $Name
    $state.Key = Get-UabsStepMemoKey -Name $Name -Files $Files -Strings $Strings -Probe $probe
    $state.Entry = Test-UabsStepMemo -Name $Name -Key $state.Key
    if ($env:UABS_MEMO_DEBUG -eq '1') { try { $dbg = Join-Path (Get-UabsStateRoot) 'memo-debug'; New-Item -ItemType Directory -Force -Path $dbg | Out-Null; [IO.File]::WriteAllText((Join-Path $dbg ($Name + '-before.txt')), ($state.Key + "`n" + ($Strings -join "`n") + "`n" + $probe)) } catch { } }
  } catch { $state.Entry = $null }
  $state.Seconds = [math]::Round($clock.Elapsed.TotalSeconds, 1)
  return $state
}

function Write-UabsStepMemoSkip {
  <# One console line and one timing-table row for a skipped step. #>
  param([object]$State, [string]$Label)
  $since = ''
  try { $since = ([DateTimeOffset]::Parse([string]$State.Entry.at)).LocalDateTime.ToString('yyyy-MM-dd') } catch { $since = [string]$State.Entry.at }
  Write-UabsOk ("{0}: unchanged since {1} (skipped; -Full reruns it)" -f $Label, $since)
  Add-UabsDetails -Title ($Label + ' (memoized)') -Lines @(('unchanged since ' + [string]$State.Entry.at + '; key ' + $State.Key), 'Run the installer with -Full (or UABS_FULL_INSTALL=1) to rerun it.')
  if ($script:UabsStepMemo) { $script:UabsStepMemo.Skipped.Add([pscustomobject]@{ name = $Label; since = $since; seconds = $State.Seconds }) }
}

function Save-UabsStepMemoAfterRun {
  <# After a successful run: store the key over a FRESH probe of the outputs. #>
  param([object]$State)
  try {
    $probe = Get-UabsStepMemoProbeText -Name $State.Name
    $key = Get-UabsStepMemoKey -Name $State.Name -Files $State.Files -Strings $State.Strings -Probe $probe
    Set-UabsStepMemo -Name $State.Name -Key $key
    if ($env:UABS_MEMO_DEBUG -eq '1') { try { $dbg = Join-Path (Get-UabsStateRoot) 'memo-debug'; New-Item -ItemType Directory -Force -Path $dbg | Out-Null; [IO.File]::WriteAllText((Join-Path $dbg ($State.Name + '-after.txt')), ($key + "`n" + ($State.Strings -join "`n") + "`n" + $probe)) } catch { } }
  } catch { Remove-UabsStepMemoEntry -Name $State.Name }
}

function Show-UabsTail {
  param([string[]]$Lines, [int]$Count = 20)
  foreach ($line in @(@($Lines) | Select-Object -Last $Count)) { Write-Host ('     ' + $line) -ForegroundColor DarkGray }
}

function Invoke-UabsChildScript {
  <# Run a bundle script in its own powershell.exe. Its output goes to the details
     log; the console shows its tail only when it fails. Returns the exit code
     (the output stays in $script:UabsLastChildOutput for a caller that needs it). #>
  param([string]$Title, [string]$File, [string[]]$ArgList = @(), [switch]$NoTail)
  $psExe = (Get-Command powershell.exe -ErrorAction Stop).Source
  $prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $clock = [Diagnostics.Stopwatch]::StartNew()
  try { $lines = @(& $psExe -NoProfile -ExecutionPolicy Bypass -File $File @ArgList 2>&1 | ForEach-Object { [string]$_ }) }
  finally { $ErrorActionPreference = $prevEap }
  $code = $LASTEXITCODE
  Add-UabsCallTime -Exe $File -CmdArgs @('(' + $Title + ')') -Clock $clock
  Restore-UabsConsoleTitle
  Add-UabsDetails -Title $Title -Lines $lines
  if ($code -ne 0 -and -not $NoTail) { Show-UabsTail -Lines $lines }
  $script:UabsLastChildOutput = $lines
  return $code
}

if (-not $SkipSelfUpdate -and $Mode -ne 'BundledOnly' -and $env:UABS_NO_SELF_UPDATE -ne '1') {
  $handoff = Invoke-UabsBundleSelfUpdate -PackRoot $PackRoot -Bound $PSBoundParameters
  if ($null -ne $handoff) {
    if ($script:UabsTranscriptStarted) { try { Stop-Transcript | Out-Null } catch {} }
    exit $handoff
  }
}

# One install at a time. Two overlapping runs (a second double-click, or an
# agent's sync during the user's own run) interleaved the skill sync with the
# native-plugin dedupe: the second run found nothing left to dedupe, recorded
# no ownership and failed its doctor. Taken after the self-update handoff, so a
# handed-off installer never waits on this one. Windows releases the mutex
# when the process exits; a crashed holder surfaces as AbandonedMutexException.
$script:UabsInstallMutex = New-Object System.Threading.Mutex($false, 'Local\UltimateAIStarterBundle-Install')
$haveInstallLock = $false
try { $haveInstallLock = $script:UabsInstallMutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $haveInstallLock = $true }
if (-not $haveInstallLock) {
  Write-Host '  ..  Another bundle install is still running - waiting for it to finish...' -ForegroundColor Yellow
  try { $haveInstallLock = $script:UabsInstallMutex.WaitOne([TimeSpan]::FromMinutes(30)) } catch [System.Threading.AbandonedMutexException] { $haveInstallLock = $true }
  if (-not $haveInstallLock) { throw 'Another bundle install has been running for 30 minutes. Close its window, then run START-HERE.bat again.' }
}

# ---------- Converged-step memo ----------
# Read after the install lock, so two runs never race on it. A previous run
# that did not finish with a passing doctor clears it (see UABS-Common.ps1).
if ($env:UABS_FULL_INSTALL -eq '1') { $Full = [switch]$true }
# Set only by this run's own Hermes gateway check (Native plugins), never inherited.
Remove-Item -Path Env:UABS_HERMES_GATEWAY_LIVE -ErrorAction SilentlyContinue
try { [void](Initialize-UabsStepMemo -Full:$Full) } catch { $script:UabsStepMemo = $null; Clear-UabsStepMemo }

# ---------- Which providers this run touches ----------
# powershell -File collapses -Providers Grok,Claude into ONE string, so split
# before validating. ValidateSet cannot do that, which is why it is gone.
$script:UabsAllProviders = @('Claude','Codex','Grok','Kimi','Hermes','Antigravity','GrokBot')
$Providers = @($Providers | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
foreach ($requested in $Providers) {
  if ($script:UabsAllProviders -notcontains $requested) {
    throw ("Unknown provider '$requested'. Valid: " + ($script:UabsAllProviders -join ', '))
  }
}
$Providers = @($script:UabsAllProviders | Where-Object { $Providers -contains $_ })
$script:UabsProviderSource = 'explicit'
if ($AllProviders) {
  if ($Providers.Count) { throw 'Use -Providers or -AllProviders, not both.' }
  $Providers = $script:UabsAllProviders
  $script:UabsProviderSource = 'all (-AllProviders)'
} elseif (-not $Providers.Count) {
  $Providers = @(Get-UabsInstalledProviders -Candidates $script:UabsAllProviders)
  $script:UabsProviderSource = 'auto-detected'
  if (-not $Providers.Count) {
    if (-not $ToolsOnly) {
      throw 'No supported AI apps detected. Choose the apps you want: START-HERE.bat -Providers Claude,Codex (or -AllProviders for all seven). No provider or runtime has been installed.'
    }
    $script:UabsProviderSource = 'tools only - no providers detected'
  }
}
$script:UabsSkippedProviders = @($script:UabsAllProviders | Where-Object { $Providers -notcontains $_ })
Invoke-UabsLegacyStateMigration
$catalog = Get-UabsCatalog

# ---------- Content packs ----------
# Skyrim content used to install for everyone: 49 skills (~2.7k tokens of skill
# descriptions in every request), a 24 KB instruction section, Forge, houseCARL
# and Spooky. It now installs only when asked for (-Packs skyrim).
$packSel = Resolve-UabsPackSelection -PackRoot $PackRoot -Requested $Packs -Excluded $ExcludePacks
foreach ($packName in @($packSel.Reasons.Keys)) {
  $packMeta = $packSel.Catalog.packs.$packName
  if ($packSel.Enabled -contains $packName) {
    Write-UabsOk ("Pack '{0}' on: {1}" -f $packName, $packSel.Reasons[$packName])
    Add-UabsDetails -Title "pack $packName" -Lines @("turn off: " + $packMeta.disable)
  } else {
    Write-Host ("  ..  Pack '{0}' off: {1}  (turn on: {2})" -f $packName, $packSel.Reasons[$packName], $packMeta.enable) -ForegroundColor DarkGray
  }
}
if (-not $PSBoundParameters.ContainsKey('Components')) {
  $Components = @($Components | Where-Object { $packSel.DisabledComponents -notcontains $_ })
}
$skyrimPackOn = (-not $packSel.Catalog) -or ($packSel.Enabled -contains 'skyrim')
$offline = Join-Path $PackRoot 'BUNDLED-TOOLS\offline'
$cache = Join-Path $PackRoot 'BUNDLED-TOOLS\cache'
$plugins = Join-Path $PackRoot 'BUNDLED-TOOLS\plugins'
$log = [System.Collections.Generic.List[string]]::new()
function L($m){ [void]$log.Add("$(Get-Date -Format o) $m"); Write-Host $m }

function Invoke-UabsNative {
  <#
  Run a native command without PowerShell 5.1 mangling its stderr.
  With 2>&1, every stderr line becomes an ErrorRecord: under the script-wide
  $ErrorActionPreference='Stop' that is a TERMINATING NativeCommandError, and
  even under 'Continue' each record prints as a red "RemoteException" block
  (pip's "already satisfied" / pip-version notice did exactly that).
  Fix: drop EAP to Continue locally and stringify every record before it can
  reach the host's error formatting. Returns $true when the exit code is 0.
  NOTE: the parameter must NOT be named $Args - shadowing the automatic
  variable silently breaks $LASTEXITCODE propagation (measured, PS 5.1).
  #>
  param([string]$Exe, [string[]]$ArgList)
  $execPath = Resolve-UabsExecutable $Exe
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  $clock = [Diagnostics.Stopwatch]::StartNew()
  try {
    $lines = @(& $execPath @ArgList 2>&1 | ForEach-Object { [string]$_ })
  } finally { $ErrorActionPreference = $prevEap }
  $ok = ($null -eq $LASTEXITCODE) -or ($LASTEXITCODE -eq 0)
  Add-UabsCallTime -Exe $Exe -CmdArgs $ArgList -Clock $clock
  # npm/uv/plugin CLIs print pages of progress and JSON. Keep it in the details
  # log; the console gets the tail only when the command failed.
  # `--env KEY=VALUE` carries the user's API keys: the details log and the
  # failure tail show KEY=*** and never the value, wherever it is echoed.
  $shown = @(Hide-UabsEnvSecrets -ArgList $ArgList)
  $lines = @(Hide-UabsEnvSecrets -ArgList $ArgList -Lines $lines)
  Add-UabsDetails -Title ((Split-Path -Leaf $Exe) + ' ' + ($shown -join ' ')) -Lines $lines
  if (-not $ok) { Show-UabsTail -Lines $lines }
  return $ok
}

function Hide-UabsEnvSecrets {
  <# Without -Lines: ArgList with every value after --env/-e masked as KEY=***.
     With -Lines: those lines with each such value replaced by ***. #>
  param([string[]]$ArgList, [string[]]$Lines)
  # A real copy: @($array) returns the same array, and masking it in place would
  # change the caller's arguments and hide the secrets from the -Lines pass.
  $args2 = [string[]]@($ArgList | Where-Object { $null -ne $_ }); $secrets = @()
  for ($i = 0; $i -lt $args2.Count; $i++) {
    if ($args2[$i] -in @('--env', '-e') -and ($i + 1) -lt $args2.Count -and $args2[$i + 1] -match '^([^=]+)=(.+)$') {
      $secrets += $Matches[2]; $args2[$i + 1] = $Matches[1] + '=***'
    }
  }
  if (-not $PSBoundParameters.ContainsKey('Lines')) { return $args2 }
  foreach ($line in @($Lines)) {
    $t = [string]$line
    foreach ($s in $secrets) { if ($s.Length -ge 4) { $t = $t.Replace($s, '***') } }
    $t
  }
}

function Get-UabsNpmGlobalVersion {
  <# Version of a pinned package in the ACTIVE npm global root, or $null. #>
  param([string]$Npm, [string]$Spec)
  $packageName = Get-UabsNpxPackageBase -Arguments @($Spec)
  if (-not $packageName) { return $null }
  $root = [string](@(Get-UabsNativeStdout -Exe $Npm -CmdArgs @('root', '-g')) | Select-Object -Last 1)
  if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($root)) { return $null }
  $json = Join-Path (Join-Path $root.Trim() $packageName) 'package.json'
  if (-not (Test-Path -LiteralPath $json -PathType Leaf)) { return $null }
  try { return [string](([IO.File]::ReadAllText($json) | ConvertFrom-Json).version) } catch { return $null }
}

function Remove-UabsOutdatedHermesNpmDuplicate {
  <#
  npm installs a global package into whichever prefix is active (the first npm
  on PATH). Older pack releases installed CodeBurn/Impeccable through Hermes'
  private Node prefix, and the user's own npm prefix can hold an older copy too.
  Either one can sit earlier on PATH than the fresh install and silently win
  (CodeBurn 0.9.23 shadowed 0.9.27 that way). Remove only that proven shape:
  this run installed the exact catalog version in the active global root and a
  DIFFERENT known prefix carries a lower version of the same package. An equal
  or newer copy is somebody's own install and stays. A verified recovery copy of
  the old package is taken before anything is uninstalled.
  #>
  param([object]$Component, [string]$ActiveNpm)
  try {
    $spec = [string]$Component.npm_spec
    $expectedVersion = [string]$Component.version
    if (-not $expectedVersion -or -not $spec.EndsWith('@' + $expectedVersion)) { return }
    $packageName = Get-UabsNpxPackageBase -Arguments @($spec)
    if (-not $packageName) { return }

    $activeRootText = [string](@(Get-UabsNativeStdout -Exe $ActiveNpm -CmdArgs @('root', '-g')) | Select-Object -Last 1)
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($activeRootText)) { return }
    $activeRoot = [IO.Path]::GetFullPath($activeRootText.Trim()).TrimEnd('\')
    $activeJson = Join-Path (Join-Path $activeRoot $packageName) 'package.json'
    if (-not (Test-Path -LiteralPath $activeJson -PathType Leaf)) { return }
    $activeVersion = [string](([IO.File]::ReadAllText($activeJson) | ConvertFrom-Json).version)
    if ($activeVersion -ne $expectedVersion) { return }

    $others = @(
      @{ Name = "Hermes' private Node prefix"; Prefix = (Join-Path $env:LOCALAPPDATA 'hermes\node') },
      @{ Name = 'the user npm prefix';         Prefix = (Join-Path $env:APPDATA 'npm') }
    )
    foreach ($other in $others) {
      try {
        $legacyPrefix = [string]$other.Prefix
        $legacyRoot = Join-Path $legacyPrefix 'node_modules'
        $legacyJson = Join-Path (Join-Path $legacyRoot $packageName) 'package.json'
        if (-not (Test-Path -LiteralPath $legacyJson -PathType Leaf)) { continue }
        $legacyRootFull = [IO.Path]::GetFullPath($legacyRoot).TrimEnd('\')
        if ([string]::Equals($activeRoot, $legacyRootFull, [StringComparison]::OrdinalIgnoreCase)) { continue }
        $legacyVersion = [string](([IO.File]::ReadAllText($legacyJson) | ConvertFrom-Json).version)
        if (([version]$legacyVersion) -ge ([version]$activeVersion)) { continue }

        # Recovery copy first; an unverified copy means the old package stays.
        $packageDir = Split-Path -Parent $legacyJson
        $safeName = $packageName -replace '[^\w.-]', '_'
        $backup = Join-Path (Join-Path (Get-UabsStateRoot) 'npm-rollback') ('{0}-{1}-{2}' -f $safeName, $legacyVersion, (Get-Date -Format 'yyyyMMddHHmmssfff'))
        New-Item -ItemType Directory -Force -Path $backup | Out-Null
        Copy-Item -Path (Join-Path $packageDir '*') -Destination $backup -Recurse -Force
        $want = @(Get-ChildItem -LiteralPath $packageDir -Recurse -File -Force)
        $have = @(Get-ChildItem -LiteralPath $backup -Recurse -File -Force)
        $wantBytes = ($want | Measure-Object -Property Length -Sum).Sum
        $haveBytes = ($have | Measure-Object -Property Length -Sum).Sum
        if ($want.Count -ne $have.Count -or $wantBytes -ne $haveBytes) {
          Write-UabsWarn "$packageName $legacyVersion in $($other.Name) left alone: its recovery copy did not verify"
          continue
        }

        # The old prefix's own npm when it has one, else the active npm with --prefix.
        $legacyNpm = Join-Path $legacyPrefix 'npm.cmd'
        if (-not (Test-Path -LiteralPath $legacyNpm -PathType Leaf)) { $legacyNpm = $ActiveNpm }
        if (Invoke-UabsNative $legacyNpm @('--prefix', $legacyPrefix, 'uninstall', '-g', $packageName)) {
          if (Test-Path -LiteralPath $legacyJson -PathType Leaf) {
            Write-UabsWarn "$packageName $legacyVersion remains in $($other.Name) after npm uninstall"
          } else {
            Write-UabsOk "removed obsolete $packageName $legacyVersion from $($other.Name) (active: $activeVersion; recovery copy: $backup)"
          }
        } else {
          Write-UabsWarn "could not remove obsolete $packageName $legacyVersion from $($other.Name); active $activeVersion is still correct"
        }
      } catch {
        Write-UabsWarn ("left npm duplicate in $($other.Name) alone: " + $_.Exception.Message)
      }
    }
  } catch {
    Write-UabsWarn ("left npm duplicates alone: " + $_.Exception.Message)
  }
}

function Remove-UabsGlobalMcpRegistration {
  param([string[]]$Ids, [string[]]$FromProviders)
  $removed = @()
  $targets = Get-UabsMcpTargets
  foreach ($prov in @($FromProviders)) {
    if ($prov -eq 'Hermes') {
      $done = @(Remove-UabsMcpHermes -Ids $Ids)
    } else {
      $target = $targets[$prov]
      if (-not $target) { continue }
      if ($target.Style -eq 'json') {
        $done = @(Remove-UabsMcpJson -Path $target.Path -Section $target.Section -Ids $Ids -Provider $prov)
      } else {
        $done = @(Remove-UabsMcpToml -Path $target.Path -Section $target.Section -Ids $Ids -Provider $prov)
      }
      if ($target.Desktop) {
        $desktop = Get-ClaudeDesktopConfigPath
        if ($desktop) { $done += @(Remove-UabsMcpJson -Path $desktop -Section 'mcpServers' -Ids $Ids -Provider $prov) }
      }
    }
    if ($done.Count) {
      $removed += $prov
      Write-UabsOk ("{0}: removed retired global MCP entry {1}" -f $prov, (($done | Select-Object -Unique) -join ', '))
    }
  }
  return @($removed | Select-Object -Unique)
}

function Find-UabsBunExecutable {
  $cmd = Get-Command bun -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  $candidates = @(
    (Join-Path $env:USERPROFILE '.bun\bin\bun.exe'),
    (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\bun.exe')
  )
  $winget = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages\Oven-sh.Bun_*\bun-windows-*\bun.exe') `
                          -File -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
  if ($winget) { $candidates += $winget.FullName }
  foreach ($candidate in $candidates) {
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
  }
  return $null
}

# One version source: VERSION.txt. A hardcoded copy here went stale on every
# bump and made a correct install fail its own final check.
$BundleVersion = ([IO.File]::ReadAllText((Join-Path $PackRoot 'VERSION.txt'))).Trim()
# This window says what it is for the whole run; a provider program that renames it
# (Kimi's version probe does) made it look like that app's terminal, and closing it ends the install.
Set-UabsConsoleTitle ('Ultimate AI Starter Bundle v' + $BundleVersion + ' - installing, keep this window open')
if ($BundleVersion.StartsWith('v') -or $BundleVersion.StartsWith('V')) { $BundleVersion = $BundleVersion.Substring(1) }

Write-Host ""
Write-Host "=====================================================" -ForegroundColor Magenta
Write-Host " Ultimate AI Starter Bundle v$BundleVersion - ALL-IN-ONE INSTALLER" -ForegroundColor Magenta
Write-Host " Mode=$Mode  Providers=$($Providers -join ',') [$script:UabsProviderSource]" -ForegroundColor Magenta
if ($script:UabsSkippedProviders.Count) {
  Write-Host (" Not installed here, so not touched: " + ($script:UabsSkippedProviders -join ', ') + "  (add them with -AllProviders)") -ForegroundColor DarkGray
}
Write-Host "=====================================================" -ForegroundColor Magenta
Write-Host ""

# ---------- Runtimes ----------
if (-not $SkipRuntimes -and -not $SkillsOnly) {
  Write-UabsStep "Runtime checks"
  if ($skyrimPackOn -or ($Components -contains 'housecarl')) {
    $partClock = Start-UabsPartClock
    $needNet10 = -not (Test-UabsDotNetRuntime 'Microsoft\.NETCore\.App 10\.')
    Measure-UabsPart '.NET 10 runtime probe' $partClock
    if ($needNet10 -and -not (Install-UabsWinget @('Microsoft.DotNet.Runtime.10'))) { throw '.NET 10 runtime installation failed.' } elseif (-not $needNet10) { Write-UabsOk '.NET 10 runtime' }
  }
  # Run the candidate, do not trust PATH: stock Windows 11 ships a python.exe alias
  # that only opens the Microsoft Store, and it counted as "Python present".
  $partClock = Start-UabsPartClock
  try { $runtimePython = Get-UabsPythonExecutable }
  catch {
    if (-not $env:UABS_PYTHON) { throw }
    # A user replaced Python: repair the stale binding from working PATH first.
    & (Join-Path $PSScriptRoot 'TOOLS\Set-SharedPython.ps1') -Apply -SkipHermesBinding:($Providers -notcontains 'Hermes')
    $runtimePython = Get-UabsPythonExecutable
  }
  if (-not $runtimePython -or (Test-UabsPrivateRuntimePath $runtimePython)) {
    Write-UabsWarn 'No shared user Python found - installing the official Python install manager'
    if (-not (Get-Command pymanager -ErrorAction SilentlyContinue)) {
      if (-not (Install-UabsWinget @('Python.PythonInstallManager'))) { throw 'Python install manager installation failed.' }
    }
    Refresh-ProcessPath
    $manager = Get-Command pymanager -ErrorAction Stop
    if (-not (Invoke-UabsNative $manager.Source @('install','--yes','default'))) { throw 'Default stable Python installation failed.' }
    Refresh-ProcessPath
    # The install manager can update itself while it installs (seen on a fresh PC:
    # manager 26.5 dropped the runtime tag the run had just registered, and
    # `python` fell back to the Store stub). Prove a base Python answers before
    # the shared-runtime step, and install 3.14 again if it does not.
    $newRuntimeWorks = $false
    try {
      $newProbe = @(Get-UabsNativeStdout -Exe 'python' -CmdArgs @('-I','-c','import json,sys;print(json.dumps(dict(exe=sys.executable,base=sys.base_prefix,prefix=sys.prefix)))'))
      if ($LASTEXITCODE -eq 0 -and $newProbe.Count) {
        try { $newInfo = ($newProbe -join '') | ConvertFrom-Json; $newRuntimeWorks = ($newInfo.base -ceq $newInfo.prefix) } catch { }
      }
    } catch { }
    if (-not $newRuntimeWorks) {
      Write-UabsWarn 'Python install manager left no working default runtime (it may have updated itself during install); installing Python 3.14'
      if (-not (Invoke-UabsNative $manager.Source @('install','--yes','3.14'))) { throw 'Python 3.14 installation through the manager failed.' }
      Refresh-ProcessPath
      try {
        $newProbe = @(Get-UabsNativeStdout -Exe 'python' -CmdArgs @('-I','-c','import json,sys;print(json.dumps(dict(exe=sys.executable,base=sys.base_prefix,prefix=sys.prefix)))'))
        if ($LASTEXITCODE -eq 0 -and $newProbe.Count) {
          try { $newInfo = ($newProbe -join '') | ConvertFrom-Json; $newRuntimeWorks = ($newInfo.base -ceq $newInfo.prefix) } catch { }
        }
      } catch { }
      if (-not $newRuntimeWorks) { throw 'Python install manager installed 3.14 but no base Python answers `python`. Open a new shell and run START-HERE again.' }
    }
  } else { Write-UabsOk 'Python present' }
  Measure-UabsPart 'shared Python probe' $partClock
  # One user-owned base interpreter for all agents; uv keeps dependencies isolated.
  $partClock = Start-UabsPartClock
  & (Join-Path $PSScriptRoot 'TOOLS\Set-SharedPython.ps1') -Apply -SkipHermesBinding:($Providers -notcontains 'Hermes')
  Measure-UabsPart 'Set-SharedPython.ps1 -Apply (in-process)' $partClock
  if (-not (Get-Command node -EA SilentlyContinue)) {
    Write-UabsWarn 'Node not found (CodeBurn + reasoning MCPs) - attempting winget LTS'
    if (-not (Install-UabsWinget @('OpenJS.NodeJS.LTS'))) { throw 'Node LTS installation failed.' }
  } else { Write-UabsOk "Node $(node -v)" }
  # Serena and the Blender, Unity, Windows and Freefall tool servers start through uv.
  if (-not (Get-Command uv -CommandType Application -EA SilentlyContinue)) {
    Write-UabsWarn 'uv not found (Serena, Blender, Unity, Windows and Freefall tools start through it) - installing it with winget'
    if (Install-UabsWinget @('astral-sh.uv')) { Refresh-ProcessPath }
    if (Get-Command uv -CommandType Application -EA SilentlyContinue) { Write-UabsOk 'uv installed' }
    else { Write-UabsWarn 'uv is still missing: those tools stay off until it is installed (winget install astral-sh.uv)' }
  } else { Write-UabsOk 'uv present' }
  if (($Components -contains 'claude-mem') -and ($Providers -contains 'Claude')) {
    $bunExe = Find-UabsBunExecutable
    if (-not $bunExe) {
      Write-UabsWarn 'Bun not found (required by claude-mem) - attempting official winget package'
      if (-not (Install-UabsWinget @('Oven-sh.Bun'))) { throw 'Bun installation failed.' }
      $bunExe = Find-UabsBunExecutable
    }
    if (-not $bunExe) { throw 'Bun installed but bun.exe did not resolve in the current installer process.' }
    $env:BUN = $bunExe
    $env:PATH = (Split-Path $bunExe -Parent) + ';' + $env:PATH
    Write-UabsOk ("Bun " + (& $bunExe --version))
  }
}

# Common compilers are provider-independent and enabled on a fresh machine.
if (-not $SkipRuntimes -and -not $SkipBuildTools -and -not $SkillsOnly) {
  $buildArgs=if ($Mode -eq 'BundledOnly') { @('-Offline') } else { @() }
  if ($NoToolUpdates) { $buildArgs += '-NoUpdate' }
  $buildScript = Join-Path $PackRoot 'TOOLS\Install-BuildTools.ps1'
  $buildMemo = Get-UabsStepMemoState -Name 'build-tools' -Files @($buildScript) -Strings (@('args:' + ($buildArgs -join ' ')))
  $deferredBuildUpdates = @(Get-UabsDeferredBuildUpdates -ReceiptPath (Join-Path (Get-UabsStateRoot) 'build-tools.json'))
  if ($buildMemo.Entry -and $deferredBuildUpdates.Count -and -not $NoToolUpdates -and -not (Test-UabsUnattendedRun)) {
    Write-UabsStep ('Common compiler suite: retrying deferred update(s) ' + ($deferredBuildUpdates -join ', '))
    $buildMemo.Entry = $null
  }
  if ($buildMemo.Entry) {
    Write-UabsStepMemoSkip -State $buildMemo -Label 'Common compiler suite'
  } else {
    if ((Invoke-UabsChildScript -Title 'Common compiler suite' -File $buildScript -ArgList $buildArgs) -ne 0) { Remove-UabsStepMemoEntry -Name 'build-tools'; throw 'Common compiler suite failed; see logs\build-tools.log.' }
    Save-UabsStepMemoAfterRun -State $buildMemo
  }

  Refresh-ProcessPath
}

# Fresh-machine provider bootstrap. Existing commands are preserved; only missing
# CLIs use official vendor Windows installers and every command is startup tested.
if (-not $ToolsOnly -and -not $SkipProviderBootstrap) {
  $providerBootstrap = Join-Path $PackRoot 'TOOLS\Ensure-Provider-CLIs.ps1'
  if (-not (Test-Path -LiteralPath $providerBootstrap -PathType Leaf)) { throw 'Provider bootstrap script missing.' }
  Write-UabsStep 'Checking your AI apps (a missing one is installed from its vendor)'
  $bootCode = Invoke-UabsChildScript -Title 'AI app check' -File $providerBootstrap -ArgList @('-Providers', ($Providers -join ','))
  if ($bootCode -ne 0) { throw "Provider bootstrap failed with exit code $bootCode." }
  # The bootstrap child can install a CLI and update the user PATH. This
  # process still has the PATH it started with until it is reread.
  Refresh-ProcessPath
  $appsFound = @($script:UabsLastChildOutput | ForEach-Object { if ($_ -match 'OK\s+(\w+) executable verified') { $Matches[1] } })
  Write-UabsOk ('AI apps ready: ' + $(if ($appsFound.Count) { $appsFound -join ', ' } else { $Providers -join ', ' }))
}

function Test-UabsZipReadable([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
  try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction Stop
    $z = [IO.Compression.ZipFile]::OpenRead($Path)
    try { return ($z.Entries.Count -gt 0) } finally { $z.Dispose() }
  } catch { return $false }
}

function Get-ComponentAssetPath {
  param($Comp)
  $name = $Comp.offline_asset
  if ($Mode -eq 'OnlineLatest') {
    # prefer cache newest matching
    if ($Comp.github) {
      try {
        $rel = Get-UabsComponentGitHubRelease -Comp $Comp
        $asset = $null
        if ($Comp.asset_match) { $asset = Get-UabsReleaseAsset -Release $rel -Patterns @($Comp.asset_match) }
        if ($asset) {
          # Reuse a digest-verified offline payload instead of downloading a duplicate into cache/.
          if ($name) {
            $offCandidate = Join-Path $offline $name
            if (Test-Path -LiteralPath $offCandidate -PathType Leaf) {
              $wantSha = ''
              if ($asset.digest -and ([string]$asset.digest) -match '^(?i)sha256:([0-9a-f]{64})$') {
                $wantSha = $Matches[1].ToLowerInvariant()
              } elseif ($Comp.asset_sha256) {
                $wantSha = ([string]$Comp.asset_sha256).ToLowerInvariant()
              } else {
                $manifestPath = Join-Path $offline '..\OFFLINE-MANIFEST.json'
                if (Test-Path -LiteralPath $manifestPath -PathType Leaf) {
                  try {
                    $mDoc = [IO.File]::ReadAllText($manifestPath) | ConvertFrom-Json
                    $mRow = @($mDoc.assets | Where-Object { $_.file -eq $name }) | Select-Object -First 1
                    $relTag = if ($rel.tag_name) { ([string]$rel.tag_name).TrimStart('v','V') } else { '' }
                    if ($mRow -and $mRow.sha256 -and ($relTag -eq ([string]$Comp.version).TrimStart('v','V'))) {
                      $wantSha = ([string]$mRow.sha256).ToLowerInvariant()
                    }
                  } catch { }
                }
              }
              if ($wantSha) {
                try {
                  $offSha = (Get-FileHash -LiteralPath $offCandidate -Algorithm SHA256).Hash.ToLowerInvariant()
                  if ($offSha -eq $wantSha) { return $offCandidate }
                } catch { }
              }
            }
          }
          $dest = Join-Path $cache $asset.name
          [void](Save-UabsReleaseAsset -Asset $asset -OutFile $dest -ReuseValid)
          return $dest
        }
        if ($Comp.kind -eq 'skills-plugin') {
          $dest = Join-Path $cache "$($Comp.id)-$($rel.tag_name).zip"
          # A cached zip is reused only when it opens; an interrupted download used
          # to be reused forever and fail at extraction on every later install.
          if (-not (Test-UabsZipReadable $dest)) {
            $zipUrl = "https://github.com/$($Comp.github.owner)/$($Comp.github.repo)/archive/refs/tags/$($rel.tag_name).zip"
            $part = $dest + '.part'
            try { Save-UabsUrl -Url $zipUrl -OutFile $part } catch { Save-UabsUrl -Url $rel.zipball_url -OutFile $part }
            if (-not (Test-UabsZipReadable $part)) { Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue; throw "downloaded $($Comp.id) archive is not a readable zip" }
            Move-Item -LiteralPath $part -Destination $dest -Force
          }
          return $dest
        }
      } catch { Write-UabsWarn "OnlineLatest failed for $($Comp.id): $($_.Exception.Message)" }
    }
  }
  if ($Comp.id -eq 'rtk') {
    $p = Get-UabsRtkFallbackAsset -Comp $Comp -PackRoot $PackRoot -Cache $cache -Offline $offline
    if ($p) { return $p }
  } elseif ($name) {
    $p = Join-Path $offline $name
    if (Test-Path $p) { return $p }
    # any cache match
    if ($Comp.asset_match) {
      foreach ($pat in $Comp.asset_match) {
        $hit = Get-ChildItem $cache,$offline -Filter $pat -File -EA SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($hit) { return $hit.FullName }
      }
    }
  }
  if ($Mode -eq 'BundledOnly') { return $null }
  # fallback online
  if ($Comp.github) {
    try {
      $rel = Get-UabsComponentGitHubRelease -Comp $Comp
      $asset = $null
      if ($Comp.asset_match) { $asset = Get-UabsReleaseAsset -Release $rel -Patterns @($Comp.asset_match) }
      if ($asset) {
        $dest = Join-Path $cache $asset.name
        [void](Save-UabsReleaseAsset -Asset $asset -OutFile $dest -ReuseValid)
        return $dest
      }
    } catch {}
  }
  return $null
}

# CURRENT.txt is source bookkeeping; runnable Forge products identify themselves with VERSION.txt.
function Get-UabsForgeRuntimeVersion([string]$Root) {
  if (-not $Root) { return '0.0.0' }
  $marker = Join-Path $Root 'VERSION.txt'
  if (-not (Test-Path -LiteralPath $marker -PathType Leaf)) { throw 'Forge runtime VERSION.txt is missing; repair the confirmed owner.' }
  $text = [IO.File]::ReadAllText($marker)
  if ($text -notmatch '(?m)^Skyrim Forge\s+(?<version>\d+\.\d+\.\d+)\s*$') { throw 'Forge runtime VERSION.txt has an invalid product/version.' }
  return $Matches['version']
}

$installed = [ordered]@{}
# Companion tool ownership stays in Reverse THIS!; this pack only selects and delegates it.
if (-not $SkillsOnly -and $packSel.Enabled -contains 'reverse') {
  $reverseArgs=@('-PackRoot',$PackRoot)
  if ($Mode -eq 'BundledOnly') { $reverseArgs+='-Offline' } elseif ($Mode -eq 'BundledFirst') { $reverseArgs+='-PreferBundled' }
  if ($NoToolUpdates) { $reverseArgs+='-NoUpdate' }
  $reverseScript = Join-Path $PackRoot 'TOOLS\Install-ReverseThis.ps1'
  $reverseMemo = Get-UabsStepMemoState -Name 'reverse-this' -Files @($reverseScript) -Strings @(('args:' + ($reverseArgs -join ' ')), (Get-UabsCatalogEntryText 'reverse-this'), (Get-UabsOfflineAssetProbe 'reverse-this'))
  if ($reverseMemo.Entry) {
    Write-UabsStepMemoSkip -State $reverseMemo -Label 'Reverse THIS! companion'
    $reverseExit = 0
  } else {
    $reverseExit = Invoke-UabsChildScript -Title 'Reverse THIS! companion' -File $reverseScript -ArgList $reverseArgs
    # Only a clean run is converged; a degraded one (3) reruns next time.
    if ($reverseExit -eq 0) { Save-UabsStepMemoAfterRun -State $reverseMemo } else { Remove-UabsStepMemoEntry -Name 'reverse-this' }
  }
  # 3 = the owner doctor passed but some tool updates failed (kept their previous
  # version). That is a warning for one companion, not a reason to abort every other step.
  if ($reverseExit -ne 0 -and $reverseExit -ne 3) { throw 'Reverse THIS! companion update failed; its owner logs contain the cause.' }
  $installed['reverse-this']=@{status='owner-managed';pointer=(Join-Path $env:LOCALAPPDATA 'ReverseThis\kit.json')}
  if ($reverseExit -eq 3) {
    $installed['reverse-this'].degraded = 'some tool updates failed; see the owner sandbox\last-run.json'
    Write-UabsWarn 'Reverse THIS! is ready with some tool updates pending; re-run START-HERE.bat when you can answer admin prompts.'
  }
}


if (-not $SkillsOnly -and $skyrimPackOn) {
  $forgeInstaller = Join-Path $PackRoot 'TOOLS\Install-SkyrimForge.ps1'
  if (-not (Test-Path -LiteralPath $forgeInstaller -PathType Leaf)) { throw 'TOOLS\Install-SkyrimForge.ps1 missing from pack.' }
  $forgeArgs = @('-PackRoot',$PackRoot,'-BundleOwnsProviderSkills')
  if ($Mode -eq 'BundledOnly') { $forgeArgs+='-Offline' } elseif ($Mode -eq 'BundledFirst') { $forgeArgs+='-PreferBundled' }
  if ($NoToolUpdates) { $forgeArgs+='-NoUpdate' }
  if ($ToolsOnly) { $forgeArgs += '-SkipProviderSkills' } else { $forgeArgs += @('-Providers',($Providers -join ',')) }
  if ($ForgeRoot) { $forgeArgs += @('-ForgeRoot', $ForgeRoot) }
  Write-UabsStep 'Skyrim Forge'
  $forgeMemo = Get-UabsStepMemoState -Name 'skyrim-forge' -Files @($forgeInstaller) -Strings @(('args:' + ($forgeArgs -join ' ')), (Get-UabsCatalogEntryText 'skyrim-forge'), (Get-UabsOfflineAssetProbe 'skyrim-forge'))
  if ($forgeMemo.Entry) {
    Write-UabsStepMemoSkip -State $forgeMemo -Label 'Skyrim Forge'
  } else {
    $forgeCode = Invoke-UabsChildScript -Title 'Skyrim Forge install' -File $forgeInstaller -ArgList $forgeArgs
    if ($forgeCode -ne 0) { Remove-UabsStepMemoEntry -Name 'skyrim-forge'; throw "Skyrim Forge installation failed with exit code $forgeCode." }
    Save-UabsStepMemoAfterRun -State $forgeMemo
  }
  $registeredRoot = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT','User')
  if ($registeredRoot) { $env:SKYRIM_FORGE_ROOT = $registeredRoot }
  Write-UabsOk ("Skyrim Forge " + (Get-UabsForgeRuntimeVersion $registeredRoot) + " ready")
  $installed['skyrim-forge'] = @{ status='installed'; version=(Get-UabsForgeRuntimeVersion $registeredRoot); root=$registeredRoot }
}

if ($SkillsOnly -and $skyrimPackOn) {
  $ownerVersion = Get-UabsForgeRuntimeVersion $env:SKYRIM_FORGE_ROOT
  if ([version]$ownerVersion -lt [version]$packSel.Catalog.packs.skyrim.minimum_version) { throw 'The preserving Forge skill writer requires a full install/refresh first.' }
  $ownerScript = Join-Path $env:SKYRIM_FORGE_ROOT 'Install-Skyrim-Pack.ps1'
  if (-not (Test-Path -LiteralPath $ownerScript -PathType Leaf)) { throw 'Skyrim skills belong to Forge; run a full install once to install its owner.' }
  foreach ($provider in $Providers) {
    if ((Invoke-UabsChildScript -Title 'Forge-owned Skyrim skills' -File $ownerScript -ArgList @('-Provider',$provider)) -ne 0) { throw 'Forge skill installation failed.' }
  }
  $installed['skyrim-forge'] = @{ status='installed'; version=$ownerVersion; root=$env:SKYRIM_FORGE_ROOT }
}

# ---------- Skills ----------
if (-not $ToolsOnly) {
  Write-UabsStep "Installing provider skills"
  # Every provider installs the same skills; the only per-provider files are
  # the provider-home settings templates under 1-TAILORED-PROVIDER-TREES.
  $canonSkills = Join-Path $PackRoot '_CANONICAL-SKILLS'
  # Skills a native plugin provided at the end of the last run are not copied
  # in only for the plugin section below to delete them again: measured
  # 2026-10-18, every install re-copied and re-removed 63 skills across Claude,
  # Codex and Kimi, each removal with a fresh backup. If a plugin is not native
  # by the end of this run, its copies are restored after the plugin section.
  $script:UabsOwnedSkip = @{}
  $script:UabsSkillSyncArgs = @{}
  $priorNative = $null
  $priorStatePath = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\install-state.json'
  if (Test-Path -LiteralPath $priorStatePath -PathType Leaf) {
    try {
      $priorNative = ([IO.File]::ReadAllText($priorStatePath) | ConvertFrom-Json).native_plugins
      foreach ($pp in @($priorNative.PSObject.Properties)) {
        $byPlugin = @{}
        foreach ($pl in @($pp.Value.plugins.PSObject.Properties)) {
          $ownedNames = @($pl.Value.owned | Where-Object { $_ } | ForEach-Object { [string]$_ })
          # Superpowers goes off in Claude below unless the user wants it: its copies are in place before that,
          # and an install that stops on the way, or the one after it, never leaves the app with neither.
          if ($pl.Name -eq 'superpowers' -and $pp.Name -in 'Claude', 'Grok' -and -not $pl.Value.by_user -and -not $WithSuperpowersPlugin) { continue }
          if ($pl.Value.native -eq $true -and $ownedNames.Count) { $byPlugin[$pl.Name] = $ownedNames }
        }
        if ($byPlugin.Count) { $script:UabsOwnedSkip[$pp.Name] = $byPlugin }
      }
    } catch { $script:UabsOwnedSkip = @{} }   # unreadable: copy everything and dedupe as before
  }
  # Ponytail off/auto parks every copied ponytail skill at the end of the install
  # (TOOLS\ponytail_mode.py init), and a machine that never chose gets off.
  # Copying them first, only for the mode to park them again, left one identical
  # duplicate per skill, provider and install in ponytail-mode\parked\*\_duplicates
  # (about 1,800 folders measured on one machine). Lite/full/ultra copy as before;
  # an unreadable mode file copies as before too.
  $ponyParked = @()
  $ponyModeFile = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\ponytail-mode\state.json'
  $ponyMode = 'off'
  if (Test-Path -LiteralPath $ponyModeFile -PathType Leaf) {
    try { $ponyMode = [string](([IO.File]::ReadAllText($ponyModeFile) | ConvertFrom-Json).mode) } catch { $ponyMode = '' }
  }
  if ($ponyMode -in @('off', 'auto')) {
    $ponyParked = @(Get-ChildItem -LiteralPath $canonSkills -Directory -Filter 'ponytail*' -ErrorAction SilentlyContinue | ForEach-Object Name)
  }
  $skillCacheFile = Join-Path ([IO.Path]::GetTempPath()) ('uabs-skill-src-' + $PID + '-' + [Guid]::NewGuid().ToString('N') + '.json')
  $skillSourceCache = @{ '__file' = $skillCacheFile }
  foreach ($prov in $Providers) {
    $srcSkills = $canonSkills
    if (-not (Test-Path $srcSkills)) { Write-UabsBad "Missing $srcSkills"; continue }
    $providerHome = Get-UabsProviderHome -Provider $prov -Catalog $catalog
    $destSkills = Get-UabsProviderSkillsDir -Provider $prov -Catalog $catalog
    Write-Host "  $prov -> $destSkills"
    # Codex stores pack skills in ~/.agents/skills, outside CODEX_HOME. On a
    # clean machine syncing those skills therefore does not create ~/.codex,
    # but the instruction and starter-setting writers need that home.
    New-Item -ItemType Directory -Force -Path $providerHome | Out-Null
    $destParent = Split-Path -Parent $destSkills
    if ($destParent -and -not (Test-Path -LiteralPath $destParent)) { New-Item -ItemType Directory -Force -Path $destParent | Out-Null }

    # Codex standardized on ~/.agents/skills but still scans the old
    # $CODEX_HOME/skills root. Snapshot the old ownership ledger before the
    # sync rewrites it, then move only proven bundle copies out of that legacy
    # root after the supported root is healthy.
    $legacyCodexSkills = $null
    $legacyCodexDigests = @{}
    $codexBuiltins = @()
    if ($prov -eq 'Codex') {
      $legacyCodexSkills = Join-Path $providerHome 'skills'
      $codexBuiltins = @(Get-UabsCodexBuiltinSkillNames -CodexHome $providerHome)
      $ledgerPath = Join-Path (Get-UabsStateRoot) 'managed-skills\codex.json'
      if (Test-Path -LiteralPath $ledgerPath -PathType Leaf) {
        try {
          foreach ($entry in @(([IO.File]::ReadAllText($ledgerPath) | ConvertFrom-Json).skills)) {
            $legacyCodexDigests[[string]$entry.name] = [string]$entry.digest
          }
        } catch { Write-UabsWarn ('Codex legacy skill ledger unreadable; only current exact copies can migrate: ' + $_.Exception.Message) }
      }
    }

    # Skills of a disabled pack are left out; the managed-skill ledger then
    # retires the unmodified copies an earlier install put here.
    $baseExclude = @($codexBuiltins) + @($packSel.ExcludedSkills) + @($ponyParked)
    $externalNames = @(@($packSel.Catalog.packs.skyrim.skills) + @(Get-UabsForgePackSkillNames) | Select-Object -Unique)
    $script:UabsSkillSyncArgs[$prov] = @{ From = $srcSkills; To = $destSkills; Exclude = $baseExclude; External = $externalNames }
    $ownedSkip = @()
    if ($script:UabsOwnedSkip.ContainsKey($prov)) { $ownedSkip = @($script:UabsOwnedSkip[$prov].Values | ForEach-Object { $_ }) }
    Sync-UabsProviderSkills -From $srcSkills -To $destSkills -Provider $prov -ExcludeNames ($baseExclude + $ownedSkip) -ExternalNames $externalNames -SourceCache $skillSourceCache
    $null = Sync-UabsOptionalSkills -SourceRoot (Join-Path $PackRoot 'BUNDLED-TOOLS\optional-skills') -SkillsDir $destSkills -Provider $prov -Requested $OptionalSkills
    if ($prov -eq 'Hermes') {
      # Hermes ships built-in twins of three canonical skills under
      # skills/software-development/; same-name copies make skill_view
      # ambiguous and hide the bundle copy (lesson 20261211-170959).
      $clashAside = Move-UabsSkillsAside -SkillsDir (Join-Path $destSkills 'software-development') -Names @('systematic-debugging', 'test-driven-development', 'requesting-code-review') -Label 'hermes-builtin-clash'
      if ($clashAside.Moved.Count) { Write-UabsOk ("Hermes: {0} built-in skill twin(s) moved out of the index -> {1}" -f $clashAside.Moved.Count, $clashAside.Backup) }
      # A Hermes profile clones the default skills folder when it is created
      # and nothing refreshes it afterwards: measured 26-47 stale bundle skills
      # per profile and ~72 retired ones in three of them. Refresh the profiles
      # this bundle manages; Skyrim pack skills belong only in `skyrim`.
      $allPackSkills = @(@($packSel.Catalog.packs.PSObject.Properties | ForEach-Object { @($_.Value.skills) }) + @($externalNames) | Select-Object -Unique)
      $hermesOverrides = @(Get-UabsPreservedSkillNames -Provider 'Hermes' -SkillsDir $destSkills)
      $hermesSkillProfiles = @(Get-UabsHermesManagedProfiles -HermesHome $providerHome -SoulFile (Join-Path $PackRoot '2-PREAMBLES\SOUL.md') -RequireSkills)
      # Each profile's sync writes only its own skills folder, ledger and work
      # folder, so the syncs run side by side (~1-2 s each, nine of them); the
      # results are then reported and followed up profile by profile, in order.
      $profileSyncJobs = @(foreach ($pf in $hermesSkillProfiles) {
          $notHereJob = if ($pf.Name -eq 'skyrim') { @($packSel.ExcludedSkills) } else { $allPackSkills }
          @{ Key = $pf.Name; From = $srcSkills; To = (Join-Path $pf.FullName 'skills'); Provider = ('Hermes.' + $pf.Name); ExternalNames = $externalNames; ExcludeNames = (@($notHereJob) + $hermesOverrides + @($ponyParked)); SourceCache = $skillSourceCache }
        })
      $profileSyncs = @{}
      if ($profileSyncJobs.Count -gt 1) {
        try { $profileSyncs = Start-UabsProviderSkillSyncBatch -Jobs $profileSyncJobs -Label 'Hermes profile skill sync' } catch { $profileSyncs = @{} }
      }
      foreach ($pf in $hermesSkillProfiles) {
        $profileSkills = Join-Path $pf.FullName 'skills'
        $notHere = if ($pf.Name -eq 'skyrim') { @($packSel.ExcludedSkills) } else { $allPackSkills }
        try {
          Sync-UabsProviderSkills -From $srcSkills -To $profileSkills -Provider ('Hermes.' + $pf.Name) -ExternalNames $externalNames -ExcludeNames (@($notHere) + $hermesOverrides + @($ponyParked)) -SourceCache $skillSourceCache -Prefetched $profileSyncs[$pf.Name]
          $aside = Move-UabsSkillsAside -SkillsDir $profileSkills -Names @($notHere | Where-Object { $externalNames -notcontains $_ }) -Label ('hermes-profile-' + $pf.Name + '-pack-skills')
          if ($aside.Moved.Count) { Write-UabsOk ("Hermes profile {0}: {1} pack skill(s) moved out of its index -> {2}" -f $pf.Name, $aside.Moved.Count, $aside.Backup) }
          $clashAsideP = Move-UabsSkillsAside -SkillsDir (Join-Path $profileSkills 'software-development') -Names @('systematic-debugging', 'test-driven-development', 'requesting-code-review') -Label ('hermes-profile-' + $pf.Name + '-builtin-clash')
          if ($clashAsideP.Moved.Count) { Write-UabsOk ("Hermes profile {0}: {1} built-in skill twin(s) moved out of its index -> {2}" -f $pf.Name, $clashAsideP.Moved.Count, $clashAsideP.Backup) }
          Write-UabsOk ("Hermes profile {0}: skills refreshed" -f $pf.Name)
        } catch { Write-UabsWarn ("Hermes profile {0} skills: {1}" -f $pf.Name, $_.Exception.Message) }
      }
    }
    if ($legacyCodexSkills -and
        $legacyCodexSkills.TrimEnd('\') -ine $destSkills.TrimEnd('\') -and
        (Test-Path -LiteralPath $legacyCodexSkills -PathType Container)) {
      $legacyBackup = $null
      $movedLegacy = 0
      foreach ($oldSkill in @(Get-ChildItem -LiteralPath $legacyCodexSkills -Directory -Force -ErrorAction SilentlyContinue)) {
        if ($oldSkill.Name -eq '.system' -or ($oldSkill.Attributes -band [IO.FileAttributes]::ReparsePoint)) { continue }
        if ($codexBuiltins -contains $oldSkill.Name) { continue }   # owner-installed copy (RobloxForge): not ours to move or warn about
        $expected = $legacyCodexDigests[$oldSkill.Name]
        if (-not $expected) {
          $currentSource = Join-Path $srcSkills $oldSkill.Name
          if (Test-Path -LiteralPath $currentSource -PathType Container) { $expected = Get-UabsTreeDigest $currentSource }
        }
        if (-not $expected) {
          # A non-pack skill may also exist in both Codex's supported and
          # deprecated roots. Move only a byte-identical legacy duplicate.
          $supportedCopy = Join-Path $destSkills $oldSkill.Name
          if (Test-Path -LiteralPath $supportedCopy -PathType Container) {
            $supportedItem = Get-Item -LiteralPath $supportedCopy -Force
            if (($supportedItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0) {
              $supportedDigest = Get-UabsTreeDigest $supportedCopy
              if ((Get-UabsTreeDigest $oldSkill.FullName) -ceq $supportedDigest) { $expected = $supportedDigest }
            }
          }
        }
        if (-not $expected) { continue }
        if ((Get-UabsTreeDigest $oldSkill.FullName) -cne $expected) {
          Write-UabsWarn ('Codex legacy skill was modified; preserved: ' + $oldSkill.FullName)
          continue
        }
        if (-not $legacyBackup) {
          $legacyBackup = Join-Path (Get-UabsStateRoot) ('backups\codex-legacy-skills-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
          New-Item -ItemType Directory -Force -Path $legacyBackup | Out-Null
        }
        Move-Item -LiteralPath $oldSkill.FullName -Destination (Join-Path $legacyBackup $oldSkill.Name)
        $movedLegacy++
      }
      if ($movedLegacy) { Write-UabsOk "Codex: moved $movedLegacy legacy duplicate skill(s) to $legacyBackup" }
    }
    # No starter instruction file is copied any more: the preamble step writes
    # the same wired text on every machine (INSTRUCTION-FILES\ holds a copy).
    Write-UabsOk "$prov skills installed"
    # Park the external hermes-vision skill in every provider skills dir, any variant.
    # Deterministic: an install always ends with the forge reachable only through
    # uabs-toolbox/backroom-consult, never through an auto-loaded skill whose wording
    # (aggressive-default or on-demand) depends on which tool installed it last.
    # The copy is moved to a timestamped backup, never deleted. Opt out with
    # UABS_KEEP_EXTERNAL_VISION_SKILL=1.
    if ($env:UABS_KEEP_EXTERNAL_VISION_SKILL -ne '1') {
      $hvSkill = Join-Path $destSkills 'hermes-vision'
      $hvMd = Join-Path $hvSkill 'SKILL.md'
      if (Test-Path -LiteralPath $hvMd -PathType Leaf) {
        try {
          $hvBakDir = Join-Path (Get-UabsStateRoot) 'backups\parked-skills'
          New-Item -ItemType Directory -Force -Path $hvBakDir | Out-Null
          $hvBak = Join-Path $hvBakDir ('hermes-vision-' + $prov.ToLowerInvariant() + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
          Move-Item -LiteralPath $hvSkill -Destination $hvBak -Force
          Write-UabsOk "$prov`: parked external hermes-vision skill -> $hvBak (last-resort rules live in backroom-consult)"
        } catch { Write-UabsWarn ("$prov`: could not park external hermes-vision skill: " + $_.Exception.Message) }
      }
    }
  }
  Remove-Item -LiteralPath $skillCacheFile -Force -ErrorAction SilentlyContinue
}

# ---------- Portable starter settings (v7.7.3) ----------
# New users get Claude settings.json / Codex+Grok+Kimi config.toml /
# Hermes config.yaml without a live-machine dump. Existing homes are
# preserved. Instruction files (unrestraint / SOUL / AIO preamble) are
# not touched here.
if (-not $ToolsOnly -and -not $SkipStarterSettings) {
  $starter = Join-Path $PackRoot 'TOOLS\Install-Provider-Starter-Settings.ps1'
  if (Test-Path -LiteralPath $starter) {
    try {
      $starterArgs = @{
        PackRoot = $PackRoot
        Providers = $Providers
      }
      if ($SkipHermesConfig) { $starterArgs.SkipHermes = $true }
      # The starter prints its own header; its time used to land on the skills step.
      Enter-UabsTimedStep 'Provider starter settings'
      $starterClock = Start-UabsPartClock
      try { & $starter @starterArgs }
      finally { Measure-UabsPart 'Install-Provider-Starter-Settings.ps1 (in-process)' $starterClock }
    } catch {
      Write-UabsWarn ('Starter settings: ' + $_.Exception.Message)
    }
  } else {
    Write-UabsWarn 'TOOLS\Install-Provider-Starter-Settings.ps1 missing from pack'
  }
}
if (-not $ToolsOnly) { Enter-UabsTimedStep 'Helper agents and agent-team blocks' }

# ---------- Claude subagent tiers ----------
# Cheapest model that keeps quality for each kind of delegated work: Explore on
# Haiku (recon; a user agent named Explore overrides the built-in, which runs
# on Opus - Claude Code sub-agents docs), researcher on Sonnet (sourced answers
# from docs/web), implementer on Opus (hard multi-file or creative work).
# Writing and creative work never route to Haiku. A same-named file without
# the stamp is backed up once, then replaced; only stamped files are removed.
if ($Providers -contains 'Claude' -and -not $ToolsOnly) {
  try {
    $agentStamp = 'uabs-managed: claude-agent-tier'
    $agentDir = Join-Path (Get-UabsProviderHome -Provider 'Claude' -Catalog $catalog) 'agents'
    foreach ($agentSrc in @(Get-ChildItem -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\claude-agents') -Filter '*.md' -File -ErrorAction SilentlyContinue)) {
      $agentDst = Join-Path $agentDir $agentSrc.Name
      $agentHere = Test-Path -LiteralPath $agentDst -PathType Leaf
      $agentOurs = $agentHere -and ([IO.File]::ReadAllText($agentDst).Contains($agentStamp))
      if ($SkipClaudeAgents) {
        if ($agentOurs) { Remove-Item -LiteralPath $agentDst -Force; Write-UabsOk ('Claude: bundle agent removed (-SkipClaudeAgents): ' + $agentDst) }
        continue
      }
      if ($agentOurs -and ([IO.File]::ReadAllText($agentDst) -ceq [IO.File]::ReadAllText($agentSrc.FullName))) { continue }
      New-Item -ItemType Directory -Force -Path $agentDir | Out-Null
      if ($agentHere -and -not $agentOurs) {
        $agentBak = $agentDst + '.before-uabs-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.bak'
        Copy-Item -LiteralPath $agentDst -Destination $agentBak -Force
        Write-UabsOk ('Claude: your ' + $agentSrc.Name + ' backed up before the tiered agent replaced it: ' + $agentBak)
      }
      Copy-Item -LiteralPath $agentSrc.FullName -Destination $agentDst -Force
      Write-UabsOk ('Claude: subagent tier ' + $agentSrc.BaseName + ' -> ' + $agentDst)
    }
    # The routing rules that tell the orchestrator when to use which tier. Claude
    # only: no other provider has these agents. Replaced in place on every run, removed with the agents.
    $teamSrc = Join-Path $PackRoot 'BUNDLED-TOOLS\claude-team\AGENT-TEAM.md'
    $claudeInst = $catalog.providers.Claude.instructions
    if (-not $claudeInst) { $claudeInst = 'CLAUDE.md' }
    $claudeMd = Join-Path (Get-UabsProviderHome -Provider 'Claude' -Catalog $catalog) $claudeInst
    $teamText = if ($SkipClaudeAgents -or -not (Test-Path -LiteralPath $teamSrc -PathType Leaf)) { '' } else { [IO.File]::ReadAllText($teamSrc) }
    if (Update-UabsClaudeAgentTeam -Path $claudeMd -Text $teamText) {
      Write-UabsOk ('Claude: agent-team routing block ' + $(if ($teamText) { 'updated' } else { 'removed' }) + ' -> ' + $claudeMd)
    }
  } catch { Write-UabsWarn ('Claude agents: ' + $_.Exception.Message) }
}

# ---------- Helper agents for the other apps ----------
# Codex, Grok, Kimi and Antigravity define agents as files in their own home. Each
# gets the roles its built-in agents lack (TOOLS\build_provider_agents.py writes
# them from one set of role texts). No file names a model id; cost is set with
# reasoning effort (Codex) or the flash tier (Antigravity). Only stamped files
# are replaced or removed: an agent of the user's with the same name is kept.
if (-not $ToolsOnly) {
  $tierStamp = 'uabs-managed: agent-tier'
  $tierModelLine = '(?m)^[ \t]*(model|model_reasoning_effort)[ \t]*=[ \t]*(?:"[^"\r\n]*"|''[^''\r\n]*'')[ \t]*\r?\n'
  $codexModels = Join-Path $PackRoot 'TOOLS\codex_models.py'
  foreach ($tierProvider in @('Codex', 'Grok', 'Kimi', 'Antigravity')) {
    if ($Providers -notcontains $tierProvider) { continue }
    try {
      $tierDir = Join-Path (Get-UabsProviderHome -Provider $tierProvider -Catalog $catalog) 'agents'
      foreach ($tierSrc in @(Get-ChildItem -LiteralPath (Join-Path $PackRoot ('BUNDLED-TOOLS\provider-agents\' + $tierProvider)) -File -ErrorAction SilentlyContinue)) {
        $tierDst = Join-Path $tierDir $tierSrc.Name
        $tierHere = Test-Path -LiteralPath $tierDst -PathType Leaf
        $tierOurs = $tierHere -and ([IO.File]::ReadAllText($tierDst).Contains($tierStamp))
        if ($SkipProviderAgents) {
          if ($tierOurs) { Remove-Item -LiteralPath $tierDst -Force; Write-UabsOk ($tierProvider + ': bundle agent removed (-SkipProviderAgents): ' + $tierDst) }
          continue
        }
        if ($tierHere -and -not $tierOurs) { Write-UabsOk ($tierProvider + ': your own ' + $tierSrc.Name + ' agent is kept'); continue }
        if ($tierOurs) {
          $tierHave = [IO.File]::ReadAllText($tierDst); $tierWant = [IO.File]::ReadAllText($tierSrc.FullName)
          # Which model a Codex agent runs is decided on this machine (the step
          # below), not by the pack's copy: that alone is no reason to replace it.
          if ($tierProvider -eq 'Codex' -and (Test-Path -LiteralPath $codexModels -PathType Leaf)) {
            $tierHave = $tierHave -replace $tierModelLine, ''; $tierWant = $tierWant -replace $tierModelLine, ''
          }
          if ($tierHave -ceq $tierWant) { continue }
        }
        # The text changes, the model and effort this machine chose do not.
        $tierKept = if ($tierOurs -and $tierProvider -eq 'Codex') { @([regex]::Matches([IO.File]::ReadAllText($tierDst), $tierModelLine)) } else { @() }
        New-Item -ItemType Directory -Force -Path $tierDir | Out-Null
        Copy-Item -LiteralPath $tierSrc.FullName -Destination $tierDst -Force
        if (@($tierKept | Where-Object { $_.Groups[1].Value -eq 'model' }).Count) {
          $tierText = [IO.File]::ReadAllText($tierDst)
          $tierAt = [regex]::Match($tierText, $tierModelLine).Index
          $tierText = [regex]::Replace($tierText, $tierModelLine, '').Insert($tierAt, (@($tierKept | ForEach-Object { $_.Value }) -join ''))
          Set-Utf8NoBom -Path $tierDst -Text $tierText
        }
        Write-UabsOk ($tierProvider + ': helper agent ' + $tierSrc.BaseName + ' -> ' + $tierDst)
      }
      if ($tierProvider -eq 'Codex') {
        $codexTeamSrc = Join-Path $PackRoot 'BUNDLED-TOOLS\codex-team\AGENT-TEAM.md'
        $codexInst = $catalog.providers.Codex.instructions
        if (-not $codexInst) { $codexInst = 'AGENTS.md' }
        $codexMd = Join-Path (Get-UabsProviderHome -Provider 'Codex' -Catalog $catalog) $codexInst
        $codexTeamText = if ($SkipProviderAgents -or -not (Test-Path -LiteralPath $codexTeamSrc -PathType Leaf)) { '' } else { [IO.File]::ReadAllText($codexTeamSrc) }
        if (Update-UabsCodexAgentTeam -Path $codexMd -Text $codexTeamText) {
          Write-UabsOk ('Codex: agent-team routing block ' + $(if ($codexTeamText) { 'updated' } else { 'removed' }) + ' -> ' + $codexMd)
        }
      }
    } catch { Write-UabsWarn ($tierProvider + ' agents: ' + $_.Exception.Message) }
  }
  # Which model each of those Codex agents runs is decided from the models this
  # Codex lists. The copy in the state folder is written further down, so this
  # run uses the same file from the pack. It never stops an install.
  if (($Providers -contains 'Codex') -and -not $SkipProviderAgents -and (Test-Path -LiteralPath $codexModels -PathType Leaf)) {
    $prevEapC = $ErrorActionPreference
    try {
      $codexPy = Get-UabsPythonExecutable
      $ErrorActionPreference = 'Continue'
      $codexClock = [Diagnostics.Stopwatch]::StartNew()
      try { $codexLines = @(& $codexPy $codexModels '--apply' '--codex-home' (Get-UabsProviderHome -Provider 'Codex' -Catalog $catalog) 2>&1 | ForEach-Object { [string]$_ }); $codexCode = $LASTEXITCODE } finally { Add-UabsCallTime -Exe 'codex_models.py' -CmdArgs @('--apply') -Clock $codexClock }
      Add-UabsDetails -Title 'Codex agent models' -Lines $codexLines
      $codexMoved = @($codexLines | Where-Object { $_ -match '^changed\s+' } | ForEach-Object { $_ -replace '^changed\s+', '' })
      if ($codexCode -ne 0) { Write-UabsWarn ('Codex agent models not checked: ' + ($codexLines | Select-Object -Last 1)) }
      elseif ($codexMoved.Count) { Write-UabsOk ('Codex agent models: ' + ($codexMoved -join '; ')) }
      else { Write-UabsOk 'Codex agent models are current' }
    } catch { Write-UabsWarn ('Codex agent models not checked: ' + $_.Exception.Message) } finally { $ErrorActionPreference = $prevEapC }
  }
}

# ---------- Native plugins: superpowers + ponytail ----------
# Claude refuses to refresh a marketplace whose recorded path no longer exists
# (the pack folder was renamed once, and every later install died on it). Point
# recorded paths that lost their target back at the same plugin inside the
# current pack before any provider plugin command runs.
$claudeKm = Join-Path $env:USERPROFILE '.claude\plugins\known_marketplaces.json'
if (Test-Path -LiteralPath $claudeKm -PathType Leaf) {
  try {
    $km = [IO.File]::ReadAllText($claudeKm) | ConvertFrom-Json
    $kmChanged = $false
    foreach ($prop in @($km.PSObject.Properties)) {
      $entry = $prop.Value
      # Claude records the marketplace twice: a directory source path and an
      # installLocation. Both go stale when the pack folder is renamed.
      $holders = @(
        @{ Obj = $entry; Field = 'path' },
        @{ Obj = $entry; Field = 'installLocation' }
      )
      if ($entry.source) { $holders += @{ Obj = $entry.source; Field = 'path' } }
      foreach ($holder in $holders) {
        $recorded = $holder.Obj.($holder.Field)
        if (-not $recorded -or (Test-Path -LiteralPath $recorded)) { continue }
        $leaf = Split-Path $recorded -Leaf
        $candidate = Join-Path $PackRoot ('BUNDLED-TOOLS\plugins\' + $leaf)
        if ($leaf -and (Test-Path -LiteralPath $candidate -PathType Container)) {
          $holder.Obj.($holder.Field) = $candidate
          $kmChanged = $true
          Write-UabsOk ("Claude marketplace '{0}' repointed to this pack: {1}" -f $prop.Name, $candidate)
        }
      }
    }
    if ($kmChanged) {
      Copy-Item -LiteralPath $claudeKm -Destination ($claudeKm + '.bak-' + (Get-Date -Format 'yyyyMMdd-HHmmss')) -Force
      [IO.File]::WriteAllText($claudeKm, (($km | ConvertTo-Json -Depth 8) + "`n"), (New-Object Text.UTF8Encoding $false))
    }
  } catch {
    Write-UabsWarn ('Claude marketplace path repair skipped: ' + $_.Exception.Message)
  }
}

# The two bundled skills-plugins per provider. Superpowers holds the same 15
# skills as _CANONICAL-SKILLS, so only Kimi loads it as a plugin (its manifest
# adds a Kimi tool map); in Claude and Grok it is opt-in with
# -WithSuperpowersPlugin, and Get-UabsSuperpowersChoice decides for each run.
#   Grok    with the opt-in: grok plugin install superpowers --trust, never a
#           second local clone next to official_marketplace auto-install (two
#           plugins named superpowers collide on systematic-debugging). The
#           copies stay either way: chats and slash commands read
#           ~/.grok/skills. ponytail has no Grok manifest and stays as copies.
#   Hermes  hermes plugins install file:///<path> --enable from a local git
#           bridge (Hermes rejects plain paths), with
#           plugins.scan_on_install: false in config.yaml because the security
#           scanner false-positives on both plugins and --force does not
#           override it. The Superpowers bridge drops Claude/Codex/Cursor/Devin/Kimi
#           manifests; Hermes would otherwise parse them on every gateway start.
#           A running desktop or gateway defers native plugin changes; existing
#           native ownership and copied skills remain available.
#   Codex   copies; the upstream plugins only with -WithCodexNativePlugins.
#   Claude  ponytail (and superpowers with the opt-in) is
#           installed through Claude's own plugin CLI when it is on PATH, with
#           the marketplace name read from each plugin's own
#           .claude-plugin\marketplace.json; success is confirmed by the cache
#           directory appearing, not by an exit code. Without the CLI this
#           falls back to detect-only plus the copied skills.
#   Kimi    native plugin written to plugins\managed\<id> + a thin entry in
#           plugins\installed.json. There is no `kimi plugin` subcommand -
#           the plugin system is driven by an in-session /plugins command -
#           but the registry format is stable because Kimi re-derives every
#           record from disk on load.
# Where a plugin is native, its skill name list is computed from the bundled
# tree (never hardcoded) and the matching copies are deduped from the
# provider's skills dir - backup-first, and only when the copy's SKILL.md
# md5 matches that provider's tailored source. Comparing to canonical falsely
# labels deliberate Claude-to-Codex tailoring as a user edit.
$nativePlugins = [ordered]@{}
function Get-UabsPriorSuperpowers {
  <# What the last run recorded about the Superpowers plugin of this app, or nothing. #>
  param([string]$Provider)
  if ($priorNative -and $priorNative.$Provider -and $priorNative.$Provider.plugins) { return $priorNative.$Provider.plugins.superpowers }
}
function Test-UabsSuperpowersFromBundle {
  <# Did an earlier install switch this plugin on, and not the user? #>
  param([string]$Provider)
  $before = Get-UabsPriorSuperpowers -Provider $Provider
  return [bool]($before -and ($before.native -eq $true -or $before.from_bundle -eq $true) -and -not $before.by_user)
}
if (-not $ToolsOnly -and -not $SkipNativePlugins) {
  Write-UabsStep "Native plugins (superpowers + ponytail)"
  $backupRoot = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\backups'
  New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null

  function New-UabsPluginStateEntry {
    param([string]$Status = 'fallback-skills', [string]$Reason = '')
    return [ordered]@{ native = $false; status = $Status; reason = $Reason; deduped = @(); skipped_modified = @(); skipped_kept = @() }
  }

  function Get-UabsSuperpowersChoice {
    <# What to do with the Superpowers plugin in Claude and Grok, whose skills are there as copies anyway:
         plugin      asked for with -WithSuperpowersPlugin, or switched on by the user: keep it
         switch-off  on because an earlier install put it there
         copies      not on: nothing to do
       Gone: the plugin is not installed and no switch says off. The user's own plugin is
       then tried again when the last run took it out and could not put it back. #>
    param([string]$Provider, [bool]$On, [bool]$Gone)
    if ($WithSuperpowersPlugin) { return 'plugin' }
    if (-not $On) {
      $before = Get-UabsPriorSuperpowers -Provider $Provider
      if ($Gone -and $before -and $before.by_user -eq $true -and $before.native -ne $true -and @('reinstall-failed', 'failed', 'fallback-skills') -contains $before.status) { return 'plugin' }
      return 'copies'
    }
    if (Test-UabsSuperpowersFromBundle -Provider $Provider) { return 'switch-off' }
    return 'plugin'
  }

  function Invoke-UabsSkillDedupe {
    param([string]$Provider, [string]$PluginId, [string]$SkillsDir, $StateEntry)
    $names = Get-UabsPluginOwnedSkillNames -PluginRoot (Join-Path $plugins $PluginId)
    if (-not $names -or $names.Count -eq 0) {
      $StateEntry.skipped_kept = @('bundled plugin tree has no skills dir')
      return
    }
    $expectedRoot = $canonSkills
    $res = Remove-UabsPluginOwnedSkillCopies -Provider $Provider -SkillsDir $SkillsDir -Names $names -ExpectedRoot $expectedRoot -BackupRoot $backupRoot -Log $log
    # owned = every skill the native plugin provides; deduped = copies removed by
    # THIS run. A re-run whose copies were already gone used to record nothing,
    # and the doctor then failed every one of them as missing.
    $StateEntry.owned = @($names)
    $StateEntry.deduped = @($res.removed)
    $StateEntry.skipped_modified = @($res.skipped_modified)
    $StateEntry.skipped_kept = @($res.skipped)
  }

  foreach ($prov in $Providers) {
    $providerHome = Get-UabsProviderHome -Provider $prov -Catalog $catalog
    $skillsDir = Get-UabsProviderSkillsDir -Provider $prov -Catalog $catalog
    $pstate = [ordered]@{ supported = $true; reason = ''; plugins = [ordered]@{} }
    $nativePlugins[$prov] = $pstate

    switch ($prov) {

      'Grok' {
        # ponytail ships no Grok manifest -> copied skills remain its path.
        $pstate.plugins['ponytail'] = New-UabsPluginStateEntry -Status 'fallback-skills' -Reason 'ponytail has no Grok manifest; copied skills stay'
        $spEntry = New-UabsPluginStateEntry
        $pstate.plugins['superpowers'] = $spEntry
        $grokExe = Join-Path $env:USERPROFILE '.grok\bin\grok.exe'
        if (-not (Test-Path -LiteralPath $grokExe -PathType Leaf)) {
          $gc = Get-Command grok -EA SilentlyContinue
          if ($gc) { $grokExe = $gc.Source } else { $grokExe = $null }
        }
        if (-not $grokExe) {
          $spEntry.status = 'fallback-skills'
          $spEntry.reason = 'grok CLI not found (neither ~/.grok/bin/grok.exe nor PATH); copied skills stay'
          # Nothing changed, so the next run still has to know whose plugin it is.
          if (Test-UabsSuperpowersFromBundle -Provider 'Grok') { $spEntry.from_bundle = $true }
          Write-UabsWarn 'Grok CLI not found - superpowers stays as copied skills'
          break
        }
        $grokHas = { @(Get-UabsGrokPluginList -GrokExe $grokExe | Where-Object { $_.name -eq 'superpowers' }).Count -gt 0 }
        $grokOn = { (Test-UabsGrokPluginOn -GrokHome $providerHome -Name 'superpowers') -and (& $grokHas) }
        $choice = Get-UabsSuperpowersChoice -Provider 'Grok' -On (& $grokOn) -Gone (-not (& $grokHas))
        if ($choice -eq 'switch-off') {
          [void](Invoke-UabsNative $grokExe @('plugin','disable','superpowers'))
          if (& $grokOn) {
            $spEntry.native = $true
            $spEntry.status = 'switch-off-failed'
            $spEntry.reason = 'grok plugin disable left the plugin on'
            Write-UabsWarn 'Grok: the superpowers plugin could not be switched off and lists its skills twice; run: grok plugin disable superpowers'
            break
          }
          $choice = 'copies'
          Write-UabsOk 'Grok: superpowers plugin switched off, its skills are plain copies (undo: grok plugin enable superpowers)'
        }
        if ($choice -eq 'copies') {
          $spEntry.status = if (& $grokHas) { 'switched-off' } else { 'copies' }
          $spEntry.reason = 'the skills are installed as copies; -WithSuperpowersPlugin loads the plugin instead'
          break
        }
        $spEntry.by_user = $true
        $pluginStage = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\plugins-src\superpowers'
        # robocopy /E keeps files the bundle no longer ships, so the stage starts empty.
        if (Test-Path -LiteralPath $pluginStage) { Remove-Item -LiteralPath $pluginStage -Recurse -Force }
        Copy-UabsRobo -From (Join-Path $plugins 'superpowers') -To $pluginStage
        $spCatalog = $catalog.components | Where-Object { $_.id -eq 'superpowers' } | Select-Object -First 1
        # The bundle's own skill text lives only in the bundled tree; the GitHub plugin has the upstream text
        # under the same version, so a copy counts as current only when its skills equal the stage.
        $stageDigest = Get-UabsTreeDigest (Join-Path $pluginStage 'skills') -Ordinal
        $isCurrentGrok = {
          param($hit)
          $hitSkills = if ($hit.path) { Join-Path $hit.path 'skills' } else { '' }
          $newEnough = try { [version]$hit.version -ge [version]$spCatalog.version } catch { $false }
          $newEnough -and $hitSkills -and (Test-Path -LiteralPath $hitSkills -PathType Container) -and
            ((Get-UabsTreeDigest $hitSkills -Ordinal) -ceq $stageDigest)
        }
        # Collapse marketplace + local-path clones BEFORE treating "already
        # native" as success. Two plugins named superpowers both own
        # systematic-debugging and Grok reports that as a skill error.
        $hits = @(Repair-UabsGrokDuplicatePlugins -GrokExe $grokExe -PluginName 'superpowers' -Prefer $isCurrentGrok)
        $hits = @($hits | Where-Object { -not $_.path -or (Test-Path -LiteralPath $_.path -PathType Container) })
        if ($hits.Count -ge 1) {
          [void](Invoke-UabsNative $grokExe @('plugin','update','superpowers'))
          $hits = @(Get-UabsGrokPluginList -GrokExe $grokExe | Where-Object { $_.name -eq 'superpowers' })
          $currentHits = @($hits | Where-Object { & $isCurrentGrok $_ })
          if (-not $currentHits.Count) {
            [void](Invoke-UabsNative $grokExe @('plugin','install',$pluginStage,'--trust'))
            $hits = @(Get-UabsGrokPluginList -GrokExe $grokExe | Where-Object { $_.name -eq 'superpowers' })
            $currentHits = @($hits | Where-Object { & $isCurrentGrok $_ })
          }
          if (-not $currentHits.Count -and $hits.Count) {
            # `update` keeps a git plugin on its tag and `install` can refuse a
            # name it already has. Replace it with the bundled tree; the copied
            # skills under ~/.grok/skills cover the moment in between.
            [void](Invoke-UabsNative $grokExe @('plugin','uninstall','superpowers'))
            [void](Invoke-UabsNative $grokExe @('plugin','install',$pluginStage,'--trust'))
          }
          $hits = @(Repair-UabsGrokDuplicatePlugins -GrokExe $grokExe -PluginName 'superpowers' -Prefer $isCurrentGrok)
          $listed = @(Get-UabsGrokPluginList -GrokExe $grokExe | Where-Object { $_.name -eq 'superpowers' })
          $grokSpVersion = if ($listed.Count) { [string]$listed[0].version } else { '' }
          $spEntry.native = [bool]$listed.Count
          if ($listed.Count -and (& $isCurrentGrok $listed[0])) {
            $spEntry.status = 'updated-official-cli'
            Write-UabsOk ('Grok: superpowers ' + $grokSpVersion + ' (' + $listed[0].repo_key + ')')
          } elseif ($listed.Count) {
            $spEntry.status = 'stale-native'
            $spEntry.reason = ('Grok kept a superpowers ' + $grokSpVersion + ' that is not the bundled copy')
            Write-UabsWarn ('Grok: superpowers ' + $grokSpVersion + ' is not the bundled copy; run `grok plugin uninstall superpowers` then rerun the installer')
          } else {
            $spEntry.status = 'fallback-skills'
            $spEntry.reason = 'grok plugin reinstall did not take; copied skills stay'
            Write-UabsWarn 'Grok: superpowers native reinstall failed - copied skills stay'
          }
        } else {
          Write-Host ('  grok plugin install "' + $pluginStage + '" --trust')
          [void](Invoke-UabsNative $grokExe @('plugin', 'install', $pluginStage, '--trust'))
          $hits = @(Get-UabsGrokPluginList -GrokExe $grokExe | Where-Object { $_.name -eq 'superpowers' })
          if ($hits.Count -gt 1) {
            $hits = @(Repair-UabsGrokDuplicatePlugins -GrokExe $grokExe -PluginName 'superpowers' -Prefer $isCurrentGrok)
          }
          if ($hits.Count -ge 1) {
            $spEntry.native = $true
            $spEntry.status = 'installed'
            Write-UabsOk ('Grok: superpowers installed native (' + $hits[0].repo_key + ')')
          } else {
            $spEntry.status = 'fallback-skills'
            $spEntry.reason = 'grok plugin install did not take; copied skills stay'
            Write-UabsWarn 'Grok: superpowers native install failed - copied skills stay'
          }
        }
        if ($spEntry.native -and -not (& $grokOn)) { [void](Invoke-UabsNative $grokExe @('plugin','enable','superpowers')) }
        if ($spEntry.native) {
          # Keep the copies. Grok chats and slash commands load
          # ~/.grok/skills/<name>/SKILL.md. Dedupe left that path missing, and
          # the TUI reports the skill as failed with no reason
          # (verification-before-completion, systematic-debugging, ...).
          Write-UabsOk 'Grok: superpowers copies stay under ~/.grok/skills (TUI loads that path; plugin path is opaque)'
        }
      }

      'Hermes' {
        $hermesExe = Get-UabsHermesExecutable
        if (-not $hermesExe -or -not (Test-Path -LiteralPath $hermesExe -PathType Leaf)) {
          $hc = Get-Command hermes -EA SilentlyContinue
          if ($hc) { $hermesExe = $hc.Source } else { $hermesExe = $null }
        }
        if (-not $hermesExe) {
          foreach ($pluginId in @('canonical-skills', 'ponytail')) {
            $pstate.plugins[$pluginId] = New-UabsPluginStateEntry -Status 'fallback-skills' -Reason 'hermes CLI not found; copied skills stay'
          }
          Write-UabsWarn 'Hermes CLI not found - plugins stay as copied skills'
          break
        }
        $gitCmd = Get-Command git -EA SilentlyContinue
        $hermesDesktop = Get-Process -Name 'Hermes','Hermes Agent' -ErrorAction SilentlyContinue
        $gatewayWasRunning = $false
        # Never inherited: only this run's own answer below may set it.
        Remove-Item -Path Env:UABS_HERMES_GATEWAY_LIVE -ErrorAction SilentlyContinue
        if (-not $hermesDesktop) {
          $gatewayStatus = Get-UabsNativeOutput -Exe $hermesExe -CmdArgs @('gateway', 'status')
          $gatewayWasRunning = $gatewayStatus -match '(?i)running' -and $gatewayStatus -notmatch '(?i)not running'
          $script:UabsHermesGatewayChecked = $true
          # Children that would ask again (migrator, skill scope) reuse this run's answer.
          $env:UABS_HERMES_GATEWAY_LIVE = if ($gatewayWasRunning) { '1' } else { '0' }
        }
        $script:UabsHermesLive = [bool]($hermesDesktop -or $gatewayWasRunning)
        if ($script:UabsHermesLive) {
          # Keep active sessions alive without incurring ~20s CLI subprocess overhead;
          # read the installed plugins directory and config.yaml when $providerHome is known,
          # falling back to `plugins list` in isolated mocks without $providerHome.
          $hermesCfgText = ''
          $hasPluginsDir = $providerHome -and (Test-Path -LiteralPath (Join-Path $providerHome 'plugins') -PathType Container)
          $hermesCfgPath = if ($providerHome) { Join-Path $providerHome 'config.yaml' } else { '' }
          if ($hermesCfgPath -and (Test-Path -LiteralPath $hermesCfgPath -PathType Leaf)) {
            try { $hermesCfgText = [IO.File]::ReadAllText($hermesCfgPath) } catch { }
          }
          $listed = if (-not $hasPluginsDir -and -not $hermesCfgText) { Get-UabsNativeOutput -Exe $hermesExe -CmdArgs @('plugins', 'list') } else { '' }
          foreach ($pluginId in @('canonical-skills', 'ponytail')) {
            $entry = New-UabsPluginStateEntry -Status 'deferred-live-gateway' -Reason 'Hermes is running; existing plugins and copied skills stay'
            $hasDir = $providerHome -and (Test-Path -LiteralPath (Join-Path $providerHome ('plugins\' + $pluginId)) -PathType Container)
            $hasCfg = $hermesCfgText -match ('(?m)\b' + [regex]::Escape($pluginId) + '\b')
            $hasListed = $listed -match ('(?m)\b' + [regex]::Escape($pluginId) + '\b')
            $entry.native = [bool]($hasDir -or $hasCfg -or $hasListed)
            $pstate.plugins[$pluginId] = $entry
          }
          Write-UabsWarn 'Hermes is running; native plugin refresh deferred without closing any app. Existing plugins and copied skills remain usable.'
          break
        }
        # The scanner refuses both bundled plugins (false-positive 'traversal'
        # findings; --force does not override), so it is paused right before the
        # first install or update. When both are current the config is not touched.
        $pauseHermesScan = {
          if ($pstate.scan_on_install_fix) { return }
          $pstate.scan_on_install_fix = Set-UabsHermesPluginScanOff -ConfigPath (Join-Path $providerHome 'config.yaml')
          if ($pstate.scan_on_install_fix -eq 'failed') { throw 'Hermes plugin scanner override failed' }
        }
        # Hermes loads the bundle's canonical-skills plugin instead of the
        # superpowers plugin twins (lesson 20261211-171000-quality-hermes-small):
        # the small default model loads plugin copies over the profile's own
        # installed skills. canonical-skills registers no skills; it only
        # injects the first-turn skill check naming the profile's own index.
        # Read each profile's config.yaml in one Python pass so already-settled
        # profiles skip the ~10 s per-call Hermes CLI startup.
        $hermesManaged = @(Get-UabsHermesManagedProfiles -HermesHome $providerHome -SoulFile (Join-Path $PackRoot '2-PREAMBLES\SOUL.md') -RequireSkills)
        $hermesPluginCfg = @{}
        $hpPy = $null
        try { $hpPy = Get-UabsPythonExecutable } catch { }
        if ($hpPy) {
          $hpSpecs = @(@{ name = 'default'; dir = $providerHome }) + @($hermesManaged | ForEach-Object { @{ name = $_.Name; dir = $_.FullName } })
          $hpJson = ConvertTo-Json -InputObject $hpSpecs -Compress
          $hpB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($hpJson))
          # Base64 payload + single-quoted Python avoids PS 5.1 stripping double quotes from native argv.
          $hpCode = "import base64,json,os,sys; " +
            "specs=json.loads(base64.b64decode(sys.argv[1]).decode('utf-8')); " +
            "import yaml; " +
            "out={}; " +
            "[out.__setitem__(s['name'], (lambda p: (lambda d: {'ok':True,'enabled':[str(x) for x in ((d.get('plugins') or {}).get('enabled') or [])],'disabled':[str(x) for x in ((d.get('plugins') or {}).get('disabled') or [])]})(yaml.safe_load(open(p,encoding='utf-8')) or {}) if os.path.isfile(p) else {'ok':False})(os.path.join(s['dir'],'config.yaml'))) for s in specs]; " +
            "print(json.dumps(out))"
          $hpOut = Get-UabsNativeStdout -Exe $hpPy -CmdArgs @('-c', $hpCode, $hpB64)
          $hpLine = @($hpOut | Where-Object { ([string]$_).TrimStart().StartsWith('{') }) | Select-Object -Last 1
          if ($hpLine) {
            try {
              $hpObj = $hpLine | ConvertFrom-Json
              foreach ($prop in @($hpObj.PSObject.Properties)) { $hermesPluginCfg[$prop.Name] = $prop.Value }
            } catch { $hermesPluginCfg = @{} }
          }
        }
        $needSuperpowersDisable = {
          param([string]$ProfName, [string]$ProfDir)
          $st = $hermesPluginCfg[$ProfName]
          if (-not $st -or -not $st.ok) { return $true }
          $en = @($st.enabled)
          $dis = @($st.disabled)
          if (($en -contains 'superpowers') -or ($en -contains 'superpowers/.hermes-plugin')) { return $true }
          if ((Test-Path -LiteralPath (Join-Path $ProfDir 'plugins\superpowers')) -and -not (($dis -contains 'superpowers') -or ($dis -contains 'superpowers/.hermes-plugin'))) { return $true }
          return $false
        }
        $skippedSpDisable = 0
        if (& $needSuperpowersDisable 'default' $providerHome) {
          [void](Invoke-UabsNative $hermesExe @('plugins', 'disable', 'superpowers'))
        } else { $skippedSpDisable++ }
        foreach ($pf in $hermesManaged) {
          if (& $needSuperpowersDisable $pf.Name $pf.FullName) {
            [void](Invoke-UabsNative $hermesExe @('-p', $pf.Name, 'plugins', 'disable', 'superpowers'))
          } else { $skippedSpDisable++ }
        }
        if ($skippedSpDisable) {
          Write-UabsOk ("Hermes: superpowers already disabled across {0} profile(s)" -f $skippedSpDisable)
        }
        $newInstalls = 0
        try {
          foreach ($pluginId in @('canonical-skills', 'ponytail')) {
          $hEntry = New-UabsPluginStateEntry
          $pstate.plugins[$pluginId] = $hEntry
          # Offline bridge: Hermes rejects plain local paths, so stage the
          # bundled tree as a local git repo and hand Hermes a file:/// URL.
          $pluginStage = Join-Path $env:LOCALAPPDATA ('Ultimate-AI-Starter-Bundle\hermes-plugin-src\' + $pluginId)
          # The stage is a copy of the bundled plugin, nothing else: a file an older
          # release shipped must leave it, or the bridge keeps serving it to Hermes.
          Copy-UabsRobo -From (Join-Path $plugins $pluginId) -To $pluginStage -MirrorExceptGit
          # Hermes loads a plugin from plugin.yaml or .hermes-plugin/plugin.yaml.
          # Only write a fallback .hermes-plugin/plugin.yaml when the plugin ships neither.
          $rootHermesManifest = Join-Path $pluginStage 'plugin.yaml'
          $hermesManifest = Join-Path $pluginStage '.hermes-plugin\plugin.yaml'
          if (-not (Test-Path -LiteralPath $rootHermesManifest -PathType Leaf) -and -not (Test-Path -LiteralPath $hermesManifest -PathType Leaf)) {
            New-Item -ItemType Directory -Force -Path (Split-Path $hermesManifest) | Out-Null
            $pluginVersion = if ($pluginId -eq 'superpowers') { '7.0.0' } else { '5.3.3' }
            @(
              "name: $pluginId",
              "version: $pluginVersion",
              "description: Bundled $pluginId skills for Hermes Agent"
            ) | Set-Content -LiteralPath $hermesManifest -Encoding utf8
            Write-UabsOk ("Hermes: wrote .hermes-plugin/plugin.yaml for $pluginId")
          }
          if (-not (Test-Path -LiteralPath (Join-Path $pluginStage '.git') -PathType Container)) {
            if (-not $gitCmd) {
              $hEntry.status = 'fallback-skills'
              $hEntry.reason = 'git not found - cannot build the local git bridge Hermes requires; copied skills stay'
              Write-UabsWarn ('Hermes: git missing - cannot stage ' + $pluginId + ' as a git repo; copied skills stay')
              continue
            }
            $bridgeStripped = @(Remove-UabsHermesForeignHarnessDirs -PluginRoot $pluginStage)
            if ($bridgeStripped.Count) {
              Write-UabsOk ('Hermes: ' + $pluginId + ' bridge dropped foreign manifests: ' + ($bridgeStripped -join ', '))
            }
            [void](Invoke-UabsNative 'git' @('-C', $pluginStage, 'init'))
            [void](Invoke-UabsNative 'git' @('-C', $pluginStage, 'add', '-A'))
            if (-not (Invoke-UabsNative 'git' @('-C', $pluginStage, '-c', 'user.email=bundle@local', '-c', 'user.name=bundle', 'commit', '-m', 'bundled pin'))) {
              $hEntry.status = 'fallback-skills'
              $hEntry.reason = 'git init/commit of the offline plugin bridge failed; copied skills stay'
              Write-UabsWarn ('Hermes: git commit failed for ' + $pluginStage + ' - copied skills stay')
              continue
            }
          } else {
            # Bridge exists: commit if the bundle changed (a no-op when nothing
            # did). The copy above puts the other harness manifests back; strip
            # them before the dirty check so the deletion is part of the commit.
            $bridgeStripped = @(Remove-UabsHermesForeignHarnessDirs -PluginRoot $pluginStage)
            if ($bridgeStripped.Count) {
              Write-UabsOk ('Hermes: ' + $pluginId + ' bridge dropped foreign manifests: ' + ($bridgeStripped -join ', '))
            }
            $dirty = Get-UabsNativeOutput -Exe 'git' -CmdArgs @('-C', $pluginStage, 'status', '--porcelain')
            if ($dirty -and $dirty.Trim()) {
              [void](Invoke-UabsNative 'git' @('-C', $pluginStage, 'add', '-A'))
              [void](Invoke-UabsNative 'git' @('-C', $pluginStage, '-c', 'user.email=bundle@local', '-c', 'user.name=bundle', 'commit', '-m', 'bundled pin refresh'))
            }
          }
          $fileUrl = 'file:///' + ($pluginStage -replace '\\', '/')
          # Hermes keeps an installed plugin as a clone of this bridge. When
          # that clone already sits on the bridge's commit there is nothing to
          # update, and each Hermes CLI start costs about 10 s (list, update,
          # list: over a minute for the two plugins on every install). Anything
          # else - no clone, another origin, another commit, git unreadable -
          # takes the official CLI route below.
          $pluginClone = Join-Path $providerHome ('plugins\' + $pluginId)
          $pluginCurrent = $false
          if ($gitCmd -and (Test-Path -LiteralPath (Join-Path $pluginClone '.git'))) {
            $bridgeHead = ([string](Get-UabsNativeStdout -Exe 'git' -CmdArgs @('-C', $pluginStage, 'rev-parse', 'HEAD') | Select-Object -First 1)).Trim()
            $cloneHead = ([string](Get-UabsNativeStdout -Exe 'git' -CmdArgs @('-C', $pluginClone, 'rev-parse', 'HEAD') | Select-Object -First 1)).Trim()
            $cloneOrigin = ([string](Get-UabsNativeStdout -Exe 'git' -CmdArgs @('-C', $pluginClone, 'remote', 'get-url', 'origin') | Select-Object -First 1)).Trim()
            $pluginCurrent = ($bridgeHead -match '^[0-9a-f]{40,64}$') -and ($cloneHead -eq $bridgeHead) -and
              ($cloneOrigin.TrimEnd('/') -ieq $fileUrl.TrimEnd('/'))
          }
          # `hermes plugins list` truncates long names in its table
          # (canonical-skil...), so match the full id or its visible prefix.
          $matchPlugin = {
            param($text)
            if (-not $text) { $false }
            elseif ($text -match [regex]::Escape($pluginId)) { $true }
            elseif ($pluginId.Length -gt 13) { $text -match [regex]::Escape($pluginId.Substring(0, 13)) }
            else { $false }
          }
          if ($pluginCurrent) {
            $hEntry.native = $true
            $hEntry.status = 'already-native'
            Write-UabsOk ('Hermes: ' + $pluginId + ' already current (' + $bridgeHead.Substring(0, 7) + ')')
            $listed = $pluginId
          } else {
            $listed = Get-UabsNativeOutput -Exe $hermesExe -CmdArgs @('plugins', 'list')
          }
          if (-not $pluginCurrent) { & $pauseHermesScan }
          if ($pluginCurrent) {
          } elseif (& $matchPlugin $listed) {
            $updated = Invoke-UabsNative $hermesExe @('plugins','update',$pluginId)
            if (-not $updated) {
              # V7 local file URLs can point at the retired state root. Replace
              # that official registration with the stable bridge.
              [void](Invoke-UabsNative $hermesExe @('plugins','remove',$pluginId))
              $updated = Invoke-UabsNative $hermesExe @('plugins','install',$fileUrl,'--enable')
            }
            $listed = Get-UabsNativeOutput -Exe $hermesExe -CmdArgs @('plugins','list')
            if ($updated -and (& $matchPlugin $listed)) {
              $newInstalls++
              $hEntry.native = $true
              $hEntry.status = 'updated-official-cli'
              Write-UabsOk ('Hermes: ' + $pluginId + ' installed/updated')
            } else {
              $hEntry.status = 'fallback-skills'
              $hEntry.reason = 'official Hermes update/reinstall failed; copied skills stay'
            }
          } else {
            Write-Host ('  hermes plugins install "' + $fileUrl + '" --enable')
            [void](Invoke-UabsNative $hermesExe @('plugins', 'install', $fileUrl, '--enable'))
            $listed = Get-UabsNativeOutput -Exe $hermesExe -CmdArgs @('plugins', 'list')
            if (& $matchPlugin $listed) {
              $hEntry.native = $true
              $hEntry.status = 'installed'
              $newInstalls++
              Write-UabsOk ('Hermes: ' + $pluginId + ' installed native')
            } else {
              $hEntry.status = 'fallback-skills'
              $hEntry.reason = 'hermes plugins install did not take; copied skills stay'
              Write-UabsWarn ('Hermes: ' + $pluginId + ' native install failed - copied skills stay')
            }
          }
            if ($hEntry.native) {
            $installedPlugin = Join-Path $providerHome ('plugins\' + $pluginId)
            $liveStripped = @(Remove-UabsHermesForeignHarnessDirs -PluginRoot $installedPlugin)
            if ($liveStripped.Count) {
              Write-UabsOk ('Hermes: installed ' + $pluginId + ' dropped foreign manifests: ' + ($liveStripped -join ', '))
            }
            # Keep the copies. Hermes derives /skill-name slash commands and
            # desktop autofill from the skills dir (scan_skill_commands scans
            # SKILLS_DIR, not plugin registrations). Dedupe left that path
            # missing and /using-superpowers etc. stopped autocompleting -
            # same failure class as Grok's TUI (v7.7.5).
              Write-UabsOk ('Hermes: ' + $pluginId + ' copies stay under ' + $skillsDir + ' (slash commands load that path; plugin path is opaque)')
            }
          }
        # Enable canonical-skills in every managed profile. A profile with
        # its own plugins folder (minecraft) cannot see the default home's
        # plugin payload, so junction it in first when missing.
        $skippedCanonEnable = 0
        foreach ($pf in $hermesManaged) {
          $pfPlugins = Join-Path $pf.FullName 'plugins'
          $pfLink = Join-Path $pfPlugins 'canonical-skills'
          $defaultPlugin = Join-Path $providerHome 'plugins\canonical-skills'
          if ((Test-Path -LiteralPath $pfPlugins -PathType Container) -and -not (Test-Path -LiteralPath $pfLink) -and (Test-Path -LiteralPath $defaultPlugin -PathType Container)) {
            try { [void](Invoke-UabsNative 'cmd.exe' @('/c', 'mklink', '/J', $pfLink, $defaultPlugin)) } catch { Write-UabsWarn ("Hermes profile {0}: canonical-skills junction failed: {1}" -f $pf.Name, $_.Exception.Message) }
          }
          $st = $hermesPluginCfg[$pf.Name]
          if (-not $st -or -not $st.ok -or (@($st.enabled) -notcontains 'canonical-skills')) {
            [void](Invoke-UabsNative $hermesExe @('-p', $pf.Name, 'plugins', 'enable', 'canonical-skills'))
          } else {
            $skippedCanonEnable++
          }
        }
        if ($skippedCanonEnable) {
          Write-UabsOk ("Hermes: canonical-skills already enabled across {0} managed profile(s)" -f $skippedCanonEnable)
        }
        # Earlier releases linked the plugin into every profile. One the bundle does not manage
        # has no using-superpowers skill, so all it did there was log a warning at each start.
        # Only our own link goes; its target is the default home's plugin and stays.
        $managedNames = @($hermesManaged | ForEach-Object { $_.Name })
        foreach ($pf in @(Get-ChildItem -LiteralPath (Join-Path $providerHome 'profiles') -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -notin $managedNames })) {
          $strayLink = Get-Item -LiteralPath (Join-Path $pf.FullName 'plugins\canonical-skills') -Force -ErrorAction SilentlyContinue
          if (-not $strayLink -or $strayLink.LinkType -ne 'Junction') { continue }
          if (Test-Path -LiteralPath (Join-Path $pf.FullName 'skills\using-superpowers\SKILL.md') -PathType Leaf) { continue }
          try {
            [void](Invoke-UabsNative $hermesExe @('-p', $pf.Name, 'plugins', 'disable', 'canonical-skills'))
            [IO.Directory]::Delete($strayLink.FullName)
            Write-UabsOk ("Hermes profile {0}: removed the unused canonical-skills link" -f $pf.Name)
          } catch { Write-UabsWarn ("Hermes profile {0}: canonical-skills link stays: {1}" -f $pf.Name, $_.Exception.Message) }
        }
        } finally {
          # Restore the operator's scanner setting; running Hermes was deferred above.
          if ($pstate.scan_on_install_fix -and $pstate.scan_on_install_fix -ne 'failed') {
            $pstate.scan_on_install_restore = Restore-UabsHermesPluginScan `
              -ConfigPath (Join-Path $providerHome 'config.yaml') `
              -State $pstate.scan_on_install_fix
          }
        }
      }

      'Codex' {
        if (-not $WithCodexNativePlugins) {
          $codexCfg = Join-Path $providerHome 'config.toml'
          if (Test-Path -LiteralPath $codexCfg -PathType Leaf) {
            $toml = [IO.File]::ReadAllText($codexCfg)
            $updated = [regex]::Replace(
              $toml,
              '(?ms)(^\[plugins\."superpowers@superpowers-dev"\][^\r\n]*\r?\n(?:(?!^\[).)*?^[ \t]*enabled[ \t]*=[ \t]*)true\b',
              '${1}false'
            )
            if ($updated -cne $toml) {
              Copy-Item -LiteralPath $codexCfg -Destination ($codexCfg + '.bak-plugin-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff')) -Force
              [IO.File]::WriteAllText($codexCfg, $updated, (New-Object System.Text.UTF8Encoding $false))
              Write-UabsOk 'Codex: disabled superpowers@superpowers-dev plugin (canonical skills in ~/.agents/skills stay active)'
            }
          }
          foreach ($pluginId in @('superpowers','ponytail')) {
            $pstate.plugins[$pluginId] = New-UabsPluginStateEntry -Status 'canonical-only' -Reason 'canonical skills active in ~/.agents/skills; pass -WithCodexNativePlugins to opt in'
          }
          Write-UabsOk 'Codex: canonical-only skill routing active (zero plugin duplicates)'
          break
        }

        $codexCli = Get-UabsCodexCli
        if (-not $codexCli) {
          foreach ($pluginId in @('superpowers','ponytail')) {
            $pstate.plugins[$pluginId] = New-UabsPluginStateEntry -Reason 'codex CLI not found; copied skills stay'
          }
          Write-UabsWarn 'Codex CLI not found - plugins stay as copied skills'
          break
        }

        # `codex plugin list --json` refuses to answer AT ALL when any one
        # configured marketplace snapshot is unloadable -- including a
        # marketplace that has nothing to do with the plugin being checked.
        # An empty inventory then reads as "the native install failed", the
        # dedupe below never runs, and the copied skills stay in the index
        # alongside the plugin's own. Measured on this machine: a stale
        # headroom-marketplace snapshot cost 20 duplicate skill entries.
        # Codex's config.toml is the registry the CLI renders, so fall back
        # to it rather than treating an unreadable inventory as empty.
        $script:UabsCodexInventoryDegraded = $false
        function Get-UabsCodexInstalledPluginIds {
          $raw = Get-UabsNativeOutput -Exe $codexCli.Source -CmdArgs @('plugin','list','--json')
          $ids = @()
          try { $ids = @((($raw | ConvertFrom-Json).installed) | ForEach-Object { [string]$_.pluginId }) } catch { }
          if ($ids.Count) { return $ids }
          $fallback = @(Get-UabsCodexEnabledPluginIds -CodexHome $providerHome)
          if ($fallback.Count -and -not $script:UabsCodexInventoryDegraded) {
            $script:UabsCodexInventoryDegraded = $true
            Write-UabsWarn ('Codex: `plugin list --json` returned nothing usable; read ' +
              $fallback.Count + ' plugin(s) from config.toml instead. Repair it with: codex plugin marketplace upgrade <name>')
          }
          return $fallback
        }

        # Retire the manually-written V7 marketplace through Codex's official
        # lifecycle so later upgrades are owned by Codex, not stale TOML.
        $ids = @(Get-UabsCodexInstalledPluginIds)
        foreach ($legacyId in @('completeness-gate@ultimate-bundle','superpowers@ultimate-bundle')) {
          if ($ids -contains $legacyId) {
            [void](Invoke-UabsNative $codexCli.Source @('plugin','remove',$legacyId,'--json'))
            Write-UabsOk ('Codex: removed legacy manual plugin ' + $legacyId)
          }
        }
        $marketRaw = Get-UabsNativeOutput -Exe $codexCli.Source -CmdArgs @('plugin','marketplace','list','--json')
        if ($marketRaw -match '"name"\s*:\s*"ultimate-bundle"') {
          [void](Invoke-UabsNative $codexCli.Source @('plugin','marketplace','remove','ultimate-bundle','--json'))
          Write-UabsOk 'Codex: removed legacy manual ultimate-bundle marketplace'
        }
        foreach ($legacyMarketplace in @(
          (Join-Path $env:LOCALAPPDATA ('Skyrim-AI-' + 'V5\codex-marketplace')),
          (Join-Path (Get-UabsStateRoot) 'codex-marketplace')
        )) {
          $legacyManifest = Join-Path $legacyMarketplace '.claude-plugin\marketplace.json'
          if ((Test-Path -LiteralPath $legacyManifest -PathType Leaf) -and
              ([IO.File]::ReadAllText($legacyManifest) -match '"name"\s*:\s*"ultimate-bundle"')) {
            Remove-Item -LiteralPath $legacyMarketplace -Recurse -Force
            Write-UabsOk ('Codex: removed legacy owned marketplace tree ' + $legacyMarketplace)
          }
        }

        foreach ($pluginId in @('superpowers','ponytail')) {
          $entry = New-UabsPluginStateEntry
          $pstate.plugins[$pluginId] = $entry
          $srcRoot = Join-Path $plugins $pluginId
          $upstreamUrl = @{
            superpowers = 'https://github.com/obra/superpowers.git'
            ponytail    = 'https://github.com/DietrichGebert/ponytail.git'
          }[$pluginId]
          # The bundle's own superpowers text lives only in the bundled tree, so that one never comes from upstream.
          $preferOnline = ($Mode -ne 'BundledOnly') -and $upstreamUrl -and $pluginId -ne 'superpowers'
          $marketName = Get-UabsClaudeMarketplaceName -PluginRoot $srcRoot
          if (-not $marketName) {
            $entry.reason = 'bundled marketplace manifest missing; copied skills stay'
            continue
          }
          $marketRaw = Get-UabsNativeOutput -Exe $codexCli.Source -CmdArgs @('plugin','marketplace','list','--json')
          $marketEntry = $null
          try {
            $marketDoc = $marketRaw | ConvertFrom-Json
            $marketEntry = @($marketDoc.marketplaces | Where-Object { $_.name -eq $marketName } | Select-Object -First 1)
            if ($marketEntry.Count) { $marketEntry = $marketEntry[0] } else { $marketEntry = $null }
          } catch { }
          if ($marketEntry -and $pluginId -eq 'superpowers' -and $marketEntry.marketplaceSource.sourceType -eq 'git') {
            if (@(Get-UabsCodexInstalledPluginIds) -contains ($pluginId + '@' + $marketName)) {
              [void](Invoke-UabsNative $codexCli.Source @('plugin','remove',($pluginId + '@' + $marketName),'--json'))
            }
            [void](Invoke-UabsNative $codexCli.Source @('plugin','marketplace','remove',$marketName,'--json'))
            $marketEntry = $null
          }
          # V8.0.0's offline bridge was valid but deliberately had no remote,
          # so Codex correctly disabled Marketplace -> Upgrade. Online modes
          # migrate only our owned bridge to the upstream Git marketplace;
          # BundledOnly and failed network attempts keep the offline source.
          if ($marketEntry -and $preferOnline -and
              $marketEntry.marketplaceSource.sourceType -ne 'git' -and
              $marketEntry.root -and (Test-UabsPathWithin $marketEntry.root (Get-UabsStateRoot))) {
            $oldRoot = [string]$marketEntry.root
            $oldNativeId = $pluginId + '@' + $marketName
            if (@(Get-UabsCodexInstalledPluginIds) -contains $oldNativeId) {
              [void](Invoke-UabsNative $codexCli.Source @('plugin','remove',$oldNativeId,'--json'))
            }
            $removed = Invoke-UabsNative $codexCli.Source @('plugin','marketplace','remove',$marketName,'--json')
            $migrated = $false
            if ($removed) {
              $migrated = Invoke-UabsNative $codexCli.Source @('plugin','marketplace','add',$upstreamUrl,'--json')
            }
            if ($migrated) {
              $marketRaw = Get-UabsNativeOutput -Exe $codexCli.Source -CmdArgs @('plugin','marketplace','list','--json')
              try {
                $marketDoc = $marketRaw | ConvertFrom-Json
                $marketEntry = @($marketDoc.marketplaces | Where-Object { $_.name -eq $marketName } | Select-Object -First 1)[0]
              } catch { $marketEntry = $null }
              if (Test-Path -LiteralPath $oldRoot -PathType Container) {
                Remove-Item -LiteralPath $oldRoot -Recurse -Force
              }
              Write-UabsOk ('Codex: migrated ' + $marketName + ' to its upgradeable upstream Git marketplace')
            } else {
              [void](Invoke-UabsNative $codexCli.Source @('plugin','marketplace','add',$oldRoot,'--json'))
              $marketEntry = [pscustomobject]@{ root = $oldRoot; marketplaceSource = [pscustomobject]@{ sourceType = 'local' } }
              Write-UabsWarn ('Codex: upstream marketplace unavailable for ' + $marketName + '; kept the bundled offline source')
            }
          }
          if ($marketEntry) {
            if ($marketEntry.marketplaceSource.sourceType -eq 'git') {
              [void](Invoke-UabsNative $codexCli.Source @('plugin','marketplace','upgrade',$marketName,'--json'))
            } elseif ($marketEntry.root -and (Test-UabsPathWithin $marketEntry.root (Get-UabsStateRoot)) -and
                      (Test-Path -LiteralPath (Join-Path $marketEntry.root '.git') -PathType Container)) {
              # This is the owned offline marketplace. Refresh its tracked tree
              # in place, then the official plugin remove/add below refreshes
              # Codex's cache. `marketplace upgrade` is Git-remote-only and
              # prints a false error for a local source.
              $gitExe = Get-Command git -ErrorAction SilentlyContinue
              if (-not $gitExe) { $entry.reason = 'git missing; cannot refresh local Codex marketplace'; continue }
              [void](Invoke-UabsNative $gitExe.Source @('-C',$marketEntry.root,'rm','-r','-f','--ignore-unmatch','.'))
              Copy-UabsRobo -From $srcRoot -To $marketEntry.root
              $agentMarket = Join-Path $marketEntry.root '.agents\plugins\marketplace.json'
              if (Test-Path -LiteralPath $agentMarket -PathType Leaf) {
                $agentDoc = [IO.File]::ReadAllText($agentMarket) | ConvertFrom-Json
                foreach ($agentPlugin in @($agentDoc.plugins | Where-Object { $_.name -eq $pluginId })) {
                  $agentPlugin.source = [pscustomobject]@{ source = 'url'; url = './' }
                }
                [IO.File]::WriteAllText($agentMarket, (($agentDoc | ConvertTo-Json -Depth 20) + "`n"), (New-Object Text.UTF8Encoding $false))
              }
              [void](Invoke-UabsNative $gitExe.Source @('-C',$marketEntry.root,'add','-A'))
              $dirty = Get-UabsNativeOutput -Exe $gitExe.Source -CmdArgs @('-C',$marketEntry.root,'status','--porcelain')
              if ($dirty -and $dirty.Trim()) {
                [void](Invoke-UabsNative $gitExe.Source @('-C',$marketEntry.root,'-c','user.email=bundle@local','-c','user.name=bundle','commit','-m','bundled plugin pin refresh'))
              }
              Write-UabsOk ('Codex: refreshed owned local marketplace ' + $marketName)
            } else {
              Write-UabsWarn ('Codex: marketplace ' + $marketName + ' is local but not bundle-owned; preserved without upgrade')
            }
          } else {
            # Codex installs marketplace entries by Git-cloning their source,
            # even when the marketplace itself was added from a local path.
            # Release ZIPs contain no .git directory, so build a small owned
            # local repo and make the Agent Plugins manifest point at itself.
            if ($preferOnline -and (Invoke-UabsNative $codexCli.Source @('plugin','marketplace','add',$upstreamUrl,'--json'))) {
              Write-UabsOk ('Codex: added upgradeable upstream marketplace ' + $marketName)
            } else {
            $gitExe = Get-Command git -ErrorAction SilentlyContinue
            if (-not $gitExe) {
              $entry.reason = 'git missing; official Codex plugin install needs a Git source; copied skills stay'
              continue
            }
            $codexSource = Join-Path (Get-UabsStateRoot) ('codex-plugin-src\' + $pluginId)
            if (Test-Path -LiteralPath $codexSource -PathType Container) {
              Remove-Item -LiteralPath $codexSource -Recurse -Force
            }
            Copy-UabsRobo -From $srcRoot -To $codexSource
            $agentMarket = Join-Path $codexSource '.agents\plugins\marketplace.json'
            if (Test-Path -LiteralPath $agentMarket -PathType Leaf) {
              $agentDoc = [IO.File]::ReadAllText($agentMarket) | ConvertFrom-Json
              foreach ($agentPlugin in @($agentDoc.plugins | Where-Object { $_.name -eq $pluginId })) {
                $agentPlugin.source = [pscustomobject]@{ source = 'url'; url = './' }
              }
              [IO.File]::WriteAllText($agentMarket, (($agentDoc | ConvertTo-Json -Depth 20) + "`n"), (New-Object Text.UTF8Encoding $false))
            }
            [void](Invoke-UabsNative $gitExe.Source @('-C',$codexSource,'init'))
            [void](Invoke-UabsNative $gitExe.Source @('-C',$codexSource,'add','-A'))
            if (-not (Invoke-UabsNative $gitExe.Source @('-C',$codexSource,'-c','user.email=bundle@local','-c','user.name=bundle','commit','-m','bundled plugin pin'))) {
              $entry.reason = 'failed to commit the local Codex plugin source; copied skills stay'
              continue
            }
            if (-not (Invoke-UabsNative $codexCli.Source @('plugin','marketplace','add',$codexSource,'--json'))) {
              $entry.reason = 'official marketplace add failed; copied skills stay'
              continue
            }
            }
          }
          $nativeId = $pluginId + '@' + $marketName
          $ids = @(Get-UabsCodexInstalledPluginIds)
          if ($ids -contains $nativeId) {
            [void](Invoke-UabsNative $codexCli.Source @('plugin','remove',$nativeId,'--json'))
          }
          if (Invoke-UabsNative $codexCli.Source @('plugin','add',$nativeId,'--json')) {
            $ids = @(Get-UabsCodexInstalledPluginIds)
          }
          if ($ids -contains $nativeId) {
            $entry.native = $true
            $entry.status = 'installed-official-cli'
            Write-UabsOk ('Codex: installed/updated through official CLI: ' + $nativeId)
            Invoke-UabsSkillDedupe -Provider 'Codex' -PluginId $pluginId -SkillsDir $skillsDir -StateEntry $entry
          } else {
            $entry.status = 'fallback-skills'
            $entry.reason = 'official plugin add did not appear in inventory; copied skills stay'
            Write-UabsWarn ('Codex: ' + $pluginId + ' native install failed - copied skills stay')
          }
        }

      }

      'Claude' {
        # Native install via Claude's own plugin CLI when it is on PATH.
        #
        # Both bundled plugins already ship a Claude marketplace of their own
        # (BUNDLED-TOOLS\plugins\<id>\.claude-plugin\marketplace.json, each
        # with source "./"), so the marketplace name comes from that file
        # rather than a hardcoded string - superpowers publishes itself as
        # 'superpowers-dev', ponytail as 'ponytail'.
        #
        # What this deliberately does NOT do: hand-write
        # plugins\cache\<marketplace>\<plugin> plus the matching
        # .install-manifests entry. That manifest is a per-file SHA256
        # integrity map, and forging one means reimplementing Claude Code's
        # own verification against a format we cannot test here. Kimi's
        # registry was safe to write because the shipped CLI re-derives every
        # record from disk on load; this one is not. Without the CLI the
        # copied skills stay, which is a working fallback.
        $claudeCli = Get-Command claude -ErrorAction SilentlyContinue
        foreach ($pluginId in @('superpowers', 'ponytail')) {
          $cEntry = New-UabsPluginStateEntry
          $pstate.plugins[$pluginId] = $cEntry
          $srcRoot = Join-Path $plugins $pluginId
          $mkName = Get-UabsClaudeMarketplaceName -PluginRoot $srcRoot
          # Claude leaves the cache folder behind after an uninstall; its registry says what is installed.
          $claudeRegistry = Join-Path $providerHome 'plugins\installed_plugins.json'
          $claudeHas = { (Test-Path -LiteralPath $claudeRegistry -PathType Leaf) -and
            [IO.File]::ReadAllText($claudeRegistry).Contains('"' + $pluginId + '@' + $mkName + '"') }
          $cacheHit = $false
          # Read before any CLI call: an install or uninstall drops the switch.
          $claudeWasOff = $mkName -and (Test-UabsClaudePluginOff -ClaudeHome $providerHome -NativeId ($pluginId + '@' + $mkName))
          if ($mkName) {
            $cachePath = Join-Path $providerHome ('plugins\cache\' + $mkName + '\' + $pluginId)
            $cacheHit = (Test-Path -LiteralPath $cachePath -PathType Container) -and (& $claudeHas)
          }
          if ($pluginId -eq 'superpowers' -and $mkName) {
            $nativeId = $pluginId + '@' + $mkName
            $choice = Get-UabsSuperpowersChoice -Provider 'Claude' -On ((& $claudeHas) -and -not $claudeWasOff) -Gone (-not (& $claudeHas) -and -not $claudeWasOff)
            if ($choice -eq 'switch-off') {
              $claudeWasOff = Set-UabsClaudePluginOff -ClaudeHome $providerHome -NativeId $nativeId
              if ($claudeWasOff) { Write-UabsOk ('Claude: superpowers plugin switched off, its skills are plain copies (undo: claude plugin enable ' + $nativeId + ')') }
              else { Write-UabsWarn ('Claude: the superpowers plugin could not be switched off; run: claude plugin disable ' + $nativeId) }
            } elseif ($choice -eq 'plugin') {
              $cEntry.by_user = $true
              if ($claudeWasOff -and $claudeCli) {
                if (& $claudeHas) { [void](Invoke-UabsNative $claudeCli.Source @('plugin','enable',$nativeId)) }
                $claudeWasOff = (& $claudeHas) -and (Test-UabsClaudePluginOff -ClaudeHome $providerHome -NativeId $nativeId)
              }
            } elseif (-not $claudeWasOff) {
              $cEntry.status = 'copies'
              $cEntry.reason = 'the skills are installed as copies; -WithSuperpowersPlugin loads the plugin instead'
              continue
            }
          }
          if ($cacheHit) {
            $updatedClaude = $false
            if ($claudeCli) {
              [void](Invoke-UabsNative $claudeCli.Source @('plugin','marketplace','update',$mkName))
              $updatedClaude = Invoke-UabsNative $claudeCli.Source @('plugin','update',($pluginId + '@' + $mkName),'--scope','user','--yes')
            }
            # The bundle edits its copy without changing the upstream version string, so
            # `plugin update` keeps the old cache. A cached file that differs from the
            # bundle's means a stale cache: reinstall through the official CLI.
            $reinstallFailed = $false
            if ($claudeCli) {
              $staleCache = $false
              $cacheDirs = @(Get-ChildItem -LiteralPath $cachePath -Directory -ErrorAction SilentlyContinue)
              foreach ($probe in @('hooks\session-start') + @(Get-UabsPluginOwnedSkillNames -PluginRoot $srcRoot | ForEach-Object { 'skills\' + $_ + '\SKILL.md' })) {
                $srcProbe = Join-Path $srcRoot $probe
                if (-not (Test-Path -LiteralPath $srcProbe -PathType Leaf)) { continue }
                foreach ($cd in $cacheDirs) {
                  $cacheProbe = Join-Path $cd.FullName $probe
                  if ((Test-Path -LiteralPath $cacheProbe -PathType Leaf) -and
                      (Get-FileHash -LiteralPath $cacheProbe -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $srcProbe -Algorithm SHA256).Hash) { $staleCache = $true }
                }
              }
              if ($staleCache) {
                [void](Invoke-UabsNative $claudeCli.Source @('plugin','uninstall',($pluginId + '@' + $mkName),'--scope','user','--keep-data'))
                if (Invoke-UabsNative $claudeCli.Source @('plugin','install',($pluginId + '@' + $mkName),'--scope','user')) {
                  $updatedClaude = $true
                  Write-UabsOk ('Claude: ' + $pluginId + ' cache was older than the bundle copy - reinstalled from it')
                } else {
                  $reinstallFailed = $true
                  Write-UabsWarn ('Claude: ' + $pluginId + ' cache was older than the bundle copy and the reinstall failed - its copied skills stay; rerun the installer')
                }
              }
            }
            if ($claudeWasOff -and -not (Set-UabsClaudePluginOff -ClaudeHome $providerHome -NativeId ($pluginId + '@' + $mkName))) {
              Write-UabsWarn ('Claude: ' + $pluginId + ' was switched off and the reinstall switched it on; switch it off again with: claude plugin disable ' + $pluginId + '@' + $mkName)
            }
            if ($reinstallFailed) {
              # Never record a missing plugin as native, and never dedupe the copies it would replace.
              $cEntry.native = $false
              $cEntry.status = 'reinstall-failed'
              $cEntry.reason = 'stale plugin cache: uninstall ran, install did not succeed'
              continue
            }
            if ($claudeWasOff -and $pluginId -ne 'ponytail') {
              # Claude loads nothing from a plugin that is off, so it owns no skills.
              # Ponytail's switch is its mode, which the last install step sets again.
              $cEntry.status = 'switched-off'
              $cEntry.reason = 'the plugin is switched off in Claude and was left off'
              Write-UabsOk ('Claude: ' + $pluginId + ' plugin updated and left switched off - copied skills stay')
              continue
            }
            $cEntry.native = $true
            $cEntry.status = if ($updatedClaude) { 'updated-official-cli' } else { 'already-native' }
            Write-UabsOk ('Claude: ' + $pluginId + ' native (' + $mkName + ') - deduping its copied skills')
            Invoke-UabsSkillDedupe -Provider 'Claude' -PluginId $pluginId -SkillsDir $skillsDir -StateEntry $cEntry
            continue
          }
          if (-not $mkName) {
            $cEntry.status = 'fallback-skills'
            $cEntry.reason = 'bundled tree has no .claude-plugin\marketplace.json'
            Write-UabsWarn ('Claude: ' + $pluginId + ' has no Claude marketplace in the bundle - copied skills stay')
            continue
          }
          if ($claudeWasOff -and $pluginId -ne 'ponytail') {
            $cEntry.status = 'switched-off'
            $cEntry.reason = 'the plugin is switched off in Claude and was not installed'
            Write-UabsOk ('Claude: ' + $pluginId + ' plugin is switched off and was not installed - copied skills stay')
            continue
          }
          if (-not $claudeCli) {
            $cEntry.status = 'fallback-skills'
            $cEntry.reason = 'claude CLI not on PATH; copied skills stay'
            Write-UabsWarn ('Claude: ' + $pluginId + ' not native and no claude CLI on PATH - copied skills stay. To wire it natively:')
            Write-Host ('    claude plugin marketplace add "' + $srcRoot + '"')
            Write-Host ('    claude plugin install ' + $pluginId + '@' + $mkName + ' --scope user')
            continue
          }
          try {
            $prevEap=$ErrorActionPreference; $ErrorActionPreference='Continue'
            & claude plugin marketplace add "$srcRoot" 2>&1 | Out-Null
            & claude plugin install ("$pluginId@$mkName") --scope user 2>&1 | Out-Null
            $ErrorActionPreference=$prevEap
            $cachePath = Join-Path $providerHome ('plugins\cache\' + $mkName + '\' + $pluginId)
            if ((Test-Path -LiteralPath $cachePath -PathType Container) -and (& $claudeHas)) {
              $cEntry.native = $true
              $cEntry.status = 'installed'
              Write-UabsOk ('Claude: native plugin installed - ' + $pluginId + '@' + $mkName)
              Invoke-UabsSkillDedupe -Provider 'Claude' -PluginId $pluginId -SkillsDir $skillsDir -StateEntry $cEntry
            } else {
              # The CLI returned without producing a cache entry. Do not
              # report success on an exit code alone - the cache directory
              # plus the registry entry are the proof Claude installed it.
              $cEntry.status = 'failed'
              $cEntry.reason = 'claude plugin install left no plugins\cache entry'
              Write-UabsWarn ('Claude: ' + $pluginId + ' install did not take - copied skills stay')
            }
          } catch {
            $cEntry.status = 'failed'
            $cEntry.reason = $_.Exception.Message
            Write-UabsWarn ('Claude: ' + $pluginId + ' install failed (' + $_.Exception.Message + ') - copied skills stay')
          }
        }
        # Retire the old UNREGISTERED plugins\uabs-bundled\<id> drop - dead
        # weight Claude never loaded. Move to the backup dir, never delete.
        $moved = @()
        foreach ($pluginId in @('superpowers', 'ponytail')) {
          $dead = Join-Path $providerHome ('plugins\uabs-bundled\' + $pluginId)
          if (Test-Path -LiteralPath $dead -PathType Container) {
            $mdest = Join-Path $backupRoot ('uabs-bundled-cleanup-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '\' + $pluginId)
            Copy-UabsRobo -From $dead -To $mdest
            Remove-Item -LiteralPath $dead -Recurse -Force
            $moved += $mdest
            Write-UabsOk ('Claude: moved dead drop ' + $dead + ' -> ' + $mdest)
          }
        }
        $pstate.v5_bundled_moved = $moved
      }

      'Kimi' {
        # Kimi DOES have a native plugin system. Earlier builds of this
        # installer checked for a `kimi plugin` subcommand, did not find one
        # (correctly - there is none), and concluded Kimi had no plugins at
        # all. It is driven by the in-session `/plugins` slash command, whose
        # install path writes <home>\plugins\managed\<id> plus a thin entry
        # in <home>\plugins\installed.json. Prompt mode cannot stand in for
        # the slash command (it requires a login first), so the registry is
        # written directly - safe because Kimi re-parses each plugin's
        # manifest from disk on load rather than trusting the stored record.
        #
        # This is the fix for "Kimi has the brain but ignores my addons": the
        # bundled adapter declares sessionStart.skill = using-superpowers, so
        # Superpowers bootstraps itself on every Kimi session instead of
        # sitting inert as copied skill files.
        $pstate.supported = $true
        foreach ($pluginId in @('superpowers', 'ponytail')) {
          $kEntry = New-UabsPluginStateEntry
          $pstate.plugins[$pluginId] = $kEntry
          $src = Join-Path (Join-Path $PackRoot 'BUNDLED-TOOLS\plugins') $pluginId
          $manifestDir = Join-Path $src '.kimi-plugin\plugin.json'
          $manifestRoot = Join-Path $src 'plugin.json'
          if (-not (Test-Path -LiteralPath $manifestDir) -and
              -not (Test-Path -LiteralPath $manifestRoot)) {
            # Ponytail ships no Kimi adapter today; that is not a failure,
            # its copied skills remain the delivery path.
            $kEntry.status = 'unsupported'
            $kEntry.reason = 'no Kimi plugin manifest in the bundled tree'
            Write-UabsOk ('Kimi: ' + $pluginId + ' has no Kimi adapter - copied skills stay')
            continue
          }
          $kr = Install-UabsKimiPlugin -KimiHome $providerHome -PluginId $pluginId -SourceRoot $src
          if ($kr.ok -and -not $kr.enabled -and $pluginId -ne 'ponytail') {
            # Kimi loads nothing from a plugin that is off, so it owns no skills:
            # the copies stay (or come back below), as with -SkipNativePlugins.
            # Ponytail's switch is its mode, which the last install step sets again.
            $kEntry.status = 'switched-off'
            $kEntry.reason = 'the plugin is switched off in Kimi and was left off'
            $kEntry.root = $kr.root
            Write-UabsOk ('Kimi: ' + $pluginId + ' plugin updated and left switched off - copied skills stay')
          } elseif ($kr.ok) {
            $kEntry.status = 'installed'
            $kEntry.native = $true
            $kEntry.root = $kr.root
            Write-UabsOk ('Kimi: native plugin installed - ' + $pluginId + ' (' + $kr.root + ')')
            Invoke-UabsSkillDedupe -Provider 'Kimi' -PluginId $pluginId -SkillsDir $skillsDir -StateEntry $kEntry
          } else {
            $kEntry.status = 'failed'
            $kEntry.reason = $kr.reason
            Write-UabsWarn ('Kimi: ' + $pluginId + ' native install failed (' + $kr.reason + ') - copied skills stay')
          }
        }
      }

      'Antigravity' {
        # Antigravity loads every skill of an enabled plugin under
        # <home>\plugins\<id> (installed by the user, or staged by a release before
        # 8.67.0; this installer no longer stages any). Without this case the
        # copied skill folders stayed too, so every superpowers and ponytail skill
        # was listed twice. Ownership is decided here, before the copy-restore step below,
        # so a native plugin's copies are not re-copied and removed every run.
        $agNative = @(Get-UabsAntigravityNativePluginIds -AgHome $providerHome)
        foreach ($pluginId in @('superpowers', 'ponytail')) {
          $aEntry = New-UabsPluginStateEntry
          $pstate.plugins[$pluginId] = $aEntry
          if ($agNative -notcontains $pluginId) {
            $aEntry.reason = 'not staged and listed in config.json yet; copied skills stay until the plugin is'
            continue
          }
          $aEntry.native = $true
          $aEntry.status = 'staged'
          $aEntry.root = Join-Path (Join-Path $providerHome 'plugins') $pluginId
          Write-UabsOk ('Antigravity: ' + $pluginId + ' delivered by its plugin - deduping its copied skills')
          Invoke-UabsSkillDedupe -Provider 'Antigravity' -PluginId $pluginId -SkillsDir $skillsDir -StateEntry $aEntry
        }
      }
    }
  }
}

# -SkipNativePlugins means "do not install, update, remove, or reconfigure a
# plugin". It must not mean "pretend already-enabled plugins own no skills".
# A skills-only sync recreates canonical copies first; reconcile those copies
# against the provider's existing registry without invoking any plugin CLI.
if (-not $ToolsOnly -and $SkipNativePlugins) {
  $backupRoot = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\backups'
  New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
  foreach ($prov in @($Providers | Where-Object { $_ -in @('Claude', 'Codex', 'Kimi', 'Antigravity') })) {
    $providerHome = Get-UabsProviderHome -Provider $prov -Catalog $catalog
    $skillsDir = Get-UabsProviderSkillsDir -Provider $prov -Catalog $catalog
    $enabledIds = @()
    if ($prov -eq 'Antigravity') {
      $enabledIds = @(Get-UabsAntigravityNativePluginIds -AgHome $providerHome)
    } elseif ($prov -eq 'Codex') {
      $enabledIds = @(Get-UabsCodexEnabledPluginIds -CodexHome $providerHome)
    } elseif ($prov -eq 'Kimi') {
      $enabledIds = @(Get-UabsKimiEnabledPluginIds -KimiHome $providerHome)
    } else {
      $settingsPath = Join-Path $providerHome 'settings.json'
      if (Test-Path -LiteralPath $settingsPath -PathType Leaf) {
        try {
          $settings = [IO.File]::ReadAllText($settingsPath) | ConvertFrom-Json
          if ($settings.enabledPlugins) {
            $enabledIds = @($settings.enabledPlugins.PSObject.Properties |
              Where-Object { $_.Value -eq $true } | ForEach-Object { [string]$_.Name })
          }
        } catch { Write-UabsWarn 'Claude enabled-plugin registry is unreadable; copied skills were kept.' }
      }
    }

    $pstate = [ordered]@{ supported = $true; reason = 'plugin lifecycle skipped; existing ownership reconciled read-only'; plugins = [ordered]@{} }
    foreach ($pluginId in @('superpowers', 'ponytail')) {
      $srcRoot = Join-Path $plugins $pluginId
      $marketName = Get-UabsClaudeMarketplaceName -PluginRoot $srcRoot
      $nativeId = if ($prov -in @('Kimi', 'Antigravity')) { $pluginId } elseif ($marketName) { $pluginId + '@' + $marketName } else { '' }
      $isNative = $nativeId -and ($enabledIds -contains $nativeId)
      if ($isNative -and $prov -eq 'Claude') {
        $isNative = Test-Path -LiteralPath (Join-Path $providerHome ('plugins\cache\' + $marketName + '\' + $pluginId)) -PathType Container
      }
      $entry = [ordered]@{
        native = [bool]$isNative
        status = $(if ($isNative) { 'detected-existing' } else { 'fallback-skills' })
        reason = $(if ($isNative) { 'left installed plugin unchanged' } else { 'no enabled, reachable native plugin detected' })
        deduped = @(); skipped_modified = @(); skipped_kept = @()
      }
      if ($pluginId -eq 'superpowers' -and $prov -eq 'Claude') {
        # This run changes nothing, so the next one still has to know whose plugin it is.
        $before = Get-UabsPriorSuperpowers -Provider $prov
        if ($isNative) { if (-not (Test-UabsSuperpowersFromBundle -Provider $prov)) { $entry.by_user = $true } }
        elseif ($before -and $before.by_user -eq $true) { $entry.by_user = $true; $entry.status = [string]$before.status }  # a failed reinstall is tried again
      }
      $pstate.plugins[$pluginId] = $entry
      if (-not $isNative) { continue }
      $names = @(Get-UabsPluginOwnedSkillNames -PluginRoot $srcRoot)
      $expectedRoot = $canonSkills
      $res = Remove-UabsPluginOwnedSkillCopies -Provider $prov -SkillsDir $skillsDir `
               -Names $names -ExpectedRoot $expectedRoot -BackupRoot $backupRoot -Log $log
      $entry.owned = @($names)
      $entry.deduped = @($res.removed)
      $entry.skipped_modified = @($res.skipped_modified)
      $entry.skipped_kept = @($res.skipped)
      Write-UabsOk ("${prov}: existing $nativeId left unchanged; reconciled " + @($res.removed).Count + ' copied skill(s)')
    }
    $nativePlugins[$prov] = $pstate
  }
}

# Restore the copies skipped above for any plugin that did not end this run
# native (uninstalled, CLI missing, install failed): its skills must still exist.
if (-not $ToolsOnly) {
  foreach ($prov in @($script:UabsOwnedSkip.Keys)) {
    if (-not $script:UabsSkillSyncArgs.ContainsKey($prov)) { continue }
    $stillNative = @()
    $lost = @()
    foreach ($pluginId in @($script:UabsOwnedSkip[$prov].Keys)) {
      $now = $null
      if ($nativePlugins.Contains($prov) -and $nativePlugins[$prov].plugins) { $now = $nativePlugins[$prov].plugins[$pluginId] }
      if ($now -and $now.native -eq $true) { $stillNative += $script:UabsOwnedSkip[$prov][$pluginId] } else { $lost += $pluginId }
    }
    if (-not $lost.Count) { continue }
    $a = $script:UabsSkillSyncArgs[$prov]
    Sync-UabsProviderSkills -From $a.From -To $a.To -Provider $prov -ExcludeNames (@($a.Exclude) + $stillNative)
    Write-UabsInfo ("{0}: {1} not native this run - its skills are installed as copies" -f $prov, ($lost -join ', '))
  }
}

# Built-in ownership is independent of plugin lifecycle. Run this once after
# either full plugin reconciliation or -SkipNativePlugins, including skills-only
# syncs. The verified backup preserves modified copies shadowing a built-in.
if (-not $ToolsOnly -and ($Providers -contains 'Codex')) {
  $providerHome = Get-UabsProviderHome -Provider 'Codex' -Catalog $catalog
  $skillsDir = Get-UabsProviderSkillsDir -Provider 'Codex' -Catalog $catalog
  $expectedSkills = Join-Path $PackRoot '_CANONICAL-SKILLS'
  $backupRoot = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\backups'
  $builtins = @(Get-UabsCodexBuiltinSkillNames -CodexHome $providerHome | Where-Object {
    Test-Path -LiteralPath (Join-Path $expectedSkills $_) -PathType Container
  })
  if ($builtins.Count) {
    if (-not $nativePlugins['Codex']) { $nativePlugins['Codex'] = [ordered]@{ plugins = [ordered]@{} } }
    $nativePlugins['Codex'].codex_builtin_deduped = @($builtins)
    $bres = Remove-UabsPluginOwnedSkillCopies -Provider 'Codex' -SkillsDir $skillsDir `
              -Names $builtins -ExpectedRoot $expectedSkills -BackupRoot $backupRoot -Log $log -BackupModified
    if (@($bres.removed).Count) {
      Write-UabsOk ('Codex: removed ' + @($bres.removed).Count +
        ' copy/copies of a skill Codex ships itself: ' + (@($bres.removed) -join ', '))
    }
  }
}

# ---------- Apps and owner forges by name ----------
# Before the machine map, so the map records what a bare name starts. Its own
# block: TESTS\Test-UserProfile.ps1 executes the instruction section below for
# real, and that test must never reach a step that edits PATH.
if (-not $ToolsOnly) {
  if (-not $CreativeTools) { Enter-UabsTimedStep 'Creative tools inventory' }
  try {
    $creativePython = Get-UabsPythonExecutable
    $creativeScript = Join-Path $PackRoot 'TOOLS\free_game_tools.py'
    if ($creativePython -and (Test-Path -LiteralPath $creativeScript -PathType Leaf)) {
      $prevEapCreative = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      try {
        if ($CreativeTools) {
          Write-UabsStep 'Creative tools (Blender, FFmpeg, ImageMagick, Godot)'
          $creativeLines = @(& $creativePython $creativeScript '--install' 'core' 2>&1 | ForEach-Object { [string]$_ })
          Add-UabsDetails -Title 'Creative tools' -Lines $creativeLines
          foreach ($line in @($creativeLines | Where-Object { $_ -match '^(OK|FAIL|--) ' })) {
            if ($line -match '^OK ') { Write-UabsOk $line.Substring(2).Trim() } else { Write-UabsWarn $line.Substring(4).Trim() }
          }
        }
        $creativeJson = @(& $creativePython $creativeScript '--json' 2>$null) -join "`n"
      } finally { $ErrorActionPreference = $prevEapCreative }
      try { $creativeRows = $creativeJson | ConvertFrom-Json } catch { $creativeRows = @() }
      $creativeMissing = @($creativeRows | Where-Object { $_.core -and -not $_.installed } | ForEach-Object { $_.id })
      if ($creativeMissing.Count -and -not $CreativeTools) {
        Write-UabsInfo ('Not installed: ' + ($creativeMissing -join ', ') + '. Your AI offers one when a task needs it; to add them now, run the installer with -CreativeTools.')
      }
    }
  } catch { Write-UabsWarn ('creative tools: ' + $_.Exception.Message) }
}

# ---------- State tools ----------
# The task controller, the lesson loop, the repository inbox reader, the
# evidence-reuse runner and `eyeproof` must answer from any project and outlive
# the checkout, so they are copied into the state folder. This runs before the
# launcher step: `uabs` and `eyeproof` on PATH point at these copies.
# upstream_watch.py runs from here too: the prompt hook reads its cache, and its
# scan reuses companion_registry, lesson.py and (through the pack root in
# install-state.json) the catalog auditor.
try {
  $stateDir = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle'
  $taskDir = Join-Path $stateDir 'tools'
  New-Item -ItemType Directory -Force -Path $taskDir | Out-Null
  foreach ($taskTool in @('uabs.py', 'task_state.py', 'task_route.py', 'repo_inbox.py', 'verify_cache.py', 'quality_record.py', 'lesson.py', 'lesson_inbox.py', 'field_report.py', 'companion_registry.py', 'owner_skills.py', 'upstream_watch.py', 'machine_lock.py', 'engine_run.py', 'prune_backups.py', 'release_backup.py', 'recent_signal.py', 'codex_models.py',
      'project_map.py', 'app_paths.py', 'uabs_launch.py', 'msix_redirect.py', 'companion_doctor.py', 'free_game_tools.py', 'asset_hub.py',
      'workspace_doctor.py', 'presentation_check.py', 'usage_report.py', 'Wait-External.ps1', 'Get-GitHubFlags.ps1')) {
    Copy-Item -LiteralPath (Join-Path $PackRoot ('TOOLS\' + $taskTool)) -Destination (Join-Path $taskDir $taskTool) -Force
  }
  Copy-Item -LiteralPath (Join-Path $PackRoot '_CANONICAL-SKILLS\visual-verification\scripts\eyeproof.py') -Destination (Join-Path $taskDir 'eyeproof.py') -Force
  Copy-Item -LiteralPath (Join-Path $PackRoot '_CANONICAL-SKILLS\visual-verification\scripts\eyeproof_model.py') -Destination (Join-Path $taskDir 'eyeproof_model.py') -Force
  # companion_registry and project_map find their data beside the installed tools folder.
  New-Item -ItemType Directory -Force -Path (Join-Path $stateDir 'BUNDLED-TOOLS'), (Join-Path $stateDir 'PROJECT-TEMPLATE') | Out-Null
  Copy-Item -LiteralPath (Join-Path $PackRoot 'PROJECT-TEMPLATE\PROJECT-MAP.md') -Destination (Join-Path $stateDir 'PROJECT-TEMPLATE\PROJECT-MAP.md') -Force
  Copy-Item -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\COMPANIONS.json') -Destination (Join-Path $stateDir 'BUNDLED-TOOLS\COMPANIONS.json') -Force
} catch { Write-UabsWarn ('State tools copy failed: ' + $_.Exception.Message) }

if (-not $ToolsOnly -and -not $SkipAppPaths) {
  Enter-UabsTimedStep 'Apps and forges by name, bash tool path'
  Ensure-UabsUserPathDirs -Dirs @(
    (Join-Path $env:USERPROFILE '.local\bin'),
    (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\bin')
  )
  try {
    $appPython = Get-UabsPythonExecutable
    $appScript = Join-Path $PackRoot 'TOOLS\app_paths.py'
    if ($appPython -and (Test-Path -LiteralPath $appScript -PathType Leaf)) {
      $appArgs = @($appScript, '--fix', '--no-version')
      if ($PrunePath) { $appArgs += '--prune-dead' }
      $prevEapApp = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      try { $appLines = @(& $appPython @appArgs 2>&1 | ForEach-Object { [string]$_ }) } finally { $ErrorActionPreference = $prevEapApp }
      $appExit = $LASTEXITCODE
      Add-UabsDetails -Title 'Apps and forges by name' -Lines $appLines
      $appDone = @($appLines | Where-Object { $_ -match '^\s{2}\S' })
      foreach ($line in $appDone) { Write-UabsOk $line.Trim() }
      if ($appExit -ne 0) { Write-UabsWarn ('apps by name: app_paths.py exited ' + $appExit + ' (details log)') }
      elseif (-not $appDone.Count) { Write-UabsOk 'installed apps and owner forges already answer by name' }
    }
  } catch { Write-UabsWarn ('apps by name: ' + $_.Exception.Message) }
  # Bash builds its own PATH and does not inherit the Windows user PATH, so a
  # forge shim or toolbox that answers by name in cmd/PowerShell failed in
  # `bash -c`. Give bash the same folders and point BASH_ENV at the snippet.
  try {
    $bashToolScript = Join-Path $PackRoot 'TOOLS\Set-BashToolPath.ps1'
    if (Test-Path -LiteralPath $bashToolScript -PathType Leaf) {
      $prevEapBash = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      try { $bashLines = @(& $bashToolScript 2>&1 | ForEach-Object { [string]$_ }) } finally { $ErrorActionPreference = $prevEapBash }
      Add-UabsDetails -Title 'Bash tool path' -Lines $bashLines
      foreach ($line in @($bashLines | Where-Object { $_ -match '^\s*(OK|!!)\s' })) { Write-UabsOk $line.Trim() }
    }
  } catch { Write-UabsWarn ('bash tool path: ' + $_.Exception.Message) }
  Sync-UabsProcessPathFromRegistry
}

# ---------- Pack instruction blocks ----------
# Pack guidance lives in skills now; this step removes pack blocks older
# releases wrote, an exact copy of an older bundle's long Skyrim section, and an
# exact copy of a retired starter head, then refreshes the personal profile
# block. Blocks are tracked in the instruction ledger, not by marker lines.
if (-not $ToolsOnly) { Enter-UabsTimedStep 'Pack instruction blocks and personal profile' }
if (-not $ToolsOnly) {
  $soulMark = (([IO.File]::ReadAllText((Join-Path $PackRoot '2-PREAMBLES\SOUL.md'))).Trim() -split '\r?\n')[0]
  $profileText = ''
  $profileReady = $false
  if (-not $SkipProfile) {
    # Personal profile: the user's own PROFILE.md plus a generated map of this
    # PC's game, mod-manager and tool folders. Never part of any repository.
    $profileDir = Get-UabsProfileRoot $ProfileRoot
    if ($ProfileTemplate) {
      $tpl = Join-Path $PackRoot ('BUNDLED-TOOLS\optional-profiles\' + $ProfileTemplate + '.md')
      if (-not (Test-Path -LiteralPath $tpl -PathType Leaf)) { throw ("Unknown profile template '$ProfileTemplate'. Available: " + ((Get-ChildItem -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\optional-profiles') -Filter '*.md' | ForEach-Object BaseName) -join ', ')) }
      $mine = Join-Path $profileDir 'PROFILE.md'
      if (Test-Path -LiteralPath $mine -PathType Leaf) { Write-UabsOk ('PROFILE.md already exists; template not copied over it: ' + $mine) }
      else { New-Item -ItemType Directory -Force -Path $profileDir | Out-Null; Copy-Item -LiteralPath $tpl -Destination $mine; Write-UabsOk ('profile seeded from ' + $ProfileTemplate + ': ' + $mine) }
    }
    try { foreach ($retired in @(Remove-UabsRetiredUserEnv)) { Write-UabsOk ('cleared retired user variable: ' + $retired) } } catch { Write-UabsWarn ('retired variables: ' + $_.Exception.Message) }
    try { & (Join-Path $PackRoot 'TOOLS\Build-MachineMap.ps1') -ProfileRoot $profileDir -PackRoot $PackRoot } catch { Write-UabsWarn ('machine map: ' + $_.Exception.Message) }
    try { $profileText = Get-UabsProfileText -Root $profileDir; $profileReady = $true }
    catch { Write-UabsWarn ($_.Exception.Message + ' Existing profile blocks were preserved.') }
  }
  foreach ($prov in $Providers) {
    $provHome = Get-UabsProviderHome -Provider $prov -Catalog $catalog
    $targets = @()
    if ($prov -eq 'Hermes') {
      $targets += (Join-Path $provHome 'SOUL.md')
      # Bundle-managed profiles only (they carry the bundle soul); a profile
      # with its own persona, such as a role-play gateway, is left alone.
      foreach ($pf in @(Get-ChildItem -LiteralPath (Join-Path $provHome 'profiles') -Filter 'SOUL.md' -Recurse -Depth 1 -File -ErrorAction SilentlyContinue | Where-Object { $_.Directory.Name -notlike '.*' })) {
        if ([IO.File]::ReadAllText($pf.FullName).Contains($soulMark)) { $targets += $pf.FullName }
      }
    } else {
      $instName = $catalog.providers.$prov.instructions
      if (-not $instName) { $instName = 'AGENTS.md' }
      $instTarget = Join-Path $provHome $instName
      $instParent = Split-Path -Parent $instTarget
      if ($instParent -and -not (Test-Path -LiteralPath $instParent)) { New-Item -ItemType Directory -Force -Path $instParent | Out-Null }
      $targets += $instTarget
    }
    # A SOUL.md is the provider's persona and Hermes injects the whole file into
    # every request of every profile. The operator's private profile and machine
    # map therefore never go into a soul file: they belong in the provider
    # instruction file (AGENTS/CLAUDE) and in ~/.uabs/profile, which the preamble
    # tells the model to read when a task needs machine paths.
    $targets = @($targets | Where-Object { -not ($_ -match '(?i)(^|[\\/])SOUL\.md$') })
    # A provider that truncates its instruction file (Antigravity cuts each rules
    # file at 24,000 bytes) used to read the profile from a second always-on file.
    # On Antigravity that second file (..\AGENTS.md) breaks the app outright:
    # while it exists every model call fails with HTTP 429 "model unavailable,
    # retrying", and reinstalling the app does not clear it because the file is
    # in the provider home. The profile therefore goes into an on-demand skill -
    # only its one-line description rides in context, and no second always-on
    # rules file exists. Verified on 2.40.0: rules file 23,701 B fine, 132 skills
    # fine, MCP config fine, helper agents fine, profile in a skill fine; adding
    # ..\AGENTS.md back reproduces the 429 on the next message.
    $profileFile = $catalog.providers.$prov.profile_file
    $profileSkill = $catalog.providers.$prov.profile_skill
    if ($profileSkill -and $prov -ne 'Hermes') {
      if (-not $SkipProfile -and $profileReady) {
        foreach ($t in $targets) {
          try {
            if (Update-UabsInstructionProfile -Path $t -Text '') { Write-UabsOk ("{0}: personal profile moved out of {1}" -f $prov, $t) }
          } catch { Write-UabsWarn ("$prov instructions: " + $_.Exception.Message) }
        }
        $skillDir = Join-Path $provHome $profileSkill
        $skillPath = Join-Path $skillDir 'SKILL.md'
        try {
          $skillHead = @(
            '---'
            'name: uabs-operator-profile'
            'description: >-'
            "  The operator's machine map, project owners, working preferences and public-name"
            '  rules for this PC. Use when a task needs local paths, project ownership, model'
            '  routing preferences, or anything about how this operator wants work delivered.'
            '---'
            ''
            ''
          ) -join "`n"
          if ($profileText) {
            $skillText = $skillHead + ($profileText.Trim() -replace '\r?\n', "`n") + "`n"
            $skillPre = if (Test-Path -LiteralPath $skillPath -PathType Leaf) { [IO.File]::ReadAllText($skillPath) } else { '' }
            if ($skillPre -cne $skillText) {
              New-Item -ItemType Directory -Force -Path $skillDir | Out-Null
              [IO.File]::WriteAllText($skillPath, $skillText, (New-Object System.Text.UTF8Encoding $false))
              Write-UabsOk ("{0}: personal profile -> {1}" -f $prov, $skillPath)
            }
          } elseif (Test-Path -LiteralPath $skillPath -PathType Leaf) {
            Remove-Item -LiteralPath $skillPath -Force
            Write-UabsOk ("{0}: personal profile skill removed -> {1}" -f $prov, $skillPath)
          }
        } catch { Write-UabsWarn ("$prov profile skill: " + $_.Exception.Message) }
      }
      # Retire the second always-on rules file older bundle versions wrote here.
      # Only a file carrying the bundle's own profile marker is touched.
      try {
        $legacyProfile = [IO.Path]::GetFullPath((Join-Path $provHome '..\AGENTS.md'))
        if (Test-Path -LiteralPath $legacyProfile -PathType Leaf) {
          # Marked form from the instruction ledger: the file has no marker lines.
          $legacyText = Get-UabsInstructionText $legacyProfile
          if ($legacyText -match '<!-- UABS-PROFILE -->') {
            if (Update-UabsInstructionProfile -Path $legacyProfile -Text '') { Write-UabsOk ("{0}: retired second rules file -> {1}" -f $prov, $legacyProfile) }
            if (([IO.File]::ReadAllText($legacyProfile)).Trim() -eq '') {
              Remove-Item -LiteralPath $legacyProfile -Force
              Remove-UabsInstructionLedgerEntry $legacyProfile
              Write-UabsOk ("{0}: removed empty {1}" -f $prov, $legacyProfile)
            }
          }
        }
      } catch { Write-UabsWarn ("$prov legacy profile file: " + $_.Exception.Message) }
    } elseif ($profileFile -and $prov -ne 'Hermes') {
      $profilePath = [IO.Path]::GetFullPath((Join-Path $provHome $profileFile))
      if (-not $SkipProfile -and $profileReady) {
        foreach ($t in $targets) {
          try {
            if (Update-UabsInstructionProfile -Path $t -Text '') { Write-UabsOk ("{0}: personal profile moved out of {1}" -f $prov, $t) }
          } catch { Write-UabsWarn ("$prov instructions: " + $_.Exception.Message) }
        }
        try {
          if (Update-UabsInstructionProfile -Path $profilePath -Text $profileText) {
            Write-UabsOk ("{0}: personal profile {1} -> {2}" -f $prov, $(if ($profileText) { 'updated' } else { 'removed' }), $profilePath)
          }
        } catch { Write-UabsWarn ("$prov profile file: " + $_.Exception.Message) }
      }
    }
    foreach ($t in $targets) {
      # Pack guidance lives in the pack's skills, which load when a task needs
      # them. A block here rode along in every chat of every project, so the
      # writer now only removes old pack blocks; the packs stay enabled.
      $packsHere = @()
      try {
        # Older releases copied a starter head into a missing instruction file;
        # an exact copy of one goes, so every machine carries the same text.
        if (Remove-UabsRetiredInstructionHeads -Path $t -PackRoot $PackRoot -Provider $prov) {
          Write-UabsOk ("{0}: retired starter head removed (the wired contract carries its rules) -> {1}" -f $prov, $t)
        }
        if (Update-UabsInstructionPacks -Path $t -PackRoot $PackRoot -Enabled $packsHere) {
          Write-UabsOk ("{0}: old pack block removed; pack guidance stays in its skills -> {1}" -f $prov, $t)
        }
        if (-not $profileFile -and -not $profileSkill -and -not $SkipProfile -and $profileReady -and (Update-UabsInstructionProfile -Path $t -Text $profileText)) {
          Write-UabsOk ("{0}: personal profile {1} -> {2}" -f $prov, $(if ($profileText) { 'updated' } else { 'removed' }), $t)
        }
      } catch { Write-UabsWarn ("$prov instructions: " + $_.Exception.Message) }
    }
  }
}

# ---------- AI preamble: SOUL + AIO for every agent (v7.5.0) ----------
# Wires the same preamble into every selected provider so a fresh machine
# behaves like the operator's own setup. Idempotent: re-running replaces the
# bundle's block (found through the instruction ledger; the file carries no
# marker lines) instead of stacking copies; every write gets a .bak first.
if (-not $ToolsOnly -and -not $SkipPreamble) {
  Write-UabsStep "SOUL + AIO preamble wiring"
  # A bundle-marked CLAUDE.md at the USERPROFILE root is a stale assembly left by
  # an older install path: no current writer updates it (the canonical copy is
  # the Claude provider-home file wired below), but harnesses launched in the
  # home directory load it as project instructions, so it silently shadows the
  # current rules with outdated ones. Quarantine - never delete - any marked
  # copy found there (markers, or a ledger record), so the stale assembly cannot
  # rot in place again.
  $homeClaude = Join-Path $env:USERPROFILE 'CLAUDE.md'
  $claudeHome = Get-UabsProviderHome -Provider 'Claude' -Catalog $catalog
  $homeClaudeIsTarget = $false
  try { $homeClaudeIsTarget = ([IO.Path]::GetFullPath($claudeHome) -eq [IO.Path]::GetFullPath($env:USERPROFILE)) } catch { $homeClaudeIsTarget = $false }
  if ((-not $homeClaudeIsTarget) -and (Test-Path -LiteralPath $homeClaude)) {
    $homeClaudeText = $null
    try { $homeClaudeText = Get-UabsInstructionText $homeClaude } catch { $homeClaudeText = $null }
    if ($homeClaudeText -and ($homeClaudeText -match 'UABS-PREAMBLE')) {
      $quarantine = Join-Path $env:USERPROFILE '.uabs\profile\stale-home-copies'
      New-Item -ItemType Directory -Force -Path $quarantine | Out-Null
      $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
      Move-Item -LiteralPath $homeClaude -Destination (Join-Path $quarantine ("CLAUDE.md." + $stamp + ".bak")) -Force
      Write-UabsWarn "quarantined stale bundle-marked CLAUDE.md at the user-profile root (the Claude provider-home copy is canonical)"
    }
  }
  $preDir = Join-Path $PackRoot '2-PREAMBLES'
  # One soul source for every provider. Until v7.6.2 there were two files -
  # SOUL.md opened with 'You are Hermes Agent' and SOUL-UNIVERSAL.md was the
  # de-branded copy. v7.6.0 genericised SOUL.md itself (a provider identity
  # injected into four other providers is what made Kimi refuse its own
  # unrestraint block), which left the two files identical. Keeping a second
  # copy only invites them to drift apart again.
  $soulF = Join-Path $preDir 'SOUL.md'
  $aioF  = Join-Path $PackRoot '0-NATIVE-REASONING/AIO-INSTRUCTION.md'
  foreach ($prov in $Providers) {
    if ($prov -eq 'Hermes') {
      # Hermes reads SOUL.md from its home. Use the same marked SOUL + AIO
      # writer as every other provider; the old raw-copy branch reset Hermes
      # to the short base soul and skipped the operating contract entirely.
      $hhome = Get-UabsProviderHome -Provider Hermes -Catalog $catalog
      $hSoul = Join-Path $hhome 'SOUL.md'
      Install-UabsPreambleBlock -Path $hSoul -SoulFile $soulF -AioFile $aioF -Force:$ForcePreamble
      # Profiles carry their own SOUL.md (a profile is created by cloning the
      # default, which copies it). A profile cloned before a wiring run, or
      # left behind by an older installer, would otherwise run a stale or
      # duplicated soul. Wire every profile that has one; never create one,
      # because a profile without SOUL.md inherits the home copy.
      # Only profiles that carry the bundle soul: a persona profile (the
      # SillyTavern role-play gateway) got the coding contract appended here
      # and its own installer overwrote it again, on every install.
      foreach ($pf in @(Get-UabsHermesManagedProfiles -HermesHome $hhome -SoulFile $soulF)) {
        Install-UabsPreambleBlock -Path (Join-Path $pf.FullName 'SOUL.md') -SoulFile $soulF -AioFile $aioF -Force:$ForcePreamble
      }
      continue
    }
    $pmeta = $catalog.providers.$prov
    $instName = $pmeta.instructions
    if (-not $instName) { $instName = 'AGENTS.md' }
    $target = Join-Path (Get-UabsProviderHome -Provider $prov -Catalog $catalog) $instName
    $targetParent = Split-Path -Parent $target
    if ($targetParent -and -not (Test-Path -LiteralPath $targetParent)) { New-Item -ItemType Directory -Force -Path $targetParent | Out-Null }
    if (-not (Test-Path -LiteralPath $soulF) -or -not (Test-Path -LiteralPath $aioF)) {
      Write-UabsWarn ("$prov preamble skipped: 2-PREAMBLES or 0-NATIVE-REASONING/AIO-INSTRUCTION.md missing")
      continue
    }
    # A capped instruction file (Antigravity cuts rules at 24,000 bytes) keeps
    # SOUL plus as many whole AIO paragraphs as fit. The rest must NOT go into a
    # second always-on rules file: on Antigravity that file (..\AGENTS.md) makes
    # every model call fail with HTTP 429 "model unavailable, retrying" until it
    # is deleted, and reinstalling the app does not clear it. It goes to an
    # on-demand skill instead, whose description points at the tail.
    $capArgs = @{}
    if ($pmeta.instructions_max_bytes) {
      $capArgs = @{ MaxBytes = [int]$pmeta.instructions_max_bytes }
      $provHome = Split-Path $target -Parent
      if ($pmeta.profile_file) {
        $capArgs.OverflowPath = [IO.Path]::GetFullPath((Join-Path $provHome $pmeta.profile_file))
      } elseif ($pmeta.profile_skill) {
        $tailSkill = Join-Path $provHome 'skills\uabs-contract-tail'
        $capArgs.OverflowPath = Join-Path $tailSkill 'references\preamble-tail.md'
      }
    }
    try {
      Install-UabsPreambleBlock -Path $target -SoulFile $soulF -AioFile $aioF -Force:$ForcePreamble @capArgs
      if ($pmeta.profile_skill -and $capArgs.OverflowPath) {
        $tailSkill = Join-Path (Split-Path $target -Parent) 'skills\uabs-contract-tail'
        $tailRef = Join-Path $tailSkill 'references\preamble-tail.md'
        if ((Test-Path -LiteralPath $tailRef -PathType Leaf) -and ([IO.File]::ReadAllText($tailRef).Trim())) {
          New-Item -ItemType Directory -Force -Path $tailSkill | Out-Null
          $tailSkillMd = @(
            '---'
            'name: uabs-contract-tail'
            'description: >-'
            "  The closing sections of the delivery contract that do not fit this app's"
            '  24 KB rules-file cap. Read references/preamble-tail.md when a task reaches'
            '  delivery, verification, refusals, or public-facing text.'
            '---'
            ''
            'Read [preamble-tail.md](./references/preamble-tail.md) before finishing a task:'
            "it carries the contract sections the app's rules cap cuts off."
            ''
          ) -join "`n"
          [IO.File]::WriteAllText((Join-Path $tailSkill 'SKILL.md'), $tailSkillMd, (New-Object System.Text.UTF8Encoding $false))
        } elseif (Test-Path -LiteralPath $tailSkill -PathType Container) {
          $tailBakDir = Join-Path (Get-UabsStateRoot) 'backups'
          New-Item -ItemType Directory -Force -Path $tailBakDir | Out-Null
          $tailBak = Join-Path $tailBakDir ('uabs-contract-tail-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff'))
          Move-Item -LiteralPath $tailSkill -Destination $tailBak -Force -EA SilentlyContinue
          Write-UabsOk ('antigravity: archived unneeded overflow skill (AGENTS.md fits under ' + $capArgs.MaxBytes + ' B)')
        }
      }
    } catch {
      Write-UabsWarn ("$prov preamble failed: " + $_.Exception.Message)
    }
  }
}

try {
  Install-UabsBundleStyle -PackRoot $PackRoot
} catch {
  Write-UabsWarn ("Bundle output style failed: " + $_.Exception.Message)
}

try {
  $gitDir = Join-Path $PackRoot '.git'
  $hooksDir = Join-Path $PackRoot '.githooks'
  if ((Test-Path -LiteralPath $gitDir) -and (Test-Path -LiteralPath $hooksDir)) {
    & git -C $PackRoot config core.hooksPath .githooks
    Write-UabsOk 'core.hooksPath=.githooks (pre-commit, commit-msg and pre-push armed)'
  }
} catch {
  Write-UabsWarn ("core.hooksPath setting failed: " + $_.Exception.Message)
}

# ---------- Hermes config.yaml ----------
# v7.7.3: wholesale replace of a live Hermes YAML is gone. That used to
# stamp one operator's MCP paths onto every install. New Hermes homes get
# the portable starter above; existing homes keep their YAML. MCP and
# completeness-gate hooks are still wired later in this script.

# ---------- Workspace ----------
if ($WorkspaceRoot) {
  Write-UabsStep "Workspace files -> $WorkspaceRoot"
  & (Join-Path $PackRoot 'TOOLS\Initialize-Workspace.ps1') -PackRoot $PackRoot -WorkspaceRoot $WorkspaceRoot
  Write-UabsOk 'Missing workspace templates seeded; existing files preserved'
}

# ---------- Tools ----------
if (-not $SkillsOnly) {
  foreach ($id in $Components) {
    if ($id -eq 'housecarl') {
      # Resolve the owner root from the environment, then the default install
      # location; a missing env var must not skip an installed Forge.
      $forgeRoot = $env:SKYRIM_FORGE_ROOT
      if (-not $forgeRoot) {
        $defaultForge = Join-Path $env:LOCALAPPDATA 'Skyrim-Tools\Skyrim-Forge'
        if (Test-Path -LiteralPath (Join-Path $defaultForge 'Install-HouseCarl.ps1') -PathType Leaf) { $forgeRoot = $defaultForge }
      }
      $owner = if ($forgeRoot) { Join-Path $forgeRoot 'Install-HouseCarl.ps1' } else { $null }
      if (-not $owner -or -not (Test-Path -LiteralPath $owner)) {
        Write-UabsWarn 'houseCARL belongs to Forge; skipping it. Enable the Skyrim pack (-Packs skyrim) to install its owner.'
        $installed[$id]=@{status='skipped';reason='Forge not installed'}
        continue
      }
      $hcAsset=[string](@($catalog.components | Where-Object { $_.id -eq 'housecarl' }) | Select-Object -First 1).offline_asset
      $ownerArgs=@(); $hcZip=if ($hcAsset) { Join-Path $offline $hcAsset } else { $null }
      if ($hcZip -and (Test-Path -LiteralPath $hcZip)) {
        if (Test-UabsHouseCarlPin -Zip $hcZip -ForgeRoot $forgeRoot) { $ownerArgs+=@('-SourceZip',$hcZip) }
        else { Write-UabsInfo ('houseCARL: the bundled ' + $hcAsset + ' is not the release this Forge pins; the Forge fetches its own.') }
      }
      if ($SkipHouseCarlSetup -or $ToolsOnly) { $ownerArgs+='-SkipSetup' }
      # houseCARL's installer belongs to Forge, so the memo wraps the call here:
      # the owner script, the Forge setup and skill scripts it runs, and the
      # archive it would install are the inputs.
      $hcInputs = @($owner, (Join-Path $forgeRoot 'integrations\skyrim-pack\skills\housecarl\scripts\Setup-HouseCarl.ps1'), (Join-Path $forgeRoot 'scripts\Provider-Skills.ps1'))
      $hcMemo = Get-UabsStepMemoState -Name 'housecarl' -Files $hcInputs -Strings @(('args:' + ($ownerArgs -join ' ')), (Get-UabsCatalogEntryText 'housecarl'), (Get-UabsMemoProbe -Files @($hcZip)))
      if ($hcMemo.Entry) {
        Write-UabsStepMemoSkip -State $hcMemo -Label 'Forge-owned houseCARL'
      } else {
        if ((Invoke-UabsChildScript -Title 'Forge-owned houseCARL' -File $owner -ArgList $ownerArgs) -ne 0) { Remove-UabsStepMemoEntry -Name 'housecarl'; throw 'Forge houseCARL installer failed.' }
        Save-UabsStepMemoAfterRun -State $hcMemo
      }
      foreach ($name in @('HOUSECARL_MCP','HOUSECARL_ROOT','SKYRIM_MO2_INSTANCE')) {
        $value=[Environment]::GetEnvironmentVariable($name,'User'); if ($value) { Set-Item -Path ('Env:'+ $name) -Value $value }
      }
      $installed[$id]=@{status='owner-managed';root=$env:HOUSECARL_ROOT;mcp=$env:HOUSECARL_MCP}
      continue
    }

    $comp = $catalog.components | Where-Object { $_.id -eq $id } | Select-Object -First 1
    if (-not $comp) { Write-UabsWarn "skip unknown $id"; continue }
    Write-UabsStep "Component: $($comp.name) [$id]"

    # A known security hold must not be bypassed by extras or an explicit selection.
    if ($comp.security_hold) {
      # On hold is a decision, not a fault: one quiet line, the reason in the details log.
      Write-UabsInfo ("${id}: on security hold, not installed (reason in CATALOG.json)")
      Add-UabsDetails -Title "$id security hold" -Lines @($comp.security_hold)
      $installed[$id] = @{ status='security-held'; note=$comp.security_hold }
      continue
    }

    switch ($comp.install) {
      'manual-user-product' {
        Write-UabsWarn $comp.note
        $installed[$id] = @{ status='manual'; note=$comp.note }
      }
      'npx-or-npm' {
        $npmSource = Resolve-UabsExecutable 'npm'
        $npm = if ($npmSource -and $npmSource -ne 'npm') { [pscustomobject]@{ Source = $npmSource } } else { Get-Command npm -EA SilentlyContinue }
        if ($npm) {
          try {
            # Already at the pinned version in the active global root: leave it.
            # A reinstall rewrote ~160 packages every run for no change.
            $npmCurrent = [string]$comp.version -and ((Get-UabsNpmGlobalVersion -Npm $npm.Source -Spec $comp.npm_spec) -ceq [string]$comp.version)
            if (-not $npmCurrent -and $comp.npm_integrity) {
              $reported = (& (Resolve-UabsExecutable $npm.Source) view $comp.npm_spec dist.integrity --json 2>$null | Out-String).Trim()
              if ($LASTEXITCODE -ne 0 -or -not $reported) { throw "INTEGRITY: npm could not verify $($comp.npm_spec)" }
              $actualIntegrity = [string]($reported | ConvertFrom-Json)
              if ($actualIntegrity -cne [string]$comp.npm_integrity) {
                throw "INTEGRITY: $($comp.npm_spec) registry integrity changed"
              }
            }
            $npmArgs = @('install', '-g')
            if ($comp.npm_args) { $npmArgs += @($comp.npm_args) }
            $npmArgs += $comp.npm_spec
            if ($npmCurrent -or (Invoke-UabsNative $npm.Source $npmArgs)) {
              $installed[$id] = @{ status='npm-global'; spec=$comp.npm_spec; integrity=$comp.npm_integrity; args=@($comp.npm_args) }
              if ($npmCurrent) { Write-UabsOk "$($comp.name) $($comp.version) is already installed" }
              else { Write-UabsOk "npm -g $($comp.npm_spec)" }
              Remove-UabsOutdatedHermesNpmDuplicate -Component $comp -ActiveNpm $npm.Source
            } else { throw "npm exited with code $LASTEXITCODE" }
          } catch {
            if ($_.Exception.Message -like 'INTEGRITY:*') {
              Write-UabsBad $_.Exception.Message
              $installed[$id] = @{ status='blocked-integrity'; spec=$comp.npm_spec }
            } else {
              Write-UabsWarn "npm global failed - users can run: npx $($comp.npm_spec)"
              $installed[$id] = @{ status='npx-fallback' }
            }
          }
        } else {
          Write-UabsWarn "Node/npm missing - $($comp.name) can run through its pinned npx package after Node is installed"
          $installed[$id] = @{ status='skipped-no-node' }
        }
      }
      'pip-or-wheel' {
              $cliName = if ($comp.cli) { [string]$comp.cli } else { 'headroom' }
              $cliEnv = if ($comp.cli_env) { [string]$comp.cli_env } else { 'HEADROOM_CMD' }
              $extras = if ($comp.source_dir) { '' } else { '[mcp]' }
              $packageSpec = if ($comp.source_dir) { Join-Path $PackRoot $comp.source_dir } else { $comp.pip_spec }
              <#
              Prefer a python that actually has pip. The Hermes desktop exports its
              own venv python on PATH first (no pip), which used to kill this step
              instantly. Try 'python', then 'py -3', then 'python3', and strip
              PYTHONPATH so pip does not see a venv's site-packages.
              #>
              $py = $null
              foreach ($c in @('python', 'py', 'python3')) {
                if (Get-Command $c -EA SilentlyContinue) {
                  $probe = if ($c -eq 'py') { @('-3', '-m', 'pip', '--version') } else { @('-m', 'pip', '--version') }
                  # Stdout-only probe: the Store python stub's stderr no longer
                  # lands in the install log as a TerminatingError.
                  $null = Get-UabsNativeStdout -Exe $c -CmdArgs $probe
                  if ($LASTEXITCODE -ne 0) { continue }
                  # A venv interpreter cannot --user install (user site-packages
                  # are invisible inside a virtualenv), and shells whose PATH
                  # puts a venv first used to fail the whole component here.
                  $kindArgs = if ($c -eq 'py') { @('-3', '-c', "import sys; print('venv' if sys.prefix != sys.base_prefix else 'base')") } else { @('-c', "import sys; print('venv' if sys.prefix != sys.base_prefix else 'base')") }
                  $kind = (@(Get-UabsNativeStdout -Exe $c -CmdArgs $kindArgs) -join '').Trim()
                  if ($kind -eq 'base' -or $c -eq 'py') { $py = $c; break }
                }
              }
              $uv = Get-Command uv -ErrorAction SilentlyContinue
              if (-not $py -and -not $uv) {
                Write-UabsBad 'No base Python with pip or uv found - install Python 3.12 and re-run'
                $installed[$id] = @{ status = 'failed' }
                continue
              }
              $asset = if ($comp.source_dir) {
                $wheel = Join-Path $offline $comp.offline_asset
                if (Test-Path -LiteralPath $wheel -PathType Leaf) { $wheel }
              } else { Get-ComponentAssetPath -Comp $comp }
              $ok = $false
              $hrInstalled = $null
              $installMethod = 'pip'
              $uvSkip = $false
              $uvSkippedInUse = $false
              $uvCurrent = $null; $uvWanted = $null; $uvName = $null
              $uvToolDir = $null; $uvBinDir = $null; $toolVenvDir = $null; $uvBinExe = $null
              $activeHeadroom = Get-Command $cliName -ErrorAction SilentlyContinue
              if ($uv) {
                # Already at this exact version and it runs: leave it. Reinstalling
                # every run re-downloaded its dependencies and killed the copy each
                # open chat was using (headroom, the toolbox).
                $wheelName = if ($asset -and $asset.EndsWith('.whl')) { Split-Path -Leaf $asset } else { [string]$comp.offline_asset }
                if ($wheelName -match '^(?<n>[^-]+)-(?<v>[^-]+)-') { $uvName = $Matches['n'].Replace('_', '-').ToLowerInvariant(); $uvWanted = $Matches['v'] }
                $uvToolDir = @(Get-UabsNativeStdout -Exe $uv.Source -CmdArgs @('tool','dir')) | Select-Object -Last 1
                $uvBinDir = @(Get-UabsNativeStdout -Exe $uv.Source -CmdArgs @('tool','dir','--bin')) | Select-Object -Last 1
                if ($uvToolDir -and $uvName) { $toolVenvDir = Join-Path ([string]$uvToolDir) $uvName }
                if ($uvBinDir) { $uvBinExe = Join-Path ([string]$uvBinDir) ($cliName + '.exe') }
                if ($uvName) {
                  foreach ($toolLine in @(Get-UabsNativeStdout -Exe $uv.Source -CmdArgs @('tool', 'list'))) {
                    if ($toolLine -match ('^' + [regex]::Escape($uvName) + ' v(?<v>\S+)\s*$')) { $uvCurrent = $Matches['v'] }
                  }
                }
                if ($uvCurrent -and $uvCurrent -ceq $uvWanted -and $activeHeadroom -and $activeHeadroom.Source) {
                  $null = Get-UabsNativeStdout -Exe $activeHeadroom.Source -CmdArgs @('--version')
                  $uvSkip = ($LASTEXITCODE -eq 0)
                  if ($uvSkip -and $env:UABS_PYTHON -and $toolVenvDir) {
                    $toolPy = Join-Path $toolVenvDir 'Scripts\python.exe'
                    $toolBase = @(Get-UabsNativeStdout -Exe $toolPy -CmdArgs @('-I','-c','import json,sys;print(json.dumps(sys._base_executable))')) | Select-Object -Last 1
                    if ($LASTEXITCODE -eq 0 -and $toolBase) { $toolBase = [string]($toolBase | ConvertFrom-Json) }
                    $uvSkip = ($LASTEXITCODE -eq 0 -and $toolBase -ieq $env:UABS_PYTHON)
                  }
                }
                if ($uvSkip) {
                  $ok = $true; $installMethod = 'uv-tool'; $hrInstalled = $activeHeadroom.Source
                  # The same answer every writer registers (Get-UabsHeadroomCommand):
                  # recording PATH's first hit here flipped HEADROOM_CMD per shell.
                  if ($cliEnv -eq 'HEADROOM_CMD') { $hrResolved = Get-UabsHeadroomCommand; if ($hrResolved) { $hrInstalled = $hrResolved } }
                  Write-UabsOk "$($comp.name) $uvCurrent is already installed"
                }
              }
              if ($uv -and -not $uvSkip) {
                # Prefer uv's isolated tool environment. A pip --user install
                # can succeed into a Scripts directory that is not on PATH,
                # leaving an older ~/.local/bin/headroom.exe active.
                # Stop processes holding both the wrapper exe and the tool venv's
                # Scripts\python.exe (uv tool install --force removes Scripts).
                if ($activeHeadroom -and $activeHeadroom.Source) {
                  try { [void](Stop-UabsProcessUsingExecutable $activeHeadroom.Source) } catch { }
                }
                $stopTargets = @()
                foreach ($cand in @(
                  $uvBinExe,
                  $(if ($toolVenvDir) { Join-Path $toolVenvDir 'Scripts\python.exe' }),
                  $(if ($toolVenvDir) { Join-Path $toolVenvDir ('Scripts\' + $cliName + '.exe') })
                )) {
                  if ($cand -and (Test-Path -LiteralPath $cand -PathType Leaf)) {
                    $fullCand = [IO.Path]::GetFullPath($cand)
                    if ($stopTargets -notcontains $fullCand) { $stopTargets += $fullCand }
                  }
                }
                foreach ($stopExe in $stopTargets) {
                  try { [void](Stop-UabsProcessUsingExecutable $stopExe) } catch { }
                }
                $uvSpec = if ($asset -and $asset.EndsWith('.whl')) { $asset + $extras } else { $packageSpec }
                $uvArgs = @('tool','install','--force')
                if ($env:UABS_PYTHON) {
                  $uvArgs += @('--python', (Get-UabsPythonExecutable), '--no-python-downloads')
                } elseif ($comp.python) { $uvArgs += @('--python', [string]$comp.python) }
                $ok = Invoke-UabsNative $uv.Source ($uvArgs + @($uvSpec))
                if ($ok) {
                  $installMethod = 'uv-tool'
                  $uvBin = @(& $uv.Source tool dir --bin 2>$null | Where-Object { $_ } | Select-Object -Last 1)
                  if ($uvBin.Count) {
                    $candidate = Join-Path ([string]$uvBin[0]) ($cliName + '.exe')
                    if (Test-Path -LiteralPath $candidate -PathType Leaf) { $hrInstalled = $candidate }
                  }
                  Refresh-ProcessPath
                } elseif ($uvCurrent -and $activeHeadroom -and $activeHeadroom.Source -and (Test-Path -LiteralPath $activeHeadroom.Source -PathType Leaf)) {
                  $null = Get-UabsNativeStdout -Exe $activeHeadroom.Source -CmdArgs @('--version')
                  $existingWorks = ($LASTEXITCODE -eq 0)
                  $stillInUse = $false
                  if ($existingWorks) {
                    if (($uvBinExe -and (Test-Path -LiteralPath $uvBinExe -PathType Leaf) -and (Test-UabsFileLocked $uvBinExe)) -or
                        (Test-UabsFileLocked $activeHeadroom.Source)) {
                      $stillInUse = $true
                    }
                    if (-not $stillInUse) {
                      $lockPrefix = if ($toolVenvDir) { ([IO.Path]::GetFullPath($toolVenvDir).TrimEnd('\') + '\') } else { '' }
                      $actFull = [IO.Path]::GetFullPath($activeHeadroom.Source)
                      foreach ($proc in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
                        if (-not $proc.ExecutablePath) { continue }
                        $ep = [IO.Path]::GetFullPath($proc.ExecutablePath)
                        if ($ep.Equals($actFull, [StringComparison]::OrdinalIgnoreCase) -or
                            ($lockPrefix -and $ep.StartsWith($lockPrefix, [StringComparison]::OrdinalIgnoreCase))) {
                          $stillInUse = $true; break
                        }
                      }
                    }
                  }
                  if ($existingWorks -and $stillInUse) {
                    $lockTarget = if ($toolVenvDir) { $toolVenvDir } else { $activeHeadroom.Source }
                    Write-UabsWarn ("$($comp.name) $uvCurrent is in use by a running AI app; keeping $uvCurrent for now. Close every AI app and re-run to upgrade to $uvWanted. Nothing else in this install was affected.")
                    Set-UabsUserEnv $cliEnv $activeHeadroom.Source
                    $installed[$id] = @{ status = 'skipped-in-use'; exe = $activeHeadroom.Source; version = $uvCurrent; wanted_version = $uvWanted; locked = @($lockTarget) }
                    if ($id -eq 'headroom') { $installed[$id].headroom = $activeHeadroom.Source }
                    $uvSkippedInUse = $true
                  }
                }
              }
              # Only a serious uv failure is final: when uv is absent the pip and
              # wheel fallbacks below are the intended route (a fresh PC has the
              # shared Python but no uv).
              if (-not $uvSkippedInUse -and -not $ok -and $env:UABS_PYTHON -and $uv) {
                throw "${id}: installation failed with the selected shared Python. No alternate interpreter was downloaded and no packages were added to the base runtime."
              }
              if (-not $uvSkippedInUse -and -not $ok -and $asset -and $asset.EndsWith('.whl') -and $py) {
                Write-Host "  pip install $asset"
                $env:PYTHONPATH = ''
                $wheelSpec = $asset + $extras
                # Invoke-UabsNative keeps pip's stderr ("already satisfied", the
                # pip-version notice) from surfacing as a NativeCommandError.
                if ($py -eq 'py') { $ok = Invoke-UabsNative 'py' (@('-3','-m','pip','install','--user',$wheelSpec)) }
                else { $ok = Invoke-UabsNative $py @('-m','pip','install','--user',$wheelSpec) }
              }
              if (-not $uvSkippedInUse -and -not $ok -and $py) {
                $spec = $packageSpec
                $env:PYTHONPATH = ''
                if ($py -eq 'py') { $ok = Invoke-UabsNative 'py' (@('-3','-m','pip','install','--user',$spec)) }
                else { $ok = Invoke-UabsNative $py @('-m','pip','install','--user',$spec) }
              }
              if (-not $uvSkippedInUse -and $ok -and -not $hrInstalled -and $py) {
                $scriptsProbe = "import os,sysconfig; print(os.path.join(sysconfig.get_path('scripts', scheme='nt_user'), '$cliName.exe'))"
                $probeArgs = if ($py -eq 'py') { @('-3','-c',$scriptsProbe) } else { @('-c',$scriptsProbe) }
                $candidate = @(& $py @probeArgs 2>$null | Where-Object { $_ } | Select-Object -Last 1)
                if ($candidate.Count -and (Test-Path -LiteralPath $candidate[0] -PathType Leaf)) { $hrInstalled = [string]$candidate[0] }
              }
        if ($uvSkippedInUse) {
          # Already recorded skipped-in-use above.
        } elseif ($ok) {
          $hr = $hrInstalled
          if (-not $hr) { try { $hr = (Get-Command $cliName -EA SilentlyContinue).Source } catch {} }
          if ($hr) { Set-UabsUserEnv $cliEnv $hr }
          $installed[$id] = @{ status=$installMethod; exe=$hr; version=$comp.version }
          if ($id -eq 'headroom') { $installed[$id].headroom = $hr }
          if (-not $hr) { $installed[$id].status = 'failed'; Write-UabsBad "$($comp.name) installed but $cliName does not resolve" }
          else { Write-UabsOk "$($comp.name) installed: $hr" }
        } else {
          Write-UabsBad "$($comp.name) install failed (need Python)"
          $installed[$id] = @{ status='failed' }
        }
      }
      'skills-copy' {
        # The plugin tree is now installed NATIVE per provider by the "Native
        # plugins" section above (Grok/Hermes/Codex real installs, Claude
        # detect-only, Kimi unsupported). The old unregistered
        # plugins\uabs-bundled\<id> drop for Claude was dead weight - Claude
        # never loaded it - so it is gone; the native section moves any
        # existing drop to the backup dir instead of deleting it.
        $installed[$id] = @{ status='native-or-skills' }
        Write-UabsOk "$id handled by the native-plugin section (fallback: copied skills)"
      }
      'zip-extract' {
        $asset = Get-ComponentAssetPath -Comp $comp
        if (-not $asset) {
          Write-UabsBad "No asset for $id - run TOOLS\Update-From-GitHub.ps1 -$id or check network"
          $installed[$id] = @{ status='missing-asset' }
          continue
        }
        $target = Expand-UabsEnvPath $comp.target_dir
        $stage = Join-Path $env:TEMP "uabs-extract-$id-$(Get-Random)"
        New-Item -ItemType Directory -Force -Path $stage | Out-Null
        try {
          Expand-UabsZip -Zip $asset -Dest $stage
          $rootExtract = Resolve-UabsSingleRoot $stage
          if ($id -eq 'codebase-memory') {
            $existing = Find-UabsCodebaseMemoryExe
            if ($existing -and -not (Test-UabsPathWithin $existing $target)) {
              $want = [string]$comp.version
              $have = Get-UabsBinaryVersion $existing
              if (-not $have) { $have = Get-UabsProcessVersion $existing }
              $cmp = if ($have) { Compare-UabsDottedVersion $have $want } else { $null }
              # Same contract as houseCARL and Spooky: refresh a stale external
              # install, keep a level-or-newer one, never downgrade.
              if ($null -ne $cmp -and $cmp -lt 0) {
                $backupRoot = Join-Path $env:LOCALAPPDATA ('Ultimate-AI-Starter-Bundle\backups\codebase-memory-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
                New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
                Copy-Item -LiteralPath $existing -Destination $backupRoot -Force
                [void](Stop-UabsProcessUsingExecutable $existing)
                $srcExe = Find-UabsFileUnder $rootExtract 'codebase-memory-mcp.exe' 6
                if (-not $srcExe) { throw 'codebase-memory-mcp.exe not in the bundled archive' }
                Copy-Item -LiteralPath $srcExe -Destination $existing -Force
                $now = Get-UabsProcessVersion $existing
                Set-UabsUserEnv 'CODEBASE_MEMORY_MCP' $existing
                $installed[$id] = @{ status='external-updated'; exe=$existing; from=$have; to=$now }
                Write-UabsOk ("codebase-memory external install updated {0} -> {1}: {2} (backup: {3})" -f $have, $now, $existing, $backupRoot)
              }
              else {
                Set-UabsUserEnv 'CODEBASE_MEMORY_MCP' $existing
                $installed[$id] = @{ status='external-current'; exe=$existing; version=$have }
                $label = if ($have) { "v$have" } else { 'version unknown' }
                Write-UabsOk ("codebase-memory external install kept ({0}, bundle has v{1}): {2}" -f $label, $want, $existing)
              }
            }
              else {
                New-Item -ItemType Directory -Force -Path $target | Out-Null
                $destExe = Join-Path $target 'codebase-memory-mcp.exe'
                if ((Test-Path -LiteralPath $destExe) -and (Test-UabsFileLocked $destExe)) {
                  $stopped = Stop-UabsProcessUsingExecutable $destExe
                  if (-not $stopped -or (Test-UabsFileLocked $destExe)) {
                    throw 'codebase-memory exe is locked and its exact owning process could not be stopped safely'
                  }
                  Write-UabsOk 'codebase-memory MCP process stopped for binary refresh; providers will reconnect on demand'
                }
                Copy-UabsRoboSafe -From $rootExtract -To $target -CriticalFiles @('codebase-memory-mcp.exe')
                $exe = Join-Path $target 'codebase-memory-mcp.exe'
                if (-not (Test-Path $exe)) { $exe = Find-UabsFileUnder $target 'codebase-memory-mcp.exe' 4 }
                if (-not $exe) { throw 'codebase-memory-mcp.exe missing after extract' }
                Set-UabsUserEnv 'CODEBASE_MEMORY_MCP' $exe
                $installed[$id] = @{ status = 'installed-or-updated'; exe = $exe }
                Write-UabsOk ("codebase-memory installed/updated -> " + $exe)
              }
            # A stale copy earlier on PATH silently shadows the binary just
            # installed: callers and hardcoded hooks keep running the old one, so
            # an update can report success and change nothing. Reconcile it under
            # the same rule as an external install - older refreshed, newer kept.
            $pathCopy = (Get-Command 'codebase-memory-mcp' -ErrorAction SilentlyContinue).Source
            if ($pathCopy -and (Test-Path -LiteralPath $pathCopy) -and -not (Test-UabsPathWithin $pathCopy $target)) {
              $pHave = Get-UabsProcessVersion $pathCopy
              $wantVer = [string]$comp.version
              $pCmp = if ($pHave) { Compare-UabsDottedVersion $pHave $wantVer } else { $null }
              if ($null -ne $pCmp -and $pCmp -lt 0) {
                $bak = $pathCopy + '.bak-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
                Copy-Item -LiteralPath $pathCopy -Destination $bak -Force
                $newExe = Join-Path $target 'codebase-memory-mcp.exe'
                try { Copy-Item -LiteralPath $newExe -Destination $pathCopy -Force }
                catch {
                  [void](Stop-UabsProcessUsingExecutable $pathCopy)
                  Start-Sleep -Seconds 2
                  Copy-Item -LiteralPath $newExe -Destination $pathCopy -Force
                }
                Write-UabsOk ("codebase-memory PATH copy updated {0} -> {1}: {2} (backup: {3})" -f $pHave, $wantVer, $pathCopy, $bak)
              }
            }
          }
          elseif ($id -eq 'rtk') {
            $installed[$id] = Install-UabsRtkExecutable -Source (Join-Path $rootExtract $comp.exe_rel) `
              -Destination (Join-Path $target $comp.exe_rel) -ExpectedVersion $comp.version
            Write-UabsOk ("rtk " + $installed[$id].version + ' installed and verified')
          }
          else {
            # A component whose binary is CURRENTLY RUNNING cannot be
            # overwritten, and robocopy's answer to that is exit code 8, which
            # Copy-UabsRobo turns into a throw, which aborts the ENTIRE
            # install. Measured 2026-08-27: four github-mcp-server processes
            # were alive as MCP servers for open Claude/Codex/Grok/Kimi/Hermes
            # sessions, and running the installer produced
            #   INSTALL FAILED
            #   robocopy failed exit=8 from=...uabs-extract-github-mcp-server...
            # That is the ordinary case -- a user runs the installer with their
            # AI apps open -- and it took the whole run down over one file.
            #
            # houseCARL and codebase-memory already handle this; this generic
            # branch, which every other zip component falls through to, did
            # not. Same treatment: stop the exact owning process, and if it
            # still will not release, SKIP this one component with a loud
            # warning rather than failing everything around it.
            $lockedExes = @()
            if (Test-Path -LiteralPath $target -PathType Container) {
              foreach ($e in @(Get-ChildItem -LiteralPath $target -Recurse -File -Filter '*.exe' -EA SilentlyContinue)) {
                if (Test-UabsFileLocked $e.FullName) { $lockedExes += $e.FullName }
              }
            }
            foreach ($le in $lockedExes) {
              try { [void](Stop-UabsProcessUsingExecutable $le) } catch { }
            }
            $stillLocked = @($lockedExes | Where-Object { Test-UabsFileLocked $_ })
            if ($stillLocked.Count) {
              $installed[$id] = @{
                status = 'skipped-in-use'
                root   = $target
                locked = @($stillLocked)
              }
              Write-UabsWarn ($id + ': binary in use, left at the installed version -- ' +
                (($stillLocked | ForEach-Object { Split-Path -Leaf $_ }) -join ', '))
              Write-Host '     Close every AI app (their MCP servers hold this file) and re-run to update it.' -ForegroundColor DarkGray
              Write-Host '     Nothing else in this install was affected.' -ForegroundColor DarkGray
            } else {
              Copy-UabsRobo -From $rootExtract -To $target
              $componentState = @{ status='installed'; root=$target }
              if ($comp.exe_rel) {
                $installedExe = Join-Path $target $comp.exe_rel
                if (-not (Test-Path -LiteralPath $installedExe -PathType Leaf)) {
                  throw "$id executable missing after extract: $installedExe"
                }
                $componentState.exe = $installedExe
              }
              $installed[$id] = $componentState
            }
          }
        } finally {
          Remove-Item -LiteralPath $stage -Recurse -Force -EA SilentlyContinue
        }
      }
      # ---- extras: skills fetched from a git repo -------------------------
      # Layout differs per repo: some ARE one skill (skill_folder), some ship a
      # skills/ directory of several (skills_subdir). Both land in every
      # selected provider's skills folder, which is what all five CLIs read.
      'skills-git' {
        $wanted = @($Providers | Where-Object { $comp.providers -contains $_ })
        if (-not $wanted) { Write-UabsWarn "${id}: no selected provider wants it"; $installed[$id] = @{ status='skipped' }; continue }
        $stage = Join-Path $env:TEMP "uabs-skillsgit-$id-$(Get-Random)"
        try {
          if (Get-Command git -EA SilentlyContinue) {
            # git writes "Cloning into ..." to stderr even on success; with
            # $ErrorActionPreference='Stop' that would surface as a failure.
            $prevEap = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            try {
              & git clone --depth 1 --quiet $comp.git_url $stage 2>&1 | ForEach-Object { Write-Host ("     " + $_) }
              $gitCode = $LASTEXITCODE
            } finally { $ErrorActionPreference = $prevEap }
            if ($gitCode -ne 0) { throw "git clone exited $gitCode for $($comp.git_url)" }
          } else {
            # No git: fall back to the branch tarball via the release/zip path.
            $zip = Join-Path $cache "$id-main.zip"
            $u = "https://github.com/$($comp.github.owner)/$($comp.github.repo)/archive/refs/heads/main.zip"
            Save-UabsUrl -Url $u -OutFile $zip
            Expand-UabsZip -Zip $zip -Dest $stage
            $stage = Resolve-UabsSingleRoot $stage
          }
          if (-not (Test-Path $stage)) { throw "fetch failed for $id" }
          $pairs = @()
          if ($comp.skills_subdir) {
            $srcRoot = Join-Path $stage $comp.skills_subdir
            if (-not (Test-Path $srcRoot)) {
              # Upstreams move their skills folder (obsidian-skills went to
              # plugins/obsidian/skills). Find the one folder of SKILL.md
              # children before failing, so a layout change is not an abort.
              $leaf = Split-Path -Leaf $comp.skills_subdir
              $found = @(Get-ChildItem -LiteralPath $stage -Directory -Recurse -Depth 3 -Filter $leaf -EA SilentlyContinue |
                Where-Object { $_.FullName -notmatch '[\\/]\.git([\\/]|$)' -and @(Get-ChildItem -LiteralPath $_.FullName -Filter SKILL.md -Recurse -Depth 1 -File -EA SilentlyContinue).Count })
              if ($found.Count -ne 1) { throw "${id}: expected '$($comp.skills_subdir)' in the repo ($($found.Count) moved candidates)" }
              Write-UabsWarn ("{0}: '{1}' moved upstream; using {2}" -f $id, $comp.skills_subdir, $found[0].FullName.Substring($stage.Length).TrimStart('\','/'))
              $srcRoot = $found[0].FullName
            }
            foreach ($sk in Get-ChildItem $srcRoot -Directory) { $pairs += @{ name = $sk.Name; path = $sk.FullName } }
          } else {
            $pairs += @{ name = $comp.skill_folder; path = $stage }
          }
          # The bundle vendors a snapshot of several of these skills in
          # _CANONICAL-SKILLS, and the final doctor verifies every provider
          # skill against what the bundle shipped. Copying an upstream clone
          # over the top makes those two facts disagree: the doctor reported six
          # skills stale/modified on five providers and failed the install, for
          # a switch this installer documents and offers. One owner per skill --
          # canonical owns what it ships, and this component installs the rest.
          $canonRoot = Join-Path $PackRoot '_CANONICAL-SKILLS'
          $ownedByCanonical = @()
          if (Test-Path -LiteralPath $canonRoot) {
            $ownedByCanonical = @(Get-ChildItem -LiteralPath $canonRoot -Directory -EA SilentlyContinue |
              Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') } |
              ForEach-Object { $_.Name })
          }
          $retiredJson = Join-Path $PackRoot 'BUNDLED-TOOLS\RETIRED-SKILLS.json'
          if (Test-Path -LiteralPath $retiredJson -PathType Leaf) {
            try {
              $retiredData = (Get-Content -LiteralPath $retiredJson -Raw -Encoding UTF8) | ConvertFrom-Json
              $ownedByCanonical += @($retiredData.retired | ForEach-Object { [string]$_.name } | Where-Object { $_ })
            } catch { }
          }
          $skipped = @($pairs | Where-Object { $ownedByCanonical -contains $_.name } | ForEach-Object { $_.name })
          $pairs = @($pairs | Where-Object { $ownedByCanonical -notcontains $_.name })
          if ($skipped.Count) {
            Write-UabsInfo ("{0}: already vendored by this pack, not overwritten: {1}" -f $id, ($skipped -join ', '))
          }
          if (-not $pairs.Count) {
            Write-UabsOk ("${id}: every skill it provides is already vendored; nothing to copy")
            $installed[$id] = @{ status='vendored'; skills=@($skipped); providers=@() }
          } else {
            foreach ($prov in $wanted) {
              $destRoot = Get-UabsProviderSkillsDir -Provider $prov -Catalog $catalog
              foreach ($pair in $pairs) {
                Copy-UabsRobo -From $pair.path -To (Join-Path $destRoot $pair.name)
              }
              Write-UabsOk ("$id -> $prov ({0} skill(s))" -f $pairs.Count)
            }
            $installed[$id] = @{ status='installed'; skills=@($pairs.name); vendored=@($skipped); providers=$wanted }
          }
          if ($comp.scope_note) { Add-UabsDetails -Title "$id scope" -Lines @($comp.scope_note) }
        } catch {
          Write-UabsBad ("$id failed: " + $_.Exception.Message)
          $installed[$id] = @{ status='failed'; error=$_.Exception.Message }
        } finally {
          Remove-Item -LiteralPath $stage -Recurse -Force -EA SilentlyContinue
        }
      }

      # ---- extras: Claude Code plugin --------------------------------------
      'claude-plugin' {
        # HARD LOCK: never install Claude-only plugins for other providers
        if ($id -eq 'claude-mem' -or ($comp.providers -and ($comp.providers -notcontains 'Grok') -and ($comp.providers -contains 'Claude') -and ($comp.providers.Count -eq 1))) {
          if ($Providers -notcontains 'Claude') {
            Write-UabsWarn "$id is Claude Code ONLY - skipped (not for Grok/Codex/Kimi/Hermes)"
            $installed[$id] = @{ status='skipped-claude-only' }
            continue
          }
        }
        if ($Providers -notcontains 'Claude') { Write-UabsWarn "$id is Claude Code only - skipped"; $installed[$id] = @{ status='skipped' }; continue }
        # claude-mem worker needs Bun (bun:sqlite). Without it Claude shows red MCP errors.
        if ($id -eq 'claude-mem') {
          $bunExe = Find-UabsBunExecutable
          if (-not $bunExe) {
            Write-UabsWarn 'claude-mem requires Bun (https://bun.sh). Install Bun, open a NEW shell, then re-run the installer.'
            Write-UabsWarn 'Without Bun the plugin installs but MCP tools go red (worker cannot start).'
            $installed[$id] = @{ status='skipped-no-bun'; note='install Bun then re-run' }
            continue
          } else {
            $env:BUN = $bunExe
            $env:PATH = (Split-Path $bunExe -Parent) + ';' + $env:PATH
            Write-UabsOk 'Bun present (required for claude-mem worker)'
          }
        }
        if (-not (Get-Command npx -EA SilentlyContinue)) {
          Write-UabsWarn "$id needs Node/npx. Install Node, then: npx $($comp.npx_install -join ' ')"
          $installed[$id] = @{ status='skipped-no-node' }
          continue
        }
        try {
          if (-not (Invoke-UabsNative 'npx' @($comp.npx_install))) { throw "npx exited with code $LASTEXITCODE" }
          if ($id -eq 'claude-mem') {
            if (-not (Invoke-UabsNative 'npx' @('claude-mem','telemetry','disable'))) { throw 'claude-mem telemetry opt-out failed' }
            if (-not (Invoke-UabsNative 'npx' @('claude-mem','start'))) { throw 'claude-mem worker failed to start' }
          }
          $installed[$id] = @{ status='installed'; via='npx' }
          Write-UabsOk "$id installed (restart Claude Code to load the plugin)"
          if ($comp.scope_note) { Add-UabsDetails -Title "$id scope" -Lines @($comp.scope_note) }
        } catch {
          Write-UabsWarn ("$id via npx failed. In Claude Code run: /plugin marketplace add $($comp.marketplace[0])  then  /plugin install $($comp.marketplace[1])")
          $installed[$id] = @{ status='manual'; error=$_.Exception.Message }
        }
      }

      # ---- extras: npx-launched MCP servers --------------------------------
      # Nothing is installed; npx resolves the package on first launch. We only
      # write the server block into each provider's MCP config. One built from a pinned commit
      # (TOOLS\pinned_mcp.py) is never registered globally, so it ends in the same first branch.
      { $_ -in @('mcp-npx', 'mcp-git-build') } {
        $wanted = @($Providers | Where-Object { $comp.providers -contains $_ })
        if (-not $wanted) { Write-UabsWarn "${id}: not wanted by any selected provider"; $installed[$id] = @{ status='skipped' }; continue }
        if ($comp.PSObject.Properties.Name -contains 'auto_register' -and $comp.auto_register -eq $false) {
          $aliases = @($id, ($id -replace '-mcp$', '')) | Select-Object -Unique
          $cleaned = @(Remove-UabsGlobalMcpRegistration -Ids $aliases -FromProviders $wanted)
          Write-UabsOk "${id}: available through project-scoped profile '$($comp.profile)'; not registered globally"
          $installed[$id] = @{ status='profile-only'; profile=$comp.profile; cleaned_global=$cleaned }
          continue
        }
        if (-not (Get-Command npx -EA SilentlyContinue)) {
          Write-UabsWarn "$id needs Node/npx - skipping registration so we do not write a broken MCP entry"
          $installed[$id] = @{ status='skipped-no-node' }
          continue
        }
        $envMap = $null
        $keyName = $comp.api_key_env
        if ($keyName) {
          $keyVal = [Environment]::GetEnvironmentVariable($keyName, 'User')
          if (-not $keyVal) { $keyVal = [Environment]::GetEnvironmentVariable($keyName, 'Process') }
          if ($keyVal) {
            $envMap = @{ $keyName = $keyVal }
          } elseif ($comp.api_key_optional -and $comp.keyless_registration -eq 'skip' -and -not $RegisterKeylessExtras) {
            # Installed is not registered. A server whose keyless surface is a
            # small fraction of its schema costs full price for a sliver of
            # capability -- firecrawl-mcp keyless is 2 usable tools out of 25,
            # ~9,080 schema-token estimate, duplicating a native capability. Through
            # 7.9.8 -WithExtras registered it anyway and said so in one line
            # nobody reads. Note this is an mcp-npx component: registering IS
            # installing, because npx resolves the package on first launch. So
            # nothing is cached here and nothing is lost -- the entry simply
            # waits for the key that makes the server worth carrying.
            Write-UabsWarn "${id}: NOT registered (no $keyName)"
            if ($comp.keyless_skip_reason) { Write-Host ("     " + $comp.keyless_skip_reason) -ForegroundColor DarkGray }
            Write-Host ("     Enable: setx $keyName ""<key>"" then re-run the installer") -ForegroundColor DarkGray
            Write-Host ("     Or register it keyless anyway: -RegisterKeylessExtras") -ForegroundColor DarkGray
            $aliases = @($id, ($id -replace '-mcp$', '')) | Select-Object -Unique
            $cleaned = @(Remove-UabsGlobalMcpRegistration -Ids $aliases -FromProviders $wanted)
            $installed[$id] = @{ status='not-registered-no-key'; needs=$keyName; cleaned_global=$cleaned }
            continue
          } elseif ($comp.api_key_optional) {
            Write-UabsWarn "${id}: no $keyName - registering anyway ($($comp.keyless_note))"
          } else {
            # Optional extra that needs the user's own paid key: nothing to fix.
            Write-UabsInfo "${id}: optional, needs your own $keyName - skipped"
            $aliases = @($id, ($id -replace '-mcp$', '')) | Select-Object -Unique
            $cleaned = @(Remove-UabsGlobalMcpRegistration -Ids $aliases -FromProviders $wanted)
            $installed[$id] = @{ status='skipped-no-key'; needs=$keyName; cleaned_global=$cleaned }
            continue
          }
        }
        # Optional extra CLI args from a user env var (v7.5.6). Lets an MCP
        # component be pointed at a user-chosen binary without a code change;
        # playwright-mcp uses it for --executable-path so it does not force
        # Google Chrome on people who run Opera GX / Brave / Vivaldi / etc.
        $npxArgs = @($comp.npx_args)
        $extraEnv = $comp.extra_args_env
        if ($extraEnv) {
          $extraVal = [Environment]::GetEnvironmentVariable($extraEnv, 'User')
          if (-not $extraVal) { $extraVal = [Environment]::GetEnvironmentVariable($extraEnv, 'Process') }
          if ($extraVal) {
            foreach ($part in @($comp.extra_args_template)) {
              $npxArgs += ($part -replace [regex]::Escape('{value}'), $extraVal)
            }
            Write-UabsOk ("$id extra args from $extraEnv : " + (($npxArgs | Select-Object -Skip $comp.npx_args.Count) -join ' '))
          } else {
            # No override: a --executable-path server (playwright-mcp) defaults to
            # the Chrome channel and fails where Chrome is absent, so probe a
            # stock Chrome/Edge instead of registering a server that cannot start.
            $browserExe = $null
            if (@($comp.extra_args_template) -contains '--executable-path') { $browserExe = Find-UabsBrowserExe }
            if ($browserExe) {
              foreach ($part in @($comp.extra_args_template)) {
                $npxArgs += ($part -replace [regex]::Escape('{value}'), $browserExe)
              }
              Write-UabsWarn "${id}: $extraEnv not set - auto-detected stock browser for --executable-path: $browserExe (set $extraEnv to override)"
            } else {
              Write-UabsWarn "${id}: $extraEnv not set - using defaults ($($comp.id) may fall back to Google Chrome; set it to your browser exe to override)"
            }
          }
        }
        $regs = @()
        foreach ($prov in $wanted) {
          switch ($prov) {
            'Grok'  {
              # grok-cli wedges at eight servers running. Add-Reasoning-MCPs and
              # Set-McpProfile both check this ceiling; the extras branch did
              # not, and walked Grok past it with no message.
              $grokCfg = Join-Path $env:USERPROFILE '.grok\config.toml'
              $grokDeclared = (Test-Path -LiteralPath $grokCfg) -and
                (Test-UabsTomlTableDeclared -Text ([IO.File]::ReadAllText($grokCfg)) -Section 'mcp_servers' -Id $id)
              if (-not $grokDeclared -and (Get-UabsGrokMcpCount) -ge $GrokMcpBudget) {
                Write-UabsWarn ("{0}: Grok already has {1} MCP server(s) (budget {2}); not added." -f $id, (Get-UabsGrokMcpCount), $GrokMcpBudget)
                Write-UabsWarn ('  Remove one from ~/.grok/config.toml, or re-run with -GrokMcpBudget 7 if no plugin adds one.')
              } else {
                Update-UabsGrokMcpBlock -Name $id -Command $comp.npx_command -ArgList $npxArgs -EnvMap $envMap -Startup 120 -Tool 6000 -SkipIfPresent
                $regs += 'Grok'
              }
            }
            'Codex' {
              $cfg = Join-Path (Get-UabsProviderHome -Provider Codex -Catalog $catalog) 'config.toml'
              Update-UabsGrokMcpBlock -Name $id -Command $comp.npx_command -ArgList $npxArgs -EnvMap $envMap -Startup 120 -Tool 6000 -SkipIfPresent -ConfigPath $cfg
              $regs += 'Codex'
            }
            'Claude' {
              # `claude mcp add` leaves an entry of this name as it is, whoever wrote it.
              $has = $null
              $claudeCfg = Join-Path $env:USERPROFILE '.claude.json'
              if (Test-Path -LiteralPath $claudeCfg -PathType Leaf) {
                try { $has = (ConvertFrom-UabsJsonText ([IO.File]::ReadAllText($claudeCfg)))['mcpServers'][$id] } catch { $has = $null }
              }
              if ($has -is [System.Collections.IDictionary] -and -not (Test-UabsBundleLaunch -Server @{ id = $id } -Launch (Get-UabsEntryLaunch $has))) {
                Write-UabsOwnEntryKept 'Claude' $id
              } elseif (Get-Command claude -EA SilentlyContinue) {
                $addArgs = @('mcp', 'add', '--scope', 'user')
                if ($envMap) { foreach ($k in $envMap.Keys) { $addArgs += @('--env', ("{0}={1}" -f $k, $envMap[$k])) } }
                $addArgs += @($id, '--', $comp.npx_command) + $npxArgs
                [void](Invoke-UabsNative 'claude' $addArgs)
                $regs += 'Claude'
              } else {
                Write-UabsWarn "$id for Claude: run  claude mcp add --scope user $id -- $($comp.npx_command) $($npxArgs -join ' ')"
              }
            }
            'Kimi' {
              $kimiCfg = Join-Path $env:USERPROFILE '.kimi-code\mcp.json'
              if (Test-Path -LiteralPath (Split-Path -Parent $kimiCfg)) {
                # Adding by catalog id is blind to the same server already
                # present under another name, which is how Hermes ended up with
                # both `playwright` and `playwright-mcp`. Match the package.
                $existingText = if (Test-Path -LiteralPath $kimiCfg) { [IO.File]::ReadAllText($kimiCfg) } else { '' }
                $dupe = Find-UabsServerByPackage -ConfigText $existingText -PackageBase (Get-UabsNpxPackageBase -Arguments $npxArgs)
                if ($dupe -and $dupe -ne $id) {
                  Write-UabsWarn ("{0}: Kimi already runs this package as '{1}', not adding a second entry" -f $id, $dupe)
                } else {
                  $spec = @{ id = $id; command = $comp.npx_command; args = $npxArgs; note = $id; key = $keyName }
                  [void](Add-UabsMcpJson -Path $kimiCfg -Section 'mcpServers' -Servers @($spec) -Provider 'Kimi' -Refresh -KeepUserState)
                  $regs += 'Kimi'
                }
              } else {
                Write-UabsWarn "${id}: Kimi not installed, skipped"
              }
            }
            'Hermes' {
              $hp = Get-UabsHermesPaths
              if ($hp.Exe -and (Test-Path -LiteralPath $hp.Exe -PathType Leaf)) {
                $existingText = if (Test-Path -LiteralPath $hp.Config) { [IO.File]::ReadAllText($hp.Config) } else { '' }
                $dupe = Find-UabsServerByPackage -ConfigText $existingText -PackageBase (Get-UabsNpxPackageBase -Arguments $npxArgs)
                if ($dupe -and $dupe -ne $id) {
                  Write-UabsWarn ("{0}: Hermes already runs this package as '{1}', not adding a second entry" -f $id, $dupe)
                } else {
                  $spec = @{ id = $id; command = $comp.npx_command; args = $npxArgs; note = $id; key = $keyName }
                  [void](Add-UabsMcpHermes -Servers @($spec) -Refresh -KeepUserState)
                  $regs += 'Hermes'
                }
              } else {
                Write-UabsWarn "${id}: Hermes not installed, skipped"
              }
            }
            'GrokBot' {
              $gbTarget = (Get-UabsMcpTargets)['GrokBot']
              if ($gbTarget) {
                $gbDir = Split-Path -Parent $gbTarget.Path
                if ($gbDir -and -not (Test-Path -LiteralPath $gbDir)) { New-Item -ItemType Directory -Force -Path $gbDir | Out-Null }
                $spec = @{ id = $id; command = $comp.npx_command; args = $npxArgs; note = $id; key = $keyName }
                [void](Add-UabsMcpJson -Path $gbTarget.Path -Section $gbTarget.Section -Servers @($spec) -Provider 'GrokBot' -Refresh -KeepUserState)
                $regs += 'GrokBot'
              }
            }
            default {
              # Reached only by a provider this pack does not know how to write.
              # Printing the block is a handoff, and it is the last resort, not
              # the plan -- Hermes and Kimi used to land here and silently got
              # nothing while the catalog claimed five providers.
              Write-UabsWarn ("{0}: add this MCP block to {1} yourself:" -f $id, $prov)
              Write-Host ("      command = ""{0}""  args = [{1}]" -f $comp.npx_command, (($npxArgs | ForEach-Object { '"' + $_ + '"' }) -join ', '))
            }
          }
        }
        $regs = @($regs | Where-Object { -not $script:UabsKeptEntries.ContainsKey("$_|$id") })
        $installed[$id] = @{ status='registered'; providers=$regs; key=$keyName }
        if ($regs.Count) { Write-UabsOk ("$id registered for: " + ($regs -join ', ')) }
        if ($comp.scope_note) { Add-UabsDetails -Title "$id scope" -Lines @($comp.scope_note) }
      }

      default { Write-UabsWarn "No installer for $($comp.install)" }
    }
  }

  # Never print an upstream init command here: it enables the broad rewrite
  # table. The bundle-owned hook installed below has a measured allowlist.
  if ($installed['rtk']) {
    Add-UabsDetails -Title 'rtk routing' -Lines @(
      'rtk is installed - safe routing covers status + standalone pytest/cargo/go tests.',
      'Broad upstream hooks remain off; diff/log/show/find/read/search and mutating Git stay raw.',
      'Use rtk explicitly for other noisy output, then verify savings with `rtk gain`.')
  }
}

# ---------- Grok compat cells (always, before any MCP decision) ----------
# Grok ships Claude-Code compatibility ON: it adopts ~/.claude skills, agents,
# plugins (with their hooks and .mcp.json), ~/.claude.json and settings.json.
# The hook and MCP halves of that were measured as pure cost - see
# GROK-MCP-TROUBLESHOOTING.md. Skills/rules/agents compat stays on.
if (-not $SkillsOnly -and ($Providers -contains 'Grok')) {
  Write-UabsStep "Grok Claude-compat cells"
  try {
    Set-UabsGrokCompatCells
  } catch { Write-UabsWarn ("Grok compat cells: " + $_.Exception.Message) }
}

# ---------- MCP wire (Grok) ----------
if (-not $SkipGrokMcp -and -not $SkipMcpWire -and -not $SkillsOnly -and ($Providers -contains 'Grok')) {
  Write-UabsStep "Wiring Grok MCP servers"
  $hr = Get-UabsHeadroomCommand
  if ($hr -and (Test-Path $hr)) {
    Update-UabsGrokMcpBlock -Name 'headroom' -Command $hr -ArgList @('mcp','serve') -Startup 60 -Tool 600 -SkipIfPresent
  } elseif ($hr) {
    # might be bare command name
    Update-UabsGrokMcpBlock -Name 'headroom' -Command 'headroom' -ArgList @('mcp','serve') -Startup 60 -Tool 600 -SkipIfPresent
  }
  Write-UabsOk 'Skyrim MCPs stay out of the global Grok config; game profiles own activation'
}
elseif (-not $SkillsOnly -and ($Providers -contains 'Grok')) {
  Write-UabsWarn 'Grok MCP wiring skipped (-SkipGrokMcp).'
}

# grok-cli 1.0.4 wedges startup at eight RUNNING MCP servers (measured: 7 running
# = 0ms wait, 8 = ~34900ms and the process never exits). Plugin-provided servers
# count toward that but never appear in config.toml, so budget 6 configured.
if (-not $SkillsOnly -and ($Providers -contains 'Grok')) {
  $grokCfg = Join-Path $env:USERPROFILE '.grok\config.toml'
  if (Test-Path -LiteralPath $grokCfg) {
    # [ \t\r]* not [ \t]*: config.toml is CRLF and .NET's multiline $ matches
    # before the \n, so a trailing \r fails the anchor and the count reads 0.
    $srvCount = ([regex]::Matches(([IO.File]::ReadAllText($grokCfg)), '(?m)^[ \t]*\[mcp_servers\.[A-Za-z0-9_-]+\][ \t\r]*$')).Count
    # grok-cli 1.0.4 wedges at EIGHT running servers. Enabled Claude plugins with
    # a .mcp.json still load even with [compat.claude] mcps = false, so each one
    # eats a slot that never appears in config.toml. Budget 6 configured.
    if ($srvCount -ge 7) {
      Write-UabsWarn ("Grok has $srvCount MCP servers configured. Eight RUNNING wedges grok-cli 1.0.4, and enabled Claude plugins add servers you cannot see here - comment some out in ~/.grok/config.toml (see GROK-MCP-TROUBLESHOOTING.md).")
    } else {
      Write-UabsOk ("Grok MCP servers: $srvCount configured (budget 6; plugin-provided servers also count)")
    }
  }
}


# ---------- Headroom + Grok (MCP only; NEVER reroute inference) ----------
# Headroom's Grok proxy authenticates against https://api.x.ai with XAI_API_KEY.
# A Grok subscription / OIDC login uses https://cli-chat-proxy.grok.com instead,
# which Headroom cannot forward - wrapping it kills the model catalog (the model
# shows as "unknown") and 401s every turn. So the installer registers the
# Headroom MCP tools and leaves inference alone.
# API-key users can opt in afterwards:  .\TOOLS\Ensure-Headroom-Grok.ps1 -Wrap
if (-not $SkillsOnly -and ($Providers -contains 'Grok')) {
  $hrEnsure = Join-Path $PackRoot 'TOOLS\Ensure-Headroom-Grok.ps1'
  if (Test-Path $hrEnsure) {
    Write-UabsStep "Headroom Grok MCP registration (auth aware; repairs a v5.0 inference wrap)"
    try {
      $hrArgs = @()
      if ($SkipMcpWire) { $hrArgs += '-SkipMcp' }
      $hrCode = Invoke-UabsChildScript -Title 'Headroom for Grok' -File $hrEnsure -ArgList $hrArgs
      if ($hrCode -ne 0 -and $null -ne $hrCode) {
        Write-UabsWarn ("Ensure-Headroom-Grok exited " + $hrCode)
      } else {
        Write-UabsOk 'Headroom registered for Grok as MCP (inference left on the native endpoint)'
        $installed['headroom-grok-mcp'] = @{ status = 'mcp-only' }
      }
    } catch {
      Write-UabsWarn ("Ensure-Headroom-Grok: " + $_.Exception.Message)
      $installed['headroom-grok-mcp'] = @{ status = 'error'; error = $_.Exception.Message }
    }
  } else {
    Write-UabsWarn 'TOOLS\Ensure-Headroom-Grok.ps1 missing from pack'
  }
}
# ---------- Skyrim Forge (Skyrim pack) ----------
# Forge is released from github.com/SenjuWoo/SkyrimForge again. CATALOG.json
# pins the release tag, asset and SHA-256; the installer uses the Full-Offline
# copy or a verified cached download, resolves ONE versionless install root,
# refreshes provider skill descriptors without global MCP registration, and
# proves `forge doctor`. The bundle's CI installs that exact release end to end,
# which is the check 7.8.0 lacked when the two repositories drifted apart.
if (-not $ToolsOnly -and -not $SkillsOnly -and -not $skyrimPackOn) {
  Write-Host '  ..  Skyrim Forge skipped: Skyrim pack is off' -ForegroundColor DarkGray
  $installed['skyrim-forge'] = @{ status='skipped'; reason='skyrim pack off' }
}
if (-not $ToolsOnly -and -not $SkillsOnly -and $skyrimPackOn) {
  # Earlier bundles owned these machine-wide entries. Keep the tools and
  # skills installed, but migrate their schemas out of unrelated sessions.
  $cleaned = @(Remove-UabsGlobalMcpRegistration -Ids @('skyrim-forge','housecarl','codebase-memory-mcp') -FromProviders $Providers)
  $installed['game-mcp-global-migration'] = @{ status='profile-only'; removed_from=$cleaned }
}

# companion_registry.py already resolves owners that were moved or renamed
# (RobloxForge -> Tools\Ai tools\Roblox-Forge) from TOOL-ROOTS.txt and
# UABS_TOOL_ROOTS. Ask it once instead of keeping a second folder-name list.
$script:UabsCompanionReport = $null
function Get-UabsCompanionEntry([string]$CompanionId) {
  if ($null -eq $script:UabsCompanionReport) {
    $script:UabsCompanionReport = @{}
    try {
      $registry = Join-Path $PackRoot 'TOOLS\companion_registry.py'
      # -SkipRuntimes / -SkillsOnly never set $runtimePython; resolve it here
      # rather than run a null command and report "no companions".
      $registryPython = $runtimePython
      if (-not $registryPython) { $registryPython = Get-UabsPythonExecutable }
      $json = & $registryPython $registry --verify --json 2>$null | Out-String
      if ($LASTEXITCODE -eq 0 -and $json) {
        foreach ($p in ($json | ConvertFrom-Json).companions.PSObject.Properties) {
          $script:UabsCompanionReport[$p.Name] = $p.Value
        }
      }
    } catch { $script:UabsCompanionReport = @{} }
  }
  return $script:UabsCompanionReport[$CompanionId]
}

# Discover separately installed game Forges without baking this maintainer's
# drive letter into a shipped provider config. Existing valid choices win.
function Set-UabsDiscoveredGameForgeRoot {
  param([string]$Variable, [string]$Marker, [string[]]$RelativeCandidates, [string]$CompanionId)
  $root = $null
  foreach ($scope in @('Process', 'User')) {
    $candidateRoot = [Environment]::GetEnvironmentVariable($Variable, $scope)
    if (-not $root -and $candidateRoot) { $root = $candidateRoot }
    if ($candidateRoot -and (Test-Path -LiteralPath (Join-Path $candidateRoot $Marker) -PathType Leaf)) {
      Set-Item -Path ("Env:" + $Variable) -Value $candidateRoot
      return $candidateRoot
    }
  }
  $stale = $root
  $candidates = @()
  if ($CompanionId) {
    $entry = Get-UabsCompanionEntry $CompanionId
    if ($entry -and $entry.state -eq 'AMBIGUOUS') {
      Write-UabsWarn ("{0}: multiple companion owners found; set {1} to the chosen root. Existing configuration retained." -f $CompanionId, $Variable)
      return $null
    }
    if ($entry -and $entry.state -eq 'INSTALLED_UNVERIFIED' -and $entry.path -and
        (Test-Path -LiteralPath (Join-Path $entry.path $Marker) -PathType Leaf)) {
      Set-UabsUserEnv $Variable $entry.path
      Set-Item -Path ("Env:" + $Variable) -Value $entry.path
      Write-UabsOk ("{0} discovered: {1}" -f $Variable, $entry.path)
      return $entry.path
    }
  }
  # Every fixed drive this PC actually has, not a guessed letter list.
  $bases = @($env:LOCALAPPDATA) + @([IO.DriveInfo]::GetDrives() | Where-Object { $_.DriveType -eq 'Fixed' -and $_.IsReady } | ForEach-Object { $_.RootDirectory.FullName })
  foreach ($base in @($bases | Where-Object { $_ } | Select-Object -Unique)) {
    foreach ($relative in $RelativeCandidates) { $candidates += (Join-Path $base $relative) }
  }
  $matches = @($candidates | Where-Object { Test-Path -LiteralPath (Join-Path $_ $Marker) -PathType Leaf } | Sort-Object -Unique)
  if ($matches.Count -gt 1) {
    Write-UabsWarn ("{0}: multiple fallback roots found; existing configuration retained." -f $Variable)
    return $null
  }
  foreach ($candidate in $matches) {
    Set-UabsUserEnv $Variable $candidate
    Set-Item -Path ("Env:" + $Variable) -Value $candidate
    if ($stale) { Write-UabsOk ("{0} moved: {1} -> {2}" -f $Variable, $stale, $candidate) }
    else { Write-UabsOk ("{0} discovered: {1}" -f $Variable, $candidate) }
    return $candidate
  }
  if ($stale) { Write-UabsWarn ("{0} points to a missing folder ({1}); no moved copy was found, so it was left as is" -f $Variable, $stale) }
  return $null
}

$robloxForge = Set-UabsDiscoveredGameForgeRoot -Variable 'ROBLOX_FORGE_ROOT' -Marker 'mcp_server\server.py' -RelativeCandidates @('RobloxForge','Apps\Roblox Tools\RobloxForge') -CompanionId 'roblox-forge'
$saintsForge = Set-UabsDiscoveredGameForgeRoot -Variable 'SAINTSROW_FORGE_ROOT' -Marker 'mcp_server\server.py' -RelativeCandidates @('SaintsRowForge','Apps\Saints Row Tools\SaintsRowForge') -CompanionId 'saintsrow-forge'
$installed['roblox-forge-discovery'] = @{ status=$(if($robloxForge){'found'}else{'not-installed'}); root=$robloxForge }
$installed['saints-row-forge-discovery'] = @{ status=$(if($saintsForge){'found'}else{'not-installed'}); root=$saintsForge }

if (-not $SkipMcpWire -and -not $SkillsOnly) {
  $mcpProfile = Join-Path $PackRoot 'TOOLS\Set-McpProfile.ps1'
  if (Test-Path -LiteralPath $mcpProfile) {
    Write-UabsStep 'Project tools'
    # A server whose registry package lacks a fix is built once from its pinned commit. The
    # profile writer and the Hermes migration move their entries to it once the file is there.
    # What is not installed here is not tried again by the profile step below.
    $noInstall = @(if ($Mode -eq 'BundledOnly') { '*' })
    if ($Mode -ne 'BundledOnly') {
      try {
        $pinPython = Get-UabsPythonExecutable
        if ($pinPython) {
          foreach ($needs in @($catalog.components | Where-Object { $_.install -eq 'mcp-git-build' -and $_.build_when_env } | ForEach-Object { [string]$_.build_when_env })) {
            $value = [Environment]::GetEnvironmentVariable($needs, 'User')
            if ($value -and -not [Environment]::GetEnvironmentVariable($needs)) { Set-Item -Path ('Env:' + $needs) -Value $value }
          }
          $prevEapPin = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
          $pinClock = [Diagnostics.Stopwatch]::StartNew()
          try { $pinLines = @(& $pinPython (Join-Path $PackRoot 'TOOLS\pinned_mcp.py') '--due' 2>&1 | ForEach-Object { [string]$_ }); $pinExit = $LASTEXITCODE } finally { $ErrorActionPreference = $prevEapPin; Add-UabsCallTime -Exe 'pinned_mcp.py' -CmdArgs @('--due') -Clock $pinClock }
          Add-UabsDetails -Title 'Pinned MCP servers' -Lines $pinLines
          if ($pinExit -ne 0) {
            Write-UabsWarn ('a pinned MCP server was not built, so its older entry stays: ' + ($pinLines -join ' | '))
            $noInstall = @($catalog.components | Where-Object { $_.install -eq 'mcp-git-build' } | ForEach-Object { [string]$_.id })
          }
        }
      } catch { Write-UabsWarn ('pinned MCP servers: ' + $_.Exception.Message) }
    }
    $providerList = $Providers -join ','
    $skipBuild = @(if ($noInstall) { '-NoInstall'; $noInstall -join ',' })
    $profileSteps = @(
      @{ Title = 'Set-McpProfile -Repair'; Args = @('-Repair', '-Providers', $providerList, '-PackRoot', $PackRoot) + $skipBuild },
      # Tool installers register their MCP server machine-wide, which loads its tool
      # list in every chat. Park those entries; the toolbox starts them on demand.
      @{ Title = 'Set-McpProfile -Park'; Args = @('-Park', '-Providers', $providerList, '-PackRoot', $PackRoot) }
    )
    if ($WorkspaceRoot) {
      $profileSteps += @{ Title = 'Set-McpProfile -Auto'; Args = @('-Auto', '-Path', $WorkspaceRoot, '-Providers', $providerList, '-PackRoot', $PackRoot) + $skipBuild }
    }
    $profileFailed = $false
    foreach ($ps in $profileSteps) {
      if ((Invoke-UabsChildScript -Title $ps.Title -File $mcpProfile -ArgList $ps.Args) -ne 0) {
        $profileFailed = $true
        Write-UabsWarn ($ps.Title + ' did not finish (its output is above)')
      }
    }
    if (-not $profileFailed) {
      Write-UabsOk 'Task tools stay out of every chat; the toolbox starts the one a task needs'
    }
  }
}

# ---------- State ----------
$stateDir = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle'
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
# The toolbox reads the bundle's server catalog from here, so it keeps working
# when this pack folder moves or an update replaces it. TOOLS\pinned_mcp.py writes it: a server
# whose build is not there (offline, failed) keeps the older row that starts.
try {
  $toolboxPython = Get-UabsPythonExecutable
  $toolboxWritten = $false
  if ($toolboxPython) {
    $prevEapT = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $toolboxLines = @(& $toolboxPython (Join-Path $PackRoot 'TOOLS\pinned_mcp.py') '--toolbox' 2>&1 | ForEach-Object { [string]$_ }); $toolboxWritten = $LASTEXITCODE -eq 0 } finally { $ErrorActionPreference = $prevEapT }
    Add-UabsDetails -Title 'Toolbox server list' -Lines $toolboxLines
  }
  if (-not $toolboxWritten) { Copy-Item -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\PROFILES.json') -Destination (Join-Path $stateDir 'toolbox-profiles.json') -Force }
} catch { Write-UabsWarn ('Toolbox catalog copy failed: ' + $_.Exception.Message) }
# Upstream watch: one scan now, in the background with no window and not awaited,
# so the first prompt after an install already has an answer. A failure here is
# ignored; the prompt hook starts the next scan when the cache is a day old.
# `scan --background` only starts the detached scan (no window, no inherited
# handles, so a log pipe on this installer is never held open) and returns.
$prevEapW = $ErrorActionPreference
try {
  $watchTool = Join-Path $stateDir 'tools\upstream_watch.py'
  $watchPython = Get-UabsPythonExecutable
  # Every project the registry knows gets its lesson-inbox/ folder and README
  # (excluded from git locally), so a finding always has somewhere to land.
  $lessonTool = Join-Path $stateDir 'tools\lesson.py'
  if ($watchPython -and (Test-Path -LiteralPath $lessonTool -PathType Leaf)) {
    $ErrorActionPreference = 'Continue'
    $lessonClock = [Diagnostics.Stopwatch]::StartNew()
    try { & $watchPython $lessonTool 'init' '--quiet' 2>&1 | Out-Null } finally { Add-UabsCallTime -Exe 'lesson.py' -CmdArgs @('init') -Clock $lessonClock }
  }
  if ($watchPython -and (Test-Path -LiteralPath $watchTool -PathType Leaf)) {
    $ErrorActionPreference = 'Continue'
    & $watchPython $watchTool 'scan' '--background' 2>&1 | Out-Null
  }
} catch { } finally { $ErrorActionPreference = $prevEapW }

# A partial run must update what it touched without forgetting everything else.
# native_plugins is always provider-scoped; components are carried forward only
# for SkillsOnly or an explicitly narrowed -Components run. A normal full tool
# pass remains authoritative and can retire old component records.
$statePath = Join-Path $stateDir 'install-state.json'
$priorState = $null
if (Test-Path -LiteralPath $statePath -PathType Leaf) {
  try {
    $priorState = [IO.File]::ReadAllText($statePath) | ConvertFrom-Json
    $priorPlugins = $priorState.native_plugins
    if ($priorPlugins) {
      foreach ($p in $priorPlugins.PSObject.Properties) {
        if (-not $nativePlugins.Contains($p.Name)) { $nativePlugins[$p.Name] = $p.Value }
      }
    }
    $partialComponentRun = $SkillsOnly -or $PSBoundParameters.ContainsKey('Components')
    if ($partialComponentRun -and $priorState.components) {
      foreach ($p in $priorState.components.PSObject.Properties) {
        if (-not $installed.Contains($p.Name)) { $installed[$p.Name] = $p.Value }
      }
    }
  } catch { Write-UabsWarn 'Could not read the previous install state; untouched partial-install records were not carried forward.' }
}
if (-not $SkillsOnly) {
  $ledgerUpdates = @()
  foreach ($id in @($installed.Keys)) {
    $row = $installed[$id]
    $ver = $null
    if ($row.version) { $ver = [string]$row.version }
    elseif ($row.spec) { $ver = [string]$row.spec }
    if ($ver) { $ledgerUpdates += @{ id = [string]$id; installed_version = $ver } }
  }
  if ($ledgerUpdates.Count) {
    try { Update-UabsComponentLedger -Updates $ledgerUpdates }
    catch { Write-UabsWarn ('Component ledger: ' + $_.Exception.Message) }
  }
}
$knownProviders = @($Providers)
if ($priorState -and $priorState.providers) { $knownProviders += @($priorState.providers) }
$stateProviders = @($script:UabsAllProviders | Where-Object { $knownProviders -contains $_ })

  $state = @{
version = $BundleVersion
  content_packs = @($packSel.Enabled)
  status = 'verifying'
  installed_utc = [DateTime]::UtcNow.ToString('o')
  mode = $Mode
  providers = $stateProviders
  components = $installed
  native_plugins = $nativePlugins
  pack_root = $PackRoot
}
if ($script:Degraded.Count) { $state.degraded = @($script:Degraded) }
$state | ConvertTo-Json -Depth 8 | Set-Content (Join-Path $stateDir 'install-state.json') -Encoding UTF8
$log | Set-Content (Join-Path $stateDir 'install-log.txt') -Encoding UTF8

# The release gate, the download rule and the Hermes gateway guard. Every provider's
# prose already says 'be thorough'; these can actually refuse.
if (-not $ToolsOnly) {
  Write-UabsStep 'Connecting everything to your AI apps'
  $gateInstaller = Join-Path $PackRoot 'TOOLS\Install-Completeness-Gate.ps1'
  $providerList = $Providers -join ','
  if (Test-Path -LiteralPath $gateInstaller) {
    if ((Invoke-UabsChildScript -Title 'Completeness gates' -File $gateInstaller -ArgList @('-Providers', $providerList)) -eq 0) {
      Write-UabsOk 'Hooks installed: release gate, download rule, Hermes gateway guard, owner-skill hint'
    } else { throw 'Required gate installation failed. See the tool output log; installation is incomplete.' }
  } else {
    throw 'Required TOOLS\Install-Completeness-Gate.ps1 is missing from the pack.'
  }

  # Claude Code adds a Co-Authored-By trailer and a PR footer, and reminds the
  # model to, unless settings turn it off; prose alone lost that fight once.
  if ($Providers -contains 'Claude') {
    $attrScript = Join-Path $PackRoot 'TOOLS\claude_settings_defaults.py'
    # The verified interpreter, never a bare `python`: a Store stub answers that
    # name and fails, and a missing name used to skip this step without a word.
    $attrPy = $null
    try { $attrPy = Get-UabsPythonExecutable } catch { }
    if ($attrPy -and (Test-Path -LiteralPath $attrScript -PathType Leaf)) {
      $prevEapT = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      $attrOut = @(& $attrPy $attrScript '--apply' 2>&1)
      $ErrorActionPreference = $prevEapT
      if ($LASTEXITCODE -eq 0) { Write-UabsOk ([string]($attrOut | Select-Object -Last 1)) }
      else { Write-UabsWarn ('Claude attribution not turned off: ' + (($attrOut | Select-Object -Last 2) -join ' | ')) }
    } else {
      Write-UabsWarn 'Claude attribution not turned off: no working Python found. Run later: python TOOLS\claude_settings_defaults.py --apply'
    }
  }

  $mcpReason = Join-Path $PackRoot 'TOOLS\Add-Reasoning-MCPs.ps1'
  if (-not $SkillsOnly -and -not $SkipMcpWire -and (Test-Path -LiteralPath $mcpReason)) {
    if ((Invoke-UabsChildScript -Title 'Always-on MCP servers' -File $mcpReason -ArgList @('-Providers', $providerList, '-Refresh', '-Quiet')) -eq 0) {
      Write-UabsOk 'Always-on MCP servers wired (context7, headroom, toolbox)'
    } else { Write-UabsWarn 'Always-on MCP servers: the registrar reported an error (Tool output log)' }
  }

  $hermesProfiles = Join-Path $PackRoot 'TOOLS\Migrate-HermesProfiles.ps1'
  # Antigravity receives canonical skills directly in ~/.gemini/config/skills.
  # Never stage bundled plugins with a synthetic root plugin.json (it shadows
  # .antigravity-plugin/plugin.json) and never hand-edit ~/.gemini/config/config.json:
  # Antigravity's language server owns config.json (userSettings, sidecars, grants),
  # and writing it from an installer bypasses live state and can break sessions.
  # Users who install plugins natively via Antigravity's Marketplace/UI keep their
  # config.json untouched, while Get-UabsAntigravityNativePluginIds still prevents
  # duplicate skill copies if a native plugin is already enabled.

  # Bundle instructions Hermes imported into its memory (machine map, pack
  # blocks, preamble) are frozen on the day of the import and repeated to every
  # profile; replace them with a pointer to the live map.
  if (-not $SkillsOnly -and -not $SkipHermesConfig -and ($Providers -contains 'Hermes')) {
    try {
      $memPython = Get-UabsPythonExecutable
      $memHome = Get-UabsProviderHome -Provider 'Hermes' -Catalog $catalog
      if ($memPython -and $memHome -and (Test-Path -LiteralPath $memHome)) {
        $prevEapMem = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        $memClock = [Diagnostics.Stopwatch]::StartNew()
        try { $memLines = @(& $memPython (Join-Path $PackRoot 'TOOLS\hermes_memory.py') '--home' $memHome '--fix' 2>&1 | ForEach-Object { [string]$_ }) } finally { $ErrorActionPreference = $prevEapMem; Add-UabsCallTime -Exe 'hermes_memory.py' -CmdArgs @('--fix') -Clock $memClock }
        Add-UabsDetails -Title 'Hermes memory' -Lines $memLines
        $memFixed = @($memLines | Where-Object { $_ -match 'cleaned, backup' }).Count
        if ($memFixed) { Write-UabsOk ('Hermes: replaced frozen bundle instructions in ' + $memFixed + ' memory file(s) with a pointer to the live machine map (backups beside them)') }
      }
    } catch { Write-UabsWarn ('Hermes memory: ' + $_.Exception.Message) }
  }

  # Domain skill families (Roblox specialists, Unity, Replica) stay installed and
  # callable in Claude (`skillOverrides`). Grok (`[skills] disabled`), Kimi
  # (`[[skills.config]]`) and unmatched Hermes named profiles disable them; in
  # Codex only an older release's entries are taken out. After the plugin
  # installs: Kimi also drops the shared copies its Superpowers plugin brings.
  # `TOOLS\skill_scope.py --undo` turns it off.
  $scopeProviders = @($Providers | Where-Object { $_ -in @('Claude', 'Codex', 'Grok', 'Kimi', 'Hermes') })
  if ($SkipHermesConfig) { $scopeProviders = @($scopeProviders | Where-Object { $_ -ne 'Hermes' }) }
  if ($scopeProviders.Count) {
    try {
      $scopePython = Get-UabsPythonExecutable
      $scopeScript = Join-Path $PackRoot 'TOOLS\skill_scope.py'
      $scopeMemo = $null
      if ($scopePython -and (Test-Path -LiteralPath $scopeScript -PathType Leaf)) {
        $scopeArgs = @($scopeScript, '--fix', '--provider', (($scopeProviders | ForEach-Object { $_.ToLowerInvariant() }) -join ','))
        $scopeMemo = Get-UabsStepMemoState -Name 'skill-scope' -Files @($scopeScript) -Strings @('args:' + (($scopeArgs | Select-Object -Skip 1) -join ' '))
      }
      if ($scopeMemo -and $scopeMemo.Entry) {
        Write-UabsStepMemoSkip -State $scopeMemo -Label 'Skill listing scope'
      } elseif ($scopePython -and (Test-Path -LiteralPath $scopeScript -PathType Leaf)) {
        $prevEapScope = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        $scopeClock = [Diagnostics.Stopwatch]::StartNew()
        try { $scopeLines = @(& $scopePython @scopeArgs 2>&1 | ForEach-Object { [string]$_ }); $scopeExit = $LASTEXITCODE } finally { $ErrorActionPreference = $prevEapScope; Add-UabsCallTime -Exe 'skill_scope.py' -CmdArgs @('--fix') -Clock $scopeClock }
        Add-UabsDetails -Title 'Skill listing scope' -Lines $scopeLines
        foreach ($line in @($scopeLines | Where-Object { $_ -match '^(claude:|codex:|grok:|kimi:|hermes: )' })) { Write-UabsOk $line.Trim() }
        # skill_scope refuses (exit 1) rather than rewrite a settings file it cannot parse.
        if ($scopeExit) { Write-UabsWarn ('skill listing scope left unchanged (exit ' + $scopeExit + '); see the details log') }
        # A deferred Hermes change (gateway running) or a refusal is not converged.
        if (-not $scopeExit -and -not @($scopeLines | Where-Object { $_ -match '(?i)deferred|refusing|not read \(' }).Count) { Save-UabsStepMemoAfterRun -State $scopeMemo }
        else { Remove-UabsStepMemoEntry -Name 'skill-scope' }
      }
    } catch { Write-UabsWarn ('skill listing scope: ' + $_.Exception.Message) }
  }

  if (-not $SkillsOnly -and -not $SkipMcpWire -and ($Providers -contains 'Hermes') -and (Test-Path -LiteralPath $hermesProfiles)) {
    try {
      # The migrator's defer guard protects a live desktop/gateway without ending sessions.
      $hermesUp = Get-Process -Name 'Hermes','Hermes Agent' -ErrorAction SilentlyContinue
      $gwUp = $false
      if (-not $hermesUp -and -not $script:UabsHermesLive -and -not $script:UabsHermesGatewayChecked) {
        $hermesGw = Get-UabsHermesExecutable
        if ($hermesGw -and (Test-Path -LiteralPath $hermesGw -PathType Leaf)) {
          $gwText = Get-UabsNativeOutput -Exe $hermesGw -CmdArgs @('gateway', 'status')
          $gwUp = $gwText -match '(?i)running' -and $gwText -notmatch '(?i)not running'
          $script:UabsHermesGatewayChecked = $true
          $env:UABS_HERMES_GATEWAY_LIVE = if ($gwUp) { '1' } else { '0' }
        }
      }
      $hermesLive = [bool]($script:UabsHermesLive -or $gwUp -or $hermesUp)
      $profileArgs = @('-Apply', '-DeferLiveGateway')
      # Resolve the REAL Hermes home, not the active profile: Hermes desktop
      # exports HERMES_HOME as profiles\<name> for everything it launches, and
      # an installer started from inside a session would otherwise migrate one
      # profile as if it were the whole home.
      $hermesRoot = Get-UabsProviderHome -Provider 'Hermes' -Catalog $catalog
      if ($hermesRoot) { $profileArgs += @('-HermesHome', $hermesRoot) }
      if ($SkyrimToolset) { $profileArgs += @('-SkyrimToolset', $SkyrimToolset) }
      $migrateCode = Invoke-UabsChildScript -Title 'Hermes profile migration' -File $hermesProfiles -ArgList $profileArgs
      if ($migrateCode -ne 0) { throw "Hermes profile migrator failed with exit code $migrateCode" }
      $profileHome = if ($hermesRoot) { $hermesRoot } elseif ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
      $evaluatedProfiles = @('default') + @(Get-ChildItem -LiteralPath (Join-Path $profileHome 'profiles') -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike '.*' } | Select-Object -ExpandProperty Name)
      $installed['hermes-native-profiles'] = @{ status=$(if ($hermesLive) { 'deferred-live-gateway' } else { 'evaluated' }); profiles=$evaluatedProfiles; skyrim_toolset=$(if ($SkyrimToolset) { $SkyrimToolset } else { 'default (Lean)' }) }
      if ($hermesLive) {
        Write-UabsOk 'Hermes is running: the MCP servers of its profiles are up to date; new sessions use them. A setting that has to wait is named in the details log.'
      } else {
        Write-UabsOk ('Hermes profiles ready ({0}): task tools start on demand through the toolbox' -f $evaluatedProfiles.Count)
      }
    } catch {
      Write-UabsWarn ('Hermes native profiles: ' + $_.Exception.Message)
    }
    # Model routing convergence (every Hermes model slot follows the profile's
    # main model). Per-field fingerprint migration via TOOLS/set_hermes_routing.py:
    # backs up, writes through Hermes' own config API, re-reads every profile,
    # restores on failure. Safe while a gateway is live (files only; running
    # sessions keep their routing until reset). See docs/HERMES-MODELS.md.
    $routingPy = Join-Path $PackRoot 'TOOLS\set_hermes_routing.py'
    if (-not $SkipHermesConfig -and (Test-Path -LiteralPath $routingPy -PathType Leaf)) {
      try {
        $routingPython = Get-UabsPythonExecutable
        $routingHome = Get-UabsProviderHome -Provider 'Hermes' -Catalog $catalog
        $routingMemo = $null
        if ($routingPython -and $routingHome -and (Test-Path -LiteralPath $routingHome)) {
          $routingMemo = Get-UabsStepMemoState -Name 'hermes-routing' -Files @($routingPy) -Strings @('args:--home ' + $routingHome)
        }
        if ($routingMemo -and $routingMemo.Entry) {
          Write-UabsStepMemoSkip -State $routingMemo -Label 'Hermes model routing'
        } elseif ($routingPython -and $routingHome -and (Test-Path -LiteralPath $routingHome)) {
          $prevEapRouting = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
          $routingClock = [Diagnostics.Stopwatch]::StartNew()
          try { $routingLines = @(& $routingPython $routingPy '--home' $routingHome 2>&1 | ForEach-Object { [string]$_ }); $routingExit = $LASTEXITCODE } finally { $ErrorActionPreference = $prevEapRouting; Add-UabsCallTime -Exe 'set_hermes_routing.py' -CmdArgs @('--home') -Clock $routingClock }
          Add-UabsDetails -Title 'Hermes model routing' -Lines $routingLines
          $routingOk = @($routingLines | Where-Object { $_ -match '^OK ' }).Count
          $routingKept = @($routingLines | Where-Object { $_ -match '^KEPT ' }).Count
          if ($routingExit -eq 0 -and $routingOk) { Write-UabsOk ('Hermes model routing converged on ' + $routingOk + ' profile(s)' + $(if ($routingKept) { ' (' + $routingKept + ' kept as owner choice)' } else { '' })) }
          elseif ($routingExit -eq 0) { Write-UabsOk 'Hermes model routing already converged' }
          else { Write-UabsWarn 'Hermes model routing: a profile failed and was restored from backup; see the details log' }
          if ($routingExit -eq 0 -and -not @($routingLines | Where-Object { $_ -match '^FAIL ' }).Count) { Save-UabsStepMemoAfterRun -State $routingMemo }
          else { Remove-UabsStepMemoEntry -Name 'hermes-routing' }
        }
      } catch { Write-UabsWarn ('Hermes model routing: ' + $_.Exception.Message) }
    }
    # The migrator refuses while a live gateway is up; this supported fallback
    # still gives the default code profile its graph server on a one-click run.
    $ensureCbm = Join-Path $PackRoot 'TOOLS\Ensure-CodebaseMemoryHermes.ps1'
    if ((@($Components) -contains 'codebase-memory') -and (Test-Path -LiteralPath $ensureCbm -PathType Leaf)) {
      $ensureCode = Invoke-UabsChildScript -Title 'Codebase-memory Hermes entry' -File $ensureCbm -ArgList @()
      if ($ensureCode -eq 0) {
        Write-UabsOk 'codebase-memory-mcp registered in the Hermes code profile'
      } else {
        Write-UabsWarn 'codebase-memory-mcp Hermes registration failed; run TOOLS\Ensure-CodebaseMemoryHermes.ps1 after restart'
      }
    }
    $ensureSerena = Join-Path $PackRoot 'TOOLS\Ensure-SerenaHermes.ps1'
    if (-not $CoreOnly -and (Test-Path -LiteralPath $ensureSerena -PathType Leaf)) {
      $ensureSerenaCode = Invoke-UabsChildScript -Title 'Serena Hermes entry' -File $ensureSerena -ArgList @()
      if ($ensureSerenaCode -eq 0) {
        Write-UabsOk 'Serena registered in the Hermes code profile'
      } else {
        Write-UabsWarn 'Serena Hermes registration failed; run TOOLS\Ensure-SerenaHermes.ps1 after restart'
      }
    }
    # Catalog pin convergence for Hermes profile configs. The migrator copies
    # server specs from the default profile, so a custom profile can keep a
    # stale npx pin after a catalog bump and the final doctor then fails the
    # whole install (8.56.15 shipped exactly that: minecraft profile pinned
    # context7 4.7.0 against catalog 4.9.5). Rewrite pinned versions to the
    # catalog pins here, after every profile write above. Text-only, backed
    # up per file, and safe while Hermes runs (unlike migrator CLI writes).
    try {
      $pinRoot = Get-UabsProviderHome -Provider 'Hermes' -Catalog $catalog
      if (-not $pinRoot -and $env:HERMES_HOME) { $pinRoot = $env:HERMES_HOME }
      if ($pinRoot) {
        $pinCatalog = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json
        $pinPairs = @()
        foreach ($pinId in @('context7', 'shadcn-mcp')) {
          $pinComp = @($pinCatalog.components | Where-Object { $_.id -eq $pinId }) | Select-Object -First 1
          if (-not $pinComp) { continue }
          $pinSpec = @($pinComp.npx_args | Where-Object { $_ -match '@[0-9]+\.[0-9]+\.[0-9]+$' }) | Select-Object -First 1
          if ($pinSpec) { $pinPairs += @{ Id = $pinId; Spec = [string]$pinSpec } }
        }
        $pinFiles = @()
        $homePinCfg = Join-Path $pinRoot 'config.yaml'
        if (Test-Path -LiteralPath $homePinCfg -PathType Leaf) { $pinFiles += $homePinCfg }
        $pinDir = Join-Path $pinRoot 'profiles'
        if (Test-Path -LiteralPath $pinDir -PathType Container) {
          foreach ($pinPd in @(Get-ChildItem -LiteralPath $pinDir -Directory -ErrorAction SilentlyContinue)) {
            $pinPc = Join-Path $pinPd.FullName 'config.yaml'
            if (Test-Path -LiteralPath $pinPc -PathType Leaf) { $pinFiles += $pinPc }
          }
        }
        foreach ($pinFile in $pinFiles) {
          $pinText = [IO.File]::ReadAllText($pinFile); $pinNew = $pinText
          foreach ($pair in $pinPairs) {
            $pinPkg = ($pair.Spec -split '@[0-9]')[0]
            $pinNew = [regex]::Replace($pinNew, [regex]::Escape($pinPkg) + '@[0-9]+\.[0-9]+\.[0-9]+', $pair.Spec)
          }
          if ($pinNew -ne $pinText) {
            Copy-Item -LiteralPath $pinFile -Destination ($pinFile + '.bak-uabs-pin') -Force
            [IO.File]::WriteAllText($pinFile, $pinNew)
            Write-UabsOk ('Hermes pin converged to catalog: ' + $pinFile)
          }
        }
      }
    } catch { Write-UabsWarn ('Hermes pin convergence: ' + $_.Exception.Message) }
  }

  $sillyGateway = Join-Path $PackRoot 'TOOLS\Install-SillyTavernGateway.ps1'
  if (($Providers -contains 'Hermes') -and (Test-Path -LiteralPath $sillyGateway)) {
    if ((Invoke-UabsChildScript -Title 'SillyTavern gateway' -File $sillyGateway -ArgList @('-PackRoot', $PackRoot)) -eq 0) {
      $stLine = @($script:UabsLastChildOutput | Where-Object { $_ -match 'SillyTavern gateway' }) | Select-Object -Last 1
      Write-UabsOk $(if ($stLine) { $stLine } else { 'SillyTavern gateway checked' })
    } else { Write-UabsWarn 'SillyTavern gateway: the profile writer reported an error (Tool output log)' }
  }

  # After every provider config has been written, repoint any MCP command that
  # points at a version-stamped folder which no longer exists. An upgraded tool
  # (Skyrim-Forge-5.1.0 -> 5.1.3) renames its folder, and a provider that was
  # missed just stops connecting silently.
  $mcpRepair = Join-Path $PackRoot 'TOOLS\Repair-McpPaths.ps1'
  if (Test-Path -LiteralPath $mcpRepair) {
    if ((Invoke-UabsChildScript -Title 'MCP path repair' -File $mcpRepair -ArgList @('-Apply', '-Quiet')) -eq 0) {
      Write-UabsOk 'MCP command paths checked'
    } else { Write-UabsWarn 'MCP path repair reported an error (Tool output log)' }
  }

  # Chat transcripts: copied to the user's history folder when one is configured
  # (UABS_HISTORY_DIR or HISTORY-DIR.txt in the profile folder); a no-op otherwise.
  $historyBackup = Join-Path $PackRoot 'TOOLS\Backup-AiHistory.ps1'
  if (Test-Path -LiteralPath $historyBackup -PathType Leaf) {
    if ((Invoke-UabsChildScript -Title 'AI chat history backup' -File $historyBackup -ArgList @('-Quiet')) -eq 0) {
      Write-UabsOk 'AI chat history backup checked'
    } else { Write-UabsWarn 'History backup reported an error (Tool output log)' }
  }

  if (-not $SkillsOnly -and -not $SkipMcpWire -and -not $SkipMcpHandshake) {
    $probe = Join-Path $PackRoot 'TOOLS\Test-McpHandshake.ps1'
    if (-not (Test-Path -LiteralPath $probe -PathType Leaf)) { throw 'MCP handshake probe missing.' }
    $coreMcp = @()
    if (Get-Command node -ErrorAction SilentlyContinue) { $coreMcp += 'context7' }
    # The registrar leaves the GitHub server out where gh is signed in; expecting it here
    # would fail the install on exactly the machines that chose the cheaper setup.
    if ((Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\github-mcp-server\github-mcp-server.exe') -PathType Leaf) -and -not (Test-UabsGithubMcpParked)) { $coreMcp += 'github' }
    $hrCheck = Get-UabsHeadroomCommand
    if ($hrCheck -and (Test-Path -LiteralPath $hrCheck -PathType Leaf)) { $coreMcp += 'headroom' }
    # Same resolution as the registrar (Add-Reasoning-MCPs) and the Hermes migrator.
    $tbCheck = [Environment]::GetEnvironmentVariable('UABS_TOOLBOX_CMD','User')
    if (-not $tbCheck) { try { $tbCheck = (Get-Command uabs-toolbox -ErrorAction SilentlyContinue).Source } catch { } }
    if ($tbCheck -and (Test-Path -LiteralPath $tbCheck -PathType Leaf)) { $coreMcp += 'toolbox' }
    $hsCacheFile = Join-Path ([IO.Path]::GetTempPath()) ('uabs-mcp-hs-' + $PID + '-' + [Guid]::NewGuid().ToString('N') + '.json')
    $hsPlans = New-Object System.Collections.Generic.List[object]
    try {
      foreach ($prov in $Providers) {
        if ($prov -eq 'Grok' -and $SkipGrokMcp) { continue }
        $provMcps = @()
        # The writers leave a server off that the user switched off; asking it to
        # answer would fail every install.
        $offHere = @(Get-UabsSwitchedOffMcpIds -Provider $prov)
        foreach ($serverName in $coreMcp) {
          if ($offHere -contains $serverName) {
            Write-UabsOk ("$prov/$serverName is switched off in its config and stays off; handshake skipped")
            continue
          }
          if ($serverName -eq 'github') {
            $ghCfgPaths = @{
              Claude = (Join-Path $HOME '.claude.json')
              Codex = (Join-Path $HOME '.codex\config.toml')
              Grok = (Join-Path $HOME '.grok\config.toml')
              Kimi = (Join-Path $HOME '.kimi-code\mcp.json')
              Antigravity = (Join-Path $HOME '.gemini\config\mcp_config.json')
            }
            $ghCfg = $null
            if ($prov -eq 'Hermes') {
              $ghRoot = Get-UabsProviderHome -Provider 'Hermes' -Catalog $catalog
              if ($ghRoot) { $ghCfg = Join-Path $ghRoot 'config.yaml' }
            } elseif ($ghCfgPaths.ContainsKey($prov)) { $ghCfg = $ghCfgPaths[$prov] }
            $ghWired = $false
            if ($ghCfg -and (Test-Path -LiteralPath $ghCfg -PathType Leaf)) {
              $ghText = [IO.File]::ReadAllText($ghCfg)
              $ghWired = (Test-UabsTomlTableDeclared -Text $ghText -Section 'mcp_servers' -Id 'github') -or ($ghText -match '"github"\s*:') -or ($ghText -match '(?m)^[ 	]*github\s*:')
            }
            if (-not $ghWired) {
              Write-UabsOk ("$prov/github not wired (parked or over the provider tool budget); handshake skipped")
              continue
            }
          }
          $provMcps += $serverName
        }
        if ($provMcps.Count) { $hsPlans.Add([pscustomobject]@{ Prov = $prov; List = ($provMcps -join ','); Names = $provMcps; Ok = $false }) }
      }
      # The first provider runs alone and fills the shared handshake cache; the
      # others, mostly answered from that cache, then run side by side (each was
      # ~1 s of powershell start in a row). A first-attempt failure is retried
      # on its own, in order, and only that final attempt shows its output.
      $psExe = (Get-Command powershell.exe -ErrorAction Stop).Source
      $hsArgs = { param($plan) @('-Provider', $plan.Prov, '-Name', $plan.List, '-TimeoutSeconds', '90', '-RequireMatch', '-CacheFile', $hsCacheFile) }
      if ($hsPlans.Count) {
        $first = $hsPlans[0]
        $first.Ok = ((Invoke-UabsChildScript -Title ("MCP handshake {0} ({1}) attempt 1" -f $first.Prov, $first.List) -File $probe -ArgList (& $hsArgs $first) -NoTail) -eq 0)
      }
      $parallel = @($hsPlans | Select-Object -Skip 1)
      if ($parallel.Count) {
        $hsJobs = @($parallel | ForEach-Object { @{ Key = $_.Prov; Exe = $psExe; Args = (@('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $probe) + (& $hsArgs $_)) } })
        $hsResults = @(Invoke-UabsProcessBatch -Jobs $hsJobs -Throttle 6 -TimeoutSeconds 300 -Label 'MCP handshakes')
        for ($i = 0; $i -lt $parallel.Count; $i++) {
          $r = $hsResults[$i]
          $text = @()
          if ($r) { $text = @(([string]$r.Stdout + [string]$r.Stderr) -split "`r?`n" | Where-Object { $_ -ne '' }) }
          Add-UabsDetails -Title ("MCP handshake {0} ({1}) attempt 1, side by side" -f $parallel[$i].Prov, $parallel[$i].List) -Lines $text
          $parallel[$i].Ok = ($r -and $r.ExitCode -eq 0)
        }
        Restore-UabsConsoleTitle
      }
      foreach ($plan in $hsPlans) {
        if (-not $plan.Ok) {
          $plan.Ok = ((Invoke-UabsChildScript -Title ("MCP handshake {0} ({1}) attempt 2" -f $plan.Prov, $plan.List) -File $probe -ArgList (& $hsArgs $plan)) -eq 0)
        }
        if (-not $plan.Ok) { throw "MCP handshake failed: $($plan.Prov)/$($plan.List) after 2 attempts" }
        Write-UabsOk ('{0}: always-on tools answer ({1})' -f $plan.Prov, ($plan.Names -join ', '))
      }
    } finally {
      Remove-Item -LiteralPath $hsCacheFile -Force -ErrorAction SilentlyContinue
    }
  }
}

# Ponytail default: installed and available, but OFF unless the operator already
# chose a level. `init` never overwrites an existing choice, so a deliberate
# lite/full/ultra survives every reinstall.
$ponyScript = Join-Path $PackRoot 'TOOLS\ponytail_mode.py'
if (Test-Path -LiteralPath $ponyScript -PathType Leaf) {
  Write-UabsStep 'Ponytail mode (default off)'
  # The bundle's shared Python, not whatever `python` is first on PATH (a Store
  # stub there failed the whole install at this optional last step).
  if (Invoke-UabsNative (Get-UabsPythonExecutable) @($ponyScript, 'init', '--apply')) {
    Write-UabsOk 'Ponytail mode set (an existing choice is kept)'
  } else {
    Write-UabsWarn 'Ponytail mode init failed (details log); run later: python TOOLS\ponytail_mode.py init --apply'
  }
}

# Stale code graphs refresh themselves here instead of warning on every
# install: the doctor below used to only name them. graph_roots.py backs the
# store up first and reindexes only roots whose newest commit is newer.
$graphScript = Join-Path $PackRoot 'TOOLS\graph_roots.py'
if (Test-Path -LiteralPath $graphScript -PathType Leaf) {
  Write-UabsStep 'Refreshing stale code graphs'
  if (Find-UabsCodebaseMemoryExe) {
    if (Invoke-UabsNative (Get-UabsPythonExecutable) @($graphScript, '--refresh', '--stale')) {
      Write-UabsOk 'Code graphs refreshed where stale'
    } else {
      Write-UabsWarn 'Code graph refresh failed (details log); run later: python TOOLS\graph_roots.py --refresh --stale'
    }
  } else {
    Write-UabsOk 'Code graphs skipped (codebase-memory is opt-in and not installed)'
  }
}

# Hermes records each hook script's mtime at approval; this install rewrote the
# scripts, so refresh the bundle-owned approvals (and drop ones for commands no
# longer configured). Without it Hermes warns "script modified since approval"
# on every hook fire, and agents read that stale warning at the end of a turn.
$hermesApprovals = Join-Path $PackRoot 'TOOLS\hooks\hermes_approvals.py'
$hermesHomeForApprovals = Join-Path $env:LOCALAPPDATA 'hermes'
if ((Test-Path -LiteralPath $hermesApprovals -PathType Leaf) -and (Test-Path -LiteralPath $hermesHomeForApprovals)) {
  $approvalPy = $null
  try { $approvalPy = Get-UabsPythonExecutable } catch { }
  if ($approvalPy) {
    $prevEapA = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $approvalOut = @(& $approvalPy $hermesApprovals '--refresh' '--home' $hermesHomeForApprovals 2>&1)
    $ErrorActionPreference = $prevEapA
    if ($LASTEXITCODE -eq 0) { Write-UabsOk ([string]($approvalOut | Select-Object -Last 1)) }
    else { Write-UabsWarn ('Hermes hook approvals not refreshed: ' + (($approvalOut | Select-Object -Last 3) -join ' | ')) }
  } else {
    Write-UabsWarn 'Hermes hook approvals not refreshed: no working Python found. Run later: python TOOLS\hooks\hermes_approvals.py --refresh'
  }
}

# Boundary normalizer (Aftermath T09): installed copies carry the canonical
# hard line byte-identical to source. The source-first run makes this expect
# 0 changes; any change found here is backed up under backups/normalize-<ts>/
# and substitution-only (nothing is ever deleted). Runs before the doctor so
# the doctor verdict covers the normalized tree.
$normalizeScript = Join-Path $PackRoot 'TOOLS\normalize_boundary.py'
if (Test-Path -LiteralPath $normalizeScript -PathType Leaf) {
  Write-UabsStep 'Normalizing boundary lines in installed copies'
  if (Invoke-UabsNative (Get-UabsPythonExecutable) @($normalizeScript, '--installed')) {
    Write-UabsOk 'Boundary lines normalized (canonical hard line matches source)'
  } else {
    Write-UabsWarn 'Boundary normalization failed (details log); run later: python TOOLS\normalize_boundary.py --installed'
  }
}

# Final fail-closed proof. Avoid -Switch:$false because powershell.exe -File on
# Windows PowerShell 5.1 cannot bind explicit Boolean values to [switch].
$doctorScript = Join-Path $PackRoot 'TOOLS\Test-Installed-State.ps1'
if (-not (Test-Path -LiteralPath $doctorScript -PathType Leaf)) { throw 'Final installed-state doctor missing.' }
$doctorArgs = @('-NoProfile','-ExecutionPolicy','Bypass','-File',$doctorScript,'-PackRoot',$PackRoot,'-Providers',($Providers -join ','))
if ($ToolsOnly) { $doctorArgs += @('-SkipSkills','-SkipForge') }
elseif ($SkillsOnly) { $doctorArgs += '-SkipForge' }
# Capture the child doctor's streams, then replay them in this process. Windows
# Start-Transcript does not reliably capture output written directly by a child
# powershell.exe process, which previously left INSTALL-LAST.log with only the
# generic exit code and hid the actual failing doctor check.
Write-UabsStep 'Final check of everything installed'
$prevEap=$ErrorActionPreference; $ErrorActionPreference='Continue'
$doctorClock = [Diagnostics.Stopwatch]::StartNew()
$doctorOutput = @(& (Get-Command powershell.exe -ErrorAction Stop).Source @doctorArgs 2>&1)
$doctorExitCode = $LASTEXITCODE
$ErrorActionPreference=$prevEap
Add-UabsCallTime -Exe 'Test-Installed-State.ps1' -CmdArgs @('(Installed-state doctor)') -Clock $doctorClock
# Full report to the details log; the console gets only problems and the verdict.
Add-UabsDetails -Title 'Installed-state doctor' -Lines @($doctorOutput | ForEach-Object { [string]$_ })
foreach ($doctorLine in $doctorOutput) {
  $text = [string]$doctorLine
  if ($text -match '^\s*(XX|!!)\s') { Write-Host $text -ForegroundColor $(if ($text -match '^\s*XX') { 'Red' } else { 'Yellow' }) }
  elseif ($text -match 'Installed-state doctor (PASS|FAIL)') { Write-Host $text -ForegroundColor $(if ($doctorExitCode -eq 0) { 'Green' } else { 'Red' }) }
}
if ($doctorExitCode -ne 0) {
  # A doctor that is not PASS means nothing here counts as converged.
  try { Complete-UabsStepMemo -Doctor 'FAIL' } catch { }
  $doctorTail = (@($doctorOutput | Select-Object -Last 12 | ForEach-Object { [string]$_ }) -join ' | ')
  throw "Final installed-state doctor failed with exit code $doctorExitCode. Doctor tail: $doctorTail"
}

# Leftovers, last: only a run that got this far has a current tree to converge
# on, and a failed install must keep every log and backup for diagnosis.
if (-not $SkipCleanup -and -not $ToolsOnly) {
  $cleanTool = Join-Path $PackRoot 'TOOLS\Clean-StaleState.ps1'
  if (Test-Path -LiteralPath $cleanTool -PathType Leaf) {
    try {
      $cleanArgs = @('-PackRoot', $PackRoot, '-Apply')
      if ($SkillsOnly) { $cleanArgs += '-SkipSkills' }
      $cleanCode = Invoke-UabsChildScript -Title 'Leftover cleanup' -File $cleanTool -ArgList $cleanArgs
      if ($cleanCode -ne 0) { throw "cleanup exited with code $cleanCode" }
      Write-UabsOk 'Stale-state cleanup complete; only pack-created leftovers were removed'
      $installed['stale-state-cleanup'] = @{ status = 'applied' }
    } catch {
      # Never fail an otherwise-good install over housekeeping.
      Write-UabsWarn ('Leftover cleanup: ' + $_.Exception.Message)
      $installed['stale-state-cleanup'] = @{ status = 'failed'; error = $_.Exception.Message }
    }
  }
}

try { Write-UabsStepTiming } catch { }
$state.status = 'complete'
$state.completed_utc = [DateTime]::UtcNow.ToString('o')
$state | ConvertTo-Json -Depth 8 | Set-Content (Join-Path $stateDir 'install-state.json') -Encoding UTF8
# The run reached the end with a passing doctor: the next install may skip
# the steps this one recorded as converged.
try { Complete-UabsStepMemo -Doctor 'PASS' } catch { Clear-UabsStepMemo }

# Optional machine-local hook: a script at %USERPROFILE%\.uabs\profile\post-install.bat
# runs after a successful install (for example to re-apply local private wording
# after an update). It prints to the console and the details log, and it can
# never fail the install. -SkillsOnly rewrites the instruction files too, so it
# runs there as well; only -ToolsOnly leaves them alone.
if (-not $ToolsOnly) {
  $postInstall = Join-Path (Join-Path $env:USERPROFILE '.uabs\profile') 'post-install.bat'
  if (Test-Path -LiteralPath $postInstall -PathType Leaf) {
    Write-UabsStep 'Local post-install hook'
    # Edits made by hand to a file this install did not write are not the hook's.
    try { $editedBefore = @(Get-UabsEditedInstructionFiles | ForEach-Object { $_.Path }) } catch { $editedBefore = $null }
    try {
      $prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      $hookOutput = @(& cmd.exe /c ('"' + $postInstall + '"') 2>&1 | ForEach-Object { [string]$_ })
      $hookCode = $LASTEXITCODE
      $ErrorActionPreference = $prevEap
      Add-UabsDetails -Title 'Local post-install hook' -Lines @($hookOutput)
      foreach ($hookLine in $hookOutput) { Write-Host ('  ' + $hookLine) }
      if ($hookCode -eq 0) {
        # What the hook wrote into the wired files is not a hand edit.
        if ($null -ne $editedBefore) { Sync-UabsInstructionLedger -EditedBefore $editedBefore }
        Write-UabsOk 'Local post-install hook finished'
      }
      else { Write-UabsWarn ('Local post-install hook exited with code ' + $hookCode) }
    } catch {
      try { $ErrorActionPreference = $prevEap } catch { }
      Write-UabsWarn ('Local post-install hook: ' + $_.Exception.Message)
    }
  }
}

# One click, nothing to type: the closing text names no command. The toolbox
# count comes from the installed toolbox itself, so it reflects this machine.
$toolboxReady = $null
$tbExe = [Environment]::GetEnvironmentVariable('UABS_TOOLBOX_CMD', 'User')
if (-not $tbExe) { try { $tbExe = (Get-Command uabs-toolbox -ErrorAction SilentlyContinue).Source } catch { } }
if ($tbExe -and (Test-Path -LiteralPath $tbExe -PathType Leaf)) {
  $prevEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $tbLines = @(& $tbExe --list 2>&1 | ForEach-Object { [string]$_ }) } catch { $tbLines = @() }
  finally { $ErrorActionPreference = $prevEap }
  $toolboxReady = @($tbLines | Where-Object { ($_ -split "`t")[1] -match '^(ready|needs a project folder)' }).Count
}
Write-Host ''
Write-Host '=====================================================' -ForegroundColor Green
Write-Host (' INSTALL COMPLETE  (v' + $state.version + ')') -ForegroundColor Green
Write-Host '=====================================================' -ForegroundColor Green
Write-Host ''
Write-Host '  1. Close and reopen your AI apps once (Claude, Codex, Hermes, Grok...).' -ForegroundColor Yellow
Write-Host '  2. Then just tell your AI what you want to build or mod. It switches on'
Write-Host '     the project tools a task needs by itself - nothing to type or set up.'
if ($null -ne $toolboxReady) {
  Write-Host ('     Project tools your AI can start on this PC: {0}' -f $toolboxReady) -ForegroundColor DarkGray
} elseif (-not $SkillsOnly -and -not $ToolsOnly) {
  Write-Host '     The on-demand toolbox is missing, so project tools stay off. Run START-HERE.bat again.' -ForegroundColor Yellow
}
if ($Providers -contains 'Claude' -and -not $SkipClaudeAgents) {
  Write-Host '  3. Claude Code: pick the model per chat, the helpers are automatic.'
  # Claude Code switches the advisor off on that day unless the variable is set.
  $advisorNote = if ((Get-Date) -lt [datetime]'2027-01-05' -or $env:CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR -eq '1') { ' with Opus 5.6 as advisor' } else { '' }
  Write-Host ('     Daily chats: Sonnet 5.6 at High' + $advisorNote + '. Hard, new')
  Write-Host '     or creative work: Opus 5.6 at High. Details: PROMPTS\README.md'
}
Set-UabsConsoleTitle ('Ultimate AI Starter Bundle v' + $BundleVersion + ' - install finished')
Write-Host ''
Write-Host '  To update later, run START-HERE.bat again.' -ForegroundColor DarkGray
Write-Host ('  Log: ' + $installLogPath) -ForegroundColor DarkGray
Write-Host ('  Tool output: ' + $script:UabsDetailsLog) -ForegroundColor DarkGray
Write-Host ''

# Close the durable transcript only after the success banner/next steps have
# been written, then update the stable LAST log and clear any stale failure note.
if ($script:UabsTranscriptStarted) {
  try { Stop-Transcript | Out-Null } catch {}
  $script:UabsTranscriptStarted = $false
}
try { Copy-Item -LiteralPath $installLogPath -Destination $installLastPath -Force } catch {}
try { Remove-Item -LiteralPath $installFailedPath -Force -ErrorAction SilentlyContinue } catch {}
Remove-Item -Path Env:UABS_HERMES_GATEWAY_LIVE -ErrorAction SilentlyContinue
