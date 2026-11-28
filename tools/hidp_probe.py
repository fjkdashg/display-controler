# -*- coding: utf-8 -*-
"""hidp_probe.py — 用户态复现 SensorsHid 驱动的描述符解析逻辑
对本机 VID_303A&PID_1014 的每个 top-level collection devnode：
  1. dump LinkCollection 树
  2. 逐 LC 枚举 FEATURE value/button caps
  3. 读真实 feature 报告
输出同时写入 hidp_probe_out.txt。
用法: python hidp_probe.py [VID_HEX] [PID_HEX]
"""
import ctypes, ctypes.wintypes as wt, sys, struct

setupapi = ctypes.windll.setupapi
hid = ctypes.windll.hid
kernel32 = ctypes.windll.kernel32
setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p]
setupapi.SetupDiEnumDeviceInterfaces.restype = ctypes.c_int
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = ctypes.c_int
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidD_GetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
hid.HidP_GetCaps.restype = ctypes.c_long
hid.HidP_GetLinkCollectionNodes.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.ULONG), ctypes.c_void_p]
hid.HidP_GetLinkCollectionNodes.restype = ctypes.c_long
hid.HidP_GetValueCaps.argtypes = [ctypes.c_char, ctypes.c_void_p, ctypes.POINTER(wt.ULONG), ctypes.c_void_p]
hid.HidP_GetValueCaps.restype = ctypes.c_long
hid.HidP_GetButtonCaps.argtypes = [ctypes.c_char, ctypes.c_void_p, ctypes.POINTER(wt.ULONG), ctypes.c_void_p]
hid.HidP_GetButtonCaps.restype = ctypes.c_long
hid.HidP_GetUsages.argtypes = [ctypes.c_char, ctypes.c_ushort, ctypes.c_ushort, ctypes.c_void_p,
                               ctypes.POINTER(wt.ULONG), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
hid.HidP_GetUsages.restype = ctypes.c_long
kernel32.CreateFileW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

GUID_DEVINTERFACE_HID = GUID(0x4D1E55B2, 0xF16F, 0x11CF,
                             (ctypes.c_ubyte * 8)(0x88, 0xCB, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30))
DIGCF_PRESENT = 0x2
DIGCF_DEVICEINTERFACE = 0x10
INVALID_HANDLE_VALUE = 0xFFFFFFFFFFFFFFFF
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
HidP_Feature = 2
CAPS_BUF = 0x48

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

OUT = []
def out(*a):
    line = " ".join(str(x) for x in a)
    OUT.append(line)

def enum_hid_paths(vid, pid):
    hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(GUID_DEVINTERFACE_HID), None, 0,
                                         DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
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
            if f"vid_{vid:04x}" in p.lower() and f"pid_{pid:04x}" in p.lower():
                paths.append(p)
        idx += 1
    setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return paths

TYPE_NAMES = {1: "Link", 2: "Application", 3: "Physical", 4: "Logical", 5: "Report",
              6: "NamedArray", 7: "UsageSwitch", 8: "UsageModifier"}
def type_name(tf):
    return TYPE_NAMES.get(tf & 0xFF, f"type{tf & 0xFF}") + ("+alias" if tf & 0x100 else "")

def cap_line(buf, kind):
    up = struct.unpack_from("<H", buf, 0)[0]
    rid = buf[2]
    lc = struct.unpack_from("<H", buf, 6)[0]
    lu = struct.unpack_from("<H", buf, 8)[0]
    lup = struct.unpack_from("<H", buf, 0xA)[0]
    isrange = buf[0xC]
    umin = struct.unpack_from("<H", buf, 0x38)[0]
    umax = struct.unpack_from("<H", buf, 0x3A)[0]
    lmin = struct.unpack_from("<i", buf, 0x28)[0]
    lmax = struct.unpack_from("<i", buf, 0x2C)[0]
    extra = ""
    if kind == "V":
        bitsz = struct.unpack_from("<H", buf, 0x12)[0]
        rc = struct.unpack_from("<H", buf, 0x14)[0]
        extra = f" Bits={bitsz} RC={rc}"
    return (f"RID={rid} LC={lc} LU=0x{lu:04X}/0x{lup:04X} U=0x{umin:04X}-0x{umax:04X} "
            f"LMin={lmin} LMax={lmax}{extra} range={isrange}")

def main():
    vid = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x303A
    pid = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x1014
    paths = enum_hid_paths(vid, pid)
    out(f"found {len(paths)} HID interfaces for VID_{vid:04X}&PID_{pid:04X}")
    for p in paths:
        out("=" * 88)
        out("DEV:", p[p.lower().find("hid#"):] if "hid#" in p.lower() else p[-70:])
        h = kernel32.CreateFileW(p, GENERIC_READ | GENERIC_WRITE, 3, None, 3, 0, None)
        if h in (0, INVALID_HANDLE_VALUE):
            out(f"  CreateFile FAILED err={ctypes.GetLastError()}")
            continue
        pp = ctypes.c_void_p()
        if not hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            out("  GetPreparsedData FAILED"); continue
        caps = HIDP_CAPS()
        st = hid.HidP_GetCaps(pp, ctypes.byref(caps))
        out(f"  GetCaps={st:#x} UsagePage=0x{caps.UsagePage:04X} Usage=0x{caps.Usage:04X} "
            f"nodes={caps.NumberOfLinkCollectionNodes} featBtn={caps.NumberOfFeatureButtonCaps} "
            f"featVal={caps.NumberOfFeatureValueCaps} featRepLen={caps.FeatureReportByteLength}")
        n = caps.NumberOfLinkCollectionNodes
        nodes = (LC_NODE * max(n, 1))()
        cnt = wt.ULONG(n)
        st = hid.HidP_GetLinkCollectionNodes(nodes, ctypes.byref(cnt), pp)
        out(f"  LC nodes (st={st:#x}, n={cnt.value}):")
        for i in range(cnt.value):
            nd = nodes[i]
            out(f"    LC{i}: usage=0x{nd.LinkUsage:04X} page=0x{nd.LinkUsagePage:04X} "
                f"parent={nd.Parent} children={nd.NumberOfChildren} sib={nd.NextSibling} "
                f"child0={nd.FirstChild} [{type_name(nd.TypeFlags)}]")
        # FEATURE value caps 全量
        nfv = max(caps.NumberOfFeatureValueCaps, 1)
        vbuf = (ctypes.c_char * (nfv * CAPS_BUF))()
        cnt2 = wt.ULONG(nfv)
        st = hid.HidP_GetValueCaps(ctypes.c_char(HidP_Feature), vbuf, ctypes.byref(cnt2), pp)
        out(f"  FEATURE value caps (st={st:#x}, n={cnt2.value}):")
        for i in range(cnt2.value):
            out("    [" + str(i) + "] " + cap_line(bytes(vbuf[i*CAPS_BUF:(i+1)*CAPS_BUF]), "V"))
        nfb = max(caps.NumberOfFeatureButtonCaps, 1)
        bbuf = (ctypes.c_char * (nfb * CAPS_BUF))()
        cnt3 = wt.ULONG(nfb)
        st = hid.HidP_GetButtonCaps(ctypes.c_char(HidP_Feature), bbuf, ctypes.byref(cnt3), pp)
        out(f"  FEATURE button caps (st={st:#x}, n={cnt3.value}):")
        for i in range(cnt3.value):
            out("    [" + str(i) + "] " + cap_line(bytes(bbuf[i*CAPS_BUF:(i+1)*CAPS_BUF]), "B"))
        # 读真实 feature report
        for rid in range(1, 6):
            buf = (ctypes.c_char * 16)()
            buf[0] = rid
            if hid.HidD_GetFeature(h, buf, 16):
                raw = bytes(buf[:caps.FeatureReportByteLength])
                out(f"  GET_FEATURE id={rid}: {raw.hex(' ')}")
            else:
                out(f"  GET_FEATURE id={rid}: FAILED err={ctypes.GetLastError()}")
        # 1-槽 GetUsages 模拟（对每个 LC 作用域测 FEATURE 报告）
        if cnt2.value > 0:
            # 用 id=1 的真实报告（若有），否则全 1
            rep = (ctypes.c_char * caps.FeatureReportByteLength)()
            rep[0] = 1
            if hid.HidD_GetFeature(h, rep, caps.FeatureReportByteLength):
                pass
            else:
                rep = (ctypes.c_char * caps.FeatureReportByteLength)(b"\x01" * caps.FeatureReportByteLength)
            usages = (ctypes.c_ushort * 8)()
            out(f"  1-slot GetUsages(Feature, page=0x20, LC=0..{cnt.value-1}) on real report:")
            for lc in range(cnt.value):
                ul = wt.ULONG(1)
                usages[0] = 0
                st = hid.HidP_GetUsages(ctypes.c_char(HidP_Feature), 0x20, lc,
                                        ctypes.byref(usages), ctypes.byref(ul), pp,
                                        rep, caps.FeatureReportByteLength)
                out(f"    LC{lc}: st={st:#x} pressed={[hex(usages[i]) for i in range(min(ul.value,8))]}")
        hid.HidD_FreePreparsedData(pp)
        kernel32.CloseHandle(h)

if __name__ == "__main__":
    import traceback
    try:
        main()
    except Exception:
        OUT.append("EXCEPTION:")
        OUT.append(traceback.format_exc())
    with open(r"F:/WorkBuddy_Project/display-auto-rotate/tools/hidp_probe_out.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(OUT))
    print("output saved")
