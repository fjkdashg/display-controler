# -*- coding: utf-8 -*-
"""持续监听 CDC 日志并写入文件。用法: python cdc_capture.py COM4 输出文件 [秒数]"""
import sys, time
import serial

port, outfile, seconds = sys.argv[1], sys.argv[2], int(sys.argv[3])
ser = serial.Serial(port, 115200, timeout=0.5)
ser.dtr = True

with open(outfile, "w", encoding="utf-8") as f:
    deadline = time.time() + seconds
    while time.time() < deadline:
        chunk = ser.read(8192)
        if chunk:
            f.write(chunk.decode("utf-8", errors="replace"))
            f.flush()
ser.dtr = False
ser.close()
print("capture done")
