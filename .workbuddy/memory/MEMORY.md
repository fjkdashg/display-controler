# display-auto-rotate 项目长期笔记（精简版，2026-11-14 收官）

> 详细经验已沉淀到项目内 `01-项目经验总结.md`（随迁移包走）；
> 全程记录在 `.workbuddy/memory/2026-11-14.md`；Waratah 校验依据在
> `.workbuddy/reference/hidtools/VALIDATION-REPORT.md` §5/§8。

## 硬件信息唯一权威来源（用户指定）

**https://docs.waveshare.net/ESP32-S3-Touch-LCD-1.83/** —— 硬件参数一律以此为准。
离线副本：`.workbuddy/reference/`（原理图 PDF、官方 BSP v2.0.0、官方示例、白皮书、HUT 1.3）。

已核对定论：Type-C=原生 USB 可做 HID；LCD ST7789P 240×284（DC4/CS5/SCLK6/MOSI7/RST38/BL40），
SPI 24MHz、gap=0、invert_color(true)；触摸 CST816D 0x15；I2C SDA15/SCL14；
QMI8658 0x6B（CTRL1=0x40 CTRL2=0x23 ±8g→4096LSB/g CTRL3=0x53 ±2048dps CTRL7=0x03）；
AXP2101 0x34；PCF85063 0x51；BOOT=0 PWR=41；8MB PSRAM+16MB Flash。

## 当前状态（v17.0.0 OTA 版，2026-11-28）

- **v17.0.0**：新增 Wi-Fi STA + GitHub Releases OTA。固件版本由顶层
  `CMakeLists.txt` 的 `project(... VERSION 17.0.0)` 定义。
- 分区表改为 `CONFIG_PARTITION_TABLE_TWO_OTA_LARGE`；从 v16 升级必须先 USB 全量烧录
  `firmware/hid_sensor_183_v17.0.0_full_flash.zip` 一次，之后可 OTA。
- Wi-Fi 凭据策略（用户确认）：公开仓库/Release 固件不写入密码；CDC 口
  `WIFI <ssid> <password>` 写入 NVS（`sensorota`），Windows 端通过
  `SensorAutoRotate.exe` 托盘菜单 **WiFi同步** 选择 SSID 并手动输入密码下发。
- OTA 检查 GitHub `fjkdashg/display-controler` 最新 Release，资产名固定
  `hid_sensor_183.bin`，按 `tag_name` 比较版本；TLS 使用证书 bundle 正常校验。
- CDC 新增 `OTA`/`u`、`STATUS`、`VER`、`HELP`；保留 `0..7`/`v`。
- 构建通过（IDF v6.1.0）：`hid_sensor_183.bin` SHA256
  `D4544347D1B3A8924329C33BAE98241B3AFB0B194C9E354585B15AF6DD1B81C1`。
- 发布资产：Windows 端 `SensorAutoRotate.exe`；
  固件端 `hid_sensor_183.bin`、`hid_sensor_183_v17.0.0_ota.bin`、
  `hid_sensor_183_v17.0.0_full_flash.zip`。

## 当前状态（v17.1.0 滑动菜单 + PC WiFi同步，2026-11-28）

- 版本升为 17.1.0：默认首屏 0；左滑进 -1 设置页，右滑回 0。
- -1 页菜单：`NETWORK INFO` 显示 SSID/IP（无密码）；`UPDATE` 显示本机版本/最新版本，
  版本不同才显示 `UPDATE` 按钮，下载中显示进度百分比，完成后显示 `REBOOT` 按钮。
- OTA 改为“开机只查询版本”，CDC `OTA`/`u` 仍自动下载+重启；新增进度回调与手动重启接口。
- PC 托盘新增 `WiFi同步`，直接把当前 Wi-Fi 配置写入设备 NVS；exe 已重打包并恢复运行。
- v17.1.0 固件 SHA256：`D1E95B797CA4993CBCCF7E67B1D4E1F3F1260A5B7F855E27E84A499AE0899377`。
- **2026-11-28 已实机烧录**：COM3 ROM 口全量烧录 bootloader/partition-table/ota_data/app，
  watchdog-reset 后 PID_1014 复合设备正常，4 路传感器全部 Status=OK，CDC=COM4。
- **PC 端重连修复**：固件重烧/设备重插后，WinRT 缓存的旧 `Accelerometer` 对象会持续报
  `OSError(22, 设备未就绪)`。`read_g()` 现会在异常时清空缓存并重建对象，且只接受
  `VID_303A&PID_1014` 传感器；启动时未找到也不再退出后台重试。重建 exe 后日志已恢复
  `常驻启动: accel=(0.91,0.07,-0.41)`。
- **WiFi 下发 Write timeout 根因**：TinyUSB CDC OUT 端点在 USB 枚举后若无持续
  `hid_get_feature_report` 轮询会停止，导致普通串口 `write()` 超时。
  `host/SensorAutoRotate/hid_keepalive.py` 用 ctypes 直接调 Windows HID API，
  在本进程内每 100ms 发一次 `HidD_GetFeature` 保活，再执行 COM4 写入；不再另起外部进程。
  下发等待缩短到 0.8s，未收到回显也直接反馈“已发送，请在 NETWORK INFO 确认”。
  首版保活误用 report ID 0/65B 缓冲仍 Write timeout；已改为读取 `HIDP_CAPS.FeatureReportByteLength`，
  以 report ID=1、正确长度轮询。PC 端所有提示弹窗（状态、校验、结果、已有实例接管）统一改为
  Tk 只读 Text + “复制全部”按钮，状态行也可选中复制。

## 历史状态（v16 固件已烧录，2026-11-17）

- **固件 v16（当前交付版）**：`firmware/hid_sensor_183_v16_angle_ref_fix.bin`
  （310080B，SHA256 f64aa840…d980）。修 ROT 角度基准 90° 偏差：
  `imu_qmi8658.c` 角度公式改 `atan2f(s_ay, s_ax)`（正放→Q0，顺时针递增），
  `ui.c` 朝向指示条语义改为重力方向（Q0 在下）。quad 同步喂 HID
  测斜仪/四元数/方向 usage。**原始 ax/ay/az 未变**，PC 侧 exe 标定仍有效；
  SDO 仍报旧语义（深层轴映射待办不变）。构建/烧录轻量流程见
  `.workbuddy/memory/2026-11-17.md`（ninja 增量编译 + ccache 子目录 PATH 陷阱）。

- **固件 v15 已存档（被 v16 取代，v15 记录保留作历史）**：`firmware/hid_sensor_183_v15_default_vm1.bin`
  （310080B，SHA256 2500EA41…02E）。冷启动默认 value_mode=1（槽位清零），
  断电实测生效；变体默认仍 V4（4 独立 TLC，PID 0x1014）。v14 bin 保留作存档。
  CDC=COM4（新机器 COM 号会变，以实测为准）。转屏链路实机验证：SDO 派生方向
  完美跟随板子转动（Faceup/Rotated90/180/270/Facedown 实时变化）；
  屏幕不转 = Desktop chassis=3 政策限制，换 Tablet 形态机器即生效。
- 实机验证：4 devnode 全 ProblemCode=0；WinRT 4 对象全指向板子；
  SensorService Running、SensorDataService 可启动、AutoRotation.SensorPresent=1。
- **描述符由 `tools/gen_variants.py` 生成（勿手改）**，源
  `.workbuddy/reference/hidtools/rotation_collection.wara`，改后需 Waratah 重编译。
  `HID_DEFAULT_VARIANT=4` 必须写死（变体号存 RTC 断电即失效）。
- CDC 口发 `'0'..'7'` 切 8 个诊断变体（PID 0x1010+n），
  `tools/sweep_variants.py N` 全自动扫测。

## 关键结论（勿推翻）

- **Windows Sensor HID Code 10 已彻底解决**。成功配置与死路清单见
  `01-项目经验总结.md` 第一节——尤其：**不要提供 0x008F Simple Orientation**
  （8 变体扫测证明它是唯一失败源，Windows 会自行派生 SDO）。
- **【2026-11-15 突破】0xC0110007（BUFFER_TOO_SMALL）根因已攻克，数据流全线打通**：
  根因 = 固件 feature 报告的 selector 数组槽位非 0（官方值全按下 mode0={1,1,1,1}），
  Windows hidparse Unset 清不掉槽 → HidP_SetUsages(0x840) 找不到空槽 → 0007。
  证据链：ETL 二进制解析 msg187=(LC=2[0x316 Reporting State], usage 0x840, 0007)；
  真机 GET_FEATURE=`95 90 01 00 00` 槽位全非 0。修复 = CDC 发 `'v'` 切 value_mode 1
  （{1,0,0,0} 槽位清零）+ 复合设备重启（`pnputil /restart-device "USB\VID_303A&PID_1014\183-V4"`，
  CDC OUT 端点停摆只有整设备重启能恢复）。修复后 trace 全绿（0007=0，manifest 1039 订阅成功），
  **WinRT 四传感器全部实时读数**（Accel/Gyro/Inclino/Orientation，ReportInterval=100 成功下发）。
  详细记录 `.workbuddy/memory/2026-11-15.md`。
- **待办**：① 四元数 Q14 缩放错（-163.84 应 ±1）、Inclinometer 值可疑
  （-180/45/-45）待修；② 复测驱动 SET_REPORT 是否随数据流通；
  ③ （长期）换 Tablet 形态机器验证完整屏幕自动旋转。

## 环境与流程

- ESP-IDF v6.1.0 必须用官方激活脚本；`managed_components/` 随包携带可离线编译；
  别跑 set-target/fullclean；改 defaults 时 sdkconfig 也要同步改。
- esp_tinyusb 3.0.0：组件强定义 tud_descriptor_*/tud_mount_cb，工程不得重复定义；
  无 main/tusb_config.h；CONFIG_TINYUSB_HID_COUNT=1、CDC_ENABLED=y。
- 重烧流程：BOOT 键+重新插拔进 ROM 模式 → `idf.py flash` →
  `esptool --before no-reset --after watchdog-reset flash-id` 启动应用。
- 固件日志走 CDC 口（DTR 置位倾倒 8KB 历史）；`wReportLength` patch 偏移陷阱
  （+9B 跳过 HID 接口描述符）见经验总结第三节。
- `SCREEN_TIMEOUT_MS=30000`（用户指定）。

## SensorAutoRotate.exe 转屏代理（2026-11-17 交付，用户验收通过）

- `host/SensorAutoRotate/sensor_auto_rotate.py` → PyInstaller 单文件
  `bin/SensorAutoRotate.exe`（--onefile --noconsole）。开机自启动已注册
  `HKCU\...\Run\SensorAutoRotate`（反斜杠路径）。**沙箱硬拦 csc.exe/dotnet，
  只能走 Python+PyInstaller**。
- **【重要发现·勿推翻】固件加速度轴映射与板子物理姿态差 90°**：板子平放时
  重力落在 HID X 轴（g≈(0.99,-0.06,-0.07)）→ SDO 恰好卡在 Rot180/Rot270
  扇区边界抖动，**SDO 对本板不可靠**；也是待办② Inclinometer 值可疑的根因。
  固件侧根治（平放→Faceup 轴映射）仍是长期待办。
- 判定模型 = **双姿态标定罗盘式**：`--calibrate` 存 0° g0、`--calibrate 90`
  存 g90 → config.json（%LOCALAPPDATA%\SensorAutoRotate\）；θ=atan2(g·g90, g·g0)，
  板近水平(hypot<0.45)→保持现状，扇区 ±25° 迟滞 + 3 次稳定才转屏。
  转屏 = ctypes ChangeDisplaySettingsExW（DMDO 索引 0-3，勿传度数！）。
- 物理限制：加速度计感知不了平放原地打转；板子须"屏幕朝自己方向盘式"转。
- 日志 `%LOCALAPPDATA%\SensorAutoRotate\log.txt`；exe 被锁时 PyInstaller
  覆盖编译前先杀旧实例。详见 `.workbuddy/memory/2026-11-17.md`。

## 约定

- **【重要·用户指定】凡是需要用户配合物理操作的任务（转动板子、按键、插拔等），
  必须先用提问确认用户在场并得到"开始"指令后，才能启动计时监听/测试窗口；
  严禁先启动任务再等人操作——用户不会一直守在电脑前。**
- **【用户指定】每次抓取 CDC 日志，先弹出本机日志窗口给用户看
  （`Start-Process E:\Python313\python.exe F:\...\tools\cdc_viewer.py COM4`；
  沙箱自带 python 无 tkinter，必须用 E:\Python313）。
  沙箱还会杀"长时间无输出"的前台进程——串口脚本必须带心跳打印。**
- 引脚/寄存器/显示参数改动，先回官方文档核对，再改 `board.h` 并同步注释。
- 新机器上 COM 口、IDF 路径以 `Get-PnpDevice -Class Ports` 实测为准。
- 项目已打包迁移（`display-auto-rotate-migration-20261114.zip`），
  新电脑先读 `00-交接说明.md` → `01-项目经验总结.md`。
