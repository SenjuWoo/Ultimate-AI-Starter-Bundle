[CmdletBinding()]
param([string]$PackRoot)
# One headroom.exe for every writer (Get-UabsHeadroomCommand). Two existing
# copies (~\.local\bin from uv, ~\bin from an older install) and a PATH whose
# order depends on the launching shell made configs flip between them on
# alternate installs, a backup per flip. The answer must not depend on PATH
# order while HEADROOM_CMD names an existing file, and the JSON writer must
# normalize a stale-but-existing headroom once and then leave the file alone.
# Every path is a temp sandbox: USERPROFILE, APPDATA, LOCALAPPDATA,
# ANTIGRAVITY_HOME and PATH are redirected and restored; the user-scope
# HEADROOM_CMD is read through a test double, never the registry.
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$script:fail = 0
function Assert($ok, $m) { if (-not $ok) { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ } else { Write-Host "  ok   $m" } }

$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-headroom-resolver-' + [guid]::NewGuid().ToString('N'))
$saved = @{}
$names = @('USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'ANTIGRAVITY_HOME', 'PATH', 'HEADROOM_CMD', 'CONTEXT7_API_KEY', 'GITHUB_PERSONAL_ACCESS_TOKEN', 'UABS_KEEP_GLOBAL_MCP')
foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }
try {
  $dirA = Join-Path $fixture 'pathA'
  $dirB = Join-Path $fixture 'pathB'
  $userHome = Join-Path $fixture 'home'
  foreach ($d in @($dirA, $dirB, $userHome, (Join-Path $fixture 'AppData\Roaming'), (Join-Path $fixture 'AppData\Local'))) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
  }
  $exeA = Join-Path $dirA 'headroom.exe'
  $exeB = Join-Path $dirB 'headroom.exe'
  foreach ($f in @($exeA, $exeB)) { [IO.File]::WriteAllText($f, 'fake') }
  $env:USERPROFILE = $userHome
  $env:APPDATA = Join-Path $fixture 'AppData\Roaming'
  $env:LOCALAPPDATA = Join-Path $fixture 'AppData\Local'
  $systemPath = Join-Path $env:SystemRoot 'System32'
  $psPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0'

  . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
  $script:userHeadroom = $null
  # Test double for the registry read (defined after the dot-source, so it wins).
  function Get-UabsUserEnvironmentValue([string]$Name) { if ($Name -eq 'HEADROOM_CMD') { return $script:userHeadroom } return $null }

  function Resolve-Under([string[]]$PathDirs) {
    $env:PATH = (@($PathDirs) + @($systemPath)) -join ';'
    return (Get-UabsHeadroomCommand)
  }

  # 1. Process HEADROOM_CMD wins over PATH, whatever the PATH order.
  $env:HEADROOM_CMD = $exeB
  $first = Resolve-Under @($dirA, $dirB)
  $second = Resolve-Under @($dirB, $dirA)
  Assert ($first -eq $exeB -and $second -eq $exeB) "process HEADROOM_CMD gives the same answer under both PATH orders ($first | $second)"

  # 2. The user value is next, still independent of PATH order.
  $env:HEADROOM_CMD = $null
  $script:userHeadroom = $exeA
  $first = Resolve-Under @($dirA, $dirB)
  $second = Resolve-Under @($dirB, $dirA)
  Assert ($first -eq $exeA -and $second -eq $exeA) "user HEADROOM_CMD gives the same answer under both PATH orders ($first | $second)"

  # 3. Process beats user; a value naming a missing file falls through.
  $env:HEADROOM_CMD = $exeB
  Assert ((Resolve-Under @($dirA)) -eq $exeB) 'process HEADROOM_CMD is read before the user value'
  $env:HEADROOM_CMD = Join-Path $fixture 'gone\headroom.exe'
  Assert ((Resolve-Under @($dirB)) -eq $exeA) 'a process value naming a missing file falls through to the user value'
  $script:userHeadroom = Join-Path $fixture 'gone\headroom.exe'
  Assert ((Resolve-Under @($dirB, $dirA)) -eq $exeB) 'with both values missing, the first headroom on PATH is used'

  # 4. Nothing set and nothing on PATH: the known install locations, then $null.
  $env:HEADROOM_CMD = $null
  $script:userHeadroom = $null
  Assert ($null -eq (Resolve-Under @())) 'no headroom anywhere returns $null'
  $uvBin = Join-Path $userHome '.local\bin'
  New-Item -ItemType Directory -Force -Path $uvBin | Out-Null
  [IO.File]::WriteAllText((Join-Path $uvBin 'headroom.exe'), 'fake')
  Assert ((Resolve-Under @()) -eq (Join-Path $uvBin 'headroom.exe')) 'falls back to the uv tool bin under the profile'
  Assert ((Get-UabsHeadroomCommand -Candidates @((Join-Path $fixture 'none.exe'), $exeA)) -eq $exeA) 'explicit candidates replace the default list and skip a missing one'

  # 5. Writer: an Antigravity entry naming a different but existing headroom.exe
  #    is normalized once, then a second run (other PATH order) writes nothing.
  $agHome = Join-Path $fixture 'antigravity'
  New-Item -ItemType Directory -Force -Path $agHome | Out-Null
  $env:ANTIGRAVITY_HOME = $agHome
  $cfg = Join-Path $agHome 'mcp_config.json'
  $seed = '{' + "`n" + '  "mcpServers": {' + "`n" + '    "headroom": {' + "`n" +
    '      "command": ' + (ConvertTo-Json -InputObject $exeA) + ',' + "`n" +
    '      "args": [' + "`n" + '        "mcp",' + "`n" + '        "serve"' + "`n" + '      ]' + "`n" + '    }' + "`n" + '  }' + "`n" + '}' + "`n"
  [IO.File]::WriteAllText($cfg, $seed)
  # The child reads no key, so no secret can land in the sandbox file.
  foreach ($n in @('CONTEXT7_API_KEY', 'GITHUB_PERSONAL_ACCESS_TOKEN')) { [Environment]::SetEnvironmentVariable($n, $null, 'Process') }
  $env:UABS_KEEP_GLOBAL_MCP = $null
  $env:HEADROOM_CMD = $exeB
  $register = Join-Path $PackRoot 'TOOLS\Add-Reasoning-MCPs.ps1'
  $psExe = Join-Path $psPath 'powershell.exe'

  $env:PATH = (@($dirA, $dirB, $systemPath, $psPath)) -join ';'
  $out1 = & $psExe -NoProfile -ExecutionPolicy Bypass -File $register -Providers Antigravity -Refresh -Quiet 2>&1 | Out-String
  $code1 = $LASTEXITCODE
  $hash1 = (Get-FileHash -LiteralPath $cfg -Algorithm SHA256).Hash
  $bak1 = @(Get-ChildItem -LiteralPath $agHome -Filter 'mcp_config.json.bak-mcp-*' -File)
  $doc = [IO.File]::ReadAllText($cfg) | ConvertFrom-Json
  Assert ($code1 -eq 0) "first registration exits 0 ($code1)"
  Assert ($doc.mcpServers.headroom.command -eq $exeB) "first run normalizes the stale headroom path to the resolved one ($($doc.mcpServers.headroom.command))"
  Assert ($bak1.Count -eq 1) "the one real change leaves one backup ($($bak1.Count))"

  $env:PATH = (@($dirB, $dirA, $systemPath, $psPath)) -join ';'
  $out2 = & $psExe -NoProfile -ExecutionPolicy Bypass -File $register -Providers Antigravity -Refresh -Quiet 2>&1 | Out-String
  $code2 = $LASTEXITCODE
  $hash2 = (Get-FileHash -LiteralPath $cfg -Algorithm SHA256).Hash
  $bak2 = @(Get-ChildItem -LiteralPath $agHome -Filter 'mcp_config.json.bak-mcp-*' -File)
  Assert ($code2 -eq 0) "second registration exits 0 ($code2)"
  Assert ($hash2 -eq $hash1) 'second run under the other PATH order leaves the config byte-identical'
  Assert ($bak2.Count -eq $bak1.Count) "second run makes no backup ($($bak2.Count))"
  Assert ($out2 -match 'Antigravity\s+nothing to add') 'second run reports nothing to add'
  if ($script:fail) { Write-Host '--- first run output ---'; Write-Host $out1; Write-Host '--- second run output ---'; Write-Host $out2 }

  # 5b. context7 from the local copy starts with the bare command `node`. The registrar took it for a
  #     file path and skipped it, so an old npx entry stayed and a new PC got no context7 at all.
  $nodeDir = Join-Path $fixture 'node'
  New-Item -ItemType Directory -Force -Path $nodeDir | Out-Null
  [IO.File]::WriteAllText((Join-Path $nodeDir 'node.exe'), 'fake')
  $c7 = @(([IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json).components | Where-Object { $_.id -eq 'context7' })[0]
  $c7File = [IO.Path]::Combine($env:LOCALAPPDATA, 'Ultimate-AI-Starter-Bundle', 'mcp-servers', 'context7', [string]$c7.version, ([string]$c7.local_entry -replace '/', '\'))
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $c7File) | Out-Null
  [IO.File]::WriteAllText($c7File, '// fake')
  $env:PATH = (@($nodeDir, $dirB, $systemPath, $psPath)) -join ';'
  foreach ($start in @('no entry', 'an old npx entry')) {
    if ($start -eq 'no entry') { Remove-Item -LiteralPath $cfg -Force }
    else { [IO.File]::WriteAllText($cfg, '{"mcpServers": {"context7": {"command": "npx", "args": ["-y", "@upstash/context7-mcp@4.9.20"]}}}') }
    $out3 = & $psExe -NoProfile -ExecutionPolicy Bypass -File $register -Providers Antigravity -Refresh -Quiet 2>&1 | Out-String
    $entry = $null
    if (Test-Path -LiteralPath $cfg -PathType Leaf) { $entry = ([IO.File]::ReadAllText($cfg) | ConvertFrom-Json).mcpServers.context7 }
    Assert ($entry -and $entry.command -eq 'node' -and @($entry.args)[0] -eq $c7File) "with $start context7 is registered from the local copy ($($entry.command) $(@($entry.args) -join ' '))"
    if ($script:fail) { Write-Host $out3 }
  }

  # 6. Grok TOML: the always-on writer stores the path as a TOML basic string
  #    ("C:\\...\\headroom.exe"). Ensure-Headroom-Grok's -SkipIfPresent call must
  #    read that as the same command and leave the file alone; it used to read
  #    "C://..." and rewrite the block (and the always-on writer rewrote it back).
  $grokCfg = Join-Path $fixture 'grok\config.toml'
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $grokCfg) | Out-Null
  $grokSeed = "model = `"x`"`r`n`r`n[mcp_servers.headroom]`r`ncommand = `"" + $exeB.Replace('\', '\\') + "`"`r`nargs = [`"mcp`", `"serve`"]`r`nstartup_timeout_sec = 90`r`n"
  [IO.File]::WriteAllText($grokCfg, $grokSeed)
  $grokHash = (Get-FileHash -LiteralPath $grokCfg -Algorithm SHA256).Hash
  Update-UabsGrokMcpBlock -Name 'headroom' -Command $exeB -ArgList @('mcp', 'serve') -Startup 60 -Tool 600 -SkipIfPresent -ConfigPath $grokCfg
  $grokBaks = @(Get-ChildItem -LiteralPath (Split-Path -Parent $grokCfg) -Filter 'config.toml.before-*' -File)
  Assert ((Get-FileHash -LiteralPath $grokCfg -Algorithm SHA256).Hash -eq $grokHash -and $grokBaks.Count -eq 0) 'Grok block with a TOML-escaped path to the same headroom is left alone (no write, no backup)'
  Update-UabsGrokMcpBlock -Name 'headroom' -Command $exeA -ArgList @('mcp', 'serve') -Startup 60 -Tool 600 -SkipIfPresent -ConfigPath $grokCfg
  $grokBaks = @(Get-ChildItem -LiteralPath (Split-Path -Parent $grokCfg) -Filter 'config.toml.before-*' -File)
  Assert ([IO.File]::ReadAllText($grokCfg) -match [regex]::Escape($exeA.Replace('\', '/')) -and $grokBaks.Count -eq 1) 'a different headroom path is still written, with one backup'
} finally {
  foreach ($n in $names) { [Environment]::SetEnvironmentVariable($n, $saved[$n], 'Process') }
  if ($fixture.StartsWith([IO.Path]::GetTempPath(), [StringComparison]::OrdinalIgnoreCase)) { Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue }
}
if ($script:fail) { Write-Host "HEADROOM RESOLVER GATE: FAIL ($script:fail)" -ForegroundColor Red; exit 1 }
Write-Host 'HEADROOM RESOLVER GATE: PASS'
