"""probe_winrt.py — 读取 4 个传感器的 WinRT 实时读数（只读）"""
import ctypes
import time

import pythoncom
from win32com.clients import null  # noqa: F401  (占位，实际用 ctypes/dotnet 路线)
