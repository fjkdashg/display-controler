# -*- coding: utf-8 -*-
"""cdc_send2.py — 发送 CDC 命令（带写超时）"""
import serial, time, sys

port = sys.argv[1] if len(sys.argv) > 1 else "COM4"
cmd = (sys.argv[2] if len(sys.argv) > 2 else "v").encode()
wait = float(sys.argv[3]) if len(sys.argv) > 3 else 8.0
try:
    s = serial.Serial(port, 115200, timeout=0.5, write_timeout=3)
    s.dtr = True
    time.sleep(1.5)
    s.reset_input_buffer()
    try:
        s.write(cmd)
        print("written:", cmd)
    except Exception as e:
        print("WRITE-ERR:", repr(e))
    d = b""
    t = time.time()
    while time.time() - t < wait:
        c = s.read(1024)
        if c:
            d += c
    s.close()
    print(d.decode("utf-8", "replace")[-2000:])
except Exception as e:
    print("ERR:", repr(e))
print("END")
