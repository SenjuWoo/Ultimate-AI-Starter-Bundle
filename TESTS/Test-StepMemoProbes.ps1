[CmdletBinding()]
param([string]$PackRoot)
# The memo probes of two converge steps added for the no-op install time:
# 'hermes-routing' (set_hermes_routing.py) and 'skill-scope' (skill_scope.py
# --fix). A skip is honest only when the probe sees every input and every file
# the step can write, so each probe must change when any of them changes and
# stay identical when nothing does. Also checks the installer saves a memo only
# after a clean run. The probe functions are taken from INSTALL-AIO.ps1 itself;
# all homes are a temp sandbox (USERPROFILE and LOCALAPPDATA redirected).
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$script:fail = 0
function Assert($ok, $m) { if (-not $ok) { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ } else { Write-Host "  ok   $m" } }

$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-memo-probes-' + [guid]::NewGuid().ToString('N'))
$names = @('USERPROFILE', 'LOCALAPPDATA', 'HERMES_HOME', 'CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'SKYRIM_FORGE_ROOT')
$saved = @{}
foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }
try {
  $userHome = Join-Path $fixture 'home'
  $local = Join-Path $fixture 'AppData\Local'
  $env:USERPROFILE = $userHome
  $env:LOCALAPPDATA = $local
  foreach ($n in @('HERMES_HOME', 'CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'SKYRIM_FORGE_ROOT')) { [Environment]::SetEnvironmentVariable($n, $null, 'Process') }
  function Put([string]$Path, [string]$Text) { New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null; [IO.File]::WriteAllText($Path, $Text) }
  $hermes = Join-Path $local 'hermes'
  Put (Join-Path $hermes 'config.yaml') "model: {}`n"
  Put (Join-Path $hermes 'profiles\code\config.yaml') "model: {}`n"
  Put (Join-Path $hermes 'profiles\.deleted\config.yaml') "model: {}`n"
  Put (Join-Path $hermes 'hermes-agent\pyproject.toml') "version = '1'`n"
  Put (Join-Path $hermes 'hermes-agent\hermes_cli\config.py') "DEFAULTS = {}`n"
  Put (Join-Path $userHome '.claude\settings.json') '{}'
  Put (Join-Path $userHome '.claude\skills\alpha\SKILL.md') 'a'
  Put (Join-Path $userHome '.codex\config.toml') "model = 'x'`n"

  . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
  $catalog = Get-UabsCatalog
  $errors = $null
  $ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'INSTALL-AIO.ps1'), [ref]$null, [ref]$errors)
  if ($errors.Count) { throw 'INSTALL-AIO.ps1 does not parse' }
  foreach ($fn in @('Get-UabsStepMemoProbeText', 'Get-UabsHermesConfigFiles', 'Get-UabsUserEnvValues')) {
    $def = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $fn }, $true)
    if (-not $def) { throw "$fn not found in INSTALL-AIO.ps1" }
    . ([scriptblock]::Create($def.Extent.Text))
  }

  $configs = @(Get-UabsHermesConfigFiles $hermes)
  Assert ($configs.Count -eq 2 -and $configs[1] -like '*profiles\code\config.yaml') 'Hermes config list is the root plus named profiles, without dot folders'

  function Test-Probe([string]$Step, [string]$Why, [scriptblock]$Change) {
    $before = Get-UabsStepMemoProbeText -Name $Step
    $again = Get-UabsStepMemoProbeText -Name $Step
    & $Change
    $after = Get-UabsStepMemoProbeText -Name $Step
    Assert ($before -ceq $again -and $before -cne $after -and $before) "$Step probe is stable, and changes when $Why"
  }

  Test-Probe 'hermes-routing' 'the root config changes' { Put (Join-Path $hermes 'config.yaml') "model: {default: x}`n" }
  Test-Probe 'hermes-routing' 'a profile config changes' { Put (Join-Path $hermes 'profiles\code\config.yaml') "model: {default: y}`n" }
  Test-Probe 'hermes-routing' 'a profile is added' { Put (Join-Path $hermes 'profiles\web\config.yaml') "model: {}`n" }
  Test-Probe 'hermes-routing' 'Hermes is updated' { Put (Join-Path $hermes 'hermes-agent\pyproject.toml') "version = '2'`n" }
  Test-Probe 'hermes-routing' "Hermes's config defaults change" { Put (Join-Path $hermes 'hermes-agent\hermes_cli\config.py') "DEFAULTS = {'a': 1}`n" }

  Test-Probe 'skill-scope' 'Claude settings.json changes' { Put (Join-Path $userHome '.claude\settings.json') '{"skillOverrides":{}}' }
  Test-Probe 'skill-scope' 'a Claude skill is added' { Put (Join-Path $userHome '.claude\skills\beta\SKILL.md') 'b' }
  Test-Probe 'skill-scope' 'the Codex config changes' { Put (Join-Path $userHome '.codex\config.toml') "model = 'y'`n" }
  Test-Probe 'skill-scope' 'a Codex skill is added' { Put (Join-Path $userHome '.agents\skills\gamma\SKILL.md') 'g' }
  Test-Probe 'skill-scope' 'a Hermes profile config changes' { Put (Join-Path $hermes 'profiles\code\config.yaml') "skills: {disabled: [a]}`n" }
  Test-Probe 'skill-scope' 'a Hermes profile skill is added' { Put (Join-Path $hermes 'profiles\code\skills\delta\SKILL.md') 'd' }
  Test-Probe 'skill-scope' 'its receipt changes' { Put (Join-Path (Get-UabsStateRoot) 'skill-scope.json') '{"schema":1}' }
  Test-Probe 'skill-scope' 'the Skyrim Forge root changes' { $env:SKYRIM_FORGE_ROOT = (Join-Path $fixture 'forge') }

  # The installer records a memo only after a clean run.
  $aio = [IO.File]::ReadAllText((Join-Path $PackRoot 'INSTALL-AIO.ps1'))
  Assert ($aio -match "\`$routingExit -eq 0 -and -not @\(\`$routingLines \| Where-Object \{ \`$_ -match '\^FAIL ' \}\)\.Count\) \{ Save-UabsStepMemoAfterRun -State \`$routingMemo \}") 'routing is memoized only after an exit-0 run without a FAIL line'
  Assert ($aio -match "-not \`$scopeExit -and -not @\(\`$scopeLines \| Where-Object \{ \`$_ -match '\(\?i\)deferred\|refusing\|not read \\\(' \}\)\.Count\) \{ Save-UabsStepMemoAfterRun -State \`$scopeMemo \}") 'skill scope is memoized only after a clean run (not deferred, refused or unread)'
} finally {
  foreach ($n in $names) { [Environment]::SetEnvironmentVariable($n, $saved[$n], 'Process') }
  if ($fixture.StartsWith([IO.Path]::GetTempPath(), [StringComparison]::OrdinalIgnoreCase)) { Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue }
}
if ($script:fail) { Write-Host "STEP MEMO PROBES: FAIL ($script:fail)" -ForegroundColor Red; exit 1 }
Write-Host 'STEP MEMO PROBES: PASS'
