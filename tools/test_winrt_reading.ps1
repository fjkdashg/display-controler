# WinRT 传感器读数验证：GetCurrentReading + ReadingChanged 订阅
# 用法: powershell -ExecutionPolicy Bypass -File test_winrt_reading.ps1 [订阅秒数]
param([int]$WatchSeconds = 20)

$ErrorActionPreference = 'Continue'

# 加载 WinRT 投影
[void][Windows.Devices.Sensors.Accelerometer, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Devices.Sensors.Gyrometer, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Devices.Sensors.Inclinometer, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Devices.Sensors.OrientationSensor, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Devices.Sensors.SimpleOrientationSensor, Windows.Foundation, ContentType = WindowsRuntime]

Write-Host "=== WinRT GetDefault() ===" -ForegroundColor Cyan
$accel   = [Windows.Devices.Sensors.Accelerometer]::GetDefault()
$gyro    = [Windows.Devices.Sensors.Gyrometer]::GetDefault()
$incline = [Windows.Devices.Sensors.Inclinometer]::GetDefault()
$orient  = [Windows.Devices.Sensors.OrientationSensor]::GetDefault()
$simple  = [Windows.Devices.Sensors.SimpleOrientationSensor]::GetDefault()

"Accelerometer   : " + $(if ($accel)   { $accel.DeviceId   } else { "NULL" })
"Gyrometer       : " + $(if ($gyro)    { $gyro.DeviceId    } else { "NULL" })
"Inclinometer    : " + $(if ($incline) { $incline.DeviceId } else { "NULL" })
"Orientation     : " + $(if ($orient)  { $orient.DeviceId  } else { "NULL" })
"SimpleOrient    : " + $(if ($simple)  { $simple.DeviceId  } else { "NULL" })

Write-Host "`n=== GetCurrentReading() ===" -ForegroundColor Cyan
foreach ($pair in @(@("Accelerometer", $accel), @("Gyrometer", $gyro),
                    @("Inclinometer", $incline), @("Orientation", $orient))) {
    $name = $pair[0]; $dev = $pair[1]
    if (-not $dev) { "$name : no device"; continue }
    $r = $dev.GetCurrentReading()
    if ($null -eq $r) {
        "$name : NULL"
    } else {
        if ($name -eq "Orientation") {
            "$name : Quat=({0},{1},{2},{3}) Acc={3} @ {4}" -f $r.Quaternion.X, $r.Quaternion.Y, $r.Quaternion.Z, $r.Quaternion.W, $r.Timestamp.DateTime
        } else {
            "$name : X={0} Y={1} Z={2} @ {3}" -f $r.AccelX, $r.AccelY, $r.AccelZ, $r.Timestamp.DateTime
        }
    }
}

# SimpleOrientationSensor 单独测
if ($simple) {
    $sr = $simple.GetCurrentOrientation()
    "SimpleOrient    : " + $sr
}

Write-Host "`n=== ReadingChanged 订阅 ($WatchSeconds 秒) ===" -ForegroundColor Cyan
$script:events = 0
$script:lastReading = "NONE"

function Subscribe-Reading($dev, [string]$tag) {
    if (-not $dev) { return }
    $sub = $dev.add_ReadingChanged({
        param($sender, $args)
        $script:events++
        $r = $args.Reading
        if ($tag -eq "Orientation") {
            $script:lastReading = "Q=({0},{1},{2},{3})" -f $r.Quaternion.X, $r.Quaternion.Y, $r.Quaternion.Z, $r.Quaternion.W
        } else {
            $script:lastReading = "X={0} Y={1} Z={2}" -f $r.AccelX, $r.AccelY, $r.AccelZ
        }
    })
    return $sub
}

$tokens = @()
$tokens += ,@("Accelerometer", (Subscribe-Reading $accel "Accel"))
$tokens += ,@("Orientation",    (Subscribe-Reading $orient "Orientation"))

Write-Host "订阅已建立，开始监听（请转动板子）..."
$deadline = (Get-Date).AddSeconds($WatchSeconds)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 500
}
Write-Host ""
Write-Host ("收到 ReadingChanged 事件: {0} 次" -f $script:events)
Write-Host ("最后一次读数: {0}" -f $script:lastReading)

# 反订阅并保持进程退出前 GC 稳定
try {
    if ($tokens[0][1]) { $accel.remove_ReadingChanged($tokens[0][1]) }
    if ($tokens[1][1]) { $orient.remove_ReadingChanged($tokens[1][1]) }
} catch { }

Write-Host "`n完成。"
