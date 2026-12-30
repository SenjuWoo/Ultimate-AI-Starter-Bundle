# Run the hook installer against isolated homes, preserving personal handlers.
[CmdletBinding()]
param([string]$PackRoot)
$ErrorActionPreference = 'Stop'
if (-not $PackRoot) { $PackRoot = Split-Path -Parent $PSScriptRoot }
. (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1')
$python = Get-UabsPythonExecutable
if (-not $python) { throw 'Provider hook scope gate requires Python.' }
$powershell = (Get-Command powershell.exe -ErrorAction Stop).Source
$gitDirectory = Split-Path -Parent (Get-Command git.exe -ErrorAction Stop).Source
$installer = Join-Path $PackRoot 'TOOLS\Install-Completeness-Gate.ps1'
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('uabs-hook-scope-' + [guid]::NewGuid().ToString('N'))
$saved = @{}
foreach ($key in @('USERPROFILE','LOCALAPPDATA','APPDATA','CLAUDE_CONFIG_DIR','GROK_HOME','CODEX_HOME','KIMI_CODE_HOME','HERMES_HOME','ANTIGRAVITY_HOME','PATH','UABS_HOOK_TEST_PYTHON','PSModuleAnalysisCachePath')) {
    $saved[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}
function Assert($Condition, [string]$Message) { if (-not $Condition) { throw $Message } }
function Put([string]$Path, [string]$Text) {
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $Path))
    [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding $false))
}
function Run-Gate([string]$Provider, [switch]$Uninstall, [switch]$CheckOnly) {
    $arguments = @('-NoProfile','-ExecutionPolicy','Bypass','-File',$installer,'-PackRoot',$testPack,'-Providers',$Provider)
    if ($Uninstall) { $arguments += '-Uninstall' }
    if ($CheckOnly) { $arguments += '-CheckOnly' }
    $output = @(& $powershell @arguments 2>&1 | ForEach-Object { [string]$_ }) -join "`n"
    $script:lastGateOutput = $output
    Assert ($LASTEXITCODE -eq 0) ('Hook installer failed: ' + $output)
}
function Read-Commands($Document) {
    foreach ($evt in @('PreToolUse','Stop','SessionStart')) {
        foreach ($group in @($Document.hooks.$evt)) {
            foreach ($handler in @($group.hooks)) { if ($handler.command) { [string]$handler.command } }
        }
    }
}
# Another program saves the same hooks with the keys of every object sorted. That
# is no change: the next install must leave the file and its backups alone.
function ConvertTo-SortedKeys($Value) {
    if ($Value -is [Management.Automation.PSCustomObject]) {
        $sorted = [ordered]@{}
        foreach ($name in @($Value.PSObject.Properties.Name | Sort-Object)) { $sorted[$name] = ConvertTo-SortedKeys $Value.$name }
        return [pscustomobject]$sorted
    }
    if ($Value -is [array]) { return ,@($Value | ForEach-Object { ConvertTo-SortedKeys $_ }) }
    return $Value
}
function Assert-KeyOrderIsNoChange([string]$Provider, [string]$Path) {
    $document = [IO.File]::ReadAllText($Path) | ConvertFrom-Json
    $sorted = (ConvertTo-SortedKeys $document) | ConvertTo-Json -Depth 32
    Assert ($sorted -cne ($document | ConvertTo-Json -Depth 32)) 'Fixture error: the key order did not change.'
    Put $Path $sorted
    $folder = Split-Path -Parent $Path
    $backupsBefore = @(Get-ChildItem -LiteralPath $folder -Filter '*.before-retired-*.bak').Count
    Run-Gate $Provider
    Assert ([IO.File]::ReadAllText($Path) -ceq $sorted) ($Provider + ' hooks were rewritten although only the key order differed.')
    Assert (@(Get-ChildItem -LiteralPath $folder -Filter '*.before-retired-*.bak').Count -eq $backupsBefore) ($Provider + ' hooks were backed up although only the key order differed.')
}
try {
    $testPack = Join-Path $fixture 'pack'
    $common = (Join-Path $PackRoot 'TOOLS\UABS-Common.ps1').Replace("'", "''")
    # The production merge runs unchanged. Disable only persistent PATH repair;
    # Python is a full executable path captured before the environment is isolated, and the
    # Claude Code version is pinned: the real one on this PC must not decide the form.
    Put (Join-Path $testPack 'TOOLS\UABS-Common.ps1') (". '$common'`nfunction Repair-UabsHookShellPath { param([switch]`$CheckOnly) }`nfunction Get-UabsPythonExecutable { return `$env:UABS_HOOK_TEST_PYTHON }`nfunction Test-UabsClaudeDirectHooks { return `$false }`n")
    foreach ($name in @('completeness_gate.py','hermes_gateway_guard.py','pre_tool_hook.py','post_tool_hook.py','attribution_guard.py','shell_walk.py','kimi_wire.py','ponytail_auto.py','task_router_hook.py','agent_route_hook.py')) {
        $destination = Join-Path $testPack ('TOOLS\hooks\' + $name)
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $destination))
        [IO.File]::Copy((Join-Path $PackRoot ('TOOLS\hooks\' + $name)), $destination)
    }
    foreach ($name in @('task_route.py')) {
        [IO.File]::Copy((Join-Path $PackRoot ('TOOLS\' + $name)), (Join-Path $testPack ('TOOLS\' + $name)))
    }
    $env:USERPROFILE = Join-Path $fixture 'default user'
    $env:LOCALAPPDATA = Join-Path $fixture 'local'
    $env:APPDATA = Join-Path $fixture 'roaming'
    $env:CLAUDE_CONFIG_DIR = Join-Path $fixture 'custom Claude'
    $env:GROK_HOME = Join-Path $fixture 'custom Grok'
    $env:CODEX_HOME = Join-Path $fixture 'custom Codex'
    $env:KIMI_CODE_HOME = Join-Path $fixture 'custom Kimi'
    $env:HERMES_HOME = Join-Path $fixture 'custom Hermes'
    $env:ANTIGRAVITY_HOME = Join-Path $fixture 'custom Antigravity'
    $env:PATH = $gitDirectory + ';' + $env:SystemRoot + '\System32;' + $env:SystemRoot
    $env:UABS_HOOK_TEST_PYTHON = $python
    # With the profile faked, a child PowerShell cannot resolve its module cache and
    # analyses every installed module again: 30 s per start on a hosted runner, ten
    # starts here. Point it at the real cache of the account running the test.
    $env:PSModuleAnalysisCachePath = Join-Path $saved['LOCALAPPDATA'] 'Microsoft\Windows\PowerShell\ModuleAnalysisCache'
    # Cold PATH must still find Hermes' modern launcher without starting it.
    $modernHermes = Join-Path $env:LOCALAPPDATA 'hermes\bin\hermes.exe'
    Put $modernHermes ''
    $gateAst = [Management.Automation.Language.Parser]::ParseFile($installer,[ref]$null,[ref]$null)
    $resolver = $gateAst.Find({ param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-HermesExe' },$true)
    $resolvedHermes = & {
        function Get-UabsProviderPathDirectories { return @($env:SystemRoot + '\System32') }
        . ([scriptblock]::Create($resolver.Extent.Text))
        Get-HermesExe
    }
    Assert ($resolvedHermes -ceq $modernHermes) 'Hook setup missed the modern Hermes launcher on a cold PATH.'
    [IO.File]::Delete($modernHermes)
    $root = Join-Path $env:LOCALAPPDATA 'Ultimate-AI-Starter-Bundle\hooks'
    # A cold dry run must not create the hook directory or any provider config.
    Run-Gate Claude -CheckOnly
    Assert (-not (Test-Path -LiteralPath $root)) 'CheckOnly created installed prompt hooks.'
    $owned = '"python.exe" "' + (Join-Path $root 'completeness_gate.py') + '" --pre'
    $personal = '"python.exe" "C:\personal\completeness_gate.py" --pre'
    # What an older installer left: one PreToolUse entry per gate, plus Stop.
    $oldPre = @(foreach ($name in @('assumption_gate.py','rtk_safe_hook.py','hermes_gateway_guard.py')) {
        @{ matcher='Bash'; hooks=@(@{type='command';command=('"python.exe" "' + (Join-Path $root $name) + '" --pre');timeout=15}) }
    })
    $oldStop = @{ hooks=@(@{type='command';command=('"python.exe" "' + (Join-Path $root 'assumption_gate.py') + '" --stop');timeout=30}) }
    # The retired line-ending guard an older installer wired, and its installed copy.
    $oldPost = @{ matcher='Write'; hooks=@(@{type='command';command=('"python.exe" "' + (Join-Path $root 'eol_guard.py') + '" --post');timeout=15}) }
    foreach ($retired in @('eol_guard.py','assumption_gate.py','rtk_safe_hook.py')) { Put (Join-Path $root $retired) '# retired' }
    $initial = [ordered]@{ personal='keep'; hooks=[ordered]@{ PreToolUse=@(
        @{ matcher='Bash'; future='keep'; hooks=@(@{type='command';command=$owned}, @{type='command';command=$personal;future='keep'}) }
    ) + $oldPre; PostToolUse=@($oldPost); Stop=@($oldStop); SessionStart=@(@{hooks=@(@{type='command';command='personal-start.cmd'})}) } } | ConvertTo-Json -Depth 20
    $claude = Join-Path $env:CLAUDE_CONFIG_DIR 'settings.json'
    Put $claude $initial
    $defaultClaude = Join-Path $env:USERPROFILE '.claude\settings.json'
    Put $defaultClaude '{"personal":"default profile"}'
    $untouched = @{}
    foreach ($relative in @('.grok\hooks\ultimate-bundle.json','.codex\hooks\ultimate-bundle.json','.kimi-code\hooks\ultimate-bundle.json','.hermes\hooks\ultimate-bundle.json','.hermes\config.yaml')) {
        $path = Join-Path $env:USERPROFILE $relative
        $untouched[$path] = 'personal file containing completeness_gate.py'
        Put $path $untouched[$path]
    }
    Run-Gate Claude
    $doc = [IO.File]::ReadAllText($claude) | ConvertFrom-Json
    Assert ((@(Read-Commands $doc) -contains $personal)) 'Custom-home install removed a same-basename personal handler.'
    Assert (@(Read-Commands $doc | Where-Object { $_ -like ('*' + $root + '*') }).Count -eq 3) ('Custom Claude home did not receive the bundle hooks (1 PreToolUse dispatcher + 1 Stop gate + agent route): ' + $script:lastGateOutput)
    $bundlePre = @(foreach ($group in @($doc.hooks.PreToolUse)) { foreach ($h in @($group.hooks)) { if ([string]$h.command -like ('*' + $root + '*')) { [string]$h.command } } })
    Assert ($bundlePre.Count -eq 2 -and @($bundlePre | Where-Object { $_ -like '*pre_tool_hook.py" --pre' }).Count -eq 1 -and @($bundlePre | Where-Object { $_ -like '*agent_route_hook.py*' }).Count -eq 1) ('Upgrade left per-gate PreToolUse entries beside the dispatcher: ' + ($bundlePre -join ' | '))
    Assert (@(@($doc.hooks.Stop) | ForEach-Object { $_.hooks } | Where-Object { [string]$_.command -like ('*' + $root + '*') }).Count -eq 1) 'Upgrade duplicated or lost the Stop gate, or kept a retired one.'
    Assert (@(@($doc.hooks.PostToolUse) | ForEach-Object { $_.hooks } | Where-Object { [string]$_.command -like ('*' + $root + '*post_tool_hook.py" --post') }).Count -eq 1) 'The post-tool hook is missing or duplicated after install/upgrade.'
    Assert (@(@($doc.hooks.PostToolUse) | ForEach-Object { $_.hooks } | Where-Object { [string]$_.command -like '*eol_guard.py*' }).Count -eq 0) 'An upgrade kept the retired line-ending guard.'
    foreach ($retired in @('eol_guard.py','assumption_gate.py','rtk_safe_hook.py')) {
        $standIn = Join-Path $root $retired
        Assert ([IO.File]::ReadAllText($standIn) -like '# UABS-RETIRED-HOOK*' -and @([IO.File]::ReadAllLines($standIn)).Count -eq 1) ('An open chat would run or miss the retired script ' + $retired)
        Assert ([IO.File]::ReadAllText($claude) -notlike ('*' + $retired + '*')) ('An upgrade kept an entry of ' + $retired)
    }
    Assert ($doc.hooks.PreToolUse[0].future -eq 'keep' -and $doc.hooks.PreToolUse[0].hooks[0].future -eq 'keep' -and $doc.personal -eq 'keep') 'Custom sibling or group metadata was changed.'
    Assert ([IO.File]::ReadAllText($defaultClaude) -ceq '{"personal":"default profile"}') 'A custom-home install changed the default Claude profile.'
    # 9.1.0: the Ponytail prompt hook is wired only when Ponytail's mode is AUTO
    # (here no mode is chosen, so OFF); the task router is the one prompt hook.
    Assert ($doc.hooks.UserPromptSubmit.Count -eq 1) 'The selected Claude profile lacks its prompt hook (task router) or wired Ponytail outside AUTO.'
    foreach ($path in $untouched.Keys) { Assert ([IO.File]::ReadAllText($path) -ceq $untouched[$path]) ('An unselected provider file changed: ' + $path) }
    Assert-KeyOrderIsNoChange Claude $claude
    $beforeCheck = [IO.File]::ReadAllText($claude)
    Run-Gate Claude -CheckOnly
    Assert ([IO.File]::ReadAllText($claude) -ceq $beforeCheck) 'CheckOnly modified selected settings.'
    Run-Gate Claude -Uninstall
    $doc = [IO.File]::ReadAllText($claude) | ConvertFrom-Json
    Assert (@(Read-Commands $doc).Count -eq 2 -and @(Read-Commands $doc) -contains $personal) 'Selected uninstall removed personal handlers or retained bundle handlers.'
    Assert (-not $doc.hooks.UserPromptSubmit) 'Selected uninstall retained bundle prompt hooks.'
    Assert (@(@($doc.hooks.PostToolUse) | ForEach-Object { $_.hooks } | Where-Object { [string]$_.command -like '*post_tool_hook.py*' }).Count -eq 0) 'Selected uninstall retained the post-tool hook.'
    # A Claude Code that starts programs directly: the same upgrade from the shell
    # form writes `args` and one `if` rule per handler, once, and removes both forms.
    $directCommon = Join-Path $testPack 'TOOLS\UABS-Common.ps1'
    $shellCommon = [IO.File]::ReadAllText($directCommon)
    Put $directCommon ($shellCommon + "`nfunction Test-UabsClaudeDirectHooks { return `$true }`n")
    Put $claude $initial
    Run-Gate Claude
    $doc = [IO.File]::ReadAllText($claude) | ConvertFrom-Json
    $handlers = @(foreach ($event in $doc.hooks.PSObject.Properties) { foreach ($group in @($event.Value)) { foreach ($h in @($group.hooks)) {
        if ($h.PSObject.Properties['args']) { [pscustomobject]@{ event=$event.Name; matcher=[string]$group.matcher; rule=[string]$h.if; program=$h.command; script=(Split-Path -Leaf $h.args[0]) } } } } })
    Assert (@(Read-Commands $doc) -contains $personal -and @(Read-Commands $doc | Where-Object { $_ -like ('*' + $root + '*') }).Count -eq 0) 'The direct form left a shell-form entry behind or lost a personal hook.'
    Assert (@($handlers | Where-Object { $_.program -cne $python }).Count -eq 0) 'A direct hook does not start the shared Python.'
    foreach ($tool in @('Bash','PowerShell')) {
        $rules = @($handlers | Where-Object { $_.event -eq 'PreToolUse' -and $_.matcher -eq $tool })
        Assert ($rules.Count -ge 12 -and @($rules | Where-Object { $_.script -ne 'pre_tool_hook.py' -or $_.rule -notlike ($tool + '(*)') }).Count -eq 0) ('Wrong direct rules for ' + $tool)
        foreach ($need in @('git *','gh *','hermes *','curl *','bash *')) { Assert (@($rules | Where-Object { $_.rule -ceq "$tool($need)" }).Count -eq 1) ("Missing or repeated rule: $tool($need)") }
        Assert (@($handlers | Where-Object { $_.event -eq 'PostToolUse' -and $_.matcher -eq $tool -and $_.rule -ceq "$tool(git *)" }).Count -eq 1) 'The post-commit note is not wired once per shell tool.'
    }
    $stops = @($handlers | Where-Object { $_.event -eq 'Stop' })
    Assert ($stops.Count -eq 1 -and -not $stops[0].rule -and $stops[0].script -eq 'completeness_gate.py') 'The direct Stop gate is missing, doubled or carries a rule that Stop never evaluates.'
    Assert (@($handlers | Where-Object { $_.event -eq 'UserPromptSubmit' -and $_.script -eq 'task_router_hook.py' }).Count -eq 1) 'The prompt hook is not started directly.'
    Assert-KeyOrderIsNoChange Claude $claude
    # Back to an older Claude Code: the shell form replaces the direct one, nothing doubles.
    Put $directCommon $shellCommon
    Run-Gate Claude
    Assert ([IO.File]::ReadAllText($claude) -notlike '*"args"*') 'A downgrade kept direct entries an older Claude Code cannot start.'
    Put $directCommon ($shellCommon + "`nfunction Test-UabsClaudeDirectHooks { return `$true }`n")
    Run-Gate Claude
    Run-Gate Claude -Uninstall
    $doc = [IO.File]::ReadAllText($claude) | ConvertFrom-Json
    Assert (@(Read-Commands $doc).Count -eq 2 -and [IO.File]::ReadAllText($claude) -notlike '*"args"*') 'Uninstall kept direct bundle handlers or removed personal ones.'
    Put $directCommon $shellCommon

    Put $claude '{ "personal": "untouched selected profile" }'
    Run-Gate Claude -Uninstall
    Assert ([IO.File]::ReadAllText($claude) -ceq '{ "personal": "untouched selected profile" }') 'Uninstall rewrote a selected file without any bundle hooks.'
    foreach ($path in $untouched.Keys) { Assert ([IO.File]::ReadAllText($path) -ceq $untouched[$path]) ('Uninstall changed an unselected provider: ' + $path) }

    # An exact bundle-only legacy drop may be retired only after a byte-exact backup.
    $kimi = Join-Path $env:KIMI_CODE_HOME 'hooks\ultimate-bundle.json'
    $legacy = @{hooks=@{PreToolUse=@(@{hooks=@(@{type='command';command=$owned})})}} | ConvertTo-Json -Depth 12
    Put $kimi $legacy
    Run-Gate Kimi -Uninstall
    Assert (-not (Test-Path -LiteralPath $kimi)) 'The selected owned inert hook was not retired.'
    $backups = @(Get-ChildItem -LiteralPath (Split-Path -Parent $kimi) -Filter 'ultimate-bundle.json.before-retired-*.bak')
    Assert ($backups.Count -eq 1 -and [IO.File]::ReadAllText($backups[0].FullName) -ceq $legacy) 'The retired hook has no exact backup.'
    Put $kimi $initial
    Run-Gate Kimi -Uninstall
    Assert ([IO.File]::ReadAllText($kimi) -ceq $initial) 'A mixed or personal inert hook was deleted.'

    # Kimi's config.toml: other blocks keep every byte, a repeat writes nothing, and
    # uninstall gives the first file back. A stand-in plays `kimi doctor config`.
    # The provider search also reads the machine's own PATH; the real kimi must not decide here.
    [IO.File]::AppendAllText($directCommon, "`nfunction Get-UabsProviderPathDirectories { return @(`$env:PATH -split ';') }`n", (New-Object Text.UTF8Encoding $false))
    $kimiConfig = Join-Path $env:KIMI_CODE_HOME 'config.toml'
    $kimiOwn = "default_model = `"mine`"`r`n`r`n[[hooks]]`r`nevent = `"Stop`"`r`ncommand = 'node mine.mjs'"
    Put $kimiConfig $kimiOwn
    Run-Gate Kimi
    Assert ([IO.File]::ReadAllText($kimiConfig) -ceq $kimiOwn -and $script:lastGateOutput -like '*kimi command was not found*') 'Kimi hooks were wired, or skipped without a word, where no kimi can check the file.'
    $kimiShim = Join-Path $env:USERPROFILE '.local\bin\kimi.cmd'
    Put $kimiShim "@if not `"%1 %2`"==`"doctor config`" exit /b 9`r`n@findstr /c:REFUSE %3 >nul && exit /b 1`r`n@exit /b 0`r`n"
    $env:PATH = (Split-Path -Parent $kimiShim) + ';' + $env:PATH
    Run-Gate Kimi -CheckOnly
    Assert ([IO.File]::ReadAllText($kimiConfig) -ceq $kimiOwn -and $script:lastGateOutput -like '*would write*') 'CheckOnly changed the Kimi config or named no change.'
    Run-Gate Kimi
    $kimiText = [IO.File]::ReadAllText($kimiConfig)
    Assert ($kimiText.StartsWith($kimiOwn, [StringComparison]::Ordinal)) 'Kimi install changed settings that are not the bundle''s.'
    Assert ([regex]::Matches($kimiText, '(?m)^\[\[hooks\]\]').Count -eq 3 -and $kimiText -match 'pre_tool_hook\.py" --pre''' -and $kimiText -match 'completeness_gate\.py" --stop --kimi''' -and $kimiText -notmatch 'task_router') ('Kimi did not get exactly its two hooks: ' + $kimiText)
    Run-Gate Kimi
    Assert ([IO.File]::ReadAllText($kimiConfig) -ceq $kimiText -and @(Get-ChildItem -LiteralPath $env:KIMI_CODE_HOME -Filter 'config.toml.*.bak').Count -eq 1) 'A repeat Kimi install rewrote or backed up config.toml.'
    Run-Gate Kimi -Uninstall
    Assert ([IO.File]::ReadAllText($kimiConfig) -ceq $kimiOwn) 'Kimi uninstall did not restore config.toml.'
    Put $kimiConfig "REFUSE = 1`n"
    Run-Gate Kimi
    Assert ([IO.File]::ReadAllText($kimiConfig) -ceq "REFUSE = 1`n" -and $script:lastGateOutput -like '*Kimi hooks not wired*') 'A config Kimi refuses was replaced or not reported.'

    $grok = Join-Path $env:GROK_HOME 'hooks\ultimate-bundle.json'
    Put $grok $initial
    Run-Gate Grok
    $doc = [IO.File]::ReadAllText($grok) | ConvertFrom-Json
    Assert (@(Read-Commands $doc) -contains $personal -and $doc.personal -eq 'keep') 'Grok install overwrote personal hook content.'
    Assert-KeyOrderIsNoChange Grok $grok
    Run-Gate Grok -Uninstall
    $doc = [IO.File]::ReadAllText($grok) | ConvertFrom-Json
    Assert (@(Read-Commands $doc).Count -eq 2 -and @(Read-Commands $doc) -contains $personal) 'Grok uninstall deleted personal hook content.'

    $antigravity = Join-Path $env:ANTIGRAVITY_HOME 'hooks.json'
    Put $antigravity '{"personal":{"PreToolUse":[]}}'
    Run-Gate Antigravity
    Assert ([IO.File]::ReadAllText($antigravity) -like '*pre_tool_hook.py*') 'Antigravity did not receive the bundle hook.'
    Assert ((([IO.File]::ReadAllText($antigravity) | ConvertFrom-Json).'uabs-pre-tool'.PreToolUse[0].matcher) -ceq 'run_command') 'Antigravity starts the hook for file tools no gate looks at.'
    $agStop = @(([IO.File]::ReadAllText($antigravity) | ConvertFrom-Json).'uabs-stop'.Stop)
    Assert ($agStop.Count -eq 1 -and $agStop[0].command -like '*completeness_gate.py" --stop' -and -not $agStop[0].PSObject.Properties['hooks']) 'Antigravity did not get the Stop gate as one flat handler.'
    Assert-KeyOrderIsNoChange Antigravity $antigravity
    Run-Gate Antigravity -Uninstall
    Assert (@(([IO.File]::ReadAllText($antigravity) | ConvertFrom-Json).PSObject.Properties.Name) -join ',' -ceq 'personal') 'Antigravity uninstall kept a bundle entry or removed a personal one.'

    # Hermes must remove hooks through its own dependency runtime, as installation
    # already does. The user base Python may have no PyYAML installed.
    Put $modernHermes ''
    $wireFixture = Join-Path $testPack 'TOOLS\hooks\hermes_wire.py'
    [IO.File]::Copy((Join-Path $PackRoot 'TOOLS\hooks\hermes_wire.py'),$wireFixture)
    $vendorMarker = Join-Path $fixture 'vendor-runtime.jsonl'
    $vendorFailure = Join-Path $fixture 'vendor-failure.flag'
    $vendorShim = @'
function Resolve-UabsProviderExe { param([string]$Provider) if ($Provider -eq 'Hermes') { return '__HERMES__' }; return $null }
function Invoke-UabsHermesPython {
  param([string[]]$PythonArgs,[string]$HermesExe)
  $record = @{executable=$HermesExe;arguments=@($PythonArgs)} | ConvertTo-Json -Compress
  [IO.File]::AppendAllText('__MARKER__',$record + [Environment]::NewLine,(New-Object Text.UTF8Encoding $false))
  $global:LASTEXITCODE = $(if (Test-Path -LiteralPath '__FAILURE__') { 7 } else { 0 })
}
'@
    $vendorShim = $vendorShim.Replace('__HERMES__',$modernHermes.Replace("'","''")).Replace('__MARKER__',$vendorMarker.Replace("'","''")).Replace('__FAILURE__',$vendorFailure.Replace("'","''"))
    [IO.File]::AppendAllText((Join-Path $testPack 'TOOLS\UABS-Common.ps1'),$vendorShim,(New-Object Text.UTF8Encoding $false))
    Run-Gate Hermes -Uninstall
    Assert (Test-Path -LiteralPath $vendorMarker) 'Hermes uninstall bypassed the vendor dependency runtime.'
    $invocations = @([IO.File]::ReadAllLines($vendorMarker) | ForEach-Object { $_ | ConvertFrom-Json })
    Assert ($invocations.Count -eq 5) 'Hermes uninstall did not remove the two gates, the dispatcher and two prompt hooks.'
    Assert ($invocations[2].arguments[3] -like '*pre_tool_hook.py' -and $invocations[2].arguments -contains '--pre-only') 'Hermes uninstall left the PreToolUse dispatcher wired.'
    foreach ($invocation in @($invocations | Select-Object -First 3)) {
        Assert ($invocation.executable -ceq $modernHermes -and $invocation.arguments[0] -ceq $wireFixture -and $invocation.arguments[1] -ceq $modernHermes -and $invocation.arguments -contains '--remove') 'Hermes uninstall passed the wrong runtime or removal arguments.'
    }
    Put $vendorFailure 'fail'
    # Windows PowerShell 5.1 promotes a child's error record to a terminating
    # error while ErrorActionPreference is Stop, so the exit code never gets read.
    $failureEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $failureOutput = @(& $powershell -NoProfile -ExecutionPolicy Bypass -File $installer -PackRoot $testPack -Providers Hermes -Uninstall 2>&1 | ForEach-Object { [string]$_ }) -join "`n"
        $failureCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $failureEap }
    Assert ($failureCode -ne 0 -and $failureOutput -match 'Hermes hook removal failed') 'Hermes uninstall swallowed a vendor runtime failure.'
    # A printed PASS cannot hide an actual self-test failure; missing Python
    # cannot silently skip the required executable controls either.
    foreach ($failureKind in @('selftest','python')) {
        if ($failureKind -eq 'selftest') {
            Put (Join-Path $testPack 'TOOLS\hooks\completeness_gate.py') "print('PASS')`nraise SystemExit(7)`n"
        } else {
            [IO.File]::AppendAllText((Join-Path $testPack 'TOOLS\UABS-Common.ps1'), "`nfunction Get-UabsPythonExecutable { return `$null }`n")
        }
        $failureEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        try {
            $failureOutput = @(& $powershell -NoProfile -ExecutionPolicy Bypass -File $installer -PackRoot $testPack -Providers Hermes 2>&1 | ForEach-Object { [string]$_ }) -join "`n"
            $failureCode = $LASTEXITCODE
        } finally { $ErrorActionPreference = $failureEap }
        $expected = if ($failureKind -eq 'selftest') { 'self-test failed' } else { 'need a working Python' }
        Assert ($failureCode -ne 0 -and $failureOutput -match $expected) ('Required provider gate failure was swallowed: ' + $failureKind)
    }
    Write-Host 'PROVIDER HOOK SCOPE GATE: PASS'
} finally {
    foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key, $saved[$key], 'Process') }
    $full = [IO.Path]::GetFullPath($fixture)
    $temp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
    if ($full.StartsWith($temp, [StringComparison]::OrdinalIgnoreCase)) { Remove-Item -LiteralPath $full -Recurse -Force -ErrorAction SilentlyContinue }
}
