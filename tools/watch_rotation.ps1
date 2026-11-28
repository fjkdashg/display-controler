# watch_rotation.ps1 — 转屏物理验证监控：屏幕方向 + SDO 派生方向 + 加速度计
# 用法: powershell -NoProfile -ExecutionPolicy Bypass -File watch_rotation.ps1 [秒数]
param([int]$Seconds = 90)
$ErrorActionPreference = 'Continue'

# ---- 屏幕方向 (EnumDisplaySettings, ENUM_CURRENT_SETTINGS) ----
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class Disp {
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Ansi)]
  public struct DEVMODE {
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dmDeviceName;
    public ushort dmSpecVersion; public ushort dmDriverVersion;
    public ushort dmSize; public ushort dmDriverExtra;
    public uint dmFields;
    public int dmPositionX; public int dmPositionY;
    public uint dmDisplayOrientation; public uint dmDisplayFixedOutput;
    public short dmColor; public short dmDuplex;
    public short dmYResolution; public short dmTTOption; public short dmCollate;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dmFormName;
    public ushort dmLogPixels; public uint dmBitsPerPel; public uint dmPelsWidth;
    public uint dmPelsHeight; public uint dmNup; public uint dmDisplayFrequency;
    public uint dmICMMethod; public uint dmICMIntent; public uint dmMediaType;
    public uint dmDitherType; public uint dmReserved1; public uint dmReserved2;
    public uint dmPanningWidth; public uint dmPanningHeight;
  }
  [DllImport("user32.dll", CharSet=CharSet.Ansi)]
  public static extern bool EnumDisplaySettingsW(string dev, int mode, ref DEVMODE dm);
}
"@

function Get-DispOrient {
    $dm = New-Object Disp+DEVMODE
    $dm.dmSize = [System.Runtime.InteropServices.Marshal]::SizeOf([type][Disp+DEVMODE])
    [void][Disp]::EnumDisplaySettingsW($null, -1, [ref]$dm)
    return [int]$dm.dmDisplayOrientation   # 0=0度 1=90 2=180 3=270
}

# ---- WinRT 传感器 ----
[void][Windows.Devices.Sensors.SimpleOrientationSensor, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Devices.Sensors.Accelerometer, Windows.Foundation, ContentType = WindowsRuntime]
$sdo   = [Windows.Devices.Sensors.SimpleOrientationSensor]::GetDefault()
$accel = [Windows.Devices.Sensors.Accelerometer]::GetDefault()
"SDO sensor : " + $(if ($sdo) { "OK " + $sdo.DeviceId.Substring(0,40) } else { "NULL" })

$ts = { Get-Date -Format "HH:mm:ss.fff" }

$lastDisp = Get-DispOrient
$lastSdo  = if ($sdo) { $sdo.GetCurrentOrientation() } else { "N/A" }
"START t=0s disp=$lastDisp sdo=$lastSdo"

$deadline = (Get-Date).AddSeconds($Seconds)
$t0 = Get-Date
$nextBeat = $t0.AddSeconds(5)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 400
    $now = Get-Date
    $el = [int]($now - $t0).TotalSeconds

    $d = Get-DispOrient
    if ($d -ne $lastDisp) {
        Write-Host ("CHANGE {0} t={1}s SCREEN-ORIENT {2} -> {3}" -f (& $ts), $el, $lastDisp, $d) -ForegroundColor Yellow
        $lastDisp = $d
    }
    if ($sdo) {
        $s = $sdo.GetCurrentOrientation()
        if ($s -ne $lastSdo) {
            Write-Host ("CHANGE {0} t={1}s SDO {2} -> {3}" -f (& $ts), $el, $lastSdo, $s) -ForegroundColor Green
            $lastSdo = $s
        }
    }
    if ($now -ge $nextBeat) {
        $a = if ($accel) { $accel.GetCurrentReading() } else { $null }
        $av = if ($a) { "X={0:F2} Y={1:F2} Z={2:F2}" -f $a.AccelX, $a.AccelY, $a.AccelZ } else { "N/A" }
        Write-Host ("beat {0} t={1}s disp={2} sdo={3} accel={4}" -f (& $ts), $el, $lastDisp, $lastSdo, $av)
        $nextBeat = $nextBeat.AddSeconds(5)
    }
}
"END disp=$lastDisp sdo=$lastSdo"
