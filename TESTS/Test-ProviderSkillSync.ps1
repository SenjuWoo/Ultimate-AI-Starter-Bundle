<#
.SYNOPSIS
  Windows PowerShell 5.1 regression for bundle-owned provider skill sync.

.DESCRIPTION
  Reproduces the v7.9.1 failure where a previous release's SKILL.md had the
  same name, byte length, timestamp and attributes as the new file but
  different contents. Plain robocopy treated it as "Same" and skipped it.

  This test must run on Windows because it exercises the production PowerShell
  sync and Windows filesystem swap semantics against the original failure shape.
#>
[CmdletBinding()]
param([string]$PackRoot)

$ErrorActionPreference = 'Stop'
if (-not $PackRoot) {
    $here = $PSScriptRoot
    if (-not $here -and $PSCommandPath) { $here = Split-Path -Parent $PSCommandPath }
    $PackRoot = Split-Path -Parent $here
}

. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')

$tempRoot = Join-Path ([IO.Path]::GetTempPath()) ('uabs-provider-sync-' + [Guid]::NewGuid().ToString('N'))
$srcRoot = Join-Path $tempRoot 'source skills'
$dstRoot = Join-Path $tempRoot 'installed skills'
$srcSkill = Join-Path $srcRoot 'release-checklist'
$dstSkill = Join-Path $dstRoot 'release-checklist'
$customSkill = Join-Path $dstRoot 'my-custom-skill'
$modifiedSkill = Join-Path $srcRoot 'modified-retired'
$excludedSkill = Join-Path $srcRoot 'codex-system-skill'
$previousLocal = $env:LOCALAPPDATA
$env:LOCALAPPDATA = Join-Path $tempRoot 'state'

try {
    New-Item -ItemType Directory -Force -Path $srcSkill, $dstSkill, $customSkill, $modifiedSkill, $excludedSkill | Out-Null

    # Exactly the old failure shape: same byte count and same last-write time,
    # but different bytes. Deterministic release ZIPs normalize timestamps.
    $old = 'release_marker: old-aa'
    $new = 'release_marker: new-bb'
    if ([Text.Encoding]::UTF8.GetByteCount($old) -ne [Text.Encoding]::UTF8.GetByteCount($new)) {
        throw 'test fixture bug: old/new content lengths differ'
    }

    $utf8 = New-Object Text.UTF8Encoding($false)
    $srcFile = Join-Path $srcSkill 'SKILL.md'
    $dstFile = Join-Path $dstSkill 'SKILL.md'
    [IO.File]::WriteAllText($srcFile, $new, $utf8)
    [IO.File]::WriteAllText($dstFile, $old, $utf8)
    [IO.File]::WriteAllText((Join-Path $modifiedSkill 'SKILL.md'), 'managed-before-user-edit', $utf8)
    [IO.File]::WriteAllText((Join-Path $excludedSkill 'SKILL.md'), 'provider-owned', $utf8)

    $sameTime = [DateTime]::SpecifyKind([DateTime]'2026-08-20T00:00:00', [DateTimeKind]::Local)
    (Get-Item -LiteralPath $srcFile).LastWriteTime = $sameTime
    (Get-Item -LiteralPath $dstFile).LastWriteTime = $sameTime

    # A stale extra file inside a bundle-owned skill must be removed.
    [IO.File]::WriteAllText((Join-Path $dstSkill 'STALE.txt'), 'stale', $utf8)
    # A user-created sibling skill must never be mirrored away.
    $customFile = Join-Path $customSkill 'SKILL.md'
    [IO.File]::WriteAllText($customFile, 'user-owned', $utf8)

    $legacy = Join-Path $dstRoot ('.uabs-skill-backup-personal-recovered-' + ('a' * 32))
    New-Item -ItemType Directory -Force -Path $legacy | Out-Null
    [IO.File]::WriteAllText((Join-Path $legacy 'SKILL.md'), 'only surviving personal copy', $utf8)
    # Bytecode a skill script wrote in the source checkout is machine-local.
    New-Item -ItemType Directory -Force -Path (Join-Path $srcSkill 'scripts\__pycache__') | Out-Null
    [IO.File]::WriteAllText((Join-Path $srcSkill 'scripts\__pycache__\tool.cpython-314.pyc'), 'cache', $utf8)
    [IO.File]::WriteAllText((Join-Path $srcSkill 'scripts\stray.pyc'), 'cache', $utf8)
    Sync-UabsProviderSkills -From $srcRoot -To $dstRoot -Provider Test
    if (Test-Path -LiteralPath (Join-Path $dstSkill 'scripts\__pycache__')) { throw 'Interpreter cache was copied into a provider skill.' }
    if (Test-Path -LiteralPath (Join-Path $dstSkill 'scripts\stray.pyc')) { throw 'A .pyc file was copied into a provider skill.' }
    if ([IO.File]::ReadAllText((Join-Path $dstRoot 'personal-recovered/SKILL.md')) -cne 'only surviving personal copy') { throw 'Interrupted skill backup was lost.' }
    $savedLegacy = @(Get-ChildItem -LiteralPath (Join-Path (Split-Path -Parent $dstRoot) '.uabs-skill-work') -Directory -Filter 'recovered-*')
    if ($savedLegacy.Count -ne 1 -or [IO.File]::ReadAllText((Join-Path $savedLegacy[0].FullName 'SKILL.md')) -cne 'only surviving personal copy') { throw 'Legacy recovery copy was not retained.' }

    $actual = [IO.File]::ReadAllText($dstFile)
    if ($actual -cne $new) {
        throw "same-metadata changed content was not overwritten: '$actual'"
    }
    if ((Get-FileHash -LiteralPath $srcFile -Algorithm SHA256).Hash -cne
        (Get-FileHash -LiteralPath $dstFile -Algorithm SHA256).Hash) {
        throw 'destination hash does not match source after sync'
    }
    if (Test-Path -LiteralPath (Join-Path $dstSkill 'STALE.txt')) {
        throw 'bundle-owned skill retained a stale extra file'
    }
    if (-not (Test-Path -LiteralPath $customFile -PathType Leaf)) {
        throw 'unrelated user skill was deleted by bundle sync'
    }
    if ([IO.File]::ReadAllText($customFile) -cne 'user-owned') {
        throw 'unrelated user skill was modified by bundle sync'
    }

    # Explicit local ownership survives sync; drift is not silently accepted.
    $ordinalDir = Join-Path $tempRoot 'ordinal'
    New-Item -ItemType Directory -Path $ordinalDir | Out-Null
    $orderedNames = @('A.txt','Z.txt','a-.txt','a_.txt')
    $orderedRows = @(foreach($name in $orderedNames) {
        $file = Join-Path $ordinalDir $name
        [IO.File]::WriteAllText($file, 'x', $utf8)
        $name + '=' + (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
    })
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $expectedDigest = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes(($orderedRows -join "`n")))).Replace('-','') }
    finally { $sha.Dispose() }
    if ((Get-UabsTreeDigest $ordinalDir -Ordinal) -cne $expectedDigest) { throw 'override digest depends on culture/PowerShell edition' }
    $overrides = Join-Path (Get-UabsStateRoot) 'skill-overrides.json'
    $overrideDoc = @{schema=1;providers=@{Test=@{'release-checklist'=@{digest=(Get-UabsTreeDigest $dstSkill -Ordinal);reason='Reviewed independent update'}}}}
    [IO.File]::WriteAllText($overrides, ($overrideDoc | ConvertTo-Json -Depth 5), $utf8)
    $dedupe = Remove-UabsPluginOwnedSkillCopies -Provider Test -SkillsDir $dstRoot -Names 'release-checklist' -ExpectedRoot $srcRoot -BackupRoot (Join-Path $tempRoot 'backups') -BackupModified
    if ($dedupe.removed.Count -or -not (Test-Path -LiteralPath $dstFile)) { throw 'plugin/builtin dedupe removed an override' }
    [IO.File]::WriteAllText($srcFile, 'next-bundled-version', $utf8)
    Sync-UabsProviderSkills -From $srcRoot -To $dstRoot -Provider Test
    Sync-UabsProviderSkills -From $srcRoot -To $dstRoot -Provider Test
    if ([IO.File]::ReadAllText($dstFile) -cne $new) { throw 'approved local override was overwritten or retired' }
    if (@(Get-UabsPreservedSkillNames -Provider Test -SkillsDir $dstRoot) -notcontains 'release-checklist') { throw 'doctor cannot verify approved override' }
    [IO.File]::WriteAllText($dstFile, 'unreviewed-drift', $utf8)
    $refused = $false
    try { Sync-UabsProviderSkills -From $srcRoot -To $dstRoot -Provider Test } catch { $refused = $true }
    if (-not $refused -or [IO.File]::ReadAllText($dstFile) -cne 'unreviewed-drift') { throw 'override drift was accepted or overwritten' }
    Remove-Item -LiteralPath $dstFile
    $refused = $false
    try { Get-UabsPreservedSkillNames -Provider Test -SkillsDir $dstRoot | Out-Null } catch { $refused = $true }
    if (-not $refused) { throw 'missing override was accepted' }
    Remove-Item -LiteralPath $overrides
    Sync-UabsProviderSkills -From $srcRoot -To $dstRoot -Provider Test
    if ([IO.File]::ReadAllText($dstFile) -cne 'next-bundled-version') { throw 'removing override did not rejoin managed sync' }

    # The ownership ledger removes a retired, unchanged bundle skill but keeps
    # one the user changed after installation.
    Remove-Item -LiteralPath $srcSkill -Recurse -Force
    [IO.File]::WriteAllText((Join-Path $dstRoot 'modified-retired\SKILL.md'), 'user-edited', $utf8)
    Remove-Item -LiteralPath $modifiedSkill -Recurse -Force
    Sync-UabsProviderSkills -From $srcRoot -To $dstRoot -Provider Test -ExcludeNames 'codex-system-skill'
    if (Test-Path -LiteralPath $dstSkill) { throw 'unchanged retired managed skill was not removed' }
    if (Test-Path -LiteralPath (Join-Path $dstRoot 'codex-system-skill')) {
        throw 'excluded provider-owned skill was copied or retained'
    }
    if ([IO.File]::ReadAllText((Join-Path $dstRoot 'modified-retired\SKILL.md')) -cne 'user-edited') {
        throw 'modified retired managed skill was not preserved'
    }
    $ledger = [IO.File]::ReadAllText((Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\managed-skills\test.json')) | ConvertFrom-Json
    if (@($ledger.skills | Where-Object { $_.name -eq 'codex-system-skill' }).Count) {
        throw 'excluded provider-owned skill remained in the ownership ledger'
    }

    # Read-only ownership survives a skills-only sync with plugin lifecycle
    # disabled. Disabled, missing or malformed plugin roots own no skills.
    $kimiHome=Join-Path $tempRoot 'Kimi home'
    $kimiPlugin=Join-Path $kimiHome 'plugins\managed\superpowers'
    New-Item -ItemType Directory -Force -Path $kimiPlugin | Out-Null
    [IO.File]::WriteAllText((Join-Path $kimiPlugin 'plugin.json'), '{"name":"superpowers"}', $utf8)
    $kimiStore=Join-Path $kimiHome 'plugins\installed.json'
    $kimiDoc=@{version=1;plugins=@(@{id='superpowers';enabled=$true;root=$kimiPlugin})}
    [IO.File]::WriteAllText($kimiStore,($kimiDoc|ConvertTo-Json -Depth 5),$utf8)
    $storeBefore=[IO.File]::ReadAllBytes($kimiStore)
    if (@(Get-UabsKimiEnabledPluginIds -KimiHome $kimiHome) -notcontains 'superpowers') { throw 'Enabled Kimi plugin ownership was lost.' }
    if ([Convert]::ToBase64String([IO.File]::ReadAllBytes($kimiStore)) -cne [Convert]::ToBase64String($storeBefore)) { throw 'Kimi inventory mutated its registry.' }
    $kimiDoc.plugins[0].enabled=$false
    [IO.File]::WriteAllText($kimiStore,($kimiDoc|ConvertTo-Json -Depth 5),$utf8)
    if (@(Get-UabsKimiEnabledPluginIds -KimiHome $kimiHome).Count) { throw 'Disabled Kimi plugin was treated as an owner.' }
    $kimiDoc.plugins[0].enabled=$true
    [IO.File]::WriteAllText($kimiStore,($kimiDoc|ConvertTo-Json -Depth 5),$utf8)
    [IO.File]::WriteAllText((Join-Path $kimiPlugin 'plugin.json'), '{invalid', $utf8)
    if (@(Get-UabsKimiEnabledPluginIds -KimiHome $kimiHome).Count) { throw 'Malformed Kimi plugin was treated as an owner.' }
    # Optional skills: absent unless requested, refreshed once present, a
    # changed copy is backed up, and the real optional tree never fans out.
    $optSrc = Join-Path $tempRoot 'optional'
    $optDst = Join-Path $tempRoot 'optional dest'
    New-Item -ItemType Directory -Force -Path (Join-Path $optSrc 'opt-in'), $optDst | Out-Null
    [IO.File]::WriteAllText((Join-Path $optSrc 'opt-in\SKILL.md'), "---`nname: opt-in`ndescription: x`n---`nv2`n", $utf8)
    if (@(Sync-UabsOptionalSkills -SourceRoot $optSrc -SkillsDir $optDst -Provider Test).Count -or (Test-Path -LiteralPath (Join-Path $optDst 'opt-in'))) { throw 'An optional skill was installed without being requested.' }
    if (@(Sync-UabsOptionalSkills -SourceRoot $optSrc -SkillsDir $optDst -Provider Test -Requested 'opt-in') -notcontains 'opt-in') { throw 'A requested optional skill was not installed.' }
    if (@(Sync-UabsOptionalSkills -SourceRoot $optSrc -SkillsDir $optDst -Provider Test).Count) { throw 'An identical optional skill was rewritten.' }
    [IO.File]::WriteAllText((Join-Path $optDst 'opt-in\SKILL.md'), 'user edit', $utf8)
    if (@(Sync-UabsOptionalSkills -SourceRoot $optSrc -SkillsDir $optDst -Provider Test) -notcontains 'opt-in') { throw 'An installed optional skill was not refreshed.' }
    if (-not @(Get-ChildItem -LiteralPath (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\backups') -Directory -Filter 'optional-skill-Test-opt-in-*').Count) { throw 'A changed optional skill was overwritten without a backup.' }
    # A tool-bound optional skill left by an earlier default install leaves when its
    # tool is absent and it was not requested; a request or the tool keeps it.
    New-Item -ItemType Directory -Force -Path (Join-Path $optSrc 'tool-bound') | Out-Null
    [IO.File]::WriteAllText((Join-Path $optSrc 'tool-bound\SKILL.md'), "---`nname: tool-bound`ndescription: x`n---`nv1`n", $utf8)
    [IO.File]::WriteAllText((Join-Path $optSrc 'REQUIRES.json'), '{"schema":1,"skills":{"tool-bound":{"commands":["uabs-no-such-tool-xyz"],"paths":["%LOCALAPPDATA%\\no-such\\tool.exe"]}}}', $utf8)
    New-Item -ItemType Directory -Force -Path (Join-Path $optDst 'tool-bound') | Out-Null
    Copy-Item -LiteralPath (Join-Path $optSrc 'tool-bound\SKILL.md') -Destination (Join-Path $optDst 'tool-bound\SKILL.md')
    $null = Sync-UabsOptionalSkills -SourceRoot $optSrc -SkillsDir $optDst -Provider Test -Requested 'tool-bound'
    if (-not (Test-Path -LiteralPath (Join-Path $optDst 'tool-bound\SKILL.md'))) { throw 'A requested tool-bound optional skill was removed.' }
    $null = Sync-UabsOptionalSkills -SourceRoot $optSrc -SkillsDir $optDst -Provider Test
    if (Test-Path -LiteralPath (Join-Path $optDst 'tool-bound')) { throw 'A tool-bound optional skill stayed without its tool.' }
    if (-not @(Get-ChildItem -LiteralPath (Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\backups') -Directory -Filter 'optional-skill-Test-tool-bound-*').Count) { throw 'A tool-bound optional skill was removed without a backup.' }
    if (-not (Test-Path -LiteralPath (Join-Path $optDst 'opt-in\SKILL.md'))) { throw 'An optional skill without a tool requirement was removed.' }
    foreach ($provider in 'Claude','Codex','Grok','Hermes','Kimi') {
      foreach ($opt in @(Get-ChildItem -LiteralPath (Join-Path $PackRoot 'BUNDLED-TOOLS\optional-skills') -Directory)) {
        if (Test-Path -LiteralPath (Join-Path $PackRoot ('_CANONICAL-SKILLS\' + $opt.Name))) { throw ('Optional skill is canonical: ' + $opt.Name) }
      }
    }
    # 8.53.17 told users to junction img2threejs into every skills folder; the
    # next install threw on that reparse point and stopped. A linked skill of a
    # bundled name belongs to the link's owner: kept, target untouched, no throw.
    $linkSrc = Join-Path $srcRoot 'linked-tool'
    New-Item -ItemType Directory -Force -Path $linkSrc | Out-Null
    [IO.File]::WriteAllText((Join-Path $linkSrc 'SKILL.md'), "---`nname: linked-tool`ndescription: bundle pointer`n---`n")
    $linkTarget = Join-Path $tempRoot 'owner checkout\linked-tool'
    New-Item -ItemType Directory -Force -Path $linkTarget | Out-Null
    [IO.File]::WriteAllText((Join-Path $linkTarget 'SKILL.md'), "---`nname: linked-tool`ndescription: the real tool`n---`n")
    $linkDst = Join-Path $dstRoot 'linked-tool'
    New-Item -ItemType Junction -Path $linkDst -Target $linkTarget | Out-Null
    Sync-UabsProviderSkills -From $srcRoot -To $dstRoot -Provider Test
    $linkItem = Get-Item -LiteralPath $linkDst -Force
    if (-not ($linkItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'A linked skill was replaced by the bundle copy.' }
    if ([IO.File]::ReadAllText((Join-Path $linkTarget 'SKILL.md')) -notmatch 'the real tool') { throw 'The link target was written through.' }
    $ledgerText = [IO.File]::ReadAllText((Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\managed-skills\test.json'))
    if ($ledgerText -match '"linked-tool"') { throw 'A linked skill was recorded as bundle-owned.' }
    [IO.Directory]::Delete($linkDst)
    Write-Host 'PROVIDER SKILL SYNC: PASS' -ForegroundColor Green
    exit 0
}
catch {
    Write-Host ('PROVIDER SKILL SYNC: FAIL - ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
finally {
    $env:LOCALAPPDATA = $previousLocal
    Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
}
