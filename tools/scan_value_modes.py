# -*- coding: utf-8 -*-
# scan_value_modes.py — value_mode 值矩阵自动扫描（单次烧录，运行时切换）
# 前提：固件已含 CDC 'v' 命令（循环切换 FEATURE selector 值组合并重启）。
# 用法: python scan_value_modes.py <COM口> [起始mode]
# 对每个 mode：等设备重新枚举 → logman ETW 采集 → WinRT 订阅 15s →
#   tracerpt dump 格式解析 → 统计 0xC011000F/0xC0110007/成功 → 记录。
import sys, os, time, subprocess, re

COM = sys.argv[1] if len(sys.argv) > 1 else "COM4"
START = int(sys.argv[2]) if len(sys.argv) > 2 else None
TOOLS = r"F:\WorkBuddy_Project\display-auto-rotate\tools"
NMODES = 8

VM_NAMES = [
    "conn=1 rep=2 pow=2 state=2 (M2 semantic)",
    "conn=1 rep=1 pow=1 state=1 (prev run)",
    "conn=1 rep=0 pow=0 state=0",
    "conn=1 rep=2 pow=0 state=0",
    "conn=1 rep=0 pow=2 state=0",
    "conn=1 rep=0 pow=0 state=2",
    "conn=2 rep=2 pow=2 state=2 (PC Attached)",
    "conn=0 rep=2 pow=2 state=2",
]

import serial


def ps(cmd):
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                          capture_output=True, text=True,
                          encoding="gbk", errors="replace").stdout


def read_current_mode():
    """发 '?' 读固件日志里的 value_mode / variant"""
    try:
        ser = serial.Serial(COM, 115200, timeout=1)
    except serial.SerialException as e:
        return None, None, "open failed: %s" % e
    ser.dtr = True
    time.sleep(0.6)
    ser.read(8192)            # 清掉历史倾倒
    try:
        ser.write(b"?")
        ser.flush()
    except serial.SerialException as e:
        ser.close()
        return None, None, "write failed: %s" % e
    time.sleep(1.5)
    log = b""
    t0 = time.time()
    while time.time() - t0 < 3:
        try:
            chunk = ser.read(4096)
        except serial.SerialException:
            break
        if chunk:
            log += chunk
            t0 = time.time()
    ser.close()
    text = log.decode("utf-8", "replace")
    m = re.search(r"value_mode = (\d+)", text)
    v = re.search(r"current = (\d+)", text)
    return (int(m.group(1)) if m else None), (int(v.group(1)) if v else None), text


def wait_reenumerate(timeout=60):
    """esp_restart 后 CDC 口消失再出现，且 Sensor devnode >=1"""
    deadline = time.time() + timeout
    # 第一阶段：等 CDC 消失
    t0 = time.time()
    while time.time() - t0 < 10:
        r = ps("(Get-PnpDevice -Class Ports -PresentOnly | Where-Object { $_.InstanceId -like '*VID_303A*' }).Count")
        if r.strip() == "0":
            break
        time.sleep(1)
    # 第二阶段：等 CDC 回来
    while time.time() < deadline:
        r = ps("(Get-PnpDevice -Class Ports -PresentOnly | Where-Object { $_.InstanceId -like '*VID_303A*' }).FriendlyName")
        m = re.search(r"(COM\d+)", r)
        if m:
            # 再等 Sensor devnode 稳定
            time.sleep(3)
            r2 = ps("(Get-PnpDevice -Class Sensor -PresentOnly | Where-Object { $_.InstanceId -like '*VID_303A*' }).Count")
            if r2.strip() and int(r2.strip() or "0") >= 1:
                return m.group(1), int(r2.strip())
        time.sleep(2)
    return None, 0


def run_probe(tag):
    """ETW 采集 + WinRT 测试 + dump 解析"""
    ts = time.strftime("%H%M%S")
    etl = os.path.join(TOOLS, "vm_%s_%s.etl" % (tag, ts))
    ps('logman create trace vprobe -p "{751C292B-23E6-58CF-1FD4-38F8512C66C2}" -o "%s" -ets | Out-Null; '
       'logman update vprobe -p "{D8900E18-36CB-4548-966F-13F068D1F78E}" -ets | Out-Null; '
       'logman update vprobe -p "{A1E89BB0-EF73-4980-8C99-DD15F7271D7E}" -ets | Out-Null' % etl)
    time.sleep(1)

    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        os.path.join(TOOLS, "test_winrt_reading.ps1"), "-WatchSeconds", "15"],
                       capture_output=True, text=True, encoding="gbk", errors="replace")
    winrt = r.stdout or ""
    # "收到 ReadingChanged 事件: N 次"（中文乱码后 ASCII 数字保留）；
    # 取最后一个匹配，避开标题行 "ReadingChanged 订阅 (15 秒)"
    rc_all = re.findall(r"ReadingChanged[^0-9]{0,80}(\d+)", winrt)
    rc_events = int(rc_all[-1]) if rc_all else 0

    ps("logman stop vprobe -ets")
    time.sleep(1)

    txtf = etl.replace(".etl", ".txt")
    subprocess.run(["tracerpt", etl, "-o", txtf, "-y"], capture_output=True,
                   text=True, encoding="gbk", errors="replace")
    try:
        txt = open(txtf, encoding="utf-8", errors="replace").read()
    except OSError:
        txt = ""
    n_000f = len(re.findall(r"0xC011000F|0xc011000f", txt))
    n_0007 = len(re.findall(r"0xC0110007|0xc0110007", txt))
    n_start_fail = len(re.findall(r"&#21551;&#21160;&#20256;&#24863;&#22120;", txt))   # 启动传感器
    n_interval_fail = len(re.findall(r"&#35774;&#32622;&#25968;&#25454;&#38388;&#38548;", txt))  # 设置数据间隔
    n_success = len(re.findall(r"STATUS_SUCCESS", txt))
    n_onenter = len(re.findall(r"OnSensorEnter", txt))
    return {
        "000f": n_000f, "0007": n_0007,
        "start_fail": n_start_fail, "interval_fail": n_interval_fail,
        "success": n_success, "onenter": n_onenter,
        "reading_changed": rc_events,
        "winrt_tail": winrt[-600:],
    }


def switch_next_mode():
    try:
        ser = serial.Serial(COM, 115200, timeout=1)
    except serial.SerialException as e:
        return None
    ser.dtr = True
    time.sleep(0.4)
    try:
        ser.write(b"v")
        ser.flush()
    except serial.SerialException:
        ser.close()
        return None
    time.sleep(1.5)
    log = b""
    t0 = time.time()
    while time.time() - t0 < 3:
        try:
            chunk = ser.read(4096)
        except serial.SerialException:
            break          # 设备 esp_restart，串口消失：属正常
        if chunk:
            log += chunk
            t0 = time.time()
    ser.close()
    text = log.decode("utf-8", "replace")
    m = re.search(r"value_mode -> (\d+)", text)
    return int(m.group(1)) if m else None


def main():
    global COM
    # 先确认当前 mode
    cur_mode, cur_var, logtxt = read_current_mode()
    print("当前 value_mode=%s variant=%s" % (cur_mode, cur_var))
    if cur_mode is None:
        print("!!! 固件日志未报 value_mode，可能未刷含 'v' 命令的固件")
        print(logtxt[-500:])
        sys.exit(1)

    if START is not None and START != cur_mode:
        steps = (START - cur_mode) % NMODES
        for _ in range(steps):
            newm = switch_next_mode()
            cdc, nsens = wait_reenumerate()
            if cdc:
                COM = cdc
            print("  -> mode %s (cdc=%s sensors=%d)" % (newm, cdc, nsens))

    results = {}
    for _ in range(NMODES):
        m = read_current_mode()[0]
        if m is None:
            m = "?"
        print("\n===== value_mode %s [%s] =====" % (m, VM_NAMES[m] if isinstance(m, int) and m < 8 else "?"))
        r = run_probe("m%s" % m)
        results[m] = r
        print("  ETW: 000F=%(000f)d  0007=%(0007)d  start_fail=%(start_fail)d  interval_fail=%(interval_fail)d  "
              "SUCCESS=%(success)d  OnSensorEnter=%(onenter)d  ReadingChanged=%(reading_changed)d" % r)
        if r["reading_changed"] > 0:
            print("  !!! WinRT 收到数据！")
        # 切下一个（确认日志可能因 esp_restart 太快读不到，靠下轮 read_current_mode 校验）
        switch_next_mode()
        cdc, nsens = wait_reenumerate()
        if cdc:
            COM = cdc
        nxt = read_current_mode()[0]
        if nxt is None:
            print("!!! 切换后设备无响应，中止")
            break

    print("\n========== 扫描汇总 ==========")
    print("%-4s %-6s %-6s %-10s %-13s %-8s %-8s %s" % (
        "mode", "000F", "0007", "start_fail", "interval_fail", "SUCCESS", "ReadChg", "结论"))
    for m, r in sorted(results.items(), key=lambda kv: str(kv[0])):
        verdict = "有数据!" if r["reading_changed"] > 0 else (
            "0007 路径" if r["0007"] > 0 else (
            "000F 路径" if r["000f"] > 0 else (
            "干净(无失败)" if r["start_fail"] == 0 and r["interval_fail"] == 0 else "未知")))
        print("%-4s %-6s %-6s %-10s %-13s %-8s %-8s %s" % (
            m, r["000f"], r["0007"], r["start_fail"], r["interval_fail"],
            r["success"], r["reading_changed"], verdict))


if __name__ == "__main__":
    main()
