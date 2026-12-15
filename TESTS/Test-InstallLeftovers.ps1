[CmdletBinding()]
param([string]$PackRoot)
# Install-time leftovers Clean-StaleState must bound or remove: Antigravity's MCP
# writer backups (mcp_config.json.bak-mcp-*) and hook-merge backups
# (hooks.json.before-retired-*.bak) keep the newest three plus the oldest, and
# the replaced-<skill>-<stamp>-<hex6> folders earlier skill syncs left in each
# provider home's .uabs-skill-work are pruned. A user's own plain .bak, a folder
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
