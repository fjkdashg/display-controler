#!/usr/bin/env python3
"""通过 CDC 口把当前 Windows Wi-Fi 凭据一次性写入 ESP32 NVS。

用法：
    python tools/provision_wifi.py --port COM4
    python tools/provision_wifi.py --port COM4 --ssid MyWiFi --password MyPass
    python tools/provision_wifi.py --port COM4 --ota        # 顺带触发 OTA 检查

凭据来自当前 Windows 网络配置，不会写入本仓库，也不会在日志中回显密码。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit("缺少 pyserial，请先运行: python -m pip install pyserial")


def _run(cmd: list[str]) -> str:
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="gbk", errors="ignore", timeout=15
        )
        return result.stdout or ""
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] 命令执行失败 {cmd[0]}: {exc}")
        return ""


def current_ssid() -> str | None:
    out = _run(["netsh", "wlan", "show", "interfaces"])
    match = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.MULTILINE)
    if match:
        return match.group(1).strip()

    # netsh 在某些机器上需要定位权限，退回 PowerShell 只取连接名称
    out = _run([
        "powershell", "-NoProfile", "-Command",
        "(Get-NetConnectionProfile | Where-Object InterfaceAlias -eq 'WLAN' | Select-Object -First 1).Name",
    ])
    value = out.strip()
    return value or None


def wifi_password(ssid: str) -> str | None:
    out = _run(["netsh", "wlan", "show", "profile", f"name={ssid}", "key=clear"])
    match = re.search(r"^\s*Key Content\s*:\s*(.+)$", out, re.MULTILINE)
    if not match:
        return None
    value = match.group(1).strip()
    return value or None


def detect_port() -> str | None:
    for port in list_ports.comports():
        hwid = (port.hwid or "").upper()
        if "303A" in hwid and "1014" in hwid:
            return port.device
    return None


def read_logs(ser: serial.Serial, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        line = ser.readline()
        if not line:
            continue
        text = line.decode("utf-8", errors="replace").rstrip()
        if text:
            print(text)


def main() -> int:
    parser = argparse.ArgumentParser(description="ESP32 Wi-Fi/OTA CDC 配置工具")
    parser.add_argument("--port", help="CDC 串口号；不填则按 VID_303A/PID_1014 自动探测")
    parser.add_argument("--ssid", help="覆盖自动检测到的 SSID")
    parser.add_argument("--password", help="覆盖自动检测到的密码")
    parser.add_argument("--ota", action="store_true", help="保存凭据后触发一次 GitHub Releases 检查")
    parser.add_argument("--ota-only", action="store_true", help="只触发 OTA 检查，不写 Wi-Fi 凭据")
    args = parser.parse_args()

    port = args.port or detect_port()
    if not port:
        print("[error] 未找到 CDC 串口，请用 --port COMx 指定")
        return 1

    if args.ota_only:
        ssid = password = None
    else:
        ssid = args.ssid or current_ssid()
        password = args.password or (wifi_password(ssid) if ssid else None)
        if not ssid or not password:
            print("[error] 无法获取 Wi-Fi 凭据，请用 --ssid / --password 明确指定")
            return 1
        if " " in ssid:
            print("[error] 当前 CDC 命令不支持含空格的 SSID")
            return 1

    with serial.Serial(port, 115200, timeout=0.2) as ser:
        ser.dtr = True
        time.sleep(0.5)
        ser.reset_input_buffer()

        if not args.ota_only:
            ser.write(f"WIFI {ssid} {password}\n".encode("utf-8"))
            ser.flush()
            print(f"[info] 已通过 {port} 下发 Wi-Fi 凭据（SSID={ssid}，密码不回显）")
            read_logs(ser, 4)

        if args.ota or args.ota_only:
            ser.write(b"OTA\n")
            ser.flush()
            print("[info] 已触发 GitHub Releases 更新检查")
            read_logs(ser, 25)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
