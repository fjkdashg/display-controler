"""
test_hotkey.py —— 实测显卡驱动的 Display Hotkeys 是否可用。

流程：记录当前方向 → 发 Ctrl+Alt+→ → 读回方向 → 发 Ctrl+Alt+↑ 尝试复位
      → 若热键没能复位，直接用 API 强制恢复原始方向（兜底）。
全程有 try/finally，异常也会回滚。
"""
import ctypes
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import display_ctrl as dc

user32 = ctypes.WinDLL("user32", use_last_error=True)
KEYEVENTF_KEYUP = 0x0002

VK = {"CTRL": 0x11, "ALT": 0x12, "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28}


def press(vk):
    user32.keybd_event(vk, 0, 0, 0)


def release(vk):
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def combo(*names):
    vks = [VK[n] for n in names]
    for v in vks:
        press(v)
        time.sleep(0.02)
    time.sleep(0.05)
    for v in reversed(vks):
        release(v)
        time.sleep(0.02)


def state():
    st = dc.read_state()
    return st["orientation"], st["width"], st["height"]


def main():
    dev = dc.list_displays()[0]["name"]
    orig = dc.read_state(dev)["orientation"]
    print(f"原始方向: {dc.ORIENT_NAME.get(orig)}")

    try:
        print("\n[1] 发送 Ctrl+Alt+→ ...")
        combo("CTRL", "ALT", "RIGHT")
        time.sleep(1.5)
        o1, w, h = state()
        print(f"    结果: {dc.ORIENT_NAME.get(o1)}  {w}x{h}")
        if o1 != orig:
            print("    => Display Hotkeys 生效")
        else:
            print("    => 无响应（驱动未启用 Display Hotkeys，或该组合键未绑定）")

        print("\n[2] 发送 Ctrl+Alt+↑ 尝试复位 ...")
        combo("CTRL", "ALT", "UP")
        time.sleep(1.5)
        o2, w, h = state()
        print(f"    结果: {dc.ORIENT_NAME.get(o2)}  {w}x{h}")

        print("\n[3] 发送 Ctrl+Alt+← / Ctrl+Alt+↓ 探测其它方向 ...")
        combo("CTRL", "ALT", "LEFT")
        time.sleep(1.2)
        o3, w, h = state()
        print(f"    Ctrl+Alt+←: {dc.ORIENT_NAME.get(o3)}  {w}x{h}")
        combo("CTRL", "ALT", "DOWN")
        time.sleep(1.2)
        o4, w, h = state()
        print(f"    Ctrl+Alt+↓: {dc.ORIENT_NAME.get(o4)}  {w}x{h}")
    finally:
        o_now = dc.read_state(dev)["orientation"]
        if o_now != orig:
            print(f"\n[恢复] API 强制回滚 {dc.ORIENT_NAME.get(o_now)} → "
                  f"{dc.ORIENT_NAME.get(orig)}")
            ok, msg, after = dc.apply_orientation(orig * 90, dev)
            print(f"       ok={ok} {msg} now={dc.ORIENT_NAME.get(after['orientation'])}")
        else:
            print("\n[恢复] 方向未变，无需回滚")


if __name__ == "__main__":
    main()
