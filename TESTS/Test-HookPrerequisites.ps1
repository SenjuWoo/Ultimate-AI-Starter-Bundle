# Exercise shell discovery and the actual Windows-to-Git-shell boundary.
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
function Assert($Condition, $Message) { if (-not $Condition) { throw $Message } }
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-hook-shell-' + [guid]::NewGuid().ToString('N'))
$savedPath = $env:PATH
$savedState = $env:LOCALAPPDATA
$testKey = 'Software\uabs-path-test-' + [guid]::NewGuid().ToString('N')
$savedProbe = $env:UABS_PATH_PROBE
$savedNoReg = $env:UABS_TEST_NO_REG_PATH
try {
  $gitRoot = Join-Path $fixture ('Git space [x] ' + [char]0xE9)
  $git = Join-Path $gitRoot 'cmd\git.exe'
  $shell = Join-Path $gitRoot 'bin'
  New-Item -ItemType Directory -Path (Split-Path -Parent $git),$shell -Force | Out-Null
  [IO.File]::WriteAllText($git, '')
  Assert (-not (Get-UabsGitShellDirectory -GitExecutable $git)) 'An incomplete Git install was accepted.'
  [IO.File]::WriteAllText((Join-Path $shell 'bash.exe'), '')
  Assert (-not (Get-UabsGitShellDirectory -GitExecutable $git)) 'bash alone does not satisfy sh hooks.'
  [IO.File]::WriteAllText((Join-Path $shell 'sh.exe'), '')
  Assert ((Get-UabsGitShellDirectory -GitExecutable $git) -ceq $shell) 'Nondefault Unicode Git path was not resolved.'
  # Git Bash and "Unix tools on PATH" installs resolve git from mingw64\bin.
  $mingwGit = Join-Path $gitRoot 'mingw64\bin\git.exe'
  New-Item -ItemType Directory -Path (Split-Path -Parent $mingwGit) -Force | Out-Null
  [IO.File]::WriteAllText($mingwGit, '')
  Assert ((Get-UabsGitShellDirectory -GitExecutable $mingwGit) -ceq $shell) 'git.exe under mingw64\bin did not resolve the Git shells.'
  Assert (-not (Get-UabsGitShellDirectory -GitExecutable (Join-Path $fixture 'missing\git.exe'))) 'A missing Git executable was accepted.'
  $second = Join-Path $fixture 'other Git\cmd'
  New-Item -ItemType Directory -Path $second -Force | Out-Null
  [IO.File]::WriteAllText((Join-Path $second 'git.exe'), '')
  $env:PATH = (Split-Path -Parent $git) + ';' + $second + ';' + $savedPath
  Assert ((Get-UabsGitShellDirectory) -ceq $shell) 'Multiple Git commands were concatenated instead of resolving one shell directory.'

  # The real user PATH is never written in tests. CheckOnly must neither change PATH nor create
  # a backup, even when the prerequisite is absent from the current process.
  $env:PATH = $env:SystemRoot + '\System32'
  $before = $env:PATH
  $issues = @(Repair-UabsHookShellPath -GitExecutable $git -CheckOnly)
  Assert ($issues.Count -eq 1 -and $env:PATH -ceq $before) 'Read-only shell check changed PATH or missed the gap.'
  $env:PATH = $shell + ';' + $env:PATH
  Assert (@(Repair-UabsHookShellPath -GitExecutable $git -CheckOnly).Count -eq 0) 'Available Git shells were reported missing.'
  # WSL puts bash.exe in System32, and that directory is searched before
  # any user PATH entry. Dispatchers skip it. Git bash later on PATH counts;
  # the launcher alone does not.
  $wsl = Join-Path $fixture 'wsl\System32'
  New-Item -ItemType Directory -Force -Path $wsl | Out-Null
  [IO.File]::WriteAllText((Join-Path $wsl 'bash.exe'), '')
  $env:PATH = $shell + ';' + $wsl + ';' + $env:SystemRoot + '\System32'
  Assert (@(Repair-UabsHookShellPath -GitExecutable $git -CheckOnly).Count -eq 0) 'A later WSL bash.exe hid the Git shell that runs first.'
  $env:PATH = $wsl + ';' + $env:SystemRoot + '\System32'
  Assert (@(Repair-UabsHookShellPath -GitExecutable (Join-Path $fixture 'missing\git.exe') -CheckOnly).Count -eq 1) 'A WSL bash.exe with no Git shell was accepted.'
  $env:PATH = $wsl + ';' + $shell + ';' + $env:SystemRoot + '\System32'
  Assert (@(Repair-UabsHookShellPath -GitExecutable $git -CheckOnly).Count -eq 0) 'A WSL bash.exe ahead of Git hid the Git shell hooks actually run.'
  $env:PATH = $savedPath

  # The stored user PATH keeps its %VARIABLES% and its registry type when a folder
  # is added. A key of the test's own stands in for the user environment, and it
  # is volatile: Windows drops it at sign-out even if this run is cut short.
  # A writer that goes past the test key would change the real PATH: look first.
  $buildText = [IO.File]::ReadAllText((Join-Path $PackRoot 'TOOLS\Install-BuildTools.ps1'))
  foreach ($writer in @([string](Get-Command Ensure-UabsUserPathDirs).Definition, [string](Get-Command Repair-UabsHookShellPath).Definition, $buildText)) {
    Assert ($writer -match 'Set-UabsUserPathText' -and $writer -notmatch "SetEnvironmentVariable\(\s*'Path'") 'A user PATH writer stores the expanded text.'
  }
  $options = [Microsoft.Win32.RegistryOptions]::Volatile
  $check = [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree
  $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($testKey, $check, $options)
  try {
    $script:UabsUserEnvironmentKey = $testKey
    $env:LOCALAPPDATA = Join-Path $fixture 'state'
    $env:UABS_PATH_PROBE = Join-Path $fixture 'kept as a name'
    $env:UABS_TEST_NO_REG_PATH = $null
    $toolDir = Join-Path $fixture 'tool bin'
    New-Item -ItemType Directory -Path $toolDir,$env:UABS_PATH_PROBE,$env:LOCALAPPDATA -Force | Out-Null
    $stored = '%UABS_PATH_PROBE%;C:\plain'
    $raw = [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames
    $names = [Microsoft.Win32.RegistryValueKind]::ExpandString
    $key.SetValue('Path', $stored, $names)
    Ensure-UabsUserPathDirs -Dirs @($env:UABS_PATH_PROBE)
    Assert ($key.GetValue('Path', $null, $raw) -ceq $stored) 'A folder already on the user PATH through a variable was added again.'
    Ensure-UabsUserPathDirs -Dirs @($toolDir)
    Assert ($key.GetValue('Path', $null, $raw) -ceq ($stored + ';' + $toolDir)) ('Adding a tool folder replaced the variables in the user PATH: ' + $key.GetValue('Path', $null, $raw))
    Assert ($key.GetValueKind('Path') -eq $names) 'Adding a tool folder changed the registry type of the user PATH.'
    $records = @(Get-ChildItem -LiteralPath (Join-Path (Get-UabsStateRoot) 'backups') -Filter 'user-path-*.json')
    Assert ($records.Count -eq 1 -and ([IO.File]::ReadAllText($records[0].FullName) | ConvertFrom-Json).user_path -ceq $stored) 'The PATH backup does not hold the stored text.'

    $key.SetValue('Path', $stored, $names)
    $env:PATH = $env:SystemRoot + '\System32'
    Repair-UabsHookShellPath -GitExecutable $git
    Assert ($key.GetValue('Path', $null, $raw) -ceq ($stored + ';' + $shell) -and $key.GetValueKind('Path') -eq $names) 'The hook shell repair replaced the variables or the type of the user PATH.'

    $build = [Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'TOOLS\Install-BuildTools.ps1'), [ref]$null, [ref]$null)
    $addBuildPath = $build.Find({ param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Add-BuildPath' }, $true)
    . ([scriptblock]::Create($addBuildPath.Extent.Text))
    $CheckOnly = $false; $stateRoot = $env:LOCALAPPDATA
    $key.SetValue('Path', $stored, $names)
    Add-BuildPath $env:UABS_PATH_PROBE
    Assert ($key.GetValue('Path', $null, $raw) -ceq $stored) 'The compiler suite added a folder that is already on the user PATH through a variable.'
    Add-BuildPath $toolDir
    Assert ($key.GetValue('Path', $null, $raw) -ceq ($stored + ';' + $toolDir) -and $key.GetValueKind('Path') -eq $names) 'The compiler suite replaced the variables or the type of the user PATH.'

    # Without a stored PATH the first folder creates one.
    $key.DeleteValue('Path')
    Ensure-UabsUserPathDirs -Dirs @($toolDir)
    Assert ($key.GetValue('Path', $null, $raw) -ceq $toolDir) 'A user without a PATH value did not get the folder.'
  } finally {
    $script:UabsUserEnvironmentKey = 'Environment'
    $env:LOCALAPPDATA = $savedState; $env:UABS_PATH_PROBE = $savedProbe; $env:UABS_TEST_NO_REG_PATH = $savedNoReg; $env:PATH = $savedPath
    $key.Close()
    [Microsoft.Win32.Registry]::CurrentUser.DeleteSubKeyTree($testKey, $false)
  }

  # Hooks must not be wired to an AI app's private Python (inherited first on
  # PATH when the installer runs inside Codex); it moves on every app update.
  Assert (Test-UabsPrivateRuntimePath 'C:\Users\u\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe') 'Codex private runtime not recognized.'
  # A Hermes session puts its own agent venv first on PATH; that 3.11 runtime
  # must not become the pack's Python (measured 2026-10-16: missing
  # os.path.isjunction and missing mcp broke the pack's own gates).
  Assert (Test-UabsPrivateRuntimePath 'C:\Users\u\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe') 'The Hermes agent venv is not treated as a private runtime.'
  Assert (-not (Test-UabsPrivateRuntimePath 'C:\Users\u\AppData\Local\Programs\Python\Python312\python.exe')) 'A user Python was treated as private.'
  $realPy = Get-UabsPythonExecutable
  if ($realPy) {
    $savedLocal = $env:LOCALAPPDATA; $savedForge = $env:SKYRIM_FORGE_PYTHON; $savedShared = $env:UABS_PYTHON
    $env:UABS_PYTHON = $null
    try {
      $private = Join-Path $fixture '.cache\codex-runtimes\rt'
      New-Item -ItemType Directory -Path (Split-Path -Parent $private) -Force | Out-Null
      New-Item -ItemType Junction -Path $private -Target (Split-Path -Parent $realPy) | Out-Null
      $env:LOCALAPPDATA = Join-Path $fixture 'empty local'
      $env:SKYRIM_FORGE_PYTHON = Join-Path $private (Split-Path -Leaf $realPy)
      $env:PATH = $env:SystemRoot + '\System32'
      Assert (Test-UabsPrivateRuntimePath (Get-UabsPythonExecutable)) 'The only Python available (private) was not used as a fallback.'
      $env:PATH = (Split-Path -Parent $realPy) + ';' + $env:PATH
      $chosen = Get-UabsPythonExecutable
      Assert ($chosen -and -not (Test-UabsPrivateRuntimePath $chosen)) ('A private app runtime beat a user Python: ' + $chosen)
    } finally {
      $env:LOCALAPPDATA = $savedLocal; $env:SKYRIM_FORGE_PYTHON = $savedForge; $env:UABS_PYTHON = $savedShared; $env:PATH = $savedPath
      if (Test-Path -LiteralPath $private) { [IO.Directory]::Delete($private) }
    }
  }

  # Characterize the original bug with a real Git shell, when installed.
  $actual = Get-UabsGitShellDirectory
  if ($actual) {
    $env:PATH = $actual + ';' + $savedPath
    $output = & powershell.exe -NoProfile -Command "sh -c 'printf shell-ok'" 2>&1 | Out-String
    Assert ($LASTEXITCODE -eq 0 -and $output.Trim() -ceq 'shell-ok') 'PowerShell cannot launch the prerequisite shell.'
    Write-Host 'HOOK SHELL RUNTIME: PASS'
  } else { Write-Host 'HOOK SHELL RUNTIME: SKIP (Git for Windows not installed)' }
  Write-Host 'HOOK PREREQUISITES GATE: PASS'
} finally {
  $env:PATH = $savedPath
  if (Test-UabsPathWithin -Path $fixture -Root ([IO.Path]::GetTempPath())) {
    Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
  }
}
