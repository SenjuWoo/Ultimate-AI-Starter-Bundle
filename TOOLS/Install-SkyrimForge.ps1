<#
.SYNOPSIS
  Install Skyrim Forge's latest release and prove it runs.

.DESCRIPTION
  Forge is released independently from github.com/SenjuWoo/SkyrimForge; the bundle
  pins no Forge version. CATALOG.json names the repository, the asset template and a
  min_version floor. The archive is Forge's latest release (GitHub sha256 digest and
  SHA256SUMS verified before anything is extracted), or the copy Full-Offline carries
  under -Offline / -PreferBundled or when GitHub cannot be reached. -SourceZip installs
  a local archive whose -SourceSha256 matches; -SourceDir installs an already extracted
  tree or a Forge checkout (development and tests). A newer installed Forge is kept.

  Bundle 7.8.0 ended this script with `if (-not $contract.compatible) { throw }`.
  Forge never emitted a `compatible` field, `-not $null` is `$true`, so it threw
  on every run. The only contract kept between the two repositories is the one
  that can genuinely fail: `forge doctor` after installation, run by this script
  and by the bundle's CI against Forge's latest release.

  The install directory carries NO version suffix, and that is the whole point.

  Every provider stores an MCP server command as a hard absolute path: Claude
  JSON, Kimi JSON, Codex TOML, Grok TOML, Hermes YAML. A version-stamped
  install directory renames itself on every upgrade, so each upgrade silently
  disconnects whichever configs were not rewritten -- and the failure is quiet,
  because a provider that cannot spawn its MCP server just shows no tools.

  Observed on the live machine before 7.9.0: SKYRIM_FORGE_ROOT pointed at
  Skyrim-Forge-5.1.6 (deleted), all five provider configs pointed at
  Skyrim-Forge (never created), and the actual install was version-stamped with
  no virtualenv. Three paths, no two agreeing, MCP dead everywhere.

  So: the SOURCE keeps its version in VERSION.txt (provenance), the INSTALL
  DIRECTORY never does (stability), and an existing version-stamped install is
  migrated onto the versionless name instead of being duplicated beside it.
#>
[CmdletBinding()]
param(
  [string]$PackRoot,
  # The directory Forge is installed INTO -- the same thing
  # SKYRIM_FORGE_ROOT names, e.g. 'D:\Modding\Skyrim Tools\Skyrim-Forge', not
  # the tools folder that contains it. Highest precedence: a caller that
  # names a root means it, even if nothing is there yet. Without it, an
  # existing install or SKYRIM_FORGE_ROOT wins, and failing all of that it
  # goes under LOCALAPPDATA, which needs no admin rights and assumes no
  # drive letter.
  [string]$ForgeRoot,
  [string[]]$Providers = @('Claude','Codex','Grok','Kimi','Hermes','Antigravity'),
  # Compatibility name: Forge owns skills; the bundle owns scoped MCP activation.
  [switch]$BundleOwnsProviderSkills,
  [switch]$SkipProviderSkills,
  [switch]$Offline,
  # -Mode BundledFirst: use the Full-Offline copy when it is present.
  [switch]$PreferBundled,
  [switch]$NoUpdate,
  # Resolve and print the install root, migrate a version-stamped install if one
  # is found, then stop. Path resolution is the part that has broken repeatedly,
  # so it has to be runnable on its own -- TESTS/Test-ForgeRootResolution.ps1
  # drives this switch against synthetic layouts.
  [switch]$ResolveOnly,
  # A local release archive to install instead of resolving one. It needs
  # -SourceSha256: an archive with no reference digest is refused, not trusted.
  [string]$SourceZip,
  [string]$SourceSha256,
  # An extracted Forge tree or checkout to install as-is (no digest check).
  [string]$SourceDir
)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$Providers = @($Providers | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($SkipProviderSkills) { $Providers=@() }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')

# Windows PowerShell 5.1 children get the 5.1 module folders, never the caller's
# PSModulePath: a pwsh 7 parent (and a user-scope PSModulePath that lists the
# PowerShell 7 folders) makes 5.1 load the 7.x Microsoft.PowerShell.Utility, and
# Get-FileHash is gone (Reverse THIS! verify reported every payload failed).
function Get-WinPS51ModulePath {
    $docs=[Environment]::GetFolderPath('MyDocuments')
    $programFiles=$env:ProgramFiles; if (-not $programFiles) { $programFiles=Join-Path $env:SystemDrive 'Program Files' }
    return (@((Join-Path $docs 'WindowsPowerShell\Modules'), (Join-Path $programFiles 'WindowsPowerShell\Modules'),
        (Join-Path ([Environment]::GetFolderPath('System')) 'WindowsPowerShell\v1.0\Modules')) -join ';')
}
function Invoke-WindowsPowerShell51([scriptblock]$Command) {
    # $Command is the literal powershell.exe call line, run with the 5.1 folders.
    $savedModulePath=$env:PSModulePath
    $env:PSModulePath=Get-WinPS51ModulePath
    try { & $Command } finally { $env:PSModulePath=$savedModulePath }
}

$catalogPath = Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json'
$forgeEntry = @(([IO.File]::ReadAllText($catalogPath) | ConvertFrom-Json).components | Where-Object { $_.id -eq 'skyrim-forge' }) | Select-Object -First 1
if (-not $forgeEntry) { throw "CATALOG.json has no skyrim-forge entry: $catalogPath" }
# The release this run installs; set once the archive is resolved.
$forgeVersion = $null

function Resolve-ForgeSource {
  if ($SourceDir) {
    if (-not (Test-Path -LiteralPath (Join-Path $SourceDir 'Install-or-Update.ps1') -PathType Leaf)) { throw "-SourceDir is not a Forge tree: $SourceDir" }
    return (Resolve-Path -LiteralPath $SourceDir).Path
  }
  if ($SourceZip) {
    # A named archive is a decision: refuse it outright instead of silently
    # installing something else.
    if (-not (Test-Path -LiteralPath $SourceZip -PathType Leaf)) { throw "-SourceZip not found: $SourceZip" }
    if ($SourceSha256 -notmatch '^[0-9a-fA-F]{64}$') { throw '-SourceZip needs -SourceSha256 (the release digest); nothing was installed.' }
    if ((Get-FileHash -LiteralPath $SourceZip -Algorithm SHA256).Hash -ne $SourceSha256.ToUpperInvariant()) {
      throw "-SourceZip $SourceZip does not match -SourceSha256 $SourceSha256. Nothing was installed."
    }
    $name = Split-Path -Leaf $SourceZip
    if ($name -notmatch '^Skyrim-Forge-(?<ver>\d+\.\d+\.\d+)\.zip$') { throw "-SourceZip must be a Skyrim-Forge-<version>.zip release archive: $name" }
    $record = [pscustomobject]@{ version = $Matches['ver']; sha256 = $SourceSha256.ToLowerInvariant(); path = (Resolve-Path -LiteralPath $SourceZip).Path; source = 'local archive' }
  } else {
    $record = Resolve-UabsCompanionArchive -Comp $forgeEntry -PackRoot $PackRoot -Downloads (Join-Path (Get-UabsStateRoot) 'downloads') -Offline:$Offline -PreferBundled:$PreferBundled
  }
  if ([version]$record.version -lt [version]$forgeEntry.min_version) { throw "Forge $($record.version) is older than the supported floor $($forgeEntry.min_version)." }
  $script:forgeVersion = $record.version
  Write-Host ("  ..  Skyrim Forge {0} ({1})" -f $record.version, $record.source) -ForegroundColor DarkCyan
  # Extract once per release digest; later runs reuse the verified tree.
  $extractRoot = Join-Path (Get-UabsStateRoot) 'forge-src'
  $extract = Join-Path $extractRoot ($record.version + '-' + $record.sha256.Substring(0, 12).ToLowerInvariant())
  $tree = Join-Path $extract ('Skyrim-Forge-' + $record.version)
  if (-not (Test-Path -LiteralPath (Join-Path $tree 'MANIFEST.json') -PathType Leaf)) {
    $stage = $extract + '.part-' + [guid]::NewGuid().ToString('N')
    try {
      Expand-UabsZip -Zip $record.path -Dest $stage -WipeDest
      if (-not (Test-Path -LiteralPath (Join-Path $stage ('Skyrim-Forge-' + $record.version + '\Install-or-Update.ps1')) -PathType Leaf)) { throw "$(Split-Path -Leaf $record.path) does not contain Skyrim-Forge-$($record.version)\Install-or-Update.ps1" }
      if (Test-Path -LiteralPath $extract) { Remove-Item -LiteralPath $extract -Recurse -Force }
      Move-Item -LiteralPath $stage -Destination $extract
    } finally { if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue } }
  }
  # Only the current extraction is kept.
  foreach ($old in @(Get-ChildItem -LiteralPath $extractRoot -Directory -ErrorAction SilentlyContinue | Where-Object { $_.FullName -ne $extract })) {
    Remove-Item -LiteralPath $old.FullName -Recurse -Force -ErrorAction SilentlyContinue
  }
  return $tree
}

if ($ResolveOnly) { $source = $null } else { $source = Resolve-ForgeSource }
if ($source) {
  $versionText = [IO.File]::ReadAllText((Join-Path $source 'VERSION.txt'))
  if ($versionText -notmatch '(?m)^Skyrim Forge\s+(?<ver>\d+\.\d+\.\d+)\s*$') { throw "Cannot read a version from $source\VERSION.txt" }
  if (-not $SourceDir -and $Matches['ver'] -ne $forgeVersion) { throw "Release archive holds Forge $($Matches['ver']), not the resolved $forgeVersion." }
  $forgeVersion = $Matches['ver']
}

# ---- Resolve ONE versionless install root -------------------------------
# Strip a trailing -1.2 / -1.2.3 from a directory leaf.
function Get-VersionlessRoot([string]$path) {
  if (-not $path) { return $null }
  $path = $path.TrimEnd('\', '/')
  if (Test-Path -LiteralPath (Join-Path $path '.git')) { return $path }
  $leaf = Split-Path -Leaf $path
  $parent = Split-Path -Parent $path
  if ($parent -and $leaf -match '^(?<stem>.+?)-\d+(?:\.\d+)*$') { return (Join-Path $parent $Matches['stem']) }
  return $path
}

# Process env before the persisted User value: a caller that exported
# SKYRIM_FORGE_ROOT for this run means it, and the persisted value is normally
# the same string anyway. It also keeps the resolver testable without writing to
# the user's registry.
$declared = $env:SKYRIM_FORGE_ROOT
if (-not $declared) { $declared = [Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT', 'User') }
$default = Join-Path (Join-Path $env:LOCALAPPDATA 'Skyrim-Tools') 'Skyrim-Forge'

# An explicitly named root is a decision, not a guess, so its parent is created
# rather than skipped. The other candidates must already exist to be considered.
if ($ForgeRoot) {
  $explicit = Get-VersionlessRoot $ForgeRoot
  # The natural mistake is to pass the tools FOLDER ('D:\Modding\Skyrim Tools')
  # instead of the install directory inside it. That is a directory full of
  # someone else's tools, and this installer replaces the directory it is
  # given. Say so instead of scattering Forge across xEdit.
  $marks = @('Install-or-Update.ps1', 'VERSION.txt', 'skyrim_forge', '.venv', 'Workspaces')
  if ((Test-Path -LiteralPath $explicit -PathType Container) -and
      -not (@($marks | Where-Object { Test-Path -LiteralPath (Join-Path $explicit $_) }).Count) -and
      @(Get-ChildItem -LiteralPath $explicit -Force).Count -gt 0) {
    throw "-ForgeRoot is the directory Forge is installed INTO, and '$explicit' already holds other files. Use '$(Join-Path $explicit 'Skyrim-Forge')'."
  }
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $explicit) | Out-Null
}

$target = $null
$migrationNote = $null
foreach ($candidate in @($ForgeRoot, $declared, $default)) {
  if (-not $candidate) { continue }
  $wanted = Get-VersionlessRoot $candidate
  $parent = Split-Path -Parent $wanted
  if (-not $parent -or -not (Test-Path -LiteralPath $parent -PathType Container)) { continue }

  # Already versionless and present: upgrade in place, nothing to migrate.
  if (Test-Path -LiteralPath $wanted -PathType Container) { $target = $wanted; break }

  # A version-stamped install of the same product is the thing that keeps
  # breaking configs. Move it onto the versionless name -- move, never copy, so
  # the machine is not left with two installs and one of them stale.
  $stem = Split-Path -Leaf $wanted
  $stemRx = '^' + [regex]::Escape($stem) + '-(?<ver>\d+(?:\.\d+)*)$'
  $legacy = @()
  foreach ($dir in (Get-ChildItem -LiteralPath $parent -Directory -ErrorAction SilentlyContinue)) {
    if ($dir.Name -notmatch $stemRx) { continue }
    if (Test-Path -LiteralPath (Join-Path $dir.FullName '.git')) { continue }
    # [version] needs at least two parts, so "6" would not parse on its own.
    $text = $Matches['ver']
    while (($text -split '\.').Count -lt 2) { $text = $text + '.0' }
    $parsed = $null
    if (-not [version]::TryParse($text, [ref]$parsed)) { continue }
    $legacy += [pscustomobject]@{ Version = $parsed; Full = $dir.FullName }
  }
  if ($legacy.Count -gt 0) {
    $from = (($legacy | Sort-Object Version -Descending)[0]).Full
    Move-Item -LiteralPath $from -Destination $wanted
    # Held, not printed yet: under -ResolveOnly this script's stdout is a
    # contract -- exactly one line, the resolved path -- and a chatty notice
    # would be parsed as part of it by any caller.
    $migrationNote = '  ..  migrated version-stamped Forge install: ' + (Split-Path -Leaf $from) + ' -> ' + $stem
    $target = $wanted
    break
  }

  # Nothing installed here yet. A named root and the default may be created
  # fresh; a stale SKYRIM_FORGE_ROOT pointing at nothing should not be.
  if ($candidate -eq $ForgeRoot -or $candidate -eq $default) { $target = $wanted; break }
}
if (-not $target) { $target = $default }
if ($target -match '-\d+(?:\.\d+)*$') { throw "Refusing a version-stamped Forge install directory: $target" }
if ($ResolveOnly) { Write-Output $target; exit 0 }
if ($migrationNote) { Write-Host $migrationNote -ForegroundColor DarkCyan }

# ---- Stage fresh source or delegate the existing owner's preserving update.

# VERSION.txt alone is not an upgrade key. v7.9.1 ships Forge as in-tree source,
# and a bundle hotfix may legitimately change Forge scripts while keeping the
# product version at 6.0.0. If we gate refreshes only on VERSION.txt, the AIO can
# package a fixed Register-MCP.ps1 and then execute an older live copy forever.
# Compare the live shipped tree against the source MANIFEST instead. This also
# repairs a locally modified/missing shipped file without touching user state.
$script:KeptNewerForgeVersion = $null
function Test-ForgeShippedContentCurrent {
  param([string]$SourceRoot, [string]$InstalledRoot)
  if (-not (Test-Path -LiteralPath $InstalledRoot -PathType Container)) { return $false }
  if (Test-Path -LiteralPath (Join-Path $InstalledRoot '.git')) {
    $versionFile = Join-Path $InstalledRoot 'VERSION.txt'
    if (-not (Test-Path -LiteralPath $versionFile -PathType Leaf)) { throw 'Forge source checkout has no version; update its owner repository instead of replacing it.' }
    $versionText = [IO.File]::ReadAllText($versionFile)
    if ($versionText -notmatch '(?m)^Skyrim Forge\s+(?<ver>\d+\.\d+\.\d+)\s*$') { throw 'Forge source checkout has an invalid version; no files replaced.' }
    $have = $Matches['ver']
    if ([version]$have -lt [version]$forgeVersion) { throw "Forge source checkout $have needs a Git update to $forgeVersion or newer; no source files replaced: $InstalledRoot" }
    $script:KeptNewerForgeVersion = $have
    return $true
  }
  $installedVersionPath = Join-Path $InstalledRoot 'VERSION.txt'
  if (Test-Path -LiteralPath $installedVersionPath -PathType Leaf) {
    $installedVerText = [IO.File]::ReadAllText($installedVersionPath)
    if ($installedVerText -match '(?m)^Skyrim Forge\s+(?<ver>\d+\.\d+\.\d+)\s*$') {
      $parsedHave = $null; $parsedWant = $null
      if ([version]::TryParse($Matches['ver'], [ref]$parsedHave) -and
          [version]::TryParse($forgeVersion, [ref]$parsedWant) -and
          $parsedHave -gt $parsedWant) {
        $script:KeptNewerForgeVersion = $Matches['ver']
        return $true
      }
    }
  }
  $sourceManifestPath = Join-Path $SourceRoot 'MANIFEST.json'
  $installedManifestPath = Join-Path $InstalledRoot 'MANIFEST.json'
  if (-not (Test-Path -LiteralPath $sourceManifestPath -PathType Leaf)) { throw "Bundled Forge MANIFEST.json missing: $sourceManifestPath" }
  if (-not (Test-Path -LiteralPath $installedManifestPath -PathType Leaf)) { return $false }

  $sourceManifestHash = (Get-FileHash -LiteralPath $sourceManifestPath -Algorithm SHA256).Hash
  $installedManifestHash = (Get-FileHash -LiteralPath $installedManifestPath -Algorithm SHA256).Hash
  if ($sourceManifestHash -ine $installedManifestHash) { return $false }

  $manifest = [IO.File]::ReadAllText($sourceManifestPath) | ConvertFrom-Json
  foreach ($entry in @($manifest.files)) {
    $relative = ([string]$entry.path) -replace '/', '\'
    $installedFile = Join-Path $InstalledRoot $relative
    if (-not (Test-Path -LiteralPath $installedFile -PathType Leaf)) { return $false }
    if ((Get-Item -LiteralPath $installedFile).Length -ne [long]$entry.size) { return $false }
    $actualHash = (Get-FileHash -LiteralPath $installedFile -Algorithm SHA256).Hash
    if ($actualHash -ine [string]$entry.sha256) { return $false }
  }
  return $true
}

$refreshRequired = -not (Test-ForgeShippedContentCurrent -SourceRoot $source -InstalledRoot $target)
if ($refreshRequired -and $NoUpdate -and (Test-Path -LiteralPath (Join-Path $target 'VERSION.txt'))) { throw 'Forge source needs an owner update; -NoToolUpdates preserved the installed version.' }
if ($refreshRequired) {
  Write-Host '  .. Skyrim Forge shipped content differs from this bundle; refreshing source tree (same-version hotfixes included)' -ForegroundColor DarkCyan
  if (Test-Path -LiteralPath (Join-Path $target 'MANIFEST.json') -PathType Leaf) {
    # The owner preserves private trees and verifies its previous payload before replacing it.
    $ownerUpdater=Join-Path $source 'Update-Forge.ps1'
    if (-not (Test-Path -LiteralPath $ownerUpdater -PathType Leaf)) { throw 'Forge release lacks its preserving source updater.' }
    Invoke-WindowsPowerShell51 { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ownerUpdater -Root $target -SourceDir $source -SkipSetup }
    if ($LASTEXITCODE -ne 0) { throw 'Forge owner source update failed.' }
  } else {
  if ((Test-Path -LiteralPath $target) -and @(Get-ChildItem -LiteralPath $target -Force).Count) {
    throw "Existing Forge directory has no owner manifest; preserve it and repair its owner receipt before updating: $target"
  }
  $base = Split-Path -Parent $target
  New-Item -ItemType Directory -Force -Path $base | Out-Null
  $stage = Join-Path $base ('.forge-stage-' + [guid]::NewGuid().ToString('N'))
  $backup = $target + '.backup-' + [guid]::NewGuid().ToString('N')
  try {
    # Copy only declared release files, never a developer checkout's .git/venv/private files.
    $manifest=[IO.File]::ReadAllText((Join-Path $source 'MANIFEST.json')) | ConvertFrom-Json
    $paths=@($manifest.files | ForEach-Object path) + @('MANIFEST.json')
    foreach ($rel in @($paths | Select-Object -Unique)) {
      if ($rel -match '(^|[/\\])\.git([/\\]|$)' -or [IO.Path]::IsPathRooted($rel)) { throw "Unsafe Forge release path: $rel" }
      $from=Join-Path $source $rel; $to=Join-Path $stage $rel
      if (-not (Test-UabsPathWithin $from $source) -or -not (Test-UabsPathWithin $to $stage)) { throw "Forge release path escapes root: $rel" }
      if (-not (Test-Path -LiteralPath $from -PathType Leaf)) { throw "Forge release file missing: $rel" }
      New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to) | Out-Null
      Copy-Item -LiteralPath $from -Destination $to -Force
    }
    if (-not (Test-Path -LiteralPath (Join-Path $stage 'Install-or-Update.ps1') -PathType Leaf)) { throw 'Staged Forge tree is incomplete.' }
    if (Test-Path -LiteralPath $target -PathType Container) { Move-Item -LiteralPath $target -Destination $backup }
    try { Move-Item -LiteralPath $stage -Destination $target }
    catch {
      if ((Test-Path -LiteralPath $backup) -and -not (Test-Path -LiteralPath $target)) { Move-Item -LiteralPath $backup -Destination $target }
      throw
    }
    if (Test-Path -LiteralPath $backup) { Write-Host ("  OK  Previous Forge deployment retained: " + $backup) }
  } finally { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
  }
} elseif ($script:KeptNewerForgeVersion) {
  Write-Host ("  OK  Skyrim Forge parallel/external install kept ({0}, bundle has {1}): {2}" -f $script:KeptNewerForgeVersion, $forgeVersion, $target) -ForegroundColor Green
} else {
  Write-Host '  OK  Skyrim Forge shipped content already matches this bundle exactly' -ForegroundColor Green
}

function Invoke-ForgeOwnerSetup {
  Invoke-WindowsPowerShell51 { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $target 'Install-or-Update.ps1') -BootstrapPython }
  if ($LASTEXITCODE -ne 0) {
    # The shared-Python patch update (same feature line) cannot replace
    # pythoncore while AI apps/MCP servers hold its files. That must not
    # abort the whole bundle install: keep the existing, verified Forge
    # venv and defer the patch update to a later run with apps closed.
    $venvPy = Join-Path $target '.venv\Scripts\python.exe'
    $forgeVenvOk = $false
    if (Test-Path -LiteralPath $venvPy) {
      & $venvPy -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>$null
      $forgeVenvOk = ($LASTEXITCODE -eq 0)
    }
    if ($forgeVenvOk) {
      Write-Warning ('Forge setup failed before completion (usually the shared Python patch update: pythoncore files held by running AI apps). Existing Forge venv verified and kept; the Python patch update is DEFERRED - close your AI apps and rerun START-HERE.bat to apply it. Install continues.')
    } else { throw 'Forge setup failed.' }
  }
}
# The installed tree already is the resolved release (same VERSION, same shipped
# files) and has its venv: the owner setup pass is skipped (it re-resolved and
# re-hashed the same release, about 24 s). The doctor below still has to pass;
# if it does not, the skipped setup runs after all and the doctor runs again.
$script:ForgeSetupSkipped = $false
if (-not $Offline -and -not $NoUpdate) {
  if (-not $refreshRequired -and -not $script:KeptNewerForgeVersion -and (Test-Path -LiteralPath (Join-Path $target '.venv\Scripts\python.exe') -PathType Leaf)) {
    Write-Host ("  OK  Skyrim Forge $forgeVersion is the resolved release; owner setup skipped") -ForegroundColor Green
    $script:ForgeSetupSkipped = $true
  } else { Invoke-ForgeOwnerSetup }
}

# Forge is the only writer of the optional Skyrim skills. The legacy switch
# now means the bundle owns MCP activation, not the skill payload.
# GrokBot has no local skill store Forge knows: its skills live in the Grok Bot workspace.
foreach ($provider in @($Providers | Where-Object { $_ -ne 'GrokBot' })) {
  Invoke-WindowsPowerShell51 { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $target 'Install-Skyrim-Pack.ps1') -Provider $provider }
  if ($LASTEXITCODE -ne 0) { throw "Forge skill installation failed for $provider." }
  if (-not $BundleOwnsProviderSkills -and $provider -ne 'Antigravity') {
    Invoke-WindowsPowerShell51 { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $target 'Register-MCP.ps1') -Provider $provider -Yes -ReportPath (Join-Path $target ("REGISTER-$provider.json")) }
    if ($LASTEXITCODE -ne 0) { throw "Forge MCP registration failed for $provider." }
  }
}

# ---- Prove it actually runs ---------------------------------------------
# Not a version handshake: CATALOG.json carries only a floor, and a negotiated
# range can only go stale and start rejecting a working release, which is one edit
# away from the 7.8.0 bug. `doctor` answers a question that can still genuinely be
# no: does this install run, find its native helper, and read its config?
# TESTS/test_release_contract.py checks every field read below against the latest
# Forge release that CI fetched.
$python = Join-Path $target '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Forge venv Python is missing after installation.' }
if ($script:ForgeSetupSkipped) {
  $prevEap=$ErrorActionPreference; $ErrorActionPreference='Continue'
  $probe = (& $python -m skyrim_forge doctor 2>&1 | Out-String)
  $probeExit = $LASTEXITCODE
  $ErrorActionPreference=$prevEap
  $probeOk = $false
  if ($probeExit -eq 0) { try { $probeDoc = $probe | ConvertFrom-Json; $probeOk = ($probeDoc.result -eq 'PASS' -and $probeDoc.read_only_ready) } catch { $probeOk = $false } }
  if (-not $probeOk) {
    Write-Host '  ..  Skyrim Forge doctor did not pass on the skipped path; running the owner setup' -ForegroundColor DarkCyan
    Invoke-ForgeOwnerSetup
  }
}
$expectedInstalledVersion = if ($script:KeptNewerForgeVersion) { $script:KeptNewerForgeVersion } else { $forgeVersion }
$installedText = [IO.File]::ReadAllText((Join-Path $target 'VERSION.txt'))
if ($installedText -notmatch ('(?m)^Skyrim Forge\s+' + [regex]::Escape($expectedInstalledVersion) + '\s*$')) {
  throw "Installed Forge is not the expected version ($expectedInstalledVersion): $target"
}
$prevEap=$ErrorActionPreference; $ErrorActionPreference='Continue'
$doctorRaw = (& $python -m skyrim_forge doctor 2>&1 | Out-String)
$ErrorActionPreference=$prevEap
if ($LASTEXITCODE -ne 0) { throw "Forge doctor failed after installation.`n$doctorRaw" }
$doctor = $doctorRaw | ConvertFrom-Json
if ($doctor.result -ne 'PASS') { throw "Forge doctor reports $($doctor.result) after installation.`n$doctorRaw" }
if (-not $doctor.read_only_ready) { throw "Forge installed but is not read-only ready.`n$doctorRaw" }

[Environment]::SetEnvironmentVariable('SKYRIM_FORGE_ROOT',$target,'User')
$env:SKYRIM_FORGE_ROOT = $target
Write-Host ("  OK  Skyrim Forge $forgeVersion installed and healthy -> $target") -ForegroundColor Green
