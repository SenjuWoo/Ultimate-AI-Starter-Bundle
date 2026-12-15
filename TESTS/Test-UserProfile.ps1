<#
.SYNOPSIS
  Personal profile: text assembly, size cap, block placement and removal, machine map.

.DESCRIPTION
  The profile rides on every request of every provider, so it must stay small,
  land in one marked place, refresh in place, and vanish completely when the
  user deletes it. Fixtures only; the real profile folder is never touched.
#>
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
function Assert($Condition, $Message) { if (-not $Condition) { throw $Message } }

$fx = Join-Path ([IO.Path]::GetTempPath()) ('uabs-profile-' + [guid]::NewGuid().ToString('N'))
# The writers record their blocks in the instruction ledger under LOCALAPPDATA
# (marker lines never stay on disk); fixtures keep their own ledger.
$savedLocalAppData = $env:LOCALAPPDATA
$env:LOCALAPPDATA = Join-Path $fx 'local'
function NoMarkers([string]$Path) { -not ([IO.File]::ReadAllText($Path) -match '(?m)^[ \t]*<!--') }
try {
  $root = Join-Path $fx 'profile'
  New-Item -ItemType Directory -Force -Path $root | Out-Null
  Assert ((Get-UabsProfileText -Root $root) -eq '') 'An empty profile folder produced text.'
  [IO.File]::WriteAllText((Join-Path $root 'PROFILE.md'), "## Me`n- terse`n")
  [IO.File]::WriteAllText((Join-Path $root 'MACHINE-MAP.md'), "## Machine map`n- Steam: X`n")
  $text = Get-UabsProfileText -Root $root
  Assert ($text -match '## Me' -and $text -match '## Machine map' -and $text.IndexOf('## Me') -lt $text.IndexOf('## Machine')) 'Profile text is not PROFILE.md then MACHINE-MAP.md.'
  $threw = $false
  try { Get-UabsProfileText -Root $root -MaxChars 10 | Out-Null } catch { $threw = $_.Exception.Message -match 'cap' }
  Assert $threw 'An oversized profile was not refused.'
  [IO.File]::WriteAllText((Join-Path $root 'MACHINE-MAP.md'), ('inventory ' * 700))
  $deferred = Get-UabsProfileText -Root $root
  Assert ($deferred -match '## Me' -and $deferred -match 'MACHINE-MAP.md' -and $deferred.Length -lt 6000) 'A large generated map prevented preference refresh.'
  Assert ([IO.File]::ReadAllText((Join-Path $root 'MACHINE-MAP.md')).Length -eq 7000) 'Deferring the map truncated its source.'
  [IO.File]::WriteAllText((Join-Path $root 'MACHINE-MAP.md'), "## Machine map`n- Steam: X`n")
  Assert ((Get-UabsProfileRoot (Join-Path $fx 'x')) -eq [IO.Path]::GetFullPath((Join-Path $fx 'x'))) 'Explicit profile root ignored.'

  # Placement: after the last pack block; refresh in place; full removal.
  $file = Join-Path $fx 'home\CLAUDE.md'
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $file) | Out-Null
  $orig = "# Head`r`n`r`n<!-- UABS-PACK:skyrim -->`r`n## Skyrim pack`r`n<!-- /UABS-PACK:skyrim -->`r`n`r`nUser rules`r`n"
  [IO.File]::WriteAllText($file, $orig, (New-Object System.Text.UTF8Encoding $false))
  Assert (Update-UabsInstructionProfile -Path $file -Text $text) 'Profile block was not added.'
  Assert (NoMarkers $file) 'Marker lines were left on disk.'
  $t1 = Get-UabsInstructionText $file
  $iPack = $t1.IndexOf('<!-- /UABS-PACK:skyrim -->'); $iProf = $t1.IndexOf('<!-- UABS-PROFILE -->'); $iUser = $t1.IndexOf('User rules')
  Assert ($iPack -ge 0 -and $iPack -lt $iProf -and $iProf -lt $iUser) 'Profile block is not between the pack block and user text.'
  Assert ([IO.File]::ReadAllText($file) -notmatch '(?<!\r)\n') 'CRLF file was rewritten with LF.'
  Assert (-not (Update-UabsInstructionProfile -Path $file -Text $text)) 'An unchanged profile rewrote the file.'
  Assert (Update-UabsInstructionProfile -Path $file -Text "## Me`n- verbose") 'A changed profile was not refreshed.'
  $t2 = Get-UabsInstructionText $file
  Assert ((NoMarkers $file) -and ([regex]::Matches($t2, '<!-- UABS-PROFILE -->')).Count -eq 1 -and $t2 -match 'verbose' -and $t2 -notmatch 'terse') 'Refresh stacked or kept the old block.'
  Assert (Update-UabsInstructionProfile -Path $file -Text '') 'An emptied profile was not removed.'
  # The pack block's marker lines moved into the ledger with the first write:
  # restored, the file is the original; on disk, the original without them.
  Assert ((Get-UabsInstructionText $file) -ceq $orig) 'Removing the profile did not restore the original text.'
  Assert ([IO.File]::ReadAllText($file) -ceq "# Head`r`n`r`n## Skyrim pack`r`n`r`nUser rules`r`n") 'Removing the profile left other bytes changed.'
  Assert (-not (Update-UabsInstructionProfile -Path $file -Text '')) 'Removing an absent profile rewrote the file.'
  Assert (-not (Update-UabsInstructionProfile -Path (Join-Path $fx 'home\none.md') -Text '')) 'A missing file was created for an empty profile.'
  Assert (@(Get-ChildItem -LiteralPath (Split-Path -Parent $file) -Filter '*.before-profile-*.bak').Count -ge 1) 'No backup was kept.'

  # Mixed endings stay as they are; a second run is a no-op.
  $mixed = Join-Path $fx 'home\MIXED.md'
  [IO.File]::WriteAllText($mixed, "Head`r`n`r`nTail one`nTail two`n")
  [void](Update-UabsInstructionProfile -Path $mixed -Text 'P')
  Assert ([IO.File]::ReadAllText($mixed).Contains("Tail one`nTail two")) 'Profile writer rewrote LF text it does not own.'
  Assert (-not (Update-UabsInstructionProfile -Path $mixed -Text 'P')) 'Profile writer is not idempotent on a mixed-ending file.'
  # Appending a preamble with CRLF boundaries must not change an LF profile.
  $lf = Join-Path $fx 'home\leading-lf.md'
  [IO.File]::WriteAllText($lf, "Mine`n")
  [void](Update-UabsInstructionProfile -Path $lf -Text 'P')
  [IO.File]::AppendAllText($lf, "`r`n<!-- UABS-PREAMBLE -->`r`nOwned`r`n<!-- /UABS-PREAMBLE -->`r`n")
  # One pass may normalize the final newline, but must preserve the profile's LF.
  [void](Update-UabsInstructionProfile -Path $lf -Text 'P')
  Assert ((Get-UabsInstructionText $lf).StartsWith("<!-- UABS-PROFILE -->`nP`n") -and [IO.File]::ReadAllText($lf).StartsWith("P`n")) 'A later CRLF block changed the leading profile newline.'
  Assert (-not (Update-UabsInstructionProfile -Path $lf -Text 'P')) 'Mixed profile/preamble did not converge.'

  # Plain file without packs: the block goes first, then the user text.
  $plain = Join-Path $fx 'home\AGENTS.md'
  [IO.File]::WriteAllText($plain, "Mine`n")
  [void](Update-UabsInstructionProfile -Path $plain -Text 'P')
  Assert ((Get-UabsInstructionText $plain) -ceq "<!-- UABS-PROFILE -->`nP`n<!-- /UABS-PROFILE -->`n`nMine`n") 'Profile block in a plain file is malformed.'
  Assert ([IO.File]::ReadAllText($plain) -ceq "P`n`nMine`n") 'Profile block left marker lines or extra bytes on disk.'

  # Machine map: paths only, written once, unchanged on a rerun. It maps the
  # real LOCALAPPDATA, so the fixture ledger folder is set aside meanwhile.
  $env:LOCALAPPDATA = $savedLocalAppData
  $map =& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TOOLS\Build-MachineMap.ps1') -PackRoot $PackRoot -ProfileRoot $root -Print | Out-String
  Assert ($LASTEXITCODE -eq 0 -and $map -match '(?m)^## Machine map') 'Machine map did not render.'
  Assert ($map -notmatch '(?i)(token|secret|password|api_key)=') 'Machine map exposed a secret-named variable.'
  Assert ($map.Length -lt 3150) ('Machine map is too long for every request: ' + $map.Length)
  # A host that exports extra *_ROOT/_HOME vars must not push the map over the
  # cap: over budget, tool roots collapse to names only.
  $hostVars = @{}
  foreach ($n in 1..6) { $hostVars[('UABS_TEST_HOST' + $n + '_ROOT')] = $PackRoot }
  try {
    foreach ($k in $hostVars.Keys) { [Environment]::SetEnvironmentVariable($k, $hostVars[$k], 'Process') }
    $busy = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TOOLS\Build-MachineMap.ps1') -PackRoot $PackRoot -ProfileRoot $root -Print | Out-String
  } finally { foreach ($k in $hostVars.Keys) { [Environment]::SetEnvironmentVariable($k, $null, 'Process') } }
  Assert ($busy.Length -lt 3150) ('Machine map grew past the cap with extra host env roots: ' + $busy.Length)
  # On a host with many forge roots the last stage trims names to "+N more in Env:"
  # by design; either way every root stays reachable (named, or counted).
  Assert ($busy -match 'UABS_TEST_HOST1_ROOT' -or $busy -match '(?m)^- Tool roots \(env vars; read the value\): .*\+\d+ more in Env:') 'Collapsed tool roots dropped a variable name.'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TOOLS\Build-MachineMap.ps1') -PackRoot $PackRoot -ProfileRoot $root | Out-Null
  $first = [IO.File]::ReadAllText((Join-Path $root 'MACHINE-MAP.md'))
  $second = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PackRoot 'TOOLS\Build-MachineMap.ps1') -PackRoot $PackRoot -ProfileRoot $root | Out-String
  Assert ($second -match 'unchanged' -and [IO.File]::ReadAllText((Join-Path $root 'MACHINE-MAP.md')) -ceq $first) 'Machine map rewrote itself without a change.'
  $env:LOCALAPPDATA = Join-Path $fx 'local'

  # A legacy unmarked copy with the pack's orphan closing tag must not double
  # the always-loaded profile when a marked copy is added on upgrade.
  $legacyFile = Join-Path $fx 'home\legacy-profile.md'
  $privateText = "## Operator profile (private; this PC only)`n- Preserve my model choice`n## Machine map`n- resolved tool`n"
  $plain = $privateText.Trim().Replace('## Operator profile','Operator profile')
  $legacyOriginal = "<!-- UABS-PROFILE -->`n$($privateText.Trim())`n<!-- /UABS-PROFILE -->`n`n$plain`n<!-- /UABS-PROFILE -->`n`nMy distinct custom rule`n"
  [IO.File]::WriteAllText($legacyFile, $legacyOriginal)
  [void](Update-UabsInstructionProfile -Path $legacyFile -Text $privateText)
  $cleaned = Get-UabsInstructionText $legacyFile
  Assert (([regex]::Matches($cleaned, 'Preserve my model choice')).Count -eq 1) 'Identical legacy profile still doubles context.'
  Assert ((NoMarkers $legacyFile) -and ([regex]::Matches($cleaned, '<!-- /UABS-PROFILE -->')).Count -eq 1 -and $cleaned.Contains('My distinct custom rule')) 'Legacy repair removed custom text or kept a stray profile tag.'
  $legacyBackup = @(Get-ChildItem -LiteralPath (Split-Path -Parent $legacyFile) -Filter 'legacy-profile.md.before-profile-*.bak')
  Assert ($legacyBackup.Count -eq 1 -and [IO.File]::ReadAllText($legacyBackup[0].FullName) -ceq $legacyOriginal) 'Legacy profile original was not backed up exactly.'
  Assert (-not (Update-UabsInstructionProfile -Path $legacyFile -Text $privateText)) 'Legacy profile cleanup is not idempotent.'
  $different = $legacyOriginal.Replace("`n`n$plain`n<!-- /UABS-PROFILE -->", "`n`n$($plain.Replace('Preserve my model choice','Keep a different personal choice'))`n<!-- /UABS-PROFILE -->")
  [IO.File]::WriteAllText($legacyFile, $different)
  [void](Update-UabsInstructionProfile -Path $legacyFile -Text $privateText)
  Assert ([IO.File]::ReadAllText($legacyFile).Contains('Keep a different personal choice')) 'A differing personal profile copy was deleted.'

  # Run the actual installer's instruction section, not a reimplementation.
  # An invalid oversized input must not mean "the user deleted the profile".
  & {
    $savedClaude = $env:CLAUDE_CONFIG_DIR
    try {
      $env:CLAUDE_CONFIG_DIR = Join-Path $fx 'isolated Claude home'
      New-Item -ItemType Directory -Force -Path $env:CLAUDE_CONFIG_DIR | Out-Null
      $target = Join-Path $env:CLAUDE_CONFIG_DIR 'CLAUDE.md'
      $original = "My rules`n`n<!-- UABS-PROFILE -->`nKeep my existing preferences`n<!-- /UABS-PROFILE -->`n"
      [IO.File]::WriteAllText($target, $original)
      $ProfileRoot = Join-Path $fx 'oversized profile'
      New-Item -ItemType Directory -Force -Path $ProfileRoot | Out-Null
      [IO.File]::WriteAllText((Join-Path $ProfileRoot 'PROFILE.md'), ('x' * 6100))
      $catalog = Get-UabsCatalog
      $Providers = @('Claude'); $ToolsOnly = $false; $SkipProfile = $false
      $ProfileTemplate = ''; $packSel = @{ Enabled = @() }
      $parseErrors = $null
      $ast = [Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'INSTALL-AIO.ps1'), [ref]$null, [ref]$parseErrors)
      $sections = @($ast.FindAll({ param($node)
        $node -is [Management.Automation.Language.IfStatementAst] -and
        $node.Extent.Text -match '^if \(-not \$ToolsOnly\) \{\s+\$soulMark = '
      }, $true))
      Assert ($sections.Count -eq 1 -and -not $parseErrors.Count) 'Installer profile section was not uniquely located.'
      & ([scriptblock]::Create($sections[0].Extent.Text)) | Out-Null
      Assert ([IO.File]::ReadAllText($target) -ceq $original) 'Oversized profile removed or changed existing preferences.'
      Assert (@(Get-ChildItem -LiteralPath $env:CLAUDE_CONFIG_DIR -Filter '*.before-profile-*.bak').Count -eq 0) 'Invalid profile input unexpectedly rewrote the live block.'
    } finally { $env:CLAUDE_CONFIG_DIR = $savedClaude }
  }

  Write-Host 'USER PROFILE GATE: PASS'
} finally {
  $env:LOCALAPPDATA = $savedLocalAppData
  if (Test-UabsPathWithin -Path $fx -Root ([IO.Path]::GetTempPath())) { Remove-Item -LiteralPath $fx -Recurse -Force -ErrorAction SilentlyContinue }
}
