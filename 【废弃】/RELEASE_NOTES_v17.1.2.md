# v17.1.2 发布说明

本次为 **OTA 下载可达性修复版**。

## 固件

- **OTA 下载源回退**：直连 `github.com` 在部分地区网络不可达（实测 TLS 连接超时，
  `ESP_ERR_HTTP_CONNECT`；而 `api.github.com` 版本查询正常）。现下载失败时自动回退到
  jsDelivr CDN：`https://cdn.jsdelivr.net/gh/<owner>/<repo>@<tag>/firmware/hid_sensor_183_<tag>_ota.bin`，
  该文件与 Release 资产同内容，发版时随源码一起提交到 tag 上。
  - 状态行会显示当前使用的下载源：`downloading v17.1.2 [github]` / `[cdn]`。
  - TLS 证书校验不变（mbedTLS certificate bundle）。
- 版本号升至 `17.1.2`；其余功能与 v17.1.1 一致。

## Windows 端

- 无改动；资产沿用 v17.1.1 的 `SensorAutoRotate.exe`。

## 校验

- `hid_sensor_183.bin` SHA256: `1E5B5C21D286E403C7C0C7D02D842DD074E3D64AA35B482338A1B65582B0BF4B`
- `hid_sensor_183_v17.1.2_full_flash.zip` SHA256: `F826DB1558EA107EA1804342ABCDD07648C0A1CEB9B4900D99D2827DBB155BDA`

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA（github 直连失败会自动走 CDN），
  或 CDC 发 `OTA`。
- 更早分区方案：使用 `hid_sensor_183_v17.1.2_full_flash.zip` 全量烧录
  （bootloader 0x0 / 分区表 0x8000 / ota_data 0xf000 / app 0x20000）。

## 发版注意（流程约定）

- 每个 Release 的 tag 必须包含 `firmware/hid_sensor_183_vX.Y.Z_ota.bin`（CDN 回退源），
  打包后先 commit+push 再创建 Release。
