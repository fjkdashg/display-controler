# 项目记忆：display-controler / display-auto-rotate

## v17.0.0 OTA 决策（2026-11-28）

- 主固件：`hid-sensor-1.83/`，ESP-IDF v6.1.0，ESP32-S3，USB HID 传感器。
- 新增 Wi-Fi STA + GitHub Releases OTA：
  - 仓库：`fjkdashg/display-controler`（公开）。
  - Release 查询：`https://api.github.com/repos/fjkdashg/display-controler/releases/latest`。
  - 固件资源名固定为 `hid_sensor_183.bin`，版本取 release 的 `tag_name`。
  - 当前应用版本来自顶层 `project(hid_sensor_183 VERSION 17.0.0)`。
- Wi-Fi 凭据策略（用户确认）：**不把密码写入源码或公开 Release 固件**。
  首次通过 CDC 口发送 `WIFI <ssid> <password>`，保存到 NVS 命名空间 `sensorota`；
  Windows 工具 `tools/provision_wifi.py` 自动读取当前网络配置并下发。
- 分区方案：从 `SINGLE_APP_LARGE` 切到 `TWO_OTA_LARGE`；首次必须从 USB 全量烧录
  `firmware/hid_sensor_183_v17.0.0_full_flash.zip`（含 bootloader/分区表/ota_data/app）。
- CDC 命令：`0..7`/`v` 保持原有诊断；新增 `WIFI <ssid> <password>`、`OTA`/`u`、`STATUS`、`VER`、`HELP`。
- OTA TLS 使用 mbedTLS certificate bundle，不禁用证书校验；Release 下载链接来自 GitHub API，不硬编码。
- 构建命令：
  `idf.py -C hid-sensor-1.83 build`
  （需先执行 `C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1`）。
- 发布资产：Windows 端 `SensorAutoRotate.exe` + `tools/provision_wifi.py`；固件端 `hid_sensor_183.bin`、
  `hid_sensor_183_v17.0.0_ota.bin`、`hid_sensor_183_v17.0.0_full_flash.zip`。

## v17.1.0 滑动菜单与 PC WiFi同步（2026-11-28）

- 固件版本升为 `17.1.0`；默认首屏 = 0，左滑进入 -1 设置页，右滑返回。
- -1 页菜单：`NETWORK INFO`（SSID/IP，不显示密码）、`UPDATE`（本机版本/最新版本）。
  - 版本不一致显示 `UPDATE` 按钮 → OTA 下载并显示进度百分比；
  - 下载完成后显示 `REBOOT` 按钮 → 用户点击才重启。
- OTA 模块新增 `ota_state_t`、异步查询任务、HTTP 下载进度回调、`ota_update_reboot()`；
  开机改成只查询版本，不再自动下载；CDC `OTA`/`u` 仍是自动下载+重启。
- PC 托盘菜单新增 `WiFi同步`：自动读取当前 Windows Wi-Fi 配置，经 CDC 写入设备 NVS；
  PyInstaller spec 已加入 `serial` hiddenimports。
- v17.1.0 资产：固件 `hid_sensor_183.bin`、`hid_sensor_183_v17.1.0_ota.bin`、
  `hid_sensor_183_v17.1.0_full_flash.zip`；Windows `SensorAutoRotate.exe`（含 WiFi同步）。
