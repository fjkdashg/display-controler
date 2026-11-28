# -*- coding: utf-8 -*-
"""cdc_viewer.py — CDC 日志实时查看窗口（tkinter）
用法: python cdc_viewer.py [COM口] [波特率]
默认 COM4 115200。自动重连；DTR 置位后固件会先倾倒 8KB 历史日志。
窗口内可实时看到 SET_REPORT / GET_REPORT / burst 等驱动与固件行为。"""
import sys
import threading
import time

import serial
import tkinter as tk
from tkinter import ttk

COM = sys.argv[1] if len(sys.argv) > 1 else "COM4"
BAUD = int(sys.argv[2]) if len(sys.argv) > 2 else 115200

MAX_LINES = 4000          # 窗口最多保留行数
KEYWORDS = ("SET_REPORT", "GET_REPORT", "value_mode", "switching",
            "feature defaults", "variant")


class Viewer:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f"CDC Log Viewer — {COM} @ {BAUD}")
        self.root.geometry("900x560")

        bar = ttk.Frame(self.root)
        bar.pack(side=tk.TOP, fill=tk.X)
        self.status = tk.StringVar(value="connecting...")
        ttk.Label(bar, textvariable=self.status, anchor="w").pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=6, pady=3)
        ttk.Button(bar, text="清屏", command=self.clear).pack(
            side=tk.RIGHT, padx=6, pady=3)

        self.text = tk.Text(self.root, wrap=tk.NONE, font=("Consolas", 9),
                            bg="#111", fg="#d8d8d8", insertbackground="#d8d8d8")
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ys = ttk.Scrollbar(self.root, orient=tk.VERTICAL, command=self.text.yview)
        ys.pack(side=tk.RIGHT, fill=tk.Y)
        self.text.configure(yscrollcommand=ys.set)

        # 关键行高亮 tag
        self.text.tag_configure("key", foreground="#7fd17f")

        self.buf_lines = 0
        self.byte_count = 0
        self.alive = True
        threading.Thread(target=self.reader, daemon=True).start()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.mainloop()

    def clear(self):
        self.text.delete("1.0", tk.END)
        self.buf_lines = 0

    def on_close(self):
        self.alive = False
        self.root.destroy()

    def append_line(self, line):
        is_key = any(k in line for k in KEYWORDS)
        self.text.insert(tk.END, line + "\n", "key" if is_key else None)
        self.buf_lines += 1
        if self.buf_lines > MAX_LINES:
            self.text.delete("1.0", f"{self.buf_lines - MAX_LINES}.0")
            self.buf_lines = MAX_LINES
        self.text.see(tk.END)

    def reader(self):
        while self.alive:
            try:
                ser = serial.Serial(COM, BAUD, timeout=0.5)
                ser.dtr = True
                self.status.set(f"connected {COM} @ {BAUD}  (bytes: {self.byte_count})")
                self.root.after(0, lambda: None)
                partial = b""
                while self.alive:
                    chunk = ser.read(1024)
                    if chunk:
                        self.byte_count += len(chunk)
                        partial += chunk
                        while b"\n" in partial:
                            line, partial = partial.split(b"\n", 1)
                            txt = line.decode("utf-8", "replace").rstrip("\r")
                            if txt:
                                self.root.after(0, self.append_line, txt)
                        self.status.set(
                            f"connected {COM} @ {BAUD}  (bytes: {self.byte_count})")
                ser.close()
            except Exception as e:
                self.status.set(f"disconnected: {e} — retrying in 2s")
                self.root.after(0, lambda: self.append_line(f"--- {e} , retrying ---"))
                time.sleep(2.0)


if __name__ == "__main__":
    Viewer()
