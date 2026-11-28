# -*- coding: utf-8 -*-
r"""
gen_font_cn.py — 生成项目自定义点阵字体 main/font_cn.h

字符来源：下方 UI_STRINGS（固件传感器页/设置页实际使用的全部文案）。
  - 全部可打印 ASCII（0x20..0x7E）强制收录（版本号/SSID/IP/单位等任意 ASCII）
  - 其余字符取自 UI_STRINGS 去重
规格：中文/全角 16x16（每行 2 字节，共 32B）；ASCII 半角 8x16（每行 1 字节，共 16B）。
渲染：Windows 自带黑体 simhei.ttf（16px 网格设计，小字号清晰）。
体积：约 90 汉字 x32B + 95 ASCII x16B ≈ 4.4KB。
"""
from PIL import Image, ImageDraw, ImageFont
import os

OUT = os.path.join(os.path.dirname(__file__), "..", "hid-sensor-1.83", "main", "font_cn.h")
FONT_PATH = r"C:\Windows\Fonts\simhei.ttf"
SIZE = 16

# ---- 固件 UI 实际文案（字符集唯一来源）----
UI_STRINGS = [
    # 传感器页
    "姿态传感器", "USB 已连接", "USB 未连接", "旋转", "横屏", "竖屏",
    "角度", "轴", "状态", "稳定", "晃动", "常亮", "息屏", "秒", "触摸唤醒",
    "左滑进入设置", "方向",
    # 设置通用
    "设置", "硬件菜单", "网络信息", "固件更新", "屏幕显示", "系统", "返回",
    "右滑返回传感器",
    # 网络信息页
    "状态", "已连接", "未连接", "网络名称", "IP 地址", "子网掩码", "网关",
    "DNS 服务器", "信号强度",
    # 屏幕显示页
    "息屏超时", "30 秒", "60 秒", "120 秒", "300 秒", "600 秒", "常亮",
    "点按即生效，已自动保存",
    # 系统页
    "固件版本", "立即重启", "重启设备", "固件写入模式",
    # 更新页
    "当前版本", "最新版本", "更新", "重启", "重试", "用时",
    # OTA 状态（ota_update.c）
    "等待网络连接…", "未连接网络", "正在检查更新…", "检查失败",
    "已是最新", "发现新版本", "正在下载", "下载完成", "升级失败",
    "直连", "CDN",
]

# 额外符号（代码里直接出现的非 ASCII 字符）
EXTRA_CHARS = "·°…，"

def build_charset():
    chars = set(EXTRA_CHARS)
    for s in UI_STRINGS:
        chars.update(s)
    # 可打印 ASCII 全收（SSID/IP/版本号/单位等任意 ASCII 都能显示）
    for c in range(0x20, 0x7F):
        chars.add(chr(c))
    return sorted(chars)

def render_char(ch, cell_w, cell_h, font):
    img = Image.new("L", (cell_w, cell_h), 0)
    d = ImageDraw.Draw(img)
    bbox = d.textbbox((0, 0), ch, font=font)
    w = bbox[2] - bbox[0]
    x0 = max(0, (cell_w - w) // 2 - bbox[0])
    y0 = -bbox[1]
    d.text((x0, y0), ch, font=font, fill=255)
    px = img.load()
    rows = []
    for ry in range(cell_h):
        row = 0
        for rx in range(cell_w):
            if px[rx, ry] >= 100:
                row |= 0x80 >> rx
        rows.append(row)
    return rows

def emit_byte_rows(rows, bytes_per_row, var_name, out):
    out.append("static const uint8_t %s[] = {" % var_name)
    line = "   "
    i = 0
    for row in rows:
        for b in range(bytes_per_row):
            line += " 0x%02X," % ((row >> (8 * (bytes_per_row - 1 - b))) & 0xFF)
            i += 1
            if i % 12 == 0:
                out.append(line)
                line = "   "
    if line.strip():
        out.append(line)
    out.append("};")

def main():
    chars = build_charset()
    font = ImageFont.truetype(FONT_PATH, SIZE)

    ascii_rows = []      # 0x20..0x7E 顺序，每个 16 行 x1B
    cjk = []             # (cp, rows[16][2B])
    for ch in chars:
        cp = ord(ch)
        if 0x20 <= cp <= 0x7E:
            ascii_rows.extend(render_char(ch, 8, 16, font))
        else:
            cjk.append((cp, render_char(ch, 16, 16, font)))
    cjk.sort(key=lambda e: e[0])

    out = []
    out.append("/*")
    out.append(" * font_cn.h — 项目自定义点阵字体（自动生成：python tools/gen_font_cn.py）")
    out.append(" *")
    out.append(" * 只收录项目实际用到的字符，位图按行打包以压缩体积：")
    out.append(" *   - ASCII 0x20..0x7E：8x16，每行 1B，共 95x16 = %dB" % (95 * 16))
    out.append(" *   - 其余（中文/全角符号）：16x16，每行 2B，共 %d 字 x32B = %dB"
               % (len(cjk), len(cjk) * 32))
    out.append(" * 渲染：Windows 黑体 simhei.ttf @16px，阈值二值化。")
    out.append(" * 行内位序：bit7 = 最左像素。")
    out.append(" */")
    out.append("#pragma once")
    out.append("")
    out.append("#include <stdint.h>")
    out.append("")
    out.append("#define FONT_CN_ASCII_FIRST  0x20u")
    out.append("#define FONT_CN_ASCII_LAST   0x7Eu")
    out.append("#define FONT_CN_CJK_COUNT    %du" % len(cjk))
    out.append("")

    emit_byte_rows(ascii_rows, 1, "FONT_CN_ASCII", out)
    out.append("")

    # CJK 数据块（所有字形位图连续存放）
    data = []
    offsets = []
    off = 0
    for cp, rows in cjk:
        offsets.append((cp, off))
        for row in rows:
            data.append((row >> 8) & 0xFF)
            data.append(row & 0xFF)
        off += 32

    emit_byte_rows(data, 1, "FONT_CN_CJK_DATA", out)
    out.append("")

    out.append("/* 码点 -> 数据偏移（升序，供二分查找；offset 单位为字节） */")
    out.append("typedef struct { uint16_t cp; uint16_t off; } font_cn_entry_t;")
    out.append("static const font_cn_entry_t FONT_CN_CJK_ENTRIES[FONT_CN_CJK_COUNT] = {")
    line = "   "
    for i, (cp, o) in enumerate(offsets):
        line += " {0x%04X,0x%04X}," % (cp, o)
        if (i + 1) % 4 == 0:
            out.append(line)
            line = "   "
    if line.strip():
        out.append(line)
    out.append("};")
    out.append("")

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))

    total = len(ascii_rows) + len(data)
    print("charset: %d chars (ASCII 95 + CJK %d)" % (len(chars), len(cjk)))
    print("font bytes: %d (~%.1fKB) -> %s" % (total, total / 1024.0, os.path.normpath(OUT)))
    cjk_list = "".join(chr(cp) for cp, _ in cjk)
    print("CJK chars: %s" % cjk_list)

if __name__ == "__main__":
    main()
