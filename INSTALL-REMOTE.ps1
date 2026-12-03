<#
.SYNOPSIS
  Ultimate AI Starter Bundle - remote one-click install from GitHub.

.DESCRIPTION
  For a FRESH machine with nothing installed. Downloads the latest (or a
  pinned) release of the Ultimate AI Starter Bundle, atomically installs it at
  %LOCALAPPDATA%\Programs\Ultimate-AI-Starter-Bundle, and runs the real installer
  (INSTALL-AIO.ps1) from the pack root.

  One-liner (auto-detect installed providers; all five on an empty machine):

    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/SenjuWoo/Ultimate-AI-Starter-Bundle/main/INSTALL-REMOTE.ps1 | iex"

  With parameters:

    powershell -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create((irm https://raw.githubusercontent.com/SenjuWoo/Ultimate-AI-Starter-Bundle/main/INSTALL-REMOTE.ps1))) -Providers Claude,Grok"

  Re-running updates the stable install when the release tag changes. Use
  -Force to refresh the same tag.

.PARAMETER Tag
  Release tag to fetch, e.g. 'v8.0.0'. Empty (default) = latest release.

.PARAMETER Providers
  Providers to install for (default: auto-detect; all five if none are installed).

.PARAMETER DestRoot
  Where the bundle lives. Default:
  %LOCALAPPDATA%\Programs\Ultimate-AI-Starter-Bundle.

.PARAMETER Force
  Re-download even when a usable copy already exists at DestRoot.

.PARAMETER SkipPreamble
  Forwarded to INSTALL-AIO.ps1 - do not wire the SOUL/AIO preamble blocks.

.PARAMETER SkipHouseCarlSetup
  Forwarded to INSTALL-AIO.ps1 - skip houseCARL MO2/Vortex setup.

.PARAMETER KeepZip
  Keep the downloaded release zip in %TEMP% instead of deleting it.

.PARAMETER SelfUpdate
  Set by INSTALL-AIO.ps1's START-HERE update check. A failure before the new
  installer starts exits 20, so the caller can install its local copy instead.

.PARAMETER InstallerArgs
  Extra arguments forwarded verbatim to the new INSTALL-AIO.ps1.
#>
[CmdletBinding()]
param(
  [string]$Tag = '',
  [string[]]$Providers = @(),
  [string]$DestRoot = (Join-Path $env:LOCALAPPDATA 'Programs\Ultimate-AI-Starter-Bundle'),
  [switch]$Force,
  [switch]$SkipPreamble,
  [switch]$SkipHouseCarlSetup,
  [switch]$KeepZip,
  [switch]$SelfUpdate,
  # Re-downloading from codeload, or installing an asset the API published
  # without a digest, both mean "bytes nobody verified". Only an explicit
  # opt-in may do that; the default must fail rather than downgrade.
  [switch]$AllowUnverified,
  [string[]]$InstallerArgs = @()
)

$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 redraws the progress bar per chunk; on a 100 MB release
# asset that costs minutes. Downloads report their own size when done.
$ProgressPreference = 'SilentlyContinue'
$Owner = 'SenjuWoo'
$Repo = 'Ultimate-AI-Starter-Bundle'
$Api = "https://api.github.com/repos/$Owner/$Repo"
$H = @{ 'User-Agent' = 'Ultimate-AI-Starter-Bundle/remote-installer' }

# 20 until the new installer starts: nothing was replaced, the caller's copy is whole.
$script:FailCode = $(if ($SelfUpdate) { 20 } else { 1 })
function Fail([string]$m) { Write-Host ('XX  ' + $m) -ForegroundColor Red; exit $script:FailCode }
function Step([string]$m) { Write-Host ('==> ' + $m) -ForegroundColor Cyan }
function Ok([string]$m)   { Write-Host ('  OK  ' + $m) -ForegroundColor Green }
function Warn([string]$m) { Write-Host ('  !!  ' + $m) -ForegroundColor Yellow }

Write-Host ''
Write-Host '=====================================================' -ForegroundColor Magenta
Write-Host ' Ultimate AI Starter Bundle - REMOTE INSTALLER' -ForegroundColor Magenta
Write-Host '=====================================================' -ForegroundColor Magenta
Write-Host ''

# ---------- 1. Resolve release ----------
$tag = $Tag
if (-not $tag) {
  Step 'Resolving latest release tag'
  try {
    $rel = Invoke-RestMethod -Uri "$Api/releases/latest" -Headers $H -TimeoutSec 60
    $tag = [string]$rel.tag_name
  } catch {
    Fail ("Cannot reach GitHub API: " + $_.Exception.Message)
  }
  if (-not $tag) { Fail 'Latest release returned no tag.' }
  Ok "latest release: $tag"
} else {
  if ($tag -notmatch '^v?[0-9]') { Fail "Tag '$tag' does not look like a version tag." }
  if (-not $tag.StartsWith('v')) { $tag = 'v' + $tag }
  Ok "pinned tag: $tag"
}

# ---------- 2. Reuse current stable copy ----------
$dest = $DestRoot
# Set only when this run replaces an install. A reused copy has nothing to roll back to.
$previous = $null
$catalog = Join-Path $dest 'BUNDLED-TOOLS\CATALOG.json'
$installedVersion = ''
$versionFile = Join-Path $dest 'VERSION.txt'
if (Test-Path -LiteralPath $versionFile -PathType Leaf) { $installedVersion = ([IO.File]::ReadAllText($versionFile)).Trim() }
if (-not $Force -and (Test-Path -LiteralPath $catalog) -and $installedVersion -eq $tag) {
  Ok ("bundle $tag already current at $dest - reusing it (-Force to refresh)")
} else {
  # ---------- 3. Download ----------
  Step "Downloading $tag"
  $zip = Join-Path $env:TEMP ("Ultimate-AI-Starter-Bundle-" + $tag + '.zip')
  try {
    $rel = Invoke-RestMethod -Uri "$Api/releases/tags/$tag" -Headers $H -TimeoutSec 60
    # Prefer the self-contained release deterministically. GitHub asset order is
    # not an API contract; selecting the first ZIP could silently choose Core.
    $asset = @($rel.assets | Where-Object { $_.name -like '*-Full-Offline.zip' }) | Select-Object -First 1
    if (-not $asset) { $asset = @($rel.assets | Where-Object { $_.name -like '*-Core.zip' }) | Select-Object -First 1 }
    if (-not $asset) { $asset = @($rel.assets | Where-Object { $_.name -like '*.zip' }) | Select-Object -First 1 }
    if ($asset) {
      Ok ("release asset: " + $asset.name)
      Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zip -Headers $H -TimeoutSec 1800
      # GitHub publishes a SHA-256 for every release asset; refuse a mismatch.
      if ([string]$asset.digest -match '^sha256:([0-9a-fA-F]{64})$') {
        $want = $Matches[1].ToLowerInvariant()
        $got = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($got -ne $want) { Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue; Fail ("release asset digest mismatch (expected $want, got $got)") }
        Ok 'release asset SHA-256 verified'
      } elseif ($AllowUnverified) {
        Warn 'release asset published no digest - installing unverified bytes because -AllowUnverified was given'
      } else {
        # A missing digest is not "nothing to check": it means these bytes cannot
        # be tied to the release, so the default is to stop rather than downgrade.
        Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
        Fail "release asset $($asset.name) has no published SHA-256; re-run with -AllowUnverified only if you accept unverified bytes"
      }
    } elseif ($AllowUnverified) {
      Warn 'no zip asset on the release - falling back to the source archive (-AllowUnverified)'
      Invoke-WebRequest -Uri "https://codeload.github.com/$Owner/$Repo/zip/refs/tags/$tag" -OutFile $zip -Headers $H -TimeoutSec 1800
    } else {
      Fail "release $tag has no zip asset to verify; re-run with -AllowUnverified to build from the source archive instead"
    }
  } catch {
    Fail ("download failed: " + $_.Exception.Message)
  }
  if (-not (Test-Path -LiteralPath $zip) -or (Get-Item $zip).Length -lt 10000) {
    Fail 'downloaded archive is missing or empty'
  }
  Ok ("downloaded {0:N1} MB" -f ((Get-Item $zip).Length / 1MB))

  # ---------- 4. Extract ----------
  Step 'Extracting'
  $stage = Join-Path $env:TEMP ("uabs-$tag-" + [guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Force -Path $stage | Out-Null
  try {
    Expand-Archive -LiteralPath $zip -DestinationPath $stage -Force
    $kids = @(Get-ChildItem -LiteralPath $stage -Force | Where-Object { $_.Name -ne '__MACOSX' })
    $root = $stage
    if ($kids.Count -eq 1 -and $kids[0].PSIsContainer) { $root = $kids[0].FullName }
    if (-not (Test-Path (Join-Path $root 'BUNDLED-TOOLS\CATALOG.json'))) {
      Fail 'extracted archive does not look like the bundle (no BUNDLED-TOOLS\CATALOG.json)'
    }
    $extractedVersionFile = Join-Path $root 'VERSION.txt'
    if (-not (Test-Path -LiteralPath $extractedVersionFile -PathType Leaf)) { Fail 'extracted archive has no VERSION.txt' }
    $extractedVersion = ([IO.File]::ReadAllText($extractedVersionFile)).Trim()
    if ($extractedVersion -ne $tag) { Fail "archive version $extractedVersion does not match requested tag $tag" }

    $destParent = Split-Path -Parent $dest
    New-Item -ItemType Directory -Force -Path $destParent | Out-Null
    $previous = $dest + '.previous'
    # The old rollback copy is set aside, not deleted, until the new tree is in
    # place: a failed swap (locked files, running from inside the install) must
    # still leave a working install and a rollback copy behind.
    $stale = $null
    if (Test-Path -LiteralPath $previous) {
      if (-not (Test-Path -LiteralPath (Join-Path $previous 'BUNDLED-TOOLS\CATALOG.json'))) {
        Fail "refusing to delete unrecognized rollback directory: $previous"
      }
      $stale = $previous + '.stale-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
      try { Move-Item -LiteralPath $previous -Destination $stale }
      catch { Fail ("cannot set aside the old rollback copy ${previous}: " + $_.Exception.Message + ' - nothing was replaced') }
    }
    try {
      if (Test-Path -LiteralPath $dest) { Move-Item -LiteralPath $dest -Destination $previous }
    } catch {
      if ($stale -and -not (Test-Path -LiteralPath $previous)) { Move-Item -LiteralPath $stale -Destination $previous -ErrorAction SilentlyContinue }
      Fail ("cannot move the current install aside (files in use? close apps running from $dest): " + $_.Exception.Message + ' - nothing was replaced')
    }
    try {
      Move-Item -LiteralPath $root -Destination $dest
    } catch {
      if ((Test-Path -LiteralPath $previous) -and -not (Test-Path -LiteralPath $dest)) {
        Move-Item -LiteralPath $previous -Destination $dest
      }
      if ($stale -and -not (Test-Path -LiteralPath $previous)) { Move-Item -LiteralPath $stale -Destination $previous -ErrorAction SilentlyContinue }
      throw
    }
    if ($stale) { Remove-Item -LiteralPath $stale -Recurse -Force -ErrorAction SilentlyContinue }
    Ok ("bundle -> $dest")
  } finally {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
    if (-not $KeepZip) { Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue }
  }
}

# ---------- 5. Run the real installer ----------
$installer = Join-Path $dest 'INSTALL-AIO.ps1'
if (-not (Test-Path -LiteralPath $installer)) { Fail "installer missing: $installer" }
$args = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $installer)
if ($Providers -and $Providers.Count -gt 0) { $args += '-Providers', ($Providers -join ',') }
if ($SkipPreamble) { $args += '-SkipPreamble' }
if ($SkipHouseCarlSetup) { $args += '-SkipHouseCarlSetup' }
if ($InstallerArgs.Count) { $args += $InstallerArgs }
Step "Running installer from $dest"
$script:FailCode = 1
& powershell @args
if ($LASTEXITCODE -ne 0) {
  $instCode = $LASTEXITCODE
  # The new tree failed its own installer. Put the working one back: an update
  # that half-configures the machine and leaves the broken tree in place is
  # worse than no update. The rollback copy stays until a later success.
  if ($previous -and (Test-Path -LiteralPath $previous) -and (Test-Path -LiteralPath (Join-Path $previous 'BUNDLED-TOOLS\CATALOG.json'))) {
    if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $dest) {
      # Moving now would nest the rollback copy inside the half-removed tree.
      Warn ("installer exit code {0}; could not remove the failed install at {1} (files in use?). The previous install is intact at {2}: close running apps, delete {1}, then rename {2} back." -f $instCode, $dest, $previous)
    } else {
      Move-Item -LiteralPath $previous -Destination $dest -ErrorAction SilentlyContinue
      if (Test-Path -LiteralPath (Join-Path $dest 'BUNDLED-TOOLS\CATALOG.json')) {
        Warn ("installer exit code {0}; restored the previous install at {1}" -f $instCode, $dest)
      } else {
        Warn ("installer exit code {0}; restoring the previous install FAILED. It is still at {1}: rename it to {2}." -f $instCode, $previous, $dest)
      }
    }
  }
  Fail ('installer exit code: ' + $instCode)
}

# V7 remote installs used version-named children inside the state directory.
# Delete only children that carry the bundle catalog marker.
$legacyRoot = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle'
if (Test-Path -LiteralPath $legacyRoot -PathType Container) {
  foreach ($legacy in @(Get-ChildItem -LiteralPath $legacyRoot -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^v\d' })) {
    if (Test-Path -LiteralPath (Join-Path $legacy.FullName 'BUNDLED-TOOLS\CATALOG.json')) {
      Remove-Item -LiteralPath $legacy.FullName -Recurse -Force
      Ok ('removed obsolete version-stamped bundle: ' + $legacy.FullName)
    }
  }
}

Write-Host ''
Write-Host '=====================================================' -ForegroundColor Green
Write-Host ' DONE. Fully restart every AI app you use.' -ForegroundColor Green
Write-Host (' Bundle: ' + $dest) -ForegroundColor Green
Write-Host ' Update later: run TOOLS\Update-From-GitHub.ps1' -ForegroundColor Green
Write-Host '=====================================================' -ForegroundColor Green
