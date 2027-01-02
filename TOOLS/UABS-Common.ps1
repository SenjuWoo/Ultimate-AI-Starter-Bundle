# UABS-Common.ps1 - shared helpers for Ultimate AI Starter Bundle AIO installer
$script:UabsPackRoot = $null
$script:UabsHeaders = @{ 'User-Agent' = 'Ultimate-AI-Starter-Bundle-AIO' }
$script:UabsGhCliToken = $null

function Test-UabsAppDataVirtualized {
  # A shell started by a packaged desktop app (Claude, Codex) can report no package identity
  # and still have NEW top-level AppData entries redirected into
  # %LOCALAPPDATA%\Packages\<pkg>\LocalCache. A probe write is the only reliable test.
  if ($null -ne $script:UabsAppDataVirtualized) { return $script:UabsAppDataVirtualized }
  $script:UabsAppDataVirtualized = $false; $script:UabsAppDataRedirect = $null
  $pkgRoot = if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'Packages' } else { $null }
  if (-not $pkgRoot -or -not (Test-Path -LiteralPath $pkgRoot -PathType Container)) { return $false }
  $name = 'uabs-msix-probe-' + [guid]::NewGuid().ToString('N')
  $probe = Join-Path $env:LOCALAPPDATA $name
  try { [void][IO.Directory]::CreateDirectory($probe) } catch { return $false }
  try {
    foreach ($pkg in @(Get-ChildItem -LiteralPath $pkgRoot -Directory -ErrorAction SilentlyContinue)) {
      $hit = Join-Path $pkg.FullName ('LocalCache\Local\' + $name)
      if ([IO.Directory]::Exists($hit)) {
        $script:UabsAppDataVirtualized = $true
        $script:UabsAppDataRedirect = Join-Path $pkg.FullName 'LocalCache'
        try { [IO.Directory]::Delete($hit) } catch { }
      }
    }
  } finally { try { [IO.Directory]::Delete($probe) } catch { } }
  return $script:UabsAppDataVirtualized
}

function Initialize-UabsRealAppDataDir {
  # Make a top-level %LOCALAPPDATA% / %APPDATA% folder exist in REAL AppData before anything
  # writes under it. Writes inside an existing real top-level folder stay real; only creating
  # the top level is redirected, so a WMI-started process (outside the package container)
  # creates it. A redirected copy that already shadows it is reported, never written through.
  param([Parameter(Mandatory)][string]$Path)
  if (-not (Test-UabsAppDataVirtualized)) { return 'plain' }
  $side = $null; $top = $null
  foreach ($pair in @(@('Roaming', $env:APPDATA), @('Local', $env:LOCALAPPDATA))) {
    if (-not $pair[1]) { continue }
    $base = [IO.Path]::GetFullPath($pair[1]).TrimEnd('\') + '\'
    $full = [IO.Path]::GetFullPath($Path)
    if ($full.StartsWith($base, [StringComparison]::OrdinalIgnoreCase)) {
      $side = $pair[0]; $top = $full.Substring($base.Length).Split('\')[0]; $topDir = Join-Path $pair[1] $top; break
    }
  }
  if (-not $side -or -not $top -or $top -eq 'Packages') { return 'plain' }
  $shadow = Join-Path $script:UabsAppDataRedirect ($side + '\' + $top)
  if (Test-Path -LiteralPath $shadow) {
    Write-Warning ('AppData writes from this app land in its MSIX redirect: ' + $shadow + ' shadows ' + $topDir + '. Run this from a Start-menu terminal, or fold the copy back with TOOLS\msix_redirect.py.')
    return 'shadowed'
  }
  if (-not (Test-Path -LiteralPath $topDir)) {
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = ('cmd.exe /c mkdir "' + $topDir + '"') } -ErrorAction SilentlyContinue
    for ($i = 0; $i -lt 50 -and -not (Test-Path -LiteralPath $topDir); $i++) { Start-Sleep -Milliseconds 100 }
    if (-not $r -or (Test-Path -LiteralPath $shadow) -or -not (Test-Path -LiteralPath $topDir)) {
      Write-Warning ('Could not create ' + $topDir + ' outside the MSIX redirect; run this from a Start-menu terminal.')
      return 'shadowed'
    }
  }
  return 'real'
}

function Get-UabsStateRoot {
  $base = $env:LOCALAPPDATA
  if (-not $base) { $base = $env:TEMP }
  if (-not $base) { throw 'LOCALAPPDATA and TEMP are both unavailable.' }
  $root = Join-Path $base 'Ultimate-AI-Starter-Bundle'
  # Everything the bundle keeps in AppData lives under this one folder; guarding its creation
  # keeps installs from Claude/Codex desktop sessions visible to every other app.
  if ($null -eq $script:UabsStateRootChecked) { $script:UabsStateRootChecked = Initialize-UabsRealAppDataDir -Path $root }
  return $root
}

function Refresh-ProcessPath {
  $env:Path = (@(Get-UabsProviderPathDirectories)) -join ';'
}

function Sync-UabsProcessPathFromRegistry {
  if ($env:UABS_TEST_NO_REG_PATH -eq '1') { return }
  $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
  $merged = New-Object System.Collections.Generic.List[string]
  $rawSources = @([string]$env:Path)
  foreach ($scope in @('Machine', 'User')) {
    try {
      $val = [Environment]::GetEnvironmentVariable('Path', $scope)
      if ($val) { $rawSources += $val }
    } catch { }
  }
  foreach ($src in $rawSources) {
    foreach ($part in ($src -split ';')) {
      $trimmed = $part.Trim()
      if (-not $trimmed) { continue }
      $expanded = [Environment]::ExpandEnvironmentVariables($trimmed)
      $key = $expanded.TrimEnd('\')
      if (-not $key) { $key = $expanded }
      if ($seen.Add($key)) { [void]$merged.Add($expanded) }
    }
  }
  if ($merged.Count) { $env:Path = ($merged -join ';') }
}

# The user's stored PATH, read and written as it is stored. [Environment] returns it
# with every %VARIABLE% already replaced and writes it back as plain text, which
# would fix a %USERPROFILE% entry to one folder for good (UNINSTALL.ps1 and
# TOOLS\app_paths.py keep the stored form too). The key sits under HKEY_CURRENT_USER;
# a test points it at a key of its own.
$script:UabsUserEnvironmentKey = 'Environment'

function Get-UabsUserPathText {
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($script:UabsUserEnvironmentKey, $false)
  if (-not $key) { return $null }
  try { return $key.GetValue('Path', $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames) }
  finally { $key.Close() }
}

function Set-UabsUserPathText {
  param($Text)
  $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($script:UabsUserEnvironmentKey)
  try {
    if ($null -eq $Text) { $key.DeleteValue('Path', $false) }
    else {
      $kind = [Microsoft.Win32.RegistryValueKind]::String
      if ($null -ne $key.GetValue('Path')) { $kind = $key.GetValueKind('Path') }
      $key.SetValue('Path', [string]$Text, $kind)
    }
  } finally { $key.Close() }
  # A registry write alone tells nobody. .NET broadcasts the change after any user
  # variable is set, and clearing one that does not exist changes nothing.
  if ($script:UabsUserEnvironmentKey -eq 'Environment') { [Environment]::SetEnvironmentVariable('UABS_PATH_CHANGED', $null, 'User') }
}

function Ensure-UabsUserPathDirs {
  param([string[]]$Dirs)
  if ($env:UABS_TEST_NO_REG_PATH -eq '1') { return }
  $userPath = Get-UabsUserPathText
  $entries = @($userPath -split ';' | Where-Object { $_ })
  $existing = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
  foreach ($e in $entries) {
    $exp = ([Environment]::ExpandEnvironmentVariables($e.Trim())).TrimEnd('\')
    if ($exp) { [void]$existing.Add($exp) }
  }
  $toAdd = @()
  foreach ($d in @($Dirs)) {
    if (-not $d) { continue }
    $exp = ([Environment]::ExpandEnvironmentVariables($d.Trim())).TrimEnd('\')
    if ($exp -and (Test-Path -LiteralPath $exp -PathType Container) -and -not $existing.Contains($exp)) {
      $toAdd += $exp
      [void]$existing.Add($exp)
    }
  }
  if ($toAdd.Count) {
    $backupRoot = Join-Path (Get-UabsStateRoot) 'backups'
    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
    $backup = Join-Path $backupRoot ('user-path-' + [guid]::NewGuid().ToString('N') + '.json')
    $snapshot = [ordered]@{ schema = 1; user_path = $userPath; added_directories = $toAdd }
    [IO.File]::WriteAllText($backup, ($snapshot | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))
    $roundTrip = [IO.File]::ReadAllText($backup) | ConvertFrom-Json
    if ($roundTrip.user_path -cne $userPath) { throw 'User PATH backup verification failed; PATH was not changed.' }
    $updated = (@($entries) + @($toAdd) | Where-Object { $_ }) -join ';'
    Set-UabsUserPathText $updated
    if ((Get-UabsUserPathText) -cne $updated) {
      Set-UabsUserPathText $userPath
      throw 'User PATH write verification failed; original restored.'
    }
    Write-UabsOk ('Added missing tool directory to User PATH: ' + ($toAdd -join ', '))
  }
  Sync-UabsProcessPathFromRegistry
}

function Get-UabsGitShellDirectory {
  param([string]$GitExecutable)
  # Git's cmd directory is normally on PATH, but its POSIX shells are not.
  # Resolve from the installed executable, never a developer's drive/root.
  $executables = if ($GitExecutable) { @($GitExecutable) } else {
    @(Get-Command git.exe -CommandType Application -All -ErrorAction SilentlyContinue | ForEach-Object Source)
  }
  # git.exe lives in <Git>\cmd, <Git>\bin or <Git>\mingw64\bin; the shells
  # live in <Git>\bin. Walk up to the install root rather than one level.
  foreach ($exe in $executables) {
    if (-not $exe -or -not (Test-Path -LiteralPath $exe -PathType Leaf)) { continue }
    $dir = Split-Path -Parent $exe
    for ($i = 0; $i -lt 3 -and $dir; $i++) {
      foreach ($candidate in @($dir, (Join-Path $dir 'bin'))) {
        if ((Test-Path -LiteralPath (Join-Path $candidate 'bash.exe') -PathType Leaf) -and
            (Test-Path -LiteralPath (Join-Path $candidate 'sh.exe') -PathType Leaf)) { return $candidate }
      }
      $dir = Split-Path -Parent $dir
    }
  }
  return $null
}

function Repair-UabsHookShellPath {
  param([switch]$CheckOnly, [string]$GitExecutable)
  $directory = Get-UabsGitShellDirectory -GitExecutable $GitExecutable
  # Windows searches the machine PATH before the user PATH, so the WSL
  # launcher at System32\bash.exe (and the WindowsApps alias) is always the
  # first bash when it exists. Hook dispatchers skip those launchers and run
  # Git bash by its own path. A later Git bash or sh is the prerequisite.
  # A launcher with no Git shell behind it is still missing: appending Git's
  # bin to the user PATH cannot put it ahead of System32.
  $missing = @()
  foreach ($name in @('sh.exe','bash.exe')) {
    $usable = @(Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue | Where-Object {
      $_.Source -and $_.Source -notmatch '(?i)\\(System32|Sysnative|WindowsApps)\\'
    })
    if (-not $usable) { $missing += $name }
  }
  if ($CheckOnly) {
    if ($missing.Count) { 'Plugin shell prerequisite missing: ' + ($missing -join ', ') + '. Run TOOLS\Install-Completeness-Gate.ps1 and restart the AI apps.' }
    return
  }
  if (-not $directory) {
    if ($missing.Count) { Write-UabsWarn 'Git POSIX shells not found. Install Git for Windows, then re-run the installer; plugin hooks need sh/bash.' }
    return
  }
  $userPath = Get-UabsUserPathText
  $entries = @($userPath -split ';' | Where-Object { $_ })
  $present = @($entries | Where-Object { [Environment]::ExpandEnvironmentVariables($_).TrimEnd('\') -ieq $directory.TrimEnd('\') }).Count -gt 0
  if (-not $present -and $missing.Count) {
    $backupRoot = Join-Path (Get-UabsStateRoot) 'backups'
    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
    $backup = Join-Path $backupRoot ('hook-shell-path-' + [guid]::NewGuid().ToString('N') + '.json')
    $snapshot = [ordered]@{ schema=1; user_path=$userPath; added_directory=$directory }
    [IO.File]::WriteAllText($backup, ($snapshot | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))
    $roundTrip = [IO.File]::ReadAllText($backup) | ConvertFrom-Json
    if ($roundTrip.user_path -cne $userPath) { throw 'PATH backup verification failed; PATH was not changed.' }
    $updated = (@($userPath, $directory) | Where-Object { $_ }) -join ';'
    Set-UabsUserPathText $updated
    if ((Get-UabsUserPathText) -cne $updated) {
      Set-UabsUserPathText $userPath
      throw 'PATH repair verification failed; original restored.'
    }
    Write-UabsOk ('Git hook shells added to user PATH; original saved at ' + $backup)
    Write-UabsWarn 'Restart AI apps launched before this repair; their inherited PATH is unchanged.'
  }
  # Place the discovered shells before any WSL aliases in this process.
  if ($missing.Count) { $env:PATH = $directory + ';' + $env:PATH }
}

function Get-UabsCodexCli {
  <# Prefer an independently updatable Codex CLI over Hermes' private copy.
     The desktop AppX resource appears on PATH but Windows does not permit
     launching it out-of-process, so it is not a CLI candidate. #>
  $commands = @(
    @(Get-Command codex -All -ErrorAction SilentlyContinue)
    @(Get-Command codex.exe -All -ErrorAction SilentlyContinue)
    @(Get-Command codex.cmd -All -ErrorAction SilentlyContinue)
  )
  $native = Resolve-UabsProviderExe -Provider 'Codex'
  if ($native) { $commands += [pscustomobject]@{ Source = $native } }
  $seen = @{}
  $preferred = @()
  $fallback = @()
  $hermesNode = Join-Path $env:LOCALAPPDATA 'hermes\node'
  foreach ($command in $commands) {
    $source = [string]$command.Source
    if (-not $source) { $source = [string]$command.Path }
    if (-not $source -or $seen.ContainsKey($source.ToLowerInvariant())) { continue }
    if ($source -match '(?i)\\WindowsApps\\OpenAI\.Codex_') { continue }
    $seen[$source.ToLowerInvariant()] = $true
    $candidate = [pscustomobject]@{ Source = $source }
    if (Test-UabsPathWithin -Path $source -Root $hermesNode) { $fallback += $candidate }
    else { $preferred += $candidate }
  }
  foreach ($candidate in @($preferred + $fallback)) {
    $version = Get-UabsNativeOutput -Exe $candidate.Source -CmdArgs @('--version')
    if ($version -match '(?m)^codex-cli\s+\d') { return $candidate }
  }
  return $null
}

function Get-UabsLegacyStateRoot {
  <# Retired installer folder. The name stays in this helper so active
     installers can migrate owned state and recognize old hook commands
     without hardcoding the pre-rename path themselves. #>
  $base = $env:LOCALAPPDATA
  if (-not $base) { return $null }
  return (Join-Path $base 'Skyrim-AI-V5')
}

function Get-UabsLegacyHookRoots {
  <# Old hooks directory. Returned even when the folder is gone: a settings
     command written before the rename can still point there and must be
     recognized so the upgrade can replace it. #>
  $old = Get-UabsLegacyStateRoot
  if (-not $old) { return @() }
  return @(Join-Path $old 'hooks')
}

function Invoke-UabsLegacyStateMigration {
  <# Move only paths owned by older bundle installers. Conflicts and unknown
     files stay where they are; this is deliberately not a directory mirror. #>
  $old = Get-UabsLegacyStateRoot
  if (-not $old -or -not (Test-Path -LiteralPath $old -PathType Container)) { return }
  $new = Get-UabsStateRoot
  New-Item -ItemType Directory -Force -Path $new | Out-Null
  # Old provider sessions may still hold these generated helpers open. Stop
  # only the two bundle-owned command lines before moving their directory.
  try {
    $legacyHelpers = @('\tools\cbm-dashboard-plus.py','\tools\headroom-mcp-launch.py')
    foreach ($proc in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
      if (-not $proc.CommandLine) { continue }
      $commandLine = $proc.CommandLine.Replace('/', '\')
      if (@($legacyHelpers | Where-Object { $commandLine.IndexOf(($old + $_), [StringComparison]::OrdinalIgnoreCase) -ge 0 }).Count) {
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
        Write-UabsOk ('stopped legacy helper process: ' + $proc.ProcessId)
      }
    }
  } catch { Write-UabsWarn ('could not stop a legacy helper process: ' + $_.Exception.Message) }
  # codex-marketplace stays until `codex plugin remove` detaches its official
  # registry entry; moving it first would turn a healthy legacy entry dead.
  $owned = @(
    'backups','cache','github-mcp-server','hermes-plugin-src','hooks','plugins-src',
    'spookys-automod-toolkit','tools','install-state.json','installed-state-doctor.json',
    'mcp-profiles.json','provider-bootstrap.json','toolbelt.json','TOOLBELT.md'
  )
  foreach ($name in $owned) {
    $src = Join-Path $old $name
    $dst = Join-Path $new $name
    if ((Test-Path -LiteralPath $src) -and -not (Test-Path -LiteralPath $dst)) {
      Move-Item -LiteralPath $src -Destination $dst
      Write-UabsOk ('migrated legacy state: ' + $name)
    }
  }
  # These are generated reports or versioned bundle binaries. Once V8 has a
  # replacement, retaining the older copy cannot preserve user data; it only
  # leaves two apparent authorities on disk.
  foreach ($name in @('github-mcp-server','installed-state-doctor.json','provider-bootstrap.json','TOOLBELT.md')) {
    $src = Join-Path $old $name
    $dst = Join-Path $new $name
    if ((Test-Path -LiteralPath $src) -and (Test-Path -LiteralPath $dst)) {
      Remove-Item -LiteralPath $src -Recurse -Force
      Write-UabsOk ('removed replaced legacy state: ' + $name)
    }
  }
  foreach ($envName in @('HEADROOM_CMD','SPOOKY_AUTOMOD_ROOT')) {
    $value = [Environment]::GetEnvironmentVariable($envName, 'User')
    if ($value -and $value.StartsWith($old, [StringComparison]::OrdinalIgnoreCase)) {
      Set-UabsUserEnv $envName ($new + $value.Substring($old.Length))
    }
  }
  if (-not @(Get-ChildItem -LiteralPath $old -Force -ErrorAction SilentlyContinue).Count) {
    Remove-Item -LiteralPath $old -Force
  } else {
    Write-UabsWarn ('legacy state has unowned/conflicting files; preserved: ' + $old)
  }
}

function Get-UabsPackRoot {
  if ($script:UabsPackRoot -and (Test-Path -LiteralPath $script:UabsPackRoot)) { return $script:UabsPackRoot }
  $here = $PSScriptRoot
  if (Test-Path (Join-Path $here 'BUNDLED-TOOLS\CATALOG.json')) { $script:UabsPackRoot = $here; return $here }
  $parent = Split-Path $here -Parent
  if (Test-Path (Join-Path $parent 'BUNDLED-TOOLS\CATALOG.json')) { $script:UabsPackRoot = $parent; return $parent }
  throw 'Cannot locate pack root (BUNDLED-TOOLS\CATALOG.json). Run from the Uabs pack folder.'
}

function Get-UabsCatalog {
  $root = Get-UabsPackRoot
  $path = Join-Path $root 'BUNDLED-TOOLS\CATALOG.json'
  return ([IO.File]::ReadAllText($path) | ConvertFrom-Json)
}

function Expand-UabsEnvPath([string]$p) {
  if ([string]::IsNullOrWhiteSpace($p)) { return $p }
  return [Environment]::ExpandEnvironmentVariables($p)
}

function Test-UabsPath([string]$p) {
  if ([string]::IsNullOrWhiteSpace($p)) { return $false }
  try { return Test-Path -LiteralPath (Expand-UabsEnvPath $p) } catch { return $false }
}

function Get-UabsPythonExecutable {
  param([string[]]$RequiredModules = @())
  <# Return a real, runnable interpreter path rather than trusting a PATH alias.
     A fresh winget install may expose only `py`, WindowsApps can expose a dead
     `python.exe`, and the AIO's Hermes install already carries a stable Python
     even when neither launcher is visible in the current process. #>
  $candidates = @()
  # An explicitly selected shared runtime wins over app PATH and legacy Forge
  # hints. Fail visibly if it was purged; never choose a different Python silently.
  # A long-lived app (Hermes desktop or a shell opened before an upgrade) can
  # still carry a process value whose file is gone; the installer wrote the
  # verified shared runtime to the User registry, so use that before refusing.
  $selectedPython = [string]$env:UABS_PYTHON
  if ($selectedPython -and -not (Test-Path -LiteralPath $selectedPython -PathType Leaf)) {
    $userSelected = [Environment]::GetEnvironmentVariable('UABS_PYTHON', 'User')
    if ($userSelected -and (Test-Path -LiteralPath $userSelected -PathType Leaf)) {
      $env:UABS_PYTHON = $userSelected
      $selectedPython = [string]$userSelected
    }
  }
  if ($selectedPython) {
    # One probe per selected runtime and module set per process: the installer
    # asks dozens of times and each probe started a Python (measured ~0.3 s each).
    # A cached answer is reused only while that interpreter file still exists.
    $cacheKey = $selectedPython + '|' + (@($RequiredModules) -join ',')
    if (-not (Get-Variable UabsPythonProbeCache -Scope Script -ErrorAction SilentlyContinue)) { $script:UabsPythonProbeCache = @{} }
    if ($script:UabsPythonProbeCache.ContainsKey($cacheKey) -and (Test-Path -LiteralPath $script:UabsPythonProbeCache[$cacheKey] -PathType Leaf)) {
      $global:LASTEXITCODE = 0
      return [string]$script:UabsPythonProbeCache[$cacheKey]
    }
    try { $selected = @(Get-UabsNativeStdout -Exe $selectedPython -CmdArgs (@('-I','-c', 'import importlib,json,sys;[importlib.import_module(n) for n in sys.argv[1:]];print(json.dumps(sys.executable))') + @($RequiredModules))) }
    catch { throw 'Configured UABS_PYTHON is unavailable; repair the selected shared runtime.' }
    # ASCII JSON survives PS 5.1/OEM pipes even when the user path is Unicode.
    if ($LASTEXITCODE -eq 0 -and $selected.Count) {
      try { $selected[-1] = [string]($selected[-1] | ConvertFrom-Json) }
      catch { throw 'Configured UABS_PYTHON returned an invalid interpreter path.' }
    }
    if ($LASTEXITCODE -ne 0 -or -not $selected.Count -or -not (Test-Path -LiteralPath $selected[-1] -PathType Leaf)) {
      throw 'Configured UABS_PYTHON is unavailable or lacks the required modules; repair the shared runtime instead of downloading another one.'
    }
    $script:UabsPythonProbeCache[$cacheKey] = [string]$selected[-1]
    return [string]$selected[-1]
  }
  foreach ($name in @('python', 'python3')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += [pscustomobject]@{ Source = $cmd.Source; Prefix = @() } }
  }
  $launcher = Get-Command py -ErrorAction SilentlyContinue
  if ($launcher) { $candidates += [pscustomobject]@{ Source = $launcher.Source; Prefix = @('-3') } }
  if ($env:SKYRIM_FORGE_PYTHON) {
    $candidates += [pscustomobject]@{ Source = $env:SKYRIM_FORGE_PYTHON; Prefix = @() }
  }
  # Flattened with +=: two installed versions used to land as ONE array element.
  $knownPaths = @()
  $knownPaths += @(Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python*\python.exe') -File -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | ForEach-Object FullName)
  # The Python install manager (python.org's default since 3.14) keeps runtimes here.
  $knownPaths += @(Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'Python\pythoncore-*\python.exe') -File -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | ForEach-Object FullName)
  $knownPaths += (Join-Path $env:LOCALAPPDATA 'hermes\hermes-agent\venv\Scripts\python.exe')
  foreach ($path in $knownPaths) {
    if ($path) { $candidates += [pscustomobject]@{ Source = [string]$path; Prefix = @() } }
  }

  $seen = @{}
  $privateFallback = $null
  foreach ($candidate in $candidates) {
    $key = ([string]$candidate.Source + '|' + (@($candidate.Prefix) -join ' ')).ToLowerInvariant()
    if ($seen.ContainsKey($key)) { continue }
    $seen[$key] = $true
    try {
      $probeArgs = @($candidate.Prefix) + @('-I','-c', 'import importlib,json,os,sys;[importlib.import_module(n) for n in sys.argv[1:]];print(json.dumps(os.path.abspath(sys.executable)))') + @($RequiredModules)
      $resolved = @(Get-UabsNativeStdout -Exe $candidate.Source -CmdArgs $probeArgs | Where-Object { $_ } | Select-Object -Last 1)
      if ($LASTEXITCODE -eq 0 -and $resolved.Count) { $resolved[0] = [string]($resolved[0] | ConvertFrom-Json) }
      if ($LASTEXITCODE -eq 0 -and $resolved.Count -and (Test-Path -LiteralPath $resolved[0] -PathType Leaf)) {
        # An installer run from inside an AI app inherits that app's private
        # runtime first on PATH; hooks wired to it break when the app updates.
        if (Test-UabsPrivateRuntimePath $resolved[0]) {
          if (-not $privateFallback) { $privateFallback = [string]$resolved[0] }
          continue
        }
        return [string]$resolved[0]
      }
    } catch { }
  }
  return $privateFallback
}

function Get-UabsHermesExecutable {
  # Modern Hermes publishes a launcher in bin; old installs used the source venv.
  $found = Get-Command hermes -ErrorAction SilentlyContinue
  if ($found) { return $found.Source }
  foreach ($rel in @('hermes\bin\hermes.exe','hermes\hermes-agent\venv\Scripts\hermes.exe')) {
    $path = Join-Path $env:LOCALAPPDATA $rel
    if (Test-Path -LiteralPath $path -PathType Leaf) { return $path }
  }
  return $null
}

function ConvertTo-UabsPythonStringLiteral([string]$Value) {
  if ($null -eq $Value) { $Value = '' }
  return "'" + $Value.Replace('\', '\\').Replace("'", "\'") + "'"
}

function Get-UabsHermesPayloadLayout {
  <# The Microsoft Store (MSIX) Hermes build keeps its payload in a read-only
     package folder and its launcher does not answer --print-runtime-command.
     Locate that payload and the writable store Python beside hermes\tools.
     Returns $null on the normal source install or when no payload is found. #>
  param([string]$HermesExe)
  $candidates = New-Object System.Collections.Generic.List[string]
  if ($HermesExe) {
    try {
      $versionOut = @(Get-UabsNativeStdout -Exe $HermesExe -CmdArgs @('--version') -TimeoutSeconds 30)
      foreach ($line in $versionOut) {
        if ([string]$line -match '^\s*Install directory:\s*(.+?)\s*$') {
          $installDir = $Matches[1].Trim()
          $parent = Split-Path -Parent $installDir
          if ($parent) { $candidates.Add($parent) }
          if ($installDir) { $candidates.Add($installDir) }
        }
      }
    } catch { }
  }
  foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
    if (-not $base) { continue }
    $windowsApps = Join-Path $base 'WindowsApps'
    if (-not (Test-Path -LiteralPath $windowsApps -PathType Container)) { continue }
    foreach ($package in @(Get-ChildItem -LiteralPath $windowsApps -Directory -Filter 'NousResearch.HermesBundled_*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
      $candidates.Add((Join-Path $package.FullName 'app\resources\agent-payload'))
    }
  }
  foreach ($candidate in $candidates) {
    if (-not $candidate) { continue }
    $agent = Join-Path $candidate 'hermes-agent'
    $site = Join-Path $candidate 'venv\Lib\site-packages'
    if (-not (Test-Path -LiteralPath $agent -PathType Container)) { continue }
    if (-not (Test-Path -LiteralPath $site -PathType Container)) { continue }
    $python = $null
    $tools = Join-Path $env:LOCALAPPDATA 'hermes\tools'
    if (Test-Path -LiteralPath $tools -PathType Container) {
      foreach ($dir in @(Get-ChildItem -LiteralPath $tools -Directory -Filter 'python-3*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
        $exe = Join-Path $dir.FullName 'python.exe'
        if (Test-Path -LiteralPath $exe -PathType Leaf) { $python = $exe; break }
      }
    }
    if (-not $python -and $HermesExe) {
      $sibling = Join-Path (Split-Path -Parent $HermesExe) 'python.exe'
      if (Test-Path -LiteralPath $sibling -PathType Leaf) { $python = $sibling }
    }
    if (-not $python) { continue }
    return [pscustomobject]@{
      Root = [IO.Path]::GetFullPath($candidate)
      Agent = [IO.Path]::GetFullPath($agent)
      SitePackages = [IO.Path]::GetFullPath($site)
      Python = [IO.Path]::GetFullPath($python)
    }
  }
  return $null
}

function Get-UabsHermesMsixRuntime {
  <# The interpreter command line the Store launcher would print for -Module:
     repo on sys.path, the payload venv site-packages added, hermes_bootstrap
     imported, then the module run through runpy. #>
  param([string]$HermesExe, [string]$Module = 'runpy')
  $layout = Get-UabsHermesPayloadLayout -HermesExe $HermesExe
  if (-not $layout) { return $null }
  $rootLiteral = ConvertTo-UabsPythonStringLiteral $layout.Agent
  $siteLiteral = ConvertTo-UabsPythonStringLiteral $layout.SitePackages
  $bootstrap = "import os, sys, site, runpy; os.environ.pop('PYTHONHOME', None); os.environ.pop('PYTHONPATH', None); os.environ.pop('VIRTUAL_ENV', None); sys.path.insert(0, $rootLiteral); site.addsitedir($siteLiteral); sys._hermes_pin_default_home = True; import hermes_bootstrap; os.environ.get('HERMES_HOME') or os.environ.__setitem__('HERMES_HOME', str(__import__('hermes_constants').get_default_hermes_root())); runpy.run_module('$Module', run_name='__main__', alter_sys=True)"
  return @($layout.Python, '-I', '-c', $bootstrap)
}

function Ensure-UabsHermesCodeProfile {
  <# Create the Hermes `code` profile from `default` when it is missing. Safe
     while the Hermes desktop or gateway runs (unlike the migrator's file
     rewrites), so a deferred profile migration still has its code profile. #>
  param([string]$HermesExe)
  if (-not $HermesExe) { $HermesExe = Get-UabsHermesExecutable }
  $homeRoot = Get-UabsProviderHome -Provider 'Hermes' -Catalog (Get-UabsCatalog)
  $codeConfig = Join-Path $homeRoot 'profiles\code\config.yaml'
  if (Test-Path -LiteralPath $codeConfig -PathType Leaf) { return $codeConfig }
  if (-not $HermesExe) { throw 'Hermes launcher not found.' }
  Write-Host 'Hermes code profile missing; creating it from the default profile...'
  $createOut = (Get-UabsNativeStdout -Exe $HermesExe -CmdArgs @('profile','create','code','--clone-from','default','--description','Code exploration with project graph memory.')) -join "`n"
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $codeConfig -PathType Leaf)) {
    throw ('Hermes code profile could not be created: ' + $createOut.Trim())
  }
  return $codeConfig
}

function Get-UabsHermesRuntime {
  <# The interpreter command line Hermes' launcher uses for -Module, resolved once
     per process. For runpy the bootstrap runs a script file through run_path, so
     a script sees the same initialized environment `hermes` itself does. #>
  param([string]$HermesExe, [string]$Module = 'runpy')
  if (-not $HermesExe) { $HermesExe = Get-UabsHermesExecutable }
  if (-not $HermesExe) { throw 'Hermes launcher is unavailable.' }
  $key = $HermesExe + '|' + $Module
  if (-not (Get-Variable UabsHermesRuntimeCache -Scope Script -ErrorAction SilentlyContinue)) { $script:UabsHermesRuntimeCache = @{} }
  if (-not $script:UabsHermesRuntimeCache.ContainsKey($key)) {
    $raw = @(Get-UabsNativeStdout -Exe $HermesExe -CmdArgs @('--print-runtime-command','--module',$Module))
    $runtime = $null
    if ($LASTEXITCODE -eq 0) { try { $runtime = ($raw -join '') | ConvertFrom-Json } catch { } }
    if ($runtime -isnot [array] -or $runtime.Count -lt 2 -or -not (Test-Path -LiteralPath $runtime[0] -PathType Leaf)) {
      # The Store/MSIX bundled launcher ends in argparse for this flag; derive
      # its runtime from the payload instead of selecting the WindowsApps Python
      # stub beside the alias (which has no Hermes packages).
      $runtime = $null
      try { $runtime = @(Get-UabsHermesMsixRuntime -HermesExe $HermesExe -Module $Module) } catch { $runtime = $null }
      if (-not $runtime -or $runtime.Count -lt 2 -or -not $runtime[0]) { $runtime = $null }
    }
    if ($runtime -isnot [array] -or $runtime.Count -lt 2 -or -not (Test-Path -LiteralPath $runtime[0] -PathType Leaf)) {
      $legacy = Join-Path (Split-Path -Parent $HermesExe) 'python.exe'
      if (-not (Test-Path -LiteralPath $legacy -PathType Leaf)) { throw 'Hermes cannot resolve its active Python environment.' }
      $runtime = @($legacy)
      if ($Module -ne 'runpy') { $runtime += @('-m',$Module) }
    }
    if ($Module -eq 'runpy' -and $runtime.Count -gt 1) {
      # The launcher exports a module bootstrap; use the same initialized
      # environment for a script file through runpy's documented run_path API.
      $call = "runpy.run_module('runpy', run_name='__main__', alter_sys=True)"
      if ($runtime[-1] -notlike ('*' + $call + '*')) { throw 'Hermes script bootstrap format changed; adapter needs review.' }
      $runtime[-1] = $runtime[-1].Replace($call, "runpy.run_path(sys.argv.pop(1), run_name='__main__')")
    }
    $script:UabsHermesRuntimeCache[$key] = @($runtime)
  }
  return ,([object[]]$script:UabsHermesRuntimeCache[$key])
}

function ConvertTo-UabsProcessArgument {
  <# One argument quoted for a Windows command line (CommandLineToArgvW / MSVCRT rules). #>
  param([AllowEmptyString()][AllowNull()][string]$Value)
  if ($null -eq $Value) { $Value = '' }
  if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') { return $Value }
  $sb = New-Object System.Text.StringBuilder
  [void]$sb.Append('"')
  $slashes = 0
  foreach ($ch in $Value.ToCharArray()) {
    if ($ch -eq [char]92) { $slashes++; continue }
    if ($ch -eq [char]34) {
      [void]$sb.Append([char]92, (2 * $slashes) + 1)
      [void]$sb.Append([char]34)
    } else {
      if ($slashes) { [void]$sb.Append([char]92, $slashes) }
      [void]$sb.Append($ch)
    }
    $slashes = 0
  }
  if ($slashes) { [void]$sb.Append([char]92, 2 * $slashes) }
  [void]$sb.Append('"')
  return $sb.ToString()
}

function Invoke-UabsProcessBatch {
  <#
  Run independent native processes side by side, at most -Throttle at a time,
  and return one result per job in job order: Key, ExitCode ($null when the
  process could not start or timed out), Stdout, Stderr, Error, Seconds.
  A job is @{ Key; Exe; Args; Env; WorkingDirectory }. Env values replace the
  inherited variable; a $null value removes it. Stdout and stderr are decoded
  as UTF-8 and never reach the host, so a read-only probe stays out of the
  transcript exactly like Get-UabsNativeStdout. Only for READS: a writer whose
  order matters stays sequential at its call site.
  #>
  param([object[]]$Jobs = @(), [int]$Throttle = 8, [int]$TimeoutSeconds = 600, [string]$Label = 'batch')
  $Jobs = @($Jobs | Where-Object { $null -ne $_ })
  $results = New-Object object[] $Jobs.Count
  if (-not $Jobs.Count) { return }
  if ($Throttle -lt 1) { $Throttle = 1 }
  $utf8 = New-Object System.Text.UTF8Encoding $false
  $running = New-Object System.Collections.Generic.List[object]
  $next = 0
  $batchClock = [Diagnostics.Stopwatch]::StartNew()
  try {
    while ($next -lt $Jobs.Count -or $running.Count) {
      while ($next -lt $Jobs.Count -and $running.Count -lt $Throttle) {
        $job = $Jobs[$next]; $index = $next; $next++
        $clock = [Diagnostics.Stopwatch]::StartNew()
        try {
          $psi = New-Object System.Diagnostics.ProcessStartInfo
          $psi.FileName = [string]$job.Exe
          $psi.Arguments = (@($job.Args | Where-Object { $null -ne $_ }) | ForEach-Object { ConvertTo-UabsProcessArgument ([string]$_) }) -join ' '
          $psi.UseShellExecute = $false
          $psi.CreateNoWindow = $true
          $psi.RedirectStandardInput = $true
          $psi.RedirectStandardOutput = $true
          $psi.RedirectStandardError = $true
          $psi.StandardOutputEncoding = $utf8
          $psi.StandardErrorEncoding = $utf8
          if ($job.WorkingDirectory) { $psi.WorkingDirectory = [string]$job.WorkingDirectory }
          if ($job.Env) {
            foreach ($name in @($job.Env.Keys)) {
              $value = $job.Env[$name]
              if ($null -eq $value) { if ($psi.EnvironmentVariables.ContainsKey($name)) { $psi.EnvironmentVariables.Remove($name) } }
              else { $psi.EnvironmentVariables[$name] = [string]$value }
            }
          }
          $proc = [System.Diagnostics.Process]::Start($psi)
          try { $proc.StandardInput.Close() } catch { }
          $running.Add([pscustomobject]@{
              Index = $index; Job = $job; Process = $proc; Clock = $clock
              Out = $proc.StandardOutput.ReadToEndAsync(); Err = $proc.StandardError.ReadToEndAsync()
            })
        } catch {
          $results[$index] = [pscustomobject]@{ Key = $job.Key; ExitCode = $null; Stdout = ''; Stderr = ''; Error = $_.Exception.Message; Seconds = 0 }
        }
      }
      if (-not $running.Count) { continue }
      $finished = @($running.ToArray() | Where-Object { $_.Process.HasExited -or $_.Clock.Elapsed.TotalSeconds -ge $TimeoutSeconds })
      if (-not $finished.Count) { Start-Sleep -Milliseconds 15; continue }
      foreach ($entry in $finished) {
        [void]$running.Remove($entry)
        $err = $null; $code = $null
        if (-not $entry.Process.HasExited) {
          try { $entry.Process.Kill() } catch { }
          $err = ('timed out after ' + $TimeoutSeconds + ' s')
        } else {
          $entry.Process.WaitForExit()
          $code = $entry.Process.ExitCode
        }
        $out = ''; $errText = ''
        try { if ($entry.Out.Wait(5000)) { $out = [string]$entry.Out.Result } } catch { }
        try { if ($entry.Err.Wait(5000)) { $errText = [string]$entry.Err.Result } } catch { }
        $results[$entry.Index] = [pscustomobject]@{
          Key = $entry.Job.Key; ExitCode = $code; Stdout = $out; Stderr = $errText; Error = $err
          Seconds = [math]::Round($entry.Clock.Elapsed.TotalSeconds, 1)
        }
        try { $entry.Process.Dispose() } catch { }
      }
    }
  } finally {
    foreach ($entry in $running.ToArray()) { try { if (-not $entry.Process.HasExited) { $entry.Process.Kill() } } catch { } }
    Add-UabsCallTime -Exe ('parallel ' + $Label) -CmdArgs @(([string]$Jobs.Count + ' jobs')) -Clock $batchClock
  }
  return $results
}

function Start-UabsBackgroundProcess {
  <#
  Start one read-only native command now and collect it later with
  Receive-UabsBackgroundProcess, so a slow independent probe overlaps other
  work. Returns $null when it cannot start; the caller then runs the command
  inline exactly as before. Output never reaches the host.
  #>
  param([string]$Exe, [string[]]$ArgList = @(), [hashtable]$Env, [string]$WorkingDirectory)
  if (-not $Exe) { return $null }
  try {
    $utf8 = New-Object System.Text.UTF8Encoding $false
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = (@($ArgList | Where-Object { $null -ne $_ }) | ForEach-Object { ConvertTo-UabsProcessArgument ([string]$_) }) -join ' '
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = $utf8
    $psi.StandardErrorEncoding = $utf8
    if ($WorkingDirectory) { $psi.WorkingDirectory = $WorkingDirectory }
    if ($Env) {
      foreach ($name in @($Env.Keys)) {
        $value = $Env[$name]
        if ($null -eq $value) { if ($psi.EnvironmentVariables.ContainsKey($name)) { $psi.EnvironmentVariables.Remove($name) } }
        else { $psi.EnvironmentVariables[$name] = [string]$value }
      }
    }
    $proc = [System.Diagnostics.Process]::Start($psi)
    try { $proc.StandardInput.Close() } catch { }
    return [pscustomobject]@{ Exe = $Exe; Process = $proc; Clock = [Diagnostics.Stopwatch]::StartNew(); Out = $proc.StandardOutput.ReadToEndAsync(); Err = $proc.StandardError.ReadToEndAsync() }
  } catch { return $null }
}

function Receive-UabsBackgroundProcess {
  <# Wait for a Start-UabsBackgroundProcess handle: ExitCode, Stdout, Stderr,
     StdoutLines, StderrLines; $null when it did not finish in time (the
     process is then stopped and the caller runs the command inline). #>
  param($Handle, [int]$TimeoutSeconds = 300)
  if (-not $Handle) { return $null }
  try {
    if (-not $Handle.Process.WaitForExit($TimeoutSeconds * 1000)) {
      try { $Handle.Process.Kill() } catch { }
      return $null
    }
    $Handle.Process.WaitForExit()
    $out = ''; $err = ''
    if ($Handle.Out.Wait(10000)) { $out = [string]$Handle.Out.Result }
    if ($Handle.Err.Wait(10000)) { $err = [string]$Handle.Err.Result }
    $split = {
      param([string]$t)
      $t = $t.Replace("`r`n", "`n")
      if ($t.EndsWith("`n")) { $t = $t.Substring(0, $t.Length - 1) }
      if ($t.Length -eq 0) { return ,([string[]]@()) }
      return ,([string[]]($t -split "`n"))
    }
    return [pscustomobject]@{
      ExitCode = $Handle.Process.ExitCode; Stdout = $out; Stderr = $err
      StdoutLines = (& $split $out); StderrLines = (& $split $err)
      Seconds = [math]::Round($Handle.Clock.Elapsed.TotalSeconds, 1)
    }
  } catch { return $null }
  finally { try { $Handle.Process.Dispose() } catch { } }
}

function Invoke-UabsHermesPythonBatch {
  <#
  Several read-only Python snippets or scripts inside Hermes' own runtime, side
  by side (Invoke-UabsHermesPython runs one at a time). A job is
  @{ Key; Code | Script; Args; Env }; Env carries per-job HERMES_HOME and
  friends. Returns Invoke-UabsProcessBatch results in job order. Throws only
  when the Hermes runtime cannot be resolved, so a caller keeps its
  one-at-a-time fallback for that case.
  #>
  param([object[]]$Jobs = @(), [string]$HermesExe, [int]$Throttle = 8, [string]$Label = 'hermes-python', [int]$TimeoutSeconds = 180)
  $runtime = Get-UabsHermesRuntime -HermesExe $HermesExe -Module 'runpy'
  $exe = [string]$runtime[0]
  if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw ('Hermes cached Python runtime is unavailable: ' + $exe) }
  $prefix = @()
  if ($runtime.Count -gt 1) { $prefix = @($runtime[1..($runtime.Count - 1)]) }
  $temps = New-Object System.Collections.Generic.List[string]
  try {
    $procJobs = foreach ($job in @($Jobs | Where-Object { $null -ne $_ })) {
      $script = [string]$job.Script
      if ($job.Code) {
        $script = Join-Path ([IO.Path]::GetTempPath()) ('uabs-hermes-code-' + [guid]::NewGuid().ToString('N') + '.py')
        [IO.File]::WriteAllText($script, [string]$job.Code, (New-Object System.Text.UTF8Encoding $false))
        $temps.Add($script)
      }
      @{ Key = $job.Key; Exe = $exe; Args = (@('-X', 'utf8') + $prefix + @($script) + @($job.Args | Where-Object { $null -ne $_ })); Env = $job.Env; WorkingDirectory = $job.WorkingDirectory }
    }
    return (Invoke-UabsProcessBatch -Jobs @($procJobs) -Throttle $Throttle -Label $Label -TimeoutSeconds $TimeoutSeconds)
  } finally {
    foreach ($t in $temps) { Remove-Item -LiteralPath $t -Force -ErrorAction SilentlyContinue }
  }
}

function Invoke-UabsHermesPython {
  # Let the installed launcher choose its own dependency environment. The user
  # Python remains the interpreter for shell work and bundle-owned hooks.
  # Stdout stays on the success stream. Stderr is kept for the caller so a
  # failed child is not reduced to "inspect its exact error."
  param([string[]]$PythonArgs, [string]$HermesExe)
  $script:UabsHermesPythonError = ''
  if (-not $HermesExe) { $HermesExe = Get-UabsHermesExecutable }
  if (-not $HermesExe) { throw 'Hermes launcher is unavailable.' }
  $tmp = $null
  try {
    $module = 'runpy'; $childArgs = @($PythonArgs)
    if ($PythonArgs[0] -eq '-c') {
      $tmp = Join-Path ([IO.Path]::GetTempPath()) ('uabs-hermes-code-' + [guid]::NewGuid().ToString('N') + '.py')
      [IO.File]::WriteAllText($tmp, $PythonArgs[1], (New-Object Text.UTF8Encoding $false))
      $childArgs = @($tmp)
      if ($PythonArgs.Count -gt 2) { $childArgs += $PythonArgs[2..($PythonArgs.Count-1)] }
    } elseif ($PythonArgs[0] -eq '-m') {
      $module = $PythonArgs[1]; $childArgs = @()
      if ($PythonArgs.Count -gt 2) { $childArgs = @($PythonArgs[2..($PythonArgs.Count-1)]) }
    }
    $runtime = Get-UabsHermesRuntime -HermesExe $HermesExe -Module $module
    $exe = $runtime[0]; $prefix = @()
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
      $global:LASTEXITCODE = 1
      $script:UabsHermesPythonError = 'Hermes cached Python runtime is unavailable: ' + $exe
      throw $script:UabsHermesPythonError
    }
    if ($runtime.Count -gt 1) { $prefix = @($runtime[1..($runtime.Count-1)]) }
    $stdout = New-Object System.Collections.Generic.List[string]
    $stderr = New-Object System.Collections.Generic.List[string]
    $exitCode = 0
    $ranChild = $false
    $oldEncoding = [Console]::OutputEncoding
    $oldEap = $ErrorActionPreference
    $callClock = [Diagnostics.Stopwatch]::StartNew()
    try {
      [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
      # Stop plus 2>&1 turns native stderr into a terminating error before the
      # child's exit code can be read. Continue keeps that code and both streams.
      $ErrorActionPreference = 'Continue'
      # A launch error does not set LASTEXITCODE; never reuse an earlier zero.
      $global:LASTEXITCODE = $null
      & $exe '-X' 'utf8' @prefix @childArgs 2>&1 | ForEach-Object {
        if ($_ -is [System.Management.Automation.ErrorRecord]) {
          $text = [string]$_.Exception.Message
          if (-not $text) { $text = [string]$_ }
          [void]$stderr.Add($text)
        } else { [void]$stdout.Add([string]$_) }
      }
      $exitCode = $LASTEXITCODE
      if ($null -eq $exitCode) { throw ('Hermes Python runtime could not start: ' + $exe) }
      $ranChild = $true
    } catch {
      $global:LASTEXITCODE = 1
      $script:UabsHermesPythonError = $_.Exception.Message
      throw
    } finally {
      [Console]::OutputEncoding = $oldEncoding
      $ErrorActionPreference = $oldEap
      Add-UabsCallTime -Exe 'hermes-python' -CmdArgs $childArgs -Clock $callClock
    }
  } finally {
    if ($tmp -and (Test-Path -LiteralPath $tmp)) { Remove-Item -LiteralPath $tmp -Force }
  }
  $script:UabsHermesPythonError = ($stderr -join "`n")
  foreach ($line in $stdout) { Write-Output $line }
  # Plain text on failure. Write-Error turned one Python traceback into a
  # stack frame per line and made a finished install look like it had crashed.
  if ($ranChild -and $exitCode -ne 0) {
    foreach ($line in $stderr) { Write-Host $line }
  }
  if ($ranChild) { $global:LASTEXITCODE = $exitCode }
}

function Resolve-UabsUvPythonArgs {
  # Only runner options before the package/command belong to uv; keep child args intact.
  param([string]$Command, [string[]]$Arguments)
  $name = [IO.Path]::GetFileNameWithoutExtension($Command)
  $start = 0
  if ($name -ieq 'uv') {
    if ($Arguments.Count -lt 2 -or $Arguments[0] -ne 'tool' -or $Arguments[1] -ne 'install') { return @($Arguments) }
    $start = 2
  } elseif ($name -ine 'uvx') { return @($Arguments) }
  if (-not $env:UABS_PYTHON) { return @($Arguments) }
  $python = Get-UabsPythonExecutable
  $tail = @(); $runner = $true; $takesValue = $false
  for ($i = $start; $i -lt $Arguments.Count; $i++) {
    $part = $Arguments[$i]
    if ($runner -and -not $takesValue) {
      if ($part -in @('--python','-p')) { $i++; continue }
      if ($part -like '--python=*' -or $part -eq '--no-python-downloads') { continue }
      if (-not $part.StartsWith('-') -or $part -eq '--') { $runner = $false }
      elseif ($part -in @('--from','--with','--with-editable','--with-requirements','--index','--default-index','--index-url','--extra-index-url','--exclude-newer','--cache-dir','--directory','--project')) { $takesValue = $true }
    } else { $takesValue = $false }
    $tail += $part
  }
  $prefix = @(); if ($start) { $prefix = @($Arguments[0..($start-1)]) }
  return @($prefix + @('--python',$python,'--no-python-downloads') + $tail)
}

function Test-UabsPrivateRuntimePath([string]$Path) {
  <# True for interpreters an AI desktop app ships for itself (Codex keeps one
     under ~\.cache\codex-runtimes and %LOCALAPPDATA%\OpenAI\Codex\runtimes).
     The app replaces or removes them on update/uninstall without notice.
     Hermes's own agent venv is the same class, and a Hermes session puts it
     first on PATH: measured 2026-10-16, the pack resolved that 3.11 runtime,
     whose site-packages lack what the bundle's own gates need
     (os.path.isjunction, mcp) and whose hooks break on the next app update. #>
  if (-not $Path) { return $false }
  return $Path -match '(?i)[\\/](\.cache[\\/]codex-runtimes|OpenAI[\\/]Codex[\\/]runtimes|AnthropicClaude[\\/]app-[^\\/]+)[\\/]' -or
         $Path -match '(?i)[\\/]hermes-agent[\\/]venv[\\/]Scripts[\\/]python[0-9.]*\.exe$' -or
         $Path -match '(?i)[\\/]hermes[\\/](tools[\\/]python-[^\\/]+[\\/]python\.exe|installs[\\/].+[\\/]venv[\\/]Scripts[\\/]python\.exe)$'
}

function Test-UabsPathWithin([string]$Path, [string]$Root) {
  if (-not $Path -or -not $Root) { return $false }
  try {
    $fullPath = [IO.Path]::GetFullPath($Path).TrimEnd('\')
    $fullRoot = [IO.Path]::GetFullPath($Root).TrimEnd('\')
    return $fullPath.Equals($fullRoot, [StringComparison]::OrdinalIgnoreCase) -or
      $fullPath.StartsWith($fullRoot + '\', [StringComparison]::OrdinalIgnoreCase)
  } catch { return $false }
}

# A child program can rename the console window and leave it that way (measured:
# `kimi --version` leaves "kimi-code"). An installer window that reads as another
# app's terminal gets closed, which kills the install. The script that owns the
# window keeps its title: remember it once, put it back after anything that runs
# a provider program. No console (redirected, hidden host) is not an error.
function Get-UabsConsoleTitle { try { return [string]$Host.UI.RawUI.WindowTitle } catch { return '' } }
function Set-UabsConsoleTitle([string]$Title) {
  # No argument: keep the title the window has now.
  if (-not $Title) { $Title = Get-UabsConsoleTitle }
  $global:UabsConsoleTitle = $Title
  Restore-UabsConsoleTitle
}
function Restore-UabsConsoleTitle {
  if (-not $global:UabsConsoleTitle) { return }
  try { if ([string]$Host.UI.RawUI.WindowTitle -cne $global:UabsConsoleTitle) { $Host.UI.RawUI.WindowTitle = $global:UabsConsoleTitle } } catch {}
}

function Write-UabsStep([string]$m) { Restore-UabsConsoleTitle; Write-Host ("==> " + $m) -ForegroundColor Cyan }
function Write-UabsOk([string]$m)   { Write-Host ("  OK  " + $m) -ForegroundColor Green }
function Write-UabsWarn([string]$m) { Write-Host ("  !!  " + $m) -ForegroundColor Yellow }
# A normal condition worth one line (skipped by design, optional, already done):
# not a warning, so it does not look like something for the user to fix.
function Write-UabsInfo([string]$m) { Write-Host ("  ..  " + $m) -ForegroundColor DarkGray }
function Write-UabsBad([string]$m)  { Write-Host ("  XX  " + $m) -ForegroundColor Red }

function Set-UabsUserEnv([string]$Name, [string]$Value) {
  # An unchanged value is not written again: each User-scope write is a
  # registry write plus a settings broadcast to every window.
  if ([string](Get-UabsUserEnvironmentValue $Name) -cne $Value) { [Environment]::SetEnvironmentVariable($Name, $Value, 'User') }
  Set-Item -Path ("Env:" + $Name) -Value $Value
}

function Get-UabsUserEnvironmentValue([string]$Name) {
  <# The persisted User-scope value. One seam, so a sandboxed test can answer
     for the registry without touching the real user environment. #>
  return [Environment]::GetEnvironmentVariable($Name, 'User')
}

function Test-UabsHouseCarlPin([string]$Zip, [string]$ForgeRoot) {
  <# The Forge installs one houseCARL release and refuses any other archive, so
     the bundled one is handed over only when it is that release. #>
  try {
    $pin = [IO.File]::ReadAllText([IO.Path]::Combine($ForgeRoot, 'integrations\skyrim-pack\housecarl-pin.json')) | ConvertFrom-Json
    return ([string]$pin.sha256 -match '^[0-9a-fA-F]{64}$') -and ((Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash -ieq [string]$pin.sha256)
  } catch { return $false }
}

function Get-UabsHeadroomCommand {
  <#
  The one headroom.exe every writer registers. Five places used to answer this
  differently (Get-Command first in some, HEADROOM_CMD first in others), and
  Get-Command follows PATH order, which differs per launching shell (Git Bash
  puts ~\bin first). Configs then flipped between two existing copies on
  alternate installs, each flip leaving a backup. Order: the process
  HEADROOM_CMD when it names an existing file, then the user HEADROOM_CMD,
  then the first headroom on PATH, then the known install locations. Returns
  one full path, or $null when none exists.
  #>
  param([string[]]$Candidates)
  foreach ($value in @([Environment]::GetEnvironmentVariable('HEADROOM_CMD', 'Process'), (Get-UabsUserEnvironmentValue 'HEADROOM_CMD'))) {
    if (-not $value) { continue }
    $path = [Environment]::ExpandEnvironmentVariables(([string]$value).Trim().Trim('"'))
    try { if ($path -and [IO.File]::Exists($path)) { return [IO.Path]::GetFullPath($path) } } catch { }
  }
  try {
    $found = @(Get-Command headroom -CommandType Application -ErrorAction SilentlyContinue | Where-Object { $_.Source }) | Select-Object -First 1
    if ($found -and [IO.File]::Exists($found.Source)) { return [IO.Path]::GetFullPath($found.Source) }
  } catch { }
  if (-not $PSBoundParameters.ContainsKey('Candidates')) {
    $Candidates = @()
    if ($env:USERPROFILE) {
      $Candidates += @((Join-Path $env:USERPROFILE '.local\bin\headroom.exe'), (Join-Path $env:USERPROFILE 'bin\headroom.exe'))
    }
    if ($env:APPDATA) {
      $Candidates += @(Get-ChildItem -Path (Join-Path $env:APPDATA 'Python\Python*\Scripts\headroom.exe') -File -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object FullName)
    }
  }
  foreach ($c in @($Candidates)) {
    try { if ($c -and [IO.File]::Exists($c)) { return [IO.Path]::GetFullPath($c) } } catch { }
  }
  return $null
}

# Parameter is $Candidate, never $Home: PowerShell's $HOME is read-only, and a
# parameter of that name fails at call time ("Cannot overwrite variable Home").
function Get-UabsHermesHomeRoot([string]$Candidate) {
  <# A Hermes home contains config.yaml and a profiles\<name> tree.
     HERMES_HOME tells Hermes itself where to run, and Hermes desktop sets it to
     the ACTIVE PROFILE for everything it launches. An installer or agent run
     from inside an AI session therefore inherits `...\hermes\profiles\<name>`
     and treats one profile as the whole home: the real home SOUL.md is never
     wired and profile subfolders land inside that profile (measured
     2026-10-16: a nested `profiles\code\profiles\sillytavern`). When the path
     is profile-scoped and its parent is a real home, return the home. #>
  if (-not $Candidate) { return $Candidate }
  $profilesDir = Split-Path -Path $Candidate -Parent
  if (-not $profilesDir) { return $Candidate }
  if ((Split-Path -Path $profilesDir -Leaf) -ne 'profiles') { return $Candidate }
  $root = Split-Path -Path $profilesDir -Parent
  if ($root -and (Test-Path -LiteralPath (Join-Path $root 'config.yaml') -PathType Leaf)) { return $root }
  # shortcut: a home without config.yaml yet keeps the given path; the installer
  # writes one on a real install, so this only affects hand-made empty fixtures.
  return $Candidate
}

function Get-UabsProviderHome([string]$Provider, $Catalog) {
  $p = $Catalog.providers.$Provider
  if (-not $p) { throw ("Unknown provider " + $Provider) }
  $envName = $p.home_env
  # Process BEFORE User. Process is the more specific scope: it is what someone
  # sets to redirect a single run, and honouring User first made that override
  # impossible on any machine where the User variable exists. Two consequences,
  # both real: Get-UabsHermesPaths resolves the same path from $env: (which is
  # process scope), so the two helpers disagreed about the same home; and the
  # installer could not be exercised against an isolated empty home, which is
  # why "installer PASS" was never evidence about fresh installs.
  $fromEnv = [Environment]::GetEnvironmentVariable($envName, 'Process')
  if (-not $fromEnv) { $fromEnv = [Environment]::GetEnvironmentVariable($envName, 'User') }
  # Never a variable named $home/$Home: PowerShell's built-in $HOME is
  # read-only, and assigning to that name fails with "Cannot overwrite variable
  # HOME" (measured 2026-10-16, on the first install after the normaliser).
  $resolvedHome = if ($fromEnv) { $fromEnv } else { Expand-UabsEnvPath $p.home_default }
  if ($Provider -eq 'Hermes') { $resolvedHome = Get-UabsHermesHomeRoot $resolvedHome }
  return $resolvedHome
}

function Get-UabsProviderSkillsDir([string]$Provider, $Catalog) {
  # Codex still reads $CODEX_HOME\skills for compatibility, but its supported
  # user-level Agent Skills root is $HOME\.agents\skills. Writing both makes
  # Codex index every bundle skill twice and can erase every description.
  if ($Provider -eq 'Codex') { return (Join-Path $env:USERPROFILE '.agents\skills') }
  # The catalog's skills path is relative to the provider home (GrokBot keeps
  # its portable store inside the workspace: workspace\.agents\skills).
  $rel = ''
  if ($Catalog -and $Catalog.providers -and $Catalog.providers.$Provider) { $rel = [string]$Catalog.providers.$Provider.skills }
  if (-not $rel) { $rel = 'skills' }
  return (Join-Path (Get-UabsProviderHome -Provider $Provider -Catalog $Catalog) $rel)
}

function Get-UabsGitHubApiHeaders {
  # GH_TOKEN/GITHUB_TOKEN only lifts api.github.com's anonymous rate limit (CI
  # runners share addresses). It is sent to that host alone, never to downloads.
  # With neither set, the signed-in gh CLI's token is used (asked once per run),
  # so several sessions on one PC do not exhaust the 60-an-hour anonymous limit.
  $headers = @{} + $script:UabsHeaders
  $token = if ($env:GH_TOKEN) { $env:GH_TOKEN } elseif ($env:GITHUB_TOKEN) { $env:GITHUB_TOKEN } else { $null }
  if (-not $token -and $env:UABS_NO_GH_TOKEN -ne '1') {
    if ($null -eq $script:UabsGhCliToken) {
      $script:UabsGhCliToken = ''
      $gh = Get-Command gh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
      if ($gh) {
        try {
          # github.com's token only, and only a single token-shaped line: a warning
          # line or another host's answer means anonymous lookups.
          $out = @(& $gh.Source auth token --hostname github.com 2>$null)
          $answer = (($out | ForEach-Object { [string]$_ }) -join "`n").Trim()
          if ($LASTEXITCODE -eq 0 -and $answer -match '^[A-Za-z0-9_.\-]{20,255}$') { $script:UabsGhCliToken = $answer }
        } catch { $script:UabsGhCliToken = '' }
      }
    }
    if ($script:UabsGhCliToken) { $token = $script:UabsGhCliToken }
  }
  if ($token -and ([string]$token).Trim() -match '^[A-Za-z0-9_.\-]{20,255}$') { $headers['Authorization'] = 'Bearer ' + ([string]$token).Trim() }
  return $headers
}

function Invoke-UabsGitHubLatest {
  param([string]$Owner, [string]$Repo)
  $uri = "https://api.github.com/repos/$Owner/$Repo/releases/latest"
  return Invoke-RestMethod -Uri $uri -Headers (Get-UabsGitHubApiHeaders) -TimeoutSec 60
}

function Get-UabsBundleUpdatePlan {
  <# Pure decision for START-HERE's update check; no I/O.
     none = already latest, skip = keep the local pack (with reason),
     git-pull = fast-forward a clean clone, release = install the newer release. #>
  param([string]$LocalVersion, [string]$LatestTag, [bool]$IsGit, [bool]$GitClean, [bool]$GitTracksUpstream)
  $plan = [ordered]@{ action = 'skip'; reason = ''; latest = $LatestTag }
  try {
    $local = [version]($LocalVersion.Trim().TrimStart('v','V'))
    $latest = [version]($LatestTag.Trim().TrimStart('v','V'))
  } catch { $plan.reason = 'Bundle update check skipped: unreadable version (local ' + $LocalVersion + ', latest ' + $LatestTag + ').'; return $plan }
  if ($latest -le $local) { $plan.action = 'none'; return $plan }
  if ($IsGit -and -not ($GitClean -and $GitTracksUpstream)) {
    $plan.reason = "Bundle $LatestTag is available, but this git checkout has local changes or no upstream branch; not updating it. Commit/stash, then git pull."
    return $plan
  }
  $plan.action = $(if ($IsGit) { 'git-pull' } else { 'release' })
  return $plan
}

function Get-UabsGitCheckoutState {
  param([string]$Root)
  $state = [ordered]@{ is_git = $false; clean = $false; tracks = $false }
  if (-not (Test-Path -LiteralPath (Join-Path $Root '.git'))) { return $state }
  $git = Get-Command git -ErrorAction SilentlyContinue
  if (-not $git) { return $state }
  $state.is_git = $true
  $porcelain = @(Get-UabsNativeStdout -Exe $git.Source -CmdArgs @('-C', $Root, 'status', '--porcelain'))
  $state.clean = ($LASTEXITCODE -eq 0 -and -not $porcelain.Count)
  $null = Get-UabsNativeStdout -Exe $git.Source -CmdArgs @('-C', $Root, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}')
  $state.tracks = ($LASTEXITCODE -eq 0)
  return $state
}

function ConvertTo-UabsArgList {
  <# Re-create a script's bound parameters as powershell.exe -File arguments. #>
  param([System.Collections.IDictionary]$Bound, [string[]]$Exclude = @())
  $out = @()
  foreach ($key in $Bound.Keys) {
    if ($Exclude -contains $key) { continue }
    $value = $Bound[$key]
    if ($value -is [System.Management.Automation.SwitchParameter]) { if ($value.IsPresent) { $out += ('-' + $key) }; continue }
    if ($value -is [bool]) { if ($value) { $out += ('-' + $key) }; continue }
    $out += ('-' + $key)
    $out += $(if ($value -is [array]) { (@($value) -join ',') } else { [string]$value })
  }
  return $out
}

function Get-UabsSelfUpdateRemoteArgs {
  <# INSTALL-REMOTE forwards -Providers/-SkipPreamble/-SkipHouseCarlSetup to the
     new installer itself; everything else rides in -InstallerArgs. Passing a
     parameter both ways makes the new installer fail to bind it twice. #>
  param([System.Collections.IDictionary]$Bound, [string]$Tag)
  $own = @('Providers','SkipPreamble','SkipHouseCarlSetup')
  $splat = @{ Tag = $Tag; SelfUpdate = $true; InstallerArgs = @(@(ConvertTo-UabsArgList -Bound $Bound -Exclude (@('SkipSelfUpdate') + $own)) + '-SkipSelfUpdate') }
  if ($Bound.Contains('Providers')) { $splat.Providers = @(@($Bound['Providers']) -join ',') }
  foreach ($name in @('SkipPreamble','SkipHouseCarlSetup')) { if ($Bound.Contains($name) -and $Bound[$name]) { $splat[$name] = $true } }
  return $splat
}

function Invoke-UabsBundleSelfUpdate {
  <# START-HERE update check. Returns $null to continue the local install, or
     the exit code of the newer installer that already ran. Never blocks: any
     network, git or staging failure falls back to the local pack. #>
  param([string]$PackRoot, [System.Collections.IDictionary]$Bound)
  $local = ([IO.File]::ReadAllText((Join-Path $PackRoot 'VERSION.txt'))).Trim()
  Write-UabsStep ('Checking for a newer bundle release (local ' + $local + ')')
  try {
    $release = Invoke-RestMethod -Uri 'https://api.github.com/repos/SenjuWoo/Ultimate-AI-Starter-Bundle/releases/latest' -Headers (Get-UabsGitHubApiHeaders) -TimeoutSec 15
    $latest = [string]$release.tag_name
  } catch { Write-UabsWarn ('Bundle update check skipped (offline or GitHub unavailable): ' + $_.Exception.Message); return $null }
  $git = Get-UabsGitCheckoutState -Root $PackRoot
  $plan = Get-UabsBundleUpdatePlan -LocalVersion $local -LatestTag $latest -IsGit $git.is_git -GitClean $git.clean -GitTracksUpstream $git.tracks
  $forward = @(ConvertTo-UabsArgList -Bound $Bound -Exclude @('SkipSelfUpdate'))
  $powershell = (Get-Command powershell.exe -ErrorAction Stop).Source
  switch ($plan.action) {
    'none' {
      if ($local.TrimStart('v','V') -eq $latest.TrimStart('v','V')) { Write-UabsOk ('Bundle ' + $local + ' is the latest release.') }
      else { Write-UabsOk ('Bundle ' + $local + ' is newer than the latest published release ' + $latest + '; keeping it.') }
      return $null
    }
    'skip' { Write-UabsWarn $plan.reason; return $null }
    'git-pull' {
      Write-UabsStep ('Fast-forwarding this clone to ' + $latest)
      $previous = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      try { $pull = & (Get-Command git).Source -C $PackRoot pull --ff-only 2>&1 | Out-String; $pulled = ($LASTEXITCODE -eq 0) }
      finally { $ErrorActionPreference = $previous }
      if (-not $pulled) { Write-UabsWarn ('git pull --ff-only failed; installing the local copy instead: ' + $pull.Trim()); return $null }
      & $powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'INSTALL-AIO.ps1') @forward -SkipSelfUpdate
      return $LASTEXITCODE
    }
    'release' {
      $remote = Join-Path $PackRoot 'INSTALL-REMOTE.ps1'
      $remoteArgs = Get-UabsSelfUpdateRemoteArgs -Bound $Bound -Tag $latest
      try { & $remote @remoteArgs } catch { Write-UabsWarn ('Bundle update failed; installing the local copy instead: ' + $_.Exception.Message); return $null }
      # 20 = the newer release could not be staged; the local copy is still whole.
      if ($LASTEXITCODE -eq 20) { Write-UabsWarn 'Newer release could not be staged; installing the local copy instead.'; return $null }
      return $LASTEXITCODE
    }
  }
  return $null
}

function Get-UabsComponentGitHubRelease {
  param($Comp)
  $tag = [string]$Comp.release_tag
  if ($Comp.id -eq 'rtk') {
    # RTK's hook and benchmarks require the catalog version, not upstream latest.
    if ([string]$Comp.version -notmatch '^\d+\.\d+\.\d+$') { throw 'RTK catalog version is invalid.' }
    $tag = 'v' + $Comp.version
  }
  if (-not $tag) {
    return Invoke-UabsGitHubLatest -Owner $Comp.github.owner -Repo $Comp.github.repo
  }
  if ($tag -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$') { throw 'Catalog release_tag is invalid.' }
  $uri = "https://api.github.com/repos/$($Comp.github.owner)/$($Comp.github.repo)/releases/tags/$tag"
  $release = Invoke-RestMethod -Uri $uri -Headers (Get-UabsGitHubApiHeaders) -TimeoutSec 60
  if ($release.tag_name -ne $tag) { throw "$($Comp.id) release tag mismatch: expected $tag" }
  return $release
}

function Get-UabsRtkFallbackAsset {
  param($Comp, [string]$PackRoot, [string]$Cache, [string]$Offline)
  # A reused asset filename proves no version. Only trust the shipped digest
  # without a network response; Core has no offline row and fails closed here.
  $manifest = Get-Content -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\OFFLINE-MANIFEST.json') -Raw -Encoding UTF8 | ConvertFrom-Json
  $row = @($manifest.assets | Where-Object { $_.file -eq $Comp.offline_asset } | Select-Object -First 1)
  if (-not $row.Count) { return $null }
  $asset = [pscustomobject]@{ size=$row[0].size; digest=('sha256:' + $row[0].sha256) }
  foreach ($dir in @($Offline, $Cache)) {
    $path = Join-Path $dir $Comp.offline_asset
    if (Test-UabsReleaseAssetFile -Asset $asset -Path $path -RequireDigest) { return $path }
  }
  return $null
}

function Get-UabsRtkVersion {
  param([string]$Path, [string]$ExpectedVersion)
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "RTK executable missing: $Path" }
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $text = (& $Path --version 2>&1 | Out-String).Trim()
    $code = $LASTEXITCODE
  } finally { $ErrorActionPreference = $previous }
  $match = [regex]::Match($text, '(?im)^rtk\s+([0-9]+(?:\.[0-9]+){2,})\s*$')
  if ($code -ne 0 -or -not $match.Success) { throw "RTK --version check failed (exit $code): $text" }
  $actual = $match.Groups[1].Value
  if ($actual -ne $ExpectedVersion) { throw "RTK candidate version $actual, expected $ExpectedVersion; replacement refused." }
  return $actual
}

function Install-UabsRtkExecutable {
  param([string]$Source, [string]$Destination, [string]$ExpectedVersion)
  $Source = [IO.Path]::GetFullPath($Source)
  $Destination = [IO.Path]::GetFullPath($Destination)
  if ($Source -eq $Destination) { throw 'RTK source and destination must differ.' }
  # Validate before touching the existing binary. Stage beside it for an atomic
  # file replacement, retaining the previous executable as a recoverable backup.
  [void](Get-UabsRtkVersion -Path $Source -ExpectedVersion $ExpectedVersion)
  $digest = (Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash
  $parent = Split-Path -Parent $Destination
  # Same bytes already installed: re-copying only left a 9.5 MB backup per run
  # (14 of them measured beside one rtk.exe, 2026-10-10).
  if ((Test-Path -LiteralPath $Destination -PathType Leaf) -and (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -eq $digest) {
    $version = Get-UabsRtkVersion -Path $Destination -ExpectedVersion $ExpectedVersion
    return @{ status='current'; root=$parent; exe=$Destination; version=$version; backup=$null }
  }
  New-Item -ItemType Directory -Force -Path $parent | Out-Null
  $nonce = [Guid]::NewGuid().ToString('N')
  $part = Join-Path $parent ('rtk.part-' + $nonce + '.exe')
  $backup = $Destination + '.bak-uabs-' + $nonce
  $hadPrevious = Test-Path -LiteralPath $Destination -PathType Leaf
  $committed = $false
  try {
    Copy-Item -LiteralPath $Source -Destination $part
    if ((Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash -ne $digest) { throw 'RTK staged hash mismatch.' }
    if ($hadPrevious) { [IO.File]::Replace($part, $Destination, $backup) }
    else { [IO.File]::Move($part, $Destination) }
    $committed = $true
    if ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -ne $digest) { throw 'RTK installed hash mismatch.' }
    $version = Get-UabsRtkVersion -Path $Destination -ExpectedVersion $ExpectedVersion
    return @{ status='installed'; root=$parent; exe=$Destination; version=$version; backup=$(if ($hadPrevious) { $backup } else { $null }) }
  } catch {
    # Roll back only our exact replacement; never clobber a concurrent writer.
    # The restore itself can hit a transient sharing violation (an AV scan
    # holding the just-replaced exe), so retry it briefly: a failed restore
    # must not mask the original error or leave the bad bytes installed.
    if ($committed -and (Test-Path -LiteralPath $Destination -PathType Leaf)) {
      for ($attempt = 0; $attempt -lt 10; $attempt++) {
        try {
          if ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -eq $digest) {
            if ($hadPrevious) { [IO.File]::Replace($backup, $Destination, [NullString]::Value) }
            else { [IO.File]::Delete($Destination) }
          }
          break
        } catch {
          if ($attempt -eq 9) { throw }
          Start-Sleep -Milliseconds 100
        }
      }
    }
    throw
  } finally {
    if (Test-Path -LiteralPath $part -PathType Leaf) { [IO.File]::Delete($part) }
  }
}

function Get-UabsReleaseAsset {
  param($Release, [string[]]$Patterns)
  foreach ($pat in $Patterns) {
    $a = @($Release.assets | Where-Object { $_.name -like $pat }) | Select-Object -First 1
    if ($a) { return $a }
  }
  return $null
}

function Test-UabsReleaseAssetFile {
  param($Asset, [string]$Path, [switch]$RequireDigest)
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
  $file = Get-Item -LiteralPath $Path
  if ($file.Length -le 0) { return $false }

  $expectedSize = 0L
  try { $expectedSize = [long]$Asset.size } catch { $expectedSize = 0L }
  if ($expectedSize -gt 0 -and $file.Length -ne $expectedSize) { return $false }

  $digest = ''
  try { $digest = [string]$Asset.digest } catch { $digest = '' }
  $match = [regex]::Match($digest, '^sha256:([0-9a-fA-F]{64})$')
  if ($match.Success) {
    $actual = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
    return [string]::Equals($actual, $match.Groups[1].Value, [StringComparison]::OrdinalIgnoreCase)
  }
  if ($digest -or $expectedSize -le 0) { return $false }
  if ($RequireDigest) { return $false }
  return $true
}

function Save-UabsUrl {
  param([string]$Url, [string]$OutFile)
  $dir = Split-Path $OutFile -Parent
  if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
  Write-UabsStep ("Download " + (Split-Path $OutFile -Leaf))
  # PS 5.1 redraws the progress bar per chunk: large downloads ran minutes slower.
  $ProgressPreference = 'SilentlyContinue'
  Invoke-WebRequest -Uri $Url -OutFile $OutFile -Headers $script:UabsHeaders -TimeoutSec 900
  Write-UabsOk (("{0:N1} MB" -f ((Get-Item $OutFile).Length / 1MB)))
}

function Save-UabsReleaseAsset {
  param($Asset, [string]$OutFile, [switch]$ReuseValid)
  if (-not $Asset -or -not $Asset.browser_download_url) { throw 'GitHub release asset has no download URL.' }
  if ($ReuseValid -and (Test-UabsReleaseAssetFile -Asset $Asset -Path $OutFile -RequireDigest)) {
    Write-UabsOk ("Verified cached " + (Split-Path $OutFile -Leaf))
    return $OutFile
  }

  $part = $OutFile + '.part-' + $PID + '-' + [Guid]::NewGuid().ToString('N')
  try {
    Save-UabsUrl -Url $Asset.browser_download_url -OutFile $part
    if (-not (Test-UabsReleaseAssetFile -Asset $Asset -Path $part)) {
      throw ("Downloaded release asset failed size or SHA-256 validation: " + $Asset.name)
    }
    Move-Item -LiteralPath $part -Destination $OutFile -Force
    return $OutFile
  } finally {
    Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
  }
}

function Get-UabsCompanionLatest {
  <# A companion product's latest GitHub release (CATALOG install 'latest-release'),
     verified before use: a semantic version at or above the catalog floor, the exact
     asset name, GitHub's sha256 digest and, when the release publishes one, its
     SHA256SUMS line. -OutDir downloads the archive (a verified cached copy is reused).
     The bundle pins no companion version, so an owner release never needs a bundle
     release. #>
  param($Comp, [string]$OutDir)
  $release = Invoke-UabsGitHubLatest -Owner $Comp.github.owner -Repo $Comp.github.repo
  $version = ([string]$release.tag_name).TrimStart('v', 'V')
  if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "$($Comp.id) latest release tag is not a version: $($release.tag_name)" }
  if ([version]$version -lt [version]$Comp.min_version) { throw "$($Comp.id) latest release $version is older than the supported floor $($Comp.min_version)." }
  $name = ([string]$Comp.asset_template).Replace('{version}', $version)
  $asset = @($release.assets | Where-Object { $_.name -ceq $name }) | Select-Object -First 1
  if (-not $asset) { throw "$($Comp.id) $version has no release asset $name." }
  $digest = [regex]::Match([string]$asset.digest, '^sha256:([0-9a-fA-F]{64})$')
  if (-not $digest.Success) { throw "$($Comp.id) asset $name carries no GitHub sha256 digest." }
  $record = [ordered]@{ id = [string]$Comp.id; version = $version; tag = [string]$release.tag_name; asset = $name
    size = [long]$asset.size; sha256 = $digest.Groups[1].Value.ToLowerInvariant(); url = [string]$asset.browser_download_url; path = $null; source = 'online' }
  $sums = @($release.assets | Where-Object { $_.name -in @('SHA256SUMS.txt', 'SHA256SUMS') }) | Select-Object -First 1
  if ($sums) {
    $text = (Invoke-WebRequest -Uri $sums.browser_download_url -Headers $script:UabsHeaders -UseBasicParsing -TimeoutSec 60).Content
    if ($text -is [byte[]]) { $text = [Text.Encoding]::UTF8.GetString($text) }
    if ($text -notmatch ('(?im)^' + $record.sha256 + '\s+\*?' + [regex]::Escape($name) + '\s*$')) { throw "$($Comp.id) SHA256SUMS does not list $name with GitHub's digest." }
  }
  if ($OutDir) {
    $record.path = Join-Path $OutDir $name
    [void](Save-UabsReleaseAsset -Asset $asset -OutFile $record.path -ReuseValid)
  }
  return [pscustomobject]$record
}

function Get-UabsForgePackManifestSkills {
  <# The Skyrim pack's skills as the installed Forge declares them in
     integrations\skyrim-pack\PACK.json: `skills` plus `housecarl.skills.names`
     (the ones its Install-Skyrim-Pack.ps1 takes from the houseCARL release).
     $null when no Forge is installed or its PACK.json is missing or unreadable;
     callers then use the fallback list in BUNDLED-TOOLS\PACKS.json. #>
  $root = $env:SKYRIM_FORGE_ROOT
  if (-not $root) { $root = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT', 'User') }
  if (-not $root) { return $null }
  $path = Join-Path $root 'integrations\skyrim-pack\PACK.json'
  if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
  try { $doc = [IO.File]::ReadAllText($path) | ConvertFrom-Json } catch { return $null }
  $names = @(@($doc.skills) + @($doc.housecarl.skills.names) | Where-Object { $_ -is [string] -and $_ -match '^[A-Za-z0-9][A-Za-z0-9._-]*$' } | Select-Object -Unique)
  if (-not $names.Count) { return $null }
  return ,$names
}

function Get-UabsForgePackSkillNames {
  # The skills the installed Forge ships in its pack. Forge owns that list, so the
  # bundle reads it at install time instead of keeping a copy that goes stale.
  $declared = Get-UabsForgePackManifestSkills
  if ($declared) { return @($declared) }
  $root = $env:SKYRIM_FORGE_ROOT
  if (-not $root) { $root = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT', 'User') }
  if (-not $root) { return @() }
  $pack = Join-Path $root 'integrations\skyrim-pack\skills'
  if (-not (Test-Path -LiteralPath $pack -PathType Container)) { return @() }
  return @(Get-ChildItem -LiteralPath $pack -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') -PathType Leaf } | ForEach-Object Name)
}

function Get-UabsCompanionRecord {
  <# A verified archive listed in a companions.json index -- the one Full-Offline
     carries (written by TOOLS\Get-Companions.ps1 at release build) or the one kept
     beside verified downloads -- or $null. Listed bytes that differ are an error,
     never a silent substitute. #>
  param($Comp, [string]$Index, [string]$Source)
  if (-not (Test-Path -LiteralPath $Index -PathType Leaf)) { return $null }
  $row = @(([IO.File]::ReadAllText($Index) | ConvertFrom-Json).companions | Where-Object { $_.id -eq $Comp.id }) | Select-Object -First 1
  if (-not $row) { return $null }
  if ([string]$row.asset -notmatch '^[A-Za-z0-9._-]+\.zip$' -or [string]$row.sha256 -notmatch '^[0-9a-f]{64}$' -or [string]$row.version -notmatch '^\d+\.\d+\.\d+$') { throw "$Index row for $($Comp.id) is malformed." }
  $path = Join-Path (Split-Path -Parent $Index) $row.asset
  if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $row.sha256) { throw "$($row.asset) is missing or does not match $Index." }
  if ([version]$row.version -lt [version]$Comp.min_version) { throw "$($Comp.id) $($row.version) in $Index is older than the supported floor $($Comp.min_version)." }
  return [pscustomobject]@{ id = [string]$Comp.id; version = [string]$row.version; asset = [string]$row.asset; sha256 = [string]$row.sha256; path = $path; source = $Source }
}

function Save-UabsCompanionRecord {
  # Upsert one verified download into the index beside it, so a later offline run
  # can reuse it the way the old pinned digest allowed.
  param($Record, [string]$Index)
  $rows = @()
  if (Test-Path -LiteralPath $Index -PathType Leaf) {
    try { $rows = @(([IO.File]::ReadAllText($Index) | ConvertFrom-Json).companions | Where-Object { $_ -and $_.id -ne $Record.id }) } catch { $rows = @() }
  }
  $rows += [pscustomobject]@{ id = $Record.id; version = $Record.version; asset = $Record.asset; size = $Record.size; sha256 = $Record.sha256 }
  $json = [ordered]@{ schema = 1; companions = @($rows | Sort-Object id) } | ConvertTo-Json -Depth 5
  [IO.File]::WriteAllText($Index, $json, (New-Object Text.UTF8Encoding($false)))
}

function Resolve-UabsCompanionArchive {
  <# One decision for every companion installer. Online (default): the owner's latest
     release, falling back with a warning to the newest verified local copy (bundled
     or an earlier download) when GitHub cannot be reached. -Offline: local copies
     only. -PreferBundled: the Full-Offline copy when present. #>
  param($Comp, [string]$PackRoot, [string]$Downloads, [switch]$Offline, [switch]$PreferBundled)
  if ([string]$Comp.min_version -notmatch '^\d+\.\d+\.\d+$' -or -not ([string]$Comp.asset_template).Contains('{version}')) { throw "CATALOG.json $($Comp.id) needs min_version and asset_template." }
  $bundled = Get-UabsCompanionRecord -Comp $Comp -Index (Join-Path $PackRoot 'BUNDLED-TOOLS\offline\companions.json') -Source 'bundled'
  $cacheIndex = Join-Path $Downloads 'companions.json'
  $cached = $null
  try { $cached = Get-UabsCompanionRecord -Comp $Comp -Index $cacheIndex -Source 'verified earlier download' }
  catch { Write-UabsWarn ("Ignoring the download cache: " + $_.Exception.Message) }
  $local = @($bundled, $cached | Where-Object { $_ } | Sort-Object { [version]$_.version } -Descending) | Select-Object -First 1
  if ($PreferBundled -and $bundled) { return $bundled }
  if ($Offline) {
    if (-not $local) { throw "$($Comp.name) has no verified local copy; offline mode downloaded nothing." }
    return $local
  }
  try {
    New-Item -ItemType Directory -Force -Path $Downloads | Out-Null
    $latest = Get-UabsCompanionLatest -Comp $Comp -OutDir $Downloads
    Save-UabsCompanionRecord -Record $latest -Index $cacheIndex
    return $latest
  } catch {
    if (-not $local) { throw }
    Write-UabsWarn ("$($Comp.name): latest release check failed ($($_.Exception.Message)); using the $($local.source) $($local.version).")
    return $local
  }
}

function Expand-UabsZip {
  param([string]$Zip, [string]$Dest, [switch]$WipeDest)
  if ($WipeDest -and (Test-Path $Dest)) { Remove-Item -LiteralPath $Dest -Recurse -Force }
  New-Item -ItemType Directory -Force -Path $Dest | Out-Null
  # Expand-Archive refuses a zip under another extension (upstream ships *.skill).
  if ([IO.Path]::GetExtension($Zip) -ieq '.zip') { Expand-Archive -LiteralPath $Zip -DestinationPath $Dest -Force; return }
  $named = Join-Path ([IO.Path]::GetTempPath()) ('uabs-' + [guid]::NewGuid().ToString('N') + '.zip')
  try {
    Copy-Item -LiteralPath $Zip -Destination $named
    Expand-Archive -LiteralPath $named -DestinationPath $Dest -Force
  } finally { Remove-Item -LiteralPath $named -Force -ErrorAction SilentlyContinue }
}

function Resolve-UabsSingleRoot {
  param([string]$Dest)
  $kids = @(Get-ChildItem -LiteralPath $Dest -Force | Where-Object { $_.Name -ne '__MACOSX' })
  if ($kids.Count -eq 1 -and $kids[0].PSIsContainer) { return $kids[0].FullName }
  return $Dest
}

function Find-UabsFileUnder {
  param([string]$Root, [string]$Name, [int]$Depth = 6)
  if (-not (Test-Path $Root)) { return $null }
  $hit = Get-ChildItem -LiteralPath $Root -Filter $Name -Recurse -Depth $Depth -File -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($hit) { return $hit.FullName }
  return $null
}

function Test-UabsDotNetRuntime([string]$Pattern) {
  try {
    $r = & dotnet --list-runtimes 2>$null
    return [bool]($r | Where-Object { $_ -match $Pattern })
  } catch { return $false }
}

function Install-UabsWinget([string[]]$Ids) {
  $winget = Get-Command winget -ErrorAction SilentlyContinue
  if (-not $winget) { Write-UabsWarn 'winget not available'; return $false }
  foreach ($id in $Ids) {
    Write-UabsStep ("winget install " + $id)
    & winget install --id $id -e --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host
    if ($LASTEXITCODE -ne 0) {
      Write-UabsBad ("winget failed for " + $id + " exit=" + $LASTEXITCODE)
      return $false
    }
  }
  return $true
}

function Test-UabsFileLocked([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
  try {
    $fs = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    $fs.Close()
    return $false
  } catch {
    return $true
  }
}

function Stop-UabsProcessUsingExecutable([string]$Path) {
  if (-not $Path) { return 0 }
  $wanted = [IO.Path]::GetFullPath($Path)
  $stopped = 0
  foreach ($proc in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
    if (-not $proc.ExecutablePath) { continue }
    if (-not [string]::Equals([IO.Path]::GetFullPath($proc.ExecutablePath), $wanted, [StringComparison]::OrdinalIgnoreCase)) { continue }
    Stop-Process -Id $proc.ProcessId -Force -ErrorAction Stop
    $stopped++
  }
  if ($stopped) {
    for ($i = 0; $i -lt 20 -and (Test-UabsFileLocked $wanted); $i++) { Start-Sleep -Milliseconds 250 }
  }
  return $stopped
}

function Find-UabsCodebaseMemoryExe {
  $cands = @()
  if ($env:CODEBASE_MEMORY_MCP) { $cands += $env:CODEBASE_MEMORY_MCP }
  $u = [Environment]::GetEnvironmentVariable('CODEBASE_MEMORY_MCP', 'User')
  if ($u) { $cands += $u }
  $cands += (Join-Path $env:LOCALAPPDATA 'Programs\codebase-memory-mcp\codebase-memory-mcp.exe')
  $cands += (Join-Path $env:USERPROFILE '.local\bin\codebase-memory-mcp.exe')
  foreach ($c in $cands) {
    if ($c -and (Test-Path -LiteralPath $c -PathType Leaf)) {
      return (Resolve-Path -LiteralPath $c).Path
    }
  }
  return $null
}

function Get-UabsSkyrimToolDirectories {
  # Compatibility metadata only; specialist scanning belongs to Skyrim Forge.
  $roots=@()
  foreach ($scope in @('Process','User')) {
    $hints=[Environment]::GetEnvironmentVariable('UABS_TOOL_ROOTS',$scope)
    if ($hints) { $roots+=@($hints -split ';') }
    $forge=[Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT',$scope)
    if ($forge) { $roots+=Split-Path -Parent $forge }
  }
  return @($roots | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } | Select-Object -Unique)
}

function Remove-UabsRetiredUserEnv {
  <# Drop user variables of tools the bundle retired, but only when they still
     point inside the bundle-owned state root. Folders are never deleted here;
     Clean-StaleState.ps1 previews and removes them. Returns the names cleared. #>
  param([string]$StateRoot = (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle'))
  $cleared = @()
  foreach ($name in @('SPOOKY_AUTOMOD_ROOT')) {
    $value = [Environment]::GetEnvironmentVariable($name, 'User')
    if ($value -and (Test-UabsPathWithin -Path $value -Root $StateRoot)) {
      [Environment]::SetEnvironmentVariable($name, $null, 'User')
      Remove-Item -LiteralPath ('Env:' + $name) -ErrorAction SilentlyContinue
      $cleared += $name
    }
  }
  return $cleared
}

function Get-UabsTomlNamePattern([string]$Name) {
  <# Matches one TOML key however it is quoted: x, "x" and 'x' are the same name,
     and a file with two spellings of one table does not load. #>
  $n = [regex]::Escape($Name)
  return '(?:' + $n + '|"' + $n + '"|''' + $n + ''')'
}

function Test-UabsTomlServerRow {
  <# Is the server written as a row: `docs = { .. }` or `docs.command = ..` in [mcp_servers],
     or `mcp_servers.docs.command = ..` or `mcp_servers = { .. }` above every table? #>
  param([string]$Text, [string]$Section, [string]$Id)
  $next = '(?=^' + (Get-UabsTomlHeaderPattern) + '|\z)'
  $id_ = Get-UabsTomlNamePattern $Id; $table = Get-UabsTomlNamePattern $Section
  $rows = [regex]::Match($Text, '(?ms)^[ \t]*\[' + $table + '\][ \t]*(?:#[^\r\n]*)?\r?\n(?<body>.*?)' + $next).Groups['body'].Value
  if ($rows -cmatch ('(?m)^[ \t]*' + $id_ + '[ \t]*[.=]')) { return $true }
  return [regex]::Match($Text, '(?ms)\A.*?' + $next).Value -cmatch ('(?m)^[ \t]*' + $table + '[ \t]*(?:=|\.[ \t]*' + $id_ + '[ \t]*[.=])')
}

function Get-UabsTomlValuePattern {
  <# One value of { a = 1, b = "x", c = [1, 2] }: a text, a list without another list in it, or a plain word or number. #>
  $string = Get-UabsTomlStringPattern
  return '(?:' + $string + '|\[(?:' + $string + '|[^\[\]"''])*\]|[^\s,{}\[\]"'']+)'
}

function Get-UabsTomlHeaderPattern {
  <# One line that opens a table, however its names are quoted; use it after ^ in
     (?m). A row of a nested array starts with [ too and is not one: a comma ends it
     or comes next, or the bracket that closes the array does. #>
  $key = '(?:"(?:[^"\\\r\n]|\\[^\r\n])*"|''[^''\r\n]*''|[\w-]+)'
  return '[ \t]*\[\[?[ \t]*' + $key + '(?:[ \t]*\.[ \t]*' + $key + ')*[ \t]*\]\]?[ \t]*(?:#[^\r\n]*)?(?=\r?$)(?!(?>(?:\s+|#[^\r\n]*)*)[\],])'
}

function Get-UabsTomlNotePattern {
  <# The comment lines right above a table, from the first one on; matches nothing
     where there are none. Needs (?m). Starting at the first line only keeps a long
     run of comments from being read again for each of its lines. #>
  return '(?<!^[ \t]*#[^\r\n]*\r?\n)(?<note>(?>(?:^[ \t]*#[^\r\n]*\r?\n)*))'
}

function Get-UabsTomlServerPattern([string]$Section) {
  <# Every [section.name] table and sub-table with the comments above it, up to the
     comments above the next table. #>
  $note = Get-UabsTomlNotePattern
  return '(?ms)' + $note + '^[ \t]*\[' + [regex]::Escape($Section) + '\.(?<name>"[^"\r\n]+"|''[^''\r\n]+''|[^\].]+)(?<sub>\.(?:"[^"\r\n]*"|''[^''\r\n]*''|[^\[\]"''\r\n])+)?\].*?(?=' + $note + '^' + (Get-UabsTomlHeaderPattern) + '|\z)'
}

function Get-UabsTomlStringPattern {
  # A text in triple quotes may end in one or two quotes of its own.
  return '(?:"""(?>[^"\\]|\\(?s:.)|"(?!""))*"{3,5}|''{3}(?>[^'']|''(?!''''))*''{3,5}|"(?:[^"\\\r\n]|\\[^\r\n])*"|''[^''\r\n]*'')'
}

function Protect-UabsTomlText([string]$Text) {
  <# The text with every string that runs over several lines as a one-line stand-in.
     Lines of such a string can look like a comment, a row or a table, and the writers
     read line by line. Restore-UabsTomlText puts the strings back. A header with
     blanks in it, [ a . b ], loses them: it is the same table as [a.b]. So does
     ["mcp_servers".b] its quotes. #>
  $parts = New-Object 'Collections.Generic.List[string]'
  $mark = 'uabs-lines-' + [guid]::NewGuid().ToString('N') + '-'
  if ($Text -match '"""|''{3}') {
    $out = New-Object Text.StringBuilder
    $at = 0
    foreach ($m in [regex]::Matches($Text, (Get-UabsTomlStringPattern) + '|#[^\r\n]*')) {
      if (-not $m.Value.Contains("`n")) { continue }
      [void]$out.Append($Text.Substring($at, $m.Index - $at) + '"' + $mark + $parts.Count + '"')
      $parts.Add($m.Value)
      $at = $m.Index + $m.Length
    }
    $Text = $out.ToString() + $Text.Substring($at)
  }
  if ($Text -match '(?m)^[ \t]*\[\[?(?:[ \t]|[^\r\n#]*?(?:[ \t][.\]]|\.[ \t]))') {
    $string = Get-UabsTomlStringPattern
    $Text = [regex]::Replace($Text, '(?m)^' + (Get-UabsTomlHeaderPattern), {
      param($m)
      $head = [regex]::Match($m.Value, '\A([ \t]*)(\[\[?(?:' + $string + '|[^\]"''])*\]\]?)')
      $head.Groups[1].Value + [regex]::Replace($head.Groups[2].Value, '(' + $string + ')|[ \t]+', '$1') + $m.Value.Substring($head.Length)
    })
  }
  # The header pattern keeps a list entry that looks the same, [ "mcp_servers" ], as it is.
  $Text = $Text -creplace ('(?m)^(?=[ \t]*\[\[?["'']mcp_servers["''][.\]])(?=' + (Get-UabsTomlHeaderPattern) + ')([ \t]*\[\[?)(["''])mcp_servers\2'), '$1mcp_servers'
  return [pscustomobject]@{ Text = $Text; Mark = $mark; Parts = $parts }
}

function Restore-UabsTomlText([string]$Text, $Held) {
  if (-not $Held.Parts.Count) { return $Text }
  return [regex]::Replace($Text, '"' + $Held.Mark + '(\d+)"', { param($m) $Held.Parts[[int]$m.Groups[1].Value] })
}

function Remove-UabsTomlComments([string]$Text) {
  return [regex]::Replace($Text, '(?<keep>' + (Get-UabsTomlStringPattern) + ')|#[^\r\n]*', '${keep}')
}

function Get-UabsTomlRowPattern([string]$Key) {
  <# The row of one table that sets a key (a pattern), with its value as v: a string,
     a list or { .. } that may run over several lines, or a plain word. Needs (?m). #>
  $string = Get-UabsTomlStringPattern
  $nested = '(?!)'
  foreach ($level in 1..3) {
    $inside = '(?>(?:' + $string + '|#[^\r\n]*|' + $nested + '|[^\[\]{}"''#])*)'
    $nested = '\[' + $inside + '\]|\{' + $inside + '\}'
  }
  return '^[ \t]*["'']?' + $Key + '["'']?[ \t]*=[ \t]*(?<v>' + $nested + '|' + $string + '|[^\s#]+)'
}

function Get-UabsTomlText([string]$Value) {
  <# What a TOML string says, with / for \, so two spellings of one path are equal. #>
  if ($Value -match '(?s)\A("""|''{3}|"|'')(?<says>.*)\1\z') {
    $Value = $Matches['says']
    if ($Matches[1][0] -eq '"') { $Value = $Value -replace '\\"', '"' -replace '\\\\', '\' }
  }
  return $Value.Replace('\', '/').Trim()
}

function Set-UabsTomlRow([string]$Body, [string]$Key, [string]$Value, [string]$NewLine, [switch]$IfMissing) {
  <# The rows of one table with key = value in them. The value changes where the
     key stands, a comment behind it stays; a key that is not there comes after the
     last row, before the comments that lead over to the next table. #>
  $row = [regex]::Match($Body, '(?m)' + (Get-UabsTomlRowPattern ([regex]::Escape($Key))))
  if (-not $row.Success) {
    $end = Get-UabsTomlRowsEnd $Body
    $after = $Body.Substring($end)
    return $Body.Substring(0, $end) + $(if ($end) { $NewLine }) + $Key + ' = ' + $Value + $(if ($after -notmatch '^\r?\n') { $NewLine }) + $after
  }
  if ($IfMissing) { return $Body }
  $v = $row.Groups['v']
  return $Body.Substring(0, $v.Index) + $Value + $Body.Substring($v.Index + $v.Length)
}

function Get-UabsTomlRowsEnd([string]$Text) {
  <# Where the last line ends that is neither blank nor a comment. #>
  $end = 0
  foreach ($line in [regex]::Matches($Text, '(?m)^[ \t]*[^\s#][^\r\n]*')) { $end = $line.Index + $line.Length }
  return $end
}

function Get-UabsShippedLaunches($Server) {
  <# Every launch the bundle has written for this server: `shipped_launches` in PROFILES.json, or the
     definition's own `match`. Nothing for a server the bundle does not ship. #>
  if ($Server['match']) { return @($Server['match']) }
  if (-not $script:UabsShippedLaunches) {
    $table = New-Object 'System.Collections.Generic.Dictionary[string,object]'
    $data = [IO.File]::ReadAllText((Join-Path (Get-UabsPackRoot) 'BUNDLED-TOOLS\PROFILES.json')) | ConvertFrom-Json
    foreach ($row in @($data.shipped_launches.servers)) { foreach ($id in @($row.ids)) { $table[[string]$id] = @($row.launches | ForEach-Object { [string]$_ }) } }
    $script:UabsShippedLaunches = $table
  }
  if ($Server['id'] -and $script:UabsShippedLaunches.ContainsKey([string]$Server['id'])) { return @($script:UabsShippedLaunches[[string]$Server['id']]) }
  return @()
}

function Get-UabsLocalPackageLaunch {
  <# How to start an npm MCP server from the copy TOOLS\pinned_mcp.py installed, or $null when
     there is none (offline install, no Node): the caller then writes the npx launch. #>
  param($Component)
  if (-not $Component -or -not $Component.local_entry -or -not (Get-Command node -ErrorAction SilentlyContinue)) { return $null }
  $file = [IO.Path]::Combine((Get-UabsStateRoot), 'mcp-servers', [string]$Component.id, [string]$Component.version, ([string]$Component.local_entry -replace '/', '\'))
  if (-not [IO.File]::Exists($file)) { return $null }
  return @{ command = 'node'; args = @($file) }
}

function Test-UabsBundleLaunch {
  <# Did the bundle write the entry with this launch (see Get-UabsEntryLaunch)?
     An entry that names nothing to start is damaged, not someone's choice. #>
  param($Server, [string]$Launch)
  $known = @(Get-UabsShippedLaunches $Server)
  if (-not $known.Count -or -not $Launch.Trim()) { return $true }
  $said = $Launch -replace '[\\/]+', '/'
  return [bool]@($known | Where-Object { [regex]::IsMatch($said, '\A(?:' + $_ + ')\z', 'IgnoreCase, CultureInvariant') }).Count
}

# The entries this run left to the user, as "provider|id". A caller that records what the
# bundle registered clears it first and asks Select-UabsBundleServers afterwards.
$script:UabsKeptEntries = @{}

function Write-UabsOwnEntryKept([string]$Provider, [string]$Id) {
  $script:UabsKeptEntries["$Provider|$Id"] = $true
  Write-Host ("{0,-7} {1} starts something else than the bundle's server, so it is yours and stays as it is" -f $Provider, $Id) -ForegroundColor Yellow
}

function Update-UabsGrokMcpBlock {
  param(
    [string]$Name,
    [string]$Command,
    [string[]]$ArgList = @(),
    [hashtable]$EnvMap = $null,
    [int]$Startup = 90,
    [int]$Tool = 6000,
    [switch]$SkipIfPresent,
    # Codex uses the same [mcp_servers.<name>] TOML shape as Grok, so the same
    # writer serves both. Defaults to ~/.grok/config.toml.
    [string]$ConfigPath = $null
  )
  if ($ConfigPath) {
    $configPath = $ConfigPath
    $grokDir = Split-Path $configPath -Parent
  } else {
    $grokDir = Join-Path $env:USERPROFILE '.grok'
    $configPath = Join-Path $grokDir 'config.toml'
  }
  New-Item -ItemType Directory -Force -Path $grokDir | Out-Null
  $content = ''
  if (Test-Path -LiteralPath $configPath) {
    $content = [IO.File]::ReadAllText($configPath)
  }
  $held = Protect-UabsTomlText $content
  $content = $held.Text

  $string = Get-UabsTomlStringPattern
  $note = Get-UabsTomlNotePattern
  $tableHead = '(?ms)^[ \t]*\[mcp_servers\.' + (Get-UabsTomlNamePattern $Name)
  $tableEnd = '\][ \t]*(?:#[^\r\n]*)?(?:\r?\n|\z)(?<body>.*?)(?=' + $note + '^' + (Get-UabsTomlHeaderPattern) + '|\z)'
  $envHead = $tableHead + '\.' + (Get-UabsTomlNamePattern 'env')
  $inlineEnv = '(?m)^[ \t]*env[ \t]*=[ \t]*\{(?<v>(?>(?:' + $string + '|[^}"''])*))\}[ \t]*(?<says>[^\r\n]*)(?:\r?\n|\z)'
  $pairs = '(?<k>"[^"]*"|''[^'']*''|[\w-]+)[ \t]*=[ \t]*(?<v>' + (Get-UabsTomlValuePattern) + ')'
  $dotted = '(?m)^[ \t]*env[ \t]*\.[ \t]*(?<row>[^\r\n]*)(?:\r?\n|\z)'
  $block = [regex]::Match([string]$content, $tableHead + $tableEnd)
  $body = $block.Groups['body'].Value

  # The variables that are not there yet with the wanted value.
  $has = New-Object 'Collections.Generic.Dictionary[string,string]'
  $rows = [regex]::Match([string]$content, $envHead + $tableEnd).Groups['body'].Value + "`n" + [regex]::Match($body, $inlineEnv).Groups['v'].Value
  foreach ($row in [regex]::Matches($body, $dotted)) { $rows += "`n" + $row.Groups['row'].Value }
  foreach ($pair in [regex]::Matches($rows, '#[^\r\n]*|' + $pairs)) {
    if ($pair.Groups['k'].Success) { $has[$pair.Groups['k'].Value.Trim([char[]]@('"', "'"))] = Get-UabsTomlText (Restore-UabsTomlText $pair.Groups['v'].Value $held) }
  }
  $vars = [ordered]@{}
  if ($EnvMap) {
    foreach ($k in $EnvMap.Keys) {
      $v = [string]$EnvMap[$k]
      if ($v -match '^%(.+)%$') {
        $en = $Matches[1]
        $ev = [Environment]::GetEnvironmentVariable($en, 'User')
        if (-not $ev) { $ev = [Environment]::GetEnvironmentVariable($en, 'Process') }
        if ($ev) { $v = $ev } elseif ($has.ContainsKey($k)) { continue }  # a placeholder never replaces a value
      }
      $v = $v.Replace('\', '/')
      if (-not $has.ContainsKey($k) -or $has[$k] -cne $v.Trim()) { $vars[$k] = '"' + $v.Replace('"', '\"') + '"' }
    }
  }

  $same = $false
  if ($SkipIfPresent -and $block.Success) {
    # Every npx server shares one command, so the arguments count too: with the
    # command alone a drifted pin survived every upgrade.
    $hasCommand = Restore-UabsTomlText ([regex]::Match($body, '(?m)' + (Get-UabsTomlRowPattern 'command')).Groups['v'].Value) $held
    $hasArgs = [regex]::Match($body, '(?m)' + (Get-UabsTomlRowPattern 'args')).Groups['v'].Value
    $was = @([regex]::Matches($hasArgs, '#[^\r\n]*|' + $string) | Where-Object { -not $_.Value.StartsWith('#') } | ForEach-Object { Get-UabsTomlText (Restore-UabsTomlText $_.Value $held) })
    $url = Restore-UabsTomlText ([regex]::Match($body, '(?m)' + (Get-UabsTomlRowPattern 'url')).Groups['v'].Value) $held
    $launch = @(@($hasCommand, $url) | Where-Object { $_ } | ForEach-Object { Get-UabsTomlText $_ }) + $was
    if (-not (Test-UabsBundleLaunch -Server @{ id = $Name } -Launch ($launch -join "`n"))) {
      Write-UabsOwnEntryKept $(if ($ConfigPath) { 'Codex' } else { 'Grok' }) $Name
      return
    }
    $want = @($ArgList | ForEach-Object { $_.Replace('\', '/').Trim() })
    $sameCommand = (Get-UabsTomlText $hasCommand) -ieq $Command.Replace('\', '/').Trim()
    $same = $sameCommand -and (($was -join ([char]31)) -ieq ($want -join ([char]31)))
    if ($same -and -not $vars.Count) {
      Write-UabsOk ('Grok MCP unchanged (already correct): ' + $Name)
      return
    }
    if ($sameCommand -and -not $same) { Write-UabsWarn ('Grok MCP args drifted, rewriting: ' + $Name + '  was [' + ($was -join ' ') + ']') }
  }

  if (Test-UabsTomlServerRow -Text ([string]$content) -Section 'mcp_servers' -Id $Name) {
    # A table of the same name beside `docs = { .. }` would keep the whole file from loading.
    Write-UabsWarn ('MCP server written as a row, not as a table, left as it is: ' + $Name)
    return
  }

  if (Test-Path -LiteralPath $configPath) {
    $ts = Get-Date -Format 'yyyyMMdd-HHmmss'
    $bak = $configPath + '.before-uabs-' + $Name + '-' + $ts + '.bak'
    Copy-Item -LiteralPath $configPath -Destination $bak -Force
  }

  # Only the rows below change, where they stand. Comments, variables, the switch
  # and every other setting are the user's, and so is the rest of the file.
  $nl = if ($content -and -not $content.Contains("`r`n")) { "`n" } else { "`r`n" }
  if (-not $block.Success) {
    $content = ([string]$content).TrimEnd()
    $content += $(if ($content) { $nl + $nl }) + '[mcp_servers.' + $Name + ']' + $nl
    $block = [regex]::Match($content, $tableHead + $tableEnd)
  }
  # A table written twice, or web settings beside a command: Codex does not start with
  # either. The first table stays, and the web settings go with the url.
  $web = '["'']?(?:url|auth|(?:env_)?http_headers|http_headers_helper(?:_env_vars)?|headers|bearer_token(?:_env_var)?|oauth(?:_resource)?|scopes|type|transport)["'']?'
  $wasUrl = $block.Groups['body'].Value -match '(?m)^[ \t]*["'']?url["'']?[ \t]*='
  $seen = New-Object 'Collections.Generic.HashSet[string]'
  $drop = @([regex]::Matches($content, $tableHead + '(?<sub>(?:[ \t]*\.(?:' + $string + '|[^\]"''\r\n])+)?)' + $tableEnd) | Where-Object {
      $sub = @([regex]::Matches($_.Groups['sub'].Value, $string + '|[\w-]+') | ForEach-Object { $_.Value.Trim([char[]]@('"', "'")) })
      -not $seen.Add($sub -join ([char]31)) -or ($wasUrl -and $sub.Count -and $sub[0] -match ('^' + $web + '$')) })
  for ($k = $drop.Count - 1; $k -ge 0; $k--) {
    # The comments behind its last row belong to what follows.
    $end = Get-UabsTomlRowsEnd $drop[$k].Value
    $content = $content.Remove($drop[$k].Index, $end + [regex]::Match($drop[$k].Value.Substring($end), '^\r?\n').Length)
  }
  if ($content -match '(?m)^[ \t]*\[[^\r\n]*\][ \t]*(?:#[^\r\n]*)?\z') { $content += $nl }  # a header that ends the file
  $block = [regex]::Match($content, $tableHead + $tableEnd)
  $body = $block.Groups['body'].Value
  if (-not $same) {
    if ($wasUrl) { $body = [regex]::Replace($body, '(?m)' + (Get-UabsTomlRowPattern ($web + '(?:[ \t]*\.[^=\r\n]*)?')) + '[^\r\n]*(?:\r?\n|\z)', '') }
    $body = Set-UabsTomlRow $body 'command' ('"' + $Command.Replace('\', '/').Replace('"', '\"') + '"') $nl
    $body = Set-UabsTomlRow $body 'args' ('[' + (@($ArgList | ForEach-Object { '"' + $_.Replace('\', '/').Replace('"', '\"') + '"' }) -join ', ') + ']') $nl
    $body = Set-UabsTomlRow $body 'enabled' 'true' $nl -IfMissing
    if ($body -notmatch '(?m)^[ \t]*startup_timeout_ms[ \t]*=') { $body = Set-UabsTomlRow $body 'startup_timeout_sec' ([string]$Startup) $nl -IfMissing }
    $body = Set-UabsTomlRow $body 'tool_timeout_sec' ([string]$Tool) $nl -IfMissing
  }
  if ($vars.Count -and -not [regex]::IsMatch($content, $envHead + $tableEnd)) {
    # env = { A = "1" } and env.A = "1" become rows of the table that holds the new ones.
    $rows = ''
    $inline = [regex]::Match($body, $inlineEnv)
    if ($inline.Groups['says'].Length) { $rows = $inline.Groups['says'].Value + $nl }
    foreach ($pair in [regex]::Matches($inline.Groups['v'].Value, $pairs)) { $rows += $pair.Groups['k'].Value + ' = ' + $pair.Groups['v'].Value + $nl }
    if ($inline.Success) { $body = $body.Remove($inline.Index, $inline.Length) }
    foreach ($row in [regex]::Matches($body, $dotted)) { $rows += $row.Groups['row'].Value + $nl }
    $body = [regex]::Replace($body, $dotted, '')
    $end = Get-UabsTomlRowsEnd $body
    $body = $body.Substring(0, $end) + $nl + $nl + '[mcp_servers.' + $Name + '.env]' + $nl + $rows + [regex]::Replace($body.Substring($end), '\A\r?\n', '')
  }
  $g = $block.Groups['body']
  $new = $content.Substring(0, $g.Index) + $body + $content.Substring($g.Index + $g.Length)
  if ($vars.Count) {
    $g = [regex]::Match($new, $envHead + $tableEnd).Groups['body']
    $body = $g.Value
    foreach ($k in $vars.Keys) { $body = Set-UabsTomlRow $body $k $vars[$k] $nl }
    $new = $new.Substring(0, $g.Index) + $body + $new.Substring($g.Index + $g.Length)
  }
  $enc = New-Object System.Text.UTF8Encoding($false)
  [IO.File]::WriteAllText($configPath, (Restore-UabsTomlText $new $held), $enc)
  Write-UabsOk ('Grok MCP: ' + $Name)
}

function Copy-UabsRobo([string]$From, [string]$To, [switch]$MirrorExceptGit) {
  # -MirrorExceptGit also removes what the source no longer has, but never the
  # target's own .git folder.
  New-Item -ItemType Directory -Force -Path $To | Out-Null
  $scope = if ($MirrorExceptGit) { @('/MIR', '/XD', '.git') } else { @('/E') }
  $clock = [Diagnostics.Stopwatch]::StartNew()
  & robocopy $From $To $scope /COPY:DAT /R:1 /W:1 /NFL /NDL /NJH /NJS /MT:16 | Out-Null
  $code = $LASTEXITCODE
  Add-UabsCallTime -Exe 'robocopy' -CmdArgs @($From, $To) -Clock $clock
  if ($code -ge 8) {
    throw ('robocopy failed exit=' + $code + ' from=' + $From + ' to=' + $To)
  }
}

function Sync-UabsOptionalSkills {
  <# Opt-in skills never join the default index. Install one only when
     requested; afterwards refresh it only where the user already has it,
     backing up a changed copy first. Returns the names it wrote. #>
  param([string]$SourceRoot, [string]$SkillsDir, [string]$Provider, [string[]]$Requested = @())
  $written = @()
  $requires = $null
  $requiresPath = Join-Path $SourceRoot 'REQUIRES.json'
  if (Test-Path -LiteralPath $requiresPath -PathType Leaf) { $requires = ([IO.File]::ReadAllText($requiresPath) | ConvertFrom-Json).skills }
  foreach ($opt in @(Get-ChildItem -LiteralPath $SourceRoot -Directory -ErrorAction SilentlyContinue)) {
    $target = Join-Path $SkillsDir $opt.Name
    $present = Test-Path -LiteralPath (Join-Path $target 'SKILL.md') -PathType Leaf
    $need = if ($requires) { $requires.PSObject.Properties[$opt.Name] } else { $null }
    if ($present -and $need -and $Requested -notcontains $opt.Name) {
      # A copy left by an earlier default install advertises a tool this machine lacks.
      $haveTool = @($need.Value.commands | Where-Object { $_ -and (Get-Command $_ -ErrorAction SilentlyContinue) }).Count -gt 0 -or
                  @($need.Value.paths | Where-Object { $_ -and (Test-Path -LiteralPath ([Environment]::ExpandEnvironmentVariables($_)) -PathType Leaf) }).Count -gt 0
      if (-not $haveTool) {
        Copy-UabsRobo -From $target -To (Join-Path (Get-UabsStateRoot) ('backups\optional-skill-' + $Provider + '-' + $opt.Name + '-' + [guid]::NewGuid().ToString('N')))
        Remove-Item -LiteralPath $target -Recurse -Force
        Write-UabsOk ("${Provider}: optional skill " + $opt.Name + ' removed (its tool is not installed; backed up)')
        continue
      }
    }
    if (-not $present -and $Requested -notcontains $opt.Name) { continue }
    if ($present -and (Get-UabsTreeDigest $target -Ordinal) -ceq (Get-UabsTreeDigest $opt.FullName -Ordinal)) { continue }
    if ($present) { Copy-UabsRobo -From $target -To (Join-Path (Get-UabsStateRoot) ('backups\optional-skill-' + $Provider + '-' + $opt.Name + '-' + [guid]::NewGuid().ToString('N'))) }
    Copy-UabsRobo -From $opt.FullName -To $target
    Write-UabsOk ("${Provider}: optional skill " + $opt.Name + $(if ($present) { ' refreshed' } else { ' installed' }))
    $written += $opt.Name
  }
  return $written
}

function Get-UabsPackCatalog([string]$PackRoot) {
  $path = Join-Path $PackRoot 'BUNDLED-TOOLS\PACKS.json'
  if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
  $doc = [IO.File]::ReadAllText($path) | ConvertFrom-Json
  if ($doc.schema -ne 1 -or -not $doc.packs) { throw ('Invalid pack catalog: ' + $path) }
  # The installed Forge's PACK.json is the source of the Skyrim pack's skills; the
  # list in PACKS.json only stands in when no Forge (or no readable PACK.json) is here.
  $declared = Get-UabsForgePackManifestSkills
  foreach ($prop in @($doc.packs.PSObject.Properties)) {
    if ($declared -and $prop.Value.owner -eq 'skyrim-forge') {
      $prop.Value.skills = @($declared)
      $prop.Value | Add-Member -NotePropertyName skills_from -NotePropertyValue 'installed Forge PACK.json' -Force
    }
  }
  return $doc
}

function Find-UabsPackEvidence {
  <# Signs on this machine that a pack's subject is installed or used. Read-only.
     Roots are parameters so tests can point detection at fixtures. #>
  param(
    $Detect,
    [string[]]$SteamLibraries,
    [string]$DocumentsRoot = [Environment]::GetFolderPath('MyDocuments'),
    [string]$AppDataRoot = $env:APPDATA,
    [switch]$SkipRegistry
  )
  $found = New-Object System.Collections.Generic.List[string]
  if (-not $Detect) { return @() }
  foreach ($relative in @($Detect.local_state_files)) {
    if ($relative -and (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA $relative) -PathType Leaf)) { $found.Add('registered companion '+$relative) }
  }
  if ($null -eq $SteamLibraries) {
    $SteamLibraries = @()
    $steam = $null
    if (-not $SkipRegistry) {
      try { $steam = (Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -Name SteamPath -ErrorAction Stop).SteamPath } catch { $steam = $null }
    }
    if ($steam) {
      $steam = $steam.Replace('/', '\')
      $SteamLibraries += $steam
      $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
      if (Test-Path -LiteralPath $vdf -PathType Leaf) {
        foreach ($m in [regex]::Matches([IO.File]::ReadAllText($vdf), '"path"\s+"([^"]+)"')) {
          $SteamLibraries += $m.Groups[1].Value.Replace('\\', '\')
        }
      }
    }
  }
  foreach ($lib in @($SteamLibraries | Where-Object { $_ } | Select-Object -Unique)) {
    foreach ($id in @($Detect.steam_appids)) {
      if (Test-Path -LiteralPath (Join-Path $lib ('steamapps\appmanifest_' + $id + '.acf')) -PathType Leaf) { $found.Add('steam app ' + $id) }
    }
  }
  if ($DocumentsRoot) {
    foreach ($name in @($Detect.my_games)) {
      if ($name -and (Test-Path -LiteralPath (Join-Path $DocumentsRoot ('My Games\' + $name)) -PathType Container)) { $found.Add('My Games\' + $name) }
    }
  }
  if ($AppDataRoot) {
    foreach ($game in @($Detect.vortex_games)) {
      if ($game -and (Test-Path -LiteralPath (Join-Path $AppDataRoot ('Vortex\' + $game)) -PathType Container)) { $found.Add('Vortex ' + $game) }
    }
  }
  foreach ($var in @($Detect.env)) {
    if (-not $var) { continue }
    $value = [Environment]::GetEnvironmentVariable($var, 'Process')
    if (-not $value -and -not $SkipRegistry) { $value = [Environment]::GetEnvironmentVariable($var, 'User') }
    if ($value -and (Test-Path -LiteralPath $value)) { $found.Add($var) }
  }
  if ($Detect.gog_game_name -and -not $SkipRegistry) {
    foreach ($key in @(Get-ChildItem -Path 'HKLM:\SOFTWARE\WOW6432Node\GOG.com\Games' -ErrorAction SilentlyContinue)) {
      $name = $null
      try { $name = (Get-ItemProperty -LiteralPath $key.PSPath -Name gameName -ErrorAction Stop).gameName } catch { $name = $null }
      if ($name -and $name -like ('*' + $Detect.gog_game_name + '*')) { $found.Add('GOG ' + $name) }
    }
  }
  return @($found | Select-Object -Unique)
}

function Resolve-UabsPackSelection {
  <# Decide which packs install. Precedence: -ExcludePacks, -Packs, a choice
     remembered from an earlier explicit run, then the catalog's detection policy.
     Opt-in packs stay off even when their game or tools are detected. #>
  param(
    [string]$PackRoot,
    [string[]]$Requested = @(),
    [string[]]$Excluded = @(),
    [string]$StatePath = (Join-Path (Get-UabsStateRoot) 'packs.json'),
    [hashtable]$EvidenceArgs = @{}
  )
  $catalog = Get-UabsPackCatalog -PackRoot $PackRoot
  $result = [ordered]@{ Enabled=@(); Disabled=@(); Reasons=[ordered]@{}; ExcludedSkills=@(); DisabledComponents=@(); Catalog=$catalog }
  if (-not $catalog) { return [pscustomobject]$result }
  $names = @($catalog.packs.PSObject.Properties.Name)
  foreach ($n in @($Requested) + @($Excluded)) {
    if ($n -and $names -notcontains $n) { throw ("Unknown pack '" + $n + "'. Available: " + ($names -join ', ')) }
  }
  $remembered = @{}
  if (Test-Path -LiteralPath $StatePath -PathType Leaf) {
    try {
      $doc = [IO.File]::ReadAllText($StatePath) | ConvertFrom-Json
      foreach ($p in @($doc.packs.PSObject.Properties)) { $remembered[$p.Name] = [bool]$p.Value.enabled }
    } catch { Write-UabsWarn ('pack choices unreadable; using catalog defaults: ' + $_.Exception.Message) }
  }
  $changed = $false
  foreach ($name in $names) {
    $pack = $catalog.packs.$name
    if ($Excluded -contains $name) { $on = $false; $why = 'excluded (-ExcludePacks)'; if ($remembered[$name] -ne $false) { $remembered[$name] = $false; $changed = $true } }
    elseif ($Requested -contains $name) { $on = $true; $why = 'requested (-Packs)'; if ($remembered[$name] -ne $true) { $remembered[$name] = $true; $changed = $true } }
    elseif ($remembered.ContainsKey($name)) { $on = $remembered[$name]; $why = 'your earlier choice' }
    elseif ($pack.auto_detect -eq $false) { $on = $false; $why = 'optional; enable explicitly with -Packs ' + $name }
    else {
      $evidence = @(Find-UabsPackEvidence -Detect $pack.detect @EvidenceArgs)
      $on = $evidence.Count -gt 0
      $why = if ($on) { 'found ' + ($evidence -join ', ') } else { 'nothing found on this machine' }
    }
    $result.Reasons[$name] = $why
    if ($on) { $result.Enabled += $name } else {
      $result.Disabled += $name
      $result.ExcludedSkills += @($pack.skills)
      $result.DisabledComponents += @($pack.components)
    }
  }
  if ($changed) {
    $out = [ordered]@{ schema = 1; packs = [ordered]@{} }
    foreach ($k in @($remembered.Keys | Sort-Object)) { $out.packs[$k] = [ordered]@{ enabled = $remembered[$k] } }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $StatePath) | Out-Null
    [IO.File]::WriteAllText($StatePath, ($out | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding $false))
  }
  return [pscustomobject]$result
}

# ---------- Instruction block ledger ----------
# Installed instruction files carry no marker lines: the model would read them on
# every request. Which text is the bundle's is recorded instead in
# instruction-blocks.json in the state folder: per file, the ordered blocks the
# bundle wrote, each with its marker pair, a SHA-256 of its body and its first
# and last non-empty lines. The block writers keep working on the marked form:
# Read-UabsInstructionFile restores it from the ledger, the writer does its
# usual work, and Write-UabsInstructionFile records the blocks and strips the
# marker lines again before anything reaches the disk. Read-only consumers use
# Get-UabsInstructionText and never write.

function Get-UabsInstructionMarkerKind([string]$Line) {
  <# 'open', 'close' or '' for one line (no line terminator), with the marker
     name and, for an opener, the name of the closer it needs. #>
  $m = [regex]::Match($Line, '^[ \t]*<!-- (?<n>UABS-PROFILE|UABS-PREAMBLE|UABS-PREAMBLE-2|UABS-PACK:[a-z0-9-]+|agent-team:start|codex-agent-team:start|ULTIMATE-AI-STARTER-BUNDLE SOUL[^\r\n]*?) -->[ \t]*$')
  if ($m.Success) {
    $n = $m.Groups['n'].Value
    $close = if ($n -like 'ULTIMATE-AI-STARTER-BUNDLE SOUL*') { '/ULTIMATE-AI-STARTER-BUNDLE SOUL' } elseif ($n -like '*:start') { $n.Substring(0, $n.Length - 6) + ':end' } else { '/' + $n }
    return @('open', $n, $close)
  }
  $m = [regex]::Match($Line, '^[ \t]*<!-- (?<n>/UABS-PROFILE|/UABS-PREAMBLE|/UABS-PREAMBLE-2|/UABS-PACK:[a-z0-9-]+|agent-team:end|codex-agent-team:end|/ULTIMATE-AI-STARTER-BUNDLE SOUL) -->[ \t]*$')
  if ($m.Success) { return @('close', $m.Groups['n'].Value, '') }
  return @('', '', '')
}

function Get-UabsTextLines([string]$Text) {
  <# Lines as @(start, length, terminator); a lone CR stays line content. #>
  $lines = New-Object System.Collections.Generic.List[object]
  $pos = 0
  $n = $Text.Length
  while ($pos -lt $n) {
    $lf = $Text.IndexOf([char]10, $pos)
    if ($lf -lt 0) { $lines.Add(@($pos, ($n - $pos), '')); break }
    $end = $lf
    $term = "`n"
    if ($end -gt $pos -and $Text[$end - 1] -eq [char]13) { $end--; $term = "`r`n" }
    $lines.Add(@($pos, ($end - $pos), $term))
    $pos = $lf + 1
  }
  return ,$lines
}

function Get-UabsTextSha256([string]$Text) {
  $sha = [Security.Cryptography.SHA256]::Create()
  try { return ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($Text)))).Replace('-', '').ToLowerInvariant() } finally { $sha.Dispose() }
}

function Get-UabsInstructionPairs([string]$Text, $Lines) {
  <# Marker roles per line: 'o' opener, 'c' closer, 'x' a stray marker line
     (no partner, or nested inside another block), '' text. An opener pairs
     with the first matching closer after it, as the block regexes always did. #>
  $count = $Lines.Count
  $kind = New-Object 'object[]' $count
  for ($k = 0; $k -lt $count; $k++) {
    $l = $Lines[$k]
    $kind[$k] = if ($l[1] -gt 6 -and $Text.IndexOf('<!--', $l[0], $l[1], [StringComparison]::Ordinal) -ge 0) { Get-UabsInstructionMarkerKind $Text.Substring($l[0], $l[1]) } else { @('', '', '') }
  }
  $role = New-Object 'string[]' $count
  $partner = New-Object 'int[]' $count
  $i = 0
  while ($i -lt $count) {
    if ($kind[$i][0] -eq 'open') {
      $found = -1
      for ($j = $i + 1; $j -lt $count; $j++) { if ($kind[$j][0] -eq 'close' -and $kind[$j][1] -ceq $kind[$i][2]) { $found = $j; break } }
      if ($found -ge 0) {
        $role[$i] = 'o'; $role[$found] = 'c'; $partner[$i] = $found
        for ($k = $i + 1; $k -lt $found; $k++) { if ($kind[$k][0]) { $role[$k] = 'x' } }
        $i = $found + 1
        continue
      }
      $role[$i] = 'x'
    } elseif ($kind[$i][0] -eq 'close') { $role[$i] = 'x' }
    $i++
  }
  return @{ Role = $role; Partner = $partner; Kind = $kind }
}

function Test-UabsInstructionHasMarkers([string]$Text) {
  if (-not $Text -or $Text.IndexOf('<!--', [StringComparison]::Ordinal) -lt 0) { return $false }
  $lines = Get-UabsTextLines $Text
  foreach ($l in $lines) {
    if ($l[1] -gt 6 -and $Text.IndexOf('<!--', $l[0], $l[1], [StringComparison]::Ordinal) -ge 0 -and (Get-UabsInstructionMarkerKind $Text.Substring($l[0], $l[1]))[0]) { return $true }
  }
  return $false
}

function ConvertTo-UabsStrippedInstruction {
  <# Marked text -> text without a single bundle marker line, plus the blocks to
     record. An opener goes with its own line ending; a closer goes with the line
     ending before it, so restoring puts back exactly these bytes. A stray marker
     line goes with one neighbouring blank line, so the file gains no blank lines.
     A block with an empty body is dropped: nothing of it could be found again. #>
  param([string]$Text)
  $lines = Get-UabsTextLines $Text
  $pairs = Get-UabsInstructionPairs $Text $lines
  $sb = New-Object System.Text.StringBuilder ($Text.Length)
  $blocks = New-Object System.Collections.Generic.List[object]
  $cur = $null
  $dropNextBlank = $false
  for ($k = 0; $k -lt $lines.Count; $k++) {
    $l = $lines[$k]
    $content = $Text.Substring($l[0], $l[1])
    $role = $pairs.Role[$k]
    if ($role -eq 'o') {
      $cur = @{ Name = $pairs.Kind[$k][1]; Open = $content; OpenNl = $l[2]; Start = $sb.Length; Close = $Text.Substring($lines[$pairs.Partner[$k]][0], $lines[$pairs.Partner[$k]][1]) }
      $dropNextBlank = $false
      continue
    }
    if ($role -eq 'c') {
      $closeNl = ''
      if ($sb.Length -gt $cur.Start) {
        if ($sb.Length -ge $cur.Start + 2 -and $sb[$sb.Length - 1] -eq [char]10 -and $sb[$sb.Length - 2] -eq [char]13) { $closeNl = "`r`n" }
        elseif ($sb[$sb.Length - 1] -eq [char]10) { $closeNl = "`n" }
        $sb.Length -= $closeNl.Length
      }
      $body = $sb.ToString($cur.Start, $sb.Length - $cur.Start)
      if ($body.Length) {
        $bodyLines = @($body -split '\r?\n')
        $nonEmpty = @(for ($b = 0; $b -lt $bodyLines.Count; $b++) { if ($bodyLines[$b].Trim()) { $b } })
        if ($nonEmpty.Count) {
          $blocks.Add([ordered]@{
            name = $cur.Name; open = $cur.Open; close = $cur.Close; open_nl = $cur.OpenNl; close_nl = $closeNl
            sha256 = (Get-UabsTextSha256 $body); chars = $body.Length; lines = $bodyLines.Count
            first = $bodyLines[$nonEmpty[0]]; last = $bodyLines[$nonEmpty[$nonEmpty.Count - 1]]
            lead = $nonEmpty[0]; trail = ($bodyLines.Count - 1 - $nonEmpty[$nonEmpty.Count - 1])
          })
          [void]$sb.Append($l[2])
        } else {
          # Only blank lines between the markers: drop them with the markers.
          $sb.Length = $cur.Start
        }
      }
      $cur = $null
      continue
    }
    if ($role -eq 'x') {
      # A stray line between two blank lines (or a blank line and the end)
      # takes the blank line before it; at the very start, the one after it.
      $floor = if ($cur) { $cur.Start } else { 0 }
      $s = $sb.ToString()
      $nextBlank = ($k + 1 -ge $lines.Count) -or -not ($Text.Substring($lines[$k + 1][0], $lines[$k + 1][1]).Trim())
      $prevBlank = $sb.Length -gt $floor -and ($s.EndsWith("`n`n") -or $s.EndsWith("`n`r`n") -or ($s.Substring($floor) -eq "`n") -or ($s.Substring($floor) -eq "`r`n"))
      if ($prevBlank -and $nextBlank) { $sb.Length -= $(if ($s.EndsWith("`r`n")) { 2 } else { 1 }) }
      elseif ($sb.Length -eq $floor) { $dropNextBlank = $true }
      continue
    }
    if ($dropNextBlank -and -not $content.Trim()) { $dropNextBlank = $false; continue }
    $dropNextBlank = $false
    [void]$sb.Append($content).Append($l[2])
  }
  return [pscustomobject]@{ Text = $sb.ToString(); Blocks = $blocks.ToArray() }
}

function Restore-UabsInstructionText {
  <# Put the recorded marker lines back around each block. Each block is found by
     its exact body (SHA-256 and length) after the previous one; failing that, in
     a file without markers, by its first and last lines (the body was edited:
     the line count closest to the recorded one wins). A block found neither way
     is reported in Missing and its text, if any is left, stays as it is. In a
     file that still carries markers (an older release wrote it) only exact
     bodies outside the marked blocks are restored, so leftover copies converge. #>
  param([string]$Text, [object[]]$Blocks)
  $missing = New-Object System.Collections.Generic.List[string]
  $edited = New-Object System.Collections.Generic.List[string]
  if (-not $Blocks -or -not $Blocks.Count) { return [pscustomobject]@{ Text = $Text; Missing = @(); Edited = @(); Found = 0 } }
  $lines = Get-UabsTextLines $Text
  $contents = New-Object 'string[]' $lines.Count
  for ($k = 0; $k -lt $lines.Count; $k++) { $contents[$k] = $Text.Substring($lines[$k][0], $lines[$k][1]) }
  $hasMarkers = Test-UabsInstructionHasMarkers $Text
  $taken = New-Object System.Collections.Generic.List[object]
  if ($hasMarkers) {
    $pairs = Get-UabsInstructionPairs $Text $lines
    for ($k = 0; $k -lt $lines.Count; $k++) {
      if ($pairs.Role[$k] -eq 'o') { $z = $pairs.Partner[$k]; $taken.Add(@($lines[$k][0], ($lines[$z][0] + $lines[$z][1]))) }
    }
  }
  $located = New-Object System.Collections.Generic.List[object]
  $cursor = 0
  foreach ($b in @($Blocks)) {
    $first = [string]$b.first; $last = [string]$b.last
    $lead = [int]$b.lead; $chars = [int]$b.chars; $want = [string]$b.sha256
    $hit = $null
    for ($k = 0; $k -lt $lines.Count -and -not $hit; $k++) {
      if ($contents[$k] -cne $first) { continue }
      $a = $k - $lead
      if ($a -lt 0) { continue }
      $start = $lines[$a][0]
      $end = $start + $chars
      if ($start -lt $cursor -or $end -gt $Text.Length) { continue }
      if ($end -lt $Text.Length -and $Text[$end] -ne [char]13 -and $Text[$end] -ne [char]10) { continue }
      if (@($taken | Where-Object { $start -lt $_[1] -and $end -gt $_[0] }).Count) { continue }
      if ((Get-UabsTextSha256 $Text.Substring($start, $chars)) -ceq $want) { $hit = @($start, $end) }
    }
    if (-not $hit -and -not $hasMarkers) {
      for ($k = 0; $k -lt $lines.Count -and -not $hit; $k++) {
        if ($contents[$k] -cne $first -or $lines[$k][0] -lt $cursor) { continue }
        $best = -1; $bestGap = [int]::MaxValue
        $span = [int]$b.lines - $lead - [int]$b.trail
        for ($z = $k; $z -lt $lines.Count; $z++) {
          if ($contents[$z] -cne $last) { continue }
          $gap = [math]::Abs(($z - $k + 1) - $span)
          if ($gap -lt $bestGap) { $best = $z; $bestGap = $gap }
        }
        if ($best -ge 0) { $hit = @($lines[$k][0], ($lines[$best][0] + $lines[$best][1])); $edited.Add([string]$b.name) }
      }
    }
    if ($hit) { $located.Add(@($hit[0], $hit[1], $b)); $cursor = $hit[1] }
    else { $missing.Add([string]$b.name) }
  }
  for ($i = $located.Count - 1; $i -ge 0; $i--) {
    $h = $located[$i]
    $Text = $Text.Insert($h[1], ([string]$h[2].close_nl + [string]$h[2].close)).Insert($h[0], ([string]$h[2].open + [string]$h[2].open_nl))
  }
  return [pscustomobject]@{ Text = $Text; Missing = $missing.ToArray(); Edited = $edited.ToArray(); Found = $located.Count }
}

function Get-UabsInstructionLedgerPath { return (Join-Path (Get-UabsStateRoot) 'instruction-blocks.json') }

function Get-UabsInstructionLedgerKey([string]$Path) { return ([IO.Path]::GetFullPath($Path)).ToLowerInvariant() }

function Read-UabsInstructionLedger([string]$LedgerPath) {
  <# The ledger as an ordered map key -> entry, or $null when it does not exist.
     An unreadable ledger reads as empty: blocks are then found by their markers
     only, which is what every release before this one did. #>
  if (-not $LedgerPath) { $LedgerPath = Get-UabsInstructionLedgerPath }
  if (-not (Test-Path -LiteralPath $LedgerPath -PathType Leaf)) { return $null }
  $map = [ordered]@{}
  try {
    $doc = [IO.File]::ReadAllText($LedgerPath) | ConvertFrom-Json
    if ($doc -and $doc.files) { foreach ($p in $doc.files.PSObject.Properties) { $map[$p.Name] = $p.Value } }
  } catch { }
  return $map
}

function Save-UabsInstructionLedger($Map, [string]$LedgerPath) {
  if (-not $LedgerPath) { $LedgerPath = Get-UabsInstructionLedgerPath }
  # Entries for files that no longer exist cannot be restored; keep them out.
  $files = [ordered]@{}
  foreach ($k in @($Map.Keys | Sort-Object)) {
    $e = $Map[$k]
    if ($e -and (Test-Path -LiteralPath ([string]$e.path) -PathType Leaf)) { $files[$k] = $e }
  }
  if (-not $files.Count) {
    if (Test-Path -LiteralPath $LedgerPath -PathType Leaf) { Remove-Item -LiteralPath $LedgerPath -Force }
    return
  }
  $json = ([ordered]@{ schema = 1; files = $files } | ConvertTo-Json -Depth 8) + "`n"
  [void][IO.Directory]::CreateDirectory((Split-Path -Parent $LedgerPath))
  if ((Test-Path -LiteralPath $LedgerPath -PathType Leaf) -and [IO.File]::ReadAllText($LedgerPath) -ceq $json) { return }
  $tmp = $LedgerPath + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
  try {
    [IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding $false))
    for ($attempt = 1; ; $attempt++) {
      try {
        if ([IO.File]::Exists($LedgerPath)) { [IO.File]::Replace($tmp, $LedgerPath, [NullString]::Value) } else { [IO.File]::Move($tmp, $LedgerPath) }
        break
      } catch {
        if ($attempt -ge 8) { throw }
        Start-Sleep -Milliseconds (25 * [math]::Pow(2, $attempt))
      }
    }
  } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue } }
}

function Set-UabsInstructionLedgerEntry {
  <# Record the blocks of one file; no blocks removes its entry. Writes only
     when the entry changes. #>
  param([string]$Path, [object[]]$Blocks, [string]$LedgerPath)
  if (-not $LedgerPath) { $LedgerPath = Get-UabsInstructionLedgerPath }
  $map = Read-UabsInstructionLedger $LedgerPath
  if ($null -eq $map) {
    if (-not $Blocks -or -not $Blocks.Count) { return }
    $map = [ordered]@{}
  }
  $key = Get-UabsInstructionLedgerKey $Path
  $old = $map[$key]
  if (-not $Blocks -or -not $Blocks.Count) {
    if ($null -eq $old) { return }
    $map.Remove($key)
  } else {
    $entry = [ordered]@{ path = [IO.Path]::GetFullPath($Path); blocks = @($Blocks) }
    if ($null -ne $old -and ((ConvertTo-Json $old -Depth 8 -Compress) -ceq (ConvertTo-Json ([pscustomobject]$entry) -Depth 8 -Compress))) { return }
    $map[$key] = $entry
  }
  Save-UabsInstructionLedger $map $LedgerPath
}

function Remove-UabsInstructionLedgerEntry([string]$Path, [string]$LedgerPath) {
  Set-UabsInstructionLedgerEntry -Path $Path -Blocks @() -LedgerPath $LedgerPath
}

function Read-UabsInstructionFile {
  <# One instruction file in its marked working form, restored in memory from
     the ledger. Never writes. Missing names the recorded blocks that could not
     be found; -Warn reports them. #>
  param([string]$Path, [string]$LedgerPath, [switch]$Warn)
  $r = [ordered]@{ Path = $Path; Exists = $false; Bom = $false; Disk = ''; Text = ''; Missing = @(); Edited = @(); Recorded = $false; LedgerFound = $false; Markers = $false }
  $map = Read-UabsInstructionLedger $LedgerPath
  $r.LedgerFound = ($null -ne $map)
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return [pscustomobject]$r }
  $r.Exists = $true
  $bytes = [IO.File]::ReadAllBytes($Path)
  $r.Bom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
  $r.Disk = [IO.File]::ReadAllText($Path)
  $r.Text = $r.Disk
  $r.Markers = Test-UabsInstructionHasMarkers $r.Disk
  $entry = if ($map) { $map[(Get-UabsInstructionLedgerKey $Path)] } else { $null }
  if ($entry -and $entry.blocks) {
    $r.Recorded = $true
    $restored = Restore-UabsInstructionText -Text $r.Disk -Blocks @($entry.blocks)
    $r.Text = $restored.Text
    $r.Edited = @($restored.Edited)
    # In a file that still carries markers, an unmatched record is simply stale.
    if (-not $r.Markers) { $r.Missing = @($restored.Missing) }
  }
  if ($Warn -and $r.Missing.Count) {
    Write-UabsWarn ('{0}: the bundle''s {1} block was not found (edited beyond its first and last lines, or deleted); that text is left as it is' -f $Path, (($r.Missing | Select-Object -Unique) -join ', '))
  }
  # Said by the first step that reads the file: its write records the edited
  # text, so a later step of the same install no longer sees the edit.
  # Several steps can read before one writes: one warning per file and content.
  $said = $Path + '|' + ($r.Edited -join ',') + '|' + $r.Disk
  if (-not $script:UabsEditSaid) { $script:UabsEditSaid = @{} }
  if ($Warn -and $r.Edited.Count -and -not $script:UabsEditSaid.ContainsKey($said)) {
    $script:UabsEditSaid[$said] = $true
    Write-UabsWarn ('{0}: the bundle''s {1} block was edited by hand since the last install; the bundle rewrites its own blocks from its sources (the previous file is kept as a .bak beside it). Put personal rules outside those blocks to keep them.' -f $Path, (($r.Edited | Select-Object -Unique) -join ', '))
  }
  return [pscustomobject]$r
}

function Get-UabsInstructionText([string]$Path, [string]$LedgerPath) {
  <# Read-only: the file's text with the bundle's blocks marked again. #>
  return (Read-UabsInstructionFile -Path $Path -LedgerPath $LedgerPath).Text
}

function Test-UabsInstructionBackedUp([string]$Path, [byte[]]$Bytes) {
  <# The newest backup beside the file already holds exactly these bytes: a
     second copy of them says nothing new. A local post-install hook that
     rewrites the same line after every install used to leave one per run.
     Only the newest counts: cleanup may remove an older one minutes later.
     Newest = made last, as in Clean-StaleState: Copy-Item keeps the source's
     LastWriteTime, so that date says nothing about when the backup was made. #>
  $newest = Get-ChildItem -LiteralPath (Split-Path -Parent ([IO.Path]::GetFullPath($Path))) -Filter ((Split-Path -Leaf $Path) + '.before-*.bak') -File -Force -ErrorAction SilentlyContinue |
    Sort-Object CreationTimeUtc, Name -Descending | Select-Object -First 1
  if (-not $newest -or $newest.Length -ne $Bytes.Length) { return $false }
  return [Convert]::ToBase64String([IO.File]::ReadAllBytes($newest.FullName)) -ceq [Convert]::ToBase64String($Bytes)
}

function Get-UabsEditedInstructionFiles([string]$LedgerPath) {
  <# The wired files whose recorded blocks differ from what is on disk now. #>
  $map = Read-UabsInstructionLedger $LedgerPath
  if ($null -eq $map) { return }
  foreach ($entry in @($map.Values)) {
    $file = Read-UabsInstructionFile -Path ([string]$entry.path) -LedgerPath $LedgerPath
    if (-not $file.Markers -and -not $file.Missing.Count -and $file.Edited.Count) { $file }
  }
}

function Sync-UabsInstructionLedger([string[]]$EditedBefore, [string]$LedgerPath) {
  <# Record the blocks of every wired file as they are on disk now, after a step
     that changes them on purpose (the local post-install hook), so the next
     install does not take that for a hand edit. A file that was edited before
     the step ($EditedBefore: a provider this install did not write), or whose
     block cannot be found, keeps its old record: that is still reported. #>
  foreach ($file in @(Get-UabsEditedInstructionFiles $LedgerPath)) {
    if ($EditedBefore -contains $file.Path) { continue }
    Set-UabsInstructionLedgerEntry -Path $file.Path -Blocks (ConvertTo-UabsStrippedInstruction -Text $file.Text).Blocks -LedgerPath $LedgerPath
  }
}

function Write-UabsInstructionFile {
  <# Record the blocks of a marked text and write it without its marker lines.
     Writes (after a backup of the old bytes) only when the bytes on disk change;
     the ledger entry is updated either way. Returns $true when the file was
     written. A linked file is written through its link. #>
  param([string]$Path, [string]$Text, [bool]$Bom = $false, [string]$BackupTag, [switch]$Force, [string]$LedgerPath)
  $stripped = ConvertTo-UabsStrippedInstruction -Text $Text
  $enc = New-Object System.Text.UTF8Encoding $Bom
  $body = $enc.GetBytes($stripped.Text)
  $pre = $enc.GetPreamble()
  $bytes = New-Object byte[] ($pre.Length + $body.Length)
  [Array]::Copy($pre, 0, $bytes, 0, $pre.Length)
  [Array]::Copy($body, 0, $bytes, $pre.Length, $body.Length)
  $exists = Test-Path -LiteralPath $Path -PathType Leaf
  $changed = $true
  if ($exists) {
    $old = [IO.File]::ReadAllBytes($Path)
    $changed = ($old.Length -ne $bytes.Length) -or ([Convert]::ToBase64String($old) -cne [Convert]::ToBase64String($bytes))
  }
  if ($changed -or $Force) {
    if ($exists -and $BackupTag -and -not (Test-UabsInstructionBackedUp -Path $Path -Bytes $old)) { Copy-Item -LiteralPath $Path -Destination ($Path + '.before-' + $BackupTag + '-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff') + '.bak') -Force }
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $linked = $exists -and ([bool]((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint))
    if ($linked) { [IO.File]::WriteAllBytes($Path, $bytes) }
    else {
      # Whole file or nothing: a crash mid-write cannot leave half a file.
      $tmp = $Path + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
      try {
        [IO.File]::WriteAllBytes($tmp, $bytes)
        for ($attempt = 1; ; $attempt++) {
          try {
            if ($exists) { [IO.File]::Replace($tmp, $Path, [NullString]::Value) } else { [IO.File]::Move($tmp, $Path) }
            break
          } catch { if ($attempt -ge 6) { throw }; Start-Sleep -Milliseconds (25 * [math]::Pow(2, $attempt)) }
        }
      } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue } }
    }
  }
  Set-UabsInstructionLedgerEntry -Path $Path -Blocks $stripped.Blocks -LedgerPath $LedgerPath
  return $changed
}

function Add-UabsAdoptedBlock {
  <# A file whose ledger entry is gone (or that was filled by hand from
     INSTRUCTION-FILES\) holds the bundle's text without marker lines and
     without a record. An exact copy of the body a writer is about to write is
     the bundle's own text: mark it where it stands, so the writer replaces it
     instead of adding a second copy. Anything that differs stays user text. #>
  param([string]$Text, [string]$Body, [string]$Open, [string]$Close)
  if (-not $Body -or -not $Text) { return $Text }
  $rx = '(?m)^' + ((@($Body.Trim() -split '\r?\n' | ForEach-Object { [regex]::Escape($_) })) -join '\r?\n') + '(?=\r?\n|\z)'
  foreach ($m in [regex]::Matches($Text, $rx)) {
    # Not inside a block that is already marked.
    $before = $Text.Substring(0, $m.Index)
    $opens = [regex]::Matches($before, '(?m)^[ \t]*<!-- (?:UABS-[A-Za-z0-9:-]+|agent-team:start|codex-agent-team:start) -->[ \t]*\r?$').Count
    $closes = [regex]::Matches($before, '(?m)^[ \t]*<!-- (?:/UABS-[A-Za-z0-9:-]+|agent-team:end|codex-agent-team:end) -->[ \t]*\r?$').Count
    if ($opens -ne $closes) { continue }
    $nl = if ([regex]::Match($m.Value, '\r?\n').Value) { [regex]::Match($m.Value, '\r?\n').Value } elseif ([regex]::Match($Text, '\r?\n').Value) { [regex]::Match($Text, '\r?\n').Value } else { "`r`n" }
    return ($before + $Open + $nl + $m.Value + $nl + $Close + $Text.Substring($m.Index + $m.Length))
  }
  return $Text
}

function Remove-UabsRetiredInstructionHeads {
  <# Older releases copied a short starter head into a provider instruction file
     that did not exist yet. The installer no longer ships one: every machine
     gets the same wired text. An exact copy of one of those heads (any
     release's, archived in 1-TAILORED-PROVIDER-TREES\RETIRED-STARTER-HEADS) is
     the bundle's and is removed with the blank lines after it; anything that
     differs is the user's and stays. Returns $true when the file was written. #>
  param([string]$Path, [string]$PackRoot, [string]$Provider)
  $dir = Join-Path $PackRoot '1-TAILORED-PROVIDER-TREES\RETIRED-STARTER-HEADS'
  $heads = @(Get-ChildItem -LiteralPath $dir -Filter ($Provider + '-*.txt') -File -ErrorAction SilentlyContinue | Sort-Object Name)
  if (-not $heads.Count -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
  $file = Read-UabsInstructionFile -Path $Path
  $text = $file.Text
  # Longest first: an older head can be the start of a newer one.
  $texts = @($heads | ForEach-Object { ([IO.File]::ReadAllText($_.FullName)).Trim() } | Where-Object { $_ } | Sort-Object { $_.Length } -Descending)
  foreach ($head in $texts) {
    $rx = '(?m)^' + ((@($head -split '\r?\n' | ForEach-Object { [regex]::Escape($_) })) -join '\r?\n') + '[ \t]*(?:\r?\n|\z)(?:[ \t]*\r?\n)*'
    $m = [regex]::Match($text, $rx)
    if (-not $m.Success) { continue }
    $before = $text.Substring(0, $m.Index)
    $after = $text.Substring($m.Index + $m.Length)
    # Nothing follows: the blank line that separated the head goes too.
    if (-not $after -and $before) {
      $end = [regex]::Match($before, '\r?\n\z')
      $before = $before.TrimEnd("`r", "`n") + $(if ($end.Success) { $end.Value } else { '' })
    }
    $text = $before + $after
  }
  if ($text -ceq $file.Text) { return $false }
  return (Write-UabsInstructionFile -Path $Path -Text $text -Bom $file.Bom -BackupTag 'retired-head')
}

function Update-UabsInstructionPacks {
  <# Keep pack text in a provider instruction file in step with the selection.
     Pack blocks are marked so they can be refreshed or removed. Older bundles
     wrote a long Skyrim section unmarked; an exact copy of one is ours, so it is
     replaced by the provider's short general template and the marked block.
     Anything else in the file belongs to the user and is left alone. #>
  param(
    [string]$Path,
    [string]$PackRoot,
    [string[]]$Enabled = @(),
    [string]$GeneralTemplate
  )
  $catalog = Get-UabsPackCatalog -PackRoot $PackRoot
  if (-not $catalog) { return $false }
  # The marked working form, restored from the instruction ledger.
  $file = Read-UabsInstructionFile -Path $Path -Warn
  $exists = $file.Exists
  $pre = $file.Text
  $bom = $file.Bom
  # Follow the leading line ending, as the profile writer does. Matching CRLF
  # anywhere converted an LF head once the preamble had appended CRLF text, so a
  # fresh install changed bytes again on its second run. A new file is CRLF, as
  # the preamble writer writes it.
  $nl = if (-not $pre -or [regex]::Match($pre, '\r?\n').Value -eq "`r`n") { "`r`n" } else { "`n" }
  $text = [regex]::Replace($pre, '(?ms)^[ \t]*<!-- UABS-PACK:([a-z0-9-]+) -->[ \t]*\r?\n.*?^[ \t]*<!-- /UABS-PACK:\1 -->[ \t]*(?:\r?\n|$)', '').Trim("`r", "`n")
  # The current provider head is peeled off BEFORE legacy matching: an older
  # template can be a prefix of the current one, and matching it inside the
  # current head stripped its first lines, re-added the full head and left one
  # more copy of its tail behind on every install.
  $head = ''
  $general = $null
  if ($GeneralTemplate -and (Test-Path -LiteralPath $GeneralTemplate -PathType Leaf)) {
    $general = (([IO.File]::ReadAllText($GeneralTemplate)).TrimStart([char]0xFEFF).Trim()) -replace '\r?\n', $nl
    if ($text.StartsWith($general, [StringComparison]::Ordinal)) {
      $head = $general; $text = $text.Substring($general.Length).Trim("`r", "`n")
    }
  }
  $legacyHit = $false
  $orphans = @()
  foreach ($name in @($catalog.packs.PSObject.Properties.Name)) {
    $legacyDir = Join-Path $PackRoot ('BUNDLED-TOOLS\packs\' + $name + '\legacy')
    foreach ($h in @(Get-ChildItem -LiteralPath $legacyDir -Filter '*.md' -File -ErrorAction SilentlyContinue)) {
      $owned = ([IO.File]::ReadAllText($h.FullName)).Trim()
      if (-not $owned) { continue }
      $ownedNl = $owned -replace '\r?\n', $nl
      # The tail a legacy prefix of the current head leaves behind: copies of it
      # stranded by the old ordering are ours and are removed below.
      if ($general -and $general.StartsWith($ownedNl, [StringComparison]::Ordinal) -and $general.Length -gt $ownedNl.Length) {
        $orphans += $general.Substring($ownedNl.Length).Trim("`r", "`n")
      }
      $lines = @($owned -split '\r?\n' | ForEach-Object { [regex]::Escape($_) })
      $rx = '(?m)^' + ($lines -join '\r?\n') + '(?=\r?$)(?:\r?\n)?'
      if ([regex]::IsMatch($text, $rx)) { $text = [regex]::Replace($text, $rx, ''); $legacyHit = $true }
    }
  }
  foreach ($orphan in @($orphans | Where-Object { $_ })) {
    $lines = @($orphan -split '\r?\n' | ForEach-Object { [regex]::Escape($_) })
    $rx = '(?m)^' + ($lines -join '\r?\n') + '(?=\r?$)(?:\r?\n)*'
    if ([regex]::IsMatch($text, $rx)) { $text = [regex]::Replace($text, $rx, ''); $legacyHit = $true }
  }
  $text = $text.Trim("`r", "`n")
  if (-not $head -and $general -and $legacyHit -and $text.IndexOf($general, [StringComparison]::Ordinal) -lt 0) {
    $head = $general
  }
  $blocks = @()
  foreach ($name in @($Enabled)) {
    $rel = [string]$catalog.packs.$name.instructions
    if (-not $rel) { continue }
    $ownerRoot = $PackRoot
    if ($catalog.packs.$name.owner -eq 'skyrim-forge') {
      $ownerRoot = $env:SKYRIM_FORGE_ROOT
      if (-not $ownerRoot) { throw 'Forge-owned instructions require SKYRIM_FORGE_ROOT. Install the optional Skyrim integration first.' }
    }
    $src = Join-Path $ownerRoot ($rel.Replace('/', '\'))
    if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { throw ('pack instructions missing: ' + $src) }
    $body = ([IO.File]::ReadAllText($src)).Trim() -replace '\r?\n', $nl
    $blocks += ('<!-- UABS-PACK:' + $name + ' -->' + $nl + $body + $nl + '<!-- /UABS-PACK:' + $name + ' -->')
  }
  # Provider head, then pack blocks, then everything else: the bundle preamble
  # is appended after this step and re-appended at the end by later installs.
  $parts = @($(if ($head) { $head })) + @($blocks) + @($(if ($text) { $text }))
  # Only the text built here uses $nl. The rest keeps its bytes: the preamble
  # writer appends LF text to CRLF files, and normalizing the whole file made
  # the two writers convert it back and forth on every install.
  $new = if ($parts.Count) { ($parts -join ($nl + $nl)) + $nl } else { '' }
  if ($new -ceq $pre) { return $false }
  # Nothing of ours was there and nothing is added: never rewrite user text
  # just to normalise its whitespace.
  if (-not $legacyHit -and -not $blocks.Count -and $pre -notmatch '<!-- UABS-PACK:') { return $false }
  return (Write-UabsInstructionFile -Path $Path -Text $new -Bom $bom -BackupTag 'pack')
}

function Get-UabsHermesManagedProfiles {
  <# Hermes named profiles that this bundle manages: they have their own skills
     folder and carry the bundle soul. A profile with its own persona (for
     example a role-play gateway) is not returned. A profile wired by an
     older release keeps the preamble marker but not the current first soul
     line, so the marker counts too: matching the first line alone stranded
     every profile on a stale soul whenever that line changed. #>
  param([string]$HermesHome, [string]$SoulFile, [switch]$RequireSkills)
  $mark = (([IO.File]::ReadAllText($SoulFile)).Trim() -split '\r?\n')[0]
  foreach ($pf in @(Get-ChildItem -LiteralPath (Join-Path $HermesHome 'profiles') -Directory -ErrorAction SilentlyContinue)) {
    if ($pf.Name -like '.*') { continue }  # dot-dirs (.deleted graveyard) are not live profiles
    $soul = Join-Path $pf.FullName 'SOUL.md'
    if ($RequireSkills -and -not (Test-Path -LiteralPath (Join-Path $pf.FullName 'skills') -PathType Container)) { continue }
    if (-not (Test-Path -LiteralPath $soul -PathType Leaf)) { continue }
    # The marker comes from the instruction ledger (Get-UabsInstructionText):
    # installed files no longer carry marker lines.
    $soulText = Get-UabsInstructionText $soul
    if (-not ($soulText.Contains($mark) -or $soulText.Contains('<!-- UABS-PREAMBLE -->'))) { continue }
    $pf
  }
}

function Move-UabsSkillsAside {
  <# Move named skill folders out of an indexed skills root into a backup.
     Reversible, unlike deletion: used for pack skills a profile should not
     index when no ledger proves the copy is unmodified. #>
  param([string]$SkillsDir, [string[]]$Names, [string]$Label)
  $moved = @()
  $dest = $null
  foreach ($n in @($Names | Select-Object -Unique)) {
    $src = Join-Path $SkillsDir $n
    if (-not (Test-Path -LiteralPath (Join-Path $src 'SKILL.md') -PathType Leaf)) { continue }
    if (-not $dest) {
      $dest = Join-Path (Get-UabsStateRoot) ('backups\' + $Label + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
      New-Item -ItemType Directory -Force -Path $dest | Out-Null
    }
    Move-Item -LiteralPath $src -Destination (Join-Path $dest $n)
    $moved += $n
  }
  return [pscustomobject]@{ Moved = $moved; Backup = $dest }
}

function Get-UabsProfileRoot([string]$Override) {
  if ($Override) { return [IO.Path]::GetFullPath($Override) }
  if ($env:UABS_PROFILE_ROOT) { return [IO.Path]::GetFullPath($env:UABS_PROFILE_ROOT) }
  return (Join-Path $env:USERPROFILE '.uabs\profile')
}

function Get-UabsProfileText {
  <# PROFILE.md (the user's own preferences) plus MACHINE-MAP.md (generated
     paths for this PC). Lives outside every repository. Capped: this text
     rides on every request of every provider. #>
  param([string]$Root, [int]$MaxChars = 6000)
  $parts = @()
  foreach ($name in 'PROFILE.md', 'MACHINE-MAP.md') {
    $p = Join-Path $Root $name
    if (Test-Path -LiteralPath $p -PathType Leaf) {
      $t = ([IO.File]::ReadAllText($p)).TrimStart([char]0xFEFF).Trim()
      if ($t) { $parts += $t }
    }
  }
  $text = ($parts -join "`n`n")
  # A growing generated inventory must not freeze personal preference refreshes.
  # Keep the complete map on disk and defer it; never truncate the user's rules.
  if ($text.Length -gt $MaxChars -and $parts.Count -gt 1) {
    $mapPath = Join-Path $Root 'MACHINE-MAP.md'
    $deferred = $parts[0] + "`n`nMachine paths: read " + $mapPath + ' when locating a project or tool; verify moved paths before use.'
    if ($deferred.Length -le $MaxChars) { return $deferred }
  }
  if ($text.Length -gt $MaxChars) {
    throw ("Profile text is {0} characters; the cap is {1} because it is sent with every request. Shorten {2}." -f $text.Length, $MaxChars, (Join-Path $Root 'PROFILE.md'))
  }
  return $text
}

function Update-UabsClaudeAgentTeam {
  <# The Claude-only agent-team routing block, between <!-- agent-team:start -->
     and <!-- agent-team:end -->. An existing block is replaced where it stands
     and any later copy is dropped; a new one goes after the personal working
     agreements, else after the profile block, else before the preamble, else at
     the end. An empty -Text removes it. Unchanged text leaves the file's bytes
     alone. Returns $true when the file was written. #>
  param([string]$Path, [string]$Text)
  $exists = Test-Path -LiteralPath $Path -PathType Leaf
  if (-not $exists -and -not $Text) { return $false }
  # The marked working form, restored from the instruction ledger.
  $file = Read-UabsInstructionFile -Path $Path -Warn
  $pre = $file.Text
  $bom = $file.Bom
  $nl = if (-not $pre -or [regex]::Match($pre, '\r?\n').Value -eq "`r`n") { "`r`n" } else { "`n" }
  $rx = '(?ms)^[ \t]*<!-- agent-team:start -->[ \t]*\r?\n.*?^[ \t]*<!-- agent-team:end -->[ \t]*'
  $found = [regex]::Matches($pre, $rx)
  $adopted = $false
  if (-not $found.Count -and $Text) {
    # No record and no markers: an exact unmarked copy of this text is ours.
    $marked = Add-UabsAdoptedBlock -Text $pre -Body $Text -Open '<!-- agent-team:start -->' -Close '<!-- agent-team:end -->'
    if ($marked -cne $pre) { $pre = $marked; $adopted = $true; $found = [regex]::Matches($pre, $rx) }
  }
  $block = if ($Text) { '<!-- agent-team:start -->' + $nl + ($Text.Trim() -replace '\r?\n', $nl) + $nl + '<!-- agent-team:end -->' } else { '' }
  $new = $pre
  if ($found.Count) {
    # Later copies first, so earlier indexes stay valid; each takes the blank
    # lines that separated it with it.
    for ($i = $found.Count - 1; $i -ge 1; $i--) {
      $m = $found[$i]
      $start = $m.Index
      while ($start -gt 0 -and ($new[$start - 1] -eq "`n" -or $new[$start - 1] -eq "`r")) { $start-- }
      $new = $new.Remove($start, $m.Index + $m.Length - $start)
    }
    $m = $found[0]
    if ($block) {
      $new = $new.Remove($m.Index, $m.Length).Insert($m.Index, $block)
    } else {
      $start = $m.Index
      while ($start -gt 0 -and ($new[$start - 1] -eq "`n" -or $new[$start - 1] -eq "`r")) { $start-- }
      $new = $new.Remove($start, $m.Index + $m.Length - $start)
    }
  } elseif ($block) {
    $after = $null
    foreach ($anchor in @('(?m)^[ \t]*<!-- personal-working-agreements:end -->[ \t]*$', '(?m)^[ \t]*<!-- /UABS-PROFILE -->[ \t]*$')) {
      $a = [regex]::Match($pre, $anchor.Replace('$', '(?=\r?$)'))
      if ($a.Success) { $after = $a.Index + $a.Length; break }
    }
    $preamble = [regex]::Match($pre, '(?m)^[ \t]*<!-- UABS-PREAMBLE -->')
    if ($null -ne $after) {
      $new = $pre.Substring(0, $after) + $nl + $nl + $block + $(if ($pre.Substring($after).Trim("`r", "`n")) { $nl + $nl + $pre.Substring($after).TrimStart("`r", "`n") } else { $nl })
    } elseif ($preamble.Success) {
      $new = $pre.Substring(0, $preamble.Index) + $block + $nl + $nl + $pre.Substring($preamble.Index)
    } else {
      $new = $(if ($pre.Trim()) { $pre.TrimEnd() + $nl + $nl } else { '' }) + $block + $nl
    }
  }
  # An adopted copy is recorded even when its text is current (no bytes change).
  if ($new -ceq $pre -and -not $adopted) { return $false }
  return (Write-UabsInstructionFile -Path $Path -Text $new -Bom $bom -BackupTag 'agent-team')
}

function Update-UabsCodexAgentTeam {
  <# The Codex agent-team routing block, between <!-- codex-agent-team:start -->
     and <!-- codex-agent-team:end -->. Mirrors Update-UabsClaudeAgentTeam. #>
  param([string]$Path, [string]$Text)
  $exists = Test-Path -LiteralPath $Path -PathType Leaf
  if (-not $exists -and -not $Text) { return $false }
  # The marked working form, restored from the instruction ledger.
  $file = Read-UabsInstructionFile -Path $Path -Warn
  $pre = $file.Text
  $bom = $file.Bom
  $nl = if (-not $pre -or [regex]::Match($pre, '\r?\n').Value -eq "`r`n") { "`r`n" } else { "`n" }
  $rx = '(?ms)^[ \t]*<!-- codex-agent-team:start -->[ \t]*\r?\n.*?^[ \t]*<!-- codex-agent-team:end -->[ \t]*'
  $found = [regex]::Matches($pre, $rx)
  $adopted = $false
  if (-not $found.Count -and $Text) {
    # No record and no markers: an exact unmarked copy of this text is ours.
    $marked = Add-UabsAdoptedBlock -Text $pre -Body $Text -Open '<!-- codex-agent-team:start -->' -Close '<!-- codex-agent-team:end -->'
    if ($marked -cne $pre) { $pre = $marked; $adopted = $true; $found = [regex]::Matches($pre, $rx) }
  }
  $block = if ($Text) { '<!-- codex-agent-team:start -->' + $nl + ($Text.Trim() -replace '\r?\n', $nl) + $nl + '<!-- codex-agent-team:end -->' } else { '' }
  $new = $pre
  if ($found.Count) {
    for ($i = $found.Count - 1; $i -ge 1; $i--) {
      $m = $found[$i]
      $start = $m.Index
      while ($start -gt 0 -and ($new[$start - 1] -eq "`n" -or $new[$start - 1] -eq "`r")) { $start-- }
      $new = $new.Remove($start, $m.Index + $m.Length - $start)
    }
    $m = $found[0]
    if ($block) {
      $new = $new.Remove($m.Index, $m.Length).Insert($m.Index, $block)
    } else {
      $start = $m.Index
      while ($start -gt 0 -and ($new[$start - 1] -eq "`n" -or $new[$start - 1] -eq "`r")) { $start-- }
      $new = $new.Remove($start, $m.Index + $m.Length - $start)
    }
  } elseif ($block) {
    $after = $null
    foreach ($anchor in @('(?m)^[ \t]*<!-- /UABS-PROFILE -->[ \t]*$')) {
      $a = [regex]::Match($pre, $anchor.Replace('$', '(?=\r?$)'))
      if ($a.Success) { $after = $a.Index + $a.Length; break }
    }
    $preamble = [regex]::Match($pre, '(?m)^[ \t]*<!-- UABS-PREAMBLE -->')
    if ($null -ne $after) {
      $new = $pre.Substring(0, $after) + $nl + $nl + $block + $(if ($pre.Substring($after).Trim("`r", "`n")) { $nl + $nl + $pre.Substring($after).TrimStart("`r", "`n") } else { $nl })
    } elseif ($preamble.Success) {
      $new = $pre.Substring(0, $preamble.Index) + $block + $nl + $nl + $pre.Substring($preamble.Index)
    } else {
      $new = $(if ($pre.Trim()) { $pre.TrimEnd() + $nl + $nl } else { '' }) + $block + $nl
    }
  }
  # An adopted copy is recorded even when its text is current (no bytes change).
  if ($new -ceq $pre -and -not $adopted) { return $false }
  return (Write-UabsInstructionFile -Path $Path -Text $new -Bom $bom -BackupTag 'codex-agent-team')
}

function Update-UabsInstructionProfile {
  <# One marked UABS-PROFILE block per instruction file: refreshed when the
     profile changes, removed when it is empty. It sits after any pack block. #>
  param([string]$Path, [string]$Text)
  $exists = Test-Path -LiteralPath $Path -PathType Leaf
  if (-not $exists -and -not $Text) { return $false }
  # The marked working form, restored from the instruction ledger.
  $file = Read-UabsInstructionFile -Path $Path -Warn
  $pre = $file.Text
  if (-not $Text -and $pre -notmatch '<!-- UABS-PROFILE -->') { return $false }
  $adopted = $false
  if ($Text -and $pre -notmatch '<!-- UABS-PROFILE -->') {
    # No record and no markers: an exact unmarked copy of this text is ours.
    $marked = Add-UabsAdoptedBlock -Text $pre -Body $Text -Open '<!-- UABS-PROFILE -->' -Close '<!-- /UABS-PROFILE -->'
    if ($marked -cne $pre) { $pre = $marked; $adopted = $true }
  }
  $bom = $file.Bom
  # Follow the leading text, not a CRLF appearing later in a mixed file.
  # The preamble writer may append CRLF boundaries to an existing LF file.
  # A new file is CRLF, as the preamble writer writes it.
  $nl = if (-not $pre -or [regex]::Match($pre, '\r?\n').Value -eq "`r`n") { "`r`n" } else { "`n" }
  $knownProfiles = @()
  if ($Text) { $knownProfiles += $Text.Trim() }
  foreach ($m in [regex]::Matches($pre, '(?ms)^<!--[ \t]*UABS-PROFILE[ \t]*-->\r?\n(?<text>.*?)^<!--[ \t]*/UABS-PROFILE[ \t]*-->')) {
    $knownProfiles += $m.Groups['text'].Value.Trim()
  }
  # Take the blank line that separated the block with it, so removal restores
  # the surrounding text exactly.
  $body = [regex]::Replace($pre, '(?ms)(?:\r?\n)?^[ \t]*<!-- UABS-PROFILE -->[ \t]*\r?\n.*?^[ \t]*<!-- /UABS-PROFILE -->[ \t]*(?:\r?\n|$)', '').Trim("`r", "`n")
  # Retire only a complete known copy carrying the pack's orphan closing tag.
  # Older manual copies sometimes omitted the heading's Markdown prefix.
  $crPat = [regex]::Escape([string][char]13)
  $lfPat = [regex]::Escape([string][char]10)
  $nlPat = $crPat + '?' + $lfPat
  foreach ($known in $knownProfiles) {
    foreach ($candidate in @($known, ($known -replace '^## (?=Operator profile \(private; this PC only\))', ''))) {
      $literalLines = @($candidate -split $nlPat | ForEach-Object { [regex]::Escape($_) })
      $duplicate = '(?m)^' + ($literalLines -join $nlPat) + $nlPat + '[ \t]*<!-- /UABS-PROFILE -->[ \t]*(?:' + $nlPat + '|$)'
      $body = [regex]::Replace($body, $duplicate, '').Trim("`r", "`n")
    }
  }
  # A profile written before the markers existed repeats what the managed block
  # now carries and costs every session context. Retire that unmarked copy only
  # when it is the same text and a marker ends it: a differing copy is the
  # operator's own writing, and deleting it would lose real instructions.
  if ($Text) {
    $headingRe = '(?m)^[ \t]*(?:#[ \t]+)?Operator profile \(private; this PC only\)[ \t]*' + $crPat + '?$'
    $norm = { param($s) (($s -replace "`r`n", "`n") -replace '(?m)^[ \t]*#+[ \t]*', '').Trim() }
    while ($true) {
      $h = [regex]::Match($body, $headingRe)
      if (-not $h.Success) { break }
      $tail = $body.Substring($h.Index)
      $stop = [regex]::Match($tail, '(?m)^[ \t]*<!--')
      if (-not $stop.Success -or $stop.Index -le 0) { break }
      if ((& $norm $tail.Substring(0, $stop.Index)) -cne (& $norm $Text)) { break }
      $body = ($body.Remove($h.Index, $stop.Index)).Trim("`r", "`n")
    }
  }
  $new = $body
  if ($Text) {
    $block = '<!-- UABS-PROFILE -->' + $nl + ($Text.Trim() -replace '\r?\n', $nl) + $nl + '<!-- /UABS-PROFILE -->'
    $packs = [regex]::Matches($body, '(?m)^[ \t]*<!-- /UABS-PACK:[a-z0-9-]+ -->[ \t]*(?=\r?$)')
    if ($packs.Count) {
      $at = $packs[$packs.Count - 1].Index + $packs[$packs.Count - 1].Length
      $new = $body.Substring(0, $at).TrimEnd() + $nl + $nl + $block + $nl + $nl + $body.Substring($at).Trim("`r", "`n")
    } else {
      $new = $block + $(if ($body) { $nl + $nl + $body } else { '' })
    }
  }
  $new = $new.Trim("`r", "`n") + $nl
  # An adopted copy is recorded even when its text is current (no bytes change).
  if ($new -ceq $pre -and -not $adopted) { return $false }
  return (Write-UabsInstructionFile -Path $Path -Text $new -Bom $bom -BackupTag 'profile')
}

function Test-UabsInterpreterCache([string]$Path) {
  # Python bytecode a skill script wrote when it ran. It is machine-local, never
  # product content, and is neither copied into nor compared between skill trees.
  return ($Path -match '(?i)[\\/]__pycache__([\\/]|$)' -or $Path -match '(?i)\.py[co]$')
}

function Get-UabsTreeDigest([string]$Path, [switch]$Ordinal, [switch]$SkipCaches) {
  $resolved = (Resolve-Path -LiteralPath $Path).Path
  $root = $resolved.TrimEnd('\') + '\'
  # One SHA256 for the whole tree, same bytes and hex as Get-FileHash's .Hash:
  # the cmdlet costs several ms per file in PS 5.1, and EnumerateFiles avoids
  # FileInfo wrapper allocations across ~2,400 skill trees.
  $fileSha = [Security.Cryptography.SHA256]::Create()
  try {
    $rows = [System.Collections.Generic.List[string]]::new()
    foreach ($filePath in [IO.Directory]::EnumerateFiles($resolved, '*', [IO.SearchOption]::AllDirectories)) {
      if ($SkipCaches -and (Test-UabsInterpreterCache $filePath)) { continue }
      $stream = [IO.File]::OpenRead($filePath)
      try { $hex = [BitConverter]::ToString($fileSha.ComputeHash($stream)).Replace('-', '') } finally { $stream.Dispose() }
      [void]$rows.Add(($filePath.Substring($root.Length).Replace('\', '/') + '=' + $hex))
    }
  } finally { $fileSha.Dispose() }
  # New portable fingerprints use ordinal sorting; keep old ledger semantics.
  $arr = $rows.ToArray()
  if ($Ordinal) { [Array]::Sort($arr, [StringComparer]::Ordinal) }
  else { $arr = @($arr | Sort-Object) }
  $bytes = [Text.Encoding]::UTF8.GetBytes(($arr -join "`n"))
  $sha = [Security.Cryptography.SHA256]::Create()
  try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-','') } finally { $sha.Dispose() }
}

function Get-UabsPreservedSkillNames([string]$Provider, [string]$SkillsDir) {
  # Local, explicit ownership exceptions. A changed digest requires review;
  # never silently accept arbitrary drift or overwrite an approved local copy.
  $path = Join-Path (Get-UabsStateRoot) 'skill-overrides.json'
  if (-not $Provider -or -not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
  $doc = [IO.File]::ReadAllText($path) | ConvertFrom-Json
  if ($doc.schema -ne 1 -or -not $doc.providers) { throw ('Invalid skill override registry: ' + $path) }
  $entry = $doc.providers.PSObject.Properties[$Provider]
  if (-not $entry) { return }
  foreach ($skill in $entry.Value.PSObject.Properties) {
    if ($skill.Name -notmatch '^[a-z0-9][a-z0-9-]*$' -or
        [string]$skill.Value.digest -notmatch '^[a-fA-F0-9]{64}$' -or
        [string]::IsNullOrWhiteSpace([string]$skill.Value.reason)) {
      throw ('Invalid local skill override for ' + $Provider + ': ' + $skill.Name)
    }
    $dir = Join-Path $SkillsDir $skill.Name
    if (-not (Test-Path -LiteralPath (Join-Path $dir 'SKILL.md') -PathType Leaf) -or
        (Get-UabsTreeDigest $dir -Ordinal) -ne $skill.Value.digest) {
      throw ('Local skill override changed or missing: ' + $Provider + '/' + $skill.Name + '. Review before syncing; registry: ' + $path)
    }
    $skill.Name
  }
}

function Get-UabsProviderSkillSyncCommand {
  <# The sync_skills.py command line for one provider skills folder, or $null
     when the PowerShell fallback below must run (UABS_SKILL_SYNC_PS=1, no
     helper script, or no Python). #>
  param([string]$From, [string]$To, [string]$Provider = '', [string[]]$ExcludeNames = @(), [string[]]$ExternalNames = @(), [hashtable]$SourceCache = $null)
  if ($env:UABS_SKILL_SYNC_PS -eq '1') { return $null }
  $syncPy = Join-Path $PSScriptRoot 'sync_skills.py'
  if (-not (Test-Path -LiteralPath $syncPy -PathType Leaf)) { return $null }
  $syncPython = $null
  if ($env:UABS_PYTHON) {
    $syncPython = Get-UabsPythonExecutable
  } elseif ($script:UabsSyncPythonExe -and (Test-Path -LiteralPath $script:UabsSyncPythonExe -PathType Leaf)) {
    $syncPython = $script:UabsSyncPythonExe
  } else {
    try {
      $syncPython = Get-UabsPythonExecutable
      if ($syncPython) { $script:UabsSyncPythonExe = $syncPython }
    } catch { $syncPython = $null }
  }
  if (-not $syncPython) { return $null }
  $exB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject @($ExcludeNames) -Compress)))
  $extB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject @($ExternalNames) -Compress)))
  $syncArgs = @($syncPy, 'sync', '--from', $From, '--to', $To, '--provider', $Provider, '--state-root', (Get-UabsStateRoot), '--exclude-b64', $exB64, '--external-b64', $extB64)
  if ($null -ne $SourceCache -and $SourceCache.ContainsKey('__file') -and $SourceCache['__file']) {
    $syncArgs += @('--source-cache', [string]$SourceCache['__file'])
  }
  return @{ Exe = $syncPython; Args = $syncArgs }
}

function Complete-UabsProviderSkillSync {
  <# Report one sync_skills.py run: OK/WARN lines as installer lines, and a
     non-zero exit as a thrown error carrying its ERR lines. #>
  param([string[]]$Lines = @(), [int]$ExitCode = 0)
  $errLines = @()
  foreach ($line in @($Lines)) {
    if ($null -eq $line) { continue }
    if ($line.StartsWith('OK:')) { Write-UabsOk $line.Substring(3) }
    elseif ($line.StartsWith('WARN:')) { Write-UabsWarn $line.Substring(5) }
    elseif ($line.StartsWith('ERR:')) { $errLines += $line.Substring(4) }
    elseif ($line.Trim()) { $errLines += $line }
  }
  if ($ExitCode -ne 0) {
    $msg = if ($errLines.Count) { ($errLines -join "`n") } else { "provider skill sync failed (exit $ExitCode)" }
    throw $msg
  }
}

function Start-UabsProviderSkillSyncBatch {
  <# Run several independent sync_skills.py syncs side by side (each its own
     destination folder, ledger and work folder) and return a hashtable
     Key -> @{ Lines; ExitCode } for Sync-UabsProviderSkills -Prefetched.
     A job without a command line (PowerShell fallback) or one that did not
     finish is left out, so its caller syncs it inline as before.
     Jobs: @{ Key; From; To; Provider; ExcludeNames; ExternalNames; SourceCache } #>
  param([object[]]$Jobs, [int]$Throttle = 8, [string]$Label = 'skill sync')
  $answers = @{}
  $procJobs = @()
  foreach ($job in @($Jobs)) {
    $cmd = Get-UabsProviderSkillSyncCommand -From $job.From -To $job.To -Provider $job.Provider -ExcludeNames $job.ExcludeNames -ExternalNames $job.ExternalNames -SourceCache $job.SourceCache
    if (-not $cmd) { continue }
    $procJobs += @{ Key = [string]$job.Key; Exe = $cmd.Exe; Args = $cmd.Args; Env = @{ PYTHONIOENCODING = 'utf-8' } }
  }
  if (-not $procJobs.Count) { return $answers }
  # Writers, but each to its own folder and ledger, so their order does not
  # matter. A generous limit: a first install copies every skill.
  foreach ($r in @(Invoke-UabsProcessBatch -Jobs $procJobs -Throttle $Throttle -TimeoutSeconds 3600 -Label $Label)) {
    if ($null -eq $r -or $r.Error -or $null -eq $r.ExitCode) { continue }
    $lines = New-Object System.Collections.Generic.List[string]
    foreach ($text in @([string]$r.Stdout, [string]$r.Stderr)) {
      foreach ($l in @($text.Replace("`r`n", "`n").Split("`n"))) { if ($l.Length) { $lines.Add($l) } }
    }
    $answers[[string]$r.Key] = @{ Lines = $lines.ToArray(); ExitCode = [int]$r.ExitCode }
  }
  return $answers
}

function Sync-UabsProviderSkills(
  [string]$From,
  [string]$To,
  [string]$Provider = '',
  [string[]]$ExcludeNames = @(),
  [string[]]$ExternalNames = @(),
  [hashtable]$SourceCache = $null,
  $Prefetched = $null
) {
  <#
    Bundle-owned provider skills are content-authoritative.

    Deterministic release archives normalize timestamps, so metadata cannot
    prove that an installed skill has the current bytes. Each bundle-owned
    skill is therefore copied into a fresh sibling staging directory, verified
    by SHA-256, swapped into place, and verified again. Only the named
    bundle-owned skill directory is replaced; unrelated user-created sibling
    skills are never mirrored or deleted.
  #>
  if (-not (Test-Path -LiteralPath $From -PathType Container)) {
    throw ('provider skill source missing: ' + $From)
  }
  if ($null -ne $Prefetched) {
    # The same sync_skills.py run, started earlier beside its siblings
    # (Start-UabsProviderSkillSyncBatch); its lines and exit code are handled
    # exactly as an inline run's are.
    Complete-UabsProviderSkillSync -Lines @($Prefetched.Lines) -ExitCode $Prefetched.ExitCode
    return
  }
  $syncCommand = Get-UabsProviderSkillSyncCommand -From $From -To $To -Provider $Provider -ExcludeNames $ExcludeNames -ExternalNames $ExternalNames -SourceCache $SourceCache
  if ($syncCommand) {
    $syncPython = $syncCommand.Exe
    $syncArgs = $syncCommand.Args
    $prevEapSync = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $syncClock = [Diagnostics.Stopwatch]::StartNew()
    try {
      $syncLines = @(& $syncPython @syncArgs 2>&1 | ForEach-Object { [string]$_ })
      $syncExit = $LASTEXITCODE
    } finally {
      $ErrorActionPreference = $prevEapSync
      Add-UabsCallTime -Exe 'sync_skills.py' -CmdArgs @('sync', $Provider) -Clock $syncClock
    }
    Complete-UabsProviderSkillSync -Lines $syncLines -ExitCode $syncExit
    return
  }
  $preserved = @(Get-UabsPreservedSkillNames -Provider $Provider -SkillsDir $To)
  # A skill folder that is a junction or symlink belongs to whatever made the
  # link - img2threejs's own installer links one shared checkout into every
  # app. Replacing it would put the bundle's pointer over the real tool, and a
  # recursive delete through a junction can empty its target, so a linked
  # name is the link owner's: never staged, swapped, ledgered or retired here.
  $linked = @()
  if (Test-Path -LiteralPath $To -PathType Container) {
    $linked = @(Get-ChildItem -LiteralPath $To -Directory -Force -ErrorAction SilentlyContinue |
      Where-Object { ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 } |
      Where-Object { Test-Path -LiteralPath (Join-Path $From $_.Name) -PathType Container } |
      Select-Object -ExpandProperty Name)
  }
  $ExcludeNames = @($ExcludeNames) + $preserved + @($ExternalNames) + $linked
  foreach ($name in $preserved) { Write-UabsOk ($Provider + ': verified local skill override preserved: ' + $name) }
  foreach ($name in $linked) { Write-UabsOk ($Provider + ': linked skill kept (installed by its own tool): ' + $name) }
  New-Item -ItemType Directory -Force -Path $To | Out-Null

  $currentNames = @(Get-ChildItem -LiteralPath $From -Directory -Force |
    Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') } |
    Where-Object { $ExcludeNames -notcontains $_.Name } |
    Select-Object -ExpandProperty Name)
  $ledgerPath = $null
  # Last installed digest per bundle skill: a folder that no longer matches it was
  # edited by the user, and its replaced copy is kept instead of deleted.
  $ledgerDigest = @{}
  if ($Provider) {
    $ledgerDir = Join-Path (Get-UabsStateRoot) 'managed-skills'
    New-Item -ItemType Directory -Force -Path $ledgerDir | Out-Null
    $ledgerPath = Join-Path $ledgerDir ($Provider.ToLowerInvariant() + '.json')
    if (Test-Path -LiteralPath $ledgerPath -PathType Leaf) {
      try {
        $previous = [IO.File]::ReadAllText($ledgerPath) | ConvertFrom-Json
        foreach ($entry in @($previous.skills)) {
          if ($entry.name) { $ledgerDigest[[string]$entry.name] = [string]$entry.digest }
          # Forge has already adopted these names; dropping our ledger entry is the ownership transfer.
          if ($ExternalNames -contains [string]$entry.name) { continue }
          if ($preserved -contains [string]$entry.name) { continue }
          if ($linked -contains [string]$entry.name) { continue }
          if ($currentNames -contains [string]$entry.name) { continue }
          $retired = Join-Path $To ([string]$entry.name)
          if (-not (Test-Path -LiteralPath $retired -PathType Container)) { continue }
          if ((Get-Item -LiteralPath $retired -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
          if ((Get-UabsTreeDigest $retired) -ceq [string]$entry.digest) {
            Remove-Item -LiteralPath $retired -Recurse -Force
            Write-UabsOk ('retired managed skill removed: ' + $entry.name)
          } else {
            Write-UabsWarn ('retired skill was modified; preserved: ' + $retired)
          }
        }
      } catch { Write-UabsWarn ('managed-skill ledger unreadable; no retired skills removed: ' + $_.Exception.Message) }
    }
  }

  New-Item -ItemType Directory -Force -Path $To | Out-Null
  $workRoot = Join-Path (Split-Path -Parent ([IO.Path]::GetFullPath($To).TrimEnd('\'))) '.uabs-skill-work'
  New-Item -ItemType Directory -Force -Path $workRoot | Out-Null
  # Older installers staged inside the skills root. Keep every leftover outside
  # the indexed directory; a backup may be the only copy of a user's edits.
  foreach ($left in @(Get-ChildItem -LiteralPath $To -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^\.uabs-skill-(stage|backup)-(.+)-[0-9a-f]{32}$' })) {
    $match = [regex]::Match($left.Name, '^\.uabs-skill-(stage|backup)-(.+)-[0-9a-f]{32}$')
    $owner = Join-Path $To $match.Groups[2].Value
    $recovery = Join-Path $workRoot ('recovered-' + $left.Name + '-' + [guid]::NewGuid().ToString('N'))
    if (-not (Test-UabsPathWithin -Path $left.FullName -Root $To) -or
        -not (Test-UabsPathWithin -Path $recovery -Root $workRoot) -or
        ($left.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unsafe legacy skill recovery path' }
    Move-Item -LiteralPath $left.FullName -Destination $recovery
    if ($match.Groups[1].Value -eq 'backup' -and -not (Test-Path -LiteralPath $owner)) {
      Copy-Item -LiteralPath $recovery -Destination $owner -Recurse
      Write-UabsWarn ('restored interrupted skill swap; recovery retained: ' + $recovery)
    }
  }

  foreach ($skillDir in @(Get-ChildItem -LiteralPath $From -Directory -Force -ErrorAction Stop)) {
    if ($ExcludeNames -contains $skillDir.Name) { continue }
    $srcKey = $skillDir.FullName
    if ($null -ne $SourceCache -and $SourceCache.ContainsKey($srcKey)) {
      $cached = $SourceCache[$srcKey]
      if ($cached.Skip) { continue }
      $srcDigest = $cached.Digest
    } else {
      $sourceSkillMd = Join-Path $skillDir.FullName 'SKILL.md'
      if (-not (Test-Path -LiteralPath $sourceSkillMd -PathType Leaf)) {
        if ($null -ne $SourceCache) { $SourceCache[$srcKey] = @{ Skip = $true } }
        continue
      }
      if (($skillDir.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw ('provider skill source is a reparse point: ' + $skillDir.FullName)
      }
      foreach ($sourceItem in @(Get-ChildItem -LiteralPath $skillDir.FullName -Recurse -Force -ErrorAction Stop)) {
        if (($sourceItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
          throw ('provider skill source contains a reparse point: ' + $sourceItem.FullName)
        }
      }
      $srcDigest = Get-UabsTreeDigest $skillDir.FullName -Ordinal -SkipCaches
      if ($null -ne $SourceCache) { $SourceCache[$srcKey] = @{ Skip = $false; Digest = $srcDigest } }
    }

    $destSkill = Join-Path $To $skillDir.Name
    # Identical bytes already installed: rewriting them made every skill vanish
    # and reappear in running apps on each install.
    if ((Test-Path -LiteralPath $destSkill -PathType Container) -and
        -not ((Get-Item -LiteralPath $destSkill -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -and
        (Get-UabsTreeDigest $destSkill -Ordinal -SkipCaches) -ceq $srcDigest) { continue }
    $nonce = [Guid]::NewGuid().ToString('N')
    # Stage beside the skills root, not inside it: apps index every folder in
    # the root, so a staging copy showed up as a second skill mid-install.
    $stage = Join-Path $workRoot ('stage-' + $skillDir.Name + '-' + $nonce)
    $backup = Join-Path $workRoot ('backup-' + $skillDir.Name + '-' + $nonce)
    $movedExisting = $false
    $keepReplaced = $false
    if (Test-Path -LiteralPath $destSkill -PathType Container) {
      $known = $ledgerDigest[$skillDir.Name]
      # Without a ledger (no provider, or the first install) there is no record to
      # compare with; with one, an unrecorded or changed folder is kept.
      $keepReplaced = $ledgerDigest.Count -and ((-not $known) -or ((Get-UabsTreeDigest $destSkill) -cne $known))
    }

    try {
      New-Item -ItemType Directory -Force -Path $stage | Out-Null
      $sourceRoot = $skillDir.FullName.TrimEnd('\') + '\'
      $expected = @{}

      foreach ($sourceDir in @(Get-ChildItem -LiteralPath $skillDir.FullName -Recurse -Directory -Force -ErrorAction Stop |
          Where-Object { -not (Test-UabsInterpreterCache $_.FullName) })) {
        $relDir = $sourceDir.FullName.Substring($sourceRoot.Length)
        if ($relDir) { New-Item -ItemType Directory -Force -Path (Join-Path $stage $relDir) | Out-Null }
      }

      foreach ($srcFile in @(Get-ChildItem -LiteralPath $skillDir.FullName -Recurse -File -Force -ErrorAction Stop |
          Where-Object { -not (Test-UabsInterpreterCache $_.FullName) })) {
        $rel = $srcFile.FullName.Substring($sourceRoot.Length)
        $expected[$rel] = (Get-FileHash -LiteralPath $srcFile.FullName -Algorithm SHA256).Hash
        $stageFile = Join-Path $stage $rel
        $stageParent = Split-Path -Parent $stageFile
        if ($stageParent) { New-Item -ItemType Directory -Force -Path $stageParent | Out-Null }
        Copy-Item -LiteralPath $srcFile.FullName -Destination $stageFile -Force
        $stageHash = (Get-FileHash -LiteralPath $stageFile -Algorithm SHA256).Hash
        if ($stageHash -cne $expected[$rel]) {
          throw ('provider skill staging hash mismatch: ' + $skillDir.Name + '\' + $rel +
            ' expected=' + $expected[$rel] + ' actual=' + $stageHash)
        }
      }

      if (-not (Test-Path -LiteralPath (Join-Path $stage 'SKILL.md') -PathType Leaf)) {
        throw ('provider skill staging missing SKILL.md: ' + $skillDir.Name)
      }

      if (Test-Path -LiteralPath $destSkill) {
        $destItem = Get-Item -LiteralPath $destSkill -Force
        if (($destItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
          throw ('refusing provider skill target that is a reparse point: ' + $destSkill)
        }
        Move-Item -LiteralPath $destSkill -Destination $backup
        $movedExisting = $true
      }

      Move-Item -LiteralPath $stage -Destination $destSkill

      foreach ($rel in @($expected.Keys)) {
        $dstFile = Join-Path $destSkill $rel
        if (-not (Test-Path -LiteralPath $dstFile -PathType Leaf)) {
          throw ('provider skill sync missing file after swap: ' + $skillDir.Name + '\' + $rel)
        }
        $actualHash = (Get-FileHash -LiteralPath $dstFile -Algorithm SHA256).Hash
        if ($actualHash -cne $expected[$rel]) {
          throw ('provider skill sync hash mismatch after swap: ' + $skillDir.Name + '\' + $rel +
            ' expected=' + $expected[$rel] + ' actual=' + $actualHash)
        }
      }
      $destRoot = $destSkill.TrimEnd('\') + '\'
      foreach ($dstFile in @(Get-ChildItem -LiteralPath $destSkill -Recurse -File -Force -ErrorAction Stop)) {
        $rel = $dstFile.FullName.Substring($destRoot.Length)
        if (-not $expected.ContainsKey($rel)) {
          throw ('provider skill sync left unexpected file after swap: ' + $skillDir.Name + '\' + $rel)
        }
      }

      if ($movedExisting -and (Test-Path -LiteralPath $backup)) {
        if ($keepReplaced) {
          # The replacement is verified: nothing of this swap stays in the provider
          # home. The differing copy goes to the state folder, newest only per
          # skill (sync_skills.py does the same); every install used to add another
          # replaced-<skill>-<stamp> folder beside the skills.
          $editsDir = Join-Path (Get-UabsStateRoot) ('backups\skill-edits\' + $Provider)
          New-Item -ItemType Directory -Force -Path $editsDir | Out-Null
          $kept = Join-Path $editsDir $skillDir.Name
          $incoming = $kept + '.new-' + $nonce.Substring(0, 6)
          Move-Item -LiteralPath $backup -Destination $incoming
          if (Test-Path -LiteralPath $kept) { Remove-Item -LiteralPath $kept -Recurse -Force }
          Move-Item -LiteralPath $incoming -Destination $kept
          Write-UabsWarn ($Provider + ': ' + $skillDir.Name + ' had local edits; the replaced copy is kept at ' + $kept + ' (newest only; pin the skill in skill-overrides.json to keep editing it)')
        } else {
          Remove-Item -LiteralPath $backup -Recurse -Force
        }
        $movedExisting = $false
      }
    }
    catch {
      if ($movedExisting -and (Test-Path -LiteralPath $backup)) {
        if (Test-Path -LiteralPath $destSkill) {
          Remove-Item -LiteralPath $destSkill -Recurse -Force -ErrorAction SilentlyContinue
        }
        if (-not (Test-Path -LiteralPath $destSkill)) {
          Move-Item -LiteralPath $backup -Destination $destSkill -ErrorAction SilentlyContinue
        }
        # Only a restore that really happened releases the backup; otherwise the
        # finally block would delete the only copy of the skill.
        if ((Test-Path -LiteralPath $destSkill) -and -not (Test-Path -LiteralPath $backup)) { $movedExisting = $false }
        else { Write-UabsWarn ('skill swap failed and could not be undone; original kept at ' + $backup) }
      }
      throw
    }
    finally {
      Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
      if (-not $movedExisting) {
        Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
      }
    }
  }

  if ($ledgerPath) {
    $records = @($currentNames | Sort-Object | ForEach-Object {
      $path = Join-Path $To $_
      [ordered]@{ name = $_; digest = Get-UabsTreeDigest $path }
    })
    $doc = [ordered]@{ schema = 1; provider = $Provider; skills = $records }
    $tmp = $ledgerPath + '.tmp-' + [Guid]::NewGuid().ToString('N')
    [IO.File]::WriteAllText($tmp, (($doc | ConvertTo-Json -Depth 5) + "`n"), (New-Object Text.UTF8Encoding $false))
    Move-Item -LiteralPath $tmp -Destination $ledgerPath -Force
  }
  # A staging folder with nothing left in it is not kept in the provider home.
  if (-not @(Get-ChildItem -LiteralPath $workRoot -Force -ErrorAction SilentlyContinue).Count) {
    Remove-Item -LiteralPath $workRoot -Force -ErrorAction SilentlyContinue
  }
}

function Get-UabsBinaryVersion([string]$Path) {
  # Reads a dotted version out of a Windows binary's version resource. Returns
  # $null for non-.NET/Go binaries that carry no version info - callers must
  # treat that as "unknown", never as "older".
  if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
  try {
    $vi = (Get-Item -LiteralPath $Path).VersionInfo
    foreach ($candidate in @($vi.ProductVersion, $vi.FileVersion)) {
      if ($candidate -and ($candidate -match '^\s*(\d+(?:\.\d+){1,3})')) { return $Matches[1] }
    }
  } catch { }
  return $null
}

function Get-UabsProcessVersion([string]$Exe, [int]$TimeoutMs = 10000) {
  # Some binaries (Go builds, static tools) carry no version resource. Ask them
  # instead, with a short-lived child so a hung tool cannot block the installer:
  # stdin is closed (an MCP server that ignores --version would otherwise wait
  # on the console forever) and the child is killed after 10 s.
  if (-not $Exe -or -not (Test-Path -LiteralPath $Exe -PathType Leaf)) { return $null }
  try {
    $psi = New-Object Diagnostics.ProcessStartInfo $Exe, '--version'
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $p = [Diagnostics.Process]::Start($psi)
    $p.StandardInput.Close()
    $outTask = $p.StandardOutput.ReadToEndAsync()
    $errTask = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit($TimeoutMs)) { try { $p.Kill() } catch { }; return $null }
    if (($outTask.Result + "`n" + $errTask.Result) -match '(\d+\.\d+\.\d+)') { return $Matches[1] }
  } catch { }
  return $null
}

function Compare-UabsDottedVersion([string]$Left, [string]$Right) {
  # -1 / 0 / 1 like a normal version compare. Missing segments count as zero, so
  # "2.0.5" > "1.9.0" and "1.9" == "1.9.0".
  if (-not $Left -or -not $Right) { return $null }
  $l = @($Left -split '\.' | ForEach-Object { [int]($_ -replace '\D', '') })
  $r = @($Right -split '\.' | ForEach-Object { [int]($_ -replace '\D', '') })
  $n = [Math]::Max($l.Count, $r.Count)
  for ($i = 0; $i -lt $n; $i++) {
    $a = if ($i -lt $l.Count) { $l[$i] } else { 0 }
    $b = if ($i -lt $r.Count) { $r[$i] } else { 0 }
    if ($a -gt $b) { return 1 }
    if ($a -lt $b) { return -1 }
  }
  return 0
}

function Copy-UabsRoboSafe([string]$From, [string]$To, [string[]]$CriticalFiles = @()) {
  foreach ($rel in $CriticalFiles) {
    $destFile = Join-Path $To $rel
    if ((Test-Path -LiteralPath $destFile -PathType Leaf) -and (Test-UabsFileLocked $destFile)) {
      throw ('REFUSE overwrite locked file (MCP likely running): ' + $destFile + ' - stop the AI app or MCP process first, or skip this component.')
    }
  }
  Copy-UabsRobo -From $From -To $To
}

function Set-UabsGrokCompatCells {
  <#
    Turn off Grok's inheritance of Claude Code's hooks, MCP servers, and
    skills.

    Grok ships Claude-Code compatibility ON by default: it adopts
    ~/.claude/skills, ~/.claude/agents, ~/.claude/plugins (with their
    hooks/hooks.json, .mcp.json, and skill dirs), ~/.claude.json and
    ~/.claude/settings.json. Measured on grok-cli 1.0.4 (2026-08-15):

      - inherited Claude hooks cost 60.037s per turn (two Stop hooks at
        timeout 30, and Grok never closes a hook's stdin);
      - MCP startup cost 65s on the first turn of every session and
        attached ZERO tools - tool_count was 26 (the built-in count) in
        all 12 turns recorded, with 8 servers configured and with 0.

    Skills compat is also OFF as of v7.7.4. AIO already copies the pack
    into ~/.grok/skills. Leaving Claude skill scan ON duplicates native
    superpowers skills (systematic-debugging is the one that errors in
    the TUI) and surfaces claude-mem / other Claude plugin skills in
    Grok, which is how mcp-search rides in as an extra running MCP
    server. See GROK-MCP-TROUBLESHOOTING.md.
  #>
  param(
    [string]$ConfigPath = $null,
    [switch]$AllowMcp,
    [switch]$HooksOnly
  )
  if (-not $ConfigPath) {
    $grokDir = Get-UabsProviderHome -Provider Grok -Catalog (Get-UabsCatalog)
    $ConfigPath = Join-Path $grokDir 'config.toml'
  } else {
    $grokDir = Split-Path $ConfigPath -Parent
  }
  New-Item -ItemType Directory -Force -Path $grokDir | Out-Null

  $content = ''
  if (Test-Path -LiteralPath $ConfigPath) {
    $content = [IO.File]::ReadAllText($ConfigPath)
  }
  $original = $content
  $newline = if ($content.Contains("`r`n")) { "`r`n" } else { "`n" }
  # Patch only owned booleans. A hook-only repair must not change a user's
  # inherited MCPs, skills, rules, agents, or later tables.
  $cells = [ordered]@{ hooks = 'false' }
  if (-not $HooksOnly) {
    $cells['mcps'] = if ($AllowMcp) { 'true' } else { 'false' }
    $cells['skills'] = 'false'
    # Grok has the pack's instructions in its own AGENTS.md and its own agents:
    # with these two on it also loads Claude's CLAUDE.md (the same contract a
    # second time, about 8,000 tokens a session) and Claude's agents, whose
    # model names Grok cannot route.
    $cells['rules'] = 'false'
    $cells['agents'] = 'false'
  }
  $section = [regex]::Match($content, '(?m)^[ \t]*\[compat\.claude\][^\r\n]*(?:\r?\n(?![ \t]*\[)[^\r\n]*)*')
  $block = if ($section.Success) { $section.Value } else { '[compat.claude]' + $newline }
  # A section followed by another table ends without its line break; an added
  # key must not leave a blank line before that table.
  $tail = if ($section.Success -and -not $section.Value.EndsWith("`n")) { '' } else { $newline }
  foreach ($name in $cells.Keys) {
    $pattern = '(?m)^([ \t]*' + $name + '[ \t]*=[ \t]*)(true|false)([ \t]*(?:#[^\r\n]*)?)(?=\r?$)'
    # Preserve comments and unrelated keys, including future compatibility cells.
    if ([regex]::IsMatch($block, $pattern)) {
      $block = [regex]::Replace($block, $pattern, ('${1}' + $cells[$name] + '${3}'))
    } else {
      if ($block -match ('(?m)^[ \t]*' + $name + '[ \t]*=')) { throw "Grok compatibility cell '$name' is not a boolean; config left unchanged." }
      $block = $block.TrimEnd("`r", "`n") + $newline + $name + ' = ' + $cells[$name] + $tail
    }
  }
  if ($section.Success) {
    $content = $content.Substring(0, $section.Index) + $block + $content.Substring($section.Index + $section.Length)
  } else {
    $content = $content.TrimEnd("`r", "`n") + $newline + $newline + $block
  }
  # UTF-8 with NO BOM: PS 5.1's -Encoding utf8 emits a BOM, and a BOM makes the
  # first line unparseable TOML ("Invalid statement at line 1, column 1").
  if ($content -ne $original) {
    if (Test-Path -LiteralPath $ConfigPath) {
      Copy-Item -LiteralPath $ConfigPath -Destination ($ConfigPath + '.before-compat-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff') + '.bak')
    }
    [System.IO.File]::WriteAllText($ConfigPath, $content, (New-Object System.Text.UTF8Encoding $false))
  }
  if ($HooksOnly) {
    Write-UabsOk 'Grok: Claude hook inheritance disabled; other compatibility settings preserved'
  } elseif ($AllowMcp) {
    Write-UabsOk 'Grok: Claude hook, skill, rule and agent inheritance disabled; MCP inheritance retained by request'
  } else {
    Write-UabsOk 'Grok: Claude hook, MCP, skill, rule and agent inheritance disabled'
  }
}

function Repair-UabsGrokImpeccableHook([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
  if ((Get-Item -LiteralPath $Path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing a redirected Grok hook file.' }
  $before = [IO.File]::ReadAllText($Path)
  $doc = $before | ConvertFrom-Json
  $old = '[ ! -f ".grok/skills/impeccable/scripts/impeccable" ] || ".grok/skills/impeccable/scripts/impeccable" hook'
  # Both known global wrappers target a removed executable. Keep custom hooks;
  # current project-local Impeccable hook.mjs integrations have a different path.
  $new = 'if (Test-Path -LiteralPath ".grok/skills/impeccable/scripts/impeccable.cmd" -PathType Leaf) { & ".grok/skills/impeccable/scripts/impeccable.cmd" hook }'
  $changed = $false
  if (-not $doc.hooks) { return }
  foreach ($event in @('PostToolUse','Stop')) {
    $property = $doc.hooks.PSObject.Properties[$event]
    if (-not $property) { continue }
    $groups = @()
    foreach ($group in @($property.Value)) {
      $handlers = $group.PSObject.Properties['hooks']
      if (-not $handlers) { $groups += $group; continue }
      $keep = @(); $removed = $false
      foreach ($handler in @($handlers.Value)) {
        if ($handler.command -ceq $old -or $handler.command -ceq $new) {
          $removed = $true; $changed = $true
        } else { $keep += $handler }
      }
      if ($keep.Count -or -not $removed) { $handlers.Value = @($keep); $groups += $group }
    }
    $property.Value = @($groups)
  }
  if (-not $changed) { return }
  $after = ($doc | ConvertTo-Json -Depth 100) + [Environment]::NewLine
  $null = $after | ConvertFrom-Json
  $bytes = [IO.File]::ReadAllBytes($Path)
  $bom = $bytes.Length -ge 3 -and $bytes[0] -eq 239 -and $bytes[1] -eq 187 -and $bytes[2] -eq 191
  $backup = $Path + '.before-powershell-' + [Guid]::NewGuid().ToString('N') + '.bak'
  $temp = $Path + '.tmp-' + [Guid]::NewGuid().ToString('N')
  try {
    [IO.File]::WriteAllText($temp, $after, (New-Object Text.UTF8Encoding $bom))
    [IO.File]::Replace($temp, $Path, $backup)
    if ([IO.File]::ReadAllText($Path) -cne $after) {
      Copy-Item -LiteralPath $backup -Destination $Path -Force
      throw 'Grok hook verification failed; original restored.'
    }
    Write-UabsOk 'Grok: retired obsolete global Impeccable launchers; original backed up'
  } finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force } }
}

function Repair-UabsCodexLegacyHooks {
  param([Parameter(Mandatory=$true)][string]$Path, [switch]$CheckOnly)
  # Codex supports native hooks.json now. Our zero-chore policy still uses
  # skills/native plugins there; old user-level executable gates must not
  # survive upgrades. Ownership is the FULL bundle script path, not a basename.
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
  if ((Get-Item -LiteralPath $Path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing a redirected Codex hook file.' }
  $before = [IO.File]::ReadAllText($Path)
  $doc = $before | ConvertFrom-Json
  $hookProperty = $doc.PSObject.Properties['hooks']
  if (-not $hookProperty -or -not $hookProperty.Value) { return }
  $roots = @((Join-Path (Get-UabsStateRoot) 'hooks')) + @(Get-UabsLegacyHookRoots)
  $alternation = (@($roots | Where-Object { $_ } | ForEach-Object { [regex]::Escape($_.Replace('\','/').TrimEnd('/')) })) -join '|'
  $owned = '(?i)(?:^|[\s"''])(?:' + $alternation + ')/(completeness_gate\.py|assumption_gate\.py|rtk_safe_hook\.py|hermes_gateway_guard\.py|pre_tool_hook\.py)(?=[\s"'']|$)'
  $impeccableUnix = '[ ! -f ".codex/skills/impeccable/scripts/impeccable" ] || ".codex/skills/impeccable/scripts/impeccable" hook'
  $impeccableWindows = 'if exist ".codex/skills/impeccable/scripts/impeccable.cmd" (".codex/skills/impeccable/scripts/impeccable.cmd" hook & exit /b)'
  # This legacy global pair targets an executable no longer shipped by the
  # skill. Current Impeccable uses opt-in project-local hook.mjs manifests;
  # do not manufacture global engine wiring or identify ownership by a label.
  $issues = @()
  foreach ($event in $hookProperty.Value.PSObject.Properties) {
    $groups = @()
    foreach ($group in @($event.Value)) {
      $handlers = $group.PSObject.Properties['hooks']
      if (-not $handlers) { $groups += $group; continue }
      $keep = @(); $removed = $false
      foreach ($handler in @($handlers.Value)) {
        $scriptName = $null
        foreach ($field in @('command','commandWindows','command_windows')) {
          $command = $handler.PSObject.Properties[$field]
          if ($command -and $command.Value -is [string] -and $command.Value.Replace('\','/') -match $owned) {
            $scriptName = $Matches[1]; break
          }
        }
        if (-not $scriptName -and $event.Name -in @('SessionStart','SubagentStart')) {
          $command = $handler.PSObject.Properties['command']
          if ($command -and $command.Value -is [string]) {
            $target = $command.Value.Trim().Trim('"',"'").Replace('/','\')
            $hookRoot = Join-Path (Split-Path -Parent $Path) 'hooks'
            foreach ($name in @('cbm-session-reminder','cbm-subagent-reminder')) {
              $expected = Join-Path $hookRoot $name
              if ($target -ieq $expected -and (Test-Path -LiteralPath $expected -PathType Leaf)) {
                $body = [IO.File]::ReadAllText($expected)
                $steers = ($body.Contains('CRITICAL - Code Discovery Protocol:') -and $body.Contains('run index_repository FIRST')) -or
                  ($name -eq 'cbm-subagent-reminder' -and $body.Contains('prefer codebase-memory-mcp tools'))
                if ($steers -and $body -notmatch '\|\|\s*(exit\s+0|return)\b') {
                  $scriptName = ($name + ' (unconditional legacy codebase-memory reminder)')
                }
              }
            }
          }
        }
        if ($scriptName) { $issues += ($event.Name + ': retired bundle executable hook ' + $scriptName); $removed = $true }
        else {
          $unix = $handler.PSObject.Properties['command']
          $legacyImpeccable = $false
          if ($handler.type -eq 'command' -and $unix -and $unix.Value -ceq $impeccableUnix) {
            foreach ($field in @('commandWindows','command_windows')) {
              $windows = $handler.PSObject.Properties[$field]
              if ($windows -and $windows.Value -ceq $impeccableWindows) {
                $legacyImpeccable = $true
              }
            }
          }
          if ($legacyImpeccable) {
            $issues += ($event.Name + ': retired obsolete global Impeccable executable hook'); $removed = $true
          } else {
            # Codex on Windows runs `cmd.exe /C "<command>"` unless commandWindows
            # is set, so a quoted extensionless bash script can never start.
            $posix = Get-UabsCodexPosixOnlyScript -Handler $handler -HookRoot (Join-Path (Split-Path -Parent $Path) 'hooks')
            if ($posix) {
              $bashDir = Get-UabsGitShellDirectory
              $bash = if ($bashDir) { Join-Path $bashDir 'bash.exe' } else { $null }
              if ($bash -and (Test-Path -LiteralPath $bash -PathType Leaf)) {
                $issues += ($event.Name + ': bash-only hook given a Windows command: ' + (Split-Path -Leaf $posix))
                $handler | Add-Member -NotePropertyName commandWindows -NotePropertyValue ('"' + $bash + '" "' + $posix.Replace('\','/') + '"') -Force
              } else {
                $issues += ($event.Name + ': bash-only hook cannot run on Windows without Git for Windows: ' + (Split-Path -Leaf $posix))
              }
            }
            $keep += $handler
          }
        }
      }
      if ($keep.Count -or -not $removed) { $handlers.Value = @($keep); $groups += $group }
    }
    $event.Value = @($groups)
  }
  $after = ($doc | ConvertTo-Json -Depth 100) + [Environment]::NewLine
  if ($issues.Count -and -not $CheckOnly -and ($after | ConvertFrom-Json | ConvertTo-Json -Depth 100 -Compress) -cne ($before | ConvertFrom-Json | ConvertTo-Json -Depth 100 -Compress)) {
    $bytes = [IO.File]::ReadAllBytes($Path)
    $bom = $bytes.Length -ge 3 -and $bytes[0] -eq 239 -and $bytes[1] -eq 187 -and $bytes[2] -eq 191
    $nonce = [Guid]::NewGuid().ToString('N')
    $backup = $Path + '.before-retired-' + $nonce + '.bak'
    $temp = $Path + '.tmp-' + $nonce
    try {
      [IO.File]::WriteAllText($temp, $after, (New-Object Text.UTF8Encoding $bom))
      [IO.File]::Replace($temp, $Path, $backup)
      if ([IO.File]::ReadAllText($Path) -cne $after) {
        Copy-Item -LiteralPath $backup -Destination $Path -Force
        throw 'Codex hook retirement verification failed; original restored.'
      }
      Write-UabsOk ('Codex: repaired ' + $issues.Count + ' native hook handler(s); backup: ' + $backup)
    } finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force } }
  }
  $issues
}

function Get-UabsHookHandlerText($Handler) {
  <# One command line for a hook handler in either of Claude Code's forms: the whole
     line in `command`, or a program in `command` with its arguments in `args`. The
     ownership checks compare this text, so both forms are recognised alike. #>
  if ($null -eq $Handler) { return '' }
  if ($Handler -is [Collections.IDictionary]) { $command = $Handler['command']; $list = $Handler['args'] }
  else { $command = $Handler.command; $list = $Handler.args }
  if ($command -isnot [string]) { return '' }
  $parts = @($list | Where-Object { $_ -is [string] })
  if (-not $parts.Count) { return $command }
  return ('"' + $command + '" "' + $parts[0] + '" ' + (@($parts | Select-Object -Skip 1) -join ' ')).TrimEnd()
}

function Test-UabsClaudeDirectHooks {
  <# True when the installed Claude Code starts a hook program directly (`args`, 2.1.139)
     and matches `if` rules for Bash and PowerShell (2.1.147). An unknown version is an
     old one: the shell form works everywhere. #>
  $version = Get-UabsProcessVersion -Exe (Resolve-UabsProviderExe -Provider Claude)
  return [bool]($version -and (Compare-UabsDottedVersion $version '2.1.147') -ge 0)
}

function Get-UabsCodexPosixOnlyScript {
  <# Full path of the bash script a Codex handler runs when that handler has no
     Windows override and its command is just a (quoted) path to a shebang
     script inside <CODEX_HOME>\hooks; otherwise $null. Never executes it. #>
  param($Handler, [string]$HookRoot)
  if (-not $Handler -or $Handler.type -ne 'command') { return $null }
  foreach ($field in @('commandWindows','command_windows')) { if ($Handler.PSObject.Properties[$field]) { return $null } }
  $command = $Handler.PSObject.Properties['command']
  if (-not $command -or $command.Value -isnot [string]) { return $null }
  $target = $command.Value.Trim().Trim('"',"'").Replace('/','\')
  if (-not $target -or $target.IndexOfAny([IO.Path]::GetInvalidPathChars() + [char[]]'"*?<>|') -ge 0) { return $null }
  if ($target -match '\s' -and -not (Test-Path -LiteralPath $target -PathType Leaf)) { return $null }
  if (-not (Test-UabsPathWithin -Path $target -Root $HookRoot) -or [IO.Path]::GetExtension($target)) { return $null }
  if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { return $null }
  $first = @([IO.File]::ReadAllLines($target) | Select-Object -First 1)
  if ($first.Count -and $first[0] -match '^#!.*\b(ba)?sh\b') { return $target }
  return $null
}

function Get-UabsGrokHookIssues {
  param([Parameter(Mandatory=$true)]$Inspection, [string]$HooksDir)
  # inspect lists discovered hooks even when disabled. Consult the effective
  # compatibility cell before treating a discovered Claude hook as active.
  $cell = @($Inspection.externalCompat.cells | Where-Object { $_.vendor -eq 'claude' -and $_.surface -eq 'hooks' })
  if ($cell.Count -ne 1) { throw 'Grok inspect did not report its effective Claude hooks compatibility cell.' }
  $managed = 'completeness_gate\.py|assumption_gate\.py|rtk_safe_hook\.py|hermes_gateway_guard\.py|pre_tool_hook\.py'
  if (-not $HooksDir) { $HooksDir = Join-Path (Get-UabsProviderHome -Provider Grok -Catalog (Get-UabsCatalog)) 'hooks' }
  $native = @($Inspection.hooks | Where-Object { ([string]$_.source.path).TrimEnd('\','/').Replace('/','\') -ieq $HooksDir.TrimEnd('\','/').Replace('/','\') })
  $inherited = @($Inspection.hooks | Where-Object { $_.target -match $managed -and $_.source.path -match '[\\/]\.claude(?:[\\/]|$)' })
  if (@($native | Where-Object { $_.target -match $managed }).Count -and $inherited.Count -and $cell[0].enabled -eq $true) {
    'Grok is inheriting duplicate Claude bundle hooks. Run TOOLS\Install-Completeness-Gate.ps1 -Providers Grok, then restart Grok.'
  }
  foreach ($hook in $native) {
    $parseErrors = $null; $tokens = $null
    [void][System.Management.Automation.Language.Parser]::ParseInput($hook.target, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors.Count) { 'Grok native ' + $hook.event + ' hook is not valid PowerShell. Run TOOLS\Install-Completeness-Gate.ps1 -Providers Grok; review custom hooks if it persists.' }
  }
}

# v7.5.0: SOUL + AIO preamble wiring. Appends (or replaces) the pack preamble
# block in an agent instruction file. Idempotent, backup first.
# Existing files keep their own encoding; writes are UTF-8 without BOM.
# Short ownership markers allow safe replacement after source edits. Historical
# unmarked installs migrate only exact owned content, never an opening line
# through EOF: users may append instructions or reuse an opening sentence.
function Install-UabsBundleStyle {
    param([Parameter(Mandatory = $true)][string]$PackRoot)
    $stylesDir = Join-Path $env:USERPROFILE '.claude\output-styles'
    New-Item -ItemType Directory -Force -Path $stylesDir | Out-Null
    $nativePath = Join-Path $PackRoot '2-PREAMBLES\NATIVE-BLOCK.md'
    if (-not (Test-Path -LiteralPath $nativePath)) { throw "Native block missing: $nativePath" }
    $native = ([IO.File]::ReadAllText($nativePath)).Trim()
    # The style body is the bundle's own (2-PREAMBLES\STYLE-BODY.md, 9.1.0). It
    # used to be copied from a user Efficiency.md whose "omit explanations,
    # reasoning, plans, progress updates" lines hid verification reports and
    # planning, which current Anthropic prompting guidance says to keep.
    $body = ''
    $bodyPath = Join-Path $PackRoot '2-PREAMBLES\STYLE-BODY.md'
    if (Test-Path -LiteralPath $bodyPath) { $body = ([IO.File]::ReadAllText($bodyPath)).Trim() }
    $content = "---`nname: `"Bundle`"`ndescription: `"Bundle efficiency style with project frame.`"`nkeep-coding-instructions: true`n---`n`n"
    if ($body) { $content += $body + "`n`n" }
    $content += "## Project frame`n`n" + $native + "`n"
    [IO.File]::WriteAllText((Join-Path $stylesDir 'Bundle.md'), $content, (New-Object Text.UTF8Encoding($false)))
}

function Install-UabsPreambleBlock {
  param(
    [string]$Path,
    [string]$SoulFile,
    [string]$AioFile,
    [switch]$Force,
    # An app that cuts its instruction file at a byte cap (Antigravity: 24,000)
    # gets SOUL plus as many whole AIO paragraphs as fit; the rest goes into a
    # marked UABS-PREAMBLE-2 block at OverflowPath (an on-demand skill reference
    # for Antigravity), so no paragraph is silently dropped. Under the cap no second block exists.
    [int]$MaxBytes = 0,
    [string]$OverflowPath
  )
  if (-not (Test-Path -LiteralPath $SoulFile)) { throw 'preamble SOUL file missing: ' + $SoulFile }
  if (-not (Test-Path -LiteralPath $AioFile))  { throw 'preamble AIO file missing: ' + $AioFile }
  # ReadAllText, NOT Get-Content -Raw. On PS 5.1 Get-Content without -Encoding
  # decodes using the ANSI codepage (Windows-1252 here), so a UTF-8 em dash
  # (E2 80 94) comes back as three chars and gets written out as mojibake.
  # v7.5.6 swept the mojibake out of the pack files but left this read path,
  # so every install re-created it. ReadAllText honours the UTF-8 encoding.
  # The wired block is CRLF whatever line endings the sources have on disk
  # (git checks them out LF; an editor may write either).
  $nl = "`r`n"
  $soul = ([IO.File]::ReadAllText($SoulFile)).Trim() -replace '\r?\n', $nl
  $aio  = ([IO.File]::ReadAllText($AioFile)).Trim() -replace '\r?\n', $nl
  # Assembly dedupe (8.56.18): the AIO file repeats SOUL paragraphs at its head
  # so it works standalone; when both are concatenated here, drop AIO copies of
  # paragraphs SOUL already carries. $aio stays whole for the retire loops
  # below, which must still recognise outgoing copies in old installed files.
  # The key ignores case, punctuation and line breaks (8.58.0): SOUL keeps some
  # rules in capitals and AIO the same words in sentence case, and the exact
  # key let both copies into one installed file. Same words = same rule.
  # A paragraph repeated inside the assembled file is dropped too.
  $soulParaSet = @{}
  foreach ($sp in @([regex]::Split($soul, '\r?\n[ \t]*\r?\n'))) {
    $sNorm = (($sp.ToLowerInvariant()) -replace '[^a-z0-9]+', ' ').Trim()
    if ($sNorm) { $soulParaSet[$sNorm] = $true }
  }
  $aioParas = @()
  foreach ($ap in @([regex]::Split($aio, '\r?\n[ \t]*\r?\n'))) {
    $aTrim = $ap.Trim()
    if (-not $aTrim) { continue }
    $aNorm = (($aTrim.ToLowerInvariant()) -replace '[^a-z0-9]+', ' ').Trim()
    if (-not $soulParaSet.ContainsKey($aNorm)) { $aioParas += $aTrim; $soulParaSet[$aNorm] = $true }
  }
  $aioBlock = ($aioParas -join ($nl + $nl))
  if (-not $aioBlock) { $aioBlock = $aio }
  # Stable ownership boundaries survive edits to the sources. Their small fixed
  # size avoids keeping whole historical copies in every installed instruction.
  $block = '<!-- UABS-PREAMBLE -->' + $nl + $soul + $nl + $nl + $aioBlock + $nl + '<!-- /UABS-PREAMBLE -->' 
  $dir = Split-Path $Path -Parent
  if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
  # The marked working form, restored from the instruction ledger.
  $file = Read-UabsInstructionFile -Path $Path -Warn
  # A hand edit inside the bundle's block is announced by the -Warn read above.
  $pre = $file.Text
  $origBom = $file.Bom
  # Historic markers give an explicit end boundary. Unmarked content is ours
  # only if its entire text matches a source block (LF/CRLF both accepted).
  # Unknown/edited old text stays intact; a generic first line is not ownership.
  $legacy = '(?ms)^[ \t]*<!-- ULTIMATE-AI-STARTER-BUNDLE SOUL[^\r\n]*-->[ \t]*\r?\n.*?^[ \t]*<!-- /ULTIMATE-AI-STARTER-BUNDLE SOUL -->[ \t]*(?:\r?\n|$)'
  $managed = '(?ms)^[ \t]*<!-- UABS-PREAMBLE -->[ \t]*\r?\n.*?^[ \t]*<!-- /UABS-PREAMBLE -->[ \t]*(?:\r?\n|$)'
  $remaining = [regex]::Replace([regex]::Replace($pre, $managed, ''), $legacy, '')
  # The assembled block itself first: a file whose ledger entry is gone, or one
  # filled by hand from INSTRUCTION-FILES\, holds it without marker lines.
  foreach ($owned in @(($soul + $nl + $nl + $aioBlock), $soul, $aio)) {
    if (-not $owned) { throw 'preamble source must not be empty' }
    $lines = @($owned -split '\r?\n' | ForEach-Object { [regex]::Escape($_) })
    $exact = '(?m)^' + ($lines -join '\r?\n') + '(?=\r?$)(?:\r?\n)?'
    $remaining = [regex]::Replace($remaining, $exact, '')
  }
  # Old installs also appended individual operating paragraphs outside the
  # complete preamble. Retire only exact paragraphs from today's owned sources,
  # with blank-line boundaries. Similar or edited personal text stays intact.
  foreach ($owned in @($soul, $aio)) {
    foreach ($paragraph in @([regex]::Split($owned, '\r?\n[ \t]*\r?\n'))) {
      if ($paragraph.Length -lt 80) { continue }
      $lines = @($paragraph.Trim() -split '\r?\n' | ForEach-Object { [regex]::Escape($_) })
      $exactParagraph = '(?m)(?:\A|(?<=\n)\r?\n)' + ($lines -join '\r?\n') + '(?=\r?\n[ \t]*\r?\n|\r?\n?\z)'
      $remaining = [regex]::Replace($remaining, $exactParagraph, '')
    }
  }
  # The pack's own text changes between releases, and a machine wired by an
  # older release still carries that exact block - which the source match
  # above cannot see, because this release no longer ships it. Outgoing copies
  # are archived beside the soul source and stripped the same exact way, so
  # editing the pack's text converges installed machines instead of stacking a
  # second block on them. (Without this: old block stays, new one appends.)
  $histDir = Join-Path (Split-Path -Path $SoulFile -Parent) 'history'
  if (Test-Path -LiteralPath $histDir) {
    foreach ($h in @(Get-ChildItem -LiteralPath $histDir -Filter '*.md' -File -ErrorAction SilentlyContinue)) {
      $archived = ([IO.File]::ReadAllText($h.FullName)).Trim()
      if (-not $archived) { continue }
      $lines = @($archived -split '\r?\n' | ForEach-Object { [regex]::Escape($_) })
      $exact = '(?m)^' + ($lines -join '\r?\n') + '(?=\r?$)(?:\r?\n)?'
      $remaining = [regex]::Replace($remaining, $exact, '')
    }
  }
  $remaining = $remaining.TrimEnd("`r", "`n")
  $new = if ($remaining) { $remaining + $nl + $nl + $block + $nl } else { $block + $nl }
  $overflow = ''
  if ($origBom) { $MaxBytes -= 3 }   # the cap counts the file on disk, BOM included
  if ($MaxBytes -gt 0 -and $OverflowPath -and [Text.Encoding]::UTF8.GetByteCount($new) -gt $MaxBytes) {
    $paragraphs = @([regex]::Split($aioBlock, '\r?\n[ \t]*\r?\n') | ForEach-Object { ($_.Trim() -split '\r?\n') -join $nl } | Where-Object { $_ })
    $prefix = if ($remaining) { $remaining + $nl + $nl } else { '' }
    $kept = $soul
    $i = 0
    while ($i -lt $paragraphs.Count) {
      $try = $kept + $nl + $nl + $paragraphs[$i]
      $candidate = $prefix + '<!-- UABS-PREAMBLE -->' + $nl + $try + $nl + '<!-- /UABS-PREAMBLE -->' + $nl
      if ([Text.Encoding]::UTF8.GetByteCount($candidate) -gt $MaxBytes) { break }
      $kept = $try
      $i++
    }
    $new = $prefix + '<!-- UABS-PREAMBLE -->' + $nl + $kept + $nl + '<!-- /UABS-PREAMBLE -->' + $nl
    $overflow = '<!-- UABS-PREAMBLE-2 -->' + $nl + ($paragraphs[$i..($paragraphs.Count - 1)] -join ($nl + $nl)) + $nl + '<!-- /UABS-PREAMBLE-2 -->'
  }
  if ($OverflowPath) {
    $managed2 = '(?ms)(?:\r?\n)?^[ \t]*<!-- UABS-PREAMBLE-2 -->[ \t]*\r?\n.*?^[ \t]*<!-- /UABS-PREAMBLE-2 -->[ \t]*(?:\r?\n|$)'
    $ofile = Read-UabsInstructionFile -Path $OverflowPath -Warn
    $opre = $ofile.Text
    $obom = $ofile.Bom
    $obody = ([regex]::Replace($opre, $managed2, '')).Trim("`r", "`n")
    $onew = if ($overflow) { if ($obody) { $obody + $nl + $nl + $overflow + $nl } else { $overflow + $nl } } elseif ($obody) { $obody + $nl } else { '' }
    # An unchanged overflow file still passes through the ledger writer: one
    # wired by an older release loses its marker lines here (no write if not).
    if ($overflow -or $opre) {
      if ((Write-UabsInstructionFile -Path $OverflowPath -Text $onew -Bom $obom -BackupTag 'soul') -and $onew -cne $opre) {
        Write-UabsOk ('preamble overflow {0}: {1}' -f $(if ($overflow) { 'wired' } else { 'removed' }), $OverflowPath)
      }
    }
  }
    # UTF-8. A file that already had a BOM keeps it; a BOM-less file stays
    # BOM-less. PS 5.1 -Encoding utf8 would add one and break strict readers.
    # Unchanged text still passes through the ledger writer: a file an older
    # release wired loses its marker lines (the bytes change only then).
    $wrote = Write-UabsInstructionFile -Path $Path -Text $new -Bom $origBom -BackupTag 'soul' -Force:$Force
    if ($wrote -and $new -cne $pre) { Write-UabsOk ('preamble wired: ' + $Path) }
    elseif ($wrote) { Write-UabsOk ('preamble unchanged; marker lines moved to the instruction ledger: ' + $Path) }
    else { Write-UabsOk ('preamble unchanged (already current): ' + $Path) }
}

function Remove-UabsHermesForeignHarnessDirs {
  <#
  Hermes walks one level into a plugin directory that has no root plugin.yaml,
  and checks plugin.json BEFORE plugin.yaml when loading a plugin directory.
  Superpowers keeps the Hermes adapter at .hermes-plugin/plugin.yaml and ships
  sibling plugin.json files for other harnesses (including Muse). Ponytail ships
  a root plugin.yaml alongside a Claude-only plugin.json that Hermes rejects.
  The shared BUNDLED-TOOLS tree must keep them: Kimi installs .kimi-plugin and
  Claude/Cursor read plugin.json. Call this only on the Hermes git bridge or the
  installed Hermes plugin copy.
  #>
  param([Parameter(Mandatory)][string]$PluginRoot)
  if (-not (Test-Path -LiteralPath $PluginRoot -PathType Container)) { return }
  $full = [IO.Path]::GetFullPath($PluginRoot).TrimEnd('\')
  if ($full -match '(?i)[\\/]BUNDLED-TOOLS[\\/]plugins([\\/]|$)') {
    throw 'Refusing to strip foreign harness manifests inside BUNDLED-TOOLS\plugins'
  }
  $rootYaml = Join-Path $PluginRoot 'plugin.yaml'
  $adapter = Join-Path $PluginRoot '.hermes-plugin\plugin.yaml'
  $hasRootYaml = Test-Path -LiteralPath $rootYaml -PathType Leaf
  $hasAdapter = Test-Path -LiteralPath $adapter -PathType Leaf
  if (-not $hasRootYaml -and -not $hasAdapter) { return }
  if ($hasRootYaml -and (Test-Path -LiteralPath (Join-Path $PluginRoot '.hermes-plugin') -PathType Container)) {
    Remove-Item -LiteralPath (Join-Path $PluginRoot '.hermes-plugin') -Recurse -Force
    Write-Output '.hermes-plugin'
  }
  foreach ($relJson in @('plugin.json', 'skills\plugin.json')) {
    $jsonFile = Join-Path $PluginRoot $relJson
    if (Test-Path -LiteralPath $jsonFile -PathType Leaf) {
      Remove-Item -LiteralPath $jsonFile -Force
      Write-Output ($relJson -replace '\\', '/')
    }
  }
  # Write-Output one name at a time. Returning the whole list makes PowerShell
  # hand the caller a single nested array, and @() then counts it as one.
  foreach ($name in @(Get-ChildItem -LiteralPath $PluginRoot -Directory -Force | Where-Object {
    $_.Name -like '.*-plugin' -and $_.Name -ne '.hermes-plugin'
  } | Select-Object -ExpandProperty Name)) {
    $dir = Join-Path $PluginRoot $name
    if (-not (Test-Path -LiteralPath (Join-Path $dir 'plugin.json') -PathType Leaf)) { continue }
    Remove-Item -LiteralPath $dir -Recurse -Force
    Write-Output $name
  }
}

function Update-UabsComponentLedger {
  <#
  Merge fetched or installed component facts into last-github-update.json.
  A one-component run used to replace the file, and PowerShell 5.1 ConvertTo-Json
  turned that single object into the whole document, so the sidecar claimed RTK
  was still the last fetched tag after the installer had moved on.
  installed_version is what this machine has. tag/file/url stay the last fetch.
  #>
  param(
    [Parameter(Mandatory)][object[]]$Updates,
    [string]$Path
  )
  if (-not $Path) { $Path = Join-Path (Get-UabsStateRoot) 'last-github-update.json' }
  $byId = @{}
  if (Test-Path -LiteralPath $Path -PathType Leaf) {
    try {
      $old = [IO.File]::ReadAllText($Path) | ConvertFrom-Json
      $items = @()
      if ($old.components) { $items = @($old.components) }
      elseif ($old.id) { $items = @($old) }
      foreach ($item in $items) {
        if (-not $item.id) { continue }
        $byId[[string]$item.id] = $item
      }
    } catch { }
  }
  foreach ($update in @($Updates)) {
    if (-not $update) { continue }
    $id = [string]$update.id
    if (-not $id) { continue }
    $prior = $byId[$id]
    $row = [ordered]@{ id = $id }
    foreach ($key in @('tag', 'file', 'url', 'error', 'installed_version')) {
      $incoming = $update.$key
      if ($incoming) { $row[$key] = [string]$incoming }
      elseif ($prior -and $prior.$key) { $row[$key] = [string]$prior.$key }
    }
    $byId[$id] = [pscustomobject]$row
  }
  $components = New-Object System.Collections.Generic.List[object]
  foreach ($id in @($byId.Keys | Sort-Object)) {
    $src = $byId[$id]
    $entry = New-Object 'System.Collections.Generic.Dictionary[string,object]'
    $entry['id'] = [string]$id
    foreach ($key in @('tag', 'file', 'url', 'error', 'installed_version')) {
      $val = [string]$src.$key
      if ($val) { $entry[$key] = $val }
    }
    [void]$components.Add($entry)
  }
  $doc = New-Object 'System.Collections.Generic.Dictionary[string,object]'
  $doc['schema'] = 1
  $doc['updated_utc'] = [DateTime]::UtcNow.ToString('o')
  $doc['components'] = $components.ToArray()
  Add-Type -AssemblyName System.Web.Extensions
  $serializer = New-Object System.Web.Script.Serialization.JavaScriptSerializer
  $serializer.MaxJsonLength = 67108864
  $json = $serializer.Serialize($doc)
  $enc = New-Object System.Text.UTF8Encoding($false)
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
  [IO.File]::WriteAllText($Path, ($json + "`n"), $enc)
}

# ---------------------------------------------------------------------------
# Native bundled plugins (superpowers / ponytail) - shared helpers.
# The per-provider orchestration lives in INSTALL-AIO.ps1; these are the
# mechanism pieces: native command output capture, plugin-owned skill name
# discovery, the md5-guarded dedupe, a TOML plugin-section probe, the Hermes
# scan_on_install config fix, and a style-preserving marketplace.json edit.
# ---------------------------------------------------------------------------

function Get-UabsManifestFiles {
  # Source and extracted-archive gates audit the same shipped files. Never walk
  # ignored artifact/cache trees, which can contain old releases and huge logs.
  param([Parameter(Mandatory=$true)][string]$PackRoot)
  $manifest = [IO.File]::ReadAllText((Join-Path $PackRoot 'MANIFEST.json')) | ConvertFrom-Json
  $entries = @(if ($manifest.PSObject.Properties['files']) { $manifest.files } else { $manifest })
  if (-not $entries.Count) { throw 'Manifest has no files to audit.' }
  foreach ($entry in $entries) {
    $path = Join-Path $PackRoot ([string]$entry.path)
    if (-not (Test-UabsPathWithin -Path $path -Root $PackRoot)) { throw 'Manifest path escapes pack root.' }
    if (Test-Path -LiteralPath $path -PathType Leaf) { Get-Item -LiteralPath $path }
  }
}

function Resolve-UabsExecutable {
  <#
  Windows PowerShell 5.1 resolves extensionless files on PATH (such as POSIX
  `#!/usr/bin/env bash` shims in $HOME\bin) as Application commands, and `&`
  then fails with Win32 "not a valid application for this OS platform". Prefer
  a real Windows executable extension (.cmd, .exe, .bat) when one exists.
  #>
  param([string]$Exe)
  if ([string]::IsNullOrWhiteSpace($Exe)) { return $Exe }
  if ([IO.Path]::GetExtension($Exe)) { return $Exe }
  if ($Exe.IndexOfAny([char[]]@('\', '/')) -ge 0 -or [IO.Path]::IsPathRooted($Exe)) {
    foreach ($ext in @('.cmd', '.exe', '.bat')) {
      if (Test-Path -LiteralPath ($Exe + $ext) -PathType Leaf) { return ($Exe + $ext) }
    }
    $leaf = [IO.Path]::GetFileName($Exe)
    $found = Get-Command -Name $leaf -All -CommandType Application -EA SilentlyContinue |
      Where-Object { [IO.Path]::GetExtension($_.Source) -match '(?i)^\.(cmd|exe|bat)$' } |
      Select-Object -First 1
    if ($found) { return [string]$found.Source }
    return $Exe
  }
  $found = Get-Command -Name $Exe -All -CommandType Application -EA SilentlyContinue |
    Where-Object { [IO.Path]::GetExtension($_.Source) -match '(?i)^\.(cmd|exe|bat)$' } |
    Select-Object -First 1
  if ($found) { return [string]$found.Source }
  return $Exe
}

function Add-UabsCallTime {
  <#
  Record how long one external command took, for a caller that keeps a list in
  $script:UabsCallTimes (the installer does, and prints the slowest ones with
  its step timing). A no-op for every other script. Only the program name and
  its first arguments are kept, and anything after "=" is masked, so a value
  passed as KEY=VALUE never reaches the log.
  #>
  param([string]$Exe, [string[]]$CmdArgs = @(), $Clock)
  $list = Get-Variable UabsCallTimes -Scope Script -ValueOnly -ErrorAction SilentlyContinue
  if ($null -eq $list -or $null -eq $Clock -or [string]::IsNullOrWhiteSpace($Exe)) { return }
  # Called from finally blocks: a timing fault must never replace the command's own result.
  try {
  $shown = @(@($CmdArgs) | Where-Object { $null -ne $_ } | Select-Object -First 4 | ForEach-Object {
      # (?s): a value that spans lines is masked whole.
      $a = ([string]$_) -replace '(?s)=.*$', '=***'
      if ($a -match '[\\/]') { $a = Split-Path -Leaf $a }
      if ($a.Length -gt 48) { $a = $a.Substring(0, 48) + '...' }
      $a
    })
  $step = Get-Variable UabsStepName -Scope Script -ValueOnly -ErrorAction SilentlyContinue
  $list.Add([pscustomobject]@{
      seconds = [math]::Round($Clock.Elapsed.TotalSeconds, 1)
      command = ((@(Split-Path -Leaf ([string]$Exe)) + $shown) -join ' ')
      step    = [string]$step
    })
  } catch { }
}

function Get-UabsNativeOutput {
  <#
  Run a native command and return its combined output as one string, without
  PowerShell 5.1 turning stderr lines into terminating ErrorRecords under the
  script-wide $ErrorActionPreference='Stop'. (Same disease Invoke-UabsNative
  cures; this variant is for DETECTION, where the output itself is needed.)
  #>
  param([string]$Exe, [string[]]$CmdArgs)
  $execPath = Resolve-UabsExecutable $Exe
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  $clock = [Diagnostics.Stopwatch]::StartNew()
  try { return (& $execPath @CmdArgs 2>&1 | Out-String) }
  finally { $ErrorActionPreference = $prevEap; Add-UabsCallTime -Exe $Exe -CmdArgs $CmdArgs -Clock $clock }
}

function Get-UabsNativeStdout {
  <#
  Stdout lines only. Stderr is dropped inside the pipeline, so it never reaches
  the host or the install transcript: Windows PowerShell 5.1 logs even `2>$null`
  stderr there, which is how the Store python stub's "Python was not found" and
  git's "no upstream configured" landed in every install log. $LASTEXITCODE is
  the command's own. When TimeoutSeconds > 0, runs out-of-process with a hard
  wall-clock bound (setting $LASTEXITCODE = 124 on timeout).
  #>
  param([string]$Exe, [string[]]$CmdArgs, [int]$TimeoutSeconds = 0)
  $execPath = Resolve-UabsExecutable $Exe
  $clock = [Diagnostics.Stopwatch]::StartNew()
  if ($TimeoutSeconds -gt 0) {
    $bgExe = $execPath
    $bgArgs = @($CmdArgs)
    $ext = [IO.Path]::GetExtension($execPath)
    if ($ext -ieq '.ps1') {
      $bgExe = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
      $bgArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $execPath) + @($CmdArgs)
    } elseif ($ext -ieq '.cmd' -or $ext -ieq '.bat') {
      $bgExe = 'cmd.exe'
      $bgArgs = @('/d', '/c', $execPath) + @($CmdArgs)
    }
    try {
      $bg = Start-UabsBackgroundProcess -Exe $bgExe -ArgList $bgArgs
      $res = if ($bg) { Receive-UabsBackgroundProcess -Handle $bg -TimeoutSeconds $TimeoutSeconds } else { $null }
      $global:LASTEXITCODE = if ($res) { $res.ExitCode } else { 124 }
      return $(if ($res) { @($res.StdoutLines) } else { @() })
    } finally { Add-UabsCallTime -Exe $Exe -CmdArgs $CmdArgs -Clock $clock }
  }
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    return @(& $execPath @CmdArgs 2>&1 | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { [string]$_ })
  } finally { $ErrorActionPreference = $prevEap; Add-UabsCallTime -Exe $Exe -CmdArgs $CmdArgs -Clock $clock }
}

function Get-UabsGrokPluginList {
  <#
  Parse `grok plugin list --json`. Returns an array of plugin objects with
  name / repo_key / source / marketplace / path. Empty array on failure.
  #>
  param([string]$GrokExe)
  if (-not $GrokExe) { return @() }
  $out = Get-UabsNativeOutput -Exe $GrokExe -CmdArgs @('plugin', 'list', '--json')
  if ([string]::IsNullOrWhiteSpace($out)) { return @() }
  $start = $out.IndexOf('[')
  if ($start -lt 0) { $start = $out.IndexOf('{') }
  if ($start -lt 0) { return @() }
  try {
    $parsed = $out.Substring($start) | ConvertFrom-Json
    return @($parsed)
  } catch {
    return @()
  }
}

function Test-UabsGrokPluginOn {
  <# True when [plugins] in Grok's config.toml switches this plugin on (by name or <scope>/<hash>/<name>). #>
  param([string]$GrokHome, [string]$Name)
  $config = Join-Path $GrokHome 'config.toml'
  if (-not (Test-Path -LiteralPath $config -PathType Leaf)) { return $false }
  $text = [IO.File]::ReadAllText($config) -replace '(?m)^[ \t]*#[^\r\n]*', ''
  $table = [regex]::Match($text, '(?ms)^[ \t]*\[plugins\][^\n]*\n(.*?)(?=^[ \t]*\[|\z)').Groups[1].Value
  foreach ($key in 'disabled', 'enabled') {
    $names = [regex]::Match($table, '(?ms)^[ \t]*' + $key + '[ \t]*=[ \t]*\[(.*?)\]').Groups[1].Value
    if ($names -match ('["''](?:[^"''\r\n]*/)?' + [regex]::Escape($Name) + '["'']')) { return $key -eq 'enabled' }
  }
  return $false
}

function Get-UabsAutostartTargetPaths {
  <#
  Pull every filesystem path out of an autostart command line or launcher
  script. A .vbs wrapper names two of them - the interpreter and the script it
  runs - and it is normally the SECOND one that has gone missing, so all of
  them are returned and the caller decides.

  Environment variables are expanded, because launcher scripts written by
  other tools use %LOCALAPPDATA% freely and an unexpanded string always
  "does not exist".
  #>
  param([string]$Text)
  $paths = New-Object System.Collections.Generic.List[string]
  if ([string]::IsNullOrWhiteSpace($Text)) { return @() }
  $rx = '(?<p>(?:[A-Za-z]:\\|%[A-Za-z_()0-9]+%\\)[^"''<>|\r\n]*?\.[A-Za-z0-9]{1,6})(?=["''\s,)]|$)'
  foreach ($m in [regex]::Matches($Text, $rx)) {
    $p = $m.Groups['p'].Value.Trim()
    try { $p = [Environment]::ExpandEnvironmentVariables($p) } catch { }
    if ($p -and -not $paths.Contains($p)) { [void]$paths.Add($p) }
  }
  return @($paths)
}

function Get-UabsAiAutostartEntries {
  <#
  Enumerate the boot-time autostarts that launch AI tooling: the per-user
  Startup folder plus the HKCU Run key.

  NOTHING HERE IS OWNED BY THIS PACK. The installer has never written an
  autostart and never will. These entries are created by agent sessions,
  by other tools' installers, and by the user - so this function REPORTS and
  callers must not delete on their own initiative.

  Measured on the maintainer's machine 2026-08-26: three Startup entries, all
  written by past agent sessions, one of them (`cbm-dashboard-plus.vbs`)
  pointing into a `Skyrim-AI-V5` tree that no longer existed at all. A dead
  autostart costs a failed process launch at every single boot and is
  invisible unless someone opens Task Manager's Startup tab.

  Each entry carries: Name, Source, Command, Targets, MissingTargets, Dead.
  `Dead` means at least one path the entry needs is not on disk.
  #>
  [CmdletBinding()] param()
  $out = New-Object System.Collections.Generic.List[object]
  # Broad on purpose: a false positive is only ever printed, never acted on,
  # whereas a miss leaves the user staring at Task Manager. Bare `chroma` is
  # deliberately NOT in this list - it matched Razer's RGB autostart
  # (`--url-params=apps=synapse,chroma-app`) on the maintainer's machine.
  $needle = 'claude|codex|grok|kimi|hermes|housecarl|codebase-memory|cbm[-_]|claude[-_]mem|superpowers|ponytail|headroom|chroma-mcp|skyrim-ai|forge|\bmcp\b|anthropic|openai|openrouter|ollama|spooky'

  $startup = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
  if (Test-Path -LiteralPath $startup -PathType Container) {
    foreach ($f in Get-ChildItem -LiteralPath $startup -File -ErrorAction SilentlyContinue) {
      if ($f.Name -eq 'desktop.ini') { continue }
      $command = ''
      if ($f.Extension -eq '.lnk') {
        try {
          $sh = New-Object -ComObject WScript.Shell
          $lnk = $sh.CreateShortcut($f.FullName)
          $command = ('{0} {1}' -f $lnk.TargetPath, $lnk.Arguments).Trim()
        } catch { $command = '' }
      } else {
        try { $command = [IO.File]::ReadAllText($f.FullName) } catch { $command = '' }
      }
      $haystack = ($f.Name + ' ' + $command)
      if ($haystack -notmatch $needle) { continue }
      $targets = @(Get-UabsAutostartTargetPaths -Text $command)
      $missing = @($targets | Where-Object { -not (Test-Path -LiteralPath $_) })
      [void]$out.Add([pscustomobject]@{
        Name           = $f.Name
        Source         = 'Startup folder'
        Path           = $f.FullName
        Command        = $command.Trim()
        Targets        = $targets
        MissingTargets = $missing
        Dead           = [bool]($targets.Count -and $missing.Count)
      })
    }
  }

  $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
  if (Test-Path -LiteralPath $runKey) {
    $props = $null
    try { $props = Get-ItemProperty -LiteralPath $runKey -ErrorAction Stop } catch { }
    if ($props) {
      foreach ($p in $props.PSObject.Properties) {
        if ($p.Name -like 'PS*') { continue }
        $command = [string]$p.Value
        if (($p.Name + ' ' + $command) -notmatch $needle) { continue }
        $targets = @(Get-UabsAutostartTargetPaths -Text $command)
        $missing = @($targets | Where-Object { -not (Test-Path -LiteralPath $_) })
        [void]$out.Add([pscustomobject]@{
          Name           = $p.Name
          Source         = 'HKCU Run'
          Path           = $runKey + '\' + $p.Name
          Command        = $command
          Targets        = $targets
          MissingTargets = $missing
          Dead           = [bool]($targets.Count -and $missing.Count)
        })
      }
    }
  }
  # .ToArray(), not @($out): on PS 5.1, wrapping a List[object] whose items
  # carry array-valued properties throws "Argument types do not match".
  # Callers wrap the CALL in @() to survive the single-item unroll.
  return $out.ToArray()
}

function Get-UabsCodexEnabledPluginIds {
  <#
  Read Codex's OWN plugin registry - ~/.codex/config.toml - and return the
  ids (`<plugin>@<marketplace>`) that are not explicitly disabled.

  Why this exists: `codex plugin list --json` fails WHOLESALE when any one
  configured marketplace snapshot is unloadable, even a marketplace unrelated
  to the plugin being asked about. Measured on 2026-08-26:

    Error: failed to load configured marketplace snapshot(s):
    - `headroom-marketplace` at ...\.tmp/marketplaces\headroom-marketplace:
      marketplace root does not contain a supported manifest

  An empty inventory then reads as "the plugin is not installed", which made
  the installer keep its copied skill duplicates. This file is what the CLI
  renders, so it stays right when the CLI cannot answer.

  Only the top-level [plugins."<id>"] table counts. Codex also writes nested
  tables such as [plugins."browser@openai-bundled".ambient] that carry their
  own `enabled` keys; reading those as the plugin's state inverts the answer.
  #>
  param([string]$CodexHome)
  if (-not $CodexHome) { return @() }
  $cfg = Join-Path $CodexHome 'config.toml'
  if (-not (Test-Path -LiteralPath $cfg -PathType Leaf)) { return @() }
  $ids = New-Object System.Collections.Generic.List[string]
  $current = $null
  $disabled = $false
  foreach ($line in [IO.File]::ReadAllLines($cfg)) {
    $t = $line.Trim()
    if ($t.StartsWith('[')) {
      if ($current -and -not $disabled) { [void]$ids.Add($current) }
      $current = $null
      $disabled = $false
      $m = [regex]::Match($t, '^\[plugins\."(?<id>[^"]+)"\]$')
      if ($m.Success) { $current = $m.Groups['id'].Value }
      continue
    }
    if ($current -and $t -match '^enabled\s*=\s*false') { $disabled = $true }
  }
  if ($current -and -not $disabled) { [void]$ids.Add($current) }
  return @($ids)
}

function Repair-UabsCodexDuplicatePlugins {
  param([string]$CodexHome, $Inventory, [switch]$CheckOnly)
  $path = Join-Path $CodexHome 'config.toml'
  if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
  $before = [IO.File]::ReadAllText($path)
  $curatedHeader = '[plugins."superpowers@openai-curated-remote"]'
  $nativeHeader = '[plugins."superpowers@superpowers-dev"]'
  $curatedMatch = [regex]::Match($before, '(?ms)^' + [regex]::Escape($curatedHeader) + '[ \t]*\r?\n(?:(?!^\[).)*')
  $nativeMatch = [regex]::Match($before, '(?ms)^' + [regex]::Escape($nativeHeader) + '[ \t]*\r?\n(?:(?!^\[).)*')
  if (-not $Inventory) {
    # Short-circuit without launching `codex plugin list --json` (which can stall
    # querying remote marketplaces for minutes) when config.toml explicitly disables
    # either plugin. An unlisted plugin may be enabled by default.
    if ($curatedMatch.Success -and $curatedMatch.Value -match '(?m)^enabled\s*=\s*false\b') { return }
    if ($nativeMatch.Success -and $nativeMatch.Value -match '(?m)^enabled\s*=\s*false\b') { return }
    $cli = Get-UabsCodexCli
    if (-not $cli) { return }
    $savedCodexHome = $env:CODEX_HOME
    try {
      $env:CODEX_HOME = $CodexHome
      $lines = @(Get-UabsNativeStdout -Exe $cli.Source -CmdArgs @('plugin','list','--json') -TimeoutSeconds 25)
      if ($LASTEXITCODE -ne 0) {
        Write-UabsWarn 'Codex plugin inventory unavailable or timed out; duplicate-plugin repair skipped.'
        return
      }
      $Inventory = (@($lines) -join "`n") | ConvertFrom-Json
    }
    catch { Write-UabsWarn 'Codex plugin inventory unavailable; duplicate-plugin repair skipped.'; return }
    finally { $env:CODEX_HOME = $savedCodexHome }
  }
  $native = @($Inventory.installed | Where-Object { $_.pluginId -eq 'superpowers@superpowers-dev' -and $_.enabled })
  $curated = @($Inventory.installed | Where-Object { $_.pluginId -eq 'superpowers@openai-curated-remote' -and $_.enabled })
  if ($native.Count -ne 1 -or $curated.Count -ne 1) { return }
  try { if ([version]$native[0].version -lt [version]$curated[0].version) { return } } catch { return }
  $header = $curatedHeader
  $newline = if ($before.Contains("`r`n")) { "`r`n" } else { "`n" }
  $match = $curatedMatch
  if ($match.Success) {
    $section = $match.Value
    if ($section -match '(?m)^enabled\s*=\s*false\b') { return }
    if ($section -match '(?m)^enabled\s*=') {
      $replacement = [regex]::Replace($section, '(?m)^(enabled[ \t]*=[ \t]*)true\b', '${1}false')
    } else { $replacement = $section.Insert($section.IndexOf("`n") + 1, 'enabled = false' + $newline) }
    $after = $before.Substring(0,$match.Index) + $replacement + $before.Substring($match.Index+$match.Length)
  } else { $after = $before + $newline + $header + $newline + 'enabled = false' + $newline }
  if ($after -ceq $before) { return }
  $issue = 'Two Superpowers plugins enabled; keep the same/newer upstream installation and disable the duplicate curated copy.'
  if (-not $CheckOnly) {
    if ((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing redirected Codex config.' }
    $nonce = [guid]::NewGuid().ToString('N')
    $backup = $path + '.bak-plugin-dedupe-' + $nonce
    $temp = $path + '.tmp-' + $nonce
    try {
      [IO.File]::WriteAllText($temp, $after, (New-Object Text.UTF8Encoding($false)))
      [IO.File]::Replace($temp, $path, $backup)
      if ([IO.File]::ReadAllText($path) -cne $after) {
        Copy-Item -LiteralPath $backup -Destination $path -Force
        throw 'Plugin dedupe verification failed; original restored.'
      }
      Write-UabsOk ('Codex: duplicate curated Superpowers disabled; upstream retained. Backup: ' + $backup)
    } finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force } }
  }
  $issue
}

function Get-UabsCodexConfigIssues {
  <# Read-only. Settings in the Codex config.toml that current Codex refuses to
     start on, as one line each; TOOLS\codex_config_defaults.py --fix removes
     them (same pattern as its BAD_PERSONALITY). #>
  param([string]$CodexHome)
  $cfg = Join-Path $CodexHome 'config.toml'
  if (-not (Test-Path -LiteralPath $cfg -PathType Leaf)) { return @() }
  $text = [IO.File]::ReadAllText($cfg)
  $issues = @()
  if ($text -match '(?m)^[ \t]*personality[ \t]*=[ \t]*"efficient"[ \t]*(?:#.*)?\r?$') {
    $issues += ('personality = "efficient" in ' + $cfg + ' is rejected by current Codex.')
  }
  return $issues
}

function Repair-UabsCodexRetiredFeatures {
  <# Codex reports these [features] keys as unknown/ignored on every config
     load (1,180+ log lines in one day, measured 2026-10-10). Codex already
     ignores them, so dropping the exact line changes no behaviour. Other
     tables and every other key are left byte-for-byte. #>
  param([string]$CodexHome, [switch]$CheckOnly)
  $retired = @('rmcp_client')   # the streamable-HTTP MCP client is always on now
  if (-not $CodexHome) { return }
  $path = Join-Path $CodexHome 'config.toml'
  if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
  $before = [IO.File]::ReadAllText($path)
  $newline = if ($before.Contains("`r`n")) { "`r`n" } else { "`n" }
  $kept = New-Object System.Collections.Generic.List[string]
  $inFeatures = $false; $dropped = @()
  foreach ($line in ($before -split '\r?\n')) {
    $t = $line.Trim()
    if ($t.StartsWith('[')) { $inFeatures = ($t -ceq '[features]') }
    elseif ($inFeatures -and $t -match '^([A-Za-z0-9_-]+)\s*=' -and $retired -contains $Matches[1]) { $dropped += $Matches[1]; continue }
    $kept.Add($line)
  }
  if (-not $dropped.Count) { return }
  $issue = 'Codex ignores retired [features] key(s): ' + ($dropped -join ', ') + ' (log noise on every load).'
  if (-not $CheckOnly) {
    if ((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing redirected Codex config.' }
    $after = $kept -join $newline
    $nonce = [guid]::NewGuid().ToString('N')
    $backup = $path + '.bak-retired-features-' + $nonce
    $temp = $path + '.tmp-' + $nonce
    try {
      [IO.File]::WriteAllText($temp, $after, (New-Object Text.UTF8Encoding($false)))
      [IO.File]::Replace($temp, $path, $backup)
      if ([IO.File]::ReadAllText($path) -cne $after) {
        Copy-Item -LiteralPath $backup -Destination $path -Force
        throw 'Codex feature cleanup verification failed; original restored.'
      }
      Write-UabsOk ('Codex: removed ignored feature key(s) ' + ($dropped -join ', ') + '; backup: ' + $backup)
    } finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force } }
  }
  $issue
}

function Get-UabsCodexBuiltinSkillNames {
  <#
  Names of the skills Codex ships ITSELF, from <CodexHome>\skills\.system,
  plus skills a companion app installed there under its own version stamp.

  Why this exists: v8.6.6 adopted `skill-creator` into the canonical tree so
  all five providers would carry it. Codex already ships a `skill-creator` of
  its own, so on Codex alone the pack's copy became a SECOND index entry for a
  capability that was already there -- measured as 184 entries / 48 visible
  description chars with the duplicate, against 183 / 50 without it.

  This is the same class of waste the native-plugin dedupe already removes,
  with a different owner: there the owner is an enabled plugin, here it is
  Codex's own built-in set. Discovered, never hardcoded -- `.system` also holds
  `imagegen`, `openai-docs`, `plugin-creator`, `review-agent` and
  `skill-installer`, and any future canonical skill taking one of those names
  would collide in exactly the same way with no code change to catch it.

  A directory only counts when it actually carries a SKILL.md: an empty or
  half-written folder owns nothing, and treating it as an owner would evict
  the pack's working copy in favour of nothing.

  A second owner is a companion app that installs its own, richer copy of a
  skill straight into <CodexHome>\skills (RobloxForge stamps each one with a
  `.rbforge-version` file). The pack copy lives in the supported skills root,
  so Codex indexed both. A top-level skill folder carrying a `.<owner>-version`
  stamp is that app's installation: it wins, and the pack copy is backed up.
  #>
  param([string]$CodexHome)
  if (-not $CodexHome) { return @() }
  $root = Join-Path $CodexHome 'skills'
  $names = New-Object System.Collections.Generic.List[string]
  $sys = Join-Path $root '.system'
  if (Test-Path -LiteralPath $sys -PathType Container) {
    foreach ($d in @(Get-ChildItem -LiteralPath $sys -Directory -EA SilentlyContinue)) {
      if (Test-Path -LiteralPath (Join-Path $d.FullName 'SKILL.md') -PathType Leaf) {
        [void]$names.Add($d.Name)
      }
    }
  }
  if (Test-Path -LiteralPath $root -PathType Container) {
    foreach ($d in @(Get-ChildItem -LiteralPath $root -Directory -EA SilentlyContinue | Where-Object { -not $_.Name.StartsWith('.') })) {
      if ($d.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
      if (-not (Test-Path -LiteralPath (Join-Path $d.FullName 'SKILL.md') -PathType Leaf)) { continue }
      if (@(Get-ChildItem -LiteralPath $d.FullName -File -Force -Filter '.*-version' -EA SilentlyContinue).Count) {
        [void]$names.Add($d.Name)
      }
    }
  }
  return @($names)
}

function Repair-UabsGrokDuplicatePlugins {
  <#
  Grok's official marketplace auto-installs superpowers. The AIO used to
  also `grok plugin install` the staged local copy under
  %LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\plugins-src\superpowers. Two plugins with the
  same name both own systematic-debugging, and the TUI reports that as a
  skill error. Keep a copy -Prefer accepts (the bundle's own text), then the
  newest version, then the marketplace one.
  Back up duplicate bytes and registry before removing owned install folders.

  Do NOT `grok plugin uninstall <name>` while duplicates exist: the CLI
  matches on plugin name only, so it removed the marketplace copy and left
  the local clone (measured). repo_key is not accepted as <NAME>. Edit
  installed-plugins/registry.json and delete the extra repo folder instead.
  #>
  param([string]$GrokExe, [string]$PluginName, [scriptblock]$Prefer)
  $hits = @(Get-UabsGrokPluginList -GrokExe $GrokExe | Where-Object { $_.name -eq $PluginName })
  if ($hits.Count -le 1) { return $hits }
  $keep = $hits | Sort-Object @{Expression={[bool]($Prefer -and (& $Prefer $_))};Descending=$true},
    @{Expression={try{[version]$_.version}catch{[version]'0.0.0'}};Descending=$true},
    @{Expression={[bool]$_.marketplace};Descending=$true} | Select-Object -First 1
  $installRoot = Join-Path $env:USERPROFILE '.grok\installed-plugins'
  $regPath = Join-Path $installRoot 'registry.json'
  foreach ($h in $hits) {
    if ($h.repo_key -eq $keep.repo_key) { continue }
    if (-not $h.path -or -not (Test-UabsPathWithin -Path $h.path -Root $installRoot) -or
        ([IO.Path]::GetFullPath($h.path).TrimEnd('\') -ieq [IO.Path]::GetFullPath($installRoot).TrimEnd('\'))) {
      Write-UabsWarn ('Grok: duplicate outside the managed install root was preserved: ' + $h.repo_key)
      continue
    }
    if ((Test-Path -LiteralPath $h.path) -and ((Get-Item -LiteralPath $h.path).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
      Write-UabsWarn 'Grok: redirected duplicate directory preserved.'
      continue
    }
    if (Test-Path -LiteralPath $regPath -PathType Leaf) {
      $doc = ([IO.File]::ReadAllText($regPath) | ConvertFrom-Json)
      if ($doc.repos -and $doc.repos.PSObject.Properties.Name -contains [string]$h.repo_key) {
        $nonce = [guid]::NewGuid().ToString('N')
        if (Test-Path -LiteralPath $h.path -PathType Container) {
          $backup = Join-Path (Get-UabsStateRoot) ('backups\grok-plugin-dedupe-' + $nonce)
          Copy-UabsRobo -From $h.path -To $backup
          if ((Get-UabsTreeDigest $h.path -Ordinal) -cne (Get-UabsTreeDigest $backup -Ordinal)) {
            throw 'Grok plugin backup verification failed; duplicate was not changed.'
          }
        }
        $doc.repos.PSObject.Properties.Remove([string]$h.repo_key)
        $utf8 = New-Object System.Text.UTF8Encoding $false
        $temp = $regPath + '.tmp-' + $nonce
        try {
          [IO.File]::WriteAllText($temp, (($doc | ConvertTo-Json -Depth 20) + [Environment]::NewLine), $utf8)
          [IO.File]::Replace($temp, $regPath, ($regPath + '.before-dedupe-' + $nonce + '.bak'))
        } finally { if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force } }
        if (Test-Path -LiteralPath $h.path) { Remove-Item -LiteralPath $h.path -Recurse -Force }
        Write-UabsOk ('Grok: backed up and retired duplicate ' + $h.repo_key)
      }
    }
  }
  $left = @(Get-UabsGrokPluginList -GrokExe $GrokExe | Where-Object { $_.name -eq $PluginName })
  if ($left.Count -gt 1) {
    Write-UabsWarn ("Grok: still {0} copies of {1} after registry drop - skill names will collide" -f $left.Count, $PluginName)
  } elseif ($left.Count -eq 1) {
    Write-UabsOk ("Grok: one {0} plugin remains ({1})" -f $PluginName, $left[0].repo_key)
  }
  return $left
}

function Get-UabsClaudeMarketplaceName {
  <#
  The marketplace directory name Claude Code caches a bundled plugin under.

  Claude installs a plugin to ~/.claude/plugins/cache/<marketplace>/<plugin>,
  and <marketplace> is the `name` inside the plugin's OWN
  .claude-plugin/marketplace.json - not the plugin id. Superpowers ships as
  'superpowers-dev', ponytail as 'ponytail', so guessing the id is right half
  the time and silently wrong the other half.

  Returns $null when the bundle has no manifest for that plugin, so callers
  can report SKIP instead of inventing a path.

  Restored in 7.9.0: 7.8.0 dropped this function but left
  TESTS\Test-HarnessRealization.ps1 calling it, so that gate died on its first
  Claude check. It is not in CI, so nothing noticed.
  #>
  param([string]$PluginRoot)
  $manifest = Join-Path $PluginRoot '.claude-plugin\marketplace.json'
  if (-not (Test-Path -LiteralPath $manifest -PathType Leaf)) { return $null }
  try {
    # ReadAllText, never Get-Content -Raw: on Windows PowerShell 5.1 the latter
    # decodes with the ANSI codepage and mojibakes any non-ASCII owner name.
    $json = [IO.File]::ReadAllText($manifest) | ConvertFrom-Json
  } catch { return $null }
  if ($json -and $json.name) { return [string]$json.name }
  return $null
}

function Get-UabsPluginOwnedSkillNames {
  <#
  Skill names a bundled plugin owns, computed from the tree at install time -
  never a hardcoded list, so a plugin version bump that adds/renames a skill
  is picked up automatically.
  #>
  param([string]$PluginRoot)
  $sk = Join-Path $PluginRoot 'skills'
  if (-not (Test-Path -LiteralPath $sk -PathType Container)) { return @() }
  return @(Get-ChildItem -LiteralPath $sk -Directory | Select-Object -ExpandProperty Name)
}

function Remove-UabsPluginOwnedSkillCopies {
  <#
  Remove provider-skills copies that a natively installed plugin now owns.

  Safety rules (the destructive step of the native-plugin rework):
    - skip names with no <SkillsDir>\<name> directory (nothing to do);
    - by default, NEVER remove a copy whose SKILL.md md5 differs from the exact
      provider source (<ExpectedRoot>\<name>\SKILL.md) - a difference means the
      user may have modified the copy, so warn and record skipped_modified;
    - BackupModified is reserved for names the provider itself owns. Such a
      copy cannot remain active without shadowing/duplicating the provider's
      built-in, so move it to the same verified backup instead of deleting it;
    - a copy with no SKILL.md, or a name absent from the expected tree, is
      unverifiable - keep it and record why;
    - before any Remove-Item, robocopy the directory to
      <BackupRoot>\dedupe-<Provider>-<yyyyMMdd-HHmmss>\<name>.

  Returns an ordered dict: removed / skipped_modified / skipped (string lists).
  #>
  param(
    [string]$Provider,
    [string]$SkillsDir,
    [string[]]$Names,
    [string]$ExpectedRoot,
    [string]$BackupRoot,
    [System.Collections.Generic.List[string]]$Log,
    [switch]$BackupModified
  )
  $result = [ordered]@{ removed = @(); skipped_modified = @(); skipped = @() }
  if (-not (Test-Path -LiteralPath $SkillsDir -PathType Container)) { return $result }
  $preserved = @(Get-UabsPreservedSkillNames -Provider $Provider -SkillsDir $SkillsDir)
  $ts = Get-Date -Format 'yyyyMMdd-HHmmss'
  $bkDir = Join-Path $BackupRoot ('dedupe-' + $Provider + '-' + $ts)
  foreach ($name in $Names) {
    if ($preserved -contains $name) {
      $result.skipped += ($name + ' (verified local override - kept)')
      continue
    }
    $target = Join-Path $SkillsDir $name
    if (-not (Test-Path -LiteralPath $target -PathType Container)) { continue }
    $copyMd = Join-Path $target 'SKILL.md'
    $expectedMd = Join-Path (Join-Path $ExpectedRoot $name) 'SKILL.md'
    if (-not (Test-Path -LiteralPath $copyMd -PathType Leaf)) {
      $result.skipped += ($name + ' (copy has no SKILL.md - unverifiable, kept)')
      Write-UabsWarn ('dedupe: kept ' + $name + ' - copy has no SKILL.md to verify against provider source')
      if ($Log) { [void]$Log.Add((Get-Date -Format o) + ' dedupe: kept ' + $name + ' in ' + $SkillsDir + ' (no SKILL.md)') }
      continue
    }
    if (-not (Test-Path -LiteralPath $expectedMd -PathType Leaf)) {
      # This provider tree never shipped a skill of this name, so there is
      # nothing to verify the copy against. Keep it.
      $result.skipped += ($name + ' (absent from expected provider tree - kept)')
      Write-UabsWarn ('dedupe: kept ' + $name + ' - no expected provider SKILL.md to verify against')
      if ($Log) { [void]$Log.Add((Get-Date -Format o) + ' dedupe: kept ' + $name + ' in ' + $SkillsDir + ' (not in provider source)') }
      continue
    }
    $hCopy = (Get-FileHash -LiteralPath $copyMd -Algorithm MD5).Hash
    $hExpected = (Get-FileHash -LiteralPath $expectedMd -Algorithm MD5).Hash
    $wasModified = $hCopy -ne $hExpected
    if ($wasModified -and -not $BackupModified) {
      $result.skipped_modified += $name
      Write-UabsWarn ('dedupe: REFUSED to remove ' + $target + ' - SKILL.md differs from the pack provider source (user-modified?). Back up your changes and remove it by hand if unwanted.')
      if ($Log) { [void]$Log.Add((Get-Date -Format o) + ' dedupe: REFUSED ' + $target + ' (md5 differs from provider source)') }
      continue
    }
    New-Item -ItemType Directory -Force -Path $bkDir | Out-Null
    Copy-UabsRobo -From $target -To (Join-Path $bkDir $name)
    Remove-Item -LiteralPath $target -Recurse -Force
    $result.removed += $name
    if ($wasModified) {
      Write-UabsWarn ('dedupe: moved modified copy shadowing provider-owned skill ' + $name + ' (backup: ' + (Join-Path $bkDir $name) + ')')
    } else {
      Write-UabsOk ('dedupe: removed plugin-owned copy ' + $name + ' (backup: ' + (Join-Path $bkDir $name) + ')')
    }
    if ($Log) { [void]$Log.Add((Get-Date -Format o) + ' dedupe: removed ' + $target + ' (backup ' + $bkDir + ')') }
  }
  return $result
}

function Get-UabsAntigravityNativePluginIds {
  <#
  Bundled plugins Antigravity delivers itself, from what is on disk now.

  Antigravity loads every skill of an enabled plugin under <home>\plugins\<id>
  (its embedded agy-customizations "Plugins" guide: all skills, rules, hooks
  and MCP servers in the plugin directory are loaded automatically). A plugin
  counts as delivered when it is staged with a manifest AND config.json has an
  entry for it. For ponytail the entry's enabled flag is its mode switch
  (TOOLS\ponytail_mode.py), not the delivery path, so any entry counts; for the
  others the entry must be enabled. Read-only.
  #>
  param([string]$AgHome, [string[]]$PluginIds = @('superpowers', 'ponytail'))
  $cfgPath = Join-Path $AgHome 'config.json'
  if (-not (Test-Path -LiteralPath $cfgPath -PathType Leaf)) { return @() }
  try { $cfg = [IO.File]::ReadAllText($cfgPath) | ConvertFrom-Json } catch { return @() }
  if (-not $cfg -or -not $cfg.plugins) { return @() }
  $ids = @()
  foreach ($id in $PluginIds) {
    $dir = Join-Path (Join-Path $AgHome 'plugins') $id
    $staged = (Test-Path -LiteralPath (Join-Path $dir 'plugin.json') -PathType Leaf) -or
              (Test-Path -LiteralPath (Join-Path $dir '.antigravity-plugin\plugin.json') -PathType Leaf)
    if (-not $staged) { continue }
    $entry = $cfg.plugins.PSObject.Properties[$id]
    if (-not $entry) { continue }
    $enabled = ($entry.Value -is [pscustomobject]) -and ($entry.Value.enabled -eq $true)
    if ($id -eq 'ponytail' -or $enabled) { $ids += $id }
  }
  return $ids
}

function Set-UabsHermesPluginScanOff {
  <#
  Ensure plugins.scan_on_install: false in the Hermes config.yaml.

  Hermes' security scanner refuses both bundled plugins with 214
  false-positive 'traversal' findings in upstream test scripts, and --force
  does not override it, so the scanner must be told not to run at install
  time. This is a TEXT edit, never a YAML re-serialize: any comment the
  operator added survives untouched.

  Rules: an operator-owned false value is left exactly as-is, true is changed
  temporarily and restored later, and a missing setting is inserted directly
  under plugins:. Backup to config.yaml.bak-<yyyyMMdd-HHmmss> first.

  Returns 'already-present' | 'inserted' | 'appended-section' | 'created' | 'failed'.
  #>
  param([string]$ConfigPath)
  try {
    if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) {
      $dir = Split-Path $ConfigPath -Parent
      New-Item -ItemType Directory -Force -Path $dir | Out-Null
      $enc0 = New-Object System.Text.UTF8Encoding($false)
      [IO.File]::WriteAllText($ConfigPath, ("plugins:`r`n  scan_on_install: false`r`n"), $enc0)
      Write-UabsWarn ('Hermes config.yaml missing - created with plugins.scan_on_install: false (' + $ConfigPath + ')')
      return 'created'
    }
    $text = [IO.File]::ReadAllText($ConfigPath)
    $nl = "`r`n"
    if ($text -notmatch "`r`n") { $nl = "`n" }
    $lines = @($text -split '\r?\n')
    $out = @()
    $inPlugins = $false
    $pluginsFound = $false
    $settingFound = $false
    $changedTrue = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
      $line = $lines[$i]
      if ($line -match '^plugins\s*:') {
        $pluginsFound = $true
        $inPlugins = $true
        $out += $line
        continue
      }
      if ($inPlugins -and $line -match '^\S') { $inPlugins = $false }
      if ($inPlugins -and $line -match '^(\s+scan_on_install\s*:\s*)(true|false)(\s*(?:#.*)?)$') {
        $settingFound = $true
        if ($Matches[2] -eq 'false') {
          Write-UabsOk 'Hermes config: scan_on_install already false - left operator setting unchanged'
          return 'already-present'
        }
        $out += ($Matches[1] + 'false' + $Matches[3])
        $changedTrue = $true
        continue
      }
      $out += $line
    }
    if (-not $settingFound) {
      if ($pluginsFound) {
        $header = 0
        for ($j = 0; $j -lt $out.Count; $j++) {
          if ($out[$j] -match '^plugins\s*:') { $header = $j; break }
        }
        $before = @($out[0..$header])
        $after = if ($header + 1 -lt $out.Count) { @($out[($header + 1)..($out.Count - 1)]) } else { @() }
        $out = @($before + '  scan_on_install: false' + $after)
      } else {
        if ($out.Count -and $out[-1] -ne '') { $out += '' }
        $out += @('plugins:', '  scan_on_install: false')
      }
    }
    Copy-Item -LiteralPath $ConfigPath -Destination ($ConfigPath + '.bak-' + (Get-Date -Format 'yyyyMMdd-HHmmss')) -Force
    $enc = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($ConfigPath, ($out -join $nl), $enc)
    $state = if ($changedTrue) { 'changed-true' } elseif ($pluginsFound) { 'inserted' } else { 'appended-section' }
    Write-UabsInfo 'Hermes config: plugin scanning paused while the two bundled, pinned plugins install'
    return $state
  } catch {
    Write-UabsWarn ('Hermes scan_on_install override failed: ' + $_.Exception.Message)
    return 'failed'
  }
}

function Install-UabsKimiPlugin {
  <#
  Install a bundled plugin into Kimi Code natively, without the TUI.

  kimi-code 0.27.0 has no `kimi plugin` SUBCOMMAND, which is what earlier
  versions of this installer observed - and then wrongly concluded that Kimi
  has no plugin system at all, so Kimi got copied skills only. It does have
  one; it is driven by the in-session `/plugins` slash command, and prompt
  mode cannot stand in for that because it demands a login first.

  Reading the shipped CLI settles the contract:
    - `/plugins install` copies the source to <home>\plugins\managed\<id>
    - the registry is <home>\plugins\installed.json, {version:1, plugins:[]}
    - each persisted entry is thin: id, root, source, enabled, installedAt,
      updatedAt, originalSource, capabilities, github
    - on load, materialize(entry) re-runs parseManifest(entry.root), so
      manifest, skillCount and state are DERIVED from disk every time

  That last point is what makes writing the registry safe rather than
  brittle: nothing here has to reproduce Kimi's manifest parsing, and a Kimi
  upgrade that changes the manifest schema cannot leave a stale record behind.

  The manifest itself is read from <root>\plugin.json, else
  <root>\.kimi-plugin\plugin.json - which is where the bundled Superpowers
  Kimi adapter (sessionStart.skill + the Kimi tool mapping) already lives.

  Returns @{ ok; status; root; reason; enabled }. A plugin that was switched off
  is updated and stays off: enabled is $false then, and it provides no skills.
  #>
  param(
    [Parameter(Mandatory)][string]$KimiHome,
    [Parameter(Mandatory)][string]$PluginId,
    [Parameter(Mandatory)][string]$SourceRoot
  )
  $res = [ordered]@{ ok = $false; status = 'failed'; root = ''; reason = ''; enabled = $false }
  try {
    if (-not (Test-Path -LiteralPath $SourceRoot -PathType Container)) {
      $res.reason = 'source plugin tree missing: ' + $SourceRoot
      return $res
    }
    # Refuse to install something Kimi will only reject at load time.
    $mRoot = Join-Path $SourceRoot 'plugin.json'
    $mDir  = Join-Path $SourceRoot '.kimi-plugin\plugin.json'
    if (-not (Test-Path -LiteralPath $mRoot -PathType Leaf) -and
        -not (Test-Path -LiteralPath $mDir -PathType Leaf)) {
      $res.reason = 'no plugin.json or .kimi-plugin\plugin.json in ' + $SourceRoot
      return $res
    }

    $managedDir  = Join-Path (Join-Path $KimiHome 'plugins') 'managed'
    $managedRoot = Join-Path $managedDir $PluginId
    New-Item -ItemType Directory -Force -Path $managedDir | Out-Null

    # Stage then swap, the way the CLI does: a half-copied plugin tree left in
    # place by an interrupted copy would load as a broken plugin.
    $staging = Join-Path $managedDir ($PluginId + '-staging-' + (Get-Date -Format 'yyyyMMddHHmmssfff'))
    Copy-Item -LiteralPath $SourceRoot -Destination $staging -Recurse -Force
    if (Test-Path -LiteralPath $managedRoot) {
      Remove-Item -LiteralPath $managedRoot -Recurse -Force
    }
    Move-Item -LiteralPath $staging -Destination $managedRoot -Force
    $res.root = $managedRoot

    # Merge into installed.json, preserving every other plugin's entry as-is.
    $store = Join-Path (Join-Path $KimiHome 'plugins') 'installed.json'
    $plugins = @()
    $switchedOff = $false   # a plugin the user or the Ponytail mode turned off stays off
    if (Test-Path -LiteralPath $store -PathType Leaf) {
      $existing = $null
      try {
        $existing = ([IO.File]::ReadAllText($store)) | ConvertFrom-Json
      } catch {
        Copy-Item -LiteralPath $store -Destination ($store + '.bad-' + (Get-Date -Format 'yyyyMMdd-HHmmss')) -Force
        Write-UabsWarn ('Kimi installed.json was unparseable - kept a copy and rebuilt it')
      }
      if ($existing -and $existing.plugins) {
        foreach ($p in @($existing.plugins)) {
          if ($p.id -eq $PluginId) { $switchedOff = ($p.enabled -eq $false); continue }   # replaced below
          $keep = [ordered]@{}
          foreach ($prop in $p.PSObject.Properties) { $keep[$prop.Name] = $prop.Value }
          $plugins += ,$keep
        }
      }
    }

    $now = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.fffZ')
    $entry = [ordered]@{
      id          = $PluginId
      root        = $managedRoot
      source      = 'local-path'
      enabled     = (-not $switchedOff)
      installedAt = $now
      updatedAt   = $now
    }
    $plugins += ,$entry

    $doc = [ordered]@{ version = 1; plugins = $plugins }
    $json = $doc | ConvertTo-Json -Depth 12
    $enc = New-Object System.Text.UTF8Encoding($false)
    New-Item -ItemType Directory -Force -Path (Split-Path $store -Parent) | Out-Null
    $tmp = $store + '.tmp'
    [IO.File]::WriteAllText($tmp, $json, $enc)
    # File.Replace swaps in one step: deleting first and crashing before the
    # move would lose every Kimi plugin's registration.
    if (Test-Path -LiteralPath $store) { [IO.File]::Replace($tmp, $store, [NullString]::Value) }
    else { Move-Item -LiteralPath $tmp -Destination $store -Force }

    $res.ok = $true
    $res.status = 'installed'
    $res.enabled = -not $switchedOff
    return $res
  } catch {
    $res.reason = $_.Exception.Message
    return $res
  }
}

function Test-UabsClaudePluginOff {
  <# True when Claude's settings.json switches this plugin (<id>@<marketplace>) off. #>
  param([string]$ClaudeHome, [string]$NativeId)
  $settingsPath = Join-Path $ClaudeHome 'settings.json'
  if (-not (Test-Path -LiteralPath $settingsPath -PathType Leaf)) { return $false }
  # Not ConvertFrom-Json: Windows PowerShell 5.1 fails on two keys that differ only in case.
  try { $switches = (Read-UabsJsonDocument -Path $settingsPath)['enabledPlugins'] } catch { return $false }
  return [bool]($switches -is [System.Collections.IDictionary] -and $switches.ContainsKey($NativeId) -and $switches[$NativeId] -eq $false)
}

function Set-UabsClaudePluginOff {
  <# Put the off switch of a plugin back after the CLI dropped it. Written to the
     file itself: the CLI refuses to disable a plugin it could not reinstall. #>
  param([string]$ClaudeHome, [string]$NativeId)
  if (Test-UabsClaudePluginOff -ClaudeHome $ClaudeHome -NativeId $NativeId) { return $true }
  $settingsPath = Join-Path $ClaudeHome 'settings.json'
  try {
    $settings = Read-UabsJsonDocument -Path $settingsPath
    if ($settings['enabledPlugins'] -isnot [System.Collections.IDictionary]) {
      $settings['enabledPlugins'] = New-Object 'System.Collections.Generic.Dictionary[string,object]'
    }
    $settings['enabledPlugins'][$NativeId] = $false
    Write-UabsJsonDocument -Path $settingsPath -Document $settings
  } catch { return $false }
  return Test-UabsClaudePluginOff -ClaudeHome $ClaudeHome -NativeId $NativeId
}

function Get-UabsKimiEnabledPluginIds {
  <#
  Read-only: ids in Kimi's <home>\plugins\installed.json that are enabled and
  whose root still holds a parseable manifest (plugin.json, else
  .kimi-plugin\plugin.json - Kimi's own lookup order). A disabled, missing or
  malformed plugin owns no skills, so its copied skills must stay.
  #>
  param([string]$KimiHome)
  if (-not $KimiHome) { return @() }
  $store = Join-Path $KimiHome 'plugins\installed.json'
  if (-not (Test-Path -LiteralPath $store -PathType Leaf)) { return @() }
  try { $doc = [IO.File]::ReadAllText($store) | ConvertFrom-Json } catch { return @() }
  $ids = @()
  foreach ($p in @($doc.plugins)) {
    if (-not $p -or -not $p.id -or $p.enabled -ne $true -or -not $p.root) { continue }
    $manifest = @((Join-Path $p.root 'plugin.json'), (Join-Path $p.root '.kimi-plugin\plugin.json')) |
      Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if (-not $manifest) { continue }
    try { $null = [IO.File]::ReadAllText($manifest) | ConvertFrom-Json } catch { continue }
    $ids += [string]$p.id
  }
  return $ids
}

function Restore-UabsHermesPluginScan {
  <#
  Undo the temporary scan_on_install override once the bundled plugins are in.

  Turning Hermes' install-time security scanner off permanently would weaken
  every FUTURE third-party plugin the operator installs, which is not ours to
  decide - Hermes treats plugin loading as an explicit trust boundary. So the
  override is scoped to our own install window and removed here.

  No backup here: the one taken before the override is the user's own text.
  This removes a single line rather than restoring a snapshot of the file: the
  Hermes gateway re-serializes config.yaml on its own schedule (observed ~13
  min after start), so a whole-file restore taken before the install would
  clobber whatever the gateway legitimately wrote in between.

  $State is the string returned by Set-UabsHermesPluginScanOff. When it reports
  'already-present' the operator had their own setting and it is left alone.

  Returns 'removed' | 'restored-true' | 'kept-user-setting' | 'absent' | 'failed'.
  #>
  param([string]$ConfigPath, [string]$State)
  try {
    if ($State -eq 'already-present') {
      Write-UabsOk 'Hermes config: scan_on_install was the operator''s own setting - left as-is'
      return 'kept-user-setting'
    }
    if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) { return 'absent' }
    $text = [IO.File]::ReadAllText($ConfigPath)
    $nl = "`r`n"
    if ($text -notmatch "`r`n") { $nl = "`n" }
    $lines = @($text -split '\r?\n')
    $keep = @()
    $dropped = 0
    $inPlugins = $false
    foreach ($line in $lines) {
      if ($line -match '^plugins\s*:') { $inPlugins = $true; $keep += $line; continue }
      if ($inPlugins -and $line -match '^\S') { $inPlugins = $false }
      if ($inPlugins -and $line -match '^(\s+scan_on_install\s*:\s*)false(\s*(?:#.*)?)$') {
        if ($State -eq 'changed-true') { $keep += ($Matches[1] + 'true' + $Matches[2]) }
        $dropped++
        continue
      }
      $keep += $line
    }
    if ($dropped -eq 0) {
      Write-UabsOk 'Hermes config: no scan_on_install override left to remove'
      return 'absent'
    }
    $enc = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($ConfigPath, ($keep -join $nl), $enc)
    if ($State -eq 'changed-true') {
      Write-UabsOk 'Hermes config: operator scan_on_install: true restored'
      return 'restored-true'
    }
    Write-UabsOk 'Hermes config: temporary scan_on_install override removed - plugin scanning is back on'
    return 'removed'
  } catch {
    Write-UabsWarn ('Hermes scan_on_install restore failed: ' + $_.Exception.Message)
    return 'failed'
  }
}

function Get-UabsProviderPathDirectories {
  param(
    [string]$ProcessPath = $env:PATH,
    [string]$MachinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine'),
    [string]$UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
  )
  # An installer launched from an already-open app inherits yesterday's PATH.
  # Read the persisted paths too, without replacing app-private process paths.
  $seen = @{}
  foreach ($value in @($ProcessPath, $MachinePath, $UserPath)) {
    foreach ($entry in @($value -split ';')) {
      $directory = [Environment]::ExpandEnvironmentVariables($entry.Trim().Trim('"'))
      if (-not $directory -or $seen.ContainsKey($directory.TrimEnd('\').ToLowerInvariant())) { continue }
      $seen[$directory.TrimEnd('\').ToLowerInvariant()] = $true
      $directory
    }
  }
}

function Get-UabsProviderLocalAppDataDirectories {
  # App containers can redirect LOCALAPPDATA (and the Windows known-folder
  # API) into Packages\sandbox...\AC while provider apps live in the profile.
  # Read both locations; discovery never creates or moves either directory.
  $directories = @($env:LOCALAPPDATA)
  if ($env:USERPROFILE) { $directories += Join-Path $env:USERPROFILE 'AppData\Local' }
  @($directories | Where-Object { $_ } | Select-Object -Unique)
}

# Resolve a command without starting it or creating provider configuration.
# Desktop app presence is a selection signal, but is not a runnable CLI.
function Resolve-UabsProviderExe {
  param(
    [Parameter(Mandatory)][ValidateSet('Claude','Codex','Grok','Kimi','Hermes','Antigravity','GrokBot')][string]$Provider,
    [string[]]$PathDirectories = @(Get-UabsProviderPathDirectories)
  )
  $candidates = @()
  foreach ($directory in $PathDirectories) {
    if (-not $directory) { continue }
    # Search files, never functions/aliases with a provider's name. In PS 5.1
    # Get-Command may also miss a newly installed command in stale process PATH.
    foreach ($extension in @('.exe','.cmd','.bat','.ps1','')) {
      $candidates += Join-Path $directory ($Provider.ToLowerInvariant() + $extension)
    }
  }
  $locations = @()
  $localDirectories = @(Get-UabsProviderLocalAppDataDirectories)
  switch ($Provider) {
    'Claude' { $locations += ,@($env:USERPROFILE,'.local\bin\claude.exe') }
    'Codex' {
      $locations += ,@($env:USERPROFILE,'.local\bin\codex.exe')
      foreach ($localDirectory in $localDirectories) {
        $locations += @(@($localDirectory,'Programs\OpenAI\Codex\bin\codex.exe'), @($localDirectory,'OpenAI\Codex\bin\codex.exe'))
        foreach ($relative in @('OpenAI\Codex\bin','Programs\OpenAI\Codex\bin')) {
          $bin = Join-Path $localDirectory $relative
          if (Test-Path -LiteralPath $bin -PathType Container) {
            foreach ($version in @(Get-ChildItem -LiteralPath $bin -Directory -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)) {
              $candidates += Join-Path $version.FullName 'codex.exe'
            }
          }
        }
      }
    }
    'Grok' { $locations += ,@($env:USERPROFILE,'.grok\bin\grok.exe') }
    'Kimi' { $locations += @(@($env:USERPROFILE,'.local\bin\kimi.exe'), @($env:USERPROFILE,'.kimi-code\bin\kimi.exe')) }
    'Hermes' {
      foreach ($localDirectory in $localDirectories) {
        $locations += @(@($localDirectory,'hermes\bin\hermes.exe'), @($localDirectory,'hermes\hermes-agent\venv\Scripts\hermes.exe'))
      }
    }
    # Antigravity's supported executable is its desktop app.
    'Antigravity' {
      foreach ($localDirectory in $localDirectories) { $locations += ,@($localDirectory,'Programs\Antigravity\Antigravity.exe') }
    }
    # Grok Bot's supported executable is its desktop app; its data root is ~/.grokbot.
    'GrokBot' {
      foreach ($localDirectory in $localDirectories) { $locations += ,@($localDirectory,'Programs\Grok Bot\Grok Bot.exe') }
    }
  }
  if ($env:APPDATA) { $locations += ,@($env:APPDATA,('npm\' + $Provider.ToLowerInvariant() + '.cmd')) }
  foreach ($location in $locations) {
    if ($location[0]) { $candidates += Join-Path $location[0] $location[1] }
  }
  foreach ($candidate in $candidates) {
    # AppX's bundled executable cannot serve as the external Codex CLI.
    if ($Provider -eq 'Codex' -and $candidate -match '(?i)\\(?:WindowsApps\\OpenAI\.Codex_[^\\]+|Microsoft\\WindowsApps)(?:\\|$)') { continue }
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
  }
  return $null
}

function Get-UabsProviderAppxPackages {
  # Current-user registrations cover Microsoft Store installs without guessing
  # at package versions or enumerating the protected WindowsApps directory.
  if (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
    try {
      Get-AppxPackage -ErrorAction Stop | Where-Object {
        $_.Name -match '^(OpenAI\.Codex|(?:Anthropic(?:PBC)?[._-])?Claude)$'
      }
    } catch { }
  }
}

function Get-UabsInstalledProviders {
  param(
    [ValidateSet('Claude','Codex','Grok','Kimi','Hermes','Antigravity','GrokBot')][string[]]$Candidates = @('Claude','Codex','Grok','Kimi','Hermes','Antigravity','GrokBot'),
    [string[]]$PathDirectories = @(Get-UabsProviderPathDirectories)
  )
  $packages = $null
  foreach ($provider in @('Claude','Codex','Grok','Kimi','Hermes','Antigravity','GrokBot')) {
    if ($Candidates -notcontains $provider) { continue }
    if (Resolve-UabsProviderExe -Provider $provider -PathDirectories $PathDirectories) { $provider; continue }
    if ($provider -notin @('Claude','Codex')) { continue }
    $desktopFiles = @()
    foreach ($localDirectory in @(Get-UabsProviderLocalAppDataDirectories)) {
      if ($provider -eq 'Claude') {
        $desktopFiles += @('AnthropicClaude\Claude.exe','Programs\Claude\Claude.exe') | ForEach-Object { Join-Path $localDirectory $_ }
        $claudeRoot = Join-Path $localDirectory 'AnthropicClaude'
        if (Test-Path -LiteralPath $claudeRoot -PathType Container) {
          $desktopFiles += @(Get-ChildItem -LiteralPath $claudeRoot -Directory -Filter 'app-*' -ErrorAction SilentlyContinue | ForEach-Object { Join-Path $_.FullName 'Claude.exe' })
        }
      } else {
        $desktopFiles += @('OpenAI\Codex\Codex.exe','Programs\OpenAI\Codex\Codex.exe') | ForEach-Object { Join-Path $localDirectory $_ }
      }
    }
    if (@($desktopFiles | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }).Count) { $provider; continue }
    if ($null -eq $packages) { $packages = @(Get-UabsProviderAppxPackages) }
    foreach ($package in $packages) {
      $matchesProvider = if ($provider -eq 'Codex') { $package.Name -eq 'OpenAI.Codex' } else { $package.Name -match '^(?:Anthropic(?:PBC)?[._-])?Claude$' }
      if ($matchesProvider -and $package.InstallLocation -and
          (Test-Path -LiteralPath (Join-Path $package.InstallLocation 'AppxManifest.xml') -PathType Leaf)) {
        $provider
        break
      }
    }
  }
}

# ---------- Converged-step memo ----------
# A reinstall on an unchanged machine re-ran companion installers that answer
# "already current" after a minute of hashing, update checks and doctors. The
# memo remembers, per step, a SHA-256 over everything that step depends on: the
# child script, this file, its arguments, its declared inputs (pins, archive
# digests, versions) and a cheap live probe of the outputs it leaves behind.
# A step is skipped only when that key is unchanged, the entry is younger than
# seven days and the previous install reached the end with a passing doctor.
# -Full (or UABS_FULL_INSTALL=1) ignores the memo; a failed or interrupted
# install clears it, so the next run is a full one.
$script:UabsCommonFile = $PSCommandPath

function Get-UabsStepMemoPath { return (Join-Path (Get-UabsStateRoot) 'step-memo.json') }

function Write-UabsStepMemoFile {
  param([hashtable]$Data)
  $path = Get-UabsStepMemoPath
  [void][IO.Directory]::CreateDirectory((Split-Path -Parent $path))
  $tmp = $path + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
  $json = [ordered]@{ schema = 1; run = $Data.Run; steps = $Data.Steps } | ConvertTo-Json -Depth 6
  try {
    [IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding $false))
    # A scanner holding the just-written file for a moment makes the swap fail
    # although nothing is wrong; retry briefly, the last error still raises.
    for ($attempt = 1; ; $attempt++) {
      try {
        if ([IO.File]::Exists($path)) { [IO.File]::Replace($tmp, $path, [NullString]::Value) } else { [IO.File]::Move($tmp, $path) }
        break
      } catch {
        if ($attempt -ge 8) { throw }
        Start-Sleep -Milliseconds (25 * [math]::Pow(2, $attempt))
      }
    }
  } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue } }
}

function Clear-UabsStepMemo {
  <# Forget every memoized step: the next install runs them all. #>
  try { Remove-Item -LiteralPath (Get-UabsStepMemoPath) -Force -ErrorAction SilentlyContinue } catch { }
  if (Get-Variable UabsStepMemo -Scope Script -ErrorAction SilentlyContinue) {
    if ($script:UabsStepMemo) { $script:UabsStepMemo.Trusted = $false; $script:UabsStepMemo.Steps = @{} }
  }
}

function Initialize-UabsStepMemo {
  <#
  Read the memo at the start of an install. It is trusted only when the
  previous install finished and its doctor passed; anything else (interrupted,
  failed, doctor FAIL, unreadable file) deletes it. -Full keeps recording keys
  but never skips. The run is then marked 'running' until Complete-UabsStepMemo.
  #>
  param([switch]$Full)
  $path = Get-UabsStepMemoPath
  $steps = @{}
  $trusted = $false
  $previous = $null
  if (Test-Path -LiteralPath $path -PathType Leaf) {
    try { $previous = [IO.File]::ReadAllText($path) | ConvertFrom-Json } catch { $previous = $null }
    if ($previous -and $previous.schema -eq 1 -and $previous.run -and [string]$previous.run.status -eq 'complete' -and [string]$previous.run.doctor -eq 'PASS') {
      $trusted = $true
      foreach ($p in @($previous.steps.PSObject.Properties)) {
        if ($p.Value.key -and $p.Value.at) { $steps[$p.Name] = @{ key = [string]$p.Value.key; at = [string]$p.Value.at } }
      }
    } else {
      Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    }
  }
  $script:UabsStepMemo = @{ Trusted = ($trusted -and -not $Full); Full = [bool]$Full; Steps = $steps; Skipped = New-Object System.Collections.Generic.List[object] }
  Write-UabsStepMemoFile -Data @{ Run = [ordered]@{ status = 'running'; started = (Get-Date).ToString('o') }; Steps = $steps }
  return $script:UabsStepMemo
}

function Get-UabsMemoProbe {
  <#
  Cheap description of a step's outputs: -Files by size and write time,
  -Hashes by SHA-256 of content (small receipts), -Trees as a recursive file
  listing, -Children as a one-level listing. Missing paths are part of the
  answer. Never throws: an unreadable path probes as unreadable.
  #>
  param([string[]]$Files = @(), [string[]]$Hashes = @(), [string[]]$Trees = @(), [string[]]$Children = @(), [string[]]$Values = @())
  $lines = New-Object System.Collections.Generic.List[string]
  foreach ($v in @($Values)) { $lines.Add('V|' + [string]$v) }
  foreach ($f in @($Files | Where-Object { $_ })) {
    try {
      $info = New-Object System.IO.FileInfo $f
      if ($info.Exists) { $lines.Add('F|' + $f + '|' + $info.Length + '|' + $info.LastWriteTimeUtc.Ticks) } else { $lines.Add('F|' + $f + '|missing') }
    } catch { $lines.Add('F|' + $f + '|unreadable') }
  }
  foreach ($f in @($Hashes | Where-Object { $_ })) {
    try {
      if ([IO.File]::Exists($f)) {
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $lines.Add('H|' + $f + '|' + [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($f))).Replace('-', '')) } finally { $sha.Dispose() }
      } else { $lines.Add('H|' + $f + '|missing') }
    } catch { $lines.Add('H|' + $f + '|unreadable') }
  }
  foreach ($d in @($Trees | Where-Object { $_ })) {
    try {
      if (-not [IO.Directory]::Exists($d)) { $lines.Add('T|' + $d + '|missing'); continue }
      $rows = foreach ($file in (New-Object System.IO.DirectoryInfo $d).EnumerateFiles('*', [IO.SearchOption]::AllDirectories)) {
        $file.FullName.Substring($d.Length) + '|' + $file.Length + '|' + $file.LastWriteTimeUtc.Ticks
      }
      $lines.Add('T|' + $d + '|' + ((@($rows) | Sort-Object) -join ';'))
    } catch { $lines.Add('T|' + $d + '|unreadable') }
  }
  foreach ($d in @($Children | Where-Object { $_ })) {
    try {
      if (-not [IO.Directory]::Exists($d)) { $lines.Add('C|' + $d + '|missing'); continue }
      $rows = foreach ($item in (New-Object System.IO.DirectoryInfo $d).EnumerateFileSystemInfos()) { $item.Name + '|' + $item.LastWriteTimeUtc.Ticks }
      $lines.Add('C|' + $d + '|' + ((@($rows) | Sort-Object) -join ';'))
    } catch { $lines.Add('C|' + $d + '|unreadable') }
  }
  return ($lines -join "`n")
}

function Get-UabsStepMemoKey {
  <# SHA-256 over the step name, this file, -Files (bytes), -Strings and -Probe. #>
  param([string]$Name, [string[]]$Files = @(), [string[]]$Strings = @(), [string]$Probe = '', [string]$CommonFile = $script:UabsCommonFile)
  $sha = [Security.Cryptography.SHA256]::Create()
  try {
    $ms = New-Object System.IO.MemoryStream
    $enc = New-Object System.Text.UTF8Encoding $false
    $add = { param([string]$s) $b = $enc.GetBytes($s + [char]0); $ms.Write($b, 0, $b.Length) }
    & $add ('step:' + $Name)
    foreach ($f in @(@($CommonFile) + @($Files) | Where-Object { $_ })) {
      & $add ('file:' + $f)
      if ([IO.File]::Exists($f)) { $bytes = [IO.File]::ReadAllBytes($f); $ms.Write($bytes, 0, $bytes.Length) } else { & $add '<missing>' }
    }
    foreach ($s in @($Strings)) { & $add ('arg:' + [string]$s) }
    & $add ('probe:' + $Probe)
    return ([BitConverter]::ToString($sha.ComputeHash($ms.ToArray())).Replace('-', '').ToLowerInvariant())
  } finally { $sha.Dispose() }
}

function Test-UabsStepMemo {
  <# The stored entry when -Name may be skipped with -Key, else $null. #>
  param([string]$Name, [string]$Key, [int]$MaxAgeDays = 7)
  if (-not (Get-Variable UabsStepMemo -Scope Script -ErrorAction SilentlyContinue) -or -not $script:UabsStepMemo) { return $null }
  if (-not $script:UabsStepMemo.Trusted -or -not $script:UabsStepMemo.Steps.ContainsKey($Name)) { return $null }
  $entry = $script:UabsStepMemo.Steps[$Name]
  if ([string]$entry.key -cne $Key) { return $null }
  $at = [DateTimeOffset]::MinValue
  if (-not [DateTimeOffset]::TryParse([string]$entry.at, [ref]$at)) { return $null }
  $age = [DateTimeOffset]::Now - $at
  if ($age.TotalSeconds -lt -300 -or $age.TotalDays -ge $MaxAgeDays) { return $null }
  return $entry
}

function Set-UabsStepMemo {
  <# Record a step that just ran successfully; -Key must come from a fresh probe. #>
  param([string]$Name, [string]$Key)
  if (-not (Get-Variable UabsStepMemo -Scope Script -ErrorAction SilentlyContinue) -or -not $script:UabsStepMemo) { return }
  $script:UabsStepMemo.Steps[$Name] = @{ key = $Key; at = (Get-Date).ToString('o') }
  try { Write-UabsStepMemoFile -Data @{ Run = [ordered]@{ status = 'running'; started = (Get-Date).ToString('o') }; Steps = $script:UabsStepMemo.Steps } } catch { }
}

function Remove-UabsStepMemoEntry {
  <# A step that failed or ran degraded is not converged: forget it. #>
  param([string]$Name)
  if (-not (Get-Variable UabsStepMemo -Scope Script -ErrorAction SilentlyContinue) -or -not $script:UabsStepMemo) { return }
  if ($script:UabsStepMemo.Steps.ContainsKey($Name)) {
    $script:UabsStepMemo.Steps.Remove($Name)
    try { Write-UabsStepMemoFile -Data @{ Run = [ordered]@{ status = 'running'; started = (Get-Date).ToString('o') }; Steps = $script:UabsStepMemo.Steps } } catch { }
  }
}

function Complete-UabsStepMemo {
  <# End of install: PASS keeps the memo for the next run; anything else clears it. #>
  param([string]$Doctor)
  if ($Doctor -cne 'PASS') { Clear-UabsStepMemo; return }
  $steps = @{}
  if ((Get-Variable UabsStepMemo -Scope Script -ErrorAction SilentlyContinue) -and $script:UabsStepMemo) { $steps = $script:UabsStepMemo.Steps }
  Write-UabsStepMemoFile -Data @{ Run = [ordered]@{ status = 'complete'; doctor = 'PASS'; finished = (Get-Date).ToString('o') }; Steps = $steps }
}
