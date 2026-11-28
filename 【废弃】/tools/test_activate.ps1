# -*- coding: utf-8 -*-
param([int]$Seconds = 25)

# 设置 ReportInterval + 订阅 + 轮询，观察驱动是否被激活
[void][Windows.Devices.Sensors.Accelerometer, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Devices.Sensors.OrientationSensor, Windows.Foundation, ContentType = WindowsRuntime]

$accel = [Windows.Devices.Sensors.Accelerometer]::GetDefault()
$orient = [Windows.Devices.Sensors.OrientationSensor]::GetDefault()

Write-Host "设置 ReportInterval..."
if ($accel) {
    "accel: min={0} current={1}" -f $accel.MinimumReportInterval, $accel.ReportInterval
    try { $accel.ReportInterval = 100; "accel ReportInterval -> 100 OK" } catch { "accel set FAIL: $_" }
}
if ($orient) {
    "orient: min={0} current={1}" -f $orient.MinimumReportInterval, $orient.ReportInterval
    try { $orient.ReportInterval = 100; "orient ReportInterval -> 100 OK" } catch { "orient set FAIL: $_" }
}

$script:ev = 0
$script:last = "NONE"
$script:firstNonNull = ""

if ($accel) {
    $null = $accel.add_ReadingChanged({
        param($s, $a)
        $script:ev++
        $r = $a.Reading
        $script:last = "A X={0} Y={1} Z={2}" -f $r.AccelX, $r.AccelY, $r.AccelZ
    })
}
if ($orient) {
    $null = $orient.add_ReadingChanged({
        param($s, $a)
        $script:ev++
        $r = $a.Reading
        $script:last = "O Q=({0},{1},{2},{3})" -f $r.Quaternion.X, $r.Quaternion.Y, $r.Quaternion.Z, $r.Quaternion.W
    })
}

Write-Host "订阅完成，轮询 $Seconds 秒（请转板子）..."
$deadline = (Get-Date).AddSeconds($Seconds)
$polls = 0; $hits = 0
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 500
    if ($accel) {
        $r = $accel.GetCurrentReading()
        $polls++
        if ($null -ne $r) {
            $hits++
            if (-not $script:firstNonNull) {
                $script:firstNonNull = "accel @ {0:HH:mm:ss} X={1} Y={2} Z={3}" -f (Get-Date), $r.AccelX, $r.AccelY, $r.AccelZ
                Write-Host $script:firstNonNull -ForegroundColor Green
            }
        }
    }
}
Write-Host ""
Write-Host ("轮询 {0} 次，非空 {1} 次" -f $polls, $hits)
Write-Host ("ReadingChanged 事件: {0}" -f $script:ev)
Write-Host ("最后读数: {0}" -f $script:last)
