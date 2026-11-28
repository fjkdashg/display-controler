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
- **失败重试**：UPDATE 页下载/查询失败（`ESP_ERR_*`）时显示醒目的橙色
  错误状态文本 + `RETRY` 按钮；点 RETRY 重新走"查版本→下载"全流程。
- **下载持续时间显示**：下载中在进度条行右侧显示 `TIME xxs`（整秒，
  每 1 秒变化一次，UI 以 10Hz 重绘自然刷新），从进入下载阶段开始计时。
- **HTTP 超时延长**：下载配置 `timeout_ms` 20s → **60s**（3 倍），
  弱网下 TLS 握手与慢速 CDN 响应不再过早判死。
- **CDN 回退 URL 改用 commit SHA**：jsDelivr 的 tag 路径有最长 12h 缓存，
  重发同名 tag 会拿到旧内容（实测踩坑）。现通过 GitHub API 把 tag 解析成
  commit SHA，回退 URL 用 `@<sha>`（内容不可变、永不受缓存时效影响）；
  SHA 解析失败才退回 tag 路径。支持轻量 tag 与附注 tag 两种解析。
- 版本号升至 `17.1.4`。

## 校验

- `hid_sensor_183.bin` SHA256: `49F02A8BF06A8554B09A64346C237CCB8E5B29D60E92BE020DD56E6DA2F0AC7D`
- `hid_sensor_183_v17.1.4_full_flash.zip` SHA256: `4985AFFC81CD5AFA5E1DE71051F08CED73BC02599F78E63FEDA071F42F131D45`

## 升级方式

- v17.0.0+ 设备：设备端 -1 页 `UPDATE` 直接 OTA（github 失败自动走 CDN 回退）。
