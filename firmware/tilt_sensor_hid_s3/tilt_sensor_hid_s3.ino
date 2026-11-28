/*
 * tilt_sensor_hid_s3.ino
 * 显示器姿态 → USB HID 键盘快捷键（Windows 端不运行任何程序）
 *
 * ★ 必须用 ESP32-S3（或 ESP32-S2）。ESP32-C3 的 USB 只有 Serial/JTAG，
 *   没有 USB OTG，无法枚举成 HID 键盘，这条方案在 C3 上不成立。
 *
 * 发送的快捷键（按用户定义，绝对语义）：
 *     Ctrl + Alt + ↑   恢复横屏      → 0°
 *     Ctrl + Alt + →   顺时针 90°   → 90°
 *     Ctrl + Alt + ↓   倒置 180°    → 180°
 *     Ctrl + Alt + ←   逆时针 90°   → 270°
 *
 * USB 复合设备：HID Keyboard + CDC Serial（Serial 只用于标定/看日志，不参与运行）
 *   Arduino IDE 设置：开发板 ESP32S3 Dev Module，USB CDC On Boot = Enabled
 *
 * 依赖：仅 Arduino 自带 Wire / Preferences / USB / USBHIDKeyboard
 */

#include <Wire.h>
#include <math.h>
#include <Preferences.h>
#include <USB.h>
#include <USBHIDKeyboard.h>

USBHIDKeyboard Keyboard;

// ================= 可调参数 =================
static const int   I2C_SDA_PIN   = 8;       // ESP32-S3-Zero / SuperMini：8/9（以丝印为准）
static const int   I2C_SCL_PIN   = 9;
static const uint8_t MPU_ADDR    = 0x68;    // AD0 接地
static const int   LED_PIN       = -1;      // 板载 LED，-1 不用；WS2812 板型需另配库

static const int   SAMPLE_HZ     = 20;
static const float EMA_ALPHA     = 0.12f;   // 低通，20Hz 下 τ≈0.4s
static const float HYST_DEG      = 55.0f;   // 距当前方向中心 55° 内不切换
static const int   STABLE_SAMPLES= 6;       // 连续 6 帧 ≈300ms 同象限才认为稳定
static const int   KEY_GAP_MS    = 1200;    // 两次发键最小间隔

// 上电先发一次 Ctrl+Alt+↑ 把屏幕归零，建立「屏幕=0°」这个确定基线。
// 若你的显示器常年竖放、不想开机闪一下，改成 false。
static const bool  RESET_ON_BOOT = true;

// 发送策略：
//   false = 单键直发（快，按你定义的绝对语义，屏幕闪一次）
//   true  = 两段式（先发 ↑ 归零，再发目标键；驱动若是「相对旋转」语义也不会错，但会闪两次）
static const bool  TWO_STAGE    = false;

static const bool  ENABLE_LOG    = true;

// ================= MPU6050 寄存器 =================
static const uint8_t REG_SMPLRT_DIV   = 0x19;
static const uint8_t REG_CONFIG       = 0x1A;
static const uint8_t REG_GYRO_CONFIG  = 0x1B;
static const uint8_t REG_ACCEL_CONFIG = 0x1C;
static const uint8_t REG_ACCEL_XOUT_H = 0x3B;
static const uint8_t REG_PWR_MGMT_1   = 0x6B;
static const uint8_t REG_WHO_AM_I     = 0x75;

static Preferences prefs;
static int   g_install_rot = 0;
static float g_zero_deg    = 0.0f;

static float fgx = 0, fgy = 0, fgz = 0;
static bool  filt_init = false;
static int   cur_q = 0;
static int   cand_q = 0;
static int   cand_cnt = 0;
static bool  stable = true;
static unsigned long last_sample_ms = 0;
static unsigned long last_key_ms = 0;
static unsigned long last_log_ms = 0;
static String cmd_buf;

// ================= MPU6050 =================
static bool mpu_write(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg); Wire.write(val);
  return Wire.endTransmission() == 0;
}

static bool mpu_read_bytes(uint8_t reg, uint8_t *buf, uint8_t len) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((uint8_t)MPU_ADDR, len) != len) return false;
  for (uint8_t i = 0; i < len; i++) buf[i] = Wire.read();
  return true;
}

static bool mpu_begin() {
  uint8_t who = 0;
  if (!mpu_read_bytes(REG_WHO_AM_I, &who, 1)) return false;
  if (who != 0x68 && who != 0x70 && who != 0x71 && who != 0x73) return false;
  mpu_write(REG_PWR_MGMT_1, 0x80); delay(100);
  mpu_write(REG_PWR_MGMT_1, 0x01); delay(20);
  mpu_write(REG_CONFIG, 0x03);
  mpu_write(REG_SMPLRT_DIV, 49);
  mpu_write(REG_GYRO_CONFIG, 0x00);
  mpu_write(REG_ACCEL_CONFIG, 0x00);
  delay(50);
  return true;
}

static float norm180(float a) {
  return fmodf(a + 540.0f, 360.0f) - 180.0f;
}

static bool mpu_sample(float *gx, float *gy, float *gz) {
  uint8_t raw[6];
  if (!mpu_read_bytes(REG_ACCEL_XOUT_H, raw, 6)) return false;
  float ax = ((int16_t)(raw[0] << 8 | raw[1])) / 16384.0f;
  float ay = ((int16_t)(raw[2] << 8 | raw[3])) / 16384.0f;
  float az = ((int16_t)(raw[4] << 8 | raw[5])) / 16384.0f;

  float r = -g_install_rot * (float)DEG_TO_RAD;
  float c = cosf(r), s = sinf(r);
  float sx = ax * c - ay * s;
  float sy = ax * s + ay * c;

  if (!filt_init) { fgx = sx; fgy = sy; fgz = az; filt_init = true; }
  fgx += EMA_ALPHA * (sx - fgx);
  fgy += EMA_ALPHA * (sy - fgy);
  fgz += EMA_ALPHA * (az - fgz);

  *gx = fgx; *gy = fgy; *gz = fgz;
  return true;
}

// ================= 按键 =================
static uint8_t dir_key(int q) {
  switch (q) {
    case 0:  return KEY_UP_ARROW;
    case 1:  return KEY_RIGHT_ARROW;
    case 2:  return KEY_DOWN_ARROW;
    default: return KEY_LEFT_ARROW;
  }
}

/* 发一次 Ctrl+Alt+<k>。press 之间留 8ms，Windows 的 HID 解析才稳。 */
static void tap_dir(uint8_t k) {
  Keyboard.press(KEY_LEFT_CTRL); delay(8);
  Keyboard.press(KEY_LEFT_ALT);  delay(8);
  Keyboard.press(k);             delay(60);
  Keyboard.releaseAll();         delay(80);
}

static void send_dir(int q) {
  if (ENABLE_LOG) Serial.printf("{\"send\":%d,\"deg\":%d}\n", q, q * 90);
  if (TWO_STAGE && q != 0) {
    tap_dir(KEY_UP_ARROW);     // 先归零
    delay(350);                // 等屏幕重绘完再发第二键
  }
  tap_dir(dir_key(q));
  last_key_ms = millis();
}

static void print_config() {
  if (ENABLE_LOG) Serial.printf("{\"cfg\":{\"rot\":%d,\"zero\":%.2f,\"two_stage\":%d}}\n",
                                g_install_rot, g_zero_deg, TWO_STAGE ? 1 : 0);
}

static void handle_cmd(String s) {
  s.trim();
  if (!s.length()) return;
  if (s.startsWith("SETROT")) {
    int v = s.substring(6).toInt();
    if (v == 0 || v == 90 || v == 180 || v == 270) {
      g_install_rot = v; prefs.putInt("rot", v);
      if (ENABLE_LOG) Serial.printf("{\"cmd\":\"SETROT\",\"ok\":1,\"rot\":%d}\n", v);
    } else if (ENABLE_LOG) {
      Serial.println("{\"cmd\":\"SETROT\",\"ok\":0}");
    }
  } else if (s.startsWith("SETZERO")) {
    float v = s.substring(7).toFloat();
    if (v > -180 && v < 180) {
      g_zero_deg = v; prefs.putFloat("zero", v);
      if (ENABLE_LOG) Serial.printf("{\"cmd\":\"SETZERO\",\"ok\":1,\"zero\":%.2f}\n", v);
    } else if (ENABLE_LOG) {
      Serial.println("{\"cmd\":\"SETZERO\",\"ok\":0}");
    }
  } else if (s.startsWith("TEST")) {
    int q = s.substring(4).toInt();
    send_dir(q);                       // 手动触发一次发键，用于验证快捷键
  } else if (s.startsWith("GET")) {
    print_config();
  } else if (s.startsWith("RESET")) {
    g_install_rot = 0; g_zero_deg = 0;
    prefs.putInt("rot", 0); prefs.putFloat("zero", 0.0f);
    if (ENABLE_LOG) Serial.println("{\"cmd\":\"RESET\",\"ok\":1}");
  }
}

void setup() {
  Serial.begin(115200);
  prefs.begin("tilt", false);
  g_install_rot = prefs.getInt("rot", 0);
  g_zero_deg    = prefs.getFloat("zero", 0.0f);

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.setClock(400000);
  bool ok = mpu_begin();

  Keyboard.begin();
  USB.begin();               // 枚举 HID 键盘 + CDC 复合设备
  delay(2000);               // 给 Windows 装 HID 驱动的时间，别在这期间发键

  if (ENABLE_LOG)
    Serial.printf("{\"hello\":\"tilt-hid\",\"ver\":1,\"mpu\":%d,\"rot\":%d,"
                  "\"zero\":%.2f,\"reset\":%d,\"two_stage\":%d}\n",
                  ok ? 1 : 0, g_install_rot, g_zero_deg,
                  RESET_ON_BOOT ? 1 : 0, TWO_STAGE ? 1 : 0);

  if (RESET_ON_BOOT) {
    tap_dir(KEY_UP_ARROW);   // 建立「屏幕 = 0°」基线
    last_key_ms = millis();
    cur_q = 0;
  } else {
    cur_q = 0;               // 交给第一次稳定判定去对齐
  }
  if (!ok) stable = false;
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
  if (!mpu_sample(&gx, &gy, &gz)) return;

  float ang = norm180(atan2f(-gx, -gy) * (float)RAD_TO_DEG - g_zero_deg);

  float center = cur_q * 90.0f;
  int q_new = (fabsf(norm180(ang - center)) > HYST_DEG) ? (int)lroundf(ang / 90.0f) : cur_q;
  q_new = ((q_new % 4) + 4) % 4;

  if (q_new == cur_q) {
    cand_cnt = 0;
    stable = true;
  } else {
    if (q_new == cand_q) cand_cnt++;
    else { cand_q = q_new; cand_cnt = 1; stable = false; }

    if (cand_cnt >= STABLE_SAMPLES) {
      int target = cand_q;
      cur_q = target;
      stable = true;
      cand_cnt = 0;
      if (now - last_key_ms >= (unsigned long)KEY_GAP_MS) {
        send_dir(target);
      } else {
        if (ENABLE_LOG) Serial.printf("{\"skip\":\"cooldown\",\"deg\":%d}\n", target * 90);
      }
    }
  }

  if (LED_PIN >= 0) digitalWrite(LED_PIN, (millis() / 500) % 2 ? HIGH : LOW);

  if (ENABLE_LOG && now - last_log_ms >= 1000) {
    last_log_ms = now;
    Serial.printf("{\"deg\":%d,\"stable\":%d,\"ang\":%.1f}\n", cur_q * 90, stable ? 1 : 0, ang);
  }
}
