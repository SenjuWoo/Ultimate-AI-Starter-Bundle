[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS/UABS-Common.ps1')
$scratch = Join-Path ([IO.Path]::GetTempPath()) ('uabs-preamble-preservation-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch | Out-Null
# The writer records its blocks in the instruction ledger under LOCALAPPDATA;
# this test keeps its own (Test-Pack runs it in-process).
$savedLocalAppData = $env:LOCALAPPDATA
$env:LOCALAPPDATA = Join-Path $scratch 'local'
try {
    $soulFile = Join-Path $scratch 'source-soul.md'
    $aioFile = Join-Path $scratch 'source-aio.md'
    $target = Join-Path $scratch 'instructions.md'
    $soul = "You are the user's AI assistant.`nKnown soul body."
    $aio = "Operate at the widest level.`nKnown contract body."
    $utf8 = New-Object Text.UTF8Encoding $false
    [IO.File]::WriteAllText($soulFile, $soul, $utf8)
    [IO.File]::WriteAllText($aioFile, $aio, $utf8)
    $prefix = '# Personal rules'
    $suffix = '# Keep my trailing project instructions'
    $mention = "You are the user's AI assistant.`n" + ('Personal prose, not bundle text. ' * 20)
    $legacy = "<!-- ULTIMATE-AI-STARTER-BUNDLE SOUL v8.7.20 -->`nOld owned text`n<!-- /ULTIMATE-AI-STARTER-BUNDLE SOUL -->"
    # The pack's own text changes between releases: a machine wired by the older
    # release carries the older block verbatim. The archived copy beside the
    # soul source is what lets the writer replace it instead of stacking.
    $oldSoul = "You are the user's AI assistant.`nPrevious release soul body."
    $oldAio = "Operate at the widest level.`nPrevious release contract body."
    $histDir = Join-Path $scratch 'history'
    New-Item -ItemType Directory -Path $histDir -Force | Out-Null
    [IO.File]::WriteAllText((Join-Path $histDir 'soul-previous.md'), $oldSoul, $utf8)
    [IO.File]::WriteAllText((Join-Path $histDir 'aio-previous.md'), $oldAio, $utf8)
    $cases = @(
        @{ Name = 'plain trailing notes'; Text = "$prefix`n$soul`n`n$aio`n$suffix"; Keep = @($prefix, $suffix) },
        @{ Name = 'marked trailing notes'; Text = "$prefix`n$legacy`n$suffix"; Keep = @($prefix, $suffix) },
        @{ Name = 'opening-line collision'; Text = "$prefix`n$mention`n$suffix"; Keep = @($prefix, $mention, $suffix) },
        @{ Name = 'duplicate plain blocks'; Text = "$soul`n$aio`n$soul`n$aio"; Keep = @() },
        @{ Name = 'literal replacement characters'; Text = "User `$1 and `$&`n$soul`n$aio"; Keep = @('User $1 and $&') },
        @{ Name = 'previous release text replaced via history'; Text = "$prefix`n$oldSoul`n`n$oldAio`n$suffix"; Keep = @($prefix, $suffix); Gone = @($oldSoul, $oldAio) }
    )
    foreach ($case in $cases) {
        [IO.File]::WriteAllText($target, $case.Text, $utf8)
        Install-UabsPreambleBlock -Path $target -SoulFile $soulFile -AioFile $aioFile
        $after = [IO.File]::ReadAllText($target)
        foreach ($kept in $case.Keep) {
            if (-not $after.Contains($kept)) { throw "Lost user content: $($case.Name)" }
        }
        foreach ($gone in @($case.Gone)) {
            if ($gone -and $after.Contains($gone)) { throw "Stale owned text kept: $($case.Name)" }
        }
        foreach ($body in @($soul, $aio)) {
            $normalized = $after.Replace("`r`n", "`n")
            if ([regex]::Matches($normalized, [regex]::Escape($body)).Count -ne 1) { throw "Duplicated/missing block: $($case.Name)" }
        }
        Install-UabsPreambleBlock -Path $target -SoulFile $soulFile -AioFile $aioFile
        if ([IO.File]::ReadAllText($target) -cne $after) { throw "Not idempotent: $($case.Name)" }
        Write-Output "PASS $($case.Name)"
    }
    $ownedRule = 'Public documents describe the product. Keep machine-specific paths and private settings in the local profile.'
    [IO.File]::WriteAllText($aioFile, "$aio`n`n$ownedRule", $utf8)
    $personalRule = $ownedRule.Replace('local profile.', 'my own notes instead.')
    [IO.File]::WriteAllText($target, "$prefix`n`n$ownedRule`n`n$personalRule`n`n$soul`n`n$aio`n`n$ownedRule`n`n$suffix", $utf8)
    Install-UabsPreambleBlock -Path $target -SoulFile $soulFile -AioFile $aioFile
    $after = [IO.File]::ReadAllText($target)
    if ([regex]::Matches($after, [regex]::Escape($ownedRule)).Count -ne 1) { throw 'An exact duplicated owned paragraph survived' }
    if (-not $after.Contains($personalRule) -or -not $after.Contains($suffix)) { throw 'Paragraph cleanup removed personal text' }
    Install-UabsPreambleBlock -Path $target -SoulFile $soulFile -AioFile $aioFile
    if ([IO.File]::ReadAllText($target) -cne $after) { throw 'Paragraph cleanup is not idempotent' }
    Write-Output 'PASS duplicated owned paragraphs; edited personal rules preserved'
    # Source text can change without first creating a historical exact copy.
    [IO.File]::WriteAllText($soulFile, 'A new bundle-owned soul body.', $utf8)
    Install-UabsPreambleBlock -Path $target -SoulFile $soulFile -AioFile $aioFile
    $after = [IO.File]::ReadAllText($target)
    if ($after.Contains($soul) -or -not $after.Contains($personalRule)) { throw 'Managed boundary failed to replace old text or preserve personal text' }
    # The boundary lives in the instruction ledger: none on disk, one restored.
    if ([regex]::Matches($after, '<!--').Count -ne 0) { throw 'Marker lines left on disk' }
    if ([regex]::Matches((Get-UabsInstructionText $target), '<!-- UABS-PREAMBLE -->').Count -ne 1) { throw 'Managed preamble boundary duplicated' }
    Write-Output 'PASS source revision replaces only its managed preamble'
    # A capped file (Antigravity, 24,000 bytes) keeps SOUL plus whole AIO paragraphs
    # under the cap; the rest lands in the second file. Every paragraph exactly once.
    $paras = @(1..12 | ForEach-Object { "PARA-$_ " + ('word ' * 40).Trim() })
    [IO.File]::WriteAllText($aioFile, ($paras -join "`n`n"), $utf8)
    $capped = Join-Path $scratch 'capped.md'
    $second = Join-Path $scratch 'second.md'
    [IO.File]::WriteAllText($capped, $prefix, $utf8)
    [IO.File]::WriteAllText($second, '<!-- UABS-PROFILE -->' + "`r`nmy profile`r`n" + '<!-- /UABS-PROFILE -->', $utf8)
    Install-UabsPreambleBlock -Path $capped -SoulFile $soulFile -AioFile $aioFile -MaxBytes 1500 -OverflowPath $second
    $a = [IO.File]::ReadAllText($capped); $b = [IO.File]::ReadAllText($second)
    if ([IO.File]::ReadAllBytes($capped).Length -gt 1500) { throw 'Capped file is over its cap' }
    if (-not $b.Contains('my profile') -or -not $a.Contains($prefix)) { throw 'Split lost user content' }
    foreach ($p in $paras) { if (([regex]::Matches($a + $b, [regex]::Escape($p))).Count -ne 1) { throw "Split lost or doubled: $($p.Substring(0,7))" } }
    if ($a.IndexOf('PARA-1 ') -lt 0 -or $b.IndexOf('PARA-12 ') -lt 0) { throw 'Split order wrong' }
    Install-UabsPreambleBlock -Path $capped -SoulFile $soulFile -AioFile $aioFile -MaxBytes 1500 -OverflowPath $second
    if ([IO.File]::ReadAllText($capped) -cne $a -or [IO.File]::ReadAllText($second) -cne $b) { throw 'Split is not idempotent' }
    Install-UabsPreambleBlock -Path $capped -SoulFile $soulFile -AioFile $aioFile -MaxBytes 100000 -OverflowPath $second
    if ((Get-UabsInstructionText $second).Contains('UABS-PREAMBLE-2') -or [IO.File]::ReadAllText($second).Contains('PARA-') -or -not [IO.File]::ReadAllText($second).Contains('my profile')) { throw 'Overflow not removed under the cap' }
    foreach ($f in @($capped, $second)) { if ([IO.File]::ReadAllText($f).Contains('<!--')) { throw "Marker lines left on disk: $f" } }
    Write-Output 'PASS capped file overflows whole paragraphs into the second file'
} finally {
    $env:LOCALAPPDATA = $savedLocalAppData
    # This exact GUID directory was created by this test under OS temp.
    Remove-Item -LiteralPath $scratch -Recurse -Force
}
