[CmdletBinding()]
param([string]$PackRoot)
# Install-time leftovers Clean-StaleState must bound or remove: Antigravity's MCP
# writer backups (mcp_config.json.bak-mcp-*) and hook-merge backups
# (hooks.json.before-retired-*.bak) keep the newest three plus the oldest, and
# the replaced-<skill>-<stamp>-<hex6> folders earlier skill syncs left in each
# provider home's .uabs-skill-work are pruned. The same limit holds for the MCP
# repair, starter, marketplace, hook allowlist and gateway backups and for the
# copies in the pack's own backups folder; logs are kept per install, not per
# file; an empty project folder of a finished probe goes. A user's own plain .bak, a folder
# that only resembles the bundle name, and a link are never touched. Every path
# is a temp sandbox (USERPROFILE and LOCALAPPDATA redirected, provider-home
# overrides cleared for the child and restored afterwards).
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$script:fail = 0
function Assert($ok, $m) { if (-not $ok) { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ } else { Write-Host "  ok   $m" } }
function Write-Fixture([string]$Path, [string]$Text, $Created) {
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
  [IO.File]::WriteAllText($Path, $Text)
  if ($null -ne $Created) { (Get-Item -LiteralPath $Path).CreationTime = [DateTime]$Created }
}

$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-install-leftovers-' + [guid]::NewGuid().ToString('N'))
$names = @('USERPROFILE', 'LOCALAPPDATA', 'ANTIGRAVITY_HOME', 'CODEX_HOME', 'CLAUDE_CONFIG_DIR', 'HERMES_HOME', 'GROK_HOME', 'KIMI_HOME')
$saved = @{}
foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }
try {
  $userHome = Join-Path $fixture 'home'
  $local = Join-Path $fixture 'AppData\Local'
  New-Item -ItemType Directory -Force -Path $userHome, $local | Out-Null
  $ag = Join-Path $userHome '.gemini\config'
  $day = [DateTime]'2026-01-01'
  foreach ($i in 1..6) {
    Write-Fixture (Join-Path $ag ('mcp_config.json.bak-mcp-2026010{0}-000000' -f $i)) "mcp $i" $day.AddDays($i)
    Write-Fixture (Join-Path $ag ('hooks.json.before-retired-{0}.bak' -f ([guid]::NewGuid().ToString('N')))) "hooks $i" $day.AddDays($i)
  }
  $oldestMcp = Join-Path $ag 'mcp_config.json.bak-mcp-20260101-000000'
  Write-Fixture (Join-Path $ag 'mcp_config.json.bak') 'mine' $null
  Write-Fixture (Join-Path $ag 'mcp_config.json') '{}' $null

  $claudeWork = Join-Path $userHome '.claude\.uabs-skill-work'
  $grokWork = Join-Path $userHome '.grok\.uabs-skill-work'
  $hermesWork = Join-Path $local 'hermes\.uabs-skill-work'
  New-Item -ItemType Directory -Force -Path (Join-Path $userHome '.claude\skills'), (Join-Path $userHome '.grok\skills'), (Join-Path $local 'hermes\skills') | Out-Null
  $bundleCopies = @(
    (Join-Path $claudeWork 'replaced-alpha-20261206-101010-abcdef'),
    (Join-Path $claudeWork 'replaced-game-mashup-passthrough-20261207-111111-0a1b2c'),
    (Join-Path $grokWork 'replaced-beta-20261208-121212-123abc'),
    (Join-Path $hermesWork 'replaced-gamma-20261209-131313-fedcba')
  )
  foreach ($d in $bundleCopies) { Write-Fixture (Join-Path $d 'SKILL.md') 'old bundle copy' $null }
  $lookalike = Join-Path $claudeWork 'replaced-mine'
  Write-Fixture (Join-Path $lookalike 'SKILL.md') 'user folder' $null
  $linkTarget = Join-Path $fixture 'elsewhere'
  Write-Fixture (Join-Path $linkTarget 'SKILL.md') 'linked' $null
  $link = Join-Path $claudeWork 'replaced-linked-20261206-101010-aaaaaa'
  cmd /c mklink /J "$link" "$linkTarget" | Out-Null

  # Six copies of each: number 1 is the oldest.
  $state = Join-Path $local 'Ultimate-AI-Starter-Bundle'
  $hermes = Join-Path $local 'hermes'
  $families = @(
    @{ Dir = $userHome; Name = '.claude.json.before-mcprepair-{0}.bak' }
    @{ Dir = (Join-Path $userHome '.kimi-code'); Name = 'mcp.json.before-mcprepair-{0}.bak' }
    @{ Dir = (Join-Path $userHome '.kimi-code'); Name = 'config.toml.before-starter-{0}.bak' }
    @{ Dir = (Join-Path $userHome '.claude\plugins'); Name = 'known_marketplaces.json.bak-{0}' }
    @{ Dir = $hermes; Name = 'config.yaml.before-mcprepair-{0}.bak' }
    @{ Dir = (Join-Path $hermes 'profiles\work'); Name = 'config.yaml.before-starter-{0}.bak' }
    @{ Dir = (Join-Path $hermes 'profiles\work'); Name = 'shell-hooks-allowlist.json.before-uabs-{0}' }
    @{ Dir = (Join-Path $hermes 'profiles\sillytavern'); Name = 'SOUL.md.bak-{1}' }
    @{ Dir = (Join-Path $hermes 'profiles\sillytavern\skills\sillytavern-gateway'); Name = 'SKILL.md.bak-{1}' }
    @{ Dir = $hermes; Name = 'START-HERMES-GATEWAY.bat.bak-{1}' }
    @{ Dir = (Join-Path $state 'backups'); Name = 'hook-shell-path-{1}.json' }
    @{ Dir = (Join-Path $state 'backups\bash-profile'); Name = '.bashrc-{0}-000' }
    @{ Dir = (Join-Path $state 'backups\bash-profile'); Name = '.profile-{0}-000' }
    @{ Dir = (Join-Path $state 'backups\bash-tool-path'); Name = '{0}-000.sh' }
    @{ Dir = (Join-Path $state 'backups'); Name = 'optional-skill-Claude-alpha-{1}'; Folder = $true }
    @{ Dir = (Join-Path $state 'backups\parked-skills'); Name = 'outside-skill-codex-{0}'; Folder = $true }
    @{ Dir = (Join-Path $state 'backups\shared-python'); Name = '{0}-000.json' }
    @{ Dir = (Join-Path $hermes 'backups'); Name = 'routing-{0}'; Folder = $true }
    @{ Dir = (Join-Path $state 'backups'); Name = 'grok-plugin-dedupe-{1}'; Folder = $true; Kept = @(6) }
    @{ Dir = (Join-Path $state 'backups'); Name = 'user-path-{1}.json'; Kept = @(1, 2, 3, 4, 5, 6) }
  )
  foreach ($f in $families) {
    $f.Paths = @{}
    foreach ($i in 1..6) {
      # A leading letter: an id that is all digits would read as a date.
      $path = Join-Path $f.Dir ($f.Name -f ('2026010{0}-000000' -f $i), ('a' + [guid]::NewGuid().ToString('N').Substring(1)))
      $f.Paths[$i] = $path
      if ($f.Folder) { Write-Fixture (Join-Path $path 'SKILL.md') "copy $i" $null; (Get-Item -LiteralPath $path).CreationTime = $day.AddDays($i) }
      else { Write-Fixture $path "copy $i" $day.AddDays($i) }
    }
  }
  foreach ($i in 1..7) {
    foreach ($tail in @('', '-details')) {
      $log = Join-Path $state ('logs\install-2026010{0}-000000{1}.log' -f $i, $tail)
      Write-Fixture $log 'log' $null
      (Get-Item -LiteralPath $log).LastWriteTime = $day.AddDays($i)
    }
  }
  $lastLog = Join-Path $state 'logs\INSTALL-LAST.log'   # the copy of the newest install, not an install
  Write-Fixture $lastLog 'log' $null
  $projects = Join-Path $userHome '.claude\projects'
  New-Item -ItemType Directory -Force -Path (Join-Path $projects 'C--Temp-uabs-probe-empty\memory'), (Join-Path $projects 'C--work-empty') | Out-Null
  Write-Fixture (Join-Path $projects 'C--Temp-uabs-probe-used\memory\session.jsonl') '{}' $null

  Write-Fixture (Join-Path $state 'TOOLBELT.md') 'old inventory' $null
  Write-Fixture (Join-Path $state 'toolchains\go-current.zip') 'zip' $null
  Write-Fixture (Join-Path $state 'toolchains\go1.27.3\bin\go.exe') 'sdk' $null
  $spookyFile = Join-Path $state 'spookys-automod-toolkit\README.md'
  Write-Fixture $spookyFile 'archive' $null
  $env:USERPROFILE = $userHome
  $env:LOCALAPPDATA = $local
  foreach ($n in @('ANTIGRAVITY_HOME', 'CODEX_HOME', 'CLAUDE_CONFIG_DIR', 'HERMES_HOME', 'GROK_HOME', 'KIMI_HOME')) { [Environment]::SetEnvironmentVariable($n, $null, 'Process') }
  $powerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
  $output = & $powerShell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TOOLS\Clean-StaleState.ps1') -PackRoot $PackRoot -SkipSkills -Apply 2>&1 | Out-String
  Assert ($LASTEXITCODE -eq 0) ('Clean-StaleState exits 0 in the sandbox: ' + $(if ($LASTEXITCODE) { $output } else { '' }))

  $mcpLeft = @(Get-ChildItem -LiteralPath $ag -Filter 'mcp_config.json.bak-mcp-*' -File)
  $hooksLeft = @(Get-ChildItem -LiteralPath $ag -Filter 'hooks.json.before-retired-*.bak' -File)
  Assert ($mcpLeft.Count -eq 4) "Antigravity MCP backups keep the newest three and the oldest ($($mcpLeft.Count) left)"
  Assert (Test-Path -LiteralPath $oldestMcp) 'the oldest Antigravity MCP backup (the pre-bundle original) is kept'
  Assert ($hooksLeft.Count -eq 4) "Antigravity hook-merge backups keep the newest three and the oldest ($($hooksLeft.Count) left)"
  Assert ([IO.File]::ReadAllText((Join-Path $ag 'mcp_config.json.bak')) -ceq 'mine') "the user's own plain .bak is untouched"
  Assert ([IO.File]::ReadAllText((Join-Path $ag 'mcp_config.json')) -ceq '{}') 'the live Antigravity config is untouched'
  foreach ($d in $bundleCopies) { Assert (-not (Test-Path -LiteralPath $d)) ('bundle-named replaced copy pruned: ' + (Split-Path -Leaf (Split-Path -Parent $d)) + '\' + (Split-Path -Leaf $d)) }
  Assert (Test-Path -LiteralPath (Join-Path $lookalike 'SKILL.md')) 'a folder that only resembles the bundle name is kept'
  foreach ($f in $families) {
    $want = if ($f.Kept) { $f.Kept } else { @(1, 4, 5, 6) }
    $left = @(1..6 | Where-Object { Test-Path -LiteralPath $f.Paths[$_] })
    Assert (($left -join ',') -eq ($want -join ',')) ('copies kept of ' + $f.Name + ': ' + ($left -join ',') + ' (expected ' + ($want -join ',') + ')')
  }
  Assert (-not (Test-Path -LiteralPath (Join-Path $state 'TOOLBELT.md'))) 'the retired inventory file is removed'
  Assert (-not (Test-Path -LiteralPath (Join-Path $state 'toolchains\go-current.zip'))) 'the unpacked Go archive is removed'
  Assert (Test-Path -LiteralPath (Join-Path $state 'toolchains\go1.27.3\bin\go.exe')) 'the Go SDK itself is kept'
  Assert ((Test-Path -LiteralPath $spookyFile) -eq [bool][Environment]::GetEnvironmentVariable('SPOOKY_AUTOMOD_ROOT', 'User')) 'an untouched retired component folder is removed'
  Write-Fixture $spookyFile 'archive' $null
  Write-Fixture (Join-Path $state 'spookys-automod-toolkit\mine.txt') 'my notes' $null
  (Get-Item -LiteralPath (Join-Path $state 'spookys-automod-toolkit\mine.txt')).LastWriteTime = (Get-Date).AddHours(3)
  & $powerShell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TOOLS\Clean-StaleState.ps1') -PackRoot $PackRoot -SkipSkills -Apply *> $null
  Assert (Test-Path -LiteralPath $spookyFile) 'a retired component folder with a later file stays'
  Assert (Test-Path -LiteralPath $lastLog) 'INSTALL-LAST.log is kept'
  $logsLeft = @(Get-ChildItem -LiteralPath (Join-Path $state 'logs') -File | Where-Object { $_.Name -ne 'INSTALL-LAST.log' } | ForEach-Object { $_.Name -replace '(-details)?\.log$', '' } | Group-Object)
  Assert ($logsLeft.Count -eq 5 -and @($logsLeft | Where-Object { $_.Count -ne 2 }).Count -eq 0) ('the newest five installs keep both of their logs (' + (($logsLeft | ForEach-Object { $_.Name + ' x' + $_.Count }) -join ', ') + ')')
  Assert (-not (Test-Path -LiteralPath (Join-Path $projects 'C--Temp-uabs-probe-empty'))) 'an empty probe project folder is removed'
  Assert (Test-Path -LiteralPath (Join-Path $projects 'C--Temp-uabs-probe-used\memory\session.jsonl')) 'a probe project folder that holds a file is kept'
  Assert (Test-Path -LiteralPath (Join-Path $projects 'C--work-empty')) 'an empty project folder that is not a probe is kept'
  Assert ((Test-Path -LiteralPath $link) -and (Test-Path -LiteralPath (Join-Path $linkTarget 'SKILL.md'))) 'a linked replaced-* folder and its target are left alone'
} finally {
  foreach ($n in $names) { [Environment]::SetEnvironmentVariable($n, $saved[$n], 'Process') }
  if ($fixture.StartsWith([IO.Path]::GetTempPath(), [StringComparison]::OrdinalIgnoreCase)) {
    $junction = Join-Path $fixture 'home\.claude\.uabs-skill-work\replaced-linked-20261206-101010-aaaaaa'
    if (Test-Path -LiteralPath $junction) { cmd /c rmdir "$junction" | Out-Null }
    Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
  }
}
if ($script:fail) { Write-Host "INSTALL LEFTOVERS GATE: FAIL ($script:fail)" -ForegroundColor Red; exit 1 }
Write-Host 'INSTALL LEFTOVERS GATE: PASS'
