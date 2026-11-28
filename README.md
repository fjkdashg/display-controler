# display-controler / 显示器方向自动跟随

ESP32-S3-Touch-LCD-1.83 做成 **USB HID 传感器**，让 Windows 识别设备方向并自动旋转屏幕；
板载 1.83 寸屏实时显示姿态，支持触摸唤醒与息屏。

当前固件 **v17.1.0**：支持 **Wi-Fi + GitHub Releases OTA**，并可通过屏幕左右滑动进入设置页查看网络信息、检查/下载/手动重启更新；后续更新不再需要每次 USB 烧录。

---

## 目录

| 路径 | 说明 |
|---|---|
| `hid-sensor-1.83/` | 当前主工程（ESP-IDF v6.1.0，TinyUSB HID + CDC，Wi-Fi/OTA） |
| `firmware/` | 历史固件与新版本发布包 |
| `host/SensorAutoRotate/` | Windows 端自动旋转代理源码与 `bin/SensorAutoRotate.exe` |
| `tools/provision_wifi.py` | Windows 端配网工具：读取当前 Wi-Fi 凭据并通过 CDC 写入设备 NVS |
| `tools/` | HID/USB/传感器诊断脚本 |
| `.codebuddy/`, `.workbuddy/memory/` | 项目记忆、技术决策与进度 |
| `00-交接说明.md`, `01-项目经验总结.md` | 历史交接与完整排障经验 |

---

## 快速开始

### 1. 首次烧录（从 v16 升级必须做一次）

下载 Release 资产 `hid_sensor_183_v17.1.0_full_flash.zip`，解压后全量烧录：

```powershell
python -m esptool --chip esp32s3 -p COM5 -b 460800 write-flash `
  0x0 bootloader.bin 0x8000 partition-table.bin 0xf000 ota_data_initial.bin 0x20000 hid_sensor_183.bin
```

按住 BOOT 再插拔 Type-C 进入下载模式；烧录后用看门狗复位让 app 正常启动。

### 2. 配置 Wi-Fi（仅首次）

公开 Release 固件**不包含 Wi-Fi 密码**。用 CDC 口（设备枚举出的 USB 串行设备 COMx）下发一次：

```powershell
python -m pip install pyserial
python tools/provision_wifi.py --port COM4
```

脚本会自动读取当前 Windows 连接的 Wi-Fi 名称和密码，通过 CDC 发送
`WIFI <ssid> <password>`，设备保存到 NVS 后开机自动连接。也可手动指定：

```powershell
python tools/provision_wifi.py --port COM4 --ssid MyWiFi --password MyPass --ota
```

### 3. OTA 更新

- 设备联网后开机自动检查 GitHub Releases。
- 也可在 CDC 口发送 `OTA` 或 `u` 立即检查。
- 检查逻辑：读取最新 Release 的 `tag_name`，与当前固件版本比较；发现新版本则下载资产
  `hid_sensor_183.bin`，写入备用 app 分区，成功后自动重启。
- 失败不会覆盖当前运行分区，保持旧版本可用。

CDC 口输入 `HELP` 或 `?` 查看全部命令，`STATUS` 查看 Wi-Fi/OTA 状态。

---

## Windows 端程序

`host/SensorAutoRotate/bin/SensorAutoRotate.exe` 是已验收的自动旋转代理，
使用双姿态标定罗盘模型，通过 `ChangeDisplaySettingsExW` 旋转屏幕。
源码在 `host/SensorAutoRotate/sensor_auto_rotate.py`。
托盘菜单新增 **WiFi同步**：点击后自动读取当前 Windows Wi-Fi 配置，经 CDC 口写入固件 NVS，无需命令行。

Release 中同时提供该 exe 与配网工具脚本。

---

## 开发构建

```powershell
. "C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1"
$env:PYTHONUTF8=1
idf.py -C "hid-sensor-1.83" build
```

固件版本由 `hid-sensor-1.83/CMakeLists.txt` 的 `project(... VERSION x.y.z)` 定义。
发布新版本时：

1. 更新版本号并编译；
2. 把 `hid-sensor-1.83/build/hid_sensor_183.bin` 作为资产 `hid_sensor_183.bin` 上传；
3. 另存带版本号的归档与全量烧录包；
4. Release 标签使用 `vX.Y.Z`（如 `v17.1.0`），OTA 会按该标签判断是否需要更新。

---

## 安全说明

Wi-Fi 凭据保存在设备 NVS，不进入 Git 仓库，也不写入公开 Release 固件。
如需更换网络，重新运行配网工具即可。
