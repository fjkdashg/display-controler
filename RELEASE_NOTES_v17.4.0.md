# v17.4.0 发布说明

## 固件（v17.3.0 → v17.4.0 累计内容）

- **SYSTEM 页新增 `REBOOT TO FLASH` 按钮（黄色边框）**：
  - 点击后置 RTC 强制下载标志（RTC_CNTL_OPTION1.FORCE_DOWNLOAD_BOOT）并立即重启，
    直接进入 ROM 固件写入（下载）模式，**无需按住 BOOT 按键插拔 USB**。
  - 进入下载模式后 USB 以 ESP32-S3 内置 USB-Serial-JTAG 枚举，
    直接 `idf.py flash` 或 esptool 烧录即可。
  - esptool 硬复位前会自动清除该强制标志（"Clear force download boot mode"），
    烧录完成后正常启动应用，不会卡在下载模式。
  - 紧急恢复：该标志断电即失效，重新插拔 USB 上电即可正常启动。
- 继承此前全部特性：时钟页 DS-DIGIT 七段字体、时钟默认页（SNTP 对时）、
  NETWORK INFO 逐字段、DISPLAY 息屏超时设置（NVS 持久化）、SYSTEM 重启页、
  触摸滚动菜单、OTA 失败 RETRY / 下载时长 / 60s 超时 / commit-SHA CDN 回退。

## 校验

- `hid_sensor_183.bin` SHA256: `1BAC9EFD1C03C4836252EDC524BF8345A72976237437CE58A63116832DCAA717`
- `hid_sensor_183_v17.4.0_full_flash.zip` SHA256: `372B2CF9048139E032DAB6710DE4214A874FA0E8E00C68FB4E271F91FF42355C`

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA（github 失败自动走 CDN）。
- 需要整刷时：SYSTEM 页点 `REBOOT TO FLASH` 进入写入模式，再用
  `hid_sensor_183_v17.4.0_full_flash.zip` 烧录，无需再按 BOOT 键。
