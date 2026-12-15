[CmdletBinding()]
param([string]$PackRoot)
# Installer fast path: the helpers that run independent processes side by side
# must return what the one-at-a-time calls returned - same order, same exit
# codes, same lines - and a side-by-side skill sync must leave the same folders
# and ledgers as the inline sync. Fixtures only: LOCALAPPDATA points at a temp
# folder, so no real provider home, ledger or Hermes profile is touched.
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$script:fail = 0
function Assert($ok, $m) { if (-not $ok) { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ } else { Write-Host "  ok   $m" } }

$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-fast-path-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $fixture | Out-Null
$savedLocal = $env:LOCALAPPDATA
try {
  $env:LOCALAPPDATA = Join-Path $fixture 'AppData\Local'
  New-Item -ItemType Directory -Force -Path $env:LOCALAPPDATA | Out-Null
  . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
  $python = Get-UabsPythonExecutable
  if (-not $python) { throw 'no Python for the fixture' }

  # --- argument quoting matches the C runtime's parser -------------------------
  $probe = Join-Path $fixture 'argv.py'
  [IO.File]::WriteAllText($probe, "import json, sys`nprint(json.dumps(sys.argv[1:]))`n")
  $tricky = @('plain', 'two words', 'quote "inside"', 'trailing\', 'C:\path with space\', '', 'a\"b')
  $r = @(Invoke-UabsProcessBatch -Jobs @(@{ Key = 'argv'; Exe = $python; Args = (@($probe) + $tricky) }) -Label 'fixture')
  # Windows PowerShell 5.1 emits a JSON array as ONE object; do not wrap it in @().
  $back = ([string]$r[0].Stdout).Trim() | ConvertFrom-Json
  Assert ($r[0].ExitCode -eq 0 -and ($back -join '|') -ceq ($tricky -join '|') -and $back.Count -eq $tricky.Count) 'process arguments survive quoting byte for byte'

  # --- batch: job order, exit codes, environment, stderr -----------------------
  $worker = Join-Path $fixture 'worker.py'
  [IO.File]::WriteAllText($worker, "import os, sys, time`ntime.sleep(float(sys.argv[2]))`nprint('out', sys.argv[1], os.environ.get('UABS_FIXTURE_VALUE', '-'))`nprint('err', sys.argv[1], file=sys.stderr)`nsys.exit(int(sys.argv[3]))`n")
  $env:UABS_FIXTURE_DROP = 'inherited'
  $jobs = @(
    @{ Key = 'slow'; Exe = $python; Args = @($worker, 'slow', '0.8', '0'); Env = @{ UABS_FIXTURE_VALUE = 'given' } },
    @{ Key = 'fails'; Exe = $python; Args = @($worker, 'fails', '0.1', '3') },
    @{ Key = 'fast'; Exe = $python; Args = @($worker, 'fast', '0', '0') }
  )
  $clock = [Diagnostics.Stopwatch]::StartNew()
  $res = @(Invoke-UabsProcessBatch -Jobs $jobs -Throttle 3 -Label 'fixture')
  $elapsed = $clock.Elapsed.TotalSeconds
  Assert (($res | ForEach-Object Key) -join ',' -eq 'slow,fails,fast') 'results come back in job order, not finish order'
  Assert ($res[0].ExitCode -eq 0 -and $res[1].ExitCode -eq 3 -and $res[2].ExitCode -eq 0) 'each exit code is its own'
  Assert (([string]$res[0].Stdout).Trim() -eq 'out slow given' -and ([string]$res[2].Stdout).Trim() -eq 'out fast -') 'job environment applies to its own process only'
  Assert (([string]$res[1].Stderr).Trim() -eq 'err fails') 'stderr is kept apart from stdout'
  $missing = @(Invoke-UabsProcessBatch -Jobs @(@{ Key = 'nope'; Exe = (Join-Path $fixture 'no-such.exe'); Args = @() }) -Label 'fixture')
  Assert ($null -eq $missing[0].ExitCode -and $missing[0].Error) 'a process that cannot start reports an error, not an exit code'
  $timed = @(Invoke-UabsProcessBatch -Jobs @(@{ Key = 'hang'; Exe = $python; Args = @($worker, 'hang', '30', '0') }) -TimeoutSeconds 1 -Label 'fixture')
  Assert ($null -eq $timed[0].ExitCode -and [string]$timed[0].Error -match 'timed out') 'a hung process is stopped and reported'

  # --- background process: same answer as a foreground run --------------------
  $h = Start-UabsBackgroundProcess -Exe $python -ArgList @($worker, 'bg', '0.2', '5') -Env @{ UABS_FIXTURE_VALUE = 'bg' }
  $got = Receive-UabsBackgroundProcess -Handle $h -TimeoutSeconds 30
  Assert ($got.ExitCode -eq 5 -and (@($got.StdoutLines) -join '|') -eq 'out bg bg' -and (@($got.StderrLines) -join '|') -eq 'err bg') 'background run returns its exit code and lines'
  $h2 = Start-UabsBackgroundProcess -Exe $python -ArgList @($worker, 'bg', '30', '0')
  Assert ($null -eq (Receive-UabsBackgroundProcess -Handle $h2 -TimeoutSeconds 1)) 'a background run past its limit gives no answer (caller runs inline)'
  Assert ($null -eq (Start-UabsBackgroundProcess -Exe (Join-Path $fixture 'no-such.exe') -ArgList @())) 'a background run that cannot start gives no handle'

  # --- side-by-side skill sync equals the inline sync --------------------------
  $src = Join-Path $fixture 'skills-src'
  foreach ($n in @('alpha', 'beta', 'gamma', 'pack-only')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $src $n) | Out-Null
    [IO.File]::WriteAllText((Join-Path $src "$n\SKILL.md"), "---`nname: $n`ndescription: fixture $n`n---`nbody $n`n")
  }
  $inlineRoot = Join-Path $fixture 'inline'
  $batchRoot = Join-Path $fixture 'batch'
  $profiles = @('one', 'two', 'three')
  foreach ($root in @($inlineRoot, $batchRoot)) {
    foreach ($p in $profiles) {
      New-Item -ItemType Directory -Force -Path (Join-Path $root "$p\skills\user-own") | Out-Null
      [IO.File]::WriteAllText((Join-Path $root "$p\skills\user-own\SKILL.md"), "user skill $p")
    }
  }
  # A stale copy in one profile is refreshed by both paths.
  foreach ($root in @($inlineRoot, $batchRoot)) {
    New-Item -ItemType Directory -Force -Path (Join-Path $root 'two\skills\beta') | Out-Null
    [IO.File]::WriteAllText((Join-Path $root 'two\skills\beta\SKILL.md'), 'old beta')
  }
  function Get-Snapshot([string]$Root) {
    return (@(Get-ChildItem -LiteralPath $Root -Recurse -File | Where-Object { $_.FullName -notmatch '\\\.uabs-skill-work\\' } | Sort-Object FullName | ForEach-Object {
          $_.FullName.Substring($Root.Length) + '=' + (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash }) -join "`n")
  }
  function Get-LedgerText([string]$Prefix) {
    return (@($profiles | ForEach-Object { [IO.File]::ReadAllText((Join-Path (Get-UabsStateRoot) ('managed-skills\' + $Prefix + '.' + $_ + '.json'))) }) -join "`n")
  }
  $inlineOut = @(foreach ($p in $profiles) {
      Sync-UabsProviderSkills -From $src -To (Join-Path $inlineRoot "$p\skills") -Provider ('inline.' + $p) -ExcludeNames @('pack-only') -ExternalNames @() 6>&1 | ForEach-Object { [string]$_ }
    })
  $jobs = @(foreach ($p in $profiles) { @{ Key = $p; From = $src; To = (Join-Path $batchRoot "$p\skills"); Provider = ('batch.' + $p); ExcludeNames = @('pack-only'); ExternalNames = @(); SourceCache = $null } })
  $pre = Start-UabsProviderSkillSyncBatch -Jobs $jobs -Label 'fixture skill sync'
  Assert ($pre.Count -eq 3 -and @($pre.Values | Where-Object { $_.ExitCode -ne 0 }).Count -eq 0) 'every profile sync ran side by side and succeeded'
  $batchOut = @(foreach ($p in $profiles) {
      Sync-UabsProviderSkills -From $src -To (Join-Path $batchRoot "$p\skills") -Provider ('batch.' + $p) -ExcludeNames @('pack-only') -ExternalNames @() -Prefetched $pre[$p] 6>&1 | ForEach-Object { [string]$_ }
    })
  Assert ((Get-Snapshot $inlineRoot) -ceq (Get-Snapshot $batchRoot)) 'side-by-side sync leaves exactly the folders the inline sync leaves'
  Assert (((Get-LedgerText 'inline') -replace 'inline\.', 'X.') -ceq ((Get-LedgerText 'batch') -replace 'batch\.', 'X.')) 'side-by-side sync writes the same ledgers'
  Assert (($inlineOut -join '|') -ceq (($batchOut -join '|') -replace 'batch\.', 'inline.')) 'side-by-side sync reports the same lines'
  Assert ((Test-Path -LiteralPath (Join-Path $batchRoot 'one\skills\user-own\SKILL.md')) -and -not (Test-Path -LiteralPath (Join-Path $batchRoot 'one\skills\pack-only'))) 'user skills stay, excluded skills stay out'
  $threw = $false
  try { Sync-UabsProviderSkills -From $src -To (Join-Path $batchRoot 'one\skills') -Provider 'batch.one' -Prefetched @{ Lines = @('ERR:fixture failure'); ExitCode = 1 } } catch { $threw = ($_.Exception.Message -eq 'fixture failure') }
  Assert $threw 'a failed side-by-side sync throws its own error, as inline'
} finally {
  $env:LOCALAPPDATA = $savedLocal
  Remove-Item Env:\UABS_FIXTURE_DROP -ErrorAction SilentlyContinue
  if ($fixture.StartsWith([IO.Path]::GetTempPath(), [StringComparison]::OrdinalIgnoreCase)) { Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue }
}
if ($script:fail) { Write-Host "INSTALLER FAST PATH: FAIL ($script:fail)" -ForegroundColor Red; exit 1 }
Write-Host 'INSTALLER FAST PATH: PASS'
