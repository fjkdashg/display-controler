# -*- coding: utf-8 -*-
"""切换固件变体: python switch_variant.py <COM> <0-7>"""
import sys, time
import serial

port, variant = sys.argv[1], sys.argv[2]
ser = serial.Serial(port, 115200, timeout=1)
ser.dtr = True
time.sleep(0.5)
ser.write(variant.encode())
ser.flush()
# 读取重启日志
deadline = time.time() + 8
data = b""
while time.time() < deadline:
    chunk = ser.read(2048)
    if chunk:
        data += chunk
        deadline = time.time() + 2
ser.dtr = False
ser.close()
print(data.decode("utf-8", errors="replace")[-1500:])
