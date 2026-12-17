# Exercise the companion boundary with real ZIPs and child scripts, without network or installed-state writes.
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference='Stop'
if (-not $PackRoot) { $PackRoot=Split-Path -Parent $PSScriptRoot }
function Assert($ok,[string]$why) { if (-not $ok) { throw $why } }
$catalog=[IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\CATALOG.json')) | ConvertFrom-Json
$entry=@($catalog.components | Where-Object id -eq 'reverse-this')
Assert ($entry.Count -eq 1 -and $entry[0].install -eq 'latest-release' -and $entry[0].min_version -match '^\d+\.\d+\.\d+$' -and ([string]$entry[0].asset_template).Contains('{version}')) 'Companion catalog lacks its floor and asset template.'
Assert (-not ($entry[0].PSObject.Properties.Name | Where-Object { $_ -in @('version','release_tag','asset','sha256','offline_asset') })) 'Companion catalog pins a release again; an owner release would need a bundle release.'
$packs=[IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\PACKS.json')) | ConvertFrom-Json
Assert ($packs.packs.reverse.owner -eq 'reverse-this' -and @($packs.packs.reverse.skills).Count -eq 0) 'Reverse payload ownership leaked into bundle skills.'
$fixture=Join-Path ([IO.Path]::GetTempPath()) ('uabs-companions-'+[guid]::NewGuid().ToString('N'))
$savedLocal=$env:LOCALAPPDATA
$scriptFile=Join-Path $PackRoot 'TOOLS\Install-ReverseThis.ps1'
function Run-Companion([string[]]$Options) {
    $previous=$ErrorActionPreference; $ErrorActionPreference='Continue'
    try { $output=& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $scriptFile -PackRoot $fixture @Options 2>&1 | Out-String; $code=$LASTEXITCODE }
    finally { $ErrorActionPreference=$previous }
    return @{code=$code;output=$output}
}
try {
    $env:LOCALAPPDATA=Join-Path $fixture 'local'
    New-Item -ItemType Directory -Force -Path (Join-Path $fixture 'TOOLS'),(Join-Path $fixture 'BUNDLED-TOOLS'),(Join-Path $fixture 'release') | Out-Null
    Copy-Item -LiteralPath (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1') -Destination (Join-Path $fixture 'TOOLS\UABS-Common.ps1')
    $release=Join-Path $fixture 'release'
    [IO.File]::WriteAllText((Join-Path $release 'VERSION'),'1.4.0')
    [IO.File]::WriteAllText((Join-Path $release 'Install-Modkit.ps1'),@'
param([switch]$Doctor,[switch]$Offline,[switch]$NoUpdate,[string[]]$Only,[string]$InstallRoot)
$root=$PSScriptRoot
$pointer=Join-Path $env:LOCALAPPDATA 'ReverseThis\kit.json'
if ($InstallRoot) { $root=$InstallRoot } elseif (Test-Path -LiteralPath $pointer) { $root=([IO.File]::ReadAllText($pointer) | ConvertFrom-Json).kit_root }
@{root=$root;doctor=[bool]$Doctor;offline=[bool]$Offline;no_update=[bool]$NoUpdate;only=@($Only);modules=$env:PSModulePath;hash=[bool](Get-Command Get-FileHash -ErrorAction SilentlyContinue)} | ConvertTo-Json -Compress | Add-Content -LiteralPath (Join-Path $root 'calls.jsonl')
if ($env:UABS_REVERSE_FAIL) { exit 7 }
if ($Doctor -and $env:UABS_REVERSE_DOCTOR_FAIL) { exit 8 }
exit 0
'@)
    [IO.File]::WriteAllText((Join-Path $release 'Update-ReverseThis.ps1'),@'
param([string]$Destination,[string]$Archive,[string]$Sha256)
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'VERSION'),(Join-Path $PSScriptRoot 'Install-Modkit.ps1') -Destination $Destination
'@)
    $zip=Join-Path $fixture 'Reverse-This-1.4.0.zip'
    Compress-Archive -LiteralPath $release -DestinationPath $zip
    $sha=(Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
    $comp=@{id='reverse-this';name='Reverse THIS!';install='latest-release';min_version='1.4.0';asset_template='Reverse-This-{version}.zip';github=@{owner='fixture';repo='reverse-this'}}
    [IO.File]::WriteAllText((Join-Path $fixture 'BUNDLED-TOOLS\CATALOG.json'),(@{components=@($comp)} | ConvertTo-Json -Depth 5))
    $target=Join-Path $fixture 'owner'
    $result=Run-Companion @('-KitRoot',$target,'-Offline')
    Assert ($result.code -ne 0 -and $result.output -match 'no verified local copy') 'Offline missing archive did not fail clearly.'
    Assert (-not (Test-Path -LiteralPath $target)) 'Offline missing archive created an owner.'
    New-Item -ItemType Directory -Force -Path (Join-Path $fixture 'tampered') | Out-Null
    $bad=Join-Path $fixture 'tampered\Reverse-This-1.4.0.zip'; [IO.File]::WriteAllText($bad,'tampered')
    $result=Run-Companion @('-KitRoot',$target,'-SourceZip',$bad,'-SourceSha256',$sha)
    Assert ($result.code -ne 0 -and $result.output -match 'does not match its verified SHA-256') 'Tampered companion archive was accepted.'
    Assert (-not (Test-Path -LiteralPath $target)) 'Tampered archive wrote installed source.'
    $result=Run-Companion @('-KitRoot',$target,'-SourceZip',$zip)
    Assert ($result.code -ne 0 -and $result.output -match 'needs -SourceSha256') 'An archive with no reference digest was trusted.'
    # Full-Offline's bundled copy: listed in companions.json and verified before use.
    $offline=Join-Path $fixture 'BUNDLED-TOOLS\offline'; New-Item -ItemType Directory -Force -Path $offline | Out-Null
    Copy-Item -LiteralPath $zip -Destination $offline
    [IO.File]::WriteAllText((Join-Path $offline 'companions.json'),(@{schema=1;companions=@(@{id='reverse-this';version='1.4.0';asset='Reverse-This-1.4.0.zip';sha256=$sha})} | ConvertTo-Json -Depth 5))
    $bundledOwner=Join-Path $fixture 'bundled-owner'
    $result=Run-Companion @('-KitRoot',$bundledOwner,'-Offline')
    Assert ($result.code -eq 0 -and (Test-Path -LiteralPath (Join-Path $bundledOwner 'VERSION'))) ('Bundled companion was not installed offline: '+$result.output)
    [IO.File]::AppendAllText((Join-Path $offline 'Reverse-This-1.4.0.zip'),'x')
    $result=Run-Companion @('-KitRoot',(Join-Path $fixture 'corrupt-owner'),'-Offline')
    Assert ($result.code -ne 0 -and $result.output -match 'does not match') 'A bundled copy that differs from companions.json was used.'
    Remove-Item -LiteralPath $offline -Recurse -Force
    $result=Run-Companion @('-KitRoot',$target,'-SourceZip',$zip,'-SourceSha256',$sha,'-Offline')
    Assert ($result.code -eq 0) ('Fresh verified owner delegation failed: '+$result.output)
    $calls=@(Get-Content -LiteralPath (Join-Path $target 'calls.jsonl') | ForEach-Object { $_ | ConvertFrom-Json })
    Assert ($calls.Count -eq 2 -and $calls[0].offline -and $calls[1].doctor) 'Offline/Doctor options did not reach the owner.'
    Assert (-not $calls[0].no_update) 'A fresh kit install skipped its owner tool pass.'
    # Lesson 2026-12-15: a pwsh 7 parent's PSModulePath made the 5.1 owner lose Get-FileHash.
    Assert ($calls[0].hash -and [string]$calls[0].modules -notmatch '(?i)\\PowerShell\\(7|Modules)' -and [string]$calls[0].modules -match 'WindowsPowerShell') ('The 5.1 owner child inherited PowerShell 7 module folders: '+$calls[0].modules)
    # The kit is already the resolved release: the owner tool-update pass is skipped (lesson 2026-12-15, 84 s).
    $result=Run-Companion @('-KitRoot',$target,'-SourceZip',$zip,'-SourceSha256',$sha,'-Offline')
    Assert ($result.code -eq 0 -and $result.output -match 'owner tool updates skipped') ('Same-version rerun failed: '+$result.output)
    $calls=@(Get-Content -LiteralPath (Join-Path $target 'calls.jsonl') | ForEach-Object { $_ | ConvertFrom-Json })
    Assert ($calls.Count -eq 4 -and $calls[2].no_update -and $calls[3].doctor) 'A same-version kit still ran the owner tool updates.'
    # A registered older-folder owner is reused. Newer source and existing selection survive.
    [IO.File]::WriteAllText((Join-Path $target 'VERSION'),'9.0.0')
    New-Item -ItemType Directory -Force -Path (Join-Path $target 'sandbox'),(Join-Path $target 'sandbox\tools\rea'),(Join-Path $env:LOCALAPPDATA 'ReverseThis') | Out-Null
    [IO.File]::WriteAllText((Join-Path $target 'sandbox\tools\rea\rea.cmd'),'@echo off')
    $reaHash=(Get-FileHash -LiteralPath (Join-Path $target 'sandbox\tools\rea\rea.cmd') -Algorithm SHA256).Hash.ToLowerInvariant()
    $statePath=Join-Path $target 'sandbox\installed.json'
    [IO.File]::WriteAllText($statePath,(@{schema=1;kit_root=$target;tools=@{rea=@{version='6.8.0';dir='sandbox\tools\rea';files=@{'rea.cmd'=$reaHash}}}} | ConvertTo-Json -Depth 5))
    $pointerPath=Join-Path $env:LOCALAPPDATA 'ReverseThis\kit.json'
    [IO.File]::WriteAllText($pointerPath,(@{kit_root=$target;installed_json=$statePath;bin=(Join-Path $target 'sandbox\bin');personal='preserve'} | ConvertTo-Json))
    $before=(Get-FileHash -LiteralPath $pointerPath -Algorithm SHA256).Hash
    $result=Run-Companion @('-ResolveOnly')
    Assert ($result.code -eq 0 -and $result.output.Trim() -eq $target) 'Registered owner resolution created a parallel root.'
    $result=Run-Companion @('-NoUpdate')
    Assert ($result.code -eq 0) ('Newer owner reuse failed: '+$result.output)
    $calls=@(Get-Content -LiteralPath (Join-Path $target 'calls.jsonl') | ForEach-Object { $_ | ConvertFrom-Json })
    Assert ($calls[-2].no_update -and $calls[-2].only[0] -eq 'rea' -and $calls[-1].only[0] -eq 'rea') 'Existing selection/NoUpdate was not delegated.'
    Assert (([IO.File]::ReadAllText((Join-Path $target 'VERSION'))) -eq '9.0.0') 'Newer companion source was downgraded.'
    Assert ((Get-FileHash -LiteralPath $pointerPath -Algorithm SHA256).Hash -eq $before) 'Wrapper rewrote another owner pointer.'
    $isolated=Join-Path $fixture 'isolated'
    $result=Run-Companion @('-KitRoot',$isolated,'-SourceZip',$zip,'-SourceSha256',$sha)
    Assert ($result.code -eq 0) ('Explicit isolated companion failed: '+$result.output)
    $isolatedCalls=@(Get-Content -LiteralPath (Join-Path $isolated 'calls.jsonl') | ForEach-Object { $_ | ConvertFrom-Json })
    Assert ($isolatedCalls.Count -eq 2 -and $isolatedCalls[0].root -eq $isolated -and $isolatedCalls[1].root -eq $isolated) 'Explicit source root updated a different registered tool owner.'
    Assert (@(Get-Content -LiteralPath (Join-Path $target 'calls.jsonl')).Count -eq $calls.Count) 'Isolated install wrote calls to the registered owner.'
    Assert ((Get-FileHash -LiteralPath $pointerPath -Algorithm SHA256).Hash -eq $before) 'Isolated install rewrote the registered owner pointer.'
    $env:UABS_REVERSE_FAIL='1'
    $result=Run-Companion @('-NoUpdate')
    Assert ($result.code -ne 0 -and $result.output -match 'tool update failed') 'Native child failure was reported as success.'
    Remove-Item Env:UABS_REVERSE_FAIL
    $env:UABS_REVERSE_DOCTOR_FAIL='1'
    $result=Run-Companion @('-NoUpdate')
    Assert ($result.code -ne 0 -and $result.output -match 'doctor failed') 'Doctor failure was reported as success.'
    Remove-Item Env:UABS_REVERSE_DOCTOR_FAIL

    # A stale pointer with no recoverable owner is an explicit failure, not success.
    $emptyRoot=Join-Path $fixture 'no-owner'
    New-Item -ItemType Directory -Force -Path $emptyRoot | Out-Null
    $env:UABS_TOOL_ROOTS=$emptyRoot
    [IO.File]::WriteAllText($pointerPath,(@{kit_root=(Join-Path $fixture 'gone-owner')} | ConvertTo-Json))
    $result=Run-Companion @('-ResolveOnly')
    Assert ($result.code -ne 0 -and $result.output -match 'no verified owner could be recovered') ('Unrecoverable stale pointer still exited successfully: '+$result.output)
    Remove-Item Env:UABS_TOOL_ROOTS

    # A moved owner with matching receipt proof is adopted and the pointer is repaired atomically.
    $movedBase=Join-Path $fixture 'moved-base'
    $movedOwner=Join-Path $movedBase 'reverse-this'
    New-Item -ItemType Directory -Force -Path (Join-Path $movedOwner 'sandbox\tools\rea') | Out-Null
    [IO.File]::WriteAllText((Join-Path $movedOwner 'VERSION'),'1.4.0')
    [IO.File]::WriteAllText((Join-Path $movedOwner 'sandbox\tools\rea\rea.cmd'),'@echo off')
    $movedHash=(Get-FileHash -LiteralPath (Join-Path $movedOwner 'sandbox\tools\rea\rea.cmd') -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText((Join-Path $movedOwner 'sandbox\installed.json'),(@{schema=1;kit_root=(Join-Path $fixture 'old-owner');tools=@{rea=@{version='1.4.0';dir='sandbox\tools\rea';files=@{'rea.cmd'=$movedHash}}}} | ConvertTo-Json -Depth 5))
    $env:UABS_TOOL_ROOTS=$movedBase
    $result=Run-Companion @('-ResolveOnly')
    $repaired=([IO.File]::ReadAllText($pointerPath) | ConvertFrom-Json)
    Assert ($result.code -eq 0 -and $result.output -match [regex]::Escape($movedOwner) -and $repaired.kit_root -eq $movedOwner -and (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $pointerPath) 'kit.json.bak'))) ('Moved owner was not adopted: '+$result.output)

    # Multiple equally valid candidates are ambiguous and are never guessed through.
    $second=Join-Path $fixture 'second-base\reverse-this'
    New-Item -ItemType Directory -Force -Path (Join-Path $second 'sandbox\tools\rea') | Out-Null
    [IO.File]::WriteAllText((Join-Path $second 'sandbox\tools\rea\rea.cmd'),'@echo off')
    $secondHash=(Get-FileHash -LiteralPath (Join-Path $second 'sandbox\tools\rea\rea.cmd') -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText((Join-Path $second 'sandbox\installed.json'),(@{schema=1;kit_root=$second;tools=@{rea=@{version='1.4.0';dir='sandbox\tools\rea';files=@{'rea.cmd'=$secondHash}}}} | ConvertTo-Json -Depth 5))
    [IO.File]::WriteAllText($pointerPath,(@{kit_root=(Join-Path $fixture 'gone-again')} | ConvertTo-Json))
    $env:UABS_TOOL_ROOTS=(Join-Path $fixture 'moved-base')+';'+(Join-Path $fixture 'second-base')
    $result=Run-Companion @('-ResolveOnly')
    Assert ($result.code -ne 0 -and $result.output -match 'Ambiguous Reverse THIS') 'Ambiguous owners were guessed through.'
    Remove-Item Env:UABS_TOOL_ROOTS

    [IO.File]::WriteAllText($pointerPath,'{"kit_root":"relative"}')
    $result=Run-Companion @('-ResolveOnly')
    Assert ($result.code -ne 0 -and $result.output -match 'Invalid Reverse THIS') 'Malformed owner pointer triggered default installation.'
    Write-Host 'COMPANION GATE: PASS'
} finally {
    $env:LOCALAPPDATA=$savedLocal
    Remove-Item Env:UABS_REVERSE_FAIL -ErrorAction SilentlyContinue
    if (([IO.Path]::GetFullPath($fixture)).StartsWith([IO.Path]::GetTempPath(),[StringComparison]::OrdinalIgnoreCase)) { Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue }
}
