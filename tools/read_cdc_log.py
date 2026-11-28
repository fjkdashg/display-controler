# -*- coding: utf-8 -*-
"""读取 CDC 调试日志（COM 口, DTR 置位后固件倾倒 8KB 历史日志）"""
import sys, time
import serial

port = sys.argv[1] if len(sys.argv) > 1 else "COM4"
ser = serial.Serial(port, 115200, timeout=1)
ser.dtr = True  # DTR 置位触发日志倾倒
time.sleep(2)

data = b""
deadline = time.time() + 5
while time.time() < deadline:
    chunk = ser.read(4096)
    if chunk:
        data += chunk
        deadline = time.time() + 1  # 有新数据就延长
ser.dtr = False
ser.close()

text = data.decode("utf-8", errors="replace")
print(text)
print("\n[共 %d 字节]" % len(data))
