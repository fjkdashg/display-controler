# -*- coding: utf-8 -*-
"""cdc_write_test.py — 测试 CDC 写入并回读"""
import serial, time
try:
    s = serial.Serial("COM4", 115200, timeout=0.5, write_timeout=2)
    s.dtr = True
    time.sleep(1)
    try:
        n = s.write(b"x")
        print("written", n)
    except Exception as e:
        print("WRITE-TIMEOUT/ERR:", repr(e))
    d = b""
    t = time.time()
    while time.time() - t < 4:
        c = s.read(1024)
        if c:
            d += c
    s.close()
    print(d.decode("utf-8", "replace")[-800:])
except Exception as e:
    print("ERR:", repr(e))
print("END")
