"""
test_rotate.py —— 实测：把主屏转到 90°（保持约 2 秒，截图），随后自动恢复原方向。
带独立看门狗进程兜底：无论主流程是否异常，10 秒后强制恢复。
"""
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import display_ctrl as dc

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHOT = os.path.join(ROOT, "tools", "shot.ps1")


def restore_only(delay, orig):
    time.sleep(delay)
    try:
        dc.apply_orientation(orig)
        print(f"[watchdog] restored to {orig}deg")
    except Exception as e:  # noqa: BLE001
        print(f"[watchdog] restore failed: {e}", file=sys.stderr)


def main():
    dev = dc.list_displays()[0]["name"]
    orig = dc.read_state(dev)
    print(f"original: {orig}")

    # 看门狗：独立进程，10 秒后强制回滚到原始方向
    wd = subprocess.Popen([sys.executable, __file__, "--watchdog", "10",
                           str(orig["orientation"] * 90)])
    try:
        for deg in (90,):
            t0 = time.time()
            ok, msg, after = dc.apply_orientation(deg, dev)
            print(f"apply {deg}deg -> ok={ok} msg={msg} elapsed={time.time()-t0:.2f}s after={after}")
            if ok:
                time.sleep(1.2)
                png = os.path.join(ROOT, f"shot_{deg}.png")
                shell = shutil.which("pwsh") or "powershell.exe"
                r = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass",
                                    "-File", SHOT, "-Out", png],
                                   capture_output=True, text=True)
                print(f"shot rc={r.returncode} out={r.stdout.strip()} err={r.stderr.strip()} exists={os.path.exists(png)}")
                print(f"readback while rotated: {dc.read_state(dev)}")
    finally:
        ok, msg, after = dc.apply_orientation(orig["orientation"] * 90, dev)
        print(f"restore -> ok={ok} msg={msg} after={after}")
        try:
            wd.terminate()
        except Exception:
            pass


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "--watchdog":
        restore_only(float(sys.argv[2]), int(sys.argv[3]))
    else:
        main()

