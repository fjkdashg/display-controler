# -*- coding: utf-8 -*-
"""probe_manual.py — 单次 ETW(dump 精确解析) + WinRT 组合探针
用法: python probe_manual.py [订阅秒数(默认18)]"""
import subprocess, re, os, sys, time

SECS = sys.argv[1] if len(sys.argv) > 1 else "18"
TOOLS = os.path.dirname(os.path.abspath(__file__))
etl = os.path.join(TOOLS, "probe_manual.etl")
txtf = etl.replace(".etl", ".txt")

def ps(c):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", c],
                       capture_output=True)
    return (r.stdout or b"").decode("gbk", "replace")

ps('logman create trace vprobem -p "{751C292B-23E6-58CF-1FD4-38F8512C66C2}" -o "%s" -ets' % etl)
ps('logman update vprobem -p "{D8900E18-36CB-4548-966F-13F068D1F78E}" -ets')
ps('logman update vprobem -p "{A1E89BB0-EF73-4980-8C99-DD15F7271D7E}" -ets')
print(f"ETW 采集中 {SECS}s + WinRT 订阅 ...", flush=True)

r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(TOOLS, "test_winrt_reading.ps1"), "-WatchSeconds", SECS],
                   capture_output=True)
winrt = (r.stdout or b"").decode("gbk", "replace")

ps("logman stop vprobem -ets")
subprocess.run(["tracerpt", etl, "-o", txtf, "-y"], capture_output=True)
txt = open(txtf, "r", errors="replace").read()
n000f = len(re.findall(r"[Cc]011000[Ff]", txt))
n0007 = len(re.findall(r"[Cc]0110007", txt))
n_all = len(re.findall(r"[Cc]01100[0-9A-Fa-f]{3}", txt))
n_startfail = len(re.findall(r"启动传感器.{0,40}失败", txt))
n_intvfail = len(re.findall(r"设置数据间隔.{0,40}失败", txt))
print(f"ETW: 0xC011000F x{n000f} | 0xC0110007 x{n0007} | C011 系合计 x{n_all} "
      f"| Start失败文本 x{n_startfail} | SetInterval失败文本 x{n_intvfail}")
print("---- WinRT 输出 ----")
for l in winrt.splitlines():
    l = l.strip()
    if l:
        print(l)
