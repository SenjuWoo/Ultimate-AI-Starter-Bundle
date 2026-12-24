<# Runs single steps of INSTALL-AIO.ps1, cut out of the script as they stand,
   against fixture homes: the Codex agent models, the Hermes plugin bridge, the
   state tools copy and the timed lesson step. No installer run, no live config. #>
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-steps-' + [guid]::NewGuid().ToString('N'))
$saved = @{}; foreach ($k in 'LOCALAPPDATA', 'PATH', 'CODEX_HOME', 'UABS_CODEX_MODELS', 'UABS_HERMES_GATEWAY_LIVE') { $saved[$k] = [Environment]::GetEnvironmentVariable($k) }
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
    $script:said.Clear(); $Providers = @('Kimi'); & $step
    Assert (-not $script:said.Count) 'the step ran without Codex'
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
