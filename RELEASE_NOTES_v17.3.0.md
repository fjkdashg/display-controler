# v17.3.0 发布说明

## 固件（v17.2.1 → v17.3.0 累计内容）

- **时钟页数字改用 DS-DIGIT 风格七段数码管字体**：
  - 时/分数值以七段段码绘制（a–g 段），贴合经典 DS-DIGIT 数码字体的观感。
  - 上行（小时）右边距 ≥ 屏幕宽度的 25%（实际右边距约 73px ≥ 60px）。
  - 下行（分钟）左边距 = 屏幕宽度的 30%（x = 72px）。
  - 两行行间距 12px（> 10px）。
  - 未同步 SNTP 时显示 `--`。
- 继承此前全部特性：时钟默认页（SNTP 对时）、NETWORK INFO 逐字段、
  DISPLAY 息屏超时设置（NVS 持久化）、SYSTEM 重启页、触摸滚动菜单、
  OTA 失败 RETRY / 下载时长 / 60s 超时 / commit-SHA CDN 回退。

## 校验

- `hid_sensor_183.bin` SHA256: `A542E73E5DA7808AE2404EE699E8FFBC4491FEE61A93F44B30DB4A177436A1E4`
- `hid_sensor_183_v17.3.0_full_flash.zip` SHA256: `B9017D6DBA7B0E19C74E240D14A9DB32A536C7EA79B36A0B5ACA180A6BDFDE9A`

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA（github 失败自动走 CDN）。
- 初次 USB 刷机：使用 `hid_sensor_183_v17.3.0_full_flash.zip` 整刷。
