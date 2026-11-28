# display-controler / 显示器方向自动跟随

ESP32-S3-Touch-LCD-1.83 做成 **USB HID 传感器**，让 Windows 识别设备方向并自动旋转屏幕；
板载 1.83 寸屏实时显示姿态，支持触摸唤醒与息屏。

当前固件 **v17.1.4**：支持 **Wi-Fi + GitHub Releases OTA**（下载失败自动回退 jsDelivr CDN），
可通过屏幕左右滑动进入设置页查看网络信息（SSID/IP/掩码/网关/DNS/信号强度）、
检查/下载（含失败重试）/手动重启更新；后续更新不再需要每次 USB 烧录。

## 硬件与厂商链接

| 项 | 链接 |
|---|---|
| 硬件 | 微雪 **ESP32-S3-Touch-LCD-1.83-EN**（SKU 32791） |
| 厂商产品页 | https://www.waveshare.net/shop/ESP32-S3-Touch-LCD-1.83.htm |
| 官方文档 | https://docs.waveshare.net/ESP32-S3-Touch-LCD-1.83/ |
| 官方原理图 | https://www.waveshare.net/w/upload/6/6a/ESP32-S3-Touch-LCD-1.83-schematic.pdf |

---

## 目录

| 路径 | 说明 |
|---|---|
| `hid-sensor-1.83/` | 当前主工程（ESP-IDF v6.1.0，TinyUSB HID + CDC，Wi-Fi/OTA），含描述符生成工具 |
| `firmware/` | 当前版本发布包（v17.1.4 OTA bin / 全量烧录 zip） |
| `host/SensorAutoRotate/` | Windows 端自动旋转代理源码与 `bin/SensorAutoRotate.exe` |
| `tools/` | 当前 CDC 调试工具（发命令 / 读日志 / 切变体 / 看旋转） |
| `01-项目经验总结.md` | Windows Sensor HID 合规要点与排障经验（当前硬件） |
| `【废弃】/` | 历史方案、旧板卡工程、旧版本资产与过时文档（仅存档，勿参考） |
| `.codebuddy/`, `.workbuddy/memory/` | 项目记忆、技术决策与进度 |

---

## 快速开始

### 1. 首次烧录（分区方案不是 `TWO_OTA_LARGE` 时必须做一次）

下载 Release 资产 `hid_sensor_183_v17.1.4_full_flash.zip`，解压后全量烧录：

```powershell
python -m esptool --chip esp32s3 -p COM5 -b 460800 write-flash `
  0x0 bootloader.bin 0x8000 partition-table.bin 0xf000 ota_data_initial.bin 0x20000 hid_sensor_183.bin
```

按住 BOOT 再插拔 Type-C 进入下载模式；烧录后用看门狗复位让 app 正常启动。

### 2. 配置 Wi-Fi（仅首次）

公开 Release 固件**不包含 Wi-Fi 密码**。请运行 `SensorAutoRotate.exe`，右键托盘图标选择
**WiFi同步**，在弹出的窗口中选择 SSID 并手动输入密码，程序会通过 CDC 口把配置写入设备 NVS。
成功后设备开机自动连接该 Wi-Fi。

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
托盘菜单新增 **WiFi同步**：点击后扫描可用 Wi-Fi，选择 SSID 并手动输入密码，经 CDC 口写入固件 NVS，不读取也不保存当前 Windows 网络密码。
程序文件图标和托盘图标均使用项目根目录 `旋转屏幕.svg` 转换生成的 `host/SensorAutoRotate/旋转屏幕.ico`。

Release 中提供该 exe 与固件资产（`hid_sensor_183.bin` / 带版本 OTA bin / 全量烧录 zip）。

---

## 开发构建

```powershell
. "C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1"
$env:PYTHONUTF8=1
idf.py -C "hid-sensor-1.83" build
```

固件版本由 `hid-sensor-1.83/CMakeLists.txt` 的 `project(... VERSION x.y.z)` 定义。

### 版本号管理规则（主版本号.次版本号.构建序号）

| 字段 | 递增条件 | 方式 |
|------|----------|------|
| 构建序号 | 每次成功构建自动 +1 | 自动：CMake 配置时读 `version_build.txt` 编入固件，链接成功后 `tools/bump_build.py` 把计数 +1 |
| 次版本号 | 新增功能时 +1，构建序号归 0 | `python tools/bump_version.py minor` |
| 主版本号 | 整体方案重大变动，**须人工确认** | `python tools/bump_version.py major --major-confirm`（缺省拒绝执行） |

发新 Release 时用当前版本号打 tag（如 `v17.2.3`），OTA 按 tag 判断是否更新。

发布新版本时：

1. 更新版本号并编译；
2. 把 `hid-sensor-1.83/build/hid_sensor_183.bin` 作为资产 `hid_sensor_183.bin` 上传；
3. 另存带版本号的归档与全量烧录包；
4. Release 标签使用 `vX.Y.Z`（如 `v17.1.0`），OTA 会按该标签判断是否需要更新。

---

## 安全说明

Wi-Fi 凭据保存在设备 NVS，不进入 Git 仓库，也不写入公开 Release 固件。
如需更换网络，重新运行配网工具即可。
