# v17.1.1 发布说明

本次为 **WiFi 下发链路修复版**，解决 WiFi 同步全链路三个叠加问题，实机已验证连通（OTA 查询正常）。

## 固件

- **CDC RX 排空修复**：`cdc_log.c rx_cb()` 改为 128 字节缓冲循环读取 TinyUSB CDC RX FIFO。
  原先只读 16 字节导致 FIFO 堵死、CDC OUT 端点停摆，PC 端下发时出现 `Write timeout`。
- **行内数字误判修复**：legacy 单字符命令（数字 / `v` / `u` / `?`）改为只在**行首**生效。
  原先 SSID 中的数字（如 `HelloWorld_2.4G` 的 `2`）会被误判为「切换 HID 变体」命令并立即重启，
  导致 PC 显示已下发但设备无任何反应且离线。注意：误切换的变体号会写入 NVS，
  旧固件一旦中招，需在修复版上发送正确数字恢复。
- **Wi-Fi 认证阈值修复**：`wifi_manager.c` authmode 阈值从 `WPA2_WPA3_PSK`(7) 降为
  `WIFI_AUTH_WPA_WPA2_PSK`(4)，接受 ≥4 的所有加密模式。原先会拒绝只广播 WPA/WPA2
  的路由器（日志特征 `authmode threshold failure (recvd,thresh):(4,7)`），表现为
  NETWORK INFO 显示 SSID 但 IP 一直是 0.0.0.0。
- 版本号升至 `17.1.1`；其余功能与 v17.1.0 一致（滑动设置页、NETWORK INFO、OTA 进度 UI）。

## Windows 端

- `WiFi同步` 下发后的确认等待从 0.8 秒延长到 3 秒（NVS 写入 + Wi-Fi 启动日志较慢），
  收到设备 `credentials saved` 应答才显示「已同步」。
- `SensorAutoRotate.exe` 重新打包，含上述改动与 `hid_keepalive` 模块。
- 说明：实测 HID Feature 保活在当前设备上不可用（`GetPreparsedData` 失败），但 CDC OUT
  写入并不依赖它；保活失败仅记录日志，不影响下发。

## 实机验证（2026-11-28）

- PC WiFi同步 → `Wi-Fi credentials saved for SSID 'HelloWorld_2.4G'`
- CDC `STATUS` → `wifi=connected ssid='HelloWorld_2.4G' ip=10.10.10.110`
- CDC `STATUS` → `ota=up-to-date (17.1.0)`（GitHub Releases 查询与 TLS 均正常）

## 校验

- `hid_sensor_183.bin` SHA256: `7C29CBF8B7D6773BA34F05419E3F6D3F14A32FCDD265619BE0006A4D69268D8D`
- `hid_sensor_183_v17.1.1_full_flash.zip` SHA256: `A61BEDC8BE85323BC661A9BCC38ED98DA724604B706EFD827FE7D72F36503449`
- `SensorAutoRotate.exe` SHA256: `98872F02E0AA686D1B947D045CD2715EDB95EC9702D3F75A8464A5B597785CB3`

## 升级方式

- 已在 v17.0.0+（`TWO_OTA_LARGE` 分区）的设备：设备端 -1 页 `UPDATE` 直接 OTA，或 CDC 发 `OTA`。
- 更早分区方案 / 修复变体号被误切：使用 `hid_sensor_183_v17.1.1_full_flash.zip` 全量烧录
  （bootloader 0x0 / 分区表 0x8000 / ota_data 0xf000 / app 0x20000）。
