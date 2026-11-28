# v17.1.6 发布说明

## 固件

- **设置菜单新增 `DISPLAY`（屏幕显示）子页**：
  - 配置屏幕息屏超时时间，选项：`30s / 60s / 120s / 300s / 600s / ALWAYS（长亮）`。
  - 整行点选即生效，当前选项以 `> ` 标记 + 绿色高亮；设置写入 NVS（命名空间 `ui`，
    键 `blank_s`），重启后保持。
  - 长亮时永不自动息屏；双击息屏（时钟页）与触摸唤醒不受影响。
  - 姿态页（页 1）息屏倒计时区域：长亮时显示 `BLANK: ALWAYS ON`。
- 新增 `screen_timeout` 模块（NVS 读写 + 主循环息屏判定），替代原先
  写死在 `main.c` 的 `SCREEN_TIMEOUT_MS`（30s）/唤醒后 10min 的固定策略；
  触摸唤醒后同样遵循用户设置。
- 版本号升至 `17.1.6`。其余特性继承 v17.1.5（时钟默认页、SNTP 对时、
  NETWORK INFO 逐字段、OTA CDN 回退/RETRY/时长显示等）。

## 校验

- `hid_sensor_183.bin` SHA256: `C0C434445133F98A7B3B7EBB3E09BEB35AA613AE2A67C37E435A00D14CDE3D97`
- `hid_sensor_183_v17.1.6_full_flash.zip` SHA256: `7BBC71DCB9C92FE347619C37FD23AE9B10ADB006852554736ECAFF20736E8A3D`

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA（github 失败自动走 CDN）。
