#!/usr/bin/env python3
"""
gen_variants.py — 一次烧录、可运行时切换的 HID 传感器描述符变体表

背景
----
v13（单 Device Orientation / Application(0x0001) + 1 个 Physical）在 Windows
上 Code 10 已解决；v14（同一 Application 下 5 个 Physical）却 Code 10，
且「拉完描述符零 GET_REPORT」。为一次烧录跑完对照实验，本脚本生成 8 个
变体，固件通过 CDC 调试口收到数字 0..7 即切换描述符并 esp_restart() 重新枚举。

两种架构
--------
  V2  : 单 Application(Sensor 0x0001) + N 个 Physical 集合
        白皮书《HID Sensors Usages》§3.2.5「Sensor Collections」骨架。
  TLC : N 个独立 Application 顶层集合（每个传感器一个 TLC）
        白皮书 §3.1「HID Logical Devices」：
        "Multiple sensors without nesting will appear as a set of Device Objects
         with each appearing as an individual sensor."
        Windows HID 类驱动为每个 TLC 建立独立 devnode，硬件 ID 带 COLxx，
        由 sensorshidclassdriver.inf 的具体 usage 条目（U:0073 等）匹配。

TLC 变体由同一份 Waratah 合规字节做可证明的结构变换得到：
    删掉外层 Usage(0x0001) + Collection(Application) 与与之配对的 EndCollection，
    把每个 Collection(Physical) (0xA1 0x00) 改为 Collection(Application) (0xA1 0x01)。
    UsagePage(Sensor) 是 Global item，保留供所有 TLC 继承；
    每个 TLC 内部各自声明 ReportId(1..N)，因此报告路由不变。

输出
----
    main/hid_report_variants.h   类型/声明
    main/hid_report_variants.c   8 份描述符字节 + 变体表

用法：python tools/gen_variants.py
"""
import os
import sys
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
REF = os.path.join(PROJ, "..", ".workbuddy", "reference", "hidtools")
sys.path.insert(0, HERE)

import build_descriptor as bd           # noqa: E402
from hid_descriptor_audit import parse  # noqa: E402

DST_H = os.path.join(PROJ, "main", "hid_report_variants.h")
DST_C = os.path.join(PROJ, "main", "hid_report_variants.c")

TYPE_USAGE = {
    "A": "HID_SENSOR_ACCEL",
    "G": "HID_SENSOR_GYRO",
    "I": "HID_SENSOR_INCL",
    "D": "HID_SENSOR_DEVORI",
    "S": "HID_SENSOR_SIMPLE",
}

# (显示名, 架构 0=V2 / 1=TLC, 传感器组合, 复用的已编译 spec)
VARIANTS = [
    ("V2-D   v13 baseline",       0, "D",         None),
    ("V2-AGID",                   0, "A,G,I,D",   None),
    ("V2-AGIDS  (v14)",           0, "A,G,I,D,S", None),
    ("TLC-AGIDS 5 devnode",       1, "A,G,I,D,S", "A,G,I,D,S"),
    ("TLC-AGID  4 devnode",       1, "A,G,I,D",   "A,G,I,D"),
    ("TLC-AGD   3 devnode",       1, "A,G,D",     None),
    ("TLC-AD    2 devnode",       1, "A,D",       None),
    ("TLC-D     1 devnode",       1, "D",         "D"),
]


def add_selector_lmin(data):
    """【2026-11-14 回滚】不再给选择器数组补 LOGICAL_MINIMUM。

    本函数曾在 Waratah 输出上给所有缺 LMin 的选择器数组补 LMin(1)。
    2026-11-14 值矩阵实验（CDC 'v' 命令 8 组合全扫，LMin=1 描述符）证明：
      - rep/pow 语义 usage(0x841/0x851) 按下 → Start DDI 0xC011000F；
      - 多个首 usage 按下或 conn=0x831 → 0xC0110007；
      - 任何组合下均无 WinRT 数据。
    官方样例 official_sensor_out.h 中 feature 的 rep/pow/state 与
    input 的 event 数组为 LMin=0（无 LOGICAL_MINIMUM item），conn 与
    input state 为 LMin=1 —— Waratah 原始输出与官方样例一致。
    固件值按官方布局取值（见 hid_sensor.c SEL_* 宏注释）。
    """
    return bytes(data) if isinstance(data, (bytes, bytearray)) else bytes(data), 0
    # ---- 以下为已废弃的原实现（保留供考古） ----
    b = data if isinstance(data, (bytes, bytearray)) else bytes(data)
    # HID 短项格式：[tag:4][type:2][size:2]；type: 0=Main 1=Global 2=Local
    SIZE = {0: 0, 1: 1, 2: 2, 3: 4}
    items = []                      # (itype, tag, start, end)
    i = 0
    while i < len(b):
        c = b[i]
        if c == 0xFE:
            raise SystemExit("ERROR: long item in descriptor (unsupported)")
        sz = SIZE[c & 3]
        items.append(((c >> 2) & 3, c >> 4, i, i + 1 + sz))
        i += 1 + sz
    inserts = []
    for idx, (itype, tag, s, e) in enumerate(items):
        # 主报告项：INPUT(tag 8)/OUTPUT(tag 9)/FEATURE(tag B)，flags 在下一字节
        if itype == 0 and tag in (8, 9, 0xB):
            flags = b[s + 1]
            if (flags & 0x02) != 0 or (flags & 0x01) != 0:
                continue            # 只要 Data+Ary,Abs（flags=0x00 的选择器数组）
            # 回看本 cap 的 Global 段是否已有 LOGICAL_MINIMUM (tag 1)
            has_lmin = False
            j = idx - 1
            while j >= 0:
                t2, tag2, _s2, _e2 = items[j]
                if t2 == 0:
                    break                               # 碰到上一个 Main item
                if t2 == 1 and tag2 == 1:
                    has_lmin = True
                    break
                j -= 1
            if not has_lmin:
                inserts.append(s)                       # 插在 Main item 前
    if not inserts:
        return bytes(b), 0
    out = bytearray()
    pos = 0
    for s in inserts:
        out += b[pos:s]
        out += b"\x15\x01"                              # LOGICAL_MINIMUM (1)
        pos = s
    out += b[pos:]
    return bytes(out), len(inserts)


def to_independent_tlc(data):
    """嵌套 Sensor Collection V2 -> 多个独立 Application TLC。"""
    b = bytearray(data)
    if list(b[:6]) != [0x05, 0x20, 0x09, 0x01, 0xA1, 0x01]:
        raise SystemExit("ERROR: unexpected V2 descriptor header: %s" %
                         " ".join("%02X" % x for x in b[:6]))
    del b[2:6]                       # Usage(0x0001) + Collection(Application)
                                     # 保留 05 20 (UsagePage Sensor, Global)
    if b[-1] != 0xC0:
        raise SystemExit("ERROR: descriptor does not end with EndCollection")
    del b[-1]                       # 外层 Application 的 EndCollection
    n = 0
    for i in range(len(b) - 1):
        if b[i] == 0xA1 and b[i + 1] == 0x00:
            b[i + 1] = 0x01         # Physical -> Application
            n += 1
    return bytes(b), n


def compile_spec(spec, cache, head, blocks):
    """用 Waratah 编译一个组合，返回 (bytes, {rid:{Feature,Input}})。"""
    if spec in cache:
        return cache[spec]
    tag = spec.replace(",", "_")
    body = []
    for s in spec.split(","):
        blk = blocks[s]
        if s == "Sm":
            marker = """        [[applicationCollection.featureReport.variableItem]]
        usage = ['Sensors', 'Property: Report Interval']
        logicalValueRange = [0, 0xFFFFFFF]
"""
            blk = blk.replace(marker, marker + bd.MODIFIERS, 1)
        if s == "Sv":
            blk = blk.replace(bd.SIMPLE_NARY, bd.SIMPLE_VARIABLE, 1)
        body.append(blk)
    array_name = "hidReportDescriptorVariant"
    wara = head.replace("hidReportDescriptorRotationCollection", array_name)
    wara += "".join(body)
    wara_path = os.path.join(REF, "var_%s.wara" % tag)
    out_base = os.path.join(REF, "var_%s_out" % tag)
    with open(wara_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(wara)
    cp = subprocess.run([bd.WARATAH, "--source", wara_path,
                         "--destination", out_base],
                        capture_output=True, text=True)
    if cp.returncode != 0:
        raise SystemExit("WaratahCmd FAILED for %s:\n%s\n%s" %
                         (spec, cp.stdout, cp.stderr))
    h_text = open(out_base + ".h", "r", encoding="utf-8").read()
    _decl, data = bd.extract_desc(h_text, array_name)
    data, n_fixed = add_selector_lmin(data)
    if n_fixed:
        print("  selector LMin fix: +%d LOGICAL_MINIMUM(1) items" % n_fixed)
    lengths, findings = bd.report_lengths(data)
    if findings:
        raise SystemExit("AUDIT FINDINGS %s:\n  %s" %
                         (spec, "\n  ".join(findings)))
    cache[spec] = (bytes(data), lengths)
    return cache[spec]


def c_array(name, data):
    lines = ["static const uint8_t %s[] = {" % name]
    for i in range(0, len(data), 12):
        chunk = data[i:i + 12]
        lines.append("    " + " ".join("0x%02X," % x for x in chunk))
    lines.append("};")
    return "\n".join(lines)


def main():
    if not os.path.isfile(bd.WARATAH):
        raise SystemExit("ERROR: WaratahCmd not found: " + bd.WARATAH)
    head, blocks = bd.split_base()
    cache = {}

    # 先把所有需要编译的 spec 编出来
    for _name, arch, spec, reuse in VARIANTS:
        base_spec = reuse or spec
        compile_spec(base_spec, cache, head, blocks)

    entries = []
    arrays = []
    for idx, (name, arch, spec, reuse) in enumerate(VARIANTS):
        base_spec = reuse or spec
        data, lengths = cache[base_spec]
        if arch == 1:
            data, n_tlc = to_independent_tlc(data)
            if n_tlc != len(spec.split(",")):
                raise SystemExit("ERROR: TLC transform found %d collections, want %d"
                                 % (n_tlc, len(spec.split(","))))
            lengths, findings = bd.report_lengths(data)
            if findings:
                raise SystemExit("AUDIT FINDINGS after TLC transform %s:\n  %s" %
                                 (name, "\n  ".join(findings)))
        codes = spec.split(",")
        n = len(codes)
        if sorted(lengths) != list(range(1, n + 1)):
            raise SystemExit("ERROR: %s ReportIds %s != 1..%d" %
                             (name, sorted(lengths), n))
        for rid in lengths:
            if "Feature" not in lengths[rid] or "Input" not in lengths[rid]:
                raise SystemExit("ERROR: %s R%d missing report type" % (name, rid))
        types = [TYPE_USAGE[c] for c in codes] + ["HID_SENSOR_NONE"] * (5 - n)
        feat = [lengths[i + 1]["Feature"] for i in range(n)] + [0] * (5 - n)
        inp = [lengths[i + 1]["Input"] for i in range(n)] + [0] * (5 - n)
        arr = "s_desc_v%d" % idx
        arrays.append(c_array(arr, data))
        entries.append({
            "name": name, "arr": arr, "pid": 0x1010 + idx,
            "arch": arch, "n": n, "types": types, "feat": feat, "inp": inp,
            "serial": "183-V%d" % idx, "len": len(data),
        })
        print("V%d  %-24s arch=%s  %4dB  PID=0x%04X  Feature=%s  Input=%s" %
              (idx, name, "TLC" if arch else "V2 ", len(data),
               0x1010 + idx, feat[:n], inp[:n]))

    hdr = """/*
 * hid_report_variants.h — 自动生成，请勿手工编辑
 * 生成：python tools/gen_variants.py
 * 8 个可运行时切换的 HID 传感器描述符变体；CDC 口发送数字 0..7 切换并重启。
 */
#pragma once

#include <stdint.h>

#define HID_VARIANT_COUNT  8u
#define HID_MAX_REPORTS    5u

typedef enum {
    HID_SENSOR_NONE = 0,
    HID_SENSOR_ACCEL,    /* Motion: Accelerometer 3D         0x0073 */
    HID_SENSOR_GYRO,     /* Motion: Gyrometer 3D             0x0076 */
    HID_SENSOR_INCL,     /* Orientation: Inclinometer 3D     0x0086 */
    HID_SENSOR_DEVORI,   /* Orientation: Device Orientation  0x008A */
    HID_SENSOR_SIMPLE,   /* Orientation: Simple Orientation  0x008F */
} hid_sensor_type_t;

typedef struct {
    const char    *name;
    uint16_t       pid;
    uint8_t        arch;                    /* 0 = V2 嵌套集合, 1 = 独立 TLC */
    uint8_t        count;
    uint8_t        types[HID_MAX_REPORTS];
    uint8_t        feature_len[HID_MAX_REPORTS];
    uint8_t        input_len[HID_MAX_REPORTS];
    uint16_t       desc_len;
    const uint8_t *desc;
    const char    *serial;
} hid_variant_t;

extern const hid_variant_t hid_variants[HID_VARIANT_COUNT];

/* 上电默认变体：4 = TLC-AGID（3D 加速度计 + 3D 陀螺仪 + 3D 倾角计 +
 * 设备方向，4 个独立 TLC / ReportId 1..4）。2026-11-14 扫测 8 个变体后
 * 确认它是唯一同时满足「多传感器 + 全部 devnode OK + WinRT 4 对象 +
 * AutoRotation.SensorPresent=1」的配置。0x008F 简易方向会让类驱动 Code 10，
 * 已由 Windows 传感器框架从这 4 路原始传感器自行派生 SDO 设备，无需硬件提供。
 * RTC_NOINIT 断电即失效，因此默认值必须是交付配置，不能是调试用的 V0。 */
#define HID_DEFAULT_VARIANT  4u

/* 当前变体（RTC_NOINIT 保存，esp_restart 后仍有效；断电回到 HID_DEFAULT_VARIANT） */
int                    hid_variant_get(void);
void                   hid_variant_set(int v);
/* 【2026-11-14 值扫描】selector 值组合模式（RTC 保存，重启有效；断电回 0）。
 * CDC 口发 'v' 循环切换， hid_sensor.c 的 s_vmodes[] 定义具体值组合。 */
int                    hid_value_mode_get(void);
void                   hid_value_mode_set(int m);
const hid_variant_t   *hid_variant_current(void);
/* 在 tinyusb_driver_install() 之前调用：把 PID / 序列号 / HID 报告长度
 * 打进设备描述符与配置描述符，使每个变体在 Windows 侧是全新 devnode。 */
void                   hid_variant_apply_usb(void);
/* 在 cdc_log_init() 之后调用：把 patch 结果打印到 CDC 日志
 * （apply_usb 早于日志钩子安装，它的日志会丢失）。 */
void                   hid_variant_dump(void);

/* 共有 Feature 位偏移（每个传感器的 Feature 报告布局一致） */
#define HID_F_CONN_BIT       0
#define HID_F_REPORTING_BIT  2
#define HID_F_POWER_BIT      4
#define HID_F_STATE_BIT      7
#define HID_F_INTERVAL_BIT  10
#define HID_F_SENSIT_BIT    38
#define HID_F_MAX_BIT       54
#define HID_F_MIN_BIT       70

/* 共有 Input 位偏移 */
#define HID_I_STATE_BIT      0
#define HID_I_EVENT_BIT      3
#define HID_I_DATA_BIT       6
#define HID_I_MOTION_BIT    54
#define HID_I_DIRECTION_BIT  6
"""
    with open(DST_H, "w", encoding="utf-8", newline="\n") as f:
        f.write(hdr)

    out = ["""/*
 * hid_report_variants.c — 自动生成，请勿手工编辑
 * 生成：python tools/gen_variants.py
 * 描述符字节来自微软 WaratahCmd 1.9.0 / HUT 1.7.0 编译产物，
 * 每个变体都经 hid_descriptor_audit.py 0 findings + 集合平衡 + 字节对齐校验。
 * TLC 变体由同一份 V2 字节做结构变换（Physical -> Application，去掉外层集合）。
 */
#include "hid_report_variants.h"
#include "tusb.h"
#include "esp_attr.h"
#include "esp_log.h"
#include <stdbool.h>
#include <string.h>

/* 设备/配置/字符串描述符由 usb_descriptors.c 定义；此处仅做运行时 patch */
extern tusb_desc_device_t desc_device;
extern uint8_t desc_configuration[];
extern const char *desc_strings[];

/* TUD_HID_DESCRIPTOR 展开 = 9B 接口描述符 + 9B HID 类描述符 + 7B 端点描述符。
 * HID 类描述符起点 = 配置头 + CDC 段 + 9B 接口描述符。 */
#define HID_DESC_OFFSET   (TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN + 9)
/* tusb_hid_descriptor_hid_t::wReportLength 在 9B HID 类描述符内的偏移 7..8 */
#define HID_DESC_LEN_LO   (HID_DESC_OFFSET + 7)
#define HID_DESC_LEN_HI   (HID_DESC_OFFSET + 8)

#define VARIANT_MAGIC  0xA5C30000u   /* 高 16 位；低 16 位 = variant(b0-7) + value_mode(b8-15) */
RTC_NOINIT_ATTR static uint32_t s_variant_word;

int hid_variant_get(void)
{
    if ((s_variant_word & 0xFFFF0000u) != VARIANT_MAGIC) {
        /* 冷启动 / 断电后 RTC_NOINIT 失效：回到交付配置 */
        s_variant_word = VARIANT_MAGIC | HID_DEFAULT_VARIANT;
        return (int)HID_DEFAULT_VARIANT;
    }
    int v = (int)(s_variant_word & 0xFFu);
    return (v < (int)HID_VARIANT_COUNT) ? v : (int)HID_DEFAULT_VARIANT;
}

void hid_variant_set(int v)
{
    uint32_t word = ((s_variant_word & 0xFFFF0000u) == VARIANT_MAGIC)
                        ? s_variant_word
                        : (VARIANT_MAGIC | (uint32_t)HID_DEFAULT_VARIANT);
    /* 0xFFFFFF00：清 bits0-7(旧变体)，保留 bits8-15(value_mode) */
    s_variant_word = (word & 0xFFFFFF00u) | (uint32_t)(v & 0xFF);
}

/* 【2026-11-14 值扫描】value_mode：选择器值组合表索引（RTC 断电失效，重启保持） */
int hid_value_mode_get(void)
{
    if ((s_variant_word & 0xFFFF0000u) != VARIANT_MAGIC) {
        return 0;
    }
    return (int)((s_variant_word >> 8) & 0xFFu);
}

void hid_value_mode_set(int m)
{
    uint32_t word = ((s_variant_word & 0xFFFF0000u) == VARIANT_MAGIC)
                        ? s_variant_word
                        : (VARIANT_MAGIC | (uint32_t)HID_DEFAULT_VARIANT);
    /* 0xFFFF00FF：清 bits8-15(旧 value_mode)，保留 bits0-7(变体号) */
    s_variant_word = (word & 0xFFFF00FFu) | ((uint32_t)(m & 0xFF) << 8);
}

const hid_variant_t *hid_variant_current(void)
{
    return &hid_variants[hid_variant_get()];
}

void hid_variant_apply_usb(void)
{
    const hid_variant_t *v = hid_variant_current();
    /* 自检：HID 描述符必须从 bLength=9 / bDescriptorType=0x21 开始 */
    if (desc_configuration[HID_DESC_OFFSET] != 9 ||
        desc_configuration[HID_DESC_OFFSET + 1] != 0x21) {
        ESP_LOGE("usb", "HID descriptor offset mismatch at %u: %02X %02X",
                 (unsigned)HID_DESC_OFFSET,
                 (unsigned)desc_configuration[HID_DESC_OFFSET],
                 (unsigned)desc_configuration[HID_DESC_OFFSET + 1]);
    }
    desc_device.idProduct = v->pid;
    desc_strings[3] = v->serial;
    desc_configuration[HID_DESC_LEN_LO] = (uint8_t)(v->desc_len & 0xFFu);
    desc_configuration[HID_DESC_LEN_HI] = (uint8_t)(v->desc_len >> 8);
    ESP_LOGI("usb", "variant %d [%s] arch=%s PID=0x%04X serial=%s desc=%uB",
             hid_variant_get(), v->name, v->arch ? "TLC" : "V2",
             (unsigned)v->pid, v->serial, (unsigned)v->desc_len);
}

void hid_variant_dump(void)
{
    const hid_variant_t *v = hid_variant_current();
    uint16_t reported = (uint16_t)(desc_configuration[HID_DESC_LEN_LO] |
                        ((uint16_t)desc_configuration[HID_DESC_LEN_HI] << 8));
    bool ok = desc_configuration[HID_DESC_OFFSET] == 9 &&
              desc_configuration[HID_DESC_OFFSET + 1] == 0x21 &&
              reported == v->desc_len;
    ESP_LOGI("usb", "variant %d [%s] arch=%s PID=0x%04X serial=%s desc=%uB, %u sensors",
             hid_variant_get(), v->name, v->arch ? "TLC" : "V2",
             (unsigned)v->pid, v->serial, (unsigned)v->desc_len,
             (unsigned)v->count);
    if (ok) {
        ESP_LOGI("usb", "descriptor patch OK: HID class desc @%u, wReportLength=%uB",
                 (unsigned)HID_DESC_OFFSET, (unsigned)reported);
    } else {
        ESP_LOGE("usb", "descriptor patch CHECK FAILED: @%u = %02X %02X, wReportLength=%u (want %u)",
                 (unsigned)HID_DESC_OFFSET,
                 (unsigned)desc_configuration[HID_DESC_OFFSET],
                 (unsigned)desc_configuration[HID_DESC_OFFSET + 1],
                 (unsigned)reported, (unsigned)v->desc_len);
    }
}

"""]
    out.append("\n\n".join(arrays))
    out.append("\n\nconst hid_variant_t hid_variants[HID_VARIANT_COUNT] = {")
    for e in entries:
        out.append("    {")
        out.append('        .name        = "%s",' % e["name"])
        out.append("        .pid         = 0x%04X," % e["pid"])
        out.append("        .arch        = %d," % e["arch"])
        out.append("        .count       = %du," % e["n"])
        out.append("        .types       = { %s }," % ", ".join(e["types"]))
        out.append("        .feature_len = { %s }," %
                   ", ".join("%du" % x for x in e["feat"]))
        out.append("        .input_len   = { %s }," %
                   ", ".join("%du" % x for x in e["inp"]))
        out.append("        .desc_len    = %du," % e["len"])
        out.append("        .desc        = %s," % e["arr"])
        out.append('        .serial      = "%s",' % e["serial"])
        out.append("    },")
    out.append("};\n")
    with open(DST_C, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))

    print("\nWROTE:", DST_H)
    print("WROTE:", DST_C)
    print("TOTAL variants:", len(entries))


if __name__ == "__main__":
    main()
