#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "imu_qmi8658.h"

#ifdef __cplusplus
extern "C" {
#endif

/* 整屏重绘一次：根据当前页面分发到首屏或设置页 */
void ui_draw(const imu_sample_t *s, bool hid_mounted, int secs_to_blank);

/* 触摸事件：左滑进入 -1 设置页，右滑回到 0 页；点按交给当前页面处理 */
void ui_on_swipe(bool left);
void ui_on_tap(uint16_t x, uint16_t y);

/* 当前页：0 = 首屏，-1 = 设置页 */
int ui_page(void);

#ifdef __cplusplus
}
#endif
