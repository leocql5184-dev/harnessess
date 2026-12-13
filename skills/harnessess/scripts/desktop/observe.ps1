# Read only this user's running indicator. Never focus a window or sample a screen rectangle.
$ErrorActionPreference = 'Stop'
$target = Join-Path $HOME '.harnessess/indicator-app/Indicator.exe'
function Write-ObservationGap([string]$Reason) {
    [pscustomobject]@{ observed = $false; reason = $Reason; utc = [DateTime]::UtcNow.ToString('o') } | ConvertTo-Json -Compress
}
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
Add-Type -AssemblyName Accessibility
Add-Type -ReferencedAssemblies ([Accessibility.IAccessible].Assembly.Location) -IgnoreWarnings -WarningAction SilentlyContinue -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class IndicatorReadback {
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr window, uint id,
        ref Guid iid, [MarshalAs(UnmanagedType.Interface)] out Accessibility.IAccessible accessible);
    public static string Description(IntPtr hwnd) {
        Guid id = typeof(Accessibility.IAccessible).GUID;
        Accessibility.IAccessible client;
        if (AccessibleObjectFromWindow(hwnd, 0xfffffffc, ref id, out client) != 0 || client == null) return null;
        return client.get_accDescription(0);
    }
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr hwnd, IntPtr hdc);
    [DllImport("gdi32.dll")] static extern uint GetPixel(IntPtr dc, int x, int y);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr value);
    public static string Read(int x, int y) {
        IntPtr dc = GetDC(IntPtr.Zero);
        if (dc == IntPtr.Zero) return null;
        try {
            uint rgb = GetPixel(dc, x, y);
            if (rgb == 0xffffffff) return null;
            return String.Format("#{0:X2}{1:X2}{2:X2}", rgb & 255, (rgb >> 8) & 255, (rgb >> 16) & 255);
        } finally { ReleaseDC(IntPtr.Zero, dc); }
    }
}
'@
$ae = [System.Windows.Automation.AutomationElement]
$prop = [System.Windows.Automation.PropertyCondition]
$filter = $prop::new($ae::NameProperty,'harnessess indicator')
$context = [IndicatorReadback]::SetThreadDpiAwarenessContext([IntPtr](-4))
try {
    $dot = $ae::RootElement.FindFirst([System.Windows.Automation.TreeScope]::Children, $filter)
    if (!$dot) { Write-ObservationGap 'No visible indicator window in this Windows session'; return }
    $view = $dot.Current
    $ownerProcess = Get-Process -Id $view.ProcessId -ErrorAction SilentlyContinue
    if ($ownerProcess.Path -ne $target) { Write-ObservationGap 'Indicator executable not verified'; return }
    $rect = $view.BoundingRectangle
    if ($view.IsOffscreen -or $rect.IsEmpty -or $rect.Width -le 0 -or $rect.Height -le 0 -or
        ![IndicatorReadback]::IsWindowVisible([IntPtr]$view.NativeWindowHandle)) {
        Write-ObservationGap 'Indicator is hidden'; return
    }
    $label = [string]$view.HelpText
    if (!$label.StartsWith('harnessess · ')) {
        # Ask MSAA for this window's accessible description when UIA omits it.
        try { $label = [string][IndicatorReadback]::Description([IntPtr]$view.NativeWindowHandle) }
        catch { $label = '' }
    }
    if (!$label.StartsWith('harnessess · ')) { $label = $null }
    $color = [IndicatorReadback]::Read([int]($rect.Left+$rect.Width/2), [int]($rect.Top+$rect.Height/2))
    if ($dot.Current.BoundingRectangle -ne $rect -or $dot.Current.IsOffscreen) {
        Write-ObservationGap 'Indicator moved while sampling'; return
    }
    [pscustomobject]@{
        observed = $true; utc = [DateTime]::UtcNow.ToString('o')
        pid = $view.ProcessId; hwnd = $view.NativeWindowHandle; description = $label; center = $color
        left = $rect.Left; top = $rect.Top; width = $rect.Width; height = $rect.Height
    } | ConvertTo-Json -Compress
} finally {
    if ($context -ne [IntPtr]::Zero) { [void][IndicatorReadback]::SetThreadDpiAwarenessContext($context) }
}
