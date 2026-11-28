# v17.0.0 发布说明

## 固件

- 新增 Wi-Fi STA，支持通过 CDC 口一次性配置凭据并保存到 NVS；开机自动连接。
- 新增 GitHub Releases OTA：启动后自动检查 `fjkdashg/display-controler` 最新 Release，
  若 `tag_name` 版本高于当前固件版本，下载名为 `hid_sensor_183.bin` 的资产并写入备用 app 分区，成功后重启。
- 分区表由单 app 切换为 `TWO_OTA_LARGE`，支持安全回滚（失败的 OTA 不会覆盖正在运行的 app）。
- 新增 CDC 命令：`WIFI <ssid> <password>`、`OTA`、`u`、`STATUS`、`VER`、`HELP`。
- **公开 Release 固件不包含 Wi-Fi 密码**；当前请通过 `SensorAutoRotate.exe` 托盘菜单 **WiFi同步** 配网。

## Windows 端

- 保留 `SensorAutoRotate.exe` 自动旋转代理。
- 配网能力后续由托盘菜单 **WiFi同步** 提供，已移除独立命令行配网脚本。

## 首次升级（从 v16 或更早版本）

1. 通过 USB 全量烧录 `hid_sensor_183_v17.0.0_full_flash.zip` 中的 bootloader / partition-table / ota_data_initial / app。
2. 运行 `SensorAutoRotate.exe`，托盘菜单选择 **WiFi同步**，输入 SSID/密码后下发。
3. 之后固件更新无需 USB：设备联网后自动检查 Releases，也可在 CDC 口发送 `OTA` 立即检查。

## 校验

- `hid_sensor_183.bin` SHA256: `D4544347D1B3A8924329C33BAE98241B3AFB0B194C9E354585B15AF6DD1B81C1`
- `hid_sensor_183_v17.0.0_full_flash.zip` SHA256: `3888E5E22F152356DC9EC6F3AE02F42EA5148AB7537F8F4BB91F5048EFB5F5F7`
