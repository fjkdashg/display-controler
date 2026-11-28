/*
 * waveshare_s3_lcd_128.ino
 * 微雪 ESP32-S3-LCD-1.28（SKU 26541）显示器姿态传感器固件
 *
 * 硬件要点（与通用 ESP32-S3 板完全不同，务必先看）
 *   - 板载 QMI8658 六轴 IMU，I2C 固定走 GPIO6(SDA) / GPIO7(SCL)，不需要外接 MPU6050
 *   - USB-C 口是 CH343P 转 UART（接 SoC 的 GPIO43/44），不是原生 USB
 *     → 因此本板无法枚举成 HID 键盘，只能走「串口 + Windows 服务」方案
 *     → Arduino 里 "USB CDC On Boot" 必须保持 Disabled，否则 Serial 会走到原生 USB，CH343P 口没输出
 *   - 板载 GC9A01A 1.28" 圆屏 240x240，SPI：DC=8 CS=9 CLK=10 MOSI=11 RST=12 BL=40
 *   - 电池电压检测 GPIO1（本工程未使用）
 *
 * 输出：UART0 115200，每行一个 JSON，协议与项目里 Windows 服务完全一致
 * 可选：USE_LCD=1 时在圆屏上显示实时角度与方向（需在库管理器装 "GFX Library for Arduino"）
 */

#include <Wire.h>
#include <math.h>
#include <Preferences.h>

// ================= 板级引脚（微雪 ESP32-S3-LCD-1.28）=================
static const int I2C_SDA_PIN = 6;
static const int I2C_SCL_PIN = 7;
static const int LCD_BL_PIN  = 40;
static const int LED_PIN     = -1;

// ================= 功能开关 =================
static const int  SAMPLE_HZ      = 20;
static const float EMA_ALPHA     = 0.12f;
static const float HYST_DEG      = 55.0f;
static const int  STABLE_SAMPLES = 6;
static const int  REPORT_HZ      = 10;
static const long SERIAL_BAUD    = 115200;
static const bool USE_LCD        = false;   // 装好 Arduino_GFX 后可改 true

// QMI8658 默认量程 ±8g，灵敏度 4096 LSB/g
static const float ACC_LSB_PER_G = 4096.0f;

// 若读数明显不对（重力模长远离 1.0），把这里改成 true 试试字节序
static const bool ACC_SWAP_BYTES = false;

// ================= QMI8658 寄存器 =================
static const uint8_t QMI_ADDR_A   = 0x6A;   // SA0 悬空/接高
static const uint8_t QMI_ADDR_B   = 0x6B;   // SA0 接低
static const uint8_t REG_WHO_AM_I = 0x00;
static const uint8_t REG_CTRL1    = 0x02;
static const uint8_t REG_CTRL2    = 0x03;
static const uint8_t REG_CTRL3    = 0x04;
static const uint8_t REG_CTRL5    = 0x06;
static const uint8_t REG_CTRL7    = 0x08;
static const uint8_t REG_RESET    = 0x60;
static const uint8_t REG_AX_L     = 0x35;   // 0x35..0x3A 连续 6 字节

// ================= 运行状态 =================
static Preferences prefs;
static uint8_t g_addr = QMI_ADDR_A;
static int   g_install_rot = 0;
static float g_zero_deg    = 0.0f;

static float fgx = 0, fgy = 0, fgz = 0;
static bool  filt_init = false;
static int   cur_q = 0;
static int   cand_q = 0;
static int   cand_cnt = 0;
static bool  stable = true;
static float last_g_norm = 1.0f;
static unsigned long last_sample_ms = 0;
static unsigned long last_report_ms = 0;
static unsigned long seq = 0;
static String cmd_buf;

// ================= I2C 基础 =================
static bool i2c_write(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(g_addr);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission() == 0;
}

static bool i2c_read(uint8_t reg, uint8_t *buf, uint8_t len) {
  Wire.beginTransmission(g_addr);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((uint8_t)g_addr, len) != len) return false;
  for (uint8_t i = 0; i < len; i++) buf[i] = Wire.read();
  return true;
}

/* 探测 I2C 地址：谁回 WHO_AM_I = 0x05 就是它 */
static uint8_t probe_addr() {
  for (uint8_t a : {QMI_ADDR_A, QMI_ADDR_B}) {
    g_addr = a;
    uint8_t who = 0;
    if (i2c_read(REG_WHO_AM_I, &who, 1) && who == 0x05) return a;
  }
  return 0;
}

static bool qmi_begin() {
  if (probe_addr() == 0) return false;

  i2c_write(REG_RESET, 0xB0);   // 软复位
  delay(20);

  // CTRL1: bit6 ADDR_AI=1（地址自增，才能 burst 读），BE=0 小端
  i2c_write(REG_CTRL1, 0x40);
  // CTRL2: aFS=±8g (010) | aODR=1000Hz (0011)
  i2c_write(REG_CTRL2, 0x23);
  // CTRL3: gFS=±512dps | gODR=1000Hz
  i2c_write(REG_CTRL3, 0x53);
  // CTRL5: 开启加速度/陀螺低通滤波
  i2c_write(REG_CTRL5, 0x11);
  // CTRL7: aEN=1, gEN=1
  i2c_write(REG_CTRL7, 0x03);
  delay(60);
  return true;
}

static float norm180(float a) {
  return fmodf(a + 540.0f, 360.0f) - 180.0f;
}

/* 读加速度 → 坐标补偿 → 低通 */
static bool qmi_sample(float *gx, float *gy, float *gz) {
  uint8_t raw[6];
  if (!i2c_read(REG_AX_L, raw, 6)) return false;

  int16_t rx, ry, rz;
  if (ACC_SWAP_BYTES) {
    rx = (int16_t)((raw[0] << 8) | raw[1]);
    ry = (int16_t)((raw[2] << 8) | raw[3]);
    rz = (int16_t)((raw[4] << 8) | raw[5]);
  } else {
    rx = (int16_t)((raw[1] << 8) | raw[0]);
    ry = (int16_t)((raw[3] << 8) | raw[2]);
    rz = (int16_t)((raw[5] << 8) | raw[4]);
  }

  float ax = rx / ACC_LSB_PER_G;
  float ay = ry / ACC_LSB_PER_G;
  float az = rz / ACC_LSB_PER_G;

  float r = -g_install_rot * (float)DEG_TO_RAD;
  float c = cosf(r), s = sinf(r);
  float sx = ax * c - ay * s;
  float sy = ax * s + ay * c;

  if (!filt_init) { fgx = sx; fgy = sy; fgz = az; filt_init = true; }
  fgx += EMA_ALPHA * (sx - fgx);
  fgy += EMA_ALPHA * (sy - fgy);
  fgz += EMA_ALPHA * (az - fgz);

  *gx = fgx; *gy = fgy; *gz = fgz;
  last_g_norm = sqrtf(fgx * fgx + fgy * fgy + fgz * fgz);
  return true;
}

static void print_config() {
  Serial.printf("{\"cfg\":{\"rot\":%d,\"zero\":%.2f,\"addr\":\"0x%02X\"}}\n",
                g_install_rot, g_zero_deg, g_addr);
}

static void handle_cmd(String s) {
  s.trim();
  if (!s.length()) return;
  if (s.startsWith("SETROT")) {
    int v = s.substring(6).toInt();
    if (v == 0 || v == 90 || v == 180 || v == 270) {
      g_install_rot = v; prefs.putInt("rot", v);
      Serial.printf("{\"cmd\":\"SETROT\",\"ok\":1,\"rot\":%d}\n", v);
    } else Serial.println("{\"cmd\":\"SETROT\",\"ok\":0}");
  } else if (s.startsWith("SETZERO")) {
    float v = s.substring(7).toFloat();
    if (v > -180 && v < 180) {
      g_zero_deg = v; prefs.putFloat("zero", v);
      Serial.printf("{\"cmd\":\"SETZERO\",\"ok\":1,\"zero\":%.2f}\n", v);
    } else Serial.println("{\"cmd\":\"SETZERO\",\"ok\":0}");
  } else if (s.startsWith("GET")) {
    print_config();
  } else if (s.startsWith("RESET")) {
    g_install_rot = 0; g_zero_deg = 0;
    prefs.putInt("rot", 0); prefs.putFloat("zero", 0.0f);
    Serial.println("{\"cmd\":\"RESET\",\"ok\":1}");
  }
}

#if USE_LCD
#include "Arduino_GFX_Library.h"
static Arduino_DataBus *lcd_bus =
    new Arduino_ESP32SPI(8 /*DC*/, 9 /*CS*/, 10 /*SCK*/, 11 /*MOSI*/, -1 /*MISO*/);
static Arduino_GFX *gfx = new Arduino_GC9A01(lcd_bus, 12 /*RST*/, 0 /*rotation*/, true /*IPS*/);

static void lcd_begin() {
  pinMode(LCD_BL_PIN, OUTPUT);
  digitalWrite(LCD_BL_PIN, HIGH);
  gfx->begin();
  gfx->fillScreen(0x0000);
}

static void lcd_show(int deg, float ang, bool ok) {
  uint16_t color = ok ? 0x07E0 : 0xF800;
  gfx->fillScreen(0x0000);
  gfx->setTextColor(color);
  gfx->setTextSize(6);
  gfx->setCursor(40, 80);
  gfx->print(deg);
  gfx->print((char)176);   // °
  gfx->setTextSize(2);
  gfx->setTextColor(0xFFFF);
  gfx->setCursor(30, 150);
  gfx->print("angle ");
  gfx->print((int)ang);
  gfx->print((char)176);
  gfx->setCursor(30, 180);
  gfx->print("QMI8658 0x");
  gfx->print(g_addr, HEX);
}
#endif

void setup() {
  Serial.begin(SERIAL_BAUD);

  // 背光先关掉，省得没初始化屏也常亮
  pinMode(LCD_BL_PIN, OUTPUT);
  digitalWrite(LCD_BL_PIN, LOW);

  prefs.begin("tilt", false);
  g_install_rot = prefs.getInt("rot", 0);
  g_zero_deg    = prefs.getFloat("zero", 0.0f);

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN, 400000);
  bool ok = qmi_begin();

#if USE_LCD
  lcd_begin();
#endif

  // 重力模长自检：正常应在 0.95~1.05 之间
  float gx, gy, gz;
  float gnorm = 0;
  if (ok) {
    delay(50);
    if (qmi_sample(&gx, &gy, &gz)) gnorm = last_g_norm;
  }

  Serial.printf("{\"hello\":\"tilt-qmi\",\"ver\":1,\"imu\":%d,\"addr\":\"0x%02X\","
                "\"gnorm\":%.2f,\"rot\":%d,\"zero\":%.2f}\n",
                ok ? 1 : 0, g_addr, gnorm, g_install_rot, g_zero_deg);

  if (!ok) stable = false;

#if USE_LCD
  lcd_show(0, 0, ok);
#endif
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') { if (cmd_buf.length()) { handle_cmd(cmd_buf); cmd_buf = ""; } }
    else if (cmd_buf.length() < 48) cmd_buf += c;
  }

  unsigned long now = millis();
  if (now - last_sample_ms < (unsigned long)(1000 / SAMPLE_HZ)) return;
  last_sample_ms = now;

  float gx, gy, gz;
  if (!qmi_sample(&gx, &gy, &gz)) return;

  float ang = norm180(atan2f(-gx, -gy) * (float)RAD_TO_DEG - g_zero_deg);

  float center = cur_q * 90.0f;
  int q_new = (fabsf(norm180(ang - center)) > HYST_DEG)
                  ? ((int)lroundf(ang / 90.0f)) : cur_q;
  q_new = ((q_new % 4) + 4) % 4;

  if (q_new == cur_q) {
    cand_cnt = 0;
    stable = true;
  } else {
    if (q_new == cand_q) cand_cnt++;
    else { cand_q = q_new; cand_cnt = 1; stable = false; }
    if (cand_cnt >= STABLE_SAMPLES) {
      cur_q = cand_q;
      stable = true;
      cand_cnt = 0;
      last_report_ms = 0;
    }
  }

  if (now - last_report_ms >= (unsigned long)(1000 / REPORT_HZ)) {
    last_report_ms = now;
    seq++;
    Serial.printf("{\"t\":%lu,\"seq\":%lu,\"deg\":%d,\"q\":%d,\"stable\":%d,"
                  "\"ang\":%.1f,\"gx\":%.3f,\"gy\":%.3f,\"gz\":%.3f}\n",
                  now, seq, cur_q * 90, cur_q, stable ? 1 : 0, ang, gx, gy, gz);
#if USE_LCD
    lcd_show(cur_q * 90, ang, stable);
#endif
  }
}
