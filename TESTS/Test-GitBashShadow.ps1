# Exercise the doctor's shadowed-tool check against disposable folders, never live tools.
# The shipped functions are realized from TOOLS\Test-Installed-State.ps1 below, not copied.
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$ast = [Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'TOOLS\Test-Installed-State.ps1'), [ref]$null, [ref]$null)
foreach ($name in @('Get-UabsGitBashLeadingDirs', 'Find-UabsShadowedTools')) {
  $function = $ast.Find({ param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true)
  if (-not $function) { throw "the doctor no longer defines $name" }
  . ([scriptblock]::Create($function.Extent.Text))
}
function Assert($Condition, $Message) { if (-not $Condition) { throw $Message } }
function Put-Bytes([string]$Path, [int]$Length) {
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
  [IO.File]::WriteAllBytes($Path, [byte[]]::new($Length))
}

$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-gitbash-shadow-' + [guid]::NewGuid().ToString('N'))
$tool = 'uabsshadowfixture' + [guid]::NewGuid().ToString('N').Substring(0, 8)
try {
  $homeDir = Join-Path $fixture 'home'
  $gitRoot = Join-Path $fixture 'Git'
  Put-Bytes (Join-Path $gitRoot 'usr\bin\bash.exe') 10
  New-Item -ItemType Directory -Force -Path (Join-Path $gitRoot 'mingw64\bin'), (Join-Path $homeDir 'bin') | Out-Null

  # Git Bash's search order: $HOME/bin (profile.d/env.sh), then Git's own folders; only existing ones.
  $dirs = @(Get-UabsGitBashLeadingDirs -HomeDir $homeDir -GitRoot $gitRoot)
  Assert ($dirs.Count -eq 3) "expected home\bin, mingw64\bin and usr\bin, got: $($dirs -join '; ')"
  Assert ($dirs[0] -eq (Join-Path $homeDir 'bin')) "home\bin must come first, got $($dirs[0])"
  Assert ($dirs[1] -eq (Join-Path $gitRoot 'mingw64\bin')) "Git's mingw64\bin must come second, got $($dirs[1])"
  Assert ($dirs[2] -eq (Join-Path $gitRoot 'usr\bin')) "usr\bin must come last, got $($dirs[2])"
  $live = @(Get-UabsGitBashLeadingDirs)   # this machine: must not throw
  Assert ($live -is [array]) 'the live lookup did not return a list'

  $installed = Join-Path $fixture "local\$tool.exe"
  Put-Bytes $installed 2000
  $state = Join-Path $fixture 'install-state.json'
  [IO.File]::WriteAllText($state, ('{"components":{"' + $tool + '":{"exe":' + (ConvertTo-Json $installed) + '}}}'))

  # 1. No other copy: nothing reported.
  $r = @(Find-UabsShadowedTools -StateFile $state -GitBashDirs $dirs)
  Assert ($r.Count -eq 0) "reported a shadow with no second copy: $($r | ConvertTo-Json -Compress)"

  # 2. A different copy in Git's mingw64\bin: reported for Git Bash.
  $mingw = Join-Path $gitRoot "mingw64\bin\$tool.exe"
  Put-Bytes $mingw 1500
  $r = @(Find-UabsShadowedTools -StateFile $state -GitBashDirs $dirs)
  Assert ($r.Count -eq 1 -and $r[0].shell -eq 'Git Bash' -and $r[0].wins -eq $mingw) "mingw64 copy not reported: $($r | ConvertTo-Json -Compress)"
  Assert ($r[0].installed -eq [IO.Path]::GetFullPath($installed) -and $r[0].component -eq $tool) 'the finding lost the installed path or component'

  # 3. A copy in home\bin as well: home\bin wins, and only the winner is named.
  $homeCopy = Join-Path $homeDir "bin\$tool.exe"
  Put-Bytes $homeCopy 1000
  $r = @(Find-UabsShadowedTools -StateFile $state -GitBashDirs $dirs)
  Assert ($r.Count -eq 1 -and $r[0].wins -eq $homeCopy) "home\bin copy did not win: $($r | ConvertTo-Json -Compress)"

  # 4. Same length as the installed copy: a launcher twin, not a finding.
  Put-Bytes $homeCopy 2000
  $r = @(Find-UabsShadowedTools -StateFile $state -GitBashDirs $dirs)
  Assert ($r.Count -eq 0) "an equal-length copy was reported: $($r | ConvertTo-Json -Compress)"

  # 5. The installed copy itself sits in a leading folder: not a finding.
  [IO.File]::WriteAllText($state, ('{"components":{"' + $tool + '":{"exe":' + (ConvertTo-Json $homeCopy) + '}}}'))
  Put-Bytes $homeCopy 1234
  $r = @(Find-UabsShadowedTools -StateFile $state -GitBashDirs $dirs)
  Assert ($r.Count -eq 0) "the installed copy was reported as its own shadow: $($r | ConvertTo-Json -Compress)"

  # 6. Missing state file: an empty list, not an error.
  $r = @(Find-UabsShadowedTools -StateFile (Join-Path $fixture 'none.json') -GitBashDirs $dirs)
  Assert ($r.Count -eq 0) 'a missing install-state.json produced findings'

  'GIT BASH SHADOW GATE: PASS'
} finally {
  Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
}
