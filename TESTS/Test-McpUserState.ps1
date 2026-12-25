<# An MCP refresh brings the launcher, arguments, pin and environment up to date
   and leaves what the user set alone: a server switched off stays off, tool
   filters stay. Only an explicit enable switches it back on. Every provider
   writer is held to both halves, on fixture files only. #>
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
. (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Write.ps1')
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-mcp-state-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $fixture | Out-Null
$python = Get-UabsPythonExecutable
$savedPythonPath = $env:PYTHONPATH
$script:failed = 0
function Assert($Condition, $Message) { if (-not $Condition) { throw $Message } }
function Case([string]$Title, [scriptblock]$Body) {
  try { & $Body; Write-Host ('[PASS] ' + $Title) -ForegroundColor Green }
  catch { $script:failed++; Write-Host ('[FAIL] ' + $Title + ': ' + $_.Exception.Message) -ForegroundColor Red }
}
function New-Fixture([string]$Text) {
  $path = Join-Path $fixture ([guid]::NewGuid().ToString('N') + '.cfg')
  Set-Utf8NoBom -Path $path -Text $Text
  return $path
}
# A real TOML parser: two spellings of one table are an error, not two servers.
$tomlReader = Join-Path $fixture 'read_toml.py'
Set-Utf8NoBom -Path $tomlReader -Text "import json, sys, tomllib`ntry:`n    print(json.dumps(tomllib.load(open(sys.argv[1], 'rb'))))`nexcept tomllib.TOMLDecodeError as error:`n    print('not valid TOML: %s' % error)`n    sys.exit(1)`n"
function Read-Toml([string]$Path) {
  $json = & $python $tomlReader $Path | Out-String
  if ($LASTEXITCODE -ne 0) { throw $json.Trim() }
  return ($json | ConvertFrom-Json).mcp_servers
}
function Count-Backups([string]$Path) { return @([IO.Directory]::GetFiles($fixture) | Where-Object { $_ -like ($Path + '.*') }).Count }

$docs = @{ id = 'docs'; command = 'npx'; args = @('-y', 'docs-mcp@2.0.0'); note = 'fixture'; key = $null }
$oldDocs = "command = `"npx`"`nargs = [`"-y`", `"docs-mcp@1.0.0`"]`n"

try {
  foreach ($provider in @('Codex', 'Grok')) {
    $write = @{ Section = 'mcp_servers'; Servers = @($docs); Provider = $provider; Refresh = $true; GrokTimeout = ($provider -eq 'Grok') }
    Case "$provider keeps a switched-off server off and still moves its pin" {
      $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "enabled = false`nenabled_tools = [`"read`"]`n`n[mcp_servers.docs.tools.read]`napproval_mode = `"prompt`"`n`n[mcp_servers.other]`ncommand = `"x`"`n")
      $changed = @(Add-UabsMcpToml -Path $path @write -KeepUserState)
      $now = Read-Toml $path
      Assert ($changed -contains 'docs') 'the old pin was not refreshed'
      Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0') ('pin is ' + $now.docs.args[1])
      Assert ($now.docs.enabled -eq $false) 'the server was switched back on'
      Assert (@($now.docs.enabled_tools) -contains 'read') 'the tool filter was dropped'
      Assert ($now.docs.tools.read.approval_mode -eq 'prompt') 'the per-tool approval was dropped'
      Assert ($now.other.command -eq 'x') 'another server was touched'
      $backups = Count-Backups $path
      Assert (-not @(Add-UabsMcpToml -Path $path @write -KeepUserState).Count) 'a second run reported a change'
      Assert ((Count-Backups $path) -eq $backups) 'a second run left another backup'
    }
    Case "$provider switches the server on for an explicit enable" {
      foreach ($extra in @('', "enabled_tools = [`"read`"]`n")) {
        $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "enabled = false`n" + $extra)
        Assert (@(Add-UabsMcpToml -Path $path @write) -contains 'docs') 'no change reported'
        $now = Read-Toml $path
        Assert ($now.docs.enabled -ne $false) 'the server is still switched off'
        Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0') 'the old pin was kept'
        if ($extra) { Assert (@($now.docs.enabled_tools) -contains 'read') 'the tool filter was dropped' }
      }
    }
    foreach ($name in @('docs', '"docs"', "'docs'")) {
      Case "$provider refreshes [mcp_servers.$name] instead of adding a second table" {
        $path = New-Fixture ("[mcp_servers.$name]`n" + $oldDocs + "`n[mcp_servers.$name.env]`nA = `"1`"`n")
        [void](Add-UabsMcpToml -Path $path @write)
        $now = Read-Toml $path
        Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0') 'the old pin was kept'
        Set-Utf8NoBom -Path $path -Text ("[mcp_servers.$name]`n" + $oldDocs + "`n[mcp_servers.$name.env]`nA = `"1`"`n")
        Assert (@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('docs')) -contains 'docs') 'the table was not removed by name'
        Assert (-not (Read-Toml $path).docs) 'part of the table survived removal'
        # Parking passes the name the way the file spells it.
        Set-Utf8NoBom -Path $path -Text ("[mcp_servers.$name]`n" + $oldDocs)
        Assert (@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @($name)) -contains 'docs') 'the table was not removed by its written name'
        Assert (-not (Read-Toml $path).docs) 'a parked server is still registered'
      }
    }
  }

  foreach ($provider in @('Codex', 'Grok')) {
    $write = @{ Section = 'mcp_servers'; Servers = @(@{ id = 'docs'; command = 'npx'; args = @('-y', 'docs-mcp@2.0.0'); env_static = @{ FOO = '2' }; note = 'fixture'; key = $null }); Provider = $provider; Refresh = $true }
    Case "$provider reads a dotted key as a key of its own" {
      $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "enabled = false`nenv.BAR = `"1`"`ntools.read.approval_mode = `"prompt`"`n`n[mcp_servers.other]`ncommand = `"x`"`n")
      [void](Add-UabsMcpToml -Path $path @write -KeepUserState)
      $now = Read-Toml $path   # throws on a second env table
      Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0') ('pin is ' + $now.docs.args[1])
      Assert ($now.docs.enabled -eq $false) 'the server was switched back on'
      Assert ($now.docs.tools.read.approval_mode -eq 'prompt') 'the per-tool approval was dropped'
      Assert (-not @(Add-UabsMcpToml -Path $path @write -KeepUserState).Count) 'a second run reported a change'
    }
  }
  Case 'A row of a nested array does not end a server table' {
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"npx`"`nrules = [`n  [`"a`", `"b`"],`n  [`"c`"] # last`n]`n`n[mcp_servers.other]`ncommand = `"x`"`n"
    Assert (@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('docs')) -contains 'docs') 'the table was not removed'
    $now = Read-Toml $path
    Assert (-not $now.docs -and $now.other.command -eq 'x') 'the wrong part was removed'
    # The comma may also open the next row, and a quoted name may hold a quote.
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"npx`"`nrules = [`n  [`"a`"]`n  , [`"b`"]`n]`n[projects.`"a\`"b`"]`ntrust = 1`n[mcp_servers.other]`ncommand = `"x`"`n"
    Assert (@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('docs')) -contains 'docs') 'the table was not removed'
    $now = Read-Toml $path
    Assert (-not $now.docs -and $now.other.command -eq 'x' -and [IO.File]::ReadAllText($path).Contains('trust = 1')) 'a table after it went with it'
  }
  Case 'The Grok block writer takes its own table and comments, nothing of its neighbours' {
    foreach ($nl in "`n", "`r`n") {
      $text = "# about docs`n[mcp_servers.docs]`ncommand = `"old`"`nargs = []`nrules = [`n  [`"a`", `"b`"],`n]`nenabled = false`n`n[mcp_servers.docs.env]`nMINE = `"1`"`n`n# my note`n# second line`n[mcp_servers.other]`ncommand = `"x`"`n"
      $path = New-Fixture $text.Replace("`n", $nl)
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -SkipIfPresent -ConfigPath $path 6>$null
      $now = Read-Toml $path
      Assert ($now.docs.command -eq 'npx' -and $now.docs.enabled -eq $false) 'the server was switched back on'
      Assert ($now.docs.env.MINE -eq '1') 'a variable of the user was dropped'
      $flat = [IO.File]::ReadAllText($path).Replace("`r`n", "`n")
      Assert ($flat.Contains("# my note`n# second line`n[mcp_servers.other]")) 'the comments of the next server were lost'
      Assert ($flat.Contains("# about docs`n[mcp_servers.docs]")) 'its own comment stayed behind'
    }
  }
  Case 'The Grok block writer changes its own rows where they stand' {
    foreach ($nl in "`n", "`r`n") {
      $text = "# top`n[mcp_servers.docs] # mine`n# why this one`ncommand = `"old`" # was npx`nargs = [`n  `"mcp`", # first`n  `"a]b`",`n]`nstartup_timeout_sec = 300`nenabled_tools = [`"read`"]`n`n`n`n[mcp_servers.other]`ncommand = `"x`"`n".Replace("`n", $nl)
      $path = New-Fixture $text
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'C:\new\docs.exe' -ArgList @('mcp', 'serve') -SkipIfPresent -ConfigPath $path 6>$null
      $want = $text.Replace('"old"', '"C:/new/docs.exe"').Replace("[$nl  `"mcp`", # first$nl  `"a]b`",$nl]", '["mcp", "serve"]').Replace("[`"read`"]$nl", "[`"read`"]${nl}enabled = true${nl}tool_timeout_sec = 6000$nl")
      Assert ([IO.File]::ReadAllText($path) -ceq $want) ('the file is now: ' + [IO.File]::ReadAllText($path))
      Assert ((Read-Toml $path).docs.args[1] -eq 'serve') 'the arguments are wrong'
      $backups = Count-Backups $path
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'C:\new\docs.exe' -ArgList @('mcp', 'serve') -SkipIfPresent -ConfigPath $path 6>$null
      Assert ([IO.File]::ReadAllText($path) -ceq $want -and (Count-Backups $path) -eq $backups) 'a second run changed the file'
    }
    foreach ($text in '', "[ui]`ntheme = `"x`"`n") {
      $path = New-Fixture $text
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -EnvMap @{ KEY = 'k' } -SkipIfPresent -ConfigPath $path 6>$null
      $now = Read-Toml $path
      Assert ($now.docs.command -eq 'npx' -and $now.docs.args[1] -eq 'docs-mcp@2.0.0' -and $now.docs.enabled -and $now.docs.env.KEY -eq 'k') 'a new server is not complete'
      Assert ([IO.File]::ReadAllText($path).StartsWith($text)) 'the text before it changed'
    }
    $path = New-Fixture "[mcp_servers.`"docs`"]`ncommand = `"old`"`nenabled = false`n`n[mcp_servers.docs]`ncommand = `"old`"`n`n[mcp_servers.other]`ncommand = `"x`"`n"
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -SkipIfPresent -ConfigPath $path 6>$null
    $now = Read-Toml $path
    Assert ($now.docs.command -eq 'npx' -and $now.docs.enabled -eq $false -and $now.other.command -eq 'x') 'a table written twice was not repaired'
  }
  Case 'The Grok block writer keeps variables, however they are written' {
    $rows = @{ table = "`n# slow line, keep`n[mcp_servers.docs.env]`nKEY = `"old`" # paid`nWAIT = `"600`"`n"; inline = "env = { KEY = `"old`", WAIT = '600' }`n"; dotted = "env.KEY = `"old`"`nenv.WAIT = `"600`"`n" }
    foreach ($form in $rows.Keys) {
      foreach ($vars in $null, @{ KEY = 'new' }) {
        $path = New-Fixture ("[mcp_servers.docs]`ncommand = `"old`"`nargs = []`n" + $rows[$form] + "`n[mcp_servers.other]`ncommand = `"x`"`n")
        Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -EnvMap $vars -SkipIfPresent -ConfigPath $path 6>$null
        $now = Read-Toml $path
        Assert ($now.docs.command -eq 'npx' -and $now.other.command -eq 'x') "${form}: the servers are wrong"
        Assert ($now.docs.env.WAIT -eq '600') "${form}: a variable of the user was dropped"
        Assert ($now.docs.env.KEY -ceq $(if ($vars) { 'new' } else { 'old' })) ("${form}: the key is " + $now.docs.env.KEY)
        if ($form -eq 'table') { Assert ([IO.File]::ReadAllText($path).Contains("# slow line, keep`n[mcp_servers.docs.env]") -and [IO.File]::ReadAllText($path).Contains('" # paid')) 'a comment was lost' }
      }
    }
  }
  Case 'The Grok block writer turns a web server into a command without leftovers' {
    # Codex does not start at all with one of these beside a command.
    $web = "url = `"https://example.test/mcp`"`nhttp_headers = { A = `"k`" }`nenv_http_headers = { B = `"K`" }`nbearer_token_env_var = `"T`"`nscopes = [`n  `"a]`",`n]`nenabled = false`n"
    $path = New-Fixture ("[mcp_servers.docs]`n" + $web + "`n[mcp_servers.docs.http_headers]`nC = `"c`"`n`n[mcp_servers.docs.tools.read]`napproval_mode = `"approve`"`n`n[mcp_servers.other]`nurl = `"https://example.test/other`"`nhttp_headers = { A = `"k`" }`n")
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -SkipIfPresent -ConfigPath $path 6>$null
    $now = Read-Toml $path
    Assert ((@($now.docs.PSObject.Properties.Name | Sort-Object) -join ' ') -eq 'args command enabled startup_timeout_sec tool_timeout_sec tools') ('left over: ' + [IO.File]::ReadAllText($path))
    Assert ($now.docs.enabled -eq $false -and $now.other.url -and $now.other.http_headers.A -eq 'k') 'something else changed'
  }
  Case 'The Grok block writer always leaves a file that loads' {
    # A table written twice, with its variables twice.
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"old`"`n[mcp_servers.docs.env]`nK = `"1`"`n`n[mcp_servers.`"docs`"]`ncommand = `"old`"`n[mcp_servers.`"docs`".env]`nK = `"2`"`n"
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -EnvMap @{ N = 'n' } -SkipIfPresent -ConfigPath $path 6>$null
    $now = Read-Toml $path
    Assert ($now.docs.command -eq 'npx' -and $now.docs.env.K -eq '1' -and $now.docs.env.N -eq 'n') 'the variables are wrong'
    # A header as the last line, without a line break.
    foreach ($text in '[mcp_servers.docs]', "[mcp_servers.docs]`ncommand = `"old`"`n[mcp_servers.docs.env]") {
      $path = New-Fixture $text
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -EnvMap @{ N = 'n' } -SkipIfPresent -ConfigPath $path 6>$null
      $now = Read-Toml $path
      Assert ($now.docs.command -eq 'npx' -and $now.docs.env.N -eq 'n') 'the server is not complete'
    }
    # Quotes in values, and a value in three quotes.
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"`"`"old`"`"`"`nargs = ['a']`n"
    foreach ($run in 1, 2) { Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('{"a":1}') -EnvMap @{ N = 'a"b' } -SkipIfPresent -ConfigPath $path 6>$null }
    $now = Read-Toml $path
    Assert ($now.docs.command -eq 'npx' -and @($now.docs.args)[0] -ceq '{"a":1}' -and $now.docs.env.N -ceq 'a"b') ('a quote broke a value: ' + [IO.File]::ReadAllText($path))
    Assert ((Count-Backups $path) -eq 1) 'the second run wrote again'
    # A server written as a row: a table beside it would break the file.
    $text = "[mcp_servers]`ndocs = { command = `"old`" }`n"
    $path = New-Fixture $text
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -SkipIfPresent -ConfigPath $path 3>$null 6>$null
    Assert ([IO.File]::ReadAllText($path) -ceq $text) 'the file changed'
  }
  Case 'Web settings go without the comments behind them' {
    $says = "`n# ---- switched off for now ----`n# [mcp_servers.linear]`n# url = `"https://example.test/linear`"`n`n# ---- features ----`n`n[features]`nx = 1`n"
    $path = New-Fixture ("[mcp_servers.docs]`nurl = `"https://example.test/mcp`"`nauth = `"oauth`"`nhttp_headers = { A = `"`"`"x`ny`"`"`" }`n`n# the key`n[mcp_servers.docs.http_headers_helper]`nC = `"c`"`n" + $says)
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -SkipIfPresent -ConfigPath $path 6>$null
    $flat = [IO.File]::ReadAllText($path)
    Assert ($flat.EndsWith($says)) ('a comment was lost: ' + $flat)
    Assert ((@((Read-Toml $path).docs.PSObject.Properties.Name | Sort-Object) -join ' ') -eq 'args command enabled startup_timeout_sec tool_timeout_sec') ('left over: ' + $flat)
    # Names that only look alike are two tables.
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"old`"`n[mcp_servers.docs.tools.`"fs.read`"]`na = 1`n[mcp_servers.docs.tools.fs.read]`na = 2`n"
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -SkipIfPresent -ConfigPath $path 6>$null
    $now = Read-Toml $path
    Assert ($now.docs.tools.'fs.read'.a -eq 1 -and $now.docs.tools.fs.read.a -eq 2) 'a tool table was taken for a second copy'
  }
  Case 'The Grok block writer brings a new key to a server that is right otherwise' {
    foreach ($env_ in '', "env = { KEY = `"old`", WAIT = `"600`" }`n", "env.KEY = 'old'`n", "`n[mcp_servers.docs.env]`nKEY = `"old`" # mine`n") {
      $path = New-Fixture ("[mcp_servers.docs]`ncommand = 'npx'`nargs = ['-y'] # pinned`n" + $env_)
      foreach ($run in 1, 2) { Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y') -EnvMap @{ KEY = 'new' } -SkipIfPresent -ConfigPath $path 6>$null }
      Assert ((Read-Toml $path).docs.env.KEY -ceq 'new') ('the key is not there: ' + [IO.File]::ReadAllText($path))
      Assert ([IO.File]::ReadAllText($path).StartsWith("[mcp_servers.docs]`ncommand = 'npx'`nargs = ['-y'] # pinned`n") -and (Count-Backups $path) -eq 1) 'more than the key changed'
      # A placeholder whose variable is not set says nothing about the key.
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y') -EnvMap @{ KEY = '%UABS_NO_SUCH_VARIABLE%' } -SkipIfPresent -ConfigPath $path 6>$null
      Assert ((Read-Toml $path).docs.env.KEY -ceq 'new') 'a placeholder replaced the key'
    }
  }
  Case 'The Grok block writer reads its own spelling, and the limit in milliseconds' {
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"old`"`nstartup_timeout_ms = 300000`n"
    foreach ($run in 1, 2) { Update-UabsGrokMcpBlock -Name 'docs' -Command "C:\Users\O'Brien\docs.exe" -ArgList @('--cfg', '{"a":[1,2]}', 'say "hi"') -SkipIfPresent -ConfigPath $path 6>$null }
    $now = Read-Toml $path
    Assert ($now.docs.command -ceq "C:/Users/O'Brien/docs.exe" -and $now.docs.args[1] -ceq '{"a":[1,2]}') 'a value is wrong'
    Assert (-not $now.docs.startup_timeout_sec -and $now.docs.startup_timeout_ms -eq 300000) 'the limit of the user has no effect any more'
    Assert ((Count-Backups $path) -eq 1) 'the second run wrote again'
  }
  Case 'A refresh of a core server keeps its start-up limit and working folder' {
    foreach ($provider in 'Codex', 'Grok') {
      $write = @{ Section = 'mcp_servers'; Servers = @($docs); Provider = $provider; Refresh = $true; KeepUserState = $true; GrokTimeout = ($provider -eq 'Grok') }
      $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "startup_timeout_sec = 300`nrules = [`n  [`"a`"],`n  [`"b`"]`n]`ncwd = `"C:/work`"`n")
      [void](Add-UabsMcpToml -Path $path @write)
      $now = Read-Toml $path
      Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0' -and $now.docs.startup_timeout_sec -eq 300 -and $now.docs.cwd -eq 'C:/work') ("${provider}: " + [IO.File]::ReadAllText($path))
      Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) "${provider}: a second run reported a change"
    }
  }
  Case 'A commented-out server does not take its neighbour along' {
    $old3 = @('github', 'other', 'gone' | ForEach-Object { @{ id = $_; match = @("npx`n@scope/old-server") } })
    $old = "# [mcp_servers.github]`n# args = [`"-y`", `"@scope/old-server`"]`n"
    foreach ($between in "`n", '') {
      $path = New-Fixture ("[mcp_servers.linear]`nurl = `"https://l.test`"`n`n" + $old + $between + "[mcp_servers.other]`ncommand = `"x`"`n`n[mcp_servers.gone]`ncommand = `"npx`"`nargs = [`"@scope/old-server`"]`n")
      Assert ((@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('github', 'other', 'gone') -Servers @($old3) -Quiet) -join ' ') -eq 'gone') 'another server was removed'
      $now = Read-Toml $path
      Assert ($now.linear.url -and $now.other.command -eq 'x' -and -not $now.gone) 'the servers are wrong'
      Assert ([IO.File]::ReadAllText($path).Contains($old)) 'the comment was lost'
    }
  }
  Case 'A comment behind a tool table is not copied' {
    $says = "# ---- my own servers ----`n`n[mcp_servers.linear]`nurl = `"https://l.test`"`n"
    foreach ($provider in 'Codex', 'Grok') {
      $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "`n[mcp_servers.docs.tools.read]`napproval_mode = `"auto`"`n`n" + $says)
      foreach ($pin in '2.0.0', '3.0.0', '4.0.0') {
        $server = @{ id = 'docs'; command = 'npx'; args = @('-y', "docs-mcp@$pin"); note = 'fixture'; key = $null }
        [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($server) -Provider $provider -Refresh -KeepUserState)
      }
      $flat = [IO.File]::ReadAllText($path).Replace("`r`n", "`n")
      Assert ([regex]::Matches($flat, 'my own servers').Count -eq 1 -and $flat.Contains($says)) ("${provider}: " + $flat)
      Assert ((Read-Toml $path).docs.tools.read.approval_mode -eq 'auto' -and (Read-Toml $path).docs.args[1] -eq 'docs-mcp@4.0.0') "${provider}: the entry is wrong"
    }
  }
  Case 'A core server with a start-up limit still gets its program path' {
    $moved = @{ id = 'docs'; command = 'C:\new\docs.exe'; args = @('mcp'); env_static = @{ FOO = '2' }; note = 'fixture'; key = $null; tool_timeout_sec = 600 }
    foreach ($provider in 'Codex', 'Grok') {
      $write = @{ Section = 'mcp_servers'; Servers = @($moved); Provider = $provider; Refresh = $true; KeepUserState = $true; GrokTimeout = ($provider -eq 'Grok') }
      foreach ($own in 'startup_timeout_sec = 60', 'startup_timeout_sec = 90', 'startup_timeout_ms = 60000', 'cwd = "C:/w"') {
        $path = New-Fixture ("[mcp_servers.docs]`ncommand = 'C:\gone\docs.exe'`nargs = [`"mcp`"]`n$own`nenv = { FOO = `"1`" }`n")
        [void](Add-UabsMcpToml -Path $path @write)
        $now = Read-Toml $path
        Assert ($now.docs.command -ceq 'C:\new\docs.exe' -and $now.docs.env.FOO -eq '2') ("${provider}: the old program stayed with " + $own)
        Assert ([IO.File]::ReadAllText($path).Contains($own)) ("${provider}: lost " + $own)
        Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) "${provider}: a second run reported a change"
      }
      $path = New-Fixture "[mcp_servers.docs]`ncommand = 'C:\gone\docs.exe'`n`"tool_timeout_sec`" = 900`n"
      [void](Add-UabsMcpToml -Path $path @write)
      Assert ((Read-Toml $path).docs.tool_timeout_sec -eq 900) "${provider}: the quoted limit was lost"
    }
  }
  Case 'A refresh keeps the comments behind a server' {
    $says = "# [mcp_servers.linear]`n# url = `"https://l.test`"`n`n# ---- my own servers ----`n`n[mcp_servers.other]`ncommand = `"x`"`n`n# end of my file`n"
    foreach ($provider in 'Codex', 'Grok') {
      $write = @{ Section = 'mcp_servers'; Servers = @(@{ id = 'docs'; command = 'npx'; args = @('-y', 'docs-mcp@2.0.0'); env_static = @{ FOO = '2' }; note = 'fixture'; key = $null }); Provider = $provider; Refresh = $true; KeepUserState = $true }
      foreach ($own in '', "enabled = false`n", "enabled = false`n`n[mcp_servers.docs.env]`nBAR = `"1`"`n") {
        $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + $own + "`n" + $says)
        Assert (@(Add-UabsMcpToml -Path $path @write) -contains 'docs') 'the old pin was not refreshed'
        $flat = [IO.File]::ReadAllText($path)
        Assert ($flat.Contains($says)) ("${provider}: a comment was lost or moved: " + $flat)
        Assert ((Read-Toml $path).docs.env.FOO -eq '2') "${provider}: the variable is missing"
        Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) "${provider}: a second run reported a change"
        [void](Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('docs'))
        Assert ([IO.File]::ReadAllText($path).Replace("`r`n", "`n").Trim() -ceq $says.Trim()) ("${provider}: switched off, this is left: " + [IO.File]::ReadAllText($path))
      }
    }
  }
  Case 'The Grok block writer keeps comments where they belong' {
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"old`"`nenv = { KEY = `"k`" } # paid key`n`n# ---- other ----`n`n[mcp_servers.other]`ncommand = `"x`"`n"
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -SkipIfPresent -ConfigPath $path 6>$null
    $flat = [IO.File]::ReadAllText($path)
    Assert ($flat.Contains("tool_timeout_sec = 6000`n`n# ---- other ----`n`n[mcp_servers.other]")) ('rows stand under a heading of another server: ' + $flat)
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('x') -EnvMap @{ N = 'n' } -SkipIfPresent -ConfigPath $path 6>$null
    $now = Read-Toml $path
    Assert ([IO.File]::ReadAllText($path).Contains('# paid key') -and $now.docs.env.KEY -eq 'k' -and $now.docs.env.N -eq 'n') ('a comment or a variable was lost: ' + [IO.File]::ReadAllText($path))
  }
  Case 'A refresh keeps the comments above a server' {
    foreach ($provider in 'Codex', 'Grok') {
      $write = @{ Section = 'mcp_servers'; Servers = @($docs); Provider = $provider; Refresh = $true; KeepUserState = $true; GrokTimeout = ($provider -eq 'Grok') }
      foreach ($own in "# needed for work`n# second line`n", "# fixture`n", '') {
        $path = New-Fixture ($own + "[mcp_servers.docs]`n" + $oldDocs + "`n# about other`n[mcp_servers.other]`ncommand = `"x`"`n")
        Assert (@(Add-UabsMcpToml -Path $path @write) -contains 'docs') 'the old pin was not refreshed'
        $flat = [IO.File]::ReadAllText($path).Replace("`r`n", "`n")
        $above = if ($own) { $own } else { "# fixture`n" }
        Assert ($flat.Contains("`n" + $above + '[mcp_servers.docs]')) ("${provider}: above it stands now: " + $flat)
        Assert ($flat.Contains("# about other`n[mcp_servers.other]")) 'the comment of the next server was lost'
        Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) 'a second run reported a change'
      }
    }
  }
  # A string over several lines can hold lines that look like a comment or a table.
  $long = "note = `"`"`"first`n[mcp_servers.fake]`n`n# not a comment`n# the end`"`"`"`n"
  Case 'A string over several lines stays whole, whatever its lines look like' {
    foreach ($provider in 'Codex', 'Grok') {
      $write = @{ Section = 'mcp_servers'; Servers = @($docs); Provider = $provider; Refresh = $true; KeepUserState = $true; GrokTimeout = ($provider -eq 'Grok') }
      foreach ($gap in "`n", '') {
        foreach ($where in "`n[mcp_servers.docs.tools.read]`napproval_mode = `"auto`"`n", '') {
          $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "enabled_tools = [`"read`"]`n" + $where + $(if ($where) { $long }) + $gap + "[mcp_servers.other]`ncommand = `"x`"`n" + $long + $gap + "[mine]`nx = 1`n")
          Assert (@(Add-UabsMcpToml -Path $path @write) -contains 'docs') 'the old pin was not refreshed'
          $now = Read-Toml $path
          Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0' -and $now.other.command -eq 'x' -and -not $now.fake) "${provider}: the servers are wrong"
          Assert ($now.other.note -ceq "first`n[mcp_servers.fake]`n`n# not a comment`n# the end") ("${provider}: the text of the next server is now " + $now.other.note)
          if ($where) { Assert ($now.docs.tools.read.note -ceq $now.other.note -and $now.docs.tools.read.approval_mode -eq 'auto') ("${provider}: the text is now " + $now.docs.tools.read.note) }
          Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) "${provider}: a second run reported a change"
          [void](Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('docs'))
          Assert ((Read-Toml $path).other.note -ceq $now.other.note -and -not (Read-Toml $path).docs) "${provider}: switched off, the file is wrong"
        }
      }
    }
    foreach ($gap in "`n", '') {
      $path = New-Fixture ("[mcp_servers.docs]`ncommand = `"old`"`n" + $long + $gap + "[mcp_servers.other]`ncommand = `"x`"`n" + $long)
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('y') -EnvMap @{ N = 'n' } -SkipIfPresent -ConfigPath $path 6>$null
      $now = Read-Toml $path
      Assert ($now.docs.command -eq 'npx' -and $now.docs.env.N -eq 'n' -and $now.docs.note -ceq $now.other.note -and $now.docs.note.EndsWith('# the end')) 'the block writer broke the text'
    }
  }
  Case 'A package named in a comment behind a row is not that server' {
    $path = New-Fixture "[mcp_servers.other]`ncommand = `"x`" # instead of `"docs-mcp`"`nargs = [`"a#b`"] # docs-mcp`n`n[mcp_servers.docs]`ncommand = `"npx`"`nargs = [`"#`", `"docs-mcp`"]`n"
    Assert ((@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('other', 'docs') -Servers @('other', 'docs' | ForEach-Object { @{ id = $_; match = @('(?s).*docs-mcp') } }) -Quiet) -join ',') -ceq 'docs') 'the wrong servers were removed'
    Assert ((Read-Toml $path).other.args[0] -ceq 'a#b') 'the other server is gone'
  }
  Case 'Comments inside a server are there once after every version' {
    foreach ($provider in 'Codex', 'Grok') {
      $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "enabled_tools = [`n  # why this one`n  `"read`",`n  `"write`",`n]`n`n# my key`n[mcp_servers.docs.env]`nFOO = `"1`"`n`n# about reading`n[mcp_servers.docs.tools.read]`napproval_mode = `"auto`"`n`n# between the two`n`n# about writing`n[mcp_servers.docs.tools.write]`napproval_mode = `"prompt`"`n`n# about other`n`n[mcp_servers.other]`ncommand = `"x`"`n")
      foreach ($version in 2, 3, 4) {
        $server = @{ id = 'docs'; command = 'npx'; args = @('-y', "docs-mcp@$version.0.0"); env_static = @{ FOO = '1' }; note = 'fixture'; key = $null }
        [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($server) -Provider $provider -Refresh -KeepUserState)
      }
      $flat = [IO.File]::ReadAllText($path).Replace("`r`n", "`n")
      foreach ($says in 'why this one', 'my key', 'about reading', 'between the two', 'about writing', 'about other') {
        Assert ([regex]::Matches($flat, $says).Count -eq 1) ("${provider}: '$says' is there " + [regex]::Matches($flat, $says).Count + ' times: ' + $flat)
      }
      Assert ($flat.Contains("# my key`n[mcp_servers.docs.env]") -and $flat.Contains("# about reading`n[mcp_servers.docs.tools.read]") -and $flat.Contains("# about writing`n[mcp_servers.docs.tools.write]")) ("${provider}: a comment left its table: " + $flat)
      $now = Read-Toml $path
      Assert ($now.docs.args[1] -eq 'docs-mcp@4.0.0' -and $now.docs.tools.write.approval_mode -eq 'prompt' -and @($now.docs.enabled_tools).Count -eq 2) "${provider}: the entry is wrong"
    }
  }
  Case 'Limits and approvals stay however they are written' {
    foreach ($provider in 'Codex', 'Grok') {
      foreach ($own in "`n[mcp_servers.docs.tool_timeouts]`nread = 30`n`n[mcp_servers.docs.tools]`nread = { approval_mode = `"auto`" }`n",
        "tool_timeouts = { read = 30 }`ntools = { read = { approval_mode = `"auto`" } }`n",
        "tool_timeouts.read = 30`ntools.read = { approval_mode = `"auto`" }`n",
        "`n[mcp_servers.docs.`"tool_timeouts`"]`nread = 30`n`n[mcp_servers.docs.'tools'.read]`napproval_mode = `"auto`"`n",
        "`n[mcp_servers.other]`ncommand = `"x`"`n`n[mcp_servers.docs.tool_timeouts]`nread = 30`n`n# apart`n[mcp_servers.docs.tools.read]`napproval_mode = `"auto`"`n") {
        $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + $own)
        $write = @{ Section = 'mcp_servers'; Servers = @($docs); Provider = $provider; Refresh = $true; KeepUserState = $true }
        Assert (@(Add-UabsMcpToml -Path $path @write) -contains 'docs') 'the old pin was not refreshed'
        $now = Read-Toml $path
        Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0' -and $now.docs.tool_timeouts.read -eq 30 -and $now.docs.tools.read.approval_mode -eq 'auto') ("${provider}: lost from " + $own)
        Assert (-not $own.Contains('# apart') -or [IO.File]::ReadAllText($path).Replace("`r`n", "`n").Contains("# apart`n[mcp_servers.docs.tools.read]")) "${provider}: the comment above a table was lost"
        Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) ("${provider}: a second run reported a change with " + $own)
      }
    }
  }
  Case 'Tables of a server that stand apart are its own' {
    foreach ($provider in 'Codex', 'Grok') {
      foreach ($own in '', "enabled_tools = [`"read`"]`n") {
        foreach ($env in 'env', '"env"') {
          $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + $own + "`n[mcp_servers.other]`ncommand = `"x`"`n`n# my key`n[mcp_servers.docs.$env]`nMINE = `"1`"`n`n[mcp_servers.docs.tools.read]`napproval_mode = `"auto`"`n`n# stray`n`n# above write`n[mcp_servers.docs.tools.write]`napproval_mode = `"prompt`"`n`n# about mine`n[mine]`nx = 1`n")
          foreach ($version in 2, 3, 4) {
            $server = @{ id = 'docs'; command = 'npx'; args = @('-y', "docs-mcp@$version.0.0"); env_static = @{ FOO = '1' }; note = 'fixture'; key = $null }
            $write = @{ Section = 'mcp_servers'; Servers = @($server); Provider = $provider; Refresh = $true; KeepUserState = $true }
            Assert (@(Add-UabsMcpToml -Path $path @write) -contains 'docs') "${provider}: version $version was not written"
            Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) "${provider}: a second run reported a change"
          }
          $now = Read-Toml $path
          $flat = [IO.File]::ReadAllText($path).Replace("`r`n", "`n")
          Assert ($now.docs.args[1] -eq 'docs-mcp@4.0.0' -and $now.docs.env.FOO -eq '1' -and $now.docs.tools.read.approval_mode -eq 'auto' -and $now.docs.tools.write.approval_mode -eq 'prompt') ("${provider}: lost: " + $flat)
          Assert ($flat.Contains("# above write`n[mcp_servers.docs.tools.write]") -and $flat.Contains("# about mine`n[mine]")) ("${provider}: a comment left its table: " + $flat)
          foreach ($says in 'my key', 'stray', 'above write', 'about mine') { Assert ([regex]::Matches($flat, $says).Count -eq 1) ("${provider}: '$says' is not there once: " + $flat) }
        }
      }
    }
  }
  Case 'A text that ends in quotes ends where it ends' {
    $path = New-Fixture "[mcp_servers.docs]`n${oldDocs}enabled_tools = [`"read`"] # `"was`" [`nabout = `"`"`"C:/a `"b`"`"`"`" # `"was`" [`nenabled = false`n`n[mcp_servers.other]`ncommand = `"x`"`nabout = `"`"`"say `"hi`"`"`"`" # `"docs-mcp`"`n"
    [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider 'Grok' -Refresh -KeepUserState)
    $now = Read-Toml $path
    Assert ($now.docs.enabled -eq $false -and $now.docs.args[1] -eq 'docs-mcp@2.0.0' -and $now.other.about -ceq 'say "hi"') 'the switched-off server is on again'
    Assert ((@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('other', 'docs') -Servers @('other', 'docs' | ForEach-Object { @{ id = $_; match = @('npx\n-y\ndocs-mcp@2\.0\.0') } }) -Quiet) -join ',') -ceq 'docs') 'a comment behind such a text was read'
  }
  Case 'A value over several lines that is right already is not rewritten' {
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"`"`"`nnpx`"`"`"`nargs = [`"-y`", '''`ny@1''']`nenabled = true`n`n[mcp_servers.docs.env]`nK = `"`"`"`nabc`"`"`"`n"
    $was = [IO.File]::ReadAllText($path)
    Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'y@1') -EnvMap @{ K = 'abc' } -SkipIfPresent -ConfigPath $path 6>$null
    Assert ([IO.File]::ReadAllText($path) -ceq $was) ('it was rewritten: ' + [IO.File]::ReadAllText($path))
  }
  Case 'A tool name with brackets keeps its approval' {
    foreach ($provider in 'Codex', 'Grok') {
      $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "`n[mcp_servers.docs.tools.`"a]b`"]`napproval_mode = `"auto`"`n`n[mcp_servers.docs.tools.'c[d]']`nenabled = false`n`n[mcp_servers.other]`ncommand = `"x`"`n")
      $write = @{ Section = 'mcp_servers'; Servers = @($docs); Provider = $provider; Refresh = $true; KeepUserState = $true }
      [void](Add-UabsMcpToml -Path $path @write)
      $now = Read-Toml $path
      Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0' -and $now.docs.tools.'a]b'.approval_mode -eq 'auto' -and $now.docs.tools.'c[d]'.enabled -eq $false -and $null -eq $now.docs.enabled) ("${provider}: " + [IO.File]::ReadAllText($path))
      Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) "${provider}: a second run reported a change"
      [void](Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('docs'))
      Assert (-not (Read-Toml $path).docs -and (Read-Toml $path).other) "${provider}: switched off, something is left"
    }
  }
  Case 'Two equal comment lines stay two' {
    foreach ($provider in 'Codex', 'Grok') {
      $path = New-Fixture ("# same`n# same`n[mine]`nx = 1`n`n# fixture`n# fixture`n[mcp_servers.docs]`n" + $oldDocs + "enabled_tools = [`n  # dup`n  # dup`n  `"read`",`n]`n")
      [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState)
      $flat = [IO.File]::ReadAllText($path).Replace("`r`n", "`n")
      Assert ($flat.Contains("# same`n# same`n[mine]") -and $flat.Contains("  # dup`n  # dup`n")) ("${provider}: a comment was merged: " + $flat)
      Assert ([regex]::Matches($flat, '# fixture').Count -eq 1) ("${provider}: the bundle's own note is still there twice")
    }
  }
  Case 'A server whose name differs in case is another one' {
    $path = New-Fixture "[mcp_servers.Docs]`ncommand = `"mine`"`nenabled = false`n"
    [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider 'Grok' -Refresh -KeepUserState)
    $flat = [IO.File]::ReadAllText($path)
    Assert ($flat -cmatch '(?m)^\[mcp_servers\.Docs\]\r?\ncommand = "mine"\r?\nenabled = false' -and $flat -cmatch '(?m)^\[mcp_servers\.docs\]') ('the other server changed: ' + $flat)
  }
  Case 'A server whose name differs in case is left alone when the other one is refreshed or switched off' {
    foreach ($provider in 'Codex', 'Grok') {
      $mine = "[mcp_servers.Docs]`ncommand = `"mine`"`n`n[mcp_servers.Docs.env]`nA = `"1`"`n"
      $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + "`n" + $mine)
      [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState)
      Assert ([IO.File]::ReadAllText($path).Replace("`r`n", "`n").Contains($mine.TrimEnd())) ("${provider}: refresh changed it: " + [IO.File]::ReadAllText($path))
      Assert ((@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('docs')) -join ',') -ceq 'docs') "${provider}: another name was dropped"
      Assert ([IO.File]::ReadAllText($path).Replace("`r`n", "`n").Trim() -ceq $mine.Trim()) ("${provider}: switching off changed it: " + [IO.File]::ReadAllText($path))
    }
    $path = New-Fixture '{"mcpServers":{"docs":{"command":"x"},"Docs":{"command":"mine"}}}'
    Assert ((@(Remove-UabsMcpJson -Path $path -Section 'mcpServers' -Ids @('docs')) -join ',') -ceq 'docs' -and [IO.File]::ReadAllText($path) -cmatch '"Docs"') 'JSON: the other server went too'
  }
  Case 'A server that is right already is not touched, wherever its tables stand' {
    foreach ($provider in 'Codex', 'Grok') {
      foreach ($own in "[mcp_servers.docs.env]`nMINE = `"1`"", "[ mcp_servers . docs . env ]`nMINE = `"1`"") {
        foreach ($version in 2, 1) {
          $path = New-Fixture ("[mcp_servers.docs]`ncommand = `"npx`" # mine`nargs = [`"-y`", `"docs-mcp@$version.0.0`"] # pinned`n`n[mcp_servers.other]`ncommand = `"x`"`n`n# my key`n$own`n`n[mine]`nx = 1`n")
          $was = [IO.File]::ReadAllText($path)
          $did = @(Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState)
          $text = [IO.File]::ReadAllText($path)
          $now = Read-Toml $path
          if ($version -eq 2) { Assert (-not $did.Count -and $text -ceq $was) ("${provider}: rewritten: " + $text) }
          Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0' -and $now.docs.env.MINE -eq '1') ("${provider}: a variable is lost: " + $text)
          Assert ([regex]::Matches($text, '# my key').Count -eq 1) ("${provider}: a comment is lost: " + $text)
        }
      }
      $web = @{ id = 'docs'; url = 'https://example.test/mcp'; note = 'fixture'; key = $null }
      $path = New-Fixture "[mcp_servers.docs]`nurl = `"https://example.test/mcp`"`n`n[mine]`nx = 1`n`n# my key`n[mcp_servers.docs.http_headers]`nA = `"1`"`n"
      $was = [IO.File]::ReadAllText($path)
      Assert (-not @(Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($web) -Provider $provider -Refresh -KeepUserState).Count -and [IO.File]::ReadAllText($path) -ceq $was) ("${provider}: rewritten: " + [IO.File]::ReadAllText($path))
      $web.url = 'https://example.test/v2'
      [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($web) -Provider $provider -Refresh -KeepUserState)
      $now = Read-Toml $path
      Assert ($now.docs.url -ceq 'https://example.test/v2' -and $now.docs.http_headers.A -eq '1' -and [IO.File]::ReadAllText($path).Contains('# my key')) ("${provider}: a header is lost: " + [IO.File]::ReadAllText($path))
    }
  }
  Case 'A header with blanks in it is the same table' {
    foreach ($provider in 'Codex', 'Grok', 'block') {
      $path = New-Fixture ("[ mcp_servers . `"docs`" ] # mine`n" + $oldDocs + "`n[ mcp_servers.docs . env ]`nMINE = `"1`"`n`n[mcp_servers.docs.tools.`"a . b ]`"]`napproval_mode = `"auto`"`n")
      if ($provider -eq 'block') { Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -EnvMap @{ N = 'n' } -SkipIfPresent -ConfigPath $path 6>$null }
      else { [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState) }
      $now = Read-Toml $path   # throws when the server is there twice
      Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0' -and $now.docs.env.MINE -eq '1' -and $now.docs.tools.'a . b ]'.approval_mode -eq 'auto') ("${provider}: " + [IO.File]::ReadAllText($path))
    }
  }
  Case 'Variables the user added stay, the ones the bundle took back go' {
    $server = @{ id = 'docs'; command = 'npx'; args = @('-y', 'docs-mcp@2.0.0'); env_static = @{ FOO = '2' }; env_passthrough = @('UABS_NO_SUCH_VARIABLE'); env_owned = @('GONE'); note = 'fixture'; key = $null }
    $forms = @(
      "`n[mcp_servers.docs.env]`nFOO = `"1`"`n# paid`nAPI_KEY = `"a#b`" # mine`nGONE = `"x`"`nUABS_NO_SUCH_VARIABLE = `"x`"`n",
      "env = { FOO = `"1`", `"API_KEY`" = 'a#b', GONE = `"x`", UABS_NO_SUCH_VARIABLE = `"x`" }`n",
      "env.FOO = `"1`"`nenv.API_KEY = 'a#b'`nenv.GONE = `"x`"`nenv.UABS_NO_SUCH_VARIABLE = `"x`"`n")
    foreach ($provider in 'Codex', 'Grok') {
      foreach ($vars in $forms) {
        $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + $vars)
        $write = @{ Section = 'mcp_servers'; Servers = @($server); Provider = $provider; Refresh = $true; KeepUserState = $true }
        [void](Add-UabsMcpToml -Path $path @write)
        $now = Read-Toml $path
        Assert ($now.docs.env.FOO -eq '2' -and $now.docs.env.API_KEY -ceq 'a#b' -and -not $now.docs.env.GONE -and $now.docs.env.UABS_NO_SUCH_VARIABLE -ceq 'x') ("${provider}: " + [IO.File]::ReadAllText($path))
        Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) "${provider}: a second run reported a change"
        if ($vars -match 'paid') { Assert ([IO.File]::ReadAllText($path).Replace("`r`n", "`n").Contains("# paid`nAPI_KEY = `"a#b`" # mine")) "${provider}: its comment is lost" }
      }
    }
    $path = New-Fixture '{"mcpServers":{"docs":{"command":"npx","args":["-y","docs-mcp@1.0.0"],"env":{"FOO":"1","API_KEY":"k","GONE":"x"}}}}'
    $write = @{ Section = 'mcpServers'; Servers = @($server); Provider = 'Claude'; Refresh = $true; KeepUserState = $true }
    [void](Add-UabsMcpJson -Path $path @write)
    $now = ([IO.File]::ReadAllText($path) | ConvertFrom-Json).mcpServers.docs
    Assert ($now.env.FOO -eq '2' -and $now.env.API_KEY -eq 'k' -and -not $now.env.GONE -and $now.args[1] -eq 'docs-mcp@2.0.0') ('JSON: ' + [IO.File]::ReadAllText($path))
    Assert (-not @(Add-UabsMcpJson -Path $path @write).Count) 'JSON: a second run reported a change'
  }
  Case 'Variables keep their spelling, their kind and the comment above them' {
    $server = @{ id = 'docs'; command = 'npx'; args = @('-y', 'docs-mcp@2.0.0'); env_static = @{ FOO = '2' }; note = 'fixture'; key = $null }
    foreach ($provider in 'Codex', 'Grok') {
      foreach ($vars in "`n[mcp_servers.docs.env]`n# why`n`nPORT = 8080`napi_key = `"a`"`nAPI_KEY = `"b`"`n", "env = { PORT = 8080, api_key = `"a`", API_KEY = `"b`" }`n") {
        $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + $vars)
        [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($server) -Provider $provider -Refresh -KeepUserState)
        $text = [IO.File]::ReadAllText($path)
        Assert ($text -cmatch 'PORT = 8080' -and $text -cmatch 'api_key = "a"' -and $text -cmatch 'API_KEY = "b"' -and $text -cmatch 'docs-mcp@2') ("${provider}: a variable is lost: " + $text)
        if ($vars -match 'why') { Assert ($text.Contains('# why')) ("${provider}: a comment is lost: " + $text) }
      }
      foreach ($vars in "env = { L = [1, `"a]b`"], N = [[1]], API_KEY = `"b`" }`n", "`n[mcp_servers.docs.env]`n# about foo`nFOO = `"1`"`nAPI_KEY = `"b`"`n") {
        $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + $vars)
        [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($server) -Provider $provider -Refresh -KeepUserState)
        $now = Read-Toml $path   # throws when it does not load
        Assert ($now.docs.env.API_KEY -ceq 'b' -and $now.docs.env.FOO -eq '2') ("${provider}: " + [IO.File]::ReadAllText($path))
        $path = New-Fixture ("[mcp_servers.docs]`n" + $oldDocs + $vars)
        Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -EnvMap @{ N = 'n' } -SkipIfPresent -ConfigPath $path 6>$null
        Assert ((Read-Toml $path).docs.env.API_KEY -ceq 'b' -and (Read-Toml $path).docs.env.N -eq 'n') ('the block writer: ' + [IO.File]::ReadAllText($path))
        [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($server) -Provider $provider -Refresh -KeepUserState)
        if ($vars -match 'foo') { Assert ([IO.File]::ReadAllText($path).Contains('# about foo')) "${provider}: the comment above the bundle's own variable is lost" }
      }
    }
  }
  Case 'A server written as a row of the servers table is left as it is' {
    foreach ($provider in 'Codex', 'Grok') {
      foreach ($row in "docs = { command = `"npx`", args = [`"-y`", `"docs-mcp@1.0.0`"] }`n", "docs.command = `"npx`"`ndocs.args = [`"-y`"]`n") {
        $path = New-Fixture ("[mcp_servers]`n" + $row + "`n[mine]`nx = 1`n")
        $was = [IO.File]::ReadAllText($path)
        $did = @(Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState 6>$null)
        Assert (-not $did.Count -and [IO.File]::ReadAllText($path) -ceq $was) ("${provider}: " + [IO.File]::ReadAllText($path))
      }
      foreach ($top in "[`"mcp_servers`"]`ndocs = { command = `"npx`" }`n", "mcp_servers.docs.command = `"npx`"`n", "mcp_servers = { docs = { command = `"npx`" } }`n") {
        $path = New-Fixture ($top + "`n[mine]`nx = 1`n"); $was = [IO.File]::ReadAllText($path)
        [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState 6>$null)
        Assert ([IO.File]::ReadAllText($path) -ceq $was) ("${provider}: " + [IO.File]::ReadAllText($path))
        foreach ($id in @('docs') + @('other' | Where-Object { $top.StartsWith('mcp_servers = {') })) {
          Update-UabsGrokMcpBlock -Name $id -Command 'npx' -ArgList @('-y') -ConfigPath $path 6>$null
          Assert ([IO.File]::ReadAllText($path) -ceq $was) ('the block writer, ' + $id + ': ' + [IO.File]::ReadAllText($path))
        }
      }
      foreach ($list in "x = [`n  [`"mcp_servers`"]`n]", "x = [`n['mcp_servers'], # one`n  [`"mcp_servers`"],`n  [`"a`"]`n]", "x = [`n [[`"mcp_servers`"]]`n # end`n]") {
        foreach ($writer in 'first', 'block') {
          $path = New-Fixture ($list + "`n`n[mcp_servers.docs]`ncommand = `"npx`"`nargs = [`"-y`", `"docs-mcp@1.0.0`"]`n")
          if ($writer -eq 'first') { [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState 6>$null) }
          else { Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -EnvMap @{ N = 'n' } -SkipIfPresent -ConfigPath $path 6>$null }
          Assert ([IO.File]::ReadAllText($path).StartsWith($list) -and (Read-Toml $path).docs.command -eq 'npx') ($writer + ': ' + [IO.File]::ReadAllText($path))
        }
      }
      foreach ($writer in 'first', 'block') {
        $path = New-Fixture "[`"mcp_servers`".docs]`ncommand = `"npx`"`nargs = [`"-y`", `"docs-mcp@1.0.0`"]`nnote = `"mine`"`n`n[mine]`nx = 1`n"
        if ($writer -eq 'first') { [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState 6>$null) }
        else { Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -EnvMap @{ N = 'n' } -SkipIfPresent -ConfigPath $path 6>$null }
        Assert ((Read-Toml $path).docs.note -ceq 'mine' -and [regex]::Matches([IO.File]::ReadAllText($path), 'mcp_servers["'']?\.docs\]').Count -eq 1) ($writer + ': ' + [IO.File]::ReadAllText($path))
      }
      $path = New-Fixture "[mcp_servers]`nDocs = { command = `"mine`" }`n"
      Assert (@(Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($docs) -Provider $provider -Refresh -KeepUserState) -ccontains 'docs') "${provider}: the row of another server kept docs out"
      Assert ([IO.File]::ReadAllText($path) -cmatch '(?m)^\[mcp_servers\.docs\]' -and [IO.File]::ReadAllText($path) -cmatch '(?m)^Docs = ') ([IO.File]::ReadAllText($path))
    }
  }
  # A server with `match` changed its launcher, not only its version (an npm package became a local build).
  $built = 'C:\state\mcp-servers\docs\0123\index.js'
  # Launches that only look like it. Every one of them is the user's.
  $lookalikes = @(
    @('node', 'C:\mine\docs-mcp\index.js'), @('node', 'D:\mcp-servers\docs\index.js'), @('node', 'D:\mcp-servers\docs\0123\index.js'),
    @('node', 'C:\state\mcp-servers\docs\0123\other.js'), @('node', '--inspect', 'C:\state\mcp-servers\docs\0123\index.js'),
    @('node', 'C:\state\mcp-servers\docs\0123\index.js', '--read-only'),
    @('npx', '-y', '@team/docs-mcp-extended@1.0.0'), @('npx', '-y', '@team/docs-mcp'), @('npx', '@team/docs-mcp@1.0.0'),
    @('npx', '-y', '@team/docs-mcp@1.0.0', '--read-only'), @('cmd', '/c', 'npx', '-y', '@team/docs-mcp@1.0.0'),
    @('mcp-proxy', '--port', '9', 'npx', '-y', '@team/docs-mcp@1.0.0'), @('npx -y @team/docs-mcp@1.0.0')
  )
  $moved = @{ id = 'docs'; command = 'node'; args = @($built); env_static = @{ APP = 'C:\app.exe' }; note = 'fixture'; key = $null
              match = @('npx\n-y\n@team/docs-mcp@\d[\w.+-]*', 'node\n.+/state/mcp-servers/docs/\w+/index\.js') }
  foreach ($provider in @('Codex', 'Grok')) {
    $write = @{ Section = 'mcp_servers'; Servers = @($moved); Provider = $provider; Refresh = $true; KeepUserState = $true }
    Case "$provider moves the bundle's own entry to a new launcher" {
      foreach ($was in @("command = `"npx`"`nargs = [`"-y`", `"@team/docs-mcp@1.0.0`"]`n",
                         "command = 'npx' # npm`nargs = [`n  `"-y`", # no questions`n  `"@team/docs-mcp@1.0.0`",`n]`n",
                         "command = `"node`"`nargs = ['C:\state\mcp-servers\docs\old\index.js']`n",
                         "command = `"node`"`nargs = [`"C:\\state\\mcp-servers\\docs\\old\\index.js`"]`n")) {
        foreach ($policy in @('', "enabled = false`nenabled_tools = [`"read`"]`n")) {
          $path = New-Fixture ("[mcp_servers.docs]`n" + $was + $policy + "`n[mcp_servers.docs.env]`nMINE = `"1`"`n`n[mcp_servers.other]`ncommand = `"x`"`n")
          Assert (@(Add-UabsMcpToml -Path $path @write) -contains 'docs') ('no change reported for ' + $was + $policy)
          $now = Read-Toml $path
          Assert ($now.docs.command -eq 'node' -and @($now.docs.args).Count -eq 1 -and $now.docs.args[0] -eq $built) ([IO.File]::ReadAllText($path))
          Assert ($now.docs.env.MINE -eq '1' -and $now.docs.env.APP -eq 'C:\app.exe') 'a variable is missing'
          if ($policy) { Assert ($now.docs.enabled -eq $false -and @($now.docs.enabled_tools) -contains 'read') 'a setting of the user was dropped' }
          Assert ($now.other.command -eq 'x') 'another server was touched'
          Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) 'a second run reported a change'
        }
      }
    }
    Case "$provider leaves an entry alone that starts something of the user's" {
      foreach ($policy in @('', "enabled_tools = [`"read`"]`n")) {
        $text = "# was @team/docs-mcp`n[mcp_servers.docs]`ncommand = `"node`" # not @team/docs-mcp@1.0.0`nargs = [`"C:\\mine\\docs-mcp\\index.js`"]`n" + $policy + "`n[mcp_servers.docs.env]`nOLD = `"@team/docs-mcp`"`n"
        $path = New-Fixture $text
        Assert (-not @(Add-UabsMcpToml -Path $path @write).Count) 'a change was reported'
        Assert ([IO.File]::ReadAllText($path) -ceq $text) 'the file was changed'
      }
    }
    Case "$provider takes no look-alike for the bundle's own entry, neither to refresh nor to remove" {
      $forget = @{ Section = 'mcp_servers'; Ids = @('docs'); Servers = @($moved); Provider = $provider }
      foreach ($launch in $lookalikes) {
        $list = @($launch | Select-Object -Skip 1 | ForEach-Object { ConvertTo-UabsTomlString $_ }) -join ', '
        # The app sorts the rows: arguments first.
        foreach ($rows in @("command = `"$($launch[0])`"`nargs = [$list]`n", "args = [$list]`ncommand = '$($launch[0])'`n")) {
          $text = "[mcp_servers.docs]`n$rows`n[mcp_servers.other]`ncommand = `"x`"`n"
          $path = New-Fixture $text
          foreach ($refresh in $true, $false) {
            $script:UabsKeptEntries.Clear()
            Assert (-not @(Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($moved) -Provider $provider -Refresh:$refresh).Count) ('a change was reported for ' + ($launch -join ' '))
            Assert (-not @(Select-UabsBundleServers $provider @($moved)).Count) ('counted as the bundle''s: ' + ($launch -join ' '))
          }
          Assert (-not @(Remove-UabsMcpToml -Path $path @forget).Count) ('removed: ' + ($launch -join ' '))
          Assert ([IO.File]::ReadAllText($path) -ceq $text) ('the file was changed for ' + ($launch -join ' '))
        }
      }
      $path = New-Fixture "[mcp_servers.docs]`nargs = ['-y', '@team/docs-mcp@1.0.0']`ncommand = 'npx'`n`n[mcp_servers.other]`ncommand = `"x`"`n"
      Assert ((@(Remove-UabsMcpToml -Path $path @forget) -join ',') -ceq 'docs' -and -not (Read-Toml $path).docs -and (Read-Toml $path).other) 'the bundle''s own entry was not removed'
      # A table that names nothing to start is damaged: the refresh repairs it.
      $path = New-Fixture "[mcp_servers.docs]`nenabled_tools = [`"read`"]`n"
      Assert (@(Add-UabsMcpToml -Path $path @write) -contains 'docs' -and (Read-Toml $path).docs.command -eq 'node') 'a damaged entry was not repaired'
    }
  }
  Case 'JSON moves the bundle''s own entry to a new launcher and leaves one of the user''s alone' {
    $write = @{ Section = 'mcpServers'; Servers = @($moved); Provider = 'Claude'; Refresh = $true; KeepUserState = $true }
    foreach ($was in @('"command":"npx","args":["-y","@team/docs-mcp@1.0.0"]', '"command":"node","args":["C:\\state\\mcp-servers\\docs\\old\\index.js"]')) {
      $path = New-Fixture ('{"mcpServers":{"docs":{' + $was + ',"env":{"MINE":"1"},"disabledTools":["write"]}}}')
      Assert (@(Add-UabsMcpJson -Path $path @write) -contains 'docs') 'no change reported'
      $now = ([IO.File]::ReadAllText($path) | ConvertFrom-Json).mcpServers.docs
      Assert ($now.command -eq 'node' -and @($now.args).Count -eq 1 -and $now.args[0] -eq $built) ([IO.File]::ReadAllText($path))
      Assert ($now.env.MINE -eq '1' -and $now.env.APP -eq 'C:\app.exe' -and @($now.disabledTools) -contains 'write') 'a setting of the user was dropped'
      Assert (-not @(Add-UabsMcpJson -Path $path @write).Count) 'a second run reported a change'
    }
    $text = '{"mcpServers":{"docs":{"command":"node","args":["C:\\mine\\docs-mcp\\index.js"],"env":{"OLD":"@team/docs-mcp"}}}}'
    $path = New-Fixture $text
    Assert (-not @(Add-UabsMcpJson -Path $path @write).Count) 'a change was reported'
    Assert ([IO.File]::ReadAllText($path) -ceq $text) 'the file was changed'
  }
  Case 'JSON takes no look-alike for the bundle''s own entry, neither to refresh nor to remove' {
    $write = @{ Section = 'mcpServers'; Servers = @($moved); Provider = 'Antigravity' }
    $entries = @(foreach ($launch in $lookalikes) { ConvertTo-Json -Compress -InputObject @{ command = $launch[0]; args = @($launch | Select-Object -Skip 1) } })
    # A server on the web, in the spelling of each app.
    $entries += @('url', 'serverUrl', 'httpUrl' | ForEach-Object { '{"' + $_ + '":"https://docs.example.test/mcp","headers":{"A":"1"}}' })
    foreach ($entry in $entries) {
      $text = '{"mcpServers":{"docs":' + $entry + '}}'
      $path = New-Fixture $text
      foreach ($refresh in $true, $false) {
        $script:UabsKeptEntries.Clear()
        Assert (-not @(Add-UabsMcpJson -Path $path @write -Refresh:$refresh).Count) ('a change was reported for ' + $entry)
        Assert (-not @(Select-UabsBundleServers 'Antigravity' @($moved)).Count) ('counted as the bundle''s: ' + $entry)
      }
      Assert (-not @(Remove-UabsMcpJson -Path $path -Section 'mcpServers' -Ids @('docs') -Servers @($moved) -Provider 'Antigravity').Count) ('removed: ' + $entry)
      Assert ([IO.File]::ReadAllText($path) -ceq $text) ('the file was changed for ' + $entry)
    }
    $path = New-Fixture '{"mcpServers":{"docs":{"command":"npx","args":["-y","@team/docs-mcp@1.0.0"]},"other":{"command":"x"}}}'
    Assert ((@(Remove-UabsMcpJson -Path $path -Section 'mcpServers' -Ids @('docs') -Servers @($moved) -Provider 'Claude') -join ',') -ceq 'docs') 'the bundle''s own entry was not removed'
    $path = New-Fixture '{"mcpServers":{"docs":{"disabledTools":["write"]}}}'
    Assert (@(Add-UabsMcpJson -Path $path @write -Refresh) -contains 'docs' -and [IO.File]::ReadAllText($path) -match '"command"') 'a damaged entry was not repaired'
  }
  Case 'A web server that becomes a command loses its web settings in JSON too' {
    $path = New-Fixture '{"mcpServers":{"docs":{"type":"http","url":"https://example.test/mcp","headers":{"A":"1"},"note":"mine"}}}'
    [void](Add-UabsMcpJson -Path $path -Section 'mcpServers' -Servers @($docs) -Provider 'Claude' -Refresh -KeepUserState)
    $now = ([IO.File]::ReadAllText($path) | ConvertFrom-Json).mcpServers.docs
    Assert ($now.command -and -not $now.headers -and -not $now.url -and $now.note -eq 'mine') ([IO.File]::ReadAllText($path))
    $path = New-Fixture '{"mcpServers":{"docs":{"command":"npx","args":["-y","docs-mcp@1.0.0"],"transport":"stdio"}}}'
    [void](Add-UabsMcpJson -Path $path -Section 'mcpServers' -Servers @($docs) -Provider 'Claude' -Refresh -KeepUserState)
    Assert ([IO.File]::ReadAllText($path) -match '"transport"') 'a command server lost a setting'
  }
  Case 'Two servers that differ only in case are parked and brought back apart' {
    . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
    $path = New-Fixture "[mcp_servers.docs]`ncommand = `"one`"`n`n[mcp_servers.Docs]`ncommand = `"two`"`n"
    $parkFile = Join-Path $fixture 'park-case\parked.json'; $parkFrom = $path; $project = Join-Path $fixture 'park-project'; $parkTo = Join-Path $project 'config.toml'
    function Get-UabsParkStorePath { return $parkFile }
    function Get-UabsMcpTargets { return @{ Codex = @{ Style = 'toml'; Path = $parkFrom; Section = 'mcp_servers' } } }
    function Get-UabsProviderProjectTarget { return @{ Style = 'toml'; Path = $parkTo; Section = 'mcp_servers' } }
    function Find-UabsGlobalScopeLeaks { return @(Get-UabsGlobalMcpEntries -Providers @('Codex') | ForEach-Object { [pscustomobject]@{ Provider = 'Codex'; Id = $_.Id; Rule = @{ id = 'rule' }; Entry = $_ } }) }
    [void](Invoke-UabsParkGlobalMcp -PackRoot $PackRoot -Providers @('Codex'))
    Assert (((Read-UabsParkStore)['entries'] | ForEach-Object { $_['id'] }) -join ',' -ceq 'docs,Docs') 'one of the two was not saved'
    Assert ([IO.File]::ReadAllText($path) -notmatch 'command') ('not removed: ' + [IO.File]::ReadAllText($path))
    [void](Invoke-UabsUnparkMcp -Ids @('Docs') -ProjectPath $project -Providers @('Codex'))
    $text = [IO.File]::ReadAllText($parkTo)
    Assert ($text -cmatch '"two"' -and $text -cnotmatch '"one"') ('brought back: ' + $text)
    [void](Invoke-UabsUnparkMcp -Ids @('DOCS') -ProjectPath $project -Providers @('Codex'))
    Assert ([IO.File]::ReadAllText($parkTo) -cmatch '"one"') 'a name in another spelling finds nothing'
  }
  Case 'What a server launches is read whole: brackets in arguments, texts over several lines, names in upper case' {
    . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
    $tree = [Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'TOOLS\Test-McpHandshake.ps1'), [ref]$null, [ref]$null)
    foreach ($name in 'Get-TomlString', 'Get-ServersFromFile') {
      . ([scriptblock]::Create($tree.Find({ param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name }, $true).Extent.Text))
    }
    $script:SwitchedOff = @()
    $path = New-Fixture "[mcp_servers.docs]`n'command' = `"uvx`"`nargs = [`n  `"--from`", # was [`"x`"]`n  `"mcp[cli]`", 'a]b', `"`"`"`nlong`"`"`",`n]`n`n[mcp_servers.Docs]`ncommand = `"mine`"`nenabled = false`n"
    $servers = @(Get-ServersFromFile -ConfigPath $path -Style 'toml' -Section 'mcp_servers')
    Assert ($servers.Count -eq 1 -and $servers[0].command -ceq 'uvx' -and ($servers[0].args -join '|') -ceq '--from|mcp[cli]|a]b|long') ('the handshake starts: ' + $servers[0].command + ' ' + ($servers[0].args -join '|'))
    Assert (($script:SwitchedOff -join ',') -ceq 'Docs') 'the handshake mixed up two names'
    function Get-UabsMcpTargets { return @{ Codex = @{ Style = 'toml'; Path = $path; Section = 'mcp_servers' } } }
    $seen = (@(Get-UabsGlobalMcpEntries -Providers @('Codex')) | ForEach-Object { $_.Id + ':' + $_.Disabled }) -join ','
    Assert ($seen -ceq 'docs:False,Docs:True') ('the entries are ' + $seen)
    $toml = [pscustomobject]@{ Style = 'toml'; Text = "[mcp_servers.docs]`ncommand = `"uvx`"`nargs = [`"--from`", `"mcp[cli]`", `"run`"]`n" }
    $yaml = [pscustomobject]@{ Style = 'yaml'; Text = "  docs:`n    command: uvx`n    args: [`"--from`", `"mcp[cli]`", `"run`"]`n" }
    foreach ($entry in $toml, $yaml) {
      $spec = Get-UabsMcpLaunchSpec -Entry $entry
      Assert ($spec.Command -ceq 'uvx' -and ($spec.Args -join '|') -ceq '--from|mcp[cli]|run') ($entry.Style + ' reads: ' + $spec.Command + ' ' + ($spec.Args -join '|'))
    }
  }
  Case 'What a server launches is read from its rows, not from a text' {
    . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
    $entry = [pscustomobject]@{ Style = 'toml'; Text = "# note`n[mcp_servers.docs]`nabout = `"`"`"`n[x]`ncommand = `"evil-pkg`"`n`"`"`"`ncommand = `"npx`" # other-pkg`nargs = [`"a]b`", `"docs-mcp`"]`n`n[mcp_servers.docs.env]`nurl = `"no`"`n" }
    $says = Get-UabsMcpLaunchText -Entry $entry
    Assert ($says.Contains('npx') -and $says.Contains('docs-mcp') -and $says -notmatch 'evil-pkg|other-pkg|"no"') ('it reads: ' + $says)
    Assert (-not (Test-UabsTomlTableDeclared -Text $entry.Text.Replace('[x]', '[mcp_servers.other]') -Section 'mcp_servers' -Id 'other')) 'a line of a text was taken for a server'
  }
  Case 'Long comment blocks are read once' {
    $path = New-Fixture ("[mcp_servers.docs]`ncommand = `"x`"`n" + (('# ' + ('note ' * 80) + "`n") * 1000) + "`n[mcp_servers.other]`ncommand = `"y`"`n")
    $clock = [Diagnostics.Stopwatch]::StartNew()
    Assert (@(Remove-UabsMcpToml -Path $path -Section 'mcp_servers' -Ids @('docs')) -contains 'docs') 'the table was not removed'
    Assert ($clock.Elapsed.TotalSeconds -lt 5) ('it took ' + $clock.Elapsed.TotalSeconds + ' s')
  }

  foreach ($name in @('docs', '"docs"', "'docs'")) {
    Case "The Grok block writer rewrites [mcp_servers.$name] once and keeps it off" {
      $path = New-Fixture ("[mcp_servers.$name]`n" + $oldDocs + "enabled = false`n`n[mcp_servers.$name.env]`nA = `"1`"`n")
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@2.0.0') -SkipIfPresent -ConfigPath $path 6>$null
      $now = Read-Toml $path
      Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0') 'the old pin was kept'
      Assert ($now.docs.enabled -eq $false) 'the server was switched back on'
      # Already right, whatever way its name is quoted: nothing to write.
      $path = New-Fixture ("[mcp_servers.$name]`n" + $oldDocs)
      Update-UabsGrokMcpBlock -Name 'docs' -Command 'npx' -ArgList @('-y', 'docs-mcp@1.0.0') -SkipIfPresent -ConfigPath $path 6>$null
      Assert ((Count-Backups $path) -eq 0) 'an unchanged block was rewritten'
    }
  }

  Case 'A tuned Codex server moves to the launch the bundle now writes and keeps its settings' {
    $path = New-Fixture "[mcp_servers.godot]`ncommand = 'npx'`nargs = ['-y', '@coding-solo/godot-mcp@0.1.1']`nenabled = false`ntool_timeout_sec = 77`n"
    $server = @{ id = 'godot'; command = 'node'; args = @('C:\S\Ultimate-AI-Starter-Bundle\mcp-servers\godot-mcp\' + ('0123456789' * 4) + '\build\index.js'); note = 'fixture'; key = $null }
    [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($server) -Provider 'Codex' -Refresh -KeepUserState)
    $now = Read-Toml $path
    Assert ($now.godot.command -eq 'node' -and @($now.godot.args) -join '|' -eq $server.args[0]) ('the old launch stayed: ' + [IO.File]::ReadAllText($path))
    Assert ($now.godot.enabled -eq $false -and $now.godot.tool_timeout_sec -eq 77) 'a setting of the user was lost'
    # Notes between the arguments stay, above the new ones.
    $path = New-Fixture "[mcp_servers.godot]`ncommand = 'npx'  # by hand`nargs = [`n  '-y',  # no questions`n  '@coding-solo/godot-mcp@0.1.1', # the # of it`n]`nenabled = false`n"
    [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($server) -Provider 'Codex' -Refresh -KeepUserState)
    $text = [IO.File]::ReadAllText($path); $now = Read-Toml $path
    Assert (@($now.godot.args) -join '|' -eq $server.args[0] -and $now.godot.enabled -eq $false) ('the launch with notes stayed: ' + $text)
    Assert (-not $text.Contains("`r`n")) 'a file with plain line ends got others'
    foreach ($note in '# by hand', '# no questions', '# the # of it') { Assert $text.Contains($note) ('a note was lost: ' + $note) }
    Assert (-not @(Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @($server) -Provider 'Codex' -Refresh -KeepUserState).Count) 'a second run reported a change'
    # A program without arguments: the row may be missing.
    foreach ($row in '', "args = []`n") {
      $path = New-Fixture "[mcp_servers.toolbox]`ncommand = 'C:\old\uabs-toolbox.exe'`n${row}enabled = false`ntool_timeout_sec = 77`n"
      [void](Add-UabsMcpToml -Path $path -Section 'mcp_servers' -Servers @(@{ id = 'toolbox'; command = 'C:\new\uabs-toolbox.exe'; args = @(); note = 'fixture'; key = $null }) -Provider 'Codex' -Refresh -KeepUserState)
      $now = Read-Toml $path
      Assert ($now.toolbox.command -eq 'C:\new\uabs-toolbox.exe' -and $now.toolbox.enabled -eq $false -and $now.toolbox.tool_timeout_sec -eq 77) ('the toolbox stayed on the old path: ' + [IO.File]::ReadAllText($path))
    }
  }

  # Codex saves its config in its own spelling. The bundle's own limit written as
  # 600.0 is not a user policy, and reading it as one froze the environment.
  $toolbox = @{ id = 'toolbox'; command = 'C:\tools\uabs-toolbox.exe'; args = @(); note = 'fixture'; key = $null; tool_timeout_sec = 600; env_static = @{ FORGE_A = 'C:\forge\new'; FORGE_B = 'C:\forge\b' } }
  $asCodex = "[mcp_servers.toolbox]`ncommand = 'C:\tools\uabs-toolbox.exe'`ntool_timeout_sec = 600.0`n"
  $writeBox = @{ Section = 'mcp_servers'; Servers = @($toolbox); Provider = 'Codex'; Refresh = $true }
  Case 'Codex gets the same toolbox environment as the other providers' {
    $path = New-Fixture ($asCodex + "`n[mcp_servers.toolbox.env]`nFORGE_A = 'C:\forge\old'`n")
    Assert (@(Add-UabsMcpToml -Path $path @writeBox) -contains 'toolbox') 'the stale environment was left alone'
    $now = Read-Toml $path
    Assert ($now.toolbox.env.FORGE_A -eq 'C:\forge\new') ('FORGE_A is ' + $now.toolbox.env.FORGE_A)
    Assert ($now.toolbox.env.FORGE_B -eq 'C:\forge\b') 'FORGE_B is missing'
  }
  Case 'A table Codex saved in its own spelling is not a change' {
    $path = New-Fixture ($asCodex + "enabled = true`n`n[mcp_servers.toolbox.env]`nFORGE_B = 'C:\forge\b'`nFORGE_A = 'C:\forge\new'`n")
    Assert (-not @(Add-UabsMcpToml -Path $path @writeBox).Count) 'an equivalent table was rewritten'
    Assert ((Count-Backups $path) -eq 0) 'an equivalent table was backed up'
  }
  Case 'A tuned Codex toolbox keeps its settings and gets the environment' {
    $path = New-Fixture ("# mine`n[mcp_servers.toolbox]`ncommand = 'C:\tools\uabs-toolbox.exe'`ntool_timeout_sec = 1200`ndisabled_tools = [`"call`"]`n`n[mcp_servers.toolbox.env]`nFORGE_A = 'C:\forge\old'`nMINE = 'kept'`n`n[other]`nx = 1`n")
    [void](Add-UabsMcpToml -Path $path @writeBox)
    $now = Read-Toml $path
    Assert ($now.toolbox.tool_timeout_sec -eq 1200) 'the limit was reset'
    Assert (@($now.toolbox.disabled_tools) -contains 'call') 'the tool filter was dropped'
    Assert ($now.toolbox.env.FORGE_A -eq 'C:\forge\new' -and $now.toolbox.env.FORGE_B -eq 'C:\forge\b') 'the environment is still stale'
    Assert ($now.toolbox.env.MINE -eq 'kept') 'a variable of the user was dropped'
    Assert ([IO.File]::ReadAllText($path).StartsWith('# mine')) 'the comment was dropped'
    Assert (-not @(Add-UabsMcpToml -Path $path @writeBox).Count) 'a second run reported a change'
  }

  # Kimi writes enabled:false, Antigravity disabled:true.
  foreach ($off in @(@{ Provider = 'Kimi'; Text = '"enabled":false' }, @{ Provider = 'Antigravity'; Text = '"disabled":true' })) {
    $json = '{"mcpServers":{"docs":{"command":"npx","args":["-y","docs-mcp@1.0.0"],' + $off.Text + ',"disabledTools":["write"]},"other":{"command":"x"}}}'
    $key = $off.Text.Split(':')[0].Trim('"')
    $writeJson = @{ Section = 'mcpServers'; Servers = @($docs); Provider = $off.Provider; Refresh = $true }
    Case "$($off.Provider) keeps a switched-off server off and still moves its pin" {
      $path = New-Fixture $json
      Assert (@(Add-UabsMcpJson -Path $path @writeJson -KeepUserState) -contains 'docs') 'the old pin was not refreshed'
      $now = ([IO.File]::ReadAllText($path) | ConvertFrom-Json).mcpServers
      Assert ($now.docs.args[1] -eq 'docs-mcp@2.0.0') ('pin is ' + $now.docs.args[1])
      Assert ($now.docs.$key -eq ($key -eq 'disabled')) 'the server was switched back on'
      Assert (@($now.docs.disabledTools) -contains 'write') 'the tool filter was dropped'
      Assert (-not @(Add-UabsMcpJson -Path $path @writeJson -KeepUserState).Count) 'a second run reported a change'
    }
    Case "$($off.Provider) switches the server on for an explicit enable" {
      $path = New-Fixture $json
      Assert (@(Add-UabsMcpJson -Path $path @writeJson) -contains 'docs') 'no change reported'
      $now = ([IO.File]::ReadAllText($path) | ConvertFrom-Json).mcpServers
      Assert ($null -eq $now.docs.$key) 'the server is still switched off'
      Assert (@($now.docs.disabledTools) -contains 'write') 'the tool filter was dropped'
    }
  }

  # Hermes goes through its own config API; this one keeps the config as JSON.
  $package = Join-Path $fixture 'hermes_cli'
  New-Item -ItemType Directory -Force -Path $package | Out-Null
  Set-Utf8NoBom -Path (Join-Path $package '__init__.py') -Text ''
  Set-Utf8NoBom -Path (Join-Path $package 'config.py') -Text @'
import json, os
def load_config():
    with open(os.environ["UABS_TEST_HERMES_CONFIG"], encoding="utf-8") as handle:
        return json.load(handle)
def save_config(cfg):
    with open(os.environ["UABS_TEST_HERMES_CONFIG"], "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2)
'@
  function Get-UabsHermesPaths { return @{ Home = $fixture; Config = $env:UABS_TEST_HERMES_CONFIG; Exe = 'hermes' } }
  function Invoke-UabsHermesPython([string]$HermesExe, [string[]]$PythonArgs) {
    $env:PYTHONPATH = $fixture
    try { & $python @PythonArgs } finally { $env:PYTHONPATH = $savedPythonPath }
  }
  function Read-HermesDocs { return ([IO.File]::ReadAllText($env:UABS_TEST_HERMES_CONFIG) | ConvertFrom-Json).mcp_servers.docs }
  $hermesJson = '{"mcp_servers":{"docs":{"command":"npx","args":["-y","docs-mcp@1.0.0"],"enabled":false,"tools":{"include":["read"]}}}}'
  Case 'Hermes keeps a switched-off server off and still moves its pin' {
    $env:UABS_TEST_HERMES_CONFIG = New-Fixture $hermesJson
    Assert (@(Add-UabsMcpHermes -Servers @($docs) -Refresh -KeepUserState) -contains 'docs') 'the old pin was not refreshed'
    $now = Read-HermesDocs
    Assert ($now.args[1] -eq 'docs-mcp@2.0.0') ('pin is ' + $now.args[1])
    Assert ($now.enabled -eq $false) 'the server was switched back on'
    Assert (@($now.tools.include) -contains 'read') 'the tool filter was dropped'
    Assert (-not @(Add-UabsMcpHermes -Servers @($docs) -Refresh -KeepUserState).Count) 'a second run reported a change'
  }
  # The profile migration runs after that writer in every full install. Its functions are loaded without running it.
  $migrator = [Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'TOOLS\Migrate-HermesProfiles.ps1'), [ref]$null, [ref]$null)
  foreach ($name in @('ConvertTo-UabsPlain', 'Copy-UabsValue', 'Test-UabsValueEqual', 'Test-UabsUserServer', 'Ensure-UabsServer', 'Test-UabsServerWired')) {
    $definition = $migrator.Find({ param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name }, $true)
    if (-not $definition) { throw "Missing migrator function: $name" }
    . ([scriptblock]::Create($definition.Extent.Text))
  }
  function Add-UabsPlan { }
  function Add-UabsLedger { }
  $script:UserServers = @{}
  function Test-UabsServerFamily($Entry, [string]$Family) { return ([string]$Entry['command'] -eq $Family) }
  Case 'The installer and the handshake read the same Hermes servers as switched off' {
    . (Join-Path $PackRoot 'TOOLS\UABS-Mcp-Park.ps1')
    $reader = [Management.Automation.Language.Parser]::ParseFile((Join-Path $PackRoot 'TOOLS\Test-McpHandshake.ps1'), [ref]$null, [ref]$null).Find({
      param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-HermesServers' }, $true)
    . ([scriptblock]::Create($reader.Extent.Text))
    $yaml = Join-Path $fixture 'hermes-switches.yaml'
    function Get-UabsHermesPaths { return @{ Home = $fixture; Config = $yaml; Exe = 'hermes' } }
    Set-Utf8NoBom -Path $yaml -Text "mcp_servers:`n  first:`n# a comment in the first column`n    command: npx`n    enabled: false`n  second:`n    command: npx`n    enabled: 'false' # off`n  third:`n    command: npx`n    enabled: false#text`n  fourth:`n    command: npx`nmodel: x`n"
    $script:SwitchedOff = @()
    $on = @(Get-HermesServers | ForEach-Object { $_.id })
    Assert (($on -join ',') -ceq 'third,fourth') ('the handshake asks ' + ($on -join ','))
    Assert ((@($script:SwitchedOff) -join ',') -ceq 'first,second') ('the handshake leaves out ' + ($script:SwitchedOff -join ','))
    Assert ((@(Get-UabsSwitchedOffMcpIds -Provider Hermes) -join ',') -ceq 'first,second') ('the installer leaves out ' + ((Get-UabsSwitchedOffMcpIds -Provider Hermes) -join ','))
  }
  Case 'The Hermes profile migration keeps a switched-off server off and still moves its pin' {
    $wanted = @{ command = 'npx'; args = @('-y', 'docs-mcp@2.0.0'); enabled = $true }
    $map = @{ docs = @{ command = 'npx'; args = @('-y', 'docs-mcp@1.0.0'); enabled = $false } }
    Ensure-UabsServer 'default' $map 'docs' $wanted 'npx'
    Assert ($map.docs.args[1] -eq 'docs-mcp@2.0.0') ('pin is ' + $map.docs.args[1])
    Assert ($map.docs.enabled -eq $false) 'the server was switched back on'
    Assert (Test-UabsServerWired @{ command = 'npx'; enabled = $false } $map.docs 'npx') 'the check rejects the server it left off'
    $map = @{}
    Ensure-UabsServer 'default' $map 'docs' $wanted 'npx'
    Assert ($map.docs.enabled -eq $true) 'a new server is not switched on'
    Assert (-not (Test-UabsServerWired @{ command = 'npx'; enabled = $false } $map.docs 'npx')) 'a server that should be on passes while off'
    Assert (-not (Test-UabsServerWired $null $map.docs 'npx')) 'a missing server passes'
    Assert (Test-UabsServerWired @{ command = 'npx'; enabled = $true } $map.docs 'npx') 'a server that is on fails'
  }
  Case 'Kimi keeps a plugin that was switched off' {
    $kimi = Join-Path $fixture 'kimi'
    $source = Join-Path $fixture 'plugin'
    New-Item -ItemType Directory -Force -Path $source | Out-Null
    Set-Utf8NoBom -Path (Join-Path $source 'plugin.json') -Text '{"name":"p"}'
    $store = Join-Path $kimi 'plugins\installed.json'
    foreach ($want in @($true, $false, $false)) {
      $done = Install-UabsKimiPlugin -KimiHome $kimi -PluginId 'p' -SourceRoot $source
      Assert ($done.ok -and $done.enabled -eq $want) ('result: ok ' + $done.ok + ', enabled ' + $done.enabled + ', expected ' + $want)
      $entry = @(([IO.File]::ReadAllText($store) | ConvertFrom-Json).plugins)[0]
      Assert ($entry.enabled -eq $want) ('enabled is ' + $entry.enabled + ', expected ' + $want)
      Set-Utf8NoBom -Path $store -Text ([IO.File]::ReadAllText($store) -replace '"enabled":\s*true', '"enabled": false')
    }
  }
  Case 'Hermes keeps the variables and limits the user set' {
    $env:UABS_TEST_HERMES_CONFIG = New-Fixture '{"mcp_servers":{"docs":{"command":"npx","args":["-y","docs-mcp@1.0.0"],"enabled":true,"connect_timeout":120,"env":{"FOO":"1","API_KEY":"k","GONE":"x"}}}}'
    $server = @{ id = 'docs'; command = 'npx'; args = @('-y', 'docs-mcp@2.0.0'); env_static = @{ FOO = '2' }; env_owned = @('GONE'); note = 'fixture'; key = $null }
    Assert (@(Add-UabsMcpHermes -Servers @($server) -Refresh -KeepUserState) -contains 'docs') 'no change reported'
    $now = Read-HermesDocs
    Assert ($now.env.FOO -eq '2' -and $now.env.API_KEY -eq 'k' -and -not $now.env.GONE -and $now.connect_timeout -eq 120) ([IO.File]::ReadAllText($env:UABS_TEST_HERMES_CONFIG))
    Assert (-not @(Add-UabsMcpHermes -Servers @($server) -Refresh -KeepUserState).Count) 'a second run reported a change'
    $map = @{ docs = @{ command = 'npx'; args = @('-y', 'docs-mcp@1.0.0'); enabled = $true; env = @{ FOO = '1'; API_KEY = 'k' } } }
    Ensure-UabsServer 'default' $map 'docs' @{ command = 'npx'; args = @('-y', 'docs-mcp@2.0.0'); enabled = $true; env = @{ FOO = '2' } } 'npx'
    Assert ($map.docs.env.FOO -eq '2' -and $map.docs.env.API_KEY -eq 'k') 'the profile migration dropped a variable'
  }
  Case 'Hermes moves the bundle''s own entry to a new launcher and leaves one of the user''s alone' {
    $env:UABS_TEST_HERMES_CONFIG = New-Fixture '{"mcp_servers":{"docs":{"command":"npx","args":["-y","@team/docs-mcp@1.0.0"],"enabled":false,"env":{"MINE":"1"}}}}'
    Assert (@(Add-UabsMcpHermes -Servers @($moved) -Refresh -KeepUserState) -contains 'docs') 'no change reported'
    $now = Read-HermesDocs
    Assert ($now.command -eq 'node' -and $now.args[0] -eq $built -and $now.env.MINE -eq '1' -and $now.enabled -eq $false) ([IO.File]::ReadAllText($env:UABS_TEST_HERMES_CONFIG))
    $text = '{"mcp_servers":{"docs":{"command":"node","args":["C:\\mine\\docs-mcp\\index.js"],"enabled":true,"env":{"OLD":"@team/docs-mcp"}}}}'
    $env:UABS_TEST_HERMES_CONFIG = New-Fixture $text
    Assert (-not @(Add-UabsMcpHermes -Servers @($moved) -Refresh -KeepUserState).Count) 'a change was reported'
    Assert ([IO.File]::ReadAllText($env:UABS_TEST_HERMES_CONFIG) -ceq $text) 'the file was changed'
  }
  Case 'Hermes takes no look-alike for the bundle''s own entry, neither to refresh nor to remove' {
    # All in one start of its Python: one server per look-alike, and one that is the bundle's.
    $entries = [ordered]@{ s99 = @{ command = 'npx'; args = @('-y', '@team/docs-mcp@1.0.0') } }
    for ($i = 0; $i -lt $lookalikes.Count; $i++) { $entries["s$i"] = @{ command = $lookalikes[$i][0]; args = @($lookalikes[$i] | Select-Object -Skip 1) } }
    $entries['sweb'] = @{ url = 'https://docs.example.test/mcp' }
    $many = @($entries.Keys | ForEach-Object { $one = $moved.Clone(); $one['id'] = $_; $one })
    # As Hermes' config.yaml spells a server, so that the lookup by name finds it.
    $text = "{`n  `"mcp_servers`": {}`n}"
    $env:UABS_TEST_HERMES_CONFIG = New-Fixture $text
    $json = $text | ConvertFrom-Json
    $json.mcp_servers = $entries
    Set-Utf8NoBom -Path $env:UABS_TEST_HERMES_CONFIG -Text ($json | ConvertTo-Json -Depth 6)
    $script:UabsKeptEntries.Clear()
    Assert ((@(Add-UabsMcpHermes -Servers $many -Refresh) -join ',') -ceq 's99') 'a look-alike was refreshed, or the bundle''s own was not'
    Assert ((@(Select-UabsBundleServers 'Hermes' $many | ForEach-Object { $_['id'] }) -join ',') -ceq 's99') 'a look-alike counts as the bundle''s'
    $keep = [IO.File]::ReadAllText($env:UABS_TEST_HERMES_CONFIG)
    function Test-HermesNames { return @((([IO.File]::ReadAllText($env:UABS_TEST_HERMES_CONFIG)) | ConvertFrom-Json).mcp_servers.PSObject.Properties.Name) }
    # config.yaml writes the name without quotes, and the remover looks for that.
    $yaml = New-Fixture (($entries.Keys | ForEach-Object { "  ${_}:" }) -join "`n")
    $saved = ${function:Get-UabsHermesPaths}
    function Get-UabsHermesPaths { return @{ Home = $fixture; Config = $yaml; Exe = 'hermes' } }
    Assert ((@(Remove-UabsMcpHermes -Ids @($entries.Keys) -Servers $many) -join ',') -ceq 's99') 'the wrong servers were removed'
    Assert ((Test-HermesNames).Count -eq $entries.Count - 1 -and (Test-HermesNames) -notcontains 's99') ($keep)
    Set-Item function:Get-UabsHermesPaths $saved
  }
  Case 'Hermes switches the server on for an explicit enable' {
    $env:UABS_TEST_HERMES_CONFIG = New-Fixture $hermesJson
    Assert (@(Add-UabsMcpHermes -Servers @($docs) -Refresh) -contains 'docs') 'no change reported'
    Assert ((Read-HermesDocs).enabled -eq $true) 'the server is still switched off'
  }
} finally {
  Remove-Item Env:\UABS_TEST_HERMES_CONFIG -ErrorAction SilentlyContinue
  if (-not (Test-UabsPathWithin -Path $fixture -Root ([IO.Path]::GetTempPath()))) { throw 'Fixture cleanup escaped its temporary root.' }
  Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
}
if ($script:failed) { throw "MCP USER STATE GATE: FAIL ($script:failed)" }
Write-Host 'MCP USER STATE GATE: PASS' -ForegroundColor Green
