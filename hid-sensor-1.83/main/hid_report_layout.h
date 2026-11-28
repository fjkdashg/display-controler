/*
 * hid_report_layout.h — 自动生成，请勿手工编辑
 * 变体：A,G,I,D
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

#define HID_SENSOR_COUNT   4u
#define HID_SENSOR_TYPES   { HID_SENSOR_ACCEL, HID_SENSOR_GYRO, HID_SENSOR_INCL, HID_SENSOR_DEVORI, HID_SENSOR_NONE }
#define HID_FEATURE_LENS   { 11u, 11u, 11u, 11u, 0u }
#define HID_INPUT_LENS     { 7u, 7u, 7u, 9u, 0u }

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
