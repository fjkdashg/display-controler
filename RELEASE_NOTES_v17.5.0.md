# v17.5.0 发布说明

## 固件（v17.4.0 → v17.5.0 累计内容）

- **新增 CDC 串口固件刷写协议（`ota_cdc.c`）**：
  - PC 端「更新固件」通过 USB CDC 口直接把固件写入设备待用 OTA 分区，
    写完 SHA256 校验通过后置启动分区并重启，立即生效。
  - 协议：`FLASH <size>` 进入 → 帧式传输（0x01+len+payload+CRC16，块 2048B，
    逐块 ACK，坏块自动重传）→ `SHA <hex>` 校验 → `FLASHOK` 重启 /
    `FLASHFAIL` 放弃；60s 无数据自动超时放弃，`FLASHABORT` 可即时中止。
  - 刷写期间日志静音，保证协议应答通道干净；专用任务做 flash 写入，
    不阻塞 USB 枚举与 HID 上报。
  - 与 Wi-Fi OTA 互斥保护：任一通道运行时另一通道拒绝启动；
    **Wi-Fi OTA 功能完整保留**。
- 继承此前全部特性。

## PC 端（SensorAutoRotate）

- 托盘菜单新增「更新固件」：
  - 自动查询 GitHub Releases 最新版本并与设备当前版本（`VER`）比较；
  - 新版本确认后下载固件（带下载进度），CDC 传输写入设备（带传输进度）；
  - 块级 CRC 校验 + 失败自动重传（3 次）+ 整体 SHA256 校验，
    任一环节失败弹窗提示并可一键重试；
  - 触发重启后自动等待设备重新上线并确认新版本；
  - 支持随时取消。

## 校验

- `hid_sensor_183.bin` SHA256: `C76715B5DEE9CC279F08E58A024398D2DF41615C604149A592EAC395F6CB3D1C`
- `hid_sensor_183_v17.5.0_full_flash.zip`: 见 Release 资产

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA（github 失败自动走 CDN）；
  或 PC 端「更新固件」经 USB 更新（推荐，不依赖 Wi-Fi）。
