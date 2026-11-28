# -*- coding: utf-8 -*-
"""cdc_capture_restart.py — 轮询打开 COM 口并持续捕获（设备重启前后）
用法: python cdc_capture_restart.py COM4 <输出文件> [最长等待秒]
"""
import sys, time
import serial

port = sys.argv[1] if len(sys.argv) > 1 else "COM4"
outpath = sys.argv[2] if len(sys.argv) > 2 else "cdc_capture_out.txt"
maxwait = float(sys.argv[3]) if len(sys.argv) > 3 else 40.0

ser = None
t0 = time.time()
while time.time() - t0 < maxwait:
    try:
        ser = serial.Serial(port, 115200, timeout=0.5)
        break
    except Exception as e:
        time.sleep(0.3)
if ser is None:
    open(outpath, "w").write("[FAIL] could not open %s in %.0fs\n" % (port, maxwait))
    sys.exit(1)

ser.dtr = True
data = b""
t_end = time.time() + maxwait
while time.time() < t_end:
    chunk = ser.read(4096)
    if chunk:
        data += chunk
with open(outpath, "wb") as f:
    f.write(data)
print("captured %d bytes" % len(data))
