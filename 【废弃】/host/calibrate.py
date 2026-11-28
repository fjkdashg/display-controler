"""
calibrate.py —— 现场标定向导

作用：把传感器实际安装姿态与「屏幕坐标」对齐。
  * 若贴歪了接近 90/180/270，下发 SETROT 补偿；
  * 若只是小角度偏（±20° 内），下发 SETZERO 零点微调。
命令会写入 ESP32 的 NVS，断电不丢，无需重新编译烧录。

用法：
    python calibrate.py --port COM7
    python calibrate.py              # 自动找串口
"""
import argparse
import json
import math
import sys
import time

try:
    import serial
except ImportError:
    raise SystemExit("缺少 pyserial：请先执行  python -m pip install pyserial")


def pick_port():
    from serial.tools import list_ports
    cands = [p.device for p in list_ports.comports()
             if any(k in (f"{p.description} {p.hwid}").lower()
                    for k in ("usb", "ch340", "cp210", "esp", "serial"))]
    if not cands:
        cands = [p.device for p in list_ports.comports()]
    if not cands:
        raise SystemExit("没找到任何串口，请检查 USB 线/驱动")
    print("可用串口:", ", ".join(cands))
    return cands[0]


def read_samples(ser, seconds=2.0):
    """读取若干行 JSON，返回 (角度列表, 最近一条完整样本)"""
    end = time.time() + seconds
    angs, last = [], None
    while time.time() < end:
        line = ser.readline().decode("utf-8", "ignore").strip()
        if not line.startswith("{"):
            continue
        try:
            s = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "ang" in s:
            angs.append(s["ang"])
            last = s
    return angs, last


def circular_mean(deg_list):
    if not deg_list:
        return None
    s = sum(math.sin(math.radians(a)) for a in deg_list)
    c = sum(math.cos(math.radians(a)) for a in deg_list)
    return math.degrees(math.atan2(s, c))


def send(ser, cmd):
    ser.write((cmd + "\n").encode("utf-8"))
    ser.flush()
    time.sleep(0.4)
    while ser.in_waiting:
        print("  <-", ser.readline().decode("utf-8", "ignore").strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    args = ap.parse_args()

    port = args.port or pick_port()
    ser = serial.Serial(port, args.baud, timeout=1)
    print(f"已连接 {port}\n")

    print("第 1 步：把显示器【正放】（横屏、上边缘朝上），保持静止。")
    input("       准备好后按回车…")
    angs, last = read_samples(ser)
    mean = circular_mean(angs)
    if mean is None:
        raise SystemExit("没有收到传感器数据，检查接线 / 固件是否烧录成功")
    print(f"       采样 {len(angs)} 帧，平均角 = {mean:.1f}°\n")

    rot = last.get("q", 0) * 90 if last else 0
    quarter_guess = round(mean / 90.0) * 90
    quarter_guess = int(((quarter_guess + 180) % 360) - 180)

    if abs(mean - quarter_guess) < 20 and quarter_guess != 0:
        new_rot = (rot + quarter_guess) % 360
        print(f"第 2 步：检测到安装偏转约 {quarter_guess}°，下发 SETROT {new_rot}")
        send(ser, f"SETROT {new_rot}")
        time.sleep(0.5)
        angs, last = read_samples(ser, 1.5)
        mean = circular_mean(angs) or 0.0
        print(f"       补偿后平均角 = {mean:.1f}°\n")

    if abs(mean) > 0.3:
        new_zero = (last.get("zero", 0.0) if last and "zero" in last else 0.0) + mean
        print(f"第 3 步：零点微调 {mean:+.1f}° → 下发 SETZERO {new_zero:.2f}")
        send(ser, f"SETZERO {new_zero:.2f}")
    else:
        print("零点评差在 0.3° 内，无需微调")

    print("\n第 4 步：复核。把显示器依次转到 90°/180°/270°，观察输出的 deg 是否正确。")
    send(ser, "GET")
    print("\n标定完成。查询命令可随时用 calibrate.py --port %s 再跑一遍。" % port)


if __name__ == "__main__":
    main()
