# v17.1.3 发布说明

OTA CDN 回退链路**测试版**：与 v17.1.2 功能一致（OTA 下载 github 失败自动回退 jsDelivr CDN）。
设备已通过 USB 刷入 17.1.2，本版本用于实机验证：设备端 `UPDATE` → github 失败 → 自动切 CDN → 下载成功。

## 校验

- `hid_sensor_183.bin` SHA256: `49239321F39970760DEAAF5E2727BA0EDF51EC03540DFE1683163E5C6C29BC61`
- `hid_sensor_183_v17.1.3_full_flash.zip` SHA256: `28DB027F88C19D30842BF871F214D1BDCD0267CA4D56F0687C69AF68A9AA45D1`

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA，或 CDC 发 `OTA`。
