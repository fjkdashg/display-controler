#pragma once

#include <stdbool.h>
#include "imu_qmi8658.h"

#ifdef __cplusplus
extern "C" {
#endif

/* 整屏重绘一次：姿态、HID 挂载状态、剩余息屏秒数 */
void ui_draw(const imu_sample_t *s, bool hid_mounted, int secs_to_blank);

#ifdef __cplusplus
}
#endif
