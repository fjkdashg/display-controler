# -*- coding: utf-8 -*-
"""probe_wpp.py — logman 建会话 + EnableTraceEx2 开 verbose，抓 SensorsHid WPP
用法: python probe_wpp.py [等待秒数(默认14)]"""
import ctypes, ctypes.wintypes as wt, os, sys, time, struct, subprocess

SECS = int(sys.argv[1]) if len(sys.argv) > 1 else 14
TOOLS = os.path.dirname(os.path.abspath(__file__))
ETL = os.path.join(TOOLS, "probe_wpp.etl")
TXT = ETL.replace(".etl", ".txt")
SESSION = "vwpp"          # logman 已建
GUID = "{32E38BD8-AC95-4605-894E-A5D815CA0F3B}"

advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

def guid_from_str(s):
    s = s.strip("{}")
    p = s.split("-")
    d4 = bytes.fromhex(p[3]) + bytes.fromhex(p[4])
    return GUID(int(p[0],16), int(p[1],16), int(p[2],16), (ctypes.c_ubyte*8)(*d4))

def ps(c):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", c], capture_output=True)
    return (r.stdout or b"").decode("gbk", "replace")

def control_trace(code):
    """QUERY=0, STOP=1; 返回 (status, logger_handle)"""
    base = ctypes.create_string_buffer(0x1000)
    struct.pack_into("<I", base, 0, 0x1000)          # Wnode.BufferSize
    logger_off = 0x800
    struct.pack_into("<I", base, 108, logger_off)    # LoggerNameOffset
    ctypes.memmove(ctypes.byref(base, logger_off), ctypes.create_unicode_buffer(SESSION), (len(SESSION)+1)*2)
    h = wt.ULONG(0)
    r = advapi32.ControlTraceW(None, SESSION, base, code)
    handle = struct.unpack_from("<Q", base, 8)[0]    # Wnode.HistoricalContext
    return r, handle

# 1. 重建 logman 会话（失败容忍：会话可能已存在）
ps("logman stop vwpp -ets >$null 2>&1")
r = ps('logman create trace vwpp -p "%s" -o "%s" -ets' % (GUID, ETL))
print("logman create:", " ".join(r.split())[:120], flush=True)
if "成功" not in r:
    r2 = ps('logman create trace vwpp -p "%s" -o "%s" -ets' % (GUID, ETL))
    print("retry create:", " ".join(r2.split())[:120], flush=True)

# 2. query 拿 handle
st, handle = control_trace(0)
print("query:", st, "logger_handle:", hex(handle), flush=True)
if st != 0 or not handle:
    sys.exit(1)

# 3. EnableTraceEx2: level 5 verbose, keywords 0xFFFFFFFFFFFFFFFF
g = guid_from_str(GUID)
r = advapi32.EnableTraceEx2(wt.ULONG(handle), ctypes.byref(g), 1,
                            ctypes.c_ubyte(5),
                            ctypes.c_ulonglong(0xFFFFFFFFFFFFFFFF),
                            ctypes.c_ulonglong(0), 0, None)
print("EnableTraceEx2:", r, flush=True)

# 4. 软件重启设备
r = ps('Get-PnpDevice | Where-Object { $_.InstanceId -like "*VID_303A*MI_02*" } | Select-Object -ExpandProperty InstanceId')
ids = [l.strip() for l in r.splitlines() if "VID_303A" in l]
target = next((i for i in ids if i.startswith("USB\\")), ids[0] if ids else None)
print("restart target:", target, flush=True)
r = ps('pnputil /restart-device "%s"' % target)
print("pnputil:", " ".join(r.split())[:160], flush=True)

for k in range(SECS):
    time.sleep(1)
    if (k+1) % 4 == 0:
        print("waiting %d/%d" % (k+1, SECS), flush=True)

# 5. 停止 + 转换
control_trace(1)
print("trace stopped", flush=True)
subprocess.run(["tracerpt", ETL, "-o", TXT, "-y"], capture_output=True)
txt = open(TXT, "r", errors="replace").read()
lines = txt.splitlines()
print("trace lines:", len(lines), flush=True)
import re
from collections import Counter
n_wpp = len(re.findall("32E38BD8", txt, re.I))
print("WPP(control GUID) events:", n_wpp, flush=True)
