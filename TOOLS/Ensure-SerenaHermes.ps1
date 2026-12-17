# Ensures Serena is registered in the Hermes native code profile.
# Serena is the LSP half of code-intel; it advertises 3 tools (~1,056 tokens)
# on 2.1.0. The profile migrator refuses while a gateway is live, so this
# fallback uses the supported `hermes mcp add` path and is idempotent.
param(
  [string]$HermesExe,
  [string]$SerenaExe
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'UABS-Common.ps1')

if (-not $HermesExe) { $HermesExe = Get-UabsHermesExecutable }
if (-not $HermesExe -or -not (Test-Path -LiteralPath $HermesExe -PathType Leaf)) {
  throw 'Hermes launcher not found.'
}
if (-not $SerenaExe) { $SerenaExe = Join-Path $env:USERPROFILE '.local\bin\serena.exe' }
if (-not (Test-Path -LiteralPath $SerenaExe -PathType Leaf)) {
  $uv = Get-Command uv -ErrorAction SilentlyContinue
  if (-not $uv) {
    Write-Host 'Serena is not installed and uv is unavailable; skipping Serena registration.'
    exit 0
  }
  Write-Host 'Installing Serena 2.1.0...'
  & $uv.Source tool install --force 'serena-agent==2.1.0'
  if ($LASTEXITCODE -ne 0) { throw "uv tool install serena-agent==2.1.0 exited $LASTEXITCODE" }
  Refresh-ProcessPath
  if (-not (Test-Path -LiteralPath $SerenaExe -PathType Leaf)) {
    $SerenaExe = Join-Path $env:USERPROFILE '.local\bin\serena.exe'
  }
}
if (-not (Test-Path -LiteralPath $SerenaExe -PathType Leaf)) {
  throw "Serena was not found after installation at $SerenaExe"
}

# The code profile's config already declares serena under mcp_servers: that is
# what `hermes -p code mcp list` would print, without a ~4 s Hermes start.
$codeConfig = Join-Path (Get-UabsProviderHome -Provider 'Hermes' -Catalog (Get-UabsCatalog)) 'profiles\code\config.yaml'
if (Test-Path -LiteralPath $codeConfig -PathType Leaf) {
  $block = [regex]::Match([IO.File]::ReadAllText($codeConfig), '(?ms)^mcp_servers:[ \t]*\r?\n(.*?)(?=^\S|\z)')
  if ($block.Success -and $block.Groups[1].Value -match '(?m)^[ \t]{1,}serena[ \t]*:') {
    Write-Host 'Serena already registered in the Hermes code profile.'
    exit 0
  }
}

# Stdout only: a Hermes warning on stderr must not abort registration (PS 5.1
# promotes redirected stderr to an ErrorRecord under $ErrorActionPreference=Stop).
$listed =(Get-UabsNativeStdout -Exe $HermesExe -CmdArgs @('-p', 'code', 'mcp', 'list')) -join "`n"
if ($listed -match '(?m)^\s*serena\s') {
  Write-Host 'Serena already registered in the Hermes code profile.'
  exit 0
}

# Hermes 1.0.4 dropped --connect-timeout from `mcp add` (an unknown option makes
# it exit without saving): pass it only when this Hermes still lists it.
$addHelp = (Get-UabsNativeStdout -Exe $HermesExe -CmdArgs @('mcp', 'add', '--help')) -join "`n"
$timeoutArgs = if ($addHelp -match '--connect-timeout') { @('--connect-timeout', '90') } else { @() }
# `hermes mcp add` asks "Enable all N tools?" after its probe and cancels on EOF
# with exit 0: feed one y, then confirm with `mcp list` below.
$answer = Join-Path ([IO.Path]::GetTempPath()) ('uabs-serena-answer-' + [guid]::NewGuid().ToString('N') + '.txt')
try {
  [IO.File]::WriteAllText($answer, "y`r`n", (New-Object Text.UTF8Encoding $false))
  $addArgs = @(
    '-p', 'code', 'mcp', 'add', 'serena',
    '--command', $SerenaExe
  ) + $timeoutArgs + @(
    '--args', 'start-mcp-server', '--context', 'agent', '--enable-web-dashboard', 'false', '--project-from-cwd'
  )
  $p = Start-Process -FilePath $HermesExe -ArgumentList $addArgs -RedirectStandardInput $answer -NoNewWindow -Wait -PassThru
  if ($p.ExitCode -ne 0) { throw "hermes mcp add exited $($p.ExitCode)" }
} finally {
  Remove-Item -LiteralPath $answer -Force -ErrorAction SilentlyContinue
}

$listed = (Get-UabsNativeStdout -Exe $HermesExe -CmdArgs @('-p', 'code', 'mcp', 'list')) -join "`n"
if ($listed -notmatch '(?m)^\s*serena\s') {
  throw 'Serena was added but is absent from the Hermes code profile list.'
}
Write-Host 'Serena registered in the Hermes code profile.'
