# -*- coding: utf-8 -*-
"""发送 OTA 命令并实时捕获 CDC 日志，边收边写 %TEMP%\\esp_ota_capture.txt"""
import sys, time
import serial

port = sys.argv[1] if len(sys.argv) > 1 else "COM4"
out_path = r"C:\Users\Ander\AppData\Local\Temp\esp_ota_capture.txt"
DURATION = 240  # 秒

f = open(out_path, "ab", buffering=0)
ser = serial.Serial(port, 115200, timeout=1)
ser.dtr = True
time.sleep(1)
ser.reset_input_buffer()
ser.write(b"OTA\r\n")
ser.flush()

deadline = time.time() + DURATION
total = 0
while time.time() < deadline:
    chunk = ser.read(4096)
    if chunk:
        f.write(chunk)
        total += len(chunk)
ser.close()
f.close()
print("[saved %d bytes to %s]" % (total, out_path))
