# -*- coding: utf-8 -*-
# variant_probe.py — 切换变体 + ETW/WinRT 深度验证
# 用法: python variant_probe.py <COM口> <变体号0-7>
import sys, os, time, subprocess, re

COM = sys.argv[1] if len(sys.argv) > 1 else "COM4"
VARIANT = sys.argv[2] if len(sys.argv) > 2 else "1"
TOOLS = r"F:\WorkBuddy_Project\display-auto-rotate\tools"

import serial

if VARIANT.lower() != "keep":
    PID = 0x1010 + int(VARIANT)
    print("=== 切换到变体 %s (PID 0x%04X) via %s ===" % (VARIANT, PID, COM))
ser = serial.Serial(COM, 115200, timeout=1)
if VARIANT.lower() != "keep":
    ser.dtr = True
    time.sleep(0.5)
    ser.write(VARIANT.encode())
    ser.flush()
    time.sleep(1)
try:
    log = ser.read(4096).decode("utf-8", "replace")
    print("[cdc]", log[-300:])
except Exception as e:
    print("[cdc] read err", e)
ser.close()

if VARIANT.lower() == "keep":
    print("=== keep 模式：直接对当前变体做 ETW+WinRT 验证 ===")
else:
    # 等待新 PID 枚举
    print("等待 PID 0x%04X 枚举..." % PID)
    deadline = time.time() + 30
    found = False
    while time.time() < deadline:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
            "(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like '*VID_303A&PID_%04X*' -and $_.Class -eq 'Sensor' }).Count" % PID],
            capture_output=True, text=True)
        try:
            n = int(r.stdout.strip())
        except ValueError:
            n = 0
        if n > 0:
            found = True
            break
        time.sleep(2)
    if not found:
        print("!!! 未枚举出传感器 devnode，中止")
        sys.exit(1)
    print("枚举 OK, sensors=%d" % n)

    # CDC 口号可能变化，重找
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
        "(Get-PnpDevice -Class Ports -PresentOnly | Where-Object { $_.InstanceId -like '*VID_303A*' }).FriendlyName"],
        capture_output=True, text=True)
    m = re.search(r"(COM\d+)", r.stdout)
    cdc = m.group(1) if m else "?"
    print("CDC 口:", cdc)

# ETW 追踪 + WinRT 订阅
ts = time.strftime("%H%M%S")
etl = os.path.join(TOOLS, "vprobe_%s.etl" % ts)
logman_start = r'''
logman create trace vprobe -p "{751C292B-23E6-58CF-1FD4-38F8512C66C2}" -o "%s" -ets | Out-Null
logman update vprobe -p "{D8900E18-36CB-4548-966F-13F068D1F78E}" -ets | Out-Null
logman update vprobe -p "{A1E89BB0-EF73-4980-8C99-DD15F7271D7E}" -ets | Out-Null
''' % etl
subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", logman_start],
               capture_output=True, text=True)
time.sleep(1)

r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(TOOLS, "test_winrt_reading.ps1"), "-WatchSeconds", "15"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print("--- WinRT 测试输出 ---")
print(r.stdout[-1500:])
if r.stderr.strip():
    print("[stderr]", r.stderr[-300:])

subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                "logman stop vprobe -ets"], capture_output=True, text=True)
time.sleep(1)

# 解析 ETL
csv = etl.replace(".etl", ".csv")
subprocess.run(["tracerpt", etl, "-of", "CSV", "-o", csv, "-y"], capture_output=True, text=True)
txt = open(csv, encoding="utf-8", errors="replace").read()
events = re.findall(r"Microsoft-Windows-Sensors-Core,\s*(\d+),.*?(0x[0-9a-fA-F]{8}|STATUS_SUCCESS)", txt)
from collections import Counter
cnt = Counter(events)
print("--- ETW 事件统计 ---")
for (eid, st), c in sorted(cnt.items()):
    print("  事件 %s  %s  x%d" % (eid, st, c))
fails = [k for k in cnt if k[0] in ("1020", "1026") and "SUCCESS" not in k[1]]
print()
if fails:
    print("!!! Start/SetDataInterval 仍失败:", fails)
else:
    print(">>> 无 1020/1026 失败事件！")
