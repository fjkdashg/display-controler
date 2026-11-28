"""
display_ctrl.py —— Windows 显示方向控制核心库（无第三方依赖）
基于 ChangeDisplaySettingsExW + DEVMODE.dmDisplayOrientation。

方向常量与 Windows「显示设置 → 显示方向」下拉一一对应：
    0   = 横向（默认）
    90  = 纵向
    180 = 横向（翻转）
    270 = 纵向（翻转）
"""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

ENUM_CURRENT_SETTINGS = -1
CDS_UPDATEREGISTRY = 0x00000001
CDS_TEST = 0x00000002

DM_BITSPERPEL = 0x00040000
DM_PELSWIDTH = 0x00080000
DM_PELSHEIGHT = 0x00100000
DM_DISPLAYFREQUENCY = 0x00400000
DM_DISPLAYORIENTATION = 0x00000080

DISP_CHANGE_SUCCESSFUL = 0
DISP_CHANGE_RESULTS = {
    0: "DISP_CHANGE_SUCCESSFUL",
    1: "DISP_CHANGE_RESTART",
    -1: "DISP_CHANGE_FAILED",
    -2: "DISP_CHANGE_BADMODE",
    -3: "DISP_CHANGE_NOTUPDATED",
    -4: "DISP_CHANGE_BADFLAGS",
    -5: "DISP_CHANGE_BADPARAM",
    -6: "DISP_CHANGE_BADDUALVIEW",
}

ORIENT_NAME = {0: "0° 正向", 1: "90° 纵向", 2: "180° 翻转", 3: "270° 纵向翻转"}


class POINTL(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _S1(ctypes.Structure):
    _fields_ = [
        ("dmOrientation", wintypes.SHORT), ("dmPaperSize", wintypes.SHORT),
        ("dmPaperLength", wintypes.SHORT), ("dmPaperWidth", wintypes.SHORT),
        ("dmScale", wintypes.SHORT), ("dmCopies", wintypes.SHORT),
        ("dmDefaultSource", wintypes.SHORT), ("dmPrintQuality", wintypes.SHORT),
    ]


class _S2(ctypes.Structure):
    _fields_ = [
        ("dmPosition", POINTL),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
    ]


class _U1(ctypes.Union):
    _anonymous_ = ("s1", "s2")
    _fields_ = [("s1", _S1), ("s2", _S2)]


class _U2(ctypes.Union):
    _fields_ = [("dmDisplayFlags", wintypes.DWORD), ("dmNup", wintypes.DWORD)]


class DEVMODE(ctypes.Structure):
    _anonymous_ = ("u1", "u2")
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("u1", _U1),
        ("dmColor", wintypes.SHORT),
        ("dmDuplex", wintypes.SHORT),
        ("dmYResolution", wintypes.SHORT),
        ("dmTTOption", wintypes.SHORT),
        ("dmCollate", wintypes.SHORT),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPixel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("u2", _U2),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


class DISPLAY_DEVICE(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


user32.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.POINTER(DISPLAY_DEVICE), wintypes.DWORD]
user32.EnumDisplayDevicesW.restype = wintypes.BOOL
user32.EnumDisplaySettingsExW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                          ctypes.POINTER(DEVMODE), wintypes.DWORD]
user32.EnumDisplaySettingsExW.restype = wintypes.BOOL
user32.ChangeDisplaySettingsExW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(DEVMODE),
                                            wintypes.HWND, wintypes.DWORD, wintypes.LPVOID]
user32.ChangeDisplaySettingsExW.restype = ctypes.c_long

ATTACHED_TO_DESKTOP = 0x1
PRIMARY_DEVICE = 0x4
MIRRORING_DRIVER = 0x8


def list_displays(include_virtual=False):
    """返回当前真正接在桌面上的显示适配器。"""
    out = []
    i = 0
    while True:
        dd = DISPLAY_DEVICE()
        dd.cb = ctypes.sizeof(DISPLAY_DEVICE)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        flags = dd.StateFlags
        if (flags & ATTACHED_TO_DESKTOP) and not (flags & MIRRORING_DRIVER):
            out.append({
                "name": dd.DeviceName,
                "adapter": dd.DeviceString,
                "primary": bool(flags & PRIMARY_DEVICE),
            })
        i += 1
    return out


def get_devmode(device=None):
    dm = DEVMODE()
    dm.dmSize = ctypes.sizeof(DEVMODE)
    if not user32.EnumDisplaySettingsExW(device, ENUM_CURRENT_SETTINGS, ctypes.byref(dm), 0):
        raise OSError(f"EnumDisplaySettingsEx failed for {device!r}, "
                      f"err={ctypes.get_last_error()}")
    return dm


def read_state(device=None):
    dm = get_devmode(device)
    return {
        "orientation": dm.dmDisplayOrientation,
        "width": dm.dmPelsWidth,
        "height": dm.dmPelsHeight,
        "hz": dm.dmDisplayFrequency,
        "bits": dm.dmBitsPerPixel,
    }


def apply_orientation(deg, device=None, flags=CDS_UPDATEREGISTRY):
    """把指定显示器旋转到 deg（0/90/180/270）。返回 (ok, code_msg, state_after)。"""
    if deg not in (0, 90, 180, 270):
        raise ValueError("deg must be 0/90/180/270")
    target = deg // 90

    dm = get_devmode(device)
    old = int(dm.dmDisplayOrientation)
    if old == target:
        return True, "already", read_state(device)

    # 只有「横 → 竖」或「竖 → 横」跨类别时才交换宽高
    vertical_old = old in (1, 3)
    vertical_new = target in (1, 3)
    if vertical_old != vertical_new:
        w, h = dm.dmPelsWidth, dm.dmPelsHeight
        dm.dmPelsWidth, dm.dmPelsHeight = h, w

    dm.dmDisplayOrientation = target
    dm.dmFields |= DM_DISPLAYORIENTATION | DM_PELSWIDTH | DM_PELSHEIGHT
    dm.dmDriverExtra = 0

    ret = user32.ChangeDisplaySettingsExW(device, ctypes.byref(dm), None, flags, None)
    msg = DISP_CHANGE_RESULTS.get(ret, f"UNKNOWN({ret})")
    ok = (ret == DISP_CHANGE_SUCCESSFUL)
    return ok, msg, (read_state(device) if ok else None)


def probe_support(deg=90, device=None):
    """用 CDS_TEST 只做可行性校验，不真的改屏幕。"""
    dm = get_devmode(device)
    old = int(dm.dmDisplayOrientation)
    target = deg // 90
    if (old in (1, 3)) != (target in (1, 3)):
        dm.dmPelsWidth, dm.dmPelsHeight = dm.dmPelsHeight, dm.dmPelsWidth
    dm.dmDisplayOrientation = target
    dm.dmFields |= DM_DISPLAYORIENTATION | DM_PELSWIDTH | DM_PELSHEIGHT
    dm.dmDriverExtra = 0
    ret = user32.ChangeDisplaySettingsExW(device, ctypes.byref(dm), None,
                                          CDS_TEST, None)
    return ret, DISP_CHANGE_RESULTS.get(ret, f"UNKNOWN({ret})")


if __name__ == "__main__":
    for d in list_displays():
        st = read_state(d["name"])
        print(f"{d['name']}  {d['adapter']}  primary={d['primary']}  "
              f"{st['width']}x{st['height']}@{st['hz']}Hz  "
              f"orientation={ORIENT_NAME.get(st['orientation'])}")
