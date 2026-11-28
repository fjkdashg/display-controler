# -*- coding: utf-8 -*-
"""cdc_watch.py — 抓 CDC 日志，过滤驱动行为关键字
用法: python cdc_watch.py <COM> [秒数] [命令(可选,发送单个字符)]"""
import sys, time

COM = sys.argv[1] if len(sys.argv) > 1 else "COM4"
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
CMD = sys.argv[3] if len(sys.argv) > 3 else None

import serial
ser = serial.Serial(COM, 115200, timeout=1)
ser.dtr = True
log = b""
t0 = time.time()
# 打开后的头 2 秒收历史倾倒
while time.time() - t0 < 4:
    c = ser.read(4096)
    if c:
        log += c
        t0 = time.time()
if CMD:
    ser.write(CMD.encode())
    ser.flush()
# 继续收 DUR 秒实时流
t0 = time.time()
while time.time() - t0 < DUR:
    c = ser.read(4096)
    if c:
        log += c
        t0 = time.time()
ser.close()
t = log.decode("utf-8", "replace")
print("total bytes:", len(log))
KEYS = ("value_mode", "SET_REPORT", "GET_REPORT", "feature defaults", "burst #")
lines = t.splitlines()
for l in lines:
    if any(k in l for k in KEYS):
        print(l)
print("--- tail 10 ---")
for l in lines[-10:]:
    print(l)
