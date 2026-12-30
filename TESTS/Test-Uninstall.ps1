<#
.SYNOPSIS
  Sandbox proof for UNINSTALL.ps1: removes every bundle artifact, keeps every
  user artifact byte-identical, and never touches the real machine.

.DESCRIPTION
  Builds a fake USERPROFILE / LOCALAPPDATA / APPDATA with all six provider
  homes under a temp folder (layout of TESTS\test_clean_install_smoke.py) and
  seeds them with the bundle's own writers where practical:
    skills      TOOLS\sync_skills.py sync (real ledgers)
    blocks      Install-UabsPreambleBlock, Update-UabsClaudeAgentTeam,
                Update-UabsCodexAgentTeam, Update-UabsInstructionProfile
    MCP         Add-UabsMcpToml / Add-UabsMcpJson
    hooks       the installer's command shapes, plus the real
                ponytail_auto.py / agent_route_hook.py "wire claude"
    scope       TOOLS\skill_scope.py --fix
  next to user neighbours: a user skill, text before and after the blocks, a
  user hook, user MCP servers, a bundle skill with a local edit and a junction
  skill folder. The uninstaller runs as a child process with every home
  redirected, UABS_UNINSTALL_SANDBOX=1 and a JSON env store instead of HKCU.
  One line per assertion; exit 1 when any fails.
#>
param([string]$PackRoot)

$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$PackRoot = [IO.Path]::GetFullPath($PackRoot)
$uninstall = Join-Path $PackRoot 'UNINSTALL.ps1'
$psExe = (Get-Command powershell.exe -ErrorAction Stop).Source

$results = New-Object System.Collections.Generic.List[object]
function Check([string]$Name, [bool]$Ok, [string]$Detail = '') {
  $results.Add(@{ Name = $Name; Ok = $Ok })
  if ($Ok) { Write-Host ('PASS  ' + $Name) -ForegroundColor Green }
  else { Write-Host ('FAIL  ' + $Name + $(if ($Detail) { ' :: ' + $Detail } else { '' })) -ForegroundColor Red }
}

$envNames = @('USERPROFILE', 'HOME', 'LOCALAPPDATA', 'APPDATA', 'CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'HERMES_HOME',
  'GROK_HOME', 'KIMI_CODE_HOME', 'ANTIGRAVITY_HOME', 'UABS_UNINSTALL_SANDBOX', 'UABS_UNINSTALL_ENV_STORE', 'UABS_PROFILE_ROOT')
$savedEnv = @{}
foreach ($n in $envNames) { $savedEnv[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }

$T = Join-Path ([IO.Path]::GetTempPath()) ('uabs-uninstall-test-' + [guid]::NewGuid().ToString('N').Substring(0, 10))
$H = Join-Path $T 'home'
$L = Join-Path $H 'AppData\Local'
$R = Join-Path $H 'AppData\Roaming'
$state = Join-Path $L 'Ultimate-AI-Starter-Bundle'
$claude = Join-Path $H '.claude'
$codex = Join-Path $H '.codex'
$agentsSkills = Join-Path $H '.agents\skills'
$hermes = Join-Path $L 'hermes'
$grok = Join-Path $H '.grok'
$kimi = Join-Path $H '.kimi-code'
$ag = Join-Path $H '.gemini\config'
$reports = Join-Path $T 'reports'
$envStore = Join-Path $T 'env-store.json'
$junction = Join-Path $claude 'skills\coding-discipline'
$utf8 = New-Object Text.UTF8Encoding $false

function Write-Text([string]$Path, [string]$Text) {
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
  [IO.File]::WriteAllText($Path, $Text, $utf8)
}
function Get-Hash([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }
function Get-Snapshot {
  # Every file under the sandbox except PowerShell's own startup cache and the
  # report folder: path -> SHA256, plus every directory.
  # PowerShell names are case-insensitive: $T must stay the sandbox root string.
  if ($T -isnot [string] -or -not [IO.Path]::IsPathRooted($T) -or -not (Test-Path -LiteralPath $T -PathType Container)) { throw ('sandbox root lost: ' + $T) }
  $map = @{}
  $skip = @((Join-Path $L 'Microsoft'), $reports)
  foreach ($d in [IO.Directory]::GetDirectories($T, '*', [IO.SearchOption]::AllDirectories)) {
    if (@($skip | Where-Object { $d.StartsWith($_, [StringComparison]::OrdinalIgnoreCase) }).Count) { continue }
    $map['DIR ' + $d.Substring($T.Length)] = ''
  }
  foreach ($f in [IO.Directory]::GetFiles($T, '*', [IO.SearchOption]::AllDirectories)) {
    if (@($skip | Where-Object { $f.StartsWith($_, [StringComparison]::OrdinalIgnoreCase) }).Count) { continue }
    $map[$f.Substring($T.Length)] = Get-Hash $f
  }
  return $map
}
function Compare-Snapshot($A, $B) {
  $diff = @()
  foreach ($k in $A.Keys) { if (-not $B.ContainsKey($k)) { $diff += ('gone ' + $k) } elseif ($A[$k] -cne $B[$k]) { $diff += ('changed ' + $k) } }
  foreach ($k in $B.Keys) { if (-not $A.ContainsKey($k)) { $diff += ('new ' + $k) } }
  return ,$diff
}
function Invoke-Uninstall([string[]]$UArgs) {
  $saved = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try { $out = & $psExe -NoProfile -ExecutionPolicy Bypass -File $uninstall @UArgs 2>&1 | Out-String; $code = $LASTEXITCODE }
  finally { $ErrorActionPreference = $saved }
  return @{ Code = $code; Out = $out }
}
function Read-Report([string]$Path) { [IO.File]::ReadAllText($Path) | ConvertFrom-Json }
function Test-Marker([string]$Root) {
  # Bundle marker strings anywhere under $Root (bundle state folder excluded).
  $rx = 'UABS-PREAMBLE|UABS-PROFILE|UABS-PACK:|agent-team:start|codex-agent-team:start|uabs-managed:|uabs tool path|UABS-SKILL-SCOPE|Ultimate-AI-Starter-Bundle[\\/]+hooks'
  $hits = @()
  foreach ($f in [IO.Directory]::GetFiles($Root, '*', [IO.SearchOption]::AllDirectories)) {
    if ($f.StartsWith($state, [StringComparison]::OrdinalIgnoreCase) -or $f.StartsWith((Join-Path $L 'Microsoft'), [StringComparison]::OrdinalIgnoreCase)) { continue }
    $text = [IO.File]::ReadAllText($f)
    if ([regex]::IsMatch($text, $rx)) { $hits += $f.Substring($T.Length) }
  }
  return ,$hits
}
function Invoke-Py([string[]]$PyArgs) {
  $saved = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try { $out = & $script:py @PyArgs 2>&1 | Out-String; $code = $LASTEXITCODE } finally { $ErrorActionPreference = $saved }
  if ($code -ne 0) { throw ('python ' + ($PyArgs -join ' ') + ' failed: ' + $out) }
  return $out
}

$exitCode = 1
try {
  New-Item -ItemType Directory -Force -Path $L, $R, $reports | Out-Null
  # Work from inside the sandbox: a relative path can then never land in the pack.
  $savedLocation = Get-Location
  $savedCurrentDir = [Environment]::CurrentDirectory
  Set-Location -LiteralPath $T
  [Environment]::CurrentDirectory = $T
  $env:USERPROFILE = $H; $env:HOME = $H; $env:LOCALAPPDATA = $L; $env:APPDATA = $R
  $env:CLAUDE_CONFIG_DIR = $claude; $env:CODEX_HOME = $codex; $env:HERMES_HOME = $hermes
  $env:GROK_HOME = $grok; $env:KIMI_CODE_HOME = $kimi; $env:ANTIGRAVITY_HOME = $ag
  $env:UABS_UNINSTALL_SANDBOX = '1'; $env:UABS_UNINSTALL_ENV_STORE = $envStore
  $env:UABS_PROFILE_ROOT = Join-Path $T 'profile'
  foreach ($d in @($claude, $codex, $hermes, $grok, $kimi, $ag)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }

  . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
  . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
  $script:py = Get-UabsPythonExecutable
  if (-not $script:py) { throw 'Python is required for this test (TOOLS\sync_skills.py seeds the ledgers).' }
  $soul = Join-Path $PackRoot '2-PREAMBLES\SOUL.md'
  $aio = Join-Path $PackRoot '0-NATIVE-REASONING\AIO-INSTRUCTION.md'

  # ---- skills: real ledgers through sync_skills.py -------------------------
  $src = Join-Path $T 'src-skills'
  $skillNames = @('agent-team', 'ai-tooling-stack', 'coding-discipline', 'grilling')
  foreach ($s in $skillNames) { Copy-Item -LiteralPath (Join-Path $PackRoot ('_CANONICAL-SKILLS\' + $s)) -Destination (Join-Path $src $s) -Recurse }
  $sync = Join-Path $PackRoot 'TOOLS\sync_skills.py'
  $skillTargets = @(
    @{ To = (Join-Path $claude 'skills'); Provider = 'Claude' },
    @{ To = $agentsSkills; Provider = 'Codex' },
    @{ To = (Join-Path $hermes 'skills'); Provider = 'Hermes' },
    @{ To = (Join-Path $hermes 'profiles\code\skills'); Provider = 'Hermes.code' }
  )
  foreach ($target in $skillTargets) { [void](Invoke-Py @($sync, 'sync', '--from', $src, '--to', $target.To, '--provider', $target.Provider, '--state-root', $state)) }
  Check 'seed: sync_skills.py wrote four ledgers' (@(Get-ChildItem -LiteralPath (Join-Path $state 'managed-skills') -Filter '*.json').Count -eq 4)
  # Local edit, a junction, an interpreter cache, user and other-tool skills.
  [IO.File]::AppendAllText((Join-Path $claude 'skills\grilling\SKILL.md'), "`nmy local note`n", $utf8)
  $elsewhere = Join-Path $T 'elsewhere\coding-discipline'
  Copy-Item -LiteralPath (Join-Path $src 'coding-discipline') -Destination $elsewhere -Recurse
  [IO.Directory]::Delete($junction, $true)
  New-Item -ItemType Junction -Path $junction -Target $elsewhere | Out-Null
  Write-Text (Join-Path $agentsSkills 'agent-team\__pycache__\x.cpython-314.pyc') 'cache'
  Write-Text (Join-Path $claude 'skills\my-own-skill\SKILL.md') "---`nname: my-own-skill`ndescription: mine`n---`nbody`n"
  Write-Text (Join-Path $claude 'skills\roblox-demo\SKILL.md') "---`nname: roblox-demo`ndescription: from another tool`n---`nbody`n"
  Write-Text (Join-Path $agentsSkills 'roblox-demo\SKILL.md') "---`nname: roblox-demo`ndescription: from another tool`n---`nbody`n"
  Copy-Item -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\optional-skills\melty-mashups') -Destination (Join-Path $claude 'skills\melty-mashups') -Recurse

  # ---- instruction files through the installer's own writers ---------------
  $claudeMd = Join-Path $claude 'CLAUDE.md'
  $userBefore = "# Mine`r`nUser before.`r`n"
  $userAfter = "`r`nUser after.`r`n"
  Write-Text $claudeMd $userBefore
  [void](Update-UabsInstructionProfile -Path $claudeMd -Text 'likes tea')
  Install-UabsPreambleBlock -Path $claudeMd -SoulFile $soul -AioFile $aio
  [void](Update-UabsClaudeAgentTeam -Path $claudeMd -Text ([IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\claude-team\AGENT-TEAM.md'))))
  [IO.File]::AppendAllText($claudeMd, $userAfter, $utf8)
  $codexMd = Join-Path $codex 'AGENTS.md'
  # Older installers copied a starter head into a missing AGENTS.md; the last
  # one shipped is archived with the retired heads.
  Copy-Item -LiteralPath (Join-Path $PackRoot '1-TAILORED-PROVIDER-TREES\RETIRED-STARTER-HEADS\Codex-20261213-4a911435.txt') -Destination $codexMd
  Install-UabsPreambleBlock -Path $codexMd -SoulFile $soul -AioFile $aio
  [void](Update-UabsCodexAgentTeam -Path $codexMd -Text ([IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\codex-team\AGENT-TEAM.md'))))
  $hermesSoul = Join-Path $hermes 'SOUL.md'
  Write-Text $hermesSoul "Hermes persona line.`r`n"
  Install-UabsPreambleBlock -Path $hermesSoul -SoulFile $soul -AioFile $aio
  $profileSoul = Join-Path $hermes 'profiles\code\SOUL.md'
  Install-UabsPreambleBlock -Path $profileSoul -SoulFile $soul -AioFile $aio
  Write-Text (Join-Path $kimi 'AGENTS.md') "# Kimi notes`n"
  Write-Text (Join-Path $claude 'CLAUDE.md.mybackup.bak') "my own backup`n"
  # No marker line on disk: the instruction ledger records where the blocks are.
  $claudeMarked = Get-UabsInstructionText $claudeMd
  Check 'seed: CLAUDE.md carries profile, team and preamble blocks (restored from the instruction ledger)' (($claudeMarked -match '<!-- UABS-PROFILE -->') -and ($claudeMarked -match '<!-- agent-team:start -->') -and ($claudeMarked -match '<!-- UABS-PREAMBLE -->'))
  $seededInstructions = @($claudeMd, $codexMd, $hermesSoul, $profileSoul)
  $markedOnDisk = @($seededInstructions | Where-Object { [IO.File]::ReadAllText($_) -match '<!--' })
  Check 'seed: instruction files carry no marker lines' ($markedOnDisk.Count -eq 0) ($markedOnDisk -join '; ')
  $soulLine = (([IO.File]::ReadAllText($soul)).Trim() -split '\r?\n')[0]

  # ---- agents and output style ----------------------------------------------
  foreach ($a in @(Get-ChildItem -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\claude-agents') -Filter '*.md')) { Copy-Item -LiteralPath $a.FullName -Destination (Join-Path (New-Item -ItemType Directory -Force -Path (Join-Path $claude 'agents')).FullName $a.Name) }
  Write-Text (Join-Path $claude 'agents\planner.md.before-uabs-20260101-000000.bak') "# my planner`n"
  Write-Text (Join-Path $claude 'agents\my-agent.md') "# my agent`n"
  foreach ($a in @(Get-ChildItem -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\provider-agents\Codex') -File)) { Copy-Item -LiteralPath $a.FullName -Destination (Join-Path (New-Item -ItemType Directory -Force -Path (Join-Path $codex 'agents')).FullName $a.Name) }
  foreach ($a in @(Get-ChildItem -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\provider-agents\Kimi') -File)) { Copy-Item -LiteralPath $a.FullName -Destination (Join-Path (New-Item -ItemType Directory -Force -Path (Join-Path $kimi 'agents')).FullName $a.Name) }
  Write-Text (Join-Path $kimi 'agents\mine.md') "---`ndescription: mine`n---`nmine`n"
  Write-Text (Join-Path $codex 'agents\mine.toml') "name = `"mine`"`n"
  Install-UabsBundleStyle -PackRoot $PackRoot
  Write-Text (Join-Path $claude 'output-styles\Mine.md') "---`nname: Mine`n---`nmine`n"

  # ---- hooks -------------------------------------------------------------------
  $hooksDir = Join-Path $state 'hooks'
  New-Item -ItemType Directory -Force -Path $hooksDir | Out-Null
  foreach ($n in @('ponytail_auto.py', 'agent_route_hook.py', 'pre_tool_hook.py', 'post_tool_hook.py', 'completeness_gate.py')) {
    Copy-Item -LiteralPath (Join-Path $PackRoot ('TOOLS\hooks\' + $n)) -Destination (Join-Path $hooksDir $n)
  }
  # Retired hooks an older release installed; their entries must go too.
  foreach ($n in @('eol_guard.py', 'assumption_gate.py')) { Write-Text (Join-Path $hooksDir $n) "# retired`n" }
  $pyQ = '"' + $script:py + '" '
  $userGroup = [ordered]@{ matcher = 'Bash'; hooks = @([ordered]@{ type = 'command'; command = 'mine.exe --check' }) }
  $settings = [ordered]@{
    model = 'opus'
    hooks = [ordered]@{
      PreToolUse = @(
        [ordered]@{ matcher = 'Bash|Shell'; hooks = @([ordered]@{ type = 'command'; command = ($pyQ + '"' + (Join-Path $hooksDir 'pre_tool_hook.py') + '" --pre'); timeout = 15 }) },
        [ordered]@{ matcher = 'Bash'; hooks = @([ordered]@{ type = 'command'; command = 'mine.exe --check' }, [ordered]@{ type = 'command'; command = ($pyQ + '"' + (Join-Path $hooksDir 'eol_guard.py') + '" --post'); timeout = 15 }) }
      )
      PostToolUse = @([ordered]@{ matcher = 'Write'; hooks = @([ordered]@{ type = 'command'; command = ($pyQ + '"' + (Join-Path $hooksDir 'post_tool_hook.py') + '" --post'); timeout = 15 }) })
      # The form a current Claude Code gets: the program and its arguments, no shell.
      Stop = @([ordered]@{ hooks = @([ordered]@{ type = 'command'; command = [string]$script:py; args = @((Join-Path $hooksDir 'completeness_gate.py'), '--stop'); timeout = 30 }) },
               [ordered]@{ hooks = @([ordered]@{ type = 'command'; command = ($pyQ + '"' + (Join-Path $hooksDir 'assumption_gate.py') + '" --stop'); timeout = 30 }) })
    }
  }
  Write-Text (Join-Path $claude 'settings.json') ((ConvertTo-UabsJsonText $settings) + "`n")
  [void](Invoke-Py @((Join-Path $hooksDir 'ponytail_auto.py'), 'wire', 'claude'))
  [void](Invoke-Py @((Join-Path $hooksDir 'agent_route_hook.py'), 'wire', 'claude'))
  $grokHooks = [ordered]@{ hooks = [ordered]@{
    PreToolUse = @([ordered]@{ matcher = 'Bash'; hooks = @([ordered]@{ type = 'command'; command = ('& ' + $pyQ + '"' + (Join-Path $hooksDir 'pre_tool_hook.py') + '" --pre'); timeout = 15 }) })
    Stop = @([ordered]@{ hooks = @([ordered]@{ type = 'command'; command = ('& ' + $pyQ + '"' + (Join-Path $hooksDir 'completeness_gate.py') + '" --stop'); timeout = 30 }) })
  } }
  Write-Text (Join-Path $grok 'hooks\ultimate-bundle.json') (ConvertTo-UabsJsonText $grokHooks)
  # Kimi: the blocks as kimi_wire.py writes them, next to a hook of the user's.
  $kimiToml = Join-Path $kimi 'config.toml'
  $kimiTomlUser = "default_model = `"mine`"`n`n[[hooks]]`nevent = `"Stop`"`ncommand = `"node mine.mjs`"`n"
  Write-Text $kimiToml ($kimiTomlUser + "`n[[hooks]]`nevent = `"PreToolUse`"`nmatcher = '^Bash$'`ncommand = '" + $pyQ + '"' + (Join-Path $hooksDir 'pre_tool_hook.py') + "`" --pre'`ntimeout = 15`n" +
    "`n[[hooks]]`nevent = `"Stop`"`ncommand = '" + $pyQ + '"' + (Join-Path $hooksDir 'completeness_gate.py') + "`" --stop --kimi'`ntimeout = 30`n")
  $agHooks = [ordered]@{
    'user-hook' = [ordered]@{ PreToolUse = @([ordered]@{ matcher = 'run_command'; hooks = @([ordered]@{ type = 'command'; command = 'mine.exe' }) }) }
    'uabs-pre-tool' = [ordered]@{ PreToolUse = @([ordered]@{ matcher = 'run_command'; hooks = @([ordered]@{ type = 'command'; command = ($pyQ + '"' + (Join-Path $hooksDir 'pre_tool_hook.py') + '" --pre'); timeout = 20 }) }) }
    'uabs-stop' = [ordered]@{ Stop = @([ordered]@{ type = 'command'; command = ($pyQ + '"' + (Join-Path $hooksDir 'completeness_gate.py') + '" --stop'); timeout = 30 }) }
    'uabs-post-tool' = [ordered]@{ PostToolUse = @([ordered]@{ matcher = 'write_file'; hooks = @([ordered]@{ type = 'command'; command = ($pyQ + '"' + (Join-Path $hooksDir 'post_tool_hook.py') + '" --post'); timeout = 10 }) }) }
    'uabs-eol-guard' = [ordered]@{ PostToolUse = @([ordered]@{ matcher = 'write_file'; hooks = @([ordered]@{ type = 'command'; command = ($pyQ + '"' + (Join-Path $hooksDir 'eol_guard.py') + '" --post'); timeout = 10 }) }) }
  }
  Write-Text (Join-Path $ag 'hooks.json') (ConvertTo-UabsJsonText $agHooks)

  # ---- skill listing scope (real tool) ----------------------------------------
  $grokToml = Join-Path $grok 'config.toml'
  $grokTomlUser = "[ui]`ntheme = `"mine`"`n"
  Write-Text $grokToml $grokTomlUser
  [void](Invoke-Py @((Join-Path $PackRoot 'TOOLS\skill_scope.py'), '--fix', '--provider', 'claude,codex,grok,kimi'))
  # Grok saves its config without comments: only the receipt still knows whose names these are.
  Write-Text $grokToml ([regex]::Replace([IO.File]::ReadAllText($grokToml), '(?m)^[ \t]*#[^\n]*\n', ''))
  Check 'seed: skill scope and hooks share the Grok and Kimi configs' (([IO.File]::ReadAllText($grokToml) -match 'roblox-demo') -and ([IO.File]::ReadAllText($grokToml) -notmatch 'UABS-') -and
    ([IO.File]::ReadAllText($kimiToml) -match '(?s)completeness_gate.*UABS-SKILL-SCOPE-BEGIN.*roblox-demo')) ([IO.File]::ReadAllText($grokToml) + [IO.File]::ReadAllText($kimiToml))
  $seededSettings = [IO.File]::ReadAllText((Join-Path $claude 'settings.json'))
  Check 'seed: hooks and skill scope wired into settings.json' (($seededSettings -match 'roblox-demo') -and ($seededSettings -match 'UserPromptSubmit') -and ($seededSettings -match 'agent_route_hook'))

  # ---- MCP ----------------------------------------------------------------------
  $toolboxExe = Join-Path $H '.local\bin\uabs-toolbox.exe'
  $claudeJson = [ordered]@{
    numStartups = 3
    mcpServers = [ordered]@{
      context7 = [ordered]@{ command = 'npx'; args = @('-y', '@upstash/context7-mcp@4.9.9') }
      'my-server' = [ordered]@{ command = 'node'; args = @('srv.js') }
      toolbox = [ordered]@{ command = $toolboxExe; args = @(); env = [ordered]@{ UABS_PYTHON = 'C:\Py\python.exe' } }
      headroom = [ordered]@{ command = 'headroom'; args = @('mcp', 'serve', '--verbose') }
    }
  }
  # Servers of the user under the bundle's names: the command from the server's own manual, and working copies elsewhere.
  $ownExe = @('headroom', 'uabs-toolbox' | ForEach-Object { Join-Path $R "mine\$_.exe" })
  foreach ($exe in $ownExe) { Write-Text $exe 'mine' }
  $agMcp = Join-Path $ag 'mcp_config.json'
  Write-Text $agMcp ((ConvertTo-UabsJsonText ([ordered]@{ mcpServers = [ordered]@{
    context7 = [ordered]@{ command = 'npx'; args = @('-y', '@upstash/context7-mcp') }
    headroom = [ordered]@{ command = $ownExe[0]; args = @('mcp', 'serve') }
    toolbox = [ordered]@{ command = $ownExe[1]; args = @() }
  } })) + "`n")
  $ownMcp = [IO.File]::ReadAllText($agMcp)
  Write-Text (Join-Path $H '.claude.json') ((ConvertTo-UabsJsonText $claudeJson) + "`n")
  $codexToml = Join-Path $codex 'config.toml'
  $codexUser = "model = `"gpt`"`r`n`r`n# my server`r`n[mcp_servers.mine]`r`ncommand = `"mine.exe`"`r`n"
  Write-Text $codexToml $codexUser
  $codexScoped = [IO.File]::ReadAllText($codexToml)
  $context7 = @{ id = 'context7'; command = 'npx'; args = @('-y', '@upstash/context7-mcp@4.9.9'); note = 'live library/API docs - stops invented signatures'; key = 'CONTEXT7_API_KEY' }
  [void](Add-UabsMcpToml -Path $codexToml -Section 'mcp_servers' -Servers @($context7) -Provider 'Codex')
  $headroomServer = @{ id = 'headroom'; command = (Join-Path $R 'Python\Scripts\headroom.exe'); args = @('mcp', 'serve'); note = 'context inspection and compression'; key = $null }
  Write-Text $headroomServer.command 'registered'  # the copy HEADROOM_CMD names in the environment store below
  [void](Add-UabsMcpJson -Path (Join-Path $kimi 'mcp.json') -Section 'mcpServers' -Servers @($headroomServer) -Provider 'Kimi')
  Check 'seed: context7 appended to the Codex config' (([IO.File]::ReadAllText($codexToml)) -match '\[mcp_servers\.context7\]')

  # ---- bash profile, environment store, install record ------------------------
  $bashBlock = "# >>> uabs tool path >>>`nif [ -f `"/c/x/bash-tool-path.sh`" ]; then . `"/c/x/bash-tool-path.sh`"; fi`n# <<< uabs tool path <<<"
  $bashUser = "alias ll='ls -l'`n"
  Write-Text (Join-Path $H '.bashrc') ($bashUser + $bashBlock + "`n")
  Write-Text (Join-Path $H '.profile') ($bashBlock + "`n")
  Write-Text (Join-Path $state 'backups\bash-profile\.bashrc-20260101-000000-000') $bashUser
  Write-Text (Join-Path $state 'bash-tool-path.sh') "export PATH=x`n"
  Write-Text (Join-Path $state 'bin\demo.cmd') "@echo demo`r`n"
  Write-Text (Join-Path $state 'toolchains\go\bin\go.exe') 'go'
  Write-Text (Join-Path $state 'plugins-src\superpowers\README.md') 'plugin'
  $envDoc = [ordered]@{
    user = ('C:\Windows;' + (Join-Path $state 'bin') + ';' + (Join-Path $H '.local\bin') + ';' + (Join-Path $state 'toolchains\go\bin'))
    machine = ''
    env = [ordered]@{
      BASH_ENV = (Join-Path $state 'bash-tool-path.sh'); UABS_TOOLBOX_CMD = $toolboxExe; HEADROOM_CMD = $headroomServer.command
      UABS_PYTHON = 'C:\Py\python.exe'; UV_PYTHON = 'C:\Py\python.exe'; UV_PYTHON_DOWNLOADS = 'never'; PYTHONUTF8 = '1'
      PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'; GODOT_PATH = 'C:\Godot\godot.exe'; MY_VAR = 'keep'
    }
  }
  Write-Text $envStore (ConvertTo-UabsJsonText $envDoc)
  Write-Text (Join-Path $state 'backups\shared-python\20260101-000000-000.json') (ConvertTo-Json @{ Path = 'C:\Windows'; UABS_PYTHON = $null; UV_PYTHON = $null; UV_PYTHON_DOWNLOADS = $null; PYTHONUTF8 = '1'; PYTHON_MANAGER_AUTOMATIC_INSTALL = $null })
  Write-Text (Join-Path $state 'backups\user-path-0001.json') (ConvertTo-Json @{ schema = 1; user_path = 'C:\Windows'; added_directories = @((Join-Path $H '.local\bin'), (Join-Path $state 'bin')) })
  Write-Text (Join-Path $state 'install-state.json') (ConvertTo-Json -Depth 5 @{
    version = 'test'; providers = @('Claude', 'Codex', 'Hermes'); pack_root = $PackRoot
    components = @{ 'uabs-toolbox' = @{ exe = $toolboxExe; status = 'installed' }; headroom = @{ exe = 'C:\Tools\headroom.exe'; status = 'installed' } }
  })

  Write-Text (Join-Path $state 'step-memo.json') "{`"schema`": 1}`n"

  # ---- user artifacts that must stay byte-identical ---------------------------
  $userFiles = @(
    (Join-Path $claude 'skills\my-own-skill\SKILL.md'), (Join-Path $claude 'skills\roblox-demo\SKILL.md'),
    (Join-Path $claude 'skills\grilling\SKILL.md'), (Join-Path $elsewhere 'SKILL.md'),
    (Join-Path $claude 'agents\my-agent.md'), (Join-Path $codex 'agents\mine.toml'),
    (Join-Path $claude 'output-styles\Mine.md'), (Join-Path $kimi 'AGENTS.md'), (Join-Path $claude 'CLAUDE.md.mybackup.bak'),
    (Join-Path $state 'toolchains\go\bin\go.exe'), (Join-Path $state 'plugins-src\superpowers\README.md')
  )
  $userHashes = @{}
  foreach ($f in $userFiles) { $userHashes[$f] = Get-Hash $f }
  $claudeMdBefore = [IO.File]::ReadAllText($claudeMd)

  # ================================================================== dry run
  $snap0 = Get-Snapshot
  Check 'snapshot covers the seeded sandbox' (($snap0.Count -gt 100) -and $snap0.ContainsKey($claudeMd.Substring($T.Length))) ([string]$snap0.Count)
  $dry = Invoke-Uninstall @('-ReportPath', (Join-Path $reports 'dry.json'))
  Check 'dry run exits 0' ($dry.Code -eq 0) $dry.Out
  $diff = Compare-Snapshot $snap0 (Get-Snapshot)
  Check 'dry run changes zero bytes' ($diff.Count -eq 0) ($diff -join '; ')
  $dryReport = Read-Report (Join-Path $reports 'dry.json')
  Check 'dry run report plans changes and performs none' (($dryReport.summary.planned -gt 0) -and ($dryReport.summary.done -eq 0) -and ($dryReport.mode -eq 'dry-run'))

  $scoped = Invoke-Uninstall @('-Providers', 'Codex', '-ReportPath', (Join-Path $reports 'dry-codex.json'))
  $scopedReport = Read-Report (Join-Path $reports 'dry-codex.json')
  $outside = @($scopedReport.actions | Where-Object { $_.path -notmatch '(?i)\\\.codex\\|\\\.codex$|\\\.agents\\|skill_scope|\\step-memo\.json$' })
  Check '-Providers Codex plans only Codex changes' (($scoped.Code -eq 0) -and $scopedReport.actions.Count -gt 0 -and $outside.Count -eq 0) (($outside | ForEach-Object { $_.path }) -join '; ')

  # A real run (no test environment store) honours the installer's lock. Hold
  # it here (or find a real install already holding it): -Apply must refuse
  # before it changes anything. Machine state stays off for this run.
  $lock = New-Object System.Threading.Mutex($false, 'Local\UltimateAIStarterBundle-Install')
  $lockHeld = $false
  try { $lockHeld = $lock.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $lockHeld = $true }
  $savedStore = $env:UABS_UNINSTALL_ENV_STORE
  try {
    $env:UABS_UNINSTALL_ENV_STORE = $null
    $locked = Invoke-Uninstall @('-Apply', '-NoMachineState', '-ReportPath', (Join-Path $reports 'locked.json'))
  } finally {
    $env:UABS_UNINSTALL_ENV_STORE = $savedStore
    if ($lockHeld) { $lock.ReleaseMutex() }
    $lock.Dispose()
  }
  $diff = Compare-Snapshot $snap0 (Get-Snapshot)
  Check '-Apply refuses while the installer lock is held and changes nothing' (($locked.Code -eq 1) -and ($locked.Out -match 'installer is running') -and ($diff.Count -eq 0)) ($locked.Out + ($diff -join '; '))

  # ==================================================================== apply
  $apply = Invoke-Uninstall @('-Apply', '-ReportPath', (Join-Path $reports 'apply.json'))
  Check 'apply exits 0' ($apply.Code -eq 0) $apply.Out
  $report = Read-Report (Join-Path $reports 'apply.json')
  Check 'apply report has no failed action' ($report.summary.failed -eq 0) (($report.actions | Where-Object { $_.status -eq 'failed' } | ForEach-Object { $_.path + ': ' + $_.error }) -join '; ')

  $goneSkills = @()
  foreach ($d in @((Join-Path $claude 'skills\agent-team'), (Join-Path $claude 'skills\ai-tooling-stack'), (Join-Path $claude 'skills\melty-mashups'))) { if (Test-Path -LiteralPath $d) { $goneSkills += $d } }
  foreach ($target in @($skillTargets | Where-Object { $_.Provider -ne 'Claude' })) { foreach ($s in $skillNames) { if (Test-Path -LiteralPath (Join-Path $target.To $s)) { $goneSkills += (Join-Path $target.To $s) } } }
  Check 'ledger skills removed in Claude, Codex, Hermes and the Hermes profile (cache-only drift too)' ($goneSkills.Count -eq 0) ($goneSkills -join '; ')
  Check 'edited bundle skill kept and reported' ((Test-Path -LiteralPath (Join-Path $claude 'skills\grilling\SKILL.md')) -and @($report.left_in_place | Where-Object { $_.kind -eq 'skill-edited' -and $_.path -like '*grilling' }).Count -eq 1)
  $isJunction = (Test-Path -LiteralPath $junction) -and ([bool]((Get-Item -LiteralPath $junction -Force).Attributes -band [IO.FileAttributes]::ReparsePoint))
  Check 'junction skill folder untouched and reported' ($isJunction -and (Test-Path -LiteralPath (Join-Path $elsewhere 'SKILL.md')) -and @($report.left_in_place | Where-Object { $_.kind -eq 'skill-link' }).Count -ge 1)
  Check 'empty sync staging folder removed' (-not (Test-Path -LiteralPath (Join-Path $claude '.uabs-skill-work')))

  Check 'CLAUDE.md: user text before and after the blocks byte-for-byte' ([IO.File]::ReadAllText($claudeMd) -ceq ($userBefore + $userAfter)) ([IO.File]::ReadAllText($claudeMd))
  Check 'Codex AGENTS.md holding only a retired starter head is removed' (-not (Test-Path -LiteralPath $codexMd))
  $soulLeft = @($seededInstructions | Where-Object { (Test-Path -LiteralPath $_) -and ([IO.File]::ReadAllText($_)).Contains($soulLine) })
  Check 'no instruction file keeps the bundle text' ($soulLeft.Count -eq 0) ($soulLeft -join '; ')
  $ledgerLeft = Read-UabsInstructionLedger (Join-Path $state 'instruction-blocks.json')
  $ledgerKept = @($seededInstructions | Where-Object { $null -ne $ledgerLeft -and $ledgerLeft.Contains((Get-UabsInstructionLedgerKey $_)) })
  Check 'instruction ledger entries of the cleaned files are gone' ($ledgerKept.Count -eq 0) ($ledgerKept -join '; ')
  Check 'Hermes SOUL.md keeps the persona line exactly' ([IO.File]::ReadAllText($hermesSoul) -ceq "Hermes persona line.`r`n")
  Check 'preamble-only Hermes profile SOUL.md is emptied, kept and reported' ((Test-Path -LiteralPath $profileSoul) -and -not ([IO.File]::ReadAllText($profileSoul)).Trim() -and @($report.left_in_place | Where-Object { $_.path -eq $profileSoul }).Count -eq 1)

  $agentLeft = @(Get-ChildItem -LiteralPath (Join-Path $claude 'agents') -File | Where-Object { ([IO.File]::ReadAllText($_.FullName)) -match 'uabs-managed' })
  Check 'stamped Claude agents removed' ($agentLeft.Count -eq 0) (($agentLeft | ForEach-Object Name) -join ', ')
  Check 'user planner.md restored from the installer backup' ([IO.File]::ReadAllText((Join-Path $claude 'agents\planner.md')) -ceq "# my planner`n")
  Check 'stamped Codex agents removed' (@(Get-ChildItem -LiteralPath (Join-Path $codex 'agents') -File | Where-Object { $_.Name -ne 'mine.toml' }).Count -eq 0)
  Check 'Bundle output style removed' (-not (Test-Path -LiteralPath (Join-Path $claude 'output-styles\Bundle.md')))

  $set = [IO.File]::ReadAllText((Join-Path $claude 'settings.json')) | ConvertFrom-Json
  $hookEvents = @($set.hooks.PSObject.Properties.Name)
  $onlyUser = ($hookEvents.Count -eq 1) -and ($hookEvents[0] -eq 'PreToolUse') -and (@($set.hooks.PreToolUse).Count -eq 1) -and
    ((ConvertTo-Json $set.hooks.PreToolUse[0] -Compress -Depth 8) -ceq (ConvertTo-Json ([pscustomobject]$userGroup) -Compress -Depth 8))
  Check 'Claude settings.json keeps only the user hook (gates, prompt and agent-route hooks gone)' $onlyUser (ConvertTo-Json $set.hooks -Compress -Depth 8)
  Check 'Claude settings.json keeps unrelated keys; skill scope override undone' (($set.model -eq 'opus') -and -not ($set.PSObject.Properties.Name -contains 'skillOverrides' -and $set.skillOverrides.PSObject.Properties.Name -contains 'roblox-demo'))
  Check 'Codex config.toml is byte-identical to the user original (MCP and skill-scope blocks gone)' ([IO.File]::ReadAllText($codexToml) -ceq $codexUser) ([IO.File]::ReadAllText($codexToml))
  Check 'Grok bundle hook file removed' (-not (Test-Path -LiteralPath (Join-Path $grok 'hooks\ultimate-bundle.json')))
  $agAfter = [IO.File]::ReadAllText((Join-Path $ag 'hooks.json')) | ConvertFrom-Json
  Check 'stamped Kimi agents removed, the user''s kept' ((@(Get-ChildItem -LiteralPath (Join-Path $kimi 'agents') -File).Name -join ',') -eq 'mine.md')
  Check 'Grok config.toml is the user''s again, though its scope markers were gone' ([IO.File]::ReadAllText($grokToml) -ceq $grokTomlUser) ([IO.File]::ReadAllText($grokToml))
  Check 'Kimi config.toml is the user''s again, byte for byte' ([IO.File]::ReadAllText($kimiToml) -ceq $kimiTomlUser) ([IO.File]::ReadAllText($kimiToml))
  Check 'Antigravity hooks.json keeps only the user entry' ((@($agAfter.PSObject.Properties.Name) -join ',') -eq 'user-hook')

  $cj = [IO.File]::ReadAllText((Join-Path $H '.claude.json')) | ConvertFrom-Json
  $cjNames = @($cj.mcpServers.PSObject.Properties.Name) -join ','
  Check 'Claude MCP: context7 and toolbox removed; user servers and a same-named variant kept' (($cjNames -eq 'my-server,headroom') -and ($cj.numStartups -eq 3) -and ((ConvertTo-Json $cj.mcpServers.headroom -Compress) -ceq (ConvertTo-Json ([pscustomobject]$claudeJson.mcpServers.headroom) -Compress))) $cjNames
  Check 'Antigravity MCP: an unpinned context7 and working copies of the user are kept' ([IO.File]::ReadAllText($agMcp) -ceq $ownMcp)
  $kj = [IO.File]::ReadAllText((Join-Path $kimi 'mcp.json')) | ConvertFrom-Json
  Check 'Kimi MCP: bundle headroom removed, the copy HEADROOM_CMD names' (@($kj.mcpServers.PSObject.Properties).Count -eq 0)

  Check '.bashrc back to the user text; bundle-created .profile removed' (([IO.File]::ReadAllText((Join-Path $H '.bashrc')) -ceq $bashUser) -and -not (Test-Path -LiteralPath (Join-Path $H '.profile')))
  $envAfter = [IO.File]::ReadAllText($envStore) | ConvertFrom-Json
  $envKept = (@($envAfter.env.PSObject.Properties.Name) | Sort-Object) -join ','
  $pathOk = $envAfter.user -ceq ('C:\Windows;' + (Join-Path $H '.local\bin') + ';' + (Join-Path $state 'toolchains\go\bin'))
  Check 'env store: bundle PATH folder and recorded variables removed, everything else kept' ($pathOk -and $envKept -eq 'GODOT_PATH,HEADROOM_CMD,MY_VAR,PYTHONUTF8') ($envAfter.user + ' | ' + $envKept)

  $bakRx = '\.(before-(pack|agent-team|codex-agent-team|profile|soul|retired|uabs|skill-scope)-|bak-(mcp|ponytail_auto|agent-route))'
  $strayBaks = @([IO.Directory]::GetFiles($H, '*', [IO.SearchOption]::AllDirectories) | Where-Object { -not $_.StartsWith($state, [StringComparison]::OrdinalIgnoreCase) -and [IO.Path]::GetFileName($_) -match $bakRx })
  Check 'installer backup copies moved out of the provider homes' ($strayBaks.Count -eq 0) ($strayBaks -join '; ')
  $markers = Test-Marker $H
  Check 'no bundle marker or hook path left in any provider home' ($markers.Count -eq 0) ($markers -join '; ')

  $badUser = @($userFiles | Where-Object { -not (Test-Path -LiteralPath $_) -or (Get-Hash $_) -cne $userHashes[$_] })
  Check 'every user artifact is byte-identical' ($badUser.Count -eq 0) ($badUser -join '; ')

  $manifestPath = Join-Path ([string]$report.backup_dir) 'manifest.json'
  $manifestOk = $false
  $claudeBackupOk = $false
  if ($report.backup_dir -and (Test-Path -LiteralPath $manifestPath)) {
    $manifest = [IO.File]::ReadAllText($manifestPath) | ConvertFrom-Json
    $manifestOk = (@($manifest.items).Count -gt 0) -and -not @($manifest.items | Where-Object { -not (Test-Path -LiteralPath $_.backup) }).Count
    $cb = @($manifest.items | Where-Object { $_.original -eq $claudeMd } | Select-Object -First 1)
    $claudeBackupOk = $cb.Count -and ([IO.File]::ReadAllText($cb[0].backup) -ceq $claudeMdBefore)
  }
  Check 'backups exist under backups\uninstall-<stamp> and the manifest resolves' ($manifestOk -and ([string]$report.backup_dir -match '\\backups\\uninstall-\d{8}-\d{6}'))
  Check 'CLAUDE.md backup is the exact pre-uninstall file' $claudeBackupOk
  $savedOriginals = @(if ($report.backup_dir -and (Test-Path -LiteralPath $manifestPath)) { $manifest.items | ForEach-Object { $_.original } })
  Check 'the Grok and Kimi configs were backed up before the scope was undone' (($savedOriginals -contains $grokToml) -and ($savedOriginals -contains $kimiToml)) ($savedOriginals -join '; ')

  $expectActions = @($claudeMd, $codexMd, $hermesSoul, $profileSoul, (Join-Path $claude 'settings.json'), (Join-Path $grok 'hooks\ultimate-bundle.json'),
    (Join-Path $ag 'hooks.json'), (Join-Path $H '.claude.json'), $codexToml, $kimiToml, (Join-Path $kimi 'mcp.json'), (Join-Path $H '.bashrc'), (Join-Path $H '.profile'),
    (Join-Path $claude 'output-styles\Bundle.md'), (Join-Path $claude 'agents\planner.md'), (Join-Path $claude 'skills\agent-team'), (Join-Path $claude 'skills\melty-mashups'))
  $missingActions = @($expectActions | Where-Object { $p = $_; -not @($report.actions | Where-Object { $_.path -eq $p -and $_.status -eq 'done' }).Count })
  $kinds = @($report.actions | ForEach-Object { $_.kind } | Sort-Object -Unique)
  $kindsOk = (@('edit-file', 'remove-file', 'remove-skill', 'restore-file', 'run-tool', 'user-path', 'user-variable', 'move-backups') | Where-Object { $kinds -notcontains $_ }).Count -eq 0
  Check 'JSON report lists each action as done' (($missingActions.Count -eq 0) -and $kindsOk) (($missingActions -join '; ') + ' | kinds: ' + ($kinds -join ','))
  Check 'state folder kept without -RemoveState' (Test-Path -LiteralPath (Join-Path $state 'managed-skills'))
  Check 'installer step memo retired with the outputs it described' (-not (Test-Path -LiteralPath (Join-Path $state 'step-memo.json')))

  # ============================================================ second apply
  $snap1 = Get-Snapshot
  $again = Invoke-Uninstall @('-Apply', '-ReportPath', (Join-Path $reports 'apply2.json'))
  $againReport = Read-Report (Join-Path $reports 'apply2.json')
  $diff2 = Compare-Snapshot $snap1 (Get-Snapshot)
  Check 'second -Apply is a no-op (exit 0, zero actions, zero bytes)' (($again.Code -eq 0) -and ($againReport.summary.actions -eq 0) -and ($diff2.Count -eq 0)) (($diff2 -join '; ') + ' ' + (($againReport.actions | ForEach-Object { $_.path }) -join '; '))

  # =========================================================== -RemoveState
  # A server built into the state folder goes with it, and so do the entries that start it.
  $godotDef = Get-UabsServerDefinition 'godot'
  $ownProject = Join-Path $T 'godot-own'; $bundleProject = Join-Path $T 'godot-bundle'
  Write-Text (Join-Path $state ('mcp-servers\' + ([string]$godotDef.args[0] -split '\\mcp-servers\\')[1])) '// built'
  Write-Text (Join-Path $bundleProject '.codex\config.toml') "model = `"x`"`n"
  [void](Add-UabsMcpToml -Path (Join-Path $bundleProject '.codex\config.toml') -Section 'mcp_servers' -Servers @($godotDef) -Provider 'Codex')
  Write-Text (Join-Path $ownProject '.codex\config.toml') "[mcp_servers.godot]`ncommand = `"node`"`nargs = ['C:\mine\godot.js']`n"
  $ownText = [IO.File]::ReadAllText((Join-Path $ownProject '.codex\config.toml'))
  $record = @{ enabled_utc = 'x'; servers = @('godot'); providers = @('Codex') }
  Write-Text (Join-Path $state 'mcp-profiles.json') (ConvertTo-Json -Depth 8 @{ schema = 2; profiles = @{ 'engine-godot' = @{ projects = @{ $ownProject = $record; $bundleProject = $record } } } })
  Write-Text (Join-Path $hermes 'profiles\godot\config.yaml') "mcp_servers:`n  godot:`n    command: node`n    args:`n    - $($godotDef.args[0].Replace('%LOCALAPPDATA%', $L))`n"
  $rs = Invoke-Uninstall @('-Apply', '-RemoveState', '-ReportPath', (Join-Path $reports 'remove-state.json'))
  $rsReport = Read-Report (Join-Path $reports 'remove-state.json')
  $remaining = @(Get-ChildItem -LiteralPath $state -Force | ForEach-Object Name | Sort-Object)
  Check '-RemoveState empties the state folder except backups, logs, toolchains and plugin sources' (($rs.Code -eq 0) -and ($rsReport.summary.failed -eq 0) -and (($remaining -join ',') -eq 'backups,plugins-src,toolchains')) ($remaining -join ',')
  $movedLedgers = Join-Path ([string]$rsReport.backup_dir) 'state\managed-skills'
  Check '-RemoveState moved the state into its backup' (Test-Path -LiteralPath $movedLedgers)
  $bundleText = [IO.File]::ReadAllText((Join-Path $bundleProject '.codex\config.toml'))
  Check '-RemoveState takes the entry of a server it moves away' ($bundleText -notmatch 'godot' -and $bundleText -match 'model = "x"') $bundleText
  $toolRow = @($rsReport.actions | Where-Object { $_.path -like '*Set-McpProfile.ps1 -Disable*' })
  Check '-RemoveState saves the config files it changes that way' ($toolRow.Count -eq 1 -and @($toolRow[0].backup | Where-Object { $_ }).Count -ge 2) (($toolRow | ConvertTo-Json -Depth 6 -Compress))
  Check '-RemoveState leaves an entry of the user with that name' ([IO.File]::ReadAllText((Join-Path $ownProject '.codex\config.toml')) -ceq $ownText)
  Check '-RemoveState names a Hermes profile that still starts such a server' (@($rsReport.left_in_place | Where-Object { $_.path -like '*profiles\godot\config.yaml' -and $_.hint -like '*mcp remove godot*' }).Count -eq 1)
  $snap2 = Get-Snapshot
  $rs2 = Invoke-Uninstall @('-Apply', '-RemoveState', '-ReportPath', (Join-Path $reports 'remove-state-2.json'))
  $rs2Report = Read-Report (Join-Path $reports 'remove-state-2.json')
  $diff3 = Compare-Snapshot $snap2 (Get-Snapshot)
  Check 'second -Apply -RemoveState is a no-op' (($rs2.Code -eq 0) -and ($rs2Report.summary.actions -eq 0) -and ($diff3.Count -eq 0)) ($diff3 -join '; ')
  Check 'user artifacts still byte-identical after -RemoveState' (@($userFiles | Where-Object { -not (Test-Path -LiteralPath $_) -or (Get-Hash $_) -cne $userHashes[$_] }).Count -eq 0)

  $failed = @($results | Where-Object { -not $_.Ok }).Count
  if ($failed) { Write-Host ('UNINSTALL GATE: FAIL ({0} of {1} assertions)' -f $failed, $results.Count) -ForegroundColor Red; $exitCode = 1 }
  else { Write-Host ('UNINSTALL GATE: PASS ({0} assertions)' -f $results.Count) -ForegroundColor Green; $exitCode = 0 }
} catch {
  Write-Host ('FAIL  test harness: ' + $_.Exception.Message + ' at line ' + $_.InvocationInfo.ScriptLineNumber) -ForegroundColor Red
  Write-Host 'UNINSTALL GATE: FAIL' -ForegroundColor Red
  $exitCode = 1
} finally {
  foreach ($n in $envNames) { [Environment]::SetEnvironmentVariable($n, $savedEnv[$n], 'Process') }
  if ($savedLocation) { Set-Location -LiteralPath $savedLocation.Path; [Environment]::CurrentDirectory = $savedCurrentDir }
  if (Test-Path -LiteralPath $junction) { try { [IO.Directory]::Delete($junction, $false) } catch { } }
  $tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
  if ($T -isnot [string] -or -not $T.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) -or $T -notmatch 'uabs-uninstall-test-') { Write-Host ('not removing unexpected path: ' + $T) }
  elseif ($env:UABS_KEEP_TEST_DIR -ne '1') { Remove-Item -LiteralPath $T -Recurse -Force -ErrorAction SilentlyContinue }
  else { Write-Host ('kept: ' + $T) }
}
exit $exitCode
