<#
.SYNOPSIS
  Merge portable provider starter settings into each AI home.

.DESCRIPTION
  New users get a working settings.json / config.toml / config.yaml without
  copying anyone else's machine. Existing homes are never clobbered:

  - Claude JSON: fill missing keys. Never touch hooks (Install-Completeness-Gate)
    or CLAUDE.md (0-NATIVE-REASONING / SOUL preamble).
  - Codex / Kimi / Hermes: copy the template only when the dest file is absent.
  - Grok: copy if absent; if present, only ensure mcp-search is disabled.

  Templates live in 1-TAILORED-PROVIDER-TREES\<Provider>\COPY-TO-PROVIDER-HOME\.
  A template containing a user-profile path or another drive's path is refused.
#>
[CmdletBinding()]
param(
  [string]$PackRoot,
  [string[]]$Providers = @('Claude', 'Codex', 'Grok', 'Kimi', 'Hermes', 'Antigravity', 'GrokBot'),
  [switch]$SkipHermes
)

$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
$catalog = Get-UabsCatalog
$tailored = Join-Path $PackRoot '1-TAILORED-PROVIDER-TREES'

function Test-UabsPortableTemplate {
  param([string]$Path)
  $raw = [IO.File]::ReadAllText($Path)
  if ($raw -match '(?i)C:\\Users\\[^\\\s"]+' -or $raw -match '(?i)/Users/[^/\s"]+' -or $raw -match '(?i)(?<![a-z])[d-z]:[\\/]') {
    throw ("Refusing machine-local template (contains a user path or a path on another drive): " + $Path)
  }

  # A starter template carries portable PREFERENCES. MCP registration belongs to
  # INSTALL-AIO.ps1 and Set-McpProfile.ps1, which read what is actually
  # installed on this machine and choose the scope each server belongs in.
  #
  # Through 7.9.7 the Hermes starter carried five live servers. Because the copy
  # is whole-file, each became a fresh-install default that outranked the
  # bundle's own decisions: sequential-thinking after 7.9.7 measured it out of
  # the always-on core, a GitHub package upstream had withdrawn, an unpinned
  # @latest server, and a 25-tool web server duplicating a native capability.
  # The file's own header said it must never contain a live MCP command. Only a
  # check can hold that line, so refuse the SHAPE rather than the four symptoms.
  $code = (($raw -split "`r?`n") | Where-Object { $_ -notmatch '^\s*(#|//)' }) -join "`n"
  $mcpShapes = [ordered]@{
    'YAML mcp_servers mapping' = '(?m)^[ \t]*mcp_servers:[ \t]*\r?\n[ \t]+\S'
    'TOML mcp_servers table'   = '(?m)^[ \t]*\[[ \t]*mcp[_.]servers\.'
    'JSON mcpServers object'   = '(?m)"mcpServers"[ \t]*:[ \t]*\{[ \t\r\n]*"'
  }
  foreach ($shape in $mcpShapes.Keys) {
    if ($code -match $mcpShapes[$shape]) {
      throw ("Refusing starter template with live MCP entries (" + $shape + "): " + $Path +
             " -- MCP is wired by INSTALL-AIO.ps1 and Set-McpProfile.ps1 from what is installed, not copied from a template.")
    }
  }

  # An unpinned server can change its tool surface mid-session, and npx will
  # happily reuse a broken cache. The catalog pins every server it owns; a
  # template is not the place the policy gets an exemption.
  if ($code -match '@latest') {
    throw ("Refusing starter template with an unpinned @latest package: " + $Path)
  }
}

function Backup-UabsFile {
  param([string]$Path)
  if (Test-Path -LiteralPath $Path -PathType Leaf) {
    Copy-Item -LiteralPath $Path -Destination ($Path + '.before-starter-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff') + '.bak') -Force
  }
}

function Merge-UabsClaudeSettings {
  param([string]$Src, [string]$Dest)
  Test-UabsPortableTemplate -Path $Src
  $srcObj = [IO.File]::ReadAllText($Src) | ConvertFrom-Json
  $destDir = Split-Path -Parent $Dest
  if (-not (Test-Path -LiteralPath $destDir)) {
    Write-UabsWarn 'Claude home not present; skipped settings.json'
    return
  }
  $destObj = if (Test-Path -LiteralPath $Dest) {
    [IO.File]::ReadAllText($Dest) | ConvertFrom-Json
  } else {
    [pscustomobject]@{}
  }
  $changed = $false
  foreach ($p in $srcObj.PSObject.Properties) {
    if ($p.Name -eq 'hooks') { continue }
    if ($destObj.PSObject.Properties.Name -notcontains $p.Name) {
      $destObj | Add-Member -NotePropertyName $p.Name -NotePropertyValue $p.Value
      $changed = $true
    } elseif ($p.Name -eq 'modelSettings') {
      # Claude Code keeps effort per model version and ignores the plain
      # effortLevel from the 5.5 models on. A level the user saved for a model stays.
      foreach ($m in $p.Value.PSObject.Properties) {
        if ($destObj.modelSettings -isnot [pscustomobject]) { break }
        $have = $destObj.modelSettings.PSObject.Properties[$m.Name]
        if (-not $have) {
          $destObj.modelSettings | Add-Member -NotePropertyName $m.Name -NotePropertyValue $m.Value
          $changed = $true
        } elseif ($have.Value -is [pscustomobject] -and -not $have.Value.PSObject.Properties['effortLevel']) {
          $have.Value | Add-Member -NotePropertyName effortLevel -NotePropertyValue $m.Value.effortLevel
          $changed = $true
        }
      }
    } elseif ($p.Name -eq 'extraKnownMarketplaces') {
      if ($destObj.PSObject.Properties.Name -notcontains 'extraKnownMarketplaces') {
        $destObj | Add-Member -NotePropertyName extraKnownMarketplaces -NotePropertyValue $p.Value
        $changed = $true
      } else {
        foreach ($m in $p.Value.PSObject.Properties) {
          if ($destObj.extraKnownMarketplaces.PSObject.Properties.Name -notcontains $m.Name) {
            $destObj.extraKnownMarketplaces | Add-Member -NotePropertyName $m.Name -NotePropertyValue $m.Value
            $changed = $true
          }
        }
      }
    }
  }
  if ($changed) {
    Backup-UabsFile -Path $Dest
    $utf8 = New-Object System.Text.UTF8Encoding $false
    [IO.File]::WriteAllText($Dest, (($destObj | ConvertTo-Json -Depth 20) + [Environment]::NewLine), $utf8)
    Write-UabsOk ('Claude settings.json merged: ' + $Dest)
  } else {
    Write-UabsOk 'Claude settings.json already had starter keys'
  }
}

function Copy-UabsStarterIfMissing {
  param([string]$Src, [string]$Dest, [string]$Label)
  Test-UabsPortableTemplate -Path $Src
  $destDir = Split-Path -Parent $Dest
  if (-not (Test-Path -LiteralPath $destDir)) {
    Write-UabsWarn ("{0} home not present; skipped {1}" -f $Label, (Split-Path -Leaf $Dest))
    return
  }
  if (Test-Path -LiteralPath $Dest -PathType Leaf) {
    Write-UabsOk ("{0} existing {1} preserved" -f $Label, (Split-Path -Leaf $Dest))
    return
  }
  New-Item -ItemType Directory -Force -Path $destDir | Out-Null
  Copy-Item -LiteralPath $Src -Destination $Dest -Force
  Write-UabsOk ("{0} starter {1} installed: {2}" -f $Label, (Split-Path -Leaf $Dest), $Dest)
}

# Every Hermes home used to be read one process at a time, ~11 s each under load
# (measured 132 s for the default home and nine profiles, 2026-12-15). The
# reads are independent, so they now run side by side in ONE pass before any
# write. Each home's probe answers the two cap reads and the provider
# inventory through Hermes' own get_config_value - the function
# `hermes config get --json` runs - with its stdout, stderr and exit code kept.
# A probe answer is used only while that home's config.yaml is byte-for-byte
# the file it read (size + write time); otherwise, and when the batch cannot
# run at all, the one-at-a-time reads below run exactly as before. Writes
# (`hermes config set`) stay sequential, per home.
$script:UabsHermesProbeCode = @'
import contextlib, io, json, os
from hermes_cli import config as hc

def cli_get(key):
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            hc.get_config_value(key, as_json=True)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    return {"code": code, "out": out.getvalue(), "err": err.getvalue()}

result = {}
result["gets"] = {k: cli_get(k) for k in json.loads(os.environ.get("UABS_HERMES_GETS") or "[]")}
if os.environ.get("UABS_HERMES_SITE") == "1":
    try:
        from pathlib import Path
        import ruamel.yaml
        p = Path(ruamel.yaml.__file__).resolve()
        result["site"] = str(next(x for x in p.parents if x.name.lower() == "site-packages"))
    except Exception:
        result["site"] = ""
print("UABS-PROBE " + json.dumps(result, ensure_ascii=True))
'@
# The two limits Hermes ships switched off (null and 0): compact by 320k tokens,
# prune old large tool results from 80k on. Every other setting of an existing
# home is Hermes' own default or the user's choice, and stays.
$script:UabsHermesCaps = [ordered]@{ 'compression.threshold_tokens' = '320000'; 'compression.proactive_prune_tokens' = '80000' }
$script:UabsHermesPrefetch = @{}
$script:UabsHermesInventory = $null

function Get-UabsHermesConfigStamp {
  param([string]$Path)
  try {
    $info = New-Object System.IO.FileInfo $Path
    if ($info.Exists) { return ([string]$info.Length + '|' + $info.LastWriteTimeUtc.Ticks) }
  } catch { }
  return 'missing'
}

function Start-UabsHermesStarterPrefetch {
  <# One concurrent read pass over every Hermes home this run merges into. #>
  param([string[]]$Dests)
  $script:UabsHermesPrefetch = @{}
  $script:UabsHermesInventory = $null
  $exe = Get-UabsHermesExecutable
  if (-not $exe -or -not (Test-Path -LiteralPath $exe -PathType Leaf)) { return }
  $jobs = @()
  $stamps = @{}
  # The default home's config.yaml as the inventory read saw it.
  $script:UabsHermesInventoryStamp = Get-UabsHermesConfigStamp (@($Dests)[0])
  # The provider inventory and the site-packages lookup ran with this process'
  # own HERMES_HOME (no override), exactly as the one-at-a-time reads did.
  $jobs += @{ Key = '::inventory'; Code = $script:UabsHermesProbeCode; Env = @{ UABS_HERMES_GETS = '["providers","custom_providers"]'; UABS_HERMES_SITE = '1' } }
  foreach ($dest in @($Dests | Where-Object { $_ })) {
    if (-not (Test-Path -LiteralPath $dest -PathType Leaf)) { continue }
    $stamps[$dest] = Get-UabsHermesConfigStamp $dest
    $jobs += @{
      Key = $dest; Code = $script:UabsHermesProbeCode
      Env = @{
        HERMES_HOME = (Split-Path -Parent $dest)
        UABS_HERMES_GETS = (ConvertTo-Json -InputObject @($script:UabsHermesCaps.Keys) -Compress)
        UABS_HERMES_SITE = '0'
      }
    }
  }
  $results = @()
  # One wave for the usual root + nine profiles: two waves of 8 cost a second
  # ~4.5 s Hermes start. Bounded by this machine's logical processors and 12.
  $throttle = [math]::Min(12, [math]::Max(2, [Environment]::ProcessorCount))
  try { $results = @(Invoke-UabsHermesPythonBatch -Jobs $jobs -HermesExe $exe -Throttle $throttle -Label 'hermes starter reads') } catch { return }
  foreach ($r in $results) {
    if (-not $r -or $r.ExitCode -ne 0) { continue }
    $line = @(([string]$r.Stdout) -split "`r?`n" | Where-Object { $_.StartsWith('UABS-PROBE ') }) | Select-Object -Last 1
    if (-not $line) { continue }
    $data = $null
    try { $data = $line.Substring(11) | ConvertFrom-Json } catch { continue }
    if ($r.Key -eq '::inventory') { $script:UabsHermesInventory = $data; continue }
    if (-not $data.gets) { continue }
    $script:UabsHermesPrefetch[[string]$r.Key] = @{ Stamp = $stamps[[string]$r.Key]; Data = $data }
  }
}

function Get-UabsHermesPrefetchFor {
  <# The prefetched read of $Dest, only while its config.yaml is unchanged since. #>
  param([string]$Dest)
  if (-not $script:UabsHermesPrefetch.ContainsKey($Dest)) { return $null }
  $hit = $script:UabsHermesPrefetch[$Dest]
  $script:UabsHermesPrefetch.Remove($Dest)
  if ($hit.Stamp -cne (Get-UabsHermesConfigStamp $Dest)) { return $null }
  return $hit.Data
}

function Merge-UabsHermesCaps {
  param([string]$Dest, [string]$ProfileName = '')
  if (-not (Test-Path -LiteralPath $Dest -PathType Leaf)) { return }
  $exe = Get-UabsHermesExecutable
  if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    Write-UabsWarn 'Hermes config exists but the official CLI is unavailable; its compression limits were not set'
    return
  }
  # Hermes' Python and its CLI both resolve the default home unless HERMES_HOME points at this
  # profile's home. CLI calls also pass -p <name> explicitly.
  $profArgs = @()
  if ($ProfileName) { $profArgs = @('-p', $ProfileName) }
  $prevHermesHome = $env:HERMES_HOME
  $env:HERMES_HOME = Split-Path -Parent $Dest
  try {

  # Only an upstream-disabled value is reclaimed; any other value is a user
  # choice and stays. The concurrent read pass above usually answered already;
  # its answer is used while config.yaml is unchanged.
  $missing = @()
  $prefetched = Get-UabsHermesPrefetchFor -Dest $Dest
  $capReads = if ($prefetched) { $prefetched.gets } else { $null }
  foreach ($key in @($script:UabsHermesCaps.Keys)) {
    $capRead = $null
    if ($capReads -and $capReads.PSObject.Properties[$key]) { $capRead = $capReads.$key }
    if ($capRead) {
      # The same stdout + stderr and exit code `config get $key --json` gives.
      $raw = [string]$capRead.out + [string]$capRead.err; $code = [int]$capRead.code
    } else {
      $prevEap = $ErrorActionPreference
      $ErrorActionPreference = 'Continue'
      try { $raw = (& $exe @profArgs config get $key --json 2>&1 | Out-String) ; $code = $LASTEXITCODE }
      finally { $ErrorActionPreference = $prevEap }
    }
    if ($code -ne 0) { continue }
    # A CLI warning on stderr rides along with the value; parse the last
    # JSON-looking line rather than the whole capture.
    $line = @($raw -split "`r?`n" | Where-Object { $_.Trim() -match '^(null|true|false|[-0-9]|\{)' }) | Select-Object -Last 1
    if (-not $line) { continue }
    $value = $null
    try { $value = ($line.Trim() | ConvertFrom-Json) } catch { continue }
    if ($null -eq $value -or ($value -is [string] -and $value.Trim() -eq '') -or [string]$value -eq '0') {
      $missing += $key
      Write-UabsInfo ("{0} carries the upstream disabled default; the starter value applies" -f $key)
    }
  }
  if (-not $missing.Count) { Write-UabsOk 'Hermes compression limits already set'; return }

  Backup-UabsFile -Path $Dest
  foreach ($key in $missing) {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $exe @profArgs config set $key $script:UabsHermesCaps[$key] 2>&1 | ForEach-Object { Write-Host ('     ' + $_) }; $code = $LASTEXITCODE }
    finally { $ErrorActionPreference = $prevEap }
    if ($code -ne 0) { throw "Hermes rejected ${key}." }
  }
  Write-UabsOk ("Hermes: {0} compression limit(s) set; every other value kept" -f $missing.Count)
  } finally {
    if ($null -eq $prevHermesHome) { Remove-Item Env:HERMES_HOME -ErrorAction SilentlyContinue } else { $env:HERMES_HOME = $prevHermesHome }
  }
}

function Remove-UabsHermesLegacyOpenRouterExtra {
  param([string]$Dest)
  if (-not (Test-Path -LiteralPath $Dest -PathType Leaf)) { return }
  $exe = Get-UabsHermesExecutable
  $python = $exe
  if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-UabsWarn 'Hermes CLI unavailable; legacy openrouter-extra migration skipped'
    return
  }
  $legacyFound = $false
  if (Test-Path -LiteralPath $exe -PathType Leaf) {
    foreach ($key in @('providers', 'custom_providers')) {
      $preRead = $null
      if ($script:UabsHermesInventory -and $script:UabsHermesInventory.gets -and $script:UabsHermesInventory.gets.PSObject.Properties[$key]) { $preRead = $script:UabsHermesInventory.gets.$key }
      if ($preRead -and (Get-UabsHermesConfigStamp $Dest) -ceq $script:UabsHermesInventoryStamp) {
        # Answered by the concurrent read pass: get_config_value's own stdout,
        # stderr and exit code, with config.yaml unchanged since.
        $output = @(([string]$preRead.out + [string]$preRead.err) -split "`r?`n" | Where-Object { $_ -ne '' })
        $code = [int]$preRead.code
        $raw = [string]$preRead.out
      } else {
      $prevEap = $ErrorActionPreference
      $ErrorActionPreference = 'Continue'
      try {
        $output = @(& $exe config get $key --json 2>&1)
        $code = $LASTEXITCODE
        # Keep native stderr notices out of machine-readable stdout.
        $raw = ($output | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | Out-String)
      }
      finally { $ErrorActionPreference = $prevEap }
      }
      if ($code -ne 0) {
        if (($output | Out-String) -notmatch 'Config key not set') {
          Write-UabsWarn ("Hermes {0} inventory could not be read; preserved as-is" -f $key)
          return
        }
        continue
      }
      try { [void]($raw | ConvertFrom-Json) } catch {
        Write-UabsWarn ("Hermes {0} inventory was not valid JSON; preserved as-is" -f $key)
        return
      }
      if ($raw -match '"name"\s*:\s*"openrouter-extra"' -or
          $raw -match '"openrouter-extra"\s*:') { $legacyFound = $true }
    }
  } else {
    Write-UabsWarn 'Hermes CLI unavailable; config inventory preserved while resumable sessions are repaired'
  }
  if ($legacyFound) {
    Backup-UabsFile -Path $Dest
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('uabs-hermes-provider-' + [guid]::NewGuid().ToString('N') + '.py')
    $script = @'
import copy
import os
import sys
from pathlib import Path
from ruamel.yaml import YAML

path = Path(sys.argv[1])
yaml = YAML()
yaml.preserve_quotes = True
with path.open("r", encoding="utf-8") as stream:
    cfg = yaml.load(stream) or {}
for section in ("providers", "custom_providers"):
    providers = cfg.get(section)
    if isinstance(providers, list):
        providers = [p for p in providers if not (isinstance(p, dict) and p.get("name") == "openrouter-extra")]
        if providers:
            cfg[section] = providers
        else:
            cfg.pop(section, None)
    elif isinstance(providers, dict):
        providers.pop("openrouter-extra", None)
        if not providers:
            cfg.pop(section, None)
expected = copy.deepcopy(cfg)
tmp = path.with_name(path.name + ".uabs-provider.tmp")
with tmp.open("w", encoding="utf-8", newline="") as stream:
    yaml.dump(cfg, stream)
with tmp.open("r", encoding="utf-8") as stream:
    saved = yaml.load(stream) or {}
if saved != expected:
    tmp.unlink(missing_ok=True)
    raise SystemExit(3)
for section in ("providers", "custom_providers"):
    check = saved.get(section) or []
    if isinstance(check, list) and any(isinstance(p, dict) and p.get("name") == "openrouter-extra" for p in check):
        raise SystemExit(2)
    if isinstance(check, dict) and "openrouter-extra" in check:
        raise SystemExit(2)
os.replace(tmp, path)
'@
    try {
      $enc = New-Object System.Text.UTF8Encoding($false)
      [IO.File]::WriteAllText($tmp, $script, $enc)
      Invoke-UabsHermesPython -HermesExe $exe -PythonArgs @($tmp,$Dest)
      if ($LASTEXITCODE -ne 0) { throw 'Hermes rejected the legacy provider migration' }
      Write-UabsOk 'Hermes: removed legacy openrouter-extra; native OpenRouter model discovery remains enabled'
    } finally {
      Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
      Remove-Item -LiteralPath ($Dest + '.uabs-provider.tmp') -Force -ErrorAction SilentlyContinue
    }
  }
}

function Get-UabsHermesShimSite {
  <# The writable site-packages Hermes loads at start, or '' when it has none.
     Asked once per run: both hooks below go to the same folder. #>
  if ($null -ne $script:UabsHermesShimSite) { return $script:UabsHermesShimSite }
  $script:UabsHermesShimSite = ''
  $exe = Get-UabsHermesExecutable
  $python = $exe
  # Hermes does not ship PyYAML. ruamel.yaml lives in the dependency
  # environment whose site-packages actually loads on launch.
  $sitePackages = ''
  # The concurrent read pass asked the same question of the same launcher.
  if ($script:UabsHermesInventory -and $script:UabsHermesInventory.site) { $sitePackages = [string]$script:UabsHermesInventory.site }
  if ($exe -and -not $sitePackages) {
    $sitePackages = (Invoke-UabsHermesPython -HermesExe $exe -PythonArgs @('-c','from pathlib import Path; import ruamel.yaml; p=Path(ruamel.yaml.__file__).resolve(); print(next(x for x in p.parents if x.name.lower()=="site-packages"))') | Out-String).Trim()
  }
  $pythonExists = $python -and ((Test-Path -LiteralPath $python -PathType Leaf) -or ($python -match '(?i)[\\/]WindowsApps[\\/]'))
  if (-not $sitePackages -or -not $pythonExists -or -not (Test-Path -LiteralPath $sitePackages -PathType Container)) { return '' }

  # Always use the lazy meta-path hook. On the read-only MSIX payload the shim
  # goes into the writable interpreter site-packages; on a writable PM venv it
  # goes into its own site-packages. The hook imports only stdlib during
  # site.addsitedir, so uv's editable .pth cannot poison sys.modules from a
  # stale build-time workspace snapshot before hermes_cli is on sys.path.
  $canWrite = {
    param([string]$Dir)
    try {
      $probeFile = Join-Path $Dir ('uabs-catalog-probe-' + [guid]::NewGuid().ToString('N') + '.tmp')
      [IO.File]::WriteAllBytes($probeFile, [byte[]]@(48))
      Remove-Item -LiteralPath $probeFile -Force -ErrorAction SilentlyContinue
      return $true
    } catch { return $false }
  }
  $targetSite = $sitePackages
  $writable = & $canWrite $targetSite
  if (-not $writable) {
    try {
      $runtime = Get-UabsHermesRuntime -HermesExe $exe -Module 'runpy'
      $runtimePy = [string]$runtime[0]
      if ($runtimePy -and (Test-Path -LiteralPath $runtimePy -PathType Leaf)) {
        $pySite = @(Get-UabsNativeStdout -Exe $runtimePy -CmdArgs @('-I','-c',"import sysconfig; print(sysconfig.get_paths()['purelib'])")) | Select-Object -Last 1
        if ($pySite) { $pySite = ([string]$pySite).Trim() }
        if ($pySite -and (Test-Path -LiteralPath $pySite -PathType Container) -and (& $canWrite $pySite)) {
          $targetSite = $pySite
        }
      }
    } catch { }
  }
  if (& $canWrite $targetSite) { $script:UabsHermesShimSite = $targetSite }
  return $script:UabsHermesShimSite
}

function Set-UabsHermesShimFiles {
  <# Write the hook files (compare before write), then run -Verify, which throws
     when Hermes does not load them. A failure puts every file back as it was. #>
  param([object[]]$Files, [scriptblock]$Verify)
  $saved = @{}
  foreach ($file in $Files) {
    $saved[$file.Path] = if (Test-Path -LiteralPath $file.Path -PathType Leaf) { [IO.File]::ReadAllBytes($file.Path) } else { $null }
  }
  try {
    # An installed shim with the same bytes is left alone (the verification
    # still runs every install).
    foreach ($file in $Files) {
      $old = $saved[$file.Path]
      if ($null -eq $old -or [Convert]::ToBase64String($old) -cne [Convert]::ToBase64String($file.Bytes)) {
        $tmp = $file.Path + '.tmp'
        [IO.File]::WriteAllBytes($tmp, $file.Bytes)
        Move-Item -LiteralPath $tmp -Destination $file.Path -Force
      }
    }
    & $Verify
  } catch {
    foreach ($file in $Files) {
      $old = $saved[$file.Path]
      if ($null -ne $old) { [IO.File]::WriteAllBytes($file.Path, $old) }
      else { Remove-Item -LiteralPath $file.Path -Force -ErrorAction SilentlyContinue }
    }
    throw
  } finally {
    foreach ($file in $Files) { Remove-Item -LiteralPath ($file.Path + '.tmp') -Force -ErrorAction SilentlyContinue }
  }
}

function Install-UabsHermesOpenRouterCatalogShim {
  param([string]$Dest)
  if (-not (Test-Path -LiteralPath $Dest -PathType Leaf)) { return }
  $src = Join-Path $PackRoot 'TOOLS\uabs_hermes_openrouter_catalog.py'
  $hookSrc = Join-Path $PackRoot 'TOOLS\uabs_hermes_openrouter_hook.py'
  $targetSite = Get-UabsHermesShimSite
  if (-not $targetSite -or -not (Test-Path -LiteralPath $src -PathType Leaf) -or -not (Test-Path -LiteralPath $hookSrc -PathType Leaf)) {
    Write-UabsWarn 'Hermes full OpenRouter discovery shim skipped: no Hermes environment with a writable site-packages, or a bundle source is missing'
    return
  }
  $moduleDest = Join-Path $targetSite 'uabs_hermes_openrouter_catalog.py'
  $hookDest = Join-Path $targetSite 'uabs_hermes_openrouter_hook.py'
  $pthDest = Join-Path $targetSite 'uabs_hermes_openrouter_catalog.pth'
  $enc = New-Object System.Text.UTF8Encoding($false)
  $newModule = [IO.File]::ReadAllBytes($src)
  $newHook = [IO.File]::ReadAllBytes($hookSrc)
  $newPth = $enc.GetBytes('import uabs_hermes_openrouter_hook' + [Environment]::NewLine)
  $files = @(@{ Path = $moduleDest; Bytes = $newModule }, @{ Path = $hookDest; Bytes = $newHook }, @{ Path = $pthDest; Bytes = $newPth })
  Set-UabsHermesShimFiles -Files $files -Verify {
    $probe = (Invoke-UabsHermesPython -PythonArgs @('-c',"import hermes_cli.models as m; ok=bool(getattr(m.fetch_openrouter_models, '_uabs_live_catalog', False)); rows=m.fetch_openrouter_models(cache_only=True); assert isinstance(rows, list); m.clear_provider_models_cache('openrouter'); print(ok)") 2>&1 | Out-String).Trim()
    if ($script:UabsHermesPythonError) { $probe = (($probe, $script:UabsHermesPythonError) -join "`n").Trim() }
    if ($LASTEXITCODE -ne 0 -or $probe -notmatch '(?m)^True$') {
      throw ('Hermes full OpenRouter discovery shim verification failed: ' + $probe)
    }
    Write-UabsOk 'Hermes: live tool-capable OpenRouter catalog enabled; curated allowlist and picker cap bypassed'
  }
}

function Install-UabsHermesMcpShim {
  <#
  The bundle's MCP servers start on first use instead of once per profile when
  Hermes opens. hermes_mcp_lazy.py --prove plays a server's whole life with
  Hermes' own code first; without that proof the files go again and Hermes keeps
  starting its servers itself. Never fails the install.
  #>
  param([string]$Dest)
  if (-not (Test-Path -LiteralPath $Dest -PathType Leaf)) { return }
  $src = Join-Path $PackRoot 'TOOLS\uabs_hermes_mcp_shim.py'
  $tool = Join-Path $PackRoot 'TOOLS\hermes_mcp_lazy.py'
  $targetSite = Get-UabsHermesShimSite
  if (-not $targetSite -or -not (Test-Path -LiteralPath $src -PathType Leaf) -or -not (Test-Path -LiteralPath $tool -PathType Leaf)) {
    Write-UabsWarn 'Hermes MCP start on demand skipped: no Hermes environment with a writable site-packages, or a bundle source is missing'
    return
  }
  # headroom and the toolbox start from a path without a version: a new version drops their cached tool lists.
  $versions = @()
  try {
    $catalog = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json
    foreach ($pair in @(@('uabs-toolbox', 'toolbox'), @('headroom', 'headroom'))) {
      $row = @($catalog.components | Where-Object { $_.id -eq $pair[0] }) | Select-Object -First 1
      if ($row -and $row.version) { $versions += ($pair[1] + '=' + [string]$row.version) }
    }
  } catch { }
  $enc = New-Object System.Text.UTF8Encoding($false)
  $files = @(
    @{ Path = (Join-Path $targetSite 'uabs_hermes_mcp_shim.py'); Bytes = [IO.File]::ReadAllBytes($src) },
    @{ Path = (Join-Path $targetSite 'uabs_hermes_mcp_shim.pth'); Bytes = $enc.GetBytes('import uabs_hermes_mcp_shim' + [Environment]::NewLine) }
  )
  try {
    Set-UabsHermesShimFiles -Files $files -Verify {
      $lines = @(Invoke-UabsHermesPython -PythonArgs @($tool, '--prove', '--versions', ($versions -join ',')))
      $said = @($lines | Where-Object { ([string]$_).StartsWith('UABS_HERMES_MCP_PROOF=') }) | Select-Object -Last 1
      if (-not $said) { throw ('the check gave no result. ' + $script:UabsHermesPythonError) }
      $proof = ([string]$said).Substring('UABS_HERMES_MCP_PROOF='.Length) | ConvertFrom-Json
      if (-not $proof.ok) { throw [string]$proof.why }
      Write-UabsOk 'Hermes: context7, headroom and the toolbox start on first use, not in every profile at launch (UABS_HERMES_MCP_SHIM=0 switches this off)'
    }
  } catch {
    foreach ($file in $files) { Remove-Item -LiteralPath $file.Path -Force -ErrorAction SilentlyContinue }
    Write-UabsWarn ('Hermes MCP start on demand is off, Hermes starts its servers itself: ' + $_.Exception.Message)
  }
}

function Ensure-UabsGrokMcpSearchDisabled {
  param([string]$Dest)
  if (-not (Test-Path -LiteralPath $Dest -PathType Leaf)) { return }
  $raw = [IO.File]::ReadAllText($Dest)
  if ($raw -match '(?m)^disabled_mcp_servers\s*=.*mcp-search') {
    Write-UabsOk 'Grok mcp-search already disabled'
    return
  }
  Backup-UabsFile -Path $Dest
  if ($raw -match '(?m)^disabled_mcp_servers\s*=') {
    $raw = [regex]::Replace($raw, '(?m)^(disabled_mcp_servers\s*=\s*\[)([^\]]*)\]', {
      param($m)
      $inner = $m.Groups[2].Value.Trim()
      if ($inner -match 'mcp-search') { return $m.Value }
      if (-not $inner) { return 'disabled_mcp_servers = ["mcp-search"]' }
      return ('disabled_mcp_servers = [' + $inner.TrimEnd(',') + ', "mcp-search"]')
    })
  } else {
    $raw = 'disabled_mcp_servers = ["mcp-search"]' + [Environment]::NewLine + $raw
  }
  $utf8 = New-Object System.Text.UTF8Encoding $false
  [IO.File]::WriteAllText($Dest, $raw, $utf8)
  Write-UabsOk 'Grok disabled mcp-search (plugin server occupies a running MCP slot)'
}

function Invoke-UabsCodexConfigDefaults {
  <#
  codex_config_defaults.py on this Codex home: removes personality = "efficient"
  (current Codex refuses to start on it) and fills the validated defaults.
  -WhatIf reports without --fix. One summary line; a non-zero exit warns and
  never fails the install (the doctor names the repair command).
  #>
  param([string]$CodexHome)
  $tool = Join-Path $PackRoot 'TOOLS\codex_config_defaults.py'
  if (-not (Test-Path -LiteralPath $tool -PathType Leaf)) { return }
  if (-not (Test-Path -LiteralPath (Join-Path $CodexHome 'config.toml') -PathType Leaf)) { return }
  $py = Get-UabsPythonExecutable
  if (-not $py) { Write-UabsWarn 'Codex defaults not checked: no shared Python. Run: python TOOLS\codex_config_defaults.py --fix'; return }
  $toolArgs = @($tool, '--json', '--home', $CodexHome)
  if (-not $WhatIfPreference) { $toolArgs = @($tool, '--fix') + @($toolArgs | Select-Object -Skip 1) }
  $raw = @(Get-UabsNativeStdout -Exe $py -CmdArgs $toolArgs)
  $code = $LASTEXITCODE
  $result = $null
  try { $result = ($raw -join "`n") | ConvertFrom-Json } catch { }
  if ($code -ne 0 -or -not $result) {
    $why = if ($result -and $result.error) { [string]$result.error } else { 'exit ' + $code }
    Write-UabsWarn ('Codex defaults not applied (' + $why + '). Run: python TOOLS\codex_config_defaults.py --fix')
    return
  }
  $repair = @($result.repair).Count + @($result.retired | Where-Object { $_ }).Count; $fill = @($result.fill).Count
  if ($result.note) { Write-UabsOk ('Codex defaults: ' + [string]$result.note); return }
  $verb = if ($result.changed) { 'applied' } elseif ($repair -or $fill) { 'would apply' } else { 'already current' }
  Write-UabsOk ('Codex defaults: {0} (repair {1}, fill {2}; validated with {3} Codex binaries)' -f $verb, $repair, $fill, [int]$result.validated_with)
}

Write-UabsStep 'Provider starter settings (portable; no live-machine dump)'

foreach ($prov in $Providers) {
  # NEVER assign the PowerShell HOME automatic variable. It is constant;
  # writing to it aborts the whole starter-settings pass
  # ("Cannot overwrite variable HOME because it is read-only or constant").
  $provHome = Get-UabsProviderHome -Provider $prov -Catalog $catalog
  $srcRoot = Join-Path $tailored "$prov\COPY-TO-PROVIDER-HOME"
  switch ($prov) {
    'Claude' {
      $src = Join-Path $srcRoot 'settings.json'
      if (Test-Path -LiteralPath $src) {
        Merge-UabsClaudeSettings -Src $src -Dest (Join-Path $provHome 'settings.json')
      }
    }
    'Codex' {
      $src = Join-Path $srcRoot 'config.toml'
      if (Test-Path -LiteralPath $src) {
        Copy-UabsStarterIfMissing -Src $src -Dest (Join-Path $provHome 'config.toml') -Label Codex
      }
      Invoke-UabsCodexConfigDefaults -CodexHome $provHome
    }
    'Grok' {
      $src = Join-Path $srcRoot 'config.toml'
      $dest = Join-Path $provHome 'config.toml'
      if (Test-Path -LiteralPath $src) {
        Copy-UabsStarterIfMissing -Src $src -Dest $dest -Label Grok
        Ensure-UabsGrokMcpSearchDisabled -Dest $dest
      }
    }
    'Kimi' {
      $src = Join-Path $srcRoot 'config.toml'
      if (Test-Path -LiteralPath $src) {
        Copy-UabsStarterIfMissing -Src $src -Dest (Join-Path $provHome 'config.toml') -Label Kimi
      }
    }
    'Hermes' {
      if ($SkipHermes) { Write-UabsOk 'Hermes starter config skipped'; continue }
      $src = Join-Path $srcRoot 'config.yaml'
      if (Test-Path -LiteralPath $src) {
        $dest = Join-Path $provHome 'config.yaml'
        Copy-UabsStarterIfMissing -Src $src -Dest $dest -Label Hermes
        $soulFile = Join-Path $provHome 'SOUL.md'
        $hermesProfiles = @(Get-UabsHermesManagedProfiles -HermesHome $provHome -SoulFile $soulFile -RequireSkills)
        # Read every home once, side by side, before the first write.
        Start-UabsHermesStarterPrefetch -Dests (@($dest) + @($hermesProfiles | ForEach-Object { Join-Path $_.FullName 'config.yaml' }))
        Remove-UabsHermesLegacyOpenRouterExtra -Dest $dest
        Install-UabsHermesOpenRouterCatalogShim -Dest $dest
        Install-UabsHermesMcpShim -Dest $dest
        Merge-UabsHermesCaps -Dest $dest
        foreach ($pf in $hermesProfiles) {
          $pdest = Join-Path $pf.FullName 'config.yaml'
          if (Test-Path -LiteralPath $pdest -PathType Leaf) {
            Merge-UabsHermesCaps -Dest $pdest -ProfileName $pf.Name
          }
        }
      }
    }
  }
}
