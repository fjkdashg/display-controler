# -*- coding: utf-8 -*-
"""probe_win.py — 竞态窗口用户态 HidP 实验
重启设备后 WUDF 认领前抢先打开 Col devnode，直接调用真实 HidP_*
观察 Windows 对 selector 数组的实际 Get/Unset/Set 语义。
结果写入 probe_win_out.txt
"""
import ctypes, ctypes.wintypes as wt, struct, sys, time

setupapi = ctypes.windll.setupapi
hid = ctypes.windll.hid
kernel32 = ctypes.windll.kernel32

setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidD_GetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
hid.HidD_SetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
kernel32.CreateFileW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

HidP_GetCaps = hid.HidP_GetCaps
HidP_GetCaps.restype = ctypes.c_long
HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
HidP_GetLinkCollectionNodes = hid.HidP_GetLinkCollectionNodes
HidP_GetLinkCollectionNodes.restype = ctypes.c_long
HidP_GetLinkCollectionNodes.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.ULONG), ctypes.c_void_p]
_HidP_GetUsages = hid.HidP_GetUsages
_HidP_GetUsages.restype = ctypes.c_long
_HidP_GetUsages.argtypes = [ctypes.c_char, ctypes.c_ushort, ctypes.c_ushort, ctypes.c_void_p,
                            ctypes.POINTER(wt.ULONG), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
_HidP_UnsetUsages = hid.HidP_UnsetUsages
_HidP_UnsetUsages.restype = ctypes.c_long
_HidP_UnsetUsages.argtypes = [ctypes.c_char, ctypes.c_ushort, ctypes.c_ushort, ctypes.c_void_p,
                              ctypes.POINTER(wt.ULONG), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
_HidP_SetUsages = hid.HidP_SetUsages
_HidP_SetUsages.restype = ctypes.c_long
_HidP_SetUsages.argtypes = [ctypes.c_char, ctypes.c_ushort, ctypes.c_ushort, ctypes.c_void_p,
                            ctypes.POINTER(wt.ULONG), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]

OUT = []
def out(*a):
    line = " ".join(str(x) for x in a)
    OUT.append(line)
    print(line, flush=True)

class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

GUID_DEVINTERFACE_HID = GUID(0x4D1E55B2, 0xF16F, 0x11CF,
                             (ctypes.c_ubyte * 8)(0x88, 0xCB, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30))

class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("UsagePage", ctypes.c_ushort), ("Usage", ctypes.c_ushort),
                ("InputReportByteLength", ctypes.c_ushort),
                ("OutputReportByteLength", ctypes.c_ushort),
                ("FeatureReportByteLength", ctypes.c_ushort),
                ("Reserved", ctypes.c_ushort * 4),
                ("NumberOfLinkCollectionNodes", ctypes.c_ushort),
                ("NumberOfInputButtonCaps", ctypes.c_ushort),
                ("NumberOfInputValueCaps", ctypes.c_ushort),
                ("NumberOfInputDataIndices", ctypes.c_ushort),
                ("NumberOfOutputButtonCaps", ctypes.c_ushort),
                ("NumberOfOutputValueCaps", ctypes.c_ushort),
                ("NumberOfOutputDataIndices", ctypes.c_ushort),
                ("NumberOfFeatureButtonCaps", ctypes.c_ushort),
                ("NumberOfFeatureValueCaps", ctypes.c_ushort),
                ("NumberOfFeatureDataIndices", ctypes.c_ushort)]

class LC_NODE(ctypes.Structure):
    _fields_ = [("LinkUsage", ctypes.c_ushort), ("LinkUsagePage", ctypes.c_ushort),
                ("Parent", ctypes.c_ushort), ("NumberOfChildren", ctypes.c_ushort),
                ("NextSibling", ctypes.c_ushort), ("FirstChild", ctypes.c_ushort),
                ("TypeFlags", ctypes.c_ulong), ("UserContext", ctypes.c_void_p)]

INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FEATURE = 2  # HidP_Feature

def enum_paths():
    hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(GUID_DEVINTERFACE_HID), None, None,
                                         0x12)  # PRESENT|DEVICEINTERFACE
    paths = []
    idx = 0
    class DID(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_ulong), ("InterfaceClassGuid", GUID),
                    ("Flags", ctypes.c_ulong), ("Reserved", ctypes.c_size_t)]
    while True:
        d = DID(); d.cbSize = ctypes.sizeof(d)
        if not setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(GUID_DEVINTERFACE_HID), idx, ctypes.byref(d)):
            break
        need = wt.DWORD(0)
        setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(d), None, 0, ctypes.byref(need), None)
        buf = ctypes.create_string_buffer(need.value)
        struct.pack_into("<I", buf, 0, 8)
        if setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(d), buf, need.value, None, None):
            p = ctypes.wstring_at(ctypes.addressof(buf) + 8)
            if "vid_303a" in p.lower() and "mi_02" in p.lower():
                paths.append(p)
        idx += 1
    setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return paths

def run_experiment(path, handle):
    out("=== OPENED:", path[-55:])
    pp = ctypes.c_void_p()
    if not hid.HidD_GetPreparsedData(handle, ctypes.byref(pp)):
        out("  GetPreparsedData FAILED err", ctypes.GetLastError()); return
    caps = HIDP_CAPS()
    st = HidP_GetCaps(pp, ctypes.byref(caps))
    out(f"  GetCaps={st:#x} UsagePage=0x{caps.UsagePage:04X} Usage=0x{caps.Usage:04X} "
        f"nodes={caps.NumberOfLinkCollectionNodes} featRepLen={caps.FeatureReportByteLength}")
    n = caps.NumberOfLinkCollectionNodes
    nodes = (LC_NODE * max(n, 1))()
    cnt = wt.ULONG(n)
    st = HidP_GetLinkCollectionNodes(nodes, ctypes.byref(cnt), pp)
    for i in range(cnt.value):
        nd = nodes[i]
        out(f"  LC{i}: usage=0x{nd.LinkUsage:04X} page=0x{nd.LinkUsagePage:04X} parent={nd.Parent} children={nd.NumberOfChildren}")
    # 真实 feature 报告
    rl = caps.FeatureReportByteLength
    rep = (ctypes.c_char * rl)()
    rep[0] = 1
    if not hid.HidD_GetFeature(handle, rep, rl):
        out("  GET_FEATURE failed err", ctypes.GetLastError())
    raw = bytes(rep[:rl])
    out("  feature report id=1:", raw.hex(" "))
    # 实验序列（对 LC2 = 0x316 collection）
    for lc in range(cnt.value):
        ul = wt.ULONG(1)
        usages = (ctypes.c_ushort * 4)()
        st = _HidP_GetUsages(ctypes.c_char(FEATURE), 0x20, lc, ctypes.byref(usages),
                             ctypes.byref(ul), pp, rep, rl)
        out(f"  GetUsages LC={lc}: st={st:#x} len={ul.value} usages={[hex(u) for u in usages[:max(ul.value,1)]]}")
    lc = 2
    usages = (ctypes.c_ushort * 4)()
    ul = wt.ULONG(1)
    st = _HidP_GetUsages(ctypes.c_char(FEATURE), 0x20, lc, ctypes.byref(usages),
                         ctypes.byref(ul), pp, rep, rl)
    got = usages[0]
    out(f"  --- Unset experiment LC={lc}: GetUsages st={st:#x} got={got:#06x} len={ul.value}")
    if st == 0 and ul.value >= 1:
        ul2 = wt.ULONG(1)
        st2 = _HidP_UnsetUsages(ctypes.c_char(FEATURE), 0x20, lc, ctypes.byref(usages),
                                ctypes.byref(ul2), pp, rep, rl)
        out(f"  UnsetUsages([{got:#06x}]): st={st2:#x} len={ul2.value}")
        out("  report after unset:", bytes(rep[:rl]).hex(" "))
    else:
        out("  (GetUsages returned nothing; skip unset)")
        ul2 = wt.ULONG(1)
        usages[0] = 0x840
        st2 = _HidP_UnsetUsages(ctypes.c_char(FEATURE), 0x20, lc, ctypes.byref(usages),
                                ctypes.byref(ul2), pp, rep, rl)
        out(f"  UnsetUsages([0x840] direct): st={st2:#x}")
        out("  report after direct unset:", bytes(rep[:rl]).hex(" "))
    # Set 0x840 —— 驱动卡住的那一步
    ul3 = wt.ULONG(1)
    su = (ctypes.c_ushort * 1)(0x840)
    st3 = _HidP_SetUsages(ctypes.c_char(FEATURE), 0x20, lc, ctypes.byref(su),
                          ctypes.byref(ul3), pp, rep, rl)
    out(f"  *** SetUsages([0x840]) LC={lc}: st={st3:#x} len={ul3.value}")
    out("  report after set 0x840:", bytes(rep[:rl]).hex(" "))
    su2 = (ctypes.c_ushort * 1)(0x841)
    ul4 = wt.ULONG(1)
    st4 = _HidP_SetUsages(ctypes.c_char(FEATURE), 0x20, lc, ctypes.byref(su2),
                          ctypes.byref(ul4), pp, rep, rl)
    out(f"  *** SetUsages([0x841]) LC={lc}: st={st4:#x} len={ul4.value}")
    out("  report after set 0x841:", bytes(rep[:rl]).hex(" "))
    # pow 数组（LC3, 0x850-0x855）
    for target in (0x850, 0x851):
        su3 = (ctypes.c_ushort * 1)(target)
        ul5 = wt.ULONG(1)
        st5 = _HidP_SetUsages(ctypes.c_char(FEATURE), 0x20, 3, ctypes.byref(su3),
                              ctypes.byref(ul5), pp, rep, rl)
        out(f"  *** SetUsages([{target:#06x}]) LC=3: st={st5:#x}")
    out("  report after pow set:", bytes(rep[:rl]).hex(" "))
    hid.HidD_FreePreparsedData(pp)

def main():
    deadline = time.time() + 60
    tried = set()
    while time.time() < deadline:
        for p in enum_paths():
            if p in tried:
                continue
            h = kernel32.CreateFileW(p, GENERIC_READ | GENERIC_WRITE, 3, None, 3, 0, None)
            if h and h != INVALID_HANDLE_VALUE:
                tried.add(p)
                try:
                    run_experiment(p, h)
                except Exception as e:
                    out("EXCEPTION:", repr(e))
                finally:
                    kernel32.CloseHandle(h)
                if len(tried) >= 4:
                    with open(r"F:\WorkBuddy_Project\display-auto-rotate\tools\probe_win_out.txt", "w", encoding="utf-8") as f:
                        f.write("\n".join(OUT))
                    return
        time.sleep(0.05)
    out("TIMEOUT: no devnode could be opened in 60s")
    with open(r"F:\WorkBuddy_Project\display-auto-rotate\tools\probe_win_out.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(OUT))

main()
