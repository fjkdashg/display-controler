# 项目记忆：display-controler / display-auto-rotate

## v17.0.0 OTA 决策（2026-11-28）

- 主固件：`hid-sensor-1.83/`，ESP-IDF v6.1.0，ESP32-S3，USB HID 传感器。
- 新增 Wi-Fi STA + GitHub Releases OTA：
  - 仓库：`fjkdashg/display-controler`（公开）。
  - Release 查询：`https://api.github.com/repos/fjkdashg/display-controler/releases/latest`。
  - 固件资源名固定为 `hid_sensor_183.bin`，版本取 release 的 `tag_name`。
  - 当前应用版本来自顶层 `project(hid_sensor_183 VERSION 17.0.0)`。
- Wi-Fi 凭据策略（用户确认）：**不把密码写入源码或公开 Release 固件**。
  首次通过 CDC 口发送 `WIFI <ssid> <password>`，保存到 NVS 命名空间 `sensorota`；
  Windows 端通过 `SensorAutoRotate.exe` 托盘菜单 **WiFi同步** 选择 SSID 并手动输入密码下发。
- 分区方案：从 `SINGLE_APP_LARGE` 切到 `TWO_OTA_LARGE`；首次必须从 USB 全量烧录
  `firmware/hid_sensor_183_v17.0.0_full_flash.zip`（含 bootloader/分区表/ota_data/app）。
- CDC 命令：`0..7`/`v` 保持原有诊断；新增 `WIFI <ssid> <password>`、`OTA`/`u`、`STATUS`、`VER`、`HELP`。
- OTA TLS 使用 mbedTLS certificate bundle，不禁用证书校验；Release 下载链接来自 GitHub API，不硬编码。
- 构建命令：
  `idf.py -C hid-sensor-1.83 build`
  （需先执行 `C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1`）。
- 发布资产：Windows 端 `SensorAutoRotate.exe`；固件端 `hid_sensor_183.bin`、
  `hid_sensor_183_v17.0.0_ota.bin`、`hid_sensor_183_v17.0.0_full_flash.zip`。

## v17.1.0 滑动菜单与 PC WiFi同步（2026-11-28）

- 固件版本升为 `17.1.0`；默认首屏 = 0，左滑进入 -1 设置页，右滑返回。
- -1 页菜单：`NETWORK INFO`（SSID/IP，不显示密码）、`UPDATE`（本机版本/最新版本）。
  - 版本不一致显示 `UPDATE` 按钮 → OTA 下载并显示进度百分比；
  - 下载完成后显示 `REBOOT` 按钮 → 用户点击才重启。
- OTA 模块新增 `ota_state_t`、异步查询任务、HTTP 下载进度回调、`ota_update_reboot()`；
  开机改成只查询版本，不再自动下载；CDC `OTA`/`u` 仍是自动下载+重启。
- PC 托盘菜单新增 `WiFi同步`：自动读取当前 Windows Wi-Fi 配置，经 CDC 写入设备 NVS；
  PyInstaller spec 已加入 `serial` hiddenimports。
- v17.1.0 资产：固件 `hid_sensor_183.bin`、`hid_sensor_183_v17.1.0_ota.bin`、
  `hid_sensor_183_v17.1.0_full_flash.zip`；Windows `SensorAutoRotate.exe`（含 WiFi同步）。

## WiFi 同步链路排障记录（2026-11-28 实机打通）

- **根因 1（Write timeout）**：TinyUSB CDC RX FIFO（64B）只被读 16 字节导致 OUT 端点停摆。
  修复：`cdc_log.c rx_cb()` 改为 128B 缓冲循环排空。
- **根因 2（设备无响应且离线重启）**：SSID 含数字（如 `HelloWorld_2.4G` 的 `2`）被
  `rx_append()` 误判为 legacy 单字符变体切换命令 → `esp_restart()`。
  修复：legacy 命令只在**行首**（`s_line_len==0`）生效。注意被误切变体会写 NVS，需发正确数字恢复。
- **根因 3（IP 0.0.0.0）**：`wifi_manager.c` authmode 阈值写死 `WPA2_WPA3_PSK`(7)，
  拒绝只广播 WPA/WPA2(4) 的路由器（日志特征：`authmode threshold failure (recvd,thresh):(4,7)`）。
  修复：改为 `WIFI_AUTH_WPA_WPA2_PSK`(4)，接受 ≥4 所有模式。
- PC 端 `send_wifi_to_firmware` 确认等待 0.8s→3s（日志 tag `wifi sync:`）。
- HID Feature 保活（`hid_keepalive.py`）在本设备上 `GetPreparsedData` 恒失败 GLE=0，
  但 CDC OUT 不需要它也能写入——保活非必需。
- 验证手段：CDC 口 DTR 拉起自动倾倒 8KB 历史；但 HID 上报日志会快速冲掉环形缓冲，
  实时查询用 `STATUS` 命令（回 `wifi=connected ssid=... ip=...`、`ota=...`）。
- 实机结果：ip=10.10.10.110，OTA 查询 up-to-date (17.1.0)。

## v17.1.1 发布（2026-11-28）

- 版本升 17.1.1；包含 WiFi 下发链路三项修复（CDC RX 排空 / 行首 legacy 命令 / authmode WPA_WPA2）。
- PC exe 已重建（确认等待 3s）；资产：`hid_sensor_183.bin`（OTA 主资产名固定）+ 带版本名 ota.bin /
  full_flash.zip / SensorAutoRotate.exe，SHA256 见 RELEASE_NOTES_v17.1.1.md。
- 发布流程（无 gh CLI，用 Git 凭据管理器 token 调 GitHub API，脚本用完即删）：
  git add -A → commit → push origin main → POST /releases（tag_name=v17.1.1, target main）→
  POST uploads.github.com 资产（注意 PS 5.1 需 [IO.File]::ReadAllText + UTF8 字节体）。
- 设备当前烧录的是 17.1.0+authmode 修复版，用于测试 OTA 升级到 17.1.1。

## v17.1.4 迭代与 OTA 下载可达性（2026-11-28 晚）

- 设备后经 USB 刷入 17.1.2（含 CDN 回退）；latest Release 直接迭代到 v17.1.4（重发同名 tag：
  删 Release+tag 重建，资产随源码提交在 tag 上）。
- 17.1.4 内容：NETWORK INFO 逐字段（STATE/SSID/IP/MASK/GW/DNS/RSSI，wifi_manager_get_netinfo()）；
  BACK 命中区外扩 8px + `ui: tap (x,y)` 诊断日志；圆角安全边距 UI_EDGE_MARGIN=12；
  失败态显示 RETRY 按钮（ota_update_start_manual 重走全流程）；
  下载中显示 `TIME xxs`（整秒，UI 10Hz 刷新）；HTTP timeout 20s→60s。
- **jsDelivr tag 缓存坑**：重发同名 tag 后 CDN 仍回旧内容（实测 purge 无效、传播>10min）。
  已改固件：回退 URL 用 tag→commit SHA（api.github.com/git/ref/tags/<tag>，附注 tag 二次解析），
  `@<sha>` 路径不可变无缓存问题。SHA 解析失败才退回 tag 路径。
- github.com 直连 TLS 超时（ESP_ERR_HTTP_CONNECT）而 api.github.com 正常——回退链路为：
  Release asset URL（github.com）→ cdn.jsdelivr.net `@<sha>`。
- 发版流程注意：asset `hid_sensor_183.bin` 名固定；每版 tag 必须含
  `firmware/hid_sensor_183_vX.Y.Z_ota.bin`；先 commit/push 再建 Release。

## 项目目录清理（2026-11-28）

- 历史方案/旧板卡工程/旧版本资产/过时文档已统一归档到根目录 **【废弃】/** 文件夹
  （含 方案-*.md、00-交接说明.md、旧 RELEASE_NOTES、tilt_sensor_* 与 waveshare_s3_lcd_128
  旧工程、v14–v17.1.3 固件资产、方案 A 旧 host（auto_rotate_service 等）、SensorAutoRotate.cs
  旧 C# 实现、tools 历史调试脚本、v15 前归档 zip）。
- **规则：除非用户明确指令，后续不得参考【废弃】内任何资料**；当前生效内容仅以
  README.md、01-项目经验总结.md、hid-sensor-1.83/、host/SensorAutoRotate/、
  firmware/v17.1.4 资产、tools/（cdc_send.py、read_cdc_log.py、switch_variant.py、
  watch_rotation.ps1）为准。
- 清理后已验证：idf.py build 与 PyInstaller 构建均通过，当前代码无对归档内容的引用。

## v17.1.5 时钟默认页（2026-11-28）

- 页面 0 = 时钟页（默认）：时上行左对齐（scale19 @(12,12)）、分下行右对齐
  （scale18 右对齐 @(30,146)），底 #392f41(0x3968) 字 #f0f0f4(0xF79E)，
  圆角安全边距保留；SNTP 对时（ntp.aliyun.com + pool.ntp.org，TZ=CST-8，
  GOT_IP 时 esp_netif_sntp_start()），未同步显示 "--"。
- 原传感器页变页 1；左滑链 0→1→-1，右滑反向；设置页提示改 "SWIPE RIGHT -> SENSOR"。
- CONFIG_LWIP_SNTP_MAX_SERVERS 1→2（sdkconfig+defaults）。
- 坑：newlib sys/types.h 有 "#define quad quad_t"，time.h 引入后污染 imu_sample_t.quad
  → ui.c 需 #undef quad（加 time.h 的文件若用到 quad 成员都要注意）。

## v17.1.6 屏幕显示设置页（2026-11-28）

- 设置菜单三按钮：NETWORK INFO(64) / UPDATE(110) / DISPLAY(156) / BACK(232)。
- DISPLAY 子页：息屏超时 30/60/120/300/600s / ALWAYS(0=长亮)，整行点选即生效，
  NVS 命名空间 "ui" 键 "blank_s"；新模块 screen_timeout.c/h（get/set/init/get_us，
  长亮 get_us 返回 INT64_MAX）。
- main.c：移除写死 SCREEN_TIMEOUT_MS/WAKE_TIMEOUT_MS 策略，唤醒后同样遵循设置；
  长亮时页 1 倒计时区显示 "BLANK: ALWAYS ON"（ui_draw secs_to_blank=-1 表示长亮）。

## 版本号管理机制（2026-11-28，本项目已落地，规则全局适用）

- 规则（全局，适用于本项目及未来所有项目）：格式 **主.次.构建**。
  构建序号每次成功构建自动 +1；新增功能 → 次版本号 +1 且构建序号归 0；
  主版本号永不自动递增，整体方案重大变动须用户明确确认后手动递增。
- 本项目实现：`hid-sensor-1.83/version_build.txt` 计数 + CMakeLists 配置期读入
  `project(... VERSION 17.1.${VERSION_BUILD_STR})` + `CMAKE_CONFIGURE_DEPENDS` 触发重配置
  + POST_BUILD `tools/bump_build.py` 计数+1；`tools/bump_version.py minor|major --major-confirm`
  管 feature/major（major 无 --major-confirm 直接拒绝，exit 2）。
- 已实测：build1=17.1.7→counter8，build2=17.1.8→counter9；minor→17.2.0/0；major 拒绝。
- 当前基线：VERSION 17.1、counter=9（下次构建 17.1.9）。Release tag 用当前版本号（vX.Y.Z）。

## v17.2.x：SYSTEM 页 + 菜单滚动（2026-11-28，版本规则首次应用）

- 版本规则生效：新增功能 minor++ → 17.2.0（SYSTEM 页）/构建 17.2.1（菜单滚动修复）。
- SYSTEM 子页：显示固件版本 + REBOOT 按钮（esp_restart 立即重启）。
- 菜单滚动：设置菜单为可滚动列表（BTN_H 恢复 34、间距 46，视口 64..224），
  按住拖动实时滚动（main.c 轮询调 ui_scroll_by，仅 -1 页菜单视图响应），
  右侧滚动条，视口外项不画/不可点，拖动>30px 抑制点按，BACK 固定底部。
- latest Release = v17.2.1（设备 17.1.2 可 OTA 直达）。
- 待办：设备 OTA 报 ESP_FAIL 的根因仍未定位（需复现时抓 CDC 日志；
  17.1.2 的回退 URL 是 tag 路径，可能受 jsDelivr tag 缓存影响）。

## OTA ESP_FAIL 根因与修复（2026-11-28，已实机解决）

- **根因**：v17.3.0 发布时固件资产错放在 `hid-sensor-1.83/firmware/`，而设备端
  OTA 回退 URL 写死为**仓库根 `firmware/hid_sensor_183_<tag>_ota.bin`** →
  jsDelivr 404；同时 github.com 直连下载在本机网络 TLS 握手失败（ESP_FAIL），
  两条路全断 → UI 显示 "OTA failed: ESP_FAIL"。
- **修复**：git mv 资产到根 `firmware/`（含 ota-v17.3.0/、覆盖根 hid_sensor_183.bin），
  commit + `tag -f v17.3.0` 强推 tag（Release 仍挂 tag 名不受影响）→
  设备解析 tag→新 commit SHA → CDN 下载成功 → 重启入 17.3.0。
- **发版规则（今后必须遵守）**：release 固件资产一律放**仓库根 firmware/**
  （`hid_sensor_183_vX.Y.Z_ota.bin`、`_full_flash.zip`、`ota-vX.Y.Z/` 四件、
  覆盖根 `hid_sensor_183.bin`），`hid-sensor-1.83/firmware/` 不放 release 资产。
- 诊断工具 `tools/_ota_capture_once.py`（发 OTA 命令）**已删除**：
  【强制规则】OTA 升级只能由用户本人手动触发，AI 助手严禁主动发起/调度/触发
  任何 OTA（CDC 命令、脚本、API 皆然）。AI 只能做只读查询（`VER`/`STATUS`）。
  用户复现时需由用户自己点 UPDATE 或发 OTA 命令，AI 可搭好纯抓日志工具
  （只读、不发命令）配合。8KB 日志环形缓冲会被 Windows HID Feature 轮询
  （~125ms 一次）约 35s 刷满，事后倒历史拿不到 OTA 日志。
- 设备实际版本轨迹：17.1.2 → 17.1.6（记忆中"设备在 17.1.2"已过时）
  → 2026-11-28 OTA 成功升级至 **17.3.0**（CDC `VER` 确认）。
- 顺带发现：LCD SPI 偶发 `panel_io_spi_tx_color failed`（10Hz UI 刷新时批量报错），
  与 OTA 无关，后续可排查（DMA/总线竞争），暂不影响功能。

## v17.3.0 时钟页 DS-DIGIT 七段字体（2026-11-28）

- 时钟页数字改用 DS-DIGIT 风格七段段码绘制（ui.c `draw_7seg_digit/draw_7seg_pair`，
  a–g 位表，段厚 h/7，宽 0.55h，高 124px）；未同步显示 `--`（仅 g 段）。
- 布局：时上行 y=12，右边距≈73px（≥25%×240=60）；分下行 x=LCD_W*30%=72，y=148；
  行间距 12px（>10px）。
- 版本：minor++ → 17.3.0（构建 0）；已 build+commit+push+Release。
- latest Release = v17.3.0（资产：ota.bin / full_flash.zip / ota-v17.3.0 四件 /
  RELEASE_NOTES；bin SHA256 A542E73E...36A1E4）。设备 17.1.2 可 OTA 直达。
- 本次发布踩坑（PS 5.1 + git credential fill + GitHub API）：
  1) credential 输出行尾带 `\r`，token 必须 Trim()（否则 401 "Requires authentication"）；
  2) API 头须用 hashtable 内联 `Authorization = "Bearer $token"`（拼接成字符串再传可 401）；
  3) PS 5.1 `Get-Content -Raw` 返回带 PSPath 等元属性的字符串，ConvertTo-Json 会把
     body 变成 {"value":...,"PSPath":...} 导致 422，须 `[string]` 强转；
  4) 中文发布说明须 `Get-Content -Encoding UTF8`（默认 ANSI 乱码）。
  临时上传脚本用完即删（延续既有约定）。


## v17.5.x→v17.6.0：CDC 刷写 + 仅手动 OTA + 中文字体（2026-11-28）

- 【强制规则】OTA 仅用户手动触发（已写入全局记忆）：AI 严禁发起/触发任何
  设备升级；只读查询（VER/STATUS）允许。曾两次违规触发，已删除触发脚本。
- 开机自动查询已删除（ota_auto_task）。手动入口：屏幕 UPDATE 页 / CDC OTA 命令 /
  PC「更新固件」。v17.5.2 起生效。
- CDC 刷写协议（ota_cdc.c）：FLASH <size> -> 帧传输(2048B+CRC16 逐块 ACK) ->
  SHA256 校验 -> FLASHOK 重启；60s 超时；与 Wi-Fi OTA 互斥。PC 端
  「更新固件」托盘菜单对接（下载/传输双进度、重试、取消）。
- v17.6.0 中文字体：tools/gen_font_cn.py 生成 main/font_cn.h
  （114 汉字 16x16 + 95 ASCII 8x16，约 5KB，simhei@16px 阈值二值化）；
  ui.c 增 draw_text_cn/text_width_cn/draw_wrapped_cn，传感器页与设置页
  全中文，字号 16px 起（标题/按钮 2x=32px）；未收录字符回退旧 5x7。
  改文案后必须重跑生成器。
- 【jsDelivr 50MB 坑】仓库 checkout 超过 50MB 时 jsDelivr 全目录 403
  （Package size exceeded）。根因：31MB PC exe 与历届固件资产入库。
  处置（已执行）：exe 改为 Release 资产分发（.gitignore 排除 bin/），
  git 仅保留当前版本固件资产；发新版时 tag 必须指向资产齐全的**瘦身后**
  提交，否则设备 CDN 回退 403。历史大对象仍在 git 历史中，若 jsDelivr
  日后按含历史大小计限额，需 history rewrite（须用户确认）。
- 设备版本：仍为 17.3.0（17.4.0/17.5.2 OTA 写入后重启未生效的现象未解，
  17.6.0 待用户手动升级验证）。
