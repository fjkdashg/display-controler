# v17.1.4 发布说明

## 固件

- **NETWORK INFO 页改版**：逐字段分行显示（标签暗色、数值亮色）：
  `STATE` / `SSID` / `IP` / `MASK` / `GW` / `DNS` / `RSSI`（信号强度，
  ≥-60dBm 绿色、其余橙色）。数据来自 `esp_netif_get_ip_info`、
  `esp_netif_get_dns_info`、`esp_wifi_sta_get_ap_info`（新增
  `wifi_manager_get_netinfo()` 接口）。
- **BACK 按钮命中区外扩 8px**：修复触摸在屏幕下部与显示轻微不对齐时
  BACK 点不中的问题；点按坐标会记录到 CDC 日志（`ui: tap (x,y) view=N`）
  便于诊断。NETWORK / UPDATE 页的 BACK 回菜单，菜单页 BACK 回首屏。
- NETWORK 页底部新增 `SWIPE RIGHT -> HOME` 提示。
- **圆角安全边距**：屏幕四角约 10×10px 是圆弧，圆角区内不排文字。
  顶栏/底栏及贴边文字统一外缩至距边 ≥12px（`UI_EDGE_MARGIN`），
  首屏顶栏分隔线 y=18→24、各栏随之微调，无遮挡重叠。
- 版本号升至 `17.1.4`。

## 校验

- `hid_sensor_183.bin` SHA256: `49F02A8BF06A8554B09A64346C237CCB8E5B29D60E92BE020DD56E6DA2F0AC7D`
- `hid_sensor_183_v17.1.4_full_flash.zip` SHA256: `4985AFFC81CD5AFA5E1DE71051F08CED73BC02599F78E63FEDA071F42F131D45`

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA（github 失败自动走 CDN 回退）。
