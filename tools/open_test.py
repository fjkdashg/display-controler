import ctypes, ctypes.wintypes as wt, struct
setupapi = ctypes.windll.setupapi
hid = ctypes.windll.hid
kernel32 = ctypes.windll.kernel32
setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
kernel32.CreateFileW.restype = ctypes.c_void_p
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte*8)]
G = GUID(0x4D1E55B2, 0xF16F, 0x11CF, (ctypes.c_ubyte*8)(0x88,0xCB,0x00,0x11,0x11,0x00,0x00,0x30))
hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(G), None, None, wt.DWORD(0x12))
idx = 0; paths = []
class DID(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("InterfaceClassGuid", GUID), ("Flags", ctypes.c_ulong), ("Reserved", ctypes.c_size_t)]
while True:
    d = DID(); d.cbSize = ctypes.sizeof(d)
    if not setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(G), idx, ctypes.byref(d)): break
    need = wt.DWORD(0)
    setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(d), None, 0, ctypes.byref(need), None)
    buf = ctypes.create_string_buffer(need.value); struct.pack_into("<I", buf, 0, 8)
    if setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(d), buf, need.value, None, None):
        p = ctypes.wstring_at(ctypes.addressof(buf)+8)
        if "vid_303a" in p.lower(): paths.append(p)
    idx += 1
print("paths:", len(paths))
for p in paths:
    for access, name in [(0, "zero"), (0x80000000, "read"), (0xC0000000, "rw")]:
        h = kernel32.CreateFileW(p, wt.DWORD(access), wt.DWORD(3), None, wt.DWORD(3), wt.DWORD(0), None)
        if h and h != 0xFFFFFFFFFFFFFFFF:
            pp = ctypes.c_void_p()
            ok = hid.HidD_GetPreparsedData(h, ctypes.byref(pp))
            print(p[-40:], name, "OPEN ok, GetPreparsedData:", bool(ok), "err:", ctypes.GetLastError())
            kernel32.CloseHandle(h)
            break
