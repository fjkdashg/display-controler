# requires -Version 5.1
<#
.SYNOPSIS
    注册/卸载「显示器方向自动跟随」开机自启任务。
.DESCRIPTION
    用 pythonw 跑服务，无控制台窗口；登录即启动，异常退出会自动重启。
.EXAMPLE
    pwsh -File .\install_task.ps1
    pwsh -File .\install_task.ps1 -Uninstall
    pwsh -File .\install_task.ps1 -Python "C:\Python313\python.exe"
#>
param(
    [string]$TaskName = "DisplayAutoRotate",
    [switch]$Uninstall,
    [string]$Python = ""
)

$HostDir = Split-Path -Parent $PSCommandPath
$Service = Join-Path $HostDir "auto_rotate_service.py"

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "已删除任务 $TaskName"
    } else {
        Write-Output "任务 $TaskName 不存在"
    }
    return
}

if (-not (Test-Path -LiteralPath $Service)) {
    throw "找不到服务脚本: $Service"
}

if (-not $Python) {
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $cmd) { throw "未找到 python.exe，请用 -Python 指定路径" }
    $Python = $cmd.Source
}
$PythonW = $Python -replace 'python\.exe$', 'pythonw.exe'
if (-not (Test-Path -LiteralPath $PythonW)) {
    throw "找不到 pythonw.exe（应由 $Python 推导），请确认安装完整"
}

$Action = New-ScheduledTaskAction `
    -Execute $PythonW `
    -Argument "`"$Service`"" `
    -WorkingDirectory $HostDir

$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Trigger.Delay = "PT15S"     # 登录后等 15 秒，避开开机高峰

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1)

$Principal = New-ScheduledTaskPrincipal `
    -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Principal $Principal `
    -Description "显示器姿态传感器：按物理旋转自动切换 Windows 显示方向" `
    -Force | Out-Null

Write-Output "已注册任务 $TaskName"
Write-Output "  程序: $PythonW"
Write-Output "  脚本: $Service"
Write-Output "  手动启动: Start-ScheduledTask -TaskName $TaskName"
Write-Output "  立即测试: Start-ScheduledTask -TaskName $TaskName; Get-ScheduledTaskInfo -TaskName $TaskName"
