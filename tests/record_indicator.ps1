param([Parameter(Mandatory=$true)][string]$Out,
      [string]$ChatId=$env:CODEX_THREAD_ID,
      [switch]$Baseline,
      [switch]$ScopeCheck, [switch]$OffOnly)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, System.Windows.Forms, System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class IndicatorTrial {
  [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
}
'@
[void][IndicatorTrial]::SetThreadDpiAwarenessContext([IntPtr](-4))
$desktop = [System.Windows.Automation.AutomationElement]::RootElement
$scope = [System.Windows.Automation.TreeScope]
$ae = [System.Windows.Automation.AutomationElement]
$prop = [System.Windows.Automation.PropertyCondition]
$root = Split-Path $PSScriptRoot -Parent
$tools = Join-Path $env:USERPROFILE '.agents/skills/harnessess/scripts/desktop'
$env:CODEX_THREAD_ID = [guid]::Parse($ChatId).ToString()
$python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
$hostProcess = Get-Process -Name ChatGPT,Codex -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -eq [IndicatorTrial]::GetForegroundWindow() } | Select-Object -First 1
if (!$hostProcess -or !$hostProcess.MainWindowHandle.ToInt64()) { throw 'Bring the Codex conversation to the foreground for recording.' }
$window = $ae::FromHandle($hostProcess.MainWindowHandle)
function Document { $window.FindFirst($scope::Descendants,$prop::new($ae::AutomationIdProperty,'RootWebArea')) }
function Dot { $desktop.FindFirst($scope::Children,$prop::new($ae::NameProperty,'harnessess indicator')) }
function Tip { $desktop.FindFirst($scope::Children,$prop::new($ae::NameProperty,'harnessess activity')) }
function Wait-UI([scriptblock]$check, [string]$label) {
    $until = [DateTime]::UtcNow.AddSeconds(6)
    do { $result = & $check; if ($result) { return $result }; Start-Sleep -Milliseconds 90 } while ([DateTime]::UtcNow -lt $until)
    throw "Could not observe $label."
}
function Hover-Dot {
    $rect = (Wait-UI { Dot } 'the visible status dot').Current.BoundingRectangle
    [System.Windows.Forms.Cursor]::Position = [Drawing.Point]::new([int]($rect.X+$rect.Width/2),[int]($rect.Y+$rect.Height/2))
}
function Observe([string]$phrase, [string]$expectedColor) {
    $tip = Wait-UI { Hover-Dot; $item=Tip; if ($item -and $item.Current.HelpText.Contains($phrase)) { $item } } $phrase
    $a = $tip.Current.BoundingRectangle
    $b = (Dot).Current.BoundingRectangle
    if ($a.Bottom -gt $b.Top -or [Math]::Abs(($a.Left+$a.Width/2)-($b.Left+$b.Width/2)) -gt 3) {
        throw 'Tooltip must be centered above the indicator.'
    }
    if ([IndicatorTrial]::GetForegroundWindow() -ne $hostProcess.MainWindowHandle) { throw 'Hover moved focus away from Codex.' }
    $rgb = Wait-UI {
        $bounds=(Dot).Current.BoundingRectangle
        $value = & $python -B -c "import ctypes,sys; from PIL import ImageGrab; ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)); x,y=map(int,sys.argv[1:]); print(bytes(ImageGrab.grab((x,y,x+1,y+1),include_layered_windows=True,all_screens=True).getpixel((0,0))[:3]).hex().upper())" ([int]($bounds.X+$bounds.Width/2)) ([int]($bounds.Y+$bounds.Height/2))
        if ($value -eq $expectedColor) { return $value }
    } "the foreground indicator color $expectedColor"
    Write-Output ("Observed: " + $tip.Current.HelpText + " | RGB=" + $rgb + " | gap=" + ($b.Top-$a.Bottom))
    if ($rgb -ne $expectedColor) { throw "Expected $expectedColor at the center of the light, read $rgb" }
}
function Send-WorkflowSwitch([string]$value) {
    $scriptPath=Join-Path (Split-Path $tools -Parent) 'chat_switch.py'
    $cmdLine="python -B -X utf8 '"+$scriptPath.Replace("'","''")+"'"
    $cfg = Get-Content -Raw -LiteralPath (Join-Path $codexDir 'hooks.json') | ConvertFrom-Json
    if (!($cfg.hooks.UserPromptSubmit.hooks | Where-Object command -eq $cmdLine)) { throw 'Expected installed hook command is missing' }
    $eventData = @{hook_event_name='UserPromptSubmit';session_id=$env:CODEX_THREAD_ID;cwd=$root;prompt=$value} | ConvertTo-Json -Compress
    $result = $eventData | & $python -B -X utf8 $scriptPath | ConvertFrom-Json
    $expected=if ($value -eq '/h') { 'user enabled' } else { 'user ended' }
    if ($LASTEXITCODE -ne 0 -or !$result.hookSpecificOutput.additionalContext.Contains($expected)) { throw 'Installed workflow switch failed' }
}
function Mark([string]$phase) {
    & $python -B -X utf8 (Join-Path $tools 'activity.py') mark $phase
    if ($LASTEXITCODE) { throw "activity mark $phase failed" }
}
function Find-ChatGroup([string]$title) {
    $condition=[System.Windows.Automation.AndCondition]::new($prop::new($ae::NameProperty,$title),
        $prop::new($ae::ControlTypeProperty,[System.Windows.Automation.ControlType]::Group))
    $window.FindFirst($scope::Descendants,$condition)
}
function Switch-To([string]$title) {
    $item = Find-ChatGroup $title
    if (!$item) { throw 'Chat sidebar target unavailable' }
    $item.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    [void](Wait-UI { (Document).Current.Name -eq $title } 'selected chat')
}
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$entries = Get-Content -LiteralPath (Join-Path $codexDir 'session_index.jsonl') | ConvertFrom-Json
$here = ($entries | Where-Object id -eq $env:CODEX_THREAD_ID | Select-Object -Last 1).thread_name
$original = (Document).Current.Name
if (!$here -or !$original -or !(Find-ChatGroup $here)) { throw 'The running harnessess chat must be accessible in the Codex sidebar.' }
$names = @{}
foreach ($e in $entries) { if ($e.thread_name) { $names[$e.thread_name] = $e.id } }
$other = $null
$groups = $window.FindAll($scope::Descendants,$prop::new($ae::ControlTypeProperty,[System.Windows.Automation.ControlType]::Group))
foreach ($g in $groups) {
    $info = $g.Current
    if (!$info.IsOffscreen -and $info.Name -and $info.Name -ne $here -and $names.ContainsKey($info.Name) -and $info.BoundingRectangle.Left -lt $window.Current.BoundingRectangle.Left+450 -and $info.BoundingRectangle.Width -lt 450) {
        $other = $info.Name; break
    }
}
if ($original -ne $here -and (Find-ChatGroup $original)) { $other = $original }
$saved = [System.Windows.Forms.Cursor]::Position
$outPath = [IO.Directory]::CreateDirectory($Out).FullName
$rect = (Wait-UI { Dot } 'the status dot').Current.BoundingRectangle
$left=[int]$rect.X-229; $top=[int]$rect.Y-58
$stopFile = Join-Path ([IO.Path]::GetTempPath()) ('harnessess-record-'+[guid]::NewGuid()+'.done')
function Start-Capture([string]$name) {
    $params='-B "'+(Join-Path $PSScriptRoot 'record_indicator.py')+'" "'+(Join-Path $outPath $name)+'" "'+$stopFile+'" '+$left+' '+$top+' 535 90'
    if ($ScopeCheck -and $name -eq 'off.gif') {
        $anchor=(Dot).Current.BoundingRectangle
        $params='-B "'+(Join-Path $PSScriptRoot 'record_indicator.py')+'" "'+(Join-Path $outPath $name)+'" "'+$stopFile+'" '+([int]$anchor.X-229)+' '+([int]$anchor.Y-58)+' 535 90 1'
    }
    Start-Process -FilePath $python -ArgumentList $params -WindowStyle Hidden -PassThru
}
function End-Capture($proc) {
    [IO.File]::WriteAllText($stopFile,'stop')
    if (!$proc.WaitForExit(10000) -or $proc.ExitCode -ne 0) { throw 'Screen recorder failed.' }
    [IO.File]::Delete($stopFile)
}
$rec = $null; $disabled = $false
if ($ScopeCheck) {
    if ($original -ne $here) { throw 'The current chat must be visible for the scope check.' }
    $before = & (Join-Path $tools 'indicator.ps1') -Action Status
    $stage = & $python -B -X utf8 (Join-Path $tools 'activity.py') status
    if (!$before.enabled -or !$before.running -or !$before.login -or $stage -notin @('ready','plan','wait','review')) {
        throw 'Use a running, idle conversation whose indicator and activity can be restored.'
    }
    try {
        if (!$OffOnly) {
            $rec = Start-Capture 'on.gif'
            Mark wait; Observe '等你确认' '189763'; Start-Sleep -Milliseconds 550
            Mark ready; Observe '等待下一步' 'C4A7E7'; Start-Sleep -Milliseconds 550
            End-Capture $rec; $rec=$null
        } else { Mark ready; Observe '等待下一步' 'C4A7E7' }
        $rec = Start-Capture 'off.gif'; Start-Sleep -Milliseconds 1000
        $disabled=$true
        & (Join-Path $tools 'indicator.ps1') -Action Disable
        [void](Wait-UI { !(Dot) -and !(Tip) } 'icon and tooltip removed')
        Write-Output 'Observed: disabling removed both native windows'
        Start-Sleep -Milliseconds 1100
        & (Join-Path $tools 'indicator.ps1') -Action Enable
        $disabled=$false
        Observe '等待下一步' 'C4A7E7'; Start-Sleep -Milliseconds 600
        End-Capture $rec; $rec=$null
    } finally {
        try {
            if ($rec -and !$rec.HasExited) { End-Capture $rec }
        } finally {
            try {
                if ($disabled) { & (Join-Path $tools 'indicator.ps1') -Action Enable }
            } finally {
                try { [System.Windows.Forms.Cursor]::Position=$saved } finally { Mark $stage }
            }
        }
    }
    return
}
try {
    if ($original -ne $here) { Switch-To $here; Start-Sleep -Milliseconds 550 }
    Send-WorkflowSwitch '/h'
    $rec = Start-Capture $(if ($Baseline) { 'before.gif' } else { 'after.gif' })
    [System.Windows.Forms.Cursor]::Position=[Drawing.Point]::new($left+10,$top+80)
    Start-Sleep -Milliseconds 600
    Hover-Dot; Observe '等待下一步' $(if ($Baseline) {'189763'} else {'C4A7E7'})
    Start-Sleep -Milliseconds 400
    Mark implement; Observe '正在实施' '189763'; Start-Sleep -Milliseconds 600
    Mark complete
    $completedColor = if ($Baseline) { 'A0A5A9' } else { '189763' }
    Observe '已完成' $completedColor; Start-Sleep -Milliseconds 1250
    Observe '已完成' $completedColor
    if (!$Baseline) {
        Mark wait; Observe '等你确认' '189763'; Start-Sleep -Milliseconds 500
        Send-WorkflowSwitch '/he'; Observe '未启用' 'A0A5A9'; Start-Sleep -Milliseconds 600
        Send-WorkflowSwitch '/h'; Observe '等待下一步' 'C4A7E7'; Start-Sleep -Milliseconds 600
        if ($other -and !(Test-Path -LiteralPath (Join-Path $env:USERPROFILE ('.harnessess/chats/'+$names[$other]+'.enabled')))) {
            Switch-To $other; Hover-Dot; Observe '未启用' 'A0A5A9'
            Switch-To $here; Hover-Dot; Observe '等待下一步' $(if ($Baseline) {'189763'} else {'C4A7E7'})
        }
    }
    End-Capture $rec; $rec=$null
    if ($Baseline) { return }
    $rec=Start-Capture 'off.gif'; Start-Sleep -Milliseconds 650
    $disabled=$true
    & (Join-Path $tools 'indicator.ps1') -Action Disable
    [void](Wait-UI { !(Dot) -and !(Tip) } 'icon and tooltip removed')
    Write-Output 'Observed: disabling removed both native windows'
    Start-Sleep -Milliseconds 850
    End-Capture $rec; $rec=$null
} finally {
    if ($rec -and !$rec.HasExited) { End-Capture $rec }
    if ($disabled) { & (Join-Path $tools 'indicator.ps1') -Action Enable }
    Send-WorkflowSwitch '/h'
    if ((Document).Current.Name -ne $original -and (Find-ChatGroup $original)) { Switch-To $original }
    [System.Windows.Forms.Cursor]::Position=$saved
}
