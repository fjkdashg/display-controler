/*
 * tilt_sensor_esp32.ino
 * 显示器姿态传感器固件 —— ESP32 系列 + MPU6050（GY-521 模块）
 *
 * 设计要点
 *  - 零第三方库：只用 Arduino 自带的 Wire + Preferences，直接读写 MPU6050 寄存器。
 *  - 只输出「屏幕绕法线旋转了多少度」，不输出欧拉角，俯仰不影响判定。
 *  - 四象限 + 55° 迟滞 + 连续 6 次采样一致才判定稳定，杜绝抖动误触发。
 *  - 支持串口在线标定（改安装角度/零点并存 NVS），装歪了不用重新烧录。
 *
 * 坐标系约定（务必按此安装，否则用 SETROT 命令补偿）
 *    传感器贴显示器背面，PCB 的 X 轴指向「屏幕右方」，Y 轴指向「屏幕上方」，
 *    Z 轴指向屏幕内部。屏幕上边缘朝上、屏幕正放时，重力沿 -Y 方向。
 *    angle = atan2(-gx, -gy)  → 正放 0°，右转 +90°，倒置 ±180°，左转 -90°。
 *
 * 串口命令（每行一条，\n 结尾）
 *    SETROT 0|90|180|270   安装旋转补偿，保存到 NVS
 *    SETZERO <角度>         零点微调，例：SETZERO 2.5，保存到 NVS
 *    GET                    打印当前配置
 *    RESET                  恢复默认配置
 */

#include <Wire.h>
#include <math.h>
#include <Preferences.h>

// ================= 可调参数 =================
static const int   I2C_SDA_PIN   = 8;      // ESP32-C3 SuperMini: 8/9；ESP32 DevKit: 21/22
static const int   I2C_SCL_PIN   = 9;
static const uint8_t MPU_ADDR    = 0x68;   // AD0 接地=0x68，接 3V3=0x69
static const int   LED_PIN       = -1;     // 板载 LED 引脚，-1 表示不用
static const int   SAMPLE_HZ     = 20;
static const float EMA_ALPHA     = 0.12f;  // 一阶低通，20Hz 下约 0.4s 时间常数
static const float HYST_DEG      = 55.0f;  // 距当前方向中心 55° 内不切换
static const int   STABLE_SAMPLES= 6;      // 连续 6 次(≈300ms)同象限 → stable
static const int   REPORT_HZ     = 10;
static const bool  MIRROR_X      = false;  // 传感器镜像安装时置 true
static const long  SERIAL_BAUD   = 115200;

// ================= MPU6050 寄存器 =================
static const uint8_t REG_SMPLRT_DIV   = 0x19;
static const uint8_t REG_CONFIG       = 0x1A;
static const uint8_t REG_GYRO_CONFIG  = 0x1B;
static const uint8_t REG_ACCEL_CONFIG = 0x1C;
static const uint8_t REG_ACCEL_XOUT_H = 0x3B;
static const uint8_t REG_PWR_MGMT_1   = 0x6B;
static const uint8_t REG_WHO_AM_I     = 0x75;

// ================= 运行状态 =================
static Preferences prefs;
static int   g_install_rot = 0;      // 0/90/180/270
static float g_zero_deg    = 0.0f;   // 零点微调

static float fgx = 0, fgy = 0, fgz = 0;
static bool  filt_init = false;
static int   cur_q = 0;
static int   cand_q = 0;
static int   cand_cnt = 0;
static bool  stable = true;
static unsigned long last_sample_ms = 0;
static unsigned long last_report_ms = 0;
static unsigned long seq = 0;
static String cmd_buf;

static bool mpu_write(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  Wire.write(val);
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
  mpu_write(REG_PWR_MGMT_1, 0x80);
  delay(100);
  mpu_write(REG_PWR_MGMT_1, 0x01);
  delay(20);
  mpu_write(REG_CONFIG, 0x03);
  mpu_write(REG_SMPLRT_DIV, 49);
  mpu_write(REG_GYRO_CONFIG, 0x00);
  mpu_write(REG_ACCEL_CONFIG, 0x00);
  delay(50);
  return true;
}

static float norm180(float a) {
  a = fmodf(a + 540.0f, 360.0f) - 180.0f;
  return a;
}

/* 读取加速度 → 坐标变换 → 低通 → 返回屏幕坐标下的重力分量 */
static bool mpu_sample(float *gx, float *gy, float *gz) {
  uint8_t raw[6];
  if (!mpu_read_bytes(REG_ACCEL_XOUT_H, raw, 6)) return false;
  float ax = ((int16_t)(raw[0] << 8 | raw[1])) / 16384.0f;
  float ay = ((int16_t)(raw[2] << 8 | raw[3])) / 16384.0f;
  float az = ((int16_t)(raw[4] << 8 | raw[5])) / 16384.0f;
  if (MIRROR_X) ax = -ax;

  float r = -g_install_rot * (float)DEG_TO_RAD;   // 绕 Z 轴补偿安装旋转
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

static int angle_to_quadrant(float ang) {
  int q = (int)lroundf(ang / 90.0f);
  return ((q % 4) + 4) % 4;
}

static float angle_diff(float a, float b) {
  return norm180(a - b);
}

static void print_config() {
  Serial.printf("{\"cfg\":{\"rot\":%d,\"zero\":%.2f,\"mirror\":%d}}\n",
                g_install_rot, g_zero_deg, MIRROR_X ? 1 : 0);
}

static void handle_cmd(String s) {
  s.trim();
  if (s.length() == 0) return;
  if (s.startsWith("SETROT")) {
    int v = s.substring(6).toInt();
    if (v == 0 || v == 90 || v == 180 || v == 270) {
      g_install_rot = v;
      prefs.putInt("rot", v);
      Serial.printf("{\"cmd\":\"SETROT\",\"ok\":1,\"rot\":%d}\n", v);
    } else {
      Serial.println("{\"cmd\":\"SETROT\",\"ok\":0,\"err\":\"must be 0/90/180/270\"}");
    }
  } else if (s.startsWith("SETZERO")) {
    float v = s.substring(7).toFloat();
    if (v > -180.0f && v < 180.0f) {
      g_zero_deg = v;
      prefs.putFloat("zero", v);
      Serial.printf("{\"cmd\":\"SETZERO\",\"ok\":1,\"zero\":%.2f}\n", v);
    } else {
      Serial.println("{\"cmd\":\"SETZERO\",\"ok\":0,\"err\":\"range -180..180\"}");
    }
  } else if (s.startsWith("GET")) {
    print_config();
  } else if (s.startsWith("RESET")) {
    g_install_rot = 0;
    g_zero_deg = 0.0f;
    prefs.putInt("rot", 0);
    prefs.putFloat("zero", 0.0f);
    Serial.println("{\"cmd\":\"RESET\",\"ok\":1}");
  } else {
    Serial.println("{\"cmd\":\"unknown\"}");
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  if (LED_PIN >= 0) { pinMode(LED_PIN, OUTPUT); digitalWrite(LED_PIN, LOW); }

  prefs.begin("tilt", false);
  g_install_rot = prefs.getInt("rot", 0);
  g_zero_deg    = prefs.getFloat("zero", 0.0f);

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.setClock(400000);
  bool ok = mpu_begin();

  Serial.printf("{\"hello\":\"tilt-sensor\",\"ver\":2,\"mpu\":%d,\"i2c\":[%d,%d],"
                "\"rot\":%d,\"zero\":%.2f,\"mirror\":%d}\n",
                ok ? 1 : 0, I2C_SDA_PIN, I2C_SCL_PIN, g_install_rot, g_zero_deg,
                MIRROR_X ? 1 : 0);
  if (!ok) stable = false;
}

void loop() {
  // ---- 串口命令（非阻塞）----
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (cmd_buf.length()) { handle_cmd(cmd_buf); cmd_buf = ""; }
    } else if (cmd_buf.length() < 48) {
      cmd_buf += c;
    }
  }

  unsigned long now = millis();
  if (now - last_sample_ms < (unsigned long)(1000 / SAMPLE_HZ)) return;
  last_sample_ms = now;

  float gx, gy, gz;
  if (!mpu_sample(&gx, &gy, &gz)) return;

  float ang = norm180(atan2f(-gx, -gy) * (float)RAD_TO_DEG - g_zero_deg);

  float center = cur_q * 90.0f;
  int q_new = (fabsf(angle_diff(ang, center)) > HYST_DEG)
                  ? angle_to_quadrant(ang) : cur_q;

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
      last_report_ms = 0;        // 方向变化立刻上报
    }
  }

  if (LED_PIN >= 0) digitalWrite(LED_PIN, (millis() / 500) % 2 ? HIGH : LOW);

  if (now - last_report_ms >= (unsigned long)(1000 / REPORT_HZ)) {
    last_report_ms = now;
    seq++;
    Serial.printf("{\"t\":%lu,\"seq\":%lu,\"deg\":%d,\"q\":%d,\"stable\":%d,"
                  "\"ang\":%.1f,\"gx\":%.3f,\"gy\":%.3f,\"gz\":%.3f}\n",
                  now, seq, cur_q * 90, cur_q, stable ? 1 : 0, ang, gx, gy, gz);
  }
}
