#!/usr/bin/env python3
"""
gen_waratah_desc.py — 【v14】从微软 WaratahCmd 生成的多传感器合规基线
提取 HID 报告描述符与报告位布局，产出固件可直接编译的
main/hid_report_desc_waratah.h。

用法：
    python hid-sensor-1.83/tools/gen_waratah_desc.py

输入（唯一权威，勿手改）：
    ../.workbuddy/reference/hidtools/rotation_collection_out.h
      <- WaratahCmd 1.9.0 / HUT 1.7.0 编译 rotation_collection.wara
      <- HUT 1.3 PDF 复验：919 字节逐字节一致
      <- hid_descriptor_audit.py：0 findings、集合平衡、全部报告字节对齐

输出：
    ../main/hid_report_desc_waratah.h
      * 描述符数组（保留 Waratah 逐行注释）
      * 每个 ReportId 的 Feature/Input payload 长度
      * 每个字段的位偏移（从真实描述符字节解析，不是手填常量）

脚本会对解析出的布局做断言：任何与预期不符都会失败，避免固件位打包
与描述符脱节。只读原始产物。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
REF = os.path.join(PROJ, "..", ".workbuddy", "reference", "hidtools")
SRC = os.path.join(REF, "rotation_collection_out.h")
DST = os.path.join(PROJ, "main", "hid_report_desc_waratah.h")
DST_LAYOUT = os.path.join(PROJ, "main", "hid_report_layout.h")
ARRAY_NAME = "hidReportDescriptorRotationCollection"

sys.path.insert(0, HERE)
from hid_descriptor_audit import parse, decode_flags  # noqa: E402

# 期望的传感器顺序（与 rotation_collection.wara 中首次出现顺序一致）
SENSORS = [
    ("ACCEL", 1, "Motion: Accelerometer 3D 0x0073"),
    ("GYRO", 2, "Motion: Gyrometer 3D 0x0076"),
    ("INCL", 3, "Orientation: Inclinometer 3D 0x0086"),
    ("DEVORI", 4, "Orientation: Device Orientation 0x008A"),
    ("SIMPLE", 5, "Orientation: Simple Orientation 0x008F"),
]


def extract(src_text):
    """返回 (数组定义原文, 字节列表)。保留 Waratah 的逐行注释。"""
    m = re.search(r"(static const uint8_t\s+" + ARRAY_NAME +
                  r"\[\]\s*=\s*\{.*?\n\};)", src_text, re.S)
    if not m:
        raise SystemExit("ERROR: descriptor array not found in " + SRC)
    block = m.group(1)
    body = block[block.index("{") + 1: block.rindex("}")]
    body_no_comment = re.sub(r"//[^\n]*", "", body)
    raw = re.findall(r"0x([0-9A-Fa-f]{2})\b", body_no_comment)
    return block, [int(x, 16) for x in raw]


def signed(data):
    return int.from_bytes(data, "little", signed=True)


def unsigned(data):
    return int.from_bytes(data, "little", signed=False)


def layout(data):
    """解析 short items，返回 {(rid, kind): [field dict]} 与累计位数。"""
    g = dict(UsagePage=0, LogicalMinimum=0, LogicalMaximum=0,
             ReportSize=0, ReportCount=0, ReportId=0, Unit=0, UnitExponent=0)
    loc = {}
    out = {}
    bits = {}
    for kind, tag, payload in parse(data):
        if kind == "Global":
            if tag == "ReportId":
                g[tag] = unsigned(payload)
            elif tag in ("UsagePage", "ReportSize", "ReportCount", "Unit"):
                g[tag] = unsigned(payload)
            elif tag in ("LogicalMinimum", "LogicalMaximum", "PhysicalMinimum",
                         "PhysicalMaximum", "UnitExponent"):
                g[tag] = signed(payload)
        elif kind == "Local":
            loc[tag] = unsigned(payload)
        elif kind == "Main" and tag in ("Input", "Feature"):
            key = (g["ReportId"], tag)
            off = bits.get(key, 0)
            n = g["ReportSize"] * g["ReportCount"]
            out.setdefault(key, []).append(dict(
                bit=off, bits=n, size=g["ReportSize"], count=g["ReportCount"],
                usage=loc.get("Usage"), usage_min=loc.get("UsageMinimum"),
                usage_max=loc.get("UsageMaximum"),
                flags=decode_flags(unsigned(payload)),
                exponent=g["UnitExponent"]))
            bits[key] = off + n
            loc = {}
    return out, bits


def expect(cond, msg):
    if not cond:
        raise SystemExit("LAYOUT MISMATCH: " + msg)


def main():
    with open(SRC, "r", encoding="utf-8") as f:
        src_text = f.read()
    block, data = extract(src_text)
    expect(len(data) == 919, "expected 919 descriptor bytes, got %d" % len(data))

    fields, bits = layout(data)
    print("SOURCE:", os.path.normpath(SRC))
    print("DESCRIPTOR BYTES:", len(data))

    # ---- 断言布局，确保固件位打包常量与描述符一致 ----
    feat_len = {}
    input_len = {}
    for name, rid, _desc in SENSORS:
        for kind, dst in (("Feature", feat_len), ("Input", input_len)):
            total = bits[(rid, kind)]
            expect(total % 8 == 0, "R%d %s not byte aligned" % (rid, kind))
            dst[rid] = total // 8
        fs = fields[(rid, "Feature")]
        ins = fields[(rid, "Input")]
        # 共有属性位偏移
        for f, bit, nbits in zip(fs[:5], (0, 2, 4, 7, 10), (2, 2, 3, 3, 28)):
            expect(f["bit"] == bit and f["bits"] == nbits,
                   "R%d feature common field at bit %d" % (rid, bit))
        expect(ins[0]["bit"] == 0 and ins[0]["bits"] == 3,
               "R%d input Sensor State" % rid)
        expect(ins[1]["bit"] == 3 and ins[1]["bits"] == 3,
               "R%d input Sensor Event" % rid)
        expect(ins[2]["bit"] == 6, "R%d input data starts at bit 6" % rid)
        print("  R%d %-22s Feature %2dB / Input %2dB, data@bit6 %dbits" %
              (rid, name, feat_len[rid], input_len[rid], ins[2]["bits"]))

    expect(feat_len == {1: 11, 2: 11, 3: 11, 4: 11, 5: 5}, "feature lengths")
    expect(input_len == {1: 7, 2: 7, 3: 7, 4: 9, 5: 2}, "input lengths")
    expect(fields[(1, "Input")][3]["bit"] == 54 and
           fields[(1, "Input")][3]["bits"] == 1, "accel Motion State @54")
    expect(fields[(4, "Input")][2]["bits"] == 64, "quaternion 4x16")
    expect(fields[(5, "Input")][2]["bits"] == 3 and
           fields[(5, "Input")][2]["usage"] == 0x0489,
           "simple orientation direction 3 bits")
    for rid in (1, 2, 3, 4):
        # Waratah optimize=true 把 MOD_MAX / MOD_MIN 合并成一个 ReportCount(2)
        # 的 Main item：38b..53b sensitivity，54b..85b max+min，86b..87b padding
        fs = fields[(rid, "Feature")]
        expect(len(fs) == 8 and
               fs[5]["bit"] == 38 and fs[5]["bits"] == 16 and
               fs[6]["bit"] == 54 and fs[6]["bits"] == 32 and
               fs[7]["bit"] == 86 and fs[7]["bits"] == 2,
               "R%d feature modifiers" % rid)

    # ---- 输出固件头文件 ----
    out_block = block.replace(
        "static const uint8_t " + ARRAY_NAME + "[]",
        "uint8_t const hid_report_desc[]")

    lines = []
    lines.append("""/*
 * hid_report_desc_waratah.h — 【v14】HID 报告描述符 + 报告布局（自动生成，请勿手工编辑）
 *
 * 唯一来源：.workbuddy/reference/hidtools/rotation_collection_out.h
 *   由 F:\\5_Programs_Green\\Waratah-Published\\WaratahCmd.exe (1.9.0.0) 编译
 *   .workbuddy/reference/hidtools/rotation_collection.wara 生成。
 *   HUT 1.7.0；用本地 HUT 1.3 PDF 复验，919 字节逐字节一致。
 *   hid_descriptor_audit.py：0 findings、集合平衡、10 个报告全部字节对齐。
 *
 * 生成命令：python hid-sensor-1.83/tools/gen_waratah_desc.py
 * 位布局宏在 hid_report_layout.h（同一脚本生成，hid_sensor.c 单独引用）。
 *
 * 结构（白皮书《HID Sensors Usages》§3.2.5 / 微软官方 sensor.wara）：
 *   Application(Sensor 0x0001)  传感器集合 V2
 *     ├─ Physical(0x0073 Accelerometer 3D)        ReportId 1
 *     ├─ Physical(0x0076 Gyrometer 3D)            ReportId 2
 *     ├─ Physical(0x0086 Inclinometer 3D)         ReportId 3
 *     ├─ Physical(0x008A Device Orientation)      ReportId 4
 *     └─ Physical(0x008F Simple Orientation)      ReportId 5
 *   每个 ReportId 的 Feature / Input 共用同一 ID，ID 从 1 递增（驱动强制要求）。
 *   NAry 属性 = Collection(Logical) + UsageMin/Max(SEL) + Data,Ary,Abs
 *   四元数 = Usage(0x0483) + Input(Data,Var,Abs) + ReportCount(4)
 *   Simple Orientation Direction(0x0489) 是 NAry，用 SEL 序号 1..6
 *
 * 所有位偏移由本脚本从真实描述符字节解析并断言，不是手填常量。
 */
#pragma once

#include <stdint.h>
#include "hid_report_layout.h"

""")
    lines.append(out_block)
    lines.append("\n\n#define HID_REPORT_DESC_LEN  %du\n" % len(data))

    layout_lines = ["""/*
 * hid_report_layout.h — 【v14】多传感器报告布局（自动生成，请勿手工编辑）
 *
 * 由 tools/gen_waratah_desc.py 从 Waratah 生成的 919 B 描述符逐项解析并断言，
 * 唯一来源：.workbuddy/reference/hidtools/rotation_collection_out.h。
 * 只含宏，不含数组定义，因此可安全地被多个编译单元 include。
 */
#pragma once

"""]
    layout_lines.append("#define HID_SENSOR_COUNT    5u\n\n")
    layout_lines.append("/* ReportId (1-based, 与数组下标差 1) */\n")
    for name, rid, desc in SENSORS:
        layout_lines.append("#define HID_RID_%-8s %du   /* %s */\n" % (name, rid, desc))
    layout_lines.append("\n/* payload 长度（不含 TinyUSB 自动加/剥的 ReportId 前缀字节） */\n")
    for _name, rid, _desc in SENSORS:
        layout_lines.append("#define HID_FEATURE_LEN_%d  %du\n" % (rid, feat_len[rid]))
        layout_lines.append("#define HID_INPUT_LEN_%d    %du\n" % (rid, input_len[rid]))
    layout_lines.append("""
/* 共有 Feature 位偏移（R1..R5 一致；R5 只有前 5 项 + 2b padding） */
#define HID_F_CONN_BIT       0    /* 2b  Connection Type SEL 1..3        */
#define HID_F_REPORTING_BIT  2    /* 2b  Reporting State SEL 1..2        */
#define HID_F_POWER_BIT      4    /* 3b  Power State SEL 1..6            */
#define HID_F_STATE_BIT      7    /* 3b  Sensor State SEL 1..7           */
#define HID_F_INTERVAL_BIT  10    /* 28b Report Interval (0x0FFFFFFF)    */
#define HID_F_SENSIT_BIT    38    /* 16b MOD_CHANGE_SENSITIVITY_ABS      */
#define HID_F_MAX_BIT       54    /* 16b MOD_MAX                         */
#define HID_F_MIN_BIT       70    /* 16b MOD_MIN（与上一项同 Main item） */
/* R1..R4 末尾 2b Constant padding @86 */

/* 共有 Input 位偏移（R1..R5 一致） */
#define HID_I_STATE_BIT      0    /* 3b Sensor State SEL                 */
#define HID_I_EVENT_BIT      3    /* 3b Sensor Event SEL                 */
#define HID_I_DATA_BIT       6    /* 数据字段起点（非字节对齐）          */
#define HID_I_MOTION_BIT    54    /* R1 独有：Motion State 1b            */
#define HID_I_DIRECTION_BIT  6    /* R5：Simple Orientation Direction 3b */
""")
    with open(DST, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(lines))
    with open(DST_LAYOUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(layout_lines))
    print("WROTE:", DST)
    print("WROTE:", DST_LAYOUT)
    print("LAYOUT VERIFIED: 10 reports, 0 mismatches")


if __name__ == "__main__":
    main()
