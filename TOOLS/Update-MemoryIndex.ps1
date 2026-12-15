# Print the source-only maintainer index (nothing is written); -Find filters rows, -Check proves it generates.
# Machine paths, preferences and task progress are deliberately not inputs.
[CmdletBinding()]
param([switch]$Check, [string]$Find)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'UABS-Common.ps1')
$python = Get-UabsPythonExecutable
if (-not $python) { throw 'A shared Python interpreter is required.' }
$arguments = @((Join-Path $PSScriptRoot 'update_memory_index.py'))
if ($Check) { $arguments += '--check' }
if ($Find) { $arguments += @('--find', $Find) }
& $python @arguments
exit $LASTEXITCODE
