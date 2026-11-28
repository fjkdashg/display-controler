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
  Windows 端通过 `SensorAutoRotate.exe` 托盘菜单 **WiFi同步** 选择 SSID 并手动输入密码下发。
- 分区方案：从 `SINGLE_APP_LARGE` 切到 `TWO_OTA_LARGE`；首次必须从 USB 全量烧录
  `firmware/hid_sensor_183_v17.0.0_full_flash.zip`（含 bootloader/分区表/ota_data/app）。
- CDC 命令：`0..7`/`v` 保持原有诊断；新增 `WIFI <ssid> <password>`、`OTA`/`u`、`STATUS`、`VER`、`HELP`。
- OTA TLS 使用 mbedTLS certificate bundle，不禁用证书校验；Release 下载链接来自 GitHub API，不硬编码。
- 构建命令：
  `idf.py -C hid-sensor-1.83 build`
  （需先执行 `C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1`）。
- 发布资产：Windows 端 `SensorAutoRotate.exe`；固件端 `hid_sensor_183.bin`、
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

## WiFi 同步链路排障记录（2026-11-28 实机打通）

- **根因 1（Write timeout）**：TinyUSB CDC RX FIFO（64B）只被读 16 字节导致 OUT 端点停摆。
  修复：`cdc_log.c rx_cb()` 改为 128B 缓冲循环排空。
- **根因 2（设备无响应且离线重启）**：SSID 含数字（如 `HelloWorld_2.4G` 的 `2`）被
  `rx_append()` 误判为 legacy 单字符变体切换命令 → `esp_restart()`。
  修复：legacy 命令只在**行首**（`s_line_len==0`）生效。注意被误切变体会写 NVS，需发正确数字恢复。
- **根因 3（IP 0.0.0.0）**：`wifi_manager.c` authmode 阈值写死 `WPA2_WPA3_PSK`(7)，
  拒绝只广播 WPA/WPA2(4) 的路由器（日志特征：`authmode threshold failure (recvd,thresh):(4,7)`）。
  修复：改为 `WIFI_AUTH_WPA_WPA2_PSK`(4)，接受 ≥4 所有模式。
- PC 端 `send_wifi_to_firmware` 确认等待 0.8s→3s（日志 tag `wifi sync:`）。
- HID Feature 保活（`hid_keepalive.py`）在本设备上 `GetPreparsedData` 恒失败 GLE=0，
  但 CDC OUT 不需要它也能写入——保活非必需。
- 验证手段：CDC 口 DTR 拉起自动倾倒 8KB 历史；但 HID 上报日志会快速冲掉环形缓冲，
  实时查询用 `STATUS` 命令（回 `wifi=connected ssid=... ip=...`、`ota=...`）。
- 实机结果：ip=10.10.10.110，OTA 查询 up-to-date (17.1.0)。

## v17.1.1 发布（2026-11-28）

- 版本升 17.1.1；包含 WiFi 下发链路三项修复（CDC RX 排空 / 行首 legacy 命令 / authmode WPA_WPA2）。
- PC exe 已重建（确认等待 3s）；资产：`hid_sensor_183.bin`（OTA 主资产名固定）+ 带版本名 ota.bin /
  full_flash.zip / SensorAutoRotate.exe，SHA256 见 RELEASE_NOTES_v17.1.1.md。
- 发布流程（无 gh CLI，用 Git 凭据管理器 token 调 GitHub API，脚本用完即删）：
  git add -A → commit → push origin main → POST /releases（tag_name=v17.1.1, target main）→
  POST uploads.github.com 资产（注意 PS 5.1 需 [IO.File]::ReadAllText + UTF8 字节体）。
- 设备当前烧录的是 17.1.0+authmode 修复版，用于测试 OTA 升级到 17.1.1。
