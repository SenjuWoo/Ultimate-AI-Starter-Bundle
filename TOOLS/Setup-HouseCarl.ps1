# Compatibility entry point; Skyrim Forge owns houseCARL setup.
[CmdletBinding()]
param(
  [string]$Manager,[string]$Mo2Instance,[string]$VortexStaging,[string]$SkyrimPath,[string]$ShimRoot,[string]$HouseCarlMcp,
  [switch]$PreferSymlinkPlugins,[switch]$RefreshOnly,[switch]$SkipDotNetCheck,
  [bool]$WireGrok=$false,[bool]$WireCodex=$false,[switch]$Quiet
)
$ErrorActionPreference='Stop'
$root=$env:SKYRIM_FORGE_ROOT
if (-not $root) { $root=[Environment]::GetEnvironmentVariable('SKYRIM_FORGE_ROOT','User') }
if (-not $root) { throw 'Install Skyrim Forge first: TOOLS\Install-SkyrimForge.ps1.' }
$setup=Join-Path $root 'integrations\skyrim-pack\skills\housecarl\scripts\Setup-HouseCarl.ps1'
if (-not (Test-Path -LiteralPath $setup -PathType Leaf)) { throw "Forge-owned houseCARL setup missing: $setup" }
# Every option the caller gave goes on; provider wiring stays off unless asked for.
$options=@{WireGrok=$WireGrok;WireCodex=$WireCodex}
foreach ($name in $PSBoundParameters.Keys) { $options[$name]=$PSBoundParameters[$name] }
& $setup @options
