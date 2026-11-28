# -*- coding: utf-8 -*-
# 轮询 SDO 简单方向传感器 + 显示方向，验证数据流是否真的进了传感器框架
[void][Windows.Devices.Sensors.SimpleOrientationSensor, Windows.Foundation, ContentType = WindowsRuntime]
$simple = [Windows.Devices.Sensors.SimpleOrientationSensor]::GetDefault()
if (-not $simple) { Write-Host "SDO sensor NULL"; exit 1 }

Write-Host "开始 30 秒轮询 SimpleOrientationSensor（请在这个窗口内把板子横过来转一转）"
$last = ""
$deadline = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $deadline) {
    $o = $simple.GetCurrentOrientation()
    $orient = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AutoRotation' -ErrorAction SilentlyContinue).LastOrientation
    $line = "{0,-30} LastOrientation={1}" -f $o, $orient
    if ($line -ne $last) {
        Write-Host ("[{0:HH:mm:ss}] {1}" -f (Get-Date), $line)
        $last = $line
    }
    Start-Sleep -Milliseconds 300
}
Write-Host "结束。"
