Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class EtwHelper {
    [DllImport("advapi32.dll", CharSet=CharSet.Unicode)]
    public static extern uint ControlTraceW(ulong handle, string name, IntPtr props, uint code);
    [DllImport("advapi32.dll")]
    public static extern uint EnableTraceEx2(ulong handle, ref Guid guid, uint code, byte level, ulong kwAny, ulong kwAll, uint timeout, IntPtr filter);
    [DllImport("advapi32.dll", CharSet=CharSet.Unicode)]
    public static extern uint StartTraceW(out ulong handle, string name, IntPtr props);
}
"@

$props = New-Object byte[] 4096
[BitConverter]::GetBytes([uint32]4096).CopyTo($props, 0)     # Wnode.BufferSize
[BitConverter]::GetBytes([uint32]1).CopyTo($props, 32)       # ClientContext
$loggerName = "vwpp"
$nameOff = 2048
[BitConverter]::GetBytes([uint32]$nameOff).CopyTo($props, 108)
$nb = [System.Text.Encoding]::Unicode.GetBytes($loggerName + "`0")
$nb.CopyTo($props, $nameOff)
$ptr = [System.Runtime.InteropServices.Marshal]::AllocHGlobal(4096)
[System.Runtime.InteropServices.Marshal]::Copy($props, 0, $ptr, 4096)

# QUERY to get logger handle
$h = [EtwHelper]::ControlTraceW(0, $loggerName, $ptr, 0)
[System.Runtime.InteropServices.Marshal]::Copy($ptr, $props, 0, 4096)
$handle = [BitConverter]::ToUInt64($props, 8)
Write-Output ("query status=" + $h + " handle=" + $handle)

$g = [Guid]"32E38BD8-AC95-4605-894E-A5D815CA0F3B"
$r = [EtwHelper]::EnableTraceEx2($handle, [ref]$g, 1, 5, [uint64]18446744073709551615, 0, 0, [IntPtr]::Zero)
Write-Output ("enable status=" + $r)

& pnputil /restart-device "USB\VID_303A&PID_1014&MI_02\6&298b3daf&0&0002" | Out-String
Start-Sleep -Seconds 14
Write-Output "waited 14s"

$s = [EtwHelper]::ControlTraceW(0, $loggerName, $ptr, 1)
Write-Output ("stop status=" + $s)
[System.Runtime.InteropServices.Marshal]::FreeHGlobal($ptr)
tracerpt "F:\WorkBuddy_Project\display-auto-rotate\tools\probe_wpp.etl" -o "F:\WorkBuddy_Project\display-auto-rotate\tools\probe_wpp.txt" -y | Out-Null
Write-Output ("trace txt lines: " + (Get-Content "F:\WorkBuddy_Project\display-auto-rotate\tools\probe_wpp.txt" | Measure-Object -Line).Lines)
Write-Output ("0007 count: " + (Select-String -Path "F:\WorkBuddy_Project\display-auto-rotate\tools\probe_wpp.txt" -Pattern "C0110007|c0110007" -SimpleMatch:$false | Measure-Object).Count)
Write-Output ("StartSensorTask count: " + (Select-String -Path "F:\WorkBuddy_Project\display-auto-rotate\tools\probe_wpp.txt" -Pattern "StartSensorTask" | Measure-Object).Count)
