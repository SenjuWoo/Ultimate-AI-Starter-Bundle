[CmdletBinding()]
param([string]$PackRoot)
# Converged-step memo (INSTALL-AIO -Full, step-memo.json): a step is skipped only
# when its key is unchanged, the entry is younger than seven days, the previous
# install completed with a passing doctor and -Full is not set. Every input that
# can change a step's result must force a rerun. Runs against an isolated state
# root (LOCALAPPDATA points at a temp folder), never the user's own memo.
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
$script:fail = 0
function Assert($ok, $m) { if (-not $ok) { Write-Host "  FAIL $m" -ForegroundColor Red; $script:fail++ } else { Write-Host "  ok   $m" } }

$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-step-memo-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $fixture | Out-Null
$savedLocal = $env:LOCALAPPDATA
$savedFull = $env:UABS_FULL_INSTALL
try {
  $env:LOCALAPPDATA = Join-Path $fixture 'AppData\Local'
  New-Item -ItemType Directory -Force -Path $env:LOCALAPPDATA | Out-Null
  . (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
  $memoFile = Get-UabsStepMemoPath
  Assert ($memoFile.StartsWith($fixture, [StringComparison]::OrdinalIgnoreCase)) 'memo path follows the isolated state root'

  # The installer's own step wrappers, executed for real.
  $errors = $null
  $ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'INSTALL-AIO.ps1'), [ref]$null, [ref]$errors)
  if ($errors.Count) { throw 'INSTALL-AIO.ps1 does not parse' }
  # Realized by their literal signatures, so a renamed or reshaped wrapper fails here.
  foreach ($sig in @('function Get-UabsStepMemoState {', 'function Write-UabsStepMemoSkip {', 'function Save-UabsStepMemoAfterRun {',
      'function Write-UabsStepTiming {', 'function Close-UabsStepTimer {', 'function Start-UabsPartClock {', 'function Measure-UabsPart {')) {
    $def = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Extent.Text.StartsWith($sig) }, $true)
    if (-not $def) { throw "'$sig' not found in INSTALL-AIO.ps1" }
    . ([scriptblock]::Create($def.Extent.Text))
  }
  $paramText = $ast.ParamBlock.Extent.Text
  Assert ($paramText -match '\[switch\]\$Full') 'INSTALL-AIO declares -Full'
  $aio = [IO.File]::ReadAllText((Join-Path $PackRoot 'INSTALL-AIO.ps1'))
  Assert ($aio -match "UABS_FULL_INSTALL -eq '1'") 'UABS_FULL_INSTALL=1 means -Full'
  foreach ($step in @('build-tools', 'reverse-this', 'skyrim-forge', 'housecarl')) {
    Assert ($aio -match ("Get-UabsStepMemoState -Name '" + $step + "'")) "INSTALL-AIO memoizes $step"
  }
  foreach ($never in @('Test-Installed-State', 'Sync-UabsProviderSkills', 'Test-McpHandshake', 'SOUL')) {
    Assert ($aio -notmatch ("Get-UabsStepMemoState -Name '[^']*" + [regex]::Escape($never))) "INSTALL-AIO never memoizes $never"
  }
  $script:detailLines = @()
  $script:detailBodies = @{}
  function Write-UabsOk([string]$m) { $script:lastOk = $m }
  function Write-UabsInfo([string]$m) { $script:lastInfo = $m }
  function Add-UabsDetails { param([string]$Title, [string[]]$Lines) $script:detailLines += $Title; $script:detailBodies[$Title] = @($Lines) }

  # A fixture step: its script, a declared input and one probed output.
  $stepScript = Join-Path $fixture 'Install-Fixture.ps1'
  $inputFile = Join-Path $fixture 'pin.txt'
  $outputFile = Join-Path $fixture 'output.bin'
  [IO.File]::WriteAllText($stepScript, 'Write-Host fixture')
  [IO.File]::WriteAllText($inputFile, 'pin 1.0.0')
  [IO.File]::WriteAllText($outputFile, 'built')
  function Get-UabsStepMemoProbeText { param([string]$Name) return (Get-UabsMemoProbe -Files @($outputFile) -Hashes @($outputFile)) }
  $script:stepArgs = @('-PackRoot', 'X:\pack')
  function Get-Decision { return (Get-UabsStepMemoState -Name 'fixture' -Files @($stepScript, $inputFile) -Strings @(('args:' + ($script:stepArgs -join ' ')), 'catalog:{"id":"fixture"}')) }
  function Start-Run([switch]$Full) { [void](Initialize-UabsStepMemo -Full:$Full) }
  function Finish-Run([string]$Doctor = 'PASS') { Complete-UabsStepMemo -Doctor $Doctor }
  function Record-Run { Start-Run; $d = Get-Decision; Save-UabsStepMemoAfterRun -State $d; Finish-Run }

  # 1. No memo yet: the step runs; a run that completes with PASS records it.
  Start-Run
  $d = Get-Decision
  Assert (-not $d.Entry) 'no memo: the step runs'
  Save-UabsStepMemoAfterRun -State $d
  $mid = [IO.File]::ReadAllText($memoFile) | ConvertFrom-Json
  Assert ($mid.run.status -eq 'running') 'memo is marked running until the install completes'
  Finish-Run
  $done = [IO.File]::ReadAllText($memoFile) | ConvertFrom-Json
  Assert ($done.run.status -eq 'complete' -and $done.run.doctor -eq 'PASS' -and $done.steps.fixture.key) 'a PASS install records the step key'

  # 2. Equal key: skip, with one line and a timing row.
  Start-Run
  $d = Get-Decision
  Assert ([bool]$d.Entry) 'equal key after a PASS install: the step is skipped'
  Write-UabsStepMemoSkip -State $d -Label 'Fixture companion'
  Assert ($script:lastOk -match '^Fixture companion: unchanged since \d{4}-\d{2}-\d{2} \(skipped; -Full reruns it\)$') 'skip prints the one-line notice'
  Assert ($script:UabsStepMemo.Skipped.Count -eq 1 -and $script:UabsStepMemo.Skipped[0].name -eq 'Fixture companion') 'skip is listed for the timing table'
  # The installer's real timing writer, with a skipped step, a command and a part.
  $script:UabsInstallClock = [Diagnostics.Stopwatch]::StartNew()
  $script:UabsStepTimes = New-Object System.Collections.Generic.List[object]
  $script:UabsCallTimes = New-Object System.Collections.Generic.List[object]
  $script:UabsPartTimes = New-Object System.Collections.Generic.List[object]
  $script:UabsStepTimes.Add([pscustomobject]@{ step = 'Earlier step'; seconds = 12.0 })
  $script:UabsCallTimes.Add([pscustomobject]@{ seconds = 4.0; command = 'tool.exe'; step = 'Earlier step' })
  $script:UabsPartTimes.Add([pscustomobject]@{ seconds = 2.0; own = 2.0; part = 'in-process work'; step = 'Earlier step' })
  $script:UabsStepName = 'Final step'; $script:UabsStepClock = [Diagnostics.Stopwatch]::StartNew()
  Write-UabsStepTiming
  $timing = @($script:detailBodies['Step timing (slowest first)'])
  Assert ($timing.Count -gt 0) 'step timing is written when a step was skipped'
  Assert (($timing -join "`n") -match 'memoized steps skipped \(unchanged; -Full reruns them\): 1' -and ($timing -join "`n") -match 'Fixture companion\s+unchanged since') 'timing table lists the skipped step'
  Assert (($timing -join "`n") -match '6\.0 s  Earlier step') 'unexplained time is the step minus its commands and parts (12 - 4 - 2)'
  Finish-Run

  # 3. Each changed input forces a rerun.
  Start-Run
  [IO.File]::AppendAllText($stepScript, "`n# changed")
  Assert (-not (Get-Decision).Entry) 'changed script bytes: rerun'
  Finish-Run; Record-Run

  Start-Run
  $script:stepArgs = @('-PackRoot', 'X:\pack', '-Offline')
  Assert (-not (Get-Decision).Entry) 'changed arguments: rerun'
  Finish-Run; Record-Run

  Start-Run
  [IO.File]::WriteAllText($inputFile, 'pin 1.0.1')
  Assert (-not (Get-Decision).Entry) 'changed declared input: rerun'
  Finish-Run; Record-Run

  Start-Run
  [IO.File]::WriteAllText($outputFile, 'built differently')
  Assert (-not (Get-Decision).Entry) 'changed probed output: rerun'
  Finish-Run; Record-Run

  Start-Run
  Assert ([bool](Get-Decision).Entry) 'recorded again: skipped again'
  Finish-Run

  # Common library bytes are part of every key.
  $commonCopy = Join-Path $fixture 'UABS-Common-copy.ps1'
  Copy-Item -LiteralPath (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1') -Destination $commonCopy
  $k1 = Get-UabsStepMemoKey -Name 'fixture' -Files @($stepScript) -Probe 'p' -CommonFile $commonCopy
  [IO.File]::AppendAllText($commonCopy, "`n# changed")
  $k2 = Get-UabsStepMemoKey -Name 'fixture' -Files @($stepScript) -Probe 'p' -CommonFile $commonCopy
  Assert ($k1 -ne $k2) 'changed UABS-Common.ps1 bytes: different key'

  # 4. Age: an entry older than seven days reruns.
  $doc = [IO.File]::ReadAllText($memoFile) | ConvertFrom-Json
  $doc.steps.fixture.at = (Get-Date).AddDays(-8).ToString('o')
  [IO.File]::WriteAllText($memoFile, ($doc | ConvertTo-Json -Depth 6))
  Start-Run
  Assert (-not (Get-Decision).Entry) 'entry older than 7 days: rerun'
  Finish-Run; Record-Run

  # 5. -Full ignores the memo but still records.
  Start-Run -Full
  $d = Get-Decision
  Assert (-not $d.Entry) '-Full: rerun despite an equal key'
  Save-UabsStepMemoAfterRun -State $d
  Finish-Run
  Start-Run
  Assert ([bool](Get-Decision).Entry) 'after a -Full run the next plain run skips again'
  Finish-Run

  # 6. A doctor that is not PASS clears the memo.
  Start-Run
  Finish-Run -Doctor 'FAIL'
  Assert (-not (Test-Path -LiteralPath $memoFile)) 'non-PASS doctor deletes the memo'
  Start-Run
  Assert (-not (Get-Decision).Entry) 'after a non-PASS doctor: rerun'
  Finish-Run; Record-Run

  # 7. A run that never reached completion clears it.
  Start-Run
  # (no Finish-Run: the installer stopped part-way)
  Start-Run
  Assert (-not (Get-Decision).Entry) 'previous run did not complete: rerun'
  Assert (-not $script:UabsStepMemo.Steps.ContainsKey('fixture')) 'an interrupted run leaves no entries behind'
  Finish-Run; Record-Run

  # 8. A failed or degraded step is forgotten.
  Start-Run
  Remove-UabsStepMemoEntry -Name 'fixture'
  Finish-Run
  Start-Run
  Assert (-not (Get-Decision).Entry) 'a step removed after a failed run reruns'
  Finish-Run

  # 9. A corrupt memo file is not trusted and is replaced.
  [IO.File]::WriteAllText($memoFile, '{not json')
  Start-Run
  Assert (-not $script:UabsStepMemo.Trusted) 'corrupt memo: nothing is trusted'
  Finish-Run

  # Probe helper never throws on missing or unreadable paths.
  $probe = Get-UabsMemoProbe -Files @((Join-Path $fixture 'missing.bin')) -Hashes @((Join-Path $fixture 'missing.json')) -Trees @((Join-Path $fixture 'nodir')) -Children @((Join-Path $fixture 'nodir'))
  Assert ($probe -match 'missing') 'missing paths probe as missing'
} finally {
  $env:LOCALAPPDATA = $savedLocal
  $env:UABS_FULL_INSTALL = $savedFull
  if ($fixture.StartsWith([IO.Path]::GetTempPath(), [StringComparison]::OrdinalIgnoreCase)) { Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue }
}
if ($script:fail) { Write-Host "STEP MEMO GATE: FAIL ($script:fail)" -ForegroundColor Red; exit 1 }
Write-Host 'STEP MEMO GATE: PASS'
