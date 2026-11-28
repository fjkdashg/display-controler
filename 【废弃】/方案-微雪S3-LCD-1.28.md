# 方案：微雪 ESP32-S3-LCD-1.28 显示器方向自动旋转

> 硬件：微雪 ESP32-S3-LCD-1.28（SKU 26541，含 -B 变体）
> 官方文档：https://docs.waveshare.net/ESP32-S3-LCD-1.28/
> 本方案由原「ESP32 + MPU6050」版本改写而来，硬件大幅简化，但**有一条硬约束必须先看第 1 节**。

---

## 1. 先说结论：这块板能做串口方案，做不了 HID 键盘

上一版你要的是「Windows 上不跑任何程序，ESP32 冒充 HID 键盘发 Ctrl+Alt+方向」。

**换成这块板之后，这条路走不通了**，原因是硬件层面的，不是软件问题：

| 事项 | 事实 |
|---|---|
| USB-C 口接的是谁 | **CH343P（USB 转 UART 芯片）**，再接到 SoC 的 GPIO43(TX) / GPIO44(RX) |
| ESP32-S3 原生 USB | 是 GPIO19(D-)、GPIO20(D+) |
| 这两个引脚在哪 | **没有引到 1.27mm 排座上**（H1/H2 引脚表里查不到） |

也就是说，插 USB 线到电脑，电脑看到的是一个 **COM 串口**，不是 USB 设备。没有原生 USB，
ESP32-S3 就没法把自己枚举成键盘 / 鼠标 / 任何 HID 设备。

**所以这块板只有一条路：**

```
板载 QMI8658 检测姿态 → 串口 JSON → Windows 上的 Python 服务 → ChangeDisplaySettingsExW
```

即原来的「方案 A」，Windows 上要跑一个后台程序。

> 如果你坚持「Windows 上绝对不跑任何程序」，那这块板满足不了，得换一块**把 GPIO19/20 引出来**的
> ESP32-S3 开发板（例如 ESP32-S3-DevKitC、S3 SuperMini 带原生 USB 的版本），用
> [`方案-HID键盘版.md`](方案-HID键盘版.md) 那一套。两条路的取舍见第 10 节。

**这块板换来的好处**（也很实在）：

- **板载 QMI8658 六轴 IMU**，不用再买 MPU6050，不用接杜邦线，不怕接触不良；
- **一块板 + 一根 USB-C 线**就是全部硬件，装机时把它贴在显示器背面即可；
- 板载 1.28" 圆屏可以把「当前角度 / 当前方向」直接显示出来，调试时一眼看出传感器是否正常。

---

## 2. 硬件清单

| 项 | 规格 | 数量 | 备注 |
|---|---|---|---|
| 主控板 | 微雪 ESP32-S3-LCD-1.28（ESP32-S3R2 / 16MB Flash / 2MB PSRAM） | 1 | 板载 QMI8658 + GC9A01A 圆屏 |
| 线材 | USB-C 数据线 | 1 | 必须是**数据线**，纯充电线没有 D+/D- |
| 固定 | 3M 双面胶 / 魔术贴 | 1 | 贴在显示器背面 |
| 可选 | 3.7V 锂电池 + MX1.25 2P 插头 | 1 | 想脱线运行才需要，用 USB 供电则不必 |

总成本比你原计划的「ESP32 + MPU6050 分开买」还低一点，而且少了一堆接线。

---

## 3. 板载资源与本项目用到的引脚

| 资源 | 芯片 / 规格 | 本方案是否用 |
|---|---|---|
| MCU | ESP32-S3R2，双核 LX7 @240MHz，512KB SRAM + 2MB PSRAM | 用 |
| Flash | W25Q128JVSIQ，16MB | 用（存标定参数） |
| IMU | **QMI8658**，3 轴加速度 ±2/4/8/16g，3 轴陀螺 ±16…±2048dps，16bit | **核心** |
| 显示屏 | GC9A01A，1.28" 圆形 IPS 240×240，4 线 SPI | 可选（显示角度） |
| USB | CH343P 转 UART，Type-C 口 | 用（供电 + 串口） |
| 电源 | ME6217C33M5G LDO，ETA6096 充电，MX1.25 电池口 | 用（USB 供电） |

引脚分配（来自官方文档「引脚连接」表）：

| 功能 | GPIO | 说明 |
|---|---|---|
| IMU SDA | **GPIO6** | 板内已连好，无需外接 |
| IMU SCL | **GPIO7** | 板内已连好，无需外接 |
| IMU INT1 / INT2 | GPIO47 / GPIO48 | 本方案用轮询，不接中断 |
| LCD DC / CS / CLK / MOSI / RST | 8 / 9 / 10 / 11 / 12 | 仅 `USE_LCD=1` 时使用 |
| LCD 背光 | GPIO40 | 仅 `USE_LCD=1` 时使用；否则固件主动拉低省电 |
| UART TX / RX | GPIO43 / GPIO44 | 接 CH343P，插上电脑即为 COM 口 |
| 电池电压 | GPIO1 | 200K/100K 分压，本方案不用 |

**要接的线：0 根。** 板载 IMU 已经在 I2C 总线上，固件只管读。

---

## 4. 固件说明

文件：`firmware/waveshare_s3_lcd_128/waveshare_s3_lcd_128.ino`

### 4.1 QMI8658 初始化（裸寄存器，零第三方库）

| 步骤 | 寄存器 | 写入值 | 含义 |
|---|---|---|---|
| 软复位 | `0x60` | `0xB0` | 复位传感器 |
| 接口配置 | `0x02` CTRL1 | `0x40` | ADDR_AI=1（地址自增，才能一次读 6 字节），小端 |
| 加速度配置 | `0x03` CTRL2 | `0x23` | 量程 ±8g（aFS=010）+ ODR 1000Hz（aODR=0011） |
| 陀螺配置 | `0x04` CTRL3 | `0x53` | 量程 ±512dps + ODR 1000Hz（本方案不读陀螺，仅保留） |
| 滤波 | `0x06` CTRL5 | `0x11` | 开加速度 / 陀螺低通 |
| 使能 | `0x08` CTRL7 | `0x03` | aEN=1, gEN=1 |

数据输出：`0x35` 起连续 6 字节 = AX_L/AX_H/AY_L/AY_H/AZ_L/AZ_H，
量程 ±8g 对应 **4096 LSB/g**（所以 1g ≈ 4096 counts）。

I2C 地址：**自动探测**。QMI8658 的 SA0 悬空或接高为 `0x6A`，接低为 `0x6B`；
固件先试 `0x6A` 再试 `0x6B`，以 `WHO_AM_I(0x00) == 0x05` 判定，两种板子都能跑。

### 4.2 姿态判定

1. **坐标补偿**：读出的 X/Y 先按 `SETROT` 值旋转，把「传感器装歪/装反」从算法里抵消掉；
2. **低通**：`EMA_ALPHA=0.12`，20Hz 采样，抑制手抖和桌子震动；
3. **角度**：`ang = atan2(-gx, -gy) - zero`，归一化到 ±180°（`SETZERO` 用来扣掉安装零点）；
4. **四象限 + 迟滞**：与当前象限中心偏差超过 `HYST_DEG=55°` 才考虑换象限（迟滞带 55°→避免在 45° 边界反复跳变）；
5. **稳定判定**：新象限连续 `STABLE_SAMPLES=6` 帧（≈300ms）才认账，输出 `stable:1`。

### 4.3 串口协议（与 Windows 端完全兼容，无需改动）

115200 8N1，每行一个 JSON：

```json
{"hello":"tilt-qmi","ver":1,"imu":1,"addr":"0x6A","gnorm":1.02,"rot":0,"zero":0.00}
{"t":123456,"seq":1,"q":0,"deg":0,"stable":1,"ang":2.3,"gx":0.021,"gy":-0.998,"gz":0.041}
{"cmd":"SETROT","ok":1,"rot":180}
```

| 字段 | 含义 |
|---|---|
| `hello` | 上电握手，`imu:1` 表示传感器在，`gnorm` 是重力模长（应 ≈1.00） |
| `deg` | 建议的显示方向：0 / 90 / 180 / 270 |
| `q` | 象限 0..3 |
| `stable` | 是否已稳定（Windows 端只认 `stable:1`） |
| `ang` | 当前倾角（含零点补偿） |
| `gx/gy/gz` | 低通后的三轴加速度，单位 g，排障用 |

下行命令（串口监视器直接敲，回车发送）：

| 命令 | 作用 |
|---|---|
| `SETROT 0/90/180/270` | 设置安装旋转补偿，掉电保存（装反了就发 180） |
| `SETZERO <角度>` | 设置零点，掉电保存 |
| `GET` | 回读当前配置 |
| `RESET` | 配置清回默认（rot=0, zero=0） |

### 4.4 关键参数（觉得太灵敏/太迟钝就改这几个）

| 常量 | 默认 | 作用 |
|---|---|---|
| `HYST_DEG` | 55.0 | 迟滞角，越小越灵敏、越大越稳 |
| `STABLE_SAMPLES` | 6 | 稳定帧数，配合 20Hz 约 300ms |
| `EMA_ALPHA` | 0.12 | 低通系数，越小越平滑但越迟钝 |
| `REPORT_HZ` | 10 | 上报频率 |
| `USE_LCD` | false | 改 true 后屏上显示角度（需装 Arduino_GFX） |
| `ACC_SWAP_BYTES` | false | 读数明显不对时才改 true（见 FAQ） |

---

## 5. 部署步骤

### 5.1 装 Arduino 环境

1. Arduino IDE 2.x → 首选项 → 附加开发板管理器网址加：
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
2. 开发板管理器搜 `esp32`，装 **Espressif Systems 的 esp32**（3.x 任一版本可用）。
3. 打开 `firmware/waveshare_s3_lcd_128/waveshare_s3_lcd_128.ino`。

### 5.2 选对开发板参数（这步错了会「烧录成功但串口没输出」）

| 选项 | 值 |
|---|---|
| Board | **ESP32S3 Dev Module** |
| Flash Size | 16MB (128Mb) |
| PSRAM | OPI PSRAM（该板为 2MB 叠封，若选项里没有就选 Enabled） |
| Partition Scheme | 16M Flash (3MB APP/9.9MB FATFS) 或 Default 16MB |
| **USB CDC On Boot** | **Disabled** ← 关键 |
| Upload Speed | 921600（不稳定就降 460800） |
| Port | 插上板子后出现的 COM 口 |

> 为什么必须 Disabled：这块板的 USB 是 CH343P 接 UART0，不是原生 USB。
> 若开了 CDC On Boot，`Serial` 会输出到不存在的原生 USB，你会在串口监视器里看到一片空白。

### 5.3 烧录

点上传。若提示等待连接，按住 **BOOT** 键再点一下 **RESET** 进入下载模式（板上有自动下载电路，通常不需要手动）。

### 5.4 上电自检

打开串口监视器（115200），应看到：

```json
{"hello":"tilt-qmi","ver":1,"imu":1,"addr":"0x6A","gnorm":1.02,...}
{"t":..., "q":0,"deg":0,"stable":1,"ang":0.5,"gx":0.02,"gy":-0.99,"gz":0.04}
```

判断标准：

| 看到什么 | 说明 |
|---|---|
| `imu:1` + `gnorm` 在 0.95~1.05 | 正常，传感器读数可信 |
| `imu:0` | 传感器没认到（几乎不会是接线问题，这块板是板内连接），检查是不是买到了不带 IMU 的版本 |
| `gnorm` 明显偏离 1（如 0.2、3.0） | 字节序或量程不匹配，把 `ACC_SWAP_BYTES` 改成 `true` 重烧 |
| `addr:"0x6B"` | 正常，说明这块板的 SA0 接地，不影响使用 |

### 5.5 Windows 端（复用原方案，改一行都行但建议改）

```powershell
cd C:\Users\Ander\Doubao\chats\2026-11-10\new-chat\display-auto-rotate

python -m pip install pyserial              # 只装一次
python tools\probe_display.py               # 确认显卡支持旋转（只读）
python host\calibrate.py --port COM7        # 标定安装角，自动写入 SETROT/SETZERO
python host\auto_rotate_service.py --port COM7
```

确认可用后注册开机自启：

```powershell
pwsh -File host\install_task.ps1
```

`host\config.json` 里把 `port` 从 `"auto"` 改成实际口号（如 `"COM7"`），避免以后插了别的串口设备抢跑。

---

## 6. 同步链路长什么样

![系统连接图](系统连接图-微雪S3-LCD-1.28.png)

```
[显示器背面] 微雪 ESP32-S3-LCD-1.28（板载 QMI8658）
        │  USB-C（CH343P → UART0）
        ▼
[电脑] COMx 115200 → Python 服务（读 JSON、防抖、冷却）→ ChangeDisplaySettingsExW
        ▼
      屏幕方向 0 / 90 / 180 / 270
```

实测本机（AMD Radeon 780M，2560×1600@60Hz）一次旋转耗时 **0.12 秒**，分辨率自动横竖互换。

---

## 7. 可选：让圆屏显示当前角度

板子自带屏幕，不用有点浪费。开启方法：

1. 库管理器搜 `GFX Library for Arduino`（moononournation 出品），安装；
2. 固件顶部把 `static const bool USE_LCD = false;` 改成 `true`；
3. 重新烧录。

屏幕上会显示大号角度数字和左下角 IMU 地址；绿色表示姿态稳定，红色表示正在变化。

> 不开屏时固件会主动把 GPIO40（背光）拉低，避免屏幕常亮白白耗电。

---

## 8. 标定（只在第一次做）

`calibrate.py` 会读 2 秒数据并自动算：

- 传感器相对于屏幕的**安装旋转角**（贴歪了 30° 也能纠回来）→ 下发 `SETROT`；
- 屏幕正放时的**零点偏差** → 下发 `SETZERO`。

两个值都写进 Flash，掉电不丢。以后挪位置重跑一次即可。

---

## 9. 常见问题

**串口监视器一片空白**
`USB CDC On Boot` 没设成 Disabled。这是这块板最常见的坑。

**`imu:0`**
基本不可能是接线问题（板内已连接）。先确认买的是带 IMU 的版本（SKU 26541 是带的），
再检查是不是把 `I2C_SDA_PIN/SCL_PIN` 改成了别的值（应为 6 / 7）。

**`gnorm` 不在 0.95~1.05**
固件里 `ACC_SWAP_BYTES` 改成 `true` 重烧。两种字节序必有一种对。

**屏幕方向反了（该竖的横了）**
传感器贴反了。串口发 `SETROT 180` 即可，不用重新烧录、不用拆下来。

**转得太频繁 / 太迟钝**
调 `HYST_DEG`（55 → 65 更稳，45 更灵敏）和 `STABLE_SAMPLES`（6 → 8 更稳）。

**Windows 报 `DISP_CHANGE_BADMODE`**
宽高没交换，`display_ctrl.py` 已处理；若仍报错，说明这块显卡确实不支持该方向。

**转了但延迟明显**
链路是 300ms 稳定判定 + 400ms 服务确认 + 120ms 执行，合计约 0.8s，属正常。
想更快就把 `STABLE_SAMPLES` 降 4、`confirm_ms` 降 200。

**"-B" 变体和文档页的差异**
官方文档页对应 SKU 26541（基础版：带 IMU、16MB Flash、2MB PSRAM）。
`-B` 后缀通常是包装/配件差异（如是否带排针、是否带电池），**主控与 IMU 配置一致**。
拿到手后看板子背面丝印：有 `QMI8658` 就按本文档走；万一丝印里没有 IMU 芯片，
说明买到的是不带 IMU 的减配版，需要外接 MPU6050（接线见 `接线图-MPU6050-ESP32.png`，并改固件顶部 I2C 引脚与地址）。

---

## 10. 三条路线怎么选

| | 本方案（微雪板 + 串口） | 方案 A（通用 ESP32 + MPU6050） | 方案 B（HID 键盘） |
|---|---|---|---|
| Windows 跑程序 | 是（Python 服务） | 是 | **否** |
| 硬件复杂度 | **最低：1 块板 + 1 根线** | 板 + 传感器 + 4 根线 | 需带原生 USB 的 S3 板 |
| 依赖显卡驱动热键 | 否 | 否 | **是**（AMD 默认关闭，需手动开） |
| 可靠性 | **高**（有返回码，可查询状态） | 高 | 低（静默失败，无法指定显示器） |
| 能否进 BIOS / 锁屏生效 | 否 | 否 | 是（键盘层，更底层） |

**结论**：手上已经有这块微雪板 → 直接走本方案。
如果你最在意「Windows 零程序」且愿意换板 → 换带原生 USB 的 S3 板走方案 B。

---

## 11. 目录

```
display-auto-rotate/
├─ firmware/
│  ├─ waveshare_s3_lcd_128/            ← 本方案固件（QMI8658，微雪板专用）
│  │  └─ waveshare_s3_lcd_128.ino
│  ├─ tilt_sensor_esp32/               ← 通用 ESP32 + MPU6050（方案 A）
│  └─ tilt_sensor_hid_s3/              ← HID 键盘版（方案 B，需原生 USB 板）
├─ host/
│  ├─ display_ctrl.py                  ← 旋转核心（三版通用）
│  ├─ auto_rotate_service.py           ← 常驻服务（三版通用）
│  ├─ calibrate.py                     ← 标定向导
│  ├─ install_task.ps1                 ← 注册开机自启
│  └─ config.json
├─ tools/
│  ├─ probe_display.py                 ← 只读探测显卡支持
│  ├─ test_rotate.py                   ← 带看门狗的旋转实测
│  └─ ...
├─ 方案-微雪S3-LCD-1.28.md             ← 本文档
├─ 方案-显示器方向自动旋转.md           ← 方案 A
├─ 方案-HID键盘版.md                   ← 方案 B
├─ 系统连接图-微雪S3-LCD-1.28.png
└─ README.md
```
