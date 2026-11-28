# -*- coding: utf-8 -*-
"""probe_enum.py — Verbose 级 ETW 抓 SensorsHid 枚举期诊断 + pnputil 软件重启设备
用法: python probe_enum.py [重启后等待秒数(默认12)]"""
import subprocess, re, os, sys, time

SECS = int(sys.argv[1]) if len(sys.argv) > 1 else 12
TOOLS = os.path.dirname(os.path.abspath(__file__))
etl = os.path.join(TOOLS, "probe_enum.etl")
txtf = etl.replace(".etl", ".txt")

def ps(c):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", c],
                       capture_output=True)
    return (r.stdout or b"").decode("gbk", "replace")

# 1. 找设备实例 ID (USB 接口 MI_02 = HID 传感器集合所在接口)
r = ps('Get-PnpDevice | Where-Object { $_.InstanceId -like "*VID_303A*" -and $_.Status -eq "OK" } | Select-Object -ExpandProperty InstanceId')
ids = [l.strip() for l in r.splitlines() if "VID_303A" in l]
target = None
for i in ids:
    if "MI_02" in i and "USB" in i:
        target = i; break
if not target:
    for i in ids:
        if "MI_02" in i:
            target = i; break
print("restart target:", target, flush=True)
if not target:
    print("ERROR: no MI_02 devnode found"); sys.exit(1)
    # fallthrough impossible

# 2. 启动 Verbose 级 ETW（keywords 0xFF, level 0xFF）
ps('logman stop venum -ets >$null 2>&1')
r = ps('logman create trace venum -p "{751C292B-23E6-58CF-1FD4-38F8512C66C2} 0xFFFFFFFF 0xFF" -o "%s" -ets' % etl)
print("logman create:", r.strip()[:200], flush=True)

# 3. 软件重启设备（触发重新枚举，无需物理插拔）
r = ps('pnputil /restart-device "%s"' % target)
print("pnputil:", r.strip()[:300], flush=True)

# 4. 等待枚举完成（带心跳防沙箱杀进程）
for k in range(SECS):
    time.sleep(1)
    if (k+1) % 4 == 0:
        print("waiting... %d/%d" % (k+1, SECS), flush=True)

# 5. 停止并转换
ps("logman stop venum -ets")
subprocess.run(["tracerpt", etl, "-o", txtf, "-y"], capture_output=True)
try:
    txt = open(txtf, "r", errors="replace").read()
except Exception as e:
    print("read fail:", e); sys.exit(1)

print("trace lines:", len(txt.splitlines()), flush=True)
# 统计所有 NTSTATUS
sts = re.findall(r"0x[Cc]01100[0-9A-Fa-f]{3}", txt)
from collections import Counter
print("NTSTATUS counts:", dict(Counter(s.upper() for s in sts)), flush=True)
# 事件分布
evs = re.findall(r"<Task>([^<]+)</Task>", txt)
print("Tasks:", dict(Counter(evs)), flush=True)
