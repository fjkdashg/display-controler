"""
auto_rotate_service.py —— 显示器方向自动跟随服务（Windows 端）

用法：
    python auto_rotate_service.py                      # 正常跑，自动找串口
    python auto_rotate_service.py --dry-run            # 只打印将要执行的动作，不动屏幕
    python auto_rotate_service.py --source replay --file sample.jsonl --dry-run
    python auto_rotate_service.py --port COM5
    python auto_rotate_service.py --pause / --resume   # 写/删暂停标记
    python auto_rotate_service.py --status             # 打印当前屏幕方向后退出

设计要点：
  * 事件驱动：只在「物理姿态稳定变化」时动作，用户手动在 Windows 里改方向不会被强行拉回。
  * 双重确认：固件侧已做 55° 迟滞 + 300ms 稳定判定，服务端再加 confirm_ms 二次确认。
  * 冷却时间：两次旋转之间至少 cooldown_ms，避免机械旋转过程中反复触发。
  * 失败可回退：旋转失败只记日志，不动屏幕；支持一次重试。
"""
import argparse
import json
import logging
import logging.handlers
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import display_ctrl as dc

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(HERE, "config.json")
PAUSE_FLAG = os.path.join(HERE, ".pause")
SINGLETON_PORT = 51234

log = logging.getLogger("rotate")


def setup_logging(cfg):
    logfile = cfg.get("log_file") or os.path.join(HERE, "logs", "service.log")
    os.makedirs(os.path.dirname(logfile), exist_ok=True)
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = logging.handlers.RotatingFileHandler(logfile, maxBytes=2_000_000,
                                              backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(fh)
    log.addHandler(sh)


def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    defaults = {
        "port": "auto", "baud": 115200, "device": None, "enabled": True,
        "confirm_ms": 400, "cooldown_ms": 1500, "sync_on_start": True,
        "reconnect_delay_s": 3, "log_file": "",
    }
    defaults.update(cfg)
    return defaults


# ---------------------------------------------------------------- 数据源
class SerialSource:
    """从 ESP32 的 USB CDC 串口按行读取 JSON。"""

    def __init__(self, port, baud):
        self.port = port
        self.baud = baud
        self.ser = None

    def _candidates(self):
        try:
            from serial.tools import list_ports
        except ImportError:
            raise SystemExit("缺少 pyserial：请先执行  python -m pip install pyserial")
        ports = [p for p in list_ports.comports()]
        out = []
        for p in ports:
            desc = f"{p.description or ''} {p.hwid or ''}".lower()
            # ESP32-C3/S3 的 USB CDC、CH340、CP210x 都可能是它
            if any(k in desc for k in ("usb", "ch340", "cp210", "esp", "serial")):
                out.append(p.device)
        return out or [p.device for p in ports]

    def open(self):
        import serial
        port = self.port
        if port in (None, "", "auto"):
            cands = self._candidates()
            if not cands:
                raise OSError("没有可用串口")
            port = cands[0]
            log.info("auto 选择串口 %s", port)
        self.ser = serial.Serial(port, self.baud, timeout=1)
        log.info("串口已打开 %s @%d", port, self.baud)
        return self

    def readline(self):
        if self.ser is None:
            self.open()
        line = self.ser.readline().decode("utf-8", "ignore").strip()
        return line or None

    def close(self):
        if self.ser is not None:
            try:
                self.ser.close()
            finally:
                self.ser = None


class ReplaySource:
    """离线回放 jsonl，用于无硬件时验证整条链路。"""

    def __init__(self, path, speed=1.0):
        self.path = path
        self.speed = speed

    def lines(self):
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                time.sleep(0.05 / self.speed)
                yield line


# ---------------------------------------------------------------- 业务
class Rotator:
    def __init__(self, cfg, dry_run=False):
        self.cfg = cfg
        self.dry_run = dry_run
        self.device = cfg.get("device")
        self.pending_deg = None
        self.pending_since = 0.0
        self.last_physical = None
        self.last_apply_ts = 0.0
        self.fail_count = 0
        self.deferred_deg = None

    def current_deg(self):
        try:
            st = dc.read_state(self.device)
            return st["orientation"] * 90, st
        except OSError as e:
            log.warning("读取当前方向失败: %s", e)
            return None, None

    def handle(self, sample):
        if not sample.get("stable"):
            self.pending_deg = None
            return
        deg = int(sample.get("deg", 0))
        now = time.monotonic()

        if deg != self.pending_deg:
            self.pending_deg = deg
            self.pending_since = now
            return
        if now - self.pending_since < self.cfg["confirm_ms"] / 1000.0:
            return
        if self.last_physical is None:
            self.last_physical = deg
            if not self.cfg["sync_on_start"]:
                log.info("基线姿态 %d°，不同步", deg)
                return
        if deg == self.last_physical:
            return

        # 冷却期内先挂起，冷却结束后的下一次采样再执行，避免连续转动丢事件
        if now - self.last_apply_ts < self.cfg["cooldown_ms"] / 1000.0:
            if self.deferred_deg != deg:
                log.info("冷却中，%d° 挂起，冷却结束后执行", deg)
                self.deferred_deg = deg
            return
        self.deferred_deg = None
        self.last_physical = deg

        cur, st = self.current_deg()
        if cur is None:
            return
        if cur == deg:
            log.info("屏幕已是 %d°，无需动作", deg)
            return

        log.info("姿态 %d° → 目标 %d°（当前 %d°，%dx%d）", deg, deg, cur,
                 st["width"], st["height"])
        if self.dry_run:
            log.info("[dry-run] 跳过实际旋转")
            self.last_apply_ts = now
            return

        ok, msg, after = dc.apply_orientation(deg, self.device)
        if not ok:
            log.error("旋转失败 %s，1s 后重试", msg)
            time.sleep(1.0)
            ok, msg, after = dc.apply_orientation(deg, self.device)
        if ok:
            log.info("旋转成功 → %s %dx%d", dc.ORIENT_NAME.get(deg // 90), 
                     after["width"], after["height"])
            self.fail_count = 0
        else:
            log.error("旋转最终失败: %s（驱动可能不支持该方向）", msg)
            self.fail_count += 1
        self.last_apply_ts = now


def acquire_singleton():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", SINGLETON_PORT))
    except OSError:
        raise SystemExit("已有实例在运行")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=DEFAULT_CONFIG)
    ap.add_argument("--port")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--source", choices=["serial", "replay"], default="serial")
    ap.add_argument("--file", help="replay 模式的数据文件")
    ap.add_argument("--pause", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()

    cfg_path = args.config if os.path.exists(args.config) else DEFAULT_CONFIG
    if not os.path.exists(cfg_path):
        raise SystemExit(f"配置文件不存在: {cfg_path}")
    cfg = load_config(cfg_path)

    if args.status:
        for d in dc.list_displays():
            st = dc.read_state(d["name"])
            print(f"{d['name']} {d['adapter']} {st['width']}x{st['height']} "
                  f"{dc.ORIENT_NAME.get(st['orientation'])}")
        return

    if args.pause:
        open(PAUSE_FLAG, "w").close()
        print("已暂停，服务不再自动旋转")
        return
    if args.resume:
        if os.path.exists(PAUSE_FLAG):
            os.remove(PAUSE_FLAG)
        print("已恢复")
        return

    setup_logging(cfg)
    if args.port:
        cfg["port"] = args.port
    log.info("启动，配置=%s dry_run=%s", cfg, args.dry_run)
    acquire_singleton()

    rotator = Rotator(cfg, dry_run=args.dry_run)

    if args.source == "replay":
        if not args.file:
            raise SystemExit("replay 模式需要 --file")
        for line in ReplaySource(args.file).lines():
            sample = json.loads(line)
            rotator.handle(sample)
        return

    src = SerialSource(cfg["port"], cfg["baud"])
    while True:
        if not cfg.get("enabled", True) or os.path.exists(PAUSE_FLAG):
            time.sleep(1.0)
            continue
        try:
            line = src.readline()
            if not line:
                continue
            if line.startswith("{"):
                try:
                    sample = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if sample.get("hello"):
                    log.info("传感器上线: %s", sample)
                    continue
                rotator.handle(sample)
            else:
                log.debug("非 JSON: %s", line[:80])
        except Exception as e:  # noqa: BLE001  串口掉线等
            log.warning("数据源异常: %s，%ds 后重连",
                        e, cfg["reconnect_delay_s"])
            src.close()
            time.sleep(cfg["reconnect_delay_s"])


if __name__ == "__main__":
    main()
