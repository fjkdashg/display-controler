#!/usr/bin/env python3
"""
sweep_variants.py — 一次烧录后自动跑完 8 个 HID 传感器描述符变体

前提：板子跑 v14c 多变体固件，CDC 调试口可打开。
流程（对每个变体 0..7）：
    1. 找到当前变体的 CDC-ACM COM 口，发送数字字符切换；固件写 RTC_NOINIT
       后 esp_restart()，以新 PID 重新枚举。
    2. 等待新 PID 的 USB 设备出现（最多 25s）。
    3. 读取该 PID 下所有 Sensor / HIDClass / Ports 设备节点的状态与问题码。
    4. 打开新 CDC 口倾倒历史日志，提取 report descriptor / GET_REPORT 序列。
结果写入 .workbuddy/reference/hidtools/variant_sweep_result.json，
并在终端打印对照表。

用法（在 hid-sensor-1.83 目录下）：
    python tools/sweep_variants.py            # 跑 0..7
    python tools/sweep_variants.py 3 5        # 只跑 3 和 5
    python tools/sweep_variants.py --status   # 不切换，只看当前状态
"""
import json
import os
import re
import subprocess
import sys
import time

try:
    import serial
except ImportError:
    raise SystemExit("ERROR: pyserial missing. Use "
                     r"C:\Espressif\tools\python\v6.1\venv\Scripts\python.exe")

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
OUT = os.path.join(PROJ, "..", ".workbuddy", "reference", "hidtools",
                   "variant_sweep_result.json")
PID_BASE = 0x1010
VARIANTS = [
    "V2-D 193B (v13 baseline)", "V2-AGID 770B", "V2-AGIDS 919B (v14)",
    "TLC-AGIDS 914B", "TLC-AGID 765B", "TLC-AGD 575B",
    "TLC-AD 389B", "TLC-D 188B",
]


def ps(cmd):
    cp = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    return cp.stdout.strip()


def pnp_snapshot():
    """返回当前所有 VID_303A 相关 devnode 的 JSON 列表。"""
    cmd = r"""
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$d = Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like '*VID_303A*' }
$r = foreach($x in $d) {
  $pc = (Get-PnpDeviceProperty -InstanceId $x.InstanceId -KeyName 'DEVPKEY_Device_ProblemCode' -ErrorAction SilentlyContinue).Data
  $pd = (Get-PnpDeviceProperty -InstanceId $x.InstanceId -KeyName 'DEVPKEY_Device_DriverProblemDesc' -ErrorAction SilentlyContinue).Data
  [pscustomobject]@{Class=$x.Class;Status=$x.Status;Name=$x.FriendlyName;Id=$x.InstanceId;Problem=$pc;Desc=$pd}
}
if($r){ $r | ConvertTo-Json -Compress -Depth 4 } else { '[]' }
"""
    txt = ps(cmd)
    try:
        data = json.loads(txt)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    return data


def pid_of(instance_id):
    m = re.search(r"PID_(10[0-9A-F]{2})", instance_id, re.I)
    return int(m.group(1), 16) if m else None


def cdc_port_for(pid):
    """找指定 PID 的 CDC-ACM 串口号。"""
    cmd = (r"[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
           r"Get-PnpDevice -Class Ports -PresentOnly | "
           r"Where-Object { $_.InstanceId -like '*VID_303A&PID_%04X&MI_00*' } | "
           r"Select-Object -ExpandProperty FriendlyName" % pid)
    txt = ps(cmd)
    m = re.search(r"COM(\d+)", txt, re.I)
    return "COM" + m.group(1) if m else None


def current_pid():
    devs = pnp_snapshot()
    for d in devs:
        p = pid_of(d.get("Id", ""))
        if p and PID_BASE <= p < PID_BASE + 8:
            return p
    # 也接受旧的 v13/v14 PID（第一次烧完尚未切换）
    for d in devs:
        p = pid_of(d.get("Id", ""))
        if p:
            return p
    return None


def send_variant(port, v):
    sp = serial.Serial(port, 115200, timeout=0.2)
    try:
        sp.dtr = False
        time.sleep(0.08)
        sp.dtr = True
        time.sleep(0.08)
        sp.write(bytes([ord("0") + v]))
        sp.flush()
        time.sleep(0.25)
    finally:
        try:
            sp.close()
        except Exception:
            pass


def dump_cdc(port, seconds=1.6):
    """打开 CDC 口（DTR 置位）倾倒历史日志。"""
    try:
        sp = serial.Serial(port, 115200, timeout=0.15)
    except Exception as e:
        return "OPEN FAILED: %s" % e
    buf = bytearray()
    try:
        sp.dtr = False
        time.sleep(0.1)
        sp.dtr = True
        t0 = time.time()
        while time.time() - t0 < seconds:
            d = sp.read(4096)
            if d:
                buf.extend(d)
    finally:
        try:
            sp.close()
        except Exception:
            pass
    return buf.decode("utf-8", "replace")


def summarize(log):
    lines = [l.strip() for l in log.splitlines() if l.strip()]
    hits = [l for l in lines if any(k in l for k in
            ("variant ", "report descriptor requested", "GET_REPORT",
             "SET_REPORT", "TinyUSB installed", "offset mismatch", "switching"))]
    return hits[-14:]


def wait_pid(pid, timeout=28):
    t0 = time.time()
    while time.time() - t0 < timeout:
        devs = pnp_snapshot()
        if any(pid_of(d.get("Id", "")) == pid for d in devs):
            time.sleep(3.0)      # 留给类驱动安装 / 启动
            return True
        time.sleep(0.8)
    return False


def observe(v):
    pid = PID_BASE + v
    devs = [d for d in pnp_snapshot() if pid_of(d.get("Id", "")) == pid]
    sensors = [d for d in devs if d.get("Class") == "Sensor"]
    cdc = cdc_port_for(pid)
    log = dump_cdc(cdc) if cdc else ""
    ok = bool(sensors) and all(d.get("Status") == "OK" for d in sensors)
    return {
        "variant": v, "name": VARIANTS[v], "pid": "0x%04X" % pid,
        "devices": devs,
        "sensor_nodes": sensors,
        "sensor_ok": ok,
        "cdc_port": cdc,
        "log_hits": summarize(log),
        "log_full": log,
    }


def main():
    args = sys.argv[1:]
    if args and args[0] == "--status":
        devs = pnp_snapshot()
        print(json.dumps(devs, ensure_ascii=False, indent=2))
        return
    targets = [int(x) for x in args] if args else list(range(8))
    results = []
    if os.path.isfile(OUT):
        try:
            results = json.load(open(OUT, "r", encoding="utf-8"))
        except Exception:
            results = []

    for v in targets:
        pid = PID_BASE + v
        cur = current_pid()
        print("\n=== V%d %s (target PID 0x%04X, current 0x%s) ===" %
              (v, VARIANTS[v], pid, ("%04X" % cur) if cur else "????"))
        if cur != pid:
            port = cdc_port_for(cur) if cur else None
            if not port:
                print("  !! no CDC port for current device, abort")
                break
            print("  sending '%d' to %s" % (v, port))
            send_variant(port, v)
            if not wait_pid(pid):
                print("  !! target PID did not appear within 28s")
                r = {"variant": v, "name": VARIANTS[v], "pid": "0x%04X" % pid,
                     "sensor_ok": False, "error": "timeout waiting for PID",
                     "devices": [d for d in pnp_snapshot()
                                 if pid_of(d.get("Id", "")) == pid],
                     "log_hits": [], "log_full": ""}
                results = [x for x in results if x.get("variant") != v] + [r]
                open(OUT, "w", encoding="utf-8").write(
                    json.dumps(results, ensure_ascii=False, indent=2))
                continue
        r = observe(v)
        print("  sensor nodes: %d  OK=%s  CDC=%s" %
              (len(r["sensor_nodes"]), r["sensor_ok"], r["cdc_port"]))
        for s in r["sensor_nodes"]:
            print("    [%s] %s  problem=%s  %s" %
                  (s.get("Status"), s.get("Name"), s.get("Problem"), s.get("Id")))
        for line in r["log_hits"]:
            print("    LOG " + line)
        results = [x for x in results if x.get("variant") != v] + [r]
        open(OUT, "w", encoding="utf-8").write(
            json.dumps(results, ensure_ascii=False, indent=2))

    print("\n===== SUMMARY =====")
    print("%-4s %-28s %-6s %-9s %s" % ("V", "variant", "PID", "sensors", "OK"))
    for r in sorted(results, key=lambda x: x["variant"]):
        n = len(r.get("sensor_nodes", []))
        print("%-4d %-28s %-6s %-9d %s" %
              (r["variant"], r["name"], r["pid"], n, r.get("sensor_ok")))
    print("\nJSON:", OUT)


if __name__ == "__main__":
    main()
