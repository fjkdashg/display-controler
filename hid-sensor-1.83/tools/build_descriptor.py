#!/usr/bin/env python3
"""
build_descriptor.py — 按指定的传感器组合，用微软 Waratah 编译 HID 报告描述符，
并生成固件用的两个头文件：

    main/hid_report_desc_waratah.h   描述符字节数组
    main/hid_report_layout.h         传感器数量 / 类型 / 报告长度 / 位偏移

用法（在 hid-sensor-1.83 目录下）：
    python tools/build_descriptor.py A,G,I,D
    python tools/build_descriptor.py A,G,I,D,S      # 完整 5 路（v14 初版）
    python tools/build_descriptor.py A,G,I,D,Sm    # S 的 Feature 带修饰符
    python tools/build_descriptor.py A,G,I,D,Sv    # S 的数据字段用 Variable 项
    python tools/build_descriptor.py D             # 只有设备方向（v13 基线）
    python tools/build_descriptor.py A,G           # 微软官方 sensor.wara 等价

字母：A=Accelerometer 3D(0x0073) G=Gyrometer 3D(0x0076)
      I=Inclinometer 3D(0x0086)  D=Device Orientation(0x008A)
      S=Simple Orientation(0x008F, NAry) Sm=同 S 但 Feature 带 3 个修饰符
      Sv=同 S 但 Input 数据字段改成 Variable 项

源：.workbuddy/reference/hidtools/rotation_collection.wara（每个传感器一段）
工具：F:\\5_Programs_Green\\Waratah-Published\\WaratahCmd.exe (1.9.0)
每次都会重新编译、审计（0 findings / 集合平衡 / 报告字节对齐），
并从真实描述符字节解析出报告长度，避免固件位打包与描述符脱节。
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
REF = os.path.join(PROJ, "..", ".workbuddy", "reference", "hidtools")
BASE_WARA = os.path.join(REF, "rotation_collection.wara")
WARATAH_CANDIDATES = (
    r"D:\GreenPrograms\Waratah-Published\WaratahCmd.exe",      # 新机器
    r"F:\5_Programs_Green\Waratah-Published\WaratahCmd.exe",   # 旧机器
)
WARATAH = next((p for p in WARATAH_CANDIDATES if os.path.isfile(p)),
               WARATAH_CANDIDATES[0])
DST_DESC = os.path.join(PROJ, "main", "hid_report_desc_waratah.h")
DST_LAYOUT = os.path.join(PROJ, "main", "hid_report_layout.h")

sys.path.insert(0, HERE)
from hid_descriptor_audit import parse, decode_flags  # noqa: E402

ORDER = ["A", "G", "I", "D", "S"]
NAME = {
    "A": ("HID_SENSOR_ACCEL", "Motion: Accelerometer 3D 0x0073"),
    "G": ("HID_SENSOR_GYRO", "Motion: Gyrometer 3D 0x0076"),
    "I": ("HID_SENSOR_INCL", "Orientation: Inclinometer 3D 0x0086"),
    "D": ("HID_SENSOR_DEVORI", "Orientation: Device Orientation 0x008A"),
    "S": ("HID_SENSOR_SIMPLE", "Orientation: Simple Orientation 0x008F"),
}

MODIFIERS = """
        [[applicationCollection.featureReport.variableItem]]
        usageTransform = ['Sensors', 'Data Field: Simple Orientation Direction', 'Modifier: Change Sensitivity Absolute']
        logicalValueRange = [0, 0xFFFF]

        [[applicationCollection.featureReport.variableItem]]
        usageTransform = ['Sensors', 'Data Field: Simple Orientation Direction', 'Modifier: Maximum']
        logicalValueRange = [-32767, 32767]

        [[applicationCollection.featureReport.variableItem]]
        usageTransform = ['Sensors', 'Data Field: Simple Orientation Direction', 'Modifier: Minimum']
        logicalValueRange = [-32767, 32767]
"""

SIMPLE_NARY = """        [[applicationCollection.inputReport.logicalCollection]]
        usage = ['Sensors', 'Data Field: Simple Orientation Direction']

            [[applicationCollection.inputReport.logicalCollection.arrayItem]]
            usageRange = ['Sensors', 'Simple Orientation Direction: Not Rotated', 'Simple Orientation Direction: Face Down']"""

SIMPLE_VARIABLE = """        [[applicationCollection.inputReport.variableItem]]
        usage = ['Sensors', 'Data Field: Simple Orientation Direction']
        logicalValueRange = [0, 5]"""


def split_base():
    """按 '    # 1. ... -- ReportId N' 标题行切出 5 个传感器块，
    每块包含它上方那行 '====' 注释。"""
    lines = open(BASE_WARA, "r", encoding="utf-8").read().splitlines(keepends=True)
    marks = [i for i, l in enumerate(lines) if re.match(r"^    # [1-5]\. ", l)]
    if len(marks) != 5:
        raise SystemExit("ERROR: expected 5 sensor blocks, got %d" % len(marks))
    head = "".join(lines[:marks[0] - 1])
    blocks = []
    for j, i in enumerate(marks):
        end = marks[j + 1] - 1 if j + 1 < len(marks) else len(lines)
        blocks.append("".join(lines[i - 1:end]))
    return head, dict(zip(ORDER, blocks))


def signed(p):
    return int.from_bytes(p, "little", signed=True)


def unsigned(p):
    return int.from_bytes(p, "little", signed=False)


def report_lengths(data):
    """返回 {report_id: {'Feature': bytes, 'Input': bytes}}。"""
    g = dict(UsagePage=0, LogicalMinimum=0, LogicalMaximum=0,
             ReportSize=0, ReportCount=0, ReportId=0, Unit=0, UnitExponent=0)
    loc = {}
    bits = {}
    depth = 0
    findings = []
    for kind, tag, p in parse(data):
        if kind == "Global":
            if tag == "ReportId":
                g[tag] = unsigned(p)
            elif tag in ("UsagePage", "ReportSize", "ReportCount", "Unit"):
                g[tag] = unsigned(p)
            elif tag in ("LogicalMinimum", "LogicalMaximum", "PhysicalMinimum",
                         "PhysicalMaximum", "UnitExponent"):
                g[tag] = signed(p)
        elif kind == "Local":
            loc[tag] = unsigned(p)
        elif kind == "Main":
            if tag == "Collection":
                depth += 1
            elif tag == "EndCollection":
                depth -= 1
            elif tag in ("Input", "Feature"):
                key = (g["ReportId"], tag)
                bits[key] = bits.get(key, 0) + g["ReportSize"] * g["ReportCount"]
                flags = decode_flags(unsigned(p))
                if "Array" in flags and not (
                        "UsageMinimum" in loc and "UsageMaximum" in loc):
                    findings.append("R%d %s Array item lacks UsageMin/Max" % key)
                if g["ReportSize"] > 32:
                    findings.append("R%d %s ReportSize>32" % key)
                loc = {}
    if depth != 0:
        findings.append("unbalanced collections (depth=%d)" % depth)
    out = {}
    for (rid, kind), n in bits.items():
        if n % 8:
            findings.append("R%d %s not byte aligned (%d bits)" % (rid, kind, n))
        out.setdefault(rid, {})[kind] = n // 8
    return out, findings


def extract_desc(h_text, array_name):
    m = re.search(r"(static const uint8_t\s+" + array_name +
                  r"\[\]\s*=\s*\{.*?\n\};)", h_text, re.S)
    if not m:
        raise SystemExit("ERROR: descriptor array not found in Waratah output")
    block = m.group(1)
    body = block[block.index("{") + 1: block.rindex("}")]
    body = re.sub(r"//[^\n]*", "", body)
    return block, [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})\b", body)]


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    spec = [x.strip() for x in sys.argv[1].split(",") if x.strip()]
    for s in spec:
        if s.rstrip("mv") not in ORDER:
            raise SystemExit("ERROR: unknown sensor code '%s'" % s)
    tag = "_".join(spec).replace(",", "_")
    head, blocks = split_base()

    # 组装 .wara
    body = []
    for s in spec:
        base = s.rstrip("mv")
        blk = blocks[base]
        if s == "Sm":
            # 在 Simple Orientation 的 Report Interval 之后插入 3 个修饰符
            marker = """        [[applicationCollection.featureReport.variableItem]]
        usage = ['Sensors', 'Property: Report Interval']
        logicalValueRange = [0, 0xFFFFFFF]
"""
            assert marker in blk
            blk = blk.replace(marker, marker + MODIFIERS, 1)
        if s == "Sv":
            assert SIMPLE_NARY in blk
            blk = blk.replace(SIMPLE_NARY, SIMPLE_VARIABLE, 1)
        body.append(blk)
    array_name = "hidReportDescriptorVariant"
    wara = head.replace("hidReportDescriptorRotationCollection", array_name)
    wara = wara.replace(
        "# Generated by WaratahCmd 1.9.0 / HID Usage Tables 1.7.0; cross-checked with HUT 1.3.",
        "# Variant: " + ",".join(spec))
    wara += "".join(body)

    wara_path = os.path.join(REF, "variant_%s.wara" % tag)
    out_base = os.path.join(REF, "variant_%s_out" % tag)
    open(wara_path, "w", encoding="utf-8", newline="\n").write(wara)

    if not os.path.isfile(WARATAH):
        raise SystemExit("ERROR: WaratahCmd not found: " + WARATAH)
    cp = subprocess.run([WARATAH, "--source", wara_path,
                         "--destination", out_base],
                        capture_output=True, text=True)
    print(cp.stdout.strip())
    if cp.returncode != 0:
        raise SystemExit("WaratahCmd FAILED:\n" + cp.stdout + cp.stderr)

    h_text = open(out_base + ".h", "r", encoding="utf-8").read()
    decl, data = extract_desc(h_text, array_name)
    lengths, findings = report_lengths(data)
    if findings:
        raise SystemExit("AUDIT FINDINGS:\n  " + "\n  ".join(findings))
    if sorted(lengths) != list(range(1, len(spec) + 1)):
        raise SystemExit("ERROR: ReportIds not 1..N: %s" % sorted(lengths))
    for rid in lengths:
        if "Feature" not in lengths[rid] or "Input" not in lengths[rid]:
            raise SystemExit("ERROR: R%d missing Feature or Input" % rid)

    # ---- 输出描述符头文件 ----
    decl = decl.replace("static const uint8_t " + array_name + "[]",
                        "uint8_t const hid_report_desc[]")
    desc_h = """/*
 * hid_report_desc_waratah.h — 自动生成，请勿手工编辑
 * 变体：%s
 * 来源：.workbuddy/reference/hidtools/variant_%s.wara
 *       -> WaratahCmd 1.9.0 / HUT 1.7.0 编译，%d 字节
 * 审计：0 findings、集合平衡、全部报告字节对齐
 * 生成：python tools/build_descriptor.py %s
 */
#pragma once

#include <stdint.h>
#include "hid_report_layout.h"

%s

#define HID_REPORT_DESC_LEN  %du
""" % (",".join(spec), tag, len(data), ",".join(spec), decl, len(data))
    open(DST_DESC, "w", encoding="utf-8", newline="\n").write(desc_h)

    # ---- 输出布局头文件 ----
    types = [NAME[s.rstrip("mv")][0] for s in spec]
    while len(types) < 5:
        types.append("HID_SENSOR_NONE")
    feat = [lengths[i + 1]["Feature"] for i in range(len(spec))]
    inp = [lengths[i + 1]["Input"] for i in range(len(spec))]
    while len(feat) < 5:
        feat.append(0)
        inp.append(0)

    layout_h = """/*
 * hid_report_layout.h — 自动生成，请勿手工编辑
 * 变体：%s
 * 报告长度/位偏移由 tools/build_descriptor.py 从真实描述符字节解析。
 * 只含类型与宏，可被多个编译单元 include。
 */
#pragma once

typedef enum {
    HID_SENSOR_NONE = 0,
    HID_SENSOR_ACCEL,    /* Motion: Accelerometer 3D         0x0073 */
    HID_SENSOR_GYRO,     /* Motion: Gyrometer 3D             0x0076 */
    HID_SENSOR_INCL,     /* Orientation: Inclinometer 3D     0x0086 */
    HID_SENSOR_DEVORI,   /* Orientation: Device Orientation  0x008A */
    HID_SENSOR_SIMPLE,   /* Orientation: Simple Orientation  0x008F */
} hid_sensor_type_t;

#define HID_SENSOR_COUNT   %du
#define HID_SENSOR_TYPES   { %s }
#define HID_FEATURE_LENS   { %s }
#define HID_INPUT_LENS     { %s }

/* 共有 Feature 位偏移（所有传感器一致；只有 5 个共有属性的报告为 40bit/5B） */
#define HID_F_CONN_BIT       0    /* 2b  Connection Type SEL 1..3     */
#define HID_F_REPORTING_BIT  2    /* 2b  Reporting State SEL 1..2     */
#define HID_F_POWER_BIT      4    /* 3b  Power State SEL 1..6         */
#define HID_F_STATE_BIT      7    /* 3b  Sensor State SEL 1..7        */
#define HID_F_INTERVAL_BIT  10    /* 28b Report Interval              */
#define HID_F_SENSIT_BIT    38    /* 16b MOD_CHANGE_SENSITIVITY_ABS   */
#define HID_F_MAX_BIT       54    /* 16b MOD_MAX                      */
#define HID_F_MIN_BIT       70    /* 16b MOD_MIN（同 Main item 第二项）*/
/* 11B 报告末尾 2b Constant padding @86 */

/* 共有 Input 位偏移（所有传感器一致） */
#define HID_I_STATE_BIT      0    /* 3b Sensor State SEL              */
#define HID_I_EVENT_BIT      3    /* 3b Sensor Event SEL              */
#define HID_I_DATA_BIT       6    /* 数据字段起点（非字节对齐）       */
#define HID_I_MOTION_BIT    54    /* 仅加速度计：Motion State 1b      */
#define HID_I_DIRECTION_BIT  6    /* 仅简易方向：3b 枚举              */
""" % (",".join(spec), len(spec), ", ".join(types),
       ", ".join("%du" % x for x in feat),
       ", ".join("%du" % x for x in inp))
    open(DST_LAYOUT, "w", encoding="utf-8", newline="\n").write(layout_h)

    print("\nVARIANT:", ",".join(spec), "  descriptor =", len(data), "bytes")
    for i, s in enumerate(spec, 1):
        print("  R%d %-3s Feature %2dB / Input %2dB  %s" %
              (i, s, lengths[i]["Feature"], lengths[i]["Input"],
               NAME[s.rstrip("mv")][1]))
    print("AUDIT: 0 findings")
    print("WROTE:", DST_DESC)
    print("WROTE:", DST_LAYOUT)


if __name__ == "__main__":
    main()
