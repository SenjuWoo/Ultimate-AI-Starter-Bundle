<# The Claude agent-team routing block (Update-UabsClaudeAgentTeam) must land
   once, after the profile and before the preamble, be replaced where it stands,
   drop a second copy, leave unchanged files byte-identical and come out cleanly.
   No marker line stays on disk: the instruction ledger records the blocks, and
   the checks read the restored working form (Get-UabsInstructionText).
   Scratch files only; no provider home is touched. #>
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
function Assert($Condition, $Message) { if (-not $Condition) { throw $Message } }
function Blocks($Path) {
  # Bundle markers only: personal-working-agreements belongs to the user.
  if (Test-UabsInstructionHasMarkers ([IO.File]::ReadAllText($Path))) { throw "bundle marker lines left on disk: $Path" }
  ([regex]::Matches((Get-UabsInstructionText $Path), '<!-- agent-team:start -->')).Count
}
$work = Join-Path ([IO.Path]::GetTempPath()) ('uabs-agent-team-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $work | Out-Null
$savedLocalAppData = $env:LOCALAPPDATA
$env:LOCALAPPDATA = Join-Path $work 'local'
try {
  $team = [IO.File]::ReadAllText((Join-Path $PackRoot 'BUNDLED-TOOLS\claude-team\AGENT-TEAM.md'))
  $crlf = "`r`n"
  $layout = '<!-- UABS-PROFILE -->' + $crlf + 'profile' + $crlf + '<!-- /UABS-PROFILE -->' + $crlf + $crlf +
            'user text' + $crlf + $crlf + '<!-- UABS-PREAMBLE -->' + $crlf + 'soul' + $crlf + '<!-- /UABS-PREAMBLE -->' + $crlf
  $cases = @{
    'profile-and-preamble' = $layout
    'preamble-only'        = 'A' + $crlf + $crlf + '<!-- UABS-PREAMBLE -->' + $crlf + 'P' + $crlf + '<!-- /UABS-PREAMBLE -->' + $crlf
    'agreements'           = "x`n<!-- personal-working-agreements:start -->`ny`n<!-- personal-working-agreements:end -->`n`nz`n"
    'empty'                = ''
  }
  foreach ($name in $cases.Keys) {
    $p = Join-Path $work ($name + '.md')
    [IO.File]::WriteAllText($p, $cases[$name])
    Assert (Update-UabsClaudeAgentTeam -Path $p -Text $team) "${name}: block not written"
    $once = [IO.File]::ReadAllText($p)
    Assert (-not (Update-UabsClaudeAgentTeam -Path $p -Text $team)) "${name}: a second run rewrote the file"
    Assert ([IO.File]::ReadAllText($p) -ceq $once) "${name}: a second run changed bytes"
    Assert ((Blocks $p) -eq 1) "${name}: expected one block"
  }
  $p = Join-Path $work 'profile-and-preamble.md'
  $text = Get-UabsInstructionText $p
  Assert ($text.IndexOf('<!-- /UABS-PROFILE -->') -lt $text.IndexOf('<!-- agent-team:start -->')) 'block landed before the profile'
  Assert ($text.IndexOf('<!-- agent-team:end -->') -lt $text.IndexOf('<!-- UABS-PREAMBLE -->')) 'block landed after the preamble'
  $disk = [IO.File]::ReadAllText($p)
  Assert (-not $disk.Contains("`r`n`n") -and -not ($disk -replace "`r`n", '').Contains("`n")) 'CRLF file gained LF line endings'
  $p = Join-Path $work 'agreements.md'
  $text = Get-UabsInstructionText $p
  Assert ($text.IndexOf('personal-working-agreements:end') -lt $text.IndexOf('agent-team:start')) 'block not placed after the working agreements'

  # Replaced in place, and a stale second copy is dropped. The stale file is
  # the shape an older release left: marker lines on disk.
  $p = Join-Path $work 'profile-and-preamble.md'
  $good = [IO.File]::ReadAllText($p)
  $stale = (Get-UabsInstructionText $p).Replace('## Agent team', '## Old agent team') + $crlf + '<!-- agent-team:start -->' + $crlf + 'older copy' + $crlf + '<!-- agent-team:end -->' + $crlf
  [IO.File]::WriteAllText($p, $stale)
  Assert (Update-UabsClaudeAgentTeam -Path $p -Text $team) 'stale block not refreshed'
  Assert ((Blocks $p) -eq 1) 'a duplicate block survived'
  Assert ([IO.File]::ReadAllText($p).TrimEnd() -ceq $good.TrimEnd()) 'refresh did not restore the managed layout'

  # Removal (-SkipClaudeAgents) restores the original text; the preamble's
  # marker lines stay in the ledger, not on disk.
  $p = Join-Path $work 'preamble-only.md'
  Assert (Update-UabsClaudeAgentTeam -Path $p -Text '') 'block not removed'
  Assert ((Get-UabsInstructionText $p) -ceq $cases['preamble-only']) 'removal did not restore the original text'
  Assert ([IO.File]::ReadAllText($p) -ceq ('A' + $crlf + $crlf + 'P' + $crlf)) 'removal left marker lines or other bytes on disk'
  Assert (-not (Update-UabsClaudeAgentTeam -Path $p -Text '')) 'removing an absent block rewrote the file'
  Write-Host 'CLAUDE AGENT TEAM: PASS'
} finally {
  $env:LOCALAPPDATA = $savedLocalAppData
  Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}
