# v17.1.5 发布说明

## 固件

- **新增时钟页（默认页 0）**：
  - 显示当前时间：**时** 在上行左对齐，**分** 在下行右对齐，字形尽可能铺满屏幕
    （时 scale=19 → 209×133 @(12,12)；分 scale=18 → 198×126，右对齐 @(30,146)）。
  - 配色：黑底 `#392f41` / 白字 `#f0f0f4`（RGB565：0x3968 / 0xF79E）。
  - 遵守四角 10×10 圆弧安全边距（距边 ≥12px）。
  - 时间来源：新增 **SNTP 对时**（`ntp.aliyun.com` + `pool.ntp.org`，时区 UTC+8），
    Wi-Fi 拿到 IP 后自动同步；未同步前显示 `--`。
- **页面结构调整**：原传感器首屏改为**页 1**；左滑链 0 时钟 → 1 姿态 → -1 设置，右滑反向。
  设置页滑动提示同步改为 `SWIPE RIGHT -> SENSOR`。
- `CONFIG_LWIP_SNTP_MAX_SERVERS` 1 → 2（sdkconfig 与 sdkconfig.defaults 均已更新）。
- 修复：newlib `sys/types.h` 的 BSD 兼容宏 `#define quad quad_t` 会污染 `imu_sample_t.quad`
  成员名（`time.h` 引入后触发），ui.c 中已 `#undef`。
- 继承 v17.1.4 全部特性：NETWORK INFO 逐字段、BACK 命中区修复、圆角边距、
  OTA 失败 RETRY、下载时长显示、60s 超时、commit-SHA CDN 回退。
- 版本号升至 `17.1.5`。

## 校验

- `hid_sensor_183.bin` SHA256: `24E6A3D96810C3318D0B091BBBD6D5458FAA459634BEF836DF2393C71938779D`
- `hid_sensor_183_v17.1.5_full_flash.zip` SHA256: `78F5D93B298D85ACAB561FCADC1B30AE4B8E555B5BBD98FA62D9EED3CCDC9CF8`

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA（github 失败自动走 CDN）。
