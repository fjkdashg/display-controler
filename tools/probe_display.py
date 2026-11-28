"""
probe_display.py —— 只读探测：枚举本机显示器、当前方向、以及驱动是否上报支持旋转。
不修改任何显示设置，可安全反复运行。
"""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

ENUM_CURRENT_SETTINGS = -1
ORIENT_NAMES = {0: "0 (landscape)", 1: "90", 2: "180", 3: "270 (portrait)"}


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

DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x1
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x4
DISPLAY_DEVICE_MIRRORING_DRIVER = 0x8


def main():
    print(f"sizeof(DEVMODE)   = {ctypes.sizeof(DEVMODE)} (expect 220)")
    print(f"sizeof(DISPLAY_DEVICE) = {ctypes.sizeof(DISPLAY_DEVICE)} (expect 840)\n")

    i = 0
    while True:
        dd = DISPLAY_DEVICE()
        dd.cb = ctypes.sizeof(DISPLAY_DEVICE)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        flags = dd.StateFlags
        attached = bool(flags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP)
        primary = bool(flags & DISPLAY_DEVICE_PRIMARY_DEVICE)
        mirror = bool(flags & DISPLAY_DEVICE_MIRRORING_DRIVER)
        print(f"[{i}] {dd.DeviceName!r} attached={attached} primary={primary} mirror={mirror}")
        print(f"     {dd.DeviceString}")

        if attached and not mirror:
            cur = DEVMODE()
            cur.dmSize = ctypes.sizeof(DEVMODE)
            if user32.EnumDisplaySettingsExW(dd.DeviceName, ENUM_CURRENT_SETTINGS,
                                             ctypes.byref(cur), 0):
                print(f"     current: {cur.dmPelsWidth}x{cur.dmPelsHeight} @{cur.dmDisplayFrequency}Hz "
                      f"orientation={ORIENT_NAMES.get(cur.dmDisplayOrientation, cur.dmDisplayOrientation)}")
            else:
                print(f"     EnumDisplaySettingsEx(CURRENT) failed, err={ctypes.get_last_error()}")

            rots = set()
            m = 0
            while m < 3000:
                dm = DEVMODE()
                dm.dmSize = ctypes.sizeof(DEVMODE)
                if not user32.EnumDisplaySettingsExW(dd.DeviceName, m, ctypes.byref(dm), 0):
                    break
                rots.add(dm.dmDisplayOrientation)
                m += 1
            print(f"     modes={m} orientations_reported={sorted(rots)}")
            if rots - {0}:
                print("     => driver advertises rotated modes: API rotation should work")
            else:
                print("     => mode list has only 0deg (Windows UI may still allow rotation)")
        i += 1


if __name__ == "__main__":
    main()
