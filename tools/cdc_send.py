# -*- coding: utf-8 -*-
"""发送 CDC 命令并收集响应（所有异常打印、退出码恒 0）"""
import serial, time, sys

def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "COM4"
    cmd = (sys.argv[2] if len(sys.argv) > 2 else "v").encode()
    wait = float(sys.argv[3]) if len(sys.argv) > 3 else 6.0
    try:
        ser = serial.Serial(port, 115200, timeout=0.5)
    except Exception as e:
        print("OPEN-FAIL:", e)
        return
    try:
        ser.dtr = True
        time.sleep(2)
        ser.reset_input_buffer()
        ser.write(cmd)
        time.sleep(1)
        data = b""
        t = time.time()
        while time.time() - t < wait:
            c = ser.read(1024)
            if c:
                data += c
        ser.dtr = False
        ser.close()
        text = data.decode("utf-8", errors="replace")
        print("=== tail ===")
        print(text[-3000:])
        with open(r"F:\WorkBuddy_Project\display-auto-rotate\tools\cdc_cmd_out.txt", "w", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:
        print("IO-FAIL:", e)
        try: ser.close()
        except Exception: pass

main()
print("done")
