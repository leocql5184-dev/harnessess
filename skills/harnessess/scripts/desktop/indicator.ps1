param([ValidateSet('Enable','Resume','Disable','Status')][string]$Action = 'Enable')
$ErrorActionPreference = 'Stop'
$data = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.harnessess'
$app = Join-Path $data 'indicator-app'
$gate = Join-Path $data 'desktop-indicator.json'
$shortcut = Join-Path ([Environment]::GetFolderPath('Startup')) 'harnessess indicator.lnk'
$binary = Join-Path $app 'Indicator.exe'

function Set-IndicatorGate([bool]$Enabled) {
    $tempGate = Join-Path $data ([guid]::NewGuid().ToString() + '.tmp')
    [IO.File]::WriteAllText($tempGate, (@{'desktop-indicator'=$Enabled} | ConvertTo-Json -Compress))
    if ([IO.File]::Exists($gate)) {
        $backup = $tempGate + '.bak'
        [IO.File]::Replace($tempGate, $gate, $backup)
        [IO.File]::Delete($backup)
    }
    else { [IO.File]::Move($tempGate, $gate) }
}
function Stop-Indicator {
    try { $signal = [Threading.EventWaitHandle]::OpenExisting('Local\HarnessessDesktopIndicatorStop') }
    catch [Threading.WaitHandleCannotBeOpenedException] { return }
    try { [void]$signal.Set() } finally { $signal.Dispose() }
    for ($i = 0; $i -lt 40; $i++) {
        try { $mutex = [Threading.Mutex]::OpenExisting('Local\HarnessessDesktopIndicator') }
        catch [Threading.WaitHandleCannotBeOpenedException] { return }
        $mutex.Dispose()
        Start-Sleep -Milliseconds 100
    }
    throw 'Indicator did not stop in time.'
}
if ($Action -eq 'Status') {
    $on = (Test-Path -LiteralPath $gate) -and (Get-Content -Raw -LiteralPath $gate | ConvertFrom-Json).'desktop-indicator'
    $running = $false
    try { $mutex = [Threading.Mutex]::OpenExisting('Local\HarnessessDesktopIndicator'); $mutex.Dispose(); $running=$true }
    catch [Threading.WaitHandleCannotBeOpenedException] {}
    [pscustomobject]@{enabled=[bool]$on; running=$running; login=(Test-Path -LiteralPath $shortcut)}
    return
}
if ($Action -eq 'Disable') {
    if (Test-Path -LiteralPath $gate) { Set-IndicatorGate $false }
    Stop-Indicator
    if (Test-Path -LiteralPath $shortcut) { Remove-Item -LiteralPath $shortcut }
    return
}
if ($Action -eq 'Enable') {
    $python = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
    $fx = Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET\Framework64\v4.0.30319'
    [void][IO.Directory]::CreateDirectory($app)
    $build = Join-Path $app ([guid]::NewGuid().ToString() + '.exe')
    & (Join-Path $fx 'csc.exe') /nologo /target:winexe /codepage:65001 "/out:$build" /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$fx\WPF\WindowsBase.dll" "/r:$fx\WPF\UIAutomationClient.dll" "/r:$fx\WPF\UIAutomationTypes.dll" (Join-Path $PSScriptRoot 'Indicator.cs')
    if ($LASTEXITCODE) { throw "Indicator build failed ($LASTEXITCODE)" }
    Stop-Indicator
    Move-Item -LiteralPath $build -Destination $binary -Force
    foreach ($file in 'workflow_activity.py','activity.py','monitor.py','indicator.ps1','Indicator.cs','workflow-gates.json') {
        $source = Join-Path $PSScriptRoot $file
        if ($file -eq 'workflow_activity.py' -and !(Test-Path -LiteralPath $source)) {
            $source = Join-Path (Split-Path -Parent $PSScriptRoot) $file
        }
        if ([IO.Path]::GetFullPath($source) -ne (Join-Path $app $file)) {
            Copy-Item -LiteralPath $source -Destination (Join-Path $app $file) -Force
        }
    }
    [IO.File]::WriteAllText((Join-Path $app 'pythonw.txt'), $python)
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
    $link.TargetPath = $python
    $link.Arguments = '-B -X utf8 "' + (Join-Path $app 'monitor.py') + '" "' + $binary + '"'
    $link.WindowStyle = 7
    $link.Save()
    Set-IndicatorGate $true
}
if (!(Test-Path -LiteralPath $gate) -or !(Get-Content -LiteralPath $gate -Raw | ConvertFrom-Json).'desktop-indicator') { return }
$python = [IO.File]::ReadAllText((Join-Path $app 'pythonw.txt'))
Start-Process -FilePath $python -ArgumentList ('-B -X utf8 "' + (Join-Path $app 'monitor.py') + '" "' + $binary + '"') -WindowStyle Hidden
for ($i = 0; $i -lt 35; $i++) {
    try { $mutex = [Threading.Mutex]::OpenExisting('Local\HarnessessDesktopIndicator'); $mutex.Dispose(); Write-Output 'harnessess indicator running'; return }
    catch [Threading.WaitHandleCannotBeOpenedException] { Start-Sleep -Milliseconds 100 }
}
throw 'The indicator did not report a running Windows host.'
